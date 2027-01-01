"use client";
import { useState } from "react";
import { num, signed } from "@/lib/format";
import type { GrindingData } from "@/lib/grinding";
import { useT } from "@/lib/lang";
import Lines, { type Series } from "./Lines";

/** La misma planta leída de dos maneras: todas las horas juntas, y cada hora contra las de su semana. */
export default function GrindingTrap({ data }: { data: GrindingData }) {
  const t = useT(), [within, set] = useState(false);
  const { raw, main } = data.bins, found = (reading: string) => data.effects.find((e) => e.reading === reading)!, percent = num(data.finer * 100);
  const all = [...raw, ...main].map((b) => b.recovery), line = (name: string, tone: Series["tone"], bins: typeof raw): Series => ({ name, tone, dots: bins.map((b, at) => ({ at, y: b.recovery })) });
  const series = [line(t("Todo junto"), within ? "base" : "other", raw), ...(within ? [line(t("Misma semana"), "main", main)] : [])];
  const shown = found(within ? "main" : "raw"), values = [signed(shown.effect, 2), signed(shown.low, 2), signed(shown.high, 2)] as const;
  return (
    <>
      <p className="intro">{t("Las horas se reparten en cinco grupos, de la molienda más fina a la más gruesa. Cada punto es la recuperación típica de un grupo.")}</p>
      <div className="presets" role="group" aria-label={t("Qué horas se comparan")}>
        {[t("Todas las horas juntas"), t("Comparar dentro de la misma semana")].map((name, i) => <button key={name} type="button" aria-pressed={within === (i === 1)} onClick={() => set(i === 1)}>{name}</button>)}
      </div>
      <Lines series={series} labels={[t("Fina"), "2", "3", "4", t("Gruesa")]} axis={t("Tamaño de la molienda")} low={Math.floor(Math.min(...all)) - 2} digits={1} height={300} label={t("Recuperación según el tamaño de la molienda")} hint={t("Recuperación (%). El eje no parte en cero.")} />
      <p aria-live="polite">{within
        ? t("Comparada con su propia semana, y con igual ley, tonelaje y sólidos, la conclusión es otra: moler {0} % más fino cambia la recuperación en {1} puntos (entre {2} y {3}). Es poco, y está al límite de lo que se puede distinguir.", percent, ...values)
        : t("Así, moler {0} % más fino parece cambiar la recuperación en {1} puntos (entre {2} y {3}). Pero entre 2016 y 2018 la planta pasó a moler más grueso y, a la vez, a recuperar más. Al mezclar las épocas, esa mejora se le atribuye al tamaño.", percent, ...values)}</p>
    </>
  );
}
