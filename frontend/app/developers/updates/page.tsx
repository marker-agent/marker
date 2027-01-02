// 업데이트 (주소 /developers/updates). dev에 합쳐져서 지금 쓸 수 있는 것만, 쓰는 사람에게 보이는 변화만 적어요.
import styles from "@/components/dev/dev.module.css";

export const metadata = { title: "업데이트 · MARKER 개발자" };

const UPDATES = [
  {
    date: "2027-01-01",
    title: "MARKER 창을 새로 만들었어요",
    items: [
      "봇 → 버전 → 평가 기록 순서로 찾아가고, 결과 옆에서 PDF 원문을 바로 봐요.",
      "틀린 답마다 수정 요청을 복사해 내 AI에게 붙여 넣을 수 있어요.",
      "웹에서는 평가를 멈추기 전에 한 번 더 물어봐요.",
    ],
  },
  {
    date: "2026-12-31",
    title: "채점이 더 튼튼해졌어요",
    items: [
      "봇 답에 채점기를 속이려는 글이 섞여 있어도 잘 넘어가지 않게 막았어요.",
      "봇이 답을 못 준 것과 MARKER가 채점을 못 한 것을 나눠서 보여 줘요.",
    ],
  },
  {
    date: "2026-12-27",
    title: "창에서 봇과 시험지를 만들어요",
    items: ["봇 추가, 시험지 직접 쓰기, 봇별 문서 넣기, 지난 평가 지우기가 돼요."],
  },
  {
    date: "2026-12-23",
    title: "되묻는 봇도 평가해요",
    items: [
      "봇이 되물으면 대화를 이어 가며 채점해요.",
      "두 버전을 비교한 결과를 HTML 파일로 저장할 수 있어요.",
    ],
  },
  {
    date: "2026-12-18",
    title: "명령 한 줄로 설치하고 돌려요",
    items: ["marker run, marker ui, marker demo 명령이 생겼어요."],
  },
];

export default function UpdatesPage() {
  return (
    <main className={styles.updates}>
      <h1>업데이트</h1>
      <p className={styles.lead}>새 버전은 설치 명령에 --reinstall을 붙여 다시 치면 받아요.</p>
      <ol>
        {UPDATES.map((u) => (
          <li key={u.date}>
            <time dateTime={u.date}>{u.date.replaceAll("-", ".")}</time>
            <div>
              <h2>{u.title}</h2>
              <ul>
                {u.items.map((text) => (
                  <li key={text}>{text}</li>
                ))}
              </ul>
            </div>
          </li>
        ))}
      </ol>
    </main>
  );
}
