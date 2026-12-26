"use client";
import { useId } from "react";
import { KINDS } from "@/lib/format";
import type { Assumption, Origin } from "@/lib/types";
import { useT } from "@/lib/lang";

interface Props { kind: Origin; of: string; title?: string; href?: string; children: React.ReactNode }

/** Etiqueta de origen: al tocarla explica de dónde sale el valor. `of`: qué valor explica. */
export function SourceTag({ kind, of, title, href, children }: Props) {
  const t = useT();
  const id = `s${useId().replace(/[^a-zA-Z0-9]/g, "")}`;
  return (
    <>
      <button type="button" className={`src src-${kind}`} popoverTarget={id} style={{ anchorName: `--${id}` } as React.CSSProperties}
        aria-label={t("{0}: {1}. Ver de dónde sale", of, t(KINDS[kind]).toLowerCase())}>{t(KINDS[kind])}</button>
      <span id={id} popover="auto" className="src-pop" style={{ positionAnchor: `--${id}` } as React.CSSProperties}>
        <strong>{title ?? t(KINDS[kind])}</strong>
        <span className="src-note">{children}</span>
        {href && <a href={href} target="_blank" rel="noreferrer">{t("Abrir el documento")}</a>}
      </span>
    </>
  );
}

export default function Source({ from }: { from: Assumption }) {
  const t = useT();
  return (
    <SourceTag kind={from.kind} of={t(from.label)} title={from.document ? t(from.document.name) : t("Elegido para este ejercicio, sin una fuente")} href={from.document?.url}>{t(from.note)}</SourceTag>
  );
}
