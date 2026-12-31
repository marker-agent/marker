// 서버(FastAPI)와 주고받는 모양. docs/api.md · docs/data-format.md와 칸 이름을 똑같이 써요.
// 타입은 이 파일에만 적어요. 다른 파일은 여기서 가져다 써요.

// ── 공통 ──────────────────────────────────────────

/** 질문 종류 (data-format.md "질문") */
export type QuestionType = "short" | "condition" | "trap" | "ambiguous" | "false_premise";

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
  chunkId: string | null; // 문장이 조각 둘에 걸치면 null
  documentId: number;
  filename: string;
  page: number;
  text: string;
};

/** 리포트의 문항 한 줄. 예전 WrongTurn이에요 (12/17부터 틀린 것만이 아니라 전부) */
export type ReportTurn = {
  turnId: number | null; // 봇 응답이 없으면 null
  questionId: string;
  attempt: number;
  type: QuestionType;
  question: string;
  answer: string | null; // 봇 응답이 없으면 null
  grade: Grade | null; // 칩에 쓰는 3칸 판정. null = 채점 못 함
  verdict: Verdict | null; // 칩 옆 작은 세부 이름
  reason: string | null;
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

// ── C-1. 문항 상세  GET /api/judge-runs/{judgeRunId}/turns/{turnId} ──

/** 대화 한 번. kind: null = 첫 질문, clarify = 되묻기, followup = 꼬리 질문 */
export type ConversationTurn = {
  seq: number;
  kind: "clarify" | "followup" | null;
  prompt: string; // MARKER가 보낸 말
  answer: string | null; // 봇이 한 말
};

export type BotSource = { source: string; page: number | null; text: string | null };

/** 리포트 turns 한 줄과 같은 칸 + 대화 전체 + 봇이 댄 근거 */
export type TurnDetail = ReportTurn & {
  conversation: ConversationTurn[];
  botSources: BotSource[];
};

// ── B. 진행  GET /api/runs/{runId} · /turns ──

/** 오래 걸리는 일(문서 읽기 · 질문 만들기 · 검사)의 상태 */
export type JobStatus = "queued" | "running" | "done" | "failed";

/** 검사에는 stopped(멈춤)도 있어요 */
export type RunStatus = JobStatus | "stopped";

export type Run = {
  runId: number;
  judgeRunId: number;
  status: RunStatus;
  total: number;
  answered: number;
  judged: number;
  startedAt: string;
  finishedAt: string | null;
  /** 멈춘 까닭: 사용자가 멈춤 · 2시간이 지나 스스로 멈춤. stopped가 아니면 null */
  stopReason: "user" | "time_limit" | null;
  /** 멈추기를 눌렀는데 하던 질문을 끝내는 중이면 status는 running, 이 값은 true예요 */
  stopRequested: boolean;
};

/** 멈추기  POST /api/runs/{runId}/stop */
export type StoppedRun = { runId: number; status: RunStatus; stopRequested: boolean };

/** 질문마다 지금 상태. 지금 서버는 끝날 때 한꺼번에 저장해서, 도는 동안에는 모두 waiting이에요 */
export type RunTurn = {
  questionId: string;
  attempt: number;
  turnId: number | null;
  type: QuestionType;
  question: string;
  state: "waiting" | "judging" | "judged" | "failed" | "excluded";
  grade: Grade | null;
  verdict: Verdict | null;
  evidence: { documentId: number; filename: string; page: number } | null;
  clarifyCount: number | null;
  /** 봇 답. 서버는 아직 안 줘서 예시 화면에만 있어요. null이면 답을 기다리는 중 */
  answer?: string | null;
};

// ── 검사 기록  GET /api/projects/{projectId}/judge-runs ──

export type JudgeRun = {
  judgeRunId: number;
  runId: number;
  botId: number;
  botName: string;
  botVersion: string;
  questionSetId: number;
  questionSetName: string;
  /** 검사하면서 질문을 만든 것. 이 시험지로 다시 검사할 수 없어서 고르는 목록에서 빼요 */
  autoQuestionSet: boolean;
  status: RunStatus;
  total: number;
  judged: number;
  correctRate: number | null; // 채점한 답이 없으면 null
  wrong: number;
  missed: number;
  startedAt: string;
};

// ── D. 비교  GET /api/compare?base=&target= ──

export type CompareSide = {
  judgeRunId: number;
  botVersion: string;
  startedAt: string;
  judged: number;
  correctRate: number | null;
};

export type ChangedTurn = { questionId: string; result: "better" | "worse" };

export type Compare = {
  warnings: string[];
  base: CompareSide;
  target: CompareSide;
  changedTurns: ChangedTurn[];
};

// ── 문서  GET /api/projects/{projectId}/documents (서버는 아직) ──

export type DocumentRow = {
  documentId: number;
  filename: string;
  pages: number | null; // 글자를 읽는 중이면 null
  status: JobStatus;
};

// ── 시험지  GET /api/question-sets/{id}/questions (서버 PR 올라감) ──

export type Question = {
  questionId: string;
  type: QuestionType;
  text: string;
  expectedAnswer: string | null;
  goldSource: string | null;
  goldPages: number[] | null;
};

// ── 봇  GET · POST /api/projects/{projectId}/bots ──

/** 봇 설명서. 모두 선택이고, 칸 이름은 data-format.md "봇 설명서"와 같아요 */
export type BotProfile = {
  topic?: string;
  audience?: string;
  must?: string;
  must_not?: string;
  instructions?: string;
};

export type NewBot = {
  name: string;
  version: string;
  endpoint: string;
  request?: { questionField: string };
  response?: { answerPath: string };
  profile: BotProfile;
};

export type Bot = {
  botId: number;
  name: string;
  version: string;
  /** 서버의 봇 목록이 주는 칸. 예시 화면에서 오래된 봇은 비어 있을 수 있어요 */
  endpoint?: string;
  /** 봇 설명서를 하나도 안 적었으면 null */
  profile?: BotProfile | null;
  /** 합의 전. 마지막 검사 뒤에 문서가 바뀌었는지. 지금 서버는 안 줘요 */
  documentsChanged?: boolean;
};

// ── 시험지 올리기  POST /api/projects/{projectId}/question-sets ──

export type QuestionSet = {
  questionSetId: number;
  name: string;
  total: number;
  withAnswer: number;
};

// ── 검사 시작  POST /api/runs ──

export type StartedRun = { runId: number; judgeRunId: number; status: RunStatus };

// ── 직접 물어보기 · 연결 확인  POST /api/bots/{botId}/test (서버 PR 올라감) ──

export type BotAnswer = { question: string; answer: string; sources: BotSource[] };

// ── 질문 확인 (합의 전: 서버 API도, 아래 칸 이름도 아직 팀과 정하지 않았어요) ──

/** 합의 전. 문서로 만든 질문의 종류. 화면 이름은 lib/labels.ts의 SKILL_NAMES */
export type Skill =
  "직접 확인" | "조건 적용" | "예외 판단" | "근거 연결" | "전제 교정" | "문서에 없음";

/** 합의 전. 정답이 나온 문장. 두 쪽을 이어야 하면 두 개예요 */
export type Quote = { source: string; page: number; text: string };

/** 합의 전. 문서로 만든 질문 하나 */
export type DraftQuestion = {
  questionId: string;
  skill: Skill;
  text: string;
  goldAnswer: string | null; // null = 문서에 없는 내용이라 모른다고 해야 맞음
  quotes: Quote[];
  flags: string[]; // MARKER가 자신 없는 이유. 없으면 []
};

/** 합의 전. 질문을 만드는 일 하나. running이면 questions가 비어 있어요 */
export type QuestionDraft = {
  draftId: number;
  botId: number;
  status: JobStatus;
  questions: DraftQuestion[];
  spares: DraftQuestion[]; // "다른 질문으로"를 누르면 쓰는 예비 질문
};

/** 합의 전. 고친 질문 하나를 다시 검사한 결과 */
export type Recheck = {
  matches: boolean; // 정답이 문서와 맞는지
  documentAnswer: string | null; // 문서대로라면 이 답
};

/** 합의 전. 사용자가 고치거나 바꾼 기록 한 줄 */
export type ReviewEvent = {
  at: string;
  questionId: string;
  action: "edit" | "swap" | "drop";
  before: { text: string; goldAnswer: string | null };
  after: { questionId: string; text: string; goldAnswer: string | null } | null; // drop이면 null
  documentAnswer: string | null; // 정답이 문서와 달랐을 때 문서의 답
  keptOwnAnswer: boolean; // 문서와 달라도 내 정답을 그대로 뒀는지
};

/** 합의 전. 질문 확인을 마치고 서버에 보내는 것 */
export type QuestionReview = {
  questions: DraftQuestion[]; // 검사에 쓸 질문 (뺀 질문은 없음)
  checkedIds: string[]; // 사용자가 직접 확인한 질문. 나머지는 안 봤지만 괜찮은 것으로 봐요
  history: ReviewEvent[];
};
