// The one transport that decides whether an authenticated request is renewed.
//
// "Renew or expire" used to be duplicated in four layers (`api.ts`,
// `infrastructure.ts`, `notifications.ts`, `history-csv.ts`), each calling
// `resetSession('rejected')` on its own `401`. That is why a refused token closed
// the page even when another layer had already renewed it (S5.7). Every
// authenticated read now comes through this function, and none of those callers
// decides anything about the session:
//
//   1. inside the renewal window (S5.2), renew BEFORE sending, so a background poll
//      is never the request that discovers a dead token;
//   2. a `401` for a bearer the session still holds triggers exactly ONE renewal and
//      ONE retry (S5.1). A second refusal is returned as the answer;
//   3. a failed renewal expires the session (S5.3) and reports the refusal to the
//      caller, which states the outcome without retrying;
//   4. an expired session renews nothing, so a page full of polls cannot storm the
//      token endpoint (S5.6);
//   5. a request that carried no bearer, a `401` for a bearer the session no longer
//      holds, and an answer the caller has already superseded are never renewed;
//   6. an aborted caller is an abort, never an expiry — and never anyone else's:
//      the renewal is shared and owned by the session, so aborting the caller that
//      started it only stops that caller waiting;
//   7. a renewal that got no judgeable answer (network, timeout, 5xx, 429) is a
//      transient failure, never an expiry: before sending, the request goes out
//      with the bearer it has; after a `401`, it fails like a network error, and
//      the next request tries again.
import { expireSession, getAccessToken, isAccessTokenExpiring, renewAccessToken } from './session';

export interface AuthorizedRequest {
  url: string;
  method?: string;
  body?: string;
  // Everything except `Authorization`: the helper owns that header, so a retry
  // cannot carry the token that was just refused.
  headers?: Record<string, string>;
  signal?: AbortSignal;
  // `false` only for the unauthenticated gateway probe: no bearer, no renewal.
  authenticated?: boolean;
  // The caller's own supersession rule, asked before a renewal is spent on an
  // answer that has already been replaced on its lane.
  shouldRenew?: (token: string) => boolean;
}

export interface AuthorizedAnswer {
  // The answer of the attempt that counts: the first one, or the single retry.
  response: Response;
  // The bearer that attempt actually carried ('' when none travelled).
  token: string;
  // The server answered `401` to a non-empty bearer.
  refused: boolean;
  // The renewal failed: the session is expired and this refusal is its evidence.
  expired: boolean;
}

export type AuthorizedResult =
  | { state: 'answered'; answer: AuthorizedAnswer }
  // No answer at all: the proactive renewal failed before anything was sent.
  | { state: 'expired' };

function abortedError(): DOMException {
  return new DOMException('Aborted', 'AbortError');
}

async function send(request: AuthorizedRequest, token: string): Promise<Response> {
  const headers: Record<string, string> = { ...(request.headers ?? {}) };
  if (request.authenticated !== false) headers.Authorization = `Bearer ${token}`;
  return fetch(request.url, {
    method: request.method ?? 'GET',
    body: request.body,
    headers,
    // The export/read is a snapshot, never a cached page, and the identity
    // provider's cookie is not part of the request.
    cache: 'no-store',
    credentials: 'omit',
    signal: request.signal,
  });
}

export async function authorizedRequest(request: AuthorizedRequest): Promise<AuthorizedResult> {
  if (request.authenticated === false) {
    const response = await send(request, '');
    return { state: 'answered', answer: { response, token: '', refused: false, expired: false } };
  }

  if (isAccessTokenExpiring()) {
    const outcome = await renewAccessToken(request.signal);
    if (request.signal?.aborted === true) throw abortedError();
    if (outcome === 'refused') {
      expireSession();
      return { state: 'expired' };
    }
  }

  let token = getAccessToken();
  let response = await send(request, token);
  if (response.status !== 401 || token === '') {
    return {
      state: 'answered',
      answer: { response, token, refused: response.status === 401 && token !== '', expired: false },
    };
  }

  const stillCurrent = getAccessToken() === token;
  const allowed = request.shouldRenew === undefined || request.shouldRenew(token);
  if (!stillCurrent || !allowed) {
    // The refusal belongs to the request that received it: it reports itself and is
    // never a reason to renew or to expire the session that replaced it.
    return { state: 'answered', answer: { response, token, refused: true, expired: false } };
  }

  const outcome = await renewAccessToken(request.signal);
  if (request.signal?.aborted === true) throw abortedError();
  if (outcome === 'unavailable') {
    // The identity provider gave no answer this client can judge. The refusal is
    // not the session's: it is reported the way an unreachable service is, through
    // the caller's own network-failure path (rule 7).
    throw new TypeError('renewal_unavailable');
  }
  if (outcome !== 'renewed') {
    if (outcome === 'refused') expireSession();
    return { state: 'answered', answer: { response, token, refused: true, expired: outcome === 'refused' } };
  }

  // Exactly one retry, with the bearer the renewal just adopted.
  token = getAccessToken();
  response = await send(request, token);
  return {
    state: 'answered',
    answer: { response, token, refused: response.status === 401 && token !== '', expired: false },
  };
}
