"use client";
import { KINDS, withUnit } from "@/lib/format";
import type { Assumption } from "@/lib/types";
import { useT } from "@/lib/lang";

/** Todos los supuestos con su valor y su origen, por tema. */
export default function Sources({ rows }: { rows: Assumption[] }) {
  const t = useT();
  const groups = [...new Set(rows.map((r) => r.group))], count = (kind: Assumption["kind"]) => rows.filter((r) => r.kind === kind).length;
  return (
    <section className="sources" aria-labelledby="sources-title">
      <h2 id="sources-title">{t("De dónde sale cada valor")}</h2>
      <p>{t("De los {0} supuestos principales, {1} los fija la ley, {2} vienen de un documento publicado y {3} no tienen fuente: esos son los primeros que habría que estudiar mejor.", rows.length, count("ley"), count("referencia"), count("supuesto"))}</p>
      <div className="source-groups">
        {groups.map((group) => (
          <div key={group} className="source-group"><h3>{t(group)}</h3><ul>
            {rows.filter((r) => r.group === group).map((r) => (
              <li key={r.key}>
                <div className="source-top"><span>{t(r.label)}</span><b>{withUnit(t, r.value, r.unit)}</b></div>
                <p><span className={`src src-${r.kind}`}>{t(KINDS[r.kind])}</span> {t(r.note)} {r.document && <a href={r.document.url} target="_blank" rel="noreferrer">{t(r.document.name)}</a>}</p>
              </li>
            ))}
          </ul></div>
        ))}
      </div>
    </section>
  );
}
