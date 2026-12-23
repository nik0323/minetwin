# Diseño corto: tarea 6.3, rajos anidados, ley de corte y VAN bajo incertidumbre

Fecha: 2026-12-22. Tarea 6.3 del PLAN §10 (Fase 6), §6 M8. Sin ronda de preguntas: decisiones mías,
`[SUPUESTO]` donde corresponde.

## Intención
Pasar del rajo de mayor valor sin tiempo (6.2) a **cuánto valdría explotarlo**: en qué orden, a qué
ritmo, con qué ley de corte y con cuánta incertidumbre por ley y por precio.

**No-objetivos:** diseño con rampas, acopios, impuestos, decidir el plan de nuevo cuando cambia el
precio. **Anti-objetivo:** mostrar un VAN como si fuera uno solo, sin su distribución y sus supuestos.

## Enfoques considerados
1. **Orden por fases y desfase, y simulación año a año (elegido, ADR-030).** Se prueban todas las
   combinaciones de rajo final, número de fases, desfase entre fases, destape adelantado y ley de corte.
   Transparente, respeta el talud y corre en segundos. No garantiza el óptimo.
2. Programación lineal por banco y fase: encuentra el óptimo, pero de un problema relajado que permite
   sacar una fracción de todos los bancos a la vez, incluido el fondo. Optimista.
3. Programación entera: exacta y demasiado lenta para repetirla en escenarios y sensibilidad.

## Decisiones
- **Rajos anidados:** el rajo de la 6.2 con el precio multiplicado por factores de ingreso de 0.30 a
  1.30. Como un precio mayor nunca baja el valor de un bloque, cada rajo contiene al anterior.
- **Orden de extracción:** el banco `b` de la fase `p` tiene prioridad `b + p · desfase`. Con desfase 0 se
  baja todo el rajo banco a banco y con uno grande, fase por fase. Una fase solo toca un banco
  cuando las anteriores terminaron los de más arriba, y eso respeta el talud.
- **Año:** se extrae por prioridad hasta topar la capacidad de mina. Si una fase espera (tope de bancos
  por año, talud o planta llena), siguen las otras. Con la planta llena se prueba seguir con el
  estéril de otras fases o parar. Sin acopios.
- **Ley de corte:** además de la marginal, se prueba exigir un margen mínimo por tonelada. Si la planta es
  el cuello de botella, mandar mineral pobre atrasa al rico (la idea de Lane). Sin acopio, lo que
  no pasa se pierde.
- **Inversión** a partir del desglose de Spanish Mountain (PEA 2025): planta e infraestructura con la
  regla de los seis décimos; flota, sostenimiento y cierre, por roca movida, porque este rajo saca
  mucho más estéril.
- **Partida de la planta:** el destape inicial corre en paralelo con la construcción. La planta se paga en
  los dos años previos a su partida, que se elige por VAN entre el primer año con mineral y los tres
  siguientes; lo que sale antes no se procesa.
- **Precio:** paseo aleatorio lognormal cuya media es siempre el precio base, así la media del VAN
  coincide con el caso base. La volatilidad sale de los datos (variaciones a 5 años de los últimos 20 del
  Pink Sheet). En 50 años de serie no se ve reversión a la media.
- **Incertidumbre:** 100 realizaciones de ley × 1 000 trayectorias de precio, todas cruzadas, con plan y
  destinos fijos. La varianza se reparte entre ley y precio.
- **Antes de impuestos** y en moneda constante.
- **Bancos por año:** a pedido de la revisión, entra a la sensibilidad; mueve el VAN más que la planta, la
  mina o la inversión.

## Salidas
- Gold `nested_pits`, `mine_plan`, `plan_summary`, `npv_distribution`, `plan_sensitivity`, `plan_surface`.
- `reports/plan_minero.md`; `make plan`; asset `mine_planning`.
- Web: página **"Plan y VAN"** y el rajo por fases en el visor 3D (DoD de la Fase 6).

## Validación
- Orden: ningún banco sale antes que los de más arriba de su fase y las anteriores; con una sola fase
  y sin margen mínimo el plan es el caso banco a banco.
- Programa anual con cuentas a mano; masa y valor se conservan; ningún año supera las capacidades.
- VAN, TIR y recuperación de la inversión con casos cerrados; la media de los escenarios da el caso base.
