# Incertidumbre y recursos

## Por qué simular

El kriging entrega un mapa suave: acierta en la media, pero esconde los extremos, y de ellos depende qué bloque supera la ley
de corte. La simulación gaussiana secuencial genera 100 modelos igual de probables que respetan los datos y el variograma. Lo que
cambia entre ellos es lo que no se sabe.

![Curvas tonelaje-ley de la simulación y del kriging](../img/informe/tonelaje-ley.png)

## Recurso sobre 0.5 g/t

| Dominio | Mt | Au (g/t) | koz (P50) | P10 a P90 | koz, kriging |
|---|---:|---:|---:|---:|---:|
| BX | {{ recursos.BX.mt_p50 }} | {{ recursos.BX.ley_p50 }} | {{ recursos.BX.koz_p50 }} | {{ recursos.BX.koz_p10 }} a {{ recursos.BX.koz_p90 }} | {{ recursos.BX.koz_ok }} |
| MB | {{ recursos.MB.mt_p50 }} | {{ recursos.MB.ley_p50 }} | {{ recursos.MB.koz_p50 }} | {{ recursos.MB.koz_p10 }} a {{ recursos.MB.koz_p90 }} | {{ recursos.MB.koz_ok }} |
| SK | {{ recursos.SK.mt_p50 }} | {{ recursos.SK.ley_p50 }} | {{ recursos.SK.koz_p50 }} | {{ recursos.SK.koz_p10 }} a {{ recursos.SK.koz_p90 }} | {{ recursos.SK.koz_ok }} |
| QDP | {{ recursos.QDP.mt_p50 }} | {{ recursos.QDP.ley_p50 }} | {{ recursos.QDP.koz_p50 }} | {{ recursos.QDP.koz_p10 }} a {{ recursos.QDP.koz_p90 }} | {{ recursos.QDP.koz_ok }} |
| **Total** | **{{ recursos.TOTAL.mt_p50 }}** | **{{ recursos.TOTAL.ley_p50 }}** | **{{ recursos.TOTAL.koz_p50 }}** | {{ recursos.TOTAL.koz_p10 }} a {{ recursos.TOTAL.koz_p90 }} | {{ recursos.TOTAL.koz_ok }} |

Todo es **Inferido**. Un bloque es Indicado si está cerca de tres sondajes, al menos tres participan en su estimación y la ley de un
año de producción se conoce con ±15 % al 90 % de confianza `[SUPUESTO]`. Hay bloques que cumplen lo primero y lo segundo; ninguno,
lo tercero.

!!! warning "La banda no es toda la incertidumbre"
    Mide solo la variabilidad de la ley, con todo lo demás fijo. No incluye la densidad (supuesta: ±10 % mueve las onzas
    ±10 %), la forma de los sólidos ni el variograma.

## Por qué el kriging y la simulación difieren

El kriging suaviza, así que deja menos material sobre un corte alto. Además parten de referencias distintas: uno promedia los datos de
alrededor, la otra reproduce la distribución de todo el dominio. Se llevan los dos hasta el VAN para que se vea cuánto pesa esa
elección.
