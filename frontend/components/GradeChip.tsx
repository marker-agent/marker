// 결과 칩: 정답 · 부분 · 오답. 색만으로 뜻을 전하지 않게 글자를 꼭 같이 써요.
import type { ReportTurn } from "@/lib/api";
import { ungradedLabel } from "@/lib/labels";
import styles from "./GradeChip.module.css";

export default function GradeChip({ turn }: { turn: ReportTurn }) {
  if (turn.grade === null)
    return <span className={`${styles.chip} ${styles.none}`}>{ungradedLabel(turn)}</span>;
  if (turn.grade === "correct") return <span className={`${styles.chip} ${styles.ok}`}>정답</span>;
  if (turn.grade === "partial")
    return <span className={`${styles.chip} ${styles.partial}`}>부분</span>;
  // missed(답이 있는데 모른다고 함)도 화면에서는 오답이에요 (api.md "판정 칸")
  return <span className={`${styles.chip} ${styles.wrong}`}>오답</span>;
}

/** 결과 옆 딱지. 점수에 안 들어가서 점선으로 구분해요 */
export function Tag({ children }: { children: React.ReactNode }) {
  return <span className={styles.tag}>{children}</span>;
}
