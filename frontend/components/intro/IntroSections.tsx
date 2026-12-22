"use client";
// 소개페이지 아래쪽 칸들: 소개 · 하는 일 · 요금 · 개발자 · 시작하기 · 바닥글.
// 화면에 보이면 한 번 움직여요 (useInView). 움직임은 CSS의 [data-in]이 맡아요.
import { useEffect, useState } from "react";
import Link from "next/link";
import styles from "./Intro.module.css";
import { useInView } from "./useInView";

// inView면 data-in, 이미 본 사람이면 data-still도 붙여요 (CSS가 전환 시간을 0으로)
const flags = (v) => ({
  "data-in": v.inView ? "" : undefined,
  "data-still": v.still ? "" : undefined,
});

export function About() {
  return (
    <section id="about" className={styles.about}>
      <div className={styles.blockInner}>
        <div className={styles.center}>
          <span className={styles.mono}>MARKER는</span>
          <h2 className={styles.h2}>
            챗봇 점수를 매기기 전에
            <br />
            자기 채점부터 검사해요
          </h2>
        </div>
        <div className={styles.aboutGrid}>
          <div className={styles.aboutPhotos}>
            <div
              role="img"
              aria-label="문서를 펼쳐 놓고 이야기하는 팀"
              className={styles.photoWide}
            />
            <div role="img" aria-label="화면 속 챗봇 대화 말풍선" className={styles.photo4} />
            <div className={styles.darkNote}>
              <span className={`${styles.mono} ${styles.soft}`}>판정 방식</span>
              <p>
                답마다 문서와 견주고,
                <br />
                애매하면 <span className={styles.arrow}>한 번 더</span> 봐요.
              </p>
            </div>
          </div>
          {/* 시안 문구의 "넘기지 못하면 채점기를 바꾸지 않아요"는 지금 규칙(12/9~)과 달라서 기준만 적어요 */}
          <p className={styles.aboutText}>
            사람이 정답을 붙여 둔 시험지로 MARKER 자신을 먼저 채점해요. 틀린 답의 95%를 잡아내고,
            틀렸다고 짚은 답의 70%가 진짜 틀린 답이어야 한다는 기준을 두고 계속 재요. 그래서
            MARKER가 매긴 점수는 근거와 함께 확인할 수 있어요.
          </p>
        </div>
      </div>
    </section>
  );
}

const WORKS = [
  {
    no: "01",
    title: "질문 만들기",
    text: "올린 문서를 읽고 단답, 조건, 함정, 모호한 질문을 골고루 만들어요.",
    photo: styles.photo5,
    alt: "메모지가 붙은 문서 더미",
  },
  {
    no: "02",
    title: "대화 · 되묻기",
    text: "봇에게 실제로 물어보고, 답이 애매하면 한 번 더 물어 확인해요.",
    photo: styles.photo6,
    alt: "휴대폰 속 챗봇 대화",
  },
  {
    no: "03",
    title: "근거 채점 · 리포트",
    text: "문서에서 근거를 찾아 맞음, 부분, 틀림을 매기고 틀린 곳에 형광펜을 칠해요.",
    photo: styles.photo7,
    alt: "형광펜이 칠해진 인쇄 리포트",
  },
];

export function Work() {
  const view = useInView(0.25);
  return (
    <section id="work" className={styles.work}>
      <div className={styles.blockInner}>
        <div className={styles.workTop}>
          <span className={`${styles.mono} ${styles.soft}`}>하는 일</span>
          <h2 className={styles.h2}>
            묻고, 다시 묻고,
            <br />
            근거로 채점해요
          </h2>
        </div>
        <div ref={view.ref} {...flags(view)} className={styles.workGrid}>
          {WORKS.map((w, i) => (
            // 가운데 카드만 형광색이고 글이 사진 위에 와요
            <article key={w.no} className={i === 1 ? styles.workCardPoint : styles.workCard}>
              <div role="img" aria-label={w.alt} className={w.photo} />
              <div className={styles.workText}>
                <span className={styles.mono}>{w.no}</span>
                <h3>{w.title}</h3>
                <p>{w.text}</p>
                <div className={styles.wbar} aria-hidden="true">
                  <span>{i + 1} / 3</span>
                  <u>
                    <i style={{ "--w": (i + 1) / 3 } as React.CSSProperties} />
                  </u>
                </div>
              </div>
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}

const PLANS = [
  {
    name: "개발자용",
    icon: "</>",
    price: "0원",
    unit: "+ AI 사용료",
    sub: "코드로 직접 돌리고 싶을 때",
    items: [
      "내 PC에서 실행",
      "내 API 키 사용",
      "PR마다 자동 검사 (준비 중)",
      "MIT 오픈소스 (준비 중)",
    ],
    href: "/developers",
    cta: "개발자용 보기",
  },
  {
    name: "무료",
    icon: "✓",
    price: "0원",
    unit: "/ 체험",
    sub: "웹에서 바로 검사할 때",
    items: [
      "매달 검사 3번 무료",
      "한 번에 질문 30개",
      "근거 형광펜 리포트",
      "봇 주소만 있으면 시작",
    ],
    href: "/login",
    cta: "무료로 검사하기",
    hot: true,
  },
  {
    name: "유료",
    icon: "+",
    price: "29,000원",
    unit: "/ 한 달",
    sub: "팀에서 꾸준히 검사할 때",
    items: ["한 달 20번 검사", "한 번에 질문 100개", "버전 비교 · 기록 12개월 보관"],
    soon: true,
  },
];

export function Pricing() {
  const view = useInView(0.35);
  return (
    <section
      ref={view.ref}
      {...flags(view)}
      id="pricing"
      aria-labelledby="pricing-title"
      className={styles.pricing}
    >
      <div className={styles.plans}>
        <div className={styles.planIntro}>
          <span className={styles.mono}>요금</span>
          <h2 id="pricing-title" className={styles.h2}>
            매달 3번은
            <br />
            무료예요.
          </h2>
          <p>웹에서 바로 쓰거나, 코드로 내 PC에서 돌리거나 골라요.</p>
          <p className={`${styles.hand} ${styles.handPlan}`} aria-hidden="true">
            부담 없이 시작!
          </p>
        </div>
        {PLANS.map((p) => (
          <div key={p.name} className={p.hot ? styles.planHot : styles.plan}>
            {p.hot && <span className={styles.planBadge}>지금 바로</span>}
            <div className={styles.planTop}>
              <h3>{p.name}</h3>
              <span className={styles.planIcon} aria-hidden="true">
                {p.icon}
              </span>
            </div>
            <p className={styles.price}>
              {p.price} <small>{p.unit}</small>
            </p>
            <p className={styles.planSub}>{p.sub}</p>
            <ul>
              {p.items.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
            {p.soon ? (
              <span className={styles.planSoon}>준비 중이에요</span>
            ) : (
              <Link href={p.href} className={styles.planBtn}>
                {p.cta}
              </Link>
            )}
          </div>
        ))}
      </div>
    </section>
  );
}

// 터미널에 한 글자씩 적히는 줄. 지금 진짜로 되는 명령만 적어요 (agent/README.md)
const TERM = [
  { kind: "note", text: "# 1. 설치" },
  {
    kind: "cmd",
    text: '$ uv tool install "marker[ui] @ git+https://github.com/marker-agent/marker@dev"',
  },
  { kind: "note", text: "# 2. 연습봇 켜기" },
  { kind: "cmd", text: "$ marker demo" },
  { kind: "note", text: "# 3. 화면 열고 검사하기" },
  { kind: "cmd", text: "$ marker ui" },
  { kind: "ok", text: "✓ 서버 없이 내 PC에서 끝" },
];
const TERM_CLASS = { note: styles.termNote, cmd: "", ok: styles.termOk };

function Terminal({ play, still }) {
  const [pos, setPos] = useState({ line: 0, ch: 0 });
  const done = still || pos.line >= TERM.length;

  useEffect(() => {
    if (!play || done) return;
    const cur = TERM[pos.line];
    const ended = pos.ch >= cur.text.length;
    const fast = cur.kind !== "cmd";
    const wait = ended ? (fast ? 120 : 380) : fast ? 14 : 24;
    const id = setTimeout(
      () => setPos(ended ? { line: pos.line + 1, ch: 0 } : { ...pos, ch: pos.ch + 1 }),
      wait,
    );
    return () => clearTimeout(id);
  }, [play, done, pos]);

  return (
    <div className={styles.term}>
      <div className={styles.termBar} aria-hidden="true">
        <i />
        <i />
        <i />
      </div>
      <pre>
        {/* 글자는 처음부터 다 넣어 두고 안 적힌 부분만 안 보이게 해서 높이가 흔들리지 않아요 */}
        {TERM.map((l, i) => {
          const n = done || i < pos.line ? l.text.length : i === pos.line ? pos.ch : 0;
          return (
            <span key={l.text} className={TERM_CLASS[l.kind]}>
              {l.text.slice(0, n)}
              {!done && i === pos.line && <span className={styles.cursor} />}
              <span className={styles.unseen}>{l.text.slice(n)}</span>
              {"\n"}
            </span>
          );
        })}
      </pre>
    </div>
  );
}

export function DevBand() {
  const view = useInView(0.3);
  return (
    <section ref={view.ref} id="dev" aria-labelledby="dev-title" className={styles.devBand}>
      <div className={styles.devInner}>
        <div>
          <span className={`${styles.mono} ${styles.dim}`}>개발자라면</span>
          <h2 id="dev-title" className={styles.h2}>
            코드로 쓰고 싶다면
          </h2>
          <p>우리 서버 없이 내 PC에서 돌아요. 문서와 결과가 우리 서버로 오지 않아요.</p>
          <dl className={styles.facts}>
            <div>
              <dt>AI 사용료만</dt>
              <dd>내 API 키</dd>
            </div>
            <div>
              <dt>오픈소스 (준비 중)</dt>
              <dd>MIT</dd>
            </div>
          </dl>
          <Link href="/developers" className={styles.pillLight}>
            개발자용 보기 <i>→</i>
          </Link>
        </div>
        <Terminal play={view.inView} still={view.still} />
      </div>
    </section>
  );
}

export function Start() {
  const view = useInView(0.3);
  return (
    <section ref={view.ref} {...flags(view)} aria-label="시작하기" className={styles.start}>
      <div className={styles.startPoint}>
        <span className={styles.mono}>Start here</span>
        <h2>
          <span>봇</span> <span>주소</span> <span>하나면</span>
          <br />
          <span>시작해요.</span>
        </h2>
      </div>
      <div className={styles.startWhite}>
        <div>
          <p className={styles.startLead}>검사할 챗봇이 있나요?</p>
          <p>
            주소와 문서를 올리면 질문을 만들어 바로 채점을 시작해요.{" "}
            <span className={styles.mk}>틀린 곳은 형광펜으로</span> 돌려드려요.
          </p>
          <ol className={styles.startRows}>
            {["봇 주소 넣기", "문서 올리기", "형광펜 리포트 받기"].map((t, i) => (
              <li key={t}>
                <span className={styles.mono}>0{i + 1}</span>
                {t}
              </li>
            ))}
          </ol>
        </div>
        <Link href="/login" className={styles.pillDark}>
          무료로 검사하기 <i>→</i>
        </Link>
      </div>
    </section>
  );
}

export function Footer() {
  return (
    <footer className={styles.footer}>
      <div className={styles.footGrid}>
        <div>
          <span className={styles.logo}>
            MARKER<span className={styles.arrow}>.</span>
          </span>
          <span className={`${styles.mono} ${styles.soft}`}>Proof, not opinion.</span>
        </div>
        <nav aria-label="바닥 메뉴">
          <span className={styles.footHead}>Menu</span>
          <a href="#about">소개</a>
          <Link href="/guide#how-it-works">작동 방식</Link>
          <Link href="/guide#usage">사용법</Link>
          <Link href="/guide#trust">검증 방식</Link>
          <Link href="/guide#pricing">요금</Link>
        </nav>
        <nav aria-label="검사 단계">
          <span className={styles.footHead}>Steps</span>
          <Link href="/login">A 봇 등록</Link>
          <Link href="/runs/latest">B 실시간 테스트</Link>
          <Link href="/reports">C 채점 리포트 · D 비교</Link>
        </nav>
        <div>
          <span className={styles.footHead}>Team</span>
          <span>Team MARKER · 5명</span>
        </div>
      </div>
      <div aria-hidden="true" className={styles.bigWord}>
        MARKER<span className={styles.arrow}>.</span>
      </div>
      <div className={styles.footBottom}>
        <span className={`${styles.mono} ${styles.soft}`}>© 2026 MARKER</span>
        <span className={`${styles.mono} ${styles.soft}`}>Chatbot Verification Agent</span>
      </div>
    </footer>
  );
}
