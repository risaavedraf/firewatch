import { useEffect, useRef, useState, type MouseEvent as ReactMouseEvent } from 'react';

import { navigationGroups, routes, type RouteDefinition, type ViewId } from '../app/routes';

// T1 — the global product navigation, ported from the approved canvas bar
// (`design/firewatch-v1-vuelo/product-navigation.mjs`). One component, one source
// of truth: every destination is a real route, every href comes from `routes`, and
// the menu groups are the declared navigation groups, so the navigation cannot
// drift from the router.
//
// The canvas keeps four shortcuts in a thin bar outside the workspace, and the
// application now serves all four destinations. The visible labels are the
// canvas' short words; the accessible name is the route's full label, and it
// always starts with the visible word (WCAG 2.5.3). The three the bar already
// carried keep their place: T4 appends the executive panel's shortcut, so the
// earlier destinations do not move under the reader.
const SHORTCUTS: readonly { id: ViewId; label: string; name?: string }[] = [
  { id: 'overview', label: 'Mapa', name: 'Mapa · Territorio' },
  { id: 'history', label: 'Historial' },
  { id: 'actions', label: 'Acciones' },
  { id: 'executive', label: 'Panel' },
];

const shortcuts = SHORTCUTS.flatMap(shortcut => {
  const route = routes.find(candidate => candidate.id === shortcut.id);
  return route === undefined ? [] : [{ ...shortcut, route }];
});

const shortcutIds = new Set(shortcuts.map(shortcut => shortcut.route.id));

// Everything else, grouped by the grouping the router already declares, in the
// declared order. Empty groups are dropped rather than rendered as a heading with
// no destination.
const groups = navigationGroups
  .map(group => ({ group, entries: routes.filter(candidate => candidate.group === group && !shortcutIds.has(candidate.id)) }))
  .filter(candidate => candidate.entries.length > 0);

// The panel id is stable: the application mounts one shell, and `aria-controls`
// has to resolve whether the panel is open or hidden.
const PANEL_ID = 'product-nav-panel';

// A modified or non-primary activation belongs to the browser: it opens the
// destination elsewhere (a new tab, window or download) and leaves this document
// exactly where it was. A navigation this tab never made must not close the
// reader's menu behind their back.
function opensElsewhere(event: ReactMouseEvent<HTMLAnchorElement>): boolean {
  return event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0;
}

// Stable, unique per rendered navigation; an accented group name cannot produce
// an invalid fragment.
function groupId(group: string): string {
  const slug = group
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '');
  return `product-nav-group-${slug === '' ? 'grupo' : slug}`;
}

export function ProductNav({ route }: { route: RouteDefinition }) {
  const [open, setOpen] = useState(false);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const activeRef = useRef<HTMLAnchorElement>(null);
  const navRef = useRef<HTMLElement>(null);
  // The route this component last rendered. It is only a change detector: S8.1
  // closes the panel on every route change, and a same-route re-render (the
  // gateway probe settling, a parent's state moving) is not a route change.
  const renderedRouteId = useRef(route.id);

  // The bar is sticky and in flow, and every rule that reserves it reads
  // `--product-nav-h`: the shell's height, the sticky sidebar top, the aerial rail
  // offset and the coverage view's `scroll-margin-top`. Below 390px the shortcuts
  // and the disclosure wrap onto a second row, so a fixed 48px would reserve less
  // than the bar paints and a focused commune breakdown would land under it. The
  // bar publishes the box it actually occupies, keeps the stylesheet's 48px until
  // it can measure, and re-measures when the viewport or the box changes.
  //
  // The property is written on `body`, not on `:root`, and the bar shadows it with
  // its own 48px (`product-nav.css`): the reserved offset must follow a wrapped bar
  // without the bar sizing itself from the value it publishes.
  useEffect(() => {
    const node = navRef.current;
    if (node === null) return undefined;
    const scope = document.body;
    const publish = (): void => {
      const height = Math.ceil(node.getBoundingClientRect().height);
      // Nothing to measure (jsdom, or a hidden document): keep the fallback
      // instead of reserving zero and letting the bar cover content.
      if (height <= 0) return;
      scope.style.setProperty('--product-nav-h', `${height}px`);
      // The root scroller reads its own `scroll-padding-top` and cannot see a
      // property published on `body`, so the measured reservation is written on
      // `html` too: Tab and Shift+Tab never scroll a control under a wrapped bar.
      document.documentElement.style.setProperty('scroll-padding-top', `${height + 8}px`);
    };
    publish();
    const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(publish);
    observer?.observe(node);
    window.addEventListener('resize', publish);
    return () => {
      observer?.disconnect();
      window.removeEventListener('resize', publish);
      scope.style.removeProperty('--product-nav-h');
      document.documentElement.style.removeProperty('scroll-padding-top');
    };
  }, []);

  // S8.1 — a route change closes the panel, whatever caused it: a destination
  // chosen in the menu, a shortcut in the bar, Back/Forward, a link inside the
  // view or an edited hash. The panel must never stay open over the screen the
  // reader has just opened, so nothing here reopens it and nothing but the trigger
  // opens it.
  useEffect(() => {
    if (renderedRouteId.current === route.id) return;
    renderedRouteId.current = route.id;
    // Focus first, while the panel is still mounted: the focused row is about to
    // become `hidden`, and a browser drops the focus of a hidden subtree to
    // `<body>`. The trigger is the only place the reader's focus can honestly
    // land.
    const active = document.activeElement;
    if (active !== null && panelRef.current?.contains(active) === true) buttonRef.current?.focus();
    setOpen(false);
  }, [route.id]);

  useEffect(() => {
    if (!open) return;
    // The panel is a bounded scroll region: reveal the current destination inside
    // it without moving focus or scrolling the page.
    activeRef.current?.scrollIntoView?.({ block: 'nearest', inline: 'nearest' });

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return;
      setOpen(false);
      buttonRef.current?.focus();
    };
    const onPointerDown = (event: PointerEvent) => {
      const target = event.target;
      if (!(target instanceof Node)) return;
      if (panelRef.current?.contains(target) || buttonRef.current?.contains(target)) return;
      setOpen(false);
    };
    document.addEventListener('keydown', onKeyDown);
    document.addEventListener('pointerdown', onPointerDown);
    return () => {
      document.removeEventListener('keydown', onKeyDown);
      document.removeEventListener('pointerdown', onPointerDown);
    };
  }, [open]);

  return (
    <nav className="product-nav" ref={navRef} aria-label="Navegación del producto FireWatch">
      <ul className="product-nav__shortcuts">
        {shortcuts.map(shortcut => {
          const active = shortcut.route.id === route.id;
          return (
            <li key={shortcut.route.id}>
              <a
                id={`nav-${shortcut.route.id}`}
                className="product-nav__link"
                href={shortcut.route.hash}
                aria-label={shortcut.name ?? shortcut.route.label}
                aria-current={active ? 'page' : undefined}
              >
                {shortcut.label}
              </a>
            </li>
          );
        })}
      </ul>

      {/* S8.2 — the panel is anchored to this box, so the trigger's inline-end
          edge is the panel's inline-end edge whatever the bar's contents are. */}
      <div className="product-nav__disclosure">
        <button
          ref={buttonRef}
          type="button"
          className="product-nav__summary"
          aria-expanded={open}
          aria-controls={PANEL_ID}
          onClick={() => setOpen(value => !value)}
        >
          <span>Más destinos</span>
          <span className="product-nav__chevron" aria-hidden="true">
            ▾
          </span>
        </button>

        <div className="product-nav__panel" id={PANEL_ID} ref={panelRef} hidden={!open}>
          <p className="product-nav__panel-title">Otras pantallas del producto</p>
          <div className="product-nav__groups">
            {groups.map(group => {
              const titleId = groupId(group.group);
              return (
                <div className="product-nav__group" key={group.group}>
                  <p className="product-nav__group-title" id={titleId}>
                    {group.group}
                  </p>
                  <ul className="product-nav__list" aria-labelledby={titleId}>
                    {group.entries.map(entry => {
                      const active = entry.id === route.id;
                      return (
                        <li key={entry.id}>
                          <a
                            id={`nav-${entry.id}`}
                            ref={active ? activeRef : undefined}
                            className="product-nav__item"
                            href={entry.hash}
                            aria-current={active ? 'page' : undefined}
                            onClick={event => {
                              // Modified and non-primary activations belong to the
                              // browser: they open the destination elsewhere and
                              // must leave this tab's panel exactly as the reader
                              // left it.
                              if (opensElsewhere(event)) return;
                              // A plain activation closes the panel on the way to
                              // the destination, so the screen the reader chose is
                              // never obscured. Focus moves to the trigger here,
                              // before the row is hidden: otherwise the browser
                              // would drop it to `<body>` with the closed panel.
                              buttonRef.current?.focus();
                              setOpen(false);
                            }}
                          >
                            {entry.label}
                          </a>
                        </li>
                      );
                    })}
                  </ul>
                </div>
              );
            })}
          </div>
          <p className="product-nav__note">Los accesos directos siguen visibles en la barra.</p>
        </div>
      </div>

      {/* S8.4 — the visible «ESTÁS EN …» line is gone: the shell header already
          states the route under its only `h1`. A hash route change reloads
          nothing, so the change is still announced here, in product wording, by
          a live region the stylesheet clips out of the page. It lives outside the
          panel so closing the menu cannot silence it. */}
      <p className="product-nav__announcement" role="status" aria-live="polite">
        Pantalla abierta: <strong>{route.label}</strong>
      </p>
    </nav>
  );
}
