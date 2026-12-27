"use client";
// 내 봇 화면의 "다시 검사". 같은 질문이면 끝난 뒤 지난 결과와 비교하고, 새 질문이면 질문 확인부터 해요.
import { useRouter } from "next/navigation";
import { canMakeQuestions, makeQuestions, startRun, type JudgeRun } from "@/lib/api";
import QuestionPicker from "./QuestionPicker";

type Props = {
  last: JudgeRun; // 마지막으로 끝난 검사
  documentsChanged: boolean;
};

export default function Rerun({ last, documentsChanged }: Props) {
  const { botId, questionSetId, judgeRunId } = last;
  const router = useRouter();
  const bot = `${last.botName} ${last.botVersion}`;
  const newIsBest = documentsChanged && canMakeQuestions;

  // 순서는 늘 같고, 권하는 쪽에만 "추천"을 붙여요
  return (
    <QuestionPicker
      button="다시 검사"
      label={`${bot} 다시 검사`}
      title="어떤 질문으로 다시 검사할까요?"
      about={documentsChanged ? `${bot} · 지난 검사 뒤에 문서가 바뀌었어요` : bot}
      choices={[
        {
          name: "같은 질문으로",
          text: "지난번과 똑같이 물어보고, 끝나면 지난 결과와 비교해요.",
          best: !newIsBest,
          start: async () => {
            const { runId } = await startRun(botId, questionSetId);
            router.push(`/runs/${runId}?base=${judgeRunId}`);
          },
        },
        {
          name: "새 질문으로",
          text: "문서를 보고 질문을 새로 만들어요. 질문을 확인한 뒤 시작해요.",
          best: newIsBest,
          soon: !canMakeQuestions,
          start: async () => {
            const { draftId } = await makeQuestions(botId);
            router.push(`/bots/${botId}/questions/${draftId}`);
          },
        },
      ]}
    />
  );
}
