"use client";
import { useState } from "react";
import { num } from "@/lib/format";
import { useWidth } from "@/lib/hooks";
import { gamma, totalSill, towards, type Class, type Vario } from "@/lib/variogram";
import { linear } from "./scale";
import { useT } from "@/lib/lang";

const L = 38, R = 14, T = 26, FOOT = 40;
/** `azimuth`: hacia dónde se comparan las muestras; sin él, es el vertical. */
interface Props { v: Vario; rows: Class[]; covered: number; azimuth?: number; title: string; height: number; children: React.ReactNode }

/** Diferencia entre pares de muestras según su distancia: puntos calculados y modelo. */
export default function VarioPlot({ v, rows, covered: COVERED, azimuth, title, height: H, children }: Props) {
  const t = useT();
  const [ref, width] = useWidth<HTMLElement>(), [hover, set] = useState<number | null>(null);
  const W = Math.max(width, 260), sill = totalSill(v), bottom = H - FOOT;
  // Misma escala en todas las direcciones: al girar se comparan de verdad.
  const top = Math.max(sill, ...Object.values(v.directions).flat().map((r) => r[1]), ...v.vertical.map((r) => r[1])) * 1.06;
  const x = linear(0, COVERED, L, W - R), y = linear(0, top, bottom, T);
  const curve = (at: (h: number) => number) => Array.from({ length: 101 }, (_, i) => { const h = Math.max(0.01, (i * COVERED) / 100); return `${x(h)},${y(at(h))}`; }).join(" ");
  const turned = azimuth !== undefined && azimuth !== v.azimuth_deg;
  const most = Math.max(1, ...rows.map((r) => r[2])), shown = hover === null ? null : rows[hover];
  return (
    <figure className="vplot" ref={ref}>
      <figcaption><h3>{title}</h3><p>{children}</p></figcaption>
      {width > 0 && (
        <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={title} onPointerLeave={(e) => { if (e.pointerType !== "touch") set(null); }}>
          {[0, 0.5, 1].filter((g) => g < top).map((g) => <g key={g}><line x1={L} x2={W - R} y1={y(g)} y2={y(g)} className="grid" /><text x={L - 7} y={y(g) + 4} textAnchor="end">{num(g, 1)}</text></g>)}
          {[0, 0.25, 0.5, 0.75, 1].map((f) => f * COVERED).map((d) => <text key={d} x={x(d)} y={bottom + 18} textAnchor="middle">{d}</text>)}
          <text x={(L + W - R) / 2} y={H - 4} textAnchor="middle">{t("Distancia entre muestras (m)")}</text>
          <line x1={L} x2={W - R} y1={y(sill)} y2={y(sill)} className="sill" /><text x={L} y={11}>{t("Sobre la línea punteada ya no se parecen")}</text>
          {turned && <polyline points={curve((h) => towards(v, h, azimuth))} className="line chosen" />}
          <polyline points={curve((h) => (azimuth === undefined ? gamma(v, 0, 0, h) : gamma(v, h, 0, 0)))} className="line" />
          {rows.map((r, i) => (
            <g key={i} onPointerEnter={() => set(i)}>
              <rect x={x(r[0]) - 9} y={T} width={18} height={bottom - T} fill="transparent" />
              <circle cx={x(r[0])} cy={y(Math.min(r[1], top))} r={(hover === i ? 2 : 0) + 3.5 + 3 * Math.sqrt(r[2] / most)} className="pt" />
            </g>
          ))}
        </svg>
      )}
      <p className="read" aria-live="polite">{shown ? <>{t("A {0} m: diferencia {1}, con {2} pares", num(shown[0]), num(shown[1], 2), num(shown[2]))}</> : rows.length === 0 ? t("No hay pares suficientes en esta dirección.") : t("Puntos más grandes: más pares de muestras.")}</p>
    </figure>
  );
}
