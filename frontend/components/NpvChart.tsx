"use client";
import { useState } from "react";
import { num } from "@/lib/format";
import { groupBins } from "@/lib/scene";
import type { Distribution } from "@/lib/types";
import { ticks } from "./scale";
import { useT } from "@/lib/lang";

const W = 420, H = 150, BASE = 122;

/** Resultados simulados del plan: cada barra es un tramo de ganancia o pérdida. */
export default function NpvChart({ bins }: { bins: Distribution["bins"] }) {
  const t = useT();
  const [hover, set] = useState<number | null>(null);
  const groups = groupBins(bins, 3).map((b) => ({ low: b.low / 1e6, high: b.high / 1e6, share: b.share, density: b.density }));
  if (groups.length === 0) return null;
  const lo = groups[0]!.low, hi = groups[groups.length - 1]!.high, top = Math.max(...groups.map((b) => b.density));
  const x = (v: number) => ((v - lo) / (hi - lo)) * W, shown = hover === null ? null : groups[hover];
  // Las barras de las puntas juntan todo lo que queda más allá.
  const range = !shown ? "" : hover === 0 ? t("Menos de {0}", num(shown.high)) : hover === groups.length - 1 ? t("Más de {0}", num(shown.low)) : t("Entre {0} y {1}", num(shown.low), num(shown.high));
  return (
    <figure className="npv">
      <figcaption aria-live="polite">{shown
        ? <>{t.rich("{0} millones: {1} de los casos", range, <b>{num(shown.share * 100, 1)} %</b>)}</>
        : t("Resultados posibles, en millones de dólares de hoy")}</figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={t("Distribución de los resultados simulados")} onPointerLeave={() => set(null)}>
        {groups.map((b, i) => {
          const height = (b.density / top) * 108;
          const parts = [["loss", b.low, Math.min(b.high, 0)], ["gain", Math.max(b.low, 0), b.high]] as const;
          return (
            <g key={b.low} onPointerEnter={() => set(i)}>
              <rect x={x(b.low)} width={x(b.high) - x(b.low)} height={BASE} fill="transparent" />
              {parts.filter(([, from, to]) => to > from).map(([kind, from, to]) => (
                <rect key={kind} className={kind} x={x(from) + 1} width={Math.max(1, x(to) - x(from) - 2)} y={BASE - height} height={height} opacity={hover === null || hover === i ? 1 : 0.45} />
              ))}
            </g>
          );
        })}
        <line x1={x(0)} x2={x(0)} y1={6} y2={BASE + 5} className="zero" />
        <text x={x(0) - 8} y={14} textAnchor="end">{t("no alcanza")}</text><text x={x(0) + 8} y={14}>{t("gana")}</text>
        {ticks(lo, hi, 5).filter((v) => x(v) > 14 && x(v) < W - 14).map((v) => <text key={v} x={x(v)} y={H - 8} textAnchor="middle">{num(v)}</text>)}
      </svg>
    </figure>
  );
}
