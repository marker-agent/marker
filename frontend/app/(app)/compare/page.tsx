// D. 비교 (주소 /compare?base=5&target=7): 같은 시험지로 두 버전을 나란히
// 번호가 없으면 가장 최근에 끝난 검사와 그 앞 검사를 골라요.
import { PageLink } from "@/components/PageSwap";
import { getCompare, getJudgeRuns, getReport, type Report, type Verdict } from "@/lib/api";
import { TYPE_NAMES } from "@/lib/labels";
import { orNotFound } from "@/lib/orNotFound";
import { newestFirst, percent, previousOf } from "@/lib/runs";
import { shortDate } from "@/lib/date";
import CompareTable from "@/components/CompareTable";
import ComparePicker from "@/components/ComparePicker";
import CompareNumbers from "@/components/CompareNumbers";
import Notice from "@/components/Notice";
import ui from "@/components/ui.module.css";
import styles from "./page.module.css";

const verdicts = (report: Report, verdict: Verdict) =>
  report.turns.filter((turn) => turn.verdict === verdict).length;

const fixCount = (report: Report, type: string) => {
  const row = report.byType.find((r) => r.type === type);
  return row ? row.partial + row.wrong + row.missed : 0;
};

export const metadata = { title: "비교 · MARKER" };

export default async function ComparePage({ searchParams }) {
  const query = await searchParams;
  const runs = newestFirst(await getJudgeRuns()).filter((run) => run.status === "done");
  const target = query.target
    ? runs.find((run) => run.judgeRunId === Number(query.target))
    : (runs.find((run) => previousOf(runs, run)) ?? runs[0]); // 비교할 수 있는 가장 최근 검사
  const base = query.base
    ? runs.find((run) => run.judgeRunId === Number(query.base))
    : target && previousOf(runs, target);

  if (!target || !base)
    return (
      <>
        <h1 className={ui.title}>비교</h1>
        <Notice
          as="h2"
          title="비교할 지난 검사가 없어요"
          text="봇을 고친 뒤 같은 시험지로 한 번 더 검사하면, 좋아진 답과 나빠진 답을 볼 수 있어요."
          memo="한 번 더 검사하면 채워져요"
          drawn={24}
        >
          <PageLink href="/runs" className={ui.btnDark}>
            검사 기록 보기
          </PageLink>
        </Notice>
      </>
    );

  const [compare, before, after] = await Promise.all([
    orNotFound(getCompare(base.judgeRunId, target.judgeRunId)),
    orNotFound(getReport(base.judgeRunId)),
    orNotFound(getReport(target.judgeRunId)),
  ]);
  const better = compare.changedTurns.filter((t) => t.result === "better").length;
  const worse = compare.changedTurns.filter((t) => t.result === "worse").length;
  const sameBot = base.botId === target.botId; // 버전 이름은 그대로 두고 다시 검사했을 때
  const gap = (compare.target.correctRate ?? 0) - (compare.base.correctRate ?? 0);
  const options = runs
    .filter((run) => run.questionSetId === target.questionSetId)
    .map((run) => ({
      id: run.judgeRunId,
      label: `${run.botName} ${run.botVersion} · ${shortDate(run.startedAt)}`,
    }));

  return (
    <>
      <header className={ui.head}>
        <div>
          <h1 className={ui.title}>비교</h1>
          <p className={ui.meta}>
            {sameBot
              ? `${target.botName} ${target.botVersion}에게 같은 질문 ${target.total}개를 두 번 물어봤어요`
              : `${target.botName}의 두 버전에 같은 질문 ${target.total}개를 물어봤어요`}
          </p>
        </div>
        <div className={ui.links}>
          <PageLink href={`/reports/${target.judgeRunId}`} className={ui.go}>
            채점 리포트 보기 →
          </PageLink>
        </div>
      </header>

      <ComparePicker options={options} base={base.judgeRunId} target={target.judgeRunId} />

      <section aria-label="한눈에 보기" className={styles.big}>
        <p>
          {gap > 0
            ? sameBot
              ? "이번 검사에서 더 잘 답했어요."
              : "이번 버전이 더 잘 답해요."
            : gap < 0
              ? sameBot
                ? "이번 검사에서 더 못 답했어요."
                : "이번 버전이 더 못 답해요."
              : sameBot
                ? "지난 검사와 비슷해요."
                : "두 버전이 비슷해요."}
        </p>
        <span>
          {better}개가 좋아졌고, {worse}개가 나빠졌어요.
          {worse > 0 && " 내보내기 전에 나빠진 답을 확인해 보세요."}
        </span>
      </section>

      {compare.warnings.includes("no_documents") && (
        <p className={ui.note}>
          둘 중 하나는 문서 없이 검사해서, 점수에 들어간 질문 수가 다를 수 있어요.
        </p>
      )}

      <div className={styles.two}>
        <CompareNumbers
          title="얼마나 믿을 수 있나요?"
          rows={[
            {
              label: "맞게 답한 비율",
              before: compare.base.correctRate,
              after: compare.target.correctRate,
              format: percent,
              moreIsBetter: true,
            },
            ...(
              [
                ["지어낸 답", "hallucination"],
                ["문서와 다른 답", "contradiction"],
                ["문서에 있는데 모른다고 한 답", "missed"],
              ] as const
            ).map(([label, verdict]) => ({
              label,
              before: verdicts(before, verdict),
              after: verdicts(after, verdict),
            })),
          ]}
          note={`채점한 질문: 지난 버전 ${compare.base.judged}개, 이번 버전 ${compare.target.judged}개`}
        />
        <CompareNumbers
          title="질문 종류마다 몇 개를 고쳐야 하나요?"
          rows={Object.entries(TYPE_NAMES).map(([type, label]) => ({
            label,
            before: fixCount(before, type),
            after: fixCount(after, type),
          }))}
        />
      </div>

      <CompareTable before={before} after={after} changed={compare.changedTurns} />
    </>
  );
}
