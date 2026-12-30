# ADR-051: La demo se publica en Fly.io y Neon, y se duerme sin visitas
Fecha: 2026-12-29   Estado: aceptado

## Contexto
El ADR-018 dejó pendiente el proveedor. Medido en local, con los datos reales: la base ocupa 150 MB; la API, unos 660 MB de memoria
tras recorrer toda la web; y la web, 110 MB. Un arranque en frío de la API toma unos 13 s con un procesador y 24 s con medio. Lo abrirá
gente que quizás lo mire un minuto (ADR-044), y el costo debe ser cercano a cero.

## Decisión
- **Base en Neon (plan gratis) y API y web en Fly.io**, las tres en Virginia. Una máquina de 1 GB para la API y una de 512 MB para la web.
- **Sin visitas, las máquinas se suspenden**: Fly guarda su memoria y las despierta en décimas de segundo. Un arranque en frío queda para
  después de cada publicación o mantención. Dejarlas siempre encendidas es cambiar `min_machines_running` a 1 en `deploy/*.toml`.
- **La portada no espera a la API**: el título y los botones salen de inmediato, y un aviso dice que los datos vienen en camino.
- **La API es privada**: no tiene dirección pública y solo la web llega a ella, por la red interna de Fly.
- **El modelo de ley viaja en la base** (`app.published_model`), copiado desde MLflow por `make publish-data`. MLflow y Dagster no se
  publican. `MINETWIN_MODEL_SOURCE=database` hace que la API lo lea de ahí.
- **Ninguna conexión guardada sobrevive a una suspensión.** La web abre una por solicitud a la API, y la API abandona a los 5 s una conexión muerta
  con la base. Sin eso, al despertar las dos máquinas la primera visita esperó 46 s; con eso, 2 s (tres de tres).
- **Tras un arranque en frío, Fly revisa la API cada 5 s**, y no cada 30: hasta que pasa una revisión no le manda visitas. La API ya no carga MLflow si
  el modelo sale de la base, la página sin datos reintenta sola, y publicar termina con una visita que deja todo despierto.
- **Límite por visitante** en las solicitudes que calculan: 60 seguidas y una más por segundo.
- **Se publica a mano** con `make publish-data`, `deploy-secrets`, `deploy-api` y `deploy-web`, y no con un tag como preveía el ADR-018: los datos
  salen del equipo del autor, y la CI no los tiene.

## Alternativas consideradas
- **Render, plan gratis:** 512 MB, y la API no cabe.
- **Hugging Face Spaces:** memoria de sobra, pero hay reportes de 2026 de que los contenedores gratis ya exigen un plan pagado.
- **Google Cloud Run:** también se apaga solo, pero siempre arranca en frío; y pide más configuración.
- **El modelo dentro de la imagen:** habría que reconstruirla con cada modelo, y las imágenes de este proyecto no llevan datos.

## Consecuencias (positivas / negativas)
- (+) Debería caber en los 5 USD de uso que Fly incluye al mes; siempre encendida cuesta unos 10.40 USD. Con una máquina por servicio, ese es
  también el tope de cómputo aunque haya abuso.
- (+) `make up` sigue igual: en local el modelo sale de MLflow.
- (−) La base publicada quedó en Postgres 18 y la local es 16: la carga y todas las rutas se probaron en ambas.
- (−) Neon también duerme tras 5 min y permite 5 GB de tráfico al mes; cada arranque en frío de la API lee unas decenas de MB.
- (−) La API entra a la base con el usuario dueño, porque guarda los casos del simulador.
- (−) Si cambian los datos o el modelo hay que publicarlos de nuevo; nada lo hace solo.
