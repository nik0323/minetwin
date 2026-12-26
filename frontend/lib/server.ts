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

/** Metros este y norte desde la esquina de la superficie: los sondajes son sintéticos y su grilla no es de ningún lugar. */
function corner(scene: SceneInfo): [number, number, number] {
  const from = (k: 0 | 1) => Math.floor((scene.origin[k] + scene.bounds[k][0]) / 100) * 100;
  return [from(0), from(1), 0];
}
const shift = (at: [number, number, number], by: [number, number, number]): [number, number, number] => [at[0] - by[0], at[1] - by[1], at[2] - by[2]];
const localScene = (scene: SceneInfo): SceneInfo => ({ ...scene, origin: shift(scene.origin, corner(scene)) });

/** `sgs_as`: el mismo plan sin vender el mineral con mucho arsénico. */
const distribution = (scenario: "sgs" | "sgs_as" = "sgs") => read<Distribution>(`/economics/npv-distribution?scenario=${scenario}`);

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
    const given = (key: string) => info.assumptions.find((a) => a.key === key) ?? null;
    return { scene: localScene(scene), risk, slope: given("economics.pit.slope_deg"), rate: given("mine_plan.finance.discount_rate") };
  });

export const variography = (): Promise<VariographyData | null> =>
  attempt("variografía", async () => {
    const [scene, found] = await Promise.all([read<SceneInfo>("/scene"), read<Limits & { items: Vario[] }>("/variography")]);
    const zero = corner(scene);
    return { ...found, scene: localScene(scene), items: found.items.map((v) => ({ ...v, center: shift(v.center, zero) })) };
  });

export const economics = (): Promise<{ info: Assumptions; risk: Distribution; unsold: number } | null> =>
  attempt("datos económicos", async () => {
    const [info, risk, unsold] = await Promise.all([read<Assumptions>("/economics/assumptions"), distribution(), distribution("sgs_as")]);
    return { info, risk, unsold: unsold.npv_usd };
  });
