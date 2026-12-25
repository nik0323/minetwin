# Incertidumbre y recursos

## Por qué simular

El kriging entrega un mapa suave: acierta en la media, pero esconde los extremos, y de ellos depende qué bloque supera la ley
de corte. La simulación gaussiana secuencial genera 100 modelos igual de probables que respetan los datos y el variograma. Lo que
cambia entre ellos es lo que no se sabe.

![Curvas tonelaje-ley de la simulación y del kriging](../img/informe/tonelaje-ley.png)

## Recurso sobre 0.5 g/t

| Dominio | Mt | Au (g/t) | koz (P50) | P10 a P90 | koz, kriging |
|---|---:|---:|---:|---:|---:|
| BX | <!-- cifra:recursos.BX.mt_p50 -->41.9<!-- /cifra --> | <!-- cifra:recursos.BX.ley_p50 -->2.33<!-- /cifra --> | <!-- cifra:recursos.BX.koz_p50 -->3 136<!-- /cifra --> | <!-- cifra:recursos.BX.koz_p10 -->2 908<!-- /cifra --> a <!-- cifra:recursos.BX.koz_p90 -->3 344<!-- /cifra --> | <!-- cifra:recursos.BX.koz_ok -->2 899<!-- /cifra --> |
| MB | <!-- cifra:recursos.MB.mt_p50 -->42.6<!-- /cifra --> | <!-- cifra:recursos.MB.ley_p50 -->0.89<!-- /cifra --> | <!-- cifra:recursos.MB.koz_p50 -->1 212<!-- /cifra --> | <!-- cifra:recursos.MB.koz_p10 -->1 174<!-- /cifra --> a <!-- cifra:recursos.MB.koz_p90 -->1 256<!-- /cifra --> | <!-- cifra:recursos.MB.koz_ok -->1 047<!-- /cifra --> |
| SK | <!-- cifra:recursos.SK.mt_p50 -->6.0<!-- /cifra --> | <!-- cifra:recursos.SK.ley_p50 -->1.39<!-- /cifra --> | <!-- cifra:recursos.SK.koz_p50 -->268<!-- /cifra --> | <!-- cifra:recursos.SK.koz_p10 -->247<!-- /cifra --> a <!-- cifra:recursos.SK.koz_p90 -->292<!-- /cifra --> | <!-- cifra:recursos.SK.koz_ok -->358<!-- /cifra --> |
| QDP | <!-- cifra:recursos.QDP.mt_p50 -->2.1<!-- /cifra --> | <!-- cifra:recursos.QDP.ley_p50 -->0.68<!-- /cifra --> | <!-- cifra:recursos.QDP.koz_p50 -->45<!-- /cifra --> | <!-- cifra:recursos.QDP.koz_p10 -->40<!-- /cifra --> a <!-- cifra:recursos.QDP.koz_p90 -->50<!-- /cifra --> | <!-- cifra:recursos.QDP.koz_ok -->6<!-- /cifra --> |
| **Total** | **<!-- cifra:recursos.TOTAL.mt_p50 -->92.4<!-- /cifra -->** | **<!-- cifra:recursos.TOTAL.ley_p50 -->1.57<!-- /cifra -->** | **<!-- cifra:recursos.TOTAL.koz_p50 -->4 646<!-- /cifra -->** | <!-- cifra:recursos.TOTAL.koz_p10 -->4 422<!-- /cifra --> a <!-- cifra:recursos.TOTAL.koz_p90 -->4 871<!-- /cifra --> | <!-- cifra:recursos.TOTAL.koz_ok -->4 310<!-- /cifra --> |

Los P50 de los dominios no suman el del total: cada uno es la mediana de su propia distribución.

Todo es **Inferido**, la categoría de menor confianza: hay un sondaje a 50 m o menos. Un bloque sería Indicado si está cerca de tres
sondajes, al menos tres participan en su estimación y la ley de un panel de 200 × 200 × 20 m (unas 2.2 Mt) se conoce con ±15 % al 90 %
de confianza `[SUPUESTO]`. Hay bloques que cumplen lo primero y lo segundo; ninguno, lo tercero.

Ese panel representa un año de producción a 2.2 Mt/año, pero el plan procesa <!-- cifra:supuesto.planta -->5<!-- /cifra --> Mt/año. Con un panel más grande el error bajaría y
algún bloque podría llegar a Indicado.

> **La banda no es toda la incertidumbre.** Mide solo la variabilidad de la ley, con todo lo demás fijo. No incluye la densidad (supuesta: ±10 % mueve las onzas ±10 %), la forma de los sólidos ni el variograma.

## Por qué el kriging y la simulación difieren

El kriging suaviza, así que deja menos material sobre un corte alto. Además parten de referencias distintas: uno promedia los datos de
alrededor, la otra reproduce la distribución de todo el dominio. Se llevan los dos hasta el VAN para que se vea cuánto pesa esa
elección.
