"use client";
import { useState } from "react";
import { num } from "@/lib/format";
import type { CurvePoint, ResourcesData } from "@/lib/pages";
import { DOMAINS } from "@/lib/scene";
import Curve from "./Curve";

const CASES = ["TOTAL", ...Object.keys(DOMAINS)];
/** La pregunta central de un recurso: cuánto hay depende de la ley mínima que se acepte. */
export default function Tonnage({ data, start }: { data: ResourcesData; start: number }) {
  const [rock, setRock] = useState("TOTAL"), curve = data.curve.filter((p) => p.domain === rock).sort((a, b) => a.cutoff_gpt - b.cutoff_gpt), cuts = curve.map((p) => p.cutoff_gpt);
  const [at, setAt] = useState(Math.max(0, cuts.findIndex((c) => Math.abs(c - start) < 1e-9))), p = curve[at], shown = curve.filter((k) => k.cutoff_gpt <= 3);
  if (!p) return null;
  const col = (f: (k: CurvePoint) => number | null) => shown.map(f), cats = data.categories.filter((c) => Math.abs(c.cutoff_gpt - p.cutoff_gpt) < 1e-9), all = cats.reduce((s, c) => s + c.ounces_p50, 0);
  return (
    <>
      <div className="slice-bar"><fieldset className="pick"><legend>Roca</legend>{CASES.map((d) => <label key={d}><input type="radio" name="rock" checked={d === rock} onChange={() => setRock(d)} />{d !== "TOTAL" && <i style={{ background: DOMAINS[d]?.color }} />}{d === "TOTAL" ? "Todas" : DOMAINS[d]?.name}</label>)}</fieldset></div>
      <div className="cut"><label htmlFor="cut">Ley de corte: solo cuenta la roca con al menos <output htmlFor="cut">{num(p.cutoff_gpt, 2)} g/t</output></label>
        <input id="cut" type="range" min={0} max={cuts.length - 1} value={at} onChange={(e) => setAt(Number(e.target.value))} aria-valuetext={`${num(p.cutoff_gpt, 2)} gramos por tonelada`} /></div>
      <dl className="facts" aria-live="polite">
        <div><dt>Oro</dt><dd>{num(p.ounces_p50 / 1e6, 2)} <small>millones de onzas</small></dd></div><div><dt>En 8 de cada 10 simulaciones</dt><dd>{num(p.ounces_p10 / 1e6, 2)} a {num(p.ounces_p90 / 1e6, 2)}</dd></div>
        <div><dt>Roca</dt><dd>{num(p.tonnes_p50 / 1e6, 1)} <small>millones de toneladas</small></dd></div><div><dt>Ley media</dt><dd>{p.grade_gpt_p50 === null ? "sin dato" : num(p.grade_gpt_p50, 2)} <small>g/t</small></dd></div></dl>
      <div className="grid-2 plain">
        <div><h3>Millones de onzas</h3><Curve xs={shown.map((k) => k.cutoff_gpt)} marker={Math.min(3, p.cutoff_gpt)} series={[{ name: "Simulación", tone: "main", ys: col((k) => k.ounces_p50 / 1e6), low: col((k) => k.ounces_p10 / 1e6), high: col((k) => k.ounces_p90 / 1e6) }, { name: "Kriging", tone: "other", ys: col((k) => k.ounces_ok / 1e6) }]} label="Onzas según la ley de corte" xName="Ley de corte (g/t)" xText={(x) => `Sobre ${num(x, 2)} g/t`} digits={2} hint="Al subir la ley de corte queda menos oro. La franja es el rango de la simulación." /></div>
        <div><h3>Ley media (g/t)</h3><Curve xs={shown.map((k) => k.cutoff_gpt)} marker={Math.min(3, p.cutoff_gpt)} series={[{ name: "Simulación", tone: "main", ys: col((k) => k.grade_gpt_p50), low: col((k) => k.grade_gpt_p10), high: col((k) => k.grade_gpt_p90) }, { name: "Kriging", tone: "other", ys: col((k) => k.grade_gpt_ok) }]} label="Ley media según la ley de corte" xName="Ley de corte (g/t)" xText={(x) => `Sobre ${num(x, 2)} g/t`} digits={2} hint={`Pero lo que queda es más rico.${shown.filter((k) => k.cutoff_gpt > 0).every((k) => (k.grade_gpt_ok ?? 0) <= (k.grade_gpt_p50 ?? 0)) ? " El kriging da menos porque suaviza las leyes." : ""}`} /></div>
      </div>
      {rock === "TOTAL" && all > 0 && <div className="shares"><h3>Qué tan seguro es</h3><div aria-hidden>{cats.map((c) => <i key={c.category} data-kind={c.category} style={{ width: `${(100 * c.ounces_p50) / all}%` }} />)}</div>
        <ul>{cats.map((c) => <li key={c.category} data-kind={c.category}><b>{c.category}</b> {num((100 * c.ounces_p50) / all, 1)} % del oro</li>)}</ul></div>}
    </>
  );
}
