# ADR-040: Límites del modelo de ley: franja sin datos y sesgo sin corregir
Fecha: 2026-12-24   Estado: aceptado

## Contexto
La 7.1 validó la ley de Au con bloques vecinos de 200 m: la mitad de la prueba tenía un dato a menos de 77 m. El
modelo subestimaba la media y el reporte aconsejaba corregirla por dominio, sin haberlo probado.

## Decisión
- **La cifra oficial sigue siendo la de bloques vecinos.** El uso previsto es completar Au en muestras de
  sondajes rodeados de otros, y así se comparan las versiones del registro.
- **Se publica además con franjas de 50, 100 y 200 m** sin datos alrededor de la prueba (`ml_grade_buffer`). Sale
  todo sondaje con alguna muestra dentro. Un control quita la misma cantidad de datos al azar, para separar
  la falta de cercanía de la falta de datos.
- **El sesgo no se corrige.** Se publica por dominio con un intervalo que sortea bloques, junto a lo que haría
  la corrección (`ml_grade_bias`).
- El rango P10–P90 no se amplía: se informa cuánto cubre con cada franja.
- La franja reemplaza al grupo `LEJOS` (compósitos a más de 200 m). Ese medía otros compósitos, los del borde
  del depósito, y por eso su sesgo salía con el signo contrario.

## Alternativas consideradas
- **Multiplicar cada dominio por ensayado / predicho en los otros grupos:** deja el sesgo en −1 %, pero sube el
  error cuadrático 6 %. El sesgo total (−7 %) va de −22 a +6 % según qué bloques se sorteen.
- **Un factor único, o encoger el de cada dominio hacia él:** mismo efecto, algo menor.
- **Otro objetivo (Poisson, Tweedie, error cuadrático):** menos sesgo y el mismo error o más.
- **Hacer oficial la franja de 200 m:** describe otro uso (zonas sin perforar), donde estima el kriging.

## Consecuencias (positivas / negativas)
- (+) Se sabe hasta dónde sirve: con 100 m de franja el R² baja de 0.59 a 0.55; con 200 m, a 0.42, y no por tener
  menos datos (el control queda en 0.57).
- (+) El modelo que sirve la API no cambia.
- (−) Con 200 m de franja subestima la media en 36 % y el rango P10–P90 cubre 74 %, no 80 %. Ordena bien las leyes
  (AUC 0.92), pero no sirve para estimar contenido lejos de los datos.
- (−) CL tiene 3 bloques: su sesgo (+51 %) no tiene intervalo y no se puede juzgar.
- (−) `make ml` tarda alrededor de un minuto más.
