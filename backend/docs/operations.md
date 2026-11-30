# Operations: objectives, alerts, drift, load and recovery

This document records the operational agreement for the production version and
the artefacts that implement it. It is the runbook for fronts 5 (observability)
and 6 (autoscaling, load, p95/SLO).

**Status of every number here is OBJECTIVE, not measurement.** The values come
from `Referencias/Actividad Dimensionamiento_FireWatch_produccion.md` and from the
team's agreed decisions; a measurement requires running the benchmark and the
recovery test in an isolated environment, which has not been done yet. Anything
measured will be labelled *measured* and dated.

## 1. SLO / SLA objectives

| Dimension | Objective | Notes |
|---|---|---|
| Map query latency (p95) | **< 500 ms** under load | measured end-to-end at the gateway by the k6 benchmark |
| Map query maximum | **2 s** in normal conditions | the k6 `max` threshold |
| Throughput | **4 RPS** peak | scenario of 20 concurrent users, one query every 5 s |
| Availability | **99.5 %** | agreed; not yet measured against a real outage budget |
| Data freshness | **15 min** cycle | plus an update test |
| Recovery time (RTO) | **≤ 15 min** | see §6 |

## 2. Signals exposed by `/metrics`

The `jobs` and `risk` services expose the delivery counters
(`firewatch_http_requests_total`, `firewatch_broker_ready`,
`firewatch_events_{published,processed,rejected}_total`,
`firewatch_dead_letter_depth`, `firewatch_dead_letter_depth_age_seconds`).
The `jobs` service adds `firewatch_queued_job_age_seconds`: how long the oldest
`queued` job has waited, or `-1` when there is no queued job or the bounded read
failed. A job with no answer is surfaced by that signal and the alert in §3
instead of being marked failed by a clock.
The `risk` service adds:

| Layer | Metric | What it answers |
|---|---|---|
| Model | `firewatch_high_risk_predictions_total` | how many assessments reached **Alto** |
| Model | `firewatch_risk_predictions_total{level="bajo\|medio\|alto\|desconocido"}` | the risk distribution |
| Service | `firewatch_http_responses_total{class="2xx\|3xx\|4xx\|5xx"}` | responses by class |
| Service | `firewatch_http_errors_total` | the 5xx series the error alert is written against |
| Service | `firewatch_http_request_duration_seconds_{bucket,sum,count}` | p50/p95 via `histogram_quantile` |
| Infrastructure | `firewatch_process_{goroutines,cpu_seconds_total,memory_bytes}` | process CPU and RAM (no GPU: the model is tabular) |
| Data access | `firewatch_db_pool_{total,acquired,idle,max}_conns` | PostgreSQL/PostGIS pool health |

**Scope (updated 2026-10-18):** the HTTP latency, error and runtime signals are implemented for all four services — `gateway`, `jobs`, `risk` and `prevention` — with the same `internal/metrics` pattern. Their series are collected by Prometheus; what remains unmeasured is the end-to-end p95 under load, which still comes from the k6 benchmark (front 6). `jobs` also exposes the queued-age signal above, which is an availability signal, not a latency one.

## 3. Alerts: threshold and action

Rules live in `deploy/local/alerts.yml` and are loaded by Prometheus
(`rule_files` in `deploy/local/prometheus.yml`). Each rule names a concrete
action, so an alert is never a bare number (`ALR-V3`).

| Alert | Condition | Action |
|---|---|---|
| `FireWatchHighLatencyP95` | p95 > 500 ms for 5 min | investigate code, PostGIS, network, memory **before** scaling |
| `FireWatchHighErrorRate` | 5xx rate > 1 % for 5 min | investigate the route; tell dependency failure from code defect |
| `FireWatchDeadLetterBacklog` | `dead_letter_depth > 0` for 1 min | inspect the DLQ, match the `job_id` to the `failed` row and the log line, then re-drive or replay |
| `FireWatchStuckJobs` | `queued_job_age_seconds > 1200` for 5 min | check the consumer and both DLQs; re-drive or replay; never force terminal |
| `FireWatchBrokerUnavailable` | `broker_ready == 0` for 5 min | check RabbitMQ; degraded, not down |
| `FireWatchDatabasePoolSaturated` | pool acquired ≥ max for 5 min | find the slow query before raising the limit |
| `FireWatchTargetDown` | `up == 0` for 2 min | check the pod and its readiness; covers `gateway`, `jobs`, `risk` and `prevention` |

An Alertmanager is not configured; firing alerts are visible in the Prometheus UI
and as the `ALERTS` series. Routing them is a later integration step.

## 4. Drift: method and frequency (`S3`)

- **Tool:** Evidently AI.
- **Distinguish the two kinds.** *Data drift* is a shift in the input
  distribution (temperature, humidity, wind, vegetation, historical fires).
  *Concept drift* is a shift in the relationship between inputs and the real
  outcome. They need different responses.
- **Frequency:** per batch, and at least daily. Before ground truth exists the
  reevaluation is over input distribution only.
- **Never retrain on a distribution change alone.** Retraining requires evidence
  of quality loss against ground truth (`odd/urgent/04-operacion-monitoreo.md:21`).

The inputs and outputs needed to compute drift are logged by the publication path
(`risk_assessed`, see §7). Ground truth is not logged yet: the real observations
are deferred, so a drift *quality* comparison cannot run until that seam is
filled. The reference sets and the ground-truth join are pending.

## 5. Load benchmark (`S2`, `S5`)

`deploy/load/k6-risk.js` implements the agreed scenario (constant 4 RPS, 20
pre-allocated VUs) with pass/fail thresholds `p(95)<500`, `max<2000`,
`http_req_failed<0.01`.

```
k6 run -e TOKEN="$TOKEN" -e BASE_URL=http://localhost:8080 deploy/load/k6-risk.js
```

The token is a real bearer token from the target realm; it is passed through the
environment and never committed. The run produces the measured p95/p99/RPS/error
rate that §1 currently lacks. **Not executed yet.**

## 6. Autoscaling and recovery (`S3`, `S4`)

- **Autoscaling policy:** `deploy/k8s/base/autoscaling.yaml` adds one
  `HorizontalPodAutoscaler` per service — `gateway`, `jobs`, `risk` and
  `prevention` — 2→6 replicas, scaling on CPU utilisation
  (70 % of the request). Scale-up stabilises for 60 s, scale-down for 300 s so a
  lull does not shrink the pool the next 15-minute cycle needs.
- **Recovery (RTO ≤ 15 min):** the 2-replica deployments, the `PodDisruptionBudget`
  (`minAvailable: 1`) and the Kubernetes rollout already keep the service
  available during a single-replica loss. The recovery test — kill a replica or a
  dependency and measure the time back to healthy — has **not been run**, because
  it needs the target cluster. The objective is ≤ 15 min, aligned with the data
  cycle.

## 7. Logging for model observability (`S1`)

The publication path emits one structured line per persisted assessment:

```
risk_assessed job_id=… zone_id=… provider_id=… synthetic=… model_version=…
             params_hash=… risk_level=… observed_at=… evaluated_at=…
             temperatura_c=… humedad_relativa_pct=… viento_kmh=…
             cobertura_vegetal_pct=… incendios_historicos=…
```

An absent input is logged as `"unknown"`, never as `0` (a missing reading and a
reading of zero are different facts). **Ground truth (`LOG-I3`) is not logged**:
the real observations are deferred, so there is nothing to record and a
placeholder would be a fabricated label. When ground truth arrives it joins to
these records by `job_id`.

## 8. Capacity validation plan (`S5`)

The initial capacity (API/Web 2×8 GB, prediction replica 4 GB, worker 16 GB/4
vCPU) is an **objective** to be validated with load, not a measured result. The
validation is: run the k6 benchmark at 4 RPS and a peak above it, watch
`firewatch_process_*` and `firewatch_db_pool_*`, and confirm the objective in §1
holds with the stated replicas. Per-size justification follows the observed load
(`odd/urgent/04-operacion-monitoreo.md:28`).

## 9. Operator runbook: exhausted retries, dead letters and stuck jobs

The recovery policy this runbook follows is
`odd/tasks/security/backend-hardening/07-job-recovery.md`. A job reaches the
terminal `failed` state only on real evidence, never on a clock: either its own
consumer failed permanently or exhausted its five-attempt budget, or a delivery
tied to it reached a dead-letter queue. The three cases below are the whole
operator surface.

### 9.1 Exhausted retries (a job is `failed`)

- **Signal.** `GET /v1/jobs/{id}` answers `state: "failed"` with `failure_reason`
  and `attempts`. The consumer logs `event_dead_lettered` with the classified
  `reason` and the attempt count, and `firewatch_events_rejected_total` rises.
- **Read it.** `permanent_error` means a retry can never succeed (a missing
  reference, a malformed assessment); `retries_exhausted` means all five attempts
  — one, two, four and eight seconds apart — failed. Only the bounded code is
  stored on the row; the raw error is in the `event_dead_lettered` log line.
- **Act.** Find the cause from the log's `error` field, fix the data or the code,
  then reclaim the job with the admin replay action
  (`POST /v1/jobs/{id}/replay`). Nothing is replayed automatically.

### 9.2 Dead letters

- **Signal.** `FireWatchDeadLetterBacklog` fires on
  `firewatch_dead_letter_depth > 0`; readiness is already degraded. Two queues
  exist, `risk.jobs.v1.dead` and `jobs.results.v1.dead`, one per consumer.
- **Why a delivery is there.** An event exhausted its delivery budget or was
  refused as malformed. The dead letter is the durable record. For the terminal
  cases a consumer can attribute, the job's own row is marked `failed`
  independently of the queue (see 9.1); for the rest there is no row to look at,
  which is why the alert is raised.
- **Act.** Inspect the dead queue, read the `job_id` from the payload, match it to
  the `failed` row and to the `event_dead_lettered` log line, fix the cause, then
  re-drive the delivery or replay the job. Replay is operator-driven, by design.

### 9.3 Stuck jobs (a job is still `queued`)

- **Signal.** `firewatch_queued_job_age_seconds` reports how long the oldest
  `queued` job has waited; `-1` means there is no queued job or the bounded read
  failed. `FireWatchStuckJobs` fires when it exceeds 20 minutes for 5 minutes.
- **Why it happens.** No answer reached the job: a consumer is down, or its
  delivery dead-lettered without the row being updated, or the queue is draining
  slowly. The job is deliberately **not** failed by a clock, so a legitimate
  backlog is never converted into a false terminal state.
- **Act.** Check `firewatch_broker_ready`, `up` and both dead queues. Search the
  dead-letter payloads for the job's `job_id`, and re-drive a delivery you find.
- **When no delivery can be found**, the job is still `queued` and the admin
  replay recovers it: `POST /v1/jobs/{id}/replay` with the body
  `{"confirm":"queued_may_be_in_flight"}` re-dispatches it. The confirmation is
  required because a queued job may still be in flight, and sending it is the
  operator's acceptance that the same work may run twice - so check the dead
  queues above first. Without it the route answers `409
  replay_confirmation_required` and writes nothing. A `published` job is still
  refused (`409 job_not_replayable`): it already has its outcome.
- **What the re-dispatch guarantees.** The row keeps its `requested_at`, so a job
  older than the 15-minute freshness window produces a batch that is already
  `stale`. That is deliberate: nobody observed the zone again, and moving the
  instant would claim a fresh observation. If the assessment had already been
  stored but its result never reached `jobs`, `risk` now re-emits the completion
  for that stored batch instead of swallowing the re-dispatched request, so the
  job reaches `published` in either case; a repeated completion for the same
  batch is idempotent, and no second batch is ever created.

## 10. What is explicitly not done

- No measured SLO/SLA, throughput, p95 or RTO: no benchmark or recovery run yet.
- No cluster rollout or HPA-in-action verification.
- No Alertmanager routing.
- End-to-end p95/RPS under load and the RTO are not measured; the per-service latency/error/runtime series exist for all four services but no load run has used them.
- No drift evaluation, because there is no ground truth yet.
- **A `queued` job's re-dispatch is an operator attestation, not proof.** The
  replay cannot see the broker, so it cannot know whether a copy of the request is
  still in flight: it refuses (`409 replay_confirmation_required`) unless the
  operator confirms, and duplicate *effects* are prevented downstream by the
  completion re-emitted for the batch that already exists. The duplicate *work* -
  one extra assessment when the request really was in flight - is bounded but not
  prevented.

## 11. Running the demo against the synthetic artifact (`T4`)

`inference` mounts its artifact from a file instead of baking it into the image
(`docker-compose.yml`), so the artifact a container serves is swapped by pointing
that mount somewhere else and recreating that one service. The committed default
is the fixture and stays the fixture: with no environment set, `docker compose
config` resolves the volume source to `services/inference/testdata/logistic.json`,
which is what a fresh clone, CI and `deploy/k8s/base/inference.yaml` all expect.
The mount *target* is fixed at `/models/logistic.json`, because
`FIREWATCH_MODEL_PATH` names it.

### 11.1 Bring the demo up with the synthetic artifact

`backend/training/out/` is gitignored (`backend/training/.gitignore:12`). The
artifact is a local, regenerable product, never a versioned file: the three
commands in `backend/training/README.md` ("The synthetic front, in the order it
runs") rebuild it from the declared seed, and `backend/training/REPORT-synthetic.md`
records the run those commands produced. The artifact states its own provenance in
its bytes: `format: firewatch-model/v1`, `version:
synthetic-provenance-rehearsal-v1`, `metrics.provenance: synthetic`,
`thresholds.medium: 0.115829`, `thresholds.high: 0.167131`.

```bash
# From backend/, with the stack already running.
INFERENCE_MODEL_PATH=./training/out/synthetic-model/artifact.json \
  docker compose up -d --no-deps inference
```

`inference` publishes no host port (S3), so the host-side check is its own startup
line, which names the artifact it loaded through the same code path it serves:

```bash
docker compose logs inference | grep inference_ready
# "model_version":"synthetic-provenance-rehearsal-v1","data_hash":"d7e554de…",
# "kind":"logistic","features":7
```

The line that names `valparaiso-logistic-v1` with hash `9f2c41d7…` is the fixture.
The service's `-validate` healthcheck loads the same file, so a container reported
healthy is one that accepted this artifact rather than one that never read it.

### 11.2 The artifact is synthetic, and a synthetic artifact is not evidence

Every number it produces - probability, band, PR-AUC, Brier - measures the
generator that made its inputs, not the phenomenon: the generator draws fires from
the same day's synthetic weather, without lag. It is never registered in `models`
and never activated as the real model, which is why this front is reported as
*partial* and why `V1-F-02`, `V1-F-12` and `V1-F-13` keep their criteria. What a run
like this exercises is the engineering path - export, contract validation, HTTP
scoring, a published band - and nothing beyond it.

### 11.3 Wiring `risk` to it: the sample has to be inside the artifact's domain

By default `risk` runs `firewatch-rule-v2` and classifies in this binary: it never
sends a prediction, because only `ml-fixture-v1` is executed by the inference
service. It is not fully detached from that service, though: the default Compose
still sets `INFERENCE_URL`, and startup builds the model path whenever that address
is present (`INFERENCE_URL: http://inference:8080` in `backend/docker-compose.yml`),
so even a rule-mode start reads the artifact's feature list once with
`GET /v1/model` (`backend/services/risk/cmd/server/main.go:352-389`) and fails
startup by name if the service is down or its document cannot be served. The model
path is selected with:

```bash
MODEL_ID=ml-fixture-v1 docker compose up -d --no-deps risk
```

`risk` reads the artifact's feature list from `GET /v1/model` at startup and
accepts it - all seven declared names and units are ones its mapping answers - and
the demo's own sample now lands inside the domain that list declares, so the cycle
publishes a level again. Observed with `risk` rebuilt from this tree and wired to
`ml-fixture-v1`, one cycle over 39 zones:

```text
{"msg":"risk_assessed","provider_id":"fixture-sample","synthetic":true,
 "model_version":"ml-fixture-v1","risk_level":"alto",
 "observed_at":"2026-10-02T15:00:00Z","temperatura_c":22.4,
 "humedad_relativa_pct":48,"viento_kmh":22,"cobertura_vegetal_pct":65,
 "incendios_historicos":4}
```

The stored batch's rationale names the artifact that answered and the number it
returned, which is the part a rule path cannot produce:

```text
El servicio de inferencia ml-fixture-v1 (artefacto
"synthetic-provenance-rehearsal-v1") respondió probabilidad 0.1894 y el artefacto
la clasifica como "high".
```

0.1894 sits above `high` (0.167131) and above `medium` (0.115829), so the level is
the artifact's calibrated probability and not a score of this service's own. A
stored level under this wiring also carries the registry row's `params_hash`, which
describes the fixture, while the artifact that actually answered is named in the
batch's `rationale`.

**The guard is not what moved, and it must not be moved.** The artifact is
unchanged - same bytes, same `version`, same declared ranges - and a sample
outside those ranges is still refused with `out_of_range`, at prediction time:
the ranges guard each scoring request, so `POST /predict` answers
`400 out_of_range` instead of clamping. Startup never compares a sample against
them; it validates the artifact document itself - format, finite and ordered
`min`/`max` per feature, impute values inside their declared range. What changed
is the sample: `fixture-sample` now publishes
`temperatura` 22.4 °C, `humedad_relativa` 48 %, `viento` 22 km/h (6.11 m/s),
`direccion_viento` 225°, `radiacion_solar` 420 W/m2 and a measured
`precipitacion` of 0 mm, all inside the declared domain, and a test in the source
package pins those values against the declared ranges so the sample cannot drift
back out. `cobertura_vegetal` and `incendios_historicos` stay as they were: they
feed the rule classifiers and the artifact does not declare them.

**Two findings made the change bigger than "three values".**

1. `temp_max` and `temp_min` are not readings the provider sends: `internal/features`
derives them from the temperature readings of the civil day. The sample holds one
instant, so that single reading is both the day's maximum and its minimum, and
`temp_min`'s declared range [-4.7, 22.9] is the narrower of the two. The previous
32 °C was inside `temp_max`'s [5.7, 36.3] and outside `temp_min`'s, which is why
rejecting on humidity first hid it: fixing only the three features the refusal
named would have moved the refusal to `temp_min` on the next cycle.
2. The readings history is append-only and idempotent by (zone, variable, instant),
and the conflict is resolved with `ON CONFLICT ... DO NOTHING`. A corrected value
at an instant already stored is discarded, by design. Observed in the demo database
before this change: the former day still holds `temperatura = 32` at
`2026-10-01T12:00:00Z`, and the aggregate kept reading it. The corrected sample
therefore arrives at its own instant, `2026-10-02T15:00:00Z`, which is what makes
the fix take effect without deleting a row, resetting a volume or rewriting
history. That instant is what the stored `readings` row is keyed by, and the same
instant is what the `risk_assessed` line reports as `observed_at`; the `batches`
table has no such column - it stores `requested_at`, `evaluated_at` and
`published_at`.

`precip_sum` is the one feature the artifact imputes here rather than receives. A
demo that observes a single instant cannot cover the seven civil days the
accumulation requires - the window reports 2 of 7 days with a reading - so the
feature is declared null and the artifact fills in its training value. That is the
contract's "declared but unobserved" path, not a refusal: nothing about it is
outside a domain.

A recreate without the variable returns `risk` to `firewatch-rule-v2`, which
classifies the same in-domain sample as `bajo`: that rule saturates its humidity
term only at 25 % or less and the sample sits at 48 %.

Scoring the artifact directly is still the independent check, and the one that does
not depend on any service's mapping. The container has no shell and no host port,
so the client is a throwaway one on the project's internal network - this file
declares `name: firewatch`, so it is `firewatch_backend`, and `<project>_backend`
under a `-p` override:

```bash
docker run --rm --network firewatch_backend curlimages/curl:8.12.1 -sS \
  -X POST http://inference:8080/predict -H 'Content-Type: application/json' \
  -d '{"features":{"temp_max":36.0,"temp_min":20.0,"humidity_rel":36.0,
       "wind_speed":9.8,"wind_dir":270.0,"precip_sum":0.0,"radiation_sol":480.0}}'
# {"level":"high","probability":0.5350341305180273,
#  "model_version":"synthetic-provenance-rehearsal-v1"}
```

The artifact's own centring point - the training mean, the vector
`sigmoid(intercept)` scores - answers `0.020244457423205707`, level `low`. The two
answers straddle both thresholds, which is the calibrated scale doing its job: one
vector of feature values moves the probability across `medium` (0.115829) and
`high` (0.167131) instead of sitting in one band.

### 11.4 Returning to the defaults

```bash
docker compose up -d --no-deps risk        # MODEL_ID falls back to firewatch-rule-v2
docker compose up -d --no-deps inference   # the source falls back to the fixture
```

None of this writes anything: the artifact stays untracked under `training/out/`,
the registry is untouched, and no volume is involved.
