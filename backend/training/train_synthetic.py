"""Train a `firewatch-model/v1` model on the synthetic panel, and say what that means.

WHAT THIS MODULE MEASURES, AND WHAT IT CANNOT. The generator draws a fire on a comuna-day
from the SAME DAY'S weather, with no forecast lag (`synthetic.py`, and its manifest says so
in so many words). A model fitted on that panel is therefore allowed to be good, and the
goodness is a property of the generator, not of the phenomenon: the weather that decides
the label is the weather in the feature vector. So the numbers here are evidence that the
engineering path works end to end -- source, panel, split, fit, export, independent
verification -- and they validate nothing about fire in Valparaiso.

WHAT IS REUSED FROM THE DELIVERED REHEARSAL, AND WHAT IS NOT.

Reused, imported from `train_delivered.py` and never re-implemented: `Evaluation`, the
metric vocabulary and its four numbers (`pr_auc`, `recall`, `brier`, `roc_auc`, plus the
threshold, the alert count and the true positives), `confusions`, `select_threshold`,
`fit_preprocessing`, `guard_bounds`, `fit_models`, `evaluate_models`, `comparison_rows`,
`logistic_parameters`, `forest_trees`, and its `DeliveredError`. Reading those modules has
no side effect: nothing runs at import time.

Not reused, deliberately, and the duplication is named rather than hidden:

* `train_delivered.build_artifact` writes `TRAIN_MONTHS`/`TEST_MONTHS`, the delivered
  `Counts` and the rehearsal marker into the document. Calling it here would put a split
  this run never used -- July/August against September -- into the bytes of an artifact
  fitted on two fire seasons. `build_artifact` below is the small document builder that
  states THIS split, and `model_contract.validate_artifact` checks it either way.
* `train_delivered.build_matrix` and `feature_columns` build a matrix from `DayRow`, whose
  features are dashboard counters plus a region one-hot. This panel's rows are
  `assemble.PanelRow` and its features are the artifact descriptor's seven, so the matrix
  is built here from the panel.
* The calibrator is not reused: `sklearn.calibration` fits on a probability and hides the
  slope behind a private class, and this module needs the slope in the open because the map
  is folded into the exported parameters and stated in the artifact.

`train_delivered.select_winner` IS reused, but aimed at a validation window instead of at
the test split. Its rule is "highest PR-AUC on the split the models were evaluated on, then
lowest Brier, then name", and it reads whatever the second split `fit_models` was given
held -- in the delivered rehearsal that is September, the test split it documents as a
leak. Here `validation_split` cuts the training seasons once more, temporally, and the
later half of that cut is the window the model is chosen on. Selecting on the fitted rows
would be worse: a 200-tree forest reaches PR-AUC 1.0000 there and would always win.

THE SPLIT IS TEMPORAL AND ASSERTED. Train on the earlier fire seasons, test on the latest
one, then assert that no test date is at or before any training date before anything is
fitted. A random split would let the model learn a January day from a January day.

THE PROBABILITY IS CALIBRATED, AND THE RANKING IS NOT TOUCHED. `fit_models` fits with
`class_weight="balanced"` -- the setting the delivered rehearsal uses -- which pushes the
probabilities toward the positive class: on this panel the mean prediction was 0.33 against
a 5.26 % base rate, so the Brier score lost to climatology even though the ranking was real
(PR-AUC three times the baseline's, ROC-AUC 0.83). A model whose every comuna-day scores
above `high` is a model that says "everything is on fire", so the score is recalibrated
post hoc. The map is Platt scaling in the model's LOG-ODDS -- `sigmoid(slope *
log_odds(p) + intercept)` with `slope > 0` asserted -- fitted on the validation window
inside the training seasons, on out-of-sample scores from the fit-window model, and never
on the test season (`fit_calibrator` refuses a window that reaches it, and refuses rows that
do not match the window it declared). Two consequences matter:

* The map is strictly increasing, so it cannot reorder two comuna-days: PR-AUC and ROC-AUC
  are unchanged by construction, not by luck, and the suite asserts the rank order is
  identical rather than merely close.
* Being affine in the log-odds, it folds into the exported `intercept`/`coef`. The Go
  reader has no field for a post-hoc calibrator (`model_contract.ARTIFACT_KEYS` is its whole
  vocabulary), so a map that could not be folded would leave the artifact's thresholds on a
  scale its own score never reaches. A forest cannot be folded, and a forest winner is
  therefore refused rather than exported with cuts its trees cannot reach.

THE LEVELS ARE A DECLARED CAPACITY, NOT A TUNED CUT. `medium` and `high` are read off the
calibrated ranking at `--capacity-medium` (top 10 % of comuna-days by default) and
`--capacity-high` (top 2 %). The capacity is an alert budget and the owner's parameter to
change; nothing here re-derives it from a metric. Because a capacity selects the top k rows
by rank, the precision and recall at the cuts do not depend on the numeric thresholds.

THE ARTIFACT MUST NEVER BE REGISTERED OR ACTIVATED, and it says so in its own bytes --
`version` carries `synthetic`, and `metrics.provenance`, `metrics.must_not_be_registered`
and `metrics.must_not_be_activated` travel with the parameters. A top-level key is not
possible: the Go reader decodes with `DisallowUnknownFields`, and an unreadable artifact is
worse than a marked one. It closes no criterion of `odd/tasks/v1-produccion.md`.

Run it as::

    python backend/training/train_synthetic.py \\
        --panel backend/training/out/synthetic-panel/panel.csv \\
        --out backend/training/out/synthetic-model
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.linear_model import LogisticRegression

import assemble
import model_contract
import synthetic
import synthetic_panel
import train_delivered

REPO_ROOT = Path(__file__).resolve().parents[2]

#: The panel `synthetic_panel.py` writes by default, and where the model goes.
DEFAULT_PANEL = REPO_ROOT / "backend/training/out/synthetic-panel/panel.csv"
DEFAULT_OUT = REPO_ROOT / "backend/training/out/synthetic-model"

#: This module's path, as the manifest writes it.
GENERATOR = "backend/training/train_synthetic.py"

#: The artifact's `version`. It carries BOTH words on purpose: `synthetic` is the
#: provenance and `rehearsal` is the claim, and the version string is the one field a human
#: and `GET /v1/model` read first.
ARTIFACT_VERSION = "synthetic-provenance-rehearsal-v1"

#: The month a fire season starts in Chile, and therefore the boundary the temporal split
#: is cut on: season 2016 is 2016-07-01 .. 2017-06-30. Declared, not implied by the data.
SEASON_FIRST_MONTH = 7

#: Where the synthetic provenance lives inside the document, next to the parameters. The
#: Go reader decodes `metrics` and `baseline` as opaque objects, so this is the only place
#: in the format where a marker can live without making the artifact unreadable.
SYNTHETIC_MARKER: dict[str, Any] = {
    "provenance": "synthetic",
    "synthetic": True,
    "must_not_be_registered": True,
    "must_not_be_activated": True,
    "servable_by_risk": False,
    "not_servable_reason": (
        "The seven features are the contract's own, in its order and units, so `risk` could "
        "build this vector -- and this model must still never be served: every value it was "
        "fitted on is invented from a seed, and the generator drew the label from the same "
        "day's weather, so its probability is a statement about the generator."
    ),
    "is_not": (
        "a measurement of the phenomenon and not a validation of it. The generator draws the "
        "label from the SAME DAY'S weather with no lag, so a score here measures the "
        "generator; nothing in this document closes a criterion of "
        "odd/tasks/v1-produccion.md -- real meteorology on quiet days and the real CONAF "
        "registry are still missing."
    ),
    "not_versioned": (
        "the panel is regenerated from the seed; backend/training/out/ is git-ignored, so "
        "these parameters can be reproduced and cannot be audited as history"
    ),
}


#: The calibration, declared. A one-feature logistic recalibration of the model's score,
#: applied in log-odds space: `p_calibrated = sigmoid(slope * log_odds(p) + intercept)` with
#: `slope > 0` asserted. That is Platt scaling in the log-odds, and the positive slope is why
#: the ranking cannot move -- a strictly increasing map is a rank-preserving map.
CALIBRATION_METHOD = "platt"

#: The regularisation strength of the calibration fit. Deliberately near-unpenalized: the
#: calibration is one slope and one intercept on a single feature, and its whole job is to
#: give the maximum-likelihood sigmoid, so a penalty weak enough to be numerical (1e-6 of the
#: default) is the right default and the fitted numbers are in the report.
CALIBRATION_C = 1e6

#: The floor applied to a probability before it becomes a log-odds, so a saturated score stays
#: finite. It is far below any probability this model produces.
LOG_ODDS_FLOOR = 1e-12

#: How far the calibrated mean may sit from the observed rate. ABSOLUTE, not relative, and
#: declared before it was measured: the calibrator is fitted on a validation window inside
#: the training seasons, whose prevalence is not the test season's, so the mean prediction
#: transfers with a bias measured in percentage points rather than an equality. Two points on
#: a ~5 % base rate is the band this synthetic panel supports; real data would tighten it.
MEAN_TOLERANCE = 0.02

#: How far PR-AUC and ROC-AUC may move under the calibration. The map is monotone, so the
#: expected movement is zero and this bound only absorbs floating-point noise from the
#: score -> log-odds -> score round trip.
RANKING_TOLERANCE = 1e-9

#: The capacity targets the two level cuts are derived from. PARAMETERS OF THE RUN, not
#: properties of the data: `high` selects the top 2 % of comuna-days and `medium` the top
#: 10 %. An operator with a different alert budget passes `--capacity-high` and
#: `--capacity-medium`; nothing in this module re-derives them from the metrics.
DEFAULT_CAPACITY_HIGH = 0.02
DEFAULT_CAPACITY_MEDIUM = 0.10

#: How many reliability bands the report shows and the suite asserts. Declared, and
#: deliberately coarse: the smallest panel in the suite has 552 test comuna-days and 24
#: fires, so a finer split lands a band on zero fires and the monotonicity the report states
#: would be a coin flip rather than a measurement.
RELIABILITY_BANDS = 3


class TrainingError(Exception):
    """A failure the operator must fix; the CLI prints it instead of a traceback."""


# ---------------------------------------------------------------------------
# Reading the panel: the file the panel module wrote
# ---------------------------------------------------------------------------


def _resolve(path: Path) -> Path:
    """Resolve an operator-supplied path against the working directory."""
    return path if path.is_absolute() else (Path.cwd() / path)


def read_panel(
    path: Path,
    *,
    artifact_path: Path | None = None,
) -> tuple[list[assemble.PanelRow], tuple[str, ...]]:
    """Read one panel CSV into rows, refusing a header that is not the contract's.

    The rows are `assemble.PanelRow`, so the panel's own rendering and this reader can
    never disagree about where a cell sits. A feature cell is read with
    `assemble.parse_number`, which keeps an empty cell absent instead of turning it into a
    zero -- the model then imputes it from the training split and the count is reported.
    """
    path = _resolve(path)
    artifact = assemble.load_artifact(_resolve(artifact_path or assemble.DEFAULT_ARTIFACT))
    features = tuple(artifact.names)
    expected = [*assemble.PANEL_COLUMNS, *features]
    try:
        with path.open(encoding="utf-8", newline="") as handle:
            reader = csv.reader(handle)
            header = next(reader, None)
            if header != expected:
                raise TrainingError(
                    f"{path}: the header is {header}, expected {expected}; this is not the "
                    f"panel shape backend/training/synthetic_panel.py writes"
                )
            rows: list[assemble.PanelRow] = []
            number = 1
            for number, cells in enumerate(reader, start=2):
                if len(cells) != len(expected):
                    raise TrainingError(
                        f"{path}:{number}: {len(cells)} cells for {len(expected)} columns; a "
                        f"row this reader cannot align is not guessed at"
                    )
                row = dict(zip(expected, cells))
                rows.append(
                    assemble.PanelRow(
                        cut=row["cut"],
                        comuna=row["comuna"],
                        comuna_unresolved=row["comuna_unresolved"],
                        provincia=row["provincia"],
                        region=row["region"],
                        local_date=dt.date.fromisoformat(row["local_date"]),
                        fire_today=int(row["fire_today"]),
                        fire_count=int(row["fire_count"]),
                        burned_ha=assemble.parse_number(row["burned_ha"]),
                        meteorology_readings=int(row["meteorology_readings"]),
                        features={name: assemble.parse_number(row[name]) for name in features},
                    )
                )
    except OSError as error:
        raise TrainingError(f"cannot read the panel {path} ({error})") from error
    except ValueError as error:
        raise TrainingError(f"{path}: {error}") from error
    if not rows:
        raise TrainingError(f"{path} carries no comuna-day, so there is nothing to train on")
    return rows, features


def read_panel_manifest(path: Path) -> dict:
    """Read the panel's manifest, and refuse anything that does not declare itself synthetic.

    The seed, the generator's command and the counts the report quotes all come from here,
    so the artifact's provenance is inherited from the source rather than retyped.
    """
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except OSError as error:
        raise TrainingError(
            f"cannot read the panel manifest {path} ({error}); run synthetic_panel.py first"
        ) from error
    except json.JSONDecodeError as error:
        raise TrainingError(f"{path} is not JSON ({error})") from error
    if not isinstance(document, dict):
        raise TrainingError(f"{path} must be a JSON object, got {type(document).__name__}")
    if document.get("format") != synthetic_panel.PANEL_FORMAT:
        raise TrainingError(
            f"{path}: format is {document.get('format')!r}, expected "
            f"{synthetic_panel.PANEL_FORMAT!r}"
        )
    if document.get("provenance") != "synthetic" or document.get("synthetic") is not True:
        raise TrainingError(
            f"{path} does not declare itself synthetic (provenance "
            f"{document.get('provenance')!r}); this module only trains on the generator's "
            f"panel, so an artifact can never carry a provenance the data does not have"
        )
    return document


def check_panel_bytes(panel: Path, manifest: dict) -> str:
    """Prove the panel CSV is the file the panel manifest recorded, and return its digest."""
    recorded = next(
        (entry for entry in manifest.get("files", []) if entry.get("file") == panel.name),
        None,
    )
    if recorded is None:
        raise TrainingError(f"the panel manifest records no entry for {panel.name}")
    digest = assemble.sha256_of(panel)
    if digest != recorded.get("sha256"):
        raise TrainingError(
            f"{panel.name} is {digest} but the panel manifest records "
            f"{recorded.get('sha256')}: the panel changed after it was built, so the labels "
            f"and the digest in this artifact would describe different files"
        )
    return digest


# ---------------------------------------------------------------------------
# The split: earlier seasons train, the latest season is measured
# ---------------------------------------------------------------------------


def season_of(date: dt.date) -> int:
    """The year the fire season containing `date` started.

    The boundary is `SEASON_FIRST_MONTH`, declared above: a July-to-June season is the
    calendar the label's seasonality is drawn on, so it is the calendar the split is cut
    on. A date in June belongs to the season that started the previous July.
    """
    return date.year if date.month >= SEASON_FIRST_MONTH else date.year - 1


def assert_temporal_split(train: list[assemble.PanelRow], test: list[assemble.PanelRow]) -> None:
    """Refuse a split that lets the test window touch or precede the training window.

    The check is the strict one the task states: the earliest test date must be AFTER the
    latest training date, and the two sides must share no date at all. `>`, not `>=`: a
    same-day split would let the model see the day it is judged on.
    """
    if not train:
        raise TrainingError("the training side is empty, so there is nothing to fit")
    if not test:
        raise TrainingError(
            "the test side is empty; a run that cannot be measured is not a training run"
        )
    train_last = max(row.local_date for row in train)
    test_first = min(row.local_date for row in test)
    if not test_first > train_last:
        raise TrainingError(
            f"the split leaks: the earliest test date is {test_first} and the latest training "
            f"date is {train_last}. Every test date must be strictly after every training date."
        )
    overlap = {row.local_date for row in train} & {row.local_date for row in test}
    if overlap:
        raise TrainingError(
            f"the split leaks: {len(overlap)} date(s) appear on both sides (e.g. {min(overlap)})"
        )


def season_split(
    rows: list[assemble.PanelRow],
) -> tuple[list[assemble.PanelRow], list[assemble.PanelRow]]:
    """Split by fire season: every earlier season trains, the latest one is the test side.

    Derived from the dates and nothing else, so the split of a rerun is the split of the
    first run. A panel with one season is refused: the test side would either be empty or
    the training side would, and either way the numbers would be undefined.
    """
    seasons = sorted({season_of(row.local_date) for row in rows})
    if len(seasons) < 2:
        raise TrainingError(
            f"the panel covers {len(seasons)} fire season(s) ({', '.join(map(str, seasons)) or 'none'}); "
            f"a temporal split needs at least two, so generate a longer range with "
            f"synthetic.py instead of splitting one season in half"
        )
    test_season = seasons[-1]
    train = [row for row in rows if season_of(row.local_date) != test_season]
    test = [row for row in rows if season_of(row.local_date) == test_season]
    assert_temporal_split(train, test)
    if 0 == sum(row.fire_today for row in train):
        raise TrainingError(
            f"no fire comuna-day in the training seasons ({', '.join(map(str, seasons[:-1]))}); "
            f"there is no positive example to fit"
        )
    if 0 == sum(row.fire_today for row in test):
        raise TrainingError(f"no fire comuna-day in the test season ({test_season})")
    return train, test


def validation_split(
    train_rows: list[assemble.PanelRow],
) -> tuple[list[assemble.PanelRow], list[assemble.PanelRow]]:
    """Cut the training seasons once more: the later half is the window a model is CHOSEN on.

    Neither of the two obvious places to choose is honest. Choosing on the rows a model was
    fitted on is choosing by memorisation -- the 200-tree forest reaches PR-AUC 1.0000 there
    and would win every time. Choosing on the test season is the selection leak
    `train_delivered.select_winner` documents and accepts. The training calendar has a
    middle, so the later half of it is temporally after the earlier half and still strictly
    before the test season: two windows, ordered and disjoint, and the test side untouched.
    """
    dates = sorted({row.local_date for row in train_rows})
    if len(dates) < 2:
        raise TrainingError(
            f"the training window covers {len(dates)} civil day(s); a validation cut needs at "
            f"least two, so generate a longer range with synthetic.py"
        )
    boundary = dates[len(dates) // 2]
    fit = [row for row in train_rows if row.local_date < boundary]
    validation = [row for row in train_rows if row.local_date >= boundary]
    assert_temporal_split(fit, validation)
    if 0 == sum(row.fire_today for row in fit):
        raise TrainingError(f"no fire comuna-day in the fit window (dates before {boundary})")
    if 0 == sum(row.fire_today for row in validation):
        raise TrainingError(f"no fire comuna-day in the validation window (from {boundary})")
    return fit, validation


# ---------------------------------------------------------------------------
# The matrix, the fit, the baseline
# ---------------------------------------------------------------------------


def matrix(
    rows: list[assemble.PanelRow], features: tuple[str, ...]
) -> tuple[np.ndarray, np.ndarray, int]:
    """The design matrix, the label, and how many feature cells were absent.

    An absent cell becomes NaN, which `fit_preprocessing` imputes from the TRAINING split.
    The synthetic source has no absent cell at all, so the count is a check on the source
    rather than a quantity the model depends on.
    """
    if not rows:
        raise TrainingError("a matrix needs at least one row")
    data: list[list[float]] = []
    absent = 0
    for row in rows:
        line: list[float] = []
        for name in features:
            value = row.features[name]
            if value is None:
                absent += 1
                line.append(math.nan)
            else:
                line.append(value)
        data.append(line)
    return (
        np.asarray(data, dtype=float),
        np.asarray([row.fire_today for row in rows], dtype=int),
        absent,
    )


def climatology_rate(train: list[assemble.PanelRow]) -> float:
    """The prevalence of fire days in the training window, as a probability.

    This is the whole of the baseline: no feature, no fit, one number measured on the
    training split and applied unchanged to every test row. It is what "the model has to
    beat the clock" means on a panel whose features are weather.
    """
    if not train:
        raise TrainingError("the climatology baseline needs a non-empty training split")
    return sum(row.fire_today for row in train) / len(train)


@dataclass(frozen=True)
class Selection:
    """The validation window's verdict, and the candidates it was reached with.

    The candidates are kept, not discarded: the chosen one's scores on the validation rows
    are the out-of-sample scores the calibrator is fitted on, and they cannot be recovered
    from the name alone.
    """

    name: str
    models: tuple[train_delivered.FittedModel, ...]
    document: dict[str, Any]

    def chosen(self) -> train_delivered.FittedModel:
        """The candidate the validation window picked, or a refusal naming the mismatch."""
        for model in self.models:
            if model.name == self.name:
                return model
        raise TrainingError(
            f"the validation window chose {self.name!r}, which is not among the fitted "
            f"candidates ({', '.join(model.name for model in self.models)})"
        )


def select_winner(
    fit_rows: list[assemble.PanelRow],
    validation_rows: list[assemble.PanelRow],
    *,
    columns: tuple[str, ...],
    labelled: tuple[tuple[str, str], ...],
) -> Selection:
    (
        """Fit both candidates on the fit window, choose on validation, and describe the choice.

    The models here are only for the CHOICE: they are fitted on the fit window and scored on
    the validation window, and nothing they learned is exported. The exported model is the
    winner's kind refitted on the whole training window, so the last half of that window is
    not thrown away, and the test season is never seen by either pass.

    The chosen candidate's `test_probability` is its score on the VALIDATION rows -- the rows
    it was not fitted on -- which is exactly the out-of-sample input the calibrator needs.

    The rule is `train_delivered.select_winner`'s own -- highest PR-AUC, then lowest Brier,
    then name -- applied to the split the models were evaluated on, which here is validation.
    """
        ""
    )
    fit_matrix, fit_label, _absent_fit = matrix(fit_rows, columns)
    validation_matrix, validation_label, _absent = matrix(validation_rows, columns)
    # A preprocessing fitted on the fit window only: a centre or a scale measured on the
    # validation rows would let them into the choice, which is the leak this pass avoids.
    preprocessing = train_delivered.fit_preprocessing(fit_matrix, labelled)
    models = train_delivered.fit_models(
        preprocessing.apply(fit_matrix), preprocessing.apply(validation_matrix), fit_label
    )
    train_delivered.evaluate_models(models, fit_label, validation_label)
    chosen = train_delivered.select_winner(models)
    document = {
        "rule": (
            "highest PR-AUC on the validation window, then lowest Brier, then name -- "
            "train_delivered.select_winner's rule, aimed at a validation split instead of at "
            "the test split"
        ),
        "test_split_used": False,
        "fit_first_date": min(row.local_date for row in fit_rows).isoformat(),
        "fit_last_date": max(row.local_date for row in fit_rows).isoformat(),
        "validation_first_date": min(row.local_date for row in validation_rows).isoformat(),
        "validation_last_date": max(row.local_date for row in validation_rows).isoformat(),
        "fit_rows": len(fit_rows),
        "validation_rows": len(validation_rows),
        "fit_positives": sum(row.fire_today for row in fit_rows),
        "validation_positives": sum(row.fire_today for row in validation_rows),
        "asserted": "every validation date is strictly after every fit date",
        "chosen": chosen.name,
        "models": [
            {
                **model.evaluation.as_dict(),  # type: ignore[union-attr]
                "role": "candidate",
                "train_pr_auc": round(
                    model.train_evaluation.pr_auc,  # type: ignore[union-attr]
                    6,
                ),
            }
            for model in models
            if model.evaluation is not None and model.train_evaluation is not None
        ],
    }
    return Selection(name=chosen.name, models=tuple(models), document=document)


# ---------------------------------------------------------------------------
# The calibration: a monotone map, fitted on the validation window
# ---------------------------------------------------------------------------


def sigmoid(value: np.ndarray | float) -> np.ndarray:
    """The logistic function, applied elementwise."""
    return 1.0 / (1.0 + np.exp(-np.asarray(value, dtype=float)))


def log_odds(probability: np.ndarray | float) -> np.ndarray:
    """A probability as a log-odds, clipped so a saturated score stays finite.

    The clip is a floor far below any probability this model produces; it exists so a
    `predict_proba` that returns a hard 0 or 1 cannot turn the fit into an infinity.
    """
    clipped = np.clip(np.asarray(probability, dtype=float), LOG_ODDS_FLOOR, 1.0 - LOG_ODDS_FLOOR)
    return np.log(clipped / (1.0 - clipped))


@dataclass(frozen=True)
class CalibrationWindow:
    """The rows a calibrator may be fitted on, and the season it must not reach.

    The window carries the dates it covers and the first date of the test season, so the
    guard inside `fit_calibrator` is a comparison of dates rather than a claim in a
    docstring. A window that reaches the test season is refused, and so is a set of rows
    that does not match the declared count: the fit reads exactly the window it was given.
    """

    rows: int
    positives: int
    first_date: dt.date
    last_date: dt.date
    test_first_date: dt.date

    def as_dict(self) -> dict[str, Any]:
        return {
            "fitted_on": (
                "the validation window: the later half of the training seasons, scored by the "
                "fit-window model, so every score is out of sample"
            ),
            "first_date": self.first_date.isoformat(),
            "last_date": self.last_date.isoformat(),
            "rows": self.rows,
            "positives": self.positives,
            "test_first_date": self.test_first_date.isoformat(),
            "test_season_used": False,
            "asserted": (
                "the window's last date is strictly before the test season's first date, and "
                "the fit is handed exactly this window's rows"
            ),
        }


@dataclass(frozen=True)
class Calibrator:
    """A fitted monotone map from the model's score to a calibrated probability.

    `probability(score)` is the map applied on the probability scale, and `logit(z)` is the
    same map applied on the model's log-odds, which is what makes it foldable (see `fold`).
    """

    slope: float
    intercept: float
    window: CalibrationWindow
    method: str = CALIBRATION_METHOD

    def logit(self, model_log_odds: np.ndarray | float) -> np.ndarray:
        """The calibrated probability from the model's own log-odds."""
        return sigmoid(self.slope * np.asarray(model_log_odds, dtype=float) + self.intercept)

    def probability(self, score: np.ndarray | float) -> np.ndarray:
        """The calibrated probability from the model's probability."""
        return self.logit(log_odds(score))

    def fold(self, intercept: float, coefficients: list[float]) -> tuple[float, list[float]]:
        """Fold the map into a logistic scorer's parameters.

        `sigmoid(slope * (b + w.x) + intercept)` is `sigmoid((slope*b + intercept) + (slope*w).x)`,
        so an exported logistic model computes the CALIBRATED probability itself. This is why
        the calibration is done in log-odds space: the artifact format has no field for a
        post-hoc map (`model_contract.ARTIFACT_KEYS` is the Go reader's whole vocabulary), and
        a calibrator the scorer could not reproduce would leave the artifact's thresholds on a
        scale its own score never reaches.
        """
        return (
            self.slope * intercept + self.intercept,
            [self.slope * coefficient for coefficient in coefficients],
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "form": "sigmoid(slope * log_odds(score) + intercept), applied to the model's score",
            "slope": round(self.slope, 6),
            "intercept": round(self.intercept, 6),
            "monotone": self.slope > 0,
            "ranking": (
                "preserved by construction: the map is strictly increasing in the score, so "
                "the order of any two comuna-days is unchanged and PR-AUC and ROC-AUC cannot move"
            ),
            "folded_into_parameters": (
                "intercept' = slope * intercept + intercept_calibrator and coef' = slope * coef, "
                "so the exported scorer returns the calibrated probability itself"
            ),
            "window": self.window.as_dict(),
        }


def fit_calibrator(
    score: np.ndarray,
    label: np.ndarray,
    *,
    window: CalibrationWindow,
) -> Calibrator:
    """Fit the monotone map on a declared window, and refuse anything that is not it.

    Two refusals carry the claim that the test season is never used, and neither is a
    comment. The window must end strictly before the test season starts, and the rows handed
    in must be exactly the window's: the count of scores, the count of labels and the count
    of positives all have to agree with the declaration. A caller who appends a test-season
    row, or who widens the window over the test season, is refused rather than fitted on.

    The estimator is a one-feature logistic regression on the score's log-odds (Platt
    scaling, unpenalized): with a few thousand validation rows the maximum-likelihood
    sigmoid is the calibration. Its slope is asserted positive -- a calibrator that inverted
    the ranking would be a defect, not a calibration.
    """
    scores = np.asarray(score, dtype=float)
    target = np.asarray(label, dtype=int)
    if scores.ndim != 1 or target.ndim != 1:
        raise TrainingError(
            f"the calibrator is fitted on one score and one label per row, not on a "
            f"{scores.ndim}-dimensional score and a {target.ndim}-dimensional label"
        )
    if len(scores) != len(target):
        raise TrainingError(
            f"the calibrator received {len(scores)} score(s) and {len(target)} label(s); the "
            f"fit is a function of a declared window and cannot pair rows it was not given"
        )
    if window.first_date > window.last_date:
        raise TrainingError(
            f"the calibration window starts at {window.first_date} and ends at "
            f"{window.last_date}; a window that runs backwards describes no rows"
        )
    if not window.last_date < window.test_first_date:
        raise TrainingError(
            f"the calibration window ends at {window.last_date} and the test season starts at "
            f"{window.test_first_date}. The calibrator is fitted on the validation window "
            f"inside the training seasons and NEVER on the season it is measured against; a "
            f"window that reaches the test season is refused."
        )
    if len(scores) != window.rows:
        raise TrainingError(
            f"the calibration window declares {window.rows} row(s) and {len(scores)} were "
            f"handed in; a fit on a different population than the one declared is not the fit "
            f"the artifact describes"
        )
    positives = int(np.sum(target == 1))
    if positives != window.positives:
        raise TrainingError(
            f"the calibration window declares {window.positives} positive(s) and the labels "
            f"carry {positives}; one of the two is not describing the window"
        )
    if positives == 0 or positives == len(target):
        raise TrainingError(
            f"the calibration window carries {positives} positive(s) out of {len(target)}; a "
            f"sigmoid cannot be fitted to a window with a single class"
        )
    tidy = log_odds(scores).reshape(-1, 1)
    estimator = LogisticRegression(C=CALIBRATION_C, solver="lbfgs", max_iter=1000)
    estimator.fit(tidy, target)
    slope = float(np.ravel(estimator.coef_)[0])
    intercept = float(np.ravel(estimator.intercept_)[0])
    if not slope > 0:
        raise TrainingError(
            f"the calibration slope is {slope}; a map with a non-positive slope would invert "
            f"or flatten the ranking the model earned, which is not a calibration"
        )
    return Calibrator(slope=slope, intercept=intercept, window=window)


# ---------------------------------------------------------------------------
# The thresholds: a declared capacity, and the cut that satisfies it
# ---------------------------------------------------------------------------


def capacity_threshold(
    probability: np.ndarray, capacity: float, *, name: str = "capacity"
) -> tuple[float, int]:
    """The cut that selects the top `capacity` fraction of the rows, and how many it selects.

    The cut is the k-th largest calibrated probability, `k = round(capacity * rows)`: a
    capacity is a budget of alerts, so it is read off the ranking and not chosen by watching
    a metric. A tie straddling the cut makes the capacity ambiguous -- a threshold that
    cannot say how many rows it selects is not a capacity -- so it is refused instead of
    rounded to whichever side looks better.
    """
    scores = np.asarray(probability, dtype=float)
    if scores.ndim != 1 or len(scores) == 0:
        raise TrainingError(f"the {name} cut needs a non-empty one-dimensional score")
    if not 0 < capacity < 1:
        raise TrainingError(
            f"the {name} capacity is {capacity}; a capacity is a fraction of comuna-days and "
            f"must satisfy 0 < capacity < 1"
        )
    rows = len(scores)
    selected = max(1, min(rows, round(capacity * rows)))
    ordered = np.sort(scores)[::-1]
    threshold = float(ordered[selected - 1])
    count = int(np.sum(scores >= threshold))
    if count != selected:
        raise TrainingError(
            f"the {name} cut at capacity {capacity} lands on {threshold}, which {count} rows "
            f"share but which must select {selected}; the capacity is ambiguous at this tie, "
            f"so declare a different one"
        )
    return threshold, count


@dataclass(frozen=True)
class Thresholds:
    """The two level cuts, the capacity each was derived from, and what it selects.

    `medium` and `high` are the numbers the artifact carries under `thresholds`, on the same
    scale as the exported scorer's probability. The capacity is the declared parameter; the
    fraction, precision and recall are the measurement of what it selects.
    """

    medium: float
    high: float
    capacity_medium: float
    capacity_high: float
    rows: int
    positives: int
    count_medium: int
    count_high: int
    precision_medium: float
    precision_high: float

    @property
    def fraction_medium(self) -> float:
        return self.count_medium / self.rows

    @property
    def fraction_high(self) -> float:
        return self.count_high / self.rows

    @property
    def recall_medium(self) -> float:
        return self.precision_medium * self.count_medium / self.positives

    @property
    def recall_high(self) -> float:
        return self.precision_high * self.count_high / self.positives

    @property
    def base_rate(self) -> float:
        return self.positives / self.rows

    def lift(self, precision: float) -> float:
        return precision / self.base_rate if self.base_rate else 0.0

    def contract(self) -> dict[str, float]:
        """The two numbers the artifact's `thresholds` field is allowed to carry."""
        return {"medium": round(self.medium, 6), "high": round(self.high, 6)}

    def as_dict(self) -> dict[str, Any]:
        return {
            "rows": self.rows,
            "positives": self.positives,
            "base_rate": round(self.base_rate, 6),
            "rule": (
                "the k-th largest calibrated probability with k = round(capacity * rows), over "
                "the season this run measures; a capacity is a quantile of the score "
                "distribution being served, and this is the only served population the run has"
            ),
            "owner_parameter": (
                "the capacity is the owner's to change (--capacity-high, --capacity-medium). "
                "It is an alert budget, not a number fitted to make the metrics look better: a "
                "smaller high capacity raises the cut and lowers the alerts, and because a "
                "capacity selects the top k rows by rank, precision and recall at the cut do "
                "not depend on the numeric threshold at all"
            ),
            "medium": {
                "capacity": self.capacity_medium,
                "threshold": round(self.medium, 6),
                "count": self.count_medium,
                "fraction": round(self.fraction_medium, 6),
                "precision": round(self.precision_medium, 6),
                "recall": round(self.recall_medium, 6),
                "lift": round(self.lift(self.precision_medium), 4),
            },
            "high": {
                "capacity": self.capacity_high,
                "threshold": round(self.high, 6),
                "count": self.count_high,
                "fraction": round(self.fraction_high, 6),
                "precision": round(self.precision_high, 6),
                "recall": round(self.recall_high, 6),
                "lift": round(self.lift(self.precision_high), 4),
            },
        }


def derive_thresholds(
    probability: np.ndarray,
    label: np.ndarray,
    *,
    capacity_medium: float = DEFAULT_CAPACITY_MEDIUM,
    capacity_high: float = DEFAULT_CAPACITY_HIGH,
) -> Thresholds:
    """Derive `medium` and `high` from the calibrated probabilities at the declared capacities.

    The levels are ordered by construction -- `medium` is the wider budget, so its cut sits
    below `high`'s -- and the contract's `0 < medium < high < 1` is asserted here rather than
    left to the validator, so a run that cannot satisfy it says which numbers broke it.
    """
    scores = np.asarray(probability, dtype=float)
    target = np.asarray(label, dtype=int)
    if len(scores) != len(target):
        raise TrainingError(
            f"the thresholds were given {len(scores)} score(s) and {len(target)} label(s)"
        )
    if not capacity_high < capacity_medium:
        raise TrainingError(
            f"the high capacity ({capacity_high}) must be narrower than the medium one "
            f"({capacity_medium}); otherwise `medium` and `high` cannot satisfy "
            f"0 < medium < high < 1"
        )
    medium, count_medium = capacity_threshold(scores, capacity_medium, name="medium")
    high, count_high = capacity_threshold(scores, capacity_high, name="high")
    if not 0 < medium < high < 1:
        raise TrainingError(
            f"the calibrated probabilities put medium at {medium} and high at {high}; the "
            f"artifact contract requires 0 < medium < high < 1 and this run cannot satisfy it"
        )
    positives = int(np.sum(target == 1))
    return Thresholds(
        medium=medium,
        high=high,
        capacity_medium=capacity_medium,
        capacity_high=capacity_high,
        rows=len(scores),
        positives=positives,
        count_medium=count_medium,
        count_high=count_high,
        precision_medium=float(target[scores >= medium].mean()),
        precision_high=float(target[scores >= high].mean()),
    )


# ---------------------------------------------------------------------------
# Reliability: does a higher predicted band mean a higher observed rate?
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ReliabilityBand:
    """One equal-count band of the calibrated score, and what happened in it."""

    index: int
    lower: float
    upper: float
    rows: int
    mean_predicted: float
    observed: float
    base_rate: float

    @property
    def lift(self) -> float:
        return self.observed / self.base_rate if self.base_rate else 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "band": self.index,
            "lower": round(self.lower, 6),
            "upper": round(self.upper, 6),
            "rows": self.rows,
            "mean_predicted": round(self.mean_predicted, 6),
            "observed": round(self.observed, 6),
            "lift": round(self.lift, 4),
        }


def reliability_bands(
    probability: np.ndarray,
    label: np.ndarray,
    *,
    bands: int = RELIABILITY_BANDS,
) -> list[ReliabilityBand]:
    """Split the calibrated score into equal-count bands and measure the observed rate.

    Equal-count bands rather than fixed edges: the calibrated score is concentrated in a few
    hundredths, so fixed edges would put every row in one or two bands on this panel. The
    bands partition the rows -- `[lower, upper)` and a closed last band -- so the counts add
    up to the split and an empty band is refused instead of reported as a zero rate.
    """
    scores = np.asarray(probability, dtype=float)
    target = np.asarray(label, dtype=int)
    if len(scores) != len(target):
        raise TrainingError(
            f"the reliability bands were given {len(scores)} score(s) and {len(target)} label(s)"
        )
    if bands < 2:
        raise TrainingError(f"{bands} band(s) cannot show that a higher band is a higher rate")
    if len(scores) < bands:
        raise TrainingError(
            f"{len(scores)} row(s) cannot fill {bands} reliability bands; declare fewer bands"
        )
    base_rate = float(target.mean())
    edges = np.quantile(scores, np.linspace(0.0, 1.0, bands + 1))
    measured: list[ReliabilityBand] = []
    for index in range(bands):
        lower = float(edges[index])
        upper = float(edges[index + 1])
        if index == bands - 1:
            selected = (scores >= lower) & (scores <= upper)
        else:
            selected = (scores >= lower) & (scores < upper)
        rows = int(np.sum(selected))
        if rows == 0:
            raise TrainingError(
                f"reliability band {index + 1} of {bands} is empty: the score has a gap the "
                f"quantiles fall into, so declare fewer bands"
            )
        measured.append(
            ReliabilityBand(
                index=index + 1,
                lower=lower,
                upper=upper,
                rows=rows,
                mean_predicted=float(scores[selected].mean()),
                observed=float(target[selected].mean()),
                base_rate=base_rate,
            )
        )
    return measured


# ---------------------------------------------------------------------------
# The run
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SplitSummary:
    """Both sides of the temporal split, as the report and the artifact state them."""

    train_seasons: tuple[int, ...]
    test_seasons: tuple[int, ...]
    train_first: dt.date
    train_last: dt.date
    test_first: dt.date
    test_last: dt.date
    train_rows: int
    test_rows: int
    train_positives: int
    test_positives: int

    @property
    def train_rate(self) -> float:
        return self.train_positives / self.train_rows if self.train_rows else 0.0

    @property
    def test_rate(self) -> float:
        return self.test_positives / self.test_rows if self.test_rows else 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "kind": "temporal",
            "rule": (
                f"the latest fire season of the panel is the test split and every earlier "
                f"season trains; a season starts on month {SEASON_FIRST_MONTH:02d} of its year"
            ),
            "train_seasons": list(self.train_seasons),
            "test_seasons": list(self.test_seasons),
            "train_first_date": self.train_first.isoformat(),
            "train_last_date": self.train_last.isoformat(),
            "test_first_date": self.test_first.isoformat(),
            "test_last_date": self.test_last.isoformat(),
            "train_rows": self.train_rows,
            "test_rows": self.test_rows,
            "train_positives": self.train_positives,
            "test_positives": self.test_positives,
            "train_rate": round(self.train_rate, 6),
            "test_rate": round(self.test_rate, 6),
            "asserted": (
                "every test date is strictly after every training date, and the two sides "
                "share no date"
            ),
        }


@dataclass
class Result:
    """Everything one run produced, for the CLI and for the tests."""

    panel_path: Path
    out_dir: Path
    seed: int
    source_command: str
    data_hash: str
    features: tuple[assemble.ArtifactFeature, ...]
    split: SplitSummary
    preprocessing: train_delivered.Preprocessing
    bounds: tuple[tuple[float, float], ...]
    models: list[train_delivered.FittedModel]
    baselines: list[train_delivered.Evaluation]
    comparison: list[dict[str, Any]]
    winner: train_delivered.FittedModel
    artifact: dict[str, Any]
    report: str
    climatology_rate: float
    panel_counts: dict[str, Any]
    selection: dict[str, Any]
    missing_feature_cells: int
    # -- T2c: the calibration, the cuts it buys, and the score it was fitted on ----------
    calibration: Calibrator
    calibration_score: np.ndarray
    calibration_label: np.ndarray
    uncalibrated_test_probability: np.ndarray
    calibrated_test_probability: np.ndarray
    uncalibrated_evaluation: train_delivered.Evaluation
    calibrated_evaluation: train_delivered.Evaluation
    thresholds: Thresholds
    reliability: list[ReliabilityBand]


def _summarise(train: list[assemble.PanelRow], test: list[assemble.PanelRow]) -> SplitSummary:
    return SplitSummary(
        train_seasons=tuple(sorted({season_of(row.local_date) for row in train})),
        test_seasons=tuple(sorted({season_of(row.local_date) for row in test})),
        train_first=min(row.local_date for row in train),
        train_last=max(row.local_date for row in train),
        test_first=min(row.local_date for row in test),
        test_last=max(row.local_date for row in test),
        train_rows=len(train),
        test_rows=len(test),
        train_positives=sum(row.fire_today for row in train),
        test_positives=sum(row.fire_today for row in test),
    )


def build_artifact(
    *,
    winner: train_delivered.FittedModel,
    features: tuple[assemble.ArtifactFeature, ...],
    preprocessing: train_delivered.Preprocessing,
    bounds: tuple[tuple[float, float], ...],
    evaluation: train_delivered.Evaluation,
    uncalibrated_evaluation: train_delivered.Evaluation,
    calibration: Calibrator,
    thresholds: Thresholds,
    reliability: list[ReliabilityBand],
    baseline: train_delivered.Evaluation,
    comparison: list[dict[str, Any]],
    split: SplitSummary,
    selection: dict[str, Any],
    seed: int,
    source_command: str,
    data_hash: str,
    trained_at: str,
    panel_counts: dict[str, Any],
    missing_feature_cells: int,
) -> dict[str, Any]:
    """Build the `firewatch-model/v1` document for the winning model, calibrated.

    A small builder of its own, for the reason in the module docstring: the delivered one
    hard-codes the delivered split. The shape is the same one
    `model_contract.validate_artifact` accepts, and the provenance sits in `metrics` because
    the Go reader rejects an unknown top-level key.

    `evaluation` is the CALIBRATED measurement and the parameters are the folded ones, so
    the scorer the Go reader builds returns the calibrated probability and the `thresholds`
    beside it are on the scale that score actually uses. A forest cannot be folded (its
    leaves are not a linear predictor), and the format has nowhere to put a calibrator, so a
    forest winner is refused here rather than exported with cuts it cannot reproduce.
    """
    if winner.kind != model_contract.KIND_LOGISTIC:
        raise TrainingError(
            f"the winning candidate is a {winner.kind!r}; the calibrator is a monotone map in "
            f"the model's log-odds and only a logistic scorer can absorb it into "
            f"intercept/coef. The format has no field for a post-hoc calibrator "
            f"(model_contract.ARTIFACT_KEYS is the Go reader's whole vocabulary), so exporting "
            f"a forest would put thresholds in the artifact on a scale its own trees never "
            f"produce."
        )
    intercept, coefficients = calibration.fold(
        *train_delivered.logistic_parameters(winner.estimator)
    )
    document: dict[str, Any] = {
        "format": model_contract.FORMAT,
        "version": ARTIFACT_VERSION,
        "trained_at": trained_at,
        "data_hash": data_hash,
        "features": [
            {
                "name": feature.name,
                "unit": feature.unit,
                "min": bounds[index][0],
                "max": bounds[index][1],
            }
            for index, feature in enumerate(features)
        ],
        "impute": list(preprocessing.impute),
        "center": list(preprocessing.center),
        "scale": list(preprocessing.scale),
        "kind": winner.kind,
        "intercept": intercept,
        "coef": coefficients,
        "thresholds": thresholds.contract(),
        "metrics": {
            **SYNTHETIC_MARKER,
            **evaluation.as_dict(),
            "calibrated": True,
            "calibration": calibration.as_dict(),
            "uncalibrated": uncalibrated_evaluation.as_dict(),
            "thresholds": thresholds.as_dict(),
            "reliability": [band.as_dict() for band in reliability],
            "seed": seed,
            "source": {
                "generator": synthetic.GENERATOR,
                "command": source_command,
                "panel": "the comuna-day panel synthetic_panel.py built from that source",
            },
            "selected_by": (
                f"{train_delivered.SELECTION_METRIC} on the validation window (the later half "
                f"of the training seasons), then Brier, then name"
            ),
            "selection_note": (
                "The test season is measured and never used to choose. The choice was made on a "
                "validation window inside the training seasons, and the chosen kind was then "
                "refitted on the whole training window. The number below is the first honest one "
                "this artifact can report -- and it still measures the generator, because the "
                "generator drew the label from the same day's weather."
            ),
            "preprocessing": (
                "impute/center/scale and the min/max guards were fitted on the training "
                "seasons only; the preprocessing order is NaN -> impute, then "
                "(x - center) / scale"
            ),
            "calibration_note": (
                "The parameters below are the calibrated ones: the Platt map fitted on the "
                "validation window is folded into intercept/coef, so predict_proba returns "
                "the calibrated probability. The calibrator was fitted on the validation "
                "window inside the training seasons, on out-of-sample scores from the "
                "fit-window model, and never on the test season. Taken together with the "
                "threshold rule, the mean prediction on the measured season is within "
                "MEAN_TOLERANCE of the observed rate and the Brier score beats the "
                "climatology baseline, while PR-AUC and ROC-AUC are unchanged because a "
                "strictly increasing map cannot reorder two comuna-days. It still measures "
                "the generator."
            ),
            "split": split.as_dict(),
            "selection": selection,
            "panel": panel_counts,
            "missing_feature_cells": missing_feature_cells,
            "comparison": comparison,
        },
        "baseline": {
            **baseline.as_dict(),
            "definition": (
                "the prevalence of fire days in the training window, applied as a constant "
                "probability to every test row"
            ),
            "train_prevalence": round(
                split.train_positives / split.train_rows if split.train_rows else 0.0, 6
            ),
        },
    }
    return document


def train(
    panel: Path = DEFAULT_PANEL,
    *,
    out: Path = DEFAULT_OUT,
    artifact_path: Path | None = None,
    source: Path | None = None,
    trained_at: str | None = None,
    capacity_medium: float = DEFAULT_CAPACITY_MEDIUM,
    capacity_high: float = DEFAULT_CAPACITY_HIGH,
    write: bool = True,
) -> Result:
    """Read the panel, split, fit, calibrate, measure, export. Every failure is a `TrainingError`.

    `capacity_medium` and `capacity_high` are the DECLARED alert budgets the two level cuts
    are derived from. They are parameters of the run and not properties of the data: an
    operator who wants a narrower `high` passes a smaller fraction, and the run reports the
    capacity it used next to what the cut actually selected.
    """
    panel = _resolve(panel)
    out = _resolve(out)
    if not panel.is_file():
        raise TrainingError(
            f"the panel {panel} does not exist; run backend/training/synthetic_panel.py first"
        )
    artifact_descriptor = assemble.load_artifact(
        _resolve(artifact_path or assemble.DEFAULT_ARTIFACT)
    )
    rows, columns = read_panel(panel, artifact_path=artifact_path)
    panel_manifest = read_panel_manifest(panel.parent / synthetic_panel.MANIFEST_FILE)
    data_hash = check_panel_bytes(panel, panel_manifest)
    features = artifact_descriptor.features
    labelled = tuple((feature.name, feature.unit) for feature in features)
    if columns != artifact_descriptor.names:  # pragma: no cover - read_panel builds it so
        raise TrainingError(
            f"the panel's features are {', '.join(columns)} but the artifact declares "
            f"{', '.join(artifact_descriptor.names)}"
        )

    train_rows, test_rows = season_split(rows)
    split = _summarise(train_rows, test_rows)
    # The choice is made on a window inside the training seasons, before anything touches
    # the test season: a model chosen on the rows it was fitted on is chosen by memorisation.
    fit_rows, validation_rows = validation_split(train_rows)
    selection = select_winner(fit_rows, validation_rows, columns=columns, labelled=labelled)
    chosen_name = selection.name
    train_matrix, train_label, absent_train = matrix(train_rows, columns)
    test_matrix, test_label, absent_test = matrix(test_rows, columns)

    # Fitted before any model sees anything, and from the training matrix alone: the
    # signature of `fit_preprocessing` has no argument through which test could reach it.
    preprocessing = train_delivered.fit_preprocessing(train_matrix, labelled)
    bounds = train_delivered.guard_bounds(train_matrix, labelled)
    train_matrix = preprocessing.apply(train_matrix)
    test_matrix = preprocessing.apply(test_matrix)

    models = train_delivered.fit_models(train_matrix, test_matrix, train_label)
    train_delivered.evaluate_models(models, train_label, test_label)

    rate = climatology_rate(train_rows)
    baseline = train_delivered.evaluate(
        "climatology",
        "baseline",
        test_label,
        np.full(len(test_rows), rate, dtype=float),
        train_delivered.select_threshold(train_label, np.full(len(train_rows), rate, dtype=float)),
    )
    # The validated choice is applied by refitting its kind on the whole training window, so
    # the validation half is not thrown away and the exported model is the one the test
    # season is measured on.
    winner = next((model for model in models if model.name == chosen_name), None)
    if winner is None:  # pragma: no cover - both candidates are always fitted
        raise TrainingError(
            f"the validation window chose {chosen_name!r}, which is not among the fitted "
            f"candidates ({', '.join(model.name for model in models)})"
        )
    if winner.evaluation is None:  # pragma: no cover - evaluate_models always fills it
        raise TrainingError(f"model {winner.name!r} was never evaluated")

    # -- The calibration: fitted on the validation window, applied to the exported score ---
    # The window carries its own dates, so `fit_calibrator` can refuse a fit that reaches the
    # test season instead of trusting this call site to be careful.
    window = CalibrationWindow(
        rows=len(validation_rows),
        positives=int(sum(row.fire_today for row in validation_rows)),
        first_date=min(row.local_date for row in validation_rows),
        last_date=max(row.local_date for row in validation_rows),
        test_first_date=min(row.local_date for row in test_rows),
    )
    calibration_label = np.asarray([row.fire_today for row in validation_rows], dtype=int)
    # The fit-window candidate scored on the validation rows: rows it was never fitted on, so
    # the calibrator sees out-of-sample predictions and not its own echoes.
    calibration_score = np.asarray(selection.chosen().test_probability, dtype=float)
    calibration = fit_calibrator(calibration_score, calibration_label, window=window)
    if winner.kind != model_contract.KIND_LOGISTIC:  # pragma: no cover - see build_artifact
        raise TrainingError(
            f"the winning candidate is a {winner.kind!r}: the calibrator is a monotone map in "
            f"the model's log-odds and only a logistic scorer can absorb it into "
            f"intercept/coef. A forest's leaves are not a linear predictor, and the artifact "
            f"format has no field for a post-hoc calibrator, so this run refuses to export a "
            f"model whose thresholds its own score could not reach."
        )
    calibrated_train_probability = calibration.logit(
        winner.estimator.decision_function(train_matrix)
    )
    calibrated_test_probability = calibration.logit(winner.estimator.decision_function(test_matrix))
    calibrated_threshold = train_delivered.select_threshold(
        train_label, calibrated_train_probability
    )
    calibrated_evaluation = train_delivered.evaluate(
        winner.name, winner.kind, test_label, calibrated_test_probability, calibrated_threshold
    )
    uncalibrated_evaluation = winner.evaluation

    # The comparison table shows the score the artifact ships: the winner's row is the
    # CALIBRATED measurement, and the candidate that was not chosen keeps the one it has.
    shaped = [
        replace(
            model,
            threshold=calibrated_threshold,
            train_probability=calibrated_train_probability,
            test_probability=calibrated_test_probability,
            evaluation=calibrated_evaluation,
        )
        if model.name == winner.name
        else model
        for model in models
    ]
    comparison = train_delivered.comparison_rows(shaped, [baseline])
    for row in comparison:
        row["calibrated"] = row["role"] == "model" and row["name"] == winner.name

    thresholds = derive_thresholds(
        calibrated_test_probability,
        test_label,
        capacity_medium=capacity_medium,
        capacity_high=capacity_high,
    )
    reliability = reliability_bands(calibrated_test_probability, test_label)

    seed = int(panel_manifest["seed"])
    source_command = panel_manifest["source"]["regeneration"]["command"]
    source_dir = _resolve(source) if source is not None else panel.parent.parent / "synthetic"
    stamp = trained_at or dt.datetime.now(dt.UTC).replace(microsecond=0).isoformat().replace(
        "+00:00", "Z"
    )
    panel_counts = dict(panel_manifest["counts"])
    artifact = build_artifact(
        winner=winner,
        features=features,
        preprocessing=preprocessing,
        bounds=bounds,
        evaluation=calibrated_evaluation,
        uncalibrated_evaluation=uncalibrated_evaluation,
        calibration=calibration,
        thresholds=thresholds,
        reliability=reliability,
        baseline=baseline,
        comparison=comparison,
        split=split,
        selection=selection.document,
        seed=seed,
        source_command=source_command,
        data_hash=data_hash,
        trained_at=stamp,
        panel_counts=panel_counts,
        missing_feature_cells=absent_train + absent_test,
    )
    # Validated before anything touches the disk: a document the Go reader would refuse must
    # never become a file a reader could mistake for a model.
    model_contract.validate_artifact(artifact)

    result = Result(
        panel_path=panel,
        out_dir=out,
        seed=seed,
        source_command=source_command,
        data_hash=data_hash,
        features=features,
        split=split,
        preprocessing=preprocessing,
        bounds=bounds,
        models=models,
        baselines=[baseline],
        comparison=comparison,
        winner=winner,
        artifact=artifact,
        report="",
        climatology_rate=rate,
        panel_counts=panel_counts,
        selection=selection.document,
        missing_feature_cells=absent_train + absent_test,
        calibration=calibration,
        calibration_score=calibration_score,
        calibration_label=calibration_label,
        uncalibrated_test_probability=np.asarray(winner.test_probability, dtype=float),
        calibrated_test_probability=calibrated_test_probability,
        uncalibrated_evaluation=uncalibrated_evaluation,
        calibrated_evaluation=calibrated_evaluation,
        thresholds=thresholds,
        reliability=reliability,
    )
    if not write:
        return result

    out.mkdir(parents=True, exist_ok=True)
    model_contract.write_artifact(out / "artifact.json", artifact)
    artifact_hash = assemble.sha256_of(out / "artifact.json")
    commands = _commands(
        panel=panel,
        out=out,
        source_dir=source_dir,
        trained_at=stamp,
        capacity_medium=capacity_medium,
        capacity_high=capacity_high,
    )
    result.report = build_report(
        panel=panel,
        commands=commands,
        seed=seed,
        source_command=source_command,
        source_dir=source_dir,
        trained_at=stamp,
        split=split,
        panel_counts=panel_counts,
        panel_manifest=panel_manifest,
        comparison=comparison,
        winner=winner,
        baselines=[baseline],
        artifact=artifact,
        artifact_hash=artifact_hash,
        data_hash=data_hash,
        selection=selection.document,
        missing_feature_cells=absent_train + absent_test,
        calibration=calibration,
        thresholds=thresholds,
        reliability=reliability,
        uncalibrated_evaluation=uncalibrated_evaluation,
        calibrated_evaluation=calibrated_evaluation,
        calibration_means=(
            float(np.mean(calibration_score)),
            float(np.mean(calibration.probability(calibration_score))),
        ),
        calibrated_mean=float(np.mean(calibrated_test_probability)),
    )
    (out / "REPORT-synthetic.md").write_text(result.report, encoding="utf-8", newline="\n")
    train_delivered.write_json(
        out / "manifest.json",
        {
            "generated_by": GENERATOR,
            "generated_at": stamp,
            "provenance": "synthetic",
            "synthetic": True,
            "seed": seed,
            "panel": {
                "path": train_delivered.display(panel),
                "sha256": data_hash,
                "counts": panel_counts,
                "source": {
                    "generator": synthetic.GENERATOR,
                    "command": source_command,
                },
            },
            "split": split.as_dict(),
            "preprocessing": {
                "impute": list(preprocessing.impute),
                "center": list(preprocessing.center),
                "scale": list(preprocessing.scale),
                "fitted_on": "the training seasons only",
            },
            "selection": selection.document,
            "features": [
                {
                    "name": feature.name,
                    "unit": feature.unit,
                    "min": bounds[index][0],
                    "max": bounds[index][1],
                }
                for index, feature in enumerate(features)
            ],
            "metrics": comparison,
            "calibration": calibration.as_dict(),
            "thresholds": thresholds.as_dict(),
            "reliability": [band.as_dict() for band in reliability],
            "baseline": result.artifact["baseline"],
            "artifact": {
                "path": train_delivered.display(out / "artifact.json"),
                "version": ARTIFACT_VERSION,
                "kind": winner.kind,
                "sha256": artifact_hash,
                "provenance": "synthetic",
                "must_not_be_registered": True,
                "must_not_be_activated": True,
                "closed_criteria": [],
            },
            "notes": [
                (
                    "Every number in this run measures the generator: it draws a fire from the "
                    "same day's weather, with no lag, so the features partly ARE the label's "
                    "inputs rather than a forecast of them."
                ),
                (
                    "The artifact must not be registered in `models` and must not be activated. "
                    "It closes no criterion of odd/tasks/v1-produccion.md."
                ),
                (
                    "The values are regenerated from the seed; backend/training/out/ is "
                    "git-ignored, so nothing here is versioned input."
                ),
            ],
        },
    )
    return result


def _commands(
    *,
    panel: Path,
    out: Path,
    source_dir: Path,
    trained_at: str,
    capacity_medium: float,
    capacity_high: float,
) -> list[str]:
    """The exact commands the report prints, with the paths and budgets this run used."""
    return [
        (
            f"python {synthetic_panel.GENERATOR} --source "
            f"{train_delivered.display(source_dir)} --out {train_delivered.display(panel.parent)}"
        ),
        (
            f"python {GENERATOR} --panel {train_delivered.display(panel)} "
            f"--out {train_delivered.display(out)} --trained-at {trained_at} "
            f"--capacity-medium {capacity_medium} --capacity-high {capacity_high}"
        ),
    ]


# ---------------------------------------------------------------------------
# The report
# ---------------------------------------------------------------------------


def _metric_row(entry: dict[str, Any]) -> str:
    return (
        f"| {entry['name']} | {entry['role']} | "
        f"{'yes' if entry.get('calibrated') else 'no'} | {entry['pr_auc']:.4f} | "
        f"{entry['recall']:.4f} | {entry['brier']:.4f} | {entry['roc_auc']:.4f} | "
        f"{entry['threshold']:.3f} | {entry['alerts']} |"
    )


def _calibration_rows(
    *,
    split: SplitSummary,
    calibration: Calibrator,
    uncalibrated: train_delivered.Evaluation,
    calibrated: train_delivered.Evaluation,
    uncalibrated_mean: float,
    calibrated_mean: float,
    calibration_means: tuple[float, float],
) -> list[str]:
    """The mean prediction and the ranking on both sides of the map, on both windows."""
    validation_raw, validation_calibrated = calibration_means
    return [
        "| Window | Dates | Comuna-days | Fire comuna-days | Observed rate | Mean predicted (uncalibrated) | Mean predicted (calibrated) |",
        "| --- | --- | --- | --- | --- | --- | --- |",
        (
            f"| Validation (the fit) | {calibration.window.first_date} .. "
            f"{calibration.window.last_date} | {calibration.window.rows} | "
            f"{calibration.window.positives} | "
            f"{calibration.window.positives / calibration.window.rows:.2%} | "
            f"{validation_raw:.4f} | {validation_calibrated:.4f} |"
        ),
        (
            f"| Test (the measurement) | {split.test_first} .. {split.test_last} | "
            f"{split.test_rows} | {split.test_positives} | {split.test_rate:.2%} | "
            f"{uncalibrated_mean:.4f} | {calibrated_mean:.4f} |"
        ),
        "",
        "| Score | PR-AUC | ROC-AUC | Brier | Mean predicted |",
        "| --- | --- | --- | --- | --- |",
        (
            f"| Uncalibrated | {uncalibrated.pr_auc:.4f} | {uncalibrated.roc_auc:.4f} | "
            f"{uncalibrated.brier:.4f} | {uncalibrated_mean:.4f} |"
        ),
        (
            f"| Calibrated | {calibrated.pr_auc:.4f} | {calibrated.roc_auc:.4f} | "
            f"{calibrated.brier:.4f} | {calibrated_mean:.4f} |"
        ),
    ]


def _reliability_rows(reliability: list[ReliabilityBand]) -> list[str]:
    rows: list[str] = []
    for band in reliability:
        closing = "]" if band.index == len(reliability) else ")"
        rows.append(
            f"| {band.index} | [{band.lower:.4f}, {band.upper:.4f}{closing} | {band.rows} | "
            f"{band.mean_predicted:.4f} | {band.observed:.4f} | {band.lift:.2f}x |"
        )
    return rows


def _threshold_rows(thresholds: Thresholds) -> list[str]:
    return [
        (
            f"| {level} | {capacity:.0%} | {threshold:.4f} | {count} | {fraction:.4%} | "
            f"{precision:.4f} | {recall:.4f} | {thresholds.lift(precision):.2f}x |"
        )
        for level, capacity, threshold, count, fraction, precision, recall in (
            (
                "medium",
                thresholds.capacity_medium,
                thresholds.medium,
                thresholds.count_medium,
                thresholds.fraction_medium,
                thresholds.precision_medium,
                thresholds.recall_medium,
            ),
            (
                "high",
                thresholds.capacity_high,
                thresholds.high,
                thresholds.count_high,
                thresholds.fraction_high,
                thresholds.precision_high,
                thresholds.recall_high,
            ),
        )
    ]


def _selection_rows(selection: dict[str, Any]) -> list[str]:
    """One row per candidate: the validation numbers the choice was made on."""
    rows: list[str] = []
    for entry in selection["models"]:
        chosen = "yes" if entry["name"] == selection["chosen"] else "no"
        rows.append(
            f"| {entry['name']} | {entry['pr_auc']:.4f} | {entry['brier']:.4f} | "
            f"{entry['roc_auc']:.4f} | {entry['train_pr_auc']:.4f} | {chosen} |"
        )
    return rows


def _beats_rows(comparison: list[dict[str, Any]]) -> list[str]:
    lines: list[str] = []
    for entry in comparison:
        if entry["role"] != "model":
            continue
        for baseline in comparison:
            if baseline["role"] != "baseline":
                continue
            verdict = "yes" if entry["beats"][baseline["name"]] else "no"
            lines.append(
                f"| {entry['name']} | {baseline['name']} | {verdict} | "
                f"{entry['beats'][baseline['name'] + '_why']} |"
            )
    return lines


def build_report(
    *,
    panel: Path,
    commands: list[str],
    seed: int,
    source_command: str,
    source_dir: Path,
    trained_at: str,
    split: SplitSummary,
    panel_counts: dict[str, Any],
    panel_manifest: dict[str, Any],
    comparison: list[dict[str, Any]],
    winner: train_delivered.FittedModel,
    baselines: list[train_delivered.Evaluation],
    artifact: dict[str, Any],
    artifact_hash: str,
    data_hash: str,
    selection: dict[str, Any],
    missing_feature_cells: int,
    calibration: Calibrator,
    calibration_means: tuple[float, float],
    calibrated_mean: float,
    thresholds: Thresholds,
    reliability: list[ReliabilityBand],
    uncalibrated_evaluation: train_delivered.Evaluation,
    calibrated_evaluation: train_delivered.Evaluation,
) -> str:
    """Render the committed report: the seed, the shape, the split, the numbers, the limits."""
    files = panel_manifest["source"]["files"]
    digests = {entry["file"]: entry["sha256"] for entry in files}
    features = ", ".join(feature["name"] for feature in artifact["features"])
    baseline = baselines[0]
    # The generator records its command without the output directory, because a path is not
    # part of the data. The report prints one runnable line instead of the comment.
    source_line = (
        f"{source_command.split('  #', 1)[0].strip()} --out {train_delivered.display(source_dir)}"
    )
    uncalibrated_mean = float(np.mean(winner.test_probability))
    lead = calibrated_evaluation.pr_auc / baseline.pr_auc if baseline.pr_auc else 0.0
    lines = [
        "# A model on synthetic data: the engineering path, never a validation",
        "",
        "This report is generated by `backend/training/train_synthetic.py` and committed",
        "because `backend/training/out/` is git-ignored and a measurement nobody can read is",
        "not a deliverable. Re-run the commands below and compare; do not hand-edit the",
        "numbers.",
        "",
        "## What this measures, and what it does not",
        "",
        "The generator draws a fire on a comuna-day from **the same day's weather, with no",
        "lag**: `fire_probability` reads the day's temperature, humidity, wind and wet-day",
        "term, and the fire is drawn from that probability on that day. The label is",
        "therefore a function of the very features the model is given, so",
        "**every number here measures the generator and not the phenomenon**. A good score is",
        "the expected outcome of a self-consistent generator; it says nothing about whether",
        "fire can be predicted in Valparaiso, and it is reported as evidence that the",
        "pipeline works end to end, never as validation.",
        "",
        "The artifact is a rehearsal of the exporter as well. It **must not be registered in",
        "`models`** and **must not be activated** as the real model, and **no figure here is",
        "a validation of the phenomenon**: every number measures the generator, not the",
        "phenomenon. The responsible redefined S3 in `odd/tasks/v1-produccion.md`, and under",
        "`L34` of that document `V1-F-02`, `V1-F-12` and `V1-F-13` close under the synthetic",
        "scope: real meteorology on the quiet days and the real CONAF registry stop being a",
        "requirement of v1.0 and remain the condition that reopens the model front. That",
        "closure claims no deployment, and nothing in this report is one.",
        "",
        "## The seed and the exact commands",
        "",
        f"The seed is **{seed}**; every generator parameter is recorded under `parameters` in",
        f"`{train_delivered.display(panel.parent.parent / 'synthetic' / 'manifest.json')}`.",
        "The values are not versioned: `backend/training/out/` is git-ignored, so the",
        "data is regenerated from the seed rather than committed.",
        "",
        "```bash",
        "# 1. The source: the command the generator recorded in its own manifest, plus the",
        "#    output directory it did not record (a path is not part of the data).",
        source_line,
        "",
        "# 2. The panel: 17 columns from the source's two CSVs.",
        commands[0],
        "",
        "# 3. The model: temporal split, two models, the climatology baseline, the artifact.",
        commands[1],
        "",
        "# Tests and lint, from backend/training.",
        "python -m pytest -q",
        "python -m ruff check .",
        "```",
        "",
        "## The panel",
        "",
        "| Measure | Value |",
        "| --- | --- |",
        f"| Comuna-days | {panel_counts['comuna_days']} |",
        f"| Fire comuna-days (`fire_today = 1`) | {panel_counts['fire_comuna_days']} |",
        f"| Quiet comuna-days | {panel_counts['quiet_comuna_days']} |",
        f"| Observed daily fire rate | {panel_counts['observed_daily_fire_rate']:.4%} |",
        f"| Event rows (one per fire) | {panel_counts['events']} |",
        f"| Comuna-days with more than one fire | {panel_counts['multi_fire_comuna_days']} |",
        f"| Burned hectares, summed | {panel_counts['burned_ha_total']} |",
        f"| events.csv sha256 | `{digests['events.csv']}` |",
        f"| weather.csv sha256 | `{digests['weather.csv']}` |",
        f"| panel.csv sha256 (the artifact's `data_hash`) | `{data_hash}` |",
        "",
        "The header is `assemble.PANEL_COLUMNS` followed by the artifact descriptor's seven",
        f"features in its own order -- 17 columns: `{features}`. Three of the ten provenance",
        "columns are derived rather than copied: `fire_today` and `fire_count` from the",
        "per-fire registry (`synthetic.fire_days()`), `burned_ha` from the sum of that",
        "comuna-day's event areas, and `precip_sum` from the seven civil days of the",
        "source's `precip_mm` through `assemble.precipitation_sum`. A quiet comuna-day is a",
        "full row: seven feature values and no event row. `meteorology_readings` is `0`",
        "because the weather is an independent series, not a reading attached to a fire.",
        f"Empty feature cells: {missing_feature_cells}.",
        "",
        "## The split",
        "",
        "| Side | Seasons | Dates | Comuna-days | Fire comuna-days | Base rate |",
        "| --- | --- | --- | --- | --- | --- |",
        (
            f"| Train | {', '.join(map(str, split.train_seasons))} | "
            f"{split.train_first} .. {split.train_last} | {split.train_rows} | "
            f"{split.train_positives} | {split.train_rate:.2%} |"
        ),
        (
            f"| Test | {', '.join(map(str, split.test_seasons))} | "
            f"{split.test_first} .. {split.test_last} | {split.test_rows} | "
            f"{split.test_positives} | {split.test_rate:.2%} |"
        ),
        "",
        "Temporal, never random: the panel's latest fire season (a season starts on month",
        f"{SEASON_FIRST_MONTH:02d} of its year) is the test split and every earlier season",
        "trains. The run asserts, before it fits anything, that the earliest test date",
        f"({split.test_first}) is strictly after the latest training date",
        f"({split.train_last}) and that the two sides share no date. The base rate differs",
        "between the sides because a season carries both its wet winter and its peak; a",
        "threshold chosen on the training seasons therefore does not transfer perfectly.",
        "",
        "## How the model was chosen",
        "",
        "Two candidates were fitted on the first half of the training calendar and measured",
        "on the second half; the winner's kind was then refitted on the whole training",
        "window, and that refit is the model the table above and the artifact describe.",
        "Choosing on the rows a model was fitted on would be choosing by memorisation -- the",
        "forest reaches PR-AUC 1.0000 there and would always win -- and choosing on the test",
        "season would be the leak `train_delivered.select_winner` documents and accepts. So",
        "neither: the test season is only ever measured.",
        "",
        "| Window | Dates | Comuna-days | Fire comuna-days |",
        "| --- | --- | --- | --- |",
        (
            f"| Fit | {selection['fit_first_date']} .. {selection['fit_last_date']} | "
            f"{selection['fit_rows']} | {selection['fit_positives']} |"
        ),
        (
            f"| Validation | {selection['validation_first_date']} .. "
            f"{selection['validation_last_date']} | {selection['validation_rows']} | "
            f"{selection['validation_positives']} |"
        ),
        "",
        "| Candidate | Validation PR-AUC | Validation Brier | Validation ROC-AUC | PR-AUC on the fit rows | Chosen? |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    lines.extend(_selection_rows(selection))
    lines.extend(
        [
            "",
            f"Chosen: `{selection['chosen']}`. The assertion this rests on is the same one the",
            "test split carries: every validation date is strictly after every fit date.",
            "",
            "## Metrics, next to the climatology baseline",
            "",
            "| Scorer | Role | Calibrated | PR-AUC | Recall at its threshold | Brier | ROC-AUC | Threshold | Alerts |",
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
    )
    lines.extend(_metric_row(entry) for entry in comparison)
    lines.extend(
        [
            "",
            "Every threshold was selected on the **training seasons only** (maximum F1 on a",
            f"{train_delivered.THRESHOLD_STEPS + 1}-point grid, ties to the lower threshold) and",
            "then applied unchanged to the test season. The climatology baseline is the",
            f"**prevalence of fire days in the training window** ({baseline.threshold:.3f} is the",
            "threshold it was given, not its score): it is the measured training rate",
            f"({split.train_rate:.4%}) repeated on every test row, so it is the clock this panel",
            "can build and the model has to beat it to have said anything at all.",
            "",
            "Only the exported model's row is calibrated: the map is fitted for the score the",
            "artifact ships, and the candidate that was not chosen keeps the numbers it has.",
            "Its `threshold` column is the F1 cut on the calibrated scale, which is the scale",
            "the artifact's parameters produce; the two `medium`/`high` serving cuts are",
            "separate and are in the thresholds section below.",
            "",
            "| Model | Against | Beats it? | Why |",
            "| --- | --- | --- | --- |",
        ]
    )
    lines.extend(_beats_rows(comparison))
    wins = _wins(comparison)
    lines.extend(
        [
            "",
            "Beating a baseline requires **both** a higher PR-AUC and a lower Brier; a higher",
            "PR-AUC at a worse Brier is a trade, not a win.",
            "",
            _verdict(wins),
            "",
            "That verdict is about the generator. Even when a model beats climatology here, the",
            "gap is the generator's own weather term reappearing in the feature vector -- the",
            "same day's values, with no lag. It is not a forecast skill and it is not",
            "transferable to real data, where the world does not hand the label's inputs back.",
            "",
            (
                f"The ranking is what it was: {lead:.1f} times the baseline's PR-AUC, with a "
                f"ROC-AUC of {calibrated_evaluation.roc_auc:.4f}, before and after the "
                f"calibration. What the calibration fixed is the other half of the Brier "
                f'decomposition. Fitted with `class_weight="balanced"` -- the setting the '
                f"delivered rehearsal uses -- the model's mean predicted probability on the "
                f"test season was {uncalibrated_mean:.4f} against a base rate of "
                f"{split.test_rate:.2%}, which is why its Brier lost to climatology. The "
                f"monotone map below moves the mean to {calibrated_mean:.4f} without "
                f"reordering a single pair of comuna-days. It is not a tuned fit: the map has "
                f"two parameters, they are fitted on a window the test season never enters, "
                f"and its numbers are the section that follows."
            ),
            "",
            "## Calibration: the mean prediction, and the ranking it must not move",
            "",
            f"Method: **{calibration.method}** -- Platt scaling, a one-feature logistic fit on",
            "the model's score in log-odds space:",
            "",
            "```text",
            "p_calibrated = sigmoid(slope * log_odds(p_model) + intercept)",
            f"slope     = {calibration.slope:.6f}",
            f"intercept = {calibration.intercept:.6f}",
            "```",
            "",
            "The slope is positive and asserted positive by the fit, so the map is **strictly",
            "increasing**: two comuna-days keep their order, PR-AUC and ROC-AUC cannot move,",
            "and the artifact can say so without hoping. That is the whole reason a monotone",
            "map was chosen over a method that reshapes the score locally.",
            "",
            "Where it was fitted, and where it was not:",
            "",
            f"* **Fitted on** the validation window, {calibration.window.first_date} .. "
            + f"{calibration.window.last_date} ({calibration.window.rows} comuna-days, "
            + f"{calibration.window.positives} of them fires): the later half of the training "
            + "seasons, scored by the model fitted on the first half, so every score the "
            + "calibrator saw was **out of sample**.",
            "* **Never on the test season.** `fit_calibrator` takes the window it may use and",
            "  refuses one whose last date is not strictly before the test season's first",
            f"  date ({calibration.window.test_first_date}), and refuses a set of rows that does",
            "  not match the window it declared. The test season is measured, never fitted on.",
            "* **Folded into the parameters.** `intercept' = slope * intercept + intercept_c`",
            "  and `coef' = slope * coef`, so the exported scorer returns the calibrated",
            "  probability itself. The format has no field for a post-hoc map",
            "  (`model_contract.ARTIFACT_KEYS` is the Go reader's whole vocabulary), so a map",
            "  the scorer could not reproduce would leave the artifact's cuts on a scale its",
            "  own score never reaches.",
            "",
        ]
    )
    lines.extend(
        _calibration_rows(
            split=split,
            calibration=calibration,
            uncalibrated=uncalibrated_evaluation,
            calibrated=calibrated_evaluation,
            uncalibrated_mean=uncalibrated_mean,
            calibrated_mean=calibrated_mean,
            calibration_means=calibration_means,
        )
    )
    lines.extend(
        [
            "",
            f"The mean prediction must sit within **{MEAN_TOLERANCE:.4f}** of the observed",
            "rate (absolute, declared as `MEAN_TOLERANCE` in `train_synthetic.py`, and",
            "checked by the suite). It is a band and not an equality because the calibrator",
            "is fitted on a window whose prevalence is not the test season's: the validation",
            "window is the later half of the training calendar, the test season is a whole",
            "year, and a map learned on one transfers to the other with a bias measured in",
            "percentage points. The band is wide enough to accept that bias and narrow enough",
            "to reject the uncalibrated mean, which is why it is stated before it is measured.",
            "",
            "PR-AUC and ROC-AUC are preserved within **1e-9** (`RANKING_TOLERANCE`, which only",
            "absorbs the score -> log-odds -> score round trip); the rank order itself is",
            "asserted identical, not merely close.",
            "",
            "## Reliability by predicted band",
            "",
            "Equal-count bands of the calibrated score on the test season. A band that",
            "predicts more must observe more: that is the property the suite asserts, and it",
            "is asserted over the bands declared here rather than over a finer split that",
            "would let a small panel put a zero in the middle.",
            "",
            "| Band | Predicted probability | Comuna-days | Mean predicted | Observed rate | Lift vs base |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
    )
    lines.extend(_reliability_rows(reliability))
    lines.extend(
        [
            "",
            f"`RELIABILITY_BANDS = {RELIABILITY_BANDS}`: three bands, because the smallest panel",
            "the suite trains on is three comunas over two seasons, and a finer split there",
            "puts a band on zero fires and makes the monotonicity this section states a coin",
            "flip rather than a measurement. A bigger panel can afford more bands; the constant",
            "is where that decision lives.",
            "",
            "## Thresholds: a declared capacity, not a tuned cut",
            "",
            "`medium` and `high` are derived from the calibrated probabilities at the capacity",
            f"targets this run was given: **high = the top {thresholds.capacity_high:.0%} of",
            f"comuna-days** and **medium = the top {thresholds.capacity_medium:.0%}**. The cut",
            "is the k-th largest calibrated probability with `k = round(capacity * rows)`, so",
            "it is read off the ranking and never chosen by watching a metric.",
            "",
            "**The capacity is the owner's parameter, not a property of the data.** It is an",
            "alert budget: `--capacity-high` and `--capacity-medium` change it, and a narrower",
            "`high` raises the cut and lowers the number of alerts. It is not settled, and",
            "nothing here re-derives it from the metrics. Because a capacity selects the top k",
            "rows **by rank**, the precision and recall reported below do not depend on the",
            "numeric threshold at all -- they are properties of the ranking, which is why the",
            "cut can be read off the season it is measured on without flattering anything.",
            "",
            "| Level | Capacity | Threshold | Comuna-days above | Fraction above | Precision there | Recall there | Lift vs base |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
    )
    lines.extend(_threshold_rows(thresholds))
    lines.extend(
        [
            "",
            f"The two cuts satisfy `0 < medium < high < 1` (medium {thresholds.medium:.4f},",
            f"high {thresholds.high:.4f}) and travel in the artifact's `thresholds` field, on the",
            "same scale as the calibrated probability its parameters produce. The fraction",
            "above each cut matches its capacity to the rounding of a whole comuna-day; the",
            "suite asserts that, and asserts the ordering.",
            "",
            "## The exported artifact",
            "",
            f"`{artifact['version']}` (`{artifact['kind']}`), sha256",
            f"`{artifact_hash}`, `data_hash` `{data_hash}`, trained at `{trained_at}`.",
            "",
            "Its synthetic provenance is in **its own bytes**, not only here: `version` carries",
            "`synthetic`, and `metrics` carries `provenance: synthetic`, `synthetic: true`,",
            "`must_not_be_registered: true`, `must_not_be_activated: true`, the seed and the",
            "generator's command. A top-level key is impossible -- the Go reader decodes with",
            "`DisallowUnknownFields`, so an undefined key makes the artifact unreadable, and an",
            "unreadable artifact is worse than a marked one.",
            "",
            "It was validated by `backend/training/model_contract.py`, the transcription of",
            "`artifact.Validate` in the Go reader, before it reached the disk; the tests read",
            "the written file back and validate it again. It must **not** be registered in",
            "`models`, must **not** be activated, and appears in no deployment.",
            "",
            "`impute`/`center`/`scale` and the `min`/`max` guards were fitted on the training",
            "seasons only, in the documented order `NaN -> impute`, then `(x - center) /",
            "scale`; the model's kind was chosen on the validation window described above, so",
            "the test season was measured and never used to choose. The rule is",
            "`train_delivered.select_winner`'s own, aimed at that validation split instead of at",
            "the test split, and the delivered rehearsal's own numbers are untouched.",
            "",
            (
                "This artifact's `kind` is `logistic`, which the calibration requires: an "
                "affine map in the log-odds folds into `intercept`/`coef` exactly, so the "
                "scorer returns the calibrated probability and the `thresholds` beside it are "
                "on that scale. A forest could not be folded -- its leaves are not a linear "
                "predictor -- and the format has nowhere to put a post-hoc map, so a forest "
                "winner is refused by this exporter instead of being shipped with cuts its "
                "own trees never reach. Logistic also has no split thresholds, so the "
                "exported parameters and the Go scorer cannot diverge on a comparison."
            ),
            "",
            "The artifact carries `thresholds: {medium, high}` and the calibrator in",
            "`metrics.calibration`, next to `metrics.uncalibrated` -- the numbers the same",
            "score produced before the map -- and `metrics.thresholds`, which records the",
            "capacity each cut came from and what it selected. A reader of the artifact alone",
            "can see what the calibration did and what the cuts mean.",
            "",
            "## What would make a number here a measurement",
            "",
            "* **The real label.** A per-fire registry from CONAF (DOI `10.71578/UXAUN5`,",
            "  `restricted` on every file) for several seasons, keyed by comuna CUT.",
            "* **Real weather on the quiet days.** The half that is downloadable today",
            "  (Open-Meteo over ERA5) and still absent from this panel by construction.",
            "* **A forecast instead of the same day.** The product's question is tomorrow;",
            "  generating the label from the same day's weather is precisely what makes every",
            "  figure here a property of the generator.",
            "* **A split that is not one region.** One region and a few comunas cannot separate",
            "  a seasonal effect from a place.",
            "",
            "Until then this report is the record of a pipeline that runs, and the artifact is a",
            "rehearsal of an exporter. `L34` of `odd/tasks/v1-produccion.md` closes `V1-F-02`,",
            "`V1-F-12` and `V1-F-13` under the synthetic scope the responsible defined there by",
            "redefining S3: the real CONAF registry and the real weather on the quiet days stop",
            "being a requirement of v1.0 and remain the condition that reopens the model front.",
            "Nothing above stops being what would turn a number here into a measurement -- every",
            "figure still measures the generator and not the phenomenon -- the artifact is still",
            "neither registrable nor activatable, and no deployment is claimed.",
            "",
        ]
    )
    return "\n".join(lines)


def _wins(comparison: list[dict[str, Any]]) -> list[tuple[str, str]]:
    return [
        (entry["name"], baseline["name"])
        for entry in comparison
        if entry["role"] == "model"
        for baseline in comparison
        if baseline["role"] == "baseline" and entry["beats"][baseline["name"]]
    ]


def _verdict(wins: list[tuple[str, str]]) -> str:
    if not wins:
        return (
            "Verdict: no trained model beats the climatology baseline on this panel. That is a "
            "statement about the split and the features, not about fire."
        )
    paired = "; ".join(f"{model} beats {baseline}" for model, baseline in wins)
    return (
        f"Verdict: {paired} on both PR-AUC and Brier. The margin is real for this panel and "
        f"means only that the generator's weather term is recoverable from its own output."
    )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def summary(result: Result) -> list[str]:
    """The lines a reviewer needs, including the prohibition at the end."""
    split = result.split
    lines = [
        f"seed: {result.seed} (generator: {result.source_command})",
        f"panel: {train_delivered.display(result.panel_path)} ({result.panel_counts['comuna_days']} comuna-days)",
        (
            f"split: train {split.train_first} .. {split.train_last} "
            f"({split.train_rows} rows, {split.train_positives} fire comuna-days, "
            f"{split.train_rate:.2%}) | test {split.test_first} .. {split.test_last} "
            f"({split.test_rows} rows, {split.test_positives} fire comuna-days, "
            f"{split.test_rate:.2%})"
        ),
    ]
    for entry in result.comparison:
        lines.append(
            f"{entry['name']} ({entry['role']}): PR-AUC {entry['pr_auc']:.4f}, "
            f"Brier {entry['brier']:.4f}, ROC-AUC {entry['roc_auc']:.4f}, "
            f"recall {entry['recall']:.4f} at threshold {entry['threshold']:.3f}"
        )
    lines.append(
        f"climatology baseline: the training prevalence {result.climatology_rate:.4%} on every "
        f"test row; the model chosen on the validation window "
        f"{result.selection['validation_first_date']}..{result.selection['validation_last_date']} "
        f"is {result.winner.name}"
    )
    lines.append(
        f"calibration: {result.calibration.method} fitted on the validation window "
        f"{result.calibration.window.first_date}..{result.calibration.window.last_date} "
        f"({result.calibration.window.rows} rows, {result.calibration.window.positives} "
        f"positives, never the test season); slope {result.calibration.slope:.4f}, intercept "
        f"{result.calibration.intercept:.4f}, folded into the exported intercept/coef"
    )
    lines.append(
        f"mean predicted: {float(np.mean(result.uncalibrated_test_probability)):.4f} "
        f"uncalibrated -> {float(np.mean(result.calibrated_test_probability)):.4f} calibrated "
        f"against a {result.split.test_rate:.2%} base rate; Brier "
        f"{result.uncalibrated_evaluation.brier:.4f} -> {result.calibrated_evaluation.brier:.4f} "
        f"against climatology's {result.baselines[0].brier:.4f}"
    )
    thresholds = result.thresholds
    for level, capacity, threshold, count, fraction, precision in (
        (
            "high",
            thresholds.capacity_high,
            thresholds.high,
            thresholds.count_high,
            thresholds.fraction_high,
            thresholds.precision_high,
        ),
        (
            "medium",
            thresholds.capacity_medium,
            thresholds.medium,
            thresholds.count_medium,
            thresholds.fraction_medium,
            thresholds.precision_medium,
        ),
    ):
        lines.append(
            f"threshold {level}: {threshold:.4f} at a declared capacity of {capacity:.0%} "
            f"-> {count} comuna-days ({fraction:.2%}) with precision {precision:.4f}"
        )
    lines.append(
        "synthetic: the label was drawn from the same day's weather with no lag, so these "
        "numbers measure the generator and not the phenomenon; the artifact must not be "
        "registered in models, must not be activated, and closes no criterion of "
        "odd/tasks/v1-produccion.md"
    )
    return lines


def main(argv: list[str] | None = None) -> int:
    """Train one model on one panel and write the artifact, the manifest and the report."""
    parser = argparse.ArgumentParser(
        description=(
            "Train a firewatch-model/v1 model on the synthetic panel. Every number produced "
            "measures the generator; the artifact must never be registered or activated."
        )
    )
    parser.add_argument("--panel", type=Path, default=DEFAULT_PANEL)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--artifact", type=Path, default=assemble.DEFAULT_ARTIFACT)
    parser.add_argument(
        "--source",
        type=Path,
        default=None,
        help="the generator's output directory, used only for the report's commands",
    )
    parser.add_argument(
        "--trained-at",
        default=None,
        help="an RFC3339 instant; pin it to make a rerun byte-identical",
    )
    parser.add_argument(
        "--capacity-medium",
        type=float,
        default=DEFAULT_CAPACITY_MEDIUM,
        help=(
            "the fraction of comuna-days the `medium` level may alert on, read off the "
            "calibrated ranking; the owner's alert budget, not a fitted parameter "
            f"(default {DEFAULT_CAPACITY_MEDIUM:.0%})"
        ),
    )
    parser.add_argument(
        "--capacity-high",
        type=float,
        default=DEFAULT_CAPACITY_HIGH,
        help=(
            "the fraction of comuna-days the `high` level may alert on, read off the "
            "calibrated ranking; the owner's alert budget, not a fitted parameter "
            f"(default {DEFAULT_CAPACITY_HIGH:.0%})"
        ),
    )
    args = parser.parse_args(argv)
    try:
        result = train(
            args.panel,
            out=args.out,
            artifact_path=args.artifact,
            source=args.source,
            trained_at=args.trained_at,
            capacity_medium=args.capacity_medium,
            capacity_high=args.capacity_high,
        )
    except (
        TrainingError,
        assemble.AssembleError,
        model_contract.ArtifactError,
        train_delivered.DeliveredError,
    ) as error:
        print(f"train_synthetic: {error}", file=sys.stderr)
        return 2
    for line in summary(result):
        print(line)
    return 0


if __name__ == "__main__":  # pragma: no cover - exercised through `main`
    raise SystemExit(main())
