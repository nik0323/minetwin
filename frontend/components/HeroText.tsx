"use client";
import Link from "next/link";
import { useT } from "@/lib/lang";

/** Presentación de la entrada. No necesita datos: se ve de inmediato aunque la API esté despertando. */
export default function HeroText() {
  const t = useT();
  return (
    <div className="hero-text">
      <h1>{t("Del sondaje a la decisión de abrir una mina de oro")}</h1>
      <p>{t("Geoestadística, optimización de rajo y economía sobre los datos de un curso universitario, con cada cifra explicada y su código a la vista.")}</p>
      <div className="hero-go"><Link href="/recorrido" className="go">{t("Empezar el recorrido")}</Link><Link href="/en-un-minuto" className="go go-quiet">{t("Verlo en un minuto")}</Link></div>
    </div>
  );
}
