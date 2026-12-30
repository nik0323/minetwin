import type { Metadata } from "next";
import { connection } from "next/server";
import Link from "next/link";
import Method from "@/components/Method";
import MineYears from "@/components/MineYears";
import NoData from "@/components/NoData";
import PitSizes from "@/components/PitSizes";
import { num } from "@/lib/format";
import { mine } from "@/lib/server";
import { getT } from "@/lib/server-lang";
import { msg, type Msg } from "@/lib/i18n";

export const generateMetadata = async (): Promise<Metadata> => ({ title: (await getT())("Rajo y plan") });

const NAMES: Record<string, Msg> = { sgs: msg("Simulación (el que se usa)"), ok: msg("Kriging"), sgs_as: msg("Simulación, sin vender mineral con mucho arsénico"), ok_as: msg("Kriging, sin vender mineral con mucho arsénico") };
const STAGES: Record<string, Msg> = { preproduccion: msg("Preparación"), operacion: msg("Operación"), cierre: msg("Cierre") };
export default async function Page() {
  const t = await getT();
  await connection();
  const data = await mine();
  if (!data) return <NoData what={t("el rajo y el plan")} />;
  const rock = Math.max(...data.years.map((y) => y.rock_t)), gold = Math.max(...data.years.map((y) => y.recovered_ounces_p90)), order = Object.keys(NAMES), ok = data.scenarios.find((s) => s.scenario === "ok"), sgs = data.scenarios.find((s) => s.scenario === "sgs"), start = data.years.find((y) => y.ore_t > 0)?.year;
  return (
    <main className="page lab">
      <header className="lead"><h1>{t("¿Hasta dónde conviene cavar?")}</h1><p>{t.rich("Un rajo más grande saca más oro, pero mueve más roca sin valor y demora más. {0}.", <Link href="/recorrido?paso=4">{t("Míralo en 3D")}</Link>)}</p></header>
      <section className="panel-wide"><h2>{t("La vida de la mina, en 3D")}</h2><p className="intro">{t("El plan decide qué se saca cada año. Aquí se ve completo: primero se gasta en roca sin valor y recién después aparece el oro.")}</p><MineYears info={data.scene} years={data.years} /></section>
      <section className="panel-wide"><h2>{t("El tamaño del rajo")}</h2><p className="intro">{t("Se diseña un rajo óptimo para cada precio del oro, de menor a mayor, y se evalúan todos igual. El más grande no es el que más gana.")}</p><PitSizes nested={data.nested} /><Method of="rajo" /></section>
      <section className="panel-wide"><h2>{t("Año a año")}</h2><p className="intro">{t("Durante los primeros {0} años solo se gasta: hay que construir la planta y sacar la roca de encima. El oro llega después.", start ? start - 1 : 4)}</p>
        <div className="scroll"><table className="years-table"><thead><tr><th scope="col">{t("Año")}</th><th scope="col">{t("Etapa")}</th><th scope="col">{t("Roca movida (millones de t)")}</th><th scope="col">{t("Mineral")}</th><th scope="col">{t("Ley (g/t)")}</th><th scope="col">{t("Oro (miles de onzas)")}</th><th scope="col">{t("Rango")}</th></tr></thead>
          <tbody>{data.years.map((y) => <tr key={y.year}><th scope="row">{y.year}</th><td>{t(STAGES[y.stage] ?? y.stage)}</td><td><span className="meter"><i className="waste" style={{ width: `${(100 * y.rock_t) / rock}%` }} /><i style={{ width: `${(100 * y.ore_t) / rock}%` }} /></span>{num(y.rock_t / 1e6, 1)}</td><td>{num(y.ore_t / 1e6, 1)}</td><td>{y.au_gpt === null ? "" : num(y.au_gpt, 2)}</td><td><span className="meter gold"><i style={{ width: `${(100 * y.recovered_ounces) / gold}%` }} /></span>{num(y.recovered_ounces / 1000)}</td><td>{y.recovered_ounces > 0 && t("{0} a {1}", num(y.recovered_ounces_p10 / 1000), num(y.recovered_ounces_p90 / 1000))}</td></tr>)}</tbody></table></div>
        <p className="read">{t("En la roca movida, lo oscuro es mineral y lo claro, estéril. Rango: percentiles 10 y 90 de la simulación.")}</p></section>
      <section className="panel-wide"><h2>{t("Si se confiara en otro modelo")}</h2><p className="intro">{t("El mismo cálculo con las leyes del kriging o de la simulación, y con o sin comprador para el mineral con mucho arsénico.")}</p>
        <div className="scroll"><table><thead><tr>{[t("Leyes con que se diseña"), t("Mineral del plan (millones de t)"), t("Oro (miles de oz)"), t("Ganancia (millones USD)"), t("Rentabilidad anual"), t("La misma, con leyes simuladas"), t("No alcanza lo exigido")].map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
          <tbody>{order.flatMap((s) => data.scenarios.filter((k) => k.scenario === s)).map((s) => <tr key={s.scenario} className={s.scenario === "sgs" ? "chosen-row" : undefined}><th scope="row">{t(NAMES[s.scenario]!)}</th><td>{num(s.ore_t_plan / 1e6, 1)}</td><td>{num(s.recovered_ounces / 1000)}</td><td>{num(s.npv_usd / 1e6)}</td><td>{s.irr === null ? t("no tiene") : `${num(s.irr * 100, 1)} %`}</td><td>{num(s.npv_grade_p50_usd / 1e6)}</td><td>{num(s.negative_share * 100)} %</td></tr>)}</tbody></table></div>
        <p className="note">{t("{0}La última columna es la parte de los futuros en que no se gana lo exigido, y depende casi por completo del precio del oro. Una ganancia negativa es lo que falta para llegar a ese mínimo.", ok && sgs && ok.npv_usd - ok.npv_grade_p50_usd > 2 * Math.abs(sgs.npv_usd - sgs.npv_grade_p50_usd) && t("El kriging promete {0} millones, pero si las leyes de su rajo fueran las simuladas quedarían {1}.", num(ok.npv_usd / 1e6), num(ok.npv_grade_p50_usd / 1e6)) + " ")}</p><Method of="van" /></section>
    </main>
  );
}
