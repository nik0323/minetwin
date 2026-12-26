"use client";
import { useId } from "react";
import { KINDS } from "@/lib/format";
import type { Assumption } from "@/lib/types";

/** Etiqueta de origen: al tocarla explica de dónde sale el valor. */
export default function Source({ from }: { from: Assumption }) {
  const id = `s${useId().replace(/[^a-zA-Z0-9]/g, "")}`;
  return (
    <>
      <button type="button" className={`src src-${from.kind}`} popoverTarget={id} style={{ anchorName: `--${id}` } as React.CSSProperties}
        aria-label={`${from.label}: ${KINDS[from.kind].toLowerCase()}. Ver de dónde sale`}>{KINDS[from.kind]}</button>
      <div id={id} popover="auto" className="src-pop" style={{ positionAnchor: `--${id}` } as React.CSSProperties}>
        <strong>{from.document?.name ?? "Elegido para este ejercicio, sin una fuente"}</strong>
        <p>{from.note}</p>
        {from.document && <a href={from.document.url} target="_blank" rel="noreferrer">Abrir el documento</a>}
      </div>
    </>
  );
}
