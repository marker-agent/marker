"use client";
// "다시 검사"와 "검사하기"가 같이 쓰는 창: 어떤 질문으로 검사할지 고르면 바로 시작해요.
import { useRef, useState } from "react";
import { errorText } from "@/lib/errorText";
import Modal from "./Modal";
import ui from "./ui.module.css";
import styles from "./QuestionPicker.module.css";

export type Choice = {
  name: string;
  text: string;
  best?: boolean; // "추천"을 붙여요
  soon?: boolean; // 아직 서버와 이어지지 않음
  start: () => Promise<void>;
};

type Props = {
  button: string;
  label: string; // 화면을 읽어 주는 프로그램이 봇마다 구별하게
  title: string;
  about: string;
  choices: Choice[];
  /** 고르기 아래에 더 붙일 칸. run에 넘긴 일은 같은 자리에 진행과 에러를 보여 줘요 */
  more?: (run: (start: Choice["start"]) => void, busy: boolean) => React.ReactNode;
};

export default function QuestionPicker({ button, label, title, about, choices, more }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function run(start: Choice["start"]) {
    setBusy(true);
    setError("");
    try {
      await start();
    } catch (e) {
      setError(errorText(e));
      setBusy(false);
    }
  }

  return (
    <>
      <button
        type="button"
        className={ui.btn}
        aria-label={label}
        onClick={() => {
          setError("");
          dialog.current?.showModal();
        }}
      >
        {button}
      </button>

      <Modal ref={dialog} title={title} size="small">
        <p>{about}</p>
        <div className={styles.choices}>
          {choices.map(({ name, text, best, soon, start }) => (
            <button
              key={name}
              type="button"
              className={styles.choice}
              onClick={() => run(start)}
              disabled={soon || busy}
            >
              <b>
                {name}
                {soon && <small className={ui.soon}>준비 중</small>}
                {best && <small className={styles.best}>추천</small>}
              </b>
              <span>{text}</span>
            </button>
          ))}
          {more?.(run, busy)}
        </div>
        <p role="status" className={styles.status}>
          {busy ? "시작하는 중이에요…" : error}
        </p>
      </Modal>
    </>
  );
}
