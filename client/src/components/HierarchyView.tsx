import { motion } from "motion/react";
import { useMemo } from "react";
import type { CorpusDocument } from "@/api";
import { echelonColorVar, echelonLabel } from "@/domain/echelons";
import { buildHierarchy, type TreeLevel, type TreeNode } from "@/domain/hierarchy";
import type { TracedHit } from "@/domain/trace";
import { usePrefersReducedMotion } from "@/hooks/useTheme";
import { publicationNumber } from "./Bookshelf";
import styles from "./HierarchyView.module.css";

const LEVEL_LABEL: Record<TreeLevel, string> = {
  corpus: "ספרייה",
  document: "מדריך",
  chapter: "פרק",
  section: "סעיף",
  subsection: "תת־סעיף",
  page: "עמוד",
};

interface HierarchyViewProps {
  hits: TracedHit[];
  documents: CorpusDocument[];
  /** The run used search_echelon_hierarchy: draw the command ladder. */
  topDown: boolean;
}

/**
 * The retrieved passages placed in their manuals' tables of contents. Nodes
 * grow in level by level (manual > chapter > section > page), so the path the
 * retrieval took down each hierarchy is what animates.
 */
export function HierarchyView({ hits, documents, topDown }: HierarchyViewProps) {
  const tree = useMemo(() => buildHierarchy(hits, documents), [hits, documents]);
  const reduced = usePrefersReducedMotion();

  if (!tree.children.length) return <p className={styles.empty}>עוד לא נשלפו קטעים.</p>;

  return (
    <div className={styles.view}>
      {topDown && (
        <ol className={styles.ladder} aria-label="סדר החיפוש בשרשרת הפיקוד">
          {tree.children.map((doc) => (
            <li key={doc.id} style={{ ["--binding" as string]: echelonColorVar(doc.echelon ?? "") }}>
              {echelonLabel(doc.echelon ?? "")}
            </li>
          ))}
        </ol>
      )}
      <ul className={styles.tree} aria-label="מיקום הקטעים בהיררכיה">
        {tree.children.map((doc, i) => (
          <Branch key={doc.id} node={doc} depth={0} index={i} reduced={reduced} />
        ))}
      </ul>
      <p className={styles.legend}>
        <span className={styles.legendVector}>חיפוש וקטורי</span>
        <span className={styles.legendGraph}>הורחב דרך הגרף</span>
      </p>
    </div>
  );
}

function Branch({ node, depth, index, reduced }: { node: TreeNode; depth: number; index: number; reduced: boolean }) {
  const delay = reduced ? 0 : Math.min(depth * 0.14 + index * 0.06, 1.4);
  const binding = echelonColorVar(node.echelon ?? "");

  if (node.level === "page") {
    return (
      <motion.li

        className={styles.page}
        data-graph={node.viaGraph || undefined}
        initial={reduced ? false : { opacity: 0, scale: 0.8 }}
        animate={{ opacity: 1, scale: 1 }}
        transition={{ delay, duration: 0.3 }}
        style={{ ["--binding" as string]: binding }}
      >
        <details>
          <summary>
            {node.label}
            {node.viaGraph && <span className={styles.graphTag}>גרף</span>}
          </summary>
          {node.hits?.map((h) => (
            <blockquote key={h.key} className="ltr" dir="ltr">
              {h.text.slice(0, 420).trim()}…
            </blockquote>
          ))}
        </details>
      </motion.li>
    );
  }

  const pagesOnly = node.children.every((c) => c.level === "page");
  return (
    <motion.li


      className={styles.node}
      data-level={node.level}
      style={{ ["--binding" as string]: binding }}
      initial={reduced ? false : { opacity: 0, x: 14 }}
      animate={{ opacity: 1, x: 0 }}
      transition={{ delay, duration: 0.4, ease: [0.2, 0.7, 0.2, 1] }}
    >
      <div className={styles.label}>
        <span className={styles.level}>{LEVEL_LABEL[node.level]}</span>
        {node.level === "document" ? (
          <span className={styles.docTitle}>
            <strong>{echelonLabel(node.echelon ?? "")}</strong>
            <span className="ltr">{node.label}</span>
            <span className={`${styles.pub} ltr`}>{publicationNumber(node.id)}</span>
          </span>
        ) : (
          <span className={`${styles.heading} ltr`} dir="ltr">{prettify(node.label)}</span>
        )}
        <span className={styles.count}>{node.hitCount}</span>
      </div>
      <motion.ul
       
        className={pagesOnly ? styles.pages : styles.children}
        initial={reduced ? false : { scaleY: 0 }}
        animate={{ scaleY: 1 }}
        transition={{ delay: delay + 0.1, duration: 0.45, ease: [0.2, 0.7, 0.2, 1] }}
        style={{ transformOrigin: "top" }}
      >
        {node.children.map((c, i) => (
          <Branch key={c.id} node={c} depth={depth + 1} index={i} reduced={reduced} />
        ))}
      </motion.ul>
    </motion.li>
  );
}

/** "SECTION II – FUNDAMENTALS OF THE OFFENSE" -> "Section II – Fundamentals of the Offense" */
function prettify(label: string): string {
  if (label !== label.toUpperCase()) return label;
  const small = new Set(["of", "the", "and", "in", "to", "a", "an", "for", "on", "with"]);
  return label
    .toLowerCase()
    .split(" ")
    .map((w, i) => (i > 0 && small.has(w) ? w : /^[ivx]+$/.test(w) ? w.toUpperCase() : w.charAt(0).toUpperCase() + w.slice(1)))
    .join(" ");
}
