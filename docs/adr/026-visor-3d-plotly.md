# ADR-026: Visor 3D v1 con Plotly en vez de stpyvista
Fecha: 2026-12-17   Estado: aceptado

## Contexto
ADR-015 fijó Streamlit + `stpyvista` para el visor 3D de la v1. La tarea 2.6 es la primera demo
pública y el usuario pidió que se vea profesional. stpyvista renderiza con VTK en el servidor
(PyVista + trame/panel): en un host sin pantalla (Hugging Face Spaces, Render) necesita OSMesa o
Xvfb, carga más lento y no comparte tema ni tooltips con los gráficos Plotly del resto de la web.
Para la Fase 2 solo hacen falta líneas 3D (trazas y tramos), no mallas ni volúmenes.

## Decisión
- El visor 3D de la v1 usa **Plotly `Scatter3d`** (WebGL en el navegador): un trazo por capa, con
  tramos sueltos separados por `None` y color por vértice (escala de ley log, `minetwin.viz.theme`).
- La lógica de figuras vive en `minetwin.viz` (pura y testeada); `web/` solo orquesta.
- La web lee tablas gold propias del visor (`viewer_segments`, `viewer_collars`), escritas por el
  pipeline: nada de desurvey ni DuckDB por visita.
- stpyvista queda como opción para sólidos y modelo de bloques (Fase 3 en adelante) si Plotly no
  alcanza. ADR-015 sigue vigente en lo demás.

## Actualización (2026-12-29)
Este visor se eliminó con la web en Streamlit (ADR-050); el 3D actual usa three.js (ADR-045).

## Alternativas consideradas
- **stpyvista:** render fiel de mallas VTK, pero frágil sin pantalla y más pesado para una demo.
- **pydeck / deck.gl:** muy bueno en planta y mapas, menos natural para escenas mineras en 3D con
  cota real; queda para la v2 (Fase 9).

## Consecuencias (positivas / negativas)
- (+) Funciona en cualquier host con Python; mismo tema y tooltips en toda la web.
- (+) Las figuras se prueban como datos (pytest), sin navegador.
- (−) Plotly no dibuja mallas grandes con fluidez: los sólidos de dominio y el modelo de bloques
  pueden necesitar stpyvista o la v2.
- (−) Con más de tres dominios superpuestos en 3D el color no basta para la identidad: se apoya en
  la leyenda (clic para aislar) y en el tooltip.
