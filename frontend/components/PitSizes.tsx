"use client";
import { useState } from "react";
import { amount, num } from "@/lib/format";
import type { MineData } from "@/lib/pages";
import Curve from "./Curve";

/** Rajos cada vez más grandes: cuál conviene al descontar el tiempo. */
export default function PitSizes({ nested }: { nested: MineData["nested"] }) {
  const usable = nested.filter((n) => n.revenue_factor >= 0.35), chosen = usable.reduce((best, n, i) => ((n.npv_plan_usd ?? -Infinity) > (usable[best]!.npv_plan_usd ?? -Infinity) ? i : best), 0), [at, setAt] = useState(chosen), p = usable[at], gain = usable[chosen]?.npv_plan_usd ?? null;
  if (!p) return <p className="read">No hay rajos que comparar.</p>;
  return (
    <>
      <div className="cut"><label htmlFor="pit">Rajo óptimo si el oro valiera <output htmlFor="pit">{num(p.price_usd_oz)} USD/oz</output></label><input id="pit" type="range" min={0} max={usable.length - 1} value={at} onChange={(e) => setAt(Number(e.target.value))} aria-valuetext={`${num(p.price_usd_oz)} dólares por onza`} /></div>
      <dl className="facts" aria-live="polite">
        <div><dt>Mineral</dt><dd>{num(p.ore_t / 1e6)} <small>millones de t</small></dd></div><div><dt>Roca sin valor por cada tonelada</dt><dd>{num(p.strip_ratio, 1)} <small>t</small></dd></div>
        <div><dt>Oro que se recupera</dt><dd>{num(p.recovered_ounces / 1e6, 2)} <small>millones de oz</small></dd></div><div><dt>Ganancia del mejor plan</dt><dd>{p.npv_plan_usd === null ? "sin plan" : p.npv_plan_usd < 0 ? "no alcanza" : num(p.npv_plan_usd / 1e6)} {p.npv_plan_usd !== null && p.npv_plan_usd >= 0 && <small>millones USD</small>}</dd></div></dl>
      <Curve xs={usable.map((n) => n.price_usd_oz)} marker={p.price_usd_oz} series={[{ name: "Sin contar el tiempo ni la inversión", tone: "base", ys: usable.map((n) => n.value_usd / 1e6) }, { name: "Ganancia real del mejor plan", tone: "main", ys: usable.map((n) => (n.npv_plan_usd === null ? null : n.npv_plan_usd / 1e6)) }]} label="Valor según el tamaño del rajo" xName="Precio con que se diseña (USD/oz)" xText={(x) => `Diseñado con ${num(x)} USD/oz`} digits={0} unit=" millones USD" hint={`Más a la derecha, más grande. Todos se evalúan con el precio base. El plan elegido termina en el rajo de ${num(usable[chosen]!.price_usd_oz)} USD/oz${gain === null ? "" : gain < 0 ? `, y le faltan ${amount(gain)} para rendir lo exigido` : `, y gana ${amount(gain)}`}.`} />
    </>
  );
}
