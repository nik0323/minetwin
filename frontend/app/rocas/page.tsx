import type { Metadata } from "next";
import { connection } from "next/server";
import Contacts from "@/components/Contacts";
import Method from "@/components/Method";
import NoData from "@/components/NoData";
import RockBars from "@/components/RockBars";
import { num } from "@/lib/format";
import { DOMAINS } from "@/lib/scene";
import { rocks } from "@/lib/server";
import { getT } from "@/lib/server-lang";

export const generateMetadata = async (): Promise<Metadata> => ({ title: (await getT())("Rocas") });

export default async function Page() {
  const t = await getT();
  await connection();
  const data = await rocks();
  if (!data) return <NoData what={t("las leyes por tipo de roca")} />;
  const order = Object.keys(DOMAINS), main = data.rocks.filter((r) => r.domain in DOMAINS).sort((a, b) => order.indexOf(a.domain) - order.indexOf(b.domain)), bx = main.find((r) => r.domain === "BX"), qdp = main.find((r) => r.domain === "QDP"), hard = data.contacts.filter((c) => c.kind === "duro").length;
  return (
    <main className="page lab">
      <header className="lead"><h1>{t("¿Por qué estimar cada roca por separado?")}</h1><p>{t("Porque el oro no se reparte igual. Promediar roca rica con roca pobre le inventaría oro a la pobre y se lo quitaría a la rica.")}</p></header>
      <section className="reach"><p>{t.rich("La brecha tiene en promedio {0}; el pórfido, {1}.", <b>{num(bx?.mean_gpt ?? 0, 2)} g/t</b>, <b>{num(qdp?.mean_gpt ?? 0, 2)}</b>)}</p></section>
      <section className="panel-wide"><h2>{t("Cuánto oro trae cada roca")}</h2><p className="intro">{t("Cada fila resume miles de muestras. Cada marca de la escala es diez veces la anterior, porque unas pocas leyes son cientos de veces la típica.")}</p><RockBars rocks={main} />
        <div className="scroll"><table><thead><tr>{[t("Roca"), t("Muestras"), t("Metros"), t("Ley media (g/t)"), t("Ley máxima (g/t)"), t("Variabilidad")].map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead><tbody>{main.map((r) => <tr key={r.domain}><th scope="row">{t(DOMAINS[r.domain]!.name)}</th><td>{num(r.n)}</td><td>{num(r.metres)}</td><td>{num(r.mean_gpt, 2)}</td><td>{num(r.max_gpt, 1)}</td><td>{num(r.cv, 1)}</td></tr>)}</tbody></table></div>
        <p className="read">{t("Variabilidad: desviación dividida por el promedio. Mientras más alta, más cuesta estimar bien.")}</p></section>
      <section className="panel-wide"><h2>{t("Qué pasa al cruzar de una roca a otra")}</h2><p className="intro">{t("Si la ley salta justo en el borde, conviene no mezclar muestras de un lado con el otro. Si cambia de a poco, separar es una simplificación.")}</p><Contacts contacts={data.contacts} />
        <p className="note">{t("La ley salta en {0} de los {1} contactos. Aun así, el proyecto estima cada roca sola en todos los casos: es más simple, y cerca de los bordes graduales puede equivocarse más.", hard, data.contacts.length)}</p><Method of="contactos" /></section>
    </main>
  );
}
