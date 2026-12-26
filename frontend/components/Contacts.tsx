"use client";
import { useState } from "react";
import { num } from "@/lib/format";
import type { Contact } from "@/lib/pages";
import { DOMAINS } from "@/lib/scene";
import Curve from "./Curve";
import { useT } from "@/lib/lang";

const name = (d: string) => DOMAINS[d]?.name ?? d;
/** El color de la roca, algo más oscuro: sobre fondo claro una línea fina necesita más contraste. */
const ink = (d: string) => (DOMAINS[d] ? `color-mix(in srgb, ${DOMAINS[d].color} 86%, #22223B)` : undefined);
/** Qué pasa con la ley al cruzar de una roca a otra. */
export default function Contacts({ contacts }: { contacts: Contact[] }) {
  const t = useT();
  const [pair, setPair] = useState(contacts[0]?.pair), c = contacts.find((k) => k.pair === pair) ?? contacts[0];
  if (!c) return null;
  const xs = c.profile.map((p) => p.distance_m), side = (d: string) => c.profile.map((p) => (p.domain === d ? p.au_gpt : null)), a = t(name(c.domain_a)).toLowerCase(), b = t(name(c.domain_b)).toLowerCase();
  return (
    <>
      <fieldset className="pick"><legend>{t("Contacto")}</legend>{contacts.map((k) => <label key={k.pair}><input type="radio" name="pair" checked={k.pair === c.pair} onChange={() => setPair(k.pair)} />{t("{0} y {1}", t(name(k.domain_a)), t(name(k.domain_b)).toLowerCase())}</label>)}</fieldset>
      <p className="verdict">{t.rich("{0} {1} contactos. Lejos del borde, {2} g/t en {3} y {4} en {5}. Junto a él, {6} y {7}.", <b className={c.kind === "duro" ? "level hard" : "level"}>{c.kind === "duro" ? t("La ley salta") : t("La ley cambia de a poco")}</b>, num(c.n_contacts), num(c.far_a_gpt, 2), a, num(c.far_b_gpt, 2), b, num(c.near_a_gpt, 2), num(c.near_b_gpt, 2))}</p>
      <Curve xs={xs} series={[{ name: t(name(c.domain_a)), tone: "other", color: ink(c.domain_a), ys: side(c.domain_a) }, { name: t(name(c.domain_b)), tone: "main", color: ink(c.domain_b), ys: side(c.domain_b) }]} label={t("Ley según la distancia al contacto entre {0} y {1}", a, b)} xName={t("Distancia al contacto (m)")} marker={0} digits={2} unit=" g/t" xText={(x) => t("A {0} m", num(Math.abs(x)))} hint={t("Ley media del oro (g/t). La línea vertical es el contacto: {0} a la izquierda, {1} a la derecha.", a, b)} />
    </>
  );
}
