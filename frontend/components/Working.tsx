// "검사 중..." · "채점 중...": 형광펜으로 긋듯 밑줄이 칠해지고, 점이 하나씩 나타나요.
import styles from "./Working.module.css";

export default function Working({ children }: { children: string }) {
  return (
    <span className={styles.working}>
      {children}
      <span aria-hidden="true" className={styles.dots}>
        <i>.</i>
        <i>.</i>
        <i>.</i>
      </span>
    </span>
  );
}
