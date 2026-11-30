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
import inspect
import json
import random
import statistics
from collections.abc import Callable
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
        "ignition_probability_peak",
        "spread_probability_peak",
        "seasonality_by_month",
        "humidity_coefficient_per_pct",
        "antecedent_precip_coefficient_per_mm",
        "reference_antecedent_precip_mm",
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
    # The label's two streams are keyed by (comuna, day) as well, in namespaces of their
    # own, so a smaller run draws the fires of the bigger one: the ignition of a comuna-day
    # is not a function of the range it was asked for. The window is one this seed
    # populates, so the comparison is not two empty lists agreeing.
    imps = build(start="2016-12-05", end="2016-12-09", comunas=("05101",))
    imps_events = [
        event
        for event in full.events
        if event.cut == "05101" and dt.date(2016, 12, 5) <= event.local_date <= dt.date(2016, 12, 9)
    ]
    assert imps.events
    assert list(imps.events) == imps_events
    # And the sharpest form of the same claim: a run over ONE exported day reproduces
    # that day's fires exactly. The label reads the seven days before its own day, so a
    # run whose range is one day still has to reach the same six warm-up days and the
    # same accumulation -- a running total would start empty here and drift.
    first_fire_day = min(event.local_date for event in imps_events)
    alone = build(
        start=first_fire_day.isoformat(), end=first_fire_day.isoformat(), comunas=("05101",)
    )
    assert alone.events
    assert list(alone.events) == [
        event
        for event in full.events
        if event.cut == "05101" and event.local_date == first_fire_day
    ]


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
# The label: an unobserved ignition, then the weather-driven spread
# ---------------------------------------------------------------------------

#: The declared sample of the independence test below: the whole shipped cut list over
#: every exported civil day of 2016 (a leap year). Small enough to run offline in a
#: second, large enough that each quartile of a weather variable holds thousands of
#: comuna-days and tens of ignitions.
INDEPENDENCE_START = "2016-01-01"
INDEPENDENCE_END = "2016-12-31"
INDEPENDENCE_DAYS = 366

#: The tolerances the independence claim is stated with, and why they are these:
#: the ignition uniform of a stratum of n comuna-days is U(0,1), so its mean has a
#: standard deviation of 0.289/sqrt(n) -- about 0.005 for a quartile of this sample, which
#: makes 0.03 six of them. The ignition COUNT of a stratum is compared with the count the
#: month-only probability expects (36), which is a Poisson-ish fluctuation of about 16 %,
#: so 0.60..1.50 is roughly two and a half of those. Neither interval is wide enough to
#: pass a draw that reads one cell of the weather.
UNIFORM_MEAN_TOLERANCE = 0.03
IGNITION_RATIO_MINIMUM = 0.60
IGNITION_RATIO_MAXIMUM = 1.50


def weather_vector() -> dict[str, float]:
    """One comuna-day's seven daily cells, as the label receives them."""
    return {
        "temp_max": 31.0,
        "temp_min": 14.0,
        "humidity_rel": 28.0,
        "wind_speed": 5.5,
        "wind_dir": 210.0,
        synthetic.DAILY_PRECIPITATION_COLUMN: 0.0,
        "radiation_sol": 350.0,
    }


def test_the_ignition_draw_does_not_depend_on_the_days_weather():
    """S5(a): stratify comuna-days by a weather variable and check the draw is flat.

    The ignition term is the one part of the label that must not be recoverable from the
    seven cells, so it is checked twice against a declared sample -- every exported
    comuna-day of 2016 for the whole shipped cut list, at the fixed seed `build()` uses:

    * the ignition UNIFORM itself, whose stratum mean must straddle 0.5: it is a draw from
      U(0,1) taken in a namespace the weather never writes to, so a stratum of it has no
      reason to be high or low whatever the weather was that day;
    * the ignition COUNT, compared with the count the month-only probability expects.
      The expectation is per cell and depends on the month alone, so it is the season
      that is conditioned away and the weather that is left.

    The stratification is the month, then four quartiles of the weather variable inside
    it, and the four ordinal quarters are pooled across months. Cutting inside the month
    is what keeps the test honest: the ignition rate is ALLOWED to follow the season, and
    in this region a hot day is a summer day, so a year-wide temperature quartile would
    measure the calendar and call it a leak.

    A label drawn from a logit over the day's cells (what this module used to do) fails
    both: its uniform would be the same number for every cell of a month, and its rate
    would follow the temperature.
    """
    # The structural half of the same claim: there is no argument to pass the weather in.
    assert list(inspect.signature(synthetic.ignition_probability).parameters) == [
        "date",
        "params",
    ], "an ignition probability that accepts the cells can be a function of them"

    dataset = build(start=INDEPENDENCE_START, end=INDEPENDENCE_END, comunas=())
    params = dataset.config.fire
    seed = dataset.config.seed
    exported = set(dataset.exported_dates)
    assert len(dataset.comunas) > 1
    cells = [row for row in dataset.weather if row.local_date in exported]
    assert len(cells) == len(dataset.comunas) * INDEPENDENCE_DAYS

    draws = {
        (row.cut, row.local_date): (
            synthetic.ignition_stream(seed, row.cut, row.local_date).random(),
            synthetic.ignition_probability(row.local_date, params),
        )
        for row in cells
    }
    assert sum(1 for uniform, p in draws.values() if uniform < p) >= 50, (
        "the sample has to contain enough ignitions for a rate to mean anything"
    )

    for variable, minimum_gap in (("temp_max", 4.0), ("humidity_rel", 15.0)):
        observed = [0, 0, 0, 0]
        expected = [0.0, 0.0, 0.0, 0.0]
        uniforms = [[], [], [], []]
        levels = [[], [], [], []]
        for month in range(1, 13):
            month_cells = [row for row in cells if row.local_date.month == month]
            ordered = sorted(
                month_cells, key=lambda row: (row.values[variable], row.cut, row.local_date)
            )
            size = len(ordered) // 4
            for index in range(4):
                for row in ordered[index * size : (index + 1) * size]:
                    key = (row.cut, row.local_date)
                    uniform, probability = draws[key]
                    uniforms[index].append(uniform)
                    levels[index].append(row.values[variable])
                    expected[index] += probability
                    observed[index] += uniform < probability
        # The stratification has to separate the weather, or a flat result proves nothing.
        gap = statistics.mean(levels[3]) - statistics.mean(levels[0])
        assert gap > minimum_gap, (variable, gap)
        for index in range(4):
            assert expected[index] > 20.0, (variable, index, expected[index])
            assert statistics.mean(uniforms[index]) == pytest.approx(
                0.5, abs=UNIFORM_MEAN_TOLERANCE
            ), (variable, index, statistics.mean(uniforms[index]))
            ratio = observed[index] / expected[index]
            assert IGNITION_RATIO_MINIMUM <= ratio < IGNITION_RATIO_MAXIMUM, (
                variable,
                index,
                observed[index],
                round(expected[index], 1),
                round(ratio, 3),
            )


def test_identical_weather_can_carry_either_label_because_the_ignition_differs():
    """S5(b): the label is not a function of the feature vector.

    Built directly instead of mined out of the panel: one weather vector, one date, and
    two ignition draws. Below `p_ignition` the day carries an ignition and a fire follows
    whatever the spread probability says; above it the same cells are a quiet day. The
    probability of the vector is one number, so a label that read only the cells could
    not take both values.
    """
    params = synthetic.FireParameters()
    values = weather_vector()
    date = dt.date(2017, 1, 15)
    ignition = synthetic.ignition_probability(date, params)
    # A dry week: the antecedent dryness term of the spread is at its declared reference,
    # so this test isolates the ignition uniform and nothing else moves under it.
    dry_week_mm = 0.0
    spread = synthetic.spread_probability(values, date, params, antecedent_precip_mm=dry_week_mm)
    assert 0.0 < ignition < 1.0
    assert 0.0 < spread < 1.0
    assert synthetic.fire_probability(
        values, date, params, antecedent_precip_mm=dry_week_mm
    ) == pytest.approx(1.0 - (1.0 - ignition) * (1.0 - spread), abs=1e-12)

    above_both = 1.0 - 1e-12
    labels = {
        synthetic.fire_drawn(
            values,
            date,
            params,
            ignition_uniform=0.0,
            weather_uniform=above_both,
            antecedent_precip_mm=dry_week_mm,
        ),
        synthetic.fire_drawn(
            values,
            date,
            params,
            ignition_uniform=above_both,
            weather_uniform=above_both,
            antecedent_precip_mm=dry_week_mm,
        ),
    }
    assert labels == {True, False}
    # The same cells are a quiet day again when the ignition is absent and the weather
    # term does not fire either, so the difference is the ignition draw and nothing else.
    assert not synthetic.fire_drawn(
        values,
        date,
        params,
        ignition_uniform=above_both,
        weather_uniform=above_both,
        antecedent_precip_mm=dry_week_mm,
    )

    # And the two-uniform draw realises the declared product exactly: a sweep over both
    # draws reproduces the probability of the one vector.
    rng = random.Random(11)
    draws = 4000
    hits = sum(
        1
        for _ in range(draws)
        if synthetic.fire_drawn(
            values,
            date,
            params,
            ignition_uniform=rng.random(),
            weather_uniform=rng.random(),
            antecedent_precip_mm=dry_week_mm,
        )
    )
    assert hits / draws == pytest.approx(
        synthetic.fire_probability(values, date, params, antecedent_precip_mm=dry_week_mm),
        abs=0.02,
    )


def call_without(function: Callable[..., object], *arguments: object, **keywords: object) -> object:
    """Call `function` with exactly these arguments, whatever its signature declares.

    The tests below assert that a call OMITTING a required argument fails. A type checker
    rightly refuses that call at build time, so the deliberate omission goes through this
    one indirection: the runtime `TypeError` is what is being asserted, and the name says
    so at the call site.
    """
    return function(*arguments, **keywords)


class FixedStream(random.Random):
    """A stream whose `random()` always returns the declared value.

    It is a real `random.Random` (the declared parameter type) so the two streams can be
    handed to the draw directly, with no arithmetic standing between the test and the
    comparison it asserts.
    """

    def __init__(self, value: float) -> None:
        super().__init__(0)
        self._fixed = value

    def random(self) -> float:
        return self._fixed


def test_the_spread_reads_the_trailing_precipitation_of_its_days_window():
    """S3: the spread is the day's weather AND the antecedent dryness, not the month.

    One vector, one date, and only the trailing week's accumulation changes. A spread
    that read the month instead -- what this module did while the month stood in for the
    antecedent dryness -- returns one number for all of them, so the ladder below could
    not descend. The quantity on the ladder is the one the panel exposes as `precip_sum`:
    the civil days ending on and including the day the label belongs to.
    """
    params = synthetic.FireParameters()
    values = weather_vector()
    date = dt.date(2017, 1, 15)
    assert params.seasonality_by_month[date.month - 1] > 0.0, (
        "a month the season gates to zero would make the comparison vacuous"
    )

    # The argument is keyword-only and has NO default: a caller cannot leave it out and
    # get the month back as its stand-in.
    parameter = inspect.signature(synthetic.spread_probability).parameters["antecedent_precip_mm"]
    assert parameter.kind is inspect.Parameter.KEYWORD_ONLY
    assert parameter.default is inspect.Parameter.empty
    with pytest.raises(TypeError):
        # The cells alone are not enough to draw a spread any more.
        call_without(synthetic.spread_probability, values, date, params)

    ladder = [
        synthetic.spread_probability(values, date, params, antecedent_precip_mm=millimetres)
        for millimetres in (0.0, 2.0, 10.0, 40.0)
    ]
    assert ladder == sorted(ladder, reverse=True), ladder
    assert ladder[0] > ladder[1] > ladder[2] > ladder[3] > 0.0, ladder
    # The same cells twice, and the day's probability follows the same way: the only
    # difference between these two numbers is how wet the previous week was.
    dry = synthetic.fire_probability(values, date, params, antecedent_precip_mm=0.0)
    wet = synthetic.fire_probability(values, date, params, antecedent_precip_mm=40.0)
    assert dry > wet


def test_the_antecedent_window_is_the_panels_precip_sum_window_and_ignores_the_range():
    """The label for day t reads its own day and the six before it, as `precip_sum` does.

    Read through `assemble.precipitation_sum` rather than through a second aggregation,
    so the label's dryness and the model's `precip_sum` cell cannot drift into two
    quantities under one name.
    """
    cut = "05102"
    dataset = build(start="2016-12-01", end="2016-12-10", comunas=(cut,))
    cells = {(row.cut, row.local_date): row.values for row in dataset.weather}
    for date in (
        dataset.exported_dates[0],
        dataset.exported_dates[4],
        dataset.exported_dates[-1],
    ):
        window = assemble.civil_day_window(date, synthetic.PRECIPITATION_WINDOW_DAYS)
        assert window[-1] == date
        assert len(window) == synthetic.PRECIPITATION_WINDOW_DAYS
        readings = {
            day: [cells[(cut, day)][synthetic.DAILY_PRECIPITATION_COLUMN]] for day in window
        }
        accumulation = assemble.precipitation_sum(readings, end=date)
        assert accumulation.value is not None, accumulation.reason
        assert synthetic.antecedent_precipitation(cells, cut, date) == pytest.approx(
            accumulation.value, abs=1e-9
        )

    # The window is DERIVED, not accumulated: a run whose range is that single day reads
    # the same days out of the same per-(comuna, day) streams, so it draws the same
    # accumulation the ten-day run drew. A running total would start empty here.
    date = dataset.exported_dates[4]
    alone = build(start=date.isoformat(), end=date.isoformat(), comunas=(cut,))
    alone_cells = {(row.cut, row.local_date): row.values for row in alone.weather}
    assert synthetic.antecedent_precipitation(alone_cells, cut, date) == pytest.approx(
        synthetic.antecedent_precipitation(cells, cut, date), abs=1e-9
    )


def test_an_incomplete_antecedent_window_is_refused_instead_of_shortened():
    """Six of seven days is a different quantity, exactly as `assemble` refuses it."""
    cut = "05102"
    end = dt.date(2016, 12, 10)
    window = assemble.civil_day_window(end, synthetic.PRECIPITATION_WINDOW_DAYS)
    cells = {(cut, day): {synthetic.DAILY_PRECIPITATION_COLUMN: 1.0} for day in window[1:]}
    with pytest.raises(synthetic.SyntheticError) as refusal:
        synthetic.antecedent_precipitation(cells, cut, end)
    assert cut in str(refusal.value)
    assert str(synthetic.PRECIPITATION_WINDOW_DAYS) in str(refusal.value)


def test_a_caller_cannot_draw_a_fire_without_passing_the_ignition_stream():
    """Finding 2: dropping the ignition stream is a TypeError, never a fallback.

    A default here would put the label back in the weather's hands and no test would
    notice, so the parameters are asserted to carry none and the calls that omit them are
    asserted to fail. The positive control then shows what the argument buys: the same
    cells and the same weather draw, with the ignition alone deciding the label.
    """
    point = synthetic.ComunaPoint(
        cut="05101",
        name="Valparaíso",
        provincia="Valparaíso",
        region="Valparaíso",
        latitude=-33.05,
        longitude=-71.62,
    )
    params = synthetic.FireParameters()
    values = weather_vector()
    date = dt.date(2017, 1, 15)
    for name in ("ignition_rng", "fire_rng", "antecedent_precip_mm"):
        parameter = inspect.signature(synthetic._fires_for).parameters[name]
        assert parameter.kind is inspect.Parameter.KEYWORD_ONLY, name
        assert parameter.default is inspect.Parameter.empty, (
            f"{name} carries a default; a caller that omits it would fall back instead of "
            f"failing, and a label drawn without the ignition stream is the weather alone"
        )

    quiet_weather = FixedStream(1.0 - 1e-12)
    with pytest.raises(TypeError):
        call_without(
            synthetic._fires_for,
            point,
            date,
            values,
            params,
            fire_rng=quiet_weather,
            antecedent_precip_mm=0.0,
        )
    with pytest.raises(TypeError):
        call_without(
            synthetic._fires_for,
            point,
            date,
            values,
            params,
            ignition_rng=quiet_weather,
            antecedent_precip_mm=0.0,
        )

    # Ignition present, weather absent: one fire. The weather draw is the same in the
    # call below it, so the difference is the ignition stream and nothing else.
    assert synthetic._fires_for(
        point,
        date,
        values,
        params,
        ignition_rng=FixedStream(0.0),
        fire_rng=quiet_weather,
        antecedent_precip_mm=0.0,
    )
    assert (
        synthetic._fires_for(
            point,
            date,
            values,
            params,
            ignition_rng=quiet_weather,
            fire_rng=quiet_weather,
            antecedent_precip_mm=0.0,
        )
        == []
    )


def test_the_registry_carries_a_label_no_weather_only_draw_can_reproduce():
    """Finding 2, end to end: the ignition draw is load-bearing on the real registry.

    Two runs, the same seed and the same range, and the only difference is the ignition
    probability driven to (almost) nothing. The weather streams, the spread term, the
    windows and the multiplicity are identical, so the difference between the two
    registries is the ignition and nothing else. A caller that dropped the ignition draw
    would make these two runs equal, and this count would be zero.
    """
    params = synthetic.FireParameters()
    full = build(start=INDEPENDENCE_START, end=INDEPENDENCE_END, comunas=())
    quiet = synthetic.generate(
        synthetic.SyntheticConfig(
            seed=full.config.seed,
            start=dt.date.fromisoformat(INDEPENDENCE_START),
            end=dt.date.fromisoformat(INDEPENDENCE_END),
            comunas=(),
            fire=synthetic.FireParameters(ignition_probability_peak=1e-12),
        )
    )
    positive = set(synthetic.fire_days(full.events))
    weather_only = set(synthetic.fire_days(quiet.events))
    # The spread half did not change, so removing the ignition cannot ADD a fire.
    assert not weather_only - positive
    ignition_only = sorted(positive - weather_only)
    assert len(ignition_only) >= 50, len(ignition_only)
    for cut, date in ignition_only[:20]:
        assert synthetic.ignition_stream(full.config.seed, cut, date).random() < (
            synthetic.ignition_probability(date, params)
        ), (cut, date)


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
