"use client";
import { useState } from "react";
import { num, signed } from "@/lib/format";
import { verdict, type GrindingData } from "@/lib/grinding";
import { useT } from "@/lib/lang";

/** Qué pasa al cambiar el tamaño, según si el molino ya usa toda su potencia. Los números vienen calculados de la API. */
export default function GrindingDecision({ data }: { data: GrindingData }) {
  const t = useT(), last = data.targets.length - 1, start = data.targets.findIndex((to) => to.step === -Math.round(data.finer * 100));
  const [full, setFull] = useState(true), [at, setAt] = useState(Math.max(0, start)), to = data.targets[at]!;
  const size = t("{0} µm", num(to.size_um)), change = to.step === 0 ? t("la actual") : to.step < 0 ? t("{0} % más fina", -to.step) : t("{0} % más gruesa", to.step);
  const facts: [string, string, string][] = [
    [t("Energía por tonelada"), signed(to.extra_kwh_t, 1), t("kWh/t")],
    [t("Tonelaje por hora"), full ? signed(to.throughput_change * 100, 1) : "0", full ? "%" : t("%: no cambia")],
    [t("Recuperación"), signed(to.recovery_gain, 2), t("puntos ({0} a {1})", signed(to.recovery_low, 2), signed(to.recovery_high, 2))],
    [t("Oro por hora"), signed((full ? to.gold_full : to.gold_spare) * 100, 1), "%"],
  ];
  return (
    <>
      <p className="intro">{t("Con el molino a tope, moler más fino obliga a pasar menos mineral. Si le sobra potencia, solo cuesta energía.")}</p>
      <div className="presets" role="group" aria-label={t("Estado del molino")}>
        {[t("El molino está a tope"), t("Le sobra potencia")].map((name, i) => <button key={name} type="button" aria-pressed={full === (i === 0)} onClick={() => setFull(i === 0)}>{name}</button>)}
      </div>
      <div className="cut"><label htmlFor="grind-size">{t("Tamaño de la molienda")}</label> <output htmlFor="grind-size">{size}</output> <small>{change}</small>
        <input id="grind-size" type="range" min={0} max={last} step={1} value={at} aria-valuetext={`${size}, ${change}`} onChange={(e) => setAt(Number(e.target.value))} /></div>
      <dl className="facts" aria-live="polite">{facts.map(([name, value, unit]) => <div key={name}><dt>{name}</dt><dd>{value} <small>{unit}</small></dd></div>)}</dl>
      <p aria-live="polite"><b>{verdict(t, to, full)}</b></p>
      <p className="read">{t("El control llega hasta donde los datos comparan dentro de una semana. La energía sale de la ley de Bond con valores supuestos: índice de trabajo de {0} kWh/t, mineral que entra de {1} µm, {2} USD/kWh y oro a {3} USD/oz.", num(data.work_index), num(data.feed_um), num(data.energy_usd_kwh, 2), num(data.gold_usd_oz))}</p>
    </>
  );
}
