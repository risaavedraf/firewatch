import { act, fireEvent, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { App } from '../../src/App';
import { defaultRoute, routeFromHash, routes } from '../../src/app/routes';
import { issuer, pkceTransactionKey } from '../../src/config';
import { completeLogin, resetSession } from '../../src/core/session';

import { createCryptoStub, createFetchStub, flush, jwt } from '../core/harness';

// N4 — the nine real areas are now nine views, and exactly one of them is
// rendered at a time. The retired page stacked all nine sections in one scroll,
// which is the symptom the user reported ("puedo scrolleando ver toda la info,
// no por separado").

function navigate(hash: string) {
  window.location.hash = hash;
  act(() => {
    window.dispatchEvent(new Event('hashchange'));
  });
}

function renderedViews(): string[] {
  return [...document.querySelectorAll('[data-view]')].map(node => node.getAttribute('data-view') ?? '');
}

// The global product navigation keeps its three shortcuts in the bar and the rest
// of the destinations behind the "Más destinos" disclosure. A hidden panel's
// links are not reachable, so the queries that need them open the panel first.
async function openMoreDestinations(): Promise<void> {
  const button = document.querySelector('.product-nav__summary');
  if (!(button instanceof HTMLButtonElement) || button.getAttribute('aria-expanded') === 'true') return;
  await userEvent.click(button);
}

// The workspace is only rendered with an established session (the sign-in screen
// stands in for it otherwise, see `auth.test.tsx`), so every routing test starts
// signed in. The role is irrelevant here: no route depends on it.
const TOKEN_URL = `${issuer}/protocol/openid-connect/token`;

beforeEach(async () => {
  window.location.hash = '';
  const fetchStub = createFetchStub();
  vi.stubGlobal('fetch', fetchStub.fetch);
  vi.stubGlobal('crypto', createCryptoStub());
  window.sessionStorage.setItem(pkceTransactionKey, JSON.stringify({ state: 's', verifier: 'verifier' }));
  const callback = completeLogin('?code=c&state=s');
  await flush();
  fetchStub.answer(TOKEN_URL, { access_token: jwt({ realm_access: { roles: ['viewer'] } }), id_token: jwt({ sub: 'u' }) });
  await callback;
});

afterEach(() => {
  resetSession();
  vi.unstubAllGlobals();
});

test('the twelve product views are declared once, in navigation order (S7.1)', () => {
  const ids = routes.map(route => route.id);
  // Declared in navigation order, in three groups: Prevención, Información and
  // Coordinación. T5 retires the three pages that showed the inside of the system
  // instead of the product — the "not implemented yet" inventory (`#pending`), the
  // services board (`#status`) and the session plus permissions matrix (`#session`)
  // — so the Acceso group goes with the only page it held. `#actions` joins
  // Prevención beside the territory and the batch history (T12), and PM-11 adds the
  // dedicated synthetic-infrastructure demo in the same group; `#observations`
  // follows as the PM-09 field-observation page, `#simulator` is the PM-03
  // counterfactual page that explains the rule behind one zone's stored level,
  // `#notifications` joins Coordinación beside the activity register (PM-08), and
  // `#compare` is PM-05's own comparator, declared beside the batch history it
  // compares across zones. T4 adds `#executive` beside the territory: the executive
  // panel is the aggregate reading of the same catalogue, and the canvas bar carries
  // it as its fourth shortcut.
  expect(ids).toEqual([
    'overview',
    'executive',
    'infrastructure',
    'history',
    'compare',
    'actions',
    'observations',
    'simulator',
    'sources',
    'jobs',
    'notifications',
    'audit',
  ]);
  expect(new Set(ids).size).toBe(ids.length);
  // The three retired ids are not merely unlisted: there is no view left to reach.
  for (const retired of ['pending', 'status', 'session']) expect(ids).not.toContain(retired);
});

test('exactly one view is rendered at a time and the default view is the territory', () => {
  render(<App />);

  expect(renderedViews()).toEqual(['overview']);
});

test('an unknown or empty hash normalises to the default view instead of rendering nothing', () => {
  render(<App />);

  navigate('#not-a-real-view');
  expect(renderedViews()).toEqual(['overview']);

  navigate('');
  expect(renderedViews()).toEqual(['overview']);
});

test('every declared view is reachable by its hash and only that one is rendered', () => {
  render(<App />);

  for (const route of routes) {
    navigate(route.hash);
    expect(renderedViews()).toEqual([route.id]);
  }
});

test('the navigation offers every declared view and none of the three retired pages (S7.1)', async () => {
  render(<App />);
  await openMoreDestinations();

  const nav = document.querySelector('.product-nav') as HTMLElement;
  for (const route of routes) {
    // Every declared destination is offered under its own hash. The panel's rows
    // name it with the route label itself, and the name search is anchored and
    // scoped to the navigation: «Alertas del territorio» contains the overview's
    // «Territorio», so an unanchored match would accept either link as proof of the
    // other.
    expect(nav.querySelector(`a[href="${route.hash}"]`), `${route.hash} is not offered`).not.toBeNull();
    // The bar's four shortcuts keep the canvas' short word («Mapa», «Historial»,
    // «Acciones», «Panel») and are pinned by their own accessible names in the test
    // above; every other destination is a row in this panel.
    if (nav.querySelector(`.product-nav__panel a[href="${route.hash}"]`) === null) continue;
    const link = within(nav).getByRole('link', { name: new RegExp(`^${route.label}$`, 'i') });
    expect(link).toHaveAttribute('href', route.hash);
  }

  // The menu mirrors the router: a destination retired from the router cannot keep
  // an entry here, or the entry would land on the default view instead of the page
  // it names. The three internal pages leave no link behind, in the bar or in its
  // panel.
  const hrefs = [...nav.querySelectorAll('a[href]')].map(link => link.getAttribute('href'));
  for (const retired of ['#pending', '#status', '#session']) {
    expect(hrefs).not.toContain(retired);
    expect(nav.querySelector(`a[href="${retired}"]`)).toBeNull();
  }
  expect(nav.textContent).not.toMatch(/aún no implementado/i);
  expect(nav.textContent).not.toMatch(/estado de servicios/i);
  expect(nav.textContent).not.toMatch(/sesión y permisos/i);
});

// The reported defect: the reader navigated and the panel was still open over the
// screen they had just opened. It was not a missing handler — the route-change
// effect reopened the panel for every grouped destination. The panel now closes on
// every route change, whatever caused it — an edited hash, Back/Forward or a menu
// selection — and the destination arrived at stays marked.
test('every route change closes the panel and still marks the destination arrived at (S8.1)', async () => {
  const user = userEvent.setup();
  render(<App />);

  // An edited hash lands on a grouped destination with the panel closed.
  navigate('#audit');
  const button = screen.getByRole('button', { name: /más destinos/i });
  const panel = document.querySelector('.product-nav__panel') as HTMLElement;
  expect(button).toHaveAttribute('aria-expanded', 'false');

  // The reader opens it, then the history moves: Back/Forward is a route change
  // the menu did not cause, so it closes the panel instead of revealing an entry.
  await user.click(button);
  expect(button).toHaveAttribute('aria-expanded', 'true');
  navigate('#notifications');
  expect(button).toHaveAttribute('aria-expanded', 'false');
  expect(panel).toHaveAttribute('hidden');
  expect([...document.querySelectorAll('.product-nav [aria-current="page"]')].map(link => link.getAttribute('href'))).toEqual(['#notifications']);

  // A hashchange for the route already open is not a route change: it must not
  // open what the reader closed.
  act(() => {
    window.dispatchEvent(new Event('hashchange'));
  });
  expect(button).toHaveAttribute('aria-expanded', 'false');

  // Choosing a destination from the menu closes it on arrival.
  await user.click(button);
  expect(button).toHaveAttribute('aria-expanded', 'true');
  await user.click(screen.getByRole('link', { name: 'Registro de actividad' }));
  expect(window.location.hash).toBe('#audit');
  expect(button).toHaveAttribute('aria-expanded', 'false');
  expect(renderedViews()).toEqual(['audit']);
  expect([...document.querySelectorAll('.product-nav [aria-current="page"]')].map(link => link.getAttribute('href'))).toEqual(['#audit']);

  // …including a destination the reader had already visited.
  await user.click(button);
  navigate('#notifications');
  expect(button).toHaveAttribute('aria-expanded', 'false');
  expect([...document.querySelectorAll('.product-nav [aria-current="page"]')].map(link => link.getAttribute('href'))).toEqual(['#notifications']);
});

// T4 — the executive panel is a real destination, not a panel of the overview:
// it reads the same server summary through its own route, and the canvas' fourth
// shortcut points at it. Every hash the router declared before T4 is still here;
// T5 retires three of them, so this is the twelve the product keeps.
test('all twelve hashes and the four bar shortcuts are declared, and only the opened one renders', async () => {
  render(<App />);

  const hashes = routes.map(route => route.hash);
  expect(hashes).toEqual([
    '#overview',
    '#executive',
    '#infrastructure',
    '#history',
    '#compare',
    '#actions',
    '#observations',
    '#simulator',
    '#sources',
    '#jobs',
    '#notifications',
    '#audit',
  ]);
  expect(new Set(hashes).size).toBe(12);

  const shortcuts = [...document.querySelectorAll('.product-nav__shortcuts a[href]')];
  expect(shortcuts.map(link => link.textContent?.trim())).toEqual(['Mapa', 'Historial', 'Acciones', 'Panel']);
  expect(shortcuts.map(link => link.getAttribute('href'))).toEqual(['#overview', '#history', '#actions', '#executive']);
  expect(shortcuts.map(link => link.getAttribute('aria-label'))).toEqual([
    'Mapa · Territorio',
    'Historial de lotes',
    'Acciones preventivas',
    'Panel ejecutivo',
  ]);

  for (const hash of hashes) {
    navigate(hash);
    expect(renderedViews()).toEqual([hash.slice(1)]);
  }
});

// The shortcut is additive: the three the bar already carried keep their place
// and their accessible names, and the reader's current destination stays marked
// exactly once on the new route.
test('the executive panel has a dedicated #executive route, shortcut and document title', async () => {
  render(<App />);

  navigate('#executive');
  expect(renderedViews()).toEqual(['executive']);
  expect(document.getElementById('executive-view-title')?.textContent).toBe('Panel ejecutivo');
  expect(document.title).toBe('Panel ejecutivo | FireWatch');

  const current = [...document.querySelectorAll('.product-nav [aria-current="page"]')];
  expect(current).toHaveLength(1);
  expect(current[0]).toHaveAttribute('href', '#executive');
  // The clipped live region names the open screen, not the previous one.
  expect(document.querySelector('.product-nav__announcement')?.textContent).toContain('Panel ejecutivo');
});

// A modified activation is the browser's, so it must not touch this tab.
// Ctrl/Cmd+click (and a non-primary button) opens elsewhere and leaves the
// document exactly where it was — and the panel with it: a navigation this tab
// never made must not close the reader's menu behind their back. jsdom navigates
// unconditionally on a dispatched click, so the harness prevents the same-tab
// default exactly where a browser would use a new tab; the product never calls
// preventDefault itself.
test.each([
  ['Control', { ctrlKey: true, button: 0 }],
  ['Meta', { metaKey: true, button: 0 }],
  ['non-primary', { button: 1 }],
] as const)('a %s activation on a grouped destination leaves this tab and its panel exactly where they were (S8.1)', async (_label, clickOptions) => {
  const user = userEvent.setup();
  render(<App />);

  // A route change closes the panel, so the reader opens it themselves.
  navigate('#notifications');
  const button = screen.getByRole('button', { name: /más destinos/i });
  expect(button).toHaveAttribute('aria-expanded', 'false');
  await user.click(button);
  expect(button).toHaveAttribute('aria-expanded', 'true');

  const compare = screen.getByRole('link', { name: /comparador/i });
  const nativeNewTab = (event: MouseEvent) => {
    if (event.ctrlKey || event.metaKey || event.button !== 0) event.preventDefault();
  };
  compare.addEventListener('click', nativeNewTab);
  fireEvent.click(compare, clickOptions);
  compare.removeEventListener('click', nativeNewTab);

  // The old tab did not move, and the menu was not closed behind its back.
  expect(window.location.hash).toBe('#notifications');
  expect(button).toHaveAttribute('aria-expanded', 'true');
  expect([...document.querySelectorAll('.product-nav [aria-current="page"]')].map(link => link.getAttribute('href'))).toEqual(['#notifications']);
});

// The reported keyboard defect (L20): pressing Enter on the workspace "Saltar al
// contenido" link wrote `#content` into the address bar, the router read that
// undeclared fragment as the default view, and the reader was moved from the view
// they had open to Overview with focus still outside the content. The link is a
// shell concern, so the router keeps its own contract — an unknown fragment still
// normalises to the default view — and what is pinned here is that the shell no
// longer produces one.
test('the skip link keeps the opened view and lands focus in the content region', async () => {
  const user = userEvent.setup();
  render(<App />);

  const skipLink = screen.getByRole('link', { name: /saltar al contenido/i });
  // Both a view other than the default and the default itself: a fallback to
  // Overview is invisible from Overview, which is how the defect stayed hidden.
  for (const hash of ['#audit', '#overview'] as const) {
    navigate(hash);
    expect(renderedViews()).toEqual([hash.slice(1)]);

    skipLink.focus();
    await user.keyboard('{Enter}');

    // The fragment the router reads is still the view that was open...
    expect(window.location.hash).toBe(hash);
    expect(renderedViews()).toEqual([hash.slice(1)]);
    // ...and focus is in the content region instead of left behind.
    expect(document.activeElement).toBe(document.getElementById('content'));
  }
});

test('the active navigation entry follows every opened view and marks nothing else', () => {
  render(<App />);

  for (const route of routes) {
    navigate(route.hash);
    const active = [...document.querySelectorAll('nav a[aria-current="page"]')];
    expect(active).toHaveLength(1);
    expect(active[0]).toHaveAttribute('href', route.hash);
    // The clipped live region names the open screen, not the previous one.
    expect(document.querySelector('.product-nav__announcement')?.textContent).toContain(route.label);
  }
});

test('the notification centre has its own hash and navigation entry', async () => {
  render(<App />);
  await openMoreDestinations();

  navigate('#notifications');
  expect(renderedViews()).toEqual(['notifications']);

  // The route change closed the menu; the entry is still there and still marked.
  await openMoreDestinations();
  const link = screen.getByRole('link', { name: /alertas del territorio/i });
  expect(link).toHaveAttribute('href', '#notifications');
  expect(link).toHaveAttribute('aria-current', 'page');
});

// PM-05 — the zone comparator is a destination of its own, not a panel inside
// the batch history: comparing two or three zones in one read is a different
// question from one zone's rows.
test('the zone comparator has a dedicated #compare route and navigation entry', async () => {
  render(<App />);
  await openMoreDestinations();

  expect(screen.getByRole('link', { name: /comparador/i })).toHaveAttribute('href', '#compare');

  navigate('#compare');
  expect(renderedViews()).toEqual(['compare']);
  expect(document.getElementById('compare-title')?.textContent).toBe('Comparador de zonas');
  // The route change closed the menu; reopen it to read the marked entry.
  await openMoreDestinations();
  expect(screen.getByRole('link', { name: /comparador/i })).toHaveAttribute('aria-current', 'page');
});

// PM-11 — the synthetic infrastructure demo is a dedicated view, not a panel
// appended to the territory overview. It keeps its own hash and navigation entry.
test('the synthetic infrastructure demo has a dedicated #infrastructure route and navigation entry', async () => {
  render(<App />);
  await openMoreDestinations();

  expect(screen.getByRole('link', { name: /infraestructura/i })).toHaveAttribute('href', '#infrastructure');

  navigate('#infrastructure');
  expect(renderedViews()).toEqual(['infrastructure']);
  expect(document.getElementById('infrastructure-title')?.textContent).toBe('Infraestructura prioritaria');
  expect(document.getElementById('infrastructure-synthetic')).not.toBeNull();
});

// PM-03 — the counterfactual simulator is a page of its own in the Prevención
// group, not a control hidden inside the territory panel: it explains how the
// rule produced one zone's stored level, and the operator has to be able to reach
// it by its own hash.
test('the counterfactual simulator has a dedicated #simulator route and navigation entry', async () => {
  render(<App />);
  await openMoreDestinations();

  const link = screen.getByRole('link', { name: /^simulador$/i });
  expect(link).toHaveAttribute('href', '#simulator');

  navigate('#simulator');
  expect(renderedViews()).toEqual(['simulator']);
  expect(document.getElementById('simulator-title')?.textContent).toBe('Simulador');
  // The D-D label is the view's own statement that the result is the rule, not a
  // forecast: it must be reachable by hash and present without a simulation.
  expect(document.getElementById('simulator-how-title')?.textContent).toBe('Cómo lo calculó la regla');
  expect(link).toHaveAttribute('aria-current', 'page');
});

// T5 — S7.1 retires the three internal pages from the router as well as from the
// menu. A saved `#pending`, `#status` or `#session` link no longer opens a page
// that showed the inside of the system: it normalises to the default view, exactly
// as any other fragment the router does not declare. What the router keeps — every
// remaining view resolving, and exactly one destination marked — is pinned by the
// tests above, so the retirement cannot be read as a lost destination.
test('the three retired pages no longer resolve by hash and keep no navigation entry (S7.1)', async () => {
  render(<App />);

  for (const retired of ['#pending', '#status', '#session']) {
    navigate(retired);
    expect(renderedViews()).toEqual(['overview']);
    expect(routeFromHash(retired)).toBe(defaultRoute);
  }

  await openMoreDestinations();
  const nav = document.querySelector('.product-nav') as HTMLElement;
  const hrefs = [...nav.querySelectorAll('a[href]')].map(link => link.getAttribute('href'));
  for (const retired of ['#pending', '#status', '#session']) expect(hrefs).not.toContain(retired);
});
