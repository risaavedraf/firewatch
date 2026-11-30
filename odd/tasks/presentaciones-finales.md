# Presentation delivery scaffolding — the links file, the §9 tree and the fixed media names

**Objetivo:** create the delivery scaffolding the final instructivo requires and the repository does not have — `LINKS_PROYECTO.md` at the root, the §9 directories, and the root README's map from the prescribed tree to this one — without recording a single address, video or deck that does not exist, and leave the recording and export work as gaps with an owner.
**Rama / alcance:** `dev`, working tree only — `LINKS_PROYECTO.md`, `README.md`, this document, and one `.gitkeep` in each of `docs/`, `docs/arquitectura/`, `docs/diagramas/`, `docs/evidencias/`, `videos/` and `presentacion_capsula/`. No branch, commit, tag or push; no script, deck or recording; nothing under `backend/`, `frontend/` or `data/` touched.

## Specs

**S1 — The request, verbatim.**

> «el informe no lo hago yo, lo tiene otro compañero y ya está casi terminado, luego te lo mando para revisarlo y terminarlo si es necesario
> dime que necesitamos hacer, creo que son videos y cosas así»

Read for what it authorises: the report is somebody else's, so this unit must point at it without pretending to hold it; and the answer to «qué necesitamos hacer» is a list of artefacts with a name, not a paragraph of advice.

**S2 — One file centralises the §9 accesses, and invents none.** `LINKS_PROYECTO.md` at the repository root covers the eight accesses §9 lists — final application, GitHub repository, API and Swagger/OpenAPI, monitoring dashboard, technical capsule, executive pitch, user manual, and other resources needed to verify the project. Every address in it is either the repository's own `origin` or a local endpoint on the port [`backend/README.md`](../../backend/README.md) and [`frontend/README.md`](../../frontend/README.md) document. A resource that does not exist yet is a `PENDIENTE` row naming what must be filled and who owns it; no hostname, tunnel URL, Cloudflare Pages domain or video link is anticipated.

**S3 — The §9 tree exists, additively.** `docs/`, `docs/arquitectura/`, `docs/diagramas/`, `docs/evidencias/`, `videos/` and `presentacion_capsula/` exist, with a `.gitkeep` where the directory would otherwise be empty. `src/`, `model/`, `data/`, `tests/` and `deployment/` are **not** created and nothing is moved: `backend/` and `frontend/` are the paths Compose, the Kubernetes manifests and CI read, and moving them would break the delivery rather than document it.

**S4 — The README says where each prescribed entry lives.** The root README, in the section that already discusses the layout, carries a short table mapping every §9 entry to its real location — `src/` → `backend/` + `frontend/`, `deployment/` → `backend/deploy/`, `tests/` → the per-service trees plus `frontend/tests/`, `model/` → `backend/training/`, `data/` → `data/`, and the three documentation directories. No restructuring, no new marketing section.

**S5 — The §9 media names are fixed and stated.** `videos/Capsula_Tecnica.mp4`, `videos/Pitch_2_Minutos.mp4`, `videos/Manual_Usuario.mp4` and `presentacion_capsula/PPT_Capsula_Tecnica.pdf`, spelled as §9 spells them, named in `LINKS_PROYECTO.md` so nobody renames them while recording.

## Tasks

| ID | Task | Spec | State |
| --- | --- | --- | --- |
| T1 | Extract §9 and §10 of the instructivo and read them, rather than summarising the delivery from the request | S2 | done |
| T2 | Write `LINKS_PROYECTO.md`: the eight accesses, the local endpoints they resolve to, and §5 `PENDIENTE` | S2, S5 | done |
| T3 | Create the six §9 directories with `.gitkeep` | S3 | done |
| T4 | Add the prescribed-tree map to the root README | S4 | done |
| T5 | Record the decisions and the gaps in this document, including the local-stack decision | S1 | done |

## Log

- **L1 — What the repository had, and what it did not.** Read before writing: `README.md` (68 lines, sections *Running the local demonstration*, *Documentation*, *Geospatial provenance and DIFROL restriction*; no layout section, so the map in T4 went under the intro that already contrasts `backend/` and `frontend/`), `backend/README.md` (the local endpoint table: `8080`, `4173`, `8081`, `15672`, `9090`, `3000`), `frontend/README.md` (build and serve on `4173`, and the `localhost`-not-`127.0.0.1` rule). Absent before this unit: `LINKS_PROYECTO.md`, `docs/`, `videos/`, `presentacion_capsula/`. The `origin` remote is `https://github.com/risaavedraf/firewatch`, which is the only external URL written.
- **L2 — §9 as the PDF states it.** Extracted with `pdftotext -layout "Referencias/01_Instructivo_Entrega_Final_Integrada_ITY1102.pdf" -` and read on pages 5–6. The prescribed tree, verbatim (the extraction breaks it across a page boundary between `presentacion_capsula/` and `PPT_Capsula_Tecnica.pdf`; the two are joined here and nothing else is altered):

  ```text
  PROYECTO_FINAL_EQUIPO_N/
   README.md
   LINKS_PROYECTO.md
   src/
   model/
   data/
   tests/
   deployment/
   docs/
    Informe_Tecnico_Final.pdf
    arquitectura/
    diagramas/
    evidencias/
   videos/
    Capsula_Tecnica.mp4
    Pitch_2_Minutos.mp4
    Manual_Usuario.mp4
   presentacion_capsula/
    PPT_Capsula_Tecnica.pdf
  ```

  §9 also fixes the eight accesses, and §10 adds the requirement that «Las URLs, credenciales de demostración y servicios necesarios deberán estar operativos y preparados para la presentación/evaluación» — which is why `LINKS_PROYECTO.md` §2 distinguishes an address that answers today from one that must exist by 1 December.

- **L3 — What was written, and the findings that shaped it.**
  - **`data/` is not in version control.** `git ls-files data` returns nothing and the three delivered CSVs match `.gitignore:36` (`data/*.csv`), as does the raw Esri download (`data/raw/geo/`). The README map and the links file therefore say so instead of linking the directory as if a clone contained it; the versioned reference is `backend/training/tests/fixtures/delivered/PROVENANCE.md`.
  - **No Swagger UI is served.** The OpenAPI 3 contracts exist (`backend/contracts/openapi/firewatch-v1.yaml`, `inference-v1.yaml`) and no process in the stack serves an interactive UI, so the contract is listed as delivered and the UI is `PENDIENTE` (P2) rather than described as present.
  - Eight `PENDIENTE` rows were written: **P1** public application and API URL (nothing is deployed), **P2** served Swagger/OpenAPI UI or a committed Postman collection, **P3** public monitoring dashboard (Grafana is local-only, anonymous access disabled, no Alertmanager), **P4**–**P6** the three videos, **P7** `docs/Informe_Tecnico_Final.pdf`, **P8** `presentacion_capsula/PPT_Capsula_Tecnica.pdf`. Each names what to fill, where, who owns it, and why it cannot be written from this repository today.
  - The prescribed `src/`, `model/`, `data/`, `tests/` and `deployment/` were **not** created: `backend/` and `frontend/` are what `backend/docker-compose.yml`, `backend/deploy/k8s/` and `.github/workflows/` read, and relocating them would break the delivery to satisfy a diagram.
  - `LINKS_PROYECTO.md` and the README table are written in English like the rest of the repository's documents; verbatim quotes keep their language.
  - Validation: `python -B odd/tools/check_md_links.py` reports `BROKEN: 0` over 216 Markdown files. `git status --porcelain` shows this unit's five paths — `LINKS_PROYECTO.md`, `README.md`, the six `.gitkeep`, `odd/tasks/presentaciones-finales.md` — next to the changes that were already in the working tree (`frontend/`, `Referencias/`, `design/`). One untracked file is **not** this unit's and was left untouched: `docs/presentaciones/capsula-tecnica.md`, a capsule script another session wrote inside the `docs/` tree while this one ran; nothing here depends on it, so its presence or removal changes no claim of this document.

- **L4 — The user's request, verbatim, and the decision it settles.**

  > «el informe no lo hago yo, lo tiene otro compañero y ya está casi terminado, luego te lo mando para revisarlo y terminarlo si es necesario
  > dime que necesitamos hacer, creo que son videos y cosas así»

  **Decision: the presentation and the three recordings run on the local stack** — `backend/` through Docker Compose, the page on `http://localhost:4173`, Grafana under the `observability` profile — and not on the pitch VM. The reason is written, not assumed: [`v1-despliegue-vm.md`](v1-despliegue-vm.md) records the VM path as **written and never executed** — no command of its five steps has run, the CD is asleep, the overlay has never been applied and the five rows it serves remain open (L1 and L2 of that document). A recording made against a path that was never executed would be evidence of nothing, and §12 of the instructivo asks the evidence to be reproducible or verifiable. Consequences held by this decision: no public URL is claimed for the application or the dashboard (P1, P3), and the local endpoints are the only addresses in `LINKS_PROYECTO.md` besides the repository. The report stays with the team member who owns it (P7); this document does not review it and does not wait on it.

- **L5 — Correction, 2026-11-30T20:35Z: the VM path was executed, so `L4` is superseded.** Appended, not rewritten: `L4` is what was believed on the evidence available when it was written, and it stays verbatim above.

  **What `L4` believed.** That the pitch VM path was written and never executed — «no command of its five steps has run, the CD is asleep, the overlay has never been applied» — and therefore that the presentation and the three recordings had to run on the local stack.

  **What was verified, and with which commands.** Run from this checkout on 2026-11-30:

  ```text
  gh run view 46493135119
    ✓ main Pitch VM CD · workflow_dispatch · success 2026-11-30T19:15:02Z
      ✓ CI gate for the exact main SHA in 11s
      ✓ Deploy that SHA on the pitch VM in 4m38s     (job 142110959349)
  gh run view --job=142110959349 --log
    19:19:55Z  ==> checking https://api.34-176-126-138.sslip.io/health/ready (the first certificate can take a minute)
    19:19:55Z    answered 204
    19:19:55Z    API:    https://api.34-176-126-138.sslip.io
    19:19:55Z    Login:  https://auth.34-176-126-138.sslip.io/realms/firewatch/.well-known/openid-configuration
    19:19:56Z  ==> done: 20fefdef9a0aecb229bd0b4e24ebdbf93bae7a1c
  gh run view 46494049854
    ✓ main Pitch Pages CD · workflow_run · success 2026-11-30T19:20:02Z
    19:21:41Z  https://firewatch-pitch.pages.dev/ serves this build (743c7b93…) with status 200 from https://firewatch-pitch.pages.dev/
  gh variable list
    PITCH_PAGES_GATEWAY_ORIGIN  https://api.34-176-126-138.sslip.io
    PITCH_PAGES_ISSUER          https://auth.34-176-126-138.sslip.io/realms/firewatch
  curl -sS -o /dev/null -w '%{http_code}\n' https://firewatch-pitch.pages.dev/                 → 200
  curl -sS -o /dev/null -w '%{http_code}\n' https://api.34-176-126-138.sslip.io/health/ready   → 204
  curl -sS -o /dev/null -w '%{http_code}\n' https://api.34-176-126-138.sslip.io/health/live    → 204
  curl -sS -o /dev/null -w '%{http_code}\n' https://api.34-176-126-138.sslip.io/               → 404  (gateway is API only)
  curl -sS -o /dev/null -w '%{http_code}\n' 'https://api.34-176-126-138.sslip.io/v1/risk/latest?zone_id=valparaiso-demo' → 401
  curl -sS -o /dev/null -w '%{http_code}\n' https://auth.34-176-126-138.sslip.io/realms/firewatch/.well-known/openid-configuration → 200
  echo | openssl s_client -connect api.34-176-126-138.sslip.io:443 \
      -servername api.34-176-126-138.sslip.io 2>/dev/null \
    | openssl x509 -noout -subject -issuer -dates
    subject=CN=api.34-176-126-138.sslip.io
    issuer=C=US, O=Let's Encrypt, CN=YE1
    notBefore=Nov 17 23:46:44 2026 GMT
    notAfter=Feb 15 23:46:43 2027 GMT
  ```

  The deploy job's own read-only pass is in the log with the artefact that makes it evidence and not a claim: `rollout status` on `gateway`, `jobs`, `risk`, `prevention` and `inference`; the `kubectl get deployments` table showing `2/2` for the five services and `1/1` for `keycloak`; the `kubectl get pods` table with `postgres-0 1/1 Running` and `rabbitmq-0 1/1 Running`; the CA certificate pin compared before and after (`PITCH_CD_CA_SHA256: 56a7177c…`); and `answered 204` at the edge. An earlier *Pitch VM CD* run, `46490191051`, failed at 18:58:55Z sixteen seconds in; the run above is the re-execution, not the first attempt.

  **The new decision: `L4` is superseded.** The demonstration's primary path is the deployed service — `https://firewatch-pitch.pages.dev/` for the page, `https://api.34-176-126-138.sslip.io` for the API, `https://auth.34-176-126-138.sslip.io/realms/firewatch` for identity — because it exists and answered today. The local stack is demoted to the **fallback** in `docs/presentaciones/presentacion-01-12.md` §6 and §7, and the pre-recorded segment stays as the last rung. Consequences that change with the decision: `LINKS_PROYECTO.md` §2 now carries the two public addresses with the run that produced them, and `P1` shrinks to the demonstration credentials, which were **not** verified — they live in the `pitch-demo-users` Secret on the VM and are still pending. `P3` stays open: the pitch overlay deploys neither Prometheus nor Grafana, so there is still no reachable dashboard.

  **What the decision does not change.** The pitch VM is not the production path (`backend/deploy/k8s/README.md:9`) and the production Go/No-Go is still unapproved (`odd/tasks/v1-produccion.md`). The model is still synthetic, `REPORT-synthetic.md` still says its numbers measure the generator and not the phenomenon, there are still no accuracy, precision, F1 or p99 figures, and there is still no measured cloud cost.

  **Records that now disagree with reality, named and not fixed here** (outside this unit's edit surface): [`v1-despliegue-vm.md`](v1-despliegue-vm.md) still says in its header that no command of the runbook has run; `backend/deploy/k8s/README.md:11` still says «That overlay has not been executed on a cluster»; and `backend/deploy/k8s/overlays/pitch/README.md` still heads its CD section «CD automático, dormido». Each was true when written and is now about an hour stale. `presentacion_capsula/PPT_Capsula_Tecnica.pdf` was exported before the deck's text changed in this correction and needs re-exporting.
