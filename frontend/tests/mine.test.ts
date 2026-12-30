import assert from "node:assert/strict";
import { test } from "node:test";
import { floorAt, moment, type Year } from "../lib/mine.ts";

const year = (n: number, rock: number, ounces: number, money: number, stage = "operacion"): Year => ({ year: n, stage, rock_t: rock, ore_t: 0, recovered_ounces: ounces, cumulative_npv_usd: money });
const YEARS = [year(1, 0, 0, -100, "preproduccion"), year(2, 40, 0, -300, "preproduccion"), year(3, 20, 10, -50), year(4, 0, 0, -60, "cierre")];

test("el acumulado parte en cero, avanza dentro del año y termina en el total del plan", () => {
  assert.deepEqual(moment(YEARS, 0), { year: 0, stage: null, rock_t: 0, ounces: 0, money_usd: 0 });
  assert.deepEqual(moment(YEARS, 1), { year: 1, stage: "preproduccion", rock_t: 0, ounces: 0, money_usd: -100 });
  assert.deepEqual(moment(YEARS, 1.5), { year: 2, stage: "preproduccion", rock_t: 20, ounces: 0, money_usd: -200 });
  assert.deepEqual(moment(YEARS, 2.5), { year: 3, stage: "operacion", rock_t: 50, ounces: 5, money_usd: -175 });
  assert.deepEqual(moment(YEARS, 4), { year: 4, stage: "cierre", rock_t: 60, ounces: 10, money_usd: -60 });
});

test("el rajo llega al fondo de cada año justo al terminarlo", () => {
  const years = [2, 3, 4];
  assert.deepEqual(floorAt(years, 0.7), { from: -1, to: -1, part: 0 }, "antes de mover roca, el terreno");
  assert.deepEqual(floorAt(years, 1.5), { from: -1, to: 0, part: 0.5 });
  assert.deepEqual(floorAt(years, 2), { from: 0, to: 1, part: 0 });
  assert.deepEqual(floorAt(years, 3.25), { from: 1, to: 2, part: 0.25 });
  assert.deepEqual(floorAt(years, 9), { from: 2, to: 2, part: 0 }, "el cierre deja el rajo final");
});
