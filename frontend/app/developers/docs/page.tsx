// /developers/docs → 1단계(설치)로 보내요
import { redirect } from "next/navigation";
import { STEPS } from "@/components/dev/docsSteps";

export default function GuideIndex() {
  redirect(`/developers/docs/${STEPS[0].slug}`);
}
