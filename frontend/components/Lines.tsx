"use client";
import { useState } from "react";
import { num } from "@/lib/format";
import { stepKeys, useWidth } from "@/lib/hooks";
import { linear, ticks } from "./scale";
import { useT } from "@/lib/lang";

/** `at`: posición en x; `low` y `high`: rango entre repartos. */
export interface Dot { at: number; y: number; low?: number; high?: number }
export interface Series { name: string; tone: "main" | "other" | "base"; dots: Dot[] }
interface Props { series: Series[]; labels: string[]; axis?: string; height?: number; low?: number; label: string; digits?: number; hint: string }

/** Líneas con pocos puntos, rotuladas al final. El eje x son `labels`, a espacios iguales. */
export default function Lines({ series, labels, axis, height: H = 270, low, label, digits = 2, hint }: Props) {
  const t = useT();
  const [ref, width] = useWidth<HTMLDivElement>(), [hover, set] = useState<number | null>(null);
  const W = Math.max(width, 280), side = W > 520 ? 170 : 14, L = 36, T = 14, bottom = H - (axis ? 44 : 28);
  const all = series.flatMap((s) => s.dots.flatMap((d) => [d.y, d.low ?? d.y, d.high ?? d.y]));
  const floor = Math.min(low ?? 0, ...all), top = Math.max(...all) * 1.06, x = linear(0, labels.length - 1, L + 26, W - side - 12), y = linear(floor, top, bottom, T);
  // Los rótulos de la derecha no se encima: se separan de arriba a abajo.
  const ends = series.map((s) => ({ s, y: y(s.dots[s.dots.length - 1]!.y) })).sort((a, b) => a.y - b.y);
  ends.forEach((e, i) => { if (i > 0) e.y = Math.max(e.y, ends[i - 1]!.y + 19); });
  const near = (e: React.PointerEvent<SVGSVGElement>) => { const box = e.currentTarget.getBoundingClientRect(), at = ((e.clientX - box.left) / box.width) * W; set(Math.max(0, Math.min(labels.length - 1, Math.round((at - x(0)) / (x(1) - x(0)))))); };
  return (
    <div ref={ref} className="lines">
      {W <= 520 && <p className="lines-key">{series.map((s) => <span key={s.name} className={`tone-${s.tone}`}>{s.name}</span>)}</p>}
      {width > 0 && (
        <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={t("{0}. Usa las flechas para leer cada valor.", label)} tabIndex={0} onKeyDown={stepKeys(labels.length, hover, set)} onPointerMove={near} onPointerDown={near} onPointerLeave={(e) => { if (e.pointerType !== "touch") set(null); }}>
          {ticks(floor, top, 4).map((v) => <g key={v}><line x1={L} x2={W - side} y1={y(v)} y2={y(v)} className={v === 0 ? "zero" : "grid"} /><text x={L - 7} y={y(v) + 4} textAnchor="end">{num(v, Number.isInteger(Math.round(v * 1000) / 100) ? 1 : 2)}</text></g>)}
          {hover !== null && <line x1={x(hover)} x2={x(hover)} y1={T} y2={bottom} className="cursor" />}
          {labels.map((l, i) => <text key={l} x={x(i)} y={bottom + 19} textAnchor="middle">{l}</text>)}
          {axis && <text x={(L + W - side) / 2} y={H - 4} textAnchor="middle">{axis}</text>}
          {series.map((s) => (
            <g key={s.name} className={`tone-${s.tone}`}>
              <polyline points={s.dots.map((d) => `${x(d.at)},${y(d.y)}`).join(" ")} />
              {s.dots.map((d) => <g key={d.at}>{d.low !== undefined && d.high !== undefined && <line x1={x(d.at)} x2={x(d.at)} y1={y(d.low)} y2={y(d.high)} />}<circle cx={x(d.at)} cy={y(d.y)} r={hover === d.at ? 6.5 : 5} /></g>)}
            </g>
          ))}
          {W > 520 && ends.map((e) => <text key={e.s.name} x={W - side + 4} y={e.y + 4} className="end">{e.s.name}</text>)}
        </svg>
      )}
      <p className="read" aria-live="polite">{hover === null ? hint : <><b>{labels[hover]}.</b> {series.map((s) => { const d = s.dots.find((k) => k.at === hover); return d ? `${s.name}: ${num(d.y, digits)}` : null; }).filter(Boolean).join("; ")}</>}</p>
    </div>
  );
}
