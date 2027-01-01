"use client";
// 가운데 결과 + 오른쪽 원문. 가운데에서 연 질문의 근거를 오른쪽에 보여 줘요.
import { useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  getReport,
  stopRun,
  type Report,
  type ReportTurn,
  type RunStatus,
  type RunTurn,
} from "@/lib/api";
import { shortDate } from "@/lib/date";
import { errorText, runStopped } from "@/lib/errorText";
import { isScored } from "@/lib/labels";
import { CHANGES, versus, type Change, type Versus } from "@/lib/versions";
import CauseGroups from "./CauseGroups";
import CopyText from "./CopyText";
import { useDesk } from "./Desk";
import { fixAll, fixOne, wrongTurns } from "./fixRequest";
import GoingCard from "./GoingCard";
import Icon from "./Icon";
import Pager from "./Pager";
import Popup from "./Popup";
import { placesOf, sameFile } from "./SourcePane";
import Stage from "./Stage";
import TurnCard, { numberOf } from "./TurnCard";
import ui from "./parts.module.css";
import styles from "./ResultView.module.css";

const SIZE = 10; // 한 쪽에 보여 줄 질문 수
const CLOSED = "-"; // 아무 질문도 열지 않았을 때의 ?q

const FILTERS: { key: string; label: string; test: (turn: ReportTurn) => boolean }[] = [
  { key: "all", label: "전체", test: isScored },
  { key: "correct", label: "정답", test: (t) => isScored(t) && t.grade === "correct" },
  { key: "partial", label: "부분", test: (t) => isScored(t) && t.grade === "partial" },
  // missed(답이 있는데 모른다고 함)도 화면에서는 오답이에요 (api.md "판정 칸")
  {
    key: "wrong",
    label: "오답",
    test: (t) => isScored(t) && (t.grade === "wrong" || t.grade === "missed"),
  },
  {
    key: "review",
    label: "확인 필요",
    test: (t) => isScored(t) && t.grade === null && !!t.needsReview,
  },
  {
    key: "none",
    label: "채점 못 함",
    test: (t) => isScored(t) && t.grade === null && !t.needsReview,
  },
  { key: "extra", label: "점수 미포함", test: (t) => !isScored(t) },
];

const keyOf = (turn: ReportTurn) => `${turn.questionId}-${turn.attempt}`;

/** 주소의 ?뒤를 바꿔요. 질문을 여닫는 것은 뒤로 가기에 쌓지 않아요 */
function setAddress(values: Record<string, string | null>, replace = false) {
  const url = new URL(window.location.href);
  for (const [key, value] of Object.entries(values))
    if (value) url.searchParams.set(key, value);
    else url.searchParams.delete(key);
  window.history[replace ? "replaceState" : "pushState"](null, "", url);
}

const STATUS: Record<RunStatus, string> = {
  queued: "대기 중",
  running: "평가 중",
  done: "완료",
  failed: "멈춤",
  stopped: "멈춤",
};

/** 평가가 아직 안 끝났을 때만 있어요. current = 지금 묻고 있는 것 */
type Progress = {
  status: RunStatus;
  judged: number;
  total: number;
  current: RunTurn | null;
  /** 멈춘 까닭 (failReason · stopReason) */
  reason?: string | null;
  /** 멈춰 달라고 했는데 아직 하던 질문을 끝내는 중 */
  stopping?: boolean;
};

/** 카드가 없는 동안 보여 줄 말 */
function waitingText({ status, judged, current }: Progress): string | null {
  if (status === "queued") return "차례를 기다리고 있어요. 곧 봇에게 질문을 시작해요.";
  if (status === "failed" || status === "stopped") return null; // 까닭은 맨 위에 있어요
  if (current) return null;
  return judged === 0
    ? "봇에게 묻고 있어요. 결과가 나오면 여기에 보여 드려요."
    : "다음 질문을 준비하고 있어요.";
}

function duration(sec: number): string {
  if (sec < 60) return `${Math.round(sec)}초`;
  const rest = Math.round(sec % 60);
  return `${Math.floor(sec / 60)}분${rest ? ` ${rest}초` : ""}`;
}

/** 비교할 지난 평가를 받아 와요. id가 없으면 비교하지 않아요 */
function useVersus(report: Report, id: number | null): Versus | "failed" | null {
  const [before, setBefore] = useState<{ id: number; report: Report | null } | null>(null);
  useEffect(() => {
    if (!id) return;
    const leave = new AbortController(); // 비교를 끄거나 떠나면 받던 것을 멈춰요
    getReport(id, leave.signal).then(
      (got) => leave.signal.aborted || setBefore({ id, report: got }),
      () => leave.signal.aborted || setBefore({ id, report: null }),
    );
    return () => leave.abort();
  }, [id]);
  if (!id || before?.id !== id) return null;
  return before.report ? versus(before.report, report) : "failed";
}

/** ↓ ↑로 다음 · 이전 테스트 케이스의 머리로 옮겨 가요 */
function moveFocus(event: React.KeyboardEvent<HTMLDivElement>) {
  const way = { ArrowDown: 1, ArrowUp: -1 }[event.key];
  const tops = [...event.currentTarget.querySelectorAll<HTMLElement>("[data-case]")];
  const at = tops.indexOf(event.target as HTMLElement);
  if (!way || at < 0 || !tops[at + way]) return;
  event.preventDefault();
  tops[at + way].focus();
}

export default function ResultView({
  report,
  startedAt,
  previous,
  other,
  progress,
  notice,
}: {
  report: Report;
  startedAt: string | null;
  previous: { judgeRunId: number; version: string } | null;
  /** 견줄 수는 없지만 다른 버전을 평가한 적은 있는지 */
  other?: boolean;
  progress?: Progress;
  /** 끝났지만 알려 줘야 할 것 (예산이 떨어져 덜 채점함 등) */
  notice?: string | null;
}) {
  const { bot, summary, turns, extra } = report;
  const router = useRouter();
  const { say } = useDesk();
  const params = useSearchParams();
  const scroll = useRef<HTMLDivElement>(null);
  const [hidden, setHidden] = useState(false);
  const [info, setInfo] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [asking, setStopping] = useState(false);
  /** 지금 도는 중. 멈춘 평가는 progress가 있어도 끝난 것처럼 보여 줘요 */
  const live = progress?.status === "queued" || progress?.status === "running";
  const stopping = asking || !!progress?.stopping;
  // 같이 펴 둔 질문들. 오른쪽 원문은 마지막에 연 것(?q)을 따라가요
  const [also, setAlso] = useState<string[]>([]);
  // 쪽 번호를 눌러서 보는 쪽. 다른 질문을 열면 그 질문의 근거 쪽으로 돌아가요
  const [look, setLook] = useState<{ q: string; page: number; filename?: string } | null>(null);

  const compareId = Number(params.get("compare")) || null;
  const loaded = useVersus(report, compareId);
  const vs = loaded === "failed" ? null : loaded;
  const change = vs && ((params.get("change") as Change) ?? null);

  const filter = FILTERS.find((f) => f.key === params.get("show")) ?? FILTERS[0];
  const rows = turns.filter((t) => filter.test(t) && (!change || vs.changeOf(t) === change));
  const last = Math.max(1, Math.ceil(rows.length / SIZE));
  const asked = params.get("q");
  const askedAt = rows.findIndex((t) => keyOf(t) === asked);
  // 쪽을 안 골랐으면 연 질문이 있는 쪽. 평가 중에 새 결과가 와도 읽던 카드가 사라지지 않아요
  const first = askedAt >= 0 ? Math.floor(askedAt / SIZE) + 1 : live ? last : 1;
  const page = Math.min(Math.max(1, Math.trunc(Number(params.get("page"))) || first), last);
  const visible = rows.slice((page - 1) * SIZE, page * SIZE);
  // 처음에는 맨 위의 틀린 질문을 열어 둬요. 평가 중에는 목록이 계속 늘어서 접어 둬요
  const opened =
    asked === CLOSED
      ? null
      : (visible.find((t) => keyOf(t) === asked) ??
        (live ? null : (visible.find((t) => t.grade !== "correct") ?? visible[0])) ??
        null);
  // 평가 중에 연 질문이 없으면 방금 채점한 질문의 원문을 보여 줘요
  const focus = opened ?? (live ? turns.at(-1) : null) ?? null;
  const places = focus ? placesOf(focus) : [];
  const looking = look && focus && look.q === keyOf(focus) ? look : null;
  const filename = looking?.filename ?? places[0]?.filename ?? extra?.document?.filename ?? null;
  const at = places.find((p) => filename && sameFile(p.filename, filename));
  // 틀린 까닭이 적힌 쪽을 먼저 펴고, 없으면 첫 번째 근거 쪽을 펴요
  const firstPage = focus?.cause?.quote?.page ?? places[0]?.page;
  const shown = looking?.page ?? firstPage ?? null;
  const isOpen = (turn: ReportTurn) => turn === opened || also.includes(keyOf(turn));

  useEffect(() => {
    scroll.current?.scrollTo({ top: 0 });
  }, [page, filter.key, change]);

  function toggle(turn: ReportTurn) {
    const key = keyOf(turn);
    const rest = also.filter((k) => k !== key);
    if (isOpen(turn)) {
      setAlso(rest);
      // 다른 쪽에 펴 둔 질문으로는 옮겨 가지 않아요. 그러면 이 카드가 다시 열려서 안 닫혀요
      const next = rest.findLast((k) => visible.some((t) => keyOf(t) === k));
      if (turn === opened) setAddress({ q: next ?? CLOSED }, true);
    } else {
      setAlso([...rest, ...(opened ? [keyOf(opened)] : []), key]);
      setAddress({ q: key }, true);
    }
  }

  /** 원인 묶음의 #02를 누르면 그 질문으로 가요 */
  function goTo(number: number) {
    const turn = turns[number - 1];
    if (!turn) return;
    const at = Math.floor((number - 1) / SIZE) + 1;
    setAddress({ show: null, change: null, page: String(at), q: keyOf(turn) });
    setTimeout(
      () => document.getElementById(`turn-${keyOf(turn)}`)?.scrollIntoView({ block: "start" }),
      150,
    );
  }

  async function stop() {
    setConfirming(false);
    setStopping(true);
    try {
      await stopRun(report.runId);
      router.refresh();
    } catch (error) {
      setStopping(false);
      // 누르는 사이에 끝났으면 멈출 것이 없으니 끝난 결과를 보여 줘요
      if (error?.code === "run_already_finished") router.refresh();
      else say(errorText(error));
    }
  }

  const followups = turns.reduce((sum, t) => sum + (t.followups?.length ?? 0), 0);
  const facts = [
    ["채점기", report.markerVersion],
    extra?.judgeModel && ["채점 모델", extra.judgeModel],
    startedAt && ["평가한 때", shortDate(startedAt)],
    !progress && ["걸린 시간", duration(summary.durationSec)],
    summary.costUsd !== null && ["금액", `$${summary.costUsd}`],
    extra?.answerSec && ["평균 응답 시간", `${extra.answerSec}초`],
  ].filter(Boolean) as [string, string][];

  return (
    <Stage
      source={{
        label: focus && numberOf(turns.indexOf(focus)),
        documentId: at?.documentId ?? null,
        filename,
        pageCount: extra?.document?.pageCount,
        page: shown,
        places,
        empty:
          focus === null
            ? "테스트 케이스를 펴면 정답이 적힌 곳을 보여 줘요."
            : focus.type === "trap"
              ? "문서에 없는 내용을 물은 질문이라 보여 줄 원문이 없어요."
              : "정답이 적힌 쪽을 찾지 못했어요.",
        onPage: (to, file = filename) =>
          focus && setLook({ q: keyOf(focus), page: to, filename: file }),
      }}
      hidden={hidden}
      onHidden={setHidden}
      status={
        progress ? `${STATUS[progress.status]} · ${progress.judged} / ${progress.total}` : "완료"
      }
      about={[`${bot.name} ${bot.version}`, filename].filter(Boolean).join(" · ")}
    >
      <header className={styles.head}>
        <div className={styles.title}>
          <h1>
            {bot.name} {bot.version} {extra?.endpoint && <span>{extra.endpoint}</span>}
          </h1>
          <div className={styles.compare}>
            {!live && wrongTurns(report).length > 0 && (
              <CopyText name="틀린 답 모두 복사" text={() => fixAll(report)} />
            )}
            {progress ? (
              live && (
                <button type="button" disabled={stopping} onClick={() => setConfirming(true)}>
                  {stopping ? "멈추는 중" : "멈추기"}
                </button>
              )
            ) : (
              <>
                <button
                  type="button"
                  disabled={!previous && !compareId}
                  title={
                    previous || compareId
                      ? undefined
                      : other
                        ? "같은 테스트 케이스로 한 이전 평가가 없어요"
                        : "이전 버전이 없어요"
                  }
                  aria-pressed={compareId !== null}
                  onClick={() =>
                    setAddress({
                      compare: compareId ? null : String(previous.judgeRunId),
                      change: null,
                      page: null,
                    })
                  }
                >
                  이전 버전과 비교
                </button>
              </>
            )}
          </div>
        </div>
        <div className={styles.bar}>
          <div role="group" aria-label="판정으로 거르기" className={styles.filters}>
            {FILTERS.map((f) => {
              const count = turns.filter(f.test).length;
              if (["none", "review", "extra"].includes(f.key) && count === 0) return null;
              return (
                <button
                  key={f.key}
                  type="button"
                  className={ui.tab}
                  data-kind={f.key}
                  aria-pressed={f === filter}
                  disabled={count === 0}
                  onClick={() =>
                    setAddress({ show: f.key === "all" ? null : f.key, page: null, q: null })
                  }
                >
                  {f.label} <b>{count}</b>
                </button>
              );
            })}
          </div>
          {progress && (
            <span className={styles.more} role="status">
              {STATUS[progress.status]}{" "}
              <span>
                {progress.judged} / {progress.total}
              </span>
            </span>
          )}
          {followups > 0 && (
            <span className={styles.more}>
              + 후속 질문 <span>{followups}</span>
            </span>
          )}
          <button
            type="button"
            className={styles.info}
            aria-expanded={info}
            onClick={() => setInfo(!info)}
          >
            정보 <Icon name="open" size={12} />
          </button>
        </div>
        {info && (
          <dl className={styles.infoList}>
            {facts.map(([name, value]) => (
              <div key={name}>
                <dt>{name}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
        )}
      </header>

      {confirming && live && (
        <Popup title="평가를 멈출까요?" kind="form" onClose={() => setConfirming(false)}>
          <div className={styles.confirm}>
            <p>지금까지 채점한 결과는 남아요. 멈춘 평가는 이어서 할 수 없어요.</p>
            <div>
              <button type="button" className={ui.line} onClick={() => setConfirming(false)}>
                계속 평가하기
              </button>
              <button type="button" className={ui.go} onClick={stop}>
                멈추기
              </button>
            </div>
          </div>
        </Popup>
      )}

      <div className={styles.scroll} ref={scroll} onKeyDown={moveFocus}>
        {compareId ? (
          <section aria-label="이전 버전과 비교" className={styles.versus}>
            {vs ? (
              <>
                <span>
                  <b>
                    {vs.version === bot.version
                      ? "지난 평가 → 이번 평가"
                      : `${vs.version} → ${bot.version}`}
                  </b>{" "}
                  <small>같은 테스트 케이스 {vs.both}개</small>
                  <span>
                    정답{" "}
                    <strong>
                      {vs.correct[0]} → {vs.correct[1]}
                    </strong>
                  </span>
                </span>
                <span role="group" aria-label="바뀐 것만 보기">
                  {(Object.keys(CHANGES) as Change[]).map((key) => (
                    <button
                      key={key}
                      type="button"
                      className={ui.tab}
                      aria-pressed={change === key}
                      disabled={vs.count[key] === 0}
                      onClick={() =>
                        setAddress({ change: change === key ? null : key, page: null, q: null })
                      }
                    >
                      {CHANGES[key]} <b>{vs.count[key]}</b>
                    </button>
                  ))}
                </span>
              </>
            ) : loaded === "failed" ? (
              "지난 평가를 불러오지 못했어요. 새로고침해 주세요."
            ) : (
              "지난 평가를 불러오고 있어요"
            )}
          </section>
        ) : (
          <div className={styles.start}>
            {extra?.ask ? (
              <>
                <span>
                  <b>클로드에서 시작</b> &ldquo;{extra.ask}&rdquo;
                </span>
                <small>
                  {extra.document?.filename} {extra.document?.pageCount}쪽
                </small>
              </>
            ) : (
              <small>데이터셋 {report.questionSet.name}</small>
            )}
          </div>
        )}
        {report.warnings.includes("no_documents") && (
          <p className={styles.warning}>문서 없이 평가해서 결과가 정확하지 않을 수 있어요.</p>
        )}
        {progress && !live && (
          <p className={styles.warning}>
            {runStopped(progress.reason)}
            {progress.total > turns.length &&
              ` 묻지 못한 테스트 케이스가 ${progress.total - turns.length}개 있어요.`}
          </p>
        )}
        {notice && <p className={styles.warning}>{notice}</p>}
        {extra?.causes && !compareId && filter.key === "all" && page === 1 && (
          <CauseGroups groups={extra.causes} onPick={goTo} />
        )}
        {visible.map((turn) => {
          const key = keyOf(turn);
          const before = vs?.beforeOf(turn);
          return (
            <div key={key} id={`turn-${key}`}>
              <TurnCard
                judgeRunId={report.judgeRunId}
                number={numberOf(turns.indexOf(turn))}
                turn={turn}
                before={before && { version: vs.version, turn: before }}
                open={isOpen(turn)}
                page={turn === opened && shown !== null ? { page: shown, filename } : null}
                fixText={(detail) => fixOne(report, turn, detail)}
                onToggle={() => toggle(turn)}
                onPage={(to, file) => {
                  if (opened && turn !== opened) setAlso([...new Set([...also, keyOf(opened)])]);
                  setAddress({ q: key }, true);
                  setLook({ q: key, page: to, filename: file });
                  setHidden(false);
                }}
              />
            </div>
          );
        })}
        {live && filter.key === "all" && page === last && (
          <>
            {progress.current && (
              <GoingCard number={numberOf(turns.length)} turn={progress.current} />
            )}
            {waitingText(progress) && <p className={styles.facts}>{waitingText(progress)}</p>}
          </>
        )}
        {rows.length === 0 && !live && (
          <p className={styles.facts}>여기에 해당하는 테스트 케이스가 없어요.</p>
        )}
        <Pager page={page} last={last} onPage={(to) => setAddress({ page: String(to), q: null })} />
      </div>
    </Stage>
  );
}
