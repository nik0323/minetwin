# ADR-044: El frontend nuevo es Next.js y el cálculo sigue en Python
Fecha: 2026-12-25   Estado: aceptado

## Contexto
La web en Streamlit (ADR-015) cumple, pero cuesta explicarla a quien no es del rubro y no permite el 3D ni la
respuesta inmediata que se busca. El plan ya preveía una segunda versión en Next.js (Fase 9). Un prototipo
desechable, aprobado el 2026-12-25, fijó el estilo. La primera página es el simulador económico: cada ajuste
debe responder mientras se mueve el control, y un caso tardaba de 2 a 5 s en el contenedor (12 s el primero).

## Decisión
- **`frontend/` en Next.js y TypeScript**, por etapas. Streamlit queda sin cambios hasta que la última página se
  reemplace (9.5).
- **El cálculo queda solo en Python.** El flujo y los impuestos de cada plan se calculan en una función
  compilada (`economics.taxes.best_flow`), y la API prepara el caso vigente al arrancar.
- **El navegador habla solo con el servidor de Next**, que pasa a la API únicamente las rutas que la página usa.
  La API no necesita permitir otros orígenes.
- **Las fuentes de los supuestos son datos**: `configs/sources.yaml` apunta a la clave de cada valor, sin
  repetirlo, y `GET /economics/assumptions` los entrega juntos. Una prueba falla si una clave no existe.
- **Gráficos propios en SVG y pruebas con el corredor de Node**: sin más dependencias que Next y React.

## Alternativas consideradas
- **Copiar el plan y los impuestos a TypeScript:** respuesta inmediata y sin servidor, pero dos versiones de la
  misma regla, que se separarían con el tiempo.
- **Precalcular una grilla de casos:** seis palancas dan demasiadas combinaciones, y entre ellas habría que
  interpolar un plan que cambia a saltos.
- **Seguir con Streamlit y más CSS:** cada ajuste recorre el script completo y no resuelve el 3D.
- **deck.gl o vtk.js** (previstos en el plan): se deciden en la 9.2; el prototipo funcionó con three.js.

## Actualización (2026-12-26)
El usuario da por reemplazada la web en Streamlit: esta es la web del proyecto. La anterior sigue en el stack hasta que las páginas de datos,
bloques, validación, planta y ML tengan su versión nueva; después se retira. Cada resultado lleva un bloque "Cómo se calculó" (método, fórmula,
comprobación, límites y código) y `/como-esta-hecho` muestra el camino de los datos y un caso resuelto en vivo.

## Actualización (2026-12-29)
La web en Streamlit se eliminó (ADR-050).

## Consecuencias (positivas / negativas)
- (+) Un caso responde en unos 0.3 s en el contenedor, incluidas las consultas; el plan es el mismo: sobre 315 planes de 15
  casos, diferencia relativa máxima de 1e-13 y dos empates exactos resueltos con otro desfase.
- (+) Cada valor de la página muestra si lo fija la ley, si viene de un documento o si no tiene fuente.
- (−) Otro lenguaje, otra imagen y otro trabajo en la CI. La imagen descarga la tipografía al compilar.
- (−) Hasta la 9.5 conviven dos webs.
- (−) Los casos siguen en una cola de un hilo: varias personas moviendo controles a la vez esperarían turno.
