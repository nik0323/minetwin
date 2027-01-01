# minetwin

Plataforma de ciencia de datos para un proyecto minero de oro: toma los sondajes crudos y llega hasta la distribución del valor
económico, con geoestadística propia, optimización de rajo, machine learning, una API y una web con visor 3D.

> **Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235.** Los sondajes son la base de un curso
> universitario, Modelamiento y Evaluación de Recursos. Los costos, densidades y recuperaciones son supuestos.

**[Ver la web en línea](https://minetwin.fly.dev)**

![Entrada de la web: el terreno en curvas de nivel, los sondajes con oro y el rajo](docs/img/entrada.png)

## Qué se obtuvo

| Pregunta | Respuesta | Cuánto confiar |
|---|---|---|
| ¿Cuánto oro hay? | **<!-- cifra:recursos.TOTAL.koz_p50 -->3 171<!-- /cifra --> koz** en <!-- cifra:recursos.TOTAL.mt_p50 -->67.7<!-- /cifra --> Mt a <!-- cifra:recursos.TOTAL.ley_p50 -->1.45<!-- /cifra --> g/t, sobre 0.5 g/t | Casi todo es Inferido: solo <!-- cifra:recursos.TOTAL.mt_medido_indicado -->2.7<!-- /cifra --> Mt llegan a Medido o Indicado |
| ¿Cuánto vale sacarlo? | VAN de **<!-- cifra:plan.sgs.van -->262<!-- /cifra --> MUSD** después de impuestos, con el oro a <!-- cifra:supuesto.precio -->2 750<!-- /cifra --> USD/oz | Con precio y ley inciertos, la mediana es <!-- cifra:plan.sgs.p50 -->117<!-- /cifra --> MUSD y hay <!-- cifra:plan.sgs.negativo -->42<!-- /cifra --> % de probabilidad de un VAN negativo |
| ¿De qué depende? | Del precio, y de poder vender el concentrado con arsénico | Si el de As alto no se vende, el VAN baja a <!-- cifra:plan.sgs_as.van -->−381<!-- /cifra --> MUSD |
| ¿Se puede predecir el oro desde otros elementos? | R² de **<!-- cifra:ml.ml.bloque -->0.60<!-- /cifra -->** en zonas que el modelo no vio | Al azar daría <!-- cifra:ml.ml.azar -->0.66<!-- /cifra -->; con 200 m sin datos alrededor, y menos datos para entrenar, baja a <!-- cifra:ml.lejos.r2 -->0.33<!-- /cifra --> |
| ¿Se puede anticipar la sílice de una planta? | R² de **<!-- cifra:planta.principal -->0.43<!-- /cifra -->** solo con ensayos anteriores | Los sensores no ayudan, y un valor más alto exige datos que llegan junto con la respuesta |
| ¿Conviene moler más fino? (otra planta de oro, datos públicos) | Con el molino a tope, no: **<!-- cifra:molienda.oro -->5.9<!-- /cifra --> %** menos oro por hora | En bruto los datos engañan; comparando dentro de la misma semana se ganan <!-- cifra:molienda.principal -->0.19<!-- /cifra --> puntos de recuperación, al límite de lo distinguible |

El detalle está en el **[informe técnico (PDF)](docs/informe.pdf)** y en las [páginas de metodología](docs/methodology/index.md).

koz: miles de onzas de oro. Mt: millones de toneladas. VAN: valor de los flujos de dinero descontados al <!-- cifra:supuesto.descuento -->5<!-- /cifra --> % anual; si es negativo, el
proyecto rinde menos que eso. R²: parte de la variación explicada, de 0 a 1. Inferido: la categoría de recurso de menor confianza.

![Sección vertical con la ley del kriging, el terreno supuesto y el rajo óptimo de la simulación](docs/img/informe/seccion.png)

![Recorrido 3D de la web: los sondajes, con los tramos con más oro en claro, bajo la superficie del cerro](docs/img/recorrido.png)

## Cómo está hecho

```
CSV crudos → bronze → silver → gold ──→ PostGIS → API (FastAPI) → web (Next.js, three.js)
             reglas de calidad   │
             y cuarentena        ├─ geoestadística: variografía, kriging, simulación
                                 ├─ economía: rajo por pseudoflujo, plan, impuestos, riesgo
                                 └─ machine learning: LightGBM con validación espacial, MLflow
Dagster orquesta · DVC versiona los datos · dbt, pandera y pytest comprueban
```

- **Algoritmos propios, comprobados con librerías.** Los tests comparan los variogramas con scikit-gstat y gstools, el kriging con
  pykrige y gstools, y el pseudoflujo con SciPy. La simulación se controla con sus propias estadísticas.
- **Validación sin trampas.** Nunca se separa al azar lo que es vecino en el espacio o en el tiempo, salvo para medir cuánto engaña.
- **Supuestos a la vista.** Todo lo que no sale de los datos está en `configs/`, marcado `[SUPUESTO]` con su justificación.
- **Decisiones escritas.** Cada decisión de arquitectura tiene su [ADR](docs/adr/).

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

### Pipeline de datos

Los datos no se versionan. Con el `.zip` entregado en `data/`:

```bash
make raw       # extrae el zip a data/00_raw (solo lectura) y crea data/raw_manifest.json
make external  # descarga las fuentes públicas (USGS, Banco Mundial, Cochilco, Kaggle) a data/external (una vez)
make pipeline  # Dagster: crudos → bronze → silver → silver.duckdb → reporte → gold → contraste
make ml-track  # registra los casos de ML y el modelo de ley en MLflow (requiere make up)
make load-postgis  # copia los resultados a PostGIS, de donde los leen la API y la web (requiere make up)
```

La web queda en http://127.0.0.1:3001 y la API en http://127.0.0.1:8080/docs. La web pide todo a la API: no
abre archivos de `data/`. Para desarrollarla, `npm ci` y `npm run dev` en `frontend/` (Node 24 o más), con la API arriba.

El reporte queda en `reports/data_quality.md`, silver en `data/02_silver/` (Parquet y
`silver.duckdb`) y las trazas desurveyadas en `data/03_gold/drillhole_traces.parquet`. Cada paso
existe también por separado: `make bronze`, `make silver`, `make quality`. Con el
stack levantado, los jobs `fase1_ingesta` y `pipeline` se lanzan desde Dagster. El job `precios`
actualiza el precio del oro y la plata el día 5 de cada mes; a mano, `make prices`.

### Reproducir los resultados (DVC)

`dvc.yaml` describe las 28 etapas de raw a gold y `dvc.lock` guarda sus huellas:

```bash
make repro                 # rehace solo lo que cambió; desde cero tarda más de 20 min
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
| **Web** | http://127.0.0.1:3001 |
| PostgreSQL + PostGIS | `127.0.0.1:5432` (credenciales en `.env`) |

## Documentación

- [Informe técnico (PDF)](docs/informe.pdf): memoria de cálculo.
- [Metodología](docs/methodology/index.md): un tema por página, con sus límites. `make docs` la sirve como sitio, con buscador.
- [Decisiones de arquitectura](docs/adr/), [plan completo](docs/PLAN_MAESTRO.md) y [estado actual](docs/estado.md).

Las cifras de este archivo, de la metodología y del informe salen de los resultados: tras un recálculo, `make cifras` las actualiza y
`make informe` recompila el PDF.

## Licencia

El código es libre bajo la [licencia MIT](LICENSE). Los datos no están en el repositorio: los sondajes son la base de un curso universitario, y cada fuente
pública conserva sus propias condiciones.
