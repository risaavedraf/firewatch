package cycle

import (
	"context"
	"reflect"
	"testing"
	"time"

	v1 "firewatch.local/contracts/events/v1"
	"firewatch.local/contracts/geo"
	"firewatch.local/risk/internal/classify"
	"firewatch.local/risk/internal/repository"
	"firewatch.local/risk/internal/service"
	"firewatch.local/risk/internal/source"
	"firewatch.local/risk/internal/zones"
)

// inheritedZone is the zone the wired risk process configures the cycle with
// today: cycleZones falls back to it when FIREWATCH_CYCLE_ZONES is unset, and it
// is the legacy demo row of migration 004 - kind 'demo', no geometry - which no
// commune of the catalogue answers to.
const inheritedZone = "valparaiso-demo"

// catalogueCodes is the commune catalogue a cycle must cover, read from the
// versioned geographic asset by the test itself rather than through the code under
// test: an expectation derived from the implementation would pass whatever the
// implementation published.
func catalogueCodes(t *testing.T) []string {
	t.Helper()
	parsed, err := zones.ParseComunas(geo.ComunasGeoJSON)
	if err != nil {
		t.Fatalf("read the commune catalogue: %v", err)
	}
	codes := make([]string, 0, len(parsed))
	for _, zone := range parsed {
		codes = append(codes, zone.Code)
	}
	if len(codes) < 2 {
		t.Fatalf("the catalogue reports %d commune(s), want the seeded catalogue: a single-zone catalogue would make this test vacuous", len(codes))
	}
	return codes
}

// zoneIDs is the publication order of a run, so two runs can be compared without
// comparing their timestamps.
func zoneIDs(results []ZoneResult) []string {
	ids := make([]string, 0, len(results))
	for _, result := range results {
		ids = append(ids, result.ZoneID)
	}
	return ids
}

// S12.1 (T3) RED: the manual trigger used to publish the single inherited zone.
//
// The wired process hands the cycle one zone - the inherited demo row - so a
// manual run persisted a batch for a zone with no geometry. The run answered 200
// and reported complete, and the map, which draws the catalogue communes, changed
// in nothing: a success nobody can see. The manual trigger must cover the same
// zone set the automatic tick covers, which is the catalogue.
func TestManualRunPublishesTheCatalogueInsteadOfTheInheritedZone(t *testing.T) {
	catalogue := catalogueCodes(t)
	publisher := &stubPublisher{}
	runner, _ := newTestRunner(publisher, inheritedZone)

	result := runner.RunManual(context.Background(), "operator-ana")
	if !result.Complete {
		t.Fatalf("manual run = %+v", result)
	}
	if len(result.Zones) < len(catalogue) {
		t.Fatalf("the manual run published %d zone(s), want the catalogue (%d)", len(result.Zones), len(catalogue))
	}
	published := make(map[string]bool, len(result.Zones))
	for _, zone := range result.Zones {
		if !zone.Published {
			t.Errorf("zone %q was not published: %+v", zone.ZoneID, zone)
		}
		published[zone.ZoneID] = true
	}
	for _, code := range catalogue {
		if !published[code] {
			t.Errorf("the manual run published no batch for catalogue commune %q: the map cannot show a zone nobody evaluated", code)
		}
	}
	if !published[inheritedZone] {
		t.Errorf("the inherited zone %q stopped being published: the legacy read and the load script still request it", inheritedZone)
	}
}

// S12.1 (T3) PRESERVE: the two entry points publish the same coverage.
//
// The manual trigger must not be a special case that happens to be wider: the one
// run loop both entry points share is what keeps "the manual run covers the
// catalogue" and "the automatic run covers the catalogue" from becoming two
// statements that can drift. The origin still comes from the seam - the automatic
// tick records no actor and never reaches the manual one - and the manual run names
// the verified operator for every zone it published.
func TestAutomaticTickAndManualRunPublishTheSameZoneCoverage(t *testing.T) {
	catalogue := catalogueCodes(t)

	scheduledPublisher := &stubPublisher{}
	scheduledRunner, _ := newTestRunner(scheduledPublisher, inheritedZone)
	scheduled := scheduledRunner.RunOnce(context.Background())

	manualPublisher := &stubPublisher{}
	manualRunner, _ := newTestRunner(manualPublisher, inheritedZone)
	manual := manualRunner.RunManual(context.Background(), "operator-ana")

	for _, tc := range []struct {
		name   string
		result RunResult
		zones  []string
	}{
		{"automatic tick", scheduled, scheduledPublisher.zones},
		{"manual run", manual, manualPublisher.zones},
	} {
		if !tc.result.Complete {
			t.Fatalf("%s = %+v", tc.name, tc.result)
		}
		if want := len(catalogue) + 1; len(tc.zones) != want {
			t.Fatalf("%s published %d zone(s), want the catalogue plus the configured zone (%d)", tc.name, len(tc.zones), want)
		}
	}
	if !reflect.DeepEqual(zoneIDs(manual.Zones), zoneIDs(scheduled.Zones)) {
		t.Fatalf("the manual run published %v and the automatic tick %v: one coverage, not two", zoneIDs(manual.Zones), zoneIDs(scheduled.Zones))
	}
	// The automatic tick publishes through the scheduled seam only, and records no
	// actor, because nobody asked for that run.
	if len(scheduledPublisher.manual) != 0 || len(scheduledPublisher.actors) != 0 {
		t.Fatalf("the automatic tick reached the manual seam: manual=%v actors=%v", scheduledPublisher.manual, scheduledPublisher.actors)
	}
	for _, origin := range scheduledPublisher.sources {
		if origin != "scheduler" {
			t.Fatalf("the automatic tick published a zone through the %q seam", origin)
		}
	}
	// The manual run publishes through the manual seam only, and every zone carries
	// the subject the API gate proved.
	if len(manualPublisher.manual) != len(manualPublisher.zones) {
		t.Fatalf("the manual run reached the scheduled seam for %d zone(s)", len(manualPublisher.zones)-len(manualPublisher.manual))
	}
	for _, actor := range manualPublisher.actors {
		if actor != "operator-ana" {
			t.Fatalf("a zone was published with actor %q, want the verified subject %q", actor, "operator-ana")
		}
	}
}

// seamPublication is one persisted batch as the seam that stored it proves it. The
// seam is recorded by name - Publish, PublishScheduled or PublishManual - so the
// assertion is about which storage contract the runner chose, not about a value the
// fake could have invented.
type seamPublication struct {
	zone  string
	seam  string
	actor string
}

// seamWriter is the whole persistence contract of the publication path in memory,
// so a run over the real Publisher reaches a store that records the zone, the seam
// and the actor of every publication.
type seamWriter struct {
	publications []seamPublication
	assessment   repository.Assessment
}

func (w *seamWriter) Publish(_ context.Context, request v1.Event, assessment repository.Assessment) error {
	w.publications = append(w.publications, seamPublication{zone: request.ZoneID, seam: "Publish"})
	w.assessment = assessment
	return nil
}

func (w *seamWriter) PublishScheduled(_ context.Context, request v1.Event, assessment repository.Assessment) error {
	w.publications = append(w.publications, seamPublication{zone: request.ZoneID, seam: "PublishScheduled"})
	w.assessment = assessment
	return nil
}

func (w *seamWriter) PublishManual(_ context.Context, request v1.Event, assessment repository.Assessment, actor string) error {
	w.publications = append(w.publications, seamPublication{zone: request.ZoneID, seam: "PublishManual", actor: actor})
	w.assessment = assessment
	return nil
}

// seamCount is how many publications went through seam.
func (w *seamWriter) seamCount(seam string) int {
	count := 0
	for _, publication := range w.publications {
		if publication.seam == seam {
			count++
		}
	}
	return count
}

// realPublisherRunner wires the production path over the fixture - the shipped rule
// classifier, the real publication seam and an in-memory store - exactly as the
// process wires it, with the inherited demo row as its only configured zone.
func realPublisherRunner(t *testing.T, writer *seamWriter) *Runner {
	t.Helper()
	instant := time.Date(2026, 10, 1, 12, 0, 0, 0, time.UTC)
	publisher := &service.Publisher{
		Provider:   source.NewFixtureProvider(),
		Classifier: classify.NewAcademicRuleV1(),
		Store:      writer,
	}
	return New(source.NewFixtureProvider(), publisher, Options{
		Zones:    []string{inheritedZone},
		Interval: 15 * time.Minute,
		Now:      func() time.Time { return instant },
	})
}

// S12.2 (T3) PRESERVE: the manual run persists every zone of the catalogue through
// the manual seam, carrying the verified subject, and reports no job completion. A
// wider coverage must not be a weaker one: the shared ingest, validation,
// classification and policy checks still ran for the whole set, which is what the
// persisted assessment of the last zone proves.
func TestManualRunPersistsEveryCatalogueZoneThroughTheManualSeam(t *testing.T) {
	writer := &seamWriter{}
	result := realPublisherRunner(t, writer).RunManual(context.Background(), "operator-ana")
	if !result.Complete {
		t.Fatalf("result = %+v", result)
	}
	if want := len(catalogueCodes(t)) + 1; len(writer.publications) != want {
		t.Fatalf("persisted %d batch(es), want one per zone of the coverage (%d)", len(writer.publications), want)
	}
	if got := writer.seamCount("PublishManual"); got != len(writer.publications) {
		t.Fatalf("%d of %d batches bypassed the manual seam", len(writer.publications)-got, len(writer.publications))
	}
	if got := writer.seamCount("PublishScheduled"); got != 0 {
		t.Fatalf("%d batch(es) were recorded as an automatic evaluation by a manual run", got)
	}
	for _, publication := range writer.publications {
		if publication.actor != "operator-ana" {
			t.Errorf("zone %q was recorded with actor %q, want the verified subject", publication.zone, publication.actor)
		}
	}
	if writer.assessment.RiskLevel != string(classify.LevelMedio) || writer.assessment.Policy == nil {
		t.Fatalf("the manual path skipped the shared assessment checks: %+v", writer.assessment)
	}
}

// S12.1 (T3) PRESERVE: the automatic tick covers the catalogue and records the
// scheduled origin. Cadence is the scheduler's business and is pinned by
// runner_cadence_test.go; what this asserts is that making the manual run wider did
// not turn the scheduled path into a manual one.
func TestAutomaticTickPersistsTheCatalogueThroughTheScheduledSeam(t *testing.T) {
	writer := &seamWriter{}
	result := realPublisherRunner(t, writer).RunOnce(context.Background())
	if !result.Complete {
		t.Fatalf("result = %+v", result)
	}
	if want := len(catalogueCodes(t)) + 1; len(writer.publications) != want {
		t.Fatalf("persisted %d batch(es), want one per zone of the coverage (%d)", len(writer.publications), want)
	}
	if got := writer.seamCount("PublishScheduled"); got != len(writer.publications) {
		t.Fatalf("%d of %d batches did not use the scheduled seam", len(writer.publications)-got, len(writer.publications))
	}
	if got := writer.seamCount("Publish"); got != 0 {
		t.Fatalf("%d batch(es) settled a job: an automatic cycle is not a job", got)
	}
	for _, publication := range writer.publications {
		if publication.actor != "" {
			t.Errorf("zone %q recorded the actor %q: nobody asked for an automatic run", publication.zone, publication.actor)
		}
	}
}

// S12.1 (T3): the rule itself, without a runner. A configured list narrows the
// catalogue; it never replaces it, except where it names communes, which is the
// narrowing an operator asks for.
func TestCoverageZonesNarrowsTheCatalogueWithoutReplacingIt(t *testing.T) {
	catalogue := []string{"05101", "05109", "05201"}
	for _, tc := range []struct {
		name       string
		configured []string
		want       []string
	}{
		{
			name:       "no configured zone publishes nothing",
			configured: nil,
			want:       nil,
		},
		{
			name:       "a configured commune is published verbatim",
			configured: []string{"05109"},
			want:       []string{"05109"},
		},
		{
			name:       "the configured order is kept",
			configured: []string{"05201", "05101"},
			want:       []string{"05201", "05101"},
		},
		{
			name:       "the inherited demo row publishes the whole catalogue",
			configured: []string{inheritedZone},
			want:       []string{"05101", "05109", "05201", inheritedZone},
		},
		{
			name:       "a configured commune keeps the inherited row next to it",
			configured: []string{inheritedZone, "05101"},
			want:       []string{inheritedZone, "05101"},
		},
	} {
		t.Run(tc.name, func(t *testing.T) {
			if got := coverageZones(tc.configured, catalogue); !reflect.DeepEqual(got, tc.want) {
				t.Fatalf("coverageZones(%v) = %v, want %v", tc.configured, got, tc.want)
			}
		})
	}
}
