# 눌린 부품의 초기응력을 풀어 낙하 덱으로 — `relaxbundle` · `relaxjudge` · `statetransfer` (2026-12-27)

체크리스트 `relax-bundle-1227.checklist.md` · 맥락 `relax-bundle-1227.context-notes.md`.

## 1. 무엇을 왜
세트 CAD 에 겹쳐 그려진 폼 · 테이프를 누르면 부품마다 응력이 나오지만 이웃과 균형이 맞지 않는다. 떨어뜨리기 전에 한 번 풀어야 한다. 덱 전체를 풀면 오래 걸리고, 손으로 자르면 접촉이
조용히 빠지고, 정상 종료를 풀린 것으로 잘못 읽고, dynain 을 통째로 끌어오면 절점이 두 번 정의된다. 그 네 자리를 명령 셋으로 막는다.

## 2. 꼴
```yaml
# relaxbundle                            # relaxjudge                      # statetransfer
model: full_pressed.k                    # results: run/                   # model: drop.k
core: [20, 30, 40]                       # bundle: bundle/bundle.json      # dynain: run/dynain
neighbors: {rings: 1, touching: true}    # manifest: part.prestress.json   # parts: [20, 30, 40]
fix_far_boundary: true                   # output: judge.json              # rotate: {axis: [0, 0, 1], angle: 90}
solver: implicit                         #                                 # manifest: judge.prestress.json
relax_time: auto                         #                                 # output: drop_relaxed.k
contact: {tied_install: as_sliding}
output: bundle/
```

## 3. 지을 것
- `src/commands/relax_kit.{h,cpp}` — 셋이 같이 쓰는 것(설정 읽기 · 이력 · 지문 · 끝 코드).
- `src/commands/relaxbundle.{h,cpp}` · `relaxjudge.{h,cpp}` · `statetransfer.{h,cpp}`.
- 도움말 · 설명서 §56 ~ §58 · 카탈로그 · 플랫폼 이름표 · 스모크 · 예제 · 회귀 셋.

## 4. 끝난 것으로 보는 기준
- 합성 적층에서 맞는 부품만 잘리고 안쪽 접촉 수가 원래와 같다. 떠 있는 부품은 이름과 함께 끝 코드 4 다.
- 판정 — 잘 풀린 것은 합격, 끝 시각에서 끊겨 움직이는 것과 다시 무너지는 것은 불합격, 출력이 빠진 것은 판정 못 함이다.
- 옮기기 — 좌표 · 응력이 0.1 % 안, 두 번 정의 0, 강체 절점 불변, 90도 · 30도에서 응력이 R S R^T, 붙은 수를 바르게 읽음, 짝 없는 요소는 거절이다.
- 있던 회귀가 그대로 초록이다.
