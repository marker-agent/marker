// 새 평가 (주소 /check). 왼쪽 기록에서 봇을 골라 오면 ?bot=, 테스트 케이스를 골라 오면 ?set= 이 있어요.
// 테스트 케이스 목록 API가 아직 없어서, 전에 쓴 것은 평가 기록에서 뽑아요.
import NewEval from "@/components/work/NewEval";
import { getBots, getDocuments, getJudgeRuns } from "@/lib/api";
import { newestFirst, usedExams } from "@/lib/runs";

export const metadata = { title: "새 평가 · MARKER" };

export default async function CheckPage({ searchParams }) {
  const [query, runs, bots, documents] = await Promise.all([
    searchParams,
    getJudgeRuns(),
    getBots(),
    getDocuments().catch(() => []), // 목록이 없어도 새로 넣을 수 있어요
  ]);

  // 최근에 평가한 봇부터. 한 번도 안 한 봇(방금 추가)은 맨 위예요
  const order = newestFirst(runs).map((run) => run.botId);
  const sorted = [...bots].sort((a, b) => order.indexOf(a.botId) - order.indexOf(b.botId));

  return (
    <NewEval
      bots={sorted}
      documents={documents}
      used={usedExams(runs)}
      askedExam={Number(query.set) || 0}
    />
  );
}
