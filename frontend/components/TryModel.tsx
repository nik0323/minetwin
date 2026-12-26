"use client";
import { useEffect, useState } from "react";
import { num } from "@/lib/format";
import { fromSlider, short, toSlider, type Prediction, type Served } from "@/lib/lab";
import { DOMAINS } from "@/lib/scene";
import { useT } from "@/lib/lang";
import { msg, type Msg } from "@/lib/i18n";

const NAMES: Record<string, Msg> = { ag_ppm: msg("Plata"), as_ppm: msg("Arsénico"), cu_ppm: msg("Cobre"), zn_ppm: msg("Zinc") };
const rockName = (code: string) => DOMAINS[code]?.name ?? (code === "CL" ? msg("Clásticos") : code);
/** Ancho (%) de una ley en la barra, de 0.005 a 50 g/t en escala logarítmica. */
const place = (gpt: number) => Math.min(100, Math.max(0, toSlider(gpt, 0.005, 50)));

/** Muestra inventada por la persona: el modelo que sirve la API responde al mover cada elemento. */
export default function TryModel({ served }: { served: Served }) {
  const t = useT();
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
        if (!answer.ok || !got.predictions?.[0]) throw new Error(got.detail ?? t("respuesta inesperada"));
        setFound(got.predictions[0]); setError(null);
      } catch (e) { if (!stop.signal.aborted) setError(e instanceof TypeError ? t("se cortó la conexión") : e instanceof Error ? e.message : t("no se pudo predecir")); }
    }, 150);
    return () => { clearTimeout(timer); stop.abort(); };
  }, [body]);
  return (
    <div className="try">
      <div className="try-form">
        <label className="choose">{t.rich("Tipo de roca {0}", <select value={rock.domain} onChange={(e) => { const next = served.domains.find((d) => d.domain === e.target.value)!; setCode(next.domain); setValues(typical(next)); }}>{served.domains.map((d) => <option key={d.domain} value={d.domain}>{t(rockName(d.domain))}</option>)}</select>)}</label>
        {rock.elements.map((e) => {
          const value = values[e.element] ?? e.typical_ppm, id = `el-${e.element}`;
          return (
            <div key={e.element} className="try-row">
              <label htmlFor={id}>{t(NAMES[e.element] ?? e.element)}</label><output htmlFor={id}>{t("{0} ppm", short(value))}</output>
              <input id={id} type="range" min={0} max={100} step={1} value={toSlider(value, e.min_ppm, e.max_ppm)} aria-valuetext={t("{0} partes por millón", short(value))}
                onChange={(ev) => setValues((old) => ({ ...old, [e.element]: fromSlider(Number(ev.target.value), e.min_ppm, e.max_ppm) }))} />
            </div>
          );
        })}
        <button type="button" className="link" onClick={() => setValues(typical(rock))}>{t("Volver a los valores típicos")}</button>
      </div>
      <div className="try-answer" aria-live="polite">
        {error && <p className="error">{t("No se pudo predecir: {0}.", t(error))}</p>}
        {found && <>
          <p>{t.rich("El modelo espera {0} gramos de oro por tonelada", <strong>{short(found.au_gpt)}</strong>)}</p>
          <div className="gauge" aria-hidden><i style={{ left: `${place(found.p10_gpt)}%`, width: `${place(found.p90_gpt) - place(found.p10_gpt)}%` }} /><b style={{ left: `${place(found.au_gpt)}%` }} /></div>
          <ol aria-hidden>{[0.01, 0.1, 1, 10].map((g) => <li key={g} style={{ left: `${place(g)}%` }}>{g}</li>)}</ol>
          <p className="gauge-note">{t("Con 80 % de confianza, entre {0} y {1} g/t. {2}", short(found.p10_gpt), short(found.p90_gpt), Math.abs(found.domain_bias) >= 0.1 && t(found.domain_bias > 0 ? msg("En esta roca suele sobrestimar cerca de {0} %.") : msg("En esta roca suele subestimar cerca de {0} %."), num(Math.abs(found.domain_bias) * 100)))}</p>
          {found.warnings.map((w) => <p key={w} className="caution">{w[0]!.toUpperCase() + w.slice(1)}.</p>)}
        </>}
      </div>
    </div>
  );
}
