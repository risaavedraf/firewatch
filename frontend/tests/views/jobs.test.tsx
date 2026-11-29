import { act, fireEvent, render } from '@testing-library/react';

import { clearZoneState, getJobProgress, getZoneLevels, selectZone } from '../../src/app/store';
import { gatewayOrigin, issuer, pkceTransactionKey, timing } from '../../src/config';
import { completeLogin, getSessionSnapshot, isSessionExpired, resetSession } from '../../src/core/session';
import { JobsView } from '../../src/views/JobsView';

import { createCryptoStub, createFetchStub, flush, jwt } from '../core/harness';

// N8b — the processing view. The retired page created the job with a fresh
// `Idempotency-Key`, polled it with a bounded attempt cap and a hard deadline,
// and only reported completion when the published batch correlated zone, job and
// batch. These tests pin that contract to the React view, plus the two honesty
// rules the user kept by name: the served synthetic-scenario catalogue and the
// refusal to invent one.

const JOBS_URL = `${gatewayOrigin}/v1/jobs`;
const JOB_URL = `${gatewayOrigin}/v1/jobs/job`;
const SCENARIOS_URL = `${gatewayOrigin}/v1/risk/synthetic-scenarios`;
const CYCLE_URL = `${gatewayOrigin}/v1/risk/cycle/run`;
const TOKEN_URL = `${issuer}/protocol/openid-connect/token`;

function latestUrl(zone: string): string {
  return `${gatewayOrigin}/v1/risk/latest?zone_id=${zone}`;
}

function historyUrl(zone: string): string {
  return `${gatewayOrigin}/v1/risk/history?zone_id=${zone}`;
}

function batch(zone = '05101', id = 'batch', jobId = 'job', provenance: Record<string, unknown> = {}) {
  return {
    zone_id: zone,
    id,
    job_id: jobId,
    demo: true,
    risk_level: 'alto',
    factors: [{ name: 'temperatura', known: true, value: 30, contribution: 0.2, note: '' }],
    rationale: 'Regla académica',
    policy: { policy_id: 'academic-rule-v1', params_hash: 'hash', parameters: { weight: '0.2' } },
    notice: 'Sintético',
    ...provenance,
  };
}

// One published zone, as `POST /v1/risk/cycle/run` serves it.
function cycleResult(published = true) {
  return {
    source_id: 'fixture-sample',
    started_at: '2026-11-27T10:00:00Z',
    finished_at: '2026-11-27T10:00:01Z',
    complete: published,
    zones: [
      published ? { zone_id: '05101', published: true } : { zone_id: '05101', published: false, error: 'validation_failed' },
    ],
  };
}

const CATALOGUE = [
  { id: 'mild', description: 'Perfil suave' },
  { id: 'dry-windy', description: 'Seco y ventoso' },
];

// The exact body `POST /v1/jobs` serves with its 202: the `repository.Job`
// projection, where `batch_id` is a `*string` and is therefore serialized as
// JSON `null` while the job is still queued. Quoting the wire here is the point
// of the test — a payload this view has never actually seen cannot prove that a
// real acceptance is read as one.
const ACCEPTED_JOB = {
  id: 'job',
  zone_id: '05101',
  state: 'queued',
  batch_id: null,
  requested_at: '2026-01-01T00:00:00Z',
  attempts: 0,
};

let fetchStub: ReturnType<typeof createFetchStub>;
let keyCounter = 0;

beforeEach(() => {
  keyCounter = 0;
  vi.useFakeTimers();
  fetchStub = createFetchStub();
  vi.stubGlobal('fetch', fetchStub.fetch);
  // `randomUUID` is the only crypto call this view makes; the rest of the stub
  // keeps the WebCrypto surface the session module may touch.
  vi.stubGlobal('crypto', { ...createCryptoStub(), randomUUID: () => `key-${(keyCounter += 1)}` });
  resetSession();
  clearZoneState();
  sessionStorage.clear();
});

afterEach(() => {
  resetSession();
  clearZoneState();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

async function connect(): Promise<void> {
  const token = jwt({ realm_access: { roles: ['admin'] } });
  sessionStorage.setItem(pkceTransactionKey, JSON.stringify({ state: 's', verifier: 'v' }));
  const login = completeLogin('?code=code-1&state=s');
  await flush();
  fetchStub.answer(TOKEN_URL, { access_token: token });
  await login;
  fetchStub.calls.length = 0;
}

function element<T extends HTMLElement = HTMLElement>(id: string): T {
  const node = document.getElementById(id);
  if (!node) throw new Error(`missing #${id}`);
  return node as T;
}

// Every stub answer resolves a promise whose continuation updates React state,
// so the resolution and the flush that consumes it happen inside `act`.
async function answer(url: string, body: unknown, status = 200): Promise<void> {
  await act(async () => {
    fetchStub.answer(url, body, status);
    await flush();
  });
}

async function mount(zone = '05101') {
  act(() => selectZone(zone));
  const result = render(<JobsView />);
  await flush();
  return result;
}

async function serveCatalogue(items = CATALOGUE): Promise<void> {
  await flush();
  await answer(SCENARIOS_URL, items);
}

async function tick(ms: number): Promise<void> {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

function idempotencyKey(call: { init: RequestInit }): string {
  const headers = call.init.headers as Record<string, string>;
  return headers['Idempotency-Key'];
}

test('the section keeps its identity, the tactical statement and the unimplemented note', async () => {
  await connect();
  await mount();
  await serveCatalogue();

  const section = document.querySelector('section#jobs');
  expect(section).not.toBeNull();
  expect(section).toHaveAttribute('data-view', 'jobs');
  expect(element('jobs-title')).toHaveTextContent('Procesamiento asíncrono');

  for (const id of ['scenario-select', 'scenario-note', 'create-job', 'job-status', 'job-state', 'job-id', 'job-requested', 'refresh-job']) {
    expect(document.getElementById(id)).not.toBeNull();
  }

  // The action is administrative, and the view says so before the button.
  expect(section).toHaveTextContent(/ACCIÓN ADMINISTRATIVA/);
  // PM-15 (D-C): dispatching a job is the tactical half of the ratified matrix.
  expect(section).toHaveTextContent(/requiere el rol analista o admin/);

  // V1-P-06 — the obsolete absence is retired. The manual publication exists as
  // `POST /v1/risk/cycle/run`, so the view offers it as a real control, states its
  // administrative gate and points manual advance and re-evaluation at `#actions`,
  // where they really live. It no longer declares any of the three missing.
  expect(document.getElementById('publish-batch')).not.toBeNull();
  expect(document.getElementById('cycle-status')).not.toBeNull();
  expect(document.getElementById('batch-provenance')).not.toBeNull();
  expect(section).not.toHaveTextContent(/NO IMPLEMENTADO/i);
  expect(section).not.toHaveTextContent(/no existen? como endpoint/i);
  expect(section).toHaveTextContent(/#actions/);
  expect(element('cycle-note')).toHaveTextContent(/requiere admin/i);
});

test('requesting a batch posts the selected zone with a fresh idempotency key per creation', async () => {
  await connect();
  await mount();
  await serveCatalogue();

  fireEvent.click(element('create-job'));
  await flush();
  const first = fetchStub.callsFor(JOBS_URL);
  expect(first).toHaveLength(1);
  expect(first[0].init.method).toBe('POST');
  expect(JSON.parse(first[0].init.body as string)).toEqual({ zone_id: '05101' });
  expect(idempotencyKey(first[0])).toBe('key-1');

  await answer(JOBS_URL, { id: 'job', zone_id: '05101', state: 'queued' });

  fireEvent.click(element('create-job'));
  await flush();
  const second = fetchStub.callsFor(JOBS_URL);
  expect(second).toHaveLength(2);
  expect(idempotencyKey(second[1])).not.toBe(idempotencyKey(second[0]));
});

test('a published job confirms only the correlated zone, job and batch', async () => {
  await connect();
  await mount();
  await serveCatalogue();

  fireEvent.click(element('create-job'));
  await flush();
  await answer(JOBS_URL, { id: 'job', zone_id: '05101', state: 'queued' });
  expect(fetchStub.callsFor(JOB_URL)).toHaveLength(1);

  await answer(JOB_URL, { id: 'job', zone_id: '05101', state: 'published', batch_id: 'batch' });
  await answer(latestUrl('05101'), batch('05101', 'batch', 'job'));
  await answer(historyUrl('05101'), [batch('05101', 'batch', 'job')]);

  expect(element('job-status')).toHaveTextContent(/verificado/);
  expect(element('job-id')).toHaveTextContent('job');
});

test('a latest or history response for another batch cannot report the job as verified', async () => {
  await connect();
  await mount();
  await serveCatalogue();

  fireEvent.click(element('create-job'));
  await flush();
  await answer(JOBS_URL, { id: 'job', zone_id: '05101', state: 'published', batch_id: 'batch' });
  await answer(latestUrl('05101'), batch('05101', 'older', 'other'));
  await answer(historyUrl('05101'), [batch('05101', 'older', 'other')]);

  expect(element('job-status')).not.toHaveTextContent(/verificado/);
});

test('the selector lists the served catalogue and posts scenario_id only when one is chosen', async () => {
  await connect();
  await mount();
  await serveCatalogue();

  const select = element<HTMLSelectElement>('scenario-select');
  expect(select).not.toBeDisabled();
  expect([...select.options].map(option => option.value)).toEqual(['', 'mild', 'dry-windy']);
  expect(fetchStub.callsFor(SCENARIOS_URL)).toHaveLength(1);

  // Legacy mode: the field must be OMITTED, never sent empty, because the server
  // rejects an explicit null/empty scenario_id with 400.
  fireEvent.click(element('create-job'));
  await flush();
  const legacyBody = JSON.parse(fetchStub.callsFor(JOBS_URL)[0].init.body as string);
  expect(legacyBody).toEqual({ zone_id: '05101' });
  expect(Object.hasOwn(legacyBody, 'scenario_id')).toBe(false);
  await answer(JOBS_URL, { id: 'job', zone_id: '05101', state: 'queued' });

  // Selected scenario: the chosen id travels with the request.
  fireEvent.change(select, { target: { value: 'dry-windy' } });
  fireEvent.click(element('create-job'));
  await flush();
  const bodies = fetchStub.callsFor(JOBS_URL).map(call => JSON.parse(call.init.body as string));
  expect(bodies).toHaveLength(2);
  expect(bodies[1]).toEqual({ zone_id: '05101', scenario_id: 'dry-windy' });
});

test('a refused catalogue is never invented: the selector disables and the copy is honest', async () => {
  await connect();
  await mount();
  await answer(SCENARIOS_URL, { code: 'forbidden' }, 403);

  const select = element<HTMLSelectElement>('scenario-select');
  expect(select).toBeDisabled();
  expect([...select.options].map(option => option.value)).toEqual(['']);
  expect(element('scenario-note')).toHaveTextContent(/denegó el permiso para listar escenarios/);
  expect(element('scenario-note')).not.toHaveTextContent(/403/);
  expect(element('scenario-note')).toHaveTextContent(/datos de demostración heredados/);
});

test('a failed catalogue read falls back to the honest copy instead of a profile', async () => {
  await connect();
  await mount();
  await answer(SCENARIOS_URL, { code: 'unavailable' }, 500);

  expect(element<HTMLSelectElement>('scenario-select')).toBeDisabled();
  expect(element('scenario-note')).toHaveTextContent(/No fue posible cargar el catálogo de escenarios/);
});

test('the deadline stops a slow cycle before the attempt cap and reports an unconfirmed completion', async () => {
  await connect();
  await mount();
  await serveCatalogue();

  fireEvent.click(element('create-job'));
  await flush();
  await answer(JOBS_URL, { id: 'job', zone_id: '05101', state: 'queued' });

  // A 2.5 s read latency keeps every transport read inside its own 10 s bound
  // while the cycle as a whole crosses the 65 s view deadline after ~15 polls,
  // well before the 30-attempt cap. The view must stop and report the expiry.
  const queued = { id: 'job', zone_id: '05101', state: 'queued' };
  while (
    fetchStub.callsFor(JOB_URL).length < timing.maxPollAttempts &&
    !/agotado/.test(element('job-status').textContent ?? '')
  ) {
    await tick(2500);
    await answer(JOB_URL, queued);
    await tick(timing.pollIntervalMs);
  }

  const polls = fetchStub.callsFor(JOB_URL).length;
  expect(element('job-status')).toHaveTextContent(/agotado/);
  expect(element('job-status')).not.toHaveTextContent(/publicado/i);
  expect(element('job-status')).not.toHaveTextContent(/bajo/i);
  expect(element('refresh-job')).not.toBeDisabled();
  // The deadline, not the attempt cap, stopped the cycle, and no correlated
  // batch read was claimed.
  expect(polls).toBeLessThan(timing.maxPollAttempts);
  expect(fetchStub.callsFor(latestUrl('05101'))).toHaveLength(0);
});

test('manual refresh restarts a bounded poll and discards a job from another zone', async () => {
  await connect();
  await mount();
  await serveCatalogue();

  fireEvent.click(element('create-job'));
  await flush();
  await answer(JOBS_URL, { id: 'job', zone_id: '05101', state: 'queued' });
  await answer(JOB_URL, { id: 'job', zone_id: '05101', state: 'queued' });

  fireEvent.click(element('refresh-job'));
  await flush();
  expect(fetchStub.callsFor(JOB_URL)).toHaveLength(2);

  await answer(JOB_URL, { id: 'job', zone_id: '05102', state: 'published', batch_id: 'wrong' });
  expect(element('job-status')).toHaveTextContent(/otra solicitud u otra zona/);
});

test('queued responses schedule at most maxPollAttempts polls', async () => {
  await connect();
  await mount();
  await serveCatalogue();

  fireEvent.click(element('create-job'));
  await flush();
  await answer(JOBS_URL, { id: 'job', zone_id: '05101', state: 'queued' });

  const queued = { id: 'job', zone_id: '05101', state: 'queued' };
  for (let attempt = 0; attempt < timing.maxPollAttempts; attempt += 1) {
    await answer(JOB_URL, queued);
    if (attempt < timing.maxPollAttempts - 1) await tick(timing.pollIntervalMs);
  }

  expect(fetchStub.callsFor(JOB_URL)).toHaveLength(timing.maxPollAttempts);
  expect(element('job-status')).toHaveTextContent(/agotó/);
});

test('a create or poll answer for a superseded zone is discarded', async () => {
  await connect();
  await mount();
  await serveCatalogue();

  fireEvent.click(element('create-job'));
  await flush();
  act(() => selectZone('05102'));
  await answer(JOBS_URL, { id: 'old', zone_id: '05101', state: 'published', batch_id: 'old-batch' });
  expect(element('job-id')).not.toHaveTextContent('old');

  // A job for the new zone, then a selection move while its poll is in flight:
  // the late answer must not chain a correlated read for the old zone.
  fireEvent.click(element('create-job'));
  await flush();
  await answer(JOBS_URL, { id: 'job', zone_id: '05102', state: 'queued' });
  expect(fetchStub.callsFor(JOB_URL)).toHaveLength(1);
  act(() => selectZone('05101'));
  await answer(JOB_URL, { id: 'job', zone_id: '05102', state: 'published', batch_id: 'late' });
  expect(fetchStub.callsFor(latestUrl('05102'))).toHaveLength(0);
  expect(element('job-id')).not.toHaveTextContent('job');
});

test('an accepted batch is reported as accepted and in progress, without the raw status code', async () => {
  await connect();
  await mount();
  await serveCatalogue();

  fireEvent.click(element('create-job'));
  await flush();
  await answer(JOBS_URL, ACCEPTED_JOB, 202);

  const status = element('job-status');
  // 202 with the job body is an ACCEPTANCE: the page must not read it as a
  // failure and must not show the HTTP status to an operator.
  expect(status).not.toHaveTextContent('202');
  expect(status).not.toHaveTextContent(/No se pudo/);
  expect(status).toHaveTextContent(/aceptad/i);
  expect(status).toHaveTextContent(/proces/i);
  // The acceptance is announced, not only repainted: `#job-status` is the
  // panel's live region.
  expect(status).toHaveAttribute('role', 'status');
  expect(status).toHaveAttribute('aria-live', 'polite');
});

test('a genuine failure still names what failed', async () => {
  await connect();
  await mount();
  await serveCatalogue();

  fireEvent.click(element('create-job'));
  await flush();
  await answer(JOBS_URL, { code: 'storage_unavailable' }, 503);

  // Keeping the acceptance copy must not soften a real failure: the operator
  // still learns which action failed and what the server answered.
  expect(element('job-status')).toHaveTextContent(/No se pudo enviar la solicitud de análisis/);
  expect(element('job-status')).toHaveTextContent(/503/);
});

test('the batch in progress is shared with the map and dropped once it is published', async () => {
  await connect();
  await mount();
  await serveCatalogue();

  expect(getJobProgress()).toEqual({ kind: 'idle', zone: '' });

  fireEvent.click(element('create-job'));
  await flush();
  // The request alone is progress. Without this the map can only see "no level"
  // while the batch it was asked for is being built (issue #96).
  expect(getJobProgress()).toEqual({ kind: 'processing', zone: '05101' });

  await answer(JOBS_URL, ACCEPTED_JOB, 202);
  expect(getJobProgress()).toEqual({ kind: 'processing', zone: '05101' });

  await answer(JOB_URL, { ...ACCEPTED_JOB, state: 'published', batch_id: 'batch' });
  await answer(latestUrl('05101'), batch('05101', 'batch', 'job'));
  await answer(historyUrl('05101'), [batch('05101', 'batch', 'job')]);

  // Publication is a fact, not a pending state: the map stops claiming progress
  // and its level comes from the batch reads it already makes.
  expect(element('job-status')).toHaveTextContent(/verificado/);
  expect(getJobProgress()).toEqual({ kind: 'idle', zone: '' });
});

test('a failed request is shared as a failure, not as a batch in process', async () => {
  await connect();
  await mount();
  await serveCatalogue();

  fireEvent.click(element('create-job'));
  await flush();
  await answer(JOBS_URL, { code: 'storage_unavailable' }, 503);

  expect(getJobProgress()).toEqual({ kind: 'failed', zone: '05101' });
});

test('a 202 without a usable job body is a failure, never a silent acceptance', async () => {
  await connect();
  await mount();
  await serveCatalogue();

  fireEvent.click(element('create-job'));
  await flush();
  await answer(JOBS_URL, { code: 'accepted_without_job' }, 202);

  // The acceptance is keyed on a readable job, not on the status alone: a 202
  // the page cannot use leaves it unable to say a batch is in progress.
  expect(element('job-status')).toHaveTextContent(/No se pudo enviar la solicitud de análisis/);
  expect(element('job-status')).not.toHaveTextContent(/aceptad/i);
  expect(element('job-status')).not.toHaveTextContent(/proces/i);
});

test('a 403 reads as a permission denial, not as a missing service', async () => {  await connect();
  await mount();
  await serveCatalogue();

  fireEvent.click(element('create-job'));
  await flush();
  await answer(JOBS_URL, { code: 'forbidden' }, 403);

  expect(element('job-status')).toHaveTextContent(/denegó el permiso para esta acción/);
  expect(element('job-status')).not.toHaveTextContent(/403/);
});

test('logout resets the selector and stops polling', async () => {
  await connect();
  await mount();
  await serveCatalogue();
  fireEvent.change(element<HTMLSelectElement>('scenario-select'), { target: { value: 'mild' } });

  fireEvent.click(element('create-job'));
  await flush();
  await answer(JOBS_URL, { id: 'job', zone_id: '05101', state: 'queued' });

  act(() => resetSession());
  await flush();

  const select = element<HTMLSelectElement>('scenario-select');
  expect(select).toBeDisabled();
  expect([...select.options].map(option => option.value)).toEqual(['']);
  expect(select.value).toBe('');
  expect(element('job-id')).toHaveTextContent('—');

  await tick(timing.pollIntervalMs);
  expect(fetchStub.callsFor(JOB_URL)).toHaveLength(1);
});

test('unmounting stops the poll timer', async () => {
  await connect();
  const { unmount } = await mount();
  await serveCatalogue();

  fireEvent.click(element('create-job'));
  await flush();
  await answer(JOBS_URL, { id: 'job', zone_id: '05101', state: 'queued' });
  expect(fetchStub.callsFor(JOB_URL)).toHaveLength(1);

  unmount();
  await tick(timing.pollIntervalMs * 2);
  expect(fetchStub.callsFor(JOB_URL)).toHaveLength(1);
});

// ── T7 — board 16's real flow, without the queue or the G6 actions ─────────
// Board 16 explains the asynchronous route before offering anything: request,
// bounded poll, the server decides the publication, then a correlated read. That
// explanation is true of this view today, so it is ported. The board's
// illustrative queue and its three publish/advance/reevaluate controls are not:
// the service has no such endpoint and the view already declares that absence.
test('the flow panel states the real server sequence and offers no simulated action (T7)', async () => {
  await connect();
  await mount();
  await serveCatalogue();

  const flow = document.getElementById('jobs-flow');
  expect(flow).not.toBeNull();
  expect(flow?.querySelector('h3#jobs-flow-title')).toHaveTextContent('El servidor decide y publica');
  expect(flow?.querySelectorAll('.ops-step')).toHaveLength(4);
  expect(flow).toHaveTextContent(/solicitud de análisis/i);
  expect(flow).not.toHaveTextContent(/\/v1\/|\b202\b|\b403\b/);
  // S10.1 — the whole rendered page speaks product vocabulary: no route, no status
  // code, no token, no fixture, no gateway.
  expect(document.body.textContent ?? '').not.toMatch(
    /\/v1\/|\b202\b|\b401\b|\b403\b|token|payload|fixture|gateway|keycloak|scheduler|evaluation_trigger/i,
  );
  expect(flow).toHaveTextContent(/La publicación la decide el servidor/i);
  // The deadline rule survives verbatim: an expired read is never a publication.
  expect(flow).toHaveTextContent(/publicación sin verificar, nunca un nivel bajo/i);

  // Plain explanation only: the flow adds no control that would perform one of
  // the three actions the service cannot back, and the real request control stays
  // outside it.
  expect(flow?.querySelectorAll('button, a, input, select')).toHaveLength(0);
  expect(flow?.querySelector('#create-job')).toBeNull();
});

// ── V1-P-06 — manual publication, its provenance and its refusals ─────────
// The three G6 actions now exist as authenticated endpoints with a role gate.
// This view offers the one that belongs to it — publishing a batch now — and
// shows the provenance the publication records, instead of claiming that no
// endpoint exists. The route takes no body: the actor is the verified token
// subject, so the page must never send one.
test('manual publication posts an empty body and reports the cycle it ran', async () => {
  await connect();
  await mount();
  await serveCatalogue();

  fireEvent.click(element('publish-batch'));
  await flush();

  const calls = fetchStub.callsFor(CYCLE_URL);
  expect(calls).toHaveLength(1);
  expect(calls[0].init.method).toBe('POST');
  // No body and no client-supplied actor: the server reads the operator from the
  // verified token and refuses any body that names one.
  expect(calls[0].init.body).toBeUndefined();
  expect(Object.keys((calls[0].init.headers ?? {}) as Record<string, string>)).not.toContain('Idempotency-Key');

  await answer(CYCLE_URL, cycleResult());

  expect(element('cycle-status')).toHaveTextContent(/completo/i);
  expect(element('cycle-status')).toHaveTextContent(/1 zona publicada/i);
  expect(element<HTMLButtonElement>('publish-batch')).not.toBeDisabled();
});

test('a published batch shows the provenance the evaluation recorded', async () => {
  await connect();
  await mount();
  await serveCatalogue();

  fireEvent.click(element('publish-batch'));
  await flush();
  await answer(CYCLE_URL, cycleResult());

  // The page re-reads the selected zone's last batch, which is what the risk
  // views paint, and states who produced it.
  expect(fetchStub.callsFor(latestUrl('05101'))).toHaveLength(1);
  await answer(latestUrl('05101'), batch('05101', 'batch-cycle', 'job-cycle', {
    evaluation_trigger: 'manual',
    evaluated_by: 'operator-ana',
  }));

  const provenance = element('batch-provenance');
  expect(provenance).toHaveTextContent(/manual/i);
  expect(provenance).toHaveTextContent('operator-ana');
  expect(provenance).toHaveTextContent(/batch-cycle/);
  expect(getZoneLevels().get('05101')).toBe('alto');
});

test('a scheduled batch states that nobody requested the evaluation', async () => {
  await connect();
  await mount();
  await serveCatalogue();

  fireEvent.click(element('publish-batch'));
  await flush();
  await answer(CYCLE_URL, cycleResult());
  await answer(latestUrl('05101'), batch('05101', 'batch-auto', 'job-auto', {
    evaluation_trigger: 'scheduler',
    evaluated_by: null,
  }));

  const provenance = element('batch-provenance');
  expect(provenance).toHaveTextContent(/programada/);
  // A scheduled run has no actor, and the panel says so instead of inventing one.
  expect(provenance).toHaveTextContent(/sin operador|nadie la solicitó/i);
});

test('a viewer is refused with the role message and no publication is claimed', async () => {
  await connect();
  await mount();
  await serveCatalogue();

  fireEvent.click(element('publish-batch'));
  await flush();
  await answer(CYCLE_URL, { code: 'forbidden' }, 403);

  expect(element('cycle-status')).toHaveTextContent(/denegó el permiso para publicar ahora/);
  expect(element('cycle-status')).not.toHaveTextContent(/403/);
  expect(element('cycle-status')).toHaveTextContent(/viewer/);
  // Nothing was published, so nothing is read back and nothing is claimed.
  expect(fetchStub.callsFor(latestUrl('05101'))).toHaveLength(0);
  expect(element<HTMLButtonElement>('publish-batch')).not.toBeDisabled();
});

// S5.7 — a 401 on the write still reports the refusal and claims no publication,
// but it now expires the session instead of closing it: the page stays mounted.
test('an unauthenticated answer expires the session instead of reporting a publication (S5.7)', async () => {
  await connect();
  await mount();
  await serveCatalogue();

  fireEvent.click(element('publish-batch'));
  await flush();
  await answer(CYCLE_URL, { code: 'unauthorized' }, 401);

  // 401 is not a 403: the session expired, so the view states the refusal the
  // operator can act on instead of falling back to the neutral "no manual
  // publication here" sentence (T7).
  expect(isSessionExpired()).toBe(true);
  expect(getSessionSnapshot().status).toBe('signed-in');
  expect(document.getElementById('jobs')).toBeInTheDocument();
  expect(element('cycle-status')).toHaveTextContent(/sesión expiró/i);
  expect(element('cycle-status')).toHaveTextContent(/No se publicó ninguna evaluación/);
  expect(element('cycle-status')).not.toHaveTextContent(/Sin publicación manual en esta vista/);
  expect(element('cycle-status')).not.toHaveTextContent(/denegó el permiso/);
  expect(fetchStub.callsFor(latestUrl('05101'))).toHaveLength(0);
});

test('a gateway with no cycle configured states the 503 instead of an empty publication', async () => {
  await connect();
  await mount();
  await serveCatalogue();

  fireEvent.click(element('publish-batch'));
  await flush();
  await answer(CYCLE_URL, { code: 'cycle_unavailable' }, 503);

  expect(element('cycle-status')).toHaveTextContent(/no tiene un ciclo configurado/i);
  expect(element('cycle-status')).not.toHaveTextContent(/\b503\b|cycle_unavailable/);
  expect(element('cycle-status')).not.toHaveTextContent(/publicado/i);
  expect(fetchStub.callsFor(latestUrl('05101'))).toHaveLength(0);
});

test('an incomplete cycle names the zones that failed and still reads the selected one back', async () => {
  await connect();
  await mount();
  await serveCatalogue();

  fireEvent.click(element('publish-batch'));
  await flush();
  await answer(CYCLE_URL, cycleResult(false));

  expect(element('cycle-status')).toHaveTextContent(/incompleto/i);
  expect(element('cycle-status')).toHaveTextContent('05101');
  expect(element('cycle-status')).toHaveTextContent('validation_failed');
});

test('the manual publication is unavailable without a session', async () => {
  await mount();
  await flush();

  const button = element<HTMLButtonElement>('publish-batch');
  expect(button).toBeDisabled();
  expect(element('cycle-status')).toHaveTextContent(/inicia sesión para publicar ahora/i);
  expect(fetchStub.callsFor(CYCLE_URL)).toHaveLength(0);
});
