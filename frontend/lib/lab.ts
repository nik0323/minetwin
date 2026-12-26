import { msg, type Msg } from "./i18n.ts";
/** Contratos de `GET /ml/results`, `GET /plant/results` y `GET /ml/models`. Leyes en g/t, sílice en %. */
export type Scheme = "random" | "hole" | "pad" | "block";
export interface R2Score { model: string; scheme: Scheme; mean: number; low: number; high: number }
/** Desde y hasta (m); Au ensayado, P10, P50 y P90 (g/t). */
export type HoleRow = [number, number, number, number, number, number];
export interface MlData {
  models: Record<string, string>; block_m: number; r2: R2Score[]; far: { buffer_m: number; r2: number; control: number }[];
  coverage: number; spread: number; importance: { feature: string; factor: number }[]; holes: { hole_id: string; rows: HoleRow[] }[];
  domain_accuracy: { scheme: Scheme; accuracy: number; balanced_accuracy: number }[];
  confusion: { logged: string; predicted: string; n: number; share: number }[];
  review: { hole_id: string; depth_from: number; depth_to: number; length_m: number; logged: string; predicted: string; probability: number }[];
  review_share: number; detection: { error: string; recall: number; auc: number }[];
  rare: { hole_id: string; depth_from: number; domain: string; element: string; times_neighbors: number; au_gpt: number | null; as_ppm: number | null }[];
}
export interface Served {
  version: number;
  domains: { domain: string; composites: number; rock_types: string[]; elements: { element: string; min_ppm: number; typical_ppm: number; max_ppm: number }[] }[];
}
export interface Prediction { au_gpt: number; p10_gpt: number; p90_gpt: number; domain_bias: number; warnings: string[] }

/** Hora (ms, UTC), sílice, predicción, P10, P90 (%), y si el ensayo es válido. */
export type Hour = [number, number | null, number | null, number | null, number | null, boolean];
export interface PlantModel { model: string; name: string; r2: number; mae: number }
export interface PlantData {
  source: string; delay_h: number; hours: Hour[]; models: PlantModel[]; leaks: PlantModel[]; delays: { delay_h: number; model: number; last: number }[];
  coverage: number; tested: number; monthly: { month: string; n: number; silica: number; rmse: number; rmse_last: number; coverage: number }[];
  drift: { sensors: number; test: [number, number] | null; control: [number, number] | null; new: string[] };
}

export const SCHEMES: Record<Scheme, { name: Msg; plain: Msg }> = {
  random: { name: msg("Al azar"), plain: msg("Se esconden muestras sueltas. La vecina, casi idéntica, queda a la vista: es hacer trampa sin querer.") },
  hole: { name: msg("Un sondaje"), plain: msg("Se esconde un sondaje entero. Los de su misma plataforma siguen a la vista.") },
  pad: { name: msg("Una plataforma"), plain: msg("Se esconden todos los sondajes que parten del mismo lugar.") },
  block: { name: msg("Una zona"), plain: msg("Se esconde un bloque completo de terreno. Es lo más parecido a predecir donde no se ha perforado.") },
};
export const score = (data: MlData, model: string, scheme: Scheme): R2Score | undefined => data.r2.find((r) => r.model === model && r.scheme === scheme);

/** Tramos continuos: se corta donde faltan más de `gap` metros. */
export function runs(rows: HoleRow[], gap = 0.5): HoleRow[][] {
  const out: HoleRow[][] = [];
  for (const row of rows) {
    const last = out[out.length - 1], before = last?.[last.length - 1];
    if (last && before && row[0] - before[1] <= gap) last.push(row); else out.push([row]);
  }
  return out;
}

/** Posición de 0 a 100 en una escala logarítmica, y su inversa. Con mínimo cero parte de un milésimo del máximo. */
const floor = (min: number, max: number): number => (min > 0 ? min : max / 1000);
export const toSlider = (value: number, min: number, max: number): number => {
  const low = Math.log(floor(min, max));
  return (100 * (Math.log(Math.max(value, floor(min, max))) - low)) / (Math.log(max) - low);
};
export const fromSlider = (at: number, min: number, max: number): number => {
  const low = Math.log(floor(min, max));
  return Math.exp(low + (at / 100) * (Math.log(max) - low));
};
/** Dos o tres cifras significativas: una ley baja no debe leerse como cero. */
export const short = (value: number): string => (value === 0 ? "0" : Number(value.toPrecision(value < 100 ? 2 : 3)).toLocaleString("en-US").replace(/,/g, "\u00a0"));
