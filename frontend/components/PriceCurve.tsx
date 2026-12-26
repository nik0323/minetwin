"use client";
import { useState } from "react";
import { month, num } from "@/lib/format";
import { useWidth, type Curve } from "@/lib/hooks";
import { linear, ticks } from "./scale";

const L = 58, R = 14, T = 30, H = 300, B = 34;
interface Props { curve: Curve; price: number | null; npv: number | null; last: { month: string; price_usd_oz: number } | null }

/** Resultado del mismo caso con otros precios del oro. */
export default function PriceCurve({ curve, price: chosen, npv, last }: Props) {
  const { points, breakeven, state } = curve, price = chosen ?? 0;
  const [ref, width] = useWidth<HTMLElement>();
  const [hover, setHover] = useState<number | null>(null);
  const W = Math.max(width, 280), all = points.map((p) => p.npv / 1e6);
  const lo = Math.min(0, ...all), hi = Math.max(0, ...all), y = linear(lo, hi, H - B, T);
  const first = points[0]?.price ?? 1500, end = points[points.length - 1]?.price ?? 5000, x = linear(first, end, L, W - R);
  const at = (p: number): number | null => {
    const i = points.findIndex((q) => q.price >= p), b = points[i], a = points[i - 1];
    if (!b) return null;
    return a ? linear(a.price, b.price, a.npv, b.npv)(p) / 1e6 : b.npv / 1e6;
  };
  const read = hover === null ? null : at(hover), here = npv === null || price < first || price > end ? null : npv / 1e6;
  const line = points.map((p) => `${x(p.price)},${y(p.npv / 1e6)}`).join(" ");
  return (
    <figure className={`card ${state === "calculando" ? "stale" : ""}`} ref={ref}>
      <figcaption>
        <h2>Qué pasa si cambia el precio del oro</h2>
        <p>{state === "fallida" ? "No se pudo calcular con otros precios. Prueba de nuevo en un momento." : points.length === 0 ? (state === "lista" ? "Con estos supuestos no hay mina a ninguno de los precios probados." : "Calculando con otros precios…") : breakeven !== null ? <>Este caso rinde lo exigido cuando el oro pasa de <b>{num(breakeven)} USD por onza</b>.</> : (points[0]?.npv ?? 0) >= 0 ? <>Gana con todos los precios desde {num(first)} USD por onza.{first > 1500 && " Con un oro más barato no hay mina."}</> : <>No alcanza lo exigido en todo el rango, incluso con el oro a {num(end)} USD por onza.</>}</p>
      </figcaption>
      {width > 0 && points.length > 1 ? (
        <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Resultado según el precio del oro"
          onPointerMove={(e) => { const p = first + ((e.clientX - e.currentTarget.getBoundingClientRect().left - L) / (W - L - R)) * (end - first); setHover(p >= first && p <= end ? p : null); }}
          onPointerLeave={() => setHover(null)}>
          <rect x={L} width={W - L - R} y={y(0)} height={H - B - y(0)} className="losszone" />
          {ticks(lo, hi, 6).map((t) => <g key={t}><line x1={L} x2={W - R} y1={y(t)} y2={y(t)} className={t === 0 ? "zero" : "grid"} /><text x={L - 7} y={y(t) + 4} textAnchor="end">{num(t)}</text></g>)}
          {ticks(first, end, W < 480 ? 4 : 7).map((t) => <text key={t} x={x(t)} y={H - 10} textAnchor="middle">{num(t)}</text>)}
          {last && last.price_usd_oz <= end && <g><line x1={x(last.price_usd_oz)} x2={x(last.price_usd_oz)} y1={T - 8} y2={H - B} className="today" /><text x={x(last.price_usd_oz)} y={T - 14} textAnchor="middle">{month(last.month)}: {num(last.price_usd_oz)}</text></g>}
          <polyline points={line} className="line" />
          {breakeven !== null && <circle cx={x(breakeven)} cy={y(0)} r={5} className="ring" />}
          {here !== null && <g><line x1={x(price)} x2={x(price)} y1={y(here)} y2={H - B} className="drop" /><circle cx={x(price)} cy={y(here)} r={6.5} className="you" /><text x={x(price)} y={Math.abs(y(here) - 18 - y(0)) < 12 ? y(0) - 10 : y(here) - 14} textAnchor={x(price) > W - 70 ? "end" : x(price) < L + 60 ? "start" : "middle"} className="strong">este caso</text></g>}
          {hover !== null && read !== null && <circle cx={x(hover)} cy={y(read)} r={4.5} className="dot" />}
        </svg>
      ) : <div className="blank" style={{ height: H }} />}
      <p className="read" aria-live="polite">{hover !== null && read !== null
        ? <>Con el oro a {num(Math.round(hover / 10) * 10)} USD por onza, {read < 0 ? "faltan" : "gana"} cerca de <b>{num(Math.abs(read))}</b> millones</>
        : "Resultado en millones de dólares, según el precio en USD por onza."}</p>
    </figure>
  );
}
