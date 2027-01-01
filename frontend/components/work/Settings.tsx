"use client";
// 설정 창. 아직 안 되는 것은 "준비 중"으로 적고, 바꿀 수 없는 값은 지금 값만 보여 줘요.
import { useState } from "react";
import { useRouter } from "next/navigation";
import { canReport } from "@/lib/api";
import { useDesk } from "./Desk";
import Icon, { type IconName } from "./Icon";
import { FONTS, SIZES, THEMES, type Look } from "./look";
import Popup from "./Popup";
import { autoReport, setAutoReport } from "./reporting";
import ui from "./parts.module.css";
import styles from "./Settings.module.css";

const FAKE = process.env.NEXT_PUBLIC_USE_FAKE === "true";

const TABS = {
  화면: "screen",
  "MCP 연결": "plug",
  "실행 기본값": "sliders",
  데이터: "data",
  개인정보: "lock",
  알림: "bell",
  단축키: "keys",
  정보: "info",
  계정: "person",
} as const satisfies Record<string, IconName>;
export type Tab = keyof typeof TABS;

type Row = { name: string; note?: string; soon?: boolean; head?: string; value?: React.ReactNode };

function Select<T extends string | number>({
  label,
  value,
  options,
  onPick,
}: {
  label: string;
  value: T;
  options: readonly (readonly [T, string])[];
  onPick: (value: T) => void;
}) {
  return (
    <select
      aria-label={label}
      className={`${ui.select} ${styles.select}`}
      value={value}
      onChange={(event) => onPick(options[event.target.selectedIndex][0])}
    >
      {options.map(([key, name]) => (
        <option key={key} value={key}>
          {name}
        </option>
      ))}
    </select>
  );
}

function Switch({
  label,
  on,
  onFlip,
}: {
  label: string;
  on: boolean;
  onFlip?: (on: boolean) => void;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      aria-label={label}
      className={styles.switch}
      disabled={!onFlip}
      onClick={() => onFlip?.(!on)}
    />
  );
}

export default function Settings({
  tab,
  onTab,
  onClose,
}: {
  tab: Tab;
  onTab: (tab: Tab) => void;
  onClose: () => void;
}) {
  const router = useRouter();
  const { look, setLook } = useDesk();
  const [query, setQuery] = useState("");
  const [auto, setAuto] = useState(autoReport);
  const go = (href: string) => {
    onClose();
    router.push(href);
  };
  const open = (label: string, href: string) => (
    <button type="button" className={ui.line} onClick={() => go(href)}>
      {label}
    </button>
  );

  const rows: Record<Tab, Row[]> = {
    화면: [
      {
        name: "언어",
        note: "영어 화면은 준비 중이에요.",
        value: (
          <span className={styles.pair}>
            <button type="button" disabled>
              English
            </button>
            <button type="button" aria-pressed="true">
              한국어
            </button>
          </span>
        ),
      },
      {
        name: "테마",
        note: "Darcula와 Dark+는 IntelliJ, VS Code 색을 따라요.",
        value: (
          <Select
            label="테마"
            value={look.theme}
            options={Object.entries(THEMES) as [Look["theme"], string][]}
            onPick={(theme) => setLook({ theme })}
          />
        ),
      },
      {
        name: "글꼴",
        value: (
          <Select
            label="글꼴"
            value={look.font}
            options={Object.entries(FONTS).map(([key, [name]]) => [key as Look["font"], name])}
            onPick={(font) => setLook({ font })}
          />
        ),
      },
      {
        name: "글자 크기",
        note: "Ctrl과 마우스 휠, Ctrl과 +, -로도 바꿔요.",
        value: (
          <Select
            label="글자 크기"
            value={look.size}
            options={SIZES as readonly (readonly [number, string])[]}
            onPick={(size) => setLook({ size })}
          />
        ),
      },
      {
        name: "촘촘하게 보기",
        note: "목록과 표의 줄 간격을 좁혀요.",
        value: (
          <Switch label="촘촘하게 보기" on={look.dense} onFlip={(dense) => setLook({ dense })} />
        ),
      },
    ],
    "MCP 연결": [
      {
        head: "MCP 클라이언트",
        name: "연결 상태",
        soon: true,
        note: "클로드 코드, Codex 같은 곳에서 평가를 실행하는 기능이에요. 생기면 MCP로 실행한 평가도 평가 기록에 표시돼요.",
        value: "아직 연결 안 됨",
      },
    ],
    "실행 기본값": [
      {
        name: "응답 타임아웃",
        note: "이 시간 안에 응답이 없으면 재시도해요. 바꾸는 기능은 준비 중이에요.",
        value: "30초",
      },
      { name: "동시 실행 수", soon: true, note: "지금은 테스트 케이스를 순차 실행해요." },
      { name: "재시도", value: "3번까지" },
      { name: "평가당 예산", soon: true, note: "아직은 비용이 커져도 저절로 멈추지 않아요." },
    ],
    데이터: [
      {
        name: "결과 저장",
        note: "평가 하나가 평가 기록 한 줄로 남아요. 저절로 지우지 않아요.",
        value: "MARKER 서버",
      },
      { head: "문서 파싱", name: "PDF 파싱", value: "서버에서 파싱" },
      {
        name: "스캔 페이지",
        note: "그림으로만 된 쪽은 글자를 읽지 못해요. OCR은 아직 지원하지 않아요.",
      },
    ],
    개인정보: [
      {
        name: "데이터 위치",
        note: "문서와 결과는 MARKER 서버에 남아요. 질문은 평가할 봇으로, 채점 데이터는 OpenAI API로 전송돼요.",
      },
      {
        name: "개인정보(PII) 마스킹",
        soon: true,
        note: "지금은 마스킹 없이 원문을 전송해요. 개인정보가 포함된 문서나 질문은 쓰지 마세요.",
        value: <Switch label="개인정보(PII) 마스킹" on={false} />,
      },
      { name: "로그", note: "질문과 응답 원문이 서버에 저장돼요." },
      {
        name: "오판정 신고 바로 보내기",
        soon: !canReport,
        note: "신고하면 질문, 응답, 근거 문장을 MARKER 팀에 바로 보내요. 끄면 다음 신고 때 다시 물어봐요.",
        value: (
          <Switch
            label="오판정 신고 바로 보내기"
            on={auto}
            onFlip={
              canReport
                ? (on) => {
                    setAutoReport(on);
                    setAuto(on);
                  }
                : undefined
            }
          />
        ),
      },
    ],
    알림: [
      {
        name: "평가 완료 알림",
        soon: true,
        note: "브라우저 알림과 소리로 알려 줘요.",
        value: <Switch label="평가 완료 알림" on={false} />,
      },
    ],
    단축키: [
      { name: "새 평가 열기", value: <kbd>Ctrl+Shift+O</kbd> },
      { name: "메뉴 접기 · 펴기", value: <kbd>Ctrl+B</kbd> },
      { name: "설정 열기", value: <kbd>Ctrl+,</kbd> },
      { name: "글자 크게 · 작게 (0은 기본)", value: <kbd>Ctrl + - 0 · 휠</kbd> },
      {
        name: "원문 확대 · 축소",
        note: "마우스를 원문 위에 두고 돌려요.",
        value: <kbd>Ctrl 휠</kbd>,
      },
      { name: "설정 닫기", value: <kbd>Esc</kbd> },
      { name: "다음 · 이전 테스트 케이스", value: <kbd>↓ ↑</kbd> },
      { name: "다시 채점", soon: true },
    ],
    정보: [
      { name: "버전", value: FAKE ? "MARKER 웹 · 예시 데이터" : "MARKER 웹" },
      { name: "업데이트", note: "웹은 새로고침하면 늘 최신이에요.", value: "자동" },
      ...(FAKE
        ? [
            {
              name: "예시 평가",
              note: "미리 만들어 둔 결과를 눌러 봐요.",
              value: open("열기", "/reports/21"),
            },
          ]
        : []),
      {
        name: "개발자 모드 소개",
        note: "로그인 없이 내 PC에서 쓰는 방법이에요.",
        value: open("열기", "/developers"),
      },
    ],
    계정: FAKE
      ? [
          { name: "로그인한 계정", value: "예시 관리자" },
          { name: "계정 종류", value: "관리자" },
          { name: "로그아웃", value: open("로그아웃", "/login") },
        ]
      : [{ name: "로그인", soon: true, note: "지금은 로그인 없이 모두 같은 기록을 봐요." }],
  };

  // 검색하면 모든 칸에서 찾아요
  const word = query.trim().toLowerCase();
  const found = (Object.keys(TABS) as Tab[]).map((name) => ({
    name,
    rows: rows[name].filter((row) =>
      `${name} ${row.name} ${row.note ?? ""}`.toLowerCase().includes(word),
    ),
  }));
  const shown = found.filter((f) => (word ? f.rows.length > 0 : f.name === tab));

  return (
    <Popup title="설정" kind="settings" onClose={onClose}>
      <div className={styles.both}>
        <div className={styles.side}>
          <input
            type="search"
            name="setting"
            aria-label="설정 검색"
            placeholder="설정 검색"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
          <div role="tablist" aria-label="설정 종류" aria-orientation="vertical">
            {(Object.keys(TABS) as Tab[]).map((name) => (
              <button
                key={name}
                type="button"
                role="tab"
                aria-selected={!word && name === tab}
                onClick={() => {
                  setQuery("");
                  onTab(name);
                }}
              >
                <Icon name={TABS[name]} />
                {name}
              </button>
            ))}
          </div>
        </div>
        <div className={styles.page} role="tabpanel" aria-label={word ? "찾은 설정" : tab}>
          {shown.length === 0 && <p className={styles.none}>찾는 설정이 없어요.</p>}
          {shown.map((part) => (
            <section key={part.name}>
              <h3>{part.name}</h3>
              <div className={styles.rows}>
                {part.rows.map((row) => (
                  <div key={row.name}>
                    {row.head && <h4>{row.head}</h4>}
                    <div className={styles.row}>
                      <div>
                        <b>{row.name}</b>
                        {row.soon && <span className={ui.soon}>준비 중</span>}
                        {row.note && <small>{row.note}</small>}
                      </div>
                      {row.value && <div className={styles.value}>{row.value}</div>}
                    </div>
                  </div>
                ))}
              </div>
            </section>
          ))}
        </div>
      </div>
    </Popup>
  );
}
