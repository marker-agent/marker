"""MARKER Agent (실험, 12/19): 약점을 따라 파고드는 챗봇 검증 에이전트.

판단은 Agent, 채점은 고정 Harness.

    Explore 모드    시드 질문 → 봇 → 고정 채점 → Planner가 다음 행동 고르기
                   (경계값 · 예외 찌르기, 참조 따라가기, 근거 다시 찾기, 끝내기) → 예산 · 종료
                   → 찾은 약점을 회귀 시험지(suite)로 내보냄
    Regression 모드 고정 시험지를 그대로 실행 → 이전 실행과 비교 (해결 · 유지 · 신규)

부품
- harness.py   고정 채점: 직접 채점(A) + 모범 답 채점(m3.2.4) Fusion + 코드 방향 검사.
               둘이 엇갈리면만 근거를 넓혀 한 번 더 (Router)
- rag.py       Modular RAG (탐색용): Hybrid · Query Rewriting · Adaptive · Iterative · Recursive(참조 따라가기)
- probes.py    탐색 질문 만들기 (원문 인용 + 의도한 답, 인용은 코드로 확인)
- planner.py   다음 행동 고르기: Decider(Jev 자리) → 확신이 낮으면 LLM Planner
- agent.py     Explore · Regression 루프, 예산 · 종료
- state.py     실행 상태 · 저장 (runs/<run_id>/)
- report.py    리포트 · 실행 비교
- mcp_server.py  MCP 도구 (선택 설치 --extra agent)
- cli.py       명령줄: python -m marker_agent ...

채점 규칙과 판정 이름은 docs/judging.md · data-format.md 그대로. 근거는 MARKER가 직접 찾은 원문 쪽만 쓴다.
"""
