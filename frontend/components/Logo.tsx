// MARKER 로고: 형광펜 그림 + K의 위쪽 획이 체크 표시인 글자 + 형광펜을 칠한 점.
// 크기는 둘러싼 글자 크기(font-size)를 따라가고, 글자색은 그 자리의 color를 써요.
// 어두운 바탕에서는 onDark로 체크를 형광색으로 바꾸고, 점은 형광 칸 없이 형광 네모만 둬요. 글자만 필요하면 wordOnly.
import type { Ref } from "react";
import styles from "./Logo.module.css";

const LETTERS =
  "M0 710V0H203L384 517L564 0H767V710H615V250L448 708H318L152 250V710H0ZM838 710 1094 0H1274L1530 710H1372L1320 559H1047L995 710H838ZM1090 434H1278L1184 160L1090 434ZM1601 710V0H1912Q1990 0 2047 26Q2104 52 2136 100Q2167 147 2167 212Q2167 277 2132 322Q2098 367 2042 384Q2147 399 2156 506L2174 710H2019L2006 530Q2003 489 1980 470Q1958 450 1904 450H1753V710H1601ZM1753 323H1895Q1950 323 1980 298Q2011 272 2011 225Q2011 177 1980 152Q1949 128 1890 128H1753V323ZM2270 0H2420V710H2270V0ZM2584 539 2670 404 2874 710H2698L2584 539ZM2946 710V0H3440V128H3098V291H3428V417H3098V582H3448V710H2946ZM3546 710V0H3857Q3935 0 3992 26Q4049 52 4080 100Q4112 147 4112 212Q4112 277 4078 322Q4043 367 3987 384Q4092 399 4101 506L4119 710H3964L3951 530Q3948 489 3926 470Q3903 450 3849 450H3698V710H3546ZM3698 323H3840Q3895 323 3926 298Q3956 272 3956 225Q3956 177 3925 152Q3894 128 3835 128H3698V323Z";
const CHECK = "M2448 168 2556 292 2742 0H2894L2572 505L2448 363V168Z";

type Props = {
  onDark?: boolean;
  wordOnly?: boolean;
  dotRef?: Ref<SVGRectElement>; // 소개페이지에서 펜이 날아가 앉는 자리
};

export default function Logo({ onDark, wordOnly, dotRef }: Props) {
  return (
    <span className={onDark ? `${styles.logo} ${styles.onDark}` : styles.logo}>
      {!wordOnly && (
        <img src="/img/marker-icon.png" alt="" width={160} height={160} className={styles.icon} />
      )}
      <svg role="img" aria-label="MARKER" viewBox="0 -190 4410 1090" className={styles.word}>
        <path d={LETTERS} fill="currentColor" />
        <path d={CHECK} className={styles.check} />
        {!onDark && <rect x="4160" y="-190" width="250" height="1090" className={styles.dotMark} />}
        <rect
          ref={dotRef}
          x={onDark ? 4144 : 4208}
          y="556"
          width="154"
          height="154"
          className={styles.dot}
        />
      </svg>
    </span>
  );
}
