"use client";
// 내 봇의 카드들. 봇이 많으면 이름으로 찾고, 12장씩 이어서 봐요.
import type { Bot, JudgeRun } from "@/lib/api";
import { newestFirst } from "@/lib/runs";
import BotCard from "./BotCard";
import { useFind, useMore } from "./LongList";
import styles from "./BotCard.module.css";

export default function BotList({ bots, runs }: { bots: Bot[]; runs: JudgeRun[] }) {
  // 최근에 검사했거나 등록한 봇부터. 아직 검사 안 한 봇이 맨 앞이에요
  const recent = newestFirst(runs);
  const order = (name: string) => recent.findIndex((run) => run.botName === name);
  const all = [...new Set(bots.map((bot) => bot.name))].sort((a, b) => order(a) - order(b));
  const { find, has, text } = useFind("봇 이름", all.length, 12);
  const names = all.filter((name) => has(name));
  const { visible, more } = useMore(names, 12, text);

  return (
    <>
      {find}
      {names.length === 0 && (
        <p>{text ? "찾는 이름의 봇이 없어요." : "아직 등록한 봇이 없어요."}</p>
      )}
      <section aria-label="등록한 봇" className={styles.cards}>
        {visible.map((name) => (
          <BotCard
            key={name}
            versions={bots.filter((bot) => bot.name === name).sort((a, b) => a.botId - b.botId)}
            runs={runs}
          />
        ))}
      </section>
      {more}
    </>
  );
}
