// Simulates app users: submit a search, poll as told by Retry-After, read, repeat.
// Run against RESEARCH_BACKEND=stub only. See README.
import http from "k6/http";
import { check, sleep } from "k6";
import { Trend } from "k6/metrics";
import crypto from "k6/crypto";
import encoding from "k6/encoding";

const USERS = Number(__ENV.USERS || 1000);
const QUESTIONS = Number(__ENV.QUESTIONS || 200); // distinct questions; fewer = more cache hits
const URL = __ENV.URL || "http://gateway";
const answerTime = new Trend("time_to_answer", true);

export const options = {
  scenarios: {
    users: {
      executor: "ramping-vus",
      startVUs: 0,
      stages: [
        { duration: __ENV.RAMP || "20s", target: USERS },
        { duration: __ENV.HOLD || "30s", target: USERS },
      ],
      gracefulStop: "5s",
      gracefulRampDown: "0s",
    },
  },
  thresholds: {
    http_req_failed: ["rate<0.01"],
    http_req_duration: ["p(95)<500", "p(99)<1500"],
    checks: ["rate>0.99"],
  },
};

function token(user) {
  const encode = (value) => encoding.b64encode(JSON.stringify(value), "rawurl");
  const exp = Math.floor(Date.now() / 1000) + 3600;
  const unsigned = `${encode({ alg: "HS256", typ: "JWT" })}.${encode({ sub: user, exp })}`;
  return `${unsigned}.${crypto.hmac("sha256", __ENV.JWT_DEV_SECRET, unsigned, "base64rawurl")}`;
}

let headers;

export default function () {
  headers ||= {
    Authorization: `Bearer ${token(`user-${__VU}`)}`,
    "Content-Type": "application/json",
    "Accept-Encoding": "gzip",
  };
  const started = Date.now();
  const budget = 20000 + Math.floor(Math.random() * QUESTIONS);
  let response = http.post(
    `${URL}/v1/searches`,
    JSON.stringify({
      location: "Indiranagar, Bangalore",
      budget_min: 10000,
      budget_max: budget,
      currency: "INR",
      preferences: ["2 BHK", "near metro"],
    }),
    { headers, tags: { name: "submit" } },
  );
  if (!check(response, { "submit accepted": (r) => r.status === 200 || r.status === 202 })) {
    sleep(5);
    return;
  }
  const path = response.headers.Location;
  while (response.status !== 200 || !["succeeded", "failed"].includes(response.json("status"))) {
    sleep(Number(response.headers["Retry-After"] || 5));
    response = http.get(`${URL}${path}`, { headers, tags: { name: "poll" } });
    if (!check(response, { "poll ok": (r) => r.status === 200 })) return;
  }
  check(response, { "has answer": (r) => r.json("status") === "succeeded" });
  answerTime.add(Date.now() - started);
  sleep(5 + Math.random() * 5);
}
