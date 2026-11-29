// S5.8 — the notice that explains an expired session without taking the page away.
//
// It reads the expiry channel, never the public session snapshot: the workspace is
// mounted on `status === 'signed-in'`, and expiry deliberately does not change that
// value, so the view underneath keeps its data and the selected zone.
//
// Three properties travel with the markup:
//   1. `role="alert"` is the announcement the requirement names; appearing says the
//      sentence once, and no focus is moved away from where the operator was
//      (an alert is not a dialog and does not trap the keyboard);
//   2. it is in normal flow, so it covers nothing and blocks nothing: every control
//      of the page underneath stays reachable and clickable;
//   3. its single button starts the SSO flow that already exists. The product gains
//      no credential field (S5.5).
import { useSyncExternalStore } from 'react';

import { SESSION_EXPIRED_ACTION, sessionExpiredCopy } from '../app/sessionCopy';
import { isSessionExpired, startLogin, subscribeSessionExpiry } from '../core/session';

export function SessionExpiryNotice() {
  const expired = useSyncExternalStore(subscribeSessionExpiry, isSessionExpired, isSessionExpired);
  if (!expired) return null;
  return (
    <div className="session-expiry-notice" id="session-expiry-notice" role="alert">
      <p id="session-expiry-copy">{sessionExpiredCopy()}</p>
      <button id="session-expiry-login" className="secondary-button" type="button" onClick={() => startLogin()}>
        {SESSION_EXPIRED_ACTION}
      </button>
    </div>
  );
}
