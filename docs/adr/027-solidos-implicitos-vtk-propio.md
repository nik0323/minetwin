# ADR-027: Sólidos de dominio con RBF de distancia con signo, scipy + scikit-image y VTK propio
Fecha: 2026-12-20   Estado: aceptado

## Contexto
La tarea 3.2 pide sólidos 3D de los dominios de estimación, su export a VTK y una capa en el visor.
El PLAN (§6 M2) propone RBF de distancia con signo y marching cubes con `skimage`/PyVista. El
visor es Plotly (ADR-026), no stpyvista. Hasta ahora el proyecto no dependía de SciPy.

## Decisión
- **Modelo:** distancia con signo a lo largo del sondaje (truncada en `cap_m`), interpolada con
  `scipy.interpolate.RBFInterpolator` local (`neighbors`), partición por mínima distancia (los
  sólidos no se traslapan) y máscara de distancia a las muestras. Parámetros en
  `configs/solids.yaml`.
- **Superficies:** `skimage.measure.marching_cubes` con borde de relleno (sólidos cerrados) y
  suavizado de Taubin propio (solo visual).
- **Validación:** GroupKFold por plataforma (sondajes con collares a menos de `pad_m`; por sondaje
  la validación era optimista porque los sondajes en abanico comparten collar), con acierto
  ponderado por metros y balanceado por dominio, contra la línea base de vecino más cercano, en la tabla
  gold `domain_solids` y en `reports/solidos.md`.
- **VTK:** escritor y lector propios de VTK legacy ASCII `POLYDATA` (`minetwin.io.vtk`), sin
  PyVista/VTK. El visor dibuja las mallas con Plotly `Mesh3d`.
- Dependencias nuevas: `scipy`, `scikit-image` (núcleo) y `scipy-stubs` (dev). mypy no exige tipos
  a las llamadas de scikit-image (`untyped_calls_exclude`).

## Alternativas consideradas
- **Kriging de indicadores de dominio:** más geoestadístico, pero necesita variogramas por
  indicador (Fase 4). Queda como comparación futura.
- **RBF global (sin vecinos):** sistema denso de ~35 000 × 35 000; inviable en memoria y tiempo.
- **PyVista para marching cubes y VTK:** ~150 MB de dependencias para escribir un formato de texto
  simple, y el visor no lo usa.

## Consecuencias (positivas / negativas)
- (+) Un `make solids` de ~10 s; los VTK se abren en ParaView, PyVista o Leapfrog.
- (+) El error del modelo queda medido y publicado (acierto por plataformas frente a vecino
  cercano: 60.5 % frente a 53.4 % por metros, empate en el promedio por dominio).
- (−) BX y SK, los dominios mineralizados, se reproducen mal entre plataformas (20 % y 17 % de sus
  metros): los sólidos sirven para visualizar y como envolvente, no como borde duro exacto.
- (−) El lector VTK solo entiende lo que escribe el proyecto (ASCII, triángulos).
- (−) La distancia se mide a lo largo del sondaje, no en 3D: en sondajes casi paralelos al contacto
  sobreestima la distancia. Lo absorbe el truncamiento; un campo 3D exacto queda pendiente.
- (−) Plotly con mallas de ~60 000 triángulos (MB) sigue siendo fluido, pero agrega peso a la
  escena; por eso solo BX viene encendido.
