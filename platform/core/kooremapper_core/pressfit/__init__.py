# 억지끼움 앞단 — 부품 앱의 묶음과 사람이 적은 값을 모아 pressmap 설정을 만든다(플랫폼 REST · MCP 가 함께 쓴다)
"""계약은 HWAXPortal `docs/press-fit/contract.md`(1.1) — `flatpart/1` 보기(§2) · `setinstall/1`(§3).

- `parts.read(box, extra)` 앱 JSON 이나 손으로 쓴 `flatpart/1` → 한 벌의 보기 + 거절 까닭 · 모르는 칸 · 빈칸
- `setinstall.read(box)` StepForge 묶음 검사
- `config.build(...)` 둘을 합쳐 pressmap 설정. 꼭 필요한 것이 빠지면 설정 대신 누가 무엇을 적어야 하는지 돌려준다

표준 라이브러리만 쓴다. 파일을 쓰지 않는다 — 만든 글은 돌려주고 저장은 부르는 쪽이 한다.
"""
