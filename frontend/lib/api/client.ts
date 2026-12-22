// 진짜 API. FastAPI 서버를 fetch로 불러요.
import type {
  ApiError,
  BotAnswer,
  Compare,
  DocumentRow,
  JudgeRun,
  Question,
  Report,
  Run,
  RunTurn,
  TurnDetail,
} from "./types";
import { PROJECT_ID } from "./project";

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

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

export function askBot(botId: number, question: string): Promise<BotAnswer> {
  return request(`/bots/${botId}/test`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
}
