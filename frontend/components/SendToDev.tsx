"use client";
// "개발자에게 보내기": 고칠 답을 글로 정리해 보여 주고 복사해요.
import { useRef, useState } from "react";
import Modal from "./Modal";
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

      <Modal ref={dialog} title="개발자에게 보내기">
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
      </Modal>
    </>
  );
}
