# Diseño corto: tarea 4.2, grilla de bloques, OK y SK con numba

Fecha: 2026-12-21. Tarea 4.2 del PLAN §10 (Fase 4), §6 M5, §5.2 (`block_model`), §7 (página 6) y
§9.3; ADR-006 (arreglos 3D) y ADR-011 (geoestadística propia). Sin ronda de preguntas (el usuario
pide avanzar "con todo"): las decisiones son mías y van marcadas `[SUPUESTO]` donde corresponde.

## Intención
Estimar la ley de Au de cada bloque del modelo con **kriging ordinario (OK)** y **simple (SK)**,
con código propio acelerado con numba, usando los modelos de variograma de la 4.1, y validar el
algoritmo contra pykrige y gstools en los mismos casos.

**No-objetivos:** validación del modelo (global, swaths, NN, LOHO, QKNA: 4.3), IK (4.4), SGS y
Zarr con realizaciones (Fase 5), densidad y tonelaje (Fase 6).
**Anti-objetivo:** un kriging que "corre" sin estar comparado con una librería en el mismo caso.

## Decisiones
- **Grilla:** bloques de 10 × 10 × 5 m (PLAN §6 M5 `[SUPUESTO]`) alineados con la grilla de 20 m
  de los sólidos (3.2): cada celda se divide en 2 × 2 × 4 bloques y cada bloque toma el **dominio
  de su celda** (la partición sin traslapes de la 3.2). La 3.2 pasa a guardar esa partición en la
  tabla gold `domain_cells` (índices, centro y dominio de cada celda modelada); así el volumen por
  dominio del modelo de bloques coincide con el de los sólidos.
- **Datos:** compósitos de 2 m estimables del mismo dominio (**bordes duros** `[SUPUESTO]`: la
  3.1 halló el contacto BX | MB duro y los demás blandos; compartir muestras en bordes blandos
  queda para después de la 4.3). Variable `au_ppb_cap` con su modelo de `variogram_models`;
  dominios sin modelo (NR) no se estiman y quedan con la ley vacía.
- **Búsqueda:** elipsoide orientado como el variograma, con radios = alcances de la estructura
  más larga, a lo sumo 200 m (la distancia máxima de la variografía; varios alcances quedaron en
  300 m) `[SUPUESTO]`. Candidatos con un KDTree en el espacio rotado y escalado (radio 1); luego
  **octantes** (a lo sumo 4 por octante), a lo sumo 6 por sondaje y 24 en total, mínimo 4
  `[SUPUESTO]`. Con menos, el bloque no se estima.
- **Kriging de bloque:** discretización 3 × 3 × 2 (PLAN §6 M5). Covarianza `C(h) = meseta − γ(h)`
  con `variogram_value` de la 4.1; covarianza punto-bloque = promedio sobre los puntos de
  discretización; `C̄(V,V)` = promedio sobre los pares de puntos (como `kt3d` de GSLIB).
  OK con multiplicador de Lagrange; SK con la **media desagrupada** del dominio (celdas, con la
  celda que minimiza la media según `configs/eda.yaml`). Un mismo sistema da los dos.
- **Numba:** el núcleo (selección por octantes y sondajes, matrices, `solve`) va en una función
  `@njit(parallel=True)` sobre los bloques; la búsqueda de candidatos (KDTree) queda en SciPy,
  por lotes. En los tests corre sin compilar (`NUMBA_DISABLE_JIT=1` en `conftest.py`, para que la
  cobertura vea el código) y un test aparte lo compila en un subproceso y compara resultados.
- **Por bloque se guarda** además: muestras, octantes y sondajes usados, distancia media,
  multiplicador de Lagrange, **eficiencia de kriging** y **pendiente de regresión** (insumos del
  QKNA de la 4.3).
- **Validación contra librerías** (tests): OK puntual con vecindario global contra
  `pykrige.OrdinaryKriging3D` (estimación y varianza); OK y SK con anisotropía horizontal contra
  `gstools.krige.Ordinary` / `Simple`. Propiedades: pesos OK suman 1, varianza ≥ 0, kriging
  puntual exacto en un dato, SK lejos de los datos tiende a la media, bloque con discretización
  1 × 1 × 1 = kriging puntual.

## Salidas
- Gold `domain_cells` (3.2), `block_model` (i, j, k, x, y, z, dominio, `au_ppb_ok`, `_ok_var`,
  `au_ppb_sk`, `_sk_var` y los diagnósticos) y `block_model_summary` (por dominio: bloques,
  volumen, medias OK / SK, media de compósitos y desagrupada, media de SK usada, eficiencia y
  pendiente medias, estimaciones negativas). Parquet por `(i, j, k)` como dice ADR-006; el Zarr
  llega con las realizaciones de la Fase 5.
- `reports/estimacion.md` con método, parámetros y la tabla por dominio.
- Página web **"Estimación"**: plantas por cota y secciones N-S / E-O del modelo (OK, SK,
  varianza, eficiencia), con los compósitos de la franja encima.
- `make kriging` y assets Dagster.

## Pasos
1. `domain_cells` en la 3.2 (test primero).
2. `configs/kriging.yaml` + `KrigingConfig`.
3. `minetwin.block_model.grid` (grilla y dominio por bloque) y `minetwin.geostats.kriging`
   (búsqueda, núcleo numba, OK / SK); tests con pykrige y gstools.
4. `minetwin.geostats.kriging_io` (tablas, reporte, CLI) + assets + `make kriging`.
5. Página web y capturas; datos reales, `estado.md`, revisión y PR.
