// 비교 화면의 작은 숫자 표: 지난 버전 · 이번 버전 · 좋아졌는지
import Change from "./Change";
import ui from "./ui.module.css";
import styles from "./CompareNumbers.module.css";

type Row = {
  label: string;
  before: number | null;
  after: number | null;
  format?: (value: number | null) => string; // 없으면 "3개"
  moreIsBetter?: boolean; // 없으면 적을수록 좋아요 (틀린 답 수)
};

function resultOf({ before, after, moreIsBetter }: Row) {
  if (before === null || after === null || before === after) return "same";
  return after > before === Boolean(moreIsBetter) ? "better" : "worse";
}

export default function CompareNumbers({
  title,
  rows,
  note,
}: {
  title: string;
  rows: Row[];
  note?: string;
}) {
  return (
    <section className={ui.pad}>
      <table className={styles.table}>
        <caption>{title}</caption>
        <thead>
          <tr>
            <td />
            <th scope="col">지난 버전</th>
            <th scope="col">이번 버전</th>
            <th scope="col">변화</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => {
            const show = row.format ?? ((n: number | null) => `${n}개`);
            return (
              <tr key={row.label}>
                <th scope="row">{row.label}</th>
                <td>{show(row.before)}</td>
                <td>
                  <b>{show(row.after)}</b>
                </td>
                <td>
                  <Change result={resultOf(row)} />
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {note && <p className={ui.note}>{note}</p>}
    </section>
  );
}
