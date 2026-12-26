import type { Metadata } from "next";
import { connection } from "next/server";
import Method from "@/components/Method";
import NoData from "@/components/NoData";
import Tonnage from "@/components/Tonnage";
import { num } from "@/lib/format";
import { resources } from "@/lib/server";

export const metadata: Metadata = { title: "Recursos" };

const START = 0.5;
export default async function Page() {
  await connection();
  const data = await resources();
  if (!data) return <NoData what="los recursos" />;
  const most = Math.max(...data.arsenic.map((a) => a.ounces)), here = data.recovery.find((r) => Math.abs(r.cutoff_gpt - START) < 1e-9), dirty = data.arsenic.filter((a) => a.as_from_ppm >= 500).reduce((s, a) => s + a.ounces, 0), all = data.arsenic.reduce((s, a) => s + a.ounces, 0);
  const flat = data.slopes[0], steep = data.slopes[data.slopes.length - 1];
  return (
    <main className="page lab">
      <header className="lead"><h1>¿Cuánto oro hay?</h1><p>Depende de cuánta ley se le exija a la roca para contarla. Mueve la ley de corte y mira cómo cambia.</p></header>
      <section className="panel-wide"><Tonnage data={data} start={START} />
        <p className="note">Inferido es la categoría de menor confianza: basta un sondaje a 50 metros. El rango solo mide la variación de la ley; la densidad y la forma de las rocas también son inciertas, y no están incluidas.</p><Method of="simulacion" /></section>
      <section className="panel-wide"><h2>El arsénico se lleva una parte</h2><p className="intro">El oro viene con arsénico, que dificulta recuperarlo. Sobre {num(START, 1)} g/t, la planta recuperaría {here?.recovery_p50 ? num(here.recovery_p50 * 100) : "cerca de 87"} %, y {num((100 * dirty) / all)} % del oro está en material con más de 500 ppm de arsénico.</p>
        <ul className="weights wide arsenic">{data.arsenic.map((a) => <li key={a.as_from_ppm}><span>{a.as_to_ppm === null ? `Más de ${num(a.as_from_ppm)} ppm` : `${num(a.as_from_ppm)} a ${num(a.as_to_ppm)} ppm`}</span><i><b className="lost" style={{ width: `${(100 * a.ounces) / most}%` }} /><b style={{ width: `${(100 * a.recovered_ounces) / most}%` }} /></i><em>{num(a.ounces / 1000)}</em></li>)}<li className="hint-row">Miles de onzas según el arsénico del material. Lo oscuro se recupera; lo claro se pierde.</li></ul>
        <p className="note">No hay ensayos metalúrgicos: la relación entre arsénico y recuperación es un supuesto. {flat && steep && `Si el arsénico no afectara, se recuperarían ${num(flat.recovered_ounces_p50 / 1e6, 2)} millones de onzas; con el doble de efecto, ${num(steep.recovered_ounces_p50 / 1e6, 2)}.`}</p><Method of="arsenico" /></section>
    </main>
  );
}
