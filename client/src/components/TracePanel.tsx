import { lazy, Suspense, useEffect, useId, useMemo, useRef, useState, type KeyboardEvent } from "react";
import type { CorpusDocument } from "@/api";
import { collectHits, layersUsed, type RunState } from "@/domain/trace";
import { ErrorBoundary } from "./ErrorBoundary";
import { HierarchyView } from "./HierarchyView";
import { Icon, type IconName } from "./Icon";
import { RetrievalTrail } from "./RetrievalTrail";
import { SourceList } from "./SourceList";
import styles from "./TracePanel.module.css";

// three.js is heavy; load the 3D view only when a run touches the graph.
const KnowledgeGraphView = lazy(() => import("./KnowledgeGraphView"));

type TabId = "trail" | "hierarchy" | "graph" | "sources";

interface Tab {
  id: TabId;
  label: string;
  icon: IconName;
  badge?: number;
}

/**
 * How the answer was retrieved. Tabs appear only for the layers this run
 * actually used, and the panel jumps to the richest view the first time it
 * becomes available: hierarchy, then the knowledge graph.
 */
export function TracePanel({ run, documents }: { run: RunState; documents: CorpusDocument[] }) {
  const hits = useMemo(() => collectHits(run.steps), [run.steps]);
  const used = useMemo(() => layersUsed(run.steps), [run.steps]);
  const [active, setActive] = useState<TabId>("trail");
  const autoSwitched = useRef(new Set<TabId>());
  const baseId = useId();

  const tabs: Tab[] = [
    { id: "trail", label: "מסלול השליפה", icon: "layers", badge: run.steps.length },
    ...(used.hierarchy ? [{ id: "hierarchy" as const, label: used.topDown ? "היררכיה · מלמעלה למטה" : "היררכיה", icon: "tree" as const }] : []),
    ...(used.graph ? [{ id: "graph" as const, label: "גרף ידע", icon: "graph" as const }] : []),
    // In retrieval mode the reading page already lists the passages.
    ...(hits.length && run.mode !== "retrieval" ? [{ id: "sources" as const, label: "מקורות", icon: "page" as const, badge: hits.length }] : []),
  ];

  useEffect(() => {
    if (run.status === "streaming" && run.steps.length === 0) {
      autoSwitched.current.clear();
      setActive("trail");
    }
  }, [run.status, run.steps.length]);

  useEffect(() => {
    for (const id of ["hierarchy", "graph"] as const) {
      const available = id === "hierarchy" ? used.hierarchy && hits.length > 0 : used.graph;
      if (available && !autoSwitched.current.has(id)) {
        autoSwitched.current.add(id);
        setActive(id);
      }
    }
  }, [used.hierarchy, used.graph, hits.length]);

  const current = tabs.some((t) => t.id === active) ? active : "trail";

  // Arrow keys move between tabs (WAI-ARIA tabs pattern; RTL: left = next).
  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    const i = tabs.findIndex((t) => t.id === current);
    const step = e.key === "ArrowLeft" ? 1 : e.key === "ArrowRight" ? -1 : 0;
    if (!step) return;
    e.preventDefault();
    const next = tabs[(i + step + tabs.length) % tabs.length];
    setActive(next.id);
    document.getElementById(`${baseId}-tab-${next.id}`)?.focus();
  };

  return (
    <section className={styles.panel} aria-label="איך נשלפה התשובה">
      <div role="tablist" className={styles.tabs} onKeyDown={onKeyDown}>
        {tabs.map((t) => (
          <button
            key={t.id}
            id={`${baseId}-tab-${t.id}`}
            role="tab"
            type="button"
            aria-selected={current === t.id}
            aria-controls={`${baseId}-panel`}
            tabIndex={current === t.id ? 0 : -1}
            className={styles.tab}
            data-kind={t.id}
            onClick={() => setActive(t.id)}
          >
            <Icon name={t.icon} size={16} />
            <span>{t.label}</span>
            {t.badge ? <span className={styles.badge}>{t.badge}</span> : null}
          </button>
        ))}
      </div>

      <div id={`${baseId}-panel`} role="tabpanel" aria-labelledby={`${baseId}-tab-${current}`} className={styles.body}>
        {current === "trail" && <RetrievalTrail steps={run.steps} streaming={run.status === "streaming"} />}
        {current === "hierarchy" && <HierarchyView hits={hits} documents={documents} topDown={used.topDown} />}
        {current === "graph" && (
          <ErrorBoundary fallback={<p>לא ניתן להציג גרף תלת־ממדי בדפדפן הזה (נדרש WebGL).</p>}>
            <Suspense fallback={<p className={styles.loading}>טוען את הגרף…</p>}>
              <KnowledgeGraphView steps={run.steps} documents={documents} />
            </Suspense>
          </ErrorBoundary>
        )}
        {current === "sources" && <SourceList hits={hits} />}
      </div>
    </section>
  );
}
