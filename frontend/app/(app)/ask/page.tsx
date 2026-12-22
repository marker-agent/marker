// 직접 물어보기 (주소 /ask): 마지막으로 검사한 봇에게 질문해 보고, 좋은 질문은 시험지에 담아요
import { getJudgeRuns } from "@/lib/api";
import { newestFirst } from "@/lib/runs";
import AskBot from "@/components/AskBot";
import ui from "@/components/ui.module.css";

export default async function AskPage() {
  const runs = newestFirst(await getJudgeRuns());
  const bot = runs.find((run) => run.status === "done") ?? runs[0];

  return (
    <>
      <header>
        <p className={ui.eyebrow}>시험</p>
        <h1 className={ui.title}>직접 물어보기</h1>
        {bot && (
          <p className={ui.meta}>
            <span>{bot.botName}</span>
            <span>{bot.botVersion}</span>
          </p>
        )}
      </header>
      {bot ? (
        <AskBot botId={bot.botId} botName={bot.botName} />
      ) : (
        <p>아직 검사한 봇이 없어서 물어볼 봇이 없어요.</p>
      )}
    </>
  );
}
