"use client";
import { METHODS, REPO, type MethodId } from "@/lib/methods";
import { useT } from "@/lib/lang";

/** Detalle técnico plegado: qué se hizo, con qué fórmula, cómo se comprobó y dónde está el código. `listed`: va en una lista de métodos. */
export default function Method({ of, listed = false }: { of: MethodId; listed?: boolean }) {
  const t = useT();
  const m = METHODS[of], title = t(m.title);
  return (
    <details className="method">
      <summary>{listed ? title[0]!.toUpperCase() + title.slice(1) : t("Cómo se calculó: {0}", title)}</summary>
      <div className="method-body">
        <div><ol>{m.steps.map((step, i) => <li key={i}>{t(step)}</li>)}</ol>
        {m.formula && <figure className="formula"><math display="block">{typeof m.formula === "function" ? m.formula(t) : m.formula}</math>{m.where && <figcaption>{t(m.where)}</figcaption>}</figure>}</div>
        <dl>
          <div><dt>{t("Cómo se comprobó")}</dt><dd>{t(m.check)}</dd></div>
          <div><dt>{t("Qué no dice")}</dt><dd>{t(m.limit)}</dd></div>
          <div><dt>{t("Código")}</dt><dd>{m.code.map(([file, what]) => <a key={file} href={`${REPO}/blob/master/${file}`} target="_blank" rel="noreferrer">{t(what)}</a>)}</dd></div>
        </dl>
      </div>
    </details>
  );
}
