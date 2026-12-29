# FireWatch

FireWatch is a demonstration web system for wildfire **prevention work** in Chile's Valparaíso Region. It helps a team see commune-level risk, turn that reading into preventive actions, record field observations, and keep an auditable history of what was published and decided.

The product thesis on the sign-in screen is: predicting risk is not the gap; executing and verifying the prevention work is. FireWatch does **not** estimate real wildfire risk today. The running stack uses demonstration data, and the repository states that limit in the application, the backend, and the final report.

**Live demonstration:** [https://firewatch-pitch.pages.dev/](https://firewatch-pitch.pages.dev/)

The public page is the pitch deployment recorded in [`LINKS_PROYECTO.md`](LINKS_PROYECTO.md). Sign-in uses the identity provider of that environment. The demonstration usernames documented for that realm are `demo-admin` and `demo-viewer`; their passwords are **not** in this repository (`LINKS_PROYECTO.md` pending item P1). Local credentials are generated on each machine and are also not published here.

## The problem

Wildfire prevention in Valparaíso needs more than a risk score. After a reading exists, someone still has to inspect dry vegetation, clear it, check that the work was done, and leave a record. The final report frames FireWatch as support for prevention and territorial review: consultation of a map, variables, history, alerts and infrastructure, with every result tied to place, date and provenance.

The sign-in screen cites 570 wildfire reports and 2,400 hectares affected in the last season in the Valparaíso Region, and states that FireWatch does not calculate those figures.

## Intended users

The final report names three application roles, issued through Keycloak:

- **viewer** — consult the map, history and related readings
- **analista** — analyse results
- **admin** — administer access, request processing, and approve operational changes

The expected beneficiaries named in the report are prevention and territorial-management teams in Valparaíso. The pitch script also describes the municipality, the brigade and the client as the people who need priority, order and evidence. FireWatch is not an official alert service and does not replace CONAF, SENAPRED, firefighters or the municipal authority.

## What was built

The repository contains a working demonstration, not a production predictor:

- A React + TypeScript browser application with twelve views, including territory map, executive panel, preventive actions, field observations, history, zone comparison, counterfactual simulator, alerts, audit, sources and asynchronous jobs.
- An authenticated HTTP API behind a gateway, with separate Go services for jobs, risk, prevention and inference.
- Asynchronous processing through RabbitMQ, PostgreSQL/PostGIS storage, a 15-minute ingestion cycle, synthetic batch publication, model-version activation, preventive-action workflow, history, audit and Prometheus metrics.
- Commune boundaries for the 38 communes of Valparaíso from the official MOP/IDE Chile DPA layer. The published risk readings themselves are demonstration data.
- A local Docker Compose stack, Kubernetes manifests, and a pitch deployment: the page on Cloudflare Pages and the API on a one-node `kind` cluster.

## Screenshots

Captured from the local demonstration after `make seed-demo`, signed in as `demo-admin`.

![FireWatch sign-in screen](docs/images/firewatch-signin.png)

![FireWatch territory view for Valparaíso](docs/images/firewatch-territorio.png)

## Stack

| Layer | Technology |
| --- | --- |
| Browser application | React 19, TypeScript, Vite |
| Identity | Keycloak (OIDC, Authorization Code + PKCE) |
| API and services | Go: gateway, jobs, risk, prevention, inference |
| Data | PostgreSQL / PostGIS |
| Messaging | RabbitMQ |
| Local runtime | Docker Compose, Python scripts |
| Deployment artefacts | Kubernetes manifests; pitch overlay on `kind`; production GKE path documented and not executed |
| Observability (local) | Prometheus and Grafana under the Compose `observability` profile |

## Limitations

- The backend uses demonstration data only. It does not estimate real wildfire risk.
- No real meteorological observation source is configured. Weather is not integrated.
- A trained model on real fire outcomes is still pending. Synthetic training measurements, where they exist, measure the generator, not the phenomenon.
- The pitch environment is a demonstration deployment, not the production path. GKE is documented and was not provisioned for this delivery.
- The commune map is a derived cartographic product and is declared **not validated** by DIFROL.
- Production approval is not claimed. The Go/No-Go record signs the academic v1.0 delivery, not production fitness.

## Run the local demonstration

The browser page and the API are separate. The gateway is API-only and answers `404` on `/`.

### Prerequisites

- Docker with Compose, running Linux containers
- Python 3
- Node.js and npm
- `make`, for `make seed-demo`

Go is needed only for native backend development; see [`backend/README.md`](backend/README.md).

### 1. Start the backend

From the repository root:

```sh
cd backend
python scripts/init_env.py
docker compose up -d --build
python scripts/smoke.py
make seed-demo
```

`python scripts/init_env.py` writes `backend/.env` with random local credentials and refuses to overwrite an existing file. On a checkout that already has `.env`, skip that command. `make seed-demo` publishes the demonstration communes the map needs: two batches for Valparaíso (`05101`) and one for Viña del Mar (`05109`). The Makefile target invokes `python`; that command must be on `PATH`.

The API is then at `http://localhost:8080`. Keycloak is at `http://localhost:8081`.

### 2. Start the frontend

`npm run build` is the production build. It requires `VITE_GATEWAY_ORIGIN`, `VITE_ISSUER` and `VITE_REDIRECT_URI`, and fails without them. For the local demonstration use `npm run build:local`, which resolves the localhost origins.

```sh
cd frontend
npm install
npm run build:local
npm run serve
```

Open **`http://localhost:4173`**. Use `localhost`, never `127.0.0.1`: Keycloak and the gateway register the `localhost:4173` origin, and a browser treats the two spellings as different origins.

For day-to-day UI work, `npm run dev` also serves `http://localhost:4173`. The built path above is the one that sends the documented Content Security Policy.

### 3. Sign in locally

1. Open `http://localhost:4173`.
2. Choose **Iniciar sesión**. FireWatch does not collect the password; Keycloak does.
3. Sign in with a local demonstration account:
   - `demo-admin` — password in `backend/.env` as `DEMO_ADMIN_PASSWORD`
   - `demo-viewer` — password in `backend/.env` as `DEMO_VIEWER_PASSWORD`
   - `demo-analista` — password in `backend/.env` as `DEMO_ANALISTA_PASSWORD`
4. After sign-in, open Territorio and select a seeded commune such as Valparaíso.

Do not commit `backend/.env`. The local passwords are generated per machine and are not public demo credentials.

## Team

This is a team project for ITY1102, Equipo 3, Sede Valparaíso, sección 001D. The final report names the teacher as Elizabeth Alina Chicata Castro.

| Name | What the repository documents |
| --- | --- |
| Roberto Armijo | Named as a member of Equipo 3 in the final report and in the course references |
| Miguel Calderón | Named as a member of Equipo 3; recorded as incident commander on 2026-11-30 |
| Ricardo Saavedra | Named as a member of Equipo 3; recorded as team lead / project owner, and as AI Security Officer on 2026-11-30 |

Git history on this repository also contains commits authored as Ricardo Saavedra F (`risaavedraf`) and as Lukas / LUKAS. The GitHub collaborators on `risaavedraf/firewatch` are `risaavedraf`, `Lapplanda` and `micalderons`. The repository does not document a mapping from those extra Git identities onto course roles, so none is inferred here.

Individual internship roles are not written in the repository and still need to be filled in by each contributor.

## Documentation

- [Delivery index](docs/README.md)
- [Access list: live URLs, local ports, videos, pending items](LINKS_PROYECTO.md)
- [Final integrated report (PDF, 15 pages)](docs/Informe_Final_FireWatch_ITY1102.pdf)
- [Backend: run, API walkthrough and limits](backend/README.md)
- [Frontend: the page and how to run it](frontend/README.md)
- [Architecture and delivery boundaries](backend/docs/architecture.md)
- [HTTP contract](backend/contracts/openapi/firewatch-v1.yaml)
- [Keycloak realm setup](backend/docs/keycloak-realm-setup.md)
- [Kubernetes deployment base](backend/deploy/k8s/README.md)
- [Pitch demo on one VM](backend/deploy/k8s/overlays/pitch/README.md)
- [Pitch, user-manual and technical-capsule videos (Google Drive)](https://drive.google.com/drive/folders/1i5wACND4CYErL6CDnh1NGR2cSCif5oX2?usp=sharing)
- [Technical capsule deck](presentacion_capsula/PPT_Capsula_Tecnica.pdf)
- [Original project references](Referencias/)

The three delivery videos are **not** committed under `videos/`. That directory only keeps a placeholder. Use the Drive folder above.

## Delivery status

`main` at the start of this documentation update was `3b0f1cd` (2026-12-01), after the pitch deployment of 2026-11-30 and the committed final report. The older note that treated `ef686c0` (2026-10-18) as the current baseline is historical: that commit is the merge of PR #41, not the present tree.

The integrated report [`docs/Informe_Final_FireWatch_ITY1102.pdf`](docs/Informe_Final_FireWatch_ITY1102.pdf) is in version control. The demonstration still uses synthetic inputs. Real observation sources, a validated predictive model, DIFROL review of the cartography, and a production GKE rollout remain open. See the [documentation map](odd/README.md) and the [task index](odd/tasks/README.md) for the detailed delivered/missing state.

## Course delivery mapping

The final-delivery instructivo prescribes its own tree (§9): `README.md`, `LINKS_PROYECTO.md`, `src/`, `model/`, `data/`, `tests/`, `deployment/`, `docs/`, `videos/` and `presentacion_capsula/`. This repository keeps `backend/` and `frontend/` instead, and does not reshape itself to match: those two paths are what Docker Compose, the Kubernetes manifests and CI read. Each prescribed entry maps as follows.

| Prescribed (§9) | Where it lives here |
| --- | --- |
| `README.md` | [`README.md`](README.md) |
| `LINKS_PROYECTO.md` | [`LINKS_PROYECTO.md`](LINKS_PROYECTO.md) — every access, and every gap declared as `PENDIENTE` |
| `src/` | [`backend/`](backend/README.md) and [`frontend/`](frontend/README.md) |
| `model/` | [`backend/training/`](backend/training/) |
| `data/` | `data/`, which is **not in version control**: its CSVs are the delivered sources excluded by `.gitignore`, and the versioned reference is [`PROVENANCE.md`](backend/training/tests/fixtures/delivered/PROVENANCE.md) |
| `tests/` | the per-service trees under `backend/services/*`, plus [`backend/training/tests/`](backend/training/tests/) and [`frontend/tests/`](frontend/tests/) |
| `deployment/` | [`backend/deploy/`](backend/deploy/) — Compose files, the Kubernetes base and its overlays, and the load scripts |
| `docs/` | [`docs/README.md`](docs/README.md) is the delivery index; the integrated report is [`docs/Informe_Final_FireWatch_ITY1102.pdf`](docs/Informe_Final_FireWatch_ITY1102.pdf) (15 pages, committed); the architecture sources live in [`backend/docs/`](backend/docs/architecture.md) |
| `docs/arquitectura/`, `docs/diagramas/`, `docs/evidencias/` | each folder has a README that maps sources without copying them: [`arquitectura`](docs/arquitectura/README.md) (arc42 and C4), [`diagramas`](docs/diagramas/README.md) (report figures 1–4) and [`evidencias`](docs/evidencias/README.md) (what each evidence proves and its limit) |
| `videos/` | the recordings are shared in the [delivery folder](https://drive.google.com/drive/folders/1i5wACND4CYErL6CDnh1NGR2cSCif5oX2?usp=sharing). Local copies are untracked and above 100 MiB, so this repository does not link them as files. Documented durations: pitch 1:58, user manual 3:22, technical capsule 9:55. Only the durations were verified, not the content. The §9 names stay fixed in [`LINKS_PROYECTO.md`](LINKS_PROYECTO.md) §3 |
| `presentacion_capsula/` | [`presentacion_capsula/`](presentacion_capsula/) — `PPT_Capsula_Tecnica.pdf`, 14 pages at 960×540 pt, exported 2026-11-30 from the HTML deck beside it; the deck supports the capsule and is not the video |

## Geospatial provenance and DIFROL restriction

The boundary cartography served by the risk service is the 38 communes of Valparaiso from the official DPA layer of MOP/IDE Chile. Its row of the traceability table is the versioned artifact [`backend/contracts/gen/geo/valparaiso-comunas.provenance.json`](backend/contracts/gen/geo/valparaiso-comunas.provenance.json), written by [`backend/scripts/fetch_comunas.py`](backend/scripts/fetch_comunas.py); the derived product is [`backend/contracts/gen/geo/valparaiso-comunas.geojson`](backend/contracts/gen/geo/valparaiso-comunas.geojson). A regression test fails if this section and that artifact stop matching.

| Field | Value |
| --- | --- |
| `provider` | `MOP - IDE Chile (SERVICIO_DPA, capa Comunas)` |
| `endpoint` | `https://rest-sit.mop.gob.cl/arcgis/rest/services/INTEROP/SERVICIO_DPA/MapServer/1/query?where=CUT_REG%3D%2705%27&outFields=CUT_COM,COMUNA,PROVINCIA,CUT_PROV&returnGeometry=true&outSR=4326&f=json` |
| `query_sha256` | `9bef5bd58006f9053c3d6603b622a0064f721cd33213e10fe8619adf324b4a4f` |
| `retrieved_at` | `2026-10-11T18:42:42+00:00` |
| `cutoff_at` | `2026-10-11T18:42:42+00:00` |
| `source_format` | `Esri JSON` |
| `derived_format` | `GeoJSON (RFC 7946)` |
| `attribution` | `Subsecretaria de Desarrollo Regional y Administrativo (SUBDERE), Instituto Geografico Militar (IGM) e Instituto Nacional de Estadisticas (INE)` |
| `restriction` | `las publicaciones y productos derivados de esta cartografia deben ser revisadas y validadas por DIFROL.` |
| `restriction_source` | `Metadatos del servicio INTEROP/SERVICIO_DPA, capa Comunas (MapServer/1) de IDE Chile: https://rest-sit.mop.gob.cl/arcgis/rest/services/INTEROP/SERVICIO_DPA/MapServer/1?f=json` |

The service publishes no cutoff date: `cutoff_at` is set identical to `retrieved_at` and no other value is estimated.

Attribution, verbatim from the service metadata: «Subsecretaria de Desarrollo Regional y Administrativo (SUBDERE), Instituto Geografico Militar (IGM) e Instituto Nacional de Estadisticas (INE)».

Restriction, verbatim from the service metadata: «las publicaciones y productos derivados de esta cartografia deben ser revisadas y validadas por DIFROL.»

Restriction source, the metadata record that carries it: «Metadatos del servicio INTEROP/SERVICIO_DPA, capa Comunas (MapServer/1) de IDE Chile: https://rest-sit.mop.gob.cl/arcgis/rest/services/INTEROP/SERVICIO_DPA/MapServer/1?f=json».

No external DIFROL authority review or validation is claimed. The communal boundary map is a derived product, so DIFROL review and validation remains an external condition for production; until that record exists, the cartography is declared **not validated**.
