"use client";
// 봇과 대화하는 칸 + 이번에 시험지에 추가한 질문
import { PageLink } from "@/components/PageSwap";
import { useEffect, useRef, useState } from "react";
import { askBot, type BotSource, type QuestionType } from "@/lib/api";
import { useAddedQuestions } from "@/lib/addedQuestions";
import { TYPE_NAMES } from "@/lib/labels";
import ui from "./ui.module.css";
import styles from "./AskBot.module.css";

type Message = {
  question: string;
  answer: string | null; // null = 기다리는 중
  sources: BotSource[];
  error: string | null;
  added: boolean;
};

const sourceText = ({ source, page }: BotSource) => (page ? `${source} ${page}쪽` : source);

function errorText(code: string | undefined): string {
  if (code === "not_built") return "직접 물어보기는 준비 중이에요.";
  if (code === "bot_unreachable") return "봇에 연결하지 못했어요. 봇이 켜져 있는지 봐 주세요.";
  return "답을 받지 못했어요. 잠시 뒤에 다시 물어봐 주세요.";
}

export default function AskBot({ botId, botName }: { botId: number; botName: string }) {
  const { added, add } = useAddedQuestions();
  const [messages, setMessages] = useState<Message[]>([]);
  const [open, setOpen] = useState<number | null>(null); // 추가 칸이 열린 대화
  const list = useRef<HTMLDivElement>(null);
  const asking = useRef<AbortController>(null);
  const waiting = messages.some((m) => m.answer === null && !m.error);

  useEffect(() => {
    list.current?.scrollTo({ top: list.current.scrollHeight });
  }, [messages.length, waiting]);

  // 추가 칸을 열면 "시험지에 넣기" 버튼까지 보이게 내려요
  useEffect(() => {
    if (open !== null) list.current?.querySelector("form")?.scrollIntoView({ block: "nearest" });
  }, [open]);

  // 화면을 떠나면 기다리던 답을 취소해요
  useEffect(() => () => asking.current?.abort(), []);

  const update = (index: number, change: Partial<Message>) =>
    setMessages((all) => all.map((m, i) => (i === index ? { ...m, ...change } : m)));

  async function send(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const question = String(new FormData(form).get("question")).trim();
    if (!question || waiting) return;
    const index = messages.length;
    setMessages([...messages, { question, answer: null, sources: [], error: null, added: false }]);
    form.reset();
    const controller = new AbortController();
    asking.current = controller;
    try {
      const { answer, sources } = await askBot(botId, question, controller.signal);
      update(index, { answer, sources });
    } catch (error) {
      if (controller.signal.aborted) return;
      update(index, { error: errorText(error?.code) });
    }
  }

  function addToExam(event: React.FormEvent<HTMLFormElement>, index: number) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const [first] = messages[index].sources;
    add({
      text: String(data.get("text")).trim(),
      expected: String(data.get("expected")).trim(),
      type: data.get("type") as QuestionType,
      source: first ? sourceText(first) : "봇이 근거를 주지 않음",
    });
    update(index, { added: true });
    setOpen(null);
  }

  return (
    <div className={styles.two}>
      <section aria-label="봇과 대화" className={styles.chat}>
        <div className={ui.tableTop}>
          <h2>봇에게 직접 물어보기</h2>
          <span className={ui.note}>마음에 드는 질문은 시험지에 담을 수 있어요</span>
        </div>

        <div ref={list} className={styles.messages} aria-live="polite">
          {messages.length === 0 && (
            <p className={styles.empty}>궁금한 걸 물어보세요. 봇이 어떻게 답하는지 볼 수 있어요.</p>
          )}
          {messages.map((m, i) => (
            <div key={i} className={styles.turn}>
              <div className={styles.me}>
                <small>나</small>
                <p>{m.question}</p>
              </div>
              <div className={styles.bot}>
                <small>{botName}</small>
                <p>{m.error ?? m.answer ?? "답하는 중이에요…"}</p>
                {m.answer !== null && (
                  <div className={styles.row}>
                    <span className={m.sources.length > 0 ? styles.source : styles.noSource}>
                      {m.sources.length > 0
                        ? `봇이 댄 근거 · ${m.sources.map(sourceText).join(", ")}`
                        : "봇이 근거를 주지 않았어요"}
                    </span>
                    <button
                      type="button"
                      className={styles.add}
                      disabled={m.added}
                      aria-expanded={open === i}
                      onClick={() => setOpen(open === i ? null : i)}
                    >
                      {m.added ? "✓ 시험지에 담음" : "+ 시험지에 추가"}
                    </button>
                  </div>
                )}
                {open === i && (
                  <form className={styles.form} onSubmit={(event) => addToExam(event, i)}>
                    <label className={ui.field}>
                      질문
                      <input
                        className={ui.input}
                        name="text"
                        defaultValue={m.question}
                        required
                        autoFocus
                      />
                    </label>
                    <label className={ui.field}>
                      <span>
                        기대 답 <small>선택 · 비워 두면 문서 근거로 채점해요</small>
                      </span>
                      <textarea className={ui.input} name="expected" rows={2} />
                    </label>
                    <label className={ui.field}>
                      질문 종류
                      <select className={ui.input} name="type">
                        {Object.entries(TYPE_NAMES).map(([type, name]) => (
                          <option key={type} value={type}>
                            {name}
                          </option>
                        ))}
                      </select>
                    </label>
                    <div className={styles.formEnd}>
                      <button type="button" className={ui.btn} onClick={() => setOpen(null)}>
                        취소
                      </button>
                      <button type="submit" className={ui.btnDark}>
                        시험지에 넣기
                      </button>
                    </div>
                  </form>
                )}
              </div>
            </div>
          ))}
        </div>

        <form className={styles.send} onSubmit={send}>
          <input
            className={ui.input}
            name="question"
            aria-label="질문"
            placeholder="봇에게 물어볼 질문을 적어 주세요"
            autoComplete="off"
          />
          <button type="submit" className={ui.btnDark} disabled={waiting}>
            보내기
          </button>
        </form>
      </section>

      <aside aria-labelledby="added" className={`${ui.pad} ${styles.side}`}>
        <h2 id="added">시험지에 추가한 질문</h2>
        {added.length === 0 ? (
          <p className={ui.note}>
            아직 없어요. 대화에서 &ldquo;시험지에 추가&rdquo;를 눌러 보세요.
          </p>
        ) : (
          <>
            <ol>
              {added.map((q, i) => (
                <li key={i}>
                  {q.text}
                  <span className={ui.sub}>
                    {q.type ? `${TYPE_NAMES[q.type]} · ` : ""}
                    {q.source}
                  </span>
                </li>
              ))}
            </ol>
            <p className={ui.note}>아직 서버에 저장되지 않아요. 이 탭을 닫으면 사라져요.</p>
          </>
        )}
        <PageLink href="/exam" className={ui.btn}>
          시험지 보기 →
        </PageLink>
      </aside>
    </div>
  );
}
