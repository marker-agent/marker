"use client";
// 내 봇의 "다시 검사". 검사한 뒤 문서가 바뀐 봇이면, 마우스를 올렸을 때 말풍선으로 알려 줘요.
// 휴대폰에서는 눌러서 가는 새 검사 화면에 같은 안내가 있어요.
import AgainIcon from "./AgainIcon";
import { PageLink } from "./PageSwap";
import { useBubble } from "./Tip";
import ui from "./ui.module.css";

type Props = { botId: number; bot: string; changed: boolean };

export default function AgainLink({ botId, bot, changed }: Props) {
  const { on, bubble } = useBubble<HTMLAnchorElement>("검사한 뒤 문서가 바뀌었어요.");
  return (
    <>
      <PageLink
        {...(changed && on)}
        href={`/check?bot=${botId}`}
        className={ui.go}
        aria-label={`${bot} 다시 검사`}
      >
        다시 검사 <AgainIcon />
      </PageLink>
      {changed && bubble}
    </>
  );
}
