# Rental Assistant

An API that researches rental listings with AI agents (CrewAI + OpenAI + Serper) and returns
ranked, structured recommendations to a mobile app.

```
mobile app ──HTTPS──> load balancer ──> API replicas ──> Redis <── worker replicas ──> OpenAI, Serper
                                        (never run agents)  cache, queue, limits   (run the agents)
```

An agent run takes minutes, so the API never waits for one. It queues the search and answers at
once; the app polls. Asking a question that is already answered, or already being researched,
reuses that search instead of paying for another.

## Run it locally

Needs Docker. Copy `.env.example` to `.env`, fill it in, then:

```bash
docker compose up --build
```

The API is at `http://localhost:8080`. Create a development token with the same secret:

```bash
uv run python -c "import jwt,time,sys; print(jwt.encode({'sub':'me','exp':time.time()+86400}, sys.argv[1], 'HS256'))" "$JWT_DEV_SECRET"
```

## iPhone and Android app

`mobile/` is an Expo app. Create `mobile/.env.local` (never commit it) with your PC's Wi-Fi address
and a development token from the step above:

```
EXPO_PUBLIC_API_URL=http://192.168.x.x:8080
EXPO_PUBLIC_DEV_TOKEN=...
```

Then run `npm install` and `npx expo start` in `mobile/`, and scan the QR code with an iPhone that
has Expo Go and is on the same Wi-Fi. `EXPO_PUBLIC_` values are readable inside the app, so replace
the development token with Firebase sign-in before sharing a build.

## Using the API from the app

Every call needs `Authorization: Bearer <token>`. In production this is the Firebase ID token: call
`getIdToken()` in the Firebase SDK before each request; it refreshes expired tokens for you.

```http
POST /v1/searches
{"location": "Indiranagar, Bangalore", "budget_min": 20000, "budget_max": 30000,
 "currency": "INR", "preferences": ["2-BHK", "pet-friendly", "near metro"]}
```

| Response | Meaning | What the app does |
|---|---|---|
| `200` | Answered from cache | Show `result` |
| `202` | Queued or running | Save `id`; `GET /v1/searches/{id}` every `Retry-After` seconds |
| `401` | Token missing or expired | Refresh the token |
| `422` | Invalid input | Show `error.fields` |
| `429` | `rate_limited` or `daily_search_limit` | Wait `Retry-After` seconds |
| `503` | `busy` or `unavailable` | Retry after `Retry-After` seconds |

- `status` moves through `queued`, `running`, then `succeeded` or `failed`.
- Retrying a POST after a dropped connection is safe: it returns the same search.
- Polling survives the app being backgrounded. Searches can be fetched for 24 hours.
- Finished searches carry an `ETag`; send `If-None-Match` to get an empty `304`.
- Errors look like `{"error": {"code": "...", "request_id": "..."}}`. Log `request_id`; it finds
  the matching server log line.

## Caching

Questions match when they differ only in case, spacing, `- _ , ; .` punctuation or preference
order. Budget and currency must be equal. "2BHK" and "2 BHK" do not match. Answers are reused for
6 hours (`CACHE_TTL_SECONDS`); failures are never cached.

## Capacity

- **Connected users.** 10,000 users polling every 5 seconds is about 2,000 requests/second. The
  API is stateless and autoscales from 4 to 30 replicas.
- **New searches.** These are limited by workers and your OpenAI quota, not the API. The default
  maximum is 50 workers x 10 = 500 agent runs at once. Past 2,000 waiting or running searches
  (`MAX_QUEUE_DEPTH`), new questions get `503 busy`; cached answers are still served.

These are design figures. Confirm them with the load test before launch, and before raising
`maxReplicaCount` check that your OpenAI and Serper limits allow it.

### Load testing

```bash
docker compose -f compose.yaml -f loadtest/compose.yaml up --build -d --scale api=4 gateway worker
USERS=1000 docker compose -f compose.yaml -f loadtest/compose.yaml run --rm k6
```

It uses canned answers, so it costs nothing. The test fails if over 1% of requests fail or p95
latency exceeds 500 ms. Run `USERS=10000` against a staging cluster, with k6 on another machine.

## Deploying

Needs a Kubernetes cluster with ingress-nginx, cert-manager, metrics-server and
[KEDA](https://keda.sh), and a managed, highly available Redis (not cluster mode) with
persistence on and `maxmemory-policy noeviction`.

1. Build and push the `api` and `worker` Dockerfile targets.
2. Set your Firebase project ID (twice) in `deploy/k8s/config.yaml`, your domain in `ingress.yaml`, and the
   image names and tags in `kustomization.yaml`.
3. Create the namespace and secrets, then apply:

```bash
kubectl apply -f deploy/k8s/namespace.yaml
kubectl -n rental-assistant create secret generic redis-credentials --from-literal=REDIS_URL=rediss://...
kubectl -n rental-assistant create secret generic provider-credentials \
  --from-literal=OPENAI_API_KEY=... --from-literal=SERPER_API_KEY=...
kubectl apply -k deploy/k8s
```

Alert on: `http_requests_total` 5xx rate, `http_request_duration_seconds` p95,
`search_queue_depth` staying high, and `search_jobs_total{outcome="failed"}`.

## Development

```bash
uv sync --all-extras
docker run -d -p 6399:6379 redis:7.4-alpine
uv run pytest -n 4
uv run ruff check src tests && uv run mypy
```

Tests use a real Redis and a fake OpenAI, so they need no keys. Settings and defaults are in
`src/rental_assistant/settings.py`.

The original Streamlit prototype is on the `master` branch.
