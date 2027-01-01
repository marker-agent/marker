"use client";
// 오른쪽 원문. PDF 쪽 그림 위에 근거 문장을 칠해요. 쪽 그림이 없으면 근거 문장만 종이 모양에 보여 줘요.
import { useEffect, useRef, useState } from "react";
import {
  getDocumentPages,
  type DocumentPage,
  type EvidenceQuote,
  type ReportTurn,
} from "@/lib/api";
import Icon, { type IconName } from "./Icon";
import Pen from "./Pen";
import ui from "./parts.module.css";
import styles from "./SourcePane.module.css";

/** 정답이 적힌 곳 전부. 예전 기록은 evidence 하나뿐이에요 */
export function placesOf(turn: ReportTurn): EvidenceQuote[] {
  if (turn.evidenceList?.length) return turn.evidenceList;
  if (!turn.evidence) return [];
  const { documentId, filename, page, text } = turn.evidence;
  return [{ documentId, filename, page, quote: text }];
}

const plain = (name: string) =>
  name
    .normalize("NFC")
    .replace(/\.pdf$/i, "")
    .replace(/[\s_]/g, "")
    .toLowerCase();

/** 같은 문서인지. 봇은 확장자나 띄어쓰기를 다르게 적기도 해요 */
export const sameFile = (a: string | null, b: string | null) => !!a && !!b && plain(a) === plain(b);

/** 근거가 적힌 쪽. 쪽 번호가 같아도 문서가 다르면 따로예요 */
export type Spot = { filename: string; page: number; name: string };
export function spotsOf(places: EvidenceQuote[]): Spot[] {
  const many = new Set(places.map((p) => plain(p.filename))).size > 1;
  return places
    .filter(
      (p, i) =>
        places.findIndex((q) => q.page === p.page && sameFile(q.filename, p.filename)) === i,
    )
    .map(({ filename, page }) => ({
      filename,
      page,
      name: many ? `${filename.replace(/\.pdf$/i, "")} ${page}쪽` : `${page}쪽`,
    }));
}

export type Source = {
  /** 지금 보는 테스트 케이스 번호 (#01) */
  label: string | null;
  documentId: number | null;
  filename: string | null;
  pageCount?: number | null;
  page: number | null;
  places: EvidenceQuote[];
  /** 보여 줄 쪽이 없을 때의 말 */
  empty: string;
  /** 방금 고른 PDF. 브라우저의 PDF 보기로 바로 보여 줘요 */
  url?: string;
  /** filename은 지금과 다른 문서로 갈 때만 */
  onPage: (page: number, filename?: string) => void;
};

const ZOOMS = [0.6, 0.8, 1, 1.25, 1.5, 2, 3];
const BASE = 2;
// 글만 보여 줄 때 위아래에 그리는 빈 줄의 너비(%)
const BLANKS = [
  [34, 100, 96, 58],
  [40, 100, 98, 94, 100, 72],
  [28, 100, 97, 100, 45],
];

/** 쪽 그림. 문서마다 한 번만 받아요. 받는 중이면 undefined, 없으면 null */
const got = new Map<number, DocumentPage[] | null>();
function usePages(documentId: number | null): DocumentPage[] | null | undefined {
  const [, redraw] = useState(0);
  useEffect(() => {
    if (documentId === null || got.has(documentId)) return;
    getDocumentPages(documentId).then(
      (pages) => {
        got.set(documentId, pages);
        redraw((n) => n + 1);
      },
      () => {
        got.set(documentId, null); // 못 받으면 근거 문장만 보여 줘요
        redraw((n) => n + 1);
      },
    );
  }, [documentId]);
  return documentId === null ? null : got.get(documentId);
}

const bare = (text: string) => text.replace(/\s/g, "").toLowerCase();

type Box = { left: number; top: number; right: number; bottom: number };

/** 그 말이 있는 자리를 줄마다 상자 하나로. 띄어쓰기와 줄바꿈은 무시하고 찾아요 */
function boxesOf({ words }: DocumentPage, text: string): Box[] {
  // 글자마다 몇 번째 낱말의 몇 번째 글자인지. 낱말 안에서는 글자 너비가 같다고 보고 나눠요
  const chars = words.flatMap((word, i) => {
    const letters = [...bare(word[4])];
    return letters.map((_, n) => ({
      word: i,
      from: n / letters.length,
      to: (n + 1) / letters.length,
    }));
  });
  const whole = words.map((word) => bare(word[4])).join("");
  const part = bare(text);
  const at = part ? whole.indexOf(part) : -1;
  if (at < 0) return [];
  const [first, end] = [chars[at], chars[at + part.length - 1]];
  const boxes: Box[] = [];
  for (let i = first.word; i <= end.word; i++) {
    const [x0, top, x1, bottom] = words[i];
    const left = i === first.word ? x0 + (x1 - x0) * first.from : x0;
    const right = i === end.word ? x0 + (x1 - x0) * end.to : x1;
    const line = boxes.at(-1);
    if (line && Math.abs(line.top - top) < 0.5) line.right = right;
    else boxes.push({ left, top, right, bottom });
  }
  return boxes;
}

function Blank({ widths }: { widths: number[] }) {
  return (
    <div aria-hidden="true" className={styles.blank}>
      {widths.map((width, i) => (
        <span key={i} style={{ width: `${width}%` }} />
      ))}
    </div>
  );
}

function Tool({
  icon,
  label,
  ...rest
}: { icon: IconName; label: string } & React.ComponentProps<"button">) {
  return (
    <button type="button" className={ui.icon} aria-label={label} title={label} {...rest}>
      <Icon name={icon} />
    </button>
  );
}

export default function SourcePane({
  source,
  share,
  onWide,
  onClose,
}: {
  source: Source;
  share: number;
  onWide: () => void;
  onClose: () => void;
}) {
  const { label, filename, page, places, url, onPage } = source;
  const sheets = usePages(source.documentId);
  const [zoom, setZoom] = useState(BASE);
  const [query, setQuery] = useState<string | null>(null); // null이면 찾기 칸이 닫혀 있어요
  const scroll = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; y: number; left: number; top: number; scale: number } | null>(
    null,
  );
  const last = source.pageCount ?? sheets?.length;
  const spots = spotsOf(places);
  const here = (p: { filename: string; page: number }) =>
    p.page === page && (!filename || sameFile(p.filename, filename));
  const quotes = places.filter((p) => here(p) && p.quote).map((p) => p.quote);
  const sheet = sheets?.find((s) => s.page === page);
  const word = bare(query ?? "");
  const found = word
    ? (sheets ?? []).filter((s) => bare(s.words.map((w) => w[4]).join("")).includes(word))
    : [];
  // 찾는 중에도 근거 문장은 그대로 칠해 둬요
  const marks = sheet
    ? [...quotes, ...(word ? [query] : [])].flatMap((text) => boxesOf(sheet, text))
    : [];

  // 원문 위에서 Ctrl+휠은 PDF만 커져요. 브라우저 확대를 막으려면 passive를 꺼야 해요
  useEffect(() => {
    const box = scroll.current;
    if (!box) return;
    const onWheel = (event: WheelEvent) => {
      if (!event.ctrlKey) return;
      event.preventDefault();
      const way = event.deltaY < 0 ? 1 : -1;
      setZoom((old) => Math.max(0, Math.min(ZOOMS.length - 1, old + way)));
    };
    box.addEventListener("wheel", onWheel, { passive: false });
    return () => box.removeEventListener("wheel", onWheel);
  }, [url]);

  /** 누른 채 끌면 쪽이 손을 따라와요. 터치는 원래 밀어서 움직여요 */
  function grab(event: React.PointerEvent<HTMLDivElement>) {
    const box = scroll.current;
    if (!box || event.button !== 0 || event.pointerType === "touch") return;
    // 화면을 줄이거나 키워 그린 만큼 마우스가 움직인 거리도 맞춰요
    const scale = box.getBoundingClientRect().width / box.offsetWidth;
    drag.current = {
      x: event.clientX,
      y: event.clientY,
      left: box.scrollLeft,
      top: box.scrollTop,
      scale,
    };
    event.currentTarget.setPointerCapture(event.pointerId);
  }

  function pull(event: React.PointerEvent) {
    const from = drag.current;
    if (!from) return;
    scroll.current?.scrollTo(
      from.left - (event.clientX - from.x) / from.scale,
      from.top - (event.clientY - from.y) / from.scale,
    );
  }

  useEffect(() => {
    scroll.current?.scrollTo({ top: 0 });
  }, [page, source.documentId]);

  /** 찾은 다음 쪽으로. 끝까지 가면 처음으로 돌아가요 */
  function next() {
    const to = found.find((s) => s.page > (page ?? 0)) ?? found[0];
    if (to) onPage(to.page);
  }

  return (
    <aside
      aria-label="PDF 원문"
      className={styles.pane}
      style={{ "--share": `${share}vw` } as React.CSSProperties}
    >
      <div className={styles.top}>
        <h2 className={ui.hide}>원문</h2>
        <div className={styles.tabs}>
          {filename && (
            <span className={styles.tab} title={filename}>
              <span>{filename.replace(/\.pdf$/i, "")}</span>
              <button type="button" aria-label="원문 닫기" title="원문 닫기" onClick={onClose}>
                <Icon name="close" size={12} />
              </button>
            </span>
          )}
        </div>
        {!url && (
          <>
            <Tool
              icon="before"
              label="앞 쪽"
              disabled={!last || !page || page <= 1}
              onClick={() => onPage(page - 1)}
            />
            <span className={styles.count}>
              {page ?? "–"} / {last ?? "–"}
            </span>
            <Tool
              icon="next"
              label="다음 쪽"
              disabled={!last || !page || page >= last}
              onClick={() => onPage(page + 1)}
            />
            <i className={styles.bar} />
            <Tool
              icon="find"
              label="문서에서 찾기"
              disabled={!sheets}
              aria-expanded={query !== null}
              onClick={() => setQuery(query === null ? "" : null)}
            />
            <Tool
              icon="smaller"
              label="축소 (Ctrl+휠)"
              disabled={zoom === 0}
              onClick={() => setZoom(zoom - 1)}
            />
            <Tool
              icon="bigger"
              label="확대 (Ctrl+휠)"
              disabled={zoom === ZOOMS.length - 1}
              onClick={() => setZoom(zoom + 1)}
            />
            <i className={styles.bar} />
          </>
        )}
        <Tool icon="wide" label={share < 65 ? "크게 보기" : "원래 크기로"} onClick={onWide} />
      </div>

      {query !== null && (
        <form
          className={styles.find}
          onSubmit={(event) => {
            event.preventDefault();
            next();
          }}
        >
          <input
            className={ui.field}
            type="search"
            name="find"
            aria-label="문서에서 찾기"
            placeholder="찾을 말을 적고 Enter"
            value={query}
            autoFocus
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => event.key === "Escape" && setQuery(null)}
          />
          <span role="status">
            {word && (found.length ? `${found.length}개 쪽에 있어요` : "없어요")}
          </span>
          <button type="submit" className={ui.line} disabled={found.length === 0}>
            다음
          </button>
        </form>
      )}

      {/* 굴리는 칸 밖에 둬서, 확대하거나 끌어도 늘 위에 있어요 */}
      {!url && spots.length > 0 && (
        <div role="group" aria-label="근거 쪽" className={styles.pages}>
          <span>{label} 근거</span>
          {spots.map((spot) => (
            <button
              key={spot.filename + spot.page}
              type="button"
              aria-pressed={here(spot)}
              onClick={() => onPage(spot.page, spot.filename)}
            >
              {spot.name}
            </button>
          ))}
        </div>
      )}

      {url ? (
        <iframe
          className={styles.viewer}
          src={`${url}#navpanes=0`}
          title={filename ?? "고른 PDF"}
        />
      ) : (
        <div className={styles.scroll} ref={scroll}>
          {page === null ? (
            <p className={styles.none}>{source.empty}</p>
          ) : (
            <div
              className={styles.frame}
              style={{ "--zoom": ZOOMS[zoom] } as React.CSSProperties}
              aria-live="polite"
              onDragStart={(event) => event.preventDefault()}
              onPointerDown={grab}
              onPointerMove={pull}
              onLostPointerCapture={() => (drag.current = null)}
            >
              {sheet ? (
                <div className={styles.sheet}>
                  {/* 쪽 그림은 이미 알맞은 크기라 next/image로 다시 줄이지 않아요 */}
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={sheet.image}
                    width={1241}
                    height={1754}
                    alt={`${filename} ${page}쪽. ${quotes.join(" ")}`}
                  />
                  {marks.map(({ left, top, right, bottom }) => (
                    <mark
                      key={`${left}-${top}`}
                      style={{
                        left: `${left - 0.3}%`,
                        top: `${top}%`,
                        width: `${right - left + 0.6}%`,
                        height: `${bottom - top}%`,
                      }}
                    />
                  ))}
                </div>
              ) : (
                <div className={styles.paper}>
                  <div className={styles.name}>
                    <span>{filename}</span>
                    <span>{last ? `${page} / ${last}` : `${page}쪽`}</span>
                  </div>
                  <Blank widths={BLANKS[0]} />
                  {sheets === undefined ? null : quotes.length > 0 ? (
                    <div className={styles.text}>
                      {quotes.map((quote) => (
                        <p key={quote}>
                          <Pen text={quote} marks={[{ start: 0, end: quote.length }]} color="hit" />
                        </p>
                      ))}
                    </div>
                  ) : (
                    <p className={styles.none}>
                      {spots.some(here) && `정답 근거는 ${page}쪽에 있어요. `}쪽 그림은 아직 준비
                      중이에요.
                    </p>
                  )}
                  {BLANKS.slice(1).map((widths, i) => (
                    <Blank key={i} widths={widths} />
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </aside>
  );
}
