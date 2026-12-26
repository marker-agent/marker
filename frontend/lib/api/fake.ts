// 가짜 API. client.ts와 함수 이름 · 모양을 똑같이 맞춰요.
// 데이터는 fixtures/의 지어낸 JSON만 써요 (봉인 시험지 · 라벨 내용은 넣지 않아요).
import type {
  ApiError,
  Bot,
  BotAnswer,
  Compare,
  ConversationTurn,
  DocumentRow,
  DraftQuestion,
  Grade,
  JudgeRun,
  NewBot,
  Question,
  QuestionDraft,
  QuestionReview,
  QuestionSet,
  Recheck,
  Report,
  ReportTurn,
  Run,
  RunTurn,
  StartedRun,
  TurnDetail,
} from "./types";
import reportJson from "@/fixtures/report.json";
import baseChanges from "@/fixtures/base-changes.json";
import conversations from "@/fixtures/conversations.json";
import draftJson from "@/fixtures/question-draft.json";

const report = reportJson as Report;

// 진짜 서버처럼 조금 기다렸다 주면, 화면의 "불러오는 중" 상태도 미리 볼 수 있어요.
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

function fail(code: string, message: string): never {
  const error: ApiError = { code, message };
  throw error;
}

// ── 지난 버전 리포트 (judgeRunId 5). 이번 버전에서 몇 답만 바꿔 만들어요 ──

const RANK: Record<Grade, number> = { correct: 2, partial: 1, wrong: 0, missed: 0 };
const ORDER = ["wrong", "missed", "partial", "correct", null]; // 서버가 주는 순서: 틀린 것부터
const count = (turns: ReportTurn[], grade: Grade) => turns.filter((t) => t.grade === grade).length;
const round = (n: number) => Math.round(n * 100) / 100;

function makeBase(): Report {
  const turns = report.turns
    .map((turn) => {
      const change = baseChanges[turn.questionId];
      return change ? { ...turn, highlights: [], missingPoints: [], ...change } : turn;
    })
    .sort((a, b) => ORDER.indexOf(a.grade) - ORDER.indexOf(b.grade)) as ReportTurn[];
  const [correct, partial, wrong, missed] = (
    ["correct", "partial", "wrong", "missed"] as const
  ).map((grade) => count(turns, grade));
  const judged = correct + partial + wrong + missed;
  return {
    ...report,
    judgeRunId: 5,
    runId: 2,
    bot: { ...report.bot, botId: 1, version: "v0-demo" },
    summary: {
      ...report.summary,
      judged,
      correct,
      partial,
      wrong,
      missed,
      correctRate: round(correct / judged),
      score: round((correct + partial / 2) / judged),
      wrongRate: round((wrong + missed) / judged),
    },
    byType: report.byType.map((row) => {
      const same = turns.filter((t) => t.type === row.type);
      return {
        ...row,
        correct: count(same, "correct"),
        partial: count(same, "partial"),
        wrong: count(same, "wrong"),
        missed: count(same, "missed"),
      };
    }),
    turns,
  };
}

const REPORTS: Record<number, Report> = { 7: report, 5: makeBase() };
const findReport = (id: number) =>
  REPORTS[id] ?? fail("judge_run_not_found", "채점 결과를 찾지 못했어요");

export async function getReport(judgeRunId: number): Promise<Report> {
  await wait(300);
  return findReport(judgeRunId);
}

export async function getTurn(judgeRunId: number, turnId: number): Promise<TurnDetail> {
  await wait(300);
  const turn =
    findReport(judgeRunId).turns.find((t) => t.turnId === turnId) ??
    fail("turn_not_found", "문항을 찾지 못했어요");
  // 되묻기가 있던 문항만 conversations.json에 대화가 있고, 나머지는 질문 한 번 · 답 한 번이에요
  const conversation = (conversations as Record<string, ConversationTurn[]>)[turnId] ?? [
    { seq: 1, kind: null, prompt: turn.question, answer: turn.answer },
  ];
  return { ...turn, conversation, botSources: [] };
}

// ── 검사 기록 · 진행 ──

const STARTED = {
  5: "2026-12-12T14:00:00+09:00",
  7: "2026-12-15T14:00:00+09:00",
  9: "2026-12-16T10:20:00+09:00",
};

const doneRun = ({ judgeRunId, runId, bot, questionSet, summary }: Report): JudgeRun => ({
  judgeRunId,
  runId,
  botId: bot.botId,
  botName: bot.name,
  botVersion: bot.version,
  questionSetId: questionSet.questionSetId,
  questionSetName: questionSet.name,
  status: "done",
  total: summary.total,
  judged: summary.judged,
  correctRate: summary.correctRate,
  wrong: summary.wrong,
  missed: summary.missed,
  startedAt: STARTED[judgeRunId],
});

/** 돌고 있는 검사 (runId 4): 앞 12개는 채점이 끝났고 13번째를 채점하는 중 */
const DONE = 12;
const inOrder = [...report.turns].sort((a, b) => a.questionId.localeCompare(b.questionId));

function toRunTurn(turn: ReportTurn, i: number, done: number): RunTurn {
  const { questionId, attempt, type, question, turnId, grade, verdict, evidence, clarifyCount } =
    turn;
  const head = { questionId, attempt, type, question };
  if (i < done)
    return {
      ...head,
      turnId,
      state: grade === null ? "failed" : "judged",
      grade,
      verdict,
      evidence,
      clarifyCount,
    };
  return {
    ...head,
    turnId: null,
    state: i === done ? "judging" : "waiting",
    grade: null,
    verdict: null,
    evidence: null,
    clarifyCount: null,
  };
}

export async function getJudgeRuns(): Promise<JudgeRun[]> {
  await wait(300);
  const running: JudgeRun = {
    ...doneRun(report),
    judgeRunId: 9,
    runId: 4,
    botId: 3,
    botVersion: "v2-demo",
    status: "running",
    judged: DONE,
    correctRate: null,
    wrong: 0,
    missed: 0,
    startedAt: STARTED[9],
  };
  return [running, doneRun(REPORTS[7]), doneRun(REPORTS[5])];
}

export async function getRun(runId: number): Promise<Run> {
  await wait(300);
  const run =
    (await getJudgeRuns()).find((r) => r.runId === runId) ??
    fail("run_not_found", "검사를 찾지 못했어요");
  const { judgeRunId, status, total, judged, startedAt } = run;
  const running = status === "running";
  return {
    runId,
    judgeRunId,
    status,
    total,
    answered: running ? judged + 1 : total,
    judged,
    startedAt,
    finishedAt: running ? null : startedAt,
  };
}

export async function getRunTurns(runId: number): Promise<RunTurn[]> {
  await wait(300);
  if (runId === 4) return inOrder.map((turn, i) => toRunTurn(turn, i, DONE));
  const done = Object.values(REPORTS).find((r) => r.runId === runId);
  if (!done) fail("run_not_found", "검사를 찾지 못했어요");
  return [...done.turns]
    .sort((a, b) => a.questionId.localeCompare(b.questionId))
    .map((turn, i, all) => toRunTurn(turn, i, all.length));
}

// ── 비교 ──

const toSide = (r: Report) => ({
  judgeRunId: r.judgeRunId,
  botVersion: r.bot.version,
  startedAt: STARTED[r.judgeRunId],
  judged: r.summary.judged,
  correctRate: r.summary.correctRate,
});

export async function getCompare(base: number, target: number): Promise<Compare> {
  await wait(300);
  const [before, after] = [findReport(base), findReport(target)];
  const changedTurns = after.turns.flatMap((turn) => {
    const old = before.turns.find((t) => t.questionId === turn.questionId);
    if (!old?.grade || !turn.grade || RANK[old.grade] === RANK[turn.grade]) return [];
    const result = RANK[turn.grade] > RANK[old.grade] ? ("better" as const) : ("worse" as const);
    return [{ questionId: turn.questionId, result }];
  });
  return { warnings: [], base: toSide(before), target: toSide(after), changedTurns };
}

// ── 문서 · 시험지 · 직접 물어보기 ──

export async function getDocuments(): Promise<DocumentRow[]> {
  await wait(300);
  return [
    { documentId: 1, filename: "도서관_이용안내.pdf", pages: 4, status: "done" },
    { documentId: 2, filename: "프로그램_안내.pdf", pages: null, status: "running" },
    { documentId: 3, filename: "휴관_안내문(스캔).pdf", pages: null, status: "failed" },
  ];
}

export async function getQuestions(): Promise<Question[]> {
  await wait(300);
  return inOrder.map((turn) => ({
    questionId: turn.questionId,
    type: turn.type,
    text: turn.question,
    expectedAnswer: turn.expectedAnswer,
    goldSource: turn.evidence?.filename ?? null,
    goldPages: turn.evidence ? [turn.evidence.page] : null,
  }));
}

/** 두 글자씩 잘라 겹치는 수로 가장 비슷한 예시 질문을 찾아, 그 답을 돌려줘요 */
const pairs = (text: string) => {
  const t = text.replace(/[^가-힣a-z0-9]/gi, "");
  return new Set(Array.from({ length: Math.max(0, t.length - 1) }, (_, i) => t.slice(i, i + 2)));
};

export async function askBot(
  botId: number,
  question = "안녕하세요",
  signal?: AbortSignal,
): Promise<BotAnswer> {
  await wait(700);
  signal?.throwIfAborted();
  const asked = pairs(question);
  const [best] = report.turns
    .filter((t) => t.answer !== null)
    .map((turn) => ({ turn, same: [...pairs(turn.question)].filter((p) => asked.has(p)).length }))
    .sort((a, b) => b.same - a.same);
  if (best.same < 3) return { question, answer: "그건 이용 안내에서 찾지 못했어요.", sources: [] };
  const { answer, evidence } = best.turn;
  const sources = evidence
    ? [{ source: evidence.filename, page: evidence.page, text: evidence.text }]
    : [];
  return { question, answer, sources };
}

// ── 봇 등록 · 시험지 올리기 · 검사 시작 (저장하지 않고 된 것처럼만 답해요) ──

export async function getBots(): Promise<Bot[]> {
  const runs = await getJudgeRuns();
  return runs.map((run) => ({ botId: run.botId, name: run.botName, version: run.botVersion }));
}

export async function createBot({ name, version }: NewBot): Promise<Bot> {
  await wait(300);
  return { botId: 3, name, version };
}

export async function uploadQuestionSet(name: string): Promise<QuestionSet> {
  await wait(300);
  return { questionSetId: 1, name, total: report.summary.total, withAnswer: report.summary.total };
}

export async function startRun(): Promise<StartedRun> {
  await wait(300);
  return { runId: 4, judgeRunId: 9, status: "running" };
}

// ── 질문 확인 (합의 전) ──

export const canMakeQuestions = true;

/** 질문을 만드는 척하는 시간. draftId가 누른 시각이라, 저장하지 않아도 다 됐는지 알 수 있어요 */
const MAKING_MS = 3000;

export async function makeQuestions(_botId: number): Promise<{ draftId: number }> {
  await wait(300);
  return { draftId: Date.now() };
}

export async function getQuestionDraft(botId: number, draftId: number): Promise<QuestionDraft> {
  await wait(300);
  const { questions, spares } = draftJson as Pick<QuestionDraft, "questions" | "spares">;
  const making = Date.now() - draftId < MAKING_MS;
  return {
    draftId,
    botId,
    status: making ? "running" : "done",
    questions: making ? [] : questions,
    spares: making ? [] : spares,
  };
}

const numbers = (text: string | null) => (text?.replace(/,/g, "").match(/\d+/g) ?? []).join();

/** 진짜 검사 대신, 정답 속 숫자가 문서의 답과 같은지만 봐요 */
export async function recheckQuestion(
  _draftId: number,
  question: DraftQuestion,
  signal?: AbortSignal,
): Promise<Recheck> {
  await wait(900);
  signal?.throwIfAborted();
  const { questionId, goldAnswer } = question;
  const original = [...draftJson.questions, ...draftJson.spares].find(
    (q) => q.questionId === questionId,
  );
  const documentAnswer = draftJson.documentAnswers[questionId] ?? original?.goldAnswer ?? null;
  return { matches: numbers(goldAnswer) === numbers(documentAnswer), documentAnswer };
}

export async function saveQuestionReview(
  _draftId: number,
  { questions }: QuestionReview,
): Promise<QuestionSet> {
  await wait(300);
  const withAnswer = questions.filter((q) => q.goldAnswer !== null).length;
  return { questionSetId: 2, name: "문서로 만든 질문", total: questions.length, withAnswer };
}
