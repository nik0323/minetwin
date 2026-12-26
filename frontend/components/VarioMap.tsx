"use client";
import { useMemo, useState } from "react";
import { num } from "@/lib/format";
import { CELL, contour, COVERED, type Plane, type Vario } from "@/lib/variogram";

const LOW = [11, 72, 84], HIGH = [226, 236, 236], S = COVERED;
export const RAMP = `linear-gradient(90deg, rgb(${LOW}), rgb(${HIGH}))`;
/** Escala común a los tres mapas: del 5 % al 95 % de γ, para que las celdas extremas no laven el resto. */
export function limits(v: Vario): [number, number] {
  const all = Object.values(v.maps).flat().map((c) => c[2]).sort((a, b) => a - b), q = (f: number) => all[Math.floor((all.length - 1) * f)] ?? 0;
  return [q(0.05), q(0.95)];
}
const EDGES: Record<Plane, [string, string, string, string]> = {
  horizontal: ["N", "S", "E", "O"], mayor: ["arriba", "abajo", "", ""], menor: ["arriba", "abajo", "", ""],
};

/** Diferencia media entre muestras según hacia dónde y cuán lejos están, en un plano. */
export default function VarioMap({ v, plane, azimuth, title, children }: { v: Vario; plane: Plane; azimuth: number; title: string; children: React.ReactNode }) {
  const [hover, set] = useState<number | null>(null);
  const cells = v.maps[plane], [low, high] = useMemo(() => limits(v), [v]);
  const line = useMemo(() => contour(v, plane, azimuth).map(([x, y]) => `${x.toFixed(1)},${(-y).toFixed(1)}`).join(" "), [v, plane, azimuth]);
  const a = (azimuth * Math.PI) / 180, shown = hover === null ? null : cells[hover], id = `in-${plane}`, [top, bottom, right, left] = EDGES[plane];
  return (
    <figure className="map">
      <figcaption><h3>{title}</h3><p>{children}</p></figcaption>
      <svg viewBox="-226 -226 452 452" role="img" aria-label={`Mapa variográfico: ${title.toLowerCase()}`} onPointerLeave={() => set(null)}>
        <defs><clipPath id={id}><rect x={-S} y={-S} width={2 * S} height={2 * S} /></clipPath></defs>
        <rect x={-S} y={-S} width={2 * S} height={2 * S} className="map-void" />
        {cells.map((c, i) => {
          const t = Math.min(1, Math.max(0, (c[2] - low) / (high - low || 1)));
          return <rect key={i} x={c[0] - CELL / 2} y={-c[1] - CELL / 2} width={CELL + 0.4} height={CELL + 0.4} className={hover === i ? "on" : undefined}
            fill={`rgb(${LOW.map((l, k) => Math.round(l + (HIGH[k]! - l) * t))})`} onPointerEnter={() => set(i)} />;
        })}
        <g clipPath={`url(#${id})`} pointerEvents="none">
          <polyline points={line} className="iso-halo" /><polyline points={line} className="iso" />
          {plane === "horizontal" && <line x1={-300 * Math.sin(a)} y1={300 * Math.cos(a)} x2={300 * Math.sin(a)} y2={-300 * Math.cos(a)} className="dir" />}
        </g>
        <text x={0} y={-208} textAnchor="middle">{top}</text><text x={0} y={219} textAnchor="middle">{bottom}</text>
        <text x={213} y={5} textAnchor="middle">{right}</text><text x={-213} y={5} textAnchor="middle">{left}</text>
      </svg>
      <p className="read" aria-live="polite">{shown ? <>A {num(Math.hypot(shown[0], shown[1]))} m: diferencia {num(shown[2], 2)}, con {num(shown[3])} pares</> : `De −${S} a ${S} metros en cada sentido.`}</p>
    </figure>
  );
}
