// 첫 주소(/)는 소개 없이 바로 새 평가로 보내요. 소개는 /developers 하나만 있어요.
import { redirect } from "next/navigation";

export default function HomePage() {
  redirect("/check");
}
