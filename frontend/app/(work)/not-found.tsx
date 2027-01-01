// 없는 번호의 평가 · 테스트 케이스를 열었을 때
import Lost from "@/components/work/Lost";

export default function NotFound() {
  return <Lost title="찾는 평가가 없어요" text="지워졌거나 주소가 잘못됐을 수 있어요." />;
}
