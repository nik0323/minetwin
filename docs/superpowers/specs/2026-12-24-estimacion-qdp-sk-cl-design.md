# Revisión de la estimación de QDP, SK y CL (tarea 4.5)

## Problema
La 4.3 dejó pendientes: el OK de QDP y SK queda bajo el vecino más cercano (−18 % y −10 %), su
variograma de la ley ajusta mal (error 0.71 y 0.38) y CL no se estima. Se pidió revisar el variograma,
los bordes blandos y las leyes extremas.

## Diagnóstico (validación cruzada por sondaje y por plataforma, mismos compósitos)
| Prueba | QDP | SK | BX | MB |
|---|---|---|---|---|
| Variograma deducido de normal scores: MSE frente al actual | 0.99 / 0.96 | 0.95 / 0.94 | 0.98 / 0.97 | — / 1.00 |
| Además, leyes sobre P98 solo a 30 m | 0.89 / 0.89 | 0.92 / 0.93 | 0.96 / 0.96 | — / 0.97 |
| Usar la media de los demás datos | 0.89 / 0.85 | 0.85 / 0.94 | 1.14 / 0.97 | — / 0.90 |
| Borde blando con MB: MSE frente al borde duro | 2.04 / 1.32 | 0.98 / 0.97 | | |

- El variograma de la ley con tope se ajustaba a un experimental dominado por pocas leyes extremas. El de
  normal scores ajusta bien (0.13).
- La diferencia entre OK y vecino más cercano no es concluyente en SK. En QDP el muestreo solo no la explica
  (P5–P95 de −38 a −6 %), pero la validación cruzada dice lo contrario: el OK sobrestima.
- En QDP y SK el kriging ordinario no le gana a la media sin el sondaje. Se informa.
- Peso en el proyecto: QDP aporta 0.6 MUSD de margen y SK 115 de unos 4 170 en el rajo SGS.

## Decisión
1. **Variograma de la ley = el de normal scores llevado a leyes** (modelo bigaussiano, polinomios de
   Hermite de la anamorfosis empírica): `γ(h) = Var(Z) − Σ φ_k² ρ(h)^k`. `ρ` descuenta el
   ruido de desempatar al azar las leyes repetidas (75 % en QDP). Conserva dirección y alcances, y reparte las mesetas por mínimos cuadrados no negativos. Vale para todos los dominios y para el As.
2. **La validación mide dos cosas más:** el intervalo P5–P95 aproximado de OK / NN por muestreo de
   plataformas (la mitad en cada sorteo, reflejado y en logaritmo; tiende a ser ancho) y la ganancia
   frente a la media, `1 − MSE / MSE de la media`.
3. **CL y NR quedan sin ley y se tratan como estéril**, dicho en el reporte. CL tiene 63 compósitos de 5
   sondajes, con media desagrupada de 20 ppb.

## No se adopta
- **Kriging simple en QDP y SK:** menos error, pero depende de una media que no se conoce bien (ADR-039).
- **Bordes blandos:** en QDP duplican el error y en SK no cambian nada.
- **Restringir leyes extremas en la búsqueda:** baja el MSE entre 1 y 7 % más. En QDP corrige el
  sesgo (de +34 a +6 % por sondaje), pero en SK lo lleva de −13 a −23 % por plataforma. Agrega dos
  parámetros, la ley ya tiene tope y el dominio que gana, QDP, casi no aporta margen.
- **Ajustar libremente las esféricas al variograma deducido:** acorta los alcances y deja 808 bloques de SK
  sin estimar.

## Correcciones de la revisión independiente
La primera versión heredaba la pepita del desempate (QDP 63 %), presentaba el intervalo sin reflejar, llamaba
"no predecible" a la ley de dominios enteros y explicaba al revés el sesgo condicional en la web. La fila del límite
a leyes extremas de la tabla se midió con esa versión.

## Alcance
Cambia el OK y el As. Los modelos de la SGS y del IK son los mismos, pero ambos trabajan sobre los bloques
que alcanza el OK: con los alcances de normal scores entran 2 292 bloques más (BX 853, QDP 1 230, SK 209).
En los bloques comunes el IK es idéntico y las medias de la SGS por dominio cambian menos de 0.2 %, porque
cambia su orden aleatorio.
