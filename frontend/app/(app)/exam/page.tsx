// 시험지 (주소 /exam): 시험지의 질문. ?set=이 없으면 마지막 검사에 쓴 시험지예요
import { getJudgeRuns, getQuestions } from "@/lib/api";
import { usedExams } from "@/lib/runs";
import { orNotFound, orSoon } from "@/lib/orNotFound";
import PageHead from "@/components/PageHead";
import ComingSoon from "@/components/ComingSoon";
import ExamAdd from "@/components/ExamAdd";
import QuestionList from "@/components/QuestionList";
import ui from "@/components/ui.module.css";

export const metadata = { title: "시험지 · MARKER" };

export default async function ExamPage({ searchParams }) {
  const [query, runs] = await Promise.all([searchParams, getJudgeRuns()]);
  const exams = usedExams(runs);
  const examId = Number(query.set) || exams[0]?.questionSetId;
  const questions = examId ? await orSoon(orNotFound(getQuestions(examId))) : [];
  if (!questions) return <ComingSoon title="시험지" />;

  return (
    <>
      <PageHead title="시험지">
        <ExamAdd />
      </PageHead>
      <QuestionList key={examId} examId={examId} exams={exams} questions={questions} />
    </>
  );
}
