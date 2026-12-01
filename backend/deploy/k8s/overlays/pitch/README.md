# Despliegue del pitch: Kubernetes (kind) en la VM de Google Cloud

Los manifiestos de `base/` corren en un clúster kind de un nodo dentro de la VM
`firewatch-vm` (`southamerica-west1`). Es la lectura literal de la decisión del
§7.4 del acta («un server en google cloud para montar todo esto en kubernetes»)
sin la tarifa de gestión de GKE, que el crédito gratuito no cubre para un
clúster regional. GKE sigue siendo el destino documentado en `deploy/k8s/README.md`.

```text
navegador ──► Cloudflare Pages (frontend)
    │
    ├─► https://api.<ip>.sslip.io     ─┐
    ├─► https://auth.<ip>.sslip.io    ─┤  Caddy en la VM (Let's Encrypt)
    └─► https://grafana.<ip>.sslip.io ─┤
                                       ▼
                            127.0.0.1:8443 ── kind ── ingress-nginx
                                       │ TLS verificado con la CA interna en api y auth
                                       │ HTTP en grafana:3000, que es lo que Grafana sirve
                            gateway (/v1, /health)   keycloak (/realms/firewatch)   grafana (todo el sitio)
```

| Público | No público |
| --- | --- |
| API del gateway (`/v1/`, `/health/`) | Consola de admin y realm `master` de Keycloak |
| Login del realm `firewatch` | `/metrics`, RabbitMQ, PostgreSQL, inferencia |
| Panel de Grafana (`https://grafana.<ip>.sslip.io`, con usuario y contraseña) | Prometheus: su UI no tiene autenticación |

## Requisitos de la VM

- `e2-standard-4` (4 vCPU, 16 GB). Los manifiestos reservan 1,6 vCPU y 2,3 GB
  en 13 pods; con el plano de control de kind e ingress-nginx no caben en 2 vCPU.
- IP estática y regla de firewall `tcp:80,tcp:443`.
- Docker: el motor y el plugin de Compose, en la forma que estos comandos usan
  (`docker compose`; el binario suelto `docker-compose` no es el que se invoca aquí).
  Docker no está fijado a una versión. El usuario de la VM tiene que poder ejecutar
  Docker **sin `sudo`**, porque `install-tools.sh`, `up.sh` y kind hablan con el daemon
  directamente.
- El stack de Docker Compose de `backend/` detenido (`docker compose down` en `backend/`).

## Primera vez

En la VM:

```bash
cd ~/firewatch-dev/backend/deploy/k8s/overlays/pitch
bash install-tools.sh
bash up.sh <ip-estatica> https://<proyecto>.pages.dev <correo-del-equipo>
```

`up.sh` crea el clúster, instala metrics-server e ingress-nginx con las recetas
de `local/`, genera Secrets y CA con `bootstrap-secrets.sh` (incluidos los dos del
namespace `monitoring`), construye las cinco imágenes y las carga con `kind load`,
aplica este overlay, espera los Jobs y los Deployments —también Prometheus y
Grafana—, crea el realm (`provision-realm.py`) y levanta Caddy. Al final imprime las
tres líneas `VITE_*` del frontend y la URL del panel.

En el computador, dentro de `frontend/`, con esas tres líneas en `.env.production`:

```cmd
npm install
npm run build:pages
npx wrangler pages deploy dist --project-name <proyecto> --branch main
```

`build:pages` es el `build` de producción más `dist/_headers`, con la misma CSP
que `scripts/serve.mjs` apuntada al gateway y a Keycloak públicos.

## Actualizar después de un `git pull`

```bash
bash up.sh
```

Reconstruye las imágenes, las vuelve a cargar y reinicia los Deployments. El
clúster, los Secrets, el realm y los certificados se reutilizan.

## CD, ya ejecutado

`CD.md` describe el workflow que despliega `main` reejecutando este mismo `up.sh`.
Ya no está dormido: el 2026-11-30 corrió dos veces. `46490191051` falló a las 18:58:55Z
sin error en el log y `46493135119`, `workflow_dispatch` sobre `main`, salió `success`
a las 19:15:02Z con `answered 204` en el borde; la activación sigue en `CD.md`.

La CI que ese CD exige para un SHA de `main` es `pitch-main-ci.yml`: corre en cada
push a `main`, sin filtro de `paths`, y llama a los ocho workflows de cobertura. Los
triggers filtrados existentes se conservan, así que un push a `main` puede correr
los checks dos veces; `CD.md` explica el motivo y el costo.

## Usuarios de la demo

`demo-admin` y `demo-viewer`, con contraseñas generadas y guardadas en el Secret
`pitch-demo-users`:

```bash
kubectl -n firewatch get secret pitch-demo-users -o jsonpath='{.data.DEMO_ADMIN_PASSWORD}' | base64 -d; echo
```

## Apagar y encender

Con la VM detenida el clúster se detiene con ella. Al encenderla Caddy vuelve
solo (`restart unless-stopped`); el contenedor del nodo de kind no lleva esa
política y puede quedarse detenido, con Caddy arriba y las tres rutas públicas sin
respuesta. La revisión es `kubectl -n firewatch get pods`: si el servidor de la
API no contesta, el nodo está parado y el remedio es
`docker start firewatch-control-plane`.

## Diferencias con `overlays/delivery`, solo para el pitch

- Imágenes por etiqueta `pitch` cargadas en el nodo, no por digest de un registro.
- `KC_HOSTNAME` público; el issuer que comparan los servicios es esa URL, y la
  JWKS se sigue leyendo por `https://identity:8443`.
- `WEB_ORIGIN` del gateway apunta a Cloudflare Pages.
- Un segundo Ingress para el login y una NetworkPolicy que admite a ingress-nginx
  en Keycloak por 8443 (ver «NetworkPolicy: soportadas por kindnet»).
- El tramo Caddy → ingress-nginx es loopback y no verifica certificado; de
  ingress-nginx hacia adentro, todo es TLS verificado como declara la base.
- El realm se crea desde el de desarrollo, con contraseñas generadas, solo la
  URL pública como redirect y sin password grant en `firewatch-demo`.
- Registro abierto y tema de login `firewatch`: `provision-realm.py` copia en
  cada corrida los ajustes de login del realm de desarrollo (registro, tema,
  español, política de contraseñas, nombre visible) y deja `viewer` como rol por
  defecto, también sobre un realm que ya existía. Las cuentas nuevas solo leen;
  `admin` se asigna a mano. El tema viaja en el ConfigMap
  `keycloak-theme-firewatch`, que `up.sh` crea desde
  `deploy/local/keycloak-themes/firewatch` y Keycloak monta en
  `/opt/keycloak/themes/firewatch`; si cambia, `up.sh` reinicia Keycloak (que
  cachea los temas en modo producción), lo que cierra las sesiones abiertas.
- Prometheus y Grafana corren en el namespace `monitoring`, con su propio Ingress
  y un tercer host del borde (`grafana.<ip>.sslip.io`). Prometheus no se publica:
  su UI no tiene autenticación y expone el clúster a cualquiera (ver «Panel de
  observabilidad»).
- Este overlay **no lleva campo `namespace:`**. Kustomize aplica ese transformer a
  todo el render, y aquí hay dos namespaces: `firewatch` lo pone `base/` para la
  aplicación y `monitoring` lo pone `observability/` para lo que la observa. Cada
  archivo del overlay nombra el suyo, y uno nuevo que lo olvide cae en `default`.

## Acceso con Google

1. En Google Cloud: **APIs y servicios → Credenciales → Crear credenciales → ID
   de cliente de OAuth → Aplicación web**, con este URI de redireccionamiento
   autorizado (cambia la IP):

   ```text
   https://auth.<ip-con-guiones>.sslip.io/realms/firewatch/broker/google/endpoint
   ```

   La pantalla de consentimiento solo necesita `openid`, `email` y `profile`.
   Mientras esté en **Prueba**, solo entran las cuentas de Google agregadas como
   usuarios de prueba.

2. En la VM, guarda las credenciales en un Secret sin dejarlas en el historial
   de la shell, y vuelve a correr el aprovisionamiento:

   ```sh
   read -r -p 'Client ID: ' GID; read -r -s -p 'Client secret: ' GSECRET; echo
   kubectl -n firewatch create secret generic pitch-google-idp      --from-env-file=<(printf 'GOOGLE_CLIENT_ID=%s
GOOGLE_CLIENT_SECRET=%s
' "$GID" "$GSECRET")      --dry-run=client -o yaml | kubectl apply -f -
   unset GID GSECRET
   python3 ~/firewatch-dev/backend/deploy/k8s/overlays/pitch/provision-realm.py https://firewatch-pitch.pages.dev
   ```

   Debe decir `Google sign-in: identity provider created`.

3. Agrega `VITE_GOOGLE_LOGIN=true` a `frontend/.env.production`, recompila y
   vuelve a publicar la página.

## Panel de observabilidad (Grafana y Prometheus)

`up.sh` despliega las dos piezas desde `observability/`: las mismas recetas de
`deploy/local/` (`prometheus.yml`, `alerts.yml`, el provisioning y el dashboard),
con los objetivos de scrape traducidos a Services del clúster y el dashboard
`firewatch-overview` con sus ocho paneles. No hay Alertmanager: las reglas de
`alerts.yml` se evalúan y se ven en la UI de Prometheus, y eso es todo lo que se
declara.

**Grafana** es la superficie pública, en `https://grafana.<ip-con-guiones>.sslip.io`,
servida por el mismo Caddy que `api.` y `auth.` (bloque `{$GRAFANA_HOST}` del
`Caddyfile`) y por el Ingress `grafana` del overlay. No hay túnel en el camino del
usuario y no hay puerto nuevo: el 443 es el que ya estaba abierto.

- Usuario: `admin`.
- Contraseña: la genera `bootstrap-secrets.sh` en el namespace `monitoring`, y no
  está en ningún manifiesto:

  ```bash
  kubectl -n monitoring get secret grafana-admin -o jsonpath='{.data.GF_SECURITY_ADMIN_PASSWORD}' | base64 -d; echo
  ```

- Comprobación: `curl -s -o /dev/null -w '%{http_code}\n' https://grafana.<ip>.sslip.io/login`
  responde `200`. Un `502` en esa ruta es la mitad de red del borde: revisa primero la
  NetworkPolicy (ver «NetworkPolicy: soportadas por kindnet»), como en el resto del
  clúster.

**Prometheus** queda ClusterIP y no se publica: su UI no tiene autenticación de
ningún tipo, así que publicarla deja consultar el clúster a cualquiera. Se lee desde
Grafana. Para mirar sus objetivos como operador, desde la VM:

```bash
kubectl -n monitoring port-forward svc/prometheus 19090:9090
# y en la VM: http://127.0.0.1:19090/targets — seis objetivos
```

Ese `port-forward` es una herramienta de diagnóstico del operador, no el camino del
usuario: el panel se abre por la URL pública.

Las copias de `deploy/local/` no se referencian, se copian: kustomize no puede leer
un archivo fuera de este overlay. Cada copia dice en su cabecera cuál es su
referencia. El dashboard es la excepción, porque el JSON no admite comentarios, y
por eso se comprueba byte a byte:

```bash
cmp backend/deploy/local/grafana/dashboards/firewatch-overview.json \
    backend/deploy/k8s/overlays/pitch/observability/grafana/dashboards/firewatch-overview.json
```

Ninguno de los dos pods tiene PVC: la historia de scrape y el SQLite de Grafana se
reconstruyen solos, y una claim añadiría una dependencia de StorageClass a un clúster
de un nodo para estado desechable. `base/` sí usa claims donde el estado no se puede
reconstruir (PostgreSQL y RabbitMQ).

Lo que este panel **no** prueba por sí solo: que los seis objetivos estén arriba en
la VM. Esa es la verificación en vivo del documento ODD
([`odd/tasks/pitch-observability.md`](../../../../../odd/tasks/pitch-observability.md),
T6), y necesita la corrida del CD que aplique este overlay.

## Consola de administración de Keycloak

No tiene ruta pública (`/admin` responde 404 en `auth.<ip>.sslip.io`, a
propósito). Se abre por túnel:

```sh
# 1. Desde tu equipo: túnel SSH a la VM
gcloud compute ssh <vm> --zone <zona> -- -L 18443:localhost:18443
# 2. En esa sesión, dentro de la VM
kubectl -n firewatch port-forward svc/identity 18443:8443
```

Luego abre `https://localhost:18443/admin/` en tu navegador (el certificado lo
firma la CA interna: acepta la advertencia). El usuario y la contraseña del
administrador están en el Secret `keycloak-bootstrap-admin`:

```sh
kubectl -n firewatch get secret keycloak-bootstrap-admin -o jsonpath='{.data.KC_BOOTSTRAP_ADMIN_USERNAME}' | base64 -d; echo
kubectl -n firewatch get secret keycloak-bootstrap-admin -o jsonpath='{.data.KC_BOOTSTRAP_ADMIN_PASSWORD}' | base64 -d; echo
```

`KC_HOSTNAME_ADMIN=https://localhost:18443` es lo que hace que la consola no
redirija al hostname público; por eso el puerto local tiene que ser 18443.

## NetworkPolicy: soportadas por kindnet

El overlay instala las NetworkPolicies de `base/` y añade las propias: una para
admitir a ingress-nginx en Keycloak y, en `observability-network.yaml`, las dos
mitades de cada arista del panel. kindnet, el
CNI que kind pone por defecto, implementa NetworkPolicy desde kind v0.24.0
mediante `sigs.k8s.io/kube-network-policies`: la
[release v0.24.0](https://github.com/kubernetes-sigs/kind/releases/tag/v0.24.0) lo
anuncia entre sus novedades, y es el paquete cuyo controlador arranca kindnetd
([`main.go:220-235`](https://github.com/kubernetes-sigs/kind/blob/v0.29.0/images/kindnetd/cmd/kindnetd/main.go#L220-L235)).
Este overlay fija kind v0.29.0 en `install-tools.sh`.

**kindnet las soporta; la aplicación efectiva está pendiente de prueba en la
VM.** Que el CNI traiga el controlador no es lo mismo que haber medido que las
aplica en este clúster. Lo que se declara en `base/network.yaml` es lo que
debería pasar: `default-deny` cierra el namespace y cada regla abre un flujo
concreto.

Por eso `identity-from-ingress.yaml` no es decorativo. La política
`identity-entry-and-data` de la base admite solo a los cuatro servicios, y el
login del navegador llega por el ingress controller: sin esa política del
overlay, ingress-nginx no alcanza Keycloak en 8443 y el login responde 502.

Lo mismo vale para el panel, y con una vuelta más: el scrape tiene dos extremos.
`default-deny` cierra todo pod de `firewatch`, así que cada arista necesita el
egress de Prometheus **y** el ingress del servicio que responde. La base ya admite
al namespace `monitoring` en `jobs` y `risk` (8080) y en `prevention` (8084); el
overlay agrega las tres aristas que faltaban —`gateway`, `inference` y el puerto
de métricas de `rabbitmq`— y, del lado de `monitoring`, el DNS que esos dos pods no
heredan de la base, los seis puertos del scrape y las dos mitades de Grafana:
`grafana → prometheus:9090` y `ingress-nginx → grafana:3000`.

La consecuencia vale para depurar: cuando algo detrás del Ingress falla, lo
primero que hay que revisar son las políticas de red, no lo último. Un 502 en el
login, un timeout entre servicios o un Job de bootstrap que no termina pueden ser
una regla que falta y no un problema de TLS ni de imagen.

### Comprobarlo: un par, no una sonda suelta

La comprobación es un par de pods, uno que las políticas no admiten y otro que
sí. Un `status` distinto de cero en solitario no prueba nada: un fallo del propio
sondeo imprime lo mismo. Se leen los dos, y se crean nuevos en cada corrida: un
pod que sobrevive de la corrida anterior devuelve su veredicto viejo.

El namespace exige `restricted` (`base/namespace.yaml:6`), así que el
`securityContext` es parte de la sonda y no un adorno. Cuatro de estos campos son
requisito del
[estándar de Pod Security](https://kubernetes.io/docs/concepts/security/pod-security-standards/#restricted);
los otros dos no lo son y están ahí por razones propias del sondeo:

| Campo | Valor | ¿`restricted` lo exige? | Por qué |
| --- | --- | --- | --- |
| `runAsNonRoot` | `true` | sí | no acepta `false` ni el campo ausente |
| `allowPrivilegeEscalation` | `false` | sí | solo admite `false` |
| `capabilities.drop` | `[ALL]` | sí | la lista tiene que incluir `ALL` |
| `seccompProfile.type` | `RuntimeDefault` | sí | solo admite `RuntimeDefault` o `Localhost`; el perfil ausente también se rechaza |
| `runAsUser` | `65532` | no, solo prohíbe `0` | la imagen no declara usuario, así que sin un UID explícito no hay forma de cumplir `runAsNonRoot` |
| `readOnlyRootFilesystem` | `true` | no | el sondeo no escribe en disco; se deja cerrado |

Los flags de `kubectl run` no tienen un campo para `securityContext`: el único que
lo admitiría es `--overrides` con el JSON entero a mano, así que la sonda va como
manifiesto. El bloque siguiente, pegado entero en una sesión de shell, corre los dos
pods en dos pares seguidos (sonda denegada y control permitido) e imprime cada
`status` con el nombre que el API le asignó (`generateName`). Todo va dentro de un
paréntesis: las variables no entran ni salen de la shell que lo pega, y cada pod se
borra en el mismo bloque que lo creó, sin nombre de reserva. `set -eu` corta el
bloque en el primer fallo, así que un `create` rechazado o un `wait` vencido no
llegan a imprimir veredicto.

```sh
(
set -eu

# Un solo manifiesto: prefijo y etiqueta son lo único que cambia, y el nombre lo
# asigna el API. `\$?` queda literal para el `sh` del pod.
probe() {
  kubectl -n firewatch create -f - -o jsonpath='{.metadata.name}' <<EOF
apiVersion: v1
kind: Pod
metadata: {generateName: $1, labels: {app: $2}}
spec:
  restartPolicy: Never
  securityContext: {runAsNonRoot: true, runAsUser: 65532, seccompProfile: {type: RuntimeDefault}}
  containers:
    - name: probe
      image: postgis/postgis:17-3.5
      command: ["sh", "-c", "pg_isready -h postgres -p 5432 -U postgres -d postgres -t 10; echo status=\$?; exit 0"]
      securityContext:
        allowPrivilegeEscalation: false
        capabilities: {drop: [ALL]}
        readOnlyRootFilesystem: true
EOF
}

# Sonda denegada: leer y borrar en el mismo par, con el nombre que devolvió el create.
deny=$(probe netpol-deny- netprobe)
echo "deny=$deny"
kubectl -n firewatch wait --for=jsonpath='{.status.phase}'=Succeeded "pod/$deny" --timeout=180s
kubectl -n firewatch logs "$deny"
kubectl -n firewatch delete pod "$deny" --ignore-not-found

# Control permitido: el mismo par, con la etiqueta que `postgres-entry` sí admite.
allow=$(probe netpol-allow- migrate)
echo "allow=$allow"
kubectl -n firewatch wait --for=jsonpath='{.status.phase}'=Succeeded "pod/$allow" --timeout=180s
kubectl -n firewatch logs "$allow"
kubectl -n firewatch delete pod "$allow" --ignore-not-found
)
```

**Esperado:** el deny, `postgres:5432 - no response` y `status=2`; el allow,
`postgres:5432 - accepting connections` y `status=0`. `app: netprobe` no lo admite
ninguna política: `postgres-entry` admite solo a los pods con `app` en
`jobs, risk, prevention, keycloak, migrate` (`base/network.yaml:196-201`) y
`default-deny` cierra todo lo demás, incluida la salida del propio pod
(`policyTypes: [Ingress, Egress]`, `:5-6`). `app: migrate` sí está admitido
(`:196-201`) y tiene salida al 5432 (`:244-251`). Se elige `migrate` y no `jobs`
porque el Service `jobs` selecciona `{app: jobs}` (`base/workloads.yaml:317`): un
pod con esa etiqueta entraría como endpoint y el gateway le mandaría tráfico real
mientras viva. `app: migrate` no lo selecciona ningún Service.

`pg_isready` sale `2` cuando no hubo respuesta y `1` cuando el servidor rechaza
([códigos de salida](https://www.postgresql.org/docs/17/app-pg-isready.html)). El
nombre `postgres` se resuelve porque `dns-and-oidc` permite DNS a todo el
namespace; lo que no se alcanza es el puerto.

`-U postgres -d postgres` no son credenciales y no autentican nada: son los mismos
argumentos de la readiness probe (`base/postgres.yaml:160`). Sin `-U`, libpq
resuelve primero el usuario del UID del pod; si ese UID no tiene entrada en
`/etc/passwd`, falla antes de abrir la conexión y la sonda sale `3` con
independencia de la red
([fe-connect.c:1274-1281](https://github.com/postgres/postgres/blob/REL_17_STABLE/src/interfaces/libpq/fe-connect.c#L1274-L1281)).
El pod no monta Secrets ni declara variables de entorno, y la imagen es la que ya
corre en el nodo (`base/postgres.yaml:83`), así que no descarga nada.

Qué significa cada resultado, para este camino y solo para él: los dos pods contra
`postgres:5432`.

| Lo que ves | Qué significa |
| --- | --- |
| `Forbidden: … violates PodSecurity "restricted:latest"` | la admisión rechazó el pod: no hay veredicto |
| el bloque se detiene antes de imprimir los dos `status` (`create` rechazado, `wait` vencido, `logs` que falla) | tampoco hay veredicto; el nombre quedó impreso en la línea `deny=` o `allow=`, y `kubectl -n firewatch describe pod <nombre>` muestra qué pasó |
| deny `status=2` y allow `status=0` | el par se cumple: el camino cerrado está cerrado y el admitido pasa |
| deny `status=0` | el camino que debía estar cerrado respondió: el par no se cumple. Esta sonda no dice por qué |
| deny `status=1` | el servidor contestó y rechazó: la conexión llegó, así que el camino cerrado también está abierto |
| allow `status=2` | `no response` en el camino que debía pasar: falta una regla, o el destino no está sano. La sonda no distingue |
| `status=3` / `no attempt` | no se llegó a intentar la conexión: es un problema de invocación o de entorno, no un veredicto de red |
| `status=127` o `pg_isready: not found` | la imagen no trae el cliente: la sonda no midió red |

Si el bloque se detiene después de un `create` y antes del `delete`, queda un pod:
su nombre es el que imprimió la línea `deny=` o `allow=`, y se borra con
`kubectl -n firewatch delete pod <nombre>`. No hay otro nombre que borrar, y el
bloque no hereda ni deja variables: la shell donde se pega conserva las suyas.

## Lo que no se ha ejecutado

Este overlay se escribió sin un clúster ni acceso a red; lo verificado antes de
aplicarlo era estático: sintaxis de los scripts, cada parche apuntando a un objeto
que existe en `base/` con la forma esperada, y la sustitución del realm.
**Corregido el 2026-11-30:** lo aplicó *Pitch VM CD* run `46493135119`: `rollout status`
verde en `gateway`, `jobs`, `risk`, `prevention` e `inference` y `answered 204` en el
borde, así que «ni aplicado» ya no rige; siguen sin observarse el login y el par de
sondas de NetworkPolicy.

**Agregado después, sin aplicar todavía:** el panel de observabilidad
(`observability/`, `grafana-ingress.yaml`, `observability-network.yaml`, el tercer
bloque del `Caddyfile` y los dos valores que `bootstrap-secrets.sh` escribe en el
namespace `monitoring`). Lo verificado de ese cambio es estático y reproducible:
`kubectl kustomize` renderiza Prometheus, Grafana, el Ingress del panel y las
NetworkPolicies, y el render conserva los 50 objetos que ya tenía más 17 nuevos. Lo
que ninguna máquina de este repositorio puede observar es lo que solo existe en la
VM: que los seis objetivos queden `up`, que el certificado del tercer host se emita,
que kindnet aplique las reglas nuevas y que el panel muestre datos. Esa es la
verificación en vivo del documento ODD (T6).
