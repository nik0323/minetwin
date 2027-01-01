import { num } from "./format.ts";
import type { T } from "./i18n.ts";

/** Contrato de `GET /grinding/results`. Tamaños en µm, recuperación en %, cambios de tonelaje y oro en fracción, leyes en g/t. */
export type Reading = "raw" | "month" | "week" | "main" | "day";
export interface Change { effect: number; low: number; high: number }
export interface SizeBin { size_um: number; recovery: number }
export interface GrindingTarget {
  /** Cambio de tamaño (%); negativo es más fino. */
  step: number; size_um: number; extra_kwh_t: number; throughput_change: number; recovery_gain: number; recovery_low: number; recovery_high: number;
  /** Cambio del oro por hora con el molino a plena potencia, y si le sobra. */
  gold_full: number; gold_spare: number;
  /** Ley en que el oro y la energía se compensan; nula si no existe. */
  breakeven_gpt: number | null;
}
export interface GrindingData {
  source: string; hours: number; weeks: number; finer: number; coverage: number; size_um: number; recovery: number;
  effects: (Change & { reading: Reading })[]; lags: (Change & { lag_h: number })[]; bins: { raw: SizeBin[]; main: SizeBin[] };
  work_index: number; feed_um: number; energy_usd_kwh: number; gold_usd_oz: number; targets: GrindingTarget[];
}

/** Qué conviene con ese tamaño. `full`: el molino ya usa toda su potencia. */
export function verdict(t: T, to: GrindingTarget, full: boolean): string {
  if (to.step === 0) return t("Es la molienda actual. Mueve el control para compararla con otra.");
  const finer = to.step < 0;
  if (full) {
    if (to.gold_full <= 0) return finer ? t("No conviene: lo que se pierde por tratar menos mineral supera lo que se gana en recuperación.") : t("No conviene: el tonelaje extra no compensa la recuperación que se pierde.");
    return finer ? t("Conviene: la recuperación compensa el menor tonelaje.") : t("Rinde más oro por hora, pero solo si la flotación y lo que sigue aguantan ese tonelaje.");
  }
  if (to.breakeven_gpt === null) return finer ? t("No conviene: gasta más energía y no recupera más oro.") : t("Conviene: ahorra energía y no se pierde oro.");
  const grade = num(to.breakeven_gpt, 1);
  return finer ? t("Conviene con leyes sobre {0} g/t: ahí el oro adicional paga la energía.", grade) : t("Conviene solo con leyes bajo {0} g/t: sobre esa, el oro perdido vale más que la energía ahorrada.", grade);
}
