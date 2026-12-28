// 답에서 틀린 글자에 형광펜을 칠해요. 위치는 서버가 줘요 (highlights: 0부터, end는 포함 안 함).
// 서버가 위치를 모르면 []가 와서 글자만 그대로 보여요.
import { Fragment } from "react";
import type { Highlight } from "@/lib/api";
import styles from "./Highlighted.module.css";

export default function Highlighted({
  text,
  highlights,
}: {
  text: string;
  highlights: Highlight[];
}) {
  const parts = [];
  let at = 0;
  // 앞에서부터 차례로 자르고, 겹치거나 글 밖으로 나간 위치는 건너뛰어요
  for (const { start, end } of [...highlights].sort((a, b) => a.start - b.start)) {
    if (start < at || end <= start || end > text.length) continue;
    parts.push(
      <Fragment key={start}>
        {text.slice(at, start)}
        <mark className={styles.mark}>{text.slice(start, end)}</mark>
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
