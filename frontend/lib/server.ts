import "server-only";
import type { GrindingData } from "./grinding.ts";
import type { MlData, PlantData, Served } from "./lab.ts";
import type { JourneyData, SceneInfo } from "./scene.ts";
import type { EstimateData, MineData, PricesData, ResourcesData, RocksData, ValidationData } from "./pages.ts";
import type { Assumptions, Distribution } from "./types.ts";
import type { Limits, Vario, VariographyData } from "./variogram.ts";

/** Dirección de la API de datos. Se lee en cada petición, no al compilar. */
export const apiUrl = (): string => (process.env.API_URL ?? "http://127.0.0.1:8080").replace(/\/$/, "");

/** Espera máxima de una respuesta (ms). Publicada, la API se duerme sin visitas y un arranque en frío toma unos 20 s. */
export const WAKING_MS = 45_000;
/** Una conexión nueva por solicitud: si las dos máquinas se durmieron, una guardada ya no lleva a nadie y la página esperaría en vano. */
export const FRESH = { connection: "close" };

async function read<T>(path: string): Promise<T> {
  const answer = await fetch(`${apiUrl()}${path}`, { cache: "no-store", headers: FRESH, signal: AbortSignal.timeout(WAKING_MS) });
  if (!answer.ok) throw new Error(`${path}: ${answer.status}`);
  return (await answer.json()) as T;
}

/** Metros este y norte desde la esquina de la superficie: la grilla de la base es local y no se ubica en un mapa. */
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

export const machineLearning = (): Promise<{ data: MlData; served: Served | null } | null> =>
  attempt("machine learning", async () => {
    // Sin modelo publicado la página sigue: solo falta la parte para probarlo.
    const [data, models] = await Promise.all([read<MlData>("/ml/results"), attempt("modelo", () => read<{ serving: Served | null }>("/ml/models"))]);
    return { data, served: models?.serving ?? null };
  });

export const rocks = (): Promise<RocksData | null> => attempt("rocas", () => read<RocksData>("/pages/rocks"));
export const resources = (): Promise<ResourcesData | null> => attempt("recursos", () => read<ResourcesData>("/pages/resources"));
export const mine = (): Promise<(MineData & { scene: SceneInfo }) | null> =>
  attempt("mina", async () => {
    const [found, scene] = await Promise.all([read<MineData>("/pages/mine"), read<SceneInfo>("/scene")]);
    return { ...found, scene: localScene(scene) };
  });
export const prices = (): Promise<PricesData | null> => attempt("precios", () => read<PricesData>("/pages/prices"));

export const estimate = (): Promise<EstimateData | null> =>
  attempt("estimación", async () => {
    const [scene, found] = await Promise.all([read<SceneInfo>("/scene"), read<ValidationData>("/pages/validation")]), [east, north] = corner(scene), zero = { x: east, y: north, z: 0 };
    return { ...found, scene: localScene(scene), swaths: found.swaths.map((s) => ({ ...s, band_center: s.band_center - zero[s.axis] })) };
  });

export const plant = (): Promise<PlantData | null> => attempt("planta", () => read<PlantData>("/plant/results"));
export const grinding = (): Promise<GrindingData | null> => attempt("molienda", () => read<GrindingData>("/grinding/results"));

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
