"use client";
import { useState } from "react";
import { num, signed } from "@/lib/format";
import { useWidth } from "@/lib/hooks";
import type { Axis, ValidationData } from "@/lib/pages";
import { DOMAINS } from "@/lib/scene";
import Curve from "./Curve";
import { linear } from "./scale";
import { useT } from "@/lib/lang";
import { msg, type Msg } from "@/lib/i18n";

const name = (d: string) => DOMAINS[d]?.name ?? d, ORDER = Object.keys(DOMAINS), sort = <T extends { domain: string }>(rows: T[]) => [...rows].sort((a, b) => ORDER.indexOf(a.domain) - ORDER.indexOf(b.domain));

/** Diferencia con el método de contraste, con lo que podría deberse al azar del muestreo. */
export function Bias({ rows }: { rows: ValidationData["bias"] }) {
  const t = useT();
  const [ref, width] = useWidth<HTMLDivElement>(), W = Math.max(width, 280), L = 86, R = 62, ROW = 46, all = rows.flatMap((r) => [r.difference_low, r.difference_high]);
  const x = linear(Math.min(-0.3, ...all), Math.max(0.3, ...all), L, W - R), B = ROW * rows.length + 6;
  return (
    <div ref={ref} className="lines">{width > 0 && <svg width={W} height={B + 26} viewBox={`0 0 ${W} ${B + 26}`} role="img" aria-label={t("Diferencia del kriging con el vecino más cercano")}>
      {[-0.2, 0, 0.2, 0.4].map((v) => <g key={v}><line x1={x(v)} x2={x(v)} y1={4} y2={B} className={v === 0 ? "zero" : "grid"} /><text x={x(v)} y={B + 18} textAnchor="middle">{signed(v * 100)} %</text></g>)}
      {sort(rows).map((r, i) => { const y = ROW * (i + 0.5) + 4, sure = r.difference_low > 0 || r.difference_high < 0; return <g key={r.domain} className={sure ? "tone-other" : "tone-base"}><text x={L - 10} y={y + 5} textAnchor="end" className="end">{t(name(r.domain))}</text><line x1={x(r.difference_low)} x2={x(r.difference_high)} y1={y} y2={y} className="span" /><circle cx={x(r.difference)} cy={y} r={7} /><text x={W - 4} y={y + 5} textAnchor="end" className="end">{signed(r.difference * 100)} %</text></g>; })}
    </svg>}</div>
  );
}

const AXES: Record<Axis, Msg> = { z: msg("Cota (msnm)"), x: msg("Este (m)"), y: msg("Norte (m)") };
/** Ley media por franjas: el modelo debe seguir a los datos a lo largo del yacimiento. */
export function Swaths({ rows }: { rows: ValidationData["swaths"] }) {
  const t = useT();
  const [domain, setDomain] = useState("BX"), [axis, setAxis] = useState<Axis>("z"), shown = rows.filter((r) => r.domain === domain && r.axis === axis).sort((a, b) => a.band_center - b.band_center);
  return (
    <>
      <div className="slice-bar"><fieldset className="pick"><legend>{t("Roca")}</legend>{ORDER.filter((d) => rows.some((r) => r.domain === d)).map((d) => <label key={d}><input type="radio" name="sd" checked={d === domain} onChange={() => setDomain(d)} /><i style={{ background: DOMAINS[d]?.color }} />{t(name(d))}</label>)}</fieldset>
        <fieldset className="pick"><legend>{t("Franjas por")}</legend>{(Object.keys(AXES) as Axis[]).map((a) => <label key={a}><input type="radio" name="sa" checked={a === axis} onChange={() => setAxis(a)} />{t(AXES[a]).split(" ")[0]}</label>)}</fieldset></div>
      <Curve xs={shown.map((r) => r.band_center)} series={[{ name: t("Muestras"), tone: "base", ys: shown.map((r) => r.composite_mean), thin: true }, { name: t("Vecino más cercano"), tone: "other", ys: shown.map((r) => r.nn_mean) }, { name: t("Kriging"), tone: "main", ys: shown.map((r) => r.ok_mean) }]}
        label={t("Ley media por franja en {0}", t(name(domain)).toLowerCase())} xName={t(AXES[axis])} xText={(x) => `${t(AXES[axis]).split(" ")[0]} ${num(x)}`} digits={2} unit=" g/t" hint={t("Ley media de cada franja (g/t). El kriging debería seguir al vecino más cercano, más suave.")} />
    </>
  );
}
/** Parte del error que se evita al esconder un sondaje o su plataforma completa. */
export function Skills({ rows }: { rows: ValidationData["skill"] }) {
  const t = useT();
  const top = Math.max(0.3, ...rows.map((r) => Math.abs(r.skill)));
  return <div className="scroll"><table><thead><tr><th scope="col">{t("Roca")}</th><th scope="col">{t("Sin su sondaje")}</th><th scope="col">{t("Sin su plataforma")}</th></tr></thead><tbody>{ORDER.filter((d) => rows.some((r) => r.domain === d)).map((d) => <tr key={d}><th scope="row">{t(name(d))}</th>{(["hole", "pad"] as const).map((s) => { const v = rows.find((r) => r.domain === d && r.scheme === s)?.skill; return v === undefined ? <td key={s}>{t("sin dato")}</td> : <td key={s}><span className={v < 0 ? "meter bad" : "meter"}><i style={{ width: `${(50 * Math.abs(v)) / top}%` }} /></span>{signed(v * 100)} %</td>; })}</tr>)}</tbody></table></div>;
}
