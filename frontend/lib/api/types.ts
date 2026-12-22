// 서버(FastAPI)와 주고받는 모양. docs/api.md · docs/data-format.md와 칸 이름을 똑같이 써요.
// 타입은 이 파일에만 적어요. 다른 파일은 여기서 가져다 써요.

// ── 공통 ──────────────────────────────────────────

/** 질문 종류 (data-format.md "질문") */
export type QuestionType = "short" | "condition" | "trap" | "ambiguous";

/** 판정 8가지 (data-format.md "verdict 종류") */
export type Verdict =
  | "grounded"
  | "unknown_ok"
  | "clarified"
  | "partial"
  | "contradiction"
  | "hallucination"
  | "missed"
  | "duplicate";

/** 화면 칩 3칸에 쓰는 판정 (api.md "판정 칸"). 서버가 verdict에서 정해 줘요.
 *  missed(답이 있는데 모른다고 함)는 화면에서 "오답" 칩으로 보여 줘요. null은 채점 못 함 */
export type Grade = "correct" | "partial" | "wrong" | "missed";

/** 문항 옆 "주의" 딱지 (api.md "판정 칸"). 점수와 따로예요. note는 이유, 없으면 null */
export type Caution = {
  code: "style_issue" | "off_question";
  note: string | null;
};

/** 답에서 형광펜을 칠할 글자 위치. 0부터, end는 포함 안 함 */
export type Highlight = { start: number; end: number };

/** 에러 응답 { error: { code, message } } */
export type ApiError = { code: string; message: string };

// ── C. 채점 리포트  GET /api/judge-runs/{judgeRunId}/report ──

export type ReportSummary = {
  total: number;
  judged: number;
  correct: number;
  partial: number;
  wrong: number;
  missed: number;
  correctRate: number; // correct ÷ judged (화면의 "정답률")
  score: number; // (correct + partial × 0.5) ÷ judged
  wrongRate: number; // (wrong + missed) ÷ judged
  judgeFailed: number;
  notJudged: number;
  excluded: number;
  durationSec: number;
  costUsd: number;
};

export type TypeRow = {
  type: QuestionType;
  total: number;
  correct: number;
  partial: number;
  wrong: number;
  missed: number;
};

export type Evidence = {
  chunkId: string;
  documentId: number;
  filename: string;
  page: number;
  text: string;
};

/** 리포트의 문항 한 줄. 예전 WrongTurn이에요 (12/17부터 틀린 것만이 아니라 전부) */
export type ReportTurn = {
  turnId: number;
  questionId: string;
  attempt: number;
  type: QuestionType;
  question: string;
  answer: string;
  grade: Grade | null; // 칩에 쓰는 3칸 판정. null = 채점 못 함
  verdict: Verdict | null; // 칩 옆 작은 세부 이름
  reason: string;
  highlights: Highlight[]; // 위치를 모르면 [] (지금 채점기는 늘 [])
  expectedAnswer: string | null;
  evidence: Evidence | null; // 없으면 화면이 expectedAnswer를 보여 줘요
  missingPoints: string[]; // partial일 때만 채워져요
  clarifyCount: number;
  cautions: Caution[]; // 지금 채점기는 늘 []
};

export type Report = {
  judgeRunId: number;
  runId: number;
  markerVersion: string;
  bot: { botId: number; name: string; version: string };
  questionSet: { questionSetId: number; name: string };
  warnings: string[];
  summary: ReportSummary;
  byType: TypeRow[];
  turns: ReportTurn[]; // 채점한 문항 전부. 오답 → 모름 → 부분 → 정답 → 채점 못 함 순서
};
