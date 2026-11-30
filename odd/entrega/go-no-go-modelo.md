# Go/No-Go del modelo sintético

**Qué es:** el registro donde queda tomada y firmada la decisión Go/No-Go del **modelo entrenado sobre datos sintéticos**, con el alcance que el responsable del proyecto fijó al redefinir S3 el 2026-11-30 (`../tasks/v1-produccion.md` `L34`).
**Qué no es:** no es el Go/No-Go de producción. Ese sigue en [`go-no-go.md`](go-no-go.md), conserva su historial, su matriz de pruebas y su firma de entrega, y **no** adopta la decisión de este documento. Tampoco es una validación del fenómeno: el informe que lo sostiene mide el generador, no la predicción de incendios reales.

**Autoridad de alcance:** `../tasks/v1-produccion.md` §S2 y §S3 (S3 redefinida en `L34`); `acta-cierre.md` §5-§6 y §2 D3. Documento hermano de `go-no-go.md` (`GNG-I1`); no reemplaza esa fila del registro de checklist ni su alcance.

## Historial de versiones

| Fecha | Versión | Autor | Descripción |
| --- | --- | --- | --- |
| 2026-11-30 | 0.1 | Equipo de desarrollo FireWatch | Creación del documento con el alcance sintético, la evidencia del informe y la decisión pendiente de firma |
| 2026-11-30 | 1.0 | Equipo de desarrollo FireWatch | Registro de la decisión del responsable: APROBADO para el alcance del modelo sintético, firmada por Ricardo Saavedra |

## 1. Alcance de esta decisión

El alcance es **el generador sintético y el camino de ingeniería del modelo**, no el desempeño del modelo sobre incendios reales.

| Queda dentro | Queda fuera |
| --- | --- |
| El panel comuna-día construido por el generador sintético (semilla `20261001`), con clima diario y una fila por incendio | Cualquier afirmación sobre la predictibilidad de incendios reales en la Región del Maule o en Chile |
| El entrenamiento con split temporal, la selección entre candidatos sobre una ventana de validación y la calibración monótona | Una evaluación con ground truth real: no existe registro de eventos de CONAF en el repositorio |
| Los umbrales por capacidad (`medium`, `high`) y el artefacto exportado contra el contrato `firewatch-model/v1` | El registro del artefacto en `models`, su activación como modelo real y cualquier despliegue |
| El servicio de inferencia como camino de servicio y el informe que documenta la corrida | La firma de desempeño del modelo real, que depende de la condición de reapertura del §6 |

## 2. Evidencia

La evidencia es `backend/training/REPORT-synthetic.md`, generado por `backend/training/train_synthetic.py`. **Las cifras de esta sección se transcriben del informe; este documento no re-ejecutó la corrida ni midió nada por su cuenta.**

| Medida | Valor |
| --- | --- |
| Panel comuna-día | 27 740 comuna-días; 1 470 con incendio y 26 270 en calma; tasa observada 5,2992% |
| Split | Entrenamiento 2016-07-01 .. 2017-06-30; prueba 2017-07-01 .. 2018-06-30, temporal y sin solape de fechas |
| Modelo elegido | `logistic`, elegido sobre la ventana de validación (PR-AUC 0,1684 frente a 0,1460 del bosque) y reajustado sobre toda la ventana de entrenamiento |
| Desempeño en la temporada de prueba | PR-AUC 0,1617; ROC-AUC 0,8251; Brier 0,0464; umbral 0,077; 3 278 alertas |
| Baseline de climatología | PR-AUC 0,0526; Brier 0,0499; ROC-AUC 0,5000 |
| Calibración | Platt, `slope` 0,772201 e `intercept` −2,958920; la media predicha de la prueba pasa a 0,0426 frente a una tasa observada de 5,26% |
| Umbrales por capacidad | `medium` 10% de los comuna-días, corte 0,1158; `high` 2%, corte 0,1671 |
| Artefacto | `synthetic-provenance-rehearsal-v1` (`logistic`), sha256 `3c871f2aa24a4d764c21102c574c585a281f79f95380bfc9ee4fb63cb8fd53d9`, `data_hash` `d7e554de82158a4c25677a36d264f6b798354908fcb4934cfa05f9a7c270d397`, entrenado en `2026-11-29T00:00:00Z` |
| Procedencia | El artefacto declara `synthetic: true`, `must_not_be_registered: true` y `must_not_be_activated: true` en sus propios bytes |

Lo que el informe acredita es que el camino completo corre y es reproducible: generar el panel, partirlo por temporada, elegir y calibrar, leer los cortes de la capacidad declarada y exportar un artefacto que el lector Go valida antes de escribirlo a disco. **No acredita que el modelo sirva para predecir incendios.**

## 3. La reserva: no es validación del fenómeno

El informe escribe de su propia mano, y esta decisión lo conserva palabra por palabra (`backend/training/REPORT-synthetic.md:13-16`):

> **every number here measures the generator and not the phenomenon**.

La razón está escrita en el mismo párrafo: la etiqueta se genera a partir del clima del **mismo día** que entra como feature, así que la etiqueta es función de las variables que el modelo recibe. Una buena métrica es, por tanto, el resultado esperado de un generador autoconsistente; el propio informe lo dice así — la ventaja sobre la climatología «means only that the generator's weather term is recoverable from its own output» y «is not a forecast skill».

Consecuencias que se leen de esa reserva, y que este documento no maquilla:

- Ganar a la climatología **aquí** no es ganar a la climatología en datos reales.
- Ninguna cifra de este documento se presenta como validación, ni en la interfaz, ni en el PDF, ni en una presentación al mandante.
- El artefacto **no** se registra en `models`, **no** se activa como el modelo real y **no** se despliega; el responsable dejó el despliegue pausado en la misma sesión (`../tasks/v1-produccion.md` `L34`).

## 4. Decisión

**APROBADO — alcance del modelo sintético.** Se aprueba el generador sintético y el camino de ingeniería que lo rodea como el cierre del modelo para la versión 1.0, con la evidencia del §2 y la reserva del §3.

**NO aprobado — desempeño del modelo.** No se declara que el modelo prediga incendios en la Región del Maule ni en ninguna otra zona real. La fila «Calidad científica del modelo» y la fila «Regresión del modelo» de `go-no-go.md` §2 siguen en `No verificado` y esta decisión no las mueve.

| Objeto de la decisión | Resultado |
| --- | --- |
| Generador sintético y camino de ingeniería del modelo | **APROBADO** para el alcance de la v1.0 |
| Desempeño del modelo sobre incendios reales | **NO aprobado** — no medido, no medible con los datos del repositorio |
| Registro, activación y despliegue del artefacto | **No autorizados** por este documento |
| Go/No-Go de producción | **Sin decisión** — vive en `go-no-go.md` y no se toca aquí |

## 5. Firma

```text
Decisión:            APROBADO — alcance del modelo sintético (no es aprobación de producción)

Responsable:         Ricardo Saavedra

Nombre y rol:        Ricardo Saavedra, líder de equipo

Fecha:               2026-11-30

Documento firmado sobre la evidencia de:  versión 1.0 de este documento y backend/training/REPORT-synthetic.md
```

> **Decisión del responsable — modelo sintético (2026-11-30).**
>
> **APROBADO:** el generador sintético y el camino de ingeniería del modelo, como cierre del modelo para la versión 1.0, conforme a S2 y a la S3 redefinida en `L34`.
>
> **NO aprobado:** el desempeño del modelo sobre incendios reales. `backend/training/REPORT-synthetic.md:13-16` mide el generador y no el fenómeno, y sus cifras no se presentan como validación.
>
> **Alcance:** esta firma no cierra el Go/No-Go de producción, no registra ni activa el artefacto y no acredita ningún despliegue.

## 6. Condición de reapertura

La decisión de desempeño se reabre y se emite de nuevo cuando exista el insumo de datos reales que S3 nombraba: **meteorología diaria en días sin incendio unida por (comuna, fecha)** y **acceso al registro de eventos de CONAF** (DOI `10.71578/UXAUN5`). El informe enumera, con sus palabras, qué convertiría una cifra suya en una medición:

- La etiqueta real: un registro por incendio de CONAF, con clave comuna CUT, para varias temporadas.
- Clima real en los días en calma, que hoy no está en el panel por construcción.
- Un pronóstico en lugar del mismo día: la pregunta del producto es mañana.
- Un split que no sea una sola región.

Hasta entonces este documento aprueba **el generador**, y el frente de datos reales sigue abierto como trabajo futuro (`../tasks/v1-produccion.md` `L34`).

## 7. Qué no declara este documento

- No declara aptitud para producción, ni aprobación de producción, ni despliegue.
- No declara desempeño del modelo ni validez científica.
- No cierra ninguna otra fila de `../tasks/v1-produccion.md`: `V1-F-02`, `V1-F-12` y `V1-F-13` las cierra `L34` de ese documento, no este archivo.
- No marca casillas de checklist: `GNG-I1` sigue registrado en `backend/docs/checklist-evidence-u5.md` y su alcance no cambia.
- No re-ejecutó el entrenamiento ni la evaluación: transcribe el informe y lo cita.

## 8. Addendum del 2026-11-30: la reserva del §3 y las cifras del §2 quedan superadas por la corrección de la etiqueta

Este apartado se añade al final y no reescribe nada de lo anterior: el §2 y el §3 se conservan **palabra por palabra**, porque registran lo que se transcribió y lo que se sostuvo cuando se firmó la decisión. Lo que deja de regir se declara aquí, en un solo lugar, y se apunta a la entrada que lo registra: [`L36`](../tasks/v1-produccion.md) de `../tasks/v1-produccion.md`.

**Qué pasó.** El generador tenía una fuga de etiqueta: la etiqueta se sorteaba desde `temp_max`, `humidity_rel`, `wind_speed` y `precip_mm` del mismo día que entraba como feature, sin desfase, así que el vector determinaba la etiqueta y el modelo medía su propio generador. La etiqueta pasó a ser una **ignición no observada** —un sorteo independiente del clima, solo con la estacionalidad del mes— unida a una **propagación** que sí depende del clima del día y de la sequedad antecedente. El panel y el artefacto se regeneraron con los comandos que documenta `backend/training/README.md`, y ninguna cifra se editó a mano.

**Qué deja de regir del §3.** El §3 apoya la reserva en una razón que ya no es cierta: que la etiqueta se genera a partir del clima del **mismo día** que entra como feature y que, por tanto, es función de las variables que el modelo recibe. Eso describía el generador anterior. Hoy el vector de siete features **no** determina la etiqueta: dos comuna-días con las mismas siete celdas pueden llevar etiquetas distintas, porque la mitad de ignición no está en las celdas. La reserva del §3 **sigue en pie y no se relaja** —«every number here measures the generator and not the phenomenon»—, pero por la razón que sobrevive, que es la que el informe regenerado escribe: **procedencia sintética y ninguna validación contra incendios observados**. Los tres puntos con que el §3 lee esa reserva se mantienen: ganar a la climatología aquí no es ganar en datos reales, ninguna cifra se presenta como validación y el artefacto no se registra, no se activa y no se despliega.

**Qué deja de regir del §2.** La tabla del §2 transcribe las cifras de la corrida anterior a la corrección, sobre el artefacto anterior. Las que rigen desde `L36` son las del producto regenerado, y son estas:

| Medida | §2, superado | Vigente desde `L36` |
| --- | --- | --- |
| Panel comuna-día | 27 740 comuna-días; 1 470 con incendio y 26 270 en calma; tasa observada 5,2992% | 27 740 comuna-días; **1 541** con incendio y **26 199** en calma; tasa observada **5,5552%** |
| Split | entrenamiento 2016-07-01 .. 2017-06-30; prueba 2017-07-01 .. 2018-06-30, temporal y sin solape | **sin cambio**: el mismo split temporal, con 13 870/766 en entrenamiento y 13 870/775 en prueba |
| Modelo elegido | `logistic`, elegido sobre la ventana de validación con PR-AUC 0,1684 frente a 0,1460 del bosque | `logistic`, elegido sobre la misma ventana con PR-AUC **0,1610** frente a **0,1449** del bosque |
| Desempeño en la temporada de prueba | PR-AUC 0,1617; ROC-AUC 0,8251; Brier 0,0464; umbral 0,077; 3 278 alertas | PR-AUC **0,1586**; ROC-AUC **0,8161**; Brier **0,0495**; umbral **0,080**; **3 044** alertas |
| Baseline de climatología | PR-AUC 0,0526; Brier 0,0499; ROC-AUC 0,5000 | PR-AUC **0,0559**; Brier **0,0528**; ROC-AUC 0,5000 |
| Ventana de calibración | no la declaraba; la corrida anterior ajustaba el mapa sobre la ventana de validación, 2016-12-30 .. 2017-06-30 | el calendario de entrenamiento completo, **out of fold** (13 870 comuna-días, 766 con incendio, en 5 bloques de días consecutivos) |
| Calibración | Platt, `slope` 0,772201 e `intercept` −2,958920; media predicha de la prueba 0,0426 | Platt, `slope` **0,724236** e `intercept` **−2,951024**; media predicha de la prueba **0,0423** frente a una tasa observada de **5,59%**, dentro de `MEAN_TOLERANCE` 0,0200 |
| Umbrales por capacidad | `medium` 10% de los comuna-días, corte 0,1158; `high` 2%, corte 0,1671 | `medium` 10%, corte **0,1086**; `high` 2%, corte **0,1495** |
| Artefacto | `synthetic-provenance-rehearsal-v1` (`logistic`), sha256 `3c871f2aa24a4d764c21102c574c585a281f79f95380bfc9ee4fb63cb8fd53d9`, `data_hash` `d7e554de82158a4c25677a36d264f6b798354908fcb4934cfa05f9a7c270d397` | `synthetic-provenance-rehearsal-v1` (`logistic`), sha256 `a2eb5d3a2ee225b93e2f7918917c8ca9f37b4f34c37be560bff05d326eab0942`, `data_hash` `268a0137df0d418d5465c1b43485982269acc091428b1e6e6c860f375a4d3f58`, entrenado en `2026-11-29T00:00:00Z` |
| Procedencia | `synthetic: true`, `must_not_be_registered: true`, `must_not_be_activated: true` | **sin cambio**, más `servable_by_risk: false` en los propios bytes |

La ventana de calibración se movió con el panel: el mapa se ajusta sobre las puntuaciones **out-of-fold del calendario de entrenamiento** y no sobre su mitad final, porque esa media temporada aprendía la prevalencia de la cola mojada y la temporada de prueba la realizaba más alta. El reajuste no toca el ranking —PR-AUC y ROC-AUC se conservan— y el mapa sigue siendo monótono y ajustado sin que la temporada de prueba entre en la ventana.

**Qué no cambia.** La decisión del §4 sigue siendo la de este documento y no se reabre: **APROBADO** para el alcance del modelo sintético —generador y camino de ingeniería— y **NO aprobado** el desempeño sobre incendios reales. El artefacto **no** se registra en `models`, **no** se activa como el modelo real y **no** se despliega. El alcance del §1, la condición de reapertura del §6 y el historial de versiones no se tocan, y las tres filas `V1-F-02`, `V1-F-12` y `V1-F-13` siguen cerradas bajo el alcance sintético que fijó `L34`. Este addendum no cambia el resultado de la decisión: cambia la razón escrita con que se sostenía la reserva y las cifras con que se evidencia.

## 9. Addendum del 2026-11-30: las cifras del §8 quedan superadas por la corrección de la sequedad antecedente y por la guarda de activación

Este apartado se añade al final y no reescribe nada de lo anterior, por la misma razón que el §8 conserva el §2 y el §3: registran lo que regía cuando se escribieron. Lo que deja de regir se declara aquí, en un solo lugar, y se apunta a la entrada que lo registra: [`L37`](../tasks/v1-produccion.md) de `../tasks/v1-produccion.md`.

**Qué pasó.** Dos cambios, ninguno de los cuales toca la decisión del §4. Primero, la etiqueta dejó de usar el mes como sustituto de la sequedad: la propagación lee ahora la **sequedad antecedente real** —la precipitación acumulada de los **7 días previos**, la misma ventana que el panel publica como `precip_sum`, mediante un coeficiente negativo declarado (`antecedent_precip_coefficient_per_mm = -0,12`, centrado en 0,0 mm)— y el mes queda solo como la estación. Segundo, la **guarda de activación se aplica en el servicio**: una fila cuyos `metrics` almacenados declaran `must_not_be_activated` se rechaza con el `409 model_not_activatable` que ya existía, **antes de cualquier escritura**, y una declaración ilegible falla cerrada. El panel y el artefacto se regeneraron con los comandos que documenta `backend/training/README.md`, y ninguna cifra se editó a mano.

| Medida | §8, superado | Vigente desde `L37` |
| --- | --- | --- |
| Panel comuna-día | 27 740 comuna-días; 1 541 con incendio y 26 199 en calma; tasa observada 5,5552% | 27 740 comuna-días; **1 432** con incendio y **26 308** en calma; tasa observada **5,1622%** |
| Split | 13 870/766 en entrenamiento y 13 870/775 en prueba | **13 870/727** en entrenamiento (5,2415%) y **13 870/705** en prueba (5,08%) |
| Modelo elegido | `logistic`, PR-AUC 0,1610 frente a 0,1449 del bosque en la ventana de validación | `logistic`, PR-AUC **0,1623** frente a **0,1463** del bosque en la misma ventana |
| Desempeño en la temporada de prueba | PR-AUC 0,1586; ROC-AUC 0,8161; Brier 0,0495; umbral 0,080; 3 044 alertas | PR-AUC **0,1560**; ROC-AUC **0,8291**; Brier **0,0451**; umbral 0,080; **2 781** alertas |
| Baseline de climatología | PR-AUC 0,0559; Brier 0,0528; ROC-AUC 0,5000 | PR-AUC **0,0508**; Brier **0,0482**; ROC-AUC 0,5000 |
| Calibración | Platt sobre el calendario de entrenamiento out of fold (13 870 comuna-días, 766 con incendio); `slope` 0,724236 e `intercept` −2,951024; media predicha de la prueba 0,0423 | Platt sobre el mismo calendario out of fold (**13 870 comuna-días, 727 con incendio**, 5 bloques de días consecutivos, nunca la temporada de prueba); `slope` **0,7297** e `intercept` **−3,0098**; media predicha de la prueba **0,0389** frente a una tasa observada de **5,08%**, dentro de `MEAN_TOLERANCE` 0,0200 |
| Umbrales por capacidad | `medium` 10%, corte 0,1086; `high` 2%, corte 0,1495 | `medium` 10%, corte **0,1051** (1 387 comuna-días, precisión 0,1601); `high` 2%, corte **0,1430** (277, precisión 0,1949) |
| Artefacto | sha256 `a2eb5d3a2ee225b93e2f7918917c8ca9f37b4f34c37be560bff05d326eab0942`, `data_hash` `268a0137df0d418d5465c1b43485982269acc091428b1e6e6c860f375a4d3f58` | sha256 `ce979cf5ace541eaa051759179554012e78a549c126ca37836ffbdc0fe32e9e6`, `data_hash` `5e44ce22963015d5df4563793614c99112e7c228ebccd074ef90645fdbc2511f`, `trained_at` `2026-11-29T00:00:00Z`; `synthetic: true`, `must_not_be_registered: true`, `must_not_be_activated: true` y `servable_by_risk: false` **sin cambio** |

**La declaración de método, y por qué se escribe aquí.** El cambio de ventana de calibración se decidió **después de observar el error de la temporada reservada**, y esa temporada se usó para comparar el número de bloques y para elegir la ventana. Por eso «la calibración nunca se ajustó sobre la temporada de prueba» es verdadero y «la temporada de prueba no informó el diseño» no lo es; la redacción completa, con lo que sostiene cada frase, está en `L37`. El §8 describe el movimiento de la ventana sin declarar qué se miró para decidirlo, y esta es la frase que lo declara.

**Qué no cambia.** La decisión del §4 sigue siendo la de este documento y no se reabre: **APROBADO** para el alcance del modelo sintético —generador y camino de ingeniería— y **NO aprobado** el desempeño sobre incendios reales. El artefacto **no** se registra en `models`, **no** se activa como el modelo real y **no** se despliega. El alcance del §1, la condición de reapertura del §6 y el historial de versiones no se tocan, y `V1-F-02`, `V1-F-12` y `V1-F-13` siguen cerradas bajo el alcance sintético que fijó `L34`.

**Qué queda abierto.** Ninguna cifra de este documento se ha comparado con un incendio observado. Y el rechazo de la activación está probado contra la interfaz de transacción, no contra un PostgreSQL vivo: `TEST_DATABASE_URL` no está definida en este entorno, así que las pruebas contra base de datos se omiten.

