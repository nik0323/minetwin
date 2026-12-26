import type { Distribution } from "./types.ts";

/** Contrato de `GET /scene`: metros desde `origin`; leyes en g/t; onzas y toneladas sin escalar. */
export interface SceneInfo {
  origin: [number, number, number];
  bounds: [[number, number], [number, number], [number, number]];
  grid: [number, number];
  solids: string[];
  layers: Record<string, { rows: number; version: string }>;
  facts: {
    holes: number; holes_shown: number; metres: number; cutoff_gpt: number;
    grade_gpt: Record<string, number>; ounces: { p10: number; p50: number; p90: number };
    plan: { ore_t: number; au_gpt: number; strip_ratio: number; operating_years: number };
  };
}
export interface JourneyData { scene: SceneInfo; risk: Distribution }

/** Rocas del yacimiento. Colores comprobados sobre el fondo oscuro, también para daltonismo. */
export const DOMAINS: Record<string, { name: string; plain: string; color: string }> = {
  BX: { name: "Brecha", plain: "roca fracturada y vuelta a cementar", color: "#E0553F" },
  SK: { name: "Skarn", plain: "mármol transformado por fluidos calientes", color: "#1FA884" },
  MB: { name: "Mármol", plain: "caliza recristalizada por el calor", color: "#3D8FE8" },
  QDP: { name: "Pórfido", plain: "roca que subió fundida y trajo el calor", color: "#D070B8" },
};

type Rgb = [number, number, number];
const STOPS: [number, Rgb][] = [[0.1, [70, 92, 97]], [0.5, [128, 108, 62]], [2, [222, 160, 38]], [10, [255, 229, 150]]];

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

/** Coordenadas redondas dentro de un eje, medidas desde el origen de la escena (m). */
export function coordinates([low, high]: [number, number], origin: number, step: number): number[] {
  const out: number[] = [];
  for (let v = Math.ceil((low + origin) / step) * step; v <= high + origin; v += step) out.push(v - origin);
  return out;
}

export interface Bin { low: number; high: number; share: number }
/** Junta los tramos del VAN de a `size`: así las barras se leen también en un celular. */
export function groupBins(bins: Distribution["bins"], size: number): Bin[] {
  const total = bins.filter((b) => b.risk === "total"), out: Bin[] = [];
  for (let i = 0; i < total.length; i += size) {
    const part = total.slice(i, i + size);
    out.push({ low: part[0]!.low_usd, high: part[part.length - 1]!.high_usd, share: part.reduce((s, b) => s + b.share, 0) });
  }
  return out;
}
