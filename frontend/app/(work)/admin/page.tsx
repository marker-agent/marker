// 관리자 (주소 /admin?tab=runs). 서버 API가 아직 없어서 예시 데이터로 볼 때만 열려요.
import ComingSoon from "@/components/ComingSoon";
import AdminView from "@/components/work/AdminView";
import { getAdmin } from "@/lib/api";
import { orSoon } from "@/lib/orNotFound";

export const metadata = { title: "관리자 · MARKER" };

export default async function AdminPage() {
  const admin = await orSoon(getAdmin());
  return admin ? <AdminView admin={admin} /> : <ComingSoon title="관리자" />;
}
