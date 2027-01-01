"use client";
// 봇이 답할 때 본 글들. 누르면 오른쪽 원문이 그 쪽으로 가요.
import { useState } from "react";
import type { BotSource } from "@/lib/api";
import type { OnPage } from "./PageButton";
import { sameFile, type Spot } from "./SourcePane";
import styles from "./SeenPages.module.css";

const FIRST = 5;

const isAt = (source: BotSource, spot: Spot) =>
  source.page === spot.page && sameFile(source.source, spot.filename);

/** 정답이 적힌 쪽과 견줘서 한마디로. 봇이 문서 이름을 안 주거나 다르게 부르면 견줄 수 없어서 말하지 않아요 */
function compare(sources: BotSource[], answers: Spot[]): string | null {
  if (sources.some((s) => s.source === null)) return null;
  const known = sources.some(
    (s) => s.page !== null && answers.some((a) => sameFile(s.source, a.filename)),
  );
  if (!known) return null;
  const missed = answers.filter((spot) => !sources.some((s) => isAt(s, spot)));
  if (missed.length === 0) return "정답 근거 포함";
  if (missed.length === answers.length) return "다른 쪽을 참조함";
  return `${missed.map((spot) => spot.name).join(", ")} 누락`;
}

export default function SeenPages({
  sources,
  answers,
  here,
  onPage,
}: {
  sources: BotSource[];
  answers: Spot[];
  /** 오른쪽 원문에 지금 보이는 곳 */
  here: { page: number; filename: string | null } | null;
  onPage: OnPage;
}) {
  const [all, setAll] = useState(false);
  if (sources.length === 0) return null; // 봇이 본 쪽을 안 알려 주면 줄을 숨겨요
  const note = compare(sources, answers);
  const shown = all ? sources : sources.slice(0, FIRST);

  return (
    <>
      {note ?? `${sources.length}개`}
      <div className={styles.list}>
        {shown.map((source, i) => (
          <button
            key={i}
            type="button"
            className={styles.piece}
            aria-pressed={
              here !== null && source.page === here.page && sameFile(source.source, here.filename)
            }
            disabled={source.page === null}
            onClick={() => onPage(source.page, source.source ?? undefined)}
          >
            <span>
              <b>
                {source.source ?? "이름 없는 문서"}
                {source.page !== null && ` · ${source.page}쪽`}
              </b>
              {answers.some((spot) => isAt(source, spot)) && <em>정답 근거</em>}
            </span>
            {source.text && <span className={styles.text}>{source.text}</span>}
          </button>
        ))}
        {shown.length < sources.length && (
          <button type="button" className={styles.more} onClick={() => setAll(true)}>
            나머지 {sources.length - shown.length}개 보기
          </button>
        )}
      </div>
    </>
  );
}
