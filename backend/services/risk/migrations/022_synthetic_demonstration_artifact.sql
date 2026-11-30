-- 022: register the synthetic demonstration artifact as a servable version.
--
-- Version 22 is the next free integer of the shared schema_migrations ledger, not
-- the next integer of this service's own list: prevention owns 9, 11, 14, 15 and
-- 16, and 21 was the highest claim in the integrated tree. The rule and the
-- determination are in backend/docs/migration-ledger.md.
--
-- Why this row exists. The risk service carries a classifier for
-- classify.SyntheticProvenanceRehearsalV1ID ("synthetic-provenance-rehearsal-v1")
-- that delegates scoring to the inference service executing
-- backend/training/out/synthetic-model/artifact.json. There is no registration
-- endpoint: rows reach this table through migrations only. Startup refuses a
-- selected version with no models row (classify.VerifyRegisteredModel) and
-- batches.model_version is a foreign key into this table, so without this row that
-- classifier can never be selected, can never publish, and no level can be stored
-- under it.
--
-- kind = 'trained', and the choice is deliberate. It is the value the contract
-- knows - the OpenAPI ModelVersion enum is [rule, trained, placeholder] - and it is
-- the value the running classifier reports: classify.InferenceClassifier.Kind()
-- returns KindTrained. A registry row that disagreed with the classifier stamping
-- levels under this version would make a stored level name a kind its own producer
-- contradicts. It is also how this row came to exist: the artifact was fitted by a
-- training run (backend/training/train_synthetic.py selected a candidate on a
-- validation window and refitted it on the training window), so it is neither a
-- hand-written parameter set like the rules nor a placeholder that never classified
-- anything.
--
-- kind = 'fixture' was NOT chosen. ml-fixture-v1 uses that value, but it is absent
-- from the contract's enum, and minting a fourth value in a new row would put a
-- kind on GET /v1/models that no client was told to expect. ml-fixture-v1's own
-- pre-existing value is left exactly as it is by this file.
--
-- 'trained' says nothing about whether the training data was real. That is what the
-- declaration below says, in the artifact's own words: the panel was invented from
-- a seed, and no number the model produces has been compared with an observed fire.
--
-- params_hash is exactly classify.SyntheticProvenanceRehearsalV1ParamsHash: the
-- fingerprint of the description of that artifact - format, kind, its own version
-- string, its declared data hash, its feature list in its declared order, its
-- mounted path and its two provenance answers. Startup compares the stored value
-- with the frozen one and refuses to run on a mismatch, which is the intended
-- response to a different artifact: a different artifact is a new version, never an
-- edit of this one.
--
-- active is false. The publication path already has an active version
-- (academic-rule-v1), and 006's partial unique index models_single_active admits
-- exactly one active row. Activation is a separate administrator decision
-- (POST /v1/models/{version}/activate); this migration registers the row and does
-- not put it in front of the publication path. The declaration below carries
-- must_not_be_activated = false, so the registry's own declaredNotActivatable check
-- does not refuse that step either - the row is activatable on purpose, and only
-- the operator's decision is missing.
--
-- approved_at stays null: no official source approved a demonstration.
--
-- metrics carries the artifact's own declaration members, copied byte for byte from
-- backend/training/out/synthetic-model/artifact.json - the contiguous provenance
-- block at the top of its "metrics" object: provenance, synthetic,
-- must_not_be_registered, must_not_be_activated, servable_by_risk,
-- demonstration_only, validated_against_observed_fires, serving_conditions,
-- serving_conditions_reason and is_not. They are copied rather than paraphrased so
-- that what reaches GET /v1/models - and every export, report and dashboard reading
-- it - is the artifact's declaration and not this migration's summary of it; a
-- summary here would silently become the served claim.
-- TestSyntheticProvenanceRehearsalV1DeclarationEqualsTheArtefact compares the stored
-- members with the artifact's own where the artifact is mounted.
--
-- The artifact's MEASUREMENTS (PR-AUC, Brier, thresholds, calibration, reliability,
-- comparison) are deliberately NOT copied. They belong to a run whose output is
-- git-ignored and regenerated from a declared seed
-- (backend/training/.gitignore), so a copy here would be a number this repository
-- cannot audit; the frozen params_hash already pins the artifact's declared data
-- hash, which is what makes a stored level attributable to one specific file.
--
-- The JSON literal is dollar-quoted with a named tag instead of single-quoted.
-- The declaration contains apostrophes and "--", which single quoting has to
-- escape; escaping them would change the bytes, and this block has to stay the
-- artifact's text. The one byte that differs from the file is the trailing comma
-- after the last member, which is dropped because the object ends here.
--
-- The statement is guarded so applying this file twice is a no-op, and nothing here
-- destroys, rewrites or backfills data.
INSERT INTO models (version, kind, params_hash, approved_at, metrics, active)
VALUES
    ('synthetic-provenance-rehearsal-v1', 'trained', '64edffc52d08d4e9e3df16c4b680935539cdd106103a41690a77d756ebde3a7b', NULL::timestamptz, $metrics${
    "provenance": "synthetic",
    "synthetic": true,
    "must_not_be_registered": false,
    "must_not_be_activated": false,
    "servable_by_risk": true,
    "demonstration_only": true,
    "validated_against_observed_fires": false,
    "serving_conditions": "This artifact may be served ONLY as a synthetic demonstration: every value it was fitted on is invented from a seed, no number it produces has been compared with an observed fire, and every surface that presents its output -- the API response, the dashboard, an export, a report -- must say so where the score is shown; a surface that cannot state that must not show the score.",
    "serving_conditions_reason": "The seven features are the contract's own, in its order and units, so `risk` can build this vector -- and what it must never do is present the result as a risk estimate: every value the model was fitted on is invented from a seed, and its probability has never been checked against observed fires. The label is no longer a restatement of the feature vector, so recovering the generator's arithmetic is not the objection; the objection is that no CONAF registry and no real meteorology stand behind a single number here. An invented panel licenses a demonstration of the pipeline, not a model of record -- which is why the condition is a flag and not a footnote, and why servable_by_risk=true holds only together with demonstration_only=true.",
    "is_not": "a measurement of the phenomenon and not a validation of it, demonstration or not. The label is synthetic as well: an unobserved ignition drawn from the season alone, combined with a spread the day's weather drives, so the feature vector no longer determines a comuna-day's label -- and the panel is still an invention. Nothing produced from it has been compared with an observed fire; real meteorology on the quiet days and the real CONAF registry are still missing, and no criterion of odd/tasks/v1-produccion.md is closed by this document."
}$metrics$::jsonb, false)
ON CONFLICT (version) DO NOTHING;
