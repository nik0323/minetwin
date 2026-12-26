// Contrato de la API (api/schemas_data.py). Dinero en USD, toneladas en t, tasas en fracción.
export type Unit = "usd_oz" | "usd_t" | "musd" | "percent" | "change" | "mt_y" | "years" | "degrees" | "count";
export type Kind = "ley" | "referencia" | "supuesto";
/** Origen de cualquier valor de la web: además de los supuestos, datos medidos y resultados. */
export type Origin = Kind | "dato" | "calculo";
export type LeverName = "price_usd_oz" | "metal_factor" | "cost_factor" | "capex_factor" | "discount_rate" | "plant_mt_y";
export type Params = Record<LeverName, number>;

export interface Lever {
  name: LeverName; label: string; unit: Unit; help: string;
  value: number; min: number; max: number; step: number; assumption: string;
}
export interface Assumption {
  key: string; group: string; label: string; unit: Unit; kind: Kind; value: number; note: string;
  document: { name: string; url: string } | null;
}
export interface Assumptions {
  disclaimer: string;
  last_price: { month: string; price_usd_oz: number } | null;
  levers: Lever[];
  assumptions: Assumption[];
}
export interface Distribution {
  npv_usd: number; negative_share: number; npv_p10_usd: number; npv_p50_usd: number; npv_p90_usd: number;
  bins: { risk: string; low_usd: number; high_usd: number; share: number }[];
}

export interface Year {
  year: number; rock_t: number; ore_t: number; sales_usd: number; costs_usd: number; capex_usd: number;
  private_royalty_usd: number; taxes_usd: number; cash_usd: number; cumulative_npv_usd: number;
}
export interface Items {
  sales_usd: number; costs_usd: number; capex_usd: number; private_royalty_usd: number; taxes_usd: number;
}
export interface Plan {
  feasible: true; npv_usd: number; npv_pretax_usd: number; present_value: Items; taxes_usd: number;
  irr: number | null; payback_years: number | null; operating_years: number; revenue_factor: number;
  largest_pit: boolean; phases: number; ore_t: number; total_t: number; years: Year[];
}
export type CaseResult = Plan | { feasible: false };
export interface Run { id: string; status: "queued" | "running" | "done" | "failed"; result: CaseResult | null; error: string | null }
