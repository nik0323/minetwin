# ADR-053: La molienda se estudia con efectos fijos por semana sobre una planta de oro real
Fecha: 2027-01-01   Estado: aceptado

## Contexto
El módulo de planta (ADR-041) cubre la flotación, pero no la molienda. El dataset de hierro no trae tamaño de partícula ni
tonelaje. Hay un registro público de una planta de oro que sí los trae, junto con la recuperación, pero no declara licencia. En sus
datos en bruto, moler más grueso se asocia a recuperar más, al revés de lo que se espera por liberación.

## Decisión
1. **Módulo aparte, `minetwin.grinding`.** Es otra planta y otro registro. El reporte y la página lo dicen.
2. **Efectos fijos por semana**, con ley, tonelaje y sólidos como controles: cada hora se compara con las de su semana. El intervalo sortea semanas.
3. **Se publica también la lectura en bruto**, para mostrar que engaña.
4. **Ley de Bond** para pasar de tamaño a energía y a tonelaje. La conclusión se separa según si el molino está a plena potencia.
5. **Datos sin redistribuir.** Se descargan con SHA-256 a `data/external/` desde una copia fijada a un commit; solo salen resultados agregados.

## Alternativas consideradas
- **LightGBM con SHAP:** predice bien y explica mal. Habría atribuido al tamaño la mejora de la planta en el tiempo.
- **Datos sintéticos de molienda:** sin riesgo de licencia, pero la respuesta sería la que uno puso.
- **Modelo de Morrell (SMC):** mejor bajo 70 µm, pero pide ensayos de dureza que no hay.
- **Simular el circuito completo:** fuera de alcance sin datos del molino.

## Consecuencias (positivas / negativas)
- (+) Un caso real y completo de por qué una correlación de planta no es una recomendación.
- (+) La decisión queda en términos de la operación: oro por hora y energía.
- (−) Son datos observados: el efecto (+0.19 puntos) está al límite de lo distinguible, y confirmarlo pide una prueba en planta.
- (−) La copia de los datos depende de un repositorio de terceros. Si desaparece, hay que buscar otra con el mismo contenido.
- (−) Bond subestima la energía en molienda fina, y los valores de Wi, F80 y energía son supuestos.
