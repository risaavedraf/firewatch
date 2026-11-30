"""Training on the synthetic panel: the split, the baseline, the artifact, determinism.

Every number here is evidence about the GENERATOR. The generator draws a fire from the
same day's weather with no lag, so a model fitted on this panel is allowed to be good:
that agreement is what the pipeline is being proven with, and it says nothing about the
phenomenon. The prohibition travels with the artifact (`metrics.provenance`,
`must_not_be_registered`, `must_not_be_activated`) and is asserted from the file.

The expectations that can be derived without the module are derived again: the split's
ordering is recomputed from the panel rows, the climatology baseline's PR-AUC and Brier
are recomputed from the training prevalence, and the preprocessing parameters are
recomputed from the training matrix. A test that only repeats what the module computed
proves the module agrees with itself.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import replace
from itertools import pairwise
from pathlib import Path

import numpy as np
import pytest

import assemble
import model_contract
import synthetic
import synthetic_panel
import train_synthetic

GENERATED_AT = "2026-11-29T00:00:00Z"
TRAINED_AT = "2026-11-29T00:00:00Z"

ARTIFACT = assemble.load_artifact(assemble.DEFAULT_ARTIFACT)

REPO_ROOT = Path(__file__).resolve().parents[3]

#: Three comunas, as `tests/test_synthetic.py` and `tests/test_synthetic_panel.py` pin.
COMUNAS = ("05101", "05102", "05104")
SEED = 7

#: Two fire seasons, so the temporal split has an earlier one to train on and a later one
#: to be judged on: season 2016 is December, season 2017 runs to December.
START = "2016-12-01"
END = "2017-12-31"


def generate(start: str = START, end: str = END, comunas=COMUNAS, seed: int = SEED):
    return synthetic.generate(
        synthetic.SyntheticConfig(
            seed=seed,
            start=dt.date.fromisoformat(start),
            end=dt.date.fromisoformat(end),
            comunas=tuple(comunas),
        )
    )


def read_manifest(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def source(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("train-source") / "source"
    synthetic.write(out, generate(), generated_at=GENERATED_AT)
    return out


@pytest.fixture(scope="module")
def panel(source: Path, tmp_path_factory) -> Path:
    """The panel file, built from the source through the public panel interface."""
    built, manifest = synthetic_panel.build(source)
    out = tmp_path_factory.mktemp("train-panel") / "panel"
    synthetic_panel.write(out, built, manifest)
    return out / synthetic_panel.PANEL_FILE


@pytest.fixture(scope="module")
def run(panel: Path, tmp_path_factory) -> train_synthetic.Result:
    """One full training run that writes, reused by every test that needs its numbers."""
    return train_synthetic.train(
        panel,
        out=tmp_path_factory.mktemp("train-out") / "model",
        trained_at=TRAINED_AT,
    )


def panel_rows(panel: Path):
    rows, features = train_synthetic.read_panel(panel)
    return rows, features


# ---------------------------------------------------------------------------
# The split: earlier seasons train, the later season is the test split
# ---------------------------------------------------------------------------


def test_the_split_puts_every_test_date_strictly_after_the_training_dates(panel):
    rows, _features = panel_rows(panel)
    train, test = train_synthetic.season_split(rows)
    assert train and test
    assert min(row.local_date for row in test) > max(row.local_date for row in train)
    assert {row.local_date for row in train}.isdisjoint({row.local_date for row in test})
    # Earlier seasons train, the later one is the test split -- the split rule, stated.
    assert {train_synthetic.season_of(row.local_date) for row in train} == {2016}
    assert {train_synthetic.season_of(row.local_date) for row in test} == {2017}
    # Both sides carry the label's two values, or the fit or the evaluation is undefined.
    assert 0 < sum(row.fire_today for row in train) < len(train)
    assert 0 < sum(row.fire_today for row in test) < len(test)


def test_a_split_that_leaves_a_test_date_at_or_before_training_is_refused(panel):
    rows, _features = panel_rows(panel)
    train, test = train_synthetic.season_split(rows)
    # A test row dated inside the training window.
    with pytest.raises(train_synthetic.TrainingError):
        train_synthetic.assert_temporal_split(train, [train[-1], *test])
    # The two sides swapped, which puts every test date before every training date.
    with pytest.raises(train_synthetic.TrainingError):
        train_synthetic.assert_temporal_split(test, train)
    with pytest.raises(train_synthetic.TrainingError):
        train_synthetic.assert_temporal_split(train, [])


def test_a_panel_with_a_single_season_is_refused(panel):
    rows, _features = panel_rows(panel)
    single = [row for row in rows if train_synthetic.season_of(row.local_date) == 2017]
    with pytest.raises(train_synthetic.TrainingError):
        train_synthetic.season_split(single)


# ---------------------------------------------------------------------------
# The artifact: the independent checker, and prose in its own bytes
# ---------------------------------------------------------------------------


def test_the_exported_artifact_passes_the_independent_contract_checker(run):
    # The writer validated before writing; the checker is the transcription of the Go
    # reader's rules, so neither side can certify itself.
    model_contract.validate_artifact(run.artifact)
    document = model_contract.load_artifact(run.out_dir / "artifact.json")
    assert document == run.artifact
    assert document["format"] == model_contract.FORMAT
    assert [feature["name"] for feature in document["features"]] == list(ARTIFACT.names)
    assert [feature["unit"] for feature in document["features"]] == [
        feature.unit for feature in ARTIFACT.features
    ]
    assert set(document) <= set(model_contract.ARTIFACT_KEYS)


def test_the_artifact_declares_its_synthetic_provenance(run):
    document = model_contract.load_artifact(run.out_dir / "artifact.json")
    assert "synthetic" in document["version"]
    assert document["version"] == train_synthetic.ARTIFACT_VERSION
    metrics = document["metrics"]
    assert metrics["provenance"] == "synthetic"
    assert metrics["must_not_be_registered"] is True
    assert metrics["must_not_be_activated"] is True
    assert metrics["seed"] == SEED
    # The command that regenerates the data, so the document is auditable without the
    # files it was fitted on -- which are git-ignored and never committed.
    assert "synthetic.py" in metrics["source"]["command"]
    assert document["data_hash"] == run.data_hash


def test_the_run_writes_the_artifact_the_manifest_and_the_report(run):
    for name in ("artifact.json", "manifest.json", "REPORT-synthetic.md"):
        assert (run.out_dir / name).is_file(), name
    manifest = read_manifest(run.out_dir / "manifest.json")
    assert manifest["provenance"] == "synthetic"
    assert manifest["artifact"]["must_not_be_registered"] is True
    assert manifest["artifact"]["must_not_be_activated"] is True
    assert manifest["seed"] == SEED


# ---------------------------------------------------------------------------
# The metrics: the same vocabulary as the delivered rehearsal, next to climatology
# ---------------------------------------------------------------------------


def test_the_comparison_reports_every_scorer_with_the_same_metric_vocabulary(run):
    names = [row["name"] for row in run.comparison]
    assert names == [model.name for model in run.models] + ["climatology"]
    needed = {
        "name",
        "kind",
        "rows",
        "positives",
        "threshold",
        "pr_auc",
        "recall",
        "brier",
        "roc_auc",
        "alerts",
        "true_positives",
        "role",
        "beats",
    }
    for row in run.comparison:
        assert needed <= set(row), row["name"]
    baseline = run.comparison[-1]
    assert baseline["role"] == "baseline"
    assert baseline["kind"] == "baseline"
    assert baseline["beats"], "the beats matrix must name every model it was compared with"
    # The artifact carries the same numbers, so a reader of the model does not need the
    # report to know what the baseline scored. `as_dict` renders six decimals, so the
    # comparison is made at that precision rather than at the float's.
    assert run.artifact["baseline"]["pr_auc"] == pytest.approx(run.baselines[0].pr_auc, abs=1e-6)
    assert run.artifact["metrics"]["comparison"] == run.comparison
    # The winner is one of the fitted models and is reported with its TEST numbers.
    assert run.winner.name in {model.name for model in run.models}
    winner_row = run.comparison[names.index(run.winner.name)]
    assert winner_row["pr_auc"] == pytest.approx(run.winner.evaluation.pr_auc, abs=1e-6)


def test_the_climatology_baseline_is_the_training_prevalence(run, panel):
    rows, _features = panel_rows(panel)
    train, test = train_synthetic.season_split(rows)
    prevalence = sum(row.fire_today for row in train) / len(train)
    assert run.climatology_rate == pytest.approx(prevalence)

    baseline = run.baselines[0]
    assert baseline.name == "climatology"
    # A score that is the same on every row has one threshold: PR-AUC is the evaluated
    # split's positive rate, ROC-AUC is 0.5, and the Brier is the mean squared distance
    # to that constant. All three are re-derived here without the module's help.
    test_rate = sum(row.fire_today for row in test) / len(test)
    assert baseline.pr_auc == pytest.approx(test_rate)
    assert baseline.roc_auc == pytest.approx(0.5)
    expected_brier = sum((prevalence - row.fire_today) ** 2 for row in test) / len(test)
    assert baseline.brier == pytest.approx(expected_brier)
    # The threshold was selected on the training split, where a constant score alerts on
    # every row at the lowest grid point -- not tuned against the test split.
    assert baseline.threshold < prevalence
    assert baseline.alerts == baseline.rows


def test_the_winner_is_chosen_on_a_validation_window_inside_the_training_seasons(run):
    """The choice must not be made on the test split, nor on the split the model fitted.

    A model chosen on the rows it was fitted on is chosen by memorisation: the forest
    reaches PR-AUC 1.0000 on the training window and says nothing. So the training
    seasons are cut once more, temporally, and the later half is the window the model is
    CHOSEN on; the test season is only ever measured.
    """
    selection = run.artifact["metrics"]["selection"]
    assert selection["validation_first_date"] > selection["fit_last_date"]
    # The validation window sits inside the training seasons, so it can never reach the
    # season the model is measured on.
    assert selection["validation_last_date"] < run.split.test_first.isoformat()
    assert selection["chosen"] == run.winner.name
    assert {model["name"] for model in selection["models"]} == {model.name for model in run.models}
    assert selection["validation_rows"] > 0 and selection["validation_positives"] > 0


def test_preprocessing_and_guards_are_fitted_on_the_training_split_only(run, panel):
    rows, features = panel_rows(panel)
    train, _test = train_synthetic.season_split(rows)
    train_matrix = np.asarray(
        [[row.features[name] for name in features] for row in train], dtype=float
    )
    assert np.asarray(run.artifact["center"]) == pytest.approx(train_matrix.mean(axis=0))
    assert np.asarray(run.artifact["scale"]) == pytest.approx(train_matrix.std(axis=0))
    assert np.asarray(run.artifact["impute"]) == pytest.approx(np.nanmedian(train_matrix, axis=0))
    # Not the whole panel: the test season moves every one of those parameters.
    whole = np.asarray([[row.features[name] for name in features] for row in rows], dtype=float)
    assert not np.allclose(train_matrix.mean(axis=0), whole.mean(axis=0))
    for index, feature in enumerate(run.artifact["features"]):
        assert feature["min"] == pytest.approx(float(train_matrix[:, index].min()))
        assert feature["max"] == pytest.approx(float(train_matrix[:, index].max()))


# ---------------------------------------------------------------------------
# Determinism: one seed, one panel, one set of numbers
# ---------------------------------------------------------------------------


def test_the_same_seed_produces_the_same_panel_and_the_same_metrics(tmp_path):
    for root in (tmp_path / "a", tmp_path / "b"):
        source = root / "source"
        synthetic.write(source, generate(), generated_at=GENERATED_AT)
        built, manifest = synthetic_panel.build(source)
        synthetic_panel.write(root / "panel", built, manifest)

    left = tmp_path / "a" / "panel" / synthetic_panel.PANEL_FILE
    right = tmp_path / "b" / "panel" / synthetic_panel.PANEL_FILE
    assert left.read_bytes() == right.read_bytes()

    first = train_synthetic.train(left, out=tmp_path / "a" / "model", trained_at=TRAINED_AT)
    second = train_synthetic.train(right, out=tmp_path / "b" / "model", trained_at=TRAINED_AT)
    assert first.data_hash == second.data_hash
    assert first.comparison == second.comparison
    assert first.artifact == second.artifact
    assert (first.out_dir / "artifact.json").read_bytes() == (
        second.out_dir / "artifact.json"
    ).read_bytes()
    # The calibration and the cuts derived from it are part of "the same numbers".
    assert np.array_equal(first.calibrated_test_probability, second.calibrated_test_probability)
    assert first.calibration.as_dict() == second.calibration.as_dict()
    assert first.thresholds.as_dict() == second.thresholds.as_dict()


# ---------------------------------------------------------------------------
# T2c: the calibration, the cuts it buys, and the ranking it must not move
# ---------------------------------------------------------------------------


def committed_report() -> str:
    return (REPO_ROOT / "backend" / "training" / "REPORT-synthetic.md").read_text(encoding="utf-8")


def test_the_calibrated_probability_averages_the_observed_rate(run, panel):
    """A ~5 % base rate has to produce a mean prediction near 5 %, not near 33 %.

    The tolerance is `train_synthetic.MEAN_TOLERANCE`, declared in the module and quoted by
    the report, because the calibrator is fitted on a validation window whose prevalence is
    not the test season's: the comparison is a band, and the band is stated before it is
    measured.
    """
    rows, _features = panel_rows(panel)
    _train, test = train_synthetic.season_split(rows)
    observed = sum(row.fire_today for row in test) / len(test)
    # The defect T2c exists for, measured here and not taken on trust: balanced class
    # weights push the score away from the base rate by a factor of several.
    assert float(np.mean(run.uncalibrated_test_probability)) > observed * 2
    calibrated = float(np.mean(run.calibrated_test_probability))
    assert abs(calibrated - observed) <= train_synthetic.MEAN_TOLERANCE


def test_the_mean_tolerance_is_declared_and_quoted_in_the_report():
    tolerance = train_synthetic.MEAN_TOLERANCE
    assert 0 < tolerance <= 0.02
    assert f"{tolerance:.4f}" in committed_report()


def test_the_calibrated_brier_beats_climatology(run, panel):
    rows, _features = panel_rows(panel)
    train, test = train_synthetic.season_split(rows)
    label = np.asarray([row.fire_today for row in test], dtype=int)
    prevalence = sum(row.fire_today for row in train) / len(train)
    calibrated = np.asarray(run.calibrated_test_probability, dtype=float)
    # Recomputed here from the probabilities and the prevalence, so the two numbers have
    # two authors and a shared mistake cannot make them agree.
    calibrated_brier = float(np.mean((calibrated - label) ** 2))
    climatology_brier = float(np.mean((prevalence - label) ** 2))
    assert calibrated_brier < climatology_brier
    assert run.calibrated_evaluation.brier == pytest.approx(calibrated_brier, abs=1e-9)
    # And it still wins on the axis the calibration does not buy -- the one already real.
    assert run.calibrated_evaluation.pr_auc > run.baselines[0].pr_auc


def test_the_calibration_does_not_move_the_ranking(run):
    raw = np.asarray(run.uncalibrated_test_probability, dtype=float)
    calibrated = np.asarray(run.calibrated_test_probability, dtype=float)
    tolerance = train_synthetic.RANKING_TOLERANCE
    assert run.calibrated_evaluation.pr_auc == pytest.approx(
        run.uncalibrated_evaluation.pr_auc, abs=tolerance
    )
    assert run.calibrated_evaluation.roc_auc == pytest.approx(
        run.uncalibrated_evaluation.roc_auc, abs=tolerance
    )
    # Monotone by construction -- a positive slope in the log-odds -- so the order is not
    # merely close to the original: it IS the original.
    assert run.calibration.slope > 0
    assert np.array_equal(np.argsort(-raw, kind="stable"), np.argsort(-calibrated, kind="stable"))


def test_the_reliability_bands_rise_with_the_predicted_probability(run):
    bands = run.reliability
    assert len(bands) == train_synthetic.RELIABILITY_BANDS
    assert sum(band.rows for band in bands) == run.split.test_rows
    assert all(band.rows > 0 for band in bands)
    for lower, upper in pairwise(bands):
        assert lower.upper <= upper.lower
        assert upper.mean_predicted > lower.mean_predicted
        # The declared property: a higher predicted band is a higher observed rate.
        assert upper.observed > lower.observed


def test_the_calibrator_is_fitted_on_the_validation_window_only(run):
    """Proved by construction, not by a comment.

    Three facts. The window the map was fitted on ends before the test season starts; the
    map reproduces exactly from that window's own out-of-sample scores and labels and
    nothing else; and a window that reaches the test season, or a row with no declared slot
    in it, is refused outright.
    """
    assert run.calibration.window.last_date < run.split.test_first
    assert run.calibration.window.test_first_date == run.split.test_first
    rebuilt = train_synthetic.fit_calibrator(
        run.calibration_score, run.calibration_label, window=run.calibration.window
    )
    assert rebuilt.slope == run.calibration.slope
    assert rebuilt.intercept == run.calibration.intercept
    # A sentinel: the same fit, with the declared window reaching into the test season.
    leaked = replace(run.calibration.window, last_date=run.split.test_first)
    with pytest.raises(train_synthetic.TrainingError):
        train_synthetic.fit_calibrator(run.calibration_score, run.calibration_label, window=leaked)
    # A sentinel row: one more row than the window declares is a different population and
    # is refused instead of being fitted on.
    with pytest.raises(train_synthetic.TrainingError):
        train_synthetic.fit_calibrator(
            np.append(run.calibration_score, 0.99),
            run.calibration_label,
            window=run.calibration.window,
        )


def test_the_thresholds_are_the_declared_capacity_of_the_calibrated_score(run, panel):
    thresholds = run.thresholds
    assert 0 < thresholds.medium < thresholds.high < 1
    assert thresholds.capacity_high == train_synthetic.DEFAULT_CAPACITY_HIGH
    assert thresholds.capacity_medium == train_synthetic.DEFAULT_CAPACITY_MEDIUM
    probability = np.asarray(run.calibrated_test_probability, dtype=float)
    rows, _features = panel_rows(panel)
    _train, test = train_synthetic.season_split(rows)
    label = np.asarray([row.fire_today for row in test], dtype=int)
    for level, capacity in (
        ("medium", thresholds.capacity_medium),
        ("high", thresholds.capacity_high),
    ):
        above = probability >= getattr(thresholds, level)
        # Recomputed from the probabilities: the cut selects the declared capacity, up to
        # the rounding of a whole comuna-day.
        assert int(above.sum()) == getattr(thresholds, f"count_{level}")
        assert abs(float(above.mean()) - capacity) <= 1.0 / len(probability)
        assert getattr(thresholds, f"fraction_{level}") == pytest.approx(float(above.mean()))
        assert getattr(thresholds, f"precision_{level}") == pytest.approx(
            float(label[above].mean())
        )
    # The artifact carries the same two numbers the contract demands, on the scale of the
    # parameters it exports.
    document = model_contract.load_artifact(run.out_dir / "artifact.json")
    assert document["thresholds"]["medium"] == pytest.approx(thresholds.medium, abs=1e-6)
    assert document["thresholds"]["high"] == pytest.approx(thresholds.high, abs=1e-6)


def test_the_capacity_is_a_parameter_of_the_run_and_not_a_property_of_the_data(
    panel, run, tmp_path
):
    """The alert budget is the owner's: changing it changes the cut, not the ranking.

    Two runs, one narrower than the other, on the same panel and the same seed. The cut
    moves the way a budget must move -- a narrower `high` selects fewer comuna-days and sits
    higher -- and the fraction each cut selects follows the capacity it was given.
    """
    narrow = train_synthetic.train(
        panel,
        out=tmp_path / "narrow",
        trained_at=TRAINED_AT,
        capacity_high=0.01,
        capacity_medium=0.05,
    )
    wide = train_synthetic.train(
        panel,
        out=tmp_path / "wide",
        trained_at=TRAINED_AT,
        capacity_high=0.05,
        capacity_medium=0.20,
    )
    assert narrow.thresholds.capacity_high == 0.01
    assert wide.thresholds.capacity_high == 0.05
    assert narrow.thresholds.high > wide.thresholds.high
    for outcome in (narrow, wide):
        rows = len(outcome.calibrated_test_probability)
        for level in ("high", "medium"):
            selected = getattr(outcome.thresholds, f"fraction_{level}")
            assert abs(selected - getattr(outcome.thresholds, f"capacity_{level}")) <= 1.0 / rows
    # The ranking the cuts are read off is untouched by the budget.
    assert np.array_equal(narrow.calibrated_test_probability, run.calibrated_test_probability)
    # And a budget that cannot be ordered is refused instead of published.
    with pytest.raises(train_synthetic.TrainingError):
        train_synthetic.derive_thresholds(
            np.asarray(run.calibrated_test_probability, dtype=float),
            np.asarray(run.calibration_label, dtype=int),
            capacity_medium=0.02,
            capacity_high=0.10,
        )


def test_the_exported_parameters_produce_the_calibrated_probability(run, panel):
    """The calibration is folded into `intercept`/`coef`: the scorer's output IS the score.

    The format has no field for a post-hoc map (`ARTIFACT_KEYS` is the Go reader's whole
    vocabulary), so a calibrator that could not be folded into the parameters would leave
    the exporter with thresholds its own scorer could not reproduce.
    """
    document = model_contract.load_artifact(run.out_dir / "artifact.json")
    assert document["kind"] == model_contract.KIND_LOGISTIC
    rows, features = panel_rows(panel)
    _train, test = train_synthetic.season_split(rows)
    matrix = np.asarray([[row.features[name] for name in features] for row in test], dtype=float)
    filled = np.where(np.isnan(matrix), np.asarray(document["impute"]), matrix)
    standardized = (filled - np.asarray(document["center"])) / np.asarray(document["scale"])
    log_odds = document["intercept"] + standardized @ np.asarray(document["coef"])
    probability = 1.0 / (1.0 + np.exp(-log_odds))
    assert probability == pytest.approx(
        np.asarray(run.calibrated_test_probability, dtype=float), abs=1e-12
    )


def test_a_model_the_map_cannot_be_folded_into_is_refused(run):
    """A forest cannot absorb an affine map in the log-odds, so it is refused, not shipped.

    Exporting it would put `thresholds` in the artifact on the calibrated scale while its
    trees return the uncalibrated one: a document whose cuts its own scorer cannot reach.
    The refusal is a `TrainingError` naming the reason, not an `AttributeError` from
    reaching for an `intercept_` a forest does not have.
    """
    forest = next(model for model in run.models if model.kind == model_contract.KIND_FOREST)
    with pytest.raises(train_synthetic.TrainingError, match="log-odds"):
        train_synthetic.build_artifact(
            winner=forest,
            features=run.features,
            preprocessing=run.preprocessing,
            bounds=run.bounds,
            evaluation=run.calibrated_evaluation,
            uncalibrated_evaluation=run.uncalibrated_evaluation,
            calibration=run.calibration,
            thresholds=run.thresholds,
            reliability=run.reliability,
            baseline=run.baselines[0],
            comparison=run.comparison,
            split=run.split,
            selection=run.selection,
            seed=run.seed,
            source_command=run.source_command,
            data_hash=run.data_hash,
            trained_at=TRAINED_AT,
            panel_counts=run.panel_counts,
            missing_feature_cells=run.missing_feature_cells,
        )


# ---------------------------------------------------------------------------
# The documentation S4 requires
# ---------------------------------------------------------------------------


def test_the_committed_report_states_the_limit_and_the_prohibition():
    text = committed_report().lower()
    for statement in (
        "seed",
        "climatology",
        "measures the generator",
        "no lag",
        "must not be registered",
        "must not be activated",
        "odd/tasks/v1-produccion.md",
        "no criterion",
    ):
        assert statement in text, statement


def test_the_committed_report_shows_the_calibration_the_bands_and_the_cuts():
    report = committed_report()
    text = report.lower()
    for statement in (
        "calibration",
        "platt",
        "validation window",
        "capacity",
        "reliability",
        f"{train_synthetic.MEAN_TOLERANCE:.4f}",
        f"{train_synthetic.DEFAULT_CAPACITY_HIGH:.0%}",
        f"{train_synthetic.DEFAULT_CAPACITY_MEDIUM:.0%}",
    ):
        assert statement in text, statement
