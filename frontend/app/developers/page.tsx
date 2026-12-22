// 개발자 소개 (주소 /developers). 지금은 OS별 화면 안내만. 나머지(설치 · .env · MIT)는 다음에 채워요.
import styles from "./page.module.css";

export default function DevelopersPage() {
  return (
    <main className={styles.page}>
      <h1>개발자용</h1>

      <section className={styles.card}>
        <h2>OS별 개발자 화면</h2>
        <p>
          <code>marker ui</code>는 결과를 주소창 없는 창으로 띄워요. 창은 OS에 들어 있는 도구를 빌려
          그려요.
        </p>
        <table className={styles.table}>
          <thead>
            <tr>
              <th>OS</th>
              <th>따로 설치</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>윈도</td>
              <td>없음 (Edge WebView2가 기본으로 있어요)</td>
            </tr>
            <tr>
              <td>맥</td>
              <td>없음 (WebKit이 기본으로 있어요)</td>
            </tr>
            <tr>
              <td>리눅스</td>
              <td>GTK 한 줄 설치가 필요할 수 있어요 (아래)</td>
            </tr>
          </tbody>
        </table>

        <h3>리눅스</h3>
        <p>화면이 있는 리눅스(우분투 예시)는 먼저 창 도구를 설치해요.</p>
        <pre className={styles.code}>
          sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-webkit2-4.1
        </pre>
        <p>
          그래도 창이 안 뜨거나, 화면이 없는 서버 · CI에서는 파일로 보면 돼요. 저장해서 브라우저로
          여세요.
        </p>
        <pre className={styles.code}>marker ui --out 결과.html</pre>
      </section>
    </main>
  );
}
