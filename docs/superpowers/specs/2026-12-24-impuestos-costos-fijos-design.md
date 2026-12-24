# Impuestos y costos fijos en el plan minero (tarea 6.5)

Decisión: [ADR-038](../../adr/038-impuestos-chilenos-y-costos-fijos.md). Tasas y supuestos en
`configs/mine_plan.yaml`.

## Qué cambia
- `minetwin.economics.taxes`: reglas puras. `yearly_taxes` da royalty e impuesto de cada año;
  `crossed_npv`, el VAN de cada combinación de ley y precio.
- `evaluate_plan` recibe `PlanTerms` y separa ventas, costos, inversión, regalía privada, royalty minero e
  impuesto a la renta. `cash_usd` y `npv_usd` pasan a ser después de impuestos.
- Tablas: `mine_plan` y `plan_summary` ganan esas partidas, `npv_pretax_usd` e `irr_pretax`.
- API: `npv_pretax_usd` en el plan y en los casos, y `taxes_usd` en los casos.
- Web: sección "Adónde va el dinero" y rótulos después de impuestos.

## Cálculo de cada año
1. Ventas netas = onzas pagables × (precio − refinación) − tratamiento, flete y penalidades.
2. Costos = mina + planta + gastos generales + parte fija de la capacidad ociosa + sostenimiento + cierre.
3. Resultado operacional = ventas − costos − depreciación normal (9 años).
4. Royalty = tasa × resultado operacional, si es positivo. La tasa sale de las ventas promedio de hasta seis
   años, divididas por el precio del cobre, y del margen. La regalía privada no se descuenta de esta base (art. 6
   N° 4 letra e). Si royalty + 35 % de la renta pasa del 45.5 % del resultado (46.5 % sobre 80 000 t), el
   royalty se rebaja hasta el límite.
5. Renta = ventas − regalía privada − costos − depreciación acelerada (3 años) − royalty − pérdidas
   anteriores. Si es positiva paga 23 %; si no, se arrastra.
6. Flujo = ventas − regalía privada − costos − inversión − royalty − impuesto.

La inversión se deprecia desde que parte la planta; el saldo que quede al terminar la operación se carga
ese último año. Los gastos anteriores entran como pérdida.

## Fuentes
- Ley 21.591 (royalty a la minería), art. 4 a 8.
- Ley 21.850, art. 6 transitorio (tasa de primera categoría).
- Ley sobre Impuesto a la Renta, art. 31 N° 2 (otros impuestos como gasto), N° 3 (pérdidas) y N° 5
  (depreciación).
- SII, resolución exenta 43 de 2002: vida útil de maquinaria minera, 9 años normal y 3 acelerada.
- Pink Sheet del Banco Mundial: cobre, promedio de 5 años.

## Comprobaciones
- Tasas del royalty y su límite contra cuentas a mano.
- El cálculo cruzado repite el de un caso a la vez, y el riesgo repite el VAN del plan con sus leyes.
- El flujo de cada plan cierra con el valor de sus bloques menos inversión, costos fijos e impuestos.
