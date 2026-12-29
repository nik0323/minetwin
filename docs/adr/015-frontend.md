# ADR-015: Frontend en Streamlit (v1) y Next.js (v2)
Fecha: 2026-12-13   Estado: aceptado

## Contexto
La plataforma debe mostrarse pronto (demo por fase) y, a largo plazo, verse profesional y separar
front de back (PLAN §7, Fase 9).

## Decisión
- v1: Streamlit multipágina en `web/` con Plotly y `stpyvista` para el visor 3D (el visor 3D
  usa Plotly: ver ADR-026).
- v2 (Fase 9, opcional): Next.js + TypeScript en `frontend/` con deck.gl / vtk.js / three.js
  consumiendo la API (ADR-014).
- Toda página muestra: "Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235".

## Actualización (2026-12-29)
La v2 reemplazó a la v1, que se eliminó: ver ADR-044 y ADR-050.

## Alternativas consideradas
- **Dash:** más control que Streamlit, pero más lento de iterar y sin la separación de v2.

## Consecuencias (positivas / negativas)
- (+) Demo temprana en Python; v2 sin reescribir lógica porque todo pasa por la API.
- (−) Dos frontends si se hace v2; la v1 queda congelada.
