// 시험지 (주소 /exam): 마지막 검사에 쓴 시험지의 질문
import { getBots, getJudgeRuns, getQuestions } from "@/lib/api";
import { newestFirst } from "@/lib/runs";
import { orSoon } from "@/lib/orNotFound";
import ComingSoon from "@/components/ComingSoon";
import QuestionList from "@/components/QuestionList";
import StartRun from "@/components/StartRun";
import ui from "@/components/ui.module.css";

export const metadata = { title: "시험지 · MARKER" };

export default async function ExamPage({ searchParams }) {
  const [runs, bots] = await Promise.all([getJudgeRuns(), getBots()]);
  const [latest] = newestFirst(runs);
  const asked = Number((await searchParams).bot); // 내 봇의 "검사하기"로 오면 그 봇을 골라 둬요
  // 아니면 검사가 끝난 봇 가운데 마지막 것. 지금 검사 중인 봇을 또 시작하지 않게요
  const ready = newestFirst(runs).find((run) => run.status === "done") ?? latest;
  const firstBot = bots.find((bot) => bot.botId === asked)?.botId ?? ready?.botId;
  const questions = latest ? await orSoon(getQuestions(latest.questionSetId)) : [];
  if (!questions) return <ComingSoon title="시험지" />;

  return (
    <>
      <header className={ui.head}>
        <div>
          <h1 className={ui.title}>시험지</h1>
          <p className={ui.meta}>
            버전이 바뀌어도 같은 시험지로 채점해야 비교가 돼요. 문서나 설명서를 바꿨을 때만 새로
            만들어요.
          </p>
        </div>
        {latest && (
          <StartRun bots={bots} firstBotId={firstBot} questionSetId={latest.questionSetId} />
        )}
      </header>
      <QuestionList name={latest?.questionSetName} questions={questions} />
    </>
  );
}
