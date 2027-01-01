"use client";
// 평가 화면의 오른쪽 부분: 가운데 내용(children) + 너비 막대 + 원문 + 오른쪽 위 단추 + 맨 아래 줄.
import { useState } from "react";
import PageSwap, { PageLink } from "@/components/PageSwap";
import { useDesk } from "./Desk";
import Icon from "./Icon";
import SourcePane, { type Source } from "./SourcePane";
import Splitter from "./Splitter";
import styles from "./Stage.module.css";

const FAKE = process.env.NEXT_PUBLIC_USE_FAKE === "true";

export default function Stage({
  source,
  hidden = false,
  onHidden,
  status,
  about,
  children,
}: {
  /** null이면 원문 칸이 없어요 */
  source: Source | null;
  hidden?: boolean;
  onHidden?: (hidden: boolean) => void;
  /** 맨 아래 줄: 지금 상태와 보고 있는 것 */
  status: string;
  about?: string;
  children: React.ReactNode;
}) {
  const { openGuide } = useDesk();
  const [share, setShare] = useState(44); // 원문이 화면 너비에서 차지하는 %
  const open = source !== null && !hidden;
  const fold = hidden ? "원문 펴기" : "원문 접기";

  return (
    <>
      <main id="main" tabIndex={-1} className={styles.main} data-source={open}>
        <PageSwap>{children}</PageSwap>
      </main>
      {open && (
        <>
          <Splitter
            label="원문 너비"
            value={share}
            min={25}
            max={65}
            step={3}
            grow={() => -100 / window.innerWidth}
            onChange={setShare}
          />
          <SourcePane
            source={source}
            share={share}
            onWide={() => setShare(share < 65 ? 65 : 44)}
            onClose={() => onHidden?.(true)}
          />
        </>
      )}
      <div className={styles.tools}>
        <button type="button" aria-label="사용법 보기" title="사용법 보기" onClick={openGuide}>
          <Icon name="pen" size={19} />
        </button>
        {source && (
          <button
            type="button"
            className={styles.fold}
            aria-expanded={open}
            aria-label={fold}
            title={fold}
            onClick={() => onHidden?.(!hidden)}
          >
            <Icon name="right" />
          </button>
        )}
      </div>
      <footer className={styles.foot}>
        <span>
          {status}
          {FAKE && " · 예시 데이터"}
        </span>
        <span>{about}</span>
        <PageLink href="/developers">개발자 모드 소개 →</PageLink>
      </footer>
    </>
  );
}
