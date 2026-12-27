"use client";
// 검사 기록 표: 날짜별로, 최근 것부터 30개씩. 봇을 고르면 주소(?bot=이름)가 바뀌어요.
import { useSearchParams } from "next/navigation";
import type { JudgeRun } from "@/lib/api";
import { dayName, shortTime } from "@/lib/date";
import { newestFirst, percent, previousOf } from "@/lib/runs";
import { useMore } from "./LongList";
import { PageLink } from "./PageSwap";
import RunStatusLabel, { RunLink } from "./RunStatus";
import ui from "./ui.module.css";
import styles from "./RunTable.module.css";

const FEW = 5; // 봇이 이보다 많으면 단추 대신 목록에서 골라요

export default function RunTable({ runs }: { runs: JudgeRun[] }) {
  const all = newestFirst(runs);
  const bots = [...new Set(all.map((run) => run.botName))];
  const param = useSearchParams().get("bot");
  const picked = bots.find((name) => name === param);
  const { visible, more } = useMore(
    picked ? all.filter((run) => run.botName === picked) : all,
    30,
    picked ?? "",
  );
  const days = [...new Set(visible.map((run) => dayName(run.startedAt)))];

  function pick(name: string) {
    window.history.pushState(null, "", name ? `?bot=${encodeURIComponent(name)}` : "/runs");
  }

  return (
    <section aria-label="검사 목록" className={ui.tableCard}>
      {bots.length > 1 && (
        <div className={ui.tableTop}>
          {bots.length > FEW ? (
            <select
              className={`${ui.input} ${ui.find}`}
              aria-label="봇 골라 보기"
              value={picked ?? ""}
              onChange={(event) => pick(event.target.value)}
            >
              <option value="">모든 봇</option>
              {[...bots].sort().map((name) => (
                <option key={name}>{name}</option>
              ))}
            </select>
          ) : (
            <div role="group" aria-label="봇 골라 보기" className={ui.filters}>
              {["", ...bots].map((name) => (
                <button
                  key={name}
                  type="button"
                  aria-pressed={name === (picked ?? "")}
                  onClick={() => pick(name)}
                >
                  {name || "전체"}
                </button>
              ))}
            </div>
          )}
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
              {visible
                .filter((run) => dayName(run.startedAt) === day)
                .map((run) => {
                  const done = run.status === "done";
                  const previous = done && previousOf(all, run);
                  return (
                    <tr key={run.judgeRunId}>
                      <td className={ui.nowrap}>{shortTime(run.startedAt)}</td>
                      <td className={styles.name}>
                        {run.botName} {run.botVersion}
                      </td>
                      <td className={styles.exam}>{run.questionSetName}</td>
                      <td className={ui.nowrap} data-label="정답률">
                        {done ? <span className={ui.rate}>{percent(run.correctRate)}</span> : "–"}
                      </td>
                      <td className={ui.nowrap} data-label="오답">
                        {done ? run.wrong + run.missed : "–"}
                      </td>
                      <td className={ui.nowrap}>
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
      {more}
    </section>
  );
}
