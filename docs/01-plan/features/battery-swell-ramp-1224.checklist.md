# `battery` 부풂 온도 올리기 — 체크리스트

## 짓기
- [x] 시험 먼저 — `test_battery_swell_ramp.py` 24 항 가운데 18 항이 옛 바이너리(`cf8ec376`)에서 빨갛다
- [x] 온도 곡선 · 이미 부푼 사슬 · `dr_endtim` 검사
- [x] `contact` 의 `detect` 전용 키 경고(단독 · `assemble` 같은 글) · `test_contact_detect_exclude.py` X-6
- [x] 배터리 예제 19 덱 대조(온도 곡선만 바뀜) · 다른 mode 24 덱은 바이트까지 같음
- [x] 도움말 · 카탈로그 · 설명서

## 검토와 올리기
- [x] 적대적 검토 — 지적 여섯
- [x] 온도로 부풀리는 phase 2 데크에서 열 해석 카드를 뺀다(R-6) · 곡선 끝 · `dr_endtim` 검사의 범위(R-7)
- [x] `assemble` 의 `contact` `create` 가 `pids` 를 다 쓴다(X-7) · `assemble` 의 battery 경고 둘(R-5)
- [x] 단위 345 · 전체 회귀 347 · 백엔드(알려진 환경 실패 여덟뿐) · MCP 계약 40 — 바이너리 `15ff0c89`(코드 bd496e7e)
- [x] mode × phase × 종류 × 사슬 62 조합을 `cf8ec376` 과 대조 — 온도 곡선과 부푸는 phase 2 의 열 해석 카드만 바뀐다
- [ ] pyKooCAE 의 v147 굽기가 끝났다는 알림(그 전에는 `build/linux/bin` 을 바꾸지 않는다)
- [ ] 호환 빌드 · dev · 스모크 · Drive
- [ ] cae00 문서 §1-30 · 알림
