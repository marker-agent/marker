// 내 봇에서 고른 봇 하나: 지금 버전의 정답률을 크게, 그 아래 버전마다 점수가 어떻게 달라졌는지 보여 줘요.
import type { Bot, JudgeRun } from "@/lib/api";
import { latestDone, newestFirst, percent } from "@/lib/runs";
import AgainLink from "./AgainLink";
import { PageLink } from "./PageSwap";
import RunStatusLabel, { RunLink } from "./RunStatus";
import ui from "./ui.module.css";
import styles from "./BotList.module.css";

type Props = {
  versions: Bot[]; // 먼저 등록한 것부터
  runs: JudgeRun[]; // 이 봇의 모든 검사
  onBack: () => void; // 휴대폰에서 목록으로
};

export default function BotDetail({ versions, runs, onBack }: Props) {
  const rows = versions.map((bot) => {
    const mine = newestFirst(runs.filter((run) => run.botId === bot.botId));
    return { bot, last: mine[0], done: latestDone(mine) };
  });
  const { bot, last } = rows.at(-1); // 지금 버전
  const shown = rows.findLast((row) => row.done); // 채점이 끝난 가장 최근 버전
  const working = last && last.status !== "done"; // 검사 중이거나 멈춤
  const name = `${bot.name} ${bot.version}`;

  return (
    <section aria-label="고른 봇" className={styles.detail}>
      <button type="button" className={`${ui.go} ${styles.back}`} onClick={onBack}>
        ← 봇 목록
      </button>
      <div className={styles.name}>
        <h2>{bot.name}</h2>
        {working && <RunStatusLabel status={last.status} />}
      </div>

      <div className={styles.rate}>
        {!shown ? (
          <p>{working ? "검사가 끝나면 정답률이 나와요" : "아직 검사 안 했어요"}</p>
        ) : shown.done.correctRate === null ? (
          <p>채점하지 못했어요</p>
        ) : (
          <b>{percent(shown.done.correctRate)}</b>
        )}
        {shown && <small>{shown.bot.version} 정답률</small>}
      </div>

      {rows.length > 1 && (
        <ol aria-label="버전별 정답률" className={styles.versions}>
          {rows.map((row) => (
            <li key={row.bot.botId} title={row.bot.version}>
              <small>{row.bot.version}</small>
              <b>{row.done ? percent(row.done.correctRate) : "–"}</b>
            </li>
          ))}
        </ol>
      )}

      <div className={styles.links}>
        {!last && (
          <PageLink
            href={`/check?bot=${bot.botId}`}
            className={ui.goMain}
            aria-label={`${name} 검사하기`}
          >
            검사하기 →
          </PageLink>
        )}
        {working && <RunLink run={last} />}
        {shown && <RunLink run={shown.done} />}
        {last && !working && (
          <AgainLink botId={bot.botId} bot={name} changed={Boolean(bot.documentsChanged)} />
        )}
      </div>
    </section>
  );
}
