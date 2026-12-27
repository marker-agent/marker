"use client";
// 검사 기록 표: 날짜별로, 최근 것부터 20개씩. 봇을 고르면 주소(?bot=이름)가 바뀌어요.
// 한 줄 어디를 눌러도 열려요: 끝난 검사는 리포트, 아니면 진행 화면.
import { useSearchParams } from "next/navigation";
import type { JudgeRun } from "@/lib/api";
import { dayName, shortTime } from "@/lib/date";
import { newestFirst, percent } from "@/lib/runs";
import { setQuery, useFind, usePages } from "./LongList";
import Picker from "./Picker";
import { PageLink } from "./PageSwap";
import RunStatusLabel from "./RunStatus";
import ui from "./ui.module.css";
import styles from "./RunTable.module.css";

const FEW = 5; // 봇이 이보다 많으면 단추 대신 목록에서 고르고, 이름으로도 찾아요

export default function RunTable({ runs }: { runs: JudgeRun[] }) {
  const all = newestFirst(runs);
  const bots = [...new Set(all.map((run) => run.botName))];
  const param = useSearchParams().get("bot");
  const picked = bots.find((name) => name === param);
  const { find, has } = useFind("봇 이름", bots.length, FEW);
  const found = all.filter((run) => (!picked || run.botName === picked) && has(run.botName));
  const { visible, pager } = usePages(found, 20);
  const days = [...new Set(visible.map((run) => dayName(run.startedAt)))];
  // 여러 줄이 한꺼번에 움직이면 어지러워서, 하나일 때만 움직여요
  const busy = visible.filter((run) => run.status === "running").length;

  const pick = (name: string) => setQuery({ bot: name });

  function resultOf(run: JudgeRun) {
    if (run.status === "done")
      return run.correctRate === null ? "채점 못 함" : <b>{percent(run.correctRate)}</b>;
    if (run.status === "running" && busy > 1) return "검사 중";
    return <RunStatusLabel status={run.status} />;
  }

  return (
    <section aria-label="검사 목록" className={ui.tableCard}>
      {bots.length > 1 && (
        <div className={ui.bar}>
          {bots.length > FEW ? (
            <>
              <Picker
                what="봇"
                noFind
                className={ui.pick}
                options={[
                  { id: "", name: "모든 봇" },
                  ...[...bots].sort().map((name) => ({ id: name, name })),
                ]}
                value={picked ?? ""}
                onPick={(name) => pick(String(name))}
              />
              {find}
            </>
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
        <table className={`${ui.table} ${styles.table}`}>
          <thead>
            <tr>
              <th scope="col">시각</th>
              <th scope="col">봇 · 버전</th>
              <th scope="col">시험지</th>
              <th scope="col">결과</th>
              <th scope="col" aria-label="바로 가기" />
            </tr>
          </thead>
          {days.map((day) => (
            <tbody key={day}>
              <tr className={styles.day}>
                <th scope="rowgroup" colSpan={5}>
                  {day}
                </th>
              </tr>
              {visible
                .filter((run) => dayName(run.startedAt) === day)
                .map((run) => {
                  const done = run.status === "done";
                  const name = `${run.botName} ${run.botVersion}`;
                  const label = `${name} · ${run.questionSetName} · ${done ? "리포트 보기" : "진행 보기"}`;
                  return (
                    <tr key={run.judgeRunId} className={styles.row}>
                      <td>{shortTime(run.startedAt)}</td>
                      <td>{name}</td>
                      <td>{run.questionSetName}</td>
                      <td>{resultOf(run)}</td>
                      <td>
                        <PageLink
                          href={done ? `/reports/${run.judgeRunId}` : `/runs/${run.runId}`}
                          title={label}
                          aria-label={label}
                        >
                          →
                        </PageLink>
                      </td>
                    </tr>
                  );
                })}
            </tbody>
          ))}
        </table>
      </div>
      {found.length === 0 && (
        <p className={ui.empty}>
          {picked ? "고른 봇 중에는 그 이름이 없어요." : "그 이름의 봇이 없어요."}
        </p>
      )}
      {pager}
    </section>
  );
}
