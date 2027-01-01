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
  chunkId: string;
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
  /** 정답 근거 전부 (api.md). 첫 번째가 evidence예요. 예전 기록에는 없어요 */
  evidenceList?: EvidenceQuote[];
  /** 에이전트 평가의 단계 (api.md). 점수는 본 시험(regression)만 세요. 시험지 평가는 null */
  stage?: string | null;
  /** 질문이나 정답이 잘못돼서 점수에서 뺀 이유 */
  excludedReason?: string | null;
  /** 채점이 엇갈려 사람이 봐야 하면 true (api.md). grade는 null이에요 */
  needsReview?: boolean;
  /** 틀린 원인 (api.md). 서버는 원인 분석(#363)이 붙기 전까지 null이에요. 칸 모양은 합의 전 */
  cause?: Cause | null;
  /** 합의 전. 목록에 짧게 보여 줄 정답 ("15일 이내") */
  shortAnswer?: string;
  /** 합의 전. 틀린 곳을 더 물어본 질문. 점수에는 안 들어가요 */
  followups?: Followup[];
};

export type EvidenceQuote = { documentId: number; filename: string; page: number; quote: string };

export type CauseCode = "not_found" | "misused" | "made_up" | "document" | "blocked" | "unknown";

/** 합의 전. agent/judge/cause_agent.py의 결과와 같은 이름을 써요 */
export type Cause = {
  cause: CauseCode;
  sure: boolean; // true = 확실, false = 추정
  by?: "code" | "agent"; // 원인을 찾은 쪽. 없으면 에이전트
  brief?: string; // 목록에 보여 줄 한 줄. 없으면 reason을 써요
  reason: string;
  quote?: { page: number | null; text: string } | null;
  steps?: { action: string; input: string; why?: string; result: string }[];
};

/** 합의 전 */
export type Followup = {
  question: string;
  why: string; // 왜 이걸 더 물었는지
  grade: Grade | null;
  answer: string;
  highlights: Highlight[];
  expectedAnswer: string;
  page: number | null;
};

/** 합의 전. 비슷하게 틀린 답 묶음. numbers는 turns의 순서(1부터) */
export type CauseGroup = {
  name: string;
  note: string;
  text: string;
  followup: string | null;
  numbers: number[];
};

/** 합의 전. PDF 한 쪽의 그림과, 그 위에 형광펜을 칠할 글자 자리.
 *  words: [왼쪽, 위, 오른쪽, 아래, 글자]. 자리는 쪽 너비 · 높이의 % */
export type DocumentPage = {
  page: number;
  image: string;
  words: [number, number, number, number, string][];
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
  /** 합의 전. 서버는 아직 안 줘요. 없으면 그 칸을 숨겨요 */
  extra?: {
    endpoint?: string;
    ask?: string; // 평가를 시작할 때 부탁한 말
    answerSec?: number; // 봇이 답하는 데 걸린 평균 시간
    judgeModel?: string;
    causes?: CauseGroup[];
    document?: { filename: string; pageCount: number };
  };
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

export type BotSource = { source: string | null; page: number | null; text: string | null };

/** 리포트 turns 한 줄과 같은 칸 + 대화 전체 + 봇이 댄 근거 */
export type TurnDetail = ReportTurn & {
  conversation: ConversationTurn[];
  botSources: BotSource[];
};

// ── B. 진행  GET /api/runs/{runId} · /turns ──

export type RunStatus = "queued" | "running" | "done" | "failed" | "stopped";

export type Run = {
  runId: number;
  judgeRunId: number;
  status: RunStatus;
  total: number;
  answered: number;
  judged: number;
  startedAt: string;
  finishedAt: string | null;
  /** 아래 넷은 예시 데이터에 없어요 (api.md "진행"의 표) */
  failReason?: string | null;
  stopReason?: string | null;
  stopRequested?: boolean;
  /** done이지만 덜 끝낸 이유 */
  incomplete?: { reason: string; planned: number; graded: number } | null;
};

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
  /** PDF만 넣어 평가하면서 서버가 만든 질문. 다시 고를 수 없고, 도는 동안 total이 같이 늘어요 */
  autoQuestionSet?: boolean;
  status: RunStatus;
  total: number;
  judged: number;
  correctRate: number | null; // 채점한 답이 없으면 null
  correct?: number; // 합의 전. 서버는 아직 안 줘요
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
  status: Exclude<RunStatus, "stopped">;
};

// ── 관리자 (합의 전: 서버 API가 아직 없어요. 예시 화면에만 있어요) ──

export type AdminRun = {
  id: number;
  bot: string;
  user: string;
  status: RunStatus;
  progress: string; // "10개" · "8 / 20개"
  why: string | null; // 실패한 까닭 한 줄
  duration: string;
  costUsd: number | null;
  startedAt: string;
  markerVersion: string;
  failure: { step: string; error: string; at: string; where: string } | null;
  steps: { name: string; time: string; costUsd: number | null }[];
  cases: { verdict: string; reported: boolean; answer: string; judge: string; costUsd: number }[];
};

export type AdminUser = {
  name: string;
  joinedAt: string;
  runs: number;
  limit: number | null; // 한 달에 할 수 있는 평가 수. null이면 제한 없음
  failed: number;
  costUsd: number;
  lastRunAt: string | null;
};

/** 오판정 신고 한 건 */
export type AdminReport = {
  question: string;
  verdict: string;
  user: string;
  at: string;
  markerVersion: string;
  answer: string;
  evidence: string;
  runId: number;
};

export type Admin = {
  today: string;
  costLimitUsd: number;
  runs: AdminRun[];
  users: AdminUser[];
  reports: AdminReport[];
  days: { day: string; costUsd: number; runs: number }[];
  graders: { version: string; note: string; labelMatch: number }[];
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
  status: RunStatus;
  questions: DraftQuestion[];
  /** 질문을 만든 문서. 오른쪽 원문에 펴요 */
  document?: { documentId: number; filename: string; pageCount: number };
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
