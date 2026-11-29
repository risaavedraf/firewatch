// Session and identity for the browser client.
//
// This module owns exactly three things and nothing else:
//   1. the OIDC Authorization Code + PKCE S256 round trip against the issuer;
//   2. the access and ID tokens, which live in module memory only;
//   3. the role the access token DECLARES, for display only.
//
// It never talks to the gateway (that is `api.ts`), it never persists a token,
// and it never decides a permission: the server verifies the signature and is
// the only authority. The single value written to `sessionStorage` is the PKCE
// transaction (`state` + `code_verifier`), which is only useful for the length
// of the redirect and is removed at the callback and again on logout.
import { clientID, googleIdentityProvider, issuer, pkceTransactionKey, redirectURI } from '../config';
import { effectiveRole, type UserRole } from '../domain/roles';

// The realm-role vocabulary the token may declare, re-exported so a consumer of the
// session does not reach into the pure domain module for the one type it needs.
// The value is the ratified closed vocabulary (viewer, analista, admin).
export type { UserRole };

export interface SessionState {
  status: 'signed-out' | 'signing-in' | 'signed-in';
  // The roles the access token declares, or `null` when the token is absent,
  // unreadable or declares none. Never a guess and never a default.
  roles: string[] | null;
  // Why there is no longer an established session. `'rejected'` means the
  // transport sent a non-empty bearer and the gateway answered 401, so the
  // token existed and the server refused it. It is `null` for a first visit,
  // for a logout and for a 401 answered to a request that carried no token:
  // those are not a rejected token. The transport is the only writer of it.
  //
  // `'login-failed'` means a return from the identity provider could not be
  // turned into a session: the provider refused or cancelled the round trip, the
  // returned state did not match, or the code exchange failed. The callback is
  // the only writer of it, so the sign-in screen can say the attempt did not
  // complete instead of silently showing the first-visit text again.
  reason: 'rejected' | 'login-failed' | null;
}

// Which Keycloak page the round trip opens. Both are the same Authorization Code
// + PKCE flow against the same client and return to the same callback: the
// registration endpoint only shows Keycloak's sign-up form first, and a new
// account comes back with a code exactly like a sign-in does. The page never
// sees a password or a registration form field in either case.
export type AuthorizationIntent = 'login' | 'register';

let accessToken = '';
let idToken = '';
// The refresh token, the instant the access token stops being usable, and the
// `expired` fact. They are separate from the public snapshot on purpose (S5.8):
// `App` mounts the workspace on `status` and `store` clears the private view when
// it leaves `signed-in`, so expiry cannot be a status value without unmounting the
// page the operator is reading.
let refreshToken = '';
let accessExpiresAtMs = 0;
let expired = false;
const expiryListeners = new Set<() => void>();

// The one credential this client persists: the refresh token, in `sessionStorage`,
// under a key this module owns. Session-scoped storage dies with the tab, no access
// token is ever written, and browser-wide persistence is forbidden both by the check
// gate and by this module's own rule.
export const sessionRefreshTokenKey = 'firewatch.session.refresh';

// How long before the declared expiry a request renews instead of being sent with
// a bearer that would die in flight (S5.2).
const renewalSkewMs = 60_000;
let snapshot: SessionState = { status: 'signed-out', roles: null, reason: null };
const listeners = new Set<() => void>();

function publish(next: SessionState): void {
  if (
    snapshot.status === next.status &&
    snapshot.reason === next.reason &&
    sameRoles(snapshot.roles, next.roles)
  ) {
    return;
  }
  snapshot = next;
  for (const listener of listeners) listener();
}

function sameRoles(left: string[] | null, right: string[] | null): boolean {
  if (left === null || right === null) return left === right;
  return left.length === right.length && left.every((role, index) => role === right[index]);
}

// A stable snapshot for `useSyncExternalStore`: the reference only changes when
// the session actually changes.
export function getSessionSnapshot(): SessionState {
  return snapshot;
}

export function subscribeSession(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function getAccessToken(): string {
  return accessToken;
}

// --- Session instance (generation) -----------------------------------------
//
// A session-scoped consumer has to be able to tell "this session" from "another
// instance of it", and `SessionState` cannot: a replacement bearer that declares
// the SAME status and roles is indistinguishable there, and it must stay that way,
// because every existing consumer keys on that shape (`subscribeSession` publishes
// only real changes to it).
//
// This is that missing fact, published SEPARATELY so nothing else changes meaning.
// It is a monotonic COUNT, never the token: a consumer may compare generations and
// never sees a credential. It moves when a new in-memory instance is ADOPTED over
// one that was there, and stays put when there was nothing to replace. An expiry is
// deliberately NOT such a move: it drops the bearer and keeps the instance, so the
// state the session already read survives it (S5.3).
let sessionGeneration = 0;
const generationListeners = new Set<() => void>();

function adoptGeneration(): void {
  sessionGeneration += 1;
  for (const listener of generationListeners) listener();
}

export function getSessionGeneration(): number {
  return sessionGeneration;
}

// The readonly-subscription half of the pair above, shaped for
// `useSyncExternalStore` like `subscribeSession` is: subscribing never changes
// the session, and unsubscribing is the only thing the returned function does.
export function subscribeSessionGeneration(listener: () => void): () => void {
  generationListeners.add(listener);
  return () => {
    generationListeners.delete(listener);
  };
}

// --- Self-contained base64url / UTF-8 decoding -----------------------------
//
// The payload decoder deliberately does NOT use `atob`, `Buffer` or
// `TextDecoder`: it is dependency-free, it rejects a non-base64url character
// instead of guessing, and it rejects a truncated or overlong UTF-8 sequence
// instead of turning it into replacement characters that would misrepresent
// what the token declares. It is the ONLY reader of the token payload in the
// app; no other module decodes `realm_access`.
const BASE64URL_ALPHABET = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_';

function encodeBase64URL(bytes: Uint8Array): string {
  let output = '';
  for (let index = 0; index < bytes.length; index += 3) {
    const first = bytes[index];
    const second = index + 1 < bytes.length ? bytes[index + 1] : 0;
    const third = index + 2 < bytes.length ? bytes[index + 2] : 0;
    output += BASE64URL_ALPHABET[first >> 2];
    output += BASE64URL_ALPHABET[((first & 0x03) << 4) | (second >> 4)];
    if (index + 1 < bytes.length) output += BASE64URL_ALPHABET[((second & 0x0f) << 2) | (third >> 6)];
    if (index + 2 < bytes.length) output += BASE64URL_ALPHABET[third & 0x3f];
  }
  return output;
}

function decodeBase64URL(value: string): number[] | null {
  if (typeof value !== 'string') return null;
  // Trailing padding is tolerated; an interior or non-URL character is not.
  const text = value.replace(/=+$/, '');
  const bytes: number[] = [];
  let accumulator = 0;
  let bits = 0;
  for (const character of text) {
    const index = BASE64URL_ALPHABET.indexOf(character);
    if (index < 0) return null;
    accumulator = (accumulator << 6) | index;
    bits += 6;
    if (bits >= 8) {
      bits -= 8;
      bytes.push((accumulator >> bits) & 0xff);
      accumulator &= (1 << bits) - 1;
    }
  }
  return bytes;
}

function decodeUTF8(bytes: number[]): string | null {
  let text = '';
  for (let index = 0; index < bytes.length; index += 1) {
    const byte = bytes[index];
    let code: number;
    if (byte < 0x80) code = byte;
    else if (byte >= 0xc2 && byte <= 0xdf && index + 1 < bytes.length && (bytes[index + 1] & 0xc0) === 0x80) {
      code = ((byte & 0x1f) << 6) | (bytes[index + 1] & 0x3f);
      index += 1;
    } else if (
      byte >= 0xe0 && byte <= 0xef && index + 2 < bytes.length &&
      (bytes[index + 1] & 0xc0) === 0x80 && (bytes[index + 2] & 0xc0) === 0x80
    ) {
      code = ((byte & 0x0f) << 12) | ((bytes[index + 1] & 0x3f) << 6) | (bytes[index + 2] & 0x3f);
      index += 2;
    } else if (
      byte >= 0xf0 && byte <= 0xf4 && index + 3 < bytes.length &&
      (bytes[index + 1] & 0xc0) === 0x80 && (bytes[index + 2] & 0xc0) === 0x80 && (bytes[index + 3] & 0xc0) === 0x80
    ) {
      code = ((byte & 0x07) << 18) | ((bytes[index + 1] & 0x3f) << 12) | ((bytes[index + 2] & 0x3f) << 6) | (bytes[index + 3] & 0x3f);
      index += 3;
    } else return null;
    if (code > 0x10ffff || (code >= 0xd800 && code <= 0xdfff)) return null;
    if (code > 0xffff) {
      const shifted = code - 0x10000;
      text += String.fromCharCode(0xd800 + (shifted >> 10), 0xdc00 + (shifted & 0x3ff));
    } else text += String.fromCharCode(code);
  }
  return text;
}

// The decoded payload of a token whose signature has NOT been verified. The return
// type is deliberately `unknown`, and deliberately not a domain type: asserting a
// shape here would be a claim this function cannot support. `unknown` forces every
// caller to narrow, exactly like `JSON.parse` output, which is what `decodeRoles`
// does with its `record()` guard. A name for it would add no type information, so
// there is none: the comment is the documentation.
function decodeJWTPayload(token: string): unknown {
  if (typeof token !== 'string') return null;
  const parts = token.split('.');
  if (parts.length !== 3) return null;
  const bytes = decodeBase64URL(parts[1]);
  if (bytes === null) return null;
  const json = decodeUTF8(bytes);
  if (json === null) return null;
  try {
    return JSON.parse(json);
  } catch {
    return null;
  }
}

function record(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function nonempty(value: unknown): value is string {
  return typeof value === 'string' && value.trim() !== '';
}

// --- The access token's lifetime, the refresh token and `expired` --------------
//
// The lifetime is read from the token's own `exp` claim through the single payload
// reader above, and falls back to the token endpoint's `expires_in` when a token
// carries no `exp`. Zero means "not declared": this client does not invent an
// expiry it cannot prove, and the 401 path still renews.
function tokenLifetimeMs(token: string): number {
  const payload = decodeJWTPayload(token);
  if (!record(payload)) return 0;
  const exp = payload.exp;
  if (typeof exp !== 'number' || !Number.isFinite(exp) || exp <= 0) return 0;
  return exp * 1000;
}

function declaredLifetimeMs(value: unknown): number {
  if (typeof value !== 'number' || !Number.isFinite(value) || value <= 0) return 0;
  return value * 1000;
}

function expiresAtFor(token: string, declaredMs: number): number {
  const declared = tokenLifetimeMs(token);
  if (declared > 0) return declared;
  return declaredMs > 0 ? Date.now() + declaredMs : 0;
}

function persistRefreshToken(value: string): void {
  try {
    if (value === '') sessionStorage.removeItem(sessionRefreshTokenKey);
    else sessionStorage.setItem(sessionRefreshTokenKey, value);
  } catch {
    // A browser that refuses storage keeps the session in memory: renewal still
    // works for this page, it only does not survive a reload.
  }
}

function setExpired(next: boolean): void {
  if (expired === next) return;
  expired = next;
  for (const listener of expiryListeners) listener();
}

// The expiry fact, on its own channel, exactly like the session generation: a
// consumer that only needs "is this page expired" never sees the credential, and
// the public `{status, roles, reason}` snapshot keeps its form (S5.8).
export function isSessionExpired(): boolean {
  return expired;
}

export function subscribeSessionExpiry(listener: () => void): () => void {
  expiryListeners.add(listener);
  return () => {
    expiryListeners.delete(listener);
  };
}

// True when the access token is inside its last minute: the transport renews before
// sending, so a background poll is never the request that finds the token dead
// (S5.2). An undeclared lifetime is never "about to expire".
export function isAccessTokenExpiring(skewMs: number = renewalSkewMs): boolean {
  if (expired || accessToken === '' || accessExpiresAtMs === 0) return false;
  return Date.now() >= accessExpiresAtMs - skewMs;
}

// The renewal outcome, because "no" has two meanings the caller must not merge:
//   `renewed` — a new bearer was adopted and the request may be retried;
//   `refused` — the token endpoint would not renew (or there is no refresh token):
//               the session is expired and nothing else may be attempted (S5.6);
//   `stale`   — the session moved on while the exchange was in flight (a logout, an
//               expiry or a replacement): this answer owns nothing.
export type RenewalOutcome = 'renewed' | 'refused' | 'stale';

let renewalInFlight: Promise<RenewalOutcome> | null = null;

async function exchangeRefreshToken(requested: string, signal?: AbortSignal): Promise<RenewalOutcome> {
  try {
    const response = await fetch(`${issuer}/protocol/openid-connect/token`, {
      method: 'POST',
      cache: 'no-store',
      credentials: 'omit',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: new URLSearchParams({
        grant_type: 'refresh_token',
        client_id: clientID,
        refresh_token: requested,
      }),
      ...(signal === undefined ? {} : { signal }),
    });
    if (!response.ok) return 'refused';
    const body: unknown = await response.json();
    if (!record(body) || !nonempty(body.access_token)) return 'refused';
    // The session may have moved on while this was in flight: a logout, an expiry
    // or a replacement owns the current bearer, and this answer is not it.
    if (expired || snapshot.status !== 'signed-in' || refreshToken !== requested) return 'stale';
    const token = body.access_token;
    // A rotating realm issues a new refresh token; one that does not keep the old
    // one. Either way the stored value is the one that can still be exchanged.
    const rotated = nonempty(body.refresh_token) ? body.refresh_token.trim() : requested;
    accessToken = token;
    refreshToken = rotated;
    persistRefreshToken(rotated);
    accessExpiresAtMs = expiresAtFor(token, declaredLifetimeMs(body.expires_in));
    // The SAME session continues: the declared roles are re-read (a revocation is
    // visible) and the generation does NOT move — a renewed bearer is not another
    // instance, so a poll already in flight keeps its own state (S5.2).
    publish({ status: 'signed-in', roles: decodeRoles(token), reason: null });
    return 'renewed';
  } catch {
    return 'refused';
  }
}

// One renewal at a time. Concurrent refusals share the exchange instead of each
// opening their own, which is what keeps a page full of polls from becoming a
// token-endpoint storm (S5.1, S5.6).
export function renewAccessToken(signal?: AbortSignal): Promise<RenewalOutcome> {
  if (renewalInFlight !== null) return renewalInFlight;
  // An expired session renews nothing until the operator signs in again (S5.6).
  if (expired || snapshot.status !== 'signed-in' || accessToken === '') return Promise.resolve('stale');
  if (refreshToken === '') return Promise.resolve('refused');
  const requested = refreshToken;
  const attempt = exchangeRefreshToken(requested, signal);
  renewalInFlight = attempt;
  void attempt.then(() => {
    if (renewalInFlight === attempt) renewalInFlight = null;
  });
  return attempt;
}

// The renewal failed. The bearer is dropped, but the session is NOT closed: `status`
// stays `signed-in`, so `App` keeps the workspace mounted with the data it already
// loaded and `store` does not clear the selected zone. The fact travels on the
// expiry channel and the notice above the workspace explains it (S5.3, S5.8).
//
// The instance is NOT replaced either: the generation answers "which session owns
// this state", not "does this session still hold a usable bearer", so moving it
// here would make every reader keyed on the instance — the actions directory, the
// chosen responsible, the executive summary — discard what this same session read.
// The next sign-in adopts a new instance and clears them then. A read already in
// flight belongs to this session too: its answer is either data this session asked
// for or the refusal the panel now states.
export function expireSession(): void {
  if (snapshot.status !== 'signed-in') return;
  accessToken = '';
  idToken = '';
  refreshToken = '';
  accessExpiresAtMs = 0;
  persistRefreshToken('');
  setExpired(true);
}

// The roles the token declares, or `null` when it declares none usable. No
// default, no fallback and no inference: an absent, non-array, empty or
// non-string list is "not informed", never "viewer". The signature is NOT
// verified here — the server, which does verify it, remains the only authority.
export function decodeRoles(token: string): string[] | null {
  const payload = decodeJWTPayload(token);
  if (!record(payload)) return null;
  const realmAccess = record(payload.realm_access) ? payload.realm_access : null;
  if (!realmAccess || !Array.isArray(realmAccess.roles)) return null;
  const roles: string[] = [];
  for (const role of realmAccess.roles) {
    if (!nonempty(role)) continue;
    const name = role.trim();
    if (!roles.includes(name)) roles.push(name);
  }
  return roles.length > 0 ? roles : null;
}

// The single role the token effectively holds, in the ratified precedence
// `admin > analista > viewer`, or `null` when it declares none of the three. The
// answer is membership, never the first element: the realm grants its admin
// account both `viewer` and `admin`, and the order of the claim is the identity
// provider's. Like `decodeRoles` this reads an UNVERIFIED payload, so it is a
// display and affordance hint — the server decides every permission.
export function decodeEffectiveRole(token: string): UserRole | null {
  return effectiveRole(decodeRoles(token));
}

// --- PKCE ------------------------------------------------------------------

function randomBase64URL(byteLength: number): string {
  const bytes = new Uint8Array(byteLength);
  crypto.getRandomValues(bytes);
  return encodeBase64URL(bytes);
}

function parseTransaction(stored: string | null): { state: string; verifier: string } | null {
  if (stored === null) return null;
  try {
    const parsed: unknown = JSON.parse(stored);
    if (!record(parsed) || !nonempty(parsed.state) || !nonempty(parsed.verifier)) return null;
    return { state: parsed.state, verifier: parsed.verifier };
  } catch {
    return null;
  }
}

export function startLogin(): void {
  publish({ status: 'signing-in', roles: null, reason: null });
  void beginAuthorizationCodeFlow('login');
}

// Opens Keycloak's own sign-up form. Registration is a realm setting
// (`registrationAllowed`), not something the page can grant: on a realm that
// does not allow it Keycloak answers with its own error page, and the account
// that comes back is whatever the realm makes of it, roles included.
export function startRegistration(): void {
  publish({ status: 'signing-in', roles: null, reason: null });
  void beginAuthorizationCodeFlow('register');
}

// Sign-in or sign-up with Google, brokered by Keycloak. It is the ordinary
// sign-in round trip with `kc_idp_hint`, which makes Keycloak hand the browser to
// Google straight away. On a first visit Keycloak creates the account from the
// Google profile (with the realm's default roles), so the same button serves both
// tabs. The page still only ever receives a Keycloak code: never a Google token.
export function startGoogleLogin(): void {
  publish({ status: 'signing-in', roles: null, reason: null });
  void beginAuthorizationCodeFlow('login', googleIdentityProvider);
}

function authorizationEndpoint(intent: AuthorizationIntent): string {
  // `/registrations` is Keycloak's sign-up entry point for the OIDC protocol: it
  // takes the same parameters as `/auth` and lands on the registration form.
  return intent === 'register'
    ? `${issuer}/protocol/openid-connect/registrations`
    : `${issuer}/protocol/openid-connect/auth`;
}

async function beginAuthorizationCodeFlow(intent: AuthorizationIntent, identityProvider?: string): Promise<void> {
  try {
    const state = randomBase64URL(32);
    const verifier = randomBase64URL(32);
    const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier));
    const challenge = encodeBase64URL(new Uint8Array(digest));
    // Written once, read and removed at the callback.
    sessionStorage.setItem(pkceTransactionKey, JSON.stringify({ state, verifier }));
    const authorization = new URL(authorizationEndpoint(intent));
    authorization.search = new URLSearchParams({
      client_id: clientID,
      redirect_uri: redirectURI,
      response_type: 'code',
      scope: 'openid',
      state,
      code_challenge: challenge,
      code_challenge_method: 'S256',
      // Keycloak's pages follow the page's language. The realm must list `es`
      // as a supported locale for this to apply; otherwise it is ignored.
      ui_locales: 'es',
      ...(identityProvider ? { kc_idp_hint: identityProvider } : {}),
    }).toString();
    window.location.assign(authorization.href);
  } catch {
    // A browser that cannot build the challenge never reaches the provider:
    // the session stays closed instead of sending a weak or absent challenge.
    publish({ status: 'signed-out', roles: null, reason: null });
  }
}

export function hasPendingCallback(search: string): boolean {
  const callback = new URLSearchParams(search);
  return ['code', 'state', 'error'].some((key) => (callback.get(key) ?? '') !== '');
}

export async function completeLogin(search: string): Promise<void> {
  const callback = new URLSearchParams(search);
  const code = callback.get('code') ?? '';
  const returnedState = callback.get('state') ?? '';
  const oauthError = callback.get('error') ?? '';
  // The exchange is a network round trip: until it settles the page is neither
  // signed out nor signed in, and the sign-in screen says so instead of offering
  // a control that would restart the flow underneath it.
  publish({ status: 'signing-in', roles: null, reason: null });
  try {
    const stored = sessionStorage.getItem(pkceTransactionKey);
    sessionStorage.removeItem(pkceTransactionKey);
    const transaction = parseTransaction(stored);
    if (oauthError !== '') throw new Error('login_rejected');
    if (code === '' || returnedState === '' || transaction === null || returnedState !== transaction.state) {
      throw new Error('login_state_invalid');
    }
    const response = await fetch(`${issuer}/protocol/openid-connect/token`, {
      method: 'POST',
      cache: 'no-store',
      credentials: 'omit',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: new URLSearchParams({
        grant_type: 'authorization_code',
        client_id: clientID,
        code,
        redirect_uri: redirectURI,
        code_verifier: transaction.verifier,
      }),
    });
    if (!response.ok) throw new Error('login_token_exchange_failed');
    const tokenResponse: unknown = await response.json();
    const token = record(tokenResponse) && typeof tokenResponse.access_token === 'string' ? tokenResponse.access_token : '';
    if (token === '') throw new Error('login_token_missing');
    const returnedIDToken = record(tokenResponse) && typeof tokenResponse.id_token === 'string' ? tokenResponse.id_token : '';
    // The refresh token is optional at the transport level: a realm that does not
    // issue one leaves the session unable to renew, and a 401 then expires it
    // instead of silently retrying. No credential field is added to the page.
    const returnedRefreshToken =
      record(tokenResponse) && typeof tokenResponse.refresh_token === 'string' ? tokenResponse.refresh_token.trim() : '';
    const lifetime = record(tokenResponse) ? declaredLifetimeMs(tokenResponse.expires_in) : 0;
    connectSession(token, returnedIDToken, returnedRefreshToken, lifetime);
  } catch (error) {
    resetSession('login-failed');
    throw error instanceof Error ? error : new Error('login_failed');
  } finally {
    // The callback query is consumed on every path: success, refusal and
    // provider error alike. The hash survives so the opened section is kept.
    window.history.replaceState(null, '', `${window.location.pathname}${window.location.hash}`);
  }
}

// What the application calls once, at startup. A return from the identity provider
// is an ordinary page load whose query carries the callback, and this exchange is
// the only thing that can turn that query into a session; without a caller the
// round trip could never complete, which is exactly what happened: the token
// exchange was tree-shaken out of the bundle because nothing reached it.
//
// It never rejects. `completeLogin` has already closed the session and cleared the
// query on every failure path, so there is nothing left for the page to repair and
// an unhandled rejection would only reach the console.
export async function resumePendingLogin(search: string): Promise<void> {
  if (!hasPendingCallback(search)) return;
  try {
    await completeLogin(search);
  } catch {
    // Intentionally empty: the signed-out state is already published and the
    // callback query is already gone. Refusing loudly here would strand the
    // operator on an error they cannot act on.
  }
}

function connectSession(
  token: string,
  returnedIDToken: string,
  newRefreshToken: string,
  lifetimeMs: number,
): void {
  accessToken = token;
  idToken = returnedIDToken;
  refreshToken = newRefreshToken;
  persistRefreshToken(newRefreshToken);
  accessExpiresAtMs = expiresAtFor(token, lifetimeMs);
  // The instance changed before any consumer is told about it, so a subscriber
  // that reads the generation from its own callback already sees the new one.
  adoptGeneration();
  publish({ status: 'signed-in', roles: decodeRoles(token), reason: null });
  setExpired(false);
}

export function signOut(): void {
  const idTokenHint = idToken;
  sessionStorage.removeItem(pkceTransactionKey);
  // The memory copy is dropped before the browser leaves the page, so a failed
  // redirect cannot leave a usable token behind.
  resetSession();
  try {
    const logout = new URL(`${issuer}/protocol/openid-connect/logout`);
    logout.search = new URLSearchParams({
      id_token_hint: idTokenHint,
      client_id: clientID,
      post_logout_redirect_uri: redirectURI,
    }).toString();
    window.location.assign(logout.href);
  } catch {
    // Session already closed locally; there is nothing else to state.
  }
}

// Closes the session. `reason` is `'rejected'` only when the caller is the
// transport reporting a 401 for a non-empty bearer it actually sent (S3), and
// `'login-failed'` only when the callback could not complete; a logout and a
// tokenless 401 pass `null` and say nothing about a token the server never saw.
export function resetSession(reason: SessionState['reason'] = null): void {
  // A reset with nothing in memory is not a new instance: reporting one would
  // discard session-scoped state that never belonged to a bearer.
  const hadInstance = accessToken !== '' || idToken !== '' || refreshToken !== '';
  accessToken = '';
  idToken = '';
  refreshToken = '';
  accessExpiresAtMs = 0;
  persistRefreshToken('');
  if (hadInstance) adoptGeneration();
  publish({ status: 'signed-out', roles: null, reason });
  setExpired(false);
}

// A page restored from the back/forward cache keeps the session it had in memory.
// A `signing-in` left behind by a redirect the operator abandoned — pressing Back
// at the identity provider — would otherwise stay in flight forever, and the
// sign-in control is disabled while it is in flight: the operator could not retry
// without reloading. This is the one event that can end that state honestly, and
// it deliberately clears only that state: a restored page holding a real session
// keeps it, because signing the operator out here would be a worse defect than the
// latch it prevents.
export function resetInterruptedLogin(): void {
  if (snapshot.status === 'signing-in') resetSession();
}
