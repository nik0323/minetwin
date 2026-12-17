# Diseño corto: tarea 2.6, primer visor 3D

Fecha: 2026-12-17. Tarea 2.6 del PLAN §10 (Fase 2): "Primer visor 3D (Streamlit + stpyvista):
trazas coloreadas por Au, filtros. Primera demo pública". DoD de la fase: "se ven los sondajes en
3D en la web". El usuario pidió avanzar sin ronda de preguntas, con una prioridad explícita: **tiene
que verse bonito y profesional**.

## Intención
La primera página pública del proyecto. Quien entra (geólogo, profesor, reclutador) debe poder
recorrer los 264 sondajes en 3D, ver de un vistazo dónde está la ley de oro y leer cualquier
sondaje como un registro de testigo (litología y ley contra profundidad).

**No-objetivos:** sólidos de dominio, modelo de bloques, pit, secciones (fases 3–6); despliegue en
un servidor público (se deja listo y se pide confirmación antes de publicar).
**Anti-objetivos:** un dashboard genérico de tarjetas; colores que no codifiquen nada; una página
que tarde en cargar.

## Decisiones (mías; el usuario delegó el cómo)
- **Plotly `Scatter3d` en vez de stpyvista** para el 3D (ADR-026, actualiza ADR-015). WebGL en el
  navegador, sin VTK ni render fuera de pantalla en el servidor (stpyvista necesita OSMesa/Xvfb en
  un host sin pantalla, lo que es frágil en Hugging Face Spaces o Render). Además trae tooltips por
  tramo y comparte tema con el resto de las páginas Plotly. stpyvista queda para el modelo de
  bloques si hace falta.
- **Streamlit 1.68 multipágina** en `web/` (`st.navigation`), tema propio en
  `web/.streamlit/config.toml` y fuentes servidas desde `web/static/` (archivos OFL, sin CDN).
- La lógica va en `src/minetwin/viz/` (pura y testeada); `web/` solo importa y orquesta.
- Tabla gold nueva, `viewer_segments` (un tramo por fila, con sus dos extremos en 3D), escrita por
  el pipeline (asset Dagster). La web solo lee Parquet.
- Dependencias en un grupo `web` (streamlit, plotly); servicio `web` en docker compose
  (127.0.0.1:8501); `make web`.

## Sistema visual
Tema: los sondajes de exploración se registran en una bandeja de testigo bajo luz de galpón; la ley
alta "brilla" como oro sobre roca oscura. Una sola cosa memorable: **la ley de Au encendiéndose en
dorado sobre el basalto**. Todo lo demás queda callado.

**Color** (oscuro sobrio, PLAN §7):

| Token | Hex | Uso |
|---|---|---|
| `basalt` | `#1E2528` | fondo de la app y de la escena 3D (gris azulado de roca húmeda, no negro) |
| `core_tray` | `#273034` | barra lateral y paneles |
| `bench` | `#3A464B` | grilla, bordes, separadores |
| `logsheet` | `#E8E3D6` | texto principal (papel de la planilla de logueo) |
| `pencil` | `#A3ABAD` | texto secundario, ejes |
| `limonite` | `#D19A3B` | acento de interacción (selección, foco); ocre de oxidación (gossan) |

- **Ley de Au (secuencial, un solo tono):** escala log de 0.01 a 10 g/t que va de gris roca a oro
  luminoso: `#3E4A50 → #6E6A4C → #A4843E → #D19A3B → #F2C44F → #FFE9A3`. La ley baja se funde con
  el fondo y la alta se enciende. Bajo el límite de detección: `#4A5357`.
- **Dominios (categórico, 8):** los ocho tonos de la paleta validada de referencia (pasos de modo
  oscuro), en orden fijo por código de dominio (1 Coarse-clastic … 8 N.R), nunca reciclados. En 3D se
  superponen más de tres a la vez, así que la identidad va también por la leyenda (con clic para
  aislar) y el tooltip.

**Tipografía:** Barlow (OFL, de Jeremy Tribby, inspirada en la señalética vial de California:
técnica e industrial, apta para minería), 400/500/600, con cifras tabulares en los números. Los
títulos usan Barlow Semi Condensed 600. Escala sobre 16 px: 13 / 16 / 20 / 26 / 34.

**Composición:** alineada a la izquierda; el lienzo 3D es el protagonista.
```
┌ barra lateral ─────┬─ Visor de sondajes ───────────────────────────────────────┐
│ Colorear por       │                                                              │
│ (Ley Au | Dominio) │   escena 3D (≈ 70 % del alto)               escala de ley  │
│ Campañas           │                                                              │
│ Dominios           │                                                              │
│ Ley mínima Au      ├──────────────────────────────────────────────────────────────┤
│ Sondaje a leer     │ Sondajes  Metros ensayados  Metros ≥ corte  Au ponderado   │ franja
│                    ├──────────────────────────────────────────────────────────────┤
│ aviso académico    │ Registro de <sondaje>: columna litológica │ Au (log) vs prof.│
└────────────────────┴──────────────────────────────────────────────────────────────┘
```
- La franja de cifras es una fila de texto (valor y rótulo), no tarjetas.
- **Registro del sondaje:** dos paneles con la profundidad hacia abajo: columna de dominios
  (bloques de color, como una bandeja de testigo) y ley de Au en escalones sobre eje log.
- Aviso "Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235" en todas
  las páginas.
- Nada de rótulos en mayúsculas, puntos medios entre metadatos ni tipografía monoespaciada para
  datos.

**Revisión contra clichés:** el fondo oscuro con un solo acento brillante es un cliché, pero aquí
el fondo es gris basalto, no negro, y el brillo no es decorativo: lo lleva la escala de ley. El
ocre del acento viene del tema (limonita, oro) y se usa solo en interacción. Descarté una portada
con una cifra grande y su rótulo: la portada es el propio visor.

## Pasos
1. `viz.theme` (tokens, escalas, plantilla Plotly) y `viz.drillholes3d` (tabla de tramos,
   filtros, figura 3D, registro del sondaje, resumen), con tests.
2. `viewer_segments` (gold) + asset + `make viewer`.
3. App Streamlit (`web/`), tema, fuentes, `make web`, test de humo con `AppTest`.
4. Docker (servicio `web`), ADR-026, revisión visual con capturas de pantalla, `estado.md`.
