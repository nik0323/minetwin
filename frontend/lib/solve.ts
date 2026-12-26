import type { CaseResult, Params, Run } from "./types.ts";

const done = new Map<string, CaseResult>();
const wait = (ms: number, signal: AbortSignal): Promise<void> =>
  new Promise((resolve, reject) => {
    const stop = () => { clearTimeout(timer); reject(signal.reason); };
    const timer = setTimeout(() => { signal.removeEventListener("abort", stop); resolve(); }, ms);
    signal.addEventListener("abort", stop, { once: true });
  });

async function ask(path: string, init: RequestInit): Promise<{ status: number; body: Run & { detail?: string } }> {
  const answer = await fetch(path, init).catch((error) => {
    // El navegador describe estas fallas en inglés.
    throw error instanceof TypeError ? new Error("se cortó la conexión") : error;
  });
  return { status: answer.status, body: await answer.json() };
}

/** Pide un caso a la API y espera su resultado. Los ya vistos salen de memoria. */
export async function solve(changes: Partial<Params>, signal: AbortSignal): Promise<CaseResult> {
  const key = JSON.stringify(Object.entries(changes).sort());
  const known = done.get(key);
  if (known) return known;
  const body = JSON.stringify(changes), limit = Date.now() + 30_000;
  let run = await ask("/api/economics/run", { method: "POST", body, headers: { "content-type": "application/json" }, signal });
  while (run.status === 429 && Date.now() < limit) {
    await wait(700, signal);
    run = await ask("/api/economics/run", { method: "POST", body, headers: { "content-type": "application/json" }, signal });
  }
  for (let pause = 60; run.status < 400 && (run.body.status === "queued" || run.body.status === "running"); pause = Math.min(pause * 1.4, 600)) {
    if (Date.now() > limit) throw new Error("el cálculo está tardando demasiado");
    await wait(pause, signal);
    run = await ask(`/api/economics/runs/${run.body.id}`, { signal });
  }
  if (run.status >= 400) throw new Error(run.body.detail ?? "respuesta inesperada");
  if (run.body.result === null) throw new Error(run.body.error ?? "respuesta inesperada");
  done.set(key, run.body.result);
  return run.body.result;
}
