import type { Metadata } from "next";
import { connection } from "next/server";
import Method from "@/components/Method";
import NoData from "@/components/NoData";
import Tonnage from "@/components/Tonnage";
import { num } from "@/lib/format";
import { resources } from "@/lib/server";
import { getT } from "@/lib/server-lang";

export const generateMetadata = async (): Promise<Metadata> => ({ title: (await getT())("Recursos") });

export default async function Page() {
  const t = await getT();
  await connection();
  const data = await resources();
  if (!data) return <NoData what={t("los recursos")} />;
  const start = data.cutoff_gpt, most = Math.max(...data.arsenic.map((a) => a.ounces)), here = data.recovery.find((r) => Math.abs(r.cutoff_gpt - start) < 1e-9)?.recovery_ok, dirty = data.arsenic.filter((a) => a.as_from_ppm >= 500).reduce((s, a) => s + a.ounces, 0), all = data.arsenic.reduce((s, a) => s + a.ounces, 0);
  const flat = data.slopes.find((s) => s.slope_per_decade === 0), now = data.slopes.find((s) => s.current), twice = now && data.slopes.find((s) => Math.abs(s.slope_per_decade - 2 * now.slope_per_decade) < 1e-9);
  return (
    <main className="page lab">
      <header className="lead"><h1>{t("¿Cuánto oro hay?")}</h1><p>{t("Depende de cuánta ley se le exija a la roca para contarla. Mueve la ley de corte y mira cómo cambia.")}</p></header>
      <section className="panel-wide"><Tonnage data={data} start={start} />
        <p className="note">{t("Inferido es la categoría de menor confianza: basta un sondaje a 50 metros. El rango solo mide la variación de la ley; la densidad y la forma de las rocas también son inciertas, y no están incluidas. Lo que quedaría sobre el terreno no se cuenta, pero esa superficie se interpoló desde la boca de los sondajes y tiene decenas de metros de error.")}</p><Method of="simulacion" /></section>
      <section className="panel-wide"><h2>{t("El arsénico se lleva una parte")}</h2><p className="intro">{t("El oro viene con arsénico, que dificulta recuperarlo. Sobre {0} g/t, {1}{2} % del oro está en material con más de 500 ppm de arsénico. Esta parte usa el kriging, porque el arsénico solo se estimó así.", num(start, 1), here != null && t("la planta recuperaría {0} %, y", num(here * 100)) + " ", num((100 * dirty) / all))}</p>
        <ul className="weights wide arsenic">{data.arsenic.map((a) => <li key={a.as_from_ppm}><span>{a.as_to_ppm === null ? t("Más de {0} ppm", num(a.as_from_ppm)) : t("{0} a {1} ppm", num(a.as_from_ppm), num(a.as_to_ppm))}</span><i><b className="lost" style={{ width: `${(100 * a.ounces) / most}%` }} /><b style={{ width: `${(100 * a.recovered_ounces) / most}%` }} /></i><em>{num(a.ounces / 1000)}</em></li>)}<li className="hint-row">{t("Miles de onzas según el arsénico del material. Lo oscuro se recupera; lo claro se pierde.")}</li></ul>
        <p className="note">{t("No hay ensayos metalúrgicos: la relación entre arsénico y recuperación es un supuesto. {0}", flat && twice && t("Si el arsénico no afectara, se recuperarían {0} millones de onzas; con el doble de efecto, {1}.", num(flat.recovered_ounces_ok / 1e6, 2), num(twice.recovered_ounces_ok / 1e6, 2)))}</p><Method of="arsenico" /></section>
    </main>
  );
}
