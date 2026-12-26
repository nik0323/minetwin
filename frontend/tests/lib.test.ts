import assert from "node:assert/strict";
import { test } from "node:test";
import { baseParams, changes, crossing, fromQuery, presets, toQuery } from "../lib/cases.ts";
import { findings } from "../lib/findings.ts";
import { amount, listed, month, num, range, signed, withUnit } from "../lib/format.ts";
import { preferred, translator } from "../lib/i18n.ts";
import { coordinates, frameBox, gradeColor, groupBins } from "../lib/scene.ts";
import { contour, gamma, lost, penalty, ranges, reach, totalSill, towards, type Vario } from "../lib/variogram.ts";
import { fromSlider, runs, short, toSlider, type HoleRow } from "../lib/lab.ts";
import { biased, lastYears, onPlane, planes, unreliable } from "../lib/pages.ts";
import { extend, FAR } from "../lib/terrain.ts";
import type { Lever, Plan, Year } from "../lib/types.ts";

const es = translator("es", {});
const lever = (name: Lever["name"], value: number, min: number, max: number, step: number): Lever => ({ name, value, min, max, step, label: name, unit: "count", help: "", assumption: "" });
const LEVERS = [
  lever("price_usd_oz", 2750, 1500, 5000, 10), lever("metal_factor", 1, 0.7, 1.15, 0.01), lever("cost_factor", 1, 0.7, 1.5, 0.01),
  lever("capex_factor", 1, 0.6, 1.6, 0.01), lever("discount_rate", 0.05, 0, 0.15, 0.005), lever("plant_mt_y", 5, 2, 12, 0.5),
];
const PLAN: Plan = {
  feasible: true, npv_usd: 287e6, npv_pretax_usd: 4e8, taxes_usd: 1e8, irr: 0.09, payback_years: 5, operating_years: 10,
  present_value: { sales_usd: 0, costs_usd: 0, capex_usd: 0, private_royalty_usd: 0, taxes_usd: 0 },
  revenue_factor: 0.75, largest_pit: false, phases: 3, ore_t: 1, total_t: 1, years: [],
};
const context = { params: baseParams(LEVERS), breakeven: 2480, lastPrice: 3821, lossShare: null, unsold: null };
const titles = (plan: Plan, more = {}) => findings(es, plan, { ...context, ...more }).map((f) => f.title);

test("los números llevan espacio en los miles, punto decimal y signo menos", () => {
  assert.equal(num(1234567.891, 1), "1\u00a0234\u00a0567.9");
  assert.equal(num(-1500), "−1\u00a0500");
  assert.equal(num(-0.2), "0");
  assert.equal(signed(0.2), "0");
  assert.equal(signed(12), "+12");
});

test("cada unidad se escribe completa", () => {
  assert.equal(withUnit(es, 0.0021, "usd_t"), "0.0021\u00a0USD/t");
  assert.equal(withUnit(es, 2.75, "usd_t"), "2.75\u00a0USD/t");
  assert.equal(withUnit(es, 0.015, "percent"), "1.5\u00a0%");
  assert.equal(withUnit(es, 0.07, "percent"), "7\u00a0%");
  assert.equal(withUnit(es, 1, "change"), "sin cambio");
  assert.equal(withUnit(es, 0.9, "change"), "−10\u00a0%");
  assert.equal(withUnit(es, 842e6, "musd"), "842\u00a0millones USD");
});

test("los montos chicos no se escriben como cero", () => {
  assert.equal(amount(es, -3e5), "menos de un millón de dólares");
  assert.equal(amount(es, -1e6), "1 millón de dólares");
  assert.equal(amount(es, 2.87e8), "287 millones de dólares");
  assert.equal(month(es, "2026-11"), "noviembre de 2026");
});

test("un rango lleva la unidad una vez", () => {
  assert.equal(range(es, 2475, 3025, "usd_oz"), "2\u00a0475 a 3\u00a0025\u00a0USD/oz");
  assert.equal(range(es, 0.045, 0.055, "percent"), "4.5 a 5.5\u00a0%");
  assert.equal(range(es, 0.9, 1.1, "change"), "−10 a +10\u00a0%");
  assert.equal(range(es, 1000, 2000, "count"), "1\u00a0000 a 2\u00a0000");
});

test("un caso va y vuelve por la dirección", () => {
  const params = { ...baseParams(LEVERS), price_usd_oz: 3820, cost_factor: 1.2 };
  assert.deepEqual(fromQuery(toQuery(params, LEVERS), LEVERS), params);
  assert.equal(toQuery(baseParams(LEVERS), LEVERS), "");
  assert.deepEqual(changes(params, LEVERS), { price_usd_oz: 3820, cost_factor: 1.2 });
});

test("una dirección con valores raros no rompe el caso", () => {
  const found = fromQuery("?price_usd_oz=99999&cost_factor=abc&otra=1&plant_mt_y=", LEVERS);
  assert.deepEqual(found, { ...baseParams(LEVERS), price_usd_oz: 5000 });
});

test("los casos armados quedan dentro de los límites", () => {
  for (const preset of presets(es, LEVERS, 9000)) {
    for (const l of LEVERS) {
      const v = preset.set[l.name] ?? l.value;
      assert.ok(v >= l.min && v <= l.max, `${preset.label}: ${l.name}`);
    }
  }
  assert.equal(presets(es, LEVERS, null).some((p) => p.label.includes("Último")), false);
});

test("el precio de equilibrio está donde el resultado cruza cero", () => {
  assert.equal(crossing([{ price: 2000, npv: -100 }, { price: 3000, npv: 100 }]), 2500);
  assert.equal(crossing([{ price: 2000, npv: 10 }, { price: 3000, npv: 100 }]), null);
  assert.equal(crossing([]), null);
});

test("los hallazgos siguen al resultado", () => {
  assert.deepEqual(titles(PLAN), ["La ganancia es estrecha", "Depende mucho del precio del oro"]);
  assert.ok(titles({ ...PLAN, irr: 0.3 }, { breakeven: 1800 }).includes("Aguanta una baja del oro"));
  const cash = (usd: number) => [{ cash_usd: usd } as Year];
  assert.equal(titles({ ...PLAN, npv_usd: -1e8, years: cash(-1) })[0], "El proyecto pierde");
  // Con TIR positiva lo vendido sí paga lo gastado: lo que falta es el rendimiento exigido.
  assert.equal(titles({ ...PLAN, npv_usd: -1e8, years: cash(1) })[0], "Rinde menos de lo que se le pide");
  assert.ok(titles({ ...PLAN, payback_years: null }).includes("No recupera la inversión"));
  assert.ok(titles({ ...PLAN, largest_pit: true, operating_years: 4 }).includes("La mina dura poco"));
  assert.ok(titles(PLAN, { lastPrice: 2000 }).includes("El precio es optimista"));
  assert.ok(titles(PLAN, { breakeven: 3000 }).includes("Necesita un oro más caro"));
  assert.ok(titles(PLAN, { unsold: -3e8 }).includes("Depende de vender mineral con arsénico"));
  assert.deepEqual(findings(es, { feasible: false }, context).map((f) => f.level), ["problema"]);
});

test("lo grave va primero", () => {
  const levels = findings(es, { ...PLAN, npv_usd: -1, payback_years: null, largest_pit: true }, context).map((f) => f.level);
  assert.deepEqual(levels, [...levels].sort((a, b) => ["problema", "atencion", "bien"].indexOf(a) - ["problema", "atencion", "bien"].indexOf(b)));
});

test("las coordenadas del marco son redondas en el terreno", () => {
  assert.deepEqual(coordinates([-1103.8, 1116.2], 6713500, 500), [-1000, -500, 0, 500, 1000]);
  assert.deepEqual(coordinates([-10, 10], 2130, 500), []);
});

test("el color de la ley no se sale de la escala", () => {
  assert.deepEqual(gradeColor(-1), gradeColor(0.1));
  assert.deepEqual(gradeColor(500), gradeColor(10));
  assert.ok(gradeColor(2)[0] > gradeColor(0.5)[0]);
});

test("al juntar tramos no se pierde ningún caso", () => {
  const bins = [0, 1, 2, 3].map((i) => ({ risk: "total", low_usd: i, high_usd: i + 1, share: 0.25 }));
  const found = groupBins([...bins, { risk: "price", low_usd: 0, high_usd: 9, share: 1 }], 3);
  assert.deepEqual(found, [{ low: 0, high: 3, share: 0.75, density: 0.25 }, { low: 3, high: 4, share: 0.25, density: 0.25 }]);
});

test("la caja cabe entera en la vista, también si es angosta", () => {
  const box: [[number, number], [number, number], [number, number]] = [[-100, 100], [-100, 100], [-50, 50]];
  // De frente, 90° de apertura: media altura de 50 en la cara más cercana, que está 100 m antes del centro.
  assert.deepEqual(frameBox([0, -1, 0], box, 90, 2, 1), { to: [0, 0, 0], distance: 150 });
  assert.equal(frameBox([0, -1, 0], box, 90, 0.5, 1).distance, 300);
});

test("el encuadre deja el mismo margen a ambos lados", () => {
  const box: [[number, number], [number, number], [number, number]] = [[0, 400], [-300, 900], [-50, 50]];
  const from: [number, number, number] = [1, -2, 1], tan = Math.tan((32 * Math.PI) / 360), { to, distance } = frameBox(from, box, 32, 1.2, 0.8);
  const n = Math.hypot(...from), eye = to.map((v, k) => v + (from[k]! / n) * distance), ahead = from.map((v) => -v / n);
  const flat = Math.hypot(ahead[0]!, ahead[1]!), right = [ahead[1]! / flat, -ahead[0]! / flat, 0];
  const across = box[0].flatMap((x) => box[1].flatMap((y) => box[2].map((z) => {
    const q = [x - eye[0]!, y - eye[1]!, z - eye[2]!], along = (a: number[]) => q.reduce((s, v, k) => s + v * a[k]!, 0);
    return along(right) / along(ahead) / (tan * 1.2);
  })));
  assert.ok(Math.max(...across.map(Math.abs)) <= 0.8 + 1e-9);
  assert.ok(Math.abs(Math.max(...across) + Math.min(...across)) < 0.02);
});

const VARIO: Vario = {
  domain: "BX", n: 10, variance: 1, azimuth_deg: 90, nugget: 0.2, center: [0, 0, 0], min_pairs: 30, directions: {}, vertical: [],
  structures: [{ sill: 0.8, range_major_m: 200, range_minor_m: 100, range_vertical_m: 50 }], scores: { 0: 0.605, 90: 0.5 },
  grade: { nugget: 0.4, structures: [{ sill: 0.6, range_major_m: 200, range_minor_m: 100, range_vertical_m: 50 }] }, maps: { horizontal: [], mayor: [], menor: [] },
};

test("el modelo parte en cero, salta a la pepita y llega a la meseta en su alcance", () => {
  assert.equal(gamma(VARIO, 0, 0, 0), 0);
  assert.ok(gamma(VARIO, 0.001, 0, 0) >= 0.2);
  assert.ok(Math.abs(gamma(VARIO, 0, 100, 0) - totalSill(VARIO)) < 1e-12);
  assert.ok(Math.abs(gamma(VARIO, 0, 50, 0) - gamma(VARIO, 100, 0, 0)) < 1e-12);
  assert.deepEqual(ranges(VARIO), { major: 200, minor: 100, vertical: 50 });
});

test("el contorno sigue al eje mayor y a los planos", () => {
  // Azimut 90°: el eje mayor apunta al este (x) y el menor al norte (y).
  const flat = contour(VARIO, "horizontal", 90), east = flat[45]![0], north = flat[0]![1];
  assert.ok(Math.abs(east / north - 2) < 1e-6);
  const turned = contour(VARIO, "horizontal", 0);
  assert.ok(Math.abs(turned[0]![1] / turned[45]![0] - 2) < 1e-6);
  const side = contour(VARIO, "mayor", 0), narrow = contour(VARIO, "menor", 0);
  assert.ok(Math.abs(side[45]![0] / side[0]![1] - 4) < 1e-6);
  assert.ok(Math.abs(narrow[45]![0] / narrow[0]![1] - 2) < 1e-6);
});

test("lo perdido va de la pepita al total", () => {
  assert.ok(lost(VARIO, 0.001) >= 0.4 && lost(VARIO, 0.001) < 0.41);
  assert.equal(lost(VARIO, 200), 1);
});

test("la dirección elegida no tiene castigo", () => {
  assert.equal(penalty(VARIO, 90), 0);
  assert.ok(Math.abs(penalty(VARIO, 0) - 0.1) < 1e-12);
});

test("el modelo elegido se puede mirar en cualquier dirección", () => {
  assert.ok(Math.abs(towards(VARIO, 50, 90) - gamma(VARIO, 50, 0, 0)) < 1e-12);
  assert.ok(Math.abs(towards(VARIO, 50, 0) - gamma(VARIO, 0, 50, 0)) < 1e-12);
});

test("un alcance en el tope del ajuste no se da como resultado", () => {
  const limits = { covered_m: 200, cell_m: 20, range_limit_m: 300 };
  assert.equal(reach(es, 300, limits), "más de 200 m");
  assert.equal(reach(es, 242.4, limits), "242 m");
});

test("el control logarítmico va y vuelve, también desde cero", () => {
  for (const [value, min, max] of [[5, 0.5, 200], [250, 2, 5600]] as const) assert.ok(Math.abs(fromSlider(toSlider(value, min, max), min, max) - value) < 1e-9);
  assert.equal(toSlider(0, 0, 100), 0);
  assert.ok(Math.abs(fromSlider(100, 0, 100) - 100) < 1e-9);
});

test("un sondaje se corta donde faltan muestras", () => {
  const row = (from: number, to: number): HoleRow => [from, to, 1, 0.5, 1, 2];
  assert.deepEqual(runs([row(0, 2), row(2, 4), row(10, 12)]).map((r) => r.length), [2, 1]);
});

test("una ley baja no se lee como cero", () => {
  assert.equal(short(0.0234), "0.023");
  assert.equal(short(1234), "1\u00a0230");
});

test("los planos del modelo se encuentran una vez y en orden", () => {
  const row = (x: number, z: number) => [x, 0, z, 0, 1, 0, 0, 0, 0, 1], model = new Float32Array([...row(20, 5), ...row(-20, 5), ...row(20, 25)]);
  assert.deepEqual(planes(model, "x"), [-20, 20]);
  assert.deepEqual(onPlane(model, "x", 20), [0, 20]);
  assert.deepEqual(onPlane(model, "z", 5), [0, 10]);
});

test("el período corta los últimos años", () => {
  const months = Array.from({ length: 36 }, (_, i): [string, number] => [`m${i}`, i]);
  assert.equal(lastYears(months, 1)[0]![0], "m24");
  assert.equal(lastYears(months, 0).length, 36);
});

test("el terreno de la portada sigue más allá de los datos sin escalón ni quiebre", () => {
  const nx = 80, ny = 60, step = 20, surface = new Float32Array(nx * ny * 4);
  for (let i = 0; i < nx; i++) for (let j = 0; j < ny; j++) { const x = i * step - 800, y = j * step - 600, z = 0.3 * x - 0.2 * y + 60 * Math.sin(x / 200); surface.set([x, y, z, z - 5], (i * ny + j) * 4); }
  const big = extend(surface, nx, ny), node = (i: number, j: number) => big.at.subarray((i * big.ny + j) * 3, (i * big.ny + j) * 3 + 3);
  const first = [...Array(big.nx).keys()].find((i) => node(i, 0)[0] === -800)!, low = [...Array(big.ny).keys()].find((j) => node(0, j)[1] === -600)!;
  // Adentro queda idéntico, con su rajo; afuera no hay rajo.
  for (const [i, j] of [[0, 0], [40, 30], [79, 59]] as const) {
    const from = (i * ny + j) * 4, at = (first + i) * big.ny + low + j;
    assert.deepEqual([...big.at.subarray(at * 3, at * 3 + 3), big.pit[at]], [...surface.subarray(from, from + 4)]);
  }
  assert.equal(big.pit[0], big.at[2]);
  // Llega hasta el horizonte por los cuatro lados.
  const end = node(big.nx - 1, big.ny - 1);
  assert.ok(node(0, 0)[0]! <= -FAR && node(0, 0)[1]! <= -FAR && end[0]! >= FAR && end[1]! >= FAR);
  // En el borde la pendiente casi no cambia, y en ninguna parte hay un salto.
  const slope = (i: number, j: number) => (node(i + 1, j)[2]! - node(i, j)[2]!) / (node(i + 1, j)[0]! - node(i, j)[0]!);
  for (const j of [low + 5, low + 50]) for (const i of [first, first + nx - 1]) assert.ok(Math.abs(slope(i, j) - slope(i - 1, j)) < 0.05);
  for (let i = 0; i < big.nx - 1; i++) for (let j = 0; j < big.ny; j++) assert.ok(Math.abs(slope(i, j)) < 1.6, `${i},${j}`);
});

test("las conclusiones de la validación salen de los datos", () => {
  const row = (domain: string, difference_low: number, difference_high: number) => ({ domain, ok_mean: 1, nn_mean: 1, difference: (difference_low + difference_high) / 2, difference_low, difference_high });
  const { out, within } = biased([row("BX", 0.1, 0.4), row("MB", -0.01, 0.1), row("SK", -0.3, -0.1)]);
  assert.deepEqual([out.map((r) => r.domain), within.map((r) => r.domain)], [["BX", "SK"], ["MB"]]);
  const skill = (domain: string, scheme: "hole" | "pad", value: number) => ({ domain, scheme, n: 1, skill: value });
  assert.deepEqual(unreliable([skill("BX", "pad", 0.15), skill("SK", "hole", -0.1), skill("QDP", "pad", -0.01)]), ["QDP"]);
  assert.equal(listed(es, ["brecha", "skarn", "mármol"]), "brecha, skarn y mármol");
});
