# 다음 바이너리 판 체크리스트(12-23 착수)

통합 가지 `integrate-1223`. 규칙은 결함마다 재현 먼저 · 시험 먼저 · 변이 · 말뭉치 대조 · 적대적 검토다.

## 짓기
- [x] 말없이 틀린 덱 여덟(`next-silent-1223`) — `*END` 없는 덱 · `merge` 음수 부피와 두께 셸 · `ale` 겹침 · `strip` 뒤 셈 · CNRB CMO 실수 · `SEGMENT_GENERAL` · `*INCLUDE ±`
- [x] 동적 이완 넷 · 파트 지정 · 임시 덱 · ITYP 0 보간 구속 · `matdb` 겹친 제목 · `*END` 뒤 줄 · 굽은 셸 질량(`next-relax-1223`)
- [x] `refine` 의 쐐기 · 피라미드 · 사면체 1:3(`refine-split-1222`)과 검토 결함 열
- [x] `refine` — 응집층은 면 방향으로만 · 면 하중과 면 묶음도 나누기 · 파트를 안 적은 단계와 인클루드 파트 · 두 줄 두께 셸
- [x] `load select: tied` 는 제 파트 쪽만 · 바이너리 경고를 작업 경고로 · 이월 적용의 `new_part_velocity`
- [x] 첫 걸음에서 새로 찾은 결함(`merge` · `ale` · `restack` · `offset` · `replace` · `map` · 이완)
- [x] 솔버 내보내기 재검토의 고침(`export-int-1222`)
- [x] `select: direction` · pyKooCAE 가 찾은 셋(`matdb "*"` · `cclip` · `generate-var`)
- [x] `*ELEMENT_SOLID_H20` · 초기 응력 두 벌 경고 · 맨 앞 `strip` 과 거절의 차례 · `select: tied` 의 압력 부호
- [x] OpenRadioss — 정의가 없는 변수를 쓰는 카드를 뺀다(가지 export-int-1222 · 전체 회귀는 합친 뒤에)
- [x] `squeeze` `swelling` 의 온도 하중(`swelling_time`) · 새 곡선 번호가 표 · 함수와 겹치던 것 · `ready.main_deck` · `merge` 의 이름 붙인 묶음

## 검토와 올리기
- [x] 통합 가지에 모두 합치기 · 도움말 · 카탈로그 · 설명서
- [x] 내보내기 밖 C++ 의 적대적 검토(이 판이 들인 결함 0 · 앞 판부터 있던 것 15)
- [x] 그 열다섯과 `matdb` 의 `mid` + `match`(작은 값 아홉과 같은 뿌리 스무 자리 · 단계 사이 여섯 — 모두 합침)
- [x] 고치다 새로 나온 것 — 접착 요소 식 · 셸의 `bend` · `ale` 2차 파트 등 여섯(next-relax-1223) · 열팽창 카드 · `merge` 푸아송비 등 여섯(next-format-1223) · `boundary` 의 `dofx` · `wrap` 의 `axis` · 응력 재질 종류 등 열(next-steps-1223)
- [x] 내보내기의 적대적 검토(16건 — 말없이 틀림 일곱)
- [x] 그 16건 고침(가지 next-expfix-1223)
- [x] 통합 뒤 새 부분의 검토 셋(단계 사이 · 새 곡선 번호와 이완 · 이웃의 중간절점)과 거기서 나온 이 판의 결함 고침
- [x] 내보내기 고침(next-expfix-1223)을 합친 뒤 그 부분의 검토(13건 — 내보내기는 이 판에 처음 나가므로 모두 이 판에서 고친다)
- [x] 그 13건과 같은 뿌리에서 더 나온 것 고침(곡선 배율 · 시험 곡선으로 준 고무 · 카드 줄 끝의 주석 · 입자 접촉) — `ea8f5912` 로 합침
- [x] 합친 뒤의 마지막 검토 — 새로 만든 탈 넷(점용접 EH · 각 0 의 ROTATE · 엘보 보의 압력 줄 · 음수 칸의 말)과 앞부터 있던 셋(음수 배율 곡선 · 요소 없는 파트 · 소문자 변환)을 고침. 4,003 덱의 산출을 앞 바이너리와 견줘 고친 꼴만 바뀜
- [x] 말뭉치 대조(rc 가 바뀐 덱 · 산출이 바뀐 덱을 까닭별로) — 894 덱 · `21705a58` 로 쟀다. 그 뒤 내보내기 밖의 코드가 바뀌면 다시 잰다
- [x] 단위 345 · 전체 회귀 346(TetGen 켬 · 끔 · 호환 빌드) · 백엔드 · 콘솔
- [x] `build/linux/bin/KooRemapper` 를 바꿔도 된다는 답을 pyKooCAE 에서 받음(12-24 — v146 이 `5229ec13` 으로 끝났다. 이 판은 v147 몫)
- [x] 호환 빌드 · dev · 스모크 여섯 · Drive — `dist-20261224-074051Z`(코드 `2c5e0b45` · 바이너리 `cf8ec376`)
- [x] cae00 문서 §1-29 · 알림(포털 · StepForge · pyKooCAE · SmartTwinMCP)
