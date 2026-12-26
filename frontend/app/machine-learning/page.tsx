import type { Metadata } from "next";
import { connection } from "next/server";
import HoleProfile from "@/components/HoleProfile";
import Lines, { type Series } from "@/components/Lines";
import Method from "@/components/Method";
import NoData from "@/components/NoData";
import TryModel from "@/components/TryModel";
import { num } from "@/lib/format";
import { SCHEMES, score, type MlData, type Scheme } from "@/lib/lab";
import { DOMAINS } from "@/lib/scene";
import { machineLearning } from "@/lib/server";

export const metadata: Metadata = { title: "Machine learning" };

const ORDER: Scheme[] = ["random", "hole", "pad", "block"];
const FEATURES: Record<string, string> = { As: "Arsénico", Ag: "Plata", Cu: "Cobre", Zn: "Zinc", Au: "Oro", Roca: "Roca registrada", Dominio: "Tipo de roca" };
const rock = (code: string) => DOMAINS[code]?.name ?? (code === "CL" ? "Clásticos" : code);
/** La tabla de ensayos usa los nombres originales de la base. */
const ROCKS: Record<string, string> = { Marble: "Mármol", Breccia: "Brecha", Skarn: "Skarn", QDP: "Pórfido", Carbonates: "Carbonatos", "Coarse-clastic": "Clásticos gruesos", "Fine-clastic": "Clásticos finos", "N.R": "Sin registro" };

function schemes(data: MlData): Series[] {
  const dots = (model: string) => ORDER.flatMap((s, at) => { const r = score(data, model, s); return r ? [{ at, y: r.mean, low: r.low, high: r.high }] : []; });
  return [{ name: "Machine learning", tone: "main", dots: dots("geochem") }, { name: "Kriging", tone: "other", dots: dots("kriging") }, { name: "Usar el promedio", tone: "base", dots: dots("domain_mean") }];
}

export default async function Page() {
  await connection();
  const found = await machineLearning();
  if (!found) return <NoData what="los resultados de machine learning" />;
  const { data, served } = found, best = score(data, "geochem", "block"), random = score(data, "geochem", "random"), krig = [score(data, "kriging", "random"), score(data, "kriging", "block")];
  const far = data.far[data.far.length - 1], codes = [...new Set(data.confusion.map((c) => c.logged))].filter((c) => c !== "CL");
  const official = data.domain_accuracy.find((d) => d.scheme === "block"), most = Math.max(...data.importance.map((f) => Math.log(f.factor))), top = data.importance[0];
  return (
    <main className="page lab">
      <header className="lead"><h1>¿Se puede deducir el oro sin analizarlo?</h1>
        <p>El oro viene acompañado de otros elementos, sobre todo arsénico. Un modelo aprende esa relación y predice la ley donde falta el ensayo de oro.</p></header>
      <section className="reach"><p>En zonas que no vio, explica el <b>{num((best?.mean ?? 0) * 100)} %</b> de la variación del oro. No reemplaza al kriging: necesita los otros elementos medidos en el mismo punto.</p></section>

      <section className="panel-wide"><h2>La trampa de validar al azar</h2>
        <p className="intro">Dos muestras vecinas son casi iguales. Si una se usa para entrenar y la otra para probar, cualquier modelo parece bueno. Por eso se esconden grupos cada vez más grandes.{krig[0] && krig[1] && ` El kriging baja de ${num(krig[0].mean, 2)} a ${num(krig[1].mean, 2)}; el modelo, de ${num(random?.mean ?? 0, 2)} a ${num(best?.mean ?? 0, 2)}.`}</p>
        <Lines series={schemes(data)} labels={ORDER.map((s) => SCHEMES[s].name)} label="Variación del oro explicada según lo que se esconde" hint="Parte de la variación que explica cada método: 1 es perfecto. Toca una columna para ver los valores." />
        <dl className="glossary">{ORDER.map((s) => <div key={s}><dt>{SCHEMES[s].name}</dt><dd>{SCHEMES[s].plain}{s === "block" && ` Mide ${num(data.block_m)} metros por lado.`}</dd></div>)}</dl></section>

      <div className="grid-2">
        <section className="card"><h2>Mientras más lejos, peor</h2>
          <p>Si además se quita una franja sin datos alrededor, el acierto baja a {num(far?.r2 ?? 0, 2)}. Una parte es por entrenar con menos datos: al quitar la misma cantidad al azar da {num(far?.control ?? 0, 2)}.</p>
          <Lines series={[{ name: "Con la franja vacía", tone: "main", dots: data.far.map((f, at) => ({ at, y: f.r2 })) }, { name: "Misma cantidad, al azar", tone: "base", dots: data.far.map((f, at) => ({ at, y: f.control })) }]}
            labels={data.far.map((f) => `${num(f.buffer_m)} m`)} axis="Franja sin datos" height={250} label="Acierto según la distancia a los datos" hint="Toca una distancia para ver los valores." /></section>
        <section className="card"><h2>Qué mira el modelo</h2>
          <p>Cuánto sube o baja la ley cada variable, en promedio. {top && `${FEATURES[top.feature] ?? top.feature} la multiplica o divide por ${num(top.factor, 1)}.`}</p>
          <ul className="weights">{data.importance.map((f) => <li key={f.feature}><span>{FEATURES[f.feature] ?? f.feature}</span><i><b style={{ width: `${(100 * Math.log(f.factor)) / most}%` }} /></i><em>× {num(f.factor, 2)}</em></li>)}</ul></section>
      </div>

      <section className="panel-wide"><h2>Un sondaje que el modelo no vio</h2>
        <p className="intro">Se escondió la zona completa y se predijo. El rango contiene {num(data.coverage * 100)} de cada 100 ensayos, como se buscaba, pero es ancho: lo típico es que el límite alto sea {num(data.spread)} veces el bajo.</p>
        <HoleProfile holes={data.holes} /></section>

      <section className="panel-wide"><h2>Pruébalo</h2>
        {served ? <><p className="intro">Arma una muestra y mira qué oro espera el modelo. Responde la versión {served.version}, publicada en el registro de modelos. Los valores iniciales son los típicos de cada roca.</p><TryModel served={served} /></>
          : <p className="intro">El modelo no está disponible en este momento. Se publica con <code>make ml-track</code>.</p>}
        <Method of="ml" /></section>

      <section className="panel-wide"><h2>¿Está bien anotada la roca?</h2>
        <p className="intro">El mismo enfoque deduce el tipo de roca desde los elementos. Acierta {num((official?.balanced_accuracy ?? 0) * 100)} % en promedio por roca, contra {num(100 / new Set(data.confusion.map((c) => c.logged)).size)} % de elegir siempre la misma. Donde contradice con fuerza lo que se anotó en terreno, marca el tramo para volver a mirarlo.</p>
        <div className="grid-2 plain">
          <div className="scroll"><table className="confusion"><caption>De cada 100 muestras anotadas como…</caption>
            <thead><tr><th scope="col">Anotada</th>{codes.map((c) => <th key={c} scope="col">{rock(c)}</th>)}</tr></thead>
            <tbody>{codes.map((a) => <tr key={a}><th scope="row">{rock(a)}</th>{codes.map((b) => { const s = data.confusion.find((c) => c.logged === a && c.predicted === b)?.share ?? 0; return <td key={b} style={{ background: `rgb(63 108 168 / ${(0.05 + 0.75 * s).toFixed(2)})` }}>{num(s * 100)}</td>; })}</tr>)}</tbody></table>
            <p className="read">En columnas, lo que dice el modelo. La diagonal es donde coinciden.</p></div>
          <div><h3>Tramos para revisar ({data.review.length})</h3><div className="scroll tall"><table>
            <thead><tr><th scope="col">Sondaje</th><th scope="col">Desde (m)</th><th scope="col">Largo (m)</th><th scope="col">Anotado</th><th scope="col">Modelo</th></tr></thead>
            <tbody>{data.review.map((r) => <tr key={`${r.hole_id}${r.depth_from}`}><th scope="row">{r.hole_id}</th><td>{num(r.depth_from)}</td><td>{num(r.length_m)}</td><td>{rock(r.logged)}</td><td>{rock(r.predicted)}</td></tr>)}</tbody></table></div></div>
        </div><Method of="roca" /></section>

      <section className="panel-wide"><h2>Ensayos que no cuadran</h2>
        <p className="intro">Para saber qué errores se pueden encontrar, se metieron a propósito. Al revisar solo el {num(data.review_share * 100)} % más raro, esto es lo que aparece.</p>
        <div className="grid-2 plain">
          <ul className="weights wide">{data.detection.map((d) => <li key={d.error}><span>{d.error}</span><i><b style={{ width: `${d.recall * 100}%` }} /><u style={{ left: `${data.review_share * 100}%` }} /></i><em>{num(d.recall * 100)} %</em></li>)}<li className="hint-row">La marca vertical es lo que daría revisar al azar.</li></ul>
          <div><h3>Los más raros de la base</h3><div className="scroll tall"><table>
            <thead><tr><th scope="col">Sondaje</th><th scope="col">Desde (m)</th><th scope="col">Roca</th><th scope="col">Elemento</th><th scope="col">Veces sus vecinos</th></tr></thead>
            <tbody>{data.rare.map((r) => <tr key={`${r.hole_id}${r.depth_from}`}><th scope="row">{r.hole_id}</th><td>{num(r.depth_from)}</td><td>{ROCKS[r.domain] ?? r.domain}</td><td>{FEATURES[r.element.split("_")[0]!.replace(/^./, (c) => c.toUpperCase())] ?? r.element}</td><td>{num(r.times_neighbors)}</td></tr>)}</tbody></table></div>
            <p className="read">Raro no es erróneo: puede ser una veta angosta y rica.</p></div>
        </div><Method of="raros" /></section>
    </main>
  );
}
