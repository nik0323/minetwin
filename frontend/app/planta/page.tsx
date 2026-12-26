import type { Metadata } from "next";
import { connection } from "next/server";
import Lines from "@/components/Lines";
import Method from "@/components/Method";
import NoData from "@/components/NoData";
import Replay from "@/components/Replay";
import { num } from "@/lib/format";
import type { PlantModel } from "@/lib/lab";
import { plant } from "@/lib/server";

export const metadata: Metadata = { title: "Planta" };

const PLAIN: Record<string, string> = {
  mean: "Decir siempre el promedio", sensors: "Solo los sensores", last: "Repetir el último ensayo", lab: "Ensayos anteriores", lab_sensors: "Ensayos anteriores y sensores",
  sensors_random: "Sensores, probando con horas al azar", iron: "Con el hierro del mismo ensayo", iron_random: "Con ese hierro y horas al azar",
};
const SHOWN = ["lab", "lab_sensors", "last", "mean", "sensors"];

const span = ([low, high]: [number, number]) => (low === high ? `${low}` : `entre ${low} y ${high}`);

function Bars({ rows, trap }: { rows: PlantModel[]; trap?: boolean }) {
  return <ul className={trap ? "weights wide trap" : "weights wide"}>{rows.map((m) => <li key={m.model}><span>{PLAIN[m.model] ?? m.name}</span><i><b style={{ width: `${Math.max(0, m.r2) * 100}%` }} /></i><em>{num(m.r2, 2)}</em></li>)}</ul>;
}

export default async function Page() {
  await connection();
  const data = await plant();
  if (!data) return <NoData what="los resultados de la planta" />;
  const { drift } = data, by = (k: string) => data.models.find((m) => m.model === k), main = by("lab"), last = by("last"), helps = (by("lab_sensors")?.r2 ?? 0) > (main?.r2 ?? 0) + 0.01, slow = data.delays[data.delays.length - 1];
  return (
    <main className="page lab">
      <header className="lead"><h1>¿Se puede adelantar al laboratorio?</h1>
        <p>En una planta, la sílice ensucia el concentrado. El laboratorio la mide, pero avisa tarde. Este modelo la estima con lo que ya se sabe en ese momento.</p></header>
      <section className="reach"><span className="caution">Es otra mina: datos públicos de una planta de hierro, no del yacimiento de oro.</span>
        <p>Se equivoca en promedio <b>{num(main?.mae ?? 0, 2)}</b> puntos de sílice, y explica el <b>{num((main?.r2 ?? 0) * 100)} %</b> de su variación en {num(data.tested)} horas que no vio.</p></section>
      <section className="panel-wide"><h2>La planta, hora a hora</h2>
        <p className="intro">La línea clara es el modelo, con su rango. La oscura es el laboratorio, que llega {data.delay_h === 1 ? "una hora" : `${data.delay_h} horas`} después. Son datos de 2017, repetidos.</p>
        <Replay data={data} /></section>
      <div className="grid-2">
        <section className="card"><h2>Qué información sirve</h2>
          <p>Los ensayos anteriores ayudan: repetir el último explica {num((last?.r2 ?? 0) * 100)} %. Los {drift.sensors} sensores, en cambio, {helps ? "agregan algo" : "no mejoran nada"}.</p>
          <Bars rows={SHOWN.flatMap((k) => by(k) ?? [])} />
          <h3>Resultados inflados</h3>
          <p>Usan algo que no se tendría al predecir. Al repartir las horas al azar, el modelo ve la hora siguiente a la que predice. Y el hierro sale del mismo ensayo que la sílice.</p>
          <Bars rows={data.leaks} trap /></section>
        <section className="card"><h2>Cuánto cuesta esperar</h2>
          <p>Mientras más demora el laboratorio, menos dice sobre la hora actual. Con {slow?.delay_h} horas de atraso, el modelo explica solo {num((slow?.model ?? 0) * 100)} %.</p>
          <Lines series={[{ name: "Modelo", tone: "main", dots: data.delays.map((d, at) => ({ at, y: d.model })) }, { name: "Último ensayo", tone: "other", dots: data.delays.map((d, at) => ({ at, y: d.last })) }]}
            labels={data.delays.map((d) => `${d.delay_h} h`)} axis="Demora del laboratorio" height={300} label="Acierto según la demora del laboratorio" hint="Bajo cero es peor que decir siempre el promedio." /></section>
      </div>
      <section className="panel-wide"><h2>¿Se mantiene en el tiempo?</h2>
        <p className="intro">{drift.test && `En los meses de prueba, ${span(drift.test)} de los ${drift.sensors} sensores se alejan mucho de lo que se usó para entrenar.`} {drift.control && `Pero dentro del propio entrenamiento ya se alejaban ${span(drift.control)}: esta planta varía así.`} {drift.new.length > 0 && `Lo nuevo es ${drift.new.map((n) => n.toLowerCase()).join(" y ")}, que antes eran estables.`} El rango del modelo contiene {num(data.coverage * 100)} de cada 100 ensayos, cerca de los 80 que promete.</p>
        <div className="scroll"><table><thead><tr>{["Mes", "Ensayos", "Sílice media (%)", "Error del modelo", "Error del último ensayo", "Dentro del rango (%)"].map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
          <tbody>{data.monthly.map((m) => <tr key={m.month}><th scope="row">{m.month}</th><td>{num(m.n)}</td><td>{num(m.silica, 2)}</td><td>{num(m.rmse, 2)}</td><td>{num(m.rmse_last, 2)}</td><td>{num(m.coverage * 100)}</td></tr>)}</tbody></table></div>
        <p className="read">Error cuadrático medio, en puntos de sílice. Fuente: {data.source}</p>
        <Method of="planta" /></section>
    </main>
  );
}
