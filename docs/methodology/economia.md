# Economía

## Arsénico y recuperación

El oro va asociado a arsénico, que baja la recuperación y castiga el precio del concentrado. No hay ensayos metalúrgicos; la
recuperación es una función supuesta `[SUPUESTO]`:

\[
R=0.92-0.10\,\log_{10}\!\left(\frac{\mathrm{As}}{100\ \mathrm{ppm}}\right),\qquad 0.60\le R\le0.92 .
\]

Sobre 0.5 g/t el arsénico medio es {{ geomet.TOTAL.as }} ppm y la recuperación, {{ geomet.TOTAL.recuperacion }} %. Sobre 1 % de As el
concentrado puede no tener comprador, así que todo se calcula también **sin vender ese material**.

## Rajo óptimo

Cada bloque vale lo que deja en la planta menos lo que cuesta extraerlo. El rajo es el conjunto de mayor valor que respeta un talud de
{{ supuesto.talud }}° `[SUPUESTO]`: para sacar un bloque hay que sacar los de encima. Se resuelve de forma exacta con el algoritmo de
pseudoflujo ([ADR-029](../adr/029-pseudoflow-propio.md)).

![Sección con la ley estimada, el terreno y el rajo](../img/informe/seccion.png)

## Plan y VAN

Se prueban rajos de distinto tamaño, de 1 a 4 fases, y se elige el plan de mayor VAN **después de impuestos**: royalty minero, impuesto a
la renta y costos fijos ([ADR-038](../adr/038-impuestos-chilenos-y-costos-fijos.md)). Es una búsqueda entre planes, no un óptimo
demostrado ([ADR-030](../adr/030-plan-por-busqueda-de-fases.md)).

| Leyes de diseño | Mineral (Mt) | koz recuperables | VAN (MUSD) | TIR | VAN mediano con riesgo | Prob. de perder |
|---|---:|---:|---:|---:|---:|---:|
| Simulación | {{ plan.sgs.mineral }} | {{ plan.sgs.koz }} | **{{ plan.sgs.van }}** | {{ plan.sgs.tir }} % | {{ plan.sgs.p50 }} | {{ plan.sgs.negativo }} % |
| Kriging | {{ plan.ok.mineral }} | {{ plan.ok.koz }} | {{ plan.ok.van }} | {{ plan.ok.tir }} % | {{ plan.ok.p50 }} | {{ plan.ok.negativo }} % |
| Simulación, sin vender As alto | {{ plan.sgs_as.mineral }} | {{ plan.sgs_as.koz }} | {{ plan.sgs_as.van }} | {{ plan.sgs_as.tir }} % | {{ plan.sgs_as.p50 }} | {{ plan.sgs_as.negativo }} % |
| Kriging, sin vender As alto | {{ plan.ok_as.mineral }} | {{ plan.ok_as.koz }} | {{ plan.ok_as.van }} | {{ plan.ok_as.tir }} % | {{ plan.ok_as.p50 }} | {{ plan.ok_as.negativo }} % |

![VAN de cada rajo anidado](../img/informe/rajos-anidados.png)

El tamaño del rajo casi no importa: entre los factores 0.55 y 1.05 el VAN va de {{ plan.sgs.empate_min }} a {{ plan.sgs.empate_max }} MUSD.

## Riesgo

El plan se evalúa con cada realización de ley y con 20 000 trayectorias de precio.

![Distribución del VAN](../img/informe/riesgo-van.png)

El precio explica el {{ plan.sgs.por_precio }} % de la variación. El precio base, {{ supuesto.precio }} USD/oz, es cercano al promedio de cinco
años; el último mes de la serie marca {{ precio.ultimo }}. Con 4 400 USD/oz el VAN sería {{ sensibilidad.price_usd_oz.4400 }} MUSD y con
2 100, {{ sensibilidad.price_usd_oz.2100 }}.

![Sensibilidad del VAN a cada supuesto](../img/informe/sensibilidad.png)

!!! note "Cómo leerlo"
    El resultado cambia de signo dentro del rango razonable de precios. No dice que el proyecto convenga ni que no: dice que depende
    del precio y de poder vender el arsénico.
