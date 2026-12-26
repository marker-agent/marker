"use client";
// 봇 등록 폼: 설명서 → 연결 → 문서 → 시험지 → 질문 확인(문서로 만들 때) 또는 검사 시작.
// 서버의 연결 확인은 등록된 봇에만 할 수 있어서, "연결 확인"을 누르면 봇을 먼저 등록해요.
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  askBot,
  canMakeQuestions,
  createBot,
  makeQuestions,
  startRun,
  uploadQuestionSet,
  type BotAnswer,
  type NewBot,
} from "@/lib/api";
import { errorText } from "@/lib/errorText";
import BriefFields from "./BriefFields";
import ui from "./ui.module.css";
import styles from "./NewBotForm.module.css";

const PROFILE = ["topic", "audience", "must", "must_not", "instructions"] as const;
const UPLOAD = "upload"; // 시험지 고르는 칸에서 "새 파일 올리기"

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

type Exam = { questionSetId: number; name: string };

export default function NewBotForm({ exams }: { exams: Exam[] }) {
  const router = useRouter();
  const form = useRef<HTMLFormElement>(null);
  // 이미 등록한 봇 · 올린 시험지. 다시 눌러도 같은 내용이면 또 만들지 않아요
  const registered = useRef<{ content: string; botId: number } | null>(null);
  const uploaded = useRef<{ file: File; name: string; questionSetId: number } | null>(null);
  const testing = useRef<AbortController>(null);
  const [busy, setBusy] = useState<"test" | "start" | null>(null);
  const [reply, setReply] = useState<BotAnswer | null>(null);
  const [testError, setTestError] = useState("");
  const [startError, setStartError] = useState("");
  const [exam, setExam] = useState(exams.length > 0 ? String(exams[0].questionSetId) : UPLOAD);

  // 문서로 질문 만들기(make) 또는 내 시험지(own)
  const [source, setSource] = useState<"make" | "own">(canMakeQuestions ? "make" : "own");
  const making = source === "make";

  // 화면을 떠나면 기다리던 연결 확인을 취소해요 (봇 등록 · 검사 시작은 서버에 남는 일이라 취소하지 않아요)
  useEffect(() => () => testing.current?.abort(), []);

  function pickSource(next: "make" | "own") {
    setSource(next);
    // 앞에서 "적어 주세요"라고 막아 둔 칸이 남아 있으면, 선택으로 바뀌어도 못 넘어가서 풀어 줘요
    for (const name of ["topic", "audience"])
      (form.current.elements.namedItem(name) as HTMLInputElement).setCustomValidity("");
  }

  async function register(): Promise<number> {
    const bot = readBot(form.current);
    const content = JSON.stringify(bot);
    if (registered.current?.content !== content) {
      const { botId } = await createBot(bot);
      registered.current = { content, botId };
    }
    return registered.current.botId;
  }

  async function pickExam(): Promise<number> {
    if (exam !== UPLOAD) return Number(exam);
    const data = new FormData(form.current);
    const file = data.get("examFile") as File;
    const name = String(data.get("examName")).trim() || file.name.replace(/\.[^.]+$/, "");
    if (uploaded.current?.file !== file || uploaded.current.name !== name) {
      const { questionSetId } = await uploadQuestionSet(name, file);
      uploaded.current = { file, name, questionSetId };
    }
    return uploaded.current.questionSetId;
  }

  async function test() {
    // 시험지는 아직 안 골라도 되니, 봇 칸만 채웠는지 봐요
    const fields = ["name", "version", "endpoint"].map(
      (name) => form.current.elements.namedItem(name) as HTMLInputElement,
    );
    if (!fields.every((field) => field.reportValidity())) return;
    setBusy("test");
    setReply(null);
    setTestError("");
    const controller = new AbortController();
    testing.current = controller;
    try {
      setReply(await askBot(await register(), undefined, controller.signal));
    } catch (error) {
      if (controller.signal.aborted) return;
      setTestError(errorText(error));
    }
    setBusy(null);
  }

  async function start(event: React.FormEvent) {
    event.preventDefault();
    setBusy("start");
    setStartError("");
    try {
      if (making) {
        const botId = await register();
        const { draftId } = await makeQuestions(botId);
        router.push(`/bots/${botId}/questions/${draftId}`);
        return;
      }
      const questionSetId = await pickExam();
      const { runId } = await startRun(await register(), questionSetId);
      router.push(`/runs/${runId}`);
    } catch (error) {
      setStartError(errorText(error));
      setBusy(null);
    }
  }

  return (
    <form ref={form} className={styles.form} onSubmit={start}>
      <section aria-labelledby="s1" className={styles.step}>
        <h2 id="s1">
          <span>01</span>봇 설명서
        </h2>
        <p>
          {making
            ? "주제와 대상을 보고 질문을 만들어요. 나머지는 비워 둬도 돼요."
            : "어떤 봇인지 알려 주세요. 다 선택이라 비워 두고 넘어가도 돼요."}
        </p>
        <BriefFields needTopic={making} />
      </section>

      <section aria-labelledby="s2" className={styles.step}>
        <h2 id="s2">
          <span>02</span>봇 연결
        </h2>
        <div className={styles.pair}>
          <label className={ui.field}>
            이름
            <input
              className={ui.input}
              name="name"
              placeholder="예: 도서관 안내봇"
              maxLength={100}
              required
            />
          </label>
          <label className={ui.field}>
            버전 이름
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
            봇 주소{" "}
            <small>
              질문을 보낼 주소예요. 모르면 봇을 만든 개발자에게 &ldquo;API 주소&rdquo;를 물어봐
              주세요
            </small>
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
        <details className={styles.more}>
          <summary>연결이 안 되면: 질문과 답이 오가는 칸 이름</summary>
          <div className={styles.half}>
            <label className={ui.field}>
              <span>
                질문을 보낼 칸 <small>비우면 message</small>
              </span>
              <input className={ui.input} name="questionField" placeholder="message" />
            </label>
            <label className={ui.field}>
              <span>
                답이 오는 칸 <small>비우면 answer</small>
              </span>
              <input className={ui.input} name="answerPath" placeholder="예: data.reply" />
            </label>
          </div>
        </details>
        <div className={styles.act}>
          <button type="button" className={ui.btn} onClick={test} disabled={busy !== null}>
            {busy === "test" ? "확인하는 중…" : "연결 확인"}
          </button>
          <span className={ui.note}>누르면 봇을 등록하고 인사말을 한 번 보내요.</span>
        </div>
        <div role="status" className={styles.result}>
          {testError && <p>{testError}</p>}
          {reply && (
            <>
              <b>연결됐어요. 봇이 이렇게 답했어요.</b>
              <p>{reply.answer}</p>
            </>
          )}
        </div>
      </section>

      <section aria-labelledby="s3" className={styles.step}>
        <h2 id="s3">
          <span>03</span>문서 <small className={ui.soon}>준비 중</small>
        </h2>
        <p>
          문서 올리기는 준비 중이에요.{" "}
          {canMakeQuestions ? "지금은 예시 문서로 질문을 만들어요." : "지금은 넘어가도 돼요."}
        </p>
      </section>

      <section aria-labelledby="s4" className={styles.step}>
        <h2 id="s4">
          <span>04</span>시험지
        </h2>
        <fieldset className={styles.choices}>
          <legend>어떤 질문으로 검사할까요?</legend>
          <label className={styles.choice}>
            <input
              type="radio"
              name="source"
              checked={making}
              onChange={() => pickSource("make")}
              disabled={!canMakeQuestions}
            />
            <span>
              <b>문서로 질문 만들기</b>
              {canMakeQuestions ? (
                "MARKER가 질문 30개를 만들어요"
              ) : (
                <small className={ui.soon}>준비 중</small>
              )}
            </span>
          </label>
          <label className={styles.choice}>
            <input
              type="radio"
              name="source"
              checked={!making}
              onChange={() => pickSource("own")}
            />
            <span>
              <b>내 시험지로 검사</b>
              만들어 둔 질문을 그대로 써요
            </span>
          </label>
        </fieldset>
        {!making && (
          <label className={ui.field}>
            어떤 시험지로 검사할까요?
            <select
              className={ui.input}
              value={exam}
              onChange={(event) => setExam(event.target.value)}
            >
              {exams.map(({ questionSetId, name }) => (
                <option key={questionSetId} value={questionSetId}>
                  {name}
                </option>
              ))}
              <option value={UPLOAD}>새 시험지 파일 올리기</option>
            </select>
          </label>
        )}
        {!making && exam === UPLOAD && (
          <div className={styles.half}>
            <label className={ui.field}>
              <span>
                시험지 파일 <small>한 줄에 질문 하나인 JSONL</small>
              </span>
              <input className={ui.input} name="examFile" type="file" accept=".jsonl" required />
            </label>
            <label className={ui.field}>
              <span>
                시험지 이름 <small>비우면 파일 이름</small>
              </span>
              <input className={ui.input} name="examName" maxLength={100} />
            </label>
          </div>
        )}
      </section>

      <div className={styles.foot}>
        <button type="submit" className={ui.btnDark} disabled={busy !== null}>
          {busy === "start" ? "시작하는 중…" : making ? "질문 만들기 →" : "검사 시작 →"}
        </button>
        <p role="status" className={ui.note}>
          {startError}
        </p>
      </div>
    </form>
  );
}
