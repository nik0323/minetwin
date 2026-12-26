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
import { getT } from "@/lib/server-lang";
import { msg, type Msg, type T } from "@/lib/i18n";

export const generateMetadata = async (): Promise<Metadata> => ({ title: (await getT())("Machine learning") });

const ORDER: Scheme[] = ["random", "hole", "pad", "block"];
const FEATURES: Record<string, Msg> = { As: msg("Arsénico"), Ag: msg("Plata"), Cu: msg("Cobre"), Zn: msg("Zinc"), Au: msg("Oro"), Roca: msg("Roca registrada"), Dominio: msg("Tipo de roca") };
const rockOf = (t: T) => (code: string) => t(DOMAINS[code]?.name ?? (code === "CL" ? msg("Clásticos") : code));
/** La tabla de ensayos usa los nombres originales de la base. */
const ROCKS: Record<string, Msg> = { Marble: msg("Mármol"), Breccia: msg("Brecha"), Skarn: msg("Skarn"), QDP: msg("Pórfido"), Carbonates: msg("Carbonatos"), "Coarse-clastic": msg("Clásticos gruesos"), "Fine-clastic": msg("Clásticos finos"), "N.R": msg("Sin registro") };

function schemes(data: MlData, t: T): Series[] {
  const dots = (model: string) => ORDER.flatMap((s, at) => { const r = score(data, model, s); return r ? [{ at, y: r.mean, low: r.low, high: r.high }] : []; });
  return [{ name: t("Machine learning"), tone: "main", dots: dots("geochem") }, { name: t("Kriging"), tone: "other", dots: dots("kriging") }, { name: t("Usar el promedio"), tone: "base", dots: dots("domain_mean") }];
}

export default async function Page() {
  const t = await getT();
  await connection();
  const found = await machineLearning();
  if (!found) return <NoData what={t("los resultados de machine learning")} />;
  const { data, served } = found, best = score(data, "geochem", "block"), random = score(data, "geochem", "random"), krig = [score(data, "kriging", "random"), score(data, "kriging", "block")];
  const rock = rockOf(t), far = data.far[data.far.length - 1], codes = [...new Set(data.confusion.map((c) => c.logged))].filter((c) => c !== "CL");
  const official = data.domain_accuracy.find((d) => d.scheme === "block"), most = Math.max(...data.importance.map((f) => Math.log(f.factor))), top = data.importance[0];
  return (
    <main className="page lab">
      <header className="lead"><h1>{t("¿Se puede deducir el oro sin analizarlo?")}</h1>
        <p>{t("El oro viene acompañado de otros elementos, sobre todo arsénico. Un modelo aprende esa relación y predice la ley donde falta el ensayo de oro.")}</p></header>
      <section className="reach"><p>{t.rich("En zonas que no vio, explica el {0} de la variación del oro. No reemplaza al kriging: necesita los otros elementos medidos en el mismo punto.", <b>{num((best?.mean ?? 0) * 100)} %</b>)}</p></section>

      <section className="panel-wide"><h2>{t("La trampa de validar al azar")}</h2>
        <p className="intro">{t("Dos muestras vecinas son casi iguales. Si una se usa para entrenar y la otra para probar, cualquier modelo parece bueno. Por eso se esconden grupos cada vez más grandes.{0}", krig[0] && krig[1] && " " + t("El kriging baja de {0} a {1}; el modelo, de {2} a {3}.", num(krig[0].mean, 2), num(krig[1].mean, 2), num(random?.mean ?? 0, 2), num(best?.mean ?? 0, 2)))}</p>
        <Lines series={schemes(data, t)} labels={ORDER.map((s) => t(SCHEMES[s].name))} label={t("Variación del oro explicada según lo que se esconde")} hint={t("Parte de la variación que explica cada método: 1 es perfecto. Toca una columna para ver los valores.")} />
        <dl className="glossary">{ORDER.map((s) => <div key={s}><dt>{t(SCHEMES[s].name)}</dt><dd>{t(SCHEMES[s].plain)}{s === "block" && " " + t("Mide {0} metros por lado.", num(data.block_m))}</dd></div>)}</dl></section>

      <div className="grid-2">
        <section className="card"><h2>{t("Mientras más lejos, peor")}</h2>
          <p>{t("Si además se quita una franja sin datos alrededor, el acierto baja a {0}. Una parte es por entrenar con menos datos: al quitar la misma cantidad al azar da {1}.", num(far?.r2 ?? 0, 2), num(far?.control ?? 0, 2))}</p>
          <Lines series={[{ name: t("Con la franja vacía"), tone: "main", dots: data.far.map((f, at) => ({ at, y: f.r2 })) }, { name: t("Misma cantidad, al azar"), tone: "base", dots: data.far.map((f, at) => ({ at, y: f.control })) }]}
            labels={data.far.map((f) => `${num(f.buffer_m)} m`)} axis={t("Franja sin datos")} height={250} label={t("Acierto según la distancia a los datos")} hint={t("Toca una distancia para ver los valores.")} /></section>
        <section className="card"><h2>{t("Qué mira el modelo")}</h2>
          <p>{t("Cuánto sube o baja la ley cada variable, en promedio. {0}", top && t("{0} la multiplica o divide por {1}.", t(FEATURES[top.feature] ?? top.feature), num(top.factor, 1)))}</p>
          <ul className="weights">{data.importance.map((f) => <li key={f.feature}><span>{t(FEATURES[f.feature] ?? f.feature)}</span><i><b style={{ width: `${(100 * Math.log(f.factor)) / most}%` }} /></i><em>× {num(f.factor, 2)}</em></li>)}</ul></section>
      </div>

      <section className="panel-wide"><h2>{t("Un sondaje que el modelo no vio")}</h2>
        <p className="intro">{t("Se escondió la zona completa y se predijo. El rango contiene {0} de cada 100 ensayos, como se buscaba, pero es ancho: lo típico es que el límite alto sea {1} veces el bajo.", num(data.coverage * 100), num(data.spread))}</p>
        <HoleProfile holes={data.holes} /></section>

      <section className="panel-wide"><h2>{t("Pruébalo")}</h2>
        {served ? <><p className="intro">{t("Arma una muestra y mira qué oro espera el modelo. Responde la versión {0}, publicada en el registro de modelos. Los valores iniciales son los típicos de cada roca.", served.version)}</p><TryModel served={served} /></>
          : <p className="intro">{t.rich("El modelo no está disponible en este momento. Se publica con {0}.", <code>{t("make ml-track")}</code>)}</p>}
        <Method of="ml" /></section>

      <section className="panel-wide"><h2>{t("¿Está bien anotada la roca?")}</h2>
        <p className="intro">{t("El mismo enfoque deduce el tipo de roca desde los elementos. Acierta {0} % en promedio por roca, contra {1} % de elegir siempre la misma. Donde contradice con fuerza lo que se anotó en terreno, marca el tramo para volver a mirarlo.", num((official?.balanced_accuracy ?? 0) * 100), num(100 / new Set(data.confusion.map((c) => c.logged)).size))}</p>
        <div className="grid-2 plain">
          <div className="scroll"><table className="confusion"><caption>{t("De cada 100 muestras anotadas como…")}</caption>
            <thead><tr><th scope="col">{t("Anotada")}</th>{codes.map((c) => <th key={c} scope="col">{rock(c)}</th>)}</tr></thead>
            <tbody>{codes.map((a) => <tr key={a}><th scope="row">{rock(a)}</th>{codes.map((b) => { const s = data.confusion.find((c) => c.logged === a && c.predicted === b)?.share ?? 0; return <td key={b} style={{ background: `rgb(63 108 168 / ${(0.05 + 0.75 * s).toFixed(2)})` }}>{num(s * 100)}</td>; })}</tr>)}</tbody></table>
            <p className="read">{t("En columnas, lo que dice el modelo. La diagonal es donde coinciden.")}</p></div>
          <div><h3>{t("Tramos para revisar ({0})", data.review.length)}</h3><div className="scroll tall"><table>
            <thead><tr><th scope="col">{t("Sondaje")}</th><th scope="col">{t("Desde (m)")}</th><th scope="col">{t("Largo (m)")}</th><th scope="col">{t("Anotado")}</th><th scope="col">{t("Modelo")}</th></tr></thead>
            <tbody>{data.review.map((r) => <tr key={`${r.hole_id}${r.depth_from}`}><th scope="row">{r.hole_id}</th><td>{num(r.depth_from)}</td><td>{num(r.length_m)}</td><td>{rock(r.logged)}</td><td>{rock(r.predicted)}</td></tr>)}</tbody></table></div></div>
        </div><Method of="roca" /></section>

      <section className="panel-wide"><h2>{t("Ensayos que no cuadran")}</h2>
        <p className="intro">{t("Para saber qué errores se pueden encontrar, se metieron a propósito. Al revisar solo el {0} % más raro, esto es lo que aparece.", num(data.review_share * 100))}</p>
        <div className="grid-2 plain">
          <ul className="weights wide">{data.detection.map((d) => <li key={d.error}><span>{t(d.error)}</span><i><b style={{ width: `${d.recall * 100}%` }} /><u style={{ left: `${data.review_share * 100}%` }} /></i><em>{num(d.recall * 100)} %</em></li>)}<li className="hint-row">{t("La marca vertical es lo que daría revisar al azar.")}</li></ul>
          <div><h3>{t("Los más raros de la base")}</h3><div className="scroll tall"><table>
            <thead><tr><th scope="col">{t("Sondaje")}</th><th scope="col">{t("Desde (m)")}</th><th scope="col">{t("Roca")}</th><th scope="col">{t("Elemento")}</th><th scope="col">{t("Veces sus vecinos")}</th></tr></thead>
            <tbody>{data.rare.map((r) => <tr key={`${r.hole_id}${r.depth_from}`}><th scope="row">{r.hole_id}</th><td>{num(r.depth_from)}</td><td>{t(ROCKS[r.domain] ?? r.domain)}</td><td>{t(FEATURES[r.element.split("_")[0]!.replace(/^./, (c) => c.toUpperCase())] ?? r.element)}</td><td>{num(r.times_neighbors)}</td></tr>)}</tbody></table></div>
            <p className="read">{t("Raro no es erróneo: puede ser una veta angosta y rica.")}</p></div>
        </div><Method of="raros" /></section>
    </main>
  );
}
