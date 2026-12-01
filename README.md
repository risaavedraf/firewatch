# FireWatch

Two parts, deliberately separate:

- [`backend/`](backend/README.md) — the executable slice: authenticated job submission, asynchronous processing through RabbitMQ, a 15-minute ingestion cycle with per-record validation, synthetic PostGIS batch publication, preventive actions, model-version activation, history, audit and Prometheus metrics.
- [`frontend/`](frontend/README.md) — the browser page, served on its own origin and calling the backend API.

### Where the prescribed delivery structure lives

The final-delivery instructivo prescribes its own tree (§9): `README.md`, `LINKS_PROYECTO.md`, `src/`, `model/`, `data/`, `tests/`, `deployment/`, `docs/`, `videos/` and `presentacion_capsula/`. This repository keeps `backend/` and `frontend/` instead, and does not reshape itself to match: those two paths are what Docker Compose, the Kubernetes manifests and CI read, so moving them would break the delivery rather than document it. Each prescribed entry maps as follows.

| Prescribed (§9) | Where it lives here |
| --- | --- |
| `README.md` | [`README.md`](README.md) |
| `LINKS_PROYECTO.md` | [`LINKS_PROYECTO.md`](LINKS_PROYECTO.md) — every access, and every gap declared as `PENDIENTE` |
| `src/` | [`backend/`](backend/README.md) and [`frontend/`](frontend/README.md) |
| `model/` | [`backend/training/`](backend/training/) |
| `data/` | `data/`, which is **not in version control**: its CSVs are the delivered sources excluded by `.gitignore`, and the versioned reference is [`PROVENANCE.md`](backend/training/tests/fixtures/delivered/PROVENANCE.md) |
| `tests/` | the per-service trees under `backend/services/*`, plus [`backend/training/tests/`](backend/training/tests/) and [`frontend/tests/`](frontend/tests/) |
| `deployment/` | [`backend/deploy/`](backend/deploy/) — Compose files, the Kubernetes base and its overlays, and the load scripts |
| `docs/` | [`docs/README.md`](docs/README.md) is the delivery index; the integrated report is [`docs/Informe_Final_FireWatch_ITY1102.pdf`](docs/Informe_Final_FireWatch_ITY1102.pdf) — 15 pages, present locally only — and the architecture sources live in [`backend/docs/`](backend/docs/architecture.md) |
| `docs/arquitectura/`, `docs/diagramas/`, `docs/evidencias/` | each folder has a README that maps sources without copying them: [`arquitectura`](docs/arquitectura/README.md) (arc42 and C4), [`diagramas`](docs/diagramas/README.md) (report figures 1–4) and [`evidencias`](docs/evidencias/README.md) (what each evidence proves and its limit) |
| `videos/` | [`videos/`](videos/) — three recordings are shared in the [delivery folder](https://drive.google.com/drive/folders/1i5wACND4CYErL6CDnh1NGR2cSCif5oX2?usp=sharing) and their local copies are untracked, above 100 MiB: [`Firewatch-pitch.mp4`](videos/Firewatch-pitch.mp4) (1:58), [`Firewatch-manual_de_usuario.mp4`](videos/Firewatch-manual_de_usuario.mp4) (3:22) and [`Firewatch-capsula_tecnica.mp4`](videos/Firewatch-capsula_tecnica.mp4) (9:55). Only the durations are verified, not the content. The §9 names stay fixed in [`LINKS_PROYECTO.md`](LINKS_PROYECTO.md) §3 |
| `presentacion_capsula/` | [`presentacion_capsula/`](presentacion_capsula/) — `PPT_Capsula_Tecnica.pdf`, 14 pages at 960×540 pt, exported 2026-11-30 from the HTML deck beside it; the deck supports the capsule and is not the video |

## Running the local demonstration

```sh
cd backend
python scripts/init_env.py
docker compose up -d --build
python scripts/smoke.py
```

That starts the API on `http://localhost:8080`. It does **not** open a web page: the gateway is API only and answers `404` on `/`. Start the page separately — it is a Vite build, so it must be built before it is served — and open `http://localhost:4173`:

```sh
cd frontend
npm install
npm run build   # serve.mjs serves dist/, so build first
npm run serve
```

Open it as `localhost`, never as `127.0.0.1`. The identity provider and the gateway both have the `localhost:4173` origin registered, and a browser treats the two spellings as different origins.

## Documentation

- [Delivery index: what is versioned, local and pending](docs/README.md)
- [Backend: run, API walkthrough and limits](backend/README.md#quick-start)
- [Frontend: the page and how to run it](frontend/README.md)
- [Architecture and delivery boundaries](backend/docs/architecture.md)
- [HTTP contract](backend/contracts/openapi/firewatch-v1.yaml)
- [Keycloak realm setup for the separated frontend](backend/docs/keycloak-realm-setup.md)
- [Kubernetes deployment base](backend/deploy/k8s/README.md)
- [Pitch demo on one VM: the VM deployment path](backend/deploy/k8s/overlays/pitch/README.md)
- [Original project references](Referencias/)

The current backend uses demonstration data only. It does not estimate real wildfire risk.

**Delivery status (2026-10-18).** The presentation delivery landed on `main` at `f509666` (PR #31, issue #30): ingestion cycle, model v2, preventive actions and browser login. The local monitoring wave followed in PRs #33–#35, so the current `main` baseline is `ef686c0` (the PR #41 merge). The trained model and real data sources are still pending. See the [documentation map](odd/README.md) for where each state lives, and the [task index](odd/tasks/README.md) for the delivered/missing state and its limits.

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
