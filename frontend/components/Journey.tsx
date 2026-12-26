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
import { useT } from "@/lib/lang";
import { msg, type Msg } from "@/lib/i18n";

const JourneyScene = dynamic(() => import("./JourneyScene"), { ssr: false, loading: () => <div className="scene" /> });
const STEPS = [msg("Sondajes"), msg("Geología"), msg("Estimación"), msg("Rajo"), msg("Negocio")];
const LAST = STEPS.length - 1;

function Fact({ value, unit, children, source }: { value: string; unit: string; children: React.ReactNode; source: React.ReactNode }) {
  return <div className="fact"><div className="fact-v">{value}<small>{unit}</small></div><div className="fact-l">{children} {source}</div></div>;
}
const Ramp = ({ label }: { label: string }) => <div className="ramp"><span>{label}</span><div style={{ background: GRADE_CSS }} /><ol><li>0.1</li><li>1</li><li>10</li></ol></div>;
const moz = (ounces: number) => num(ounces / 1e6, 1);

function Panel({ step, data }: { step: number; data: JourneyData }) {
  const t = useT();
  const { facts } = data.scene, { plan, grade_gpt: grade, ounces, cutoff_gpt: cutoff } = facts, { risk } = data;
  if (step === 0) return (
    <>
      <h1>{t("¿Qué hay bajo el cerro?")}</h1>
      <p>{t("Los datos vienen de un curso universitario, Modelamiento y Evaluación de Recursos. Cada línea es un sondaje, una perforación que se analiza tramo a tramo. Mientras más claro el tramo, más oro tiene.")}</p>
      <div className="facts-list">
        <Fact value={num(facts.holes)} unit={t("sondajes")} source={<SourceTag kind="dato" of={t("Sondajes")} title={t("Base de sondajes del curso")}>{t("Los sondajes están rotulados en cuatro campañas, de 2005 a 2008. Se usan {0}, que son los que se ven: los otros {1} tienen coordenadas sospechosas, a pasos perfectamente iguales, y quedaron fuera.", facts.holes_used, facts.holes - facts.holes_used)}</SourceTag>}>{t("en la base, de cuatro campañas")}</Fact>
        <Fact value={num(facts.metres)} unit={t("metros")} source={<SourceTag kind="dato" of={t("Metros perforados")} title={t("Base de sondajes del curso")}>{t("Suma de la profundidad final de cada sondaje.")}</SourceTag>}>{t("de perforación en total")}</Fact>
      </div>
      <Ramp label={t("Oro en cada tramo (gramos por tonelada). Verde: sin análisis")} />
      <p className="aside">{t("Arrastra para girar. Para acercarte usa la rueda o dos dedos. El velo rosado es la superficie del cerro: puedes apagarlo.")}</p>
      <p className="aside">{t.rich("{0} Coordenadas locales, en metros.", <SourceTag kind="calculo" of={t("Este y norte")} title={t("Ejes corregidos")}>{t("La base trae cruzados el este y el norte. Se comprobó comparando sondajes vecinos: con los ejes corregidos coinciden mejor en roca y en oro. Las coordenadas se muestran desde una esquina de la zona.")}</SourceTag>)}</p>
      <Method of="traza" />
    </>
  );
  if (step === 1) return (
    <>
      <h1>{t("¿Dónde se concentra el oro?")}</h1>
      <p>{grade.BX && grade.MB ? <>{t("En la brecha: tiene en promedio {0} gramos de oro por tonelada en sus muestras, unas {1} veces lo que tiene el mármol que la rodea. Por eso cada roca se estima por separado.", num(grade.BX, 2), num(grade.BX / grade.MB))}</> : t("Cada tipo de roca tiene una cantidad distinta de oro, y por eso se estima por separado.")}</p>
      <ul className="rocks">
        {Object.entries(DOMAINS).map(([code, d]) => <li key={code}><i style={{ background: d.color }} /><b>{t(d.name)}</b><span>{t(d.plain)}</span><em>{grade[code] === undefined ? "" : `${num(grade[code], 2)} g/t`}</em></li>)}
      </ul>
      <p className="aside">{t.rich("{0} Formas modeladas entre sondajes.", <SourceTag kind="calculo" of={t("Formas de las rocas")} title={t("Volúmenes modelados")}>{t("Salen de la roca que se registró en cada sondaje. Entre una perforación y otra, la forma es una estimación. Hay otras dos rocas, muy escasas, que no se muestran.")}</SourceTag>)}</p>
      <Method of="solidos" />
    </>
  );
  if (step === 2) return (
    <>
      <h1>{t("¿Cuánto oro hay?")}</h1>
      <p>{t("Entre sondajes nadie ha visto la roca. Se divide el cerro en cubos y se estima cada uno con las muestras cercanas. Aquí se ven los que llegan a {0} gramos por tonelada.", num(cutoff, 1))}</p>
      <div className="facts-list">
        <Fact value={moz(ounces.p50)} unit={t("millones de onzas")} source={<SourceTag kind="calculo" of={t("Oro en el terreno")} title={t("Simulación geoestadística")}>{t("Valor central, sobre {0} g/t y a 50 metros o menos de un sondaje. No es lo que se recupera ni una reserva. Lo que quedaría sobre el terreno, que es aproximado, no se cuenta.", num(cutoff, 1))}</SourceTag>}>{t("de oro en el terreno. El {0} % es recurso inferido, la categoría de menor confianza.", num(facts.inferred_share * 100))}</Fact>
        <Fact value={t("{0} a {1}", moz(ounces.p10), moz(ounces.p90))} unit={t("millones")} source={<SourceTag kind="calculo" of={t("Rango del oro")} title={t("Simulación geoestadística")}>{t("Percentiles 10 y 90. No incluye la duda sobre la forma de las rocas ni sobre su densidad, así que el rango real es más ancho.")}</SourceTag>}>{t("en 8 de cada 10 simulaciones")}</Fact>
      </div>
      <Ramp label={t("Oro estimado por cubo (gramos por tonelada)")} />
      <p className="aside">{t.rich("{0} Los cubos muestran la estimación; la cifra, la simulación.", <SourceTag kind="calculo" of={t("Cubos de la vista")} title={t("Kriging ordinario")}>{t("Cada cubo de 20 metros promedia bloques más chicos, estimados con kriging. La cifra de arriba sale de la simulación, que además mide la duda; por eso no son exactamente los mismos bloques.")}</SourceTag>)}</p>
      <p className="aside">{t.rich("{0} o {1}.", <Link href="/estimacion">{t("Recorrer el modelo por dentro")}</Link>, <Link href="/recursos">{t("mover la ley de corte")}</Link>)}</p>
      <Method of="simulacion" />
      <Method of="kriging" />
    </>
  );
  if (step === 3) return (
    <>
      <h1>{t("¿Qué parte conviene sacar?")}</h1>
      <p>{t("Solo la que paga su propio costo, contando la roca sin valor que hay que mover para llegar a ella. Lo claro es la excavación que resulta, el rajo.")}</p>
      <div className="facts-list">
        <Fact value={num(plan.ore_t / 1e6)} unit={t("millones de toneladas")} source={<SourceTag kind="calculo" of={t("Mineral")} title={t("Plan minero elegido")}>{t("Con una ley media de {0} gramos por tonelada.", num(plan.au_gpt, 2))}</SourceTag>}>{t("de mineral, en {0} años", num(plan.operating_years))}</Fact>
        <Fact value={num(plan.strip_ratio)} unit={t("toneladas")} source={<SourceTag kind="calculo" of={t("Roca sin valor")} title={t("Plan minero elegido")}>{t("Estéril dividido por mineral, en todo el plan.")}</SourceTag>}>{t("de roca sin valor por cada tonelada de mineral")}</Fact>
      </div>
      {data.slope && <p className="aside">{t.rich("{0} Paredes a {1}°.", <Source from={data.slope} />, num(data.slope.value))}</p>}
      <p className="aside">{t.rich("{0} El terreno es aproximado. Las curvas marcan cada 50 metros de altura. Apaga la superficie para ver los cubos con oro dentro y fuera del rajo.", <SourceTag kind="supuesto" of={t("Terreno")} title={t("Superficie aproximada")}>{t("No hay topografía: el terreno se interpola desde la boca de los sondajes, con errores de decenas de metros lejos de ellos.")}</SourceTag>)}</p>
      <Method of="rajo" />
    </>
  );
  const wins = risk.npv_usd >= 0;
  return (
    <>
      <h1>{t("¿Se gana dinero?")}</h1>
      <p>{t("{0} {1} millones de dólares, después de exigirle {2}. Con el precio incierto, el valor central baja a {3}, y en {4} de cada 100 futuros simulados no alcanza lo exigido.", wins ? t("En el caso base sí: quedan") : t("En el caso base no: faltan"), num(Math.abs(risk.npv_usd) / 1e6), data.rate ? t("un {0} al año", withUnit(t, data.rate.value, data.rate.unit)) : t("un rendimiento anual"), num(risk.npv_p50_usd / 1e6), num(risk.negative_share * 100))}</p>
      <NpvChart bins={risk.bins} />
      <p className="aside">{t.rich("{0} No es un pronóstico: muestra qué tan incierto es.", <SourceTag kind="calculo" of={t("Resultados simulados")} title={t("Simulación del precio y de la ley")}>{t("Miles de combinaciones de precio del oro y de ley del mineral sobre el mismo plan, después de impuestos.")}</SourceTag>)}</p>
      <Link className="cta" href="/economia">{t("Probar con otros supuestos")}</Link>
      <Method of="van" />
      <Method of="riesgo" />
    </>
  );
}

/** Recorrido del yacimiento en cinco etapas: una pregunta, una vista y las cifras que la responden. */
export default function Journey({ data }: { data: JourneyData }) {
  const t = useT();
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
      <p className="sr" aria-live="polite">{t("Paso {0} de {1}: {2}", step + 1, STEPS.length, t(STEPS[step]!))}</p>
      <section className="panel" ref={panel}><Panel step={step} data={data} /></section>
      <nav className="steps" aria-label={t("Etapas del recorrido")}>
        <ol>{STEPS.map((name, i) => (
          <li key={i}><button type="button" aria-current={i === step ? "step" : undefined} className={i < step ? "done" : ""} onClick={() => go(i)}><span>{i + 1}</span>{t(name)}</button></li>
        ))}</ol>
        <button type="button" className="next" onClick={() => go(step === LAST ? 0 : step + 1)}>{step === LAST ? t("Volver al inicio") : t("Seguir con {0}", t(STEPS[step + 1]!).toLowerCase())}</button>
      </nav>
    </main>
  );
}
