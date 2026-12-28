"""Runs the real CrewAI pipeline against a local fake of OpenAI and Serper."""

import asyncio
import json
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from typing import Any

import pytest
from conftest import query

from rental_assistant.settings import Settings
from rental_assistant.worker import stub_report

pytest.importorskip("crewai")


class FakeOpenAI(BaseHTTPRequestHandler):
    requests: list[dict[str, Any]] = []  # noqa: RUF012

    def do_POST(self) -> None:
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.requests.append(payload)
        message: dict[str, Any] = {"role": "assistant", "content": None}
        used_tool = any(m["role"] == "tool" for m in payload["messages"])
        if payload.get("tools") and not used_tool:
            name = payload["tools"][0]["function"]["name"]
            arguments = json.dumps({"search_query": "2 bhk indiranagar"})
            message["tool_calls"] = [
                {
                    "id": "c1",
                    "type": "function",
                    "function": {"name": name, "arguments": arguments},
                }
            ]
        elif payload.get("tools"):
            message["content"] = "Found one flat at https://example.com/listing"
        else:
            message["content"] = stub_report(query()).model_dump_json()
        reply = json.dumps(
            {
                "id": "x",
                "object": "chat.completion",
                "created": 0,
                "model": "gpt-4o",
                "choices": [
                    {
                        "index": 0,
                        "message": message,
                        "finish_reason": "tool_calls" if "tool_calls" in message else "stop",
                    }
                ],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
            }
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(reply)))
        self.end_headers()
        self.wfile.write(reply)

    def log_message(self, *_: object) -> None:
        pass


@pytest.fixture
def fake_openai(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeOpenAI)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("OPENAI_BASE_URL", f"http://127.0.0.1:{server.server_port}/v1")
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    monkeypatch.setenv("SERPER_API_KEY", "fake")
    yield
    server.shutdown()


async def test_crew_returns_a_report_without_blocking_the_worker(
    fake_openai: None, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    from crewai_tools.tools.serper_dev_tool import serper_dev_tool

    from rental_assistant.crew import run_crew

    searches = []

    def slow_search(*_: object, **kwargs: object) -> SimpleNamespace:
        searches.append(kwargs)
        time.sleep(1.5)
        results = {"organic": [{"title": "Flat", "link": "https://example.com/listing"}]}
        return SimpleNamespace(
            json=lambda: results, raise_for_status=lambda: None, content=b"", status_code=200
        )

    monkeypatch.setattr(serper_dev_tool.requests, "post", slow_search)

    worst = 0.0

    async def heartbeat() -> None:
        nonlocal worst
        while True:
            before = time.monotonic()
            await asyncio.sleep(0.02)
            worst = max(worst, time.monotonic() - before)

    beat = asyncio.create_task(heartbeat())
    report = await run_crew(query(), settings)
    beat.cancel()

    assert len(searches) == 1
    assert len(report.listings) == 15
    prompts = json.dumps(FakeOpenAI.requests)
    assert "Indiranagar, Bangalore" in prompts and "20000-30000 INR" in prompts
    assert worst < 1.0, f"event loop blocked for {worst:.2f}s"
