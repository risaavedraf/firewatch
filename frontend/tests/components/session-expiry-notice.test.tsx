// S5.8 — the expired-session notice.
//
// It is one `role="alert"` above the workspace, it does not take focus away and it
// does not cover anything: the page keeps working underneath, and the only control
// it adds starts the SSO flow that already exists. The copy is the glossary's
// sentence, with no status code and no internal wording.
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, test, vi } from 'vitest';

import { SESSION_EXPIRED, SESSION_EXPIRED_ACTION } from '../../src/app/sessionCopy';
import { SessionExpiryNotice } from '../../src/components/SessionExpiryNotice';
import { clientID, issuer, pkceTransactionKey } from '../../src/config';
import { completeLogin, expireSession, isSessionExpired, resetSession } from '../../src/core/session';

import { createCryptoStub, createFetchStub, createStorageStub, createWindowStub, flush, jwt } from '../core/harness';

const TOKEN_URL = `${issuer}/protocol/openid-connect/token`;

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

async function connect(): Promise<void> {
  storageStub.storage.setItem(pkceTransactionKey, JSON.stringify({ state: 's', verifier: 'v' }));
  const login = completeLogin('?code=c&state=s');
  await flush();
  fetchStub.answer(TOKEN_URL, {
    access_token: jwt({ realm_access: { roles: ['viewer'] } }),
    id_token: 'id-token',
    refresh_token: 'refresh-token-1',
  });
  await login;
  fetchStub.calls.length = 0;
}

afterEach(() => {
  vi.unstubAllGlobals();
  resetSession();
});

test('renders nothing while the session is live (S5.8)', async () => {
  setup();
  await connect();
  render(<SessionExpiryNotice />);
  expect(screen.queryByRole('alert')).toBeNull();
});

test('a failed renewal shows the alert with the glossary copy and no status code (S5.3, S5.4)', async () => {
  setup();
  await connect();
  expireSession();
  render(<SessionExpiryNotice />);

  const alert = screen.getByRole('alert');
  expect(alert.textContent).toContain(SESSION_EXPIRED);
  expect(SESSION_EXPIRED).toBe('Tu sesión expiró. Vuelve a entrar.');
  // The expired flow names the outcome, never the internal refusal.
  expect(alert.textContent).not.toMatch(/rechazó el token/i);
  expect(alert.textContent).not.toMatch(/\b401\b/);
  expect(screen.getByRole('button', { name: SESSION_EXPIRED_ACTION })).toBeInTheDocument();
  // An alert, not a dialog: the page underneath keeps working.
  expect(alert.getAttribute('aria-modal')).toBeNull();
});

test('the button starts the existing SSO flow and the notice never steals focus (S5.5, S5.8)', async () => {
  setup();
  await connect();
  expireSession();
  render(<SessionExpiryNotice />);
  const button = screen.getByRole('button', { name: SESSION_EXPIRED_ACTION });

  // Appearing does not move the caret: the reader keeps their place.
  expect(document.activeElement).not.toBe(button);

  // It is reachable with the keyboard alone, in one Tab from the document.
  await userEvent.tab();
  expect(document.activeElement).toBe(button);
  await userEvent.keyboard('{Enter}');

  await vi.waitFor(() => expect(windowStub.assign).toHaveBeenCalledTimes(1));
  const target = new URL(windowStub.assign.mock.calls[0][0] as string);
  // The same Authorization Code + PKCE entry point every sign-in uses.
  expect(`${target.origin}${target.pathname}`).toBe(`${issuer}/protocol/openid-connect/auth`);
  expect(target.searchParams.get('client_id')).toBe(clientID);
  expect(target.searchParams.get('response_type')).toBe('code');
  expect(isSessionExpired()).toBe(true);
});

test('the notice does not block the rest of the page (S5.8)', async () => {
  setup();
  await connect();
  expireSession();
  const clicked = vi.fn();
  render(
    <>
      <SessionExpiryNotice />
      <button type="button" onClick={clicked}>
        Consultar el historial
      </button>
    </>,
  );

  expect(screen.getByRole('alert')).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Consultar el historial' }));
  expect(clicked).toHaveBeenCalledTimes(1);
  expect(document.querySelector('[aria-modal="true"]')).toBeNull();
});

// The mount order is the guarantee `App.tsx` owns: the notice is above the
// workspace and the workspace is the same element it always was, so a failed
// renewal cannot unmount the view. This is a structural assertion because the
// whole point is where the element sits in the tree.
test('App mounts the notice above the unchanged workspace mount gate (S5.8)', () => {
  const source = readFileSync(resolve(process.cwd(), 'src', 'App.tsx'), 'utf8');
  const noticeAt = source.indexOf('<SessionExpiryNotice />');
  const workspaceAt = source.indexOf('<Workspace />');
  expect(noticeAt).toBeGreaterThan(-1);
  expect(workspaceAt).toBeGreaterThan(-1);
  expect(noticeAt).toBeLessThan(workspaceAt);
  // The gate is still `signed-in`, which is what keeps the view mounted: expiry
  // travels on its own channel and never becomes a status value.
  expect(source).toContain("session.status === 'signed-in' ?");
});
