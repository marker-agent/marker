// 데이터를 기다리는 동안 보이는 화면: 곧 나올 화면 모양의 빈 자리 + 제목에 그어지는 형광펜
import styles from "./loading.module.css";

export default function Loading() {
  return (
    <div role="status" className={styles.loading}>
      <span className={styles.srOnly}>불러오는 중이에요</span>
      <div aria-hidden="true">
        <div className={styles.title} />
        <div className={styles.lead} />
        <div className={styles.summary}>
          <i />
          <i />
          <i />
        </div>
        <div className={styles.table}>
          {[0, 1, 2, 3].map((row) => (
            <div key={row}>
              <i />
              <i />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
