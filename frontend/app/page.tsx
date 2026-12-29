import Link from "next/link";
import { connection } from "next/server";
import { Suspense } from "react";
import Hero from "@/components/Hero";
import HeroText from "@/components/HeroText";
import NoData from "@/components/NoData";
import Waking from "@/components/Waking";
import { num } from "@/lib/format";
import { journey } from "@/lib/server";
import { getT } from "@/lib/server-lang";

const moz = (ounces: number) => num(ounces / 1e6, 1);

async function Content() {
  const t = await getT();
  await connection();
  const data = await journey();
  if (!data) return <NoData what={t("el modelo del yacimiento cargado")} />;
  const { facts } = data.scene, { risk } = data, wins = risk.npv_usd >= 0;
  const steps = [
    [t("¿Qué hay bajo el cerro?"), t("{0} sondajes", num(facts.holes)), t("{0} km de perforación, limpiados y ubicados en el espacio.", num(facts.metres / 1000)), t("Datos")],
    [t("¿Dónde está el oro?"), t("{0} g/t en la brecha", num(facts.grade_gpt.BX ?? 0, 2)), t("Promedio de sus muestras. Cada tipo de roca se modela en 3D y se estima por separado."), t("Geología")],
    [t("¿Cuánto hay?"), t("{0} millones de onzas", moz(facts.ounces.p50)), t("Entre {0} y {1} en 8 de cada 10 simulaciones.", moz(facts.ounces.p10), moz(facts.ounces.p90)), t("Geoestadística")],
    [t("¿Qué conviene sacar?"), t("{0} millones de toneladas", num(facts.plan.ore_t / 1e6)), t("En {0} años, moviendo {1} toneladas de estéril por cada una de mineral.", num(facts.plan.operating_years), num(facts.plan.strip_ratio, 1)), t("Planificación")],
    [t("¿Es negocio?"), t("{0} {1} millones USD", wins ? t("Gana") : t("Faltan"), num(Math.abs(risk.npv_usd) / 1e6)), t("Con el precio incierto, el valor central baja a {0}, y en {1} de cada 100 futuros no rinde lo que se le exige.", num(risk.npv_p50_usd / 1e6), num(risk.negative_share * 100)), t("Economía")],
  ] as const;
  return (
    <main className="home">
      <Hero info={data.scene} />
      <section className="answers" aria-labelledby="answers-title">
        <h2 id="answers-title">{t("Cinco preguntas, cinco respuestas")}</h2>
        <ol>{steps.map(([question, answer, detail, field], i) => (
          <li key={question}><Link href={i === 0 ? "/recorrido" : `/recorrido?paso=${i + 1}`}><span className="field">{field}</span><h3>{question}</h3><strong>{answer}</strong><p>{detail}</p></Link></li>
        ))}</ol>
      </section>
      <section className="explore" aria-labelledby="explore-title">
        <h2 id="explore-title">{t("Para mirar por dentro")}</h2>
        <div>
          <Link href="/economia"><h3>{t("Mueve los supuestos")}</h3><p>{t("Cambia el precio del oro o los costos: el plan de la mina se recalcula entero en décimas de segundo.")}</p></Link>
          <Link href="/estimacion"><h3>{t("Corta el yacimiento")}</h3><p>{t("Muévete por dentro del modelo y compara cada bloque con los sondajes que lo rodean.")}</p></Link>
          <Link href="/variografia"><h3>{t("Gira el elipsoide")}</h3><p>{t("Hasta dónde se parecen dos muestras, en 3D y en tres cortes, para cada tipo de roca.")}</p></Link>
          <Link href="/recursos"><h3>{t("Mueve la ley de corte")}</h3><p>{t("Cuánto oro hay depende de lo que se le exija a la roca para contarla.")}</p></Link>
          <Link href="/machine-learning"><h3>{t("Desafía al modelo")}</h3><p>{t("Inventa una muestra y mira cuánto oro espera encontrar el modelo de machine learning.")}</p></Link>
          <Link href="/como-esta-hecho"><h3>{t("Sigue una cifra hasta su origen")}</h3><p>{t("Qué pasa desde el archivo crudo hasta la pantalla, qué herramienta actúa en cada paso y cómo se comprobó.")}</p></Link>
        </div>
      </section>
    </main>
  );
}

export default function Home() {
  return <Suspense fallback={<main className="home"><section className="hero"><HeroText /><Waking /></section></main>}><Content /></Suspense>;
}
