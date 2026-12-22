# Diseño corto: cierre de la Fase 4, modelo de bloques en el visor 3D

Fecha: 2026-12-21. DoD de la Fase 4 (PLAN §10): "modelo de bloques OK validado y visible
(plantas, secciones, 3D)". Plantas y secciones están en la página Estimación (4.2); falta el 3D.
PLAN §7, página 3: "modelo de bloques filtrable (ley …)".

## Decisiones
- **Capa en el visor 3D existente** (Plotly, ADR-026), junto a sondajes y sólidos: bloques OK
  con ley igual o mayor que un corte elegido en la barra lateral (por omisión, la ley de corte
  del proyecto, 0.5 g/t).
- **Soporte de dibujo: celdas de 20 m** (las de los sólidos): la ley de la celda es la media de
  sus 16 bloques de 10 × 10 × 5 m estimados. A 0.5 g/t son ~6 800 celdas frente a ~108 000
  bloques; como marcadores cuadrados en WebGL la escena sigue fluida. Es solo visual: tonelajes
  y medias salen de los bloques.
- Color con la escala de ley de oro de la plataforma (log10, g/t), la misma de las trazas, y
  hover con dominio, ley y bloques estimados de la celda.
- Lógica en `minetwin.viz.block_model3d` (pura, con tests); la web solo orquesta.
