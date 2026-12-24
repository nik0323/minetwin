# ADR-039: El variograma de la ley se deduce del de sus normal scores
Fecha: 2026-12-24   Estado: aceptado

## Contexto
El kriging usaba un variograma ajustado al experimental de la ley con tope. En QDP y SK ese experimental
depende de unas pocas leyes extremas y el ajuste era malo (error 0.71 y 0.38 de la varianza). El
de sus normal scores ajusta bien (0.13). Además, los dos modelos de un dominio tenían alcances distintos.

## Decisión
- El modelo se ajusta solo en **normal scores**. El de la ley se deduce con el modelo bigaussiano:
  `γ(h) = Var(Z) − Σ φ_k² ρ(h)^k`, con 80 polinomios de Hermite de la anamorfosis empírica.
- **`ρ` se corrige por los empates.** Los normal scores desempatan al azar las leyes repetidas (75 % de los
  compósitos en QDP, 54 % en MB, 47 % en SK, 14 % en BX). Ese ruido no está en la ley: sin quitarlo, la
  pepita de QDP salía en 63 % en vez de 20 %.
- Conserva la dirección y los alcances; las mesetas salen de mínimos cuadrados no negativos. La meseta total
  es la varianza de los datos.
- Vale para el Au y el As, en todos los dominios. El IK sigue ajustando el variograma del indicador.
- La validación agrega un intervalo aproximado de OK / vecino más cercano por muestreo de plataformas y la
  ganancia del kriging frente a la media.
- CL y NR, sin compósitos suficientes, quedan sin ley y los rajos los tratan como estéril.

## Alternativas consideradas
- **Ajustar libremente las esféricas a la curva deducida:** acorta los alcances y deja 808 bloques de SK sin
  estimar. En teoría, la ley y sus normal scores dejan de correlacionarse a la misma distancia.
- **Bordes blandos con MB:** en QDP duplican el error de la validación cruzada (2.0 veces por sondaje) y en SK
  no cambian nada (0.98), aunque los contactos sean graduales.
- **Restringir a 30 m las leyes sobre el P98:** baja el error entre 1 y 7 % más y corrige el sesgo de QDP, pero
  en SK lo lleva de −13 a −23 % por plataforma. Agrega dos parámetros y la ley ya tiene tope.
- **Kriging simple en QDP y SK:** su error es menor que el del ordinario (14 % en QDP y 1 a 7 % en SK). Pero
  acerca los bloques a una media que no se conoce bien: en QDP va de 36 a 61 ppb y en SK de 204 a 395, según
  cómo se calcule. Es lo primero que conviene retomar si esos dominios llegan a importar.

## Consecuencias (positivas / negativas)
- (+) Menos error cuadrático lejos de los datos (sin el sondaje o la plataforma): SK 5 a 6 %, BX 2 a 3 %, QDP 1 a
  4 %, MB igual; As, 1 a 10 %. Cerca (sin un solo compósito) MB baja 6 % y los demás cambian 1 % o menos.
- (+) Un solo modelo por dominio, sin bloques OK negativos, y 2 292 bloques más estimados, que también se
  simulan. Con ellos y el As nuevo, el VAN del plan pasa de 300 a 287 MUSD (SGS) y de 654 a 594 (OK).
- (−) Supone un modelo bigaussiano, que conecta poco las leyes extremas.
- (−) El modelo queda algo más lejos del experimental de la ley (QDP 0.71 → 0.78, BX 0.18 → 0.21, MB 0.12 →
  0.15) y en BX y SK la varianza de kriging describe un poco peor el error.
- (−) No arregla QDP. Su media OK es 22 % menor que la del vecino más cercano, y el muestreo solo no lo explica;
  pero sin su sondaje el OK sobrestima los compósitos en más de 40 %. Los indicios se contradicen y no hay
  con qué corregirlo. Pesa poco: 0.6 MUSD de margen en el rajo.
- (−) En QDP y SK, sin el sondaje, el kriging ordinario no le gana a usar la media. Sin la plataforma no le gana
  en ningún dominio.
- (−) La SGS usa el modelo de normal scores con el ruido del desempate: puede quedarse corta en continuidad en
  QDP y MB. Es anterior a esta decisión y queda pendiente.
