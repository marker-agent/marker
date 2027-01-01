// 지금 묻고 있는 테스트 케이스. 채점이 끝나면 보통 카드(TurnCard)로 바뀌어요.
import type { RunTurn } from "@/lib/api";
import styles from "./GoingCard.module.css";
import card from "./TurnCard.module.css";

export default function GoingCard({ number, turn }: { number: string; turn: RunTurn }) {
  // 서버는 답을 기다리는지 채점하는지만 알려 줘요 (answer가 null이면 기다리는 중)
  const doing = turn.answer === null ? "봇 응답 대기 중" : "판정 중";
  return (
    <article className={card.card} data-open="true">
      <div className={`${card.top} ${styles.top}`}>
        <span className={card.number}>{number}</span>
        <span className={card.grade} data-kind="none">
          …
        </span>
        <span className={card.what}>
          <b>{turn.question}</b>
        </span>
      </div>
      <p className={styles.body}>
        <span className={styles.going}>{doing}</span>
      </p>
    </article>
  );
}
