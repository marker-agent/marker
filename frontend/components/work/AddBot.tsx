"use client";
// 봇 추가 창: 엔드포인트와 이름만 먼저 묻고, 나머지는 펼쳐서 적어요.
// 서버의 연결 확인은 등록된 봇에만 할 수 있어서, "연결 확인"을 누르면 봇을 먼저 등록해요.
import { useEffect, useRef, useState } from "react";
import { askBot, createBot, getBots, type Bot, type NewBot } from "@/lib/api";
import { errorText, wrongField } from "@/lib/errorText";
import Icon from "./Icon";
import Popup from "./Popup";
import ui from "./parts.module.css";
import styles from "./AddBot.module.css";

const FAKE = process.env.NEXT_PUBLIC_USE_FAKE === "true";

/** 이름 칸은 하나라서 끝의 v1을 버전으로 떼어 내요. 없으면 v1이에요 */
function readBot(form: HTMLFormElement): NewBot {
  const data = new FormData(form);
  const text = (name: string) => String(data.get(name) ?? "").trim();
  const split = /^(.*\S)\s+(v\d[\w.-]*|v-[\w.-]+)$/i.exec(text("name"));
  const questionField = text("questionField");
  const answerPath = text("answerPath");
  return {
    name: split?.[1] ?? text("name"),
    version: split?.[2] ?? "v1",
    endpoint: text("endpoint"),
    ...(questionField && { request: { questionField } }),
    ...(answerPath && { response: { answerPath } }),
    profile: {},
  };
}

export default function AddBot({
  onClose,
  onDone,
}: {
  /** 연결 확인만 하고 닫아도 봇은 이미 등록돼 있어서, 그 봇을 알려 줘요 */
  onClose: (registered?: Bot) => void;
  onDone: (bot: Bot) => void;
}) {
  const form = useRef<HTMLFormElement>(null);
  // 이미 등록한 봇. 다시 눌러도 같은 내용이면 또 만들지 않아요
  const registered = useRef<{ content: string; bot: Bot } | null>(null);
  const testing = useRef<AbortController>(null);
  const [filled, setFilled] = useState({ url: false, name: false });
  const [busy, setBusy] = useState<"test" | "save" | null>(null);
  const [said, setSaid] = useState<{ text: string; bad: boolean } | null>(null);
  const [more, setMore] = useState(false);

  // 창을 닫으면 기다리던 연결 확인을 취소해요
  useEffect(() => () => testing.current?.abort(), []);

  async function register(): Promise<Bot> {
    const bot = readBot(form.current);
    const content = JSON.stringify(bot);
    const old = registered.current;
    if (old?.content === content) return old.bot;
    // 등록한 봇은 서버에서 고칠 수 없어요. 연결이 안 돼서 주소를 고쳤으면 v1-2처럼 새로 등록해요
    for (let n = 1; ; n++) {
      try {
        const version = n === 1 ? bot.version : `${bot.version}-${n}`;
        registered.current = { content, bot: await createBot({ ...bot, version }) };
        return registered.current.bot;
      } catch (error) {
        const mine = old?.bot.name === bot.name && old.bot.version.startsWith(bot.version);
        if (error?.code !== "bot_version_taken" || !mine || n === 20) throw error;
      }
    }
  }

  async function test() {
    setBusy("test");
    setSaid(null);
    const controller = new AbortController();
    testing.current = controller;
    try {
      const { botId, version } = await register();
      await askBot(botId, undefined, controller.signal);
      const renamed = version !== readBot(form.current).version;
      setSaid({
        text: renamed ? `연결됐어요 ✓ 고친 봇은 ${version}로 등록했어요` : "연결됐어요 ✓",
        bad: false,
      });
    } catch (error) {
      if (controller.signal.aborted) return;
      setSaid({ text: errorText(error), bad: true });
      if (wrongField(error)) setMore(true);
    }
    setBusy(null);
  }

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setBusy("save");
    setSaid(null);
    try {
      onDone(await register());
    } catch (error) {
      setSaid({ text: errorText(error), bad: true });
      setBusy(null);
    }
  }

  async function example() {
    setBusy("save");
    try {
      const bots = await getBots();
      onDone(bots.find((bot) => bot.endpoint?.includes("bot.example.com")) ?? bots[0]);
    } catch (error) {
      setSaid({ text: errorText(error), bad: true });
      setBusy(null);
    }
  }

  return (
    <Popup
      title="봇 추가"
      kind="form"
      easy={false}
      onClose={() => onClose(registered.current?.bot)}
    >
      <div>
        <form
          ref={form}
          className={styles.form}
          onSubmit={save}
          onChange={() => {
            const bot = readBot(form.current);
            setFilled({ url: /^https?:\/\/\S+/.test(bot.endpoint), name: bot.name !== "" });
            setSaid(null);
          }}
        >
          <span className={styles.icon}>
            <Icon name="link" size={19} />
          </span>
          <div className={styles.fields}>
            <b>API 엔드포인트로 연결</b>
            <input
              className={ui.field}
              name="endpoint"
              type="url"
              aria-label="엔드포인트 URL"
              placeholder="https://bot.example.com/chat"
              maxLength={500}
              data-first
              autoComplete="off"
              required
            />
            <input
              className={ui.field}
              name="name"
              aria-label="봇 이름"
              placeholder="봇 이름 (예: 보험 상담 봇 v1)"
              maxLength={100}
              autoComplete="off"
              required
            />
            <details open={more} onToggle={(event) => setMore(event.currentTarget.open)}>
              <summary>인증 헤더 · 요청/응답 필드 매핑</summary>
              <div className={styles.more}>
                <label>
                  요청 필드(질문)
                  <input
                    className={ui.field}
                    name="questionField"
                    placeholder="비워 두면 message"
                    autoComplete="off"
                  />
                </label>
                <label>
                  응답 필드(답변)
                  <input
                    className={ui.field}
                    name="answerPath"
                    placeholder="비워 두면 answer"
                    autoComplete="off"
                  />
                </label>
                <p>인증 헤더는 준비 중이에요. 지금은 열쇠 없이 부를 수 있는 봇만 돼요.</p>
              </div>
            </details>
            <div className={styles.end}>
              <span role="status" data-bad={said?.bad}>
                {busy === "test" ? "봇에 물어보는 중이에요…" : said?.text}
              </span>
              <button
                type="button"
                className={ui.line}
                disabled={busy !== null || !filled.url || !filled.name}
                onClick={test}
              >
                연결 확인
              </button>
              <button
                type="submit"
                className={ui.go}
                disabled={busy !== null || !filled.url || !filled.name}
              >
                추가
              </button>
            </div>
          </div>
        </form>
        {FAKE && (
          <>
            <h3 className={styles.other}>다른 방법</h3>
            <button
              type="button"
              className={styles.example}
              disabled={busy !== null}
              onClick={example}
            >
              <span className={styles.icon}>
                <Icon name="flask" size={19} />
              </span>
              <span>
                <b>예시 봇으로 해 보기</b>
                <small>엔드포인트 없이 바로 실행해 볼 수 있어요</small>
              </span>
            </button>
          </>
        )}
      </div>
    </Popup>
  );
}
