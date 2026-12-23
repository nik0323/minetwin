# Diseño corto: tarea 6.2, valor de bloque y rajo óptimo por pseudoflow

Fecha: 2026-12-22. Tarea 6.2 del PLAN §10 (Fase 6), §6 M8 y §7. Sin ronda de preguntas: decisiones
mías, `[SUPUESTO]` donde corresponde.

## Intención
Pasar de onzas recuperables a **qué material conviene sacar**: cuánto vale cada bloque y cuál es el
rajo de mayor valor que respeta el talud.

**No-objetivos:** rajos anidados, ley de corte óptima, secuencia y VAN (6.3); precio como asset
programado (6.4). **Anti-objetivo:** presentar el valor del rajo como el valor del proyecto: no
descuenta el tiempo ni resta la inversión.

## Lo que falta en los datos
- **Topografía.** Solo hay collares: 264 sondajes en 74 plataformas. El terreno se interpola con
  ellas (RBF lineal: sin sesgo apreciable y no se dispara al extrapolar). Al
  predecir una plataforma con las demás, el error absoluto medio es ~44 m. Los sondajes ponen un
  piso: donde uno cortó roca sobre esa superficie (1 917 muestras de 34 sondajes, hasta 119 m), el
  terreno se sube: queda la superficie más suave que pasa por los collares sin dejar muestras arriba.
- **Lo que hay fuera de los sólidos.** Se toma como estéril sin Au, con una densidad supuesta.
- **Bloques sobre el terreno.** Los que quedan sobre la superficie interpolada son aire: no aportan
  ni metal ni costo. Se informa cuántas onzas del recurso se pierden así.

## Enfoques considerados
1. **Pseudoflow propio en numba (elegido, ADR-029).** Exacto; ~1 s por rajo a 45° con el modelo real.
2. `scipy.maximum_flow`: también exacto, pero con capacidades de 32 bits (valores ≤ 2 147 millones
   en total). Queda como referencia independiente en los tests.
3. `networkx` / OR-Tools (ADR-013): dependencia nueva; `networkx` no llega a este tamaño.
4. Cono flotante: no garantiza el óptimo.

## Decisiones
- **Valor del bloque de 10 × 10 × 5 m** (el soporte de la 5.3), por tonelada enviada a planta:
  `[Au × rec × pagable × (precio − refinación) − tirada × (tratamiento y flete) − penalidad As] ×
  (1 − royalty) − planta − G&A`. El bloque va a planta si es clasificado y ese margen es positivo;
  si no, a botadero. Todo bloque extraído paga mina, con un recargo por profundidad.
- **Bloque de rajo de 20 × 20 × 10 m:** suma sus 8 bloques, cada uno con su destino. Así no se
  pierde selectividad. El cono del talud es exacto en toda la altura de la grilla (177 precedencias por
  bloque a 45°). Con las 9 de los primeros 8 bancos el talud real salía de ~47° y el valor, 6–8 % más
  alto (hallazgo de la revisión independiente).
- **Talud global único** `[SUPUESTO]`; se mide con ±5°.
- **OK y SGS en paralelo.** Un rajo con las leyes del OK y otro con la media de las realizaciones:
  como el valor es lineal en la ley una vez fijado el destino, esa media da el rajo de mayor valor
  esperado. Cada rajo se evalúa después con las 100 realizaciones, sin cambiar destinos.
- **El As como riesgo de venta.** Además de la penalidad lineal, un segundo caso en que el
  material cuyo concentrado supera 1 % de As no se puede vender y va a botadero. Es un extremo:
  mezclar podría salvar una parte.
- **Sensibilidad** a precio, talud, costos, densidad de BX y SK (sin fuente pública) y cota del
  terreno.

## Salidas
- Gold `block_value` (valor y pertenencia a cada rajo, por bloque), `pit_scenarios`,
  `pit_sensitivity` y `pit_surface` (terreno y fondo de cada rajo por columna).
- `reports/rajo.md`; `make pit`; assets Dagster.
- Web: página **"Rajo"** con el rajo en 3D, una sección y las comparaciones.

## Validación
- Casos con solución conocida: sección 2D de libro, mineral que no paga su desmonte y dos bloques
  que solo juntos lo pagan (donde falla el cono flotante).
- Fuerza bruta en grafos chicos al azar (hypothesis) y flujo máximo de scipy en modelos de bloques.
- El cono que resulta de encadenar precedencias es exactamente el del talud.
