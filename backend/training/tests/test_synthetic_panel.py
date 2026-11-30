"""The comuna-day panel built from the synthetic source, read back from its file.

The panel is the shape the front already consumes -- `assemble.PANEL_COLUMNS` plus the
artifact's seven features, in the artifact's order -- but it is built from the two files
the generator writes, not from a reading attached to an event. Two consequences are
asserted rather than assumed, because they are the whole point of the source:

* the label is the per-fire registry's presence test, so a quiet comuna-day is a row with
  `fire_today = 0` and every feature cell filled -- not a row with no weather;
* `burned_ha` is the SUM of that comuna-day's event rows, because the source carries the
  area per event. The sum is re-derived here from `events.csv` and never taken from the
  panel's own column.

Everything is observed through the public interface and through the files the CLI
writes, offline (``tests/conftest.py`` blocks sockets), against a source regenerated from
a declared seed.
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import shutil
from pathlib import Path

import pytest

import assemble
import synthetic
import synthetic_panel
import train_synthetic

GENERATED_AT = "2026-11-29T00:00:00Z"

#: The conclusion `train_synthetic.py`'s SYNTHETIC_MARKER retired. The artifact built from
#: this panel is served, and only as a declared synthetic demonstration; a panel that still
#: published the old prohibition would contradict the artifact's own bytes. These phrasings
#: are refused wherever the panel publishes prose -- its source, its manifest, its CLI.
RETIRED_PROHIBITIONS = (
    "must not be registered",
    "must not be activated",
    "may be registered",
    "may be activated",
    "must never be registered",
    "must never be activated",
    "registered or activated",
    "must not be served",
    "may not be served",
    "cannot be served",
    "not be served",
    "not servable",
)

ARTIFACT = assemble.load_artifact(assemble.DEFAULT_ARTIFACT)

#: Three comunas of the shipped cut list: the capital, a coastal comuna and the
#: archipelago one. The same three `tests/test_synthetic.py` pins.
COMUNAS = ("05101", "05102", "05104")

#: December and January: the peak of the declared fire season, so the fixture carries
#: both fire days and quiet days, and a couple of comuna-days with more than one fire.
SEED = 7
START = "2016-12-01"
END = "2017-01-31"


def generate(start: str = START, end: str = END, comunas=COMUNAS, seed: int = SEED):
    """Generate a source through T1's public entry point, writing nothing."""
    return synthetic.generate(
        synthetic.SyntheticConfig(
            seed=seed,
            start=dt.date.fromisoformat(start),
            end=dt.date.fromisoformat(end),
            comunas=tuple(comunas),
        )
    )


def rows_of(path: Path) -> list[dict[str, str]]:
    """Read a CSV as dictionaries, keeping empty cells as empty strings."""
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def header_of(path: Path) -> list[str]:
    with path.open(encoding="utf-8", newline="") as handle:
        return next(csv.reader(handle))


def read_manifest(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def source(tmp_path_factory) -> Path:
    """The T1 output the panel is built from: two CSVs and their manifest."""
    out = tmp_path_factory.mktemp("panel-source") / "source"
    synthetic.write(out, generate(), generated_at=GENERATED_AT)
    return out


@pytest.fixture(scope="module")
def built(source: Path, tmp_path_factory) -> tuple[Path, dict]:
    """Build the panel and write it, and hand back the directory plus its manifest."""
    panel, manifest = synthetic_panel.build(source)
    out = tmp_path_factory.mktemp("panel-out") / "panel"
    return out, synthetic_panel.write(out, panel, manifest)


# ---------------------------------------------------------------------------
# The shape: the assembler's ten columns plus the artifact's seven
# ---------------------------------------------------------------------------


def test_the_panel_has_exactly_the_seventeen_columns_of_the_contract(built):
    out, _manifest = built
    header = header_of(out / synthetic_panel.PANEL_FILE)
    # The assembler's key/label/provenance columns, then the artifact's features in the
    # artifact's own order: one shape, the one `risk` builds its vector from.
    assert header == [*assemble.PANEL_COLUMNS, *ARTIFACT.names]
    assert len(header) == 17
    # T1 declared the same shape, so the two halves cannot drift apart silently.
    assert header == list(synthetic.PANEL_COLUMNS)


def test_the_grid_is_the_declared_comunas_and_exported_days(source, built):
    out, manifest = built
    rows = rows_of(out / synthetic_panel.PANEL_FILE)
    manifest_source = read_manifest(source / synthetic_panel.MANIFEST_FILE)
    first = dt.date.fromisoformat(manifest_source["range"]["first_exported_local_date"])
    last = dt.date.fromisoformat(manifest_source["range"]["last_exported_local_date"])
    exported = assemble.civil_day_window(last, (last - first).days + 1)
    assert len(exported) == manifest_source["range"]["exported_days"]
    grid = {(cut, date) for cut in COMUNAS for date in exported}
    keys = [(row["cut"], dt.date.fromisoformat(row["local_date"])) for row in rows]
    assert len(keys) == len(set(keys)), "a duplicated comuna-day would hide a missing one"
    assert set(keys) == grid
    # The warm-up days exist in the source and are not panel rows: they are there so the
    # first exported day's seven-day window is complete, not so they get a label.
    assert min(date for _cut, date in keys) == first
    assert manifest["counts"]["comuna_days"] == len(grid)
    assert manifest["range"]["first_local_date"] == first.isoformat()
    assert manifest["range"]["last_local_date"] == last.isoformat()


def test_the_ten_provenance_columns_carry_the_declared_values(source, built):
    out, _manifest = built
    rows = rows_of(out / synthetic_panel.PANEL_FILE)
    # By construction every CUT comes from the committed list, and no meteorology is
    # attached to an event: those two cells are the projection T1 declares, not a guess.
    assert {row["comuna_unresolved"] for row in rows} == {""}
    assert {row["meteorology_readings"] for row in rows} == {"0"}
    assert len({row["region"] for row in rows}) == 1
    assert len({row["comuna"] for row in rows}) == len(COMUNAS)


# ---------------------------------------------------------------------------
# burned_ha: the day's sum, because the source carries it per event
# ---------------------------------------------------------------------------


def test_burned_ha_is_the_sum_of_that_days_event_rows(source, built):
    out, manifest = built
    areas: dict[tuple[str, dt.date], list[float]] = {}
    for row in rows_of(source / synthetic_panel.EVENTS_FILE):
        key = (row["cut"], dt.date.fromisoformat(row["local_date"]))
        areas.setdefault(key, []).append(float(row["burned_ha"]))
    assert areas, "the fixture must contain fires, or the equality is vacuous"
    assert max(len(day) for day in areas.values()) > 1, (
        "the fixture must carry a comuna-day with more than one fire, or the sum is "
        "indistinguishable from the single row it came from"
    )

    panel = {
        (row["cut"], dt.date.fromisoformat(row["local_date"])): row
        for row in rows_of(out / synthetic_panel.PANEL_FILE)
    }
    for key, day_areas in areas.items():
        assert float(panel[key]["burned_ha"]) == pytest.approx(sum(day_areas), abs=1e-9), key
        assert int(panel[key]["fire_count"]) == len(day_areas), key
    # A quiet day burned nothing, and that zero is the label's own zero -- not an empty
    # cell, which is how this package writes a measurement it does not have.
    quiet = [row for key, row in panel.items() if key not in areas]
    assert quiet, "the window must contain quiet comuna-days, or the label has no zero"
    for row in quiet:
        assert row["burned_ha"] == "0"
    assert manifest["counts"]["fire_comuna_days"] == len(areas)
    assert manifest["counts"]["events"] == sum(len(day) for day in areas.values())


# ---------------------------------------------------------------------------
# The features: seven cells on every row, and a complete window on day one
# ---------------------------------------------------------------------------


def test_every_comuna_day_has_its_seven_features_and_the_first_window_is_complete(source, built):
    out, _manifest = built
    rows = rows_of(out / synthetic_panel.PANEL_FILE)
    for row in rows:
        for name in ARTIFACT.names:
            assert row[name] != "", (row["cut"], row["local_date"], name)

    first = min(dt.date.fromisoformat(row["local_date"]) for row in rows)
    amounts = {
        (row["cut"], dt.date.fromisoformat(row["local_date"])): float(
            row[synthetic.DAILY_PRECIPITATION_COLUMN]
        )
        for row in rows_of(source / synthetic_panel.WEATHER_FILE)
    }
    window = assemble.civil_day_window(first, synthetic.PRECIPITATION_WINDOW_DAYS)
    assert window[-1] == first
    assert window[0] < first, "the first exported day needs six days before it"
    first_rows = {row["cut"]: row for row in rows if row["local_date"] == first.isoformat()}
    for cut in COMUNAS:
        expected = sum(amounts[(cut, day)] for day in window)
        assert float(first_rows[cut]["precip_sum"]) == pytest.approx(expected, abs=1e-6)


def test_an_incomplete_seven_day_window_is_refused(source, tmp_path):
    """The rule behind the property above: a short window is a refusal, never a number."""
    forged = tmp_path / "no-warmup"
    shutil.copytree(source, forged)
    manifest_path = forged / synthetic_panel.MANIFEST_FILE
    manifest = read_manifest(manifest_path)
    # Widening the grid over the warm-up days is enough: the first row then has no six
    # days before it, and a six-day sum under the name of a seven-day one is a different
    # quantity, not a smaller one.
    manifest["range"]["first_exported_local_date"] = manifest["range"]["first_modelled_local_date"]
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(synthetic_panel.PanelError) as refusal:
        synthetic_panel.build(forged)
    assert "precip_sum" in str(refusal.value)
    assert str(synthetic.PRECIPITATION_WINDOW_DAYS) in str(refusal.value)


# ---------------------------------------------------------------------------
# The label: the registry's presence test
# ---------------------------------------------------------------------------


def test_the_label_matches_the_registry_and_a_quiet_day_is_quiet(source, built):
    out, _manifest = built
    counts: dict[tuple[str, str], int] = {}
    for row in rows_of(source / synthetic_panel.EVENTS_FILE):
        key = (row["cut"], row["local_date"])
        counts[key] = counts.get(key, 0) + 1

    rows = rows_of(out / synthetic_panel.PANEL_FILE)
    sampled = rows[::7]
    assert len(sampled) > 10
    for row in sampled:
        key = (row["cut"], row["local_date"])
        assert int(row["fire_today"]) == (1 if key in counts else 0), key
        assert int(row["fire_count"]) == counts.get(key, 0), key

    quiet = [row for row in rows if row["fire_today"] == "0"]
    assert quiet, "the fixture must contain a quiet comuna-day, or the label has no zero"
    day = quiet[0]
    assert day["fire_count"] == "0"
    assert day["burned_ha"] == "0"
    assert (day["cut"], day["local_date"]) not in counts
    # The label's total is the registry's, not a second count of the panel's rows.
    assert sum(1 for row in rows if row["fire_today"] == "1") == len(counts)


# ---------------------------------------------------------------------------
# Provenance: the panel is only built from the source that declares itself synthetic
# ---------------------------------------------------------------------------


def test_a_source_that_does_not_declare_synthetic_provenance_is_refused(source, tmp_path):
    forged = tmp_path / "forged"
    shutil.copytree(source, forged)
    manifest_path = forged / synthetic_panel.MANIFEST_FILE
    manifest = read_manifest(manifest_path)
    manifest["provenance"] = "observed"
    manifest["synthetic"] = False
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(synthetic_panel.PanelError) as refusal:
        synthetic_panel.build(forged)
    assert "synthetic" in str(refusal.value)


def test_a_hand_edited_source_file_is_refused(source, tmp_path):
    forged = tmp_path / "edited"
    shutil.copytree(source, forged)
    weather = forged / synthetic_panel.WEATHER_FILE
    weather.write_bytes(weather.read_bytes() + b"\n")
    with pytest.raises(synthetic_panel.PanelError) as refusal:
        synthetic_panel.build(forged)
    assert synthetic_panel.WEATHER_FILE in str(refusal.value)


def test_the_panel_manifest_declares_what_the_panel_is_and_is_not(source, built):
    _out, manifest = built
    assert manifest["format"] == synthetic_panel.PANEL_FORMAT
    assert manifest["provenance"] == "synthetic"
    assert manifest["synthetic"] is True
    assert manifest["seed"] == SEED
    block = manifest["provenance_block"]
    # The retired prohibition is gone from the manifest's bytes too: the artifact built from
    # this panel may be registered and activated -- as the demonstration it declares.
    assert block["must_not_be_registered"] is False
    assert block["must_not_be_activated"] is False
    assert block["servable_by_risk"] is True
    assert block["demonstration_only"] is True
    assert block["validated_against_observed_fires"] is False
    # A panel of invented values cannot be presented as a measurement of the phenomenon.
    assert "validates" in block["is_not"]
    assert manifest["columns"] == list(synthetic.PANEL_COLUMNS)
    assert [entry["name"] for entry in manifest["features"]] == list(ARTIFACT.names)
    assert manifest["coverage"] == {
        name: manifest["counts"]["comuna_days"] for name in ARTIFACT.names
    }


def test_the_panel_repeats_the_artifact_marker_rather_than_paraphrasing_it(built):
    """One condition, two documents: the panel quotes the marker it is fitted into."""
    _out, manifest = built
    block = manifest["provenance_block"]
    marker = train_synthetic.SYNTHETIC_MARKER
    assert block["serving_conditions"] == marker["serving_conditions"]
    for key in (
        "must_not_be_registered",
        "must_not_be_activated",
        "servable_by_risk",
        "demonstration_only",
        "validated_against_observed_fires",
    ):
        assert block[key] is marker[key], key


def published_prose(tmp_path, capsys) -> str:
    """Every sentence the panel publishes: its source, its manifest and its CLI output."""
    source = tmp_path / "source"
    synthetic.write(
        source,
        generate(start="2016-12-01", end="2016-12-10", comunas=("05101", "05102")),
        generated_at=GENERATED_AT,
    )
    out = tmp_path / "panel"
    assert synthetic_panel.main(["--source", str(source), "--out", str(out)]) == 0
    printed = capsys.readouterr().out
    manifest = read_manifest(out / synthetic_panel.MANIFEST_FILE)
    return "\n".join(
        [
            Path(synthetic_panel.__file__).read_text(encoding="utf-8"),
            json.dumps(manifest["provenance_block"], ensure_ascii=False),
            *manifest["notes"],
            *manifest["limits"],
            printed,
        ]
    )


def test_the_panel_states_the_demonstration_condition_and_never_the_retired_prohibition(
    tmp_path, capsys
):
    # Whitespace is collapsed before the scan: a rewrite can re-wrap the paragraph and a
    # word-per-line ban is still the same ban.
    prose = " ".join(published_prose(tmp_path, capsys).split()).lower()
    for retired in RETIRED_PROHIBITIONS:
        assert retired not in prose, (
            f"the panel still publishes the retired prohibition {retired!r}: the artifact "
            f"built from it declares must_not_be_registered=false and "
            f"must_not_be_activated=false, so the two products of this pipeline would "
            f"contradict each other"
        )
    # What replaced it, in the artifact's own vocabulary: what the values are, what has not
    # been checked, and the one condition under which the artifact may be served.
    for claim in (
        "invented from the seed",
        "unobserved ignition",
        "weather-driven spread",
        "checked against an observed fire",
        "may be served only as a declared synthetic demonstration",
        "every surface that presents its output must say so",
    ):
        assert claim in prose, claim


# ---------------------------------------------------------------------------
# Determinism, through the files the public interface writes
# ---------------------------------------------------------------------------


def test_the_same_seed_writes_the_same_panel_and_manifest(tmp_path):
    for root in (tmp_path / "a", tmp_path / "b"):
        source = root / "source"
        synthetic.write(source, generate(), generated_at=GENERATED_AT)
        panel, manifest = synthetic_panel.build(source)
        synthetic_panel.write(root / "panel", panel, manifest)
    for name in (synthetic_panel.PANEL_FILE, synthetic_panel.MANIFEST_FILE):
        assert (tmp_path / "a" / "panel" / name).read_bytes() == (
            tmp_path / "b" / "panel" / name
        ).read_bytes(), name


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def test_the_cli_writes_the_panel_and_the_manifest_and_prints_the_counts(tmp_path, capsys):
    source = tmp_path / "source"
    synthetic.write(
        source,
        generate(start="2016-12-01", end="2016-12-10", comunas=("05101", "05102")),
        generated_at=GENERATED_AT,
    )
    out = tmp_path / "panel"
    code = synthetic_panel.main(["--source", str(source), "--out", str(out)])
    printed = capsys.readouterr().out
    assert code == 0
    for name in (synthetic_panel.PANEL_FILE, synthetic_panel.MANIFEST_FILE):
        assert (out / name).is_file(), name
    manifest = read_manifest(out / synthetic_panel.MANIFEST_FILE)
    assert manifest["counts"]["comuna_days"] == 2 * 10
    assert "comuna-days: 20" in printed
    assert "synthetic" in printed
    # What the CLI says about service is the artifact's condition, not the retired ban.
    assert "declared synthetic demonstration" in printed


def test_the_cli_refuses_a_source_without_its_manifest(tmp_path, capsys):
    empty = tmp_path / "empty"
    empty.mkdir()
    code = synthetic_panel.main(["--source", str(empty), "--out", str(tmp_path / "panel")])
    assert code == 2
    assert synthetic_panel.MANIFEST_FILE in capsys.readouterr().err
