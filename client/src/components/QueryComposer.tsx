import { useId, useState, type FormEvent, type KeyboardEvent } from "react";
import type { Echelon, RunMode } from "@/api";
import { echelonLabel } from "@/domain/echelons";
import { Icon } from "./Icon";
import styles from "./QueryComposer.module.css";

const EXAMPLES = [
  "איך מתבצעת המתקפה מהפלוגה ומטה?",
  "What battle drills does the tank platoon have?",
  "מה ההבדל בין battle drill ל־actions on contact?",
];

const MODES: { id: RunMode; label: string; hint: string }[] = [
  { id: "retrieval", label: "שליפה בלבד", hint: "חיפוש וקטורי והיררכי + גרף, בלי Claude ובלי תשובה מנוסחת. עלות: embedding בלבד." },
  { id: "session", label: "Claude Code · שיחה", hint: "השאלה נשלחת לשיחת Claude Code הפתוחה, שמריצה את החיפושים וכותבת תשובה. בלי קרדיט API; לא הסוכן הנמדד במחקר." },
  { id: "agent", label: "סוכן מלא · API", hint: "הסוכן בוחר את החיפושים וכותב תשובה עם ציטוטים. כל שאלה = כמה קריאות ל־Claude API (קרדיט)." },
];

const MODE_KEY = "doctrine-mode";

function initialMode(): RunMode {
  try {
    const saved = localStorage.getItem(MODE_KEY);
    return saved === "agent" || saved === "session" ? saved : "retrieval";
  } catch {
    return "retrieval";
  }
}

interface QueryComposerProps {
  echelons: Echelon[];
  busy: boolean;
  onAsk(question: string, scope: Echelon | undefined, mode: RunMode): void;
  onCancel(): void;
}

export function QueryComposer({ echelons, busy, onAsk, onCancel }: QueryComposerProps) {
  const [question, setQuestion] = useState("");
  const [scope, setScope] = useState<Echelon | "">("");
  const [mode, setModeState] = useState<RunMode>(initialMode);
  const fieldId = useId();
  const scopeName = useId();
  const modeName = useId();
  const hintId = useId();

  const setMode = (m: RunMode) => {
    setModeState(m);
    try {
      localStorage.setItem(MODE_KEY, m);
    } catch {
      /* storage unavailable */
    }
  };

  const submit = (e?: FormEvent) => {
    e?.preventDefault();
    const q = question.trim();
    if (!q || busy) return;
    onAsk(q, scope || undefined, mode);
  };

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submit();
    }
  };

  return (
    <form className={styles.composer} onSubmit={submit}>
      <label htmlFor={fieldId} className={styles.label}>
        שאלו את הספרייה
      </label>

      <fieldset className={styles.mode}>
        <legend className="visually-hidden">אופן הריצה</legend>
        {MODES.map((m) => (
          <label key={m.id} className={styles.modeOption} data-mode={m.id}>
            <input type="radio" name={modeName} checked={mode === m.id} onChange={() => setMode(m.id)} aria-describedby={hintId} />
            <span>{m.label}</span>
          </label>
        ))}
      </fieldset>
      <div className={styles.field}>
        <textarea
          id={fieldId}
          aria-describedby={hintId}
          dir="auto"
          rows={2}
          value={question}
          placeholder="שאלה על הדוקטרינה, בעברית או באנגלית…"
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={onKeyDown}
        />
        {busy ? (
          <button type="button" className={styles.submit} data-variant="stop" onClick={onCancel}>
            <Icon name="stop" />
            <span>עצירה</span>
          </button>
        ) : (
          <button type="submit" className={styles.submit} disabled={!question.trim()}>
            <span>{mode === "retrieval" ? "שליפה" : "שאלה"}</span>
            <Icon name="send" style={{ transform: "scaleX(-1)" }} />
          </button>
        )}
      </div>

      <p id={hintId} className={styles.hint} data-mode={mode}>
        {MODES.find((m) => m.id === mode)!.hint}
      </p>

      <div className={styles.controls}>
        <fieldset className={styles.scope}>
          <legend>היקף החיפוש</legend>
          <label className={styles.chip}>
            <input type="radio" name={scopeName} checked={scope === ""} onChange={() => setScope("")} />
            <span>{mode === "retrieval" ? "כל הקורפוס" : "הסוכן מחליט"}</span>
          </label>
          {echelons.map((e, i) => (
            <label key={e} className={styles.chip} style={{ ["--binding" as string]: `var(--ech-${e})` }}>
              <input type="radio" name={scopeName} checked={scope === e} onChange={() => setScope(e)} />
              <span>
                {i < echelons.length - 1 ? `מ${echelonLabel(e)} ומטה` : echelonLabel(e)}
              </span>
            </label>
          ))}
        </fieldset>

        <div className={styles.examples}>
          <span className={styles.examplesLabel}>לדוגמה</span>
          {EXAMPLES.map((ex) => (
            <button key={ex} type="button" dir="auto" className={styles.example} onClick={() => setQuestion(ex)}>
              {ex}
            </button>
          ))}
        </div>
      </div>
    </form>
  );
}
