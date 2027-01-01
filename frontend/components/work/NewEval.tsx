"use client";
// 새 평가: 문서(PDF)나 테스트 케이스 파일을 놓고, 봇을 고르고, 시작해요.
import { useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  canMakeQuestions,
  getDocuments,
  makeQuestions,
  startRun,
  uploadDocument,
  uploadQuestionSet,
  type Bot,
  type DocumentRow,
} from "@/lib/api";
import { useExams } from "@/lib/addedExams";
import { errorText } from "@/lib/errorText";
import type { Exam } from "@/lib/runs";
import { isSheet, toQuestionFile } from "@/lib/sheet";
import { useDesk } from "./Desk";
import Drop from "./Drop";
import Icon from "./Icon";
import Stage from "./Stage";
import ui from "./parts.module.css";
import styles from "./NewEval.module.css";

/** 고쳐서 다시 올린 파일은 이름이 겹쳐요. 막지 않고 "이름 (2)"처럼 뒤에 번호를 붙여요 */
async function uploadSheet(file: File) {
  const name = file.name.replace(/\.\w+$/, "");
  const questions = await toQuestionFile(file);
  for (let n = 1; ; n++) {
    try {
      return await uploadQuestionSet(n === 1 ? name : `${name} (${n})`, questions);
    } catch (error) {
      if (error?.code !== "question_set_name_taken" || n === 30) throw error;
    }
  }
}

/** 고른 문서. url은 방금 이 브라우저에서 고른 PDF에만 있어요 */
type Pick = DocumentRow & { url?: string };

const READING = ["queued", "running"];

function Papers() {
  return (
    <svg
      aria-hidden="true"
      className={styles.papers}
      width="112"
      height="70"
      viewBox="0 0 112 70"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinejoin="round"
      strokeLinecap="round"
    >
      <g opacity=".75">
        <path d="M7 9.500 38 7l9 8 3.500 43L12 61zM13 24l22-1.700M14 32l22-1.700M14.700 40l22-1.700" />
        <path d="M105 9.500 74 7l-9 8-3.500 43L100 61zM99 24l-22-1.700M98 32l-22-1.700M97.300 40l-22-1.700" />
      </g>
      <path className={styles.sheet} d="M35 3h32l10 10v54H35z" />
      <path d="M67 3v10h10" />
      <path d="M43 21h19M43 42h26M43 50h22M43 58h26" opacity=".85" />
      <path className={styles.mark} pathLength="1" d="M43 32h26" />
      <path className={`${styles.mark} ${styles.second}`} pathLength="1" d="M43 50h22" />
    </svg>
  );
}

export default function NewEval({
  bots,
  documents,
  used,
  askedExam,
}: {
  bots: Bot[];
  /** 전에 넣은 PDF. 못 가져왔으면 [] */
  documents: DocumentRow[];
  used: Exam[];
  askedExam: number;
}) {
  const router = useRouter();
  const { openAddBot, openSettings } = useDesk();
  const { exams, add } = useExams(used);
  const input = useRef<HTMLInputElement>(null);
  const [newBots, setNewBots] = useState<Bot[]>([]); // 이 화면에서 추가한 봇
  const [fresh, setFresh] = useState<Pick[]>([]); // 이 화면에서 올린 PDF. 뺐다가 다시 고를 수 있게
  const [docs, setDocs] = useState<Pick[]>([]);
  const [examId, setExamId] = useState(askedExam || null);
  const [showing, setShowing] = useState<{ id: number; page: number } | null>(null);
  const [hidden, setHidden] = useState(false);
  const [over, setOver] = useState(false); // 파일을 끌고 위에 와 있는지
  const [tried, setTried] = useState(false); // 빠진 것이 있는데 눌렀는지
  const [busy, setBusy] = useState<"file" | "start" | null>(null);
  const [failed, setFailed] = useState<string | null>(null);

  // 고른 봇은 주소(?bot=)에 둬요. 왼쪽에서 봇의 + 를 눌러도 넣어 둔 파일은 그대로고 봇만 바뀌어요
  const botId = Number(useSearchParams().get("bot")) || null;
  const pickBot = (id: number) => window.history.replaceState(null, "", `/check?bot=${id}`);
  const [from, setFrom] = useState(askedExam);
  if (from !== askedExam) {
    setFrom(askedExam);
    if (askedExam) setExamId(askedExam);
  }

  const known = [...newBots.filter((a) => !bots.some((b) => b.botId === a.botId)), ...bots];
  // 전에 넣은 PDF와 방금 올린 PDF
  const papers = [
    ...fresh.filter((a) => !documents.some((d) => d.documentId === a.documentId)),
    ...documents,
  ];
  const bot = known.find((b) => b.botId === botId);
  const exam = exams.find((e) => e.questionSetId === examId);
  const reading = docs.some((doc) => READING.includes(doc.status));
  const noFile = docs.length === 0 && !exam;
  const missing = [noFile && "문서", !bot && "봇"].filter(Boolean);

  // 서버가 PDF 글자를 다 읽을 때까지 2초마다 물어봐요
  useEffect(() => {
    if (!reading) return;
    const leave = new AbortController();
    const timer = setInterval(async () => {
      const now = await getDocuments(leave.signal).catch(() => []);
      if (leave.signal.aborted) return;
      const update = (old: Pick[]) =>
        old.map((doc) => ({ ...doc, ...now.find((d) => d.documentId === doc.documentId) }));
      setDocs(update);
      setFresh(update);
    }, 2000);
    return () => {
      clearInterval(timer);
      leave.abort();
    };
  }, [reading]);

  function put(doc: Pick) {
    setDocs((old) => [...old.filter((d) => d.documentId !== doc.documentId), doc]);
    setShowing({ id: doc.documentId, page: 1 });
    setHidden(false);
  }

  // 화면을 떠날 때, 골라 둔 PDF가 쓰던 메모리를 돌려줘요
  const urls = useRef<string[]>([]);
  useEffect(() => {
    const made = urls.current;
    return () => made.forEach((url) => URL.revokeObjectURL(url));
  }, []);

  async function take(files: Iterable<File>) {
    if (busy) return; // 시작하는 중에 놓은 파일을 받으면 단추가 다시 켜져서 두 번 시작돼요
    setBusy("file");
    setFailed(null);
    const wrong: string[] = [];
    // 하나가 안 들어가도 나머지는 넣어요
    for (const file of files) {
      try {
        if (isSheet(file)) {
          const set = await uploadSheet(file);
          add(set);
          setExamId(set.questionSetId);
        } else if (/\.pdf$/i.test(file.name)) {
          const doc = await uploadDocument(file);
          const url = URL.createObjectURL(new Blob([file], { type: "application/pdf" }));
          urls.current.push(url);
          setFresh((old) => [{ ...doc, url }, ...old]);
          put({ ...doc, url });
        } else wrong.push("PDF, 엑셀(.xlsx), CSV 파일만 넣을 수 있어요.");
      } catch (error) {
        wrong.push(`${file.name}: ${errorText(error)}`);
      }
    }
    if (wrong.length) setFailed([...new Set(wrong)].join(" "));
    setBusy(null);
  }

  // 파일은 화면 어디에 놓아도 받아요. 끄는 동안 dragover가 계속 와서, 끊기면 나간 거예요
  const drop = useRef(take);
  useEffect(() => {
    drop.current = take;
  });
  useEffect(() => {
    let out: ReturnType<typeof setTimeout>;
    const onOver = (event: DragEvent) => {
      if (!event.dataTransfer?.types.includes("Files")) return;
      event.preventDefault();
      event.dataTransfer.dropEffect = "copy";
      setOver(true);
      clearTimeout(out);
      out = setTimeout(() => setOver(false), 200);
    };
    const onDrop = (event: DragEvent) => {
      if (!event.dataTransfer?.types.includes("Files")) return;
      event.preventDefault();
      setOver(false);
      drop.current([...event.dataTransfer.files]);
    };
    window.addEventListener("dragover", onOver);
    window.addEventListener("drop", onDrop);
    return () => {
      clearTimeout(out);
      window.removeEventListener("dragover", onOver);
      window.removeEventListener("drop", onDrop);
    };
  }, []);

  // 오른쪽 PDF 보기가 파일을 먼저 가로채지 않게 해요 (SourcePane.module.css)
  useEffect(() => {
    document.body.toggleAttribute("data-dropping", over);
    return () => document.body.removeAttribute("data-dropping");
  }, [over]);

  async function start() {
    setTried(true);
    if (missing.length) return;
    setBusy("start");
    setFailed(null);
    try {
      if (!exam && canMakeQuestions) {
        const { draftId } = await makeQuestions(bot.botId);
        router.push(`/bots/${bot.botId}/questions/${draftId}`);
        return; // 화면이 바뀔 때까지 단추를 막아 둬요
      }
      const ids = docs.map((doc) => doc.documentId);
      const run = await startRun(bot.botId, exam?.questionSetId ?? null, ids);
      router.push(`/runs/${run.runId}`);
      router.refresh(); // 왼쪽 평가 기록에도 나오게
    } catch (error) {
      setFailed(errorText(error));
      setBusy(null);
    }
  }

  const shown = docs.find((doc) => doc.documentId === showing?.id) ?? docs.at(-1);

  return (
    <Stage
      source={
        shown
          ? {
              label: null,
              documentId: shown.documentId,
              filename: shown.filename,
              pageCount: shown.pages,
              page: shown.documentId === showing?.id ? showing.page : 1,
              places: [],
              empty: "",
              url: shown.url,
              onPage: (page) => setShowing({ id: shown.documentId, page }),
            }
          : null
      }
      hidden={hidden}
      onHidden={setHidden}
      status={busy === "start" ? "시작하는 중" : "새 평가"}
      about={bot && `${bot.name} ${bot.version}`}
    >
      <div className={styles.page}>
        <div className={styles.middle}>
          <h1>어떤 챗봇을 평가할까요?</h1>
          <div>
            <div className={styles.drop} data-over={over} data-miss={tried && noFile}>
              {noFile ? (
                <Papers />
              ) : (
                <ul className={styles.files}>
                  {exam && (
                    <li>
                      <Icon name="list" size={20} />
                      <span>
                        <b>{exam.name}</b>
                        <small>테스트 케이스 {exam.total}개</small>
                      </span>
                      <button
                        type="button"
                        className={ui.icon}
                        aria-label={`${exam.name} 빼기`}
                        title="빼기"
                        onClick={() => setExamId(null)}
                      >
                        <Icon name="close" size={13} />
                      </button>
                    </li>
                  )}
                  {docs.map((doc) => (
                    <li key={doc.documentId}>
                      <Icon name="file" size={20} />
                      <button
                        type="button"
                        className={styles.name}
                        title="원문 보기"
                        onClick={() => {
                          setShowing({ id: doc.documentId, page: 1 });
                          setHidden(false);
                        }}
                      >
                        <b>{doc.filename}</b>
                        <small>
                          {READING.includes(doc.status)
                            ? "읽는 중"
                            : doc.status === "failed"
                              ? "글자를 읽지 못했어요"
                              : doc.pages && `${doc.pages}쪽`}
                        </small>
                      </button>
                      <button
                        type="button"
                        className={ui.icon}
                        aria-label={`${doc.filename} 빼기`}
                        title="빼기"
                        onClick={() => setDocs(docs.filter((d) => d !== doc))}
                      >
                        <Icon name="close" size={13} />
                      </button>
                    </li>
                  ))}
                </ul>
              )}
              <div className={styles.pick}>
                <button
                  type="button"
                  disabled={busy !== null}
                  onClick={() => input.current.click()}
                >
                  <Icon name="file" size={18} />
                  {busy === "file" ? "넣는 중…" : noFile ? "PDF 고르기" : "더 넣기"}
                </button>
                <Drop
                  label="전에 넣은 파일"
                  className={styles.more}
                  button={<Icon name="down" size={14} />}
                  disabled={busy !== null}
                >
                  {(close) => (
                    <>
                      <small>PDF</small>
                      {papers.map((doc) => (
                        <button
                          key={doc.documentId}
                          type="button"
                          aria-pressed={docs.some((d) => d.documentId === doc.documentId)}
                          onClick={() => {
                            put(doc);
                            close();
                          }}
                        >
                          <span>{doc.filename}</span>
                          <span>
                            {doc.pages
                              ? `${doc.pages}쪽`
                              : READING.includes(doc.status)
                                ? "읽는 중"
                                : "글자 없음"}
                          </span>
                        </button>
                      ))}
                      {papers.length === 0 && <p>아직 넣은 PDF가 없어요.</p>}
                      <hr />
                      <small>테스트 케이스</small>
                      {exams.map((e) => (
                        <button
                          key={e.questionSetId}
                          type="button"
                          aria-pressed={e.questionSetId === examId}
                          onClick={() => {
                            setExamId(e.questionSetId);
                            close();
                          }}
                        >
                          <span>{e.name}</span>
                          <span>{e.total}개</span>
                        </button>
                      ))}
                      {exams.length === 0 && <p>아직 쓴 테스트 케이스가 없어요.</p>}
                    </>
                  )}
                </Drop>
                <input
                  ref={input}
                  type="file"
                  name="files"
                  hidden
                  multiple
                  accept=".pdf,.xlsx,.csv,.jsonl"
                  aria-label="PDF 또는 테스트 케이스 파일"
                  onChange={(event) => {
                    take([...event.target.files]);
                    event.target.value = ""; // 같은 파일을 다시 골라도 읽게
                  }}
                />
              </div>
              {noFile && <p>또는 여기에 놓으세요. 테스트 케이스 파일(엑셀 · CSV)도 돼요</p>}
            </div>

            <div className={styles.row}>
              {known.length === 0 ? (
                <button
                  type="button"
                  className={styles.bot}
                  data-miss={tried}
                  onClick={() => openAddBot(added)}
                >
                  <Icon name="bot" />
                  <span>봇 추가</span>
                </button>
              ) : (
                <Drop
                  label="봇"
                  value={bot ? `${bot.name} ${bot.version}` : "고르기"}
                  className={`${styles.bot} ${tried && !bot ? styles.miss : ""}`}
                  button={
                    <>
                      <Icon name="bot" />
                      <span>{bot ? `${bot.name} ${bot.version}` : "봇 고르기"}</span>
                      <Icon name="down" size={12} />
                    </>
                  }
                >
                  {(close) => (
                    <>
                      {known.map((b) => (
                        <button
                          key={b.botId}
                          type="button"
                          aria-pressed={b.botId === botId}
                          onClick={() => {
                            pickBot(b.botId);
                            close();
                          }}
                        >
                          <span>{b.name}</span>
                          <span>{b.version}</span>
                        </button>
                      ))}
                      <hr />
                      <button
                        type="button"
                        onClick={() => {
                          close();
                          openAddBot(added);
                        }}
                      >
                        <Icon name="add" size={15} />
                        <span>봇 추가</span>
                      </button>
                    </>
                  )}
                </Drop>
              )}
              <button
                type="button"
                className={ui.go}
                disabled={busy !== null || reading}
                onClick={start}
              >
                {busy === "start"
                  ? "시작하는 중…"
                  : reading
                    ? "문서 읽는 중…"
                    : exam || !canMakeQuestions
                      ? "평가 실행"
                      : "테스트 케이스 생성"}
              </button>
            </div>
          </div>
          <p role="alert" className={styles.bad}>
            {failed ??
              (tried &&
                missing.length > 0 &&
                `${missing.join("와 ")}${missing.at(-1) === "봇" ? "이" : "가"} 필요해요.`)}
          </p>
          {exam && docs.length > 0 && (
            <p className={styles.note}>
              테스트 케이스 파일로 평가해요. PDF는 결과에서 원문 이름을 맞춰 볼 때만 써요.
            </p>
          )}
          <p className={styles.note}>
            채점할 때 문서 내용이 OpenAI API로 전송돼요. 개인정보가 포함된 문서는 올리지 마세요.
          </p>
          <button type="button" className={styles.mcp} onClick={() => openSettings("MCP 연결")}>
            MCP 클라이언트 연결 확인
          </button>
        </div>
      </div>
    </Stage>
  );

  function added(next: Bot) {
    setNewBots((old) => [...old.filter((b) => b.botId !== next.botId), next]);
    pickBot(next.botId);
  }
}
