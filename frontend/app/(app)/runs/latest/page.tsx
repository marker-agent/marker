// /runs/latest: 가장 최근 검사의 진행 화면. 검사한 적이 없으면 검사 기록으로 보내요.
// 주소를 옮기지 않고 바로 그려요 (redirect하면 그 사이 빈 화면이 보여요).
import { redirect } from "next/navigation";
import { getJudgeRuns } from "@/lib/api";
import { newestFirst } from "@/lib/runs";
import RunPage from "../[runId]/page";

export const metadata = { title: "실시간 테스트 · MARKER" };

export default async function LatestRunPage({ searchParams }) {
  const [latest] = newestFirst(await getJudgeRuns());
  if (!latest) redirect("/runs");
  return <RunPage params={Promise.resolve({ runId: latest.runId })} searchParams={searchParams} />;
}
