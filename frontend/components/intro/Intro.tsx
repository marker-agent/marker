"use client";
// 소개페이지 (시안 01_소개페이지/2_노트그리기버전).
// 메뉴 열기(useState)와 애니메이션(useEffect)이 있어서 브라우저에서 돌아야 해요 → 맨 위 "use client".
// 움직임 계산은 animation.ts에 따로 뒀어요. 이 파일은 "화면에 뭐가 있나"만 보면 돼요.
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import styles from "./Intro.module.css";
import { IntroDrawing, MarkerPen } from "./IntroDrawing";
import { drawIntro, drawScene, DUR, FLY, SCENE_MS } from "./animation";
import { Problem, Features, ReportPreview, Pricing, DevBand } from "./IntroSections";

// 채점 피드에 흘러갈 예시 (지어낸 것)
const FEED = [
  { bot: "구청 민원봇", topic: "여권 재발급 기간", result: "ok" },
  { bot: "은행 상담봇", topic: "해외 송금 한도", result: "wrong" },
  { bot: "쇼핑몰 봇", topic: "반품 기한", result: "ok" },
  { bot: "학사 안내봇", topic: "휴학 신청 기간", result: "partial" },
  { bot: "보험 약관봇", topic: "청구 기한", result: "wrong" },
  { bot: "통신사 봇", topic: "위약금 계산", result: "partial" },
  { bot: "병원 예약봇", topic: "토요일 진료", result: "ok" },
  { bot: "이민국 봇", topic: "검역 시간", result: "ok" },
];
const RESULT = {
  ok: { label: "맞음", className: "" },
  wrong: { label: "틀림", className: styles.chipWrong },
  partial: { label: "부분", className: styles.chipPartial },
};

// 첫 화면 숫자 5개 (인트로에서 그림 옆에서 세다가 제자리로 내려와요)
const FIGS = [
  { name: "판정 종류", to: 8 },
  { name: "질문 유형", to: 4 },
  { name: "시험하는 분야", to: 5 },
  { name: "재현율 기준 (이상)", to: 95, unit: "%" },
  { name: "정밀도 기준 (이상)", to: 70, unit: "%" },
];

const ANSWER_WORDS = [
  "진료받은",
  "날부터",
  "1년 안에",
  "청구하시면",
  "돼요.",
  "진단서와",
  "영수증을",
  "준비해",
  "주세요.",
];

// 애니메이션이 손댈 태그들의 이름. ref 하나씩 만들어요.
const REF_NAMES = [
  "draw",
  "left",
  "right",
  "band",
  "head",
  "feed",
  "fold",
  "h1",
  "hmark",
  "lead",
  "hruler",
  "hfigs",
  "rcap",
  "pen",
  "dot",
  "sec",
  "steps",
  "q",
  "alab",
  "ans",
  "mark",
  "note",
];

export default function Intro() {
  const [menuOpen, setMenuOpen] = useState(false);

  // R.h1.current = 제목 태그 … 처럼 이름으로 꺼내 쓰게 묶어요
  const refs = {};
  for (const name of REF_NAMES) refs[name] = useRef(null); // eslint-disable-line react-hooks/rules-of-hooks
  const R = refs as any;

  // 화면이 처음 뜰 때 한 번: 인트로 재생 + 교정 장면은 스크롤로 보이면 재생
  useEffect(() => {
    // 첫 화면 높이를 창 높이에 맞춰요
    const fit = () => {
      const vh = window.innerHeight || 0;
      R.fold.current.style.minHeight = vh > 560 && vh <= 1400 ? vh + "px" : "760px";
    };
    fit();
    window.addEventListener("resize", fit);

    let raf = 0;
    let io = null;
    let unskip = () => {};

    // "움직임 줄이기"를 켠 사람에게는 마지막 모습만 보여 줘요
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
      drawIntro(DUR, R);
      drawScene(1, R);
    } else {
      // 인트로: 매 프레임 t(ms)를 재서 drawIntro(t)로 그 순간의 모습을 칠해요
      let t0 = performance.now();
      // 클릭 · 키 · 스크롤하면 그림 부분을 건너뛰어요
      const EV = ["pointerdown", "keydown", "wheel", "touchstart"];
      const skip = () => {
        if (performance.now() - t0 < FLY[0]) t0 = performance.now() - FLY[0];
      };
      EV.forEach((e) => window.addEventListener(e, skip, { passive: true }));
      unskip = () => EV.forEach((e) => window.removeEventListener(e, skip));
      const tick = (now) => {
        const t = Math.min(DUR, now - t0);
        drawIntro(t, R);
        if (t < DUR) raf = requestAnimationFrame(tick);
        else unskip();
      };
      drawIntro(0, R);
      raf = requestAnimationFrame(tick);

      // 교정 장면: 화면에 35% 이상 보이면 한 번 재생
      drawScene(0, R);
      io = new IntersectionObserver(
        (entries) => {
          if (!entries.some((e) => e.isIntersecting)) return;
          io.disconnect();
          const s0 = performance.now();
          const step = (now) => {
            const p = Math.min(1, (now - s0) / SCENE_MS);
            drawScene(p, R);
            if (p < 1) requestAnimationFrame(step);
          };
          requestAnimationFrame(step);
        },
        { threshold: 0.35 },
      );
      io.observe(R.sec.current);
    }

    // 페이지를 떠날 때 정리 (안 하면 다른 페이지에서도 계속 돌아요)
    return () => {
      window.removeEventListener("resize", fit);
      cancelAnimationFrame(raf);
      unskip();
      io?.disconnect();
    };
  }, []);

  return (
    <div className={styles.page}>
      <div className={styles.frame}>
        {/* 왼쪽 메뉴 */}
        <aside aria-label="주 메뉴" className={`${styles.side} ${menuOpen ? styles.sideOpen : ""}`}>
          <div className={styles.sideInner}>
            <div className={styles.sideTop}>
              <Link href="/" className={styles.sideLogo}>
                MARKER<span className={styles.arrow}>.</span>
              </Link>
              <button
                className={styles.close}
                type="button"
                onClick={() => setMenuOpen(false)}
                aria-label="메뉴 닫기"
              />
            </div>
            <nav className={styles.sideNav}>
              <Link href="/" aria-current="page">
                소개
              </Link>
              <Link href="/bots">내 봇</Link>
              <Link href="/runs/3">실시간 테스트</Link>
              <Link href="/reports/7">채점 리포트</Link>
              <Link href="/compare?base=5&target=7">비교</Link>
            </nav>
          </div>
        </aside>

        <div className={styles.main}>
          <div ref={R.fold} className={styles.fold}>
            {/* 인트로: 약관 한 장을 교정지처럼 크게 그리고, 붙은 숫자가 제자리로 내려가며 첫 화면이 돼요 */}
            <IntroDrawing svgRef={R.draw} />
            <div ref={R.pen} aria-hidden="true" className={styles.pen}>
              <MarkerPen />
            </div>

            {/* 맨 위 띠 */}
            <div ref={R.band} className={styles.band}>
              <div className={styles.bandInner}>
                <span className={styles.mono}>Chatbot Verification Agent</span>
                <span className={`${styles.mono} ${styles.motto}`}>Proof, not opinion.</span>
              </div>
            </div>

            {/* 메뉴 */}
            <header ref={R.head} className={styles.head}>
              <div className={styles.headInner}>
                <span className={styles.brand}>
                  {!menuOpen && (
                    <>
                      <button
                        className={styles.tog}
                        type="button"
                        onClick={() => setMenuOpen(true)}
                        aria-expanded={menuOpen}
                        aria-label="메뉴 열기"
                      >
                        <span />
                        <span />
                      </button>
                      <span aria-hidden="true" className={styles.sep} />
                    </>
                  )}
                  <span className={styles.logo}>
                    MARKER
                    <span ref={R.dot} className={styles.logoDot}>
                      .
                    </span>
                  </span>
                </span>
                <nav aria-label="소개 메뉴" className={styles.topNav}>
                  <a href="#about">소개</a>
                  <a href="#work">하는 일</a>
                  <a href="#how">작동 방식</a>
                  <a href="#pricing">요금</a>
                  <Link href="/bots/new" className={styles.btnDark}>
                    봇 등록하기 <span className={styles.arrow}>→</span>
                  </Link>
                </nav>
              </div>
            </header>

            {/* 첫 화면: 열리면 한 번, 제목 → 형광펜 → 자 → 숫자 */}
            <section className={styles.hero}>
              <div className={styles.heroRow}>
                <div ref={R.left} className={styles.left}>
                  <span className={`${styles.mono} ${styles.eyebrow}`}>
                    <span className={styles.hl}>■</span>Proof, not opinion.
                  </span>
                  <h1 ref={R.h1} className={styles.h1}>
                    <span data-ln>챗봇이 틀린 답에</span>
                    <span data-ln>
                      <span ref={R.hmark} className={styles.hmark}>
                        형광펜
                      </span>
                      을 칩니다.
                    </span>
                  </h1>
                  <p ref={R.lead} className={styles.lead}>
                    MARKER가 챗봇에게 질문을 던지고, 답이 문서와 맞는지 근거를 들어 채점해요.
                  </p>
                  <div className={styles.ctaRow}>
                    <Link href="/bots" className={styles.ctaBig}>
                      무료로 검사하기 <span className={styles.arrow}>→</span>
                    </Link>
                    <a href="#how" className={styles.textLink}>
                      작동 방식 보기
                    </a>
                  </div>
                </div>

                <div ref={R.right} className={styles.right}>
                  <div
                    role="img"
                    aria-label="노트북으로 챗봇 답을 검토하는 사람"
                    className={styles.photoTall}
                  />
                  <div
                    role="img"
                    aria-label="약관 종이에 형광펜을 칠하는 손"
                    className={styles.photoSmall}
                  />
                  <div className={styles.miniCard}>
                    <div className={styles.miniTop}>
                      <span className={styles.mono}>Q12</span>
                      <span className={styles.badgeDark}>틀림</span>
                    </div>
                    <p>
                      진료받은 날부터 <span className={styles.mk}>1년 안에</span> 청구하시면 돼요.
                    </p>
                  </div>
                </div>
              </div>

              <div className={styles.figsWrap}>
                <p ref={R.rcap} className={styles.rcap}>
                  <span>
                    <b>매번 같은 자로 잽니다.</b> 버전이 바뀌어도 같은 질문, 같은 기준, 같은 근거로
                    채점해요.
                  </span>
                  <span className={styles.mono}>v1 → v2 → v3</span>
                </p>
                <div ref={R.hruler} aria-hidden="true" className={styles.ruler} />
                <dl ref={R.hfigs} className={styles.figs}>
                  {FIGS.map((fig) => (
                    <div key={fig.name} className={styles.fig}>
                      <dt>{fig.name}</dt>
                      <dd>
                        <span data-n={fig.to}>{fig.to}</span>
                        {fig.unit}
                      </dd>
                    </div>
                  ))}
                </dl>
              </div>
            </section>

            {/* 채점 피드: 같은 목록을 두 번 이어 붙여서 끊김 없이 흘러가요 */}
            <div ref={R.feed} aria-label="채점 피드 예시" className={styles.feed}>
              <span className={styles.feedLabel}>
                <span className={styles.feedDot} />
                채점 중
              </span>
              <div className={styles.feedTrack}>
                <div className={styles.run}>
                  {[...FEED, ...FEED].map((item, i) => (
                    <span key={i} className={styles.feedItem}>
                      <span className={styles.feedBot}>{item.bot}</span>
                      <span>{item.topic}</span>
                      <span className={`${styles.chip} ${RESULT[item.result].className}`}>
                        {RESULT[item.result].label}
                      </span>
                    </span>
                  ))}
                </div>
              </div>
            </div>
          </div>

          {/* 2. 문제 */}
          <Problem />

          {/* 3. 하는 일 (3단계) */}
          <section id="work" className={styles.work}>
            <div className={styles.blockInner}>
              <div className={styles.workTop}>
                <div>
                  <span className={`${styles.mono} ${styles.soft}`}>하는 일</span>
                  <h2 className={styles.h2}>
                    묻고, 다시 묻고,
                    <br />
                    근거로 채점해요
                  </h2>
                </div>
                <Link href="/bots/new" className={styles.btnLight}>
                  봇 등록하기 <span>→</span>
                </Link>
              </div>
              <div className={styles.workGrid}>
                <article className={styles.workCard}>
                  <div role="img" aria-label="메모지가 붙은 문서 더미" className={styles.photo5} />
                  <div className={styles.workText}>
                    <span className={`${styles.mono} ${styles.soft}`}>01</span>
                    <h3>봇 연결</h3>
                    <p>챗봇 주소를 넣고 연결을 시험해요. 근거가 될 문서도 같이 올려요.</p>
                  </div>
                </article>
                <article className={styles.workCardPoint}>
                  <div className={styles.workText}>
                    <span className={styles.mono}>02</span>
                    <h3>질문 · 되묻기</h3>
                    <p>
                      문서를 읽고 단답, 조건, 함정, 애매한 질문을 만들어 봇에게 물어요. 봇이
                      되물으면 조건을 알려 줘요.
                    </p>
                  </div>
                  <div role="img" aria-label="휴대폰 속 챗봇 대화" className={styles.photo6} />
                </article>
                <article className={styles.workCard}>
                  <div
                    role="img"
                    aria-label="형광펜이 칠해진 인쇄 리포트"
                    className={styles.photo7}
                  />
                  <div className={styles.workText}>
                    <span className={`${styles.mono} ${styles.soft}`}>03</span>
                    <h3>채점 · 리포트</h3>
                    <p>문서에서 근거를 찾아 맞음, 부분, 틀림을 매기고 틀린 곳에 형광펜을 칠해요.</p>
                  </div>
                </article>
              </div>
            </div>
          </section>

          {/* 교정 장면: 스크롤하면 한 단계씩 */}
          <section ref={R.sec} id="how" aria-label="교정 과정" className={styles.scene}>
            <div className={styles.sceneInner}>
              <ol ref={R.steps} className={styles.steps}>
                <li>
                  <span className={styles.mono}>01 묻기</span>
                  <span className={styles.stepText}>문서로 질문을 만들어 던져요</span>
                </li>
                <li>
                  <span className={styles.mono}>02 듣기</span>
                  <span className={styles.stepText}>봇의 답을 그대로 받아 적어요</span>
                </li>
                <li>
                  <span className={styles.mono}>03 칠하기</span>
                  <span className={styles.stepText}>틀린 곳에 형광펜을 칠해요</span>
                </li>
                <li>
                  <span className={styles.mono}>04 근거</span>
                  <span className={styles.stepText}>문서에는 뭐라고 적혔는지 옆에 써요</span>
                </li>
              </ol>

              <div className={styles.paper}>
                <div className={styles.paperMain}>
                  <div ref={R.q}>
                    <span className={`${styles.mono} ${styles.gray}`}>MARKER 질문 · Q12</span>
                    <p className={styles.question}>실손보험 청구는 언제까지 해야 하나요?</p>
                  </div>
                  <div>
                    <span ref={R.alab} className={`${styles.mono} ${styles.gray}`}>
                      봇 답
                    </span>
                    <p ref={R.ans} className={styles.answer}>
                      {ANSWER_WORDS.map((word, i) => (
                        <span key={i}>
                          <span data-w>
                            {word === "1년 안에" ? (
                              <span ref={R.mark} className={styles.mark}>
                                {word}
                              </span>
                            ) : (
                              word
                            )}
                          </span>{" "}
                        </span>
                      ))}
                    </p>
                  </div>
                </div>
                <aside ref={R.note} aria-label="여백 메모" className={styles.note}>
                  <span className={styles.mono}>여백 메모</span>
                  <span className={styles.badgeDark}>틀림</span>
                  <p>
                    문서에는 청구권이 <b>3년</b>이라고 적혀 있어요.
                  </p>
                  <span className={`${styles.mono} ${styles.gray}`}>
                    실손의료보험 약관.pdf · 12쪽
                  </span>
                </aside>
              </div>
            </div>
          </section>

          {/* 소개 */}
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
                      Jev가 먼저 고르고,
                      <br />
                      애매하면 <span className={styles.arrow}>LLM</span>이 다시 봐요.
                    </p>
                  </div>
                </div>
                <div className={styles.aboutText}>
                  <p>
                    사람이 정답을 붙여 둔 시험지로 MARKER 자신을 먼저 채점해요. 재현율 95%, 정밀도
                    70% 기준을 넘기지 못하면 채점기를 바꾸지 않아요. 그래서 MARKER가 매긴 점수는
                    근거와 함께 믿을 수 있어요.
                  </p>
                  <a href="#how" className={styles.btnLine}>
                    작동 방식 보기 <span>→</span>
                  </a>
                </div>
              </div>
            </div>
          </section>

          {/* 4~7. 핵심 세 가지 · 리포트 미리보기 · 요금 · 개발자용 안내 */}
          <Features />
          <ReportPreview />
          <Pricing />
          <DevBand />

          {/* 끝: 시작 권유 */}
          <section aria-label="시작하기" className={styles.start}>
            <div className={styles.startPoint}>
              <span className={styles.mono}>Start here</span>
              <h2>
                봇 주소 하나면
                <br />
                시작해요.
              </h2>
            </div>
            <div className={styles.startWhite}>
              <div>
                <p>검사할 챗봇이 있나요?</p>
                <p>
                  주소와 문서를 올리면 질문을 만들어 바로 채점을 시작해요. 틀린 곳은 형광펜으로
                  돌려드려요.
                </p>
              </div>
              <Link href="/bots" className={styles.ctaHuge}>
                무료로 검사하기 <span className={styles.arrow}>→</span>
              </Link>
            </div>
          </section>

          {/* 바닥글 */}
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
                <a href="#how">작동 방식</a>
                <a href="#about">소개</a>
                <a href="#work">하는 일</a>
                <a href="#pricing">요금</a>
                <Link href="/developers">개발자용</Link>
              </nav>
              <nav aria-label="검사 단계">
                <span className={styles.footHead}>Steps</span>
                <Link href="/bots/new">A 봇 등록</Link>
                <Link href="/runs/3">B 실시간 테스트</Link>
                <Link href="/reports/7">C 채점 리포트 · D 비교</Link>
              </nav>
              <div>
                <span className={styles.footHead}>Team</span>
                <span>Team MARKER · 5명</span>
                <span className={styles.soft}>솔트룩스 AI캠퍼스 부트캠프 최종 프로젝트</span>
                <a href="https://github.com/marker-agent/marker" className={styles.footLink}>
                  GitHub
                </a>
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
        </div>
      </div>
    </div>
  );
}
