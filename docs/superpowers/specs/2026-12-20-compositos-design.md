# Diseño corto: tarea 3.3, compósitos por dominio

Fecha: 2026-12-20. Tarea 3.3 del PLAN §10 (Fase 3), §5.2 (`composites_{L}m`), §6 M3 y §9.3 (tests de
conservación de metal y de contactos). Sin ronda de preguntas (el usuario pide avanzar "con todo"):
las decisiones son mías y van marcadas `[SUPUESTO]` donde corresponde.

## Intención
La variografía y el kriging (Fase 4) necesitan muestras de **soporte parejo** (todas del mismo largo)
y **sin mezclar dominios**. Los compósitos reparten las muestras de cada tramo de dominio en piezas
de largo regular, con la ley ponderada por largo, sin perder ni inventar metal.

**No-objetivos:** variografía (Fase 4), compósitos por banco (no hay modelo de bancos aún), cambios en
los topes de ley (vienen de la EDA, 2.4). **Anti-objetivo:** compósitos que crucen un contacto de
dominio o que cambien el metal total.

## Decisiones
- **Dominio:** el de estimación (`configs/domains.yaml`, 3.1). Un **tramo de dominio** es una
  secuencia contigua de intervalos de `intervals_merged` del mismo dominio de estimación. Se corta
  en un cambio de dominio, en un tramo sin litología o en un hueco mayor que la tolerancia de silver.
  Ningún compósito cruza un contacto (test de propiedades con hypothesis).
- **Método "mejor ajuste":** un tramo de largo `T` se divide en `n = max(1, ⌊T / L + ½⌋)` (el medio redondea hacia arriba)
  compósitos iguales de largo `T / n`. No quedan residuos que descartar ni que pegar al compósito
  anterior: todo el metal entra y el largo de cada compósito es menor que `1.5 L`, y al menos
  `0.75 L` cuando el tramo da dos o más compósitos (un tramo corto da un solo compósito, de su
  largo). Es la opción "best fit" de Leapfrog / Datamine.
- **Ley:** promedio ponderado por el largo ensayado de cada intervalo dentro del compósito. Au
  censurado = `factor · DL` (igual que la EDA). Elementos: los de `configs/eda.yaml`.
- **Topes:** se aplican a las muestras antes de componer, con los topes efectivos por dominio
  litológico de la EDA (`grade_caps`). Cada compósito lleva la ley sin tope y con tope
  (`<elemento>_cap`) y `was_capped` si alguna muestra suya se topó.
- **Cobertura y largo:** `length_coverage` = largo con ensayo de Au / largo del compósito. Con
  menos de `min_coverage` `[SUPUESTO: 0.5]`, o con un largo menor que `min_length_fraction · L`
  `[SUPUESTO: 0.5]` (tramos cortos), el compósito queda con `estimable = False` (sus leyes se
  conservan, pero la Fase 4 no lo usa). Para Ag, As, Cu y Zn la cobertura se lee en
  `len_<elemento>`.
- **`n_samples`** cuenta muestras distintas (`sample_id`): una muestra partida en un contacto
  litológico entre dos litologías del mismo dominio de estimación cuenta una vez.
- **Largos:** `[SUPUESTO]` 2 m (moda del muestreo, PLAN M3) como principal, y 4 y 6 m para evaluar
  el efecto de soporte (n, media, CV y varianza por dominio).
- **Conservación de metal:** dos controles. (1) Por dominio y elemento, Σ ley·largo ensayado de los
  compósitos = Σ ley·largo de las muestras. (2) Independiente: el metal de cada compósito es la
  diferencia del metal acumulado a lo largo del sondaje entre sus bordes; detecta metal asignado al
  compósito equivocado, que (1) no ve. Si alguno falla, no se escribe nada; además hay un **check
  bloqueante de Dagster** sobre el compósito principal. Se informa el metal que queda fuera por
  estar en tramos sin litología.
- Los topes de la EDA son por litología: CL y MB mezclan topes distintos; el reporte lo lista
  para revisarlo en la Fase 4.

## Salidas
- Tablas gold `composites_2m`, `composites_4m`, `composites_6m` (esquema pandera): sondaje,
  desde, hasta, largo, punto medio 3D, dominio de estimación, leyes con y sin tope, `n_samples`,
  `length_coverage`, `was_capped`, `estimable`.
- Tabla gold `composite_stats` (largo × dominio × elemento) y `reports/compositos.md` con el
  efecto de soporte, el balance de metal y el aviso académico.
- `make composites` y asset Dagster con su check `conserva_metal`.

## Pasos
1. `configs/composites.yaml` + `CompositesConfig`.
2. `minetwin.drillholes.compositing` (puro): tramos de dominio, compósitos, topes, balance de
   metal; tests unitarios y de propiedades.
3. `compositing_io`: tablas, estadística, reporte, CLI, asset + check, `make composites`.
4. Datos reales, `estado.md`, revisión y PR.
