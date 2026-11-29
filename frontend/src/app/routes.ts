import type { IconName } from '../components/ui';

// The twelve views of the application, in navigation order. `#sources` carries the
// provenance and pipeline detail and `#jobs` the asynchronous processing, which is
// the grouping the user chose (D1). `#notifications` is PM-08's own route: the
// persisted PM-07 alerts are a destination, not a panel hidden inside another view.
// `#observations` is the PM-09 field-observation page, reachable by every role: the
// server decides reads and writes, and the page renders its answer. PM-11 adds
// `#infrastructure` as its own demo view rather than folding it into territorio.
// `#compare` is PM-05's comparator: its own route because a comparison of two or
// three zones is a different question from one zone's detail, not a panel of it.
// PM-03 adds `#simulator` as its own destination: the counterfactual recalculation
// is a page the operator opens, not a control hidden inside the territory panel,
// and it belongs to Prevención because it explains the rule that produced a zone's
// level. T4 adds `#executive`: PM-01's server summary answers the whole catalogue at
// once, so it is a reading of its own — the canvas carries it as the bar's fourth
// shortcut — and the overview keeps the same section for the zone it describes.
//
// T5 retired the three pages that documented the inside of the system instead of the
// product: the "not implemented yet" inventory (`#pending`, whose declared set was
// empty), the services board (`#status`) and the session plus permissions matrix
// (`#session`). None of them is a route any more, so a saved link to one of them
// falls through `routeFromHash` below to the default view instead of opening a page
// whose subject was the system talking about itself. What was useful in the matrix,
// what a person may do, now travels as product copy in the entrance's account
// section; the internal grouping of the old page (D1/D2) retired with it.
export type ViewId =
  | 'overview'
  | 'executive'
  | 'infrastructure'
  | 'history'
  | 'compare'
  | 'actions'
  | 'observations'
  | 'simulator'
  | 'sources'
  | 'jobs'
  | 'notifications'
  | 'audit';

export interface RouteDefinition {
  id: ViewId;
  hash: `#${ViewId}`;
  label: string;
  group: string;
  icon: IconName;
  // Breadcrumb and document-title copy, kept beside the route so a view cannot
  // disagree with the place the navigation says it is.
  title: string;
}

export const routes: readonly RouteDefinition[] = [
  { id: 'overview', hash: '#overview', label: 'Territorio', group: 'Prevención', icon: 'territory', title: 'Estado de la zona' },
  { id: 'executive', hash: '#executive', label: 'Panel ejecutivo', group: 'Prevención', icon: 'attention', title: 'Panel ejecutivo' },
  { id: 'infrastructure', hash: '#infrastructure', label: 'Infraestructura', group: 'Prevención', icon: 'zones', title: 'Infraestructura prioritaria' },
  { id: 'history', hash: '#history', label: 'Historial de lotes', group: 'Prevención', icon: 'history', title: 'Historial de lotes' },
  { id: 'compare', hash: '#compare', label: 'Comparador', group: 'Prevención', icon: 'zones', title: 'Comparador de zonas' },
  { id: 'actions', hash: '#actions', label: 'Acciones preventivas', group: 'Prevención', icon: 'actions', title: 'Acciones preventivas' },
  {
    id: 'observations',
    hash: '#observations',
    label: 'Observaciones de campo',
    group: 'Prevención',
    icon: 'zones',
    title: 'Observaciones de campo',
  },
  {
    id: 'simulator',
    hash: '#simulator',
    label: 'Simulador',
    group: 'Prevención',
    icon: 'refresh',
    title: 'Simulador contrafactual',
  },
  { id: 'sources', hash: '#sources', label: 'Fuentes y servicios', group: 'Información', icon: 'sources', title: 'Fuentes y servicios' },
  { id: 'jobs', hash: '#jobs', label: 'Procesamiento', group: 'Información', icon: 'jobs', title: 'Procesamiento asíncrono' },
  { id: 'notifications', hash: '#notifications', label: 'Alertas del territorio', group: 'Coordinación', icon: 'attention', title: 'Alertas del territorio' },
  { id: 'audit', hash: '#audit', label: 'Registro de actividad', group: 'Coordinación', icon: 'audit', title: 'Registro de actividad' },
];

export const defaultRoute: RouteDefinition = routes[0];
export const navigationGroups: readonly string[] = [...new Set(routes.map(route => route.group))];

// Routing is hash-based on purpose. The served page is one document and the
// server deliberately has no SPA fallback, so a hash keeps every view linkable
// and reloadable without inventing a server rewrite rule; it also keeps the
// identity provider's redirect URI valid for whichever view is open.
export function routeFromHash(hash: string): RouteDefinition {
  return routes.find(route => route.hash === hash) ?? defaultRoute;
}
