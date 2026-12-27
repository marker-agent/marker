"use client";
// 내 봇: 왼쪽에서 고르면 오른쪽에 그 봇 하나만 크게 보여요. 고른 봇은 주소(?bot=이름)에 있어요.
// 휴대폰에서는 목록이 먼저 나오고, 누르면 그 봇이 보여요.
import { useSearchParams } from "next/navigation";
import type { Bot, JudgeRun } from "@/lib/api";
import { latestDone, newestFirst, percent } from "@/lib/runs";
import BotDetail from "./BotDetail";
import { setQuery, useFind, usePages } from "./LongList";
import NewBot from "./NewBot";
import ui from "./ui.module.css";
import styles from "./BotList.module.css";

const PAGE = 10;

export default function BotList({ bots, runs }: { bots: Bot[]; runs: JudgeRun[] }) {
  const query = useSearchParams();

  // 방금 등록해서 아직 검사 안 한 봇, 검사 중인 봇, 최근에 검사한 봇 순서예요
  const recent = newestFirst(runs);
  const order = (name: string) => {
    const at = recent.findIndex((run) => run.botName === name);
    return at >= 0 && recent[at].status === "running"
      ? at - recent.length
      : at < 0
        ? -Infinity
        : at;
  };
  const names = [...new Set(bots.map((bot) => bot.name))].sort((a, b) =>
    order(a) === order(b) ? 0 : order(a) - order(b),
  );
  const asked = names.find((name) => name === query.get("bot"));
  // 안 골랐으면 점수가 있는 첫 봇부터 보여 줘요
  const scoreOf = (name: string) =>
    latestDone(runs.filter((run) => run.botName === name && run.correctRate !== null));
  const picked = asked ?? names.find(scoreOf) ?? names[0];

  const { find, has } = useFind("봇 이름", names.length, PAGE);
  const found = names.filter((name) => has(name));
  const { visible, pager, top } = usePages(found, PAGE, true);

  /** 보던 쪽은 그대로 두고 봇만 바꿔요 */
  const pick = (name: string | null) => setQuery({ bot: name, page: query.get("page") });

  function stateOf(name: string) {
    const last = recent.find((run) => run.botName === name);
    if (!last) return "검사 전";
    if (last.status === "running") return "검사 중";
    const scored = scoreOf(name);
    return scored ? percent(scored.correctRate) : "–";
  }

  return (
    <>
      <header className={ui.head}>
        <div>
          <h1 className={ui.title}>내 봇</h1>
        </div>
        <NewBot onAdded={(bot) => setQuery({ bot: bot.name })} />
      </header>

      {names.length === 0 ? (
        <p className={`${ui.card} ${ui.empty}`}>아직 등록한 봇이 없어요.</p>
      ) : (
        <div className={styles.split} data-open={Boolean(asked)}>
          <section ref={top} aria-label="봇 목록" className={styles.list}>
            {find && <div className={styles.find}>{find}</div>}
            <ul>
              {visible.map((name) => (
                <li key={name}>
                  <button
                    type="button"
                    title={name}
                    aria-current={name === picked ? "true" : undefined}
                    onClick={() => pick(name)}
                  >
                    <span>{name}</span>
                    <small>{stateOf(name)}</small>
                  </button>
                </li>
              ))}
              {found.length === 0 && <li className={ui.empty}>찾는 봇이 없어요.</li>}
            </ul>
            {pager}
          </section>
          <BotDetail
            versions={bots.filter((bot) => bot.name === picked).sort((a, b) => a.botId - b.botId)}
            runs={runs.filter((run) => run.botName === picked)}
            onBack={() => pick(null)}
          />
        </div>
      )}
    </>
  );
}
