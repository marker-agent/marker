"use client";
// 질문 확인 화면의 카드 한 장: 보기 → 고치기 → (정답이 문서와 다르면) 어느 정답을 쓸지 고르기
import { useEffect, useRef, useState } from "react";
import { recheckQuestion, type DraftQuestion } from "@/lib/api";
import { errorText } from "@/lib/errorText";
import type { Slot } from "@/lib/questionReview";
import ui from "./ui.module.css";
import styles from "./QuestionCard.module.css";

const NOT_IN_DOCS = "문서에 없는 내용이라 모른다고 답해야 맞아요";

type Props = {
  draftId: number;
  slot: Slot;
  onOpen: (open: boolean) => void;
  onCheck: (checked: boolean) => void;
  onSave: (question: DraftQuestion, documentAnswer: string | null) => void;
  onSwap: () => void;
};

/** 정답이 문서와 달랐던 질문. 어느 정답을 쓸지 고를 때까지 저장하지 않아요 */
type Conflict = { question: DraftQuestion; documentAnswer: string };

export default function QuestionCard({ draftId, slot, onOpen, onCheck, onSave, onSwap }: Props) {
  const { question, checked } = slot;
  const card = useRef<HTMLElement>(null);
  const checking = useRef<AbortController>(null);
  const [mode, setMode] = useState<"view" | "edit" | "busy">("view");
  const [conflict, setConflict] = useState<Conflict | null>(null);
  const [message, setMessage] = useState("");

  // 화면을 떠나면 기다리던 다시 검사를 취소해요
  useEffect(() => () => checking.current?.abort(), []);

  function edit() {
    setMessage("");
    setMode("edit");
    onOpen(true);
  }

  function close(text = "") {
    setMode("view");
    setConflict(null);
    setMessage(text);
    onOpen(false);
    card.current?.focus(); // 누른 버튼이 사라져도 이 카드에서 이어서 볼 수 있게
  }

  async function save(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const next: DraftQuestion = {
      ...question,
      text: String(data.get("text")).trim(),
      goldAnswer: question.goldAnswer === null ? null : String(data.get("answer")).trim(),
    };
    if (next.text === question.text && next.goldAnswer === question.goldAnswer) return close();
    setMode("busy");
    setMessage("");
    const controller = new AbortController();
    checking.current = controller;
    try {
      const { matches, documentAnswer } = await recheckQuestion(draftId, next, controller.signal);
      if (!matches && documentAnswer) {
        setConflict({ question: next, documentAnswer });
        card.current?.focus();
        return;
      }
      onSave(next, null);
      close("다시 검사했어요. 정답이 문서와 맞아요.");
    } catch (error) {
      if (controller.signal.aborted) return;
      setMode("edit");
      setMessage(errorText(error));
    }
  }

  function choose(goldAnswer: string) {
    onSave({ ...conflict.question, goldAnswer }, conflict.documentAnswer);
    close("저장했어요.");
  }

  function another() {
    onSwap();
    setMessage("같은 종류의 다른 질문으로 바꿨어요.");
    card.current?.focus();
  }

  if (slot.dropped)
    return (
      <article ref={card} tabIndex={-1} className={styles.dropped}>
        <p role="status">바꿀 질문이 없어서 이 질문은 뺐어요</p>
        <s>{question.text}</s>
      </article>
    );

  const badge = checked ? (slot.edited ? "고쳤어요" : "확인했어요") : slot.swapped && "바꾼 질문";

  return (
    <article
      ref={card}
      id={`q-${slot.slotId}`}
      tabIndex={-1}
      aria-label={question.text}
      className={checked ? `${styles.card} ${styles.checked}` : styles.card}
    >
      {conflict ? (
        <div className={styles.conflict}>
          <h3>{conflict.question.text}</h3>
          <b>문서에는 이렇게 나와 있어요. 정답도 바꿀까요?</b>
          <dl>
            <dt>문서</dt>
            <dd>
              <mark>{conflict.documentAnswer}</mark>
            </dd>
            <dt>지금 정답</dt>
            <dd>{conflict.question.goldAnswer ?? NOT_IN_DOCS}</dd>
          </dl>
          <div className={ui.actions}>
            <button
              type="button"
              className={ui.btnDark}
              onClick={() => choose(conflict.documentAnswer)}
            >
              문서대로 바꾸기
            </button>
            <button
              type="button"
              className={ui.btn}
              onClick={() => choose(conflict.question.goldAnswer)}
            >
              지금 정답 그대로 두기
            </button>
          </div>
        </div>
      ) : mode === "view" ? (
        <>
          {badge && <span className={checked ? styles.done : ui.soon}>{badge}</span>}
          <h3>{question.text}</h3>
          <p className={styles.answer}>
            <small>정답</small>
            {question.goldAnswer ?? `${NOT_IN_DOCS}.`}
          </p>
        </>
      ) : (
        <form className={styles.form} onSubmit={save}>
          <label className={ui.field}>
            질문
            <textarea
              className={ui.input}
              name="text"
              rows={2}
              defaultValue={question.text}
              disabled={mode === "busy"}
              autoFocus
              required
            />
          </label>
          {question.goldAnswer === null ? (
            <p className={styles.answer}>
              <small>정답</small>
              {NOT_IN_DOCS}.
            </p>
          ) : (
            <label className={ui.field}>
              정답
              <textarea
                className={ui.input}
                name="answer"
                rows={2}
                defaultValue={question.goldAnswer}
                disabled={mode === "busy"}
                required
              />
            </label>
          )}
          <div className={ui.actions}>
            <button type="submit" className={ui.btnDark} disabled={mode === "busy"}>
              {mode === "busy" ? "다시 검사하는 중…" : "저장"}
            </button>
            <button
              type="button"
              className={ui.btn}
              onClick={() => close()}
              disabled={mode === "busy"}
            >
              취소
            </button>
          </div>
        </form>
      )}

      {question.quotes.map((quote) => (
        <figure key={`${quote.source}-${quote.page}-${quote.text}`} className={styles.quote}>
          <blockquote>{quote.text}</blockquote>
          <figcaption>
            {quote.source} {quote.page}쪽
          </figcaption>
        </figure>
      ))}

      {question.flags.length > 0 && !checked && (
        <p className={styles.flag}>
          <b>MARKER가 자신 없어요</b> {question.flags.join(" ")}
        </p>
      )}

      <p role="status" className={ui.note}>
        {message}
      </p>

      {mode === "view" && (
        <div className={`${ui.actions} ${styles.actions}`}>
          <button
            type="button"
            className={checked ? ui.btnDark : ui.btn}
            aria-pressed={checked}
            onClick={() => {
              setMessage("");
              onCheck(!checked);
            }}
          >
            괜찮아요
          </button>
          <button type="button" className={ui.btn} onClick={edit}>
            고칠래요
          </button>
          <button type="button" className={ui.btn} onClick={another}>
            다른 질문으로
          </button>
        </div>
      )}
    </article>
  );
}
