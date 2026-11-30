# FireWatch backend — first executable slice

Run an authenticated asynchronous workflow with four independently built Go services, PostgreSQL/PostGIS, RabbitMQ and Keycloak. The sample is explicitly synthetic: `demo: true`, classified by the version an explicit registry activation selects (`MODEL_ID` is the startup bootstrap: the local compose default is `firewatch-rule-v2`, and `academic-rule-v1` remains the code default when nothing is configured), with the level, its factors and its rationale stored in each batch.

## Quick start

Requirements: Docker Desktop running Linux containers and Python 3. Go 1.27.4+ is needed only for native development; Go's automatic toolchain selection can download it. Run these commands from `backend/`:

```sh
python scripts/init_env.py
docker compose up -d --build
python scripts/smoke.py
make seed-demo          # demonstration publications for the map and panels
```

`init_env.py` creates random local credentials and refuses to overwrite `.env`. On a previously initialized checkout, skip that command. The smoke script waits for identity startup, verifies permissions and input validation, submits a job, checks idempotency, waits for publication, queries history/audit and checks dead-letter routing. It reads local credentials without printing them.

**Upgrading an existing local database:** add a new `AUDIT_DB_PASSWORD` (48 random hexadecimal characters) to your private Compose environment. Do not regenerate unrelated credentials or delete volumes. Run the jobs migration through version 006, then use an interactive `psql` session as the database operator: `\password audit_query_app`, enter the same private value, and run `ALTER ROLE audit_query_app LOGIN;`. On fresh volumes the init script handles the login setup. A standalone development gateway also needs `AUDIT_DATABASE_URL` for this role in the `jobs` database; do not reuse `jobs_app` credentials. Without a usable writer, a selected successful upstream read returns `503 storage_unavailable` instead of an unlogged success.

**`docker compose up` brings up the API only.** The gateway no longer serves a web page: `GET /` returns `404`, and the former page assets were removed. The browser application lives in [`frontend/`](../frontend/README.md), is served on its own port and started separately. See [Browser login](#browser-login-local-demo).

| Local endpoint | Purpose |
|---|---|
| `http://localhost:8080` | API gateway. **API only**: `GET /` returns `404`. The page is served elsewhere |
| `http://localhost:4173` | Browser page, once [`frontend/`](../frontend/README.md) is running |
| `http://localhost:8081` | Keycloak (`local-admin`; password in `.env`) |
| `http://localhost:15672` | RabbitMQ management (`firewatch`; password in `.env`) |
| `http://localhost:9090` | Prometheus, when the observability profile is enabled |
| `http://localhost:3000` | Grafana, when the observability profile is enabled (`admin`; password in `.env`) |

The endpoints bind only to host loopback. HTTP/password grants and the local RabbitMQ credentials are local-only choices: one required secret backs three identities — `firewatch` for provisioning and the management UI, and `firewatch-jobs`/`firewatch-risk` for the two services, which hold no management tag. PostgreSQL and the service APIs have no published host ports.

### Demo publications for the map and panels

`make seed-demo` publishes the demonstration batches the browser needs, from `backend/`: two publications for the commune `05101` (Valparaíso) and one for `05109` (Viña del Mar), each carrying the five canonical variables, plus the `bajo` → `medio` transition alert the publisher would have written. It reads the zone catalogue, so the stack must be up and past its migrations (the risk migrate step seeds the catalogue) before it runs.

```sh
make seed-demo        # write, then print the seeded publications and the stored alert
make seed-demo-check  # print the same state and write nothing; exits 1 when nothing is seeded
```

The seed is idempotent: every row carries a fixed identifier and every insert is guarded, so a second run stores and rewrites nothing and prints the same state. It writes with `psql` inside the `postgres` container of the compose project `make` runs in, not through the API — which is why it is its own target rather than part of `make demo`, whose `scripts/smoke.py` only ever talks HTTP. The seeded publications keep the publication path's 15-minute window: the newest Valparaíso batch is anchored two minutes in the past, so it reads `current` for about 13 minutes and then `stale`, while the Viña del Mar batch is anchored twenty minutes in the past and already reads `stale` when it is written. Nothing renews them; the next real evaluation of a commune publishes its own newest batch. This is demonstration data an operator loads deliberately, not a migration: `docker compose down` keeps it with the volume, and `valparaiso-demo` and the smoke checks built on it are untouched.

### Classifier selection and activation

`MODEL_ID` is the **startup bootstrap**, not the permanent choice. The `risk` service resolves the classifier it runs from the `models` registry once per publication: an **explicit activation** (the `activation` record `POST /v1/models/{version}/activate` writes into `metrics`) wins, and only while no such activation exists does the startup selection serve. The compose stack passes `MODEL_ID` through and defaults it to `firewatch-rule-v2`, so a fresh local stack classifies with v2 until somebody activates a version; the code default, when nothing is configured at all, stays `academic-rule-v1`. The selected version must have a row in the `models` table that the migrations create and seed, or the service fails closed at startup.

Do not read the registry's `active` flag as proof of what ran: the migrations seed `academic-rule-v1` as active before any operator decides anything, and that seed is not evidence of runtime selection. After an explicit activation, every publication whose classifier resolution happens **after** the call runs the activated version and records that version with its policy, in every replica, without a restart. A publication already in flight that resolved its classifier before the call keeps the one snapshot it resolved. Reversion is activating the previous version through the same route. The full contract, precedence table and fail-closed rules are in [`docs/model-activation.md`](docs/model-activation.md).

The registry read also carries an additive `effective` object: the classifier the **next** publication would resolve at read time, projected through the same runtime source the publisher uses. `{"status":"rule","version":"...","params_hash":"..."}` is published only for a rule whose own policy fingerprint is canonical lowercase SHA-256 and, for a frozen identifier, matches the frozen expectation. A resolved trained classifier is `{"status":"non_rule"}` without identity; a missing resolver, an unreadable registry, an unresolvable version or a fingerprint failure is `{"status":"unavailable"}`. The last two states never remove or fail the `models` list, and `effective` describes the current selection, not the last publication or a claim that inference runs.

### Cycle and freshness

`risk` runs the ingestion cycle at startup and every 15 minutes. The startup run publishes a batch for the configured demo zone, so a restart can legitimately make `GET /v1/risk/latest` return a newer batch than the one a client read before; `latest` is the most recently persisted batch, not a durable observation contract. `GET /v1/risk/sources` reports the last run and the expected renewal (`last_run_at` + 900 s), which is a renewal deadline, not necessarily the next scheduler tick.

### Observability profile

`docker compose --profile observability up -d` adds Prometheus and Grafana to the stack. Prometheus scrapes `gateway`, `jobs`, `risk`, `prevention` and the RabbitMQ exporter, and evaluates the rules in [`deploy/local/alerts.yml`](deploy/local/alerts.yml); Grafana comes up with the Prometheus datasource and the dashboard in [`deploy/local/grafana/`](deploy/local/grafana/) already provisioned, so the panels are files under review rather than something edited in the browser.

**Grafana needs a password before it can start.** `docker compose` interpolates the whole file before it applies a profile, so the variable is required by every command in this directory, not only by the observability one: a missing value fails the parse with `required variable GRAFANA_ADMIN_PASSWORD is missing a value`. `scripts/init_env.py` writes it on a fresh checkout; on an existing `.env`, add the line yourself:

```sh
printf 'GRAFANA_ADMIN_PASSWORD=%s\n' "$(python -c 'import secrets;print(secrets.token_hex(24))')" >> .env
```

The password is required rather than defaulted on purpose: a shipped default would be a working credential nobody chose, and anonymous access would expose the panels to anyone with access to the host. Two things this profile still does **not** do, declared rather than implied: there is no Alertmanager, so a firing alert is visible in the Prometheus UI and as the `ALERTS` series but is not routed anywhere; and `/metrics` on each service is unauthenticated, the same posture it had before, which is a network or ingress concern for a real deployment.

**A checkout whose `.env` predates the `analista` role needs one more line.** The identity service now requires `DEMO_ANALISTA_PASSWORD` the same way, so Compose fails the parse with `required variable DEMO_ANALISTA_PASSWORD is missing a value` until the line exists. `scripts/init_env.py` writes it on a fresh checkout and never overwrites an existing file, so add it yourself:

```sh
printf 'DEMO_ANALISTA_PASSWORD=%s\n' "$(python -c 'import secrets;print(secrets.token_hex(24))')" >> .env
```

```sh
docker compose --profile observability up -d
python scripts/smoke.py --resilience
docker compose logs -f jobs risk gateway
docker compose down
```

The resilience check temporarily stops RabbitMQ, verifies that a new job is durably accepted while the previous batch stays readable, restarts the broker, waits for recovery and restarts the application services to verify persistence. It also injects a malformed message for DLQ inspection. `down` preserves data. Deleting volumes erases demo jobs, identity users and broker messages; changing `.env` does not rotate credentials already stored in those volumes.

## API walkthrough

Use the demo script or an API client to obtain a token from Keycloak's `/realms/firewatch/protocol/openid-connect/token` endpoint, with form fields `client_id=firewatch-demo`, `grant_type=password`, `username=demo-admin` (or `demo-viewer`), and the matching generated password. This password-grant client exists only for the local demonstration.

| Method and route | Role | Result |
|---|---|---|
| `POST /v1/jobs` | admin | `202`, durable job ID; requires UUID `Idempotency-Key` and JSON `{"zone_id":"valparaiso-demo"}`; optional `scenario_id` selects a synthetic profile |
| `GET /v1/risk/synthetic-scenarios` | viewer/admin | Ordered synthetic profile catalogue; no database/broker access |
| `GET /v1/jobs/{id}` | admin | `queued` or `published`, with batch ID when published |
| `GET /v1/status` | viewer/admin | The multi-service summary: one entry per declared status surface, always in the fixed order `risk`, `jobs`, `prevention`, `inference`. The role is enforced by the gateway itself from the verified token, before any status target is contacted |
| `GET /v1/prevention/status` | viewer/admin | prevention's own status, read from a bounded database ping; no broker or dead-letter entry, because it has neither. A process with no evaluator wired fails closed with `503` `status_unavailable` |
| `GET /v1/risk/inference/status` | viewer/admin | risk's evidence about the configured inference service: `ready`, `degraded`, `not_configured` (or `unknown` when no evaluator is wired) |
| `GET /v1/risk/latest?zone_id=valparaiso-demo` | viewer/admin | Latest batch, GeoJSON point, emission/validity dates and freshness |
| `GET /v1/risk/history?zone_id=valparaiso-demo` | viewer/admin | Last 100 batches |
| `GET /v1/risk/history.csv?zone_id=valparaiso-demo` | viewer/admin | The same bounded history as a CSV download: one header row (`zone_id`,`batch_id`,`job_id`,`requested_at`,`published_at`,`valid_until`,`model_version`,`risk_level`,`data_status`,`synthetic`,`scenario_id`,`evaluated_at`) plus up to 100 rows in descending request-time order; every row declares its zone, its `published_at` instant and whether the input was synthetic, and the filename declares the zone and the newest publication instant. An empty history is the header row alone with `200`; a failure is the shared JSON error body, never a CSV file. The JSON route is unchanged |
| `GET /v1/risk/history/series?from=&to=&granularity=&zone_id=` | viewer/admin | Granular history series, additive to the fixed window above: `from`/`to` are required RFC 3339 instants and the window is half-open on `requested_at`, `granularity` is one of `hour`, `day` or `week`, and the optional `zone_id` narrows the read to one zone (omitted, the answer is one series per zone that has a point). The window is capped at 48 h for `hour` and 31 d for `day`/`week`, so the answer is bounded by the window rather than by how much is stored; day and week buckets are `America/Santiago` civil days and Monday-starting weeks, hour buckets are UTC-aligned. Each point carries `bucket_start`, the identity of the batch the bucket reports, its level (including `desconocido`) and its provenance (`model_version`, `synthetic`); nothing is interpolated and no freshness is derived. An unknown, repeated, empty or missing parameter, a bad granularity and an invalid window are `400` (`invalid_series_query`, or `invalid_zone` for the zone), a window with no publication is `{"series":[]}` with `200`, never `404`, and the JSON history and CSV export are unchanged. The gateway records a successful read under the existing `risk.history.read` action |
| `GET /v1/risk/compare?zone_ids=&from=&to=&granularity=` | viewer/admin | Multi-zone comparison, additive to the single-zone reads: `zone_ids` is one required comma-separated list of two or three distinct catalogue zones, echoed in request order, and `from`/`to`/`granularity` use the PM-04 window and caps. Each zone reports `assessment` = its newest batch requested and published strictly before the shared cutoff `to` (which may predate `from`, and whose own `requested_at`/`published_at` travel with it; `null` when the zone has no such batch, while a stored `desconocido` level is an assessment and is never collapsed into null) with the stored `factors`, `model_version` and `synthetic`, plus `history` with the PM-04 buckets inside `[from,to)` only. There is deliberately no priority member and no derived freshness. An out-of-catalogue or duplicate zone entry is `400 invalid_zone`; an empty entry, a list of any other size, an unknown parameter, a bad granularity or an invalid window is `400 invalid_comparison_query`; a refused query reads no batch. A successful comparison is recorded once under the new `risk.compare.read` action |
| `GET /v1/risk/batches` | viewer/admin | The newest published batch of every zone, one element per zone ordered by `zone_id`, without the batch `geometry`; a zone with no published batch is absent and nothing published is `{"batches":[]}` with `200`, never `404` |
| `GET /v1/risk/executive-summary` | viewer/admin | Territory summary from one catalogue and batch snapshot: coverage, level counts, the recent variation between each zone's two newest comparable batches, and the strongest recorded factor per zone. `critical_zones` applies D-B, written as "Alto sostenido dos lotes": a zone whose two newest published batches are both `alto`, listed by `zone_id` and counted by the length of that list. `active_alerts` is the unfiltered row count of `risk_alerts` - not an unread or undismissed count, because no such state exists yet. A failed read is `503`, never a zero |
| `GET /v1/risk/alerts/{id}/state` | viewer/admin | The caller's own explicit notification mark on one stored alert, next to the PM-07 timeline at `GET /v1/risk/alerts`: `unread` (no mark, `marked_at` null) or `read`/`dismissed` with the stored instant. The actor is the verified bearer subject only - the route takes no actor parameter and the answer has no subject member - so each caller reads only their own state. An alert that is not stored is `404 alert_not_found`, decided before storage for a path that is not a canonical uuid. The read stores nothing and records no delivery |
| `PUT /v1/risk/alerts/{id}/state` | admin | Appends `{"state":"read"}` or `{"state":"dismissed"}` to the caller's own state on one stored alert. Exactly one JSON document with exactly one member is accepted: unknown members (including an attempted actor), `unread`, a second document, an empty body and a body over 512 bytes are `400 invalid_alert_state`, a non-JSON declaration is `415 json_required`, and all are refused before storage. Marks are monotonic (read then dismissed) and dismissed dominates a read; replaying the effective mark or sending a read after a dismissal is a no-op that returns the state actually stored with its original instant, so `409` is deliberately not used. Storage failure is `503 storage_unavailable`. No delivery, receipt or transport is recorded, and no gateway audit action is added: the appended row is the trace |
| `GET /v1/models` | viewer/admin | Registered classifier versions, the single `active` row and the additive `effective` projection of the classifier the next publication would resolve (a rule with its version and verified fingerprint, `non_rule`, or `unavailable`; identity is omitted unless it is proven) |
| `POST /v1/models/{version}/activate` | admin | Activates a registered version; publications resolved after the call run it, in-flight ones keep their snapshot |
| `POST /v1/risk/cycle/run` | admin | Runs the ingestion cycle immediately and reports completion |
| `POST /v1/risk/simulate` | viewer/admin | Counterfactual recalculation of the zone's newest stored batch: JSON `{"zone_id":"05101","variables":{"temperatura":40}}` returns the stored level, the recorded policy identity, the recomputed `before`/`after` and `freshness: not_evaluated`; writes nothing and is not a forecast |
| `GET /v1/prevention/actions?community_code=&status=` | viewer/admin | Preventive actions, at most 200 rows |
| `GET /v1/prevention/actions/{id}` | viewer/admin | Action detail with its history |
| `POST /v1/prevention/actions` | admin | Creates a preventive action in `propuesta` |
| `POST /v1/prevention/actions/{id}/transitions` | admin | Applies a valid state transition and appends history |
| `GET /v1/prevention/observations?type=` | viewer/admin | PM-09 field observations, newest first, at most 200 rows; `type` is an optional member of the closed catalogue |
| `POST /v1/prevention/observations` | admin | Records one field observation: `zone_id` from the zone catalogue, closed `type`, calendar `observed_on`, `description`; the author is the verified token subject and is never sent by the client |
| `GET /v1/prevention/observations/zones` | viewer/admin | Zone options for the observation form, read from the authoritative `zones` catalogue (name then code), including zones without geometry |
| `POST /v1/prevention/observations/{id}/adoption` | admin | Confirms the selected existing action is needed and links the observation without assigning staff or changing the action's status |
| `GET /v1/audit` | admin | Last 100 mutation and selected business-query events, with a durable event ID, verified actor, and detail |

The CSV export is encoded by Go's `encoding/csv` with its default settings, which is deliberately not described as RFC 4180: the body is UTF-8, comma-delimited, each record ends with a bare LF, and a field is quoted only when it needs to be (it contains a comma, a quote, a CR or an LF, or it begins with whitespace), with an embedded quote doubled. A CRLF inside a cell is therefore written raw inside its quoted field, while a Go reader normalises that CRLF to LF when parsing, so the parsed value and the bytes are not interchangeable. The service sets `Cache-Control: no-store` and an attachment `Content-Disposition`; the gateway may append its own `no-store` to the same response, so that header is a directive that must be present rather than an exact value with one occurrence, and it does not expose `Content-Disposition` cross-origin — the page names the downloaded file locally from the selected zone. A cell that a spreadsheet could read as a formula is prefixed with an apostrophe, including a leading tab, carriage return or line feed.

Send `Authorization: Bearer <access_token>`. No cookies are used in this backend slice. Unknown or invalid JWTs produce `401`; insufficient roles produce `403`. Full definitions: [`contracts/openapi/firewatch-v1.yaml`](contracts/openapi/firewatch-v1.yaml).

The gateway records a selected successful business read before its body reaches the caller: `risk.current.read` for the latest batch, `risk.history.read` for the JSON history, its CSV export and the granular series, `risk.compare.read` for the multi-zone comparison, `risk.batches.read` for the aggregate zone read, and the two prevention actions. A read the upstream refused is forwarded and not recorded, and if the audit row cannot be written the caller receives `503 storage_unavailable` instead of the document. The granular series adds one migration, risk `018_risk_history_series_index.sql`, which creates the time-led index `batches(requested_at, zone_id)` the all-zone window needs; it is additive and leaves `batches_latest`, the index the per-zone reads use, untouched. PM-08 adds risk `019_risk_alert_state.sql`: one append-only table of personal marks keyed by the derived subject and the stored alert, with `SELECT` and `INSERT` as the only grants on it. It changes no `risk_alerts` row or column, adds no gateway audit action and records no delivery - the explicit mark is the trace - and it is numbered 19 against the shared ledger, whose next free version becomes 20. The comparison adds one jobs migration, `007_comparison_audit_action.sql`, which replaces the insert-only query writer function forward-only so it accepts the named `risk.compare.read` action while preserving its signature, its `SECURITY DEFINER` controls, every existing action and its single grant, and still accepting no filter. **Rollout prerequisite:** the jobs database must be migrated to version 7 before this comparison route is used in a deployment, because the 006 writer refuses the new action and the audited read then answers `503 storage_unavailable` fail-closed. The Kubernetes migration Job is named from both ledgers — the highest version in risk/prevention's shared ledger and the highest in the independent jobs ledger — so writing a migration to either ledger means bumping that name in the same change, not in a later deploy change: the identity is `migrate-v22-j7` today (`deploy/k8s/base/jobs-migrate.yaml`). A name left behind is not a cosmetic difference: `apply` treats an already completed Job as unchanged and does not re-run it, so the new migration would silently never execute. `deploy/k8s/tests/render-contract.sh` derives the expected name from the tree and fails when it is stale.

### Counterfactual simulation

`POST /v1/risk/simulate` recalculates the newest stored batch of one zone twice with the rule that produced it: once over the stored variables (`before`) and once over the substituted ones (`after`). The body is one JSON object of at most 4096 bytes, `zone_id` plus a non-empty subset of the five canonical variables (`temperatura`, `humedad_relativa`, `viento`, `cobertura_vegetal`, `incendios_historicos`). A number replaces the stored observation; `null` forces the variable to be absent, which the rule answers `desconocido`, never `bajo`. An unknown variable, an unknown member, a duplicate member, trailing input or a non-numeric value is `400 invalid_simulation`; a zone outside the catalogue is `400 invalid_zone`; a zone with no published batch is the `404 no_published_batch` empty state `/v1/risk/latest` already serves.

Only a built-in rule is simulated, and only when the batch's recorded provenance reproduces it exactly. The version recorded on the batch selects the rule, and the recorded `policy` must carry that rule's `policy_id`, the fingerprint of the reconstructed parameter set, and a parameter map that hashes to that same fingerprint. A row with no reference, a different identifier or fingerprint, a fixture executed by the inference service, a trained artifact or a placeholder is `422 unsupported_original_rule`. The route never falls back to the active or default model, because the answer would then describe a policy that did not produce the stored level.

Both evaluations pin the observation and evaluation instant to the batch's `requested_at`, so `before` and `after` differ only by the substitution. That is why `freshness` is `not_evaluated`: the route takes no staleness decision and claims nothing about whether the stored data is current. The handler reads the zone catalogue and the newest batch and writes nothing — no batch, no outbox event, no alert, no audit row — and it calls no inference service. The result is the stored rule applied to hypothetical values: it is not a forecast, not a probability and not an official index, and the response `notice` says so.

### Multi-service status

`GET /v1/status` is the one `/v1` route the gateway answers itself instead of proxying. It performs one bounded, parallel read of the four declared status surfaces — the `risk` and `jobs` operational status, the new authenticated `prevention` status, and the inference evidence risk publishes — and answers with one entry per surface, always in that same fixed order. Each entry holds exactly one state: `ready`, `degraded`, `unknown`, `unauthorized` or `not_configured`. The aggregate is `200` only when no entry is `degraded` or `unknown`; otherwise it is `503` and the body still carries all four entries, so a caller can tell which one is not ready.

The answer is deliberately a list and never a single global readiness boolean, and it carries no `weather` entry: weather is not integrated in this backend slice, so there is no state to report. `unauthorized` reports the caller's permission and not the service — a viewer reading the aggregate sees `jobs: unauthorized` because that check is admin-only, and the aggregate is still `200` — while `not_configured` reports an unset inference address, which is a rule-only deployment rather than a failure. The `gateway` entry stays `ready` whenever a body exists, so the reachability of the process that answered is reported separately from the dependencies it asked.

This route is declared for viewer and admin, and the gateway enforces that itself from the realm roles of the verified token, before it contacts any service: a token holding neither role is answered `403` and no status target is reached. A caller-supplied `X-User-Role` header grants nothing, and the jobs check stays admin-only on its own service, so a viewer still sees `jobs: unauthorized`.

An entry carries a documented state only when its HTTP code and body agree: `200` with a ready body, or `503` with an unready one. Any other pair is reported `unknown` rather than turned into a state the service did not report — in particular a `503` that claims an unset inference configuration can never become a success. A body larger than the read bound is also `unknown`: the bound is a length check, not a truncation, so a valid prefix followed by padding cannot pass as the contracted document.

The fan-out is fixed and bounded: four targets from configuration, one fixed path per target, one short deadline covering the requests and their bodies, no redirect followed and a bounded read of each body. Only the caller's own bearer token and the correlation id this gateway minted reach those targets — no other inbound header, and no path or query of the request chooses a target — and no upstream body is relayed: the caller receives the derived state, never a copy of what a service said. The read also stops with the caller: a cancelled request ends the fan-out, and the entries it did not obtain are `unknown`.

`GET /v1/risk/inference/status` is the S4 evidence. risk, the only service that already holds the configured internal address and the internal CA, asks the inference service's own `/health` with no Authorization header, follows no redirect and reads a bounded body. A rule-only deployment configures no address, so the evidence is `not_configured` with `200`; a configured service that cannot supply its ready health document is `degraded` with `503`. Ready means the document the inference contract declares, not any object that says `"ready"`: the format, kind, model version, data hash, training instant, feature count and both thresholds are validated, and a body that merely claims readiness is degraded evidence. The address follows the TLS policy this service already applies to its broker: outside `APP_ENV=development` a plaintext `http` address is refused before anything is dialled, and a configured internal CA does not change that, so a refused address is never contacted. The inference service is never exposed directly, and nothing about the probe comes from the request.

### Reproducible synthetic scenarios

Six profiles cover mild, mixed, dry/windy, missing humidity, stale observations, and incomplete retrieval. Submit `{"zone_id":"05101","scenario_id":"mixed"}` with a fresh UUID idempotency key to select one; omit the scenario to preserve the fixed legacy fixture. The server assigns `evaluated_at` once and preserves it on retries; clients cannot supply that field. Job/batch history retains optional metadata without changing historical rows.

See [scenario contract, expected demonstration outcomes and proof limits](docs/synthetic-scenarios.md) and the [isolated verification harness](docs/synthetic-verification.md). All affected local services must rebuild together, with forward migrations jobs 003 and risk 007. In isolated disposable databases, fresh forward migrations and the full jobs and risk database suites plus `go vet` ran green under the `jobs_app`/`risk_app` service credentials, with both catalogues cross-referenced; earlier skipped or failed fixture runs remain recorded and are not retroactive passes. The isolated authenticated harness also ran green once (exit 0) against its own disposable Keycloak/RabbitMQ/PostGIS stack; its optional partial-retrieval probe was **SKIPPED** by default and the known advisories remain in [`docs/synthetic-verification.md`](docs/synthetic-verification.md). That disposable stack was separate from the existing local Compose stack, which was **not** rebuilt or upgraded **during that verification**; the operator stack was later recreated with `docker compose up -d --build` in L23. The React page has a scenario selector in the job submission view. Do not present these synthetic outputs as calibrated probabilities or model accuracy.

## Browser login (local demo)

The page is served from `http://localhost:4173`; see [`frontend/`](../frontend/README.md) to start it. Open it as `localhost`, never as `127.0.0.1`: to a browser those are different origins. Choose **Iniciar sesión con Keycloak**. Keycloak hosts the login page; FireWatch does not collect passwords. The browser uses the public `firewatch-demo` client with Authorization Code + PKCE S256. Access and ID tokens stay only in page memory. Logout clears both tokens and the private view, then sends the ID token only as the RP-Initiated Logout `id_token_hint` to end the Keycloak SSO session; the ID token is never sent to an API.

Because the page and the API are different origins, two settings must agree with each other:

- **`WEB_ORIGIN` on the gateway** must be exactly `http://localhost:4173`. It is the only origin the gateway sends CORS headers to. The match is exact, and with the variable unset the gateway sends no CORS headers at all, never a wildcard. `docker-compose.yml` sets it for the local demo, so the demo needs no `.env` change. Cross-origin responses from that origin also declare `Access-Control-Expose-Headers: X-Request-ID`. The header must be named explicitly because `X-Request-ID` is not a CORS-safelisted response header: without that declaration the browser hides it from page JavaScript, so an API error would keep the correlation id out of reach of the operator who has to quote it. `X-Request-ID` is the only non-safelisted response header the page reads. Preflights from that origin answer `GET, POST, OPTIONS`; the one addition is the personal alert-state write, where a preflight whose requested method is `PUT` and whose path is exactly `/v1/risk/alerts/{canonical UUID}/state` is also allowed `PUT`. Every sibling route, other verb, malformed or suffixed path and off-origin request keeps the original answer byte for byte, and the preflight admits a method rather than a caller: the actual `PUT` still passes the bearer gate unchanged.
- **The `firewatch-demo` client** must accept `http://localhost:4173/` as a redirect URI, `http://localhost:4173` as a web origin, and `http://localhost:4173/` as a post-logout redirect URI. The shipped realm import declares all three alongside the older `:8080` values, which are retained rather than replaced; nothing in this repository requires those older values any more.

A fresh realm import applies those values automatically. An already-initialized realm does not: Keycloak imports only when the realm does not already exist, so the running client keeps its previous URIs until they are changed by hand. The one-time, non-destructive Admin Console steps are in [`docs/keycloak-realm-setup.md`](docs/keycloak-realm-setup.md). Do not reimport or reset the realm, and do not alter its audience mapper or existing roles.

After a successful end-session, Keycloak's SSO cookie is ended and a new authorization grant is required. A subsequent login may still select the same account automatically if the browser or identity-provider session behavior chooses it; logout does not promise an account-switch screen.

## Development and tests

```sh
# From backend/: explicit module paths are needed in a multi-module workspace.
go test ./services/gateway/... ./services/jobs/... ./services/risk/... ./services/prevention/...
go vet ./services/gateway/... ./services/jobs/... ./services/risk/... ./services/prevention/...

# Real PostgreSQL/PostGIS tests, isolated from application databases.
docker compose --profile test run --build --rm jobs-test
docker compose --profile test run --build --rm risk-test
docker compose --profile test run --build --rm prevention-test
```

Repository integration tests skip unless `TEST_DATABASE_URL` points to the corresponding migrated test database. Compose provides separate `jobs_test` and `risk_test` databases; do not point these tests at operational data. Use the integration tests before the smoke demo to keep the demonstration history readable.

For independent builds, run `GOWORK=off go test ./...` from a service directory (PowerShell: `$env:GOWORK='off'; go test ./...`). Service-local `replace` directives resolve only the shared wire-contract module. They are also available inside each Docker build; `go.work` is excluded from images.

`Makefile` exposes `test`, `build SERVICE=jobs`, `up`, `down`, `logs SERVICE=risk`, `integration`, `demo`, `seed-demo` and `seed-demo-check`; its loop-based test target requires a POSIX shell. The direct commands above work on PowerShell.

## What is implemented and what comes next

Implemented: OIDC/JWT verification in gateway and services, role checks, bounded HTTP handling, SQL parameterization, per-service database credentials, transactional outbox/inbox, confirmed publishing, quorum queues, bounded retry and DLQ, terminal job-failure events and operator replay, reconnect, synthetic atomic batches, stale-state calculation, audit and JSON logs. The presentation slice adds a configurable HTTP/JSON ingestion provider with per-record validation, the 15-minute cycle with per-source freshness, a second deterministic classifier (`firewatch-rule-v2`) with a transactional model registry (activation and reversal), the `prevention` service with its browser view, and Prometheus metrics with latency, error-class and process signals in all four services, seven alert rules and a provisioned Grafana dashboard.

Next work units: the real observation source and its production validation ranges; the trained model and its scientific evaluation; distributed tracing; Alertmanager routing and monitoring in the Kubernetes manifests; image signing, registry promotion and an executed rollout. The 15-minute cycle and the preventive-action flow are implemented, not future work. Kubernetes manifests remain a configurable staging base, not an executed production rollout. See [architecture](docs/architecture.md), [verification evidence](docs/verification.md) and [deployment prerequisites](deploy/k8s/README.md).
