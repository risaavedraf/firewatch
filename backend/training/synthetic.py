"""Synthetic fire events and the daily weather that exists on the quiet days too.

WHY THIS MODULE EXISTS, AND WHAT IT DOES NOT CLAIM.

`assemble.py` ends on a gap: the CONAF registry attaches meteorology to EVENTS, so a
comuna-day without a fire has no reading at all and every feature cell is empty exactly
on the rows whose label is `0`. A model trained on that panel learns from *whether a
reading exists* -- which is the label -- instead of from its value. This module produces
the two halves the owner authorised as the vehicle of the front's engineering: an event
registry keyed by comuna CUT with a local date, and daily weather at ONE DECLARED POINT
PER COMUNA on every day of the range, quiet ones included.

It is a testbed, not an observation. Every value here is invented from a seed; nothing
here measures the phenomenon, validates the phenomenon, or may be registered in `models`
or activated. The manifest states that in its own bytes, and the rows carry
`source=synthetic` so a single row copied out of either CSV still says where it came
from. The values are not versioned: `backend/training/out/` is git-ignored and the data
is regenerated from the seed.

THE SHAPE IS NOT INVENTED HERE. It is the shape that already exists twice in the
repository, and the generator checks itself against both:

* the ten provenance/label columns are `assemble.PANEL_COLUMNS`;
* the seven feature columns, their order and their units are the ones
  `backend/services/inference/testdata/logistic.json` declares, read at run time through
  `assemble.load_artifact`. A feature this module would produce that the artifact does
  not declare, an artifact feature with no rule here, or a unit that disagrees, is a
  refusal -- never a conversion. `wind_speed` is the one conversion, `km/h / 3.6`, the
  same factor `classify` applies; `radiation_sol` is a daily MEAN irradiance in `W/m2`,
  which is what the artifact and `risk` declare, and NOT the `MJ/m2` daily integral
  `meteo.py` reports (`seasons.check_artifact_units` records that disagreement and
  nothing converts it).

The 17 columns of the panel this source projects into, in order:

    assemble.PANEL_COLUMNS                                         (10)
    temp_max, temp_min, humidity_rel, wind_speed, wind_dir,
    precip_sum, radiation_sol                                      (7, artifact order)

`panel_projection()` maps each of the 17 to where it comes from here, column by column.
Three of them are derived and not copied: `fire_today` and `fire_count` from the
presence and number of registry rows for the comuna-day, `burned_ha` from their sum, and
`precip_sum` from the seven civil days of the daily amount. `comuna_unresolved` is empty
because every CUT comes from the committed cut list; `meteorology_readings` is `0`
because the weather is an independent series and nothing is attached to an event.

TWO THINGS THIS SOURCE CARRIES THAT THE DESIGN HANDOFF DOES NOT, and why:

1. `precip_mm` instead of `precip_sum` in the daily file. `precip_sum` is a SEVEN
   civil-day accumulation in `mm`, so a daily table cannot carry it under that name
   without meaning two quantities under one word. The daily column is the day's amount,
   the name `design/firewatch-v1-vuelo/model-data/generate.py` gives it internally
   (`daily_precipitation`), and the seven-day sum is the panel's step -- the one
   `assemble.precipitation_sum` already implements and refuses to shrink to six days.
2. Six warm-up days before the first exported day, with weather and no events. They
   exist for the same reason they exist in the design handoff: the first exported
   comuna-day must already have a complete seven-day window, or its `precip_sum` would
   be empty for a reason that is not a missing reading.

And one thing it deliberately does NOT carry: no cell is ever empty. The design handoff
injects sensor outages to exercise the panel's absence rules; this source has no
missing readings at all, so an empty cell downstream can only come from the panel's own
coverage rule and never from `instrumentation == the label`.

THE LABEL IS AN UNOBSERVED IGNITION PLUS A SPREAD, not a logit over the same day's
cells. A comuna-day catches fire when one of two things happens, and they are drawn from
two streams that share no seed material:

* an **ignition** -- ``p_ignition = ignition_probability_peak * seasonality_by_month``,
  a function of the month and of nothing else. It has no argument to take the day's
  weather through, so it cannot be recovered from the seven cells the model reads;
* a **spread** -- ``p_spread = seasonality_by_month * logistic(weather terms)``, the
  term the day's own cells drive, so the cells keep the influence a fire model is
  supposed to find. It reads the day's weather AND the antecedent dryness: the trailing
  ``PRECIPITATION_WINDOW_DAYS`` civil days of precipitation, the same accumulation the
  panel exposes as ``precip_sum``, enters the logit in millimetres. A week of rain
  shortens the spread; a dry week leaves it at the declared base.

The day's probability is ``1 - (1 - p_ignition)(1 - p_spread)`` and the label is one
two-uniform draw off the two terms. That keeps the weather informative and removes the
*tight* form of the leak: a score on this panel no longer measures how well a model can
reproduce the generator's own arithmetic, because the ignition half of the label is not
in the vector. It is still synthetic data, and it still validates nothing about observed
fires.

The spread's window is a LOOKUP over per-(comuna, day) cells, not a running total: day
``t``'s six preceding days are drawn from their own streams, so the same window is
reproduced whether the run covers one day or four seasons. A window the modelled range
does not carry is refused rather than shortened, for the reason
``assemble.precipitation_sum`` refuses six of seven days: it is a different quantity.

DETERMINISM. One `random.Random` per (comuna, civil day) for the regional weather, one
per comuna for its offsets, one per (comuna, civil day) for the day's fire draws (the
spread term, the multiplicity and the burned area), and one per (comuna, civil day) for
the ignition in a namespace of its own, each seeded from
`sha256(namespace|seed|parts)` and drawn with `Random.random()` only (`*_spread` is one
multiplication of it, `_normal` is `NormalDist.inv_cdf` of it). A row
therefore depends on its own seed material and nothing else: a run over fewer comunas or
fewer days reproduces the rows of the bigger run byte for byte, and the same seed
produces the same bytes. A wall clock is written only when `--generated-at` pins one,
so a rerun with no flag is byte-identical too. The two label streams being separate
hashes is what makes ignition and weather independent by CONSTRUCTION rather than by an
assumption about the coefficients.

Run it as::

    python backend/training/synthetic.py --seed 20261001 \\
        --start 2016-07-01 --end 2018-06-30 --out backend/training/out/synthetic
    python backend/training/synthetic.py --comunas 05101,05109 \\
        --start 2016-11-09 --end 2016-11-20
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import math
import random
import statistics
import sys
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import assemble
import centroids

REPO_ROOT = Path(__file__).resolve().parents[2]

#: Where a run writes by default: under the package's ignored `out/`, because the
#: values are regenerable from the seed and are never part of the repository.
DEFAULT_OUT = REPO_ROOT / "backend/training/out/synthetic"

#: The declared seed and range of a default run. Two seasons, so a default run has both
#: a fire season and a wet one; a smaller run is the same rows with fewer comunas/days.
DEFAULT_SEED = 20261001
DEFAULT_START = dt.date(2016, 7, 1)
DEFAULT_END = dt.date(2018, 6, 30)

#: The civil zone every daily window is cut in. It is the same string `assemble.py`,
#: `meteo.py` and `risk/internal/features` carry: a day cut elsewhere is a different
#: question about the same date, and Chile's DST makes a day 23 or 25 hours long twice
#: a year.
TIMEZONE = assemble.TIMEZONE

#: `precip_sum`'s window, taken from the assembler rather than retyped: seven civil
#: days, ending on and including the reference date.
PRECIPITATION_WINDOW_DAYS = assemble.PRECIPITATION_WINDOW_DAYS

#: The warm-up: the six days before the first exported day, modelled so that the first
#: exported comuna-day already has its seven-day window complete.
WARMUP_DAYS = PRECIPITATION_WINDOW_DAYS - 1

#: The generator's path, as the manifest writes it.
GENERATOR = "backend/training/synthetic.py"

#: What every row of both files declares about itself.
SOURCE = "synthetic"

#: The namespace the per-cell seed material is hashed with. Changing it changes every
#: value, so it is versioned rather than implied.
STREAM_NAMESPACE = "firewatch-synthetic/v1"

#: The ignition draw's own part of that material. It is a different string from the
#: weather's ("region", per civil day) and the comuna's offsets ("comuna"), so the
#: ignition stream is a separate hash: no weather value is reachable from it. Changing
#: this string re-draws every ignition and nothing else.
IGNITION_NAMESPACE = "ignition"

#: The day's fire draws -- the spread term, the multiplicity and the burned area -- all
#: come from this one part, keyed by (comuna, civil day).
FIRE_DRAW_NAMESPACE = "fire"

#: The daily precipitation column. Not `precip_sum`: the panel's `precip_sum` is the
#: seven-day accumulation, and this is one day's amount in millimetres.
DAILY_PRECIPITATION_COLUMN = "precip_mm"

#: The artifact's feature order, mirrored here so imports stay side-effect free. It is
#: checked against the descriptor on every run (`check_feature_contract`), in both
#: directions, so this tuple cannot drift from the contract it mirrors.
FEATURE_ORDER = (
    "temp_max",
    "temp_min",
    "humidity_rel",
    "wind_speed",
    "wind_dir",
    "precip_sum",
    "radiation_sol",
)

#: The panel's key, label and provenance columns, in the assembler's order, plus the
#: artifact's features. This is the whole of the shape the front already consumes.
PANEL_COLUMNS = (*assemble.PANEL_COLUMNS, *FEATURE_ORDER)

#: The event registry's columns, in output order. Every one of them is a per-event fact:
#: there is no cumulative counter, and therefore nothing whose first difference could be
#: mistaken for the label.
EVENT_COLUMNS = (
    "event_id",
    "cut",
    "comuna",
    "provincia",
    "region",
    "local_date",
    "burned_ha",
    "source",
)

#: The weather file's key columns, then one column per feature (in the artifact's order,
#: with `precip_sum` replaced by the daily amount it is accumulated from), then the
#: provenance column.
WEATHER_KEY_COLUMNS = ("cut", "comuna", "provincia", "region", "local_date")


class SyntheticError(Exception):
    """A failure the operator must fix; the CLI prints it instead of a traceback."""


# ---------------------------------------------------------------------------
# The feature vocabulary: the artifact is the authority, and this is what it means
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FeatureRule:
    """How one declared input is produced here, and what the two sides aggregate.

    The unit is this module's DECLARATION of what it writes; it is compared with the
    artifact's declared unit before a row is drawn. `source_unit` is the unit the value
    is drawn in when that is not the artifact's (wind: km/h), and `conversion` records
    the one factor applied.
    """

    name: str
    unit: str
    daily_column: str
    daily_semantics: str
    panel_aggregation: str
    serving_aggregation: str
    serving_window_days: int
    decimals: int
    source_unit: str = ""
    conversion: str = ""

    def as_dict(self, declared: assemble.ArtifactFeature) -> dict:
        """The manifest entry for this feature, next to the artifact's own declared bound."""
        entry = {
            "name": self.name,
            "unit": self.unit,
            "artifact_unit": declared.unit,
            "matches_artifact": self.unit == declared.unit,
            "daily_column": self.daily_column,
            "daily_semantics": self.daily_semantics,
            "panel_aggregation": self.panel_aggregation,
            "panel_window_days": self.serving_window_days,
            "serving_aggregation": self.serving_aggregation,
            "serving_window_days": self.serving_window_days,
            "decimals": self.decimals,
            "artifact_min": declared.minimum,
            "artifact_max": declared.maximum,
        }
        if self.source_unit:
            entry["source_unit"] = self.source_unit
        if self.conversion:
            entry["conversion"] = self.conversion
        return entry


#: The single table that says how a name is produced. Validated against the artifact in
#: both directions by `check_feature_contract`, and the values are clamped to the
#: artifact's own declared range as they are drawn.
FEATURE_RULES: dict[str, FeatureRule] = {
    "temp_max": FeatureRule(
        name="temp_max",
        unit="degC",
        daily_column="temp_max",
        daily_semantics="the maximum 2 m air temperature of the civil day",
        panel_aggregation="maximum of the civil day's readings",
        serving_aggregation="maximum of the stored readings of the civil day in progress",
        serving_window_days=1,
        decimals=1,
    ),
    "temp_min": FeatureRule(
        name="temp_min",
        unit="degC",
        daily_column="temp_min",
        daily_semantics="the minimum 2 m air temperature of the civil day",
        panel_aggregation="minimum of the civil day's readings",
        serving_aggregation="minimum of the stored readings of the civil day in progress",
        serving_window_days=1,
        decimals=1,
    ),
    "humidity_rel": FeatureRule(
        name="humidity_rel",
        unit="%",
        daily_column="humidity_rel",
        daily_semantics="the mean relative humidity of the civil day",
        panel_aggregation="mean of the civil day's readings",
        serving_aggregation="the latest instantaneous reading",
        serving_window_days=1,
        decimals=1,
    ),
    "wind_speed": FeatureRule(
        name="wind_speed",
        unit="m/s",
        source_unit="km/h",
        daily_column="wind_speed",
        daily_semantics="the mean 10 m wind speed of the civil day",
        panel_aggregation="mean of the civil day's readings, converted to m/s",
        serving_aggregation="the latest instantaneous reading, converted to m/s",
        serving_window_days=1,
        decimals=2,
        conversion="km/h / 3.6 = m/s, the factor classify applies",
    ),
    "wind_dir": FeatureRule(
        name="wind_dir",
        unit="deg",
        daily_column="wind_dir",
        daily_semantics="the dominant direction of the civil day, degrees from where it blows",
        panel_aggregation="dominant direction of the civil day, degrees from where it blows",
        serving_aggregation="the latest instantaneous reading, degrees from where it blows",
        serving_window_days=1,
        decimals=1,
    ),
    "precip_sum": FeatureRule(
        name="precip_sum",
        unit="mm",
        source_unit="mm",
        daily_column=DAILY_PRECIPITATION_COLUMN,
        daily_semantics=(
            "the civil day's precipitation total in millimetres -- one day's amount, "
            "not a rate and not the seven-day accumulation"
        ),
        panel_aggregation=(
            f"sum of the {PRECIPITATION_WINDOW_DAYS} civil days ending on and including "
            f"the reference date"
        ),
        serving_aggregation=(
            f"sum of the last {PRECIPITATION_WINDOW_DAYS} local days of the history, today included"
        ),
        serving_window_days=PRECIPITATION_WINDOW_DAYS,
        decimals=2,
        conversion="",
    ),
    "radiation_sol": FeatureRule(
        name="radiation_sol",
        unit="W/m2",
        daily_column="radiation_sol",
        daily_semantics=("the civil day's mean surface irradiance in W/m2 -- not a daily integral"),
        panel_aggregation="daily mean irradiance, not a daily integral",
        serving_aggregation=(
            "the latest instantaneous reading in W/m2, not converted to a daily integral"
        ),
        serving_window_days=1,
        decimals=1,
    ),
}


def weather_columns() -> list[str]:
    """The weather file's header: the key, one column per feature, then the source."""
    return [
        *WEATHER_KEY_COLUMNS,
        *(FEATURE_RULES[name].daily_column for name in FEATURE_ORDER),
        "source",
    ]


def check_feature_contract(artifact: assemble.Artifact) -> tuple[assemble.ArtifactFeature, ...]:
    """Prove this module and the artifact describe the same vocabulary, in one order.

    Fails on a feature this module would produce that the artifact does not declare, on
    a declared feature with no rule here (silence there would drop a declared input), on
    a different ORDER (the CSV header would stop matching the panel) and on a unit that
    disagrees -- which is refused, never converted.
    """
    unknown = sorted(set(FEATURE_RULES) - set(artifact.names))
    if unknown:
        raise SyntheticError(
            f"the artifact declares no feature named {', '.join(unknown)}; a name this "
            f"generator produces must appear in its vocabulary"
        )
    missing = sorted(set(artifact.names) - set(FEATURE_RULES))
    if missing:
        raise SyntheticError(
            f"no rule for the artifact feature {', '.join(missing)}; every declared input "
            f"needs a daily rule, even when the answer is that it cannot be produced"
        )
    if tuple(artifact.names) != FEATURE_ORDER:
        raise SyntheticError(
            f"the artifact declares its features as {', '.join(artifact.names)}, but this "
            f"generator writes them as {', '.join(FEATURE_ORDER)}; the header has to be "
            f"the artifact's order, so the order is corrected here and not silently sorted"
        )
    for name in FEATURE_ORDER:
        rule = FEATURE_RULES[name]
        declared = artifact.feature(name)
        if rule.unit != declared.unit:
            raise SyntheticError(
                f"{name}: this generator writes {rule.unit!r} but the artifact declares "
                f"{declared.unit!r}; converting is a reinterpretation of the value, so the "
                f"feature is refused instead (see seasons.check_artifact_units)"
            )
    return artifact.features


# ---------------------------------------------------------------------------
# Declared parameters
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class WeatherParameters:
    """Every number the weather is drawn from, in the unit the drawing happens in."""

    #: The latitude the annual mean refers to, and how much colder a degree further
    #: south is. Both are declared so a comuna's climate is derived, not looked up.
    reference_latitude: float = -33.05
    latitude_lapse_degC_per_degree: float = 0.8
    annual_mean_degC: float = 14.5
    seasonal_amplitude_degC: float = 5.5
    #: Day of the year the cosine peaks: the warmest day, then half a year later the
    #: coldest. 20 January, so the fire seasonality below and this peak agree.
    warmest_day_of_year: int = 20
    #: The cycle uses a tropical year so it does not jump by a day at a leap boundary.
    tropical_year_days: float = 365.25
    diurnal_range_degC: float = 11.0
    minimum_diurnal_range_degC: float = 1.0
    day_noise_sigma_degC: float = 2.0
    humidity_mean_pct: float = 68.0
    humidity_seasonal_amplitude_pct: float = 12.0
    humidity_noise_sigma_pct: float = 8.0
    #: Month 1..12 -> the probability that the day is wet. Valparaíso's winter is wet
    #: and its summer is dry, and that is most of what the seasonality of the label is.
    wet_day_probability_by_month: tuple[float, ...] = (
        0.02,
        0.03,
        0.06,
        0.12,
        0.24,
        0.34,
        0.36,
        0.30,
        0.20,
        0.10,
        0.05,
        0.03,
    )
    wet_day_cooling_degC: float = 3.0
    wet_day_humidity_lift_pct: float = 12.0
    wet_day_wind_lift_kmh: float = 8.0
    #: A wet day's amount: lognormal, so it is positive and right-skewed, truncated at
    #: the declared maximum instead of drawing a 300 mm day.
    precipitation_median_mm: float = 3.0
    precipitation_sigma: float = 0.9
    precipitation_max_mm: float = 120.0
    wind_mean_kmh: float = 12.0
    wind_sigma_kmh: float = 5.0
    #: A floor and a ceiling on the wind: the floor keeps the direction defined (a
    #: measured calm would leave `wind_dir` with no value to write), the ceiling keeps
    #: the row inside the artifact's declared range.
    wind_min_kmh: float = 1.0
    wind_max_kmh: float = 100.0
    wind_direction_summer_deg: float = 225.0
    wind_direction_winter_deg: float = 315.0
    wind_direction_noise_deg: float = 45.0
    #: Mean daily irradiance in W/m2: the summer peak, and the winter fraction of it.
    radiation_summer_wm2: float = 380.0
    radiation_winter_fraction: float = 0.35
    radiation_wet_factor: float = 0.55
    radiation_noise_sigma_wm2: float = 35.0
    #: Per-comuna offsets from the regional day, drawn once per CUT. They are what makes
    #: two comunas of the same region differ on the same day without breaking the
    #: regional coherence a fire season has.
    comuna_temp_spread_degC: float = 1.0
    comuna_humidity_spread_pct: float = 5.0
    comuna_wind_spread_kmh: float = 4.0
    comuna_wind_direction_spread_deg: float = 25.0
    comuna_radiation_spread_wm2: float = 30.0
    comuna_precipitation_spread: float = 0.4

    def __post_init__(self) -> None:
        if len(self.wet_day_probability_by_month) != 12:
            raise SyntheticError(
                "wet_day_probability_by_month must have one probability per month, "
                f"got {len(self.wet_day_probability_by_month)}"
            )
        for month, probability in enumerate(self.wet_day_probability_by_month, start=1):
            if not 0.0 <= probability <= 1.0:
                raise SyntheticError(
                    f"the wet-day probability of month {month} is {probability}, not a probability"
                )
        if self.diurnal_range_degC <= 0 or self.day_noise_sigma_degC < 0:
            raise SyntheticError("the diurnal range must be positive and the noise non-negative")
        if not 0.0 < self.radiation_winter_fraction <= 1.0:
            raise SyntheticError("radiation_winter_fraction must be in (0, 1]")
        if self.tropical_year_days <= 0:
            raise SyntheticError("tropical_year_days must be positive")

    def as_dict(self) -> dict:
        """The declared parameters, as the manifest records them."""
        return _jsonable(asdict(self))


@dataclass(frozen=True)
class FireParameters:
    """Every number the label is drawn from, and nothing that could be a feature."""

    #: The probability that a comuna-day carries at least one ignition at the seasonal
    #: peak, BEFORE the month multiplier. It is the whole of the ignition term: the day's
    #: weather is not an argument of the function that uses it, so no cell of the panel
    #: can reproduce it. This is the parameter that makes the label not a function of the
    #: feature vector, and the manifest reports the observed rate next to it.
    ignition_probability_peak: float = 0.03
    #: Month 1..12 -> a multiplier on BOTH terms, because it is the season: it gates an
    #: ignition and it gates a spread. It is ZERO in the three winter months, so a winter
    #: comuna-day cannot carry a fire whatever its weather is -- that guarantee is exact
    #: instead of a small probability, because neither term can be positive and the label
    #: has to express a window of zeros.
    #:
    #: It is NOT the antecedent dryness, and it must not be read as a stand-in for it: the
    #: dryness is how much rain fell, which `antecedent_precip_coefficient_per_mm` reads.
    #: The month is the calendar the region's fire season follows, and a wet March and a
    #: dry March are the same month.
    seasonality_by_month: tuple[float, ...] = (
        1.0,
        0.92,
        0.55,
        0.18,
        0.05,
        0.0,
        0.0,
        0.0,
        0.05,
        0.16,
        0.45,
        0.82,
    )
    #: The spread probability of a comuna-day that sits on all three reference values, has
    #: no rain today, no rain in the trailing window either, and is at the seasonal peak:
    #: the base of the weather logit, and not a daily rate.
    spread_probability_peak: float = 0.14
    #: The weather term, in log-odds per unit, around three declared reference values.
    #: The coefficients are positive where more fire is expected (heat, wind) and
    #: negative where less is (humidity, a wet day).
    temp_coefficient_per_degC: float = 0.05
    humidity_coefficient_per_pct: float = -0.015
    wind_coefficient_per_ms: float = 0.05
    wet_day_coefficient: float = -0.9
    #: The antecedent dryness, in log-odds per millimetre of the trailing
    #: `PRECIPITATION_WINDOW_DAYS` accumulation -- the quantity the panel carries as
    #: `precip_sum`. It is the term S3 asks for next to the day's cells: the rain that fell
    #: over days t-6..t, not the calendar, shortens the spread. At the default it is
    #: comparable to `wet_day_coefficient` over a storm: 5 mm in the window halves the odds
    #: (exp(-0.6) = 0.55), and the same wet day is penalised twice, once as today's rain and
    #: once for what it left behind. The coefficient is negative by CONTRACT -- more rain
    #: cannot raise the spread -- and it is declared here so the manifest reports it.
    antecedent_precip_coefficient_per_mm: float = -0.12
    #: The accumulation the coefficient is centred on: zero, a rainless week. It is the
    #: antecedent analogue of the three reference values below, and it is why
    #: `spread_probability_peak` stays the probability of a dry week at the seasonal peak.
    reference_antecedent_precip_mm: float = 0.0
    reference_temp_degC: float = 24.0
    reference_humidity_pct: float = 55.0
    reference_wind_ms: float = 3.3
    #: A ceiling on the per-day probability, so no comuna-day is a certainty. It caps the
    #: COMBINED probability: the spread term is the one that is shortened, so that
    #: 1 - (1 - p_ignition)(1 - p_spread) can never exceed this value, and the draw off
    #: the two terms stays exact.
    max_daily_probability: float = 0.5
    #: A fire day can carry more than one fire; that is the case a counter cannot express
    #: and this registry can, because it is one row per fire.
    multiple_fire_probability: float = 0.14
    max_fires_per_day: int = 3
    #: Burned area per event: lognormal in hectares, truncated at the declared maximum
    #: and floored at the smallest representable value so a fire always burned something.
    burned_ha_median: float = 1.2
    burned_ha_sigma: float = 1.4
    burned_ha_max: float = 500.0
    burned_ha_decimals: int = 2

    def __post_init__(self) -> None:
        if len(self.seasonality_by_month) != 12:
            raise SyntheticError(
                "seasonality_by_month must have one multiplier per month, "
                f"got {len(self.seasonality_by_month)}"
            )
        if not all(value >= 0.0 for value in self.seasonality_by_month):
            raise SyntheticError("a month's seasonality multiplier cannot be negative")
        if not 0.0 < self.ignition_probability_peak < 1.0:
            raise SyntheticError(
                f"ignition_probability_peak is {self.ignition_probability_peak}; it is a "
                f"probability that has to leave room for a quiet day, so it is strictly "
                f"between 0 and 1"
            )
        if not 0.0 < self.spread_probability_peak < 1.0:
            raise SyntheticError(
                f"spread_probability_peak is {self.spread_probability_peak}; it is the base "
                f"of a logit, so it must be strictly between 0 and 1"
            )
        if not 0.0 < self.max_daily_probability <= 1.0:
            raise SyntheticError("max_daily_probability must be in (0, 1]")
        if self.antecedent_precip_coefficient_per_mm > 0.0:
            raise SyntheticError(
                f"antecedent_precip_coefficient_per_mm is "
                f"{self.antecedent_precip_coefficient_per_mm}; a wetter trailing week "
                f"cannot make a fire more likely, so the coefficient is negative or zero"
            )
        if self.reference_antecedent_precip_mm < 0.0:
            raise SyntheticError(
                f"reference_antecedent_precip_mm is {self.reference_antecedent_precip_mm}; "
                f"an accumulation in millimetres cannot be negative"
            )
        if not 0.0 <= self.multiple_fire_probability <= 1.0:
            raise SyntheticError("multiple_fire_probability must be a probability")
        if self.max_fires_per_day < 1:
            raise SyntheticError("max_fires_per_day must be at least 1")
        if self.burned_ha_median <= 0 or self.burned_ha_sigma < 0:
            raise SyntheticError("burned_ha_median must be positive and its sigma non-negative")

    def as_dict(self) -> dict:
        """The declared parameters, as the manifest records them."""
        return _jsonable(asdict(self))


@dataclass(frozen=True)
class SyntheticConfig:
    """One run: the seed, the exported range, and which comunas.

    `start` is the first day the PANEL exports; the generator models `WARMUP_DAYS` more
    before it so that day's seven-day precipitation window is complete. `comunas` empty
    means the whole shipped cut list.
    """

    seed: int = DEFAULT_SEED
    start: dt.date = DEFAULT_START
    end: dt.date = DEFAULT_END
    comunas: tuple[str, ...] = ()
    weather: WeatherParameters = WeatherParameters()
    fire: FireParameters = FireParameters()

    def __post_init__(self) -> None:
        if isinstance(self.seed, bool) or not isinstance(self.seed, int):
            raise SyntheticError(
                f"the seed is {self.seed!r}; it is an integer so the bytes do not depend on "
                f"how a string is hashed"
            )
        if self.end < self.start:
            raise SyntheticError(f"the range ends ({self.end}) before it starts ({self.start})")
        for cut in self.comunas:
            if not cut:
                raise SyntheticError("a requested comuna CUT is empty")


# ---------------------------------------------------------------------------
# Deterministic draws: one uniform, one transformation, no hidden state
# ---------------------------------------------------------------------------

_NORMAL = statistics.NormalDist()


def _stream(seed: int, *parts: str) -> random.Random:
    """Return the stream a cell draws from, derived from the seed and its own name.

    Deriving from sha256(seed, parts) instead of walking one sequence is what makes a
    row independent of the range it was generated in: the same (comuna, day) draws the
    same numbers whether the run covers one week or four seasons. A caller that needs a
    stream of its own passes a part no one else uses (`IGNITION_NAMESPACE`,
    `FIRE_DRAW_NAMESPACE`): separate material means separate hashes, and therefore two
    streams that share no draw.
    """
    material = "|".join((STREAM_NAMESPACE, str(seed), *parts))
    digest = hashlib.sha256(material.encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def ignition_stream(seed: int, cut: str, date: dt.date) -> random.Random:
    """The (comuna, day) ignition draw's own stream, in a namespace of its own.

    The material is `STREAM_NAMESPACE | seed | "ignition" | cut | date`, and the weather's
    is `STREAM_NAMESPACE | seed | "region" | date` or `... | "comuna" | cut`: different
    strings, so different hashes, so the ignition uniform is independent of every cell the
    weather produced. Nothing here takes a weather value, and nothing in the weather path
    can reach this stream, which is what the label's independence rests on instead of a
    coefficient.

    It is keyed by the same (comuna, day) as the cell, so a run over a subrange draws the
    ignition that comuna-day would get in a bigger run -- the same reproducibility the
    weather stream has, in a stream the weather cannot see.
    """
    return _stream(seed, IGNITION_NAMESPACE, cut, date.isoformat())


def _normal(rng: random.Random) -> float:
    """One standard normal draw from one uniform, clipped off the singular ends."""
    uniform = min(max(rng.random(), 1e-12), 1.0 - 1e-12)
    return _NORMAL.inv_cdf(uniform)


def _spread(rng: random.Random, maximum: float) -> float:
    """One uniform draw in [-maximum, +maximum]: one multiplication of `random()`."""
    return (2.0 * rng.random() - 1.0) * maximum


def _seasonal(date: dt.date, params: WeatherParameters) -> float:
    """+1 on the warmest day of the year, -1 half a year later, and smooth between."""
    day_of_year = date.timetuple().tm_yday
    phase = 2.0 * math.pi * (day_of_year - params.warmest_day_of_year)
    return math.cos(phase / params.tropical_year_days)


def _civil_days(first: dt.date, last: dt.date) -> tuple[dt.date, ...]:
    """The civil dates from `first` to `last`, inclusive, ascending."""
    if last < first:
        raise SyntheticError(f"the range ends ({last}) before it starts ({first})")
    return tuple(first + dt.timedelta(days=offset) for offset in range((last - first).days + 1))


def _jsonable(value: Any) -> Any:
    """Turn the dataclass parameter trees into JSON values (tuples become lists)."""
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, dt.date):
        return value.isoformat()
    return value


# ---------------------------------------------------------------------------
# The weather: one regional day, then each comuna's offsets from it
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class State:
    """One regional day: the synoptic weather the whole region shares."""

    seasonal: float
    wet: bool
    precipitation_mm: float
    temp_max_degC: float
    temp_min_degC: float
    humidity_pct: float
    wind_kmh: float
    wind_dir_deg: float
    radiation_wm2: float


@dataclass(frozen=True)
class Offsets:
    """One comuna's standing difference from the regional day, drawn once per CUT."""

    temp_degC: float
    humidity_pct: float
    wind_kmh: float
    wind_dir_deg: float
    radiation_wm2: float
    precipitation_factor: float


def regional_day(date: dt.date, params: WeatherParameters, rng: random.Random) -> State:
    """Draw one regional day: the season, the wet state, then the six quantities.

    The wet draw comes first and the rest follow it, because the rain is what couples
    them: a wet day is cooler, more humid, windier and darker. Uncorrelated draws would
    make this a random-number table instead of a plausible one -- and a label generated
    from it would be learnable from noise.
    """
    seasonal = _seasonal(date, params)
    wet = rng.random() < params.wet_day_probability_by_month[date.month - 1]
    precipitation = 0.0
    if wet:
        drawn = params.precipitation_median_mm * math.exp(params.precipitation_sigma * _normal(rng))
        precipitation = min(drawn, params.precipitation_max_mm)
    cooling = params.wet_day_cooling_degC if wet else 0.0
    mean_degC = params.annual_mean_degC + params.seasonal_amplitude_degC * seasonal - cooling
    half_range = params.diurnal_range_degC / 2.0
    temp_max = mean_degC + half_range + params.day_noise_sigma_degC * _normal(rng)
    temp_min = mean_degC - half_range + params.day_noise_sigma_degC * _normal(rng)
    humidity = (
        params.humidity_mean_pct
        - params.humidity_seasonal_amplitude_pct * seasonal
        + (params.wet_day_humidity_lift_pct if wet else 0.0)
        + params.humidity_noise_sigma_pct * _normal(rng)
    )
    wind = (
        params.wind_mean_kmh
        + (params.wet_day_wind_lift_kmh if wet else 0.0)
        + params.wind_sigma_kmh * _normal(rng)
    )
    wind = min(max(wind, params.wind_min_kmh), params.wind_max_kmh)
    # The prevailing direction rotates from the summer south-westerly to the winter
    # north-westerly; blending in degrees passes through west, which is declared here
    # rather than hidden: it is a direction, not a circular mean.
    winter_blend = (1.0 - seasonal) / 2.0
    prevailing = (
        params.wind_direction_summer_deg
        + (params.wind_direction_winter_deg - params.wind_direction_summer_deg) * winter_blend
    )
    direction = (prevailing + params.wind_direction_noise_deg * _normal(rng)) % 360.0
    clear_sky_fraction = (
        params.radiation_winter_fraction
        + (1.0 - params.radiation_winter_fraction) * (seasonal + 1.0) / 2.0
    )
    radiation = params.radiation_summer_wm2 * clear_sky_fraction * (
        params.radiation_wet_factor if wet else 1.0
    ) + params.radiation_noise_sigma_wm2 * _normal(rng)
    return State(
        seasonal=seasonal,
        wet=wet,
        precipitation_mm=precipitation,
        temp_max_degC=temp_max,
        temp_min_degC=temp_min,
        humidity_pct=humidity,
        wind_kmh=wind,
        wind_dir_deg=direction,
        radiation_wm2=radiation,
    )


def comuna_offsets(point: ComunaPoint, params: WeatherParameters, rng: random.Random) -> Offsets:
    """Draw one comuna's standing offsets from the regional day.

    The temperature offset is mostly the latitude: the committed centroid is what makes
    the far north of the region warmer and the south coast cooler, and the drawn spread
    is the part a point cannot explain.
    """
    lapse = params.latitude_lapse_degC_per_degree * (point.latitude - params.reference_latitude)
    return Offsets(
        temp_degC=lapse + _spread(rng, params.comuna_temp_spread_degC),
        humidity_pct=_spread(rng, params.comuna_humidity_spread_pct),
        wind_kmh=_spread(rng, params.comuna_wind_spread_kmh),
        wind_dir_deg=_spread(rng, params.comuna_wind_direction_spread_deg),
        radiation_wm2=_spread(rng, params.comuna_radiation_spread_wm2),
        precipitation_factor=1.0 + _spread(rng, params.comuna_precipitation_spread),
    )


def comuna_day_values(
    state: State, offsets: Offsets, params: WeatherParameters
) -> dict[str, float]:
    """Turn one regional day plus one comuna's offsets into the daily feature cells."""
    temp_max = state.temp_max_degC + offsets.temp_degC
    temp_min = state.temp_min_degC + offsets.temp_degC
    # A minimum at or above the maximum is not weather; the range is forced to at least
    # the declared minimum instead of being written out as an impossible day.
    temp_min = min(temp_min, temp_max - params.minimum_diurnal_range_degC)
    wind_kmh = max(state.wind_kmh + offsets.wind_kmh, params.wind_min_kmh)
    return {
        "temp_max": temp_max,
        "temp_min": temp_min,
        "humidity_rel": state.humidity_pct + offsets.humidity_pct,
        "wind_speed": wind_kmh / 3.6,
        "wind_dir": (state.wind_dir_deg + offsets.wind_dir_deg) % 360.0,
        DAILY_PRECIPITATION_COLUMN: state.precipitation_mm * offsets.precipitation_factor,
        "radiation_sol": state.radiation_wm2 + offsets.radiation_wm2,
    }


def _bounded(
    values: dict[str, float],
    features: tuple[assemble.ArtifactFeature, ...],
    clipped: dict[str, int],
) -> dict[str, float]:
    """Round every cell and clamp it into the artifact's declared range, counting clamps.

    The bound is the descriptor's, not this module's: a value the contract would refuse
    can therefore never reach the CSV, and `clipped_cells` makes a clip visible instead
    of leaving a pile-up at the edge unexplained.
    """
    bounded: dict[str, float] = {}
    for declared in features:
        rule = FEATURE_RULES[declared.name]
        value = values[rule.daily_column]
        if value < declared.minimum:
            value = declared.minimum
            clipped[declared.name] += 1
        elif value > declared.maximum:
            value = declared.maximum
            clipped[declared.name] += 1
        bounded[rule.daily_column] = round(value, rule.decimals)
    return bounded


# ---------------------------------------------------------------------------
# The label: an unobserved ignition, then the weather-driven spread
# ---------------------------------------------------------------------------


def _logistic(log_odds: float) -> float:
    """The inverse logit, written so neither tail overflows."""
    if log_odds >= 0.0:
        return 1.0 / (1.0 + math.exp(-log_odds))
    decay = math.exp(log_odds)
    return decay / (1.0 + decay)


def ignition_probability(date: dt.date, params: FireParameters) -> float:
    """The probability that one comuna-day carries at least one ignition.

    It is the season and nothing else: the month's multiplier times the declared peak.
    The day's temperature, humidity, wind, rain and radiation are not arguments, so they
    cannot be read back out of the result -- that is the whole of the design. A fire needs
    an ignition before it can spread, and an ignition is unobserved here, which is what
    keeps the label from being a function of the vector the model sees.

    The outcome is drawn from `ignition_stream`, a stream in a namespace of its own, so
    the draw and the weather are independent by construction and not by an assumption
    about how well the coefficients decorrelate them.
    """
    seasonality = params.seasonality_by_month[date.month - 1]
    return min(params.ignition_probability_peak * seasonality, params.max_daily_probability)


def antecedent_precipitation(
    cells: Mapping[tuple[str, dt.date], Mapping[str, float]],
    cut: str,
    date: dt.date,
) -> float:
    """The trailing precipitation of one comuna-day's own window, in millimetres.

    Days ``date - (PRECIPITATION_WINDOW_DAYS - 1) .. date``, summed from the daily amount
    the weather carries: the same window, the same days and the same quantity
    ``assemble.precipitation_sum`` accumulates into the panel's ``precip_sum`` cell. It is
    the antecedent-dryness input of the spread term -- a wet week behind a comuna-day
    shortens its spread, a rainless one leaves it at the declared base.

    It is a LOOKUP keyed by (comuna, day), never a running accumulator: each day of the
    window is drawn from its own (comuna, day) stream, so a cell's accumulation is the
    same whether the run covers one day or four seasons, and the order the loop walks has
    no bearing on it. That is the property the label's reproducibility rests on.

    A window the modelled range does not carry is REFUSED, not shortened to the days that
    exist: six of seven days is a different quantity under the same name, which is exactly
    the rule ``assemble.precipitation_sum`` applies. The ``WARMUP_DAYS`` before the first
    exported day exist so that no exported comuna-day can ever need this refusal.
    """
    window = assemble.civil_day_window(date, PRECIPITATION_WINDOW_DAYS)
    missing = [day for day in window if (cut, day) not in cells]
    if missing:
        raise SyntheticError(
            f"{cut} {date}: the antecedent window has no weather on {len(missing)} of its "
            f"{PRECIPITATION_WINDOW_DAYS} days (e.g. {missing[0]}); the {WARMUP_DAYS} "
            f"warm-up days exist so that a label never reads a window the modelled range "
            f"does not carry"
        )
    return math.fsum(cells[(cut, day)][DAILY_PRECIPITATION_COLUMN] for day in window)


def spread_probability(
    values: dict[str, float],
    date: dt.date,
    params: FireParameters,
    *,
    antecedent_precip_mm: float,
) -> float:
    """The probability that the day's ignition becomes a fire, given the weather.

    This is the weather-driven half, and it reads the two things S3 names: the day's own
    cells, and the ANTECEDENT DRYNESS -- ``antecedent_precip_mm``, the trailing window
    ``antecedent_precipitation()`` accumulates and the panel carries as ``precip_sum``, in
    log-odds per millimetre. A wet week shortens the spread; a rainless one contributes
    nothing, so the declared base is the probability of a dry week at the seasonal peak.

    The shape is the one the label had before -- a logit around three declared reference
    values, a wet-day penalty, positive where more fire is expected (heat, wind) and
    negative where less is (humidity, rain) -- plus the antecedent term, which is why a wet
    day is penalised twice: once as today's rain and once for what it left in the ground.

    The month multiplies the result because the month is the SEASON -- and it is the reason
    a winter comuna-day carries no fire at all whatever its wind does. The month is not the
    dryness: two Marches with different rain are the same month and different spreads, and
    ``antecedent_precip_mm`` is the only argument that tells them apart. It is keyword-only
    with no default so that a caller cannot omit it and silently fall back to the calendar.
    """
    seasonality = params.seasonality_by_month[date.month - 1]
    if seasonality <= 0.0:
        return 0.0
    base = min(max(params.spread_probability_peak, 1e-9), 1.0 - 1e-9)
    log_odds = math.log(base / (1.0 - base))
    log_odds += params.temp_coefficient_per_degC * (values["temp_max"] - params.reference_temp_degC)
    log_odds += params.humidity_coefficient_per_pct * (
        values["humidity_rel"] - params.reference_humidity_pct
    )
    log_odds += params.wind_coefficient_per_ms * (values["wind_speed"] - params.reference_wind_ms)
    if values[DAILY_PRECIPITATION_COLUMN] > 0.0:
        log_odds += params.wet_day_coefficient
    log_odds += params.antecedent_precip_coefficient_per_mm * (
        antecedent_precip_mm - params.reference_antecedent_precip_mm
    )
    return min(seasonality * _logistic(log_odds), params.max_daily_probability)


def _label_terms(
    values: dict[str, float],
    date: dt.date,
    params: FireParameters,
    *,
    antecedent_precip_mm: float,
) -> tuple[float, float]:
    """(p_ignition, p_spread), with the weather term shortened to respect the ceiling.

    `max_daily_probability` is a ceiling on the COMBINED probability, and the OR of the
    two terms is what makes the combination, so the spread term is the one that absorbs
    the cap: `1 - (1 - p_ignition)(1 - p_spread) <= max_daily_probability` for every cell.
    Keeping the cap here, in the only place the two are assembled, is what lets the draw in
    `fire_drawn` be exactly the probability in `fire_probability` and still be bounded.
    """
    ignition = ignition_probability(date, params)
    ceiling = params.max_daily_probability
    if ignition >= ceiling:
        return ceiling, 0.0
    room = (ceiling - ignition) / (1.0 - ignition)
    return ignition, min(
        spread_probability(values, date, params, antecedent_precip_mm=antecedent_precip_mm),
        room,
    )


def fire_probability(
    values: dict[str, float],
    date: dt.date,
    params: FireParameters,
    *,
    antecedent_precip_mm: float,
) -> float:
    """The probability of at least one fire on one comuna-day: the label's probability.

    `P = 1 - (1 - p_ignition)(1 - p_spread)`: a fire on this day is an ignition OR a
    spread, so the two are combined in the complement and never added as one logit. It is
    capped at `max_daily_probability`, so no comuna-day is a certainty.

    The label is then one draw off the two terms (`fire_drawn`) -- never a threshold on a
    running counter, and never a function of the panel's own history. It is deliberately
    NOT a function of the cells alone: two comuna-days with the same weather and the same
    trailing week are one number here, and their labels may differ, because the ignition
    each one got is unobserved.
    """
    ignition, spread = _label_terms(values, date, params, antecedent_precip_mm=antecedent_precip_mm)
    return 1.0 - (1.0 - ignition) * (1.0 - spread)


def fire_drawn(
    values: dict[str, float],
    date: dt.date,
    params: FireParameters,
    *,
    ignition_uniform: float,
    weather_uniform: float,
    antecedent_precip_mm: float,
) -> bool:
    """The label itself: a fire when either draw falls below its own probability.

    Two independent uniforms in [0, 1) are the whole of it. `ignition_uniform` comes from
    `ignition_stream` -- seeded by (comuna, day) in a namespace the weather never writes
    to -- and `weather_uniform` from the day's fire-draw stream. The OR of the two
    comparisons has probability `1 - (1 - p_ignition)(1 - p_spread)`, which is exactly
    `fire_probability`, so the two functions cannot disagree.

    `ignition_uniform` and `antecedent_precip_mm` are keyword-only with no default: a
    caller cannot drop either one and get a label drawn from the weather alone.
    """
    ignition, spread = _label_terms(values, date, params, antecedent_precip_mm=antecedent_precip_mm)
    return ignition_uniform < ignition or weather_uniform < spread


def fire_days(events: Iterable[FireEvent]) -> dict[tuple[str, dt.date], int]:
    """Project the registry onto `(cut, local_date) -> number of fires`.

    This is the whole of the label's derivation, and it is a presence test over dated
    rows: a comuna-day is positive exactly when at least one event row names it. Nothing
    is accumulated and nothing is differenced, so a quiet day after a fire day is `0`
    because no row names it -- not because a counter happened not to move.
    """
    counts: dict[tuple[str, dt.date], int] = {}
    for event in events:
        key = (event.cut, event.local_date)
        counts[key] = counts.get(key, 0) + 1
    return counts


# ---------------------------------------------------------------------------
# The rows
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ComunaPoint:
    """One comuna of the shipped cut list, with the declared point its weather is for."""

    cut: str
    name: str
    provincia: str
    region: str
    latitude: float
    longitude: float

    def as_dict(self) -> dict:
        return {
            "cut": self.cut,
            "comuna": self.name,
            "provincia": self.provincia,
            "region": self.region,
            "latitude": round(self.latitude, centroids.COORDINATE_DECIMALS),
            "longitude": round(self.longitude, centroids.COORDINATE_DECIMALS),
        }


@dataclass(frozen=True)
class FireEvent:
    """One fire: a per-event fact with a comuna and a local date, never a counter."""

    event_id: str
    cut: str
    comuna: str
    provincia: str
    region: str
    local_date: dt.date
    burned_ha: float
    source: str = SOURCE

    def as_row(self) -> list[str]:
        return [
            self.event_id,
            self.cut,
            self.comuna,
            self.provincia,
            self.region,
            self.local_date.isoformat(),
            assemble.format_number(self.burned_ha),
            self.source,
        ]


@dataclass(frozen=True)
class WeatherDay:
    """One comuna-day of weather, at the declared point, quiet day or not."""

    cut: str
    comuna: str
    provincia: str
    region: str
    local_date: dt.date
    values: dict[str, float]
    source: str = SOURCE

    def as_row(self) -> list[str]:
        cells = [
            self.cut,
            self.comuna,
            self.provincia,
            self.region,
            self.local_date.isoformat(),
        ]
        cells.extend(
            assemble.format_number(self.values[FEATURE_RULES[name].daily_column])
            for name in FEATURE_ORDER
        )
        cells.append(self.source)
        return cells


@dataclass(frozen=True)
class Dataset:
    """Both halves, the declared points, and the two ranges a run has."""

    config: SyntheticConfig
    comunas: tuple[ComunaPoint, ...]
    features: tuple[assemble.ArtifactFeature, ...]
    #: Every modelled civil day, warm-up days included.
    dates: tuple[dt.date, ...]
    #: The days the panel exports: `config.start .. config.end`.
    exported_dates: tuple[dt.date, ...]
    events: tuple[FireEvent, ...]
    weather: tuple[WeatherDay, ...]
    clipped: dict[str, int]

    @property
    def timezone(self) -> str:
        return TIMEZONE

    @property
    def event_header(self) -> list[str]:
        return list(EVENT_COLUMNS)

    @property
    def weather_header(self) -> list[str]:
        return weather_columns()

    @property
    def warmup_dates(self) -> tuple[dt.date, ...]:
        return tuple(date for date in self.dates if date < self.exported_dates[0])


# ---------------------------------------------------------------------------
# Generation
# ---------------------------------------------------------------------------


def _resolve(path: Path) -> Path:
    """Resolve an operator-supplied path against the working directory."""
    return path if path.is_absolute() else (Path.cwd() / path)


def select_comunas(
    mapping: centroids.CentroidMap,
    requested: tuple[str, ...],
) -> tuple[ComunaPoint, ...]:
    """Return the requested comunas, or the whole shipped cut list, in CUT order.

    An unknown CUT is a refusal that names it: a nearby code would look like a real
    comuna to every join downstream, which is the same rule `comunas.py` applies to a
    name it cannot resolve.
    """
    if len(set(requested)) != len(requested):
        duplicated = sorted({cut for cut in requested if requested.count(cut) > 1})
        raise SyntheticError(f"the comuna {', '.join(duplicated)} is requested twice")
    by_cut = {entry.cut: entry for entry in mapping.entries}
    unknown = sorted(set(requested) - set(by_cut))
    if unknown:
        raise SyntheticError(
            f"no comuna with CUT {', '.join(unknown)} in the committed cut list; it "
            f"declares {len(by_cut)} comunas of region {mapping.region_cut}"
        )
    chosen = by_cut.values() if not requested else (by_cut[cut] for cut in requested)
    return tuple(
        ComunaPoint(
            cut=entry.cut,
            name=entry.name,
            provincia=entry.provincia,
            region=mapping.region_name,
            latitude=entry.latitude,
            longitude=entry.longitude,
        )
        for entry in sorted(chosen, key=lambda item: item.cut)
    )


def _fires_for(
    point: ComunaPoint,
    date: dt.date,
    values: dict[str, float],
    params: FireParameters,
    *,
    ignition_rng: random.Random,
    fire_rng: random.Random,
    antecedent_precip_mm: float,
) -> list[FireEvent]:
    """Draw the comuna-day's fires: none, one, or up to the declared maximum.

    The two streams are separate arguments on purpose. `ignition_rng` is the day's
    ignition draw, taken from a namespace the weather never writes to; `fire_rng` is the
    day's own draw stream, and it carries the spread term, the multiplicity and the burned
    area. Swapping them would still be deterministic, so they are keyword-only -- and none
    of the three arguments has a default, so a caller that omits the ignition stream gets a
    `TypeError` instead of a label drawn from the weather alone.
    """
    if not fire_drawn(
        values,
        date,
        params,
        ignition_uniform=ignition_rng.random(),
        weather_uniform=fire_rng.random(),
        antecedent_precip_mm=antecedent_precip_mm,
    ):
        return []
    count = 1
    while count < params.max_fires_per_day and fire_rng.random() < params.multiple_fire_probability:
        count += 1
    events: list[FireEvent] = []
    smallest = 10.0**-params.burned_ha_decimals
    for index in range(1, count + 1):
        drawn = params.burned_ha_median * math.exp(params.burned_ha_sigma * _normal(fire_rng))
        area = max(min(drawn, params.burned_ha_max), smallest)
        events.append(
            FireEvent(
                event_id=f"{point.cut}-{date.isoformat()}-{index}",
                cut=point.cut,
                comuna=point.name,
                provincia=point.provincia,
                region=point.region,
                local_date=date,
                burned_ha=round(area, params.burned_ha_decimals),
            )
        )
    return events


def generate(
    config: SyntheticConfig,
    *,
    artifact_path: Path | None = None,
    centroids_path: Path | None = None,
) -> Dataset:
    """Generate both halves. Every failure is a `SyntheticError` or the loader's own."""
    # Loaded first, for the failure: a host with no zone database must stop here rather
    # than cut the day in UTC.
    assemble.load_zone()
    artifact = assemble.load_artifact(_resolve(artifact_path or assemble.DEFAULT_ARTIFACT))
    features = check_feature_contract(artifact)
    mapping = centroids.load_centroids(
        _resolve(centroids_path) if centroids_path is not None else None
    )
    points = select_comunas(mapping, config.comunas)
    exported = _civil_days(config.start, config.end)
    dates = _civil_days(config.start - dt.timedelta(days=WARMUP_DAYS), config.end)

    states = {
        date: regional_day(date, config.weather, _stream(config.seed, "region", date.isoformat()))
        for date in dates
    }
    offsets = {
        point.cut: comuna_offsets(point, config.weather, _stream(config.seed, "comuna", point.cut))
        for point in points
    }

    clipped = {name: 0 for name in FEATURE_ORDER}
    # The bounded cells first, keyed by (comuna, day). The label's antecedent window is a
    # lookup into this map and not a running total over the loop below, so the seven days
    # behind a comuna-day are the same seven days whatever range was requested and in
    # whatever order the two loops walk.
    cells = {
        (point.cut, date): _bounded(
            comuna_day_values(states[date], offsets[point.cut], config.weather),
            features,
            clipped,
        )
        for point in points
        for date in dates
    }
    weather = [
        WeatherDay(
            cut=point.cut,
            comuna=point.name,
            provincia=point.provincia,
            region=point.region,
            local_date=date,
            values=cells[(point.cut, date)],
        )
        for point in points
        for date in dates
    ]
    events: list[FireEvent] = []
    exported_set = set(exported)
    for point in points:
        for date in dates:
            if date not in exported_set:
                continue
            events.extend(
                _fires_for(
                    point,
                    date,
                    cells[(point.cut, date)],
                    config.fire,
                    ignition_rng=ignition_stream(config.seed, point.cut, date),
                    fire_rng=_stream(config.seed, FIRE_DRAW_NAMESPACE, point.cut, date.isoformat()),
                    antecedent_precip_mm=antecedent_precipitation(cells, point.cut, date),
                )
            )
    # Chronological, then by CUT: the registry reads as a record of when fires happened.
    events.sort(key=lambda event: (event.local_date, event.cut, event.event_id))
    return Dataset(
        config=config,
        comunas=points,
        features=features,
        dates=dates,
        exported_dates=exported,
        events=tuple(events),
        weather=tuple(weather),
        clipped=clipped,
    )


# ---------------------------------------------------------------------------
# The projection into the panel the front consumes
# ---------------------------------------------------------------------------


def panel_projection() -> list[dict]:
    """The 17 panel columns, each with where this source produces it.

    It is a declaration, not a panel: `fire_today`, `fire_count` and `burned_ha` are the
    label and are derived from the registry, never read back into the features.
    """
    projection = [
        {"column": "cut", "source": "events.csv / weather.csv cut"},
        {"column": "comuna", "source": "the committed cut list's official name"},
        {
            "column": "comuna_unresolved",
            "source": "empty: every CUT comes from the committed cut list",
        },
        {"column": "provincia", "source": "the committed cut list"},
        {"column": "region", "source": "the committed cut list's region name"},
        {"column": "local_date", "source": "events.csv / weather.csv local civil date"},
        {
            "column": "fire_today",
            "source": "1 when at least one registry row names this (cut, local_date), else 0",
        },
        {
            "column": "fire_count",
            "source": "the number of registry rows naming this (cut, local_date)",
        },
        {
            "column": "burned_ha",
            "source": "the sum of the day's per-event burned_ha; 0.0 on a quiet day",
        },
        {
            "column": "meteorology_readings",
            "source": (
                "0: no meteorology is attached to an event; the weather is an independent "
                "series keyed by (cut, local_date)"
            ),
        },
    ]
    for name in FEATURE_ORDER:
        rule = FEATURE_RULES[name]
        if name == "precip_sum":
            where = (
                f"the sum of {PRECIPITATION_WINDOW_DAYS} civil days of weather.csv "
                f"{rule.daily_column} ending on this local_date"
            )
        else:
            where = f"weather.csv {rule.daily_column}, the civil day's value"
        projection.append({"column": name, "source": where})
    return projection


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------


def _write_csv(path: Path, header: list[str], rows: Iterable[list[str]]) -> None:
    """Write one CSV with a fixed header and Unix line endings, as the package does."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        for row in rows:
            writer.writerow(row)


def _write_json(path: Path, document: dict) -> None:
    """Write the manifest with the package's JSON style: utf-8, two spaces, LF."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def _display(path: Path) -> str:
    """Show a path relative to the repository when it lives inside it."""
    try:
        return path.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def _counts(dataset: Dataset) -> dict:
    """The counts a reviewer checks, computed from the rows themselves."""
    days = fire_days(dataset.events)
    by_month = {f"{month:02d}": 0 for month in range(1, 13)}
    for event in dataset.events:
        by_month[f"{event.local_date.month:02d}"] += 1
    areas = [event.burned_ha for event in dataset.events]
    exported_days = len(dataset.exported_dates)
    exported_comuna_days = len(dataset.comunas) * exported_days
    return {
        "weather_rows": len(dataset.weather),
        "comuna_days": exported_comuna_days,
        "modelled_comuna_days": len(dataset.comunas) * len(dataset.dates),
        "warmup_days": len(dataset.warmup_dates),
        "events": len(dataset.events),
        "fire_comuna_days": len(days),
        "quiet_comuna_days": exported_comuna_days - len(days),
        "observed_daily_fire_rate": round(len(days) / exported_comuna_days, 6),
        "multi_fire_days": sum(1 for count in days.values() if count > 1),
        "max_fires_on_one_comuna_day": max(days.values()) if days else 0,
        "events_by_month": by_month,
        "burned_ha": {
            "total": round(sum(areas), 2),
            "min": min(areas) if areas else None,
            "max": max(areas) if areas else None,
        },
        "clipped_cells": dict(dataset.clipped),
        "missing_readings": 0,
    }


def _file_entry(path: Path, rows: int, columns: list[str]) -> dict:
    """One produced file, with the bytes a rerun has to reproduce."""
    return {
        "file": path.name,
        "bytes": path.stat().st_size,
        "sha256": assemble.sha256_of(path),
        "rows": rows,
        "columns": columns,
    }


def build_manifest(
    dataset: Dataset,
    *,
    events_path: Path,
    weather_path: Path,
    generated_at: str | None = None,
) -> dict:
    """The sidecar: seed, parameters, points, counts, and what this data is not."""
    declared = {feature.name: feature for feature in dataset.features}
    days = fire_days(dataset.events)
    fire_rows = len(days)
    comunas_cuts = ",".join(point.cut for point in dataset.comunas)
    # The command deliberately names no output directory: the manifest carries the file
    # hashes, so a rerun into another directory has to produce the same bytes, and a
    # path in here would make the same seed write two different manifests.
    regenerate = (
        f"python {GENERATOR} --seed {dataset.config.seed} --start "
        f"{dataset.exported_dates[0].isoformat()} --end "
        f"{dataset.exported_dates[-1].isoformat()}"
    )
    if dataset.config.comunas:
        regenerate += f" --comunas {comunas_cuts}"
    regenerate += "  # add --out to choose the directory; it is not part of this record"
    document = {
        "format": "firewatch-synthetic-source/v1",
        "dataset_id": f"synthetic-source-seed-{dataset.config.seed}",
        "provenance": "synthetic",
        "synthetic": True,
        "generated_by": GENERATOR,
        "time_zone": TIMEZONE,
        "seed": dataset.config.seed,
        "provenance_block": {
            "kind": "synthetic",
            "authority": (
                "odd/tasks/modelo-sintetico.md S2: the owner authorised synthetic data as "
                "the vehicle of the front's engineering"
            ),
            "is_not": (
                "It does not satisfy S3 of odd/tasks/v1-produccion.md -- real meteorology "
                "on quiet days and the real CONAF registry -- so it closes no criterion, "
                "and no figure computed from it validates the phenomenon."
            ),
            "must_not_be_registered": True,
            "must_not_be_activated": True,
            "must_not_be_presented_as": "real data, a measurement, or validated performance",
            "not_versioned": (
                "the values are regenerated from the seed; backend/training/out/ is ignored"
            ),
            "regenerable_from": {
                "generator": GENERATOR,
                "seed": dataset.config.seed,
                "parameters": "the 'parameters' block of this manifest",
                "command": regenerate,
            },
        },
        "range": {
            "first_exported_local_date": dataset.exported_dates[0].isoformat(),
            "last_exported_local_date": dataset.exported_dates[-1].isoformat(),
            "exported_days": len(dataset.exported_dates),
            "first_modelled_local_date": dataset.dates[0].isoformat(),
            "last_modelled_local_date": dataset.dates[-1].isoformat(),
            "modelled_days": len(dataset.dates),
            "warmup_days": len(dataset.warmup_dates),
            "warmup_note": (
                f"the {len(dataset.warmup_dates)} modelled days before the first exported "
                f"day carry weather and no events: they exist so that day's "
                f"{PRECIPITATION_WINDOW_DAYS}-civil-day precip_sum window is complete, the "
                f"same warm-up design/firewatch-v1-vuelo/model-data/generate.py uses"
            ),
            "day_alignment": (
                f"one civil day in {TIMEZONE}; the local date each row carries is the day "
                f"the values are aggregated over"
            ),
        },
        "comunas": [point.as_dict() for point in dataset.comunas],
        "point_source": (
            "backend/training/data/comunas-valparaiso-centroids.json, the committed "
            "area-weighted centroid of each comuna: one declared point per comuna, read "
            "offline and verified against its own checksum"
        ),
        "parameters": {
            "weather": dataset.config.weather.as_dict(),
            "fire": dataset.config.fire.as_dict(),
        },
        "units": {
            "precip_sum": "mm",
            "precipitation_window_days": PRECIPITATION_WINDOW_DAYS,
            "daily_precipitation_column": DAILY_PRECIPITATION_COLUMN,
            "daily_precipitation_unit": "mm",
            "wind_speed": "m/s (drawn in km/h, divided by 3.6)",
            "radiation_sol": (
                "W/m2, a daily mean irradiance -- not the MJ/m2 integral meteo.py reports"
            ),
        },
        "features": [FEATURE_RULES[name].as_dict(declared[name]) for name in FEATURE_ORDER],
        "panel_projection": {
            "columns": list(PANEL_COLUMNS),
            "entries": panel_projection(),
            "excluded_from_features": ["fire_today", "fire_count", "burned_ha"],
            "meteorology_readings": "0",
        },
        "counts": _counts(dataset),
        "labels": {
            "definition": (
                "fire_today=1 on a (cut, local_date) named by at least one registry row; "
                "the label is a per-event fact and never a counter's difference"
            ),
            "fire_comuna_days": fire_rows,
            "quiet_comuna_days": len(dataset.comunas) * len(dataset.exported_dates) - fire_rows,
        },
        "files": [
            _file_entry(events_path, len(dataset.events), dataset.event_header),
            _file_entry(weather_path, len(dataset.weather), dataset.weather_header),
        ],
        "contract_sources": {
            "panel_columns": "backend/training/assemble.py PANEL_COLUMNS",
            "feature_order_and_units": "backend/services/inference/testdata/logistic.json",
            "precipitation_window": (
                "backend/training/assemble.py precipitation_sum (seven civil days)"
            ),
            "serving_window_and_coverage": ("backend/services/risk/internal/features/features.go"),
            "serving_units_and_conversions": (
                "backend/services/risk/internal/classify/inference.go"
            ),
            "tracked_comuna_cut": ("backend/training/data/comunas-valparaiso-centroids.json"),
            "panel_shape_reference": "design/firewatch-v1-vuelo/model-data/generate.py",
        },
        "notes": [
            (
                "The two halves are separate on purpose: the registry says WHEN and WHERE "
                "a fire happened, the weather exists on every day, so a quiet comuna-day "
                "has seven feature values and no event row."
            ),
            (
                "The label is an unobserved ignition drawn from the season alone, OR'd with "
                "a spread the day's own cells drive: heat, humidity, wind, today's rain and "
                f"the trailing {PRECIPITATION_WINDOW_DAYS} civil days of it. The values are "
                "still invented, so a score on them measures the generator, not the "
                "phenomenon."
            ),
            (
                f"{DAILY_PRECIPITATION_COLUMN} is one day's amount in mm; the panel's "
                f"precip_sum is the accumulation of {PRECIPITATION_WINDOW_DAYS} civil "
                f"days of it. A six-day window is a different quantity and "
                f"assemble.precipitation_sum refuses it."
            ),
            (
                "No reading is ever missing: this source has no sensor outage, so an "
                "empty cell downstream can only come from the panel's own coverage rule. "
                "That is the opposite of the design handoff, which injects outages to "
                "exercise it."
            ),
            (
                "clipped_cells counts the cells a declared artifact bound moved: a "
                "saturated humidity at 100 % or an overcast winter day at 0 W/m2 is a "
                "physical bound, not a missing reading, and the count makes the pile-up "
                "visible instead of leaving it unexplained."
            ),
            (
                "radiation_sol is written in W/m2, the unit the artifact and risk declare. "
                "meteo.py declares MJ/m2 because both archives deliver a daily integral; "
                "seasons.check_artifact_units records that disagreement and nothing "
                "converts."
            ),
            (
                "Determinism is per interpreter: the only primitives are "
                "Random.random() and statistics.NormalDist.inv_cdf, and each cell's "
                "stream is derived from sha256(namespace|seed|parts), so a row does not "
                "depend on the range."
            ),
        ],
        "limits": [
            "invented values: not an observation, not a reanalysis, not a CONAF record",
            "no model was fitted, no probability produced, no threshold chosen",
            "no network, no provider, no credential, no new dependency",
        ],
    }
    if generated_at:
        # Optional on purpose: a wall clock is the one value here that is not derived
        # from the seed, so it is recorded only when the operator asks for it.
        document["generated_at"] = generated_at
    return document


def write(out: Path, dataset: Dataset, *, generated_at: str | None = None) -> dict:
    """Write both CSVs and the manifest, and return the manifest.

    A wall clock is NOT written unless the caller pins one with `generated_at`, because a
    timestamp would be the only non-derived value in the output: with the default the
    same seed reproduces all three files byte for byte, and `--generated-at` is there for
    an operator who wants a regeneration date recorded next to it.
    """
    out.mkdir(parents=True, exist_ok=True)
    events_path = out / "events.csv"
    weather_path = out / "weather.csv"
    _write_csv(events_path, dataset.event_header, (event.as_row() for event in dataset.events))
    _write_csv(weather_path, dataset.weather_header, (day.as_row() for day in dataset.weather))
    manifest = build_manifest(
        dataset,
        events_path=events_path,
        weather_path=weather_path,
        generated_at=generated_at,
    )
    _write_json(out / "manifest.json", manifest)
    return manifest


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def summary(dataset: Dataset, manifest: dict) -> list[str]:
    """The lines a reviewer needs, including that the values are not the phenomenon."""
    counts = manifest["counts"]
    features = ", ".join(feature.name for feature in dataset.features)
    return [
        (
            f"seed: {dataset.config.seed} (every parameter is in "
            f"{_display(Path('manifest.json'))} under parameters)"
        ),
        (
            f"comuna-days: {counts['comuna_days']} = {len(dataset.comunas)} comunas x "
            f"{len(dataset.exported_dates)} civil days "
            f"({dataset.exported_dates[0]} .. {dataset.exported_dates[-1]}, {TIMEZONE})"
        ),
        (
            f"weather rows: {counts['weather_rows']} = {len(dataset.comunas)} comunas x "
            f"{len(dataset.dates)} modelled days, {counts['warmup_days']} of them warm-up"
        ),
        (
            f"fire events: {counts['events']} in {counts['fire_comuna_days']} comuna-days "
            f"({counts['quiet_comuna_days']} quiet, "
            f"{counts['max_fires_on_one_comuna_day']} on the busiest day)"
        ),
        f"features: {features} -- names, order and units from the artifact descriptor",
        (
            "synthetic: these values are generated from the seed, are not the phenomenon, "
            "and must not be registered, activated or measured as if they were real"
        ),
    ]


def main(argv: list[str] | None = None) -> int:
    """Generate both halves for one seed and range, and print the counts."""
    parser = argparse.ArgumentParser(
        description=(
            "Generate a synthetic fire-event registry and daily weather on every day of "
            "the range, including the days with no fire, from one declared seed. Writes "
            "events.csv, weather.csv and manifest.json under --out."
        )
    )
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="declared integer seed")
    parser.add_argument(
        "--start", default=DEFAULT_START.isoformat(), help="first exported local date, YYYY-MM-DD"
    )
    parser.add_argument(
        "--end", default=DEFAULT_END.isoformat(), help="last exported local date, YYYY-MM-DD"
    )
    parser.add_argument(
        "--comunas",
        default="",
        help="comma-separated CUTs; empty means all 38 of region 05",
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output directory")
    parser.add_argument(
        "--artifact", type=Path, default=assemble.DEFAULT_ARTIFACT, help="artifact descriptor"
    )
    parser.add_argument(
        "--centroids", type=Path, default=None, help="centroid data file (default: committed)"
    )
    parser.add_argument(
        "--generated-at",
        default=None,
        help=(
            "record this timestamp in the manifest; omitted by default, so a rerun of the "
            "same seed writes byte-identical files"
        ),
    )
    arguments = parser.parse_args(argv)
    try:
        config = SyntheticConfig(
            seed=arguments.seed,
            start=dt.date.fromisoformat(arguments.start),
            end=dt.date.fromisoformat(arguments.end),
            comunas=tuple(cut.strip() for cut in arguments.comunas.split(",") if cut.strip()),
        )
        dataset = generate(
            config, artifact_path=arguments.artifact, centroids_path=arguments.centroids
        )
        manifest = write(arguments.out, dataset, generated_at=arguments.generated_at)
    except (SyntheticError, assemble.AssembleError, centroids.CentroidError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    for line in summary(dataset, manifest):
        print(line)
    print(f"wrote {_display(arguments.out)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
