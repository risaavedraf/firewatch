# Servir el modelo entrenado en la VM del pitch — activación real y lectura honesta

**Qué es:** documento ODD para que el servicio `risk` de la VM del pitch clasifique con el modelo que la VM ya sirve (`synthetic-provenance-rehearsal-v1`, montado por `inference`) en vez de con la regla académica, y para que la ficha «REGISTRO Y LOTE» deje de reportar la regla como si fuera el modelo en uso.
**Estado:** abierto — 2026-11-30, entrada única. El pedido se repitió seis veces; este documento es la primera vez que se escribe como tarea.
**Alcance:** overlay `pitch` y la ficha del frontend. No toca Compose local ni el camino de producción.

## Specs

**S1 — el pedido, textual del usuario.** «SIRVE EL PUTO MODELO A LA VM | SEXTA VEZ QUE TE LO PIDO». El modelo debe quedar sirviendo en la VM tras el despliegue, no solo montado como ConfigMap.

**S2 — el camino de entrega, textual del usuario.** «el modelo no se subió a la vm | se usó el cd y funcionó todo bien a la primera». La vía es el CD del repositorio: el artefacto y su selección viajan en el árbol desplegado, no en un paso manual sobre la VM.

**S3 — el síntoma, textual del usuario.** «registro y lote sigue mostrando» + captura con badge `NO DECLARADO`, `Versión activa (registro) = academic-rule-v1`, `Versión del último lote = academic-rule-v1`.

**S4 — la corrección de hecho, textual del usuario.** «el modelo se sirve en la VM». El artefacto del modelo sí está montado y el servicio `inference` sí lo sirve; lo que falta es que el clasificador activo sea ese modelo y que la ficha lo diga.

**S5 — la ficha no inventa.** Cuando un dato no se puede leer, la ficha dice que no se pudo leer; nunca presenta una versión como activa si el servicio no la declara, ni supone una marca sintética ausente.

## Tasks

| ID | Qué | Specs | Ruta | Commit |
| --- | --- | --- | --- | --- |
| T1 | El overlay `pitch` selecciona el modelo servido como clasificador de `risk` (`MODEL_ID`), sin cambiar el comportamiento local ni el de Compose. | S1, S4 | writer | — |
| T2 | La ficha «REGISTRO Y LOTE» reporta el modelo en uso que el servicio declara (`effective`) y su marca sintética, y distingue registro, modelo en uso y clasificador del lote. | S3, S5 | writer | — |
| T3 | Contratos y documentos: la prueba de render del overlay, el README de k8s y la documentación de operación describen el modelo servido y su selección. | S1, S2 | writer | — |
| T4 | Evidencia: las pruebas del overlay y del frontend en verde, y entrega del commit para que el CD lo despliegue. | S1, S2 | coordinator | — |

## Hechos que sostienen las tareas

- `backend/services/risk/cmd/server/main.go:369-371`: sin `MODEL_ID`, el arranque cae a `classify.AcademicRuleV1ID`.
- `backend/deploy/k8s/base/config.yaml:5-31` y el parche `overlays/pitch/kustomization.yaml:49-56` no definen `MODEL_ID`: por eso la VM sirve la regla.
- `backend/services/risk/internal/classify/inference.go:61`: `inferenceVersions` incluye `synthetic-provenance-rehearsal-v1`, es decir, el clasificador del modelo servido está compilado y enruta a `inference`.
- `backend/deploy/k8s/bootstrap-secrets.sh:800` monta `services/inference/testdata/synthetic-demonstration-v1.json`, cuyo `version` es `synthetic-provenance-rehearsal-v1`: el artefacto que la VM sirve es ese.
- `backend/deploy/k8s/base/inference.yaml:70,115-121`: el artefacto llega montado en `/models/logistic.json`, no dentro de la imagen.
- Arranque del servicio de inferencia: `backend/services/inference/cmd/server/main.go:63,124-128` — sin artefacto no arranca; no hay modelo por defecto.

## Log

- **L1** — «registro y lote sigue mostrando C:\Users\rikar\AppData\Local\Temp\orca-paste-1796082110322-09c931e5-be6a-4131-b69e-6eb8016a2629.png | el modelo no se subió a la vm | se usó el cd y funcionó todo bien a la primera».
- **L2** — captura `orca-paste-1796082221809-…png`: «Cómo lo calculó la regla / Puntaje ponderado 0.485 sobre 1.000, en la banda medio» y «Política informada: academic-rule-v1 · hash informado (no verificado): e17aaa…».
- **L3** — «no | SIRVE EL PUTO MODELO A LA VM SEXTA VEZ QUE TE LO PIDO».
- **L4** — El arnés bloqueó la lectura de `backend/.env`, así que el coordinador no pudo autenticarse contra la API desplegada; la única lectura en vivo fue `401` sin token y el bundle público de Pages, que está al día. La verificación del estado servido queda en manos del CD y de las pruebas, no de una suposición.
