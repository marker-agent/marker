"use client";
// 시험지와 새 검사의 "+ 시험지 추가": 창에서 시험지 파일을 올려요. 모양과 순서는 "+ 봇 등록"과 같아요.
import { useRef, useState } from "react";
import { uploadQuestionSet, type QuestionSet } from "@/lib/api";
import { errorText } from "@/lib/errorText";
import Modal from "./Modal";
import form from "./NewBotForm.module.css";
import ui from "./ui.module.css";

type Props = {
  plain?: boolean; // 새 검사 안에서는 테두리 없는 글자 버튼
  onAdded: (exam: QuestionSet) => void;
};

export default function NewExam({ plain, onAdded }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState("");

  async function save(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const el = event.currentTarget;
    const data = new FormData(el);
    const key = data.get("key") as File;
    setBusy(true);
    setError("");
    try {
      const exam = await uploadQuestionSet(
        name.trim(),
        data.get("sheet") as File,
        key.size > 0 ? key : undefined, // 안 고르면 빈 파일이 들어 있어요
      );
      setDone(`추가했어요: ${exam.name}`);
      onAdded(exam);
      el.reset();
      setName("");
      dialog.current?.close();
    } catch (e) {
      setError(errorText(e));
    }
    setBusy(false);
  }

  return (
    <div className={ui.actions}>
      <p role="status" className={ui.done}>
        {done}
      </p>
      <button
        type="button"
        className={plain ? ui.go : ui.btnDark}
        onClick={() => {
          setDone("");
          setError("");
          dialog.current?.showModal();
          dialog.current?.querySelector("input")?.focus(); // 닫기 단추 말고 첫 칸부터
        }}
      >
        + 시험지 추가
      </button>
      <Modal ref={dialog} title="시험지 추가" size="form" closeOnOutside={false}>
        <form className={form.form} onSubmit={save}>
          <div className={form.fields}>
            <label className={ui.field}>
              <span>
                시험지 파일 <i className={ui.need}>*</i>{" "}
                <small>한 줄에 질문이 하나씩 있는 .jsonl 파일</small>
              </span>
              <input
                className={ui.input}
                name="sheet"
                type="file"
                accept=".jsonl"
                required
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  if (file && !name) setName(file.name.replace(/\.[^.]+$/, "").slice(0, 100));
                }}
              />
            </label>
            <label className={ui.field}>
              <span>
                정답 파일 <small>정답이 따로 있을 때만 골라요</small>
              </span>
              <input className={ui.input} name="key" type="file" accept=".jsonl" />
            </label>
            <label className={ui.field}>
              <span>
                이름 <i className={ui.need}>*</i>
              </span>
              <input
                className={ui.input}
                value={name}
                onChange={(event) => setName(event.target.value)}
                placeholder="예: 도서관 시험지"
                pattern=".*\S.*"
                maxLength={100}
                required
              />
            </label>
            <div role="status" className={form.result}>
              {error && <p>{error}</p>}
            </div>
          </div>
          <div className={form.foot}>
            <button type="submit" className={ui.btnDark} disabled={busy}>
              {busy ? "올리는 중…" : "추가"}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
