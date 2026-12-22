// A. 내 봇 (주소 /bots). 봇마다 마지막 검사 한 줄. 봇 목록 API가 생기기 전이라 검사 기록에서 뽑아요.
import Link from "next/link";
import { getJudgeRuns } from "@/lib/api";
import { shortDate } from "@/lib/date";
import { newestFirst, percent } from "@/lib/runs";
import RunStatusLabel, { RunLink } from "@/components/RunStatus";
import ui from "@/components/ui.module.css";

export default async function BotsPage() {
  const runs = newestFirst(await getJudgeRuns());
  const bots = runs.filter((run, i) => runs.findIndex((r) => r.botId === run.botId) === i);

  return (
    <>
      <header className={ui.head}>
        <div>
          <p className={ui.eyebrow}>준비</p>
          <h1 className={ui.title}>내 봇</h1>
          <p className={ui.meta}>검사한 봇 {bots.length}개</p>
        </div>
        <Link href="/bots/new" className={ui.btnDark}>
          + 봇 등록
        </Link>
      </header>

      <section aria-label="검사한 봇" className={ui.tableCard}>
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
            </tbody>
          </table>
        </div>
        {bots.length === 0 && <p className={ui.empty}>아직 검사한 봇이 없어요.</p>}
      </section>
    </>
  );
}
