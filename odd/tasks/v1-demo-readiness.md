# V1 — Ola de arreglos de demo (sesión, shell, lenguaje, mapa, ciclo manual)

**Objetivo:** sacar el interior del sistema de la cara del usuario y hacer que la sesión no muera en mitad de una acción, para que la página sea defendible en la presentación del martes. No cierra ninguna de las 18 filas de aceptación: la aceptación es del responsable.
**Rama:** `fix/v1-demo-readiness` desde `dev` `cf68ebb`. Runners: `cd frontend && npm run verify`; `cd backend/services/risk && GOWORK=off go test -count=1 ./internal/...`.

## Specs

**S1 — Autorización del plan (textual).**

> «Hola, quiero que primero analices lo entregado por la otra sesión y que tu generes el plan de fixeo, luego me dices lo que se va a hacer, como se hará y ahí revisamos si te doy el ok para empezar implementación»

**S2 — Alcance autorizado (textual).**

> «Todo menos el contrato de alertas, si es necesario puedo abrir más sesiones de orquestadores para poder paralelizar trabajo y no hagas todo tu solo»

**S3 — Páginas internas (textual).**

> «Retirarlas del menú y del router (recomendado)»

**S4 — Alertas (textual).**

> «Renombrar y explicar ahora; dos marcas después (recomendado)»

**S5 — La sesión se renueva; un 401 no destruye la vista.**
1. Una respuesta `401` a una petición autenticada intenta exactamente una renovación de acceso.
2. Si la renovación tiene éxito, la petición original se reintenta y el usuario conserva la vista y los datos ya cargados.
3. Si la renovación falla, la vista permanece montada y aparece el texto «Tu sesión expiró. Vuelve a entrar.» con un botón que inicia sesión; no se navega a una pantalla vacía.
4. El flujo de sesión expirada no muestra ninguna cadena con «La API rechazó el token (401)» ni códigos de estado. La retirada de esa frase del resto del producto pertenece a T7 (`S10.1`) y debe quedar fuera del código al cerrar la ola.
5. El flujo de inicio de sesión sigue siendo el SSO existente; no se añaden campos de credenciales al producto.
6. Mientras la sesión está expirada no se intenta ninguna renovación más hasta que el usuario vuelve a entrar: una encuesta de fondo no puede generar una tormenta de peticiones al endpoint de tokens.
7. La renovación y el reintento viven en un único transporte compartido que usan `core/api.ts`, `core/infrastructure.ts`, `core/notifications.ts` y `core/history-csv.ts`; ninguno de ellos decide por su cuenta terminar la sesión.
8. El aviso de sesión expirada es un `role="alert"` montado sobre el espacio de trabajo, no bloquea el resto de la página y su botón inicia el flujo de acceso existente. El estado público de sesión conserva su forma y el espacio de trabajo no se desmonta ni pierde el estado de zona ya cargado.

**S6 — Cuenta.**
1. «Gestionar mi cuenta» abre una página que responde correctamente y muestra la cuenta, o deja de existir como enlace.
2. La palabra «Keycloak» no aparece en ninguna cadena de usuario.

**S7 — Páginas que no son producto.**
1. Las rutas `pending`, `status` y `session` dejan de existir en el router y en la navegación.
2. Las vistas `PendingView.tsx`, `StatusView.tsx` y `SessionView.tsx` se eliminan con sus pruebas.
3. Lo útil de roles queda en la cuenta como una sección breve de producto («Qué puedes hacer»), sin rutas Go ni tokens de guardia.

**S8 — Shell.**
1. «Más destinos» se cierra al cambiar de ruta, con `Escape` y con clic fuera, y devuelve el foco al disparador.
2. El panel se ancla al borde final del botón que lo abre, sin separación vertical, y abre hacia la izquierda; conserva la altura máxima vigente y nunca cubre el control de cierre de sesión en 1280, 1366 y 1440 px.
3. El indicador permanente «Gateway» desaparece; el estado de los servicios solo se muestra cuando está degradado.
4. La línea «ESTÁS EN …» desaparece; el cambio de ruta sigue anunciándose a lectores de pantalla mediante una región viva oculta visualmente.

**S9 — Tipografía legible.**
1. Existe una escala `--text-*` en `tokens.css` y el cuerpo usa `1rem`.
2. Ningún texto renderizado baja de `12px`.
3. El texto normal mide contraste ≥ 4.5:1 y el texto grande ≥ 3:1, medido, no estimado.

**S10 — Lenguaje de producto.**
1. Ninguna cadena de usuario contiene `POST /v1/jobs`, los códigos `202`, `401`, `403`, ni las palabras `token`, `payload`, `hash de parámetros`, `fixture`, `gateway`, `Keycloak`, ni rutas `/v1/...`.
2. Se usa el glosario de este documento; los términos internos se sustituyen, no se explican.
3. La procedencia de una evaluación se lee «programado» o «manual», nunca `scheduler` ni `evaluation_trigger`.

**S11 — La estación de trabajo se entiende y pide datos.**
1. Sin comuna seleccionada, la estación dice cómo elegir una.
2. Hacer clic en una comuna abre su ficha con nombre, nivel y hora.
3. La ficha muestra quién evaluó y de qué modo (programado o manual).
4. La ficha ofrece «Solicitar datos» y ejecuta el flujo de solicitud ya existente, mostrando el progreso sin salir del mapa.
5. Las contribuciones se muestran con dos decimales como máximo y las etiquetas `GRD-I1-PASS` / `GRD-I2-PASS` no se muestran.

**S12 — El ciclo manual cubre el catálogo.**
1. `POST /v1/risk/cycle/run` publica el mismo conjunto de zonas que el ciclo programado, no la zona heredada.
2. La respuesta conserva su forma actual, y `evaluation_trigger='manual'` con `evaluated_by` del sujeto verificado.
3. Se mantiene el rechazo de una evaluación manual sin actor.
4. Una prueba reproduce el defecto antes del arreglo (una sola zona) y lo niega después.

**S13 — Infraestructura honesta.**
1. La página declara que el catálogo es sintético, de demostración.
2. La exposición se explica en una frase llana y el `#N de M` se lee como prioridad relativa, no como puesto de un ranking real.
3. Los puntos sintéticos no se dibujan como si fueran cartografía real.
4. El artefacto «3652» sobre el desglose por zona se reproduce y desaparece; si no se reproduce, se informa y no se toca a ciegas.

**Glosario vinculante.**

| Término interno | Término de producto |
| --- | --- |
| job, lote, `POST /v1/jobs` | solicitud de análisis |
| 202, 403, 401 | (no se muestran; se describe el resultado) |
| token, sesión rechazada | «Tu sesión expiró. Vuelve a entrar.» |
| payload | datos |
| fixture | datos de demostración |
| gateway | (se elimina) |
| Keycloak | cuenta / sesión |
| incorporar / dar por conocido | usar estos registros / descartar hallazgos |
| exposure 61/100, puesto #1 de 3 | exposición relativa (61/100), prioridad alta (1 de 3) |

## Tasks

**T1 — Sesión renovable.** `S5`. Ruta: escritor acotado. Riesgo 2 y 3: toca autenticación y el límite de API que consumen todas las vistas.
- Renovación de acceso con reintento único y estado «expirada» que conserva la vista; copy en `app/sessionCopy.ts`. Transporte compartido único: la decisión de renovar o expirar deja de estar duplicada en cuatro capas.
- Se espera que la unidad supere el heurístico de ~400 líneas: es un solo mecanismo de autenticación y separarlo en dos escritores los pondría a editar el mismo límite. Se registra como corte único.
- Superficie: `frontend/src/core/session.ts`, `frontend/src/core/api.ts`, `frontend/src/core/authorized-request.ts`, `frontend/src/core/infrastructure.ts`, `frontend/src/core/notifications.ts`, `frontend/src/core/history-csv.ts`, `frontend/src/app/sessionCopy.ts`, `frontend/src/App.tsx`, `frontend/src/components/SessionExpiryNotice.tsx`, `frontend/src/views/InfrastructureView.tsx`, `frontend/src/views/ActionsView.tsx`, `frontend/src/views/ObservationsView.tsx`, `frontend/tests/core/session.test.ts`, `frontend/tests/core/api.test.ts`, `frontend/tests/core/authorized-request.test.ts`, `frontend/tests/components/session-expiry-notice.test.tsx`, `frontend/tests/views/infrastructure.test.tsx`, `frontend/tests/views/actions.test.tsx`, `frontend/tests/views/observations.test.tsx`, `frontend/tests/views/audit.test.tsx`, `frontend/tests/views/overview.test.tsx`.
- Verificación: `cd frontend && npm run verify`; prueba nueva que fija «401 → una renovación → reintento», «renovación fallida → vista montada + aviso», «sin tormenta de renovaciones» y «un 401 de infraestructura, notificaciones o historial no cierra la sesión».

**T2 — Shell.** `S8`. Ruta: escritor acotado. Riesgo: ninguno; prueba visual y de teclado.
- Causa reproducida: el panel no queda abierto por un manejador ausente, sino porque `ProductNav.tsx:115-121` lo **reabre** cuando la ruta cambia por fuera del menú. Se retira la rama y su maquinaria.
- Superficie: `frontend/src/components/ProductNav.tsx`, `frontend/src/components/Shell.tsx`, `frontend/src/styles/product-nav.css`, `frontend/tests/app/shell.test.tsx`, `frontend/tests/app/router.test.tsx`, `frontend/tests/a11y/shell-sidebar-accessibility.test.tsx`, `frontend/tests/a11y/heading-hierarchy.test.tsx`, `frontend/tests/styles/layout-padding.test.tsx`.
- Verificación: `cd frontend && npm run verify`; prueba de cierre por ruta, `Escape` y foco devuelto.

**T3 — El ciclo manual cubre el catálogo.** `S12`. Ruta: escritor acotado backend. Riesgo 3: cambia la cobertura de un endpoint con consumidor.
- Superficie: `backend/services/risk/internal/cycle/`, `backend/services/risk/internal/source/`, `backend/services/risk/internal/handler/cycle.go`.
- Verificación: `cd backend/services/risk && GOWORK=off go test -count=1 ./internal/...`; prueba que hoy publica una zona y debe publicar el catálogo.

**T4 — Infraestructura honesta.** `S13`. Ruta: escritor acotado. Riesgo: ninguno; prueba visual.
- Depende de T1 (`InfrastructureView.tsx`).
- Superficie: `frontend/src/views/InfrastructureView.tsx`, `frontend/src/domain/priority.ts`, `frontend/src/core/infrastructure.ts`, `frontend/tests/views/infrastructure.test.tsx`, `frontend/tests/domain/priority.test.ts`.
- Verificación: `cd frontend && npm run verify`; reproducción del «3652» antes de tocarlo.

**T5 — Cuenta y retiro de páginas internas.** `S6`, `S7`. Ruta: escritor acotado. Riesgo 3: retira rutas que un enlace guardado podría usar.
- Superficie: `frontend/src/views/AuthView.tsx`, `frontend/src/views/SessionView.tsx`, `frontend/src/views/StatusView.tsx`, `frontend/src/views/PendingView.tsx`, `frontend/src/app/routes.ts`, `frontend/src/App.tsx`, `frontend/src/components/ProductNav.tsx`, `frontend/src/core/session.ts`, `frontend/tests/views/`, `frontend/tests/app/`.
- Depende de T1 (`core/session.ts`) y T2 (`ProductNav.tsx`); no corre en paralelo con ellos.
- Verificación: `cd frontend && npm run verify`; las tres rutas dejan de resolver y la cuenta responde.

**T6 — Tipografía.** `S9`. Ruta: escritor acotado. Riesgo: ninguno; contraste medido.
- Superficie: `frontend/src/styles/tokens.css`, `frontend/src/styles/app.css`, `frontend/src/styles/product-nav.css`.
- Depende de T2 (`product-nav.css`).
- Verificación: `cd frontend && npm run verify`; medición de contraste registrada en el informe.

**T7 — Lenguaje de producto.** `S10`. Ruta: escritor acotado. Riesgo: ninguno; sólo cadenas.
- Superficie: `frontend/src/views/JobsView.tsx`, `frontend/src/views/SourcesView.tsx`, `frontend/src/views/ActionsView.tsx`, `frontend/src/views/AuditView.tsx`, `frontend/src/views/NotificationsView.tsx`, `frontend/src/views/InfrastructureView.tsx`, `frontend/src/domain/prevention.ts`, `frontend/src/domain/source-quality.ts`, `frontend/src/domain/batch.ts`, `frontend/src/app/sessionCopy.ts`, `frontend/tests/app/shell.test.tsx`, `frontend/tests/views/auth.test.tsx`, `frontend/tests/views/session.test.tsx`, `frontend/tests/views/history.test.tsx`, `frontend/tests/views/jobs.test.tsx`.
- Retira la frase «La API rechazó el token (401)» de `sessionCopy.ts` y actualiza las pruebas que la fijan; si T5 ya borró `views/session.test.tsx`, no se recrea. Depende de T1 y T5.
- Incluye `S4`: «Notificaciones» pasa a «Alertas del territorio» y la página dice quién las recibe y que hoy es un registro.
- Verificación: `cd frontend && npm run verify`; `grep` de términos prohibidos en JSX igual a cero.

**T8 — Estación de trabajo.** `S11`. Ruta: escritor acotado. Riesgo: ninguno; llamada nueva a un flujo existente.
- Superficie: `frontend/src/views/OverviewView.tsx`, `frontend/src/views/CompareView.tsx`, `frontend/src/components/territory/AerialWorkstation.tsx`, `frontend/src/components/map/MapPanel.tsx`, `frontend/tests/views/`.
- Depende de T1 y T7.
- Verificación: `cd frontend && npm run verify`; prueba de la solicitud disparada desde la ficha.

**T9 — Cierre del lenguaje: la frase de sesión y los restos.** `S10`. Ruta: escritor acotado. Riesgo: ninguno.
- «Conecta un token autorizado…» (`sessionCopy.ts` `idleCopy` y su espejo en `ActionsView.tsx:89`) sale del producto; once aserciones en `map-panel`, `overview`, `compare`, `observations`, `simulator` y `operational-status` se re-apuntan a la frase nueva sin perder su garantía.
- Restos de `ActionsView` (ocho cadenas), las rutas internas que `OverviewView` imprime en pantalla (`/v1/risk/vegetation` en :466 y :1581, `/v1/risk/zones` en :1615, `/v1/risk/history` en :1625, `/v1/risk/batches` en :1637, `/v1/models` en :1681, fijadas por `tests/views/overview.test.tsx:1768`), la rama `reason === 'rejected'` que quedó inalcanzable en `MapPanel`, `.actions-detail > h3` a 13 px con la expectativa de `tests/a11y/heading-hierarchy.test.tsx:413`, y el borrado del código inerte declarado: `InfrastructureMap.tsx` sin consumidor, iconos sin uso en `ui.tsx`, reglas `.permissions-panel` en `app.css`.
- Superficie: `frontend/src/app/sessionCopy.ts`, `frontend/src/views/ActionsView.tsx`, `frontend/src/views/OverviewView.tsx`, `frontend/src/components/map/MapPanel.tsx`, `frontend/src/styles/app.css`, `frontend/src/components/ui.tsx`, `frontend/src/components/map/InfrastructureMap.tsx`, `frontend/tests/a11y/heading-hierarchy.test.tsx`, `frontend/tests/views/actions.test.tsx`, `frontend/tests/views/overview.test.tsx`, `frontend/tests/views/compare.test.tsx`, `frontend/tests/views/observations.test.tsx`, `frontend/tests/views/simulator.test.tsx`, `frontend/tests/domain/operational-status.test.ts`, `frontend/tests/map/map-panel.test.tsx`, `frontend/tests/styles/*`.

**Orden de ejecución (superficies compartidas).**
- Tanda 1: `T1`, `T2`, `T3`.
- Tanda 2: `T4`, `T5`, `T6`, `T7`.
- Tanda 3: `T8`. T1 entrega primero `InfrastructureView.tsx` y `ActionsView.tsx`; por eso T4 y T7 esperan a la tanda 2.
- Ninguna tanda tiene dos unidades con el mismo archivo. Los commits van por unidad, y el mensaje dice qué `S#` cubre.

## Log

- **L1 — Petición original, textual.** «Hola, quiero que primero analices lo entregado por la otra sesión y que tu generes el plan de fixeo, luego me dices lo que se va a hacer, como se hará y ahí revisamos si te doy el ok para empezar implementación». Contexto recibido de otra sesión (evidencia, no requisito): stack `docker compose -p firewatch-demo` en `:4173`/`:8080`/`:8081`, cinco usuarios demo, semilla de 2 comunas y 7 acciones con vigencia de ~13 minutos; 44 filas abiertas / 18 cerradas sin aceptación ejercida; siete correcciones a ese informe verificadas en código (no existe renovación de token; «Suficiente/Insuficiente» son evidencia en `ActionsView`, no en Fuentes; la matriz de roles no imprime números de línea; el contrato de alertas es `unread|read|dismissed`; `evaluation_trigger`/`evaluated_by` sí se muestran en Procesamiento; no existe el literal `3652`; el fixture fija un `ZoneID` único).
- **L2 — Decisiones del responsable, textuales.** Alcance: «Todo menos el contrato de alertas, si es necesario puedo abrir más sesiones de orquestadores para poder paralelizar trabajo y no hagas todo tu solo». Páginas internas: «Retirarlas del menú y del router (recomendado)». Alertas: «Renombrar y explicar ahora; dos marcas después (recomendado)».
- **L3 — Se abre el documento antes de la primera escritura de código.** Rama `fix/v1-demo-readiness` desde `dev` `cf68ebb`. Previsión de carga: ~2 050 líneas autoradas en 8 unidades, es decir ~5 cortes de commit; estrategia de entrega `ask-on-risk` (no se empuja, no se abre PR y no se fusiona sin que el responsable lo pida). Nada de las 18 filas de aceptación se cierra por esta ola, y `V1-P-03`, `PM-12` y `V1-D-04` quedan explícitamente fuera.
- **L4 — `T2` se detuvo antes de escribir; causa reproducida y superficie corregida.** La suite del área ya existe en `frontend/tests/app/shell.test.tsx:223-610` —no en `frontend/tests/components/`, como suponía el documento— y contiene una sección explícita de la navegación global con apertura, `Escape`, foco y cierre por ruta. La causa del síntoma quedó reproducida: `ProductNav.tsx:115-121` termina en `setOpen(fromMenu ? false : activeInDisclosure)`, de modo que cualquier cambio de ruta que el panel no provocó —Atrás/Adelante, enlace en página, hash editado— sobre un destino agrupado lo deja **abierto**; hoy está fijado como intencional por `tests/app/shell.test.tsx` y `tests/app/router.test.tsx:160`. Veintidós aserciones en tres suites fijan además el indicador «Gateway» permanente, la línea «ESTÁS EN …», la reserva de 300 px y la altura máxima del panel, todas fuera de la superficie autorizada.
  - **Decisiones.** Se retira la rama de reapertura; el panel se ancla al borde final del disparador, sin separación vertical, abriendo hacia la izquierda, y la garantía de no cubrir el cierre de sesión se conserva por construcción —el disparador precede a la tableta de sesión— reescribiendo la aserción de declaraciones de `tests/a11y/shell-sidebar-accessibility.test.tsx:326-356` a la nueva declaración; `max-height: min(70dvh, 520px)` no se toca, así que `scripts/check.mjs` queda fuera. La línea visible «ESTÁS EN …» desaparece y el anuncio de ruta se conserva en una región viva oculta visualmente, para no dejar el cambio de hash mudo. `S8.2` y `S8.4` quedaron reescritos arriba.
  - **Superficie.** Se sustituyen las dos rutas nuevas por las suites existentes: `tests/app/shell.test.tsx`, `tests/app/router.test.tsx`, `tests/a11y/shell-sidebar-accessibility.test.tsx`, `tests/a11y/heading-hierarchy.test.tsx`, `tests/styles/layout-padding.test.tsx`. No se crea ningún archivo de prueba paralelo.
- **L5 — `T1` se detuvo antes de escribir; el límite de API no era el único dueño de la decisión.** Evidencia observada: además de `core/api.ts:305-311`, los transportes `core/notifications.ts:207,293`, `core/infrastructure.ts:454` y `core/history-csv.ts:203` llaman a `resetSession('rejected')` por su cuenta, así que un `401` leyendo catálogo, alertas o historial habría seguido cerrando la sesión aunque `api.ts` se arreglara. `views/*:108/291/88` no resetean nada: solo formatean el fallo.
  - **Por qué no cabía en la superficie original.** La conducta exigida por `S5` está fijada por pruebas fuera de la unidad: `tests/views/audit.test.tsx:418` y `tests/views/overview.test.tsx:804,817` exigen `signed-out` con motivo `rejected`; seis archivos más fijan la frase de `sessionCopy.ts:14`. Y el estado «expirada» no puede expresarse como `status`, porque `App.tsx:55` monta el espacio de trabajo solo con `signed-in` y `store.ts:209` limpia el estado de zona al salir de ahí. También `sessionStorage` ya está permitido en `session.ts` por la compuerta `scripts/check.mjs:164-167`, cuyo comentario queda obsoleto al guardar ahí el token de renovación: se anota como pendiente de documentación, no se toca una compuerta.
  - **Decisiones.** Un transporte compartido (`core/authorized-request.ts`) es el único que decide renovar o expirar; los cuatro consumidores lo usan y ninguno cierra la sesión por su cuenta (`S5.7`). La expiración viaja por un canal aparte y el estado público conserva su forma, de modo que el espacio de trabajo y el estado de zona sobreviven; el aviso es un `role="alert"` montado en `App.tsx` (`S5.8`). Tras una renovación fallida no se reintenta hasta que el usuario vuelve a entrar, para que una encuesta de fondo no genere una tormenta (`S5.6`). `S5.4` se acota al flujo nuevo: la frase sale del resto del producto en T7, que ya está autorizado, y se añade esa superficie a T7.
  - **Carga.** La unidad crece a 21 rutas y probablemente supera las 600 líneas: es un solo mecanismo de autenticación, y partirla en dos escritores los pondría a editar el mismo límite. Se registra como un corte único, con la carga de revisión declarada al responsable.
- **L6 — `T3` cerrada en `0cf4ab1`; verificación propia y brecha declarada.** 7 archivos, +462/−33. `GOWORK=off go test -count=1 ./internal/...` dio 15/15 `ok`, ejecutado por el orquestador y no solo reportado. Prueba de reversión en copia aislada (`mktemp -d` con `services/risk` y `contracts`): con `zones: options.Zones` la prueba nueva falla con «the manual run published 1 zone(s), want the catalogue (38)»; con `resolveCoverage` pasa. El verificador independiente `gentle-ai-verify` **no fue admitido**: la compuerta solo reconoce la forma `Risk: item N` y este documento escribe «Riesgo 3»; el runtime ordenó no repetir el lanzamiento. Queda pendiente un verificador independiente para T1 y T3 en el cierre, con la declaración en forma canónica; hasta entonces T3 no se declara verificada de forma independiente.
  - **Corte y aviso de tamaño.** El aviso del runtime midió «163 389 líneas en 314 commits desde `main`», pero la base de esta rama es `dev` `cf68ebb`: esa cifra arrastra la historia de `dev`. El corte real es `0cf4ab1`, 7 archivos y +462/−33.
  - **Decisión pendiente para producción.** El ciclo pasa de 1 lote a 39 por vuelta (38 comunas + la fila heredada) cada ~15 min. No se midió la escritura contra una base de datos: para la demo es irrelevante, para producción exige una decisión con números.
- **L7 — `T1` y `T2` cerradas en un corte único.** `npm run verify` en PASS reportado por ambas unidades: 72/72 archivos, 1064/1064 pruebas, lint, typecheck, `check.mjs`, build y smoke; el orquestador re-ejecutó su comprobación antes del commit. `T1` deja el mecanismo en `core/authorized-request.ts` con los cuatro transportes migrados, la expiración en su propio canal y el aviso en `App.tsx`; `T2` retira la reapertura del panel, lo ancla al disparador conservando la garantía de no tapar el cierre de sesión, sustituye «ESTÁS EN …» por una región viva y deja el clúster de salud solo en degradado. **Van juntas porque el shell renderiza el estado que `T1` introduce y su suite fijaba la regla anterior: cualquiera de las dos aislada queda roja por la otra.** Se prefiere un corte grande y verde a dos commits que mienten en el historial.
  - **Pendientes arrastrados, con dueño.** `.session-expiry-notice` sigue sin regla CSS (T6). `NotificationsView.tsx:517-521` y `JobsView.tsx:133-150` no reenvían un rechazo cuando la sesión está expirada, así que la vista calla en vez de explicar (T7). `reason: 'rejected'` ya no lo produce ningún escritor: la rama y su copy técnica son código muerto que sale en T7. El comentario de `scripts/check.mjs:164-167` sobre `sessionStorage` quedó obsoleto (documentación, sin dueño aún). La columna reservada de 300 px junto al disparador es un juicio visual que solo el responsable puede resolver mirando la página.
  - **Reordenación.** T7 pasa a la tanda 3 con T8: comparten `tests/views/session.test.tsx` (T5 lo elimina) y no pueden correr a la vez. Tanda 2 queda en T4, T5 y T6.
- **L8 — `T4` cerrada; «3652» no reproducido y declarado como tal.** La página declara el catálogo sintético, explica la exposición en una frase llana y sustituye el puesto de ranking por «prioridad relativa N de M» mediante `relativePriorityLabel`. Deja de dibujar los puntos ficticios: la columna del lienzo ahora dice qué se omite y por qué. **El artefacto no se tocó**: no hay literal en `frontend/src` ni en `backend`; renderizado contra la forma servida real (cuatro comunas, exposiciones 61/37/24/16) el texto no contiene «3652»; y la única celda que podría componerlo —exposición 36 con prioridad 52— es inalcanzable porque la tabla ratificada solo produce {0,16,22,24,37,40,46,61} y el guardián rechaza cualquier índice que no cuadre con sus cuentas. Una prueba fija el resultado negativo. Lo único que un motor real puede desmentir es un solapamiento visual bajo el título; queda para el ojo del responsable.
  - **Consecuencias.** `components/map/InfrastructureMap.tsx` queda sin uso por ninguna vista: limpieza pendiente, fuera de superficie y con pruebas de contraste que aún lo referencian.
- **L9 — Tanda 2 cerrada en tres commits; verificación propia.** `278d76d` (infraestructura honesta), `1fb20e7` (retiro de las tres páginas y cuenta en la entrada), `dae67a2` (suelo de 12 px y aviso de sesión). `npm run verify` ejecutado por el orquestador sobre el árbol final: 70 archivos, 1025 pruebas, lint, typecheck, `check.mjs`, build y smoke en PASS. El número de pruebas bajó de 1077 a 1025 porque el retiro se llevó 2 707 líneas de vistas y 1 448 de pruebas: es cobertura eliminada con el código, no cobertura rota, y se declara.
  - **Suelo tipográfico.** Las 233 declaraciones por debajo del suelo quedaron en 12 px (cromo) y 13 px (contenido denso); la única excepción es `.actions-detail > h3` a 11 px, fijada por `tests/a11y/heading-hierarchy.test.tsx:413`, con un seguimiento de dos líneas pendiente. La escalera `--text-*` es **documentación, no mecanismo**: la compuerta SC 1.4.4 rechaza `var()` en `font-size` porque tokeniza la declaración, así que cada hoja repite el literal y la sincronización es manual. Hacerla viva exige que la compuerta resuelva `var()` contra `tokens.css`: decisión aparte, no tomada dentro de una ola de presentación.
  - **Riesgo visual declarado.** Doce etiquetas de 12–13 px viven en recuadros posicionados en absoluto (HUD del mapa, brújula, escala, atribución, tooltip de 210 px, círculo de 20 px del paso de acceso). Que quepan no lo decide una hoja de estilos ni jsdom: queda para el ojo del responsable, y ninguna se encogió de vuelta.
- **L10 — Verificador independiente admitido; tres bloqueos y dos correcciones.** `gentle-ai-verify` sobre T1 y T3, esta vez admitido con la forma canónica `Risk: item 2` / `Risk: item 3`. T1 pasó las cláusulas 1, 2, 4 y 6 y falló la 3 y la 5; T3 pasó 2, 4 y 5, con la 1 en paridad y la 3 por una descripción que se contradecía.
  - **Corrección 1 (defecto real).** `core/session.ts` avanzaba la generación al expirar, y dos lectores la usan como clave: se vaciaba el directorio de acciones con su responsable elegido y el resumen ejecutivo volvía a «consultando». La expiración ya no la avanza; el siguiente acceso sí. Consecuencia aceptada y registrada: una lectura ya en vuelo que responde después de expirar se aplica a esta misma sesión, porque fue servida con su propio bearer y el siguiente acceso invalida la generación.
  - **Corrección 2 (defecto real).** `SimulatorView` imprimía `HTTP 401`, `HTTP 403`, `/v1/risk/latest respondió 404` y `no_published_batch`. Ahora nombra el hecho y la salida. Las ramas que conservan `${detail}` muestran códigos distintos de 202/401/403 —evidencia del operador, con pruebas ratificadas— y quedan como decisión de copy aparte.
  - **Corrección 3.** La descripción de `POST /v1/risk/cycle/run` ya no afirma que la cobertura «es el catálogo»; declara que la decide la regla de tres casos, que es lo que el código hace.
  - **Estado final.** Re-verificación: bloqueo 1 cerrado; 2 y 3 parciales, con segunda corrección aplicada. Frontend 1044/1044 y backend 15/15 en la última corrida. `InfrastructureView.tsx` entra en la superficie de T7 porque sigue diciendo «Este catálogo es un fixture ficticio» y `Origen declarado: synthetic_fixture`, que es vocabulario interno en pantalla. `priorityView` imprime `exposure_score` servido sin guardián entero: un payload artesanal podría sacar un decimal; anotado, no parcheado.
