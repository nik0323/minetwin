import { KINDS, withUnit } from "@/lib/format";
import type { Assumption } from "@/lib/types";

/** Todos los supuestos con su valor y su origen, por tema. */
export default function Sources({ rows }: { rows: Assumption[] }) {
  const groups = [...new Set(rows.map((r) => r.group))], count = (kind: Assumption["kind"]) => rows.filter((r) => r.kind === kind).length;
  return (
    <section className="sources" aria-labelledby="sources-title">
      <h2 id="sources-title">De dónde sale cada valor</h2>
      <p>De los {rows.length} supuestos principales, {count("ley")} los fija la ley, {count("referencia")} vienen de un documento publicado y {count("supuesto")} no tienen fuente: esos son los primeros que habría que estudiar mejor.</p>
      <div className="source-groups">
        {groups.map((group) => (
          <div key={group} className="source-group"><h3>{group}</h3><ul>
            {rows.filter((r) => r.group === group).map((r) => (
              <li key={r.key}>
                <div className="source-top"><span>{r.label}</span><b>{withUnit(r.value, r.unit)}</b></div>
                <p><span className={`src src-${r.kind}`}>{KINDS[r.kind]}</span> {r.note} {r.document && <a href={r.document.url} target="_blank" rel="noreferrer">{r.document.name}</a>}</p>
              </li>
            ))}
          </ul></div>
        ))}
      </div>
    </section>
  );
}
