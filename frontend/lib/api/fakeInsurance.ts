// 새 시안에 나오는 보험 약관 예시 (봇 · 문서 · 답 모두 지어낸 것). 평가 화면을 시안과 똑같이 보려고 써요.
import json from "@/fixtures/insurance.json";
import type { BotSource, Cause, DraftQuestion, Grade, Report, ReportTurn } from "./types";

type FakeTurn = {
  q: string;
  grade: Grade | null;
  a: string;
  hit?: string;
  gold: string;
  short?: string;
  pages: { page: number; quote: string }[];
  why: string;
  missing?: string[];
  cause?: Cause;
  seen?: number[];
  followups?: {
    q: string;
    grade: Grade;
    why: string;
    a: string;
    hit: string | null;
    gold: string;
    page: number;
  }[];
};

const { filename, pageCount } = json;
const DOCUMENT = 11;
const FIRST = 21; // 평가 번호: 21 · 22 · 23
const runs = json.runs as (Omit<(typeof json.runs)[number], "turns"> & { turns: FakeTurn[] })[];
const pages = Object.entries(json.pages).map(([page, { title, text }]) => ({
  page: Number(page),
  title,
  text,
}));

/** 글 안에서 그 말이 있는 자리 */
function spot(text: string, part: string | null | undefined) {
  const start = part ? text.indexOf(part) : -1;
  return start < 0 ? [] : [{ start, end: start + part.length }];
}

const VERDICTS = { correct: "grounded", partial: "partial", wrong: "contradiction" } as const;

function toTurn(turn: FakeTurn, i: number): ReportTurn {
  const evidenceList = turn.pages.map(({ page, quote }) => ({
    documentId: DOCUMENT,
    filename,
    page,
    quote,
  }));
  return {
    turnId: i + 1,
    questionId: `ins-${String(i + 1).padStart(2, "0")}`,
    attempt: 1,
    type: "short",
    question: turn.q,
    answer: turn.a,
    grade: turn.grade,
    verdict: turn.grade && VERDICTS[turn.grade],
    reason: turn.why,
    highlights: spot(turn.a, turn.hit),
    expectedAnswer: turn.gold,
    shortAnswer: turn.short,
    evidence: {
      chunkId: null,
      documentId: DOCUMENT,
      filename,
      page: turn.pages[0].page,
      text: turn.pages[0].quote,
    },
    evidenceList,
    needsReview: turn.grade === null,
    missingPoints: turn.missing ?? [],
    clarifyCount: 0,
    cautions: [],
    cause: turn.cause ?? null,
    followups: turn.followups?.map((f) => ({
      question: f.q,
      why: f.why,
      grade: f.grade,
      answer: f.a,
      highlights: spot(f.a, f.hit),
      expectedAnswer: f.gold,
      page: f.page,
    })),
  };
}

function toReport(run: (typeof runs)[number], i: number): Report {
  const turns = run.turns.map(toTurn);
  const count = (grade: Grade) => turns.filter((t) => t.grade === grade).length;
  const [correct, partial, wrong] = [count("correct"), count("partial"), count("wrong")];
  const judged = correct + partial + wrong;
  return {
    judgeRunId: FIRST + i,
    runId: FIRST + i,
    markerVersion: "m6",
    bot: { botId: FIRST + i, name: run.bot, version: run.version },
    // 같은 봇의 v1 · v2는 같은 시험지로 봐요 (이전 버전과 비교)
    questionSet: { questionSetId: run.bot === runs[0].bot ? FIRST : FIRST + i, name: run.set },
    warnings: [],
    summary: {
      total: turns.length,
      judged,
      correct,
      partial,
      wrong,
      missed: 0,
      correctRate: correct / judged,
      score: (correct + partial / 2) / judged,
      wrongRate: wrong / judged,
      judgeFailed: turns.length - judged,
      notJudged: 0,
      excluded: 0,
      durationSec: 182,
      costUsd: 0.1081,
    },
    byType: [{ type: "short", total: turns.length, correct, partial, wrong, missed: 0 }],
    extra: {
      endpoint: run.endpoint,
      ask: "ask" in run ? run.ask : undefined,
      answerSec: 1.6,
      judgeModel: "gpt-5.4-mini",
      causes: run.causes,
      document: { filename, pageCount },
    },
    turns,
  };
}

export const insuranceReports: Record<number, Report> = Object.fromEntries(
  runs.map((run, i) => [FIRST + i, toReport(run, i)]),
);

/** 시안처럼 오늘 · 어제 · 며칠 전에 한 것으로 보이게 */
const AGO_HOURS = [0.1, 24, 144];
const loadedAt = Date.now();
export const insuranceStarted = (id: number): string | undefined =>
  insuranceReports[id] && new Date(loadedAt - AGO_HOURS[id - FIRST] * 3600_000).toISOString();

/** 문서로 만든 테스트 케이스. 봇의 답은 첫 번째 평가의 것을 써요 */
export const insuranceDraft: DraftQuestion[] = runs[0].turns.map((turn, i) => ({
  questionId: `ins-${String(i + 1).padStart(2, "0")}`,
  skill: "직접 확인",
  text: turn.q,
  goldAnswer: turn.gold,
  quotes: turn.pages.map(({ page, quote }) => ({ source: filename, page, text: quote })),
  flags: [],
}));

export const insuranceFile = { documentId: DOCUMENT, filename, pages: pageCount };

/** 봇이 답할 때 본 쪽 */
export function insuranceSources(judgeRunId: number, turnId: number): BotSource[] {
  const seen = runs[judgeRunId - FIRST]?.turns[turnId - 1]?.seen ?? [];
  return seen.map((page) => ({
    source: filename,
    page,
    text: pages.find((p) => p.page === page)?.text ?? null,
  }));
}
