// The active model version and its `synthetic` mark (`GET /v1/models`, T6), and
// the producer of a published batch's level.
//
// The service owns the registry (`risk.migrations.002_models` / `006_models_integrity`:
// `version`, `kind`, `params_hash`, `approved_at`, `metrics`, `active`, with at
// most one active row). This module reads the ONE active entry and reports the
// synthetic mark only when the payload declares it — a top-level `synthetic`
// boolean or `metrics.synthetic`. An undeclared mark is `null`, never `false`:
// the client does not invent a non-synthetic claim for a model it cannot verify.
//
// `evaluateBatchProducer` answers the other question a surface has to answer
// before it names anything: WHO produced the level it is showing. The plan lets an
// administrator activate `synthetic-provenance-rehearsal-v1`, a served classifier
// whose artifact declares `demonstration_only: true` and a serving condition that
// requires every surface presenting its output to say so where the score is
// shown. The copy that follows from that decision lives here, in one place, so the
// screen and the exported ficha cannot drift: a surface that names the rule while
// a classifier published the batch would state something false.

export interface ActiveModel {
  readonly available: boolean;
  readonly version: string;
  readonly synthetic: boolean | null;
  // The demonstration declaration the registry copies from the artifact's own
  // `metrics` (migration 022). `null` is "not declared", never `false`: a row that
  // says nothing about being a demonstration is not thereby a validated model.
  readonly demonstrationOnly: boolean | null;
  readonly validatedAgainstObservedFires: boolean | null;
  readonly label: string;
}

const UNAVAILABLE = 'El servicio no informa una versión de modelo activa.';

function record(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

// `true`/`false` are honoured; anything else (absent, null, a string) is
// "undeclared", which is not the same statement as "non-synthetic".
function syntheticMark(entry: Record<string, unknown>): boolean | null {
  if (typeof entry.synthetic === 'boolean') return entry.synthetic;
  const metrics = record(entry.metrics) ? entry.metrics : null;
  if (metrics !== null && typeof metrics.synthetic === 'boolean') return metrics.synthetic;
  return null;
}

// The declaration members travel inside `metrics` as the artifact wrote them.
function declaredFlag(entry: Record<string, unknown>, key: string): boolean | null {
  const metrics = record(entry.metrics) ? entry.metrics : null;
  if (metrics === null || typeof metrics[key] !== 'boolean') return null;
  return metrics[key] as boolean;
}

export function evaluateActiveModel(value: unknown): ActiveModel {
  if (!Array.isArray(value)) {
    return {
      available: false,
      version: '',
      synthetic: null,
      demonstrationOnly: null,
      validatedAgainstObservedFires: null,
      label: UNAVAILABLE,
    };
  }
  // A malformed entry never wins by position: only an entry that states a
  // non-empty version and `active === true` is eligible.
  const active = value.find(
    (entry): entry is Record<string, unknown> =>
      record(entry) && entry.active === true && typeof entry.version === 'string' && entry.version.trim() !== '',
  );
  if (active === undefined) {
    return {
      available: false,
      version: '',
      synthetic: null,
      demonstrationOnly: null,
      validatedAgainstObservedFires: null,
      label: UNAVAILABLE,
    };
  }
  const version = typeof active.version === 'string' ? active.version : '';
  if (version === '') {
    return {
      available: false,
      version: '',
      synthetic: null,
      demonstrationOnly: null,
      validatedAgainstObservedFires: null,
      label: UNAVAILABLE,
    };
  }
  const synthetic = syntheticMark(active);
  const label =
    synthetic === true
      ? 'La versión activa se declara sintética: no es un modelo entrenado ni aprobado para producción.'
      : synthetic === false
        ? 'La versión activa se declara no sintética según el servicio.'
        : 'La versión activa no declara si es sintética; el servicio no lo informa.';
  return {
    available: true,
    version,
    synthetic,
    demonstrationOnly: declaredFlag(active, 'demonstration_only'),
    validatedAgainstObservedFires: declaredFlag(active, 'validated_against_observed_fires'),
    label,
  };
}

// ── The producer of a level ────────────────────────────────────────────────

// The versions this product's own hand-written rule publishes. The list is
// explicit on purpose: a version outside it is NOT inferred to be a rule from a
// name pattern, and a future rule has to be added here rather than guessed.
const RULE_VERSIONS: ReadonlySet<string> = new Set(['academic-rule-v1', 'firewatch-rule-v2']);

export type ProducerKind = 'rule' | 'classifier' | 'unknown';

/**
 * Who produced a batch's level, decided from the `model_version` the batch itself
 * carries plus the declaration the registry serves for that same version.
 *
 * `rule`        the batch names one of this repository's rule versions;
 * `classifier`  it names any other version, so a served classifier produced it;
 * `unknown`     it names no version at all, and the surface states neither.
 */
export interface BatchProducer {
  readonly kind: ProducerKind;
  /** The version the batch carries; `''` when it carries none. */
  readonly version: string;
  /** `metrics.demonstration_only` of THIS version's active row, when declared. */
  readonly demonstrationOnly: boolean | null;
  /** `metrics.validated_against_observed_fires` of the same row, when declared. */
  readonly validatedAgainstObservedFires: boolean | null;
  /**
   * Whether the registry actually declared anything for this version. The active
   * row describes the version the registry would serve NEXT; when it is not the
   * version that produced this batch, its declaration is not about this batch.
   */
  readonly declared: boolean;
}

export function evaluateBatchProducer(modelVersion: unknown, active: ActiveModel | null): BatchProducer {
  const version = typeof modelVersion === 'string' ? modelVersion.trim() : '';
  if (version === '') {
    return {
      kind: 'unknown',
      version: '',
      demonstrationOnly: null,
      validatedAgainstObservedFires: null,
      declared: false,
    };
  }
  if (RULE_VERSIONS.has(version)) {
    return {
      kind: 'rule',
      version,
      demonstrationOnly: null,
      validatedAgainstObservedFires: null,
      declared: false,
    };
  }
  // The declaration is copied from the artifact into the row's own `metrics`, so
  // it describes exactly one version. A registry whose active row is another
  // version carries no declaration for this batch's producer.
  const declared = active !== null && active.available && active.version === version;
  return {
    kind: 'classifier',
    version,
    demonstrationOnly: declared ? active.demonstrationOnly : null,
    validatedAgainstObservedFires: declared ? active.validatedAgainstObservedFires : null,
    declared,
  };
}

// ── The copy every surface derives from that decision ──────────────────────
//
// One implementation, used by the card, the executive panel and the exported
// ficha: three surfaces describing one batch cannot disagree about who made it.

/** Who produced the level, as a standalone sentence. */
export function producerOriginSentence(producer: BatchProducer): string {
  switch (producer.kind) {
    case 'rule':
      return 'Clasificación por regla propia no oficial.';
    case 'classifier':
      return `Clasificación producida por el clasificador servido \`${producer.version}\`, no por una regla.`;
    default:
      return 'El lote no informa qué versión lo clasificó, así que esta ficha no atribuye la clasificación a una regla ni a un modelo.';
  }
}

/**
 * The producer's own declared condition, stated where the score is shown. Empty
 * for a rule: a rule has no demonstration declaration to carry.
 */
export function producerDeclaration(producer: BatchProducer): string {
  switch (producer.kind) {
    case 'unknown':
      return 'El lote no informa qué versión lo clasificó: esta ficha no atribuye el nivel a una regla ni a un modelo.';
    case 'rule':
      return '';
    default: {
      const head = `la versión \`${producer.version}\` es un clasificador servido, no una regla`;
      if (producer.demonstrationOnly === true) {
        const validated =
          producer.validatedAgainstObservedFires === false
            ? ' El registro declara además que no ha sido validada contra incendios observados.'
            : '';
        return `Demostración declarada: ${head}, y el registro la declara solo para demostración. Se ajustó sobre un panel inventado a partir de una semilla y ninguno de sus números se ha contrastado con un incendio observado: el nivel ensaya la cadena de cálculo y no es una estimación de riesgo observado.${validated}`;
      }
      if (producer.demonstrationOnly === false) {
        const validated =
          producer.validatedAgainstObservedFires === true
            ? ' y que sí ha sido validada contra incendios observados.'
            : producer.validatedAgainstObservedFires === false
              ? ' y que no ha sido validada contra incendios observados.'
              : ' y no declara si fue validada contra incendios observados.';
        return `${head}; el registro declara que no es una demostración${validated}`;
      }
      return `${head}, y el registro no declara si es una demostración ni si se contrastó con incendios observados: esta ficha no lo supone validado.`;
    }
  }
}

/** The heading and note of the block that carries the producer's own rationale. */
export interface ProducerRationaleCopy {
  /** The heading over the justification, on screen and in the ficha. */
  readonly heading: string;
  /** The lead of the note above the per-variable rows. */
  readonly noteTitle: string;
  readonly note: string;
}

export function producerRationaleCopy(producer: BatchProducer): ProducerRationaleCopy {
  switch (producer.kind) {
    case 'rule':
      return {
        heading: 'Cómo lo calculó la regla',
        noteTitle: 'Cómo lo calculó la regla',
        note: 'La contribución de cada variable es aritmética de la regla sobre el lote publicado: no es una causa del incendio ni un pronóstico.',
      };
    case 'classifier':
      // The service's own rationale already says the model reports no
      // per-variable contribution, so the arithmetic is not presented as its
      // explanation.
      return {
        heading: 'Justificación que informa el clasificador',
        noteTitle: 'Factores registrados, no contribuciones del modelo',
        note: `El clasificador \`${producer.version}\` no informa una contribución por variable: estas cifras son las entradas que el lote registró, no su explicación del nivel ni un pronóstico.`,
      };
    default:
      return {
        heading: 'Justificación que informa el lote',
        noteTitle: 'Factores registrados en el lote',
        note: 'El lote no informa qué versión lo clasificó, así que estas cifras no se presentan como el cálculo de una regla ni de un modelo; no son una causa del incendio ni un pronóstico.',
      };
  }
}
