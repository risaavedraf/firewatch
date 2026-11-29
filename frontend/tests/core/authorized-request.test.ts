// S5 — the shared transport that owns the expiry decision.
//
// Every authenticated read in the application goes through `authorizedRequest`.
// These rules are the whole contract of that helper:
//   1. a `401` for a bearer the session still holds triggers exactly ONE renewal,
//      and a successful renewal retries the original request once;
//   2. a second refusal is returned as it is — no second renewal;
//   3. a failed renewal expires the session, sends no retry, and leaves the public
//      session snapshot (the workspace mount gate) untouched;
//   4. an expired session starts no renewal at all, so a background poll cannot
//      become a token-endpoint storm;
//   5. a request that carried no bearer, and a `401` for a bearer the session no
//      longer holds, are never renewed;
//   6. an aborted caller is an abort, never an expiry — not even for the other
//      callers sharing the renewal it started;
//   7. a renewal with no judgeable answer (5xx, network, timeout) is transient:
//      the session is not expired.
import { clientID, gatewayOrigin, issuer, pkceTransactionKey } from '../../src/config';
import { authorizedRequest } from '../../src/core/authorized-request';
import {
  completeLogin,
  getAccessToken,
  getSessionSnapshot,
  isSessionExpired,
  resetSession,
} from '../../src/core/session';

import { createCryptoStub, createFetchStub, createStorageStub, createWindowStub, flush, jwt } from './harness';

const TOKEN_URL = `${issuer}/protocol/openid-connect/token`;
const ZONES_URL = `${gatewayOrigin}/v1/risk/zones`;
const BATCHES_URL = `${gatewayOrigin}/v1/risk/batches`;
const READY_URL = `${gatewayOrigin}/health/ready`;
const REFRESH = 'refresh-token-1';

let fetchStub: ReturnType<typeof createFetchStub>;
let storageStub: ReturnType<typeof createStorageStub>;
let windowStub: ReturnType<typeof createWindowStub>;

function setup(): void {
  fetchStub = createFetchStub();
  storageStub = createStorageStub();
  windowStub = createWindowStub();
  vi.stubGlobal('fetch', fetchStub.fetch);
  vi.stubGlobal('sessionStorage', storageStub.storage);
  vi.stubGlobal('crypto', createCryptoStub());
  vi.stubGlobal('window', windowStub.window);
  resetSession();
}

function bearer(exp?: number, subject = 'operator'): string {
  return exp === undefined
    ? jwt({ realm_access: { roles: ['viewer'] }, sub: subject })
    : jwt({ realm_access: { roles: ['viewer'] }, sub: subject, exp });
}

// One login exchange, without clearing the call log: a replacement that happens
// while another request is in flight is exactly the case rule 5 pins.
async function login(token: string, refresh = REFRESH): Promise<void> {
  storageStub.storage.setItem(pkceTransactionKey, JSON.stringify({ state: 's', verifier: 'v' }));
  const exchange = completeLogin('?code=c&state=s');
  await flush();
  fetchStub.answer(TOKEN_URL, { access_token: token, id_token: 'id-token', refresh_token: refresh });
  await exchange;
}

async function connect(token = bearer(), refresh = REFRESH): Promise<void> {
  await login(token, refresh);
  fetchStub.calls.length = 0;
}

function authorization(call: { init: RequestInit }): string {
  const headers = call.init.headers as Record<string, string>;
  return headers.Authorization;
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

test('a 401 renews exactly once and answers with the retried result (S5.1)', async () => {
  setup();
  await connect();
  const first = bearer(undefined, 'next');
  const pending = authorizedRequest({ url: ZONES_URL });
  await flush();
  expect(fetchStub.callsFor(ZONES_URL)).toHaveLength(1);
  expect(fetchStub.callsFor(TOKEN_URL)).toHaveLength(0);

  fetchStub.answer(ZONES_URL, { code: 'unauthorized' }, 401, 'req-401');
  await flush();

  // Exactly one renewal, on the refresh-token grant, with the stored token.
  const renewals = fetchStub.callsFor(TOKEN_URL);
  expect(renewals).toHaveLength(1);
  expect(renewals[0].init.method).toBe('POST');
  expect(renewals[0].init.credentials).toBe('omit');
  expect(renewals[0].init.cache).toBe('no-store');
  const form = new URLSearchParams(renewals[0].init.body as string);
  expect(form.get('grant_type')).toBe('refresh_token');
  expect(form.get('client_id')).toBe(clientID);
  expect(form.get('refresh_token')).toBe(REFRESH);

  fetchStub.answer(TOKEN_URL, { access_token: first, refresh_token: 'refresh-token-2' });
  await flush();

  // The original request is retried once, with the renewed bearer.
  const attempts = fetchStub.callsFor(ZONES_URL);
  expect(attempts).toHaveLength(2);
  expect(authorization(attempts[1])).toBe(`Bearer ${first}`);
  fetchStub.answer(ZONES_URL, { type: 'FeatureCollection', features: [] }, 200, 'req-retry');

  const result = await pending;
  expect(result.state).toBe('answered');
  if (result.state !== 'answered') throw new Error('expected an answer');
  // The caller receives the RESULT of the retried request, not the refusal.
  expect(result.answer.response.status).toBe(200);
  expect(result.answer.token).toBe(first);
  expect(result.answer.refused).toBe(false);
  expect(result.answer.expired).toBe(false);
  expect(fetchStub.callsFor(TOKEN_URL)).toHaveLength(1);
  expect(getAccessToken()).toBe(first);
});

test('a retried request refused again is returned without a second renewal (S5.1)', async () => {
  setup();
  await connect();
  const renewed = bearer(undefined, 'next');
  const pending = authorizedRequest({ url: ZONES_URL });
  await flush();
  fetchStub.answer(ZONES_URL, { code: 'unauthorized' }, 401, 'req-1');
  await flush();
  fetchStub.answer(TOKEN_URL, { access_token: renewed });
  await flush();
  fetchStub.answer(ZONES_URL, { code: 'unauthorized' }, 401, 'req-2');

  const result = await pending;
  expect(result.state).toBe('answered');
  if (result.state !== 'answered') throw new Error('expected an answer');
  expect(result.answer.response.status).toBe(401);
  expect(result.answer.refused).toBe(true);
  expect(result.answer.expired).toBe(false);
  expect(result.answer.token).toBe(renewed);
  // One renewal, one retry, and the refusal is the caller's to report.
  expect(fetchStub.callsFor(TOKEN_URL)).toHaveLength(1);
  expect(fetchStub.callsFor(ZONES_URL)).toHaveLength(2);
});

test('a failed renewal expires the session, sends no retry and keeps the public snapshot (S5.3, S5.8)', async () => {
  setup();
  await connect();
  const mounted = getSessionSnapshot();
  const pending = authorizedRequest({ url: ZONES_URL });
  await flush();
  fetchStub.answer(ZONES_URL, { code: 'unauthorized' }, 401, 'req-401');
  await flush();
  fetchStub.answer(TOKEN_URL, { error: 'invalid_grant' }, 400);

  const result = await pending;
  expect(result.state).toBe('answered');
  if (result.state !== 'answered') throw new Error('expected an answer');
  expect(result.answer.refused).toBe(true);
  expect(result.answer.expired).toBe(true);
  // The refusal is reported, but nothing was retried.
  expect(fetchStub.callsFor(ZONES_URL)).toHaveLength(1);
  expect(isSessionExpired()).toBe(true);
  expect(getAccessToken()).toBe('');
  // The workspace mount gate and the clear-on-leave rule read this shape: it is
  // unchanged, so the view stays mounted with the data it already loaded.
  expect(getSessionSnapshot()).toEqual(mounted);
  expect(getSessionSnapshot().status).toBe('signed-in');
});

test('an expired session starts no renewal, so a background poll cannot storm the endpoint (S5.6)', async () => {
  setup();
  await connect();
  const refused = authorizedRequest({ url: ZONES_URL });
  await flush();
  fetchStub.answer(ZONES_URL, { code: 'unauthorized' }, 401);
  await flush();
  fetchStub.answer(TOKEN_URL, { error: 'invalid_grant' }, 400);
  await refused;
  expect(isSessionExpired()).toBe(true);
  fetchStub.calls.length = 0;

  // A later poll is sent, gets its own 401, and asks the token endpoint nothing.
  const polled = authorizedRequest({ url: ZONES_URL });
  await flush();
  expect(fetchStub.callsFor(TOKEN_URL)).toHaveLength(0);
  fetchStub.answer(ZONES_URL, { code: 'unauthorized' }, 401);
  const result = await polled;
  expect(result.state).toBe('answered');
  if (result.state !== 'answered') throw new Error('expected an answer');
  expect(result.answer.expired).toBe(false);
  expect(fetchStub.callsFor(TOKEN_URL)).toHaveLength(0);
  expect(isSessionExpired()).toBe(true);
});

test('a token inside the renewal window is renewed before the request is sent (S5.2)', async () => {
  setup();
  const soon = bearer(Math.floor(Date.now() / 1000) + 30);
  const renewed = bearer(undefined, 'next');
  await connect(soon);

  const pending = authorizedRequest({ url: ZONES_URL });
  await flush();
  // Nothing is sent first: the request waits for the renewal.
  expect(fetchStub.callsFor(ZONES_URL)).toHaveLength(0);
  expect(fetchStub.callsFor(TOKEN_URL)).toHaveLength(1);

  fetchStub.answer(TOKEN_URL, { access_token: renewed });
  await flush();
  const sent = fetchStub.callsFor(ZONES_URL);
  expect(sent).toHaveLength(1);
  expect(authorization(sent[0])).toBe(`Bearer ${renewed}`);
  fetchStub.answer(ZONES_URL, { type: 'FeatureCollection', features: [] });

  const result = await pending;
  expect(result.state).toBe('answered');
  expect(fetchStub.callsFor(TOKEN_URL)).toHaveLength(1);
});

test('a token outside the window is used as it is (S5.2)', async () => {
  setup();
  const later = bearer(Math.floor(Date.now() / 1000) + 300);
  await connect(later);

  const pending = authorizedRequest({ url: ZONES_URL });
  await flush();
  expect(fetchStub.callsFor(TOKEN_URL)).toHaveLength(0);
  const sent = fetchStub.callsFor(ZONES_URL);
  expect(sent).toHaveLength(1);
  expect(authorization(sent[0])).toBe(`Bearer ${later}`);
  fetchStub.answer(ZONES_URL, { type: 'FeatureCollection', features: [] });
  await expect(pending).resolves.toMatchObject({ state: 'answered' });
});

test('a request without a bearer is never renewed, and its 401 says nothing about a token (PRESERVE)', async () => {
  setup();
  const probed = authorizedRequest({ url: READY_URL, authenticated: false });
  await flush();
  const probeCall = fetchStub.calls[0];
  expect((probeCall.init.headers as Record<string, string>).Authorization).toBeUndefined();
  fetchStub.answer(READY_URL, { code: 'unauthorized' }, 401);
  const probe = await probed;
  expect(probe.state).toBe('answered');
  if (probe.state !== 'answered') throw new Error('expected an answer');
  expect(probe.answer.response.status).toBe(401);
  expect(probe.answer.refused).toBe(false);
  expect(probe.answer.token).toBe('');
  expect(probe.answer.expired).toBe(false);
  expect(fetchStub.callsFor(TOKEN_URL)).toHaveLength(0);
  expect(isSessionExpired()).toBe(false);
  expect(getSessionSnapshot()).toEqual({ status: 'signed-out', roles: null, reason: null });

  // An authenticated request whose session holds no bearer behaves the same way.
  const empty = authorizedRequest({ url: ZONES_URL });
  await flush();
  fetchStub.answer(ZONES_URL, { code: 'unauthorized' }, 401);
  const withoutBearer = await empty;
  expect(withoutBearer.state).toBe('answered');
  if (withoutBearer.state !== 'answered') throw new Error('expected an answer');
  expect(withoutBearer.answer.refused).toBe(false);
  expect(fetchStub.callsFor(TOKEN_URL)).toHaveLength(0);
  expect(isSessionExpired()).toBe(false);
});

test('a 401 for a bearer the session no longer holds is not renewed (S5.7)', async () => {
  setup();
  await connect();
  const stale = authorizedRequest({ url: ZONES_URL });
  await flush();

  // The operator signs in again while the first request is still in flight.
  await login(bearer(undefined, 'replacement'), 'refresh-token-b');
  const tokenCalls = fetchStub.callsFor(TOKEN_URL).length;
  fetchStub.answer(ZONES_URL, { code: 'unauthorized' }, 401, 'req-stale');

  const result = await stale;
  expect(result.state).toBe('answered');
  if (result.state !== 'answered') throw new Error('expected an answer');
  expect(result.answer.refused).toBe(true);
  expect(result.answer.expired).toBe(false);
  // The refusal belongs to the replaced bearer: no renewal, no expiry.
  expect(fetchStub.callsFor(TOKEN_URL)).toHaveLength(tokenCalls);
  expect(isSessionExpired()).toBe(false);
  expect(getSessionSnapshot().status).toBe('signed-in');
});

test('a superseded answer is not a reason to renew or to expire (S5.7)', async () => {
  setup();
  await connect();
  const superseded = authorizedRequest({
    url: ZONES_URL,
    shouldRenew: () => false,
  });
  await flush();
  fetchStub.answer(ZONES_URL, { code: 'unauthorized' }, 401, 'req-superseded');
  const result = await superseded;
  expect(result.state).toBe('answered');
  if (result.state !== 'answered') throw new Error('expected an answer');
  expect(result.answer.refused).toBe(true);
  expect(result.answer.expired).toBe(false);
  expect(fetchStub.callsFor(TOKEN_URL)).toHaveLength(0);
  expect(isSessionExpired()).toBe(false);
});

test('concurrent refusals share one renewal (S5.1, S5.6)', async () => {
  setup();
  await connect();
  const renewed = bearer(undefined, 'next');
  const zonesRead = authorizedRequest({ url: ZONES_URL });
  const batchesRead = authorizedRequest({ url: BATCHES_URL });
  await flush();
  fetchStub.answer(ZONES_URL, { code: 'unauthorized' }, 401);
  fetchStub.answer(BATCHES_URL, { code: 'unauthorized' }, 401);
  await flush();
  expect(fetchStub.callsFor(TOKEN_URL)).toHaveLength(1);

  fetchStub.answer(TOKEN_URL, { access_token: renewed });
  await flush();
  fetchStub.answer(ZONES_URL, { type: 'FeatureCollection', features: [] });
  fetchStub.answer(BATCHES_URL, []);
  const [zonesResult, batchesResult] = await Promise.all([zonesRead, batchesRead]);
  expect(zonesResult.state).toBe('answered');
  expect(batchesResult.state).toBe('answered');
  // One renewal for the pair, not one each.
  expect(fetchStub.callsFor(TOKEN_URL)).toHaveLength(1);
  expect(fetchStub.callsFor(ZONES_URL)).toHaveLength(2);
  expect(fetchStub.callsFor(BATCHES_URL)).toHaveLength(2);
});

test('an aborted caller is an abort, never an expiry (S5.3)', async () => {
  setup();
  await connect();
  const controller = new AbortController();
  const pending = authorizedRequest({ url: ZONES_URL, signal: controller.signal });
  await flush();
  fetchStub.answer(ZONES_URL, { code: 'unauthorized' }, 401);
  await flush();
  expect(fetchStub.callsFor(TOKEN_URL)).toHaveLength(1);

  // The view unmounts while the renewal is in flight: nothing is wrong with the
  // session, and the page must not be told it expired.
  controller.abort();
  await expect(pending).rejects.toThrow();
  expect(isSessionExpired()).toBe(false);
  expect(getAccessToken()).not.toBe('');
});

// Review 2026-11-29, finding 1: the shared renewal used to carry the signal of the
// request that started it, so aborting that request (the reader left the view)
// aborted the exchange, which answered `refused` to every other waiter, and those
// expired a session that was perfectly valid.
test('aborting the caller that started a shared renewal does not expire the session for the others (rule 6)', async () => {
  setup();
  await connect(bearer(Math.floor(Date.now() / 1000) + 30));
  const renewed = bearer(undefined, 'next');
  const first = new AbortController();
  const second = new AbortController();
  const left = authorizedRequest({ url: ZONES_URL, signal: first.signal });
  const stayed = authorizedRequest({ url: BATCHES_URL, signal: second.signal });
  await flush();
  expect(fetchStub.callsFor(TOKEN_URL)).toHaveLength(1);

  first.abort();
  await expect(left).rejects.toThrow(/Abort/);
  // The exchange was not aborted with it: it still answers, for the request that stayed.
  fetchStub.answer(TOKEN_URL, { access_token: renewed, refresh_token: 'refresh-token-2' });
  await flush();
  fetchStub.answer(BATCHES_URL, { items: [] });

  const result = await stayed;
  expect(result.state).toBe('answered');
  if (result.state !== 'answered') throw new Error('expected an answer');
  expect(result.answer.token).toBe(renewed);
  expect(isSessionExpired()).toBe(false);
  expect(getAccessToken()).toBe(renewed);
});

// Review 2026-11-29, finding 2: a 5xx from the identity provider (for example while
// it restarts during a deploy) is not a refusal of the refresh token.
test('a 5xx from the token endpoint after a 401 is a transient failure, not an expiry (rule 7)', async () => {
  setup();
  await connect();
  const pending = authorizedRequest({ url: ZONES_URL });
  await flush();
  fetchStub.answer(ZONES_URL, { code: 'unauthorized' }, 401);
  await flush();
  fetchStub.answer(TOKEN_URL, { error: 'temporarily_unavailable' }, 503);

  await expect(pending).rejects.toThrow(TypeError);
  expect(isSessionExpired()).toBe(false);
  expect(getSessionSnapshot().status).toBe('signed-in');
  // The next request tries again, and a good answer continues the same session.
  const retry = authorizedRequest({ url: ZONES_URL });
  await flush();
  fetchStub.answer(ZONES_URL, { code: 'unauthorized' }, 401);
  await flush();
  expect(fetchStub.callsFor(TOKEN_URL)).toHaveLength(2);
  fetchStub.answer(TOKEN_URL, { access_token: bearer(undefined, 'next'), refresh_token: 'refresh-token-2' });
  await flush();
  fetchStub.answer(ZONES_URL, { type: 'FeatureCollection', features: [] });
  const answered = await retry;
  expect(answered.state).toBe('answered');
  expect(isSessionExpired()).toBe(false);
});

test('a 5xx during the proactive renewal still sends the request with the bearer it has (rule 7)', async () => {
  setup();
  const soon = bearer(Math.floor(Date.now() / 1000) + 30);
  await connect(soon);
  const pending = authorizedRequest({ url: ZONES_URL });
  await flush();
  fetchStub.answer(TOKEN_URL, { error: 'server_error' }, 502);
  await flush();
  expect(fetchStub.callsFor(ZONES_URL)).toHaveLength(1);
  expect(authorization(fetchStub.callsFor(ZONES_URL)[0])).toBe(`Bearer ${soon}`);
  fetchStub.answer(ZONES_URL, { type: 'FeatureCollection', features: [] });
  const result = await pending;
  expect(result.state).toBe('answered');
  expect(isSessionExpired()).toBe(false);
});
