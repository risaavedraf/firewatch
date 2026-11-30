"""The comuna-day panel the synthetic source projects into -- built from FILES.

`assemble.py` builds a panel out of the CONAF registry, where a reading exists only if an
event carried it. `synthetic.py` produces the two halves that fix that -- an event
registry keyed by comuna CUT with a local date, and daily weather in every comuna on every
day, quiet ones included -- and nothing else. This module is the join: it reads
`events.csv` and `weather.csv` back off the disk and writes the panel the front already
consumes.

WHY IT READS FILES INSTEAD OF THE GENERATOR'S OBJECTS. The chain T2 has to prove is
`generator -> files -> panel -> training -> artifact`, so the panel is built from exactly
what a rerun would produce, not from an in-memory object that might not survive the
round trip. The source manifest is verified with its own hashes first: a source somebody
edited by hand is refused, because "regenerated from the seed" is a claim about bytes.

THE SHAPE IS THE ASSEMBLER'S, TAKEN FROM THE ASSEMBLER. The header is
`assemble.PANEL_COLUMNS` followed by the artifact descriptor's seven features in the
artifact's own order; `assemble.Panel`, `assemble.PanelRow` and `assemble.write_panel`
write it, so the CSV is rendered by the same code that renders the delivered panel and a
second rendering rule cannot appear. `precip_sum` is `assemble.precipitation_sum`'s seven
civil days; anything else is a different quantity and that function refuses it.

THE LABEL IS THE REGISTRY'S, AND `burned_ha` IS ITS SUM. `fire_today` and `fire_count`
come from `synthetic.fire_days()`, a presence test over dated event rows -- never from a
counter's difference. `burned_ha` is the sum of that comuna-day's event areas because the
source carries the area per event; a quiet day writes `0`, which is the label's own zero
and not an empty measurement.

WHAT THIS PANEL IS NOT. Every value in it was invented from a seed, and the label is
invented too: the generator draws an UNOBSERVED IGNITION from the month's seasonality alone
-- a stream of its own, with no weather argument -- and ORs it with a spread the day's
weather drives. So the ignition half of the label is not in the feature vector at all and a
model cannot read it back out of the cells; the weather half is, which is why a model
trained here is allowed to be good. None of that makes the panel a measurement: a model
trained on it measures the generator and never the phenomenon, and not one value in it has
been checked against an observed fire. That fact does not forbid serving the artifact built
from this panel; it conditions it. The artifact may be served ONLY as a declared synthetic
demonstration -- `train_synthetic.py`'s `SYNTHETIC_MARKER` is the declaration, in the
artifact's own bytes, and this manifest repeats its flags and its sentence instead of
paraphrasing them -- so every surface that presents its output has to say where the score
comes from, and a surface that cannot state that must not show the score. The values are not
versioned (`backend/training/out/` is ignored), and no criterion of
`odd/tasks/v1-produccion.md` is closed by anything assembled here.

Run it as::

    python backend/training/synthetic.py --seed 20261001 \\
        --start 2016-07-01 --end 2018-06-30 --out backend/training/out/synthetic
    python backend/training/synthetic_panel.py \\
        --source backend/training/out/synthetic --out backend/training/out/synthetic-panel
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sys
from dataclasses import dataclass
from pathlib import Path

import assemble
import synthetic

REPO_ROOT = Path(__file__).resolve().parents[2]

#: Where the generator writes by default, and where this module writes by default: under
#: the package's ignored `out/`, because the values are regenerable from the seed.
DEFAULT_SOURCE = REPO_ROOT / "backend/training/out/synthetic"
DEFAULT_OUT = REPO_ROOT / "backend/training/out/synthetic-panel"

#: The generator's manifest, as `synthetic.build_manifest` spells it.
SOURCE_FORMAT = "firewatch-synthetic-source/v1"

#: This module's manifest. A different format string in each file, so a reader can tell
#: the source from its projection without guessing from the file name.
PANEL_FORMAT = "firewatch-synthetic-panel/v1"

#: The four file names, spelled once.
EVENTS_FILE = "events.csv"
WEATHER_FILE = "weather.csv"
MANIFEST_FILE = "manifest.json"
PANEL_FILE = "panel.csv"

#: This module's path, as the manifest writes it.
GENERATOR = "backend/training/synthetic_panel.py"

#: The one feature whose panel value is not one weather cell but an accumulation. Taken
#: from the generator's table so the name cannot drift from the header it writes.
ACCUMULATED_FEATURE = "precip_sum"


class PanelError(Exception):
    """A failure the operator must fix; the CLI prints it instead of a traceback."""


# ---------------------------------------------------------------------------
# Reading the source: files, not objects
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Weather:
    """The daily file, keyed by comuna and civil day.

    `comunas` maps a CUT to its `comuna`/`provincia`/`region` cells; `days` maps a
    `(cut, local_date)` to one value per daily column of the source, in the generator's
    own names (`precip_mm` included: it is one day's amount, not the panel's seven-day
    `precip_sum`).
    """

    comunas: dict[str, dict[str, str]]
    days: dict[tuple[str, dt.date], dict[str, float]]
    dates: tuple[dt.date, ...]


def _resolve(path: Path) -> Path:
    """Resolve an operator-supplied path against the working directory."""
    return path if path.is_absolute() else (Path.cwd() / path)


def _display(path: Path) -> str:
    """Show a path relative to the repository when it lives inside it."""
    try:
        return path.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def _open_csv(path: Path, expected: list[str], what: str) -> tuple[list[str], list[list[str]]]:
    """Read a CSV, refusing a header that is not the one this module was written for."""
    try:
        with path.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.reader(handle))
    except OSError as error:
        raise PanelError(f"cannot read the {what} file {path} ({error})") from error
    except csv.Error as error:
        raise PanelError(f"{path} is not readable as CSV ({error})") from error
    if not rows:
        raise PanelError(f"{path} is empty: the {what} header is missing")
    header = rows[0]
    if header != expected:
        raise PanelError(
            f"{path}: the {what} header is {header}, expected {expected}; the source was "
            f"written to a different contract and is not reinterpreted here"
        )
    return header, rows[1:]


def read_source_manifest(path: Path) -> dict:
    """Read the generator's manifest, and refuse anything that is not its output.

    The check is deliberately narrow: this module turns an INVENTED source into a panel,
    and a document that does not declare itself synthetic is refused rather than
    assembled, so a real registry can never be labelled with the synthetic provenance
    this panel writes.
    """
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except OSError as error:
        raise PanelError(
            f"cannot read the source manifest {path} ({error}); run synthetic.py first"
        ) from error
    except json.JSONDecodeError as error:
        raise PanelError(f"{path} is not JSON ({error}); run synthetic.py again") from error
    if not isinstance(document, dict):
        raise PanelError(f"{path} must be a JSON object, got {type(document).__name__}")
    if document.get("format") != SOURCE_FORMAT:
        raise PanelError(
            f"{path}: format is {document.get('format')!r}, expected {SOURCE_FORMAT!r}, so "
            f"these files were not written by backend/training/synthetic.py"
        )
    if document.get("provenance") != synthetic.SOURCE or document.get("synthetic") is not True:
        raise PanelError(
            f"{path} does not declare itself synthetic (provenance "
            f"{document.get('provenance')!r}); this panel is only built from the "
            f"generator's output, and a real source assembled under a synthetic label "
            f"would misstate where its values came from"
        )
    for key in ("range", "files", "provenance_block"):
        if key not in document:
            raise PanelError(f"{path}: the source manifest has no {key!r} block")
    return document


def check_source_files(manifest: dict, source: Path) -> dict[str, dict]:
    """Prove the two CSVs are the bytes the source manifest recorded.

    A hand-edited CSV breaks the one claim this whole chain rests on: that the values are
    reproduced from the seed and the declared parameters. The manifest carries the digest
    precisely so a reader can check it, and this is the reader.
    """
    recorded = {
        entry.get("file"): entry
        for entry in manifest["files"]
        if isinstance(entry, dict) and entry.get("file")
    }
    verified: dict[str, dict] = {}
    for name in (EVENTS_FILE, WEATHER_FILE):
        entry = recorded.get(name)
        if entry is None:
            raise PanelError(f"the source manifest records no entry for {name}")
        path = source / name
        if not path.is_file():
            raise PanelError(f"{path} does not exist; the source is incomplete")
        digest = assemble.sha256_of(path)
        if digest != entry.get("sha256"):
            raise PanelError(
                f"{name} is {digest} but the source manifest records {entry.get('sha256')}: "
                f"the file changed after it was generated, so it is not the declared source "
                f"and it is refused rather than assembled"
            )
        verified[name] = {
            "file": name,
            "bytes": path.stat().st_size,
            "sha256": digest,
            "rows": entry.get("rows"),
            "columns": entry.get("columns"),
        }
    return verified


def read_events(path: Path) -> tuple[synthetic.FireEvent, ...]:
    """Read the per-fire registry. One row is one fire, and nothing is accumulated."""
    _header, rows = _open_csv(path, list(synthetic.EVENT_COLUMNS), "events")
    events: list[synthetic.FireEvent] = []
    for number, cells in enumerate(rows, start=2):
        if len(cells) != len(synthetic.EVENT_COLUMNS):
            raise PanelError(
                f"{path}:{number}: {len(cells)} cells for {len(synthetic.EVENT_COLUMNS)} "
                f"columns; a row this reader cannot align is not guessed at"
            )
        row = dict(zip(synthetic.EVENT_COLUMNS, cells))
        if row["source"] != synthetic.SOURCE:
            raise PanelError(
                f"{path}:{number}: source is {row['source']!r}, expected {synthetic.SOURCE!r}"
            )
        try:
            date = dt.date.fromisoformat(row["local_date"])
            area = assemble.parse_number(row["burned_ha"])
        except ValueError as error:
            raise PanelError(f"{path}:{number}: {error}") from error
        if area is None:
            raise PanelError(
                f"{path}:{number}: burned_ha is empty; the generator always writes the area "
                f"of a fire, so an empty cell is a broken source and not a zero"
            )
        events.append(
            synthetic.FireEvent(
                event_id=row["event_id"],
                cut=row["cut"],
                comuna=row["comuna"],
                provincia=row["provincia"],
                region=row["region"],
                local_date=date,
                burned_ha=area,
                source=row["source"],
            )
        )
    return tuple(events)


def read_weather(path: Path) -> Weather:
    """Read the daily weather grid, refusing a hole in it.

    The source declares that no reading is ever missing, so a missing cell is a broken
    source rather than a day this module fills in: an empty cell downstream must be able
    to mean "the panel could not cover this", never "the instrument was out".
    """
    expected = synthetic.weather_columns()
    daily_columns = [synthetic.FEATURE_RULES[name].daily_column for name in synthetic.FEATURE_ORDER]
    _header, rows = _open_csv(path, expected, "weather")
    comunas: dict[str, dict[str, str]] = {}
    days: dict[tuple[str, dt.date], dict[str, float]] = {}
    dates: set[dt.date] = set()
    for number, cells in enumerate(rows, start=2):
        if len(cells) != len(expected):
            raise PanelError(
                f"{path}:{number}: {len(cells)} cells for {len(expected)} columns; a row this "
                f"reader cannot align is not guessed at"
            )
        row = dict(zip(expected, cells))
        if row["source"] != synthetic.SOURCE:
            raise PanelError(
                f"{path}:{number}: source is {row['source']!r}, expected {synthetic.SOURCE!r}"
            )
        cut = row["cut"]
        try:
            date = dt.date.fromisoformat(row["local_date"])
        except ValueError as error:
            raise PanelError(f"{path}:{number}: {error}") from error
        key = (cut, date)
        if key in days:
            raise PanelError(f"{path}:{number}: {cut} {date} appears twice")
        values: dict[str, float] = {}
        for column in daily_columns:
            try:
                value = assemble.parse_number(row[column])
            except ValueError as error:
                raise PanelError(f"{path}:{number}: {error}") from error
            if value is None:
                raise PanelError(
                    f"{path}:{number}: {column} is empty; this source declares no missing "
                    f"reading, so a hole is refused instead of written downstream"
                )
            values[column] = value
        comunas.setdefault(
            cut,
            {
                "comuna": row["comuna"],
                "provincia": row["provincia"],
                "region": row["region"],
            },
        )
        stored = comunas[cut]
        for name in ("comuna", "provincia", "region"):
            if stored[name] != row[name]:
                raise PanelError(
                    f"{path}:{number}: {cut} names {name} {row[name]!r} here and "
                    f"{stored[name]!r} on another day; a comuna cannot be two places"
                )
        days[key] = values
        dates.add(date)
    if not days:
        raise PanelError(f"{path} carries no weather row, so there is no grid to build")
    calendar = tuple(sorted(dates))
    for cut in comunas:
        holes = [date for date in calendar if (cut, date) not in days]
        if holes:
            raise PanelError(
                f"{path}: comuna {cut} has no weather on {len(holes)} of the "
                f"{len(calendar)} declared days (e.g. {holes[0]}); the grid must be complete "
                f"for every comuna"
            )
    return Weather(comunas=comunas, days=days, dates=calendar)


def _exported_range(manifest: dict) -> tuple[dt.date, dt.date]:
    """The days the panel exports: the source declares them, and the warm-up is excluded."""
    block = manifest["range"]
    try:
        first = dt.date.fromisoformat(block["first_exported_local_date"])
        last = dt.date.fromisoformat(block["last_exported_local_date"])
    except (KeyError, TypeError, ValueError) as error:
        raise PanelError(f"the source manifest's range block is unreadable ({error})") from error
    if last < first:
        raise PanelError(f"the source range ends ({last}) before it starts ({first})")
    return first, last


# ---------------------------------------------------------------------------
# The label's window, through the assembler's own rule
# ---------------------------------------------------------------------------


def precipitation_for(weather: Weather, cut: str, end: dt.date) -> float:
    """`precip_sum` on one comuna-day: seven civil days through the assembler's rule.

    `assemble.precipitation_sum` refuses any window but seven and reports an incomplete
    one as absent rather than as a smaller sum. Here an incomplete window is a REFUSAL: the
    generator models six warm-up days precisely so the first exported day's window is
    complete, so a short window can only mean the source was cut.
    """
    window = assemble.civil_day_window(end, synthetic.PRECIPITATION_WINDOW_DAYS)
    readings: dict[dt.date, list[float]] = {}
    for day in window:
        values = weather.days.get((cut, day))
        if values is not None:
            readings[day] = [values[synthetic.DAILY_PRECIPITATION_COLUMN]]
    accumulation = assemble.precipitation_sum(
        readings, end=end, window_days=synthetic.PRECIPITATION_WINDOW_DAYS
    )
    if accumulation.value is None:
        raise PanelError(
            f"{cut} {end}: precip_sum has no complete "
            f"{synthetic.PRECIPITATION_WINDOW_DAYS}-day window ({accumulation.reason})"
        )
    return accumulation.value


# ---------------------------------------------------------------------------
# The panel
# ---------------------------------------------------------------------------


def build(
    source: Path = DEFAULT_SOURCE,
    *,
    artifact_path: Path | None = None,
) -> tuple[assemble.Panel, dict]:
    """Build the panel and the manifest from a generator output directory.

    Every failure is a `PanelError` or the loader's own, and each one names what to fix.
    """
    source = _resolve(source)
    artifact = assemble.load_artifact(_resolve(artifact_path or assemble.DEFAULT_ARTIFACT))
    # The artifact is the authority on the seven names, their order and their units, and
    # this call refuses a source vocabulary that disagrees instead of converting a value.
    features = synthetic.check_feature_contract(artifact)
    manifest = read_source_manifest(source / MANIFEST_FILE)
    files = check_source_files(manifest, source)
    events = read_events(source / EVENTS_FILE)
    weather = read_weather(source / WEATHER_FILE)
    first, last = _exported_range(manifest)
    calendar = assemble.civil_day_window(last, (last - first).days + 1)

    grouped: dict[tuple[str, dt.date], list[synthetic.FireEvent]] = {}
    for event in events:
        grouped.setdefault((event.cut, event.local_date), []).append(event)

    # The label, from the registry: a presence test over dated rows, never a difference.
    counts = synthetic.fire_days(events)
    grid = {(cut, date) for cut in weather.comunas for date in calendar}
    orphans = sorted(key for key in counts if key not in grid)
    if orphans:
        raise PanelError(
            f"{len(orphans)} registry row(s) name a comuna-day the exported grid does not "
            f"carry (e.g. {orphans[0][0]} {orphans[0][1]}); a label the panel cannot place "
            f"would silently vanish from the training set"
        )

    coverage = dict.fromkeys((feature.name for feature in features), 0)
    rows: list[assemble.PanelRow] = []
    for cut in sorted(weather.comunas):
        names = weather.comunas[cut]
        for date in calendar:
            values = weather.days.get((cut, date))
            if values is None:
                raise PanelError(
                    f"{cut} {date}: the source carries no weather for this comuna-day, so the "
                    f"row would have empty cells for a reason that is not a missing reading"
                )
            cells: dict[str, float | None] = {}
            for feature in features:
                if feature.name == ACCUMULATED_FEATURE:
                    cells[feature.name] = precipitation_for(weather, cut, date)
                else:
                    cells[feature.name] = values[synthetic.FEATURE_RULES[feature.name].daily_column]
                coverage[feature.name] += 1
            day_events = grouped.get((cut, date), [])
            areas = [event.burned_ha for event in day_events]
            rows.append(
                assemble.PanelRow(
                    cut=cut,
                    comuna=names["comuna"],
                    # Every CUT comes from the committed cut list, so nothing is unresolved
                    # and the column stays empty -- it describes a defect of a delivered
                    # file, not a property of this one.
                    comuna_unresolved="",
                    provincia=names["provincia"],
                    region=names["region"],
                    local_date=date,
                    fire_today=1 if day_events else 0,
                    fire_count=len(day_events),
                    # The sum of the day's per-event areas: a quiet day burned nothing, so
                    # this zero is a fact about the label and not a stand-in for an absence.
                    burned_ha=sum(areas),
                    meteorology_readings=0,
                    features=cells,
                )
            )

    panel = assemble.Panel(
        rows=rows,
        features=tuple(feature.name for feature in features),
        first_date=first,
        last_date=last,
        comunas=[weather.comunas[cut]["comuna"] for cut in sorted(weather.comunas)],
        unresolved=[],
        events_used=len(events),
        events_collapsed=len(events) - len(counts),
        reading_coverage=coverage,
    )
    document = _build_manifest(
        panel=panel,
        features=features,
        files=files,
        manifest=manifest,
        events=events,
        counts=counts,
    )
    return panel, document


def _build_manifest(
    *,
    panel: assemble.Panel,
    features: tuple[assemble.ArtifactFeature, ...],
    files: dict[str, dict],
    manifest: dict,
    events: tuple[synthetic.FireEvent, ...],
    counts: dict[tuple[str, dt.date], int],
) -> dict:
    """The sidecar: what this panel is, where every column came from, and what it is not.

    It carries no absolute path and no wall clock, so a rerun of the same seed into
    another directory produces the same bytes -- the source's own rule, kept here.
    """
    comuna_days = len(panel.rows)
    multi = sum(1 for count in counts.values() if count > 1)
    areas = [event.burned_ha for event in events]
    source_manifest = manifest["provenance_block"].get("regenerable_from", {})
    return {
        "format": PANEL_FORMAT,
        "dataset_id": f"synthetic-panel-seed-{manifest['seed']}",
        "provenance": "synthetic",
        "synthetic": True,
        "generated_by": GENERATOR,
        "seed": manifest["seed"],
        "time_zone": synthetic.TIMEZONE,
        "source": {
            "format": SOURCE_FORMAT,
            "files": [files[EVENTS_FILE], files[WEATHER_FILE]],
            # The generator's own command, so this panel is reproducible without guessing
            # the seed, the range or the comuna list.
            "regeneration": source_manifest,
        },
        "range": {
            "first_local_date": panel.first_date.isoformat(),
            "last_local_date": panel.last_date.isoformat(),
            "civil_days": len(panel.rows) // max(len(panel.comunas), 1),
            "warmup_days_excluded": manifest["range"].get("warmup_days"),
            "day_alignment": (
                f"one civil day in {synthetic.TIMEZONE}; the warm-up days the source models "
                f"before the first exported one carry weather and no panel row, so that the "
                f"first row's {synthetic.PRECIPITATION_WINDOW_DAYS}-day precip_sum window is "
                f"complete"
            ),
        },
        "columns": [*assemble.PANEL_COLUMNS, *panel.features],
        "features": [
            {
                "name": feature.name,
                "unit": feature.unit,
                "source": (
                    f"weather.csv {synthetic.FEATURE_RULES[feature.name].daily_column} "
                    f"accumulated over {synthetic.PRECIPITATION_WINDOW_DAYS} civil days by "
                    f"assemble.precipitation_sum"
                    if feature.name == ACCUMULATED_FEATURE
                    else f"weather.csv {synthetic.FEATURE_RULES[feature.name].daily_column}, "
                    f"the civil day's value"
                ),
            }
            for feature in features
        ],
        "counts": {
            "comuna_days": comuna_days,
            "events": len(events),
            "fire_comuna_days": len(counts),
            "quiet_comuna_days": comuna_days - len(counts),
            "observed_daily_fire_rate": round(len(counts) / comuna_days, 6) if comuna_days else 0.0,
            "multi_fire_comuna_days": multi,
            "max_fires_on_one_comuna_day": max(counts.values()) if counts else 0,
            "events_collapsed_into_a_comuna_day": panel.events_collapsed,
            "burned_ha_total": round(sum(areas), 2),
        },
        "coverage": dict(panel.reading_coverage),
        "labels": {
            "definition": (
                "fire_today=1 on a (cut, local_date) named by at least one registry row, from "
                "synthetic.fire_days(); fire_count is the number of those rows. The label is a "
                "per-event fact and never a counter's difference."
            ),
            "burned_ha": (
                "the sum of the comuna-day's per-event burned_ha; 0 on a quiet day, because a "
                "day without a fire burned nothing"
            ),
            "fire_comuna_days": len(counts),
            "quiet_comuna_days": comuna_days - len(counts),
        },
        "provenance_block": {
            "kind": "synthetic",
            "authority": (
                "odd/tasks/modelo-sintetico.md S2: the owner authorised synthetic data as the "
                "vehicle of the front's engineering"
            ),
            "is_not": (
                "an observation, and nothing here validates the phenomenon: every value in it "
                "is invented from a seed. The label is the generator's draw as well -- an "
                "unobserved ignition from the season's own rate, OR'd with a spread the day's "
                "weather drives -- so the ignition half is not in the feature vector and a "
                "score here is still a statement about a generated panel. Nothing in it has "
                "been checked against an observed fire -- not against a CONAF registry, and not "
                "against real meteorology on the quiet days -- and it satisfies no criterion "
                "of odd/tasks/v1-produccion.md. What it does license is a demonstration: an "
                "artifact fitted on this panel may be served only as the declared synthetic "
                "demonstration SYNTHETIC_MARKER describes, with every surface that presents "
                "its output saying so where the score is shown."
            ),
            # The flags below are train_synthetic.py's SYNTHETIC_MARKER, key for key and value
            # for value. What those keys used to declare -- a row forbidden to be registered
            # and forbidden to be activated -- is retired: the artifact built from this panel
            # is served, and only as the demonstration it declares, so a panel still printing
            # that ban would contradict the artifact's own bytes.
            "must_not_be_registered": False,
            "must_not_be_activated": False,
            "servable_by_risk": True,
            "demonstration_only": True,
            "validated_against_observed_fires": False,
            # One wording, two documents: the sentence is the marker's, verbatim, and the
            # suite asserts the equality instead of trusting the copy to stay honest.
            "serving_conditions": (
                "This artifact may be served ONLY as a synthetic demonstration: every value it "
                "was fitted on is invented from a seed, no number it produces has been compared "
                "with an observed fire, and every surface that presents its output -- the API "
                "response, the dashboard, an export, a report -- must say so where the score is "
                "shown; a surface that cannot state that must not show the score."
            ),
            "not_versioned": (
                "the values are regenerated from the seed; backend/training/out/ is ignored"
            ),
            "regenerable_from": {
                "generator": GENERATOR,
                "seed": manifest["seed"],
                "command": (
                    f"python {GENERATOR} --source <synthetic output> --out <this directory>"
                ),
            },
        },
        "notes": [
            (
                "The panel is a grid: every comuna of the source on every exported civil day. A "
                "quiet comuna-day is a row with seven feature values and no event row, which is "
                "exactly what the delivered registry cannot produce."
            ),
            (
                "precip_sum is the accumulation of seven civil days of weather.csv precip_mm, "
                "through assemble.precipitation_sum. A six-day window is a different quantity "
                "and that function refuses it."
            ),
            (
                "meteorology_readings is 0 on every row: no meteorology is attached to an "
                "event, because the weather is an independent series keyed by (cut, local_date)."
            ),
            (
                "The label is the registry's, and the registry is invented: the generator ORs "
                "an unobserved ignition drawn from the month's seasonality alone with a spread "
                "the day's weather drives, so the label is not a deterministic function of the "
                "seven features and no score on this panel is a validation against observed fires."
            ),
            (
                "The header is assemble.PANEL_COLUMNS followed by the artifact descriptor's "
                "seven features in its own order, and assemble.write_panel writes it: one "
                "rendering rule, not a second one."
            ),
        ],
        "limits": [
            "invented values: not an observation, not a reanalysis, not a CONAF record",
            (
                "invented labels: the ignition is drawn from the season alone, so no fire "
                "here was observed"
            ),
            "no figure computed from this panel validates the phenomenon",
            (
                "servable only as a declared synthetic demonstration: every surface that "
                "presents a score from this panel or from an artifact fitted on it must say "
                "where the score comes from"
            ),
            "no criterion of odd/tasks/v1-produccion.md is closed by anything in this file",
        ],
    }


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------


def write(out: Path, panel: assemble.Panel, manifest: dict) -> dict:
    """Write `panel.csv` and its manifest, and return the completed manifest.

    The panel's own bytes and digest join the manifest here and nowhere earlier: the
    digest of a file cannot exist before the file does, and a manifest that carried a
    stale one would make the integrity check refuse a source nobody touched.
    """
    out = _resolve(out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / PANEL_FILE
    assemble.write_panel(path, panel)
    document = dict(manifest)
    document["files"] = [
        {
            "file": PANEL_FILE,
            "bytes": path.stat().st_size,
            "sha256": assemble.sha256_of(path),
            "rows": len(panel.rows),
            "columns": [*assemble.PANEL_COLUMNS, *panel.features],
        }
    ]
    assemble.write_manifest(out / MANIFEST_FILE, document)
    return document


def summary(panel: assemble.Panel, manifest: dict, source: Path) -> list[str]:
    """The lines a reviewer needs, including what this panel must never be used for."""
    counts = manifest["counts"]
    return [
        f"source: {_display(source)} (seed {manifest['seed']})",
        (
            f"comuna-days: {counts['comuna_days']} = {len(panel.comunas)} comunas x "
            f"{manifest['range']['civil_days']} civil days "
            f"({panel.first_date} .. {panel.last_date}, {synthetic.TIMEZONE})"
        ),
        (
            f"label: {counts['fire_comuna_days']} fire comuna-days from {counts['events']} "
            f"event rows ({counts['quiet_comuna_days']} quiet, "
            f"{counts['multi_fire_comuna_days']} days with more than one fire)"
        ),
        (
            f"columns: {len(manifest['columns'])} = {len(assemble.PANEL_COLUMNS)} from the "
            f"assembler + {len(panel.features)} artifact features: {', '.join(panel.features)}"
        ),
        (
            "synthetic: these values are invented from the seed and the label is the "
            "generator's own draw -- an unobserved ignition from the season plus a "
            "weather-driven spread -- so this panel measures the generator, not the phenomenon, "
            "and nothing on it has been checked against an observed fire; the artifact built "
            "from it may be served only as a declared synthetic demonstration, and every "
            "surface that presents its output must say so"
        ),
    ]


def main(argv: list[str] | None = None) -> int:
    """Build one panel from one generator output, and print the counts."""
    parser = argparse.ArgumentParser(
        description=(
            "Build the comuna-day panel from backend/training/synthetic.py's two CSVs. "
            "The values are synthetic and nothing written here validates the phenomenon."
        )
    )
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--artifact", type=Path, default=assemble.DEFAULT_ARTIFACT)
    args = parser.parse_args(argv)
    try:
        panel, manifest = build(args.source, artifact_path=args.artifact)
        manifest = write(args.out, panel, manifest)
    except (PanelError, assemble.AssembleError) as error:
        print(f"synthetic_panel: {error}", file=sys.stderr)
        return 2
    for line in summary(panel, manifest, _resolve(args.source)):
        print(line)
    return 0


if __name__ == "__main__":  # pragma: no cover - exercised through `main`
    raise SystemExit(main())
