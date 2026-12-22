// C. 채점 리포트 (주소 /reports/7)
// 폴더 이름 [judgeRunId]가 주소의 7을 받아요. Next 16에서 params는 기다려야(await) 꺼낼 수 있어요.
import Link from "next/link";
import { getReport } from "@/lib/api";
import { devMemo } from "@/lib/devMemo";
import { orNotFound } from "@/lib/orNotFound";
import FixList from "@/components/FixList";
import ScoreCard from "@/components/ScoreCard";
import SendToDev from "@/components/SendToDev";
import TurnTable from "@/components/TurnTable";
import TypeRates from "@/components/TypeRates";
import ui from "@/components/ui.module.css";
import styles from "./page.module.css";

export default async function ReportPage({ params }) {
  const { judgeRunId } = await params;
  const report = await orNotFound(getReport(Number(judgeRunId)));

  return (
    <>
      <header className={ui.head}>
        <div>
          <p className={ui.eyebrow}>채점 리포트</p>
          <h1 className={ui.title}>{report.bot.name}</h1>
          <p className={ui.meta}>
            <span>{report.bot.version}</span>
            <span>질문 {report.summary.total}개</span>
          </p>
        </div>
        <div className={ui.actions}>
          <SendToDev memo={devMemo(report)} />
          <Link href={`/compare?target=${report.judgeRunId}`} className={ui.btn}>
            다른 버전과 비교 →
          </Link>
        </div>
      </header>

      {report.warnings.includes("no_documents") && (
        <p className={styles.warning}>문서 없이 검사해서 결과가 정확하지 않을 수 있어요.</p>
      )}

      <ScoreCard summary={report.summary} />
      <div className={styles.two}>
        <FixList turns={report.turns} />
        <TypeRates byType={report.byType} />
      </div>
      <TurnTable judgeRunId={report.judgeRunId} turns={report.turns} />
    </>
  );
}
