# Decisiones de arquitectura (ADR)

Registro de decisiones según la [plantilla](plantilla.md). Las ADR 002–018 formalizan la tabla de
decisiones técnicas del [plan maestro](../PLAN_MAESTRO.md) (§3.2); la 001 nació en la tarea 0.3.

| N.º | Decisión | Estado |
|---|---|---|
| 001 | [Stack docker local con un PostgreSQL+PostGIS compartido](001-stack-docker-postgres-compartido.md) | aceptado |
| 002 | [Python 3.12 con uv, mypy estricto y ruff](002-python-uv-tooling.md) | aceptado |
| 003 | [Parquet + DuckDB para las capas bronze, silver y gold](003-parquet-duckdb-medallon.md) | aceptado |
| 004 | [dbt-duckdb para las transformaciones tabulares silver → gold](004-dbt-duckdb.md) | aceptado |
| 005 | [PostgreSQL 16 + PostGIS como capa de servicio](005-postgis-capa-servicio.md) | aceptado |
| 006 | [xarray + Zarr para modelos de bloques y realizaciones](006-xarray-zarr-arreglos-3d.md) | aceptado |
| 007 | [Dagster (software-defined assets) para la orquestación](007-dagster-orquestacion.md) | aceptado |
| 008 | [pandera para validar DataFrames](008-pandera-validacion.md) | aceptado |
| 009 | [DVC para versionar datos y modelos](009-dvc-versionado-datos.md) | aceptado |
| 010 | [MLflow para experimentos y Evidently para drift](010-mlflow-evidently.md) | aceptado |
| 011 | [Geoestadística implementada en el proyecto y validada contra librerías](011-geoestadistica-propia.md) | aceptado |
| 012 | [scikit-learn y LightGBM con validación cruzada espacial](012-ml-spatial-aware.md) | aceptado |
| 013 | [Optimización de pit con pseudoflow / max-flow](013-optimizacion-pit.md) | aceptado |
| 014 | [FastAPI + Pydantic v2 + SQLAlchemy 2 para la API](014-fastapi.md) | aceptado |
| 015 | [Frontend en Streamlit (v1) y Next.js (v2)](015-frontend.md) | aceptado |
| 016 | [docker compose y GitHub Actions para entorno y CI](016-docker-ci.md) | aceptado |
| 017 | [MkDocs Material + mkdocstrings y un informe técnico en LaTeX](017-mkdocs-latex.md) | aceptado |
| 018 | [Despliegue de la demo en servicios gratuitos o de bajo costo](018-despliegue-demo.md) | aceptado |
| 019 | [Bronze como texto normalizado con load_id determinista](019-bronze-texto-load-id-determinista.md) | aceptado |
| 020 | [Silver con reglas puras en cadena y cuarentena contable](020-silver-reglas-cuarentena.md) | aceptado |
| 021 | [Mapeo litología → dominio por descripción, escrito a mano y verificado](021-mapeo-dominios-por-descripcion.md) | aceptado |
| 022 | [Orquestación de la Fase 1 con multi-assets, checks bloqueantes e imagen desde uv.lock](022-orquestacion-fase1-dagster.md) | aceptado |
| 023 | [Modelos gold tabulares en dbt, con frontera explícita respecto de Python](023-dbt-gold-frontera-python.md) | aceptado |
| 024 | [Convención de dip, duplicados Q6 al azar y excepción Q14 por decisión del usuario](024-decisiones-datos-usuario.md) | aceptado |
| 025 | [Fuentes públicas externas en data/external, descargadas fuera del pipeline y con registro SHA-256](025-datos-externos.md) | aceptado |
| 026 | [Visor 3D v1 con Plotly en vez de stpyvista](026-visor-3d-plotly.md) | aceptado |
| 027 | [Sólidos de dominio con RBF de distancia con signo, scipy + scikit-image y VTK propio](027-solidos-implicitos-vtk-propio.md) | aceptado |
| 028 | [Realizaciones SGS en Zarr con dimensiones (bloque, realización)](028-zarr-bloque-realizacion.md) | aceptado |
| 029 | [Pseudoflow propio en numba para el límite del rajo](029-pseudoflow-propio.md) | aceptado |
| 030 | [Plan minero por búsqueda entre fases y simulación anual](030-plan-por-busqueda-de-fases.md) | aceptado |
| 031 | [Precios como asset programado, con la descarga fuera del job pipeline](031-precios-asset-programado.md) | aceptado |
| 032 | [Casos de ML: comparación con kriging, fuga e intervalos](032-casos-ml-validacion.md) | aceptado |
| 033 | [Los sondajes con coordenadas sospechosas no entran a la estimación](033-sondajes-sospechosos-fuera-de-la-estimacion.md) | aceptado |
| 034 | [Registro de modelos en MLflow y API de predicción](034-registro-mlflow-y-api-de-prediccion.md) | aceptado |
| 035 | [Pipeline de DVC generado y aislado del entorno](035-pipeline-de-dvc.md) | aceptado |
| 036 | [Capa de servicio en PostGIS y casos económicos en la API](036-capa-de-servicio-en-postgis.md) | aceptado |
| 037 | [Los datos de la web viajan por la API en Parquet](037-datos-de-la-web-por-la-api.md) | aceptado |
| 038 | [El plan se elige por su VAN después de los impuestos de Chile y con costos fijos](038-impuestos-chilenos-y-costos-fijos.md) | aceptado |
| 039 | [El variograma de la ley se deduce del de sus normal scores](039-variograma-de-la-ley-desde-normal-scores.md) | aceptado |
| 040 | [Factor único y límites del modelo de ley](040-factor-unico-y-limites-del-modelo-de-ley.md) | aceptado |
| 041 | [Sensor virtual de planta con validación temporal, sin Evidently](041-sensor-virtual-de-planta.md) | aceptado |
| 042 | [Las cifras de la documentación salen de gold y se citan por nombre](042-cifras-de-la-documentacion.md) | aceptado |
| 043 | [La web no carga las librerías de cálculo ni el modelo de bloques para abrir](043-web-liviana.md) | aceptado |
| 044 | [El frontend nuevo es Next.js y el cálculo sigue en Python](044-frontend-next.md) | aceptado |
| 045 | [La API entrega la escena 3D como arreglos binarios](045-escena-3d.md) | aceptado |
| 046 | [Las vistas de la variografía se calculan en el pipeline](046-vistas-variografia.md) | aceptado |
| 047 | [El este y el norte de los collares vienen cruzados](047-ejes-de-las-coordenadas.md) | aceptado |
| 048 | [Los recursos no cuentan lo que queda sobre el terreno](048-recursos-bajo-el-terreno.md) | aceptado |
| 049 | [La web se traduce con el texto en español como clave](049-idiomas-de-la-web.md) | aceptado |
| 050 | [Se retira la web en Streamlit y la base guarda solo lo que lee la API](050-retiro-de-streamlit.md) | aceptado |
| 051 | [La demo se publica en Fly.io y Neon, y se duerme sin visitas](051-publicacion-en-fly-y-neon.md) | aceptado |
| 052 | [El rajo de cada año se guarda en el plan y la web lo anima](052-rajo-de-cada-anio.md) | aceptado |
| 053 | [La molienda se estudia con efectos fijos por semana sobre una planta de oro real](053-molienda-efectos-fijos.md) | aceptado |
