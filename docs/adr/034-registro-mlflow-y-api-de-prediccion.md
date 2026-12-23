# ADR-034: Registro de modelos en MLflow y API de predicción
Fecha: 2026-12-23   Estado: aceptado

## Contexto
La tarea 7.2 pide experimentos comparables y un modelo servido por la API (PLAN §8, §9.2). El ADR-010
eligió MLflow y el ADR-014, FastAPI. Falta decidir qué se registra, cuándo cambia el modelo que se sirve
y cómo responde la API cuando no sabe.

## Decisión
- `make ml-track` calcula y registra en el mismo proceso, así los parámetros guardados son los que
  produjeron las métricas. `make ml` no necesita MLflow. En Dagster se registra si existe
  `MLFLOW_TRACKING_URI`.
- Nada de lo que se sube nombra sondajes: las tablas son agregadas y el reporte va sin sus dos listas
  por sondaje. El usuario y la ruta local que MLflow anota se reemplazan por valores fijos.
- El modelo es el de geoquímica y roca, ajustado con todos los compósitos. Se guarda como texto de
  LightGBM y un JSON, sin pickle, y lo carga `minetwin.ml.grade_model` por `mlflow.pyfunc`.
- El rango P10–P90 lleva la ampliación conforme de cada dominio, y la respuesta trae el sesgo y los
  compósitos del dominio, medidos en bloques que el modelo no vio.
- La API sirve la versión con el alias `champion`. Una versión nueva lo toma si no hay otra, si la
  otra se midió con otros datos o con otra validación, o si su R² con bloques no es menor. Una huella
  (`evaluation`) dice qué versiones se pueden comparar.
- La API exige la muestra completa: dominio, una roca vista en ese dominio y los cuatro elementos. En el
  entrenamiento no hay muestras incompletas; ocultando datos en bloques que el modelo no vio, el rango
  que promete 80 % cubre 58 % sin As y 70 % sin roca.
- Predice el Au con tope, que es el que se usó para entrenar, y lo dice. Informa el sesgo contra ese Au
  y contra el Au sin tope. Cada elemento se lleva al rango de su dominio en el entrenamiento, que
  también tuvo tope, y la respuesta avisa cuando eso pasa.
- Si MLflow se cae o se cuelga, o si la versión nueva no se puede leer, la API sigue con el modelo
  cargado: un solo hilo consulta y los demás no esperan. Si alguien retira el alias, deja de servirlo.
- En Dagster, un fallo de MLflow queda como aviso: las tablas ya están calculadas.
- Cliente `mlflow-skinny`, de la misma versión que el servidor (un test lo comprueba). La telemetría
  de MLflow queda apagada en todos los procesos.

## Alternativas consideradas
- **`mlflow models serve`:** no valida unidades ni dominios, no avisa y suma otro servicio.
- **Paquete `mlflow` completo:** arrastra el servidor y sus dependencias a cada imagen.
- **Pickle o `mlflow.lightgbm`:** el primero ejecuta código al cargar; el segundo guarda un solo
  modelo y aquí son cuatro.
- **Servir siempre la última versión:** una corrida de prueba peor reemplazaría a la vigente.
- **Corregir el sesgo antes de responder:** cambia con la zona que se deja fuera (lejos de los datos es
  positivo); se informa y no se corrige.

- **Aceptar muestras incompletas:** habría que entrenar ocultando datos y calibrar un rango para cada
  combinación de datos que falte.

## Consecuencias (positivas / negativas)
- (+) Cada respuesta dice qué versión la produjo y hasta dónde confiar en ella.
- (−) Cargar el modelo exige tener instalado `minetwin`: no sirve en una herramienta ajena.
- (−) La regla del alias mira una sola métrica; una diferencia menor que 0.02 de R² es ruido.
- (−) Al cambiar los datos, la versión nueva reemplaza a la vigente aunque su R² sea menor.
- (−) La API no tiene autenticación: solo se publica en `127.0.0.1` hasta la Fase 8.
