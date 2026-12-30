import type { Assumption, Distribution } from "./types.ts";
import { msg, type Msg } from "./i18n.ts";

/** Contrato de `GET /scene`: metros desde `origin`; leyes en g/t; onzas y toneladas sin escalar. */
export interface SceneInfo {
  origin: [number, number, number];
  bounds: [[number, number], [number, number], [number, number]];
  grid: [number, number];
  solids: string[];
  /** Rocas del modelo; la posición es su código en la capa `model`. */
  domains: string[];
  layers: Record<string, { rows: number; version: string }>;
  facts: {
    holes: number; holes_used: number; holes_shown: number; metres: number; cutoff_gpt: number;
    grade_gpt: Record<string, number>; ounces: { p10: number; p50: number; p90: number }; inferred_share: number;
    plan: { ore_t: number; au_gpt: number; strip_ratio: number; operating_years: number };
    /** Años en que se mueve roca: las columnas de la capa `pit_years`. */
    pit_years: number[];
  };
}
export interface JourneyData { scene: SceneInfo; risk: Distribution; slope: Assumption | null; rate: Assumption | null }

/** Rocas del yacimiento. Colores comprobados sobre el fondo oscuro, también para daltonismo. */
export const DOMAINS: Record<string, { name: Msg; plain: Msg; color: string }> = {
  BX: { name: msg("Brecha"), plain: msg("roca fracturada y vuelta a cementar"), color: "#E0553F" },
  SK: { name: msg("Skarn"), plain: msg("mármol transformado por fluidos calientes"), color: "#1FA884" },
  MB: { name: msg("Mármol"), plain: msg("caliza recristalizada por el calor"), color: "#3D8FE8" },
  QDP: { name: msg("Pórfido"), plain: msg("roca que subió fundida y trajo el calor"), color: "#D070B8" },
};

type Rgb = [number, number, number];
const STOPS: [number, Rgb][] = [[0.1, [108, 112, 146]], [0.5, [146, 122, 142]], [2, [219, 160, 136]], [10, [255, 240, 226]]];

/** Tramos sin ensayo: fuera de la escala, para no confundirlos con roca sin oro. */
export const NO_ASSAY: Rgb = [62 / 255, 134 / 255, 136 / 255];

/** Ley de oro (g/t) a color, en escala logarítmica entre 0.1 y 10. Canales de 0 a 1 (sRGB). */
export function gradeColor(gpt: number): Rgb {
  const v = Math.log(Math.min(10, Math.max(0.1, gpt)));
  for (let i = 1; i < STOPS.length; i++) {
    const [a, from] = STOPS[i - 1]!, [b, to] = STOPS[i]!;
    if (v <= Math.log(b) + 1e-9) {
      const t = (v - Math.log(a)) / (Math.log(b) - Math.log(a));
      return from.map((c, k) => (c + (to[k]! - c) * t) / 255) as Rgb;
    }
  }
  return STOPS[STOPS.length - 1]![1].map((c) => c / 255) as Rgb;
}
export const GRADE_CSS = `linear-gradient(90deg, ${STOPS.map(([g, c]) => `rgb(${c}) ${(Math.log(g / 0.1) / Math.log(100)) * 100}%`).join(", ")})`;

type Vec = [number, number, number];
const dot = (a: Vec, b: Vec): number => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const unit = (a: Vec): Vec => { const n = Math.hypot(...a) || 1; return [a[0] / n, a[1] / n, a[2] / n]; };

/**
 * Encuadre de una caja: hacia qué punto mirar y a qué distancia (m) para que se vea entera y centrada.
 * `from`: dirección desde la caja hacia la cámara. `fov`: ángulo vertical (°). `aspect`: ancho entre alto.
 * `fill`: parte de la vista que puede ocupar.
 */
export function frameBox(from: Vec, bounds: SceneInfo["bounds"], fov: number, aspect: number, fill: number): { to: Vec; distance: number } {
  const ahead = unit([-from[0], -from[1], -from[2]]), right = unit([ahead[1], -ahead[0], 0]);
  const up: Vec = [right[1] * ahead[2], -right[0] * ahead[2], right[0] * ahead[1] - right[1] * ahead[0]];
  const tall = Math.tan((fov * Math.PI) / 360) * fill, middle = bounds.map(([a, b]) => (a + b) / 2) as Vec;
  // En cada eje de la pantalla mandan dos esquinas, una por lado; el centro se corre hasta que pesan igual.
  const axis = (along: Vec, half: number) => {
    let more = -Infinity, less = -Infinity;
    for (const x of bounds[0]) for (const y of bounds[1]) for (const z of bounds[2]) {
      const q: Vec = [x - middle[0], y - middle[1], z - middle[2]], side = dot(q, along) / half, depth = dot(q, ahead);
      more = Math.max(more, side - depth); less = Math.max(less, -side - depth);
    }
    return { distance: (more + less) / 2, shift: (half * (more - less)) / 2 };
  };
  const h = axis(right, tall * aspect), v = axis(up, tall);
  const to = middle.map((m, k) => m + right[k]! * h.shift + up[k]! * v.shift) as Vec;
  return { to, distance: Math.max(h.distance, v.distance) };
}

/** Coordenadas redondas dentro de un eje, medidas desde el origen de la escena (m). */
export function coordinates([low, high]: [number, number], origin: number, step: number): number[] {
  const out: number[] = [];
  for (let v = Math.ceil((low + origin) / step) * step; v <= high + origin; v += step) out.push(v - origin);
  return out;
}

/** `density`: proporción de casos por tramo original; con ella se comparan barras de distinto ancho. */
export interface Bin { low: number; high: number; share: number; density: number }
/** Junta los tramos del VAN de a `size`: así las barras se leen también en un celular. */
export function groupBins(bins: Distribution["bins"], size: number): Bin[] {
  const total = bins.filter((b) => b.risk === "total"), out: Bin[] = [];
  for (let i = 0; i < total.length; i += size) {
    const part = total.slice(i, i + size);
    const share = part.reduce((s, b) => s + b.share, 0);
    out.push({ low: part[0]!.low_usd, high: part[part.length - 1]!.high_usd, share, density: share / part.length });
  }
  return out;
}
