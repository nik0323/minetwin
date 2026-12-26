import type { Metadata } from "next";
import { connection } from "next/server";
import Link from "next/link";
import Method from "@/components/Method";
import NoData from "@/components/NoData";
import PitSizes from "@/components/PitSizes";
import { num } from "@/lib/format";
import { mine } from "@/lib/server";

export const metadata: Metadata = { title: "Rajo y plan" };

const NAMES: Record<string, string> = { sgs: "Simulación (el que se usa)", ok: "Kriging", sgs_as: "Simulación, sin vender mineral con mucho arsénico", ok_as: "Kriging, sin vender mineral con mucho arsénico" };
const STAGES: Record<string, string> = { preproduccion: "Preparación", operacion: "Operación", cierre: "Cierre" };
export default async function Page() {
  await connection();
  const data = await mine();
  if (!data) return <NoData what="el rajo y el plan" />;
  const rock = Math.max(...data.years.map((y) => y.rock_t)), gold = Math.max(...data.years.map((y) => y.recovered_ounces_p90)), order = Object.keys(NAMES), ok = data.scenarios.find((s) => s.scenario === "ok"), sgs = data.scenarios.find((s) => s.scenario === "sgs"), start = data.years.find((y) => y.ore_t > 0)?.year;
  return (
    <main className="page lab">
      <header className="lead"><h1>¿Hasta dónde conviene cavar?</h1><p>Un rajo más grande saca más oro, pero mueve más roca sin valor y demora más. <Link href="/recorrido?paso=4">Míralo en 3D</Link>.</p></header>
      <section className="panel-wide"><h2>El tamaño del rajo</h2><p className="intro">Se diseña un rajo óptimo para cada precio del oro, de menor a mayor, y se evalúan todos igual. El más grande no es el que más gana.</p><PitSizes nested={data.nested} /><Method of="rajo" /></section>
      <section className="panel-wide"><h2>Año a año</h2><p className="intro">Durante los primeros {start ? start - 1 : 4} años solo se gasta: hay que construir la planta y sacar la roca de encima. El oro llega después.</p>
        <div className="scroll"><table className="years-table"><thead><tr><th scope="col">Año</th><th scope="col">Etapa</th><th scope="col">Roca movida (millones de t)</th><th scope="col">Mineral</th><th scope="col">Ley (g/t)</th><th scope="col">Oro (miles de onzas)</th><th scope="col">Rango</th></tr></thead>
          <tbody>{data.years.map((y) => <tr key={y.year}><th scope="row">{y.year}</th><td>{STAGES[y.stage] ?? y.stage}</td><td><span className="meter"><i className="waste" style={{ width: `${(100 * y.rock_t) / rock}%` }} /><i style={{ width: `${(100 * y.ore_t) / rock}%` }} /></span>{num(y.rock_t / 1e6, 1)}</td><td>{num(y.ore_t / 1e6, 1)}</td><td>{y.au_gpt === null ? "" : num(y.au_gpt, 2)}</td><td><span className="meter gold"><i style={{ width: `${(100 * y.recovered_ounces) / gold}%` }} /></span>{num(y.recovered_ounces / 1000)}</td><td>{y.recovered_ounces > 0 && `${num(y.recovered_ounces_p10 / 1000)} a ${num(y.recovered_ounces_p90 / 1000)}`}</td></tr>)}</tbody></table></div>
        <p className="read">En la roca movida, lo oscuro es mineral y lo claro, estéril. Rango: percentiles 10 y 90 de la simulación.</p></section>
      <section className="panel-wide"><h2>Si se confiara en otro modelo</h2><p className="intro">El mismo cálculo con las leyes del kriging o de la simulación, y con o sin comprador para el mineral con mucho arsénico.</p>
        <div className="scroll"><table><thead><tr>{["Leyes con que se diseña", "Mineral del plan (millones de t)", "Oro (miles de oz)", "Ganancia (millones USD)", "Rentabilidad anual", "La misma, con leyes simuladas", "No alcanza lo exigido"].map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
          <tbody>{order.flatMap((s) => data.scenarios.filter((k) => k.scenario === s)).map((s) => <tr key={s.scenario} className={s.scenario === "sgs" ? "chosen-row" : undefined}><th scope="row">{NAMES[s.scenario]}</th><td>{num(s.ore_t_plan / 1e6, 1)}</td><td>{num(s.recovered_ounces / 1000)}</td><td>{num(s.npv_usd / 1e6)}</td><td>{s.irr === null ? "no tiene" : `${num(s.irr * 100, 1)} %`}</td><td>{num(s.npv_grade_p50_usd / 1e6)}</td><td>{num(s.negative_share * 100)} %</td></tr>)}</tbody></table></div>
        <p className="note">{ok && sgs && ok.npv_usd - ok.npv_grade_p50_usd > 2 * Math.abs(sgs.npv_usd - sgs.npv_grade_p50_usd) && `El kriging promete ${num(ok.npv_usd / 1e6)} millones, pero si las leyes de su rajo fueran las simuladas quedarían ${num(ok.npv_grade_p50_usd / 1e6)}. `}La última columna es la parte de los futuros en que no se gana lo exigido, y depende casi por completo del precio del oro. Una ganancia negativa es lo que falta para llegar a ese mínimo.</p><Method of="van" /></section>
    </main>
  );
}
