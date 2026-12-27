// 내 봇의 카드. 이름이 같은 봇의 버전들을 한 장에 모아, 지금 정답률과 버전마다 얼마나 좋아졌는지 보여 줘요.
import type { Bot, JudgeRun } from "@/lib/api";
import { latestDone, newestFirst, percent } from "@/lib/runs";
import AgainLink from "./AgainLink";
import { PageLink } from "./PageSwap";
import RunStatusLabel, { RunLink } from "./RunStatus";
import ui from "./ui.module.css";
import styles from "./BotCard.module.css";

const SHOWN = 4; // 버전이 많으면 최근 것만 보여 줘요

/** versions: 먼저 등록한 것부터. runs: 이 봇의 모든 검사 */
export default function BotCard({ versions, runs }: { versions: Bot[]; runs: JudgeRun[] }) {
  const rows = versions.map((bot) => {
    const mine = newestFirst(runs.filter((run) => run.botId === bot.botId));
    return { bot, last: mine[0], done: latestDone(mine) };
  });
  const { bot, last, done } = rows.at(-1); // 지금 버전
  const shown = rows.findLast((row) => row.done); // 정답률이 나온 가장 최근 버전
  const working = last && last.status !== "done"; // 검사 중이거나 멈춤
  const name = `${bot.name} ${bot.version}`;

  return (
    <article className={styles.card}>
      <h2>{bot.name}</h2>
      {shown ? (
        <p className={styles.rate}>
          {shown.done.correctRate === null ? (
            <b className={styles.none}>{shown.bot.version}은 채점하지 못했어요</b>
          ) : (
            <>
              <b>{percent(shown.done.correctRate)}</b> {shown.bot.version} 정답률
            </>
          )}
        </p>
      ) : (
        <p className={styles.rate}>{!last && "아직 검사 안 했어요"}</p>
      )}

      <ol aria-label="버전" className={styles.versions}>
        {rows.length > SHOWN && <li>이전 {rows.length - SHOWN}개</li>}
        {rows.slice(-SHOWN).map((row) => (
          <li key={row.bot.botId}>
            {row.bot.version}{" "}
            {row.last && row.last.status !== "done" ? (
              <RunStatusLabel status={row.last.status} />
            ) : (
              <b>{row.done ? percent(row.done.correctRate) : "검사 전"}</b>
            )}
          </li>
        ))}
      </ol>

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
        {done && !working && (
          <AgainLink botId={bot.botId} bot={name} changed={Boolean(bot.documentsChanged)} />
        )}
      </div>
    </article>
  );
}
