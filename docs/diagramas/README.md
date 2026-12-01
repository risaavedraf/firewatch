# Diagramas — inventario y fuente

Los diagramas de arquitectura de FireWatch viven dentro del informe final, como figuras raster en las páginas 6–9. Este directorio no guarda imágenes sueltas: el inventario dice qué figura existe, dónde está y con qué comando se comprueba.

## Inventario

| Figura | Vista | Página | Tamaño de imagen | Fuente editable |
| --- | --- | --- | --- | --- |
| Figura 1 | C4 nivel 1 · Contexto | 6 | 1500×760 px | No incluida en el repositorio |
| Figura 2 | C4 nivel 2 · Contenedores | 7 | 1500×820 px | No incluida en el repositorio |
| Figura 3 | C4 nivel 3 · Componentes | 8 | 1500×820 px | No incluida en el repositorio |
| Figura 4 | Secuencia de consulta autenticada | 9 | 1500×760 px | No incluida en el repositorio |

Las figuras se citan en el informe como «elaboración propia». El repositorio no contiene `.drawio`, `.puml`, `.mmd` ni `.excalidraw` para ellas: si hay que corregir un diagrama, se regenera la imagen y se reinserta en el informe; no hay un archivo fuente que editar hoy.

## Modelo de dominio (texto)

| Diagrama | Dónde | Formato |
| --- | --- | --- |
| Modelo de dominio y relaciones entre servicios | [`backend/docs/domain-model.md`](../../backend/docs/domain-model.md) | Mermaid versionado; GitHub lo renderiza |

Ese es el único diagrama cuya fuente se puede revisar y versionar como texto. No cubre las vistas C4: cubre entidades y relaciones del dominio.

## Cómo revisarlos

Abrir el informe en las páginas 6–9 es la vía directa. Para comprobar los epígrafes sin abrir un visor:

```sh
pdftotext -f 3 -l 9 -enc UTF-8 ../Informe_Final_FireWatch_ITY1102.pdf - | grep -n "Figura"
```

Debe listar las figuras 1 a 4 con su pie. Para exportar una página a PNG y revisarla con aumento, cualquier lector de PDF sirve; en este equipo hay `pypdfium2`:

```sh
python -c "import pypdfium2 as p; d=p.PdfDocument('../Informe_Final_FireWatch_ITY1102.pdf'); d[6].render(scale=3).to_pil().save('figura-1.png')"
```

`scale=3` produce 1836×2376 px para una página de 612×792 pt; el índice `6` es la página 7 del documento porque la colección empieza en cero. El PNG queda donde se ejecute el comando, fuera del repositorio si así se desea.

## Qué no es un diagrama de arquitectura

- Los HTML de [`design/`](../../design/) son prototipos de interfaz, no vistas C4.
- El mapa de riesgo y el panel ejecutivo son pantallas del producto; se documentan en el informe §5 y en los guiones de [`../presentaciones/`](../presentaciones/).
- La PPT [`PPT_Capsula_Tecnica.pdf`](../../presentacion_capsula/PPT_Capsula_Tecnica.pdf) es apoyo de la cápsula; no reemplaza ni al informe ni al video.

## Pendiente

- [ ] Si se decide mantener el informe como entrega vigente, conservar la fuente editable de las figuras fuera del repositorio y registrar su ubicación, para que una corrección no obligue a redibujarlas.

Índice de entrega: [`docs/README.md`](../README.md).
