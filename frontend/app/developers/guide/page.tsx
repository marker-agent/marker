// /developers/guide → 1단계(설치)로 보내요
import { redirect } from "next/navigation";
import { STEPS } from "@/components/dev/guideSteps";

export default function GuideIndex() {
  redirect(`/developers/guide/${STEPS[0].slug}`);
}
