// 버전마다 정답률이 어떻게 달라졌는지 보여 주는 선 그래프. 아래가 0%, 위가 100%예요.
import { percent } from "@/lib/runs";
import styles from "./RateChart.module.css";

const MAX = 9; // 더 많으면 최근 것만. 휴대폰에서도 숫자가 겹치지 않아요

type Props = { points: { id: number; version: string; rate: number }[] }; // 먼저 등록한 것부터

export default function RateChart({ points }: Props) {
  const shown = points.slice(-MAX);
  if (shown.length < 2) return null; // 점 하나로는 달라진 걸 볼 수 없어요
  const line = shown.map(({ rate }, i) => `${i + 0.5},${1 - rate}`).join(" ");

  return (
    <figure className={styles.chart}>
      <figcaption>
        버전별 정답률{points.length > MAX && ` (전체 ${points.length}개 중 최근 ${MAX}개)`}
      </figcaption>
      <div className={styles.plot}>
        <svg viewBox={`0 0 ${shown.length} 1`} preserveAspectRatio="none" aria-hidden="true">
          <polyline points={line} />
        </svg>
        <ol>
          {shown.map(({ id, version, rate }) => (
            <li key={id} title={version}>
              <small>{version}</small>
              <b style={{ bottom: `${rate * 100}%` }}>{percent(rate)}</b>
            </li>
          ))}
        </ol>
      </div>
    </figure>
  );
}
