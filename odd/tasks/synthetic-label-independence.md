# synthetic-label-independence — El modelo sintético deja de medir su propio generador

La etiqueta sintética deja de ser una función determinista del vector de features: el artefacto deja de medir su propio generador.
El artefacto re-entrenado podrá declararse servible como demostración sintética, nunca como validación contra incendios observados.
Rama: `feat/synthetic-label-independence`. No despliega, no activa nada en la VM.

## Specs

**S1 — Petición del usuario, verbatim.** «TIENE QUE FUNCIONAR EL MODELO AUNQUE SEA SINTETICO».

**S2 — Petición del usuario, verbatim (segunda).** «y porqué no hay modelo si anoche me quedé hasta tarde en la noche viendo pa entrenarlo y tenerlo luisto».

**S3 — Diseño elegido por el usuario: ignición no observada más propagación.** La etiqueta deja de salir de un logit determinista sobre el mismo vector que ve el modelo. La probabilidad del día `t` pasa a ser `P = 1 − (1 − p_ignicion_t) · (1 − p_propagacion_t)`, donde `p_ignicion_t` es un sorteo independiente del clima —solo con estacionalidad— y `p_propagacion_t` es función del clima del día y de la sequedad antecedente. El vector de siete features (`temp_max`, `temp_min`, `humidity_rel`, `wind_speed`, `wind_dir`, `precip_sum`, `radiation_sol`), su orden, sus unidades y los rangos declarados no cambian. El formato del artefacto `firewatch-model/v1` y el lector Go `backend/services/inference` no se tocan.

**S4 — Motivo declarado del cambio.** Hoy `backend/training/synthetic.py:787-812` sortea la etiqueta desde `temp_max`, `humidity_rel`, `wind_speed` y `precip_mm` del mismo día, sin desfase, y por eso el artefacto se autodeclara `must_not_be_activated: true` con `not_servable_reason` afirmando que su probabilidad es una afirmación sobre el generador. Tras S3 esa razón deja de ser cierta y debe reemplazarse por la limitación que sí persiste: no hay validación contra incendios observados.

**S5 — Pruebas que deben existir.** Dos pruebas nuevas: (a) independencia estadística entre el sorteo de ignición y el flujo de clima, sobre una muestra declarada; (b) existen comuna-días con vector de features idéntico y etiqueta distinta, de modo que la etiqueta no es función determinista del vector. Se conservan las garantías actuales de determinismo y de re-ejecución byte a byte.

**S6 — Honestidad de los productos.** Ninguna cifra se edita a mano: el panel, el artefacto y los informes se regeneran. Las afirmaciones que hoy declaran la fuga —`backend/training/REPORT-synthetic.md` alrededor de sus líneas 69, 91-92, 113-115, 155-160, 301-303, 311-316, y `backend/training/README.md:378`— se reescriben para describir el diseño nuevo, no se borran.

**S7 — Fuera de alcance.** Activar cualquier modelo en la VM; ingerir los CSV de `data/` en el despliegue; cambiar el copy del frontend que dice «regla»; modificar `model_contract.py` o el contrato del artefacto.

## Tasks

- T1 — Generador: `fire_probability` y `_fires_for` pasan a ignición por sorteo independiente más propagación; `FireParameters` declara el nuevo parámetro de ignición; el sorteo de ignición usa su propio espacio de nombres en el generador determinista por celda. S3, S4. Ruta: worker. Commit:
- T2 — Pruebas nuevas de S5 en `backend/training/tests/`, conservando determinismo. S5. Ruta: worker. Commit:
- T3 — Procedencia del panel y textos de manifiesto que describen el sorteo. S4, S6. Ruta: worker. Commit:
- T4 — Regenerar panel, re-entrenar, exportar; verificar que el artefacto pasa `model_contract.validate_artifact` y el lector Go, y que su marcador ya no declara fuga. S3, S4, S6. Ruta: worker. Commit:
- T5 — Reescribir las afirmaciones de `REPORT-synthetic.md` y `README.md` señaladas en S6. S6. Ruta: worker. Commit:

## Log

`L1` — la petición del usuario, verbatim: «porque no se pregunta al modelo si está hecho? aunque sea sintetico, se usa el modelo, está el servicio de inferencia creado y todo / porque esta el academic rule pusto y no el modelo? TIENE QUE FUNCIONAR EL MODELO AUNQUE SEA SINTETICO / hay que tener una forma de ahcer que los datos que utilizamos acá en local se suban también a la vm».

`L2` — el usuario confirma que entrenó un artefacto la noche anterior; se localizó en `backend/training/out/synthetic-model/artifact.json`, versión `synthetic-provenance-rehearsal-v1`, con `must_not_be_activated: true` y `not_servable_reason` declarando la fuga de etiqueta.

`L3` — decisión del usuario: corregir el generador y re-entrenar, con el diseño de ignición no observada más propagación (S3).
