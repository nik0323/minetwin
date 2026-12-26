import type { T } from "./i18n.ts";
import type { CaseResult, Lever, LeverName, Params, Unit } from "./types.ts";

export const baseParams = (levers: Lever[]): Params =>
  Object.fromEntries(levers.map((l) => [l.name, l.value])) as Params;

const close = (a: number, b: number): boolean => Math.abs(a - b) < 1e-9;

/** Solo lo que cambia respecto del caso base: es lo que se le pide a la API y lo que va en la dirección. */
export function changes(params: Params, levers: Lever[]): Partial<Params> {
  return Object.fromEntries(levers.filter((l) => !close(params[l.name], l.value)).map((l) => [l.name, params[l.name]]));
}

/** Caso guardado en la dirección; ignora lo que no se entiende y respeta los límites. */
export function fromQuery(query: string, levers: Lever[]): Params {
  const found = new URLSearchParams(query), params = baseParams(levers);
  for (const l of levers) {
    const text = found.get(l.name), value = Number(text);
    if (text && Number.isFinite(value)) params[l.name] = Math.min(l.max, Math.max(l.min, value));
  }
  return params;
}

export function toQuery(params: Params, levers: Lever[]): string {
  const query = new URLSearchParams(Object.entries(changes(params, levers)).map(([k, v]) => [k, String(v)]));
  return query.size ? `?${query}` : "";
}

export interface Preset { label: string; set: Partial<Params> }

/** Casos armados. [SUPUESTO: cambios redondos, para comparar; no son pronósticos.] */
export function presets(t: T, levers: Lever[], lastPrice: number | null): Preset[] {
  const price = levers.find((l) => l.name === "price_usd_oz");
  const out: Preset[] = [{ label: t("Caso base"), set: {} }];
  if (lastPrice && price) out.push({ label: t("Último precio del oro"), set: { price_usd_oz: Math.min(price.max, Math.round(lastPrice / price.step) * price.step) } });
  out.push(
    { label: t("Costos 20 % más altos"), set: { cost_factor: 1.2 } },
    { label: t("10 % menos oro"), set: { metal_factor: 0.9 } },
  );
  if (price) out.push({ label: t("Todo sale peor"), set: { price_usd_oz: Math.round((price.value * 0.9) / price.step) * price.step, metal_factor: 0.95, cost_factor: 1.1, capex_factor: 1.15 } });
  return out;
}

/** Efecto de una palanca: valores probados (`from`, `to`) y el peor y el mejor resultado (USD). */
export interface Driver { name: LeverName; label: string; unit: Unit; from: number; to: number; better: number; worse: number }

/** Precio en que el resultado cruza cero, por interpolación entre los puntos calculados (USD/oz). */
export function crossing(points: { price: number; npv: number }[]): number | null {
  for (let i = 1; i < points.length; i++) {
    const a = points[i - 1]!, b = points[i]!;
    if (a.npv < 0 && b.npv >= 0) return a.price + ((b.price - a.price) * -a.npv) / (b.npv - a.npv);
  }
  return null;
}

export const value = (result: CaseResult): number | null => (result.feasible ? result.npv_usd : null);
