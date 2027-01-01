// 쪽 번호. 누르면 오른쪽 원문이 그 쪽으로 가요.
import styles from "./TurnCard.module.css";

export type OnPage = (page: number, filename?: string) => void;

export default function PageButton({
  page,
  filename,
  name = `${page}쪽`,
  onPage,
}: {
  page: number;
  filename?: string;
  name?: string;
  onPage: OnPage;
}) {
  return (
    <button type="button" className={styles.page} onClick={() => onPage(page, filename)}>
      {name}
    </button>
  );
}
