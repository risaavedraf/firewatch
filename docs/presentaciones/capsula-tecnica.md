# Cápsula Técnica Integrada — guion de grabación

**Qué es:** el guion de la cápsula técnica que el instructivo pide como entregable
4 (`Referencias/01_Instructivo_Entrega_Final_Integrada_ITY1102.pdf` §6): un video
de 8 a 10 minutos que alterna una PPT breve con evidencia real del sistema, de
GitHub, de la API, de las herramientas de prueba, de monitoreo, de seguridad y de
infraestructura. Este documento es lo que se lee mientras se graba; la PPT es
`presentacion_capsula/PPT_Capsula_Tecnica.html`.

**Qué no es:** no es el informe, no es el pitch de dos minutos y no es el manual
de usuario. Los tres tienen su propio entregable en el §2 del mismo instructivo.

---

## 0. La aritmética del tiempo, arriba

Los doce bloques del §6, en el orden del instructivo, suman **570 segundos**:

```text
 1 Arquitectura final ....................... 53 s
 2 Infraestructura y AIaaS .................. 47 s
 3 Modelo IA y datos ........................ 51 s
 4 Métricas del modelo ...................... 48 s
 5 API REST e integración ................... 58 s
 6 Testing .................................. 51 s
 7 Rendimiento .............................. 49 s
 8 Seguridad ................................ 47 s
 9 Monitoreo/observabilidad ................. 40 s
10 CI/CD y despliegue ....................... 49 s
11 Costos, escalabilidad y disponibilidad ... 42 s
12 Cierre técnico ........................... 35 s
                                         ─────────
                                 total    570 s
```

570 s = **9 min 30 s**. La ventana del instructivo es de 8 a 10 minutos, es decir
480 a 600 s: el guion queda **90 s sobre el piso y 30 s bajo el techo**. Esos 30 s
son el aire para pensar una palabra, para un «se me fue el mouse» y para que la
demo de la API no obligue a cortar una frase. La diapositiva de portada no tiene
tiempo propio: está en pantalla durante la primera oración del bloque 1.

**Palabras contra segundos, que es la cuenta que de verdad manda.** El guion
hablado —solo lo que se dice, sin las acotaciones— tiene **1 312 palabras**. A la
velocidad de presentación técnica en español, entre 2,2 y 2,4 palabras por
segundo, eso son de 547 a 596 s de voz: a 2,4 cae en 547 s, por debajo de los 570
repartidos; a 2,3 cae en 570 s, que es el reparto exacto; y aun a 2,2 cae en 596 s,
todavía bajo el techo de 600. Once de los doce bloques quedan entre 2,30 y 2,43
palabras por segundo; el bloque 5 baja a 1,76 a propósito, porque ahí se escribe en
una terminal y la pausa es parte del bloque. El número que hay que vigilar no es el
total sino el de cada bloque: si un bloque se pasa 10 s, se recorta de ese bloque y
no del cierre. Cada bloque trae su propio conteo de palabras, para que el ensayo con
cronómetro tenga contra qué comparar.

**La aritmética después del 2026-11-30.** Ese día se incorporaron las mediciones del
administrador de la VM y el guion se recontó bloque por bloque. Los doce bloques
siguen sumando **1 312 palabras** y los **570 s** no se movieron: el bloque 8 subió
dos palabras y el 11 bajó dos, y los otros diez conservan su conteo. Las tres
divisiones de arriba —547, 570 y 596 s— siguen siendo las que corresponden.

**Cómo se lee cada bloque.** Cuatro campos fijos:

- **Tiempo** — los segundos que dura, ya contados arriba.
- **Abre con** — la única oración con la que se entra al bloque. Se dice tal cual.
- **Dice** — de 2 a 4 líneas habladas. No son un párrafo para leer en voz alta
  como un texto: son las ideas, y si el ensayo pide otras palabras, se cambian las
  palabras y no las ideas.
- **En pantalla** — la ventana, herramienta, archivo o comando exacto que se ve
  mientras se habla. Nada de esa lista es decorativo: si el elemento no está en
  pantalla, el bloque pierde su evidencia, y el §6 pide evidencia, no diapositivas.

---

## 1. El entorno, declarado antes de empezar

**La cápsula corre contra el sistema desplegado.** La página la sirve Cloudflare Pages
en el borde, en `https://firewatch-pitch.pages.dev/`; el backend corre en la VM del
pitch, un clúster `kind` de un nodo detrás de Caddy, con el gateway en
`https://api.34-176-126-138.sslip.io` y el login en
`https://auth.34-176-126-138.sslip.io/realms/firewatch`. No es una promesa: lo desplegó
*Pitch VM CD* en la corrida `46493135119` del 2026-11-30 sobre `main` en
`20fefdef9a0aecb229bd0b4e24ebdbf93bae7a1c`, su propio chequeo de borde imprimió
`answered 204` a las 19:19:55Z y el job cerró con `==> done:`; *Pitch Pages CD* lo siguió
en la corrida `46494049854`, disparada por ese `success`, y a las 19:21:41Z verificó que
el dominio sirve su propio build con `status 200`.

**La distinción que se mantiene, en la misma frase.** Lo desplegado es el entorno del
**pitch**, no producción: `backend/deploy/k8s/README.md:9` lo declara «**It is not the
production path**», y el Go/No-Go de producción sigue sin aprobar
(`odd/tasks/v1-produccion.md:1-6`). El §12 del instructivo pide «Diferenciar claramente
evidencia local, cloud, simulada y productiva», y ahora las cuatro categorías existen por
separado: **local** es el stack reproducible de Compose, **cloud** es esta VM con Pages,
**simulado** es el origen sintético del modelo que está sirviendo, y **productivo** no
existe todavía.

La oración que hay que decir en voz alta está escrita dentro del bloque 2, para
que no se pueda olvidar:

> «Todo lo que van a ver corre en el sistema desplegado: la página en Cloudflare, el
> backend en un Kubernetes de un nodo en una VM. Y no es producción: la aprobación de
> producción sigue pendiente.»

**Quién midió qué.** Las cifras que este guion cita como del 2026-11-30 —la corrida de
carga del bloque 7, el `securityContext` y el par de sondas del bloque 8, el tablero del
bloque 9 y el HPA del bloque 11— las tomó el administrador de la VM ese día, con comandos
de solo lectura. No son mediciones de la grabación: se citan como su verificación, con su
hora, y lo que se repite en vivo es el `204` del borde y lo que el ensayo decida volver a
correr.

**El stack local no desaparece: es el plan B y la ruta de reproducción.** La grabación se
hace contra el borde desplegado; si no responde, se graba contra el local, y el local es lo
que permite repetir cualquier bloque en otra máquina. Lo que tiene que estar caliente antes
de apretar grabar es el desplegado:

```sh
curl -sS -o /dev/null -w '%{http_code}\n' https://api.34-176-126-138.sslip.io/health/ready   # 204
curl -sS -o /dev/null -w '%{http_code}\n' https://firewatch-pitch.pages.dev/                  # 200
```

Y el local, solo si se usa como respaldo:

```sh
cd backend
python scripts/init_env.py          # solo si no existe backend/.env
docker compose --profile observability up -d --build
python scripts/smoke.py             # deja datos reales en historial y auditoría
```

```sh
cd frontend
npm run build                       # serve.mjs sirve dist/, hay que construir antes
npm run serve                       # http://localhost:4173
```

La página desplegada se abre por su URL. La local se abre como `localhost` y nunca como
`127.0.0.1`: el IdP y el gateway locales tienen registrado el origen `localhost:4173` y el
navegador trata las dos formas como orígenes distintos (`README.md:22-30`).

---

## Bloque 1 — Arquitectura final

**Tiempo:** 53 s · **guion:** ≈ 124 palabras

**Abre con:** «FireWatch convierte una solicitud autenticada en un nivel de riesgo por comuna, y lo
publica como un lote consultable.»

**Dice:**
1. Cinco servicios en Go —gateway, jobs, risk, prevention e inference— más PostgreSQL
   con PostGIS, RabbitMQ y Keycloak. Cada uno es dueño de su esquema y comparten
   contratos, no una base.
2. Dos mitades: un administrador pide un lote; jobs lo guarda con su auditoría y su
   evento en la misma transacción, y risk lo clasifica y lo publica. Después un
   analista lo consulta.
3. Los patrones sostienen esa asincronía: outbox transaccional, publisher confirms,
   inbox con deduplicación, reintento acotado y cola de mensajes muertos.
4. El gateway es solo API: responde `404` en la raíz. La página es React y vive en su
   propio origen.

**En pantalla:**
- El editor con `backend/docs/architecture.md`, líneas 5 a 21: el diagrama de flujo
  del camino completo, del administrador al visor.
- `backend/contracts/events/v1/README.md`, líneas 1 a 9: los tres routing keys
  (`jobs.requested.v1`, `risk.batch.published.v1`, `risk.job.failed.v1`) y por qué
  hay dos exchanges y no uno.
- El árbol `backend/services/` en el editor, con los cinco directorios abiertos.
- La portada de la PPT en pantalla durante la primera oración.

**Diagrama en la PPT:** el dibujo de la diapositiva es un esquema de bloques de
esta arquitectura, no una captura de ninguna herramienta. Está rotulado como
esquema, y esa etiqueta no se quita.

---

## Bloque 2 — Infraestructura y AIaaS

**Tiempo:** 47 s · **guion:** ≈ 114 palabras

**Abre con:** «Sobre qué corre: una página en Cloudflare, un Kubernetes de un nodo en una VM,
y producción todavía sin aprobar.»

**Dice:**
1. La página, en Cloudflare; el backend, en el `kind` de una VM detrás de Caddy, y lo
   desplegó un workflow.
2. Por dentro, el mismo compose en local y un overlay de Kubernetes en la VM: cinco
   imágenes cargadas al nodo con la etiqueta `pitch`.
3. Sobre AIaaS, la respuesta honesta: no consumimos un servicio de IA de nube. El servicio
   de inferencia es propio, en Go, en el mismo compose.
4. Y el límite: esto es el pitch y no producción; el manifiesto lo dice y el Go/No-Go sigue
   todavía sin aprobar.

**En pantalla:**
- Terminal: `curl -sS -o /dev/null -w '%{http_code}\n' https://api.34-176-126-138.sslip.io/health/ready`
  devolviendo `204`, y la misma URL de la página en la barra del navegador.
- La pestaña *Actions*, corrida `46493135119`, con la línea
  `==> checking https://api.34-176-126-138.sslip.io/health/ready` seguida de
  `answered 204` («the public edge»), y el `kubectl get deployments` que imprimió
  `gateway 2/2`, `jobs 2/2`, `risk 2/2`, `prevention 2/2`, `inference 2/2`, `keycloak 1/1`.
- `backend/deploy/k8s/overlays/pitch/README.md`, líneas 1 a 20: el diagrama del camino
  —Pages, Caddy con Let's Encrypt, ingress-nginx, gateway y Keycloak— y la tabla de qué es
  público y qué no.
- `backend/deploy/k8s/overlays/pitch/Caddyfile` y el borde por dentro, medido el
  2026-11-30: `firewatch-edge` con cero reinicios publica sólo `/v1/*` y `/health/*`
  hacia el ingress en `127.0.0.1:8443`, más `/realms/firewatch/*` y `/resources/*` para el
  login; todo lo demás responde `404`.
- `backend/deploy/k8s/README.md:9`: «**It is not the production path**», mientras se dice
  el punto 4.
- Terminal, para el contraste local: `docker compose ps` con los contenedores arriba, o la
  tabla de puertos de `backend/README.md:20-30` si se prefiere no cambiar de ventana.

---

## Bloque 3 — Modelo IA y datos

**Tiempo:** 51 s · **guion:** ≈ 119 palabras

**Abre con:** «El modelo está entrenado, está desplegado y está clasificando los lotes del
sistema.»

**Dice:**
1. Es `synthetic-provenance-rehearsal-v1`: una regresión logística calibrada con Platt,
   formato `firewatch-model/v1`, que `inference` sirve y `risk` llama por cada lote.
2. Siete variables meteorológicas, dos umbrales —`medium` 0,1051 y `high` 0,1430— y
   cada lote con su `model_version` y procedencia sintética.
3. El panel: semilla `20261001`, 27 740 días-comuna, 13 870 de entrenamiento y 13 870
   de prueba; 1 432 con incendio, 727 y 705. Partición temporal estricta: cero fechas
   compartidas.
4. El generador sortea una ignición no observada y la propaga con el clima; el modelo
   recupera ese término, no la ignición. Y el lote guarda nivel, factores y
   justificación: `explain` la compone con dos guardrails.

**En pantalla:**
- `backend/services/inference/testdata/synthetic-demonstration-v1.json`, líneas 1 a 4 y
  77 a 91: `format: firewatch-model/v1`, `version: synthetic-provenance-rehearsal-v1`,
  `trained_at: 2026-11-29T00:00:00Z`, `kind: logistic` y los dos cortes que sirve,
  `medium` 0,105066 y `high` 0,142951. Es el artefacto que la VM monta y `inference`
  ejecuta.
- `backend/training/REPORT-synthetic.md`, líneas 74 a 104: la tabla del panel —27 740
  días-comuna, 1 432 con incendio— y la de la partición temporal: 13 870 de 2016 contra
  13 870 de 2017, 727 y 705 con incendio.
- `backend/training/REPORT-synthetic.md`, líneas 18 a 27: el párrafo «every number here
  measures the generator and not the phenomenon», mientras se dice qué recupera el
  modelo y qué no.
- `backend/training/REPORT-synthetic.md`, líneas 258 a 282: la tabla de capacidad que
  deriva los dos cortes —`medium` 0,1051, `high` 0,1430— con su precisión y su lift.
- `backend/services/risk/migrations/022_synthetic_demonstration_artifact.sql`, línea 86:
  la fila del registro que declara la versión `trained` con su `params_hash`; y
  `backend/services/risk/internal/classify/inference.go`, líneas 56 y 119: el
  identificador y el comentario que enrutan ese clasificador a `inference`.
- Terminal: `kubectl -n firewatch logs deploy/inference | grep inference_ready`, con
  `"model_version":"synthetic-provenance-rehearsal-v1"`, `"kind":"logistic"` y
  `"features":7` en la línea; el equivalente local está en `backend/docs/operations.md`,
  líneas 310 a 316.
- Terminal: `python -c "import json;d=json.load(open('backend/training/out/synthetic/manifest.json'));print(d['parameters'])"`
  para enseñar la semilla y los parámetros del generador. `backend/training/out/` está
  fuera de git, así que el manifiesto se regenera; si no está, se muestra el comando del
  informe (líneas 51 a 70) y se dice que se regenera.
- `backend/contracts/openapi/firewatch-v1.yaml`, línea 837 y siguientes: el contrato de
  `/v1/risk/explain`, con GRD-I1 y GRD-I2 escritos.

---

## Bloque 4 — Métricas del modelo

**Tiempo:** 48 s · **guion:** ≈ 114 palabras

**Abre con:** «Las métricas del modelo que está sirviendo, medidas en la temporada de prueba.»

**Dice:**
1. No hay exactitud ni precisión: PR-AUC `0,1560`, ROC-AUC `0,8291`, Brier `0,0451` y
   recall `0,6057` en el umbral `0,080`.
2. Contra la climatología —`0,0508` de PR-AUC y `0,0482` de Brier— gana en las dos y
   triplica su PR-AUC. Se gana con ambas, no con una.
3. La calibración Platt es monótona: la probabilidad media queda en `0,0389` frente a
   una tasa observada de 5,08 %, sin mover el orden de ningún par.
4. El alcance, sin adornos: los números describen el panel sintético y no el fenómeno;
   lo que sí queda demostrado es el camino completo, del artefacto al lote publicado.

**En pantalla:**
- `backend/training/REPORT-synthetic.md`, líneas 137 a 176: la tabla de métricas con la
  columna `Calibrated`, el umbral `0.080` y la línea base de climatología; y el veredicto
  que exige ganar PR-AUC y Brier a la vez, con el PR-AUC a 3,1 veces la base.
- `backend/services/inference/testdata/synthetic-demonstration-v1.json`, líneas 92 a 121:
  el mismo bloque `metrics` dentro del artefacto que se sirve —`provenance: synthetic`,
  `pr_auc: 0.156006`, `recall: 0.605674`, `brier: 0.045122`, `roc_auc: 0.829091`,
  `threshold: 0.08`, `alerts: 2781`—, que es la misma cifra del informe en el archivo que
  `risk` firma en cada lote.
- `backend/training/REPORT-synthetic.md`, líneas 178 a 225: la calibración Platt con
  `slope 0.729738`, la media de `0.3218` a `0.0389` y la ventana que nunca es la de prueba.
- `backend/training/REPORT-synthetic.md`, líneas 18 a 27 otra vez, mientras se dice el
  alcance. Es intencional: el alcance se dice con el texto a la vista.
- Terminal: el `POST /predict` al servicio de inferencia —la invocación completa está en
  `backend/docs/operations.md`, líneas 437 a 445— devolviendo
  `{"level":"high","probability":0.4018775998426769,"model_version":"synthetic-provenance-rehearsal-v1"}`.
- `GET /v1/risk/latest?zone_id=05101` contra el borde desplegado, con `model_version` y
  `synthetic: true` en el mismo cuerpo: la métrica del informe y la versión que la firmó,
  en la misma pantalla.

---

## Bloque 5 — API REST e integración

**Tiempo:** 58 s · **guion:** ≈ 102 palabras

**Abre con:** «La API es el contrato, y el contrato está versionado en el repositorio.»

**Dice:**
1. Treinta y nueve rutas bajo `/v1` más cuatro de inferencia, en un OpenAPI que la CI
   valida con `kin-openapi`.
2. En este repositorio no hay Swagger UI servido: la interfaz interactiva no existe, y
   prefiero decirlo a mostrar una pantalla que no tenemos.
3. El camino principal, en vivo: `POST /v1/jobs` con token y `Idempotency-Key`
   responde `202` con el identificador. Se aceptó, todavía no se procesó.
4. Después, el estado del job y el último lote publicado; y los errores también son
   contrato: `401`, `429`, `400` y `503`.

**En pantalla:**
- `backend/contracts/openapi/firewatch-v1.yaml`: el bloque de `paths`, y el
  `operationId` de `/v1/jobs` en la línea 193.
- Terminal: el `curl -i` del `POST /v1/jobs` con `Idempotency-Key`, mostrando el
  `202` y el `job_id`.
- Terminal: `GET /v1/jobs/{id}` y `GET /v1/risk/latest?zone_id=valparaiso-demo`,
  con la respuesta recortada a nivel, factores y `synthetic`.
- Terminal: `curl -i` sin cabecera `Authorization`, mostrando el `401`. Un error es
  evidencia tanto como un acierto.
- Navegador en `http://localhost:4173`: la misma consulta desde la página, para
  cerrar el circuito hasta la interfaz.

> Las credenciales no se graban. Para el `TOKEN` del `curl` se usa una variable de
> entorno (`$TOKEN`) y, si el zoom de pantalla llega a enseñarlo, se rota después.
> La regla está escrita en `odd/tasks/v1-despliegue-vm.md`, sección «Qué no hacer».

---

## Bloque 6 — Testing

**Tiempo:** 51 s · **guion:** ≈ 121 palabras

**Abre con:** «Testing no es una carpeta: son cuatro capas que se ejecutan solas y una que corre
contra el stack real.»

**Dice:**
1. Ciento ochenta y nueve archivos de prueba en Go, setenta en el frontend y veinte
   archivos en Python, con `go test -race`.
2. Pruebas de contrato: los handlers contra el YAML de OpenAPI y los manifiestos
   contra `kubeconform`. Si el contrato y el código se separan, el job se pone rojo.
3. Funcionales contra el stack: el smoke autentica con Keycloak, crea un job, lee
   historial y auditoría, y provoca una caída del broker.
4. Y la menos obvia: el broker se prueba con permiso y sin permiso.
   `TestBrokerRefusesPeerExchangePublish` verifica que un servicio no publique en el
   exchange del otro.

**En pantalla:**
- Terminal en `backend/services/risk`: `GOWORK=off go test -race -count=1 ./...`
  corriendo, con el resumen final a la vista.
- La pestaña *Actions* del repositorio en GitHub, con una corrida verde de *Backend
  integration* y sus pasos.
- `backend/docs/verification.md`, líneas 1 a 22: la tabla de verificaciones
  ejecutadas, con el resultado de cada una.
- `backend/services/jobs/internal/messaging/broker_permissions_test.go`, línea 112:
  `TestBrokerRefusesPeerExchangePublish`, para nombrar lo que se acaba de decir.

---

## Bloque 7 — Rendimiento

**Tiempo:** 49 s · **guion:** ≈ 116 palabras

**Abre con:** «Lo que se midió, desde dónde y lo que sigue sin medirse.»

**Dice:**
1. k6 v1.0.0 desde fuera del clúster, por internet y TLS hasta el borde: el camino
   público, no loopback. Corrida del 30 de noviembre, de 21:45 a 21:48 UTC.
2. Media 40,62 milisegundos; p95 **47,59** contra un techo de 500; p99 **51,08**;
   máximo **104** contra 2 000; cero por ciento de fallos.
3. Cuatro peticiones por segundo sostenidas tres minutos: 720 peticiones, 1440
   comprobaciones, todas correctas, cero `429`; los dos pods del gateway no registran
   un rechazo del limitador.
4. El script trae `valparaiso-demo`, que no existe en el pitch: por eso
   `-e ZONE_ID=05101`. Y el HPA no escaló: es holgura, no escalado, y su captura
   sigue pendiente.

**En pantalla:**
- El resumen de umbrales de la corrida del administrador de la VM, con su hora:
  `p(95)<500` → `47.59 ms`, `max<2000` → `104 ms`, `rate<0.01` → `0.00 %`; 720
  peticiones, 1 440 comprobaciones, `4.00 req/s` durante `3m00.0s`, 0 fallos.
- La invocación completa, para responder «¿desde dónde?»: `k6 run -e TOKEN="$TOKEN"
  -e BASE_URL=https://api.34-176-126-138.sslip.io -e ZONE_ID=05101
  deploy/load/k6-risk.js`, lanzada el 2026-11-30 de 21:45:38 a 21:48:39 UTC desde
  fuera del clúster. Nada de `localhost`; el token no se imprime.
- Los logs de los dos pods del gateway durante la ventana: las 720 respuestas son
  `200` y no hay una línea de rechazo del limitador. De ahí el cero `429`.
- `backend/deploy/load/k6-risk.js`, líneas 1 a 15: la cabecera con las dos
  invocaciones —la local y la del borde del pitch— y la advertencia de que
  `valparaiso-demo` no existe fuera del seed local; líneas 9 y 10, la invocación del
  pitch con `-e ZONE_ID=05101`; líneas 39 y 40, los umbrales acordados.
- `backend/docs/observability-measurement.md`, líneas 112 a 190: la medición local
  con Prometheus, que es la otra mitad y la que está acotada —ninguna petición
  llevaba token, así que mide el middleware—. Sus p50 y p95 de milisegundos bajos
  son bordes de bucket, no valores interpolados.
- Si el documento queda en pantalla y alguien lee «five targets»: su propia consulta filtra
  cinco jobs (`up{job=~"jobs|risk|gateway|prevention|inference"}`, líneas 40 y 181),
  mientras `backend/deploy/local/prometheus.yml` raspa seis, porque también incluye
  `rabbitmq`. El scrape son seis; la consulta de ese documento, cinco. Se dice si preguntan.
- El mismo documento, líneas 191 a 210, «What this does not prove», mientras se
  dice que la medición local es del middleware. Es la parte que se señala con el cursor.
- `kubectl -n firewatch get pods -A`: trece pods `Running` antes y después de la
  corrida, sin reinicios nuevos.
- `kubectl -n firewatch get hpa` antes y después: dos réplicas por servicio en los
  dos extremos y ninguna escala; el detalle está en el bloque 11.

---

## Bloque 8 — Seguridad

**Tiempo:** 47 s · **guion:** ≈ 110 palabras

**Abre con:** «Lo que está implementado se demuestra con una petición rechazada.»

**Dice:**
1. Keycloak emite y el gateway verifica firma, emisor, audiencia y expiración; dos
   cuotas, antes de autenticar y por sujeto, con `429` y `Retry-After`.
2. CORS exacto, cuerpo de 8 KB, SQL parametrizado, redirect URI exacto y TLS 1.3 con
   Let's Encrypt.
3. Dos lecturas: trece pods non-root, seccomp `RuntimeDefault`, sin escalada y sin
   capabilities; los cinco servicios propios con raíz de solo lectura; Keycloak,
   Postgres y RabbitMQ no, porque escriben.
4. Sondas dentro de un pod: Keycloak a Postgres, permitido en 48 milisegundos; a
   riesgo y RabbitMQ, denegado en cinco segundos; riesgo tiene dos endpoints vivos: el
   tiempo de espera es la política.

**En pantalla:**
- La lectura del `securityContext` de los trece pods, tomada por el administrador de la
  VM el 2026-11-30 a las 21:49:09 UTC: `runAsNonRoot: true`,
  `seccompProfile: RuntimeDefault`, `allowPrivilegeEscalation: false` y
  `capabilities.drop: [ALL]` en todos;
  `readOnlyRootFilesystem: true` en gateway, inference, jobs, prevention y risk, y
  **no** en keycloak, postgres ni rabbitmq, que escriben su propio sistema de archivos
  (uid y fsGroup 1000 y 999). Es lectura: `kubectl -n firewatch get pods -o json`, sin
  tocar nada.
- El par de sondas, corrido por el administrador de la VM el 2026-11-30 a las 21:49:59
  UTC dentro del pod `keycloak-548cb4d674-cd2f5` con `kubectl exec`, sin crear un solo
  objeto: a
  `postgres:5432` **permitido**, salida 0, conectado en 48 ms; a `risk:8080`
  **denegado**, salida 124, corte a los 5 007 ms; a `rabbitmq:5671` **denegado**,
  salida 124, corte a los 5 008 ms.
- El control que hace válido el par: el Service `risk` tiene dos endpoints vivos,
  `10.244.0.30` y `10.244.0.32`, así que el corte de cinco segundos es la política y
  no un servicio caído; el CNI es kindnet.
- Terminal: `curl -i` a `/v1/risk/latest` sin `Authorization`, con el `401` y el
  cuerpo de error a la vista.
- Terminal: una ráfaga corta de `curl` sin token hasta el `429`, mostrando
  `Retry-After: 1`.
- Terminal: `curl -sS -o /dev/null -D - -X OPTIONS -H 'Origin: https://firewatch-pitch.pages.dev' -H 'Access-Control-Request-Method: GET' https://api.34-176-126-138.sslip.io/v1/risk/latest`
  con el `204` y el `Access-Control-Allow-Origin` exacto; y el mismo `OPTIONS` con
  `-H 'Origin: https://example.com'`, que responde sin cabecera CORS.
- Terminal: `echo | openssl s_client -connect api.34-176-126-138.sslip.io:443 -servername api.34-176-126-138.sslip.io 2>/dev/null | openssl x509 -noout -subject -issuer -dates -ext subjectAltName`,
  con `subject=CN=api.34-176-126-138.sslip.io`, `issuer=… O=Let's Encrypt`,
  `notBefore=Nov 17 2026`–`notAfter=Feb 15 2027` y el `X509v3 Subject Alternative Name`
  con el mismo host a la vista; y en la cabecera del mismo `s_client`,
  `Protocol : TLSv1.3`, `Cipher : TLS_AES_128_GCM_SHA256` y `Verify return code: 0 (ok)`.
  Medido así el 2026-11-30 contra `api.` y contra `auth.`, que responde `404` en
  `/health` a propósito.
- Navegador: el endpoint de autorización del realm con el `redirect_uri` exacto
  (`https://firewatch-pitch.pages.dev/`) muestra el formulario; con
  `https://firewatch-pitch.pages.dev/cache` y con `https://evil.example/` Keycloak
  responde `400`. Medido el 2026-11-30: uno acepta, los otros no. El cliente
  `firewatch-demo` es público, con flujo estándar y `PKCE S256`, y sus `webOrigins` son
  la misma URL: no hay secreto de cliente que guardar.
- La sesión completa, sin terminal de por medio: formulario, `code` y token como los
  hace el navegador, y después `GET /v1/risk/zones`,
  `GET /v1/risk/latest?zone_id=05101` y `GET /v1/risk/history?zone_id=05101`
  responden `200` con `demo-admin` y con `demo-viewer`. Medido el 2026-11-30.
- `backend/services/gateway/internal/handler/gateway.go`, líneas 236 a 285: el orden
  real de las compuertas —health, `/metrics` fuera de cuota, cuota agregada, bearer,
  cuota por sujeto—.
- `backend/deploy/k8s/overlays/pitch/Caddyfile`: el borde desplegado, que es el que se
  acaba de saludar. `backend/deploy/prod/Caddyfile` es el runbook histórico y ya no se
  enseña en este bloque.
- `backend/deploy/k8s/overlays/pitch/README.md`, sección «Diferencias con `overlays/delivery`,
  solo para el pitch»: la pata de Caddy a ingress-nginx es loopback y no verifica
  certificado. Se dice si el mandante pregunta qué cubre el handshake que se acaba de
  mostrar.

---

## Bloque 9 — Monitoreo/observabilidad

**Tiempo:** 40 s · **guion:** ≈ 93 palabras

**Abre con:** «Monitoreo: Prometheus y Grafana en el local, no en el clúster.»

**Dice:**
1. Seis targets raspados cada quince segundos —los cinco servicios y RabbitMQ—,
   todos en uno; siete reglas validadas con `promtool`, que no es haber disparado.
2. Tablero local: ocho paneles, ninguno en «No data», seis servicios respondiendo,
   p95 de cinco a setenta milisegundos.
3. Dos rarezas: predicciones de nivel alto en cero, porque la demo no tiene zonas de
   banda alta; y 5xx en cero con el eje autoscalado a diez mil por ciento.
4. En el clúster no hay monitoreo: no hay tablero que abrir.

**En pantalla:**
- Grafana en `http://localhost:3000`, tablero «FireWatch — operación», medido por el
  administrador de la VM el 2026-11-30 a las 22:07:35 UTC: ocho paneles, ninguno en
  «No data»; los servicios en
  `1` en gateway, inference, jobs, prevention, rabbitmq y risk; las colas muertas de
  jobs y risk en `0`; p95 por servicio entre 5 y 70 ms; eventos publicados activos en
  jobs y risk; distribución de riesgo activa sólo en `bajo`; el trabajo más antiguo en
  cola en `-1`, que es el «no job queued» del exportador. Prometheus: seis targets,
  todos `up=1`.
- Las dos rarezas, dichas antes de que las pregunten: **predicciones de nivel alto en
  `0`** porque los datos de demo no tienen zonas de banda alta —no es un panel roto—,
  y **tasa de 5xx en `0 %` con el eje autoescalado a `10 000 %`** porque la serie es
  plana en cero: el porcentaje grande es del eje, no de los errores.
- `curl -s http://localhost:9090/api/v1/query --get --data-urlencode 'query=up'`
  con las seis series en `1`: `jobs`, `risk`, `gateway`, `rabbitmq`, `prevention` e
  `inference`.
- `backend/deploy/local/alerts.yml`, y la salida de `promtool check rules` que el
  documento de medición transcribe en sus líneas 78 a 90.
- La otra mitad de la frase, en la terminal de la VM:
  `kubectl get pods -A | grep -iE "grafana|prometheus|monitor"` sin ninguna línea, y
  `docker ps` con sólo `firewatch-edge` (`caddy:2.10-alpine`) y
  `firewatch-control-plane` (`kindest/node:v1.33.1`). Medido el 2026-11-30: el clúster
  desplegado no trae monitoreo.
- Si al grabar el tablero no carga, se muestra el archivo de aprovisionamiento
  `backend/deploy/local/grafana/dashboards/firewatch-overview.json` y se dice que la
  lectura es del 2026-11-30 y que ahora no está arriba; no se inventa un panel.

---

## Bloque 10 — CI/CD y despliegue

**Tiempo:** 49 s · **guion:** ≈ 115 palabras

**Abre con:** «Lo que corre solo en GitHub, y el despliegue que ya corrió solo.»

**Dice:**
1. Doce workflows. Por servicio: formato, integridad de módulos, pruebas con `-race`,
   `vet` y `govulncheck`; después la imagen con SBOM y procedencia, y el escaneo
   Trivy, que rompe el job ante un hallazgo.
2. Integración levanta el compose entero, corre las suites contra base de datos, el
   smoke con resiliencia y valida los dos contratos.
3. Una compuerta agregada sobre ocho workflows exige `success` en todos: `skipped` y
   `cancelled` cuentan como rechazo.
4. Y el despliegue ya no falta: *Pitch VM CD* corrió sobre `main`, aplicó el overlay en la
   VM y cerró con `==> done:`; *Pitch Pages CD* publicó la página.

**En pantalla:**
- `.github/workflows/_go-service.yml`, líneas 26 a 63: los pasos de calidad, el
  `docker build --sbom=true --provenance=true` y el escaneo Trivy.
- `.github/workflows/integration.yml`, líneas 1 a 40: el compose entero, las suites
  y las dos validaciones de contrato.
- `.github/workflows/pitch-main-ci.yml`, líneas 72 a 105: el job `aggregate` y su
  regla de exigir `success` en los ocho.
- La pestaña *Actions*, corrida `46493135119` de *Pitch VM CD*: once segundos de compuerta
  de CI, el job *Deploy that SHA on the pitch VM* con sus `==>` por etapa y el
  `answered 204` del borde al final; la corrida anterior, `46490191051`, falló dieciséis
  segundos después de empezar y se reejecutó, y eso también se muestra si preguntan.
- La corrida `46494049854` de *Pitch Pages CD*, con el `Deployment complete!` y el
  `https://firewatch-pitch.pages.dev/ serves this build (743c7b93…) with status 200`.
- `backend/deploy/k8s/overlays/pitch/CD.md`, sección «Qué observar»: la tabla de lo que
  estas dos corridas imprimen, para leer el log junto al documento.
- `backend/deploy/k8s/base/workloads.yaml`, líneas 96 a 110: `readinessProbe` y
  `livenessProbe` del gateway, que es lo que la corrida esperó antes de dar el `204`.

---

## Bloque 11 — Costos, escalabilidad y disponibilidad

**Tiempo:** 42 s · **guion:** ≈ 99 palabras

**Abre con:** «Costo, capacidad y recuperación: lo medido y lo que sigue siendo
objetivo.»

**Dice:**
1. Costo hoy: una VM, Cloudflare Pages y un equipo, sin cifra medida ni factura
   citada.
2. HPA por CPU al setenta por ciento, entre dos y seis réplicas. Con cuatro peticiones
   por segundo no escaló: dos réplicas por servicio y el pico fue riesgo, con
   veinticinco por ciento del objetivo. Holgura medida, no prueba de escalado.
3. Recuperación: RPO de quince minutos y RTO de una hora; el simulacro mide 12,859
   segundos contra 3 600.
4. Ese simulacro es local: entrega a almacenamiento, retención, cifrado y `CronJob` no
   están implementados.

**En pantalla:**
- `backend/deploy/k8s/base/autoscaling.yaml`, líneas 12 a 35: el HPA del gateway y
  su política de ventanas.
- Terminal: `kubectl -n firewatch get hpa` junto a `kubectl get deployments`, antes y
  después de la corrida de carga del 2026-11-30: dos réplicas por servicio en los dos
  extremos, y la CPU del gateway de 1 % a 7 %, jobs de 7 % a 9 %, prevention de 1 % a
  2 % y risk de 7 % a **25 %**, todas contra un objetivo del 70 %. Es holgura medida
  bajo carga medida, no un escalado: el `ReplicaSet` que cambió sigue sin captura.
- `backend/docs/db-backup-restore.md`, líneas 212 a 230: la tabla de evidencia
  medida, con los cuatro tiempos y los dos techos.
- `backend/docs/db-backup-restore.md`, líneas 39 a 42: la lista de lo que el
  simulacro **no** implementa.
- La misma pestaña *Actions* de la corrida `46493135119`: el `kubectl get pods` con
  `postgres-0 1/1 Running` y `rabbitmq-0 1/1 Running (2 restarts)`, para mostrar que la
  base y el broker también corren en el clúster; y el `kubectl get pods -A` medido el
  2026-11-30: trece pods `Running` sin reinicios, salvo `rabbitmq-0`, cuyos dos son del
  arranque de la VM.

---

## Bloque 12 — Cierre técnico

**Tiempo:** 35 s · **guion:** ≈ 85 palabras

**Abre con:** «Cierre técnico: qué está implementado, qué está probado y qué queda pendiente.»

**Dice:**
1. De las 64 filas, 52 cerradas y 12 abiertas; dos de las doce ya tienen captura y la
   tabla las muestra validadas. El tag marca el corte de entrega, no la aprobación de
   producción.
2. Tres pendientes: entrenar con incendios observados, el Go/No-Go de producción y el
   escalado del HPA junto al RTO de servicio medido.
3. La optimización más grande es de datos: meteorología de días sin incendio por
   comuna y fecha, más CONAF.

**En pantalla:**
- La diapositiva final con la tabla de tres columnas, y el cursor recorriendo la
  tercera columna de arriba abajo.
- `odd/tasks/v1-produccion.md`, líneas 1 a 6: el estado con los conteos 52 y 12. Esos
  conteos no se reescriben aquí: la tabla de la diapositiva muestra `V1-H-06` y
  `V1-H-11` del lado validado porque ya tienen su captura del 2026-11-30, mientras el
  acta las sigue contando entre las doce abiertas hasta que ese documento las cierre.
- Si queda tiempo, `backend/training/REPORT-synthetic.md`, líneas 38 a 50: la nota
  de cierre del 2026-11-30, que deja el frente del modelo real como el que reabre.

---

## Qué queda «por confirmar», y qué lo confirmaría

Esta es la lista completa. Lo que está medido se dice como medición, con su hora; lo
que sigue abierto se nombra como abierto. Ningún elemento de aquí se promete como
captura.

| Elemento | Estado | Qué lo confirmaría |
| --- | --- | --- |
| Modelo `synthetic-provenance-rehearsal-v1` sirviendo en el clúster | Sí, y por el camino que se despliega: el artefacto viaja en el overlay (`services/inference/testdata/synthetic-demonstration-v1.json`), `inference` lo monta y lo sirve, y su línea de arranque lo declara; `risk` trae compilado el clasificador de esa versión, la enruta a `inference` y el registro tiene su fila (`backend/services/risk/migrations/022_synthetic_demonstration_artifact.sql`). El clasificador efectivo se resuelve por lote: activación explícita o `MODEL_ID` | Ya está; en grabación se muestran la línea `inference_ready` con `"model_version":"synthetic-provenance-rehearsal-v1"` y el `model_version` del último lote publicado, que es la misma versión |
| Tablero de Grafana «FireWatch — operación» renderizando | Sí, medido el 2026-11-30 a las 22:07:35 UTC en el Compose local: ocho paneles, ninguno en «No data», seis servicios en `1`, colas muertas en `0`, p95 entre 5 y 70 ms. El clúster desplegado sigue sin ningún pod de monitoreo | Ya está. En la grabación se muestran las dos rarezas antes de que las pregunten: predicciones de nivel alto en `0` porque la demo no tiene zonas de banda alta, y 5xx en `0 %` con el eje autoescalado a `10 000 %` porque la serie es plana |
| Reporte de carga k6 con `p(95)<500`, `max<2000`, `rate<0.01` | Sí, medido el 2026-11-30, 21:45:38–21:48:39 UTC, desde fuera del clúster por internet y TLS hasta el borde público: `p(95)<500` → **47,59 ms**, `max<2000` → **104 ms**, `rate<0.01` → **0,00 %**; 720 peticiones a 4,00 req/s durante 3 minutos, 0 % de fallos y cero `429` | Nada más para la carga. El escalado del HPA y el RTO de servicio siguen en las dos filas siguientes |
| Escalado del HPA observado | Medido el 2026-11-30, antes y después de la corrida de carga: dos réplicas por servicio en los dos extremos y la CPU del gateway 1 %→7 %, jobs 7 %→9 %, prevention 1 %→2 %, risk 7 %→25 %, contra un objetivo del 70 %. No escaló: es holgura medida bajo carga medida, no prueba de escalado | `kubectl -n firewatch get hpa` junto a `kubectl get deployments` en la misma captura, con el `ReplicaSet` que cambió |
| RTO del servicio medido en ≤ 15 min | No medido; es distinto del RTO de base de datos | Cronometrar una recuperación de servicio completa y registrarla con hora de inicio y de fin |
| Swagger UI interactiva | No existe en el repositorio | Servir el YAML con un visor dentro del repositorio; hoy el contrato es el archivo |
| Credenciales de demostración contra el realm desplegado | Verificado el 2026-11-30: `demo-admin` (`admin`, `viewer`) y `demo-viewer` (`viewer`) iniciaron sesión completa contra el realm desplegado y leyeron `/v1/risk/zones`, `/v1/risk/latest?zone_id=05101` y `/v1/risk/history?zone_id=05101` con `200`. `demo-analista` no existe en ese realm. Las contraseñas siguen en el Secret `pitch-demo-users` y no se transcriben aquí | Nada más para grabar: la sesión ya se hizo. Para el entregable, las contraseñas se escriben donde el §10 las pida, que es **P1** de `LINKS_PROYECTO.md` |
| Cambio de la página publicado por *Pitch Pages CD* | Sí: la corrida `46494049854` publicó y verificó el build `743c7b93…` a las 19:21:41Z del 2026-11-30 | Nada más: el `200` con el hash del `index.html` es la comprobación que el propio workflow hace |
| TLS verificado en el entorno de destino | Sí, medido el 2026-11-30: TLS 1.3 con `TLS_AES_128_GCM_SHA256`, `Verify return code: 0 (ok)`, certificado de Let's Encrypt (YE1) para `CN=api.34-176-126-138.sslip.io` con el mismo host en el `SAN`, válido del 2026-11-17 al 2027-02-15. En `auth.` el handshake es el mismo y su `/health` responde `404` por diseño | Ya está; cubre la pata navegador → Caddy, no la pata loopback Caddy → ingress-nginx, que no verifica certificado por diseño del overlay |
| Corrida de *Pitch VM CD* en verde | Sí: corrida `46493135119` sobre `main` en `20fefdef…`, `success` a las 19:15:02Z, job de despliegue de 4 min 38 s, `==> done:` a las 19:19:56Z | Ya está; la anterior, `46490191051`, falló 16 s después de empezar y se reejecutó |
| Clúster que se queda quieto durante la ventana de grabación | Sí, revisado el 2026-11-30: trece pods `Running` sin reinicios desde el despliegue (salvo los dos de `rabbitmq-0`, ambos del arranque de la VM), ningún `CronJob`, crontabs de usuario vacíos, `/etc/cron.d` sólo con `e2scrub_all` y `sysstat`, ningún temporizador de systemd en la ventana, `unattended-upgrades` a las 06:34 UTC y sólo con orígenes de Ubuntu —Docker viene de su propio repositorio—, `Automatic-Reboot` apagado, `onHostMaintenance: MIGRATE` y ningún workflow de GitHub programado | Ya está; si se graba a otra hora, se repite `kubectl get pods -A` antes de empezar |

---

## Lo que no se dice en esta cápsula

Estas frases están prohibidas por el §12 del instructivo y por el propio
repositorio. Si alguna aparece en un ensayo, se corta:

- Una exactitud, una precisión, un F1 o un `p99` que el repositorio no registre. El
  informe publica PR-AUC, ROC-AUC, Brier y recall en el umbral, y el único `p99`
  registrado es el de la corrida de carga del 2026-11-30 —51,08 ms—; cualquier otro, no.
- «El modelo entrenado con datos reales está desplegado.» El que está desplegado y
  sirviendo es `synthetic-provenance-rehearsal-v1`, entrenado sobre un panel sintético;
  entrenar con incendios observados es el hito siguiente. Las dos cosas son ciertas a la
  vez: el modelo está servido de punta a punta y sus datos son sintéticos.
- «El modelo no está servido.» Falso: está desplegado, `inference` lo ejecuta y `risk` lo
  usa para clasificar cada lote publicado, con su `model_version` y su marca sintética en
  el lote. Lo pendiente es entrenarlo con incendios observados, no servirlo.
- «El sistema está en producción.» El Go/No-Go de producción sigue sin aprobar; lo desplegado
  es el entorno del pitch (`backend/deploy/k8s/README.md:9`).
- «El modelo predice incendios reales.» No está validado contra incendios observados: su
  probabilidad describe el panel sintético que lo entrenó. Lo que sí está probado, de punta
  a punta, es el camino que lo sirve: artefacto, contrato y lote publicado.
- «El HPA escaló con la carga.» No escaló: el 25 % de riesgo sobre un objetivo del 70 %
  es holgura medida, no un escalado, y el `ReplicaSet` que cambió sigue sin captura.
- «El tablero de Grafana muestra…» como si estuviera en la VM o como si estuviera
  verificado sin haberlo mirado. Está medido en el Compose local el 2026-11-30, y el
  clúster desplegado no trae ningún pod de monitoreo.
- «Los cinco targets» o «las cinco series» de Prometheus. Son seis: los cinco servicios y
  RabbitMQ.
- «Hay un usuario analista en el realm desplegado.» No lo hay: ese realm tiene dos
  cuentas, `demo-admin` y `demo-viewer`.
- Una cifra de costo cloud. Hay una VM y un Pages, y ninguna cifra medida que los respalde.

---

## Lista de verificación antes de grabar

1. `curl -sS -o /dev/null -w '%{http_code}\n' https://api.34-176-126-138.sslip.io/health/ready`
   devuelve `204`, y `https://firewatch-pitch.pages.dev/` abre con la página de entrada.
2. La pestaña *Actions* tiene a la vista la corrida `46493135119` de *Pitch VM CD* y la
   `46494049854` de *Pitch Pages CD*, ambas en verde.
3. Se inicia sesión **una vez** contra el desplegado antes de grabar, y la sesión queda
   abierta. Si la cuenta de demostración no entra, se resuelve `P1` antes de grabar, no
   durante.
4. Si se graba el bloque de observabilidad, el local está arriba:
   `docker compose --profile observability up -d --build`, `http://localhost:9090` responde
   y la consulta `up` devuelve seis series en 1. En la VM no hay Prometheus ni Grafana que
   esperar: el bloque se graba contra el local y se dice.
5. `backend/training/out/synthetic/manifest.json` existe; si no, se regenera con los
   comandos del informe o se muestra el comando en vez del archivo.
6. Todos los archivos que un bloque nombra están abiertos en el editor **antes** de
   grabar, no durante.
7. Ningún `.env` en pantalla, ningún token en pantalla, ninguna credencial en el
   historial del shell. Si un valor se imprimió, se rota.
8. Cronómetro por bloque. Los 570 s del reparto son el objetivo; el techo es 600.
