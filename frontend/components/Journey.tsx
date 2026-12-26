"use client";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { num, withUnit } from "@/lib/format";
import { DOMAINS, GRADE_CSS, type JourneyData } from "@/lib/scene";
import NpvChart from "./NpvChart";
import Method from "./Method";
import Source, { SourceTag } from "./Source";

const JourneyScene = dynamic(() => import("./JourneyScene"), { ssr: false, loading: () => <div className="scene" /> });
const STEPS = ["Sondajes", "Geología", "Estimación", "Rajo", "Negocio"];
const LAST = STEPS.length - 1;

function Fact({ value, unit, children, source }: { value: string; unit: string; children: React.ReactNode; source: React.ReactNode }) {
  return <div className="fact"><div className="fact-v">{value}<small>{unit}</small></div><div className="fact-l">{children} {source}</div></div>;
}
const Ramp = ({ label }: { label: string }) => <div className="ramp"><span>{label}</span><div style={{ background: GRADE_CSS }} /><ol><li>0.1</li><li>1</li><li>10</li></ol></div>;
const moz = (ounces: number) => num(ounces / 1e6, 1);

function Panel({ step, data }: { step: number; data: JourneyData }) {
  const { facts } = data.scene, { plan, grade_gpt: grade, ounces, cutoff_gpt: cutoff } = facts, { risk } = data;
  if (step === 0) return (
    <>
      <h1>¿Qué hay bajo el cerro?</h1>
      <p>Los datos vienen de un curso universitario, Modelamiento y Evaluación de Recursos. Cada línea es un sondaje, una perforación que se analiza tramo a tramo. Mientras más claro el tramo, más oro tiene.</p>
      <div className="facts-list">
        <Fact value={num(facts.holes)} unit="sondajes" source={<SourceTag kind="dato" of="Sondajes" title="Base de sondajes del curso">Los sondajes están rotulados en cuatro campañas, de 2005 a 2008. Se usan {facts.holes_used}, que son los que se ven: los otros {facts.holes - facts.holes_used} tienen coordenadas sospechosas, a pasos perfectamente iguales, y quedaron fuera.</SourceTag>}>en la base, de cuatro campañas</Fact>
        <Fact value={num(facts.metres)} unit="metros" source={<SourceTag kind="dato" of="Metros perforados" title="Base de sondajes del curso">Suma de la profundidad final de cada sondaje.</SourceTag>}>de perforación en total</Fact>
      </div>
      <Ramp label="Oro en cada tramo (gramos por tonelada). Verde: sin análisis" />
      <p className="aside">Arrastra para girar. Para acercarte usa la rueda o dos dedos. El velo rosado es la superficie del cerro: puedes apagarlo.</p>
      <p className="aside"><SourceTag kind="calculo" of="Este y norte" title="Ejes corregidos">La base trae cruzados el este y el norte. Se comprobó comparando sondajes vecinos: con los ejes corregidos coinciden mejor en roca y en oro. Las coordenadas se muestran desde una esquina de la zona.</SourceTag> Coordenadas locales, en metros.</p>
      <Method of="traza" />
    </>
  );
  if (step === 1) return (
    <>
      <h1>¿Dónde se concentra el oro?</h1>
      <p>{grade.BX && grade.MB ? <>En la brecha: tiene en promedio {num(grade.BX, 2)} gramos de oro por tonelada en sus muestras, unas {num(grade.BX / grade.MB)} veces lo que tiene el mármol que la rodea. Por eso cada roca se estima por separado.</> : "Cada tipo de roca tiene una cantidad distinta de oro, y por eso se estima por separado."}</p>
      <ul className="rocks">
        {Object.entries(DOMAINS).map(([code, d]) => <li key={code}><i style={{ background: d.color }} /><b>{d.name}</b><span>{d.plain}</span><em>{grade[code] === undefined ? "" : `${num(grade[code], 2)} g/t`}</em></li>)}
      </ul>
      <p className="aside"><SourceTag kind="calculo" of="Formas de las rocas" title="Volúmenes modelados">Salen de la roca que se registró en cada sondaje. Entre una perforación y otra, la forma es una estimación. Hay otras dos rocas, muy escasas, que no se muestran.</SourceTag> Formas modeladas entre sondajes.</p>
      <Method of="solidos" />
    </>
  );
  if (step === 2) return (
    <>
      <h1>¿Cuánto oro hay?</h1>
      <p>Entre sondajes nadie ha visto la roca. Se divide el cerro en cubos y se estima cada uno con las muestras cercanas. Aquí se ven los que llegan a {num(cutoff, 1)} gramos por tonelada.</p>
      <div className="facts-list">
        <Fact value={moz(ounces.p50)} unit="millones de onzas" source={<SourceTag kind="calculo" of="Oro en el terreno" title="Simulación geoestadística">Valor central, sobre {num(cutoff, 1)} g/t y a 50 metros o menos de un sondaje. No es lo que se recupera ni una reserva, y una parte menor queda por sobre el terreno, que es aproximado.</SourceTag>}>de oro en el terreno. El {num(facts.inferred_share * 100)} % es recurso inferido, la categoría de menor confianza.</Fact>
        <Fact value={`${moz(ounces.p10)} a ${moz(ounces.p90)}`} unit="millones" source={<SourceTag kind="calculo" of="Rango del oro" title="Simulación geoestadística">Percentiles 10 y 90. No incluye la duda sobre la forma de las rocas ni sobre su densidad, así que el rango real es más ancho.</SourceTag>}>en 8 de cada 10 simulaciones</Fact>
      </div>
      <Ramp label="Oro estimado por cubo (gramos por tonelada)" />
      <p className="aside"><SourceTag kind="calculo" of="Cubos de la vista" title="Kriging ordinario">Cada cubo de 20 metros promedia bloques más chicos, estimados con kriging. La cifra de arriba sale de la simulación, que además mide la duda; por eso no son exactamente los mismos bloques.</SourceTag> Los cubos muestran la estimación; la cifra, la simulación.</p>
      <p className="aside"><Link href="/estimacion">Recorrer el modelo por dentro</Link> o <Link href="/recursos">mover la ley de corte</Link>.</p>
      <Method of="simulacion" />
      <Method of="kriging" />
    </>
  );
  if (step === 3) return (
    <>
      <h1>¿Qué parte conviene sacar?</h1>
      <p>Solo la que paga su propio costo, contando la roca sin valor que hay que mover para llegar a ella. Lo claro es la excavación que resulta, el rajo.</p>
      <div className="facts-list">
        <Fact value={num(plan.ore_t / 1e6)} unit="millones de toneladas" source={<SourceTag kind="calculo" of="Mineral" title="Plan minero elegido">Con una ley media de {num(plan.au_gpt, 2)} gramos por tonelada.</SourceTag>}>de mineral, en {num(plan.operating_years)} años</Fact>
        <Fact value={num(plan.strip_ratio)} unit="toneladas" source={<SourceTag kind="calculo" of="Roca sin valor" title="Plan minero elegido">Estéril dividido por mineral, en todo el plan.</SourceTag>}>de roca sin valor por cada tonelada de mineral</Fact>
      </div>
      {data.slope && <p className="aside"><Source from={data.slope} /> Paredes a {num(data.slope.value)}°.</p>}
      <p className="aside"><SourceTag kind="supuesto" of="Terreno" title="Superficie aproximada">No hay topografía: el terreno se interpola desde la boca de los sondajes, con errores de decenas de metros lejos de ellos.</SourceTag> El terreno es aproximado. Las curvas marcan cada 50 metros de altura. Apaga la superficie para ver los cubos con oro dentro y fuera del rajo.</p>
      <Method of="rajo" />
    </>
  );
  const wins = risk.npv_usd >= 0;
  return (
    <>
      <h1>¿Se gana dinero?</h1>
      <p>{wins ? "En el caso base sí: quedan" : "En el caso base no: faltan"} {num(Math.abs(risk.npv_usd) / 1e6)} millones de dólares, después de exigirle {data.rate ? `un ${withUnit(data.rate.value, data.rate.unit)} al año` : "un rendimiento anual"}. Con el precio incierto, el valor central baja a {num(risk.npv_p50_usd / 1e6)}, y en {num(risk.negative_share * 100)} de cada 100 futuros simulados no alcanza lo exigido.</p>
      <NpvChart bins={risk.bins} />
      <p className="aside"><SourceTag kind="calculo" of="Resultados simulados" title="Simulación del precio y de la ley">Miles de combinaciones de precio del oro y de ley del mineral sobre el mismo plan, después de impuestos.</SourceTag> No es un pronóstico: muestra qué tan incierto es.</p>
      <Link className="cta" href="/economia">Probar con otros supuestos</Link>
      <Method of="van" />
      <Method of="riesgo" />
    </>
  );
}

/** Recorrido del yacimiento en cinco etapas: una pregunta, una vista y las cifras que la responden. */
export default function Journey({ data }: { data: JourneyData }) {
  const asked = Number(useSearchParams().get("paso")) - 1, valid = Number.isInteger(asked) && asked >= 0 && asked <= LAST ? asked : 0;
  const [step, setStep] = useState(valid);
  // El menú o un enlace cambian la dirección sin pasar por `go`.
  useEffect(() => setStep(valid), [valid]);
  const panel = useRef<HTMLElement>(null);
  const go = (to: number) => {
    setStep(to);
    window.history.replaceState(null, "", to === 0 ? "/recorrido" : `/recorrido?paso=${to + 1}`);
    panel.current?.scrollTo({ top: 0 });
  };
  const latest = useRef({ step, go });
  latest.current = { step, go };
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).closest("input, select, textarea") || e.altKey || e.ctrlKey || e.metaKey) return;
      const { step: now, go: move } = latest.current;
      if (e.key === "ArrowRight" && now < LAST) move(now + 1);
      if (e.key === "ArrowLeft" && now > 0) move(now - 1);
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);
  return (
    <main className="journey">
      <div className="stage"><JourneyScene step={step} info={data.scene} /></div>
      <p className="sr" aria-live="polite">Paso {step + 1} de {STEPS.length}: {STEPS[step]}</p>
      <section className="panel" ref={panel}><Panel step={step} data={data} /></section>
      <nav className="steps" aria-label="Etapas del recorrido">
        <ol>{STEPS.map((name, i) => (
          <li key={name}><button type="button" aria-current={i === step ? "step" : undefined} className={i < step ? "done" : ""} onClick={() => go(i)}><span>{i + 1}</span>{name}</button></li>
        ))}</ol>
        <button type="button" className="next" onClick={() => go(step === LAST ? 0 : step + 1)}>{step === LAST ? "Volver al inicio" : `Seguir con ${STEPS[step + 1]!.toLowerCase()}`}</button>
      </nav>
    </main>
  );
}
