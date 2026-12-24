"use client";
// "개발자에게 보내기": 고칠 답을 글로 정리해 보여 주고 복사해요.
// <dialog>를 쓰면 Esc로 닫기 · 창 안에서만 tab 이동 · 닫은 뒤 버튼으로 돌아가기를 브라우저가 해 줘요.
import { useRef, useState } from "react";
import ui from "./ui.module.css";
import styles from "./SendToDev.module.css";

export default function SendToDev({ memo }: { memo: string }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const text = useRef<HTMLPreElement>(null);
  const [message, setMessage] = useState("");

  async function copy() {
    try {
      await navigator.clipboard.writeText(memo);
      setMessage("복사했어요");
    } catch {
      // 브라우저가 복사를 막으면 글을 선택해 둬서 바로 Ctrl+C 할 수 있게 해요
      window.getSelection()?.selectAllChildren(text.current);
      setMessage("글을 선택해 뒀어요. Ctrl+C를 눌러 주세요");
    }
  }

  return (
    <>
      <button
        type="button"
        className={ui.btnDark}
        onClick={() => {
          setMessage("");
          dialog.current?.showModal();
        }}
      >
        개발자에게 보내기
      </button>

      <dialog
        ref={dialog}
        aria-labelledby="memo-title"
        className={styles.dialog}
        // 창 바깥(어두운 곳)을 누르면 닫혀요
        onClick={(e) => e.target === e.currentTarget && dialog.current?.close()}
      >
        <div className={styles.body}>
          <div className={styles.head}>
            <h2 id="memo-title">개발자에게 보내기</h2>
            <button
              type="button"
              aria-label="닫기"
              className={styles.close}
              onClick={() => dialog.current?.close()}
            >
              ×
            </button>
          </div>
          <p>아래 글을 복사해서 봇을 만든 분에게 보내면 돼요. 내용을 다 몰라도 괜찮아요.</p>
          <pre ref={text} tabIndex={0} aria-label="보낼 글" className={styles.memo}>
            {memo}
          </pre>
          <div className={styles.foot}>
            <span role="status">{message}</span>
            <button type="button" className={ui.btnDark} onClick={copy}>
              글 복사하기
            </button>
          </div>
        </div>
      </dialog>
    </>
  );
}
