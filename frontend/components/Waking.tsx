"use client";
import { useT } from "@/lib/lang";

/** Aviso de espera. Aparece después de un momento (globals.css): con la API despierta no alcanza a verse. */
export default function Waking() {
  const t = useT();
  return (
    <div className="waking" role="status"><i aria-hidden />
      <p><strong>{t("Preparando los datos.")}</strong> {t("Si nadie ha entrado en un rato, el servidor tarda unos segundos en despertar.")}</p></div>
  );
}
