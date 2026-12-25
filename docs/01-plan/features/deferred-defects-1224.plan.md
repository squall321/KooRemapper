# 그다음 바이너리 판 목록(12-24)

`next-binary-1223` 판을 지으며 찾았지만 넣지 않은 것이다. 모두 앞 판(`5229ec13`)에도 있던 것이다. 이 판은 맡긴 고침까지만 넣고, 그 뒤로는 이 판이 들인 결함만 고친다.
재현한 사람의 보고를 옮긴 것이라 착수할 때 다시 잰다. 「읽음」 은 코드로만 본 것이다.

## 1. 말없이 틀리는 것(종료 코드 0)

접촉 · 경계
- [ ] `assemble` 의 `contact detect` 에서 `include` 의 뜻이 단독과 다르다. 단독은 고른 파트와 남은 이웃 전부, `assemble` 은 고른 파트끼리만이다. 어느 쪽이 맞는지 먼저 정한다.
- [ ] 같은 자리에서 `slave` · `master` 를 짚고 `exclude` 를 함께 적으면 단독은 짚은 쌍을, `assemble` 은 `exclude` 의 나머지 모두를 쓴다.
- [ ] `boundary` 의 `dofx: 5` · `-1` 처럼 1 · 0 이 아닌 수를 카드에 그대로 쓴다.
- [ ] `assemble` 안의 빈 목록(`load` · `boundary` · `rbe` · `contact`)은 아무것도 안 한다. 단독 명령은 넷 다 rc 1 이다.

초기 응력 · 재질
- [x] ★(다음 판 — `battery-side-prestress-1224.plan.md` · 사용자 결정 12-24) `prestress` 와 `assemble` 의 `replace` 가 초기 응력을 요소가 돌아간 만큼 돌리지 않는다. 적힌 값은 편 메시 좌표의 응력(2차 피올라 · 키르히호프)이고, `*INITIAL_STRESS_SOLID` 는 지금 자리의 전역 성분을 받는다(다른 세션의 보고 · 12-24 에 따로 세어 맞춰 봄). 12.6 도 돌아간 요소에서 적힌 값은 xx -24180 · yy -10420 · xy 0, 전역 값은 xx -14690 · yy -18633 · xy -4760 이다. 회전이 없으면 방향은 맞지만 부피 변화만큼 크기가 다르다. 권하는 고침은 `σ = F S Fᵀ / J` 로 옮겨 적는 것이다. 핵심 명령의 숫자가 바뀌므로 사용자 결정이 먼저다.
- [ ] 같은 문제가 `offset` 의 `prestress_mode: dual_offset` 에도 있다(요소 자기 축의 성분을 적는다). 아래 dual_offset 줄의 식과 함께 정한다. `squeeze` · `bend` 는 전역 축으로 세고 권취는 돌려서 적어 해당이 없다.
- [ ] 맨 위 `material:` 에 `nu: 0`(또는 범위 밖)을 주면 함께 준 E 까지 버리고 덱의 재질로 센다(`assemble` · 단독 `squeeze`).
- [ ] PR 이 0.5 보다 큰 재질로 `squeeze` · `bend` · `indent` 가 응력을 쓴다. 0.6 이면 부호까지 뒤집힌다.
- [ ] 두께 방향 한 층뿐인 솔리드의 `bend`(`mode: stress`) · `indent`(`stress: true`)는 응력이 모두 0 인데 말이 없다.
- [ ] `wrap` 이 셸 파트에 `*INITIAL_STRESS_SOLID` 를 쓴다.
- [ ] `formstrain` 의 대상을 안 적으면 옵션 `*PART` 의 셸 파트를 건너뛴다.
- [ ] `offset` 의 `prestress_mode: dual_offset` — 바깥 면이 어디로 가야 하는지 글끼리 다르다(안내서는 `inner_offset / thickness` 압축, 계획 문서는 「Same displacement for now」). 식을 정해야 고칠 수 있다. 이 판은 0 인 요소 수를 [WARN] 으로 말한다.
- [ ] `matdb` 의 `match` · `match_part` 규칙이 아무것도 못 맞춰도, 모든 재질이 다른 규칙에 맞으면 말이 없다. `target_pids` 가 고르지 않은 재질을 가리키는 `mid` 규칙도 같다.
- [ ] 두 걸음의 `replace` · `strip *ELEMENT` 는 덱에 이미 있는, 지운 요소를 가리키는 `*INITIAL_STRESS` 를 말없이 둔다.
- [ ] 지수 글자를 뺀 실수(`2.1000+5`)를 공용 리더가 2.1 로 읽는다. 초기 응력 쪽은 막았고 `modelmeta` 등에 남아 있다. LS-DYNA 가 이 꼴을 받는지는 매뉴얼에서 확인하지 못했다.

배터리
- [x] ★(다음 판 — `battery-phase2-swell-1224.plan.md` · 사용자 결정 12-24) 사슬이 아닌 `phase: 2` 덱의 부풂은 `*INITIAL_STRAIN_*` 뿐이다. 이 카드는 후처리 전용이라(Vol_I 28-73) 매뉴얼대로면 그 덱도 부풀지 않는다(12-24 확인). `mode: swell` 처럼 온도로 부풀릴지, 그 뒤에 압입을 줄지 사용자가 정한다.
- [x] ★(다음 판 — 같은 계획 · 열 해석을 끈다) `phase: 2` 덱은 열-구조 연성 해석(SOLN 2)을 켜는데 전해질 · PCM · 압입자 · 바닥판 파트에 열 재질(TMID)이 없다. 매뉴얼은 그 해석에서 솔리드 · 셸 · 두께 셸 파트 모두에 열 재질을 요구한다(Vol_I `*PART` 의 TMID · 12-24 확인, 솔버로는 재지 못했다). 온도로 부풀리는 덱은 열 해석을 켜지 않아 풀렸고, `use_dynain` 인 `phase: 2`(`swell` 이 아닐 때)와 `swelling.enabled: false` 인 `phase: 2` 가 남았다. `no_thermal: true` 도 열 해석을 끄지 않는다. 열 해석을 끌지, 모자란 파트에 열 재질을 줄지 사용자가 정한다.
- [ ] `phase: 1` 의 압입 곡선은 `ramp_time` 뒤에 남는 시간이 10 % 이하면 유지 점을 적지 않는다. 하중 곡선은 끝점 뒤에서 0 이라(Vol_I 17-100 비고 5) 그 사이 압입자가 처음 자리로 돌아간다(`hold: true` 인데도).
- [x] ★(다음 판 — 같은 계획) 권취의 `mode: side` 는 셀을 누르지 않는다. 압입자가 셀 아래, 바닥판 속(z -9.75 ~ -1.75)에 놓이고 X 로 1.1 mm 움직인다. 셀은 z -0.75 보다 위다(`n_winds: 2` · 12-24 에 상자로 잼). 적층은 셀 옆(x 67.4)에 놓여 누른다. 압입자를 셀 옆으로 옮기면 산출이 바뀌므로 사용자 결정이 먼저다.
- [x] ★(다음 판 — 같은 계획 · SPC 에서 X 를 푼다) `mode: side` 의 압입자는 누르는 X 방향이 `*BOUNDARY_SPC_SET` 으로도 묶여 있다(적층 · 권취 · 같은 절점 세트 2). 강체에 둘이 함께 걸릴 때 어느 쪽이 이기는지 솔버로 보거나, SPC 에서 그 방향을 푼다.
- [x] (다음 판 — 같은 계획) `battery` 의 `plate_gap` 은 읽기만 하고 쓰지 않는다. 0 · 0.1 · 5 의 덱이 같다. 처음 틈은 `indenter.offset` 과 파우치의 두께로 정해진다(적층 dent 기본값에서 바깥 면까지 1.0 mm 라 기본 압입 1.1 mm 는 닿은 뒤 0.1 mm 를 더 갔다. 전에 적은 1.076 은 파우치 중심면까지의 거리다).
- [x] (다음 판 — 같은 계획) 권취 파우치의 모서리 반지름(`pouch.r_fillet`)이 셀 두께의 절반보다 크면 파우치 윗면이 솟거나 아랫면에 겹쳤다(기본 2.0 에서 9 바퀴 이하).
- [x] (다음 판 — 같은 계획 · 검토가 찾음) `mode: bare` 의 외압이 파우치를 바깥으로 당겼고 적층 아랫면의 세그먼트가 반대로 향했다. `airbag_fill` 의 세그먼트도 적층은 모두, 권취는 양 끝면이 안을 봤다.
- [ ] ★`dent` · `side` 덱에 셀을 받치는 것이 없다. 절점 세트 1(`Fix_Bottom_Edge`)을 짓지만 묶지 않고, 바닥판과 셀 사이의 접촉도 없다(덱의 접촉 카드를 모두 셈 · 12-24). 본이 된 생성기(`KooDynaAdvanced/Battery_source_4`)는 `dent` 에 「Ground Plate to Cell」 접촉을, 옆 충돌에 세트 1 의 고정을 썼다. 지금은 압입자가 자유로운 셀을 밀고 셀이 바닥판을 지나갈 수 있다. 권하는 고침은 그 둘을 되살리는 것이다. 사용자 결정이 먼저다.
- [ ] 권취의 `ground_plate.gap` 을 파우치 중심면에서 잰다(바깥 면보다 0.0765 mm 가깝다). 적층은 바깥 면에서 잰다.
- [ ] `side` 의 원통(반지름 4)이 얇은 셀에서 바닥판의 부피와 겹친다. 강체끼리이고 접촉이 없어 풀이에는 영향이 없다. 바닥판 접촉을 되살릴 때 함께 본다.
- [ ] 본이 된 생성기의 tied 접촉 가운데 우리 덱에 없는 것 — 적층은 PCM 과 탭(`*CONTACT_TIED_NODES_TO_SURFACE` 둘), 권취는 파우치와 감은 층(`*CONTACT_TIED_SURFACE_TO_SURFACE` 둘). 덱에서 세면 PCM 은 어느 파트와도 절점을 나누지 않아 떠 있고, 권취는 탭 · PCM · 파우치가 모두 그렇다(자기 접촉에만 들어 있다). 위의 받침과 함께 정한다.
- [ ] 저장소 예제의 `*.dynain`(`examples/arc30` · `shellmap_arc` · `shellmap_spline` · `replace_test`)은 2026-02 ~ 09 의 산출이라 카드 폭과 응력이 옛 꼴이다. `arc30_mapped.k` 는 요소 600 개의 부피가 모두 음수다(지금 `map` 으로 다시 만들면 양수 · `test_strict_gate` 가 음수 부피의 본보기로 쓴다). 예제 산출을 다시 만들고 그 시험의 본보기를 옮긴다.
- [ ] `prestress` 는 10 절점 사면체 메시를 「솔리드 전용」 이라는 글로 거절한다. 까닭이 다르다. 2차 요소의 응력을 셀지, 글만 고칠지 정한다.
- [ ] `assemble` 의 `replace`(`prestress: true`)는 새 요소가 모두 뒤집혀도 `[WARN]` 만 하고 rc 0 이다. 단독 `prestress` 는 rc 1 이다.
- [ ] `assemble` 이 쓰는 dynain 의 머리 주석이 늘 「Strain type: Engineering」 이다. 카드 값에는 영향이 없다.
- [ ] `phase: 1` 의 `ramp_time` 이 0 이하면 압입 곡선의 시간이 늘지 않는 덱을 rc 0 으로 낸다. `phase: 2`(dynain 없이)는 rc 1 이다.
- [ ] 집전체 재질(Johnson-Cook)의 기준 온도가 298.15 인데 부풂의 온도는 0 ~ 1 이다. 온도에 따라 바뀌는 물성은 전체 온도를 쓴다(Vol_I 33-169). 영향은 솔버로 봐야 한다.
- [ ] `battery` 의 `mode: bare` 압력 곡선이 `dr_endtim` 에서 끝난다. 하중 곡선은 범위 밖에서 0 이라(Vol_I 17-100) 해석 시간을 늘리면 압력이 사라진다. `dr_endtim: 0` 이면 시간이 늘지 않는 곡선을 쓴다.
- [ ] `assemble` 의 battery 온도 하중은 모든 절점(NSID 0)에 걸린다. 기존 덱에 온도 하중이 있거나 부푸는 battery 가 둘이면 겹치고, 지금은 `[WARN]` 으로 말하기만 한다. battery 절점 세트에만 걸면 풀린다.
- [ ] 파우치 초기 응력이 옆면에도 전역 xx = yy 로 들어간다. 옆면에서는 면 밖 응력이 된다. E 도 준 `materials.pouch.E` 가 아니라 상수 70000 이다.
- [ ] `merge_cc` 의 0.4 : 0.6 이 준 집전체 두께를 따르지 않는다.

그 밖
- [ ] `extract_surface` 의 `face: top` · `bottom` 이 0.001 도만 기울어도 옆면을 넣는다. 문턱 없이 부호만 본다(8 장이어야 할 셸이 20 장).
- [ ] 이미 2차인 파트 옆의 1차 파트를 `refine` 하면 맞닿은 면의 중간절점이 두 벌이 된다(2차로 올릴 때의 같은 결함은 이 판에서 고친다).
- [ ] ELFORM -1 · -2 파트의 `restack` 이 새 층에 ELFORM 1 을 적는다. ELFORM 2 는 물려준다.
- [ ] `update`(dynain 좌표)가 `_ORTHO` 요소를 돌려도 A · D 는 그대로다. `squeeze` · `bend` · `warpage` · `indent` · `applyfold` 는 돌린다.
- [ ] `disconnect full` 뒤의 `elform` 이 「changed to 1」 이라 말하지만 섹션은 PERI 48 그대로다. 파트 하나만 고르면 그 파트만 솔리드 섹션으로 되돌아간다.
- [ ] 한 `assemble` 에 `database` 를 두 번 적으면 `*DATABASE` 카드가 두 벌 나간다.
- [ ] `matdb` 의 `match_part` 가 서른 칸보다 짧은 `*PART` 줄(왼쪽 맞춤 · 쉼표)을 건너뛰고 「No DB match」 라고 틀린 까닭을 댄다.
- [ ] 같은 셸에 응력을 두 번 짓는 `wrap` · `formstrain` · `indent` 는 한 번에와 두 걸음의 응력 카드 수가 다르다(16 대 24). 어느 쪽이 맞는지 정한다.
- [ ] `*NODE_TRANSFORM` · `*NODE_SCALAR` · `*NODE_RIGID_SURFACE` 가 첫 `*NODE` 보다 앞에 있으면 `assemble` 이 새 절점을 그 블록 아래에 적는다(`refine` · `disconnect`). 말뭉치 310 덱에는 없다.
- [ ] 파트를 적지 않은 `elform 19` · `20` 이 보통 파트를 모두 응집 요소로 바꾼다. 막을지 정한다.
- [ ] `implicit` 의 `dctol` · `dt0`, `relax` 의 `drtol` 에 음수를 주면 기본값을 쓴다.
- [ ] `moveToSectionCopies` 가 `*PART_COMPOSITE` 의 ELFORM 칸을 SECID 로 읽어 쓸데없는 섹션 사본을 지을 수 있다(읽음).
- [ ] `dynain_embed: true` 에서 `squeeze` 뒤 `strip *INITIAL_STRESS_SOLID` 는 한 번에와 두 걸음이 다를 수 있다(읽음).
- [ ] 옛 꼴로 적힌 열팽창 카드(LCID 0 · MULT 1.0 다음 줄에 계수)를 `info --strict` 가 말해 줄지 정한다.
- [ ] `matdb` 의 `match_part` 와 함께 적은 `match: all` 이 `*` 로 읽히지 않는다. 이름에 「all」 이 든 첫 DB 재질(Alloy …)로 바뀐다.
- [x] `battery` 의 `mode: swell` 이 온도 하중의 곡선을 처음부터 1 로 둔다. 앞 절반에 0 → 1 로 올린다 — `battery-swell-ramp-1224.plan.md`(사용자 결정 12-24).
- [ ] `squeeze` 설정에 흐름 매핑으로 적은 `relax: {…}` · `material: {…}` 를 글 없이 버린다.
- [ ] `load` · `matswap` 이 매개변수(`&이름`)로 적은 곡선 번호를 세지 못한다. 새 번호가 그 값과 겹칠 수 있는데 말하지 않는다(`squeeze` 는 이 판에서 말한다).
- [ ] `*DEFINE_TABLE_MATRIX` 가 표 번호 다음 번호들을 곡선 번호로 쓰는지 솔버로 본다(Vol_I 17-443 의 예). 그렇다면 새 곡선 번호가 그것을 건너뛰어야 한다.
- [ ] ★`matswap` 이 섹션 · 재질을 나눠 쓰는 `*PART_CONTACT` 파트를 보지 못하고 그 `*SECTION` · `*MAT` 을 지운다. 남은 파트가 없는 카드를 가리킨다.
- [ ] ★한 `assemble` 에서 `extract_surface` 로 뽑은 셸은 원래 파트의 재질 번호를 쓰는데, 뒤의 `matswap` 이 그것을 보지 못하고 같은 번호에 새 재질을 적는다. 탄성이어야 할 표면 셸이 고무가 된다. 두 걸음으로 돌리면 맞다. 위의 `*PART_CONTACT` 와 같은 함수(`mw_isSharedExcludeSet`)이니 함께 고친다.
- [ ] `quad8` 뒤의 `replace` 가 아무도 쓰지 않는 중간절점을 남긴다. 풀이에는 영향이 없다.
- [ ] 빈 칸이 든 쉼표 `*NODE` 줄은 절점이 통째로 빠진다. `info` 가 말하고 덱을 쓰는 op 은 rc 1 이다.
- [ ] `*SECTION` 이 인클루드에 있고 옵션 없는 20 절점 덱의 `merge` · `refine` 이 둘째 절점 줄(N11 ~ N20)을 고아로 남긴다.
- [ ] 옵션 없는 20 절점 덱에서 `elform 1` · `disconnect full` 다음 `matswap` · `disconnect full` 을 한 번에 돌리면 둘째 절점 줄이 없는 파트의 요소로 읽힌다.
- [ ] 섹션이 주 덱에 있고 인클루드의 20 절점 카드에 옵션이 없으면, 둘째 절점 줄을 요소로 세어 없는 파트를 말하며 rc 1 이다. 파트를 적으면 돈다.
- [ ] 변환 옵션(`_H8TOH20` …) 파트의 `elform 1` 과 `split` · `merge` · `refine` 을 한 번에 돌리면 변환 옵션이 1차 ELFORM 아래 남는다.
- [ ] `_H8TOH20` 파트의 `hex20` 다음 `split` 은 한 번에는 rc 0, 나눠 돌리면 rc 1 이다.
- [ ] 20 절점 육면체 파트에 `elform 10` · `13`(사면체)을 주면 부피 0 사면체를 쓴다.
- [ ] `offset` 의 czm 파트가 가리키는 `*MAT` 이 없는데 말하지 않는다. `matswap` 뒤의 두께 셸 czm 은 두 섹션이 같은 SECID 를 쓴다.
- [ ] 한 실행에서 경계 면의 셸을 `refine` 한 뒤 옆 솔리드를 2차로 올리면, 이미 2차인 이웃의 중간절점 대신 `refine` 이 지은 절점을 쓴다. 두 파트가 꼭짓점만 이어진다.
- [ ] 인클루드 한 파일에서 2차 셸과 그 뒤의 솔리드가 같은 요소 번호를 쓰면, 2차로 올릴 때 그 셸을 보지 못하고 새 중간절점을 짓는다. 경고가 없다.
- [ ] 1차 ELFORM(16 등)에 8 절점을 적은 셸(두께 셸을 셸로 바꿔 적은 덱)에 `elform 23` · `24` 를 걸면 섹션 번호만 바뀐다. 뒤 네 절점이 그때부터 중간절점으로 읽혀 요소가 망가진다. 경고가 없다.
- [ ] `merge` 가 강체 재질(`*MAT_RIGID` · 이 판부터 `*MAT_RIGID_DISCRETE`)의 파트를 탄성 재질로 섞고 말하지 않는다. 말하거나 막는다.

솔버 내보내기
- [ ] 재질 표가 허니컴의 E(다 눌린 뒤의 값)를 그대로 쓴다.
- [ ] `_ID` 카드의 둘째 벌부터는 제목이 `&` 로 시작하면 자료 줄로 읽는다.
- [ ] 암호로 적은 카드의 글이 앞 카드의 자료로 읽혀 낸 파일에 그대로 적힌다.
- [ ] `*SET_NODE_ADD` 가 변수 때문에 읽지 못한 세트를 더하면 모자란 목록을 온전한 것으로 준다. Abaqus · ANSYS 에서 드러나는지는 재지 않았다.
- [ ] `*MAT_ADD_EROSION` 의 곡선 칸과 MID 가 덱에 없는지 보지 않는다.
- [ ] 더 잘 옮길 수 있는 것 — `*LOAD_BODY_RX` · `_RY`(좌표계를 돌려 `_RZ` 로), 077_H 를 쓰는 셸, 이름에 옵션이 붙은 재질, 치수가 0 인 보 단면, `*CONSTRAINED_SPOTWELD`, `*DEFINE_FRICTION_ORIENTATION`, 비스듬한 스프링 방향, 입자만 있는 덱. 지금은 빼고 말하거나 rc 1 이다.
- [ ] 칸이 좁은 요소 줄 뒤에 빈 칸이 80 칸까지 붙으면 「절점 칸이 빈 요소」 로 rc 1 이다. 빈 칸을 떼면 돈다.
- [ ] 큰 소리로 멈추지만 우리가 먼저 말하지 않는 것 — 027 의 LCID 가 음수(오류 109999), 입자 파트와 덱에 없는 파트만 든 세트의 접촉(760), LONG 덱에 겹쳐 적은 층 아홉 이상의 ICOMP 셸(178), 엘보 보 ELFORM 14(178).
- [ ] 받아 적는 재질의 칸마다 LS-DYNA 와 같은 뜻인지, `SECOFFSET` 의 부호, 응집 쐐기의 `INTER205` 꼴은 실제 솔버로 재야 한다.

## 2. 글과 안내

- [ ] `matdb` 의 「블록의 첫 카드 재질만 본다」 는 낡은 글이다. 쌓인 둘째 재질도 `mid: 2` 로 바뀐다. 넣은 카드 뒤에 DB 의 다음 재질 이름이 적힌 주석 줄이 따라온다.
- [ ] 한 키워드 아래 쌓인 017 의 둘째 묶음은 「정의한 *MAT 카드가 없다」 로 rc 1 이다. 카드는 있고 우리가 첫 묶음만 읽는다.
- [ ] `warpage` 의 모르는 `deflection_axis` · `contact` 의 번호 없는 `remove` · `modify` · 범위 없는 `detect` · `contact` 의 빈 `[ERROR]` 줄 — 까닭이 `[ERROR]` 줄에 없거나 무엇을 적으라는 말이 없다.
- [ ] 대상이 `*PART_CONTACT` 셸이면 `formstrain` · `elform` · `hex20` 이 「파트가 없다」 거나 「*PART_COMPOSITE」 라고 말한다.
- [ ] 섹션을 나눠 쓰는 2차 파트의 `elform 23` 다음 `restack` 이 「왕복 검증 실패」 라고 말한다. 「20 절점 고차 요소 파트」 라고 말해야 한다.
- [ ] 따옴표로 감싼 설정 키를 모르는 키로 보고 버린다. `[WARN]` 은 있다.
- [ ] 플랫폼이 여러 줄 `material_cards` 를 흐름 목록으로 적어 `offset` 이 늘 rc 1 이다. 콘솔과 MCP 로는 그 칸을 쓸 수 없다.
- [ ] `modelmeta` 가 PR 을 비운 짧은 `*MAT_ELASTIC` 줄의 값을 읽지 않는다.
- [x] (다음 판 — `forge-roundtrip-1224.plan.md`) `modelmeta` 가 `*PART_COMPOSITE` 를 읽지 않아 그 파트의 제목 · 두께 · 질량이 비었고, 밀도를 읽는 재질도 여섯 가지뿐이었다.
- [ ] `info` 가 `*PART_COMPOSITE` 파트를 세지 않고 요소 없는 `*PART` 는 센다(실측 — 합성 폰 덱이 `modelmeta` 97 · `info` 92). 플랫폼 화면은 `modelmeta` 의 수를 쓰도록 맞췄다.
- [ ] `modelmeta` 의 질량이 `*SECTION_SHELL` 의 `MAREA`(면적당 비구조 질량)를 더하지 않는다.
- [ ] `modelmeta` 의 질량이 `*MAT_ADD_COHESIVE` 의 `ROFLG` 1(밀도를 부피당이 아니라 면적당으로 읽는 스위치)을 보지 않고 부피로 센다.
- [ ] `*CASE_BEGIN_n` 둘에 같은 PID 를 하나씩 정의한 덱을 「같은 PID 를 두 번 정의했다」 고 말한다. 경우마다 카드 한 벌만 읽히는 덱이라 틀린 말이다.
- [ ] 리더(`KFileReader::parseDoubleRange`)가 `7.85-9`(E 없는 지수)를 7.85 로 읽는다. `modelmeta` 의 밀도만 고쳤다(12-25). E · 좌표 · 두께 등 다른 값은 그대로다.
      모든 op 이 지나는 자리라 저장소 덱을 옛 판과 대조한 뒤에 고친다.
- [ ] ★어느 op 도 `*INCLUDE_TRANSFORM` 을 따라가지 않는다. 읽지 않았다고 말하기는 한다. 부품을 옮겨 넣는 길은 새 op 이 맡고, 이 카드를 읽는 것은 따로 정한다.
- [ ] 덱 비교가 묶인 면의 넓이, 셸의 층 순서, 접촉의 CNTCO 가 바뀐 것을 말하지 않는다.
- [ ] 묶는 접촉의 두 면이 벌어졌는지 아무도 재지 않는다. `place_fragment` 로 조각을 옮기면 접촉 카드는 이어지는데 면이 떨어져 있을 수 있다. 설명에는 적었다(12-25).
- [ ] MCP `system_status` 에 워커가 살아 있는지가 없고, 워커가 없을 때 `cancel_job` 이 `queued` 에 머문다.
- [ ] `battery` 의 `use_dynain` 으로 이은 `phase: 2` 에서 부푼 양이 처음 틈보다 크면 압입자와 겹친 채 시작한다. 덱을 지을 때 dynain 의 부푼 면과 견줘 `[WARN]` 을 낸다(포털 제안 12-24).
- [ ] 고정 칸 재질 카드 뒤의 글에 쉼표가 있으면 정본 `deckscan::cardFields` 가 그 줄을 자유 형식으로 본다. 쓰는 op 이 많아 따로 한다.
- [ ] 도움말 `squeeze` 의 「BOM 이 붙으면 rc 1」 과 카탈로그 `wrap` 의 첫 주의는 사실과 다르다.
- [ ] `examples/squeeze/squeeze_guide.docx` 가 낡았다. 만드는 스크립트는 고쳤고 python-docx 가 있는 자리에서 다시 낸다.

- [ ] `matdb` 가 아무 파트도 쓰지 않는 재질을 글 없이 지운다. 풀이에는 영향이 없다.
- [ ] 나눠 쓰는 쉼표 `*SECTION` 을 갈라야 하는 op 은 rc 1 이다. 쉼표 줄로 사본을 쓰는 것은 짓지 않았다.

## 3. 코드와 시험

- [ ] 재질의 E · nu 를 읽는 자가 둘이다(`MergeMaterial` · `partMaterialsIn`). 하나로 모은다.
- [ ] `assemble` 리더의 대시 줄 처리 일부(`pendingOpDashIndent` 등)가 논리 줄 앞단 때문에 닿지 않는다.
- [ ] `test_yaml_escaped_values` · `test_yaml_logical_lines` 가 산출의 날짜(초)까지 견줘 가끔 거짓으로 빨갛다.
- [ ] fillet → indent → wrap 의 응력이 한 번에와 두 걸음에서 크게 다른 사슬 넷. 감는 축 위 요소의 특이값으로 보인다.
