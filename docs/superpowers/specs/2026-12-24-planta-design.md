# Diseño corto: tarea 10.1, módulo de planta (sensor virtual de sílice)

Fecha: 2026-12-24. PLAN §6 M10 y §10 (Fase 10). Sin ronda de preguntas: decisiones mías, `[SUPUESTO]` donde
corresponde. Decisión de arquitectura en el ADR-041.

## Intención
Mostrar series de tiempo industriales con datos reales: estimar la sílice del concentrado antes de que llegue el
ensayo, decir cuánto aporta cada fuente de información y vigilar si el proceso cambió.

**No-objetivos:** optimizar la planta, LSTM, control en línea y conectar este módulo con el proyecto aurífero.
**Anti-objetivo:** publicar el R² alto que circula para este dataset, que viene de hacer trampa.

## Datos
Kaggle "Quality Prediction in a Mining Process" (CC0): flotación inversa de **hierro**, marzo a septiembre de 2017,
737 453 filas cada 20 s, 19 sensores y 4 leyes. Se descarga sin cuenta, con SHA-256, a `data/external/`.

- Se resume por hora: media y desviación de cada sensor. Hay un corte de 13 días en marzo; se usa lo posterior.
- **Laboratorio congelado:** hay tramos de hasta 73 h con el mismo valor. Los de 4 h o más no se predicen.
- **Interpolado:** en 8 % de las horas la sílice varía dentro de la hora. Es una recta hasta el ensayo siguiente:
  contiene el futuro. No se predice ni se usa como dato anterior.

## Exploración (validación temporal, seis tramos sucesivos, 2 030 horas)
| Información | Modelo | R² |
|---|---|---:|
| Media histórica | — | −0.05 |
| Solo sensores | árboles | −0.06 |
| Repetir el último ensayo (1 h) | — | 0.29 |
| Ensayos anteriores | lineal | **0.43** |
| Ensayos anteriores y sensores | lineal | 0.38 |
| Ensayos anteriores | árboles | 0.41 |
| Ensayos anteriores y sensores | árboles | 0.40 |
| Solo sensores, horas mezcladas al azar | árboles | 0.29 |
| Ensayos, sensores y el hierro del mismo ensayo | árboles | 0.69 |
| Lo mismo, con las horas al azar | árboles | 0.75 |

Los sensores no aportan: al sumarlos, el error cuadrático sube 9 % en el lineal (P5–P95: 5 a 13 %) y no cambia de forma
medible en los árboles (+1 %, de −2 a +5 %). Con 2 h de atraso del laboratorio lo mejor baja a 0.27 y con 4 h a 0.11.

## Decisiones
- **Se predice la hora que termina**, con los sensores hasta esa hora y los ensayos hasta `atraso` horas antes. Atraso de
  1 h `[SUPUESTO: la fuente no lo dice]`; se publica también con 2, 3 y 4 h.
- El hierro del concentrado no se usa: sale del mismo ensayo que la sílice.
- Validación: entrenar con el pasado, dejar un día libre y predecir el tramo siguiente. Al azar solo para medir la
  trampa (mismo criterio que el ADR-032).
- Lo que ya se sabe en línea sí entra: la antigüedad del último ensayo distinto avisa que el laboratorio está parado.
- El modelo principal es el lineal con ensayos anteriores: es el más simple y el de menor error.
- Las ganancias se miden por pares (contra repetir el último ensayo, y con y sin sensores en el mismo tipo de
  modelo) con un intervalo que sortea semanas.
- El rango P10–P90 sale del error en la parte final de cada entrenamiento, nunca de la prueba.
- Cambio del proceso: PSI mensual de cada sensor frente al primer tramo de entrenamiento, con un control: cada mes del
  entrenamiento contra el resto de él.
- Replay: `GET /plant/stream` (SSE) entrega las horas guardadas a la velocidad pedida.
- La web lo presenta como módulo aparte y dice que es una planta de hierro.

## Piezas
`minetwin.plant`: `flotation` (lectura y resumen horario), `soft_sensor` (variables y validación), `drift` (PSI) y `plant_io`
(tablas gold `plant_*` y `reports/planta.md`). `configs/plant.yaml`, `make plant`, etapa DVC, asset Dagster, página "Planta" y
ruta SSE en la API.

## Verificación
Tests con una planta sintética de respuesta conocida (sin futuro en las variables, tramos congelados e interpolados), contrato de
la API, capturas y revisión independiente.
