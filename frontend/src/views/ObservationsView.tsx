import { useEffect, useRef, useState, type FormEvent } from 'react';

import { idleCopy, sessionExpiredCopy } from '../app/sessionCopy';
import { useSessionState } from '../app/store';
import { FieldStateCard } from '../components/field-work/FieldStateCard';
import { PanelHeading } from '../components/ui';
import { createObservation, observationZones, observations, type Failure, type Outcome } from '../core/api';
import { getSessionSnapshot, subscribeSession } from '../core/session';
import { declaresTacticalRole } from '../domain';
import {
  OBSERVATION_TYPES,
  type Observation,
  type ObservationType,
  type ObservationZone,
} from '../types/api';
import { ObservationAdoption } from './ObservationAdoption';
import '../styles/field-workspace.css';
import '../styles/observations.css';

// S2/S3 — field observations (PM-09), built against the frozen seam in
// `odd/tasks/pm-09-incidents.md` (L5).
//
// Four properties travel with this code:
//   1. the zone picker is the REAL catalogue (`/zones`), including zones without
//      map geometry, and the page never contributes a sector of its own;
//   2. the type is the closed catalogue of S2; the labels are the Spanish words
//      of S3 and the server rejects any value outside it;
//   3. the author is server-authored: `created_by` is the verified token `sub`
//      and the creation body carries only zone, type, date and description;
//   4. the filter is a server read (`?type=`) and a saved record is re-read from
//      the service — the page never stitches a local row into the list.

const LIST_ACTION = 'consultar las observaciones de campo';
const CREATE_ACTION = 'guardar la observación';
const ZONES_ACTION = 'consultar el catálogo de zonas';

const OBSERVATION_TYPE_LABELS: Record<ObservationType, string> = {
  vegetacion_seca: 'Vegetación seca',
  microbasural: 'Microbasural',
  quema: 'Quema',
  acceso_bloqueado: 'Acceso bloqueado',
  otro: 'Otro',
};

function observationTypeLabel(type: string): string {
  return OBSERVATION_TYPES.includes(type as ObservationType)
    ? OBSERVATION_TYPE_LABELS[type as ObservationType]
    : type;
}

function nonempty(value: unknown): value is string {
  return typeof value === 'string' && value.trim() !== '';
}

// A zone's own label: the catalogue name plus its province, or the service code
// when the catalogue states no province. Nothing is filled in from another zone.
function zoneOptionLabel(zone: ObservationZone): string {
  return `${zone.name} · ${nonempty(zone.province) ? zone.province : zone.code}`;
}

function zoneLabel(entry: Observation): string {
  return nonempty(entry.zone_name) ? `${entry.zone_name} · ${entry.zone_id}` : entry.zone_id;
}

// One builder for every refusal, so the list, the zones read and the creation all
// name the HTTP status, the server `code` and the `request_id` when they have one.
function failureMessage(failure: Failure, action: string): string {
  const status = failure.status !== undefined ? `HTTP ${failure.status}` : 'sin conexión';
  const code = nonempty(failure.reason) && failure.reason !== `http_${failure.status}` ? ` · ${failure.reason}` : '';
  const request = failure.requestId !== undefined ? ` · request_id ${failure.requestId}` : '';
  const detail = `${status}${code}${request}`;
  switch (failure.reason) {
    case 'invalid_observation_request':
      return `La API rechazó la observación (${detail}); revisa la zona, el tipo, la fecha y la descripción (máximo 240 caracteres).`;
    case 'invalid_query':
      return `La API rechazó el filtro (${detail}); el tipo debe ser un valor del catálogo cerrado.`;
    case 'zone_not_found':
      return `La zona elegida no existe en el catálogo del servicio (${detail}).`;
    case 'storage_unavailable':
      return `El almacenamiento de prevención no está disponible (${detail}).`;
    default:
      break;
  }
  if (failure.kind === 'forbidden') {
    return `No tienes permiso para ${action}. El servidor decide los permisos; solicita acceso a un administrador.${failure.requestId !== undefined ? ` Referencia: ${failure.requestId}.` : ''}`;
  }
  if (failure.kind === 'unauthorized') {
    // S5.4 — the expired flow states the outcome, never the internal refusal.
    return sessionExpiredCopy();
  }
  if (failure.kind === 'missing') {
    return `La API no encontró el recurso consultado (${detail}).`;
  }
  if (failure.kind === 'malformed') {
    return `La API no devolvió una respuesta utilizable (${detail}); no se muestran valores parciales ni inventados.`;
  }
  return `No se pudo ${action} (${detail}).`;
}

type Phase = 'unconsulted' | 'loading' | 'read' | 'denied' | 'unavailable';

interface ListState {
  phase: Phase;
  badge: string;
  message: string;
  observations: readonly Observation[];
}

interface ZonesState {
  phase: Phase;
  message: string;
  zones: readonly ObservationZone[];
}

const IDLE_LIST: ListState = {
  phase: 'unconsulted',
  badge: 'SIN CONSULTAR',
  // Kept in step with `idleCopy`: the render path asks the shared module for the
  // sentence, so this copy never reaches the page, but a stale duplicate of a user
  // string is how the old wording comes back (S10.1).
  message: 'Inicia sesión para consultar las observaciones de campo.',
  observations: [],
};

const IDLE_ZONES: ZonesState = {
  phase: 'unconsulted',
  message: 'El catálogo de zonas se consulta con una sesión conectada.',
  zones: [],
};

const LOADING_LIST: ListState = {
  phase: 'loading',
  badge: 'CONSULTANDO',
  message: 'Consultando las observaciones registradas…',
  observations: [],
};

const LOADING_ZONES: ZonesState = {
  phase: 'loading',
  message: 'Consultando el catálogo de zonas del servicio…',
  zones: [],
};

function listFromOutcome(outcome: Outcome<Observation[]>, filterType: string): ListState {
  if (outcome.ok) {
    if (outcome.data.length === 0) {
      return {
        phase: 'read',
        badge: 'LEÍDO',
        message:
          filterType === ''
            ? 'El servicio todavía no registra observaciones de campo.'
            : `El servicio no devolvió observaciones del tipo «${observationTypeLabel(filterType)}» para el filtro elegido.`,
        observations: [],
      };
    }
    const filter = filterType === '' ? '' : ` con el filtro «${observationTypeLabel(filterType)}»`;
    return {
      phase: 'read',
      badge: 'LEÍDO',
      message: `Observaciones registradas en el servicio (${outcome.data.length})${filter}.`,
      observations: outcome.data,
    };
  }
  const { failure } = outcome;
  if (failure.kind === 'forbidden') {
    return { phase: 'denied', badge: 'SIN PERMISO', message: failureMessage(failure, LIST_ACTION), observations: [] };
  }
  return { phase: 'unavailable', badge: 'NO DISPONIBLE', message: failureMessage(failure, LIST_ACTION), observations: [] };
}

function zonesFromOutcome(outcome: Outcome<ObservationZone[]>): ZonesState {
  if (outcome.ok) {
    if (outcome.data.length === 0) {
      return {
        phase: 'read',
        message: 'El catálogo del servicio no devolvió zonas: no se puede registrar una observación todavía.',
        zones: [],
      };
    }
    return {
      phase: 'read',
      message: `Catálogo del servicio: ${outcome.data.length} ${outcome.data.length === 1 ? 'zona disponible' : 'zonas disponibles'}.`,
      zones: outcome.data,
    };
  }
  return {
    phase: outcome.failure.kind === 'forbidden' ? 'denied' : 'unavailable',
    message: failureMessage(outcome.failure, ZONES_ACTION),
    zones: [],
  };
}

interface FormState {
  zoneId: string;
  type: string;
  observedOn: string;
  description: string;
}

const EMPTY_FORM: FormState = { zoneId: '', type: '', observedOn: '', description: '' };

export function ObservationsView() {
  const session = useSessionState();
  const signedIn = session.status === 'signed-in';
  // The role is a token FACT, read without verifying the signature. It only
  // decides which affordances this page shows; the server decides the action.
  //
  // PM-15 (D-C): registering and adopting an observation is the TACTICAL half of
  // the ratified matrix — «evalúa y gestiona acciones, sin admin» — so an analista
  // operates it and a viewer reads. Nothing on this page decides the final
  // evidence review, which stays admin alone and is not offered here.
  const tactical = signedIn && declaresTacticalRole(session.roles);

  const [list, setList] = useState<ListState | null>(null);
  const [zones, setZones] = useState<ZonesState | null>(null);
  const [form, setForm] = useState<FormState>(EMPTY_FORM);
  const [filterType, setFilterType] = useState('');
  const [revision, setRevision] = useState(0);
  const [zonesRevision, setZonesRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  // PM-10 keeps one confirmation open at a time: it belongs to one observation,
  // and the action list is read only when a person opens it.
  const [adoptingId, setAdoptingId] = useState('');
  const [linkNotice, setLinkNotice] = useState('');
  // The disclosure control of the row whose confirmation is open. Closing the
  // panel returns focus to it instead of dropping focus on the document body.
  const adoptTriggerRef = useRef<HTMLButtonElement | null>(null);
  const adoptedLinkRef = useRef<HTMLDivElement | null>(null);
  const filterRef = useRef<HTMLSelectElement | null>(null);

  // The zone catalogue is re-read on every connection and after a retry. A failed
  // read empties it instead of leaving a stale catalogue selectable.
  useEffect(() => {
    if (!signedIn) return undefined;
    const controller = new AbortController();
    let active = true;
    void (async () => {
      const outcome = await observationZones(controller.signal);
      if (!active) return;
      setZones(zonesFromOutcome(outcome));
    })();
    return () => {
      active = false;
      controller.abort();
    };
  }, [signedIn, zonesRevision]);

  // The list, re-read on every session, filter and revision change. A refused
  // token closes the session from inside the transport, so the refusal is
  // captured even though this effect's cleanup has already fenced the answer.
  useEffect(() => {
    if (!signedIn) return undefined;
    const controller = new AbortController();
    let active = true;
    void (async () => {
      const outcome = await observations(filterType === '' ? {} : { type: filterType }, controller.signal);
      if (!active) {
        if (!outcome.ok && outcome.failure.kind === 'unauthorized') {
          setNotice(failureMessage(outcome.failure, LIST_ACTION));
        }
        return;
      }
      setList(listFromOutcome(outcome, filterType));
    })();
    return () => {
      active = false;
      controller.abort();
    };
  }, [signedIn, revision, filterType]);

  // Closing the session empties the private state. A refused token keeps the
  // notice — it carries the request id — while an ordinary logout clears it.
  useEffect(
    () =>
      subscribeSession(() => {
        if (getSessionSnapshot().status === 'signed-in') return;
        const reason = getSessionSnapshot().reason;
        setList(null);
        setZones(null);
        setForm(EMPTY_FORM);
        setFilterType('');
        setBusy(false);
        setAdoptingId('');
        setLinkNotice('');
        if (reason !== 'rejected') setNotice('');
      }),
    [],
  );

  // Loading is DERIVED from the absence of a settled snapshot, exactly like
  // `SourcesView`: no effect sets it synchronously, and no stale answer is painted
  // as the current one.
  const settledList: ListState = list ?? LOADING_LIST;
  const settledZones: ZonesState = zones ?? LOADING_ZONES;
  const listState: ListState = signedIn ? settledList : IDLE_LIST;
  const zonesState: ZonesState = signedIn ? settledZones : IDLE_ZONES;

  function selectFilter(value: string): void {
    if (value === filterType) return;
    // The rows of the previous filter are not the answer to the new one, so the
    // list returns to its loading state until the server answers.
    setList(null);
    // An open confirmation belongs to a row of the list that is being replaced:
    // keeping it would reopen it, and re-read the action list, for a row the
    // person never opened.
    setAdoptingId('');
    setFilterType(value);
  }

  function clearFilter(): void {
    selectFilter('');
  }

  function toggleAdoption(id: string): void {
    setAdoptingId(current => (current === id ? '' : id));
  }

  function closeAdoption(showStoredLink = false): void {
    // After success the refreshed row replaces the opener. If it has not yet
    // arrived, use the stable filter rather than focusing a disappearing button.
    const destination = showStoredLink ? adoptedLinkRef.current : adoptTriggerRef.current;
    (destination ?? filterRef.current)?.focus();
    setAdoptingId('');
  }

  // The stored link is what the SERVICE returned, so the list is re-read instead
  // of being patched locally. The notice states the effect and who was not
  // assigned, because neither is visible in an identifier.
  function handleLinked(linked: Observation): void {
    setLinkNotice(
      `Vínculo registrado: la observación ${linked.id} quedó asociada al trabajo preventivo ${linked.adopted_action_id}. La lista se vuelve a leer desde el servicio; no se asignó a ninguna persona.`,
    );
    setRevision(value => value + 1);
  }

  function retryZones(): void {
    setZones(null);
    setZonesRevision(value => value + 1);
  }

  function submit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    if (!signedIn || !tactical || busy) return;
    const description = form.description.trim();
    if (form.zoneId === '' || form.type === '' || form.observedOn === '' || description === '') {
      setNotice('Completa zona, tipo, fecha y descripción antes de guardar la observación.');
      return;
    }
    setBusy(true);
    setNotice('');
    void (async () => {
      const outcome = await createObservation({
        zoneId: form.zoneId,
        type: form.type,
        observedOn: form.observedOn,
        description,
      });
      setBusy(false);
      if (!outcome.ok) {
        // Every entered value stays in place: a refusal is not a reason to make
        // the operator retype the record.
        setNotice(failureMessage(outcome.failure, CREATE_ACTION));
        return;
      }
      setForm(previous => ({ ...EMPTY_FORM, zoneId: previous.zoneId }));
      setNotice(`Observación guardada (${outcome.data.id}) en ${zoneLabel(outcome.data)}; la lista se vuelve a leer desde el servicio.`);
      setRevision(value => value + 1);
    })();
  }

  const zonesReady = zonesState.phase === 'read' && zonesState.zones.length > 0;
  // A completed read with no row and a read that failed are different states, and
  // board 11 draws them differently. The refused read gets the designed card; the
  // empty one keeps its own card below, which is where the filter reset lives.
  const listRefused = listState.phase === 'denied' || listState.phase === 'unavailable';
  const fieldDisabled = !tactical || busy;
  const submitDisabled = !tactical || busy || !zonesReady;
  const badge = signedIn ? listState.badge : 'SIN CONSULTAR';
  const countLabel =
    listState.phase === 'read'
      ? `${listState.observations.length} ${listState.observations.length === 1 ? 'observación' : 'observaciones'}`
      : listState.badge;
  // A refused token closes the session, so the list falls back to its idle state;
  // the captured refusal is shown instead, because it carries the request id.
  const statusText =
    listState.phase === 'unconsulted' && notice !== '' ? notice : listState.phase === 'unconsulted' ? idleCopy(session, LIST_ACTION) : listState.message;
  const roleNote = !signedIn
    ? 'Conecta una sesión para registrar observaciones: la página no concede permisos.'
    : tactical
      ? 'Tu cuenta tiene el rol analista o admin, así que esta página ofrece el registro y la adopción de observaciones, que son operación táctica. Esta página lee tu rol sin verificarlo: el servidor, que sí lo verifica, registra cada observación a nombre de tu cuenta y decide cada permiso; su respuesta se muestra tal cual.'
      : session.roles === null
        ? 'Tu cuenta no tiene un rol asignado, así que el registro queda deshabilitado. Puedes leer las observaciones; el servidor sigue siendo la única autoridad y su negativa se mostraría tal cual.'
        : 'Tu cuenta tiene el rol viewer, así que esta página queda en modo lectura: registrar y adoptar observaciones requiere el rol analista o admin. La página no concede permisos; el servidor decide cada uno y su negativa se mostraría tal cual.';

  return (
    <section className="view" id="observations" data-view="observations" aria-labelledby="observations-title">
      <div className="intro-row">
        <div>
          <p className="eyebrow">PREVENCIÓN · TERRENO</p>
          <h2 id="observations-title">Observaciones de campo</h2>
        </div>
        <span className="neutral-tag" id="observations-badge">
          {badge}
        </span>
      </div>
      <p className="subheading" id="observations-lede">
        Una observación exige zona, tipo, fecha y descripción. El tipo sale de un catálogo cerrado, la zona del
        catálogo real del servicio y el autor es tu cuenta: lo registra el servidor, no un campo de este formulario.
      </p>
      <p
        id="observations-status"
        className={listState.phase === 'read' ? 'status-copy risk-good' : 'status-copy'}
        role="status"
        aria-live="polite"
      >
        {statusText}
      </p>

      <div className="observations-layout">
        <article className="panel observations-panel" aria-labelledby="observation-form-title">
          <PanelHeading eyebrow="REGISTRO DE CAMPO" title="Nueva observación" titleId="observation-form-title" />
          <p className="panel-note" id="observation-role-note">
            {roleNote}
          </p>
          <p className="panel-note" id="observation-zones-status" role="status" aria-live="polite">
            {zonesState.message}
          </p>
          {zonesState.phase === 'unavailable' ? (
            <button
              id="observation-zones-retry"
              className="secondary-button"
              type="button"
              onClick={retryZones}
            >
              Reintentar catálogo de zonas
            </button>
          ) : null}

          <form id="observation-form" className="observations-form" onSubmit={submit}>
            <div className="field">
              <label htmlFor="observation-zone">Zona o sector</label>
              <select
                id="observation-zone"
                required
                value={form.zoneId}
                disabled={fieldDisabled || !zonesReady}
                aria-describedby="observation-zone-note"
                onChange={event => setForm(previous => ({ ...previous, zoneId: event.target.value }))}
              >
                <option value="">Selecciona una zona del catálogo</option>
                {zonesState.zones.map(zone => (
                  <option key={zone.code} value={zone.code}>
                    {zoneOptionLabel(zone)}
                  </option>
                ))}
              </select>
              <p className="field-note" id="observation-zone-note">
                En producción, la zona la fija el catálogo del servicio; las zonas sin geometría de mapa también se
                pueden registrar.
              </p>
            </div>

            <div className="field">
              <label htmlFor="observation-type">Tipo de observación</label>
              <select
                id="observation-type"
                required
                value={form.type}
                disabled={fieldDisabled}
                aria-describedby="observation-type-note"
                onChange={event => setForm(previous => ({ ...previous, type: event.target.value }))}
              >
                <option value="">Selecciona un tipo del catálogo</option>
                {OBSERVATION_TYPES.map(type => (
                  <option key={type} value={type}>
                    {OBSERVATION_TYPE_LABELS[type]}
                  </option>
                ))}
              </select>
              <p className="field-note" id="observation-type-note">
                Catálogo cerrado de tipos de observación. Un valor fuera de esta lista lo rechaza el servidor; no hay campo libre de
                tipo.
              </p>
            </div>

            <div className="field">
              <label htmlFor="observation-date">Fecha de la observación</label>
              <input
                id="observation-date"
                type="date"
                required
                value={form.observedOn}
                disabled={fieldDisabled}
                aria-describedby="observation-date-note"
                onChange={event => setForm(previous => ({ ...previous, observedOn: event.target.value }))}
              />
              <p className="field-note" id="observation-date-note">
                La fecha la elige la persona que registra; la página no impone un rango fijo.
              </p>
            </div>

            <div className="field">
              <label htmlFor="observation-description">Descripción</label>
              <textarea
                id="observation-description"
                rows={3}
                maxLength={240}
                required
                value={form.description}
                disabled={fieldDisabled}
                aria-describedby="observation-description-hint observation-description-count"
                onChange={event => setForm(previous => ({ ...previous, description: event.target.value }))}
              />
              <p className="field-meta" id="observation-description-hint">
                <span>Qué se vio y dónde, sin conclusiones sobre el riesgo.</span>
                <span id="observation-description-count">{`${form.description.length} / 240`}</span>
              </p>
            </div>

            <div className="author-note" id="observation-author-note">
              <p>
                <strong>AUTOR</strong> Lo registra el servidor a partir de tu cuenta; esta página no lo envía. La
                observación queda atribuida a tu sesión, no a un nombre escrito aquí.
              </p>
            </div>

            <div className="form-actions">
              <button id="observation-submit" className="primary-button" type="submit" disabled={submitDisabled}>
                {busy ? 'Guardando…' : 'Guardar observación'}
              </button>
              <p className="panel-note">
                El servicio valida la zona, el tipo, la fecha y la descripción antes de guardar. Un rechazo conserva lo
                escrito.
              </p>
            </div>

            <p id="observation-feedback" className="status-copy" role="status" aria-live="polite">
              {notice}
            </p>
          </form>
        </article>

        <article className="panel observations-list-panel" aria-labelledby="observation-list-title">
          <PanelHeading
            eyebrow="LISTADO"
            title="Observaciones registradas"
            titleId="observation-list-title"
            badge={
              <span className="count-badge" id="observation-count">
                {countLabel}
              </span>
            }
          />

          <div className="observations-toolbar">
            <div className="field">
              <label htmlFor="observation-filter">Filtrar por tipo</label>
              <select
                id="observation-filter"
                ref={filterRef}
                value={filterType}
                disabled={!signedIn}
                onChange={event => selectFilter(event.target.value)}
              >
                <option value="">Todos los tipos</option>
                {OBSERVATION_TYPES.map(type => (
                  <option key={type} value={type}>
                    {OBSERVATION_TYPE_LABELS[type]}
                  </option>
                ))}
              </select>
            </div>
            <button
              id="observation-filter-reset"
              className="secondary-button"
              type="button"
              disabled={!signedIn || filterType === ''}
              onClick={clearFilter}
            >
              Quitar filtro
            </button>
          </div>

          <p className="panel-note" id="observation-list-note">
            La lista son las observaciones registradas en el servicio, más reciente primero. El filtro es una
            consulta al servicio, no un filtro local, y la atribución de cada fila es la que guardó el servidor. La
            asociación con un trabajo preventivo la registra el rol analista o admin y el servicio la devuelve en cada lectura.
          </p>

          <p id="observation-adoption-status" className="status-copy" role="status" aria-live="polite">
            {linkNotice}
          </p>

          {listRefused ? (
            <FieldStateCard
              id="observation-list-state"
              tone="error"
              eyebrow={listState.phase === 'denied' ? 'SIN PERMISO' : 'NO DISPONIBLE'}
              title={
                listState.phase === 'denied'
                  ? 'El servidor denegó la lectura de las observaciones.'
                  : 'La lista de observaciones no está disponible.'
              }
            >
              <p>
                El detalle técnico queda en la línea de estado de arriba, con el estado HTTP y el request_id cuando el
                servidor lo envía. La lista no se rellena con filas locales: el registro y los filtros siguen
                disponibles cuando el servicio responda.
              </p>
            </FieldStateCard>
          ) : null}

          <ul
            className="observation-list"
            id="observation-rows"
            aria-label="Observaciones registradas, más reciente primero"
            aria-busy={listState.phase === 'loading'}
          >
            {listState.observations.map(entry => (
              <li key={entry.id} className="observation-item" data-observation-id={entry.id}>
                <div className="observation-item-head">
                  <span className="observation-type">{observationTypeLabel(entry.type)}</span>
                  <span className="observation-date">{entry.observed_on}</span>
                </div>
                <p className="observation-zone">
                  <strong>{zoneLabel(entry)}</strong>
                </p>
                <p className="observation-description">{entry.description}</p>
                <p className="observation-meta">
                  Registrada por {entry.created_by} · {entry.created_at}
                </p>
                {entry.adopted_action_id != null ? (
                  // PM-10 / S4: the association is read from the service on every
                  // list read. It is historical, so it stays visible for every
                  // reader — including a viewer, and including the case where the
                  // adopted action is cancelled later.
                  <div
                    className="observation-adoption-link"
                    id={`observation-adopted-${entry.id}`}
                    ref={adoptingId === entry.id ? adoptedLinkRef : undefined}
                    tabIndex={-1}
                  >
                    <p>
                      <strong>Trabajo preventivo adoptado</strong>{' '}
                      <code>{entry.adopted_action_id}</code>
                    </p>
                    <p className="observation-adoption-link-note">
                      Identificador devuelto por el servicio. Es un registro histórico: sigue visible aunque el trabajo
                      se cancele después. No asigna a ninguna persona ni cambia el estado del trabajo.
                    </p>
                  </div>
                ) : tactical ? (
                  <button
                    id={`observation-adopt-${entry.id}`}
                    ref={adoptingId === entry.id ? adoptTriggerRef : undefined}
                    className="button-text observation-adopt"
                    type="button"
                    aria-expanded={adoptingId === entry.id}
                    onClick={() => toggleAdoption(entry.id)}
                  >
                    {adoptingId === entry.id ? 'Cerrar confirmación' : 'Confirmar que el trabajo se necesita'}
                  </button>
                ) : null}
                {adoptingId === entry.id ? (
                  <ObservationAdoption
                    observation={entry}
                    canConfirm={tactical}
                    onCancel={closeAdoption}
                    onLinked={handleLinked}
                  />
                ) : null}
              </li>
            ))}
          </ul>

          {listState.phase === 'read' && listState.observations.length === 0 ? (
            <div className="empty-state" id="observation-empty">
              {filterType === '' ? (
                <>
                  <p>
                    <strong>El servicio todavía no registra observaciones de campo.</strong>
                  </p>
                  <p className="panel-note">
                    Cuando se guarde una, aparecerá aquí leída del servicio, no de un borrador local.
                  </p>
                </>
              ) : (
                <>
                  <p>
                    <strong>No hay observaciones registradas de ese tipo.</strong>
                  </p>
                  <p className="panel-note">
                    El filtro no se borró. Quítalo para volver a las observaciones del servicio.
                  </p>
                  <button id="observation-empty-reset" className="secondary-button" type="button" onClick={clearFilter}>
                    Quitar el filtro
                  </button>
                </>
              )}
            </div>
          ) : null}
        </article>
      </div>
    </section>
  );
}
