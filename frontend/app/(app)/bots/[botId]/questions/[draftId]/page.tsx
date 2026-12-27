// 질문 확인 (주소 /bots/3/questions/12): 문서로 만든 질문을 검사 전에 먼저 봐요
import { getQuestionDraft } from "@/lib/api";
import { orNotFound, orSoon } from "@/lib/orNotFound";
import AutoRefresh from "@/components/AutoRefresh";
import ComingSoon from "@/components/ComingSoon";
import PageHead from "@/components/PageHead";
import QuestionReview from "@/components/QuestionReview";
import ui from "@/components/ui.module.css";

export const metadata = { title: "질문 확인 · MARKER" };

export default async function QuestionsPage({ params }) {
  const { botId, draftId } = await params;
  const draft = await orNotFound(orSoon(getQuestionDraft(Number(botId), Number(draftId))));
  if (!draft) return <ComingSoon title="질문 확인" />;

  return (
    <>
      <PageHead title="질문 확인" />
      {draft.status === "done" ? (
        <QuestionReview draft={draft} />
      ) : draft.status === "failed" ? (
        <p role="status">질문을 만들지 못했어요. 다시 시작해 주세요.</p>
      ) : (
        <>
          <AutoRefresh seconds={2} />
          <p role="status">질문을 만들고 있어요</p>
        </>
      )}
    </>
  );
}
