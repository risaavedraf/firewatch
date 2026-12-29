# Entrega final ITY1102 — índice de `docs/`

Este directorio es el índice documental de la entrega final de FireWatch: reúne el informe, la arquitectura, los diagramas y las evidencias que el instructivo `Referencias/01_Instructivo_Entrega_Final_Integrada_ITY1102.pdf` pide, y dice qué está versionado, qué existe solo en esta máquina y qué falta. No reemplaza a [`LINKS_PROYECTO.md`](../LINKS_PROYECTO.md), que centraliza los accesos al sistema.

**Estado al 2026-12-01, corregido en esta revisión documental.** El pitch (1:58), el manual de usuario (3:22) y la cápsula técnica (9:55) están grabados y compartidos en la [carpeta de Drive](https://drive.google.com/drive/folders/1i5wACND4CYErL6CDnh1NGR2cSCif5oX2?usp=sharing). Las copias locales en `videos/` no están versionadas y solo se verificó la duración, no el contenido. El informe [`Informe_Final_FireWatch_ITY1102.pdf`](Informe_Final_FireWatch_ITY1102.pdf) está versionado en `docs/` (commit `b78cb18`). Su nombre sigue sin ser el del §9 (`docs/Informe_Tecnico_Final.pdf`).

## Camino rápido

1. Abre el informe: [`Informe_Final_FireWatch_ITY1102.pdf`](Informe_Final_FireWatch_ITY1102.pdf). Son 15 páginas; el Anexo A, en la última, registra el estado de las cápsulas.
2. Mira los tres videos en la [carpeta compartida de Drive](https://drive.google.com/drive/folders/1i5wACND4CYErL6CDnh1NGR2cSCif5oX2?usp=sharing): `Firewatch-pitch.mp4`, `Firewatch-manual_de_usuario.mp4` y `Firewatch-capsula_tecnica.mp4`.
3. Revisa los accesos del sistema y los pendientes declarados: [`LINKS_PROYECTO.md`](../LINKS_PROYECTO.md).
4. Para revisar la cápsula técnica, parte por el guion [`presentaciones/capsula-tecnica.md`](presentaciones/capsula-tecnica.md) y la PPT de apoyo [`PPT_Capsula_Tecnica.pdf`](../presentacion_capsula/PPT_Capsula_Tecnica.pdf).

## Cómo leer los estados

| Estado | Significado |
| --- | --- |
| **Versionado** | El archivo está en Git y se puede verificar con un comando del repositorio. |
| **Local** | El archivo existe en esta máquina, pero no se agregó a Git ni se publicó: un clon del repositorio no lo contiene. |
| **Compartido (Drive)** | El archivo está en la carpeta compartida; la copia local no está versionada y la reproducción desde la carpeta no se verificó. |
| **Citado, no re-verificado** | Se apoya en evidencia registrada antes del 2026-12-01; esta pasada no repitió la comprobación. |

## Entregables obligatorios del instructivo (§2)

| # | Entregable | Dónde está | Estado | Qué falta |
| --- | --- | --- | --- | --- |
| 1 | Sistema final funcionando | `https://firewatch-pitch.pages.dev/` (aplicación) y `https://api.34-176-126-138.sslip.io` (API), entorno de demostración desplegado el 2026-11-30; pila local en [`README.md`](../README.md) | Citado, no re-verificado | Repetir el recorrido completo el día de la presentación. Las corridas y el estado de los accesos están en [`LINKS_PROYECTO.md`](../LINKS_PROYECTO.md) §2 y §5; las credenciales de demostración no están en el repositorio (P1) |
| 2 | Informe Técnico Final Integrado | [`Informe_Final_FireWatch_ITY1102.pdf`](Informe_Final_FireWatch_ITY1102.pdf), 15 páginas | Versionado | §9 lo nombra `docs/Informe_Tecnico_Final.pdf` y este archivo usa otro nombre |
| 3 | Repositorio GitHub final | [`github.com/risaavedraf/firewatch`](https://github.com/risaavedraf/firewatch) | Versionado | — |
| 4 | Cápsula Técnica Integrada (8–10 min) | [Carpeta compartida (Drive)](https://drive.google.com/drive/folders/1i5wACND4CYErL6CDnh1NGR2cSCif5oX2?usp=sharing) — `Firewatch-capsula_tecnica.mp4`; la copia local en `videos/` no está versionada | Compartido (Drive) | Contenido no auditado y reproducción desde la carpeta no verificada; la PPT no reemplaza el video |
| 5 | Pitch ejecutivo (máximo 2 min) | [Carpeta compartida (Drive)](https://drive.google.com/drive/folders/1i5wACND4CYErL6CDnh1NGR2cSCif5oX2?usp=sharing) — `Firewatch-pitch.mp4`; la copia local en `videos/` no está versionada | Compartido (Drive) | Contenido no auditado y reproducción no verificada |
| 6 | Cápsula Manual de Usuario (3–5 min) | [Carpeta compartida (Drive)](https://drive.google.com/drive/folders/1i5wACND4CYErL6CDnh1NGR2cSCif5oX2?usp=sharing) — `Firewatch-manual_de_usuario.mp4`; la copia local en `videos/` no está versionada | Compartido (Drive) | Contenido no auditado y reproducción no verificada |
| 7 | Documento de enlaces | [`LINKS_PROYECTO.md`](../LINKS_PROYECTO.md) | Versionado | Completar P1 y P2 cuando existan. P3 es una limitación declarada. P7 queda solo como alineación opcional al nombre del §9: el informe ya está versionado |

## Cápsulas: grabadas y compartidas en Drive

| Cápsula | Archivo | Duración | Tamaño | Estado |
| --- | --- | --- | --- | --- |
| Pitch ejecutivo | Drive: `Firewatch-pitch.mp4` (copia local no versionada) | 1:58 (117,684 s) | 116.296.756 B (111 MiB) | Grabada; compartida |
| Manual de usuario | Drive: `Firewatch-manual_de_usuario.mp4` (copia local no versionada) | 3:22 (201,802 s) | 127.677.405 B (122 MiB) | Grabada; compartida |
| Cápsula técnica | Drive: `Firewatch-capsula_tecnica.mp4` (copia local no versionada) | 9:55 (595,033 s) | 243.273.628 B (232 MiB) | Grabada; compartida |

Las tres están en la [carpeta compartida de Drive](https://drive.google.com/drive/folders/1i5wACND4CYErL6CDnh1NGR2cSCif5oX2?usp=sharing); el listado sin sesión muestra los tres nombres y la reproducción desde la carpeta no se verificó. Los archivos de la tabla son los locales, que no están versionados.

El pitch y el manual son 1920×1080; la cápsula, 1280×720. Los tres son HEVC con audio AAC. Cinco cosas que conviene no confundir:

- **Están compartidos, no versionados.** Las copias locales viven en `videos/` sin `git add` y superan los 100 MiB cada una; la carpeta de Drive es el acceso principal y los archivos locales no se versionan ni se publican desde aquí.
- **Los nombres no son los del §9.** El instructivo prescribe `videos/Pitch_2_Minutos.mp4`, `videos/Manual_Usuario.mp4` y `videos/Capsula_Tecnica.mp4`; los archivos grabados y compartidos usan otro nombre y no se renombraron.
- **La duración acredita el límite, no el contenido.** El pitch (1:58), el manual (3:22) y la cápsula (9:55) caen dentro de sus ventanas, pero no se auditó que cubran los puntos de §6–§8 ni se verificó la reproducción desde la carpeta.
- **La cápsula existe y no reemplaza a la PPT.** El video de 9:55 está en la carpeta compartida; la PPT [`PPT_Capsula_Tecnica.pdf`](../presentacion_capsula/PPT_Capsula_Tecnica.pdf) sigue siendo apoyo de la explicación, no el video.
- **El informe ya lo dice.** El Anexo A, en la página 15, cambió los tres «Listo» con la frase «Un mismo video… servirá para…» por el estado real: pitch, manual y cápsula grabados y compartidos en Drive, con la URL de la carpeta. Las páginas 1–14 no se tocaron.

## Mapa arc42 → documentos

El informe numera sus secciones 1–14 y agrega el Anexo A; el instructivo enumera 15 secciones y agrupa el modelo y los resultados en §13–§14. La tabla mapea por contenido.

| arc42 | Dónde se responde | Documento de apoyo |
| --- | --- | --- |
| 1. Introducción y objetivos | Informe §1 | [`README.md`](../README.md), [`odd/requerimientos-producto-mandante.md`](../odd/requerimientos-producto-mandante.md) |
| 2. Restricciones | Informe §2 | [`backend/docs/architecture.md`](../backend/docs/architecture.md) |
| 3. Contexto y alcance | Informe §3 (figura 1) | [`backend/docs/architecture.md`](../backend/docs/architecture.md) |
| 4. Estrategia de solución | Informe §4 | [`odd/entrega/acta-cierre.md`](../odd/entrega/acta-cierre.md) |
| 5. Bloques de construcción | Informe §5 (figuras 2 y 3) | [`backend/docs/domain-model.md`](../backend/docs/domain-model.md), [`backend/docs/code-explanation/`](../backend/docs/code-explanation/) |
| 6. Vista de ejecución | Informe §6 (figura 4) | [`backend/docs/scheduler-publication.md`](../backend/docs/scheduler-publication.md), [`backend/docs/model-activation.md`](../backend/docs/model-activation.md) |
| 7. Vista de despliegue | Informe §7 | [`backend/deploy/k8s/README.md`](../backend/deploy/k8s/README.md), [`overlays/pitch/README.md`](../backend/deploy/k8s/overlays/pitch/README.md) |
| 8. Conceptos transversales | Informe §8 | [`odd/security/`](../odd/security/), [`backend/docs/observability-measurement.md`](../backend/docs/observability-measurement.md) |
| 9. Decisiones de arquitectura | Informe §9 | [`odd/entrega/acta-cierre.md`](../odd/entrega/acta-cierre.md), [`odd/entrega/go-no-go.md`](../odd/entrega/go-no-go.md) |
| 10. Requisitos de calidad | Informe §10 | [`backend/docs/verification.md`](../backend/docs/verification.md), [`evidencias/README.md`](evidencias/README.md) |
| 11. Riesgos y deuda técnica | Informe §11 | [`odd/tasks/v1-produccion.md`](../odd/tasks/v1-produccion.md), [`LINKS_PROYECTO.md`](../LINKS_PROYECTO.md) §5 |
| 12. Glosario | Informe §12 | — |
| 13. Modelo IA y resultados | Informe §6.1 y §10.4 | [`odd/entrega/informe-datos-y-modelo.md`](../odd/entrega/informe-datos-y-modelo.md), [`PROVENANCE.md`](../backend/training/tests/fixtures/delivered/PROVENANCE.md) |
| 14. Resultados, costos y continuidad | Informe §7.4 y §13 | [`odd/tasks/gcp-gke-delivery.md`](../odd/tasks/gcp-gke-delivery.md) |
| 15. Referencias y uso de IA | Informe §14 | — |

## Qué hay en cada carpeta

| Ruta | Contenido |
| --- | --- |
| [`arquitectura/README.md`](arquitectura/README.md) | Mapa arc42, vistas C4 y los límites que el lector debe retener |
| [`diagramas/README.md`](diagramas/README.md) | Inventario de figuras, su ubicación exacta y su fuente |
| [`evidencias/README.md`](evidencias/README.md) | Qué acredita cada evidencia, con fecha y límite, incluido el mapa de los bloques de la cápsula |
| [`presentaciones/`](presentaciones/) | Guiones de pitch, manual, cápsula y presentación del 01-12 |
| [`Informe_Final_FireWatch_ITY1102.pdf`](Informe_Final_FireWatch_ITY1102.pdf) | Informe técnico final integrado (versionado; el nombre no es el del §9) |

## Verificación reproducible

Desde la raíz del repositorio:

```sh
pdftotext -f 15 -l 15 -enc UTF-8 docs/Informe_Final_FireWatch_ITY1102.pdf - | grep -E "Grabado; compartido|9:55|drive.google.com"
ffprobe -v error -show_entries format=duration -of csv=p=0 videos/Firewatch-capsula_tecnica.mp4
ffprobe -v error -show_entries format=duration -of csv=p=0 videos/Firewatch-pitch.mp4
ffprobe -v error -show_entries format=duration -of csv=p=0 videos/Firewatch-manual_de_usuario.mp4
python -B odd/tools/check_md_links.py
```

La primera línea muestra `Grabado; compartido` tres veces, una por fila; las líneas siguientes contienen `9:55` y la URL de Drive. Las tres órdenes de `ffprobe` responden `595.033333`, `117.684233` y `201.801600`. La última cierra con `BROKEN: 0`.

## Pendientes antes de entregar

- [ ] Verificar la reproducción de los tres videos desde la carpeta compartida y revisar su contenido antes de la presentación: el listado sin sesión se comprobó, la reproducción no.
- [ ] El informe ya está versionado como `docs/Informe_Final_FireWatch_ITY1102.pdf`. Queda decidir si se alinea al nombre que pide §9 (`docs/Informe_Tecnico_Final.pdf`).
- [ ] Repetir los diez casos de prueba del §10.1 si la defensa los exige: el informe declara que no se repitieron en esta versión.
