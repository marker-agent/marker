// 내 봇 (주소 /bots): 봇 하나에 카드 한 장. 검사를 하나하나 보는 곳은 검사 기록(/runs)이에요.
import { getBots, getJudgeRuns } from "@/lib/api";
import { newestFirst } from "@/lib/runs";
import BotCard from "@/components/BotCard";
import NewBot from "@/components/NewBot";
import ui from "@/components/ui.module.css";
import styles from "./page.module.css";

export const metadata = { title: "내 봇 · MARKER" };

export default async function BotsPage() {
  const [runs, bots] = await Promise.all([getJudgeRuns(), getBots()]);
  /** 최근에 검사했거나 등록한 봇부터. 아직 검사 안 한 봇이 맨 앞이에요 */
  const recent = newestFirst(runs);
  const order = (name: string) => recent.findIndex((run) => run.botName === name);
  const names = [...new Set(bots.map((bot) => bot.name))].sort((a, b) => order(a) - order(b));

  return (
    <>
      <header className={ui.head}>
        <div>
          <h1 className={ui.title}>내 봇</h1>
          <p className={ui.meta}>등록한 봇 {names.length}개</p>
        </div>
        <NewBot />
      </header>

      {names.length > 0 ? (
        <section aria-label="등록한 봇" className={styles.cards}>
          {names.map((name) => (
            <BotCard
              key={name}
              versions={bots.filter((bot) => bot.name === name).sort((a, b) => a.botId - b.botId)}
              runs={runs}
            />
          ))}
        </section>
      ) : (
        <p>아직 등록한 봇이 없어요.</p>
      )}
    </>
  );
}
