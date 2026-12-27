// /runs/latest → 가장 최근 검사의 진행 화면. 검사한 적이 없으면 검사 기록으로 보내요.
import { redirect } from "next/navigation";
import { getJudgeRuns } from "@/lib/api";
import { newestFirst } from "@/lib/runs";

export const metadata = { title: "실시간 테스트 · MARKER" };

export default async function LatestRunPage() {
  const [latest] = newestFirst(await getJudgeRuns());
  redirect(latest ? `/runs/${latest.runId}` : "/runs");
}
