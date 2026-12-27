"use client";
// 새 검사: 봇 → 시험지 → 질문 미리보기 → 검사 시작. marker ui의 새 검사와 같은 순서예요.
// 위에서 둘을 고르면 아래 종이에 그 시험지가 보이고, 맨 아래 줄에서 시작해요.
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
import NewBot from "./NewBot";
import Picker from "./Picker";
import { PageLink } from "./PageSwap";
import Tip from "./Tip";
import ui from "./ui.module.css";
import styles from "./NewCheck.module.css";

/** 그 봇으로 마지막에 끝낸 검사 */
type Last = { botId: number; questionSetId: number; judgeRunId: number };
type Source = "own" | "make";
type Props = { bots: Bot[]; exams: Exam[]; last: Last[]; askedBot?: number; askedExam?: number };

const PREVIEW = 5;
const MAKE = "make"; // 시험지 목록 맨 위의 "문서로 새로 만들기"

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
      <div className={styles.picks}>
        <section aria-labelledby="c1">
          <div className={styles.title}>
            <h2 id="c1">봇</h2>
            <NewBot plain onAdded={(added) => pickBot(added.botId)} />
          </div>
          <Picker
            what="봇"
            options={bots.map((b) => ({ id: b.botId, name: `${b.name} ${b.version}` }))}
            value={botId}
            empty="아직 봇이 없어요"
            onPick={(id) => pickBot(Number(id))}
          />
        </section>

        <section aria-labelledby="c2">
          <div className={styles.title}>
            <h2 id="c2">시험지</h2>
            <Tip about="시험지">
              질문과 정답 모음이에요. 봇을 고친 뒤 같은 시험지로 검사하면 좋아졌는지 보여요.
            </Tip>
            <p role="status" className={ui.done}>
              {uploadMessage}
            </p>
            <button
              type="button"
              className={ui.go}
              onClick={() => file.current.click()}
              disabled={busy !== null}
            >
              {busy === "upload" ? "올리는 중…" : "+ 시험지 추가"}
            </button>
            <input
              ref={file}
              type="file"
              accept=".jsonl"
              aria-label="시험지 파일"
              hidden
              onChange={(event) => upload(event.target.files[0])}
            />
          </div>
          <Picker
            what="시험지"
            options={[
              {
                id: MAKE,
                name: "문서로 새로 만들기",
                note: !canMakeQuestions ? "준비 중" : isChanged(botId) ? "추천" : undefined,
                disabled: !canMakeQuestions,
              },
              ...exams.map((e) => ({
                id: e.questionSetId,
                name: e.name,
                note: `${lastOf(botId)?.questionSetId === e.questionSetId ? "지난번에 씀 · " : ""}질문 ${e.total}개`,
              })),
            ]}
            value={making ? MAKE : examId}
            onPick={(id) => {
              setSource(id === MAKE ? "make" : "own");
              if (id !== MAKE) setExamId(Number(id));
            }}
          />
        </section>
      </div>

      <section aria-label="질문 미리보기" className={styles.paper}>
        <div className={styles.name}>
          <h2>{making ? "새 시험지" : (paper?.name ?? "시험지")}</h2>
          {(making || paper) && <span>질문 {making ? 30 : paper.total}개</span>}
        </div>
        {making ? (
          <>
            {isChanged(botId) && <p>지난 검사 뒤에 문서가 바뀌어서 새 질문을 추천해요.</p>}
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
              const gold =
                q.expectedAnswer || (q.type === "trap" ? "문서에 없음" : "정답이 비어 있어요");
              return (
                <li key={q.questionId}>
                  <b title={q.text}>{q.text}</b>
                  <span title={gold}>{gold}</span>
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
