// 지금은 메뉴에서 뺀 화면이에요. 다시 쓸 수 있어서 남겨 둬요 (주소로만 열려요).
// 직접 물어보기 (주소 /ask): 마지막으로 검사한 봇에게 질문해 보고, 좋은 질문은 시험지에 담아요
import { getJudgeRuns } from "@/lib/api";
import { newestFirst } from "@/lib/runs";
import PageHead from "@/components/PageHead";
import AskBot from "@/components/AskBot";
import ui from "@/components/ui.module.css";

export const metadata = { title: "직접 물어보기 · MARKER" };

export default async function AskPage() {
  const runs = newestFirst(await getJudgeRuns());
  const bot = runs.find((run) => run.status === "done") ?? runs[0];

  return (
    <>
      <PageHead
        title={bot ? `${bot.botName} ${bot.botVersion}에게 직접 물어보기` : "직접 물어보기"}
      />
      {bot ? (
        <AskBot botId={bot.botId} botName={bot.botName} />
      ) : (
        <p>아직 검사한 봇이 없어서 물어볼 봇이 없어요.</p>
      )}
    </>
  );
}
