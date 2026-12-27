// still: 한 화면에 여러 개일 때는 어지럽지 않게 멈춰 있어요.
// "검사 중..." · "채점 중...": 형광펜으로 긋듯 밑줄이 칠해지고, 점이 하나씩 나타나요.
import styles from "./Working.module.css";

export default function Working({ children, still }: { children: string; still?: boolean }) {
  return (
    <span className={`${styles.working} ${still ? styles.still : ""}`}>
      {children}
      <span aria-hidden="true" className={styles.dots}>
        <i>.</i>
        <i>.</i>
        <i>.</i>
      </span>
    </span>
  );
}
