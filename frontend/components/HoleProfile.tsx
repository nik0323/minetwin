"use client";
import { useState } from "react";
import { num } from "@/lib/format";
import { stepKeys, useWidth } from "@/lib/hooks";
import { runs, short, type MlData } from "@/lib/lab";
import { linear, ticks } from "./scale";
import { useT } from "@/lib/lang";

const LOW = 0.004, HIGH = 60, H = 300, L = 46, T = 10, B = H - 40;

/** Ley ensayada y rango predicho a lo largo de un sondaje que el modelo no vio. */
export default function HoleProfile({ holes }: { holes: MlData["holes"] }) {
  const t = useT();
  const [ref, width] = useWidth<HTMLDivElement>(), [id, setId] = useState(holes[0]?.hole_id), [hover, set] = useState<number | null>(null);
  const hole = holes.find((h) => h.hole_id === id) ?? holes[0];
  if (!hole) return null;
  const { rows } = hole, W = Math.max(width, 280), from = rows[0]![0], to = rows[rows.length - 1]![1], x = linear(from, to, L, W - 10);
  const log = linear(Math.log(LOW), Math.log(HIGH), B, T), y = (g: number) => log(Math.log(Math.min(HIGH, Math.max(LOW, g)))), mid = (r: (typeof rows)[number]) => x((r[0] + r[1]) / 2);
  const inside = rows.filter((r) => r[2] >= r[3] && r[2] <= r[5]).length / rows.length, shown = hover === null ? null : rows[hover];
  const near = (e: React.PointerEvent<SVGSVGElement>) => {
    const box = e.currentTarget.getBoundingClientRect(), at = ((e.clientX - box.left) / box.width) * W;
    set(rows.reduce((best, r, i) => (Math.abs(mid(r) - at) < Math.abs(mid(rows[best]!) - at) ? i : best), 0));
  };
  return (
    <div ref={ref} className="profile">
      <label className="choose">{t.rich("Sondaje {0}", <select value={hole.hole_id} onChange={(e) => { setId(e.target.value); set(null); }}>{holes.map((h) => <option key={h.hole_id}>{h.hole_id}</option>)}</select>)}</label>
      {width > 0 && (
        <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={t("Ley ensayada y predicha del sondaje {0}. Usa las flechas para leer cada tramo.", hole.hole_id)} tabIndex={0} onKeyDown={stepKeys(rows.length, hover, set)} onPointerMove={near} onPointerDown={near} onPointerLeave={(e) => { if (e.pointerType !== "touch") set(null); }}>
          {[0.01, 0.1, 1, 10].map((g) => <g key={g}><line x1={L} x2={W - 10} y1={y(g)} y2={y(g)} className="grid" /><text x={L - 7} y={y(g) + 4} textAnchor="end">{g}</text></g>)}
          {ticks(from, to, W > 600 ? 8 : 4).map((d) => <text key={d} x={x(d)} y={B + 18} textAnchor="middle">{num(d)}</text>)}
          <text x={(L + W) / 2} y={H - 4} textAnchor="middle">{t("Profundidad (m)")}</text>
          {runs(rows).map((run) => (
            <g key={run[0]![0]}>
              <polygon className="band" points={[...run.map((r) => `${mid(r)},${y(r[5])}`), ...[...run].reverse().map((r) => `${mid(r)},${y(r[3])}`)].join(" ")} />
              <polyline className="guess" points={run.map((r) => `${mid(r)},${y(r[4])}`).join(" ")} />
            </g>
          ))}
          {rows.map((r, i) => <circle key={r[0]} cx={mid(r)} cy={y(r[2])} r={hover === i ? 5 : 2.6} className="truth" />)}
        </svg>
      )}
      <p className="read" aria-live="polite">{shown ? <>{t.rich("A {0} m la ley de laboratorio, con las extremas recortadas, es {1}; el modelo esperaba entre {2} y {3}.", num((shown[0] + shown[1]) / 2), <b>{short(shown[2])} g/t</b>, short(shown[3]), short(shown[5]))}</>
        : <>{t("Puntos: laboratorio. Franja: rango que da el modelo. En este sondaje contiene {0} de cada 100 ensayos.", num(inside * 100))}</>}</p>
    </div>
  );
}
