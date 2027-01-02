// 개발자 소개 (주소 /developers). 명령은 지금 진짜로 되는 것만 적고, 계획만 있는 건 "준비 중"을 붙여요.
import Link from "next/link";
import Command from "@/components/dev/Command";
import { installCommand } from "@/components/dev/install";
import styles from "@/components/dev/dev.module.css";

export const metadata = { title: "개발자 · MARKER" };

export default function DevelopersPage() {
  return (
    <main>
      <div className={styles.hero}>
        <div>
          <h1>
            내 PC에서 돌리는
            <br />
            <span className={styles.hl}>MARKER</span>
          </h1>
          <p>
            명령 한 줄로 설치해서 내 봇을 내 PC에서 검사해요. 문서와 결과는 우리 서버로 오지 않아요.
            받는 파일은 따로 없고, 아래 명령이 설치까지 해 줘요.
          </p>
          <Command text={installCommand()} label="설치 명령" />
          <div className={styles.buttons}>
            <Link className={styles.btnLime} href="/developers/docs">
              Docs 보기 →
            </Link>
            <a className={styles.btn} href="https://github.com/marker-agent/marker">
              GitHub 보기
            </a>
          </div>
        </div>
        <div className={styles.term} role="img" aria-label="처음 실행 예시">
          <div className={styles.termBar}>
            <i />
            <i />
            <i />
          </div>
          <pre>
            <i># 설치 (PyPI 등록 전이라 GitHub 주소로)</i>
            {`\n$ ${installCommand()}\n`}
            <i># 연습봇 켜기 (이 터미널은 켜 둬요)</i>
            {"\n$ marker demo\n"}
            <i># 터미널을 하나 더 열고, 결과 화면 열기</i>
            {"\n$ marker ui\n"}
            <b>→ MARKER 창이 열려요</b>
          </pre>
        </div>
      </div>

      <section id="trust" className={styles.section}>
        <h2>왜 믿을 수 있나요</h2>
        <p className={styles.lead}>
          틀렸다고만 하지 않아요. 문서의 어느 쪽과 다른지 같이 보여 줘서 직접 확인할 수 있어요.
        </p>
        <div className={styles.trust}>
          {/* 숫자 출처: docs/evaluation.md "지금 기준 점수" (사람 라벨, 162개, 2번 같음). 다른 분야는 "인젝션 울타리" 줄의 공공 80 · 금융 · 커머스 80. 바뀌면 같이 고쳐요 */}
          <div className={styles.score}>
            <h3>사람이 매긴 판정과 비교했어요</h3>
            <dl>
              <div>
                <dt>틀린 답 잡기</dt>
                <dd>
                  95% <small>틀린 답 56개 중 53개를 잡음</small>
                </dd>
              </div>
              <div>
                <dt>맞게 짚기</dt>
                <dd>
                  82% <small>틀렸다고 한 65개 중 53개가 진짜 틀림</small>
                </dd>
              </div>
            </dl>
            <p>
              2026년 12월, 답 162개 기준이고 MARKER를 다듬을 때 쓴 문제예요. 다른 분야 문제 160개로
              쟀을 때는 틀린 답 잡기 82~100%, 맞게 짚기 61~70%였어요.
            </p>
          </div>
          <ul className={styles.reasons}>
            <li>
              <b>근거가 없으면 없다고 해요</b>
              문서에서 근거를 못 찾은 답은 억지로 판정하지 않고 따로 표시해요.
            </li>
            <li>
              <b>시험 문제는 미리 보지 않아요</b>
              다듬을 때 쓰는 문제와 마지막에 성능을 잴 문제를 나눠 둬요.
            </li>
            <li>
              <b>못 하는 것도 알려 드려요</b>
              그림 속 글자나 복잡한 표는 놓칠 수 있고, hwp 파일은 아직 못 읽어요.
            </li>
          </ul>
        </div>
      </section>
    </main>
  );
}
