import type { Metadata } from "next";
import { connection } from "next/server";
import { Bias, Skills, Swaths } from "@/components/Checks";
import Method from "@/components/Method";
import NoData from "@/components/NoData";
import Slice from "@/components/Slice";
import { listed, num } from "@/lib/format";
import { biased, unreliable } from "@/lib/pages";
import { DOMAINS } from "@/lib/scene";
import { estimate } from "@/lib/server";

export const metadata: Metadata = { title: "Estimación" };

export default async function Page() {
  await connection();
  const data = await estimate();
  if (!data) return <NoData what="el modelo de bloques" />;
  const order = Object.keys(DOMAINS), rock = (d: string) => (DOMAINS[d]?.name ?? d).toLowerCase(), { out, within } = biased(data.bias), weak = order.filter((d) => unreliable(data.skill).includes(d)), sims = data.simulation[0]?.realizations;
  return (
    <main className="page lab">
      <header className="lead"><h1>¿Qué ley tiene la roca que nadie perforó?</h1><p>El yacimiento se divide en bloques, y la ley de cada uno se estima con las muestras cercanas de su misma roca. Recórrelo por dentro.</p></header>
      <section className="panel-wide"><h2>Un corte del yacimiento</h2><p className="intro">Cada celda mide 20 metros y promedia 16 bloques. El kriging le da un solo valor, suave. La simulación genera 100 yacimientos posibles, y con ellos dice en qué rango puede estar su ley. Compara ambos con los sondajes.</p><Slice info={data.scene} /><Method of="kriging" /></section>
      <h2 className="split">¿Se le puede creer?</h2>
      <div className="grid-2">
        <section className="card"><h2>¿Infla el promedio?</h2><p>El kriging se compara con copiar la muestra más cercana, que no suaviza. El punto es la diferencia; la línea, lo que podría deberse al azar.</p><Bias rows={data.bias} />
          <p className="read">{out.length === 0 ? "En todas las rocas la diferencia cabe en el azar." : `${out.map((b) => `En ${rock(b.domain)} da ${num(Math.abs(b.difference) * 100)} % ${b.difference > 0 ? "más" : "menos"}`).join(". ")}, y el azar no lo explica: es la mayor duda del modelo.${within.length > 0 ? ` En ${listed(within.map((b) => rock(b.domain)))}, la diferencia cabe en el azar.` : ""}`}</p></section>
        <section className="card"><h2>¿Predice lo que no vio?</h2><p>Se esconde un sondaje, o toda su plataforma, y se predice. La cifra es el error que se evita frente a decir siempre el promedio.</p><Skills rows={data.skill} /><p className="read">Negativo: el promedio acierta más que el modelo.{weak.length > 0 && ` En ${listed(weak.map(rock))} el modelo no le gana al promedio, o apenas, así que no conviene leer bloques sueltos.`}</p></section>
      </div>
      <section className="panel-wide"><h2>¿Sigue a los datos a lo largo del yacimiento?</h2><Swaths rows={data.swaths} /></section>
      <section className="panel-wide"><h2>¿La simulación respeta los datos?</h2><p className="intro">Se simulan {sims} yacimientos aparte y se revisan. En la escala normal, el promedio debe ser 0 y la varianza 1.</p>
        <div className="scroll"><table><thead><tr>{["Roca", "Promedio (ideal 0)", "Varianza (ideal 1)", "Error del variograma"].map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead><tbody>{order.flatMap((d) => data.simulation.filter((s) => s.domain === d)).map((s) => <tr key={s.domain}><th scope="row">{DOMAINS[s.domain]!.name}</th><td>{num(s.ns_mean, 2)}</td><td>{num(s.ns_variance, 2)}</td><td>{num(s.variogram_error * 100, 1)} %</td></tr>)}</tbody></table></div>
        <Method of="validacion" /><Method of="simulacion" /></section>
    </main>
  );
}
