-- seed_demo_zone.sql — publish demonstration batches for real catalogue communes.
--
-- WHY THIS EXISTS
--
-- The demo stack could not exercise four delivered units. The only published
-- batch was the one `scripts/smoke.py` produces for the legacy zone
-- `valparaiso-demo`, and that row is not a commune: it has no geometry, so the
-- map renders 0 of 38 shapes for it, no selectable commune carries a batch, and
-- the Overview regional panels, the PM-14 per-zone ficha, the PM-08 alert marks
-- and the PM-17 assistant therefore sat permanently in their fail-closed state.
-- This seed publishes batches for communes that ARE in the catalogue, so those
-- features have something true to describe.
--
-- WHY THIS IS A SCRIPT AND NOT A NUMBERED MIGRATION
--
-- Two reasons, and both are facts about this schema rather than preferences:
--
--   1. It cannot be a migration. The migrate path runs every migration in one
--      transaction and only seeds the zone catalogue AFTER it commits
--      (services/risk/cmd/server/main.go). On a fresh database the `zones` table
--      therefore holds exactly the legacy `valparaiso-demo` row when a migration
--      body runs, and `batches.zone_id` is a foreign key into `zones(code)`
--      (005_zone_reference.sql). A migration that inserted a batch for a real CUT
--      would fail on every fresh volume with a foreign-key violation, and the only
--      way around that is to write the commune row from SQL - the second source of
--      one datum that 004_zones.sql and 005_zone_reference.sql exist to prevent.
--   2. It must not be a migration. Seeded batches in the schema chain would land
--      in every disposable database the packages' integration tests migrate
--      (`risk-test-migrate`), where "the newest batch of a zone" and the executive
--      summary's coverage counts are assertions of their own.
--
-- Extending the existing seed step itself was not available either: it lives in
-- `services/risk/internal/zones/seed.go` and loads the geographic asset, which
-- holds boundaries and not published levels. A batch is an evaluation result, so
-- it is demonstration data an operator loads deliberately, not catalogue data the
-- schema owns.
--
-- WHAT IT WRITES
--
--   zone 05101 (Valparaíso, the commune the legacy demo zone is named after)
--     publication 1  scenario `mild`       level `bajo`   (older)
--     publication 2  scenario `dry-windy`  level `medio`  (newest, and the row
--                                                          the transition alert
--                                                          below belongs to)
--   zone 05109 (Viña del Mar)
--     publication 3  scenario `mild`       level `bajo`
--
-- The five canonical variables travel on every batch as the `factors` list the
-- publication path writes - `temperatura`, `humedad_relativa`, `viento`,
-- `cobertura_vegetal`, `incendios_historicos` (contracts/gen/observations/v1) -
-- with `known: true`, the profile's value and the rule's contribution. Nothing
-- else is a measured variable: `precipitacion` and `pendiente` do not exist in
-- this contract and are not introduced here.
--
-- Every number is derived, never invented:
--
--   * the inputs are the values the service's own registered profile emits
--     (services/risk/internal/source/synthetic_scenarios.go: `mild` =
--     16 C, 75 %, 5 km/h, 20 %, 0 fires; `dry-windy` = 32 C, 18 %, 45 km/h,
--     65 %, 4 fires);
--   * the contributions, the level and the rationale are the frozen
--     `firewatch-rule-v2` arithmetic over those inputs, evaluated with the same
--     IEEE-754 double operations and the same `%.3f` formatting as
--     classify.Params.factorsOf / classify.levelRationale:
--       contribution = weight * rising(value)   (humidity: weight * falling)
--       score        = max(contribution)         (v2 is the dominant factor)
--       level        = score < 0.30 ? bajo : score < 0.60 ? medio : alto
--     `mild` scores 0.0083333... (bajo) and `dry-windy` scores 0.3 (medio: the
--     v2 bands are 0.30 and 0.60, and 0.30 is not below 0.30). Under v2 `alto`
--     is unreachable - the largest weight is 0.30 and the band starts at 0.60 -
--     so a `firewatch-rule-v2` batch is honest at `bajo` or `medio` only. The
--     seed asserts that implication below instead of trusting this comment;
--   * `policy_ref` is the frozen v2 parameter set (classify.DefaultFirewatchRuleV2Params)
--     and its `params_hash` is recomputed here from that set with the same
--     canonical serialization as classify.ParamsHash, then compared with the
--     frozen constant. A parameter that drifts breaks this script instead of
--     storing a level nobody can reproduce;
--   * the location is ST_PointOnSurface of the commune's own catalogue geometry:
--     a real point inside the commune, not the illustrative Valparaíso point the
--     legacy row carries.
--
-- The batches are declared synthetic (`demo = true`) and name the profile that
-- produced them (`scenario_id` + `evaluated_at`), so the page's synthetic
-- disclosure is shown instead of being implied. `evaluation_trigger` stays at the
-- column default `scheduler` and `evaluated_by` stays NULL: no verified operator
-- asked for these publications, and 020_batch_evaluation_actor.sql makes "nobody
-- asked" a fact that must not be replaced by an invented actor.
--
-- The alert is exactly the row services/risk/internal/repository/alerts.go would
-- have written inside the publication transaction for the `bajo` -> `medio`
-- ascent: same batch id, same previous/new level, threshold 1
-- (AlertLevelChangeThreshold) and `occurred_at` = the batch's `requested_at`.
-- PM-08 needs one stored alert before a mark (read / dismissed) can exist at all;
-- with no alert there is nothing to mark, which is the state the review observed.
--
-- WHAT IT DOES NOT DO
--
--   * no zone is inserted, updated or deleted: the 38 communes come from the
--     embedded geographic asset through the migrate seed, which is the only
--     writer of that table;
--   * no existing row is modified or deleted. Every insert is guarded, so a row
--     that is already stored - including a live publication for the same commune -
--     is left exactly as it is;
--   * `valparaiso-demo` is not touched. Its fixture, its batch and every check
--     that reads them (`scripts/smoke.py`, `scripts/verify_synthetic.py`,
--     `scripts/verify_job_recovery.py`) keep their inputs;
--   * no `readings` history is written. The four units this seed unblocks read
--     `batches`, not the reading history, and a synthetic reading would be
--     consumed by the trained model's feature windows as if it were measured;
--   * `source_quality_reviews` is not written. A review is an operator's explicit
--     decision about a source, so only the operator's own request may append one.
--
-- IDEMPOTENCY
--
-- Re-running the file is a no-op: every row carries a fixed identifier and every
-- insert is `ON CONFLICT DO NOTHING`, so a second application stores nothing and
-- rewrites nothing. The instants are anchored to the application instant
-- (`now()`), but only on the FIRST application: a re-run finds the row and does
-- not move it, because rewriting a published batch's validity window would
-- rewrite published evidence. The consequence is declared rather than hidden: a
-- seeded publication is current for its 15-minute window and reads `stale` after
-- it, exactly like any real publication nobody renewed. Nothing re-publishes it;
-- the next real evaluation of the commune does, and it then becomes the newest
-- batch of that zone by itself.
--
-- HOW TO RUN
--
-- Against a stack started from backend/docker-compose.yml (no host psql needed,
-- no password read from .env). `<project>` is the Compose project the stack runs
-- under - `firewatch` for the local stack, `firewatch-review` for the review one:
--
--   docker compose -p <project> -f backend/docker-compose.yml exec -T postgres \
--     psql -X -q -v ON_ERROR_STOP=1 -1 -U postgres -d risk -f - \
--     < backend/scripts/seed_demo_zone.sql
--
-- or, printing the report the panels will read:
--
--   python backend/scripts/seed_demo_zone.py --container firewatch-review-postgres-1
--
-- `-1` (one transaction) is part of the contract: a failing assertion then leaves
-- the database exactly as it was instead of half-seeded.

-- The document is UTF-8 and carries Spanish prose; state the client encoding so
-- the bytes are read the same way whatever the caller's locale is.
SET client_encoding TO 'UTF8';

-- 0. PRECONDITIONS.
--
-- The seed refuses to run on a database whose catalogue or registry is not ready,
-- and it fails loudly instead of inserting zero rows: three `INSERT ... SELECT ...
-- FROM zones WHERE code = ...` statements would otherwise succeed while storing
-- nothing, which is the silent no-op this repository keeps correcting.
DO $preconditions$
DECLARE
    missing_zones text;
    model_hash    text;
    computed_hash text;
    parameters    jsonb := $params${
        "max_staleness_seconds": "10800",
        "temperature_low_c": "20",
        "temperature_high_c": "34",
        "humidity_dry_pct": "25",
        "humidity_wet_pct": "55",
        "wind_low_kmh": "15",
        "wind_high_kmh": "55",
        "vegetation_sparse_pct": "15",
        "vegetation_dense_pct": "75",
        "historical_fires_low": "0",
        "historical_fires_high": "6",
        "weight_temperature": "0.3",
        "weight_humidity": "0.3",
        "weight_wind": "0.2",
        "weight_vegetation": "0.1",
        "weight_historical": "0.1",
        "band_bajo_max": "0.3",
        "band_medio_max": "0.6"
    }$params$::jsonb;
BEGIN
    -- The two communes must be catalogue rows with a real geometry: a row without
    -- one is the map's "0 of 38 shapes" case this seed exists to fix.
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
        RAISE EXCEPTION 'seed_demo_zone: the zone catalogue has no geometry-bearing commune row for %. Run the migrate seed first (services/risk/cmd/server/main.go runs it on every migrate).', missing_zones;
    END IF;

    -- The model version the batches record must be registered, because
    -- batches.model_version is a foreign key into models(version).
    SELECT params_hash INTO model_hash FROM models WHERE version = 'firewatch-rule-v2';
    IF model_hash IS NULL THEN
        RAISE EXCEPTION 'seed_demo_zone: model firewatch-rule-v2 is not registered in models; the batches below could not be attributed to a rule version';
    END IF;
    IF model_hash <> '59259c4c0c470e5a0d512fe09f6c748c38fd29f9bc5d760d49754555c66e699b' THEN
        RAISE EXCEPTION 'seed_demo_zone: models.params_hash for firewatch-rule-v2 is %, not the frozen value this seed records in policy_ref', model_hash;
    END IF;

    -- classify.ParamsHash, reproduced: sorted `len(key):key=len(value):value`
    -- lines joined by a newline with a trailing newline, SHA-256, lower-case hex.
    -- len is a byte count in Go and every key and value here is ASCII.
    SELECT encode(sha256(convert_to(string_agg(
               length(entry.key) || ':' || entry.key || '=' || length(entry.value) || ':' || entry.value,
               E'\n' ORDER BY entry.key) || E'\n', 'UTF8')), 'hex')
    INTO computed_hash
    FROM jsonb_each_text(parameters) AS entry(key, value);
    IF computed_hash <> '59259c4c0c470e5a0d512fe09f6c748c38fd29f9bc5d760d49754555c66e699b' THEN
        RAISE EXCEPTION 'seed_demo_zone: the policy parameter set above hashes to %, not to the frozen FirewatchRuleV2ParamsHash 59259c4c0c470e5a0d512fe09f6c748c38fd29f9bc5d760d49754555c66e699b', computed_hash;
    END IF;
END
$preconditions$;

-- 1. THE PUBLICATIONS.
--
-- `requested_at` is what orders a zone's history and what `newestBatchFirst`
-- compares, so the two publications of 05101 are 38 minutes apart and the
-- Valparaíso ascent is unambiguously the newest row of its zone. `valid_until` is
-- the publication path's own 15-minute window (requested_at + 15 minutes).
--
-- `ON CONFLICT (job_id) DO NOTHING` is the same guard the writer uses (store.go),
-- so a second application, an operator re-dispatch or a concurrent run cannot
-- store the publication twice.
INSERT INTO batches (
    id, job_id, zone_id, requested_at, published_at, valid_until,
    model_version, demo, location, risk_level, factors, rationale, policy_ref,
    scenario_id, evaluated_at, evaluation_trigger, evaluated_by
)
SELECT
    '5eed0000-0000-4000-8000-000000000001'::uuid,
    '5eed0001-0000-4000-8000-000000000001'::uuid,
    zones.code,
    now() - interval '40 minutes',
    now() - interval '39 minutes',
    now() - interval '25 minutes',
    'firewatch-rule-v2',
    true,
    ST_PointOnSurface(zones.geometry),
    'bajo',
    $mild_factors$[
      {"name":"temperatura","known":true,"value":16,"contribution":0,"note":""},
      {"name":"humedad_relativa","known":true,"value":75,"contribution":0,"note":""},
      {"name":"viento","known":true,"value":5,"contribution":0,"note":""},
      {"name":"cobertura_vegetal","known":true,"value":20,"contribution":0.008333333333333333,"note":""},
      {"name":"incendios_historicos","known":true,"value":0,"contribution":0,"note":""}
    ]$mild_factors$::jsonb,
    $mild_rationale$Puntaje ponderado 0.008 sobre 1.000, en la banda bajo. Corresponde a una regla propia no oficial, no calibrada contra incendios observados; no constituye un índice oficial ni sustituye a CONAF, SENAPRED ni a la autoridad.$mild_rationale$,
    $policy${
      "policy_id":"firewatch-rule-v2",
      "parameters":{
        "max_staleness_seconds":"10800",
        "temperature_low_c":"20",
        "temperature_high_c":"34",
        "humidity_dry_pct":"25",
        "humidity_wet_pct":"55",
        "wind_low_kmh":"15",
        "wind_high_kmh":"55",
        "vegetation_sparse_pct":"15",
        "vegetation_dense_pct":"75",
        "historical_fires_low":"0",
        "historical_fires_high":"6",
        "weight_temperature":"0.3",
        "weight_humidity":"0.3",
        "weight_wind":"0.2",
        "weight_vegetation":"0.1",
        "weight_historical":"0.1",
        "band_bajo_max":"0.3",
        "band_medio_max":"0.6"
      },
      "params_hash":"59259c4c0c470e5a0d512fe09f6c748c38fd29f9bc5d760d49754555c66e699b"
    }$policy$::jsonb,
    'mild',
    now() - interval '40 minutes',
    'scheduler',
    NULL
FROM zones
WHERE zones.code = '05101'
ON CONFLICT (job_id) DO NOTHING;

INSERT INTO batches (
    id, job_id, zone_id, requested_at, published_at, valid_until,
    model_version, demo, location, risk_level, factors, rationale, policy_ref,
    scenario_id, evaluated_at, evaluation_trigger, evaluated_by
)
SELECT
    '5eed0000-0000-4000-8000-000000000002'::uuid,
    '5eed0001-0000-4000-8000-000000000002'::uuid,
    zones.code,
    now() - interval '2 minutes',
    now() - interval '1 minute',
    now() + interval '13 minutes',
    'firewatch-rule-v2',
    true,
    ST_PointOnSurface(zones.geometry),
    'medio',
    $dry_windy_factors$[
      {"name":"temperatura","known":true,"value":32,"contribution":0.2571428571428571,"note":""},
      {"name":"humedad_relativa","known":true,"value":18,"contribution":0.3,"note":""},
      {"name":"viento","known":true,"value":45,"contribution":0.15000000000000002,"note":""},
      {"name":"cobertura_vegetal","known":true,"value":65,"contribution":0.08333333333333334,"note":""},
      {"name":"incendios_historicos","known":true,"value":4,"contribution":0.06666666666666667,"note":""}
    ]$dry_windy_factors$::jsonb,
    $dry_windy_rationale$Puntaje ponderado 0.300 sobre 1.000, en la banda medio. Corresponde a una regla propia no oficial, no calibrada contra incendios observados; no constituye un índice oficial ni sustituye a CONAF, SENAPRED ni a la autoridad.$dry_windy_rationale$,
    $policy${
      "policy_id":"firewatch-rule-v2",
      "parameters":{
        "max_staleness_seconds":"10800",
        "temperature_low_c":"20",
        "temperature_high_c":"34",
        "humidity_dry_pct":"25",
        "humidity_wet_pct":"55",
        "wind_low_kmh":"15",
        "wind_high_kmh":"55",
        "vegetation_sparse_pct":"15",
        "vegetation_dense_pct":"75",
        "historical_fires_low":"0",
        "historical_fires_high":"6",
        "weight_temperature":"0.3",
        "weight_humidity":"0.3",
        "weight_wind":"0.2",
        "weight_vegetation":"0.1",
        "weight_historical":"0.1",
        "band_bajo_max":"0.3",
        "band_medio_max":"0.6"
      },
      "params_hash":"59259c4c0c470e5a0d512fe09f6c748c38fd29f9bc5d760d49754555c66e699b"
    }$policy$::jsonb,
    'dry-windy',
    now() - interval '2 minutes',
    'scheduler',
    NULL
FROM zones
WHERE zones.code = '05101'
ON CONFLICT (job_id) DO NOTHING;

-- The second commune exists so the regional ranking (PM-11) has more than one
-- published zone to order. One ranked zone is a ranking of one, which cannot
-- confirm that the panel orders anything.
INSERT INTO batches (
    id, job_id, zone_id, requested_at, published_at, valid_until,
    model_version, demo, location, risk_level, factors, rationale, policy_ref,
    scenario_id, evaluated_at, evaluation_trigger, evaluated_by
)
SELECT
    '5eed0000-0000-4000-8000-000000000003'::uuid,
    '5eed0001-0000-4000-8000-000000000003'::uuid,
    zones.code,
    now() - interval '20 minutes',
    now() - interval '19 minutes',
    now() - interval '5 minutes',
    'firewatch-rule-v2',
    true,
    ST_PointOnSurface(zones.geometry),
    'bajo',
    $mild_factors$[
      {"name":"temperatura","known":true,"value":16,"contribution":0,"note":""},
      {"name":"humedad_relativa","known":true,"value":75,"contribution":0,"note":""},
      {"name":"viento","known":true,"value":5,"contribution":0,"note":""},
      {"name":"cobertura_vegetal","known":true,"value":20,"contribution":0.008333333333333333,"note":""},
      {"name":"incendios_historicos","known":true,"value":0,"contribution":0,"note":""}
    ]$mild_factors$::jsonb,
    $mild_rationale$Puntaje ponderado 0.008 sobre 1.000, en la banda bajo. Corresponde a una regla propia no oficial, no calibrada contra incendios observados; no constituye un índice oficial ni sustituye a CONAF, SENAPRED ni a la autoridad.$mild_rationale$,
    $policy${
      "policy_id":"firewatch-rule-v2",
      "parameters":{
        "max_staleness_seconds":"10800",
        "temperature_low_c":"20",
        "temperature_high_c":"34",
        "humidity_dry_pct":"25",
        "humidity_wet_pct":"55",
        "wind_low_kmh":"15",
        "wind_high_kmh":"55",
        "vegetation_sparse_pct":"15",
        "vegetation_dense_pct":"75",
        "historical_fires_low":"0",
        "historical_fires_high":"6",
        "weight_temperature":"0.3",
        "weight_humidity":"0.3",
        "weight_wind":"0.2",
        "weight_vegetation":"0.1",
        "weight_historical":"0.1",
        "band_bajo_max":"0.3",
        "band_medio_max":"0.6"
      },
      "params_hash":"59259c4c0c470e5a0d512fe09f6c748c38fd29f9bc5d760d49754555c66e699b"
    }$policy$::jsonb,
    'mild',
    now() - interval '20 minutes',
    'scheduler',
    NULL
FROM zones
WHERE zones.code = '05109'
ON CONFLICT (job_id) DO NOTHING;

-- 2. THE TRANSITION ALERT.
--
-- PM-08 marks a stored alert; it does not create one. The publication path writes
-- the alert inside the batch's own transaction when the newest level of a zone
-- differs from the immediately previous one (alerts.go, recordTransitionAlert), so
-- this row is that write for the `bajo` -> `medio` ascent of 05101: the same batch,
-- the same pair of levels, the agreed threshold and `occurred_at` = requested_at.
-- The assertion block below re-derives the predecessor and the severity step, so a
-- stored alert that no longer matches its neighbour fails this script.
INSERT INTO risk_alerts (id, zone_id, batch_id, previous_level, new_level, threshold, occurred_at)
SELECT
    '5eed0002-0000-4000-8000-000000000002'::uuid,
    batches.zone_id,
    batches.id,
    'bajo',
    'medio',
    1,
    batches.requested_at
FROM batches
WHERE batches.job_id = '5eed0001-0000-4000-8000-000000000002'::uuid
ON CONFLICT DO NOTHING;

-- 3. POSTCONDITIONS.
--
-- The seed verifies what it just stored instead of reporting success from the
-- absence of an error: the five canonical variables, the policy fingerprint, the
-- level implied by the stored contributions, and the alert's own consistency with
-- the zone's newest two publications.
DO $postconditions$
DECLARE
    canonical       text[] := ARRAY['temperatura','humedad_relativa','viento','cobertura_vegetal','incendios_historicos'];
    frozen_hash     text   := '59259c4c0c470e5a0d512fe09f6c748c38fd29f9bc5d760d49754555c66e699b';
    expected        record;
    stored          record;
    implied_level   text;
    stored_names    text[];
    canonical_names text[];
    predecessor     record;
    alert_row       record;
BEGIN
    FOR expected IN
        SELECT * FROM (VALUES
            ('5eed0001-0000-4000-8000-000000000001'::uuid, '05101', 'bajo',  'mild'),
            ('5eed0001-0000-4000-8000-000000000002'::uuid, '05101', 'medio', 'dry-windy'),
            ('5eed0001-0000-4000-8000-000000000003'::uuid, '05109', 'bajo',  'mild')
        ) AS seeded(job_id, zone_id, risk_level, scenario_id)
    LOOP
        SELECT
            batches.id, batches.zone_id, batches.risk_level, batches.scenario_id,
            batches.demo, batches.evaluation_trigger, batches.evaluated_by,
            batches.valid_until, batches.requested_at, batches.factors,
            batches.rationale, batches.policy_ref
        INTO stored
        FROM batches
        WHERE batches.job_id = expected.job_id;

        IF NOT FOUND THEN
            RAISE EXCEPTION 'seed_demo_zone: the publication for job % (zone %) was not stored', expected.job_id, expected.zone_id;
        END IF;
        IF stored.zone_id <> expected.zone_id OR stored.risk_level <> expected.risk_level OR stored.scenario_id <> expected.scenario_id THEN
            RAISE EXCEPTION 'seed_demo_zone: publication % stored as (%, %, %) and not as the seeded (%, %, %)',
                expected.job_id, stored.zone_id, stored.risk_level, stored.scenario_id,
                expected.zone_id, expected.risk_level, expected.scenario_id;
        END IF;
        IF stored.demo IS NOT TRUE THEN
            RAISE EXCEPTION 'seed_demo_zone: publication % is not declared synthetic; demonstration input must carry demo = true', expected.job_id;
        END IF;
        IF stored.evaluation_trigger <> 'scheduler' OR stored.evaluated_by IS NOT NULL THEN
            RAISE EXCEPTION 'seed_demo_zone: publication % records the provenance (%, %); the seed must not claim an operator asked for it', expected.job_id, stored.evaluation_trigger, stored.evaluated_by;
        END IF;
        IF stored.valid_until <= stored.requested_at THEN
            RAISE EXCEPTION 'seed_demo_zone: publication % has valid_until not after requested_at', expected.job_id;
        END IF;

        -- The five canonical variables, in the rule's order, all measured, with a
        -- non-negative contribution each. A batch that dropped one, marked one as
        -- absent or invented a sixth fails here.
        SELECT array_agg(factor.value ->> 'name' ORDER BY factor.position) INTO stored_names
        FROM jsonb_array_elements(stored.factors) WITH ORDINALITY AS factor(value, position);
        canonical_names := canonical;
        IF stored_names IS DISTINCT FROM canonical_names THEN
            RAISE EXCEPTION 'seed_demo_zone: publication % does not carry exactly the five canonical variables (%) in the rule''s order: %', expected.job_id, canonical, stored.factors;
        END IF;
        IF EXISTS (
            SELECT 1 FROM jsonb_array_elements(stored.factors) AS element
            WHERE element -> 'known' IS DISTINCT FROM 'true'::jsonb
               OR element -> 'contribution' IS NULL
               OR (element ->> 'contribution')::float8 < 0
        ) THEN
            RAISE EXCEPTION 'seed_demo_zone: publication % carries a variable with no value or a negative contribution: %', expected.job_id, stored.factors;
        END IF;

        -- classify.Params.levelFor over the rule's dominant-factor score. The bands
        -- are the frozen v2 values (band_bajo_max 0.3, band_medio_max 0.6), so the
        -- stored level and the stored contributions cannot disagree.
        SELECT CASE
                   WHEN max((element ->> 'contribution')::float8) < 0.30::float8 THEN 'bajo'
                   WHEN max((element ->> 'contribution')::float8) < 0.60::float8 THEN 'medio'
                   ELSE 'alto'
               END
        INTO implied_level
        FROM jsonb_array_elements(stored.factors) AS element;
        IF implied_level <> stored.risk_level THEN
            RAISE EXCEPTION 'seed_demo_zone: publication % stores level % but its contributions imply % under firewatch-rule-v2', expected.job_id, stored.risk_level, implied_level;
        END IF;

        IF stored.policy_ref ->> 'policy_id' IS DISTINCT FROM 'firewatch-rule-v2'
           OR stored.policy_ref ->> 'params_hash' IS DISTINCT FROM frozen_hash
           OR jsonb_typeof(stored.policy_ref -> 'parameters') IS DISTINCT FROM 'object' THEN
            RAISE EXCEPTION 'seed_demo_zone: publication % does not record the frozen firewatch-rule-v2 policy reference: %', expected.job_id, stored.policy_ref;
        END IF;
        IF coalesce(stored.rationale, '') NOT LIKE 'Puntaje ponderado %' THEN
            RAISE EXCEPTION 'seed_demo_zone: publication % carries a rationale that is not the rule''s own arithmetic', expected.job_id;
        END IF;
    END LOOP;

    -- The alert, and the ascent it must describe: the zone's second-newest
    -- publication is the `bajo` row and the alert belongs to the newest one.
    IF NOT EXISTS (
        SELECT 1 FROM risk_alerts
        WHERE risk_alerts.batch_id = '5eed0000-0000-4000-8000-000000000002'::uuid
    ) THEN
        RAISE EXCEPTION 'seed_demo_zone: the transition alert for the newest Valparaíso publication was not stored; PM-08 would still have nothing to mark';
    END IF;

    SELECT risk_alerts.previous_level, risk_alerts.new_level, risk_alerts.threshold, risk_alerts.occurred_at
    INTO alert_row
    FROM risk_alerts
    WHERE risk_alerts.batch_id = '5eed0000-0000-4000-8000-000000000002'::uuid;
    IF alert_row.previous_level <> 'bajo' OR alert_row.new_level <> 'medio' OR alert_row.threshold <> 1 THEN
        RAISE EXCEPTION 'seed_demo_zone: the stored alert records (% -> %, threshold %), not the seeded bajo -> medio with threshold 1', alert_row.previous_level, alert_row.new_level, alert_row.threshold;
    END IF;

    SELECT risk_level, requested_at INTO predecessor
    FROM batches
    WHERE zone_id = '05101'
      AND job_id = '5eed0001-0000-4000-8000-000000000001'::uuid;
    IF NOT FOUND OR predecessor.risk_level <> alert_row.previous_level THEN
        RAISE EXCEPTION 'seed_demo_zone: the alert names a previous level the zone''s own predecessor does not carry';
    END IF;
    IF alert_row.occurred_at <> predecessor.requested_at + interval '38 minutes' THEN
        RAISE EXCEPTION 'seed_demo_zone: the alert instant % is not the newest publication''s requested_at', alert_row.occurred_at;
    END IF;
END
$postconditions$;
