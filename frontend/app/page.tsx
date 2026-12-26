import Link from "next/link";
import { connection } from "next/server";
import Hero from "@/components/Hero";
import NoData from "@/components/NoData";
import { num } from "@/lib/format";
import { journey } from "@/lib/server";

const moz = (ounces: number) => num(ounces / 1e6, 1);

export default async function Home() {
  await connection();
  const data = await journey();
  if (!data) return <NoData what="el modelo del yacimiento cargado" />;
  const { facts } = data.scene, { risk } = data, wins = risk.npv_usd >= 0;
  const steps = [
    ["¿Qué hay bajo el cerro?", `${num(facts.holes)} sondajes`, `${num(facts.metres / 1000)} km de perforación, limpiados y ubicados en el espacio.`, "Datos"],
    ["¿Dónde está el oro?", `${num(facts.grade_gpt.BX ?? 0, 2)} g/t en la brecha`, "Promedio de sus muestras. Cada tipo de roca se modela en 3D y se estima por separado.", "Geología"],
    ["¿Cuánto hay?", `${moz(facts.ounces.p50)} millones de onzas`, `Entre ${moz(facts.ounces.p10)} y ${moz(facts.ounces.p90)} en 8 de cada 10 simulaciones.`, "Geoestadística"],
    ["¿Qué conviene sacar?", `${num(facts.plan.ore_t / 1e6)} millones de toneladas`, `En ${num(facts.plan.operating_years)} años, moviendo ${num(facts.plan.strip_ratio, 1)} toneladas de estéril por cada una de mineral.`, "Planificación"],
    ["¿Es negocio?", `${wins ? "Gana" : "Faltan"} ${num(Math.abs(risk.npv_usd) / 1e6)} millones USD`, `Con el precio incierto, el valor central baja a ${num(risk.npv_p50_usd / 1e6)}, y en ${num(risk.negative_share * 100)} de cada 100 futuros no rinde lo que se le exige.`, "Economía"],
  ] as const;
  return (
    <main className="home">
      <Hero info={data.scene} />
      <section className="answers" aria-labelledby="answers-title">
        <h2 id="answers-title">Cinco preguntas, cinco respuestas</h2>
        <ol>{steps.map(([question, answer, detail, field], i) => (
          <li key={question}><Link href={i === 0 ? "/recorrido" : `/recorrido?paso=${i + 1}`}><span className="field">{field}</span><h3>{question}</h3><strong>{answer}</strong><p>{detail}</p></Link></li>
        ))}</ol>
      </section>
      <section className="explore" aria-labelledby="explore-title">
        <h2 id="explore-title">Para mirar por dentro</h2>
        <div>
          <Link href="/economia"><h3>Mueve los supuestos</h3><p>Cambia el precio del oro o los costos: el plan de la mina se recalcula entero en décimas de segundo.</p></Link>
          <Link href="/estimacion"><h3>Corta el yacimiento</h3><p>Muévete por dentro del modelo y compara cada bloque con los sondajes que lo rodean.</p></Link>
          <Link href="/variografia"><h3>Gira el elipsoide</h3><p>Hasta dónde se parecen dos muestras, en 3D y en tres cortes, para cada tipo de roca.</p></Link>
          <Link href="/recursos"><h3>Mueve la ley de corte</h3><p>Cuánto oro hay depende de lo que se le exija a la roca para contarla.</p></Link>
          <Link href="/machine-learning"><h3>Desafía al modelo</h3><p>Inventa una muestra y mira cuánto oro espera encontrar el modelo de machine learning.</p></Link>
          <Link href="/como-esta-hecho"><h3>Sigue una cifra hasta su origen</h3><p>Qué pasa desde el archivo crudo hasta la pantalla, qué herramienta actúa en cada paso y cómo se comprobó.</p></Link>
        </div>
      </section>
    </main>
  );
}
