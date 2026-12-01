# Prometheus y Grafana en la VM del pitch — observabilidad dentro del clúster kind

**Qué es:** documento ODD para que el clúster `kind` de la VM del pitch corra Prometheus y Grafana, con Grafana en una URL pública del mismo borde que sirve `api.` y `auth.` y Prometheus solo dentro del clúster, de modo que el panel `firewatch-overview` muestre métricas reales durante la presentación.
**Estado:** abierto — 2026-12-01. Pedido del usuario con fecha límite: la presentación es mañana.
**Alcance:** overlay `pitch` y la ruta de bootstrap de secretos que ese overlay ya usa. No toca Compose local ni el overlay `delivery`.

## Specs

**S1 — el pedido, textual.** «yo necesito que la vm monte grafana y prometheus, haz eso ahora si está la vm encendida y funcionando». Grafana y Prometheus deben quedar corriendo en el clúster de la VM, no solo escritos en el repositorio.

**S2 — la vía de entrega, textual.** «no puedes simplemente modificar el repo, lo subimos al main en git y ya?». La vía es el repositorio: los manifiestos entran al overlay `pitch`, llegan a `main` y el CD del repositorio los despliega en la VM. No hay paso manual sobre la VM salvo verificar.

**S3 — el acceso, textual del usuario que lo va a presentar.** «solo necesito que se despliegue grafana y prometheus y poder acceder desde un link a ellos». El usuario supersede el «reachable via SSH tunnel» de L1: Grafana se abre en una URL pública con el mismo borde que ya sirve `api.` y `auth.`, y esa URL es el entregable.

**S11 — el borde, y qué no se publica.** El mecanismo es el que ya está en pie: `kind-config.yaml` publica ingress-nginx solo en `127.0.0.1:8443` de la VM, y Caddy en el host termina TLS con Let's Encrypt y enruta por host (`Caddyfile`: `reverse_proxy https://127.0.0.1:8443` con `header_up Host {host}`). Se agrega un host `grafana.<ip>.sslip.io` con un Ingress que apunta a `grafana:3000`. No se abre ningún puerto nuevo ni ninguna regla nueva de Security Group: el 443 ya está abierto y lo comparte el borde existente. Prometheus **no** se publica: su UI no tiene autenticación de ningún tipo y exponerla deja consultar el clúster a cualquiera; queda ClusterIP y se consulta desde Grafana. Si el usuario pide además un link a Prometheus, se resuelve con `basic_auth` de Caddy sobre un host propio, como cambio aparte.

**S4 — el error que hay que no repetir, textual del pedido original.** «`deploy/local/prometheus.yml` scrapes Compose DNS names (`gateway:8080`, `jobs:8080`, `risk:8080`, `prevention:8084`, `inference:8080`, `rabbitmq:15692`). In the cluster those must become real in-cluster Service targets (`<service>.<namespace>.svc:<port>`). Copying the file unchanged will scrape nothing and the dashboard will be empty». Ningún objetivo de scrape puede conservar un nombre DNS de Compose.

**S5 — los secretos, textual del pedido original.** «No secrets committed. Grafana admin password from a k8s Secret, never a literal in a manifest». La contraseña de administrador de Grafana se crea por la ruta de bootstrap que `up.sh` ya ejecuta (`bootstrap-secrets.sh`, idempotente), y ningún manifiesto commiteado contiene el valor.

**S6 — los assets que se reutilizan, textual del pedido original.** «do not reinvent»: `backend/deploy/local/prometheus.yml`, `backend/deploy/local/alerts.yml`, `backend/deploy/local/grafana/provisioning/` y `dashboards/firewatch-overview.json`. El dashboard conserva `uid` `firewatch-overview` y el datasource `uid` `prometheus`, para que sea el mismo panel ya verificado.

**S7 — sin Alertmanager, textual del pedido original.** «No Alertmanager exists; alert rules are only visible in the Prometheus UI. Do not invent an Alertmanager dependency». Las reglas de `alerts.yml` se cargan y se ven en la UI de Prometheus; no se declara ni se espera Alertmanager.

**S8 — el CD no se rompe, textual del pedido original.** «Do not break `.github/workflows/pitch-vm-cd.yml` / `up.sh`: the existing CD must keep passing or be updated deliberately». `up.sh` sigue siendo el único camino de despliegue, idempotente, y el overlay sigue renderizando con `kubectl kustomize`.

**S9 — el borde de red, hallado en esta sesión.** El clúster aplica `default-deny` con `policyTypes: [Ingress, Egress]` sobre todos los pods (`backend/deploy/k8s/base/network.yaml`), y la única admisión existente para `monitoring` cubre `jobs` y `risk` en el puerto 8080. Abrir solo egress deja el destino cerrado — el propio repositorio lo advierte en el comentario de `inference-entry`. Cada arista de scrape necesita sus dos mitades, y los pods de monitoreo necesitan su propio DNS.

**S10 — la verdad del borde de transporte.** Los Services del base exponen `targetPort: https` (`prevention` 8084, resto 8080). El esquema y la confianza TLS del scrape se resuelven leyendo el base, y el esquema elegido se declara en el reporte con evidencia; no se asume HTTP plano porque el Compose local lo use.

## Tasks

- **T1** — Manifiestos de monitoreo en el overlay `pitch` (S1, S3, S5, S6, S10): namespace, Prometheus, Grafana, provisioning, dashboard, ConfigMaps y Secret.
- **T2** — Traducción de objetivos de scrape a Services del clúster (S4, S10): `prometheus.yml` con `<svc>.firewatch.svc:<port>`, esquema TLS declarado.
- **T3** — Borde de red (S9): admisiones de scrape en ambos sentidos, egress DNS y arista Grafana→Prometheus.
- **T4** — Cableado de `up.sh`, `bootstrap-secrets.sh` y kustomization (S2, S5, S8).
- **T5** — Documentación: túnel exacto en el README del overlay y `LINKS_PROYECTO.md` (S3).
- **T6** — Verificación en la VM tras el despliegue: 6/6 objetivos up y panel con datos (S1, S4).

## Log

- **L1** — «deploy Prometheus + Grafana into the FireWatch pitch VM cluster (kind) so they are reachable via SSH tunnel. … "tiene que estar mañana"». Con la aclaración de estado: «The pitch overlay renders NO monitoring by design» y `LINKS_PROYECTO.md:45` registra la limitación P3 como «Local only, and by design».
- **L2** — «no, la vm no está caida, acabo de entrar a la pagina y funcina perfect / pero pa que necesitas acceder a la vm? yo necesito que la vm monte grafana y prometheus, haz eso ahora si está la vm encendida y funcionando». Medición corregida en esta sesión: `https://api.34-176-126-138.sslip.io/health/ready` → `code=204` en 45 ms, puertos 80/443/22 OPEN. La VM está arriba.
- **L3** — «pero que mierda haces bro, no puedes simplemente modificar el repo, lo subimos al main en git y ya?». Autoriza la vía S2: cambios al repositorio, a `main`, y el CD despliega.
- **L4** — «comandos del tunel de que, ssh de qué bro solo necesito que se despliegue grafana y prometheus y poder acceder desde un link a ellos». Cierra la discusión de acceso: no hay túnel en el camino del usuario. Reescribe S3 y agrega S11. El CD está confirmado vivo en esta sesión: `PITCH_CD_ENABLE_AUTO=true`, último run de `pitch-vm-cd.yml` en `main` con conclusión `success` (7m22s).
