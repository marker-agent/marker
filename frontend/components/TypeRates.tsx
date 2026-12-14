// 질문 종류별 정답률: 종류마다 [이름 · 정답/부분/오답 막대 · 정답률].
import styles from "./TypeRates.module.css";

// 서버는 short · condition 같은 영어 이름을 줘요. 화면에는 시안의 한국어 이름으로 보여 줘요.
const TYPE_NAMES = {
  short: "짧은 질문",
  condition: "조건 붙은 질문",
  trap: "문서에 없는 질문",
  ambiguous: "애매한 질문",
};

export default function TypeRates({ byType }) {
  return (
    <section aria-labelledby="type-title" className={styles.card}>
      <h2 id="type-title" className={styles.title}>
        질문 종류별 정답률
      </h2>

      {byType.map((row) => {
        const judged = row.correct + row.partial + row.wrong + row.missed;
        return (
          <div key={row.type} className={styles.row}>
            <span className={styles.name}>{TYPE_NAMES[row.type]}</span>
            <div aria-hidden="true" className={styles.bar}>
              <div className={styles.correct} style={{ flexGrow: row.correct }} />
              <div className={styles.partial} style={{ flexGrow: row.partial }} />
              <div className={styles.wrong} style={{ flexGrow: row.wrong + row.missed }} />
            </div>
            {/* TODO: api.md byType에 정답률 칸이 없어서 지금은 화면에서 나눠요. 서버가 correctRate를 주면 그걸로 바꿔요 */}
            <span className={styles.rate}>
              {judged ? Math.round((row.correct / judged) * 100) : 0}%
            </span>
          </div>
        );
      })}
    </section>
  );
}
