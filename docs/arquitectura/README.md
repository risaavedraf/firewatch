# Arquitectura — mapa arc42 y límites

La arquitectura de FireWatch se describe en el informe final y en `backend/docs/`; este directorio no guarda copias, guarda el mapa. Si un dato de aquí y un documento de origen difieren, manda el origen y hay que corregir este archivo.

**Regla de lectura.** «Documentado» no es «desplegado»: el repositorio distingue arquitectura definida, componentes probados en local y cloud pendiente. Esa distinción es parte del contenido, no una nota al pie.

## Vistas C4

| Vista | Figura | Dónde | Qué acredita |
| --- | --- | --- | --- |
| C4 nivel 1 · Contexto | Figura 1 | Informe, página 6, §3.1 | Límite lógico del sistema y sus actores. Ni el modelo predictivo activo ni GKE están acreditados al corte |
| C4 nivel 2 · Contenedores | Figura 2 | Informe, página 7, §5.1 | Módulos documentados: React, Gateway, Jobs, Risk, Prevention, inferencia Go, PostgreSQL/PostGIS y RabbitMQ |
| C4 nivel 3 · Componentes | Figura 3 | Informe, página 8, §5.2 | Componentes de interfaz, riesgo y prevención. Los datos sintéticos limitan el significado de los resultados |
| C4 nivel 4 · Código | Sin figura | Informe, página 8, §5.3 | No aplica: el detalle de clases y paquetes no aporta a esta lectura; la decisión está documentada |
| Secuencia de consulta | Figura 4 | Informe, página 9, §6.3 | Consulta autenticada → React → Gateway → Risk → clasificación; el modelo predictivo activo no está acreditado |

El inventario con formato, tamaño y fuente de cada figura está en [`../diagramas/README.md`](../diagramas/README.md). La única fuente de diagrama que se versiona como texto es el modelo de dominio Mermaid de [`backend/docs/domain-model.md`](../../backend/docs/domain-model.md).

## Mapa arc42

| arc42 | Documento de origen | Estado al 2026-12-01 |
| --- | --- | --- |
| 1. Introducción y objetivos | Informe §1; [`README.md`](../../README.md) | Documentado |
| 2. Restricciones | Informe §2; [`backend/docs/architecture.md`](../../backend/docs/architecture.md) | Documentado; costos y seguridad productiva pendientes |
| 3. Contexto y alcance | Informe §3; figuras 1 y 4 | Documentado; fuente meteorológica real no configurada |
| 4. Estrategia de solución | Informe §4; [`odd/entrega/acta-cierre.md`](../../odd/entrega/acta-cierre.md) | Documentado; GKE sin aprovisionar |
| 5. Bloques de construcción | Informe §5; [`backend/docs/domain-model.md`](../../backend/docs/domain-model.md) y [`backend/docs/code-explanation/`](../../backend/docs/code-explanation/) | Implementado en local |
| 6. Vista de ejecución | Informe §6; [`backend/docs/scheduler-publication.md`](../../backend/docs/scheduler-publication.md), [`backend/docs/model-activation.md`](../../backend/docs/model-activation.md) | Implementado en local con datos sintéticos |
| 7. Vista de despliegue | Informe §7; [`backend/deploy/k8s/README.md`](../../backend/deploy/k8s/README.md) y [`overlays/pitch/README.md`](../../backend/deploy/k8s/overlays/pitch/README.md) | Overlay `pitch` desplegado el 2026-11-30; GKE y `overlays/delivery` pendientes |
| 8. Conceptos transversales | Informe §8; [`odd/security/`](../../odd/security/), [`backend/docs/observability-measurement.md`](../../backend/docs/observability-measurement.md) | Parcial: seguridad productiva no certificada y Alertmanager sin configurar |
| 9. Decisiones de arquitectura | Informe §9; [`odd/entrega/acta-cierre.md`](../../odd/entrega/acta-cierre.md) | Documentado |
| 10. Requisitos de calidad | Informe §10; [`backend/docs/verification.md`](../../backend/docs/verification.md), [`../evidencias/README.md`](../evidencias/README.md) | Parcial: diez casos registrados, no repetidos en esta versión |
| 11. Riesgos y deuda técnica | Informe §11; [`odd/tasks/v1-produccion.md`](../../odd/tasks/v1-produccion.md) | Documentado |
| 12. Glosario | Informe §12 | Documentado |
| 13. Modelo IA y resultados | Informe §6.1 y §10.4; [`odd/entrega/informe-datos-y-modelo.md`](../../odd/entrega/informe-datos-y-modelo.md) | Ensayo con datos sintéticos; ningún candidato cumple el criterio conjunto |
| 14. Resultados, costos y continuidad | Informe §7.4 y §13; [`odd/tasks/gcp-gke-delivery.md`](../../odd/tasks/gcp-gke-delivery.md) | Parcial: costos estimados, no cotizados en GKE |
| 15. Referencias y uso de IA | Informe §14 | Documentado |

El mapeo completo de entregables, con sus estados y pendientes, está en [`docs/README.md`](../README.md).

## Límites que el lector debe retener

- **El modelo activo de la demo es una regla, no un predictor validado.** La pila local usa `firewatch-rule-v2`; el ensayo `delivered-data-rehearsal-v1` no es registrable y no hay candidato aprobado, activo y servible por Risk.
- **Los datos son sintéticos.** La etiqueta acumulada regional no identifica incendios por comuna y no existe meteorología diaria.
- **GKE no se ejecutó.** Hay manifiestos, overlay y runbook preparados; no hay clúster, registry ni proyecto provisionado.
- **El overlay `pitch` es demostración, no producción.** Está documentado como «not the production path» en [`backend/deploy/k8s/README.md`](../../backend/deploy/k8s/README.md) y la aprobación Go/No-Go de producción sigue abierta.
- **Las métricas de rendimiento son de una corrida local de middleware.** Valen como evidencia acotada, no como SLO ni capacidad.

## Verificación

```sh
pdftotext -f 6 -l 9 -enc UTF-8 ../Informe_Final_FireWatch_ITY1102.pdf - | grep -E "C4|Figura [1-4]"
```

Debe imprimir las cuatro vistas C4 y la secuencia, cada una con su número de figura. El detalle de qué mide cada evidencia está en [`../evidencias/README.md`](../evidencias/README.md).
