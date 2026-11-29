// S13.2 — «Infraestructura honesta»: the position the batch published is read as
// a relative priority, and the arithmetic the API already computed is not
// recomputed, reordered or renumbered by this module.

import { describe, expect, test } from 'vitest';

import { priorityLineCopy, priorityRankLabel, priorityView, relativePriorityLabel } from '../../src/domain/priority';
import type { ZonePriority } from '../../src/types/api';

function served(overrides: Partial<ZonePriority> = {}): ZonePriority {
  return {
    zone_id: '05101',
    risk_level: 'alto',
    priority_status: 'ranked',
    risk_score: 96,
    exposure_score: 61,
    priority_score: 86,
    priority_rank: 1,
    total_ranked_zones: 3,
    exposed_assets_count: 5,
    dominant_category: 'hospital',
    context_summary: 'Comuna 05101: prioridad 86 de 100, puesto 1 de 3 del lote publicado.',
    ...overrides,
  };
}

describe('S13.2 the served position reads as a relative priority', () => {
  test('names the position as relative instead of printing a ranking mark', () => {
    expect(relativePriorityLabel(1, 3)).toBe('prioridad relativa 1 de 3');
    expect(relativePriorityLabel(2, 3)).toBe('prioridad relativa 2 de 3');
  });

  test('keeps an unknown position unknown instead of numbering it', () => {
    expect(relativePriorityLabel(null, 3)).toBe('—');
    expect(relativePriorityLabel(undefined, 3)).toBe('—');
    expect(relativePriorityLabel(1, null)).toBe('—');
    expect(relativePriorityLabel(1, 0)).toBe('—');
  });

  test('prints no ranking mark and no bare exposure in the per-comuna line', () => {
    const line = priorityLineCopy(priorityView(served()));
    expect(line).toMatch(/prioridad relativa 1 de 3/);
    expect(line).toMatch(/exposición relativa 61 de 100/);
    expect(line).not.toMatch(/#\d/);
    expect(line).not.toMatch(/puesto/i);
  });

  test('an unranked comuna has no relative priority instead of a position', () => {
    const line = priorityLineCopy(
      priorityView(served({ priority_status: 'insufficient', priority_rank: null, priority_score: null })),
    );
    expect(line).toMatch(/sin prioridad relativa/i);
    expect(line).toMatch(/exposición relativa 61 de 100/i);
    expect(line).not.toMatch(/#\d/);
  });
});

describe('S13.2/T4 the published arithmetic is preserved', () => {
  test('repeats the served numbers without recomputing the index', () => {
    const view = priorityView(served());
    expect(view).toMatchObject({
      kind: 'ranked',
      riskScore: 96,
      exposureScore: 61,
      priorityScore: 86,
      rank: 1,
      total: 3,
      assets: 5,
      dominant: 'hospital',
    });
  });

  test('keeps the raw ranking label the rest of the product reads', () => {
    // `priorityRankLabel` is the `#N de M` other views print; the relative label is
    // an addition, never a rewrite of the shared one.
    expect(priorityRankLabel(1, 3)).toBe('#1 de 3');
    expect(priorityRankLabel(2, 3)).toBe('#2 de 3');
    expect(priorityRankLabel(null, 3)).toBe('—');
  });

  test('still refuses a position the payload does not support', () => {
    expect(priorityView(null).kind).toBe('absent');
    expect(priorityView(undefined).kind).toBe('absent');
    // `ranked` + unknown level is a contradiction: no position is printed.
    expect(priorityView(served({ risk_level: 'desconocido' })).kind).toBe('absent');
    expect(priorityView(served({ priority_rank: null })).kind).toBe('absent');
    expect(priorityView(served({ priority_score: null })).kind).toBe('absent');
    expect(priorityView(served({ risk_score: null })).kind).toBe('absent');
    expect(priorityView(served({ priority_status: 'insufficient' })).kind).toBe('insufficient');
  });
});
