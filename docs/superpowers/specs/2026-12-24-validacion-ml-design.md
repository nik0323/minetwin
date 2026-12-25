# Diseño corto: tarea 7.4, validación del ML con franja sin datos y sesgo por dominio

Fecha: 2026-12-24. Cierra el pendiente de la 7.1. Sin ronda de preguntas: decisiones mías, `[SUPUESTO]`
donde corresponde. Decisión en el ADR-040.

## Intención
Saber cuánto vale el modelo de ley cuando no hay datos cerca y si conviene corregir su sesgo por dominio.

**No-objetivos:** buscar hiperparámetros, tocar los casos 2 y 3.
**Anti-objetivo:** bajar el sesgo a cambio de empeorar la predicción.

## Exploración (30 864 compósitos, 37 bloques, 10 grupos)
Franja: se saca del entrenamiento todo sondaje con alguna muestra a menos de esa distancia de la prueba.
El control quita la misma cantidad de datos, por sondajes al azar.

| Franja | R² | Sesgo | AUC | R² del control | Cobertura P10–P90 |
|---:|---:|---:|---:|---:|---:|
| 0 m | 0.59 | −6 % | 0.94 | — | 80 % |
| 50 m | 0.58 | −11 % | 0.94 | 0.58 | 78 % |
| 100 m | 0.56 | −12 % | 0.93 | 0.58 | 78 % |
| 200 m | 0.43 | −34 % | 0.92 | 0.57 | 74 % (BX 60 %) |

Sesgo por dominio, sin franja: total −7 %, y remuestreando los bloques va de −18 a +12 %. Multiplicar cada
dominio por su factor (medido en los otros grupos) lo acerca a cero, pero sube el error cuadrático 5.5 % (2.6
a 9.9 %). Encoger el factor o cambiar el objetivo (Poisson, Tweedie, error cuadrático) tampoco baja el error.

**Cambios tras la revisión independiente** (la tabla de arriba es la exploración original):
- El modelo ya subestima 4 a 5 % sus datos de entrenamiento. Un factor único medido ahí deja el sesgo en −2 % con el
  mismo error: se adopta.
- El control por sondajes al azar conservaba todas las zonas. Ahora quita bloques enteros y su R² con 200 m es
  0.51, no 0.57.
- Los 3 bloques con más metal tienen la mitad del oro y concentran la caída: se miden aparte.
- El sesgo se mide también contra el Au sin tope, que es el que corresponde al completar ensayos.

## Decisiones
- La cifra oficial sigue siendo la de bloques vecinos: el uso previsto es completar Au en muestras de sondajes
  rodeados de otros. La franja se publica al lado, como límite del modelo.
- **Factor único del entrenamiento, sin corrección por dominio.** El sesgo se publica con su intervalo, junto a
  lo que haría esa corrección.
- Franjas de 50, 100 y 200 m `[SUPUESTO: hasta el radio de búsqueda del kriging]`. Se sacan sondajes enteros.
- El intervalo sortea bloques con reposición, en logaritmo y reflejado, como en la 4.5. Con menos de 8 bloques
  no se informa.
- La franja reemplaza al grupo `LEJOS`: ese comparaba otros compósitos (el borde del depósito) y por eso su
  sesgo tenía el signo contrario.
- El kriging no entra: con franja casi no tiene vecinos dentro de su radio de búsqueda.

## Piezas
- `spatial_cv`: `buffered_training`, `thinned_training` y el argumento `training` de `out_of_fold` y
  `distance_to_training`.
- `boosting`: `balance_factor`, dentro de `mean_predictor` y del modelo que se guarda.
- `evaluate`: `ratio_interval` y `stratum_factors`.
- `grade_checks` (nuevo): `buffer_table` → `ml_grade_buffer` y `bias_table` → `ml_grade_bias`.
- Reporte, métricas de MLflow y ML Lab (dos figuras); descripción del sesgo en la API.

## Verificación
Tests con datos sintéticos, casos corridos sobre los datos reales, capturas y revisión independiente.
