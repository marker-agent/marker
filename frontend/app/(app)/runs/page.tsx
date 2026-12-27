// 검사 기록 (주소 /runs): 지금까지 한 검사를 최근 것부터
import { PageLink } from "@/components/PageSwap";
import { getJudgeRuns } from "@/lib/api";
import { shortDate } from "@/lib/date";
import { newestFirst, percent, previousOf } from "@/lib/runs";
import RunStatusLabel, { RunLink } from "@/components/RunStatus";
import ui from "@/components/ui.module.css";

export const metadata = { title: "검사 기록 · MARKER" };

export default async function RunsPage() {
  const runs = newestFirst(await getJudgeRuns());

  return (
    <>
      <header>
        <h1 className={ui.title}>검사 기록</h1>
        <p className={ui.meta}>
          {runs.length > 0 ? `지금까지 ${runs.length}번 검사했어요` : "아직 검사한 적이 없어요"}
        </p>
      </header>

      {runs.length > 0 && (
        <section aria-label="검사 목록" className={ui.tableCard}>
          <div className={ui.scroll}>
            <table className={`${ui.table} ${ui.stack}`}>
              <thead>
                <tr>
                  <th scope="col">날짜</th>
                  <th scope="col">봇 · 버전</th>
                  <th scope="col">시험지</th>
                  <th scope="col">정답률</th>
                  <th scope="col">오답</th>
                  <th scope="col">상태</th>
                  <th scope="col" aria-label="바로 가기" />
                </tr>
              </thead>
              <tbody>
                {runs.map((run) => {
                  const done = run.status === "done";
                  const previous = done && previousOf(runs, run);
                  return (
                    <tr key={run.judgeRunId}>
                      <td className={ui.nowrap}>{shortDate(run.startedAt)}</td>
                      <td className={ui.nowrap}>
                        {run.botName}
                        <span className={ui.sub}>{run.botVersion}</span>
                      </td>
                      <td className={ui.nowrap}>
                        {run.questionSetName}
                        <span className={ui.sub}>질문 {run.total}개</span>
                      </td>
                      <td className={ui.nowrap} data-label="정답률">
                        {done ? (
                          <>
                            <span className={ui.rate}>{percent(run.correctRate)}</span>
                            <span className={ui.sub}>질문 {run.judged}개 기준</span>
                          </>
                        ) : (
                          "–"
                        )}
                      </td>
                      <td className={ui.nowrap} data-label={done ? "오답" : undefined}>
                        {done ? run.wrong + run.missed : `${run.judged} / ${run.total} 채점`}
                      </td>
                      <td>
                        <RunStatusLabel status={run.status} />
                      </td>
                      <td>
                        <div className={ui.rowActions}>
                          {previous && (
                            <PageLink
                              href={`/compare?base=${previous.judgeRunId}&target=${run.judgeRunId}`}
                              className={ui.btn}
                              aria-label={`${run.botName} ${run.botVersion} 지난 버전과 비교`}
                            >
                              비교 →
                            </PageLink>
                          )}
                          <RunLink run={run} />
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </>
  );
}
