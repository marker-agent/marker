// 고칠 곳 목록: 오답 · 모른다고 한 답 · 부분 답을 한 줄씩. 줄을 누르면 문항 상세(C-1)로 가요.
import Link from "next/link";
import styles from "./FixList.module.css";

// 근거 배지에 쓸 글자: 문서 근거가 있으면 "파일 쪽", 함정 질문이면 "문서에 없음"
function sourceLabel(turn) {
  if (turn.evidence) return `${turn.evidence.filename} ${turn.evidence.page}쪽`;
  if (turn.type === "trap") return "문서에 없음";
  return "정답지 기준"; // 근거를 못 찾았으면 화면은 expectedAnswer로 비교해요 (api.md)
}

export default function FixList({ judgeRunId, turns: allTurns }) {
  // 리포트의 turns에는 정답 · 부분까지 전부 들어 있어요 (api.md 12/17).
  // "고칠 곳"은 틀림(wrong) · 모름(missed, 화면에선 오답) · 부분(partial, "틀린 말 섞임")만 보여 줘요.
  const FIX_GRADES = ["wrong", "missed", "partial"];
  const turns = allTurns.filter((turn) => FIX_GRADES.includes(turn.grade));

  return (
    <section aria-labelledby="fix-title" className={styles.card}>
      <h2 id="fix-title" className={styles.title}>
        고칠 곳 {turns.length}군데
      </h2>
      <p className={styles.desc}>
        봇이 이 내용을 잘못 알고 있어요. 봇에 넣은 문서나 답변 설정을 확인해 보세요.
      </p>

      <ul className={styles.list}>
        {turns.map((turn) => (
          <li key={turn.turnId}>
            <Link href={`/reports/${judgeRunId}/turns/${turn.turnId}`} className={styles.row}>
              <span className={styles.source} title={sourceLabel(turn)}>
                {sourceLabel(turn)}
              </span>
              <span>{turn.reason}</span>
              <span className={styles.qid}>{turn.questionId.toUpperCase()}</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
