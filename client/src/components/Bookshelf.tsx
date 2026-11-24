import type { CorpusDocument } from "@/api";
import { byEchelon, echelonColorVar, echelonLabel } from "@/domain/echelons";
import styles from "./Bookshelf.module.css";

/** "atp3_90x5.pdf" -> "ATP 3-90.5"; unknown names pass through without the extension. */
export function publicationNumber(file: string): string {
  const m = file.match(/atp(\d+)[-_](\d+)[-_x.](\d+)/i);
  return m ? `ATP ${m[1]}-${m[2]}.${m[3]}` : file.replace(/\.pdf$/i, "");
}

interface BookshelfProps {
  documents: CorpusDocument[];
  /** Files a passage was pulled from in the current run. */
  pulled: Set<string>;
  searching: boolean;
}

/**
 * The corpus as books on a shelf, highest echelon first. A manual the agent
 * pulled a passage from slides out toward the reader; while the agent is
 * searching the spines glow in turn.
 */
export function Bookshelf({ documents, pulled, searching }: BookshelfProps) {
  const books = [...documents].sort(byEchelon((d) => d.echelon));
  return (
    <figure className={styles.shelf} data-searching={searching || undefined}>
      <ul className={styles.row} aria-label="המדריכים בקורפוס">
        {books.map((doc, i) => (
          <li
            key={doc.file}
            className={styles.book}
            data-pulled={pulled.has(doc.file) || undefined}
            style={{
              ["--binding" as string]: echelonColorVar(doc.echelon),
              ["--i" as string]: i,
              ["--h" as string]: `${176 - i * 14}px`,
            }}
          >
            <div className={styles.body}>
              <div className={styles.spine}>
                <span className={styles.echelon}>{echelonLabel(doc.echelon)}</span>
                <span className={`${styles.title} ltr`}>{doc.title}</span>
                <span className={`${styles.number} ltr`}>{publicationNumber(doc.file)}</span>
              </div>
              <div className={styles.side} aria-hidden="true" />
              <div className={styles.top} aria-hidden="true" />
            </div>
            <span className="visually-hidden">
              {pulled.has(doc.file) ? " — נשלפו ממנו קטעים" : ""}
            </span>
          </li>
        ))}
      </ul>
      <div className={styles.plank} aria-hidden="true" />
      <figcaption className={styles.caption}>
        {pulled.size ? `נשלפו קטעים מ־${pulled.size} מתוך ${books.length} מדריכים` : `${books.length} מדריכים על המדף`}
      </figcaption>
    </figure>
  );
}
