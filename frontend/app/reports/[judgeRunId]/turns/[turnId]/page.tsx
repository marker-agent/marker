// C-1. 문항 상세 (주소 /reports/7/turns/41)
export default async function TurnPage({ params }) {
  const { judgeRunId, turnId } = await params;
  return (
    <h1>
      채점 #{judgeRunId} · 문항 {turnId}
    </h1>
  );
}
