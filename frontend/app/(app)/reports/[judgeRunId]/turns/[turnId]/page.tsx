// C-1. 문항 상세 (주소 /reports/7/turns/41): 왜 틀렸는지, 문서에는 뭐라고 적혀 있는지
import { PageLink } from "@/components/PageSwap";
import { getTurn } from "@/lib/api";
import { TYPE_NAMES, needsFix, sourceLabel, tagsOf } from "@/lib/labels";
import { orNotFound } from "@/lib/orNotFound";
import GradeChip, { Tag } from "@/components/GradeChip";
import Highlighted from "@/components/Highlighted";
import ui from "@/components/ui.module.css";
import styles from "./page.module.css";

// 질문 앞에 붙는 이름. 첫 질문(null)은 그냥 "질문"
const ASK_NAMES = { clarify: "봇이 되물어서 알려 준 말", followup: "한 번 더 물어본 말" };

export const metadata = { title: "답 자세히 보기 · MARKER" };

export default async function TurnPage({ params }) {
  const { judgeRunId, turnId } = await params;
  const turn = await orNotFound(getTurn(Number(judgeRunId), Number(turnId)));
  const tags = tagsOf(turn.verdict, turn.cautions);

  return (
    <>
      <header>
        <PageLink href={`/reports/${judgeRunId}`}>← 채점 리포트로</PageLink>
        <h1 className={styles.question}>{turn.question}</h1>
        <p className={styles.result}>
          <GradeChip turn={turn} />
          {turn.reason && <span>{turn.reason}</span>}
        </p>
      </header>

      <div className={styles.two}>
        <section aria-labelledby="talk-title" className={styles.card}>
          <h2 id="talk-title">나눈 대화</h2>
          <ol className={styles.talk}>
            {turn.conversation.map((line) => (
              <li key={line.seq}>
                <p className={styles.ask}>
                  <small>{line.kind ? ASK_NAMES[line.kind] : "질문"}</small>
                  {line.prompt}
                </p>
                <p className={styles.answer}>
                  <small>봇 답</small>
                  {/* 형광펜 위치는 채점한 답(turn.answer) 기준이라, 같은 글일 때만 칠해요 */}
                  {line.answer === null ? (
                    "답을 받지 못했어요"
                  ) : (
                    <Highlighted
                      text={line.answer}
                      highlights={line.answer === turn.answer ? turn.highlights : []}
                    />
                  )}
                </p>
              </li>
            ))}
          </ol>
        </section>

        <section aria-labelledby="doc-title" className={styles.card}>
          <h2 id="doc-title">{turn.evidence ? "문서에는 이렇게 적혀 있어요" : "맞는 답"}</h2>
          {turn.evidence ? (
            <blockquote className={styles.quote}>
              {turn.evidence.text}
              <footer>{sourceLabel(turn)}</footer>
            </blockquote>
          ) : (
            <p className={styles.quote}>
              {turn.expectedAnswer ??
                (turn.type === "trap"
                  ? "문서에 이 내용이 없어요. 모른다고 해야 맞아요."
                  : "비교할 정답을 찾지 못했어요.")}
            </p>
          )}

          {needsFix(turn) && turn.missingPoints.length > 0 && (
            <>
              <h2>빠진 것</h2>
              <ul>
                {turn.missingPoints.map((point) => (
                  <li key={point}>{point}</li>
                ))}
              </ul>
            </>
          )}

          {tags.map((tag) => (
            <p key={tag.name}>
              <Tag>{tag.name}</Tag> {tag.note} <span className={ui.note}>(점수와 따로예요)</span>
            </p>
          ))}

          <p className={ui.note}>질문 종류: {TYPE_NAMES[turn.type]}</p>
        </section>
      </div>
    </>
  );
}
