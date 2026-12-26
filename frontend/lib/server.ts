import "server-only";
import type { JourneyData, SceneInfo } from "./scene.ts";
import type { Assumptions, Distribution } from "./types.ts";
import type { Limits, Vario, VariographyData } from "./variogram.ts";

/** Dirección de la API de datos. Se lee en cada petición, no al compilar. */
export const apiUrl = (): string => (process.env.API_URL ?? "http://127.0.0.1:8080").replace(/\/$/, "");

async function read<T>(path: string): Promise<T> {
  const answer = await fetch(`${apiUrl()}${path}`, { cache: "no-store", signal: AbortSignal.timeout(10_000) });
  if (!answer.ok) throw new Error(`${path}: ${answer.status}`);
  return (await answer.json()) as T;
}

const distribution = () => read<Distribution>("/economics/npv-distribution?scenario=sgs");

/** Lo que necesita una página, o `null` si la API no responde o le faltan datos. */
async function attempt<T>(what: string, load: () => Promise<T>): Promise<T | null> {
  try {
    return await load();
  } catch (error) {
    console.error(`sin ${what}:`, error instanceof Error ? error.message : error);
    return null;
  }
}

export const journey = (): Promise<JourneyData | null> =>
  attempt("escena", async () => {
    const [scene, risk, info] = await Promise.all([read<SceneInfo>("/scene"), distribution(), read<Assumptions>("/economics/assumptions")]);
    return { scene, risk, slope: info.assumptions.find((a) => a.key === "economics.pit.slope_deg") ?? null };
  });

export const variography = (): Promise<VariographyData | null> =>
  attempt("variografía", async () => {
    const [scene, found] = await Promise.all([read<SceneInfo>("/scene"), read<Limits & { items: Vario[] }>("/variography")]);
    return { ...found, scene };
  });

export const economics = (): Promise<{ info: Assumptions; risk: Distribution } | null> =>
  attempt("datos económicos", async () => {
    const [info, risk] = await Promise.all([read<Assumptions>("/economics/assumptions"), distribution()]);
    return { info, risk };
  });
