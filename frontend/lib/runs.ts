// 검사 기록에서 화면이 필요한 검사 고르기
import type { DocumentRow, JudgeRun, Question, Report, RunTurn } from "@/lib/api";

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

/** 위와 같지만 버전이 다른 것만 (평가 화면의 "이전 버전과 비교") */
export const previousVersionOf = (runs: JudgeRun[], target: JudgeRun) =>
  previousOf(
    runs.filter((run) => run.botVersion !== target.botVersion),
    target,
  );

/** 봇 이름으로 묶기. 최근에 평가한 봇부터, 봇 안에서도 최근 것부터 */
export function byBot(runs: JudgeRun[]): { name: string; runs: JudgeRun[] }[] {
  const groups = new Map<string, JudgeRun[]>();
  for (const run of newestFirst(runs))
    groups.set(run.botName, [...(groups.get(run.botName) ?? []), run]);
  return [...groups].map(([name, rows]) => ({ name, runs: rows }));
}

/** 한 봇의 기록을 버전으로 묶기. 높은 버전(v10 > v2)부터, 버전 안에서는 받은 순서 그대로 */
export function byVersion(runs: JudgeRun[]): { version: string; runs: JudgeRun[] }[] {
  const versions = [...new Set(runs.map((run) => run.botVersion))];
  return versions
    .sort((a, b) => b.localeCompare(a, "ko", { numeric: true }))
    .map((version) => ({ version, runs: runs.filter((run) => run.botVersion === version) }));
}

/** 서버는 틀린 답부터 줘요. 평가하는 동안 번호가 바뀌지 않게 물어본 순서로 되돌려요 */
export function inAskedOrder(report: Report, asked: RunTurn[]): Report {
  const keyOf = (t: { questionId: string; attempt: number }) => `${t.questionId}-${t.attempt}`;
  const order = new Map(asked.map((turn, i) => [keyOf(turn), i]));
  const at = (turn: Report["turns"][number]) => order.get(keyOf(turn)) ?? asked.length;
  return { ...report, turns: [...report.turns].sort((a, b) => at(a) - at(b)) };
}

/** 올린 테스트 케이스에는 근거 문장 없이 문서 이름과 쪽만 있어요. 그 쪽이라도 열 수 있게 채워요 */
export function withGoldPages(
  report: Report,
  questions: Question[],
  documents: DocumentRow[],
): Report {
  const gold = new Map(questions.map((q) => [q.questionId, q]));
  const turns = report.turns.map((turn) => {
    const { goldSource, goldPages } = gold.get(turn.questionId) ?? {};
    if (turn.evidence || turn.evidenceList?.length || !goldSource || !goldPages?.length)
      return turn;
    const document = documents.find((d) => d.filename === goldSource);
    return {
      ...turn,
      evidenceList: goldPages.map((page) => ({
        documentId: document?.documentId ?? 0,
        filename: goldSource,
        page,
        quote: "",
      })),
    };
  });
  return { ...report, turns };
}

/** 평가하는 동안 서버는 아직 답을 기다리는 질문도 리포트에 넣어 줘요. 채점이 끝난 것만 남겨요 */
export function judgedOnly(report: Report, asked: RunTurn[]): Report {
  const going = new Set(
    asked
      // 멈춘 평가에서 turnId가 없는 것은 묻지도 못한 질문이에요. "답을 못 받음"과 달라요
      .filter((t) => t.state === "waiting" || t.state === "judging" || t.turnId === null)
      .map((t) => `${t.questionId}-${t.attempt}`),
  );
  const turns = report.turns.filter(
    (t) => t.grade !== null || !going.has(`${t.questionId}-${t.attempt}`),
  );
  return { ...report, turns };
}

export const percent = (rate: number | null) =>
  rate === null ? "–" : `${Math.round(rate * 100)}%`;

export type Exam = { questionSetId: number; name: string; total: number };

/** 검사에 쓴 적이 있는 시험지. 최근에 쓴 것부터, 같은 시험지는 한 번만 */
export const usedExams = (runs: JudgeRun[]): Exam[] =>
  newestFirst(runs.filter((run) => !run.autoQuestionSet))
    .filter((run, i, all) => all.findIndex((r) => r.questionSetId === run.questionSetId) === i)
    .map((run) => ({
      questionSetId: run.questionSetId,
      name: run.questionSetName,
      total: run.total,
    }));
