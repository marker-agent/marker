"use client";
// 질문 확인 화면. 종류마다 2개씩 먼저 보고, "전체 보기"를 누르면 나머지도 열려요 (주소 ?view=all).
// 상태 계산은 lib/questionReview.ts, 카드 한 장은 QuestionCard.tsx에 있어요.
import { useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { saveQuestionReview, startRun, type QuestionDraft } from "@/lib/api";
import { errorText } from "@/lib/errorText";
import { SKILL_NAMES } from "@/lib/labels";
import {
  check,
  keepReview,
  loadReview,
  needsMoreLook,
  saveEdit,
  SKILLS,
  startReview,
  swap,
  toReview,
  type ReviewState,
} from "@/lib/questionReview";
import QuestionCard from "./QuestionCard";
import ui from "./ui.module.css";
import styles from "./QuestionReview.module.css";

export default function QuestionReview({ draft }: { draft: QuestionDraft }) {
  const { draftId, botId } = draft;
  const router = useRouter();
  const showAll = useSearchParams().get("view") === "all";
  const [state, setState] = useState<ReviewState>(() => startReview(draft.questions, draft.spares));
  const [editing, setEditing] = useState<string[]>([]); // 고치는 중인 자리
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  // 서버가 그린 화면과 달라지지 않게, 화면이 뜬 다음에 담아 둔 것을 읽어요
  useEffect(() => {
    const kept = loadReview(draftId);
    if (kept) setState(kept);
  }, [draftId]);

  function update(change: (state: ReviewState) => ReviewState) {
    setState((old) => {
      const next = change(old);
      keepReview(draftId, next);
      return next;
    });
  }

  function setOpen(slotId: string, open: boolean) {
    setError("");
    setEditing((old) => [...old.filter((id) => id !== slotId), ...(open ? [slotId] : [])]);
  }

  function setView(all: boolean) {
    window.history.pushState(null, "", all ? "?view=all" : window.location.pathname);
  }

  async function start() {
    // 고치다 만 내용이 말없이 사라지지 않게 먼저 저장하게 해요
    if (editing.length > 0) {
      setError("고치던 질문을 먼저 끝내 주세요.");
      if (!state.slots.find((slot) => slot.slotId === editing[0]).first) setView(true);
      requestAnimationFrame(() => document.getElementById(`q-${editing[0]}`)?.focus());
      return;
    }
    setBusy(true);
    setError("");
    try {
      const { questionSetId } = await saveQuestionReview(draftId, toReview(state));
      const { runId } = await startRun(botId, questionSetId);
      router.push(`/runs/${runId}`);
    } catch (e) {
      setError(errorText(e));
      setBusy(false);
    }
  }

  const left = state.slots.filter((slot) => !slot.dropped);
  const shown = left.filter((slot) => showAll || slot.first);
  const hidden = left.filter((slot) => !slot.first).length;

  return (
    <>
      <p className={styles.lead}>
        MARKER가 만든 질문 {left.length}개 중 먼저 볼 것만 골랐어요. 질문과 정답이 맞는지 봐 주세요.
      </p>

      {SKILLS.map((skill) => {
        const slots = state.slots.filter(
          (slot) => slot.question.skill === skill && (showAll || slot.first),
        );
        if (slots.length === 0) return null;
        return (
          <section key={skill} aria-labelledby={`k-${skill}`} className={styles.kind}>
            <h2 id={`k-${skill}`}>{SKILL_NAMES[skill]}</h2>
            <div role="status">
              {needsMoreLook(state.slots, skill) && (
                <div className={styles.more}>
                  <b>이 종류의 나머지 질문도 확인해 주세요</b>
                  {!showAll && (
                    <button type="button" className={ui.btn} onClick={() => setView(true)}>
                      나머지 보기
                    </button>
                  )}
                </div>
              )}
            </div>
            <ul className={styles.cards}>
              {slots.map((slot) => (
                <li key={slot.slotId}>
                  <QuestionCard
                    draftId={draftId}
                    slot={slot}
                    onOpen={(open) => setOpen(slot.slotId, open)}
                    onCheck={(checked) => update((s) => check(s, slot.slotId, checked))}
                    onSave={(question, documentAnswer) =>
                      update((s) => saveEdit(s, slot.slotId, question, documentAnswer))
                    }
                    onSwap={() => update((s) => swap(s, slot.slotId))}
                  />
                </li>
              ))}
            </ul>
          </section>
        );
      })}

      <button
        type="button"
        className={`${ui.btn} ${styles.all}`}
        aria-expanded={showAll}
        onClick={() => setView(!showAll)}
      >
        {showAll ? "먼저 볼 것만 보기" : `전체 보기 (나머지 ${hidden}개)`}
      </button>

      <div className={styles.bar}>
        <p role="status">
          <b>
            {shown.length}개 중 {shown.filter((slot) => slot.checked).length}개 확인
          </b>
          <span className={error ? undefined : styles.hint}>
            {error || "안 본 질문은 괜찮은 것으로 볼게요"}
          </span>
        </p>
        <button type="button" className={ui.btnPoint} onClick={start} disabled={busy}>
          {busy ? "시작하는 중…" : "검사 시작 →"}
        </button>
      </div>
    </>
  );
}
