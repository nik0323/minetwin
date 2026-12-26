# Incertidumbre y recursos

## Por qué simular

El kriging entrega un mapa suave: sirve para la media cuando los datos están bien repartidos, pero esconde los extremos, y de ellos depende qué bloque supera la ley
de corte. La simulación gaussiana secuencial genera 100 modelos igual de probables que respetan los datos y el variograma. Lo que
cambia entre ellos es lo que no se sabe.

![Curvas tonelaje-ley de la simulación y del kriging](../img/informe/tonelaje-ley.png)

## Recurso sobre 0.5 g/t

| Dominio | Mt | Au (g/t) | koz (P50) | P10 a P90 | koz, kriging |
|---|---:|---:|---:|---:|---:|
| BX | <!-- cifra:recursos.BX.mt_p50 -->27.6<!-- /cifra --> | <!-- cifra:recursos.BX.ley_p50 -->2.25<!-- /cifra --> | <!-- cifra:recursos.BX.koz_p50 -->1 998<!-- /cifra --> | <!-- cifra:recursos.BX.koz_p10 -->1 884<!-- /cifra --> a <!-- cifra:recursos.BX.koz_p90 -->2 122<!-- /cifra --> | <!-- cifra:recursos.BX.koz_ok -->1 808<!-- /cifra --> |
| MB | <!-- cifra:recursos.MB.mt_p50 -->37.4<!-- /cifra --> | <!-- cifra:recursos.MB.ley_p50 -->0.88<!-- /cifra --> | <!-- cifra:recursos.MB.koz_p50 -->1 056<!-- /cifra --> | <!-- cifra:recursos.MB.koz_p10 -->1 007<!-- /cifra --> a <!-- cifra:recursos.MB.koz_p90 -->1 101<!-- /cifra --> | <!-- cifra:recursos.MB.koz_ok -->889<!-- /cifra --> |
| SK | <!-- cifra:recursos.SK.mt_p50 -->5.7<!-- /cifra --> | <!-- cifra:recursos.SK.ley_p50 -->1.38<!-- /cifra --> | <!-- cifra:recursos.SK.koz_p50 -->255<!-- /cifra --> | <!-- cifra:recursos.SK.koz_p10 -->227<!-- /cifra --> a <!-- cifra:recursos.SK.koz_p90 -->277<!-- /cifra --> | <!-- cifra:recursos.SK.koz_ok -->379<!-- /cifra --> |
| QDP | <!-- cifra:recursos.QDP.mt_p50 -->2.1<!-- /cifra --> | <!-- cifra:recursos.QDP.ley_p50 -->0.65<!-- /cifra --> | <!-- cifra:recursos.QDP.koz_p50 -->44<!-- /cifra --> | <!-- cifra:recursos.QDP.koz_p10 -->39<!-- /cifra --> a <!-- cifra:recursos.QDP.koz_p90 -->49<!-- /cifra --> | <!-- cifra:recursos.QDP.koz_ok -->4<!-- /cifra --> |
| **Total** | **<!-- cifra:recursos.TOTAL.mt_p50 -->72.7<!-- /cifra -->** | **<!-- cifra:recursos.TOTAL.ley_p50 -->1.43<!-- /cifra -->** | **<!-- cifra:recursos.TOTAL.koz_p50 -->3 344<!-- /cifra -->** | <!-- cifra:recursos.TOTAL.koz_p10 -->3 210<!-- /cifra --> a <!-- cifra:recursos.TOTAL.koz_p90 -->3 511<!-- /cifra --> | <!-- cifra:recursos.TOTAL.koz_ok -->3 079<!-- /cifra --> |

Los P50 de los dominios no suman el del total: cada uno es la mediana de su propia distribución.

Casi todo es **Inferido**, la categoría de menor confianza: hay un sondaje a 50 m o menos. Solo <!-- cifra:recursos.TOTAL.mt_medido_indicado -->2.7<!-- /cifra --> de <!-- cifra:recursos.TOTAL.mt_p50 -->72.7<!-- /cifra --> Mt llegan a Medido o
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
