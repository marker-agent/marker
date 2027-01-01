// 형광펜을 칠한 글. 틀린 곳은 빨강(miss), 정답 근거는 초록(hit)이에요. 위치는 받은 그대로 써요.
import { Fragment } from "react";
import type { Highlight } from "@/lib/api";
import styles from "./Pen.module.css";

export default function Pen({
  text,
  marks,
  color,
}: {
  text: string;
  marks: Highlight[];
  color: "miss" | "hit";
}) {
  const parts = [];
  let at = 0;
  // 앞에서부터 차례로 자르고, 겹치거나 글 밖으로 나간 위치는 건너뛰어요
  for (const { start, end } of [...marks].sort((a, b) => a.start - b.start)) {
    if (start < at || end <= start || end > text.length) continue;
    parts.push(
      <Fragment key={start}>
        {text.slice(at, start)}
        <mark className={`${styles.pen} ${styles[color]}`}>{text.slice(start, end)}</mark>
      </Fragment>,
    );
    at = end;
  }
  return (
    <>
      {parts}
      {text.slice(at)}
    </>
  );
}
