"use client";
import dynamic from "next/dynamic";
import Link from "next/link";
import { Component, useEffect, useRef, useState } from "react";
import type { SceneInfo } from "@/lib/scene";
import { useT } from "@/lib/lang";

const HeroScene = dynamic(() => import("./HeroScene"), { ssr: false });
/** Sin 3D la entrada sigue completa: el fondo queda liso. */
class Quiet extends Component<{ onFail: () => void; children: React.ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError = () => ({ failed: true });
  componentDidCatch() { this.props.onFail(); }
  render() { return this.state.failed ? null : this.props.children; }
}

export default function Hero({ info }: { info: SceneInfo }) {
  const t = useT();
  const stage = useRef<HTMLDivElement>(null), [seen, setSeen] = useState(true), [paused, pause] = useState(false), [failed, fail] = useState(false), [still, setStill] = useState(true);
  useEffect(() => {
    const quiet = window.matchMedia("(prefers-reduced-motion: reduce)"), read = () => setStill(quiet.matches);
    read(); quiet.addEventListener("change", read);
    return () => quiet.removeEventListener("change", read);
  }, []);
  useEffect(() => {
    // Fuera de la vista no se dibuja: ahorra batería.
    const watch = new IntersectionObserver(([entry]) => setSeen(entry?.isIntersecting ?? true), { threshold: 0.05 });
    if (stage.current) watch.observe(stage.current);
    return () => watch.disconnect();
  }, []);
  return (
    <section className="hero" ref={stage}>
      <div className="hero-scene" aria-hidden><Quiet onFail={() => fail(true)}><HeroScene info={info} seen={seen} moving={!paused && !still} still={still} /></Quiet></div>
      <div className="hero-text">
        <h1>{t("Del sondaje a la decisión de abrir una mina de oro")}</h1>
        <p>{t("Geoestadística, optimización de rajo y economía sobre los datos de un curso universitario, con cada cifra explicada y su código a la vista.")}</p>
        <div className="hero-go"><Link href="/recorrido" className="go">{t("Empezar el recorrido")}</Link><Link href="/como-esta-hecho" className="go go-quiet">{t("Cómo está hecho")}</Link></div>
      </div>
      {!still && !failed && <button type="button" className="hero-pause" onClick={() => pause((p) => !p)}>{paused ? t("Seguir la animación") : t("Pausar la animación")}</button>}
    </section>
  );
}
