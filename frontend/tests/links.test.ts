import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";

const FRONTEND = join(import.meta.dirname, ".."), ROOT = join(FRONTEND, "..");

test("cada enlace al código apunta a algo que existe en el repositorio", () => {
  let found = 0;
  for (const file of ["lib/methods.tsx", "components/Backend.tsx", "app/como-esta-hecho/page.tsx"]) {
    const text = readFileSync(join(FRONTEND, file), "utf8");
    for (const [, path] of text.matchAll(/\["((?:src|docs|api|orchestration|configs|frontend|dvc)[\w./-]*)", (?:msg\()?"/g)) {
      found++;
      assert.ok(existsSync(join(ROOT, path!)), `${file}: no existe ${path}`);
    }
    for (const [, path] of text.matchAll(/\/blob\/master\/((?:src|docs)[\w./-]+)/g)) assert.ok(existsSync(join(ROOT, path!)), `${file}: no existe ${path}`);
  }
  assert.ok(found > 30, `solo se encontraron ${found} enlaces`);
});
