"use client";
import { useRef, useState } from "react";
import { num } from "@/lib/format";
import type { Run } from "@/lib/types";

interface Line { at: number; who: string; text: string }

/** Pide un caso de verdad y muestra cada mensaje con su tiempo: es el mismo camino que usa el simulador. */
export default function Live() {
  const [lines, setLines] = useState<Line[]>([]), [answer, setAnswer] = useState<string | null>(null), [busy, setBusy] = useState(false), price = useRef(2900);
  const ask = async () => {
    setBusy(true); setAnswer(null);
    // Otro precio cada vez: un caso repetido saldría de la base, sin calcular.
    price.current += 10 + Math.floor(Math.random() * 20);
    const start = performance.now(), log: Line[] = [], say = (who: string, text: string) => { log.push({ at: performance.now() - start, who, text }); setLines([...log]); };
    try {
      const body = JSON.stringify({ price_usd_oz: price.current });
      say("Navegador", `POST /api/economics/run ${body}`);
      let run = (await (await fetch("/api/economics/run", { method: "POST", body, headers: { "content-type": "application/json" } })).json()) as Run & { detail?: string };
      if (!run.id) throw new Error(run.detail ?? "respuesta inesperada");
      say("FastAPI", `202, caso ${run.id.slice(0, 8)} en estado "${run.status}"`);
      let polls = 0;
      while (run.status === "queued" || run.status === "running") {
        await new Promise((r) => setTimeout(r, 60)); polls++;
        run = (await (await fetch(`/api/economics/runs/${run.id}`)).json()) as Run;
        if (polls > 200) throw new Error("el cálculo está tardando demasiado");
      }
      if (run.status !== "done" || !run.result) throw new Error(run.error ?? "el caso falló");
      say("Cálculo", `terminó; se consultó ${polls} ${polls === 1 ? "vez" : "veces"}`);
      if (run.result.feasible) {
        const { years, ...rest } = run.result;
        say("Resultado", `VAN de ${num(rest.npv_usd / 1e6)} millones USD con el oro a ${num(price.current)} USD/oz`);
        setAnswer(JSON.stringify({ ...rest, years: `[${years.length} años]` }, (_, v) => (typeof v === "number" ? Number(v.toPrecision(6)) : v), 2));
      } else say("Resultado", "ningún bloque paga la planta con ese precio");
    } catch (error) { say("Error", error instanceof Error ? error.message : "no se pudo calcular"); }
    setBusy(false);
  };
  return (
    <div className="live">
      <button type="button" className="go go-dark" onClick={ask} disabled={busy}>{busy ? "Calculando…" : lines.length ? "Pedir otro caso" : "Pedir un caso de verdad"}</button>
      {lines.length > 0 && <ol aria-live="polite">{lines.map((l, i) => <li key={i}><time>{num(l.at)} ms</time><b>{l.who}</b><span>{l.text}</span></li>)}</ol>}
      {answer && <details><summary>Ver la respuesta completa</summary><pre>{answer}</pre></details>}
    </div>
  );
}
