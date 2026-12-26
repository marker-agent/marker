// 소개페이지 움직임 계산. 시안(index.html)의 스크립트를 React 밖으로 그대로 옮겼어요.
// 생각하는 법: "t밀리초일 때 화면이 어떤 모양인가"를 매번 새로 계산해서 칠해요 (한 프레임 = 한 장).
// R은 Intro.tsx가 넘겨주는 ref 묶음이에요 (R.h1.current = 제목 태그).

const clamp01 = (x) => (x < 0 ? 0 : x > 1 ? 1 : x);
// 지금 시각 p가 a~b 구간의 몇 %인지 (0~1)
const seg = (p, a, b) => clamp01((p - a) / (b - a));
const easeOut = (u) => 1 - Math.pow(1 - u, 3);
const ease2 = (u) => (u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2);

// 인트로 시간표 (ms): 그리기 → 숫자 → 날아가 첫 화면
export const DUR = 6500;
const BIG = 1.1;
export const FLY = [3800, 5200];
const C0 = 4300;
export const SCENE_MS = 2200;
const STEP = [0, 0.2, 0.5, 0.72];

// 숫자 칸(판정 · 유형 · 틀린 답 잡기 · 맞게 짚기) → 그림 속 자리
const CALL = [
  { box: 1, side: "L", x: 348, y: 248, cnt: [1450, 1900] },
  { box: 0, side: "L", x: 348, y: 440, cnt: [1700, 2150] },
  { box: 2, side: "R", x: 972, y: 250, cnt: [2400, 2850] },
  { box: 3, side: "R", x: 972, y: 470, cnt: [2550, 3000] },
];

// 인트로 한 프레임: 그림 그리기 → 숫자 세기 → 숫자가 제자리로 → 제목·사진 등장
export function drawIntro(t, R) {
  const sv = R.draw.current;
  if (!sv || !R.h1.current) return;

  // 선 그리기: 점선 간격을 선 길이만큼 두고, 그 시작점을 밀어서 "그려지는 것처럼" 보여요
  sv.querySelectorAll("[data-draw]").forEach((el) => {
    if (el._L === undefined) {
      el._L = el.getTotalLength();
      el.style.strokeDasharray = el._L;
    }
    const [a, b] = el.dataset.draw.split(",").map(Number);
    el.style.strokeDashoffset = el._L * (1 - easeOut(seg(t, a, b)));
  });
  sv.querySelectorAll("[data-fade]").forEach((el) => {
    const [a, b] = el.dataset.fade.split(",").map(Number);
    el.style.opacity = easeOut(seg(t, a, b));
  });

  const out = ease2(seg(t, FLY[0] - 100, FLY[0] + 1000));
  // 도장: 크게 들렸다가 쾅 → 종이가 흔들림
  const st = sv.querySelector("[data-stamp]");
  let sh = 0;
  if (st) {
    const T = +st.dataset.stamp;
    const u = seg(t, T, T + 170);
    const k = seg(t, T + 170, T + 520);
    const sc = u < 1 ? 2.8 - 1.8 * u * u : 1 + 0.07 * Math.sin(Math.PI * k) * (1 - k);
    st.style.opacity = u > 0 ? Math.min(1, u * 2.5) : 0;
    st.style.transform = `rotate(-12deg) scale(${sc})`;
    if (u >= 1 && k < 1) sh = 8 * (1 - k) * Math.sin(k * 40);
  }
  sv.style.opacity = 1 - out;
  sv.style.transform = `translate(${sh}px, ${sh * 0.6}px) scale(${1 - 0.04 * out})`;
  sv.style.display = t >= DUR ? "none" : "";

  // 숫자: 그림 옆에서 세고, 시간이 되면 제자리로 내려가요
  const f = ease2(seg(t, FLY[0], FLY[1]));
  const ctm = sv.getScreenCTM();
  const boxes = [...R.hfigs.current.children];
  CALL.forEach((c) => {
    const box = boxes[c.box];
    if (!box) return;
    const n = box.querySelector("[data-n]");
    const dd = box.querySelector("[data-num]");
    const dt = box.querySelector("[data-name]");
    n.textContent = Math.round(+n.dataset.n * easeOut(seg(t, c.cnt[0], c.cnt[1])));
    box.style.opacity = t >= FLY[0] ? 1 : easeOut(seg(t, c.cnt[0], c.cnt[0] + 200));
    const r = box.getBoundingClientRect();
    const nx = r.left - (box._dx || 0);
    const ny = r.top - (box._dy || 0);
    if ((t < FLY[0] || box._fx === undefined) && ctm) {
      const P = new DOMPoint(c.x, c.y).matrixTransform(ctm);
      // 화살표 끝에 숫자가 오도록 동그란 아이콘 자리까지 셈에 넣어요
      const ic = box.querySelector("[data-ic]");
      const cl = ic.offsetLeft;
      const w = ic.offsetWidth + 12 + Math.max(dd.offsetWidth, dt.offsetWidth);
      box._fx = (c.side === "L" ? P.x - 14 - (cl + w) * BIG : P.x + 14 - cl * BIG) - nx;
      box._fy = P.y - (box.offsetHeight * BIG) / 2 - ny;
    }
    box._dx = (box._fx || 0) * (1 - f);
    box._dy = (box._fy || 0) * (1 - f);
    box.style.color = f < 0.6 ? "#141414" : ""; // 종이 위에서는 검정, 검은 막대 위에서는 흰색
    box.style.transformOrigin = "0 0";
    box.style.transform =
      f >= 1 ? "none" : `translate(${box._dx}px, ${box._dy}px) scale(${1 + (BIG - 1) * (1 - f)})`;
  });

  R.hfigs.current.style.background = `rgba(20, 20, 20, ${ease2(seg(t, FLY[1] - 700, FLY[1]))})`;
  // 배경: 그림이 끝나고 첫 화면이 나올 때 드러나요
  R.veil.current.style.opacity = 1 - easeOut(seg(t, C0, C0 + 1400));

  // 첫 화면 글 · 메모
  R.left.current.style.opacity = easeOut(seg(t, C0, C0 + 800));
  R.h1.current.querySelectorAll("[data-ln]").forEach((ln, i) => {
    const k = easeOut(seg(t, C0 + i * 160, C0 + 900 + i * 160));
    Object.assign(ln.style, { opacity: k, transform: `translateY(${(1 - k) * 16}px)` });
  });
  const la = easeOut(seg(t, C0 + 400, C0 + 1200));
  Object.assign(R.lead.current.style, { opacity: la, transform: `translateY(${(1 - la) * 12}px)` });
  R.hmark.current.style.backgroundSize = `${ease2(seg(t, C0 + 900, C0 + 1500)) * 100}% 46%`;
  const rc = easeOut(seg(t, C0 + 200, C0 + 1200));
  Object.assign(R.right.current.style, {
    opacity: rc,
    transform: `translateY(${(1 - rc) * 24}px)`,
  });

  // 맨 위 띠·메뉴 · 형광 줄도 그림이 끝날 때 같이
  const nv = ease2(seg(t, C0 + 500, C0 + 1900));
  R.band.current.style.background = `rgba(20, 20, 20, ${nv})`;
  R.head.current.style.background = `rgba(255, 255, 255, ${nv})`;
  [R.band, R.head].forEach((r) =>
    [...r.current.children].forEach((ch) =>
      Object.assign(ch.style, {
        opacity: nv,
        transform: nv >= 1 ? "none" : `translateY(${(1 - nv) * -14}px)`,
      }),
    ),
  );
  [R.band, R.head].forEach((r) => {
    r.current.style.pointerEvents = nv > 0.9 ? "" : "none";
  });
  drawPen(t, ctm, R);
  const fd = easeOut(seg(t, C0 + 1100, C0 + 2000));
  Object.assign(R.feed.current.style, {
    opacity: fd,
    transform: fd >= 1 ? "none" : `translateY(${(1 - fd) * 14}px)`,
  });
}

// 마커 펜: 그림 속 줄을 칠함 → 잠깐 쉼 → 제목으로 날아가 '형광펜'을 칠함 → 로고의 체크로 들어감
function drawPen(t, ctm, R) {
  const pen = R.pen.current;
  const fold = R.fold.current;
  if (!pen || !fold) return;
  if (t >= DUR || !ctm) {
    pen.style.display = "none";
    return;
  }
  const fr = fold.getBoundingClientRect();
  const sp = (x, y) => {
    const P = new DOMPoint(x, y).matrixTransform(ctm);
    return [P.x - fr.left, P.y - fr.top];
  };
  const mr = R.hmark.current.getBoundingClientRect();
  const cr = R.check.current.getBoundingClientRect();
  const m0 = [mr.left - fr.left + 4, mr.top - fr.top + mr.height * 0.8];
  const m1 = [mr.right - fr.left - 4, m0[1]];
  const check = [cr.left - fr.left + cr.width * 0.4, cr.top - fr.top + cr.height * 0.8];
  const lerp = (a, b, u) => [a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u];
  const rest = sp(830, 336);
  let pos;
  let op = 1;
  let sc = 1;
  if (t < 1500) {
    const u = easeOut(seg(t, 1300, 1500));
    pos = sp(470, 352 - 30 * (1 - u));
    op = u;
  } else if (t < 1850) pos = sp(470 + 340 * ease2(seg(t, 1500, 1850)), 352);
  else if (t < FLY[0]) pos = lerp(sp(810, 352), rest, easeOut(seg(t, 1850, 2150)));
  else if (t < C0 + 900) pos = lerp(rest, m0, ease2(seg(t, FLY[0], C0 + 900)));
  else if (t < C0 + 1500) pos = lerp(m0, m1, ease2(seg(t, C0 + 900, C0 + 1500)));
  else {
    const u = ease2(seg(t, C0 + 1500, DUR));
    pos = lerp(m1, check, u);
    sc = 1 - 0.85 * u;
    op = 1 - seg(t, DUR - 250, DUR);
  }
  pen.style.display = "";
  pen.style.opacity = op;
  pen.style.transform = `translate(${pos[0]}px, ${pos[1]}px) scale(${sc})`;
}

// 교정 장면 (스크롤하면 한 번): 질문 → 봇 답 → 형광펜 → 여백 메모. p는 0~1
export function drawScene(p, R) {
  if (!R.sec.current) return;
  const qa = easeOut(seg(p, 0, 0.12));
  Object.assign(R.q.current.style, { opacity: qa, transform: `translateY(${(1 - qa) * 16}px)` });
  const words = R.ans.current.querySelectorAll("[data-w]");
  const wa = seg(p, 0.18, 0.46);
  R.alab.current.style.opacity = wa > 0 ? 1 : 0;
  words.forEach((w, i) => {
    w.style.opacity = clamp01(wa * words.length - i);
  });
  R.mark.current.style.backgroundSize = `${easeOut(seg(p, 0.5, 0.68)) * 100}% 48%`;
  const na = easeOut(seg(p, 0.72, 0.9));
  Object.assign(R.note.current.style, { opacity: na, transform: `translateX(${(1 - na) * 40}px)` });
  let on = 0;
  STEP.forEach((s, i) => {
    if (p >= s) on = i;
  });
  [...R.steps.current.children].forEach((li, i) => {
    li.style.opacity = p >= 1 || i === on ? 1 : 0.32;
  });
}
