import { amount, num } from "./format.ts";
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
export function findings(result: CaseResult, { params, breakeven, lastPrice, lossShare, unsold }: Context): Finding[] {
  if (!result.feasible) {
    return [{ level: "problema", title: "No hay mina", text: "Con estos supuestos, ninguna parte del yacimiento paga lo que cuesta procesarla." }];
  }
  const out: Finding[] = [], price = params.price_usd_oz, rate = params.discount_rate;
  // Sin descontar: ¿lo vendido paga al menos lo gastado?
  const kept = result.years.reduce((sum, y) => sum + y.cash_usd, 0);
  if (result.npv_usd < 0 && kept < 0) {
    out.push({ level: "problema", title: "El proyecto pierde", text: `Lo que se vende no alcanza a pagar la inversión y los costos. La diferencia es de ${amount(result.npv_usd)} de hoy.` });
  } else if (result.npv_usd < 0) {
    const asked = num(rate * 100, 1), earned = result.irr === null ? null : num(result.irr * 100, 1);
    const why = earned === null ? `Recupera lo gastado, pero no llega al ${asked} % al año que se le exige.`
      : earned === asked ? `Recupera lo gastado y queda apenas por debajo del ${asked} % al año que se le exige.`
      : `Recupera lo gastado y rinde ${earned} % al año, pero se le exige ${asked} %.`;
    out.push({ level: "problema", title: "Rinde menos de lo que se le pide", text: `${why} La diferencia es de ${amount(result.npv_usd)} de hoy.` });
  } else if (result.irr !== null && result.irr - rate < LIMITS.thinReturn) {
    out.push({ level: "atencion", title: "La ganancia es estrecha", text: `Rinde ${num(result.irr * 100, 1)} % al año y se le pide ${num(rate * 100, 1)} %. Un atraso o un sobrecosto se la puede comer.` });
  } else if (result.irr !== null) {
    out.push({ level: "bien", title: "Rinde bastante más de lo que se le pide", text: `${num(result.irr * 100, 1)} % al año, contra ${num(rate * 100, 1)} % exigido.` });
  }
  if (breakeven !== null) {
    const gap = (price - breakeven) / price;
    if (gap >= 0 && gap < LIMITS.closePrice) {
      out.push({ level: "atencion", title: "Depende mucho del precio del oro", text: `Basta con que baje ${num(gap * 100)} %, a ${num(breakeven)} USD por onza, para dejar de ganar.` });
    } else if (gap >= LIMITS.closePrice) {
      out.push({ level: "bien", title: "Aguanta una baja del oro", text: `Deja de ganar recién si el oro baja ${num(gap * 100)} %, a ${num(breakeven)} USD por onza.` });
    } else {
      out.push({ level: "atencion", title: "Necesita un oro más caro", text: `Empieza a ganar sobre ${num(breakeven)} USD por onza.` });
    }
  }
  if (lastPrice !== null && price > lastPrice * 1.02) {
    out.push({ level: "atencion", title: "El precio es optimista", text: `Supone ${num(price)} USD por onza y el último precio mensual es ${num(lastPrice)}.` });
  }
  if (lossShare !== null) {
    out.push({ level: lossShare > 0.3 ? "atencion" : "bien", title: `No alcanza lo exigido en ${num(lossShare * 100)} de cada 100 escenarios`, text: "Se simularon miles de combinaciones de precio y de ley del mineral con el caso base." });
  }
  if (unsold !== null && unsold < 0) {
    out.push({ level: "problema", title: "Depende de vender mineral con arsénico", text: `Una parte del concentrado puede no tener comprador. Sin ella, en vez de ganar faltan ${amount(unsold)}.` });
  }
  if (result.payback_years === null) {
    out.push({ level: "problema", title: "No recupera la inversión", text: "El dinero que entra nunca alcanza lo que se gastó al principio." });
  } else if (result.payback_years > LIMITS.slowPayback) {
    out.push({ level: "atencion", title: "La inversión tarda en volver", text: `${num(result.payback_years, 1)} años desde que parte la planta.` });
  }
  if (result.operating_years < LIMITS.shortLife) {
    out.push({ level: "atencion", title: "La mina dura poco", text: `${num(result.operating_years, 1)} años de operación para pagar una inversión grande.` });
  }
  if (result.largest_pit) {
    out.push({ level: "atencion", title: "El resultado puede quedar corto", text: "El plan ya usa el rajo más grande que se calculó. Con este precio podría convenir uno mayor." });
  }
  const order: Level[] = ["problema", "atencion", "bien"];
  return out.sort((a, b) => order.indexOf(a.level) - order.indexOf(b.level));
}
