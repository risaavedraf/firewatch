package migrations

import (
	"encoding/json"
	"errors"
	"io/fs"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"testing"

	"firewatch.local/risk/internal/classify"
)

// quotedSHA256 matches a single-quoted lowercase sha256 literal in SQL.
var quotedSHA256 = regexp.MustCompile(`'([0-9a-f]{64})'`)

// siblingVersionClaim matches one entry of another service's All() list, which
// is how a sibling registers the version it records in the shared ledger.
var siblingVersionClaim = regexp.MustCompile(`\{Version: (\d+),`)

// syntheticMetricsDelimiter opens and closes the dollar-quoted jsonb literal
// 022 records the synthetic artifact's declaration in. Dollar quoting is what
// lets that text be copied byte for byte: the declaration contains apostrophes
// ("the contract's own") and "--", which single quoting would have to escape
// and would therefore no longer be the artifact's own text.
const syntheticMetricsDelimiter = "$metrics$"

// syntheticMetricsLiteral returns the exact text between the delimiters, so a
// test can read the stored JSON instead of pattern-matching the whole statement.
func syntheticMetricsLiteral(t *testing.T, sql string) string {
	t.Helper()
	if got := strings.Count(sql, syntheticMetricsDelimiter); got != 2 {
		t.Fatalf("022_synthetic_demonstration_artifact.sql carries %d %q delimiters, want exactly 2", got, syntheticMetricsDelimiter)
	}
	start := strings.Index(sql, syntheticMetricsDelimiter) + len(syntheticMetricsDelimiter)
	end := strings.LastIndex(sql, syntheticMetricsDelimiter)
	if end <= start {
		t.Fatalf("022_synthetic_demonstration_artifact.sql has an empty declaration between its %q delimiters", syntheticMetricsDelimiter)
	}
	return sql[start:end]
}

// migrationFor returns the migration with the given version, failing the test
// when it is absent.
func migrationFor(t *testing.T, version int) Migration {
	t.Helper()
	for _, migration := range All() {
		if migration.Version == version {
			return migration
		}
	}
	t.Fatalf("no migration with version %d", version)
	return Migration{}
}

// TestMigrationsAreOrderedByUniqueVersion guards the list's shape. Versions must
// start at 1 and increase strictly, but NOT contiguously: this service shares the
// database's schema_migrations ledger with the prevention service, which owns
// versions 9, 11, 14, 15 and 16 (009_preventive_actions.sql,
// 011_preventive_evidence.sql, 014_action_assignee.sql,
// 015_field_observations.sql and 016_observation_adoption.sql). A version is therefore reserved against the
// integrated tree, not against this module alone; a decrease or a duplicate would
// still make a migration run out of order or skip in silence.
func TestMigrationsAreOrderedByUniqueVersion(t *testing.T) {
	all := All()
	if len(all) == 0 {
		t.Fatal("All() returned no migrations")
	}
	for index, migration := range all {
		if migration.Version < 1 {
			t.Fatalf("migration at index %d has version %d; versions start at 1", index, migration.Version)
		}
		if index == 0 && migration.Version != 1 {
			t.Fatalf("the first migration has version %d, want 1", migration.Version)
		}
		if index > 0 && migration.Version <= all[index-1].Version {
			t.Fatalf("migration at index %d has version %d after %d; versions must increase strictly with no duplicates", index, migration.Version, all[index-1].Version)
		}
		if migration.Name == "" {
			t.Errorf("migration %d has an empty Name; a failure must be attributable", migration.Version)
		}
		if strings.TrimSpace(migration.SQL) == "" {
			t.Errorf("migration %d (%s) has empty SQL", migration.Version, migration.Name)
		}
	}
}

// TestVersionsDoNotCollideWithPrevention guards the invariant neither module can
// check alone: migration versions are keyed into the same schema_migrations table
// of the database both services own, and the ledger records a version, never a
// filename or a sender. A version claimed by both services makes whichever
// migrator runs second skip its own migration in silence, which appears at
// runtime as a missing table, not as an error. The sibling's registration is read
// from source because the two services are separate modules with no shared
// package; the integrated tree is what reserves a version.
func TestVersionsDoNotCollideWithPrevention(t *testing.T) {
	registry := filepath.Join("..", "..", "prevention", "migrations", "embed.go")
	raw, err := os.ReadFile(registry)
	if err != nil {
		// The two services are separate modules and CI can build one alone, so the
		// sibling module can be absent from the checkout; the guard then protects the
		// integrated tree only, which is the declared limit in
		// backend/docs/migration-ledger.md. A missing file that is not a module
		// boundary stays a failure.
		if errors.Is(err, fs.ErrNotExist) {
			t.Logf("guard skipped: %s was not found in this tree", registry)
			t.Skipf("prevention's migration registry is not in this tree (%s); the integrated-tree run enforces this guard", registry)
		}
		t.Fatalf("read prevention's migration registry %s: %v", registry, err)
	}
	sibling := map[int]bool{}
	for _, match := range siblingVersionClaim.FindAllStringSubmatch(string(raw), -1) {
		version, err := strconv.Atoi(match[1])
		if err != nil {
			t.Fatalf("prevention's registry has an unparsable version %q: %v", match[1], err)
		}
		sibling[version] = true
	}
	if len(sibling) == 0 {
		t.Fatal("no migration versions parsed from prevention's registry; the guard would pass vacuously")
	}
	for _, migration := range All() {
		if sibling[migration.Version] {
			t.Errorf("version %d (%s) is also claimed by prevention's migrations; both record into the shared schema_migrations ledger, so the migrator that runs second would skip its own migration in silence", migration.Version, migration.Name)
		}
	}
}

func TestInitialMigrationIsNeverRewritten(t *testing.T) {
	// 001_initial.sql is frozen. Version 1 is already recorded in
	// schema_migrations on every existing database, so an edit to that file would
	// never run again and would be silently ineffective.
	sql := migrationFor(t, 1).SQL
	for _, fragment := range []string{
		"model_version = 'demo-fixture-v1'",
		"CHECK (demo)",
		"CHECK (zone_id = 'valparaiso-demo')",
	} {
		if !strings.Contains(sql, fragment) {
			t.Errorf("001_initial.sql does not contain %q; that file is frozen and must not be rewritten", fragment)
		}
	}
}

func TestModelsMigrationIsGuardedAndIdempotent(t *testing.T) {
	// Every statement is guarded so that applying the file twice is a no-op, and
	// schema migrations here never destroy data.
	sql := migrationFor(t, 2).SQL
	for _, fragment := range []string{
		"DROP CONSTRAINT IF EXISTS batches_model_version_check",
		"DROP CONSTRAINT IF EXISTS batches_demo_check",
		"CREATE TABLE IF NOT EXISTS models",
		"ADD COLUMN IF NOT EXISTS risk_level",
		"ON CONFLICT (version) DO NOTHING",
		"FOREIGN KEY (model_version) REFERENCES models(version)",
		"GRANT SELECT ON models TO risk_app",
	} {
		if !strings.Contains(sql, fragment) {
			t.Errorf("002_models.sql does not contain %q", fragment)
		}
	}
	for _, forbidden := range []string{"DROP TABLE", "TRUNCATE", "DELETE FROM"} {
		if strings.Contains(sql, forbidden) {
			t.Errorf("002_models.sql contains %q; schema migrations here never destroy data", forbidden)
		}
	}
}

func TestModelsMigrationCarriesTheFrozenParamsHash(t *testing.T) {
	// Second half of the golden guard: the migration records the fingerprint of
	// academic-rule-v1's effective parameters, so a behaviour change cannot be
	// shipped while the recorded version keeps its old identity.
	//
	// The literal is extracted and counted rather than merely searched for, so
	// mentioning the hash in a comment cannot satisfy this test while the value
	// actually stored falls behind.
	sql := migrationFor(t, 2).SQL
	recorded := quotedSHA256.FindAllStringSubmatch(sql, -1)
	if len(recorded) != 1 {
		t.Fatalf("002_models.sql records %d quoted sha256 literals, want exactly 1", len(recorded))
	}
	if got := recorded[0][1]; got != classify.AcademicRuleV1ParamsHash {
		t.Errorf("002_models.sql records params hash %q, want the frozen %q", got, classify.AcademicRuleV1ParamsHash)
	}
}

func TestPolicyRefMigrationIsGuardedAndIdempotent(t *testing.T) {
	// The column and its constraint are added so that re-applying the file is a
	// no-op: the column is created IF NOT EXISTS and the constraint is dropped
	// before it is added. schema migrations here never destroy data.
	sql := migrationFor(t, 3).SQL
	for _, fragment := range []string{
		"ADD COLUMN IF NOT EXISTS policy_ref",
		"DROP CONSTRAINT IF EXISTS batches_policy_ref_check",
		"ADD CONSTRAINT batches_policy_ref_check",
	} {
		if !strings.Contains(sql, fragment) {
			t.Errorf("003_policy_ref.sql does not contain %q", fragment)
		}
	}
	for _, forbidden := range []string{"DROP TABLE", "TRUNCATE", "DELETE FROM", "UPDATE "} {
		if strings.Contains(sql, forbidden) {
			t.Errorf("003_policy_ref.sql contains %q; schema migrations here never destroy data", forbidden)
		}
	}
}

func TestZonesMigrationIsGuardedAndIdempotent(t *testing.T) {
	// The zones table, its spatial index and the legacy demo row are the only
	// things this file may create; the 38 communes come from the embedded asset
	// in the seed step, so no CUT or geometry is duplicated in SQL. Every
	// statement is guarded so that applying the file twice is a no-op.
	migration := migrationFor(t, 4)
	if migration.Name != "zones" {
		t.Errorf("migration 4 is named %q, want %q", migration.Name, "zones")
	}
	sql := migration.SQL
	for _, fragment := range []string{
		"CREATE TABLE IF NOT EXISTS zones",
		"geometry geometry(Geometry,4326)",
		"CHECK (kind IN ('comuna','demo'))",
		"CREATE INDEX IF NOT EXISTS zones_geometry ON zones USING gist(geometry)",
		"ON CONFLICT (code) DO NOTHING",
		"GRANT SELECT ON zones TO risk_app",
	} {
		if !strings.Contains(sql, fragment) {
			t.Errorf("004_zones.sql does not contain %q", fragment)
		}
	}
	for _, forbidden := range []string{"DROP TABLE", "TRUNCATE", "DELETE FROM", "UPDATE "} {
		if strings.Contains(sql, forbidden) {
			t.Errorf("004_zones.sql contains %q; schema migrations here never destroy data", forbidden)
		}
	}
}

func TestZoneReferenceMigrationIsGuardedAndIdempotent(t *testing.T) {
	// 005 replaces the frozen CHECK (zone_id = 'valparaiso-demo') with a foreign
	// key into the zones catalogue. Version 5 must exist, both the old CHECK and
	// any prior foreign key are dropped before the foreign key is (re)added so
	// that applying the file twice is a no-op, and nothing here destroys data.
	migration := migrationFor(t, 5)
	if migration.Name != "zone_reference" {
		t.Errorf("migration 5 is named %q, want %q", migration.Name, "zone_reference")
	}
	sql := migration.SQL
	for _, fragment := range []string{
		"ALTER TABLE batches DROP CONSTRAINT IF EXISTS batches_zone_id_check",
		"ALTER TABLE batches DROP CONSTRAINT IF EXISTS batches_zone_id_fkey",
		"ADD CONSTRAINT batches_zone_id_fkey FOREIGN KEY (zone_id) REFERENCES zones(code)",
	} {
		if !strings.Contains(sql, fragment) {
			t.Errorf("005_zone_reference.sql does not contain %q", fragment)
		}
	}
	for _, forbidden := range []string{"DROP TABLE", "TRUNCATE", "DELETE FROM", "UPDATE "} {
		if strings.Contains(sql, forbidden) {
			t.Errorf("005_zone_reference.sql contains %q; schema migrations here never destroy data", forbidden)
		}
	}
}

func TestSyntheticEvaluationMigrationIsGuardedAndIdempotent(t *testing.T) {
	// 007 adds the nullable scenario metadata to batches. Both columns are added
	// IF NOT EXISTS and the pairing constraint is dropped before it is added, so
	// applying the file twice is a no-op, and nothing here destroys or backfills
	// historical data: a legacy row keeps NULL metadata.
	migration := migrationFor(t, 7)
	if migration.Name != "synthetic_evaluation" {
		t.Errorf("migration 7 is named %q, want %q", migration.Name, "synthetic_evaluation")
	}
	sql := migration.SQL
	for _, fragment := range []string{
		"ADD COLUMN IF NOT EXISTS scenario_id",
		"ADD COLUMN IF NOT EXISTS evaluated_at",
		"DROP CONSTRAINT IF EXISTS batches_synthetic_metadata_check",
		"ADD CONSTRAINT batches_synthetic_metadata_check",
	} {
		if !strings.Contains(sql, fragment) {
			t.Errorf("007_synthetic_evaluation.sql does not contain %q", fragment)
		}
	}
	for _, forbidden := range []string{"DROP TABLE", "TRUNCATE", "DELETE FROM", "UPDATE "} {
		if strings.Contains(sql, forbidden) {
			t.Errorf("007_synthetic_evaluation.sql contains %q; schema migrations here never destroy data", forbidden)
		}
	}
}

// TestFirewatchRuleV2MigrationIsGuardedAndIdempotent protects T5's registry row:
// the second deterministic rule version is registered with the frozen fingerprint
// it actually reports, stays inactive so it does not replace academic-rule-v1 by
// default, and the statement is guarded so re-applying the file is a no-op.
func TestFirewatchRuleV2MigrationIsGuardedAndIdempotent(t *testing.T) {
	migration := migrationFor(t, 8)
	if migration.Name != "firewatch_rule_v2" {
		t.Errorf("migration 8 is named %q, want %q", migration.Name, "firewatch_rule_v2")
	}
	sql := migration.SQL
	for _, fragment := range []string{
		"'firewatch-rule-v2'",
		"ON CONFLICT (version) DO NOTHING",
		"'59259c4c0c470e5a0d512fe09f6c748c38fd29f9bc5d760d49754555c66e699b'",
	} {
		if !strings.Contains(sql, fragment) {
			t.Errorf("008_firewatch_rule_v2.sql does not contain %q", fragment)
		}
	}
	recorded := quotedSHA256.FindAllStringSubmatch(sql, -1)
	if len(recorded) != 1 {
		t.Fatalf("008_firewatch_rule_v2.sql records %d quoted sha256 literals, want exactly 1", len(recorded))
	}
	if got := recorded[0][1]; got != classify.FirewatchRuleV2ParamsHash {
		t.Errorf("008_firewatch_rule_v2.sql records params hash %q, want the frozen %q", got, classify.FirewatchRuleV2ParamsHash)
	}
	for _, forbidden := range []string{"DROP TABLE", "TRUNCATE", "DELETE FROM", "UPDATE "} {
		if strings.Contains(sql, forbidden) {
			t.Errorf("008_firewatch_rule_v2.sql contains %q; schema migrations here never destroy data", forbidden)
		}
	}
}

func TestModelsIntegrityMigrationIsGuardedAndIdempotent(t *testing.T) {
	// 006 states the registry's structural invariants in the schema: a placeholder
	// can never be active, and at most one model may be active. The constraint is
	// dropped before it is added and the index is created IF NOT EXISTS, so
	// applying the file twice is a no-op, and nothing here destroys data.
	migration := migrationFor(t, 6)
	if migration.Name != "models_integrity" {
		t.Errorf("migration 6 is named %q, want %q", migration.Name, "models_integrity")
	}
	sql := migration.SQL
	for _, fragment := range []string{
		"DROP CONSTRAINT IF EXISTS models_placeholder_not_active_check",
		"ADD CONSTRAINT models_placeholder_not_active_check",
		"CHECK (kind <> 'placeholder' OR active = false)",
		"CREATE UNIQUE INDEX IF NOT EXISTS models_single_active ON models(active) WHERE active",
	} {
		if !strings.Contains(sql, fragment) {
			t.Errorf("006_models_integrity.sql does not contain %q", fragment)
		}
	}
	for _, forbidden := range []string{"DROP TABLE", "TRUNCATE", "DELETE FROM", "UPDATE "} {
		if strings.Contains(sql, forbidden) {
			t.Errorf("006_models_integrity.sql contains %q; schema migrations here never destroy data", forbidden)
		}
	}
}

// TestMLFixtureV1MigrationRecordsTheFrozenParamsHash protects T8's registry row:
// the fixture-backed model version exists before MODEL_ID can select it, it stays
// inactive so it replaces nothing, its kind says it is a fixture rather than a
// rule or a placeholder, and its params_hash is the fingerprint of the artifact
// description in classify.MLFixtureV1Params - pinned here rather than trusted, so
// describing a different artifact breaks the build instead of silently
// redefining what a stored level came from.
func TestMLFixtureV1MigrationRecordsTheFrozenParamsHash(t *testing.T) {
	migration := migrationFor(t, 13)
	if migration.Name != "ml_fixture_v1" {
		t.Errorf("migration 13 is named %q, want %q", migration.Name, "ml_fixture_v1")
	}
	sql := migration.SQL
	for _, fragment := range []string{
		"'" + classify.MLFixtureV1ID + "'",
		"'fixture'",
		"ON CONFLICT (version) DO NOTHING",
		`"trained": false`,
		"NULL::timestamptz",
		"false)",
	} {
		if !strings.Contains(sql, fragment) {
			t.Errorf("013_ml_fixture_v1.sql does not contain %q", fragment)
		}
	}
	// The trained version must not be seeded: it can only reach the registry
	// together with the artifact that produced it, and only an explicit
	// activation may put it in front of the publication path.
	if strings.Contains(sql, "'ml-v1'") {
		t.Error("013_ml_fixture_v1.sql seeds ml-v1; the trained version may only be registered with its trained artifact")
	}
	recorded := quotedSHA256.FindAllStringSubmatch(sql, -1)
	if len(recorded) != 1 {
		t.Fatalf("013_ml_fixture_v1.sql records %d quoted sha256 literals, want exactly 1", len(recorded))
	}
	if got := recorded[0][1]; got != classify.MLFixtureV1ParamsHash {
		t.Errorf("013_ml_fixture_v1.sql records params hash %q, want the frozen %q", got, classify.MLFixtureV1ParamsHash)
	}
	for _, forbidden := range []string{"DROP TABLE", "TRUNCATE", "DELETE FROM", "UPDATE "} {
		if strings.Contains(sql, forbidden) {
			t.Errorf("013_ml_fixture_v1.sql contains %q; schema migrations here never destroy data", forbidden)
		}
	}
}

// TestReadingsMigrationIsGuardedAndIdempotent protects the history the model's
// aggregates are computed from. The table has to exist before the publication
// path can record a reading; its identity is what makes re-ingestion idempotent,
// the window index is the shape the aggregate read uses, and every statement is
// guarded so applying the file twice is a no-op.
func TestReadingsMigrationIsGuardedAndIdempotent(t *testing.T) {
	migration := migrationFor(t, 12)
	if migration.Name != "readings" {
		t.Errorf("migration 12 is named %q, want %q", migration.Name, "readings")
	}
	sql := migration.SQL
	for _, fragment := range []string{
		"CREATE TABLE IF NOT EXISTS readings",
		"CONSTRAINT readings_identity UNIQUE (zone_id, variable, observed_at)",
		"CREATE INDEX IF NOT EXISTS readings_variable_window ON readings(zone_id, variable, observed_at DESC)",
		"GRANT SELECT, INSERT ON readings TO risk_app",
	} {
		if !strings.Contains(sql, fragment) {
			t.Errorf("012_readings.sql does not contain %q", fragment)
		}
	}
	// The history is append-only: no grant may let the application rewrite or
	// delete a reading, because a stored aggregate has to stay reproducible from
	// what the source actually said.
	if strings.Contains(sql, "GRANT SELECT, INSERT, UPDATE") || strings.Contains(sql, "GRANT DELETE") {
		t.Error("012_readings.sql grants a write privilege beyond appending; the readings history is append-only")
	}
	// A foreign key to zones would make storage depend on the catalogue catching
	// up, discarding history that cannot be re-fetched. The decision is deliberate
	// and is recorded in the file's own comment.
	if strings.Contains(sql, "REFERENCES zones") {
		t.Error("012_readings.sql references zones; a reading must not be refused because the catalogue lags")
	}
	for _, forbidden := range []string{"DROP TABLE", "TRUNCATE", "DELETE FROM", "UPDATE "} {
		if strings.Contains(sql, forbidden) {
			t.Errorf("012_readings.sql contains %q; schema migrations here never destroy data", forbidden)
		}
	}
}

// TestSourceQualityReviewsMigrationIsGuardedAndIdempotent protects V1-P-05's
// write resource: one append-only table, its CHECK constraints stating the closed
// decision vocabulary and the 500 character note bound in the schema, the monotonic
// sequence that orders reviews recorded in the same instant, the latest index the
// read uses, and the append-only grant. Every statement is guarded so
// applying the file twice is a no-op, and nothing here destroys data.
func TestSourceQualityReviewsMigrationIsGuardedAndIdempotent(t *testing.T) {
	migration := migrationFor(t, 21)
	if migration.Name != "source_quality_reviews" {
		t.Errorf("migration 21 is named %q, want %q", migration.Name, "source_quality_reviews")
	}
	sql := migration.SQL
	for _, fragment := range []string{
		"CREATE TABLE IF NOT EXISTS source_quality_reviews",
		"CHECK (decision IN ('incorporated','acknowledged'))",
		"CHECK (char_length(note) <= 500)",
		"CREATE INDEX IF NOT EXISTS source_quality_reviews_latest",
		"GRANT SELECT, INSERT ON source_quality_reviews TO risk_app",
	} {
		if !strings.Contains(sql, fragment) {
			t.Errorf("021_source_quality_reviews.sql does not contain %q", fragment)
		}
	}
	// The column definitions are aligned for reading, so these checks collapse runs of
	// whitespace instead of pinning the alignment: what matters is that the monotonic
	// column exists, that the index orders by it, and that the role that appends may
	// draw the sequence its default reads.
	compact := strings.Join(strings.Fields(sql), " ")
	for _, fragment := range []string{
		"review_seq bigserial NOT NULL",
		"source_quality_reviews(source_id, reviewed_at DESC, review_seq DESC)",
		"GRANT USAGE, SELECT ON SEQUENCE source_quality_reviews_review_seq_seq TO risk_app",
	} {
		if !strings.Contains(compact, fragment) {
			t.Errorf("021_source_quality_reviews.sql does not contain %q", fragment)
		}
	}
	// The identifier is a random uuid and must not decide the append order.
	if strings.Contains(compact, "reviewed_at DESC, id DESC") {
		t.Error("021_source_quality_reviews.sql orders the latest index by the random identifier; the monotonic sequence is the tie-break")
	}
	// The trace is append-only in both directions: no rewrite of a stored decision
	// and no removal of a stored row.
	if strings.Contains(sql, "GRANT SELECT, INSERT, UPDATE") || strings.Contains(sql, "GRANT DELETE") {
		t.Error("021_source_quality_reviews.sql grants a write privilege beyond appending; the review trace is append-only")
	}
	for _, forbidden := range []string{"DROP TABLE", "TRUNCATE", "DELETE FROM", "UPDATE "} {
		if strings.Contains(sql, forbidden) {
			t.Errorf("021_source_quality_reviews.sql contains %q; schema migrations here never destroy data", forbidden)
		}
	}
}

// TestSyntheticProvenanceRehearsalV1MigrationIsGuardedAndIdempotent protects the
// registry row the synthetic front cannot start without: startup refuses a
// selected version with no models row (classify.VerifyRegisteredModel) and
// batches.model_version is a foreign key into the registry, so without this row
// the version can never be served and no level can be stored under it.
//
// The row is one INSERT of one version, it stays inactive so the seeded active
// rule is not displaced (006's partial unique index admits one active row), its
// approved_at is null because no official source approved a demonstration, and
// the statement is ON CONFLICT (version) DO NOTHING so applying the file twice is
// a no-op.
//
// kind is 'trained', which is the value the contract knows and the value the
// running classifier reports (classify.InferenceClassifier.Kind() returns
// KindTrained): the artifact was fitted by a training run on a generated panel,
// it is executed by the inference service from its own parameters, and a stored
// level must not name a kind the classifier that produced it contradicts. The
// assertion below deliberately rejects 'fixture' here: that value is used by
// ml-fixture-v1 but is absent from the OpenAPI enum [rule, trained,
// placeholder], and inventing a fourth value in a new row is exactly what this
// migration must not do.
func TestSyntheticProvenanceRehearsalV1MigrationIsGuardedAndIdempotent(t *testing.T) {
	migration := migrationFor(t, 22)
	if migration.Name != "synthetic_demonstration_artifact" {
		t.Errorf("migration 22 is named %q, want %q", migration.Name, "synthetic_demonstration_artifact")
	}
	sql := migration.SQL
	for _, fragment := range []string{
		"INSERT INTO models (version, kind, params_hash, approved_at, metrics, active)",
		"'" + classify.SyntheticProvenanceRehearsalV1ID + "'",
		"'trained'",
		"NULL::timestamptz",
		syntheticMetricsDelimiter + "::jsonb, false)",
		"ON CONFLICT (version) DO NOTHING",
	} {
		if !strings.Contains(sql, fragment) {
			t.Errorf("022_synthetic_demonstration_artifact.sql does not contain %q", fragment)
		}
	}
	// Exactly one row, and nothing active: the migration registers a version, it
	// does not decide which classifier runs. Activation is a separate
	// administrator step (POST /v1/models/{version}/activate).
	if got := strings.Count(sql, "INSERT INTO models"); got != 1 {
		t.Errorf("022_synthetic_demonstration_artifact.sql holds %d model inserts, want exactly 1", got)
	}
	if strings.Contains(sql, ", true)") {
		t.Error("022_synthetic_demonstration_artifact.sql seeds an active row; activation is a separate administrator step, and 006's partial unique index admits only one active model")
	}
	// The row's own kind is pinned in the tuple, so a comment discussing the
	// rejected value cannot satisfy or trip this check: what matters is the value
	// stored for this version, which must be 'trained' and never 'fixture'.
	if !strings.Contains(sql, "'"+classify.SyntheticProvenanceRehearsalV1ID+"', 'trained',") {
		t.Error("022_synthetic_demonstration_artifact.sql does not store this version with kind 'trained'; that is the value the contract's enum knows and the value classify.InferenceClassifier.Kind() reports")
	}
	if strings.Contains(sql, "'"+classify.SyntheticProvenanceRehearsalV1ID+"', 'fixture',") {
		t.Error("022_synthetic_demonstration_artifact.sql stores this version with kind 'fixture'; that value is outside the contract's [rule, trained, placeholder] enum and contradicts the trained kind the running classifier reports")
	}
	// The hash is extracted and counted rather than merely searched for, so
	// mentioning it in a comment cannot satisfy this test while the value stored
	// falls behind. Startup compares exactly this value
	// (classify.SyntheticProvenanceRehearsalV1ParamsHash) and refuses to run on a
	// mismatch.
	recorded := quotedSHA256.FindAllStringSubmatch(sql, -1)
	if len(recorded) != 1 {
		t.Fatalf("022_synthetic_demonstration_artifact.sql records %d quoted sha256 literals, want exactly 1", len(recorded))
	}
	if got := recorded[0][1]; got != classify.SyntheticProvenanceRehearsalV1ParamsHash {
		t.Errorf("022_synthetic_demonstration_artifact.sql records params hash %q, want the frozen %q", got, classify.SyntheticProvenanceRehearsalV1ParamsHash)
	}
	for _, forbidden := range []string{"DROP TABLE", "TRUNCATE", "DELETE FROM", "UPDATE "} {
		if strings.Contains(sql, forbidden) {
			t.Errorf("022_synthetic_demonstration_artifact.sql contains %q; schema migrations here never destroy data", forbidden)
		}
	}
}

// TestSyntheticProvenanceRehearsalV1MigrationCarriesTheDeclaration protects the
// half of the row a reader of GET /v1/models actually sees: the artifact's own
// declaration that it is a synthetic demonstration, that no number it produces
// was compared with an observed fire, and the conditions it may be served under.
//
// The long prose is anchored at both ends rather than paraphrased: a rewrite of
// its tail is as much a paraphrase as a rewrite of its head, and the point of the
// row is that the declaration arrives on the API surface unchanged. The bytes are
// compared against the artifact itself by
// TestSyntheticProvenanceRehearsalV1DeclarationEqualsTheArtefact where the
// artifact is mounted; this test holds without it.
func TestSyntheticProvenanceRehearsalV1MigrationCarriesTheDeclaration(t *testing.T) {
	sql := migrationFor(t, 22).SQL
	for _, fragment := range []string{
		`"provenance": "synthetic"`,
		`"synthetic": true`,
		`"must_not_be_registered": false`,
		`"must_not_be_activated": false`,
		`"servable_by_risk": true`,
		`"demonstration_only": true`,
		`"validated_against_observed_fires": false`,
		`"serving_conditions": "This artifact may be served ONLY as a synthetic demonstration: every value it was fitted on is invented from a seed,`,
		`a surface that cannot state that must not show the score."`,
		`"serving_conditions_reason": "The seven features are the contract's own, in its order and units, so ` + "`risk`" + ` can build this vector`,
		`why servable_by_risk=true holds only together with demonstration_only=true."`,
		`"is_not": "a measurement of the phenomenon and not a validation of it, demonstration or not.`,
		`no criterion of odd/tasks/v1-produccion.md is closed by this document."`,
	} {
		if !strings.Contains(sql, fragment) {
			t.Errorf("022_synthetic_demonstration_artifact.sql does not contain %q", fragment)
		}
	}
	// must_not_be_activated must be carried as JSON false, never true: the
	// registry's declaredNotActivatable (internal/repository/models.go) refuses
	// activation of a row that declares true, and this row has to remain
	// activatable by an administrator even though no migration activates it.
	if strings.Contains(sql, `"must_not_be_activated": true`) {
		t.Error("022_synthetic_demonstration_artifact.sql declares must_not_be_activated true; the artifact declares false and an administrator must be able to activate the row")
	}
}

// TestSyntheticProvenanceRehearsalV1DeclarationEqualsTheArtefact is the
// equivalence the row exists for: every member the migration stores must be the
// artifact's own member, byte for byte. A paraphrase, a rounded number or a
// dropped member breaks it, which is the intended response - the row claims to
// carry the artifact's declaration, so it has to be the artifact's declaration.
//
// The artifact is git-ignored (backend/training/.gitignore) and regenerated from a
// seed, so it can legitimately be absent from a checkout: CI sees no
// backend/training/out/ and this test skips there, the same declared limit as
// TestVersionsDoNotCollideWithPrevention. A local run against the artifact that
// produced the pinned params_hash is where the equivalence is actually checked.
func TestSyntheticProvenanceRehearsalV1DeclarationEqualsTheArtefact(t *testing.T) {
	path := filepath.Join("..", "..", "..", "training", "out", "synthetic-model", "artifact.json")
	raw, err := os.ReadFile(path)
	if err != nil {
		if errors.Is(err, fs.ErrNotExist) {
			t.Skipf("the artifact %s is not in this tree; a checkout without backend/training/out/ cannot compare against it", path)
		}
		t.Fatalf("read the artifact %s: %v", path, err)
	}
	var artifact struct {
		Metrics map[string]json.RawMessage `json:"metrics"`
	}
	if err := json.Unmarshal(raw, &artifact); err != nil {
		t.Fatalf("parse %s: %v", path, err)
	}
	if len(artifact.Metrics) == 0 {
		t.Fatalf("%s carries no metrics object; the comparison would pass vacuously", path)
	}
	var stored map[string]json.RawMessage
	if err := json.Unmarshal([]byte(syntheticMetricsLiteral(t, migrationFor(t, 22).SQL)), &stored); err != nil {
		t.Fatalf("022_synthetic_demonstration_artifact.sql stores metrics that are not a JSON object: %v", err)
	}
	// The declaration is the part the migration claims to copy. The artifact's
	// measurements (PR-AUC, Brier, thresholds) are deliberately not copied: they
	// belong to a git-ignored run that is regenerated from a seed, and the frozen
	// params_hash already carries the artifact's declared data hash.
	for _, key := range []string{
		"provenance", "synthetic", "must_not_be_registered", "must_not_be_activated",
		"servable_by_risk", "demonstration_only", "validated_against_observed_fires",
		"serving_conditions", "serving_conditions_reason", "is_not",
	} {
		if _, ok := stored[key]; !ok {
			t.Errorf("022_synthetic_demonstration_artifact.sql does not store the declaration member %q", key)
		}
	}
	for key, value := range stored {
		declared, ok := artifact.Metrics[key]
		if !ok {
			t.Errorf("022_synthetic_demonstration_artifact.sql stores %q, which the artifact's metrics do not declare", key)
			continue
		}
		if string(value) != string(declared) {
			t.Errorf("022_synthetic_demonstration_artifact.sql stores %q as %s, but the artifact declares %s; the declaration must be the artifact's own bytes", key, value, declared)
		}
	}
}

// TestSeededRegistryRowsSurviveTheSyntheticMigration protects what this row must
// not disturb. Registering a second servable version is only safe while the
// existing seeds keep the fingerprints and the lifecycle they already declare:
// academic-rule-v1 stays the one active row, ml-fixture-v1 stays inactive, and
// firewatch-rule-v2 keeps the fingerprint it was registered with, so a reader of
// the registry cannot be shown a version whose identity moved.
func TestSeededRegistryRowsSurviveTheSyntheticMigration(t *testing.T) {
	seeds := []struct {
		version int
		name    string
		id      string
		hash    string
	}{
		{version: 2, name: "models", id: classify.AcademicRuleV1ID, hash: classify.AcademicRuleV1ParamsHash},
		{version: 8, name: "firewatch_rule_v2", id: classify.FirewatchRuleV2ID, hash: classify.FirewatchRuleV2ParamsHash},
		{version: 13, name: "ml_fixture_v1", id: classify.MLFixtureV1ID, hash: classify.MLFixtureV1ParamsHash},
	}
	for _, seed := range seeds {
		migration := migrationFor(t, seed.version)
		if migration.Name != seed.name {
			t.Errorf("migration %d is named %q, want %q", seed.version, migration.Name, seed.name)
		}
		if !strings.Contains(migration.SQL, "'"+seed.id+"'") {
			t.Errorf("migration %d no longer registers %q", seed.version, seed.id)
		}
		recorded := quotedSHA256.FindAllStringSubmatch(migration.SQL, -1)
		if len(recorded) != 1 {
			t.Fatalf("migration %d records %d quoted sha256 literals, want exactly 1", seed.version, len(recorded))
		}
		if got := recorded[0][1]; got != seed.hash {
			t.Errorf("migration %d records params hash %q, want the frozen %q", seed.version, got, seed.hash)
		}
	}
	// The active seed is unchanged and still the only active row the migrations
	// write: 002's academic-rule-v1 is inserted active, 013's fixture and 022's
	// synthetic row are not.
	if !strings.Contains(migrationFor(t, 2).SQL, `"calibrated_against_observed_fires": false}'::jsonb, true)`) {
		t.Error("002_models.sql no longer registers academic-rule-v1 as the seeded active rule")
	}
	if !strings.Contains(migrationFor(t, 13).SQL, "::jsonb, false)") {
		t.Error("013_ml_fixture_v1.sql no longer registers ml-fixture-v1 as inactive")
	}
	// The synthetic migration is additive: it writes one row and rewrites nothing,
	// so it cannot deactivate a seeded rule or edit a stored declaration.
	sql := migrationFor(t, 22).SQL
	if !strings.Contains(sql, syntheticMetricsDelimiter+"::jsonb, false)") {
		t.Error("022_synthetic_demonstration_artifact.sql no longer registers its row as inactive")
	}
	for _, forbidden := range []string{"UPDATE ", "SET active = true", "ALTER TABLE"} {
		if strings.Contains(sql, forbidden) {
			t.Errorf("022_synthetic_demonstration_artifact.sql contains %q; the new row is additive and must not move another row's lifecycle", forbidden)
		}
	}
}
