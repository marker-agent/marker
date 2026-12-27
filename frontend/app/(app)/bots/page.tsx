// 내 봇 (주소 /bots): 봇을 골라 정답률과 버전별 점수를 봐요. 검사를 하나하나 보는 곳은 검사 기록(/runs)이에요.
import { getBots, getJudgeRuns } from "@/lib/api";
import BotList from "@/components/BotList";

export const metadata = { title: "내 봇 · MARKER" };

export default async function BotsPage() {
  const [runs, bots] = await Promise.all([getJudgeRuns(), getBots()]);
  return <BotList bots={bots} runs={runs} />;
}
