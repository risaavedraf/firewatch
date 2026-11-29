package cycle

import (
	"log/slog"
	"sync"

	"firewatch.local/contracts/geo"
	"firewatch.local/risk/internal/zones"
)

// catalogueZoneCodes returns the codes of the communes the versioned geographic
// asset declares - the catalogue the map draws - ordered by code.
//
// The cycle reads them through internal/zones, the package that already turns that
// asset into the zones table, so "the communes of the catalogue" is one fact with
// one source instead of a second list written down here. The parse runs once per
// process: the asset carries 2 MB of polygons and a runner is built often.
var catalogueZoneCodes = sync.OnceValues(func() ([]string, error) {
	parsed, err := zones.ParseComunas(geo.ComunasGeoJSON)
	if err != nil {
		return nil, err
	}
	codes := make([]string, 0, len(parsed))
	for _, zone := range parsed {
		codes = append(codes, zone.Code)
	}
	return codes, nil
})

// resolveCoverage applies coverageZones to the configured list, reading the
// catalogue once per process.
//
// A catalogue that cannot be read leaves the operator's list exactly as configured
// and says so: the cycle keeps publishing what it was told to publish instead of
// inventing coverage, and the failure is attributable in the log rather than
// visible only as a map that never changes.
func resolveCoverage(configured []string) []string {
	catalogue, err := catalogueZoneCodes()
	if err != nil {
		slog.Warn("cycle_catalogue_unavailable", "error", err, "configured_zones", len(configured))
		return append([]string(nil), configured...)
	}
	return coverageZones(configured, catalogue)
}

// coverageZones resolves the zone set one cycle publishes: configured is the
// operator's list (Options.Zones) and catalogue is the commune catalogue.
//
// A cycle covers the catalogue; a configured list narrows that coverage, it does
// not define it. Three cases, in the order they are decided:
//
//  1. no configured zone publishes nothing. That is the deterministic empty run an
//     unconfigured runner already had, and it keeps "I named no coverage" from
//     turning into an unbounded run. The wired process never reaches it, because
//     cycleZones falls back to the legacy demo row rather than to an empty list.
//  2. a configured list that names at least one catalogue commune is honoured
//     verbatim, order included, so an operator who narrowed the cycle to their
//     communes gets exactly those and nothing else.
//  3. a non-empty configured list that names no catalogue commune narrows nothing.
//     The wired default is the legacy demo row - kind 'demo', no geometry, a code
//     no commune answers to - so a run scoped to it published a batch the map
//     cannot draw and reported a complete cycle nobody could see. The whole
//     catalogue is published instead, and the configured zones stay on top of it:
//     a zone the operator named is a real row of the zones table and the reads
//     that already ask for it (the legacy page, the load script) keep finding it.
func coverageZones(configured, catalogue []string) []string {
	if len(configured) == 0 {
		return nil
	}
	for _, zone := range configured {
		if containsCode(catalogue, zone) {
			return append([]string(nil), configured...)
		}
	}
	published := make([]string, 0, len(catalogue)+len(configured))
	published = append(published, catalogue...)
	for _, zone := range configured {
		if !containsCode(catalogue, zone) {
			published = append(published, zone)
		}
	}
	return published
}

// containsCode reports whether codes holds code. It is a linear scan on purpose:
// both lists are the 38 communes, and a map would be built once per call for a
// membership question asked a handful of times.
func containsCode(codes []string, code string) bool {
	for _, candidate := range codes {
		if candidate == code {
			return true
		}
	}
	return false
}
