# Diseño corto: cierre de la Fase 6, panel ejecutivo

Fecha: 2026-12-23. PLAN §7 (página 1) y DoD de la Fase 6. Sin ronda de preguntas: decisiones mías.

## Intención
Que alguien que abre la web por primera vez entienda en un minuto cuánto oro hay, cuánto podría valer
y qué tan seguro es eso. Desde ahí se llega a cada página de detalle.

**No-objetivos:** cálculos nuevos, controles, alertas de planta y talud (Fase 10) y la tabla
`kpi_snapshot` (la necesita la API de la Fase 8, no la web).

## Decisiones
- **Página "Resumen", la primera y la que abre la web.** El visor 3D pasa al segundo lugar.
- **Un solo caso:** leyes de la simulación, As alto penalizado, ley de corte del proyecto. Es el
  mismo caso de la sensibilidad del plan. Los demás están en sus páginas.
- **Cuatro cifras:** VAN P50 con su rango, casos con VAN negativo, onzas clasificadas P50 con su rango
  y último precio del oro.
- **Cuatro figuras:** distribución del VAN (la misma de "Plan y VAN"), onzas por categoría con P10–P90,
  oro recuperado por año con su banda y precio del oro de los últimos 10 años.
- **Alertas calculadas, con umbrales que no son supuestos nuevos:** recurso mayoritariamente Inferido;
  caso base con VAN negativo; último precio fuera de la sensibilidad; plan calculado con una serie de
  precios anterior, y los tres avisos de precios de la 6.4.
- **Cada bloque es independiente.** Si falta una tabla, su bloque dice qué comando correr y el resto
  se muestra igual.
- **Lógica en `minetwin.viz.overview`**, la página solo la ordena.

## Cambio previo: sensibilidad de precio
El caso alto sube de 3 350 a 4 400 USD/oz (promedio del último año, 4 434), por decisión del usuario:
el último precio (3 821) quedaba fuera del rango. El precio base sigue en 2 750.
