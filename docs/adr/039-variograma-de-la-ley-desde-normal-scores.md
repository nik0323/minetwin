# ADR-039: El variograma de la ley se deduce del de sus normal scores
Fecha: 2026-12-24   Estado: aceptado

## Contexto
El kriging usaba un variograma ajustado al experimental de la ley con tope. En QDP y SK ese experimental
depende de unas pocas leyes extremas y el ajuste era malo (error 0.71 y 0.38 de la varianza). El
de sus normal scores ajusta bien (0.13). Además, los dos modelos de un dominio tenían alcances distintos.

## Decisión
- El modelo se ajusta solo en **normal scores**. El de la ley se deduce con el modelo bigaussiano:
  `γ(h) = Var(Z) − Σ φ_k² ρ(h)^k`, con 80 polinomios de Hermite de la anamorfosis empírica.
- Conserva la dirección y los alcances; las mesetas salen de mínimos cuadrados no negativos. La meseta total es la
  varianza de los datos. El error medio de esa aproximación es menor a 1 % de la varianza.
- Vale para el Au y el As, en todos los dominios. El IK sigue ajustando el variograma del indicador.
- La validación agrega el intervalo de OK / vecino más cercano por muestreo de plataformas y la ganancia
  del kriging frente a la media.
- CL y NR, sin compósitos suficientes, quedan sin ley y los rajos los tratan como estéril.

## Alternativas consideradas
- **Ajustar libremente las esféricas a la curva deducida:** acorta los alcances y deja 808 bloques de SK sin
  estimar. En teoría, la ley y sus normal scores dejan de correlacionarse a la misma distancia.
- **Bordes blandos con MB:** en QDP duplican el error de la validación cruzada (2.0 veces por sondaje) y en SK
  no cambian nada (0.98), aunque los contactos sean graduales.
- **Restringir a 30 m las leyes sobre el P98:** baja el error entre 1 y 7 % más. En QDP corrige el sesgo
  (de +34 a +6 % por sondaje), pero en SK lo lleva de −13 a −23 % por plataforma. Agrega dos parámetros y
  la ley ya tiene tope. Si QDP llegara a importar, es lo primero que conviene retomar.
- **Usar la media del dominio en QDP y SK:** su error es parecido o menor, pero borra las zonas de SK con
  ley. Se informa en la validación y no se aplica.

## Consecuencias (positivas / negativas)
- (+) Menos error cuadrático en la validación cruzada: QDP 4 a 7 %, SK 6 %, BX 2 a 3 %, MB igual; As, 1 a 12 %.
- (+) Un solo modelo por dominio, sin bloques OK negativos, y 2 292 bloques más estimados, que
  también se simulan. Con ellos y el As nuevo, el VAN del plan pasa de 300 a 287 MUSD (SGS) y de 654 a 591 (OK).
- (+) La varianza de kriging describe mejor el error en MB y QDP. En BX algo peor: 1.36 frente a 1.22.
- (−) Supone un modelo bigaussiano, que conecta poco las leyes extremas.
- (−) La pepita sube (QDP 20 → 63 %, SK 25 → 54 %, MB 26 → 45 %) y el OK suaviza más.
- (−) No arregla QDP ni SK: fuera de su sondaje, el kriging no le gana a la media. Es un límite de los datos.
