# Manual de usuario — 3 a 5 minutos

Guion para la cápsula Manual de Usuario del entregable 6 (§8 del instructivo) y para
cualquier explicación del sistema a una persona no técnica. Duración objetivo: **4:48**.

**Cómo se graba.** Una sola toma, pantalla compartida, cursor visible. Se abre la página
en `http://localhost:4173` con una sesión ya probada minutos antes, se deja una comuna
elegida, y se graba sin cortes. Cada bloque `>` es lo que se dice. El minuto entre
paréntesis es el punto de la toma en el que empieza el bloque, para poder rehacer uno sin
regrabar todo.

**Cómo se lee la trazabilidad.** Cada frase entre comillas angulares, dentro de un bloque
de narración, es texto que existe en el código y que la grabación muestra en pantalla. Todas
llevan su `archivo:línea`: en la tabla del apartado 3, o en la misma línea donde se citan.
Si una frase no lleva ninguno de los dos, no se dice.

---

## 1. Presupuesto de tiempo

Calibración: **125 palabras por minuto**. Cuenta: `palabras ÷ 125 × 60 = segundos`.

| # | Paso (§8) | Empieza en | Segundos asignados | Palabras | Segundos leídos |
|---|---|---|---|---|---|
| 1 | Cómo acceder al sistema | 00:00 | 40 | 80 | 38,4 |
| 2 | Pantalla inicial y funciones disponibles | 00:40 | 42 | 84 | 40,3 |
| 3 | Cómo realizar la consulta principal | 01:22 | 38 | 77 | 37,0 |
| 4 | Cómo interpretar el resultado | 02:00 | 44 | 89 | 42,7 |
| 5 | Uso de mapa, dashboard e historial | 02:44 | 42 | 86 | 41,3 |
| 6 | Mensajes, alertas y errores frecuentes | 03:26 | 45 | 91 | 43,7 |
| 7 | Limitaciones de uso relevantes | 04:11 | 37 | 73 | 35,0 |
| — | **Total** | | **288** | **580** | **278,4** |

Aritmética del total: `80 + 84 + 77 + 89 + 86 + 91 + 73 = 580 palabras`, y
`580 ÷ 125 × 60 = 278,4 s ≈ 4:38` de voz. El presupuesto asignado suma
`40 + 42 + 38 + 44 + 42 + 45 + 37 = 288 s = 4:48`, así que la toma cierra en **4:48**,
dentro de la ventana de 3 a 5 minutos del §8 y con 12 s de margen antes del límite.

Si hay que dejarlo en 3 minutos: se recortan los pasos 2 y 5 (navegación) y se conservan
el 3, el 4 y el 7. El paso 7 no se recorta nunca: es el que evita que el mandante crea que
el sistema mide riesgo real.

---

## 2. Guion

### Paso 1 · Cómo acceder al sistema (00:00 · 40 s)

> FireWatch se abre en el navegador, en el puerto 4173, escrito como «localhost» y no como
> «127.0.0.1». Esta pantalla no tiene campos de contraseña: tiene dos pestañas, «Iniciar
> sesión» y «Crear cuenta», y un botón, «Continuar con mi cuenta». Al pulsarlo se abre el
> servicio de cuentas de la organización. Ahí se escribe usuario y contraseña; FireWatch
> nunca ve esa contraseña. Mientras vuelve, la página dice «Abriendo el inicio de sesión…».
> Para salir, «Cerrar sesión», al final de la barra.

**Qué se muestra:** la página de entrada completa, el botón, la pantalla del servicio de
cuentas (se tapa la contraseña) y la vuelta a la aplicación.

**Qué no se muestra:** ningún campo de credencial dentro de FireWatch, porque no existe.
La propia tarjeta lo dice: «FireWatch nunca ve tu contraseña…»
(`frontend/src/views/AuthView.tsx:334-336`).

### Paso 2 · Pantalla inicial y funciones disponibles (00:40 · 42 s)

> Ya adentro, la pantalla inicial es «Estado de la zona». A la izquierda está el menú, con
> doce vistas en tres bloques. Prevención: Territorio, Panel ejecutivo, Infraestructura,
> Historial de lotes, Comparador, Acciones preventivas, Observaciones de campo y Simulador.
> Información: Fuentes y servicios y Procesamiento. Coordinación: Alertas del territorio y
> Registro de actividad. Arriba hay cuatro atajos: Mapa, Historial, Acciones y Panel. Lo que
> cada persona puede hacer lo decide el perfil que la organización le asigne, y el servidor
> lo verifica en cada petición.

**Qué se muestra:** el menú completo, abriendo y cerrando los tres grupos, y el recorrido
por los cuatro atajos sin entrar a ninguna vista.

**Ojo con el número:** son doce vistas, no catorce. La barra tiene doce destinos
(`frontend/src/app/routes.ts:53-78`); no hay vistas ocultas.

### Paso 3 · Cómo realizar la consulta principal (01:22 · 38 s)

> La consulta principal se hace en Territorio, y es una sola: pedir el lote de una comuna.
> Primero se elige la comuna en «Zona consultada»; después se pulsa «Solicitar datos». La
> página pide ese lote y sigue su publicación: mientras se prepara dice «Consultando el
> último lote…», y cuando el lote se publica la ficha se actualiza sola, sin recargar. Si
> todavía no hay comuna elegida, la ficha dice «Selecciona una zona para consultar el
> último lote.»

**Qué se muestra:** el desplegable, la elección de una comuna, el clic en «Solicitar
datos», el avance y la ficha que se llena sola.

**Si el lote tarda:** no se corta la toma ni se pulsa dos veces. El botón queda
deshabilitado mientras la petición está en curso
(`frontend/src/views/OverviewView.tsx:1339`), y la página anuncia el avance en su propia
línea de estado.

### Paso 4 · Cómo interpretar el resultado (02:00 · 44 s)

> La ficha se llama «Último lote publicado». Arriba aparece el nivel y, debajo, la frase
> «Clasificación informada por el servicio»: el nivel lo calcula el servidor, no la página.
> Junto al título, la marca «ENTRADA SINTÉTICA · SIN CALIBRACIÓN», y la advertencia
> completa: entradas sintéticas, no representan riesgo real observado, regla propia no
> oficial. «Factores» muestra cuánto aportó cada variable y «Cómo lo calculó la regla»
> explica la aritmética: ese aporte no es una causa del incendio ni un pronóstico. Y
> «Prioridad regional» ubica la comuna frente a las demás.

**Qué se muestra:** la ficha completa, desplazándose despacio por el nivel, la marca
sintética, los factores, la explicación de la regla y la prioridad regional.

**Lo que no se dice:** que el nivel sea una probabilidad. No lo es: la etiqueta que la
página muestra encima del número es «Clasificación informada por el servicio», y el aviso
del lote sintético está en el mismo panel
(`frontend/src/views/OverviewView.tsx:115-116`, `:1306`).

Si la comuna elegida no trae factores, la ficha lo dice con una frase propia: «No hay
factores disponibles para esta comuna.»
(`frontend/src/views/OverviewView.tsx:1382`). Conviene tenerla a mano para no improvisar
una explicación de la ausencia.

### Paso 5 · Uso de mapa, dashboard e historial (02:44 · 42 s)

> El mapa se llama «Vista territorial de las comunas» y tiene su leyenda: bajo, medio,
> alto, información insuficiente y sin evaluación para esta zona. Se hace clic en una comuna
> y queda seleccionada; una comuna sin lote no se pinta como riesgo bajo, se pinta sin
> evaluación. El «Panel ejecutivo» es el tablero: niveles, cobertura, variación reciente,
> zonas críticas y alertas. «Historial de lotes» guarda la serie, y la ausencia de datos no
> se convierte en un nivel bajo. Y la ficha se descarga en PDF.

**Qué se muestra:** el mapa con la leyenda, dos clics en comunas distintas, el Panel
ejecutivo, el Historial de lotes y el botón «Descargar ficha PDF».

**Nota de honestidad del mapa:** el relieve es ilustrativo y la capa de vegetación es
sintética y declarada. Que la geografía sea real no significa que el riesgo sea observado.

### Paso 6 · Mensajes, alertas y errores frecuentes (03:26 · 45 s)

> Si no hay sesión, la página dice «Inicia sesión para…» y nombra la acción que falta. Si la
> sesión se venció: «Tu sesión expiró. Vuelve a entrar.» En Acciones preventivas hay dos
> vacíos que no son fallas: «El servicio no devolvió acciones preventivas.» y «No hay
> acciones que coincidan con este filtro.», con el botón «Limpiar filtros». Si el servidor
> niega la lectura, la página lo dice y muestra el identificador de la petición. Y las
> alertas: «Alertas del territorio» es un registro, no un canal; no envía correos ni avisos.

**Qué se muestra:** el vacío de la lista, el filtro sin resultados, el botón «Limpiar
filtros» y la vista de alertas con sus dos etiquetas de alcance.

**Por qué importa:** el mandante va a preguntar si llega un correo cuando sube el riesgo.
La respuesta es no, y la pantalla lo dice en sus propias palabras: «REGISTRO, NO UN CANAL»
y «SIN ENVÍO DE AVISOS» (`frontend/src/views/NotificationsView.tsx:740-741`).

Si el acceso no se completa antes de entrar, la línea de estado de la página de entrada lo
explica y permite reintentar: «No se completó el acceso: el servicio de cuentas no devolvió
una sesión válida o el intento se canceló. Puedes intentarlo de nuevo.»
(`frontend/src/views/AuthView.tsx:94`).

### Paso 7 · Limitaciones de uso relevantes (04:11 · 37 s)

> Tres límites, sin adornos. Uno: el modelo es sintético; sus salidas no son probabilidades
> calibradas ni una medida de exactitud, y el repositorio lo advierte con esa misma frase.
> Dos: el entorno es local; el despliegue en la nube está escrito y probado en un clúster
> local, pero en Google Cloud no hay nada provisionado. Tres: FireWatch no reemplaza a
> CONAF ni a SENAPRED, y el modelo entrenado con datos reales sigue pendiente.

**Qué se muestra:** la marca sintética de la ficha, el aviso de alcance de la entrada y el
panel de versión de modelo, sin entrar a nada técnico.

---

## 3. De dónde sale cada texto que se cita

Toda frase entre comillas angulares de este guion existe en el árbol, en la línea que se
indica. Las que no están en esta tabla llevan su `archivo:línea` en la misma línea donde se
citan. La regla es la misma: si una frase no tiene ninguna de las dos referencias, se quita
del guion antes de grabar.

| Texto citado | Archivo y línea |
|---|---|
| «Iniciar sesión» (pestaña) | `frontend/src/views/AuthView.tsx:37` |
| «Crear cuenta» (pestaña) | `frontend/src/views/AuthView.tsx:38` |
| «Continuar con mi cuenta» (botón) | `frontend/src/views/AuthView.tsx:276` |
| «Abriendo el inicio de sesión…» | `frontend/src/views/AuthView.tsx:88` |
| «No se completó el acceso: el servicio de cuentas no devolvió una sesión válida o el intento se canceló. Puedes intentarlo de nuevo.» | `frontend/src/views/AuthView.tsx:94` |
| «FireWatch nunca ve tu contraseña…» (aviso de la tarjeta) | `frontend/src/views/AuthView.tsx:334-336` |
| «Cerrar sesión» (botón de la barra) | `frontend/src/components/Shell.tsx:217` |
| «Estado de la zona» (título de la vista inicial) | `frontend/src/views/OverviewView.tsx:1250` |
| Nombres de las doce vistas y sus tres grupos | `frontend/src/app/routes.ts:53-78` |
| Atajos «Mapa», «Historial», «Acciones», «Panel» | `frontend/src/components/ProductNav.tsx:17-21` |
| «Zona consultada» (etiqueta del desplegable) | `frontend/src/components/map/MapPanel.tsx:200` |
| «Solicitar datos» (botón) | `frontend/src/views/OverviewView.tsx:1343` |
| «Consultando el último lote…» | `frontend/src/views/OverviewView.tsx:114` |
| «Selecciona una zona para consultar el último lote.» | `frontend/src/views/OverviewView.tsx:113` |
| «Último lote publicado» (título de la ficha) | `frontend/src/views/OverviewView.tsx:1292` |
| «Clasificación informada por el servicio» | `frontend/src/views/OverviewView.tsx:1306` |
| «ENTRADA SINTÉTICA · SIN CALIBRACIÓN» (marca) | `frontend/src/views/OverviewView.tsx:1254` |
| «Entradas de demostración sintéticas: no representan riesgo real observado… Clasificación por regla propia no oficial.» | `frontend/src/views/OverviewView.tsx:115-116` |
| «Factores» (título de la lista) | `frontend/src/views/OverviewView.tsx:1360` |
| «Cómo lo calculó la regla» (título) | `frontend/src/views/OverviewView.tsx:1384` |
| «Prioridad regional» (título) | `frontend/src/views/OverviewView.tsx:1393` |
| «No hay factores disponibles para esta comuna.» | `frontend/src/views/OverviewView.tsx:1382` |
| «Vista territorial de las comunas» (título del mapa) | `frontend/src/components/map/MapPanel.tsx:195` |
| Leyenda «BAJO», «MEDIO», «ALTO», «INFORMACIÓN INSUFICIENTE», «Sin evaluación para esta zona» | `frontend/src/components/map/MapPanel.tsx:92-98` |
| «Panel ejecutivo» (título del tablero) | `frontend/src/components/executive/ExecutivePanel.tsx:85` |
| «Historial de lotes» (título de la vista) | `frontend/src/views/HistoryView.tsx:571` |
| «Descargar ficha PDF» (botón) | `frontend/src/views/OverviewView.tsx:1452` |
| «Inicia sesión para …» (frase única de la página sin sesión) | `frontend/src/app/sessionCopy.ts:36` |
| «Tu sesión expiró. Vuelve a entrar.» | `frontend/src/app/sessionCopy.ts:13` |
| «El servicio no devolvió acciones preventivas.» | `frontend/src/views/ActionsView.tsx:1146` |
| «No hay acciones que coincidan con este filtro.» | `frontend/src/views/ActionsView.tsx:1125` |
| «Limpiar filtros» (botón) | `frontend/src/views/ActionsView.tsx:1134` |
| «REGISTRO, NO UN CANAL» / «SIN ENVÍO DE AVISOS» (etiquetas de alertas) | `frontend/src/views/NotificationsView.tsx:740-741` |
| «Alertas del territorio» (título de la vista) | `frontend/src/views/NotificationsView.tsx:729` |
| «Registro de actividad» (título de la vista) | `frontend/src/views/AuditView.tsx:172` |
| «Entorno de demostración: entrada sintética, sin calibración y no oficial. No reemplaza a CONAF ni a SENAPRED.» | `frontend/src/views/AuthView.tsx:229` |

**Frase que se puede decir pero no es literal:** «Los registros se muestran como la API los
devuelve; la ausencia de datos no se convierte en un nivel bajo» es el sentido de
`frontend/src/views/HistoryView.tsx:575-577`; en el guion se dice parafraseada. Si se
prefiere leerla textual, hay que decirla completa, porque cortarla a la mitad cambia lo
que la página promete.

---

## 4. Pasos que no tienen pantalla, y qué se dice en su lugar

El §8 pide siete pasos; el producto cubre seis con una pantalla propia. Este es el hueco,
dicho en voz alta y sin rellenarlo:

| Lo que un manual suele mostrar | Lo que existe hoy | Qué se dice en la cápsula |
|---|---|---|
| Pantalla de cuenta: cambiar nombre, correo o contraseña | **No existe en FireWatch.** La cuenta se administra en el servicio de cuentas | «FireWatch no tiene una pantalla de cuenta propia y nunca pide ni recibe esa contraseña» (`frontend/src/views/AuthView.tsx:358-359`) |
| Recuperar contraseña | **No existe.** No hay flujo de recuperación en la página | No se menciona. Si preguntan: se resuelve en el servicio de cuentas, y la página no enlaza a una consola que no puede prometer que responda |
| Administrar perfiles o permisos desde la aplicación | **No existe.** Los perfiles los asigna la organización y el servidor los verifica | «Los permisos de la cuenta nueva los asigna la organización; esta página no los concede y el servidor los verifica en cada petición» (`frontend/src/views/AuthView.tsx:302-304`) |
| Panel con exactitud, precisión o recall del modelo | **No existe, y no debe dibujarse.** No hay métricas medidas contra incendios reales | Se declara como limitación en el paso 7; no se muestra un número |

---

## 5. Las limitaciones, en palabras del presentador

Este bloque no se resume ni se suaviza. Es lo que el repositorio ya sostiene, y se dice con
el mismo peso que las funciones.

1. **El modelo es sintético y sus salidas no son probabilidades calibradas ni exactitud.**
   La advertencia del repositorio es literal y así se cita: «Do not present these synthetic
   outputs as calibrated probabilities or model accuracy.» (`backend/README.md:150`). En la
   página, la misma idea está en la marca «ENTRADA SINTÉTICA · SIN CALIBRACIÓN» y en el
   aviso del lote (`frontend/src/views/OverviewView.tsx:115-116`).
2. **El entorno es local.** La pila corre en esta máquina y se abre en `localhost:4173`
   (`README.md:35`, `README.md:44`). Lo que se muestra es un entorno de demostración, no un
   sistema operando en producción.
3. **El despliegue en la nube está pendiente.** Los manifiestos de Kubernetes existen y se
   ejercitaron en un clúster local, pero «Nothing has been provisioned in Google
   Cloud» (`backend/deploy/k8s/README.md:5`), y la variante de un solo servidor para la
   presentación tampoco se aplicó nunca en un clúster
   (`backend/deploy/k8s/README.md:11`).
4. **No hay modelo entrenado con datos reales ni observaciones reales de incendios.** «The
   trained model and real data sources are still pending.» (`README.md:59`), y el backend
   usa solo datos de demostración: «It does not estimate real wildfire risk.» (`README.md:57`).
5. **FireWatch no reemplaza a CONAF ni a SENAPRED.** Lo dice la propia página de entrada,
   antes del acceso (`frontend/src/views/AuthView.tsx:229`).

**Cómo cerrar la cápsula.** Después del punto 5, una sola frase y se corta:

> Eso es FireWatch: prioridad para decidir, evidencia para verificar. Todavía con datos
> sintéticos, y lo decimos en pantalla.
