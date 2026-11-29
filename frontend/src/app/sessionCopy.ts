// The single source of the copy that explains a session which is not signed in.
//
// The session model can say WHY it is closed: `'login-failed'` means a return from
// the identity provider could not be turned into a session. The `'rejected'` reason
// no longer has a writer — the shared transport renews or expires and never closes
// the session for a refusal (S5.7) — so the branch that read it is gone instead of
// being kept as a second sentence nobody can reach (S10.1).
import type { SessionState } from '../core/session';

// S5.3/S5.4 — the one sentence of the expired flow, verbatim from the glossary.
// The renewal could not be completed, so the page states the outcome and offers the
// existing sign-in: no status code, no word about tokens, no blank screen.
export const SESSION_EXPIRED = 'Tu sesión expiró. Vuelve a entrar.';

// The control that starts the flow the page already has. It is a label, not a
// second mechanism: the notice calls `startLogin`, the same SSO round trip.
export const SESSION_EXPIRED_ACTION = 'Vuelve a entrar';

export function sessionExpiredCopy(): string {
  return SESSION_EXPIRED;
}

// The refusal sentence and the `reason === 'rejected'` branch it served are gone:
// no writer in `src` produces that reason any more (the shared transport renews or
// expires and never closes the session for a refusal), so the branch was unreachable
// and the sentence was the only place the product still named what was refused.
export function idleCopy(_session: Pick<SessionState, 'reason'>, action: string): string {
  return `Conecta un token autorizado para ${action}.`;
}

// The sidebar session card's detail line, shown only while there is no established
// session: it is the first-visit sentence, not a refusal, and a round trip that came
// back without a session says so instead of repeating the first visit.
export function sessionDetailCopy(session: Pick<SessionState, 'reason'>): string {
  return session.reason === 'login-failed' ? 'El acceso no se completó' : 'Inicia sesión para consultar';
}
