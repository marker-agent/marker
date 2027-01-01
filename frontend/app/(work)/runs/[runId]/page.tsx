// B. 평가 중 (주소 /runs/3). 결과 화면과 같은 틀에 지금까지 채점한 것을 보여 주고, 끝나면 결과 화면으로 가요.
// "같은 질문으로 다시 검사"로 왔으면(?base=지난 채점 번호) 끝난 뒤 지난 결과와 비교해서 보여 줘요.
import AutoRefresh from "@/components/AutoRefresh";
import GoTo from "@/components/GoTo";
import RestartExample from "@/components/RestartExample";
import ResultView from "@/components/work/ResultView";
import { getDocuments, getQuestions, getReport, getRun, getRunTurns } from "@/lib/api";
import { orNotFound } from "@/lib/orNotFound";
import { inAskedOrder, judgedOnly, withGoldPages } from "@/lib/runs";

const EXAMPLE = process.env.NEXT_PUBLIC_USE_FAKE === "true";

export const metadata = { title: "평가 중 · MARKER" };

export default async function RunPage({ params, searchParams }) {
  const base = Number((await searchParams).base);
  const runId = Number((await params).runId);
  const [run, turns] = await Promise.all([
    orNotFound(getRun(runId)),
    orNotFound(getRunTurns(runId)),
  ]);
  const got = await orNotFound(getReport(run.judgeRunId));
  const [questions, documents] = await Promise.all([
    getQuestions(got.questionSet.questionSetId).catch(() => []),
    getDocuments().catch(() => []),
  ]);
  const report = withGoldPages(judgedOnly(got, turns), questions, documents);
  // 따로 부르는 사이에 하나가 더 끝날 수 있어서, 리포트에 이미 있는 질문은 "지금 묻는 것"에서 빼요
  const current = turns.find(
    (turn) =>
      turn.state === "judging" &&
      !report.turns.some((t) => t.questionId === turn.questionId && t.attempt === turn.attempt),
  );
  const active = run.status === "queued" || run.status === "running";

  return (
    <>
      {active && <AutoRefresh seconds={EXAMPLE ? 1 : 5} />}
      {EXAMPLE && runId >= 1000 && <RestartExample runId={runId} />}
      {run.status === "done" && (
        <GoTo
          href={
            base > 0 ? `/reports/${run.judgeRunId}?compare=${base}` : `/reports/${run.judgeRunId}`
          }
        />
      )}
      <ResultView
        key={runId}
        report={inAskedOrder(report, turns)}
        startedAt={run.startedAt}
        previous={null}
        progress={
          run.status === "done"
            ? undefined
            : {
                status: run.status,
                judged: Math.max(
                  run.judged,
                  report.turns.filter((t) => t.grade !== null || t.needsReview).length,
                ),
                total: run.total,
                current: current ?? null,
                reason: run.failReason ?? run.stopReason,
                stopping: run.stopRequested,
              }
        }
      />
    </>
  );
}
