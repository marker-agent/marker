"use client";
// 관리자 › 개요: 지금 봐야 할 것 · 이번 달 숫자 · 하루 흐름 · 쓰는 시간 · 채점기를 한 화면에 모은 현황판
import { useState } from "react";
import type { Admin, AdminRun, RunStatus } from "@/lib/api";
import { costOf, falseRate, go, money, More, on, share, STATUS, VERDICTS } from "./adminParts";
import styles from "./AdminHome.module.css";

type Row = (string | number)[];
type Part = { name: string; value: number; tone: string };

const TONES: Record<RunStatus, string> = {
  done: "good",
  running: "info",
  queued: "wait",
  stopped: "soft",
  failed: "bad",
};
const ORDER = Object.keys(TONES) as RunStatus[];
const VERDICT_TONES = ["good", "soft", "bad", "info"]; // VERDICTS와 같은 순서
const WEEK = ["월", "화", "수", "목", "금", "토", "일"];
const HOURS = 2; // 시간 칸 하나가 몇 시간인지
const SLOTS = Array.from({ length: 24 / HOURS }, (_, i) => i * HOURS);

const count = <T,>(list: T[], test: (item: T) => boolean) => list.filter(test).length;

/** "2분 18초" → 138 */
function secondsOf(text: string): number {
  const [, min, sec] = text.match(/(?:(\d+)분)?\s*(?:(\d+)초)?/);
  return Number(min ?? 0) * 60 + Number(sec ?? 0);
}

function middle(list: number[]): number {
  const sorted = [...list].sort((a, b) => a - b);
  return sorted[Math.floor(sorted.length / 2)] ?? 0;
}

/** "12/29" → 0(월)~6(일). 해가 안 적혀 있어서 오늘까지 중 가장 가까운 그날로 봐요 */
function weekdayOf(day: string): number {
  const [month, date] = day.split("/").map(Number);
  const now = new Date();
  const at = new Date(now.getFullYear(), month - 1, date);
  if (at > now) at.setFullYear(at.getFullYear() - 1);
  return (at.getDay() + 6) % 7;
}

/** 나눠 떨어지는 눈금 꼭대기: 7 → 8, 3.27 → 4 */
function topOf(value: number): number {
  const unit = 10 ** Math.floor(Math.log10(Math.max(value, 1)));
  return [1, 2, 4, 5, 8, 10].map((n) => n * unit).find((n) => n >= value);
}

function Table({ head, rows }: { head: string[]; rows: Row[] }) {
  return (
    <div className={styles.table}>
      <table>
        <thead>
          <tr>
            {head.map((name) => (
              <th key={name} scope="col">
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row[0]}>
              {row.map((cell, i) => (
                <td key={head[i]}>{cell}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** 그림 한 칸. "표로 보기"를 누르면 같은 숫자를 표로 보여 줘요 */
function Panel({
  title,
  table,
  legend,
  children,
}: {
  title: string;
  table: { head: string[]; rows: Row[] };
  legend: React.ReactNode;
  children: React.ReactNode;
}) {
  const [asTable, setAsTable] = useState(false);
  return (
    <section className={styles.panel}>
      <div className={styles.head}>
        <h2>{title}</h2>
        <button type="button" aria-pressed={asTable} onClick={() => setAsTable(!asTable)}>
          {asTable ? "그림으로 보기" : "표로 보기"}
        </button>
      </div>
      {asTable ? (
        <Table {...table} />
      ) : (
        <>
          <div className={styles.legend}>{legend}</div>
          {children}
        </>
      )}
    </section>
  );
}

const Key = ({ tone, children }: { tone: string; children: React.ReactNode }) => (
  <span>
    <i data-tone={tone} />
    {children}
  </span>
);

/** 전체 하나를 나눈 막대. 마우스를 올리면 이름과 수가 나와요 */
function Split({ parts, label }: { parts: Part[]; label: string }) {
  const shown = parts.filter((part) => part.value > 0);
  return (
    <div
      role="img"
      aria-label={`${label}: ${shown.map((part) => `${part.name} ${part.value}`).join(", ")}`}
      className={styles.split}
    >
      {shown.map((part) => (
        <i
          key={part.name}
          data-tone={part.tone}
          title={`${part.name} ${part.value}`}
          style={{ flexGrow: part.value }}
        />
      ))}
    </div>
  );
}

function Now({ admin }: { admin: Admin }) {
  const { runs, reports } = admin;
  const today = on(runs, "오늘");
  const failed = today.filter((run) => run.status === "failed");
  const running = count(runs, (run) => run.status === "running");
  const queued = count(runs, (run) => run.status === "queued");
  const steps = [...new Set(failed.map((run) => run.failure?.step ?? "알 수 없음"))];
  const cards = [
    {
      name: "오늘 실패",
      value: failed.length,
      bad: failed.length > 0,
      note: failed.length
        ? steps
            .map(
              (step) =>
                `${step} ${count(failed, (run) => (run.failure?.step ?? "알 수 없음") === step)}건`,
            )
            .join(" · ")
        : "실패한 평가가 없어요",
      open: () => go({ tab: "runs", status: "failed" }),
    },
    {
      name: "돌고 있는 평가",
      value: running + queued,
      note: `진행 중 ${running}건 · 대기 ${queued}건`,
      open: () => go({ tab: "runs", status: running ? "running" : "queued" }),
    },
    {
      name: "오늘 오판정 신고",
      value: count(reports, (report) => report.at.startsWith("오늘")),
      note: `이번 달 ${reports.length}건`,
      open: () => go({ tab: "accuracy" }),
    },
    {
      name: "오늘 비용",
      value: money(costOf(today)),
      note: `어제 ${money(costOf(on(runs, "어제")))}`,
      open: () => go({ tab: "cost" }),
    },
  ];
  return (
    <section className={styles.block}>
      <div className={styles.head}>
        <h2>지금</h2>
        <small>{admin.today}</small>
      </div>
      <div className={styles.cards}>
        {cards.map((card) => (
          <button key={card.name} type="button" onClick={card.open}>
            <span>{card.name}</span>
            <b data-bad={card.bad}>{card.value}</b>
            <small>{card.note}</small>
          </button>
        ))}
      </div>
    </section>
  );
}

function Month({ admin }: { admin: Admin }) {
  const { runs, costLimitUsd } = admin;
  const parts = ORDER.map((status) => ({
    name: STATUS[status],
    value: count(runs, (run) => run.status === status),
    tone: TONES[status],
  }));
  const done = runs.filter((run) => run.status === "done");
  const time = middle(done.map((run) => secondsOf(run.duration)));
  const facts: [string, string | number, string?][] = [
    ["전체 평가", runs.length],
    ["평가한 사용자", new Set(runs.map((run) => run.user)).size, "명"],
    ["평가 시간 중앙값", `${Math.floor(time / 60)}분 ${time % 60}초`],
    ["비용", money(costOf(runs)), `/ ${money(costLimitUsd)}`],
  ];
  return (
    <section className={styles.block}>
      <div className={styles.head}>
        <h2>이번 달</h2>
      </div>
      <dl className={styles.facts}>
        {facts.map(([name, value, note]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>
              {value} {note && <small>{note}</small>}
            </dd>
          </div>
        ))}
      </dl>
      <Split parts={parts} label="평가 상태" />
      <div className={styles.legend}>
        {parts
          .filter((part) => part.value > 0)
          .map((part) => (
            <Key key={part.name} tone={part.tone}>
              {part.name} <b>{part.value}</b> {share(part.value, runs.length)}
            </Key>
          ))}
      </div>
    </section>
  );
}

/** 평가가 시작된 날. "오늘"과 "어제"도 "12/29"로 바꿔요 */
function dayOf(run: AdminRun, days: Admin["days"]): string {
  const word = run.startedAt.split(" ")[0];
  if (word === "오늘") return days.at(-1)?.day ?? "";
  if (word === "어제") return days.at(-2)?.day ?? "";
  return word;
}

function Daily({ admin }: { admin: Admin }) {
  let total = 0;
  const days = admin.days.map(({ day }) => {
    const runs = admin.runs.filter((run) => dayOf(run, admin.days) === day);
    const failed = count(runs, (run) => run.status === "failed");
    const costUsd = costOf(runs); // 날짜별 반올림 값을 더하면 이번 달 합과 어긋나요
    total += costUsd;
    return { day, costUsd, total, failed, rest: runs.length - failed };
  });
  const most = topOf(Math.max(...days.map((day) => day.failed + day.rest)));
  const limit = topOf(total);
  const spot = (i: number) => ((i + 0.5) / days.length) * 100;
  const line = days.map((day, i) => `${spot(i)},${100 - (day.total / limit) * 100}`).join(" ");
  return (
    <Panel
      title="하루 평가와 누적 비용"
      table={{
        head: ["날짜", "평가", "실패", "비용", "누적 비용"],
        rows: [...days]
          .reverse()
          .map((d) => [d.day, d.failed + d.rest, d.failed, money(d.costUsd), money(d.total)]),
      }}
      legend={
        <>
          <Key tone="good">정상</Key>
          <Key tone="bad">실패</Key>
          <Key tone="line">누적 비용</Key>
        </>
      }
    >
      <div className={styles.daily} style={{ "--days": days.length } as React.CSSProperties}>
        <div className={styles.scale} data-plot="bars">
          <span>{most}건</span>
          <span>{most / 2}</span>
          <span>0</span>
        </div>
        <div className={styles.scale} data-plot="cost">
          <span>${limit}</span>
          <span>$0</span>
        </div>
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
          <polygon points={`${spot(0)},100 ${line} ${spot(days.length - 1)},100`} />
          <polyline points={line} />
        </svg>
        <ul>
          {days.map((day) => (
            <li
              key={day.day}
              tabIndex={0}
              aria-label={`${day.day} 평가 ${day.failed + day.rest}건, 실패 ${day.failed}건, 비용 ${money(day.costUsd)}, 누적 ${money(day.total)}`}
            >
              <div>
                {day.failed > 0 && (
                  <i data-tone="bad" style={{ height: `${(day.failed / most) * 100}%` }} />
                )}
                {day.rest > 0 && (
                  <i data-tone="good" style={{ height: `${(day.rest / most) * 100}%` }} />
                )}
              </div>
              <span>
                <b>{day.day}</b> 평가 {day.failed + day.rest}건 · 실패 {day.failed}건
                <br />
                비용 {money(day.costUsd)} · 누적 {money(day.total)}
              </span>
            </li>
          ))}
        </ul>
        <p>
          {days
            .filter((_, i) => i % 7 === 0)
            .map((day, i) => (
              <span key={day.day} style={{ gridColumn: i * 7 + 1 }}>
                {day.day}
              </span>
            ))}
        </p>
      </div>
    </Panel>
  );
}

function Rhythm({ admin }: { admin: Admin }) {
  const cells = WEEK.map(() => SLOTS.map(() => 0));
  for (const run of admin.runs) {
    const hour = Number(run.startedAt.split(" ")[1].split(":")[0]);
    cells[weekdayOf(dayOf(run, admin.days))][Math.floor(hour / HOURS)] += 1;
  }
  const most = Math.max(...cells.flat(), 1);
  const level = (value: number) => Math.ceil((value / most) * 4);
  return (
    <Panel
      title="많이 쓰는 요일과 시간"
      table={{
        head: ["요일", ...SLOTS.map((hour) => `${hour}시`)],
        rows: WEEK.map((name, i) => [name, ...cells[i]]),
      }}
      legend={
        <span>
          적음
          {[0, 1, 2, 3, 4].map((n) => (
            <i key={n} data-level={n} />
          ))}
          많음
        </span>
      }
    >
      <div className={styles.heat}>
        {WEEK.map((name, row) => (
          <div key={name}>
            <span>{name}</span>
            {SLOTS.map((hour, i) => {
              const text = `${name}요일 ${hour}~${hour + HOURS}시 · 평가 ${cells[row][i]}건`;
              return (
                <i
                  key={hour}
                  role="img"
                  aria-label={text}
                  title={text}
                  data-level={level(cells[row][i])}
                />
              );
            })}
          </div>
        ))}
        <div aria-hidden="true">
          <span />
          {SLOTS.map((hour) => (
            <small key={hour}>{hour % 4 === 0 && `${hour}시`}</small>
          ))}
        </div>
      </div>
    </Panel>
  );
}

function Graders({ admin }: { admin: Admin }) {
  const rows = admin.graders.map((grader) => {
    const cases = admin.runs
      .filter((run) => run.markerVersion === grader.version)
      .flatMap((run) => run.cases);
    const rate = falseRate(admin, grader.version);
    return {
      ...grader,
      total: cases.length,
      reported: share(rate.reports, rate.total),
      match: `${Math.round(grader.labelMatch * 100)}%`,
      parts: VERDICTS.map((name, i) => ({
        name,
        value: count(cases, (item) => item.verdict === name),
        tone: VERDICT_TONES[i],
      })),
    };
  });
  return (
    <Panel
      title="채점기별 판정"
      table={{
        head: ["채점기", ...VERDICTS, "오판정 신고율", "라벨셋 일치율"],
        rows: rows.map((r) => [
          r.version,
          ...r.parts.map((part) => part.value),
          r.reported,
          r.match,
        ]),
      }}
      legend={VERDICTS.map((name, i) => (
        <Key key={name} tone={VERDICT_TONES[i]}>
          {name}
        </Key>
      ))}
    >
      <ul className={styles.graders}>
        {rows.map((row) => (
          <li key={row.version}>
            <p>
              <b>{row.version}</b> <small>{row.note}</small>
              <span>{row.total}개</span>
            </p>
            <Split parts={row.parts} label={`${row.version} 판정`} />
            <small>
              오판정 신고율 {row.reported} · 라벨셋 일치율 {row.match}
            </small>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

/** 오늘 들어온 실패와 오판정 신고. 누르면 자세히 봐요 */
function Inbox({ admin }: { admin: Admin }) {
  const items = [
    ...on(admin.runs, "오늘")
      .filter((run) => run.status === "failed")
      .map((run) => ({
        kind: "실패",
        title: run.bot,
        note: run.why,
        who: run.user,
        at: run.startedAt,
        open: () => go({ tab: "runs", run: run.id }),
      })),
    ...admin.reports
      .filter((report) => report.at.startsWith("오늘"))
      .map((report) => ({
        kind: "신고",
        title: report.question,
        note: `MARKER 판정 ${report.verdict}`,
        who: report.user,
        at: report.at,
        open: () => go({ tab: "accuracy" }),
      })),
  ].sort((a, b) => b.at.localeCompare(a.at));
  return (
    <section className={styles.panel}>
      <div className={styles.head}>
        <h2>오늘 확인할 것</h2>
        <More label="실패 전체 보기" onClick={() => go({ tab: "runs", status: "failed" })} />
      </div>
      <ul className={styles.inbox}>
        {items.slice(0, 5).map((item) => (
          <li key={item.kind + item.title}>
            <button type="button" onClick={item.open}>
              <em data-bad={item.kind === "실패"}>{item.kind}</em>
              <span>
                <b>{item.title}</b>
                <small>{item.note}</small>
              </span>
              <small>
                {item.who} · {item.at.replace("오늘 ", "")}
              </small>
            </button>
          </li>
        ))}
        {items.length === 0 && <li>오늘은 확인할 것이 없어요.</li>}
      </ul>
    </section>
  );
}

export default function AdminHome({ admin }: { admin: Admin }) {
  return (
    <div className={styles.board}>
      <Now admin={admin} />
      <Month admin={admin} />
      <div className={styles.pair}>
        <Daily admin={admin} />
        <Rhythm admin={admin} />
      </div>
      <div className={styles.pair}>
        <Graders admin={admin} />
        <Inbox admin={admin} />
      </div>
    </div>
  );
}
