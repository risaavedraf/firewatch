import { readdirSync, readFileSync, statSync } from 'node:fs';
import { relative, resolve } from 'node:path';

import { clientID, issuer, pkceTransactionKey, redirectURI } from '../../src/config';
import {
  completeLogin,
  decodeRoles,
  expireSession,
  getAccessToken,
  getSessionGeneration,
  getSessionSnapshot,
  hasPendingCallback,
  isAccessTokenExpiring,
  isSessionExpired,
  renewAccessToken,
  resetInterruptedLogin,
  resetSession,
  resumePendingLogin,
  sessionRefreshTokenKey,
  signOut,
  startLogin,
  startRegistration,
  subscribeSession,
  subscribeSessionExpiry,
  subscribeSessionGeneration,
} from '../../src/core/session';

import {
  createCryptoStub,
  createFetchStub,
  createStorageStub,
  createWindowStub,
  flush,
  jwt,
  sha256Base64url,
} from './harness';

const TOKEN_URL = `${issuer}/protocol/openid-connect/token`;
const srcRoot = resolve(process.cwd(), 'src');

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

function seedTransaction(state = 's', verifier = 'verifier'): void {
  storageStub.storage.setItem(pkceTransactionKey, JSON.stringify({ state, verifier }));
}

async function connect(token: string, idToken = 'id-token'): Promise<void> {
  seedTransaction('s', 'verifier');
  const login = completeLogin('?code=code-1&state=s');
  await flush();
  fetchStub.answer(TOKEN_URL, { access_token: token, id_token: idToken });
  await login;
}

// The same login exchange, with the refresh token a real identity provider issues
// and, optionally, the lifetime the token endpoint reports.
async function connectRenewable(
  token: string = jwt({ realm_access: { roles: ['viewer'] } }),
  refresh = 'refresh-token-1',
  lifetime: number | undefined = undefined,
): Promise<void> {
  seedTransaction('s', 'verifier');
  const login = completeLogin('?code=code-1&state=s');
  await flush();
  fetchStub.answer(TOKEN_URL, {
    access_token: token,
    id_token: 'id-token',
    refresh_token: refresh,
    ...(lifetime === undefined ? {} : { expires_in: lifetime }),
  });
  await login;
  fetchStub.calls.length = 0;
}

function atSeconds(offset: number): number {
  return Math.floor(Date.now() / 1000) + offset;
}

function collectSourceFiles(directory: string): string[] {
  const found: string[] = [];
  for (const entry of readdirSync(directory)) {
    const path = `${directory}/${entry}`;
    if (statSync(path).isDirectory()) found.push(...collectSourceFiles(path));
    else if (entry.endsWith('.ts') || entry.endsWith('.tsx')) found.push(path);
  }
  return found;
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

test('startLogin writes the PKCE transaction once and redirects with an S256 challenge', async () => {
  setup();
  startLogin();
  await vi.waitFor(() => {
    expect(storageStub.writes).toHaveLength(1);
  });
  expect(storageStub.writes[0].key).toBe(pkceTransactionKey);
  const transaction = JSON.parse(storageStub.writes[0].value) as { state: string; verifier: string };
  expect(typeof transaction.state).toBe('string');
  expect(typeof transaction.verifier).toBe('string');

  expect(windowStub.assign).toHaveBeenCalledTimes(1);
  const target = new URL(windowStub.assign.mock.calls[0][0] as string);
  expect(target.href.startsWith(issuer)).toBe(true);
  expect(target.searchParams.get('client_id')).toBe(clientID);
  expect(target.searchParams.get('redirect_uri')).toBe(redirectURI);
  expect(target.searchParams.get('response_type')).toBe('code');
  expect(target.searchParams.get('scope')).toBe('openid');
  expect(target.searchParams.get('state')).toBe(transaction.state);
  expect(target.searchParams.get('code_challenge_method')).toBe('S256');
  expect(target.searchParams.get('code_challenge')).toBe(await sha256Base64url(transaction.verifier));
  expect(getSessionSnapshot().status).toBe('signing-in');
});

test('completeLogin validates the state, keeps the hash and clears the query', async () => {
  setup();
  windowStub.location.hash = '#overview';
  const token = jwt({ realm_access: { roles: ['viewer'] } });
  await connect(token);

  expect(getSessionSnapshot()).toEqual({ status: 'signed-in', roles: ['viewer'], reason: null });
  expect(getAccessToken()).toBe(token);
  expect(windowStub.replaceState).toHaveBeenCalledWith(null, '', '/#overview');
  expect(storageStub.removals).toContain(pkceTransactionKey);
  expect(storageStub.snapshot().size).toBe(0);
  for (const write of storageStub.writes) expect(write.value.includes(token)).toBe(false);

  const tokenCall = fetchStub.callsFor(TOKEN_URL)[0];
  expect(tokenCall.url.startsWith(issuer)).toBe(true);
  expect(tokenCall.url.startsWith('http://localhost:8080')).toBe(false);
  expect(tokenCall.init.method).toBe('POST');
  expect(tokenCall.init.credentials).toBe('omit');
  expect(tokenCall.init.cache).toBe('no-store');
  const form = new URLSearchParams(tokenCall.init.body as string);
  expect(form.get('grant_type')).toBe('authorization_code');
  expect(form.get('client_id')).toBe(clientID);
  expect(form.get('code')).toBe('code-1');
  expect(form.get('code_verifier')).toBe('verifier');
  expect(form.get('redirect_uri')).toBe(redirectURI);
});

test('completeLogin rejects and resets the session when the returned state does not match', async () => {
  setup();
  seedTransaction('expected', 'verifier');

  await expect(completeLogin('?code=code-1&state=other')).rejects.toThrow();

  expect(fetchStub.calls).toHaveLength(0);
  // The callback is the only writer of `login-failed`: the sign-in screen uses it
  // to say the attempt did not complete instead of showing the first-visit text.
  expect(getSessionSnapshot()).toEqual({ status: 'signed-out', roles: null, reason: 'login-failed' });
  expect(getAccessToken()).toBe('');
  expect(storageStub.removals).toContain(pkceTransactionKey);
  expect(windowStub.replaceState).toHaveBeenCalled();
});

test('completeLogin rejects when the identity provider cancels the login', async () => {
  setup();
  seedTransaction();

  await expect(completeLogin('?error=access_denied&state=s')).rejects.toThrow();

  expect(getSessionSnapshot().status).toBe('signed-out');
  expect(getAccessToken()).toBe('');
  expect(storageStub.removals).toContain(pkceTransactionKey);
});

test('completeLogin rejects and resets the session when the token exchange fails', async () => {
  setup();
  seedTransaction();
  const login = completeLogin('?code=code-1&state=s');
  await flush();
  fetchStub.answer(TOKEN_URL, { code: 'invalid_grant' }, 400);

  await expect(login).rejects.toThrow();
  expect(getSessionSnapshot().status).toBe('signed-out');
  expect(getAccessToken()).toBe('');
});

test('completeLogin rejects and resets the session when no usable access token is returned', async () => {
  setup();
  seedTransaction();
  const login = completeLogin('?code=code-1&state=s');
  await flush();
  fetchStub.answer(TOKEN_URL, { access_token: '' });

  await expect(login).rejects.toThrow();
  expect(getSessionSnapshot().status).toBe('signed-out');
  expect(getAccessToken()).toBe('');
});

test('hasPendingCallback detects a login callback and ignores an ordinary load', () => {
  expect(hasPendingCallback('')).toBe(false);
  expect(hasPendingCallback('?foo=bar')).toBe(false);
  expect(hasPendingCallback('?code=code-1&state=s')).toBe(true);
  expect(hasPendingCallback('?state=s')).toBe(true);
  expect(hasPendingCallback('?error=access_denied')).toBe(true);
});

test('decodeRoles reads realm_access.roles verbatim and drops unusable entries', () => {
  const token = jwt({ realm_access: { roles: [' viewer ', 'admin', 'viewer', '', 42, '  '] } });
  expect(decodeRoles(token)).toEqual(['viewer', 'admin']);
  expect(decodeRoles(jwt({ realm_access: { roles: ['viewer'] } }))).toEqual(['viewer']);
});

test('decodeRoles returns null for an absent, unreadable or role-less token', () => {
  const malformedBase64 = `${Buffer.from('{"alg":"none"}').toString('base64url')}.@@@@.signature`;
  const notJson = `${Buffer.from('{"alg":"none"}').toString('base64url')}.${Buffer.from('no-json').toString('base64url')}.signature`;
  const cases: [string, string][] = [
    ['not a JWT at all', 'test'],
    ['two segments only', 'aaaa.bbbb'],
    ['payload is not decodable base64url', malformedBase64],
    ['payload is not JSON', notJson],
    ['payload is not an object', jwt(['viewer'])],
    ['no realm_access claim', jwt({ sub: 'x' })],
    ['roles is a bare string', jwt({ realm_access: { roles: 'admin' } })],
    ['roles is an empty array', jwt({ realm_access: { roles: [] } })],
    ['roles holds no usable string', jwt({ realm_access: { roles: ['', 42, '  '] } })],
    ['empty token', ''],
  ];
  for (const [label, token] of cases) expect(decodeRoles(token), label).toBeNull();
});

test('decodeRoles round-trips a multi-byte role name through base64url and strict UTF-8', () => {
  const roles = decodeRoles(jwt({ realm_access: { roles: ['visór-de-prueba', 'admin'] } }));
  expect(roles).toEqual(['visór-de-prueba', 'admin']);
  expect(roles?.join(', ')).not.toMatch(/[\uFFFD]/);
});

test('signOut removes the PKCE transaction, resets the session and redirects to the issuer logout', async () => {
  setup();
  const token = jwt({ realm_access: { roles: ['admin'] } });
  await connect(token, 'id-token');
  storageStub.removals.length = 0;

  signOut();

  expect(storageStub.removals).toContain(pkceTransactionKey);
  expect(getSessionSnapshot()).toEqual({ status: 'signed-out', roles: null, reason: null });
  expect(getAccessToken()).toBe('');
  const target = new URL(windowStub.assign.mock.calls[0][0] as string);
  expect(target.href.startsWith(issuer)).toBe(true);
  expect(target.searchParams.get('id_token_hint')).toBe('id-token');
  expect(target.searchParams.get('client_id')).toBe(clientID);
  expect(target.searchParams.get('post_logout_redirect_uri')).toBe(redirectURI);
});

test('resetSession clears the in-memory tokens and states an unavailable session', async () => {
  setup();
  await connect(jwt({ realm_access: { roles: ['viewer'] } }));

  resetSession();

  expect(getSessionSnapshot()).toEqual({ status: 'signed-out', roles: null, reason: null });
  expect(getAccessToken()).toBe('');
});

test('getSessionSnapshot is a stable reference and subscription fires once per change', async () => {
  setup();
  const initial = getSessionSnapshot();
  expect(getSessionSnapshot()).toBe(initial);

  const listener = vi.fn();
  const unsubscribe = subscribeSession(listener);
  startLogin();
  expect(listener).toHaveBeenCalledTimes(1);
  expect(getSessionSnapshot().status).toBe('signing-in');
  expect(getSessionSnapshot()).toBe(getSessionSnapshot());

  unsubscribe();
  resetSession();
  expect(listener).toHaveBeenCalledTimes(1);
  // Let the PKCE flow reach the (stubbed) redirect while the URL is still
  // stubbed, so no navigation escapes after the test double is removed.
  await vi.waitFor(() => expect(windowStub.assign).toHaveBeenCalledTimes(1));
});

test('the decoded token payload has exactly one reader in the application', () => {
  const payloadDecoders = collectSourceFiles(srcRoot)
    .filter((file) => {
      const source = readFileSync(file, 'utf8');
      if (!source.includes('realm_access')) return false;
      // A display mention of the claim is not a reader; only a module that
      // carries its own base64url/UTF-8 decoder could turn it into roles.
      return ['atob', 'TextDecoder', 'BASE64URL_ALPHABET', 'Buffer.from'].some((primitive) => source.includes(primitive));
    })
    .map((file) => relative(srcRoot, file).replace(/\\/g, '/'));
  expect(payloadDecoders).toEqual(['core/session.ts']);
});

test('no browser storage or cookie can hold a token', () => {
  const offenders = collectSourceFiles(srcRoot).filter((file) => {
    const source = readFileSync(file, 'utf8');
    return source.includes('localStorage') || source.includes('document.cookie');
  });
  expect(offenders).toEqual([]);
});

// The callback was implemented but never reached by the application: nothing in
// `src/` called it, and the bundle proved it by tree-shaking the token exchange
// out entirely. These two rules are what make the round trip survive in the app
// rather than only in this suite.
test('a pending callback is consumed on startup, and nothing happens without one', async () => {
  setup();

  // No callback in the address bar: no request, and the session stays closed.
  await resumePendingLogin('');
  expect(fetchStub.callsFor(TOKEN_URL)).toHaveLength(0);
  expect(getSessionSnapshot().status).toBe('signed-out');

  // A callback is exchanged exactly once and establishes the session.
  seedTransaction('s', 'verifier');
  const token = jwt({ realm_access: { roles: ['viewer'] } });
  const resumed = resumePendingLogin('?code=code-1&state=s');
  await flush();
  fetchStub.answer(TOKEN_URL, { access_token: token, id_token: 'id-token' });
  await resumed;

  expect(fetchStub.callsFor(TOKEN_URL)).toHaveLength(1);
  expect(getAccessToken()).toBe(token);
  expect(getSessionSnapshot().status).toBe('signed-in');
  expect(storageStub.snapshot().has(pkceTransactionKey)).toBe(false);
});

test('a refused callback resolves without throwing and leaves the session closed', async () => {
  setup();
  seedTransaction('s', 'verifier');

  // The identity provider said no. The operator must land on a usable page, not
  // on an unhandled rejection, and no transaction may survive the refusal.
  await expect(resumePendingLogin('?error=access_denied&state=s')).resolves.toBeUndefined();

  expect(getSessionSnapshot().status).toBe('signed-out');
  expect(getAccessToken()).toBe('');
  expect(storageStub.snapshot().has(pkceTransactionKey)).toBe(false);
});

// A page restored from the back/forward cache keeps its in-memory session, so the
// `signing-in` a click left behind would stay in flight forever: the operator
// pressed Back at the identity provider, the redirect that would have completed
// or failed the flow never ran, and the sign-in control is disabled while it is
// in flight. The restore is the one event that can end that state honestly.
test('a restored page ends an interrupted sign-in and never a real session', async () => {
  setup();
  startLogin();
  // The authorization challenge is built asynchronously and writes the PKCE
  // transaction in the process: let it settle before this test hijacks that
  // transaction, or the two writes race and the state check fails for the wrong
  // reason.
  await vi.waitFor(() => {
    expect(storageStub.writes).toHaveLength(1);
  });
  expect(getSessionSnapshot().status).toBe('signing-in');

  resetInterruptedLogin();
  expect(getSessionSnapshot().status).toBe('signed-out');

  // The dangerous half: a restored page that already had a session must keep it.
  // Signing the operator out here would be a worse defect than the latch.
  await connect(jwt({ realm_access: { roles: ['viewer'] } }));
  const established = getAccessToken();
  expect(getSessionSnapshot().status).toBe('signed-in');

  resetInterruptedLogin();
  expect(getSessionSnapshot().status).toBe('signed-in');
  expect(getAccessToken()).toBe(established);
});

// S3 — the rejection reason travels with the session and every legitimate
// transition clears it. `'rejected'` is set by the transport alone, on a 401
// for a request that carried a non-empty bearer; these tests pin the
// transitions the session unit owns: clearing on a new login and notifying a
// reason-only change with the same status.
test('startLogin clears a rejection reason before the round trip begins (S3)', async () => {
  setup();
  resetSession('rejected');
  expect(getSessionSnapshot()).toEqual({ status: 'signed-out', roles: null, reason: 'rejected' });

  const listener = vi.fn();
  const unsubscribe = subscribeSession(listener);
  startLogin();

  expect(listener).toHaveBeenCalledTimes(1);
  expect(getSessionSnapshot()).toEqual({ status: 'signing-in', roles: null, reason: null });
  unsubscribe();
  // Let the PKCE flow reach the (stubbed) redirect while the URL is still
  // stubbed, so no navigation escapes after the test double is removed.
  await vi.waitFor(() => expect(windowStub.assign).toHaveBeenCalledTimes(1));
});

test('a completed login clears a rejection reason (S3)', async () => {
  setup();
  resetSession('rejected');

  await connect(jwt({ realm_access: { roles: ['viewer'] } }));

  expect(getSessionSnapshot()).toEqual({ status: 'signed-in', roles: ['viewer'], reason: null });
});

test('a reason-only change with the same status notifies subscribers (S3)', () => {
  setup();
  const listener = vi.fn();
  const unsubscribe = subscribeSession(listener);

  resetSession('rejected');
  expect(listener).toHaveBeenCalledTimes(1);

  resetSession();
  expect(listener).toHaveBeenCalledTimes(2);

  // No change at all: publish stays silent.
  resetSession();
  expect(listener).toHaveBeenCalledTimes(2);
  unsubscribe();
});

// ── The session instance, and why it is not the roles snapshot ────────────
//
// Directory data is authenticated data of ONE session. `SessionState` cannot
// describe a replacement that keeps the same status and the same declared roles,
// so a consumer that keys session-scoped state on it keeps the previous bearer's
// data. The generation is that missing fact, and it is a number: reading it never
// exposes the token.

test('the generation separates a same-role replacement the public snapshot cannot describe', async () => {
  setup();
  await connect(jwt({ realm_access: { roles: ['admin'] } }));
  const snapshotBefore = getSessionSnapshot();
  const generationBefore = getSessionGeneration();
  expect(typeof generationBefore).toBe('number');

  const generationListener = vi.fn();
  const unsubscribe = subscribeSessionGeneration(generationListener);
  await connect(jwt({ realm_access: { roles: ['admin'] } }));
  unsubscribe();

  // A different bearer, the same declared roles: `SessionState` is indistinguishable.
  expect(getSessionSnapshot()).toEqual(snapshotBefore);
  expect(getSessionSnapshot().roles).toEqual(['admin']);
  // The instance changed, and that is what a consumer has to observe.
  expect(getSessionGeneration()).toBeGreaterThan(generationBefore);
  expect(generationListener).toHaveBeenCalled();
});

test('the generation moves only when the memory instance does, and never leaks the bearer', async () => {
  setup();
  const before = getSessionGeneration();

  const token = jwt({ realm_access: { roles: ['viewer'] } });
  await connect(token);
  const adopted = getSessionGeneration();
  expect(adopted).toBeGreaterThan(before);
  // It is a count, not a credential.
  expect(adopted).not.toBe(token);
  expect(String(adopted)).not.toContain(token);

  resetSession();
  expect(getSessionGeneration()).toBeGreaterThan(adopted);

  // Nothing to discard and no state to change: not a new instance.
  const settled = getSessionGeneration();
  resetSession();
  expect(getSessionGeneration()).toBe(settled);
});

// S5.3 — the generation answers "which instance owns this state", not "does this
// session still hold a usable bearer". Expiry drops the credential and keeps the
// instance: the workspace, its directory and its summary stay with the session
// that read them, and the next sign-in is what adopts a new instance.
test('expiry does not move the instance, so the state the session loaded survives it (S5.3)', async () => {
  setup();
  await connectRenewable();
  const generation = getSessionGeneration();
  const generationListener = vi.fn();
  const unsubscribe = subscribeSessionGeneration(generationListener);

  expireSession();
  unsubscribe();

  expect(isSessionExpired()).toBe(true);
  expect(getSessionGeneration()).toBe(generation);
  // A consumer keyed on the instance is not woken up by an expiry: nothing it
  // holds became another session's data.
  expect(generationListener).not.toHaveBeenCalled();

  // The next sign-in IS another instance, and that is what discards the state the
  // expired one had read.
  await connectRenewable(jwt({ realm_access: { roles: ['viewer'] }, sub: 'again' }), 'refresh-token-9');
  expect(getSessionGeneration()).toBeGreaterThan(generation);
});

// Registration is the same Authorization Code + PKCE round trip as a sign-in: only
// the Keycloak entry point differs. Everything that protects the sign-in — the
// state, the S256 challenge, the redirect URI, the short-lived transaction — must
// protect the sign-up as well, because both come back through the same callback.
test('startRegistration opens the Keycloak sign-up endpoint with the same PKCE parameters', async () => {
  setup();
  startRegistration();
  expect(getSessionSnapshot()).toEqual({ status: 'signing-in', roles: null, reason: null });

  await vi.waitFor(() => expect(windowStub.assign).toHaveBeenCalledTimes(1));
  const transaction = JSON.parse(storageStub.writes[0].value) as { state: string; verifier: string };
  const target = new URL(windowStub.assign.mock.calls[0][0] as string);
  expect(`${target.origin}${target.pathname}`).toBe(`${issuer}/protocol/openid-connect/registrations`);
  expect(target.searchParams.get('client_id')).toBe(clientID);
  expect(target.searchParams.get('redirect_uri')).toBe(redirectURI);
  expect(target.searchParams.get('response_type')).toBe('code');
  expect(target.searchParams.get('scope')).toBe('openid');
  expect(target.searchParams.get('state')).toBe(transaction.state);
  expect(target.searchParams.get('code_challenge_method')).toBe('S256');
  expect(target.searchParams.get('code_challenge')).toBe(await sha256Base64url(transaction.verifier));
  expect(target.searchParams.get('ui_locales')).toBe('es');
  expect(storageStub.writes).toHaveLength(1);
  expect(storageStub.writes[0].key).toBe(pkceTransactionKey);
});

test('startLogin keeps using the authorization endpoint, not the sign-up one', async () => {
  setup();
  startLogin();
  await vi.waitFor(() => expect(windowStub.assign).toHaveBeenCalledTimes(1));
  const target = new URL(windowStub.assign.mock.calls[0][0] as string);
  expect(`${target.origin}${target.pathname}`).toBe(`${issuer}/protocol/openid-connect/auth`);
  // Only the Google button names an identity provider.
  expect(target.searchParams.has('kc_idp_hint')).toBe(false);
});

// While the code is being exchanged the page is neither signed out nor signed in.
// Without this transition the sign-in screen would offer an enabled control on top
// of a round trip that is still completing.
// ── S5 — renewal and expiry ───────────────────────────────────────────────
//
// The session owns the refresh token, the access token's lifetime and the
// `expired` fact. It publishes expiry on its OWN channel: the public
// `{status, roles, reason}` shape is what `App.tsx` mounts on and what
// `bindZoneStateToSession` clears on, so it must not learn a new value.

test('the refresh token never reaches browser storage, and a value an older build left is cleared (S5)', async () => {
  setup();
  // A refresh token persisted by an earlier build of this client.
  storageStub.storage.setItem(sessionRefreshTokenKey, 'left-behind');
  await connectRenewable();

  // Nothing reads a stored refresh token back, so none is written: the session
  // lives in this page's memory, which is what the sign-in screen promises.
  expect(storageStub.writes.some((write) => write.key === sessionRefreshTokenKey && write.value !== 'left-behind')).toBe(false);
  expect(storageStub.storage.getItem(sessionRefreshTokenKey)).toBeNull();
  // The access token itself is never written anywhere.
  for (const write of storageStub.writes) expect(write.value.includes(getAccessToken())).toBe(false);
});

test('renewAccessToken exchanges the refresh token and adopts the new bearer (S5.1)', async () => {
  setup();
  await connectRenewable();
  const generation = getSessionGeneration();
  const renewed = jwt({ realm_access: { roles: ['analista'] } });

  const pending = renewAccessToken();
  await flush();
  const call = fetchStub.callsFor(TOKEN_URL)[0];
  expect(call.init.method).toBe('POST');
  expect(call.init.credentials).toBe('omit');
  const form = new URLSearchParams(call.init.body as string);
  expect(form.get('grant_type')).toBe('refresh_token');
  expect(form.get('refresh_token')).toBe('refresh-token-1');
  fetchStub.answer(TOKEN_URL, { access_token: renewed, refresh_token: 'refresh-token-2' });

  await expect(pending).resolves.toBe('renewed');
  expect(getAccessToken()).toBe(renewed);
  // The rotated token is adopted in memory; storage still holds none.
  expect(storageStub.storage.getItem(sessionRefreshTokenKey)).toBeNull();
  // A renewal continues the SAME session: the declared roles are re-read, and the
  // generation does not move, so session-scoped view state is not thrown away.
  expect(getSessionSnapshot()).toEqual({ status: 'signed-in', roles: ['analista'], reason: null });
  expect(getSessionGeneration()).toBe(generation);
  expect(isSessionExpired()).toBe(false);
});

test('renewAccessToken has nothing to renew without a refresh token (S5.3)', async () => {
  setup();
  await connect(jwt({ realm_access: { roles: ['viewer'] } }));
  const tokenCalls = fetchStub.callsFor(TOKEN_URL).length;
  await expect(renewAccessToken()).resolves.toBe('refused');
  expect(fetchStub.callsFor(TOKEN_URL)).toHaveLength(tokenCalls);
  // A session that cannot renew is not yet expired: only a refused request is.
  expect(isSessionExpired()).toBe(false);
  expect(getAccessToken()).not.toBe('');
});

test('the renewal window is the last sixty seconds of the access token (S5.2)', async () => {
  setup();
  await connectRenewable(jwt({ realm_access: { roles: ['viewer'] }, exp: atSeconds(30) }));
  expect(isAccessTokenExpiring()).toBe(true);

  await connectRenewable(jwt({ realm_access: { roles: ['viewer'] }, exp: atSeconds(300) }));
  expect(isAccessTokenExpiring()).toBe(false);

  // No declared `exp` and no lifetime: this client cannot prove the expiry, so it
  // does not invent one. The 401 path still renews.
  await connectRenewable(jwt({ realm_access: { roles: ['viewer'] } }));
  expect(isAccessTokenExpiring()).toBe(false);

  // The token endpoint's own lifetime is used when the payload carries no `exp`.
  await connectRenewable(jwt({ realm_access: { roles: ['viewer'] } }), 'refresh-token-3', 30);
  expect(isAccessTokenExpiring()).toBe(true);
});

test('expiry travels on its own channel and the public snapshot keeps its form (S5.8)', async () => {
  setup();
  await connectRenewable();
  const mounted = getSessionSnapshot();
  const listener = vi.fn();
  const unsubscribe = subscribeSessionExpiry(listener);

  expireSession();

  expect(isSessionExpired()).toBe(true);
  expect(listener).toHaveBeenCalledTimes(1);
  expect(getAccessToken()).toBe('');
  expect(storageStub.storage.getItem(sessionRefreshTokenKey)).toBeNull();
  // The workspace mount gate reads this object: it is unchanged, so the view stays
  // mounted with the data it already loaded.
  expect(getSessionSnapshot()).toEqual(mounted);
  expect(getSessionSnapshot().status).toBe('signed-in');

  // Idempotent: a second failed request changes nothing and wakes nobody.
  expireSession();
  expect(listener).toHaveBeenCalledTimes(1);
  unsubscribe();
});

test('an expired session renews nothing until the operator signs in again (S5.6)', async () => {
  setup();
  await connectRenewable();
  expireSession();
  const calls = fetchStub.calls.length;

  await expect(renewAccessToken()).resolves.toBe('stale');
  expect(fetchStub.calls.length).toBe(calls);

  // A fresh login is the only thing that clears the fact and re-enables renewal.
  const fresh = jwt({ realm_access: { roles: ['viewer'] }, sub: 'again' });
  await connectRenewable(fresh, 'refresh-token-9');
  expect(isSessionExpired()).toBe(false);
  const pending = renewAccessToken();
  await flush();
  expect(fetchStub.callsFor(TOKEN_URL)).toHaveLength(1);
  fetchStub.answer(TOKEN_URL, { access_token: fresh });
  await expect(pending).resolves.toBe('renewed');
});

test('logout and a completed login clear the expiry channel (S5.8)', async () => {
  setup();
  await connectRenewable();
  expireSession();
  const listener = vi.fn();
  const unsubscribe = subscribeSessionExpiry(listener);

  resetSession();
  expect(isSessionExpired()).toBe(false);
  expect(listener).toHaveBeenCalledTimes(1);
  expect(storageStub.storage.getItem(sessionRefreshTokenKey)).toBeNull();

  await connectRenewable();
  expireSession();
  expect(isSessionExpired()).toBe(true);
  await connectRenewable(jwt({ realm_access: { roles: ['viewer'] } }), 'refresh-token-4');
  expect(isSessionExpired()).toBe(false);
  unsubscribe();
});

test('the callback is in flight as signing-in, and a refused exchange ends as login-failed', async () => {
  setup();
  seedTransaction();
  const login = completeLogin('?code=code-1&state=s');
  expect(getSessionSnapshot()).toEqual({ status: 'signing-in', roles: null, reason: null });
  await flush();
  fetchStub.answer(TOKEN_URL, { error: 'invalid_grant' }, 400);
  await expect(login).rejects.toThrow();
  expect(getSessionSnapshot()).toEqual({ status: 'signed-out', roles: null, reason: 'login-failed' });

  // A new attempt clears the failure before it leaves the page.
  startLogin();
  expect(getSessionSnapshot()).toEqual({ status: 'signing-in', roles: null, reason: null });
  await vi.waitFor(() => expect(windowStub.assign).toHaveBeenCalledTimes(1));
});
