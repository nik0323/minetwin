import type { Metadata } from "next";
import { connection } from "next/server";
import Contacts from "@/components/Contacts";
import Method from "@/components/Method";
import NoData from "@/components/NoData";
import RockBars from "@/components/RockBars";
import { num } from "@/lib/format";
import { DOMAINS } from "@/lib/scene";
import { rocks } from "@/lib/server";

export const metadata: Metadata = { title: "Rocas" };

export default async function Page() {
  await connection();
  const data = await rocks();
  if (!data) return <NoData what="las leyes por tipo de roca" />;
  const order = Object.keys(DOMAINS), main = data.rocks.filter((r) => r.domain in DOMAINS).sort((a, b) => order.indexOf(a.domain) - order.indexOf(b.domain)), bx = main.find((r) => r.domain === "BX"), qdp = main.find((r) => r.domain === "QDP"), hard = data.contacts.filter((c) => c.kind === "duro").length;
  return (
    <main className="page lab">
      <header className="lead"><h1>¿Por qué estimar cada roca por separado?</h1><p>Porque el oro no se reparte igual. Promediar roca rica con roca pobre le inventaría oro a la pobre y se lo quitaría a la rica.</p></header>
      <section className="reach"><p>La brecha tiene en promedio <b>{num(bx?.mean_gpt ?? 0, 2)} g/t</b>; el pórfido, <b>{num(qdp?.mean_gpt ?? 0, 2)}</b>.</p></section>
      <section className="panel-wide"><h2>Cuánto oro trae cada roca</h2><p className="intro">Cada fila resume miles de muestras. Cada marca de la escala es diez veces la anterior, porque unas pocas leyes son cientos de veces la típica.</p><RockBars rocks={main} />
        <div className="scroll"><table><thead><tr>{["Roca", "Muestras", "Metros", "Ley media (g/t)", "Ley máxima (g/t)", "Variabilidad"].map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead><tbody>{main.map((r) => <tr key={r.domain}><th scope="row">{DOMAINS[r.domain]!.name}</th><td>{num(r.n)}</td><td>{num(r.metres)}</td><td>{num(r.mean_gpt, 2)}</td><td>{num(r.max_gpt, 1)}</td><td>{num(r.cv, 1)}</td></tr>)}</tbody></table></div>
        <p className="read">Variabilidad: desviación dividida por el promedio. Mientras más alta, más cuesta estimar bien.</p></section>
      <section className="panel-wide"><h2>Qué pasa al cruzar de una roca a otra</h2><p className="intro">Si la ley salta justo en el borde, conviene no mezclar muestras de un lado con el otro. Si cambia de a poco, separar es una simplificación.</p><Contacts contacts={data.contacts} />
        <p className="note">La ley salta en {hard} de los {data.contacts.length} contactos. Aun así, el proyecto estima cada roca sola en todos los casos: es más simple, y cerca de los bordes graduales puede equivocarse más.</p><Method of="contactos" /></section>
    </main>
  );
}
