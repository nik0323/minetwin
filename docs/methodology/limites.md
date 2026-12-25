# Supuestos y límites

!!! warning "Aviso"
    Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235.

## Qué está supuesto

| Supuesto | Valor | De dónde sale |
|---|---|---|
| Precio del oro | {{ supuesto.precio }} USD/oz | Cerca del promedio de 5 años del Banco Mundial ({{ precio.promedio_5 }}) |
| Densidades | 2.65 a 3.00 t/m³ | Tablas de rocas; BX y SK no tienen fuente |
| Recuperación | 92 %, menos 10 puntos por década de As | El máximo, de la literatura; la pendiente no tiene fuente |
| Talud | {{ supuesto.talud }}° | Sin geotecnia |
| Costos de mina, planta y generales | {{ supuesto.costo_mina }}, {{ supuesto.costo_planta }} y {{ supuesto.costo_general }} USD/t | Estudios públicos de otros proyectos |
| Inversión inicial | {{ plan.sgs.inversion }} MUSD | Escalada desde un estudio público |
| Capacidad | Planta {{ supuesto.planta }} y mina {{ supuesto.mina }} Mt/año | Planta: regla de Taylor. Mina: sin fuente |
| Tasa de descuento | {{ supuesto.descuento }} % | La de dos estudios públicos de oro |
| Terreno | Interpolado desde los collares | Error medio de {{ rajo.error_terreno }} m al predecir una plataforma |

Cada uno está en `configs/`, marcado `[SUPUESTO]`. En la página "Plan" de la web se pueden cambiar los económicos y ver el VAN nuevo.

## Qué no se puede concluir

- **Que haya reservas.** Todo el recurso es Inferido.
- **Que el proyecto convenga.** La probabilidad de perder dinero es {{ plan.sgs.negativo }} %, y sin comprador para el arsénico alto,
  {{ plan.sgs_as.negativo }} %.
- **La ley de un bloque aislado** lejos de los sondajes.
- **Un diseño de mina.** No hay rampas, dilución, pérdidas, acopios, financiamiento ni capital de trabajo.

## Qué exagera o esconde el cálculo

- El riesgo del VAN incluye solo ley y precio; faltan densidad, sólidos, recuperación, costos e inversión.
- El plan no reacciona al precio, así que exagera las pérdidas y acorta las ganancias.
- El arsénico no varía entre realizaciones aunque sube con el oro: el valor con la simulación sale algo optimista.
- Topes y variogramas se ajustan con todos los datos: el error real es algo mayor que el de la validación.
