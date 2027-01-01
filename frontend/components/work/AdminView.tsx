"use client";
// 관리자: 개요 · 평가 · 정확도와 신고 · 비용 · 사용자. 보는 곳(?tab · run · user)은 주소에 있어서 뒤로 가기가 돼요.
import { useSearchParams } from "next/navigation";
import type { Admin, AdminReport, AdminRun, AdminUser, RunStatus } from "@/lib/api";
import Pager from "./Pager";
import Icon from "./Icon";
import Stage from "./Stage";
import ui from "./parts.module.css";
import styles from "./AdminView.module.css";

const TABS = {
  home: "개요",
  runs: "평가",
  accuracy: "정확도 · 신고",
  cost: "비용",
  users: "사용자",
};
type Tab = keyof typeof TABS;
type Go = (to: { tab: Tab; run?: number; user?: string; status?: RunStatus }) => void;

const STATUS: Record<RunStatus, string> = {
  failed: "실패",
  running: "진행 중",
  queued: "대기",
  done: "완료",
  stopped: "멈춤",
};
const VERDICTS = ["정답", "부분", "오답", "확인 필요"];
const SIZE = 15;

const money = (usd: number | null, digits = 2) => (usd === null ? "–" : `$${usd.toFixed(digits)}`);
const sum = (list: number[]) => list.reduce((a, b) => a + b, 0);
const costOf = (runs: AdminRun[]) => sum(runs.map((run) => run.costUsd ?? 0));
const on = (runs: AdminRun[], day: string) => runs.filter((run) => run.startedAt.startsWith(day));
const share = (part: number, whole: number) => `${((part / whole) * 100 || 0).toFixed(1)}%`;

function go({ tab, run, user, status }: Parameters<Go>[0]) {
  const url = new URL(window.location.href);
  url.search = new URLSearchParams({
    tab,
    ...(run && { run: String(run) }),
    ...(user && { user }),
    ...(status && { status }),
  }).toString();
  window.history.pushState(null, "", url);
}

/** 고른 거르기 · 순서 · 쪽도 주소에 둬요. 거르기를 바꾸면 첫 쪽부터 다시 봐요 */
function pick(key: string, value: string | number, replace = false) {
  const url = new URL(window.location.href);
  if (key !== "page") url.searchParams.delete("page");
  if (value) url.searchParams.set(key, String(value));
  else url.searchParams.delete(key);
  window.history[replace ? "replaceState" : "pushState"](null, "", url);
}

const pageOf = (params: URLSearchParams) =>
  Math.max(1, Math.trunc(Number(params.get("page"))) || 1);

/** 제목 줄 + 내용. 오른쪽에 링크나 고르는 칸을 둘 수 있어요 */
function Part({
  title,
  note,
  side,
  children,
}: {
  title: string;
  note?: string;
  side?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <section className={styles.part}>
      <div className={styles.head}>
        <h2>
          {title} {note && <small>{note}</small>}
        </h2>
        {side}
      </div>
      {children}
    </section>
  );
}

function More({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button type="button" className={styles.more} onClick={onClick}>
      {label} →
    </button>
  );
}

/** 이름과 값이 나란한 숫자들 */
function Facts({ items }: { items: [string, React.ReactNode][] }) {
  return (
    <dl className={styles.facts}>
      {items.map(([name, value]) => (
        <div key={name}>
          <dt>{name}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function Bars({
  items,
}: {
  items: { name: string; note?: string; value: number; text: string }[];
}) {
  const most = Math.max(...items.map((item) => item.value), 1e-9);
  return (
    <ul className={styles.bars}>
      {items.map(({ name, note, value, text }) => (
        <li key={name}>
          <span>
            {name}
            {note && <small>{note}</small>}
          </span>
          <span aria-hidden="true">
            {value > 0 && <i style={{ width: `${Math.max((value / most) * 100, 2)}%` }} />}
          </span>
          <b>{text}</b>
        </li>
      ))}
    </ul>
  );
}

function Budget({ used, limit }: { used: number; limit: number }) {
  return (
    <div className={styles.budget}>
      <p>
        <b>{money(used)}</b> <small>/ {money(limit)}</small>
        <span>{money(limit - used)} 남음</span>
      </p>
      <div
        role="meter"
        aria-label="이번 달 비용"
        aria-valuemin={0}
        aria-valuemax={limit}
        aria-valuenow={used}
      >
        <i style={{ width: `${Math.min(100, (used / limit) * 100)}%` }} />
      </div>
    </div>
  );
}

function RunRows({ runs }: { runs: AdminRun[] }) {
  return (
    <div className={styles.wide}>
      <table className={styles.table}>
        <thead>
          <tr>
            <th>번호</th>
            <th>봇</th>
            <th>사용자</th>
            <th>상태</th>
            <th>소요 시간</th>
            <th>비용</th>
            <th>시작 시각</th>
          </tr>
        </thead>
        <tbody>
          {runs.map((run) => (
            <tr key={run.id}>
              <td>#{run.id}</td>
              <td>
                <button type="button" onClick={() => go({ tab: "runs", run: run.id })}>
                  {run.bot}
                </button>
              </td>
              <td>{run.user}</td>
              <td data-bad={run.status === "failed"}>
                <b>{STATUS[run.status]}</b>{" "}
                {run.status !== "done" && <small>{run.why ?? run.progress}</small>}
              </td>
              <td>{run.duration}</td>
              <td>{money(run.costUsd)}</td>
              <td>{run.startedAt}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {runs.length === 0 && <p className={styles.none}>여기에 해당하는 평가가 없어요.</p>}
    </div>
  );
}

function ReportLine({ report }: { report: AdminReport }) {
  return (
    <details className={styles.report}>
      <summary>
        <span>
          {report.question}
          <small>
            {report.user} · {report.at} · {report.markerVersion}
          </small>
        </span>
        <span>
          MARKER 판정 <b>{report.verdict}</b>
        </span>
        <Icon name="open" size={13} />
      </summary>
      <dl>
        <dt>응답</dt>
        <dd>{report.answer}</dd>
        <dt>근거 문장</dt>
        <dd>{report.evidence}</dd>
        <dt>평가</dt>
        <dd>
          <More label={`#${report.runId}`} onClick={() => go({ tab: "runs", run: report.runId })} />
        </dd>
      </dl>
    </details>
  );
}

const falseRate = (admin: Admin, version: string) => {
  const cases = admin.runs.filter((r) => r.markerVersion === version).flatMap((r) => r.cases);
  const reports = admin.reports.filter((r) => r.markerVersion === version).length;
  const review = cases.filter((c) => c.verdict === "확인 필요").length;
  return { total: cases.length, reports, review };
};

function Home({ admin }: { admin: Admin }) {
  const { runs, reports, graders, costLimitUsd } = admin;
  const [today, before] = [on(runs, "오늘"), on(runs, "어제")];
  const many = (list: AdminRun[], status: RunStatus) =>
    list.filter((run) => run.status === status).length;
  const failed = today.filter((run) => run.status === "failed");
  const grader = graders[0];
  const rate = falseRate(admin, grader.version);
  const boxes = [
    ["평가", today.length, before.length],
    ["실패", many(today, "failed"), many(before, "failed")],
    ["대기", many(today, "queued"), many(before, "queued")],
    ["비용", money(costOf(today)), money(costOf(before))],
  ];
  return (
    <>
      <Part title="오늘" note={admin.today}>
        <dl className={styles.today}>
          {boxes.map(([name, now, old]) => (
            <div key={name}>
              <dt>{name}</dt>
              <dd data-bad={name === "실패" && Number(now) > 0}>{now}</dd>
              <dd>어제 {old}</dd>
            </div>
          ))}
        </dl>
      </Part>
      <div className={styles.two}>
        <Part
          title="오늘 실패"
          side={
            <More label="실패 전체 보기" onClick={() => go({ tab: "runs", status: "failed" })} />
          }
        >
          <ul className={styles.list}>
            {failed.map((run) => (
              <li key={run.id}>
                <button type="button" onClick={() => go({ tab: "runs", run: run.id })}>
                  <span>
                    <b>{run.bot}</b>
                    <small>{run.why}</small>
                  </span>
                  <span>
                    {run.user} · {run.startedAt.replace("오늘 ", "")}
                  </span>
                </button>
              </li>
            ))}
            {failed.length === 0 && <li className={styles.none}>오늘은 실패가 없어요.</li>}
          </ul>
        </Part>
        <Part
          title="최근 오판정 신고"
          side={<More label="신고 전체 보기" onClick={() => go({ tab: "accuracy" })} />}
        >
          <ul className={styles.list}>
            {reports.slice(0, 3).map((report) => (
              <li key={report.question}>
                <button type="button" onClick={() => go({ tab: "accuracy" })}>
                  <span>
                    <b>{report.question}</b>
                    <small>MARKER 판정 {report.verdict}</small>
                  </span>
                  <span>
                    {report.user} · {report.at}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </Part>
        <Part
          title="이번 달 비용"
          side={<More label="비용 자세히" onClick={() => go({ tab: "cost" })} />}
        >
          <Budget used={costOf(runs)} limit={costLimitUsd} />
        </Part>
        <Part
          title="채점기"
          note={`${grader.version} 사용 중`}
          side={<More label="정확도 자세히" onClick={() => go({ tab: "accuracy" })} />}
        >
          <Facts
            items={[
              ["오판정 신고율", share(rate.reports, rate.total)],
              ["확인 필요율", share(rate.review, rate.total)],
              ["라벨셋 일치율", `${Math.round(grader.labelMatch * 100)}%`],
            ]}
          />
        </Part>
      </div>
    </>
  );
}

const SPANS = { month: "이번 달", week: "최근 7일", today: "오늘" };

/** "12/25 15:38"처럼 적힌 날이 오늘(29일)에서 7일 안인지 */
function inWeek({ startedAt }: AdminRun, today: string): boolean {
  if (/^(오늘|어제)/.test(startedAt)) return true;
  const last = Number(today.match(/(\d+)일/)?.[1]);
  return Number(startedAt.match(/\/(\d+)/)?.[1]) > last - 7;
}

function Runs({ admin }: { admin: Admin }) {
  const params = useSearchParams();
  const asked = params.get("span") as keyof typeof SPANS;
  const span = asked in SPANS ? asked : "month";
  const wanted = params.get("status") as RunStatus;
  const status = wanted in STATUS ? wanted : "";
  const query = params.get("find") ?? "";
  const page = pageOf(params);
  const word = query.trim().toLowerCase();
  const inSpan = admin.runs.filter((run) =>
    span === "today"
      ? run.startedAt.startsWith("오늘")
      : span === "month" || inWeek(run, admin.today),
  );
  const rows = inSpan.filter(
    (run) =>
      (!status || run.status === status) && `${run.bot} ${run.user}`.toLowerCase().includes(word),
  );
  const last = Math.max(1, Math.ceil(rows.length / SIZE));
  const at = Math.min(page, last);
  return (
    <Part
      title="평가"
      note={`${rows.length}건`}
      side={
        <div className={styles.picks}>
          <select
            aria-label="기간"
            className={ui.select}
            value={span}
            onChange={(event) => pick("span", event.target.value)}
          >
            {Object.entries(SPANS).map(([key, name]) => (
              <option key={key} value={key}>
                {name}
              </option>
            ))}
          </select>
          <select
            aria-label="상태"
            className={ui.select}
            value={status}
            onChange={(event) => pick("status", event.target.value)}
          >
            <option value="">모든 상태 {inSpan.length}</option>
            {(Object.keys(STATUS) as RunStatus[]).map((key) => (
              <option key={key} value={key}>
                {STATUS[key]} {inSpan.filter((run) => run.status === key).length}
              </option>
            ))}
          </select>
          <input
            type="search"
            className={`${ui.field} ${styles.search}`}
            name="find"
            aria-label="봇이나 사용자 찾기"
            placeholder="봇이나 사용자 찾기"
            defaultValue={query} // 한글을 조합하는 중에 주소가 늦게 바뀌어도 글자가 안 끊겨요
            onChange={(event) => pick("find", event.target.value, true)}
          />
        </div>
      }
    >
      <RunRows runs={rows.slice((at - 1) * SIZE, at * SIZE)} />
      <Pager page={at} last={last} onPage={(to) => pick("page", to)} />
    </Part>
  );
}

function RunDetail({ run }: { run: AdminRun }) {
  return (
    <>
      <button type="button" className={styles.back} onClick={() => go({ tab: "runs" })}>
        ← 평가
      </button>
      <h2 className={styles.name}>
        {run.bot} <small>#{run.id}</small>{" "}
        <b data-bad={run.status === "failed"}>{STATUS[run.status]}</b>
      </h2>
      <Facts
        items={[
          [
            "사용자",
            <More
              key="user"
              label={run.user}
              onClick={() => go({ tab: "users", user: run.user })}
            />,
          ],
          ["시작 시각", run.startedAt],
          ["소요 시간", run.duration],
          ["비용", money(run.costUsd, 4)],
          ["채점기", run.markerVersion],
          ["테스트 케이스", run.progress],
        ]}
      />
      {run.failure && (
        <Part title="실패 원인">
          <dl className={styles.failure}>
            <dt>단계</dt>
            <dd>{run.failure.step}</dd>
            <dt>오류</dt>
            <dd>
              <code>{run.failure.error}</code>
            </dd>
            <dt>중단 위치</dt>
            <dd>{run.failure.at}</dd>
            <dt>발생 위치</dt>
            <dd>{run.failure.where}</dd>
          </dl>
        </Part>
      )}
      <div className={styles.two}>
        <Part title="판정">
          <Bars
            items={VERDICTS.map((name) => {
              const value = run.cases.filter((c) => c.verdict === name).length;
              return { name, value, text: String(value) };
            })}
          />
        </Part>
        <Part title="단계별 시간 · 비용">
          <table className={styles.table}>
            <thead>
              <tr>
                <th>단계</th>
                <th>시간</th>
                <th>비용</th>
              </tr>
            </thead>
            <tbody>
              {run.steps.map((step) => (
                <tr key={step.name}>
                  <td>{step.name}</td>
                  <td>{step.time}</td>
                  <td>{money(step.costUsd, 4)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Part>
      </div>
      <Part title="테스트 케이스별" note="질문과 응답은 신고된 케이스만 볼 수 있어요">
        <div className={styles.wide}>
          <table className={styles.table}>
            <thead>
              <tr>
                <th>번호</th>
                <th>판정</th>
                <th>신고</th>
                <th>응답 시간</th>
                <th>채점 시간</th>
                <th>채점 비용</th>
              </tr>
            </thead>
            <tbody>
              {run.cases.map((item, i) => (
                <tr key={i}>
                  <td>{i + 1}</td>
                  <td>{item.verdict}</td>
                  <td>{item.reported && "신고됨"}</td>
                  <td>{item.answer}</td>
                  <td>{item.judge}</td>
                  <td>{money(item.costUsd, 4)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Part>
    </>
  );
}

const DOUBTS = [
  ["오답", "정상 응답을 오답 처리 (FP 의심)"],
  ["정답", "오류를 놓침 (FN 의심)"],
  ["부분", "경계 판정"],
];

function Accuracy({ admin }: { admin: Admin }) {
  const { reports, graders } = admin;
  const params = useSearchParams();
  const asked = params.get("verdict");
  const verdict = DOUBTS.some(([name]) => name === asked) ? asked : "";
  const wanted = params.get("grader");
  const version = graders.some((g) => g.version === wanted) ? wanted : "";
  const rows = reports.filter(
    (r) => (!verdict || r.verdict === verdict) && (!version || r.markerVersion === version),
  );
  return (
    <>
      <Part title="채점기 버전별 정확도">
        <div className={styles.wide}>
          <table className={styles.table}>
            <thead>
              <tr>
                <th>채점기</th>
                <th>테스트 케이스</th>
                <th>오판정 신고율</th>
                <th>확인 필요율</th>
                <th>라벨셋 일치율</th>
              </tr>
            </thead>
            <tbody>
              {graders.map((grader) => {
                const rate = falseRate(admin, grader.version);
                return (
                  <tr key={grader.version}>
                    <td>
                      <b>{grader.version}</b> <small>{grader.note}</small>
                    </td>
                    <td>{rate.total}</td>
                    <td>
                      <b>{share(rate.reports, rate.total)}</b> <small>{rate.reports}건</small>
                    </td>
                    <td>
                      <b>{share(rate.review, rate.total)}</b> <small>{rate.review}건</small>
                    </td>
                    <td>
                      <b>{Math.round(grader.labelMatch * 100)}%</b>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Part>
      <Part title="판정별 오판정 신고" note={`전체 ${reports.length}건`}>
        <Bars
          items={DOUBTS.map(([name, note]) => {
            const value = reports.filter((r) => r.verdict === name).length;
            return { name, note, value, text: String(value) };
          })}
        />
      </Part>
      <Part
        title="신고된 테스트 케이스"
        note={`${rows.length}건`}
        side={
          <div className={styles.picks}>
            <select
              aria-label="판정"
              className={ui.select}
              value={verdict}
              onChange={(event) => pick("verdict", event.target.value)}
            >
              <option value="">모든 판정</option>
              {DOUBTS.map(([name]) => (
                <option key={name}>{name}</option>
              ))}
            </select>
            <select
              aria-label="채점기"
              className={ui.select}
              value={version}
              onChange={(event) => pick("grader", event.target.value)}
            >
              <option value="">모든 채점기</option>
              {graders.map((grader) => (
                <option key={grader.version}>{grader.version}</option>
              ))}
            </select>
          </div>
        }
      >
        {rows.map((report) => (
          <ReportLine key={report.question} report={report} />
        ))}
        {rows.length === 0 && <p className={styles.none}>여기에 해당하는 신고가 없어요.</p>}
      </Part>
    </>
  );
}

function Cost({ admin }: { admin: Admin }) {
  const { runs, users, days, costLimitUsd } = admin;
  const total = costOf(runs);
  const done = runs.filter((run) => run.status === "done");
  const cases = sum(runs.map((run) => run.cases.length));
  const daily = total / days.length;
  const most = Math.max(...days.map((day) => day.costUsd));
  const good = runs.filter((run) => run.status !== "failed");
  const step = (name: string) =>
    sum(good.flatMap((run) => run.steps).map((s) => (s.name === name ? (s.costUsd ?? 0) : 0)));
  const steps = [
    { name: "테스트 케이스 생성", value: step("테스트 케이스 생성") },
    { name: "채점", value: step("채점") },
    {
      name: "실패한 평가",
      note: "결과 없이 쓴 비용",
      value: costOf(runs.filter((run) => run.status === "failed")),
    },
  ];
  return (
    <>
      <Part title="이번 달 비용">
        <Budget used={total} limit={costLimitUsd} />
        <Facts
          items={[
            ["평가 1건 평균", money(costOf(done) / done.length, 4)],
            ["테스트 케이스 1개 평균", money(total / cases, 4)],
            ["하루 평균", money(daily)],
            ["월말 예상", money(daily * 31)],
          ]}
        />
      </Part>
      <Part title="하루 비용">
        <ul className={styles.days} style={{ "--days": days.length } as React.CSSProperties}>
          {days.map((day, i) => (
            <li
              key={day.day}
              tabIndex={0}
              data-today={i === days.length - 1}
              aria-label={`${day.day} ${money(day.costUsd)}, 평가 ${day.runs}건`}
            >
              <i style={{ height: `${(day.costUsd / most) * 100}%` }} />
              <span>
                {day.day} · {money(day.costUsd)} · {day.runs}건
              </span>
            </li>
          ))}
        </ul>
        <p className={styles.axis}>
          <span>{days[0].day}</span>
          <span>최고 {money(most)}</span>
          <span>오늘</span>
        </p>
      </Part>
      <div className={styles.two}>
        <Part title="단계별">
          <Bars items={steps.map((item) => ({ ...item, text: money(item.value) }))} />
        </Part>
        <Part
          title="비용이 큰 사용자"
          side={<More label="사용자 전체 보기" onClick={() => go({ tab: "users" })} />}
        >
          <ul className={styles.list}>
            {[...users]
              .sort((a, b) => b.costUsd - a.costUsd)
              .slice(0, 5)
              .map((user) => (
                <li key={user.name}>
                  <button type="button" onClick={() => go({ tab: "users", user: user.name })}>
                    <b>{user.name}</b>
                    <span>
                      평가 {user.runs}건 <b>{money(user.costUsd)}</b>
                    </span>
                  </button>
                </li>
              ))}
          </ul>
        </Part>
      </div>
      <Part title="비용이 큰 평가">
        <RunRows runs={[...runs].sort((a, b) => (b.costUsd ?? 0) - (a.costUsd ?? 0)).slice(0, 5)} />
      </Part>
    </>
  );
}

// 사용자 목록은 이미 최근 평가순으로 와요
const ORDERS: [string, (a: AdminUser, b: AdminUser) => number][] = [
  ["최근 평가순", () => 0],
  ["비용순", (a, b) => b.costUsd - a.costUsd],
  ["평가 수순", (a, b) => b.runs - a.runs],
  ["가입일순", (a, b) => b.joinedAt.localeCompare(a.joinedAt)],
];

function Users({ users }: { users: AdminUser[] }) {
  const params = useSearchParams();
  const asked = Number(params.get("order"));
  const order = asked in ORDERS ? asked : 0;
  const page = Math.min(pageOf(params), Math.ceil(users.length / SIZE) || 1);
  const rows = [...users].sort(ORDERS[order][1]);
  return (
    <Part
      title="사용자"
      note={`${users.length}명`}
      side={
        <select
          aria-label="순서"
          className={ui.select}
          value={order}
          onChange={(event) => pick("order", Number(event.target.value))}
        >
          {ORDERS.map(([name], i) => (
            <option key={name} value={i}>
              {name}
            </option>
          ))}
        </select>
      }
    >
      <div className={styles.wide}>
        <table className={styles.table}>
          <thead>
            <tr>
              <th>사용자</th>
              <th>가입일</th>
              <th>이번 달 평가</th>
              <th>실패</th>
              <th>이번 달 비용</th>
              <th>최근 평가</th>
            </tr>
          </thead>
          <tbody>
            {rows.slice((page - 1) * SIZE, page * SIZE).map((user) => (
              <tr key={user.name}>
                <td>
                  <button type="button" onClick={() => go({ tab: "users", user: user.name })}>
                    {user.name}
                  </button>
                </td>
                <td>{user.joinedAt}</td>
                <td>
                  {user.runs} / {user.limit ?? "제한 없음"}
                </td>
                <td>{user.failed}</td>
                <td>{money(user.costUsd)}</td>
                <td>{user.lastRunAt ?? "–"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Pager page={page} last={Math.ceil(users.length / SIZE)} onPage={(to) => pick("page", to)} />
    </Part>
  );
}

function UserDetail({ user, runs }: { user: AdminUser; runs: AdminRun[] }) {
  return (
    <>
      <button type="button" className={styles.back} onClick={() => go({ tab: "users" })}>
        ← 사용자
      </button>
      <h2 className={styles.name}>{user.name}</h2>
      <Facts
        items={[
          ["가입일", user.joinedAt],
          ["이번 달 평가", `${user.runs} / ${user.limit ?? "제한 없음"}`],
          ["실패", user.failed],
          ["이번 달 비용", money(user.costUsd)],
          ["최근 평가", user.lastRunAt ?? "–"],
        ]}
      />
      <Part title="평가" note={`${runs.length}건`}>
        <RunRows runs={runs} />
      </Part>
    </>
  );
}

export default function AdminView({ admin }: { admin: Admin }) {
  const params = useSearchParams();
  const asked = params.get("tab") as Tab;
  const tab: Tab = asked in TABS ? asked : "home";
  const run = admin.runs.find((r) => r.id === Number(params.get("run")));
  const user = admin.users.find((u) => u.name === params.get("user"));

  return (
    <Stage source={null} status="관리자">
      <header className={styles.top}>
        <h1>관리자</h1>
        <nav aria-label="관리자 메뉴">
          {(Object.keys(TABS) as Tab[]).map((key) => (
            <button
              key={key}
              type="button"
              aria-current={key === tab ? "page" : undefined}
              onClick={() => go({ tab: key })}
            >
              {TABS[key]}
            </button>
          ))}
        </nav>
        <small>예시 데이터</small>
      </header>
      {/* key: 탭이나 상세를 바꾸면 맨 위부터 다시 보여 줘요. 거르기를 바꿀 때는 고르던 칸에 그대로 있어요 */}
      <div className={styles.scroll} key={`${tab} ${run?.id} ${user?.name}`}>
        <div className={styles.page}>
          {tab === "home" && <Home admin={admin} />}
          {tab === "runs" && (run ? <RunDetail run={run} /> : <Runs admin={admin} />)}
          {tab === "accuracy" && <Accuracy admin={admin} />}
          {tab === "cost" && <Cost admin={admin} />}
          {tab === "users" &&
            (user ? (
              <UserDetail user={user} runs={admin.runs.filter((r) => r.user === user.name)} />
            ) : (
              <Users users={admin.users} />
            ))}
        </div>
      </div>
    </Stage>
  );
}
