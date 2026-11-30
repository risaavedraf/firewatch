"""The synthetic generator: two halves, a declared seed, and weather on quiet days.

The shape here is the whole task, so the tests check the shape and not the numbers'
realism:

* an **event registry** keyed by comuna CUT with a local date, one row per fire, so the
  label is a per-event fact instead of the first difference of a counter;
* **daily weather on every day of the range**, including the days with no fire, at one
  declared point per comuna -- that is the gap `assemble.py` ends on and the reason a
  panel built from event-attached readings learns from *whether* a reading exists.

The vocabulary is not invented here either: the ten provenance columns are
`assemble.PANEL_COLUMNS`, the seven features, their order and their units are the
artifact descriptor's, and the seven-day `precip_sum` window is
`assemble.precipitation_sum`'s. Those three are asserted, not assumed.

Everything is observed through the public interface and through the files the CLI
writes, offline (``tests/conftest.py`` blocks sockets), with a fixed ``generated_at`` so
a rerun of the same seed is byte-identical.
"""

from __future__ import annotations

import csv
import datetime as dt
import json
from pathlib import Path

import pytest

import assemble
import centroids
import synthetic

GENERATED_AT = "2026-11-06T00:00:00Z"

ARTIFACT = assemble.load_artifact(assemble.DEFAULT_ARTIFACT)

#: Three comunas of the shipped cut list: the capital, a coastal comuna and the
#: archipelago one (eight polygon parts, and a centroid between islands). A point per
#: comuna is what both meteorology sources answer for, so the archipelago is the case
#: where a per-comuna point is least obvious and most worth pinning.
COMUNAS = ("05101", "05102", "05104")


def build(start: str = "2016-11-01", end: str = "2016-12-31", comunas=COMUNAS, seed=7):
    """Generate a dataset through the public entry point, with no files written."""
    config = synthetic.SyntheticConfig(
        seed=seed,
        start=dt.date.fromisoformat(start),
        end=dt.date.fromisoformat(end),
        comunas=tuple(comunas),
    )
    return synthetic.generate(config)


def rows_of(path: Path) -> list[dict[str, str]]:
    """Read a generated CSV as dictionaries, keeping the empty cells as empty strings."""
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def header_of(path: Path) -> list[str]:
    with path.open(encoding="utf-8", newline="") as handle:
        return next(csv.reader(handle))


def write(dataset, out: Path, generated_at: str | None = None) -> dict:
    return synthetic.write(out, dataset, generated_at=generated_at)


# ---------------------------------------------------------------------------
# Determinism: one seed, one file
# ---------------------------------------------------------------------------


def test_the_same_seed_writes_byte_identical_files_with_no_flag(tmp_path):
    """Determinism by default: no wall clock is written unless the caller pins one."""
    first, second = tmp_path / "first", tmp_path / "second"
    write(build(), first)
    write(build(), second)
    for name in ("events.csv", "weather.csv", "manifest.json"):
        assert (first / name).read_bytes() == (second / name).read_bytes(), name
    manifest = json.loads((first / "manifest.json").read_text(encoding="utf-8"))
    assert "generated_at" not in manifest


def test_a_pinned_timestamp_is_recorded_and_still_reproducible(tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    write(build(), first, generated_at=GENERATED_AT)
    write(build(), second, generated_at=GENERATED_AT)
    assert (first / "manifest.json").read_bytes() == (second / "manifest.json").read_bytes()
    manifest = json.loads((first / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["generated_at"] == GENERATED_AT


def test_a_different_seed_writes_different_files(tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    write(build(seed=7), first)
    write(build(seed=8), second)
    # The data, not just the manifest's seed field: both halves move.
    assert (first / "weather.csv").read_bytes() != (second / "weather.csv").read_bytes()
    assert (first / "events.csv").read_bytes() != (second / "events.csv").read_bytes()
    manifest = json.loads((second / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["seed"] == 8


def test_the_seed_and_every_generator_parameter_are_recorded(tmp_path):
    dataset = build()
    manifest = write(dataset, tmp_path / "out")
    assert manifest["seed"] == dataset.config.seed == 7
    weather = manifest["parameters"]["weather"]
    fire = manifest["parameters"]["fire"]
    for name in (
        "annual_mean_degC",
        "seasonal_amplitude_degC",
        "wet_day_probability_by_month",
        "wind_mean_kmh",
        "radiation_summer_wm2",
    ):
        assert name in weather, name
    for name in (
        "daily_fire_rate_peak",
        "seasonality_by_month",
        "humidity_coefficient_per_pct",
        "burned_ha_median",
    ):
        assert name in fire, name
    assert len(weather["wet_day_probability_by_month"]) == 12
    assert len(fire["seasonality_by_month"]) == 12


def test_the_files_declare_their_synthetic_provenance(tmp_path):
    """S4: the document says what it is, so a single row copied out still does too."""
    out = tmp_path / "out"
    manifest = write(build(), out)
    assert manifest["synthetic"] is True
    assert manifest["provenance"] == "synthetic"
    provenance = manifest["provenance_block"]
    assert provenance["must_not_be_registered"] is True
    assert provenance["must_not_be_activated"] is True
    assert provenance["regenerable_from"]["seed"] == 7
    for name in ("events.csv", "weather.csv"):
        rows = rows_of(out / name)
        assert rows
        assert {row["source"] for row in rows} == {"synthetic"}
    assert "must not be registered" in " ".join(synthetic.summary(build(), manifest))


# ---------------------------------------------------------------------------
# Half 2: weather on every day, quiet ones included
# ---------------------------------------------------------------------------


def test_the_grid_is_exactly_the_declared_civil_days():
    dataset = build(start="2016-12-01", end="2016-12-10")
    assert dataset.exported_dates == tuple(dt.date(2016, 12, day) for day in range(1, 11))
    # The same civil-day window assemble.py cuts a comuna-day in: one rule, not two.
    assert dataset.exported_dates == assemble.civil_day_window(dt.date(2016, 12, 10), 10)
    # Six modelled days before the first exported one, and only those.
    assert dataset.warmup_dates == assemble.civil_day_window(
        dt.date(2016, 11, 30), synthetic.WARMUP_DAYS
    )
    assert dataset.dates[0] == dt.date(2016, 11, 25)
    assert dataset.dates[-1] == dt.date(2016, 12, 10)


def test_every_comuna_day_has_a_weather_row_including_the_quiet_ones(tmp_path):
    dataset = build()
    out = tmp_path / "out"
    write(dataset, out)
    weather = rows_of(out / "weather.csv")
    grid = {(cut, date) for cut in dataset.config.comunas for date in dataset.dates}
    keys = {(row["cut"], dt.date.fromisoformat(row["local_date"])) for row in weather}
    assert keys == grid
    assert len(weather) == len(grid), "a duplicated comuna-day would hide a missing one"

    exported = {(cut, date) for cut in dataset.config.comunas for date in dataset.exported_dates}
    fire_days = synthetic.fire_days(dataset.events)
    quiet = exported - set(fire_days)
    assert quiet, "the window must contain days with no fire, or the grid proves nothing"
    # A quiet comuna-day is a full row: every feature cell has a value, because the
    # weather is an independent series and not something attached to a fire.
    for row in weather:
        key = (row["cut"], dt.date.fromisoformat(row["local_date"]))
        if key not in quiet:
            continue
        for name in synthetic.weather_columns()[len(synthetic.WEATHER_KEY_COLUMNS) : -1]:
            assert row[name] != "", (key, name)


def test_the_weather_header_is_the_artifact_vocabulary_plus_the_daily_amount():
    assert synthetic.weather_columns() == [
        "cut",
        "comuna",
        "provincia",
        "region",
        "local_date",
        "temp_max",
        "temp_min",
        "humidity_rel",
        "wind_speed",
        "wind_dir",
        synthetic.DAILY_PRECIPITATION_COLUMN,
        "radiation_sol",
        "source",
    ]
    # The panel is the assembler's ten columns plus the artifact's seven, in its order:
    # the shape the front already consumes, not a second one.
    assert synthetic.PANEL_COLUMNS == (*assemble.PANEL_COLUMNS, *ARTIFACT.names)
    assert [entry["column"] for entry in synthetic.panel_projection()] == list(
        synthetic.PANEL_COLUMNS
    )


def test_the_committed_cut_list_supplies_both_the_cut_and_the_declared_point(tmp_path):
    out = tmp_path / "out"
    manifest = write(build(start="2016-12-01", end="2016-12-03"), out)
    mapping = centroids.load_centroids()
    assert [entry["cut"] for entry in manifest["comunas"]] == list(COMUNAS)
    for entry in manifest["comunas"]:
        committed = mapping.centroid(entry["cut"])
        assert entry["comuna"] == committed.name
        assert entry["provincia"] == committed.provincia
        assert entry["latitude"] == round(committed.latitude, centroids.COORDINATE_DECIMALS)
        assert entry["longitude"] == round(committed.longitude, centroids.COORDINATE_DECIMALS)


def test_the_seven_day_window_is_complete_on_the_first_exported_day():
    """The warm-up days are the reason `precip_sum` is not empty on the first row."""
    dataset = build(start="2016-12-01", end="2016-12-10", comunas=("05102",))
    by_date = {
        row.local_date: row.values[synthetic.DAILY_PRECIPITATION_COLUMN] for row in dataset.weather
    }
    window = assemble.civil_day_window(dataset.exported_dates[0], 7)
    readings = {date: [by_date[date]] for date in window}
    accumulation = assemble.precipitation_sum(readings, end=dataset.exported_dates[0])
    assert accumulation.covered_days == 7
    assert accumulation.value == pytest.approx(
        round(sum(by_date[date] for date in window), 2), abs=1e-9
    )
    assert window[0] in dataset.warmup_dates


def test_every_weather_value_is_inside_the_artifacts_declared_range():
    dataset = build(start="2016-12-01", end="2016-12-31")
    for row in dataset.weather:
        for feature in dataset.features:
            value = row.values[synthetic.FEATURE_RULES[feature.name].daily_column]
            assert feature.minimum <= value <= feature.maximum, (row.cut, feature.name, value)
    assert dataset.clipped == {name: 0 for name in synthetic.FEATURE_ORDER}


def test_a_comuna_and_a_day_are_the_unit_so_a_subset_reproduces_the_full_rows():
    """The per-(comuna, day) stream is what makes a small offline run a strict subset."""
    full = build(start="2016-12-01", end="2016-12-10")
    part = build(start="2016-12-04", end="2016-12-06", comunas=("05102",))
    kept = {
        (row.cut, row.local_date): row.values
        for row in full.weather
        if row.cut == "05102" and dt.date(2016, 12, 4) <= row.local_date <= dt.date(2016, 12, 6)
    }
    assert kept
    part_rows = {
        (row.cut, row.local_date): row.values
        for row in part.weather
        if dt.date(2016, 12, 4) <= row.local_date <= dt.date(2016, 12, 6)
    }
    assert part_rows == kept


# ---------------------------------------------------------------------------
# Half 1: the event registry
# ---------------------------------------------------------------------------


def test_each_fire_row_has_a_shipped_cut_and_a_local_date_in_the_range(tmp_path):
    dataset = build()
    out = tmp_path / "out"
    write(dataset, out)
    rows = rows_of(out / "events.csv")
    assert rows, "the window must contain fires, or the label has nothing to be positive on"
    shipped = {entry.cut for entry in centroids.load_centroids().entries}
    for row in rows:
        assert row["cut"] in shipped, row["cut"]
        assert row["comuna"], "the registry must name the comuna, not only its CUT"
        date = dt.date.fromisoformat(row["local_date"])
        assert dataset.exported_dates[0] <= date <= dataset.exported_dates[-1]
        assert row["local_date"] == date.isoformat()
        assert float(row["burned_ha"]) > 0.0


def test_the_registry_has_one_row_per_fire_and_never_collapses_a_day(tmp_path):
    dataset = build()
    out = tmp_path / "out"
    write(dataset, out)
    rows = rows_of(out / "events.csv")
    identifiers = [row["event_id"] for row in rows]
    assert len(set(identifiers)) == len(rows)
    per_day: dict[tuple[str, str], int] = {}
    for row in rows:
        key = (row["cut"], row["local_date"])
        per_day[key] = per_day.get(key, 0) + 1
    # Two fires on one comuna-day stay two rows: the registry is per fire, and the
    # panel is where they collapse. A registry that deduplicated would erase events.
    assert max(per_day.values()) >= 2
    assert sum(per_day.values()) == len(rows)
    assert len(rows) > len(per_day)


def test_the_label_is_a_per_event_fact_and_not_a_counter_difference(tmp_path):
    dataset = build(start="2016-11-01", end="2016-12-31")
    out = tmp_path / "out"
    write(dataset, out)
    # The registry carries per-event facts only: no cumulative counter to difference.
    assert header_of(out / "events.csv") == list(synthetic.EVENT_COLUMNS)
    assert not [name for name in synthetic.EVENT_COLUMNS if name.endswith("_act")]

    days = synthetic.fire_days(dataset.events)
    rows = rows_of(out / "events.csv")
    assert {(row["cut"], dt.date.fromisoformat(row["local_date"])) for row in rows} == set(days)
    # Presence, not a count: a day with two fires is ONE positive comuna-day.
    assert sum(days.values()) == len(dataset.events)
    assert max(days.values()) >= 2

    # A cumulative counter would leave every comuna-day after the first fire positive.
    # Here the positive days after a first fire are a minority of those days.
    after_first: set[tuple[str, dt.date]] = set()
    for cut in dataset.config.comunas:
        first = min(date for comuna, date in days if comuna == cut)
        after_first |= {(cut, date) for date in dataset.exported_dates if date > first}
    assert len(set(days) & after_first) < len(after_first) // 2

    # And a fire day is followed by a quiet comuna-day that still has its weather row:
    # that quiet row is exactly what a difference of a counter cannot express.
    quiet_after = [
        (cut, date)
        for cut, date in days
        if date + dt.timedelta(days=1) <= dataset.exported_dates[-1]
        and (cut, date + dt.timedelta(days=1)) not in days
    ]
    assert quiet_after
    weather = {(row.cut, row.local_date) for row in dataset.weather}
    for cut, date in quiet_after[:5]:
        assert (cut, date + dt.timedelta(days=1)) in weather


def test_a_winter_window_draws_no_fire_and_still_has_a_complete_weather_grid(tmp_path):
    """The boundary this task exists for: a range whose label is all zeros."""
    dataset = build(start="2016-07-14", end="2016-07-20", comunas=COMUNAS)
    out = tmp_path / "out"
    write(dataset, out)
    assert dataset.events == ()
    weather = rows_of(out / "weather.csv")
    assert header_of(out / "events.csv") == list(synthetic.EVENT_COLUMNS)
    assert len(weather) == len(COMUNAS) * len(dataset.dates)
    assert {row["cut"] for row in weather} == set(COMUNAS)
    assert [row["local_date"] for row in weather if row["cut"] == "05101"] == [
        date.isoformat() for date in dataset.dates
    ]


# ---------------------------------------------------------------------------
# The feature vocabulary is the artifact's, not this module's
# ---------------------------------------------------------------------------


def test_the_daily_rules_carry_the_artifacts_units_and_windows():
    dataset = build(start="2016-12-01", end="2016-12-02")
    assert tuple(feature.name for feature in dataset.features) == ARTIFACT.names
    for feature in dataset.features:
        declared = ARTIFACT.feature(feature.name)
        assert feature.unit == declared.unit
        assert synthetic.FEATURE_RULES[feature.name].unit == declared.unit
        assert (feature.minimum, feature.maximum) == (declared.minimum, declared.maximum)
    assert synthetic.FEATURE_RULES["precip_sum"].serving_window_days == (
        synthetic.PRECIPITATION_WINDOW_DAYS
    )
    assert synthetic.PRECIPITATION_WINDOW_DAYS == assemble.PRECIPITATION_WINDOW_DAYS


def copy_artifact(path: Path, *, mutation) -> Path:
    """Copy the committed artifact, apply `mutation` to it, and return the new path."""
    document = json.loads(assemble.DEFAULT_ARTIFACT.read_text(encoding="utf-8"))
    mutation(document["features"])
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def small_config() -> synthetic.SyntheticConfig:
    return synthetic.SyntheticConfig(
        seed=7,
        start=dt.date(2016, 12, 1),
        end=dt.date(2016, 12, 2),
        comunas=("05101",),
    )


def test_an_artifact_that_declares_another_unit_is_refused(tmp_path):
    def mutate(features):
        for feature in features:
            if feature["name"] == "radiation_sol":
                feature["unit"] = "MJ/m2"

    artifact = copy_artifact(tmp_path / "artifact.json", mutation=mutate)
    with pytest.raises(synthetic.SyntheticError) as refusal:
        synthetic.generate(small_config(), artifact_path=artifact)
    assert "radiation_sol" in str(refusal.value)


def test_an_artifact_missing_a_feature_is_refused(tmp_path):
    def mutate(features):
        features[:] = [feature for feature in features if feature["name"] != "wind_dir"]

    artifact = copy_artifact(tmp_path / "artifact.json", mutation=mutate)
    with pytest.raises(synthetic.SyntheticError) as refusal:
        synthetic.generate(small_config(), artifact_path=artifact)
    assert "wind_dir" in str(refusal.value)


def test_an_artifact_that_reorders_the_features_is_refused(tmp_path):
    def mutate(features):
        features[0], features[1] = features[1], features[0]

    artifact = copy_artifact(tmp_path / "artifact.json", mutation=mutate)
    with pytest.raises(synthetic.SyntheticError) as refusal:
        synthetic.generate(small_config(), artifact_path=artifact)
    assert "order" in str(refusal.value)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def test_the_cli_writes_the_three_files_and_prints_the_counts(tmp_path, capsys):
    out = tmp_path / "cli"
    code = synthetic.main(
        [
            "--seed",
            "7",
            "--start",
            "2016-12-01",
            "--end",
            "2016-12-05",
            "--comunas",
            "05101,05102",
            "--out",
            str(out),
            "--generated-at",
            GENERATED_AT,
        ]
    )
    printed = capsys.readouterr().out
    assert code == 0
    for name in ("events.csv", "weather.csv", "manifest.json"):
        assert (out / name).exists(), name
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    # Five exported days, plus the six warm-up days the seven-day window needs.
    assert manifest["range"]["exported_days"] == 5
    assert manifest["range"]["warmup_days"] == 6
    assert manifest["counts"]["weather_rows"] == 2 * 11
    assert manifest["counts"]["comuna_days"] == 10
    assert "comuna-days: 10" in printed
    assert "synthetic" in printed


def test_the_cli_refuses_a_comuna_that_is_not_in_the_shipped_cut_list(tmp_path, capsys):
    code = synthetic.main(
        [
            "--start",
            "2016-12-01",
            "--end",
            "2016-12-02",
            "--comunas",
            "05999",
            "--out",
            str(tmp_path / "cli"),
        ]
    )
    assert code == 2
    assert "05999" in capsys.readouterr().err


def test_the_cli_refuses_a_range_that_ends_before_it_starts(tmp_path, capsys):
    code = synthetic.main(
        [
            "--start",
            "2016-12-05",
            "--end",
            "2016-12-01",
            "--comunas",
            "05101",
            "--out",
            str(tmp_path / "cli"),
        ]
    )
    assert code == 2
    assert "before" in capsys.readouterr().err
