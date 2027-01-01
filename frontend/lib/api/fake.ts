// 가짜 API. client.ts와 함수 이름 · 모양을 똑같이 맞춰요.
// 데이터는 fixtures/의 지어낸 JSON만 써요 (봉인 시험지 · 라벨 내용은 넣지 않아요).
import {
  addedBots,
  addedInfo,
  isMany,
  saveBots,
  saveInfo,
  saveStop,
  stoppedRuns,
} from "./fakeBots";
import {
  insuranceDraft,
  insuranceFile,
  insuranceReports,
  insuranceSources,
  insuranceStarted,
} from "./fakeInsurance";
import { manyBots, manyDocuments, manyRun, manyRuns, manySets, manyTurns } from "./fakeMany";
import type {
  Admin,
  ApiError,
  Bot,
  BotAnswer,
  Compare,
  ConversationTurn,
  DocumentPage,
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
import rerunChanges from "@/fixtures/rerun-changes.json";
import conversations from "@/fixtures/conversations.json";
import adminJson from "@/fixtures/admin.json";
import draftJson from "@/fixtures/question-draft.json";

const report = reportJson as Report;

// 진짜 서버처럼 조금 기다렸다 주면, 화면의 "불러오는 중" 상태도 미리 볼 수 있어요.
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

function fail(code: string, message: string): never {
  const error: ApiError = { code, message };
  throw error;
}

// ── 다른 검사의 리포트. 이번 버전(7)에서 몇 답만 바꿔 만들어요 ──

const RANK: Record<Grade, number> = { correct: 2, partial: 1, wrong: 0, missed: 0 };
const ORDER = ["wrong", "missed", "partial", "correct", null]; // 서버가 주는 순서: 틀린 것부터
const count = (turns: ReportTurn[], grade: Grade) => turns.filter((t) => t.grade === grade).length;
/** 진짜 서버처럼, 채점한 답이 없으면 null */
const rate = (n: number, all: number) => (all ? Math.round((n / all) * 100) / 100 : null);

type Head = Pick<Report, "judgeRunId" | "runId" | "bot" | "questionSet">;

/** 문항으로 요약 숫자를 다시 세어 리포트를 만들어요 */
function makeReport(head: Head, turns: ReportTurn[]): Report {
  const [correct, partial, wrong, missed] = (
    ["correct", "partial", "wrong", "missed"] as const
  ).map((grade) => count(turns, grade));
  const judged = correct + partial + wrong + missed;
  const types = [...new Set(turns.map((t) => t.type))];
  return {
    ...report,
    ...head,
    summary: {
      ...report.summary,
      total: turns.length,
      judged,
      judgeFailed: turns.length - judged,
      correct,
      partial,
      wrong,
      missed,
      correctRate: rate(correct, judged),
      score: rate(correct + partial / 2, judged),
      wrongRate: rate(wrong + missed, judged),
    },
    byType: types.map((type) => {
      const same = turns.filter((t) => t.type === type);
      return {
        type,
        total: same.length,
        correct: count(same, "correct"),
        partial: count(same, "partial"),
        wrong: count(same, "wrong"),
        missed: count(same, "missed"),
      };
    }),
    turns: [...turns].sort((a, b) => ORDER.indexOf(a.grade) - ORDER.indexOf(b.grade)),
  };
}

const withChanges = (changes: object): ReportTurn[] =>
  report.turns.map((turn) => {
    const change = changes[turn.questionId];
    return change ? { ...turn, highlights: [], missingPoints: [], ...change } : turn;
  });

const makeBase = () =>
  makeReport(
    {
      judgeRunId: 5,
      runId: 2,
      bot: { ...report.bot, botId: 1, version: "v1" },
      questionSet: report.questionSet,
    },
    withChanges(baseChanges),
  );

// 같은 버전을 여러 번 검사한 기록과 두 번째 봇. 위의 답 몇 개만 바꿔 만들어요
const KAKAO = 9;
const KAKAO_BOT = { ...report.bot, botId: KAKAO, name: "도서관 카톡봇", version: "v1" };
const { q05: _fixedLater, ...firstTry } = baseChanges;
const { q02, q10, q17, q22 } = baseChanges;

const makeOlder = () => ({
  1: makeReport(
    { judgeRunId: 1, runId: 11, bot: KAKAO_BOT, questionSet: report.questionSet },
    withChanges({ ...rerunChanges, q02, q10, q17, q22 }),
  ),
  2: makeReport(
    {
      judgeRunId: 2,
      runId: 12,
      bot: { ...report.bot, botId: 1, version: "v1" },
      questionSet: report.questionSet,
    },
    withChanges(firstTry),
  ),
  6: makeReport(
    { judgeRunId: 6, runId: 16, bot: KAKAO_BOT, questionSet: report.questionSet },
    withChanges({ ...rerunChanges, q02, q10 }),
  ),
});

// ── 화면에서 새로 시작한 검사 ──
// 저장하는 곳이 없어서 번호에 시작 시각 · 봇 · 시험지를 담아요. 한 문항에 2초씩(긴 시험지는 0.4초씩) 채점되는 척해요.

const LIVE_FROM = Date.parse("2026-12-01T00:00:00+09:00");
const LIVE_MIN = 1000; // 이보다 작은 번호는 위의 정해진 예시 검사
const turnMs = (id: number) =>
  manySets.some((set) => set.questionSetId === id % 100) ? 400 : 2000;
const FIRST_NEW_BOT = 500; // 이보다 작은 번호는 정해진 예시 봇
const MAX_NEW_BOTS = 20; // 쿠키에 적을 수 있는 만큼만
const GENERATED_SET = 2; // 문서로 만든 질문
const GENERATED_FROM = 21; // 그 답을 가져오는 예시 평가
const CUT = 1e12; // 검토에서 뺀 질문을 번호 맨 앞에 비트로 담아요
const UPLOADED_SET = 90; // 90 ~ 99는 올린 테스트 케이스. 결과는 예시 평가로 보여 줘요

/** 예시 결과를 가져올 평가. 문서로 만들었거나 올린 것은 모두 같은 예시를 써요 */
const sourceSet = (setId: number) =>
  setId === GENERATED_SET || setId >= UPLOADED_SET ? GENERATED_FROM : setId;

/** questionSetId가 1000 이상이면 앞자리는 뺀 질문이에요 (saveQuestionReview) */
const newLiveId = (botId: number, questionSetId: number) =>
  Math.floor(questionSetId / 1000) * CUT +
  Math.floor((Date.now() - LIVE_FROM) / 1000) * 100_000 +
  botId * 100 +
  (questionSetId % 1000);

const liveStart = (id: number) => LIVE_FROM + Math.floor((id % CUT) / 100_000) * 1000;
const liveDone = (id: number) => stops[id] ?? Math.floor((Date.now() - liveStart(id)) / turnMs(id));

/** 멈춘 평가: 번호 → 멈출 때까지 채점한 수. 쿠키에서 읽어요 */
let stops: Record<number, number> = {};
const readStops = async () => void (stops = await stoppedRuns());

/** 문서로 만든 질문의 결과: 검토에서 뺀 것만 빼고 예시 평가의 답을 그대로 써요 */
const generatedTurns = (id: number): ReportTurn[] =>
  insuranceReports[GENERATED_FROM].turns.filter((_, i) => !(Math.floor(id / CUT) & (1 << i)));
const liveBot = (id: number) => Math.floor(id / 100) % 1000;

function liveReport(id: number): Report {
  const botId = liveBot(id);
  const setId = id % 100;
  const generated = setId === GENERATED_SET;
  const many = manyBots.find((bot) => bot.botId === botId);
  const bot = many
    ? { ...report.bot, botId, name: many.name, version: many.version }
    : botId === KAKAO
      ? KAKAO_BOT
      : (insuranceReports[botId]?.bot ?? { ...report.bot, botId, version: `v${botId}` });
  const manySet = manySets.find((set) => set.questionSetId === setId);
  if (manySet)
    return makeReport(
      { judgeRunId: id, runId: id, bot, questionSet: manySet },
      manyTurns(report.turns, manySet, id, many?.kind),
    );
  const source = insuranceReports[sourceSet(setId)];
  if (source) {
    const turns = generated ? generatedTurns(id) : source.turns;
    const made = makeReport(
      {
        judgeRunId: id,
        runId: id,
        bot,
        questionSet: generated
          ? { questionSetId: GENERATED_SET, name: "문서로 만든 테스트 케이스" }
          : setId >= UPLOADED_SET
            ? { questionSetId: setId, name: "올린 테스트 케이스 (예시 결과)" }
            : source.questionSet,
      },
      turns,
    );
    const { ask: _, causes, ...extra } = source.extra;
    // 원인 묶음은 질문 번호로 적혀 있어서, 뺀 질문이 있으면 안 보여 줘요
    made.extra = {
      ...extra,
      endpoint: insuranceReports[botId]?.extra.endpoint,
      ...(turns.length === source.turns.length && liveDone(id) >= turns.length && { causes }),
    };
    return made;
  }
  return makeReport(
    {
      judgeRunId: id,
      runId: id,
      bot,
      questionSet: report.questionSet,
    },
    withChanges(rerunChanges),
  );
}

/** 진행 화면을 연 검사만 검사 기록에 넣어요. 개발 서버를 껐다 켜면 비워져요 */
const store = globalThis as { fakeLiveRuns?: Set<number> };
const liveRuns = (store.fakeLiveRuns ??= new Set());

/** 실시간 테스트 메뉴를 열 때 보여 주는 움직이는 예시. 도는 중이면 그대로, 끝났으면 새로 시작해요.
    again: 새로고침한 검사의 번호. 같은 봇과 시험지로 처음부터 다시 해요 */
export function exampleRun(again?: number): number | null {
  const old = again >= LIVE_MIN ? again : Math.max(0, ...liveRuns);
  if (!again && old && liveDone(old) < liveReport(old).summary.total) return old;
  const id = again && old ? newLiveId(liveBot(old), old % 100) : newLiveId(3, 1);
  if (again) liveRuns.delete(old); // 다시 볼 때마다 검사 기록에 쌓이지 않게
  liveRuns.add(id);
  return id;
}

const REPORTS: Record<number, Report> = {
  7: report,
  5: makeBase(),
  ...makeOlder(),
  ...insuranceReports,
};

/** "예시 많이"의 검사. 한 번 만든 것은 다시 만들지 않아요 */
const manyReports = new Map<number, Report>();
function manyReport(id: number): Report {
  const { bot, set, startedAt: _, ...run } = manyRun(id);
  const made =
    manyReports.get(id) ??
    makeReport(
      {
        judgeRunId: run.id,
        runId: run.id,
        bot: { ...report.bot, botId: bot.botId, name: bot.name, version: bot.version },
        questionSet: { questionSetId: set.questionSetId, name: set.name },
      },
      manyTurns(report.turns, set, id, bot.kind),
    );
  if (bot.kind === "noDocuments") made.warnings = ["no_documents"];
  manyReports.set(id, made);
  return made;
}

/** 도는 중인 평가: 앞에서부터 채점이 끝난 것만 담아요 */
function soFar(all: Report, done: number): Report {
  const { judgeRunId, runId, bot, questionSet, turns, extra } = all;
  const part = makeReport({ judgeRunId, runId, bot, questionSet }, byId(turns).slice(0, done));
  return { ...part, extra };
}

const findReport = (id: number) => {
  const many = manyRun(id);
  if (many && many.status !== "done") return soFar(manyReport(id), many.done);
  if (id >= LIVE_MIN && liveDone(id) < liveReport(id).summary.total)
    return soFar(liveReport(id), liveDone(id));
  if (id === 9)
    return soFar(
      { ...report, judgeRunId: 9, runId: 4, bot: { ...report.bot, botId: 3, version: "v3" } },
      DONE,
    );
  if (manyRun(id)?.status === "done") return manyReport(id);
  if (id >= LIVE_MIN && liveDone(id) >= liveReport(id).summary.total) return liveReport(id);
  return REPORTS[id] ?? fail("judge_run_not_found", "채점 결과를 찾지 못했어요");
};

/** 화면에서 등록한 봇의 검사면 그 봇의 이름과 버전을 보여 줘요 */
async function named(found: Report): Promise<Report> {
  const bot = (await addedBots()).find((b) => b.botId === found.bot.botId);
  return bot ? { ...found, bot: { ...found.bot, name: bot.name, version: bot.version } } : found;
}

export async function getReport(judgeRunId: number, signal?: AbortSignal): Promise<Report> {
  await Promise.all([wait(300), readStops()]);
  signal?.throwIfAborted();
  return named(findReport(judgeRunId));
}

/** 새로 시작한 평가도 봇이 본 쪽은 예시 평가에서 가져와요 */
const sourceOf = (id: number) => (id < LIVE_MIN ? id : sourceSet(id % 100));

export async function getTurn(
  judgeRunId: number,
  turnId: number,
  signal?: AbortSignal,
): Promise<TurnDetail> {
  await Promise.all([wait(300), readStops()]);
  signal?.throwIfAborted();
  const turn =
    findReport(judgeRunId).turns.find((t) => t.turnId === turnId) ??
    fail("turn_not_found", "문항을 찾지 못했어요");
  // 되묻기가 있던 문항만 conversations.json에 대화가 있고, 나머지는 질문 한 번 · 답 한 번이에요
  const conversation = (conversations as Record<string, ConversationTurn[]>)[turnId] ?? [
    { seq: 1, kind: null, prompt: turn.question, answer: turn.answer },
  ];
  return { ...turn, conversation, botSources: insuranceSources(sourceOf(judgeRunId), turnId) };
}

// ── 검사 기록 · 진행 ──

const STARTED = {
  2: "2026-12-11T10:30:00+09:00",
  1: "2026-12-11T16:00:00+09:00",
  6: "2026-12-12T17:20:00+09:00",
  5: "2026-12-12T14:00:00+09:00",
  7: "2026-12-15T14:00:00+09:00",
  9: "2026-12-16T10:20:00+09:00",
};
const startedAt = (id: number): string =>
  insuranceStarted(id) ??
  STARTED[id] ??
  manyRun(id)?.startedAt ??
  new Date(liveStart(id)).toISOString();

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
  correct: summary.correct,
  wrong: summary.wrong,
  missed: summary.missed,
  startedAt: startedAt(judgeRunId),
});

/** 돌고 있는 검사 (runId 4): 앞 12개는 채점이 끝났고 13번째를 채점하는 중 */
const DONE = 12;
const byId = (turns: ReportTurn[]) =>
  [...turns].sort((a, b) => a.questionId.localeCompare(b.questionId));
const inOrder = byId(report.turns);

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
      answer: turn.answer,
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

async function liveRun(id: number): Promise<JudgeRun> {
  const run = doneRun(await named(liveReport(id)));
  const done = liveDone(id);
  if (id in stops) return doneRun(await named(soFar(liveReport(id), done)));
  if (done >= run.total) return run;
  return { ...run, status: "running", judged: done, correctRate: null, wrong: 0, missed: 0 };
}

function manyJudgeRun({ id, status, done }: (typeof manyRuns)[number]): JudgeRun {
  const run = doneRun(manyReport(id));
  if (status === "done") return run;
  return { ...run, status, judged: done, correctRate: null, wrong: 0, missed: 0 };
}

export async function getJudgeRuns(): Promise<JudgeRun[]> {
  await Promise.all([wait(300), readStops()]);
  const running: JudgeRun = {
    ...doneRun(report),
    judgeRunId: 9,
    runId: 4,
    botId: 3,
    botVersion: "v3",
    status: "running",
    judged: DONE,
    correctRate: null,
    wrong: 0,
    missed: 0,
    startedAt: STARTED[9],
  };
  // 새로 등록한 봇은, 등록한 뒤에 시작한 검사만 그 봇의 것이에요
  const added = await addedBots();
  const mine = [...liveRuns].filter((id) => {
    const botId = liveBot(id);
    const bot = added.find((b) => b.botId === botId);
    return botId < FIRST_NEW_BOT || (bot && liveStart(id) >= bot.addedAt * 1000);
  });
  const live = await Promise.all(mine.map(liveRun));
  if (await isMany()) return [...live, ...manyRuns.map(manyJudgeRun)];
  return [...live, running, ...Object.values(REPORTS).map(doneRun)];
}

export async function getRun(runId: number): Promise<Run> {
  await wait(300);
  if (runId >= LIVE_MIN) liveRuns.add(runId);
  const many = manyRun(runId);
  const run =
    (many ? manyJudgeRun(many) : (await getJudgeRuns()).find((r) => r.runId === runId)) ??
    fail("run_not_found", "검사를 찾지 못했어요");
  const { judgeRunId, status, total, judged, startedAt } = run;
  const running = status === "running";
  const ended = status === "done" || status === "failed";
  return {
    runId,
    judgeRunId,
    status,
    total,
    answered: running ? judged + 1 : total,
    judged,
    startedAt,
    finishedAt: ended ? startedAt : null,
  };
}

export async function getRunTurns(runId: number): Promise<RunTurn[]> {
  await Promise.all([wait(300), readStops()]);
  if (runId === 4) return inOrder.map((turn, i) => toRunTurn(turn, i, DONE));
  const many = manyRun(runId);
  if (many)
    return byId(manyReport(runId).turns).map((turn, i) => {
      const row = toRunTurn(turn, i, many.done);
      return many.status === "running" || row.state !== "judging"
        ? row
        : { ...row, state: "waiting" }; // 기다리거나 멈춘 검사에는 채점 중인 질문이 없어요
    });
  if (runId >= LIVE_MIN)
    return byId(liveReport(runId).turns).map((turn, i) => {
      const passed = (Date.now() - liveStart(runId)) / turnMs(runId);
      const row = toRunTurn(turn, i, Math.floor(passed));
      // 앞 절반은 답을 기다리고, 뒤 절반은 답을 채점하는 척해요
      return row.state === "judging"
        ? { ...row, answer: passed % 1 < 0.5 ? null : turn.answer }
        : row;
    });
  const done = Object.values(REPORTS).find((r) => r.runId === runId);
  if (!done) fail("run_not_found", "검사를 찾지 못했어요");
  return byId(done.turns).map((turn, i, all) => toRunTurn(turn, i, all.length));
}

// ── 비교 ──

const toSide = (r: Report) => ({
  judgeRunId: r.judgeRunId,
  botVersion: r.bot.version,
  startedAt: startedAt(r.judgeRunId),
  judged: r.summary.judged,
  correctRate: r.summary.correctRate,
});

export async function getCompare(base: number, target: number): Promise<Compare> {
  await wait(300);
  const [before, after] = await Promise.all([base, target].map((id) => named(findReport(id))));
  const changedTurns = after.turns.flatMap((turn) => {
    const old = before.turns.find((t) => t.questionId === turn.questionId);
    if (!old?.grade || !turn.grade || RANK[old.grade] === RANK[turn.grade]) return [];
    const result = RANK[turn.grade] > RANK[old.grade] ? ("better" as const) : ("worse" as const);
    return [{ questionId: turn.questionId, result }];
  });
  return { warnings: [], base: toSide(before), target: toSide(after), changedTurns };
}

// ── 문서 · 시험지 · 직접 물어보기 ──

export async function getDocuments(signal?: AbortSignal): Promise<DocumentRow[]> {
  await wait(300);
  signal?.throwIfAborted();
  if (await isMany()) return manyDocuments;
  return [
    { ...insuranceFile, status: "done" },
    { documentId: 1, filename: "도서관_이용안내.pdf", pages: 4, status: "done" },
    { documentId: 3, filename: "휴관_안내문(스캔).pdf", pages: null, status: "failed" },
  ];
}

export async function getDocumentPages(documentId: number): Promise<DocumentPage[] | null> {
  if (documentId !== insuranceFile.documentId) return null;
  return (await import("@/fixtures/insurance-pages.json")).default as DocumentPage[];
}

/** 올린 척만 해요. 쪽수는 파일 글자에서 대충 세요 */
export async function uploadDocument(file: File): Promise<DocumentRow> {
  const text = new TextDecoder("latin1").decode(await file.arrayBuffer());
  if (!text.startsWith("%PDF")) fail("unsupported_file_type", "PDF 파일만 올릴 수 있어요");
  await wait(500);
  const pages = text.match(/\/Type\s*\/Page(?!s)/g)?.length ?? null;
  return { documentId: Date.now() % 1_000_000, filename: file.name, pages, status: "done" };
}

const toQuestion = (turn: ReportTurn): Question => ({
  questionId: turn.questionId,
  type: turn.type,
  text: turn.question,
  expectedAnswer: turn.expectedAnswer,
  goldSource: turn.evidence?.filename ?? null,
  goldPages: turn.evidence ? [turn.evidence.page] : null,
});

/** 브라우저에서 올린 시험지. 이 탭에만 담아 둬요 */
const SETS = "mk-fake-sets";
type Uploaded = Record<number, { name: string; questions: Question[] }>;
const uploadedSets = (): Uploaded =>
  typeof window === "undefined" ? {} : JSON.parse(sessionStorage.getItem(SETS) ?? "{}");

export async function getQuestions(questionSetId: number): Promise<Question[]> {
  await wait(300);
  if (questionSetId >= UPLOADED_SET) return uploadedSets()[questionSetId]?.questions ?? [];
  const many = manySets.find((set) => set.questionSetId === questionSetId);
  if (many) return manyTurns(report.turns, many, 0).map(toQuestion);
  const source = insuranceReports[questionSetId === GENERATED_SET ? GENERATED_FROM : questionSetId];
  return (source?.turns ?? inOrder).map(toQuestion);
}

/** 두 글자씩 잘라 겹치는 수로 가장 비슷한 예시 질문을 찾아, 그 답을 돌려줘요 */
const pairs = (text: string) => {
  const t = text.replace(/[^가-힣a-z0-9]/gi, "");
  return new Set(Array.from({ length: Math.max(0, t.length - 1) }, (_, i) => t.slice(i, i + 2)));
};

/** 연결이 안 되는 모습을 볼 수 있는 예시 주소 (끝이 /off · /question · /answer) */
const tried = new Map<number, NewBot>();
function failLikeBot(botId: number) {
  const bot = tried.get(botId);
  if (bot?.endpoint.endsWith("/off")) fail("bot_unreachable", "봇 주소에 연결하지 못했어요");
  if (bot?.endpoint.endsWith("/question") && !bot.request?.questionField)
    fail("bot_error", "봇이 422 에러를 돌려줬어요");
  if (bot?.endpoint.endsWith("/answer") && !bot.response?.answerPath)
    fail("bot_bad_response", "봇 답에서 답 칸을 찾지 못했어요");
}

export async function askBot(
  botId: number,
  question = "안녕하세요",
  signal?: AbortSignal,
): Promise<BotAnswer> {
  await wait(700);
  signal?.throwIfAborted();
  failLikeBot(botId);
  if (question === "안녕하세요")
    return { question, answer: "안녕하세요! 무엇을 도와드릴까요?", sources: [] };
  const asked = pairs(question);
  const [best] = report.turns
    .filter((t) => t.answer !== null)
    .map((turn) => ({ turn, same: [...pairs(turn.question)].filter((p) => asked.has(p)).length }))
    .sort((a, b) => b.same - a.same);
  if (best.same < 3) return { question, answer: "그건 이용 안내에서 찾지 못했어요.", sources: [] };
  const { answer, evidence, grade } = best.turn;
  // 모른다고 한 답에는 봇이 댄 근거가 없어요
  const sources =
    evidence && grade !== "missed"
      ? [{ source: evidence.filename, page: evidence.page, text: evidence.text }]
      : [];
  return { question, answer, sources };
}

// ── 봇 등록 · 시험지 올리기 · 검사 시작 (봇 이름만 쿠키에 적고, 나머지는 된 것처럼만 답해요) ──

const LIBRARY_INFO = {
  endpoint: "https://library-bot.example.com/chat",
  profile: {
    topic: "도서관 이용 안내 (대출, 반납, 휴관일, 열람실)",
    audience: "도서관을 처음 쓰는 주민",
    instructions:
      "너는 도서관 안내원이야. 해요체로 짧게 답해.\n안내문에 있는 내용만 말하고, 없으면 모른다고 해.",
  },
};
const KAKAO_INFO = {
  endpoint: "https://kakao-bot.example.com/skill",
  profile: { topic: "카카오톡으로 하는 도서관 안내" }, // 예시: 대상과 지시문은 안 적은 봇
};

export async function getBots(): Promise<Bot[]> {
  const runs = await getJudgeRuns();
  const many = await isMany();
  const bots = new Map<number, Bot>(
    many
      ? manyBots.map(({ kind: _, ...bot }) => [bot.botId, bot])
      : runs.map((run) => [
          run.botId,
          {
            botId: run.botId,
            name: run.botName,
            version: run.botVersion,
            ...(insuranceReports[run.botId]
              ? { endpoint: `https://${insuranceReports[run.botId].extra.endpoint}`, profile: null }
              : run.botId === KAKAO
                ? KAKAO_INFO
                : LIBRARY_INFO),
            documentsChanged: run.botId === KAKAO, // 예시: 카톡봇은 검사한 뒤에 문서가 바뀌었어요
          },
        ]),
  );
  const infos = await addedInfo();
  for (const { botId, name, version } of await addedBots()) {
    const info = infos.find((row) => row.botId === botId);
    bots.set(botId, { botId, name, version, ...info });
  }
  return [...bots.values()];
}

export async function createBot(input: NewBot): Promise<Bot> {
  const { name, version } = input;
  await wait(300);
  const [added, all] = await Promise.all([addedBots(), getBots()]);
  if (all.some((bot) => bot.name === name && bot.version === version))
    fail("bot_version_taken", "같은 이름과 버전의 봇이 이미 있어요");
  if (added.length >= MAX_NEW_BOTS)
    fail("fake_full", `예시 화면에서는 봇을 ${MAX_NEW_BOTS}개까지만 등록할 수 있어요.`);
  const botId = FIRST_NEW_BOT + added.length;
  const bot = { botId, name, version };
  const { endpoint } = input;
  const profile = Object.keys(input.profile).length ? input.profile : null;
  tried.set(botId, input);
  saveInfo({ botId, endpoint, profile }, await addedInfo());
  saveBots([...added, { ...bot, addedAt: Math.floor(Date.now() / 1000) }]);
  return { ...bot, endpoint, profile };
}

/** 정답 파일의 한 줄: [질문 번호, 정답] */
function readKey(line: string, i: number): [string, string | null] {
  try {
    const row = JSON.parse(line);
    return [String(row.id), row.gold_answer || null];
  } catch {
    fail("invalid_jsonl", `정답 파일의 ${i + 1}번째 줄을 읽지 못했어요`);
  }
}

/** 진짜 서버처럼, 틀린 줄이 있으면 몇 번째 줄인지 알려 줘요 */
function readLine(line: string, i: number): Question {
  let row: Record<string, unknown> | null = null;
  try {
    row = JSON.parse(line);
  } catch {
    // 아래에서 같이 알려 줘요
  }
  if (!row || typeof row !== "object")
    fail("invalid_jsonl", `${i + 1}번째 줄을 읽지 못했어요. 한 줄에 질문을 하나씩 적어 주세요`);
  if (typeof row.text !== "string" || !row.text.trim())
    fail("invalid_question", `${i + 1}번째 줄에 질문이 없어요`);
  return {
    questionId: String(row.id ?? i + 1),
    type: (row.type as Question["type"]) ?? "short",
    text: row.text,
    expectedAnswer: (row.gold_answer as string) || null,
    goldSource: null,
    goldPages: null,
  };
}

export async function uploadQuestionSet(
  name: string,
  file: File,
  keyFile?: File,
): Promise<QuestionSet> {
  await wait(300);
  const read = async (f: File) => (await f.text()).trimEnd().split(/\r?\n/);
  let questions = (await read(file)).map(readLine);
  if (keyFile) {
    const keys = new Map((await read(keyFile)).map(readKey));
    if (keys.size !== questions.length || questions.some((q) => !keys.has(q.questionId)))
      fail("question_key_mismatch", "시험지와 정답 파일의 질문 번호(id)가 서로 달라요");
    questions = questions.map((q) => ({ ...q, expectedAnswer: keys.get(q.questionId) }));
  }
  const sets = uploadedSets();
  if (Object.values(sets).some((set) => set.name === name))
    fail("question_set_name_taken", "같은 이름의 시험지가 이미 있어요");
  const questionSetId = UPLOADED_SET + Object.keys(sets).length;
  if (questionSetId > 99)
    fail("fake_full", "예시 화면에서는 시험지를 10개까지만 추가할 수 있어요.");
  sessionStorage.setItem(SETS, JSON.stringify({ ...sets, [questionSetId]: { name, questions } }));
  return {
    questionSetId,
    name,
    total: questions.length,
    withAnswer: questions.filter((q) => q.expectedAnswer).length,
  };
}

export async function startRun(
  botId: number,
  questionSetId: number | null,
  _documentIds?: number[],
): Promise<StartedRun> {
  await wait(300);
  const id = newLiveId(botId, questionSetId ?? GENERATED_SET);
  return { runId: id, judgeRunId: id, status: "running" };
}

export async function stopRun(runId: number): Promise<{ status: string }> {
  await readStops();
  saveStop(runId, liveDone(runId), stops);
  return { status: "stopped" };
}

// ── 오판정 신고 · 관리자 (합의 전) ──

export const canReport = true;

export async function reportTurn(_judgeRunId: number, _turnId: number): Promise<void> {
  await wait(300);
}

export async function getAdmin(): Promise<Admin> {
  await wait(300);
  return adminJson as Admin;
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
  const making = Date.now() - draftId < MAKING_MS;
  return {
    draftId,
    botId,
    status: making ? "running" : "done",
    document: {
      documentId: insuranceFile.documentId,
      filename: insuranceFile.filename,
      pageCount: insuranceFile.pages,
    },
    questions: making ? [] : insuranceDraft,
    spares: [],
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
  const kept = new Set(questions.map((q) => q.questionId));
  const cut = insuranceDraft.reduce((sum, q, i) => sum + (kept.has(q.questionId) ? 0 : 1 << i), 0);
  return {
    questionSetId: cut * 1000 + GENERATED_SET,
    name: "문서로 만든 테스트 케이스",
    total: questions.length,
    withAnswer,
  };
}
