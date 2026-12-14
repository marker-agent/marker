// 가짜 API. client.ts와 함수 이름 · 모양을 똑같이 맞춰요.
// 데이터는 fixtures/의 지어낸 JSON만 써요 (봉인 시험지 · 라벨 내용은 넣지 않아요).
import type { Report } from "./types";
import report from "@/fixtures/report.json";

// 진짜 서버처럼 조금 기다렸다 주면, 화면의 "불러오는 중" 상태도 미리 볼 수 있어요.
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

export async function getReport(judgeRunId: number): Promise<Report> {
  await wait(300);
  return { ...(report as Report), judgeRunId };
}
