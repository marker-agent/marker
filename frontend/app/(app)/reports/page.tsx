// /reports → 가장 최근에 끝난 검사의 리포트. 끝난 검사가 없으면 검사 기록으로 보내요.
import { redirect } from "next/navigation";
import { getJudgeRuns } from "@/lib/api";
import { latestDone } from "@/lib/runs";

export const metadata = { title: "채점 리포트 · MARKER" };

export default async function LatestReportPage() {
  const latest = latestDone(await getJudgeRuns());
  redirect(latest ? `/reports/${latest.judgeRunId}` : "/runs");
}
