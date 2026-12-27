"use client";
// 문항별 비교. 질문을 누르면 옆 칸이 열려 두 버전의 답과 문서 내용을 나란히 봐요.
import { useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import type { ChangedTurn, Report, ReportTurn } from "@/lib/api";
import { sourceLabel } from "@/lib/labels";
import Change from "./Change";
import GradeChip from "./GradeChip";
import { useFind, useMore } from "./LongList";
import Highlighted from "./Highlighted";
import ui from "./ui.module.css";
import styles from "./CompareTable.module.css";

type Row = { before: ReportTurn | null; after: ReportTurn; result: "better" | "worse" | "same" };

const FILTERS: { key: string; label: string; test: (row: Row) => boolean }[] = [
  { key: "changed", label: "달라진 것", test: (row) => row.result !== "same" },
  { key: "better", label: "좋아짐", test: (row) => row.result === "better" },
  { key: "worse", label: "나빠짐", test: (row) => row.result === "worse" },
  { key: "all", label: "전체", test: () => true },
];

type Props = { before: Report; after: Report; changed: ChangedTurn[] };

export default function CompareTable({ before, after, changed }: Props) {
  const show = useSearchParams().get("show");
  const filter = FILTERS.find((f) => f.key === show) ?? FILTERS[0];
  const dialog = useRef<HTMLDialogElement>(null);
  const [picked, setPicked] = useState<Row | null>(null);

  const all: Row[] = after.turns.map((turn) => ({
    after: turn,
    before:
      before.turns.find((t) => t.questionId === turn.questionId && t.attempt === turn.attempt) ??
      null,
    result: changed.find((c) => c.questionId === turn.questionId)?.result ?? "same",
  }));
  const { find, has, text } = useFind("질문", all.length);
  const rows = all.filter((row) => filter.test(row) && has(row.after.question));
  const { visible, more } = useMore(rows, 30, `${filter.key} ${text}`);

  function pickFilter(key: string) {
    const params = new URLSearchParams(window.location.search);
    params.set("show", key);
    window.history.pushState(null, "", `?${params}`);
  }

  return (
    <section aria-label="문항별 비교" className={ui.tableCard}>
      <div className={ui.tableTop}>
        <div role="group" aria-label="변화로 거르기" className={ui.filters}>
          {FILTERS.map((f) => (
            <button
              key={f.key}
              type="button"
              aria-pressed={f === filter}
              onClick={() => pickFilter(f.key)}
            >
              {f.label} {all.filter(f.test).length}
            </button>
          ))}
        </div>
        <span className={ui.note}>질문을 누르면 두 버전 답을 나란히 볼 수 있어요</span>
      </div>

      {find && <div className={ui.tableTop}>{find}</div>}

      <div className={ui.scroll}>
        <table className={`${ui.table} ${styles.table}`}>
          <thead>
            <tr>
              <th scope="col">질문</th>
              <th scope="col">지난 버전</th>
              <th scope="col">이번 버전</th>
              <th scope="col">변화</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((row) => (
              <tr key={`${row.after.questionId}-${row.after.attempt}`}>
                <td>
                  <button
                    type="button"
                    className={styles.open}
                    onClick={() => {
                      setPicked(row);
                      dialog.current?.showModal();
                    }}
                  >
                    {row.after.question}
                  </button>
                </td>
                <td>
                  <Answer turn={row.before} short />
                </td>
                <td>
                  <Answer turn={row.after} short />
                </td>
                <td>
                  <Change result={row.result} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {rows.length === 0 && <p className={ui.empty}>여기에 해당하는 질문이 없어요.</p>}
      </div>
      {more}

      {/* 바깥을 누르면 닫혀요. Esc와 포커스 되돌리기는 dialog가 알아서 해 줘요 */}
      <dialog
        ref={dialog}
        aria-label="두 버전 비교"
        className={styles.drawer}
        onClick={(event) => event.target === dialog.current && dialog.current.close()}
      >
        {picked && (
          <div className={styles.inner}>
            <div className={styles.head}>
              <b>두 버전 비교</b>
              <button type="button" aria-label="닫기" onClick={() => dialog.current?.close()}>
                ×
              </button>
            </div>
            <h2>{picked.after.question}</h2>
            <Change result={picked.result} />
            <div className={styles.pair}>
              <div className={styles.box}>
                <small>지난 버전</small>
                <Answer turn={picked.before} />
              </div>
              <div className={styles.box}>
                <small>이번 버전</small>
                <Answer turn={picked.after} />
              </div>
            </div>
            <div className={styles.doc}>
              <small>
                {picked.after.evidence
                  ? `문서에는 이렇게 적혀 있어요 · ${sourceLabel(picked.after)}`
                  : "맞는 답"}
              </small>
              {picked.after.evidence?.text ??
                picked.after.expectedAnswer ??
                (picked.after.type === "trap"
                  ? "문서에 이 내용이 없어요. 모른다고 해야 맞아요."
                  : "비교할 정답을 찾지 못했어요.")}
            </div>
          </div>
        )}
      </dialog>
    </section>
  );
}

/** short: 표 안에서는 두 줄까지만, 옆 칸에서는 이유까지 다 보여 줘요 */
function Answer({ turn, short }: { turn: ReportTurn | null; short?: boolean }) {
  if (!turn) return <span className={ui.note}>이 버전에는 없는 질문</span>;
  return (
    <>
      <GradeChip turn={turn} />
      <p className={short ? styles.short : styles.full}>
        {turn.answer === null ? (
          "답을 받지 못했어요"
        ) : (
          <Highlighted text={turn.answer} highlights={turn.highlights} />
        )}
      </p>
      {!short && turn.reason && <span className={ui.sub}>{turn.reason}</span>}
    </>
  );
}
