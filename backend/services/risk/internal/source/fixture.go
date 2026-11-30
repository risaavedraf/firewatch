package source

import (
	"context"
	"time"

	observations "firewatch.local/contracts/observations/v1"
)

// SampleInstant is the fixed instant of the built-in sample. Holding it as a
// constant is what lets every fixture-based test be reproducible without a
// clock, including the classifier tests that must prove a missing input is never
// reported as low risk.
//
// The day is part of the sample's identity, not decoration. The readings history
// is append-only and idempotent by (zone, variable, instant): a stored reading at
// an instant already occupied is left untouched, by design, so a correction has
// to arrive at its own instant. Moving this constant when the sample's values
// change is therefore what makes the corrected sample the one the aggregates
// read, instead of a re-publication of the values an earlier sample left behind.
var SampleInstant = time.Date(2026, 10, 2, 15, 0, 0, 0, time.UTC)

// FixtureProvider serves a small synthetic sample.
//
// It exists so the whole contract can be exercised before any real data is
// downloaded: the provider registry, the traceability table, the precedence
// rule and the classifier all work against it. It is deliberately declared as a
// public official source of synthetic content so that the shape of a real
// descriptor is exercised, but its licence and attribution state plainly that it
// carries no real observations.
type FixtureProvider struct{}

// NewFixtureProvider returns the built-in sample provider.
func NewFixtureProvider() FixtureProvider { return FixtureProvider{} }

// Describe implements Provider.
func (FixtureProvider) Describe() observations.SourceDescriptor {
	return observations.SourceDescriptor{
		ID:          "fixture-sample",
		DisplayName: "Muestra sintética de demostración",
		Kind:        observations.SourceKindFile,
		Origin:      observations.OriginPublicOfficial,
		Endpoint:    "builtin://fixture-sample/sample-v2",
		License:     "N/A (datos sintéticos de demostración)",
		Attribution: "FireWatch (2026). Muestra sintética de demostración. No contiene observaciones reales.",
		Variables:   ReadingVariableNames(),
		// The coverage fields describe the synthetic sample honestly rather than
		// borrowing the coverage of a real dataset it does not contain.
		GeoCoverage:      "Región de Valparaíso (muestra sintética)",
		TemporalCoverage: "instante fijo de muestra",
		Cadence:          "manual",
		Purpose:          "Ejercitar el contrato de datos y el clasificador sin datos reales",
		// A high priority keeps the sample from ever outranking a real source
		// inside the same origin.
		Priority: 100,
		// The built-in sample contains no real observations: every value is
		// generated for demonstration. Declaring that on the descriptor is what
		// lets the publication path derive the persisted demo flag from the
		// provider instead of hardcoding it, and it flips to false the moment a
		// real source is registered here.
		Synthetic: true,
	}
}

// Fetch implements Provider. When the window is zero-valued the whole sample is
// returned; otherwise only records inside the window are returned. A window that
// contains no sample record is a successful, complete, empty retrieval - not an
// error - so callers must treat "no records" and "fetch failed" differently.
func (FixtureProvider) Fetch(ctx context.Context, window observations.Window) (observations.ObservationSet, error) {
	if err := ctx.Err(); err != nil {
		return observations.ObservationSet{}, err
	}
	records := FixtureRecords()
	if !window.From.IsZero() || !window.To.IsZero() {
		filtered := make([]observations.Observation, 0, len(records))
		for _, record := range records {
			if !window.From.IsZero() && record.ObservedAt.Before(window.From) {
				continue
			}
			if !window.To.IsZero() && record.ObservedAt.After(window.To) {
				continue
			}
			filtered = append(filtered, record)
		}
		records = filtered
	}

	digest, err := RecordsHash(records)
	if err != nil {
		return observations.ObservationSet{}, err
	}
	provenance := ProvenanceFrom(FixtureProvider{}.Describe())
	provenance.QueryFingerprint = "builtin:sample-v2"
	provenance.RetrievedAt = SampleInstant
	provenance.CutoffAt = SampleInstant
	provenance.Format = "builtin"
	provenance.Records = len(records)
	provenance.NormalizedSHA256 = digest
	// No payload was transferred, so PayloadSHA256 stays empty and HTTPStatus is
	// not applicable; both are documented on the contract rather than faked.
	provenance.Complete = true

	return observations.ObservationSet{
		Window:     window,
		Records:    records,
		Provenance: provenance,
	}, nil
}

// FixtureRecords returns the synthetic sample, one observation per variable the
// readings history stores. Values and units are fixed so a test can assert an
// exact classification and an exact aggregate.
//
// IT IS DEMONSTRATION DATA. Every value below was invented so the pipeline has
// something to carry; none of them observes anything. It exists to exercise the
// path end to end - source descriptor, validation, readings history, the daily
// aggregates, the model request and the published band - and nothing else. It is
// not a measurement of any place on any day, it supports no claim about fire
// risk, and the descriptor's Synthetic flag is what carries that fact into every
// publication derived from it.
//
// The values are a plausible spring day in the Valparaíso region (mild
// temperature, moderate humidity, a breeze, a bright sky and a dry week) and they
// are chosen to stay inside the declared domain of the artifact the demonstration
// serves, version synthetic-provenance-rehearsal-v1: temp_max [5.7, 36.3],
// temp_min [-4.7, 22.9], humidity_rel [35.7, 100] %, wind_speed [0.28, 9.82] m/s,
// wind_dir [0, 360] degrees, precip_sum [0, 40.86] mm and radiation_sol
// [0, 480] W/m2. That domain is a guard, not a target to widen: the artifact
// refuses a sample it never saw, and refusing is the correct answer. A sample
// outside it is the defect, which is why the values are constrained here and
// pinned by a test rather than described in a comment and forgotten.
//
// The sample holds one instant, so the daily maximum and minimum the aggregates
// derive from it coincide: the temperature is bounded by temp_min's narrower
// range, and a value that satisfied only temp_max would still be refused.
//
// The sample carries the weather variables the trained artifact asks for, not
// only the five the rule classifiers use, so the whole publication path -
// readings history, daily aggregates, model request - is exercisable end to end
// without external data. Every record declares its unit explicitly, because a
// reading without one is refused by the validator and would make the fixture
// unpublishable.
func FixtureRecords() []observations.Observation {
	values := []struct {
		variable string
		value    float64
		unit     string
	}{
		{observations.VariableTemperature, 22.4, "C"},
		{observations.VariableHumidity, 48.0, "%"},
		{observations.VariableWind, 22.0, "km/h"},
		{observations.VariableVegetation, 65.0, "%"},
		{observations.VariableHistoricalFires, 4.0, "count"},
		{VariableWindDirection, 225.0, "deg"},
		// A measured zero, not a missing value: the fixture's own window is
		// covered, so zero millimetres is a real reading and must stay
		// distinguishable from the null a missing window produces.
		{VariablePrecipitation, 0.0, "mm"},
		{VariableRadiation, 420.0, "W/m2"},
	}
	records := make([]observations.Observation, 0, len(values))
	for _, entry := range values {
		records = append(records, observations.Observation{
			SourceID:   "fixture-sample",
			Variable:   entry.variable,
			ZoneID:     "valparaiso",
			ObservedAt: SampleInstant,
			Value:      entry.value,
			Unit:       entry.unit,
			Quality:    observations.QualityOK,
		})
	}
	return records
}
