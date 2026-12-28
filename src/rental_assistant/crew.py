"""The CrewAI agents: one researches listings, one ranks them."""

# CrewBase injects agents, tasks and parsed config at runtime, which mypy cannot see.
# mypy: disable-error-code="index,call-arg,arg-type,attr-defined,union-attr"

import os

# Must be set before crewai is imported.
os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
os.environ.setdefault("CREWAI_TRACING_ENABLED", "false")

from crewai import LLM, Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew, task
from crewai_tools import SerperDevTool
from dotenv import load_dotenv

from .schemas import Report, SearchRequest
from .settings import Settings

load_dotenv()  # SerperDevTool reads SERPER_API_KEY from the process environment

for _name in ("OPENAI_API_KEY", "SERPER_API_KEY"):
    if not os.environ.get(_name):
        raise RuntimeError(f"{_name} is required to run the research agents")


@CrewBase
class RentalCrew:
    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def _agent(self, name: str, tools: list[SerperDevTool], max_iter: int) -> Agent:
        return Agent(
            config=self.agents_config[name],
            tools=tools,
            llm=LLM(model=self.settings.openai_model, temperature=0.2, timeout=120, max_retries=3),
            max_iter=max_iter,
            inject_date=True,
            allow_delegation=False,
        )

    @agent
    def real_estate_property_researcher(self) -> Agent:
        return self._agent("real_estate_property_researcher", [SerperDevTool()], max_iter=12)

    @agent
    def property_analyst_and_advisor(self) -> Agent:
        return self._agent("property_analyst_and_advisor", [], max_iter=3)

    @task
    def research_rental_properties(self) -> Task:
        return Task(config=self.tasks_config["research_rental_properties"])

    @task
    def analyze_and_recommend_properties(self) -> Task:
        return Task(
            config=self.tasks_config["analyze_and_recommend_properties"], output_pydantic=Report
        )

    @crew
    def crew(self) -> Crew:
        return Crew(agents=self.agents, tasks=self.tasks, process=Process.sequential)


async def run_crew(query: SearchRequest, settings: Settings) -> Report:
    # A new crew per search: crews hold per-run state and are not safe to share.
    output = await RentalCrew(settings).crew().akickoff(inputs=query.crew_inputs())
    if not isinstance(output.pydantic, Report):
        raise RuntimeError("the agents did not return a structured report")
    return output.pydantic
