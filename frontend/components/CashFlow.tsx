"use client";
import { useState } from "react";
import { millions, num } from "@/lib/format";
import { useWidth } from "@/lib/hooks";
import type { Plan } from "@/lib/types";
import { linear, ticks } from "./scale";
import { useT } from "@/lib/lang";

const L = 52, R = 10, BARS = 170, GAP = 44, LINE = 120, TOP = 12, FOOT = 26;

/** Dinero de cada año y lo acumulado en dólares de hoy: dos gráficos con los mismos años. */
export default function CashFlow({ plan }: { plan: Plan }) {
  const t = useT();
  const [ref, width] = useWidth<HTMLElement>();
  const [hover, setHover] = useState<number | null>(null);
  const years = plan.years, W = Math.max(width, 280), band = (W - L - R) / years.length;
  const cash = years.map((y) => y.cash_usd / 1e6), total = years.map((y) => y.cumulative_npv_usd / 1e6);
  const y1 = linear(Math.min(0, ...cash), Math.max(0, ...cash), TOP + BARS, TOP);
  const base2 = TOP + BARS + GAP;
  const y2 = linear(Math.min(0, ...total), Math.max(0, ...total), base2 + LINE, base2);
  const x = (i: number) => L + band * (i + 0.5);
  const start = years.findIndex((y) => y.ore_t > 0), back = total.findIndex((t, i) => i >= start && t >= 0);
  const shown = hover === null ? null : years[Math.min(hover, years.length - 1)];
  const every = Math.ceil(26 / band), H = base2 + LINE + FOOT;
  return (
    <figure className="card" ref={ref}>
      <figcaption>
        <h2>{t("Cuándo sale y cuándo entra el dinero")}</h2>
        <p>{start > 0 ? t("Se gasta durante {0} {1} antes de procesar la primera tonelada.", start, start === 1 ? t("año") : t("años")) : t("La planta parte el primer año.")} {back >= 0 ? t("Contando lo que cuesta esperar, lo gastado se recupera el año {0}{1}.", years[back]!.year, plan.npv_usd < 0 ? t(", pero el final de la mina vuelve a dejarlo en contra") : "") : t("Contando lo que cuesta esperar, lo gastado nunca se recupera del todo.")}</p>
      </figcaption>
      {width > 0 && (
        <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={t("Flujo de {0} años; las tablas de más abajo traen cada valor", years.length)}
          onPointerMove={(e) => { const i = Math.floor((e.clientX - e.currentTarget.getBoundingClientRect().left - L) / band); setHover(i >= 0 && i < years.length ? i : null); }}
          onPointerLeave={() => setHover(null)}>
          {hover !== null && <rect x={L + band * hover} y={TOP - 6} width={band} height={H - FOOT - TOP + 10} className="hoverband" />}
          {ticks(Math.min(0, ...cash), Math.max(0, ...cash), 4).map((t) => <g key={t}><line x1={L} x2={W - R} y1={y1(t)} y2={y1(t)} className={t === 0 ? "zero" : "grid"} /><text x={L - 7} y={y1(t) + 4} textAnchor="end">{num(t)}</text></g>)}
          {cash.map((c, i) => <rect key={i} className={c < 0 ? "loss" : "gain"} x={x(i) - Math.min(band * 0.7, 34) / 2} width={Math.min(band * 0.7, 34)} y={y1(Math.max(c, 0))} height={Math.max(1, Math.abs(y1(c) - y1(0)))} rx={2} />)}
          <text x={L} y={base2 - 14} className="sub">{t("Acumulado, en dólares de hoy")}</text>
          {ticks(Math.min(0, ...total), Math.max(0, ...total), 3).map((t) => <g key={t}><line x1={L} x2={W - R} y1={y2(t)} y2={y2(t)} className={t === 0 ? "zero" : "grid"} /><text x={L - 7} y={y2(t) + 4} textAnchor="end">{num(t)}</text></g>)}
          <polyline className="line" points={total.map((t, i) => `${x(i)},${y2(t)}`).join(" ")} />
          {total.map((t, i) => (i === total.length - 1 || i === hover || i === back) && <circle key={i} className="dot" cx={x(i)} cy={y2(t)} r={4.5} />)}
          {years.map((y, i) => i % every === 0 && <text key={y.year} x={x(i)} y={H - 6} textAnchor="middle">{y.year}</text>)}
        </svg>
      )}
      <p className="read" aria-live="polite">{shown
        ? <>{t.rich("Año {0}: vende {1}, gasta {2}, queda {3} millones", shown.year, millions(shown.sales_usd), millions(shown.costs_usd + shown.capex_usd + shown.private_royalty_usd + shown.taxes_usd), <b>{millions(shown.cash_usd)}</b>)}</>
        : t("Millones de dólares por año. Toca un año para ver el detalle.")}</p>
    </figure>
  );
}
