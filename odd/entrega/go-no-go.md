# GNG-I1 — Documento Go/No-Go

**ID:** `GNG-I1` — *«Completar el historial de versiones del documento (fecha, versión, autor, descripción)»* (`Referencias/tareas_verificacion_implementacion_IA.md:462`), dentro de la sección de aprobación final, donde la decisión queda **firmada por un responsable** (`:459`).
**Estado:** documento vivo. **No declara aprobación de producción.** Las casillas de aprobación `GNG-V1` a `GNG-V5` siguen sin marcar.
**Autoridad de alcance:** `odd/tasks/v1-produccion.md` §S2 y §S4; acta de cierre `odd/entrega/acta-cierre.md` §5-§6.

## Historial de versiones

| Fecha | Versión | Autor | Descripción |
| --- | --- | --- | --- |
| 2026-11-09 | 0.1 | Equipo de desarrollo FireWatch | Creación del documento con el marco de decisión, la matriz de pruebas con su estado real y los bloqueos vigentes. **No emite decisión** |

## 1. Qué es y qué no es este documento

Es el registro donde una decisión Go/No-Go **podría** quedar tomada y firmada, con la evidencia disponible en el momento, tal como exige la
fuente (`Referencias/tareas_verificacion_implementacion_IA.md:459`).

**No es una aprobación de producción.** Este documento se crea para que la decisión tenga un lugar donde ocurrir y un formato verificable. Hoy:

- No hay decisión APROBADO ni RECHAZADO para producción.
- La firma del responsable para la entrega de la v1.0 está en §7, con fecha 2026-11-30: es la entrega de la v1.0, no la aprobación de producción.
- No se declara aptitud para producción, ni desempeño del modelo, ni validez científica.

Esas tres frases están aquí para que nadie cite este archivo como si dijera lo contrario.

## 2. Criterio de decisión

La decisión se toma **con la evidencia disponible**, y una fila sin evidencia no es una fila neutra: cuenta como no cumplida. El resultado
posible por fila es `Cumple`, `No cumple` o `No verificado`, y `No verificado` bloquea igual que `No cumple` mientras no se cierre.

| Prueba | Criterio | Evidencia en el repositorio | Resultado |
| --- | --- | --- | --- |
| Contratos HTTP y de eventos | Cada cambio de contrato tiene contract test que compara contra la respuesta real | `backend/contracts/openapi/firewatch-v1.yaml` y las suites por servicio en CI | Cumple |
| Esquema de datos y migraciones | Las migraciones se aplican y se reaplican sin error sobre una base aislada, y dos servicios no reclaman la misma versión | Guard de ledger en CI y su prueba de colisión (`backend/docs/ci-migration-readiness.md`) | Cumple |
| Seguridad de dependencias e imágenes | Sin vulnerabilidades conocidas en dependencias Go ni en las imágenes publicadas | `govulncheck` y escaneo de imágenes en CI (`backend/docs/architecture.md:60-61`) | Cumple con reserva: `BH-02` sigue parcial por el inventario y el escaneo de imágenes end-to-end |
| Latencia p95 | `p95 < 500 ms`, `max < 2000`, `http_req_failed < 0.01` bajo carga representativa (k6) | Ninguna corrida de k6 registrada todavía | **No verificado** — frente 6 abierto |
| Medición de señales operativas | Un scrape real registra RPS, p95, memoria y errores, y las reglas validan | `backend/docs/observability-measurement.md` (2026-11-09): RPS 8.95/5.84/2.98/2.95, p95 ≤ 4.75 ms, errores 0, `promtool` 7 reglas OK | Cumple, con el límite declarado: sin token, lo medido es el middleware |
| Regresión del modelo | Un modelo candidato no degrada frente a la versión en producción sobre datos con ground truth | No existe ground truth ni modelo real; la evaluación sintética no es una medición del fenómeno | **No verificado** — la decisión del alcance sintético está en [`go-no-go-modelo.md`](go-no-go-modelo.md) y no acredita desempeño |
| Calidad científica del modelo | Métricas, tolerancias y protocolo escritos y ejecutados contra datos reales | El análisis de datos entregados concluye que no alcanzan (`backend/training/ANALYSIS-delivered-data.md` §4); la evaluación sintética está en `backend/training/REPORT-synthetic.md` | **No verificado** — el insumo de datos reales sigue siendo el frente futuro; la decisión sintética vive en [`go-no-go-modelo.md`](go-no-go-modelo.md) y no es validación del fenómeno |
| Firma y promoción de imágenes | Una imagen firmada se verifica antes de habilitar su promoción, y el rollout se verifica con su rollback | Camino vigente en `backend/deploy/k8s/README.md` §Path to a real production cluster: el rollback por digest existe y es manual; la firma de imágenes y la promoción verificada no existen (`odd/plan-produccion/07-firma-registry-rollout.md:19-22`) | **No cumple** — frente 7 abierto |
| Respuesta a incidentes | El plan existe, está nombrado y hubo simulacro | Plan redactado (`odd/security/incident-response.md`); comandante de incidentes y AI Security Officer nombrados el 2026-11-30 (D3), sin Alertmanager y sin simulacro | **No verificado** — `RED-V1` abierto |
| Accesibilidad y experiencia | Criterios WCAG AA medidos por criterio, dentro del alcance que fijó D5 | Sin medición registrada; el alcance está escrito en D5, resuelta el 2026-11-30 (acta §8) | **No verificado** — frentes 9 y G1 abiertos |
| Interfaces del producto | La interfaz declarada existe y funciona | Siete tareas `V1-P-01…07` **aceptadas por el responsable** en `odd/tasks/v1-produccion.md` —`V1-P-01`, `V1-P-02`, `V1-P-03`, `V1-P-05` y `V1-P-06` en `L27`; `V1-P-04` con `PM-04` y `V1-P-07` con `PM-10` en `L28`— | **Cumple** — las siete tareas están cerradas y la lista `NOT_IMPLEMENTED` quedó en 0 filas; es evidencia aceptada por el responsable, no aprobación de producción |

## 3. Estado de los frentes de cierre

Resumen del único inventario vinculante: `odd/tasks/v1-produccion.md`. **Cifra del 2026-11-09 sobre las 46 filas `V1-*`, anteriores a las 18 filas `PM-*`; no es la cuenta vigente:** **46 tareas, 6 cerradas** (`V1-F-05`, observabilidad medida y reglas validadas, más `V1-C-01`…`V1-C-05`, el cierre documental), 40 abiertas, de las cuales 6 bloqueadas por insumo externo o decisión humana:

| Frente | Tema | Estado |
| --- | --- | --- |
| G1 | Diseño web | Abierto — 5 tareas |
| G2 | Usuarios y asignación | Abierto — 4 tareas |
| G3 | Modelo de datos | **Cerrado** — las cuatro tareas (`V1-M-01`…`V1-M-04`); la de motor se resolvió el 2026-11-09 (acta §7) |
| G4 | Frentes de producción | Abierto — 12 tareas; `V1-F-05` cerrada, `V1-F-14` cerrada por aceptación del responsable en `L27`, y `V1-F-02`, `V1-F-12` y `V1-F-13` cerradas en `L34` bajo el alcance sintético de S3; **ninguna por D1**, que se resolvió el 2026-11-09 (acta §7). La política de backups y el restore probado siguen sin implementar ni medir, y ya no condicionan la fila |
| G5 | Hardening | Abierto — 7 tareas, `BH-12` cerrada: activación explícita registrada el 2026-11-21 y aceptación del responsable en `L27` |
| G6 | Interfaz declarada no implementada | **Cerrado** — las siete tareas `V1-P-01`…`V1-P-07` están cerradas: cinco aceptadas por el responsable en `L27` y dos en `L28` (`odd/tasks/v1-produccion.md`). La lista `NOT_IMPLEMENTED` quedó en 0 filas |
| G7 | Cierre documental | En ejecución |

## 4. Bloqueos vigentes, nombrados

1. **S3 — datos reales: redefinida el 2026-11-30.** El responsable redefinió S3 a sintético (`odd/tasks/v1-produccion.md` `L34`): la versión 1.0 cierra con el modelo sintético y esta condición deja de bloquearla. Los datos reales —meteorología diaria en días sin incendio unida por (comuna, fecha) y acceso al registro de eventos de CONAF— siguen siendo el insumo del modelo real, y por eso las filas de regresión y calidad de §2 permanecen en `No verificado`; la decisión del alcance sintético está en [`go-no-go-modelo.md`](go-no-go-modelo.md).
2. **D1 — motor de datos productivo.** **Resuelta el 2026-11-09** (acta §7) y enmendada el 2026-11-17 para que el sustrato de entrega sea Kubernetes (acta §7.3) y el proveedor Google Cloud con GKE (acta §7.4), que además resuelve el compromiso de residencia del §7.2 con la región `southamerica-west1` (Santiago, Chile). Ya no bloquea: `V1-M-03` quedó cerrada. La política de backups y el restore probado siguen sin implementar; `V1-F-14` está cerrada por aceptación del responsable en `L27` y ya no la condicionan.
3. **D3 — responsables de gobierno. Resuelta en sus nombres el 2026-11-30** (acta §2): **Ricardo Saavedra** queda como AI Security Officer y **Miguel Calderón** como comandante de incidentes. Ya hay a quién escalar un S1 y quién decide sobre el artefacto del modelo; lo que sigue pendiente es la aprobación previa a producción de los controles de U1 y la firma del §5, que estos nombres habilitan pero no sustituyen.
4. **D5 — alcance de accesibilidad.** **Resuelta el 2026-11-30** (acta §8): el alcance está escrito y el criterio de aceptación del frente 9 ya lo fija. Ya no bloquea; lo que falta es la medición, no la decisión.

## 5. Qué haría falta para emitir APROBADO

Las once filas de §2 en `Cumple`, el frente 7 con firma y promoción verificadas, el frente 6 con su reporte de k6 pasa/falla, y la firma de un
responsable nombrado. Nada de eso depende de este documento.

## 6. Qué haría falta para emitir RECHAZADO

Una sola fila en `No cumple` sin plan de corrección aceptado, o una medición que contradiga un criterio. Un `RECHAZADO` no es un fracaso del
proyecto: es la decisión correcta cuando la evidencia no alcanza, y hoy la evidencia no alcanza para un `APROBADO`.

## 7. Firma

```text
Decisión:            [ ] APROBADO PARA PRODUCCIÓN      [ ] RECHAZADO

Responsable:         Ricardo Saavedra

Nombre y rol:        Ricardo Saavedra, líder de equipo

Fecha:               2026-11-30

Documento firmado sobre la evidencia de:  versión 0.1 de este documento
```

La decisión firmada por el responsable se registra a continuación.

> **Decisión del responsable — entrega de la v1.0 (2026-11-30).**
>
> **APROBADO:** la entrega de la versión 1.0 con el modelo en su estado actual, conforme a S2.
>
> **NO aprobado:** el desempeño del modelo. No se declara que prediga incendios en la Región del Maule. La evaluación existente mide el generador sintético y no el fenómeno —`backend/training/REPORT-synthetic.md:13-16`, «every number here measures the generator and not the phenomenon»— y sus cifras no se presentan como validación.
>
> **Condición de reapertura:** la firma de desempeño se emite cuando exista el insumo de S3 —meteorología diaria en días sin incendio unida por `(comuna, fecha)` y acceso al registro de eventos de CONAF—. Hasta entonces `V1-F-13` permanece abierta.
>
> **Alcance:** esta firma no cierra ninguna fila del acta ni modifica el cómputo: 47 filas cerradas y 17 abiertas sobre 64.
