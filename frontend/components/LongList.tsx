"use client";
// 긴 목록: 처음에는 앞의 몇 개만 보여 주고 "더 보기"로 이어서 봐요. 많을 때만 찾기 칸이 나와요 (marker ui와 같은 방식).
import { useState } from "react";
import ui from "./ui.module.css";

const FIND_FROM = 20; // 이보다 많을 때만 찾기 칸을 보여 줘요

const plain = (text: string) => text.normalize("NFC").toLowerCase().replace(/\s/g, "");

/** key가 바뀌면(다른 것으로 거르거나 찾으면) 처음 개수로 돌아가요 */
export function useMore<T>(rows: T[], step: number, key: string) {
  const [opened, setOpened] = useState({ key, count: step });
  const count = opened.key === key ? opened.count : step;
  return {
    visible: rows.slice(0, count),
    more: rows.length > count && (
      <div className={ui.more}>
        <span>
          {rows.length}개 중 {count}개를 보여요
        </span>
        <button
          type="button"
          className={ui.btn}
          onClick={() => setOpened({ key, count: count + step })}
        >
          더 보기
        </button>
      </div>
    ),
  };
}

/** what: "봇 이름"처럼 무엇으로 찾는지. total이 적으면 칸을 숨겨요 */
export function useFind(what: string, total: number, from = FIND_FROM) {
  const [text, setText] = useState("");
  const wanted = plain(text);
  return {
    text: wanted,
    has: (...values: (string | null)[]) =>
      !wanted || values.some((value) => value && plain(value).includes(wanted)),
    find: total > from && (
      <input
        type="search"
        className={`${ui.input} ${ui.find}`}
        placeholder={`${what}으로 찾기`}
        aria-label={`${what}으로 찾기`}
        value={text}
        onChange={(event) => setText(event.target.value)}
      />
    ),
  };
}
