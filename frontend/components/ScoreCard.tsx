// 점수 카드: 정답률 큰 숫자 + 정답 · 부분 · 오답 막대.
// 숫자는 서버가 준 것을 그대로 보여 줘요. 화면에서 다시 계산하지 않아요.
// 클릭 · useState가 없어서 "use client"가 필요 없어요 (서버에서 그려서 보냄).
import styles from "./ScoreCard.module.css";

export default function ScoreCard({ summary }) {
  const { correctRate, correct, partial, wrong, missed } = summary;

  // 화면의 "오답"은 wrong + missed (api.md 리포트: 모른다고 한 것도 고쳐야 할 답)
  const wrongTotal = wrong + missed;

  // 똑같은 모양이 3번 반복되니, 다른 점(글자 · 개수 · 색)만 목록으로 두고 map으로 그려요
  const rows = [
    { label: "정답", count: correct, chip: styles.chipOk },
    { label: "부분", count: partial, chip: styles.chipPartial },
    { label: "오답", count: wrongTotal, chip: styles.chipWrong },
  ];

  return (
    <section aria-label="점수" className={styles.card}>
      <div className={styles.rate}>
        <span className={styles.label}>정답률</span>
        <span className={styles.big}>
          {Math.round(correctRate * 100)}
          <span className={styles.percent}>%</span>
        </span>
      </div>

      <div className={styles.right}>
        <div aria-hidden="true" className={styles.bar}>
          <div className={styles.correct} style={{ flexGrow: correct }} />
          <div className={styles.partial} style={{ flexGrow: partial }} />
          <div className={styles.wrong} style={{ flexGrow: wrongTotal }} />
        </div>

        {/* 막대 아래 "정답 19 · 부분 3 · 오답 6" 줄 */}
        <dl className={styles.legend}>
          {rows.map((row) => (
            <div key={row.label} className={styles.item}>
              <dt>
                <span className={`${styles.chip} ${row.chip}`}>{row.label}</span>
              </dt>
              <dd className={styles.count}>{row.count}</dd>
            </div>
          ))}
        </dl>
      </div>
    </section>
  );
}
