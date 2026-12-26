"use client";
import { useMemo, useState } from "react";
import { num } from "@/lib/format";
import { contour, type Limits, type Plane, type Vario } from "@/lib/variogram";
import { msg, type Msg } from "@/lib/i18n";
import { useT } from "@/lib/lang";

const LOW = [34, 34, 59], HIGH = [240, 228, 222];
export const RAMP = `linear-gradient(90deg, rgb(${LOW}), rgb(${HIGH}))`;
/** Escala común a los tres mapas: del 5 % al 95 % de γ, para que las celdas extremas no laven el resto. */
export function scale(v: Vario): [number, number] {
  const all = Object.values(v.maps).flat().map((c) => c[2]).sort((a, b) => a - b), q = (f: number) => all[Math.floor((all.length - 1) * f)] ?? 0;
  return [q(0.05), q(0.95)];
}
/** Rótulos de arriba, abajo, derecha e izquierda. En los cortes, los lados llevan su azimut. */
function edges(plane: Plane, major: number): [Msg, Msg, string | Msg, string | Msg] {
  if (plane === "horizontal") return [msg("N"), msg("S"), msg("E"), msg("O")];
  const right = (major + (plane === "menor" ? 90 : 0)) % 360;
  return [msg("arriba"), msg("abajo"), `${right}°`, `${(right + 180) % 360}°`];
}

/** Diferencia media entre muestras según hacia dónde y cuán lejos están, en un plano. */
export default function VarioMap({ v, plane, azimuth, title, limits, children }: { v: Vario; plane: Plane; azimuth: number; title: string; limits: Limits; children: React.ReactNode }) {
  const t = useT();
  const [hover, set] = useState<number | null>(null);
  const cells = v.maps[plane], [low, high] = useMemo(() => scale(v), [v]);
  const S = limits.covered_m, CELL = limits.cell_m, M = S * 1.18;
  const line = useMemo(() => contour(v, plane, azimuth).map(([x, y]) => `${x.toFixed(1)},${(-y).toFixed(1)}`).join(" "), [v, plane, azimuth]);
  const a = (azimuth * Math.PI) / 180, shown = hover === null ? null : cells[hover], id = `in-${plane}`, [top, bottom, right, left] = edges(plane, v.azimuth_deg);
  return (
    <figure className="map">
      <figcaption><h3>{title}</h3><p>{children}</p></figcaption>
      <svg viewBox={`${-M} ${-M} ${2 * M} ${2 * M}`} role="img" aria-label={t("Mapa variográfico: {0}", title.toLowerCase())} onPointerLeave={(e) => { if (e.pointerType !== "touch") set(null); }}>
        <defs><clipPath id={id}><rect x={-S} y={-S} width={2 * S} height={2 * S} /></clipPath></defs>
        <rect x={-S} y={-S} width={2 * S} height={2 * S} className="map-void" />
        {cells.map((c, i) => {
          const t = Math.min(1, Math.max(0, (c[2] - low) / (high - low || 1)));
          return <rect key={i} x={c[0] - CELL / 2} y={-c[1] - CELL / 2} width={CELL + 0.4} height={CELL + 0.4} className={hover === i ? "on" : undefined}
            fill={`rgb(${LOW.map((l, k) => Math.round(l + (HIGH[k]! - l) * t))})`} onPointerEnter={() => set(i)} />;
        })}
        <g clipPath={`url(#${id})`} pointerEvents="none">
          <polyline points={line} className="iso-halo" /><polyline points={line} className="iso" />
          {plane === "horizontal" && <line x1={-2 * S * Math.sin(a)} y1={2 * S * Math.cos(a)} x2={2 * S * Math.sin(a)} y2={-2 * S * Math.cos(a)} className="dir" />}
        </g>
        <text x={0} y={-S - 8} textAnchor="middle">{t(top)}</text><text x={0} y={S + 19} textAnchor="middle">{t(bottom)}</text>
        <text x={S + 5} y={5}>{t(right)}</text><text x={-S - 5} y={5} textAnchor="end">{t(left)}</text>
      </svg>
      <p className="read" aria-live="polite">{shown ? <>{t("A {0} m: diferencia {1}, con {2} pares", num(Math.hypot(shown[0], shown[1])), num(shown[2], 2), num(shown[3]))}</> : t("De −{0} a {1} metros en cada sentido. Toca una celda para leerla.", S, S)}</p>
    </figure>
  );
}
