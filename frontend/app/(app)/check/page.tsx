// 새 검사 (주소 /check). 내 봇에서 오면 ?bot=, 시험지에서 오면 ?set= 으로 골라 둬요.
// 시험지 목록 API가 아직 없어서, 고를 시험지는 검사 기록에서 뽑아요.
import { getBots, getJudgeRuns } from "@/lib/api";
import { newestFirst, usedExams } from "@/lib/runs";
import PageHead from "@/components/PageHead";
import NewCheck from "@/components/NewCheck";
import ui from "@/components/ui.module.css";

export const metadata = { title: "새 검사 · MARKER" };

export default async function CheckPage({ searchParams }) {
  const [query, runs, bots] = await Promise.all([searchParams, getJudgeRuns(), getBots()]);
  const last = newestFirst(runs)
    .filter((run) => run.status === "done" && !run.autoQuestionSet)
    .filter((run, i, all) => all.findIndex((r) => r.botId === run.botId) === i)
    .map(({ botId, questionSetId, judgeRunId }) => ({ botId, questionSetId, judgeRunId }));

  return (
    <>
      <PageHead title="새 검사" />
      <NewCheck
        key={`${query.bot}-${query.set}`}
        bots={bots}
        exams={usedExams(runs)}
        last={last}
        askedBot={Number(query.bot)}
        askedExam={Number(query.set)}
      />
    </>
  );
}
