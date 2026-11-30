package cycle

import (
	"context"
	"errors"
	"reflect"
	"strconv"
	"strings"
	"testing"
	"time"

	v1 "firewatch.local/contracts/events/v1"
	observations "firewatch.local/contracts/observations/v1"
	"firewatch.local/risk/internal/classify"
	"firewatch.local/risk/internal/repository"
	"firewatch.local/risk/internal/service"
	"firewatch.local/risk/internal/source"
)

// stubPublisher records the requests one cycle published and can be made to fail
// on a chosen zone, so ordering and partial failure are both observable. It
// implements both publication seams the runner owns - the automatic cycle's and
// the verified operator's - and records which one published each zone, so a test
// can prove the origin is decided by the seam and not by the request's actor
// string.
type stubPublisher struct {
	calls   int
	zones   []string
	fail    map[string]error
	manual  []string
	actors  []string
	sources []string
}

func (p *stubPublisher) PublishScheduled(_ context.Context, request v1.Event) error {
	p.calls++
	p.zones = append(p.zones, request.ZoneID)
	p.sources = append(p.sources, "scheduler")
	if err := p.fail[request.ZoneID]; err != nil {
		return err
	}
	return nil
}

func (p *stubPublisher) PublishManual(_ context.Context, request v1.Event, actor string) error {
	p.calls++
	p.zones = append(p.zones, request.ZoneID)
	p.manual = append(p.manual, request.ZoneID)
	p.actors = append(p.actors, actor)
	p.sources = append(p.sources, "manual")
	if err := p.fail[request.ZoneID]; err != nil {
		return err
	}
	return nil
}

type stubSource struct{ descriptor observations.SourceDescriptor }

func (s stubSource) Describe() observations.SourceDescriptor { return s.descriptor }

func testSource() stubSource {
	descriptor := source.NewFixtureProvider().Describe()
	return stubSource{descriptor: descriptor}
}

// newTestRunner builds a runner with an injected clock and identifier generator,
// so a run is byte-for-byte reproducible and a test never sleeps. The zones are a
// catalogue commune, so the runner publishes exactly them (a configured list that
// names a commune is honoured verbatim; see catalogue.go), and a test that is
// about ordering, partial failure or freshness does not have to reason about the
// catalogue. A test that is about the coverage itself configures the inherited
// demo row instead and lives in runner_coverage_test.go.
func newTestRunner(publisher Publisher, zones ...string) (*Runner, *time.Time) {
	if len(zones) == 0 {
		zones = []string{"05101"}
	}
	instant := time.Date(2026, 10, 1, 12, 0, 0, 0, time.UTC)
	clock := instant
	ids := 0
	runner := New(testSource(), publisher, Options{
		Zones:    zones,
		Interval: 15 * time.Minute,
		Now:      func() time.Time { return clock },
		NewID:    func() string { ids++; return "id-" + string(rune('0'+ids)) },
	})
	return runner, &clock
}

// T3: one run executes the whole cycle step for every configured zone and
// records a complete, fresh state.
func TestRunnerRunsEveryZoneAndRecordsFreshness(t *testing.T) {
	publisher := &stubPublisher{}
	runner, clock := newTestRunner(publisher)
	*clock = clock.Add(30 * time.Second)

	result := runner.RunOnce(context.Background())
	if !result.Complete || result.SourceID != "fixture-sample" {
		t.Fatalf("result = %+v", result)
	}
	if publisher.calls != 1 || len(result.Zones) != 1 || !result.Zones[0].Published {
		t.Fatalf("zones = %+v, calls = %d", result.Zones, publisher.calls)
	}

	statuses := runner.Statuses()
	if len(statuses) != 1 {
		t.Fatalf("statuses = %+v", statuses)
	}
	status := statuses[0]
	if status.SourceID != "fixture-sample" || !status.Complete {
		t.Fatalf("status = %+v", status)
	}
	if status.LastRunAt == nil || !status.LastRunAt.Equal(result.FinishedAt) {
		t.Fatalf("last run = %v, want %v", status.LastRunAt, result.FinishedAt)
	}
	if status.NextRunAt == nil || !status.NextRunAt.Equal(result.FinishedAt.Add(15*time.Minute)) {
		t.Fatalf("next run = %v, want +15m", status.NextRunAt)
	}
	if status.AgeSeconds == nil || *status.AgeSeconds < 0 {
		t.Fatalf("age = %v, want a non-negative age", status.AgeSeconds)
	}
	if status.LastError != "" {
		t.Fatalf("a successful run reported error %q", status.LastError)
	}
}

// T3: a zone that fails does not abort the rest, and its reason is recorded so
// the freshness panel can explain an incomplete cycle.
func TestRunnerRecordsAFailedZoneWithoutAbortingTheRest(t *testing.T) {
	publisher := &stubPublisher{fail: map[string]error{"05109": errors.New("provider refused")}}
	runner, _ := newTestRunner(publisher, "05101", "05109", "05201")

	result := runner.RunOnce(context.Background())
	if result.Complete {
		t.Fatal("a run with a failed zone reported itself complete")
	}
	if publisher.calls != 3 {
		t.Fatalf("published %d zones, want all 3 attempted", publisher.calls)
	}
	if len(result.Zones) != 3 || !result.Zones[0].Published || result.Zones[1].Published || !result.Zones[2].Published {
		t.Fatalf("zones = %+v", result.Zones)
	}
	if !strings.Contains(result.Zones[1].Error, "provider refused") {
		t.Fatalf("failed zone lost its reason: %+v", result.Zones[1])
	}
	statuses := runner.Statuses()
	if len(statuses) != 1 || statuses[0].Complete || !strings.Contains(statuses[0].LastError, "provider refused") {
		t.Fatalf("status did not record the failure: %+v", statuses)
	}
}

// T4: before any run there is no last run and no invented age; the route must be
// able to say "never run" instead of "fresh at zero".
func TestStatusesBeforeAnyRunReportNeverRun(t *testing.T) {
	runner, _ := newTestRunner(&stubPublisher{})
	statuses := runner.Statuses()
	if len(statuses) != 1 {
		t.Fatalf("statuses = %+v", statuses)
	}
	status := statuses[0]
	if status.LastRunAt != nil || status.AgeSeconds != nil || status.NextRunAt != nil || status.Complete || status.LastError != "" {
		t.Fatalf("never-run status invented state: %+v", status)
	}
}

// T3 end to end without a database: the runner drives the real Publisher over the
// deterministic fixture, so ingest, validation, classification and publication
// all execute in one run and one assessed batch is persisted through the
// automatic-cycle seam.
func TestRunnerDrivesTheRealPublisherOverTheFixture(t *testing.T) {
	writer := &recordingWriter{}
	publisher := &service.Publisher{
		Provider:   source.NewFixtureProvider(),
		Classifier: classify.NewAcademicRuleV1(),
		Store:      writer,
	}
	instant := time.Date(2026, 10, 1, 12, 0, 0, 0, time.UTC)
	runner := New(source.NewFixtureProvider(), publisher, Options{
		Zones:    []string{"05101"},
		Interval: 15 * time.Minute,
		Now:      func() time.Time { return instant },
	})
	result := runner.RunOnce(context.Background())
	if !result.Complete || writer.scheduled != 1 {
		t.Fatalf("result = %+v, persisted = %d", result, writer.scheduled)
	}
	// The in-domain demonstration sample scores 0.485 on academic-rule-v1, inside
	// the middle band. The band is not a product requirement here: what is asserted
	// is that the cycle runs the real rule over the real fixture, and the demo's
	// own level comes from the artifact, whose declared domain is what the sample's
	// values now respect.
	if writer.assessment.ModelVersion != classify.AcademicRuleV1ID || writer.assessment.RiskLevel != string(classify.LevelMedio) {
		t.Fatalf("persisted assessment = %+v", writer.assessment)
	}
	if writer.request.ZoneID != "05101" {
		t.Fatalf("request zone = %q", writer.request.ZoneID)
	}
}

// S1 regression: the automatic cycle must never report a job completion. Jobs
// never stored the job id the cycle mints, so a risk.batch.published.v1 naming it
// is refused as an unknown job and dead-lettered permanently - once per zone per
// cycle, forever. The batch itself must still be persisted for every zone, with
// the same validation, classification and policy checks an explicit request
// runs, so suppressing the completion cannot become a way to skip the pipeline.
func TestAutomaticCyclePublicationNeverReportsAJobCompletion(t *testing.T) {
	writer := &recordingWriter{}
	publisher := &service.Publisher{
		Provider:   source.NewFixtureProvider(),
		Classifier: classify.NewAcademicRuleV1(),
		Store:      writer,
	}
	instant := time.Date(2026, 10, 1, 12, 0, 0, 0, time.UTC)
	runner := New(source.NewFixtureProvider(), publisher, Options{
		Zones:    []string{"05101", "05109"},
		Interval: 15 * time.Minute,
		Now:      func() time.Time { return instant },
	})
	result := runner.RunOnce(context.Background())
	if !result.Complete {
		t.Fatalf("result = %+v", result)
	}
	if writer.scheduled != 2 {
		t.Fatalf("persisted %d scheduled batches, want one per configured zone (2)", writer.scheduled)
	}
	if writer.completions != 0 {
		t.Fatalf("the automatic cycle reported %d job completions, want 0: no job row exists for a cycle-minted id", writer.completions)
	}
	if writer.assessment.RiskLevel != string(classify.LevelMedio) || writer.assessment.Policy == nil {
		t.Fatalf("the scheduled path skipped the shared assessment checks: %+v", writer.assessment)
	}
}

// recordingWriter is the minimal BatchWriter the runner test needs; it proves the
// real publication path was reached without a database. The three persistence
// seams are counted separately: Publish settles an explicitly requested job,
// PublishScheduled persists an automatic cycle's batch without reporting one, and
// PublishManual persists a manual cycle's batch with the verified operator, so a
// test can prove the runner chose the seam its origin requires.
type recordingWriter struct {
	completions int
	scheduled   int
	manual      int
	actors      []string
	request     v1.Event
	assessment  repository.Assessment
}

func (w *recordingWriter) Publish(_ context.Context, request v1.Event, assessment repository.Assessment) error {
	w.completions++
	w.request = request
	w.assessment = assessment
	return nil
}

func (w *recordingWriter) PublishScheduled(_ context.Context, request v1.Event, assessment repository.Assessment) error {
	w.scheduled++
	w.request = request
	w.assessment = assessment
	return nil
}

func (w *recordingWriter) PublishManual(_ context.Context, request v1.Event, assessment repository.Assessment, actor string) error {
	w.manual++
	w.actors = append(w.actors, actor)
	w.request = request
	w.assessment = assessment
	return nil
}

// A run that produces no zones still reports a deterministic empty result.
func TestRunnerWithNoZonesIsAnEmptyCompleteRun(t *testing.T) {
	publisher := &stubPublisher{}
	instant := time.Date(2026, 10, 1, 12, 0, 0, 0, time.UTC)
	runner := New(testSource(), publisher, Options{Zones: []string{}, Interval: 15 * time.Minute, Now: func() time.Time { return instant }})
	result := runner.RunOnce(context.Background())
	if !result.Complete || len(result.Zones) != 0 {
		t.Fatalf("result = %+v", result)
	}
	if !reflect.DeepEqual(result.Zones, []ZoneResult{}) {
		t.Fatalf("zones = %#v, want an empty non-nil slice", result.Zones)
	}
}

// PM-06 (S1-S2): the automatic tick publishes through the scheduled seam and
// records no actor, because nobody asked for that run. A scheduled evaluation that
// carried an actor would claim an identity the automatic cycle never had.
func TestScheduledRunPublishesThroughTheScheduledSeamAndNamesNoActor(t *testing.T) {
	publisher := &stubPublisher{}
	runner, _ := newTestRunner(publisher, "05101", "05109")

	result := runner.RunOnce(context.Background())
	if !result.Complete {
		t.Fatalf("result = %+v", result)
	}
	if publisher.calls != 2 || len(publisher.manual) != 0 || len(publisher.actors) != 0 {
		t.Fatalf("published %d zones, manual=%v actors=%v; the automatic tick must use the scheduled seam only", publisher.calls, publisher.manual, publisher.actors)
	}
}

// PM-06 (S1-S2): a manual run publishes through the manual seam and hands it the
// verified subject the API gate proved. The actor is never read off the request:
// the request's descriptive ActorID still reads "cycle-scheduler" and the persisted
// origin is manual.
func TestManualRunPublishesTheVerifiedActorThroughTheManualSeam(t *testing.T) {
	writer := &recordingWriter{}
	publisher := &service.Publisher{
		Provider:   source.NewFixtureProvider(),
		Classifier: classify.NewAcademicRuleV1(),
		Store:      writer,
	}
	instant := time.Date(2026, 10, 1, 12, 0, 0, 0, time.UTC)
	runner := New(source.NewFixtureProvider(), publisher, Options{
		Zones:    []string{"05101", "05109"},
		Interval: 15 * time.Minute,
		Now:      func() time.Time { return instant },
	})

	result := runner.RunManual(context.Background(), "operator-ana")
	if !result.Complete {
		t.Fatalf("result = %+v", result)
	}
	if writer.manual != 2 || writer.scheduled != 0 || writer.completions != 0 {
		t.Fatalf("manual=%d scheduled=%d completions=%d, want the manual seam twice and no job completion", writer.manual, writer.scheduled, writer.completions)
	}
	for _, actor := range writer.actors {
		if actor != "operator-ana" {
			t.Fatalf("persisted actor %q, want the verified subject %q", actor, "operator-ana")
		}
	}
	if writer.request.ActorID != "cycle-scheduler" {
		t.Fatalf("the request's descriptive actor changed to %q; it must never be the provenance", writer.request.ActorID)
	}
	if writer.assessment.RiskLevel != string(classify.LevelMedio) || writer.assessment.Policy == nil {
		t.Fatalf("the manual path skipped the shared assessment checks: %+v", writer.assessment)
	}
}

// PM-06: a manual run that cannot name its operator fails closed before any zone
// is published or any row is written. An empty or whitespace-only actor is not an
// identity, and the freshness state records the refusal instead of a completed run.
func TestManualRunWithoutAVerifiedActorPublishesNothing(t *testing.T) {
	for _, actor := range []string{"", "   ", "\t\n "} {
		t.Run("actor "+strconv.Quote(actor), func(t *testing.T) {
			publisher := &stubPublisher{}
			runner, _ := newTestRunner(publisher)

			result := runner.RunManual(context.Background(), actor)
			if result.Complete {
				t.Fatalf("a manual run with no operator reported itself complete: %+v", result)
			}
			if publisher.calls != 0 {
				t.Fatalf("a manual run with no operator published %d zones", publisher.calls)
			}
			if len(result.Zones) != 1 || !strings.Contains(result.Zones[0].Error, "verified") {
				t.Fatalf("the refusal does not name the missing identity: %+v", result.Zones)
			}
			statuses := runner.Statuses()
			if len(statuses) != 1 || statuses[0].Complete {
				t.Fatalf("the refusal was not recorded in the freshness state: %+v", statuses)
			}
		})
	}
}
