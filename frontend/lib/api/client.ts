// 진짜 API. FastAPI 서버를 fetch로 불러요.
import type {
  ApiError,
  Bot,
  BotAnswer,
  Compare,
  DocumentRow,
  JudgeRun,
  NewBot,
  Question,
  QuestionSet,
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

export function getReport(judgeRunId: number): Promise<Report> {
  return request(`/judge-runs/${judgeRunId}/report`);
}

export function getTurn(judgeRunId: number, turnId: number): Promise<TurnDetail> {
  return request(`/judge-runs/${judgeRunId}/turns/${turnId}`);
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

export function getDocuments(): Promise<DocumentRow[]> {
  return request(`/projects/${PROJECT_ID}/documents`);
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

export function uploadQuestionSet(name: string, file: File): Promise<QuestionSet> {
  const body = new FormData();
  body.set("name", name);
  body.set("file", file);
  return request(`/projects/${PROJECT_ID}/question-sets`, { method: "POST", body });
}

export function startRun(botId: number, questionSetId: number): Promise<StartedRun> {
  return request("/runs", post({ botId, questionSetId }));
}
