package source_test

import (
	"context"
	"errors"
	"math"
	"reflect"
	"testing"
	"time"

	observations "firewatch.local/contracts/observations/v1"
	"firewatch.local/risk/internal/source"
)

func TestSyntheticScenariosAreCoherentAndReproducible(t *testing.T) {
	instant := time.Date(2026, 10, 13, 12, 0, 0, 0, time.UTC)
	catalog := source.SyntheticScenarios()
	wantIDs := []string{"mild", "mixed", "dry-windy", "missing-humidity", "stale", "partial-retrieval"}
	var ids []string
	for _, entry := range catalog {
		ids = append(ids, entry.ID)
	}
	if !reflect.DeepEqual(ids, wantIDs) {
		t.Fatalf("catalog IDs = %v, want %v", ids, wantIDs)
	}
	for _, id := range wantIDs {
		t.Run(id, func(t *testing.T) {
			provider, err := source.NewSyntheticProvider(id, "05101", instant)
			if err != nil {
				t.Fatal(err)
			}
			descriptor := provider.Describe()
			if !descriptor.Synthetic || descriptor.ID == "" || descriptor.Attribution == "" || descriptor.License == "" {
				t.Fatalf("missing synthetic traceability: %+v", descriptor)
			}
			registry := source.NewRegistry()
			if err := registry.Register(provider); err != nil {
				t.Fatalf("register: %v", err)
			}
			first, err := provider.Fetch(context.Background(), observations.Window{})
			if err != nil {
				t.Fatal(err)
			}
			second, err := provider.Fetch(context.Background(), observations.Window{})
			if err != nil {
				t.Fatal(err)
			}
			if !reflect.DeepEqual(first, second) {
				t.Fatal("same inputs produced different observations/provenance")
			}
			digest, err := source.RecordsHash(first.Records)
			if err != nil || digest != first.Provenance.NormalizedSHA256 {
				t.Fatalf("hash mismatch: %v", err)
			}
			if first.Provenance.SourceID != descriptor.ID || !first.Provenance.Synthetic || !first.Provenance.RetrievedAt.Equal(instant) || first.Provenance.Records != len(first.Records) || first.Provenance.QueryFingerprint == "" {
				t.Fatalf("invalid provenance: %+v", first.Provenance)
			}
			if first.Provenance.PayloadSHA256 != "" || first.Provenance.HTTPStatus != 0 {
				t.Fatal("invented network evidence")
			}
			if first.Provenance.Complete != (id != "partial-retrieval") {
				t.Fatal("incorrect retrieval completeness")
			}
			wantCount := 5
			if id == "missing-humidity" {
				wantCount = 4
			}
			if len(first.Records) != wantCount {
				t.Fatalf("records = %d, want %d", len(first.Records), wantCount)
			}
			seen := map[string]bool{}
			units := map[string]string{observations.VariableTemperature: "C", observations.VariableHumidity: "%", observations.VariableWind: "km/h", observations.VariableVegetation: "%", observations.VariableHistoricalFires: "count"}
			observedAt := instant
			if id == "stale" {
				observedAt = instant.Add(-7 * time.Hour)
			}
			for _, record := range first.Records {
				if seen[record.Variable] || units[record.Variable] == "" || units[record.Variable] != record.Unit {
					t.Fatalf("invalid variable/unit: %+v", record)
				}
				seen[record.Variable] = true
				if record.ZoneID != "05101" || record.SourceID != descriptor.ID || !record.ObservedAt.Equal(observedAt) || record.Quality != observations.QualityEstimated || math.IsNaN(record.Value) || math.IsInf(record.Value, 0) {
					t.Fatalf("invalid synthetic observation: %+v", record)
				}
				if (record.Variable == observations.VariableHumidity || record.Variable == observations.VariableVegetation) && (record.Value < 0 || record.Value > 100) {
					t.Fatal("percentage outside demo domain")
				}
				if (record.Variable == observations.VariableWind || record.Variable == observations.VariableHistoricalFires) && record.Value < 0 {
					t.Fatal("negative wind/fire count")
				}
			}
			if !first.Provenance.CutoffAt.Equal(observedAt) {
				t.Fatal("cutoff does not describe observation instant")
			}
			if id == "missing-humidity" && seen[observations.VariableHumidity] {
				t.Fatal("missing humidity silently replaced")
			}
			// Returned data and catalog entries must not mutate the next retrieval.
			first.Records[0].Value = 999
			third, err := provider.Fetch(context.Background(), observations.Window{})
			if err != nil || !reflect.DeepEqual(second, third) {
				t.Fatal("caller mutated provider state")
			}
		})
	}
	catalog[0].ID = "corrupted"
	if source.SyntheticScenarios()[0].ID != "mild" {
		t.Fatal("caller mutated catalog")
	}
}

// artifactDeclaredDomain is the declared domain of the artifact that scores every
// synthetic scenario, one entry per feature it asks for and in that feature's own
// unit, copied from
// backend/services/inference/testdata/synthetic-demonstration-v1.json (`features`).
//
// The numbers are copied rather than read because this is an external test package
// and the artifact belongs to the inference service: importing its fixture would
// make the two services share a test file, which is the coupling the deployment
// deliberately avoids. The copy is still the authority here, so loosening a number
// to make a scenario fit cannot pass unnoticed - the inference service would keep
// refusing the sample with `out_of_range` and every cycle of that scenario would
// publish nothing, which is the defect this test exists to stop recurring.
var artifactDeclaredDomain = map[string]struct {
	min float64
	max float64
}{
	"temp_max":      {min: 5.7, max: 36.3},
	"temp_min":      {min: -4.7, max: 22.9},
	"humidity_rel":  {min: 35.7, max: 100.0},
	"wind_speed":    {min: 0.28, max: 9.82}, // m/s, the unit the artifact declares
	"wind_dir":      {min: 0.0, max: 360.0},
	"precip_sum":    {min: 0.0, max: 40.86},
	"radiation_sol": {min: 0.0, max: 480.0},
}

// TestSyntheticScenarioProfilesStayInsideTheArtifactDeclaredDomain protects the
// only publication path a demonstration has. A profile is the vector the model
// request is built from, so a profile value outside the artifact's declared domain
// turns every cycle of that scenario into a refused sample: the guard is correct,
// and the defect is here.
//
// The checks are deliberately two. The first pins the bounds a profile may state
// against the artifact's own numbers, so a bound loosened to accommodate an
// out-of-domain profile fails here instead of in a deployment. The second takes the
// observations the provider actually emits and maps them the way the model request
// does, so a value that leaves the domain anywhere along that path fails too.
func TestSyntheticScenarioProfilesStayInsideTheArtifactDeclaredDomain(t *testing.T) {
	// The shared bounds are the artifact's, narrowed by the two mapping constraints
	// documented in internal/source (one temperature feeds both temperature features;
	// the scenario wind is km/h while the artifact declares m/s). A bound that moved
	// away from them would let a profile the inference service refuses pass this test.
	for _, bound := range []struct {
		name string
		got  float64
		want float64
	}{
		{"source.ScenarioTemperatureFloorC", source.ScenarioTemperatureFloorC, artifactDeclaredDomain["temp_max"].min},
		{"source.ScenarioTemperatureCeilingC", source.ScenarioTemperatureCeilingC, artifactDeclaredDomain["temp_min"].max},
		{"source.ScenarioHumidityFloorPct", source.ScenarioHumidityFloorPct, artifactDeclaredDomain["humidity_rel"].min},
		{"source.ScenarioHumidityCeilingPct", source.ScenarioHumidityCeilingPct, artifactDeclaredDomain["humidity_rel"].max},
		{"source.ScenarioWindFloorKmh", source.ScenarioWindFloorKmh, artifactDeclaredDomain["wind_speed"].min * 3.6},
		{"source.ScenarioWindCeilingKmh", source.ScenarioWindCeilingKmh, artifactDeclaredDomain["wind_speed"].max * 3.6},
	} {
		if math.Abs(bound.got-bound.want) > 1e-9 {
			t.Fatalf("%s = %v, want the artifact's %v: a loosened bound lets a profile the inference service refuses pass this test", bound.name, bound.got, bound.want)
		}
	}

	instant := time.Date(2026, 10, 13, 12, 0, 0, 0, time.UTC)
	for _, scenario := range source.SyntheticScenarios() {
		t.Run(scenario.ID, func(t *testing.T) {
			provider, err := source.NewSyntheticProvider(scenario.ID, "05101", instant)
			if err != nil {
				t.Fatalf("the catalog lists %q and the provider refused it: %v", scenario.ID, err)
			}
			set, err := provider.Fetch(context.Background(), observations.Window{})
			if err != nil {
				t.Fatalf("fetch %q: %v", scenario.ID, err)
			}
			// The same mapping the model request applies: one retrieval instant is both
			// the day's maximum and its minimum, and the wind the scenario states in
			// km/h travels as wind_speed in m/s.
			features := make(map[string]float64, len(artifactDeclaredDomain))
			for _, record := range set.Records {
				switch record.Variable {
				case observations.VariableTemperature:
					features["temp_max"] = record.Value
					features["temp_min"] = record.Value
				case observations.VariableHumidity:
					features["humidity_rel"] = record.Value
				case observations.VariableWind:
					features["wind_speed"] = record.Value / 3.6
				}
			}
			// A scenario may omit a variable (missing-humidity is the only one that
			// does, and that omission is its declared defect), but it may not omit
			// everything: without the temperature and the wind there is no domain check
			// left to make.
			for _, required := range []string{"temp_max", "temp_min", "wind_speed"} {
				if _, sent := features[required]; !sent {
					t.Fatalf("%s sends no %s, so its profile cannot be checked against the domain", scenario.ID, required)
				}
			}
			if _, sent := features["humidity_rel"]; sent == (scenario.ID == "missing-humidity") {
				t.Fatalf("%s sends humidity = %v, want %v", scenario.ID, sent, scenario.ID != "missing-humidity")
			}
			// wind_dir, precip_sum and radiation_sol are not scenario readings: they
			// travel as explicit nulls the artifact imputes, so there is nothing here to
			// bound. Every feature the scenario does produce must be inside its range.
			for feature, domain := range artifactDeclaredDomain {
				value, sent := features[feature]
				if !sent {
					continue
				}
				if value < domain.min || value > domain.max {
					t.Errorf("%s sends %s = %v, outside the artifact's declared [%v, %v]: the inference service would refuse every %s cycle with out_of_range",
						scenario.ID, feature, value, domain.min, domain.max, scenario.ID)
				}
			}
		})
	}
}

func TestSyntheticProviderRejectsInvalidConfiguration(t *testing.T) {
	instant := time.Date(2026, 10, 13, 12, 0, 0, 0, time.UTC)
	for _, tc := range []struct {
		id, zone string
		at       time.Time
	}{
		{"not-a-scenario", "05101", instant}, {"", "05101", instant}, {"mild", "", instant}, {"mild", " ", instant}, {"mild", "05101", time.Time{}},
	} {
		t.Run(tc.id+"/"+tc.zone, func(t *testing.T) {
			if _, err := source.NewSyntheticProvider(tc.id, tc.zone, tc.at); err == nil {
				t.Fatal("invalid configuration accepted")
			}
		})
	}
	var zero source.SyntheticProvider
	if _, err := zero.Fetch(context.Background(), observations.Window{}); err == nil {
		t.Fatal("unconfigured provider accepted")
	}
}

func TestSyntheticProviderHonorsCancellationAndWindow(t *testing.T) {
	instant := time.Date(2026, 10, 13, 12, 0, 0, 0, time.UTC)
	provider, err := source.NewSyntheticProvider("mild", "05101", instant)
	if err != nil {
		t.Fatal(err)
	}
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	if _, err := provider.Fetch(ctx, observations.Window{}); !errors.Is(err, context.Canceled) {
		t.Fatalf("cancellation: %v", err)
	}
	for _, tc := range []struct {
		name   string
		window observations.Window
		count  int
	}{
		{"inclusive", observations.Window{From: instant, To: instant}, 5},
		{"after", observations.Window{From: instant.Add(time.Second)}, 0},
		{"before", observations.Window{To: instant.Add(-time.Second)}, 0},
	} {
		t.Run(tc.name, func(t *testing.T) {
			set, err := provider.Fetch(context.Background(), tc.window)
			if err != nil || len(set.Records) != tc.count || set.Window != tc.window || !set.Provenance.Complete || set.Provenance.Records != tc.count {
				t.Fatalf("window retrieval: %+v, %v", set, err)
			}
			hash, err := source.RecordsHash(set.Records)
			if err != nil || hash != set.Provenance.NormalizedSHA256 {
				t.Fatal("filtered hash mismatch")
			}
		})
	}
}
