"use client";
import dynamic from "next/dynamic";
import { Component, useEffect, useRef, useState } from "react";
import type { SceneInfo } from "@/lib/scene";
import { useT } from "@/lib/lang";
import HeroText from "./HeroText";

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
      <HeroText />
      {!still && !failed && <button type="button" className="hero-pause" onClick={() => pause((p) => !p)}>{paused ? t("Seguir la animación") : t("Pausar la animación")}</button>}
    </section>
  );
}
