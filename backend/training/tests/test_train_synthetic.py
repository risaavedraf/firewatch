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


# ---------------------------------------------------------------------------
# The documentation S4 requires
# ---------------------------------------------------------------------------


def test_the_committed_report_states_the_limit_and_the_prohibition():
    report = (REPO_ROOT / "backend" / "training" / "REPORT-synthetic.md").read_text(
        encoding="utf-8"
    )
    text = report.lower()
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
