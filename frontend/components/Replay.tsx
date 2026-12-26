"use client";
import { useEffect, useState } from "react";
import { num } from "@/lib/format";
import { useWidth } from "@/lib/hooks";
import type { Hour, PlantData } from "@/lib/lab";
import { linear } from "./scale";
import { useT } from "@/lib/lang";

const WINDOW = 72, H = 300, L = 38, T = 12, B = H - 30, MAX = 6;
const stamp = (lang: string, ms: number) => new Date(ms).toLocaleString(lang, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "UTC" });

/** Tres días de planta que avanzan solos: la predicción sale antes que el ensayo del laboratorio. */
export default function Replay({ data }: { data: PlantData }) {
  const t = useT();
  const last = Math.max(0, data.hours.length - WINDOW), [at, setAt] = useState(Math.min(120, last)), [playing, play] = useState(false), [ref, width] = useWidth<HTMLDivElement>();
  useEffect(() => {
    if (!playing) return;
    const timer = setInterval(() => setAt((k) => (k >= last ? 0 : k + 1)), 160);
    return () => clearInterval(timer);
  }, [playing, last]);
  const shown = data.hours.slice(at, at + WINDOW), W = Math.max(width, 280), x = linear(0, WINDOW - 1, L, W - 12), y = linear(0.5, MAX, B, T), known = WINDOW - 1 - data.delay_h;
  const now = shown[shown.length - 1]!, arrived = shown[known];
  const path = (k: 1 | 2 | 3 | 4, keep: (h: Hour, i: number) => boolean) => {
    let out = "", pen = false;
    shown.forEach((h, i) => { const v = h[k]; if (v === null || !keep(h, i)) { pen = false; return; } out += `${pen ? "L" : "M"}${x(i).toFixed(1)},${y(Math.min(MAX, v)).toFixed(1)}`; pen = true; });
    return out;
  };
  const bandOf = shown.map((h, i) => [h[3], h[4], i] as const).filter((r): r is readonly [number, number, number] => r[0] !== null && r[1] !== null);
  const midnight = shown.map((h, i) => [h[0], i] as const).filter(([ms]) => new Date(ms).getUTCHours() === 0);
  return (
    <div ref={ref} className="replay">
      {width > 0 && (
        <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={t("Sílice medida y predicha, hora a hora")}>
          {[1, 2, 3, 4, 5].map((v) => <g key={v}><line x1={L} x2={W - 12} y1={y(v)} y2={y(v)} className="grid" /><text x={L - 7} y={y(v) + 4} textAnchor="end">{v} %</text></g>)}
          {midnight.map(([ms, i]) => <g key={ms}><line x1={x(i)} x2={x(i)} y1={T} y2={B} className="grid" />{x(i) < W - 60 && <text x={x(i) + 4} y={B + 18}>{new Date(ms).toLocaleDateString(t.lang, { day: "numeric", month: "short", timeZone: "UTC" })}</text>}</g>)}
          <polygon className="band" points={[...bandOf.map(([, hi, i]) => `${x(i)},${y(Math.min(MAX, hi))}`), ...[...bandOf].reverse().map(([lo, , i]) => `${x(i)},${y(lo)}`)].join(" ")} />
          <path d={path(2, () => true)} className="guess" />
          <path d={path(1, (h, i) => h[5] && i <= known)} className="truth-line" />
          {now[2] !== null && <circle cx={x(WINDOW - 1)} cy={y(Math.min(MAX, now[2]))} r={6} className="now" />}
        </svg>
      )}
      <div className="replay-bar"><button type="button" className="go go-dark" onClick={() => play((p) => !p)}>{playing ? t("Pausar") : t("Reproducir")}</button>
        <input type="range" min={0} max={last} value={at} onChange={(e) => { play(false); setAt(Number(e.target.value)); }} aria-label={t("Momento de la planta")} aria-valuetext={stamp(t.lang, now[0])} /></div>
      <p className="read">{t.rich("{0}. El modelo espera {1} de sílice{2}.", stamp(t.lang, now[0]), <b>{now[2] === null ? t("sin dato") : `${num(now[2], 1)} %`}</b>, arrived && arrived[1] !== null && arrived[5] ? t("; el último ensayo que ya llegó dice {0} %", num(arrived[1], 1)) : t("; el laboratorio no entrega un valor válido"))}</p>
    </div>
  );
}
