// /reports: 가장 최근에 끝난 검사의 리포트. 끝난 검사가 없으면 검사 기록으로 보내요.
// 주소를 옮기지 않고 바로 그려요 (redirect하면 그 사이 빈 화면이 보여요).
import { redirect } from "next/navigation";
import { getJudgeRuns } from "@/lib/api";
import { latestDone } from "@/lib/runs";
import ReportPage from "./[judgeRunId]/page";

export const metadata = { title: "채점 리포트 · MARKER" };

export default async function LatestReportPage() {
  const latest = latestDone(await getJudgeRuns());
  if (!latest) redirect("/runs");
  return <ReportPage params={Promise.resolve({ judgeRunId: latest.judgeRunId })} />;
}
