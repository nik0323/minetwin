# Diseño corto: tarea 7.2, MLflow y predicción de Au por la API

Fecha: 2026-12-23. PLAN §8, §9.2 y §10 (Fase 7). Sin ronda de preguntas: decisiones mías, `[SUPUESTO]`
donde corresponde. Arquitectura en el ADR-010, el ADR-014 y el ADR-034.

## Intención
Que cada corrida de los casos de ML quede registrada y se pueda comparar, y que el modelo de ley
vigente responda por una API con su rango y sus límites a la vista.

**No-objetivos:** el resto de los endpoints de §8 y PostGIS (Fase 8), autenticación, despliegue
público, búsqueda de hiperparámetros y registrar los casos de dominio y anomalías como modelos.
**Anti-objetivo:** servir un número sin rango, sin versión o fuera de lo que el modelo conoce sin
avisar.

## Decisiones
- **Una corrida por `make ml-track`:** calcula los tres casos, registra `configs/ml.yaml` aplanado,
  las métricas, el reporte sin sus listas por sondaje, una figura y la huella de los datos. `make ml` sigue sin
  necesitar MLflow. En Dagster se registra si existe `MLFLOW_TRACKING_URI`.
- **Modelo que se sirve:** el de geoquímica y roca, reentrenado con todos los compósitos (media y
  cuantiles 10, 50 y 90). Guarda además la ampliación conforme, el sesgo y los compósitos de
  cada dominio, y sus rocas y el rango de cada elemento.
- **Formato:** texto de LightGBM más un JSON, sin pickle, cargado por `mlflow.pyfunc`.
- **Alias `champion`:** es el que sirve la API. Una versión nueva lo toma si no hay otro, si el actual
  se validó con otros datos u otros grupos (sus métricas no se comparan) o si su R² con bloques no es
  menor. Si es peor, queda registrada sin alias.
- **API:** `GET /health`, `GET /ml/models` y `POST /ml/predict/au`. Lógica en `src/minetwin/ml`;
  `api/` solo expone. Errores RFC 7807. Revisa el alias cada 30 s `[SUPUESTO]` y, si MLflow se
  cae, sigue con el modelo cargado.
- **Entrada:** dominio, roca vista en ese dominio y Ag, As, Cu y Zn en ppm, todos obligatorios (la
  revisión midió que con datos que faltan el rango no cumple lo que promete). Un valor fuera del rango
  del dominio se lleva al límite, con aviso.
- **Salida:** Au con tope en g/t (media, P10, P50 y P90), sesgo (con y sin tope) y compósitos del dominio, versión del modelo y el
  aviso académico.
- **Cliente:** `mlflow-skinny`, la misma versión que el servidor. Telemetría de MLflow apagada.
- **Web:** ML Lab suma "Probar el modelo" y la tabla de versiones, leídas de la API. Si la API no
  responde, la página lo dice y lo demás funciona igual.

## Verificación
Tests con un registro SQLite temporal (el mismo código que contra el servidor), tests de contrato de la
API con `httpx`, humo del stack con el servicio `api`, y capturas en escritorio y celular.
