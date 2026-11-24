import { useEffect, useState } from "react";
import type { Corpus } from "@/hooks/useCorpus";
import { Icon } from "./Icon";
import styles from "./Masthead.module.css";

type Theme = "light" | "dark";

function initialTheme(): Theme {
  try {
    const saved = localStorage.getItem("doctrine-theme");
    if (saved === "light" || saved === "dark") return saved;
  } catch {
    /* storage unavailable */
  }
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export function Masthead({ corpus, demo }: { corpus: Corpus; demo: boolean }) {
  const [theme, setTheme] = useState<Theme>(initialTheme);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem("doctrine-theme", theme);
    } catch {
      /* storage unavailable */
    }
  }, [theme]);

  const graph = corpus.graph;
  const chunks = graph?.nodes?.Chunk;

  return (
    <header className={styles.masthead}>
      <div className={styles.brand}>
        <span className={styles.mark} aria-hidden="true">
          <Icon name="book" size={20} />
        </span>
        <div>
          <p className={styles.name}>ספריית הדוקטרינה</p>
          <p className={`${styles.sub} ltr`}>Hierarchical Agentic Graph RAG</p>
        </div>
      </div>

      <div className={styles.status}>
        {demo && <span className={styles.pill} data-tone="brass">מצב דמו</span>}
        {corpus.status === "offline" ? (
          <span className={styles.pill} data-tone="danger">השרת לא זמין</span>
        ) : (
          <span className={styles.pill} data-tone={graph?.online ? "ok" : "muted"}>
            <span className={styles.dot} />
            {graph?.online ? "גרף ידע מחובר" : "וקטורי בלבד"}
            {chunks ? <span className={styles.count}>{chunks.toLocaleString("he-IL")} קטעים</span> : null}
          </span>
        )}
        <button
          type="button"
          className={styles.theme}
          aria-label={theme === "dark" ? "מצב יום" : "מצב לילה"}
          onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
        >
          <Icon name={theme === "dark" ? "sun" : "moon"} />
        </button>
      </div>
    </header>
  );
}
