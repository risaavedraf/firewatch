// Reader-facing renderings of two server values that used to reach the screen raw.
//
// Review of 2e02539 (2026-11-29): the commune card printed `2026-11-29T23:25:22.586477Z`
// and factor names such as `humedad_relativa`. Both are wire shapes. These helpers
// translate them for the reader and invent nothing: a value they cannot read is
// returned as the server sent it.

// The five variables the rule reads, in the reader's words. A factor outside this list
// keeps its own name with the underscores read as spaces.
const FACTOR_LABELS: Readonly<Record<string, string>> = {
  temperatura: 'Temperatura',
  humedad_relativa: 'Humedad relativa',
  viento: 'Viento',
  cobertura_vegetal: 'Cobertura vegetal',
  incendios_historicos: 'Incendios históricos',
};

export function factorLabel(name: string): string {
  const known = FACTOR_LABELS[name];
  if (known !== undefined) return known;
  const spaced = name.replace(/_+/g, ' ').trim();
  return spaced === '' ? name : spaced.charAt(0).toUpperCase() + spaced.slice(1);
}

// A server timestamp as a reader reads it: day, month, year and time to the minute,
// in the reader's own time zone. An unparseable value is shown as it came, so the page
// never turns a malformed timestamp into a plausible one.
const READER_DATE_TIME = new Intl.DateTimeFormat('es-CL', {
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
});

export function readerDateTime(value: string): string {
  const parsed = Date.parse(value);
  if (!Number.isFinite(parsed)) return value;
  return READER_DATE_TIME.format(parsed);
}

// The same timestamp for a document that must be byte-identical wherever it is
// generated (the zone PDF): a fixed day-month-year and 24-hour time in UTC, so
// neither the reader's locale nor their time zone changes the bytes.
export function documentDateTime(value: string): string {
  const parsed = Date.parse(value);
  if (!Number.isFinite(parsed)) return value;
  const date = new Date(parsed);
  const two = (part: number): string => String(part).padStart(2, '0');
  return `${two(date.getUTCDate())}-${two(date.getUTCMonth() + 1)}-${date.getUTCFullYear()} ${two(date.getUTCHours())}:${two(date.getUTCMinutes())} UTC`;
}
