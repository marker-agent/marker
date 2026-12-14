// D. 비교 (주소 /compare?base=5&target=7)
// ?뒤의 값은 params가 아니라 searchParams로 받아요.
export default async function ComparePage({ searchParams }) {
  const { base, target } = await searchParams;
  return (
    <h1>
      비교 #{base} → #{target}
    </h1>
  );
}
