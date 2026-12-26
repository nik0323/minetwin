"use client";
import { Component, useState } from "react";
import type { T } from "@/lib/i18n";
import { useT } from "@/lib/lang";

interface GuardProps { step: string | number; onRetry: () => void; children: React.ReactNode; t: T }
class Guard extends Component<GuardProps, { failure: string | null }> {
  state = { failure: null };
  static getDerivedStateFromError = (error: unknown) => ({ failure: error instanceof Error ? error.message : "" });
  // La capa de otra etapa puede estar bien.
  componentDidUpdate(before: GuardProps) { if (this.state.failure !== null && before.step !== this.props.step) this.setState({ failure: null }); }
  render() {
    if (this.state.failure === null) return this.props.children;
    const { t } = this.props, changed = String(this.state.failure).startsWith("Los datos cambiaron");
    return <div className="scene-error" role="alert"><p>{changed ? t(String(this.state.failure)) : t("No se pudo dibujar la vista 3D. El resto de la página sigue funcionando.")}</p><button type="button" onClick={changed ? () => window.location.reload() : this.props.onRetry}>{changed ? t("Volver a cargar") : t("Volver a intentar")}</button></div>;
  }
}

/** Si el 3D falla, avisa y deja reintentar sin llevarse el resto de la página. `step`: al cambiar, se prueba de nuevo. */
export function SceneGuard({ step, children }: { step: string | number; children: React.ReactNode }) {
  const [attempt, retry] = useState(0), t = useT();
  return <Guard key={attempt} t={t} step={step} onRetry={() => retry((n) => n + 1)}>{children}</Guard>;
}
