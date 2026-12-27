"use client";
// 문항별 결과 표. 거르기를 바꾸면 주소(?show=…)가 바뀌어서 뒤로가기와 링크 공유가 돼요.
import { PageLink } from "@/components/PageSwap";
import { useSearchParams } from "next/navigation";
import { rememberSpot, useReturnToSpot } from "./BackLink";
import type { ReportTurn } from "@/lib/api";
import { FIXES, isFixKey, needsFix, sourceLabel, tagsOf } from "@/lib/labels";
import GradeChip, { Tag } from "./GradeChip";
import { setQuery, useFind, usePages } from "./LongList";
import Highlighted from "./Highlighted";
import ui from "./ui.module.css";
import styles from "./TurnTable.module.css";

export const LIST_ID = "turns";

/** 표에 무엇을 보여 줄지 주소에 적어요. 서버를 다시 부르지 않아요 */
export const showTurns = (key: string) => setQuery({ show: key });

const FILTERS: { key: string; label: string; test: (turn: ReportTurn) => boolean }[] = [
  { key: "fix", label: "고칠 답", test: needsFix },
  { key: "wrong", label: "오답", test: (t) => t.grade === "wrong" || t.grade === "missed" },
  { key: "partial", label: "부분", test: (t) => t.grade === "partial" },
  { key: "correct", label: "정답", test: (t) => t.grade === "correct" },
  { key: "none", label: "채점 못 함", test: (t) => t.grade === null },
  { key: "all", label: "전체", test: () => true },
];

export default function TurnTable({
  judgeRunId,
  turns,
}: {
  judgeRunId: number;
  turns: ReportTurn[];
}) {
  useReturnToSpot(`/reports/${judgeRunId}`);
  const show = useSearchParams().get("show");
  // "부분"은 위 거르기와 고칠 점 카드가 같은 답이라 거르기 버튼 하나로 충분해요
  const fixKey = isFixKey(show) && show !== "partial" ? show : null;
  const filter =
    FILTERS.find((f) => f.key === show) ??
    // 고칠 답이 없으면 빈 표 대신 전체를 보여 줘요
    FILTERS.find((f) => f.key === (turns.some(needsFix) ? "fix" : "all"));
  const rows = turns.filter(fixKey ? (t) => t.verdict === fixKey : filter.test);
  const { find, has } = useFind("질문", turns.length);
  const found = rows.filter((turn) => has(turn.question));
  const { visible, pager } = usePages(found, 20);

  return (
    <section id={LIST_ID} aria-label="문항별 결과" className={styles.card}>
      <div className={ui.bar}>
        <div role="group" aria-label="결과로 거르기" className={ui.filters}>
          {FILTERS.map((f) => {
            const count = turns.filter(f.test).length;
            if (f.key === "none" && count === 0) return null;
            return (
              <button
                key={f.key}
                type="button"
                aria-pressed={!fixKey && f === filter}
                onClick={() => showTurns(f.key)}
              >
                {f.label} {count}
              </button>
            );
          })}
          {fixKey && (
            <button
              type="button"
              aria-pressed="true"
              aria-label={`${FIXES[fixKey].name}만 보기 끄기`}
              onClick={() => showTurns("fix")}
            >
              {FIXES[fixKey].name} {rows.length} ×
            </button>
          )}
        </div>
        <div className={ui.barEnd}>
          {find || <span className={ui.note}>질문을 누르면 왜 틀렸는지 볼 수 있어요</span>}
        </div>
      </div>

      <div className={styles.scroll}>
        <table className={styles.table}>
          <thead>
            <tr>
              <th scope="col">질문</th>
              <th scope="col">봇 답</th>
              <th scope="col">결과</th>
              <th scope="col">답이 적힌 곳</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((turn) => (
              <tr key={`${turn.questionId}-${turn.attempt}`}>
                <td>
                  {/* 봇이 답하지 않은 질문은 turnId가 없어서 자세히 볼 화면도 없어요 */}
                  {turn.turnId === null ? (
                    turn.question
                  ) : (
                    <PageLink
                      href={`/reports/${judgeRunId}/turns/${turn.turnId}`}
                      className={styles.link}
                      onClick={rememberSpot}
                    >
                      {turn.question}
                    </PageLink>
                  )}
                </td>
                <td>
                  <span className={styles.clip}>
                    {turn.answer === null ? (
                      "–"
                    ) : (
                      <Highlighted text={turn.answer} highlights={turn.highlights} />
                    )}
                  </span>
                </td>
                <td>
                  <GradeChip turn={turn} />
                  {needsFix(turn) && turn.reason && (
                    <span className={styles.reason}>{turn.reason}</span>
                  )}
                  {tagsOf(turn.verdict, turn.cautions).map((tag) => (
                    <div key={tag.name} className={styles.tag}>
                      <Tag>{tag.name}</Tag>
                    </div>
                  ))}
                </td>
                <td className={styles.source}>{sourceLabel(turn)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {found.length === 0 && <p className={styles.empty}>여기에 해당하는 답이 없어요.</p>}
      </div>
      {pager}
    </section>
  );
}
