import type { ReactNode } from "react";
import { msg, type Msg, type T } from "./i18n.ts";

export const REPO = "https://github.com/nik0323/minetwin";

export interface MethodInfo {
  title: Msg;
  steps: Msg[];
  /** Contenido de un `<math>`. */
  formula?: ReactNode | ((t: T) => ReactNode);
  where?: Msg;
  check: Msg;
  limit: Msg;
  /** Archivo del repositorio y qué se encuentra ahí. */
  code: [string, Msg][];
}

const sum = (under: ReactNode) => <munder><mo>∑</mo>{under}</munder>;

/** Un método por resultado visible. Cada afirmación sale del código o de docs/methodology; al cambiar uno, cambiar el otro. */
const ALL = {
  traza: {
    title: msg("la posición de cada tramo"),
    steps: [
      msg("Cada sondaje trae la boca (coordenadas) y mediciones de rumbo e inclinación a distintas profundidades."),
      msg("Entre dos mediciones se supone que el sondaje sigue un arco de círculo: es el método de curvatura mínima."),
      msg("Con esa curva se ubica en el espacio cada tramo analizado."),
    ],
    formula: (t) => <><mi>Δ𝐱</mi><mo>=</mo><mfrac><mrow><mi>Δ</mi><mi>L</mi></mrow><mn>2</mn></mfrac><mo>(</mo><msub><mi>𝐭</mi><mn>1</mn></msub><mo>+</mo><msub><mi>𝐭</mi><mn>2</mn></msub><mo>)</mo><mfrac><mn>2</mn><mi>β</mi></mfrac><mi>tan</mi><mfrac><mi>β</mi><mn>2</mn></mfrac></>,
    where: msg("t₁ y t₂: dirección del sondaje en dos mediciones seguidas. β: ángulo entre ellas. ΔL: metros entre ambas."),
    check: msg("Es exacta para un arco de círculo, y las pruebas la comparan con un ejemplo publicado."),
    limit: msg("Si faltan mediciones, la curva real entre dos puntos no se conoce."),
    code: [["src/minetwin/drillholes/desurvey.py", msg("Curvatura mínima")], ["src/minetwin/silver/tables.py", msg("Limpieza de la base")]],
  },
  solidos: {
    title: msg("la forma de cada roca"),
    steps: [
      msg("En cada muestra se mide, a lo largo del sondaje, la distancia al contacto más cercano con otra roca: negativa adentro, positiva afuera."),
      msg("Esa distancia se interpola en todo el volumen con funciones de base radial, que unen puntos dispersos con una superficie suave."),
      msg("En cada punto gana la roca con menor distancia, y la superficie que las separa se extrae con marching cubes, un algoritmo que la arma con triángulos."),
    ],
    check: msg("Se esconden plataformas completas de sondajes y se predice su roca. Se compara con copiar la roca de la muestra más cercana."),
    limit: msg("Lejos de los sondajes la forma no se conoce bien. En promedio por roca, el modelo apenas compite con copiar la muestra más cercana."),
    code: [["src/minetwin/geology/implicit.py", msg("Modelo implícito")], ["docs/adr/027-solidos-implicitos-vtk-propio.md", msg("Por qué este método")]],
  },
  kriging: {
    title: msg("la ley de cada cubo"),
    steps: [
      msg("Primero se topan las leyes extremas: en el percentil 99 de cada tipo de roca registrado, o en el 99.5 en dos de ellos. Después se promedian las muestras en tramos iguales de 2 metros."),
      msg("Cada bloque de 10 × 10 × 5 metros promedia entre 4 y 24 tramos cercanos de su misma roca, a 200 metros o menos."),
      msg("Los pesos salen del variograma: minimizan la varianza del error y suman uno, para no sesgar. Es el kriging ordinario."),
    ],
    formula: <><msup><mi>Z</mi><mo>*</mo></msup><mo>=</mo>{sum(<mi>i</mi>)}<msub><mi>λ</mi><mi>i</mi></msub><msub><mi>z</mi><mi>i</mi></msub><mo>,</mo><mspace width="1em" />{sum(<mi>j</mi>)}<msub><mi>λ</mi><mi>j</mi></msub><msub><mi>C</mi><mrow><mi>i</mi><mi>j</mi></mrow></msub><mo>+</mo><mi>μ</mi><mo>=</mo><msub><mover><mi>C</mi><mo>¯</mo></mover><mrow><mi>i</mi><mi>V</mi></mrow></msub><mo>,</mo><mspace width="1em" />{sum(<mi>j</mi>)}<msub><mi>λ</mi><mi>j</mi></msub><mo>=</mo><mn>1</mn></>,
    where: msg("λ: peso de cada muestra. C: cuánto se parecen dos muestras según el variograma. C̄: lo mismo entre la muestra y el bloque."),
    check: msg("El código es propio y en las pruebas coincide con pykrige y gstools. Se valida sacando sondajes y plataformas completas."),
    limit: msg("En la brecha, donde está la mayor parte del oro, da 25 % más que el método de contraste (el vecino más cercano), y más de la mitad de esa diferencia sale de una zona rica. Queda por revisar. Además suaviza: la ley de un bloque aislado no debe leerse sola."),
    code: [["src/minetwin/geostats/kriging.py", msg("Kriging")], ["src/minetwin/drillholes/compositing.py", msg("Tramos de 2 m")], ["src/minetwin/geostats/capping.py", msg("Topes de ley")]],
  },
  simulacion: {
    title: msg("cuánto oro hay y con qué rango"),
    steps: [
      msg("Las leyes se llevan a una escala normal (la campana de Gauss) y se simulan 100 yacimientos posibles, que respetan los datos y el variograma."),
      msg("En cada uno se suman las onzas de los bloques sobre la ley de corte que están bajo el terreno y tienen un sondaje a 50 metros o menos."),
      msg("El valor central es la mediana de las 100 sumas. El rango va del percentil 10 al 90."),
    ],
    formula: (t) => <><mtext>{t("onzas")}</mtext><mo>=</mo>{sum(<mrow><mi>b</mi><mo>:</mo><msub><mi>z</mi><mi>b</mi></msub><mo>≥</mo><msub><mi>z</mi><mi>c</mi></msub></mrow>)}<mfrac><mrow><msub><mi>V</mi><mi>b</mi></msub><msub><mi>ρ</mi><mi>b</mi></msub><msub><mi>z</mi><mi>b</mi></msub></mrow><mn>31.1035</mn></mfrac></>,
    where: msg("V: volumen del bloque (m³). ρ: densidad (t/m³). z: ley (g/t). z꜀: ley de corte."),
    check: msg("Se controla con otras 10 simulaciones, contra el promedio, el histograma y el variograma de los datos. En el skarn el promedio queda algo fuera de la tolerancia (0.11 contra 0.10)."),
    limit: msg("El rango mide solo la variación de la ley. No incluye la densidad, la forma de las rocas ni el variograma, así que el real es más ancho."),
    code: [["src/minetwin/geostats/sgs.py", msg("Simulación secuencial")], ["src/minetwin/block_model/resources.py", msg("Recursos y categorías")]],
  },
  rajo: {
    title: msg("la excavación"),
    steps: [
      msg("Cada bloque vale lo que deja en la planta menos lo que cuesta extraerlo."),
      msg("Para sacar uno hay que sacar antes los de encima, según la inclinación de las paredes."),
      msg("El rajo es el conjunto de mayor valor que respeta esa regla. Se resuelve de forma exacta con pseudoflujo, un algoritmo de redes: las ganancias de abajo pagan el estéril de arriba."),
      msg("Se repite con distintos precios del oro y salen rajos anidados, que ordenan las fases del plan."),
    ],
    formula: (t) => <><munder><mi>{t("max")}</mi><mi>S</mi></munder>{sum(<mrow><mi>b</mi><mo>∈</mo><mi>S</mi></mrow>)}<msub><mi>v</mi><mi>b</mi></msub><mspace width="1em" /><mtext>{t("con")}</mtext><mspace width=".5em" /><mi>b</mi><mo>∈</mo><mi>S</mi><mo>⇒</mo><mtext>{t("los de encima")}</mtext><mo>∈</mo><mi>S</mi></>,
    where: msg("v: valor de cada bloque (USD). S: bloques que se sacan."),
    check: msg("El algoritmo es propio y las pruebas lo comparan con otra solución exacta en casos chicos."),
    limit: msg("No es un diseño de mina: faltan rampas, dilución y geotecnia. El terreno se interpoló desde la boca de los sondajes."),
    code: [["src/minetwin/economics/pit_optimization.py", msg("Pseudoflujo")], ["src/minetwin/economics/block_value.py", msg("Valor de un bloque")]],
  },
  van: {
    title: msg("la ganancia"),
    steps: [
      msg("Se prueban miles de planes: tamaño del rajo, de 1 a 4 fases, orden y ley mínima que va a la planta."),
      msg("Para cada plan se arma el flujo de dinero de cada año: ventas, costos, inversión, royalty (el impuesto específico a la minería) y renta de Chile."),
      msg("Cada año se descuenta, porque el dinero de más adelante vale menos hoy. Se elige el plan con mayor suma."),
    ],
    formula: (t) => <><mtext>{t("VAN")}</mtext><mo>=</mo>{sum(<mi>t</mi>)}<mfrac><mrow><msub><mtext>{t("ventas")}</mtext><mi>t</mi></msub><mo>−</mo><msub><mtext>{t("costos")}</mtext><mi>t</mi></msub><mo>−</mo><msub><mtext>{t("inversión")}</mtext><mi>t</mi></msub><mo>−</mo><msub><mtext>{t("impuestos")}</mtext><mi>t</mi></msub></mrow><msup><mrow><mo>(</mo><mn>1</mn><mo>+</mo><mi>r</mi><mo>)</mo></mrow><mi>t</mi></msup></mfrac></>,
    where: msg("r: tasa de descuento. t: año, contado desde el primer gasto. La TIR es la tasa que deja el VAN en cero."),
    check: msg("Las pruebas repiten los impuestos y el flujo a mano en casos chicos, y las partidas suman exactamente el VAN."),
    limit: msg("Un VAN negativo no siempre es perder dinero: es rendir menos que la tasa exigida. Es una búsqueda entre planes, no un óptimo demostrado, y no incluye financiamiento."),
    code: [["src/minetwin/economics/plan.py", msg("Búsqueda del plan")], ["src/minetwin/economics/taxes.py", msg("Royalty e impuestos")], ["docs/adr/038-impuestos-chilenos-y-costos-fijos.md", msg("Decisiones tributarias")]],
  },
  riesgo: {
    title: msg("los resultados posibles"),
    steps: [
      msg("Se toma el plan elegido y se deja fijo."),
      msg("Se cruzan las 100 simulaciones de ley con 20 000 trayectorias del precio del oro."),
      msg("Para cada cruce se rehacen los impuestos y el VAN. El gráfico cuenta cuántos caen en cada tramo."),
    ],
    check: msg("Con las leyes de diseño y el precio base, el cálculo del riesgo devuelve el mismo VAN que el plan."),
    limit: msg("El plan no reacciona al precio, y faltan otras fuentes de duda: densidad, forma de las rocas, costos e inversión."),
    code: [["src/minetwin/economics/npv.py", msg("Precio y riesgo")]],
  },
  variograma: {
    title: msg("el elipsoide y los variogramas"),
    steps: [
      msg("Las leyes se llevan a una escala normal, para que unos pocos valores altos no manden."),
      msg("Se toman todos los pares de muestras a 200 metros o menos y se agrupan por distancia y dirección."),
      msg("En cada grupo se promedia la diferencia al cuadrado: es γ, el eje vertical de los gráficos."),
      msg("Se prueban 12 direcciones. La mayor es la de menor γ promedio hasta 100 metros."),
      msg("A los puntos se ajusta un modelo esférico de dos estructuras, una curva que sube hasta que las muestras ya no se parecen. Sus alcances forman el elipsoide."),
    ],
    formula: <><mi>γ</mi><mo>(</mo><mi>𝐡</mi><mo>)</mo><mo>=</mo><mfrac><mn>1</mn><mrow><mn>2</mn><mi>N</mi><mo>(</mo><mi>𝐡</mi><mo>)</mo></mrow></mfrac>{sum(<mrow><mi>i</mi></mrow>)}<msup><mrow><mo>[</mo><mi>z</mi><mo>(</mo><msub><mi>𝐱</mi><mi>i</mi></msub><mo>)</mo><mo>−</mo><mi>z</mi><mo>(</mo><msub><mi>𝐱</mi><mi>i</mi></msub><mo>+</mo><mi>𝐡</mi><mo>)</mo><mo>]</mo></mrow><mn>2</mn></msup></>,
    where: msg("h: separación entre las dos muestras. N: pares con esa separación. z: ley en escala normal."),
    check: msg("El experimental coincide con scikit-gstat y el modelo con gstools, en las pruebas."),
    limit: msg("El elipsoide se ajusta siempre horizontal, y un alcance de más de 200 metros es extrapolación."),
    code: [["src/minetwin/geostats/variography.py", msg("Variogramas y ajuste")], ["src/minetwin/geostats/variography_views.py", msg("Direcciones y mapas")], ["docs/adr/039-variograma-de-la-ley-desde-normal-scores.md", msg("De la escala normal a la ley")]],
  },
  caso: {
    title: msg("el resultado cuando mueves un control"),
    steps: [
      msg("La página manda al servidor solo lo que cambiaste."),
      msg("Se recalcula el valor de cada bloque y se busca de nuevo el mejor plan entre los mismos rajos anidados: casi 5 000 combinaciones."),
      msg("El flujo de cada plan corre compilado; el caso completo toma unas décimas de segundo y queda guardado por si se repite."),
      msg("El precio de equilibrio repite el caso con ocho precios y dos más cerca del cruce."),
    ],
    check: msg("Con los supuestos vigentes devuelve el mismo VAN que el pipeline."),
    limit: msg("No vuelve a optimizar los rajos ni a simular el riesgo. Con precios mucho más altos podría convenir un rajo mayor."),
    code: [["src/minetwin/serving/cases.py", msg("Cola de casos")], ["src/minetwin/economics/plan.py", msg("Búsqueda del plan")], ["docs/adr/044-frontend-next.md", msg("Por qué el cálculo sigue en Python")]],
  },
  ml: {
    title: msg("la predicción del oro"),
    steps: [
      msg("Cada tramo de 2 metros aporta su plata, arsénico, cobre, zinc y tipo de roca. No se usa la posición."),
      msg("Un modelo de árboles (LightGBM) aprende a predecir el logaritmo de la ley, con las leyes extremas topadas."),
      msg("Se esconden bloques completos de terreno, se entrena con el resto y se predice lo escondido. Se repite con cinco repartos distintos."),
      msg("El rango sale de modelos que predicen los percentiles 10 y 90, corregidos con sus propios errores."),
    ],
    formula: <><msup><mi>R</mi><mn>2</mn></msup><mo>=</mo><mn>1</mn><mo>−</mo><mfrac><mrow>{sum(<mi>i</mi>)}<msup><mrow><mo>(</mo><msub><mi>z</mi><mi>i</mi></msub><mo>−</mo><msub><mover><mi>z</mi><mo>^</mo></mover><mi>i</mi></msub><mo>)</mo></mrow><mn>2</mn></msup></mrow><mrow>{sum(<mi>i</mi>)}<msup><mrow><mo>(</mo><msub><mi>z</mi><mi>i</mi></msub><mo>−</mo><mover><mi>z</mi><mo>¯</mo></mover><mo>)</mo></mrow><mn>2</mn></msup></mrow></mfrac></>,
    where: msg("z: ley ensayada. ẑ: ley predicha. z̄: promedio. 1 es perfecto; 0, igual que decir siempre el promedio."),
    check: msg("Se compara con el kriging y con el promedio en los mismos tramos y los mismos grupos."),
    limit: msg("Sirve para completar un ensayo de oro que falta o dudar de uno, no para llenar zonas sin muestras. Lejos de los datos subestima el oro."),
    code: [["src/minetwin/ml/grade.py", msg("Modelo de ley")], ["src/minetwin/ml/spatial_cv.py", msg("Qué se esconde")], ["docs/adr/032-casos-ml-validacion.md", msg("Decisión")]],
  },
  roca: {
    title: msg("el tipo de roca deducido"),
    steps: [
      msg("Un modelo de árboles aprende a reconocer el tipo de roca desde el oro, la plata, el arsénico, el cobre y el zinc."),
      msg("Se prueba escondiendo bloques completos, igual que la ley."),
      msg("Un tramo se marca si en 10 metros o más el modelo da menos de 10 % a la roca anotada y más de 70 % a otra."),
    ],
    check: msg("Se informa el promedio por roca, porque el mármol es cerca de dos tercios de las muestras y acertarlo siempre inflaría el resultado."),
    limit: msg("Un tramo marcado no prueba un error: dice dónde mirar primero."),
    code: [["src/minetwin/ml/domains.py", msg("Modelo de roca")]],
  },
  raros: {
    title: msg("los ensayos raros"),
    steps: [
      msg("Cada muestra se compara con las cuatro más cercanas de su sondaje."),
      msg("Se combinan dos métodos: la mayor diferencia en un elemento, e Isolation Forest, que mide cuán fácil es aislar una muestra del resto."),
      msg("Se alteró a propósito el 1 % de las muestras, con cinco tipos de error, para medir cuántos se encuentran."),
    ],
    check: msg("Se conoce la respuesta, porque los errores los metió la prueba. Se promedian cinco sorteos."),
    limit: msg("Detecta bien un cambio de unidad y mal una coma corrida, que se pierde en la variación natural."),
    code: [["src/minetwin/ml/anomalies.py", msg("Detección")]],
  },
  planta: {
    title: msg("la sílice anticipada"),
    steps: [
      msg("Los sensores y ensayos se llevan a una tabla por hora. Se apartan las horas con el laboratorio detenido."),
      msg("Un modelo lineal usa los ensayos que ya habrían llegado en ese momento."),
      msg("Se entrena siempre con el pasado y se predice el futuro: el primer 40 % de las horas, y después seis tramos, con un día libre entre medio."),
    ],
    check: msg("Se compara con repetir el último ensayo y con decir el promedio. También se midieron las trampas, para mostrar cuánto inflan."),
    limit: msg("La fuente no dice cuánto demora el laboratorio: se supone una hora. El rango falla más cuando la sílice es alta, que es cuando más importa."),
    code: [["src/minetwin/plant/soft_sensor.py", msg("Sensor virtual")], ["docs/adr/041-sensor-virtual-de-planta.md", msg("Decisión")]],
  },
  molienda: {
    title: msg("el efecto de la molienda"),
    steps: [
      msg("Se usan las horas con la planta en marcha y mediciones posibles."),
      msg("A cada hora se le resta el promedio de su semana. Así no se mezclan épocas en que la planta trabajaba distinto."),
      msg("Se ajusta la recuperación según el tamaño, manteniendo iguales la ley, el tonelaje y los sólidos."),
      msg("El intervalo repite el ajuste 2 000 veces sorteando semanas completas, porque las horas vecinas se parecen."),
      msg("La energía sale de la ley de Bond. A potencia fija, si cada tonelada pide más energía, pasan menos toneladas."),
    ],
    formula: () => <><mi>E</mi><mo>=</mo><mn>10</mn><msub><mi>W</mi><mi>i</mi></msub><mrow><mo>(</mo><mfrac><mn>1</mn><msqrt><mi>P</mi></msqrt></mfrac><mo>−</mo><mfrac><mn>1</mn><msqrt><mi>F</mi></msqrt></mfrac><mo>)</mo></mrow></>,
    where: msg("E: energía (kWh/t). Wi: índice de trabajo del mineral. F y P: tamaño a la entrada y a la salida del molino (µm)."),
    check: msg("En una planta inventada, con una respuesta conocida y una mejora en el tiempo que engaña, el método encuentra la respuesta y la lectura directa falla."),
    limit: msg("Es una sola planta y la fuente no dice las unidades: se supone µm. Bajo unos 70 µm, Bond se queda corto, así que moler fino cuesta algo más que lo indicado."),
    code: [["src/minetwin/grinding/effect.py", msg("Comparación por semana")], ["src/minetwin/grinding/bond.py", msg("Energía de molienda")], ["docs/adr/053-molienda-efectos-fijos.md", msg("Decisión")]],
  },
  contactos: {
    title: msg("los contactos entre rocas"),
    steps: [
      msg("En cada sondaje se busca dónde termina una roca y empieza otra."),
      msg("Se promedia la ley a cada lado, según la distancia al borde, hasta 20 metros."),
      msg("Se mide cuántas veces más rica es una roca que la otra, lejos del borde y a menos de 4 metros de él. Con menos de 1.5 veces no hay contraste."),
      msg("Si cerca se conserva el 70 % o más de ese contraste, en escala logarítmica, la ley salta. Si no, cambia de a poco."),
    ],
    check: msg("Solo se clasifican pares con 10 contactos y 20 metros de datos o más."),
    limit: msg("Los límites de 4 metros, 1.5 veces y 70 % son criterios elegidos para este ejercicio, sin una fuente."),
    code: [["src/minetwin/geology/contacts.py", msg("Contactos")], ["configs/domains.yaml", msg("Criterios")]],
  },
  validacion: {
    title: msg("la comprobación del modelo"),
    steps: [
      msg("Promedio: la media del kriging se compara con la del vecino más cercano en los mismos bloques. El rango sale de repetir la comparación con la mitad de las plataformas, elegidas al azar."),
      msg("Predicción: se esconde un sondaje, o todos los de su plataforma, y se estima cada muestra escondida."),
      msg("Franjas: se compara la ley media del modelo y de las muestras a lo largo de cada eje."),
    ],
    formula: (t) => <><mtext>{t("ganancia")}</mtext><mo>=</mo><mn>1</mn><mo>−</mo><mfrac><mrow>{sum(<mi>i</mi>)}<msup><mrow><mo>(</mo><msub><mi>z</mi><mi>i</mi></msub><mo>−</mo><msubsup><mi>z</mi><mi>i</mi><mo>*</mo></msubsup><mo>)</mo></mrow><mn>2</mn></msup></mrow><mrow>{sum(<mi>i</mi>)}<msup><mrow><mo>(</mo><msub><mi>z</mi><mi>i</mi></msub><mo>−</mo><mi>m</mi><mo>)</mo></mrow><mn>2</mn></msup></mrow></mfrac></>,
    where: msg("z: ley real de la muestra escondida. z*: ley estimada. m: promedio de las demás muestras de esa roca."),
    check: msg("Al esconder un sondaje, otros de su plataforma pueden pasar muy cerca y ayudar. Por eso se repite escondiendo la plataforma completa."),
    limit: msg("El variograma y los topes se ajustaron con todos los datos, así que el error real es algo mayor."),
    code: [["src/minetwin/geostats/validation_io.py", msg("Validación")], ["src/minetwin/geostats/sgs_validation_io.py", msg("Control de la simulación")]],
  },
  arsenico: {
    title: msg("la recuperación"),
    steps: [
      msg("El arsénico de cada bloque se estima igual que el oro, con kriging."),
      msg("La recuperación parte en 92 % y baja 10 puntos cada vez que el arsénico se multiplica por diez, sobre 100 ppm."),
      msg("Las onzas recuperables son las del bloque por su recuperación."),
    ],
    formula: (t) => <><mi>R</mi><mo>=</mo><mn>0.92</mn><mo>−</mo><mn>0.10</mn><mspace width=".3em" /><msub><mi>log</mi><mn>10</mn></msub><mfrac><mtext>{t("As")}</mtext><mn>100</mn></mfrac><mo>,</mo><mspace width="1em" /><mn>0.60</mn><mo>≤</mo><mi>R</mi><mo>≤</mo><mn>0.92</mn></>,
    where: msg("R: parte del oro que se recupera. As: arsénico del bloque, en ppm."),
    check: msg("Se repitió el cálculo con otras cuatro pendientes, para ver cuánto pesa el supuesto."),
    limit: msg("No hay ensayos metalúrgicos. El máximo viene de la literatura; la pendiente no tiene fuente."),
    code: [["src/minetwin/geomet/recovery.py", msg("Recuperación")], ["configs/geomet.yaml", msg("Supuestos")]],
  },
  precio: {
    title: msg("el precio del oro"),
    steps: [
      msg("Se descarga la serie mensual del Banco Mundial y se guarda con su huella, para saber si cambia."),
      msg("Se compara mes a mes con la de Cochilco."),
      msg("El precio base es el promedio de los últimos cinco años, redondeado."),
      msg("Para el riesgo se simulan 20 000 trayectorias con la volatilidad de los últimos 20 años, alrededor de ese precio."),
    ],
    check: msg("Las dos publicaciones casi no difieren. Como ambas recogen el mercado de Londres, eso descarta errores de copia, no confirma el precio por otra vía."),
    limit: msg("Son dólares de cada época, sin corregir la inflación. El pasado no dice cuánto valdrá el oro."),
    code: [["src/minetwin/economics/prices.py", msg("Serie de precios")], ["src/minetwin/economics/npv.py", msg("Trayectorias")]],
  },
} satisfies Record<string, MethodInfo>;

export type MethodId = keyof typeof ALL;
export const METHODS: Record<MethodId, MethodInfo> = ALL;
