"use client";
import { Component, useEffect, useState } from "react";
import { preload } from "@/lib/layers";
import { DOMAINS, type SceneInfo } from "@/lib/scene";
import { Cells, Holes, Pit, Scene, SolidMesh, type Point } from "./Scene";

/** Desde dónde se mira en cada etapa (m, desde el origen de la escena). */
const VIEWS: { from: Point; to: Point; label: string }[] = [
  { from: [2500, -3500, 1600], to: [0, -300, -100], label: "Sondajes en 3D, coloreados según su oro" },
  { from: [2300, -3400, 1600], to: [50, -350, -140], label: "Volúmenes de cada tipo de roca en 3D" },
  { from: [1700, -3400, 1400], to: [50, -350, -140], label: "Celdas del yacimiento con oro sobre la ley de corte" },
  { from: [1500, -2700, 3200], to: [0, -150, -140], label: "Terreno con la excavación del rajo" },
  { from: [3300, -3300, 2300], to: [-100, -150, -100], label: "Terreno con la excavación del rajo, visto de lejos" },
];

class Guard extends Component<{ onRetry: () => void; children: React.ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError = () => ({ failed: true });
  render() {
    if (!this.state.failed) return this.props.children;
    return <div className="scene-error" role="alert"><p>No se pudo dibujar la vista 3D. El recorrido sigue funcionando sin ella.</p><button type="button" onClick={this.props.onRetry}>Volver a intentar</button></div>;
  }
}

function Layers({ step, info }: { step: number; info: SceneInfo }) {
  if (step === 0) return <Holes info={info} />;
  if (step === 1) return (
    <>
      <Holes info={info} faded radius={2.5} />
      {Object.entries(DOMAINS).filter(([code]) => info.solids.includes(code)).map(([code, d]) => (
        // El mármol envuelve a los demás: se ve a través de él.
        <SolidMesh key={code} info={info} code={code} color={d.color} opacity={code === "MB" ? 0.22 : 0.9} />
      ))}
    </>
  );
  return step === 2 ? <Cells info={info} /> : <Pit info={info} />;
}

export default function JourneyScene({ step, info }: { step: number; info: SceneInfo }) {
  const [attempt, retry] = useState(0);
  useEffect(() => {
    // Mientras se lee la primera etapa se baja el resto.
    const solids = Object.keys(DOMAINS).flatMap((code) => [`solid_${code}`, `solid_${code}_faces`]);
    const timer = setTimeout(() => preload(info, ["cells", "surface", ...solids]), 1500);
    return () => clearTimeout(timer);
  }, [info]);
  const view = VIEWS[step]!;
  return <Guard key={attempt} onRetry={() => retry((n) => n + 1)}><Scene info={info} {...view}><Layers step={step} info={info} /></Scene></Guard>;
}
