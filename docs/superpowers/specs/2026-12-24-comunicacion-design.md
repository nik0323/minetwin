# Diseño corto: tarea 11.1, metodología, README e informe técnico

Fecha: 2026-12-24. PLAN §10 (Fase 11) y ADR-017. Sin ronda de preguntas: decisiones mías. Decisión de arquitectura en el
ADR-042.

## Intención
Que alguien que no vio el desarrollo entienda qué se hizo, cuánto confiar en cada resultado y cómo repetirlo. Tres
lectores: quien abre el repositorio (README), quien quiere entender un método (páginas) y quien evalúa el cálculo (informe).

**No-objetivos:** video y publicación en redes, recalcular resultados, publicar el sitio (va con la 8.3).
**Anti-objetivo:** cifras copiadas a mano que quedan viejas cuando cambian los datos.

## Enfoques
1. **Cifras generadas desde gold** y citadas por nombre en los tres lugares. Elegido: cambiar un supuesto actualiza todo.
2. Copiar las cifras de `reports/`. Más simple, pero ya hubo tres cambios de cifras en una semana.
3. Generar los textos completos con plantillas. Las conclusiones necesitan criterio: un texto automático no lo tiene.

## Piezas
- `minetwin.reporting.key_figures`: lee silver, gold y `configs/`, y escribe `docs/cifras.json` (nombre → texto y qué es).
- `minetwin.reporting.embed`: pone las cifras en Markdown (`{{ nombre }}`), en el README (entre comentarios) y en LaTeX
  (`\cifra{nombre}`). Un nombre que no existe es un error.
- `minetwin.reporting.figures`: figuras de impresión con matplotlib, sobre fondo blanco.
- `docs/methodology/`: datos, geología y estimación, incertidumbre y recursos, economía, machine learning, planta, límites.
- `docs/latex/informe.tex`: memoria de cálculo. Se compila en un contenedor (`make informe`) y queda en `docs/informe.pdf`.
- README: qué es, resultados, qué no se puede concluir, cómo levantarlo.

## Verificación
- Tests de las funciones puras y de que cada cifra citada existe.
- Con datos en el equipo, un test compara `docs/cifras.json` con gold: si un recálculo la cambia, falla.
- CI compila el informe. Revisión visual de cada página del PDF y del sitio.
