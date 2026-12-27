// 내 봇 (주소 /bots): 봇 하나에 카드 한 장. 검사를 하나하나 보는 곳은 검사 기록(/runs)이에요.
import { getBots, getJudgeRuns } from "@/lib/api";
import BotList from "@/components/BotList";
import NewBot from "@/components/NewBot";
import ui from "@/components/ui.module.css";

export const metadata = { title: "내 봇 · MARKER" };

export default async function BotsPage() {
  const [runs, bots] = await Promise.all([getJudgeRuns(), getBots()]);

  return (
    <>
      <header className={ui.head}>
        <div>
          <h1 className={ui.title}>내 봇</h1>
          <p className={ui.meta}>등록한 봇 {new Set(bots.map((bot) => bot.name)).size}개</p>
        </div>
        <NewBot />
      </header>
      <BotList bots={bots} runs={runs} />
    </>
  );
}
