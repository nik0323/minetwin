"use client";
import { Component, useEffect, useState } from "react";
import { preload } from "@/lib/layers";
import { DOMAINS, type SceneInfo } from "@/lib/scene";
import { Cells, Holes, Pit, Scene, SolidMesh, type Point } from "./Scene";

/** Dirección desde la que se mira en cada etapa (este, norte, alto). El lado largo va hacia el fondo. */
// Con la luz desde el fondo, la pared que se ve queda en sombra: sin eso, un hoyo se lee como un cerro.
const BEHIND: Point = [-14, 22, 15];
const VIEWS: { from: Point; light?: Point; label: string }[] = [
  { from: [13, -34, 15], label: "Sondajes en 3D, coloreados según su oro" },
  { from: [13, -34, 15], label: "Volúmenes de cada tipo de roca en 3D" },
  { from: [13, -34, 15], label: "Celdas del yacimiento con oro sobre la ley de corte" },
  { from: [9, -26, 29], light: BEHIND, label: "Terreno con la excavación del rajo" },
  { from: [24, -33, 23], light: BEHIND, label: "Terreno con la excavación del rajo, visto desde otro lado" },
];

interface GuardProps { step: number; onRetry: () => void; children: React.ReactNode }
class Guard extends Component<GuardProps, { failure: string | null }> {
  state = { failure: null };
  static getDerivedStateFromError = (error: unknown) => ({ failure: error instanceof Error ? error.message : "" });
  // La capa de otra etapa puede estar bien.
  componentDidUpdate(before: GuardProps) { if (this.state.failure !== null && before.step !== this.props.step) this.setState({ failure: null }); }
  render() {
    if (this.state.failure === null) return this.props.children;
    const changed = String(this.state.failure).startsWith("Los datos cambiaron");
    return <div className="scene-error" role="alert"><p>{changed ? this.state.failure : "No se pudo dibujar la vista 3D. El recorrido sigue funcionando sin ella."}</p><button type="button" onClick={changed ? () => window.location.reload() : this.props.onRetry}>{changed ? "Volver a cargar" : "Volver a intentar"}</button></div>;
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
  return <Guard key={attempt} step={step} onRetry={() => retry((n) => n + 1)}><Scene info={info} {...view}><Layers step={step} info={info} /></Scene></Guard>;
}
