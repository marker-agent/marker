// 보여 줄 내용이 없을 때의 공책 쪽지: 못 불러옴 · 없는 주소 · 준비 중 · 비교할 검사 없음
import ui from "./ui.module.css";
import styles from "./Notice.module.css";

type Props = {
  title: string;
  text: string;
  /** 그림 옆 손글씨. 뜻은 title에 다 있어서 화면 낭독기는 건너뛰어요 */
  memo: string;
  /** 형광펜이 줄을 얼마나 칠했는지 (0~100) */
  drawn: number;
  /** 화면 이름이 따로 위에 있으면 h2로 */
  as?: "h1" | "h2";
  children?: React.ReactNode;
};

export default function Notice({ title, text, memo, drawn, as: Heading = "h1", children }: Props) {
  return (
    <div className={styles.wrap}>
      <div className={styles.sheet}>
        <div className={styles.art} aria-hidden="true">
          <i />
          <i className={styles.marked}>{drawn > 0 && <b style={{ width: `${drawn}%` }} />}</i>
          <i />
          <span style={{ left: `${Math.min(drawn + 3, 58)}%` }}>{memo}</span>
        </div>
        <Heading className={ui.title}>{title}</Heading>
        <p>{text}</p>
        {children && <div className={ui.actions}>{children}</div>}
      </div>
    </div>
  );
}
