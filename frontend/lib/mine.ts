/** La mina año a año: qué se ve y cuánto va en cada momento. `at` son años desde el comienzo; 0 es hoy. */

/** Lo que se usa de cada año del plan. */
export interface Year { year: number; stage: string; rock_t: number; ore_t: number; recovered_ounces: number; cumulative_npv_usd: number }
export interface Moment { year: number; stage: string | null; rock_t: number; ounces: number; money_usd: number }

/** Acumulado hasta `at`; dentro de un año avanza parejo. */
export function moment(years: Year[], at: number): Moment {
  const done = Math.min(Math.floor(at), years.length), part = at - done, now = years[done], last = years[done - 1];
  const sum = (key: "rock_t" | "recovered_ounces") => years.slice(0, done).reduce((s, y) => s + y[key], 0) + (now ? now[key] * part : 0);
  const before = last?.cumulative_npv_usd ?? 0;
  const current = part > 0 ? now : last;
  return { year: current?.year ?? 0, stage: current?.stage ?? null, rock_t: sum("rock_t"), ounces: sum("recovered_ounces"), money_usd: now ? before + (now.cumulative_npv_usd - before) * part : before };
}

/** Entre qué columnas de `pit_years` está el fondo del rajo, y cuánto va de una a otra. −1 es el terreno intacto. */
export function floorAt(pitYears: number[], at: number): { from: number; to: number; part: number } {
  const first = pitYears[0] ?? 1, last = pitYears.length - 1, k = at - first;
  if (k <= -1) return { from: -1, to: -1, part: 0 };
  if (k >= last) return { from: last, to: last, part: 0 };
  const from = Math.floor(k);
  return { from, to: from + 1, part: k - from };
}
