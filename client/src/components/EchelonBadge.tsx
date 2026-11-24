import type { Echelon } from "@/api";
import { echelonColorVar, echelonLabel } from "@/domain/echelons";
import styles from "./EchelonBadge.module.css";

export function EchelonBadge({ echelon }: { echelon: Echelon }) {
  return (
    <span className={styles.badge} style={{ ["--binding" as string]: echelonColorVar(echelon) }}>
      {echelonLabel(echelon)}
    </span>
  );
}
