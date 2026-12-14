// C. 채점 리포트 (주소 /reports/7)
// 폴더 이름 [judgeRunId]가 주소의 7을 받아요. Next 16에서 params는 기다려야(await) 꺼낼 수 있어요.
import { getReport } from "@/lib/api";
import ScoreCard from "@/components/ScoreCard";
import FixList from "@/components/FixList";
import TypeRates from "@/components/TypeRates";

export default async function ReportPage({ params }) {
  const { judgeRunId } = await params;
  const report = await getReport(Number(judgeRunId));

  return (
    <main style={{ padding: 40, display: "flex", flexDirection: "column", gap: 28 }}>
      <h1>{report.bot.name}</h1>
      <ScoreCard summary={report.summary} />
      {/* 시안처럼 두 카드를 옆으로 나란히. 화면이 좁으면 flex-wrap으로 아래로 내려가요 */}
      <div style={{ display: "flex", flexWrap: "wrap", gap: 28, alignItems: "flex-start" }}>
        <div style={{ flex: "1.2 1 520px", minWidth: 0 }}>
          <FixList judgeRunId={report.judgeRunId} wrongTurns={report.wrongTurns} />
        </div>
        <div style={{ flex: "1 1 380px", minWidth: 0 }}>
          <TypeRates byType={report.byType} />
        </div>
      </div>
    </main>
  );
}
