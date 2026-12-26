"use client";
import { useId } from "react";
import { KINDS } from "@/lib/format";
import type { Assumption, Origin } from "@/lib/types";

interface Props { kind: Origin; of: string; title?: string; href?: string; children: React.ReactNode }

/** Etiqueta de origen: al tocarla explica de dónde sale el valor. `of`: qué valor explica. */
export function SourceTag({ kind, of, title, href, children }: Props) {
  const id = `s${useId().replace(/[^a-zA-Z0-9]/g, "")}`;
  return (
    <>
      <button type="button" className={`src src-${kind}`} popoverTarget={id} style={{ anchorName: `--${id}` } as React.CSSProperties}
        aria-label={`${of}: ${KINDS[kind].toLowerCase()}. Ver de dónde sale`}>{KINDS[kind]}</button>
      <span id={id} popover="auto" className="src-pop" style={{ positionAnchor: `--${id}` } as React.CSSProperties}>
        <strong>{title ?? KINDS[kind]}</strong>
        <span className="src-note">{children}</span>
        {href && <a href={href} target="_blank" rel="noreferrer">Abrir el documento</a>}
      </span>
    </>
  );
}

export default function Source({ from }: { from: Assumption }) {
  return (
    <SourceTag kind={from.kind} of={from.label} title={from.document?.name ?? "Elegido para este ejercicio, sin una fuente"} href={from.document?.url}>{from.note}</SourceTag>
  );
}
