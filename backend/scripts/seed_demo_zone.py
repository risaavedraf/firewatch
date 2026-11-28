#!/usr/bin/env python3
"""Load the demonstration data the demo stack was missing: publications and actions.

The page could not exercise four delivered units because the demo data never
reached them: the only published batch belonged to the legacy zone
``valparaiso-demo``, which is not a commune and has no geometry, so the map
rendered 0 of its 38 shapes for it and no selectable commune carried a batch.
``seed_demo_zone.sql`` publishes batches for two communes that are in the
catalogue. Two more delivered units read ``prevention.actions`` and not
``batches`` - V1-P-03's four ``stage_group`` chips and V1-P-06's manual advance and
synthetic re-evaluation - and that table held 0 rows, so ``seed_demo_actions.sql``
writes one action per state of the frozen vocabulary (except the one the store's
acceptance guard reserves for a human evidence review). This script applies both
artifacts, in that order, and reports what the panels will read.

The SQL is the artifact; this runner only carries it to a database. It is
deliberately thin, because the guarantees live next to the statements that make
them:

* each SQL file states why it is a seed and not a numbered migration, where every
  value comes from, and what it refuses to write;
* each is idempotent - every row carries a fixed identifier and every insert is
  guarded - so a second application stores nothing and rewrites nothing;
* each verifies what it stored in a postcondition block instead of reporting
  success from the absence of an error, and ``-1`` keeps a failing application from
  leaving a half-seeded database behind. Each file is applied in its own
  transaction, so a failure names the artifact that failed.

``psql`` is invoked inside the PostgreSQL container rather than on the host: the
local stack publishes no database port and the credential lives in ``.env``, which
this script never reads. ``docker exec`` needs no password because it is already
the database's own superuser inside its own container.

Usage::

    python backend/scripts/seed_demo_zone.py --container firewatch-postgres-1

The operator stack from ``backend/docker-compose.yml`` names that container
``<project>-postgres-1``; the running review stack names it
``firewatch-review-postgres-1``. Use ``--check`` to print the current state without
writing anything.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

SEED_ZONE_SQL = Path(__file__).resolve().parent / "seed_demo_zone.sql"
SEED_ACTIONS_SQL = Path(__file__).resolve().parent / "seed_demo_actions.sql"

# The artifacts this runner applies, in order. Each one is self-contained and
# idempotent, so applying the actions after the publications (or re-applying both)
# is the same operator gesture.
SEEDS = (SEED_ZONE_SQL, SEED_ACTIONS_SQL)

# The action report is only meaningful once the prevention schema is migrated. The
# check comes first so `--check` can say that in words instead of failing on a
# missing relation.
HAS_PREVENTION_SQL = "SELECT to_regclass('prevention.actions') IS NOT NULL"

# The communes the seed publishes for, and the report the operator reads back.
# It is the same data the API derives its answers from: the newest published batch
# of each seeded commune, with the five canonical variables the rule measured.
REPORT_SQL = """
SELECT jsonb_pretty(jsonb_agg(report ORDER BY report ->> 'zone_id'))
FROM (
    SELECT jsonb_build_object(
               'zone_id', b.zone_id,
               'commune', z.name,
               'province', z.province,
               'batch_id', b.id,
               'risk_level', b.risk_level,
               'scenario', b.scenario_id,
               'model_version', b.model_version,
               'demo', b.demo,
               'requested_at', to_char(b.requested_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"'),
               'valid_until', to_char(b.valid_until AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"'),
               'variables', coalesce((
                   SELECT jsonb_object_agg(factor ->> 'name', factor -> 'value')
                   FROM jsonb_array_elements(b.factors) AS factor
               ), '{}'::jsonb)
           ) AS report
    FROM batches AS b
    JOIN zones AS z ON z.code = b.zone_id
    WHERE b.job_id IN (
        '5eed0001-0000-4000-8000-000000000001'::uuid,
        '5eed0001-0000-4000-8000-000000000002'::uuid,
        '5eed0001-0000-4000-8000-000000000003'::uuid
    )
) AS seeded
"""

# The actions the #actions page will read, with the projection the service computes.
# The CASE is the transcription of services/prevention/internal/state/stage.go kept
# next to the report so the operator reads the same 8 -> 4 table the API applies,
# without this script calling the API (the report must work before any token is
# issued). The groups are listed in contract order, so the four chips are counted
# the order the page renders them.
ACTION_REPORT_SQL = """
WITH projected AS (
    SELECT action.id::text AS id,
           action.community_code,
           action.title,
           action.status,
           CASE action.status
               WHEN 'propuesta' THEN 'candidate'
               WHEN 'asignada'  THEN 'candidate'
               WHEN 'en_curso'  THEN 'in_progress'
               WHEN 'enviada'   THEN 'in_progress'
               WHEN 'bloqueada' THEN 'reviewed'
               WHEN 'devuelta'  THEN 'reviewed'
               WHEN 'aceptada'  THEN 'closed'
               WHEN 'cancelada' THEN 'closed'
           END AS stage_group,
           to_char(action.due_date, 'YYYY-MM-DD') AS due_date
    FROM prevention.actions AS action
)
SELECT jsonb_pretty(jsonb_build_object(
           'actions_total', (SELECT count(*) FROM projected),
           'every_status_projects_onto_a_group', (SELECT bool_and(stage_group IS NOT NULL) FROM projected),
           'stage_groups', (
               SELECT jsonb_agg(jsonb_build_object('stage_group', groups.name, 'count', tallied.count)
                                ORDER BY groups.position)
               FROM (VALUES ('candidate', 1), ('in_progress', 2), ('reviewed', 3), ('closed', 4))
                    AS groups(name, position)
               LEFT JOIN LATERAL (
                   SELECT count(*) AS count
                   FROM projected
                   WHERE projected.stage_group = groups.name
               ) AS tallied ON true
           ),
           'rows', (
               SELECT coalesce(jsonb_agg(jsonb_build_object(
                          'id', projected.id,
                          'community_code', projected.community_code,
                          'title', projected.title,
                          'status', projected.status,
                          'stage_group', projected.stage_group,
                          'due_date', projected.due_date
                      ) ORDER BY projected.id), '[]'::jsonb)
               FROM projected
           )
       ));
"""

# The alert tally PM-08 reads: one stored transition is what makes a mark possible.
ALERT_SQL = """
SELECT coalesce(jsonb_agg(jsonb_build_object(
           'zone_id', alert.zone_id,
           'previous_level', alert.previous_level,
           'new_level', alert.new_level,
           'occurred_at', to_char(alert.occurred_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"')
       ) ORDER BY alert.occurred_at), '[]'::jsonb)
FROM risk_alerts AS alert
WHERE alert.batch_id = '5eed0000-0000-4000-8000-000000000002'::uuid
"""


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="seed_demo_zone.py",
        description=(
            "Publish demonstration batches and preventive actions for two real catalogue "
            "communes and report them. Idempotent: applying it again stores nothing."
        ),
    )
    parser.add_argument(
        "--container",
        required=True,
        metavar="NAME",
        help="the PostgreSQL container to run psql in (for example firewatch-review-postgres-1)",
    )
    parser.add_argument("--database", default="risk", metavar="NAME", help="database to seed (default: risk)")
    parser.add_argument("--user", default="postgres", metavar="NAME", help="database user (default: postgres)")
    parser.add_argument(
        "--check",
        action="store_true",
        help="only report the current state; write nothing",
    )
    return parser.parse_args(argv)


def run_psql(docker: str, container: str, database: str, user: str, sql: str, *, single_transaction: bool) -> str:
    """Run one psql invocation inside the container, with SQL on stdin.

    Bytes are encoded as UTF-8 explicitly: the seed's prose is Spanish and the
    host's locale must not decide how those characters reach the server. A
    failure raises instead of returning partial output, so a caller never reports
    a stored state it did not observe.
    """
    argv = [docker, "exec", "-i", container, "psql", "-X", "-q", "-A", "-t", "-F", "|", "-v", "ON_ERROR_STOP=1"]
    if single_transaction:
        argv.append("-1")
    argv += ["-U", user, "-d", database, "-f", "-"]
    completed = subprocess.run(
        argv,
        input=sql.encode("utf-8"),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=180,
    )
    output = completed.stdout.decode("utf-8", errors="replace")
    if completed.returncode != 0:
        raise SystemExit(
            "psql failed on the {database} database: {detail}".format(
                database=database, detail=output.strip()[-800:] or "no output"
            )
        )
    return output


def use_utf8_stdout() -> None:
    """Ask the console for UTF-8 when it supports it.

    The report carries commune names ("Valparaíso", "Viña del Mar"), and a console
    whose encoding cannot carry them must print a replacement rather than crash on
    an otherwise successful run. ``getattr`` keeps this working on a stream that
    does not offer the method at all, which is what a captured stdout in a test is.
    """
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if callable(reconfigure):
        reconfigure(encoding="utf-8", errors="replace")


def main(argv: list[str] | None = None) -> int:
    use_utf8_stdout()

    args = parse_args(sys.argv[1:] if argv is None else argv)
    docker = shutil.which("docker")
    if docker is None:
        raise SystemExit("the Docker CLI is not on PATH; this runner reaches the database through docker exec")
    for seed in SEEDS:
        if not seed.is_file():
            raise SystemExit(f"the seed SQL is missing next to this script: {seed}")

    if not args.check:
        for seed in SEEDS:
            run_psql(
                docker,
                args.container,
                args.database,
                args.user,
                seed.read_text(encoding="utf-8"),
                single_transaction=True,
            )
            print(f"Applied {seed.name} to {args.database} in {args.container}.")
        print("Re-running them is a no-op: every row carries a fixed identifier and every insert is guarded.")

    report = run_psql(docker, args.container, args.database, args.user, REPORT_SQL, single_transaction=False)
    if not report.strip() or report.strip() == "null":
        print("No seeded publication is stored. The panels that need a published batch stay fail-closed.")
        return 1
    print("Newest seeded publication per commune:")
    print(report.rstrip())
    alerts = run_psql(docker, args.container, args.database, args.user, ALERT_SQL, single_transaction=False)
    print("Stored transition alerts available to PM-08:")
    print(alerts.rstrip())

    if run_psql(docker, args.container, args.database, args.user, HAS_PREVENTION_SQL, single_transaction=False).strip() != "t":
        print("The prevention schema is not migrated in this database, so no action is stored and the")
        print("action report cannot be produced. Start the stack so the prevention service runs its")
        print("migrations, then apply this seed again.")
        return 1
    actions = run_psql(docker, args.container, args.database, args.user, ACTION_REPORT_SQL, single_transaction=False)
    print("Preventive actions the #actions page will read (stage_group is derived from status, never stored):")
    print(actions.rstrip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
