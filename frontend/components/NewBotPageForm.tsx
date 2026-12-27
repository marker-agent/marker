"use client";
// 주소(/bots/new)로 바로 들어왔을 때의 봇 등록. 등록하면 내 봇으로 가요.
import { useRouter } from "next/navigation";
import NewBotForm from "./NewBotForm";

export default function NewBotPageForm() {
  const router = useRouter();
  return <NewBotForm onDone={() => router.push("/bots")} />;
}
