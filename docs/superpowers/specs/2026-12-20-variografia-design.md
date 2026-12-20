# Diseño corto: tarea 4.1, variografía propia y validación contra scikit-gstat

Fecha: 2026-12-20. Tarea 4.1 del PLAN §10 (Fase 4), §6 M4, §7 (página 5) y §9.3 (validación contra
librerías); ADR-011 (geoestadística propia). Sin ronda de preguntas (el usuario pide avanzar "con
todo"): las decisiones son mías y van marcadas `[SUPUESTO]` donde corresponde.

## Intención
El kriging (4.2) y la simulación (Fase 5) necesitan, por dominio, un **modelo de variograma**: cuánto
se parecen dos leyes según la distancia y la dirección que las separa. La tarea calcula los
variogramas experimentales con código propio, ajusta modelos anidados con anisotropía, los valida
contra scikit-gstat y los muestra en una página web para revisarlos.

**No-objetivos:** kriging (4.2), validación cruzada del modelo (4.3), indicadores (4.4).
**Anti-objetivo:** un modelo ajustado "a ojo" sin la evidencia experimental al lado.

## Decisiones
- **Datos:** `composites_2m` estimables, por dominio de estimación. Dominios con al menos
  `min_samples` compósitos `[SUPUESTO: 300]` (queda fuera NR, con 64).
- **Variables:** Au con tope (`au_ppb_cap`, para el kriging) y sus **normal scores**
  (`au_ppb_cap_ns`, para la SGS de la Fase 5). La transformación normal es por rangos, dentro de
  cada dominio. Hasta 60 % de los compósitos de un dominio está en el límite de detección: los
  empates se desarman al azar con semilla (*despiking*), si no los puntajes quedan con varianza
  bajo 1 y el variograma se parece al de un indicador.
- **Variograma experimental (Matheron)** sobre los pares a menos de `max_lag_m` `[SUPUESTO: 200 m]`
  (`scipy.spatial.KDTree.query_pairs`), en clases de `lag_m` `[SUPUESTO: 10 m]`. Direcciones al
  estilo GSLIB: azimut, inclinación, tolerancia angular y ancho de banda (horizontal y vertical).
  Se guarda γ, número de pares y distancia media por clase.
- **Pepita** con el variograma a lo largo del sondaje (pares del mismo sondaje, clases de 2 m
  hasta 40 m): es el que mejor ve la escala corta.
- **Direcciones principales** `[SUPUESTO: anisotropía con eje vertical]`: con el **mapa de
  variograma horizontal** (pares casi horizontales, celdas de 20 m) y variogramas cada 15° de azimut,
  la dirección mayor es la de menor γ medio en las primeras clases (más continuidad); la menor es la
  perpendicular horizontal y la tercera es la vertical.
- **Modelo:** pepita + dos estructuras esféricas `[SUPUESTO]` con anisotropía geométrica (alcances
  mayor, menor y vertical por estructura, rotación por azimut). Ajuste por **mínimos cuadrados
  ponderados** (pesos de Cressie, `N(h) / γ_modelo(h)²`) con `scipy.optimize.least_squares` y
  límites, conjunto en las tres direcciones, con la pepita fija del variograma a lo largo del
  sondaje (clases centradas en múltiplos de 2 m). La meseta total queda entre 0.8 y 1.2 veces
  la varianza `[SUPUESTO]`; la razón menor / mayor es ≤ 1; una dirección con menos de 3 clases
  útiles toma el alcance mayor (isotropía en ese eje) y el reporte lo avisa, igual que pepitas en
  una cota, alcances en el tope o el mínimo y ajustes pobres. La función `variogram_value` evalúa el modelo en vectores 3D con la rotación GSLIB
  (azimut, inclinación, cabeceo): la usará el kriging.
- **Validación contra librerías** (tests): el variograma omnidireccional propio coincide con
  `skgstat.Variogram` (Matheron, mismas clases) en datos al azar; las direcciones, con una
  implementación de fuerza bruta O(n²); el modelo anisótropo, con `gstools` para inclinación y
  cabeceo 0 (los modelos de esta tarea son así; gstools usa otra convención de ángulos para
  rotaciones 3D, que queda sin validar contra librería).
- **Numba:** no hace falta aún; los pares salen de un KDTree y γ se acumula con `np.bincount`
  (MB, el dominio más grande, tiene ~20 millones de pares a 200 m).

## Salidas
- Tablas gold `variogram_experimental` (dominio × variable × dirección × clase),
  `variogram_maps` (mapa horizontal), `variogram_azimuths` (búsqueda de la dirección mayor) y
  `variogram_models` (PLAN §5.2: pepita, estructuras en JSON con sill, alcances y ángulos;
  varianza, n, meseta / varianza, error de ajuste, fracción empatada y pares mínimos).
- `reports/variografia.md` con el método, los modelos y la comparación sill / varianza.
- Página web **"Variografía"**: dominio y variable; variogramas experimentales por dirección con el
  modelo ajustado encima y el mapa de variograma; mismo sistema visual de la web.
- `make variography` y asset Dagster.

## Pasos
1. `configs/variography.yaml` + `VariographyConfig`.
2. `minetwin.geostats.variography` (puro): normal scores, pares, experimental direccional,
   a lo largo del sondaje, mapa, modelo y ajuste; tests (incluido scikit-gstat).
3. `variography_io` (tablas, reporte, CLI) + asset + `make variography`.
4. Página web (`minetwin.viz.variography`) con test de humo y capturas.
5. Datos reales, `estado.md`, revisión y PR.
