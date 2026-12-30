import type { Metadata } from "next";
import Link from "next/link";
import { connection } from "next/server";
import NoData from "@/components/NoData";
import { num, signed } from "@/lib/format";
import { msg, type Msg } from "@/lib/i18n";
import { score } from "@/lib/lab";
import { REPO } from "@/lib/methods";
import { journey, machineLearning } from "@/lib/server";
import { getT } from "@/lib/server-lang";

export const generateMetadata = async (): Promise<Metadata> => ({ title: (await getT())("En un minuto") });

const STEPS: [Msg, Msg][] = [
  [msg("Ordenar los datos"), msg("Se limpian los sondajes y se aparta lo que no cuadra, con cada regla escrita.")],
  [msg("Estimar el oro"), msg("Se calcula la ley de cada bloque y se simulan 100 yacimientos posibles.")],
  [msg("Diseñar la mina"), msg("Se busca el rajo que más vale y se decide qué sacar cada año.")],
  [msg("Ponerle precio"), msg("Se descuentan costos, impuestos y tiempo, con miles de precios posibles del oro.")],
];

/** Todo el proyecto en lo que alcanza a leer alguien apurado. */
export default async function Page() {
  const t = await getT();
  await connection();
  const [data, lab] = await Promise.all([journey(), machineLearning()]);
  if (!data) return <NoData what={t("el modelo del yacimiento cargado")} />;
  const { facts } = data.scene, { risk } = data, moz = (oz: number) => num(oz / 1e6, 1);
  const blind = lab && score(lab.data, "geochem", "block"), easy = lab && score(lab.data, "geochem", "random");
  return (
    <main className="page minute">
      <header className="lead"><h1>{t("El proyecto en un minuto")}</h1>
        <p>{t("Hay un cerro con oro y {0} sondajes. ¿Conviene abrir una mina ahí? Este proyecto responde de punta a punta, desde los archivos crudos hasta el valor del negocio.", num(facts.holes))}</p></header>
      <section aria-labelledby="did"><h2 id="did">{t("Lo que se hizo")}</h2>
        <ol className="minute-steps">{STEPS.map(([name, what], i) => <li key={i}><h3>{t(name)}</h3><p>{t(what)}</p></li>)}</ol></section>
      <section aria-labelledby="got"><h2 id="got">{t("Lo que salió")}</h2>
        <div className="minute-results">
          <Link href="/recursos"><strong>{moz(facts.ounces.p50)}</strong><b>{t("millones de onzas de oro")}</b><p>{t("Entre {0} y {1} en 8 de cada 10 simulaciones. El {2} % es Inferido, la categoría de menor confianza.", moz(facts.ounces.p10), moz(facts.ounces.p90), num(facts.inferred_share * 100))}</p></Link>
          <Link href="/economia"><strong>{signed(risk.npv_usd / 1e6)}</strong><b>{t("millones de dólares")}</b><p>{t("Es lo que deja el plan, ya descontado el tiempo. Pero en {0} de cada 100 futuros no rinde lo que se le exige, casi siempre por el precio del oro.", num(risk.negative_share * 100))}</p></Link>
          {blind && easy && <Link href="/machine-learning"><strong>{num(blind.mean * 100)} %</strong><b>{t("de la variación del oro, explicada")}</b><p>{t("Es lo que logra el modelo de machine learning en zonas que no vio. Probado al azar habría parecido {0} %.", num(easy.mean * 100))}</p></Link>}
        </div></section>
      <section aria-labelledby="learned" className="story"><h2 id="learned">{t("Lo que más enseñó")}</h2>
        <p>{t.rich("El este y el norte de la base venían cruzados, y cada sondaje apuntaba hacia otro lado. Se descubrió comparando las leyes de sondajes vecinos. Corregirlo cambió todos los resultados: quedó 28 % menos oro. {0}", <Link href="/como-esta-hecho#error-title">{t("Cómo se comprobó")}</Link>)}</p></section>
      <section aria-labelledby="not"><h2 id="not">{t("Lo que no es")}</h2>
        <p className="intro">{t("No sirve para decidir una inversión. Es un ejercicio académico: varios costos son supuestos y el terreno se dedujo de la boca de los sondajes.")}</p></section>
      <p className="minute-go"><Link href="/rajo" className="go">{t("Ver la mina en 3D")}</Link><Link href="/recorrido" className="go minute-quiet">{t("Empezar el recorrido")}</Link><a href={REPO} target="_blank" rel="noreferrer" className="go minute-quiet">{t("Ver el código")}</a></p>
    </main>
  );
}
