package source

import (
	"context"
	"fmt"
	"strings"
	"time"

	observations "firewatch.local/contracts/observations/v1"
)

// SyntheticScenario describes a demonstration, not a scientific risk estimate.
// Profiles specify related environmental inputs rather than arbitrary random
// values. Classification is left to the configured classifier, never this label.
type SyntheticScenario struct {
	ID          string `json:"id"`
	Description string `json:"description"`
}

// SyntheticScenarios returns a stable catalog copy. Missing observations and an
// unfinished retrieval are separate cases: only the latter declares incomplete
// provenance and must be refused before an assessment is stored.
func SyntheticScenarios() []SyntheticScenario {
	return []SyntheticScenario{
		{"mild", "Mild temperature, humid air and light wind; synthetic demonstration only."},
		{"mixed", "Moderate temperature, humidity and wind; synthetic demonstration only."},
		{"dry-windy", "Hot, dry and windy conditions; synthetic demonstration only."},
		{"missing-humidity", "Humidity absent; do not interpret missing input as low danger."},
		{"stale", "Observations seven hours older than the evaluation instant."},
		{"partial-retrieval", "An unfinished retrieval that must not be published as a completed assessment."},
	}
}

// SyntheticProvider generates one coherent profile for one demonstration zone.
// Its immutable configuration contains an explicit evaluation instant: neither
// the system clock nor random state can change a replay. Publisher selects it
// for scenario-bearing requests; legacy requests keep the configured provider.
type SyntheticProvider struct {
	scenarioID  string
	zone        string
	evaluatedAt time.Time
}

// NewSyntheticProvider rejects unknown profiles and absent scope/time before
// producing data. Zone identifiers are demo labels, not spatial measurements;
// transport must still apply its own supported-zone allowlist.
func NewSyntheticProvider(scenarioID, zone string, evaluatedAt time.Time) (SyntheticProvider, error) {
	known := false
	for _, scenario := range SyntheticScenarios() {
		if scenario.ID == scenarioID {
			known = true
			break
		}
	}
	if !known {
		return SyntheticProvider{}, fmt.Errorf("unknown synthetic scenario %q", scenarioID)
	}
	if strings.TrimSpace(zone) == "" {
		return SyntheticProvider{}, fmt.Errorf("synthetic scenario requires a zone")
	}
	if evaluatedAt.IsZero() {
		return SyntheticProvider{}, fmt.Errorf("synthetic scenario requires an evaluation instant")
	}
	return SyntheticProvider{scenarioID: scenarioID, zone: zone, evaluatedAt: evaluatedAt.UTC()}, nil
}

// Describe marks this as private demonstration content, never an official
// observational feed. Synthetic=true remains the authority for the demo flag.
func (p SyntheticProvider) Describe() observations.SourceDescriptor {
	return observations.SourceDescriptor{
		ID:               "synthetic-" + p.scenarioID,
		DisplayName:      "Synthetic scenario: " + p.scenarioID,
		Kind:             observations.SourceKindFile,
		Origin:           observations.OriginClientPrivate,
		Endpoint:         "builtin://synthetic-scenarios/v1/" + p.scenarioID,
		License:          "N/A (synthetic demonstration data)",
		Attribution:      "FireWatch synthetic demonstration; no real observations or official source.",
		Variables:        observations.VariableNames(),
		GeoCoverage:      "Synthetic inputs labeled for demo zone " + p.zone + "; no measured spatial coverage",
		TemporalCoverage: "Explicit evaluation instant; stale profile uses a seven-hour lag",
		Cadence:          "manual",
		Purpose:          "Reproducible demonstration and software regression testing, not scientific validation",
		Priority:         100,
		Synthetic:        true,
	}
}

// The declared domain of the artifact every synthetic scenario is scored by, and
// the two mapping constraints that narrow it for a scenario profile.
//
// The artifact is backend/services/inference/testdata/synthetic-demonstration-v1.json
// and its `features` table declares, per feature and in that feature's own unit:
//
//	temp_max       degC   [5.7, 36.3]
//	temp_min       degC   [-4.7, 22.9]
//	humidity_rel   %      [35.7, 100.0]
//	wind_speed     m/s    [0.28, 9.82]
//	wind_dir       deg    [0.0, 360.0]
//	precip_sum     mm     [0.0, 40.86]
//	radiation_sol  W/m2   [0.0, 480.0]
//
// The inference service refuses a sample outside that domain with code
// "out_of_range", and that refusal is correct: the guard is what keeps the model
// from extrapolating, and nothing here weakens or bypasses it. A profile that
// leaves the domain is therefore a defect in the demonstration - every cycle of
// that scenario becomes unpublishable - so the constants below state the interval
// a profile may use. Two constraints narrow it below any single feature's range:
//
//   - temperature: ONE scenario temperature feeds BOTH temp_max and temp_min (the
//     profile holds a single instant, so it is the day's maximum and its minimum at
//     once), so it has to satisfy both declared ranges simultaneously: [5.7, 22.9]
//     degC, the intersection of temp_max's [5.7, 36.3] and temp_min's [-4.7, 22.9].
//   - wind: a scenario states km/h while the artifact declares wind_speed in m/s
//     (internal/classify's mapping divides by 3.6), so [0.28, 9.82] m/s is
//     [1.008, 35.352] km/h. The 45 km/h a profile used to carry is 12.5 m/s and is
//     outside the domain for exactly this reason.
//
// wind_dir, precip_sum and radiation_sol have no synthetic reading: they travel to
// the model as explicit nulls that the artifact imputes, so their ranges bound no
// profile here.
const (
	// ScenarioTemperatureFloorC and ScenarioTemperatureCeilingC are the interval a
	// scenario temperature may state, in degC, inside the range both temp_max and
	// temp_min accept.
	ScenarioTemperatureFloorC   = 5.7
	ScenarioTemperatureCeilingC = 22.9
	// ScenarioHumidityFloorPct and ScenarioHumidityCeilingPct are humidity_rel's
	// declared range, in percent.
	ScenarioHumidityFloorPct   = 35.7
	ScenarioHumidityCeilingPct = 100.0
	// ScenarioWindFloorKmh and ScenarioWindCeilingKmh are wind_speed's declared
	// range, stated in the unit a scenario carries: 0.28 m/s and 9.82 m/s.
	ScenarioWindFloorKmh   = 1.008
	ScenarioWindCeilingKmh = 35.352
)

// scenarioValues returns the five values of one scenario profile, in the order
// temperature C, humidity %, wind km/h, vegetation %, historical count.
//
// There is deliberately NO default tuple. A scenario that is not listed here has no
// values at all, so it is refused instead of silently scoring another scenario's
// numbers: that default is how dry-windy, missing-humidity, stale and
// partial-retrieval came to carry 32 degC, 18 % and 45 km/h, all three outside the
// artifact's declared domain.
//
// Every tuple below is inside the domain documented above, so each scenario's only
// defect is the one it names: the absent humidity, the seven-hour lag, the
// unfinished retrieval. Values remain explicitly demonstration data - not calibrated,
// not fitted, not a measurement of any place on any day.
func scenarioValues(scenarioID string) ([5]float64, bool) {
	switch scenarioID {
	case "mild":
		// The ordinary case, and the only profile that already fitted: mild
		// temperature, humid air, a light breeze.
		return [5]float64{16, 75, 5, 20, 0}, true
	case "mixed":
		// Moderate temperature below temp_min's ceiling, with humidity and wind
		// mid-domain: 20 degC, 45 %, 25 km/h.
		return [5]float64{20, 45, 25, 55, 3}, true
	case "dry-windy":
		// The driest and windiest corner the artifact actually knows, not a claim about
		// conditions it never saw: humidity just above its floor, wind just inside its
		// ceiling and temperature just under the shared temperature ceiling. The other
		// two inputs describe the fuel the rule reads - cover at the rule's saturating
		// density and a fire history at its saturating count - because the domain caps
		// the weather terms low enough that nothing less reaches the high band.
		return [5]float64{22.8, 35.8, 35.0, 70, 5}, true
	case "missing-humidity":
		// A complete acquisition of an incomplete observation: the tuple is in the
		// domain (including the humidity Fetch omits), so absence is its only defect.
		return [5]float64{18, 55, 12, 35, 2}, true
	case "stale":
		// Same profile family, seven hours older than the evaluation instant: the lag
		// is its only defect.
		return [5]float64{17, 70, 8, 25, 1}, true
	case "partial-retrieval":
		// In-domain values whose only defect is the provenance Fetch marks incomplete.
		return [5]float64{19, 65, 14, 30, 2}, true
	}
	return [5]float64{}, false
}

// Fetch emits new records on every call, honoring the same closed-window
// semantics as FixtureProvider. Missing humidity is a complete acquisition of
// an incomplete observation; partial-retrieval represents acquisition failure.
func (p SyntheticProvider) Fetch(ctx context.Context, window observations.Window) (observations.ObservationSet, error) {
	if err := ctx.Err(); err != nil {
		return observations.ObservationSet{}, err
	}
	if _, err := NewSyntheticProvider(p.scenarioID, p.zone, p.evaluatedAt); err != nil {
		return observations.ObservationSet{}, err
	}
	// Values are deliberately explicit and related, not calibrated or fitted, and
	// every profile comes from scenarioValues: no scenario inherits another's numbers
	// by omission, and no profile leaves the artifact's declared domain.
	values, known := scenarioValues(p.scenarioID)
	if !known {
		// NewSyntheticProvider already refuses an unknown scenario. This keeps the
		// absence of a default tuple real rather than aspirational: a catalog entry
		// added without values fails here instead of publishing another scenario's
		// conditions.
		return observations.ObservationSet{}, fmt.Errorf("unknown synthetic scenario %q", p.scenarioID)
	}
	observedAt := p.evaluatedAt
	if p.scenarioID == "stale" {
		observedAt = observedAt.Add(-7 * time.Hour)
	}
	descriptor := p.Describe()
	variables := observations.VariableNames()
	units := [...]string{"C", "%", "km/h", "%", "count"}
	records := make([]observations.Observation, 0, len(variables))
	for index, variable := range variables {
		if p.scenarioID == "missing-humidity" && variable == observations.VariableHumidity {
			continue
		}
		if !window.From.IsZero() && observedAt.Before(window.From) {
			continue
		}
		if !window.To.IsZero() && observedAt.After(window.To) {
			continue
		}
		records = append(records, observations.Observation{
			SourceID: descriptor.ID, Variable: variable, ZoneID: p.zone, ObservedAt: observedAt,
			Value: values[index], Unit: units[index], Quality: observations.QualityEstimated,
		})
	}
	digest, err := RecordsHash(records)
	if err != nil {
		return observations.ObservationSet{}, err
	}
	provenance := ProvenanceFrom(descriptor)
	provenance.QueryFingerprint = descriptor.Endpoint + "?zone=" + p.zone + "&evaluated_at=" + p.evaluatedAt.Format(time.RFC3339Nano)
	provenance.RetrievedAt = p.evaluatedAt
	provenance.CutoffAt = observedAt
	provenance.Format = "builtin"
	provenance.Records = len(records)
	provenance.NormalizedSHA256 = digest
	provenance.Complete = p.scenarioID != "partial-retrieval"
	return observations.ObservationSet{Window: window, Records: records, Provenance: provenance}, nil
}
