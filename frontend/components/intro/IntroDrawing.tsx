// 소개페이지 인트로 그림 (최근 시안 그대로).
// 그림 자체는 움직이지 않아요. data-draw="시작,끝"(ms)은 선이 그려지는 시간, data-fade는 나타나는 시간,
// data-stamp는 도장이 찍히는 시각이에요. 실제로 움직이는 건 animation.ts가 해요.
// 그림 속 색은 SVG 속성이라 CSS 변수를 못 써서 hex로 적었어요.

export function IntroDrawing({ svgRef }) {
  return (
    <svg
      ref={svgRef}
      aria-hidden="true"
      viewBox="0 0 1360 760"
      style={{
        position: "absolute",
        inset: 0,
        margin: "auto",
        width: "72%",
        height: "72%",
        zIndex: 2,
        opacity: 0,
        pointerEvents: "none",
        transformOrigin: "50% 45%",
      }}
    >
      <line
        data-draw="0,500"
        x1="250"
        y1="44"
        x2="1110"
        y2="44"
        stroke="#8F8C85"
        strokeWidth="1"
        opacity="0.55"
      />
      <line
        data-draw="60,560"
        x1="250"
        y1="684"
        x2="1110"
        y2="684"
        stroke="#8F8C85"
        strokeWidth="1"
        opacity="0.55"
      />
      <line
        data-draw="120,620"
        x1="430"
        y1="8"
        x2="430"
        y2="744"
        stroke="#8F8C85"
        strokeWidth="1"
        opacity="0.55"
      />
      <line
        data-draw="180,680"
        x1="930"
        y1="8"
        x2="930"
        y2="744"
        stroke="#8F8C85"
        strokeWidth="1"
        opacity="0.55"
      />
      <rect
        data-draw="150,800"
        x="448"
        y="62"
        width="500"
        height="640"
        rx="20"
        fill="none"
        stroke="#8F8C85"
        strokeWidth="2"
      />
      <rect data-fade="500,900" x="430" y="44" width="500" height="640" rx="20" fill="#FBFAF7" />
      <line
        data-draw="1500,1850"
        x1="470"
        y1="352"
        x2="810"
        y2="352"
        stroke="#C6F432"
        strokeWidth="18"
      />
      <rect
        data-draw="0,700"
        x="430"
        y="44"
        width="500"
        height="640"
        rx="20"
        fill="none"
        stroke="#141414"
        strokeWidth="2.5"
      />
      <line
        data-draw="300,700"
        x1="480"
        y1="122"
        x2="720"
        y2="122"
        stroke="#141414"
        strokeWidth="18"
        strokeLinecap="round"
      />
      <text
        data-fade="150,500"
        x="430"
        y="28"
        style={{ fontFamily: "var(--font-mono)" }}
        fontSize="20"
        fill="#141414"
        letterSpacing="0.6"
      >
        약관 · 12쪽
      </text>
      <line
        data-draw="500,800"
        x1="480"
        y1="200"
        x2="840"
        y2="200"
        stroke="#8F8C85"
        strokeWidth="11"
        strokeLinecap="round"
      />
      <line
        data-draw="570,870"
        x1="480"
        y1="248"
        x2="790"
        y2="248"
        stroke="#8F8C85"
        strokeWidth="11"
        strokeLinecap="round"
      />
      <line
        data-draw="640,940"
        x1="480"
        y1="296"
        x2="820"
        y2="296"
        stroke="#8F8C85"
        strokeWidth="11"
        strokeLinecap="round"
      />
      <line
        data-draw="710,1010"
        x1="480"
        y1="344"
        x2="800"
        y2="344"
        stroke="#8F8C85"
        strokeWidth="11"
        strokeLinecap="round"
      />
      <line
        data-draw="780,1080"
        x1="480"
        y1="392"
        x2="730"
        y2="392"
        stroke="#8F8C85"
        strokeWidth="11"
        strokeLinecap="round"
      />
      <line
        data-draw="850,1150"
        x1="480"
        y1="440"
        x2="840"
        y2="440"
        stroke="#8F8C85"
        strokeWidth="11"
        strokeLinecap="round"
      />
      <line
        data-draw="920,1220"
        x1="480"
        y1="488"
        x2="780"
        y2="488"
        stroke="#8F8C85"
        strokeWidth="11"
        strokeLinecap="round"
      />
      <line
        data-draw="990,1290"
        x1="480"
        y1="536"
        x2="820"
        y2="536"
        stroke="#8F8C85"
        strokeWidth="11"
        strokeLinecap="round"
      />
      <line
        data-draw="1060,1360"
        x1="480"
        y1="584"
        x2="800"
        y2="584"
        stroke="#8F8C85"
        strokeWidth="11"
        strokeLinecap="round"
      />
      <line
        data-draw="1130,1430"
        x1="480"
        y1="632"
        x2="690"
        y2="632"
        stroke="#8F8C85"
        strokeWidth="11"
        strokeLinecap="round"
      />
      <path data-draw="300,600" d="M418 10 V32 H396" fill="none" stroke="#141414" strokeWidth="2" />
      <path data-draw="300,600" d="M942 10 V32 H964" fill="none" stroke="#141414" strokeWidth="2" />
      <path
        data-draw="300,600"
        d="M418 718 V696 H396"
        fill="none"
        stroke="#141414"
        strokeWidth="2"
      />
      <path
        data-draw="300,600"
        d="M942 718 V696 H964"
        fill="none"
        stroke="#141414"
        strokeWidth="2"
      />
      <path
        data-draw="2700,3050"
        d="M480 554 q 10 -9 20 0 t 20 0 q 10 -9 20 0 t 20 0 q 10 -9 20 0 t 20 0 q 10 -9 20 0 t 20 0 q 10 -9 20 0 t 20 0 q 10 -9 20 0 t 20 0 q 10 -9 20 0 t 20 0 q 10 -9 20 0 t 20 0"
        fill="none"
        stroke="#141414"
        strokeWidth="2.5"
        strokeLinecap="round"
      />
      <g
        data-stamp="3100"
        style={{ transformBox: "fill-box", transformOrigin: "center", opacity: 0 }}
      >
        <circle cx="856" cy="622" r="44" fill="#C6F432" />
        <circle cx="856" cy="622" r="42" fill="none" stroke="#141414" strokeWidth="2.5" />
        <circle cx="856" cy="622" r="34" fill="none" stroke="#141414" strokeWidth="1.2" />
        <text
          x="856"
          y="629"
          textAnchor="middle"
          style={{ fontFamily: "var(--font-sans)" }}
          fontSize="20"
          fontWeight="700"
          fill="#141414"
        >
          검사
        </text>
      </g>
      <path
        data-draw="800,1200"
        d="M1010 54 H1230 Q1250 54 1250 74 V126 Q1250 146 1230 146 H1040 L1000 176 L1012 146 Q990 146 990 126 V74 Q990 54 1010 54 Z"
        fill="none"
        stroke="#141414"
        strokeWidth="2.5"
        strokeLinejoin="round"
      />
      <text
        data-fade="1050,1350"
        x="1012"
        y="92"
        style={{ fontFamily: "var(--font-mono)" }}
        fontSize="18"
        fill="#141414"
      >
        Q12
      </text>
      <text
        data-fade="1150,1450"
        x="1012"
        y="126"
        style={{ fontFamily: "var(--font-sans)" }}
        fontSize="22"
        fontWeight="600"
        fill="#141414"
      >
        청구 기한이 언제예요?
      </text>
      <ellipse
        data-draw="1800,2150"
        cx="640"
        cy="344"
        rx="200"
        ry="40"
        fill="none"
        stroke="#141414"
        strokeWidth="3"
      />
      <g data-fade="2050,2300">
        <rect x="580" y="262" width="124" height="36" rx="18" fill="#141414" />
        <text
          x="642"
          y="287"
          textAnchor="middle"
          style={{ fontFamily: "var(--font-sans)" }}
          fontSize="19"
          fontWeight="700"
          fill="#FFFFFF"
        >
          Q12 틀림
        </text>
      </g>
      <circle data-fade="1200,1350" cx="472" cy="248" r="7" fill="#141414" />
      <line
        data-draw="1200,1500"
        x1="462"
        y1="248"
        x2="360"
        y2="248"
        stroke="#141414"
        strokeWidth="2.5"
      />
      <circle data-fade="1450,1600" cx="472" cy="440" r="7" fill="#141414" />
      <line
        data-draw="1450,1750"
        x1="462"
        y1="440"
        x2="360"
        y2="440"
        stroke="#141414"
        strokeWidth="2.5"
      />
      <circle data-fade="1700,1850" cx="472" cy="584" r="7" fill="#141414" />
      <line
        data-draw="1700,2000"
        x1="462"
        y1="584"
        x2="360"
        y2="584"
        stroke="#141414"
        strokeWidth="2.5"
      />
      <path
        data-draw="2150,2450"
        d="M836 330 C 890 280, 920 250, 960 250"
        fill="none"
        stroke="#141414"
        strokeWidth="2.5"
      />
      <path
        data-draw="2300,2600"
        d="M836 360 C 890 420, 920 470, 960 470"
        fill="none"
        stroke="#141414"
        strokeWidth="2.5"
      />
    </svg>
  );
}

// 인트로에서 날아다니는 마커 펜
export function MarkerPen() {
  return (
    <svg
      width="150"
      height="40"
      viewBox="0 0 150 40"
      style={{
        position: "absolute",
        left: 0,
        top: -20,
        transformOrigin: "0 20px",
        transform: "rotate(-38deg)",
        overflow: "visible",
      }}
    >
      <polygon
        points="0,13 13,8 13,32 0,27"
        fill="#C6F432"
        stroke="#141414"
        strokeWidth="1.5"
        strokeLinejoin="round"
      />
      <rect x="13" y="9" width="12" height="22" fill="#3A3A35" />
      <rect x="25" y="5" width="96" height="30" rx="6" fill="#141414" />
      <text
        x="38"
        y="25"
        style={{ fontFamily: "var(--font-sans)" }}
        fontSize="12"
        fontWeight="600"
        letterSpacing="1"
        fill="#EDEBE5"
      >
        MARKER
      </text>
      <rect x="102" y="5" width="6" height="30" fill="#C6F432" />
      <rect x="118" y="7" width="28" height="26" rx="8" fill="#141414" />
    </svg>
  );
}
