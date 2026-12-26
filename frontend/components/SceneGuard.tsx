"use client";
import { Component, useState } from "react";

interface GuardProps { step: string | number; onRetry: () => void; children: React.ReactNode }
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

/** Si el 3D falla, avisa y deja reintentar sin llevarse el resto de la página. `step`: al cambiar, se prueba de nuevo. */
export function SceneGuard({ step, children }: { step: string | number; children: React.ReactNode }) {
  const [attempt, retry] = useState(0);
  return <Guard key={attempt} step={step} onRetry={() => retry((n) => n + 1)}>{children}</Guard>;
}
