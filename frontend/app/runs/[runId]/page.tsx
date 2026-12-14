// B. 실시간 테스트 (주소 /runs/3)
export default async function RunPage({ params }) {
  const { runId } = await params;
  return <h1>실시간 테스트 #{runId}</h1>;
}
