import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { LANGS, msg, preferred, translator } from "../lib/i18n.ts";

const ROOT = join(import.meta.dirname, "..");
const others = Object.keys(LANGS).filter((lang) => lang !== "es");
const load = (lang: string) => JSON.parse(readFileSync(join(ROOT, "messages", `${lang}.json`), "utf8")) as Record<string, string>;
const files = (folder: string): string[] => readdirSync(join(ROOT, folder), { recursive: true, encoding: "utf8" }).filter((f) => /\.tsx?$/.test(f)).map((f) => join(ROOT, folder, f));
const places = (text: string) => [...new Set(text.match(/\{\d+\}/g) ?? [])].sort().join();

test("cada texto de la web está traducido a todos los idiomas", () => {
  const used = new Set<string>();
  for (const file of ["app", "components", "lib"].flatMap(files))
    for (const [, text] of readFileSync(file, "utf8").matchAll(/(?<![\w.])(?:t\.rich|t|msg)\(("(?:[^"\\]|\\.)+")/g)) used.add(JSON.parse(text!));
  assert.ok(used.size > 900, `solo se encontraron ${used.size} textos`);
  for (const lang of others) {
    const messages = load(lang);
    assert.deepEqual([...used].filter((text) => !messages[text]), [], `faltan en ${lang}`);
  }
});

test("las traducciones conservan los valores y tienen los mismos textos", () => {
  const first = Object.keys(load(others[0]!)).sort();
  for (const lang of others) {
    const messages = load(lang);
    assert.deepEqual(Object.keys(messages).sort(), first, lang);
    for (const [text, translated] of Object.entries(messages)) assert.equal(places(translated), places(text), `${lang}: ${text}`);
  }
});

test("el traductor pone los valores donde los pide cada idioma", () => {
  const t = translator("ja", { "{0} de {1}": "{1}の{0}" });
  assert.equal(t("{0} de {1}", 3, "oro"), "oroの3");
  assert.equal(t(msg("sin traducir {0}"), false), "sin traducir ");
});

test("sin elección previa se usa el idioma que pide el navegador", () => {
  assert.equal(preferred("ja-JP,ja;q=0.9,en;q=0.8"), "ja");
  assert.equal(preferred("de-DE,de;q=0.9,en;q=0.7,fr;q=0.8"), "fr");
  assert.equal(preferred("de"), null);
  assert.equal(preferred(null), null);
});
