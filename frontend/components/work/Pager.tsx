// 목록 아래의 쪽 번호: ‹ 1 2 3 4 5 … 30 ›
import { slots } from "@/components/LongList";
import Icon from "./Icon";
import ui from "./parts.module.css";

export default function Pager({
  page,
  last,
  onPage,
}: {
  page: number;
  last: number;
  onPage: (page: number) => void;
}) {
  if (last < 2) return null;
  return (
    <nav aria-label="목록 넘기기" className={ui.pager}>
      <button
        type="button"
        aria-label="이전 목록"
        disabled={page === 1}
        onClick={() => onPage(page - 1)}
      >
        <Icon name="before" size={14} />
      </button>
      {slots(page, last).map((to, i) =>
        to === null ? (
          <span key={`gap-${i}`} aria-hidden="true">
            …
          </span>
        ) : (
          <button
            key={to}
            type="button"
            aria-label={`${to}번째 목록`}
            aria-current={to === page ? "page" : undefined}
            onClick={() => onPage(to)}
          >
            {to}
          </button>
        ),
      )}
      <button
        type="button"
        aria-label="다음 목록"
        disabled={page === last}
        onClick={() => onPage(page + 1)}
      >
        <Icon name="next" size={14} />
      </button>
    </nav>
  );
}
