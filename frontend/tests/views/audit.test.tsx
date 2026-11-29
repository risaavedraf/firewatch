import { act, render, waitFor } from '@testing-library/react';

import { gatewayOrigin, issuer, pkceTransactionKey } from '../../src/config';
import { completeLogin, getAccessToken, getSessionSnapshot, isSessionExpired, resetSession } from '../../src/core/session';
import { AuditView } from '../../src/views/AuditView';
import type { AuditEntry } from '../../src/types/api';

import {
  createCryptoStub,
  createFetchStub,
  createStorageStub,
  flush,
  jwt,
} from '../core/harness';

// N8b — the activity register (S13/S17/S1/S2). `/v1/audit` is a parameterless
// `GET` read, and the ratified D-C matrix answers it for viewer, analista and
// admin (`odd/plan-produccion/16-producto-mandante.md`, row «Consultas `GET`»),
// exactly as the Go role tests pin it (`roles_test.go`, `api_test.go`). The view
// renders the durable metadata the endpoint now carries: its own stable
// `event_id`, the verified `actor_name` (falling back to the opaque `actor_id`
// when no name was captured), `action`, `event_kind`, the free-text `detail`, and
// the legacy `job_id`, `trace_id` and `occurred_at`. A 403 is stated as what it
// is — a token that declares none of the three roles — and an entry that does not
// say WHAT happened and WHEN fails closed.
//
// The transport, storage and crypto are stubbed exactly as `tests/core/harness.ts`
// establishes; the real `window` stays in place because this is a DOM render.

const AUDIT_URL = `${gatewayOrigin}/v1/audit`;
const TOKEN_URL = `${issuer}/protocol/openid-connect/token`;
const ADMIN_TOKEN = jwt({ realm_access: { roles: ['viewer', 'admin'] } });
const VIEWER_TOKEN = jwt({ realm_access: { roles: ['viewer'] } });

// auditEntry is the shape the service returns for one row. Overrides keep each
// case focused on the field it exercises instead of repeating nine keys.
function auditEntry(overrides: Partial<AuditEntry> = {}): AuditEntry {
  return {
    event_id: 'audit-1',
    actor_id: 'actor-opaco-1',
    actor_name: 'Demo Admin',
    action: 'job.requested',
    event_kind: 'mutation',
    detail: 'Solicitud de trabajo para la zona valparaiso-demo',
    job_id: 'job-1',
    trace_id: 'trace-1',
    occurred_at: '2026-01-01T00:00:00Z',
    ...overrides,
  };
}

let fetchStub: ReturnType<typeof createFetchStub>;
let storageStub: ReturnType<typeof createStorageStub>;

function setup(): void {
  fetchStub = createFetchStub();
  storageStub = createStorageStub();
  vi.stubGlobal('fetch', fetchStub.fetch);
  vi.stubGlobal('sessionStorage', storageStub.storage);
  vi.stubGlobal('crypto', createCryptoStub());
  resetSession();
}

async function connect(token: string): Promise<void> {
  storageStub.storage.setItem(pkceTransactionKey, JSON.stringify({ state: 's', verifier: 'verifier' }));
  const login = completeLogin('?code=code-1&state=s');
  await flush();
  fetchStub.answer(TOKEN_URL, { access_token: token, id_token: 'id-token' });
  await login;
}

// `answerAudit` resolves the pending `/v1/audit` request inside `act`, so the
// state update the transport settles is flushed before the assertions run.
async function answerAudit(body: unknown, status = 200, requestId = ''): Promise<void> {
  await act(async () => {
    fetchStub.answer(AUDIT_URL, body, status, requestId);
    await flush();
  });
}

function text(id: string): string {
  return document.getElementById(id)?.textContent ?? '';
}

function badgeText(): string {
  return text('audit-badge');
}

function cells(): string[] {
  return [...document.querySelectorAll('#audit-rows tr td')].map(cell => cell.textContent ?? '');
}

beforeEach(() => {
  setup();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

test('the audit panel carries the durable event columns and no longer declares them unimplemented', async () => {
  await connect(ADMIN_TOKEN);
  const { container } = render(<AuditView />);

  const section = container.querySelector('section#audit') as HTMLElement | null;
  expect(section).not.toBeNull();
  expect(section).toHaveAttribute('data-view', 'audit');

  for (const id of [
    'audit',
    'audit-title',
    'audit-badge',
    'audit-status',
    'audit-table',
    'audit-rows',
    'audit-count',
    'audit-refresh',
  ]) {
    expect(document.getElementById(id), id).not.toBeNull();
  }

  // The retired mockup's fields now have a backend: the panel must not carry the
  // old "not implemented" note anymore.
  expect(document.getElementById('audit-unimplemented')).toBeNull();
  expect(text('audit-status')).not.toMatch(/Aún no implementado/i);

  await waitFor(() => {
    expect(fetchStub.callsFor(AUDIT_URL)).toHaveLength(1);
  });
  const headerCells = [...document.querySelectorAll('#audit-table thead th')].map(cell => cell.textContent);
  expect(headerCells).toEqual([
    'Evento (event_id)',
    'Actor (nombre o actor_id)',
    'Acción',
    'Tipo',
    'Detalle',
    'Solicitud de análisis (job_id)',
    'Traza (trace_id)',
    'Ocurrido (occurred_at)',
  ]);
  expect(document.querySelector('.panel-note')?.textContent).toMatch(/identidad verificada/i);
  // The standing note states the ratified access rule, not an administrators-only
  // endpoint: the matrix answers «Consultas GET» for viewer, analista and admin.
  expect(document.querySelector('.panel-note')?.textContent).toMatch(/viewer, analista y admin/i);
  expect(document.querySelector('.panel-note')?.textContent).not.toMatch(/solo administradores/i);
});

test('the panel reads the parameterless GET endpoint once and renders the durable metadata verbatim', async () => {
  await connect(ADMIN_TOKEN);
  render(<AuditView />);

  await waitFor(() => {
    expect(fetchStub.callsFor(AUDIT_URL)).toHaveLength(1);
  });
  const call = fetchStub.callsFor(AUDIT_URL)[0];
  expect(call.url).toBe(AUDIT_URL);
  expect((call.init.headers as Record<string, string>).Authorization).toBe(`Bearer ${ADMIN_TOKEN}`);

  await answerAudit([
    auditEntry(),
    auditEntry({
      event_id: 'audit-2',
      actor_id: 'system',
      actor_name: null,
      action: 'batch.published',
      detail: null,
      job_id: 'job-2',
      trace_id: 'trace-2',
      occurred_at: '2026-01-02T00:00:00Z',
    }),
    auditEntry({
      event_id: 'audit-3',
      actor_id: 'consulta-actor',
      actor_name: 'Demo Viewer',
      action: 'risk.current.read',
      event_kind: 'query',
      detail: 'Consulta del riesgo actual',
      job_id: null,
      trace_id: 'trace-3',
      occurred_at: '2026-01-03T00:00:00Z',
    }),
  ]);

  const rows = [...document.querySelectorAll('#audit-rows tr')];
  expect(rows).toHaveLength(3);
  expect([...rows[0].querySelectorAll('td')].map(cell => cell.textContent)).toEqual([
    'audit-1',
    'Demo Admin',
    'job.requested',
    'Mutación',
    'Solicitud de trabajo para la zona valparaiso-demo',
    'job-1',
    'trace-1',
    '2026-01-01T00:00:00Z',
  ]);
  // No verified name was captured for the system record: the page falls back to
  // the opaque actor_id and never invents a display name.
  expect([...rows[1].querySelectorAll('td')].map(cell => cell.textContent)).toEqual([
    'audit-2',
    'system',
    'batch.published',
    'Mutación',
    'No informado',
    'job-2',
    'trace-2',
    '2026-01-02T00:00:00Z',
  ]);
  // A query record is shown as a query and has no job to show.
  expect([...rows[2].querySelectorAll('td')].map(cell => cell.textContent)).toEqual([
    'audit-3',
    'Demo Viewer',
    'risk.current.read',
    'Consulta',
    'Consulta del riesgo actual',
    'No informado',
    'trace-3',
    '2026-01-03T00:00:00Z',
  ]);
  expect(text('audit-count')).toBe('3');
  expect(badgeText()).toBe('LEÍDO');
  expect(document.getElementById('audit-table')?.hasAttribute('hidden')).toBe(false);
  expect(text('audit-status')).toMatch(/Registro real devuelto por el servicio/);
  expect(text('audit-status')).not.toMatch(/\/v1\/|\bGET\b/);
  // The read states the ratified policy instead of repeating the retired
  // administrators-only claim.
  expect(text('audit-status')).toMatch(/viewer, analista y admin/i);
  expect(text('audit-status')).not.toMatch(/solo administradores/i);
  expect((document.getElementById('audit-refresh') as HTMLButtonElement).disabled).toBe(false);

  // Nothing the endpoint does not provide is rendered: no severity and no
  // Spanish gloss of the action enum.
  expect(text('audit-status')).not.toMatch(/severidad|riesgo/i);
});

test('a 403 renders an explicit reason instead of hiding the panel: it names the roles the matrix grants', async () => {
  await connect(VIEWER_TOKEN);
  render(<AuditView />);

  await waitFor(() => {
    expect(fetchStub.callsFor(AUDIT_URL)).toHaveLength(1);
  });
  // The transport reads the request id from the `X-Request-ID` response header.
  await answerAudit({ code: 'forbidden' }, 403, 'req-9');

  const status = text('audit-status');
  expect(badgeText()).toBe('SIN PERMISO');
  expect(status).toMatch(/permiso/i);
  expect(status).not.toMatch(/\b403\b/);
  // The ratified D-C matrix grants this read to viewer, analista and admin, so the
  // refusal now states that a token declaring one of them never sees it.
  expect(status).toMatch(/viewer, analista y admin/i);
  expect(status).toMatch(/matriz de permisos ratificada/i);
  expect(status).toMatch(/administrador/i);
  expect(status).not.toMatch(/forbidden/);
  expect(status).toMatch(/req-9/);
  expect(document.querySelectorAll('#audit-rows tr')).toHaveLength(0);
  expect(document.getElementById('audit-table')?.hasAttribute('hidden')).toBe(true);
  expect(text('audit-count')).toBe('—');
});

test('a viewer reaches the audit view and reads the register the server returns', async () => {
  await connect(VIEWER_TOKEN);
  const { container } = render(<AuditView />);

  // The view exists and its control is offered to a viewer: the server, not the
  // client, decides the permission.
  expect(container.querySelector('section#audit')).not.toBeNull();
  const refresh = document.getElementById('audit-refresh') as HTMLButtonElement;
  expect(refresh.hidden).toBe(false);

  await waitFor(() => {
    expect(fetchStub.callsFor(AUDIT_URL)).toHaveLength(1);
  });
  expect((fetchStub.callsFor(AUDIT_URL)[0].init.headers as Record<string, string>).Authorization).toBe(
    `Bearer ${VIEWER_TOKEN}`,
  );

  // The ratified matrix grants this read to viewer, so the answer is a plain read
  // of rows rather than a refusal the client would have predicted.
  await answerAudit([auditEntry({ event_id: 'audit-viewer', actor_name: 'Demo Viewer', event_kind: 'query' })]);
  expect(badgeText()).toBe('LEÍDO');
  expect(document.querySelectorAll('#audit-rows tr')).toHaveLength(1);
  expect(text('audit-count')).toBe('1');
  expect(text('audit-status')).toMatch(/viewer, analista y admin/i);
  expect(text('audit-status')).not.toMatch(/solo administradores/i);
  expect(refresh.disabled).toBe(false);
});

// expectMalformed drives one fresh render through a response the register must
// refuse as a whole: an unusable body never paints partial or invented rows.
async function expectMalformed(body: unknown): Promise<void> {
  setup();
  await connect(ADMIN_TOKEN);
  const view = render(<AuditView />);
  await waitFor(() => {
    expect(fetchStub.callsFor(AUDIT_URL)).toHaveLength(1);
  });
  await answerAudit(body);
  expect(badgeText()).toBe('NO DISPONIBLE');
  expect(document.querySelectorAll('#audit-rows tr')).toHaveLength(0);
  expect(document.getElementById('audit-table')?.hasAttribute('hidden')).toBe(true);
  view.unmount();
}

test('the register fails closed unless every entry states its own event id, action, time and kind', async () => {
  // A body that is not an array of events is not a register.
  await expectMalformed({ code: 'unexpected' });

  // An entry without an action and a time is not an event: nothing is invented.
  await expectMalformed([{ actor_id: 'a', job_id: 'j', trace_id: 't' }]);

  // The durable event id is required: without it the page cannot key a row.
  await expectMalformed([auditEntry({ event_id: '' })]);

  // The kind is a closed vocabulary, not free text.
  await expectMalformed([
    {
      event_id: 'audit-9',
      actor_id: 'a',
      actor_name: null,
      action: 'cualquier.valor',
      event_kind: 'lectura',
      detail: null,
      job_id: null,
      trace_id: 't',
      occurred_at: '2026-01-01T00:00:00Z',
    },
  ]);
});

test('an omitted nullable field is labelled in place, never filled in from another field', async () => {
  await connect(ADMIN_TOKEN);
  render(<AuditView />);
  await waitFor(() => {
    expect(fetchStub.callsFor(AUDIT_URL)).toHaveLength(1);
  });
  await answerAudit([
    auditEntry({
      event_id: 'audit-9',
      actor_id: 'a',
      actor_name: null,
      action: 'cualquier.valor',
      detail: null,
      job_id: null,
      trace_id: '',
    }),
  ]);
  expect(cells()).toEqual([
    'audit-9',
    'a',
    'cualquier.valor',
    'Mutación',
    'No informado',
    'No informado',
    'No informado',
    '2026-01-01T00:00:00Z',
  ]);
});

test('the refresh control re-reads the same parameterless endpoint and an empty register is a real zero', async () => {
  await connect(ADMIN_TOKEN);
  render(<AuditView />);
  await waitFor(() => {
    expect(fetchStub.callsFor(AUDIT_URL)).toHaveLength(1);
  });
  await answerAudit([auditEntry()]);
  expect(document.querySelectorAll('#audit-rows tr')).toHaveLength(1);

  act(() => {
    (document.getElementById('audit-refresh') as HTMLButtonElement).click();
  });
  await waitFor(() => {
    expect(fetchStub.callsFor(AUDIT_URL)).toHaveLength(2);
  });
  expect(fetchStub.callsFor(AUDIT_URL)[1].url).toBe(AUDIT_URL);
  expect(badgeText()).toBe('CONSULTANDO');

  await answerAudit([]);
  expect(badgeText()).toBe('LEÍDO');
  expect(text('audit-count')).toBe('0');
  expect(document.querySelectorAll('#audit-rows tr')).toHaveLength(0);
  expect(text('audit-status')).toMatch(/sin eventos/);
});

test('closing the session clears the register and a fenced reply cannot repaint it', async () => {
  await connect(ADMIN_TOKEN);
  render(<AuditView />);
  await waitFor(() => {
    expect(fetchStub.callsFor(AUDIT_URL)).toHaveLength(1);
  });
  await answerAudit([auditEntry()]);
  expect(document.querySelectorAll('#audit-rows tr')).toHaveLength(1);

  // Start a read, then close the session while it is in flight.
  act(() => {
    (document.getElementById('audit-refresh') as HTMLButtonElement).click();
  });
  await waitFor(() => {
    expect(fetchStub.callsFor(AUDIT_URL)).toHaveLength(2);
  });
  act(() => {
    resetSession();
  });

  expect(badgeText()).toBe('SIN CONSULTAR');
  expect(document.querySelectorAll('#audit-rows tr')).toHaveLength(0);
  expect(text('audit-count')).toBe('—');
  expect(document.getElementById('audit-table')?.hasAttribute('hidden')).toBe(true);
  expect((document.getElementById('audit-refresh') as HTMLButtonElement).disabled).toBe(true);

  // The late reply owns nothing: it must not repaint the closed panel.
  await answerAudit([auditEntry({ event_id: 'audit-late', actor_id: 'late', action: 'batch.published' })]);
  expect(document.querySelectorAll('#audit-rows tr')).toHaveLength(0);
  expect(badgeText()).toBe('SIN CONSULTAR');
  expect(text('audit-status')).toBe('Conecta un token autorizado para consultar el registro de actividad.');
});

// S5 — a refusal expires the session instead of closing it. The register keeps its
// own answer, the workspace stays mounted, and the expired flow states no code.
test('a refused register read expires the session and keeps the register mounted (S5.3)', async () => {
  await connect(ADMIN_TOKEN);
  render(<AuditView />);
  await waitFor(() => {
    expect(fetchStub.callsFor(AUDIT_URL)).toHaveLength(1);
  });

  await answerAudit({ code: 'unauthorized' }, 401);

  expect(isSessionExpired()).toBe(true);
  expect(getSessionSnapshot().status).toBe('signed-in');
  expect(getAccessToken()).toBe('');
  expect(document.getElementById('audit')).toBeInTheDocument();
  expect(text('audit-status')).not.toBe('Conecta un token autorizado para consultar el registro de actividad.');
  expect(text('audit-status')).not.toMatch(/rechazó el token/i);
  expect(text('audit-status')).not.toMatch(/\b401\b/);
});

// ── T7 — board 18's head and the four answers the register can give ────────
// Board 18 puts the head inside the register card and lists what each response
// declares. The production register keeps the title inside the card (its panel
// owns the padding) and the list names exactly the four branches the view can
// render: read, 403, unavailable and the real empty answer.
test('the register keeps its head inside the panel and states its four answers (T7)', async () => {
  await connect(ADMIN_TOKEN);
  render(<AuditView />);

  const panel = document.querySelector('article.panel.audit-panel');
  const head = document.getElementById('audit-head');
  expect(panel).not.toBeNull();
  expect(head).not.toBeNull();
  expect(panel?.querySelector('#audit-head h2#audit-title')).not.toBeNull();
  expect(head?.querySelector('.eyebrow')).toHaveTextContent('COORDINACIÓN');
  // The access chip states the ratified policy: this read is granted to all three
  // declared roles, so the head must not claim an administrators-only endpoint.
  expect(document.getElementById('audit-access')).toHaveTextContent('viewer · analista · admin');
  expect(head).not.toHaveTextContent('Solo admin');
  // The badge keeps its own id and only states what the register observed.
  expect(document.getElementById('audit-badge')).not.toBeNull();

  const states = document.getElementById('audit-states');
  expect(states).not.toBeNull();
  expect(states?.querySelectorAll('li')).toHaveLength(4);
  expect(states).toHaveTextContent(/Leído/);
  expect(states).toHaveTextContent(/Sin permiso/);
  expect(states).not.toHaveTextContent(/403/);
  expect(states).toHaveTextContent(/No disponible/);
  expect(states).toHaveTextContent(/Vacío/);
  // The register is still one table with one named scroll region.
  expect(document.querySelectorAll('#audit .table-wrap')).toHaveLength(1);

  await answerAudit([]);
});
