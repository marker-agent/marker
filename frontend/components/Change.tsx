// 좋아짐 · 나빠짐 · 같음. 색만으로 뜻을 전하지 않게 화살표와 글자를 같이 써요.
import styles from "./Change.module.css";

export default function Change({ result }: { result: "better" | "worse" | "same" }) {
  if (result === "better") return <span className={styles.better}>↗ 좋아짐</span>;
  if (result === "worse") return <span className={styles.worse}>↘ 나빠짐</span>;
  return <span className={styles.same}>같음</span>;
}
