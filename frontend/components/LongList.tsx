"use client";
// 긴 목록: 한 쪽씩 넘겨 봐요. 쪽 번호는 주소(?page=2)에 있어서 뒤로 가기를 해도 그 쪽이 나와요.
import { useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import ui from "./ui.module.css";
import styles from "./LongList.module.css";

const FIND_FROM = 20; // 이보다 많을 때만 찾기 칸을 보여 줘요

const plain = (text: string) => text.normalize("NFC").toLowerCase().replace(/\s/g, "");

/** 띄어쓰기와 대소문자는 달라도 돼요. 빈칸으로 찾으면 다 맞아요 */
export const matches = (wanted: string, ...values: (string | null)[]) =>
  !plain(wanted) || values.some((value) => value && plain(value).includes(plain(wanted)));

/** 주소의 ?뒤를 바꿔요. 거르거나 찾는 것이 바뀌면 1쪽부터라 page는 늘 지워요 */
export function setQuery(values: Record<string, string | null>, replace = false) {
  const url = new URL(window.location.href);
  url.searchParams.delete("page");
  for (const [key, value] of Object.entries(values))
    if (value) url.searchParams.set(key, value);
    else url.searchParams.delete(key);
  window.history[replace ? "replaceState" : "pushState"](null, "", url);
}

/** 번호 자리가 흔들리지 않게, 쪽이 많으면 늘 7칸이에요: 1 … 4 5 6 … 10 */
function slots(page: number, last: number): (number | null)[] {
  if (last <= 7) return Array.from({ length: last }, (_, i) => i + 1);
  if (page <= 4) return [1, 2, 3, 4, 5, null, last];
  if (page >= last - 3) return [1, null, last - 4, last - 3, last - 2, last - 1, last];
  return [1, null, page - 1, page, page + 1, null, last];
}

/** narrow: 자리가 좁으면 "2 / 5"로 짧게 보여요. top은 목록을 감싼 곳에 붙여요. 쪽을 넘기면 거기로 올라가요 */
export function usePages<T>(rows: T[], size: number, narrow = false) {
  const top = useRef<HTMLElement>(null);
  const last = Math.max(1, Math.ceil(rows.length / size));
  const asked = Number(useSearchParams().get("page")) || 1;
  const page = Math.min(Math.max(1, Math.trunc(asked)), last);

  function go(to: number) {
    setQuery({ page: to > 1 ? String(to) : null });
    if (top.current.getBoundingClientRect().top < 0) top.current.scrollIntoView();
  }

  return {
    top,
    visible: rows.slice((page - 1) * size, page * size),
    pager: last > 1 && (
      <nav
        aria-label="쪽 넘기기"
        data-pager={narrow ? "narrow" : "wide"}
        className={`${styles.pager} ${narrow ? styles.narrow : ""}`}
      >
        <button type="button" aria-label="앞 쪽" disabled={page === 1} onClick={() => go(page - 1)}>
          ←
        </button>
        <span className={styles.short}>
          <b>{page}</b> / {last}
        </span>
        {slots(page, last).map((to, i) =>
          to === null ? (
            <span key={`gap-${i}`} aria-hidden className={styles.gap}>
              ⋯
            </span>
          ) : (
            <button
              key={to}
              type="button"
              className={styles.number}
              aria-label={`${to}쪽`}
              aria-current={to === page ? "page" : undefined}
              onClick={() => go(to)}
            >
              <span>{to}</span>
            </button>
          ),
        )}
        <button
          type="button"
          aria-label="다음 쪽"
          disabled={page === last}
          onClick={() => go(page + 1)}
        >
          →
        </button>
      </nav>
    ),
  };
}

/** what: "봇 이름"처럼 무엇으로 찾는지. total이 적으면 칸을 숨겨요 */
export function useFind(what: string, total: number, from = FIND_FROM) {
  const [text, setText] = useState("");
  return {
    text,
    has: (...values: (string | null)[]) => matches(text, ...values),
    find: total > from && (
      <input
        type="search"
        className={`${ui.input} ${ui.find}`}
        placeholder={`${what}으로 찾기`}
        aria-label={`${what}으로 찾기`}
        value={text}
        onChange={(event) => {
          setText(event.target.value);
          setQuery({}, true);
        }}
      />
    ),
  };
}
