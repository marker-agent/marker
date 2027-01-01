// 진짜 API. FastAPI 서버를 fetch로 불러요.
import type {
  Admin,
  ApiError,
  Bot,
  BotAnswer,
  Compare,
  DocumentPage,
  DocumentRow,
  DraftQuestion,
  JudgeRun,
  NewBot,
  Question,
  QuestionDraft,
  QuestionReview,
  QuestionSet,
  Recheck,
  Report,
  Run,
  RunTurn,
  StartedRun,
  TurnDetail,
} from "./types";
import { PROJECT_ID } from "./project";

// 화면을 그리는 Next 서버는 FastAPI를 바로 부르고, 브라우저는 같은 주소의 /api로 불러요.
// 브라우저가 부른 /api는 next.config.ts의 rewrites가 FastAPI로 넘겨줘서 CORS 설정이 필요 없어요.
const BASE =
  typeof window === "undefined" ? (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000") : "";

// 모든 요청이 거치는 한 곳. 에러면 서버가 준 { error: { code, message } }를 던져요.
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}/api${path}`, init);
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    const error: ApiError = body?.error ?? {
      // 우리 에러 모양이 아닌 404 = 서버에 아직 없는 주소예요 (lib/orNotFound의 orSoon이 "준비 중"으로 바꿔요)
      code: res.status === 404 ? "not_built" : "network",
      message: `요청 실패 (${res.status})`,
    };
    throw error;
  }
  return res.json();
}

export function getReport(judgeRunId: number, signal?: AbortSignal): Promise<Report> {
  return request(`/judge-runs/${judgeRunId}/report`, { signal });
}

export function getTurn(
  judgeRunId: number,
  turnId: number,
  signal?: AbortSignal,
): Promise<TurnDetail> {
  return request(`/judge-runs/${judgeRunId}/turns/${turnId}`, { signal });
}

export function getJudgeRuns(): Promise<JudgeRun[]> {
  return request(`/projects/${PROJECT_ID}/judge-runs`);
}

export function getRun(runId: number): Promise<Run> {
  return request(`/runs/${runId}`);
}

export function getRunTurns(runId: number): Promise<RunTurn[]> {
  return request(`/runs/${runId}/turns`);
}

export function getCompare(base: number, target: number): Promise<Compare> {
  return request(`/compare?base=${base}&target=${target}`);
}

export function getDocuments(signal?: AbortSignal): Promise<DocumentRow[]> {
  return request(`/projects/${PROJECT_ID}/documents`, { signal });
}

/** PDF 쪽 그림. 서버에 생기기 전까지는 null이고, 화면은 근거 문장만 종이에 보여 줘요 */
export function getDocumentPages(_documentId: number): Promise<DocumentPage[] | null> {
  return Promise.resolve(null);
}

/** PDF 올리기. 글자를 읽는 일은 서버가 뒤에서 해서 status가 queued로 와요 */
export function uploadDocument(file: File): Promise<DocumentRow> {
  const body = new FormData();
  body.set("file", file);
  return request(`/projects/${PROJECT_ID}/documents`, { method: "POST", body });
}

export function getQuestions(questionSetId: number): Promise<Question[]> {
  return request(`/question-sets/${questionSetId}/questions`);
}

const post = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

/** 질문을 비우면 서버가 정해 둔 인사말로 연결만 확인해요 */
export function askBot(botId: number, question?: string, signal?: AbortSignal): Promise<BotAnswer> {
  return request(`/bots/${botId}/test`, { ...post({ question }), signal });
}

export function getBots(): Promise<Bot[]> {
  return request(`/projects/${PROJECT_ID}/bots`);
}

export function createBot(bot: NewBot): Promise<Bot> {
  return request(`/projects/${PROJECT_ID}/bots`, post(bot));
}

/** keyFile: 정답이 따로 든 파일. 서버가 id로 합쳐요 */
export function uploadQuestionSet(name: string, file: File, keyFile?: File): Promise<QuestionSet> {
  const body = new FormData();
  body.set("name", name);
  body.set("file", file);
  if (keyFile) body.set("keyFile", keyFile);
  return request(`/projects/${PROJECT_ID}/question-sets`, { method: "POST", body });
}

/** 움직이는 예시 검사. 진짜 서버에서는 늘 없어요 */
export const exampleRun = (_again?: number): number | null => null;

/** 시험지가 없으면(null) 서버가 documentIds의 문서로 질문을 만들면서 평가해요 */
export function startRun(
  botId: number,
  questionSetId: number | null,
  documentIds?: number[],
): Promise<StartedRun> {
  return request("/runs", post(questionSetId ? { botId, questionSetId } : { botId, documentIds }));
}

export function stopRun(runId: number): Promise<{ status: string }> {
  return request(`/runs/${runId}/stop`, { method: "POST" });
}

// ── 질문 확인: 서버 API가 합의 전이라 부르지 않고 "준비 중"(not_built)으로 답해요 ──

/** 문서로 질문을 만들 수 있는지. 서버에 생기면 true로 바꿔요 */
export const canMakeQuestions = false;

const notBuilt = (): Promise<never> => {
  const error: ApiError = { code: "not_built", message: "아직 준비 중이에요" };
  return Promise.reject(error);
};

export function makeQuestions(_botId: number): Promise<{ draftId: number }> {
  return notBuilt();
}

export function getQuestionDraft(_botId: number, _draftId: number): Promise<QuestionDraft> {
  return notBuilt();
}

export function recheckQuestion(
  _draftId: number,
  _question: DraftQuestion,
  _signal?: AbortSignal,
): Promise<Recheck> {
  return notBuilt();
}

/** 오판정 신고를 받을 곳이 있는지. 서버에 생기면 true로 바꿔요 */
export const canReport = false;

export function reportTurn(_judgeRunId: number, _turnId: number): Promise<void> {
  return notBuilt();
}

export function getAdmin(): Promise<Admin> {
  return notBuilt();
}

export function saveQuestionReview(
  _draftId: number,
  _review: QuestionReview,
): Promise<QuestionSet> {
  return notBuilt();
}
