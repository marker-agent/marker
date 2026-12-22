"use client";
// 소개페이지 (최근 시안 index.html).
// 인트로 애니메이션(useEffect)이 있어서 브라우저에서 돌아야 해요 → 맨 위 "use client".
// 움직임 계산은 animation.ts에, 아래쪽 칸들은 IntroSections.tsx에 따로 뒀어요.
import { useEffect, useRef } from "react";
import Link from "next/link";
import styles from "./Intro.module.css";
import { IntroDrawing, MarkerPen } from "./IntroDrawing";
import { drawIntro, drawScene, DUR, FLY, SCENE_MS } from "./animation";
import { introSeen, markIntroSeen } from "./useInView";
import HeroNotes from "./HeroNotes";
import { About, Work, Pricing, DevBand, Start, Footer } from "./IntroSections";

// 첫 화면 숫자 4개 (인트로에서 그림 옆에서 세다가 제자리로 내려와요)
const FIGS = [
  { name: "판정 종류", to: 8, icon: "/img/icon-verdict.png" },
  { name: "질문 유형", to: 4, icon: "/img/icon-question.png" },
  { name: "틀린 답 잡기 기준", to: 95, unit: "%", icon: "/img/icon-recall.png" },
  { name: "맞게 짚기 기준", to: 70, unit: "%", icon: "/img/icon-precision.png" },
];

const STEPS = [
  { no: "01 묻기", text: "문서로 질문을 만들어 던져요" },
  { no: "02 듣기", text: "봇의 답을 그대로 받아 적어요" },
  { no: "03 칠하기", text: "틀린 곳에 형광펜을 칠해요" },
  { no: "04 근거", text: "문서에는 뭐라고 적혔는지 옆에 써요" },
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
  "veil",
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
  "hfigs",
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
    let sceneRaf = 0;
    let io = null;
    let unskip = () => {};

    if (introSeen()) {
      // 이미 봤거나 "움직임 줄이기"를 켠 사람에게는 마지막 모습만 보여 줘요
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
        const t = Math.max(0, Math.min(DUR, now - t0));
        drawIntro(t, R);
        if (t > 500) markIntroSeen(); // 같은 탭에서는 한 번만 재생
        if (t < DUR) raf = requestAnimationFrame(tick);
        else unskip();
      };
      drawIntro(0, R);
      raf = requestAnimationFrame(tick);

      if (window.innerHeight > 1400) {
        // 창이 아주 길면 교정 장면이 처음부터 같이 보여서 완성된 모습으로 둬요
        drawScene(1, R);
      } else {
        // 교정 장면: 화면에 35% 이상 보이면 한 번 재생
        drawScene(0, R);
        io = new IntersectionObserver(
          (entries) => {
            if (!entries.some((e) => e.isIntersecting)) return;
            io.disconnect();
            const s0 = performance.now();
            const step = (now) => {
              const p = Math.max(0, Math.min(1, (now - s0) / SCENE_MS));
              drawScene(p, R);
              if (p < 1) sceneRaf = requestAnimationFrame(step);
            };
            sceneRaf = requestAnimationFrame(step);
          },
          { threshold: 0.35 },
        );
        io.observe(R.sec.current);
      }
    }

    // 페이지를 떠날 때 정리 (안 하면 다른 페이지에서도 계속 돌아요)
    return () => {
      window.removeEventListener("resize", fit);
      cancelAnimationFrame(raf);
      cancelAnimationFrame(sceneRaf);
      unskip();
      io?.disconnect();
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className={styles.page}>
      <div ref={R.fold} className={styles.fold}>
        {/* 배경 글자가 없는 종이. 그림이 끝나면 걷히면서 뒤 배경이 드러나요 */}
        <div ref={R.veil} aria-hidden="true" className={styles.veil} />
        {/* 인트로: 약관 한 장을 교정지처럼 크게 그리고, 붙은 숫자가 제자리로 내려가며 첫 화면이 돼요 */}
        <IntroDrawing svgRef={R.draw} />
        <div ref={R.pen} aria-hidden="true" className={styles.pen}>
          <MarkerPen />
        </div>

        {/* 맨 위 띠 */}
        <div ref={R.band} className={styles.band}>
          <div className={styles.bandInner}>
            <span className={styles.mono}>Chatbot Verification Agent</span>
            <Link href="/developers" className={styles.devLink}>
              <span aria-hidden="true">&gt;_</span>For developers
            </Link>
          </div>
        </div>

        {/* 메뉴 */}
        <header ref={R.head} className={styles.head}>
          <div className={styles.headInner}>
            <span className={styles.logo}>
              MARKER
              <span ref={R.dot} className={styles.logoDot}>
                .
              </span>
            </span>
            <nav aria-label="소개 메뉴" className={styles.topNav}>
              <Link href="/guide#how-it-works">작동 방식</Link>
              <Link href="/guide#usage">사용법</Link>
              <Link href="/guide#trust">검증 방식</Link>
              <Link href="/guide#pricing">요금</Link>
              <Link href="/login" className={styles.login}>
                로그인
              </Link>
              <Link href="/login" className={styles.register}>
                봇 등록하기 <span className={styles.arrow}>→</span>
              </Link>
            </nav>
          </div>
        </header>

        {/* 첫 화면: 열리면 한 번, 제목 → 형광펜 → 숫자 */}
        <main className={styles.hero}>
          <div className={styles.heroRow}>
            <div ref={R.left} className={styles.left}>
              <span className={`${styles.mono} ${styles.eyebrow}`}>
                <span className={styles.hl}>■</span>Proof, not opinion.
              </span>
              <h1 ref={R.h1} className={styles.h1}>
                <span data-ln>챗봇이 틀린 답에</span>{" "}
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
                <Link href="/login" className={styles.pillDark}>
                  무료로 검사하기 <i>→</i>
                </Link>
                <Link href="/guide#how-it-works" className={styles.pillWhite}>
                  <i aria-hidden="true">▶</i>작동 방식 보기
                </Link>
              </div>
            </div>
            <div ref={R.right} className={styles.right}>
              <HeroNotes />
            </div>
          </div>

          <div className={styles.figsWrap}>
            <dl ref={R.hfigs} className={styles.sbar}>
              {FIGS.map((fig) => (
                <div key={fig.name}>
                  <span data-ic className={styles.ic} aria-hidden="true">
                    <img src={fig.icon} alt="" width={20} height={20} />
                  </span>
                  <span className={styles.fig}>
                    <dt>{fig.name}</dt>
                    <dd>
                      <span data-n={fig.to}>{fig.to}</span>
                      {fig.unit}
                    </dd>
                  </span>
                </div>
              ))}
            </dl>
          </div>
        </main>

        {/* 첫 화면과 다음 칸 사이의 얇은 형광 줄 */}
        <div ref={R.feed} aria-hidden="true" className={styles.limeLine} />
      </div>

      {/* 교정 장면: 스크롤하면 한 단계씩 */}
      <section ref={R.sec} id="how" aria-label="교정 과정" className={styles.scene}>
        <div className={styles.sceneInner}>
          <ol ref={R.steps} className={styles.steps}>
            {STEPS.map((s) => (
              <li key={s.no}>
                <span className={styles.mono}>{s.no}</span>
                <span className={styles.stepText}>{s.text}</span>
              </li>
            ))}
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
              <span className={`${styles.mono} ${styles.gray}`}>실손의료보험 약관.pdf · 12쪽</span>
            </aside>
          </div>
        </div>
      </section>

      <About />
      <Work />
      <Pricing />
      <DevBand />
      <Start />
      <Footer />
    </div>
  );
}
