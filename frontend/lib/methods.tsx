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
  ml: {
    title: "la predicción del oro",
    steps: [
      "Cada tramo de 2 metros aporta su plata, arsénico, cobre, zinc y tipo de roca. No se usa la posición.",
      "Un modelo de árboles (LightGBM) aprende a predecir el logaritmo de la ley, con las leyes extremas topadas.",
      "Se esconden bloques completos de terreno, se entrena con el resto y se predice lo escondido. Se repite con cinco repartos distintos.",
      "El rango sale de modelos que predicen los percentiles 10 y 90, corregidos con sus propios errores.",
    ],
    formula: <><msup><mi>R</mi><mn>2</mn></msup><mo>=</mo><mn>1</mn><mo>−</mo><mfrac><mrow>{sum(<mi>i</mi>)}<msup><mrow><mo>(</mo><msub><mi>z</mi><mi>i</mi></msub><mo>−</mo><msub><mover><mi>z</mi><mo>^</mo></mover><mi>i</mi></msub><mo>)</mo></mrow><mn>2</mn></msup></mrow><mrow>{sum(<mi>i</mi>)}<msup><mrow><mo>(</mo><msub><mi>z</mi><mi>i</mi></msub><mo>−</mo><mover><mi>z</mi><mo>¯</mo></mover><mo>)</mo></mrow><mn>2</mn></msup></mrow></mfrac></>,
    where: "z: ley ensayada. ẑ: ley predicha. z̄: promedio. 1 es perfecto; 0, igual que decir siempre el promedio.",
    check: "Se compara con el kriging y con el promedio en los mismos tramos y los mismos grupos.",
    limit: "Sirve para completar un ensayo de oro que falta o dudar de uno, no para llenar zonas sin muestras. Lejos de los datos subestima el oro.",
    code: [["src/minetwin/ml/grade.py", "Modelo de ley"], ["src/minetwin/ml/spatial_cv.py", "Qué se esconde"], ["docs/adr/032-casos-ml-validacion.md", "Decisión"]],
  },
  roca: {
    title: "el tipo de roca deducido",
    steps: [
      "Un modelo de árboles aprende a reconocer el tipo de roca desde el oro, la plata, el arsénico, el cobre y el zinc.",
      "Se prueba escondiendo bloques completos, igual que la ley.",
      "Un tramo se marca si en 10 metros o más el modelo da menos de 10 % a la roca anotada y más de 70 % a otra.",
    ],
    check: "Se informa el promedio por roca, porque el mármol es cerca de dos tercios de las muestras y acertarlo siempre inflaría el resultado.",
    limit: "Un tramo marcado no prueba un error: dice dónde mirar primero.",
    code: [["src/minetwin/ml/domains.py", "Modelo de roca"]],
  },
  raros: {
    title: "los ensayos raros",
    steps: [
      "Cada muestra se compara con las cuatro más cercanas de su sondaje.",
      "Se combinan dos métodos: la mayor diferencia en un elemento, e Isolation Forest, que mide cuán fácil es aislar una muestra del resto.",
      "Se alteró a propósito el 1 % de las muestras, con cinco tipos de error, para medir cuántos se encuentran.",
    ],
    check: "Se conoce la respuesta, porque los errores los metió la prueba. Se promedian cinco sorteos.",
    limit: "Detecta bien un cambio de unidad y mal una coma corrida, que se pierde en la variación natural.",
    code: [["src/minetwin/ml/anomalies.py", "Detección"]],
  },
  planta: {
    title: "la sílice anticipada",
    steps: [
      "Los sensores y ensayos se llevan a una tabla por hora. Se apartan las horas con el laboratorio detenido.",
      "Un modelo lineal usa los ensayos que ya habrían llegado en ese momento.",
      "Se entrena siempre con el pasado y se predice el futuro: el primer 40 % de las horas, y después seis tramos, con un día libre entre medio.",
    ],
    check: "Se compara con repetir el último ensayo y con decir el promedio. También se midieron las trampas, para mostrar cuánto inflan.",
    limit: "La fuente no dice cuánto demora el laboratorio: se supone una hora. El rango falla más cuando la sílice es alta, que es cuando más importa.",
    code: [["src/minetwin/plant/soft_sensor.py", "Sensor virtual"], ["docs/adr/041-sensor-virtual-de-planta.md", "Decisión"]],
  },
  contactos: {
    title: "los contactos entre rocas",
    steps: [
      "En cada sondaje se busca dónde termina una roca y empieza otra.",
      "Se promedia la ley a cada lado, según la distancia al borde, hasta 20 metros.",
      "Se mide cuántas veces más rica es una roca que la otra, lejos del borde y a menos de 4 metros de él. Con menos de 1.5 veces no hay contraste.",
      "Si cerca se conserva el 70 % o más de ese contraste, en escala logarítmica, la ley salta. Si no, cambia de a poco.",
    ],
    check: "Solo se clasifican pares con 10 contactos y 20 metros de datos o más.",
    limit: "Los límites de 4 metros, 1.5 veces y 70 % son criterios elegidos para este ejercicio, sin una fuente.",
    code: [["src/minetwin/geology/contacts.py", "Contactos"], ["configs/domains.yaml", "Criterios"]],
  },
  validacion: {
    title: "la comprobación del modelo",
    steps: [
      "Promedio: la media del kriging se compara con la del vecino más cercano en los mismos bloques. El rango sale de repetir la comparación con la mitad de las plataformas, elegidas al azar.",
      "Predicción: se esconde un sondaje, o todos los de su plataforma, y se estima cada muestra escondida.",
      "Franjas: se compara la ley media del modelo y de las muestras a lo largo de cada eje.",
    ],
    formula: <><mtext>ganancia</mtext><mo>=</mo><mn>1</mn><mo>−</mo><mfrac><mrow>{sum(<mi>i</mi>)}<msup><mrow><mo>(</mo><msub><mi>z</mi><mi>i</mi></msub><mo>−</mo><msubsup><mi>z</mi><mi>i</mi><mo>*</mo></msubsup><mo>)</mo></mrow><mn>2</mn></msup></mrow><mrow>{sum(<mi>i</mi>)}<msup><mrow><mo>(</mo><msub><mi>z</mi><mi>i</mi></msub><mo>−</mo><mi>m</mi><mo>)</mo></mrow><mn>2</mn></msup></mrow></mfrac></>,
    where: "z: ley real de la muestra escondida. z*: ley estimada. m: promedio de las demás muestras de esa roca.",
    check: "Al esconder un sondaje, otros de su plataforma pueden pasar muy cerca y ayudar. Por eso se repite escondiendo la plataforma completa.",
    limit: "El variograma y los topes se ajustaron con todos los datos, así que el error real es algo mayor.",
    code: [["src/minetwin/geostats/validation_io.py", "Validación"], ["src/minetwin/geostats/sgs_validation_io.py", "Control de la simulación"]],
  },
  arsenico: {
    title: "la recuperación",
    steps: [
      "El arsénico de cada bloque se estima igual que el oro, con kriging.",
      "La recuperación parte en 92 % y baja 10 puntos cada vez que el arsénico se multiplica por diez, sobre 100 ppm.",
      "Las onzas recuperables son las del bloque por su recuperación.",
    ],
    formula: <><mi>R</mi><mo>=</mo><mn>0.92</mn><mo>−</mo><mn>0.10</mn><mspace width=".3em" /><msub><mi>log</mi><mn>10</mn></msub><mfrac><mtext>As</mtext><mn>100</mn></mfrac><mo>,</mo><mspace width="1em" /><mn>0.60</mn><mo>≤</mo><mi>R</mi><mo>≤</mo><mn>0.92</mn></>,
    where: "R: parte del oro que se recupera. As: arsénico del bloque, en ppm.",
    check: "Se repitió el cálculo con otras cuatro pendientes, para ver cuánto pesa el supuesto.",
    limit: "No hay ensayos metalúrgicos. El máximo viene de la literatura; la pendiente no tiene fuente.",
    code: [["src/minetwin/geomet/recovery.py", "Recuperación"], ["configs/geomet.yaml", "Supuestos"]],
  },
  precio: {
    title: "el precio del oro",
    steps: [
      "Se descarga la serie mensual del Banco Mundial y se guarda con su huella, para saber si cambia.",
      "Se compara mes a mes con la de Cochilco.",
      "El precio base es el promedio de los últimos cinco años, redondeado.",
      "Para el riesgo se simulan 20 000 trayectorias con la volatilidad de los últimos 20 años, alrededor de ese precio.",
    ],
    check: "Las dos publicaciones casi no difieren. Como ambas recogen el mercado de Londres, eso descarta errores de copia, no confirma el precio por otra vía.",
    limit: "Son dólares de cada época, sin corregir la inflación. El pasado no dice cuánto valdrá el oro.",
    code: [["src/minetwin/economics/prices.py", "Serie de precios"], ["src/minetwin/economics/npv.py", "Trayectorias"]],
  },
} satisfies Record<string, MethodInfo>;

export type MethodId = keyof typeof ALL;
export const METHODS: Record<MethodId, MethodInfo> = ALL;
