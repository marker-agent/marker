// C. 평가 결과 (주소 /reports/7). 거르기(?show) · 연 질문(?q) · 쪽(?page)은 주소에 있어요.
// 폴더 이름 [judgeRunId]가 주소의 7을 받아요. Next 16에서 params는 기다려야(await) 꺼낼 수 있어요.
import ResultView from "@/components/work/ResultView";
import GoTo from "@/components/GoTo";
import {
  getDocuments,
  getJudgeRuns,
  getQuestions,
  getReport,
  getRun,
  getRunTurns,
} from "@/lib/api";
import { unfinished } from "@/lib/errorText";
import { orNotFound } from "@/lib/orNotFound";
import { inAskedOrder, previousVersionOf, withGoldPages } from "@/lib/runs";

export const metadata = { title: "평가 결과 · MARKER" };

export default async function ReportPage({ params }) {
  const { judgeRunId } = await params;
  const [report, runs] = await Promise.all([
    orNotFound(getReport(Number(judgeRunId))),
    getJudgeRuns().catch(() => []),
  ]);
  const run = runs.find((r) => r.judgeRunId === report.judgeRunId);
  // 아직 도는 중이거나 중간에 멈췄으면 진행 화면이 맞아요
  if (run && run.status !== "done") return <GoTo href={`/runs/${run.runId}`} />;
  const [asked, questions, documents, detail] = await Promise.all([
    getRunTurns(report.runId).catch(() => []),
    getQuestions(report.questionSet.questionSetId).catch(() => []),
    getDocuments().catch(() => []),
    getRun(report.runId).catch(() => null),
  ]);
  const before = run && previousVersionOf(runs, run);

  return (
    <ResultView
      key={report.judgeRunId}
      report={withGoldPages(inAskedOrder(report, asked), questions, documents)}
      startedAt={run?.startedAt ?? null}
      notice={unfinished(detail?.incomplete)}
      other={runs.some((r) => r.botName === run?.botName && r.botVersion !== run.botVersion)}
      previous={before ? { judgeRunId: before.judgeRunId, version: before.botVersion } : null}
    />
  );
}
