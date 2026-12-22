// 진짜 API. FastAPI 서버를 fetch로 불러요.
import type { ApiError, Report, TurnDetail } from "./types";

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// 모든 요청이 거치는 한 곳. 에러면 서버가 준 { error: { code, message } }를 던져요.
async function request<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}/api${path}`);
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    const error: ApiError = body?.error ?? {
      code: "network",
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
