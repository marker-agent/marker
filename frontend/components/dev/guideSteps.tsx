// 개발자 사용 가이드 8단계의 글.
// 지금 되는 명령은 agent/README.md와 맞추고, 계획만 있는 명령(marker init · .marker.yml · --reuse …)은
// <Soon> 안에만 적어요. 기능이 생기면 <Soon>에서 꺼내면 돼요.
import CopyButton from "./CopyButton";
import { installCommand, UV_UNIX, UV_WINDOWS } from "./install";
import styles from "./dev.module.css";

function Code({ name, children }: { name: string; children: string }) {
  return (
    <div className={styles.code}>
      <div>
        {name}
        <CopyButton text={children} label={name} />
      </div>
      <pre>{children}</pre>
    </div>
  );
}

function Table({ head, rows }: { head: [string, string]; rows: [string, string][] }) {
  return (
    <div className={styles.tableWrap}>
      <table>
        <thead>
          <tr>
            <th scope="col">{head[0]}</th>
            <th scope="col">{head[1]}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([k, v]) => (
            <tr key={k}>
              <td>
                <code>{k}</code>
              </td>
              <td>{v}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Soon({ title, children }) {
  return (
    <section className={styles.soonBox}>
      <h2>
        {title} <span className={styles.tag}>준비 중</span>
      </h2>
      {children}
    </section>
  );
}

function Install() {
  return (
    <>
      <p>
        내 PC에 MARKER를 설치하고, 내 봇을 검사하고, 결과를 보는 방법이에요. 1번부터 순서대로 따라
        하면 돼요.
      </p>
      <h2>uv 설치</h2>
      <p>MARKER는 uv로 설치해요. 이미 있으면 건너뛰어요. 설치한 뒤에는 터미널을 새로 열어요.</p>
      <Code name="Windows · PowerShell">{UV_WINDOWS}</Code>
      <Code name="macOS · Linux">{UV_UNIX}</Code>
      <h2>MARKER 설치</h2>
      <p>git이 필요해요. Python 3.11은 uv가 알아서 받아요.</p>
      <Code name="터미널">{installCommand()}</Code>
      <p>
        기능을 더하려면 <code>marker[ui]</code>의 대괄호 안에 이름을 쉼표로 이어 적어요. 예:{" "}
        <code>marker[ui,embed]</code>
      </p>
      <Table
        head={["이름", "하는 일"]}
        rows={[
          ["embed", "비슷한 뜻으로 근거를 찾아요. 모델을 내려받아요 (약 2GB)"],
          ["pymupdf", "PDF를 더 빨리, 깨진 것도 읽어요 (AGPL 라이선스)"],
        ]}
      />
      <p>
        <code>marker</code>를 못 찾는다고 나오면 <code>uv tool update-shell</code>을 한 번 치고
        터미널을 새로 열어요. 새 버전으로 바꿀 때는 같은 명령에 <code>--reinstall</code>을 붙여요.
      </p>
    </>
  );
}

function Keys() {
  return (
    <>
      <p>
        답을 채점할 때 LLM을 써요. 키는 검사할 폴더의 <code>.env</code>에만 넣어요.{" "}
        <code>.env</code>는 GitHub에 올리지 마세요.
      </p>
      <Code name=".env">{"OPENAI_API_KEY="}</Code>
      <p>
        키 없이 먼저 해 보고 싶으면 규칙으로만 채점하는 <code>--judge m0</code>을 쓰면 돼요. 비용도
        없어요.
      </p>
      <p className={styles.tip}>
        문서와 결과는 MARKER 서버로 오지 않아요. 채점할 글만 내가 고른 LLM 회사로 보내요.
      </p>
      <Soon title="다른 키">
        <p>
          <code>JEV_API_KEY</code>는 작은 채점 모델 Jev를 쓸 때 필요해요. 그림 · 스캔이 많은 문서를
          읽는 키도 준비하고 있어요. 지금은 LLM이 채점하고, 숫자와 날짜는 코드로 한 번 더 대조해요.
        </p>
      </Soon>
    </>
  );
}

const BOT_JSON = `{
  "name": "my-bot",
  "version": "v1",
  "url": "http://localhost:8000/chat",
  "headers": { "Authorization": "Bearer \${MY_BOT_KEY}" },
  "request": { "body": { "query": "{question}" } },
  "response": { "answer_path": "data.reply" }
}`;

const MARKER_YML = `bot:
  name: my-bot
  url: http://localhost:8000/chat
docs: ./docs
questions: 30`;

function Config() {
  return (
    <>
      <p>
        검사할 폴더에 <code>bots/</code> 폴더를 만들고, 봇마다 설정 파일을 하나씩 넣어요.
      </p>
      <Code name="bots/my-bot.json">{BOT_JSON}</Code>
      <Table
        head={["항목", "뜻"]}
        rows={[
          ["url", "검사할 봇 주소. 질문을 보내고 답을 받을 수만 있으면 돼요."],
          ["headers", "보낼 헤더. ${이름}은 .env의 값으로 바뀌어요. 키를 직접 적지 마세요."],
          ["request.body", "보내는 모양. {question} 자리에 질문이 들어가요."],
          ["response.answer_path", "답이 있는 곳. 점으로 이어 적어요."],
          ["profile", "봇 설명서 (선택). MARKER 창의 새 검사에서 적으면 여기에 저장돼요."],
        ]}
      />
      <Soon title="설정 파일 하나로">
        <p>
          <code>marker init</code>이 묻는 대로 답하면 <code>.marker.yml</code> 하나로 봇, 문서, 질문
          수를 정하게 만들 거예요. 아래는 계획한 모양이에요.
        </p>
        <pre>{MARKER_YML}</pre>
      </Soon>
    </>
  );
}

function Run() {
  return (
    <>
      <p>봇에게 묻고, 채점하고, 리포트를 만드는 것까지 한 번에 해요. 봇을 먼저 켜 두세요.</p>
      <Code name="터미널">
        {"marker run --bot bots/my-bot.json --questions data/my-questions.jsonl"}
      </Code>
      <p>
        질문 파일은 JSONL이나 CSV예요. <code>text</code>(질문)만 있으면 되고, 정답(
        <code>gold_answer</code>)이 있으면 더 정확해요.
      </p>
      <h2>자주 쓰는 옵션</h2>
      <Table
        head={["옵션", "하는 일"]}
        rows={[
          ["--limit 3", "앞에서 3개만 물어요. 시험 삼아 돌릴 때 써요."],
          ["--judge m0", "LLM 없이 규칙으로만 채점해요. 키도 비용도 없어요."],
          ["--out-dir 폴더", "같은 폴더로 다시 돌리면 이미 받은 답은 다시 묻지 않아요."],
          ["--open", "끝나면 리포트를 브라우저로 열어요."],
        ]}
      />
      <Soon title="문서로 질문 만들기">
        <p>
          문서를 읽고 질문을 자동으로 만들기, 지난 시험지 다시 쓰기(<code>--reuse</code>), 채점만
          다시 하기(<code>--rejudge</code>)를 준비하고 있어요.
        </p>
      </Soon>
    </>
  );
}

function Results() {
  return (
    <>
      <Code name="터미널">{"marker ui"}</Code>
      <p>
        MARKER 창이 열려요. 서버는 필요 없고, 결과는 내 폴더에만 남아요. 메뉴는 검사 목록 · 새 검사
        · 실시간 · 결과 · 비교 · 시험지 · 문서 · 직접 묻기예요.
      </p>
      <h2>data/runs/ 폴더 안</h2>
      <p>검사마다 폴더가 하나씩 생겨요.</p>
      <Table
        head={["파일", "내용"]}
        rows={[
          ["answers.jsonl", "봇 답"],
          ["verdicts.jsonl", "판정과 이유"],
          ["report.json", "점수 요약"],
          ["report.html", "브라우저로 보는 리포트"],
        ]}
      />
    </>
  );
}

function Labels() {
  return (
    <>
      <p>
        MARKER 판정이 맞는지 직접 확인하고 싶으면, MARKER 창에서 한 문항씩 사람이 판정을 매기게 만들
        거예요. 매기는 동안 MARKER 판정은 가려져요.
      </p>
      <p>
        다 매기면 <code>labels.csv</code>가 생기고, 재현율(Recall) · 정밀도(Precision)를 보여 줘요.
      </p>
    </>
  );
}

const WORKFLOW = `on: pull_request
jobs:
  marker:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v5
      - run: uv tool install --python 3.11 "marker @ git+https://github.com/marker-agent/marker@dev"
      - run: marker run --reuse main --comment --min-score 80
        env:
          OPENAI_API_KEY: \${{ secrets.OPENAI_API_KEY }}`;

function GitHub() {
  return (
    <>
      <p>
        봇을 고치는 PR을 올릴 때마다 자동으로 검사하고, 결과를 PR 댓글로 남기게 만들 거예요.
        정답률이 기준보다 낮으면 합치기를 막을 수 있어요.
      </p>
      <p>아래는 계획한 모양이에요. 아직 없는 옵션이 들어 있어서 지금은 돌아가지 않아요.</p>
      <div className={styles.code}>
        <div>.github/workflows/marker.yml</div>
        <pre>{WORKFLOW}</pre>
      </div>
      <p className={styles.tip}>
        키는 저장소 Settings → Secrets에 넣어요. 파일에 직접 적지 마세요.
      </p>
    </>
  );
}

function Help() {
  return (
    <ul>
      <li>
        <b>PDF 글자가 깨져요</b> → 1번 설치에서 <code>pymupdf</code>를 더해 다시 설치해요.
      </li>
      <li>
        <b>OCR이 필요하다고 나와요</b> → 스캔한 PDF예요. 글자가 있는 PDF로 바꿔 주세요.
      </li>
      <li>
        <b>봇에 연결이 안 돼요</b> → 봇이 켜져 있는지, 설정 파일의 <code>url</code>로 질문을 보내면
        답이 오는지 먼저 확인해요.
      </li>
      <li>
        <b>키 오류가 나요</b> → <code>.env</code>가 명령을 치는 폴더에 있는지 확인해요.
      </li>
      <li>
        <b>리눅스에서 창이 안 떠요</b> → <code>marker ui --out 결과.html</code>로 파일을 만들어
        브라우저로 열어요.
      </li>
    </ul>
  );
}

type Step = { slug: string; title: string; Body: () => React.ReactNode; soon?: boolean };

export const STEPS: Step[] = [
  { slug: "install", title: "설치", Body: Install },
  { slug: "keys", title: "키 넣기", Body: Keys },
  { slug: "config", title: "설정 파일", Body: Config },
  { slug: "run", title: "검사 돌리기", Body: Run },
  { slug: "results", title: "결과 보기", Body: Results },
  { slug: "labels", title: "사람 라벨로 채점기 확인", Body: Labels, soon: true },
  { slug: "github", title: "GitHub 자동 검사", Body: GitHub, soon: true },
  { slug: "help", title: "막힐 때", Body: Help },
];
