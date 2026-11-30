# Presentación al mandante — 01 de diciembre · 15 minutos

Guion de conducción para la instancia del 01 de diciembre (instructivo §3: «Tiempo máximo
por equipo: 15 minutos. Ese día no se utilizará una presentación PowerPoint tradicional»).

**Las tres etapas del §3, con su duración.** Pitch ejecutivo, 2 minutos. Demostración del
sistema, unos 10 minutos. Resultados y cierre, unos 3 minutos. Total: 15.

**Qué es este archivo.** El orden de las palabras, quién las dice, qué se pulsa y qué hacer
si algo se cae. El texto del pitch está en [`pitch.md`](pitch.md); el de la explicación
para usuario final, en [`manual-usuario.md`](manual-usuario.md). Este documento no repite
esos guiones: los agenda.

---

## 1. Quién habla

| Voz | Nombre | Etapa | Por qué esta voz |
|---|---|---|---|
| **Vocero A** | *[completar]* | Pitch (02:00) | Habla del problema y del valor, no del sistema |
| **Vocero B** | *[completar]* | Demostración (09:30) | Única persona con las manos en el teclado |
| **Vocero C** | *[completar]* | Cierre (03:00) | Cierra con logros, límites y continuidad |

Reglas del reparto:

- **Una sola persona toca el teclado**, y es B. Si A o C necesitan mostrar algo, lo piden y
  B lo hace. Dos manos en el mismo teclado es cómo se pierde un minuto en vivo.
- Si el equipo tiene menos de tres personas, A y C pueden ser la misma voz, con un cambio
  físico visible (pararse, cambiar de lado): el mandante tiene que notar que empieza otra
  etapa.
- Los nombres se escriben en este archivo antes de imprimirlo. Ninguna de las tres voces
  improvisa cifras: si un número no está en `pitch.md`, en `manual-usuario.md` o en el
  informe, no se dice.

---

## 2. Cronograma minuto a minuto

| Desde | Hasta | Etapa | Quién | Qué se dice | Qué se pulsa |
|---|---|---|---|---|---|
| 00:00 | 02:00 | Pitch | A | Los siete bloques de `pitch.md`, 241 palabras, 118 s de presupuesto | Nada. La pantalla queda en la página de entrada, sin sesión |
| 02:00 | 02:30 | Demo · entrada | B | La frase de traspaso y la elección de la cuenta | **Continuar con mi cuenta**, usuario y contraseña en el servicio de cuentas, y la vuelta a la aplicación |
| 02:30 | 02:55 | Demo · pantalla inicial | B | Dónde está cada cosa: menú, mapa, estación de trabajo, ficha | Recorrido por el menú sin abrir vistas; un clic en el mapa sobre una comuna |
| 02:55 | 04:15 | Demo · flujo principal | B | La consulta: una comuna, un lote | **Zona consultada** (elegir Valparaíso), **Solicitar datos**, esperar el avance |
| 04:15 | 05:45 | Demo · resultado | B | Cómo se lee el resultado y qué no significa | Desplazar la ficha **Último lote publicado**; abrir **Factores**, **Cómo lo calculó la regla**, **Prioridad regional** |
| 05:45 | 07:05 | Demo · modelo IA | B | Qué clasifica, con qué versión y con qué límite | Panel **Versión de modelo activa** y, en **Fuentes y servicios**, **Servicios y veredicto operativo** |
| 07:05 | 08:45 | Demo · la orden de trabajo | B | De riesgo a trabajo con evidencia y verificación | **Acciones preventivas**: filtros, **Ver detalle**, **Evidencia y suficiencia**, **Revisión humana de suficiencia**, **Transiciones** |
| 08:45 | 10:10 | Demo · dashboard y mapa | B | La lectura agregada para quien decide | **Panel ejecutivo** y **Infraestructura** |
| 10:10 | 11:30 | Demo · persistencia | B | Que todo queda registrado | **Historial de lotes** y **Registro de actividad** |
| 11:30 | 14:30 | Cierre | C | Logros, limitaciones, recomendaciones y continuidad (45 + 50 + 40 + 45 s) | Nada |
| 14:30 | 15:00 | Reserva | C | Silencio o una pregunta | Nada. Es el colchón para una consulta del mandante |

Aritmética de la demostración: `30 + 25 + 80 + 90 + 80 + 100 + 85 + 80 = 570 s = 9:30`, y
la etapa 1 dura `2:00`. `2:00 + 9:30 + 3:00 = 14:30`, con **30 s** de reserva hasta el
límite de 15 minutos.

**La reserva no se regala.** Si una etapa se pasa, se recorta de la demostración, nunca del
cierre: el §3 pide logros, limitaciones, recomendaciones y continuidad, y esas cuatro cosas
son lo que el mandante se lleva.

---

## 3. El traspaso del pitch a la demostración

Al terminar el bloque 7, A no explica nada más. Dice exactamente:

> «Eso es lo que FireWatch hace. Se lo muestro funcionando.»

Y se sienta. B toma el teclado y pulsa **Continuar con mi cuenta**. No hay pausa entre la
frase y el clic: la frase es la señal para que B empiece.

---

## 4. Guion de la demostración

Cada bloque de abajo tiene una sola idea que el mandante tiene que poder repetir. Se dice
esa idea y se sigue; no se enumeran campos.

### 02:00 · Entrada (30 s)

> «Esta es la puerta del sistema, y no tiene contraseña propia: la cuenta la administra la
> organización. Entro con mi cuenta y vuelvo con una sesión.»

**Qué se pulsa:** **Continuar con mi cuenta** → usuario y contraseña en la pantalla del
servicio de cuentas → vuelta a `https://firewatch-pitch.pages.dev/`.

**Qué no se dice:** que la página verifica permisos. No los verifica: los muestra, y el
servidor decide en cada petición (`frontend/src/views/AuthView.tsx:384-386`).

### 02:30 · Pantalla inicial (25 s)

> «Todo el sistema está en una barra: Territorio para el mapa y el lote, Acciones
> preventivas para el trabajo en curso, Historial para lo publicado y Registro de actividad
> para quién hizo qué. Arriba, cuatro atajos a lo mismo.»

**Qué se pulsa:** abrir y cerrar los tres grupos del menú; un clic en el mapa para que la
ficha se mueva. No se abre ninguna vista todavía.

### 02:55 · Flujo principal (80 s)

> «La consulta es una sola. Elijo la comuna, pido el lote y el sistema lo publica. Mientras
> se prepara, el mapa y la ficha anuncian el avance; cuando termina, la ficha se actualiza
> sola.»

**Qué se pulsa:** **Zona consultada** → una comuna del catálogo (Valparaíso) →
**Solicitar datos**. Se espera sin hablar de más. El botón queda deshabilitado mientras la
petición está en curso; no se pulsa dos veces.

**Qué se dice si tarda:** «El servicio está procesando; el lote se publica cuando termina
el procesamiento, no cuando yo insisto.» Y se sigue esperando. Si a los 90 segundos no hay
lote, se pasa al plan B de la sección 7.

### 04:15 · Resultado (90 s)

> «El nivel lo calcula el servicio, no la página. Mire el detalle: esto está marcado como
> entrada sintética, sin calibración. Y acá abajo está la cuenta que hizo la regla: cuánto
> aportó cada variable. Ese aporte no es la causa del incendio ni un pronóstico: es la
> aritmética con la que se clasificó.»

**Qué se pulsa:** desplazarse por **Último lote publicado**, detenerse en la marca
**ENTRADA SINTÉTICA · SIN CALIBRACIÓN**, abrir **Factores**, luego **Cómo lo calculó la
regla** y **Prioridad regional**.

**Qué no se dice:** ni probabilidad, ni exactitud, ni «el modelo aprendió». Lo que corre es
una regla determinista sobre datos sintéticos.

### 05:45 · Modelo IA (80 s)

> «Acá está la parte del modelo, dicha sin adornos. El sistema tiene un registro de
> versiones: cuál está activa y cuál clasificó el último lote, y las dos pueden no coincidir.
> La clasificación la resuelve el servicio de riesgo y la evidencia de que el servicio de
> inferencia responde se puede consultar. Lo que todavía no hay es un modelo entrenado con
> datos reales: lo que corre es una regla propia, no oficial.»

**Qué se pulsa:** el panel **Versión de modelo activa** en Territorio, y después
**Fuentes y servicios** → **Servicios y veredicto operativo**.

**El límite, en palabras del propio panel:** «Ninguna métrica: no enumera variables,
unidades ni métricas del modelo»
(`frontend/src/views/OverviewView.tsx:1739-1740`). Si el mandante pide exactitud, la
respuesta es esa: no está medida, y el sistema no la inventa.

### 07:05 · La orden de trabajo (100 s)

> «Y acá está lo que separa a FireWatch de un mapa de riesgo. El riesgo se convierte en una
> acción con responsable y fecha. La acción recorre estados: propuesta, asignada, en curso,
> enviada. Para aceptarla hace falta evidencia registrada y una revisión humana de
> suficiencia. El sistema no se cree a sí mismo: pide que una persona firme.»

**Qué se pulsa:** **Acciones preventivas** → un filtro de etapa (**Candidata**, **En curso**,
**En revisión** o **Cerrada**) → **Ver detalle** → **Evidencia y suficiencia** →
**Revisión humana de suficiencia** → **Transiciones**.

**Antes de la presentación:** la cola tiene que tener filas. Se cargan con el comando
documentado `make seed-demo` (`backend/Makefile:27-31`), que deja siete acciones, una por
estado del vocabulario salvo `aceptada` (`backend/scripts/seed_demo_actions.sql:24-32`). Si
la lista está vacía, la página no se rellena con ejemplos: dice «El servicio no devolvió
acciones preventivas.» (`frontend/src/views/ActionsView.tsx:1146`), y eso, en vivo, se lee
como un sistema roto aunque no lo esté.

### 08:45 · Dashboard y mapa (85 s)

> «Para quien decide, el tablero: niveles, cobertura, variación reciente y zonas críticas.
> Y la infraestructura prioritaria, que ordena por exposición. El mapa es geografía real; el
> relieve es ilustrativo y la capa de vegetación es sintética y declarada.»

**Qué se pulsa:** **Panel ejecutivo** → **Infraestructura** → volver a **Territorio** y
pasar el cursor por el mapa.

### 10:10 · Persistencia (80 s)

> «Nada de esto se pierde. El historial guarda lote por lote, y una zona sin datos no se
> convierte en riesgo bajo: se muestra sin evaluación. Y el registro de actividad deja la
> traza de quién consultó y quién escribió.»

**Qué se pulsa:** **Historial de lotes** (cambiar el alcance entre una zona y todas las
zonas) → **Registro de actividad**.

**Cómo se cierra la demostración:** B dice una sola frase y suelta el teclado:

> «Eso es el sistema completo: de la consulta al trabajo, con evidencia y con historial.»

---

## 5. Cierre (11:30 · 3 minutos)

Cuatro bloques de 45, 50, 40 y 45 segundos, en este orden. Los dice C, de pie, sin tocar el equipo.

### 11:30 · Logros (45 s)

> «Lo que quedó construido y funciona hoy, desplegado: un flujo completo de punta a punta —
> consulta, procesamiento, clasificación, resultado, acción preventiva, evidencia, historial
> y registro de actividad. Sobre geografía real de las comunas de la Región de Valparaíso,
> con datos sintéticos declarados. Y con la regla de la casa: el sistema dice lo que no
> sabe.»

### 12:15 · Limitaciones actuales (50 s)

> «Lo que no está, y lo decimos antes de que lo pregunten. El modelo es sintético: sus
> salidas no son probabilidades calibradas ni exactitud del modelo. No hay modelo entrenado
> con datos reales ni observaciones reales de incendios. Lo desplegado es el entorno del
> pitch —la página en Cloudflare y el backend en una VM con Kubernetes—, no producción: la
> aprobación de producción sigue pendiente. Y FireWatch no reemplaza a CONAF ni a
> SENAPRED.»

**De dónde sale cada frase:** `backend/README.md:150`, `README.md:57`, `README.md:59`,
`backend/deploy/k8s/README.md:9` («It is not the production path»),
`odd/tasks/v1-produccion.md:10` y `frontend/src/views/AuthView.tsx:229`. No se agrega nada
que no esté en esos lugares.

### 13:05 · Recomendaciones (40 s)

> «Tres recomendaciones. Una: acordar por escrito los umbrales de riesgo y quién responde
> por cada alerta, porque hoy el sistema registra alertas y no envía avisos. Dos: definir
> qué datos reales entran primero —observaciones meteorológicas y resultado observado de
> incendios—, porque sin eso no hay modelo que valga. Tres: autorizar un entorno aislado
> para medir, porque las cifras de carga y de recuperación están escritas pero no medidas.»

**De dónde sale:** `odd/presentacion-mandante.md` §3, cajas 1 y 2 (umbrales y responsables,
datos reales, entorno de medición), y `backend/docs/architecture.md` para el estado de la
medición. Las tres son recomendaciones, no resultados: se dicen en futuro.

### 13:45 · Continuidad (45 s)

> «El camino siguiente ya está trazado: conectar fuentes reales, entrenar el modelo con
> esos datos, llevar el despliegue del pitch a producción y medir. El sistema está
> construido para eso: la versión del modelo se activa y se revierte desde el registro, y
> cada lote guarda con qué versión se clasificó. Cuando el modelo real exista, entra por
> donde entró el sintético. FireWatch no te dice dónde habrá fuego. Te dice qué hacer
> antes.»

Se calla. No se agrega «gracias»: la última frase es el cierre.

---

## 6. Antes de entrar a la sala (últimos 20 minutos)

1. Abrir `https://firewatch-pitch.pages.dev/` **una vez** y dejarla caliente. Si no carga,
   se pasa al plan B de §7 sin diagnosticar en vivo.
2. `curl -sS -o /dev/null -w '%{http_code}\n' https://api.34-176-126-138.sslip.io/health/ready`
   tiene que responder `204` antes de empezar. Si responde otra cosa, el backend no está
   sirviendo y se pasa al plan B.
3. Iniciar sesión con la cuenta de demostración, elegir Valparaíso, pulsar **Solicitar
   datos** y **no** cerrar la sesión. La pestaña queda con el token en memoria. Las
   credenciales son el pendiente **P1** de [`LINKS_PROYECTO.md`](../../LINKS_PROYECTO.md):
   si no están a mano, se resuelve antes de la presentación, no durante.
4. **Respaldo caliente, detrás:** `cd backend && docker compose up -d`,
   `cd frontend && npm run build:local && npm run serve` y `make seed-demo` dejan la pila
   local lista en `http://localhost:4173`. No se usa si el desplegado responde; está por si
   el borde falla en plena sala. Abrirla como **localhost**, nunca como `127.0.0.1`
   (`README.md:44`).
5. `make demo` en el local — el humo documentado (`backend/Makefile:20-21`); si pasa, el
   respaldo responde. No se corre contra el desplegado en vivo: no hace falta y tarda.
6. Dejar tres pestañas abiertas y en orden: `#overview`, `#actions`, `#history`. Cambiar de
   pestaña es más rápido y más seguro que navegar durante la demo.

---

## 7. Plan B — el servicio desplegado no responde

Tres escalones, en orden. **El primero es el desplegado**; el local es el segundo, no el
primero. No se salta al tercero sin haber intentado los anteriores.

### Escalón 1 · El desplegado no responde

Dos comprobaciones, una vez cada una, y con el reloj a la vista:

```sh
curl -sS -o /dev/null -w '%{http_code}\n' https://firewatch-pitch.pages.dev/                # 200
curl -sS -o /dev/null -w '%{http_code}\n' https://api.34-176-126-138.sslip.io/health/ready  # 204
```

| Lo que devuelven | Qué significa | Qué se hace |
|---|---|---|
| `200` y `204` | El desplegado está bien: el problema es la pestaña, el token o la red del recinto | Se vuelve a la pestaña, se recarga **una vez** y se reinicia la sesión |
| `200` pero no `204` | La página se sirve desde el borde de Cloudflare, pero el backend de la VM no contesta: sin API no hay consulta ni lote | Escalón 2 |
| Nada, o error de DNS | El recinto no tiene salida a internet, o el borde está cayendo | Escalón 2 |

Si la VM se apagó y volvió a encender, el nodo de `kind` puede haber quedado detenido con
Caddy arriba: es el caso que documenta «Apagar y encender» de
[`backend/deploy/k8s/overlays/pitch/README.md`](../../backend/deploy/k8s/overlays/pitch/README.md),
y el remedio (`docker start firewatch-control-plane`) **no se puede ejecutar desde la sala**.
No se intenta: se pasa al escalón 2 y se dice la verdad en una frase.

**Frase para ese momento, sin excusas:**

> «El servidor de la demo no está contestando. Paso a la misma versión corriendo local, que
> es el mismo sistema con los mismos datos.»

### Escalón 2 · La pila local, con el reloj a la vista

`cd backend && docker compose up -d`, `cd frontend && npm run build:local && npm run serve`
y `make seed-demo`. Si en **90 segundos** la página de `localhost:4173` no responde con
sesión, se pasa al escalón 3 sin volver a intentarlo. Un segundo intento en vivo se lee como
un sistema inestable, y no hay tiempo para diagnosticar delante del mandante.

La pila completa son cuatro servicios Go de aplicación, un servicio de inferencia,
PostgreSQL/PostGIS, RabbitMQ y Keycloak (`backend/README.md:3`,
`backend/deploy/k8s/README.md:15`). Si lo que falla es un servicio que no se necesita para el
guion —por ejemplo la observabilidad, que vive en un perfil aparte
(`backend/README.md:58`)— se sigue sin él. Lo que **no** se puede saltar: `gateway`, `jobs`,
`risk`, `prevention` y Keycloak. Si falta cualquiera de esos, se pasa al escalón 3.

### Escalón 3 · La grabación

Aquí está el problema, y se dice tal cual: **no existe una grabación en el repositorio.**
`videos/` y `presentacion_capsula/` existen en el árbol, sin seguimiento en Git, como carpetas
de la estructura de entrega del §9, pero solo contienen su `.gitkeep`: no hay `.mp4`, `.webm` ni ningún otro archivo de
video en el árbol (`git ls-files` no devuelve ningún archivo de video ni ninguna imagen).
Tampoco hay capturas de pantalla versionadas: las que existen en esta máquina están en
`tmp/`, que el repositorio ignora (`.gitignore:52`), y **no son evidencia presentable**:

- Las de `tmp/e2e-review/` y `tmp/demo-check/` son del 2026-10-18 y muestran la barra
  lateral anterior: todavía traen «Aún no implementado» y «Sesión y permisos», dos destinos
  que se retiraron (`frontend/src/app/routes.ts:19-25`). Presentarlas sería mostrar una
  pantalla que ya no existe.
- Las de `frontend/tmp/t8-evidence/shots/` son del 2026-11-27 y la barra ya es la actual,
  pero el catálogo que muestran es el de prueba: la zona se llama «Comuna de prueba A
  (05101)», no «Valparaíso», que es lo que el presentador va a decir en voz alta
  (`frontend/tmp/t8-evidence/shots/base-1440-overview.png`).

**Qué hay que grabar y cuándo.** Antes de la presentación, y **contra el desplegado**, un
solo video de pantalla de **3 minutos** con estos seis cortes, sin edición: entrada y sesión,
mapa con una comuna elegida, **Solicitar datos** hasta la ficha publicada, ficha con la
marca sintética y los factores, **Acciones preventivas** con el detalle y la evidencia, y
**Historial de lotes**. Se guarda como evidencia en `docs/evidencias/` —la carpeta de
evidencias de la estructura del §9— y se abre en una pestaña antes de entrar a la sala. Ese
archivo es el último escalón del plan B y también la prueba de que la demo funcionó el día
que se grabó. Si se graba contra el desplegado, el archivo prueba además que el entorno
presentado era el desplegado; si se graba contra el local, se dice al mostrarlo.

**Lo que sí está capturado y sirve en vivo**, sin inventar nada:

| Recurso | Qué es | Dónde |
|---|---|---|
| `make demo` → `python scripts/smoke.py` | Comando documentado de humo: espera el arranque de identidad, verifica permisos y validación, envía un trabajo, comprueba idempotencia, espera la publicación, consulta historial y auditoría y verifica el enrutado a la cola de descarte | `backend/Makefile:20-21`, `backend/README.md:16` |
| `make seed-demo` | Comando documentado e idempotente que deja publicaciones y siete acciones; `--check` verifica sin escribir | `backend/Makefile:27-31`, `backend/README.md:42` |
| Resultado ya registrado de esos comandos | «`npm run smoke` PASS», «`npm run build:local` exit 0», suites en verde, y el arnés autenticado aislado con «exit 0» | `odd/entrega/informe-datos-y-modelo.md:31`, `backend/docs/synthetic-verification.md:224` |
| `GET /v1/risk/inference/status` | La evidencia documentada del servicio de inferencia, con sus dos respuestas posibles: `not_configured` con `200` o `degraded` con `503` | `backend/README.md:144` |

Ninguno de esos cuatro es una demostración visual: son comandos y resultados ya registrados.
Sirven para sostener una afirmación, no para reemplazar la pantalla.

---

## 8. Plan B — la red o Keycloak fallan en medio de la demo

### Si se cae la red

El plan A depende de internet: la página la sirve Cloudflare y la API vive en una VM. **Una
caída de red en el recinto tumba el plan A**, y por eso el plan B es local: la pila local
habla por loopback —la página en `localhost:4173`, el gateway en `localhost:8080` y Keycloak
en `localhost:8081` (`backend/README.md:24-26`)— y no necesita salida. Si el equipo tiene la
pila local levantada como respaldo (§6, punto 4), la demo continúa ahí sin cambiar el guion.
Si no la tiene, el escalón siguiente es la grabación.

Lo que **no** se hace es improvisar una URL ni presentar desde otro despliegue: lo que está
documentado es el pitch desplegado y el stack local, y nada más.

### Si Keycloak falla con la sesión ya abierta

1. **No recargar la página y no cerrar sesión.** La sesión vive en la pestaña; un F5 la
   pierde. Se navega con las tres pestañas ya abiertas y con el hash en la barra.
2. Seguir en `#actions`, `#history` y `#audit`, que ya tienen su lectura hecha. Si una
   lectura nueva falla, **se muestra el error tal como la página lo escribe**: es una
   demostración honesta de que el sistema no inventa datos, y la página deja a la vista el
   código HTTP y el identificador de la petición
   (`frontend/src/views/ActionsView.tsx:1168-1170`).
3. Si hay que volver a entrar y Keycloak no responde, se pasa a la grabación del escalón 3.

**Frase para ese momento, sin excusas:**

> «Se cayó el servicio de cuentas. La página no lo tapa: dice qué pasó y con qué
> identificador reclamarlo. Paso a la grabación de lo mismo, hecha con este sistema.»

### Si la sesión expira sola

La página muestra «Tu sesión expiró. Vuelve a entrar.» con su botón
(`frontend/src/app/sessionCopy.ts:13`). Se pulsa **Vuelve a entrar**, se completa en
Keycloak y se retoma en la vista donde estaba. Esto no es un plan B: es el camino normal.

---

## 9. Lo que el instructivo pide y el repositorio no puede sostener

Se nombra para que nadie lo rellene con texto plausible en vivo.

| Lo que se pide | Estado real | Cómo se maneja el 01-12 |
|---|---|---|
| Métricas del modelo: exactitud, precisión, recall, F1 (§6; §4 del informe, apartado 13) | **No existen.** El modelo entrenado con datos sintéticos mide al generador, no al fenómeno, y el artefacto no es registrable ni activable | Se declara como limitación en el cierre. No se dibuja un panel de métricas |
| Despliegue en la nube funcionando (§3, §4.7) | **Desplegado para el pitch, no para producción.** La página está en Cloudflare Pages y el backend en la VM del pitch (kind + Caddy): corridas `46493135119` y `46494049854`, ambas en verde el 2026-11-30. En Google Cloud no hay nada provisionado para producción y el Go/No-Go sigue pendiente | Se presenta como entorno del pitch, nunca como producción, y se dice que la aprobación de producción sigue abierta |
| Video del pitch, del manual y cápsula técnica (§2.4-2.6) | **No existen.** `videos/` y `presentacion_capsula/` están vacías salvo `.gitkeep` | Se graban antes del 30 de noviembre. Este guion es el libreto de esas grabaciones |
| Capturas o evidencias de pantalla versionadas (§5) | **No existen.** Las que hay en la máquina están en `tmp/`, ignorado y desactualizado | Se capturan de la build actual y se guardan en `docs/evidencias/` |
| Monitoreo real con métricas y logs (§6) | **Existe en local** con perfil `observability` de Compose (Prometheus y Grafana), sin Alertmanager: las reglas evalúan y no avisan a nadie (`backend/README.md:58`, `odd/presentacion-mandante.md` §2) | No entra en los 15 minutos. Si el mandante lo pide, se muestra el perfil y se dice el límite |
| Cifras de carga (p50, p95, p99, throughput) | **Escritas, no medidas.** El escenario de carga existe; la corrida no (`odd/presentacion-mandante.md` §2) | No se citan números. Se remite al informe |
| Costos | **No hay cifra medida** | No se dice ninguna cifra |

**La regla que ordena todo el día:** lo que no está en el repositorio no se dice en la sala,
ni siquiera para quedar bien. El instructivo §12 lo pide primero y este guion lo cumple
antes de que lo pidan.
