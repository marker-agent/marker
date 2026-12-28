// 검사 기록 (주소 /runs): 지금까지 한 검사를 하나씩. 봇마다 모아 보는 곳은 내 봇(/bots)이에요.
import { getJudgeRuns } from "@/lib/api";
import PageHead from "@/components/PageHead";
import RunTable from "@/components/RunTable";
import ui from "@/components/ui.module.css";

export const metadata = { title: "검사 기록 · MARKER" };

export default async function RunsPage() {
  const runs = await getJudgeRuns();

  return (
    <>
      <PageHead title="검사 기록" />
      {runs.length > 0 ? (
        <RunTable runs={runs} />
      ) : (
        <p className={`${ui.card} ${ui.empty}`}>아직 검사한 적이 없어요.</p>
      )}
    </>
  );
}
