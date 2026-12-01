# LINKS_PROYECTO.md — FireWatch

One file with every access needed to verify this project. §9 of the final-delivery instructivo (`Referencias/01_Instructivo_Entrega_Final_Integrada_ITY1102.pdf`) asks for exactly that: «El archivo LINKS_PROYECTO.md debe centralizar todos los accesos» — the final application, the GitHub repository, the API and Swagger/OpenAPI, the monitoring dashboard, the technical capsule, the executive pitch, the user manual, and any other resource needed to verify the project.

Three rules decide what is written below.

- **Every address answers, or is a path in this repository.** Each public row carries the command that was run to check it and the answer it gave; each local row is an endpoint on the port the stack's own documentation gives it, and names what starts it. A hostname is never written because it looks like the one in a template.
- **A public address is derived from a deployment, not guessed.** Both hosts below are the ones a successful deployment run printed, and both are confirmed today against the deployed service: *Pitch VM CD* run `46493135119` printed `API:    https://api.34-176-126-138.sslip.io`, and a `curl` of that host's `/health/ready` answers `204`.
- **A gap is declared, not filled.** A resource that does not exist yet is a `PENDIENTE` row in §5 that says what must be filled and who owns it. A dashboard URL, a video link or a credential that has not been verified is still a gap, however much else is deployed. The one exception is an absence that is a decision rather than an omission, and **P3** records it as such: the pitch overlay deploys no monitoring, so there is no dashboard URL to fill.

The application and its API are deployed for the pitch, and that is what the demonstration now uses: Cloudflare Pages serves the page at the edge, and the backend runs on the pitch VM in a one-node `kind` cluster behind Caddy. §1 keeps the local stack because it is the fallback and the reproduction path, not because it is the environment. What is deployed is the **pitch** environment: it is not the production path ([`backend/deploy/k8s/README.md:9`](backend/deploy/k8s/README.md), «**It is not the production path.**»), and the production Go/No-Go is still unapproved ([`odd/tasks/v1-produccion.md`](odd/tasks/v1-produccion.md)).

What the deployment run left behind, in one paragraph, because every public row below cites it: at 2026-11-30T19:15:02Z, *Pitch VM CD* run `46493135119` finished `success` for `main` at `20fefdef9a0aecb229bd0b4e24ebdbf93bae7a1c`; its job *Deploy that SHA on the pitch VM* ran `up.sh` on the VM, rolled out `gateway`, `jobs`, `risk`, `prevention`, `inference` and `keycloak`, and its own edge check printed `answered 204` at 19:19:55Z. At 19:20:02Z, *Pitch Pages CD* run `46494049854` — triggered by that success, exactly as [`overlays/pitch/README.md`](backend/deploy/k8s/overlays/pitch/README.md) describes — published the same SHA and closed with `https://firewatch-pitch.pages.dev/ serves this build (743c7b93…) with status 200` at 19:21:41Z.

## 1. The local stack: the fallback and the reproduction path

Nothing below is required to use the public addresses: the local stack is how the system is reproduced on a machine, and it is the fallback if the deployed service is unreachable. From the repository root:

```sh
cd backend && python scripts/init_env.py && docker compose up -d --build && make seed-demo
cd ../frontend && npm install && npm run build:local && npm run serve
cd ../backend && docker compose --profile observability up -d   # adds Prometheus and Grafana
```

The first command writes `backend/.env` and refuses to overwrite an existing one; every local credential lives there and is never printed into a capture. `make seed-demo` is what puts the two demonstration communes on the map.

| Local endpoint | What answers there | Documented in |
| --- | --- | --- |
| `http://localhost:4173` | The browser application. Open it as `localhost`, never `127.0.0.1` | [`frontend/README.md`](frontend/README.md) |
| `http://localhost:8080` | The API gateway. API only: `GET /` is `404`; `/health/live`, `/health/ready` and `/metrics` answer | [`backend/README.md`](backend/README.md) |
| `http://localhost:8081` | Keycloak: the login page, the `firewatch` realm, the admin console | [`backend/README.md`](backend/README.md) |
| `http://localhost:15672` | RabbitMQ management | [`backend/README.md`](backend/README.md) |
| `http://localhost:9090` | Prometheus, under the `observability` profile | [`backend/README.md`](backend/README.md) |
| `http://localhost:3000` | Grafana, under the `observability` profile | [`backend/README.md`](backend/README.md) |

## 2. The accesses §9 requires

| §9 entry | Where it is | How to verify it | Status |
| --- | --- | --- | --- |
| Final application (`Aplicación final`) | `https://firewatch-pitch.pages.dev/` — Cloudflare Pages, project `firewatch-pitch` | `curl -sS -o /dev/null -w '%{http_code}\n' https://firewatch-pitch.pages.dev/` answers `200`. The CSP served with that page names `connect-src https://api.34-176-126-138.sslip.io https://auth.34-176-126-138.sslip.io`, which is how the deployed build proves which API it was built against | Available. Published 2026-11-30T19:21:41Z by *Pitch Pages CD* run `46494049854`, which verified the domain serves its own build. The credentials to sign in are **P1** |
| GitHub repository | `https://github.com/risaavedraf/firewatch` | `git remote -v` shows it as `origin`; clone it | Available. Whether an evaluator can open it without an invitation is a GitHub-side setting this file does not assert |
| API | `https://api.34-176-126-138.sslip.io` — the gateway, behind Caddy on the pitch VM | `curl -sS -o /dev/null -w '%{http_code}\n' https://api.34-176-126-138.sslip.io/health/ready` answers `204`; `/health/live` answers `204`; `GET /` answers `404` because the gateway is API only; `GET /v1/risk/latest?zone_id=valparaiso-demo` without a token answers `401` | Available. Deployed by *Pitch VM CD* run `46493135119` for main at `20fefdef…`, whose own check answered `204` at 2026-11-30T19:19:55Z |
| Login and identity | `https://auth.34-176-126-138.sslip.io/realms/firewatch` — Keycloak, same VM, same Caddy | `curl -sS https://auth.34-176-126-138.sslip.io/realms/firewatch/.well-known/openid-configuration` answers `200` and its `issuer` is that exact URL | Available. `/admin` answers `404` on purpose: the console is reached through the SSH tunnel in [`overlays/pitch/README.md`](backend/deploy/k8s/overlays/pitch/README.md), never publicly |
| Swagger/OpenAPI | [`backend/contracts/openapi/firewatch-v1.yaml`](backend/contracts/openapi/firewatch-v1.yaml) and [`inference-v1.yaml`](backend/contracts/openapi/inference-v1.yaml) | Open the file: it is an OpenAPI 3 document, versioned with the code | The contract is available; no interactive Swagger UI is served by anything in the stack: **P2** |
| Monitoring dashboard | `https://grafana.34-176-126-138.sslip.io` — Grafana in the pitch VM's `monitoring` namespace, serving the dashboard [`firewatch-overview.json`](backend/deploy/local/grafana/dashboards/firewatch-overview.json) provisioned from files and scraping the six Services of that cluster | `curl -sS -o /dev/null -w '%{http_code}\n' https://grafana.34-176-126-138.sslip.io/login` must answer `200`; in the UI, *Status → Targets* lists six targets and the `FireWatch — operación` dashboard's *Servicios que responden* row shows them. Sign in as `admin`; the password is in the `grafana-admin` Secret of namespace `monitoring`, never in this repository | **Deployed by the overlay, not yet observed answering: P3.** The pitch overlay renders Prometheus and Grafana, the panel's Ingress and the third `Caddyfile` site that serves this host, and `up.sh` derives the host from the same static IP as `api.` and `auth.`; what no machine in this repository can observe is the URL answering, because the run that serves it is the next *Pitch VM CD*. The local row in §1 is still the Compose `observability` profile |
| Technical capsule | `videos/Capsula_Tecnica.mp4` | The file is absent | **P4** |
| Technical capsule deck | [`presentacion_capsula/PPT_Capsula_Tecnica.pdf`](presentacion_capsula/PPT_Capsula_Tecnica.pdf) — 14 pages at 960×540 pt, 16:9 | Open the file, or read the export out of it: `grep -a -o '/MediaBox \[[^]]*\]' presentacion_capsula/PPT_Capsula_Tecnica.pdf` answers `[0 0 960 540]` and `grep -a -o '/Count 14' presentacion_capsula/PPT_Capsula_Tecnica.pdf` answers `/Count 14` | Available. Exported 2026-11-30 from `presentacion_capsula/PPT_Capsula_Tecnica.html`, the deck beside it; `/CreationDate (D:20261130203705+00'00')` records the export. The capsule video that threads through it is still **P4** |
| Executive pitch | `videos/Pitch_2_Minutos.mp4` | The file is absent | **P5** |
| User manual | `videos/Manual_Usuario.mp4` | The file is absent | **P6** |

## 3. The media names are fixed

§9 prescribes the four file names and the delivery is checked against them. The directories exist and are empty, so the tree is complete before the files arrive; recording, editing and exporting are not part of this file.

| §9 path | What §6–§8 asks of it | State |
| --- | --- | --- |
| `videos/Capsula_Tecnica.mp4` | 8–10 minutes, alternating the deck with evidence from the running system | Not recorded: **P4** |
| `videos/Pitch_2_Minutos.mp4` | maximum 2 minutes, addressed to the mandante | Not recorded: **P5** |
| `videos/Manual_Usuario.mp4` | 3–5 minutes, for a non-technical user | Not recorded: **P6** |
| `presentacion_capsula/PPT_Capsula_Tecnica.pdf` | the deck the capsule threads through | Exported 2026-11-30: 14 pages at 960×540 pt |

## 4. Other resources needed to verify the project

| Resource | Where |
| --- | --- |
| What the project is, what it requires and how it runs | [`README.md`](README.md) |
| Backend: ports, API walkthrough, observability, limits | [`backend/README.md`](backend/README.md) |
| Frontend: layout, origins, CSP, quality gates, what is not verified | [`frontend/README.md`](frontend/README.md) |
| Architecture and delivery boundaries | [`backend/docs/architecture.md`](backend/docs/architecture.md) |
| Where every state lives, and what is missing | [`odd/README.md`](odd/README.md) and [`odd/tasks/README.md`](odd/tasks/README.md) |
| Automated tests, browser | [`frontend/tests/`](frontend/tests/); `cd frontend && npm test` |
| Automated tests, services | `cd backend && go test ./services/gateway/... ./services/jobs/... ./services/risk/... ./services/prevention/...`; the PostgreSQL-backed suites run with `docker compose --profile test run --build --rm jobs-test`, and likewise for `risk-test` and `prevention-test` |
| CI/CD | [`.github/workflows/`](.github/workflows/): one workflow per service module (`gateway`, `jobs`, `risk`, `prevention`, `inference`), plus `frontend.yml`, `training.yml` and `integration.yml`. `pitch-main-ci.yml` is the CI the pitch gate reads; `pitch-vm-cd.yml` with `pitch-pages-cd.yml` is the CD pair, and both ran end to end on `main` on 2026-11-30 — runs `46493135119` and `46494049854`, the second triggered by the first |
| Model and data | [`backend/training/`](backend/training/) holds the training code, the sample data and the provenance of the delivered CSVs ([`PROVENANCE.md`](backend/training/tests/fixtures/delivered/PROVENANCE.md)). The classifier the local stack runs is the rule `firewatch-rule-v2`; the package's own training work is a measurement rehearsal whose output may never be registered or activated, and the trained model remains pending |
| Geospatial provenance and its DIFROL restriction | [`backend/contracts/gen/geo/valparaiso-comunas.provenance.json`](backend/contracts/gen/geo/valparaiso-comunas.provenance.json) |
| Deployment | [`backend/deploy/`](backend/deploy/): Compose files, the Kubernetes base and its `local`, `pitch` and `delivery` overlays, and the load scripts. The **pitch** overlay is deployed: run `46493135119` ran `up.sh` on the VM, and its read-only pass — `rollout status` on the five deployments, `answered 204` at the edge, and the CA certificate pin checked before and after — closed with `==> done: 20fefdef…`. Production is still `overlays/delivery` on GKE, and it is not provisioned |
| The §9 documentation tree | [`docs/`](docs/): `docs/arquitectura/`, `docs/diagramas/` and `docs/evidencias/` exist and are empty. What documents architecture, diagrams and evidence today is [`backend/docs/`](backend/docs/) and [`odd/`](odd/README.md) |
| The integrated technical report | `docs/Informe_Tecnico_Final.pdf` — not in this repository: **P7** |

## 5. PENDIENTE

Each row names what has to be written, where it goes, who owns it, and the reason it cannot be written from this repository today. Nothing in this file is satisfied by writing a plausible address: **P1** is a value that lives on the VM alone, **P2** and **P4**–**P7** are produced artefacts, and **P3** is a check that only the cluster can answer — the monitor is part of the overlay now, and what is missing is the run that serves it. The two addresses that were a deployment decision are no longer pending: they are in §2, with the run that produced them.

| ID | What must be filled | Where it goes | Who | Why it is pending |
| --- | --- | --- | --- | --- |
| **P1** | The demonstration credentials §10 requires: the two demo accounts and their passwords | §2, row *Final application*, next to the URL | The delivery owner: the passwords live in the `pitch-demo-users` Secret on the VM, not in this repository | The usernames are documented (`demo-admin` and `demo-viewer`, [`overlays/pitch/README.md`](backend/deploy/k8s/overlays/pitch/README.md)) and the application is deployed, but the passwords were not read when this file was written, because `kubectl -n firewatch get secret pitch-demo-users -o jsonpath='{.data.DEMO_ADMIN_PASSWORD}' \| base64 -d` needs the VM's cluster and the machine this file was written on has no access to it. A sign-in with those accounts against the deployed realm is therefore also unverified |
| **P2** | A served Swagger/OpenAPI UI, or a Postman collection committed to the repository | §2, row *Swagger/OpenAPI* | Whoever records the technical capsule | No process in the stack serves a UI: the two contracts are files, and §6 of the instructivo asks the capsule to show the API screen, as Swagger or as Postman |
| **P3** | The live confirmation of the dashboard: that `https://grafana.34-176-126-138.sslip.io/login` answers and that the six targets are `up` on the VM | §2, row *Monitoring dashboard* | Whoever runs the next *Pitch VM CD* and reads the cluster: `kubectl -n monitoring get pods`, then *Status → Targets* in the panel | The pitch overlay **does** deploy Prometheus and Grafana now — it renders both workloads, the dashboard's Ingress, and the third `Caddyfile` site, and the old text of this row («the pitch overlay deploys no monitoring, so no public dashboard URL exists to write») no longer holds. What is still missing is the observation, not the URL: this file was written on a machine with no access to the VM's cluster, so the `/login` answer and the six `up` targets are `T6` of [`odd/tasks/pitch-observability.md`](odd/tasks/pitch-observability.md), to be captured after that run. Prometheus is deliberately not published: its UI has no authentication at all, so it stays ClusterIP and is read through Grafana |
| **P4** | `videos/Capsula_Tecnica.mp4` | `videos/` | Whoever records the capsule | Not recorded |
| **P5** | `videos/Pitch_2_Minutos.mp4` | `videos/` | Whoever records the pitch | Not recorded |
| **P6** | `videos/Manual_Usuario.mp4` | `videos/` | Whoever records the manual | Not recorded |
| **P7** | `docs/Informe_Tecnico_Final.pdf` | `docs/` | The team member who owns the integrated report; it is outside this repository | The report is being finished by another team member and has not been delivered into the repository |

The working record of this scaffolding is [`odd/tasks/presentaciones-finales.md`](odd/tasks/presentaciones-finales.md): `L4` is the decision that the presentation ran on the local stack because the VM path had never been executed, and `L5` is the correction that supersedes it once the path had run.

**Corrected 2026-11-30:** the VM path has run, so that reason no longer holds and `L5` is no longer conditional. *Pitch VM CD* run `46493135119` finished `success` for `main` at 19:15:02Z, with `rollout status` green on `gateway`, `jobs`, `risk`, `prevention` and `inference` and its edge check answering `204`; the success triggered *Pitch Pages CD* run `46494049854`, which published `https://firewatch-pitch.pages.dev/` at 19:20:02Z. The demonstration's primary path is therefore the deployed service in §2, and the local stack is the fallback. The dated record of that correction is [`L5`](odd/tasks/presentaciones-finales.md); the deployment document corrected in the same pass is [`backend/deploy/k8s/overlays/pitch/CD.md`](backend/deploy/k8s/overlays/pitch/CD.md), and none of its five evidence rows moved — they still have no §Paso 3 capture.
