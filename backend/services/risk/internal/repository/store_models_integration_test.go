package repository

import (
	"context"
	"encoding/json"
	"errors"
	"os"
	"testing"
	"time"

	"github.com/google/uuid"
	"github.com/jackc/pgx/v5/pgxpool"
)

// TestActiveModelExposesTheExplicitlyActivatedVersion is the database half of the
// activation-decides-inference proof: the read the publication path now performs
// on every publication must return the row an activation moved, must mark it
// explicitly activated, and must follow a reversal. Before this unit nothing read
// this state at all, so the registry could say v2 while inference kept running v1.
//
// It needs the disposable migrated risk database the other integration tests use,
// so it skips without TEST_DATABASE_URL and runs in `make integration`.
func TestActiveModelExposesTheExplicitlyActivatedVersion(t *testing.T) {
	if testing.Short() || os.Getenv("TEST_DATABASE_URL") == "" {
		t.Skip("requires migrated disposable risk database")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()
	db, err := pgxpool.New(ctx, os.Getenv("TEST_DATABASE_URL"))
	if err != nil {
		t.Fatal(err)
	}
	defer db.Close()
	s := Store{DB: db}

	// Start from the read itself: it must return the same row the list route
	// presents as active, so "active" cannot mean two different things on two
	// surfaces. It must also be usable on a database where a previous run of this
	// test already wrote an activation record, so nothing here assumes the row is
	// still in its freshly seeded state.
	seeded, err := s.ActiveModel(ctx)
	if err != nil {
		t.Fatalf("ActiveModel on the registry: %v", err)
	}
	if !seeded.Active {
		t.Fatalf("ActiveModel returned %q with active=false", seeded.Version)
	}
	registry, err := s.ListModels(ctx)
	if err != nil {
		t.Fatalf("ListModels failed: %v", err)
	}
	listedActive := ""
	for _, model := range registry {
		if model.Active {
			listedActive = model.Version
		}
	}
	if listedActive != seeded.Version {
		t.Fatalf("ActiveModel returned %q while the registry lists %q as active", seeded.Version, listedActive)
	}
	if len(registry) == 0 {
		t.Skip("the registry is empty; this proof needs the seeded models")
	}
	var second string
	for _, model := range registry {
		if model.Kind != "placeholder" && model.Version != seeded.Version && second == "" {
			second = model.Version
		}
	}
	if second == "" {
		t.Skip("the registry has no second activatable version; this proof needs 008_firewatch_rule_v2 applied")
	}
	defer func() {
		if _, err := s.ActivateModel(context.Background(), seeded.Version); err != nil {
			t.Errorf("could not restore the previously active version %q: %v", seeded.Version, err)
		}
	}()

	// v1 (or whatever was seeded) -> v2 -> back: the read must follow the write and
	// must carry the activation record that makes the row authoritative.
	for _, step := range []struct{ version string }{
		{second},
		{seeded.Version},
	} {
		if _, err := s.ActivateModel(ctx, step.version); err != nil {
			t.Fatalf("ActivateModel(%q) failed: %v", step.version, err)
		}
		active, err := s.ActiveModel(ctx)
		if err != nil {
			t.Fatalf("ActiveModel after activating %q: %v", step.version, err)
		}
		if active.Version != step.version {
			t.Fatalf("after activating %q the active model read back as %q", step.version, active.Version)
		}
		if !active.ExplicitlyActivated() {
			t.Fatalf("the row activated by %q carries no activation record, so inference would keep the startup selection", step.version)
		}
	}
}

// TestActivateModelMovesTheSingleActiveVersionAndKeepsOneActive is the proof that
// could not be written with a fake repository: activation is a write path, and a
// fake cannot reproduce a missing privilege. Against a real migrated database an
// ungranted UPDATE on `models` makes ActivateModel fail and the API answers 503
// storage_unavailable, which is exactly how this defect escaped the unit suites.
//
// It needs the disposable migrated risk database the other integration tests use,
// so it skips without TEST_DATABASE_URL and runs in `make integration`.
func TestActivateModelMovesTheSingleActiveVersionAndKeepsOneActive(t *testing.T) {
	if testing.Short() || os.Getenv("TEST_DATABASE_URL") == "" {
		t.Skip("requires migrated disposable risk database")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()
	db, err := pgxpool.New(ctx, os.Getenv("TEST_DATABASE_URL"))
	if err != nil {
		t.Fatal(err)
	}
	defer db.Close()
	s := Store{DB: db}

	registry, err := s.ListModels(ctx)
	if err != nil {
		t.Fatalf("ListModels failed: %v", err)
	}
	if len(registry) == 0 {
		t.Skip("the registry is empty; this proof needs the seeded models")
	}
	// Pick the current active version and a second, non-placeholder one. A
	// placeholder is refused by the schema on purpose, so it is not a candidate.
	var current, target string
	for _, model := range registry {
		if model.Active {
			current = model.Version
		}
		if model.Kind != "placeholder" && !model.Active && target == "" {
			target = model.Version
		}
	}
	if target == "" {
		t.Skip("the registry has no second activatable version; this proof needs 008_firewatch_rule_v2 applied")
	}
	if current != "" && current != target {
		defer func() {
			if _, err := s.ActivateModel(context.Background(), current); err != nil {
				t.Errorf("could not restore the previously active version %q: %v", current, err)
			}
		}()
	}

	// The regression: before 010 this failed with `permission denied for table
	// models`, because the role was only ever granted SELECT.
	activated, err := s.ActivateModel(ctx, target)
	if err != nil {
		t.Fatalf("ActivateModel(%q) failed: %v; a permission error here means the UPDATE grant on models is missing", target, err)
	}
	if !activated.Active {
		t.Errorf("ActivateModel(%q) returned active=false", target)
	}
	if activated.ApprovedAt == nil {
		t.Errorf("ActivateModel(%q) recorded no approved_at", target)
	}
	firstApproval := activated.ApprovedAt

	after, err := s.ListModels(ctx)
	if err != nil {
		t.Fatalf("ListModels after activation failed: %v", err)
	}
	var active []string
	for _, model := range after {
		if model.Active {
			active = append(active, model.Version)
		}
	}
	if len(active) != 1 || active[0] != target {
		t.Fatalf("after activating %q the active set is %v, want exactly [%q]; the single-active invariant is part of the schema", target, active, target)
	}

	// Re-activating keeps the date the version was first approved.
	again, err := s.ActivateModel(ctx, target)
	if err != nil {
		t.Fatalf("re-activating %q failed: %v", target, err)
	}
	if again.ApprovedAt == nil || firstApproval == nil || !again.ApprovedAt.Equal(*firstApproval) {
		t.Errorf("re-activation rewrote approved_at (%v then %v); the first approval date is the one to keep", firstApproval, again.ApprovedAt)
	}
}

// The database-backed proofs below are the storage half of the activation guard.
// models_test.go proves the decision against a pgx.Tx double, and a double can only
// replay the test's own copy of the write: the activation UPDATE is
// `metrics || jsonb_build_object('activation', ...)`, which PostgreSQL merges when
// the stored metrics are an object but concatenates into an ARRAY when they are
// not. The double always produces an object, so only a real database can say what
// is stored. These tests read the columns back with SQL instead of inferring them
// from the returned struct.
//
// They skip exactly like the tests above: without TEST_DATABASE_URL there is no
// disposable migrated database, and a skip is not a pass. The suite connects as
// risk_app, which 002_models.sql grants SELECT and 010_models_activation_grant.sql
// grants UPDATE on models -- no INSERT and no DELETE -- so a uniquely named fixture
// row cannot be created and an inserted one could not be removed afterwards. Each
// test below therefore rewrites one seeded row the registry currently reports as
// inactive and restores the exact columns it read, which keeps the proof
// independent of the row another test left active and of the order the suite runs
// in.

// storedModelRow is one models row read straight from the database. The assertions
// below are about what PostgreSQL stored, which is the question a pgx double cannot
// answer, so the columns are read with SQL rather than through the store.
type storedModelRow struct {
	Active     bool
	ApprovedAt *time.Time
	Metrics    string
}

// readStoredModelRow reads the columns an activation can touch. metrics is read as
// text because the jsonb text form is what the refusal must leave byte-identical.
func readStoredModelRow(ctx context.Context, t *testing.T, db *pgxpool.Pool, version string) storedModelRow {
	t.Helper()
	var row storedModelRow
	if err := db.QueryRow(ctx, `SELECT active, approved_at, metrics::text FROM models WHERE version=$1`, version).
		Scan(&row.Active, &row.ApprovedAt, &row.Metrics); err != nil {
		t.Fatalf("read the stored row %q: %v", version, err)
	}
	return row
}

// activeModelVersions reads the active set itself. The partial unique index from
// 006 admits at most one row, and asserting the whole set means a refusal that moved
// the flag cannot pass by leaving some other row active.
func activeModelVersions(ctx context.Context, t *testing.T, db *pgxpool.Pool) []string {
	t.Helper()
	rows, err := db.Query(ctx, `SELECT version FROM models WHERE active ORDER BY version`)
	if err != nil {
		t.Fatalf("read the active set: %v", err)
	}
	defer rows.Close()
	versions := make([]string, 0, 1)
	for rows.Next() {
		var version string
		if err := rows.Scan(&version); err != nil {
			t.Fatalf("scan the active set: %v", err)
		}
		versions = append(versions, version)
	}
	if err := rows.Err(); err != nil {
		t.Fatalf("read the active set: %v", err)
	}
	return versions
}

// inactiveModelRow returns a seeded row a test may rewrite. It must be inactive,
// because the refusal proof needs the target to start that way and a successful
// activation has to be observable, and it must not be a placeholder, because a
// placeholder is refused by its kind before its metrics are ever read. The row is
// taken from the registry as it is, so an earlier run that left another version
// active cannot change the answer.
func inactiveModelRow(ctx context.Context, t *testing.T, db *pgxpool.Pool, preferred string) string {
	t.Helper()
	rows, err := db.Query(ctx, `SELECT version FROM models WHERE NOT active AND kind<>'placeholder' ORDER BY version`)
	if err != nil {
		t.Fatalf("read the inactive activatable models: %v", err)
	}
	defer rows.Close()
	candidates := make([]string, 0, 4)
	for rows.Next() {
		var version string
		if err := rows.Scan(&version); err != nil {
			t.Fatalf("scan the inactive activatable models: %v", err)
		}
		candidates = append(candidates, version)
	}
	if err := rows.Err(); err != nil {
		t.Fatalf("read the inactive activatable models: %v", err)
	}
	for _, version := range candidates {
		if version == preferred {
			return version
		}
	}
	if len(candidates) == 0 {
		t.Skip("the registry has no inactive non-placeholder row to rewrite; this proof needs the seeded models")
	}
	return candidates[0]
}

// rewriteModelMetrics writes the one column a test needs to control. UPDATE is the
// privilege 010 grants; INSERT is not granted at all, so this is how a declaration
// or a non-object metrics value reaches a real row.
func rewriteModelMetrics(ctx context.Context, t *testing.T, db *pgxpool.Pool, version, metrics string) {
	t.Helper()
	if _, err := db.Exec(ctx, `UPDATE models SET metrics=$2::jsonb WHERE version=$1`, version, metrics); err != nil {
		t.Fatalf("rewrite the stored metrics of %q to %s: %v", version, metrics, err)
	}
}

// restoreStoredModelRow puts back every column a test rewrote, so a failure here
// cannot leave a seeded row declaring a prohibition or carrying an array. It takes
// its own short context so cleanup still runs after the test's context is done.
func restoreStoredModelRow(t *testing.T, db *pgxpool.Pool, version string, row storedModelRow) {
	t.Helper()
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	if _, err := db.Exec(ctx, `UPDATE models SET active=$2, approved_at=$3, metrics=$4::jsonb WHERE version=$1`,
		version, row.Active, row.ApprovedAt, row.Metrics); err != nil {
		t.Errorf("could not restore the stored row %q to active=%t approved_at=%v metrics=%s: %v", version, row.Active, row.ApprovedAt, row.Metrics, err)
	}
}

// metricsWithProhibition returns the row's stored metrics with the declaration added
// as a member. The existing members are kept, so the byte-identity assertion below
// is made against a row that still carries its own data. Metrics that are not an
// object are replaced by an object, because the declaration is only readable as a
// member of one.
func metricsWithProhibition(t *testing.T, stored string) string {
	t.Helper()
	members := map[string]json.RawMessage{}
	if err := json.Unmarshal([]byte(stored), &members); err != nil || members == nil {
		members = map[string]json.RawMessage{}
	}
	members[mustNotBeActivatedKey] = json.RawMessage("true")
	encoded, err := json.Marshal(members)
	if err != nil {
		t.Fatalf("encode metrics %s with %s: %v", stored, mustNotBeActivatedKey, err)
	}
	return string(encoded)
}

// TestActivateModelRefusesAStoredProhibitionAgainstTheDatabase proves the guard on
// the storage it actually reads. models_test.go proves the same decision against a
// pgx.Tx double; here the declaration lives in the row's stored jsonb, the refusal is
// observed through Store.ActivateModel, and every column is read back from
// PostgreSQL, so the proof does not depend on the test's own copy of the write.
//
// The assertion is that nothing at all changed: the row that was active still is,
// the target is still inactive with the approval date it had, and its stored metrics
// are byte-identical to the ones the decision was made on -- no clear, no approval,
// no activation record.
func TestActivateModelRefusesAStoredProhibitionAgainstTheDatabase(t *testing.T) {
	if testing.Short() || os.Getenv("TEST_DATABASE_URL") == "" {
		t.Skip("requires migrated disposable risk database")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()
	db, err := pgxpool.New(ctx, os.Getenv("TEST_DATABASE_URL"))
	if err != nil {
		t.Fatal(err)
	}
	defer db.Close()
	s := Store{DB: db}

	previous := ""
	if active, err := s.ActiveModel(ctx); err == nil {
		previous = active.Version
	} else if !errors.Is(err, ErrNoActiveModel) {
		t.Fatalf("ActiveModel on the registry: %v", err)
	}
	target := inactiveModelRow(ctx, t, db, "ml-fixture-v1")
	original := readStoredModelRow(ctx, t, db, target)
	rewriteModelMetrics(ctx, t, db, target, metricsWithProhibition(t, original.Metrics))
	defer restoreStoredModelRow(t, db, target, original)

	// The declaration is read back from the row instead of being assumed from the
	// fixture: this jsonb is the input the guard decides on.
	before := readStoredModelRow(ctx, t, db, target)
	var storedMembers map[string]json.RawMessage
	if err := json.Unmarshal([]byte(before.Metrics), &storedMembers); err != nil {
		t.Fatalf("the stored metrics of %q are not a JSON object: %s", target, before.Metrics)
	}
	if string(storedMembers[mustNotBeActivatedKey]) != "true" {
		t.Fatalf("the stored metrics of %q do not declare %s=true: %s", target, mustNotBeActivatedKey, before.Metrics)
	}
	if before.Active {
		t.Fatalf("%q is active, so this proof cannot observe a refusal leave it inactive", target)
	}
	activeBefore := activeModelVersions(ctx, t, db)
	var previousBefore storedModelRow
	if previous != "" {
		previousBefore = readStoredModelRow(ctx, t, db, previous)
	}

	activated, err := s.ActivateModel(ctx, target)
	if !errors.Is(err, ErrModelNotActivatable) {
		t.Fatalf("activating %q, whose stored metrics declare %s=true, returned %v (active set now %v); want ErrModelNotActivatable", target, mustNotBeActivatedKey, err, activeModelVersions(ctx, t, db))
	}
	if activated.Version != "" {
		t.Fatalf("a refused activation returned the row %+v, want no row", activated)
	}

	after := readStoredModelRow(ctx, t, db, target)
	if after.Active {
		t.Fatalf("%q became active despite the refusal", target)
	}
	if (after.ApprovedAt == nil) != (original.ApprovedAt == nil) || (after.ApprovedAt != nil && !after.ApprovedAt.Equal(*original.ApprovedAt)) {
		t.Fatalf("a refused activation changed approved_at of %q from %v to %v", target, original.ApprovedAt, after.ApprovedAt)
	}
	if after.Metrics != before.Metrics {
		t.Fatalf("a refused activation rewrote the stored metrics of %q:\nbefore: %s\nafter:  %s", target, before.Metrics, after.Metrics)
	}

	activeAfter := activeModelVersions(ctx, t, db)
	if len(activeAfter) != len(activeBefore) {
		t.Fatalf("a refused activation changed the active set from %v to %v", activeBefore, activeAfter)
	}
	for index := range activeBefore {
		if activeBefore[index] != activeAfter[index] {
			t.Fatalf("a refused activation changed the active set from %v to %v", activeBefore, activeAfter)
		}
	}
	if previous != "" {
		if len(activeAfter) != 1 || activeAfter[0] != previous {
			t.Fatalf("the row that was active before the refusal (%q) is not the registry's active row afterwards: %v", previous, activeAfter)
		}
		previousAfter := readStoredModelRow(ctx, t, db, previous)
		if previousAfter.Active != previousBefore.Active || previousAfter.Metrics != previousBefore.Metrics {
			t.Fatalf("a refused activation rewrote the previously active row %q: %+v then %+v", previous, previousBefore, previousAfter)
		}
		if (previousAfter.ApprovedAt == nil) != (previousBefore.ApprovedAt == nil) || (previousAfter.ApprovedAt != nil && !previousAfter.ApprovedAt.Equal(*previousBefore.ApprovedAt)) {
			t.Fatalf("a refused activation rewrote approved_at of the previously active row %q: %v then %v", previous, previousBefore.ApprovedAt, previousAfter.ApprovedAt)
		}
	}
}

// TestActivateModelActivatesBothSeededRuleVersionsAgainstTheDatabase is the half the
// guard must not break, checked against the rows the migrations seed rather than
// synthetic fixtures: a real registry row with the metrics 002 and 008 store keeps
// activating, so a change to either seed is caught here.
//
// It also pins the shape PostgreSQL leaves behind, which is the merge
// `metrics || jsonb_build_object('activation', ...)` and not anything this test
// assumes: every seeded member is still there and the activation record sits beside
// them as one more member of the same object.
func TestActivateModelActivatesBothSeededRuleVersionsAgainstTheDatabase(t *testing.T) {
	if testing.Short() || os.Getenv("TEST_DATABASE_URL") == "" {
		t.Skip("requires migrated disposable risk database")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()
	db, err := pgxpool.New(ctx, os.Getenv("TEST_DATABASE_URL"))
	if err != nil {
		t.Fatal(err)
	}
	defer db.Close()
	s := Store{DB: db}

	previous := ""
	if active, err := s.ActiveModel(ctx); err == nil {
		previous = active.Version
	} else if !errors.Is(err, ErrNoActiveModel) {
		t.Fatalf("ActiveModel on the registry: %v", err)
	}
	if previous != "" {
		defer func() {
			if _, err := s.ActivateModel(context.Background(), previous); err != nil {
				t.Errorf("could not restore the previously active version %q: %v", previous, err)
			}
		}()
	}

	started := time.Now().UTC()
	for _, seed := range []struct {
		version string
		members map[string]string
	}{
		{"academic-rule-v1", map[string]string{
			"official":                          "false",
			"calibrated_against_observed_fires": "false",
		}},
		{"firewatch-rule-v2", map[string]string{
			"official":                          "false",
			"calibrated_against_observed_fires": "false",
			"aggregation":                       `"dominant_factor"`,
		}},
	} {
		t.Run(seed.version, func(t *testing.T) {
			activated, err := s.ActivateModel(ctx, seed.version)
			if errors.Is(err, ErrModelNotFound) {
				t.Fatalf("the registry has no %q row; the seeded rule versions are part of the migrations, so a missing row is a seed regression", seed.version)
			}
			if err != nil {
				t.Fatalf("activating the seeded version %q: %v", seed.version, err)
			}
			if !activated.Active || activated.ApprovedAt == nil {
				t.Fatalf("ActivateModel(%q) returned active=%t approved_at=%v", seed.version, activated.Active, activated.ApprovedAt)
			}

			stored := readStoredModelRow(ctx, t, db, seed.version)
			if !stored.Active || stored.ApprovedAt == nil {
				t.Fatalf("the stored row of %q is active=%t approved_at=%v after activation", seed.version, stored.Active, stored.ApprovedAt)
			}
			var members map[string]json.RawMessage
			if err := json.Unmarshal([]byte(stored.Metrics), &members); err != nil {
				t.Fatalf("after activating %q the stored metrics are not a JSON object: %s", seed.version, stored.Metrics)
			}
			for member, want := range seed.members {
				got, present := members[member]
				if !present {
					t.Fatalf("after activating %q the stored metrics lost the seeded member %q: %s", seed.version, member, stored.Metrics)
				}
				if string(got) != want {
					t.Fatalf("after activating %q the seeded member %q is %s, want %s; a different seed is a different row", seed.version, member, got, want)
				}
			}
			if len(members) != len(seed.members)+1 {
				t.Fatalf("after activating %q the stored metrics carry members beyond the seed and the activation record: %s", seed.version, stored.Metrics)
			}
			activation, present := members[activationMetricsKey]
			if !present {
				t.Fatalf("after activating %q the stored metrics carry no %q member: %s", seed.version, activationMetricsKey, stored.Metrics)
			}
			record := map[string]json.RawMessage{}
			if err := json.Unmarshal(activation, &record); err != nil {
				t.Fatalf("the activation record of %q is not a JSON object: %s", seed.version, activation)
			}
			var recordedAt string
			if err := json.Unmarshal(record["at"], &recordedAt); err != nil {
				t.Fatalf("the activation record of %q has no readable instant: %s", seed.version, activation)
			}
			at, err := time.Parse(time.RFC3339Nano, recordedAt)
			if err != nil {
				t.Fatalf("the activation record of %q records %q, which is not an RFC 3339 instant: %v", seed.version, recordedAt, err)
			}
			if at.Before(started.Add(-time.Minute)) || at.After(time.Now().Add(time.Minute)) {
				t.Fatalf("the activation record of %q records %v, which is outside this activation", seed.version, at)
			}
			if !activated.ExplicitlyActivated() {
				t.Fatalf("the row activated by %q does not read back as explicitly activated: %s", seed.version, activated.Metrics)
			}

			active := activeModelVersions(ctx, t, db)
			if len(active) != 1 || active[0] != seed.version {
				t.Fatalf("after activating %q the active set is %v, want exactly [%q]; the single-active invariant is part of the schema", seed.version, active, seed.version)
			}
		})
	}
}

// TestActivateModelAppendsTheActivationRecordToNonObjectMetricsInTheDatabase closes
// the gap the pgx.Tx double leaves. The activation write is
// `metrics || jsonb_build_object('activation', ...)`, and PostgreSQL's jsonb
// concatenation appends when the stored value is not an object: over an array the
// result stays an ARRAY and the activation record becomes an element, not a member.
// The double in models_test.go turns the same input into an object, so only a real
// database can say what is stored.
//
// A row with non-object metrics declares no prohibition -- the guard reads members,
// and a value with no members declares nothing -- so it activates. This test pins
// what that leaves behind, including the consequence: ExplicitlyActivated reads
// members of an object, so an array activation record is invisible to it and the
// publication path keeps the bootstrap selection for such a row.
func TestActivateModelAppendsTheActivationRecordToNonObjectMetricsInTheDatabase(t *testing.T) {
	if testing.Short() || os.Getenv("TEST_DATABASE_URL") == "" {
		t.Skip("requires migrated disposable risk database")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()
	db, err := pgxpool.New(ctx, os.Getenv("TEST_DATABASE_URL"))
	if err != nil {
		t.Fatal(err)
	}
	defer db.Close()
	s := Store{DB: db}

	previous := ""
	if active, err := s.ActiveModel(ctx); err == nil {
		previous = active.Version
	} else if !errors.Is(err, ErrNoActiveModel) {
		t.Fatalf("ActiveModel on the registry: %v", err)
	}
	target := inactiveModelRow(ctx, t, db, "ml-fixture-v1")
	original := readStoredModelRow(ctx, t, db, target)
	// The marker is unique per run, so the element read back is provably the one this
	// test wrote and not something an earlier run left in the row.
	marker := "activation-shape-" + uuid.NewString()
	nonObject, err := json.Marshal([]string{marker})
	if err != nil {
		t.Fatal(err)
	}
	rewriteModelMetrics(ctx, t, db, target, string(nonObject))
	// The target is cleared before the previously active row is reactivated, so the
	// cleanup never holds two active rows at once and cannot trip the partial unique
	// index from 006.
	defer func() {
		restoreStoredModelRow(t, db, target, original)
		if previous == "" || previous == target {
			return
		}
		if _, err := s.ActivateModel(context.Background(), previous); err != nil {
			t.Errorf("could not restore the previously active version %q: %v", previous, err)
		}
	}()

	before := readStoredModelRow(ctx, t, db, target)
	var beforeElements []json.RawMessage
	if err := json.Unmarshal([]byte(before.Metrics), &beforeElements); err != nil || len(beforeElements) != 1 {
		t.Fatalf("the stored metrics of %q are %s, want the single-element array this test wrote", target, before.Metrics)
	}

	activated, err := s.ActivateModel(ctx, target)
	if err != nil {
		t.Fatalf("activating %q over non-object metrics: %v; metrics without members declare no prohibition, so the guard must let it through", target, err)
	}

	stored := readStoredModelRow(ctx, t, db, target)
	if !stored.Active || stored.ApprovedAt == nil {
		t.Fatalf("the stored row of %q is active=%t approved_at=%v after activation", target, stored.Active, stored.ApprovedAt)
	}
	if string(activated.Metrics) != stored.Metrics {
		t.Fatalf("the store returned metrics %s while the database holds %s", activated.Metrics, stored.Metrics)
	}

	// The real shape: the array survives and the activation object is appended to it.
	var elements []json.RawMessage
	if err := json.Unmarshal([]byte(stored.Metrics), &elements); err != nil {
		t.Fatalf("after activating %q over non-object metrics the stored value is not a JSON array: %s", target, stored.Metrics)
	}
	if len(elements) != 2 {
		t.Fatalf("after activating %q the stored array has %d elements, want the original element and the activation object: %s", target, len(elements), stored.Metrics)
	}
	var kept string
	if err := json.Unmarshal(elements[0], &kept); err != nil || kept != marker {
		t.Fatalf("the first stored element is %s, want the marker %q this test wrote", elements[0], marker)
	}
	// The instant is one level below the element, not on it: the write appends
	// jsonb_build_object('activation', jsonb_build_object('at', $2)), so the element
	// is {"activation":{"at":...}} and the path is [1].activation.at. Reading
	// [1].at finds nothing, which is what a real database reported.
	record := map[string]json.RawMessage{}
	if err := json.Unmarshal(elements[1], &record); err != nil {
		t.Fatalf("the appended element is not the activation object: %s", elements[1])
	}
	// The write appends exactly one member, "activation". Asserting the whole member
	// set means a future write that appends a different member fails here instead of
	// passing because the test only reads the key it already expects.
	for name := range record {
		if name != "activation" {
			t.Fatalf("the appended element %s carries the member %q, want the single member \"activation\" the activation write appends", elements[1], name)
		}
	}
	activation, ok := record["activation"]
	if !ok {
		t.Fatalf("the appended element %s has no \"activation\" member, want the object jsonb_build_object('activation', jsonb_build_object('at', $2)) appends", elements[1])
	}
	var activationRecord map[string]json.RawMessage
	if err := json.Unmarshal(activation, &activationRecord); err != nil {
		t.Fatalf("the \"activation\" member of the appended element is not an object: %s", elements[1])
	}
	for name := range activationRecord {
		if name != "at" {
			t.Fatalf("the appended activation object %s carries %q below \"activation\", want only \"at\"", elements[1], name)
		}
	}
	var recordedAt string
	if err := json.Unmarshal(activationRecord["at"], &recordedAt); err != nil {
		t.Fatalf("the appended activation object %s has no readable instant at [1].activation.at: %v", elements[1], err)
	}
	if _, err := time.Parse(time.RFC3339Nano, recordedAt); err != nil {
		t.Fatalf("the appended activation object records %q, which is not an RFC 3339 instant: %v", recordedAt, err)
	}
	// The divergence the double cannot reproduce: the stored value is not an object,
	// so the activation record is an element and not a member named "activation".
	var asMember map[string]json.RawMessage
	if err := json.Unmarshal([]byte(stored.Metrics), &asMember); err == nil {
		t.Fatalf("the stored value of %q is a JSON object (%v), but jsonb || over non-object metrics produces an array; the double in models_test.go asserts the object shape", target, asMember)
	}
	if activated.ExplicitlyActivated() {
		t.Fatalf("the row activated by %q reads back as explicitly activated: %s; ExplicitlyActivated reads members of an object, so it must not invent a decision from an array", target, stored.Metrics)
	}
}
