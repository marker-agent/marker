// 문서 (주소 /documents): 봇이 보는 문서와, 글자를 읽었는지
import { getDocuments, type RunStatus } from "@/lib/api";
import { orSoon } from "@/lib/orNotFound";
import DocumentTable from "@/components/DocumentTable";
import ComingSoon from "@/components/ComingSoon";
import SoonButton from "@/components/SoonButton";
import ui from "@/components/ui.module.css";

export const metadata = { title: "문서 · MARKER" };

export default async function DocumentsPage() {
  const documents = await orSoon(getDocuments());
  if (!documents) return <ComingSoon title="문서" />;
  const count = (status: RunStatus) => documents.filter((d) => d.status === status).length;

  return (
    <>
      <header className={ui.head}>
        <div>
          <h1 className={ui.title}>문서</h1>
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

      <DocumentTable documents={documents} />
    </>
  );
}
