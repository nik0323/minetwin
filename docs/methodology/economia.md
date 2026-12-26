# Economía

## Arsénico y recuperación

El oro va asociado a arsénico, que baja la recuperación y castiga el precio del concentrado. No hay ensayos metalúrgicos; la
recuperación es una función supuesta `[SUPUESTO]`:

$$
R=0.92-0.10\log_{10}\left(\frac{\mathrm{As}}{100~\mathrm{ppm}}\right),\qquad 0.60\le R\le0.92 .
$$

Sobre 0.5 g/t, con las leyes del kriging, el arsénico medio es <!-- cifra:geomet.TOTAL.as -->445<!-- /cifra --> ppm y la recuperación, <!-- cifra:geomet.TOTAL.recuperacion -->85.5<!-- /cifra --> %; con la
simulación, <!-- cifra:geomet.TOTAL.as_p50 -->354<!-- /cifra --> ppm y <!-- cifra:geomet.TOTAL.recuperacion_p50 -->86.6<!-- /cifra --> %. Sobre 1 % de As el
concentrado puede no tener comprador, así que todo se calcula también **sin vender ese material**.

## Rajo óptimo

Cada bloque vale lo que deja en la planta menos lo que cuesta extraerlo. El rajo es el conjunto de mayor valor que respeta un talud
de <!-- cifra:supuesto.talud -->45<!-- /cifra -->° `[SUPUESTO]`: para sacar un bloque hay que sacar los de encima. Se resuelve de forma exacta con el algoritmo de
pseudoflujo ([ADR-029](../adr/029-pseudoflow-propio.md)).

![Sección con la ley estimada, el terreno y el rajo](../img/informe/seccion.png)

Los colores son la ley del kriging. El rajo es el óptimo de la simulación antes de descontar; el del plan es más chico.

## Plan y VAN

Se prueban rajos de distinto tamaño, de 1 a 4 fases, y se elige el plan de mayor VAN **después de impuestos**: royalty minero, impuesto a
la renta y costos fijos ([ADR-038](../adr/038-impuestos-chilenos-y-costos-fijos.md)). Es una búsqueda entre planes, no un óptimo
demostrado ([ADR-030](../adr/030-plan-por-busqueda-de-fases.md)).

| Leyes para diseñar el rajo | Mineral (Mt) | koz recuperables | VAN (MUSD) | TIR | VAN mediano con riesgo | Prob. de VAN negativo |
|---|---:|---:|---:|---:|---:|---:|
| Simulación | <!-- cifra:plan.sgs.mineral -->33.4<!-- /cifra --> | <!-- cifra:plan.sgs.koz -->1 236<!-- /cifra --> | **<!-- cifra:plan.sgs.van -->262<!-- /cifra -->** | <!-- cifra:plan.sgs.tir -->11.3<!-- /cifra --> % | <!-- cifra:plan.sgs.p50 -->117<!-- /cifra --> | <!-- cifra:plan.sgs.negativo -->42<!-- /cifra --> % |
| Kriging | <!-- cifra:plan.ok.mineral -->44.7<!-- /cifra --> | <!-- cifra:plan.ok.koz -->1 623<!-- /cifra --> | <!-- cifra:plan.ok.van -->430<!-- /cifra --> | <!-- cifra:plan.ok.tir -->13.4<!-- /cifra --> % | <!-- cifra:plan.ok.p50 -->−97<!-- /cifra --> | <!-- cifra:plan.ok.negativo -->55<!-- /cifra --> % |
| Simulación, sin vender As alto | <!-- cifra:plan.sgs_as.mineral -->31.8<!-- /cifra --> | <!-- cifra:plan.sgs_as.koz -->746<!-- /cifra --> | <!-- cifra:plan.sgs_as.van -->−381<!-- /cifra --> | <!-- cifra:plan.sgs_as.tir -->−6.0<!-- /cifra --> % | <!-- cifra:plan.sgs_as.p50 -->−485<!-- /cifra --> | <!-- cifra:plan.sgs_as.negativo -->82<!-- /cifra --> % |
| Kriging, sin vender As alto | <!-- cifra:plan.ok_as.mineral -->33.6<!-- /cifra --> | <!-- cifra:plan.ok_as.koz -->766<!-- /cifra --> | <!-- cifra:plan.ok_as.van -->−226<!-- /cifra --> | <!-- cifra:plan.ok_as.tir -->−2.6<!-- /cifra --> % | <!-- cifra:plan.ok_as.p50 -->−612<!-- /cifra --> | <!-- cifra:plan.ok_as.negativo -->90<!-- /cifra --> % |

![VAN de cada rajo anidado](../img/informe/rajos-anidados.png)

El tamaño del rajo importa poco: entre los rajos diseñados con 0.55 y 1.05 veces el precio base, el VAN va de <!-- cifra:plan.sgs.empate_min -->222<!-- /cifra --> a <!-- cifra:plan.sgs.empate_max -->262<!-- /cifra --> MUSD.

## Riesgo

El plan se evalúa con cada realización de ley y con 20 000 trayectorias de precio.

![Distribución del VAN](../img/informe/riesgo-van.png)

El precio explica el <!-- cifra:plan.sgs.por_precio -->99<!-- /cifra --> % de la variación. El precio base, <!-- cifra:supuesto.precio -->2 750<!-- /cifra --> USD/oz, es cercano al promedio de cinco
años; el último mes de la serie marca <!-- cifra:precio.ultimo -->3 821<!-- /cifra -->. Con 4 400 USD/oz el VAN sería <!-- cifra:sensibilidad.price_usd_oz.4400 -->1 404<!-- /cifra --> MUSD y con
2 100, <!-- cifra:sensibilidad.price_usd_oz.2100 -->−102<!-- /cifra -->.

![Sensibilidad del VAN a cada supuesto](../img/informe/sensibilidad.png)

> **Cómo leerlo.** El resultado cambia de signo dentro del rango razonable de precios. No dice que el proyecto convenga ni que no: dice que depende del precio y de poder vender el arsénico.
