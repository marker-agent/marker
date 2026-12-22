// 시험지 (주소 /exam): 마지막 검사에 쓴 시험지의 질문
import { getJudgeRuns, getQuestions } from "@/lib/api";
import { newestFirst } from "@/lib/runs";
import { orSoon } from "@/lib/orNotFound";
import ComingSoon from "@/components/ComingSoon";
import QuestionList from "@/components/QuestionList";
import SoonButton from "@/components/SoonButton";
import ui from "@/components/ui.module.css";

export default async function ExamPage() {
  const [latest] = newestFirst(await getJudgeRuns());
  const questions = latest ? await orSoon(getQuestions(latest.questionSetId)) : [];
  if (!questions) return <ComingSoon title="시험지" />;

  return (
    <>
      <header className={ui.head}>
        <div>
          <p className={ui.eyebrow}>시험</p>
          <h1 className={ui.title}>시험지</h1>
          {latest && <p className={ui.meta}>{latest.questionSetName}</p>}
        </div>
        <SoonButton dark message="이 화면에서 검사 시작하기는 준비 중이에요.">
          이 시험지로 검사 →
        </SoonButton>
      </header>
      <p className={ui.note}>
        버전이 바뀌어도 같은 시험지로 채점해야 비교가 돼요. 문서나 설명서를 바꿨을 때만 새로
        만들어요.
      </p>
      <QuestionList questions={questions} />
    </>
  );
}
