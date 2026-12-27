"use client";
// 작은 창. <dialog>를 쓰면 Esc로 닫기 · 창 안에서만 tab 이동 · 닫은 뒤 버튼으로 돌아가기를 브라우저가 해 줘요.
import { useId } from "react";
import styles from "./Modal.module.css";

type Props = {
  ref: React.RefObject<HTMLDialogElement>;
  title: string;
  size?: "small" | "form"; // form: 적는 칸이 많은 창. 휴대폰에서는 화면을 꽉 채워요
  /** 적던 내용이 있는 창은 false. 바깥(어두운 곳)을 눌러도 안 닫혀요 */
  closeOnOutside?: boolean;
  onClose?: () => void;
  children: React.ReactNode;
};

export default function Modal({
  ref,
  title,
  size,
  closeOnOutside = true,
  onClose,
  children,
}: Props) {
  const titleId = useId();
  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      className={`${styles.dialog} ${size ? styles[size] : ""}`}
      onClick={(e) => closeOnOutside && e.target === e.currentTarget && ref.current?.close()}
      onClose={onClose}
    >
      <div className={styles.head}>
        <h2 id={titleId}>{title}</h2>
        <button
          type="button"
          aria-label="닫기"
          className={styles.close}
          onClick={() => ref.current?.close()}
        >
          ×
        </button>
      </div>
      <div className={styles.body}>{children}</div>
    </dialog>
  );
}
