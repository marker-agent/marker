// 검사 기록에서 화면이 필요한 검사 고르기
import type { JudgeRun } from "@/lib/api";

/** 최근에 시작한 것부터. 한꺼번에 저장해서 시각이 같으면 번호가 큰 쪽이 나중이에요 */
const byNewest = (a: JudgeRun, b: JudgeRun) =>
  Date.parse(b.startedAt) - Date.parse(a.startedAt) || b.judgeRunId - a.judgeRunId;

export const newestFirst = (runs: JudgeRun[]) => [...runs].sort(byNewest);

/** 가장 최근에 끝난 검사. 없으면 undefined */
export const latestDone = (runs: JudgeRun[]) =>
  newestFirst(runs).find((run) => run.status === "done");

/** 비교할 수 있는 지난 검사: 같은 봇이 같은 시험지로 끝낸 다른 검사 중 target보다 먼저 한 가장 최근 것 */
export const previousOf = (runs: JudgeRun[], target: JudgeRun) =>
  newestFirst(runs).find(
    (run) =>
      run.status === "done" &&
      run.botName === target.botName &&
      run.questionSetId === target.questionSetId &&
      byNewest(run, target) > 0,
  );

export const percent = (rate: number | null) =>
  rate === null ? "–" : `${Math.round(rate * 100)}%`;

export type Exam = { questionSetId: number; name: string; total: number };

/** 다시 고를 수 있는 시험지. 최근에 쓴 것부터, 같은 시험지는 한 번만 */
export const usedExams = (runs: JudgeRun[]): Exam[] =>
  newestFirst(runs)
    .filter((run) => !run.autoQuestionSet)
    .filter((run, i, all) => all.findIndex((r) => r.questionSetId === run.questionSetId) === i)
    .map((run) => ({
      questionSetId: run.questionSetId,
      name: run.questionSetName,
      total: run.total,
    }));
