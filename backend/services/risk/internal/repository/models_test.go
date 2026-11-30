package repository

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"sort"
	"strings"
	"testing"
	"time"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgconn"
)

// fakeRow is a pgx.Row that writes one canned models row into the scan
// destinations. The destination types are checked in order, so this also pins the
// shared projection order that ListModels, ActiveModel and ActivateModel agree on:
// changing the column order without changing the scan fails here instead of in a
// database-only test that cannot run without a server.
type fakeRow struct {
	version    string
	kind       string
	paramsHash *string
	approvedAt *time.Time
	metrics    []byte
	active     bool
}

func assignTo[T any](dest any, value T) error {
	target, ok := dest.(*T)
	if !ok {
		return fmt.Errorf("a models scan destination of type %T cannot receive %T", dest, value)
	}
	*target = value
	return nil
}

func (r fakeRow) Scan(dest ...any) error {
	if len(dest) != 6 {
		return fmt.Errorf("models scan wants 6 destinations, got %d", len(dest))
	}
	for _, step := range []func() error{
		func() error { return assignTo(dest[0], r.version) },
		func() error { return assignTo(dest[1], r.kind) },
		func() error { return assignTo(dest[2], r.paramsHash) },
		func() error { return assignTo(dest[3], r.approvedAt) },
		func() error { return assignTo(dest[4], r.metrics) },
		func() error { return assignTo(dest[5], r.active) },
	} {
		if err := step(); err != nil {
			return err
		}
	}
	return nil
}

// TestScanModelNormalisesMetricsAndApprovedAt protects the shared read that the
// public registry list and the activation write both go through. Two columns need
// normalising, and both were normalised by hand before this read existed: SQL NULL
// metrics must be served as an empty object rather than as JSON null, and
// approved_at must be exposed in UTC like every other instant this API serves.
func TestScanModelNormalisesMetricsAndApprovedAt(t *testing.T) {
	hash := "e17aaa5600eb67c9a91340e90057aec100f4e80ef0895662f373cffee66564c7"
	// A non-UTC location proves the scan converts instead of only relabelling.
	approved := time.Date(2026, 10, 1, 9, 0, 0, 0, time.FixedZone("UTC-3", -3*3600))
	model, err := scanModel(fakeRow{version: "academic-rule-v1", kind: "rule", paramsHash: &hash, approvedAt: &approved, metrics: nil, active: true})
	if err != nil {
		t.Fatalf("scan a row with SQL NULL metrics: %v", err)
	}
	if model.Version != "academic-rule-v1" || model.Kind != "rule" || !model.Active {
		t.Fatalf("scanned row = %+v, want the canned version, kind and active flag", model)
	}
	if model.ParamsHash == nil || *model.ParamsHash != hash {
		t.Fatalf("params hash = %v, want %q", model.ParamsHash, hash)
	}
	if string(model.Metrics) != "{}" {
		t.Fatalf("SQL NULL metrics were served as %q, want an empty JSON object", model.Metrics)
	}
	if model.ApprovedAt == nil || model.ApprovedAt.Location() != time.UTC || !model.ApprovedAt.Equal(approved) {
		t.Fatalf("approved_at = %v, want the same instant in UTC (%v)", model.ApprovedAt, approved.UTC())
	}

	// Control: a row that carries metrics and no approval instant is served
	// unchanged, so the normalisation above is not overwriting real values.
	stored := json.RawMessage(`{"activation":{"at":"2026-10-18T12:00:00Z"}}`)
	other, err := scanModel(fakeRow{version: "firewatch-rule-v2", kind: "rule", metrics: []byte(stored), active: false})
	if err != nil {
		t.Fatalf("scan a row with stored metrics: %v", err)
	}
	if string(other.Metrics) != string(stored) {
		t.Fatalf("stored metrics = %q, want them preserved as %q", other.Metrics, stored)
	}
	if other.ApprovedAt != nil {
		t.Fatalf("a row without an approval instant was given %v", other.ApprovedAt)
	}
	if !other.ExplicitlyActivated() {
		t.Fatal("the activation record was lost by the shared scan, so activation could not decide inference")
	}
}

// TestExplicitlyActivatedFollowsTheActivationRecord pins the one fact the
// publication path uses to tell an operator's activation from the row a
// migration seeds: ActivateModel writes an "activation" object into metrics, and
// the seeded row carries none. Getting this wrong in either direction is a wrong
// inference decision, so the whole table is pinned, including the unreadable
// metrics case, which must be read as "no activation recorded" rather than as an
// activation.
func TestExplicitlyActivatedFollowsTheActivationRecord(t *testing.T) {
	for _, tc := range []struct {
		name    string
		metrics string
		want    bool
	}{
		{"activation recorded", `{"official":false,"activation":{"at":"2026-10-18T12:00:00Z"}}`, true},
		{"activation with an actor", `{"activation":{"at":"2026-10-18T12:00:00Z","actor":"someone"}}`, true},
		{"seed row without activation", `{"official":false,"calibrated_against_observed_fires":false}`, false},
		{"empty object", `{}`, false},
		{"no metrics at all", ``, false},
		{"explicit null activation", `{"activation":null}`, false},
		{"unreadable metrics", `not json`, false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			model := ModelVersion{Version: "academic-rule-v1", Kind: "rule", Metrics: json.RawMessage(tc.metrics)}
			if got := model.ExplicitlyActivated(); got != tc.want {
				t.Fatalf("ExplicitlyActivated() = %v, want %v for metrics %s", got, tc.want, tc.metrics)
			}
		})
	}
}

// registryTx is a pgx.Tx double for the activation write. It holds the rows an
// activation can touch, records every statement the path issues, and applies the
// two writes the path is expected to make, so a test can assert the decision and
// the state it left behind without a database. It is deliberately strict: a
// statement it does not recognise is an error rather than a silent no-op, so a
// third write cannot slip past these assertions unnoticed.
type registryTx struct {
	rows  map[string]*fakeRow
	execs []string
}

func newRegistryTx(rows ...*fakeRow) *registryTx {
	tx := &registryTx{rows: make(map[string]*fakeRow, len(rows))}
	for _, row := range rows {
		tx.rows[row.version] = row
	}
	return tx
}

// snapshot renders every row so a test can compare the whole registry before and
// after an outcome. A refused activation must leave this string identical.
func (t *registryTx) snapshot() string {
	versions := make([]string, 0, len(t.rows))
	for version := range t.rows {
		versions = append(versions, version)
	}
	sort.Strings(versions)
	var b strings.Builder
	for _, version := range versions {
		row := t.rows[version]
		approved := "null"
		if row.approvedAt != nil {
			approved = row.approvedAt.UTC().Format(time.RFC3339Nano)
		}
		fmt.Fprintf(&b, "%s|%s|active=%t|approved_at=%s|metrics=%s\n", version, row.kind, row.active, approved, row.metrics)
	}
	return b.String()
}

// guardRow answers the activation gate with the two columns it decides on: the
// row's kind and the metrics as the database stores them.
type guardRow struct {
	kind    string
	metrics []byte
}

func (r guardRow) Scan(dest ...any) error {
	if len(dest) != 2 {
		return fmt.Errorf("the activation gate reads %d destinations, want kind and metrics", len(dest))
	}
	if err := assignTo(dest[0], r.kind); err != nil {
		return err
	}
	return assignTo(dest[1], r.metrics)
}

type errRow struct{ err error }

func (r errRow) Scan(...any) error { return r.err }

func (t *registryTx) QueryRow(_ context.Context, sql string, args ...any) pgx.Row {
	version, _ := args[0].(string)
	row := t.rows[version]
	if row == nil {
		return errRow{err: pgx.ErrNoRows}
	}
	// The gate asks for the columns it decides on and locks the row; every other
	// read on this path is the shared projection of the activated row.
	if strings.Contains(sql, "FOR UPDATE") {
		return guardRow{kind: row.kind, metrics: row.metrics}
	}
	return *row
}

func (t *registryTx) Exec(_ context.Context, sql string, args ...any) (pgconn.CommandTag, error) {
	version, _ := args[0].(string)
	t.execs = append(t.execs, strings.Join(strings.Fields(sql), " "))
	switch {
	case strings.Contains(sql, "SET active=false"):
		for candidate, row := range t.rows {
			if candidate != version {
				row.active = false
			}
		}
	case strings.Contains(sql, "jsonb_build_object('activation'"):
		at, _ := args[1].(time.Time)
		t.applyActivation(version, at)
	default:
		return pgconn.CommandTag{}, fmt.Errorf("unexpected write on the activation path: %s", sql)
	}
	return pgconn.CommandTag{}, nil
}

// applyActivation mirrors what the activation UPDATE does to the row: it becomes
// active, keeps its first approval instant, and gains the activation record in
// metrics, so the read-back is the record production code would see.
func (t *registryTx) applyActivation(version string, at time.Time) {
	row := t.rows[version]
	if row == nil {
		return
	}
	var metrics map[string]any
	if err := json.Unmarshal(row.metrics, &metrics); err != nil || metrics == nil {
		metrics = map[string]any{}
	}
	metrics[activationMetricsKey] = map[string]any{"at": at.UTC().Format(time.RFC3339Nano)}
	row.metrics, _ = json.Marshal(metrics)
	row.active = true
	if row.approvedAt == nil {
		approved := at
		row.approvedAt = &approved
	}
}

// The remaining pgx.Tx methods are unreachable from the activation path. They
// fail loudly instead of pretending to work, so a change that starts to need
// them shows up here.
func (t *registryTx) Begin(context.Context) (pgx.Tx, error) {
	return nil, errors.New("nested transactions are not part of activation")
}
func (t *registryTx) Commit(context.Context) error   { return nil }
func (t *registryTx) Rollback(context.Context) error { return nil }
func (t *registryTx) CopyFrom(context.Context, pgx.Identifier, []string, pgx.CopyFromSource) (int64, error) {
	return 0, errors.New("copy is not part of activation")
}
func (t *registryTx) SendBatch(context.Context, *pgx.Batch) pgx.BatchResults { return nil }
func (t *registryTx) LargeObjects() pgx.LargeObjects                         { return pgx.LargeObjects{} }
func (t *registryTx) Prepare(context.Context, string, string) (*pgconn.StatementDescription, error) {
	return nil, errors.New("prepare is not part of activation")
}
func (t *registryTx) Query(context.Context, string, ...any) (pgx.Rows, error) {
	return nil, errors.New("query is not part of activation")
}
func (t *registryTx) Conn() *pgx.Conn { return nil }

// declaredNeverActive is the metrics object the training manifests declare for a
// synthetic artifact: the prohibition lives in the artifact's own bytes, beside
// the flags that repeat it.
const declaredNeverActive = `{"synthetic":true,"must_not_be_registered":true,"must_not_be_activated":true,"servable_by_risk":false}`

// TestActivateModelHonoursTheRowsOwnProhibition is the defect this change closes.
// An artifact can declare in its own stored metrics that it must never be active,
// and the activation path used to activate it anyway: the declaration had no
// mechanism behind it. Every declaration that says "must not be activated" must be
// refused with the sentinel the API already maps to 409, and the refusal must
// leave the registry exactly as it was -- no clear, no approval, no activation
// record. The rows that declare nothing (or declare false or null) must keep
// activating, which is what keeps the seeded rule versions activatable.
// activationRegistry is the smallest registry an activation can touch: one row
// that is active and one candidate for activation.
func activationRegistry(kind, metrics string) (tx *registryTx, previousActive, target *fakeRow) {
	hash := "59259c4c0c470e5a0d512fe09f6c748c38fd29f9bc5d760d49754555c66e699b"
	approved := time.Date(2026, 9, 1, 8, 0, 0, 0, time.UTC)
	previousActive = &fakeRow{version: "academic-rule-v1", kind: "rule", paramsHash: &hash, approvedAt: &approved, metrics: []byte(`{"official":false}`), active: true}
	var stored []byte
	if metrics != "" {
		stored = []byte(metrics)
	}
	target = &fakeRow{version: "synthetic-model", kind: kind, metrics: stored, active: false}
	return newRegistryTx(previousActive, target), previousActive, target
}

// TestActivateModelRefusesARowThatForbidsActivation is the defect this change
// closes. An artifact can declare in its own stored metrics that it must never be
// active, and the activation path used to activate it anyway: the declaration had
// no mechanism behind it. Each declaration that says "must not be activated" is
// refused with the sentinel the API already maps to 409, and the refusal must
// leave the registry exactly as it was -- no clear, no approval, no activation
// record -- which is asserted here, not inspected.
func TestActivateModelRefusesARowThatForbidsActivation(t *testing.T) {
	for _, tc := range []struct {
		name    string
		metrics string
	}{
		{"artifact declaration", declaredNeverActive},
		{"string instead of a boolean", `{"must_not_be_activated":"true"}`},
		{"number instead of a boolean", `{"must_not_be_activated":1}`},
		{"object instead of a boolean", `{"must_not_be_activated":{}}`},
		{"declaration beside an earlier activation record", `{"must_not_be_activated":true,"activation":{"at":"2026-10-18T12:00:00Z"}}`},
	} {
		t.Run(tc.name, func(t *testing.T) {
			tx, previousActive, target := activationRegistry("trained", tc.metrics)
			before := tx.snapshot()
			wasActivated := (ModelVersion{Version: target.version, Metrics: target.metrics}).ExplicitlyActivated()

			model, err := activateModelTx(context.Background(), tx, target.version)

			if !errors.Is(err, ErrModelNotActivatable) {
				t.Fatalf("activating a row whose stored metrics are %s returned %v (writes issued: %v); want ErrModelNotActivatable", tc.metrics, err, tx.execs)
			}
			// The refusal happens before the first write: nothing was issued at all.
			if len(tx.execs) != 0 {
				t.Fatalf("a refused activation issued %d writes before deciding: %v", len(tx.execs), tx.execs)
			}
			// And the stored registry is byte-identical to what it was.
			if after := tx.snapshot(); after != before {
				t.Fatalf("a refused activation changed the stored registry:\nbefore:\n%s\nafter:\n%s", before, after)
			}
			if !previousActive.active {
				t.Fatalf("%q is no longer active after a refused activation", previousActive.version)
			}
			if target.active || target.approvedAt != nil {
				t.Fatalf("the refused row came back active=%t approved_at=%v", target.active, target.approvedAt)
			}
			if string(target.metrics) != tc.metrics {
				t.Fatalf("the refused row's metrics changed to %s", target.metrics)
			}
			if (ModelVersion{Version: target.version, Metrics: target.metrics}).ExplicitlyActivated() != wasActivated {
				t.Fatal("a refused activation changed the row's activation record")
			}
			if model.Version != "" {
				t.Fatalf("a refused activation returned a row: %+v", model)
			}
		})
	}
}

// TestActivateModelKeepsActivatingRowsWithoutTheProhibition is the other half of
// the contract: a row that declares nothing (key absent, metrics empty or null,
// the flag false or null) keeps activating exactly as before, so the seeded rule
// versions stay activatable and the new gate refuses only what the row itself
// forbids.
func TestActivateModelKeepsActivatingRowsWithoutTheProhibition(t *testing.T) {
	for _, tc := range []struct {
		name    string
		kind    string
		metrics string
	}{
		{"seeded rule metrics without the key", "rule", `{"official":false,"calibrated_against_observed_fires":false,"aggregation":"dominant_factor"}`},
		{"declaration is false", "trained", `{"must_not_be_activated":false}`},
		{"declaration is null", "trained", `{"must_not_be_activated":null}`},
		{"empty metrics object", "rule", `{}`},
		{"SQL NULL metrics", "rule", ``},
		{"metrics are not an object", "trained", `["must_not_be_activated",true]`},
	} {
		t.Run(tc.name, func(t *testing.T) {
			tx, previousActive, target := activationRegistry(tc.kind, tc.metrics)

			model, err := activateModelTx(context.Background(), tx, target.version)

			if err != nil {
				t.Fatalf("a row with metrics %s must keep activating, got %v", tc.metrics, err)
			}
			if len(tx.execs) != 2 {
				t.Fatalf("activation issued %d writes, want the clear and the activation UPDATE: %v", len(tx.execs), tx.execs)
			}
			if !model.Active || model.ApprovedAt == nil {
				t.Fatalf("activated row = %+v, want it active with an approval instant", model)
			}
			if !model.ExplicitlyActivated() {
				t.Fatalf("the activated row carries no activation record: %s", model.Metrics)
			}
			if previousActive.active {
				t.Fatalf("%q stayed active after %q was activated", previousActive.version, target.version)
			}
		})
	}
}

// TestDeclaredNotActivatableReadsOnlyTheStoredDeclaration pins the gate's own
// decision table for the inputs the write-path test cannot produce: no bytes at
// all, metrics that are not JSON, JSON null as the whole value, and a key whose
// case differs. The artifacts write the lowercase key, so a differently cased key
// is not the declaration and does not block an activation; this service does not
// invent aliases for it.
func TestDeclaredNotActivatableReadsOnlyTheStoredDeclaration(t *testing.T) {
	for _, tc := range []struct {
		name    string
		metrics string
		want    bool
	}{
		{"no metrics bytes", ``, false},
		{"JSON null as the whole value", `null`, false},
		{"empty object", `{}`, false},
		{"declaration true", `{"must_not_be_activated":true}`, true},
		{"declaration false", `{"must_not_be_activated":false}`, false},
		{"declaration null", `{"must_not_be_activated":null}`, false},
		{"declaration string", `{"must_not_be_activated":"true"}`, true},
		{"declaration empty object", `{"must_not_be_activated":{}}`, true},
		{"metrics are not an object", `[]`, false},
		{"metrics are not JSON", `not json`, false},
		{"differently cased key", `{"MUST_NOT_BE_ACTIVATED":true}`, false},
		{"rule metrics without the key", `{"official":false,"calibrated_against_observed_fires":false}`, false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			if got := declaredNotActivatable([]byte(tc.metrics)); got != tc.want {
				t.Fatalf("declaredNotActivatable(%s) = %v, want %v", tc.metrics, got, tc.want)
			}
		})
	}
}

// TestActivateModelRefusesAnUnknownVersionBeforeAnyWrite pins the other refusal
// point of the gate: a version with no row is a deterministic not-found, and it
// must not touch the registry on the way out.
func TestActivateModelRefusesAnUnknownVersionBeforeAnyWrite(t *testing.T) {
	hash := "59259c4c0c470e5a0d512fe09f6c748c38fd29f9bc5d760d49754555c66e699b"
	tx := newRegistryTx(&fakeRow{version: "academic-rule-v1", kind: "rule", paramsHash: &hash, metrics: []byte(`{}`), active: true})
	before := tx.snapshot()
	if _, err := activateModelTx(context.Background(), tx, "no-existe"); !errors.Is(err, ErrModelNotFound) {
		t.Fatalf("activating an unregistered version returned %v, want ErrModelNotFound", err)
	}
	if len(tx.execs) != 0 {
		t.Fatalf("a not-found activation issued %d writes: %v", len(tx.execs), tx.execs)
	}
	if after := tx.snapshot(); after != before {
		t.Fatalf("a not-found activation changed the stored registry:\nbefore:\n%s\nafter:\n%s", before, after)
	}
}
