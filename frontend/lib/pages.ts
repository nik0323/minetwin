import type { SceneInfo } from "./scene.ts";

/** Contratos de `GET /pages/*`. Leyes en g/t, tonelajes en t, oro en oz, dinero en USD, distancias en m. */
export interface Rock { domain: string; n: number; metres: number; mean_gpt: number; cv: number; p10_gpt: number; p25_gpt: number; p50_gpt: number; p75_gpt: number; p90_gpt: number; max_gpt: number }
export interface Contact {
  pair: string; domain_a: string; domain_b: string; n_contacts: number; kind: "duro" | "blando"; near_a_gpt: number; near_b_gpt: number; far_a_gpt: number; far_b_gpt: number;
  profile: { domain: string; distance_m: number; au_gpt: number; metres: number }[];
}
export interface RocksData { rocks: Rock[]; contacts: Contact[] }

export type Axis = "x" | "y" | "z";
export interface ValidationData {
  bias: { domain: string; ok_mean: number; nn_mean: number; difference: number; difference_low: number; difference_high: number }[];
  skill: { domain: string; scheme: "hole" | "pad"; n: number; skill: number }[];
  swaths: { domain: string; axis: Axis; band_center: number; blocks: number; ok_mean: number; nn_mean: number; composite_mean: number | null }[];
  simulation: { domain: string; realizations: number; ns_mean: number; ns_variance: number; variogram_error: number }[];
}
export interface EstimateData extends ValidationData { scene: SceneInfo }

type Case = "p10" | "p50" | "p90" | "ok";
export type CurvePoint = { domain: string; cutoff_gpt: number } & Record<`tonnes_${Case}` | `ounces_${Case}`, number> & Record<`grade_gpt_${Case}`, number | null>;
export interface ResourcesData {
  cutoff_gpt: number;
  /** Parte del oro contado que queda sobre el terreno interpolado (0-1). */
  above_terrain: number;
  curve: CurvePoint[]; categories: { category: string; cutoff_gpt: number; tonnes_p50: number; ounces_p50: number }[];
  arsenic: { as_from_ppm: number; as_to_ppm: number | null; ounces: number; recovered_ounces: number }[];
  recovery: { cutoff_gpt: number; recovered_ounces_ok: number; recovery_ok: number | null }[];
  slopes: { slope_per_decade: number; current: boolean; recovered_ounces_ok: number }[];
}
export interface Nested { revenue_factor: number; price_usd_oz: number; total_t: number; ore_t: number; strip_ratio: number; recovered_ounces: number; value_usd: number; npv_plan_usd: number | null; phase: number }
export interface MineYear { year: number; stage: string; rock_t: number; ore_t: number; au_gpt: number | null; recovered_ounces: number; recovered_ounces_p10: number; recovered_ounces_p90: number }
export interface MineData {
  nested: Nested[]; years: MineYear[];
  scenarios: { scenario: string; total_t: number; ore_t_pit: number; value_usd: number; max_depth_m: number; ore_t_plan: number; recovered_ounces: number; npv_usd: number; irr: number | null; negative_share: number; npv_grade_p50_usd: number }[];
}
export interface PricesData {
  base_usd_oz: number; months: [string, number][]; means: Record<string, number>; check: { months: number; first: string; last: string; median: number; worst: number; worst_month: string };
  sources: { name: string; role: string; citation: string; url: string }[];
}

/** Columnas de la capa `model` y en qué posición van. */
export const COL = { x: 0, y: 1, z: 2, domain: 3, ok: 4, p10: 5, p50: 6, p90: 7, prob: 8, classified: 9 } as const;
export const MODEL_WIDTH = 10;

/** Posiciones distintas de las celdas en un eje, ordenadas (m desde el origen). */
export function planes(model: Float32Array, axis: Axis): number[] {
  const found = new Set<number>();
  for (let i = COL[axis]; i < model.length; i += MODEL_WIDTH) found.add(Math.round(model[i]! * 10) / 10);
  return [...found].sort((a, b) => a - b);
}
/** Filas de la capa que caen en un plano. */
export function onPlane(model: Float32Array, axis: Axis, at: number): number[] {
  const out: number[] = [];
  for (let i = 0; i < model.length; i += MODEL_WIDTH) if (Math.abs(model[i + COL[axis]]! - at) < 1) out.push(i);
  return out;
}
/** Rocas en que la diferencia no cabe en el azar del muestreo, y las que sí. */
export function biased(rows: ValidationData["bias"]) {
  const sure = (r: ValidationData["bias"][number]) => r.difference_low > 0 || r.difference_high < 0;
  return { out: rows.filter(sure), within: rows.filter((r) => !sure(r)) };
}
/** Rocas en que el modelo casi no gana, o pierde, frente a decir el promedio al esconder la plataforma. */
export const unreliable = (rows: ValidationData["skill"]): string[] => rows.filter((r) => r.scheme === "pad" && r.skill < 0.02).map((r) => r.domain);

/** Precios desde los últimos `years` años; 0 = todos. */
export const lastYears = (months: [string, number][], years: number): [string, number][] => (years === 0 ? months : months.slice(-12 * years));
