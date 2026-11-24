import { useMemo } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { byEchelon, echelonColorVar, echelonLabel } from "@/domain/echelons";
import { splitBreadcrumb } from "@/domain/hierarchy";
import { collectHits, type RunState, type TracedHit } from "@/domain/trace";
import { publicationNumber } from "./Bookshelf";
import styles from "./AnswerPanel.module.css";

const STATUS: Record<RunState["mode"], Record<RunState["status"], string>> = {
  agent: { idle: "", streaming: "הסוכן עובד…", done: "התשובה מוכנה", error: "שגיאה", cancelled: "נעצר" },
  retrieval: { idle: "", streaming: "שולף…", done: "שליפה בלבד · ללא Claude", error: "שגיאה", cancelled: "נעצר" },
  session: { idle: "", streaming: "Claude Code עובד…", done: "נענה בשיחת Claude Code", error: "שגיאה", cancelled: "נעצר" },
};

/**
 * The reading page. Agent mode: the question as the heading and the agent's
 * markdown answer. Retrieval mode: no answer exists, so the page lays out the
 * retrieved passages per echelon, top-down, as the material to read.
 */
export function AnswerPanel({ run }: { run: RunState }) {
  const writing = run.status === "streaming" && run.steps.every((s) => s.status === "done") && run.answer.length > 0;
  const seconds = run.startedAt && run.finishedAt ? ((run.finishedAt - run.startedAt) / 1000).toFixed(1) : null;

  return (
    <article className={styles.page} aria-busy={run.status === "streaming"}>
      <header className={styles.header}>
        <p className={styles.kicker}>
          <span>{STATUS[run.mode][run.status]}</span>
          {run.scope && <span>· מ{echelonLabel(run.scope)} ומטה</span>}
          {seconds && <span>· {seconds} שנ'</span>}
        </p>
        <h2 dir="auto" className={styles.question}>{run.question}</h2>
      </header>

      {run.status === "error" && (
        <p role="alert" className={styles.error}>{run.error}</p>
      )}

      {run.mode === "session" && (
        <p className={styles.sessionNote}>
          {run.status === "streaming" && run.steps.length === 0 && !run.answer
            ? <>ממתין לשיחת Claude Code… <span className="ltr">{run.queueId}</span></>
            : "נענה ע״י Claude Code בשיחה — לא הסוכן שנמדד במחקר."}
        </p>
      )}

      {run.mode === "retrieval" ? (
        <RetrievalDigest run={run} />
      ) : (
        <div className={styles.body} dir="auto" aria-live="polite">
          {run.answer ? (
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{run.answer}</ReactMarkdown>
          ) : run.status === "streaming" ? (
            <Skeleton />
          ) : null}
          {writing && <span className={styles.caret} aria-hidden="true" />}
        </div>
      )}
    </article>
  );
}

function Skeleton() {
  return (
    <div className={styles.skeleton} aria-hidden="true">
      <span /><span /><span />
    </div>
  );
}

function RetrievalDigest({ run }: { run: RunState }) {
  const hits = useMemo(() => collectHits(run.steps), [run.steps]);
  const groups = useMemo(() => {
    const by = new Map<string, TracedHit[]>();
    for (const h of hits) by.set(h.echelon, [...(by.get(h.echelon) ?? []), h]);
    return [...by.entries()].sort(byEchelon(([e]) => e));
  }, [hits]);

  if (!hits.length) {
    return run.status === "streaming" ? <Skeleton /> : <p className={styles.note}>לא נמצאו קטעים.</p>;
  }

  return (
    <div className={styles.digest} aria-live="polite">
      <p className={styles.note}>
        אין תשובה מנוסחת במצב הזה: אלה הקטעים שהחיפוש החזיר, לפי דרג, מלמעלה למטה.
        לתשובה עם ציטוטים, החליפו ל"סוכן מלא".
      </p>
      {groups.map(([echelon, list]) => (
        <section key={echelon} style={{ ["--binding" as string]: echelonColorVar(echelon) }}>
          <h3 className={styles.echelon}>{echelonLabel(echelon)}</h3>
          <ol className={styles.passages}>
            {list.map((h) => (
              <li key={h.key} data-graph={h.graph_added || undefined}>
                <p className={`${styles.cite} ltr`} dir="ltr">
                  {publicationNumber(h.source_file)} › {splitBreadcrumb(h.breadcrumb).join(" › ")} · p.{h.page_number ?? "?"}
                  <span className={styles.how}>{h.graph_added ? "graph" : h.score != null ? `cos ${h.score.toFixed(2)}` : ""}</span>
                </p>
                <p className={styles.excerpt} dir="ltr">{excerpt(h.text)}</p>
              </li>
            ))}
          </ol>
        </section>
      ))}
    </div>
  );
}

/** Drops the running page header ("27 January 2016 ATP 3-90.1 2-1") and trims. */
function excerpt(text: string, n = 360): string {
  const lines = text.split("\n").map((l) => l.trim()).filter(Boolean);
  const body = lines.filter((l, i) => i > 3 || !/^(\d{1,2} \w+ \d{4}|ATP [\d.-]+|[\dA-Z]+-\d+|Chapter \d+|[ivx]+)$/i.test(l));
  const flat = body.join(" ");
  return flat.length > n ? `${flat.slice(0, n).replace(/\s+\S*$/, "")}…` : flat;
}
