// 테스트 케이스 검토 (주소 /bots/3/questions/12): 문서로 만든 질문을 평가 전에 먼저 봐요
import AutoRefresh from "@/components/AutoRefresh";
import ComingSoon from "@/components/ComingSoon";
import ReviewCases from "@/components/work/ReviewCases";
import styles from "@/components/work/ReviewCases.module.css";
import { getBots, getQuestionDraft } from "@/lib/api";
import { orNotFound, orSoon } from "@/lib/orNotFound";

export const metadata = { title: "테스트 케이스 검토 · MARKER" };

export default async function QuestionsPage({ params }) {
  const { botId, draftId } = await params;
  const [draft, bots] = await Promise.all([
    orNotFound(orSoon(getQuestionDraft(Number(botId), Number(draftId)))),
    getBots().catch(() => []),
  ]);
  if (!draft) return <ComingSoon title="테스트 케이스 검토" />;
  if (draft.status === "done")
    return (
      <ReviewCases bot={bots.find((bot) => bot.botId === draft.botId) ?? null} draft={draft} />
    );
  return (
    <main id="main" tabIndex={-1} className={styles.waiting}>
      <div role="status">
        {draft.status === "failed" ? (
          "테스트 케이스를 만들지 못했어요. 새 평가에서 다시 시작해 주세요."
        ) : (
          <>
            <AutoRefresh seconds={2} />
            문서를 읽고 테스트 케이스를 만들고 있어요
          </>
        )}
      </div>
    </main>
  );
}
