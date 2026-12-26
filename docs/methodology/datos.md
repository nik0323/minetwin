# Datos y calidad

![Planta de sondajes en la grilla local](../img/informe/sondajes.png)

La base tiene cuatro tablas: collares, desviaciones, ensayos (Au, Ag, As, Cu y Zn) y litología. Es la base de un curso universitario,
**Modelamiento y Evaluación de Recursos**. Las coordenadas están en metros, sin un sistema de referencia conocido.

## De los archivos a las tablas

| Capa | Qué contiene | Qué garantiza |
|---|---|---|
| Crudos | Los CSV entregados | No cambian: se verifican por SHA-256 |
| Bronze | Una tabla por archivo, como texto | Cada fila guarda de qué archivo y línea viene |
| Silver | Tablas limpias y con tipos | Toda fila descartada queda en cuarentena con su motivo |
| Gold | Resultados de cada cálculo | Se rehacen con `make repro` |

En silver quedan <!-- cifra:datos.sondajes -->264<!-- /cifra --> sondajes, <!-- cifra:datos.ensayos -->34 204<!-- /cifra --> ensayos y <!-- cifra:datos.litologia -->9 597<!-- /cifra --> tramos de litología.
Hay <!-- cifra:datos.cuarentena -->262<!-- /cifra --> filas en cuarentena; <!-- cifra:datos.cuarentena_q6 -->257<!-- /cifra --> son intervalos que se traslapan con otro.

## Decisiones que cambian el resultado

- **Oro bajo detección.** El <!-- cifra:datos.censurado -->35.2<!-- /cifra --> % de los ensayos está en 5 ppb o menos. En las estadísticas y los
  compósitos toma la mitad del límite `[SUPUESTO]`. Borrarlos subiría la ley media.
- **Sondajes sospechosos.** <!-- cifra:datos.sospechosos -->17<!-- /cifra --> sondajes tienen coordenadas con espaciamiento constante. Se muestran en el
  visor y quedan fuera de la estimación ([ADR-033](../adr/033-sondajes-sospechosos-fuera-de-la-estimacion.md)).
- **Ejes cruzados.** La tabla de collares trae cambiados el este y el norte. Se comprobó comparando las leyes de sondajes vecinos y se corrigió
  ([ADR-047](../adr/047-ejes-de-las-coordenadas.md)).
- **Duplicados.** De cada grupo con el mismo intervalo se conserva una muestra al azar, con semilla fija.
- **Dip positivo.** Se lee como hacia abajo ([ADR-024](../adr/024-decisiones-datos-usuario.md)).

## Trayectoria de los sondajes

Un sondaje se curva. Entre dos mediciones se supone un arco de círculo (curvatura mínima): con direcciones unitarias
$\mathbf{t}_1$ y $\mathbf{t}_2$ que forman un ángulo $\beta$, y un largo $\Delta L$,

$$
\Delta\mathbf{x}=\frac{\Delta L}{2}(\mathbf{t}_1+\mathbf{t}_2)\frac{2}{\beta}\tan\frac{\beta}{2}.
$$

## ¿Se parece a un depósito real?

La ley media de las muestras sobre 0.5 g/t es <!-- cifra:contraste.ley -->1.70<!-- /cifra --> g/t. En los modelos públicos del USGS eso es el
percentil <!-- cifra:contraste.carlin.percentil -->44<!-- /cifra --> de los depósitos tipo Carlin y el <!-- cifra:contraste.skarn.percentil -->5<!-- /cifra --> de los skarns auríferos: se
parece más a oro diseminado en carbonatos que a un skarn de alta ley. La media de unas muestras no es la ley de un depósito,
así que solo sirve para el orden de magnitud.
