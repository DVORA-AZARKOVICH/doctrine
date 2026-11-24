import { AnimatePresence, motion } from "motion/react";
import type { ToolStep } from "@/domain/trace";
import { getTool, resultSize, type RetrievalLayer } from "@/tools/registry";
import { Icon } from "./Icon";
import styles from "./RetrievalTrail.module.css";

const LAYER_LABEL: Record<RetrievalLayer, string> = {
  vector: "וקטורי",
  hierarchy: "היררכיה",
  graph: "גרף",
  catalog: "קטלוג",
};

/** The agent's moves, in order: what it said, which tool it reached for, what came back. */
export function RetrievalTrail({ steps, streaming }: { steps: ToolStep[]; streaming: boolean }) {
  if (!steps.length) {
    return <p className={styles.empty}>{streaming ? "הסוכן קורא את השאלה…" : "לא בוצעו חיפושים."}</p>;
  }
  return (
    <ol className={styles.trail}>
      <AnimatePresence initial={false}>
        {steps.map((step, i) => {
          const tool = getTool(step.tool);
          const n = resultSize(step.result);
          const ms = step.finishedAt ? step.finishedAt - step.startedAt : null;
          return (
            <motion.li
              key={step.id}
              className={styles.step}
              data-layer={tool.layer}
              data-status={step.status}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.35, ease: [0.2, 0.7, 0.2, 1] }}
            >
              <span className={styles.marker} aria-hidden="true">
                <Icon name={tool.icon} size={16} />
              </span>
              <div className={styles.content}>
                {step.preface && <p className={styles.preface} dir="auto">{step.preface}</p>}
                <p className={styles.head}>
                  <span className={styles.index}>{i + 1}</span>
                  <strong>{tool.label}</strong>
                  <span className={styles.layer}>{LAYER_LABEL[tool.layer]}</span>
                </p>
                <p className={styles.input} dir="auto">{tool.describe(step.input)}</p>
                <p className={styles.meta}>
                  {step.status === "running" ? (
                    <span className={styles.running}>מחפש…</span>
                  ) : (
                    <>
                      {n != null && <span>{n} תוצאות</span>}
                      {ms != null && <span>{(ms / 1000).toFixed(1)} שנ'</span>}
                    </>
                  )}
                </p>
              </div>
            </motion.li>
          );
        })}
      </AnimatePresence>
    </ol>
  );
}
