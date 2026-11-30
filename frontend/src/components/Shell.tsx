import { useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from 'react';

import type { RouteDefinition } from '../app/routes';
import { SESSION_EXPIRED_ACTION, sessionDetailCopy } from '../app/sessionCopy';
import { resetHistoryFilters, useSelectedZoneLabel, useSessionState } from '../app/store';
import { ready, type Outcome } from '../core/api';
import { isSessionExpired, signOut, subscribeSessionExpiry } from '../core/session';
import { ProductNav } from './ProductNav';
import { Icon } from './ui';

// The application shell: the product bar above it, then one compact header, the
// update bar, the content region and the footer. Every element identifier the
// retired page exposed survives here, because the behaviour that reads them is
// ported with it.
//
// S7 removed the left column — «también me gustaría sacar la barra lateral para
// darle más espacio a las cosas» — so the workspace is the shell's only column and
// `main` gets the width the column used to take. Nothing the column carried was
// dropped with it: the brand, the territorial scope, the session state and the only
// sign-out control moved into the header as one compact utility cluster, in that
// reading order and with their ids and labels intact. S8.3 then removed the
// permanent availability card from the cluster: the probe still runs on every
// screen, but only a degraded answer is shown, so the tab order is skip link → bar
// shortcuts and disclosure → sign out → the workspace.
//
// The brand is a mark, not a link: the home destination is the first shortcut of
// the product bar directly above, and the cluster's keyboard order is what the bar
// hands over to.
//
// One thing deliberately does *not* survive: the demonstration strip is no
// longer a full-width headline above everything. The honesty statement it carried
// is still made — as a discreet, always-visible technical notice that leads to the
// data-status view, where the whole declaration lives (S15).

// S8.3 — the probe runs on every screen, but a healthy answer is not news. Only a
// degraded answer is surfaced, and it is stated in product wording: no service
// name, no status code, no internal vocabulary. `checking` only exists so the
// cluster's one control can say it is already re-checking.
interface Readiness {
  degraded: boolean;
  checking: boolean;
}

const DEGRADED_TITLE = 'Servicios';
const DEGRADED_MESSAGE =
  'El servicio no responde en este momento; los datos en pantalla pueden estar desactualizados.';
const RETRY_LABEL = 'Volver a comprobar';
const RETRYING_LABEL = 'Comprobando…';

// The last probe that actually settled, or `null` before the first one. It is
// the only fact `#update-checked` may state: a failed re-check leaves the
// previous settled answer on screen until the new one lands, so the bar never
// claims a review that did not happen and never contradicts the availability
// card (S5).
interface SettledReview {
  ok: boolean;
  at: string;
}

function nowLabel(): string {
  return new Date().toLocaleTimeString('es-CL', { hour: '2-digit', minute: '2-digit' });
}

// `#update-checked` used to be a fixed literal that contradicted the card next
// to it. It now reports only what the page knows: no settled review yet, or the
// outcome of the last one that settled — and it names no service, because the
// service is plumbing the reader never asked about (S8.3, glossary).
function updateCheckedText(lastSettled: SettledReview | null): string {
  if (lastSettled === null) return 'sin verificar todavía';
  return lastSettled.ok
    ? `por última vez a las ${lastSettled.at}`
    : `la última revisión no se completó (${lastSettled.at})`;
}

// The probe travels on its own lane. The sources view probes the same route inside
// its bounded cycle, and one shared sequence let the probe started last discard
// this shell's healthy answer — a false outage on a working service.
function probeGateway(signal?: AbortSignal): Promise<Outcome<null>> {
  return ready(signal, 'shell');
}

export function Shell({ route, children }: { route: RouteDefinition; children: ReactNode }) {
  const session = useSessionState();
  const zoneLabel = useSelectedZoneLabel();
  const signedIn = session.status === 'signed-in';
  // S5.3/S5.8 — expiry travels on its own channel, exactly like the notice `App`
  // mounts above the workspace. The chip is a short status, never the alert.
  const expired = useSyncExternalStore(subscribeSessionExpiry, isSessionExpired, isSessionExpired);
  const [readiness, setReadiness] = useState<Readiness>({ degraded: false, checking: true });
  const [lastSettled, setLastSettled] = useState<SettledReview | null>(null);
  // The content region is a focus target, never a Tab stop: `tabIndex={-1}` below
  // makes it programmatically focusable while keeping it out of the sequential
  // order, so the only way in is the skip link itself.
  const contentRef = useRef<HTMLElement>(null);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    void probeGateway(controller.signal).then((outcome) => {
      if (!active) return;
      setReadiness({ degraded: !outcome.ok, checking: false });
      setLastSettled({ ok: outcome.ok, at: nowLabel() });
    });
    return () => {
      active = false;
      controller.abort();
    };
  }, []);

  const checkReadiness = () => {
    // The cluster stays where it is while the retry is in flight: clearing it first
    // would report a recovery the probe has not answered yet.
    setReadiness(current => ({ degraded: current.degraded, checking: true }));
    void probeGateway().then((outcome) => {
      setReadiness({ degraded: !outcome.ok, checking: false });
      setLastSettled({ ok: outcome.ok, at: nowLabel() });
    });
  };

  return (
    <>
      {/* A fragment link in a hash-routed page is a trap: `#content` is not a
          declared route, so the browser's own navigation wrote it into the address
          bar and the router replaced it with the default view — the reader was
          moved to Overview and never reached the content. The link therefore keeps
          its anchor role, its name and its keyboard activation (Enter fires the
          same click) but stops the browser's navigation and moves focus itself,
          which leaves the open view's fragment where it was. */}
      <a
        className="skip-link"
        href="#content"
        onClick={event => {
          // A modified click is the browser's to handle — the shell takes over only
          // the plain activation the skip link exists for.
          if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
          event.preventDefault();
          contentRef.current?.focus();
        }}
      >
        Saltar al contenido
      </a>
      <ProductNav route={route} />
      <div className="app-shell">
        <div className="main-area">
          {/* The shell's banner. The brand, the route, the territory and the
              session tablet share one compact row so the fold belongs to the
              content; the cluster wraps instead of shrinking, and every box may
              shrink (`min-width: 0`) so a long zone name cannot widen the page. */}
          <header className="topbar">
            <div className="topbar-lead">
              <div className="brand">
                <span className="brand-mark" aria-hidden="true">
                  F
                </span>
                <span className="brand-copy">
                  <strong>FireWatch</strong>
                  <small>Prevención territorial</small>
                </span>
              </div>
              <div className="topbar-route">
                <span className="breadcrumbs">{route.group}</span>
                <h1>{route.title}</h1>
              </div>
            </div>
            <div className="topbar-utils">
              <div className="zone-chip">
                <span aria-hidden="true">⌖</span>
                <div>
                  <small>Valparaíso · Ámbito regional</small>
                  <strong id="zone-chip-name">{zoneLabel === '' ? 'Sin zona' : zoneLabel}</strong>
                </div>
              </div>
              {readiness.degraded ? (
                <section className="health-card" aria-labelledby="health-title">
                  <div className="health-head">
                    <strong id="health-title">{DEGRADED_TITLE}</strong>
                    <span className="health-dot down" aria-hidden="true" />
                  </div>
                  <p id="readiness-status" role="status" aria-live="polite">
                    {DEGRADED_MESSAGE}
                  </p>
                  <button
                    id="readiness-refresh"
                    className="status-action"
                    type="button"
                    disabled={readiness.checking}
                    onClick={checkReadiness}
                  >
                    {readiness.checking ? RETRYING_LABEL : RETRY_LABEL}
                  </button>
                </section>
              ) : null}
              <div className="session-card">
                <span className="session-mark" aria-hidden="true">
                  ●
                </span>
                <div>
                  {/* S5.3/S5.4 — the chip is a short status, not the alert: the
                      full sentence and its sign-in control belong to the notice
                      `App` mounts above the workspace. A status code is never
                      rendered here, and expiry is never hidden behind the
                      connected copy. */}
                  <strong id="session-state">
                    {expired ? 'Sesión expirada' : signedIn ? 'Sesión conectada' : 'Sin conexión'}
                  </strong>
                  <small id="session-detail">
                    {expired
                      ? SESSION_EXPIRED_ACTION
                      : signedIn
                        ? 'Permisos evaluados por el servidor'
                        : sessionDetailCopy(session)}
                  </small>
                </div>
                {/* Kept in the document exactly once and hidden while signed out, which
                    is the contract the retired page had: one control, never a duplicate. */}
                <button id="logout" type="button" hidden={!signedIn} onClick={signOut}>
                  Cerrar sesión
                </button>
              </div>
            </div>
          </header>
          <div className="update-bar">
            <Icon name="refresh" />
            <span>
              Información revisada:{' '}
              <strong id="update-checked">{updateCheckedText(lastSettled)}</strong>
            </span>
            {/* V1-D-04 (2.5.3): the link is named by the words it shows, so a speech
                user can say them; the longer explanation it used to carry as its whole
                name is now its description. */}
            <a
              className="technical-notice"
              id="data-status-notice"
              href="#sources"
              aria-describedby="data-status-notice-detail"
            >
              Entrada sintética · aviso de alcance
            </a>
            <span className="sr-only" id="data-status-notice-detail">
              El servicio entrega entrada sintética de demostración, sin calibración ni uso operativo. Ver el estado de
              datos para el detalle completo.
            </span>
          </div>
          <main id="content" ref={contentRef} tabIndex={-1}>
            {children}
          </main>
          {/* The footer is its own landmark. Inside `main` it belonged to the main
              region, so a reader navigating by landmark reached it as content and
              never as the page's footer. It stays where it looks, after the view. */}
          <footer>
            {/**
              The footer is global, so it may only say what is true whatever
              produced the level. It used to read «La API no realiza
              predicciones»: that sentence was written while the academic rule
              was the only producer, and it becomes false the moment a served
              classifier publishes a batch. The producer itself is stated next to
              the level it produced, where it can be read from the batch.
            */}
            <span>FireWatch · El nivel publicado lo produce el servicio; esta página no ejecuta acciones preventivas ni envía notificaciones.</span>
            <button id="reset-filters" type="button" onClick={resetHistoryFilters}>
              <Icon name="refresh" />
              Restablecer filtros
            </button>
          </footer>
        </div>
      </div>
    </>
  );
}
