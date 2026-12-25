# Estimación de la ley

## 1. Separar la roca en dominios

No conviene promediar roca rica con roca pobre. Las litologías se agrupan en dominios, y cada uno se estima solo con sus datos.

| Dominio | Au medio (g/t) | Coef. de variación | Volumen (Mm³) |
|---|---:|---:|---:|
| BX, brecha | {{ dominio.BX.ley }} | {{ dominio.BX.cv }} | {{ solidos.BX.volumen }} |
| MB, mármol y carbonatos | {{ dominio.MB.ley }} | {{ dominio.MB.cv }} | {{ solidos.MB.volumen }} |
| SK, skarn | {{ dominio.SK.ley }} | {{ dominio.SK.cv }} | {{ solidos.SK.volumen }} |
| QDP, pórfido | {{ dominio.QDP.ley }} | {{ dominio.QDP.cv }} | {{ solidos.QDP.volumen }} |

Los sólidos interpolan la distancia al contacto de cada dominio
([ADR-027](../adr/027-solidos-implicitos-vtk-propio.md)). En plataformas que el modelo no vio aciertan el
{{ solidos.acierto }} % de los metros, contra {{ solidos.vecino }} % de copiar la roca más cercana. Es una mejora chica: la forma de
los cuerpos es una fuente de error importante.

## 2. Medir la continuidad

El variograma mide cuánto difieren dos leyes según la distancia y la dirección que las separa.

![Variograma de BX y MB en normal scores](../img/informe/variogramas.png)

Unas pocas leyes muy altas lo vuelven inestable. El modelo se ajusta sobre los *normal scores* y de él se deduce el de la ley con
polinomios de Hermite ([ADR-039](../adr/039-variograma-de-la-ley-desde-normal-scores.md)):

\[
\gamma_Z(\mathbf{h})=\operatorname{Var}(Z)-\sum_{k\ge1}\varphi_k^2\,\rho_Y(\mathbf{h})^k .
\]

## 3. Estimar cada bloque

El kriging ordinario promedia los compósitos vecinos con los pesos que minimizan la varianza del error sin introducir sesgo:

\[
\sum_j\lambda_j\,C(\mathbf{x}_i,\mathbf{x}_j)+\mu=\bar C(\mathbf{x}_i,V),\qquad \sum_j\lambda_j=1 .
\]

Los bloques son de 10 × 10 × 5 m. Se usan entre 4 y 24 compósitos, a lo más 4 por octante y 6 por sondaje, hasta a 200 m
`[SUPUESTO]`. El código es propio y en los tests coincide con pykrige y gstools.

## 4. Comprobar

| Dominio | Kriging frente al vecino más cercano | Rango por muestreo (P5 a P95) | Ganancia sin su sondaje | Ganancia sin su plataforma |
|---|---:|---:|---:|---:|
| BX | {{ kriging.BX.diferencia }} % | {{ kriging.BX.diferencia_p5 }} a {{ kriging.BX.diferencia_p95 }} % | {{ kriging.BX.ganancia_sondaje }} % | {{ kriging.BX.ganancia_plataforma }} % |
| MB | {{ kriging.MB.diferencia }} % | {{ kriging.MB.diferencia_p5 }} a {{ kriging.MB.diferencia_p95 }} % | {{ kriging.MB.ganancia_sondaje }} % | {{ kriging.MB.ganancia_plataforma }} % |
| SK | {{ kriging.SK.diferencia }} % | {{ kriging.SK.diferencia_p5 }} a {{ kriging.SK.diferencia_p95 }} % | {{ kriging.SK.ganancia_sondaje }} % | {{ kriging.SK.ganancia_plataforma }} % |
| QDP | {{ kriging.QDP.diferencia }} % | {{ kriging.QDP.diferencia_p5 }} a {{ kriging.QDP.diferencia_p95 }} % | {{ kriging.QDP.ganancia_sondaje }} % | {{ kriging.QDP.ganancia_plataforma }} % |

- **Diferencia:** si el rango incluye el 0, los datos no alcanzan para decir que haya sesgo. Lo incluyen BX y SK.
- **Ganancia:** parte del error cuadrático que se evita frente a usar la media. Negativa significa que la media predice mejor.

!!! note "Cómo leerlo"
    La media de cada dominio es defendible; la ley de un bloque lejos de los sondajes, no. Sin la plataforma más cercana, el
    kriging no le gana a la media en ningún dominio.
