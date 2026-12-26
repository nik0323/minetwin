"use client";
import { useState } from "react";
import { num } from "@/lib/format";
import { stepKeys, useWidth } from "@/lib/hooks";
import { linear, ticks } from "./scale";
import { useT } from "@/lib/lang";

export interface CurveSeries { name: string; tone: "main" | "other" | "base"; ys: (number | null)[]; low?: (number | null)[]; high?: (number | null)[]; thin?: boolean; color?: string }
interface Props {
  xs: number[]; series: CurveSeries[]; label: string; hint: string; xName: string; height?: number;
  /** Cómo se escribe cada valor; `unit` va al final de la lectura. */
  digits?: number; unit?: string; xText?: (x: number) => string; xTicks?: { at: number; text: string }[];
  /** Línea vertical en este x, y horizontales con su rótulo. */
  marker?: number; lines?: { y: number; text: string }[]; from?: number;
}

/** Una serie que es una cosa con color propio, como una roca, lo conserva. */
const own = (s: CurveSeries) => (s.color ? ({ "--tone": s.color } as React.CSSProperties) : undefined);

/** Curvas sobre un eje numérico, con franja opcional y lectura al pasar o tocar. */
export default function Curve({ xs, series, label, hint, xName, height: H = 280, digits = 1, unit = "", xText = (x) => num(x, 1), xTicks, marker, lines = [], from = 0 }: Props) {
  const t = useT();
  const [ref, width] = useWidth<HTMLDivElement>(), [hover, set] = useState<number | null>(null);
  const all = [...series.flatMap((s) => [...s.ys, ...(s.low ?? []), ...(s.high ?? [])]), ...lines.map((l) => l.y)].filter((v): v is number => v !== null);
  const W = Math.max(width, 280), L = 52, T = 12, B = H - 42, low = Math.min(from, ...all), high = Math.max(...all) * 1.05 || 1, x0 = Math.min(...xs), x1 = Math.max(...xs);
  const x = linear(x0, x1, L, W - 14), y = linear(low, high, B, T), marks = xTicks ?? ticks(x0, x1, W > 600 ? 8 : 4).map((at) => ({ at, text: num(at, Number.isInteger(at) ? 0 : 1) }));
  const path = (ys: (number | null)[]) => { let pen = false; return ys.map((v, i) => { if (v === null) { pen = false; return ""; } const c = pen ? "L" : "M"; pen = true; return `${c}${x(xs[i]!).toFixed(1)},${y(v).toFixed(1)}`; }).join(""); };
  const area = (lows: (number | null)[], highs: (number | null)[]) => {
    const kept = [...xs.keys()].filter((i) => lows[i] != null && highs[i] != null), at = (i: number, v: number) => `${x(xs[i]!).toFixed(1)},${y(v).toFixed(1)}`;
    return kept.length < 2 ? "" : `M${[...kept.map((i) => at(i, highs[i]!)), ...[...kept].reverse().map((i) => at(i, lows[i]!))].join("L")}Z`;
  };
  const near = (e: React.PointerEvent<SVGSVGElement>) => { const box = e.currentTarget.getBoundingClientRect(), at = ((e.clientX - box.left) / box.width) * W; set(xs.reduce((best, v, i) => (Math.abs(x(v) - at) < Math.abs(x(xs[best]!) - at) ? i : best), 0)); };
  const say = (v: number) => `${num(v, digits)}${unit}`;
  const step = ticks(low, high, 4), fine = step.length > 1 && step[1]! - step[0]! < 1 ? (step[1]! - step[0]! < 0.1 ? 2 : 1) : 0;
  return (
    <div ref={ref} className="lines curve">
      {series.length > 1 && <p className="lines-key">{series.map((s) => <span key={s.name} className={`tone-${s.tone}`} style={own(s)}>{s.name}</span>)}</p>}
      {width > 0 && xs.length > 0 && (
        <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={t("{0}. Usa las flechas para leer cada valor.", label)} tabIndex={0} onKeyDown={stepKeys(xs.length, hover, set)} onPointerMove={near} onPointerDown={near} onPointerLeave={(e) => { if (e.pointerType !== "touch") set(null); }}>
          {step.map((v) => <g key={v}><line x1={L} x2={W - 14} y1={y(v)} y2={y(v)} className={v === 0 ? "zero" : "grid"} /><text x={L - 7} y={y(v) + 4} textAnchor="end">{num(v, fine)}</text></g>)}
          {marks.map((m) => <text key={m.at} x={x(m.at)} y={B + 18} textAnchor="middle">{m.text}</text>)}
          <text x={(L + W) / 2} y={H - 4} textAnchor="middle">{xName}</text>
          {series.map((s) => s.low && s.high && <path key={s.name} className={`area tone-${s.tone}`} d={area(s.low, s.high)} />)}
          {marker !== undefined && <line x1={x(marker)} x2={x(marker)} y1={T} y2={B} className="marker" />}
          {lines.map((l) => <g key={l.text}><line x1={L} x2={W - 14} y1={y(l.y)} y2={y(l.y)} className="ref" /><text x={L + 6} y={y(l.y) - 6} className="halo">{l.text}</text></g>)}
          {series.map((s) => <path key={s.name} d={path(s.ys)} className={`line-${s.thin ? "thin" : "thick"} tone-${s.tone}`} style={own(s)} />)}
          {hover !== null && xs[hover] !== undefined && <><line x1={x(xs[hover])} x2={x(xs[hover])} y1={T} y2={B} className="cursor" />{series.map((s) => { const v = s.ys[hover]; return v !== null && v !== undefined && <circle key={s.name} cx={x(xs[hover]!)} cy={y(v)} r={5} className={`tone-${s.tone}`} style={own(s)} />; })}</>}
        </svg>
      )}
      <p className="read" aria-live="polite">{hover === null || xs[hover] === undefined ? hint : <><b>{xText(xs[hover]!)}.</b> {series.map((s) => { const v = s.ys[hover!]; if (v === null || v === undefined) return null; const lo = s.low?.[hover!], hi = s.high?.[hover!]; return `${series.length > 1 ? `${s.name}: ` : ""}${say(v)}${lo != null && hi != null ? ` (${t("{0} a {1}", num(lo, digits), num(hi, digits))})` : ""}`; }).filter(Boolean).join("; ")}</>}</p>
    </div>
  );
}
