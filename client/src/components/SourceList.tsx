import type { TracedHit } from "@/domain/trace";
import { splitBreadcrumb } from "@/domain/hierarchy";
import { publicationNumber } from "./Bookshelf";
import { EchelonBadge } from "./EchelonBadge";
import styles from "./SourceList.module.css";

const TYPE_LABEL: Record<string, string> = {
  battle_drill: "תרגולת קרב",
  tactical_procedure: "נוהל טקטי",
};

/** Every retrieved passage as a catalogue card: where it sits, how it was found, the text. */
export function SourceList({ hits }: { hits: TracedHit[] }) {
  if (!hits.length) return <p className={styles.empty}>עוד לא נשלפו קטעים.</p>;
  return (
    <ol className={styles.list}>
      {hits.map((h) => (
        <li key={h.key} className={styles.card} data-graph={h.graph_added || undefined}>
          <header className={styles.head}>
            <EchelonBadge echelon={h.echelon} />
            <span className={`${styles.pub} ltr`}>{publicationNumber(h.source_file)}</span>
            <span className={styles.page}>עמ' {h.page_number ?? "?"}</span>
            {TYPE_LABEL[h.content_type] && <span className={styles.type}>{TYPE_LABEL[h.content_type]}</span>}
            <span className={styles.how}>
              {h.graph_added ? "דרך הגרף" : h.score != null ? `cos ${h.score.toFixed(2)}` : ""}
            </span>
          </header>
          <p className={`${styles.crumbs} ltr`} dir="ltr">
            {splitBreadcrumb(h.breadcrumb).map((c, i) => (
              <span key={i}>{c}</span>
            ))}
          </p>
          <details>
            <summary>הקטע המלא</summary>
            <blockquote dir="ltr">{h.text.trim()}</blockquote>
          </details>
        </li>
      ))}
    </ol>
  );
}
