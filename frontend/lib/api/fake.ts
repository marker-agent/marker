// 가짜 API. client.ts와 함수 이름 · 모양을 똑같이 맞춰요.
// 데이터는 fixtures/의 지어낸 JSON만 써요 (봉인 시험지 · 라벨 내용은 넣지 않아요).
import type { ApiError, ConversationTurn, Report, TurnDetail } from "./types";
import report from "@/fixtures/report.json";
import conversations from "@/fixtures/conversations.json";

// 진짜 서버처럼 조금 기다렸다 주면, 화면의 "불러오는 중" 상태도 미리 볼 수 있어요.
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

export async function getReport(judgeRunId: number): Promise<Report> {
  await wait(300);
  return { ...(report as Report), judgeRunId };
}

export async function getTurn(judgeRunId: number, turnId: number): Promise<TurnDetail> {
  await wait(300);
  const turn = (report as Report).turns.find((t) => t.turnId === turnId);
  if (!turn) {
    const error: ApiError = { code: "turn_not_found", message: "문항을 찾지 못했어요" };
    throw error;
  }
  // 되묻기가 있던 문항만 conversations.json에 대화가 있고, 나머지는 질문 한 번 · 답 한 번이에요
  const conversation = (conversations as Record<string, ConversationTurn[]>)[turnId] ?? [
    { seq: 1, kind: null, prompt: turn.question, answer: turn.answer },
  ];
  return { ...turn, conversation, botSources: [] };
}
