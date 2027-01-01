import type { Metadata } from "next";
import { connection } from "next/server";
import GrindingDecision from "@/components/GrindingDecision";
import GrindingTrap from "@/components/GrindingTrap";
import Method from "@/components/Method";
import NoData from "@/components/NoData";
import { num, signed } from "@/lib/format";
import { verdict, type Change, type Reading } from "@/lib/grinding";
import { msg, type Msg } from "@/lib/i18n";
import { grinding } from "@/lib/server";
import { getT } from "@/lib/server-lang";

export const generateMetadata = async (): Promise<Metadata> => ({ title: (await getT())("Molienda") });

const READINGS: Record<Reading, Msg> = {
  raw: msg("Todas las horas juntas"), month: msg("Dentro del mismo mes"), week: msg("Dentro de la misma semana"),
  main: msg("Misma semana, con igual ley, tonelaje y sólidos"), day: msg("Mismo día, con igual ley, tonelaje y sólidos"),
};

export default async function Page() {
  const t = await getT();
  await connection();
  const data = await grinding();
  if (!data) return <NoData what={t("los resultados de la molienda")} />;
  const percent = num(data.finer * 100), fine = data.targets.find((to) => to.step === -Math.round(data.finer * 100)) ?? data.targets[0]!;
  const rows: [string, Change, boolean][] = [
    ...data.effects.map((e): [string, Change, boolean] => [t(READINGS[e.reading]), e, e.reading === "main"]),
    ...data.lags.map((e): [string, Change, boolean] => [e.lag_h === 1 ? t("La destacada, con la recuperación de una hora después") : t("La destacada, con la recuperación de {0} horas después", e.lag_h), e, false]),
  ];
  return (
    <main className="page lab">
      <header className="lead"><h1>{t("¿Conviene moler más fino?")}</h1>
        <p>{t("Moler más fino deja el oro más expuesto y ayuda a recuperarlo, pero gasta energía y frena la planta. Aquí se mide cuánto se gana y cuánto cuesta.")}</p></header>
      <section className="reach"><span className="caution">{t("Es otra planta: el registro público de una planta de oro real, no del yacimiento de este proyecto.")}</span>
        <p>{fine.gold_full < 0 && fine.breakeven_gpt !== null
          ? t.rich("Si el molino está a tope, {0}: un producto {1} % más fino baja {2} % el oro por hora. Si le sobra potencia, {3} con leyes sobre {4} g/t.", <b>{t("no conviene")}</b>, percent, num(-fine.gold_full * 100, 1), <b>{t("conviene")}</b>, num(fine.breakeven_gpt, 1))
          : verdict(t, fine, true)}</p></section>
      <section className="panel-wide"><h2>{t("La trampa: mirar todo junto")}</h2>
        <GrindingTrap data={data} /></section>
      <section className="panel-wide"><h2>{t("La decisión: depende del molino")}</h2>
        <GrindingDecision data={data} /></section>
      <section className="panel-wide"><h2>{t("Qué faltaría para estar seguro")}</h2>
        <p className="intro">{t("Son datos de operación, no un experimento: en la misma semana pudo cambiar algo más. Para confirmarlo hay que probar en la planta, alternando períodos de molienda fina y gruesa en un orden sorteado.")}</p>
        <div className="scroll wrap-names"><table><thead><tr>{[t("Comparación"), t("Puntos de recuperación"), t("Intervalo de {0} %", num(data.coverage * 100))].map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
          <tbody>{rows.map(([name, e, main]) => <tr key={name} className={main ? "chosen-row" : undefined}><th scope="row">{name}</th><td>{signed(e.effect, 2)}</td><td>{t("{0} a {1}", signed(e.low, 2), signed(e.high, 2))}</td></tr>)}</tbody></table></div>
        <p className="read">{t("Cambio al moler {0} % más fino. Si el intervalo incluye el cero, el efecto no se distingue de la casualidad. {1} horas de {2} semanas. Fuente: {3}.", percent, num(data.hours), num(data.weeks), t(data.source))}</p>
        <Method of="molienda" /></section>
    </main>
  );
}
