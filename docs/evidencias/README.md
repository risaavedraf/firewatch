# Evidencias — qué acredita cada cosa

Este directorio ordena la evidencia del proyecto por afirmación, no por archivo: qué se midió, cuándo, en qué entorno y qué no prueba. La regla del instructivo §12 es la que manda: no declarar como resultado una meta, no declarar como implementado lo que solo está diseñado, y distinguir local, cloud, simulado y productivo.

**Estado al 2026-12-01.** Hay evidencia local de pruebas, rendimiento de middleware, monitoreo y una restauración de base de datos. No hay evidencia de GKE, ni de un modelo entrenado con datos reales, ni de p95/p99 end-to-end, ni de notificación externa de alertas.

## Evidencia registrada

| Qué acredita | Documento | Registra | Fecha | Límite |
| --- | --- | --- | --- | --- |
| Pruebas y verificaciones del backend | [`backend/docs/verification.md`](../../backend/docs/verification.md) | `go test`, `go vet`, integración PostgreSQL/PostGIS, `smoke.py --resilience`, `govulncheck`, Trivy, kubeconform, contrato OpenAPI, `up` de Prometheus | 2026-10-06 y refrescos al 2026-11-28 | No se repitió en esta versión; nada de eso se ejecutó en GKE |
| Rendimiento de middleware | [`backend/docs/observability-measurement.md`](../../backend/docs/observability-measurement.md) | 8.382 solicitudes en dos corridas, p50 ≤ 2,5 ms, p95 ≤ 4,75 ms, 0 respuestas 5xx, memoria, goroutines y CPU por servicio | 2026-11-09 | Una corrida en Compose; las rutas autenticadas respondieron `401`, así que mide middleware, no el camino de negocio. No hay p99 ni throughput end-to-end |
| Alertas y observabilidad | [`backend/deploy/local/`](../../backend/deploy/local/) y `promtool` documentado en el mismo informe de observabilidad | Reglas válidas y una alerta DLQ disparada en local con mensajes malformados | 2026-11-09 | No hay Alertmanager ni notificación externa; no se observó el cruce de umbral de errores |
| Restauración de base de datos | [`backend/docs/db-backup-restore.md`](../../backend/docs/db-backup-restore.md) | Simulacro local: dump 0,594 s, recuperación total 12,859 s, contra RPO 900 s y RTO 3600 s | Registrado en el documento | Mecánica en una máquina, no en el clúster; Cloud Storage y el CronJob de GKE siguen abiertos |
| Modelo y datos | [`odd/entrega/informe-datos-y-modelo.md`](../../odd/entrega/informe-datos-y-modelo.md) y [`PROVENANCE.md`](../../backend/training/tests/fixtures/delivered/PROVENANCE.md) | Procedencia de los CSV, corrida experimental, métricas comparadas | Corrida del 2026-11-06 | Ensayo con datos sintéticos: ningún candidato cumple el criterio conjunto; no es un modelo activo |
| Prevención y revisión humana | [`backend/docs/preventive-evidence.md`](../../backend/docs/preventive-evidence.md) | Contrato de evidencia, criterio de suficiencia y decisión humana atribuible | Documentado | Describe el contrato implementado; no acredita inspecciones reales |
| Verificación sintética | [`backend/docs/synthetic-verification.md`](../../backend/docs/synthetic-verification.md) | Arnés reproducible del flujo sintético, separado de `smoke.py` | Documentado | No valida riesgo real ni sustituye ground truth |
| Cierre de checks de gobernanza | [`backend/docs/checklist-evidence-u1.md`](../../backend/docs/checklist-evidence-u1.md), [`u2-u3`](../../backend/docs/checklist-evidence-u2-u3.md), [`u4`](../../backend/docs/checklist-evidence-u4.md), [`u5`](../../backend/docs/checklist-evidence-u5.md) | Qué IDs de `Referencias/tareas_verificacion_implementacion_IA.md` tienen evidencia | Al 2026-11 | Una prueba que pasa no marca una casilla; cada registro declara cuántas quedan sin marcar |
| CI/CD | [`.github/workflows/`](../../.github/workflows/) | Un workflow por servicio más `frontend.yml`, `training.yml`, `integration.yml`, `pitch-main-ci.yml`, `pitch-vm-cd.yml` y `pitch-pages-cd.yml` | Al 2026-11-30 | La evidencia de las corridas está en [`LINKS_PROYECTO.md`](../../LINKS_PROYECTO.md); no se reejecutó CI en esta pasada |
| Despliegue del pitch | [`backend/deploy/k8s/overlays/pitch/CD.md`](../../backend/deploy/k8s/overlays/pitch/CD.md) | Despliegue en una VM con `kind` y Caddy; Pages publicando el mismo SHA | 2026-11-30 | Es el entorno de demostración, no producción; GKE sigue sin aprovisionar |

## Los diez casos de prueba (§10.1)

El informe declara diez casos con su estado de evidencia y advierte que no se repitieron para esa versión. Se resumen aquí para que la defensa no los confunda con pruebas recién ejecutadas.

| # | Caso | Estado que declara el informe |
| --- | --- | --- |
| 1 | Build y análisis estático de inferencia | Registrado en documentación, no repetido |
| 2 | Endpoints `/health` y `/metrics` | Implementados; ejecución individual no descrita |
| 3 | Timeout o error de inferencia | Comportamiento en código; integración no reejecutada |
| 4 | Alerta DLQ | Ejercicio local reportado; sin ruta externa |
| 5 | HPA del Gateway | Local 2→6→2 con objetivo artificial de 1 % |
| 6 | Imagen por digest | Evidencia local; registry cloud pendiente |
| 7 | TLS/Ingress | Evidencia local; GKE no ejecutado |
| 8 | NetworkPolicy | Criterio escrito, no ejecutado |
| 9 | Backup/restore | Simulacro local; RPO/RTO no medidos en clúster |
| 10 | Exportación CSV | Existe en `dev`; aceptación formal pendiente |

## Bloques de la cápsula técnica (§6)

Esta es la lista de evidencia que la cápsula debe mostrar, con el lugar donde vive hoy. Si un bloque no tiene evidencia real, el video debe decirlo: no se puede sustituir con una diapositiva.

| Bloque | Evidencia disponible | Límite que hay que decir en voz alta |
| --- | --- | --- |
| 1. Arquitectura final | Informe §3–§5 y figuras 1–3; [`../arquitectura/README.md`](../arquitectura/README.md) | Las figuras son arquitectura documentada; GKE no está acreditado |
| 2. Infraestructura y AIaaS | [`backend/deploy/k8s/README.md`](../../backend/deploy/k8s/README.md), [`overlays/pitch/README.md`](../../backend/deploy/k8s/overlays/pitch/README.md); informe §4.2 | No se usa AIaaS ni LLM externo en el flujo de riesgo; el destino GKE está preparado, no ejecutado |
| 3. Modelo IA y datos | [`odd/entrega/informe-datos-y-modelo.md`](../../odd/entrega/informe-datos-y-modelo.md), [`PROVENANCE.md`](../../backend/training/tests/fixtures/delivered/PROVENANCE.md) | Datos sintéticos; sin meteorología diaria ni etiqueta por comuna |
| 4. Métricas del modelo | Informe §10.4: logística PR-AUC 0,1801, Brier 0,1754; climatología PR-AUC 0,1766, Brier 0,0952; bosque con recall 0 | Ningún candidato cumple el criterio conjunto; no hay modelo activo |
| 5. API REST e integración | [`firewatch-v1.yaml`](../../backend/contracts/openapi/firewatch-v1.yaml) e [`inference-v1.yaml`](../../backend/contracts/openapi/inference-v1.yaml) | Los contratos son archivos; no hay Swagger UI servida (P2) |
| 6. Testing | Informe §10.1; [`verification.md`](../../backend/docs/verification.md); [`frontend/tests/`](../../frontend/tests/) y las suites por servicio | Diez casos registrados; no todos se reejecutaron, y ninguno en GKE |
| 7. Rendimiento | [`observability-measurement.md`](../../backend/docs/observability-measurement.md); [`k6-risk.js`](../../backend/deploy/load/k6-risk.js) | p50/p95 de middleware, sin p99 ni carga end-to-end; el script k6 es una herramienta, no una medición |
| 8. Seguridad | [`odd/security/`](../../odd/security/), informe §8.1; pruebas de handshake TLS en una rama de trabajo de hardening, aún no fusionada | La seguridad productiva no está certificada; NetworkPolicy no se ejecutó |
| 9. Monitoreo | Paneles y reglas en [`backend/deploy/local/`](../../backend/deploy/local/) y en el overlay `pitch`; [`LINKS_PROYECTO.md`](../../LINKS_PROYECTO.md) §2 | El dashboard desplegado no se observó respondiendo (P3); no hay Alertmanager |
| 10. CI/CD y despliegue | [`.github/workflows/`](../../.github/workflows/); [`CD.md`](../../backend/deploy/k8s/overlays/pitch/CD.md); corridas 46493135119 y 46494049854 del 2026-11-30 | La ruta GKE está documentada, no ejecutada |
| 11. Costos, escalabilidad y disponibilidad | Informe §7.4; HPA en [`backend/deploy/k8s/base/`](../../backend/deploy/k8s/base/) | Costo estimado para OCI/Kubernetes, no cotizado en GKE; RPO/RTO objetivos |
| 12. Cierre técnico | Informe §11 y §13; [`LINKS_PROYECTO.md`](../../LINKS_PROYECTO.md) §5 | La tabla Implementado/Probado/Pendiente debe leerse con esas tres columnas separadas |

## Lo que no está acreditado

- Un clúster GKE desplegado, con IAM, registry, buckets y red verificados.
- Un modelo predictivo comunal validado con datos reales, o métricas de exactitud, precisión, recall o F1 del modelo activo.
- p99, throughput end-to-end, CPU/RAM bajo carga acordada o disponibilidad medida.
- RPO/RTO medidos en el clúster (solo el simulacro local).
- Notificación externa de alertas y observación del dashboard desplegado.
- Contenido de la cápsula técnica: el video está grabado (9:55) y compartido en la carpeta de Drive, pero su contenido no se auditó.

## Cómo reproducir

Cada documento de evidencia trae sus comandos. Los dos que no requieren servicios son:

```sh
python -B odd/tools/check_md_links.py
cd backend && go vet ./... && go test ./services/risk/...
```

El primero valida enlaces relativos del repositorio; el segundo compila y prueba el servicio de riesgo, y requiere Go. Las suites con PostgreSQL/PostGIS y el simulacro de restauración necesitan Docker y se describen en [`backend/docs/verification.md`](../../backend/docs/verification.md) y [`backend/docs/db-backup-restore.md`](../../backend/docs/db-backup-restore.md).

Ninguno de estos comandos se ejecutó para escribir este índice: la evidencia que se cita es la que ya estaba registrada en los documentos enlazados.

Índice de entrega: [`docs/README.md`](../README.md).
