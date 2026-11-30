// PM-14 — which claims the exported ficha makes about the producer of its level.
//
// `zone-pdf.test.ts` owns the document itself: the header, the xref table, the
// vector map and the reproducible bytes. This suite owns ONE question: the ficha
// carries the screen's claims into a file that leaves the browser, so it must make
// the same producer decision the screen makes — the batch's `model_version` plus
// the declaration the registry serves for that version — and it must never name a
// rule when something else produced the level.
//
// The reader is deliberately small: the content streams are uncompressed, so the
// text a viewer shows is the `(…) Tj` literals in document order, decoded through
// `WinAnsiEncoding`. Layout is not asserted here.

import { expect, test } from 'vitest';

import { evaluateActiveModel } from '../../src/domain/model';
import { generateZonePdf } from '../../src/domain/zonePdf';
import type { RiskBatch } from '../../src/types/api';

const REHEARSAL = 'synthetic-provenance-rehearsal-v1';

// The rationale the risk service writes over a served model: it already states
// that the model reports no per-variable contribution, so the ficha cannot put
// that sentence under a heading that calls the arithmetic the rule's own.
const MODEL_RATIONALE =
  'El servicio de inferencia (artefacto "synthetic-provenance-rehearsal-v1") respondió probabilidad 0.4213 y el artefacto la clasifica como "alto". El modelo no reporta contribución por variable: los factores registran las entradas enviadas, con contribución 0.';

// One char per byte: the content stream and the xref table are built as Latin-1
// text, so the raw document can be read as text without inflating anything.
function latin1(bytes: Uint8Array): string {
  let text = '';
  const chunk = 8192;
  for (let index = 0; index < bytes.length; index += chunk) {
    text += String.fromCharCode(...bytes.subarray(index, index + chunk));
  }
  return text;
}

function unescapePdfString(value: string): string {
  let out = '';
  for (let index = 0; index < value.length; index += 1) {
    const character = value[index];
    if (character !== '\\') {
      out += character;
      continue;
    }
    const next = value[index + 1] ?? '';
    index += 1;
    if (next === 'n') out += '\n';
    else if (next === 'r') out += '\r';
    else if (next === 't') out += '\t';
    else out += next;
  }
  return out;
}

interface Ficha {
  /** One entry per painted text line, in document order. */
  readonly lines: string[];
  /** The same text as one flow, so a wrapped sentence can still be matched. */
  readonly text: string;
}

function readFicha(bytes: Uint8Array): Ficha {
  const raw = latin1(bytes);
  const lines = [...raw.matchAll(/\(((?:\\.|[^\\()])*)\)\s*Tj/g)].map(match => unescapePdfString(match[1]));
  return { lines, text: lines.join(' ').replace(/\s+/g, ' ').trim() };
}

// The batch the card would present: complete, with a level the ficha may state.
const CANONICAL_FACTORS = ['temperatura', 'humedad_relativa', 'viento', 'cobertura_vegetal', 'incendios_historicos'];

function batch(overrides: Partial<RiskBatch> = {}): RiskBatch {
  return {
    zone_id: '05101',
    id: 'batch-producer',
    job_id: 'job-producer',
    demo: true,
    risk_level: 'alto',
    factors: CANONICAL_FACTORS.map(name => ({ name, known: true, value: 12, contribution: 0.1, note: '' })),
    rationale: 'Regla académica de pesos fijos sobre las cinco variables de la regla.',
    policy: { policy_id: 'academic-rule-v1', params_hash: 'abc123', parameters: { weight: '0.2' } },
    published_at: '2026-11-25T12:00:00Z',
    data_status: 'final',
    model_version: 'academic-rule-v1',
    ...overrides,
  };
}

const ZONE = { code: '05101', name: 'Valparaíso', province: 'Valparaíso' };

// The active row as migration 022 serves it, read through the same decoder the
// screen uses, so the ficha cannot learn something the page could not.
function rehearsalModel() {
  return evaluateActiveModel([
    {
      version: REHEARSAL,
      kind: 'trained',
      params_hash: '64edffc52d08d4e9e3df16c4b680935539cdd106103a41690a77d756ebde3a7b',
      approved_at: null,
      metrics: { synthetic: true, demonstration_only: true, validated_against_observed_fires: false },
      active: true,
    },
  ]);
}

function ruleModel() {
  return evaluateActiveModel([{ version: 'academic-rule-v1', kind: 'rule', active: true, metrics: {} }]);
}

test('a served demonstration classifier keeps its declared condition in the exported ficha', () => {
  const pdf = readFicha(
    generateZonePdf({
      zone: ZONE,
      batch: batch({ model_version: REHEARSAL, rationale: MODEL_RATIONALE }),
      geometry: null,
      activeModel: rehearsalModel(),
    }),
  );

  // The score is in the document, so the condition travels with it.
  expect(pdf.text).toContain('Nivel de riesgo: ALTO');
  expect(pdf.text).toContain(REHEARSAL);
  expect(pdf.text).toMatch(/demostración/i);
  expect(pdf.text).toMatch(/semilla/i);
  expect(pdf.text).toMatch(/incendio observado/i);
  // The producer is named as the classifier it is, never as the rule.
  expect(pdf.text).not.toMatch(/regla propia no oficial/i);
  expect(pdf.text).not.toMatch(/aritmética de la regla/i);
  expect(pdf.lines).not.toContain('Cómo lo calculó la regla');
});

test('the served classifier’s rationale is reproduced, not presented as rule arithmetic', () => {
  const pdf = readFicha(
    generateZonePdf({
      zone: ZONE,
      batch: batch({ model_version: REHEARSAL, rationale: MODEL_RATIONALE }),
      geometry: null,
      activeModel: rehearsalModel(),
    }),
  );

  // The service's own sentence says the model reports no per-variable
  // contribution; it is reproduced verbatim under a producer-neutral heading.
  expect(pdf.text).toContain(MODEL_RATIONALE);
  expect(pdf.text).toMatch(/justificación/i);
});

test('a rule batch keeps the rule heading and the arithmetic note in the ficha', () => {
  const pdf = readFicha(
    generateZonePdf({ zone: ZONE, batch: batch(), geometry: null, activeModel: ruleModel() }),
  );

  expect(pdf.text).toContain('Nivel de riesgo: ALTO');
  expect(pdf.lines).toContain('Cómo lo calculó la regla');
  expect(pdf.text).toMatch(/aritmética de la regla sobre el lote publicado/i);
  expect(pdf.text).toMatch(/regla propia no oficial/i);
  expect(pdf.text).toMatch(/no ejecuta la regla ni pronostica un incendio/i);
});

test('a ficha whose batch reports no version attributes the level to neither a rule nor a model', () => {
  const pdf = readFicha(
    generateZonePdf({ zone: ZONE, batch: batch({ model_version: undefined }), geometry: null, activeModel: ruleModel() }),
  );

  expect(pdf.text).toContain('Nivel de riesgo: ALTO');
  expect(pdf.lines).not.toContain('Cómo lo calculó la regla');
  expect(pdf.text).not.toMatch(/regla propia no oficial/i);
  expect(pdf.text).toMatch(/no informa qué versión/i);
});

test('a served classifier the registry does not declare is never reported as validated', () => {
  const pdf = readFicha(
    generateZonePdf({
      zone: ZONE,
      batch: batch({ model_version: 'ml-fixture-v1', rationale: MODEL_RATIONALE }),
      geometry: null,
      activeModel: ruleModel(),
    }),
  );

  expect(pdf.text).toContain('ml-fixture-v1');
  expect(pdf.text).toMatch(/no declara/i);
  expect(pdf.text).not.toMatch(/validada contra incendios observados/i);
});
