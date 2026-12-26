"use client";
import dynamic from "next/dynamic";
import Link from "next/link";
import { Component, useEffect, useRef, useState } from "react";
import type { SceneInfo } from "@/lib/scene";

const HeroScene = dynamic(() => import("./HeroScene"), { ssr: false });
/** Sin 3D la entrada sigue completa: el fondo queda liso. */
class Quiet extends Component<{ children: React.ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError = () => ({ failed: true });
  render() { return this.state.failed ? null : this.props.children; }
}

export default function Hero({ info }: { info: SceneInfo }) {
  const stage = useRef<HTMLDivElement>(null), [seen, setSeen] = useState(true), [paused, pause] = useState(false);
  useEffect(() => {
    // Fuera de la vista no se dibuja: ahorra batería.
    const watch = new IntersectionObserver(([entry]) => setSeen(entry?.isIntersecting ?? true), { threshold: 0.05 });
    if (stage.current) watch.observe(stage.current);
    return () => watch.disconnect();
  }, []);
  return (
    <section className="hero" ref={stage}>
      <div className="hero-scene" aria-hidden><Quiet><HeroScene info={info} running={seen && !paused} /></Quiet></div>
      <div className="hero-text">
        <h1>Del sondaje a la decisión de abrir una mina de oro</h1>
        <p>Geoestadística, optimización de rajo y economía sobre un yacimiento sintético, con cada cifra explicada y su código a la vista.</p>
        <div className="hero-go"><Link href="/recorrido" className="go">Empezar el recorrido</Link><Link href="/como-esta-hecho" className="go go-quiet">Cómo está hecho</Link></div>
      </div>
      <button type="button" className="hero-pause" onClick={() => pause((p) => !p)}>{paused ? "Seguir la animación" : "Pausar la animación"}</button>
    </section>
  );
}
