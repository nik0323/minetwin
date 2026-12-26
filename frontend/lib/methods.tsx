import type { ReactNode } from "react";

export const REPO = "https://github.com/nik0323/minetwin";

export interface MethodInfo {
  title: string;
  steps: ReactNode[];
  /** Contenido de un `<math>`. */
  formula?: ReactNode;
  where?: ReactNode;
  check: ReactNode;
  limit: ReactNode;
  /** Archivo del repositorio y qué se encuentra ahí. */
  code: [string, string][];
}

const sum = (under: ReactNode) => <munder><mo>∑</mo>{under}</munder>;

/** Un método por resultado visible. Cada afirmación sale del código o de docs/methodology; al cambiar uno, cambiar el otro. */
const ALL = {
  traza: {
    title: "la posición de cada tramo",
    steps: [
      "Cada sondaje trae la boca (coordenadas) y mediciones de rumbo e inclinación a distintas profundidades.",
      "Entre dos mediciones se supone que el sondaje sigue un arco de círculo: es el método de curvatura mínima.",
      "Con esa curva se ubica en el espacio cada tramo analizado.",
    ],
    formula: <><mi>Δ𝐱</mi><mo>=</mo><mfrac><mrow><mi>Δ</mi><mi>L</mi></mrow><mn>2</mn></mfrac><mo>(</mo><msub><mi>𝐭</mi><mn>1</mn></msub><mo>+</mo><msub><mi>𝐭</mi><mn>2</mn></msub><mo>)</mo><mfrac><mn>2</mn><mi>β</mi></mfrac><mi>tan</mi><mfrac><mi>β</mi><mn>2</mn></mfrac></>,
    where: "t₁ y t₂: dirección del sondaje en dos mediciones seguidas. β: ángulo entre ellas. ΔL: metros entre ambas.",
    check: "Es exacta para un arco de círculo, y las pruebas la comparan con un ejemplo publicado.",
    limit: "Si faltan mediciones, la curva real entre dos puntos no se conoce.",
    code: [["src/minetwin/drillholes/desurvey.py", "Curvatura mínima"], ["src/minetwin/silver/tables.py", "Limpieza de la base"]],
  },
  solidos: {
    title: "la forma de cada roca",
    steps: [
      "En cada muestra se mide, a lo largo del sondaje, la distancia al contacto más cercano con otra roca: negativa adentro, positiva afuera.",
      "Esa distancia se interpola en todo el volumen con funciones de base radial, que unen puntos dispersos con una superficie suave.",
      "En cada punto gana la roca con menor distancia, y la superficie que las separa se extrae con marching cubes, un algoritmo que la arma con triángulos.",
    ],
    check: "Se esconden plataformas completas de sondajes y se predice su roca. Se compara con copiar la roca de la muestra más cercana.",
    limit: "Lejos de los sondajes la forma no se conoce bien. En promedio por roca, el modelo apenas compite con copiar la muestra más cercana.",
    code: [["src/minetwin/geology/implicit.py", "Modelo implícito"], ["docs/adr/027-solidos-implicitos-vtk-propio.md", "Por qué este método"]],
  },
  kriging: {
    title: "la ley de cada cubo",
    steps: [
      "Primero se topan las leyes extremas: en el percentil 99 de cada tipo de roca registrado, o en el 99.5 en dos de ellos. Después se promedian las muestras en tramos iguales de 2 metros.",
      "Cada bloque de 10 × 10 × 5 metros promedia entre 4 y 24 tramos cercanos de su misma roca, a 200 metros o menos.",
      "Los pesos salen del variograma: minimizan la varianza del error y suman uno, para no sesgar. Es el kriging ordinario.",
    ],
    formula: <><msup><mi>Z</mi><mo>*</mo></msup><mo>=</mo>{sum(<mi>i</mi>)}<msub><mi>λ</mi><mi>i</mi></msub><msub><mi>z</mi><mi>i</mi></msub><mo>,</mo><mspace width="1em" />{sum(<mi>j</mi>)}<msub><mi>λ</mi><mi>j</mi></msub><msub><mi>C</mi><mrow><mi>i</mi><mi>j</mi></mrow></msub><mo>+</mo><mi>μ</mi><mo>=</mo><msub><mover><mi>C</mi><mo>¯</mo></mover><mrow><mi>i</mi><mi>V</mi></mrow></msub><mo>,</mo><mspace width="1em" />{sum(<mi>j</mi>)}<msub><mi>λ</mi><mi>j</mi></msub><mo>=</mo><mn>1</mn></>,
    where: "λ: peso de cada muestra. C: cuánto se parecen dos muestras según el variograma. C̄: lo mismo entre la muestra y el bloque.",
    check: "El código es propio y en las pruebas coincide con pykrige y gstools. Se valida sacando sondajes y plataformas completas.",
    limit: "En la brecha, donde está la mayor parte del oro, da 25 % más que el método de contraste (el vecino más cercano), y más de la mitad de esa diferencia sale de una zona rica. Queda por revisar. Además suaviza: la ley de un bloque aislado no debe leerse sola.",
    code: [["src/minetwin/geostats/kriging.py", "Kriging"], ["src/minetwin/drillholes/compositing.py", "Tramos de 2 m"], ["src/minetwin/geostats/capping.py", "Topes de ley"]],
  },
  simulacion: {
    title: "cuánto oro hay y con qué rango",
    steps: [
      "Las leyes se llevan a una escala normal (la campana de Gauss) y se simulan 100 yacimientos posibles, que respetan los datos y el variograma.",
      "En cada uno se suman las onzas de los bloques sobre la ley de corte que tienen un sondaje a 50 metros o menos.",
      "El valor central es la mediana de las 100 sumas. El rango va del percentil 10 al 90.",
    ],
    formula: <><mtext>onzas</mtext><mo>=</mo>{sum(<mrow><mi>b</mi><mo>:</mo><msub><mi>z</mi><mi>b</mi></msub><mo>≥</mo><msub><mi>z</mi><mi>c</mi></msub></mrow>)}<mfrac><mrow><msub><mi>V</mi><mi>b</mi></msub><msub><mi>ρ</mi><mi>b</mi></msub><msub><mi>z</mi><mi>b</mi></msub></mrow><mn>31.1035</mn></mfrac></>,
    where: "V: volumen del bloque (m³). ρ: densidad (t/m³). z: ley (g/t). z꜀: ley de corte.",
    check: "Se controla con otras 10 simulaciones, contra el promedio, el histograma y el variograma de los datos. En el skarn el promedio queda algo fuera de la tolerancia (0.11 contra 0.10).",
    limit: "El rango mide solo la variación de la ley. No incluye la densidad, la forma de las rocas ni el variograma, así que el real es más ancho.",
    code: [["src/minetwin/geostats/sgs.py", "Simulación secuencial"], ["src/minetwin/block_model/resources.py", "Recursos y categorías"]],
  },
  rajo: {
    title: "la excavación",
    steps: [
      "Cada bloque vale lo que deja en la planta menos lo que cuesta extraerlo.",
      "Para sacar uno hay que sacar antes los de encima, según la inclinación de las paredes.",
      "El rajo es el conjunto de mayor valor que respeta esa regla. Se resuelve de forma exacta con pseudoflujo, un algoritmo de redes: las ganancias de abajo pagan el estéril de arriba.",
      "Se repite con distintos precios del oro y salen rajos anidados, que ordenan las fases del plan.",
    ],
    formula: <><munder><mi>max</mi><mi>S</mi></munder>{sum(<mrow><mi>b</mi><mo>∈</mo><mi>S</mi></mrow>)}<msub><mi>v</mi><mi>b</mi></msub><mspace width="1em" /><mtext>con</mtext><mspace width=".5em" /><mi>b</mi><mo>∈</mo><mi>S</mi><mo>⇒</mo><mtext>los de encima</mtext><mo>∈</mo><mi>S</mi></>,
    where: "v: valor de cada bloque (USD). S: bloques que se sacan.",
    check: "El algoritmo es propio y las pruebas lo comparan con otra solución exacta en casos chicos.",
    limit: "No es un diseño de mina: faltan rampas, dilución y geotecnia. El terreno se interpoló desde la boca de los sondajes.",
    code: [["src/minetwin/economics/pit_optimization.py", "Pseudoflujo"], ["src/minetwin/economics/block_value.py", "Valor de un bloque"]],
  },
  van: {
    title: "la ganancia",
    steps: [
      "Se prueban miles de planes: tamaño del rajo, de 1 a 4 fases, orden y ley mínima que va a la planta.",
      "Para cada plan se arma el flujo de dinero de cada año: ventas, costos, inversión, royalty (el impuesto específico a la minería) y renta de Chile.",
      "Cada año se descuenta, porque el dinero de más adelante vale menos hoy. Se elige el plan con mayor suma.",
    ],
    formula: <><mtext>VAN</mtext><mo>=</mo>{sum(<mi>t</mi>)}<mfrac><mrow><msub><mtext>ventas</mtext><mi>t</mi></msub><mo>−</mo><msub><mtext>costos</mtext><mi>t</mi></msub><mo>−</mo><msub><mtext>inversión</mtext><mi>t</mi></msub><mo>−</mo><msub><mtext>impuestos</mtext><mi>t</mi></msub></mrow><msup><mrow><mo>(</mo><mn>1</mn><mo>+</mo><mi>r</mi><mo>)</mo></mrow><mi>t</mi></msup></mfrac></>,
    where: "r: tasa de descuento. t: año, contado desde el primer gasto. La TIR es la tasa que deja el VAN en cero.",
    check: "Las pruebas repiten los impuestos y el flujo a mano en casos chicos, y las partidas suman exactamente el VAN.",
    limit: "Un VAN negativo no siempre es perder dinero: es rendir menos que la tasa exigida. Es una búsqueda entre planes, no un óptimo demostrado, y no incluye financiamiento.",
    code: [["src/minetwin/economics/plan.py", "Búsqueda del plan"], ["src/minetwin/economics/taxes.py", "Royalty e impuestos"], ["docs/adr/038-impuestos-chilenos-y-costos-fijos.md", "Decisiones tributarias"]],
  },
  riesgo: {
    title: "los resultados posibles",
    steps: [
      "Se toma el plan elegido y se deja fijo.",
      "Se cruzan las 100 simulaciones de ley con 20 000 trayectorias del precio del oro.",
      "Para cada cruce se rehacen los impuestos y el VAN. El gráfico cuenta cuántos caen en cada tramo.",
    ],
    check: "Con las leyes de diseño y el precio base, el cálculo del riesgo devuelve el mismo VAN que el plan.",
    limit: "El plan no reacciona al precio, y faltan otras fuentes de duda: densidad, forma de las rocas, costos e inversión.",
    code: [["src/minetwin/economics/npv.py", "Precio y riesgo"]],
  },
  variograma: {
    title: "el elipsoide y los variogramas",
    steps: [
      "Las leyes se llevan a una escala normal, para que unos pocos valores altos no manden.",
      "Se toman todos los pares de muestras a 200 metros o menos y se agrupan por distancia y dirección.",
      "En cada grupo se promedia la diferencia al cuadrado: es γ, el eje vertical de los gráficos.",
      "Se prueban 12 direcciones. La mayor es la de menor γ promedio hasta 100 metros.",
      "A los puntos se ajusta un modelo esférico de dos estructuras, una curva que sube hasta que las muestras ya no se parecen. Sus alcances forman el elipsoide.",
    ],
    formula: <><mi>γ</mi><mo>(</mo><mi>𝐡</mi><mo>)</mo><mo>=</mo><mfrac><mn>1</mn><mrow><mn>2</mn><mi>N</mi><mo>(</mo><mi>𝐡</mi><mo>)</mo></mrow></mfrac>{sum(<mrow><mi>i</mi></mrow>)}<msup><mrow><mo>[</mo><mi>z</mi><mo>(</mo><msub><mi>𝐱</mi><mi>i</mi></msub><mo>)</mo><mo>−</mo><mi>z</mi><mo>(</mo><msub><mi>𝐱</mi><mi>i</mi></msub><mo>+</mo><mi>𝐡</mi><mo>)</mo><mo>]</mo></mrow><mn>2</mn></msup></>,
    where: "h: separación entre las dos muestras. N: pares con esa separación. z: ley en escala normal.",
    check: "El experimental coincide con scikit-gstat y el modelo con gstools, en las pruebas.",
    limit: "El elipsoide se ajusta siempre horizontal, y un alcance de más de 200 metros es extrapolación.",
    code: [["src/minetwin/geostats/variography.py", "Variogramas y ajuste"], ["src/minetwin/geostats/variography_views.py", "Direcciones y mapas"], ["docs/adr/039-variograma-de-la-ley-desde-normal-scores.md", "De la escala normal a la ley"]],
  },
  caso: {
    title: "el resultado cuando mueves un control",
    steps: [
      "La página manda al servidor solo lo que cambiaste.",
      "Se recalcula el valor de cada bloque y se busca de nuevo el mejor plan entre los mismos rajos anidados: casi 5 000 combinaciones.",
      "El flujo de cada plan corre compilado; el caso completo toma unas décimas de segundo y queda guardado por si se repite.",
      "El precio de equilibrio repite el caso con ocho precios y dos más cerca del cruce.",
    ],
    check: "Con los supuestos vigentes devuelve el mismo VAN que el pipeline.",
    limit: "No vuelve a optimizar los rajos ni a simular el riesgo. Con precios mucho más altos podría convenir un rajo mayor.",
    code: [["src/minetwin/serving/cases.py", "Cola de casos"], ["src/minetwin/economics/plan.py", "Búsqueda del plan"], ["docs/adr/044-frontend-next.md", "Por qué el cálculo sigue en Python"]],
  },
} satisfies Record<string, MethodInfo>;

export type MethodId = keyof typeof ALL;
export const METHODS: Record<MethodId, MethodInfo> = ALL;
