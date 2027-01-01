"use client";
// 테스트 케이스 하나. 접으면 질문만, 펴면 응답 · 정답 · 이유 한 줄. 나머지는 모두 트레이스 안에 있어요.
import { useEffect, useState } from "react";
import {
  canReport,
  getTurn,
  reportTurn,
  type Followup,
  type ReportTurn,
  type TurnDetail,
} from "@/lib/api";
import { errorText } from "@/lib/errorText";
import { CAUSES, FIX_PLACES, needsFix, rightAnswer, ungradedLabel } from "@/lib/labels";
import CopyText from "./CopyText";
import { useDesk } from "./Desk";
import Icon from "./Icon";
import PageButton, { type OnPage } from "./PageButton";
import Pen from "./Pen";
import { autoReport, setAutoReport } from "./reporting";
import { placesOf, spotsOf } from "./SourcePane";
import Trace from "./Trace";
import ui from "./parts.module.css";
import styles from "./TurnCard.module.css";

export const numberOf = (index: number) => `#${String(index + 1).padStart(2, "0")}`;

const GRADES = { correct: "정답", partial: "부분", wrong: "오답", missed: "오답" };

type Graded = Pick<ReportTurn, "grade"> & Partial<ReportTurn>;

function gradeName({ grade, needsReview, verdict, answer, excludedReason }: Graded): string {
  if (grade) return GRADES[grade];
  return needsReview
    ? "확인 필요"
    : ungradedLabel({ grade: null, verdict: verdict ?? null, answer, excludedReason });
}

function Grade({ turn }: { turn: Graded }) {
  return (
    <span className={styles.grade} data-kind={turn.grade ?? "none"}>
      {gradeName(turn)}
    </span>
  );
}

/** 첫 문장만. 카드에는 이것만 보이고 나머지는 트레이스에 있어요 */
const lead = (text: string) => text.match(/^[\s\S]*?[.!?](?=\s|$)/)?.[0] ?? text;

/** 연 질문의 대화와 봇이 본 쪽은 따로 가져와요 */
function useDetail(judgeRunId: number, turnId: number | null, open: boolean) {
  const [detail, setDetail] = useState<TurnDetail | "failed" | null>(null);
  useEffect(() => {
    if (!open || turnId === null) return;
    const leave = new AbortController(); // 접거나 떠나면 받던 것을 멈춰요
    getTurn(judgeRunId, turnId, leave.signal).then(
      (got) => leave.signal.aborted || setDetail(got),
      () => leave.signal.aborted || setDetail("failed"),
    );
    return () => leave.abort();
  }, [judgeRunId, turnId, open]);
  return detail;
}

function FollowupRow({ item, number, onPage }: { item: Followup; number: string; onPage: OnPage }) {
  const [open, setOpen] = useState(false);
  return (
    <div className={styles.card} data-open={open}>
      <button
        type="button"
        className={`${styles.top} ${styles.small}`}
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        <span className={styles.number}>{number}</span>
        <Grade turn={item} />
        <span className={styles.what}>
          <b>{item.question}</b>
          <small>{item.why}</small>
        </span>
        <Icon name="open" size={13} />
      </button>
      {open && (
        <dl className={`${styles.rows} ${styles.inside}`}>
          <dt>응답</dt>
          <dd>
            <Pen text={item.answer} marks={item.highlights} color="miss" />
          </dd>
          <dt>정답</dt>
          <dd>
            {item.expectedAnswer}
            {item.page !== null && <PageButton page={item.page} onPage={onPage} />}
          </dd>
        </dl>
      )}
    </div>
  );
}

/** 오판정 신고. 처음에는 무엇을 보내는지 알리고 동의를 받아요 */
function useReportWrong(judgeRunId: number, turnId: number | null) {
  const { say } = useDesk();
  const [state, setState] = useState<"ask" | "sending" | "sent" | null>(null);
  async function send() {
    setState("sending");
    try {
      await reportTurn(judgeRunId, turnId);
      setState("sent");
      say("신고했어요. 고마워요");
    } catch (error) {
      say(errorText(error));
      setState(null);
    }
  }

  const button =
    state === "sent" ? (
      <span className={styles.sent}>신고됨 ✓</span>
    ) : (
      <button
        type="button"
        disabled={!canReport || turnId === null || state === "sending"}
        title={canReport ? undefined : "준비 중이에요"}
        aria-expanded={state === "ask"}
        onClick={() => (autoReport() ? send() : setState(state ? null : "ask"))}
      >
        오판정 신고
      </button>
    );
  const panel = state === "ask" && (
    <div role="group" aria-label="오판정 신고 동의" className={styles.agree}>
      <p>
        이 케이스의 질문, 응답, 근거 문장을 MARKER 팀에 보내요. 채점 오류를 고치는 데 써요.
        다음부터는 묻지 않고 바로 보내고, 설정 → 개인정보에서 끌 수 있어요.
      </p>
      <button type="button" className={ui.line} onClick={() => setState(null)}>
        취소
      </button>
      <button
        type="button"
        className={ui.go}
        autoFocus
        onClick={() => {
          setAutoReport(true);
          send();
        }}
      >
        동의하고 보내기
      </button>
    </div>
  );
  return { button, panel };
}

export default function TurnCard({
  judgeRunId,
  number,
  turn,
  before,
  open,
  page,
  fixText,
  onToggle,
  onPage,
}: {
  judgeRunId: number;
  number: string;
  turn: ReportTurn;
  /** 이전 버전과 비교할 때만 */
  before?: { version: string; turn: ReportTurn };
  open: boolean;
  /** 오른쪽 원문에 지금 보이는 쪽 */
  page: { page: number; filename: string | null } | null;
  /** 내 AI에게 붙여 넣을 수정 요청 글 */
  fixText: (detail: TurnDetail | null) => string;
  onToggle: () => void;
  onPage: OnPage;
}) {
  const detail = useDetail(judgeRunId, turn.turnId, open);
  const wrong = useReportWrong(judgeRunId, turn.turnId);
  const [trace, setTrace] = useState(false);
  const [unfolded, setUnfolded] = useState(true);
  const { answer } = turn;
  const cause = turn.grade === "correct" ? null : turn.cause; // 판정이 정답으로 바뀌면 옛 원인은 안 보여요
  const brief = cause && (cause.brief ?? lead(cause.reason));
  const missing = turn.missingPoints ?? []; // 부분 답이면 이유 대신 빠진 내용을 보여 줘요
  // 카드에 안 보인 나머지 설명
  const more = cause && (missing.length ? cause.reason : cause.reason.replace(brief, "").trim());
  const places = placesOf(turn);
  const spots = spotsOf(places);

  return (
    <div className={styles.turn}>
      <article className={styles.card} data-open={open}>
        <button
          type="button"
          className={styles.top}
          data-case
          aria-expanded={open}
          onClick={onToggle}
        >
          <span className={styles.number}>{number}</span>
          {before && gradeName(before.turn) !== gradeName(turn) && (
            <span className={styles.was}>{gradeName(before.turn)} →</span>
          )}
          <Grade turn={turn} />
          <span className={styles.what}>
            <b>{turn.question}</b>
          </span>
          {!open && turn.followups?.length > 0 && (
            <span className={styles.follow}>후속 {turn.followups.length}</span>
          )}
          <Icon name="open" size={13} />
        </button>

        {open && (
          <div className={styles.body}>
            <dl className={styles.rows}>
              <dt>응답</dt>
              <dd>
                {answer === null ? (
                  "답을 받지 못했어요"
                ) : (
                  <Pen text={answer} marks={turn.highlights} color="miss" />
                )}
              </dd>
              {before && (
                <>
                  <dt>{before.version} 응답</dt>
                  <dd className={styles.plain}>
                    {before.turn.answer === answer ? (
                      "위와 같아요"
                    ) : before.turn.answer === null ? (
                      "답을 받지 못했어요"
                    ) : (
                      <Pen text={before.turn.answer} marks={before.turn.highlights} color="miss" />
                    )}
                  </dd>
                </>
              )}
              <dt>정답</dt>
              <dd>
                {rightAnswer(turn)}
                {spots.map((spot) => (
                  <PageButton key={spot.name} {...spot} onPage={onPage} />
                ))}
              </dd>
              {/* 좁은 화면에는 오른쪽 원문 칸이 없어서 여기에 보여 줘요 */}
              {places.some((p) => p.quote) && (
                <>
                  <dt className={styles.narrow}>원문</dt>
                  <dd className={`${styles.narrow} ${styles.plain}`}>
                    {places.map(({ quote }) => (
                      <p key={quote}>
                        <Pen text={quote} marks={[{ start: 0, end: quote.length }]} color="hit" />
                      </p>
                    ))}
                  </dd>
                </>
              )}
              {turn.excludedReason && (
                <>
                  <dt>뺀 이유</dt>
                  <dd className={styles.plain}>{turn.excludedReason}</dd>
                </>
              )}
              {missing.length > 0 && (
                <>
                  <dt>빠진 내용</dt>
                  <dd className={styles.plain}>
                    {missing.map((point) => (
                      <p key={point}>{point}</p>
                    ))}
                  </dd>
                </>
              )}
              {cause ? (
                <>
                  <dt>원인</dt>
                  <dd className={styles.plain}>
                    <b>{CAUSES[cause.cause]}</b> <small>{cause.sure ? "확실" : "추정"}</small>
                    {missing.length === 0 && <p>{brief}</p>}
                  </dd>
                  {FIX_PLACES[cause.cause] && (
                    <>
                      <dt>고칠 곳</dt>
                      <dd className={styles.plain}>{FIX_PLACES[cause.cause]}</dd>
                    </>
                  )}
                </>
              ) : (
                missing.length === 0 &&
                turn.reason && (
                  <>
                    <dt>판정 근거</dt>
                    <dd className={styles.plain}>{turn.reason}</dd>
                  </>
                )
              )}
            </dl>

            <div className={styles.end}>
              <button type="button" aria-expanded={trace} onClick={() => setTrace(!trace)}>
                <span>트레이스</span>
                <Icon name="open" size={13} />
              </button>
              <div className={styles.extra}>
                {needsFix(turn) && (
                  <CopyText
                    name="수정 요청 복사"
                    disabled={detail === null && turn.turnId !== null} // 봇이 본 글을 받는 중
                    text={() => fixText(detail === "failed" ? null : detail)}
                  />
                )}
                {wrong.button}
              </div>
            </div>
            {wrong.panel}
            {trace && (
              <Trace
                turn={turn}
                detail={detail}
                cause={cause}
                reason={cause || missing.length > 0 ? turn.reason : null}
                more={more}
                answers={spots}
                here={page}
                onPage={onPage}
              />
            )}
          </div>
        )}
      </article>

      {open && turn.followups?.length > 0 && (
        <section aria-label="후속 질문" className={styles.followups}>
          <h2>
            <button type="button" aria-expanded={unfolded} onClick={() => setUnfolded(!unfolded)}>
              <Icon name="open" size={13} />
              후속 질문 {turn.followups.length} <small>점수 미포함</small>
            </button>
          </h2>
          {unfolded &&
            turn.followups.map((item, i) => (
              <FollowupRow
                key={item.question}
                item={item}
                number={`${number}-${i + 1}`}
                onPage={onPage}
              />
            ))}
        </section>
      )}
    </div>
  );
}
