# Diseño corto: tarea 7.1, casos de machine learning con validación espacial

Fecha: 2026-12-23. PLAN §6 M9 y §10 (Fase 7). Sin ronda de preguntas: decisiones mías, `[SUPUESTO]`
donde corresponde. Arquitectura en el ADR-012 y el ADR-032.

## Intención
Mostrar tres usos de ML que sirven en una mina y decir con honestidad cuánto valen: predecir Au donde
falta, revisar el logueo con la geoquímica y encontrar ensayos raros.

**No-objetivos:** MLflow y registro de modelos (7.2), búsqueda de hiperparámetros, redes neuronales y
reemplazar el kriging en el modelo de bloques.
**Anti-objetivo:** publicar una métrica inflada por la cercanía entre muestras.

## Exploración (2026-12-23, compósitos de 2 m, 10 grupos)
R² de la ley de Au, según qué se deja fuera:

| Modelo | Al azar | Sondaje | Plataforma | Bloque de 200 m |
|---|---:|---:|---:|---:|
| Kriging ordinario | 0.71 | 0.25 | 0.04 | 0.00 |
| LightGBM, geoquímica y roca | 0.66 | 0.61 | 0.58 | 0.58 |
| LightGBM, más posición | 0.72 | 0.64 | 0.55 | 0.43 |

Al azar, el mejor modelo parece el que usa la posición. Fuera del bloque la ventaja desaparece. La
exploración usó un solo reparto; con los 5 definitivos la posición ni suma ni resta (ver
`reports/ml.md`).

## Decisiones
- **Mismos grupos para todos los modelos**, incluido el kriging, y métricas sobre los compósitos que
  todos estiman. Los grupos se anidan: sondaje ⊂ plataforma (collares a 15 m) ⊂ bloque de 200 m
  `[SUPUESTO: alcance máximo de búsqueda del kriging]`. Un sondaje nunca se reparte.
- **La validación al azar solo se calcula para medir la fuga** y siempre se muestra al lado de la
  espacial. La cifra que se informa es la de bloques.
- **Caso 1, Au:** LightGBM con objetivo gamma (ley positiva y asimétrica; apunta a la media, aunque
  en la práctica la subestima). Variables: Ag, As, Cu, Zn, roca y dominio. Rango P10–P90 con regresión cuantílica,
  ampliado hasta cubrir el 80 % con los errores de los otros grupos (conforme). Importancia con los
  valores SHAP que LightGBM trae incluidos.
- **Caso 2, dominio:** clasificador con Au y los cuatro elementos, clases balanceadas. Salida útil: los
  tramos de 10 m o más donde la geoquímica contradice el logueo con alta probabilidad.
- **Caso 3, anomalías:** Isolation Forest sobre la diferencia de cada muestra con sus vecinas del
  sondaje, junto a una regla simple (mayor diferencia). Se miden con errores inyectados y la lista
  junta los primeros de ambos.
- **ML y kriging no compiten:** el ML necesita el ensayo multielemento de la misma muestra; el kriging
  estima donde no hay muestra.
- **Salidas:** nueve tablas `ml_*`, `reports/ml.md`, `make ml`, assets Dagster y página "ML Lab".
