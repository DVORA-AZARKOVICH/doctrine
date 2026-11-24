import { useMemo } from "react";
import { AnswerPanel } from "@/components/AnswerPanel";
import { Bookshelf } from "@/components/Bookshelf";
import { Masthead } from "@/components/Masthead";
import { QueryComposer } from "@/components/QueryComposer";
import { TracePanel } from "@/components/TracePanel";
import { filesTouched } from "@/domain/trace";
import { useAsk } from "@/hooks/useAsk";
import { useCorpus } from "@/hooks/useCorpus";
import styles from "./App.module.css";

export default function App({ demo }: { demo: boolean }) {
  const corpus = useCorpus();
  const { run, ask, cancel } = useAsk();
  const pulled = useMemo(() => filesTouched(run.steps), [run.steps]);
  const busy = run.status === "streaming";
  const searching = busy && run.steps.some((s) => s.status === "running");

  return (
    <div className={styles.app}>
      <Masthead corpus={corpus} demo={demo} />

      <main className={styles.main}>
        <section className={styles.hero} data-compact={run.status !== "idle" || undefined}>
          <Bookshelf documents={corpus.documents} pulled={pulled} searching={searching} />
          <QueryComposer echelons={corpus.echelons} busy={busy} onAsk={ask} onCancel={cancel} />
        </section>

        {run.status !== "idle" && (
          <div className={styles.workspace}>
            <div className={styles.reading}>
              <AnswerPanel run={run} />
            </div>
            <div className={styles.trace}>
              <TracePanel run={run} documents={corpus.documents} />
            </div>
          </div>
        )}
      </main>

      <footer className={styles.footer}>
        התשובות נשלפות מהקורפוס בלבד, עם ציטוט מדריך › פרק › סעיף › עמוד.
      </footer>
    </div>
  );
}
