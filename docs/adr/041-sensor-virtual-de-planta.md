# ADR-041: Sensor virtual de planta con validación temporal, sin Evidently

- **Estado:** aceptado
- **Fecha:** 2026-12-24
- **Tarea:** 10.1 (PLAN §6 M10)

## Contexto
El plan pide un módulo de planta con series de tiempo: un sensor virtual, reportes de cambio con Evidently y un replay por la API.
Los datos públicos disponibles son de una flotación de **hierro** y no tienen relación con el proyecto aurífero. Para ese dataset
circulan resultados muy buenos que salen de mezclar las horas al azar o de usar el hierro del mismo ensayo.

## Decisión
1. **Módulo aparte.** La página, el reporte y la API dicen que es otra planta y que los datos son de 2017.
2. **Validación solo hacia adelante:** se entrena con el pasado, se deja un día libre y se predice el tramo siguiente. Los
   ensayos entran con su atraso. Las dos trampas se calculan solo para mostrar cuánto inflan.
3. **Ensayos dudosos:** los tramos congelados (4 h o más) y los valores interpolados no se predicen. Los interpolados tampoco
   se usan como dato anterior, porque contienen el ensayo siguiente.
4. **Modelo principal: lineal, solo con ensayos anteriores.** Es el más simple y el de menor error. Sumar los sensores empeora el
   lineal (+9 % de error cuadrático) y no cambia los árboles (+1 %, con un rango que incluye el cero).
5. **PSI propio en vez de Evidently.** Solo se necesita un índice por sensor y mes: son unas 20 líneas probadas, contra
   una dependencia grande y reportes HTML que la web no usaría.
6. **Replay desde la base.** `GET /plant/stream` (SSE) lee la misma tabla que la página. Los errores salen con su código antes de
   empezar, hay un máximo de transmisiones abiertas y `Last-Event-ID` permite retomar.
7. **LSTM descartada:** con unas 3 000 horas útiles y sensores que no aportan, no hay señal que la justifique.

## Consecuencias
- El R² publicado es 0.43, lejos del 0.75 que se obtiene con las trampas. Con 4 h de atraso baja a 0.11.
- El atraso real del laboratorio no se conoce: es un `[SUPUESTO]` y se publican cuatro valores.
- Casi todos los sensores cambian de un mes a otro. El modelo principal no los usa, así que ese cambio no lo afecta directamente.
- `data/external/` suma un archivo de 53 MB.
