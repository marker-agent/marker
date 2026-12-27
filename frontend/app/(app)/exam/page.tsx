// 시험지 (주소 /exam): 시험지의 질문. ?set=이 없으면 마지막 검사에 쓴 시험지예요
import { getJudgeRuns, getQuestions } from "@/lib/api";
import { usedExams } from "@/lib/runs";
import { orNotFound, orSoon } from "@/lib/orNotFound";
import { PageLink } from "@/components/PageSwap";
import ComingSoon from "@/components/ComingSoon";
import QuestionList from "@/components/QuestionList";
import ui from "@/components/ui.module.css";

export const metadata = { title: "시험지 · MARKER" };

export default async function ExamPage({ searchParams }) {
  const [query, runs] = await Promise.all([searchParams, getJudgeRuns()]);
  const latest = usedExams(runs)[0];
  const examId = Number(query.set) || latest?.questionSetId;
  const name = usedExams(runs).find((exam) => exam.questionSetId === examId)?.name;
  const questions = examId ? await orSoon(orNotFound(getQuestions(examId))) : [];
  if (!questions) return <ComingSoon title="시험지" />;

  return (
    <>
      <header className={ui.head}>
        <div>
          <h1 className={ui.title}>시험지</h1>
          <p className={ui.meta}>봇에게 물어볼 질문과 정답이에요.</p>
        </div>
        <PageLink href={examId ? `/check?set=${examId}` : "/check"} className={ui.btnPoint}>
          이 시험지로 검사 →
        </PageLink>
      </header>
      <QuestionList name={name} questions={questions} />
    </>
  );
}
