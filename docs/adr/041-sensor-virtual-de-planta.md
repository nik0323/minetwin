# ADR-041: Sensor virtual de planta con validación temporal, sin Evidently
Fecha: 2026-12-24   Estado: aceptado

## Contexto
El plan pide un módulo de planta con series de tiempo: un sensor virtual, reportes de cambio con Evidently y un replay por la API.
Los datos públicos disponibles son de una flotación de **hierro** y no tienen relación con el proyecto aurífero. Para ese dataset
es fácil obtener resultados muy buenos con dos trampas: usar el hierro del mismo ensayo y mezclar las horas al azar.

## Decisión
1. **Módulo aparte.** La página, el reporte y la API dicen que es otra planta y que los datos son de 2017.
2. **Validación solo hacia adelante:** se entrena con el pasado, se deja un día libre y se predice el tramo siguiente. Los
   ensayos entran con su atraso. Las dos trampas se calculan solo para mostrar cuánto inflan.
3. **Ensayos dudosos:** los tramos congelados (4 h o más) y los valores interpolados no se predicen. Los interpolados tampoco
   se usan como dato anterior, porque contienen el ensayo siguiente.
4. **Modelo principal: lineal, solo con ensayos anteriores.** Es el más simple y el de menor error. Sumar los sensores empeora el
   lineal (+9 % de error cuadrático) y no cambia los árboles (+1 %, con un rango que incluye el cero).
5. **Cambio del proceso con un PSI propio**, por sensor y mes, frente al período de entrenamiento inicial, y con un control:
   cada mes de ese período contra el resto.
6. **Replay desde la base.** `GET /plant/stream` (SSE) lee la misma tabla que la página. Los errores salen con su código antes de
   empezar, hay un máximo de transmisiones abiertas y de duración, y `Last-Event-ID` permite retomar.

## Alternativas consideradas
- **Evidently**, como pedía el plan: solo se necesita un índice por sensor y mes. Son unas 20 líneas probadas, contra una
  dependencia grande y reportes HTML que la web no usaría.
- **LSTM:** con unas 3 000 horas útiles y sensores que no aportan, no hay señal que la justifique.
- **LightGBM con ensayos y sensores como modelo principal:** más complejo y con un error algo mayor que el lineal.

## Consecuencias (positivas / negativas)
- El R² publicado es 0.43, lejos del 0.75 que se obtiene con las dos trampas. La del hierro sola llega a 0.69. Con 4 h de
  atraso baja a 0.11.
- El rango P10–P90 cubre 79 % en total, pero menos cuando la sílice predicha es alta.
- El atraso real del laboratorio no se conoce: es un `[SUPUESTO]` y se publican cuatro valores.
- Casi todos los sensores difieren entre meses, también dentro del entrenamiento: sin el control, el PSI daría una alarma
  permanente. Con él, lo nuevo es el caudal de pulpa desde agosto, que antes era estable (y la amina, apenas). El modelo principal no usa sensores.
- `data/external/` suma un archivo de 53 MB.
