"use client";
// 새 검사: 봇 → 시험지 → 질문 미리보기 → 검사 시작. marker ui의 새 검사와 같은 순서예요.
// 왼쪽에서 고르면 오른쪽 종이에 그 시험지가 보이고, 맨 아래 줄에서 시작해요.
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  canMakeQuestions,
  getQuestions,
  makeQuestions,
  startRun,
  uploadQuestionSet,
  type Bot,
  type Question,
} from "@/lib/api";
import { errorText } from "@/lib/errorText";
import { orSoon } from "@/lib/orNotFound";
import type { Exam } from "@/lib/runs";
import { useFind } from "./LongList";
import NewBot from "./NewBot";
import { PageLink } from "./PageSwap";
import Tip from "./Tip";
import ui from "./ui.module.css";
import styles from "./NewCheck.module.css";

/** 그 봇으로 마지막에 끝낸 검사 */
type Last = { botId: number; questionSetId: number; judgeRunId: number };
type Source = "own" | "make";
type Props = { bots: Bot[]; exams: Exam[]; last: Last[]; askedBot?: number; askedExam?: number };

const PREVIEW = 5;

export default function NewCheck({ bots, exams: used, last, askedBot, askedExam }: Props) {
  const router = useRouter();
  const file = useRef<HTMLInputElement>(null);
  const lastOf = (id: number) => last.find((run) => run.botId === id);
  const isChanged = (id: number) => Boolean(bots.find((b) => b.botId === id)?.documentsChanged);

  /** 봇을 고르면 그 봇에 맞는 질문을 골라 둬요 */
  const sourceFor = (id: number): Source =>
    canMakeQuestions && (isChanged(id) || used.length === 0) ? "make" : "own";
  const examFor = (id: number) => lastOf(id)?.questionSetId ?? used[0]?.questionSetId ?? null;

  const first = bots.some((bot) => bot.botId === askedBot) ? askedBot : last[0]?.botId;
  const [botId, setBotId] = useState(first ?? bots[0]?.botId ?? null);
  const [source, setSource] = useState<Source>(askedExam ? "own" : sourceFor(botId));
  const [added, setAdded] = useState<Exam[]>([]);
  const exams = [...added, ...used];
  const [examId, setExamId] = useState(
    used.some((exam) => exam.questionSetId === askedExam) ? askedExam : examFor(botId),
  );
  const [preview, setPreview] = useState<{ examId: number; questions: Question[] | null }>();
  const [previewError, setPreviewError] = useState("");
  const [uploadMessage, setUploadMessage] = useState("");
  const [busy, setBusy] = useState<"upload" | "start" | null>(null);
  const [error, setError] = useState("");

  const list = useRef<HTMLDivElement>(null);
  const { find, has } = useFind("시험지 이름", exams.length, 8);
  const found = exams.filter((e) => has(e.name));

  const making = source === "make";
  const exam = exams.find((e) => e.questionSetId === examId);

  // 새 질문이 올 때까지 앞 시험지의 미리보기를 그대로 둬서 깜빡이지 않게 해요
  useEffect(() => {
    if (making || examId === null) return;
    let old = false;
    orSoon(getQuestions(examId)).then(
      (questions) => {
        if (old) return;
        setPreview({ examId, questions });
        setPreviewError("");
      },
      (e) => !old && setPreviewError(errorText(e)),
    );
    return () => {
      old = true;
    };
  }, [making, examId]);

  // 시험지가 많으면 고른 것이 목록 아래에 숨을 수 있어서, 보이는 데까지 넘겨 둬요
  useEffect(() => {
    const row = list.current?.querySelector<HTMLElement>("label:has(:checked)");
    if (!row) return;
    const { offsetTop: top, offsetHeight: height } = row;
    const { scrollTop, clientHeight } = list.current;
    if (top < scrollTop || top + height > scrollTop + clientHeight)
      list.current.scrollTop = top - (clientHeight - height) / 2;
  }, [making, examId]);

  function pickBot(id: number) {
    setBotId(id);
    setSource(sourceFor(id));
    setExamId(examFor(id));
  }

  async function upload(picked: File | undefined) {
    if (!picked) return;
    setBusy("upload");
    setUploadMessage("");
    try {
      const set = await uploadQuestionSet(picked.name.replace(/\.[^.]+$/, ""), picked);
      setAdded((now) => [set, ...now.filter((e) => e.questionSetId !== set.questionSetId)]);
      setExamId(set.questionSetId);
      setUploadMessage("시험지를 추가했어요");
    } catch (e) {
      setUploadMessage(errorText(e));
    }
    file.current.value = ""; // 고친 같은 파일을 다시 골라도 되게
    setBusy(null);
  }

  async function start() {
    setBusy("start");
    setError("");
    try {
      if (making) {
        const { draftId } = await makeQuestions(botId);
        router.push(`/bots/${botId}/questions/${draftId}`);
        return;
      }
      const { runId } = await startRun(botId, examId);
      const before = lastOf(botId);
      // 지난번과 같은 시험지면, 끝난 뒤 지난 결과와 비교해요
      const base = before?.questionSetId === examId ? `?base=${before.judgeRunId}` : "";
      router.push(`/runs/${runId}${base}`);
    } catch (e) {
      setError(errorText(e));
      setBusy(null);
    }
  }

  const bot = bots.find((b) => b.botId === botId);
  const missing = botId === null ? "봇을 골라 주세요" : !making && !exam && "시험지를 골라 주세요";
  const summary = [
    bot && `${bot.name} ${bot.version}`,
    making ? "문서로 새로 만들기" : exam?.name,
    `질문 ${making ? 30 : exam?.total}개`,
  ]
    .filter(Boolean)
    .join(" · ");

  // 종이의 이름과 질문이 늘 같은 시험지 것이게, 이름도 미리보기에서 가져와요
  const paper = previewError
    ? exam
    : (exams.find((e) => e.questionSetId === preview?.examId) ?? exam);
  const rows = previewError ? undefined : preview?.questions?.slice(0, PREVIEW);

  // 봇 등록 창 안에 <form>이 있어서, 여기는 form으로 감싸지 않아요
  return (
    <div className={styles.page}>
      <div className={styles.pick}>
        <section aria-labelledby="c1">
          <div className={styles.title}>
            <h2 id="c1">봇</h2>
            <NewBot plain onAdded={(added) => pickBot(added.botId)} />
          </div>
          <select
            className={ui.input}
            aria-label="검사할 봇"
            value={botId ?? ""}
            onChange={(event) => pickBot(Number(event.target.value))}
          >
            {botId === null && <option value="">아직 봇이 없어요</option>}
            {bots.map((b) => (
              <option key={b.botId} value={b.botId}>
                {b.name} {b.version}
              </option>
            ))}
          </select>
        </section>

        <section aria-labelledby="c2">
          <div className={styles.title}>
            <h2 id="c2">시험지</h2>
            <Tip about="시험지">
              질문과 정답 모음이에요. 봇을 고친 뒤 같은 시험지로 검사하면 좋아졌는지 보여요.
            </Tip>
            {!making && (
              <button
                type="button"
                className={`${ui.go} ${styles.right}`}
                onClick={() => file.current.click()}
                disabled={busy !== null}
              >
                {busy === "upload" ? "올리는 중…" : "+ 시험지 추가"}
              </button>
            )}
            <input
              ref={file}
              type="file"
              accept=".jsonl"
              aria-label="시험지 파일"
              hidden
              onChange={(event) => upload(event.target.files[0])}
            />
          </div>
          <div role="radiogroup" aria-label="질문을 어디서 가져올까요" className={styles.tabs}>
            <label>
              <input
                type="radio"
                name="source"
                checked={!making}
                onChange={() => setSource("own")}
              />
              <span>있는 시험지로</span>
            </label>
            <label>
              <input
                type="radio"
                name="source"
                checked={making}
                onChange={() => setSource("make")}
                disabled={!canMakeQuestions}
              />
              <span>문서로 새로 만들기</span>
              {!canMakeQuestions && <small className={ui.soon}>준비 중</small>}
              {canMakeQuestions && isChanged(botId) && <small>추천</small>}
            </label>
          </div>
          {isChanged(botId) && <p className={ui.note}>지난 검사 뒤에 문서가 바뀌었어요.</p>}

          {!making && (
            <>
              {find}
              <div ref={list} className={styles.exams} role="radiogroup" aria-label="시험지 고르기">
                {found.map(({ questionSetId, name, total }) => (
                  <label key={questionSetId}>
                    <input
                      type="radio"
                      name="exam"
                      checked={questionSetId === examId}
                      onChange={() => setExamId(questionSetId)}
                    />
                    <span>
                      <mark>{name}</mark>
                    </span>
                    <small>
                      {lastOf(botId)?.questionSetId === questionSetId && "지난번에 씀 · "}질문{" "}
                      {total}개
                    </small>
                  </label>
                ))}
                {found.length === 0 && (
                  <p>
                    {exams.length > 0 ? "찾는 이름의 시험지가 없어요." : "아직 시험지가 없어요."}
                  </p>
                )}
              </div>
              <p role="status" className={ui.done}>
                {uploadMessage}
              </p>
            </>
          )}
        </section>
      </div>

      <section aria-label="질문 미리보기" className={styles.paper}>
        <div className={styles.name}>
          <h2>{making ? "새 시험지" : (paper?.name ?? "시험지")}</h2>
          {(making || paper) && <span>질문 {making ? 30 : paper.total}개</span>}
        </div>
        {making ? (
          <>
            <p>질문 30개를 만들고 12개를 먼저 보여 드려요. 이상하면 고칠 수 있어요.</p>
            <ol className={styles.blank} aria-hidden="true">
              <li />
              <li />
              <li />
            </ol>
          </>
        ) : rows ? (
          <ol>
            {rows.map((q) => {
              const gold = q.expectedAnswer || (q.type === "trap" ? "문서에 없음" : "정답 없음");
              return (
                <li key={q.questionId}>
                  <b title={q.text}>{q.text}</b>
                  <span title={gold}>정답: {gold}</span>
                </li>
              );
            })}
          </ol>
        ) : (
          <p>
            {previewError ||
              (preview?.questions === null
                ? "미리보기는 준비 중이에요."
                : examId === null
                  ? "시험지를 고르면 보여요."
                  : "불러오는 중이에요…")}
          </p>
        )}
        {!making && rows && used.some((e) => e.questionSetId === paper?.questionSetId) && (
          <PageLink href={`/exam?set=${paper.questionSetId}`} className={`${ui.go} ${styles.all}`}>
            전체 보기 →
          </PageLink>
        )}
      </section>

      <div className={styles.foot}>
        <p role="status">{error || missing || summary}</p>
        <button
          type="button"
          onClick={start}
          className={ui.btnDark}
          disabled={busy !== null || Boolean(missing)}
        >
          {busy === "start" ? "시작하는 중…" : making ? "질문 만들기 →" : "검사 시작 →"}
        </button>
      </div>
    </div>
  );
}
