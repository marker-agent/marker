"use client";
// 왼쪽: 새 평가 + 봇별 평가 기록 + 설정 · 계정. 지금 주소를 알아야 해서 브라우저에서 그려요.
import { useState } from "react";
import { useParams, usePathname } from "next/navigation";
import { PageLink, useGoing } from "@/components/PageSwap";
import Logo from "@/components/Logo";
import type { JudgeRun } from "@/lib/api";
import { shortDay } from "@/lib/date";
import { byBot, byVersion, latestDone, percent } from "@/lib/runs";
import { useDesk } from "./Desk";
import Icon from "./Icon";
import { scaleNow } from "./look";
import Splitter from "./Splitter";
import styles from "./SideRuns.module.css";

const FIRST = 3; // 버전마다 처음에 보여 줄 기록 수
const OPEN_VERSIONS = 2; // 봇마다 처음에 펼쳐 둘 버전 수 (높은 버전부터)
const OPEN_BOTS = 5; // 처음에 펼쳐 둘 봇 수
const FAKE = process.env.NEXT_PUBLIC_USE_FAKE === "true";

const hrefOf = (run: JudgeRun) =>
  run.status === "done" ? `/reports/${run.judgeRunId}` : `/runs/${run.runId}`;

const isLive = (run: JudgeRun) => run.status === "running" || run.status === "queued";

function result(run: JudgeRun): string {
  if (run.status === "failed" || run.status === "stopped") return "멈춤";
  if (run.status !== "done" && run.autoQuestionSet) return `${run.judged}개`;
  if (run.status !== "done") return `${run.judged}/${run.total}`;
  // 서버가 맞은 개수를 안 주면 정답률과 채점한 수를 보여 줘요
  return run.correct === undefined
    ? `${percent(run.correctRate)} · ${run.judged}개`
    : `${run.correct}/${run.total}`;
}

type BotProps = { name: string; runs: JudgeRun[]; here: string | null; open: boolean };

/** 봇 아래의 버전 한 줄과 그 버전으로 한 평가들 */
function Version({ name, runs, here, open }: BotProps) {
  const at = runs.findIndex((run) => hrefOf(run) === here);
  const [all, setAll] = useState(false);
  const shown = all ? runs : runs.slice(0, Math.max(FIRST, at + 1));
  return (
    <details open={open || at >= 0 || runs.some(isLive)} className={styles.version}>
      <summary title={name}>
        <Icon name="open" size={12} />
        <b>{name}</b>
        <small>{runs.length}개</small>
      </summary>
      <ul>
        {shown.map((run) => (
          <li key={run.judgeRunId}>
            <PageLink
              href={hrefOf(run)}
              className={styles.run}
              aria-current={hrefOf(run) === here ? "page" : undefined}
              title={`${run.botVersion} · ${run.questionSetName} · ${run.total}개 중 ${run.judged}개 채점`}
            >
              {isLive(run) && <i className={styles.dot} role="img" aria-label="평가 중" />}
              <span className={styles.name}>{run.questionSetName}</span>
              <span>{result(run)}</span>
              <span className={styles.day}>
                {run.status === "running" ? "지금" : shortDay(run.startedAt)}
              </span>
            </PageLink>
          </li>
        ))}
        {shown.length < runs.length && (
          <li>
            <button type="button" className={styles.more} onClick={() => setAll(true)}>
              {runs.length - shown.length}개 더 보기
            </button>
          </li>
        )}
      </ul>
    </details>
  );
}

function Bot({ name, runs, here, open }: BotProps) {
  const on = runs.some((run) => hrefOf(run) === here);
  return (
    <div className={styles.group}>
      <details open={open || on} className={styles.bot}>
        <summary>
          <Icon name="open" size={12} />
          <span>{name}</span>
        </summary>
        <ul className={on ? styles.here : undefined}>
          {byVersion(runs).map((v, i) => (
            <li key={v.version}>
              <Version name={v.version} runs={v.runs} here={here} open={i < OPEN_VERSIONS} />
            </li>
          ))}
        </ul>
      </details>
      {/* 펼치는 줄 안에 링크를 두면 화면 낭독기가 못 읽어서, 밖에 두고 그 자리에 얹어요 */}
      <PageLink
        className={styles.plus}
        href={`/check?bot=${runs[0].botId}`}
        aria-label={`${name}으로 새 평가`}
        title="이 봇으로 새 평가"
      >
        <Icon name="add" size={15} />
      </PageLink>
    </div>
  );
}

export default function SideRuns({
  runs,
  closed,
  onClosed,
}: {
  runs: JudgeRun[] | null;
  closed: boolean;
  onClosed: (closed: boolean) => void;
}) {
  const { openSettings, openAddBot } = useDesk();
  const path = usePathname();
  const { judgeRunId, runId } = useParams<{ judgeRunId?: string; runId?: string }>();
  const [width, setWidth] = useState(300);
  const [listed, setListed] = useState(true);
  const latest = runs && latestDone(runs);
  // /reports는 가장 최근 결과를 보여 줘요
  const id = judgeRunId ?? (path === "/reports" ? latest?.judgeRunId : undefined);
  const here = useGoing() ?? (runId ? `/runs/${runId}` : id ? `/reports/${id}` : null);
  const fold = closed ? "메뉴 펴기" : "메뉴 접기";

  return (
    <>
      <aside
        className={`${styles.side} ${closed ? styles.closed : ""}`}
        style={{ "--side": `${width}px` } as React.CSSProperties}
      >
        <div className={styles.top}>
          <button
            type="button"
            className={styles.icon}
            aria-expanded={!closed}
            aria-label={fold}
            title={fold}
            onClick={() => onClosed(!closed)}
          >
            <Icon name="left" />
          </button>
          <PageLink href="/check" className={styles.logo} title="새 평가">
            <Logo />
          </PageLink>
        </div>

        <PageLink
          href="/check"
          className={styles.item}
          title="새 평가 (Ctrl+Shift+O)"
          aria-label="새 평가"
          aria-current={path === "/check" ? "page" : undefined}
        >
          <Icon name="add" />
          <span>새 평가</span>
        </PageLink>

        <div className={styles.head}>
          <h2>
            <button type="button" aria-expanded={listed} onClick={() => setListed(!listed)}>
              평가 기록 <Icon name="open" size={12} />
            </button>
          </h2>
          <button
            type="button"
            className={styles.icon}
            aria-label="봇 추가"
            title="봇 추가"
            onClick={() => openAddBot()}
          >
            <Icon name="bot" />
          </button>
        </div>
        <nav aria-label="평가 기록" className={styles.list}>
          {runs === null && <p>기록을 불러오지 못했어요. 새로고침해 주세요.</p>}
          {runs?.length === 0 && <p>아직 없어요</p>}
          {byBot((listed && runs) || []).map((bot, i) => (
            <Bot key={bot.name} {...bot} here={here} open={i < OPEN_BOTS} />
          ))}
        </nav>

        <div className={styles.end}>
          {/* 관리자 화면은 서버에 아직 없어서 예시 데이터로만 볼 수 있어요 */}
          {FAKE && (
            <PageLink
              href="/admin"
              className={styles.item}
              title="관리자"
              aria-label="관리자"
              aria-current={path === "/admin" ? "page" : undefined}
            >
              <Icon name="chart" />
              <span>관리자</span>
            </PageLink>
          )}
          <button
            type="button"
            className={styles.item}
            title="설정 (Ctrl+,)"
            aria-label="설정"
            onClick={() => openSettings()}
          >
            <Icon name="settings" />
            <span>설정</span>
          </button>
          {/* 로그인이 연결되면 진짜 이름을 보여 줘요 */}
          <div className={styles.account}>
            {FAKE && (
              <>
                <i aria-hidden="true">관</i>
                <span>예시 관리자</span>
              </>
            )}
            <PageLink href="/login">{FAKE ? "로그아웃" : "로그인"}</PageLink>
          </div>
        </div>
      </aside>
      {!closed && (
        <Splitter
          label="왼쪽 너비"
          value={width}
          min={220}
          max={420}
          step={20}
          grow={() => 1 / scaleNow()} // 화면을 줄이거나 키워 그려서, 마우스가 움직인 만큼 맞춰요
          onChange={setWidth}
        />
      )}
    </>
  );
}
