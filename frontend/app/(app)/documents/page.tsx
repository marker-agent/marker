// 문서 (주소 /documents): 봇이 보는 문서와, 글자를 읽었는지
import { getDocuments, type RunStatus } from "@/lib/api";
import { orSoon } from "@/lib/orNotFound";
import ComingSoon from "@/components/ComingSoon";
import SoonButton from "@/components/SoonButton";
import Tip from "@/components/Tip";
import ui from "@/components/ui.module.css";

const STATUS: Record<RunStatus, string> = {
  queued: "기다리는 중",
  running: "읽는 중",
  done: "읽음",
  failed: "글자를 못 읽었어요",
};

export const metadata = { title: "문서 · MARKER" };

export default async function DocumentsPage() {
  const documents = await orSoon(getDocuments());
  if (!documents) return <ComingSoon title="문서" />;
  const count = (status: RunStatus) => documents.filter((d) => d.status === status).length;

  return (
    <>
      <header className={ui.head}>
        <div>
          <div className={ui.titleRow}>
            <h1 className={ui.title}>문서</h1>
            <Tip about="못 읽는 문서">
              종이를 스캔한 PDF는 그림이라서 글자를 못 읽을 수 있어요. 그림 속 글자 읽기는 준비
              중이에요.
            </Tip>
          </div>
          <p className={ui.meta}>답이 맞는지 볼 때 근거로 쓰는 문서예요.</p>
        </div>
        <SoonButton dark message="문서 올리기는 준비 중이에요.">
          + 문서 올리기
        </SoonButton>
      </header>

      <div className={ui.sum}>
        <div>
          문서 <b>{documents.length}</b>
        </div>
        <div>
          읽음 <b>{count("done")}</b>
        </div>
        <div>
          읽는 중 <b>{count("queued") + count("running")}</b>
        </div>
        <div>
          못 읽음 <b>{count("failed")}</b>
        </div>
      </div>

      <section aria-label="문서 목록" className={ui.tableCard}>
        <div className={ui.scroll}>
          <table className={ui.table}>
            <thead>
              <tr>
                <th scope="col">문서</th>
                <th scope="col">쪽 수</th>
                <th scope="col">상태</th>
              </tr>
            </thead>
            <tbody>
              {documents.map((doc) => (
                <tr key={doc.documentId}>
                  <td>
                    <b>{doc.filename}</b>
                  </td>
                  <td className={ui.nowrap}>{doc.pages === null ? "–" : `${doc.pages}쪽`}</td>
                  <td>{doc.status === "failed" ? <b>{STATUS.failed}</b> : STATUS[doc.status]}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {documents.length === 0 && <p className={ui.empty}>아직 올린 문서가 없어요.</p>}
      </section>
    </>
  );
}
