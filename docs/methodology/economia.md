# Economía

## Arsénico y recuperación

El oro va asociado a arsénico, que baja la recuperación y castiga el precio del concentrado. No hay ensayos metalúrgicos; la
recuperación es una función supuesta `[SUPUESTO]`:

$$
R=0.92-0.10\log_{10}\left(\frac{\mathrm{As}}{100~\mathrm{ppm}}\right),\qquad 0.60\le R\le0.92 .
$$

Sobre 0.5 g/t, con las leyes del kriging, el arsénico medio es <!-- cifra:geomet.TOTAL.as -->517<!-- /cifra --> ppm y la recuperación, <!-- cifra:geomet.TOTAL.recuperacion -->84.6<!-- /cifra --> %; con la
simulación, <!-- cifra:geomet.TOTAL.as_p50 -->427<!-- /cifra --> ppm y <!-- cifra:geomet.TOTAL.recuperacion_p50 -->85.9<!-- /cifra --> %. Sobre 1 % de As el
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
| Simulación | <!-- cifra:plan.sgs.mineral -->38.3<!-- /cifra --> | <!-- cifra:plan.sgs.koz -->1 843<!-- /cifra --> | **<!-- cifra:plan.sgs.van -->287<!-- /cifra -->** | <!-- cifra:plan.sgs.tir -->9.0<!-- /cifra --> % | <!-- cifra:plan.sgs.p50 -->46<!-- /cifra --> | <!-- cifra:plan.sgs.negativo -->48<!-- /cifra --> % |
| Kriging | <!-- cifra:plan.ok.mineral -->68.2<!-- /cifra --> | <!-- cifra:plan.ok.koz -->2 460<!-- /cifra --> | <!-- cifra:plan.ok.van -->594<!-- /cifra --> | <!-- cifra:plan.ok.tir -->12.1<!-- /cifra --> % | <!-- cifra:plan.ok.p50 -->−136<!-- /cifra --> | <!-- cifra:plan.ok.negativo -->55<!-- /cifra --> % |
| Simulación, sin vender As alto | <!-- cifra:plan.sgs_as.mineral -->20.1<!-- /cifra --> | <!-- cifra:plan.sgs_as.koz -->428<!-- /cifra --> | <!-- cifra:plan.sgs_as.van -->−491<!-- /cifra --> | <!-- cifra:plan.sgs_as.tir -->−18.9<!-- /cifra --> % | <!-- cifra:plan.sgs_as.p50 -->−553<!-- /cifra --> | <!-- cifra:plan.sgs_as.negativo -->94<!-- /cifra --> % |
| Kriging, sin vender As alto | <!-- cifra:plan.ok_as.mineral -->38.6<!-- /cifra --> | <!-- cifra:plan.ok_as.koz -->869<!-- /cifra --> | <!-- cifra:plan.ok_as.van -->−406<!-- /cifra --> | <!-- cifra:plan.ok_as.tir -->−4.6<!-- /cifra --> % | <!-- cifra:plan.ok_as.p50 -->−836<!-- /cifra --> | <!-- cifra:plan.ok_as.negativo -->93<!-- /cifra --> % |

![VAN de cada rajo anidado](../img/informe/rajos-anidados.png)

El tamaño del rajo casi no importa: entre los rajos diseñados con 0.55 y 1.05 veces el precio base, el VAN va de <!-- cifra:plan.sgs.empate_min -->263<!-- /cifra --> a <!-- cifra:plan.sgs.empate_max -->287<!-- /cifra --> MUSD.

## Riesgo

El plan se evalúa con cada realización de ley y con 20 000 trayectorias de precio.

![Distribución del VAN](../img/informe/riesgo-van.png)

El precio explica el <!-- cifra:plan.sgs.por_precio -->99<!-- /cifra --> % de la variación. El precio base, <!-- cifra:supuesto.precio -->2 750<!-- /cifra --> USD/oz, es cercano al promedio de cinco
años; el último mes de la serie marca <!-- cifra:precio.ultimo -->3 821<!-- /cifra -->. Con 4 400 USD/oz el VAN sería <!-- cifra:sensibilidad.price_usd_oz.4400 -->1 512<!-- /cifra --> MUSD y con
2 100, <!-- cifra:sensibilidad.price_usd_oz.2100 -->−167<!-- /cifra -->.

![Sensibilidad del VAN a cada supuesto](../img/informe/sensibilidad.png)

> **Cómo leerlo.** El resultado cambia de signo dentro del rango razonable de precios. No dice que el proyecto convenga ni que no: dice que depende del precio y de poder vender el arsénico.
