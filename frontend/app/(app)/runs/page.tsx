// 검사 기록 (주소 /runs): 지금까지 한 검사를 날짜별로, 최근 것부터. ?bot=이름 이면 그 봇만 보여요.
import { PageLink } from "@/components/PageSwap";
import { getJudgeRuns } from "@/lib/api";
import { dayName, shortTime } from "@/lib/date";
import { newestFirst, percent, previousOf } from "@/lib/runs";
import RunStatusLabel, { RunLink } from "@/components/RunStatus";
import ui from "@/components/ui.module.css";
import styles from "./page.module.css";

export const metadata = { title: "검사 기록 · MARKER" };

export default async function RunsPage({ searchParams }) {
  const [query, judgeRuns] = await Promise.all([searchParams, getJudgeRuns()]);
  const all = newestFirst(judgeRuns);
  const bots = [...new Set(all.map((run) => run.botName))];
  const picked = bots.find((name) => name === query.bot);
  const runs = picked ? all.filter((run) => run.botName === picked) : all;
  const days = [...new Set(runs.map((run) => dayName(run.startedAt)))];

  return (
    <>
      <header>
        <h1 className={ui.title}>검사 기록</h1>
        <p className={ui.meta}>
          {all.length > 0 ? `지금까지 ${all.length}번 검사했어요` : "아직 검사한 적이 없어요"}
        </p>
      </header>

      {runs.length > 0 && (
        <section aria-label="검사 목록" className={ui.tableCard}>
          {bots.length > 1 && (
            <div className={ui.tableTop}>
              <nav aria-label="봇 골라 보기" className={ui.filters}>
                <PageLink href="/runs" aria-current={picked ? undefined : "true"}>
                  전체
                </PageLink>
                {bots.map((name) => (
                  <PageLink
                    key={name}
                    href={`/runs?bot=${encodeURIComponent(name)}`}
                    aria-current={picked === name ? "true" : undefined}
                  >
                    {name}
                  </PageLink>
                ))}
              </nav>
            </div>
          )}
          <div className={ui.scroll}>
            <table className={`${ui.table} ${ui.stack}`}>
              <thead>
                <tr>
                  <th scope="col">시각</th>
                  <th scope="col">봇 · 버전</th>
                  <th scope="col">시험지</th>
                  <th scope="col">정답률</th>
                  <th scope="col">오답</th>
                  <th scope="col">상태</th>
                  <th scope="col" aria-label="바로 가기" />
                </tr>
              </thead>
              {days.map((day) => (
                <tbody key={day}>
                  <tr className={styles.day}>
                    <th scope="rowgroup" colSpan={7}>
                      {day}
                    </th>
                  </tr>
                  {runs
                    .filter((run) => dayName(run.startedAt) === day)
                    .map((run) => {
                      const done = run.status === "done";
                      const previous = done && previousOf(all, run);
                      return (
                        <tr key={run.judgeRunId}>
                          <td className={ui.nowrap}>{shortTime(run.startedAt)}</td>
                          <td className={ui.nowrap}>
                            {run.botName} {run.botVersion}
                          </td>
                          <td className={ui.nowrap}>{run.questionSetName}</td>
                          <td className={ui.nowrap} data-label="정답률">
                            {done ? (
                              <span className={ui.rate}>{percent(run.correctRate)}</span>
                            ) : (
                              "–"
                            )}
                          </td>
                          <td className={ui.nowrap} data-label="오답">
                            {done ? run.wrong + run.missed : "–"}
                          </td>
                          <td>
                            <RunStatusLabel status={run.status} />
                          </td>
                          <td>
                            <div className={ui.rowActions}>
                              {previous && (
                                <PageLink
                                  href={`/compare?base=${previous.judgeRunId}&target=${run.judgeRunId}`}
                                  className={ui.go}
                                  aria-label={`${run.botName} ${run.botVersion} 지난 검사와 비교`}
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
              ))}
            </table>
          </div>
        </section>
      )}
    </>
  );
}
