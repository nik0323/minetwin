import "server-only";
import type { Assumptions, Distribution } from "./types.ts";

/** Dirección de la API de datos. Se lee en cada petición, no al compilar. */
export const apiUrl = (): string => (process.env.API_URL ?? "http://127.0.0.1:8080").replace(/\/$/, "");

async function read<T>(path: string): Promise<T> {
  const answer = await fetch(`${apiUrl()}${path}`, { cache: "no-store", signal: AbortSignal.timeout(10_000) });
  if (!answer.ok) throw new Error(`${path}: ${answer.status}`);
  return (await answer.json()) as T;
}

export async function economics(): Promise<{ info: Assumptions; risk: Distribution } | null> {
  try {
    const [info, risk] = await Promise.all([
      read<Assumptions>("/economics/assumptions"),
      read<Distribution>("/economics/npv-distribution?scenario=sgs"),
    ]);
    return { info, risk };
  } catch (error) {
    console.error("sin datos económicos:", error instanceof Error ? error.message : error);
    return null;
  }
}
