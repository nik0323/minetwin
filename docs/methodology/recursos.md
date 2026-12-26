# Incertidumbre y recursos

## Por qué simular

El kriging entrega un mapa suave: sirve para la media cuando los datos están bien repartidos, pero esconde los extremos, y de ellos depende qué bloque supera la ley
de corte. La simulación gaussiana secuencial genera 100 modelos igual de probables que respetan los datos y el variograma. Lo que
cambia entre ellos es lo que no se sabe.

![Curvas tonelaje-ley de la simulación y del kriging](../img/informe/tonelaje-ley.png)

## Recurso sobre 0.5 g/t

| Dominio | Mt | Au (g/t) | koz (P50) | P10 a P90 | koz, kriging |
|---|---:|---:|---:|---:|---:|
| BX | <!-- cifra:recursos.BX.mt_p50 -->26.8<!-- /cifra --> | <!-- cifra:recursos.BX.ley_p50 -->2.25<!-- /cifra --> | <!-- cifra:recursos.BX.koz_p50 -->1 944<!-- /cifra --> | <!-- cifra:recursos.BX.koz_p10 -->1 828<!-- /cifra --> a <!-- cifra:recursos.BX.koz_p90 -->2 062<!-- /cifra --> | <!-- cifra:recursos.BX.koz_ok -->1 717<!-- /cifra --> |
| MB | <!-- cifra:recursos.MB.mt_p50 -->34.2<!-- /cifra --> | <!-- cifra:recursos.MB.ley_p50 -->0.88<!-- /cifra --> | <!-- cifra:recursos.MB.koz_p50 -->968<!-- /cifra --> | <!-- cifra:recursos.MB.koz_p10 -->926<!-- /cifra --> a <!-- cifra:recursos.MB.koz_p90 -->1 005<!-- /cifra --> | <!-- cifra:recursos.MB.koz_ok -->787<!-- /cifra --> |
| SK | <!-- cifra:recursos.SK.mt_p50 -->5.0<!-- /cifra --> | <!-- cifra:recursos.SK.ley_p50 -->1.39<!-- /cifra --> | <!-- cifra:recursos.SK.koz_p50 -->223<!-- /cifra --> | <!-- cifra:recursos.SK.koz_p10 -->199<!-- /cifra --> a <!-- cifra:recursos.SK.koz_p90 -->245<!-- /cifra --> | <!-- cifra:recursos.SK.koz_ok -->329<!-- /cifra --> |
| QDP | <!-- cifra:recursos.QDP.mt_p50 -->1.8<!-- /cifra --> | <!-- cifra:recursos.QDP.ley_p50 -->0.65<!-- /cifra --> | <!-- cifra:recursos.QDP.koz_p50 -->37<!-- /cifra --> | <!-- cifra:recursos.QDP.koz_p10 -->32<!-- /cifra --> a <!-- cifra:recursos.QDP.koz_p90 -->41<!-- /cifra --> | <!-- cifra:recursos.QDP.koz_ok -->3<!-- /cifra --> |
| **Total** | **<!-- cifra:recursos.TOTAL.mt_p50 -->67.7<!-- /cifra -->** | **<!-- cifra:recursos.TOTAL.ley_p50 -->1.45<!-- /cifra -->** | **<!-- cifra:recursos.TOTAL.koz_p50 -->3 171<!-- /cifra -->** | <!-- cifra:recursos.TOTAL.koz_p10 -->3 022<!-- /cifra --> a <!-- cifra:recursos.TOTAL.koz_p90 -->3 322<!-- /cifra --> | <!-- cifra:recursos.TOTAL.koz_ok -->2 837<!-- /cifra --> |

Los P50 de los dominios no suman el del total: cada uno es la mediana de su propia distribución.

No se cuentan los bloques con el centro sobre el terreno, que es el mismo que usa el rajo ([ADR-048](../adr/048-recursos-bajo-el-terreno.md)).

Casi todo es **Inferido**, la categoría de menor confianza: hay un sondaje a 50 m o menos. Solo <!-- cifra:recursos.TOTAL.mt_medido_indicado -->2.7<!-- /cifra --> de <!-- cifra:recursos.TOTAL.mt_p50 -->67.7<!-- /cifra --> Mt llegan a Medido o
Indicado, la mayoría en BX. Un bloque sería Indicado si está cerca de tres
sondajes, al menos tres participan en su estimación y la ley de un panel de 200 × 200 × 20 m (unas 2.2 Mt) se conoce con ±15 % al 90 %
de confianza `[SUPUESTO]`. Muchos bloques cumplen lo primero y lo segundo; pocos, lo tercero.

Ese panel representa un año de producción a 2.2 Mt/año, pero el plan procesa <!-- cifra:supuesto.planta -->5<!-- /cifra --> Mt/año. Con un panel más grande el error bajaría y
más bloques podrían llegar a Indicado.

> **La banda no es toda la incertidumbre.** Mide solo la variabilidad de la ley, con todo lo demás fijo. No incluye la densidad (supuesta: ±10 % mueve las onzas ±10 %), la forma de los sólidos ni el variograma.

## Por qué el kriging y la simulación difieren

El kriging suaviza, así que deja menos material sobre un corte alto. Además parten de referencias distintas: uno promedia los datos de
alrededor, la otra reproduce la distribución de todo el dominio. Se llevan los dos hasta el VAN para que se vea cuánto pesa esa
elección.
