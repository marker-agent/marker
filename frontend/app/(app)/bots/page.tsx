// A. 내 봇 (주소 /bots). 봇마다 마지막 검사 한 줄, 등록만 하고 검사 안 한 봇은 맨 아래에 붙여요.
import { getBots, getJudgeRuns } from "@/lib/api";
import { shortDate } from "@/lib/date";
import { latestDone, newestFirst, percent } from "@/lib/runs";
import NewBot from "@/components/NewBot";
import { PageLink } from "@/components/PageSwap";
import RunStatusLabel, { RunLink } from "@/components/RunStatus";
import AgainIcon from "@/components/AgainIcon";
import ui from "@/components/ui.module.css";

export const metadata = { title: "내 봇 · MARKER" };

export default async function BotsPage() {
  const [judgeRuns, all] = await Promise.all([getJudgeRuns(), getBots()]);
  const runs = newestFirst(judgeRuns);
  const bots = runs.filter((run, i) => runs.findIndex((r) => r.botId === run.botId) === i);
  /** 다시 검사할 수 있는 봇이면 마지막으로 끝난 검사. 지금 도는 중이면 없어요 */
  const rerunOf = ({ botId, status }: (typeof runs)[number]) =>
    status === "running" || status === "queued"
      ? undefined
      : latestDone(runs.filter((run) => run.botId === botId));
  /** 마지막 검사 뒤에 문서가 바뀌었는지 */
  const changed = (botId: number) =>
    Boolean(all.find((bot) => bot.botId === botId)?.documentsChanged);
  const unchecked = all.filter((bot) => !bots.some((run) => run.botId === bot.botId));

  return (
    <>
      <header className={ui.head}>
        <div>
          <h1 className={ui.title}>내 봇</h1>
          <p className={ui.meta}>등록한 봇 {bots.length + unchecked.length}개</p>
        </div>
        <NewBot />
      </header>

      <section aria-label="등록한 봇" className={ui.tableCard}>
        <div className={ui.scroll}>
          <table className={`${ui.table} ${ui.stack}`}>
            <thead>
              <tr>
                <th scope="col">봇</th>
                <th scope="col">마지막 검사</th>
                <th scope="col">정답률</th>
                <th scope="col">오답</th>
                <th scope="col">상태</th>
                <th scope="col" aria-label="바로 가기" />
              </tr>
            </thead>
            <tbody>
              {bots.map((run) => (
                <tr key={run.botId}>
                  <td className={ui.nowrap}>
                    <b>{run.botName}</b>
                    <span className={ui.sub}>{run.botVersion}</span>
                  </td>
                  <td className={ui.nowrap} data-label="마지막 검사">
                    {shortDate(run.startedAt)}
                  </td>
                  <td className={ui.nowrap} data-label="정답률">
                    {run.status === "done" ? (
                      <>
                        <span className={ui.rate}>{percent(run.correctRate)}</span>
                        <span className={ui.sub}>질문 {run.judged}개 기준</span>
                      </>
                    ) : (
                      "–"
                    )}
                  </td>
                  <td data-label="오답">{run.status === "done" ? run.wrong + run.missed : "–"}</td>
                  <td>
                    <RunStatusLabel status={run.status} />
                    {run.status === "running" && (
                      <span className={ui.sub}>
                        {run.judged} / {run.total} 채점
                      </span>
                    )}
                    {rerunOf(run) && changed(run.botId) && (
                      <span className={ui.sub}>문서 바뀜</span>
                    )}
                  </td>
                  <td>
                    <div className={ui.rowActions}>
                      {rerunOf(run) && (
                        <PageLink
                          href={`/check?bot=${run.botId}`}
                          className={ui.go}
                          aria-label={`${run.botName} ${run.botVersion} 다시 검사`}
                        >
                          다시 검사 <AgainIcon />
                        </PageLink>
                      )}
                      <RunLink run={run} />
                    </div>
                  </td>
                </tr>
              ))}
              {unchecked.map((bot) => (
                <tr key={bot.botId}>
                  <td className={ui.nowrap}>
                    <b>{bot.name}</b>
                    <span className={ui.sub}>{bot.version}</span>
                  </td>
                  <td data-label="마지막 검사">–</td>
                  <td data-label="정답률">–</td>
                  <td data-label="오답">–</td>
                  <td className={ui.nowrap}>아직 검사 안 함</td>
                  <td>
                    <div className={ui.rowActions}>
                      <PageLink
                        href={`/check?bot=${bot.botId}`}
                        className={ui.go}
                        aria-label={`${bot.name} ${bot.version} 검사하기`}
                      >
                        검사하기 →
                      </PageLink>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {bots.length + unchecked.length === 0 && (
          <p className={ui.empty}>아직 등록한 봇이 없어요.</p>
        )}
      </section>
    </>
  );
}
