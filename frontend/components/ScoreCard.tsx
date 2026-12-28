// 한눈에 보기: 한 문장 요약 + 정답 · 부분 · 오답 막대.
// 숫자는 서버가 준 것을 그대로 보여 줘요. 오답만 wrong + missed로 더해요 (api.md 리포트).
import type { ReportSummary } from "@/lib/api";
import styles from "./ScoreCard.module.css";

export default function ScoreCard({ summary }: { summary: ReportSummary }) {
  const { judged, correct, partial, wrong, missed } = summary;
  const wrongTotal = wrong + missed;
  const fixTotal = wrongTotal + partial;
  const left = summary.judgeFailed + summary.notJudged + summary.excluded; // 점수에서 뺀 질문

  const rows = [
    { label: "정답", count: correct, desc: "문서와 맞아요", bar: styles.correct },
    { label: "부분", count: partial, desc: "맞지만 빠진 말이 있어요", bar: styles.partial },
    { label: "오답", count: wrongTotal, desc: "틀렸거나 모른다고 했어요", bar: styles.wrong },
  ];

  if (judged === 0)
    return (
      <section aria-label="한눈에 보기" className={styles.card}>
        <p className={styles.big}>질문 {summary.total}개를 모두 채점하지 못했어요.</p>
        <p className={styles.note}>봇이 켜져 있는지, 시험지에 정답이 있는지 확인해 주세요.</p>
      </section>
    );

  return (
    <section aria-label="한눈에 보기" className={styles.card}>
      <p className={styles.big}>
        질문 {judged}개 중 {correct}개를 맞게 답했어요.
        <br />
        {fixTotal > 0 ? `고칠 답은 ${fixTotal}개예요.` : "고칠 답이 없어요."}
      </p>

      <div aria-hidden="true" className={styles.bar}>
        {rows
          .filter((row) => row.count > 0)
          .map((row) => (
            <div key={row.label} className={row.bar} style={{ flexGrow: row.count }} />
          ))}
      </div>

      <ul className={styles.legend}>
        {rows.map((row) => (
          <li key={row.label}>
            <span aria-hidden="true" className={`${styles.dot} ${row.bar}`} />
            {row.label} <b>{row.count}</b> {row.desc}
          </li>
        ))}
      </ul>

      {left > 0 && (
        <p className={styles.note}>
          질문 {summary.total}개 중 {left}개는 채점하지 못해서 뺐어요.
        </p>
      )}
    </section>
  );
}
