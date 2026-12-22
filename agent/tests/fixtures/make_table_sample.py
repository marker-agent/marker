"""테스트용 표 PDF 만들기 (지어낸 데이터): `uv run python agent/tests/fixtures/make_table_sample.py`

table-sample.pdf 1쪽
  표 위 제목 줄 + 합친 칸이 있는 표 하나 + 표 아래 글
    | 구분 | 수수료(원)        | 적용시기  |      ← '구분' · '적용시기'는 두 줄을 합친 칸, '수수료(원)'은 두 열을 합친 칸
    |      | 평일   | 주말     |          |
    | 관광 | 100    | 150      | 2025년부터 |   ← '2025년부터'는 관광 · 유학 두 줄을 합친 칸
    | 유학 | 200    | 250      |          |
    | 취업 | 300    | 350      | 2026년부터 |
"""

from pathlib import Path

import pymupdf

OUT = Path(__file__).parent / "table-sample.pdf"
X = [72, 172, 272, 372, 492]  # 열 경계 4열
Y = [150, 180, 210, 240, 270, 300]  # 줄 경계 5줄


def main():
    doc = pymupdf.open()
    pg = doc.new_page(width=595, height=842)
    font = {"fontname": "korea", "fontsize": 11}
    pg.insert_text((72, 120), "표 1. 은하 체류 수수료 기준", **font)
    pg.insert_text((72, 138), "[단위: 원]", **font)

    def h(y, x0, x1):
        pg.draw_line((x0, y), (x1, y))

    def v(x, y0, y1):
        pg.draw_line((x, y0), (x, y1))

    # 가로선: 맨 위 · 맨 아래 · 줄마다. 합친 칸 안은 긋지 않음
    h(Y[0], X[0], X[4])
    h(Y[1], X[1], X[3])  # '구분' · '적용시기' 안에는 1번 줄 선 없음
    h(Y[2], X[0], X[4])
    h(Y[3], X[0], X[3])  # '2025년부터' 안에는 선 없음
    h(Y[4], X[0], X[4])
    h(Y[5], X[0], X[4])
    # 세로선: 바깥 · 열마다. '수수료(원)' 안(첫 줄)에는 2번 열 선 없음
    v(X[0], Y[0], Y[5])
    v(X[1], Y[0], Y[5])
    v(X[2], Y[1], Y[5])
    v(X[3], Y[0], Y[5])
    v(X[4], Y[0], Y[5])

    def put(x, y, s):
        pg.insert_text((x + 6, y + 19), s, **font)

    put(X[0], Y[0] + 15, "구분")
    put(X[1], Y[0], "수수료(원)")
    put(X[3], Y[0] + 15, "적용시기")
    put(X[1], Y[1], "평일")
    put(X[2], Y[1], "주말")
    for i, (a, b, c) in enumerate(
        [("관광", "100", "150"), ("유학", "200", "250"), ("취업", "300", "350")]
    ):
        put(X[0], Y[2 + i], a)
        put(X[1], Y[2 + i], b)
        put(X[2], Y[2 + i], c)
    put(X[3], Y[2] + 15, "2025년부터")
    put(X[3], Y[4], "2026년부터")
    pg.insert_text((72, 340), "수수료는 입국 심사 때 냅니다.", **font)
    doc.save(OUT)
    print(OUT)


if __name__ == "__main__":
    main()
