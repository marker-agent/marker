"use client";
// 트레이스: 카드에서 뺀 것 전부를 일어난 순서대로. 카드에 이미 나온 질문과 응답은 또 적지 않아요.
import { Fragment, type ReactNode } from "react";
import type { Cause, ReportTurn, TurnDetail } from "@/lib/api";
import PageButton, { type OnPage } from "./PageButton";
import Pen from "./Pen";
import SeenPages from "./SeenPages";
import type { Spot } from "./SourcePane";
import styles from "./Trace.module.css";

const ASK_NAMES = { clarify: "되물음에 답함", followup: "후속 질문" };

/** 에이전트가 조사한 순서를 읽기 쉬운 말로 */
function stepName({ action, input }: { action: string; input: string }): string {
  if (action === "search_source") return `원문 찾기 "${input}"`;
  if (action === "open_page") return `${input} 열기`;
  if (action === "view_bot_sources") return "봇이 본 글 확인";
  if (action === "reask_with_gold") return "정답 원문을 주고 다시 묻기";
  return action;
}

/** 원인을 무엇으로 찾았는지 */
function howFound({ sure, by }: Cause): string {
  if (sure) return "코드 비교로 확인";
  return by === "code" ? "코드 비교로 추정" : "에이전트가 조사";
}

type Row = [name: string, content: ReactNode];

export default function Trace({
  turn,
  detail,
  cause,
  reason,
  more,
  answers,
  here,
  onPage,
}: {
  turn: ReportTurn;
  detail: TurnDetail | "failed" | null;
  cause: Cause | null;
  /** 카드에 안 보인 판정 근거 */
  reason: string | null;
  /** 카드에 안 보인 나머지 원인 설명 */
  more: string | null;
  answers: Spot[];
  here: { page: number; filename: string | null } | null;
  onPage: OnPage;
}) {
  const loaded = detail === "failed" ? null : detail;

  const asked: Row[] = [];
  if (detail === "failed") asked.push(["봇 기록", "불러오지 못했어요. 접었다가 다시 펴 주세요."]);
  for (const line of loaded?.conversation ?? []) {
    if (line.prompt !== turn.question)
      asked.push([line.kind ? ASK_NAMES[line.kind] : "질문", line.prompt]);
    if (line.answer !== turn.answer) asked.push(["봇", line.answer ?? "답을 받지 못했어요"]);
  }
  if (loaded?.botSources.length)
    asked.push([
      "봇 참조 쪽",
      <SeenPages
        key="seen"
        sources={loaded.botSources}
        answers={answers}
        here={here}
        onPage={onPage}
      />,
    ]);

  const looked: Row[] = cause
    ? [
        ["방법", howFound(cause)],
        // 결론은 카드의 원인과 같은 말이라 찾아본 것만 적어요
        ...(cause.steps ?? [])
          .filter((step) => step.action !== "finish")
          .map((step, i): Row => [i ? "" : "순서", `${stepName(step)} · ${step.result}`]),
      ]
    : [];
  if (cause?.quote) {
    const { text, page } = cause.quote;
    looked.push([
      "증거 문장",
      <Fragment key="quote">
        <Pen text={text} marks={[{ start: 0, end: text.length }]} color="hit" />
        {page !== null && <PageButton page={page} onPage={onPage} />}
      </Fragment>,
    ]);
  }
  if (more) looked.push(["설명", more]);

  const parts = (
    [
      ["봇 질의", asked],
      ["판정", reason ? [["판정 근거", reason]] : []],
      ["원인 조사", looked],
    ] as [string, Row[]][]
  ).filter(([, rows]) => rows.length > 0);

  return (
    <div className={styles.trace}>
      <ol>
        {parts.map(([title, rows], n) => (
          <li key={title}>
            <b>
              {n + 1}. {title}
            </b>
            <dl>
              {rows.map(([name, content], i) => (
                <div key={i}>
                  <dt>{name}</dt>
                  <dd>{content}</dd>
                </div>
              ))}
            </dl>
          </li>
        ))}
      </ol>
    </div>
  );
}
