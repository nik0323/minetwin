"use client";
import { useState } from "react";
import { num } from "@/lib/format";
import type { Contact } from "@/lib/pages";
import { DOMAINS } from "@/lib/scene";
import Curve from "./Curve";

const name = (d: string) => DOMAINS[d]?.name ?? d;
/** El color de la roca, algo más oscuro: sobre fondo claro una línea fina necesita más contraste. */
const ink = (d: string) => (DOMAINS[d] ? `color-mix(in srgb, ${DOMAINS[d].color} 86%, #22223B)` : undefined);
/** Qué pasa con la ley al cruzar de una roca a otra. */
export default function Contacts({ contacts }: { contacts: Contact[] }) {
  const [pair, setPair] = useState(contacts[0]?.pair), c = contacts.find((k) => k.pair === pair) ?? contacts[0];
  if (!c) return null;
  const xs = c.profile.map((p) => p.distance_m), side = (d: string) => c.profile.map((p) => (p.domain === d ? p.au_gpt : null)), a = name(c.domain_a).toLowerCase(), b = name(c.domain_b).toLowerCase();
  return (
    <>
      <fieldset className="pick"><legend>Contacto</legend>{contacts.map((k) => <label key={k.pair}><input type="radio" name="pair" checked={k.pair === c.pair} onChange={() => setPair(k.pair)} />{name(k.domain_a)} y {name(k.domain_b).toLowerCase()}</label>)}</fieldset>
      <p className="verdict"><b className={c.kind === "duro" ? "level hard" : "level"}>{c.kind === "duro" ? "La ley salta" : "La ley cambia de a poco"}</b> {num(c.n_contacts)} contactos. Lejos del borde, {num(c.far_a_gpt, 2)} g/t en {a} y {num(c.far_b_gpt, 2)} en {b}. Junto a él, {num(c.near_a_gpt, 2)} y {num(c.near_b_gpt, 2)}.</p>
      <Curve xs={xs} series={[{ name: name(c.domain_a), tone: "other", color: ink(c.domain_a), ys: side(c.domain_a) }, { name: name(c.domain_b), tone: "main", color: ink(c.domain_b), ys: side(c.domain_b) }]} label={`Ley según la distancia al contacto entre ${a} y ${b}`} xName="Distancia al contacto (m)" marker={0} digits={2} unit=" g/t" xText={(x) => `A ${num(Math.abs(x))} m`} hint={`Ley media del oro (g/t). La línea vertical es el contacto: ${a} a la izquierda, ${b} a la derecha.`} />
    </>
  );
}
