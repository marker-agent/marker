// "개발자에게 보내기" 글. 리포트 내용을 봇 만든 사람이 읽을 글로 옮겨요.
import type { Report } from "@/lib/api";
import { FIXES, needsFix, sourceLabel, type FixKey } from "@/lib/labels";

export function devMemo(report: Report): string {
  const fixes = report.turns.filter(needsFix);
  const head = `[MARKER 검사 결과] ${report.bot.name} (${report.bot.version})\n\n채점한 질문 ${report.summary.judged}개 중 고칠 답이 ${fixes.length}개 있어요.`;
  if (fixes.length === 0) return head;

  const groups = (Object.keys(FIXES) as FixKey[])
    .map((key) => ({ ...FIXES[key], turns: fixes.filter((t) => t.verdict === key) }))
    .filter((g) => g.turns.length > 0)
    .sort((a, b) => b.turns.length - a.turns.length)
    .map((g, i) => {
      const lines = g.turns.map((t) => {
        const right = t.evidence
          ? `${t.evidence.text} (${sourceLabel(t)})`
          : (t.expectedAnswer ?? "문서에 없는 내용이에요. 모른다고 해야 맞아요.");
        return `- ${t.question}\n  봇 답: ${t.answer}\n  맞는 내용: ${right}`;
      });
      return `${i + 1}. ${g.name}: ${g.turns.length}개\n이렇게 고쳐 보세요: ${g.advice}\n\n${lines.join("\n")}`;
    });

  return `${head}\n\n${groups.join("\n\n")}\n\n한 번에 하나만 바꾸고 다시 검사하면 무엇이 도움이 됐는지 알 수 있어요.`;
}
