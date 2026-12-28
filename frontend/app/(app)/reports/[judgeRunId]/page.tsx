// C. 채점 리포트 (주소 /reports/7)
// 폴더 이름 [judgeRunId]가 주소의 7을 받아요. Next 16에서 params는 기다려야(await) 꺼낼 수 있어요.
import PageHead from "@/components/PageHead";
import { PageLink } from "@/components/PageSwap";
import { getReport } from "@/lib/api";
import { orNotFound } from "@/lib/orNotFound";
import FixList from "@/components/FixList";
import ScoreCard from "@/components/ScoreCard";
import TurnTable from "@/components/TurnTable";
import TypeRates from "@/components/TypeRates";
import ui from "@/components/ui.module.css";
import styles from "./page.module.css";

export const metadata = { title: "채점 리포트 · MARKER" };

export default async function ReportPage({ params }) {
  const { judgeRunId } = await params;
  const report = await orNotFound(getReport(Number(judgeRunId)));

  return (
    <>
      <PageHead title={`${report.bot.name} ${report.bot.version} 채점 리포트`}>
        <PageLink href={`/compare?target=${report.judgeRunId}`} className={ui.go}>
          다른 버전과 비교 →
        </PageLink>
      </PageHead>

      {report.warnings.includes("no_documents") && (
        <p className={styles.warning}>문서 없이 검사해서 결과가 정확하지 않을 수 있어요.</p>
      )}

      <ScoreCard summary={report.summary} />
      {report.summary.judged > 0 && (
        <div className={styles.two}>
          <FixList turns={report.turns} />
          <TypeRates byType={report.byType} />
        </div>
      )}
      <TurnTable judgeRunId={report.judgeRunId} turns={report.turns} />
    </>
  );
}
