// 제목 위의 "← 리포트"
import { PageLink } from "./PageSwap";
import ui from "./ui.module.css";

export default function BackLink({ href, children }: { href: string; children: string }) {
  return (
    <PageLink href={href} className={ui.back}>
      ← {children}
    </PageLink>
  );
}
