# Modelo de riesgo con datos sintéticos — frente 2

**Qué es:** construye el camino de ingeniería completo del modelo de riesgo —generador de datos sintéticos con la forma que exige S3, panel comuna-día, entrenamiento contra el contrato `firewatch-model/v1`, exportación verificada contra el lector Go y métricas contra climatología— sin presentar el resultado como validación del fenómeno real.
**Estado:** cerrado en lo planificado — T1, T2, T2c, T3 y T4 cerradas en `feat/modelo-sintetico`; T2b (clima real) queda opcional y el frente sigue **parcial** por `L3`, porque la etiqueta real continúa bloqueada.

## Specs

**S1 — Hoy no hay modelo ni datos de entrenamiento.** Verificado en `a653659`: ningún artefacto entrenado está versionado (`backend/training/out/` está en `.gitignore:12`), y `backend/training/README.md` declara que el panel no entrena un modelo, que la muestra descargable es una temporada de una región, y que lo que escribe `train_delivered.py` «may ever be registered in `models` or activated».

**S2 — Autorización del responsable, textual.** Unidad `V1-F-02` del acta `odd/tasks/v1-produccion.md`:

> «falta además del modelo los datos que tenemos autorización para hacer datos sinteticos, le damos con todo eso porfa»

Consecuencia: los datos sintéticos quedan autorizados como vehículo de la ingeniería del frente. **No satisfacen `S3`** del acta (meteorología real en días sin incendio y registro real de CONAF), y por tanto **no cierran** `V1-F-02`, `V1-F-12` ni `V1-F-13`; sus criterios no se reescriben en esta unidad.

**Nota del 2026-11-30 — el requisito anterior queda como historia.** El responsable redefinió `S3` del acta en `L34` de `odd/tasks/v1-produccion.md`: la versión 1.0 cierra con el modelo sintético y `V1-F-02`, `V1-F-12` y `V1-F-13` cierran bajo ese alcance. La consecuencia escrita arriba se conserva tal como se escribió, como registro de lo que regía cuando se autorizó el sintético: no se reescribe, no se borra y no queda como el estado vigente. Lo que cambia es el estado —esas tres filas ya no esperan datos reales para cerrar— y no la afirmación científica: la evaluación sintética sigue midiendo el generador y no el fenómeno (`backend/training/REPORT-synthetic.md:13-16`), el artefacto `synthetic-provenance-rehearsal-v1` sigue sin registrarse en `models` y sin activarse, y los datos reales siguen siendo la condición que reabre el frente del modelo. La decisión firmada de ese alcance vive en `odd/entrega/go-no-go-modelo.md`, documento hermano de `odd/entrega/go-no-go.md`, que es el Go/No-Go de producción y no adopta la decisión del modelo.

**S3 — Forma obligatoria de los datos sintéticos.** La que pide el acta, autoridad `backend/training/ANALYSIS-delivered-data.md:531-540`, textual:

> 1. **An event registry keyed by comuna CUT with a local date.** One row per fire,
>    not per region-day: that is the only way the label stops being a counter's
>    first difference.
> 2. **Daily weather on every day, including quiet ones, at a point in each comuna.**
>    Hourly station readings aggregated to a declared civil day, or a reanalysis
>    already aggregated -- `meteo.py` shows both shapes.

El generador declara sus parámetros y su semilla, y no inventa un esquema: usa los nombres de features, unidades y ventanas que `risk` ya envía al servicio de inferencia.

**S4 — Procedencia y límite de la afirmación.** Todo artefacto producido desde datos sintéticos declara su procedencia sintética en el propio documento y en la documentación; nunca se registra en `models`, nunca se activa como el modelo real, y ninguna cifra suya se presenta como validación del fenómeno. Los valores sintéticos no se versionan: se regeneran desde la semilla.

**S5 — Superficie y límites.** Solo `backend/training/`. No se toca `frontend/`, ni `dev`, ni se hace `push`, PR ni fusión. No se lee `backend/.env`. No se añaden dependencias nuevas sin reportarlo.

**S6 — Verificación.** Cada unidad trae prueba ejecutable por interfaz pública (generador → panel → entrenamiento → artefacto), con la línea base de climatología como referencia comparativa, y el artefacto debe pasar el verificador de contrato que ya existe en el paquete.

## Tasks

| ID | Tarea | Specs | Ruta | Commit |
| --- | --- | --- | --- | --- |
| T1 | Generador de datos sintéticos: registro de eventos por comuna CUT con fecha local (una fila por incendio) y clima diario en todos los días, incluidos los días sin incendio, con semilla y parámetros declarados; pruebas. | S2, S3, S4, S6 | worker | `7795e67` |
| T2 | Panel comuna-día desde lo sintético y entrenamiento contra `firewatch-model/v1`, con métricas y línea base de climatología; artefacto con procedencia sintética y rechazo de registro/activación. | S3, S4, S6 | worker | `2308e55` |
| T2c | Calibración de la probabilidad: la media predicha debe parecerse a la tasa observada, el Brier debe batir a climatología y los umbrales `medium`/`high` deben separar; el ranking no puede empeorar. | S4, S6 | worker | `59551f8` |
| T3 | Documentación del frente: qué mide el sintético, qué no, y cómo se regenera. | S4, S6 | worker | `a658804` |
| T4 | Reponer el artefacto del servicio de demostración, solo si el responsable lo pide. | S4, S5 | worker | `d76b06d` |

## Log

**L1** — Pedido del responsable, textual:

> «si no me equivoco no tenemosel modelo aún cierto? y falta además del modelo los datos que tenemos autorización para hacer datos sinteticos, le damos con todo eso porfa»

**L3** — Disposición del responsable, textual:

> «lo que no se cierra dejemoslo como parcial nomás, asi mantenemos el criterio pero sabemos que no cierra por datos sinteticcos, al menos lo sabemos»

Consecuencia: `V1-F-02`, `V1-F-12` y `V1-F-13` conservan su criterio literal y siguen abiertas en el acta; el entregable de este frente se reporta como **parcial**, con la razón «no cierra por datos sintéticos». No se reescriben criterios ni se altera el cómputo del acta.

**L4** — Ubicación de los insumos que faltan, verificado en `a653659`.

- `backend/training/ANALYSIS-delivered-data.md`: §4 «The cascade» (`:513-529`) mide propiedad por propiedad qué archivo la satisface —solo la cobertura de estaciones responde `yes`— y `### What to ask for, in order` (`:531-548`) enumera cinco pedidos: registro de eventos por comuna CUT con fecha local; clima diario en todos los días, incluidos los sin incendio; unidad y período de agregación por variable más elevación por estación; flag de calidad por lectura con código documentado; CUT post-2018 en todas las filas y varias temporadas para un split temporal.
- `odd/tasks/plan-produccion/aws-ml-delivery.md`: T9 (`:43`) es «Solicitar acceso al DOI y escribir a CONAF por el producto 2010–2025», bloqueada; `L5` (`:76`) mide la barrera: el DOI `10.71578/UXAUN5` es Dataverse real con 19 archivos por temporada, todos `"restricted": true`, y `GET /api/access/datafile/5234` devuelve 403 anónimo —**requiere cuenta, condiciones de uso y solicitud de acceso**—; el Geoportal expone la ficha `01d06ae3-122e-41fc-9512-1dd2b5067112` con contacto `jorge.faundez@conaf.cl` pero sin distribución, WFS ni descarga; el repositorio FONDEF (`github.com/cvidalmsu/FONDEF-IDEA-`) es abierto CC BY 4.0 pero solo cubre Maule 2018-09-03 → 2019-05-28 con 951 eventos, y sirve como plantilla de esquema, no como etiqueta.
- `backend/training/tests/fixtures/meteo/PROVENANCE.md:23`: la meteorología que el paquete ya consume procede de Open-Meteo sobre el archivo ERA5, sin cuenta ni solicitud; el clima en días sin incendio es, por tanto, la mitad obtenible hoy, y la etiqueta real es el único bloqueo duro.

**L10** — CI en rojo en el PR #185, y la lección es sobre el comando de verificación, no sobre el código. `TestPublisherPersistsAndReadsBackTheFixtureAssessment` falló en las 39 zonas con `publisher_integration_test.go:96: persisted risk level is "medio", want "alto"`. La prueba es de integración y **no se ejecuta con `go test ./...`**: necesita Postgres y RabbitMQ reales y se levanta con el perfil `test` de Compose. Por eso el worker y yo vimos verde: corrimos el conjunto que no la incluye.

Corregida en `fd82421`, con barrido del resto de las pruebas de integración: se dejaron intactos los `LevelAlto` que son datos arbitrarios de `publishTestBatch`, el escenario `dry-windy` —cuyos valores no se tocaron y siguen dando 0,895— y el de simulación, que usa features fijas y no el fixture. Verificación con el comando del workflow sobre un proyecto Compose distinto: 17/17 paquetes ok.

Regla que queda escrita para este frente: el comando que verifica es el del workflow, no el más cómodo. Un `go test ./...` verde no dice nada sobre las pruebas de integración.

**L9** — T4 y T4b cerradas en `d76b06d`. El mecanismo: el montaje del artefacto en `backend/docker-compose.yml` acepta `${INFERENCE_MODEL_PATH:-fixture}`, así que el valor por defecto no cambia y la demo carga el artefacto entrenado sin versionar datos generados. Estado verificado por el orquestador: app en 200, `out_of_range` en 0, `cycle_complete` de 39 zonas, `source` y `cycle` en verde.

**Dos descubrimientos que solo aparecieron al ejecutar.** (1) `temp_min` también estaba fuera de dominio: una sola lectura instantánea es máximo y mínimo del día, y su techo (22,9) es el más estrecho. (2) La tabla `readings` es *append-only* e idempotente por (zona, variable, instante): corregir valores en el lugar no hace nada, así que `SampleInstant` se movió a `2026-10-02T15:00Z` y la fecha visible de la demo se movió con él.

**Dictamen sobre las nueve expectativas movidas.** Pasan de `LevelAlto` a `LevelMedio` porque fijan el valor de la muestra bajo el clasificador de reglas (`academic-rule-v1` da 0,485). No son un requisito de producto: el requisito es que la demo publique el nivel por el camino del artefacto, y eso se observa con probabilidad 0,1894 sobre el umbral alto 0,167131. La guarda del artefacto **no se ensanchó**.

**Verificación independiente (ítem 5).** Siete puntos en `PASS`: Compose por defecto intacto, inferencia sirviendo `synthetic-provenance-rehearsal-v1`, `risk` publicando por el artefacto, sha256 y `data_hash` coincidentes con el informe, entradas dentro de las siete rangos con recomputación propia 0,189398, nueve expectativas honestas, y nada generado versionado. **Un `FAIL`**: §11.3 de `backend/docs/operations.md` tenía cuatro afirmaciones falsas —que el `risk` por defecto no lee el artefacto, el nombre de campo `source_id` en vez de `provider_id`, el rechazo por dominio situado al arrancar en vez de en predicción, y un `observed_at` que `batches` no tiene—. Las cuatro están corregidas contra el código que citan.

**L8** — T3 cerrada en `a658804`: `backend/training/README.md` con la sección «The synthetic front», los tres módulos y el informe en la tabla de archivos, y los tres comandos copiados byte a byte del informe. Evidencia observada por el orquestador: los tres comandos del informe aparecen verbatim en el README (comprobación propia), `python -m pytest -q` en el paquete da `1 failed, 364 passed`, y `python -B odd/tools/check_md_links.py` sigue en `BROKEN: 17` sin entradas nuevas bajo `backend/training/`.

**Dos frases corregidas en el sitio, porque el trabajo las volvió falsas:** «The panel half of this package does not train a model» pasó a «The CONAF panel half…» —la mitad sintética sí entrena—, y el párrafo de excepciones pasó a «The first exception is `train_delivered.py`» con un párrafo nuevo que nombra la segunda excepción. No se reescribió el resto del README.

**L7** — T2c cerrada en `59551f8` (`train_synthetic.py`, `REPORT-synthetic.md` regenerado por el CLI, +11 pruebas hasta 23 en el módulo). Evidencia observada por el orquestador: `python -m pytest -q tests/test_train_synthetic.py` → `23 passed in 6.06s`; el artefacto carga con `thresholds: {medium 0.115829, high 0.167131}` y el bloque `metrics.calibration` con método `platt` y pendiente 0,772.

**Lo que cambió en números:** media predicha 0,3272 → **0,0426** frente a tasa base 0,0526 (delta 0,0100 con tolerancia declarada 0,0200); Brier 0,1777 → **0,046449** frente a climatología **0,049862**, así que el modelo ya le gana a la línea base en la regla de puntuación propia; PR-AUC 0,161707 y ROC-AUC 0,825084 **sin cambio** y con el orden de rangos aseverado idéntico, que es lo que compra un mapa monótono. Umbrales por capacidad declarada: `medium` 0,1158 en el 10 % superior (precisión 0,1738) y `high` 0,1671 en el 2 % (precisión 0,1913). Fiabilidad por terciles: 0,0015 / 0,0227 / 0,1337, monótona.

**Límites registrados, no tapados.** El mapa se ajusta sobre la ventana de validación dentro de las temporadas de entrenamiento y se pliega en `intercept`/`coef`, así que el scorer Go devuelve la probabilidad calibrada; un ganador de tipo bosque se **rechaza** porque sus hojas no absorben el mapa y el formato no tiene campo de calibrador, de modo que ese panel fallará ruidosamente en vez de exportar cortes inalcanzables. Los cortes se leen sobre el ranking de la temporada que se mide y derivan al cambiar la población: el cuantil propio de la ventana de validación es ~0,23 frente a 0,167 aquí, así que un camino de servicio debe recalcularlos sobre su población o aceptar la deriva. La media calibrada queda 1 punto bajo la tasa base porque la prevalencia de la ventana de ajuste es 7,26 %; es estructural y lo absorbe la tolerancia declarada. `ruff` sigue sin poder ejecutarse en local; la puerta de lint queda para CI.

**Decisión abierta del responsable:** la capacidad de los umbrales —qué fracción de comuna-días debe salir en «alto»— es operativa, no técnica. Queda como parámetro `--capacity-medium` / `--capacity-high`.

**L6** — T2 cerrada en `2308e55` (`synthetic_panel.py`, 560 líneas; `train_synthetic.py`, ~1290; `REPORT-synthetic.md`; 25 pruebas nuevas). Evidencia observada por el orquestador: `python -m pytest -q tests/test_synthetic_panel.py tests/test_train_synthetic.py` → `25 passed in 4.46s`; `model_contract.load_artifact(out/synthetic-model/artifact.json)` → formato `firewatch-model/v1`, versión `synthetic-provenance-rehearsal-v1`, `kind: logistic`, `metrics.provenance: synthetic`; el panel tiene 17 columnas.

**Cifras de la corrida** (semilla `20261001`, 38 comunas × 730 días, 27.740 comuna-días, 1.717 eventos, 1.470 comuna-días con incendio): entrenamiento 2016-07-01..2017-06-30 (13.870 filas, 5,34 % de positivos) y prueba 2017-07-01..2018-06-30 (13.870 filas, 5,26 %). Logística: PR-AUC 0,1617, Brier 0,1777, ROC-AUC 0,8251. Bosque: 0,1348 / 0,0525 / 0,7950. Climatología: 0,0526 / 0,0499 / 0,5000.

**Hallazgo que abre T2c.** El ranking es real —PR-AUC 3,07× la línea base, ROC-AUC 0,83— pero **el Brier pierde contra climatología** (0,1777 frente a 0,0499) porque el ajuste reutilizado usa pesos balanceados y la probabilidad media queda en 0,3272 frente a una tasa base de 5,26 %. Con el contrato que exige `0 < medium < high < 1`, eso significa que casi todo comuna-día caería sobre el umbral alto: un defecto funcional del artefacto en el camino de servicio, no un detalle de métrica. No se ajustó para taparlo; se registró y se abre T2c.

**Duplicación declarada y aceptada:** `build_artifact` y el constructor de matriz locales, porque `train_delivered.build_artifact` codifica el split de septiembre y las cuentas de los datos entregados, y su matriz consume `DayRow` con contadores de región. El resto se importa sin cambios y `train_delivered.py` queda intacto (`git diff` vacío), así que sus números documentados no se mueven.

**L5** — T1 cerrada en `7795e67` (`backend/training/synthetic.py`, 1517 líneas, y `tests/test_synthetic.py`, 499 líneas, 23 pruebas). Evidencia observada por el orquestador, no reportada: `python -m pytest -q tests/test_synthetic.py` → `23 passed in 0.35s`; `synthetic.PANEL_COLUMNS` tiene 17 y es idéntico a `assemble.PANEL_COLUMNS + logistica.features` (comprobado con una corrida propia); el CLI genera, con datos declarados, `comuna-days: 13870 = 38 comunas x 365` y `weather rows: 14098 = 38 x 371, 6 de calentamiento`.

**Divergencias con el paquete del prototipo y dictamen del orquestador.** Las cuatro primeras son de capa, no de contrato: la fuente guarda el primitivo y el panel deriva la columna del panel.

1. `precip_mm` (monto del día) en la fuente frente a `precip_sum` (acumulado de 7 días) en el panel — **se mantiene**: el acumulado se deriva con `assemble.precipitation_sum`, y así la misma fuente sirve a otra ventana sin regenerar.
2. Los 6 días de calentamiento se escriben en `weather.csv` y quedan fuera de la salida del panel — **se mantienen**, declarados en el manifiesto, para que la ventana del primer día exportado sea calculable.
3. `burned_ha` por evento en `events.csv` frente a la suma comuna-día del panel — **se mantiene el grano por evento** (es lo que pide S3); T2 debe aseverar que la suma de eventos de un comuna-día iguala la columna del panel.
4. Sin columna `comuna_unresolved` — **se acepta**: por construcción toda comuna resuelve, y esa columna describe un defecto de los archivos entregados. Si hace falta ejercitar esa rama, se añade como parámetro declarado.
5. Cero lecturas faltantes — **se acepta** para que la propiedad de T1 («todo comuna-día tiene clima») sea inequívoca; queda registrado como límite del manifiesto y T2 puede añadir un parámetro de huecos si necesita probar las razones de cobertura.

**Límite declarado que condiciona T2:** el sorteo de incendio usa el clima del mismo día, sin rezago. Cualquier métrica de T2 mide el generador, no el fenómeno; por eso T2 reporta métricas como evidencia del camino de ingeniería, nunca como validación.

**Tamaño de la rebanada:** 2016 líneas escritas en un solo commit. El aviso de rebanada proviene de comparar contra `main`, que incluye 329 commits previos de `dev`; la unidad real es la de T1 y no se puede partir sin separar el módulo de sus pruebas. Queda anotado para la forma de entrega.

**L2** — Verificación del orquestador en `a653659`: sin artefacto entrenado versionado; `backend/training/out/` ignorado; sin generador sintético en el paquete (`analyze_delivered.py`, `assemble.py`, `centroids.py`, `comunas.py`, `fetch_sample.py`, `meteo.py`, `model_contract.py`, `seasons.py`, `train_delivered.py`); sin autorización de datos sintéticos registrada en archivos versionados. `model_contract.py` ya replica regla por regla el lector Go, así que la exportación tiene verificador independiente.
