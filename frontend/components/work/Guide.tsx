"use client";
// 사용법 창 4장. 그림은 GuideFilm, 글은 시안과 같아요.
import { useState } from "react";
import { useDesk } from "./Desk";
import { FILMS } from "./GuideFilm";
import Icon from "./Icon";
import Popup from "./Popup";
import ui from "./parts.module.css";
import styles from "./Guide.module.css";

const STEPS = [
  ["오답 찾기", "챗봇의 오답을 원문 근거와 비교해요"],
  ["테스트 케이스 검토", "테스트 케이스를 검토하고 고쳐요"],
  ["평가 흐름 보기", "평가는 이렇게 진행돼요"],
  ["봇 연결", "평가할 봇을 연결해요"],
];

export default function Guide({ onClose }: { onClose: () => void }) {
  const { openAddBot, openSettings } = useDesk();
  const [at, setAt] = useState(0);
  const [seen, setSeen] = useState([0]);
  const last = at === STEPS.length - 1;

  function go(to: number) {
    setAt(to);
    setSeen([...new Set([...seen, to])]);
  }

  return (
    <Popup title="사용법" kind="guide" onClose={onClose}>
      <div className={styles.both}>
        <nav aria-label="안내 순서" className={styles.steps}>
          <p>
            <span>둘러보기</span>
            <span>
              {seen.length}/{STEPS.length}
            </span>
          </p>
          {STEPS.map(([name], i) => (
            <button
              key={name}
              type="button"
              aria-current={i === at ? "step" : undefined}
              onClick={() => go(i)}
            >
              <i data-ok={seen.includes(i)}>
                {seen.includes(i) ? <Icon name="check" size={13} /> : i + 1}
              </i>
              {name}
            </button>
          ))}
        </nav>
        <div className={styles.page}>
          <h3>{STEPS[at][1]}</h3>
          {last ? (
            <div className={styles.cards}>
              <section>
                <h4>
                  봇 추가 <small>필수</small>
                </h4>
                <p>봇의 API 주소만 있으면 돼요. 주소가 없으면 예시 봇으로 해 볼 수 있어요.</p>
                <button
                  type="button"
                  className={ui.line}
                  onClick={() => {
                    onClose();
                    openAddBot();
                  }}
                >
                  봇 추가
                </button>
              </section>
              <section>
                <h4>
                  MCP 클라이언트 연결 <small>선택</small>
                </h4>
                <p>클로드 코드, Codex 같은 곳에서 평가를 실행하는 기능이에요. 준비 중이에요.</p>
                <button
                  type="button"
                  className={ui.line}
                  onClick={() => {
                    onClose();
                    openSettings("MCP 연결");
                  }}
                >
                  설정에서 보기
                </button>
              </section>
            </div>
          ) : (
            <div key={at} className={styles.film}>
              {FILMS[at]}
            </div>
          )}
          <div className={styles.foot}>
            {at > 0 && (
              <button type="button" className={ui.line} onClick={() => go(at - 1)}>
                이전
              </button>
            )}
            <button
              type="button"
              className={ui.go}
              data-first
              onClick={() => (last ? onClose() : go(at + 1))}
            >
              {last ? "시작하기" : "다음"}
            </button>
          </div>
        </div>
      </div>
    </Popup>
  );
}
