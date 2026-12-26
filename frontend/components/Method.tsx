import { METHODS, REPO, type MethodId } from "@/lib/methods";

/** Detalle técnico plegado: qué se hizo, con qué fórmula, cómo se comprobó y dónde está el código. `listed`: va en una lista de métodos. */
export default function Method({ of, listed = false }: { of: MethodId; listed?: boolean }) {
  const m = METHODS[of];
  return (
    <details className="method">
      <summary>{listed ? m.title[0]!.toUpperCase() + m.title.slice(1) : `Cómo se calculó: ${m.title}`}</summary>
      <div className="method-body">
        <div><ol>{m.steps.map((step, i) => <li key={i}>{step}</li>)}</ol>
        {m.formula && <figure className="formula"><math display="block">{m.formula}</math>{m.where && <figcaption>{m.where}</figcaption>}</figure>}</div>
        <dl>
          <div><dt>Cómo se comprobó</dt><dd>{m.check}</dd></div>
          <div><dt>Qué no dice</dt><dd>{m.limit}</dd></div>
          <div><dt>Código</dt><dd>{m.code.map(([file, what]) => <a key={file} href={`${REPO}/blob/master/${file}`} target="_blank" rel="noreferrer">{what}</a>)}</dd></div>
        </dl>
      </div>
    </details>
  );
}
