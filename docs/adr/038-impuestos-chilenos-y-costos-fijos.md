# ADR-038: El plan se elige por su VAN después de los impuestos de Chile y con costos fijos
Fecha: 2026-12-24   Estado: aceptado

## Contexto
El plan de la 6.3 no pagaba impuestos y todos sus costos bajaban junto con el mineral. Ambas cosas inflan
el VAN. El depósito no tiene ubicación conocida, así que el país es un supuesto; se acordó con el usuario usar Chile.

## Decisión
- **Costos fijos:** los costos por tonelada valen con la planta llena. Si falta mineral se paga igual una
  parte: todo el gasto general, desde que parte la mina, y el 30 % del costo de planta, desde que parte
  la planta. El último año cuenta solo el tiempo trabajado.
- **Royalty minero** (ley 21.591, art. 4 y 5): tramos por ventas en cobre equivalente, y por margen sobre
  50 000 t. No hay parte sobre las ventas, porque es solo para el cobre.
- **Impuesto de primera categoría:** 23 % (ley 21.850, desde 2029), con depreciación acelerada en 3 años,
  pérdidas que se arrastran sin plazo y el royalty como gasto.
- **El plan se elige por su VAN después de impuestos.** El VAN antes de impuestos queda como referencia.
- **Riesgo:** los impuestos se calculan año a año en cada combinación de ley y precio, en numba. Las trayectorias de precio suben
  de 1 000 a 20 000: con menos, el VAN mediano se movía unos 40 MUSD según la semilla.

## Alternativas consideradas
- **Restar los impuestos del caso base a toda la distribución:** rápido, pero cobraría impuestos en los
  casos con pérdida y cobraría de menos con precios altos.
- **Costos fijos en USD por año, sueltos de la capacidad:** obliga a inventar otro monto y a cambiarlo con
  cada tamaño de planta. La fracción usa los costos que ya tienen referencia.
- **Optimizar los rajos con impuestos y costos fijos:** dependen del programa anual, no de cada bloque. Los
  rajos siguen usando el costo completo por tonelada, y la búsqueda del plan elige cuál conviene.
- **Impuesto de 27 %, el de 2026:** la mina no tendría utilidades antes de 2029.

## Consecuencias (positivas / negativas)
- (+) El VAN ya no supone una mina que no tributa ni una planta que cuesta menos cuando para.
- (+) Con costos fijos convienen cortes más bajos y más mineral, para no dejar la planta ociosa.
- (−) El VAN deja de ser proporcional a la ley y al precio: su media queda bajo el caso base.
- (−) Supone una empresa sin otros negocios: si los tuviera, usaría antes las pérdidas.
- (−) Quedan fuera el IVA, el financiamiento, la patente minera y los impuestos de los dueños.
- (−) El tope de carga total del artículo 8 no se modela: con estas tasas nunca se alcanza (hay un test).
