// 개발자 소개 (주소 /developers). 명령은 지금 진짜로 되는 것만 적고, 계획만 있는 건 "준비 중"을 붙여요.
import Link from "next/link";
import Command from "@/components/dev/Command";
import InstallBox from "@/components/dev/InstallBox";
import { installCommand } from "@/components/dev/install";
import styles from "@/components/dev/dev.module.css";

export const metadata = { title: "개발자 · MARKER" };

const FIRST_RUN = [
  {
    cmd: "marker demo",
    text: "연습봇과 연습 질문 6개를 만들어 켜요. 키도 비용도 없이 먼저 해 볼 수 있어요.",
  },
  {
    cmd: "marker ui",
    text: "내 PC에 MARKER 창을 띄워요. 새 검사에서 봇과 질문 파일을 골라 시작해요.",
  },
  {
    cmd: "marker run",
    text: "창 없이 명령으로만 검사해요. 결과는 data/runs/ 폴더에 쌓여요.",
  },
];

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
            <Link className={styles.btnLime} href="/developers/guide">
              사용 가이드 →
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

      <section id="install" className={styles.section}>
        <h2>설치</h2>
        <p className={styles.lead}>
          받아야 할 파일은 없어요. 운영체제를 고르고 명령을 복사해 터미널에 붙여 넣으면 돼요.
        </p>
        <InstallBox />
      </section>

      <section id="run" className={styles.section}>
        <h2>다음: 처음 실행</h2>
        <p className={styles.lead}>빈 폴더를 하나 만들고 그 안에서 쳐요.</p>
        <ol className={styles.flow}>
          {FIRST_RUN.map((s) => (
            <li key={s.cmd} className={styles.card}>
              <h3>
                <span className={styles.point}>$ </span>
                <code>{s.cmd}</code>
              </h3>
              <p>{s.text}</p>
            </li>
          ))}
        </ol>
      </section>

      <section id="keys" className={styles.section}>
        <h2>필요한 키</h2>
        <p className={styles.lead}>키는 내 PC의 .env에만 둬요. 설정 파일에는 이름으로만 적어요.</p>
        <div className={styles.grid}>
          <div className={styles.card}>
            <h3>
              OpenAI 키 <span className={styles.tagNeed}>LLM 채점에 필요</span>
            </h3>
            <p>
              LLM이 답을 채점할 때 써요. 규칙으로만 채점하는 <code>--judge m0</code>은 키 없이 돼요.
            </p>
          </div>
          <div className={styles.card}>
            <h3>
              Jev 키 <span className={styles.tag}>준비 중</span>
            </h3>
            <p>
              작은 채점 모델이에요. 지금은 LLM이 채점하고, 숫자와 날짜는 코드로 한 번 더 대조해요.
            </p>
          </div>
          <div className={styles.card}>
            <h3>
              그림 · 표 읽기 키 <span className={styles.tag}>준비 중</span>
            </h3>
            <p>그림이나 스캔이 많은 문서를 읽을 때 쓸 거예요.</p>
          </div>
        </div>
      </section>

      <section id="settings" className={styles.section}>
        <h2>설정 · PDF 읽기</h2>
        <p className={styles.lead}>
          PDF를 읽는 방식을 고를 수 있어요. 방식에 따라 찾은 근거가 조금 다를 수 있어요.
        </p>
        <div className={styles.grid}>
          <div className={styles.cardOn}>
            <h3>
              pypdf <span className={styles.tagNeed}>기본</span>
            </h3>
            <p>따로 설치할 것 없이 써요. BSD 라이선스.</p>
          </div>
          <div className={styles.card}>
            <h3>
              PyMuPDF <span className={styles.tag}>선택</span>
            </h3>
            <p>
              더 빠르고 깨진 PDF도 잘 읽어요. AGPL 라이선스라 회사에서 쓸 땐 라이선스를 확인해
              주세요.
            </p>
          </div>
        </div>
        <h3 className={styles.sub}>알아 두기</h3>
        <ul className={styles.notes}>
          <li>
            PDF 글자가 깨지면 위 설치 칸에서 <b>빠른 PDF</b>를 골라 다시 설치해 보세요.
          </li>
          <li>문서와 결과는 내 PC에만 남아요. 채점할 글만 내가 고른 LLM 회사로 보내요.</li>
        </ul>
      </section>
    </main>
  );
}
