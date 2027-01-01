"use client";
// 테스트 케이스 검토: 문서로 만든 질문을 평가 전에 훑어보고, 빼거나 고쳐요.
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  saveQuestionReview,
  startRun,
  type Bot,
  type DraftQuestion,
  type QuestionDraft,
  type ReviewEvent,
} from "@/lib/api";
import { errorText } from "@/lib/errorText";
import { useDesk } from "./Desk";
import Icon from "./Icon";
import Stage from "./Stage";
import { numberOf } from "./TurnCard";
import ui from "./parts.module.css";
import head from "./ResultView.module.css";
import card from "./TurnCard.module.css";
import styles from "./ReviewCases.module.css";

/** 고친 내용. 새로고침해도 남게 이 탭에 담아 둬요 */
type Edits = {
  out: string[];
  seen: string[];
  text: Record<string, { text: string; goldAnswer: string | null }>;
};
const NONE: Edits = { out: [], seen: [], text: {} };
const keyOf = (draftId: number) => `mk-cases-${draftId}`;

function history(questions: DraftQuestion[], { out, text }: Edits): ReviewEvent[] {
  const at = new Date().toISOString();
  return questions.flatMap((q): ReviewEvent[] => {
    const before = { text: q.text, goldAnswer: q.goldAnswer };
    const base = {
      at,
      questionId: q.questionId,
      before,
      documentAnswer: null,
      keptOwnAnswer: false,
    };
    if (out.includes(q.questionId)) return [{ ...base, action: "drop", after: null }];
    const now = text[q.questionId];
    if (!now || (now.text === q.text && now.goldAnswer === q.goldAnswer)) return [];
    return [{ ...base, action: "edit", after: { questionId: q.questionId, ...now } }];
  });
}

export default function ReviewCases({ bot, draft }: { bot: Bot | null; draft: QuestionDraft }) {
  const router = useRouter();
  const { say } = useDesk();
  const { questions, draftId, botId } = draft;
  const [edits, setEdits] = useState(NONE);
  const [openId, setOpenId] = useState<string | null>(questions[0]?.questionId ?? null);
  const [page, setPage] = useState<{ id: string; page: number } | null>(null);
  const [hidden, setHidden] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    try {
      const kept = JSON.parse(sessionStorage.getItem(keyOf(draftId)));
      if (kept) setEdits(kept);
    } catch {
      // 저장이 막힌 브라우저에서도 이 화면에서는 계속 쓸 수 있어요
    }
  }, [draftId]);

  function change(next: Partial<Edits>) {
    const all = { ...edits, ...next };
    setEdits(all);
    try {
      sessionStorage.setItem(keyOf(draftId), JSON.stringify(all));
    } catch {
      // 위와 같아요
    }
  }

  const contentOf = (q: DraftQuestion) =>
    edits.text[q.questionId] ?? { text: q.text, goldAnswer: q.goldAnswer };
  const kept = questions.filter((q) => !edits.out.includes(q.questionId));
  const blank = kept.find((q) => !contentOf(q).text.trim());
  const open = questions.find((q) => q.questionId === openId);
  const places = (open?.quotes ?? []).map(({ source, page: at, text }) => ({
    documentId: draft.document?.documentId ?? 0,
    filename: source,
    page: at,
    quote: text,
  }));

  async function run() {
    if (blank) {
      setOpenId(blank.questionId);
      say("질문이 비어 있어요");
      return;
    }
    setBusy(true);
    try {
      const set = await saveQuestionReview(draftId, {
        questions: kept.map((q) => ({ ...q, ...contentOf(q) })),
        checkedIds: kept.map((q) => q.questionId).filter((id) => edits.seen.includes(id)),
        history: history(questions, edits),
      });
      const started = await startRun(botId, set.questionSetId);
      router.push(`/runs/${started.runId}`);
      router.refresh();
    } catch (error) {
      say(errorText(error));
      setBusy(false);
    }
  }

  return (
    <Stage
      source={{
        label: open ? numberOf(questions.indexOf(open)) : null,
        documentId: draft.document?.documentId ?? null,
        filename: places[0]?.filename ?? draft.document?.filename ?? null,
        pageCount: draft.document?.pageCount,
        page: (page && page.id === openId ? page.page : places[0]?.page) ?? null,
        places,
        empty: open
          ? "문서에 없는 내용을 묻는 질문이라 보여 줄 원문이 없어요."
          : "테스트 케이스를 펴면 정답이 적힌 곳을 보여 줘요.",
        onPage: (to) => openId && setPage({ id: openId, page: to }),
      }}
      hidden={hidden}
      onHidden={setHidden}
      status={`테스트 케이스 검토 · ${kept.length} / ${questions.length}`}
      about={bot ? `${bot.name} ${bot.version}` : undefined}
    >
      <header className={`${head.head} ${styles.head}`}>
        <div>
          <div className={head.title}>
            <h1>
              {bot ? `${bot.name} ${bot.version} ` : "새 평가 "}
              {bot?.endpoint && <span>{bot.endpoint.replace(/^https?:\/\//, "")}</span>}
            </h1>
          </div>
          <p className={styles.count}>
            테스트 케이스 검토 <b>{kept.length}</b> <small>/ {questions.length}개 고름</small>
          </p>
        </div>
        <button type="button" className={ui.go} disabled={busy || kept.length === 0} onClick={run}>
          {busy ? "시작하는 중…" : "평가 실행"}
        </button>
      </header>
      <div className={`${head.scroll} ${styles.list}`}>
        {questions.map((q, i) => {
          const id = q.questionId;
          const isOpen = id === openId;
          const inside = !edits.out.includes(id);
          const now = contentOf(q);
          const pages = [...new Set(q.quotes.map((quote) => quote.page))];
          const edit = (part: Partial<typeof now>) =>
            change({ text: { ...edits.text, [id]: { ...now, ...part } } });
          return (
            <article key={id} className={card.card} data-open={isOpen} data-out={!inside}>
              <div className={styles.top}>
                <button
                  type="button"
                  role="checkbox"
                  aria-checked={inside}
                  aria-label={`${numberOf(i)} 평가에 넣기`}
                  className={styles.check}
                  onClick={() =>
                    change({ out: inside ? [...edits.out, id] : edits.out.filter((o) => o !== id) })
                  }
                >
                  <span>{inside && <Icon name="check" size={14} />}</span>
                </button>
                <button
                  type="button"
                  className={card.top}
                  aria-expanded={isOpen}
                  aria-label={isOpen ? `${numberOf(i)} 접기` : undefined}
                  onClick={() => {
                    setOpenId(isOpen ? null : id);
                    if (!edits.seen.includes(id)) change({ seen: [...edits.seen, id] });
                  }}
                >
                  <span className={card.number}>{numberOf(i)}</span>
                  <span className={card.what}>
                    {/* 펼치면 바로 아래 칸에 질문이 있어서 또 적지 않아요 */}
                    <b>{!isOpen && (now.text || "(빈 질문)")}</b>
                  </span>
                  {!isOpen && (
                    <span className={styles.pages}>{pages.map((p) => `${p}쪽`).join(", ")}</span>
                  )}
                  <Icon name="open" size={13} />
                </button>
              </div>
              {isOpen && (
                <div className={styles.body}>
                  <label htmlFor={`q-${id}`}>질문</label>
                  <textarea
                    id={`q-${id}`}
                    rows={1}
                    value={now.text}
                    onChange={(event) => edit({ text: event.target.value })}
                  />
                  <label htmlFor={`a-${id}`}>정답</label>
                  <textarea
                    id={`a-${id}`}
                    rows={1}
                    value={now.goldAnswer ?? ""}
                    placeholder="문서에 없는 내용이라 모른다고 해야 맞아요"
                    onChange={(event) => edit({ goldAnswer: event.target.value || null })}
                  />
                  {pages.length > 0 && (
                    <>
                      <span>근거</span>
                      <div>
                        {pages.map((p) => (
                          <button
                            key={p}
                            type="button"
                            className={card.page}
                            onClick={() => {
                              setPage({ id, page: p });
                              setHidden(false);
                            }}
                          >
                            {p}쪽
                          </button>
                        ))}
                      </div>
                    </>
                  )}
                </div>
              )}
            </article>
          );
        })}
      </div>
    </Stage>
  );
}
