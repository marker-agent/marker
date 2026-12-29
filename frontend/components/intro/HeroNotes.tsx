// 첫 화면 오른쪽: 손글씨 메모 · 화살표 · 떠 있는 카드 두 장. 전부 예시라 읽어 주지 않아도 되는 그림은 숨겨요.
import styles from "./Intro.module.css";

const STAR =
  "M13 0 C 14 9, 17 12, 26 13 C 17 14, 14 17, 13 26 C 12 17, 9 14, 0 13 C 9 12, 12 9, 13 0 Z";

export default function HeroNotes() {
  return (
    <>
      <svg aria-hidden="true" width="34" height="30" viewBox="0 0 34 30" className={styles.dTicks}>
        <path d="M4 26 L10 8 M15 24 L19 2 M24 26 L32 12" />
      </svg>
      <svg aria-hidden="true" width="26" height="26" viewBox="0 0 26 26" className={styles.dStar}>
        <path d={STAR} />
      </svg>
      <svg
        aria-hidden="true"
        width="16"
        height="16"
        viewBox="0 0 26 26"
        className={styles.dStarLime}
      >
        <path d={STAR} />
      </svg>
      <p className={`${styles.hand} ${styles.handTop}`} aria-hidden="true">
        근거 없으면
        <br />
        틀린 답!
      </p>
      <svg aria-hidden="true" width="90" height="60" viewBox="0 0 90 60" className={styles.dArrow1}>
        <path d="M4 8 C 30 4, 60 18, 78 46" />
        <path d="M68 42 L79 48 L80 35" />
      </svg>
      <svg aria-hidden="true" width="90" height="40" viewBox="0 0 90 40" className={styles.dArrow2}>
        <path d="M4 30 C 30 36, 60 30, 82 12" />
        <path d="M70 10 L83 11 L80 24" />
      </svg>
      <p className={`${styles.hand} ${styles.handBottom}`} aria-hidden="true">
        애매하면
        <br />한 번 더 물어요
      </p>

      <div className={`${styles.fcard} ${styles.fcardSource}`}>
        <span className={styles.fcardLabel}>근거</span>
        <b>약관 12쪽</b>
        <span className={styles.limeChip}>청구권 3년</span>
      </div>
      <div className={`${styles.fcard} ${styles.fcardWrong}`}>
        <div className={styles.miniTop}>
          <span className={styles.mono}>Q12</span>
          <span className={styles.badgeDark}>틀림</span>
        </div>
        <p>
          진료받은 날부터 <span className={styles.mk}>1년 안에</span> 청구하시면 돼요.
        </p>
      </div>
    </>
  );
}
