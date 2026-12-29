"use client";
// 제목 옆 네모 "?". 마우스를 올리거나, 키보드로 가거나, 휴대폰에서 누르면 설명이 말풍선으로 떠요.
// popover라서 팝업 창 위에도 뜨고 잘리지 않아요. Esc나 바깥을 누르면 말풍선만 닫혀요.
import { useEffect, useId, useRef, useState } from "react";
import styles from "./Tip.module.css";

const EDGE = 12; // 화면 끝에서 띄우는 거리
const GAP = 10; // "?"와 말풍선 사이

/** target에 붙일 것(on)과 말풍선(bubble)을 줘요. "?"와 "다시 검사"가 같이 써요 */
export function useBubble<T extends HTMLElement>(text: React.ReactNode) {
  const id = useId();
  const target = useRef<T>(null);
  const bubble = useRef<HTMLSpanElement>(null);
  const leaving = useRef<number>(undefined);
  const [open, setOpen] = useState(false);

  const isOpen = () => bubble.current?.matches(":popover-open") ?? false;

  function show() {
    window.clearTimeout(leaving.current);
    if (!isOpen()) bubble.current?.showPopover();
  }

  function hide() {
    window.clearTimeout(leaving.current);
    if (isOpen()) bubble.current?.hidePopover();
  }

  // 말풍선으로 마우스를 옮겨 읽을 수 있게 조금 기다렸다 닫아요
  function leave(event: React.PointerEvent) {
    if (event.pointerType !== "mouse") return;
    window.clearTimeout(leaving.current);
    leaving.current = window.setTimeout(hide, 150);
  }

  function enter(event: React.PointerEvent) {
    if (event.pointerType === "mouse") show();
  }

  useEffect(() => () => window.clearTimeout(leaving.current), []);

  // 위에 띄우고, 자리가 없으면 아래에. 화면 밖으로 나가지 않게 옆으로 밀어요
  useEffect(() => {
    if (!open) return;
    function place() {
      const box = bubble.current;
      const at = target.current.getBoundingClientRect();
      const { offsetWidth: width, offsetHeight: height } = box;
      const right = document.documentElement.clientWidth - EDGE - width;
      const left = Math.max(EDGE, Math.min(at.left - 14, right));
      const below = at.top - GAP - height < EDGE;
      box.style.left = `${left}px`;
      box.style.top = `${below ? at.bottom + GAP : at.top - GAP - height}px`;
      box.style.setProperty("--tail", `${at.left + at.width / 2 - left}px`);
      box.dataset.below = String(below);
    }
    place();
    window.addEventListener("scroll", place, true);
    window.addEventListener("resize", place);
    return () => {
      window.removeEventListener("scroll", place, true);
      window.removeEventListener("resize", place);
    };
  }, [open]);

  return {
    open,
    isOpen,
    show,
    hide,
    on: {
      ref: target,
      "aria-describedby": id,
      onPointerEnter: enter,
      onPointerLeave: leave,
      onFocus: () => target.current.matches(":focus-visible") && show(),
      onBlur: hide,
    },
    bubble: (
      <span
        ref={bubble}
        id={id}
        role="tooltip"
        popover="auto"
        className={styles.bubble}
        onToggle={(event) => setOpen(event.newState === "open")}
        onPointerEnter={enter}
        onPointerLeave={leave}
      >
        {text}
      </span>
    ),
  };
}

export default function Tip({ about, children }: { about: string; children: React.ReactNode }) {
  const { open, isOpen, show, hide, on, bubble } = useBubble<HTMLButtonElement>(children);
  const wasOpen = useRef(false); // 누르기 직전에 떠 있었나 (누르는 순간 브라우저가 먼저 닫아요)

  return (
    <>
      <button
        {...on}
        type="button"
        className={styles.button}
        aria-label={`${about} 설명`}
        data-open={open}
        onPointerDown={(event) => {
          wasOpen.current = event.pointerType !== "mouse" && isOpen();
        }}
        onClick={() => {
          if (wasOpen.current) hide();
          else show();
          wasOpen.current = false;
        }}
      >
        ?
      </button>
      {bubble}
    </>
  );
}
