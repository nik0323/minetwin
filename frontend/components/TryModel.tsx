"use client";
import { useEffect, useState } from "react";
import { num } from "@/lib/format";
import { fromSlider, short, toSlider, type Prediction, type Served } from "@/lib/lab";
import { DOMAINS } from "@/lib/scene";

const NAMES: Record<string, string> = { ag_ppm: "Plata", as_ppm: "Arsénico", cu_ppm: "Cobre", zn_ppm: "Zinc" };
const rockName = (code: string) => DOMAINS[code]?.name ?? (code === "CL" ? "Clásticos" : code);
/** Ancho (%) de una ley en la barra, de 0.005 a 50 g/t en escala logarítmica. */
const place = (gpt: number) => Math.min(100, Math.max(0, toSlider(gpt, 0.005, 50)));

/** Muestra inventada por la persona: el modelo que sirve la API responde al mover cada elemento. */
export default function TryModel({ served }: { served: Served }) {
  const start = served.domains.find((d) => d.domain === "BX") ?? served.domains[0]!;
  const [code, setCode] = useState(start.domain), rock = served.domains.find((d) => d.domain === code) ?? start;
  const typical = (d: typeof rock) => Object.fromEntries(d.elements.map((e) => [e.element, e.typical_ppm]));
  const [values, setValues] = useState<Record<string, number>>(() => typical(start)), [found, setFound] = useState<Prediction | null>(null), [error, setError] = useState<string | null>(null);
  const body = JSON.stringify({ samples: [{ domain: rock.domain, rock_type: rock.rock_types[0], ...values }] });
  useEffect(() => {
    const stop = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const answer = await fetch("/api/ml/predict/au", { method: "POST", body, headers: { "content-type": "application/json" }, signal: stop.signal });
        const got = (await answer.json()) as { predictions?: Prediction[]; detail?: string };
        if (!answer.ok || !got.predictions?.[0]) throw new Error(got.detail ?? "respuesta inesperada");
        setFound(got.predictions[0]); setError(null);
      } catch (e) { if (!stop.signal.aborted) setError(e instanceof TypeError ? "se cortó la conexión" : e instanceof Error ? e.message : "no se pudo predecir"); }
    }, 150);
    return () => { clearTimeout(timer); stop.abort(); };
  }, [body]);
  return (
    <div className="try">
      <div className="try-form">
        <label className="choose">Tipo de roca <select value={rock.domain} onChange={(e) => { const next = served.domains.find((d) => d.domain === e.target.value)!; setCode(next.domain); setValues(typical(next)); }}>{served.domains.map((d) => <option key={d.domain} value={d.domain}>{rockName(d.domain)}</option>)}</select></label>
        {rock.elements.map((e) => {
          const value = values[e.element] ?? e.typical_ppm, id = `el-${e.element}`;
          return (
            <div key={e.element} className="try-row">
              <label htmlFor={id}>{NAMES[e.element] ?? e.element}</label><output htmlFor={id}>{short(value)} ppm</output>
              <input id={id} type="range" min={0} max={100} step={1} value={toSlider(value, e.min_ppm, e.max_ppm)} aria-valuetext={`${short(value)} partes por millón`}
                onChange={(ev) => setValues((old) => ({ ...old, [e.element]: fromSlider(Number(ev.target.value), e.min_ppm, e.max_ppm) }))} />
            </div>
          );
        })}
        <button type="button" className="link" onClick={() => setValues(typical(rock))}>Volver a los valores típicos</button>
      </div>
      <div className="try-answer" aria-live="polite">
        {error && <p className="error">No se pudo predecir: {error}.</p>}
        {found && <>
          <p>El modelo espera <strong>{short(found.au_gpt)}</strong> gramos de oro por tonelada</p>
          <div className="gauge" aria-hidden><i style={{ left: `${place(found.p10_gpt)}%`, width: `${place(found.p90_gpt) - place(found.p10_gpt)}%` }} /><b style={{ left: `${place(found.au_gpt)}%` }} /></div>
          <ol aria-hidden>{[0.01, 0.1, 1, 10].map((g) => <li key={g} style={{ left: `${place(g)}%` }}>{g}</li>)}</ol>
          <p className="gauge-note">Con 80 % de confianza, entre {short(found.p10_gpt)} y {short(found.p90_gpt)} g/t. {Math.abs(found.domain_bias) >= 0.1 && `En esta roca suele ${found.domain_bias > 0 ? "sobrestimar" : "subestimar"} cerca de ${num(Math.abs(found.domain_bias) * 100)} %.`}</p>
          {found.warnings.map((w) => <p key={w} className="caution">{w[0]!.toUpperCase() + w.slice(1)}.</p>)}
        </>}
      </div>
    </div>
  );
}
