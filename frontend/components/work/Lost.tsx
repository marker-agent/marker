// 보여 줄 것이 없을 때의 가운데 칸: 없는 주소 · 불러오지 못함.
import { PageLink } from "@/components/PageSwap";
import styles from "./Lost.module.css";

type Props = { title: string; text: string; onRetry?: () => void };

export default function Lost({ title, text, onRetry }: Props) {
  return (
    <main id="main" tabIndex={-1} className={styles.lost}>
      <h1>{title}</h1>
      <p role={onRetry && "alert"}>{text}</p>
      <div>
        {onRetry && (
          <button type="button" onClick={onRetry}>
            다시 불러오기
          </button>
        )}
        <PageLink href="/check">새 평가로 가기</PageLink>
      </div>
    </main>
  );
}
