"use client";
// 설치 칸: 운영체제를 고르면 uv 명령이, 추가 기능을 고르면 MARKER 설치 명령이 바뀌어요.
import { useEffect, useState } from "react";
import Command from "./Command";
import { installCommand, LINUX_WINDOW, UV_UNIX, UV_WINDOWS } from "./install";
import styles from "./dev.module.css";

const OS = [
  { id: "win", label: "Windows" },
  { id: "mac", label: "macOS" },
  { id: "linux", label: "Linux" },
];

const EXTRAS = [
  {
    id: "embed",
    name: "뜻 검색",
    note: "약 2GB",
    text: "임베딩 모델을 내려받아요. 단어가 달라도 뜻이 비슷한 근거를 찾아요. 문서가 수십 쪽을 넘으면 넣는 게 좋아요.",
  },
  {
    id: "rerank",
    name: "리랭커",
    note: "준비 중",
    soon: true,
    text: "찾은 근거의 순서를 다시 매겨요. 비슷한 문서가 많을 때 엉뚱한 쪽을 덜 집어요.",
  },
  {
    id: "pymupdf",
    name: "빠른 PDF",
    note: "약 30MB · AGPL",
    text: "PDF를 더 빨리 읽고 깨진 PDF도 읽어요. 제품에 넣어 배포할 땐 AGPL 라이선스를 확인하세요.",
  },
  {
    id: "jev",
    name: "Jev 채점기",
    note: "준비 중",
    soon: true,
    text: "LLM보다 먼저 보는 작은 채점 모델이에요. 그전까지는 LLM이 채점하고, 숫자와 날짜는 코드로 한 번 더 대조해요.",
  },
];

export default function InstallBox() {
  const [os, setOs] = useState("mac");
  const [extras, setExtras] = useState([]);

  // 지금 쓰는 운영체제를 먼저 골라 둬요
  useEffect(() => {
    const ua = navigator.userAgent;
    if (/Windows/.test(ua)) setOs("win");
    else if (/Linux/.test(ua) && !/Android/.test(ua)) setOs("linux");
  }, []);

  const prompt = os === "win" ? "PS>" : "$";
  const toggle = (id) =>
    setExtras(extras.includes(id) ? extras.filter((x) => x !== id) : [...extras, id]);

  return (
    <>
      <div className={styles.osTabs} role="group" aria-label="운영체제">
        {OS.map((o) => (
          <button key={o.id} type="button" aria-pressed={o.id === os} onClick={() => setOs(o.id)}>
            {o.label}
          </button>
        ))}
      </div>
      <div className={styles.installGrid}>
        <div>
          <p className={styles.installStep}>
            <b>1</b>uv 설치 <small>(처음 한 번만, 이미 있으면 건너뛰기)</small>
          </p>
          <Command
            text={os === "win" ? UV_WINDOWS : UV_UNIX}
            label="uv 설치 명령"
            prompt={prompt}
          />
          {os === "linux" && (
            <>
              <p className={styles.installStep}>
                <b>+</b>리눅스만: 창을 띄우려면 GTK가 필요해요 <small>(Debian · Ubuntu)</small>
              </p>
              <Command text={LINUX_WINDOW} label="GTK 설치 명령" />
              <p className={styles.fine}>
                화면이 없는 서버 · CI면 <code>marker ui --out 결과.html</code>로 같은 화면을 HTML
                파일로 받아요.
              </p>
            </>
          )}
          <p className={styles.installStep}>
            <b>2</b>MARKER 설치 <small>(git이 필요해요)</small>
          </p>
          <Command text={installCommand(extras)} label="설치 명령" prompt={prompt} strong />
          <p className={styles.fine}>PyPI에 올리면 명령이 더 짧아져요.</p>
        </div>
        <fieldset className={styles.extras}>
          <legend>
            필요하면 추가 <small>· 고르면 MARKER 설치 명령이 바로 바뀌어요</small>
          </legend>
          {EXTRAS.map((x) => (
            <label key={x.id} className={x.soon ? styles.extraSoon : undefined}>
              <input
                type="checkbox"
                disabled={x.soon}
                checked={extras.includes(x.id)}
                onChange={() => toggle(x.id)}
              />
              <span>
                <b>{x.name}</b> <code>[{x.id}]</code> <i>{x.note}</i>
                <small>{x.text}</small>
              </span>
            </label>
          ))}
        </fieldset>
      </div>
    </>
  );
}
