"use client";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { baseParams, changes, fromQuery, presets, toQuery } from "@/lib/cases";
import { findings, type Level } from "@/lib/findings";
import { amount, millions, num, signed, withUnit } from "@/lib/format";
import { useCase, useDrivers, usePriceCurve } from "@/lib/hooks";
import type { Assumptions, Distribution, Lever, LeverName, Params, Plan } from "@/lib/types";
import Cascade from "./Cascade";
import CashFlow from "./CashFlow";
import Drivers from "./Drivers";
import Method from "./Method";
import PriceCurve from "./PriceCurve";
import Source from "./Source";

const LEVELS: Record<Level, string> = { problema: "Problema", atencion: "Atención", bien: "Bien" };

function Control({ lever, value, info, onChange }: { lever: Lever; value: number; info: Assumptions; onChange: (name: LeverName, value: number) => void }) {
  const from = info.assumptions.find((a) => a.key === lever.assumption), id = `lever-${lever.name}`;
  const base = (lever.value - lever.min) / (lever.max - lever.min), moved = Math.abs(value - lever.value) > 1e-9;
  return (
    <div className="lever">
      <div className="lever-top"><label htmlFor={id}>{lever.label}</label>{from && <Source from={from} />}<output htmlFor={id} className={moved ? "moved" : ""}>{withUnit(value, lever.unit)}</output></div>
      <div className="lever-track" style={{ "--base": base } as React.CSSProperties}>
        <input id={id} type="range" min={lever.min} max={lever.max} step={lever.step} value={value} aria-describedby={`${id}-help`}
          aria-valuetext={withUnit(value, lever.unit)} onChange={(e) => onChange(lever.name, Number(e.target.value))} />
        <i aria-hidden className="base-mark" />
      </div>
      <p id={`${id}-help`}>{lever.help}</p>
    </div>
  );
}

function Answer({ npv, base, empty, stale }: { npv: number | null; base: number; empty: string; stale: boolean }) {
  const even = npv !== null && Math.round(npv / 1e6) === 0;
  const gap = npv === null ? 0 : Math.round(npv / 1e6) - Math.round(base / 1e6);
  return (
    <div className={`answer ${even || npv === null ? "" : npv < 0 ? "is-loss" : "is-gain"} ${stale ? "stale" : ""}`} aria-live="polite" aria-busy={stale}>
      {npv !== null ? <>
        <p className="answer-main">{even ? <strong>Rinde justo lo exigido</strong> : <>{npv < 0 ? "Faltan" : "Gana"} <strong>{amount(npv).split(" ")[0]}</strong> {amount(npv).split(" ").slice(1).join(" ")}</>}</p>
        <p className="answer-sub">{gap === 0 ? "Igual que el caso base." : `${num(Math.abs(gap))} millones ${gap > 0 ? "más" : "menos"} que el caso base.`} <span>{npv < 0 ? "Para rendir la tasa que se le exige, ya descontados inversión, costos e impuestos." : "Ya descontados inversión, costos, impuestos y lo que cuesta esperar."}</span></p>
      </> : <p className="answer-main">{empty}</p>}
    </div>
  );
}

const Facts = ({ plan }: { plan: Plan }) => (
  <dl className="facts">
    <div><dt>Inversión inicial</dt><dd>{millions(plan.years.reduce((s, y) => s + y.capex_usd, 0))} <small>millones USD</small></dd></div>
    <div><dt>Rentabilidad al año</dt><dd>{plan.irr === null ? "no tiene" : <>{num(plan.irr * 100, 1)} <small>% (TIR)</small></>}</dd></div>
    <div><dt>La inversión vuelve en</dt><dd>{plan.payback_years === null ? "nunca" : <>{num(plan.payback_years, 1)} <small>años de operación</small></>}</dd></div>
    <div><dt>La mina opera</dt><dd>{num(plan.operating_years, 1)} <small>años</small></dd></div>
  </dl>
);

export default function Simulator({ info, risk, unsold }: { info: Assumptions; risk: Distribution; unsold: number }) {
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
  const cases = useMemo(() => presets(levers, last?.price_usd_oz ?? null), [levers, last]);
  // El caso base ya viene calculado: se muestra sin esperar.
  const npv = plan?.npv_usd ?? (result === null && untouched(params) ? risk.npv_usd : null);
  const active = cases.findIndex((c) => toQuery({ ...baseParams(levers), ...c.set }, levers) === query);
  const notes = result && solved && findings(result, { params: solved, breakeven: curve.state === "lista" ? curve.breakeven : null, lastPrice: last?.price_usd_oz ?? null, lossShare: untouched(solved) ? risk.negative_share : null, unsold: untouched(solved) ? unsold : null });
  const empty = result !== null ? "No hay mineral que pague la planta" : error ? "Sin resultado" : "Calculando…";
  return (
    <div className="sim">
      <section className="levers" aria-labelledby="levers-title">
        <h2 id="levers-title">Mueve los supuestos</h2>
        <div className="presets" role="group" aria-label="Casos armados">
          {cases.map((c, i) => <button key={c.label} type="button" aria-pressed={i === active} onClick={() => move(c.set, baseParams(levers))}>{c.label}</button>)}
        </div>
        {levers.map((l) => <Control key={l.name} lever={l} value={params[l.name]} info={info} onChange={(name, value) => move({ [name]: value })} />)}
        <p className="hint">La marca bajo cada control es el caso base.</p>
      </section>
      <div className="results">
        <Answer npv={npv} base={risk.npv_usd} empty={empty} stale={stale && result !== null} />
        {error && <p className="error" role="alert">No se pudo calcular: {error}.{result !== null && " Lo que se ve es del caso anterior."} <button type="button" onClick={() => retry((n) => n + 1)}>Calcular de nuevo</button></p>}
        <div className={stale ? "stale body" : "body"}>
          {plan && <Facts plan={plan} />}
          {notes && <section className="findings" aria-labelledby="notes-title"><h2 id="notes-title">Qué mirar</h2>
            <ul>{notes.map((f) => <li key={f.title} className={`level-${f.level}`}><b className="level">{LEVELS[f.level]}</b><div><h3>{f.title}</h3><p>{f.text}</p></div></li>)}</ul></section>}
          {plan && <div className="grid-2"><Cascade plan={plan} /><CashFlow plan={plan} /></div>}
        </div>
        <div className="grid-2">
          <PriceCurve curve={curve} price={solved?.price_usd_oz ?? null} npv={plan?.npv_usd ?? null} last={last} />
          <Drivers drivers={drivers} base={risk.npv_usd} />
        </div>
        <Method of="van" />
        <Method of="caso" />
        {plan && <details className="years"><summary>Ver los números en tablas</summary><div className="scroll"><table>
          <thead><tr>{["Año", "Roca (Mt)", "Mineral (Mt)", "Ventas", "Costos", "Inversión", "Impuestos y regalías", "Queda"].map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
          <tbody>{plan.years.map((y) => <tr key={y.year}><th scope="row">{y.year}</th><td>{num(y.rock_t / 1e6, 1)}</td><td>{num(y.ore_t / 1e6, 1)}</td><td>{millions(y.sales_usd)}</td><td>{millions(y.costs_usd)}</td><td>{millions(y.capex_usd)}</td><td>{millions(y.taxes_usd + y.private_royalty_usd)}</td><td>{signed(y.cash_usd / 1e6)}</td></tr>)}</tbody>
        </table></div><p>Dinero en millones de dólares de cada año, sin descontar.</p>
          {curve.state === "lista" && curve.points.length > 0 && <><div className="scroll"><table>
            <thead><tr><th scope="col">Precio del oro (USD/oz)</th>{curve.points.map((p) => <th key={p.price} scope="col">{num(p.price)}</th>)}</tr></thead>
            <tbody><tr><th scope="row">Resultado</th>{curve.points.map((p) => <td key={p.price}>{signed(p.npv / 1e6)}</td>)}</tr></tbody>
          </table></div><p>Resultado del mismo caso con otros precios, en millones de dólares de hoy.</p></>}</details>}
      </div>
    </div>
  );
}
