"use client";
// 시험지의 "+ 질문 추가": 창에서 질문과 정답을 적어요.
// 정답이 비면 채점하지 못해서 꼭 적고, 문서에 없는 질문(trap)만 비워 둬요 (data-format.md "정답 칸").
import { useRef, useState } from "react";
import type { AddedQuestion } from "@/lib/addedQuestions";
import Modal from "./Modal";
import ui from "./ui.module.css";
import form from "./NewBotForm.module.css";
import styles from "./QuestionList.module.css";

export default function NewQuestion({ onAdd }: { onAdd: (question: AddedQuestion) => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const first = useRef<HTMLTextAreaElement>(null);
  const [trap, setTrap] = useState(false);
  const [count, setCount] = useState(0); // 창을 연 뒤 추가한 수

  function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const el = event.currentTarget;
    // 빈칸만 적은 것은 안 적은 것으로 봐요
    for (const box of el.querySelectorAll("textarea")) box.value = box.value.trim();
    if (!el.reportValidity()) return;
    const data = new FormData(el);
    onAdd({
      text: String(data.get("text")),
      expected: String(data.get("expected") ?? ""),
      type: trap ? "trap" : null,
      source: trap ? "문서에 없음" : "–",
    });
    el.reset();
    setTrap(false);
    const { submitter } = event.nativeEvent as SubmitEvent;
    if ((submitter as HTMLButtonElement)?.value === "more") {
      setCount(count + 1);
      first.current.focus();
    } else dialog.current.close();
  }

  return (
    <>
      <button
        type="button"
        className={ui.btn}
        onClick={() => {
          setCount(0);
          dialog.current.showModal();
          first.current.focus(); // 닫기 단추 말고 첫 칸부터
        }}
      >
        + 질문 추가
      </button>
      {/* 닫아도 적던 내용은 남아 있어요 */}
      <Modal ref={dialog} title="질문 추가" size="form" closeOnOutside={false}>
        <form className={form.form} onSubmit={submit}>
          <div className={form.fields}>
            <label className={ui.field}>
              <span>
                질문 <i className={ui.need}>*</i>
              </span>
              <textarea
                ref={first}
                className={ui.input}
                name="text"
                rows={2}
                placeholder="예: 책은 며칠 동안 빌릴 수 있어요?"
                required
              />
            </label>
            <label className={ui.field}>
              <span>정답 {!trap && <i className={ui.need}>*</i>}</span>
              <textarea
                className={ui.input}
                name="expected"
                rows={3}
                placeholder={trap ? "봇이 모른다고 하면 정답이에요" : "예: 14일이에요."}
                required
                disabled={trap}
              />
            </label>
            <label className={styles.trap}>
              <input type="checkbox" checked={trap} onChange={(e) => setTrap(e.target.checked)} />
              문서에 없는 질문이에요
            </label>
            <p role="status" className={ui.done}>
              {count > 0 && `${count}개 추가했어요. 이어서 적어 주세요.`}
            </p>
          </div>
          <div className={form.foot}>
            <span className={ui.note}>
              아직 저장되지 않아서 검사에는 안 들어가요. 이 탭을 닫으면 사라져요.
            </span>
            <button type="submit" value="more" className={ui.btn}>
              추가하고 하나 더
            </button>
            <button type="submit" className={ui.btnDark}>
              추가
            </button>
          </div>
        </form>
      </Modal>
    </>
  );
}
