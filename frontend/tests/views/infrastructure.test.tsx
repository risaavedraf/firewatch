// PM-11 — the synthetic infrastructure demo view.
//
// This suite drives the view through the dedicated endpoint and the visible
// contract that matters for the demo: a prominent Spanish synthetic-data label,
// the provisional one-point rule, every zone's five-key breakdown with its
// total, the fictional point/line geometries, and a dependency-free print path.
// It stubs `fetch` end to end, so a failed or malformed read is never papered
// over with fixture rows.

import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';

import { routes } from '../../src/app/routes';
import { SESSION_EXPIRED } from '../../src/app/sessionCopy';
import { SessionExpiryNotice } from '../../src/components/SessionExpiryNotice';
import { gatewayOrigin, issuer, pkceTransactionKey } from '../../src/config';
import {
  INFRASTRUCTURE_TYPES,
  parseInfrastructure,
  type InfrastructureCatalogue,
  type InfrastructureCounts,
  type InfrastructureElement,
  type InfrastructureType,
  type InfrastructureWeighting,
} from '../../src/core/infrastructure';
import { completeLogin, getSessionSnapshot, isSessionExpired, resetSession } from '../../src/core/session';
import { InfrastructureView } from '../../src/views/InfrastructureView';

import { createFetchStub, createStorageStub, flush, jwt } from '../core/harness';

const TOKEN_URL = `${issuer}/protocol/openid-connect/token`;
// The dedicated route is pinned as a literal: the view must consume exactly the
// route the PM-11 contract names, not a shape derived from another endpoint.
const INFRASTRUCTURE_URL = `${gatewayOrigin}/v1/risk/infrastructure`;
// The regional context is the aggregate published-batch read the rest of the app
// already consumes; the infrastructure view joins it to show per-comuna priority.
const BATCHES_URL = `${gatewayOrigin}/v1/risk/batches`;
const appCss = readFileSync(resolve(process.cwd(), 'src', 'styles', 'app.css'), 'utf8');

let fetchStub: ReturnType<typeof createFetchStub>;
let storageStub: ReturnType<typeof createStorageStub>;

function prepare(): void {
  fetchStub = createFetchStub();
  storageStub = createStorageStub();
  vi.stubGlobal('fetch', fetchStub.fetch);
  vi.stubGlobal('sessionStorage', storageStub.storage);
  resetSession();
}

beforeEach(prepare);

afterEach(() => {
  vi.unstubAllGlobals();
  resetSession();
});

function counts(overrides: Partial<InfrastructureCounts> = {}): InfrastructureCounts {
  return {
    colegio: 0,
    vivienda: 0,
    hospital: 0,
    ruta: 0,
    hidrante: 0,
    ...overrides,
  };
}

// The ratified table, spelled as the owner wrote it: five categories, their
// aliases, their weight and their exposure radius. Every test fixture uses this
// table so a client that invents a weight is caught by the guard.
function weighting(): InfrastructureWeighting {
  return {
    exposure_formula: 'round(100 × Σ pesos de las categorías presentes ÷ Σ pesos de la tabla)',
    priority_formula: 'round(0.70 × risk_score + 0.30 × exposure_score)',
    risk_formula: 'round(100 × Σ contribuciones publicadas del lote)',
    risk_weight: 0.7,
    exposure_weight: 0.3,
    weight_sum: 4.15,
    categories: [
      { category: 'hospital', aliases: ['hospital', 'salud'], weight: 1.0, radius_km: 5.0 },
      { category: 'escuela', aliases: ['escuela', 'educacion'], weight: 0.9, radius_km: 3.0 },
      { category: 'subestacion', aliases: ['subestacion', 'agua_potable'], weight: 0.85, radius_km: 4.0 },
      { category: 'telecom', aliases: ['telecom', 'cuartel_bomberos'], weight: 0.75, radius_km: 4.0 },
      { category: 'vialidad', aliases: ['vialidad', 'puente'], weight: 0.65, radius_km: 2.5 },
    ],
    type_categories: [
      { type: 'colegio', category: 'escuela', weight: 0.9, radius_km: 3.0 },
      { type: 'hospital', category: 'hospital', weight: 1.0, radius_km: 5.0 },
      { type: 'ruta', category: 'vialidad', weight: 0.65, radius_km: 2.5 },
    ],
    unweighted_types: ['vivienda', 'hidrante'],
  };
}

function categoryRows(
  overrides: Partial<Record<string, number>> = {},
): InfrastructureCatalogue['zones'][number]['categories'] {
  return weighting().categories.map(category => {
    const count = overrides[category.category] ?? 0;
    return {
      category: category.category,
      weight: category.weight,
      radius_km: category.radius_km,
      count,
      weighted_points: category.weight * count,
    };
  });
}

function point(
  id: string,
  type: Exclude<InfrastructureType, 'ruta'>,
  lon: number,
  lat: number,
): InfrastructureElement {
  return { id, type, geometry: { type: 'Point', coordinates: [lon, lat] } };
}

function line(id: string, coordinates: Array<[number, number]>): InfrastructureElement {
  return { id, type: 'ruta', geometry: { type: 'LineString', coordinates } };
}

// 05101 declares a school, a hospital, a route, a home and a hydrant: three of the
// five ratified categories are present, so its weighted coverage is
// (0.90 + 1.00 + 0.65) / 4.15 = 61 %. The home and the hydrant are declared and
// carry no weight because the ratified table does not name them.
function fixture(): InfrastructureCatalogue {
  return {
    source: 'synthetic_fixture',
    weighting: weighting(),
    zones: [
      {
        zone_id: '05101',
        exposure_score: 61,
        weighted_points: 2.55,
        exposed_assets_count: 5,
        dominant_category: 'hospital',
        counts: counts({ colegio: 1, vivienda: 1, hospital: 1, ruta: 1, hidrante: 1 }),
        categories: categoryRows({ hospital: 1, escuela: 1, vialidad: 1 }),
        elements: [
          point('colegio-1', 'colegio', -71.62, -33.05),
          point('vivienda-1', 'vivienda', -71.6, -33.03),
          point('hospital-1', 'hospital', -71.58, -33.07),
          point('hidrante-1', 'hidrante', -71.57, -33.02),
          line('ruta-1', [
            [-71.63, -33.04],
            [-71.55, -33.01],
          ]),
        ],
      },
      {
        zone_id: '05102',
        exposure_score: 0,
        weighted_points: 0,
        exposed_assets_count: 1,
        dominant_category: null,
        counts: counts({ vivienda: 1 }),
        categories: categoryRows(),
        elements: [point('vivienda-2', 'vivienda', -71.52, -33.0)],
      },
    ],
  };
}

async function flushMicrotasks(): Promise<void> {
  for (let index = 0; index < 20; index += 1) await Promise.resolve();
}

async function settle(): Promise<void> {
  // Flush the transport promise AND the React state update it causes. Without
  // `act` the assertions run while the view is still painted as loading.
  await act(async () => {
    await flushMicrotasks();
  });
}

async function openSignedIn(refresh = ''): Promise<void> {
  storageStub.storage.setItem(pkceTransactionKey, JSON.stringify({ state: 's', verifier: 'v' }));
  const login = completeLogin('?code=c&state=s');
  await flush();
  fetchStub.answer(TOKEN_URL, {
    access_token: jwt({ realm_access: { roles: ['viewer'] } }),
    id_token: jwt({ sub: 'u' }),
    ...(refresh === '' ? {} : { refresh_token: refresh }),
  });
  await login;
  fetchStub.calls.length = 0;
  render(<InfrastructureView />);
  await settle();
}

async function serve(payload: unknown, status = 200): Promise<void> {
  // Answer INSIDE act: resolving the stub starts the transport/JSON/state chain,
  // and answering before the wrapper would update the view outside it.
  await act(async () => {
    fetchStub.answer(INFRASTRUCTURE_URL, payload, status);
    await flushMicrotasks();
  });
}

// The regional context is a second, independent read: the aggregate published
// batch. A test that does not answer it leaves the priority columns explicitly
// unknown, which is itself an asserted behaviour below.
async function serveBatches(payload: unknown, status = 200): Promise<void> {
  await act(async () => {
    fetchStub.answer(BATCHES_URL, payload, status);
    await flushMicrotasks();
  });
}

function priorityEntry(overrides: Record<string, unknown> = {}): Record<string, unknown> {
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

function batchBody(zoneID: string, priority: Record<string, unknown> | null): Record<string, unknown> {
  const body: Record<string, unknown> = {
    zone_id: zoneID,
    id: `batch-${zoneID}`,
    job_id: `job-${zoneID}`,
    demo: true,
    risk_level: 'alto',
    factors: [{ name: 'temperatura', known: true, value: 30, contribution: 0.2, note: '' }],
    rationale: 'Regla académica',
    policy: { policy_id: 'academic-rule-v1', params_hash: 'hash', parameters: {} },
    notice: 'Sintético',
  };
  if (priority !== null) body.priority = priority;
  return body;
}

function text(id: string): string {
  return document.getElementById(id)?.textContent ?? '';
}

function rows(): Element[] {
  return [...document.querySelectorAll('#infrastructure-rows tr')];
}

// S5 — a refused regional read renews once; when the renewal is refused the
// session expires and the catalogue the operator already had stays on screen,
// with the glossary sentence instead of a status code.
test('a refused regional read expires the session and keeps the catalogue on screen (S5.3, S5.8)', async () => {
  storageStub.storage.setItem(pkceTransactionKey, JSON.stringify({ state: 's', verifier: 'v' }));
  const login = completeLogin('?code=c&state=s');
  await flush();
  fetchStub.answer(TOKEN_URL, {
    access_token: jwt({ realm_access: { roles: ['viewer'] } }),
    id_token: jwt({ sub: 'u' }),
    refresh_token: 'refresh-token-1',
  });
  await login;
  fetchStub.calls.length = 0;
  render(
    <>
      <SessionExpiryNotice />
      <InfrastructureView />
    </>,
  );
  await settle();

  await serve(fixture());
  const loaded = rows().length;
  expect(loaded).toBeGreaterThan(0);

  // The second read is refused. The view already holds the catalogue.
  await serveBatches({ code: 'unauthorized' }, 401);
  expect(fetchStub.callsFor(TOKEN_URL)).toHaveLength(1);
  await act(async () => {
    fetchStub.answer(TOKEN_URL, { error: 'invalid_grant' }, 400);
    await flushMicrotasks();
  });
  await vi.waitFor(() => expect(isSessionExpired()).toBe(true));

  // One renewal, no retry, and the page is the same page.
  expect(fetchStub.callsFor(BATCHES_URL)).toHaveLength(1);
  expect(getSessionSnapshot().status).toBe('signed-in');
  expect(document.getElementById('infrastructure')).toBeInTheDocument();
  expect(rows().length).toBe(loaded);
  expect(document.querySelector('[role="alert"]')?.textContent).toContain(SESSION_EXPIRED);
  expect(text('infrastructure-status')).not.toMatch(/\b401\b/);
  expect(text('infrastructure-status')).not.toMatch(/rechazó el token/i);
});

test('shows a prominent Spanish synthetic-data label, the declared origin and the ratified weighting rule', async () => {
  await openSignedIn();
  await serve(fixture());

  expect(text('infrastructure-synthetic')).toMatch(/datos sintéticos de demostración/i);
  expect(text('infrastructure-synthetic')).toMatch(/no es el catálogo real/i);
  expect(text('infrastructure-source')).toMatch(/datos de demostración/i);
  expect(text('infrastructure-source')).not.toMatch(/synthetic_fixture/i);
  expect(text('infrastructure-formula')).toMatch(/tabla ratificada/i);
  expect(text('infrastructure-formula')).toMatch(/70 %/);
  expect(text('infrastructure-formula')).toMatch(/30 %/);
  // The retired provisional policy cannot survive in visible copy: the catalogue
  // no longer scores one point per element.
  expect(text('infrastructure-formula')).not.toMatch(/un punto por elemento/i);
});

test('publishes the ratified five-category weight and radius table', async () => {
  await openSignedIn();
  await serve(fixture());

  const table = document.getElementById('infrastructure-weighting') as HTMLElement | null;
  expect(table).not.toBeNull();
  const rowsTable = [...(table as HTMLElement).querySelectorAll('tbody tr')];
  expect(rowsTable.map(row => row.getAttribute('data-category'))).toEqual([
    'hospital',
    'escuela',
    'subestacion',
    'telecom',
    'vialidad',
  ]);

  const expected: Record<string, { weight: string; radius: string; aliases: string }> = {
    hospital: { weight: '1.00', radius: '5.0', aliases: 'hospital · salud' },
    escuela: { weight: '0.90', radius: '3.0', aliases: 'escuela · educacion' },
    subestacion: { weight: '0.85', radius: '4.0', aliases: 'subestacion · agua_potable' },
    telecom: { weight: '0.75', radius: '4.0', aliases: 'telecom · cuartel_bomberos' },
    vialidad: { weight: '0.65', radius: '2.5', aliases: 'vialidad · puente' },
  };
  for (const row of rowsTable) {
    const category = row.getAttribute('data-category') ?? '';
    const want = expected[category];
    expect(want, `unexpected category ${category}`).toBeDefined();
    expect(row.querySelector('[data-weight]')?.textContent).toBe(want.weight);
    expect(row.querySelector('[data-radius]')?.textContent).toBe(want.radius);
    expect(row.querySelector('[data-aliases]')?.textContent).toBe(want.aliases);
  }

  // The sum of the table and the fold of the catalogue's own five types are
  // stated next to it, so the reader can recompute the index.
  expect(text('infrastructure-weighting-note')).toMatch(/4\.15/);
  expect(text('infrastructure-weighting-note')).toMatch(/colegio.*escuela/i);
  expect(text('infrastructure-weighting-note')).toMatch(/vivienda/i);
  expect(text('infrastructure-weighting-note')).toMatch(/hidrante/i);
});

test('reads only the dedicated endpoint with the bearer and renders every breakdown with counts and exposure', async () => {
  await openSignedIn();

  const calls = fetchStub.callsFor(INFRASTRUCTURE_URL);
  expect(calls).toHaveLength(1);
  const headers = (calls[0]?.init.headers ?? {}) as Record<string, string>;
  expect(headers.Authorization).toMatch(/^Bearer /);

  await serve(fixture());

  expect(rows().map(row => row.getAttribute('data-zone'))).toEqual(['05101', '05102']);
  const first = rows()[0] as HTMLElement;
  for (const type of INFRASTRUCTURE_TYPES) {
    expect(first.querySelector(`[data-count="${type}"]`)?.textContent).toBe('1');
  }
  expect(first.querySelector('[data-exposure]')?.textContent).toBe('61');
  expect(rows()[1]?.querySelector('[data-exposure]')?.textContent).toBe('0');
  expect(text('infrastructure-zone-count')).toBe('2');
  expect(text('infrastructure-element-count')).toBe('6');
  expect(text('infrastructure-exposure-max')).toBe('61');
  expect(document.getElementById('infrastructure-zone-05101')).not.toBeNull();
  // V1-D-04 — the ratified table is five rows, but its four columns do not fit 390 or
  // 320 px (the panel clipped 205–261 px of it). It therefore has its own named,
  // keyboard-reachable region beside the zone breakdown.
  const regions = [...document.querySelectorAll('#infrastructure .table-wrap')];
  expect(regions).toHaveLength(2);
  const weightingRegion = document.getElementById('infrastructure-weighting-region');
  expect(weightingRegion).toHaveAttribute('role', 'region');
  expect(weightingRegion).toHaveAttribute('aria-label', 'Tabla ponderada de infraestructura crítica');
  expect(weightingRegion).toHaveAttribute('tabindex', '0');
  expect(weightingRegion?.querySelector('#infrastructure-weighting')).not.toBeNull();
  expect(document.querySelector('#infrastructure-elements-05101 [data-element-id="ruta-1"]')).not.toBeNull();
  // The served id is internal vocabulary: the page names an element by its type and
  // its position among the zone's elements of that type, and keeps the id only in
  // `data-element-id`.
  const elementList = document.getElementById('infrastructure-elements-05101') as HTMLElement;
  expect(elementList.querySelector('[data-element-id="ruta-1"] strong')?.textContent).toBe('n.º 1');
  for (const strong of elementList.querySelectorAll('strong')) expect(strong.textContent).toMatch(/^n\.º \d+$/);
});

// T4 / S13.3 — the fictional points are no longer drawn. The plate read as
// cartography, so the page stopped drawing it and says where the fictional
// positions can still be read: as coordinates, in the breakdown.

test('prints through the browser and the print stylesheet keeps the synthetic label, formula and table', async () => {
  await openSignedIn();
  await serve(fixture());

  const print = vi.spyOn(window, 'print').mockImplementation(() => undefined);
  const button = screen.getByRole('button', { name: /imprimir/i });
  expect(button).toBeEnabled();
  fireEvent.click(button);
  expect(print).toHaveBeenCalledTimes(1);

  const start = appCss.indexOf('@media print');
  expect(start).toBeGreaterThanOrEqual(0);
  const printBlock = appCss.slice(start);
  expect(printBlock).toContain('.infrastructure-synthetic');
  expect(printBlock).toContain('.infrastructure-formula');
  expect(printBlock).toMatch(/\.infrastructure-print-action[^{]*\{[^}]*display:\s*none/);
  expect(printBlock).not.toMatch(/#infrastructure-zones[^{]*\{[^}]*display:\s*none/);
});

test('keeps printing unavailable while the catalogue is loading and after the read failed', async () => {
  const print = vi.spyOn(window, 'print').mockImplementation(() => undefined);

  // Initial load: the read is in flight, so no runtime data exists to print.
  await openSignedIn();
  const button = screen.getByRole('button', { name: /imprimir/i });
  expect(button).toBeDisabled();
  fireEvent.click(button);
  expect(print).not.toHaveBeenCalled();
  expect(text('infrastructure-empty')).toMatch(/sin catálogo cargado/i);

  // A failed read leaves the view without a catalogue; printing stays refused
  // instead of producing a page that claims the demo was received.
  await serve({ code: 'forbidden' }, 403);
  expect(button).toBeDisabled();
  fireEvent.click(button);
  expect(print).not.toHaveBeenCalled();
  expect(text('infrastructure-empty')).toMatch(/sin catálogo disponible/i);
});

test('states a denied read explicitly and renders no invented rows', async () => {
  await openSignedIn();
  await serve({ code: 'forbidden' }, 403);

  expect(text('infrastructure-status')).toMatch(/403|permiso/i);
  expect(rows()).toHaveLength(0);
  expect(document.getElementById('infrastructure-synthetic')).not.toBeNull();
  expect(text('infrastructure-zone-count')).toBe('—');
});

test('refuses a payload whose breakdown is incomplete or whose exposure is not the ratified index', async () => {
  const missingType = structuredClone(fixture()) as unknown as {
    zones: Array<{ counts: Record<string, unknown> }>;
  };
  delete missingType.zones[0]?.counts.hidrante;
  expect(parseInfrastructure(missingType)).toBeNull();

  // A published index that does not follow from the table is not repaired: the
  // view would otherwise print a number the rule does not produce.
  const wrongExposure = structuredClone(fixture());
  wrongExposure.zones[0].exposure_score = 62;
  expect(parseInfrastructure(wrongExposure)).toBeNull();

  // A category table that is not the ratified one is refused too.
  const wrongTable = structuredClone(fixture());
  wrongTable.weighting.categories[0].weight = 0.95;
  expect(parseInfrastructure(wrongTable)).toBeNull();

  const wrongAssetCount = structuredClone(fixture());
  wrongAssetCount.zones[0].exposed_assets_count = 4;
  expect(parseInfrastructure(wrongAssetCount)).toBeNull();

  await openSignedIn();
  await serve(missingType);
  expect(text('infrastructure-status')).toMatch(/ilegible|no disponible/i);
  expect(rows()).toHaveLength(0);
});

test('without a session it issues no read and states the requirement', async () => {
  render(<InfrastructureView />);
  await settle();

  expect(fetchStub.calls).toHaveLength(0);
  expect(text('infrastructure-status')).toMatch(/inicia sesión para consultar la infraestructura sintética/i);
  expect(rows()).toHaveLength(0);
});

// --- T3: territorial coverage composition ----------------------------------
//
// T3 ports the layout and hierarchy of the approved territorial boards
// (`design/firewatch-v1-vuelo/04-cobertura-territorial.html` and
// `21-lecturas-por-sector.html`) into this real view: the map becomes the canvas
// of a coverage stage, a rail lists every comuna with the type coverage the
// catalogue actually declares, and two reading panels sit under the breakdown.
//
// What the boards state as prototype hypotheses is stated here as the real
// granularity: the catalogue is served per comuna (CUT code), the service
// publishes no sector reading, and a zero belongs to the fixture instead of
// being a missing value. No board control without served data is simulated.

const declaredHashes = new Set<string>(routes.map(route => route.hash));

function follows(first: Element, second: Element): boolean {
  return (first.compareDocumentPosition(second) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0;
}

function headings(): HTMLElement[] {
  return [...document.querySelectorAll<HTMLElement>('#infrastructure h2, #infrastructure h3, #infrastructure h4')];
}

function coverageEntries(): HTMLElement[] {
  return [...document.querySelectorAll<HTMLElement>('#coverage-list li')];
}

test('T3 composes the coverage stage: map canvas, commune rail and reading panels in order', async () => {
  await openSignedIn();
  await serve(fixture());

  const stage = document.querySelector('#infrastructure .coverage-stage');
  expect(stage, 'the coverage stage is missing').not.toBeNull();

  const canvas = stage?.querySelector('.coverage-canvas') as Element;
  const rail = screen.getByRole('complementary', { name: 'Cobertura por comuna' });
  const table = document.getElementById('infrastructure-zones') as Element;
  const breakdown = document.getElementById('infrastructure-breakdown') as Element;
  const detail = stage?.parentElement?.querySelector('.coverage-detail') as Element;

  // T4/S13.3 — the canvas keeps its heading and says why the fictional points are
  // not drawn; no cartographic plate is rendered any more.
  expect(canvas.querySelector('#coverage-map-title')).not.toBeNull();
  expect(canvas.querySelector('#infrastructure-map-withheld')).not.toBeNull();
  expect(canvas.querySelector('#infrastructure-map-svg')).toBeNull();

  // Reading order is the composition: canvas, rail, the per-type table, the
  // breakdown the rail links to, and finally the reading panels.
  expect(follows(canvas, rail), 'the rail must follow the canvas').toBe(true);
  expect(follows(rail, table), 'the table must follow the rail').toBe(true);
  expect(follows(table, breakdown), 'the breakdown must follow the table').toBe(true);
  expect(follows(breakdown, detail), 'the reading panels must follow the breakdown').toBe(true);

  // The shell owns the only h1, so the view opens at h2 and no heading inside
  // it descends more than one level at a time.
  expect(screen.getByRole('heading', { level: 2, name: 'Infraestructura prioritaria' })).toHaveAttribute(
    'id',
    'infrastructure-title',
  );
  const levels = headings().map(heading => Number(heading.tagName.slice(1)));
  expect(levels[0]).toBe(2);
  levels.forEach((level, index) => {
    if (index === 0) return;
    expect(level, `${headings()[index].textContent} jumps to level ${level}`).toBeLessThanOrEqual(levels[index - 1] + 1);
  });
  expect(screen.getByRole('heading', { level: 3, name: 'Cobertura por comuna' })).toBeInTheDocument();
  expect(screen.getByRole('heading', { level: 3, name: /Granularidad, cobertura y puntaje/ })).toBeInTheDocument();
});

test('T3 names the real granularity instead of reading commune results as sectors', async () => {
  await openSignedIn();
  await serve(fixture());

  // The stage states what a zone of this catalogue is and what it is not.
  expect(text('coverage-granularity')).toMatch(/comuna/i);
  expect(text('coverage-granularity')).toMatch(/c[oó]digo CUT/i);
  expect(text('coverage-granularity')).toMatch(/no publica una lectura por sector/i);

  // The reading panel repeats the distinction in its own words: granularity,
  // coverage and score are different facts.
  const reading = text('coverage-reading');
  expect(reading).toMatch(/comuna, por c[oó]digo CUT/i);
  expect(reading).toMatch(/no publica lecturas por sector/i);
  expect(reading).toMatch(/cobertura de tipos/i);
  expect(reading).toMatch(/un conteo en cero/i);

  // No zone, row or entry is labelled as a sector reading.
  const zonesText = [...document.querySelectorAll<HTMLElement>('#infrastructure-rows th[scope="row"]')]
    .map(cell => (cell.textContent ?? '').trim())
    .join(' | ');
  expect(zonesText).toBe('05101 | 05102');
  expect(text('coverage-list')).not.toMatch(/sector/i);
  expect(document.querySelector('#infrastructure-zones thead')?.textContent ?? '').not.toMatch(/sector/i);
});

test('T3 lists every commune with the type coverage it declares and links to its breakdown', async () => {
  await openSignedIn();
  await serve(fixture());

  const entries = coverageEntries();
  expect(entries.map(entry => entry.getAttribute('data-zone'))).toEqual(['05101', '05102']);
  expect(text('coverage-rail-count')).toBe('2');

  // 05101 declares all five types; 05102 declares only one.
  const full = entries[0] as HTMLElement;
  expect(full.textContent).toMatch(/5 de 5 tipos/);
  expect(full.textContent).toMatch(/Colegio/);
  expect(full.textContent).toMatch(/Hidrante/);
  const partial = entries[1] as HTMLElement;
  expect(partial.textContent).toMatch(/1 de 5 tipos/);
  expect(partial.textContent).toMatch(/Vivienda/);
  expect(partial.textContent).not.toMatch(/Hospital/);

  // The five-slot figure is decorative: the sentence carries the meaning.
  for (const entry of entries) {
    const dots = entry.querySelectorAll('.coverage-dot');
    expect(dots).toHaveLength(5);
    expect(entry.querySelector('.coverage-dots')).toHaveAttribute('aria-hidden', 'true');
  }
  expect(full.querySelectorAll('.coverage-dot.is-on')).toHaveLength(5);
  expect(partial.querySelectorAll('.coverage-dot.is-on')).toHaveLength(1);

  // Each entry is a native button that opens the real breakdown of that comuna
  // inside this page. It is not an anchor: the hash belongs to the router, so an
  // in-page `#hash` would send the whole view to the fallback route.
  for (const entry of entries) {
    const zone = entry.getAttribute('data-zone') ?? '';
    const button = entry.querySelector('button') as HTMLButtonElement;
    expect(button.getAttribute('type')).toBe('button');
    expect(button).toHaveAttribute('aria-pressed', 'false');
    expect(entry.querySelector('a')).toBeNull();
    expect(document.getElementById(`infrastructure-zone-${zone}`)).not.toBeNull();
  }
  expect(document.getElementById('coverage-entry-05101')).not.toBeNull();
  expect(text('infrastructure-zone-coverage-05102')).toMatch(/1 de 5 tipos/);
});

test('T3 opens the chosen commune breakdown with focus, without touching the router hash', async () => {
  await openSignedIn();
  await serve(fixture());
  const hashBefore = window.location.hash;

  const button = document.getElementById('coverage-entry-05102') as HTMLButtonElement;
  fireEvent.click(button);

  expect(button).toHaveAttribute('aria-pressed', 'true');
  expect(document.getElementById('coverage-entry-05101')).toHaveAttribute('aria-pressed', 'false');
  // The reading the button promised is the one that receives the focus.
  expect(document.activeElement).toBe(document.getElementById('infrastructure-zone-05102'));
  expect(document.getElementById('infrastructure-zone-05102')).toHaveAttribute('data-active', 'true');
  expect(window.location.hash).toBe(hashBefore);
});

test('T3 keeps a commune with no declared elements as an explicit zero, not as a missing reading', async () => {
  await openSignedIn();
  const empty = fixture();
  empty.zones.push({
    zone_id: '05103',
    exposure_score: 0,
    weighted_points: 0,
    exposed_assets_count: 0,
    dominant_category: null,
    counts: counts(),
    categories: categoryRows(),
    elements: [],
  });
  await serve(empty);

  const entry = coverageEntries()[2] as HTMLElement;
  expect(entry.textContent).toMatch(/0 de 5 tipos/);
  expect(entry.textContent).toMatch(/sin elementos declarados/i);
  expect(entry.querySelectorAll('.coverage-dot.is-on')).toHaveLength(0);
  expect(text('infrastructure-zone-coverage-05103')).toMatch(/0 de 5 tipos/);
  expect(document.getElementById('infrastructure-elements-05103')).toBeNull();
  expect(screen.getByText('La zona no informa elementos.')).toBeInTheDocument();
});

test('T3 offers only declared routes and simulates none of the prototype controls', async () => {
  await openSignedIn();
  await serve(fixture());

  const detail = document.querySelector('#infrastructure .coverage-detail') as HTMLElement;
  const links = [...detail.querySelectorAll('a')];
  expect(links.length).toBeGreaterThan(0);
  for (const link of links) {
    const href = link.getAttribute('href') ?? '';
    expect(declaredHashes.has(href), `${href} is not a declared route`).toBe(true);
    expect((link.textContent ?? '').trim().length).toBeGreaterThan(0);
  }
  for (const hash of ['#history', '#compare', '#sources']) {
    expect(links.map(link => link.getAttribute('href')), `missing ${hash}`).toContain(hash);
  }

  // The boards' cut-off slider, camera controls, commune request queue and mock
  // sector rows have no served data behind them and must not appear here.
  expect(document.querySelectorAll('#infrastructure input[type="range"]')).toHaveLength(0);
  const railButtons = [...document.querySelectorAll<HTMLButtonElement>('#infrastructure .coverage-rail button')];
  expect(railButtons).toHaveLength(coverageEntries().length);
  for (const button of railButtons) expect(button.getAttribute('type')).toBe('button');
  expect(document.querySelectorAll('#infrastructure .coverage-rail a')).toHaveLength(0);
  const viewText = document.getElementById('infrastructure')?.textContent ?? '';
  expect(viewText).not.toMatch(/seleccionar todas/i);
  expect(viewText).not.toMatch(/fecha de corte/i);
  expect(viewText).not.toMatch(/vista cenital|girar el mapa/i);
  for (const link of document.querySelectorAll<HTMLAnchorElement>('#infrastructure a[href]')) {
    expect(link.getAttribute('href')).not.toMatch(/^https?:/i);
  }
  // No invented geometry and no cartography of fiction: the only drawings left in
  // the view are the shipped metric icons.
  const drawings = [...document.querySelectorAll('#infrastructure svg')];
  expect(drawings.length).toBeGreaterThan(0);
  expect(drawings.every(svg => svg.classList.contains('icon'))).toBe(true);
});

test('T3 renders no coverage stage without a catalogue: the failed read owns its empty state', async () => {
  await openSignedIn();
  await serve({ code: 'forbidden' }, 403);

  expect(document.querySelector('#infrastructure .coverage-stage')).toBeNull();
  expect(document.querySelector('#infrastructure .coverage-detail')).toBeNull();
  expect(text('infrastructure-empty')).toMatch(/sin catálogo disponible/i);
  expect(text('infrastructure-zone-count')).toBe('—');
  expect(document.getElementById('infrastructure-granularity')).not.toBeNull();
});

// --- V1-P-02 / PM-11: ratified weighting and regional priority --------------
//
// The owner replaced the provisional "one point per element" policy with five
// weighted categories and a 0..100 index, and fixed the regional ranking on the
// published batch. This view is where the weight table and the per-comuna
// priority are read, so both facts are asserted here instead of being inferred
// from the catalogue alone.

test('V1-P-02 shows the per-comuna priority and exposure read from the published batch', async () => {
  await openSignedIn();
  await serve(fixture());
  await serveBatches({
    batches: [
      batchBody('05101', priorityEntry()),
      batchBody('05102', priorityEntry({ zone_id: '05102', priority_rank: 2, priority_score: 20, exposure_score: 0, dominant_category: null })),
    ],
  });

  const first = document.querySelector('#infrastructure-rows [data-zone="05101"]') as HTMLElement;
  expect(first.querySelector('[data-exposure]')?.textContent).toBe('61');
  expect(first.querySelector('[data-priority]')?.textContent).toBe('86');
  expect(first.querySelector('[data-rank]')?.textContent).toBe('prioridad relativa 1 de 3');

  const second = document.querySelector('#infrastructure-rows [data-zone="05102"]') as HTMLElement;
  expect(second.querySelector('[data-exposure]')?.textContent).toBe('0');
  expect(second.querySelector('[data-priority]')?.textContent).toBe('20');
  expect(second.querySelector('[data-rank]')?.textContent).toBe('prioridad relativa 2 de 3');

  // The per-comuna breakdown names the served priority, its relative position and
  // the category the ratified table makes dominant, without recomputing anything.
  const breakdown = text('infrastructure-priority-05101');
  expect(breakdown).toMatch(/prioridad 86 de 100/i);
  expect(breakdown).toMatch(/prioridad relativa 1 de 3/i);
  expect(breakdown).toMatch(/hospital/i);
  // The zone with no weighted element says so instead of inventing a category.
  expect(text('infrastructure-priority-05102')).toMatch(/sin categoría ponderada/i);

  // The two reads are the two documented routes and both carry the bearer.
  expect(fetchStub.callsFor(BATCHES_URL)).toHaveLength(1);
  expect(fetchStub.callsFor(INFRASTRUCTURE_URL)).toHaveLength(1);
});

test('V1-P-02 leaves the priority columns unknown when the regional read did not answer', async () => {
  await openSignedIn();
  await serve(fixture());
  await serveBatches({ code: 'storage_unavailable' }, 503);

  const first = document.querySelector('#infrastructure-rows [data-zone="05101"]') as HTMLElement;
  for (const attribute of ['data-priority', 'data-rank']) {
    expect(first.querySelector(`[${attribute}]`)?.textContent).toBe('—');
  }
  // The exposure index comes from the catalogue itself, so it survives a failed
  // regional read: only the priority and the position are unknown.
  expect(first.querySelector('[data-exposure]')?.textContent).toBe('61');
  expect(text('infrastructure-priority-05101')).toMatch(/sin contexto regional/i);
});

test('V1-P-02 does not print a priority the boundary guard could not read', async () => {
  await openSignedIn();
  await serve(fixture());
  await serveBatches({ batches: [batchBody('05101', priorityEntry({ priority_rank: 'first' }))] });

  const first = document.querySelector('#infrastructure-rows [data-zone="05101"]') as HTMLElement;
  expect(first.querySelector('[data-priority]')?.textContent).toBe('—');
  expect(first.querySelector('[data-rank]')?.textContent).toBe('—');
  expect(text('infrastructure-priority-05101')).toMatch(/sin contexto regional/i);
});

test('V1-P-02 states the ratified priority rule and the granularity next to the index', async () => {
  await openSignedIn();
  await serve(fixture());

  const formula = text('infrastructure-formula');
  // Review 2026-11-29: the rule in the reader's words, not the wire field names.
  expect(formula).toMatch(/70 % puntaje de riesgo \+ 30 % exposición/);
  expect(formula).not.toMatch(/risk_score|exposure_score/);
  expect(formula).toMatch(/lote publicado/i);
  expect(formula).toMatch(/no modifica el clasificador/i);
  expect(text('infrastructure-weighting-note')).toMatch(/prioridad.*0\.70.*0\.30/i);
});

test('V1-P-02 the coverage rail states the ratified weighted exposure index', async () => {
  await openSignedIn();
  await serve(fixture());

  // The rail's closing note is the last place the retired one-point policy could
  // survive: it must name the weighted index and the table's normaliser instead.
  const note = text('coverage-rail-scoring');
  expect(note).toMatch(/índice ponderado por categoría/i);
  expect(note).toMatch(/4,15/);
  expect(note).toMatch(/no es riesgo observado/i);
  expect(note).not.toMatch(/un punto por elemento/i);
  expect(note).not.toMatch(/puntaje del catálogo/i);
});

// --- T4 / S13: honest infrastructure ---------------------------------------
//
// The demo catalogue stopped being presented as if it were real cartography: the
// page declares what it is, explains the exposure in one plain sentence, reads
// the served position as a relative priority, and no longer draws the fictional
// points on a chart plate.

test('S13.1 states plainly, above the catalogue, that it is synthetic and a demonstration', async () => {
  await openSignedIn();
  await serve(fixture());

  const declaration = text('infrastructure-declaration');
  expect(declaration).toMatch(/sintético/i);
  expect(declaration).toMatch(/demostración/i);
  expect(declaration).toMatch(/no describe infraestructura real/i);

  // It is a page-level statement under the title, not a footnote after the data.
  const title = document.getElementById('infrastructure-title') as HTMLElement | null;
  const paragraph = document.getElementById('infrastructure-declaration') as HTMLElement | null;
  expect(title).not.toBeNull();
  expect(paragraph).not.toBeNull();
  expect(follows(title as HTMLElement, paragraph as HTMLElement)).toBe(true);
});

test('S13.2 explains the exposure in one plain sentence beside the number', async () => {
  await openSignedIn();
  await serve(fixture());

  const explanation = text('infrastructure-exposure-plain');
  expect(explanation).toMatch(/0 a 100/);
  expect(explanation).toMatch(/no es un riesgo medido/i);
  // One sentence: a single full stop and no semicolon chain.
  expect(explanation.match(/\./g) ?? []).toHaveLength(1);
  expect(explanation).not.toMatch(/;/);

  // It sits between the exposure metric and the table that print the number.
  const metric = document.getElementById('infrastructure-exposure-max') as HTMLElement | null;
  const paragraph = document.getElementById('infrastructure-exposure-plain') as HTMLElement | null;
  const table = document.getElementById('infrastructure-zones') as HTMLElement | null;
  expect(metric).not.toBeNull();
  expect(paragraph).not.toBeNull();
  expect(table).not.toBeNull();
  expect(follows(metric as HTMLElement, paragraph as HTMLElement)).toBe(true);
  expect(follows(paragraph as HTMLElement, table as HTMLElement)).toBe(true);
});

test('S13.2 reads the served position as a relative priority, not as a ranking post', async () => {
  await openSignedIn();
  await serve(fixture());
  await serveBatches({
    batches: [
      batchBody('05101', priorityEntry()),
      batchBody(
        '05102',
        priorityEntry({ zone_id: '05102', priority_rank: 2, priority_score: 20, exposure_score: 0, dominant_category: null }),
      ),
    ],
  });

  const first = document.querySelector('#infrastructure-rows [data-zone="05101"]') as HTMLElement;
  expect(first.querySelector('[data-rank]')?.textContent).toBe('prioridad relativa 1 de 3');

  // The column says what the figure is, and no `#N de M` survives anywhere in the
  // rendered page: the ranking mark is gone, not merely footnoted.
  const head = document.querySelector('#infrastructure-zones thead')?.textContent ?? '';
  expect(head).toMatch(/prioridad relativa/i);
  expect(document.getElementById('infrastructure')?.textContent ?? '').not.toMatch(/#\d+ de \d+/);
  expect(text('infrastructure-priority-05101')).toMatch(/prioridad relativa 1 de 3/i);
});

// S13.3 — of the two allowed outcomes, this view stops drawing. The plate looked
// like cartography, and a label on a map still reads as a map, so the fictitious
// positions stay readable as coordinates in the breakdown instead.
test('S13.3 stops drawing the fictional points as cartography and says where they are', async () => {
  await openSignedIn();
  await serve(fixture());

  expect(document.getElementById('infrastructure-map')).toBeNull();
  expect(document.getElementById('infrastructure-map-svg')).toBeNull();
  expect(document.getElementById('infrastructure-map-legend')).toBeNull();

  const withheld = text('infrastructure-map-withheld');
  expect(withheld).toMatch(/no dibuja/i);
  expect(withheld).toMatch(/cartografía/i);
  expect(withheld).toMatch(/coordenadas/i);

  // The positions remain readable, as coordinates, in the zone breakdown.
  expect(text('infrastructure-elements-05101')).toMatch(/Punto ficticio \(-71\.6200, -33\.0500\)/);
  expect(text('infrastructure-elements-05101')).toMatch(/Línea ficticia de 2 posiciones/);
});

// S13.4 / T4 — the reported «3652» could not be reproduced from the code or from
// the served shape: no literal exists and every number the page prints is a
// served integer or a client-formatted coordinate. This test keeps that reading
// observable instead of patching a phantom, and guards the numerics it rules out.
test('S13.4 prints the served numerics as served, and the reported «3652» is not among them', async () => {
  await openSignedIn();
  await serve(fixture());
  await serveBatches({ batches: [batchBody('05101', priorityEntry())] });

  expect(text('infrastructure-zone-count')).toBe('2');
  expect(text('infrastructure-element-count')).toBe('6');
  expect(text('infrastructure-exposure-max')).toBe('61');

  const first = document.querySelector('#infrastructure-rows [data-zone="05101"]') as HTMLElement;
  expect(first.querySelector('[data-exposure]')?.textContent).toBe('61');
  expect(first.querySelector('[data-priority]')?.textContent).toBe('86');
  // Coordinates are the only four-decimal figures the page prints.
  expect(text('infrastructure-elements-05101')).toMatch(/\(-71\.6200, -33\.0500\)/);
  expect(document.getElementById('infrastructure')?.textContent ?? '').not.toContain('3652');
});

