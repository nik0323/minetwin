"use client";
import { useState } from "react";
import { num } from "@/lib/format";
import type { CurvePoint, ResourcesData } from "@/lib/pages";
import { DOMAINS } from "@/lib/scene";
import Curve from "./Curve";
import { useT } from "@/lib/lang";

const CASES = ["TOTAL", ...Object.keys(DOMAINS)];
/** La pregunta central de un recurso: cuánto hay depende de la ley mínima que se acepte. */
export default function Tonnage({ data, start }: { data: ResourcesData; start: number }) {
  const t = useT();
  const [rock, setRock] = useState("TOTAL"), curve = data.curve.filter((p) => p.domain === rock).sort((a, b) => a.cutoff_gpt - b.cutoff_gpt), cuts = curve.map((p) => p.cutoff_gpt);
  const [at, setAt] = useState(Math.max(0, cuts.findIndex((c) => Math.abs(c - start) < 1e-9))), p = curve[at], shown = curve.filter((k) => k.cutoff_gpt <= 3);
  if (!p) return null;
  const col = (f: (k: CurvePoint) => number | null) => shown.map(f), cats = data.categories.filter((c) => Math.abs(c.cutoff_gpt - p.cutoff_gpt) < 1e-9), all = cats.reduce((s, c) => s + c.ounces_p50, 0);
  return (
    <>
      <div className="slice-bar"><fieldset className="pick"><legend>{t("Roca")}</legend>{CASES.map((d) => <label key={d}><input type="radio" name="rock" checked={d === rock} onChange={() => setRock(d)} />{d !== "TOTAL" && <i style={{ background: DOMAINS[d]?.color }} />}{d === "TOTAL" ? t("Todas") : t(DOMAINS[d]!.name)}</label>)}</fieldset></div>
      <div className="cut"><label htmlFor="cut">{t.rich("Ley de corte: solo cuenta la roca con al menos {0}", <output htmlFor="cut">{num(p.cutoff_gpt, 2)} g/t</output>)}</label>
        <input id="cut" type="range" min={0} max={cuts.length - 1} value={at} onChange={(e) => setAt(Number(e.target.value))} aria-valuetext={t("{0} gramos por tonelada", num(p.cutoff_gpt, 2))} /></div>
      <dl className="facts" aria-live="polite">
        <div><dt>{t("Oro")}</dt><dd>{num(p.ounces_p50 / 1e6, 2)} <small>{t("millones de onzas")}</small></dd></div><div><dt>{t("En 8 de cada 10 simulaciones")}</dt><dd>{t("{0} a {1}", num(p.ounces_p10 / 1e6, 2), num(p.ounces_p90 / 1e6, 2))}</dd></div>
        <div><dt>{t("Roca")}</dt><dd>{num(p.tonnes_p50 / 1e6, 1)} <small>{t("millones de toneladas")}</small></dd></div><div><dt>{t("Ley media")}</dt><dd>{p.grade_gpt_p50 === null ? t("sin dato") : num(p.grade_gpt_p50, 2)} <small>g/t</small></dd></div></dl>
      <div className="grid-2 plain">
        <div><h3>{t("Millones de onzas")}</h3><Curve xs={shown.map((k) => k.cutoff_gpt)} marker={Math.min(3, p.cutoff_gpt)} series={[{ name: t("Simulación"), tone: "main", ys: col((k) => k.ounces_p50 / 1e6), low: col((k) => k.ounces_p10 / 1e6), high: col((k) => k.ounces_p90 / 1e6) }, { name: t("Kriging"), tone: "other", ys: col((k) => k.ounces_ok / 1e6) }]} label={t("Onzas según la ley de corte")} xName={t("Ley de corte (g/t)")} xText={(x) => t("Sobre {0} g/t", num(x, 2))} digits={2} hint={t("Al subir la ley de corte queda menos oro. La franja es el rango de la simulación.")} /></div>
        <div><h3>{t("Ley media (g/t)")}</h3><Curve xs={shown.map((k) => k.cutoff_gpt)} marker={Math.min(3, p.cutoff_gpt)} series={[{ name: t("Simulación"), tone: "main", ys: col((k) => k.grade_gpt_p50), low: col((k) => k.grade_gpt_p10), high: col((k) => k.grade_gpt_p90) }, { name: t("Kriging"), tone: "other", ys: col((k) => k.grade_gpt_ok) }]} label={t("Ley media según la ley de corte")} xName={t("Ley de corte (g/t)")} xText={(x) => t("Sobre {0} g/t", num(x, 2))} digits={2} hint={t("Pero lo que queda es más rico.{0}", shown.filter((k) => k.cutoff_gpt > 0).every((k) => (k.grade_gpt_ok ?? 0) <= (k.grade_gpt_p50 ?? 0)) ? " " + t("El kriging da menos porque suaviza las leyes.") : "")} /></div>
      </div>
      {rock === "TOTAL" && all > 0 && <div className="shares"><h3>{t("Qué tan seguro es")}</h3><div aria-hidden>{cats.map((c) => <i key={c.category} data-kind={c.category} style={{ width: `${(100 * c.ounces_p50) / all}%` }} />)}</div>
        <ul>{cats.map((c) => <li key={c.category} data-kind={c.category}>{t.rich("{0} {1} % del oro", <b>{t(c.category)}</b>, num((100 * c.ounces_p50) / all, 1))}</li>)}</ul></div>}
    </>
  );
}
