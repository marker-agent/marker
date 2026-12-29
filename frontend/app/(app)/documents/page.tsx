// 문서 (주소 /documents): 봇이 보는 문서와, 글자를 읽었는지
import { getDocuments } from "@/lib/api";
import { orSoon } from "@/lib/orNotFound";
import PageHead from "@/components/PageHead";
import DocumentTable from "@/components/DocumentTable";
import ComingSoon from "@/components/ComingSoon";
import SoonButton from "@/components/SoonButton";
import ui from "@/components/ui.module.css";

export const metadata = { title: "문서 · MARKER" };

export default async function DocumentsPage() {
  const documents = await orSoon(getDocuments());
  if (!documents) return <ComingSoon title="문서" />;

  return (
    <>
      <PageHead title="문서">
        <SoonButton dark message="문서 올리기는 준비 중이에요.">
          + 문서 올리기
        </SoonButton>
      </PageHead>

      <DocumentTable documents={documents} />
    </>
  );
}
