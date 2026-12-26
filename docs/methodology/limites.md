# Supuestos y límites

> **Aviso.** Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235.

## Qué está supuesto

| Supuesto | Valor | De dónde sale |
|---|---|---|
| Precio del oro | <!-- cifra:supuesto.precio -->2 750<!-- /cifra --> USD/oz | Cerca del promedio de 5 años del Banco Mundial (<!-- cifra:precio.promedio_5 -->2 759<!-- /cifra -->) |
| Densidades | 2.65 a 3.00 t/m³ | Tablas de rocas; BX y SK no tienen fuente |
| Recuperación | 92 %, menos 10 puntos por década de As | El máximo, de la literatura; la pendiente no tiene fuente |
| Talud | <!-- cifra:supuesto.talud -->45<!-- /cifra -->° | Sin geotecnia |
| Costos de mina, planta y generales | <!-- cifra:supuesto.costo_mina -->2.75<!-- /cifra -->, <!-- cifra:supuesto.costo_planta -->10<!-- /cifra --> y <!-- cifra:supuesto.costo_general -->2<!-- /cifra --> USD/t | Estudios públicos de otros proyectos |
| Venta del concentrado | Se paga 90 % del oro, menos 150 USD/t de tratamiento y flete | Sin fuente |
| Costo fijo de la planta | 30 % de su costo | Sin fuente |
| Inversión inicial | <!-- cifra:plan.sgs.inversion -->718<!-- /cifra --> MUSD | Escalada desde un estudio público |
| Capacidad | Planta <!-- cifra:supuesto.planta -->5<!-- /cifra --> y mina <!-- cifra:supuesto.mina -->50<!-- /cifra --> Mt/año | Planta: regla de Taylor. Mina: sin fuente |
| Tasa de descuento | <!-- cifra:supuesto.descuento -->5<!-- /cifra --> % | La de dos estudios públicos de oro |
| Terreno | Interpolado desde los collares | Error medio de <!-- cifra:rajo.error_terreno -->34<!-- /cifra --> m al predecir una plataforma |

Cada uno está en `configs/`, marcado `[SUPUESTO]`. En la página "Economía" de la web se pueden cambiar los económicos y ver el VAN nuevo.

## Qué no se puede concluir

- **Que haya reservas.** Casi todo el recurso es Inferido.
- **La categoría definitiva del recurso.** El panel que la decide supone 2.2 Mt/año y el plan procesa <!-- cifra:supuesto.planta -->5<!-- /cifra -->.
- **Que el proyecto convenga.** La probabilidad de un VAN negativo es <!-- cifra:plan.sgs.negativo -->42<!-- /cifra --> %, y sin comprador para el arsénico
  alto, <!-- cifra:plan.sgs_as.negativo -->82<!-- /cifra --> %.
- **La ley de un bloque aislado** lejos de los sondajes.
- **Un diseño de mina.** No hay rampas, dilución, pérdidas, acopios, financiamiento ni capital de trabajo.

## Qué exagera o esconde el cálculo

- El riesgo del VAN incluye solo ley y precio; faltan densidad, sólidos, recuperación, costos e inversión.
- El plan no reacciona al precio, así que exagera las pérdidas y acorta las ganancias.
- El arsénico no varía entre realizaciones aunque sube con el oro: el valor con la simulación sale algo optimista.
- Topes y variogramas se ajustan con todos los datos: el error real es algo mayor que el de la validación.
