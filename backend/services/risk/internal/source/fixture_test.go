package source

import (
	"testing"

	observations "firewatch.local/contracts/observations/v1"
)

// artifactDomain is the declared domain of the artifact the demonstration serves,
// version "synthetic-provenance-rehearsal-v1", one entry per feature it asks for.
//
// The numbers are copied from the artifact's own `features[].min`/`features[].max`
// because the artifact is a local, regenerable product under `training/out/`
// (gitignored, never versioned) and a Go test cannot import it. Copying them is
// what lets this test fail when the sample drifts out of the domain: the
// inference service refuses such a sample with `out_of_range`, and every cycle
// then publishes nothing at all.
//
// Loosening these numbers to make the sample fit would defeat the test. The
// artifact declining inputs it never saw is the behaviour being protected.
var artifactDomain = map[string]struct {
	min float64
	max float64
}{
	"temp_max":      {min: 5.7, max: 36.3},
	"temp_min":      {min: -4.7, max: 22.9},
	"humidity_rel":  {min: 35.7, max: 100},
	"wind_speed":    {min: 0.28, max: 9.82}, // m/s, the unit the artifact declares
	"wind_dir":      {min: 0, max: 360},
	"precip_sum":    {min: 0, max: 40.86},
	"radiation_sol": {min: 0, max: 480},
}

// TestSampleStaysInsideTheArtifactDeclaredDomain protects the demonstration's
// only working classification path: the sample is the vector `risk` sends to the
// artifact, so a value of it that leaves the artifact's declared domain turns
// every cycle into a refused sample and a published batch that never updates.
//
// The sample holds one instant, so the daily maximum and the daily minimum the
// aggregate derives from it are the same number: the temperature reading has to
// satisfy BOTH declared ranges, and the narrower one is temp_min.
func TestSampleStaysInsideTheArtifactDeclaredDomain(t *testing.T) {
	values := make(map[string]float64, len(ReadingVariableNames()))
	for _, record := range FixtureRecords() {
		values[record.Variable] = record.Value
	}

	// The mapping is the same one the model request builds: the artifact's
	// wind_speed is declared in m/s while the sample publishes km/h, so the
	// conversion happens here rather than being assumed.
	features := map[string]float64{
		// One instant stands in for both extremes of the day those aggregates are
		// cut from, which is why the value is checked against both ranges.
		"temp_max":      values[observations.VariableTemperature],
		"temp_min":      values[observations.VariableTemperature],
		"humidity_rel":  values[observations.VariableHumidity],
		"wind_speed":    values[observations.VariableWind] / 3.6,
		"wind_dir":      values[VariableWindDirection],
		"precip_sum":    values[VariablePrecipitation],
		"radiation_sol": values[VariableRadiation],
	}

	for feature, domain := range artifactDomain {
		value, seen := features[feature]
		if !seen {
			t.Fatalf("the sample does not declare %s, which the artifact requires", feature)
		}
		if value < domain.min || value > domain.max {
			t.Errorf("the sample's %s is %v, outside the artifact's declared [%v, %v]: the inference service would refuse every cycle with out_of_range",
				feature, value, domain.min, domain.max)
		}
	}
}
