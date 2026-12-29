import assert from "node:assert/strict";
import { test } from "node:test";
import { Limiter } from "../lib/limit.ts";

test("deja pasar una ráfaga, frena lo que sigue y se recupera", () => {
  const limiter = new Limiter(3, 0.5);
  assert.deepEqual([1, 2, 3, 4].map(() => limiter.take("a", 0)), [0, 0, 0, 2]);
  assert.equal(limiter.take("b", 0), 0, "cada visitante tiene su cuenta");
  assert.equal(limiter.take("a", 1000), 1, "insistir no alarga la espera");
  assert.equal(limiter.take("a", 2000), 0);
  assert.deepEqual([1, 2, 3, 4].map(() => limiter.take("a", 1e9)), [0, 0, 0, 2], "no acumula más que una ráfaga");
});

test("no recuerda a más visitantes que el máximo", () => {
  const limiter = new Limiter(1, 0.001, 2);
  for (const visitor of ["a", "b", "a", "c"]) limiter.take(visitor, 0);
  assert.ok(limiter.take("a", 0) > 0, "se olvida primero a quien lleva más tiempo sin pedir");
  assert.equal(limiter.take("b", 0), 0);
});
