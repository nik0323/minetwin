"use client";
import { millions } from "@/lib/format";
import type { Plan } from "@/lib/types";
import { useT } from "@/lib/lang";

/** De las ventas a la ganancia, en dólares de hoy: cada barra parte donde terminó la anterior. */
export default function Cascade({ plan }: { plan: Plan }) {
  const t = useT();
  const v = plan.present_value;
  const steps = [
    [t("Costos de operación"), v.costs_usd], [t("Inversión inicial"), v.capex_usd],
    [t("Royalty e impuestos"), v.taxes_usd], [t("Regalía privada"), v.private_royalty_usd],
  ] as const;
  const low = Math.min(0, plan.npv_usd), span = Math.max(v.sales_usd, 1) - low;
  const at = (usd: number) => `${((usd - low) / span) * 100}%`;
  let left = v.sales_usd;
  const bars = steps.map(([label, amount]) => { left -= amount; return { label, amount, from: left, to: left + amount }; });
  const share = Math.round((plan.npv_usd / v.sales_usd) * 100);
  return (
    <figure className="card cascade">
      <figcaption>
        <h2>{t("En qué se va el dinero de las ventas")}</h2>
        <p>{t("{0} En millones de dólares de hoy: lo que se paga o se cobra más tarde pesa menos, y por eso la inversión sale más baja que arriba.", share >= 1 ? t("De cada 100 dólares vendidos quedan {0}.", share) : share <= -1 ? t("Por cada 100 dólares vendidos se necesitan {0}, contando el rendimiento exigido.", 100 - share) : t("Se gasta prácticamente todo lo que se vende."))}</p>
      </figcaption>
      <dl>
        <div><dt>{t("Ventas de oro")}</dt><dd><i className="bar sales" style={{ left: at(0), right: `calc(100% - ${at(v.sales_usd)})` }} /></dd><dd className="amount">{millions(v.sales_usd)}</dd></div>
        {bars.map((b) => (
          <div key={b.label}><dt>{b.label}</dt><dd><i className="bar spent" style={{ left: at(b.from), right: `calc(100% - ${at(b.to)})` }} /></dd><dd className="amount">{millions(-b.amount)}</dd></div>
        ))}
        <div className="total"><dt>{plan.npv_usd < 0 ? t("Falta") : t("Ganancia")}</dt>
          <dd><i className={`bar ${plan.npv_usd < 0 ? "loss" : "gain"}`} style={{ left: at(Math.min(0, plan.npv_usd)), right: `calc(100% - ${at(Math.max(0, plan.npv_usd))})` }} /><i className="zero" style={{ left: at(0) }} /></dd>
          <dd className="amount">{millions(plan.npv_usd)}</dd></div>
      </dl>
    </figure>
  );
}
