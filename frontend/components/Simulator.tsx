"use client";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { baseParams, changes, fromQuery, presets, toQuery } from "@/lib/cases";
import { findings, type Level } from "@/lib/findings";
import { millions, num, signed, withUnit } from "@/lib/format";
import { useCase, useDrivers, usePriceCurve } from "@/lib/hooks";
import type { Assumptions, Distribution, Lever, LeverName, Params, Plan } from "@/lib/types";
import Cascade from "./Cascade";
import CashFlow from "./CashFlow";
import Drivers from "./Drivers";
import Method from "./Method";
import PriceCurve from "./PriceCurve";
import Source from "./Source";
import { useT } from "@/lib/lang";
import { msg, type Msg, type T } from "@/lib/i18n";

const LEVELS: Record<Level, Msg> = { problema: msg("Problema"), atencion: msg("Atención"), bien: msg("Bien") };

function Control({ lever, value, info, onChange }: { lever: Lever; value: number; info: Assumptions; onChange: (name: LeverName, value: number) => void }) {
  const t = useT();
  const from = info.assumptions.find((a) => a.key === lever.assumption), id = `lever-${lever.name}`;
  const base = (lever.value - lever.min) / (lever.max - lever.min), moved = Math.abs(value - lever.value) > 1e-9;
  return (
    <div className="lever">
      <div className="lever-top"><label htmlFor={id}>{t(lever.label)}</label>{from && <Source from={from} />}<output htmlFor={id} className={moved ? "moved" : ""}>{withUnit(t, value, lever.unit)}</output></div>
      <div className="lever-track" style={{ "--base": base } as React.CSSProperties}>
        <input id={id} type="range" min={lever.min} max={lever.max} step={lever.step} value={value} aria-describedby={`${id}-help`}
          aria-valuetext={withUnit(t, value, lever.unit)} onChange={(e) => onChange(lever.name, Number(e.target.value))} />
        <i aria-hidden className="base-mark" />
      </div>
      <p id={`${id}-help`}>{t(lever.help)}</p>
    </div>
  );
}

function Answer({ npv, base, empty, stale }: { npv: number | null; base: number; empty: string; stale: boolean }) {
  const t = useT();
  const even = npv !== null && Math.round(npv / 1e6) === 0;
  const gap = npv === null ? 0 : Math.round(npv / 1e6) - Math.round(base / 1e6);
  return (
    <div className={`answer ${even || npv === null ? "" : npv < 0 ? "is-loss" : "is-gain"} ${stale ? "stale" : ""}`} aria-live="polite" aria-busy={stale}>
      {npv !== null ? <>
        <p className="answer-main">{even ? <strong>{t("Rinde justo lo exigido")}</strong> : t.rich(npv < 0 ? msg("Faltan {0} millones de dólares") : msg("Gana {0} millones de dólares"), <strong>{num(Math.abs(Math.round(npv / 1e6)))}</strong>)}</p>
        <p className="answer-sub">{gap === 0 ? t("Igual que el caso base.") : t("{0} millones {1} que el caso base.", num(Math.abs(gap)), gap > 0 ? t("más") : t("menos"))} <span>{npv < 0 ? t("Para rendir la tasa que se le exige, ya descontados inversión, costos e impuestos.") : t("Ya descontados inversión, costos, impuestos y lo que cuesta esperar.")}</span></p>
      </> : <p className="answer-main">{empty}</p>}
    </div>
  );
}

const Facts = ({ plan, t }: { plan: Plan; t: T }) => (
  <dl className="facts">
    <div><dt>{t("Inversión inicial")}</dt><dd>{millions(plan.years.reduce((s, y) => s + y.capex_usd, 0))} <small>{t("millones USD")}</small></dd></div>
    <div><dt>{t("Rentabilidad al año")}</dt><dd>{plan.irr === null ? t("no tiene") : <>{num(plan.irr * 100, 1)} <small>{t("% (TIR)")}</small></>}</dd></div>
    <div><dt>{t("La inversión vuelve en")}</dt><dd>{plan.payback_years === null ? t("nunca") : <>{num(plan.payback_years, 1)} <small>{t("años de operación")}</small></>}</dd></div>
    <div><dt>{t("La mina opera")}</dt><dd>{num(plan.operating_years, 1)} <small>{t("años")}</small></dd></div>
  </dl>
);

export default function Simulator({ info, risk, unsold }: { info: Assumptions; risk: Distribution; unsold: number }) {
  const t = useT();
  const { levers, last_price: last } = info;
  const search = useSearchParams().toString(), written = useRef(search);
  const [params, setParams] = useState<Params>(() => fromQuery(search, levers));
  const [attempt, retry] = useState(0);
  const move = useCallback((set: Partial<Params>, from?: Params) => setParams((old) => ({ ...(from ?? old), ...set })), []);
  const query = toQuery(params, levers);
  useEffect(() => {
    // La dirección guarda el caso, sin llenar el historial ni llamar al servidor.
    const timer = setTimeout(() => {
      written.current = query.slice(1);
      window.history.replaceState(null, "", window.location.pathname + query);
    }, 300);
    return () => clearTimeout(timer);
  }, [query]);
  useEffect(() => {
    // Otro la cambió: el menú o un enlace.
    if (search === written.current) return;
    written.current = search;
    setParams(fromQuery(search, levers));
  }, [search, levers]);
  const { shown, error, stale } = useCase(params, levers, attempt);
  // Todo lo que explica el resultado usa los supuestos que lo produjeron, no los que se están moviendo.
  const result = shown?.result ?? null, solved = shown?.params ?? null;
  const curve = usePriceCurve(solved, levers, attempt), drivers = useDrivers(levers, result !== null, attempt);
  const plan = result?.feasible ? result : null, untouched = (p: Params) => Object.keys(changes(p, levers)).length === 0;
  const cases = useMemo(() => presets(t, levers, last?.price_usd_oz ?? null), [t, levers, last]);
  // El caso base ya viene calculado: se muestra sin esperar.
  const npv = plan?.npv_usd ?? (result === null && untouched(params) ? risk.npv_usd : null);
  const active = cases.findIndex((c) => toQuery({ ...baseParams(levers), ...c.set }, levers) === query);
  const notes = result && solved && findings(t, result, { params: solved, breakeven: curve.state === "lista" ? curve.breakeven : null, lastPrice: last?.price_usd_oz ?? null, lossShare: untouched(solved) ? risk.negative_share : null, unsold: untouched(solved) ? unsold : null });
  const empty = result !== null ? t("No hay mineral que pague la planta") : error ? t("Sin resultado") : t("Calculando…");
  return (
    <div className="sim">
      <section className="levers" aria-labelledby="levers-title">
        <h2 id="levers-title">{t("Mueve los supuestos")}</h2>
        <div className="presets" role="group" aria-label={t("Casos armados")}>
          {cases.map((c, i) => <button key={c.label} type="button" aria-pressed={i === active} onClick={() => move(c.set, baseParams(levers))}>{c.label}</button>)}
        </div>
        {levers.map((l) => <Control key={l.name} lever={l} value={params[l.name]} info={info} onChange={(name, value) => move({ [name]: value })} />)}
        <p className="hint">{t("La marca bajo cada control es el caso base.")}</p>
      </section>
      <div className="results">
        <Answer npv={npv} base={risk.npv_usd} empty={empty} stale={stale && result !== null} />
        {error && <p className="error" role="alert">{t.rich("No se pudo calcular: {0}.{1} {2}", t(error), result !== null && " " + t("Lo que se ve es del caso anterior."), <button type="button" onClick={() => retry((n) => n + 1)}>{t("Calcular de nuevo")}</button>)}</p>}
        <div className={stale ? "stale body" : "body"}>
          {plan && <Facts plan={plan} t={t} />}
          {notes && <section className="findings" aria-labelledby="notes-title"><h2 id="notes-title">{t("Qué mirar")}</h2>
            <ul>{notes.map((f) => <li key={f.title} className={`level-${f.level}`}><b className="level">{t(LEVELS[f.level])}</b><div><h3>{f.title}</h3><p>{f.text}</p></div></li>)}</ul></section>}
          {plan && <div className="grid-2"><Cascade plan={plan} /><CashFlow plan={plan} /></div>}
        </div>
        <div className="grid-2">
          <PriceCurve curve={curve} price={solved?.price_usd_oz ?? null} npv={plan?.npv_usd ?? null} last={last} />
          <Drivers drivers={drivers} base={risk.npv_usd} />
        </div>
        <Method of="van" />
        <Method of="caso" />
        {plan && <details className="years"><summary>{t("Ver los números en tablas")}</summary><div className="scroll"><table>
          <thead><tr>{[t("Año"), t("Roca (Mt)"), t("Mineral (Mt)"), t("Ventas"), t("Costos"), t("Inversión"), t("Impuestos y regalías"), t("Queda")].map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
          <tbody>{plan.years.map((y) => <tr key={y.year}><th scope="row">{y.year}</th><td>{num(y.rock_t / 1e6, 1)}</td><td>{num(y.ore_t / 1e6, 1)}</td><td>{millions(y.sales_usd)}</td><td>{millions(y.costs_usd)}</td><td>{millions(y.capex_usd)}</td><td>{millions(y.taxes_usd + y.private_royalty_usd)}</td><td>{signed(y.cash_usd / 1e6)}</td></tr>)}</tbody>
        </table></div><p>{t("Dinero en millones de dólares de cada año, sin descontar.")}</p>
          {curve.state === "lista" && curve.points.length > 0 && <><div className="scroll"><table>
            <thead><tr><th scope="col">{t("Precio del oro (USD/oz)")}</th>{curve.points.map((p) => <th key={p.price} scope="col">{num(p.price)}</th>)}</tr></thead>
            <tbody><tr><th scope="row">{t("Resultado")}</th>{curve.points.map((p) => <td key={p.price}>{signed(p.npv / 1e6)}</td>)}</tr></tbody>
          </table></div><p>{t("Resultado del mismo caso con otros precios, en millones de dólares de hoy.")}</p></>}</details>}
      </div>
    </div>
  );
}
