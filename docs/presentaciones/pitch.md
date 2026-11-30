# Pitch ejecutivo — 2 minutos

Guion para la etapa 1 de la presentación al mandante del 01 de diciembre (instructivo §3:
«Pitch ejecutivo — 2 minutos») y para la cápsula de 2 minutos del entregable 5 (§7).

**Cómo se lee este archivo.** Cada bloque `>` es lo que se dice, en voz alta, sin leer
pantalla. Los títulos de cada bloque traen tres datos: los segundos asignados, las
palabras que tiene el bloque y de qué frase del borrador original sale. Debajo de cada
bloque está la indicación de qué se está viendo en pantalla mientras se dice. Las citas de
«Viene de» reproducen el borrador por su idea: sirven para rastrear de dónde salió cada
bloque, no para comparar palabra por palabra.

**Regla de la etapa.** El pitch no lleva PowerPoint (§3: «Ese día no se utilizará una
presentación PowerPoint tradicional»). La pantalla es la página de entrada de FireWatch,
que ya trae tres de los siete elementos escritos. Los otros cuatro se dicen, no se
buscan.

---

## 1. Presupuesto de tiempo y palabras

Calibración: **125 palabras por minuto** de lectura pausada = 2,083 palabras por segundo.
La cuenta de cada bloque es `palabras ÷ 125 × 60 = segundos`.

| # | Elemento (§7) | Segundos asignados | Palabras | Segundos leídos | Margen |
|---|---|---|---|---|---|
| 1 | Problema | 23 | 47 | 22,6 | 0,4 |
| 2 | Solución desarrollada | 22 | 45 | 21,6 | 0,4 |
| 3 | Usuarios y beneficiarios | 17 | 34 | 16,3 | 0,7 |
| 4 | Principales funcionalidades | 14 | 29 | 13,9 | 0,1 |
| 5 | Valor o beneficio | 15 | 30 | 14,4 | 0,6 |
| 6 | Resultado alcanzado | 14 | 29 | 13,9 | 0,1 |
| 7 | Posibilidades de continuidad | 13 | 27 | 13,0 | 0,0 |
| — | **Total** | **118** | **241** | **115,7** | **2,3** |

Aritmética del total: `47 + 45 + 34 + 29 + 30 + 29 + 27 = 241 palabras`, y
`241 ÷ 125 × 60 = 115,68 s`. El presupuesto asignado suma
`23 + 22 + 17 + 14 + 15 + 14 + 13 = 118 s`, por debajo del máximo de 120 s del
instructivo §7 («Duración máxima: 2 minutos»), y deja **2,3 s** de aire para las pausas
entre bloques. Si en el ensayo se pasa de 118 s, se recorta del bloque 5, nunca del 7:
la frase de cierre es la que se recuerda.

---

## 2. Guion

### Bloque 1 · Problema — 23 s · 47 palabras

> La última temporada en la Región de Valparaíso: 570 reportes de incendios y 2.400
> hectáreas afectadas. Predecir el riesgo existe hace años. Lo que no existe es el día
> después. ¿Quién inspecciona el pastizal seco? ¿Quién lo despeja? ¿Quién verifica que se
> despejó? ¿Quién lo deja registrado?

**Viene de:** «La última temporada en la Región de Valparaíso dejó 570 reportes de
incendios y 2.400 hectáreas. La predicción de riesgo existe hace años; el problema es lo
que pasa el día después: quién inspecciona el pastizal seco, quién lo despeja, quién
verifica que se despejó y quién lo registra.»

**Qué se dice y qué no:** las dos cifras se atribuyen a la temporada, no a FireWatch.
La pantalla lo dice en la misma frase («No las calcula FireWatch»), así que no hay que
defenderlas como cálculo propio ni insinuar exactitud.

### Bloque 2 · Solución desarrollada — 22 s · 45 palabras

> El problema no es predecir el riesgo: es ejecutar y verificar el trabajo de prevención.
> FireWatch convierte el riesgo en trabajo hecho: cruza el riesgo con el terreno y emite
> órdenes de inspección priorizadas —acciones preventivas en la pantalla— con evidencia,
> revisión humana y trazabilidad.

**Viene de:** «FireWatch convierte el riesgo en trabajo hecho: cruza el riesgo con el
terreno y emite órdenes de inspección priorizadas con evidencia, verificación y
trazabilidad.»

**Qué se dice y qué no:** «revisión humana» es la decisión de suficiencia que registra una
persona autorizada sobre la evidencia (`frontend/src/views/ActionsView.tsx:1378`), no un
puntaje automático. No se dice «modelo validado» en ninguna parte del pitch: el modelo que
corre es una regla sobre datos sintéticos.

### Bloque 3 · Usuarios y beneficiarios — 17 s · 34 palabras

> Tres beneficiarios, un mismo orden. La municipalidad deja de repartir recursos escasos.
> La brigada recibe el orden: a qué comuna ir primero. Y el mandante obtiene la evidencia
> de que el trabajo se hizo.

**Viene de:** «el municipio obtiene prioridad para recursos escasos, la brigada el orden
de dónde ir primero, y el mandante la evidencia de que el trabajo se hizo.»

**Sin apoyo visual.** La página de entrada no nombra a los beneficiarios en ninguna parte.
No hay chip, tarjeta ni etiqueta que buscar: este bloque es solo voz.

### Bloque 4 · Principales funcionalidades — 14 s · 29 palabras

> Cuatro recorridos. El mapa de riesgo comuna por comuna. La cola de acciones preventivas
> asignada por rol. La evidencia de campo. Y el historial auditable de lotes y acciones.

**Viene de:** «las funciones: el mapa de riesgo, la cola de inspección asignada por rol, la
evidencia de campo y el historial auditable.»

**Nombre exacto en pantalla:** los cuatro recorridos se llaman **Territorio**, **Acciones
preventivas**, **Observaciones de campo** e **Historial de lotes**
(`frontend/src/views/AuthView.tsx:54-57`). Al decir «mapa de riesgo» y «cola de
inspección» se está traduciendo el nombre de la pantalla al lenguaje del mandante: está
bien decirlo así, y conviene no leer en voz alta la etiqueta de la interfaz porque el
bloque dura 14 segundos.

### Bloque 5 · Valor o beneficio — 15 s · 30 palabras

> Cuando el recurso no alcanza para todas las comunas, alguien decide dónde ir primero y
> puede mostrarlo después. Prioridad para lo escaso, orden para la brigada, prueba para el
> mandante.

**Viene de:** «el municipio obtiene prioridad para recursos escasos, la brigada el orden de
dónde ir primero, y el mandante la evidencia de que el trabajo se hizo» — el mismo
argumento del bloque 3, cerrado como valor y no como reparto de usuarios.

**Sin apoyo visual.** Igual que el bloque 3: nada en pantalla. Es el bloque que se recorta
si el cronómetro aprieta.

### Bloque 6 · Resultado alcanzado — 14 s · 29 palabras

> Hoy el flujo completo funciona de punta a punta en local: consulta, procesamiento,
> resultado, acción, evidencia e historial. Con datos sintéticos: todavía no hay modelo
> entrenado con datos reales.

**Viene de:** no hay frase en el borrador para este elemento; el instructivo §7 lo exige
igual. Se cubre con lo que el repositorio sostiene: el flujo completo y la declaración de
que los datos son sintéticos (`README.md:57`, `README.md:59`).

**Por qué no lleva número:** el instructivo §12 prohíbe declarar como resultado una meta, y
el repositorio no tiene una medición de exactitud, de conteo de inspecciones ni de usuarios.
Un «funciona de punta a punta en local, con datos sintéticos» es verificable; un porcentaje
no lo sería.

### Bloque 7 · Posibilidades de continuidad — 13 s · 27 palabras

> El siguiente paso ya está escrito: observaciones reales, modelo entrenado y despliegue en
> la nube. FireWatch no te dice dónde habrá fuego. Te dice qué hacer antes.

**Viene de:** la línea de cierre del borrador, «FireWatch no te dice dónde habrá fuego. Te
dice qué hacer antes.», precedida por los tres pendientes que el repositorio declara
(`README.md:59`, `backend/deploy/k8s/README.md:5`).

**Cómo se entrega la última frase:** se baja el ritmo, se mira al mandante y se calla. No
se agrega nada después: la frase de cierre es el final del pitch y el inicio del traspaso a
la demostración.

---

## 3. Mapa de señales: qué está en pantalla mientras se habla

La pantalla de la etapa 1 es la página de entrada de FireWatch, sin sesión iniciada
(`frontend/src/views/AuthView.tsx`). Tiene **tres señales** útiles para el pitch y un botón
que **no se toca** hasta el traspaso. Nada más.

| Bloque | Qué hacer con el cuerpo | Qué se ve en pantalla | Dónde está en el código |
|---|---|---|---|
| 1 · Problema | Señalar las dos cifras con la mano abierta, sin tapar la nota de abajo | Epígrafe `El problema`, las cifras **570** y **2.400** y la nota «Última temporada en la Región de Valparaíso. No las calcula FireWatch.» | `frontend/src/views/AuthView.tsx:189`, `:193`, `:197`, `:201` |
| 2 · Solución | Bajar la mano; dejar que la frase se lea sola | La oración: «El problema no es predecir el riesgo: es ejecutar y verificar el trabajo de prevención.» | `frontend/src/views/AuthView.tsx:206-208` |
| 3 · Beneficiarios | **No buscar nada.** Manos al frente | Nada que corresponda a este bloque | — |
| 4 · Funcionalidades | Recorrer la lista de arriba abajo con el dedo, una línea por recorrido | Epígrafe `Cuatro recorridos` y sus cuatro líneas con su bajada: Territorio · mapa y estado por comuna; Acciones preventivas · evidencia y revisión humana; Observaciones de campo · registro en terreno; Historial de lotes · lotes publicados y su origen | `frontend/src/views/AuthView.tsx:213-221`, `:54-57` |
| 5 · Valor | **No buscar nada.** Es el bloque sin pantalla | Nada | — |
| 6 · Resultado | **No buscar nada.** Mirar al mandante | Nada | — |
| 7 · Continuidad | Última frase al rostro del mandante; después, girar hacia el teclado | Nada durante la frase. El botón **Continuar con mi cuenta** ya está a la vista y es lo primero que se pulsa en la etapa 2 | `frontend/src/views/AuthView.tsx:276` |

**Lo que hay en pantalla y no es una señal:** el chip de estado de la entrada
(`Sin sesión`, `frontend/src/views/AuthView.tsx:105`), el aviso de alcance
(«Entorno de demostración: entrada sintética, sin calibración y no oficial. No reemplaza a
CONAF ni a SENAPRED.», `frontend/src/views/AuthView.tsx:229`) y la tarjeta de acceso con sus
dos pestañas. No se mencionan en el pitch: son contexto para quien lee la pantalla, no
argumentos. El aviso de alcance sí se lee en voz alta en la etapa 3, al hablar de
limitaciones.

---

## 4. Traspaso a la demostración

La última frase del pitch no se explica. Se dice el traspaso y se cambia de etapa:

> «Eso es lo que FireWatch hace. Se lo muestro funcionando.»

Y recién ahí se pulsa **Continuar con mi cuenta**. El resto del recorrido está en
[`presentacion-01-12.md`](presentacion-01-12.md), etapa 2, minuto 02:00.

---

## 5. Lo que este guion no dice, y por qué

- **No hay exactitud, precisión, recall ni F1.** El modelo en producción local es una regla
  sobre datos sintéticos; `backend/README.md:150` lo cierra con una frase que el pitch
  respeta al pie de la letra: «Do not present these synthetic outputs as calibrated
  probabilities or model accuracy.»
- **No hay número de inspecciones, de acciones ni de usuarios.** El repositorio no registra
  ninguno de los tres como resultado medido.
- **No hay ahorro ni costo.** No existe una cifra de costo en el repositorio que se pueda
  citar como beneficio.
- **No se promete el despliegue en la nube como hecho.** Está escrito y ejercitado en un
  clúster local; en Google Cloud no hay nada provisionado
  (`backend/deploy/k8s/README.md:5`).
- **Las cifras 570 y 2.400 no se presentan como cálculo de FireWatch** y no llevan fuente
  impresa, porque el repositorio no pudo verificar ninguna
  (`frontend/src/views/AuthView.tsx:184-186`). Si el mandante pregunta de dónde salen, la
  respuesta honesta es: de la temporada, según el dato que trajo el equipo, no de una
  medición del sistema.
