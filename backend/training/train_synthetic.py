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
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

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


def select_winner(
    fit_rows: list[assemble.PanelRow],
    validation_rows: list[assemble.PanelRow],
    *,
    columns: tuple[str, ...],
    labelled: tuple[tuple[str, str], ...],
) -> tuple[str, dict[str, Any]]:
    """Fit both candidates on the fit window, choose on validation, and describe the choice.

    The models here are only for the CHOICE: they are fitted on the fit window and scored on
    the validation window, and nothing they learned is exported. The exported model is the
    winner's kind refitted on the whole training window, so the last half of that window is
    not thrown away, and the test season is never seen by either pass.

    The rule is `train_delivered.select_winner`'s own -- highest PR-AUC, then lowest Brier,
    then name -- applied to the split the models were evaluated on, which here is validation.
    """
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
    return chosen.name, document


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
    """Build the `firewatch-model/v1` document for the winning model.

    A small builder of its own, for the reason in the module docstring: the delivered one
    hard-codes the delivered split. The shape is the same one
    `model_contract.validate_artifact` accepts, and the provenance sits in `metrics` because
    the Go reader rejects an unknown top-level key.
    """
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
        "metrics": {
            **SYNTHETIC_MARKER,
            **evaluation.as_dict(),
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
    # No `thresholds`: the level cut points are a serving concern and this artifact has no
    # serving surface. The threshold that WAS chosen on the training split is in
    # `metrics.threshold`, where its provenance travels with it.
    if winner.kind == model_contract.KIND_LOGISTIC:
        intercept, coefficients = train_delivered.logistic_parameters(winner.estimator)
        document["intercept"] = intercept
        document["coef"] = coefficients
    else:
        document["trees"] = train_delivered.forest_trees(winner.estimator)
    return document


def train(
    panel: Path = DEFAULT_PANEL,
    *,
    out: Path = DEFAULT_OUT,
    artifact_path: Path | None = None,
    source: Path | None = None,
    trained_at: str | None = None,
    write: bool = True,
) -> Result:
    """Read the panel, split, fit, measure, export. Every failure is a `TrainingError`."""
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
    chosen_name, selection = select_winner(
        fit_rows, validation_rows, columns=columns, labelled=labelled
    )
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
    comparison = train_delivered.comparison_rows(models, [baseline])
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
        evaluation=winner.evaluation,
        baseline=baseline,
        comparison=comparison,
        split=split,
        selection=selection,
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
        selection=selection,
        missing_feature_cells=absent_train + absent_test,
    )
    if not write:
        return result

    out.mkdir(parents=True, exist_ok=True)
    model_contract.write_artifact(out / "artifact.json", artifact)
    artifact_hash = assemble.sha256_of(out / "artifact.json")
    commands = _commands(panel=panel, out=out, source_dir=source_dir, trained_at=stamp)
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
        selection=selection,
        missing_feature_cells=absent_train + absent_test,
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
            "selection": selection,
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


def _commands(*, panel: Path, out: Path, source_dir: Path, trained_at: str) -> list[str]:
    """The exact commands the report prints, with the paths this run actually used."""
    return [
        (
            f"python {synthetic_panel.GENERATOR} --source "
            f"{train_delivered.display(source_dir)} --out {train_delivered.display(panel.parent)}"
        ),
        (
            f"python {GENERATOR} --panel {train_delivered.display(panel)} "
            f"--out {train_delivered.display(out)} --trained-at {trained_at}"
        ),
    ]


# ---------------------------------------------------------------------------
# The report
# ---------------------------------------------------------------------------


def _metric_row(entry: dict[str, Any]) -> str:
    return (
        f"| {entry['name']} | {entry['role']} | {entry['pr_auc']:.4f} | "
        f"{entry['recall']:.4f} | {entry['brier']:.4f} | {entry['roc_auc']:.4f} | "
        f"{entry['threshold']:.3f} | {entry['alerts']} |"
    )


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
) -> str:
    """Render the committed report: the seed, the shape, the split, the numbers, the limits."""
    files = panel_manifest["source"]["files"]
    digests = {entry["file"]: entry["sha256"] for entry in files}
    features = ", ".join(feature["name"] for feature in artifact["features"])
    baseline = baselines[0]
    kind = artifact["kind"]
    # The generator records its command without the output directory, because a path is not
    # part of the data. The report prints one runnable line instead of the comment.
    source_line = (
        f"{source_command.split('  #', 1)[0].strip()} --out {train_delivered.display(source_dir)}"
    )
    mean_probability = float(np.mean(winner.test_probability))
    lead = (
        winner.evaluation.pr_auc / baseline.pr_auc
        if winner.evaluation is not None and baseline.pr_auc
        else 0.0
    )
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
        "`models`** and **must not be activated** as the real model, and **nothing here",
        "closes any criterion of `odd/tasks/v1-produccion.md`**: the acta's S3 still requires",
        "real meteorology on the quiet days and the real CONAF registry, and neither is in",
        "this data. `V1-F-02`, `V1-F-12` and `V1-F-13` stay open.",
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
            "| Scorer | Role | PR-AUC | Recall at its threshold | Brier | ROC-AUC | Threshold | Alerts |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |",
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
                f"Why a model with {lead:.1f} times the baseline's PR-AUC can still lose on "
                f'Brier: both models were fitted with `class_weight="balanced"`, the setting '
                f"the delivered rehearsal uses and this run keeps unchanged, so the "
                f"probabilities are pushed toward the positive class. The exported model's "
                f"mean predicted probability on the test seasons is {mean_probability:.4f} "
                f"against a base rate of {split.test_rate:.2%}. Recalibrating would move the "
                f"Brier without changing the ranking, and tuning the fit until the baseline "
                f"comparison looks better is exactly what this package refuses to do; the "
                f"number is reported as it came out."
            ),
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
                "This artifact's `kind` is `forest`, and `train_delivered.forest_trees` "
                "documents a divergence this exporter cannot remove: scikit-learn walks a tree "
                "in `float32` while the Go scorer walks `float64`, so a row whose value sits "
                "within one float32 step of a threshold can take the other branch. It is "
                "disclosed because this artifact is a rehearsal that is never served; a "
                "servable export would prefer `kind: logistic`, which has no thresholds at "
                "all and therefore no such divergence."
                if kind == model_contract.KIND_FOREST
                else (
                    "This artifact's `kind` is `logistic`, which has no thresholds, so the "
                    "exported parameters and the Go scorer cannot diverge on a comparison."
                )
            ),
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
            "rehearsal of an exporter. It closes no criterion of `odd/tasks/v1-produccion.md`:",
            "`V1-F-02`, `V1-F-12` and `V1-F-13` stay open, as the front's own log records.",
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
    args = parser.parse_args(argv)
    try:
        result = train(
            args.panel,
            out=args.out,
            artifact_path=args.artifact,
            source=args.source,
            trained_at=args.trained_at,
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
