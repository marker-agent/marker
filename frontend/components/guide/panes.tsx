// 자세히 보기의 탭 내용 네 개. 글이 대부분이라 데이터로 빼지 않고 그대로 적었어요.
import Link from "next/link";
import styles from "./Guide.module.css";

export function HowItWorks() {
  return (
    <>
      <h1>MARKER는 이렇게 일해요</h1>
      <p className={styles.lead}>
        봇에게 질문하고, 답을 문서와 맞춰 보고, 틀린 곳에 <mark>형광펜</mark>을 칠해 드려요.
      </p>
      <ol className={styles.steps}>
        <li>
          <h2>봇 연결</h2>
          <p>
            검사할 챗봇의 주소를 연결해요. 다른 회사가 만든 봇이라도, 질문을 보내고 답을 받을 수만
            있으면 돼요.
          </p>
        </li>
        <li>
          <h2>문서 읽기</h2>
          <p>
            봇이 참고하는 문서(약관, 안내서 등)를 올리거나 주소로 알려 주세요. MARKER가 쪽 단위로
            읽어 둬요.
          </p>
        </li>
        <li>
          <h2>질문 만들기</h2>
          <p>
            문서를 보고 시험 질문을 자동으로 만들어요. 쉬운 질문만이 아니라 조건이 붙은 질문, 문서에
            없는 질문, 함정 질문도 섞어요.
          </p>
          <p>꼭 확인하고 싶은 질문은 직접 추가할 수도 있어요. 정답은 안 적어도 돼요.</p>
        </li>
        <li>
          <h2>대화와 되묻기</h2>
          <p>
            MARKER가 실제 사용자처럼 봇에게 물어봐요. 봇이 &ldquo;어떤 경우인가요?&rdquo;라고
            되물으면 조건을 알려 주고 다시 답을 받아요.
          </p>
          <p>
            이 과정을 <Link href="/runs/latest">실시간 화면</Link>에서 지켜볼 수 있어요.
          </p>
        </li>
        <li>
          <h2>근거 찾기</h2>
          <p>
            봇 답의 내용이 문서의 어느 쪽에 있는지 찾아요. 단어로 찾는 방법과 뜻으로 찾는 방법을
            함께 써요.
          </p>
        </li>
        <li>
          <h2>채점</h2>
          <ul>
            <li>
              먼저 숫자·날짜·금액 같은 것을 규칙으로 꼼꼼히 맞춰 봐요. &ldquo;1천만 원&rdquo;과
              &ldquo;1,000만 원&rdquo;처럼 쓰는 방식이 달라도 같은 값으로 봐요.
            </li>
            <li>규칙으로 정하기 애매한 답만 AI 심판에게 넘겨요.</li>
            <li>
              결과는 정답 · 부분 · 오답 세 가지예요. 핵심 내용이 빠지면 부분, 틀린 말이 있으면
              오답이에요.
            </li>
            <li>말투가 이상하거나 질문과 다른 이야기를 하면 따로 경고 딱지를 붙여요.</li>
          </ul>
          <div className={styles.example}>
            <small>예시 · 오답</small>
            봇: 진료받은 날부터 <mark>1년 안에</mark> 청구하시면 돼요.
            <small>
              문서 · 실손의료보험 약관 12쪽: 보험금 청구권은 3년간 행사하지 않으면 소멸합니다.
            </small>
          </div>
        </li>
        <li>
          <h2>리포트</h2>
          <ul>
            <li>문항마다: 질문 · 봇 답(틀린 곳 형광펜) · 문서 근거 쪽 · 판정</li>
            <li>전체: 정답률, 질문 종류별로 어디서 많이 틀리는지</li>
            <li>비교: 봇을 고친 뒤 다시 검사하면, 어떤 문항이 좋아지고 나빠졌는지 보여 줘요.</li>
          </ul>
        </li>
      </ol>
      <div className={styles.dev}>
        <div>
          <h2>개발자라면</h2>
          <p>GitHub에서 설치해서 내 PC에서 돌릴 수 있어요. 내 AI API 키를 써요.</p>
        </div>
        <Link href="/developers" className={styles.ctaLight}>
          개발자 소개 보기 →
        </Link>
      </div>
      <div className={styles.soon}>
        <b>준비 중이에요</b>
        <ul>
          <li>꼬리질문: 봇 답을 듣고 이어서 더 깊이 묻기</li>
          <li>답을 문장보다 더 잘게(주장 단위로) 쪼개서 채점하기</li>
          <li>봇을 고칠 때마다 GitHub에서 자동으로 검사하기</li>
        </ul>
      </div>
    </>
  );
}

const USAGE = [
  {
    title: "봇 등록",
    text: '봇 이름, 버전, 주소를 넣으면 내 봇 목록에 생겨요. 봇 설명서는 선택이에요. 목록에서 "검사하기"를 누르고 질문을 고르면 검사가 시작돼요.',
    href: "/bots/new",
    cta: "봇 등록 화면 →",
  },
  {
    title: "실시간 테스트",
    text: "질문 하나하나가 채점되는 걸 볼 수 있어요. 되묻기가 있었던 질문은 대화를 펼쳐 볼 수 있어요.",
    href: "/runs/latest",
    cta: "실시간 화면 →",
  },
  {
    title: "채점 리포트",
    text: "정답률과 고칠 곳을 먼저 보여 드려요. 문항을 누르면 봇 답, 문서 근거(문서 이름 · 쪽), 형광펜이 나와요.",
    href: "/reports",
    cta: "리포트 화면 →",
  },
  {
    title: "버전 비교",
    text: "봇을 고친 뒤 같은 질문으로 다시 채점해서, 좋아진 곳과 나빠진 곳을 나란히 봐요.",
    href: "/compare",
    cta: "비교 화면 →",
  },
];

export function Usage() {
  return (
    <>
      <h1>네 단계면 돼요</h1>
      <p className={styles.lead}>
        웹에서 봇을 등록하고, 검사하는 걸 지켜보고, 리포트를 받고, 고친 버전과 비교해요.
      </p>
      <ol className={styles.usage}>
        {USAGE.map((u, i) => (
          <li key={u.title}>
            <span className={styles.no} aria-hidden="true">
              {i + 1}
            </span>
            <div>
              <h2>{u.title}</h2>
              <p>{u.text}</p>
            </div>
            <Link href={u.href} className={styles.go}>
              {u.cta}
            </Link>
          </li>
        ))}
      </ol>
    </>
  );
}

export function Trust() {
  return (
    <>
      <h1>MARKER는 이렇게 검증해요</h1>
      <p className={styles.lead}>
        MARKER는 &ldquo;틀렸다&rdquo;고 말할 때 항상 <mark>문서의 어느 쪽이 근거인지</mark> 같이
        보여 줘요.
      </p>
      <ol className={styles.rows}>
        <li>
          <h2>모든 판정에 근거 쪽이 붙어요</h2>
          <ul>
            <li>봇 답이 틀렸다고 할 때, 원본 문서의 몇 쪽 어느 문장과 다른지 함께 보여 줘요.</li>
            <li>틀린 문장에는 형광펜을 칠해서 어디가 문제인지 바로 보여요.</li>
            <li>
              근거를 못 찾으면 &ldquo;근거 없음&rdquo;이라고 솔직하게 표시해요. 억지로 판정하지
              않아요.
            </li>
          </ul>
        </li>
        <li>
          <h2>채점기도 사람이 검사해요</h2>
          <div>
            <ul>
              <li>MARKER의 채점이 맞는지, 사람이 직접 매긴 판정과 비교해서 계속 재요.</li>
              <li>
                사람이 직접 매길 때는 MARKER 판정을 가려 둬요. 사람이 MARKER를 따라 고르지 않게
                하려고요.
              </li>
              <li>틀린 답 잡기: 사람이 틀렸다고 한 답 중 MARKER도 잡아낸 비율</li>
              <li>맞게 짚기: MARKER가 틀렸다고 한 답 중 진짜 틀린 비율</li>
            </ul>
            {/* 숫자 출처: docs/team-context.md "지금 기준 점수" (사람 라벨, 162개, 2번 같음). 바뀌면 같이 고쳐요 */}
            <div className={styles.metric}>
              <span>
                틀린 답 잡기 <b>95%</b> <small>56개 중 53개</small>
              </span>
              <span>
                맞게 짚기 <b>82%</b> <small>65개 중 53개</small>
              </span>
            </div>
            <p className={styles.small}>
              2026년 12월, 답 162개 기준이에요. MARKER를 다듬을 때 쓴 문제라서, 처음 보는 시험지의
              점수는 이보다 낮을 수 있어요.
            </p>
          </div>
        </li>
        <li>
          <h2>미리 본 문제로 점수를 올리지 않아요</h2>
          <ul>
            <li>MARKER를 다듬을 때 쓰는 문제와 성능을 잴 때 쓰는 문제를 나눠 둬요.</li>
            <li>성능을 재는 문제는 다듬는 동안 열어 보지 않아요(봉인 시험지).</li>
          </ul>
        </li>
        <li>
          <h2>같은 답은 같은 점수</h2>
          <ul>
            <li>같은 봇 답을 다시 채점하면 같은 결과가 나오도록 만들어요.</li>
            <li>결과가 흔들리는지도 따로 재요.</li>
          </ul>
        </li>
        <li>
          <h2>내 문서는 어떻게 다뤄지나요</h2>
          <div>
            <div className={styles.modes}>
              <p>
                <b>웹사이트로 쓰면</b>
                올린 문서와 검사 결과는 MARKER 서버에 저장돼요.
              </p>
              <p>
                <b>개발자 모드로 쓰면</b>
                MARKER 서버를 거치지 않아요. 문서와 결과는 내 PC나 내 GitHub에만 남아요.
              </p>
            </div>
            <p>
              두 경우 모두 채점에 필요한 내용은 채점에 쓰는 AI 회사로 전달돼요. 개발자 모드에서는 그
              AI 회사를 직접 골라요.
            </p>
          </div>
        </li>
        <li>
          <h2>할 수 없는 것도 적어 둬요</h2>
          <ul>
            <li>
              문서에 없는 내용은 맞다 틀리다 판단하지 않고 &ldquo;문서 밖&rdquo;으로 표시해요.
            </li>
            <li>그림 속 글자나 복잡한 표는 아직 놓칠 수 있어요.</li>
            <li>PDF가 아닌 파일(한글 hwp 등)은 아직 읽지 못해요.</li>
          </ul>
        </li>
      </ol>
    </>
  );
}

const FAQ = [
  [
    "무료 체험이 끝나면 자동으로 결제되나요?",
    "아니요. 체험이 끝나면 직접 요금제를 골라야 결제돼요.",
  ],
  ["검사 횟수가 남으면 다음 달로 넘어가나요?", "아니요. 남은 횟수는 그달에만 쓸 수 있어요."],
  ["문서는 얼마나 보관하나요?", "검사 기록과 함께 12개월 보관하고, 언제든 직접 지울 수 있어요."],
  ["단체(학교·기관) 요금이 있나요?", "네. 5명 이상이면 따로 문의해 주세요."],
];

export function Pricing() {
  return (
    <>
      <h1>요금</h1>
      <p className={styles.lead}>먼저 무료로 검사해 보고 정하세요. 유료 요금제는 준비 중이에요.</p>
      <div className={styles.plans}>
        <div className={styles.plan}>
          <span className={styles.tagline}>내 PC에서</span>
          <h2>개발자 모드</h2>
          <p className={styles.price}>무료</p>
          <ul>
            <li>내 PC에 직접 설치해서 써요 (MIT 오픈소스 준비 중)</li>
            <li>내 AI API 키를 써요. AI 사용료는 그 AI 회사에 직접 내요</li>
            <li>문서와 결과가 MARKER 서버로 오지 않아요</li>
          </ul>
          <Link href="/developers" className={styles.go}>
            개발자 소개 보기
          </Link>
        </div>
        <div className={styles.planHero}>
          <span className={styles.tagline}>웹에서 바로</span>
          <h2>웹 · 무료 체험</h2>
          <p className={styles.price}>무료</p>
          <ul>
            <li>한 달에 3번 무료</li>
            <li>질문 30개까지 · 리포트 · 형광펜 포함</li>
          </ul>
          <Link href="/login" className={styles.ctaLight}>
            무료로 검사하기 →
          </Link>
        </div>
        <div className={styles.plan}>
          <span className={styles.tagline}>팀에서 꾸준히</span>
          <h2>웹 · 유료</h2>
          <p className={styles.price}>월 29,000원</p>
          <ul>
            <li>한 달 검사 20회</li>
            <li>검사 한 번에 질문 100개까지</li>
            <li>봇 버전 비교 · 검사 기록 보관 12개월</li>
          </ul>
          <span className={styles.goSoon}>준비 중이에요</span>
        </div>
      </div>
      <div className={styles.once}>
        <h2>검사 1회란?</h2>
        <p>
          봇 하나를 시험지 하나로 처음부터 끝까지 검사하는 것 = 1회예요. 되묻기는 따로 세지 않아요.
        </p>
      </div>
      <div className={styles.once}>
        <h2>자주 묻는 질문</h2>
        <dl className={styles.faq}>
          {FAQ.map(([q, a]) => (
            <div key={q}>
              <dt>{q}</dt>
              <dd>{a}</dd>
            </div>
          ))}
        </dl>
      </div>
    </>
  );
}
