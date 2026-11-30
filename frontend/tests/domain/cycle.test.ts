import { describe, expect, test } from 'vitest';

import { evaluateCycle, summariseCycleRun } from '../../src/domain/cycle';

// S3 — cycle freshness for `GET /v1/risk/sources`. The service publishes per-source
// status in a `sources` ARRAY (there is no `cycle` object and no `status` field);
// the shape is pinned against the real payload served by
// `backend/services/risk/internal/handler/sources.go` from
// `backend/services/risk/internal/cycle/runner.go` (`SourceStatus`). These tests
// pin that real shape, not an assumed one.

const NOW = Date.parse('2026-01-01T12:00:00.000Z');

function envelope(sources: unknown): Record<string, unknown> {
  return {
    geography: { provenance: {}, integrity: {}, cutoff_semantics: '' },
    risk_input: {},
    sources,
  };
}

function source(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    source_id: 'fixture',
    last_run_at: '2026-01-01T11:45:00Z',
    next_run_at: '2026-01-01T12:00:00Z',
    complete: true,
    age_seconds: 900,
    ...overrides,
  };
}

describe('cycle freshness', () => {
  test('is unavailable when the sources array is absent, null, not an array or holds a non-object entry', () => {
    for (const body of [
      envelope(undefined),
      envelope(null),
      envelope({}),
      envelope('sources'),
      envelope([{ source_id: 'a' }, 'not-an-entry']),
      {},
    ]) {
      const cycle = evaluateCycle(body, NOW);
      expect(cycle.available).toBe(false);
      expect(cycle.lastRunAt).toBe('');
      expect(cycle.nextRunAt).toBe('');
      expect(cycle.complete).toBeNull();
      expect(cycle.ageSeconds).toBeNull();
      expect(cycle.lastError).toBe('');
      expect(cycle.label).toMatch(/no informa/i);
    }
  });

  test('an empty sources array is reported as no sources, never as a fresh zero', () => {
    const cycle = evaluateCycle(envelope([]), NOW);
    expect(cycle.available).toBe(false);
    expect(cycle.sourceCount).toBe(0);
    expect(cycle.ageSeconds).toBeNull();
    expect(cycle.label).toMatch(/no informa|no reporta/i);
  });

  test('derives the last run as the latest non-null across sources and the next run as the earliest', () => {
    const cycle = evaluateCycle(
      envelope([
        source({ source_id: 'a', last_run_at: '2026-01-01T11:00:00Z', next_run_at: '2026-01-01T12:20:00Z', age_seconds: 3600 }),
        source({ source_id: 'b', last_run_at: '2026-01-01T11:45:00Z', next_run_at: '2026-01-01T12:00:00Z', age_seconds: 900 }),
        source({ source_id: 'c', last_run_at: null, next_run_at: '2026-01-01T12:10:00Z', age_seconds: null }),
      ]),
      NOW,
    );

    expect(cycle.available).toBe(true);
    expect(cycle.sourceCount).toBe(3);
    expect(cycle.lastRunAt).toBe('2026-01-01T11:45:00Z');
    expect(cycle.nextRunAt).toBe('2026-01-01T12:00:00Z');
    // The age belongs to the source that set the last run ("b"), not the others.
    expect(cycle.ageSeconds).toBe(900);
  });

  test('reports the run complete only when every source reports complete', () => {
    const all = evaluateCycle(envelope([source(), source({ source_id: 'b' })]), NOW);
    expect(all.complete).toBe(true);
    expect(all.label).toContain('completa');

    const one = evaluateCycle(envelope([source(), source({ source_id: 'b', complete: false })]), NOW);
    expect(one.complete).toBe(false);
    expect(one.label).toContain('incompleta');

    // A source that does not state `complete` is not a complete run.
    const missing = evaluateCycle(envelope([source({ complete: undefined })]), NOW);
    expect(missing.complete).toBe(false);
  });

  test('derives the age from last_run_at when the selected source omits age_seconds', () => {
    const cycle = evaluateCycle(envelope([source({ age_seconds: undefined })]), NOW);
    expect(cycle.ageSeconds).toBe(900);
  });

  test('never fabricates an age from an unparseable, future or negative value', () => {
    expect(evaluateCycle(envelope([source({ age_seconds: undefined, last_run_at: 'ayer' })]), NOW).ageSeconds).toBeNull();
    expect(
      evaluateCycle(envelope([source({ age_seconds: undefined, last_run_at: '2026-01-01T13:00:00Z' })]), NOW).ageSeconds,
    ).toBeNull();
    // A negative stated age is not a usable number: the age falls back to the
    // parseable last run; with no usable last run there is no age at all.
    expect(evaluateCycle(envelope([source({ age_seconds: -5 })]), NOW).ageSeconds).toBe(900);
    expect(evaluateCycle(envelope([source({ age_seconds: -5, last_run_at: 'ayer' })]), NOW).ageSeconds).toBeNull();
  });

  test('surfaces the last error of the first source that reports one', () => {
    const cycle = evaluateCycle(
      envelope([
        source({ source_id: 'a', complete: true }),
        source({ source_id: 'b', complete: false, last_error: 'timeout upstream' }),
      ]),
      NOW,
    );
    expect(cycle.available).toBe(true);
    // An unnamed source is said to be unnamed, never shown by its id.
    expect(cycle.lastError).toBe('Fuente sin nombre publicado: timeout upstream');
    expect(cycle.label).toContain('timeout upstream');
  });

  test('attributes the last error to the source by its published display name, never by its id', () => {
    const cycle = evaluateCycle(
      {
        ...envelope([source({ source_id: 'fixture-sample', complete: false, last_error: 'timeout upstream' })]),
        risk_input: { id: 'fixture-sample', display_name: 'Muestra sintética de demostración', synthetic: true },
      },
      NOW,
    );
    expect(cycle.lastError).toBe('Muestra sintética de demostración: timeout upstream');
    expect(cycle.lastError).not.toContain('fixture-sample');
    expect(cycle.label).not.toContain('fixture-sample');
  });

  test('stays silent about last_error when no source reports one', () => {
    const cycle = evaluateCycle(envelope([source()]), NOW);
    expect(cycle.lastError).toBe('');
  });
});

// V1-P-06 — the manual publication's outcome. `POST /v1/risk/cycle/run` answers
// one `CycleRunResult`: the source, the window, whether the cycle completed and
// one entry per configured zone. The view may only state what that answer
// carries, so the sentence is decided here, once, and the incomplete case names
// the zones that failed instead of rounding "no publicó todo" into "publicó".
describe('the manual cycle outcome', () => {
  test('a complete run states how many zones it published', () => {
    const summary = summariseCycleRun({
      complete: true,
      zones: [
        { zone_id: '05101', published: true },
        { zone_id: '05102', published: true },
      ],
    });
    expect(summary.complete).toBe(true);
    expect(summary.published).toBe(2);
    expect(summary.failed).toEqual([]);
    expect(summary.label).toContain('Ciclo completo');
    expect(summary.label).toContain('2 zonas publicadas');
  });

  test('one published zone stays singular', () => {
    expect(summariseCycleRun({ complete: true, zones: [{ zone_id: '05101', published: true }] }).label).toContain(
      '1 zona publicada',
    );
  });

  test('an incomplete run names every zone that failed and its server reason', () => {
    const summary = summariseCycleRun({
      complete: false,
      zones: [
        { zone_id: '05101', published: true },
        { zone_id: '05102', published: false, error: 'validation_failed' },
        { zone_id: '05103', published: false },
      ],
    });
    expect(summary.complete).toBe(false);
    expect(summary.published).toBe(1);
    expect(summary.failed).toHaveLength(2);
    expect(summary.label).toContain('Ciclo incompleto');
    expect(summary.label).toContain('05102');
    expect(summary.label).toContain('validation_failed');
  });

  test('a zone that failed without a reason is not given one', () => {
    const summary = summariseCycleRun({ complete: false, zones: [{ zone_id: '05102', published: false }] });
    expect(summary.label).toContain('05102');
    expect(summary.label).toContain('sin motivo informado');
  });

  test('a complete run that published nothing says exactly that', () => {
    const summary = summariseCycleRun({ complete: true, zones: [] });
    expect(summary.published).toBe(0);
    expect(summary.label).toContain('no se publicó ninguna zona');
  });
});
