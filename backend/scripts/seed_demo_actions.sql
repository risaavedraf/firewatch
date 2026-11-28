-- seed_demo_actions.sql — give the prevention workbench actions to work on.
--
-- WHY THIS EXISTS
--
-- `seed_demo_zone.sql` publishes risk batches, and those batches unblocked the
-- zone ficha, the assistant, the alert marks and the regional panels. They did not
-- unblock two delivered units, because those read `prevention.actions` and not
-- `batches`: V1-P-03's four `stage_group` chips and V1-P-06's manual advance and
-- synthetic re-evaluation. The table held 0 rows, so `GET /v1/prevention/actions`
-- answered `200 []`, the chips all read 0 and `#actions` had no action row to
-- transition or to re-evaluate. This seed writes the actions.
--
-- WHY THIS IS A SCRIPT AND NOT A NUMBERED MIGRATION
--
-- The same two facts that make `seed_demo_zone.sql` a script: demonstration rows
-- must not land in every disposable database the packages' integration tests
-- migrate, and `make seed-demo` is the step an operator runs deliberately. Nothing
-- here changes the schema. `prevention.actions` already carries every column used
-- below (`009_preventive_actions.sql`, plus 014's nullable `assignee_id`), so no
-- migration is added, altered or implied.
--
-- WHAT IT WRITES
--
-- Seven actions, all in communes the catalogue holds — 05101 (Valparaíso) and
-- 05109 (Viña del Mar), the same two the batch seed publishes for — and one per
-- state of the frozen vocabulary except `aceptada`:
--
--   group        status      row  why the row exists
--   candidate    propuesta   1    a fresh action: the advance control offers asignada
--   candidate    asignada    1    the next tactical step (en_curso) is available
--   in_progress  en_curso    1    advances to bloqueada or enviada
--   in_progress  enviada     1    the row the synthetic re-evaluation is exercised on
--   reviewed     bloqueada   1    reopens to en_curso
--   reviewed     devuelta    1    reopens to en_curso
--   closed       cancelada   1    a terminal row, so the Cerrada chip is non-empty
--
-- The eight-to-four table is the service's own, transcribed in
-- `services/prevention/internal/state/stage.go` and in the postcondition below:
--
--   candidate    propuesta (DRAFT), asignada (ASSIGNED)
--   in_progress  en_curso (IN_PROGRESS), enviada (EVIDENCE_SUBMITTED)
--   reviewed     bloqueada (UNDER_REVIEW), devuelta (REJECTED)
--   closed       aceptada (COMPLETED), cancelada (CANCELLED)
--
-- `aceptada` is the one state this seed does NOT write, on purpose. The store only
-- accepts an action after a sufficient HUMAN review of its evidence
-- (`repository.Transition` -> `sufficientForAcceptance`, 011's
-- `action_evidence_review`). Seeding an accepted row would mean fabricating an
-- evidence snapshot and a reviewer's decision, which is exactly what those tables
-- exist to prevent. The Cerrada chip is carried by a cancelled action instead, and
-- an operator can still reach `aceptada` through the page by recording evidence and
-- reviewing it.
--
-- WHAT IT DOES NOT DO
--
--   * no existing row is modified or deleted. Every durable insert is guarded, so
--     the batch seed's rows, an action an operator created and every row this seed
--     stored on an earlier run are left exactly as they are;
--   * `valparaiso-demo` is not touched. No action names it, so its fixture keeps
--     reading exactly what the other verification scripts expect;
--   * no history row. Creation is not a transition (`action_history.from_status` is
--     NOT NULL for exactly that reason) and a seeded row was not transitioned, so
--     the first history row of each action is the operator's own advance;
--   * no assignee. Assigning requires a directory identity resolved from a verified
--     session, and the seed cannot invent one. `assignee` and `assignee_id` stay
--     NULL, like the page's "Sin asignar" choice;
--   * no evidence snapshot and no sufficiency review: both are human records. The
--     consequence is declared, not hidden — an `enviada` row reads `insufficient`
--     until someone records evidence and reviews it, and the server keeps refusing
--     the transition to `aceptada` until then;
--   * no risk batch, alert, observation or adoption. Those belong to their own
--     writers, and the synthetic re-evaluation the page offers publishes its own
--     batch through the running stack;
--   * no schema change and no grant: the prevention service already holds SELECT
--     on the table.
--
-- IDEMPOTENCY
--
-- Every row carries a fixed identifier and every durable insert is `ON CONFLICT DO
-- NOTHING`, so a second application stores nothing and rewrites nothing — including
-- the instants and due dates below, which are anchored to the application instant and
-- are therefore frozen once the row exists. The one write this file cannot undo is
-- an operator's own: if someone advances a seeded row, the new state is the record
-- of that transition, the seed leaves it alone, and the postcondition below is
-- written to tolerate it (it asserts the row's attribution and that its status is
-- still a declared state, never that it is still the seeded one).
--
-- HOW TO RUN
--
-- Against a stack started from backend/docker-compose.yml (no host psql needed, no
-- password read from .env). `<project>` is the Compose project the stack runs under
-- — `firewatch` for the local stack, `firewatch-review` for the review one:
--
--   docker compose -p <project> -f backend/docker-compose.yml exec -T postgres \
--     psql -X -q -v ON_ERROR_STOP=1 -1 -U postgres -d risk -f - \
--     < backend/scripts/seed_demo_actions.sql
--
-- or, applying THIS file and `seed_demo_zone.sql` and printing the report the
-- panels will read:
--
--   python backend/scripts/seed_demo_zone.py --container firewatch-review-postgres-1
--
-- `-1` (one transaction) is part of the contract: a failing assertion then leaves
-- the database exactly as it was instead of half-seeded.

SET client_encoding TO 'UTF8';
-- The only notices this file can raise are the two expected "does not exist,
-- skipping" answers from a first application, which would read as a problem when
-- they are the normal case. Warnings and errors still reach the operator.
SET client_min_messages TO WARNING;

-- 0. PRECONDITIONS.
--
-- The seed refuses to run on a database whose catalogue or prevention schema is not
-- ready, and it fails loudly instead of inserting zero rows: the insert below joins
-- `zones`, so an unknown commune would otherwise store six rows and report success.
DO $preconditions$
DECLARE
    missing_zones text;
BEGIN
    IF to_regclass('prevention.actions') IS NULL THEN
        RAISE EXCEPTION 'seed_demo_actions: prevention.actions does not exist; start the prevention service (or run its migrate step) before seeding actions';
    END IF;
    IF to_regclass('zones') IS NULL THEN
        RAISE EXCEPTION 'seed_demo_actions: the zone catalogue is not migrated in this database; no action can be attributed to a commune';
    END IF;

    -- Both communes must be catalogue rows with a real geometry. Geometry is what
    -- the re-evaluation path needs: the page asks for a synthetic evaluation of the
    -- action's community, and a commune without geometry is the map's empty case.
    SELECT string_agg(code, ', ') INTO missing_zones
    FROM (VALUES ('05101'), ('05109')) AS expected(code)
    WHERE NOT EXISTS (
        SELECT 1 FROM zones
        WHERE zones.code = expected.code
          AND zones.kind = 'comuna'
          AND zones.geometry IS NOT NULL
          AND NOT ST_IsEmpty(zones.geometry)
    );
    IF missing_zones IS NOT NULL THEN
        RAISE EXCEPTION 'seed_demo_actions: the zone catalogue has no geometry-bearing commune row for %. Run the migrate seed first (services/risk/cmd/server/main.go runs it on every migrate).', missing_zones;
    END IF;
END
$preconditions$;

-- 1. THE PLAN.
--
-- The seven rows live in one session-scoped table so the insert and the
-- postcondition read the SAME list: a row cannot be written without being checked,
-- and a check cannot name a row the insert does not write. The name is dropped from
-- `pg_temp` explicitly instead of relying on `ON COMMIT DROP`, so the file also
-- behaves when it is applied without `-1` (each statement in its own transaction).
DROP TABLE IF EXISTS pg_temp.seed_action_plan;
CREATE TEMP TABLE seed_action_plan (
    position       integer PRIMARY KEY,
    id             uuid    NOT NULL UNIQUE,
    community_code text    NOT NULL,
    title          text    NOT NULL,
    description    text    NOT NULL,
    -- Free text, exactly what an operator would type: the frozen contract declares
    -- no priority vocabulary and the column means "not stated" when empty. One row
    -- keeps the empty value so the page's "no declarada" rendering stays reachable.
    priority       text    NOT NULL,
    status         text    NOT NULL,
    -- Days from the application day. The due date is a calendar date, not an
    -- instant, and the batch seed makes the same choice: anchor to the application
    -- instant, then freeze on the first write.
    due_in_days    integer NOT NULL,
    purpose        text    NOT NULL
);
INSERT INTO seed_action_plan (position, id, community_code, title, description, priority, status, due_in_days, purpose)
VALUES
    (1, '5eed0003-0000-4000-8000-000000000001'::uuid, '05101',
     'Despeje de vegetación seca en el borde norte del cerro',
     'Cuadrilla asignada al despeje de la franja de 30 metros entre el camino de servicio y el bosque, antes del peak de temperatura.',
     'alta', 'propuesta', 21,
     'candidate / propuesta — the row whose advance control offers asignada'),
    (2, '5eed0003-0000-4000-8000-000000000002'::uuid, '05109',
     'Habilitar punto de agua para el Cuerpo de Bomberos',
     'Verificar la presión y el empalme del grifo del sector alto; el punto de agua quedó fuera de servicio tras la mantención de la red.',
     'media', 'asignada', 14,
     'candidate / asignada — the next tactical step (en_curso) is available'),
    (3, '5eed0003-0000-4000-8000-000000000003'::uuid, '05101',
     'Limpieza de microbasural en la quebrada Los Castaños',
     'Retiro de escombros y restos de poda acumulados en el fondo de la quebrada, con acceso vehicular restringido.',
     'alta', 'en_curso', 10,
     'in_progress / en_curso — advances to bloqueada or enviada'),
    (4, '5eed0003-0000-4000-8000-000000000004'::uuid, '05109',
     'Reapertura del sendero de inspección bloqueado por un derrumbe',
     'El derrumbe cierra el único acceso peatonal al sector de riesgo; se espera la autorización de Obras para retirar el material.',
     'media', 'bloqueada', 30,
     'reviewed / bloqueada — reopens to en_curso'),
    (5, '5eed0003-0000-4000-8000-000000000005'::uuid, '05101',
     'Registro fotográfico de la franja de seguridad enviado a revisión',
     'Se adjuntaron las fotografías y la ficha de terreno de la franja de seguridad; queda la revisión humana de suficiencia.',
     'baja', 'enviada', 7,
     'in_progress / enviada — the row the synthetic re-evaluation is exercised on'),
    (6, '5eed0003-0000-4000-8000-000000000006'::uuid, '05109',
     'Informe de quema controlada devuelto a la cuadrilla',
     'La revisión devolvió el informe: falta la hora de término de la quema y la firma del responsable del predio.',
     '', 'devuelta', 12,
     'reviewed / devuelta — reopens to en_curso, and the empty priority is the "not stated" case'),
    (7, '5eed0003-0000-4000-8000-000000000007'::uuid, '05109',
     'Poda preventiva junto a la línea eléctrica',
     'El propietario del predio pidió suspender la poda; se cancela el trabajo y se deja constancia del motivo.',
     'baja', 'cancelada', 45,
     'closed / cancelada — a terminal row, so the Cerrada chip is non-empty');

-- The service's 8 -> 4 projection as DATA, so the postcondition checks the plan
-- against the ratified table instead of a comment. This is the transcription of
-- `services/prevention/internal/state/stage.go`; if the two ever disagree, the
-- service is the authority and this table is what must change.
DROP TABLE IF EXISTS pg_temp.seed_stage_mapping;
CREATE TEMP TABLE seed_stage_mapping (
    status      text PRIMARY KEY,
    stage_group text NOT NULL
);
INSERT INTO seed_stage_mapping (status, stage_group) VALUES
    ('propuesta', 'candidate'),
    ('asignada',  'candidate'),
    ('en_curso',  'in_progress'),
    ('enviada',   'in_progress'),
    ('bloqueada', 'reviewed'),
    ('devuelta',  'reviewed'),
    ('aceptada',  'closed'),
    ('cancelada', 'closed');

-- 2. THE ACTIONS.
--
-- `created_by` is deliberately NOT a person's subject: no verified operator asked
-- for these rows, and writing a subject would attribute a write nobody made. The
-- fixed marker is what the page renders under "Creada por" and what makes these
-- rows recognisable as demonstration input. `assignee`/`assignee_id` stay NULL (see
-- the header).
--
-- The rows are one minute apart so the list's `created_at DESC, id DESC` order is
-- the plan's order rather than an arbitrary tie between seven rows inserted in one
-- transaction. Both timestamps carry that same instant: creation writes
-- `created_at` and `updated_at` together (the column defaults), and a row nobody
-- has transitioned must not look like one that was updated. A re-run does not move
-- them: the guard keeps the stored instants.
INSERT INTO prevention.actions (id, community_code, title, description, priority, status, due_date, created_by, created_at, updated_at)
SELECT plan.id,
       plan.community_code,
       plan.title,
       plan.description,
       plan.priority,
       plan.status,
       current_date + plan.due_in_days,
       'seed:demo-actions',
       now() - (plan.position - 1) * interval '1 minute',
       now() - (plan.position - 1) * interval '1 minute'
FROM seed_action_plan AS plan
JOIN zones ON zones.code = plan.community_code
ON CONFLICT DO NOTHING;

-- 3. POSTCONDITIONS.
--
-- The seed verifies what it just stored instead of reporting success from the
-- absence of an error. Two kinds of claim are checked and they are kept apart on
-- purpose:
--
--   * the PLAN is static and is checked as such — one action per declared state, all
--     four groups covered, the ratified 2-2-2-2 shape, and no fabricated acceptance;
--   * the STORED rows are mutable by design, so only what cannot change is checked
--     against the plan: identity, community, title, description, priority, author,
--     the absent assignee, and — while the row has no history — the two instants
--     written together. The status is checked to still be a declared state, and to
--     agree with the newest history row when an operator has advanced it. Asserting
--     a seeded status would make the seed fail after the very demonstration it
--     exists for.
DO $postconditions$
DECLARE
    stored        record;
    planned       record;
    seeded_total  integer;
    latest_status text;
BEGIN
    -- The projection is total and has the ratified shape: eight states, four
    -- groups, two states per group. A typo here is caught before it can mislabel a
    -- chip, and the completeness is what makes `stage_group` a reading and not a
    -- fifth vocabulary.
    IF (SELECT count(*) FROM seed_stage_mapping) <> 8 THEN
        RAISE EXCEPTION 'seed_demo_actions: the stage mapping declares % states, not the eight the contract fixes', (SELECT count(*) FROM seed_stage_mapping);
    END IF;
    IF (SELECT count(DISTINCT stage_group) FROM seed_stage_mapping) <> 4 THEN
        RAISE EXCEPTION 'seed_demo_actions: the stage mapping declares % groups, not the four the contract fixes', (SELECT count(DISTINCT stage_group) FROM seed_stage_mapping);
    END IF;
    IF EXISTS (
        SELECT 1 FROM seed_stage_mapping GROUP BY stage_group HAVING count(*) <> 2
    ) THEN
        RAISE EXCEPTION 'seed_demo_actions: the stage mapping is not the ratified 2-2-2-2 table: %', (
            SELECT string_agg(stage_group || '=' || total, ', ' ORDER BY stage_group)
            FROM (SELECT stage_group, count(*) AS total FROM seed_stage_mapping GROUP BY stage_group) AS counts
        );
    END IF;

    -- The plan's own coverage, checked against that mapping: every planned status is
    -- declared, no status repeats, all four groups appear, and no row claims an
    -- acceptance the evidence tables would have to fabricate.
    IF EXISTS (SELECT 1 FROM seed_action_plan AS plan WHERE NOT EXISTS (
        SELECT 1 FROM seed_stage_mapping AS mapping WHERE mapping.status = plan.status
    )) THEN
        RAISE EXCEPTION 'seed_demo_actions: the plan names a status the stage mapping does not declare';
    END IF;
    IF (SELECT count(DISTINCT status) FROM seed_action_plan) <> (SELECT count(*) FROM seed_action_plan) THEN
        RAISE EXCEPTION 'seed_demo_actions: the plan repeats a status; it claims one action per state';
    END IF;
    IF (SELECT count(DISTINCT mapping.stage_group)
        FROM seed_action_plan AS plan
        JOIN seed_stage_mapping AS mapping ON mapping.status = plan.status) <> 4 THEN
        RAISE EXCEPTION 'seed_demo_actions: the plan does not cover the four stage groups';
    END IF;
    IF EXISTS (SELECT 1 FROM seed_action_plan WHERE status = 'aceptada') THEN
        RAISE EXCEPTION 'seed_demo_actions: the plan claims an acceptance. The store only accepts an action after a sufficient human review of its evidence, and this seed must not fabricate that decision; use cancelada for the closed group.';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM seed_action_plan AS plan JOIN seed_stage_mapping AS mapping ON mapping.status = plan.status WHERE mapping.stage_group <> 'closed') THEN
        RAISE EXCEPTION 'seed_demo_actions: the plan has no non-terminal action, so the advance control would have nothing to operate on';
    END IF;

    -- Every planned row is stored. A partial application (a missing commune, a
    -- pre-existing row deleted between insert and check) fails here instead of
    -- leaving a half-seeded table behind.
    SELECT count(*) INTO seeded_total
    FROM prevention.actions AS action
    JOIN seed_action_plan AS plan ON plan.id = action.id;
    IF seeded_total <> (SELECT count(*) FROM seed_action_plan) THEN
        RAISE EXCEPTION 'seed_demo_actions: only % of the % planned actions are stored', seeded_total, (SELECT count(*) FROM seed_action_plan);
    END IF;

    FOR planned IN SELECT * FROM seed_action_plan ORDER BY position LOOP
        SELECT action.community_code, action.title, action.description, action.priority,
               action.status, action.created_by, action.assignee, action.assignee_id,
               action.created_at, action.updated_at
        INTO stored
        FROM prevention.actions AS action
        WHERE action.id = planned.id;

        -- The attribution is immutable through the API: only status and updated_at
        -- change on a transition, so a mismatch here means somebody rewrote the row
        -- by hand and this seed can no longer claim what it stored.
        IF stored.community_code <> planned.community_code
           OR stored.title <> planned.title
           OR stored.description <> planned.description
           OR stored.priority <> planned.priority THEN
            RAISE EXCEPTION 'seed_demo_actions: action % no longer carries the seeded attribution (community %, title %)', planned.id, stored.community_code, stored.title;
        END IF;
        IF stored.created_by <> 'seed:demo-actions' THEN
            RAISE EXCEPTION 'seed_demo_actions: action % is attributed to %, not to the seed marker', planned.id, stored.created_by;
        END IF;
        IF stored.assignee IS NOT NULL OR stored.assignee_id IS NOT NULL THEN
            RAISE EXCEPTION 'seed_demo_actions: action % carries an assignee; the seed writes unassigned actions and does not invent a directory identity', planned.id;
        END IF;
        -- An action nobody has transitioned was never updated: the two instants are
        -- written together by the insert (and by the API's own create path). This
        -- tolerates an operator's advance instead of failing the seed after it.
        IF stored.updated_at <> stored.created_at
           AND NOT EXISTS (SELECT 1 FROM prevention.action_history AS history WHERE history.action_id = planned.id) THEN
            RAISE EXCEPTION 'seed_demo_actions: action % was updated (%) without ever being transitioned (created %); updated_at must equal created_at until a recorded transition moves it', planned.id, stored.updated_at, stored.created_at;
        END IF;

        -- The status may legitimately have moved, but it must still be one the
        -- service declares a group for. The empty group is the honest answer for an
        -- undeclared status, and a row that answers it is a defect, not a demo.
        IF NOT EXISTS (SELECT 1 FROM seed_stage_mapping AS mapping WHERE mapping.status = stored.status) THEN
            RAISE EXCEPTION 'seed_demo_actions: action % is stored in status %, which the eight-state vocabulary does not declare', planned.id, stored.status;
        END IF;

        -- If an operator advanced the row, the newest history row names exactly the
        -- status the row carries. A disagreement means the status was edited without
        -- the transition that records who did it.
        SELECT history.to_status INTO latest_status
        FROM prevention.action_history AS history
        WHERE history.action_id = planned.id
        ORDER BY history.id DESC
        LIMIT 1;
        IF FOUND AND latest_status <> stored.status THEN
            RAISE EXCEPTION 'seed_demo_actions: action % is in status % but its newest history row ends at %', planned.id, stored.status, latest_status;
        END IF;
    END LOOP;

    DROP TABLE pg_temp.seed_stage_mapping;
    DROP TABLE pg_temp.seed_action_plan;
END
$postconditions$;
