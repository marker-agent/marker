"use client";
// 가운데 뜨는 창. <dialog>라서 Esc로 닫기 · 창 안에서만 tab 이동 · 닫은 뒤 누른 곳으로 돌아가기를 브라우저가 해 줘요.
import { useEffect, useRef } from "react";
import Icon from "./Icon";
import ui from "./parts.module.css";
import styles from "./Popup.module.css";

export default function Popup({
  title,
  kind,
  /** 적던 내용이 있는 창은 false. 바깥을 눌러도 안 닫혀요 */
  easy = true,
  onClose,
  children,
}: {
  title: string;
  kind: "form" | "settings" | "guide";
  easy?: boolean;
  onClose: () => void;
  children: React.ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const pressed = useRef(false); // 창 안에서 글자를 끌다가 밖에서 놓아도 안 닫히게
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog.open) dialog.showModal();
    // 처음 고를 곳은 data-first로 적어요. 없으면 창 자체라서 닫기 단추에 테두리가 안 생겨요
    (dialog.querySelector<HTMLElement>("[data-first]") ?? dialog).focus();
    return () => dialog.close();
  }, []);

  return (
    <dialog
      ref={ref}
      aria-label={title}
      tabIndex={-1}
      className={`${styles.popup} ${styles[kind]}`}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      // 브라우저가 묻지 않고 닫았을 때도 맞춰요. 안 그러면 다음에 안 열려요
      onClose={() => ref.current && !ref.current.open && onClose()}
      onPointerDown={(event) => (pressed.current = event.target === ref.current)}
      onClick={(event) => easy && pressed.current && event.target === ref.current && onClose()}
    >
      <div className={styles.inside}>
        <div className={styles.head}>
          <h2>{title}</h2>
          <button
            type="button"
            className={ui.icon}
            aria-label={`${title} 닫기`}
            title="닫기"
            onClick={onClose}
          >
            <Icon name="close" size={14} />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}
