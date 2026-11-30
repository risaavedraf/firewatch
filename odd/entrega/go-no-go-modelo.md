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
