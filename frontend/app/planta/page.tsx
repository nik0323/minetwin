import type { Metadata } from "next";
import { connection } from "next/server";
import Lines from "@/components/Lines";
import Method from "@/components/Method";
import NoData from "@/components/NoData";
import Replay from "@/components/Replay";
import { listed, num } from "@/lib/format";
import type { PlantModel } from "@/lib/lab";
import { plant } from "@/lib/server";
import { getT } from "@/lib/server-lang";
import { msg, type Msg, type T } from "@/lib/i18n";

export const generateMetadata = async (): Promise<Metadata> => ({ title: (await getT())("Planta") });

const PLAIN: Record<string, Msg> = {
  mean: msg("Decir siempre el promedio"), sensors: msg("Solo los sensores"), last: msg("Repetir el último ensayo"), lab: msg("Ensayos anteriores"), lab_sensors: msg("Ensayos anteriores y sensores"),
  sensors_random: msg("Sensores, probando con horas al azar"), iron: msg("Con el hierro del mismo ensayo"), iron_random: msg("Con ese hierro y horas al azar"),
};
const SHOWN = ["lab", "lab_sensors", "last", "mean", "sensors"];

const spanOf = (t: T) => ([low, high]: [number, number]) => (low === high ? `${low}` : t("entre {0} y {1}", low, high));

function Bars({ rows, trap, t }: { rows: PlantModel[]; trap?: boolean; t: T }) {
  return <ul className={trap ? "weights wide trap" : "weights wide"}>{rows.map((m) => <li key={m.model}><span>{t(PLAIN[m.model] ?? m.name)}</span><i><b style={{ width: `${Math.max(0, m.r2) * 100}%` }} /></i><em>{num(m.r2, 2)}</em></li>)}</ul>;
}

export default async function Page() {
  const t = await getT();
  await connection();
  const data = await plant();
  if (!data) return <NoData what={t("los resultados de la planta")} />;
  const { drift } = data, span = spanOf(t), by = (k: string) => data.models.find((m) => m.model === k), main = by("lab"), last = by("last"), helps = (by("lab_sensors")?.r2 ?? 0) > (main?.r2 ?? 0) + 0.01, slow = data.delays[data.delays.length - 1];
  return (
    <main className="page lab">
      <header className="lead"><h1>{t("¿Se puede adelantar al laboratorio?")}</h1>
        <p>{t("En una planta, la sílice ensucia el concentrado. El laboratorio la mide, pero avisa tarde. Este modelo la estima con lo que ya se sabe en ese momento.")}</p></header>
      <section className="reach"><span className="caution">{t("Es otra mina: datos públicos de una planta de hierro, no del yacimiento de oro.")}</span>
        <p>{t.rich("Se equivoca en promedio {0} puntos de sílice, y explica el {1} de su variación en {2} horas que no vio.", <b>{num(main?.mae ?? 0, 2)}</b>, <b>{num((main?.r2 ?? 0) * 100)} %</b>, num(data.tested))}</p></section>
      <section className="panel-wide"><h2>{t("La planta, hora a hora")}</h2>
        <p className="intro">{t("La línea clara es el modelo, con su rango. La oscura es el laboratorio, que llega {0} después. Son datos de 2017, repetidos.", data.delay_h === 1 ? t("una hora") : t("{0} horas", data.delay_h))}</p>
        <Replay data={data} /></section>
      <div className="grid-2">
        <section className="card"><h2>{t("Qué información sirve")}</h2>
          <p>{t("Los ensayos anteriores ayudan: repetir el último explica {0} %. Los {1} sensores, en cambio, {2}.", num((last?.r2 ?? 0) * 100), drift.sensors, helps ? t("agregan algo") : t("no mejoran nada"))}</p>
          <Bars rows={SHOWN.flatMap((k) => by(k) ?? [])} t={t} />
          <h3>{t("Resultados inflados")}</h3>
          <p>{t("Usan algo que no se tendría al predecir. Al repartir las horas al azar, el modelo ve la hora siguiente a la que predice. Y el hierro sale del mismo ensayo que la sílice.")}</p>
          <Bars rows={data.leaks} trap t={t} /></section>
        <section className="card"><h2>{t("Cuánto cuesta esperar")}</h2>
          <p>{t("Mientras más demora el laboratorio, menos dice sobre la hora actual. Con {0} horas de atraso, el modelo explica solo {1} %.", slow?.delay_h, num((slow?.model ?? 0) * 100))}</p>
          <Lines series={[{ name: t("Modelo"), tone: "main", dots: data.delays.map((d, at) => ({ at, y: d.model })) }, { name: t("Último ensayo"), tone: "other", dots: data.delays.map((d, at) => ({ at, y: d.last })) }]}
            labels={data.delays.map((d) => `${d.delay_h} h`)} axis={t("Demora del laboratorio")} height={300} label={t("Acierto según la demora del laboratorio")} hint={t("Bajo cero es peor que decir siempre el promedio.")} /></section>
      </div>
      <section className="panel-wide"><h2>{t("¿Se mantiene en el tiempo?")}</h2>
        <p className="intro">{t("{0} {1} {2} El rango del modelo contiene {3} de cada 100 ensayos, cerca de los 80 que promete.", drift.test && t("En los meses de prueba, {0} de los {1} sensores se alejan mucho de lo que se usó para entrenar.", span(drift.test), drift.sensors), drift.control && t("Pero dentro del propio entrenamiento ya se alejaban {0}: esta planta varía así.", span(drift.control)), drift.new.length > 0 && t("Lo nuevo es {0}, que antes eran estables.", listed(t, drift.new.map((n) => t(n).toLowerCase()))), num(data.coverage * 100))}</p>
        <div className="scroll"><table><thead><tr>{[t("Mes"), t("Ensayos"), t("Sílice media (%)"), t("Error del modelo"), t("Error del último ensayo"), t("Dentro del rango (%)")].map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
          <tbody>{data.monthly.map((m) => <tr key={m.month}><th scope="row">{m.month}</th><td>{num(m.n)}</td><td>{num(m.silica, 2)}</td><td>{num(m.rmse, 2)}</td><td>{num(m.rmse_last, 2)}</td><td>{num(m.coverage * 100)}</td></tr>)}</tbody></table></div>
        <p className="read">{t("Error cuadrático medio, en puntos de sílice. Fuente: {0}", t(data.source))}</p>
        <Method of="planta" /></section>
    </main>
  );
}
