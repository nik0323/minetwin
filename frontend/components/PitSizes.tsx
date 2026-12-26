"use client";
import { useState } from "react";
import { amount, num } from "@/lib/format";
import type { MineData } from "@/lib/pages";
import Curve from "./Curve";
import { useT } from "@/lib/lang";

/** Rajos cada vez más grandes: cuál conviene al descontar el tiempo. */
export default function PitSizes({ nested }: { nested: MineData["nested"] }) {
  const t = useT();
  const usable = nested.filter((n) => n.revenue_factor >= 0.35), chosen = usable.reduce((best, n, i) => ((n.npv_plan_usd ?? -Infinity) > (usable[best]!.npv_plan_usd ?? -Infinity) ? i : best), 0), [at, setAt] = useState(chosen), p = usable[at], gain = usable[chosen]?.npv_plan_usd ?? null;
  if (!p) return <p className="read">{t("No hay rajos que comparar.")}</p>;
  return (
    <>
      <div className="cut"><label htmlFor="pit">{t.rich("Rajo óptimo si el oro valiera {0}", <output htmlFor="pit">{t("{0} USD/oz", num(p.price_usd_oz))}</output>)}</label><input id="pit" type="range" min={0} max={usable.length - 1} value={at} onChange={(e) => setAt(Number(e.target.value))} aria-valuetext={t("{0} dólares por onza", num(p.price_usd_oz))} /></div>
      <dl className="facts" aria-live="polite">
        <div><dt>{t("Mineral")}</dt><dd>{num(p.ore_t / 1e6)} <small>{t("millones de t")}</small></dd></div><div><dt>{t("Roca sin valor por cada tonelada")}</dt><dd>{num(p.strip_ratio, 1)} <small>t</small></dd></div>
        <div><dt>{t("Oro que se recupera")}</dt><dd>{num(p.recovered_ounces / 1e6, 2)} <small>{t("millones de oz")}</small></dd></div><div><dt>{t("Ganancia del mejor plan")}</dt><dd>{p.npv_plan_usd === null ? t("sin plan") : p.npv_plan_usd < 0 ? t("no alcanza") : num(p.npv_plan_usd / 1e6)} {p.npv_plan_usd !== null && p.npv_plan_usd >= 0 && <small>{t("millones USD")}</small>}</dd></div></dl>
      <Curve xs={usable.map((n) => n.price_usd_oz)} marker={p.price_usd_oz} series={[{ name: t("Sin contar el tiempo ni la inversión"), tone: "base", ys: usable.map((n) => n.value_usd / 1e6) }, { name: t("Ganancia real del mejor plan"), tone: "main", ys: usable.map((n) => (n.npv_plan_usd === null ? null : n.npv_plan_usd / 1e6)) }]} label={t("Valor según el tamaño del rajo")} xName={t("Precio con que se diseña (USD/oz)")} xText={(x) => t("Diseñado con {0} USD/oz", num(x))} digits={0} unit={" " + t("millones USD")} hint={t("Más a la derecha, más grande. Todos se evalúan con el precio base. El plan elegido termina en el rajo de {0} USD/oz{1}.", num(usable[chosen]!.price_usd_oz), gain === null ? "" : gain < 0 ? t(", y le faltan {0} para rendir lo exigido", amount(t, gain)) : t(", y gana {0}", amount(t, gain)))} />
    </>
  );
}
