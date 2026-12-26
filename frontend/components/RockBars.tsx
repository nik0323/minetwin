"use client";
import { num } from "@/lib/format";
import { useWidth } from "@/lib/hooks";
import { short } from "@/lib/lab";
import type { Rock } from "@/lib/pages";
import { DOMAINS } from "@/lib/scene";
import { linear } from "./scale";
import { useT } from "@/lib/lang";

const ROW = 54, T = 8, LOW = 0.002, HIGH = 50;
/** Cómo se reparten las leyes de cada roca, en escala logarítmica. */
export default function RockBars({ rocks }: { rocks: Rock[] }) {
  const t = useT();
  const [ref, width] = useWidth<HTMLDivElement>(), W = Math.max(width, 280), L = W > 560 ? 96 : 76, B = T + ROW * rocks.length;
  const log = linear(Math.log(LOW), Math.log(HIGH), L, W - 16), x = (g: number) => log(Math.log(Math.min(HIGH, Math.max(LOW, g))));
  return (
    <div ref={ref} className="lines">
      {width > 0 && <svg width={W} height={B + 42} viewBox={`0 0 ${W} ${B + 42}`} role="img" aria-label={t("Leyes por tipo de roca")}>
        {[0.01, 0.1, 1, 10].map((g) => <g key={g}><line x1={x(g)} x2={x(g)} y1={T} y2={B} className="grid" /><text x={x(g)} y={B + 18} textAnchor="middle">{g}</text></g>)}
        <text x={(L + W) / 2} y={B + 38} textAnchor="middle">{t("Oro (gramos por tonelada)")}</text>
        {rocks.map((r, i) => { const y = T + ROW * (i + 0.5), color = DOMAINS[r.domain]?.color; return (
          <g key={r.domain}><text x={L - 10} y={y + 5} textAnchor="end" className="end">{t(DOMAINS[r.domain]?.name ?? r.domain)}</text>
            <line x1={x(r.p10_gpt)} x2={x(r.p90_gpt)} y1={y} y2={y} stroke={color} strokeWidth={4} /><rect x={x(r.p25_gpt)} width={Math.max(3, x(r.p75_gpt) - x(r.p25_gpt))} y={y - 12} height={24} rx={3} fill={color} />
            <line x1={x(r.p50_gpt)} x2={x(r.p50_gpt)} y1={y - 12} y2={y + 12} stroke="#FCF9F7" strokeWidth={3} /><path d={`M${x(r.mean_gpt)},${y - 8}l7,8l-7,8l-7,-8z`} fill="#22223B" stroke="#FCF9F7" strokeWidth={2} /></g>); })}
      </svg>}
      <p className="read">{t("Caja: la mitad central de las muestras. Línea clara: la mediana. Rombo: el promedio, que unas pocas leyes altas empujan. En brecha, mediana {0} y promedio {1}.", short(rocks.find((r) => r.domain === "BX")?.p50_gpt ?? 0), num(rocks.find((r) => r.domain === "BX")?.mean_gpt ?? 0, 2))}</p>
    </div>
  );
}
