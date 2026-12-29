# ADR-050: Se retira la web en Streamlit y la base guarda solo lo que lee la API
Fecha: 2026-12-29   Estado: aceptado

## Contexto
La web en Next.js (ADR-044) ya tiene las páginas de la primera versión (tareas 9.1 a 9.8). Mantener las dos cuesta una imagen, un
servicio, sus pruebas y dos lugares donde corregir cada texto. Además, la carga de la base seguía copiando tablas enteras, entre
ellas el modelo de 644 mil bloques, que solo abría la web anterior.

## Decisión
- **Se eliminan `web/`, su imagen, su servicio y sus pruebas.** La única web del proyecto es `frontend/`. El código anterior queda en
  la historia de git, hasta el commit `475928f`.
- **La base guarda solo las tablas que usa alguna vista de la API** (`minetwin.serving.web_tables`). Una prueba compara las dos listas.
- **Las celdas 3D salen siempre de la simulación.** Si falta, el conjunto queda sin calcular y dice qué comando correr. Antes se
  promediaban los percentiles de los bloques, que exagera el rango.
- **Se elimina también lo que solo usaba esa web**: las figuras Plotly de `minetwin.viz`, el cliente `minetwin.io.api_client`, las rutas
  `/datasets` con su catálogo (`serving.web_dataset`) y sus capturas en `docs/img/`.
- **Plotly queda en su propio grupo de dependencias (`viz`)**: solo lo usa la figura de validación que se guarda en MLflow.
- **Los imports dentro de funciones del ADR-043 se quedan.** Cambiarlos obligaría a rehacer con DVC casi todo el pipeline, sin
  ningún resultado distinto.

## Alternativas consideradas
- **Dejar la web anterior apagada en el repositorio:** nadie la probaría y dejaría de funcionar sin aviso.
- **Pasar antes lo que falta** (el registro de cada sondaje, la plata y la sensibilidad completa del plan): no hace falta para explicar
  el proyecto. Los datos siguen en gold, y los sondajes, en la API.

## Consecuencias (positivas / negativas)
- (+) Una web, una imagen y una dependencia grande menos.
- (+) Las tablas de la web pasan de 43.3 a 9.8 MB en la base, lo que deja más espacio en un plan gratuito (8.3).
- (+) Lo que la API entrega a la web no cambia: con los datos reales, la escena y las nueve vistas tienen la misma huella antes y después.
- (−) Quien usara `/datasets` debe pasar a las rutas tipadas; el ADR-037 ya avisaba que era un contrato interno.
- (−) El registro sondaje por sondaje, la plata y la sensibilidad completa del plan ya no se ven en ninguna web.
- (−) Hay que correr `make load-postgis` para que la base se achique; con la carga anterior todo sigue funcionando.
