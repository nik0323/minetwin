# Estimación de la ley

## 1. Separar la roca en dominios

No conviene promediar roca rica con roca pobre. Las litologías se agrupan en dominios, y cada uno se estima solo con sus datos.

| Dominio | Au medio (g/t) | Coef. de variación | Volumen (Mm³) |
|---|---:|---:|---:|
| BX, brecha | <!-- cifra:dominio.BX.ley -->1.59<!-- /cifra --> | <!-- cifra:dominio.BX.cv -->1.8<!-- /cifra --> | <!-- cifra:solidos.BX.volumen -->29.2<!-- /cifra --> |
| MB, mármol y carbonatos | <!-- cifra:dominio.MB.ley -->0.23<!-- /cifra --> | <!-- cifra:dominio.MB.cv -->3.1<!-- /cifra --> | <!-- cifra:solidos.MB.volumen -->207.6<!-- /cifra --> |
| SK, skarn | <!-- cifra:dominio.SK.ley -->0.47<!-- /cifra --> | <!-- cifra:dominio.SK.cv -->4.2<!-- /cifra --> | <!-- cifra:solidos.SK.volumen -->20.8<!-- /cifra --> |
| QDP, pórfido | <!-- cifra:dominio.QDP.ley -->0.06<!-- /cifra --> | <!-- cifra:dominio.QDP.cv -->7.1<!-- /cifra --> | <!-- cifra:solidos.QDP.volumen -->50.2<!-- /cifra --> |

Los sólidos interpolan la distancia al contacto de cada dominio
([ADR-027](../adr/027-solidos-implicitos-vtk-propio.md)). En plataformas que el modelo no vio aciertan
el <!-- cifra:solidos.acierto -->62.7<!-- /cifra --> % de los metros, contra <!-- cifra:solidos.vecino -->57.8<!-- /cifra --> % de copiar la roca más cercana. Pero decir siempre
"mármol" acertaría <!-- cifra:solidos.mayoria -->64.4<!-- /cifra --> %, y en el promedio por dominio el modelo queda apenas detrás del vecino (<!-- cifra:solidos.acierto_dominio -->30<!-- /cifra -->
contra <!-- cifra:solidos.vecino_dominio -->32<!-- /cifra --> %). Lejos de los sondajes la forma de los cuerpos no se conoce bien, y es una fuente de error importante.

## 2. Medir la continuidad

El variograma mide cuánto difieren dos leyes según la distancia y la dirección que las separa: sube hasta la distancia en que una
muestra ya no informa sobre la otra.

![Variograma de BX y MB en normal scores](../img/informe/variogramas.png)

Unas pocas leyes muy altas lo vuelven inestable. El modelo se ajusta sobre los *normal scores* (las leyes transformadas para que
sigan una campana de Gauss) y de él se deduce el de la ley con
polinomios de Hermite ([ADR-039](../adr/039-variograma-de-la-ley-desde-normal-scores.md)):

$$
\gamma_Z(\mathbf{h})=\mathrm{Var}(Z)-\sum_{k\ge1}\varphi_k^2\rho_Y(\mathbf{h})^k .
$$

## 3. Estimar cada bloque

El kriging ordinario promedia los compósitos vecinos con los pesos que minimizan la varianza del error sin introducir sesgo:

$$
\sum_j\lambda_jC(\mathbf{x}_i,\mathbf{x}_j)+\mu=\bar C(\mathbf{x}_i,V),\qquad \sum_j\lambda_j=1 .
$$

Los bloques son de 10 × 10 × 5 m. Se usan entre 4 y 24 compósitos, a lo más 4 por cada octavo del espacio alrededor y 6 por sondaje, hasta a 200 m
`[SUPUESTO]`. El código es propio y en los tests coincide con
pykrige y gstools.

## 4. Comprobar

| Dominio | Kriging frente al vecino más cercano | Rango por muestreo (P5 a P95) | Ganancia sin su sondaje | Ganancia sin su plataforma |
|---|---:|---:|---:|---:|
| BX | <!-- cifra:kriging.BX.diferencia -->25<!-- /cifra --> % | <!-- cifra:kriging.BX.diferencia_p5 -->11<!-- /cifra --> a <!-- cifra:kriging.BX.diferencia_p95 -->44<!-- /cifra --> % | <!-- cifra:kriging.BX.ganancia_sondaje -->18<!-- /cifra --> % | <!-- cifra:kriging.BX.ganancia_plataforma -->15<!-- /cifra --> % |
| MB | <!-- cifra:kriging.MB.diferencia -->7<!-- /cifra --> % | <!-- cifra:kriging.MB.diferencia_p5 -->−1<!-- /cifra --> a <!-- cifra:kriging.MB.diferencia_p95 -->13<!-- /cifra --> % | <!-- cifra:kriging.MB.ganancia_sondaje -->14<!-- /cifra --> % | <!-- cifra:kriging.MB.ganancia_plataforma -->7<!-- /cifra --> % |
| SK | <!-- cifra:kriging.SK.diferencia -->8<!-- /cifra --> % | <!-- cifra:kriging.SK.diferencia_p5 -->−20<!-- /cifra --> a <!-- cifra:kriging.SK.diferencia_p95 -->39<!-- /cifra --> % | <!-- cifra:kriging.SK.ganancia_sondaje -->−7<!-- /cifra --> % | <!-- cifra:kriging.SK.ganancia_plataforma -->−7<!-- /cifra --> % |
| QDP | <!-- cifra:kriging.QDP.diferencia -->−9<!-- /cifra --> % | <!-- cifra:kriging.QDP.diferencia_p5 -->−28<!-- /cifra --> a <!-- cifra:kriging.QDP.diferencia_p95 -->17<!-- /cifra --> % | <!-- cifra:kriging.QDP.ganancia_sondaje -->3<!-- /cifra --> % | <!-- cifra:kriging.QDP.ganancia_plataforma -->−1<!-- /cifra --> % |

- **Diferencia:** si el rango incluye el 0, los datos no alcanzan para decir que haya sesgo. Lo incluyen todos menos BX.
- **Ganancia:** parte del error cuadrático que se evita frente a usar la media. Negativa significa que la media predice mejor.

> **Cómo leerlo.** La media de MB, SK y QDP es defendible. La de BX, donde está la mayor parte del oro, queda en duda: el kriging da <!-- cifra:kriging.BX.diferencia -->25<!-- /cifra --> % más que el vecino más cercano, y más de la mitad de la diferencia sale de una zona rica cerca de la cota 2 010. Sin la plataforma más cercana, el kriging le gana a la media en BX y MB, y no en SK ni QDP. La ley de un bloque lejos de los sondajes no debe leerse sola.
