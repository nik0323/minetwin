import assert from "node:assert/strict";
import { test } from "node:test";
import { verdict, type GrindingTarget } from "../lib/grinding.ts";
import { translator } from "../lib/i18n.ts";

const es = translator("es", {});
const target = (more: Partial<GrindingTarget>): GrindingTarget => ({
  step: -10, size_um: 49, extra_kwh_t: 1, throughput_change: -0.061, recovery_gain: 0.19, recovery_low: 0.01, recovery_high: 0.37, gold_full: -0.059, gold_spare: 0.002, breakeven_gpt: 0.6, ...more,
});

test("con el molino a tope manda el oro por hora, no la recuperación", () => {
  assert.match(verdict(es, target({}), true), /^No conviene/);
  assert.match(verdict(es, target({ gold_full: 0.01 }), true), /^Conviene/);
});

test("moler más grueso a tope rinde más solo si la flotación aguanta", () => {
  assert.match(verdict(es, target({ step: 10, gold_full: 0.06 }), true), /si la flotación/);
  assert.match(verdict(es, target({ step: 10, gold_full: -0.01 }), true), /^No conviene/);
});

test("si sobra potencia, decide la ley", () => {
  assert.match(verdict(es, target({}), false), /sobre 0\.6 g\/t/);
  assert.match(verdict(es, target({ step: 10 }), false), /bajo 0\.6 g\/t/);
  assert.match(verdict(es, target({ breakeven_gpt: null }), false), /^No conviene/);
  assert.match(verdict(es, target({ step: 10, breakeven_gpt: null }), false), /^Conviene/);
});

test("sin cambio de tamaño no hay nada que decidir", () => {
  for (const full of [true, false]) assert.match(verdict(es, target({ step: 0 }), full), /molienda actual/);
});
