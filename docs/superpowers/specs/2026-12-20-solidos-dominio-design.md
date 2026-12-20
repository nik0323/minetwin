# Diseño corto: tarea 3.2, sólidos de dominio por modelamiento implícito

Fecha: 2026-12-20. Tarea 3.2 del PLAN §10 (Fase 3) y §6 M2. Sin ronda de preguntas (el usuario pide
avanzar "con todo"): las decisiones son mías y van marcadas `[SUPUESTO]` donde corresponde.

## Intención
Los sondajes dicen qué roca hay **en el sondaje**; la estimación (Fase 4) necesita saber qué roca
hay **entre sondajes**. La tarea construye un sólido 3D por dominio de estimación (BX, SK, MB, QDP,
CL, NR de `configs/domains.yaml`), lo exporta a VTK (ParaView, Leapfrog, PyVista) y lo muestra como
capa del visor. Además mide qué tan bien predice el modelo la roca de sondajes que no vio.

**No-objetivos:** compósitos (3.3), modelo de bloques y kriging de indicadores (Fase 4), edición
manual de sólidos. **Anti-objetivo:** un sólido "bonito" sin medir su error.

## Decisiones
- **Distancia con signo a lo largo del sondaje.** Para cada muestra (punto medio de cada tramo de
  `intervals_merged` con litología) y cada dominio `d`: negativa si la muestra está en `d`, positiva
  si no; su valor absoluto es la distancia, a lo largo del sondaje, al contacto más cercano de `d`
  en ese sondaje (contacto = punto medio entre dos tramos contiguos de dominio distinto). Se trunca
  en ±`cap_m`; un sondaje sin contactos de `d` da ±`cap_m`. Es la forma estándar ("truncated signed
  distance") de llevar logueos a un campo continuo.
- **Interpolación RBF** (`scipy.interpolate.RBFInterpolator`) de cada campo, núcleo `linear` con
  `neighbors` vecinos y suavizado `[SUPUESTO, configs/solids.yaml]`. Con vecinos locales el costo es
  lineal en el número de muestras (~35 000) y se evita resolver un sistema denso. El suavizado
  elegido (50) es grande frente al núcleo: el campo queda cerca de un ajuste lineal local por
  mínimos cuadrados, que absorbe contactos ruidosos entre sondajes vecinos.
- **Partición sin traslapes.** En cada celda de una grilla regular gana el dominio de menor distancia
  interpolada. El sólido de `d` es la isosuperficie 0 de `f_d − min_{o≠d} f_o`, así que dos sólidos
  no se traslapan y juntos llenan el volumen modelado.
- **Volumen modelado:** celdas a menos de `mask_m` de alguna muestra `[SUPUESTO]`. Más lejos no hay
  información y no se dibuja nada (la serie de collares de Q12 queda como islas pequeñas).
- **Superficies:** marching cubes (`skimage.measure.marching_cubes`) sobre la grilla de `cell_m`
  `[SUPUESTO: 20 m]`, con un borde de relleno para que cada sólido quede cerrado, y suavizado de
  Taubin `[SUPUESTO: 10 pasadas]` para quitar el escalonado de las celdas (solo visual: volúmenes y
  validación salen de la partición en celdas).
- **Validación por plataformas (GroupKFold):** los sondajes se agrupan en plataformas (collares a
  `pad_m` o menos, de forma transitiva; 264 sondajes → 74 plataformas) y las plataformas se reparten
  en `folds` grupos al azar con semilla del proyecto; se ajusta sin un grupo y se predice el dominio
  en sus muestras. Agrupar solo por sondaje dejaba muestras casi coincidentes de sondajes en abanico
  a ambos lados y daba un acierto optimista (68.7 % frente a 60.5 %; revisión de la 3.2). Se
  reporta el acierto ponderado por largo y el balanceado (promedio por dominio), global y por
  dominio, frente a una línea base de vecino más cercano. La geología es compleja y el reporte lo
  dice tal cual.
- **VTK propio, sin PyVista.** El export es VTK legacy ASCII `POLYDATA` (vértices y triángulos), que
  leen ParaView, PyVista y Leapfrog. Escribirlo cuesta 40 líneas; PyVista + VTK pesan ~150 MB y el
  visor ya es Plotly (ADR-026). Va con lector propio para el test de ida y vuelta y para la web.
  ADR-027 registra esto y las dependencias nuevas (scipy, scikit-image).

## Salidas
- `data/03_gold/solids/<DOM>.vtk` (un sólido por dominio, coordenadas del proyecto en m / msnm).
- Tabla gold `domain_solids`: dominio, volumen (m³, por celdas), vértices, triángulos, metros de
  muestra, acierto con validación por plataformas y de la línea base.
- `reports/solidos.md` con método, parámetros, volúmenes y validación; lleva el aviso académico.
- Visor: control "Sólidos" (dominios de estimación; por defecto BX) que agrega cada sólido como
  malla semitransparente del color de su dominio, con el encuadre y los filtros de siempre.
- `make solids` y asset Dagster `domain_solids` (tabla + VTK + reporte).

## Pasos
1. `configs/solids.yaml` + `SolidsConfig`.
2. `minetwin.io.vtk` (malla, escritura y lectura) con tests.
3. `minetwin.geology.implicit` (puro): distancias con signo, grilla, campos, partición,
   superficies, validación por plataformas; con tests.
4. `minetwin.geology.solids_io` (tabla, VTK, reporte, CLI) + asset + `make solids`.
5. Capa en el visor (`minetwin.viz.solids` + página) con test de humo y capturas.
6. Datos reales, ADR-027, `estado.md`, revisión y PR.
