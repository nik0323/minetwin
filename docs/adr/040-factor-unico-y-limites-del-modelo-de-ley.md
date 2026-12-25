# ADR-040: Factor único y límites del modelo de ley
Fecha: 2026-12-24   Estado: aceptado

## Contexto
La 7.1 validó la ley de Au con bloques vecinos de 200 m: la mitad de la prueba tenía un dato a menos de 77 m. El
modelo subestimaba la media 7 % y el reporte aconsejaba corregirla por dominio, sin haberlo probado. Parte
de ese sesgo es del modelo: el objetivo gamma con enlace logarítmico subestima 4 a 5 % incluso los datos con que
se entrena.

## Decisión
- **La predicción se multiplica por un factor único**, la suma ensayada sobre la predicha en el entrenamiento
  (≈ 1.05). Se calcula en cada grupo de validación y en el modelo final, sin mirar la prueba. El sesgo pasa de −7
  a −2 % y el error cuadrático no cambia (× 0.998).
- **No se corrige por dominio.** `ml_grade_bias` publica el sesgo con un intervalo que sortea bloques, contra el Au
  con tope y sin tope, y lo que haría esa corrección.
- **La cifra oficial sigue siendo la de bloques vecinos.** El uso previsto es completar Au en muestras de
  sondajes rodeados de otros, y así se comparan las versiones del registro.
- **Se publica además con franjas de 50, 100 y 200 m** sin datos alrededor de la prueba (`ml_grade_buffer`). Sale
  todo sondaje con alguna muestra dentro. Un control quita la misma cantidad de datos por bloques enteros al
  azar. Los 3 bloques con más metal se miden aparte.
- El rango P10–P90 no se amplía: se informa cuánto cubre con cada franja.
- La franja reemplaza al grupo `LEJOS` (compósitos a más de 200 m). Eran otros compósitos, de baja ley, y el modelo
  los sobrestima incluso con datos al lado (+16 %).

## Alternativas consideradas
- **Multiplicar cada dominio por ensayado / predicho en los otros grupos:** sube el error cuadrático 6 %.
  Con la desviación gamma, la pérdida del modelo, queda neutro.
- **Un factor único medido en los otros grupos:** sube el error cuadrático 3 %; el del entrenamiento no.
- **Objetivo Poisson:** conserva la media y deja un sesgo parecido (−1.5 %), con un error 2 % mayor que no se
  distingue del azar. El factor cambia menos el modelo.
- **Control por sondajes al azar:** conserva todas las zonas y exagera el efecto de la distancia (R² 0.57 en vez
  de 0.51).
- **Hacer oficial la franja de 200 m:** describe otro uso (zonas sin perforar), donde estima el kriging.

## Consecuencias (positivas / negativas)
- (+) Se sabe hasta dónde sirve: con 100 m de franja el R² baja de 0.59 a 0.55; con 200 m, a 0.43. El control queda
  en 0.51: cerca de la mitad de la caída aparece sin alejar los datos.
- (−) La cifra depende de pocos bloques. Los 3 con más metal tienen la mitad del oro; sin ellos el R² casi no baja
  con la franja (0.61 a 0.59).
- (−) El sesgo total de −2 % compensa errores opuestos: −20 % en esos 3 bloques y +16 % en el resto.
- (−) El intervalo del sesgo (−18 a +12 %) incluye el 0 pero es ancho, y deja fijo el modelo. Contra el Au sin tope el
  sesgo es −9 %, y en QDP (−19 %) y SK (−13 %) no se explica por el sorteo.
- (−) Con 200 m de franja subestima la media 32 % y el rango P10–P90 cubre 74 %, no 80 %. Ordena bien las leyes (AUC
  0.92), pero no sirve para estimar contenido lejos de los datos.
- (−) CL tiene 3 bloques: su sesgo (+58 %) no tiene intervalo y no se puede juzgar.
- (−) El modelo servido cambia y hay que registrarlo de nuevo. `make ml` tarda unos dos minutos más.
