// A. 내 봇 (주소 /bots). 봇마다 마지막 검사 한 줄, 등록만 하고 검사 안 한 봇은 맨 아래에 붙여요.
import Link from "next/link";
import { getBots, getJudgeRuns } from "@/lib/api";
import { shortDate } from "@/lib/date";
import { newestFirst, percent } from "@/lib/runs";
import RunStatusLabel, { RunLink } from "@/components/RunStatus";
import ui from "@/components/ui.module.css";

export default async function BotsPage() {
  const [judgeRuns, all] = await Promise.all([getJudgeRuns(), getBots()]);
  const runs = newestFirst(judgeRuns);
  const bots = runs.filter((run, i) => runs.findIndex((r) => r.botId === run.botId) === i);
  const unchecked = all.filter((bot) => !bots.some((run) => run.botId === bot.botId));

  return (
    <>
      <header className={ui.head}>
        <div>
          <h1 className={ui.title}>내 봇</h1>
          <p className={ui.meta}>등록한 봇 {bots.length + unchecked.length}개</p>
        </div>
        <Link href="/bots/new" className={ui.btnDark}>
          + 봇 등록
        </Link>
      </header>

      <section aria-label="등록한 봇" className={ui.tableCard}>
        <div className={ui.scroll}>
          <table className={ui.table}>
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
                  <td className={ui.nowrap}>{shortDate(run.startedAt)}</td>
                  <td className={ui.nowrap}>
                    {run.status === "done" ? (
                      <>
                        <span className={ui.rate}>{percent(run.correctRate)}</span>
                        <span className={ui.sub}>질문 {run.judged}개 기준</span>
                      </>
                    ) : (
                      "–"
                    )}
                  </td>
                  <td>{run.status === "done" ? run.wrong + run.missed : "–"}</td>
                  <td>
                    <RunStatusLabel status={run.status} />
                  </td>
                  <td className={ui.right}>
                    <RunLink run={run} />
                  </td>
                </tr>
              ))}
              {unchecked.map((bot) => (
                <tr key={bot.botId}>
                  <td className={ui.nowrap}>
                    <b>{bot.name}</b>
                    <span className={ui.sub}>{bot.version}</span>
                  </td>
                  <td>–</td>
                  <td>–</td>
                  <td>–</td>
                  <td className={ui.nowrap}>아직 검사 안 함</td>
                  <td className={ui.right}>
                    <Link href={`/exam?bot=${bot.botId}`} className={ui.btn}>
                      검사하기 →
                    </Link>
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
