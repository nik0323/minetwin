import { amount, num } from "./format.ts";
import type { T } from "./i18n.ts";
import type { CaseResult, Params } from "./types.ts";

export type Level = "bien" | "atencion" | "problema";
export interface Finding { level: Level; title: string; text: string }

// [SUPUESTO: umbrales para avisar, no criterios de inversión.]
export const LIMITS = { thinReturn: 0.05, slowPayback: 7, shortLife: 8, closePrice: 0.1 };

interface Context {
  params: Params;
  breakeven: number | null;
  lastPrice: number | null;
  /** Fracción de los escenarios simulados que pierde; solo vale para el caso base. */
  lossShare: number | null;
  /** VAN si el mineral con mucho arsénico no se puede vender (USD); solo vale para el caso base. */
  unsold: number | null;
}

/** Lo que conviene mirar de un caso, de lo más grave a lo menos grave. */
export function findings(t: T, result: CaseResult, { params, breakeven, lastPrice, lossShare, unsold }: Context): Finding[] {
  if (!result.feasible) {
    return [{ level: "problema", title: t("No hay mina"), text: t("Con estos supuestos, ninguna parte del yacimiento paga lo que cuesta procesarla.") }];
  }
  const out: Finding[] = [], price = params.price_usd_oz, rate = params.discount_rate;
  // Sin descontar: ¿lo vendido paga al menos lo gastado?
  const kept = result.years.reduce((sum, y) => sum + y.cash_usd, 0);
  if (result.npv_usd < 0 && kept < 0) {
    out.push({ level: "problema", title: t("El proyecto pierde"), text: t("Lo que se vende no alcanza a pagar la inversión y los costos. La diferencia es de {0} de hoy.", amount(t, result.npv_usd)) });
  } else if (result.npv_usd < 0) {
    const asked = num(rate * 100, 1), earned = result.irr === null ? null : num(result.irr * 100, 1);
    const why = earned === null ? t("Recupera lo gastado, pero no llega al {0} % al año que se le exige.", asked)
      : earned === asked ? t("Recupera lo gastado y queda apenas por debajo del {0} % al año que se le exige.", asked)
      : t("Recupera lo gastado y rinde {0} % al año, pero se le exige {1} %.", earned, asked);
    out.push({ level: "problema", title: t("Rinde menos de lo que se le pide"), text: t("{0} La diferencia es de {1} de hoy.", why, amount(t, result.npv_usd)) });
  } else if (result.irr !== null && result.irr - rate < LIMITS.thinReturn) {
    out.push({ level: "atencion", title: t("La ganancia es estrecha"), text: t("Rinde {0} % al año y se le pide {1} %. Un atraso o un sobrecosto se la puede comer.", num(result.irr * 100, 1), num(rate * 100, 1)) });
  } else if (result.irr !== null) {
    out.push({ level: "bien", title: t("Rinde bastante más de lo que se le pide"), text: t("{0} % al año, contra {1} % exigido.", num(result.irr * 100, 1), num(rate * 100, 1)) });
  }
  if (breakeven !== null) {
    const gap = (price - breakeven) / price;
    if (gap >= 0 && gap < LIMITS.closePrice) {
      out.push({ level: "atencion", title: t("Depende mucho del precio del oro"), text: t("Basta con que baje {0} %, a {1} USD por onza, para dejar de ganar.", num(gap * 100), num(breakeven)) });
    } else if (gap >= LIMITS.closePrice) {
      out.push({ level: "bien", title: t("Aguanta una baja del oro"), text: t("Deja de ganar recién si el oro baja {0} %, a {1} USD por onza.", num(gap * 100), num(breakeven)) });
    } else {
      out.push({ level: "atencion", title: t("Necesita un oro más caro"), text: t("Empieza a ganar sobre {0} USD por onza.", num(breakeven)) });
    }
  }
  if (lastPrice !== null && price > lastPrice * 1.02) {
    out.push({ level: "atencion", title: t("El precio es optimista"), text: t("Supone {0} USD por onza y el último precio mensual es {1}.", num(price), num(lastPrice)) });
  }
  if (lossShare !== null) {
    out.push({ level: lossShare > 0.3 ? "atencion" : "bien", title: t("No alcanza lo exigido en {0} de cada 100 escenarios", num(lossShare * 100)), text: t("Se simularon miles de combinaciones de precio y de ley del mineral con el caso base.") });
  }
  if (unsold !== null && unsold < 0) {
    out.push({ level: "problema", title: t("Depende de vender mineral con arsénico"), text: t("Una parte del concentrado puede no tener comprador. Sin ella, en vez de ganar faltan {0}.", amount(t, unsold)) });
  }
  if (result.payback_years === null) {
    out.push({ level: "problema", title: t("No recupera la inversión"), text: t("El dinero que entra nunca alcanza lo que se gastó al principio.") });
  } else if (result.payback_years > LIMITS.slowPayback) {
    out.push({ level: "atencion", title: t("La inversión tarda en volver"), text: t("{0} años desde que parte la planta.", num(result.payback_years, 1)) });
  }
  if (result.operating_years < LIMITS.shortLife) {
    out.push({ level: "atencion", title: t("La mina dura poco"), text: t("{0} años de operación para pagar una inversión grande.", num(result.operating_years, 1)) });
  }
  if (result.largest_pit) {
    out.push({ level: "atencion", title: t("El resultado puede quedar corto"), text: t("El plan ya usa el rajo más grande que se calculó. Con este precio podría convenir uno mayor.") });
  }
  const order: Level[] = ["problema", "atencion", "bien"];
  return out.sort((a, b) => order.indexOf(a.level) - order.indexOf(b.level));
}
