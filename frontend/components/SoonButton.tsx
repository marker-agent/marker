"use client";
// 아직 서버와 이어지지 않은 버튼. 누르면 된 척하지 않고 준비 중이라고 알려 줘요.
import { useState } from "react";
import ui from "./ui.module.css";
import styles from "./SoonButton.module.css";

type Props = { children: React.ReactNode; message: string; dark?: boolean; point?: boolean };

export default function SoonButton({ children, message, dark, point }: Props) {
  const [clicked, setClicked] = useState(false);
  return (
    <span className={styles.box}>
      <button
        type="button"
        className={point ? ui.btnPoint : dark ? ui.btnDark : ui.btn}
        onClick={() => setClicked(true)}
      >
        {children}
      </button>
      <span role="status" className={ui.note}>
        {clicked && message}
      </span>
    </span>
  );
}
