"""Training on the synthetic panel: the split, the baseline, the artifact, determinism.

Every number here is evidence about the GENERATOR. Its label is an unobserved ignition
drawn from the season alone, OR'd with a spread the day's weather drives, so a model
fitted on this panel is allowed to be good -- and it is still measuring an invention, not
the phenomenon.

THE ARTIFACT IS SERVABLE, AND ONLY AS A DECLARED SYNTHETIC DEMONSTRATION. The declaration
travels with the parameters, in the artifact's own bytes: `provenance: synthetic`,
`synthetic: true`, `demonstration_only: true`, `validated_against_observed_fires: false`,
`must_not_be_registered: false`, `must_not_be_activated: false`, `servable_by_risk: true`
and the `serving_conditions` sentence every presenting surface has to repeat. The two
tests that carry that contract are
`test_the_artifact_is_servable_only_with_the_demonstration_condition` -- which fails if the
artifact ever becomes servable without the condition -- and
`test_the_artifact_never_claims_a_validation_it_does_not_have`, which fails if it starts
claiming a validation no observed fire supports. The limit the decision does not change is
asserted with them: nothing in this document stands on an observed fire.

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


def test_the_artifact_declares_its_synthetic_provenance_and_its_demonstration(run):
    document = model_contract.load_artifact(run.out_dir / "artifact.json")
    assert "synthetic" in document["version"]
    assert document["version"] == train_synthetic.ARTIFACT_VERSION
    metrics = document["metrics"]
    assert metrics["provenance"] == "synthetic"
    # The provenance alone is not the marker any more: the flags beside it say the artifact
    # IS served and under which condition, so a document that kept `synthetic` and dropped
    # them would pass every other assertion here.
    assert metrics["synthetic"] is True
    assert metrics["demonstration_only"] is True
    assert metrics["validated_against_observed_fires"] is False
    assert metrics["servable_by_risk"] is True
    # The two flags the Go service reads. `must_not_be_activated` is what
    # `declaredNotActivatable` refuses on, so a demonstration the registry can never
    # activate is a demonstration it can never serve; and a row that must not be registered
    # is a row that does not exist to be read by `ActiveModel` at all.
    assert metrics["must_not_be_activated"] is False
    assert metrics["must_not_be_registered"] is False
    assert metrics["seed"] == SEED
    # The command that regenerates the data, so the document is auditable without the
    # files it was fitted on -- which are git-ignored and never committed.
    assert "synthetic.py" in metrics["source"]["command"]
    assert document["data_hash"] == run.data_hash


def service_declaration_violations(marker: dict) -> list[str]:
    """What a marker must carry whenever it says the artifact may be served.

    Written once and applied twice: to the marker this run wrote, where it must find
    nothing, and to copies of that marker with one piece of the declaration removed, where
    it must find the missing piece. A check that cannot fail is not a check, and the point
    of the check is the rule this unit records -- the artifact may be served, and a
    `true` here without the demonstration condition beside it is precisely the defect.
    """
    violations: list[str] = []
    servable = (
        marker.get("servable_by_risk") is True
        or marker.get("must_not_be_activated") is False
        or marker.get("must_not_be_registered") is False
    )
    if not servable:
        return violations
    if marker.get("demonstration_only") is not True:
        violations.append("servable without demonstration_only")
    if marker.get("validated_against_observed_fires") is not False:
        violations.append("servable while claiming a validation against observed fires")
    conditions = marker.get("serving_conditions")
    if not isinstance(conditions, str) or not conditions.strip():
        violations.append("servable without serving_conditions")
        return violations
    text = conditions.lower()
    for phrase in (
        "only as a synthetic demonstration",
        "invented from a seed",
        "observed fire",
        "every surface",
        "must not show the score",
    ):
        if phrase not in text:
            violations.append(f"serving_conditions does not state {phrase!r}")
    return violations


def test_the_artifact_is_servable_only_with_the_demonstration_condition(run):
    """The condition of service is a flag, so a surface can read it and a test can hold it.

    A sentence can be softened by an edit that reads like a copy edit and nothing would
    notice; `demonstration_only` and `validated_against_observed_fires` are claims the same
    edit has to make in a form that fails here.
    """
    metrics = model_contract.load_artifact(run.out_dir / "artifact.json")["metrics"]
    assert metrics["servable_by_risk"] is True
    assert metrics["must_not_be_activated"] is False
    assert metrics["must_not_be_registered"] is False
    assert service_declaration_violations(metrics) == [], service_declaration_violations(metrics)
    # The same check, aimed at each way the declaration could be dropped while the artifact
    # keeps saying it may be served. Every one of these has to be caught.
    for broken in (
        {**metrics, "demonstration_only": False},
        {**metrics, "validated_against_observed_fires": True},
        {**metrics, "serving_conditions": ""},
        {key: value for key, value in metrics.items() if key != "serving_conditions"},
        {**metrics, "serving_conditions": "Synthetic data; use with care."},
    ):
        assert service_declaration_violations(broken), broken


def test_the_artifact_never_claims_a_validation_it_does_not_have(run):
    """The fact the decision does not change, in the artifact and in the prose beside it.

    The conclusion drawn from the provenance changed; the provenance did not. A reader of
    the artifact alone must still learn that no observed fire stands behind any number in
    it, and a regression that starts claiming a validation is refused by the same check.
    """
    document = model_contract.load_artifact(run.out_dir / "artifact.json")
    metrics = document["metrics"]
    assert metrics["validated_against_observed_fires"] is False
    assert metrics["provenance"] == "synthetic"
    assert "synthetic" in document["version"]
    # The reasons survive the change of conclusion: invented values, no CONAF registry, no
    # real meteorology, and not one number compared with an observed fire.
    reason = metrics["serving_conditions_reason"].lower()
    assert "observed fire" in reason
    assert "invented" in reason
    declared = metrics["is_not"].lower()
    assert "validat" in declared
    assert "observed fire" in declared
    for text in (metrics["serving_conditions"].lower(), reason, declared):
        for statement in ("same day", "no lag", "leak"):
            assert statement not in text, statement
    # A marker that flips the one boolean which records the absence of a validation is
    # caught, and the run's report cannot claim one either.
    assert service_declaration_violations({**metrics, "validated_against_observed_fires": True})
    report = run.report.lower()
    assert "not been validated against observed fires" in report
    assert "observed fire" in report


def test_the_run_writes_the_artifact_the_manifest_and_the_report(run):
    for name in ("artifact.json", "manifest.json", "REPORT-synthetic.md"):
        assert (run.out_dir / name).is_file(), name
    manifest = read_manifest(run.out_dir / "manifest.json")
    assert manifest["provenance"] == "synthetic"
    declared = manifest["artifact"]
    assert declared["demonstration_only"] is True
    assert declared["validated_against_observed_fires"] is False
    assert declared["servable_by_risk"] is True
    assert declared["must_not_be_activated"] is False
    assert declared["must_not_be_registered"] is False
    # One wording, two documents: the sidecar cannot soften the sentence the artifact says.
    assert declared["serving_conditions"] == run.artifact["metrics"]["serving_conditions"]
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
    the report, because the calibrator is fitted on one window (the training calendar, a
    full season cycle) and measured on another (the following season): the comparison is a
    band, and the band is stated before it is measured.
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
    # Pinned, not merely bounded: the band this run is judged against was declared before
    # it was measured, and a run that widens it to pass has changed the contract.
    assert tolerance == 0.02
    assert f"{tolerance:.4f}" in committed_report()


def test_the_label_parameters_were_not_tuned_to_meet_the_band():
    """The band is met by the calibration window, never by moving the label.

    A gap that closes because the generator started drawing more fires would be a tuned
    check wearing a measurement's clothes. Both peaks are pinned to what `synthetic.py`
    declares, so a future run cannot make this band pass by re-rolling the label.
    """
    params = synthetic.FireParameters()
    assert params.ignition_probability_peak == 0.03
    assert params.spread_probability_peak == 0.14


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


def test_the_calibrator_targets_the_season_from_out_of_fold_scores(run, panel):
    """Proved by construction, not by a comment.

    The map targets the season it is used on by reading the whole training calendar -- one
    July-to-June cycle on the full panel, here both the summer peak and the wet tail --
    rather than the later half of it, whose prevalence is the wet season's and undershot
    the measured season by more than `MEAN_TOLERANCE`. Every score in that window is out of
    fold: each block of civil days was scored by a model fitted on the other blocks, with
    preprocessing fitted there too, so the map never sees a row's own answer.

    Four facts, all recomputed here. The window is the training calendar and ends before
    the season it is measured on; the scores it was fitted on are reproducible from that
    window and are not the exported model's in-sample echoes; the map reproduces from them
    and nothing else; and a window that reaches the test season, or a row with no declared
    slot in it, is refused outright.
    """
    rows, features = panel_rows(panel)
    train, _test = train_synthetic.season_split(rows)
    window = run.calibration.window
    assert window.rows == len(train)
    assert window.positives == sum(row.fire_today for row in train)
    assert window.first_date == min(row.local_date for row in train)
    assert window.last_date == max(row.local_date for row in train)
    # Never the season it is measured on, whatever window it reads.
    assert window.last_date < run.split.test_first
    assert window.test_first_date == run.split.test_first
    labelled = tuple((feature.name, feature.unit) for feature in ARTIFACT.features)
    recomputed = train_synthetic.out_of_fold_probability(
        train, columns=features, labelled=labelled, kind=run.winner.kind
    )
    assert np.array_equal(recomputed, np.asarray(run.calibration_score))
    assert not np.array_equal(
        np.asarray(run.calibration_score), np.asarray(run.winner.train_probability)
    )
    rebuilt = train_synthetic.fit_calibrator(
        run.calibration_score, run.calibration_label, window=window
    )
    assert rebuilt.slope == run.calibration.slope
    assert rebuilt.intercept == run.calibration.intercept
    # A sentinel: the same fit, with the declared window reaching into the test season.
    leaked = replace(window, last_date=run.split.test_first)
    with pytest.raises(train_synthetic.TrainingError):
        train_synthetic.fit_calibrator(run.calibration_score, run.calibration_label, window=leaked)
    # A sentinel row: one more row than the window declares is a different population and
    # is refused instead of being fitted on.
    with pytest.raises(train_synthetic.TrainingError):
        train_synthetic.fit_calibrator(
            np.append(run.calibration_score, 0.99), run.calibration_label, window=window
        )


def test_the_out_of_fold_scorer_refuses_a_window_it_cannot_cut(panel):
    """One fold has nothing to hold out, and one civil day has no block to score."""
    rows, features = panel_rows(panel)
    train, _test = train_synthetic.season_split(rows)
    labelled = tuple((feature.name, feature.unit) for feature in ARTIFACT.features)
    with pytest.raises(train_synthetic.TrainingError):
        train_synthetic.out_of_fold_probability(
            train, columns=features, labelled=labelled, kind="logistic", folds=1
        )
    one_day = [row for row in train if row.local_date == train[0].local_date]
    with pytest.raises(train_synthetic.TrainingError):
        train_synthetic.out_of_fold_probability(
            one_day, columns=features, labelled=labelled, kind="logistic"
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


def test_the_committed_report_states_the_limit():
    """The committed report is the LAST run's text, and the run's own text is asserted below.

    The report is regenerated after this unit, so only the statements both the committed
    text and the text this module now generates can be pinned here: the seed, the
    climatology baseline, and the limit that no figure measures the phenomenon. The
    prohibition the committed text still states -- "must not be registered", "must not be
    activated" -- is the conclusion this unit replaced; pinning it would pin a claim the
    next regeneration removes, and the tests above assert what replaced it.
    """
    text = committed_report().lower()
    for statement in (
        "seed",
        "climatology",
        "measures the generator",
        "observed fire",
    ):
        assert statement in text, statement


def test_the_generated_report_states_the_limit_and_never_claims_a_label_leak(run):
    """The text this module writes says what the label is, and what it is not.

    The label is an unobserved ignition OR'd with a weather-driven spread, so "the label
    is the day's weather" is no longer true and must not survive in the prose; what does
    survive is the limit: invented values, and nothing checked against observed fires.
    """
    report = run.report.lower()
    for statement in (
        "ignition",
        "spread",
        "observed fire",
        "synthetic",
        "measures the generator",
        # The declaration reaches the prose, not only the artifact's flags: the condition
        # of service is what every presenting surface has to repeat.
        "synthetic demonstration",
        "every surface",
    ):
        assert statement in report, statement
    for statement in ("same day's weather", "label leakage", "leaks the label"):
        assert statement not in report, statement
    manifest = read_manifest(run.out_dir / "manifest.json")
    notes = " ".join(manifest["notes"]).lower()
    for statement in ("ignition", "observed fire", "synthetic demonstration", "every surface"):
        assert statement in notes, statement
    assert "same day's weather" not in notes


def test_the_source_manifest_note_says_what_the_label_now_is(source):
    """The sidecar travels with the data, so the retired claim must not survive in it.

    The label is an unobserved ignition OR'd with a weather-driven spread, so "the fire
    draw uses the same day's weather ... the label is not independent of the features"
    stopped being true when the ignition was drawn from the season alone. What does
    survive is the limit: the values are invented, and a score on them measures the
    generator, not the phenomenon.
    """
    notes = " ".join(read_manifest(source / "manifest.json")["notes"]).lower()
    for statement in ("ignition", "spread", "measures the generator"):
        assert statement in notes, statement
    for statement in (
        "same day's weather",
        "not independent of the features",
        "no forecast lag",
    ):
        assert statement not in notes, statement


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
