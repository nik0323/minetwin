import { millions } from "@/lib/format";
import type { Plan } from "@/lib/types";

/** De las ventas a la ganancia, en dólares de hoy: cada barra parte donde terminó la anterior. */
export default function Cascade({ plan }: { plan: Plan }) {
  const v = plan.present_value;
  const steps = [
    ["Costos de operación", v.costs_usd], ["Inversión inicial", v.capex_usd],
    ["Royalty e impuestos", v.taxes_usd], ["Regalía privada", v.private_royalty_usd],
  ] as const;
  const low = Math.min(0, plan.npv_usd), span = Math.max(v.sales_usd, 1) - low;
  const at = (usd: number) => `${((usd - low) / span) * 100}%`;
  let left = v.sales_usd;
  const bars = steps.map(([label, amount]) => { left -= amount; return { label, amount, from: left, to: left + amount }; });
  const share = Math.round((plan.npv_usd / v.sales_usd) * 100);
  return (
    <figure className="card cascade">
      <figcaption>
        <h2>En qué se va el dinero de las ventas</h2>
        <p>{share >= 1 ? `De cada 100 dólares vendidos quedan ${share}.` : share <= -1 ? `Por cada 100 dólares vendidos se necesitan ${100 - share}, contando el rendimiento exigido.` : "Se gasta prácticamente todo lo que se vende."} En millones de dólares de hoy: lo que se paga o se cobra más tarde pesa menos, y por eso la inversión sale más baja que arriba.</p>
      </figcaption>
      <dl>
        <div><dt>Ventas de oro</dt><dd><i className="bar sales" style={{ left: at(0), right: `calc(100% - ${at(v.sales_usd)})` }} /></dd><dd className="amount">{millions(v.sales_usd)}</dd></div>
        {bars.map((b) => (
          <div key={b.label}><dt>{b.label}</dt><dd><i className="bar spent" style={{ left: at(b.from), right: `calc(100% - ${at(b.to)})` }} /></dd><dd className="amount">{millions(-b.amount)}</dd></div>
        ))}
        <div className="total"><dt>{plan.npv_usd < 0 ? "Falta" : "Ganancia"}</dt>
          <dd><i className={`bar ${plan.npv_usd < 0 ? "loss" : "gain"}`} style={{ left: at(Math.min(0, plan.npv_usd)), right: `calc(100% - ${at(Math.max(0, plan.npv_usd))})` }} /><i className="zero" style={{ left: at(0) }} /></dd>
          <dd className="amount">{millions(plan.npv_usd)}</dd></div>
      </dl>
    </figure>
  );
}
