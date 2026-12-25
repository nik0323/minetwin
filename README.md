# minetwin

Plataforma de data science minera para un proyecto aurífero Au‑Ag‑As: desde sondajes hasta
geoestadística, simulación, optimización de pit y ML, con prácticas de ingeniería de software.

> **Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235.**

![Resumen del proyecto: valor, recursos, producción y precio del oro](docs/img/resumen.png)

![Visor 3D de sondajes: trazas coloreadas por ley de Au](docs/img/visor-3d.png)

![Sólidos de dominio BX, MB y QDP modelados entre sondajes (tarea 3.2)](docs/img/visor-solidos.png)

![Distribución del VAN del plan minero, después de impuestos](docs/img/plan-van.png)

## Quickstart

Requisitos: [uv](https://docs.astral.sh/uv/), GNU Make y Docker (con Compose v2).

```bash
make install   # crea .venv con Python 3.12 e instala hooks de pre-commit
make check     # ruff + mypy + pytest
make up        # crea .env desde .env.example y levanta PostGIS, MLflow, Dagster, la API y la web
make smoke     # prueba de humo contra el stack levantado
make down      # baja el stack (los volúmenes se conservan)
make docs      # sirve la documentación en http://127.0.0.1:8000
```

### Pipeline de datos (Fase 1)

Los datos no se versionan. Con el `.zip` entregado en `data/`:

```bash
make raw       # extrae el zip a data/00_raw (solo lectura) y crea data/raw_manifest.json
make external  # descarga las fuentes públicas (USGS, Banco Mundial, Cochilco, Kaggle) a data/external (una vez)
make pipeline  # Dagster: crudos → bronze → silver → silver.duckdb → reporte → gold → contraste
make ml-track  # registra los casos de ML y el modelo de ley en MLflow (requiere make up)
make load-postgis  # copia los resultados a PostGIS, de donde los leen la API y la web (requiere make up)
```

La web queda en http://127.0.0.1:8501 y la API en http://127.0.0.1:8080/docs. La web pide todo a la API: no
abre archivos de `data/`. Para desarrollarla sin reconstruir su imagen, `docker compose stop web` y `make web`.

El reporte queda en `reports/data_quality.md`, silver en `data/02_silver/` (Parquet y
`silver.duckdb`) y las trazas desurveyadas en `data/03_gold/drillhole_traces.parquet`. Cada paso
de la Fase 1 existe también por separado: `make bronze`, `make silver`, `make quality`. Con el
stack levantado, los jobs `fase1_ingesta` y `pipeline` se lanzan desde Dagster. El job `precios`
actualiza el precio del oro y la plata el día 5 de cada mes; a mano, `make prices`.

### Reproducir los resultados (DVC)

`dvc.yaml` describe las 26 etapas de raw a gold y `dvc.lock` guarda sus huellas:

```bash
make repro                 # rehace solo lo que cambió; desde cero tarda unos 20 min
make dvc ARGS="status"     # qué cambió desde la última vez
make dvc ARGS="commit kriging"   # registra una etapa que se rehízo con make o con Dagster
make dvc ARGS="checkout"   # devuelve los datos a la última versión registrada
make dvc ARGS="remote add --local -d privado RUTA"   # remoto privado: un disco o una nube
make dvc ARGS="push"       # sube los datos al remoto (pull los baja)
```

- `make repro` borra las tablas de una etapa antes de rehacerla. Si falla, `checkout` devuelve la última
  versión registrada; lo que no se registró se pierde.
- `commit` sin una etapa da por buenas todas las tablas, aunque alguna sea vieja. Ante la duda, `make repro`.
- No uses `checkout` en un commit anterior a la tarea 7.3: ahí DVC no conoce los datos crudos y los borra
  de `data/` (vuelven con `checkout` en `master`, si la caché sigue en `.dvc/cache`).
- Un recálculo completo ocupa casi toda la memoria de un equipo de 16 GB: baja antes el stack (`make down`).

| Servicio | URL local |
|---|---|
| Dagster | http://127.0.0.1:3000 |
| MLflow | http://127.0.0.1:5000 |
| API (contrato interactivo) | http://127.0.0.1:8080/docs |
| Web | http://127.0.0.1:8501 |
| PostgreSQL + PostGIS | `127.0.0.1:5432` (credenciales en `.env`) |

## Documentación

- Sitio de documentación (MkDocs): `make docs`
- Plan completo: [`docs/PLAN_MAESTRO.md`](docs/PLAN_MAESTRO.md)
- Estado actual: [`docs/estado.md`](docs/estado.md)
- Decisiones de arquitectura: [`docs/adr/`](docs/adr/)
