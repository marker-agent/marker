"use client";
// 봇 등록 칸: 꼭 필요한 이름 · 버전 · 주소만 먼저 보이고, 나머지는 펼쳐서 적어요.
// 질문 · 답 칸 이름은 연결 확인에서 안 맞는 걸로 나왔을 때만 물어봐요.
// 서버의 연결 확인은 등록된 봇에만 할 수 있어서, "연결 확인"을 누르면 봇을 먼저 등록해요.
import { useEffect, useRef, useState } from "react";
import { askBot, createBot, type Bot, type BotAnswer, type NewBot } from "@/lib/api";
import { errorText, wrongField } from "@/lib/errorText";
import BriefFields from "./BriefFields";
import Tip from "./Tip";
import ui from "./ui.module.css";
import styles from "./NewBotForm.module.css";

const PROFILE = ["topic", "audience", "instructions"] as const;

function readBot(form: HTMLFormElement): NewBot {
  const data = new FormData(form);
  const text = (name: string) => String(data.get(name) ?? "").trim();
  const questionField = text("questionField");
  const answerPath = text("answerPath");
  return {
    name: text("name"),
    version: text("version"),
    endpoint: text("endpoint"),
    ...(questionField && { request: { questionField } }),
    ...(answerPath && { response: { answerPath } }),
    profile: Object.fromEntries(PROFILE.map((key) => [key, text(key)]).filter(([, v]) => v)),
  };
}

export default function NewBotForm({ onDone }: { onDone: (bot: Bot) => void }) {
  const form = useRef<HTMLFormElement>(null);
  // 이미 등록한 봇. 다시 눌러도 같은 내용이면 또 만들지 않아요
  const registered = useRef<{ content: string; bot: Bot } | null>(null);
  const result = useRef<HTMLDivElement>(null);
  const testing = useRef<AbortController>(null);
  const [busy, setBusy] = useState<"test" | "save" | null>(null);
  const [reply, setReply] = useState<BotAnswer | null>(null);
  const [error, setError] = useState("");
  const [tried, setTried] = useState(false); // 봇은 등록됐는데 연결이 안 됐어요
  const [ask, setAsk] = useState({ question: false, answer: false }); // 물어볼 칸
  const fields = useRef<HTMLDivElement>(null);
  const [briefOpen, setBriefOpen] = useState(false);

  // 화면을 떠나면 기다리던 연결 확인을 취소해요 (봇 등록은 서버에 남는 일이라 취소하지 않아요)
  useEffect(() => () => testing.current?.abort(), []);

  // 칸을 많이 펼쳤을 때도 결과가 바로 보이게 해요
  useEffect(() => {
    if (reply || error) (fields.current ?? result.current)?.scrollIntoView({ block: "nearest" });
  }, [reply, error]);

  async function register(): Promise<Bot> {
    const bot = readBot(form.current);
    const content = JSON.stringify(bot);
    if (registered.current?.content !== content)
      registered.current = { content, bot: await createBot(bot) };
    return registered.current.bot;
  }

  async function test() {
    if (!form.current.reportValidity()) return;
    setBusy("test");
    setReply(null);
    setError("");
    setTried(false);
    const controller = new AbortController();
    testing.current = controller;
    let botId: number | undefined;
    try {
      ({ botId } = await register());
      setReply(await askBot(botId, undefined, controller.signal));
    } catch (e) {
      if (controller.signal.aborted) return;
      setError(errorText(e));
      setTried(botId !== undefined);
      const field = wrongField(e);
      if (field) setAsk((old) => ({ ...old, [field]: true }));
    }
    setBusy(null);
  }

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setBusy("save");
    setError("");
    setTried(false);
    try {
      onDone(await register());
    } catch (e) {
      setError(errorText(e));
      setBusy(null);
    }
  }

  return (
    <form ref={form} className={styles.form} onSubmit={save}>
      <div className={styles.fields}>
        <div className={styles.pair}>
          <label className={ui.field}>
            <span>
              이름 <i className={ui.need}>*</i>
            </span>
            <input
              className={ui.input}
              name="name"
              placeholder="예: 도서관 안내봇"
              maxLength={100}
              required
            />
          </label>
          <label className={ui.field}>
            <span>
              버전 이름 <i className={ui.need}>*</i>
            </span>
            <input
              className={ui.input}
              name="version"
              placeholder="예: 12월 첫 버전"
              maxLength={20}
              required
            />
          </label>
        </div>
        <label className={ui.field}>
          <span>
            봇 주소 <i className={ui.need}>*</i>{" "}
            <small>모르면 봇을 만든 분에게 &ldquo;API 주소&rdquo;를 물어보세요</small>
          </span>
          <input
            className={ui.input}
            name="endpoint"
            type="url"
            placeholder="https://bot.example.com/chat"
            maxLength={500}
            required
          />
        </label>
        <div className={styles.brief}>
          {/* 펼침 단추와 "?"를 따로 둬서, "?"를 눌러도 칸이 접히거나 펴지지 않아요 */}
          <div className={styles.briefTitle}>
            <button
              type="button"
              className={styles.fold}
              aria-expanded={briefOpen}
              aria-controls="new-bot-brief"
              onClick={() => setBriefOpen(!briefOpen)}
            >
              봇 설명서 (선택)
            </button>
            <Tip about="봇 설명서">적어 두면 이 봇에 더 맞는 질문을 만들어요. 비워 둬도 돼요.</Tip>
          </div>
          {/* 접어도 적은 내용은 남아 있어요 */}
          <div id="new-bot-brief" className={styles.inside} hidden={!briefOpen}>
            <BriefFields />
          </div>
        </div>
        <div ref={result} role="status" className={styles.result}>
          {error && <p>{error}</p>}
          {tried && <p className={ui.note}>고친 뒤에는 버전 이름도 바꿔서 다시 확인해 주세요.</p>}
          {reply && (
            <>
              <b>연결됐어요. 봇이 이렇게 답했어요.</b>
              <p>{reply.answer}</p>
            </>
          )}
        </div>
        {(ask.question || ask.answer) && (
          <div ref={fields} className={styles.ask}>
            {ask.question && (
              <label className={ui.field}>
                <span>
                  질문을 넣는 칸 이름 <small>봇을 만든 분에게 물어보세요</small>
                </span>
                <input className={ui.input} name="questionField" placeholder="예: question" />
              </label>
            )}
            {ask.answer && (
              <label className={ui.field}>
                <span>
                  답이 들어 있는 칸 이름 <small>봇을 만든 분에게 물어보세요</small>
                </span>
                <input className={ui.input} name="answerPath" placeholder="예: data.reply" />
              </label>
            )}
          </div>
        )}
      </div>

      <div className={styles.foot}>
        <span className={ui.note}>연결 확인을 눌러도 봇이 등록돼요.</span>
        <button type="button" className={ui.btn} onClick={test} disabled={busy !== null}>
          {busy === "test" ? "확인하는 중…" : "연결 확인"}
        </button>
        <button type="submit" className={ui.btnDark} disabled={busy !== null}>
          {busy === "save" ? "등록하는 중…" : "등록"}
        </button>
      </div>
    </form>
  );
}
