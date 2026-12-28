# KooRemapper 기능 설명서

> **버전 1.8.0** | LS-DYNA 메시 전처리 도구
> 빌드: `cmake --build build --config Release`
> 실행: `KooRemapper.exe <command> [options] ...`

---

## 목차

1. [개요](#1-개요)
2. [시스템 요구사항 및 빌드](#2-시스템-요구사항-및-빌드)
3. [명령어 목록](#3-명령어-목록)
    - 3.1 [YAML 공통 규칙 (모든 op)](#31-yaml-공통-규칙-모든-op)
4. [map — HEX8 구조화 메시 매핑](#4-map--hex8-구조화-메시-매핑)
5. [shellmap — QUAD4 셸 기반 매핑](#5-shellmap--quad4-셸-기반-매핑)
6. [prestress — 초기 응력/변형률 계산](#6-prestress--초기-응력변형률-계산)
7. [squeeze — 간섭 끼워맞춤](#7-squeeze--간섭-끼워맞춤)
8. [generate / generate-var — 메시 생성](#8-generate--generate-var--메시-생성)
9. [unfold — 굽힘 메시 전개](#9-unfold--굽힘-메시-전개)
10. [strain — 변형률 계산](#10-strain--변형률-계산)
11. [info — 메시 정보](#11-info--메시-정보)
12. [restack — 레이어 재적층](#12-restack--레이어-재적층)
13. [bend — 굽힘 변형 + 초기 응력](#13-bend--굽힘-변형--초기-응력)
14. [indent — 압입/엠보싱](#14-indent--압입엠보싱)
15. [formstrain — 성형 소성 변형률](#15-formstrain--성형-소성-변형률)
16. [convert — 2차 요소 변환](#16-convert--2차-요소-변환)
17. [refine — 메시 세분화](#17-refine--메시-세분화)
18. [elform — 요소 공식 변경](#18-elform--요소-공식-변경)
19. [disconnect — 노드 분리](#19-disconnect--노드-분리)
20. [iga — 등기하해석 NURBS 박스 생성](#20-iga--등기하해석-nurbs-박스-생성)
21. [warpage — 워피지 보정](#21-warpage--워피지-보정)
22. [offset — 셸 오프셋 솔리드 생성](#22-offset--셸-오프셋-솔리드-생성)
23. [matswap — 재료 번들 교체](#23-matswap--재료-번들-교체)
24. [matdb — 재료 DB 교체](#24-matdb--재료-db-교체)
25. [contact — 접촉 정의 관리](#25-contact--접촉-정의-관리)
    - 25.1 [analyze — 접촉 분석](#251-analyze--접촉-분석)
    - 25.2 [create — 접촉 생성](#252-create--접촉-생성)
    - 25.3 [convert — 접촉 변환](#253-convert--접촉-변환)
    - 25.4 [modify — 접촉 수정](#254-modify--접촉-수정)
    - 25.5 [remove — 접촉 삭제](#255-remove--접촉-삭제)
    - 25.6 [detect — 접촉 자동 감지](#256-detect--접촉-자동-감지)
    - 25.7 [세부 옵션 (Optional Cards A~G)](#257-세부-옵션-optional-cards-ag)
26. [load — 하중 적용](#26-load--하중-적용)
27. [boundary — 경계 조건 적용](#27-boundary--경계-조건-적용)
28. [rbe — RBE 구속 조건](#28-rbe--rbe-구속-조건)
29. [implicit — Explicit→Implicit 변환](#29-implicit--explicitimplicit-변환)
30. [modal — 고유진동수(모달) 해석 변환](#30-modal--고유진동수모달-해석-변환)
31. [relax — Dynamic Relaxation 설정](#31-relax--dynamic-relaxation-설정)
32. [explicit — 순수 Explicit 복원](#32-explicit--순수-explicit-복원)
33. [wrap — 와인딩 인장 프리스트레스](#33-wrap--와인딩-인장-프리스트레스)
34. [optimize — 재료별 해석 최적화](#34-optimize--재료별-해석-최적화)
35. [ale — ALE 변환](#35-ale--ale-변환)
36. [stabilize — Explicit 솔버 안정화](#36-stabilize--explicit-솔버-안정화)
37. [database — DATABASE 출력 제어](#37-database--database-출력-제어)
38. [키워드 제거(strip) 기능](#38-키워드-제거strip-기능)
39. [assemble — 통합 어셈블리](#39-assemble--통합-어셈블리)
    - 39.1 [replace](#391-replace--상세-메시-교체)
    - 39.2 [squeeze (assemble 내)](#392-squeeze-assemble-내)
    - 39.3 [restack](#393-restack--레이어-재적층)
    - 39.4 [bend](#394-bend--굽힘-변형--초기-응력)
    - 39.5 [indent](#395-indent--압입--엠보싱)
    - 39.6 [formstrain](#396-formstrain--성형-소성-변형률)
    - 39.7 [tet10 / hex20 / quad8 / tria6](#397-tet10--hex20--quad8--tria6--2차-요소-변환)
    - 39.8 [refine](#398-refine--메시-세분화)
    - 39.9 [elform](#399-elform--요소-공식-변경)
    - 39.10 [disconnect](#3910-disconnect--노드-분리)
    - 39.11 [iga](#3911-iga--등기하해석-nurbs-박스-생성)
    - 39.12 [warpage](#3912-warpage--워피지-보정)
    - 39.13 [offset](#3913-offset--셸-오프셋-솔리드-생성)
    - 39.14 [matswap](#3914-matswap--재료-번들-교체)
    - 39.15 [matdb](#3915-matdb--재료-db-교체)
    - 39.16 [wrap](#3916-wrap--와인딩-인장-프리스트레스)
40. [meshfix — TET4 재메시 (Gmsh 기반)](#40-meshfix--tet4-재메시-gmsh-기반)
41. [수학 이론](#41-수학-이론)
42. [출력 파일 형식](#42-출력-파일-형식)
43. [추가 op 레퍼런스 (v1.8.0 대조 추가)](#43-추가-op-레퍼런스-v180-대조-추가)

---

## 1. 개요

KooRemapper는 LS-DYNA FEA 해석을 위한 **메시 전처리 도구**입니다.
주요 목적은 개략 메시(coarse mesh)로 구성된 전체 모델에 **상세 메시(detail mesh)**를 매핑하고,
조립 공정에 수반되는 **초기 응력 상태(prestress)**를 재현하는 것입니다.

> **바이너리와 일치 (확인일 2026-09-18)** — 이 문서의 호출형태·config 키·허용값·기본값·출력 키워드는
> 통합 브랜치 `integrate/defects-20260918` 의 **확인 커밋 `af25612`** 를
> **Release 로 빌드해 직접 실행한 결과**에 맞춰 적었습니다.
> 이 판의 문서 갱신은 그 위에 쌓인 **문서 전용 커밋들(`22f2e35` 부터)** 이며,
> **소스는 한 줄도 고치지 않았으므로** 여기 적은 출력은 `af25612` 의 빌드 그대로입니다.
> 이론·동작원리 서술은 보존했습니다.
> `help all` 과 이 문서가 어긋나면 **바이너리의 실제 동작이 정본**입니다. 어긋난 곳을 발견하면 문서를 고쳐 주세요.

> **op 별 help 문구가 실제 동작보다 뒤처졌던 자리 2곳은 2026-12-26 에 고쳤습니다** — `help matdb` 의 `database` 는 폴더가 붙든 말든 YAML 폴더 기준이고([§3.1(a)](#31-yaml-공통-규칙-모든-op)),
> `squeeze` 는 설정에 BOM 이 붙어도 그대로 돕니다. 두 글은 그 전까지 거꾸로 적혀 있었습니다(2026-09-18 실행으로 확인).
>
> 회귀 시험은 이 커밋에서 **34개 파일 전부 통과**합니다(`test_help_truth.py` 포함). 단위시험도 52건 전부 통과합니다.

**재확인 방법** — 같은 커밋을 체크아웃한 뒤 아래를 돌리면 됩니다.

```bash
cmake -DCMAKE_BUILD_TYPE=Release -S . -B build/dev && cmake --build build/dev -j4
./build/dev/bin/KooRemapper --help          # op 목록 + 공통 규칙
./build/dev/bin/KooRemapper help all        # 전 op 상세 (이 문서와 대조할 정본)
./build/dev/bin/KooRemapper_tests           # C++ 단위시험 (52건)
# 회귀 시험 34개 파일 — meshfix·tetremesh 는 gmsh 경로가 필요하다
export KOOREMAPPER_TEST_GMSH=$PWD/dist/gmsh/gmsh
for f in tools/regress/*.py; do python3 "$f" build/dev/bin/KooRemapper; done

cp -r dist/materials build/dev/                              # help 사례가 번들 DB 를 찾게 한다
python3 tools/help/run_help_examples.py build/dev/bin/KooRemapper   # help 사례 (ALL PASS)
```

### 핵심 기능 범위


**표 1-1. KooRemapper 핵심 기능 범주 — 각 범주별 주요 기능과 해당 명령어를 요약한다.**

| 범주 | 기능 |
|------|------|
| **메시 매핑** | HEX8 등매개변수 매핑, QUAD4 셸 기반 매핑 |
| **초기 응력** | 기준-변형 형상 간 변형률/응력 계산, dynain 출력 |
| **간섭 조립** | 부품 압축(squeeze) + 눌린 만큼의 초기응력 |
| **형상 변형** | 굽힘(bend), 압입(indent), 엠보싱(emboss), 워피지(warpage) |
| **적층 구조** | 레이어별 두께·재료 재정의(restack) |
| **성형 변형** | 이면각 기반 소성 변형률(formstrain) |
| **메시 변환** | 2차 요소 변환(TET10/HEX20 등), 세분화(refine), ELFORM 변경 |
| **토폴로지** | 노드 분리(disconnect), CZM·MEFEM 인터페이스 생성 |
| **등기하해석** | FE solid → IGA NURBS box 래핑(IGA) |
| **셸 오프셋** | 셸 표면 추출 → 솔리드 압출(offset) |
| **재료 관리** | 재료 번들 교체(matswap), 재료 DB 교체(matdb) |
| **메시 생성** | 변밀도 메시 생성(generate-var) |
| **해석 설정** | Implicit/Modal/DR/ALE/Stabilize 변환 |
| **출력 관리** | DATABASE 출력 제어 키워드 삽입 (8종 프리셋) |
| **TET4 재메시** | Gmsh 기반 완전 재메시, 스케일드 자코비안 품질 개선(meshfix) |

---

## 2. 시스템 요구사항 및 빌드

### 요구사항
- CMake 3.16 이상, C++17 컴파일러
- Linux x86-64 (배포 대상) 또는 Windows 10/11 x64
- Linux 배포 빌드에는 `apptainer` 가 추가로 필요합니다(아래 참조)

### 빌드 — Linux (실제 배포물)

배포되는 KooRemapper 는 **리눅스 ELF 바이너리**이며, 반드시 저장소의 빌더 스크립트로 만듭니다.

```bash
bash scripts/build_linux_compat.sh
```

이 스크립트는 `debian:12` 빌더 컨테이너(glibc 2.36) 안에서 `build/linux-compat/` 에 Release 빌드를 하고,
결과 바이너리가 요구하는 최고 glibc 버전이 2.36 이하인지 검증합니다.
TetGen(저장소 `third_party/tetgen` 1.6.0 · AGPL v3)을 넣어 짓습니다(`-DKOOREMAPPER_BUILD_TETGEN=ON` — 2026-12-04, `tetremesh` 의
`backend: tetgen` · [§43.8](#438-tetremesh--tet4-로컬-재메시)). 소스는 저장소에 있어 내려받지 않습니다. TetGen 이 빠진 바이너리(스텁)는 설치하지 않고 멈춥니다.
호스트 glibc 가 2.36 보다 신형이면 **호스트에서 직접 cmake 로 만든 바이너리는 배포 컨테이너·HPC 노드에서 실행되지 않습니다**.

개발·시험용 로컬 빌드(컨테이너 배포용이 아님)는 평소대로 하면 됩니다(TetGen 은 기본 꺼짐 — 배포판과 같게 재려면 `-DKOOREMAPPER_BUILD_TETGEN=ON`).

```bash
cmake -DCMAKE_BUILD_TYPE=Release -S . -B build/dev && cmake --build build/dev -j4
# 실행 파일: build/dev/bin/KooRemapper, 단위시험: build/dev/bin/KooRemapper_tests
```

### 빌드 — Windows (선택)

```bash
cmake -B build -G "Visual Studio 17 2022" -A x64
cmake --build build --config Release
```

실행 파일: `build\bin\Release\KooRemapper.exe`

> 이 문서의 사용법 예시에 보이는 `KooRemapper.exe` 표기는 Windows 빌드 기준입니다.
> 리눅스/컨테이너에서는 확장자 없이 `KooRemapper` 이며, SIF 안의 경로는 `/opt/kooremapper/bin/KooRemapper` 입니다.

---

## 3. 명령어 목록

```
KooRemapper <command> [options] ...

Commands:
  [메시 매핑]
    map              평면 상세 메시를 굽힌 구조화 HEX8 참조 메시에 매핑
    shellmap         굽힌 QUAD4 셸을 참조로 평면 상세 메시를 매핑
    unfold           굽힌 구조화 HEX8 메시를 평면으로 전개 (map 의 역)
  [메시 생성]
    generate         시험용 곡면 메시 세트(teardrop·arc·torus…) 또는 YAML 박스 메시 생성
    generate-var     구간별 요소 밀도가 다른 평면/곡선 메시를 YAML 로 생성
    battery          배터리 셀(적층·권취) 모델 + 스웰링 덱(준정적 과도해석) 생성
    cclip            육면체 파트를 힘-변위로 보정한 C형 스프링 클립(눌린 상태 초기응력)으로 치환
    refshell         2D 곡선을 폭으로 쓸어 QUAD4 기준 셸 생성
  [메시 편집]
    convert          1차 요소를 2차 요소로 (TET10·HEX20·QUAD8·TRIA6)
    refine           요소를 변마다 1:2 또는 1:3 으로 균일 세분화
    elform           *SECTION 의 ELFORM 변경 (필요하면 요소 차수도 변환)
    disconnect       파트 경계 공유 절점을 분리 (CZM·파손 인터페이스)
    offset           셸/표면에서 두께·방향을 지정해 솔리드 층을 돌출 (tied/CZM/contact 연결)
    wrap             원통 파트에 와인딩 인장 초기응력(후프+반경) 부여
    restack          extrude 된 솔리드를 두께·재질이 다른 층으로 다시 나눔
    update           dynain·k 파일의 *NODE 좌표로 모델 절점 좌표 덮어쓰기
    iga              솔리드 파트를 NURBS trivariate IGA 패치로 감싸 IGA 해석용으로 변환
    id_floor         덱(인클루드 닫힘)의 번호 **바닥** — StepForge 조각을 요청할 때 줄 시작 번호 · 대응표 대조
    rebind_entities_after_remesh 재메시 뒤 덧붙인 블록의 절점·파트·요소 번호를 새 덱 번호에 **다시 묶는다** — 절점은 (파트 이름, 좌표) · 파트는 제목 · 요소는 (파트, 절점 좌표)
    cad_solid_merge_to_deck StepForge 조각(.k + 대응표)을 기존 덱에 **넣는다** — 계약 대조 · 번호 이동 · coord_sha 검산
    place_fragment   부품 앱(방열 시트 · 무선충전 · 패키지 · 회로 기판)이 낸 조각 덱을 덱의 **파트 자리에 넣는다** — 번호 · 자리 · 단위를 바꾸고 참조를 새 파트로 옮긴다
    apply_carryover_plan StepForge 이월 계획(plan.json 판 1 · 2 · 변위장 · 조각 · 새 셸 섹션)을 덱 PID 마다 **적용한다** — keep · transform · morph · remesh · delete · 새 파트
    deck_variants    설계 변수 후보 N 개를 덱 N 개로 — 기준 덱을 한 번 읽어 모프 기저의 선형 합 · 덱 변수(셸 두께 · 옮김 · 회전 · 간격 · 접촉 FS · 질량)를 **번호 그대로** 건다
    extract-parts    고른 파트만 뽑아 **돌아가는** 덱으로 (ID·칸폭·CRLF 보존)
    cleanup-nodes    아무도 참조하지 않는 절점을 보고(기본)·삭제 + 세트 정리
  [표면·재메시]
    extract-surface  솔리드 파트의 윗면/아랫면/전체 표면을 셸로 추출
    tetremesh        TET4 파트의 불량 요소 패치를 국소 재메시 (localimprove | tetgen)
    meshfix          TET4 파트를 Gmsh 로 전체 재메시 (gmsh 실행 파일 필요)
    cnrb2solid       CNRB(절점 강체) 볼트를 HEX8 솔리드 원통 + tied 접촉으로 변환
    merge            적층 파트들을 하나의 균질화 재질 층으로 병합 (voigt/reuss/vrh)
    strip            지정 키워드를 k 파일에서 제거 (메시 빼고 카드만 남기기 등)
  [변형·초기응력]
    strain           기준·변형 메시 쌍의 요소별 변형률(6성분) CSV
    prestress        기준·변형 메시 쌍에서 Hooke 로 응력(지금 자리의 전역 성분) → *INITIAL_STRESS_SOLID
    squeeze          파트를 지정 변형률로 압축하고 눌린 만큼의 초기응력 출력 (억지 끼움)
    formstrain       셸 이면각으로 성형 소성변형률 추정 → *INITIAL_STRESS_SHELL 의 EPS 칸
    warpage          측정 워피지 데이터(dat)로 셸·솔리드 파트 면외 변형
    bend             처짐 함수 w(x1,x2) 로 파트를 굽히고 초기응력 계산
    indent           다각형·스플라인 펀치 윤곽에 필렛 압입(depth>0)/엠보싱(depth<0)
    pressmap         겹쳐 그려진 폼 · 테이프를 **자리마다** 단단한 면 사이의 높이에 맞춰 누르고 초기응력(−p n⊗n)이나 기준 형상을 적는다
    prestressgate    실행 덱의 초기응력이 이력(`<이름>.prestress.json`)과 맞는지 해석 앞에서 본다 — 빠졌거나 낡았으면 멈춘다
    foldsurface      접힘 곡면(평면 elastica) 중심선 — 최소 곡률반경 고정
    stackwrap        적층을 EI 중립축 기준으로 기준 셸에 감기
    applyfold        linkage-fit 의 군별 변환을 덱에 찍기
    statetransfer    판정이 **끝난 뒤에** — 풀린 상태(dynain 의 좌표 · 응력 · 기준 형상)를 낙하 덱의 고른 부품에만 번호로 옮긴다
  [재료·어셈블리]
    matdb            JSON 재료 DB(번들 525종)로 *MAT 카드 일괄 교체
    matswap          MAT+HOURGLASS+CURVE+SECTION 번들을 파트에 통째로 교체
    assemble         replace·squeeze·restack·update 등 여러 파트 연산을 순차 적용하고 초기응력 누적
  [하중·경계·접촉]
    load             파트 면(방향/tied/세그먼트셋 선택)에 압력·힘 하중 + 곡선
    boundary         파트 면을 골라 SPC 구속
    rbe              파트 면에 RBE2(CNRB)/RBE3(INTERPOLATION) 강체 요소
    cnrb2spring      CNRB 체결점을 두 강체 + 유격 discrete beam 조인트로 분할
    contact          접촉 정의 분석·생성·자동감지·변환·수정·삭제를 한 YAML 로 순차 실행
    relax            초기응력 평형용 동적 이완(DR) 설정 (5단계 프리셋)
    stabilize        explicit 발산 대응 안정화 조치 12 단계 누적 적용
    database         *DATABASE 출력 카드 삽입 (프리셋·개별 토글)
    hfdamp           작은 요소 고주파 진동 억제 *DAMPING_FREQUENCY_RANGE_DEFORM
  [솔버 설정]
    implicit         explicit 덱을 implicit(정적·동적) 설정으로 변환
    explicit         implicit/DR/modal 카드를 걷어내 순수 explicit 로 되돌림
    modal            고유진동수·모드 해석 설정으로 변환
    ale              솔리드 파트를 ALE(공기·물·폭약 등 14 프리셋)로 변환 + FSI
    optimize         재질별(현재 rubber) 전역 컨트롤 카드 최적화
    relaxbundle      이완을 **돌리기 전에** — 눌린 부품과 닿는 이웃만 잘라 균형을 푸는 작은 덱(bundle.k)과 기록(bundle.json)을 낸다
  [정보·메타]
    relaxjudge       이완을 **돌린 뒤에** — 솔버의 글 출력을 읽어 정말 풀렸는지 합격 · 불합격 · 판정 못 함을 정한다
    info             메시 정보(절점·요소·파트 수, bbox 두 기준, 품질) 출력
    modelmeta        파트별 기하 메트릭·재질·연결성(접촉 탐지 포함) JSON 추출
    linkage-fit      접힌 덱에서 군별 강체변환 역산 (축·각·피벗·축이동)
    section          메시를 평면으로 잘라 요소 다각형 + 매니페스트
    surfview         자유면만 직교투영·깊이정렬로 그린다
    surfmesh         파트별 경계면을 삼각형 메시(바이너리 + JSON)로 — 3D 뷰어용
    decktables       파트·재질·섹션·접촉·세트 카드를 줄마다 표(JSON)로 — 덱 표(OData)용
    meshtables       절점·요소·세트 멤버를 줄마다 표(TSV)로 — 덱 표(OData)용
    stackdiagram     파트 축범위로 층 모식도 + 중립축
    export_solver    덱을 다른 솔버가 읽는 파일로 — Abaqus · ANSYS · Gmsh · OpenRadioss + 카드마다 옮김 보고
    neutralaxis      적층의 EI 가중 중립축·굽힘강성 계산
    version          버전 출력
  [도움말]
    help             도움말(help <op> · help <검색어> · help all)
```

> **명령 개수**: `KooRemapper --help` 첫 줄은 **73 op** 이라고 찍습니다(`version` 포함, `help` 제외). 위 목록은 그 출력을 그대로 옮긴 것입니다.
>
> 실제 리눅스 바이너리 경로는 `/opt/kooremapper/bin/KooRemapper` 이며, 아래 사용법의 `KooRemapper.exe` 표기는 Windows 빌드 기준입니다.

---

### 3.1 YAML 공통 규칙 (모든 op)

`<config.yaml>` 을 받는 모든 op 과 `assemble` 에 공통으로 적용되는 규칙입니다.
바이너리의 `KooRemapper --help` 아래쪽 "공통 규칙" 블록과 같은 내용입니다.

#### (a) YAML 안의 상대 경로 = 그 YAML 파일이 있는 폴더 기준

- **명령줄에 준 경로**(`KooRemapper strip cfg/strip.yaml` 의 `cfg/strip.yaml`)만 **작업 폴더(CWD)** 기준입니다.
- **YAML 안에 적은 상대 경로**는 폴더가 붙어 있든 없든 **그 YAML 파일이 있는 폴더** 기준으로 풀리고, 작업 폴더로 되돌아가지 않습니다.
  `cfg/strip.yaml` 의 `output: ../data/box.k` → `cfg/../data/box.k`.
- 절대 경로(`/`·`\` 로 시작, 또는 `X:` 드라이브)는 그대로 씁니다.
- 대상 키: `model`·`base_model`·`output`·`dat_file`·`dynain`·`bundle`·`material_db`·`database`·`debug_prefix`·재료 번들 경로 등
  **YAML 로 주는 모든 파일 경로**. `battery`·`tetremesh`·`meshfix`·`modelmeta`·`matdb` 도 이 규칙을 씁니다
  (2026-09-18 실행 확인 — `cfg/b.yaml` 의 `output: bat_out` 은 `cfg/bat_out_tier0_phase1.k` 로 나갑니다).

- **남은 예외는 `map <config.yaml>` 하나뿐입니다.** 이 설정만 **전체가 작업 폴더 기준**입니다(파서가 CLI 프런트엔드에 따로 있습니다).
  `bent`·`flat`·`output` 의 상대 경로가 YAML 폴더로 풀리지 않아, `KooRemapper map cfg/map.yaml` 의 `bent: bent.k` 는
  `./bent.k` 를 찾고 `[ERROR] Failed to load bent mesh: Cannot open file: bent.k` 로 **종료 코드 1** 이 납니다(2026-09-18 실행 확인).
  `output` 도 작업 폴더에 씁니다. YAML 을 둔 폴더에서 실행하거나 절대 경로를 쓰세요
  (위치인자 호출형태 `KooRemapper map <bent> <flat> <output>`([§4](#4-map--hex8-구조화-메시-매핑))는 해당 없음).

- **예외였다가 규칙 안으로 들어온 키** — `matdb` 의 `database` 는 더 이상 작업 폴더 기준이 아닙니다.
  폴더가 붙었든 홑이름이든 **YAML 폴더 기준**으로 풀리고, 홑이름일 때만 번들 DB 폴백이 한 단계 더 붙습니다.
  자세한 5단계는 [§24 경로 규칙](#24-matdb--재료-db-교체) 을 보세요.
  `generate-var` 의 `reference.flat_mesh` 도 이제 **YAML 폴더 기준**입니다(2026-12-23 · 사용자 결정 · 회귀 `test_genvar_ref_dir.py`). 예전엔 작업 폴더에서 찾아,
  다른 폴더에서 부르면 열지 못하거나 작업 폴더에 있는 같은 이름의 다른 메시로 크기를 맞췄습니다. 명령행 `--ref` 는 작업 폴더 기준 그대로입니다.

- **경로로 풀지 않는 키 하나** — `battery` 의 `dynain_file` 은 경로가 아니라
  `*INCLUDE_DYNAIN` 다음 줄에 **적힌 문자열 그대로** 찍히는 값입니다.
  솔버가 산출 덱이 있는 폴더 기준으로 읽습니다(KooRemapper 도 그 자리에 파일이 있으면 부푼 셀이 압입자와 겹치는지만 봅니다 — [§43.1](#431-battery--배터리-셀-생성)). `cfg/b.yaml` 에 `dynain_file: ../state/my.dynain` 을 적으면
  덱에도 `../state/my.dynain` 이 그대로 들어갑니다(2026-09-18 실행 확인) — **산출 덱 옆에서 솔버가 찾을 이름**으로 적으세요.

> 이 규칙은 예전에 op 마다 달랐습니다. `load`·`boundary`·`rbe`·`contact`·`relax`·`explicit`·`implicit`·`modal`·`ale`·`database`·`cclip`·`matdb`·`generate box` 는
> "폴더 없는 이름(`box.k`)만 YAML 폴더 기준, 폴더가 붙은 상대 경로(`../data/box.k`)는 작업 폴더 기준" 이었고,
> `battery`·`tetremesh`·`meshfix` 는 통째로 작업 폴더 기준이었으나 이제 위 한 가지 규칙으로 통일됐습니다.
> 2026-11-07 까지는 `foldsurface`·`refshell`·`stackwrap`·`linkage-fit`·`applyfold`·`section`·`surfview`·`stackdiagram` 도 YAML 값을
> 그대로 열어 **통째로 작업 폴더 기준**이었습니다(이 절이 「남은 예외는 map 하나」라고 적은 것과 달랐다) — 이제 같은 규칙입니다.
> 같은 날까지 `assemble` 안 battery 의 산출 접두사와 warpage 의 `debug_prefix`(단독 `warpage` 도)도 작업 폴더 기준이었습니다 —
> 이제 값을 적은 YAML 의 폴더 기준이고, battery 덱을 끌어오는 주 덱의 `*INCLUDE` 는 주 덱 폴더 기준 이름입니다([§43.1](#431-battery--배터리-셀-생성)).
> 플랫폼은 설정을 세션 폴더(= 작업 폴더)에 두므로 바뀌는 것이 없습니다.
> 예전 동작에 기대어 `../` 경로를 적어 둔 기존 YAML 은 경로를 다시 확인해야 합니다.
> `extract-surface` 는 YAML 설정이 없는 위치인자 op 이라 애초에 이 규칙의 대상이 아닙니다([§43.7](#437-extract-surface--표면-셸-추출)).

#### (b) 단독 명령은 `operations` 항목이 2개 이상이면 거절

단독 op 명령에 `operations:` 가 2개 이상 들어 있는 YAML 을 주면 첫 항목만 조용히 적용하지 않고 **종료 코드 1** 로 거절하며,
`KooRemapper assemble <같은 파일>` 로 실행하라고 안내합니다.

#### (c) 줄 끝 `#` 주석 제거, 값과 키를 감싼 따옴표 제거

- 값 뒤에 공백 + `#` 로 인라인 주석을 달 수 있습니다(`model: box.k   # 입력`).
- 값을 감싼 `"`·`'` 는 벗겨집니다(`model: "box.k"` → `box.k`).
- **키를 감싼 따옴표도 벗겨집니다**(`"model": box.k` · `'target_pid': 1` · `slave: {"pid": 1}`) — 값에 `#` 나 특수 글자가 있어 키까지 따옴표로 내보내는 도구의 YAML 도
  그대로 읽습니다(2026-12-26 — 예전에는 `모르는 키 "model"` 경고 뒤 `model` 이 없다고 종료 코드 1 이었습니다). 회귀 `test_yaml_quoted_keys.py`.
  JSON 처럼 따옴표 키의 쌍점 뒤에 빈칸이 없는 꼴(`material: {"E":210000,"nu":0.3}`)도 같습니다. 회귀 `test_yaml_json_keys.py`.
- **따옴표 안의 `#` 는 값으로 남습니다**(`output: "out #1.k"` → 파일 이름 `out #1.k`).
- 따옴표 안의 이스케이프는 따옴표를 닫지 않습니다 — 작은따옴표 안 `''`(작은따옴표 하나) · 큰따옴표 안 `\"`.
  `part_titles: ['it''s #1']` · 목록 항목 `- 'it''s #1'` · `"say \"hi\" #2"` 의 ` #` 뒤도 값입니다.
  예전(2026-12-03 전)엔 첫 `'` 에서 따옴표를 닫아 ` #1']` 을 주석으로 떼었습니다 — 모든 op 이 같은 공통 규칙을 씁니다.

#### (d) 탭 들여쓰기는 거절

들여쓰기에 탭(`\t`)이 있으면 **종료 코드 1** 입니다. 메시지는 모든 op 이 같습니다.

```
[ERROR] [<op>] YAML 들여쓰기에 탭을 쓸 수 없습니다 (공백을 쓰세요): <줄 번호>번째 줄: <문제 줄>
```

- **목록 대시 뒤에는 빈칸만**입니다 — 대시와 값 사이에 탭이 하나라도 있으면(`-⇥2` · `-⇥type: bend` · 빈칸 뒤 탭 `- ⇥2` · `-  ⇥x`) 종료
  코드 1 입니다(`YAML N번째 줄: 목록 대시 '-' 뒤에 탭이 있다 — 공백을 쓰라`). PyYAML 도 거절합니다(ScannerError — 2026-12-04 사용자 결정
  「rc 1 그대로」 · 빈칸 뒤 탭은 같은 날 「이것도 rc 1」 — 이 전 판은 `- ⇥x` 의 탭을 빈칸처럼 읽어 종료 코드 0 이었습니다).
- **쌍점 뒤 · 값 뒤에도 빈칸만**입니다(2026-12-04 사용자 결정 「말뭉치를 재고 rc 1」) — 쌍점과 값 사이의 탭(`c:⇥2` · `c: ⇥2` ·
  `- type:⇥bend`), 값 뒤의 탭(`- x⇥` · `c: 2⇥` · 주석 앞 `c: 2⇥# 메모`)은 종료 코드 1 입니다(`YAML N번째 줄: 쌍점 ':' 뒤에 탭이 있다 —
  탭 대신 빈칸을 쓰라` · `… 값 뒤에 탭이 있다 …`). PyYAML 5.4.1 · 6 도 ScannerError 로 거절합니다 — 이 전 판은 둘 다 빈칸처럼 읽어 종료
  코드 0 이었습니다(두 읽기가 갈렸다). 짓기 전에 저장소 YAML 1,536 · `/data` YAML 6,365 개를 훑어 이 꼴이 **하나도 없음**을 쟀습니다
  (탭 바이트가 든 55 개는 모두 따옴표 · 블록 · 주석 안 — PyYAML 도 읽는다). 줄 끝 주석 안의 탭 · 따옴표 안의 탭 · 다음 줄로 이어지는
  큰따옴표 값 속 탭은 값이라 그대로입니다.
- **따옴표 안 · 블록 글 몸 · 주석 안이 아닌 탭은 자리가 어디든 종료 코드 1**(2026-12-05 사용자 결정 G6 — PyYAML 과 같은 한 규칙) — 위의
  꼴별 글에 더해 키 안(`tar⇥get: 1`) · 키와 쌍점 사이(`c⇥: 2` · `"c"⇥: 2`) · 따옴표 없는 값 **안**(`c: a⇥b`) · 흐름 꼴 안(`[1,⇥2]` ·
  `[⇥1, 2]` · `{a:⇥1}` · `{a⇥: 1}`) · 탭만 든 빈 줄(`⇥` · `  ⇥`) · 여러 줄 평문 값의 이음 줄 안(`note: a⏎  b⇥c`)도 거절합니다(`YAML N번째 줄:
  따옴표 · 블록 글 · 주석 밖에 탭이 있다 — 탭 대신 빈칸을 쓰라 …`). 받는 자리는 셋뿐입니다 — 따옴표 안(키 · 값 · 여러 줄 값), `|`/`>` 블록 글의
  몸, 주석 안(`# a⇥b`). 이 전 판은 이 자리들을 빈칸처럼 읽어 종료 코드 0 이었습니다(PyYAML 은 거절 — 두 읽기가 갈렸다). 고친 판으로 저장소 ·
  `/data` YAML 7,901 개를 다시 재어 새로 막히는 파일 0 개(옛 판과 거절 목록이 같다)를 확인했습니다. 큰따옴표 안 탭이 든 경로 · 이름 · 카드 글
  키(`output: "o⇥x"`)는 아래 「제어 문자」 규칙으로 여전히 종료 코드 1 입니다(PyYAML 은 받는다). 회귀 `test_yaml_tab_rule.py`.
- **값 안**의 탭은 막지 않습니다 — 따옴표로 감싼 값 속의 탭, 그리고 `|`/`>` 리터럴 블록
  (`material_card`·`czm_material_card`·`material_cards`) 안에서 **공백으로 들여쓴** LS-DYNA 카드 줄.
  단 리터럴 블록의 카드 줄을 **탭으로** 시작하면 파서가 그 줄을 블록 밖으로 보아 버리므로 이것도 거절합니다.
- **주의 — 예전에 통과하던 입력이 거절됩니다.** op 이 읽지도 않는 구역(메모용 `notes:`, 미사용 키 블록)을 탭으로 들여썼을 뿐이어도
  이제 종료 코드 1 입니다. 탭 검사는 파일 전체를 훑습니다. 예전에는 대개 종료 코드 0 으로 '아무 일도 안 한' 덱
  (블록이 통째로 무너져 loads/operations/clips 가 0개)이 나왔으므로, **기존 자동화의 rc 가 0 → 1 로 바뀔 수 있습니다.**
- **예외는 되감을 수 없는 입력 하나뿐입니다** — 파이프, 프로세스 치환(`<(...)`), `/dev/stdin` 으로 설정을 넘기면
  다시 읽을 수 없어 검사를 건너뛰고 파서로 그냥 넘깁니다(2026-09-18 실행 확인).
- **`map`·`squeeze` 도 이제 이 검사를 합니다**(2026-09-18 실행 확인) —
  `[ERROR] [map] YAML 들여쓰기에 탭을 쓸 수 없습니다 …` / `[ERROR] [squeeze] …` 로 **종료 코드 1**.

#### (e) UTF-8 BOM 은 자동 제거

파일 앞의 UTF-8 BOM(`EF BB BF`)을 무시합니다. **윈도우 편집기(메모장 등)가 붙이는 BOM 이 있어도 그대로 쓸 수 있습니다.**
예전에는 BOM 때문에 첫 키가 깨져 `model not specified` / `base_model not specified in assembly config` 로 끝났습니다.

**예외는 없습니다.** 예전에 남아 있던 두 자리 — `map <config.yaml>`(`YAML config missing required keys (bent, flat, output)`)와
`squeeze <mesh> <config> <prefix>`(`Failed to read config: No parts defined in squeeze config`) — 도 이 커밋에서 고쳐졌습니다.
BOM 을 붙인 설정으로 둘 다 **종료 코드 0** 으로 정상 산출물을 냈습니다(2026-09-18 실행 확인).

**2026-11-21 에 다시 쟀습니다.** 도움말 예시가 있는 64 op 가운데 설정 YAML 을 받는 55 op 을 BOM 붙인 설정으로 돌려, 종료 코드 · 화면 ·
산출이 BOM 없는 쪽과 **전부 같았습니다**. 그 전까지 `cleanup-nodes` 와 `extract-parts` 는 제 손으로 설정을 읽어 BOM 붙은 설정에
`'model' is required in YAML config` 로 종료 코드 1 이었습니다(이날 고침 — 회귀 `test_yaml_common_rules.py` 의 `ONE_ARG_CMDS`).

**덱(`.k`) 맨 앞의 BOM 도 떼고 읽습니다**(2026-11-21 고침). 덱 · 번들 · 조각 · 격자 파일을 여는 자리에서 BOM 을 건너뛰고, 산출에는 싣지
않습니다. 덱을 받는 58 op 을 BOM 붙인 덱으로 다시 돌려 57 op 이 BOM 없는 쪽과 종료 코드 · 화면 · 산출이 같았습니다(회귀
`test_deck_bom.py`).

- **남은 하나는 `apply_carryover_plan` 이고 계약대로 멈춥니다**(§52.2). 계획이 BOM 없는 덱에서 나온 것이면 BOM 붙은 덱은 바이트가 달라
  `deck_sha` 로 거절하고, 그 줄이 BOM 을 말합니다. BOM 붙은 덱에서 낸 계획은 그대로 적용하고 산출에는 BOM 을 싣지 않습니다. **조각 파일**이
  BOM 으로 시작하면 떼고 받습니다 — 조각 이름을 대는 `[WARN] … fragment_bom — 조각 맨 앞의 UTF-8 BOM(…)을 떼고 읽었다: <조각>` 한 줄
  (2026-12-03 고침 — 그 전 판은 「UTF-8 BOM 으로 시작한다 — 조각은 BOM 없이 싣는다」 로 거절했습니다, 종료 코드 1).
- `cad_solid_merge_to_deck` 은 조각의 BOM 을 떼고 넣습니다(종료 코드 0 그대로 — §49).
- `matswap` 의 번들([§23](#23-matswap--재료-번들-교체)), `ale` 의 `material:` 에 준 재료 파일([§35](#35-ale--ale-변환)), `warpage` · `bend`
  의 격자 파일(`dat_file` · `dat_top` · `dat_bottom`)도 뗍니다.
- **인클루드 파일** 맨 앞의 BOM 은 이번에도 결과를 바꾸지 않았습니다 — 덱을 인클루드로 쪼개 돌린 58 op(쪼갠 덱을 그대로 받는 16 · 거절하는
  42), `flatten_includes: true` 로 펼쳐 돌린 50 op(도는 41) 모두 BOM 없는 인클루드와 종료 코드 · 화면 · 산출이 같았습니다.
- **JSON 입력 셋도 뗍니다**(2026-12-03 고침) — 대응표(`id_floor` · `cad_solid_merge_to_deck` 의 `fragment_map`) · `range_diff` · 재료 DB
  (`matdb` 의 `database`)가 BOM 으로 시작하면 떼고 읽고, 파일 이름을 대는 `[WARN] … 맨 앞의 UTF-8 BOM(…)을 떼고 읽었다: <파일>` 한 줄을
  냅니다. 종료 코드 · 화면 · 산출은 BOM 없는 쪽과 같습니다(회귀 `test_json_bom.py`). 고치기 전 판은 종료 코드 1 이었고 까닭 글이 BOM 을
  말하지 않았습니다(「0째 바이트: 값이 아니다」 · `Cannot load database from: …`).
- **`apply_carryover_plan` 의 계획(plan.json)은 떼지 않습니다** — BOM 으로 시작하면 종료 코드 1(「plan_json — 계획 JSON 문법 — 0째 바이트:
  값이 아니다」)이고 덱을 쓰지 않습니다. 계획은 BOM 없이 저장하십시오.

**고치기 전 판은 이렇게 됐습니다**(2026-11-21 에 잰 것 — ★ 셋은 종료 코드 0 으로 틀린 덱입니다). 옛 판을 쓰는 자리에서는 덱 · 번들 · 조각 ·
격자 파일을 BOM 없이 저장하십시오.

- ★`matswap` 의 번들이 BOM 으로 시작하면 **틀린 덱**이 나왔습니다 — 첫 줄 `*PARAMETER` 가 읽히지 않아(`params=5` → `params=0`) 파트가 지워진
  옛 SECID · HGID 를 가리키고 번들 카드가 `&HGID1` 같은 매개변수 이름째 실렸습니다.
- ★`warpage` · `bend` 의 격자 파일이 BOM 으로 시작하면 **격자의 첫 행이 조용히 빠졌습니다** — 첫 줄이 숫자로 읽히지 않아서입니다. `bend` 는
  화면도 같고 산출만 달랐습니다(세 줄 격자의 `warpage` 와 한쪽에만 BOM 이 붙은 `dat_pair` 는 종료 코드 1).
- ★`ale` 의 재료 파일이 BOM 으로 시작하면 `*MAT_` 블록이 통째로 빠지고 `*EOS_` 만 실렸습니다(파트가 가리키는 MID 가 덱에 없습니다).
- `cad_solid_merge_to_deck` 은 조각의 BOM 붙은 `*KEYWORD` 줄을 앞 블록의 데이터 줄 자리에 실었습니다.
- 23 op 은 제 `*KEYWORD` 바로 뒤에 BOM 붙은 원본 `*KEYWORD` 줄을 한 번 더 실었고(`map` · `convert` · `assemble` 족 …), 19 op 은 산출 맨
  앞에 BOM 을 그대로 실었습니다(`merge` · `strip` · `contact` · `implicit` 족 …).
- `apply_carryover_plan` 은 BOM 붙은 조각을 「키워드 밖의 데이터 줄」 이라는 엉뚱한 까닭으로 거절했고, BOM 붙은 덱에서 낸 계획을 적용하면 BOM
  이 실린 덱을 썼습니다.

BOM 으로 시작하는 덱을 LS-DYNA 가 받는지는 재지 못했습니다(라이선스 만료) — 솔버에 바로 넣는 덱은 BOM 없이 저장하십시오. 이 도구가 쓰는 덱은
BOM 을 싣지 않습니다. 도움말 예시 밖의 설정 꼴은 재지 않았습니다.

#### (f) 단독 op 의 `output` 은 필수

단독 op(`wrap`·`update`·`restack`·`bend`·`indent`·`formstrain`·`convert`·`refine`·`elform`·`disconnect`·`iga`·`warpage`·`offset`·
`boundary`·`rbe`)에서 `output` 이 비어 있으면 입력 모델을 덮어쓰게 되므로 **종료 코드 1** 로 거절합니다. `generate box` 도 `output` 이
필수입니다. `boundary`·`rbe` 는 2026-11-07 까지 `output` 을 빼면 `model` 자리에 그대로 덮어썼습니다(종료 코드 0 — 플랫폼 카탈로그는 그것을
「output 선택 · 비우면 model」 로 적고 있었다). 사용자 결정(11-07)으로 거절로 바꾸고 카탈로그 문장도 고쳤습니다(boundary notes 에
남아 있던 「output 을 빼면 model 이름을 쓴다」 · 「폴더 없는 경로만 YAML 폴더 기준」 두 문장은 2026-11-08 에 고쳤습니다).

#### (g) 열거값은 오타를 거절

`select`·`mode`·`element_type`·`damping_preset` 같은 열거형 키에 모르는 값을 주면 조용히 기본값으로 떨어지지 않고
**종료 코드 1 + 출력 파일 없음** 입니다. 메시지 형식은 다음과 같습니다(대소문자 구분 여부는 키마다 다릅니다).

```
[ERROR] <op>: [<컨테이너>[i]: ]unsupported <키> '<값>' (allowed: a, b, c)
```

이 검증은 **단독 명령과 `assemble` 양쪽에 똑같이 걸립니다**(둘 다 같은 적용 코드를 지납니다).
예외적으로 `contact` 의 `type` 만 목록에 없는 값을 거절하지 않고 경고 후 그대로 씁니다([§25.2](#25-contact--접촉-정의-관리) 참조).
`restack`·`merge` 의 `pid_refs` 도 같은 규칙(종료 코드 1 + 출력 파일 없음)이지만 문구가 다릅니다 —
`invalid pid_refs '<값>' (must be one of strict, warn)` ([§12](#pid_refs--못-옮긴-자리가-남았을-때의-종료-코드)).

#### (o) 모르는 키는 경고 한 줄 — 종료 코드는 그대로 (2026-12-03)

op 이 읽지 않는 키를 YAML 에 적으면 키마다 `[WARN]` 한 줄을 내고 그대로 돕니다(종료 코드는 그대로). 오타로 보이면 가장 가까운 아는 키를
괄호에 붙이고, 하위 구역 · 목록 항목 안의 키면 자리를 ` — ` 뒤에 붙입니다.

```
[WARN] [contact] 모르는 키 frction (비슷한 키: friction) — contacts[] 항목
[WARN] [assemble] 모르는 키 notes
```

- 같은 키가 여러 번 나와도 한 줄입니다. 「비슷한 키」 는 대소문자를 무시한 편집 거리(이웃 두 글자 바꿈도 1)가 키 길이 4 글자 이하면 1, 8 글자
  이하면 2, 그 위면 3 안일 때만 붙입니다.
- 예전엔 마흔 op 이 모르는 키를 말없이 건너뛰어 오타(`frction` · `outptu`)가 기본값으로 돌았습니다.
- **파트를 고르는 칸은 예외입니다**(2026-12-23 — `assemble` 단계의 규칙(2026-12-22 · 사용자 결정 「멈추고 말한다」)을 단독 명령에도 같게). `target_pid` · `target_pids` 를 읽지
  않는 자리(맨 위 · 하위 구역 · 목록 항목)에 적으면 종료 코드 1 이고 파일을 쓰지 않습니다. 글은 `[ERROR] [load] 이 명령은 target_pid 를 쓰지 않는다 — 대상 파트는 loads[] 항목의 part 에
  적는다` 처럼 제 칸을 알려 줍니다. 파트를 `target_pid(s)` 로 고르는 명령(convert · refine · elform · wrap …)에 적은 `pid` · `pids` 와, 하나만 읽는 명령에 적은 나머지 이름(wrap 의
  `target_pids` · tetremesh · cnrb2spring 의 `target_pid`)도 같습니다. 예전엔 경고 한 줄 뒤 덱 전체에 걸렸습니다(종료 코드 0). 그 밖의 명령에 적은 `pid` · `pids` 는 모르는 키 경고
  그대로입니다. 회귀 `test_pid_selection.py` M.
- 이미 거절하던 op(`id_floor` · `rebind_entities_after_remesh` · `cad_solid_merge_to_deck` · `apply_carryover_plan`)은 그대로 거절합니다(종료 코드
  1). 이미 경고하던 op(`cnrb2spring` · `extract-parts` · `cleanup-nodes` · `foldsurface` · `stackwrap` · `applyfold` · `linkage-fit` · `refshell` ·
  `section` · `surfview` · `surfmesh` · `stackdiagram`)은 예전 문구 그대로입니다(「비슷한 키」 는 붙이지 않습니다).
- `assemble` 의 `operations[]` 항목은 형마다 따로 보지 않습니다 — 어느 형에도 없는 키만 알립니다(다른 형의 키를 적으면 예전처럼 말없이
  건너뜁니다). 하위 목록(`contacts` · `loads` · `boundaries` · `constraints` · `materials` 규칙 · `layers` · `targets` · `data_bbox`)은 그 목록의 키로
  봅니다. 단독 명령(`convert` · `bend` …)은 assemble 꼴로 줄 때의 머리 키(`base_model` · `operations` · `type` · `material` · `dynain_embed` ·
  `dynamic_relaxation`)를 아는 키로 봅니다 — `dynain_embed` 는 모든 단독 op 이 읽습니다(2026-12-03 · §15 의 주석).
- **구조 op(`convert` · `elform` · `disconnect`)의 맨 위 `config:` 감싸기**는 아는 줄입니다(2026-12-04 사용자 결정 「바이너리가 감싸기를
  안다」). 플랫폼(argbuild)은 이 셋의 설정을 `config:` 아래로 감싸 씁니다 — 이 파서들은 들여쓰기와 무관하게 줄마다 키를 읽으므로 감싼 안의
  키를 그대로 읽고 키 표로 잽니다(안의 오타는 그대로 경고). 이 전 판은 플랫폼 잡마다 「모르는 키 config」 거짓 경고를 냈습니다. 값을 준
  `config: x` 와 들여 쓴 `config:` 는 감싸기가 아니라 모르는 키입니다. 회귀 `test_yaml_unknown_keys.py` U-7.
- 회귀 `test_yaml_unknown_keys.py`(도움말 사례 전부가 「모르는 키」 줄 없이 돈다 · op 마다 오타 한 줄).
- **플랫폼에서는 `[WARN]` 줄이 작업의 경고 목록(`warnings`)에도 실립니다**(2026-12-23 · 사용자 결정 · 모든 op 공통) — 앞의 20줄까지이고, 넘으면 남은 수를 한 줄로 적습니다(같은 글은 한 번 ·
  한 줄 400자까지 · 세션 폴더의 경로는 세션 기준 이름). 작업의 상태와 종료 코드는 그대로이고, 실패한 작업에도 실립니다. 예전에는 로그를 열어야 보였습니다.
  경고의 글머리는 모든 op 에서 `[WARN]` 하나입니다(2026-12-23 — 전엔 약 30 곳이 `[WARNING]` · `[matdb] WARNING:` 꼴이라 여기에 실리지 않았습니다 · 회귀 `test_warn_tag.py`).
  절점이나 재질마다 한 줄씩 내던 두 경고(두께 식이 0 이하인 절점 · DB 에 짝이 없는 재질)는 한 줄로 모았습니다.
- 플랫폼 카탈로그(콘솔 op 편집기 · MCP 가 읽는 키 표)는 이 아는 키 표와 견준다(2026-12-04 · 회귀 `test_catalog_key_tables.py` —
  표에 있는 키가 카탈로그에 없으면 빨갛다). 단독 명령의 공통 머리 · `assemble` 의 `operations[]` 항목 키 · `meshfix` 구역 · `matswap` 맨 위
  키 … 148 개를 그때 채웠다.
- **설정 오류로 멈출 때도 경고가 먼저입니다**(2026-12-04). `assemble` 의 `sorce: formula`(→ 「invalid source ''」) · `squeeze` 의 `prts:`
  (→ 「No parts defined」) · `meshfix` · `tetremesh` 의 `modle:`(→ model 이 없다)처럼 오타가 멈춤의 까닭이면 그 「모르는 키」 줄이 `[ERROR]`
  줄보다 먼저 나옵니다. 이 전 판은 읽기가 오류로 멈추면 모은 경고를 버렸습니다.
- **`assemble` 의 `operations[]` 항목 안에 둔 맨 위 키**(`strict_no_write` · `base_model` · `dynamic_relaxation` · `dynain_embed` ·
  `flatten_includes`)는 읽지 않습니다 — 키마다 `[WARN] [assemble] 맨 위 키 X 는 operations[] 항목 안에서 읽지 않는다 — 맨 위로 옮겨라` 한 줄
  (2026-12-04 사용자 결정 「경고만」 · 종료 코드 그대로). 이 전 판은 아는 키라 경고도 없이 버렸습니다(항목 안 `strict_no_write: true` 가 들지
  않았습니다). 회귀 `test_strict_no_write.py` N-8(다섯 키 모두).

#### (p) 여러 줄로 접힌 값은 YAML 대로 잇는다 (2026-12-04)

PyYAML(플랫폼 argbuild · pyKooCAE — 기본 폭 80)은 긴 값을 여러 줄로 접어 씁니다. 모든 op 이 파서보다 앞에서 같은 규칙(논리 줄 앞단 —
`include/util/YamlLogicalLines.h`)으로 이어 읽습니다(사용자 결정 「쓰는 쪽은 안 접고 읽는 쪽은 이어 읽는다」).

| 꼴 | 예 | 읽는 값 |
|----|----|---------|
| 흐름 목록 · 매핑이 다음 줄로 | `target_pids: [2,⏎      3]` | `[2, 3]`(줄 사이 `#` 주석은 뗀다) |
| 평문이 키보다 깊은 다음 줄로 | `expression: 0.5 * sin(…) +⏎      0.05 * x1/L1` | 공백 하나로 이음(빈 줄은 줄바꿈) |
| 큰따옴표가 끝 `\` 로 | `output: "\uC544…\uB2C8\⏎  \uB2E4….k"` | `\` 뒤 줄바꿈은 지운다 · 다음 줄 앞 공백도 |
| 따옴표가 그냥 다음 줄로 | `part_title: 'Adhesive … by the⏎      QA team, status: approved'` | 공백 하나로 이음 |
| 홑 값의 목록을 여러 줄로(2026-12-23) | `keywords:⏎  - "*MAT_ELASTIC"⏎  - "*DEFINE_CURVE"` | `["*MAT_ELASTIC", "*DEFINE_CURVE"]` — 한 줄 꼴과 같다 |

- **맨 위 구역의 흐름 꼴(2026-12-26).** `material: {E: 1000.0, nu: 0.2}` · squeeze 의 `relax: {level: 2}` · map 의 `prestress: {output: pre.dynain}` 을 키마다 한 줄로 적은
  꼴과 같게 읽습니다. 모르는 키의 경고와 못 읽는 수의 종료 코드 1 도 같습니다. 이 전 판의 squeeze · `assemble` · 단독 op 은 흐름 꼴의 `material` 을 말없이 버리고 덱의 재질로 초기
  응력을 셌고, squeeze 는 이완 카드를, map 은 초기 응력을 내지 않았습니다(모두 종료 코드 0). 회귀 `test_yaml_flow_sections.py`.
- **흐름 꼴을 받는 다른 구역(2026-12-26).** meshfix 의 `gmsh` · `adaptive` · `boundary` · `quality`, tetremesh 의 `selection` · `quality` · `iterate` · `patch` · `improve` · `tetgen`,
  battery 의 `geometry` · `layer_thickness` · `materials` · `pouch` · `wound` · `tabs` · `pcm` · `indenter` · `ground_plate` · `contact` · `swelling` · `batch`, database 의 `ascii` · `binary` ·
  `extent`, ale 의 `detonation`, warpage 의 `data_bbox`(`assemble` 항목 안에서도), generate-var 의 `reference` · `variable_density` · `cross_section` · `options` 도 줄 꼴과 같습니다. 두 겹
  (`materials: {al_cc: {E: 50000}}` · `reference:` 아래의 `dimensions: {…}`)도 됩니다. 이 전 판은 그 값을 말없이 버리고 기본값으로 돌았고 `adaptive: {…}` · `iterate: {…}` 는 꺼짐으로
  읽었습니다(종료 코드 0). 그런 설정은 이제 적은 값대로 돌아 산출이 달라지고, 수로 못 읽는 값이 있으면 줄 꼴처럼 종료 코드 1 입니다.
- **목록의 항목을 `- {키: 값, …}` 한 줄로 적은 꼴은 읽지 않습니다(2026-12-26).** `operations` · `layers` · `clips` · `materials` 처럼 항목마다 키가 여럿인 목록이 그렇습니다. 종료 코드 1 과
  `목록 항목을 한 줄 꼴 「- {type: …}」 로 적었다 — 이 꼴은 읽지 않는다` 로 멈추고 아무것도 쓰지 않습니다 — 키마다 한 줄로 적으십시오. 이 전 판은 첫 키를 `{type` 으로 읽어, `formstrain` ·
  `disconnect` · `matdb` 가 모르는 키의 경고 한 줄 뒤에 그 칸이 빠진 덱을 냈습니다(종료 코드 0). 회귀 `test_yaml_unknown_keys.py`.
- **목록 칸은 한 줄 꼴과 여러 줄 꼴이 같은 뜻입니다(2026-12-23).** 대시는 키보다 들여 써도, 키와 같은 열에 두어도 됩니다(PyYAML 의 기본 꼴). 이 전
  판은 칸마다 읽는 꼴이 달라, 한 줄 꼴만 아는 칸이 여러 줄 목록을 버렸습니다 — `assemble` 의 strip `keywords` 는 「strip 에는 keywords 목록이
  필요하다」 며 멈췄고, 나머지는 **종료 코드 0** 이었습니다. fillet `faces` 는 모든 면을 둥글렸고, matswap `pids` · `mids` 는 번들을 덱 전체에
  걸었고, load · boundary · rbe 의 `direction` 과 wrap `center` 는 준 값 대신 기본값을 썼습니다. 고친 칸은 `assemble` 의 `keywords` · `faces` ·
  `pids` · `mids` · `center` · `direction` · `include` · `exclude` · iga 의 `targets[].target_pids` 와, 단독 strip · cclip 의 `keywords`, load ·
  boundary · rbe 의 `direction`, wrap 의 `target_pid` · `center`, iga 의 `targets[].target_pids`, applyfold 묶음 파일의 `parts` · `axis` ·
  `pivot` 입니다. 접촉의 `include` · `exclude` 는 목록이 아닌 한 낱말(`include: CLIP_1`)도 한 칸 목록으로 읽습니다 — 전의 `assemble` 은 그 줄을
  버렸습니다.
- **항목이 키 · 값 묶음인 목록**(`loads` · `boundaries` · `rbe` · `swaps` · `merge` · `layers` · `targets` · `material_cards` …)도 대시를 키와 같은
  열에 적은 꼴(PyYAML 의 기본 꼴)을 들여 쓴 꼴과 같게 읽습니다 — 논리 줄 앞단이 그 목록을 두 칸 들여 쓴 꼴로 고쳐 넘깁니다. 이 전 판의 단독
  `boundary` · `rbe` 는 그 꼴의 목록을 통째로 버리고 조건이 하나도 없는 덱을 냈고(종료 코드 0), 단독 `load` · `merge` · `matswap` 과 `assemble` 의
  `layers` · `targets` 는 엉뚱한 글로 멈췄습니다. 플랫폼이 쓰는 설정은 늘 들여 쓴 꼴이라 걸리지 않았습니다.
- **키의 차례는 뜻이 없습니다(2026-12-23).** 매핑과 목록 항목의 키를 어떤 차례로 적어도 산출이 같습니다 — 대시 줄에 어느 키가 와도 되고, `operations`
  항목의 `type` 도 첫 키가 아니어도 됩니다. 대시만 있는 줄 다음에 키를 적어도 됩니다(키는 대시보다 두 칸 넘게 들여 쓴다 — 한 칸이면 종료 코드 1). 이 전
  판에서 갈리던 자리 — squeeze · update 의 `parts` 는 대시 줄의 `pid` 말고는 버렸고(`- eps_x: -0.01` 의 그 값), `assemble` 의 iga `targets` 는 대시 줄의
  `element_size` · `ir` · `pr` …를, matdb `materials` 는 `mat_type` · `thermal` 을 버렸습니다(모두 **종료 코드 0**). iga 는 플랫폼이 쓰는 차례(짧은 키부터)
  로도 걸렸습니다. 단독 indent 는 `shape:` 뒤의 `type: indent` 를 모양 이름으로 읽었고, `assemble` 은 `type` 이 첫 키가 아닌 항목에서 멈췄습니다(종료
  코드 1). 대시만 있는 줄은 단독 boundary · rbe · matdb 와 `assemble` 의 load · boundary · rbe · matdb 가 그 항목을 버렸습니다(종료 코드 0). 회귀
  `test_config_key_order.py`. 단독 contact 의 `convert` 는 `action` 보다 앞에 적은 `facing` 을 버려, 마주 보지 않는 면까지 세트에 넣었습니다(종료 코드 0).
- 「- 값」 자리가 홑 값이 아니면(빈 항목 · `- a: 1` · `- [1, 2]`) `YAML N번째 줄: <키> 목록의 항목을 홑 값으로 읽지 못했다 …` 와 함께 종료 코드
  1 이고 아무것도 쓰지 않습니다. 회귀 `test_yaml_block_lists.py`.

- **블록 스칼라**(`|` · `>`) — 카드 키(`material_card` · `czm_material_card` · `material_cards` 항목)는 예전처럼 줄째 카드 규칙으로 읽습니다. 그
  밖의 키(`notes: |` 같은 메모)는 값을 YAML 대로 풀어 **한 값**으로 봅니다 — 안의 줄(`model: other.k` · `output: …`)을 키로 읽지 않습니다. 이 전
  판은 카드 키를 모르는 op 마다 그 줄을 진짜 키로 읽어, `notes: |` 안의 `output: old_box.k` 가 산출 이름을 바꿨습니다(generate · refshell)
  — 이제 「모르는 키 notes」 한 줄입니다.
- **이을 수 없는 꼴은 종료 코드 1**(「조용히 버리지 않는다」): 닫히지 않은 따옴표(`… 따옴표가 닫히지 않았습니다`) · 닫히지 않은 `[`/`{`,
  키보다 깊은 다음 줄에 `': '` 가 있는 평문(`notes: v2⏎  E: 5.0` — PyYAML 도 거절), 줄 끝 주석 · 주석 줄 뒤의 더 깊은 줄, 대시 뒤 탭(`-⇥x` · `- ⇥x` —
  대시 뒤에는 빈칸만 · PyYAML 도 거절 · (d)) · 쌍점 뒤 탭(`c:⇥2`) · 값 뒤 탭(`- x⇥` · `c: 2⇥` — (d) · 2026-12-04) · 따옴표 · 블록 글 · 주석
  밖의 그 밖의 탭(키 안 · 흐름 꼴 안 · 탭만 든 빈 줄 · 이음 줄 — (d) · 2026-12-05).
  글은 `[ERROR] [<op>] YAML <N>번째 줄: …` 입니다. 이 전 판은 첫 줄만 값으로 읽어 둘째 줄 칸을 버리거나(strip 이 접힌 `*MAT_ELASTIC` 를 남겼다 ·
  bend 수식이 반만 남았다 · relax 산출 이름이 `"\uC544…\` 였다) 이어진 줄을 키로 읽었습니다(「모르는 키 QA team, status」).
- 탭 검사(d)와 같은 자리(파싱 앞)에서 봅니다 — 되감을 수 없는 입력(파이프)은 파서가 열 때 같은 규칙으로 보고 까닭을 그대로 냅니다.
- 회귀 `test_yaml_logical_lines.py` · `test_yaml_escaped_values.py`(PyYAML 기본 폭 80 으로 접힌 비 ASCII 경로 — 예전 시험은 `width=4096` 으로 접힘을 가렸다).

#### (q) 큰따옴표 안 역슬래시 — 모르는 이스케이프는 그대로, 풀린 제어 문자는 거절 (2026-12-04)

큰따옴표 값은 YAML 이스케이프(`\n` · `\t` · `\r` · `\b` · `\a` · `\0` · `\"` · `\\` · `\/` · `\xHH` · `\uHHHH` · `\UHHHHHHHH` …)로 풉니다 — PyYAML 이
쓰는 `"\uD55C\uAE00 dir/a.k"` 는 예전처럼 `한글 dir/a.k` 입니다. 사용자 결정 「모르는 이스케이프는 그대로 + 제어 문자는 거절」:

- **YAML 이 정하지 않은 이스케이프는 역슬래시째 둡니다** — `"C:\Users\x.k"`(`\U` 뒤가 16진 8 자리가 아니다 · `\x` 뒤가 16진 2 자리가 아니다)는
  `C:\Users\x.k`, `"in\dir.k"`(`\d`)는 `in\dir.k` 입니다. 이 전 판은 역슬래시를 떼어 `C:Usersx.k` 를 찾았습니다.
- **풀린 값에 제어 문자(줄바꿈 · 탭 · CR · 그 밖의 C0 · DEL)가 들었는데 그 값이 파일 이름 · 경로 · 카드 글이면 종료 코드 1** — 아무것도 쓰지
  않습니다. `output: "res\dir\new.k"`(`\n` 이 줄바꿈으로 풀린다) · `part_title: "PLATE\n*END"`(제목 줄 뒤에 `*END` 키워드 줄을 심었다) ·
  `title: "A\tB"`. 글 끝은 늘 「Windows 경로는 작은따옴표로」 입니다 — 작은따옴표 값에는 이스케이프가 없습니다(`output: 'res\dir\new.k'` 는 그 글자
  그대로).
- 가리는 키는 앞단 한 곳(`yamlIsPathOrTextKey`)입니다 — 경로(`model` · `base_model` · `output` · `input` · `mesh` · `file` · `deck` · `plan` ·
  `report` · `fragment(_map)` · `range_diff` · `entities` · `old_deck` · `new_deck` · `reference` · `ref` · `curve` · `groups` · `folded` ·
  `material_db` · `dynain` · `dat` · `flat_detail` · `detail_flat` · `flat_stack` · `bent` · `bent_shell` · `shell_bent` · `compare` ·
  `free_output` · `include`) · 카드 글(`title` · `part_title` · `name` · `title_prefix` · `heading` · `keyword` · `keywords`) · 꼬리 `_file` ·
  `_path` · `_dir` · `_deck` · `_mesh` · `_title` · `_prefix`. 쓰는 자리가 마흔여 op 에 흩어져 있어 읽는 때 한 번 봅니다. 그 밖의 키
  (`notes: "a\nb"` 같은 메모)는 막지 않습니다.
- 회귀 `test_yaml_backslash_values.py`.

#### (r) 참 · 거짓 값 (2026-12-04)

`dynain_embed` · `dynamic_relaxation`(assemble) · `flatten_includes` · `strict_no_write` 는 공통 규칙으로 읽습니다 — `true` · `yes` · `on` · `1` 은
참, `false` · `no` · `off` · `0` 은 거짓(대소문자 무관 — PyYAML(YAML 1.1)이 참 · 거짓으로 읽는 꼴). 그 밖의 값은 assemble 이 종료 코드 1,
**단독 op 의 `dynain_embed` 도 종료 코드 1** 이고 아무것도 쓰지 않습니다(2026-12-04 사용자 결정 「둘 다 rc 1」 — 이 전 판은 경고 한 줄 뒤
거짓으로 읽어 종료 코드 0 · 초기 카드를 `.dynain` 으로 따로 썼다). 단독 op 의 `flatten_includes` 만 경고 한 줄 뒤 거짓입니다. 그 앞 판은
`dynain_embed` · `dynamic_relaxation` 을 소문자 `true` · `yes` · `1` 만 참으로 읽어 `True` · `TRUE` · `on` 을 말없이 거짓으로 읽었습니다(초기
카드를 `.dynain` 으로 따로 썼다). 회귀 `test_target_pid_values.py` ⑤ · ⑥(dynain_embed 를 읽는 단독 op 열다섯 모두).

2026-12-26 부터 op 마다의 참 · 거짓 칸(relax · modal · implicit · stabilize · database · matdb · warpage · indent · offset · squeeze · cclip · battery · tetremesh · meshfix · modelmeta · 그림 op ·
map 의 뒤집기 · assemble 의 op 안 칸 …)도 이 규칙입니다 — 그 밖의 값은 `<키> 를 참 · 거짓으로 읽지 못했다 — '<값>'` 과 종료 코드 1 이고 아무것도 쓰지 않습니다. 값을 적지 않은 칸
(`strip:` · `~` · `null`)은 안 준 것으로 보고 기본값을 씁니다. 이 전 판은 소문자 `true` · `yes` · `1` 만 참으로 읽고 나머지를 모두 거짓으로 읽어, `strip: True` 나 `energy: on` 이 꺼진 채
종료 코드 0 으로 돌았습니다. 회귀 `test_yaml_switch_values.py`.

#### (s) 옵션 변형 요소 — 공용 리더가 읽고 쓴다 (2026-12-04 · D17)

사용자 결정 「리더 전체 확장」 — 공용 리더(`KFileReader` · info · modelmeta · surfmesh(3D 뷰어) · map · 그림 op · 덱을 고치는 op 이 같이
쓴다)가 다음 요소 블록을 **메시에 담습니다**. 이 전 판은 건너뛰어 그 파트가 없는 것처럼 굴었습니다(3D 뷰어가 「있다」 고만 알리고 그리지
못했습니다 · offset · bend 가 「파트가 없다」 · map 이 그 요소만 쓰는 절점을 옮기지 않아 요소가 찌그러졌습니다).

| 블록 | 카드(Vol_I) | 메시에 담는 것 |
|------|-------------|----------------|
| `*ELEMENT_SOLID_ORTHO` · `_DOF` · `_ORTHO_DOF` | Card 1 · 절점 카드(옛 한 줄 꼴도) · A · D 줄 · NS1-NS8 줄 | 코너(사면체 · 쐐기 판정 그대로) |
| `*ELEMENT_SOLID_H20` · `_T15` · `_P21` · `_H27` · `_P40` · `_H64` · `_T20` | 절점 수 옵션 — 절점 카드 둘 이상 | 2차 솔리드(코너 + 전체 절점) |
| `*ELEMENT_SOLID_TET4TOTET10` · `_H8TOH20` · `_H8TOH27` · `_H8TOH64` | 변환 옵션 — 덱에는 원래 4 · 8 절점 | 1차 요소(그 파트의 ELFORM 이 고차여도) |
| `*ELEMENT_TSHELL_BETA` | Card 1(N1-N8) · BETA 줄 | 두께 셸 |
| `*ELEMENT_SHELL_COMPOSITE` · `_COMPOSITE_LONG` · `*ELEMENT_TSHELL_COMPOSITE` | Card 1 · 층 카드(아래) | 셸(N1-N4) · 두께 셸 |

- **카드 경계는 정본 한 곳**(`elementCardSpan` · COMPOSITE 는 `compositePlyLine`)입니다. 층 카드는 Card 1 뒤 데이터 줄 가운데 **넷째 칸(10 칸 표 ·
  long 20)이 0 이거나 빈 줄**입니다(Vol_I 「The fourth field must be zero or blank to be interpreted as a Card 6」). 넷째 칸이 0 이 아니어도 Card 1
  꼴(정수 칸 폭으로 자른 EID · PID · N1-N4 가 모두 양의 정수)이 아니면 층으로 읽습니다 — 넷째 칸에 MID2 를 둔 설명서 밖 덱에서 층 줄을 요소로 읽어
  진짜 요소를 덮지 않습니다. N4 가 0 이거나 빈 삼각형(N1 · N2 · N3 이 서로 다르다)도 Card 1 입니다(2026-12-26 — 이 전 판은 앞 요소의 층으로 삼켜 그 삼각형을 말없이 잃었습니다). COMPOSITE 를 다른 옵션과 쌓은 꼴(`_COMPOSITE_OFFSET` 따위) · 모르는 옵션은 예전처럼 읽지 않습니다.
- **변환 옵션의 카드 줄 수는 그 파트의 ELFORM 을 보지 않습니다** — 이 전 판은 ELFORM 23 파트의 `_H8TOH20` 카드를 20 절점(세 줄)로 세어 다음
  카드를 삼켰고 info 가 「파트 미정의」 를 냈습니다(`/data` 의 TET4TOTET10 연구 덱 여섯은 사면체 4,000 · 5,760 개가 메시에 없었습니다 — LS-DYNA 는
  정상 종료).
- **되쓰기** — 블록 키워드와 절점 카드 뒤 덧카드 원문(ORTHO 의 A · D · DOF 의 NS · BETA · 층)을 메시가 들고(`Mesh::elementVariants`), 쓰는 쪽은
  그 요소를 맨 `*ELEMENT_SOLID` 로 쓰지 않습니다. 원본을 따라 쓰는 쓰기(map · shellmap · squeeze)와 덱 줄을 고치는 op(assemble 계열)은 손대지
  않은 카드를 **바이트 그대로** 옮기고, 메시로 덱을 짓는 쓰기(tetremesh)는 그 키워드 · 덧카드째 씁니다(Card 1 · 절점 카드는 표준 꼴로).
- **절점만 바꾸는 op** — disconnect 는 변형 카드의 절점 줄(옛 한 줄 꼴이면 Card 1)만 새 절점으로 고치고 Card 1 · 덧카드는 그대로 둡니다.
  2차 변형(`_H20`)도 붙은 면의 중간절점까지 나눠 절점 줄을 고칩니다(2026-12-04 — 전엔 rc 1 · §19).
- **변형 요소 물려주기 규칙**(2026-12-04 · 사용자 결정 「변형 요소 물려주기 규칙」) — 이 전 판(D17)은 새 요소로 바꿔 끼우거나 차수를 바꾸는
  op 이 변형 요소를 만나면 rc 1 이었습니다. 이제 물려줄 뜻이 정해진 것은 물려줍니다.

  | op | 물려주는 것 | 뜻 |
  |----|-------------|----|
  | refine · split · fillet 의 야코비안 고침 | `_ORTHO`(A · D — D 가 0 이면 A1 = BETA 각) · 변환 옵션(`_H8TOH20` … — refine · split 의 육면체 자식 · `_TET4TOTET10` — 사면체 자식) · 셸 COMPOSITE 층(refine 의 면내 쪼갬) | 자식은 부모 안에 놓인다 — 부모의 키워드 · 덧카드를 **그대로**. 자식 카드는 부모의 키워드 블록(Card 1 `EID PID` · 절점 줄 · 덧카드 / 셸은 Card 1 `EID PID N1-N4` · 층 줄). 맨 두께 셸(`*ELEMENT_TSHELL`)의 refine · split 자식은 두께 셸이다(2026-12-04 · 6 — 자식은 부모의 국소 절점 차례를 받아 두께 방향 N1-N4 → N5-N8 이 같다 · 이 전 판은 `*ELEMENT_SOLID` 로 써 두께 셸 파트에 솔리드가 섞였다). 같은 assemble 에서 그 자식을 다시 쪼개면(split · fillet 의 야코비안 고침) 손자도 같은 키워드 · 덧카드 · 두께 셸을 받는다(2026-12-05 · δ8a M1 · M2 — 이 전 판은 split 의 손자를 맨 `*ELEMENT_SOLID` 로, fillet 의 사면체를 맨 사면체로 썼다) |
  | convert(tet10 · hex20) · elform 올림 | `_ORTHO` · `_DOF`(A · D · NS 그대로) · 그 차수의 변환 옵션(`_TET4TOTET10` + tet10 · `_H8TOH20` + hex20) | 같은 요소다 — `_ORTHO` · `_DOF` 는 키워드 · Card 1 · 덧카드를 두고 절점 줄만 10 · 20 절점으로(옛 한 줄 꼴이면 Card 1 을 `EID PID` 로). 변환 옵션은 할 일을 마쳐 떼고 맨 `*ELEMENT_SOLID` 의 두 줄 카드로 — 20 절점은 `*ELEMENT_SOLID_H20` 으로(그 블록에서 빼 끝에 쓴다) |
  | elform 내림 | `_ORTHO` · `_DOF`(2차 파트의 맨 키워드 카드) · 절점 수 옵션(`_H20` …) · 변환 옵션(`_TET4TOTET10` · `_H8TOH20` … — 2026-12-04) | `_ORTHO` · `_DOF` 는 절점 줄만 8 절점으로(남는 절점 줄은 뺀다). 절점 수 옵션은 떼고 맨 `*ELEMENT_SOLID` 의 8 절점 카드로. 변환 옵션은 1차 ELFORM(13 · 2 …)으로 내리면 떼고 맨 `*ELEMENT_SOLID` 의 같은 4 · 8 절점 카드로(옵션은 섹션 ELFORM 이 2차여야 한다 — Vol_I *ELEMENT_SOLID Remark 1 · 이 전 판은 키워드를 그대로 두어 1차 섹션과 어긋난 덱을 rc 0 으로 냈다) |
  | tetremesh(2026-12-04 · δ7b) | 패치의 부모 사면체가 **모두 같은** 키워드 · 칸 폭 · 덧카드일 때 그것(`_ORTHO` 의 A · D · `_DOF` 의 NS · 변환 옵션 `_TET4TOTET10`) | 다시 나눈 사면체는 부모 하나 안에 놓이지 않는다 — 부모가 모두 같으면 새 사면체 모두가 그 키워드 · 덧카드를 받는다. 섞였으면(맨 요소와 변형 · 덧카드가 다른 변형) rc 1 · 산출 없음(글에 「섞여」 · 지운 요소 번호). 회귀 `test_tetremesh_inherit.py` |

  **뜻이 정해지지 않은 것은 rc 1 그대로**(결정 거리) — `_DOF` 의 스칼라 절점(NS)을 쪼갠 자식에 나누기 · 2차(절점 수 옵션) 요소 쪼개기 ·
  이미 2차인 요소 convert · 두께 셸 변형(`_BETA` · `_COMPOSITE`)을 쪼개거나 차수 바꾸기 · 여러 옵션을 쌓은 꼴의
  옵션 떼기. 셸 COMPOSITE 의 차수 바꾸기(convert quad8 · tria6 · elform 올림 · 내림)는
  2026-12-04 부터 받습니다(δ6a 설계 「권고대로 모두」 — 같은 요소라 층 카드(MID · THICK · B)를 그대로 두고 Card 1 의 절점만 · 층은 두께 방향
  적분점이라 면내 절점 수와 무관하다 · 회귀 `test_variant_b_rules.py` B-1). fillet 이 변환 옵션 육면체(`_H8TOH20` · `_H8TOH27` · `_H8TOH64`)를
  사면체로 나누면 자식은 사면체의 변환 옵션 `*ELEMENT_SOLID_TET4TOTET10` 에 씁니다(같은 날 · 같은 권고 · B-2 — 다른 옵션과 쌓은 꼴은 rc 1).
  **자식은 새 파트 · 섹션으로 갑니다**(2026-12-05 · 사용자 결정 「새 파트 · 섹션으로 옮긴다」 · 번호 「가장 큰 번호 다음 · <원 제목>_TET10」) —
  Vol_I *ELEMENT_SOLID Remark 1 이 `_TET4TOTET10` 에 ELFORM 16 · 17 을 요구해 부모 파트의 섹션(ELFORM 23 …)에 설 수 없기 때문입니다. 원 PID 마다
  새 PID 와 새 SECID 를 덱에서 가장 큰 번호 다음(인클루드까지 · 원 PID 차례)으로 내고, 새 섹션은 원 섹션 Card 1 의 사본(SECID 와 ELFORM 만 —
  ELFORM 17 = 이 바이너리의 tet10 올림 기본 · 원이 `*SECTION_SOLID_TITLE` 이면 제목 뒤 `_TET10` · EFG · SPG · MISC 덧카드는 싣지 않는다), 새 `*PART`
  는 원 블록의 사본(제목 뒤 `_TET10` — 80 열을 넘으면 원 제목을 74 바이트(UTF-8 글자 경계)로 줄인다 · PID · SECID 만 새 번호 · MID 등 나머지 칸 ·
  `_CONTACT` · `_PRINT` 같은 옵션 덧카드는 그대로)입니다. 한 실행의 fillet 여럿은 같은 원 PID 에 같은 새 파트를 다시 씁니다. 원 파트가 강체
  (`*MAT_RIGID` · `*MAT_020`)이거나 `*PART_INERTIA` 면 새 파트로 옮기면 강체가 둘로 갈려 절점을 나눠 쓰거나(Vol_I *CONSTRAINED_RIGID_BODIES
  Remark 2) 박아 둔 질량 · 관성이 두 벌이 되므로 restack 과 같은 꼴로 종료 코드 1 입니다(사용자 결정 F2-1 — 「fix_jacobian: false 로 끄거나 그 파트를
  빼고 돌리십시오」). MID 를 `&변수` 로 적었어도 같습니다(2026-12-28 — 이 전 판은 그 강체를 둘로 갈랐습니다 · 종료 코드 0). 원 PID 를 가리키던 카드는 restack 의 PIDREF 규칙(§12 표 12-3)을 **「더하기」 뜻**으로 따릅니다(사용자 결정 G5 · 2026-12-05) — 원 PID 가 든 `*SET_PART_LIST`(`_TITLE`)에는 새 PID 를 더하고 `*SET_PART_COLUMN` 은 그 줄을 새 PID 로 복제하며(원 PID 는 남긴다), 접촉 Card 1 이 원 PID 를 파트로 직접 가리키면(STYP 3) {원 PID, 새 PID} 의 새 `*SET_PART_LIST` 로 바꾸고 STYP 를 3 → 2 로 고칩니다. 그 밖에 원 PID 를 직접 가리키는 카드(스칼라 PID 칸 — `*DAMPING_PART_*` · `*PART_MOVE` · `*CONSTRAINED_RIGID_BODIES` … · 칸 뜻이 카드마다 다른 키워드 · `*INCLUDE` 가 있는 덱)는 덱 머리의 `$ KOOREMAPPER-PIDREF` 블록에 적고 덱을 쓴 뒤 종료 코드 1 입니다 — 이미 있는 연산 공통 키 `pid_refs: warn` 을 fillet 항목에 주면 같은 보고에 종료 코드 0(새 사용자 키 없음). 한 키워드 아래 쌓은 줄은 줄마다 봅니다. 파트를 바로 적는 접촉(`*CONTACT_ENTITY` · `_GEBOD_…` · `_SPG` · `_GUIDED_CABLE`)은 카드를 그대로 두고 새 PID 가 그 접촉에 들지 않는다고 `maybe` 로 말합니다(종료 코드는 그대로 — 2026-12-26, 이 전 판은 둘째 줄부터의 원 PID 와 이 접촉들을 말하지 않았습니다). 보고 글은 「fillet 이 사면체 자식을 새 파트로 옮긴 원 PID …」 이고 restack · merge 의 글 · 동작은 그대로입니다(회귀 `test_fillet_pidrefs.py`). 이 전 판은 자식을 부모 파트에 두어 ELFORM 23
  섹션 아래 `_TET4TOTET10` 이 섰습니다. 솔버로는 재지 못했습니다(라이선스 만료). 회귀 `test_fillet_tet10_part.py`. **restack · merge(assemble · 단독) · meshfix** 는 새 요소가 한 부모 안에
  놓이지 않습니다(층 경계 · 합친 층 · 다시 나눈 사면체) — 2026-12-04 부터 **부모가 모두 같은 키워드 · 덧카드**(같은 변형 · 같은 칸 폭 · 같은
  덧카드 원문)일 때만 그 키워드 · 덧카드를 새 요소에 물려줍니다(δ6a 설계 「권고대로 모두」 · 회귀 `test_variant_b_rules.py` B-3). 물려주는 꼴은
  솔리드 변형뿐 — 절점 수 옵션(2차)은 새 1차 요소에 물려주지 않고, 변환 옵션은 새 요소의 꼴(육면체 `_H8TOH*` · 사면체 `_TET4TOTET10`)이 맞을
  때만. `_ORTHO` 는 D 가 영벡터여도(A1 = BETA 각 — 요소 틀에서 재는 각) 그 키워드 · 덧카드 원문을 그대로 물려줍니다(2026-12-05 · 사용자 결정
  「둘 다 물려준다」 — tetremesh 와 같고 알림도 없다 · 그 전엔 그 꼴만 rc 1 로 거절했다 · 회귀 B-3). 맨 요소와 섞였거나 ·
  덧카드가 갈리거나 · 셸 · 두께 셸 변형(restack 의 셸 · 두께 셸 층 포함)이면 예전처럼 거절합니다(글에 까닭). tetremesh 는 위 표대로 — 부모가 모두 같으면 물려준다(`_ORTHO` 의 D 가 영벡터인 꼴도 — refine · split 과 같은 뜻 · 2026-12-04 δ7b). 회귀 `test_variant_inherit.py`(I · 29 항) · `test_variant_elements.py` F.

  **거절을 지키는 넷과 그 까닭**(2026-12-04 · 사용자 결정 「δ6a 설계 권고대로 모두」 — 거절 유지):
  1. `_DOF` 쪼개기 — 스칼라 절점(NS)은 요소의 절점마다 붙은 추가 자유도입니다. 쪼갠 자식의 새 절점에 줄 스칼라 절점이 없고(새로 지으면
     초기값 · 구속을 정할 수 없다) 부모의 NS 를 자식이 나눠 쓰면 자식끼리 그 자유도를 묶어 버립니다.
  2. 2차(절점 수 옵션 · 맨 2차 카드 · **2차 셸** — 2026-12-05 사용자 결정 G4) 쪼개기 — 자식의 중간절점은 부모의 2차 형상함수 위에 놓여야
     하고(곧은 모서리 가운데가 아니다) 부모의 중간절점을 자식이 나눠 쓰는 규칙이 정해지지 않았습니다. refine 은 대상에 8 절점 사각 · 6 절점 삼각
     셸(카드의 N5-N8 에 절점 — 옛 꼴 삼각 포함)이나 맨 2차 솔리드 카드가 있으면, split 은 맨 2차 육면체 · 오면체 카드가 있으면(split 이 쪼개지
     않는 10 절점 사면체는 세지 않는다 — 그 파트는 「no target HEX8/PENTA6」 종료 코드 0 · 2026-12-06) `<op>: 대상에 2차 요소가
     있다(… — 2차 요소를 쪼개 2차 자식을 짓지 않는다 — 첫 요소 … · PID …). target_pid(s) 로 그 파트를 빼거나 먼저 1차로 내린다` 로 종료 코드 1
     입니다(산출 없음). 이 전 판은 2차 셸을 코너로 쪼개 4 절점 자식을 ELFORM 23 · 24 섹션 아래 두고 옛 중간절점을 고아로 남겼고(종료 코드 0 ·
     `_THICKNESS` 의 THIC5-8 도 버렸다), 맨 2차 솔리드는 왕복 검증에 우연히 걸리거나(20 절점) 「no eligible elements found」 로 지나갔습니다(10 절점
     사면체). 회귀 `test_second_order_split_refusal.py`.
  3. 두께 셸 `_BETA` · `_COMPOSITE` 쪼개기 — 두께 방향으로 나누면 층(두께 방향 적분점) 묶음을 어느 자식에 줄지와, BETA 각을 재는 요소
     틀이 자식에서 무엇인지 정해지지 않았습니다(맨 두께 셸은 자식이 두께 셸로 받는다 — §17).
  4. offset 의 2차 원천 + `element_type: tshell` · `shell` · `connection_mode: czm` · `contact` · `offset_direction: both` · `prestress_mode:
     dual_offset` · 10 절점 사면체 원천 — 두께 셸 · 셸 층은 8 · 4 절점이라 원천 면의 중간절점을 잇지 못하고, 접착 요소(ELFORM 19 · 20)도
     8 절점이며, 떼는 접촉은 중간절점을 나누지 않고, both · dual 은 원천 면 절점을 옮기는 모드라 2차 면의 중간절점을 함께 옮길 규칙이
     없고, 사면체 원천은 돋는 층이 15 절점 쐐기여야 해 이 op 의 20 절점 육면체 층으로 짓지 못합니다(§22). **2차 셸 원천**(8 절점 사각 · 6 절점 삼각)은
     `element_type` 이 무엇이든 종료 코드 1 입니다(2026-12-05 · 사용자 결정 G4 — 이 전 판은 코너만 읽어 원천의 중간절점과 이어지지 않은 1차 층을
     종료 코드 0 으로 지었다).

  셸 `*ELEMENT_SHELL_DOF`(맨 셸 갈래가 읽는다 — Card 5 의 NS1-NS4)도 같은 규칙입니다 — convert quad8 · tria6 · elform 올림 · 내림은 같은
  요소라 Card 1 만 고치고 Card 5 를 그대로 둡니다(이 전 판은 Card 5 를 버려 그 키워드에 Card 5 가 없는 덱 — 다음 요소의 Card 1 을 NS 로
  읽는다 — 을 rc 0 으로 냈다). refine 은 그 요소가 스칼라 절점을 쓰면 rc 1 입니다(이 전 판은 자식을 맨 `*ELEMENT_SHELL` 로 써 NS 가 글 없이
  사라졌다).
- **맨 셸 덧카드도 물려준다**(2026-12-04 · F2) — `*ELEMENT_SHELL_THICKNESS` · `_BETA` · `_MCID`(Card 2: THIC1-4 + BETA · MCID · 중간절점이 있으면
  Card 3: THIC5-8) · `_OFFSET`(Card 4) · `_DOF`(Card 5)와 그 조합(Vol_I *ELEMENT_SHELL)은 맨 셸 갈래가 읽어 변형 표에 없지만 같은 규칙입니다.

  | op | 덧카드 | 규칙 |
  |----|--------|------|
  | convert quad8 · tria6 · elform 올림 · 셸 내림 | Card 2 · 4 · 5 그대로 · Card 3 은 중간절점이 생기면 더하고 사라지면 뺀다 | 같은 요소다. 칸 k 의 THIC 는 그 칸 절점의 두께 — 코너는 옛 값, 새 중간절점은 **모서리 두 끝의 평균**(THIC5 = (THIC1 + THIC2)/2 …). 절점 차례가 바뀌는 칸(삼각형의 N4)은 Card 2 를 그 절점의 두께로 다시 쓰고 BETA · MCID 칸은 원문 그대로 |
  | refine(1:2 · 1:3) | 부모의 키워드 · Card 2 · 4 · 5 | 자식은 부모의 키워드 블록에. 자식 코너의 THIC 는 부모 절점 두께의 보간(사각형 쌍선형 · 삼각형 무게중심 — 자식 절점의 자리로 부모 안의 매개변수를 되짚는다). BETA · MCID · OFFSET · DOF 줄은 그대로(DOF 가 스칼라 절점을 쓰면 예전처럼 rc 1) |

  THIC 0(빈칸)은 그 절점의 두께가 `*SECTION_SHELL` 의 값이라는 뜻(Vol_I Remark 6)이라 평균 · 보간에서는 섹션 T1 로 셈하고, 넷 다 0 이면 자식 ·
  중간절점도 0(섹션 그대로)입니다. 실수 칸 폭은 16(long 20) · 콤마 Card 2 는 콤마로 씁니다. 이 전 판은 refine 이 자식을 맨 `*ELEMENT_SHELL` 로 써
  덧카드를 글 없이 버렸고, quad8 · tria6 · 셸 내림은 Card 1 만 고쳐 쓰고 Card 2 · 3 · 4 를 버려 키워드만 남은 깨진 덱(다음 요소의 Card 1 을
  두께로 읽는다 — StepForge `assembled.k` 실측: 140 요소가 되읽기 94)을 종료 코드 0 으로 냈습니다. 회귀 `test_shell_option_cards.py`(P · 17 항).
- **셸의 변환 옵션도 솔리드의 변환 옵션과 같은 규칙입니다**(2026-12-26) — `*ELEMENT_SHELL_SHL4_TO_SHL8` 은 3 · 4 절점으로 적은 셸을 LS-DYNA 가 6 · 8 절점 셸로 바꾸게 하는 옵션이고,
  그 파트의 ELFORM 은 23 이나 24 여야 합니다(Vol_I *ELEMENT_SHELL Remark 9).
  - 1차 ELFORM 으로 내리는 `elform` 은 키워드에서 이 옵션을 떼고 절점 카드는 그대로 둡니다(「conversion option dropped from N shell element(s)」).
  - `quad8` · `tria6` · `elform` 23 · 24 는 이 옵션을 떼고 중간절점까지 적은 카드를 씁니다.
  - `refine` 이 지은 요소는 부모의 키워드를 이 옵션째 받습니다. 절점은 3 · 4 개이고 ELFORM 은 그대로입니다.
  - 같이 적은 두께 · BETA · OFFSET · DOF 옵션과 그 카드는 위 표대로 남습니다.
  - `COMPOSITE` 와 쌓은 꼴(`*ELEMENT_SHELL_COMPOSITE_SHL4_TO_SHL8`)은 읽지 않습니다. 매뉴얼은 옵션을 쌓는 것이 「어떤 경우에는」 된다고만 하고 이 짝을 말하지 않습니다(Vol_I *ELEMENT_SHELL). 그 파트에
    1차 ELFORM 을 주는 `elform` 은 섹션을 그대로 두고 까닭을 말합니다(이 전 판은 섹션만 바꿔 옵션과 어긋난 덱을 냈습니다).
    `info` 도 2026-12-28 부터 이런 솔리드 · 셸 · 두께 셸 블록을 읽지 않았다고 `[WARN]` 한 줄로 말합니다(요소 수 · 파트 수 · 치수에 들지 않습니다. 종료 코드는 그대로입니다).

  이 전 판은 `elform` 이 1차 섹션 아래 이 옵션을 남겼고, `quad8` · `elform 23` 은 8 절점 카드를 이 옵션 아래에 적었으며, `refine` 은 새 요소를 옵션 없는 `*ELEMENT_SHELL` 에 적어 ELFORM 23
  파트가 4 절점 요소를 가졌습니다. 모두 종료 코드 0 이었습니다. 회귀 `test_shell_conversion_option.py`.
- **N4 를 0 으로 적은 삼각형 셸은 N4 = N3 인 삼각형입니다**(2026-12-28) — LS-DYNA 와 같습니다. 고정 칸에서 N4 칸이 빈 카드도 같습니다. 입력의 카드는 바이트 그대로 두고, 새로 짓는 요소와
  세그먼트에는 N3 을 두 번 적습니다. 이 전 판은 `info --strict` 가 「references non-existent node 0」 으로 종료 코드 1 이었고, `warpage` 의 초기응력이 틀렸고, `section` 이 단면 조각을 잃었고,
  `offset` 이 쓰이지 않는 절점을 하나 더 지었고, `load` 가 세그먼트의 N4 를 0 으로 적었습니다(뒤의 넷은 종료 코드 0). `refine` · `elform` · `convert` · `disconnect` 는 전에도 맞았습니다.
  N1 · N2 · N3 만 적고 줄이 끝난 카드는 절점 칸이 모자란 카드로 셉니다(`info` 가 말하고 덱을 쓰는 연산은 거절합니다 — 전과 같습니다). 회귀 `test_triangle_shell_n4_zero.py`.
- **COMPOSITE 를 아는 곳** — 리더 · 색인(assemble 계열의 지우기 · 왕복 검증 · info 의 「파트 미정의」) · cleanup-nodes(층 줄의 MID · 두께를
  절점으로 세지 않는다 — 이 전 판은 되읽기에서 rc 1) · extract-parts(그 파트를 뽑고 층 MID 의 재질도 싣는다 — 이 전 판은 「요소가 없다」) ·
  matswap · matdb(층이 가리키는 MID 를 쓰임으로 보아 지우지 않는다). cnrb2spring · 단독 merge · hfdamp · cclip 도 2026-12-04 부터 자체 줄
  걸음을 걷고 정본 걸음(`forEachElementCard` — 색인 `ecBuildIndex` 와 같은 걸음의 공개 창구 · 카드 경계 `elementCardSpan` · 층
  `compositePlyLine`)을 씁니다(사용자 결정 「COMPOSITE 를 아는 걸음 전부」 — §43.2 · §43.4 · §43.9 · §43.11). 공용 격자 카드 걸음
  (`GridCardWalk` — 이월 적용 · warpage · battery)도 층 줄을 카드로 넘기지 않습니다(이 전 판은 층 MID 를 EID 로 세어 이월 적용이
  `eid_collision` 으로 거절했다). warpage 는 COMPOSITE 셸의 두께를 층 두께의 합으로 씁니다(§21).
- **map · unfold 의 COMPOSITE 셸은 맨 셸과 같이 거절**합니다(평판 · 굽은 덱은 솔리드만 받는다 — 맨 `*ELEMENT_SHELL` 이 있는 덱도 같은
  「not a supported element type」 · 「non-hexahedral」). 이 전 판은 그 블록을 읽지 않고 rc 0 으로 지나갔습니다(unfold 는 변형 요소를
  산출에서 말없이 뺐습니다). unfold 는 육면체 변형(`_ORTHO` · `_DOF` · 변환 옵션)을 펴서 그 키워드 · 덧카드째 씁니다. 20 절점 2차 솔리드
  (`_H20` 변형 · ELFORM 23 맨 카드)는 펼친 뒤 **모서리 가운데에 중간절점을 다시 둡니다**(2026-12-04 · 사용자 결정 「권고 없던 셋 — 셋 다
  짓는다」 — 같은 번호 · 펼친 두 코너의 가운데 · §9). 모서리에 놓이지 않는 절점이 있는 2차(27 · 64 절점 …)는 예전처럼 「중간절점 목록이
  없다」 로 rc 1 입니다(같은 날 앞 판은 20 절점도 rc 1 · 그 앞은 코너 여덟의 한 줄 카드로 써 rc 0).
- **map 은 2차 솔리드의 중간절점도 옮깁니다**(2026-12-04) — `_H20` 변형도 ELFORM 23 맨 두 카드도. 이 전 판은 코너만 「요소가 쓰는 절점」 으로
  세어 중간절점을 고아로 그대로 두었고(「Orphan nodes passed through unchanged」 — 요소가 찌그러졌다) 맨 카드는 코너 여덟의 한 줄 꼴로 써
  중간절점이 덱에서 빠졌습니다(rc 0). 이제 카드는 절점 전부(표준 두 카드 꼴 — 그 블록의 1차 카드도 같은 꼴)로 씁니다.
- **절점을 옮기는 op 도 중간절점을 옮깁니다**(2026-12-04) — bend · squeeze(단독 · assemble) · indent · warpage(`mode: deform`) · applyfold 가
  대상 파트의 절점을 코너로만 모아 2차 솔리드(`_H20` · ELFORM 23 맨 카드)의 중간절점이 제자리에 남았습니다(요소가 찌그러졌다 · rc 0).
  이제 중간절점도 같은 변형(자리의 함수)으로 옮깁니다 — squeeze 의 swelling 온도 카드도 중간절점에 씁니다. 응력 셈은
  지금처럼 코너로 잰 요소 중심입니다.
- **같은 번호** — 변형 요소가 다른 족(솔리드 1 · COMPOSITE 셸 1)과 번호를 나누면 맨 셸과 같이 리더가 앞 정의를 잃어 쓰기를 거절합니다(DF-14 — assemble 의 길은 2026-12-23 부터).
- **두께 셸 카드는 한 줄**(2026-12-04 · F4) — `*ELEMENT_TSHELL` 의 Card 1 은 언제나 한 줄(EID PID N1-N8 · Vol_I *ELEMENT_TSHELL · long 꼴도
  「the number of input lines … is unchanged」)이라 리더도 줄마다 카드로 읽습니다. 「EID PID」 만 든 줄은 절점이 빈 카드라 요소로 담지 않고
  다음 줄을 절점으로 끌어오지 않습니다(그 줄은 제 카드다 — LS-DYNA 와 정본 카드 걸음이 그렇게 읽는다). 이 전 판은 솔리드처럼 두 줄로 읽어
  `info --strict` 가 「파트 N 이 정의되지 않았습니다」 로 낸 카드를 리더 · op · 3D 뷰어가 요소로 보았습니다(StepForge `forms.k` 꼴 · 말뭉치
  8 덱). 회귀 `test_tshell_card_defects.py` R.
- **ORTHO 방향은 형상과 함께 돕니다**(2026-12-04 · 사용자 결정 「형상과 함께 돌린다」) — map · bend · unfold · warpage(`mode: deform`)가
  형상을 바꾸면 `_ORTHO` 의 A · D(Card 4 · 5 — 재질 축을 정하는 **전역** 벡터, Vol_I Remark 5)를 요소의 국소 회전 R 로 돌립니다. R 은 변형
  전 · 후 **요소 틀**로 잽니다 — LS-DYNA 가 솔리드 재질 축 AOPT = 0 에 쓰는 절점 1 · 2 · 4 의 틀(x = n1→n2 · z = x × (n1→n4) · y = z × x),
  R = T_후 · T_전ᵀ. 틀의 세 절점은 변형 전 요소의 차례로 고르고 같은 번호로 찾습니다(unfold 는 절점 차례를 다시 늘어놓고 map 은 부호를 맞추려
  연결을 뒤집을 수 있다). 그래서 돌린 A 는 변형된 요소 틀에서 변형 전 틀에서와 같은 성분입니다 — 법선만 옮기는 굽힘(전단 꼴 요소)에서도
  n1→n2 모서리를 따라 돕니다(극분해 회전이면 그 절반만 돈다 — 고른 읽기). 고친 줄은 A · D 둘뿐이고 크기는 그대로(LS-DYNA 가 안에서
  정규화한다), 칸은 실수 칸 폭(16 · long 20)의 지수 꼴입니다(원문이 콤마 줄이면 콤마). 이 전 판은 원문 그대로 두어 굽힌 판의 재질 축이
  평판의 전역 방향에 남았습니다. **D 가 영벡터면 A1 은 BETA 각**(AOPT 가 정한 축을 c 축으로 돌리는 각 — 요소 기준)이라 돌리지 않고, 두께 셸
  `_BETA` 의 각도 같은 까닭(요소의 국소 축에서 잰 각 — 요소와 함께 이미 돈다)으로 그대로입니다. 2026-12-04 부터 squeeze(assemble · 단독 —
  축마다 다른 eps 면 기운 모서리가 돈다) · indent · applyfold(군별 강체 회전) · shellmap · `apply_carryover_plan` 의 옮기기(transform) · 모프
  (morph)도 같은 셈으로 돌립니다(δ6a 설계 「권고대로 모두」). dynain 의 좌표로 옮기는 update(단독 · assemble)도 2026-12-26 부터
  같습니다(이 전 판은 좌표만 옮겨 재질 축이 틀어졌습니다 · 종료 코드 0 · 회귀 `test_update_ortho.py`). 형상을 바꾸지 않는 warpage `prestress` 는 돌리지 않습니다. 틀을 세울 수 없는
  요소(세 절점이 한 줄)는 경고 뒤 그대로. 거울에 비춘 요소(map 의 뒤집기 — 무게중심이 1-2-4 평면의 반대쪽에 놓인다)는 R 에 거울까지 담습니다
  (2026-12-22 — 전엔 평면 밖 성분의 부호가 틀렸다). 회귀 `test_ortho_rotation.py`(O · 34 항 — O-6 ~ O-8 이 새 op).
- **한 assemble 에서 이은 단계도 지금 값에서 돕니다**(2026-12-23) — A · D 의 지금 값은 요소마다 하나이고, refine · split · fillet · restack · merge 가
  더한 자식은 부모의 지금 값을 받아 저마다 돕니다(옮기고 · 쪼개고 · 또 옮겨도 두 걸음과 같다). 뒤에 strip 이 와도 남습니다. 이 전 판은 옮긴 뒤 strip 이
  메시 카드(`*NODE` · `*ELEMENT` · `*PART` · `*SECTION` · `*MAT`)를 지우면 돌린 값이 덱 원문으로 돌아갔고, 쪼갠 뒤에 옮기면 자식의 A · D 가 돌지
  않았습니다(둘 다 종료 코드 0). 회귀 `test_ortho_chain.py`.
- 회귀 `test_variant_elements.py`(R · W · F 43 항) · `test_surfmesh.py` Q · `test_writer_width_shells.py` N-4 · T-8 · `test_apply_carryover_plan.py`
  H-1 · H-2 · `test_element_card_layout.py` F · 단위 시험 `tests/test_DeckContract.cpp`. 솔버로 재지 못했습니다(라이선스 만료).

#### (t) 수 칸은 값 전체가 수 — 정수 칸은 정수 전체 (2026-12-12 · 사용자 결정 Q3)

`assemble` 설정의 수 칸(op 항목 · `targets` · `layers` · `materials` · `loads` · `curve` · `boundaries` · `constraints` · `data_bbox` ·
`points` · `material`)과 단독 op 설정(wrap · update · restack · bend · indent · formstrain · convert · refine · elform · disconnect · iga ·
warpage · offset — 그 op 의 키와 공통 `E` · `nu`)의 수 칸은 값 **전체**가 수일 때만 받습니다(util/YamlComment.h `yamlInt` · `yamlReal`).
2026-12-19 부터 그 밖의 설정 리더 모두도 같은 규칙입니다(아래 「넓힌 범위」 · 사용자 결정 U4).

- **정수 칸**(PID · MID · SECID · 개수 · 번호 · 플래그 …) — 정수 전체(앞뒤 빈칸 · 부호 · 숫자만 · int 범위). **실수 칸**(두께 · 시간 · 계수 ·
  좌표 …) — 유한한 실수 전체(지수 꼴 `1.5e-3` 도). 따옴표 스칼라(`"0.5"` · `'4'`)는 푼 값으로, 뒤 `# 주석`은 떼고 읽습니다.
- 앞머리만 수인 값(`5,0` · `1000mm` · `10abc` · 정수 칸의 `1.5`) · 수가 아닌 값 · int 범위 밖의 정수는 `<키> 를 수로 읽지 못했다 — '<값>'(…)`
  와 함께 **종료 코드 1** 이고 아무것도 쓰지 않습니다(assemble 은 `[ERROR] Failed to read config: …`, 단독 op 은 `[ERROR] [<op>] …`).
  목록 칸(`target_pids` · `pids` · `mids` ·
  `direction` · `center` · `curve` · `points`)은 칸마다 같은 규칙입니다.
- loads · boundaries · constraints 의 `part` 는 값 전체가 정수면 PID, 아니면 파트 이름입니다(`1abc` 는 이름 — 못 찾으면 그 op 이 멈춘다). 이름은 주 덱에서 제목에 그 글이 든 첫 파트를
  고릅니다(대소문자 무시). 한 `*PART` 아래 쌓인 파트 · 옵션이 붙은 카드 · `*PART +` 도 봅니다(2026-12-26 — 이 전 판은 한 키워드의 첫 파트만 보아 나머지를 못 찾았습니다 · 종료 코드 1). 회귀 `test_part_card_places.py` L.
- 이 전 판은 `std::stoi` · `std::stod` 가 앞머리 수만 읽어 `czm_normal: 5,0` 을 5 로, `num_layers: 1.5` 를 1 로, `part: 1abc` 를 PID 1 로
  받았고(종료 코드 0), 둘레의 말없는 `catch(...)` 가 못 읽은 값을 기본값으로 떨어뜨렸습니다(`endtime: 1,0` → 1 · `x_min: abc` → 기본 상자 ·
  따옴표를 풀지 않던 자리의 `E: "210000"` 은 버렸다).
- 짓기 전에 잰 것 — 저장소 추적 · /data YAML 353 개(assemble · 단독)의 수 칸 값과 목록 항목(`points` · `curve`) 71 개를 새 규칙으로 견줘 새로 막히는 값 0
  (걸린 것은 수 칸이 아닌 같은 이름 키 — restack · indent · split 의 `direction: z` · load 의 `part: "Block"`(이름)뿐), 실물 assemble 설정 194 개의
  종료 코드 · 산출이 이 전 판과 같습니다.
- 이미 엄격했던 자리는 그대로입니다 — 공용 `target_pid(s)` 값 규칙(`N` · `N-M` · `[N, …]` · `all`) · contact 의 카드 칸 · restack 의
  `drop_height`(J7).
- 회귀 `test_yaml_number_strict.py`(사례 전수 × 변형 하나 — 수를 읽는 자리마다 `1,5` · `1.5` · `[1, 2x]`).
- **넓힌 범위**(2026-12-19 · 사용자 결정 U4 「이번 판은 두고, 다음 물결에서 같은 규칙으로 넓힌다(말뭉치 대조 먼저)」) — 단독 load · boundary ·
  rbe · matdb · database · contact(PID 목록) · optimize · stabilize · ale · relax · implicit · modal · hfdamp · cnrb2solid · cnrb2spring ·
  meshfix · tetremesh · squeeze · generate(box) · generate-var · map(`prestress` 의 `E` · `nu` · `bbox_align_max_drift`) · battery · merge ·
  matswap · cclip · refshell · foldsurface · section · surfview · stackdiagram · stackwrap · linkage-fit · modelmeta · extract-parts(`parts`) ·
  applyfold(묶음 파일)의 수 칸 390 자리(키 · 구역마다 — 회귀 S 와 같은 셈)입니다. 글은 `[<op>] <키> 를 수로 읽지 못했다 — '<값>'(…)` 와 **종료 코드 1** · 산출 없음입니다
  (squeeze · generate-var 는 `[ERROR] Failed to read config: …`). cnrb2spring(`'<키>' 값을 수로 읽을 수 없습니다`)과 applyfold 묶음 파일
  (`<파일>:<줄> <키> 을 수로 읽지 못했다` · `parts 를 읽을 수 없다`)은 제 글 그대로이고 받는 값만 같은 규칙입니다 — cnrb2spring 은 예전부터 값
  전체를 읽었지만 inf · nan · int 범위 밖(`99999999999`)을 받았고 이제는 받지 않습니다. 이미 엄격했던 battery `contact.depth`(정수 0 이상 —
  `contact.depth 는 정수 0 이상이다`)는 제 규칙 그대로이고, stabilize `level` 의 글에는 범위 안내(`정수 0~12 — 0 = 수동`)가 붙습니다.
  - 예전엔 칸마다 `try { std::stoi · std::stod } catch(...) {}` · `atof` · `atoi` 가 앞머리 수만 읽거나(`1,5` → 1 · 정수 칸 `1.5` → 1) 못 읽은 값을
    기본값으로 떨어뜨렸고(종료 코드 0 — `database` 의 `extent` · `relax` · `implicit` · `hfdamp` · `cnrb2solid` · squeeze 설정은 둘레의 말없는
    `catch(...)` 가 통째로 삼켰다), 감싸는 catch 없이 수가 아니면 「Unhandled error: stoi」 로 끝나는 리더(meshfix · tetremesh · modal)도 있었습니다. PID
    목록(contact · optimize · ale `fsi_pids` · merge · matswap · tetremesh `target_pids` · `element_ids`)은 못 읽는 칸을 말없이 버렸습니다(`[1, 2x]` →
    [1]) — 이제 칸마다 정수 전체입니다(블록 목록 `- N` 도). 빈 칸(`[1, , 2]` · 값 없는 대시 줄)도 같은 글로 종료 코드 1 입니다(2026-12-19 · 검토
    결정 Q6 — optimize `pids` · tetremesh `target_pids` · `element_ids` 가 예전엔 빈 칸을 건너뛰었다). YAML 흐름 목록의 끝 쉼표(`[1, 2, ]`)는 칸이
    아닙니다.
  - **빈 값**(`key:` · `~` · `null`)도 수 칸이면 같은 글로 종료 코드 1 입니다(2026-12-13 결정 「사람이 손으로 쓴 YAML 의 `key:`(값 빠뜨림)는
    rc 1 로 알린다」). 예전엔 리더 여럿이 빈 값을 건너뛰어 기본값으로 돌았고(stabilize · relax · implicit · modal · hfdamp · cnrb2solid ·
    cnrb2spring · refshell · foldsurface · section · surfview · stackdiagram · stackwrap · linkage-fit · generate-var), battery 는 수 칸의 빈 값을
    이름 모를 구역 머리로 읽었습니다. 글 칸 · 참거짓 칸의 빈 값은 예전처럼 「안 준 것」 이고 surfmesh `pids` 의 null(덱 전체)은 그대로입니다.
  - 쓰기 전에 정수로 자르던 칸은 정수 칸으로 읽습니다 — relax · squeeze 의 `nrcyck`, battery 의 `solid_elform` · `n_winds`(예전엔 실수로 읽어
    `250.5` 를 250 으로 잘랐다).
  - 점 목록 — generate-var 의 `centerline_points` 항목과 cclip `calibration` 의 `curve`(흐름 꼴 `[[d, f], …]` · 블록 꼴 `- [d, f]`)는 아래 수 목록
    칸 규칙(괄호 목록 꼴 수 둘)입니다. 예전엔 generate-var 가 못 읽은 점을 (0, 0) 으로 · 이름 붙은 칸이면 버렸고, cclip 은 수 글자만 골라
    짝지어 `[[1x, 2]]` 를 (1, 2) 로 · 홀수 개의 끝 수를 말없이 버렸습니다. generate-var `centerline_points` 는 **목록만** 받습니다(2026-12-19 ·
    검토 결정 D7) — 이름 붙은 칸(`start: [0, 0]`)은 `Failed to read config: centerline_points 는 목록만 받는다 — 이름 붙은 칸 '<이름>'(점마다 대시
    줄 `- [x, y]` 로 차례대로 적으십시오)` 와 종료 코드 1 입니다(이 전 판은 받되 점 차례를 이름의 사전 차례로 정해 `p10` 이 `p2` 앞이었다).
  - extract-parts `parts` — 칸마다 정수 전체(`[1, null]` · `[1, x]` · 블록 `- x` · 값 없는 대시 줄은 거절), 값도 항목도 없는 `parts:` 와 괄호 목록
    꼴이 아닌 값(`parts: 3` · `parts: null`)도 거절합니다(`[ERROR] [extract-parts] parts 를 수(목록으)로 읽지 못했다` · 설정 거절로 보고
    `refusals` 에도). 예전엔 못 읽는 칸 · 괄호 없는 값을 말없이 버려 `part_titles` 와 함께 주면 그 PID 가 빠진 덱이 종료 코드 0 으로 나갔습니다
    (플랫폼은 null 칸을 빼고 넘긴다 · 12-14).
  - 이 규칙이 아닌 것 — 명령줄 인자(`prestress` 의 E · nu 인자 …)와 설정이 아닌 데이터(번들
    `*PARAMETER` · refshell 곡선 CSV · 계획 · 조각 지도 JSON — JSON 은 제 엄격 리더) · 참 · 거짓 칸(제 규칙).
  - 짓기 전에 잰 것 — 저장소 추적 · /data YAML 7,160 개 가운데 남은 리더 op 의 설정으로 짝지은 260 개(contact 69 · implicit 57 · relax 53 ·
    battery 19 · ale 17 · stabilize 17 · matswap 14 · database 12 · squeeze 11 …)의 수 칸 값 1,689 개를 새 규칙으로 견줘 새로 막히는 값 0 ·
    빈 값 0, 그 설정을 옛 판 · 새 판으로 돌린 326 실행(op 후보가 둘인 설정은 둘 다)의 종료 코드 · 산출 · 오류 줄이 같습니다.
  - 명령줄의 파트 번호(`map --target-pid(s)` · `extract-surface --pid` · `--output-pid` · `matswap` 의 파트 인자)는 정수 전체여야 합니다(2026-12-23). `x` · `1x` ·
    `1-3` · 빈 값은 종료 코드 1 이고, `map` 은 값이 없는 `--target-pids` 와 `--target-pids=1` 꼴에서도 멈춥니다. 예전엔 `map` 이 못 읽는 칸을 버려 모든 파트를 매핑했고
    (종료 코드 0), `extract-surface --pid 1x` 는 파트 1 로 읽었습니다.
  - 회귀 `test_yaml_number_strict_ops.py`(사례 전수 × 변형 하나 S · 빈 값 N · extract-parts E · 받는 꼴 T · 범위 V).
- **수 목록 칸**(2026-12-13 · 사용자 결정 Q5) — load · boundary · rbe 의 `direction`(수 셋) · load `curve` 항목 · wrap `center` · indent `points`
  항목(수 둘)은 괄호 목록 꼴 `[a, b(, c)]` 에 수가 정해진 만큼 있어야 합니다(`direction` · `center` 는 여러 줄 「- 값」 꼴도 — (p)). 괄호가 아니거나(`z` · `5` · `0.0 1.0` · `8, 6` · `(8, 6)`) 빈 목록 `[]` ·
  빈 칸(`[0, , 1]`) · 원소 수가 틀리면(`[0, 1]` · `[2, 9, 1]`) `<키> 를 수 목록으로 읽지 못했다 — '<값>'(괄호 목록 꼴로 수 N 개 — …)` 와 함께
  **종료 코드 1** · 산출 없음입니다(assemble · 단독 모두 — 단독 load · boundary · rbe 리더도). 원소가 수가 아니면(`[0, 0, 1x]`) 위의
  `<키> 를 수로 읽지 못했다` 입니다. 따옴표 원소와 YAML 흐름 목록의 끝 쉼표(`[0, 0, 1,]`)는 받습니다. 값이 YAML null(빈 값 `key:` · `~` ·
  `null` · 값 없는 대시 줄)이어도 같은 글로 종료 코드 1 입니다 — 수 칸(위)과 한 규칙(2026-12-13 사용자 결정 「플랫폼(argbuild)이 값이 None 인
  인자를 YAML 에 쓰지 않는다(주지 않은 것과 같게). C++ 의 엄격 읽기는 그대로 두어, 사람이 손으로 쓴 YAML 의 `key:`(값 빠뜨림)는 rc 1 로
  알린다.」). 주지 않으려면 키를 빼십시오(wrap `center` 를 빼면 자동 중심). 이 전 판은 그 꼴이 아니면 **말없이
  버렸습니다** — boundary 의 `direction: z` 는 방향 영벡터로 면을 골랐고(종료 코드 0), 곡선 점 · `center`(자동 중심으로) · `points` 항목이
  빠졌으며, `[0, 1]` 은 남은 칸을 0 으로, assemble `points` 는 괄호 없는 `8, 6` 도 받았습니다. 저장소 · /data 설정 353 개의 이 칸 값(direction 13 ·
  curve 항목 17 · points 항목 54 · center 0)은 모두 맞는 꼴이라 새로 막히는 실물은 0 입니다. 회귀 `test_numeric_list_values.py`.

#### (h) 새 번호는 인클루드 닫힘까지 본 최대값 위로 (2026-10-16)

`assemble` 과, 덱을 같은 길(`ModelAssembler`)로 읽는 단독 op(`load`·`boundary`·`rbe`·`matswap`(YAML)·`matdb`·
`disconnect`·`restack` 등)은 새 노드·요소·파트·섹션·재질·세트·곡선·접촉·HGID·CNRB·ICID 번호를
**주 덱과 `*INCLUDE` 닫힘 전체**의 최대값 위로 냅니다. 인클루드 파일마다 주 덱과 **같은 규칙**으로 셉니다 —
덱을 인클루드로 쪼개도 쪼개지 않은 덱과 같은 번호가 나옵니다. 예전에는 주 덱만 세어 인클루드에 이미 있는
번호를 다시 낼 수 있었습니다(실사용 인클루드 덱 88장 중 83장에서 주 덱만 센 노드·요소 최대값이
닫힘의 최대값보다 작았습니다).

- 번호 칸을 `&변수` 나 `<식>` 으로 적은 카드도 `*PARAMETER` 의 값으로 셉니다(2026-12-28 — 노드 · 요소 · 파트 · 섹션 · 재질 · 모래시계 · 세트 · 곡선 · 접촉 · CNRB, 주 덱과 인클루드 둘 다).
  식의 값이 정수인 실수여도(`<1.*n>`) 그 번호입니다.
  이 전 판은 숫자로 적은 번호만 세어, `&pid` 가 9 인 파트가 있는 덱에 새 파트 9 를 다시 냈습니다(종료 코드 0). 설정이나 인자로 준 새 번호가 그런 번호와 겹치면 숫자로 적은 번호와 겹칠 때처럼
  종료 코드 1 입니다. 회귀 `test_assembler_include_ids.py`.
- 섹션 번호(SECID)는 `*SECTION_*` 블록을 **카드 묶음**으로 갈라 셉니다(2026-11-08 · StepForge 리더 591d5b5 와 같은 규칙) —
  `*SECTION_SOLID` · `_SHELL` · `_TSHELL` 은 묶음 한 벌의 줄 수를 Card 1 이 정하므로(제목 줄 · SHELL 의 Card 2 · ICOMP 1 의 각도 카드)
  한 키워드 아래 쌓인 묶음의 SECID 까지 정확히 읽고(예: `examples/wrap/cylinder_2layer.k` 의 `*SECTION_SOLID` 밑 SECID 1 · 2 — 예전엔
  첫 카드만 세어 새 섹션이 2 를 다시 낼 수 있었다), 줄 수를 모르는 꼴(보 · 이산 · SPH · EFG · SPG · PERI · IGA …)과 못 가른 자리부터는
  행마다 첫 칸 숫자를 넉넉히 셉니다. 제목(`2024` · `12 mm plate`) · 정수로 쓴 두께(`12`) · 각도(`90`)는 SECID 가 아닙니다(11-07 밤 판은
  모든 행을 세어 그 숫자가 새 SECID 를 부풀렸습니다). 옛 첫 카드 셈(`2.0` 으로 쓴 SECID 를 2 로 읽는다)보다 내려가지 않습니다.
  번호 칸은 정수 칸이 받는 꼴 그대로 읽습니다 — 부호(`+6`) · 앞의 0(`0000000006`) · 칸 폭을 다 채운 수(10 칸의 10 자리 · long 20 칸) ·
  묶음의 SECID 칸이면 실수 꼴 정수(`6.0` · `6.000e+00` — 리더가 6 으로 읽는다)도(2026-11-08 · 적대적 검토 S8 — 예전엔 숫자만 9 자리까지
  읽어 쌓인 묶음의 그 SECID 를 놓쳤고 offset 이 같은 6 을 다시 냈다). 행마다 넉넉히 세는 자리는 실수 꼴을 세지 않습니다(두께 `2.0` 과 가를
  수 없다). 줄 수를 모르는 꼴이라도 `_TITLE` 블록의 묶음 첫 줄은 제목이라 세지 않습니다(예전엔 `*SECTION_SEATBELT_TITLE` 의 제목 `2024` 가
  가장 큰 SECID 가 되어 새 섹션이 2025 로 뛰었다 · 11-08 S10) — 그 뒤에 쌓인 묶음의 제목은 자리를 몰라 넉넉히 셉니다. 재질도 같습니다.
  주석은 **1열의 `$`** 뿐입니다(Vol_I 17862 · 리더와 같다) — 들여쓴 `$` 로 시작하는 줄(제목 「  $5 tube」)은 데이터입니다. 예전엔 그 줄을 주석으로
  건너 묶음이 한 줄 밀렸고, 둘째 카드의 두께 `1.0` 을 SECID 로 읽거나 Card 1 을 제목으로 삼켜 SECID 를 놓쳐 새 섹션이 같은 번호를 냈습니다
  (재질도 같다 · 2026-11-08).
  「그 SECID 가 있나 · 어떤 섹션인가」 는 첫 카드 표 그대로입니다. 새 SECID 를 내는 op —
  `restack` · `disconnect` · `offset`(다재료 · dual 포함) · `merge` · `cnrb2solid` · IGA — 와 바닥(`id_floor` · `cad_solid_merge_to_deck`)이
  이 셈을 쓰고, `apply_carryover_plan` 은 새 섹션의 차례 · 겹침에 씁니다(조각 이동량 바닥은 절점 · 요소 최대값만 본다 — 11-08 정정).
- 재질 번호(MID)는 **구조 재질만** 셉니다 — 열 재질(`*MAT_THERMAL_*` · 번호 이름 `*MAT_T01`~`*MAT_T18` — TMID)과 `*MAT_ADD_*`(덧붙임 —
  첫 칸이 MID 또는 PID)는 빼고(§11), **한 키워드 아래 쌓인 재질(Card Sets)도** 셉니다(2026-11-08 · 공용 훑기 `parser/MaterialIds.h`).
  묶음 한 벌의 줄 수를 Vol II 가 정하는 꼴 — `*MAT_ELASTIC`(001 · Card 1.1 은 E < 0 일 때 · `_FLUID` 면 Card 2) · `*MAT_PLASTIC_KINEMATIC`(003)
  2 · `*MAT_VISCOELASTIC`(006) 1 · `*MAT_NULL`(009) 1 · `*MAT_RIGID`(020) 3(빈 Card 2 · 3 도 카드) · `*MAT_PIECEWISE_LINEAR_PLASTICITY`(024 ·
  옵션 없는 꼴) 4 · `*MAT_MOONEY-RIVLIN_RUBBER`(027 · 2026-12-26) 2(빈 Card 2 도 카드) — 은 묶음마다 MID 를 정확히 읽고(쉼표로 적은 줄도 · 2026-12-26), 그 밖의 꼴은 행마다 첫 칸 숫자를
  넉넉히 셉니다(새 번호 · 겹침 검사만 — 「그 재질이 있나」 는 묶음의 Card 1). 예전엔 블록마다 첫 카드만 세어 쌓인 둘째 MID 를 새 재질이 다시 냈고, op 마다 따로 센 훑기는 TMID 로 커서를
  올렸습니다(TMID 50 → 새 MID 51). 같은 셈을 쓰는 자리 — 공용 커서(assemble 계열 · `id_floor` 의 `pid_start` · `cad_solid_merge_to_deck`) ·
  `matswap`(단독 · assemble) · `cclip` · `ale` · `cnrb2solid` · `cnrb2spring`(고정 번호대 겹침 — TMID 로 거짓 겹침을 내던 것을 고쳤고 쌓인
  MID 와의 진짜 겹침을 잡는다) · `matdb` 의 `match_part`. assemble 의 `matswap` · `matdb` 는 같은 실행의 앞 op 이 낸 번호도 피합니다
  (예전엔 offset 뒤의 matswap 이 MID 2 · SECID 2 를 또 냈다). MID 칸은 SECID 와 같은 꼴로 읽습니다(부호 · 앞의 0 · 10 자리 · 묶음의
  Card 1 이면 실수 꼴 정수 `3.0` 도 MID 3 — 11-08 S8). 회귀 `tools/regress/test_material_id_family.py`.
- 세트 번호를 제 훑기로 내는 `load` · `boundary` · `rbe` · `contact`(assemble 안)도 낸 번호만큼 공용 세트 커서를 올립니다(2026-11-08) —
  예전엔 올리지 않아, 커서로 세트를 내는 뒤 처리(`offset` 의 tied 셸 층 등)가 `load` 의 `*SET_SEGMENT 1` 을 다시 냈습니다.
- assemble 의 `battery` 는 새 번호를 내는 것이 아니라 지은 덱을 **끌어오는** 것이라 규칙이 다릅니다 — 덱의 번호가 기존 모델과 실제로
  겹치는 족만 옮깁니다(겹치면 최대값 위로, 그게 칸 상한을 넘으면 빈자리로 · 겹치지 않으면 그대로 — [§43.1](#431-battery--배터리-셀-생성) ·
  2026-11-08).
- 인클루드를 다 읽었으면 조용합니다. 못 읽은 이름이나 따라가지 않은 `*INCLUDE_*`(`_TRANSFORM` 등)가 있으면
  **한 번** 경고하고 종료 코드는 그대로 0 입니다.
  ```
  [WARN] *INCLUDE 1곳을 읽지 않았습니다 — 그 안의 번호(노드·요소·파트·섹션·재질·세트·곡선·접촉)와 겹쳐 낼 수 있습니다
    못 본 인클루드: deck.k:3 의 *INCLUDE 'gone.k' — 없다
  ```
- 인클루드의 `*KEYWORD` 폭이 주 덱과 다르면 **노드·요소 번호를 단정하지 못한다**고 말합니다. LS-DYNA 가 그 파일을 어느 폭으로
  읽는지 매뉴얼이 정하지 않은 자리라 추측하지 않습니다.
- `*INCLUDE +` · `*INCLUDE -`(붙여 쓴 `*INCLUDE+` · `*INCLUDE-` 도 같습니다)로 끌어온 파일은 카드를 모두 LONG(20 칸) · 표준(8 칸)으로
  읽습니다(Vol_I — 2026-12-23). 그 파일이 다시 끌어온 파일도 그 폭이고, 키워드에 제 접미사(`+` · `-` · `%`)가 있으면 그것이 이깁니다.
  예전엔 띄어 쓴 꼴을 주 덱 폭으로 읽어 `cleanup-nodes` 가 인클루드의 요소가 쓰는 절점을 지웠고(rc 0) `info --strict` 가 거꾸로 답했으며,
  붙여 쓴 꼴은 따라가지 않았습니다. 여러 폭을 한 파일로 펼쳐 쓰는 `flatten_includes` · `extract-parts` 는 그대로 거절합니다.
  회귀 `test_signed_include.py`.
- 새 번호를 내는 op 은 인클루드의 재질 · 섹션 · 모래시계 · 세트 번호를 한 규칙으로 읽습니다(2026-12-26) — 인클루드에 제 `*KEYWORD` 가 없으면 주 덱의 폭, 있으면
  그 폭입니다. 이 전 판은 `matswap`(위치 인자 꼴) · `matdb` · `ale` · `extract-surface` 가 `*KEYWORD` 가 없는 인클루드를 늘 10 칸으로 읽어, `LONG=Y` 주 덱의 인클루드에
  든 번호를 못 보고 새 카드에 같은 번호를 다시 냈습니다(종료 코드 0 · 솔버는 같은 번호 둘에 멈춥니다). `info --strict` 도 주 덱과 폭이 다른 인클루드에 정의된 섹션 · 재질을
  「정의되지 않았다」 며 막았습니다. 회귀 `test_include_width_inherit.py`.
- 덱을 읽어 보여 주는 op 도 인클루드마다 제 폭으로 읽습니다(2026-12-26) — `modelmeta` · `decktables` · `surfmesh` · `surfview` · `stackdiagram`. 이 전 판은 인클루드의 카드를 주 덱의
  폭으로 읽어, 표준 덱이 `LONG=Y` 인클루드를 끌어오면 그 파트의 제목과 재질이 비고 접촉의 정지 마찰이 0 으로 나왔습니다(종료 코드 0). 회귀 `test_modelmeta_includes.py`.
- 자기 덱을 직접 읽는 단독 op 도 같은 규칙입니다(2026-10-16) — `hfdamp`·`cnrb2solid`·`ale`·`matswap`(위치 인자판)·
  `tetremesh`·`meshfix`·`cclip`·`contact` 는 닫힘까지 세어 그 위로 내고, `cnrb2spring`(고정 번호대 + 충돌 검사)은
  인클루드의 번호도 충돌 검사에 넣습니다. 경고 문구는 위와 같습니다.
- **스칼라 절점**(`*NODE_SCALAR` · `_VALUE` — 보 `_WARPAGE` 의 SN 이 가리킨다)도 절점 번호를 차지합니다 — 그 번호는 `*NODE` 와
  겹치면 안 됩니다(Vol_I 214757). 리더는 `*NODE` 만 담으므로 새 절점 번호는 주 덱과 인클루드의 스칼라 절점 번호 위로도 냅니다
  (assemble 계열 · `id_floor` · `tetremesh` · `meshfix` · `cclip` — `cnrb2solid` 는 원래 그 위였다), `cnrb2spring` 은 스칼라 절점 번호도
  충돌 검사에 넣습니다. 셋째 묶음 전엔 「`*NODE` 최대 + 1」 이 스칼라 절점 번호와 같을 수 있었습니다(회귀
  `test_scalar_node_ids.py`). 정의 판정(`info --strict` 의 미정의 절점)은 `*NODE` 계열 블록의 첫 칸을 다 세어 원래 스칼라 절점을
  압니다.
- `extract-surface` 는 원 덱에 들이지 않는 **별도 덱**(추출한 면)을 내므로 이 규칙의 대상이 아닙니다 — 노드는
  원래 번호 그대로, 셸은 1 부터입니다. 그 덱을 원 덱에 `*INCLUDE` 로 들이면 노드 정의가 겹칩니다.

#### (j) 쓸 파일이 읽는 파일과 같으면 거절 (2026-11-07)

덱 · 보고를 쓰는 모든 op 은 파일을 **하나라도 열기 전에** 이번 실행이 쓸 파일 전부(`output` · `report` 와 곁 파일 —
`.dynain` · IGA 인클루드 · 대응표 · 진단 파일 · 임시 파일)를 읽는 파일과 견줍니다. 읽는 파일은 **설정 YAML** · **모델** ·
**모델의 `*INCLUDE` 닫힘**([§3.1(h)](#31-yaml-공통-규칙-모든-op) 과 같은 규칙 — 주 덱 폴더 · `*INCLUDE_PATH`) · **따라가지 않는
변형 인클루드(`*INCLUDE_TRANSFORM` · `_AUTO_OFFSET` · `_BINARY` …)가 가리키는 파일**과 깊이 상한을 넘은 이름의 파일(산출 덱이 그
카드를 그대로 실어 덮으면 산출이 가리키는 파일이 사라진다 — 셋째 묶음 전엔 `database` · `convert` 가 rc 0 으로 덮었다) · **다른 입력**
(`dynain` · `bundle` · `dat_file` · `detail_flat` · `database` · `entities` · `fragment` · `groups` · 기준 · 변형 메시 …)입니다.
같은 파일이면 — 철자가 달라도(`./a.k` · 절대 경로 · `../폴더/a.k`), 심볼릭 링크 · 하드 링크여도 — **아무 파일도 쓰지 않고
종료 코드 1** 이고 두 경로를 다 적습니다.

```
[ERROR] [relax] 쓸 파일 「box.k」 이 읽는 파일 「box.k」(model) 과 같은 파일이다 — 입력을 덮어쓰지 않는다(아무 파일도 쓰지 않았다)
```

- **왜** — 예전에는 흘려 읽는 셋(`extract-parts` · `cleanup-nodes` · `strip`)만 견줬습니다. `update` 의 `output` 이 모델의
  인클루드면 종료 코드 0 으로 그 인클루드가 주 덱으로 바뀌어 자기 자신을 끌어오고 `*NODE` 가 사라졌고, `meshfix` 는
  `output == model` 이면 쓰기 뒤 재검사가 실패할 때 산출을 지우며 **모델을 지웠고**, `prestress ref def.key def.key` 는 변형
  메시를 다시 읽기 전에 dynain 으로 덮었고, `rebind_entities_after_remesh` 는 `entities` 와 **문자열로만** 견줬습니다.
- **in-place 는 `assemble` 만** — `output == base_model` 은 [§39 공통 특성](#39-assemble--통합-어셈블리)에 적힌 쓰임이라 덱
  산출만은 그 자리에 씁니다(다 읽은 뒤 씁니다). 인클루드 · 설정 · 처리의 입력 · `.dynain`/IGA 곁 파일은 `assemble` 도 막습니다.
  단독 op 은 `output == model` 도 거절합니다 — 고친 덱을 다른 이름으로 받으세요.
- **`map` 의 prestress 고리** — 메시 사본이 map 산출 그 자리인 것(`output: foo.k` + `prestress.output: foo.dynain`)은
  [§6](#6-prestress--초기-응력변형률-계산)의 쓰임이라 막지 않습니다. dynain · CSV 가 map 산출을 덮는 것과 사본이 `bent` ·
  `flat` 을 덮는 것은 막습니다 — 재료가 없어 CSV 가 `prestress.output` 자리에 갈 때도 map 이 쓰기 전에 봅니다.
- **거절하지 않는 것** — 다른 폴더의 같은 이름(모델이 끌어오는 인클루드 이름이 아니면 — 아래), 입력과 상관없는 기존 파일(예전처럼
  덮어씁니다), 이름이 고유한 임시 파일(`flatten_includes` 의 `.<이름>.kr_tmp_flat_….k` 등).
- 설정 파일은 명령줄의 `.yaml`·`.yml` 과 op 이 읽는 설정 경로입니다. 산출을 명령줄의 `.yaml` 로 받는 op 은 없습니다.
- 단독 `battery` 의 덱(batch 면 조합의 덱 전부 — 하나라도 걸리면 어느 덱도 쓰지 않습니다)과 `foldsurface` 의
  `<output>_curve.csv` 도 견줍니다(2026-11-08 — 그 전엔 견주지 않아, 그 자리가 설정을 가리키는 심볼릭 링크면 설정을 덮고
  종료 코드 0 이었습니다).
- **산출이 인클루드 이름을 가린다(2026-11-22 · 미룬 결함 3차 4판 L-06)** — LS-DYNA 는 `*INCLUDE` 이름을 덱 폴더에서 먼저 찾고 경로가 없는 이름만
  `*INCLUDE_PATH` 폴더에서 찾습니다. 모델이 끌어오는 인클루드 이름(상대 이름)이 쓸 파일의 폴더에서 그 쓸 파일 자신을 가리키고, 그 이름이 원래
  다른 파일을 가리켰거나 찾지 못한 이름이면 거절합니다(산출 덱이 같은 카드를 실어 자기 자신을 끌어온다 — 예전엔 rc 0). 주 덱이 `*INCLUDE_PATH`
  폴더에서 찾던 `part.k` 를 `output: part.k`(주 덱 폴더) · `output: ../other/part.k` 로 주면 걸립니다. 그 이름이 찾은 파일 그 자체를 덮는 것은
  위의 「읽는 파일과 같다」 판정이고, `.dynain` 은 `*INCLUDE` 를 싣지 않아 보지 않습니다(map + prestress 고리). `flatten_includes: true` 로 펼친
  산출은 `*INCLUDE` 를 싣지 않아 걸리지 않습니다. 회귀 `tools/regress/test_output_include_shadow.py`.
- 회귀 `tools/regress/test_output_guard_ops.py` — op 마다 모델 · 인클루드 · 설정 · 다른 입력 · 하드/심볼릭 링크 · `../` 철자는
  거절, 대조 · 다른 폴더의 같은 이름 · 상관없는 기존 파일은 그대로 도는지 봅니다.

#### (k) 덧붙이는 카드는 주 덱의 첫 `*END` 앞에 한 벌 (2026-11-07)

LS-DYNA 는 주 덱의 **첫** `*END` 에서 읽기를 멈춥니다(그 뒤 줄은 해석에 들지 않습니다). 덱을 고쳐 쓰는 op 이 덧붙이는 카드
(접촉 · SPC · 구속 · `*DATABASE_*` · 감쇠 · CNRB 를 바꾼 솔리드 · 배터리 `*INCLUDE` · `squeeze` 의 dynain `*INCLUDE` · 열팽창 · DR 카드 ·
`map` prestress 의 `*INCLUDE` …)는 그 앞에 **한 번** 넣고, `*END` 가 없으면 덱 끝에 붙입니다. 메시를 다시 쓰는 op(`map` · `shellmap` ·
`squeeze`)은 원본의 첫 `*END` 에서 끝내고 그 뒤 원본 줄은 **그대로** 둡니다. 그 쓰기의 `*KEYWORD` 찾기 · 칸 폭도
첫 `*END` 앞만 봅니다(2026-11-08 여섯째 검토 — 첫 `*END` 뒤의 읽히지 않는 셸 블록에 산 솔리드와 같은 번호가 있으면 그 솔리드를 쓰지
않았고(map rc 0) · 첫 `*END` 뒤의 `*KEYWORD I10=Y` 가 앞 덱의 칸 폭을 바꿨습니다 · 회귀 `test_kfilewriter_blocks.py` A 절). 셸 번호를
원본 줄에서 미리 훑던 걸음은 2026-11-21 에 없앴습니다 — 솔리드 블록에서 뺄 요소는 리더가 메시에 담은 사실로 가립니다((n)).

★키워드 줄은 **1열이 `*`** 이고 그다음이 글자인 줄뿐입니다(「키워드 앞 `*` 는 1열」 · Vol_I 17940 · 리더 `KFileReader` 와 같은 규칙).
들여쓴 `  *END` · `  *INCLUDE` · `  *NODE`(`*COMMENT` 글 속 등)는 끝도 인클루드도 블록도 아니라 앞 블록의 데이터입니다. 덱을 걷는
공용 걸음이 다 이 술어 하나(`deckscan::isKeywordLine`)를 씁니다(2026-11-08).

| 걸음 | 쓰는 op |
|---|---|
| 첫 `*END` 앞 덧붙임(`deckscan::firstEndLine` · `kw_insertBeforeEnd`) | contact · boundary · rbe · battery · database · hfdamp · cnrb2solid · squeeze · map prestress · relax · stabilize · implicit · modal · ale · optimize · cclip · 단독 matswap · cnrb2spring · meshfix · assemble 의 쓰기 · matswap · matdb · load |
| 「`*END` 에서 멈춤」 · 인클루드 따라가기 | 인클루드 닫힘(`include_closure` — 거의 모든 op) · cleanup-nodes · extract-parts 훑기 · 이월 조각 · 새 섹션 파일 읽기 · 「읽지 않은 `*INCLUDE`」 경고(`include_scan`) |
| 블록 가르기 | 메시 쓰기(KFileWriter — map · shellmap · squeeze) · assemble 의 쓰기 · 죽은 참조 걸음(restack · merge · cnrb2spring) · cnrb2spring 읽기 · 보 족 걸음 |

- **왜** — 셋째 묶음 전엔 `*END` 마다 넣는 op(assemble 의 contact · boundary · rbe · 단독 database · cnrb2solid)이 `*END` 가 둘인
  덱에 같은 카드를 두 벌 냈고, 마지막 `*END` 앞에 넣는 op(battery · hfdamp · 단독 contact)은 LS-DYNA 가 읽지 않는 자리에 넣었으며,
  `*END` 가 없으면 넣지 않는 op(contact · boundary · rbe · cnrb2solid)은 카드를 조용히 뺐습니다. 메시 쓰기는 원본의 `*END` 를 모두 지우고
  끝에 하나만 써, 첫 `*END` 뒤에 있던(읽히지 않던) 카드가 산출에서 살아났습니다. 단독 `squeeze` 의 덧붙임(dynain `*INCLUDE` ·
  `*MAT_ADD_THERMAL_EXPANSION` · `*INITIAL_TEMPERATURE_NODE` · `*CONTROL_*` · `*DATABASE_BINARY_D3DRLF`)과 `map` prestress 훅의
  `*INCLUDE` 는 `*END` 마다 넣어, 메시 쓰기가 첫 `*END` 뒤를 남기게 된 뒤로 `*END` 가 둘인 덱에 두 벌이 나갔습니다(2026-11-08 재검토).
  첫 `*END` 찾기와 메시 쓰기는 들여쓴 `  *END` 도 끝으로 보아 `*COMMENT` 글 속의 그 줄 앞에 카드를 넣었고(그 줄이 넣은 블록의 데이터가
  됐다) 메시 쓰기는 거기서 `*END` 를 쓰고 원본 `*END` 를 또 베꼈습니다(같은 재검토). 그 밖의 덧붙임(`kw_insertBeforeEnd` 를 쓰는
  relax · stabilize · implicit · modal · ale · optimize · cclip · 단독 matswap · cnrb2spring · meshfix · assemble 의 쓰기 · matswap · matdb)도
  그랬고, 인클루드 닫힘 · cleanup-nodes · extract-parts 훑기 · 이월 조각은 글 속의 「  *END」 에서 덱을 끝냈으며 「  *INCLUDE」 를 따라가
  없는 파일로 거절했습니다(cnrb2spring 은 그것을 「읽지 않은 인클루드」 로 세어 rc 1 — 같은 날 둘째 손질).
- `assemble` 의 쓰기는 2026-12-23 까지 `*END` 가 없는 덱에 덧붙이지 못했습니다. 넣는 자리가 `*END` 줄을 만나는 갈래에만 있어, 새 파트 · 섹션 ·
  재질 · 셸 · 세트 · dynain `*INCLUDE` 가 종료 코드 0 으로 빠졌습니다(disconnect · offset · restack · merge · squeeze · bend · warpage · wrap · iga ·
  control). 이제 줄이 끝나면 같은 갈래를 한 번 더 타 맨 끝에 넣습니다. `0.25*END` 처럼 앞 줄에 붙은 `*END` 도 카드가 아니라서 같습니다. `*END` 줄은
  지어내지 않습니다.
- 회귀 `tools/regress/test_end_insert_once.py` — op 마다 `*END` 하나 · 둘 · 없음의 덱으로 카드 수와 자리를 봅니다.
  `tools/regress/test_no_end_deck.py` — `*END` 를 뺀 덱의 산출이 `*END` 줄 말고는 같은지 봅니다.
  `tools/regress/test_column1_keywords.py` — 위 표의 걸음마다 대표 op(20 가지)를 맨 앞에 들여쓴 키워드 줄만 든 `*COMMENT` 를 끼운 덱으로 돌려, 산출에서 그
  블록을 빼면 그대로 덱의 산출과 바이트까지 같은지 봅니다(보통 덱은 고치기 전 바이너리와 바이트까지 같다 — 쓴 시각 머리줄만 다르다).

#### (l) 덱 쓰기가 실패하면 rc 1 (2026-11-08)

덱 · dynain · IGA 파일을 쓰다 실패하면(디스크 참 ENOSPC · 할당량 EDQUOT · 파일 크기 상한 EFBIG · EIO) `[ERROR]` 가 그 파일과 까닭을
말하고 **종료 코드 1** 입니다. 공용 쓰기 계층(`DeckWriter` — 짧은 쓰기 · 스트림 상태 · 닫기)과 `writeOutput`(assemble · 단독 op 의 덱 ·
dynain · IGA) · `DynainWriter` · 메시 쓰기(`KFileWriter`) · 펼친 덱(`flatten_includes`)이 결과를 보고, 부르는 op 이 그 결과를 보지
않아도 `main` 이 rc 0 을 rc 1 로 바꿉니다. op 이 알고 **견디는** 쓰기는 예외입니다 — `map` 은 앞처리 평판 임시 파일
(`<output>.kr_tmp_preproc_flat.k`)을 못 쓰면 [WARN] 을 내고 고리 prestress 가 원래 평판을 기준으로 쓰며 산출은 멀쩡하니 rc 를 바꾸지
않습니다(마지막 검토 — 그 실패도 rc 1 · 「그 파일은 잘렸을 수 있다」 로 바꿨다 · 회귀 `test_staged_write.py` W-6). `extract-parts` · `apply_carryover_plan` 은 바꿔 넣지 않고(앞 파일 그대로 · 임시 파일만
지운다) 보고에 그 오류를 적습니다 — 바꿔 넣을 때 그 파일에 제자리로 옮겨 쓰는 길(읽기 전용 폴더 · 이름 바꾸기를 막은 폴더 권한)에서
멈췄으면 그 파일은 잘렸고 그렇다고 말합니다(보고 `output_damaged` · §48.1 · 회귀 P). 바로 쓰는 op(그 밖의 op)의 그 파일은 **잘렸을 수 있습니다** — 지우지 않으니 쓰지 말고 다시
돌리세요. 예전엔 결과를 보지 않아 잘린 덱(`*NODE` 가운데서 끊긴 덱 · 마지막 섹션을 잃은 덱)을 rc 0 · ok 보고로 냈습니다(여섯째 검토
S2 · 회귀 `tools/regress/test_staged_write.py` W).

**덱 · 보고가 아닌 쓰기도(2026-11-22 · 미룬 결함 3차 4판 L-18).** strain CSV · modelmeta · section · id_floor JSON · surfview · section ·
stackdiagram SVG · cclip 보고와 압축 덱 · generate 의 덱 · cleanup-nodes 보고 · 이월 조각 대응표 · foldsurface CSV · linkage-fit YAML · meshfix
의 STL · geo 도 같은 계층(`deck_write::finish` — 비우기 · 닫기까지 보고 공용 기록에 적는다)으로 닫는다. 실패하면 「… 쓰기가 멈췄다: <경로>
(<까닭>)」 이고 rc 1 이다(op 이 rc 0 을 돌려도 `main` 이 「파일을 쓰다 멈췄다 …」 를 찍고 rc 1). 예전엔 카탈로그 사례의 산출 자리를
/dev/full(디스크 참)로 바꾸면 75 자리 가운데 12 자리가 rc 0 으로 빈 파일을 냈다(회귀 `tools/regress/test_write_errors.py`). 읽어 대조하려고 쓰는
임시 파일(인클루드를 펼친 덱 · 조각 블록 · meshfix polish 패치)은 실패를 견디고 그 길로 물러선다 — 펼친 덱은 주 덱만 읽었다고 말하고, 조각은
넣지 않고 rc 1, 패치는 gmsh 실패처럼 건너뛴다.

**산출 자리가 장치 · 폴더일 때(2026-11-22 · 미룬 결함 3차 4판 L-19).** 쓴 뒤 되읽는 자리 — squeeze 의 산출 덱(되읽어 고쳐 쓴다) · stackwrap 의
`<output>_neutral.k`(매핑의 입력으로 되읽는다) — 가 보통 파일이 아니면(링크를 따라간 끝이 문자 · 블록 장치 · FIFO · 폴더) 아무것도 쓰지 않고 rc
1 이다. 예전엔 그 자리가 `/dev/zero` 면 끝없이 읽어 시간 한도에 걸렸다(한도가 없으면 메모리를 끝까지 쓴다). 되읽지 않는 산출은 장치여도 된다 —
`/dev/null` 마른 실행(위 · staged_write)은 그대로다. cclip 은 보고(`report: true`)를 못 열면 rc 1 이다(예전엔 조용히 건너뛰어 rc 0 — 보고 자리가
폴더일 때). 카탈로그 사례의 산출 자리 75 곳을 폴더로 바꾸면 모두 rc 1 이다(회귀 `tools/regress/test_output_slot_kinds.py`).

#### (m) 쓰다 지우는 임시 파일의 이름에는 `.kr_tmp_` 가 든다 (2026-11-08)

바이너리가 쓰다가 끝에 지우는 파일은 모두 이름에 `.kr_tmp_` 를 지닙니다 — 바꿔 넣기 전의 산출 · 보고와 그 잠금 파일(`extract-parts` ·
`apply_carryover_plan`), `map` 의 앞처리 평판(`<output>.kr_tmp_preproc_flat.k`) · 뒤집은 기준(`<output>.kr_tmp_flipped_ref.k`),
`flatten_includes` 의 펼친 덱(`.<줄기>.kr_tmp_flat_….k`), `meshfix` 의 gmsh 왕복(`<줄기>.kr_tmp_mf.*`) · polish
(`<줄기>.kr_tmp_pol<회차>_<덩어리>.*`). 플랫폼은 그 표지가 든 파일을 잡 산출로 올리지 않습니다 — 취소 · 시간 초과(SIGKILL)된 잡이
남겨도 세션 파일 목록에 뜨지 않습니다. 예전 이름(`.__preproc_flat.k` · `.__flipped_ref.k` · `.kr_flat_` · `__mf.*` · `__pol…`)은 표지가
없어 산출로 올라갔습니다(여섯째 검토 · 회귀 `test_staged_write.py` T · `test_job_launcher.py`).
**일부러 남기는 파일은 표지가 없습니다** — `meshfix` 는 gmsh 나 그 산출 읽기가 실패하면 살펴보라고 gmsh 왕복 파일을 남기는데, 그때
보이는 이름 `<줄기>__mf.{stl,geo,msh,log}`(있는 것만)로 바꿔 남겨 플랫폼이 산출로 올리고, `[ERROR]` 의 See log · 남긴 목록 · 남긴
`.geo` 의 Merge · Save 도 그 이름을 댑니다(마지막 검토 — 표지를 붙인 뒤 그 파일이 걸러져 세션에 안 올라갔고 말은 표지 이름을 댔다 ·
회귀 T-K · `test_job_launcher.py`). 남길 이름도 쓸 파일이라 그 이름의 입력이 있으면 gmsh 전에 거절합니다. gmsh **앞** 단계(경계 STL ·
다듬기 · 쪼개기 · `.geo`)에서 멈추면 이 실행의 `.kr_tmp_mf.*` 를 치웁니다(2026-11-22 · 3차 4판 L-20 — 예전엔 숨은 채 남았다 · 회귀
`test_meshfix_temp_cleanup.py`).

#### (n) 메시를 다시 쓰는 op 은 덱이 선언한 칸 폭 하나로 쓴다 · 번호가 안 들어가면 거절 (2026-11-21)

메시를 다시 쓰는 op(`map` · `shellmap` · `squeeze` · `unfold` · `tetremesh` · `generate`)은 **덱이 선언한 칸 폭 하나**로 씁니다 — 맨
`*KEYWORD` 는 정수 8칸 · 실수 16칸, `*KEYWORD I10=Y` 는 10 · 16, `*KEYWORD LONG=Y` 는 20 · 20 입니다(Vol_I 19300–19365).

- **원본을 따라 쓰는 op**(`map` · `shellmap` · `squeeze`)은 원본(평판 · 압축할 덱)의 첫 `*END` 앞 `*KEYWORD` 줄에서 폭을 읽고, 다시 쓰는
  `*NODE` · `*ELEMENT_SOLID` 블록을 **맨 키워드 아래 그 폭으로** 씁니다. 셸 · 두께 셸 블록과 그 밖의 카드는 원본 줄 그대로입니다. 예전엔
  `LONG=Y` 덱의 좌표 칸을 16 으로 썼습니다(절점 줄 68자 — 규격은 80자 · rc 0).
- **메시만 쓰는 op**(`unfold` · `tetremesh` · `generate`)은 산출 첫 줄이 폭을 선언합니다 — `unfold` · `tetremesh` 는 읽은 덱의 폭을 따르고
  (`*KEYWORD` · `*KEYWORD I10=Y` · `*KEYWORD LONG=Y`), `generate` 는 늘 맨 `*KEYWORD` 입니다. 예전엔 `I10=Y` · `LONG=Y` 덱을 읽고도 맨
  `*KEYWORD` 아래 8칸으로 써서 9자리 번호의 칸이 붙었습니다(rc 0).
- **번호가 그 칸에 안 들어가면 쓰지 않습니다** — 8칸 덱에 99,999,999 를 넘는 절점 · 요소 · 파트 번호가 있으면 산출을 만들기 전에 **종료
  코드 1** 입니다(「8칸에 들어가지 않는 번호가 있다 — 절점 번호 <번호>. 이 쓰기는 덱이 선언한 칸 폭(8) 하나로 쓴다 — 번호를 낮추거나
  `*KEYWORD I10=Y` 로 선언한 덱으로 다시 돌린다」). 맨 `*KEYWORD` 덱이 `*NODE %` 처럼 블록마다 폭을 넓혀 그 번호를 담은 꼴이 여기에
  걸립니다. 예전엔 칸이 붙은 깨진 덱을 rc 0 으로 썼습니다. 10칸 이상은 LS-DYNA 정수 상한(2147483647)이 다 들어가 걸리지 않습니다.
- 다시 쓸 블록은 **리더가 읽는 이름**으로 가릅니다 — `*NODE%` · `*ELEMENT_SOLID%` 처럼 접미사를 공백 없이 붙인 줄도 그 블록입니다. 예전엔
  쓰기 쪽만 그 줄을 `*NODE` 로 보지 않아, 원본 블록을 그대로 베끼고 메시에서 한 번 더 썼습니다(절점 · 솔리드가 두 번 · rc 0).
- 표준 폭 접미사 `-` 는 붙여 쓴 꼴(`*NODE-` · `*ELEMENT_SOLID-`)도 띄어 쓴 꼴(`*NODE -`)과 **같게** 읽습니다(2026-11-21) — 그 블록만 표준
  폭(정수 8 · 실수 16)이고 `LONG=Y` 덱 안에서도 그렇습니다(Vol_I 19342–19348 — 매뉴얼의 예는 띄어 쓴 꼴입니다). 예전엔 리더가 붙여 쓴
  꼴을 모르는 키워드로 넘겨 `unfold` · `map` 은 「Mesh has no nodes」 로 멈췄고(rc 1), `squeeze` 는 **rc 0 으로 아무것도 누르지 않은
  덱**을, `tetremesh` 는 **rc 0 으로 절점 · 솔리드가 빠진 덱**을 썼습니다. 이름 가운데의 `-`(`*MAT_BLATZ-KO_RUBBER`)는 그대로 이름입니다.
  LS-DYNA 가 붙여 쓴 꼴을 받는지는 재지 못했습니다(라이선스 만료). 회귀 `test_writer_width_shells.py` N-7.
  `*END-` 도 `*END` 와 같은 끝입니다 — 다시 쓰는 op 은 거기서 끝내고 `*END` 하나를 씁니다(N-9).
- 원본의 셸 블록 줄을 **다시 읽지 않습니다**. 예전엔 솔리드 블록에서 뺄 셸 번호를 원본 줄에서 8칸으로 다시 세어, `I10=Y` 덱의 10칸 셸 줄 ·
  두께 카드 · 그때 리더가 안 읽던 변형(`*ELEMENT_TSHELL_BETA` · `*ELEMENT_SHELL_COMPOSITE`)의 줄에서 나온 수와 번호가 같은 **솔리드가 산출에서
  빠졌습니다**(rc 0). 이제는 리더가 메시에 담은 사실(셸 · 두께 셸 · 옵션 변형 표지 — (s))로만 가립니다 — `map` 의 결과 메시도 그 표지를 옮깁니다.

회귀 `tools/regress/test_writer_width_shells.py`(74 항 — S · T · W · I · N · M 절) · 단위 시험 `tests/test_DeckContract.cpp`.

#### (u) `*NODE` 줄 — NID 와 X 가 붙은 줄은 고정폭으로 읽는다 (2026-12-19)

표준 `*NODE` 카드는 (I8,3E16,2I8)입니다(I10 · LONG 은 그 폭 — (n)). X 가 음수이고 NID 칸이 꽉 차면 `       1-1.084202172E-19 2.119999938E-02
1.599999960E-03       1       0` 처럼 NID 와 X 사이에 빈칸이 없습니다. 리더는 빈칸으로 가른 자유형식을 먼저 보고 좌표 토큰이 숫자 둘이 붙은
꼴이면 고정폭으로 넘기는데, NID 토큰(`1-1.084202172E-19`)은 보지 않았습니다 — 그래서 TC · RC 칸 때문에 토큰이 넷 이상인 줄은 NID 1 · X = 참 Y ·
Y = 참 Z · Z = TC 로 한 칸씩 밀려 읽혔습니다(종료 코드 0 · 말 없음). 이제 NID 토큰 안에 맨 앞도 지수 표기 뒤도 아닌 부호가 있으면 고정폭으로
읽습니다 — 공용 리더와 `shellmap` 의 굽은 셸 리더가 같습니다(셸 리더는 붙은 숫자를 아예 보지 않았다). 말뭉치(저장소 339 · `/data` 554)에서
`info` 의 상자가 바뀐 덱은 12 — `drop_attitude/taylor_A.k` 꼴 9(상자 최대 (0.0212, 3.0, 3.0) → (0.0, 0.0212, 0.0032)) · 인클루드한 `dynain` 에
그 꼴 줄이 있는 성형 덱 3(최소 X −0.499 → −4.0)이고, 그 덱에 돌린 op(차수 올림의 중간절점 · 매핑 …)도 바른 자리를 씁니다. 회귀
`test_node_glued_id.py`(G · 7 항).

#### (v) 덱에 적는 실수 칸 — 작은 값을 0 으로, 큰 값을 옆 칸으로 만들지 않는다 (2026-12-23)

LS-DYNA 는 카드의 0 을 「기본값」 으로 읽습니다. 이 전 판은 여러 카드를 고정 소수(`%10.4f` 꼴)로 적어, 작은 값이 0 이 되고 큰 값은 10 칸을 넘어 옆 칸을 밀었습니다
(종료 코드 0 · 말 없음). 총 힘 0.5 N 을 150 × 70 면에 건 `load` 의 SF 가 0.0000 이라 압력 1.0 이 걸렸고, `implicit` 의 `dctol: 1e-7` 은 기본값 0.001 이 됐습니다.
이제 칸에 적은 글자를 다시 읽어 준 값과 다르면 값을 지키는 표기(`4.7619e-05`)로 바꿉니다.

- **글자가 바뀌지 않는 덱** — 예전 글자가 같은 값이면 그 글자 그대로입니다. 셈한 값(힘 ÷ 넓이 · 섞은 E · 셈한 DT0)은 예전 글자가 0.1 % 안이면 그대로입니다. 그보다
  어긋나던 값은 바뀝니다(100 N ÷ 10500 mm² 는 0.0095 → 0.00952381). `battery` 접촉의 SOFSCL 만 1 % 안이면 그대로입니다.
- **고친 자리** — `load` 의 SF · `implicit` 의 DT0 · DCTOL · ECTOL · 안정화 SCALE · `endtime` · `relax` 의 DRTOL · DRFCTR · DRTERM · TSSFDR · EDTTL · `modal` 의 CENTER ·
  LFTEND · RHTEND · `stabilize` 의 WRPANG · TSSFAC · QH · XPENE · Q1 · Q2 · `optimize` 의 TSSFAC · `merge` 의 E · PR · `ale` 의 PFAC · 점화 좌표 · LT · `disconnect`(mefem)의
  EPPF · `restack` 의 셸 두께와 초기 변형률 · `iga` 의 매개변수 · `cclip` 의 E · PR · `refshell` 의 두께 · E · `battery` 의 물성 · 접촉 · 이완 · 압력 · 변형률 칸.
- `squeeze` 의 `strain_mode` 는 `*INITIAL_STRAIN_SOLID` 둘째 카드를 13 칸으로 적었습니다. 매뉴얼의 카드는 10 칸 여섯이라 그렇게 고쳤습니다.
- 사용자가 준 0 은 0 그대로입니다. 10 칸에 다 안 들어가는 값은 칸 안의 가장 정밀한 글자입니다(0.000123456 → 0.00012346).

회귀 `test_real_field_format.py`. 솔버로 재지 못했습니다(라이선스 만료).

#### (w) 쉼표로 적은 요소 카드 — 고정폭 덱과 같게 읽고 고쳐 쓴다 (2026-12-23)

카드는 고정폭 대신 쉼표로 가른 자유 형식으로 적어도 됩니다(Vol_I 2-27 · 한 카드 안에서는 섞지 못합니다). 이 전 판은 세 자리에서 쉼표 줄을 고정폭 칸으로 잘랐습니다
(모두 종료 코드 0 · 말 없음).

- **요소 카드를 새로 쓰는 op** — `hex20` · `tet10` · `quad8` · `elform` · `disconnect` 가 `1,1,1,2,7,6,…` 의 PID 를 고정폭 둘째 칸에서 읽어 덱에 없는 파트 5 로 적었습니다.
- **리더** — 요소 줄이 고정폭 줄만큼 길면(여덟 자리 번호 · 다섯 자리 번호의 8 절점 셸 · 80 칸까지 빈칸을 채운 줄) 칸으로 잘라 다른 번호의 요소로 읽었습니다.
- **`matswap` 의 차수 확인** — 번들 `*SECTION` 의 쉼표 줄에서 ELFORM 을 읽지 못해, 1차 파트에 2차 섹션을 옮겼습니다. 이제 고정폭 번들처럼 종료 코드 1 입니다.

나눠 쓰는 섹션의 사본을 지어야 하는 op(`elform` · `hex20` …)은 2026-12-26 부터 쉼표로 적은 `*SECTION_SOLID` · `*SECTION_SHELL` 도
고정폭 섹션처럼 받습니다. 사본은 10 칸 고정폭으로 적고 원 섹션은 글자 그대로 둡니다. 이 전 판은 종료 코드 1 로 멈췄습니다. 회귀 `test_comma_element_cards.py` ·
`test_section_users_elform.py`.

**카드 뒤의 글은 카드가 아닙니다** (2026-12-26). 어느 op 이나 `$` 뒤와 80 칸(20 칸 카드는 160 칸) 뒤의 글을 읽지 않습니다. LS-DYNA 가 80 칸 뒤를 읽지 않습니다(Vol_I 2-27).

- **쉼표 줄**은 첫 쉼표 앞이 낱말 하나인 줄입니다. `         1   7.85E-9    210000       0.3  $ 강철, 상온` 은 고정 칸입니다. `*PARAMETER` 의 `R   SHLTHK, 2.0` 은 쉼표 줄입니다(Vol_I 36-3).
- 이 전 판은 파트 · 섹션 · 재질 카드를 읽는 op 이 그 글의 쉼표를 보고 줄을 쉼표로 갈랐습니다. 말없이 틀린 것(종료 코드 0)은 `cleanup-nodes`(절점을 다 지웠다) · `extract-surface` ·
  `cnrb2solid`(새 파트가 남의 섹션 · 재질을 가리켰다) · `elform`(ELFORM 을 바꾸지 않았다) · `implicit` · `iga` · `matdb` 입니다. `merge` · `matswap` · `ale` · `convert` ·
  `extract-parts` 는 틀린 까닭을 말하며 멈췄고, `load` · `boundary` · `rbe` · `meshfix` 는 두 줄로 적은 솔리드(`EID PID $ 글`)를 잃은 요소로 보고 멈췄습니다.
- 80 칸 뒤의 **수**는 남깁니다. 칸보다 넓게 띄어 쓴 줄의 값입니다.
- **칸보다 좁게 띄어 쓴 요소 줄**(`    1    1    1    2    3 …`)은 띄어쓰기로 읽습니다. 뒤에 빈칸이 80 칸까지 붙은 줄과 뒤 칸을 0 으로 채운 셸 줄도 같습니다. 이 전 판은 길이만 보고 여덟 칸씩
  잘라 다른 절점을 이은 요소로 읽었습니다(육면체 하나의 질량이 1/30 · 종료 코드 0). `export_solver` 는 「절점 칸이 빈 요소」 라고 멈췄습니다.

카탈로그의 모든 op 을 글을 붙인 덱과 떼어 낸 덱으로 돌려 산출이 같은지 봅니다 — 회귀 `test_trailing_text.py`. 기계가 짓는 조각 파일(`cad_solid_merge_to_deck` 의 StepForge 조각)은 계약대로
고정 칸만 받습니다.

#### (x) 덱의 실수와 `*NODE` 줄의 빈 칸 — 어느 칸 폭에서나 같은 값 (2026-12-26)

- **지수 글자를 뺀 실수** — `2.1+5` 는 2.1E+05, `7.85-9` 는 7.85E-09 입니다. 매뉴얼에는 없지만 LS-DYNA 가 받는 꼴입니다(풀이 기록이 ` 7.73300-4` 를 7.73300E-04 로 되적는다).
  가수에 소수점이 있고 부호 뒤 숫자 1 ~ 3 자리로 글이 끝날 때만 그렇게 읽습니다. `1-2` · `12-34`(번호 둘 · 이름표)와 `1.0-2.5`(붙은 두 수)는 예전처럼 앞머리만 수입니다.
  재질의 E 는 다릅니다. 이런 글이면 앞머리를 쓰지 않고 E 를 모른다고 봅니다 — 응력 op · `modelmeta` · `neutralaxis` · `section` 이 같습니다(2026-12-26).
  지수 글자 D(`1.0D+3`)도 모든 칸에서 읽습니다. 이 전 판은 밀도 말고는 앞머리만 읽어, E `2.1+5` 가 2.1 이고 좌표 `1.0+1` 이 1.0 이었습니다(종료 코드 0 · 말 없음).
- **`*NODE` 줄의 빈 칸은 0** — X · Y · Z · TC · RC 의 기본값이 0 입니다(Vol_I 35-2). 쉼표 줄은 쉼표마다 한 칸이고(`5,,1.0,`), 고정 칸 줄은 칸대로 읽습니다. 이 전 판은 빈칸으로
  가른 낱말 차례로 읽어, 쉼표 줄의 절점을 통째로 버리거나(줄 끝의 빈 칸을 잘라 낸 고정 칸 줄도) TC · RC 가 있는 줄의 뒤 좌표를 앞 칸으로 당겨 읽었습니다(종료 코드 0).
- **칸에 맞춰 쓰지 않은 줄**(8 칸 덱에 번호를 10 칸, 좌표를 20 칸으로 적은 것)은 예전처럼 낱말 차례로 읽습니다.

`info` · `modelmeta` 와 메시를 읽는 모든 op, `shellmap` 의 굽은 셸 리더, `merge` · `cnrb2solid` · `cnrb2spring` · `cleanup-nodes` · `extract-parts` · `hfdamp` 가 같은 자 하나로
읽습니다. 회귀 `test_deck_real_forms.py`.

#### (y) 섹션이 다른 파일에 있는 2차 솔리드 — 카드의 꼴로 절점 수를 센다 (2026-12-26)

옵션 없는 `*ELEMENT_SOLID` 가 몇 절점인지는 파트의 `*SECTION_SOLID` ELFORM 이 정합니다. 나눈 덱에서는 그 섹션이 다른 파일에 있을 수 있습니다. 읽는 파일에 섹션이 없는 파트는 카드의
꼴로 셉니다. 「EID PID」 만 적은 줄 뒤에 절점 줄이 둘 이상이고, 절점이 15 · 20 · 21 · 27 · 40 · 64 개 가운데 하나이며, 그 파트의 카드가 모두 같은 수일 때입니다. 섹션이 있으면 늘
섹션이 정합니다.

- 이 전 판은 둘째 절점 줄을 다음 요소로 읽었습니다. 섹션이 인클루드에 있으면 `merge` · `refine` 이 그 줄을 고아로 남긴 덱을 냈고(종료 코드 0), 카드가 인클루드에 있으면 없는 파트를
  말하며 종료 코드 1 이었습니다.
- 한 실행의 앞 단계가 ELFORM 을 바꿔도 뒤 단계는 덱의 요소 줄을 읽은 그대로 셉니다. 이 전 판은 `elform 1` · `disconnect`(`mode: full`) 뒤의 `matswap` 이 둘째 절점 줄을 없는 파트의
  요소로 읽었고, `elform 23` 뒤에 2차 요소로 만든 재질 묶음을 넣는 `matswap` 이 요소의 절반을 잃었습니다(종료 코드 0).
- `cleanup-nodes` 와 `extract-parts` 는 한 `*SECTION_SOLID` 아래 쌓인 둘째 섹션도 읽습니다. 이 전 판은 첫 섹션만 읽어 `extract-parts` 가 절점의 절반을 빠뜨렸고, `cleanup-nodes` 는
  섹션이 없는 조각에서 쓰이는 절점을 지웠습니다(종료 코드 0).
- **섹션 없는 20 절점 카드는 절점의 자리로 육면체와 3차 사면체를 가릅니다.** 두 요소(ELFORM 23 · 27)는 카드의 꼴이 같습니다. 중간절점 열두 개가 육면체의 열두 모서리 가운데에 하나씩 놓이면
  육면체이고, 아니면 사면체입니다. 파트마다 많은 쪽을 따릅니다. 이름이 말하는 `_H20` · `_T20` 카드는 이름을 따릅니다. 이 전 판은 모두 육면체로 보아, 사면체 파트의 부피를 참값 2.0 대신
  0.875 로 냈습니다(종료 코드 0).
- **한계.** 3차 사면체와 15 · 21 · 40 절점은 코너의 차례를 모릅니다. 섹션이 있을 때처럼 그림 op(`surfview` · `section` · `stackdiagram`)은 거절하고, `surfmesh` 는 그 파트를 빼고,
  `modelmeta` 는 `null` 과 까닭을 냅니다. 겉면을 세는 op(`extract-surface` · `boundary` · `load` · `rbe` · 세그먼트를 짓는 `contact` · replace 의 `simple_bent`)과 `offset` 도 종료 코드
  1 입니다(2026-12-26). 이 전 판은 앞 여덟 절점을 육면체의 꼭짓점으로 보아, 겉면이 삼각형 20 장인 상자에서 72 장을 냈습니다(종료 코드 0). 파트를 모두 훑는 `contact` 의 `detect` 는 그 파트만
  빼고 `[WARN]` 으로 말합니다. 앞 여덟 칸을 1차 요소의 꼴로 적은 카드는 전처럼 셉니다.

회귀 `test_split_h20_sections.py` · `test_secondorder_surface.py` · `test_secondorder_solid.py`.

#### (z) 절점을 정의하지 않는 `*NODE…` 블록 (2026-12-26)

이름이 `*NODE` 로 시작해도 절점을 정의하는 것은 `*NODE` 와 `*NODE_MERGE` 뿐입니다(Vol_I 35-1 ~ 35-13).

| 블록 | 줄의 첫 칸 | 덱을 고쳐 쓰는 op |
|---|---|---|
| `*NODE` | 절점 번호 | 새 절점을 적고, 옮긴 절점의 좌표를 고치고, 지운 절점의 줄을 뺀다 |
| `*NODE_MERGE` | 절점 번호 | 새 절점은 적지 않는다. 나머지는 `*NODE` 와 같다 |
| `*NODE_SCALAR` · `_SCALAR_VALUE` · `_RIGID_SURFACE` · `_THICKNESS` · `_REFERENCE` | 절점 번호 | 지운 절점의 줄만 뺀다 |
| `*NODE_TRANSFORM` · `_THICKNESS_SET` · `_THICKNESS_GENERATE` · `_MERGE_SET` · `_MERGE_TOLERANCE` | 변환 번호 · 세트 번호 · 허용차 … | 그대로 둔다 |

맨 `*NODE` 블록이 없으면 새 절점은 `*END` 앞의 새 `*NODE` 에 적습니다. 이 전 판은 이름의 앞머리만 보아 셋이 말없이 틀렸습니다(종료 코드 0).

- 첫 `*NODE` 보다 앞에 `*NODE_TRANSFORM` · `_SCALAR` · `_RIGID_SURFACE` 가 있으면 `refine` · `disconnect` 같은 op 의 새 절점이 그 블록 아래에 적혔습니다.
- 옮긴 절점의 `*NODE_THICKNESS` · `_REFERENCE` 줄이 새 좌표로 덮였습니다. `_REFERENCE` 는 기준 형상의 좌표라 절점을 옮겨도 그대로여야 합니다.
- `cnrb2solid` 와 `meshfix` 가 지운 절점과 번호가 같은 `*NODE_TRANSFORM` 카드를 지웠습니다.

회귀 `test_node_family_blocks.py`.


---

## 4. map — HEX8 구조화 메시 매핑

#### (i) 인클루드로 쪼갠 덱 — 고쳐 쓰는 op 은 주 덱만 고친다 · `flatten_includes: true` 로 펼친다 (2026-10-17)

덱을 **고쳐 쓰는** op 은 주 덱만 고친다(인클루드 안의 카드를 고쳐 쓸 길이 없다). 그래서 대상이 인클루드 안에만 있으면
**종료 코드 1** 로 멈추고 이 키를 안내한다. `flatten_includes: true` 를 주면 인클루드 닫힘을 **펼쳐** — 맨 `*INCLUDE` 카드를 그
파일의 본문으로 바꾸고(LS-DYNA 가 읽는 차례 · 중첩도 같다) 인클루드 파일의 `*KEYWORD` 줄은 뺀다 — 고친 덱을 `*INCLUDE` 없는
**한 파일**로 낸다. 펼친 덱은 주 덱 옆 임시 파일(`.<이름>.kr_tmp_flat_….k`)로 읽고 op 이 끝나면 지운다(상대 경로 기준이 같다).
마지막 이름 뒤의 주석 줄은 다음 블록의 머리라 본문 뒤에 남긴다(2026-12-26 — 그 앞 판은 `*INCLUDE` 카드와 함께 지워, 바로 뒤에 온 `place_fragment` 의 시작 표시 줄이 사라졌다).

```yaml
model: master.k            # *INCLUDE mesh.k · bc.k …
output: master_ale.k       # *INCLUDE 없는 한 덱
flatten_includes: true
```

- **실측(이 규칙을 세운 까닭).** 모든 op 의 도움말 사례를 모델 덱 = `*KEYWORD` + `*INCLUDE body.k` 로 쪼개 다시 돌렸더니 14개가
  rc 1(까닭은 맞지만 길을 말하지 않았다), 10여 개가 rc 0 인데 **아무것도 안 바꾼 덱**을 냈다(convert·refine·elform·update·load·
  boundary·rbe·matdb · tetremesh 는 메시도 `*INCLUDE` 도 없는 **빈 덱** · explicit 은 인클루드의 `*CONTROL_IMPLICIT_*` 를 남겼다).
  지금은 27개 op 이 쪼갠 덱에서 멈추고 안내하며, 옵션을 주면 안 쪼갠 덱과 **같은 산출**을 낸다(회귀 `test_flatten_includes.py`).
- **부분 케이스에서만 읽는 파일(2026-12-26)** — `*CASE` 덱에서 `*INCLUDE CID = n` 으로 끌어온 파일은 부분 케이스 n 에서만 읽힌다(Vol_I 7-3). 펼친 덱에서는 그 본문을 `*CASE_BEGIN_n` 과
  `*CASE_END_n` 사이에 둔다. 그 파일의 카드에 다른 `CID = m` 이 붙어 있으면 종료 코드 1 이다 — 펼치면 둘 가운데 하나만 고른 케이스도 그 카드를 읽는다. 이 전 판은 표시를 버려 모든 케이스가
  그 파일을 읽는 덱을 냈다(종료 코드 0). 회귀 `test_case_scope.py`.
- **멈추는 자리.** 대상 파트의 요소 · 대상 재질(matswap·matdb) · CNRB(cnrb2spring·cnrb2solid) · 지울 카드(explicit)가 인클루드 안에만
  있을 때, 지울 키워드(strip)가 인클루드 안에도 있을 때(주 덱만 거르면 그 카드가 `*INCLUDE` 줄을 따라 그대로 남는다). 파트를 적지 않은(「모든 파트」) op 은 주 덱에 요소가 하나도 없으면 멈추고, 주 덱에 파트가 있으면
  아래 두 갈래다.
- **파트를 적지 않았는데 인클루드에만 있는 파트가 있을 때(2026-12-23 · 사용자 결정 「멈추고 말한다」)** — 요소 · 절점을 파트째 고치는 op(아래 「한
  파트가 나뉘었을 때」 의 목록 · 차수를 바꾸는 elform)은 **종료 코드 1** 이고 파일을 쓰지 않는다 — `refine: 파트를 적지 않아 덱 전체에 거는데, 요소가
  인클루드에만 있는 파트 1개(PID 7 — 「other.k」)는 고칠 수 없다 … 두 길이 있다 — flatten_includes: true 로 펼쳐 모두 고치거나, target_pid 로 고칠
  파트를 적는다(주 덱의 파트는 PID 1)`. 이 전 판은 주 덱의 파트만 고치고 `[WARN]` 만 냈다 — 맞물린 자리에 매달린 절점이 남을 수 있었다.
  disconnect 의 czm · mefem 은 파트 사이를 나누는 단계라 한 파트를 적으면 나눌 면이 없어 펼치는 길만 말한다. 섹션만 바꾸는
  elform · update · matswap 처럼 요소를 고치지 않는 op 은 전과 같이 주 덱의 것을 고치고 인클루드 안의 파트는 고치지 않았다고 `[WARN]` 으로 말한다.
- **한 파트가 나뉘었을 때(2026-12-23)** — 고칠 파트의 요소가 주 덱에도 인클루드에도 있으면 요소 · 절점을 파트째 고치는 op(squeeze · restack · bend ·
  indent · formstrain · convert · refine · disconnect · extract_surface · iga · warpage · offset · wrap · fillet · split · merge · replace · 차수를 바꾸는
  elform)은 **종료 코드 1** 이다 — `<op>: PID P 의 요소가 주 덱(PID P — n개)과 인클루드 「f」 에 나뉘어 있다 …` 로 파일을 대고 이 키를 권한다. `target_pid` 를
  적지 않은 「모든 파트」 도 같다. 예전엔 주 덱의 것만 고쳐 한 파트가 둘로 갈린 덱을 말없이 냈다(종료 코드 0). load · boundary · rbe 와 카드만 다루는 op 은
  예전 그대로다.
- **펼치지 않는 것** — 못 읽는 인클루드(없는 파일) · `*INCLUDE_TRANSFORM` 등 따라가지 않는 변종 · 깊이 상한 · 순환 · 그 파일의 폭을
  바꾸는 `*INCLUDE +`·`-` · 인클루드 `*KEYWORD` 의 폭이 주 덱과 다를 때. 까닭을 말하고 쓰지 않는다(짐작해 펼치지 않는다).
- 값은 true·yes·1 / false·no·0 이다. 그 밖이면 「참·거짓으로 읽지 못했다」고 말하고 펼치지 않는다.
- 분석 op(info·modelmeta·section·surfview·surfmesh·stackdiagram)은 이 키가 없어도 닫힘을 읽는다(§45). 제어 카드만 더하는 op(implicit·
  relax·stabilize·database·contact·hfdamp …)은 쪼갠 덱에서도 예전과 같다 — 이 키를 받지 않는다.
- **읽지 않은 인클루드는 말한다(2026-12-26)** — `*INCLUDE_TRANSFORM` 은 번호와 자리를 바꿔 끌어오는 카드라 어느 op 도 따라가지 않는다. 그 카드 · 못 찾은
  파일 · 깊이 상한에서 덱을 읽는 op 은 아래 셋 가운데 하나다. 전엔 셋째 줄의 op 이 말없이 종료 코드 0 이었다.

  | 하는 일 | op |
  |---|---|
  | 종료 코드 1 | cleanup-nodes · extract-parts · merge · restack · cnrb2spring · export_solver · deck_variants · rebind_entities_after_remesh · place_fragment · apply_carryover_plan · cad_solid_merge_to_deck(조각) · pressmap · `flatten_includes: true` 를 준 op |
  | 「*INCLUDE N곳을 읽지 않았습니다 …」 와 그 자리, 또는 보고 칸 | 새 번호를 내는 op(assemble 계열 · matswap · tetremesh · meshfix · hfdamp · ale · contact …) · info · modelmeta · id_floor · surfmesh |
  | `[WARN] 「<덱>」 — <까닭>. <그래서 무엇이 빠지나>` | 메시를 주 덱에서만 읽는 map · shellmap · unfold · strain · prestress · linkage-fit · stackwrap(기준 셸) · extract-surface · squeeze · neutralaxis · generate-var(기준 메시) · replace(상세 · 기준 메시) · update(dynain) — 주 덱의 카드만 보는 database · stabilize · optimize · implicit · modal · relax · explicit · strip — 그림을 그리는 section · surfview · stackdiagram — 재질 번들(matswap) |

  셋째 줄의 op 은 맨 `*INCLUDE` 로 끌어온 파일도 그 op 이 다루는 카드가 그 안에 있으면 같은 글로 말한다 — 메시 op 은 절점 · 요소, 제어 카드 op 은 그 op 이
  넣거나 고치는 카드, 번들은 번호를 가진 카드(그림 op 은 맨 `*INCLUDE` 를 읽는다). 다른 카드뿐인 인클루드에는 조용하다. 산출과 종료 코드는 그대로다.
  database 는 맨 `*INCLUDE` 안의 `*DATABASE_*` 를 이미 있는 카드로 세어 다시 넣지 않으므로, 따라가지 못한 인클루드만 말한다.
  ```
  [WARN] 「flat.k」 — 인클루드 「mesh.k」 의 카드(*ELEMENT_SOLID · *NODE)를 읽지 않는다. 그 안의 절점 · 요소는 옮기지도 셈하지도 않았다 — …
  [WARN] 「deck.k」 — `*INCLUDE_TRANSFORM` 「moved.k」 는 따라가지 않는다. 이 명령은 주 덱의 카드만 본다 — 같은 카드가 그 안에 있으면 두 장이 되거나 옛 값이 남는다
  ```
  회귀 `test_unread_includes.py`(카탈로그의 모든 op 에 그 카드를 넣어 본다).

**인클루드 크기 관문(2026-11-22 · 미룬 결함 3차 4판 L-01).** 닫힘을 읽는 모든 op 은 끌어온 파일을 **열기 전에** 크기를 본다 — 줄로 담는
읽기(info · 번호 커서 · 펼치기 …)는 주 덱과 끌어온 파일의 바이트 합 × 9(줄로 가르는 리더가 쓰는 메모리 어림 — StepForge 의 「큰 덱 크기 관문」
과 같은 값)가, 흘려 읽는 읽기(extract-parts · cleanup-nodes)는 파일 하나 × 4(줄바꿈이 없는 파일은 한 줄로 읽히고 문자열은 두 배로 자란다)가 남은
메모리(`/proc/meminfo` MemAvailable)를 넘으면 「인클루드 닫힘이 너무 크다 …」 · 「인클루드 파일이 너무 크다 …」 를 찍고 rc 1 이다. 예전엔 474
바이트 주 덱이 끌어온 34 GB 희소 파일(줄바꿈 없음)을 다 읽으려 해 박스 메모리를 썼고(earlyoom 이 남의 프로세스를 죽인다) 8 GB 주소 공간 상한
아래에선 4 GB 를 쓴 뒤 rc 0 으로 「참조 무결성 OK」 였다 — 카탈로그 op 59 가운데 덱을 읽는 57 이 다 그랬고 지금은 다 열기 전에 멈춘다(최대 RSS
500 MB 아래). 남은 메모리를 못 읽는 곳(리눅스 밖)에서는 보지 않는다. 회귀 `tools/regress/test_include_size_gate.py`.

### 용도
평면(flat) 상세 메시(HEX8)를 굽힘(bent) 참조 구조화 메시에 등매개변수 방법으로 매핑.
참조 메시는 **구조화된 HEX8**이어야 하며, 상세 메시는 임의 형상이어도 무방합니다(10 절점 사면체 평판은 받지 않습니다 — 종료 코드 1).

### 사용법

```bash
KooRemapper.exe map [--single] <bent_mesh.k> <flat_mesh.k> <output.k>

Options:
  --single, -s    단일 스레드 모드 (기본: 병렬)
```

### 동작 원리

각 상세 메시 노드 **p**에 대해:

1. 참조 메시에서 포함하는 요소 검색
2. 자연 좌표 **(ξ, η, ζ)** 역계산 (Newton-Raphson)
3. 굽힘 참조 형상의 같은 자연 좌표로 위치 변환

$$\mathbf{x}(\xi, \eta, \zeta) = \sum_{i=1}^{8} N_i(\xi, \eta, \zeta) \, \mathbf{x}_i$$

여기서 HEX8 형상 함수:

$$N_i = \frac{1}{8}(1 + \xi_i\xi)(1 + \eta_i\eta)(1 + \zeta_i\zeta)$$

### 출력
- `output.k`: 매핑된 위치의 상세 메시 — 칸 폭은 평판 덱의 `*KEYWORD` 선언을 따르고 번호가 그 칸에 안 들어가면 쓰지 않는다
  ([§3.1(n)](#31-yaml-공통-규칙-모든-op))

### 주의사항
- 참조 메시는 반드시 **규칙적 HEX8 구조** 필요
- 상세 메시 노드가 참조 요소 외부에 있으면 경고 출력
- 모르는 옵션(`--flipx` 같은 오타)과 넷째 위치 인자는 종료 코드 1 입니다(2026-12-23). 이 전 판은 말없이 건너뛰어, 뒤집지 않은 산출을 내거나 셋째 자리의
  파일에 산출을 썼습니다(종료 코드 0). 회귀 `test_map_arguments.py`.
- `info` 명령으로 Jacobian 통계 확인 가능
- `output` 과 YAML 의 `prestress.output` 이 낼 파일(dynain · 메시 사본 · CSV)이 `bent` · `flat`(그 인클루드까지) · 설정과 같은
  파일이거나 서로 겹치면 아무것도 쓰지 않고 **종료 코드 1** 입니다([§3.1(j)](#31-yaml-공통-규칙-모든-op)). 고리가 무엇을 쓸지는
  재료에 달렸다 — `prestress.E`·`nu` 가 있거나 평판(그 인클루드까지)에 `*MAT` 가 있으면(앞처리 · 뒤집은 기준도 평판의 카드를 싣는다) dynain · 메시 사본, 하나도 없으면
  `prestress.output` 자리에 CSV 만 — 이 판정을 map 이 **쓰기 전에** 한다(2026-11-07 전엔 재료가 없을 때 CSV 가 map 산출을 덮는
  것을 map 이 산출을 쓴 뒤에야 보았다). 예전에는 `prestress.output` 이
  flat 이면 메시 사본이 기준 메시를 덮었고, `output` 이 flat 이면 고리가 덮인 flat 을 기준으로 **0 응력**을 종료 코드 0 으로 냈습니다.
- **뒤집기와 절점 차례(2026-12-22)** — `--flip-x/y/z`(산출 거울) · `--flip-input-x/y/z`(평판 거울)와 YAML 의 같은 키 · `assemble` 의 `replace`
  `flip_*` 는 거울 축이 홀수 개면 **모든 솔리드**의 절점 차례를 바꿔 부호 있는 부피를 양수로 둡니다. 여덟 절점이 다 다른 육면체는 아래 · 위 네
  절점을 맞바꾸고(예전 그대로 — 20 절점은 중간절점도 새 모서리의 칸으로), 사면체는 N1 ↔ N2, 겹친 육면체(쐐기 · 피라미드)와 두께 셸은
  N1 ↔ N2 · N3 ↔ N4 · N5 ↔ N6 · N7 ↔ N8 입니다(겹친 칸의 꼴과 두께 셸의 층 차례가 남습니다). 옵션 변형(`_ORTHO` · `_H20` …)과 두께 셸의
  카드도 절점 칸만 바꿔 쓰고, `_ORTHO` 의 A · D 는 거울에 비춥니다. 예전에는 8 절점 육면체만 바꿔 20 절점 육면체 · 사면체 · 쐐기 · 두께 셸 · 옵션
  변형이 **종료 코드 0 으로 음수 부피**였습니다(20 절점 육면체 · 두께 셸 · 옵션 변형 육면체는 콘솔 통계가 양수라고까지 했습니다).
  - 바르게 바꿀 수 없는 꼴이 있으면 까닭과 첫 EID 를 말하고 **종료 코드 1 · 산출 없음** — 중간절점 차례를 모르는 2차(27 · 64 절점 …) ·
    `_DOF` 의 스칼라 절점 · 0 이 아닌 `*ELEMENT_TSHELL_BETA` · `*ELEMENT_TSHELL_COMPOSITE` · 사면체 · 쐐기 `_ORTHO` 의 A1 = BETA(D 가 0).
    짝수 축은 회전이라 그대로 됩니다.
  - **면 묶음도 요소와 함께 뒤집습니다**(2026-12-22 · 사용자 결정 「면 차례도 같이 뒤집는다」) — 비친 솔리드에 붙은 면은 절점 차례를
    N1 ↔ N2 · N3 ↔ N4 로 바꿔(삼각형 N3 = N4 는 그대로 삼각형, 6 · 8 절점 면의 중간절점은 새 변의 칸으로) 법선이 요소의 같은 쪽을 봅니다. 그래서 그
    면에 건 압력이 뒤집기 전과 같은 쪽으로 작용합니다 — 예전엔 반대였습니다. 보는 카드는 `*SET_SEGMENT`(`_GENERAL` 의 SEG 줄도) · `*LOAD_SEGMENT`
    (`_ID` · `_NONUNIFORM` — P1 ~ P8 도 제 절점을 따라간다) · `*LOAD_BLAST_SEGMENT` · `*BOUNDARY_CONVECTION` · `RADIATION` · `FLUX_SEGMENT` 이고, 바꾼
    묶음과 면 수를 한 줄로 말합니다(`[INFO] 면 묶음의 절점 차례도 요소와 함께 뒤집었다(압력 방향 유지) — *SET_SEGMENT 7(26 면) · …`).
    `*LOAD_SEGMENT_SET` 처럼 세트로 거는 카드는 세트가 뒤집히므로 그대로입니다. 비치지 않은 것(짝수 축 · 입력과 출력을 같이 뒤집은 것)은 바이트
    그대로이고, `replace` 는 다른 파트의 면을 건드리지 않습니다.
    접촉이 쓰는 세그먼트 세트도 같습니다 — 요소의 바깥을 보던 면이 그대로 바깥을 봅니다. 자동(`AUTOMATIC`) 접촉은 세그먼트 방향을 읽지 않고, 자동이
    아닌 접촉은 읽으므로(Vol_I `*CONTACT` 의 일반 설명) 방향이 남아야 맞습니다.
  - 면을 함께 뒤집을 수 없으면 까닭을 말하고 **종료 코드 1 · 산출 없음** — 뒤집히는 요소의 면이 인클루드 파일에 있을 때(map 은 주 덱만 고쳐 쓴다 —
    `strip` 의 `flatten_includes: true` 로 펼친 한 파일을 줍니다) · 면을 요소의 몇째 면(`*SET_SEGMENT_GENERAL` 의 `PSLDFi` · `SET_SLDFi` ·
    `BRSLDFi`)이나 면의 몇째 변(`*LOAD_SEGMENT_SET_NONUNIFORM` 의 `EF2` · `EF4`)으로 적었을 때 · 5 · 7 절점 면 · 절점 칸을 읽지 못한 면(`&` 칸 등).
    붙은 솔리드로 정할 수 없는 면(셸 · 서로 다르게 비친 요소에 걸친 면 · 덱에 없는 요소)은 그대로 두고 `[WARN]` 한 줄로 말합니다.
    회귀 `tools/regress/test_map_flip_segments.py`.
  - 거울이 **바꾸지 않는 것** — 단면 · 파트가 적은 두께 셸 층 각(각이 0 이 아니면 부호를 직접 바꿉니다).
  - 평판에 육면체가 없어도(사면체 · 쐐기뿐) 축이 바뀌는 매핑의 부호를 맞춥니다 — 예전엔 표본이 없어 통째로 음수 부피였습니다.
  - `replace` 의 `flip_*` 와 `prestress: true` 를 같이 쓰면 기준(평판)도 함께 비춥니다 — 예전엔 결과만 비춰 초기 응력의 전단 두 성분이 반대
    부호였습니다(8 절점 육면체도). 회귀 `tools/regress/test_map_flip_winding.py`.
- prestress 고리의 기준 — 앞처리한 평판(`bbox_align: source` · `flip_input_*`)과 뒤집은 기준(`flip_x/y/z`)도 평판의 `*PART` ·
  `*SECTION` · `*MAT` 카드를 그대로 싣습니다. 그래서 `prestress.E`·`nu` 없이도 뒤집든 말든 평판의 K-파일 재료로 응력을 냅니다
  (2026-11-07 · 사용자 결정 「뒤집어도 재질을 싣는다」 — 예전엔 뒤집은 기준이 메시만 실어 고리가 조용히 변형률만 냈습니다). 평판의 인클루드에 있는
  재질도 읽고, 솔리드 파트 하나라도 재질이 없거나 값이 깨졌으면 고리가 종료 코드 1 로 멈춥니다(map 산출은 이미 쓴 뒤입니다 · 2026-12-23 · [§6](#6-prestress--초기-응력변형률-계산) 의 「재료 우선순위」).
- 이 실행이 만든 임시 파일 — 앞처리 평판(`<output>.kr_tmp_preproc_flat.k` · `flip_input_*` 나 `bbox_align: source` 가 평판을 바꿀 때)과
  뒤집은 기준(`<output>.kr_tmp_flipped_ref.k` · prestress 고리의 `flip_x/y/z`) — 은 성공이든 실패든 끝에 지웁니다(2026-11-07 전에는 앞처리
  평판을 쓴 뒤 산출 쓰기가 실패하거나 고리가 map 뒤에 멈추면 남았습니다). 그래서 고리가 쓴 dynain 의 머리줄(`$ Reference mesh:`)은
  그 임시 사본 대신 원래 평판 이름과 무엇을 한 사본인지를 댑니다(예 `flat.k (pre-processed: bbox_align source / flip_input - a
  temporary copy, removed after the run)` · 마지막 검토 — 지운 임시 이름을 댔다 · 회귀 `test_staged_write.py` T-R).

---

## 5. shellmap — QUAD4 셸 기반 매핑

### 용도
QUAD4 셸 참조 형상을 기반으로 **평면 상세 고체 메시(solid detail mesh)**를
굽힘 형상으로 매핑. 두께 방향 위치는 자동 또는 명시적으로 지정.

### 사용법

```bash
KooRemapper.exe shellmap [--thickness <t>] <bent_shell.k> <flat_detail.k> <output.k>

Options:
  --thickness <t>   두께 명시적 지정 (기본: Z-범위 자동 감지)
```

### 동작 원리

1. 셸 참조 메시로부터 **법선 벡터 n̂** 계산
2. 평면 노드의 면내 위치 (u, v)를 셸 면에 투영
3. 두께 방향 위치 z를 셸 면에서 **±t/2** 범위로 맵핑

$$\mathbf{x}' = \mathbf{x}_{shell}(u,v) + \frac{z}{t/2} \cdot \frac{t}{2} \hat{\mathbf{n}}(u,v)$$

### 출력
- `output.k`: 매핑된 상세 고체 메시 — 칸 폭은 `flat_detail` 덱의 `*KEYWORD` 선언을 따르고 번호가 그 칸에 안 들어가면 쓰지 않는다
  ([§3.1(n)](#31-yaml-공통-규칙-모든-op))

### 주의사항
- 가전개(developable) 면에 최적화; 비가전개 면에서 왜곡 경고 출력
- **두 방향으로 굽은 자리가 있어 펴지지 않는 기준 셸은 두 가지로 펴 봅니다**(2026-12-26). 테두리에서 편 판과 가장 안쪽 요소에서 편 판에 상세 메시를 각각 옮겨 보고, 상세를 늘린 양 · 옮기지 못한 절점 ·
  뒤집힌 요소가 하나도 늘지 않을 때만 안쪽에서 편 것을 씁니다. 그래서 모서리를 둥글린 상자 · 접시 · 공 같은 기준의 산출이 이 전 판과 다릅니다(20 × 12 접시에서 늘린 양 11.8% → 6.5%, 남은 절점
  396 → 198). 줄 뿐 없어지지는 않으니 두 `[WARN]`(늘린 양 · 옮기지 못한 절점)을 보십시오. 펼 수 있는 면과, 평평한 테두리 안에 혹이 난 판처럼 테두리에서 펴는 쪽이 나은 기준은 그대로입니다.
  `stackwrap` 과 `assemble` 의 `replace`(`shell_bent` · `simple_bent`)도 같습니다. 회귀 `test_shell_unfold.py`.
- 펼친 셸 밖의 절점은 옮기지 못하고 평판 자리에 그대로 둡니다(종료 코드 0). `[WARN]` 한 줄이 전체 · 못 옮긴 절점 수와 그 때문에 음의 야코비안이 된 요소 수를
  말합니다(2026-12-23 — 이 전 판은 뒤집힌 요소를 말하지 않았고 끝줄이 모두 옮겼다고 했습니다). `assemble` 의 `replace` 도 같습니다. 회귀
  `test_shellmap_unmapped.py`.
- **기준 셸의 사각형은 반듯하지 않아도 됩니다**(2026-12-26). 펼친 테두리에서 요소 크기의 5 % 안쪽으로 벗어난 절점은 가장 가까운 요소를 늘여 옮깁니다. 이 전 판은 0.4 µm 만 벗어나도 그 절점을
  평판 자리에 두었고, 비뚠 사각형에서는 엉뚱한 요소로 옮기기도 했습니다 — 안쪽 절점을 칸의 0.3 까지 흔든 기준 셸에서 요소 24 ~ 80 개가 뒤집혔습니다(종료 코드 0). 해석으로 굽힌
  덱의 면이 이렇습니다. 그런 기준으로 낸 산출은 다시 만드십시오. `assemble` 의 `replace` 도 같습니다. 회귀 `test_simple_bent_geometry.py`.
- **기준 셸은 모서리로 이어진 한 장이어야 합니다**(2026-12-26). 조각이 나뉘었거나, 맞닿은 자리의 절점을 합치지 않았거나, 한 모서리를 셋 이상이 쓰면 종료 코드 1 이고 파일을 쓰지
  않습니다. 이 전 판은 이어진 한 조각에 상세 메시 전체를 맞춰 찌그러진 모양을 냈습니다(종료 코드 0). `assemble` 의 `replace` 도 같습니다. 회귀 `test_simple_bent_geometry.py`.
- **QUAD4 전용인 쪽은 기준 셸(`bent_shell`)이다** (TRIA3 미지원).
  `flat_detail` 은 **솔리드여도 된다** — 실제로 솔리드 적층을 감는 것이 주 용도다.
  (2026-10-02 현장 보고: 이 줄을 "shellmap 은 셸 전용" 으로 읽어 솔리드 적층에 못 쓴다고 판단한
  사례가 있었다.)
- **디테일의 펴진 길이 = 기준 셸의 펴진 길이** 여야 한다. 정합은 bbox 기준이라 디테일 자신의
  길이를 보존하지 않고, 어긋난 만큼이 **그대로 가짜 변형률**이 된다. 0.05% 를 넘으면 경고한다.
- **디테일의 중립축이 z=0 에 있어야 한다.** `flat_detail` 의 z 가 **그대로 법선 오프셋**으로
  쓰인다(공식 예제 `arc_flat.k` 가 Z −0.1~+0.1 인 이유). 벗어나면 기준면에서 그만큼 밀려
  매핑되고 음수 야코비안이 생긴다 — 두께의 절반을 넘게 벗어나면 경고한다.
- 축 자동 교환(`axes swapped`)은 **반사가 아니라 90° 회전**이다(행렬식 양수). 다만 **flat Y 의
  방향이 뒤집힌다** — Y 대칭 형상에서는 보이지 않고, Y 비대칭 요소는 좌우가 바뀐다.

> **인클루드 절점(2026-12-19 · 검토 결정 Q3)**: shellmap 은 평면 덱의 주 덱만 읽고 씁니다. 평면 덱 요소의 절점이 인클루드에 정의돼 있으면
> `` shellmap: 옮길 절점 N 개가 인클루드 「f」 안에 정의돼 있다(첫째 절점 …) — 주 덱만 고쳐 쓰므로 옮기지 못한다 · 닫힘을 펼친 한 파일을
> 주십시오(strip 의 flatten_includes: true 로 펼친다) — 출력 파일을 쓰지 않았습니다 `` 와 종료 코드 1 입니다(예전엔 그 절점을 못 읽어
> 「0 nodes mapped」 로 종료 코드 0). 주 덱과 인클루드에 겹친 번호면 §39 의 겹친 번호 글입니다. 회귀 `test_include_nodes_review.py` R-3.

---

## 6. prestress — 초기 응력/변형률 계산

### 용도
**기준 형상(reference)**과 **변형 형상(deformed)** 메시 쌍으로부터
각 요소의 초기 응력을 계산하여 LS-DYNA `*INITIAL_STRESS_SOLID` 형식으로 출력.

> **이 명령은 솔리드 네이티브다.** `*INITIAL_STRESS_SOLID` 를 직접 쓰므로 대상은 **솔리드 요소**다.
> 셸만 있는 덱은 계산할 요소가 없어 **종료 코드 1** 로 끊는다(2026-10-02 이전에는 rc=0 으로
> 끝나며 빈 블록을 쓰고 센티넬 숫자를 요약으로 찍었다).
> 셸 적층이라면 `restack` 으로 솔리드 층을 만든 뒤 쓰면 된다. 그리고 `shellmap` 의 `flat_detail`
> 도 솔리드여도 되므로([§5](#5-shellmap--셸-기반-매핑)) "셸 전처리 → 솔리드 초기응력" 흐름이 성립한다.
>
> 솔리드 가운데 8 절점 육면체 · 6 절점 쐐기 · 4 절점 사면체를 셈한다. **10 절점 사면체는 셈하지 않는다** — 그런 요소뿐이면 종료 코드 1 이고, 글이 그 까닭과 두 메시를
> `elform`(`target_elform: 10`)으로 4 절점으로 내리는 길을 말한다(요소 번호는 그대로 · 2026-12-26 — 이 전 판은 셸 덱처럼 「솔리드 전용」 이라 했다). 섞인 메시면 그 요소에
> 카드를 쓰지 않고 `Invalid elements` 로 센다.

### 사용법

```bash
KooRemapper.exe prestress [options] <ref_mesh.k> <def_mesh.k> <output_prefix>

Options:
  --E <value>          영률 (K-파일 재료 카드 대체)
  --nu <value>         푸아송 비
  --strain engineering|green   변형률 계산 방식 (기본: green)
  --csv                CSV 형식 추가 출력
```

> **확인(2026-09-18)**: `--strain` 은 **`engineering` / `green` 두 값만** 받으며 기본값은 `green`(Green-Lagrange)입니다.
> `--strain log` 는 `[ERROR] Unknown --strain 'log' (allowed: engineering, green)` 와 함께 **종료 코드 1** 입니다.
> 로그(진) 변형률이 필요하면 `strain` 명령의 `--type log` 를 쓰세요([§10](#10-strain--변형률-계산)).
> `--E`/`--nu` 를 생략하면 K-파일 재료값이 쓰입니다(인클루드까지 · 아래 「재료 우선순위」).

### 변형률 계산

#### 공학 변형률 (Engineering Strain)

$$\varepsilon_{ij} = \frac{1}{2}\left(\frac{\partial u_i}{\partial x_j} + \frac{\partial u_j}{\partial x_i}\right)$$

#### Green-Lagrange 변형률

$$E_{ij} = \frac{1}{2}\left(\frac{\partial u_i}{\partial X_j} + \frac{\partial u_j}{\partial X_i} + \frac{\partial u_k}{\partial X_i}\frac{\partial u_k}{\partial X_j}\right)$$

#### 로그 변형률 (Logarithmic / True Strain) — `strain` 명령 전용

$$\varepsilon_{log} = \ln\left(\frac{L}{L_0}\right)$$

> **prestress 에서는 쓸 수 없습니다.** 이 정의는 `strain --type log`([§10](#10-strain--변형률-계산))에만 구현돼 있습니다.
> `prestress --strain log` 는 종료 코드 1 로 거절됩니다.

### 응력 계산 (선형 탄성, Hooke의 법칙)

라메 상수:

$$\lambda = \frac{E\nu}{(1+\nu)(1-2\nu)}, \quad \mu = \frac{E}{2(1+\nu)}$$

`--strain green`(기본)은 두 걸음으로 셉니다. 먼저 편 메시 좌표에서의 응력(2차 피올라 · 키르히호프)을 셉니다.

$$S_{ij} = \lambda E_{kk} \delta_{ij} + 2\mu E_{ij}$$

그다음 변형 기울기 F 로 지금 자리의 응력(코시 · 전역 성분)으로 옮깁니다. `*INITIAL_STRESS_SOLID` 가 받는 것이 이 값입니다.

$$\sigma = \frac{1}{\det F} \, F \, S \, F^T, \quad F = I + \frac{\partial u}{\partial X}$$

> **2026-12-24 에 바뀌었습니다(사용자 결정).** 전엔 첫 걸음의 S 를 그대로 카드에 적었습니다. 그래서 굽히거나 감아 **돌아간 요소의 응력 방향이 틀렸습니다.**
> 12.6 도 돌아간 요소의 예로 적힌 값은 xx -24180 · yy -10420 · xy 0 이었고, 지금은 xx -14690 · yy -18633 · xy -4760 입니다. 돌지 않은 요소는 방향은 맞고 크기가 늘어난
> 만큼 달랐습니다. **전에 만든 dynain 으로 낸 결과는 쓰지 말고 다시 만들어 다시 풉니다.** `map` 의 prestress 고리와 `assemble` 의 `replace`(`prestress: true`)도 같습니다.
> 회귀 `test_initial_stress_global_frame.py`.

- 돌기만 하고 늘지 않은 요소의 응력은 0 입니다.
- 기준과 변형 메시 사이에 뒤집힌 요소(det F 가 0 이하)는 응력을 셀 수 없습니다. 카드를 쓰지 않고 `Invalid elements` 로 세며, 첫 요소의 번호와 까닭을 말합니다.
  `green` 으로 응력을 셀 때의 규칙입니다. `engineering` 과, 응력을 0 으로 적는 재질(고무 · 폼 …)의 요소는 뒤집혀도 카드를 씁니다.
  모든 요소가 그러면 파일을 쓰지 않고 종료 코드 1 입니다.
- `--strain engineering` 은 작은 변형률 식으로 센 값을 그대로 적습니다(전과 같습니다). 회전도 변형으로 세므로 돌아간 요소가 있는 메시에는 쓰지 않습니다.

### 출력
세 번째 인자 `<output>` 은 dynain 파일 경로입니다.
- `<output>`: `*INITIAL_STRESS_SOLID` 카드(dynain). `pre.k` 처럼 `.k` 로 끝나면 아래 메시 사본과 겹치지 않게 `pre.dynain` 으로 씁니다.
- `<output 에서 확장자를 뗀 이름>.k`: 변형 메시 사본 + 위 dynain `*INCLUDE`
- `<output 에서 확장자를 뗀 이름>.csv` (`--csv`): 요소별 변형률/응력 CSV. 기준 메시와 그 인클루드에 `*MAT` 카드가 하나도 없고 `--E`/`--nu` 도 없으면 dynain 대신 `<output>` 에 변형률 CSV 만 씁니다.
- 확장자는 **파일 이름의 것만** 뗍니다 — `./pre` → `./pre.k`, `a.d/pre` → `a.d/pre.k`, `.pre` → `.pre.k`(이름 첫 글자의 점은 확장자가
  아닙니다). 2026-11-07 전에는 경로 전체의 마지막 점을 잘라 `./pre` 가 `.k`, `a.d/pre` 가 `a.k` 를 썼습니다.

예: `KooRemapper prestress --E 210000 --nu 0.3 flat.k bent.k pre.dynain` → `pre.dynain` + `pre.k`

위 세 이름 가운데 하나가 기준 · 변형 메시(그 인클루드까지)와 같거나 서로 같으면 **아무것도 쓰지 않고 종료 코드 1** 입니다
([§3.1(j)](#31-yaml-공통-규칙-모든-op)) — `prestress ref.k def.key def.key`(dynain 이 변형 메시를 다시 읽기 **전에** 덮었다) ·
`prestress flat.k bent.k bent.dynain`(메시 사본 `bent.k` 가 변형 메시) · `--csv` 에 `x.csv`(dynain 과 CSV 가 한 파일).
`map` 의 prestress 고리에서는 메시 사본이 map 산출 자리여도 됩니다([§4](#4-map--hex8-구조화-메시-매핑)).

변형 메시에 `*INITIAL_STRESS_SOLID` 가 이미 있으면 메시 사본에 그 카드가 남아 요소마다 카드가 두 벌이 됩니다. 덱은 그대로 쓰고 경고 한 줄로 그 수를 알립니다
(2026-12-23 · [§39](#39-assemble--통합-어셈블리) 의 「초기 응력이 이미 있는 덱」). 한 벌로 쓰려면 변형 메시의 옛 카드를 `strip` 으로 지우고 다시 돌립니다.

### 재료 우선순위
1. 명령행 `--E`, `--nu` 인자 (전체 오버라이드) — 둘 다 주며 E > 0 · -1 < nu < 0.5 입니다. 하나만 주거나 범위 밖이면 종료 코드 1 입니다(2026-12-26 — 이 전 판은 말없이 기준 메시의 재질로 셌습니다)
2. 기준 메시에서 솔리드가 있는 파트마다 제 재질 — `*MAT_ELASTIC` · 003 · 006 · 017 · 020 · 024 · 027 의 E · nu. 인클루드에 있는 재질도 읽습니다(2026-12-23)

`*MAT` 카드가 있는 덱에서 솔리드 파트 하나라도 재질이 없거나 값이 깨졌으면(`*PART` 나 `*MAT` 정의가 없다 · E · PR 칸이 값이 아니다 · -1 < nu < 0.5 가 아니다. 빈 PR 칸은 0) 종료 코드 1 이고 아무것도 쓰지
않으며, 글이 PID · MID · 까닭과 `--E` · `--nu` 를 말합니다(2026-12-23). 이 전 판은 인클루드의 재질을 읽지 않아 그런 덱에서 변형률 CSV 만 내거나, 그 파트의 응력을 0 으로
쓰고 `[WARN]` 만 냈습니다(종료 코드 0). `map` 의 prestress 고리도 같습니다. 회귀 `test_stress_material_lookup.py`.

재질은 있는데 E · nu 를 셀 수 없는 종류(고무 · 곡선으로 준 `*MAT_027` · 폼 · `*MAT_NULL` · 접착 · 일반 점탄성 · `*PART_COMPOSITE` …)의 파트는 멈추지 않습니다. 그 파트의 초기 응력은 0 이고, `[WARN]` 한 줄이
PID · MID · 재질을 댑니다(종료 코드 0 · 2026-12-24 — 이 명령에는 파트를 고르는 칸이 없습니다). 솔리드 파트가 모두 그런 종류면 셀 것이 없어 종료 코드 1 입니다.

---

## 7. squeeze — 간섭 끼워맞춤

### 용도
간섭(interference fit) 조립 시뮬레이션을 위해 대상 파트를 지정 변형률로
**압축(compress)**하고, 그 변형률이 만드는 응력을 dynain으로 출력.

> **초기 응력의 부호를 바로잡았습니다**(2026-12-27 · 사용자 결정). 줄인 파트에는 이제 압축 응력(음수)이 적힙니다. 이 전 판은 반대인 인장 응력을 적어, 끼운 부품이 상대를 밀지 않고
> 더 줄어들었습니다. **전에 `squeeze` 로 만든 덱(단독 · `assemble`)은 다시 만들어 다시 푸십시오.** 부호를 맞추려고 `eps` 를 반대로 적거나 응력에 −1 을 곱해 쓰던 덱은 그 손질을 빼십시오.
> 강철 정육면체 하나를 1 % 줄인 산출을 OpenRadioss 로 풀어 확인했습니다. 새 부호는 원래 크기로 돌아가고(1.0002) 옛 부호는 더 줄었습니다(0.990 → 0.984). 이 박스에는 LS-DYNA 라이선스가 없어
> LS-DYNA 로는 재지 못했습니다. 회귀 `test_initial_stress_sign.py`.

### 사용법

```bash
KooRemapper.exe squeeze <mesh.k> <config.yaml> <output_prefix>
```

### YAML 설정

```yaml
# 방법 1: 직접 변형률 지정 (노드 이동 + dynain)
parts:
  - pid: 3
    eps_x: -0.02    # x방향 2% 압축
    eps_y: -0.02
    eps_z:  0.0

# 방법 2: 등방 팽창(swelling) — 열팽창 카드 삽입
  - pid: 5
    swelling: 0.01  # 축마다 1 % 팽창

swelling_time: 1.0  # 선택 — 팽창 온도를 0 에서 1 로 올리는 시간(없으면 해석 끝 시간)

material:           # 전역 재료 — 있으면 파트의 재질보다 앞선다(없으면 파트마다 제 재질)
  E: 210000
  nu: 0.3
```

> **맨 위 키는 앞 구역을 닫습니다**(2026-12-04): `material:` 뒤에 맨 위(들여쓰지 않은) `E: 1.0` 을 적으면 「모르는 키 E」 경고대로 **쓰지 않습니다** —
> 재질은 `material:` 아래 `E` · `nu` 만 읽습니다. 이 전 판은 경고를 내고도 그 줄을 `material` 구역으로 또 읽어 E 를 1.0 으로 썼습니다.
> 열 0 의 `- pid: …` 항목은 예전처럼 `parts:` 아래 항목입니다.

> **재질을 못 찾으면 멈춥니다**(2026-12-23): `material:` 이 없으면 `eps_x/y/z` 를 준 파트마다 제 재질(`*MAT_ELASTIC` · 003 · 006 · 017 · 020 · 024 · 027 — 인클루드에
> 있어도 읽습니다)의 E · nu 를 씁니다. 한 파트라도 못 찾으면 종료 코드 1 이고 파일을 쓰지 않으며, 글이 PID · MID · 까닭을 말합니다. 이 전 판은 다른 파트의 재질이
> 하나라도 있으면 그 파트의 초기 응력만 말없이 빠진 dynain 을 종료 코드 0 으로 냈습니다. `strain_mode` 와 `swelling` 은 재질을 묻지 않습니다(`swelling` 만 적은 설정은 덱에
> `*MAT` 이 하나도 없거나 인클루드에만 있어도 돕니다 — 2026-12-26 전엔 「No material specified」 로 종료 코드 1 이었습니다). `material:` 의 `nu: 0` 이나
> 파트의 PR 0.6 처럼 응력을 셀 수 없는 값도 종료 코드 1 입니다(2026-12-26 · [§39](#39-assemble--통합-어셈블리) 「응력을 셀 수 없는 E · nu」).

> **한 파트에는 `swelling` 이나 `eps_x/y/z` 하나만 적습니다**(2026-12-26): 함께 적으면(항목 둘에 나눠 적어도) 종료 코드 1 이고 파일을 쓰지 않습니다. 이 전 판은 `eps_x/y/z` 를
> 말없이 버렸습니다(종료 코드 0). 값이 0 이면 적지 않은 것과 같습니다. 회귀 `test_squeeze_swelling_load.py`.
> 같은 PID 의 압착(`eps_x/y/z`)이나 팽윤을 항목 둘에 두 번 적어도 종료 코드 1 입니다(이 전 판은 뒤에 적은 것만 말없이 썼습니다). 회귀 `test_unused_settings.py` Q.

### 동작 원리

**방법 1 (eps_x/y/z):** 파트 바운딩 박스 중심 $\mathbf{c}$에 대해 각 노드 위치:

$$\mathbf{x}' = \mathbf{c} + \begin{pmatrix} 1+\varepsilon_x & 0 & 0 \\ 0 & 1+\varepsilon_y & 0 \\ 0 & 0 & 1+\varepsilon_z \end{pmatrix} (\mathbf{x} - \mathbf{c})$$

초기 응력 (줄이면 압축 · 늘리면 인장):

$$\sigma_{xx} = (\lambda + 2\mu)\varepsilon_x + \lambda(\varepsilon_y + \varepsilon_z)$$

**`strain_mode: true`** 는 적은 `eps_x/y/z` 를 그대로 `*INITIAL_STRAIN_SOLID` 로 적습니다(2026-12-27 — 이 전 판은 부호를 뒤집어 적었습니다). LS-DYNA 는 이 카드를 **후처리에만** 씁니다(Vol_I 28-73 「are used for
post-processing only」). 재질 모델이 이 변형률로 응력을 셈하지 않으므로 눌린 응력이 필요하면 `strain_mode` 를 빼고 E · nu 를 주십시오.

**방법 2 (swelling):** 노드를 이동하지 않고 LS-DYNA 열팽창 카드를 삽입합니다.
- `*MAT_ADD_THERMAL_EXPANSION` (PID = 그 파트, LCID = 0, MULT = `swelling` 값 그대로) — 이 카드의 첫 칸은 PID 입니다(Vol_II 2-139).
  2026-12-23 전에는 재질 번호를 적어, PID 와 MID 가 다른 덱에서 다른 파트에(그 번호의 파트가 없으면 아무 데도) 걸렸습니다(종료 코드 0). 회귀
  `test_added_card_fields.py`
- `*DEFINE_CURVE` 와 `*LOAD_THERMAL_VARIABLE_NODE` — 해당 파트의 절점 온도를 0 에서 1 로 올립니다(2026-12-23 · 사용자 결정). 팽창은 온도가 **바뀐**
  만큼만 생기므로(탄성 변형률 속도 = 전체 − α · dT/dt, Vol_II 2-140) 이 하중이 있어야 부풉니다.
- `swelling` 은 축마다 늘어나는 비율입니다. `0.03` 이면 길이가 3 % 늘고 부피로는 약 9.3 % 늡니다.

온도를 올리는 시간은 맨 위 키 `swelling_time` 입니다(덱의 시간 단위). 적지 않으면 해석 끝 시간(`relax.endtime` · `*CONTROL_TERMINATION` 의 ENDTIM,
인클루드까지)을 씁니다. 그 뒤로는 해석이 끝날 때까지 1 을 지킵니다. 해석 끝 시간보다 길게 적으면 다 오르기 전에 해석이 끝나므로 `[WARN]` 이 어디까지
오르는지 말합니다. `relax` 를 함께 켠 덱에서는 이완 단계가 아니라 본 해석에서 온도가 오릅니다.

> **온도 하중을 쓰지 않는 때** — 아래 넷이면 예전 카드(`*INITIAL_TEMPERATURE_NODE`, T=1.0)를 그대로 쓰고 `[WARN]` 한 줄로 까닭을 말합니다. 구조
> 해석은 그 카드를 읽지 않으므로(Vol_I 28-115) 그 덱은 그대로는 부풀지 않습니다.
> - `swelling_time` 도 해석 끝 시간도 없다. ENDTIM 을 매개변수(`&이름`)로 적은 덱도 그 값을 읽지 않으므로 `swelling_time` 을 적습니다.
> - 덱(인클루드까지)의 온도 하중이 부딪힌다 — 부풀 절점에 이미 걸려 있거나 종류가 다르다. 종류 4(`*LOAD_THERMAL_VARIABLE` · `_NODE`)끼리만 함께 쓸 수 있습니다(Vol_I 33-151).
>   다른 파트의 절점에만 건 하중은 그대로 두고 함께 씁니다(2026-12-26 — 이 전 판은 온도 하중이 하나라도 있으면 거절해 부풀지 않는 덱을 냈습니다). 요소로 거는 꼴
>   (`_SHELL` 등)이나 풀 수 없는 세트는 걸리는 절점을 모르므로 부딪힌다고 봅니다.
> - `*CONTROL_SOLUTION` 이 열 해석(SOLN 1 · 2)이다 — 온도는 그 해석이 정한다. SOLN 을 매개변수로 적어 읽지 못할 때도 같습니다.
> - 덱의 곡선 · 표 · 함수 번호가 이미 정수 상한(2147483647)이라 새 곡선 번호를 낼 수 없다.
>
> **이 전 판의 산출** — 늘 `*INITIAL_TEMPERATURE_NODE` 만 써서 구조 해석에서 부풀지 않았습니다(종료 코드 0). `swelling` 으로 만든 옛 덱은 다시
> 만드십시오. 온도 하중을 손으로 더해 쓰던 덱은 그 카드를 `squeeze` 앞의 덱에 두거나 빼십시오. 새 판의 카드와 두 벌이 되면 온도가 겹칩니다.
> 회귀 `test_squeeze_swelling_load.py`. 이 박스에는 LS-DYNA 라이선스가 없어 카드의 꼴은 매뉴얼로 확인했고, 솔버로 부푸는 양을 재지는 못했습니다.

swelling 파트는 dynain에 포함되지 않습니다.

### 출력
- `<prefix>.k`: 압축된 메시 + 열팽창 카드 (swelling 파트) + dynain `*INCLUDE` — 칸 폭은 입력 덱의 `*KEYWORD` 선언을 따르고 번호가 그
  칸에 안 들어가면 쓰지 않는다([§3.1(n)](#31-yaml-공통-규칙-모든-op))
- `<prefix>.dynain`: `*INITIAL_STRESS_SOLID` (eps 파트만)

접두어 끝의 `.k` 는 떼고 씁니다(`out.k` 를 줘도 `out.k`·`out.dynain`).

입력 덱에 초기 응력 카드가 이미 있으면 같은 요소에 카드가 두 벌이 됩니다 — 덱은 그대로 쓰고 경고 한 줄로 알립니다(2026-12-23 ·
[§39](#39-assemble--통합-어셈블리) 의 「초기 응력이 이미 있는 덱」).

> **빈 메시는 거절합니다**(2026-11-21 · 이 명령줄 꼴). `<mesh.k>` 에서 절점이나 요소(솔리드 · 셸)를 하나도 읽지 못하면 종료 코드 1 로 멈추고
> `.k` · `.dynain` 을 쓰지 않습니다(이미 있던 산출도 그대로 둡니다). 이 꼴은 `*INCLUDE` 를 따라가지 않으므로 주 덱이 `*INCLUDE` 뿐이면 여기에
> 걸리고, 까닭 글이 `*INCLUDE` 장수와 첫 이름을 말합니다 — 닫힘을 펼친 한 파일을 주십시오. 셸뿐인 덱은 이 거절에 걸리지 않습니다(아래
> 솔리드 규칙이 따로 멈춥니다). 고치기 전 판은 같은
> 덱에 종료 코드 0 으로 `Part 1 not found in mesh, skipping` 경고 하나와 메시 없는 `.k` · 요소 0 인 `.dynain` 을 썼습니다.

> **squeeze 는 솔리드만입니다**(2026-12-03). `parts` 의 파트(덱에 있는 것)에 솔리드 요소가 하나도 없으면(셸 · 두께 셸뿐) 아무 파일도 쓰지
> 않고 종료 코드 1 입니다 — `[ERROR] [squeeze] squeeze 는 솔리드만 — PID <n> 에 솔리드 요소가 없다(셸 <a> · 두께 셸 <b>) — …`. 걸린
> 파트를 모두 한 번에 말합니다. `swelling` 파트도 같습니다. 덱에 없는 파트 번호가 하나라도 있으면 종료 코드 1 이고 아무 파일도 쓰지 않습니다
> (2026-12-22 — 이 전 판은 `Part 9 not found in mesh, skipping` 경고 뒤 종료 코드 0). `assemble` 의 `type: squeeze` 도
> 같은 규칙입니다([§39.2](#392-squeeze-assemble-내)). 고치기 전 판은 셸 · 두께 셸 번호에 `*INITIAL_STRESS_SOLID` 를 종료 코드 0 으로 썼습니다.
>
> **솔리드와 셸이 섞인 파트**(2026-12-03 · 사용자 결정 「솔리드만 쓰고 경고」): 솔리드가 하나라도 있으면 그 파트의 **솔리드 요소에만**
> 초기 응력(`strain_mode` 면 `*INITIAL_STRAIN_SOLID`)을 쓰고, 뛴 요소 수를 경고 한 줄로 말합니다 — `[WARN] [squeeze] PID <n> 은 솔리드와
> 셸이 섞였다 — 솔리드 <a> 개에만 초기 응력을 쓰고 셸 <b> 개 · 두께 셸 <c> 개는 뛰었다`(종료 코드 0). 절점 이동(압축)은 그 파트의 절점
> 전부 그대로입니다(셸이 솔리드와 절점을 나누면 따로 움직일 수 없다). `swelling` 파트는 초기 응력을 쓰지 않아 해당이 없습니다.
> `assemble` 의 `type: squeeze` 도 같습니다. 고치기 전 판은 섞인 파트의 셸 · 두께 셸 번호에도 `*INITIAL_STRESS_SOLID` 를 썼습니다.
> 예제 `examples/replace_test/assemble_tshell_test.yaml` 은 이제 그 덱의 솔리드 파트(PID 3)를 누릅니다 — 예전 예제는 두께 셸 파트(PID 1)와
> 셸 파트(PID 2)를 눌러 위 규칙(솔리드만) 뒤로는 종료 코드 1 이었습니다.

> **인클루드 절점(2026-12-19 · 검토 결정 Q1 · Q4)**: 단독 squeeze 는 주 덱만 읽고 씁니다 — 대상 요소의 절점이 인클루드에 정의돼 있으면
> `` squeeze: 옮길 절점 N 개가 인클루드 「f」 안에 정의돼 있다 … ``, 어디에서도 못 찾으면(못 찾은 인클루드 · `*INCLUDE_TRANSFORM` · 폭이 다른
> 파일 안) `` squeeze: 대상 요소가 정의되지 않은 절점 N 개를 가리킨다(첫째 절점 … · 요소 …) — <까닭> — 옮길 자리를 짐작하지 않는다 ``, 주 덱과
> 인클루드에 겹치면 §39 의 겹친 번호 글로 종료 코드 1 · 출력 없음입니다. 예전엔 찾은 절점만 눌러 파트가 찢긴 덱을 종료 코드 0 으로 냈습니다.

---

## 8. generate / generate-var — 메시 생성

### generate — 예제 메시 생성

호출형태는 두 가지입니다(help `Usage:`).

```bash
KooRemapper generate [options] <type> <output_prefix>
KooRemapper generate box <config.yaml>

Types: teardrop, arc, scurve, helix, torus, twist, bendtwist,
       wave, bulge, taper, waterdrop

Options:
  --dim-i <n>   I 방향 요소 수 (기본 10)
  --dim-j <n>   J 방향 요소 수 (기본 5)
  --dim-k <n>   K 방향 요소 수 (기본 5)
```

테스트 및 데모용 다양한 기하학적 형상 HEX8 메시 생성. 형 모드는 네 파일을 쓴다 — `<접두>_bent.k`(굽은 HEX8) · `_flat.k`(평판 HEX8) ·
`_flat_fine.k`(두 배 촘촘한 평판) · `_flat_tet.k`(평판의 칸마다 사면체 다섯 — TET4).
★`_flat_tet.k` 는 **칸마다 나눔의 방향을 번갈아** 이웃 칸과 맞물린다(2026-12-04 · 사용자 결정 「칸마다 방향을 번갈아」). 예전엔 칸마다 같은
다섯 사면체 나눔(모서리 사면체 0 · 2 · 5 · 7 + 가운데 1-3-4-6)이라 맞닿은 사각 면을 이웃 칸과 다른 대각선으로 나눠 **틈 난 덱**이었다(안쪽
면이 한 번만 쓰인다 — 저장소 `wd_flat_tet.k` 는 한 번 쓰인 면 9600 가운데 겉면이 아닌 것 7320). tetremesh 의 꼭짓점 고리 패치가 그 틈을
건너 꼬집히고 TetGen 이 자기 교차로 실패했다([§43.8](#438-tetremesh--tet4-로컬-재메시)). 이제 (i+j+k) 가 홀수인 칸은 거울에 비춘 나눔(모서리
1 · 3 · 4 · 6 + 가운데 0-2-5-7)을 쓴다 — 사면체 수는 그대로 칸마다 다섯 · 안쪽 면은 모두 두 사면체가 나눠 쓴다 · 부피 = 상자. 다른 세 파일은
바이트 그대로다(머리의 `$ Date` 줄만 다르다). 저장소의 generate 산출 덱 일곱(`wd_flat_tet.k` · `arc30_flat_tet.k` · `examples/arc30` ·
`examples/assemble/box` · `examples/foldable_display` · `test_data` 둘)도 다시 지었다(회귀 `test_generate_tet_conform.py`).
같은 나눔을 쓰던 저장소 스크립트 `tests/integration/gen_tet4_bending.py` 도 2026-12-05 부터 칸의 짝 · 홀로 번갈아 짓는다 — 그 산출
`tests/integration/3pt_bending_tet4.k` 와 거기에 matswap(`matswap_rubber.yaml`)을 건 `3pt_bending_rubber.k` 를 다시 지었다(요소 줄만 바뀌었다 ·
한 번 쓰인 면 960 가운데 보 겉면이 아니던 624 → 0 · 회귀 G-3). 솔버로는 재지 못했다(라이선스 만료).
다시 지은 덱을 입력으로 쓴 산출 아홉 — implicit 산출 `tests/integration/rubber_static_lv1 ~ 8/input.k` 와 map 산출
`examples/foldable_display/foldable_mapped_tet.k` — 은 2026-12-11 에 요소 블록만 새 `3pt_bending_rubber.k` · `foldable_flat_tet.k` 의 블록으로
갈아 끼웠다(그 밖 줄은 바이트 그대로 · 두 op 은 요소 줄을 옮기기만 해 지금 판으로 다시 돌린 산출의 요소 블록과 같다 · 겉면이 아니던 한 번 쓰인 면
624 · 42900 → 0 · 회귀 G-3).
`box` 하위명령은 YAML 로 직육면체 메시를 만듭니다 — 키는 **`output`(필수)**, `lx/ly/lz`, `nx/ny/nz`, `rho/E/nu`, `mid/secid/pid`, `part_title` 입니다.

```yaml
output: box.k          # 필수 — 없으면 '[ERROR] [box] output not specified' 로 종료 코드 1
lx: 20.0
ly: 10.0
lz: 2.0
nx: 10
ny: 5
nz: 2
rho: 7.85e-9
E: 210000.0
nu: 0.3
mid: 1
secid: 1
pid: 1
part_title: PLATE
```

> **`output` 은 필수입니다.** 예전 판의 키 목록에는 `output` 이 빠져 있어, 그대로 복사하면
> `[ERROR] [box] output not specified` 로 **종료 코드 1** 이 납니다(실행해 확인).
> `output` 의 상대 경로는 [§3.1(a)](#31-yaml-공통-규칙-모든-op) 대로 **그 YAML 파일이 있는 폴더** 기준입니다.

### generate-var — 변밀도 메시 생성

호출형태는 positional 입니다(`--ref`, `--no-scale` 는 옵션).

```bash
KooRemapper generate-var [options] <config.yaml> <output.k>

Options:
  --ref <file>   스케일링용 참조 평면 메시
  --no-scale     참조로 스케일하지 않고 YAML 길이를 그대로 사용
```

#### YAML 설정 (평면 타입, `type: flat`)

스키마는 `variable_density` + `elements_j/k` 구조입니다(존별 `length`/`num_elements`).
**존 이름은 아래 5개로 고정**되어 있고, `reference` 로 J·K 방향 치수를 주지 않으면 그 두 방향이 1.0 으로 떨어집니다.

```yaml
type: flat                     # 생략 시 기본 flat
reference:
  dimensions:                  # J·K 방향 실제 치수 (없으면 둘 다 1.0 이 된다)
    length_i: 100.0
    length_j: 10.0
    length_k: 2.0
  # flat_mesh: "ref_flat.k"    # 참조 메시로 자동 스케일할 때 — 이 YAML 의 폴더 기준 (--no-scale 이면 무시)
elements_j: 5                  # J 방향 요소 수
elements_k: 2                  # K 방향 요소 수
variable_density:              # 존 이름 고정 5개
  zone1_dense_start:
    length: 10.0
    num_elements: 10
  zone2_increasing:
    length: 20.0
    num_elements: 8
  zone3_sparse:
    length: 40.0
    num_elements: 8
  zone4_decreasing:
    length: 20.0
    num_elements: 8
  zone5_dense_end:
    length: 10.0
    num_elements: 10
```

실행 결과(확인): `KooRemapper generate-var var.yaml var.k` → 810 노드 / 440 요소, 바운딩 박스 `100 × 10 × 2`.

> **예전 판 예제는 퇴화 메시를 만들었습니다.** `reference.dimensions` 없이 `zone1` 만 적은 예제를 그대로 돌리면
> 종료 코드는 0 이지만 바운딩 박스가 `10 × 1 × 1` 인 (J·K 방향 치수가 1.0 으로 떨어진) 메시가 나옵니다.
> `elements_j: 50`·`elements_k: 10` 까지 그대로 쓰면 두께 1.0 을 10층으로 쪼갠 25,000 요소짜리 납작한 메시가 됩니다.
>
> **존 이름은 `zone1_dense_start`·`zone2_increasing`·`zone3_sparse`·`zone4_decreasing`·`zone5_dense_end` 5개로 고정**입니다
> (다른 이름은 읽히지 않습니다). 전부 채울 필요는 없지만, 쓰려면 이 이름이어야 합니다.

#### YAML 설정 (곡선 타입, `type: curved`)

중심선 좌표(`centerline_points`)를 보간해 단면을 스윕합니다.

```yaml
type: curved
reference:
  flat_mesh: "ref_flat.k"      # 스케일용(선택) — 이 YAML 의 폴더 기준
centerline_points:
  - [0, 0]
  - [50, 0]
  - [100, 50]
  - [150, 50]
interpolation: catmull_rom     # linear | catmull_rom | bspline
cross_section:                 # 참조가 없을 때만
  width: 10.0
  thickness: 2.0
elements_along_curve: 100
elements_j: 20
elements_k: 5
```

> **v1.8.0 정정**: 구버전 정본이 보이던 `zones:`(id/nx/ny/nz/x_min/x_max…) 형식은 v1.8.0 바이너리가 파싱하는 스키마와 다릅니다. help 기준은 위 `variable_density`/`centerline_points` 구조입니다(zones 형식 병행 지원 여부는 확인 필요).
>
> **출력 내용**: `generate-var` 가 쓰는 K파일은 `*NODE` + `*ELEMENT_SOLID` + `*END` 뿐입니다 —
> `*PART`·`*SECTION`·`*MAT` 카드는 들어가지 않으므로(확인), 해석에 쓰려면 파트·재질 카드를 따로 붙여야 합니다.
> `KooRemapper info` 는 요소가 적은 파트 번호를 세어 `Parts: 1` 로 적고 `*PART` 카드가 없다고 말합니다(2026-12-26 — 이 전 판은 `*PART` 카드를 세어 `Parts: 0` 이었다).

---

## 9. unfold — 굽힘 메시 전개

### 용도
굽힘(bent) 구조화 HEX8 메시로부터 **평면(flat) 전개 메시**를 생성합니다.
`map` 명령의 역방향 연산으로, 굽힘 구조화 메시의 호 길이(arc-length) 매개변수화를 사용하여
평면 형상을 복원합니다.

### 사용법

```bash
KooRemapper.exe unfold <bent_mesh.k> <output_flat.k>
```

### 파라미터


**표 9-1. unfold 인자 — 입력 굽힘 메시와 출력 평면 메시.**

| 파라미터 | 설명 |
|----------|------|
| `bent_mesh.k` | 굽힘 구조화 HEX8 메시 (입력) |
| `output_flat.k` | 전개된 평면 메시 (출력) |

### 동작 원리

1. 입력 메시의 구조화 격자 차원(I, J, K) 자동 감지
2. 각 축 방향으로 호 길이(arc-length) 계산
3. 호 길이를 기반으로 평면 좌표 재매핑

### 출력

- `output_flat.k`: 전개된 평면 메시 — 굽힌 덱의 두께 셸(`*ELEMENT_TSHELL`) 칸은 펼친 덱에서도 `*ELEMENT_TSHELL` 이다(2026-11-08 전엔
  원본 없는 메시 쓰기가 `*ELEMENT_SOLID` 로 써서 두께 셸이 솔리드가 됐다 · 회귀 `test_kfilewriter_blocks.py` B-3). 두께 셸은 제 절점
  차례(아랫면 n1-4 · 윗면 n5-8 — 두께 방향)를 지킨다. 2026-11-22 전엔 격자 차례로 새로 매겨 두께 방향이 x · y 인 두께 셸이 격자 k 축으로
  두께를 가졌고(1.0 · 2.0 → 0.25) 아랫면 · 윗면이 뒤바뀌었다(회귀 `test_unfold_tshell_axis.py`). 솔리드는 예전처럼 격자 차례다. 산출 첫 줄이 굽힌
  덱의 칸 폭을 선언한다(`*KEYWORD` · `*KEYWORD I10=Y` · `*KEYWORD LONG=Y` — 2026-11-21 전엔 늘 맨 `*KEYWORD` 아래 8칸이었다 ·
  [§3.1(n)](#31-yaml-공통-규칙-모든-op))
- 콘솔: 격자 차원(I, J, K) 및 평면 길이(I=호 길이, J, K) 출력

### 주의사항
- 입력 메시는 반드시 **규칙적 HEX8 구조화 메시**여야 합니다
- 비구조화 메시에는 사용할 수 없습니다
- **20 절점 2차 솔리드**(ELFORM 23 파트의 맨 카드 · `_H20` 변형)는 펼친 뒤 **모서리 가운데에 중간절점을 다시 둡니다**(2026-12-04 · 사용자
  결정 「권고 없던 셋 — 셋 다 짓는다」) — 펼친 메시는 격자 절점(코너)만 지으므로, 굽은 요소의 모서리(코너 번호 짝) → 중간절점 번호로 펼친
  요소의 코너 차례에 맞춰 N9-N20(convert hex20 과 같은 모서리 차례)을 다시 매기고 그 절점을 펼친 두 코너의 가운데에 놓습니다(같은 번호 —
  이웃 요소와 나눈 중간절점은 같은 자리). 굽은 덱에서 휘어 있던 모서리도 펼친 뒤에는 곧은 모서리의 가운데입니다. 모서리에 놓이지 않는
  절점이 있는 2차(27 · 64 절점 …)는 「중간절점 목록이 없다」 · rc 1 · 산출 없음. 같은 날 앞 판은 20 절점도 거절했고(「2차 · 두께 셸 기존
  결함」), 그 앞은 맨 카드를 코너 여덟의 한 줄 카드로 써 rc 0 이었습니다. 회귀 `test_second_order_tshell_ops.py` U-1 · U-2
- 격자 번호 (i,j,k) 와 요소의 절점 순서는 **맞닿은 면**만으로 정한다(2026-11-21) — 심하게 감기거나 바짝 접힌 덱도 요소 · 절점을
  그대로 펼친다. 면이 한 블록으로 닫히지 않는 메시는 어림하지 않고 거절한다 — 「Grid indexing failed: element B sits at (…) but
  its neighbour A places it at (…) -- the faces do not close as one structured block」 · 떨어진 덩어리가 있으면 「Element N was
  not indexed」 · rc 1 · 산출 없음. `map` 의 굽은 기준으로 넣어도 같은 글로 거절한다.
  - 전에는 이웃 요소의 중심 방향으로 어림했다. 2026-11-20 전엔 접힌 자리에서 두 요소가 같은 칸에 놓여 겹친 만큼 요소를 빼고 rc 0
    으로 썼고(100 요소 덱이 53 요소로), 11-20 에는 그런 덱을 거절했다(「… elements share an (i,j,k) slot」 — 이 검사는 뒤를 받치는
    관문으로 남아 있다). `generate` 가 지은 덱도 그랬다(helix 20×5×3 · wave 10×10×2) — 이제 펼쳐진다.
  - **2026-11-21 전에 펼친 덱은 다시 펼쳐야 할 수 있다** — 색인이 멀쩡해도 바짝 접힌 자리에서 요소의 절점 순서를 잘못 어림해,
    rc 0 인데 원본에 없던 절점 묶음을 가진 요소가 나갔다(`examples/teardrop/teardrop_bent.k` 250 요소 가운데 15 · 새 절점 5 ·
    `generate` teardrop 기본 크기 13 · scurve 20×5×3 80). 요소 수는 맞아서 눈에 띄지 않는다. 독립된 평판 덱으로 돌린 `map` 산출은
    바뀌지 않는다(굽은 기준을 절점 격자로 읽는다) — 바뀌는 것은 `unfold` 산출과 그것을 평판으로 쓴 `map` 이다.
  - **틈(안쪽 균열 — 맞닿은 면의 절점을 따로 둔 자리)이 있는 덱은 `unfold` 가 거절한다**(2026-11-21) — 「Failed to order element nodes: elements
    A and B are neighbours along i in the grid but share no face」 · rc 1 · 산출 없음. 펼친 덱은 격자점마다 절점 하나로 쓰므로 틈이 붙어 나가기
    때문이다(전에는 rc 0 으로 붙여 썼다 — 256 절점 덱이 252 절점으로 · 경고 없음). `map` 의 굽은 기준으로는 받는다 — 굽은 기준을 격자점마다 절점
    하나로 읽으니 틈을 붙인 메시와 같은 기준이고, 산출 좌표도 붙인 덱을 기준으로 한 것과 같다(틈의 한쪽 절점만 읽는다 — 벌어진 틈에서 다른 쪽
    절점의 좌표는 쓰이지 않는다). 회귀 S-1 · S-2.
  - 회귀 `test_unfold_element_loss.py` · 단위 시험 `GridIndexer_*`

---

## 10. strain — 변형률 계산

### 용도
**기준 형상(reference)**과 **변형 형상(deformed)** 메시 쌍 간의 변형률을 계산하여
CSV 파일로 출력합니다.

### 사용법

```bash
KooRemapper.exe strain <ref_mesh.k> <def_mesh.k> <output.csv> [--type engineering|green|log]
```

### 파라미터


**표 10-1. strain 인자 — 기준·변형 메시, 출력 CSV, 변형률 유형 옵션.**

| 파라미터 | 설명 | 기본값 |
|----------|------|--------|
| `ref_mesh.k` | 기준 형상 메시 (입력) | — |
| `def_mesh.k` | 변형 형상 메시 (입력) | — |
| `output.csv` | 변형률 결과 CSV (출력) | — |
| `--type` | 변형률 계산 방식 | `engineering` |

> **빈 메시는 거절합니다**(2026-11-21). 두 메시 가운데 하나라도 절점이나 요소(솔리드 · 셸)를 하나도 읽지 못하면 종료 코드 1 로 멈추고 CSV 를
> 쓰지 않습니다(이미 있던 CSV 도 그대로 둡니다). 이 명령은 `*INCLUDE` 를 따라가지 않으므로 주 덱이 `*INCLUDE` 뿐이면 여기에 걸립니다 — 까닭
> 글이 그 덱의 이름과 `*INCLUDE` 장수 · 첫 이름을 말합니다. 인클루드 닫힘을 펼친 한 파일을 주십시오. 고치기 전 판은 같은 덱에 종료 코드 0 으로
> 머리 한 줄뿐인 CSV 를 썼습니다(회귀 `test_include_only_main.py`).

### 변형률 유형


**표 10-2. strain 변형률 유형 — engineering·green·log 정의.**

| 유형 | 설명 |
|------|------|
| `engineering` | 공학 변형률 (소변형 가정) |
| `green` | Green-Lagrange 변형률 (대변형, 비선형 항 포함) |
| `log` | 로그 변형률 (진변형률, 대변형) |

### 출력

`output.csv` 는 **헤더 1줄 + 요소당 1줄, 11열** 입니다(확인).

```
ElementID,exx,eyy,ezz,exy,eyz,exz,VonMises,Volumetric,MaxShear,Jacobian
```

**표 10-3. strain 출력 CSV 열 구성 — 11열의 각 열이 담는 값.**

| 열 | 내용 |
|---|---|
| `ElementID` | 요소 ID |
| `exx`·`eyy`·`ezz`·`exy`·`eyz`·`exz` | 변형률 6성분 |
| `VonMises` | 등가(von Mises) 변형률 |
| `Volumetric` | 체적 변형률 |
| `MaxShear` | 최대 전단 변형률 |
| `Jacobian` | 요소 자코비안 |

> **옵션 이름 주의**: `strain` 의 변형률 유형 옵션은 **`--type`** 입니다(`--strain` 은 `[ERROR] Unknown option: --strain`).
> 반대로 `prestress` 는 **`--strain`** 이고 `engineering`/`green` 두 값만 받습니다([§6](#6-prestress--초기-응력변형률-계산)).
> 모르는 값은 `[ERROR] Unknown --type 'xxx' (allowed: engineering, green, log)` 로 종료 코드 1 입니다.

---

## 11. info — 메시 정보

### 용도
LS-DYNA K-파일의 메시 정보를 분석하여 콘솔에 출력합니다.

### 사용법

```bash
KooRemapper.exe info <mesh_file.k>
```

### 출력 정보


> ⚠ **bbox 는 두 기준이 있고, 틀리면 낙하판이 기기 밖에 생긴다.**
>
> `Min bound`/`Max bound`/`Size` 는 **요소가 쓰는 절점**만 본다. `Mesh::calculateBoundingBox()`
> 가 고아 절점을 일부러 빼기 때문이다 — 그래야 `map`·`shellmap` 의 파라메트릭 비율이 하류에서
> 안 틀어진다.
>
> 현장 사고(2026-10-10 보고) — Q8 Close 덱에서 **기기 두께가 14.55 mm 인데 bbox 가 67.50 mm**
> 로 나와 낙하판이 기기에서 **53 mm 밖**에 생겼고 충돌이 아예 없었다. 고아 절점 118,568개가
> 원인이었다. ★그 67.50 은 **이 도구가 낸 값이 아니다** — 하류가 `*NODE` 에서 직접 뽑은
> 값이었다. 즉 이 도구는 함정을 피하는데 **그 사실을 말하지 않아서** 자기 bbox 를 계산하는
> 하류가 그대로 빠졌다. 그래서 지금은 기준을 적고, 고아가 있으면 **두 값과 차이를 보인다.**

**표 11-1. info 출력 항목 — 노드·요소·파트 수, 바운딩 박스, 검증 결과, 요소 품질.**

| 항목 | 설명 |
|------|------|
| 파일명 | 입력 K-파일 이름 |
| 노드 수 | 전체 노드 개수 |
| 요소 수 | 전체 요소 개수 |
| 파트 수 | 솔리드 · 셸 요소가 쓰는 파트의 수. `modelmeta` 의 `parts` 와 같다(2026-12-26). 요소가 없는 `*PART` 카드는 세지 않고 `[INFO]` 한 줄로 번호를 말하며, `*PART` 카드가 하나도 없는 덱도 그렇게 말한다. 이 전 판은 맨 `*PART` 카드를 세어 `*PART_COMPOSITE` · `*PART_INERTIA` 파트를 빼고 요소 없는 파트를 넣었다 |
| 바운딩 박스 | X/Y/Z 최소~최대 범위 — ★**요소가 쓰는 절점** 기준이다(고아 제외) |
| `bbox basis` | 위 bbox 가 어느 기준인지 적는다(항상 출력) |
| `All-node min/max/size` | `*NODE` **전체** 기준 bbox — **고아 절점이 있을 때만** 출력 |
| `Orphan nodes` | 요소가 쓰지 않는 절점 수와 비율 — 고아가 있을 때만. 2차 솔리드는 중간절점까지 센다(정확). **2차 셸(8 절점 사각 · 6 절점 삼각)의 N5-N8 도 쓰인 절점**이다(2026-12-05 · δ8a N8 — 이 전 판은 리더가 셸 코너만 담아 그 중간절점을 고아로 셌고, 같은 뿌리로 restack · replace 가 셸 중간절점과 겹친 솔리드 절점을 지워 셸 카드가 없는 절점을 가리키는 덱을 종료 코드 0 으로 냈다 · `--strict` 의 「없는 노드를 가리키는 요소」 도 이제 2차 요소의 중간절점까지 본다 · 회귀 `test_second_order_shell_nodes.py`). 절점 칸이 모자란 2차 카드가 있을 때만 **상한**이라고 단다(§45.5a) |
| 크기 | X/Y/Z 방향 길이 |
| 검증 결과 | 메시 유효성 검사 |
| 요소 품질 | Jacobian 최소/최대, 음수 Jacobian 요소 수. **셸(QUAD4)은 제외한다** — 체적 야코비안이 정의되지 않는다. 셸만 있는 덱은 `Jacobian: 해당 없음` 으로 적고 숫자를 내지 않는다. 2차 솔리드는 **코너로 잰다**(TET10 · 20/27/64절점 육면체 — 2026-10-17). **기하를 믿을 수 없는 2차 솔리드(ELFORM 25~28 · 칸이 모자란 카드)만 같은 까닭으로 뺀다**(§45.5a). (2026-10-02 이전에는 셸을 HEX8 로 읽어 0.0 을 돌려주고 그것을 `<= 0` 으로 세어 셸 덱이 전부 '음수 야코비안' 으로 나왔다 — 그 노이즈가 진짜 솔리드 결함을 가렸다.) |


### `--strict` — LS-DYNA 가 키워드 단계에서 멈출 것을 rc=1 로

`--strict` 를 주면 **미정의 참조 · 망가진 카드 · 없는 노드를 가리키는 요소** 중 하나라도 단정할 수
있을 때 rc=1 로 끝낸다. 플래그가 없으면 rc 는 언제나 0 이다(상위 파이프라인과의 계약).

**의심(`손상이 의심되는 카드`)은 경고로만 알린다** — 표기로만 알아본 것이라 단정하지 않고 `--strict` 도 실패시키지 않는다.
접촉 카드에서 두 꼴을 본다. ① Card 3 자리(전부 실수 칸)에 정수만 — 선택 카드 Card A 가 밀려 올라온 손상(옛 `contact modify`).
② Card 3 의 SFSA 칸이 정수 `0` · SFSAT 칸이 정수 `2`(2026-10-24) — 10-23 전 optimize 가 `_ID` 접촉의 Card 3 을 Card A 로 알고
SOFT · SBOPT 를 쓴 흔적이다(SFSA 0 = 기본 1.0 이라 준 배율이 지워지고, SFSAT 2 는 SURFA 셸 접촉 두께를 두 배로 한다).
파트 카드에서 둘을 본다 — `*PART` 의 TMID 가 가리키는 열 재질이 없다(2026-11-22 · 열 · 열-구조 연성 해석에만 필요하다 — 아래 「철자 · TMID
참조」) · 파트의 요소와 섹션 카드의 갈래가 다르다(2026-12-28 — 아래 「요소의 갈래와 섹션 카드의 갈래」).
열팽창 카드에서 하나를 본다 — `*MAT_ADD_THERMAL_EXPANSION` 의 첫 칸에 MID, LCID 0, MULT 1.0 이 있고 계수가 다음 줄에 있다(2026-12-26). 2026-12-23 전의 `merge` 가 쓴
꼴이다. LS-DYNA 는 첫 칸을 PID 로, MULT 1.0 을 계수로 읽는다(Vol_II 2-139). 그 줄이 고칠 칸을 말한다. 회귀 `tools/regress/test_merge_materials.py`.

**파트 번호를 두 번 정의했나도 본다(2026-12-25).** `*PART` · `*PART_COMPOSITE` 계열을 통틀어 같은 PID 를 카드 둘이 정의하면 SECID · MID 겹침과 같은
망가진 카드다(`--strict` 면 rc=1). 앱이 새 부품에 이미 쓰인 번호를 다시 준 덱이 그렇다.

**옵션 꼴 파트의 섹션 · 재질도 본다(2026-12-26).** `*PART_CONTACT` · `_INERTIA` · `_PRINT` … 의 Card 2(SECID · MID)와 `*PART_COMPOSITE` 의 층마다 적은
MID 가 덱과 인클루드에 없으면 `*PART` 와 같은 미정의 참조다(`--strict` 면 rc=1) — `line 41 *PART_CONTACT: 섹션 1 이 정의되지 않았습니다`. 이 전 판은 그 카드를
「검사하지 않은 자리」 로 세기만 해, 앞 판의 matswap 이 옵션 꼴 파트의 섹션 · 재질을 지운 덱도 「참조 무결성 OK」 · rc 0 이었다. 옵션 카드의 수(마찰 · 질량 ·
관성)를 번호로 읽지 않는다. 실사용 · 예제 덱 1,059 장에서 `--strict` 결과가 바뀐 덱 0. 회귀 `tools/regress/test_element_part_references.py`.
번호를 `&변수` · `<식>` 으로 적은 재질 · 섹션 · 열 재질도 `*PARAMETER` 의 값으로 정의로 센다(2026-12-28 — 이 전 판은 그 재질을 쓰는 파트를 「재질 1 이 정의되지 않았습니다」 라며
`--strict` 에서 rc 1 로 막았다). 값이 다른 번호면 그대로 말한다. 회귀 `test_info_parameter_ids.py`.

번호나 자리를 `&변수` · `<식>` 으로 적은 `*NODE` · `*ELEMENT_*` 줄도 덱과 인클루드의 `*PARAMETER` 값으로 읽는다(2026-12-28). 이 전 판은 그 절점 · 요소를 잃어 멀쩡한 덱을
「없는 노드를 가리키는 요소」 라며 rc 1 로 막았고, `modelmeta` · `decktables` · `surfview` · `surfmesh` · `section` · `stackdiagram` 은 그 절점 · 요소가 빠진 답을 rc 0 으로 냈다.
값을 하나로 정할 수 없는 줄은 읽지 않고 첫 줄을 `[WARN]` 으로 말한다. 회귀 `test_read_parameter_ids.py`.

덱을 고쳐 쓰는 명령도 같은 값으로 읽는다. 고치지 않은 줄은 산출에서 덱의 글자(`&변수`) 그대로이고, 고친 줄 · 새 줄은 값으로 적는다(`tetremesh` · `meshfix` 는 모두 값으로 적는다).
`*PARAMETER` 를 지운 산출처럼 정의가 남지 않으면 그 줄도 값으로 남긴다. 이 전 판은 자리를 0 으로 · 파트를 0 번으로 읽어 `refine` · `split` · `disconnect` · `merge` · `bend` · `squeeze` ·
`stackwrap` · `cnrb2spring` · `cleanup-nodes` · `pressmap` · `cclip` · `extract-surface` 가 rc 0 으로 다른 덱을 냈다. 그 꼴의 덱으로 만든 산출은 다시 만든다. 회귀
`test_edit_parameter_ids.py`.

**케이스마다 따로 읽는 카드는 겹침이 아니다(2026-12-26).** `*CASE_BEGIN_n` ~ `*CASE_END_n` 안의 카드와 키워드 줄 끝에 `CID = n` 을 붙인 카드는 그 케이스에서만 읽힌다(Vol_I 7-1 ~
7-4). 서로 다른 케이스에서만 읽히는 두 정의는 파트 · 섹션 · 재질 · 세트 · 절점 · 요소 어느 번호든 겹침으로 보지 않는다. 케이스 밖의 카드와 케이스 안의 카드, 한 케이스 안의 두 카드는
예전처럼 겹침이다. 인클루드 안의 카드는 그 `*INCLUDE` 가 읽히는 케이스를 따른다. 이 전 판은 케이스마다 재질을 바꾼 덱을 `--strict` 에서 rc=1 로 막았다. `modelmeta` 도 그런 PID 를
`duplicate_parts` 에 넣지 않고, 그 파트의 제목 · 재질 · 섹션이 뒤에 적힌 정의의 것이라고 콘솔에 말한다. `*INCLUDE` 줄에 붙인 `CID = n` 은 그 파일의 모든 카드에 건다. 회귀
`tools/regress/test_case_scope.py`.

**절점 · 요소 번호를 두 번 정의했나도 본다(2026-11-08).** 주 덱과 인클루드 닫힘을 통틀어 **같은 종류** 안에서 번호가 겹치면
SECID · MID 겹침처럼 **망가진 카드**다(`--strict` 면 rc=1) — 종류는 절점(`*NODE` · 스칼라 절점) · 솔리드 · 셸 · 티쉘 · 보 족
(`*ELEMENT_BEAM` · `_DISCRETE` · `_SEATBELT` · `_PLOTEL` — null beam 때문에 서로 달라야 한다). 겹친 블록과 처음 정의한 블록의 짝마다
한 건으로, 개수와 번호 범위를 적는다 — `line 300 *NODE: 절점 ID 1 가 line 17(주 덱) 과 겹칩니다 — 이 블록에서 겹친 절점 198개(1~198)`.
리더는 겹친 번호를 **뒤 정의 하나로** 읽으므로 위 `Nodes` · `Elements` 는 그것을 뺀 수이고, 그렇다고 한 줄 더 적는다.
족을 건넌 같은 요소 번호(셸 1 · 솔리드 1)는 LS-DYNA 가 족마다 번호를 따로 두어 받으므로 **단정하지 않는 알림**(`알림 line N …` · rc ·
`--strict` 와 무관)이다 — 이 도구의 리더는 그 둘도 한 표로 합친다. 그래서 덱을 쓰는 op 은 리더가 잃은 요소가 있는 덱을 거절하고,
modelmeta 는 잃은 수(`model.element_id_collisions`)와 요소가 다 빠진 파트 수(`model.parts_missing`), 파트 카드 둘 이상이 정의한 PID(`model.duplicate_parts`)를 싣는다(2026-11-17 · DF-14 —
회귀 `tools/regress/test_eid_collision_ops.py`). **2026-12-23 부터 assemble 과 그 길을 쓰는 단독 op(refine · convert · elform · split · offset …),
extract-surface · contact(면을 읽을 때) · meshfix 도 거절한다** — 덱을 읽자마자 `입력 덱의 요소 번호가 겹쳐 리더가 앞 정의 N개를 잃었다(잃은 요소의 PID …)
— 이대로 고치면 그 요소가 산출 덱에서 빠진다 …` 로 종료 코드 1(산출 없음). 이 전 판은 그 길에서만 거절이 빠져, 셸 1 과 솔리드 1 이 있는 덱의 refine 이
솔리드를 지운 덱을 종료 코드 0 으로 냈다. **절점 칸이 모자란 요소 카드**(솔리드 여덟 · 셸 넷이 안 되는 줄)도 같은 날부터 잃은 요소로 센다 — info · modelmeta 는
`[WARN] 절점 칸이 모자란 요소 카드 N개를 리더가 담지 못했다(첫 요소 E)` 를 내고(종료 코드 그대로) 덱을 쓰는 op 은 거절한다. 예전엔 말없이 버리고 새 요소가 그
번호를 다시 썼다. **두 줄(「EID PID」 와 절점 줄)로 적은 `*ELEMENT_TSHELL`** 도 이 셈에 든다(2026-12-23 · 사용자 결정 「멈추고 말한다」) — 두께 셸의 Card 1 은
한 줄(EID PID N1 … N8)뿐이라 LS-DYNA 도 둘째 줄을 다음 카드로 읽는다. info · modelmeta 의 `[WARN]` 과 거절 글에 `그 가운데 *ELEMENT_TSHELL 을 두 줄(「EID PID」
와 절점 줄)로 적은 것 N개` 가 붙는다. 이 전 판은 그 요소를 말없이 버렸다(종료 코드 0). **assemble 이 `strip` 으로 시작하면 이 거절을 맨 앞에 이어진 strip 들이 끝난 뒤에
판정한다**(2026-12-23) — 셸 1 과 솔리드 1 이 있는 덱에서 `*ELEMENT_SHELL` 을 지우면 솔리드가 다 읽히므로 다음 단계가 돈다. strip 뒤에도 잃은 요소가 있으면
`strip 뒤에 남은 덱의 요소 번호가 겹쳐 …` 로 종료 코드 1(산출 없음)이다. strip 이 첫 단계가 아니면 전처럼 덱을 읽자마자 거절한다. 회귀 `test_strip_then_ops.py` · `tools/regress/test_refine_review_1223.py` ·
`test_refine_layers_segments.py`. 칸이 어긋나 두 읽기(고정폭 · 토큰)가 다른 번호를 내는 절점 줄은
겹침이라 말하지 않고 「검사하지 않은 자리」로 센다. 질량 · 관성처럼 매뉴얼이 「권장」만 하는 족과 줄 수를 모르는 카드는 보지 않는다.
예전엔 리더가 말없이 덮어, 상자(절점 1~198) 위에 번호를 옮기지 않은 battery 덱을 끌어온 덱이 SECID · MID 겹침 둘만 짚혔다.
회귀 `tools/regress/test_info_id_duplicates.py`. 저장소 예제 · 시험 덱 339장에서 `--strict` 결과가 바뀐 덱 0.

**첫 `*END` 뒤의 카드는 보지 않는다(2026-12-23).** LS-DYNA 는 첫 `*END` 에서 읽기를 멈춘다(Vol_I 179654). 참조 · 겹친 번호 · 망가진 카드 —
모든 축이 그 앞만 본다(인클루드 파일은 전부터 그랬다). 예전엔 그 뒤의 카드 때문에 `--strict` 가 rc=1 이었고, 그 뒤에서만 정의한 절점 · 세트를
정의로 쳤다. 말뭉치 894 덱에 첫 `*END` 뒤 키워드가 있는 덱은 0. 회귀 `test_strict_gate.py` F.

**셸 `_DOF` 의 Card 5 빠짐도 망가진 카드다(2026-12-04 · F5).** `*ELEMENT_SHELL_DOF` 는 요소마다 Card 5(NS1-NS4 — 칸 1 · 2 는 빈칸 · Vol_I
*ELEMENT_SHELL Card 5)가 꼭 온다. 정본 카드 걸음이 Card 5 로 보는 줄의 칸 1 · 2 에 0 이 아닌 값이 있거나(다음 요소의 EID · PID — Card 5 가
빠져 다음 요소의 Card 1 이 그 자리에 왔다) 블록이 Card 5 앞에서 끝나면 블록 키워드마다 한 건(수 · 첫 요소)으로 적는다 —
`line N *ELEMENT_SHELL_DOF: 셸 _DOF 의 Card 5(NS1-NS4 — 칸 1 · 2 는 빈칸)가 빠졌다 4건(첫 요소 1) …`. LS-DYNA 는 그 덱에서 다음 요소의 Card 1
을 Card 5 로 읽어 요소가 반으로 줄고 그 절점을 스칼라 절점으로 묶는다. 예전엔 파트 · 절점 참조가 다 있어 보여 지나보냈다(e485f2d9 전의
quad8 · tria6 · 셸 내림이 그 덱을 rc 0 으로 냈다). 칸 1 · 2 의 `0` · 콤마 Card 5(`,,901,902`)는 바르다. 회귀 `test_strict_shell_dof_card5.py`.

**셸 두께 · OFFSET 덧카드 빠짐도 망가진 카드다(2026-12-06 · δ7a N10).** `*ELEMENT_SHELL_THICKNESS` · `_BETA` · `_MCID` 는 요소마다 Card 2(THIC1-4 +
BETA · MCID — 실수 칸 16)를, 중간절점(N5-N8)이 있으면 Card 3(THIC5-8)을, `_OFFSET` 은 Card 4(OFFSET)를 갖는다(Vol_I *ELEMENT_SHELL). 그 자리
줄의 실수 칸에 수로 읽히지 않는 글(칸 안에 빈칸이 낀 정수 둘 — 다음 요소의 EID · PID 따위)이 있거나 블록이 그 카드 앞에서 끝나면 블록 키워드마다
한 건(수 · 첫 요소 · 어느 카드)으로 적는다 — `line N *ELEMENT_SHELL_THICKNESS: 셸 덧카드(두께 Card 2 · 3 · OFFSET Card 4)가 빠졌다 1건(첫 요소 1 ·
Card 2(THIC1-4 · BETA/MCID)) …`. LONG(20 칸) 덱은 Card 1 의 칸이 실수 칸과 같은 폭이라 가를 수 없어 단정하지 않고, 콤마 줄은 칸마다 수인지만
본다. 예전엔 지나보냈다. 말뭉치(저장소 339 · /data 554 덱) 가운데 이 키워드가 든 덱 9 — 시작 판과 rc 같음 · 새 발견 0. 회귀
`test_strict_shell_option_cards.py`.

**열 재질의 번호는 따로 센다(2026-11-08).** `*MAT_THERMAL_*` 과 그 번호 이름 `*MAT_T01`~`*MAT_T18` 의 첫 칸은 **TMID**(열 재질
번호)다 — 구조 재질의 MID 와 독립된 번호라(Vol II *MAT_THERMAL — 같은 수가 있어도 된다) `*MAT_ELASTIC 2` 와 `*MAT_T01 2` 가 함께
있어도 겹침이 아니고, `*PART` 의 MID 를 정의하지도 않는다(Vol I *PART 비고 7 — MID 는 `*MAT` 의, TMID 는 `*MAT_THERMAL` 의 번호다).
예전엔 겹침 쪽이 번호 이름을 구조 재질로 보아 그 둘을 「망가진 카드」로 막았고, 참조 쪽은 열 재질을 다(이름 꼴도) 정의로 보아 구조
재질이 없는 `*PART` MID 2 를 `*MAT_T01 2` 덕에 지나보냈다. 같은 판정(`cards::isThermalMaterialKeyword`)을 번호 커서(§3.1(h)) ·
matdb(§24) · merge · hfdamp(§43.4) · `cad_solid_merge_to_deck`(§49)도 쓴다. 회귀 `tools/regress/test_thermal_mat_ids.py` 9항.

**철자 · TMID 참조(2026-11-22 · 미룬 결함 3차 3판 L-15).** 번호 이름은 `*MAT_T` 뒤에 숫자가 오는 철자를 다 열 재질로 본다 — 예전엔 두 자리 `T01`
~ `T18` 만 받아 `*MAT_T1` · `*MAT_T19` · `*MAT_T001` 을 구조 재질로 세었다(겹침 오탐 · 구조 재질이 없는 MID 를 「정의됨」 · 새 MID 가 TMID 위로
뛰었다). 구조 재질의 번호 이름은 `*MAT_0xx`, 이름 꼴은 `*MAT_T` + 글자라 겹치지 않는다. LS-DYNA 가 그 철자를 받는지는 못 쟀다. `info` 는 `*PART`
의 TMID(여덟째 칸 · 블록 칸 폭으로)도 본다 — 열 재질이 정의하지 않는 TMID 는 「의심」 줄(「열 재질(TMID) N 이 정의되지 않았습니다」 — rc ·
`--strict` 와 무관)이다. Vol I *PART TMID 는 열 · 열-구조 연성 해석에만 모든 파트의 열 물성을 요구하고, 구조 해석은 없는 TMID 를 받는다(실측
11-22 — `/data` 의 battery 덱이 TMID 107 을 정의하지 않고 정상 종료했다). 구조 재질 번호는 TMID 를 정의하지 않는다. 칸폭 표지가 붙은 `*PART +`
도 맨 파트로 읽는다 — 예전엔 변형으로 보아 섹션 · 재질을 안 봤고, 요소 색인이 그 파트의 ELFORM(23 — 20 절점)을 몰라 셋째 줄을 새 요소로
읽었다(「파트 12 미정의」). 회귀 `tools/regress/test_thermal_spelling.py` 18항.

**좌표계 · 벡터 · 스프링 방향(2026-12-28).** 경계 · 하중 · 초기 속도 · 구속 · 출력 · 재질(AOPT 음수) · 섹션 · 요소 카드가 가리키는 `*DEFINE_COORDINATE_*` ·
`*DEFINE_VECTOR` · `*DEFINE_SD_ORIENTATION` 이 덱과 인클루드에 없으면 「의심」 줄을 낸다 — `의심 line 40 *BOUNDARY_SPC_NODE: 가리키는 좌표계 11 의 *DEFINE 을
덱에서 못 찾았습니다`. 이 전 판은 이 번호들을 보지 않았다. 솔버가 멈추는지 재지 못해 단정하지 않는다(종료 코드와 `--strict` 는 그대로). 절점이 없는 조각과 번호를
값으로 정하지 못한 정의(`&변수`)가 있는 갈래는 보지 않는다. `*PART_INERTIA` 의 NODEID(질량 중심을 잡는 절점)가 가리키는 `*NODE` 가 없어도 같은 「의심」 줄을 낸다 — 이 전 판은 그 칸을
보지 않고 절점까지 「미정의 참조 0건」 이라 했다. 회귀 `test_extract_parts_axes.py`.

**접촉이 가리키는 파트(2026-12-25).** 접촉의 면이 파트 번호(면 종류 3)인데 그 `*PART` 가 덱과 인클루드에 없으면 「의심」 줄을 낸다 — `의심 line 812
*CONTACT_TIED_SURFACE_TO_SURFACE_ID: master 면이 가리키는 파트 20 의 *PART 를 덱에서 못 찾았습니다 — 그 면이 비어 접촉이 걸리지 않습니다`. 부품을 지우고 접촉을
남긴 덱이 그렇다. 전엔 세트로 적은 면만 보아 「미정의 참조 0건」 이라 했다. 솔버가 그 덱에서 멈추는지는 재지 못해 rc 와 `--strict` 는 그대로 두고, 요약 줄에
「의심 N건은 아래」 를 붙인다. 면 → 면 접촉 · `AUTOMATIC_GENERAL` · `FORCE_TRANSDUCER` 의 두 면을 본다. Card 1 의 꼴이 다른 2D · 강체 면 접촉은 보지 않고, 파트
번호를 `&매개변수` 로 적은 `*PART` 가 있는 덱에서는 말하지 않는다. 회귀 `tools/regress/test_contact_missing_part.py`.

**요소의 갈래와 섹션 카드의 갈래(2026-12-28).** 파트의 요소는 셸인데 그 섹션이 `*SECTION_TSHELL` 이나 `*SECTION_SOLID` 이면 「의심」 줄을 낸다 — `의심 line 136 *PART: 파트 1002 의
요소는 *ELEMENT_SHELL 인데 섹션 10 의 카드는 *SECTION_TSHELL 입니다 — 요소와 같은 갈래의 섹션을 가리켜야 합니다`. 셸 · 솔리드 · 두께 셸 · 보를 서로 견주고, 한 파트에 여러 갈래의 요소가 섞였으면 섹션과 다른
갈래마다 한 줄이다. 옵션 꼴 파트도 본다. 그 밖의 섹션(`*SECTION_ALE2D` …)과, 두 번 정의했거나 가르지 못한 번호의 섹션은 견주지 않는다. 전엔 섹션이 있기만 하면 「참조 무결성 OK」 였다(2026-12-28 전의 배터리
`all_shell` 덱이 그랬다). LS-DYNA 가 그 덱에서 멈추는지는 재지 못해 종료 코드와 `--strict` 는 그대로다 — 저장소의 덱 537 장에는 없었고, 실사용 덱 7,559 장 가운데 18 장이 그렇다(실제로 어긋난 덱이고 돌린 기록은
없었다). 회귀 `tools/regress/test_element_part_references.py` G.

**SECID · MID · SID 겹침은 쌓인 묶음까지(2026-11-22 · 미룬 결함 3차 3판 L-09).** `--strict` 의 SECID · MID 겹침은 공용 카드 묶음 셈(섹션 묶음 ·
재질은 `matids` — §3.1(h))으로 센다 — 예전엔 블록마다 첫 정의만 보아 한 키워드 아래 쌓인 둘째 묶음의 겹침(`*SECTION_SOLID` 2 · 3 과 다른 블록의
3)을 놓쳤고, `_TITLE` 의 빈 제목 줄을 건너뛰어 Card 1 을 제목으로 · 둘째 카드를 번호로 읽었다(`*MAT_RIGID_TITLE` 의 CMO `1` 을 MID 1 겹침으로).
`*SET_*_TITLE` 도 같아 첫 멤버를 SID 로 읽었다(거짓 SID 겹침 · 진짜 SID 를 가리키는 참조를 미정의로). 행 수를 모르는 꼴 · 못 가른 자리는 정의로
단정하지 않는다(놓치는 쪽). 섹션 번호 훑기(카드 묶음 셈 · 옛 첫 카드 셈)도 1열의 `*` · `$` 만 키워드 · 주석으로 본다 — 예전엔 들여 쓴
제목(「  *front panel」)에서 블록을 끊어 그 SECID 를 못 보고 offset 이 그 번호를 다시 냈다. 저장소 덱 339장 · `/data` 표본 521장에서 `--strict`
의 rc · 확정 줄이 바뀐 덱 0. 회귀 `tools/regress/test_strict_stacked_duplicates.py` 12항.

**`*PART` 의 빈 제목 줄(2026-12-19).** 리더는 `*PART` · `_TITLE` 의 제목 자리의 빈 줄을 빈 제목(Card 1 HEADING)으로 읽는다 — 빈 줄도 카드다(Vol I ·
이월 적용 · extract-parts 와 같은 규칙). 예전엔 빈 줄을 건너뛰어 다음 줄(카드)을 제목으로 삼고 그 파트를 잃었다 — `info` 의 Parts 가 모자라고
modelmeta 의 그 파트 MID 가 0, 파트 표를 쓰는 op 이 그 PID 의 SECID 를 몰랐다(저장소 · `/data` 말뭉치 888 덱 가운데 69 — KooCAE 낙하 덱이 빈 제목으로
쓴다 · DropSet PID 23 · 24). 카드 자리(제목 다음)의 빈 줄은 예전처럼 건너뛴다. 말뭉치 대조 — 빈 제목 덱 69 가운데 57 덱의 `info` Parts 가 늘고(0 → 2 · 22 → 23 … — 다른 줄 · rc 는 같다) 나머지 표본 60 덱의
`info` 글은 그대로다. matswap 의 `*PART` 훑기(`pid:` · `swap_all` · `mids:` · 공유 섹션 판정 · 열 재질 TMID)도 같은 규칙이다(검토 D12 — 예전엔
빈 제목 파트에서 「PID 2 not found」 rc 1 · `swap_all` 이 그 파트만 빼고 rc 0 · `mids:` 가 그 파트를 못 찾았다) — 카드는 제목 다음의 첫 「PID 가
양수인 줄」 이다(리더와 같다). 회귀 `tools/regress/test_part_blank_title.py` 7항.

**세트·경계조건·이력이 가리키는 절점도 본다(2026-10-16).** 미정의 참조에 「절점」이 들어간다 —
`line N *SET_NODE_LIST: 절점 4개 — 첫째 379 이 정의되지 않았습니다` 처럼 **줄마다 한 건**(첫 번호와 개수)으로 센다.
예전에는 요소→절점만 봐서, meshfix 가 다시 짠 파트의 옛 절점을 세트·SPC·이력이 그대로 가리킨 덱이
「참조 무결성 OK」 · rc 0 으로 지나갔다(실측). LS-DYNA 는 세트가 없는 절점을 가리키면 키워드 단계에서 멈춘다
(현장 실측 Error 10233 — 나머지 카드는 같은 규율로 본다. 라이선스 만료로 솔버 확인은 못 했다).

| 보는 갈래 | 칸(매뉴얼 Vol_I) |
|---|---|
| `*SET_NODE`·`_LIST`·`_LIST_SMOOTH` / `_COLUMN` / `_GENERAL` 의 `NODE`·`DNODE` 줄 | 멤버 칸 1-8 / 칸 1 / E1..E7 (234448-234779) |
| `*SET_SEGMENT` / `_GENERAL` 의 `SEG`·`DSEG` 줄(2026-12-23 부터) | N1..N4 (235953-236060) / E1..E4 (236199-236330) |
| `*BOUNDARY_SPC_NODE` · `*LOAD_NODE_POINT` · `*INITIAL_VELOCITY_NODE` · `*BOUNDARY_PRESCRIBED_MOTION_NODE` | 칸 1 |
| `*CONSTRAINED_EXTRA_NODES_NODE` · `*ELEMENT_MASS` | 칸 2 |
| `*DATABASE_HISTORY_NODE` | 칸 1-8 |
| `*CONSTRAINED_NODAL_RIGID_BODY` 의 PNODE · `*DEFINE_COORDINATE_NODES` | 칸 4 · 칸 2-4 — 옵션 없는 맨 키워드는 모든 줄(줄마다 정의 하나), 옵션이 붙으면 첫 정의만 · 음수로 적은 PNODE 도 그 절점이다(지역 좌표계로 내지 말라는 표지 — 61187 · 번호를 바꿔 쓸 때 부호를 지킨다 · 2026-12-23 부터 · 회귀 `test_negative_pnode.py`) |
| (2026-12-21) `*INITIAL_TEMPERATURE_NODE` · `*BOUNDARY_TEMPERATURE_NODE` · `*LOAD_THERMAL_CONSTANT_NODE` · `_VARIABLE_NODE` · `*DATABASE_HISTORY_NODE_ID` · `_LOCAL` · `_LOCAL_ID` | 줄마다 칸 1(`_LOCAL_ID` 는 HEADING 줄과 짝) — 191142 · 47914 · 212433 · 213431 · 122066 |
| (2026-12-21) `*CONSTRAINED_LINEAR_GLOBAL` · `_LOCAL` | LCID 줄 뒤 줄마다 칸 1 (60210 · 60428) |
| (2026-12-21) `*CONSTRAINED_SPOTWELD` · `_ID` · `_FILTERED_FORCE` · 둘을 함께 쓴 두 차례 | N1 · N2 (65365) — WID · NF 줄은 건너뛴다 |
| (2026-12-21) `*CONSTRAINED_INTERPOLATION` · `_LOCAL` | DNID(Card 1 칸 2) · ITYP 0 이면 INID(줄마다 칸 1 · `_LOCAL` 은 CIDI 줄과 짝) — ITYP 1 의 INID 는 절점 세트 번호라 절점으로 보지 않는다 (54076) |

**줄마다 절점 칸이 있는 카드(2026-12-21 · 사용자 결정).** 표의 뒤 네 줄은 이 판부터 본다 — 이 전 판은 그 카드가 없는 절점을 가리켜도 rc 0 이었다
(이력 `_ID` · `_LOCAL` · 점용접은 「검사하지 않은 자리」 로 세고, 나머지는 말도 없었다). 이제 `--strict` 는 rc 1 이다. 절점 칸은 **고정폭**으로 읽는다
(이력 `_ID` 는 같은 줄에 HEADING 글이 온다) — 콤마 줄만 자유형식이고, 매개변수(`&`)나 어긋난 글이 절점 칸에 있으면 그 줄을 「검사하지 않은 자리」
로 센다. 회귀 `tools/regress/test_node_line_cards.py` A ~ C.

오탐을 막는 규율 — 위 이름이 **정확히** 같을 때만 본다(카드가 더 붙는 다른 변종 · 조인트 · 표 밖 꼴의 스폿용접 · 보 족은
「검사하지 않은 자리」로 센다 — 예: `*CONSTRAINED_JOINT_STIFFNESS` 의 첫 칸은 절점이 아니다). `_GENERATE` 범위는
매뉴얼이 빈 번호를 허용하므로 보지 않는다. 강제운동의 Card 3(|DOF| = 9·10·11 또는 VAD = 4)은 Card 1 로 읽지 않는다.
절점 정의는 `*NODE` 계열 첫 칸을 **넘치게** 모은다. **맨 `*NODE` 가 하나도 없는 덱**(경계조건만 든 조각)은 절점 참조를
단정하지 않는다. 칸 자리는 정본 하나(`parser/NodeRefs`)이고 meshfix(§40) · 재결속(§50) · 이월 적용(§52)도 같은 함수를 쓴다.
실측 — 실사용 덱 6,053장(그중 5,276장이 위 갈래 카드를 가진다)과 저장소 덱 500장에서 새 경보 **0건**(거짓 경보 0).

**세트 · 이력 · 초기응력 · 요소 죽임이 가리키는 요소도 본다(2026-12-12 · 사용자 결정 K5-i (나)).** 미정의 참조에 「요소」 가 들어간다 —
번호 참조 정본(`parser/IdRefs`)의 요소 축(`*SET_SOLID`·`_SHELL`·`_BEAM`·`_TSHELL` 멤버 · `*DATABASE_HISTORY_SOLID`·`_SHELL`·`_BEAM`·`_TSHELL` ·
`*INITIAL_STRESS_SOLID`·`_SHELL` · 요소 죽임 `*DEFINE_ELEMENT_DEATH_*`)이 그 족에 정의가 없는 요소를 가리키면
`line N *SET_SOLID: 요소 3개 — 첫째 9001 이 정의되지 않았습니다` 처럼 줄마다 한 건으로 센다(절점과 같은 꼴 — 플랫폼 정규식 그대로). LS-DYNA 는
요소 번호를 족마다 따로 받으므로 정의도 족마다 모은다 — 솔리드 1 만 있는 덱에서 `*SET_SHELL` 의 1 은 미정의다(솔리드 1 · 셸 1 이 둘 다 있으면
둘 다 정의됨). 보 족은 보 · 이산 · 안전띠 · 플롯을 한 족으로 본다(위 겹침 검사와 같다). 예전엔 요소 번호를 아무도 보지 않아 `*SET_SOLID` 가 없는
요소를 가리킨 덱이 「참조 무결성 OK」 · rc 0 이었고, meshfix · refine 이 지운 요소를 가리키는 카드를 실어 낸 덱(2026-12-05 전)도 못 잡았다.
오탐을 막는 규율 — 인클루드를 다 못 읽으면 단정하지 않는다(경고 등급 · rc 0) · 정본이 칸 뜻을 단정하지 못한 블록(`_GENERATE` · 이력 `_ID` ·
초기 변형률 …)은 세지 않는다 · 정의를 다 못 읽은 족(줄 수를 모르는 요소 블록 — `*ELEMENT_SHELL_NURBS_PATCH` 같은 모르는 옵션 ·
`*ELEMENT_GENERALIZED_*` · `_INTERPOLATION_*`)의 칸은 「검사하지 않은 자리」로 센다 · 요소 정의가 하나도 없는 조각은 보지 않는다(그때 성공 글에
「·요소」 가 없다). `--strict` 없는 `info` 도 같은 목록을 내고 rc 0 이다 — 플랫폼은 업로드마다 그 목록을 메타(`ref_dangling`)로 싣고 단정
등급이면 잡 제출을 막는다. 실측 — 저장소 덱 339장 · `/data` 554장(인클루드 닫힘까지)에서 `info --strict` 의 rc(0 → 0 795 · 1 → 1 98) · 미정의 ·
「검사하지 않은 자리」 수가 바뀐 덱 0 · 새 요소 항목 0(새로 막힌 덱 없음). 회귀 `tools/regress/test_dangling_elem_refs.py` 15항 · 플랫폼
`platform/backend/tests/test_dangling_gate.py`.

**`*INCLUDE` 를 끝까지 읽는다(2026-10-15).** 주 덱의 인클루드 닫힘을 매뉴얼 규칙대로 읽어 정의를
모두 모은 뒤 판정한다 — 이름 카드 여러 장 · `␣+` 이음 · 중첩 · 파일별 `*END` · **주 덱 폴더에서
먼저 찾기**(R16 Vol_I 179253·179670·179654·181591). 인클루드 안의 항목은 그 파일 안의 줄 번호로
적고 끝에 `— 인클루드 <파일>` 을 붙인다. 파일을 건너뛴 같은 종류 ID 중복도 잡는다.

| 상황 | 판정 |
|---|---|
| 인클루드를 다 읽었다 | **단정**한다 — 정의가 다 있으면 「인클루드 N개를 함께 읽었습니다」 |
| 하나라도 못 읽었다(없는 파일 · `*INCLUDE_TRANSFORM` 등) | 참조는 **단정하지 않는다** · `*INCLUDE 안은 보지 않았습니다:` 에 **그 파일만** 적는다 |
| 인클루드 조각을 혼자 넣었다 | 주 덱의 정의를 모르므로 **미정의로 보일 수 있다** — 주 덱을 넣어라 |

> ⚠ 예전에는 `*INCLUDE` 가 하나라도 있으면 「단정할 수 없습니다」로 끝냈다. 그래서 `--strict` 가
> 인클루드 **조각은 막으면서 주 덱은 한 장도 안 봤다** — 실사용 study 덱 실측에서 인클루드를 가진
> 주 덱 88장이 전부 「단정 불가」였다. 지금은 같은 88장이 87장 단정 통과 · 1장 단정 불가(보관하며
> 메시 파일을 뺀 폴더)로 갈린다.
>
> ⚠ ~~「없는 노드를 가리키는 요소」 축은 지금도 인클루드가 있으면 단정하지 않는다~~ → **(2026-10-16) 리더가 인클루드
> 닫힘까지 읽는다** — 분석 op(info · modelmeta · section · surfview · surfmesh · stackdiagram)의 메시는 닫힘을 정본으로 펼쳐 같은
> 파서로 읽는다(`KFileReader::readFileWithIncludes`). 그래서 마스터 덱의 절점·요소·파트 수와 bbox 가 실제 모델 값이고
> (예전에는 0 · 「Mesh has no nodes」), 닫힘을 다 읽었으면 「없는 노드를 가리키는 요소」도 **단정한다**. 정수 칸 폭은 주
> 덱 `*KEYWORD` 가 정한다(인클루드 안의 `*KEYWORD` 줄은 뺀다 · LS-DYNA 규칙). `*INCLUDE +`·`*INCLUDE -` 로 끌어온 파일은
> 그 폭으로 읽는다(2026-12-23 — 예전엔 펼치지 않고 주 덱만 읽었다). 덱을 **고쳐 쓰는** op 은 그대로 주 덱만 읽는다.
> 실측 — 실사용 인클루드 덱 88장: `info --strict` rc 88장 모두 0→0(새로 막힌 덱 없음) · 83장이 절점·파트를 더 본다 ·
> 시간 초과·충돌 0. 저장소 500장 `info` — 465장 글자 그대로, 다른 35장은 모두 인클루드 덱(대개 안내 한 줄).
> 회귀 `tools/regress/test_reader_include_closure.py` 10항.
---

## 12. restack — 레이어 재적층

### 용도
기존 파트를 두께 방향으로 제거하고, **각기 다른 두께와 재료**를 가진 레이어 스택으로 재생성합니다.

### 사용법

```bash
KooRemapper.exe restack <config.yaml>
```

### YAML 형식

```yaml
model: base.k
output: restacked
target_pid: 1
direction: z              # auto | x | y | z (적층 방향)
element_type: solid       # solid | tshell | shell
material:
  E: 210000
  nu: 0.3
layers:
  - thickness: 0.3
    material_card: |
      *MAT_ELASTIC
      $#     mid        ro         e        pr
        MID001  7.85E-09    210000       0.3
  - thickness: 0.5
    material_card: |
      *MAT_ELASTIC
      $#     mid        ro         e        pr
        MID001  2.50E-09     70000       0.33
```

### 파라미터


**표 12-1. restack YAML 파라미터 — 대상 파트, 적층 방향, 요소 유형, 레이어 목록.**

| 파라미터 | 설명 | 기본값 |
|----------|------|--------|
| `model` | 입력 K-파일 | — |
| `output` | 출력 접두어 | — |
| `target_pid` / `target_pids` | 대상 파트 — `N` · `N-M` · `[1, 3]` · 블록 목록. 여럿이면 적은 차례로 파트마다 나눈다 ([§39 「파트 고르기」](#39-assemble--통합-어셈블리)) | — |
| `direction` | 적층 방향 — `auto`·`x`·`y`·`z`·`+x`·`-x`·`+y`·`-y`·`+z`·`-z` | `auto` |
| `element_type` | 요소 유형 — **`solid` / `tshell` / `shell` 만** (소문자) | `solid` |
| `layers` | 레이어 리스트 (thickness + material_card) | — |
| `pid_start` | 자동 PID 를 이 번호부터 발급 — 이미 쓰는 번호는 건너뜁니다(예약 대역 회피) | `0`(= 모델 최대 PID + 1) |
| `layers[].pid` | 그 층 `*PART` 의 PID 를 직접 지정 — 이미 쓰는 번호면 **rc=1** | `0`(자동) |
| `pid_refs` | 빈 파트를 가리키는 자리를 못 옮겼을 때의 종료 코드 — **`strict` / `warn` 만**. `strict` 는 rc=1(덱은 씁니다), `warn` 은 같은 보고 + rc=0 ([아래](#pid_refs--못-옮긴-자리가-남았을-때의-종료-코드)) | `strict` |
| `strict_no_write` | `true` 면 `strict` 에서 못 옮긴 자리가 남을 때 덱 · dynain · IGA 를 하나도 쓰지 않고 목록을 콘솔로(명령줄 `--strict-no-write` 와 같다 · 2026-12-03 · [아래](#--strict-no-write--못-옮긴-자리가-남으면-아무것도-쓰지-않기-2026-12-03)) | `false` |
| `interface_contact` | 층 사이 — `tied` · `czm`(`*CONTACT_TIED_SURFACE_TO_SURFACE_FAILURE` · FS = `czm_normal` · FD = `czm_shear`) · `czm_auto`(czm + 셸 층 점탄성 카드의 Prony 항과 `drop_height` 로 VC 셈). 접촉 카드는 셸 층의 계면에만 씁니다 | `tied` |
| `czm_normal` · `czm_shear` · `layers[].czm_normal` · `layers[].czm_shear` | czm · czm_auto 의 파손 응력 [MPa] — **셸 층마다 0 보다 커야 합니다**(층 값이 없으면 op 값). 아니면 rc 1 · 산출 없음 · 층 번호와 키 이름(2026-12-05 · 사용자 결정 — 예전엔 FS · FD 0 을 rc 0 으로 썼다) | `0.0`(층 `-1` = op 값) |
| `drop_height` | czm_auto 의 낙하 높이 [mm] — **0 보다 큰 수여야 합니다**. 없거나 0 이하이거나 수로 못 읽으면(`abc`) rc 1 · 산출 없음(2026-12-05 — 예전엔 0 으로 두어 VC 0 을 rc 0 으로 썼다). 값 **전체**가 수여야 합니다 — `1,000` · `1000mm` · `1.0e3x` 도 rc 1(2026-12-12 · 10차 재검토 R3 — 예전엔 앞머리 수만 읽어 `1,000` 을 1 로 받아 VC 가 1000 의 그것과 400 배 넘게 다른 덱을 rc 0 으로 냈다). 지수 꼴 `1.0e3` · 따옴표 `'1000'` 은 수입니다 | `0.0` |
| `layers[].material_card`(czm_auto 의 셸 층) | 점탄성 키워드(`*MAT_GENERAL_VISCOELASTIC` · `*MAT_VISCOELASTIC` · `*MAT_VISCOELASTIC_THERMAL`(`*MAT_GENERAL_VISCOELASTIC` 과 같은 꼴로 읽는다 — Card 3 의 Prony 항) — 번호 이름 `*MAT_076` · `*MAT_006` · `*MAT_175` 도 같다)면 **Prony 항(G_i > 0 · β_i > 0)이 하나는 있어야 합니다** — 하나도 못 읽으면 rc 1 · 산출 없음 · 층 번호와 키워드. 점탄성이 아닌 재질의 셸 층은 VC 0(G'' = 0)으로 쓰고 층마다 안내 한 줄 「층 N(셸) — 점탄성 카드가 아니어서 VC 0」 을 말합니다(rc 0 · 덱 그대로 — 예제 `b7_czm.yaml` 의 층 9). 쉼표 자유 형식 · 빈 칸(= 0 — GI · KI · BETAKI 등) · 긴 꼴(`*MAT_… +`) · `_MOISTURE` 도 읽습니다(2026-12-09 · THERMAL 은 12-12 · 사용자 결정 — 예전엔 항을 못 읽어도 VC 0 을 rc 0 으로 썼고 THERMAL 은 Card 1 의 PCF · EF · TREF 를 G0 · GI · BETA 로 읽었다) | — |

> **`element_type` 허용값(2026-09-18 변경)**: `solid`·`tshell`·`shell` **세 값만** 받습니다. 대소문자도 구분해
> `SOLID` 조차 거절합니다 — `[ERROR] restack: unsupported element_type 'hex' (allowed: solid, tshell, shell)` 와 함께
> **종료 코드 1, 출력 파일 없음** 입니다. 층(`layers[]`)별 `element_type` 도 같습니다(빈 값이면 op 수준 값을 상속).
> 예전에는 `shell`·`tshell` 이 아닌 값이 전부 조용히 `solid` 로 처리됐으므로, `hex` 같은 값을 적어 둔 **기존 YAML 은 지금 깨집니다.**
> 이 검증은 단독 `restack` 과 `assemble` 의 `- type: restack` 양쪽에 똑같이 걸립니다.

> **재질 카드 MID 칸**: 각 층 `material_card` 의 첫 `*MAT` 카드 MID 칸(1~10열, `*MAT_…_TITLE` 이면 제목 다음 줄)에 쓴 값은 라벨입니다. `MID001`·`MAT01`·`@MID@`·`14` 무엇이든 층마다 새로 발급한 MID 로 바뀌고, 같은 MID 를 가리키는 `*MAT_ADD_…` 카드도 함께 바뀝니다.
> - 라벨과 카드 내용(MID 칸 제외)이 같은 층끼리만 MID 하나를 공유합니다. 라벨이 같아도 물성이 다르면 따로 발급하고 `material label 'X' reused with a different card -> separate MID N` 을 안내합니다(위 예시의 두 층은 라벨은 같고 물성이 달라 MID 가 둘).
> - 값은 LS-DYNA 고정 폭 10열 칸 안에 두세요(블록 들여쓰기를 뺀 뒤 기준). 쉼표 자유 형식도 됩니다.
> - YAML `|` 블록은 키보다 깊게 들여쓴 줄까지이며 끝 빈 줄은 버립니다. 제목에 `:` 나 `-` 가 있어도 됩니다.
> - 카드 안 빈 줄은 버립니다(LS-DYNA 는 빈 줄을 칸이 모두 0 인 카드로 읽는다). `*MAT_…_TITLE` 키워드 줄(블록 들여쓰기를 뺀 1열) 바로 뒤의
>   빈 줄 하나만 빈 제목으로 남깁니다 — 들여 쓴 「  *MAT_Steel_TITLE」 같은 제목 글 뒤의 빈 줄은 버립니다(2026-12-05 — 예전엔 남겼다).

> **새 층 PID 를 직접 정하기(2026-09-18 추가)**: 예전에는 층 PID 가 언제나 `모델 최대 PID + 1` 부터였습니다.
> 사내 ID 관례(예약 대역)와 부딪히면 새 층만 다른 번호로 다시 매겨야 했습니다.
> - `layers[].pid` 는 그 층의 PID 를 못박습니다. `pid_start` 는 **자동 발급의 시작 번호**만 옮깁니다
>   (이미 쓰는 번호와 다른 층이 못박은 번호는 건너뜁니다).
> - 지정한 번호를 모델이 이미 쓰고 있으면 조용히 다른 번호로 바꾸지 않고 **rc=1** 로 멈춥니다 —
>   `[ERROR] restack: layer 1 pid 2 is already used by this model - choose a free part ID`.
>   그 PID 로 걸어 둔 접촉·세트가 엉뚱한 파트를 가리키게 두지 않기 위해서입니다.
> - 아무것도 주지 않으면 예전과 똑같이 `모델 최대 PID + 1` 부터입니다. `SECID` 는 늘 자동입니다.
> - 「이미 쓰는 번호」 와 「모델 최대」 는 `*PART` 카드만이 아니라 요소만 쓰는 PID · 보 · 인클루드의 파트까지 봅니다(2026-12-23 고침). 이 전 판은
>   `*PART` 가 없는 덱에서 새 층을 남의 PID 로 내어 두 파트의 요소가 섞였습니다(종료 코드 0). 회귀 `test_new_part_ids.py`.

> **두 줄 포맷 덱(2026-09-18 고침)**: `*ELEMENT_SOLID (ten nodes format)` 은 한 요소가 두 줄입니다
> (1줄 `eid pid`, 2줄 노드). 예전에는 요소를 지울 때 `eid pid` 줄만 지워 **노드 줄이 고아로 남았고**,
> 새 층 요소는 그 섹션 안에 한 줄 포맷으로 적혔습니다 — 두 줄로 읽는 쪽에서는 남은 노드 줄이 다음 요소의
> `eid pid` 로 읽혀 덱 전체가 밀리고 새 층 요소의 절반이 사라졌습니다.
> 지금은 두 줄을 함께 지우고, 새 층 요소는 **표준 한 줄 포맷 `*ELEMENT_SOLID` 섹션을 따로 열어** 씁니다
> (한 섹션에 두 포맷을 섞지 않습니다). `*ELEMENT_TSHELL` 섹션의 요소도 이제 제대로 지워집니다.

> **요소 카드 줄 수를 매뉴얼로 확정(2026-09-18 고침)**: 예전에는 카드가 세 줄인 요소를 '셋째 줄의 첫 칸이 0 인가'
> 로 어림잡았습니다. 셋째 줄에 진짜 노드 번호가 든 20 절점 요소는 한 줄 요소와 구별하지 못했고,
> 그 줄이 지워지는 요소 번호와 겹치면 멀쩡한 카드가 잘려 나갔습니다.
> 지금은 LS-DYNA R16 Keyword Manual Vol_I 의 카드 표로 판정합니다 — ① 키워드 옵션
> (`H20`·`T20`·`T15`·`P21`·`H27`·`P40`·`H64`·`ORTHO`·`DOF`, 셸의 `THICKNESS`·`BETA`·`MCID`·`OFFSET`·`DOF`),
> ② 그 파트의 `*SECTION_SOLID` `ELFORM` 23-29, ③ 그래도 정해지지 않으면 줄 구조(마지막 안전망).
> - `*ELEMENT_SHELL_THICKNESS` 계열은 두께 카드(중간절점 `N5-N8` 이 있으면 셋째 카드까지)를 한 카드로 묶습니다.
> - `*ELEMENT_TSHELL` 은 `Card 1` 이 언제나 한 줄입니다(두 줄 포맷이 없습니다).
> - **두께 방향 컬럼 높이가 불균일하면 rc=1 로 거절합니다** —
>   `[ERROR] Part N: non-uniform column heights - not a valid extrusion`.
>   restack 은 파트를 "한 방향으로 균일하게 압출된 적층" 으로 보고 층수를 컬럼의 절점 수에서
>   끌어내므로, 슬릿·구멍 때문에 컬럼마다 높이가 다른 격자(지지격자 등)는 대상이 아닙니다.
>   (2026-10-02 현장 보고: 디스플레이 지지격자 4.19M 요소가 이 이유로 거절돼 개선 상한이
>   정해졌습니다. **의도된 가드**이며 불균일 압출을 컬럼별로 쪼개는 모드는 없습니다.)
> - **계면(tied/CZM)은 _한 연산 안의 층 사이_ 에만 만듭니다.** 이미 여러 파트로 나뉜 적층의
>   요소 타입만 바꾸려고 1층짜리 restack 을 층마다 돌리면 셸이 **아무것에도 묶이지 않습니다**.
>   그 경우 경고를 냅니다(`셸 층을 만들었는데 계면이 0건입니다`). 묶으려면 그 층들을 **한
>   restack 연산에 함께** 넣으세요.
> - **고차 정식 파트(ELFORM 23-29)의 restack 은 rc=1 로 거절합니다** — 이 도구는 요소마다 8 절점 모서리만
>   담아 중간 절점을 다시 만들 수 없습니다. 덱의 요소 카드 수와 리더가 읽은 수가 다를 때도 rc=1 입니다.
> - **새 솔리드 층은 대상 파트의 요소식을 물려받습니다. 물려줄 수 없는 요소식이면 까닭을 말하고 rc=1 입니다**(2026-12-26).
>   - 덧카드가 따르는 요소식 — 사용자 정의(ELFORM 101 ~ 105)와 옵션 섹션(`*SECTION_SOLID_EFG` · `_SPG` · `_MISC` …)은 새 섹션에 그 덧카드를 짓지 않으므로 거절합니다.
>     한 키워드 아래 쌓인 옵션 섹션은 둘째 벌부터도 봅니다(2026-12-26 — 이 전 판은 첫 벌만 보아 둘째 벌을 쓰는 파트의 새 층을 맨 `*SECTION_SOLID` 로 냈습니다 · 종료 코드 0).
>   - 페리다이나믹(ELFORM 48)은 요소마다 제 절점을 가져야 해 거절합니다. restack 을 먼저 하고 `disconnect`(`mode: full`)로 바꾸십시오.
>   - 응집 요소식(ELFORM 19 ~ 22)은 솔리드 층의 재질이 모두 응집 재질(`*MAT_COHESIVE_…` · `*MAT_ADD_COHESIVE` 를 단 재질 · 사용자 정의 재질)일 때만 물려줍니다. 보통 재질의 층으로 나누려면
>     먼저 `elform` 으로 그 파트에 보통 요소식을 주십시오.
>   - ALE · 오일러(ELFORM 5 · 6 · 7 · 11 · 12)와 음향(8 · 14)은 물려주고 `[WARN]` 한 줄로 말합니다.
>   - 섹션 Card 1 의 AET · COHOFF · GASKETT 도 값이 있으면 같이 물려줍니다.
>
>   이 전 판은 이 요소식들의 ELFORM 칸만 맨 `*SECTION_SOLID` 에 옮겨 적었습니다. 덧카드가 없거나 응집 요소에 보통 재질을 준 덱이 종료 코드 0 으로 나왔습니다. 셸 층과 두께 셸 층은 제 요소식을
>   쓰므로 걸리지 않습니다. 회귀 `test_restack_element_form.py`.
> - `COMPOSITE` 계열(쌓지 않은 꼴)은 층 카드 규칙으로 카드를 가릅니다(2026-12-04 · §3.1 (s)) — 다른 파트의 COMPOSITE 카드는 층 줄까지 바이트
>   그대로 둡니다. restack 대상 파트가 옵션 변형이면 부모가 모두 같은 솔리드 변형(키워드 · 덧카드)일 때만 새 솔리드 층이 물려받고
>   아니면(섞였다 · 덧카드가 갈린다 · 2차 · 셸 · 두께 셸 층) rc=1 입니다(2026-12-04 · §3.1 (s) — ORTHO 의 D = 0(BETA 각)도 2026-12-05 부터
  물려받는다). COMPOSITE 를 다른
>   옵션과 쌓은 꼴처럼 줄 수를 정말 모르는 섹션의 요소를 지워야 하면 예전처럼 덱을 쓰지 않고 rc=1 입니다.

> **지운 노드를 가리키는 자리 정리(2026-09-18 고침)**: 예전에는 좌표가 딱 맞는 새 층 노드가 있을 때만
> 옮기고 나머지는 보고만 했습니다. 남은 자리는 LS-DYNA 가 하드 에러로 멈춥니다(현장 실측
> `Error 10233 Set ID … contains node ID … which is undefined under *NODE input` — 이 문구는 R16 매뉴얼
> 세 권에 없어 매뉴얼 근거로는 쓸 수 없습니다).
> 지금은 옮기지 못한 자리를 **실제로 치웁니다**.
> - 값을 빼는 것: `*SET_NODE`/`_LIST`/`_LIST_SMOOTH`, `*DATABASE_HISTORY_NODE`
> - 줄을 지우는 것: `*SET_NODE_COLUMN`, `*SET_SEGMENT`(한 줄이 노드 4 개를 한 덩어리로 씁니다),
>   `*BOUNDARY_SPC_NODE`, `*LOAD_NODE_POINT`, `*INITIAL_VELOCITY_NODE`,
>   `*CONSTRAINED_EXTRA_NODES_NODE`, `*ELEMENT_MASS`
> - 고치지 않는 것: `*SET_NODE_*_GENERATE` (Vol_I 234577-234581 이 "정의된 ID 만 들어가고 번호 구멍은
>   문제가 아니다" 를 명시합니다 — 거절하면 멀쩡한 덱을 막습니다. 범위가 통째로 비면 `[WARN]`),
>   `*SET_NODE_ADD`(구성원이 노드 세트 ID 입니다)
> - 사람이 정해야 하는 것: `*CONSTRAINED_NODAL_RIGID_BODY` 의 `PNODE`, `*DEFINE_COORDINATE_NODES`,
>   `*ELEMENT_BEAM`/`_DISCRETE`/`_SEATBELT` — 보고만 하고 strict 면 rc=1
> - ★**이름이 갈린 변종 · 조인트 · 점용접 · 보 족(2026-12-22 정리)** — `*BOUNDARY_SPC_NODE_BIRTH_DEATH` · `*BOUNDARY_PRESCRIBED_MOTION_NODE_ID` 같은 변종,
>   `*CONSTRAINED_JOINT_*` 의 N1-N6, 보 · 이산 · 안전띠 요소의 절점은 replace · cnrb2solid · merge 와 **같은 읽기**(정본 `parser/NodeRefs`)로 찾습니다.
>   조인트와 점용접은 같은 자리의 새 층 노드가 있으면 번호만 옮기고, 나머지는 `manual` 입니다. 조인트는 이제 절점인 칸만 봅니다 — 전엔 조인트
>   블록의 모든 줄에서 앞 여섯 칸을 절점으로 보아, `_ID` 의 JID 나 모터의 곡선 번호가 지운 번호와 같으면 거짓 `manual` 이거나 그 번호를 새 노드
>   번호로 바꿨습니다
> - ★**줄마다 절점 칸이 있는 카드(2026-12-21 · 사용자 결정 「자동으로 고치지 않고 rc 1 과 목록으로」)** — 온도(`*INITIAL_TEMPERATURE_NODE` · `*BOUNDARY_TEMPERATURE_NODE`) · 열 하중(`*LOAD_THERMAL_CONSTANT_NODE` · `_VARIABLE_NODE`) · 이력 `*DATABASE_HISTORY_NODE_ID` · `_LOCAL` · `_LOCAL_ID` · 선형 구속(`*CONSTRAINED_LINEAR_GLOBAL` · `_LOCAL`) · 점용접(`*CONSTRAINED_SPOTWELD` 와 `_ID` · `_FILTERED_FORCE` 조합) · 보간 구속(`*CONSTRAINED_INTERPOLATION` · `_LOCAL` — 옮길 수 없으면 아래 줄): 같은 자리의 새 층 노드가
>   있으면 번호만 바꾸고(`moved`), 하나라도 없으면 **줄을 빼지 않고** 카드 · 줄 · 지운 노드 번호를 `manual` 로 적어 strict 면 rc=1 입니다. 보간 ·
>   선형 구속은 줄 하나를 빼면 가중 · 식이 바뀌기 때문입니다. 이 전 판은 말없이 남겨 없는 노드를 가리키는 덱을 rc=0 으로 냈습니다(점용접만
>   보고). 같은 실행의 앞 `rbe`(rbe3)가 지은 보간 구속도 보고, 이 카드는 인클루드 안까지 읽어 파일 이름과 줄로 말합니다
> - ★**보간 구속의 독립 절점 세트(ITYP 1 · 2026-12-22 · 사용자 결정)** — INID 가 절점 **세트**인 `*CONSTRAINED_INTERPOLATION`(`_LOCAL`)의 세트가 지운 중간면
>   노드를 담고 같은 자리의 새 층 노드로 옮길 수 없으면, 세트에서 노드를 빼지 않고 **파일을 쓰지 않습니다**(rc=1 · `pid_refs: warn` 이어도) — `restack: 보간 구속(ITYP 1)
>   N 곳의 독립 절점 세트가 지운 중간면 절점을 담는다 …` 와 카드(줄) · 세트 · 노드 목록. `_ADD` 로 품은 세트, 범위 꼴, 인클루드 안의 세트도 봅니다. 노드를 빼면 독립 절점과
>   가중이 바뀌기 때문입니다. 이 전 판은 노드를 뺀 덱을 rc=0 으로 냈습니다. 멤버를 풀지 못한 세트는 `[WARN]` 한 줄입니다. 회귀 `test_pid_selection.py` G
>   ★노드를 칸으로 적은 보간 구속(ITYP 0 의 INID · 어느 꼴이든 DNID)도 같습니다(2026-12-23) — 옮길 수 없는 칸이 하나라도 있으면 파일을 쓰지 않고
>   rc=1 과 카드(줄) · 노드 목록입니다(`pid_refs: warn` 이어도). 전엔 rc=1 이면서 지운 노드를 가리키는 덱을 썼습니다(warn 이면 rc=0)
> - 그 밖의 `*INCLUDE` 안 카드는 읽지 않습니다. 알림 줄이 무엇을 읽었고 무엇을 읽지 않았는지 말합니다. "이 덱에 없으니 없다" 를 결론으로 쓰지 마세요.

> **파트별 요소 수 대조와 왕복 검증(2026-09-18 추가)**: 현장에서 AP 파트가 통째로 빠진 덱이
> "Normal termination" 하고 `analysis_result.json` 까지 냈습니다. LS-DYNA 도 KooMeshModifier 도
> 에러를 내지 않았고, 원본/출력/per-run 3자 대조로 겨우 찾았습니다.
> 이제 요소를 지우거나 만든 op 는 끝날 때 파트별 요소 수를 찍습니다.
> ```
>   [요소 수 대조] 파트별 요소 수(입력 → 출력)
>     PID 200271: 14840 → 0 (삭제)
>     PID 600001: 0 → 22260 (신규)
>     합계 4206457 → 4217587
>     왕복 검증: 출력 덱을 다시 읽어 파트별 요소 수가 기대와 같았습니다.
> ```
> 그리고 **쓰기 직전에 출력 덱을 같은 규칙으로 다시 읽어** 기대 수와 대조합니다.
> 어긋나면 파일을 쓰지 않고 rc=1 입니다(nan/inf 관문과 같은 자리·같은 결말).
> **"Normal termination + analysis_result.json 존재" 는 모델이 맞다는 증거가 아닙니다.**

### 동작
1. `target_pid` 파트의 요소 분석 → 두께 방향 결정
2. 표면 메시(QUAD4) 추출
3. 각 레이어를 누적 두께로 압출(extrude)
4. 재료 카드 등록 + 새 파트/섹션/재료 ID 발급

### 위 예제의 실제 실행 결과 (2026-09-18 확인)

`lx=20, ly=10, lz=2` 박스(PID 1, MID 1)에 위 YAML 을 그대로 돌린 출력입니다.

```
  Restack layer 2: material label 'MID001' reused with a different card -> separate MID 3
  Thickness mismatch: layers=0.800000 original=2.000000 eps=1.500000 → *INITIAL_STRAIN_SOLID on 100 solid elements
  Restack Part 1 (Z-axis): 2 layers -> 2 layers (2 elements), 50 elements/layer, 66 columns
[restack] Done -> restacked.k
```

- 출력 덱의 `*MAT_ELASTIC` 은 **3장**입니다 — 원본 MID 1 + 새 층 2장.
- `Restack Layer 1` 파트는 **MID 2**(7.85E-09 / 210000 / 0.3), `Restack Layer 2` 파트는 **MID 3**(2.50E-09 / 70000 / 0.33).
  **두 층이 서로 다른 재질을 제대로 받습니다** — 두 층이 같은 라벨 `MID001` 을 써도 카드 내용이 다르므로 MID 를 따로 발급합니다
  (예전에는 둘째 층 재질이 사라졌습니다).
- `layers` 두께 합(0.3 + 0.5 = 0.8)이 원본 두께(2.0)와 다르면 그 차이를 초기 변형률로 넣어
  `*INITIAL_STRAIN_SOLID` 를 함께 씁니다. **두께를 그대로 유지하고 싶으면 `layers` 두께 합을 원본 두께에 맞추세요.** LS-DYNA 는 이 카드를
  후처리에만 씁니다(Vol_I 28-73) — 두께 차이가 응력으로 들어가지 않습니다.

### 층으로 나누면 원 파트가 빈 파트가 된다 — 그 참조를 이제 도구가 다룬다 (2026-09-18)

restack 은 대상 파트를 층으로 나누면서 **층마다 새 PID·SECID·MID** 를 발급합니다
(PID 는 `layers[].pid`·`pid_start` 로 직접 정할 수 있습니다 — 위 표 12-1).
원 `*PART` 카드는 지워지지 않고 **요소 0 개인 빈 파트**로 남습니다.
그래서 원 PID 를 가리키던 tied 조건·세트·이력·감쇠는 전부 **빈 파트를 가리키게** 됩니다 —
덱은 그대로 풀리지만 그 조건들이 아무 일도 하지 않습니다.

**이제 도구가 옮길 수 있는 것은 옮기고, 못 옮긴 것이 남으면 rc=1 로 멈춥니다(덱은 씁니다).**
훑는 축은 셋입니다.

**표 12-2. restack·merge 가 훑는 세 축 — 무엇이 빈 자리를 가리키게 되는가.**

| 축 | 무엇을 찾는가 |
|---|---|
| `PID` | restack·merge 가 비운 원 파트 번호를 가리키는 자리 |
| `EID` | 없어진 원 요소 번호를 가리키는 자리 |
| `NODE` | restack 이 지운 원 중간면 노드를 가리키는 자리 |

`NODE` 축은 **두께 방향 요소가 2개 이상이던 파트**를 restack 할 때 생깁니다 — 원 중간면 노드가 사라지므로
거기 매달린 `*BOUNDARY_SPC_NODE`·`*SET_SEGMENT`·`*SET_NODE` 가 갈 곳을 잃습니다.

```
  [WARN] restack: PID 1 가 빈 파트가 됐습니다 — 지워진 PID·요소·노드를 가리키던 자리 1 건 — 옮긴 것 0 건, 못 옮긴 것 1 건 (새 층 PID: 2,3)
    [NODE] line 55 *BOUNDARY_SPC_NODE (manual): restack 이 지운 중간면 노드입니다 — 새 층 노드로 다시 지정하세요
        |         10         0         1         1         1
```

### 무엇이 자동으로 옮겨지고 무엇이 보고만 되는가

**표 12-3. 죽은 PID 참조 이관 규칙 — restack 과 merge 의 차이. 모두 2026-09-18 실행으로 확인했습니다.**

| 가리키는 자리 | restack | merge |
|---|---|---|
| 체적 의미로 쓰이는 `*SET_PART_LIST`·`_TITLE` | 죽은 PID 를 **층 PID 전부**로 바꿉니다(한 줄 8개 규칙을 지켜 줄을 늘립니다) | 죽은 PID 를 **합친 PID 하나**로 바꿉니다 |
| `*SET_PART_COLUMN` | 죽은 PID 줄을 **층 수만큼 복제**합니다(딸린 칸은 그대로 복사) | 합친 PID 줄 하나로 바꿉니다 |
| tied 계열 접촉 — `*CONTACT_*TIED*`·`*TIEBREAK*`·`*SPOTWELD*`·`*CONTACT_CONSTRAINT_*` | 상대측(SURFB) 기하를 적층 축에 투영해 **층이 유일하게 정해질 때만** 그 층으로 옮깁니다. 애매하거나 shell 층이 섞이면 옮기지 않고 보고만 합니다(`left`) | 옮기지 않고 보고만 합니다(`left`) — 합쳐진 파트에서 원 파트의 면을 특정할 수 없습니다 |
| 한 세트를 tied 와 체적 소비자가 함께 쓰는 경우 | 세트를 **복제해 가릅니다**(새 SID 를 발급해 tied 쪽만 그 층을 담습니다) | 해당 없음(새 PID 가 하나뿐입니다) |
| 그 밖의 접촉 — AUTOMATIC·ERODING·SINGLE_SURFACE 등 | 모든 층이 solid 일 때 **층 전부를 담은 새 세트**로 바꾸고 STYP 를 3→2 로 고칩니다 | 합친 PID 로 바꿉니다 |
| 스칼라 PID 칸 — `*DAMPING_PART_MASS`·`_STIFFNESS`, `*DATABASE_HISTORY_PART`, `*MAT_ADD_THERMAL_EXPANSION`, `*PART_MOVE`, `*BOUNDARY_PRESCRIBED_MOTION_RIGID`, `*DEFORMABLE_TO_RIGID`, `*INITIAL_VELOCITY_GENERATION` 의 PID 칸 | **`manual`(직접 고치세요)** — 칸 하나에 층 N 개를 담을 수 없습니다 | **옮깁니다** — 새 PID 가 하나뿐이라 칸에 그대로 들어갑니다. `*MAT_ADD_THERMAL_EXPANSION` 만은 계수를 섞은 새 카드를 쓰고 옛 카드를 지웁니다([§43.9](#439-merge--적층-파트-균질화-병합)). 키워드의 첫 줄만 옮기고, 아래로 쌓은 줄과 칸을 어긋나게 적은 줄은 `manual` 입니다 |
| 같은 카드의 첫 칸이 파트가 아닌 꼴(2026-12-28) — `*INITIAL_VELOCITY_GENERATION` 의 STYP 1(파트 세트) · 3(절점 세트)과 `_START_TIME`, `*PART_MOVE` 의 IFSET 1, `*DEFORMABLE_TO_RIGID` 의 PSET, `_AUTOMATIC` 의 첫 줄(스위치 세트), `*CONSTRAINED_RIGID_BODIES_SET` 의 둘째 칸 | 말하지 않습니다 | 고치지 않습니다 — 이 전 판은 세트 번호가 합친 PID 와 같은 수면 새 PID 로 바꿔 썼습니다(rc 0) |
| 절점 · 세그먼트 · 요소 세트 `_GENERAL` 이 파트로 고르는 줄(PART · DPART …)(2026-12-25 — 전엔 말하지 않아 세트가 말없이 비었다) | `manual` | `manual` |
| `*ELEMENT_MASS` | `manual` — `집중질량을 층에 나눌 수 없습니다 — 직접 배분하세요` | merge 에서도 옮기지 않고 `manual` 로 남깁니다. LS-DYNA `*ELEMENT_MASS` 는 `EID, 노드 ID, MASS, PID` 이고 `*ELEMENT_MASS_PART` 는 `PID, MASS` 라 변형마다 PID 칸 자리가 다릅니다 — 잘못 짚으면 노드 ID 를 덮어쓰므로 집중질량은 직접 배분하세요 |
| `*CONSTRAINED_RIGID_BODIES` 의 두 칸이 모두 죽은 경우 | `manual` | 옮기지 않고 보고만 합니다(`left`) — 합치면 자기 자신을 가리키게 됩니다 |
| `EID` 축 — `*SET_SOLID`·`_SHELL`·`_BEAM`·`_TSHELL`, `*INITIAL_STRESS_*`, `*INITIAL_STRAIN_SOLID`, `*DATABASE_HISTORY_SOLID` 등 | `manual` — 초기 응력 · 변형률은 요소마다 머리 줄의 첫 칸만 번호입니다. 응력값과 `_SET` 의 세트 번호는 지운 요소와 같은 수여도 말하지 않습니다(2026-12-28 — 이 전 판은 `manual` 이었습니다) | `manual` |
| `NODE` 축 — 매개변수(`&n1`)로 적은 칸(2026-12-28) | `manual` — 글자를 그대로 둡니다. 정수를 실수 꼴(`1717.0`)로 적은 칸은 정수처럼 옮깁니다 | 같습니다 |
| `NODE` 축 — `*SET_NODE_LIST`(`_TITLE` 포함) 의 구성원 | 지운 중간면 노드와 **좌표가 똑같은 새 층 노드가 딱 하나** 있을 때만 그 노드로 바꿉니다(`moved`). 그 밖에는 `manual` | `manual` |
| `NODE` 축 — `*SET_SEGMENT`(`_GENERAL` 의 SEG · DSEG 줄도 · 2026-12-23), `*BOUNDARY_SPC_NODE`, `*SET_NODE_LIST_GENERATE`, 그 세트를 쓰는 `*CONSTRAINED_NODAL_RIGID_BODY` | `manual` | `manual` |
| `NODE` 축 — 온도 · 열 하중 · 이력 `_ID` · `_LOCAL` · 선형 구속 · 점용접의 절점(2026-12-21) | 같은 자리의 새 층 노드가 있으면 번호만 바꾸고(`moved`), 아니면 줄을 그대로 두고 `manual` | `manual` |
| `NODE` 축 — `*LOAD_NODE_POINT` · `*INITIAL_VELOCITY_NODE` · `*CONSTRAINED_EXTRA_NODES_NODE` · `*BOUNDARY_PRESCRIBED_MOTION_NODE` · `*DATABASE_HISTORY_NODE` · `*SET_NODE_GENERAL` 의 NODE 줄 · CNRB 의 PNODE · `*DEFINE_COORDINATE_NODES` | 위 「지운 노드를 가리키는 자리 정리」 대로 옮기거나 치웁니다(PNODE · 좌표계는 `manual`) · `*LOAD_NODE_POINT` 의 M1 … M3 은 NID 와 함께 옮기고, 옮길 자리가 없으면 줄을 두고 `manual` 입니다(NID 가 옮겨지지 않으면 줄을 뺍니다) | `manual`(2026-12-22 — 이 전 판은 말이 없었다) |
| `NODE` 축 — 이름이 갈린 변종(`_ID` · `_BIRTH_DEATH` …) · 조인트 · 보 · 이산 · 안전띠 요소 · 세그먼트 하중 · 열 경계 · 리벳 · 일반 용접 · 센서 · 강체의 INERTIA NODEID …(2026-12-22) | 한 칸 카드의 변종과 보 · 이산 · 안전띠 요소는 `manual`, 나머지는 같은 자리의 새 층 노드가 있으면 번호만(`moved`) 없으면 `manual` | `manual`(이 전 판은 말이 없었다) |
| `*CONSTRAINED_INTERPOLATION` 의 절점 칸(2026-12-23) · ITYP 1 의 독립 절점 세트(2026-12-22) | 옮길 수 없는 노드를 담으면 파일을 쓰지 않고 rc=1 | 위 줄과 같다(세트의 구성원은 `manual`) |
| 칸 뜻이 카드마다 다른 키워드 — `*DEFINE_FRICTION`, `*ALE_*`, `*CONSTRAINED_LAGRANGE_IN_SOLID`, `*RIGIDWALL_*`, `*AIRBAG_*`, `*SET_PART_*_GENERATE` | `unknown` — `_GENERATE` 는 범위의 끝값이거나, 범위 안에 비운 PID 가 들고 새 PID 가 하나라도 빠질 때입니다. SID 줄의 속성 칸(DA1 ~ DA4)은 보지 않습니다(2026-12-28 — 이 전 판은 끝값과 속성 칸만 견주었습니다) | `unknown` |
| 파트 번호 칸이 없는 하중 · 경계 카드(2026-12-26) — `*LOAD_SEGMENT_SET`·`_NODE_…`·`_BODY_X`…·`_THERMAL_…`, `*BOUNDARY_SPC_NODE`·`_SPC_SET`·`_TEMPERATURE_…`·`_CONVECTION_…`·`_FLUX_…` 등 | 말하지 않습니다 — 곡선 · 세트 번호가 비운 PID 와 같은 수일 뿐입니다(Vol_I 5 장 · 33 장의 카드 표). 전 판은 `maybe` 로 의심했습니다 | 같습니다 |
| 면 둘(SURFA · SURFB) 대신 파트를 적는 접촉(2026-12-26) — `*CONTACT_ENTITY`·`_GEBOD_…`·`_SPG`·`_GUIDED_CABLE` 의 파트 칸 | `maybe` — 칸은 그대로 둡니다 | 같습니다 |
| 화이트리스트 밖의 그 밖 키워드 | `maybe` — **rc 에는 넣지 않습니다** | `maybe` |
| 덱에 `*INCLUDE` 가 있는 경우 | 소비자를 다 볼 수 없어 세트를 펴지 않고 **보고만** 합니다(`left`) | 같습니다 |

> **`*INCLUDE` 가 있으면 '0 건' 을 믿지 마세요** — 인클루드 파일 안에서 빈 PID·지운 요소를 가리키는 자리는 읽지 않습니다.
> 지운 노드를 가리키는 자리는 `assemble` 의 merge 가 다 읽고, restack 은 줄마다 노드 칸이 있는 카드(온도 · 선형 구속 · 점용접 …)만 읽습니다.
> 단독 merge 는 인클루드를 읽지 않습니다. 무엇을 읽지 않았는지 `[ALL] *INCLUDE (left)` 한 줄로 알립니다(2026-12-22 — 전엔 읽은 갈래도 「읽지 않았습니다」 였다).

### `$ KOOREMAPPER-PIDREF` 블록 읽는 법

못 옮긴 자리가 남든 아니든, 발견이 하나라도 있으면 출력 덱의 **머리(`*KEYWORD` 바로 뒤)** 에
`$ KOOREMAPPER-PIDREF` 주석 블록이 들어갑니다(1열의 `*KEYWORD` 줄 — `*KEYWORD` 가 없는 덱이면 단독 merge 는 원래 줄 다 뒤 · assemble 은
맨 앞이고, 제목 같은 데 들여 쓴 「  *KEYWORD…」 글 뒤가 아니다 · 2026-12-05). 콘솔은 상위 20 건만 보이고 접지만,
이 블록에는 **발견을 전부** 적습니다. 발견이 0 건이면 블록도 없습니다(예전 출력과 바이트 그대로 같습니다).

실제 출력입니다(아래 "빈 파트 참조 예제" 의 덱 머리).

```
*KEYWORD
$ KOOREMAPPER-PIDREF: 5 reference(s) — restack/merge 가 비운 PID·지운 요소·지운 노드를 가리키던 자리입니다 (옮김 3, 못 옮김 2)
$ KOOREMAPPER-PIDREF: 등급 moved=이 덱에서 옮겼습니다, left=옮기지 못했습니다(이유가 붙습니다), manual=직접 고치세요, unknown=칸 자리 미확정, maybe=화이트리스트 밖(칸 뜻 미확인 — rc 에는 넣지 않습니다)
$ KOOREMAPPER-PIDREF: 줄 번호는 이 op 가 읽은 입력 덱 기준입니다(이 블록과 이관으로 늘어난 줄만큼 아래로 밀려 있습니다)
$ KOOREMAPPER-PIDREF [PID] line 70 *SET_PART_LIST (moved): 세트 300: 죽은 PID 를 층 PID 2개 전부로 바꿨습니다(구성원 2개)
$ KOOREMAPPER-PIDREF   |          1
$ KOOREMAPPER-PIDREF [PID] line 75 *CONTACT_TIED_SURFACE_TO_SURFACE (moved): slave part 1 → 층 2(PID 4) 로 바꿨습니다(상대측 기하를 적층 축에 투영해 층이 하나로 정해졌습니다)
$ KOOREMAPPER-PIDREF   |          1         2         3         3
$ KOOREMAPPER-PIDREF [PID] line 78 *CONTACT_AUTOMATIC_SURFACE_TO_SURFACE (moved): slave part 1 → 층 PID 2개를 담은 새 세트 301 (STYP 3→2) 로 바꿨습니다
$ KOOREMAPPER-PIDREF   |          1         2         3         3
$ KOOREMAPPER-PIDREF [PID] line 80 *DAMPING_PART_MASS (manual): `_SET` 변형으로 바꾸고 전 층 세트를 주세요
$ KOOREMAPPER-PIDREF   |          1       0.0
$ KOOREMAPPER-PIDREF [PID] line 82 *DATABASE_HISTORY_PART (manual): 층 PID 를 목록에 더하거나 `_SET` 변형으로 바꾸세요
$ KOOREMAPPER-PIDREF   |          1
$ KOOREMAPPER-PIDREF-END
```

한 발견은 **두 줄**입니다 — 첫 줄이 `[축] line N 키워드 (등급): 무엇을 했는지 / 왜 못 했는지`,
둘째 줄(`|` 로 시작)이 그 줄의 원문입니다.

**표 12-4. `$ KOOREMAPPER-PIDREF` 등급 다섯 개.**

| 등급 | 뜻 | rc 에 넣는가 |
|---|---|---|
| `moved` | 이 덱에서 실제로 옮겼습니다. 더 할 일이 없습니다 | 아니오 |
| `left` | 옮길 수 있는 자리였지만 옮기지 못했습니다. 이유가 뒤에 붙습니다 | **예** |
| `manual` | 도구가 옮길 수 없는 자리입니다. 직접 고치세요 | **예** |
| `unknown` | 칸 뜻이 카드마다 달라 자리를 확정하지 않았습니다. 그 줄을 직접 확인하세요 | **예** |
| `maybe` | 화이트리스트 밖이라 칸 뜻을 확인하지 않았습니다. 값이 우연히 같기만 해도 걸립니다 | **아니오** |

> **줄 번호는 입력 덱 기준입니다.** 출력 덱에서 같은 번호를 찾으면 엉뚱한 줄이 나옵니다 —
> 이 블록과 이관으로 늘어난 줄만큼 아래로 밀려 있습니다.
> 위 예의 `line 70` 은 **입력** `model.k` 의 70 행(`*SET_PART_LIST` 의 구성원 줄)입니다.

> `maybe` 를 rc 에서 뺀 이유는 오탐입니다 — 화이트리스트 밖 줄의 아무 정수 칸이나 죽은 PID 와 견주므로,
> 흔한 `target_pid: 1` 이면 `*DEFINE_BOX` 의 상자 번호 같은 값이 그대로 걸립니다.
> 보고는 남기되 rc 는 올리지 않습니다.

> **실수 꼴로 적은 번호(2026-12-28).** 번호 칸의 `40.0` · `4.0e1` 은 40 입니다 — 정수로 적은 카드와 똑같이 옮기거나 말합니다(restack · merge · fillet · cnrb2spring · place_fragment).
> 이 전 판은 숫자 글자로만 적은 칸을 읽어, 그렇게 적은 세트 · 접촉 · 초기 속도 · 강제 운동 · 파트 이력 · 강체 묶음 · `*CONTACT_ENTITY` 가 종료 코드 0 으로 빈 파트를 가리킨 채 남았습니다.
> 칸 뜻을 모르는 줄(`unknown` · `maybe`)은 정수로 적은 칸만 봅니다(배율 `1.0` 은 파트 1 이 아닙니다). 회귀 `test_pid_cell_real_form.py`.

> **`*ELEMENT_MASS` 의 칸(2026-12-28).** 그 카드의 칸 표(EID · 노드 ID · MASS 16 칸 · PID, `_PART` 는 첫 칸이 PID)로 파트 칸과 노드 칸만 봅니다(restack · merge · fillet ·
> place_fragment). 이 전 판은 10 칸으로 자른 칸을 모두 견주어 요소 번호 · 질량값 · 곡선 번호 · 세트 번호가 빈 파트나 지운 요소와 같은 수면 멀쩡한 덱을 종료 코드 1 로 끝냈고,
> 여덟 자리 노드 번호는 칸이 어긋나 지운 노드에 붙은 질량을 말없이 남겼습니다. 칸 표에 맞춰 쓰지 않은 줄(10 칸씩 맞춘 줄 등)은 이 전 판과 같이 줄의 정수를 모두 견줍니다.
> 단독 `merge` 는 질량이 쓰는 노드를 남깁니다. 그 노드를 쓰던 요소가 모두 합쳐졌으면 질량이 새 메시와 이어지지 않으므로 그 줄을 말하고 종료 코드 1 입니다(이 전 판은 노드 번호가 지운
> 요소 번호와 우연히 같을 때만 말했습니다). 회귀 `test_dead_ref_mass_cells.py`.

> **매개변수로 적은 번호(2026-12-28).** 번호 칸의 `&변수` · `<식>` 은 덱과 인클루드의 `*PARAMETER` 값으로 풀어 봅니다. 푼 값이 비운 파트(지운 노드 · 요소)면 그 줄을 원래 글과 푼 값으로 말하고
> 종료 코드 1 입니다(restack · merge · cnrb2spring · place_fragment, `pid_refs: warn` 이면 0). 줄은 고쳐 쓰지 않습니다 — 변수 하나를 여러 카드가 나눠 쓰기 때문입니다. `fillet` 은 파트 세트에
> 새 파트를 더하고 접촉은 그 칸만 새 세트로 바꿉니다. 값을 하나로 정하지 못한 칸은 그 줄 번호를 `[WARN]` 으로 적습니다(종료 코드는 그대로). 이 전 판은 모두 말없이 종료 코드 0 이었습니다.
> 회귀 `test_dead_ref_parameter.py`.

### `pid_refs` — 못 옮긴 자리가 남았을 때의 종료 코드

**표 12-5. `pid_refs` 키 — 값·기본값·쓰는 자리.**

| 항목 | 내용 |
|---|---|
| 값 | `strict`(기본) 또는 `warn` **둘뿐** |
| 기본값 | `strict` — 못 옮긴 자리(`left`·`manual`·`unknown`)가 남으면 **rc=1**. 덱은 씁니다 |
| `strict` 이고 restack 대상의 `*PART` 카드가 인클루드에만 있을 때 | **rc=1 + 출력 파일 없음** — 그 파일은 고치지 않아 빈 파트가 늘 남기 때문입니다. 글이 파일 이름과 `flatten_includes: true` 를 말합니다(2026-12-26 — 이 전 판은 덱을 쓴 뒤 rc=1 이었습니다). 그 카드의 번호가 `&변수` 나 `<식>` 이면 `*PARAMETER` 의 값으로 보고, 값을 하나로 정하지 못하면 그 이름을 말하고 멈춥니다(2026-12-28) |
| `warn` | **같은 보고**를 하고 **rc=0** 으로 끝냅니다. 기존 파이프라인의 탈출구입니다 |
| 쓰는 자리 | `assemble` 의 `operations[]` 항목(`- type: restack`·`- type: merge`)과, 단독 `restack`·`merge` YAML 의 **op 수준**(최상위 키) |
| 그 밖의 값 | **rc=1 + 출력 파일 없음** — `invalid pid_refs 'loose' (must be one of strict, warn)` |

```yaml
model: model.k
output: stacked.k
target_pid: 1
direction: z
pid_refs: warn            # strict(기본) | warn — op 수준(최상위) 키다
layers:
  - title: L1
    thickness: 1.0
    material_card: |
      *MAT_ELASTIC
      $#     mid        ro         e        pr
        MID001  7.85E-09    210000       0.3
  - title: L2
    thickness: 1.0
    material_card: |
      *MAT_ELASTIC
      $#     mid        ro         e        pr
        MID002  7.85E-09    210000       0.3
```

> **rc=1 을 기본으로 둔 이유** — pyKooCAE 체인과 플랫폼 워커는 **종료 코드로만** 성공을 판정합니다.
> rc=0 이면 콘솔 경고가 자동화에 아예 보이지 않은 채 그 덱이 그대로 솔버까지 갑니다.

rc=1 일 때의 마지막 출력입니다(위 예제 덱에서 `pid_refs` 를 빼거나 `strict` 로 둔 경우 — 위 YAML 그대로는 `warn` 이라 rc=0 입니다).

```
[ERROR] restack/merge 가 비운 PID·지운 요소·지운 노드를 아직 가리키는 자리가 2 건 남았습니다 — 덱은 stacked.k 에 썼지만 그대로 풀면 그 조건들이 아무 일도 하지 않습니다.
  [PID] line 80 *DAMPING_PART_MASS (manual): `_SET` 변형으로 바꾸고 전 층 세트를 주세요
  [PID] line 82 *DATABASE_HISTORY_PART (manual): 층 PID 를 목록에 더하거나 `_SET` 변형으로 바꾸세요
  전체 목록은 덱 머리의 $ KOOREMAPPER-PIDREF 블록에 있습니다. 알고도 넘기려면 pid_refs: warn 을 주세요(같은 보고, rc=0).
```

> `pid_refs: warn` 을 줘도 `[WARN] …` 요약 안의 **"못 옮긴 자리가 남아 rc=1 로 끝냅니다"** 줄은 그대로 나옵니다 —
> 같은 보고를 그대로 내기 때문입니다. 실제 종료 코드는 0 이고, `[ERROR]` 마무리 줄은 나오지 않습니다.

### `--strict-no-write` — 못 옮긴 자리가 남으면 아무것도 쓰지 않기 (2026-12-03)

**플래그로만 켭니다** — 명령줄 `--strict-no-write` 또는 YAML 맨 위 `strict_no_write: true`(둘 중 하나면 켜집니다). `restack` · `merge` ·
`assemble` · `cnrb2spring` 이 받습니다. `pid_refs: strict`(기본)에서 못 옮긴 자리가 남으면 **덱 · dynain · IGA 를 하나도 쓰지 않고**
종료 코드 1 입니다 — 이미 있던 산출 파일도 그대로 둡니다. 덱 머리에 실리던 `$ KOOREMAPPER-PIDREF` 블록은 **콘솔로** 같은 줄 그대로
내고, 마지막 줄은 `[ERROR] … --strict-no-write — … 덱 · dynain · IGA 를 하나도 쓰지 않았습니다 …` 한 줄입니다.

```bash
KooRemapper restack stacked.yaml --strict-no-write
```

- **없으면 오늘과 같습니다** — 덱을 쓰고 종료 코드 1(위 표). `pid_refs: warn` 은 플래그가 있어도 그대로입니다(덱을 쓰고 종료 코드 0).
- `strict_no_write` 에 참 · 거짓(`true` · `false` · `yes` · `no` · `on` · `off` · `1` · `0`) 말고 다른 값을 주면 종료 코드 1 입니다.
  `assemble` 은 **맨 위**에서만 읽습니다 — `operations[]` 항목 안에 두면 쓰지 않고 「맨 위 키 strict_no_write 는 operations[] 항목 안에서 읽지
  않는다」 경고 한 줄입니다(2026-12-04 · 이 전 판은 말없이 버렸습니다).
- **모르는 플래그는 종료 코드 1**(2026-12-04): 네 명령에 `--strict-nowrite` 같은 오타 · `-x` 를 주면 `[ERROR] Unknown option: <플래그> — …` 로
  아무것도 하지 않습니다(extract-surface · neutralaxis 의 모르는 플래그와 같은 규칙). 이 전 판은 설정 경로 뒤의 오타를 말없이 버려 플래그
  없이 돌았습니다.
- `assemble` 은 그 자리를 낸 처리 **바로 뒤에** 멈춥니다 — 뒤 처리가 battery 덱 같은 곁 파일을 쓰기 전입니다. 뒤에 `pid_refs: warn` 인
  restack · merge · fillet 이 있으면 끝 판정이 바뀔 수 있어 끝까지 간 뒤 판정합니다(fillet 은 2026-12-06 — 빠져 있어 그 꼴은 플래그를 주면
  첫 처리 뒤 종료 코드 1 이었다). **앞 처리가 이미 쓴 곁 파일**(battery 덱 · warpage 진단 셋)은
  **이 실행이 쓴 것만 지웁니다**(2026-12-03 · 사용자 결정 「이번 실행이 쓴 것은 지운다」) — 쓰기 직전에 그 자리에 파일이 있었는지 적어 두고,
  없던 것은 지우고 `지움: <경로>` 로, 실행 전부터 있던 것은 지우지 않고(이 실행이 덮어쓴 채) `남김: <경로>` 로 콘솔에 냅니다(경로는 실행이 쓴
  그대로 · 마지막 줄은 그대로 `[ERROR]`). warpage 진단 셋이 만든 폴더(`debug_prefix` 의 없던 폴더)도 지운 뒤 비면 `지움: <폴더>/` 로 지웁니다.
  고치기 전엔 그 곁 파일이 남았습니다(덱 · dynain 은 원래부터 쓰지 않았다).
  ★자리는 절대 · 정규화 경로로 봅니다(2026-12-04) — 같은 파일을 `dw/x` · `./dw/x` 로 두 번 써도 한 자리입니다(이 전 판은 뒤 이름을 「실행 전부터
  있던 것」 으로 보아 남겼습니다). 그 자리에 미리 둔 **심볼릭 링크는 따라가지 않고** 링크 자체를 「실행 전부터 있던 것」 으로 남기고(`남김`),
  끊긴 링크였으면 이 실행이 그 링크로 만든 대상 파일을 지웁니다(`지움: <대상>` — 이 전 판은 끊긴 링크를 없던 자리로 보아 링크를 지우고
  만든 파일은 남겼습니다).
  ★플래그로 돈 실행이 **뒤 처리의 실패 · 덱 쓰기 실패로 멈출 때도** 같게 지웁니다(2026-12-04 — restack 이 못 옮긴 자리를 남기고 battery 가 덱을
  쓴 뒤 `pid_refs: warn` 인 merge 가 없는 PID 로 실패하면 이 전 판은 battery 덱을 남겼습니다). 마지막 줄은 그 실패의 `[ERROR]` 입니다. 플래그가
  없으면 예전처럼 실패해도 곁 파일은 남습니다.
- `cnrb2spring` 은 원래부터 strict 에서 남은 자리가 있으면 아무것도 쓰지 않습니다(종료 코드 1). 플래그를 주면 목록(`$ KOOREMAPPER-PIDREF`
  · `$ KOOREMAPPER-SETREF`)을 콘솔로 다 냅니다.
- 덱 계약 2차 계획 P1-11 의 「dangling 이면 덱을 아예 안 쓴다」 를 확인 전에는 플래그로만 넣은 것입니다(기본값은 오늘과 같다). 회귀
  `test_strict_no_write.py`.

### 빈 파트 참조 예제 (2026-09-18 실행 확인)

`lx=20, ly=10, lz=2`, `2×2×2` 박스(PID 1)에 이웃 파트 PID 2(z=2..3)를 붙이고 아래 카드를 넣은 덱 `model.k` 를
2 층으로 restack 한 결과입니다.

```
*SET_PART_LIST
       300
         1
*LOAD_BODY_PARTS
       300
*CONTACT_TIED_SURFACE_TO_SURFACE
$#   ssid      msid     sstyp     mstyp
         1         2         3         3
*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE
$#   ssid      msid     sstyp     mstyp
         1         2         3         3
*DAMPING_PART_MASS
         1       0.0
*DATABASE_HISTORY_PART
         1
```

```
  [WARN] restack: PID 1 가 빈 파트가 됐습니다 — 지워진 PID·요소·노드를 가리키던 자리 5 건 — 옮긴 것 3 건, 못 옮긴 것 2 건 (새 층 PID: 3,4)
    [PID] line 70 *SET_PART_LIST (moved): 세트 300: 죽은 PID 를 층 PID 2개 전부로 바꿨습니다(구성원 2개)
        |          1
    [PID] line 75 *CONTACT_TIED_SURFACE_TO_SURFACE (moved): slave part 1 → 층 2(PID 4) 로 바꿨습니다(상대측 기하를 적층 축에 투영해 층이 하나로 정해졌습니다)
        |          1         2         3         3
    [PID] line 78 *CONTACT_AUTOMATIC_SURFACE_TO_SURFACE (moved): slave part 1 → 층 PID 2개를 담은 새 세트 301 (STYP 3→2) 로 바꿨습니다
        |          1         2         3         3
    [PID] line 80 *DAMPING_PART_MASS (manual): `_SET` 변형으로 바꾸고 전 층 세트를 주세요
        |          1       0.0
    [PID] line 82 *DATABASE_HISTORY_PART (manual): 층 PID 를 목록에 더하거나 `_SET` 변형으로 바꾸세요
        |          1
    못 옮긴 자리가 남아 rc=1 로 끝냅니다(덱은 씁니다). pid_refs: warn 을 주면 같은 보고를 하고 rc=0 으로 끝냅니다.
```

- tied 접촉은 상대(PID 2, z=2..3)가 적층 위쪽에만 닿아 **층 2 로 유일하게 정해졌습니다.**
  상대가 여러 층에 걸치면 옮기지 않고 이유를 적습니다 —
  `상대측이 층 1,2 에 걸쳐 층이 하나로 정해지지 않습니다 — 전 층으로 펴면 내부 계면까지 묶입니다`.
- AUTOMATIC 접촉은 tied 가 아니므로 층 전부를 담은 **새 세트 301** 을 만들고 STYP 를 3→2 로 고칩니다.
- 감쇠·이력은 칸이 하나라 층 2 개를 담을 수 없어 `manual` 로 남고, 그래서 **rc=1** 입니다.

### 재질 카드 — MID 칸과 제목 줄

- **MID 칸에 숫자를 직접 적으면 그 번호를 그대로 씁니다.** 이미 쓰이는 번호면 새 번호를 발급하고 알립니다.

  ```
    Restack layer 2: material MID 90 is already in use -> assigned MID 91
  ```

  위는 두 층이 모두 MID 칸에 `90` 을 적은 경우입니다 — 층 1 은 MID **90** 을 그대로 받고, 층 2 는 **91** 을 받습니다.
  숫자가 아닌 라벨(`MID001` 등)은 예전처럼 층마다 새 MID 로 바뀝니다.

- **`*MAT_..._TITLE` 카드에 제목 줄이 없으면** 데이터 줄을 제대로 읽고 `[WARN]` 을 낸 뒤
  **빠진 제목 줄을 층 제목으로 채워** 내보냅니다(`title` 키가 없으면 `Restack Layer N`).

  ```
    [WARN] Restack layer 1: *MAT_..._TITLE card had no title line -> filled it with 'SKIN' (the line after *MAT_..._TITLE is read as the title, so the data line was being eaten)
  ```

  `*MAT_..._TITLE` 다음 첫 줄은 제목으로 읽히므로, 제목 줄이 없으면 데이터 줄이 제목으로 먹혀 그 재질이 등록되지 않습니다.
  예전에는 경고 없이 그렇게 나갔습니다.

  > **이 자동 보충은 데이터 줄이 하나뿐인 카드에서만 동작합니다 (2026-09-18 실행 확인).**
  > 빠진 제목 줄은 '키워드 줄 뒤 비주석 줄이 하나뿐인가' 로 찾습니다. 그래서
  > `*MAT_RIGID_TITLE`·`*MAT_PIECEWISE_LINEAR_PLASTICITY_TITLE` 처럼 **데이터 줄이 두 줄 이상인 카드**에서
  > 제목 줄을 빠뜨리면 탐지하지 못하고, 첫 데이터 줄이 제목으로 먹힌 채 둘째 줄이 데이터 줄로 읽힙니다 —
  > `*PART` 의 mid 칸에 엉뚱한 값이 들어가고(둘째 줄 첫 칸이 정수면 조용히, 실수면
  > `material_card MID field reads '0.0'` 으로 rc=1), 제목 줄도 채워지지 않습니다.
  > **데이터 줄이 두 줄 이상인 `*MAT_..._TITLE` 카드에는 제목 줄을 반드시 적으세요.**

- **구조가 깨진 카드는 rc=1 입니다** — `*MAT` 키워드 줄이 없거나, 키워드 줄 뒤에 데이터 줄이 아예 없는 경우입니다.

  ```
  [ERROR] [restack] Operation 1: layer 1 material_card *MAT 키워드 줄이 없습니다 / no '*MAT...' keyword line
  [ERROR] [restack] Operation 1: layer 1 material_card 키워드 줄 뒤에 데이터 줄이 없습니다 — MID 를 쓸 자리가 없어 mid 0 덱이 됩니다 / no data line after the keyword line
  ```

- 층 카드도 `offset`·CZM 과 같은 **MaterialCardValidator** 를 거칩니다.
  **물성 지적은 `[WARN]` 으로만** 내리고 덱은 그대로 씁니다(rc=0) — 임의의 물성 카드를 넣는 restack 을 막지 않기 위해서입니다.

  ```
    [WARN] Restack layer 1 material_card: *MAT_ELASTIC: Expected at least 4 fields (MID, RO, E, PR), found 3
  ```

### 강체 파트는 restack 을 거절한다

대상 파트가 **강체**면 층을 나누기 전에 rc=1 로 멈춥니다. 예전에는 경고 한 줄 없이
강체 구속도 박아 둔 질량도 사라진 변형체 여러 층이 나갔습니다.

```
[ERROR] restack: PID 1 는 *MAT_RIGID(MID 1) 강체 파트입니다 — 층을 나누면 강체 구속이 사라지고 변형체 여러 층이 됩니다. 강체를 유지하려면 restack 대신 두께를 직접 바꾸세요 / cannot restack a rigid part
[ERROR] restack: PID 1 에는 *PART_INERTIA 가 걸려 있습니다 — 그 카드의 질량·관성은 새 층으로 나눌 수 없습니다. 층을 나누려면 *PART_INERTIA 를 먼저 푸세요 / cannot restack a *PART_INERTIA part
```

거절 조건은 둘입니다 — 파트의 MID 가 `*MAT_RIGID`(= `*MAT_020`)이거나, 그 파트에 `*PART_INERTIA` 가 걸린 경우입니다.
강체를 옵션이 붙은 카드(`*PART_CONTACT` …)로 적었거나 한 `*PART_INERTIA` 아래 둘째로 쌓았어도 같습니다(2026-12-26 — 이 전 판은 그 둘을 말없이 나눴습니다 · 종료 코드 0). 회귀 `test_part_card_places.py` R.
`*PART` 의 번호 · MID 나 `*MAT_RIGID` 의 MID 를 `&변수` · `<식>` 으로 적었거나 재질 카드가 인클루드에 있어도(그 MID 가 변수라도) 같습니다(2026-12-28 — 이 전 판은 말없이 나눴습니다). `*PARAMETER` 에서 값을
하나로 정하지 못하면 강체인지 보지 못했다고 `[WARN]` 으로 말합니다. 회귀 `test_part_card_parameter.py`.

### 새 층이 물려받는 것 — ELFORM·HGID·TMID

**표 12-6. 새 층이 원 파트에서 물려받는 값.**

| 값 | 어디서 | 물려받는가 |
|---|---|---|
| `ELFORM` | 원 `*SECTION_SOLID`/`*SECTION_SHELL` 의 칸 1 | **같은 요소 종류일 때만** 물려받습니다. 같은 실행의 앞 단계(elform · matswap)가 바꿨으면 바꾼 값입니다. 음수(−1 · −2 · −16 …)도 그대로입니다(2026-12-26 — 이 전 판은 솔리드 1 · 셸 2 로 적었습니다 · 회귀 `test_section_users_elform.py`) |
| 두께 셸의 `ELFORM` | 원 `*SECTION_TSHELL` 의 칸 1 | 두께 셸 파트를 두께 셸 층으로 나눌 때 물려받습니다(2026-12-26 — 이 전 판은 늘 1 로 적었습니다 · 회귀 `test_unused_settings.py` T) |
| `*PART_CONTACT` 의 마찰 줄 | 원 `*PART` 카드의 옵션 줄 | **물려받지 않습니다** — `[WARN]` 으로 말합니다. 접촉 카드의 FS 가 −1 이면 새 층에는 마찰 값이 없으니 새 층의 `*PART` 를 `*PART_CONTACT` 로 적어 줍니다 |
| `HGID` | 원 `*PART` 카드의 5번째 칸 | 물려받습니다(0 이 아닐 때). 옵션이 붙은 카드(`*PART_CONTACT` …)의 값도 받습니다(2026-12-26 — 이 전 판은 받지 않았다 · TMID 도 같다) |
| `TMID` | 원 `*PART` 카드의 8번째 칸 | 물려받습니다(0 이 아닐 때) |
| `EOSID` | 원 `*PART` 카드의 4번째 칸 | **물려받지 않습니다** — 상태방정식은 원 재질에 매인 것이고 새 층은 새 MID 를 받습니다 |

`solid` ↔ `tshell` 은 같은 ELFORM 번호라도 뜻이 다른 정식이므로 넘기지 않습니다 —
`*SECTION_SOLID` ELFORM 2 인 파트를 `element_type: tshell` 로 restack 하면 새 `*SECTION_TSHELL` 은 ELFORM **1** 로 태어납니다.

원 `*PART` 의 번호 · SECID · HGID · TMID 를 `&변수` · `<식>` 으로 적었어도 그 값으로 물려받습니다(2026-12-28). 이 전 판은 그 파트를 찾지 못해 새 층이 말없이 `ELFORM` 1 로 태어나고 `HGID` · `TMID` 를 잃었습니다
— 그렇게 적은 덱에서 만든 층은 다시 만들어야 합니다. 회귀 `test_part_card_parameter.py`.

물려받을 `HGID`·`TMID` 가 없으면 예전과 같은 **세 칸짜리** `*PART` 카드를 씁니다(출력이 바뀌지 않습니다).
있으면 여덟 칸 카드로 바뀝니다.

```
*PART
L1
$#     pid     secid       mid     eosid      hgid      grav    adpopt      tmid
         2         2        90         0         7         0         0         9
```


### 새 층 경계면 절점은 기둥 두 끝을 부모로 (2026-12-19 · 사용자 결정 A2)

restack 이 기둥(아랫면 절점 · 윗면 절점) 사이에 새로 지은 층 경계면 절점과 셸 층의 가운데 면 절점은 그 기둥의 두 끝을 부모로 K23 규칙(§39
「새 절점의 부모 절점 규칙」)을 따릅니다 — 두 끝이 모두 든 목록 절점 세트에 들고, `*INITIAL_VELOCITY_NODE` 는 기둥 위 선형 보간으로 · SPC 는 두 끝이
함께 막은 자유도로 줄을 받습니다. 지운 중간면 절점과 같은 자리에 생긴 새 절점은 예전처럼 그 자리에서 옮기고(이미 든 멤버 · 줄은 다시 넣지 않는다).
이 전 판은 새 층 절점이 세트 · 초기 속도에 없어 낙하 속도를 준 파트를 restack 하면 안쪽 절점이 0 에서 출발했습니다(종료 코드 0). 회귀
`test_new_node_refs.py` K-11.

---

## 13. bend — 굽힘 변형 + 초기 응력

### 용도
처짐 함수 w(x₁, x₂)로 기술되는 굽힘을 파트에 적용합니다.
변형(deform) 또는 응력(stress) 모드 선택 가능.

### 사용법

```bash
KooRemapper.exe bend <config.yaml>
```

### YAML 형식

```yaml
base_model: flat.k
output: bent
material:                   # 선택 — 생략하면 파트마다 제 재질의 E · nu(못 찾으면 종료 코드 1)
  E: 210000
  nu: 0.3
dynain_embed: true          # 선택 — 초기응력을 bent.k 안에(빼면 bent.dynain 을 따로 · §15 의 주석)
operations:
  - type: bend
    target_pid: 1           # 0 또는 생략 = 모든 파트 · 여러 파트면 target_pids: [1, 3] (N-M 범위도)
    plane: xy               # xy | yz | zx  (x1,x2 = X,Y | Y,Z | Z,X)
    mode: deform            # deform(노드 이동 + 그 굽힘의 응력) | stress(노드 그대로 · 부호가 반대인 응력)
    source: formula         # formula | dat | dat_pair
    expression: "0.5 * sin(pi * x1 / L1) * sin(pi * x2 / L2)"   # 처짐 w(x1,x2)

    # source: dat      → dat_file: deflection.dat
    # source: dat_pair → dat_top: top.dat  +  dat_bottom: bottom.dat (상·하면 처짐 격자)
```

> **v1.8.0 정정**: (1) 굽힘 평면 값은 `xy | yz | zx` 입니다. `xz` 는 거부됩니다(이전 help 와 이 문서의 `xz` 표기가 틀렸음). (2) config 는 최상위 `base_model`/`output` + `operations[].type: bend` 구조입니다. (3) `mode` 는 `deform | stress`, `source` 는 `formula | dat | dat_pair` 이고 모두 필수 검사 대상입니다(이전 help 의 `mode: formula` 는 거부). 단독 `bend` 명령도 assemble 과 같은 검사를 거칩니다(예전엔 검사 없이 source 누락 시 비정상 종료).

> **target_pid · target_pids (2026-12-03 — bend · formstrain · refine · elform 단독 명령)**: 단독 명령도 assemble 항목과 **같은 함수**로
> 읽는다 — `all` · `N` · `N-M` · `[1, 3, 5-7]`(생략 · `0` = 모든 파트). 목록이면 bend 는 그 파트들을 한 번에, formstrain · refine 은
> assemble 처럼 PID 마다 한 번씩 적용한다(elform · convert 는 2026-12-06 부터 목록 전체를 한 처리로 — §16 「나눠 쓰는 섹션은 사본으로」). 고치기 전 단독 명령은 `target_pid` 를 정수 하나로만 읽고 `target_pids` 는 말없이
> 버려(D12 경고 「모르는 키 target_pids」 만 났다) **모든 파트**를 고쳤다 — `target_pid: [1, 3]` 도 정수로 못 읽어 모든 파트였다. 단독
> `convert` 도 같다(§16 · 2026-12-03 둘째 묶음).
>
> **블록 목록도 읽는다(2026-12-03 · 사용자 결정 「모두 읽게」)**: 값을 비우고 아래 줄에 `- 1` · `- 3`(범위 `- 3-5` 도) 으로 적는 블록 목록을
> 단독 명령(bend · formstrain · refine · elform · convert)과 `assemble` 의 `operations[]` 항목이 **둘 다** 한 줄 목록 `[1, 3]` 과 같이
> 읽는다 — 대시를 키와 같은 열에 써도 된다. 고치기 전엔 assemble 이 그 줄을 항목 첫 줄로 보아 말없이 버려(목록이 빈 채 모든 파트) 단독
> 명령은 「블록 목록은 읽지 않는다」 경고만 냈다. 정말 비운 값(항목 없음)이면 단독 명령은 「<키> 값이 비었다」 경고 한 줄을 내고 **키를 안 준
> 것으로 봅니다**(모든 파트 — 생략과 같다 · 2026-12-04 — 단독 bend 는 이 경고 뒤 종료 코드 1 이었습니다).
>
> **값 규칙 · 거절(2026-12-04 · 리뷰 6 · 8 · 9)**: 칸마다 따옴표를 풉니다 — PyYAML 이 쓰는 `['2']` 는 2, `['2-3']` 은 범위, 블록 목록 `- '2'` 도
> 같습니다. **파트 번호로 못 읽는 값은 종료 코드 1** 입니다 — `target_pids: 2, 3`(평문 — 글자 `2, 3`) · `[2, x]` · `2abc` · 빈 목록 `[]`(고른 파트가
> 없다 — 키를 빼면 모든 파트). 이 전 판은 `catch(...)` 가 그 예외를 먹어 목록이 빈 채 0 — **모든 파트**를 고쳤습니다. **`target_pid` 와
> `target_pids` 를 함께 주면 종료 코드 1** 입니다(「하나만 적어라」) — 이 전 판은 뒤 키가 앞 키를 말없이 지웠습니다. 단독(bend · formstrain ·
> refine · elform · convert · warpage)과 `assemble` 항목이 같은 함수입니다. 회귀 `test_target_pid_values.py`. 2026-12-22 부터 단독 restack · indent ·
> disconnect · offset · matdb · hfdamp 도 이 함수로 읽습니다(비운 값은 이 여섯에서 종료 코드 1) — op 마다 목록을 어떻게 도는가는 §39 「파트 고르기」.
> 목록 안의 0 · 음수, 홀로 적은 음수, 덱에 없는 번호도 종료 코드 1 입니다(2026-12-22 — 같은 절).

### 수식 변수


**표 13-1. bend 수식 변수 — 면내 좌표 x1·x2, 바운딩 박스 길이 L1·L2, π.**

| 변수 | 의미 |
|------|------|
| `x1` | 면내 좌표 1 (바운딩 박스 최소값 기준 상대값) |
| `x2` | 면내 좌표 2 |
| `L1` | x1 방향 바운딩 박스 길이 |
| `L2` | x2 방향 바운딩 박스 길이 |
| `pi` | 원주율 π |

지원 함수: `sin`, `cos`, `tan`, `sqrt`, `exp`, `log`, `abs`, `pow`

### 솔리드만 (2026-12-23)

bend 가 짓는 초기 응력은 `*INITIAL_STRESS_SOLID` 하나입니다. squeeze(§7)와 같은 규칙으로 셸 번호에는 쓰지 않습니다.

- 대상에 솔리드 요소가 하나도 없으면(셸 · 두께 셸뿐) 종료 코드 1 이고 출력 파일을 쓰지 않습니다. 셸 판을 휘는 것은 warpage(§21 —
  `*INITIAL_STRESS_SHELL` 을 짓는다)입니다.
- 대상에 솔리드와 셸 · 두께 셸이 섞였으면 솔리드에만 초기 응력을 쓰고, 뛴 요소 수를 `[WARN]` 한 줄로 말합니다. `target_pids` 목록은 한 판으로
  보므로 목록에 셸 파트가 섞인 것도 같습니다. `mode: deform` 의 절점 이동은 셸의 절점까지 모두 그대로입니다.

이 전 판은 셸 · 두께 셸 번호에도 `*INITIAL_STRESS_SOLID` 를 썼습니다(종료 코드 0). 회귀 `test_bend_solids_only.py`.

### 굽힘 이론

처짐 함수 w(x₁, x₂)로부터 **곡률**:

$$\kappa_1 = -\frac{\partial^2 w}{\partial x_1^2}, \quad \kappa_2 = -\frac{\partial^2 w}{\partial x_2^2}, \quad \kappa_{12} = -\frac{\partial^2 w}{\partial x_1 \partial x_2}$$

중립면에서 거리 d인 지점의 굽힘 변형률:

$$\varepsilon_{11} = d \cdot \kappa_1, \quad \varepsilon_{22} = d \cdot \kappa_2, \quad \varepsilon_{12} = d \cdot \kappa_{12}$$

> **주의**: 응력은 노드 변위 적용 **전에** 계산 (중립면 위치 보존).

> **응력의 부호(2026-12-26 글을 바로잡음)**: `mode: deform` 은 절점을 옮기고 위 변형률의 응력을 그대로 적습니다 — 오목한 쪽이 눌리고 볼록한 쪽이 당겨집니다. 굽은 꼴에 든 탄성
> 응력이라, 잡는 것이 없으면 풀릴 때 평평한 쪽으로 되돌아갑니다(굽은 꼴을 두려면 경계나 접촉으로 잡습니다). `mode: stress` 는 절점을 그대로 두고 부호가 반대인 응력을 적습니다 —
> 잡는 것이 없는 평판이 풀리면서 w 쪽으로 굽습니다. 이 전 판의 글은 두 부호를 거꾸로 말했습니다(산출은 그대로입니다). 회귀 `test_help_truth.py`.

> **두께 방향 한 층(2026-12-26)**: 응력은 요소마다 값 하나이고, 위 식의 d 는 요소 중심이 중면에서 떨어진 거리입니다. 두께 방향이 한 층이면 중심이 중면에 있어 굽힘 응력이
> 모두 0 입니다. 그때 `[WARN]` 한 줄이 그 요소 수와 나누는 길(`split` 의 `direction`)을 말합니다. 카드는 전과 같이 0 으로 쓰고, 이 전 판은 말이 없었습니다.
> indent 의 `stress: true` 도 같습니다. 회귀 `test_stress_solids_only.py`.

> **재질(2026-12-23)**: 두 `mode` 모두 초기 응력을 냅니다. 재질은 맨 위 `material:`, 없으면 파트마다 제 재질(인클루드까지)이고 한 파트라도 못 찾으면
> 종료 코드 1 입니다(이 전 판은 응력 없는 덱을 종료 코드 0 으로 냈습니다). 규칙은 [§39](#39-assemble--통합-어셈블리) 「초기 응력을 셀 재질」 에 있습니다.

### dat 파일 형식

```
# 행: x2_max → x2_min (위→아래), 열: x1_min → x1_max
0.0  0.1  0.3  0.5  0.6
0.1  0.2  0.4  0.6  0.7
...
```

값은 모델 길이 단위의 처짐이며, 격자는 대상 파트의 평면 바운딩 박스에 펼칩니다. warpage 의 dat 는 행 0 이 2축 **최소**라 방향이 반대입니다(§21).

파일 맨 앞의 UTF-8 BOM 은 떼고 읽습니다(2026-11-21 고침 · `dat_file` · `dat_top` · `dat_bottom`). 고치기 전 판은 BOM 이 붙으면 첫 줄이 숫자로
읽히지 않아 **격자의 첫 행이 조용히 빠졌습니다** — 종료 코드 0 에 화면도 같고 산출만 달랐으며, `dat_pair` 의 한쪽에만 붙으면 `Top and bottom
grids must have same dimensions` 로 종료 코드 1 이었습니다.

---

## 14. indent — 압입/엠보싱

### 용도
폐곡선 경계(다각형 또는 스플라인) 안쪽 영역에 **quarter-arc 필렛 프로파일**로
압입(depth > 0) 또는 엠보싱(depth < 0)을 적용합니다.

### 사용법

```bash
KooRemapper.exe indent <config.yaml>
```

### YAML 형식

```yaml
base_model: flat.k
output: indented
material:
  E: 210000
  nu: 0.3
operations:
  - type: indent
    target_pid: 1           # 여러 파트면 target_pids: [1, 3] — 파트마다 차례로(§39 「파트 고르기」)
    plane: xy
    direction: -z
    depth: 2.0              # 양수=압입, 음수=엠보싱 (0 불가)
    r1: 1.5                 # 바닥 쪽 전이 호 반경 (> 0)
    r2: 1.0                 # 표면 쪽 전이 호 반경 (> 0)
    bottom_ratio: 0.5       # 반대 면 변위 비율 (0 = 반대 면 고정, 기본 0)
    stress: true            # 굽힘 응력 계산 여부
    shell_thickness: 1.0    # 셸 응력 두께 (0 = 요소 두께 · 없으면 *SECTION_SHELL)
    shape:
      type: polygon         # polygon | spline (3점 이상)
      points:               # 평평한 바닥 윤곽 — 평면 좌표계의 모델 좌표
        - [0.0, 0.0]
        - [10.0, 0.0]
        - [10.0, 8.0]
        - [0.0, 8.0]
```

> **v1.8.0 정정**: config 는 최상위 `base_model`/`output` + `operations[].type: indent` 구조입니다. `shape.type` 은 `polygon | spline` 이고 `points` 는 3점 이상이어야 합니다(항목마다 괄호 목록 꼴로 수 둘 `[x, y]` — 괄호 없는 `- 8, 6` · `[8]` 은 종료 코드 1 · 2026-12-13 Q5)(`circle` 은 없음 — 이전 help 표기가 틀렸음). `depth ≠ 0`, `r1·r2 > 0`, `direction` 은 `+x|-x|+y|-y|+z|-z` 를 검사하며 단독 `indent` 도 같습니다(예전엔 points·r1/r2 누락 시 비정상 종료).

### 파라미터


**표 14-1. indent 파라미터 — 깊이, 전이 호 반경 r1·r2, 반대 면 변위 비율, 응력·셸 두께.**

| 파라미터 | 설명 | 기본값 |
|----------|------|--------|
| `depth` | 압입 깊이 (양수=압입, 음수=엠보싱) | — |
| `r1` | 바닥 쪽 전이 호 반경 (윤곽 바깥 0~r1) | — |
| `r2` | 표면 쪽 전이 호 반경 (윤곽 바깥 r1~r1+r2) | — |
| `bottom_ratio` | 반대 면 변위 비율 (눌리는 면 1 → 반대 면 bottom_ratio 로 선형) | `0.0` |
| `stress` | 굽힘 응력 계산 여부 | `false` |
| `shell_thickness` | 셸 응력 두께 | `0` (= 요소 두께 · 없으면 `*SECTION_SHELL` T1 — 아래) |

### 압입 프로파일

윤곽(shape)으로부터의 부호 있는 거리 d(안쪽 < 0)에서 표면 변위 h(d):

$$k = \frac{\text{depth}}{r_1 + r_2}$$

- **윤곽 안** (d < 0): $h = -\text{depth}$ (평평한 바닥)
- **r₁ 구역** (0 ≤ d < r₁, 바닥 쪽 호): $h(d) = -\text{depth} + k\, r_1 \left(1 - \sqrt{1 - (d/r_1)^2}\right)$
- **r₂ 구역** (r₁ ≤ d < r₁+r₂, 표면 쪽 호): $h(d) = -k\, r_2 \left(1 - \sqrt{1 - \left((r_1 + r_2 - d)/r_2\right)^2}\right)$
- **바깥** (d ≥ r₁+r₂): $h = 0$

두께 방향으로는 눌리는 면에서 h, 반대 면에서 `bottom_ratio`·h 로 선형 보간합니다.

> **`direction` 이 + 축일 때의 부호**(2026-12-27 · 사용자 결정): `stress: true` 의 응력은 눌린 꼴의 굽힘이 만드는 응력이고, 이제 + 축과 − 축 모두 그렇습니다. 이 전 판은 + 축이면 모양만 뒤집고
> 응력의 부호는 − 축의 것을 그대로 적었습니다. **+ 축에 `stress: true` 로 만든 덱은 다시 만드십시오.**
> 셸은 법선 쪽(절점 차례의 오른손)을 T = +1 로 적습니다. 이 전 판은 늘 전역 + 쪽으로 보아, 법선이 − 쪽인 셸은 − 축의 응력이 거꾸로였고 + 축은 우연히 맞았습니다. **− 축에 `stress: true` 로 만든 셸 덱도
> 법선이 − 쪽이면 다시 만드십시오.** 솔리드의 − 축 산출은 그대로입니다. LS-DYNA 로는 재지 못했습니다. 회귀 `test_initial_stress_sign.py`.

> **주의**: 응력은 노드 변위 **전에** 계산. h''(d) 특이점은 변형률 0.05 기준 `0.05 / (thickness/2)` 로 상한 제한.

> **응력의 부호(2026-12-26)**: `stress: true` 는 눌린 꼴의 굽힘이 만드는 응력을 적습니다(§13 의 `mode: deform` 과 같습니다 — 잡는 것이 없으면 풀릴 때 평평한 쪽으로 되돌아갑니다).

> **두께 방향 한 층(2026-12-26)**: `stress: true` 인 솔리드가 두께 방향 한 층이면 굽힘 응력이 모두 0 이고 `[WARN]` 한 줄이 말합니다(§13 의 같은 이름 단락).

> **재질(2026-12-23)**: `stress: true` 의 재질은 맨 위 `material:`, 없으면 그 파트의 재질(인클루드까지)입니다. 못 찾으면 종료 코드 1 이고 파일을 쓰지
> 않습니다(이 전 판은 응력 없는 덱을 종료 코드 0 으로 냈습니다). 규칙은 [§39](#39-assemble--통합-어셈블리) 「초기 응력을 셀 재질」 에 있습니다.

> **셸 두께(2026-12-22)**: 응력에 쓰는 두께는 `shell_thickness` > 요소 두께 > `*SECTION_SHELL` T1 의 차례입니다. 요소 두께는
> `*ELEMENT_SHELL_THICKNESS` · `_BETA` · `_MCID` 의 THIC 칸(코너 평균 · 0 인 칸은 섹션 T1)과 `*ELEMENT_SHELL_COMPOSITE` 의 층 두께 합이고
> 요소마다 제 두께로 셉니다. 읽지 못하는 THIC 칸이 있거나 0 인데 섹션 T1 이 없으면 종료 코드 1 과 요소 번호입니다. 예전엔 섹션 T1 하나만 읽어, 요소 두께 2 ·
> T1 1 인 셸의 굽힘 응력이 절반으로 나왔습니다(종료 코드 0). formstrain · neutralaxis · stackwrap · section · stackdiagram 도 같은 규칙입니다
> (회귀 `test_shell_element_thickness.py`).

> **두께 셸(2026-12-26)**: `stress: true` 의 초기 응력은 솔리드(`*INITIAL_STRESS_SOLID`)와 셸(`*INITIAL_STRESS_SHELL`)에만 씁니다. 대상이 두께 셸뿐이면 종료 코드 1 이고
> 파일을 쓰지 않습니다 — 모양만 바꾸려면 `stress: false` 입니다. 솔리드 · 셸과 섞였으면 두께 셸은 뛰고 `[WARN]` 한 줄이 그 수를 말합니다. 이 전 판은 두께 셸 번호에
> `*INITIAL_STRESS_SOLID` 를 썼습니다(종료 코드 0). 회귀 `test_stress_solids_only.py`.

---

## 15. formstrain — 성형 소성 변형률

### 용도
셸 메시의 **이면각(dihedral angle)**으로부터 굽힘 곡률을 계산하여
등가 소성 변형률(EPS)을 `*INITIAL_STRESS_SHELL` 의 EPS 칸(응력 칸은 0 · 두께 점 T = ±1 둘)으로 출력합니다.
재료 항복응력 sigy 는 `*MAT_024` 에서 읽어 EPS 스케일에 씁니다. 재질이 인클루드에 있어도 읽고, 재질 카드를 못 찾은 파트는 `[WARN]` 한 줄로 까닭을
말하고 건너뜁니다(종료 코드 0 · 2026-12-23 — 이 전 판은 인클루드의 `*MAT_024` 를 보지 못했고, 모든 파트를 고르면 말이 없었습니다).
`*PART_CONTACT` · `*PART_INERTIA` 처럼 옵션이 붙은 `*PART` 의 파트도 셉니다(2026-12-26 · 회귀 `test_formstrain_part_variants.py`). 이 전 판은 맨 `*PART` 만 보아 그런 파트를
말없이 건너뛰었고, 대상으로 짚으면 없는 파트라며 종료 코드 1 이었습니다.

**셈하지 못하는 셸 파트는 번호와 까닭을 말합니다(2026-12-26).** 층마다 재질을 적는 `*PART_COMPOSITE` 는 항복 응력이 하나가 아니라 대상이 아닙니다. `*PART` 나 `*SECTION_SHELL` 이
인클루드에만 있는 파트도 그 파일을 적고 셈하지 않습니다 — `flatten_includes: true` 로 펼치면 셈합니다. 대상을 안 적으면 `[WARN]` 한 줄 뒤 그 파트만 건너뛰고(종료 코드 0), 대상으로 짚으면
같은 까닭으로 종료 코드 1 입니다(`*SECTION_SHELL` 만 인클루드에 있으면 `[WARN]` 뒤 종료 코드 0). 이 전 판은 `*PART_COMPOSITE` 를 말없이 건너뛰거나 없는 파트라 했고, 인클루드에 있는
카드를 두고 「no eligible shell parts found (need SECTION_SHELL + MAT_024 …)」 라고 했습니다. 종료 코드는 그대로입니다.

### 사용법

```bash
KooRemapper.exe formstrain <config.yaml>
```

### YAML 형식

```yaml
base_model: bent_shell.k
output: formstrain_result
dynain_embed: true           # 셸 초기 카드(*INITIAL_STRESS_SHELL — EPS 칸)를 출력 덱에 임베드(단독 명령도 · 2026-12-03)
operations:
  - type: formstrain
    target_pid: 0            # 생략/0 = 전체 셸 파트 자동 감지 · 여러 파트면 target_pids: [1, 3] (§13 의 주석과 같다)
    shell_thickness: 0.0     # 0 = 요소 두께 · 없으면 *SECTION_SHELL에서 자동
    min_curvature: 0.001     # 잡음 필터 임계값
```

> **dynain_embed (2026-12-03)**: 단독 `formstrain` · `bend` 도 맨 위 `dynain_embed` 를 assemble 과 같은 판정(공통 참 · 거짓 규칙 — §3.1 (r) ·
> 못 읽는 값은 둘 다 종료 코드 1)으로 읽는다 — 켜면 초기 카드를 `<output>.k` 안(첫 `*END` 앞)에 넣고 `.dynain` 을 따로 쓰지 않는다. 고치기 전 단독 명령은 이 키를 알기만 하고
> 버려(D12 경고도 없었다) 도움말 예제처럼 `true` 를 줘도 늘 `<output>.dynain` 을 따로 쓰고 덱에 `*INCLUDE` 를 적었다. 둘째 묶음
> (2026-12-03 · 사용자 결정 「모두 읽게」)부터는 **모든 단독 op**(wrap · update · restack · bend · indent · formstrain · convert · refine ·
> elform · disconnect · iga · warpage · offset)이 같은 공통 키로 읽는다 — 초기응력을 내는 indent(`stress: true`) · warpage(`mode:
> prestress`) · wrap 에서 효과가 있고, 응력을 내지 않는 op(restack · convert …)은 쓸 것이 없다.

> **출력 카드 (2026-12-03 바로잡음)**: 출력 카드는 `*INITIAL_STRESS_SHELL`(NPLANE 1 · NTHICK 2)입니다 — 응력 칸은 0 이고 소성 변형률은 두께 점
> T = −1 · +1 의 EPS 칸에 같은 값으로 듭니다. `*INITIAL_STRAIN_SHELL`(초기 변형률 카드)이 **아닙니다** — v1.8.0 정정이 help 를 따라
> `*INITIAL_STRAIN_SHELL` 로 적었지만 코드는 `*INITIAL_STRESS_SHELL` 의 EPS 칸을 씁니다(도움말도 함께 바로잡았다). config 는 최상위
> `base_model`/`output`/`dynain_embed` + `operations[].type: formstrain` 구조입니다.

### 이론

인접 셸 요소 쌍의 이면각 θ, 중심 간 거리 L:

$$\kappa = \frac{\theta}{L}$$

등가 소성 변형률:

$$\text{EPS} = \frac{t}{\sqrt{3} L} \theta$$

> 동일 요소에 복수 이웃 곡률이 있을 경우 **최대값(max)** 적용 (합산 아님).

> **두께 t(2026-12-22)**: `shell_thickness` > 요소 두께(`*ELEMENT_SHELL_THICKNESS` · `_BETA` · `_MCID` · `_COMPOSITE`) > `*SECTION_SHELL` T1 의 차례이고
> 요소마다 제 두께로 셉니다(§14 의 「셸 두께」 와 같은 규칙). 콘솔의 `t=` 는 요소 두께가 있으면 범위와 요소 수를 함께 말합니다. 읽지 못하는
> THIC 칸은 종료 코드 1 입니다. 예전엔 섹션 T1 하나만 읽어 요소 두께 2 · T1 1 인 셸의 소성 변형률이 절반이었습니다(종료 코드 0).

> **주 덱에 없는 셸 절점(2026-12-19 · 검토 D8)**: 대상 셸의 절점이 주 덱에 없으면(인클루드 안 · 정의 안 됨) `` formstrain: PID p 의 요소가
> 가리키는 절점 N 개가 주 덱에 없다(첫째 절점 n — 인클루드 「f」 안) — 주 덱 절점 자리로 곡률을 셈하므로 그 파트를 다룰 수 없다 … `` 와 종료
> 코드 1 입니다(예전엔 `Unhandled error: map::at`). `flatten_includes: true` 로 펼치면 지나갑니다. 주 덱과 인클루드에 겹친 번호는 §39.

---

## 16. convert — 2차 요소 변환

### 용도
1차 요소(TET4, HEX8, QUAD4, TRIA3)를 **2차 요소**로 변환합니다.

### 사용법

```bash
KooRemapper.exe convert <config.yaml>
```

### YAML 형식

```yaml
model: base.k
output: converted
target_pid: 0            # 0 = 전체 파트 · 여러 파트면 target_pids: [1, 3] (§13 의 주석과 같다)
convert_type: tet10      # tet10 | hex20 | quad8 | tria6
elform: 0                # ELFORM 지정 (0=자동)
```

> **target_pids (2026-12-03)**: 단독 `convert` 도 `target_pid` · `target_pids` 를 assemble 항목과 같은 함수로 읽는다(`all` · `N` · `N-M` ·
> `[1, 3]` · 「- N」 블록 목록) — 목록이면 그 파트들을 한 처리로 바꾼다(2026-12-06 · 아래 「나눠 쓰는 섹션은 사본으로」 — 12-05 판까지는
> PID 마다 한 번씩). 고치기 전엔 `target_pids` 를 D12 경고 「모르는 키
> target_pids」 와 함께 버리고 `target_pid: [1, 3]` 도 정수로 못 읽어 **모든 파트**를 2차 요소로 바꿨다.

### 자동 ELFORM 매핑


**표 16-1. convert 변환 유형 — 원본·변환 요소와 기본 ELFORM.**

| convertType | 원본 요소 | 변환 요소 | 기본 ELFORM |
|-------------|-----------|-----------|-------------|
| tet10 | TET4 | TET10 | 17 |
| hex20 | HEX8 | HEX20 | 23 |
| quad8 | QUAD4 | QUAD8 | 23 |
| tria6 | TRIA3 | TRIA6 | 24 |

### 10 절점 사면체의 중간절점 차례 (2026-12-22)

tet10(과 elform 16 · 17 올림)이 쓰는 10 절점 사면체 카드는 Vol_I `*ELEMENT_SOLID` 그림 19-31 의 차례입니다 — N1 ~ N4 는 코너, 중간절점은
**N5 = 1-2 · N6 = 2-3 · N7 = 3-1 · N8 = 2-4 · N9 = 3-4 · N10 = 1-4** 모서리의 가운데입니다. 20 절점 육면체(N9-N12 아랫면 · N13-N16 윗면 ·
N17-N20 세로) · 8 절점 사각 셸 · 6 절점 삼각 셸의 차례는 예전부터 매뉴얼과 같습니다.

**2026-12-22 앞 판이 쓴 10 절점 사면체 덱은 convert tet10 을 한 번 더 돌려 바로잡아야 합니다.** 그 판은 N8 = 1-4 · N9 = 2-4 · N10 = 3-4 로 썼습니다. 매뉴얼은 그런 카드가
음수 부피로 멈춘다고 적지만, 모서리가 곧은 요소에서는 야코비안이 음수가 되지 않아 **조용히 부피 · 질량이 30 % 적은 채** 읽힐 수 있습니다 —
OpenRadioss 로 잰 질량이 옛 덱 0.70 배 · 지금 덱 1.00 배이고, 5,760 요소 고무 블록(`/data` 의 `_TET4TOTET10` 연구 덱)은 LS-DYNA 가 스스로 지은
10 절점 요소의 질량 1.08e-5 와 지금 덱이 같고 옛 덱은 7.56e-6 입니다.

- **바로잡기**(사용자 결정 12-22) — convert tet10(단독 · assemble)과 elform 16 · 17 은 이미 10 절점인 사면체를 다시 올리지 않지만, N8 ~ N10 이 옛
  차례인 요소의 **그 세 칸만** 매뉴얼 차례로 바꿉니다. 절점 번호 · 좌표 · 바른 요소 · 다른 줄은 바이트 그대로이고, 두 번째 돌리면 아무것도 바뀌지
  않습니다(`TET10: 이미 10 절점인 사면체 N 개(첫 EID …)의 뒤 세 절점을 매뉴얼 차례(…)로 바로잡았다`). `target_pid(s)` 를 주면 그 파트만 봅니다.
- **고치지 않는 것** — 절점 자리로 차례를 가리지 못하는 요소(납작하거나 심하게 휘었거나 절점이 이 덱에 없다)와 N5 ~ N7 까지 어긋난 요소(어느 도구가
  썼는지 모른다)는 그대로 두고 수와 첫 EID 를 `[WARN]` 으로 말합니다.
- **멈추는 것** — 중간절점을 고르는 op 의 대상에 옛 차례 요소가 있으면 종료 코드 1 · 산출 없음 · 고칠 길을 말합니다. disconnect 의 czm · mefem(대상
  파트) · boundary(고른 파트 — `select: set` 은 뺌) · rbe2 · deck_variants(옮긴 코너에 닿는 요소 — 그 후보를 거절) · apply_carryover_plan 의
  `shared_nodes: follow` 이웃이 그렇습니다. 대상이 아닌 파트의 옛 차례, 중간절점을 쓰지 않는 disconnect full(코너만 남긴다) · rbe3 은 덱을 읽을 때의
  경고 한 줄뿐입니다. 이 결정 앞 판은 엉뚱한 모서리의 절점을 골라 종료 코드 0 이었습니다.

중간절점을 고르는 op 도 같은 차례로 읽습니다 — disconnect(czm · mefem)의 붙은 면(§19), boundary · rbe 의 고른 면, deck_variants ·
apply_carryover_plan 의 「1/4 ~ 3/4」 관문. 앞 판은 다른 도구가 매뉴얼 차례로 쓴 덱에서 엉뚱한 중간절점을 골라, 붙은 면 밖의 절점을 나누거나
SPC 세트에 면 밖의 절점을 넣고(종료 코드 0) 멀쩡한 후보를 거절했습니다. 옛 차례로 적힌 덱을 넣으면 **덱을 읽는 모든 명령**이 한 줄로 알립니다
(`[WARN] 10 절점 사면체 N 개(첫 EID …)의 중간절점이 매뉴얼 차례(N8 = 2-4 · N9 = 3-4 · N10 = 1-4 모서리의 가운데)가 아니다 — …` · 종료 코드 · 산출 ·
`--strict` 는 그대로 · 셈은 매뉴얼 차례로 합니다). 덱을 둘 읽는 strain · prestress · linkage-fit · rebind_entities_after_remesh 는 덱마다 한 줄입니다.
말하지 않는 것은 덱을 읽지 않는 명령(generate · battery · foldsurface · refshell · matdb 목록 · version), 기준 덱의 상자 크기만 재는 generate-var,
10 절점 사면체가 든 덱을 받지 않는 map · unfold(종료 코드 1)입니다. 산출에 싣지 않는 곁 덱(shellmap · stackwrap 의 기준 셸, update 의 dynain 등)은
보지 않습니다. 절점 자리로 가리므로 모서리가 많이 휘어 가리기 어려운 요소는 말하지 않습니다(그런
요소가 고르는 op 의 대상이면 `[WARN]` 한 줄로 매뉴얼 차례로 읽었다고 말합니다). 회귀 `test_tet10_node_order.py` · `test_tet10_order_warning.py`(명령 전수).

### 맨 두께 셸은 hex20 이 올리지 않는다 (2026-12-05 · δ7a N9)

hex20(과 elform 23 올림)은 맨 두께 셸(`*ELEMENT_TSHELL` — 리더가 육면체로 담는다)을 20 절점으로 올리지 않고 건너뛰며 경고 한 줄을 냅니다
(`[WARN] hex20: 두께 셸(*ELEMENT_TSHELL) N 개(PID … · 첫 EID …)는 건너뛰었다 — 20 절점으로 올리지 않는다` · 세지 않는다 · 절점을 더하지 않는다 —
disconnect full · refine · split 의 두께 셸 선례). 이 전 판은 그 요소를 「converted」 로 세고 중간절점 열둘을 지었는데 쓰기가 두께 셸 카드를 바꾸지
않아 새 절점이 모두 고아였습니다(종료 코드 0). 회귀 `test_hex20_tshell_skip.py`.

### 6 절점 삼각형 카드 꼴 (2026-12-05 · 사용자 결정 G3)

tria6(과 elform 24 · `tria6` 올림)이 쓰는 6 절점 삼각형 셸 카드는 Vol_I `*ELEMENT_SHELL` 그림 19-26 의 꼴 **「N1 N2 N3 N3 m12 m23 m31 m31」**
입니다(중간절점 지역 번호 4 = 1-2 · 5 = 2-3 · 6 = 3-1 — `*LOAD_SEGMENT` Remark 5). `*ELEMENT_SHELL_THICKNESS` 면 Card 3(THIC5-8)이 중간절점의
두께(모서리 두 끝의 평균 · THIC8 = THIC7)입니다. 이 전 판은 「N1 N2 N3 m12 m23 m31 0 0」(N4 자리에 중간절점) 로 썼고 이 도구의 리더조차 그 카드를
N4 ≠ N3 인 사각형으로 읽어 넓이가 1.5 배 · refine 자식이 사각 · quad8 이 쓰레기 카드를 냈습니다(종료 코드 0). 리더는 이제 두 꼴을 모두 6 절점
삼각형으로 읽습니다 — 옛 꼴은 「N4 ≠ N3 이고 N5 · N6 은 양수 · N7 = N8 = 0」 인 카드로 가립니다(유효한 8 절점 사각형 · Vol_I 꼴 삼각형과 겹치지
않는다 · 지도의 굽은 셸 리더도 같다). 입력의 옛 꼴 카드는 그 요소를 다시 쓰는 연산에서만 새 꼴로 바뀌고 다른 실행에서는 바이트 그대로입니다.
elform 1차 수의 내림 쓰기도 같은 판정입니다(2026-12-12 · 10차 재검토 R6) — 옛 꼴 삼각형만 코너 `N1 N2 N3 N3` 으로 쓰고, 리더가 사각형으로 읽는
카드(`1 2 3 4 7 0 0 0` — N6 = 0)는 N4 를 지키며 N4 가 0 인 카드는 코너를 읽은 그대로 씁니다. 이 전 판의 내림 쓰기는 N5 > 0 · N7 = N8 = 0 만 보아
그런 카드의 N4 를 잃었습니다(`1 2 3 3` · 종료 코드 0 — 8 절점 셸은 N5-N8 을 모두 갖는 틀린 입력이다 · Vol_I 19-102). 회귀
`test_card_read_defects.py` Z-3.
저장소 예제 산출 셋(`examples/quadratic/tria6_result.k` · `combined_result.k` · `examples/elform/elform_tria_upgraded.k`)은 예제 설정으로 다시
지었습니다. 솔버로 재지 못했습니다(라이선스 만료). 회귀 `test_tria6_card_form.py`.

### 섹션 ELFORM 은 어디를 고치나 (2026-12-04 · F1)

변환한 파트의 섹션 Card 1 둘째 칸(ELFORM)을 위 표의 값(`elform:` 을 주면 그 값)으로 고칩니다. 섹션 카드는 정본 카드 묶음 가르기(섹션
번호 훑기 · 묶음째 지우기와 같은 가르기)로 찾습니다 — `*SECTION_SOLID_TITLE` · `*SECTION_SHELL_TITLE` 은 묶음마다 오는 **제목 줄을 건너**
Card 1 을 고치고(Vol_I *SECTION 「an addition line is read for each section」), 한 블록에 쌓인 둘째 · 셋째 묶음도 저마다 고칩니다. 콤마
(자유 형식) Card 1 은 둘째 콤마 칸만, LONG · `+` 블록은 둘째 20 칸을 고칩니다. 이 전 판은 맨 `*SECTION_SOLID` · `*SECTION_SHELL` 블록의
첫 데이터 줄만 보아 `_TITLE` 섹션(말뭉치 `*SECTION_SOLID_TITLE` 177 · `*SECTION_SHELL_TITLE` 27 덱)의 ELFORM 을 그대로 두고 「ELFORM -> 23」
이라고 말했습니다(종료 코드 0 — hex20 은 8 절점 ELFORM 섹션에 20 절점 두 줄 카드를 써 LS-DYNA 가 둘째 줄을 다음 요소로 읽는 깨진 덱 ·
`/data` 의 TET4TOTET10 연구 덱 여섯). 콤마 줄은 10 칸 자리에 덮어써 망가뜨렸습니다. 옵션 섹션(`_EFG` · `_SPG` · `_MISC` · `_PERI` …)과
`*SECTION_TSHELL` 은 예전처럼 고치지 않습니다(elform 의 숫자 1 · 2 · 3 · 5 · 6 · 7 은 두께 셸 섹션의 Card 1 을 같은 가르기로 고칩니다 — §18 ·
2026-12-06). 회귀 `test_section_title_elform.py`(T · 16 항).

### 나눠 쓰는 섹션은 사본으로 (2026-12-06 · 사용자 결정 G2)

바뀌는 파트(convert 가 요소를 올린 파트 · elform 이 섹션을 바꾸는 파트 · disconnect full 의 대상 파트)가 바뀌지 않는 파트(대상 밖 파트 ·
elform 이 건너뛴 파트 · 인클루드 안의 파트 포함)와 한 섹션을 나눠 쓰면, 바뀌는 파트들만 새 SECID 의 섹션 사본으로 옮기고 그 사본만
고칩니다. 사본은 원 섹션 묶음을 키워드 · 제목 · 나머지 칸 그대로 두고 SECID 만 새 번호로 바꾼 것이고(덱 끝 `*END` 앞 · LONG 덱이면 20 칸),
옮긴 파트의 `*PART` Card 2 는 SECID 칸만 제자리에서 고칩니다. 새 SECID 는 fillet 새 섹션과 같은 규칙 — 인클루드까지 본 가장 큰 SECID
다음이고, 한 처리에서 섹션 여럿이 갈리면 **원 SECID 가 작은 것부터** 차례로 매깁니다. 그 섹션을 쓰는 파트가 모두 바뀌면 사본 없이 그
섹션을 그대로 고칩니다. 콘솔 글 — `[<op>] 섹션(SECID S)을 대상 밖 파트(PID …)도 쓴다 — 대상 파트(PID …)는 새 섹션(SECID N · 원 섹션 사본)
으로 옮겨 그것만 바꾼다`. 원 섹션의 카드 수를 가르지 못하거나(사용자 정의 ELFORM 101 ~ 105 …) 옮길 파트의 `*PART` 카드가 주 덱에 없으면
종료 코드 1 입니다(산출 없음 — 그 섹션을 쓰는 파트를 모두 대상에 넣으십시오). 그 SECID 가 덱 어디에도 정의되지 않았으면(섹션 없는 덱 —
strict 의 「섹션 N 이 정의되지 않았습니다」) 고칠 섹션도 사본도 없으므로 예전처럼 둡니다.

이 때문에 convert 와 elform 의 `target_pids` 목록은 PID 마다 따로 돌지 않고 한 처리로 적용합니다(목록의 파트가 한 섹션을 나눠 쓰면 사본
없이 고친다 — 2026-12-03 ~ 12-05 판은 PID 마다 한 번씩 돌아 글이 PID 마다 났다).

이 전 판은 나눠 쓰는 섹션을 그대로 고쳐 대상 밖 파트도 함께 바뀌었습니다 — convert 는 대상 밖 파트의 1차 요소를 2차 ELFORM(23 · 17 · 24)
아래 두었고(되읽기 strict 「기하를 믿을 수 없는 2차 솔리드 파트」), elform 은 그 파트의 공식까지 바꿨습니다(종료 코드 0 · 말뭉치 — 저장소
339 덱 가운데 섹션을 나눠 쓰는 덱 58 · /data 554 가운데 15). 회귀 `test_shared_section_copy.py`(S · 18 항).

### 20 절점 육면체는 `*ELEMENT_SOLID_H20` 으로 쓴다 (2026-12-23)

사용자 결정입니다. 이 프로그램이 새로 쓰거나 다시 쓰는 20 절점 육면체는 모두 `*ELEMENT_SOLID_H20` 블록에 들어갑니다 — convert hex20 · elform 23
올림 · 2차 offset 의 새 층 · 메시에서 덱을 다시 쓰는 op(map · unfold · 단독 squeeze). 카드 줄은 Vol_I `*ELEMENT_SOLID` 그대로 `EID PID` / N1-N10 /
N11-N20 이고 섹션은 ELFORM 23 입니다. 예전에는 옵션 없는 `*ELEMENT_SOLID` 에 같은 세 줄을 썼습니다 — 몇 절점인지는 그 파트의 ELFORM 만 말했습니다.

- **요소 차례는 그대로입니다.** 한 블록에 올린 요소와 안 바꾼 요소가 섞여 있으면 그 자리에서 `*ELEMENT_SOLID_H20` 을 열고, 안 바꾼 요소가 나오면
  원래 키워드 줄을 다시 엽니다. 블록의 칸 폭 접미사(`%` · `-`)도 따라갑니다.
- **옛 꼴의 덱은 전처럼 읽습니다.** 손대지 않은 카드는 바이트 그대로 둡니다 — 옛 꼴 카드의 절점 줄만 고치는 op(disconnect 등)도 키워드를 바꾸지 않습니다.
- **`_ORTHO` · `_DOF` 요소를 20 절점으로 올리면 그 키워드 그대로** 절점 줄만 늘립니다. Vol_I 이 옵션을 쌓아도 되는 때를 정해 두지 않았습니다
  (「Stacking of options … is allowed in some cases … check d3hsp」).
- unfold 의 산출에는 섹션이 없어, 예전 꼴로는 되읽을 때 한 요소가 둘로 갈라졌습니다(음의 야코비안 · 종료 코드 0). 이제 20 절점 그대로 읽힙니다.
- 20 절점 사면체(ELFORM 27)는 육면체가 아니라 맨 `*ELEMENT_SOLID` 에 남습니다. 회귀 `test_h20_card.py`.
- **옵션이 붙은 블록에는 새 맨 카드를 적지 않습니다**(2026-12-23 고침 · `_H20` · `_ORTHO` · `_DOF` · 변환 옵션 모두). assemble 이 더한 육면체는 따로 연
  `*ELEMENT_SOLID` 블록에 들어갑니다. 이 전 판은 카드 없는 `*ELEMENT_SOLID_H20` 줄(1차로 되돌린 덱에 남는 줄 · 사람이 쓴 줄) 아래 8 절점 카드를
  적어 refine · split · merge · restack · disconnect full 이 「왕복 검증 실패」 로 멈췄고, 한 줄 카드로 적은 `_H8TOH20` 블록이 앞선 덱에서는 다른 파트의
  새 육면체가 그 변환 옵션까지 받았습니다(종료 코드 0).
- **카드가 모두 떠난 옵션 블록은 키워드 줄도 쓰지 않습니다**(2026-12-23) — elform 1 · disconnect full 로 1차가 된 덱에 카드 없는
  `*ELEMENT_SOLID_H20` 줄이 남지 않습니다. 그 블록의 빈 줄도 함께 뺍니다(남기면 앞 블록의 빈 카드가 된다). 주석과, 원래 카드가 없던 줄은 그대로
  둡니다. 회귀 `test_option_block_heads.py`.

### 섹션을 못 바꾸면 멈춘다 (2026-12-23)

convert(tet10 · hex20 · quad8 · tria6)는 요소와 섹션 ELFORM 을 함께 올립니다. 대상 파트의 섹션을 고쳐 쓸 수 없으면 요소만 올라간 덱을 내지 않고
종료 코드 1 로 멈춥니다(산출 없음).

- `*PART` 카드나 섹션이 **인클루드에만** 있을 때 — 그 파일 이름과 두 길(`flatten_includes: true` 로 펼치기 · 그 `*PART` 와 섹션 카드를 주 덱으로
  옮기기)을 말합니다. 인클루드의 섹션이 이미 그 ELFORM 이면 고칠 것이 없으므로 그대로 됩니다.
- 섹션이 맨 `*SECTION_SOLID` · `*SECTION_SHELL` 이 아닐 때(`*SECTION_SOLID_EFG` 같은 옵션 섹션 · 섹션 번호 없이 카드가 ELFORM 을 드는
  `*PART_COMPOSITE`) — 그 파트를 빼고(`target_pid`) 돌리거나 맨 섹션으로 바꾼 덱을 줍니다.
- 파트 카드에 옵션이 붙었을 때(`*PART_CONTACT` · `*PART_INERTIA` …) — 그 키워드를 말합니다. 그 파트를 빼거나 맨 `*PART` 로 바꾼 덱을 줍니다. 그런 파트를 짚어 적은
  elform 도 같은 까닭으로 종료 코드 1 이고, 파트를 적지 않은 elform 은 그 파트를 두고 `[WARN]` 을 냅니다. 이 전 판은 「파트가 없다」 거나 「*PART_COMPOSITE」 라고
  말했습니다(2026-12-26 · 회귀 `test_option_part_cards.py`).
- `*PART` 카드가 덱 어디에도 없을 때(메시만 담은 조각 덱) — 고칠 섹션이 없는 조각이므로 `[WARN]` 한 줄(그 조각을 담는 덱의 섹션을 그 ELFORM 으로
  두라)과 함께 종료 코드 0 입니다.

콘솔의 「ELFORM -> N」 은 섹션을 실제로 바꿨을 때만 붙습니다. elform 은 파트마다 건너뛰는 규칙(§18)을 그대로 두되, `target_pid` 로 고른 파트의
`*PART` 카드가 인클루드에만 있으면 그 파일을 말하며 종료 코드 1 이고, 모든 파트를 고르면 그런 파트도 건너뜀 경고에 듭니다. disconnect full 도
대상 파트의 `*PART` 카드가 인클루드에만 있으면 종료 코드 1 입니다(섹션만 인클루드에 있으면 §19 대로 새 SECID 로 옮깁니다). 옵션이 붙은 파트 카드면
요소만 떼고 섹션은 그대로 둔 채 `[WARN]` 으로 그 키워드를 말합니다. 이 전 판은 요소만
바꾸고 「ELFORM -> 23」 이라 말했습니다(종료 코드 0). 회귀 `test_elform_unreachable_section.py`(39 항).

### 이미 2차인 카드는 그대로 (2026-12-04 · 7)

hex20(과 elform 23 올림)은 이미 2차인 맨 카드 — ELFORM 23 파트의 20 절점 두 줄 카드 · 27 · 64 절점 카드(리더가 코너를 육면체 자리에, 덱
순서 전체 절점을 따로 담는다) — 를 다시 바꾸지 않고 그대로 둡니다(글 「N already second-order — unchanged」 · 그 파트의 섹션도 그대로).
이 전 판은 코너로 중간절점 열둘을 새로 지어 카드를 고쳐 쓰고 옛 중간절점을 고아로 남겼습니다(종료 코드 0 — 한 요소 덱에서 절점 60 가운데
고아 12). `*ELEMENT_SOLID_H20` 도 2026-12-23 부터 같습니다(그 전엔 「이미 2차 요소다」 로 종료 코드 1). 다른 절점 수 옵션(`_H27` …)과 쌓은
옵션은 예전처럼 종료 코드 1 입니다. 회귀 `test_order_change_defects.py` O.

**셸도 같습니다**(2026-12-05 · δ8a N5) — quad8 · tria6(과 elform 23 · 24 올림)은 카드의 N5-N8 에 절점이 있는 셸(8 절점 사각 · 6 절점 삼각 — 옛 꼴 「N1 N2 N3 m12 m23 m31 0 0」 포함)을 다시 바꾸지 않고 그대로 둡니다(글 「N already second-order — unchanged」). 이 전 판은 코너로 중간절점을 새로 지어 카드를 고쳐 쓰고 옛 중간절점을 고아로 남겼고(종료 코드 0), quad8 은 옛 꼴 삼각형을 사각형으로 읽어 쓰레기 8 절점 카드를 냈습니다. 회귀 `test_shell_already_second_order.py`.

### 이미 2차인 이웃과 맞닿은 면 (2026-12-24)

올리는 요소의 모서리(코너 두 절점)를 이미 2차인 이웃이 쓰고 있으면, 중간절점을 새로 짓지 않고 그 이웃의 중간절점 번호를 다시 씁니다. 그래서 파트를
나눠 따로 올려도 한 번에 올린 덱과 절점 수 · 요소의 연결이 같습니다(번호의 차례는 다를 수 있습니다). 콘솔은 `hex20: 맞닿은 모서리 7 곳은 이미
2차인 이웃의 중간절점을 다시 썼다(새로 짓지 않았다)` 라고 말하고, 「added N mid-edge nodes」 는 새로 지은 수입니다. elform 의 올림도 같고, `refine` 1:2 도
2026-12-26 부터 같습니다(§17).

- 모서리는 **절점 번호로만** 맞춥니다. 같은 자리에 있어도 번호가 다르면(disconnect 로 뗀 면) 잇지 않습니다.
- 이웃의 중간절점이 모서리 한가운데에 없어도(굽은 모서리) 그 번호를 씁니다. 자리와, 그 절점이 든 세트 · 속도 · SPC 줄은 건드리지 않습니다.
- 모서리의 1/4 ~ 3/4 밖에 있는 절점은 그 모서리의 중간절점으로 보지 않습니다. 새로 짓고 `[WARN]` 한 줄로 말합니다. 두께 셸을 8 절점 `*ELEMENT_SHELL` 로
  바꿔 적은 덱(ELFORM 16 …)이 이 꼴입니다 — 뒤 네 절점이 윗면의 코너입니다. 층이 비스듬하면 그 코너가 1/4 ~ 3/4 안에 들 수 있어, 섹션이 1차 ELFORM
  (23 · 24 · 55 가 아닌 것)인 셸의 뒤 네 칸은 자리와 상관없이 쓰지 않습니다.
- 한 `assemble` 에서 앞 단계(`disconnect` 의 `mefem` · `czm`)가 뗀 이웃의 중간절점은 쓰지 않습니다. 올린 뒤에 그 이웃을 `replace` · `restack` 해도 함께 쓰는 중간절점은
  지우지 않습니다.
- 이웃으로 보는 것은 주 덱과 인클루드의 20 절점 육면체 · 10 절점 사면체 · 8 · 6 절점 셸입니다. 중간절점이 옛 차례로 적힌 사면체는 절점의 자리로 제
  모서리를 가립니다.
- 인클루드 파일 하나에서 2차 셸과 솔리드가 같은 요소 번호를 써도 둘 다 봅니다(2026-12-26). 이 전 판은 뒤에 적힌 것만 보아, 그 셸과 맞닿은 모서리에 중간절점을 새로 지었습니다(말 없음).
- 이웃끼리 한 모서리에 다른 중간절점을 쓰고 있으면 작은 번호를 쓰고, 그런 모서리의 수를 `[WARN]` 한 줄로 말합니다.
- 한 `assemble` 에서 앞의 `refine` 이 경계 면의 셸을 쪼갠 뒤에도 이웃의 중간절점을 씁니다(2026-12-26 — 이 전 판은 refine 이 지은 절점을 써서 두 파트가 꼭짓점만
  이어졌습니다 · 종료 코드 0). 회귀 `test_refine_neighbor_mids.py`.
- 중간절점의 차례를 모르는 이웃(27 절점 솔리드 …)이나 읽지 못한 인클루드가 있으면 새로 짓고 `[WARN]` 한 줄로 말합니다.

이 전 판은 이웃을 보지 않아, 파트를 나눠 올리면 맞닿은 면의 중간절점이 같은 자리에 두 벌 생기고 꼭짓점만 이어졌습니다(종료 코드 0 · 말 없음). 그런
덱은 세 번에 나눠 이을 수 있습니다 — 2차 파트를 모두 `target_pids` 로 적어 elform 의 1차 요소식(`target_elform: 1`)으로 내리고, 그 산출에 같은 파트를
모두 적어 다시 올리고, `cleanup-nodes`(`mode: safe`)로 남은 절점을 지웁니다. 굽은 모서리는 곧게 펴집니다. 회귀 `test_second_order_neighbor_mids.py`.

### 꼴이 섞인 파트 (2026-12-09 · 사용자 결정 F4-1)

**솔리드는 종료 코드 1** — hex20 · tet10(과 elform 16 · 17 · 23)이 섹션을 그 꼴의 2차 ELFORM 으로 바꿀 파트에 그 꼴이 아닌 솔리드(hex20 이면
사면체 · 오면체, tet10 이면 육면체 · 오면체 — 같은 assemble 의 앞 op 이 더한 요소도 센다 · 두께 셸은 위 「맨 두께 셸」 규칙)가 있으면 쓰지
않고 멈춥니다 — `[ERROR] hex20: 파트에 꼴이 섞였다(PID 900 — 오면체 2 개 · 첫 EID 600099) — 그 꼴(육면체)만 올리면 나머지가 2차 ELFORM 아래
남는다 — target_pid(s) 로 빼거나 꼴마다 파트를 나눠 돌리십시오(사용자 결정 F4-1) — 출력 파일을 쓰지 않았습니다`. 한 `*SECTION_SOLID` 는 2차
육면체(23 — 20 절점 육면체)와 2차 사면체(16 · 17 — 10 절점 사면체)를 함께 담을 수 없어 그 꼴만 올리면 맞게 끝나는 길이 없습니다. 이 전 판은
그 꼴만 올리고 나머지를 1차 카드로 2차 섹션 아래 두었습니다(종료 코드 0 — 되읽기 strict 「기하를 믿을 수 없는 2차 솔리드 파트」 경고뿐).
말뭉치(저장소 339 · `/data` 554 덱)에 hex20 · elform 23 을 모든 파트로 걸면 새로 막히는 덱은 34 입니다(내용이 다른 것 17 — 모두 육면체 + 오면체
파트 · 저장소 `examples/cad_solid_merge_to_deck/stepforge_fragment.k`(PID 900) · `tests/offset/test_multi_material_result.k`(PID 2 · 3 · 10) ·
`tests/offset/test_tet4_offset_result.k`(PID 10), `/data` 의 StepForge `assembled.k`(PID 2 · 11)와 낙하 모델 `MinimumModel*.k` · `DropSet.k` 사본 30
(PID 20 · 21 · 오면체 16)). 이 가운데 `tests/offset` 의 둘은 2026-12-28 에 다시 내어 새 층이 오면체뿐이라 이제 막히지 않습니다. tet10 · elform 16 · 17 은 새로 막히는 덱이 없고, 말뭉치의 실제 assemble 설정 194 에도 막힌 것이 없습니다. 육면체 + 사면체
파트는 말뭉치에 없습니다.

**셸 convert 는 사각 · 삼각을 둘 다 올립니다** — quad8 · tria6 은 대상 가운데 그 꼴(quad8 이면 사각형 · tria6 이면 삼각형 — 이미 2차인 것
포함)이 있는 파트의 1차 다른 꼴도 함께 올립니다(사각 8 절점 · 삼각 6 절점 · 섹션은 그 convert 의 ELFORM — elform 23 · 24 와 같다 · Vol_I
「Shell formulations 23 (quad) and 24 (triangle) can now be mixed in a single part」). 글 — `QUAD8: 사각 · 삼각이 섞인 파트(PID …)의 삼각형 N 개도
6 절점으로 올렸다 — 한 파트의 사각 · 삼각은 둘 다 올린다(elform 23 · 24 와 같다 · 사용자 결정 F4-1)`. 올리는 차례는 사각 다음 삼각이라 중간절점
번호도 elform 23 · 24 와 같습니다. 그 꼴이 없는 파트(quad8 에 삼각형만 든 파트)는 예전처럼 그대로입니다. 섞인 파트의 다른 꼴을 같은 assemble 의
앞 op 이 더하거나 차수를 바꿨으면 §39 의 규칙대로 종료 코드 1 입니다. 이 전 판은 그 꼴만 올려 다른 꼴이 1차 카드로 2차 섹션(23 · 24) 아래
남았습니다(종료 코드 0 · strict 경고 없음 — 말뭉치에서 산출이 바뀌는 덱은 저장소 1 · `/data` 3). 솔버가 2차 섹션 아래 1차 카드를 어떻게 읽는지는 재지 못했습니다
(라이선스 만료). 회귀 `test_convert_mixed_shapes.py`(X · Y · 15 항).

### 2차 꼴이 없는 요소식의 파트 (2026-12-23)

섹션의 ELFORM 이 다음 가운데 하나인 파트는 올리지 않습니다 — 그 요소식에는 2차 꼴이 없어, 16 · 17 · 23 · 24 를 주면 다른 요소가 됩니다.


**표 16-2. 2차로 올리지 않는 요소식 — Vol_I 의 ELFORM 목록에서.**

| 종류 | 솔리드 | 셸 |
|---|---|---|
| 응집 | 19 ~ 22 (음수 포함) | 29 · -29 · 46 · 47 |
| ALE · 오일러 | 5 · 6 · 7 · 11 · 12 | — |
| 음향 | 8 · 14 | — |
| 2차원(평면 응력 · 평면 변형률 · 축대칭) | — | 12 ~ 15 · 43 · 44 · 52 · 55 (`elform: 55` 를 주면 올린다) |
| 사용자 정의 | 101 ~ 105 | 101 ~ 105 |

- **파트를 적지 않았으면** 그 파트만 요소 · 섹션 그대로 두고 나머지를 올립니다. 어느 파트를 왜 두었는지 `[WARN] hex20: PID 2 은 올리지 않고
  그대로 두었다(요소 · 섹션) — 섹션이 응집 요소식(ELFORM 19 ~ 22)이다 …` 로 말합니다. 올린 파트와 맞닿은 면에서는 꼭짓점만 이어지므로, 그 면의
  이어지지 않는 새 중간절점 수를 `[WARN]` 한 줄로 더 알립니다.
- **그 파트를 `target_pid(s)` 로 짚었으면** 종료 코드 1 이고 출력 파일을 쓰지 않습니다. 요소식을 바꿀 뜻이면 먼저 elform 으로 1차 요소식을 준 뒤
  올립니다.
- 섹션의 ELFORM 을 읽지 못하면(매개변수) 재질로 봅니다 — 응집 재질(`*MAT_COHESIVE_…` · 138 · 184 ~ 186 · 240 · 279 · 326)이면 응집 파트입니다.
- elform 의 16 · 17 · 23(솔리드) · 23 · 24(셸)도 같습니다(§18). 101 ~ 105 는 짚어 적어도 전처럼 건너뜁니다(F4-2).
- 파트를 적지 않은 elform 의 1차 요소식(2 · 1 …)도 갈래가 다른 파트의 섹션은 바꾸지 않습니다(§18 「파트를 적지 않은 1차 요소식」).

이 전 판은 그런 파트도 모두 올렸습니다 — 파트를 적지 않은 hex20 이 접착층(ELFORM 19)을 20 절점 · ELFORM 23 의 보통 솔리드로 바꿨습니다(종료 코드 0).
회귀 `test_convert_first_order_only.py`(51 항).

### 정의되지 않은 절점 (2026-12-14 · 11차 검토 D2)

대상 요소가 덱에 정의되지 않은 절점을 가리키면(인클루드 조각 덱 · 읽지 못한 인클루드에만 있는 절점) 중간절점의 자리를 짐작하지 않고 종료
코드 1 입니다 — `[ERROR] hex20: 대상 요소가 정의되지 않은 절점 8 개를 가리킨다(첫째 절점 9 · 요소 2) — 새 절점의 자리를 짐작하지 않는다. …`
(tet10 · quad8 · tria6 · elform 올림도 — §39 「정의되지 않은 절점」). 2026-12-19 부터 펼치지 않은 인클루드의 `*NODE` 도 자리 셈에 씁니다 — 절점이
인클루드에만 있어도 펼친 덱과 같은 산출입니다(§39 · 사용자 결정 B1 ~ B4). 이 전 판은 원점 좌표의 중간절점을 지어 종료 코드 0 이었습니다
(`examples/extract-parts/part2_include.k`). 회귀 `test_undefined_nodes_ops.py` · `test_include_nodes.py`.

### 새 중간절점은 세트 · 초기 속도 · SPC 에 (2026-12-19 · 사용자 결정 K23)

새 중간절점은 모서리 두 끝이 모두 든 목록 절점 세트에 들어가고, 두 끝 모두에 `*INITIAL_VELOCITY_NODE` 줄이 있으면 그 평균(가운데라 보간과 같다)으로 · 두 끝이 함께 막은
`*BOUNDARY_SPC_NODE` 자유도가 있으면 그 자유도로 줄을 더합니다(§39 「새 절점의 부모 절점 규칙」 — `*LOAD_NODE_SET` 이 쓰는 세트 · 범위 꼴 세트 ·
그 밖의 절점 줄 카드는 그대로 두고 경고). 이 전 판은 바닥 고정 면의 새 중간절점이 풀리고 덱에 적은 낙하 속도가 새 절점에 없었습니다(종료 코드 0).
elform 올림도 같습니다.

---

## 17. refine — 메시 세분화

### 용도
요소를 엣지 방향으로 **1:2 또는 1:3** 비율로 균일 세분화합니다.

> **쪼개 지운 요소를 가리키는 카드가 있으면 덱을 쓰지 않습니다**(2026-12-05 · 사용자 결정 K3 (가) — assemble 의 `type: refine` 도 같다). 부모는
> 지워지고 자식이 새 번호를 받으므로 부모를 가리키는 `*SET_SOLID` · `*SET_SHELL` · 이력 · 초기 응력 카드는 없는 요소를 가리키게 됩니다 — 예전엔
> 그 카드를 원문 그대로 실어 rc 0 · 경고 없이 냈습니다. 이제 주 덱과 인클루드 닫힘을 번호 참조 정본(`parser/IdRefs`)으로 보고 블록마다
> `· <키워드>(줄 L) N 곳 · 첫 줄 M · 요소 a, b …` 를 짚고 rc 1(출력 파일 없음)입니다. 족은 지운 요소마다 가립니다(솔리드 부모는 솔리드 카드 ·
> 셸 부모는 셸 카드 — LS-DYNA 는 요소 번호를 족마다 따로 받는다). 정본이 칸 뜻을 단정하지 못한 블록이 그 족을 가리킬 수 있으면
> (`*SET_SOLID_GENERATE` · 이력 `_ID` · 초기 변형률 …) 그것도 거절합니다(이월 적용과 같은 규칙 · 회귀 `test_removed_elem_refs.py` K-3).
> 요소 죽임 `*DEFINE_ELEMENT_DEATH_SOLID` · `_SHELL` · `_BEAM` · `_THICK_SHELL`(맨 · `_TITLE` 의 Card 1 칸 1 = EID)도 2026-12-11 부터 같은 정본이
> 읽습니다(사용자 결정 K5 (가) — `_SET` 은 세트 번호 · 제목 뒤 줄이 둘 이상인 `_TITLE` 은 단정하지 못한 블록 · 회귀 K-5).
> **split · fillet 의 야코비안 고침은 다른 규칙입니다**(2026-12-12 · 사용자 결정 Q1) — 목록 멤버(`*SET_SOLID` …)는 부모 자리에 자식 번호들을
> 넣고 요소 하나를 가리키는 칸만 종료 코드 1 입니다(§39 「쪼개 지운 부모를 가리키는 카드」). refine · meshfix · 이월 적용은 이 K3 그대로입니다 —
> 사용자가 12-12 에 split · fillet 만 그렇게 정했습니다. 그 결정 밖의 자리(정본이 칸 뜻을 단정 못 하는 블록 · 인클루드 안 카드)는 split · fillet
> 도 이 K3 처럼 종료 코드 1 입니다(2026-12-14 U2 결정 · §39 의 보수 규칙).

### 사용법

```bash
KooRemapper.exe refine <config.yaml>
```

### YAML 형식

```yaml
model: base.k
output: refined
target_pid: 0            # 0 = 전체 · 여러 파트면 target_pids: [1, 3] (§13 의 주석과 같다 — PID 마다 한 번씩)
ratio: 2                 # 2 또는 3
```

### 지원 요소 유형


**표 17-1. refine 세분화 결과 — 요소 유형별 ratio=2·3 서브 요소.**

| 요소 | ratio=2 | ratio=3 |
|------|---------|---------|
| QUAD4 | 4개 서브 쿼드 | 9개 서브 쿼드 |
| TRIA3 | 4개 서브 삼각형 | 9개 서브 삼각형 |
| HEX8 | 8개 서브 헥스 | 27개 서브 헥스 |
| 쐐기(PENTA6 — 여섯 절점) | 8개 쐐기(삼각 4 × 축 2) | 27개 쐐기(삼각 9 × 축 3) |
| 피라미드(다섯 절점) | 피라미드 6 + 사면체 4 | 피라미드 19 + 사면체 16 |
| TET4 | 8개 서브 테트 | 27개 서브 테트 |
| 응집 육면체 · 쐐기(`*SECTION_SOLID` ELFORM ±19 ~ ±22) | 4개 — 면 방향으로만 | 9개 — 면 방향으로만 |

**쐐기 · 피라미드 · 사면체 1:3**(2026-12-22 · 사용자 결정) — 네 꼴이 섞인 파트를 함께 쪼개면 면이 하나하나 맞물립니다. 사각 면은 어느 꼴의 것이든 모서리 점과
면 안 점(1:2 는 네 점 평균 · 1:3 은 쌍선형 네 점), 삼각 면은 모서리 점과 무게중심(1:3)을 나눠 씁니다 — 이웃 요소 · 이웃 파트 · 그 면에 붙은 셸이 모두
같은 절점입니다. 자식의 부피는 모두 양수(부모가 양수일 때)이고 합은 부모와 같으며, 두 번 refine 해도 같습니다. 피라미드는 피라미드만으로 나눌 수 없어
그 사이에 사면체 자식이 남습니다(매뉴얼 표준 꼴 `N1 N2 N3 N4 N4 N4 N4 N4`). 콘솔이 꼴마다 부모 수 → 자식 수를 한 줄씩 말합니다(`피라미드 1 → 피라미드 6 + 사면체 4`).

- **카드 꼴** — 자식은 부모의 접힘 꼴을 그대로 받습니다(쐐기 `N1 N2 N3 N4 N5 N5 N6 N6` · `N1 N2 N3 N3 N4 N5 N6 N6` · 두께 셸 쐐기 `n1 n2 n3 n3 n4 n5 n6 n6` ·
  사면체 `N1 N2 N3 N3 N4 N4 N4 N4` 처럼 다르게 접은 꼴도 닫힌 쐐기 · 피라미드 · 사면체면 모두). 아래 · 윗면의 같은 변이 접힌 쐐기 가운데 정규 꼴
  (`N3 = N4` · `N7 = N8`)이 아닌 셋(`N1 N2 N2 N3 N4 N5 N5 N6` …)도 자식을 카드의 칸 차례로 씁니다(2026-12-23 — 이 전 판은 리더가 돌려 담은 정규 꼴로
  써 요소 절점으로 재질축을 잡는 재질의 축이 45° 돌아갔습니다 · 종료 코드 0).
- **재질축**(2026-12-23) — 육면체 · 쐐기 · 피라미드 자식과 셸 자식은 N1→N2(솔리드는 N4 까지)가 부모의 같은 변을 따라가 요소 절점으로 잡는 축(`AOPT` 0 · 셸
  `_BETA`)이 부모와 같습니다(가운데의 뒤집힌 자식은 부호만 반대). 삼각 셸은 이 전 판에서 안쪽 자식의 N1→N2 가 돌아가 `_BETA` 방향이 틀렸습니다(1:2 의 하나 ·
  1:3 의 넷 — 다시 지어야 합니다). **사면체 자식은 그렇게 할 수 없습니다** — 사면체를 1:2 · 1:3 으로 나눈 자식과 피라미드 사이에 남는 사면체의 변은 부모의
  N1 · N2 · N4 틀과 나란하지 않습니다. 그 파트의 재질이 요소 절점으로 축을 잡는 이방성(`AOPT` 0 · 빈 칸)이면 `[WARN] refine: PID … — 재질축을 요소 절점
  차례로 잡는 …` 한 줄을 냅니다(`_ORTHO` 덧카드가 축을 주는 요소는 말하지 않는다). 축을 재질 카드의 벡터 · 좌표계나 `*ELEMENT_SOLID_ORTHO` 로 준 덱에서
  쪼개십시오. 판정은 솔리드에 쓰는 이방성 재질 서른 남짓의 AOPT 칸을 보고, 표에 없는 재질은 말하지 않습니다.
- **응집 솔리드는 면 방향으로만**(2026-12-23 · 사용자 결정 「면 방향으로만 나눈다 — 육면체는 4개나 9개, 쐐기도 4개나 9개로만 나누고 두께 방향은 한 겹을
  지킵니다」) — 파트의 `*SECTION_SOLID` ELFORM 이 ±19 · ±20 · ±21 · ±22 이면 아래 면(N1 ~ N4)과 위 면(N5 ~ N8)만 나누고 두께 방향 모서리(1-5 · 2-6 · 3-7 ·
  4-8)는 그대로 둡니다. 두께 방향은 좌표나 부피가 아니라 칸이 정합니다(Vol_I `*SECTION_SOLID` Remark 7 ~ 9 — 두께 0 이 흔하다 · 6 절점은 N1 N2 N3 N3 N5 N6
  N7 N7). 아래 · 위 면의 새 절점은 저마다 맞붙은 솔리드의 새 절점과 같은 번호이고, 같은 자리에 있어도 아래와 위를 합치지 않습니다. 위아래 짝이 같은 절점인
  칸(균열 끝)도 그대로 나눕니다. 콘솔은 `응집 육면체 12 → 육면체 48(면 방향으로만 …)` 을 말합니다. 섹션은 인클루드의 것과 같은 실행의 앞 elform 이 바꾼 것까지
  보고, 섹션을 못 읽으면(없음 · 매개변수) 재질이 `*MAT_COHESIVE_…`(138 · 184 · 185 · 186 · 240 · 279 · 326)인 파트를 응집으로 보고 `[WARN]` 으로 말합니다. 섹션이 읽히면
  재질과 상관없이 섹션을 따릅니다(재질만 응집인 덱은 LS-DYNA 가 받지 않는다). 아래와 위가 사각형 · 삼각형으로 짝을 이루지 않는 요소는 종료 코드 1 입니다.
  옆면을 나눠 쓰는 솔리드도 함께 쪼갰으면 그 솔리드의 두께 방향 모서리에 매달린 절점이 남으므로 `[WARN] refine: 응집 요소 N개(PID …)의 옆면을 나눠 쓰는 요소도
  쪼갰다 …` 로 말합니다. 이 전 판은 육면체로 쪼개 두께 방향이 두 · 세 겹이 되었습니다(안쪽 겹은 맞붙은 솔리드가 없고, 두께 0 이면 겹친 절점 · 종료 코드 0 —
  다시 지어야 합니다). 응집 셸(ELFORM ±29)과 두께 셸은 이 규칙 밖입니다.
- **면을 적은 세그먼트도 자식 면으로**(2026-12-23 · 사용자 결정 「면도 같이 나눈다 — 면 하나를 자식 면 4개나 9개 줄로 바꿉니다」) — 쪼갠 요소의 면을 절점으로 적은
  줄을 자식 면의 줄로 바꿉니다. `*SET_SEGMENT`(`_TITLE` · `_GENERAL` 의 SEG · DSEG)는 번호를 그대로 두고 줄만 바꾸고, `*LOAD_SEGMENT`(`_ID` · `_NONUNIFORM`) ·
  `*LOAD_BLAST_SEGMENT` · 열 경계(`*BOUNDARY_FLUX` · `_CONVECTION` · `_RADIATION` 의 `_SEGMENT`)는 같은 값으로 줄을 늘립니다. 자식은 부모 면의 법선 방향과 N1→N2 방향, 나머지 칸(A1 ~ A4 ·
  LCID · SF · AT …)을 물려받습니다. 꼭짓점마다 값이 다른 카드(`_NONUNIFORM` 의 P · `*BOUNDARY_FLUX_SEGMENT` 의 MLC)는 부모 면 위에서 보간합니다 — 총 힘과 합 모멘트가 쪼개기
  앞과 같습니다. 삼각 면(N3 = N4) · 셸 면 · 2 차원 덱의 선분도 나누고, 응집 요소의 옆면은 두께 방향을 나누지 않아 2 · 3 줄이 됩니다. 쪼개지 않은 요소의 면은 글자까지 그대로입니다.
  번호를 단 `*LOAD_SEGMENT_ID` 는 첫 자식만 그 블록에 두고 나머지는 바로 뒤의 `*LOAD_SEGMENT` 로 씁니다(번호가 겹치지 않게). 바꾼 수를 한 줄로 말합니다(`refine: 쪼갠 요소의
  면을 적은 세그먼트 7 개를 자식 면 28 개로 바꿨다 — *SET_SEGMENT 11(4 → 16) · …`). 이 전 판은 부모의 꼭짓점 그대로 두어 압력 · 접촉이 새 절점에 걸리지 않았습니다(종료 코드 0).
- **고치지 못하는 면은 말한다** — 인클루드 안의 줄(파일마다 수) · 면이나 변을 번호로 적은 줄(`*SET_SEGMENT_GENERAL` 의 PSLDFi · SET_SLDFi · BRSLDFi, `*LOAD_SEGMENT_SET_NONUNIFORM`
  의 EFi) · 요소의 면이 아닌 네 절점 · 2차 면(6 · 8 절점) · 값이 매개변수(`&`)인 줄은 그대로 두고 `[WARN]` 을 냅니다. 인클루드 안의 것은 `flatten_includes: true` 로 펼치면 나뉩니다.
- **번호를 `&변수` · `<식>` 으로 적은 요소**(2026-12-28) — 쪼갤 요소에 그런 것이 있으면 종료 코드 1 이고 덱을 쓰지 않습니다(`split` 도 같다). 이 전 판은 옛 요소를 지우지 못해 자식과
  겹친 덱을 냈습니다(종료 코드 0). 회귀 `test_new_part_number_clash.py`.
- **쪼개지 않은 이웃**(2026-12-23) — 일부 파트만 쪼개면(`target_pid(s)`) 쪼갠 면 · 모서리를 나눠 쓰는 이웃 요소에 새 절점이 이어지지 않습니다(매달린
  절점 — 하중을 받으면 그 자리에 틈이 벌어진다). refine 은 그대로 쪼개고 `[WARN] refine: 쪼갠 면 · 모서리를 나눠 쓰는 요소 N개(PID P k개 · …)는 쪼개지
  않았다 …` 로 PID 와 수를 말합니다. 이웃 파트를 1:2 와 1:3 으로 다르게 쪼갠 때도 나눠 쓰는 모서리 수를 말합니다. 덱을 쓸 때 한 번 세므로 뒤의 refine 이
  이웃을 마저 쪼갰으면 말하지 않습니다. 셸 · 솔리드와 보(펼치지 않은 인클루드 안의 것까지)를 셉니다. 이 전 판은 말이 없었습니다.
  보는 두 끝(N1 · N2)이 쪼갠 모서리일 때 셉니다(2026-12-28 — 그 전엔 세지 않아 말이 없었습니다). refine 은 보를 쪼개지 않으므로 그 수를 따로 말합니다. 새 절점에 맞춰 보를 직접 나누십시오.
  회귀 `test_refine_review_1223.py`.
- **이미 2차인 이웃과 맞닿은 모서리**(2026-12-26) — 1:2 는 그 모서리에 새 절점을 짓지 않고 이웃의 중간절점 번호를 다시 씁니다. 맞추는 규칙은 §16 「이미 2차인 이웃과
  맞닿은 면」 과 같습니다(번호로만 맞추고, 굽은 모서리면 그 절점의 자리를 그대로 씁니다). 콘솔은 `refine: 맞닿은 모서리 4 곳은 이미 2차인 이웃의 중간절점을 다시
  썼다(새로 짓지 않았다)` 라고 말합니다. 1:3 은 나누는 자리가 달라 예전과 같습니다. 이 전 판은 같은 자리에 절점을 하나 더 지어 두 파트가 꼭짓점만 이어졌습니다(종료 코드 0 ·
  말 없음). 회귀 `test_refine_neighbor_mids.py`.
- **ESORT** — 사면체 · 쐐기가 육면체와 한 파트에 섞이면 LS-DYNA 는 축퇴 육면체로 풀고, `*CONTROL_SOLID` 의 ESORT(기본 0 — 가르지 않음)를 켜야 type 10 ·
  15 로 갈라 풉니다(Vol_I `*ELEMENT_SOLID` Remark 3). 피라미드만 있던 파트도 refine 뒤에는 사면체가 섞이므로 확인하십시오 — refine 은 이 카드를 고치지 않습니다.
- **종료 코드 1**(산출 없음) — 고유 절점이 일곱이거나 납작하게 접힌 요소(나눌 법이 없다) · 두께 셸의 사면체 · 피라미드 꼴 · 변환 옵션(`_H8TOH20` …)을 단
  피라미드(사면체 자식이 섞인다)는 `refine: 대상에 나눌 법이 없는 꼴의 요소가 있다(… — 첫 요소 E · PID P)` 로 멈춥니다. `target_pid(s)` 로 그 파트를 빼되, 그
  파트가 쪼갠 이웃과 면을 나눠 쓰면 위의 매달린 절점이 남습니다. 2026-12-23 부터 절점 칸이 빈 요소는 `절점 칸이 비었다(N8)` 로 칸을 말하고(이 전 판은 0 을
  절점으로 세어 「고유 절점 8 개로 접힌 육면체」), 고유 절점이 셋보다 적거나 마주 보는 절점이 같은 셸도 같은 글로 멈춥니다(이 전 판은 겹친 절점을 만들었습니다).
- **종료 코드 1** — 한 파트의 요소가 주 덱과 인클루드에 나뉘어 있거나, 파트를 적지 않았는데 인클루드에만 있는 파트가 있으면 멈춥니다([§3.1(i)](#31-yaml-공통-규칙-모든-op)). 리더가 잃은 요소가 있는 덱(같은 요소
  번호 · 절점 칸이 모자란 카드 · 두 줄로 적은 두께 셸)도 멈춥니다(§11).
- **이 전 판** — 쐐기(1:2 · 1:3)와 사면체 1:3 은 말 없이 그대로 두고(이웃 육면체만 쪼개져 매달린 절점), 피라미드와 위의 접힌 꼴은 육면체로 쪼개 같은 자리에
  겹친 절점을 만들었습니다. `target_pids` 의 1:3 은 두 파트가 나눠 쓰던 사각 면마다 겹친 절점 넷을, 솔리드 면에 절점을 나눠 써 붙인 셸은 면 안에 겹친 절점을
  만들어 그 자리에서 떨어졌습니다. 셸의 다른 변이 접힌 삼각형(`N1 N2 N3 N1`)도 사각으로 쪼갰습니다. 모두 종료 코드 0 이었으니 그런 덱은 다시 지어야 합니다.

회귀 `test_refine_split_shapes.py` · `test_refine_review_1223.py` · `test_refine_layers_segments.py`. 솔버로는 확인하지 못했습니다(라이선스 만료).

**자식의 방향**(2026-12-22) — 자식은 모두 부모와 같은 방향이고 크기의 합은 부모와 같습니다. 이 전 판은 QUAD4 1:3 이 왼쪽 변의 두 1/3 절점을 바꿔 써
아홉 자식 가운데 하나가 제 몸이 꼬인 나비꼴(넓이 0)이고 그 위 · 아래 둘의 넓이가 1.5 배였으며(합은 같아 총 넓이로는 드러나지 않았습니다), TET4
1:2 는 여덟 자식 가운데 둘이 음의 부피였습니다. 둘 다 종료 코드 0 이었으니 그 판으로 쪼갠 덱은 다시 지어야 합니다. 회귀
`test_refine_child_orientation.py`.

맨 두께 셸(`*ELEMENT_TSHELL` — 리더가 육면체로 담는다)은 육면체처럼 8 · 27 개로 쪼개되 자식을 `*ELEMENT_TSHELL` 에 씁니다(2026-12-04 · 6).
자식은 부모의 국소 절점 차례를 받아 두께 방향(N1-N4 → N5-N8)이 부모와 같고 두께는 1/2 · 1/3 입니다(두께 셸을 두께 방향으로 겹쳐 쌓는
꼴). assemble 의 `split` 도 같습니다. 이 전 판은 자식을 `*ELEMENT_SOLID` 로 써 두께 셸 파트(`*SECTION_TSHELL`)에 솔리드 요소가 섞인 덱을
냈습니다(종료 코드 0). 회귀 `test_tshell_card_defects.py` R-3 · R-4.

**정의되지 않은 절점**(2026-12-14 · 11차 검토 D2) — 대상 요소가 덱에 정의되지 않은 절점을 가리키면 자식 절점의 자리를 짐작하지 않고 종료 코드
1 입니다(`refine: 대상 요소가 정의되지 않은 절점 N 개를 가리킨다(첫째 절점 … · 요소 …) — …` · 출력 없음 — assemble 의 split · convert · elform
올림도 같다 · §39). 펼치지 않은 인클루드의 `*NODE` 는 2026-12-19 부터 자리 셈에 씁니다(§39). 이 전 판은 원점 좌표의 자식 절점을 지어 종료 코드 0
이었습니다(`examples/extract-parts/part2_include.k`). 회귀 `test_undefined_nodes_ops.py` · `test_include_nodes.py`.

**새 절점은 세트 · 초기 속도 · SPC 에**(2026-12-19 · 사용자 결정 K23) — 모서리 위 새 절점(가운데 · 1/3 · 2/3)은 그 두 끝, 면 가운데 · 면 안 절점 ·
셸 가운데는 그 면의 꼭짓점, 몸 가운데 · 몸 안 절점은 그 요소의 꼭짓점을 부모로 셈해, 부모가 모두 든 목록 절점 세트에 넣고 `*INITIAL_VELOCITY_NODE`
(부모 안 보간 — 1:3 의 1/3 · 2/3 자리 · 면 안 · 몸 안은 선형 · 쌍선형 · 삼선형 가중 · 결정 B4) · `*BOUNDARY_SPC_NODE`(부모가 함께 막은 자유도) 줄을
더합니다(§39 「새 절점의 부모 절점 규칙」). assemble 의 split 도 같습니다
(새 절점은 아랫면 · 윗면 절점을 잇는 모서리 위 — 그 두 끝).

---

## 18. elform — 요소 공식 변경

### 용도
기존 요소의 **ELFORM** 번호를 변경합니다.

### 사용법

```bash
KooRemapper.exe elform <config.yaml>
```

### YAML 형식

```yaml
model: base.k
output: modified
target_pid: 0            # 0 = 전체 · 여러 파트면 target_pids: [1, 3] (목록은 한 처리로 — §16 「나눠 쓰는 섹션은 사본으로」)
target_elform: "2"       # 숫자 또는 별칭
```

### 고체 요소 별칭


**표 18-1. elform 고체 요소 별칭 — 별칭과 LS-DYNA ELFORM 번호.**

| 별칭 | ELFORM | 설명 |
|------|--------|------|
| `constant_stress` | 1 | 상수 응력 (UR) |
| `fully_integrated` | 2 | 완전 적분 |
| `tet4` | 13 | 4절점 사면체 |
| `tet10` | 17 | 10절점 사면체 |
| `hex20` | 23 | 20절점 헥사 |

### 셸 요소 별칭


**표 18-2. elform 셸 요소 별칭 — 별칭과 LS-DYNA ELFORM 번호.**

| 별칭 | ELFORM |
|------|--------|
| `belytschko_tsay` | 2 |
| `hughes_liu` | 1 |
| `fully_integrated_shell` | 16 |
| `quad8` | 23 |
| `tria6` | 24 |

### 숫자 · 별칭은 파트마다 그 섹션 종류로 (2026-12-06 · 사용자 결정 G1-1 · G1-2)

같은 숫자가 섹션 종류마다 다른 요소를 뜻합니다(2 = 완전적분 S/R 솔리드 · Belytschko-Tsay 셸 · 두께 셸 2 × 2 적분, 16 = 10 절점 사면체 ·
차수 그대로인 완전적분 셸). 숫자는 대상 파트마다 그 파트 섹션 종류(`*SECTION_SOLID` · `*SECTION_SHELL` · `*SECTION_TSHELL`)의 ELFORM 으로
읽어 따로 적용합니다. 별칭은 제 종류(표 18-1 솔리드 · 표 18-2 셸)의 파트에만 적용합니다.

**표 18-3. elform 숫자를 섹션 종류마다 읽는 법 — 받는 수(Vol_I 의 ELFORM 목록)와 차수 올림 · 내림.**

| 섹션 종류 | 받는 수 | 차수 올림 | 그 밖의 수 |
|---|---|---|---|
| `*SECTION_SOLID` | Vol_I 목록(0 · 1 · -1 · -2 · 2 ~ 29 · -18 · -19 · -21 · 41 · 42 · 43 · 45 · 47 · 60 · 62 · 98 · 99 · 101 ~ 105 · 115) | 16 · 17 — 1차 사면체를 10 절점으로 · 23 — 1차 육면체를 20 절점으로(이미 그 차수인 파트는 섹션만) · 그 꼴이 아닌 솔리드가 섞인 파트는 종료 코드 1(§16 「꼴이 섞인 파트」) · 24 ~ 29 는 이 바이너리가 그 차수로 올리지 못해 건너뜀 | 섹션만 바꾸고, 2차 요소가 있는 파트는 그 요소를 1차로 내림 |
| `*SECTION_SHELL` | Vol_I 목록(1 ~ 18 · -16 · 20 ~ 27 · ±29 · 30 · 41 ~ 44 · 46 · 47 · 52 · 54 · 55 · 98 · 99 · 101 ~ 105 · 201) | 23 — 사각형 · 24 — 삼각형이 있는 파트만. 한 파트에 사각 · 삼각이 섞이면 둘 다 올림(사각 8 절점 · 삼각 6 절점 — Vol_I 「Shell formulations 23 (quad) and 24 (triangle) can now be mixed in a single part」) | 섹션만 바꾸고, 2차 셸이 있는 파트는 그 셸을 1차로 내림(예 16 — 4 절점 완전적분 셸) |
| `*SECTION_TSHELL` | 1 · 2 · 3 · 5 · 6 · 7 | 없음 | 그 밖의 수 · 모든 별칭은 건너뜀 |

건너뛰는 파트(그 종류의 Vol_I 목록에 없는 수 · 다른 종류의 별칭 · 올릴 꼴이 없는 파트 · 사면체 · 오면체만 받는 수인데 그 꼴이 없는 파트(아래 절) · 솔리드 24 ~ 29 · 덧카드가 따라야 하는 101 ~ 105 · 셸 201
과 섹션이 101 ~ 105 인 파트(아래 절) · 응집 · ALE · 음향 · 2차원 셸처럼 2차 꼴이 없는 요소식을 올리려는 파트(§16 — 그 파트를 짚어
적었으면 종료 코드 1) · 옵션 섹션 `_EFG` · `_SPG` · `_MISC` · `_PERI` … · 인클루드 안의 섹션 · 섹션 번호가 없는 파트)는 섹션을
그대로 두고 까닭마다 경고 한 줄을 냅니다 —
`[WARN] elform: 파트 N 개(PID …)는 섹션을 그대로 두고 건너뛰었다 — <까닭>`. 끝 글은 종류마다 바꾼 파트 수를 따로 셉니다 —
`ELFORM: changed to N — *SECTION_SOLID a part(s), *SECTION_SHELL b part(s), *SECTION_TSHELL c part(s)`. 바꾼 파트가 하나도 없어도 종료
코드 0 입니다. 내림은 2차인 카드만 고쳐 씁니다(1차 셸 카드는 바이트 그대로 — 이 전 판은 파트의 셸 카드를 모두 고쳐 썼습니다). 셸 카드는 그
블록의 고정폭으로 가릅니다(8 자리를 꽉 채워 칸 사이 빈칸이 없는 번호 · 콤마 꼴도 — 2026-12-12 · 이 전 판은 빈칸으로 갈라 그런 카드를 못 읽고
그대로 두어 「downgrade to 2」 라 말하고 8 절점 카드를 ELFORM 2 아래 남겼습니다 · 종료 코드 0 · 회귀 `test_card_read_defects.py` Z-4).

이 전 판은 숫자를 대상 전체에 한 종류로 읽었습니다 — 대상에 4 절점 셸이 하나라도 있으면 셸로 보고 솔리드 섹션은 그대로 둔 채 「ELFORM:
changed to 2 for 5 part(s)」 라고 말했고, 셸 별칭 `fully_integrated_shell`(16)이 사면체를 10 절점으로 올렸으며, 셸 16 을 받은 8 절점 사각 셸
파트는 아무것도 안 바뀌었고, `*SECTION_TSHELL` 은 어떤 수에도 그대로인데 셈에 넣었습니다(모두 종료 코드 0). 같은 assemble 의 앞 op 이 더하거나
차수를 바꾼 요소의 규칙(§39 · F2-2)은 그대로입니다 — 올림은 convert 와 같이, 1차 수는 그 파트에 앞 op 이 차수를 바꾼 요소가 있으면 종료 코드
1 입니다. 바뀌는 파트가 바뀌지 않는 파트(건너뛴 파트 포함)와 섹션을 나눠 쓰면 바뀌는 파트만 섹션 사본으로 옮깁니다(§16 「나눠 쓰는
섹션은 사본으로」 · 사용자 결정 G2). 회귀 `test_elform_section_kinds.py`(E · 21 항).

같은 assemble 의 앞 op 이 지은 **새 파트**(주 덱 `*PART` 에 없는 PID — offset · restack 의 층 · fillet 의 사면체 파트 …)도 「전부」 와
`target_pid` 의 대상입니다(2026-12-12 · 10차 재검토 R4). 그 `*PART` · 섹션은 앞 op 이 덧붙인 블록에 있어 elform 이 고쳐 쓰지 못하므로, 그
파트를 고쳐야 하면(섹션 ELFORM 이 바뀌거나 요소를 올리고 내린다) §39 의 F2-2 글(`elform: 같은 실행의 앞 op(offset)이 더한 요소 9 개(PID 10 ·
첫 EID 28) 가 대상에 있다 — … assemble 을 둘로 나눠 …`)로 종료 코드 1 이고, 건너뛰는 꼴이거나 이미 그 ELFORM 이면 두 걸음과 같습니다(건너뜀
경고에도 그 PID 가 든다). 이 전 판은 「전부」 가 주 덱 파트만 세어 새 파트의 섹션을 그대로 둔 덱을 종료 코드 0 으로 냈고(두 걸음은 바꾼다 ·
23 은 새 파트 요소도 올리지 않았다), 새 PID 를 `target_pid` 로 주면 `elform: part 10 not found` 였습니다. 실물 assemble 설정 194 에 새로 막힌
것은 없습니다. 회귀 `test_chain_new_part_sections.py` E · F.

같은 assemble 의 앞 `disconnect full` 이 섹션을 `*SECTION_SOLID_PERI` 로 바꾼 파트는 옵션 섹션처럼 그대로 두고 `[WARN]` 으로 말합니다(2026-12-26 · 두 걸음과
같습니다). 이 전 판은 「changed to 1」 이라 말하면서 섹션은 그대로였고, 파트 하나만 고르면 그 파트만 솔리드 섹션으로 되돌아갔습니다(종료 코드 0). 회귀
`test_chain_element_state.py` K-1.

### 사면체 · 오면체만 받는 요소식 (2026-12-26)

솔리드 ELFORM 4 · 10 · 13 · 42 · 60 은 4 절점 사면체, 15 · ±21 · 22 · 115 는 6 절점 오면체만 받습니다(Vol_I `*SECTION_SOLID`). 육면체 파트에 주면 LS-DYNA 는 앞 네
(여섯) 절점만 읽습니다. 그래서 elform 은 파트에 든 요소의 꼴을 먼저 봅니다.

- 그 꼴이 하나도 없는 파트는 섹션과 요소를 그대로 두고 `[WARN]` 으로 말합니다. 파트를 짚어 적었어도 같습니다(종료 코드 0 — 사용자 결정 G1-1 의 규칙).
- 그 꼴과 육면체가 섞인 파트는 종료 코드 1 입니다(산출 없음 — §16 「꼴이 섞인 파트」 와 같습니다).
- 사면체와 오면체가 섞인 파트는 바꾸고, `*CONTROL_SOLID` 의 ESORT 를 켜야 한다고 `[WARN]` 으로 말합니다.
- 같은 assemble 의 뒤 `replace` 가 요소를 갈아 끼울 파트는 이 검사를 하지 않습니다.

이 전 판은 20 절점 육면체 파트에 13 을 주면 아랫면 네 절점만 남긴 부피 0 사면체를 썼고, 8 절점 육면체 파트는 섹션만 바꿨습니다(종료 코드 0 · 말 없음). 15 · 20 절점
사면체 파트는 이제 네 꼭짓점의 사면체로 내립니다. 회귀 `test_elform_shape_only.py`.

### 뒤 네 절점이 중간절점이 아닌 셸 (2026-12-26)

두께 셸을 `*ELEMENT_SHELL` 로 바꿔 적은 덱(ELFORM 16 …)은 N5 ~ N8 에 윗면의 코너를 들고 있습니다. 그 파트에 23 · 24(또는 quad8 · tria6)를 걸면 LS-DYNA 가 그 넷을
모서리의 중간절점으로 읽어 요소가 망가집니다. 그래서 1차 요소식의 셸이 뒤 절점을 모서리 가운데(1/4 ~ 3/4) 밖에 들고 있으면, 파트를 짚어 적었을 때는 종료 코드 1(산출
없음)이고 적지 않았을 때는 그 파트를 그대로 두고 `[WARN]` 으로 말합니다. 올리려면 먼저 1차 요소식(16 · 2 …)을 주어 그 절점을 뗀 산출을 만들고, 그 산출을 올립니다.
뒤 절점이 정말 모서리 가운데에 있는 셸은 예전과 같습니다. 이 전 판은 섹션 번호만 바꿨습니다(종료 코드 0 · 말 없음). 회귀 `test_elform_thick_shell_corners.py`.

### 덧카드가 따라야 하는 ELFORM 은 건너뜀 (2026-12-09 · 사용자 결정 F4-2)

ELFORM 101 ~ 105(사용자 정의 요소)는 섹션 Card 1 뒤에 「NIPP NXDOF IUNF IHGF ITAJ LMC NHSV ILOC」 카드와 적분점 카드 NIPP 장(LMC 가 있으면 그 값
카드도)이 따라야 하고(Vol_I `*SECTION_SOLID` · `*SECTION_SHELL` · 부록 C), 셸 201 은 IGA 셸로 다른 요소 키워드(`*ELEMENT_SHELL_NURBS_PATCH`)를
씁니다. 셋 다 Vol_I 목록 안의 수지만 elform 은 그 카드를 짓지도 지우지도 않으므로, 대상 수가 101 ~ 105 · 셸 201 인 파트와 섹션이 이미
101 ~ 105 인 파트(다른 수로 바꾸려는 파트)는 「목록에 없는 수」 와 같이 섹션을 그대로 두고 건너뜁니다(종료 코드 0 · 올림도 하지 않는다). 글 —
`[WARN] elform: 파트 N 개(PID …)는 섹션을 그대로 두고 건너뛰었다 — 덧카드가 따라야 하는 ELFORM(101) — elform 은 그 카드를 짓지 않는다` ·
`… — 섹션이 덧카드가 따르는 ELFORM(101 ~ 105)이다 — elform 은 그 카드를 지우지 않는다`. 이 전 판은 ELFORM 칸만 고쳐 덧카드 없는 「1 101」
섹션(LS-DYNA 가 다음 키워드 자리에서 Card 2 를 찾는다)을 내거나, 101 섹션을 1차 수로 바꾸고 덧카드를 남겨 다음 섹션의 카드로 읽히게
했습니다(종료 코드 0 · 되읽기 strict 「망가진 카드」). 말뭉치(저장소 339 · `/data` 549 덱)에 ELFORM 101 ~ 105 · 201 섹션은 없습니다. 솔리드 201 은
`*SECTION_SOLID` 의 ELFORM 목록에 없어 예전처럼 「목록에 없는 수」 로 건너뜁니다. 회귀 `test_elform_user_defined.py`(U · 9 항).

섹션 ELFORM 을 고치는 자리는 convert 와 같습니다(§16 「섹션 ELFORM 은 어디를 고치나」 — `_TITLE` 섹션은 제목 줄을 건너 Card 1 · 쌓인
묶음도 저마다 · 2026-12-04 · 이 전 판은 `_TITLE` 섹션을 그대로 두고 「ELFORM: changed to 2」 라고 말했다).

1차 ELFORM(13 · 10 · 1 · 2 …)으로 내리면 대상 파트의 변환 옵션 요소(`*ELEMENT_SOLID_TET4TOTET10` · `_H8TOH20` · `_H8TOH27` · `_H8TOH64`)는
옵션을 떼고 맨 `*ELEMENT_SOLID` 의 같은 절점 카드로 옮깁니다(「conversion option dropped from N element(s)」 · 2026-12-04 · 9). 옵션은 섹션
ELFORM 이 2차여야 합니다(Vol_I *ELEMENT_SOLID Remark 1 「the element type must be specified as either 16 or 17」) — 이 전 판은 섹션만 1차로
고치고 옵션 키워드를 그대로 두었습니다(종료 코드 0). 다른 옵션과 쌓은 꼴(`_ORTHO_TET4TOTET10` …)은 종료 코드 1 입니다. 회귀
`test_order_change_defects.py` O-4 ~ O-7.

셸의 `*ELEMENT_SHELL_SHL4_TO_SHL8` 도 2026-12-26 부터 같습니다 — 이 옵션만 떼고 두께 · OFFSET 같은 다른 옵션은 남깁니다([§3.1](#31-yaml-공통-규칙-모든-op) (s)).

올림(16 · 17 · 23 · 셸 23 · 24)의 대상 요소가 덱에 정의되지 않은 절점을 가리키면 종료 코드 1 입니다(`elform: 대상 요소가 정의되지 않은 절점
N 개를 가리킨다 …` · 2026-12-14 · 11차 검토 D2 · §16 · §39). 이 전 판은 원점 좌표의 중간절점을 지어 종료 코드 0 이었습니다.

올림이 지은 새 중간절점은 convert 와 같이 모서리 두 끝이 모두 든 목록 절점 세트에 들어가고 `*INITIAL_VELOCITY_NODE`(두 끝 값의 평균) ·
`*BOUNDARY_SPC_NODE`(두 끝이 함께 막은 자유도) 줄을 받습니다(2026-12-19 · 사용자 결정 K23 · B4 · §39 「새 절점의 부모 절점 규칙」).

### 파트를 적지 않은 1차 요소식 (2026-12-23)

`target_pid(s)` 를 빼고 1차 요소식을 주면(`target_elform: 2` …) 응집 · ALE · 음향 · 2차원 셸 파트(§16 표 16-2)의 섹션은 바꾸지 않습니다. 그 파트가 어느
것이고 왜 두었는지 `[WARN] elform: 파트 1 개(PID 2)는 섹션을 그대로 두고 건너뛰었다 — 섹션이 응집 요소식(ELFORM 19 ~ 22)이다 …` 로 말합니다(종료 코드 0).

- **같은 갈래 안에서는 바꿉니다** — `target_elform: 20` 은 ELFORM 19 의 접착층을 20 으로 바꿉니다.
- **파트를 짚어 적으면 바꿉니다** — 접착층을 보통 솔리드로 바꿀 뜻이면 그 PID 를 `target_pid(s)` 로 적습니다(사용자 결정 G1-1).
- 섹션의 ELFORM 을 읽지 못하면(매개변수) §16 처럼 재질로 봅니다.
- **거꾸로도 같습니다**(2026-12-26) — 파트를 적지 않고 응집 요소식(`target_elform: 19` · `20` …)을 주면 응집 파트에만 주고, 보통 파트는 그대로 두고 `[WARN]` 으로
  말합니다. 보통 파트를 응집 요소로 바꿀 뜻이면 그 PID 를 적습니다. 이 전 판은 덱의 모든 파트를 응집 요소로 바꿨습니다(종료 코드 0).

이 전 판은 그 파트의 섹션까지 바꿔, 접착층이 말없이 보통 솔리드 요소가 됐습니다(종료 코드 0). 회귀 `test_convert_first_order_only.py` E-8.

### 내린 뒤 남는 중간절점 (2026-12-23)

2차 요소를 1차로 내리면 중간절점은 `*NODE` 에 남습니다. 솔리드 · 셸이 더는 쓰지 않는 수를 한 줄로 말합니다 — `ELFORM: 솔리드 · 셸이 더는 쓰지 않는
중간절점 37 개는 지우지 않고 남긴다 — cleanup-nodes 로 지울 수 있다`(§47 의 `mode: safe`). 아직 2차인 이웃 파트가 쓰는 절점은 세지 않습니다(인클루드에
든 이웃도 — 읽지 못한 인클루드가 있으면 그렇게 덧붙인다 · 2026-12-24). 하중 ·
구속처럼 다른 카드가 쓰는 절점은 이 수에 들지만 `cleanup-nodes` 가 남깁니다. 이 전 판은 말이 없었습니다. 회귀 `test_elform_loose_midnodes.py`.

---

## 19. disconnect — 노드 분리

### 용도
지정 파트의 경계면 노드를 **분리**하여 비연속 인터페이스를 생성합니다.

### 사용법

```bash
KooRemapper.exe disconnect <config.yaml>
```

### YAML 형식

```yaml
model: base.k
output: disconnected
target_pid: 1            # 0 · 생략 = 모든 파트 · 여러 파트면 target_pids: [1, 3] — 파트마다 차례로(§39 「파트 고르기」)
mode: full               # full | czm | mefem
cohesive_part_id: 0      # CZM 모드 파트 ID (0=자동 · 모델이 쓰지 않는 번호)
failure_strain: 0.05     # CZM 파괴 변형률
```

> **응집 파트의 번호(2026-12-28)**: `cohesive_part_id` 가 모델이 이미 쓰는 파트 번호면 종료 코드 1 이고 산출을 쓰지 않습니다. 파트 카드 · 요소만 쓰는 PID · 인클루드의 파트 ·
> 절점 강체(`*CONSTRAINED_NODAL_RIGID_BODY`)의 PID 를 모두 봅니다. 빼면 그 번호들을 피한 새 번호를 냅니다. 이 전 판은 확인하지 않아 같은 번호의 `*PART` 가 둘인 덱을
> 냈습니다(종료 코드 0). 회귀 `test_new_part_number_clash.py`.

### 모드별 동작


**표 19-1. disconnect 모드 — full·czm·mefem 동작과 LS-DYNA 출력.**

| 모드 | 동작 | LS-DYNA 출력 |
|------|------|-------------|
| `full` | 경계 노드 단순 분리 + PERI 요소 | `*SECTION_SOLID_PERI` (ELFORM=48, DR=1.01) |
| `czm` | 분리 면에 응집 요소 삽입 | `*ELEMENT_SOLID` (cohesive) + `*MAT_COHESIVE_*` |
| `mefem` | 미세균열 확장 파라미터 설정 | `*MAT_ADD_EROSION` (EPPF 값) |

> **2차 솔리드 · 두께 셸**(2026-12-04 · 사용자 결정 「2차 · 두께 셸 기존 결함」)
> - **2차 솔리드**(20 절점 육면체 — ELFORM 23 맨 두 카드 · `*ELEMENT_SOLID_H20` / 10 절점 사면체 — ELFORM 16)는 붙은 면의 **중간절점까지**
>   PID 마다 나눕니다(중간절점의 차례는 convert 가 쓰는 것과 같다 — N9-N20 · 사면체 N5-N10 은 §16 · 옛 차례로 적힌 대상은 종료 코드 1). mefem 은 코너와 같이 같은 자리 절점끼리
>   묶고(`*CONSTRAINED_TIED_NODES_FAILURE`), 카드는 Card 1(EID PID)과 덧카드를 두고 절점 줄만 고칩니다. 이 전 판은 코너만 나눠 중간절점이
>   두 파트에 묶인 채 남았고, 고친 맨 카드를 코너 여덟의 한 줄로 써 20 절점 카드가 깨졌습니다(종료 코드 0 · `_H20` 은 1).
> - **czm 은 2차 붙은 면도 중간절점까지 접착 요소로 묶습니다**(2026-12-04 · 사용자 결정 「권고 없던 셋 — 셋 다 짓는다」). LS-DYNA 의 접착
>   요소는 1차뿐이라(8 절점 ELFORM ±19 · 20 — 마주 보는 짝 1-5 … 4-8 · 6 절점 쐐기 ±21 · 22 — Vol_I `*SECTION_SOLID` Remark 7 · 8) 2차 면을
>   **그 면의 절점만으로**(새 절점 없이) 1차 조각으로 나눕니다 — 20 절점 육면체 면(코너 넷 + 중간 넷)은 코너 삼각형 넷 + 가운데 사각형
>   하나(접착 요소 다섯), 10 절점 사면체 면(코너 셋 + 중간 셋)은 코너 삼각형 셋 + 가운데 삼각형 하나. 사각형만으로 덮으려면 면 가운데에 새
>   절점이 있어야 하는데 그 절점은 솔리드에 붙지 않아 뜹니다 — 이 나눔이 면의 절점을 다 꼭짓점으로 쓰는 덮음입니다. 조각은 부모 면의 감김(아래
>   넷 = 낮은 PID 쪽 절점 · 위 넷 = 높은 PID 쪽 새 절점 — 법선이 낮은 쪽에서 높은 쪽으로)을 따르고, 삼각형은 사면체 면의 접착 요소와 같은
>   `N1 N2 N3 N3 N5 N6 N7 N7` 꼴로 한 접착 파트(ELFORM 19)에 듭니다 — `*CONTROL_SOLID` ESORT > 0 이면 LS-DYNA 가 삼각형을 ELFORM 21 로
>   가릅니다(disconnect 는 `*CONTROL_SOLID` 를 더하지 않는다). 벌어짐은 조각마다 1차로 보간되어 옆의 2차 솔리드보다 거칩니다(나눔이 촘촘하면
>   줄어든다). 2차 솔리드와 1차 솔리드가 맞붙은 면 · 코너만 같이 쓰고 중간절점은 따로 가진 2차 둘은 중간절점의 짝이 없어 종료 코드 1 입니다.
>   같은 날 앞 판은 2차 붙은 면이 있으면 종료 코드 1, 그 앞 판은 코너만 나눠 중간절점이 두 파트에 묶인 채였습니다(회귀
>   `test_second_order_tshell_ops.py` D-2).
> - 27 · 64 절점 같은 그 밖의 2차 솔리드는 czm · mefem 에서 종료 코드 1. full 은 예전처럼 코너로 페리다이나믹 요소를 짓습니다(중간절점은
>   쓰이지 않은 채 남는다).
> - **두께 셸**(`*ELEMENT_TSHELL` · `_BETA` · `_COMPOSITE`)도 나눕니다 — 카드의 N1-N8 만 새 절점으로, 뒤 카드(BETA · 층)는 그대로. 이 전 판은
>   쓰기가 두께 셸을 고치지 않아 옛 절점에 묶인 채 남았고 새 절점은 아무 요소도 안 쓰는 채 묶음 · 접착 요소에만 들었습니다(종료 코드 0).
>   **full 은 두께 셸 파트를 건너뛰고 경고 한 줄**(2026-12-04 사용자 결정 「건너뛰고 경고」 — 그 파트만 · 종료 코드 0) — 페리다이나믹 솔리드로
>   바꾸지 않고 그 요소 · 절점 · 섹션을 그대로 둡니다(`[WARN] disconnect full: 두께 셸(*ELEMENT_TSHELL) N 개(PID … · 첫 EID …)는 건너뛰었다`).
>   같은 날 앞 판은 op 전체를 종료 코드 1 로 거절했고, 그 앞 판은 그 요소를 `*ELEMENT_SOLID` 로 옮기고 같은 SECID 의 `*SECTION_SOLID_PERI` 를
>   더해 SECID 가 둘인 덱을 냈습니다.
> - 4 절점 · 10 절점 **사면체끼리 붙은 면**도 찾습니다 — 이 전 판은 면 열쇠가 셋째 절점 차례에 따라 갈려(`{2,3,4,4}` · `{2,3,3,4}`)
>   「no inter-part faces found」 였습니다.
> - **full 은 `_ORTHO` · `_DOF` 를 지킵니다**(2026-12-04 · 8) — 절점 수 · 변환 옵션이 없는 변형(`_ORTHO` · `_DOF` · `_ORTHO_DOF`)은 제 카드에서
>   절점 줄만 새 절점으로 바꿉니다(czm · mefem 과 같은 쓰기 길 — 같은 요소다 · A · D · NS 원문 그대로). 이 전 판은 지우고 같은 EID 로 맨
>   `*ELEMENT_SOLID` 에 다시 넣어 A · D(재질 방향)를 글 없이 버렸습니다(종료 코드 0). 회귀 `test_disconnect_full_ortho.py`.
>   2차로 적힌 카드 — 덱의 10 · 20 절점 카드, 같은 실행의 convert · elform 이 올린 것 — 도 코너 여덟(사면체는 N4 겹침)의 같은 키워드로 나누고
>   덧카드를 지킵니다(2026-12-23). 이 전 판은 한 번에(hex20 → full)는 20 절점 카드 그대로 두어 나뉘지 않았고, 두 걸음은 맨 `*ELEMENT_SOLID` 로 써
>   A · D · NS 를 버렸습니다(둘 다 종료 코드 0). 중간절점은 맨 2차 솔리드의 full 처럼 쓰는 요소 없이 남습니다. 회귀 `test_ortho_chain.py`(D).
> - **full 의 `*SECTION_SOLID_PERI` 는 대상 파트만**(2026-12-06 · 사용자 결정 G2) — 대상 파트가 대상 밖 파트와 `*SECTION_SOLID` 를 나눠 쓰면
>   대상 파트만 새 SECID(§16 「나눠 쓰는 섹션은 사본으로」 와 같은 번호)로 옮겨 그 번호를 `*SECTION_SOLID_PERI` 로 짓고, 원 섹션은 대상 밖
>   파트 몫으로 그대로 둡니다. 이 전 판은 원 섹션을 PERI 로 바꿔 절점을 떼지 않은 대상 밖 파트도 페리다이나믹스 섹션 아래로 갔습니다(종료
>   코드 0). 회귀 `test_shared_section_copy.py` S-5.
> - **full 의 PERI 바꿔치기는 섹션 꼴마다 SECID 를 한 번만 남깁니다**(2026-12-06 · δ7a N3) — 원 섹션 블록에서 그 SECID 의 묶음(제목 · 카드)만
>   지우고(한 블록에 쌓인 다른 묶음은 바이트 그대로 · 묶음이 모두 지워진 블록은 키워드 줄도), `*SECTION_SOLID_TITLE` 이면
>   `*SECTION_SOLID_PERI_TITLE` 로 제목을 잇습니다(Vol_I 「An additional option TITLE may be appended to all the *SECTION keywords」). 제자리에서
>   바꿀 수 없는 섹션 — 인클루드 안의 섹션 · `*SECTION_SOLID_EFG` · `_SPG` · `_MISC` · 카드 수를 가르지 못한 묶음 — 이면 대상 파트를 새 SECID
>   (위와 같은 번호)로 옮겨 그 번호를 PERI 로 짓고 원 섹션은 쓰는 파트 없이 그대로 둡니다(글 「… 원 섹션은 그대로 남는다」). 이 전 판은 맨
>   `*SECTION_SOLID` 블록의 첫 데이터 줄만 보아 `_TITLE` · 둘째 묶음 · 옵션 섹션 · 인클루드 섹션이면 원 섹션이 남아 같은 SECID 가 둘이었고(되읽기
>   strict 종료 코드 1), 그 SECID 가 블록의 첫 묶음이면 블록의 나머지 묶음까지 지워 다른 파트의 섹션이 사라졌습니다(종료 코드 0). 회귀
>   `test_disconnect_full_peri_sections.py`(P · 11 항).
> - **full 은 같은 실행의 앞 op 이 지은 새 파트의 섹션도 PERI 로 바꿉니다**(2026-12-12 · 10차 재검토 R7) — offset · restack 의 층 · fillet 의
>   사면체 파트처럼 주 덱 `*PART` 에 없는 파트는 그 `*PART` · 섹션이 덱 줄이 아니라 앞 op 이 덧붙인 블록에 있습니다. 그 블록의 맨
>   `*SECTION_SOLID`(`_TITLE`) 묶음을 지우고 같은 SECID 의 `*SECTION_SOLID_PERI`(`_TITLE`)를 짓습니다 — 앞 산출 덱에 돌린 것(두 걸음)과
>   같습니다. full 을 두 번 이으면 둘째는 이미 PERI 인 섹션을 옵션 섹션처럼 보고 그 파트를 새 SECID 로 옮겨 PERI 를 짓습니다(글 「… 원 섹션은
>   그대로 남는다」 — 두 걸음과 같다). 이 전 판은 새 파트의 요소만 떼고 섹션은 `*SECTION_SOLID` ELFORM 1 그대로 두었고(종료 코드 0 — 이어짐
>   없는 ELFORM 1 요소 · fillet 의 10 절점 사면체 파트는 왕복 검증 종료 코드 1), full 을 두 번 이으면 같은 SECID 의 PERI 를 두 번
>   지었습니다(종료 코드 0 · 되읽기 strict 종료 코드 1). 솔버로 재지 못했습니다(라이선스 만료). 회귀 `test_chain_new_part_sections.py`(D · 12 항).
> - **assemble 에서 disconnect 뒤에 이어 도는 op**(2026-12-22 · 사용자 결정) — 나눈 요소의 연결을 읽어야 하는 op(squeeze · refine · load · contact 의 면
>   고르기 …)은 종료 코드 1 「<op>: 같은 실행의 앞 op(disconnect mefem)이 절점을 나눈 요소 … assemble 을 둘로 나눠 … 돌리십시오」 로 멈추고 파일을 쓰지
>   않습니다. 앞 산출을 다음 설정의 `base_model` 로 주면 그대로 이어집니다. 어느 op 이 멈추고 어느 op 이 이어 도는지는 §39 의 표를 보십시오.
> - **`_ORTHO` · `_DOF` 요소의 full 을 파트 여럿(`target_pids: [1, 2]`)으로 돌리면 둘째 파트부터는 앞 파트가 이미 나눈 연결로 셉니다**(2026-12-22) — 이 전
>   판은 앞 파트가 놓은 원 절점을 아직 쓰는 줄 알아 아무도 쓰지 않는 절점을 남겼습니다(두 파트 덱에서 16 개 · 종료 코드 0 · 두 걸음은 0 개).
> - **czm 은 셋 이상 파트가 나눠 쓰는 모서리 · 꼭짓점도 제 파트 절점으로 묶습니다**(2026-12-06 · δ7a N11) — 접착 요소의 아랫면 · 윗면 짝을 면의
>   원 절점 번호로 찾습니다(2차 길과 같다). 이 전 판의 1차 길은 이미 나눈 낮은 PID 쪽 번호로 찾아, 세 파트 이상이 만나는 모서리에서 윗면이
>   아랫면과 같은 절점을 받았습니다(높은 PID 쪽 파트는 그 모서리에서 안 묶임 · 종료 코드 0 — L 자 세 파트 접착 요소 2 가운데 1 · 여덟 파트
>   꼭짓점 12 가운데 9). 겹친 셸 쌍도 같습니다. 회귀 `test_czm_multipart_edges.py`(C · 8 항).
> - **czm · mefem 은 2차 셸을 나누지 않습니다**(2026-12-06 · δ8a M10) — 경계 절점을 나눠 고쳐 써야 하는 셸이 8 절점 사각 · 6 절점 삼각(카드의 N5-N8
>   에 절점)이면 `disconnect: mode czm — 2차 셸(EID … · PID … · 카드의 N5-N8 에 절점)은 나누지 못한다 — … 그 파트를 빼고 돌리거나 먼저 1차로
>   내린다` 로 종료 코드 1 입니다(산출 없음 · 솔리드의 「27 · 64 절점은 종료 코드 1」 과 같은 규칙 — 셸의 중간절점을 나눠 묶는 길은 정하지 않았다).
>   이 전 판은 코너만 고쳐 쓰고 N5-N8 을 버려 ELFORM 23 · 24 섹션 아래 4 절점 카드와 옛 중간절점 고아를 냈습니다(종료 코드 0). 같은 assemble 의
>   앞 op(quad8 · tria6 · elform 올림)이 올린 셸도 나눠야 하면 같은 글로 종료 코드 1 이고, 나누지 않는 셸(경계 밖)은 그대로입니다 — 두 걸음과
>   같습니다. 회귀 `test_disconnect_second_order_shell.py`(D · 6 항).
> - **full 은 원 절점을 버리지 않습니다**(2026-12-06 · 사용자 결정 F2-3) — 대상 요소만 쓰는 원 절점은 그것을 쓰는 대상 요소 가운데 **EID 가 가장
>   작은 요소**가 원 번호 그대로 쓰고, 나머지 대상 요소만 새 절점(같은 자리 사본)을 받습니다. 대상 밖 요소(대상 밖 솔리드 · 셸 · 건너뛴 두께
>   셸)도 쓰는 절점은 대상 밖 요소에 남고 대상 요소는 모두 새 절점을 받습니다(이 전 판과 같다). 이 전 판은 대상 요소마다 모든 절점을 새로 지어
>   대상 요소만 쓰던 원 절점이 아무도 쓰지 않는 고아로 남았습니다(저장소 예제 `disconnect_full` — 고아 12 · 종료 코드 0 · 예제 산출은 설정으로
>   다시 지었다 — 새 절점 16 → 4 · 고아 0). **한계** — 절점을 가리키는 다른 카드(`*BOUNDARY_SPC_NODE` · `*SET_NODE` · `*LOAD_NODE` · 보 · 이산
>   요소 · `*CONSTRAINED_*` …)는 원 번호를 그대로 쓴 그 요소 하나에만 걸립니다(사본을 받은 요소에는 걸리지 않는다 — 이 전 판은 어느 요소에도
>   걸리지 않았다). 그 카드가 모든 조각에 걸려야 하면 disconnect full 뒤에 손으로 더하십시오. 오면체(N1 N2 N3 N3 N4 N5 N6 N6)의 N7 · N8 이
>   초기화되지 않은 값(앞 요소의 새 절점)을 물던 결함도 같이 고쳤습니다(종료 코드 0 이던 깨진 카드). 회귀 `test_disconnect_full_keep_nodes.py`(K · 7 항).
> - 회귀 `test_second_order_tshell_ops.py`(D · U 61 항). 솔버로 재지 못했습니다(라이선스 만료).

> **못 읽은 닫힘(2026-12-19 · 12차 RD C1 (가))**: 대상 요소의 절점을 지금 자리로 못 찾으면(못 찾은 인클루드 · `*INCLUDE_TRANSFORM` · 폭이 다른
> 파일 안) 새 절점 op 일곱과 같은 관문으로 종료 코드 1 · 출력 없음입니다 — `` disconnect: 대상 요소가 정의되지 않은 절점 N 개를 가리킨다(첫째 …) — <까닭> —
> 새 절점의 자리를 짐작하지 않는다 ``(§39 B2). 예전엔 그 절점을 원점으로 읽어 (0, 0, 0) 새 절점을 종료 코드 0 으로 냈습니다.

### 사본은 원 절점의 세트 · 초기 속도 · SPC 를 받는다 (2026-12-19 · 사용자 결정 A1)

full · czm · mefem 이 지은 절점 사본은 원 절점 하나를 부모로(가중 1) K23 규칙(§39 「새 절점의 부모 절점 규칙」)을 따릅니다 — 원 절점이 든 목록 절점
세트에 들고, `*INITIAL_VELOCITY_NODE` 는 원 절점 값 그대로 · `*BOUNDARY_SPC_NODE` 는 원 절점의 자유도로 줄을 받습니다(`*LOAD_NODE_SET` 이 쓰는 세트 ·
그 밖의 절점 줄 카드 · GENERATE 는 그대로 두고 경고). 그 세트를 접촉 절점 세트로 쓰면 다른 파트의 사본도 그 접촉에 듭니다. 이 전 판은 사본이 세트 ·
절점 줄에 없어 고정 면의 사본이 풀리고 낙하 속도가 없었습니다(종료 코드 0). 회귀 `test_new_node_refs.py` K-10.

### 사이 면 찾기 — 쐐기와 사면체 (2026-12-19 · 사용자 결정 F1 (나))

czm · mefem 이 두 파트가 맞닿은 면을 찾는 열쇠는 정본 `topo::faceKey` 입니다(§46.7). 쐐기와 사면체가 나눈 삼각 면을 쐐기의 번호 차례와 상관없이 찾습니다 —
이 전 판은 쐐기의 겹친 꼭짓점이 가장 큰 번호가 아니면(`2 3 1 1 7 8 6 6`) 「no inter-part faces found」 종료 코드 1 이었습니다. 쐐기의 접힌 면(꼭짓점
둘 — 선)은 사이 면으로 보지 않습니다 — 두 파트의 쐐기가 접힌 모서리 하나만 나누면 이제 「no inter-part faces found」입니다(이 전 판은 넓이 0 의 접착
요소를 지었습니다 · 종료 코드 0). 회귀 `test_surface_face_key.py` F-9 · F-10.

### 삼각 사이 면의 접착 요소 꼴 (2026-12-20 · 사용자 결정 Q4)

czm 이 삼각 사이 면에 짓는 접착 요소는 겹친 꼭짓점을 표준 자리 N3 = N4 · N7 = N8 에 둡니다(Vol_I 「N1, N2, N3, N3, N4, N5, N6, N6」). 낮은 PID 쪽이
쐐기면 쐐기 면의 겹친 자리가 면마다 달라, 이 전 판은 `[2,1,1,3]` · `[1,1,3,2]` · `[1,3,2,1]` 꼴(쐐기끼리 · 겹친 꼭짓점이 가장 큰 번호인 덱에서도
`[1,3,3,2]` · `[3,3,2,1]`)로 냈습니다 — 이제 아랫면을 감김 그대로 돌려 겹친 꼭짓점을 셋째 · 넷째 자리에 놓고 윗면 짝도 같은 자리로 갑니다(쐐기 번호
24 꼴 × 사면체 · 쐐기 이웃 · 낮은 PID 둘 — 접착 요소 96 이 모두 표준 꼴). 사면체 쪽은 예전에도 이 꼴이었습니다. 회귀 `test_surface_face_key.py` F-12.

### 절점 칸이 0 인 요소 (2026-12-20 · 사용자 결정)

나눌 요소 가운데 하나라도 절점 칸이 0 이면 `disconnect: 요소 E 의 절점 칸이 0 이다(Nk) — 덱의 요소 카드 꼴을 확인한다(info --strict) — 출력 파일을 쓰지
않았습니다` 로 종료 코드 1 입니다(셸은 N4 = 0 삼각 셸을 뺀다 · 덱에 없는 양수 번호는 앞의 「정의되지 않은 절점」 관문 그대로). 이 전 판은 망가진 덱
(`*ELEMENT_SOLID_H20` 을 한 줄 꼴로 적어 `info --strict` 가 종료 코드 1 인 덱)에서 full 이 절점 0 의 사본을 지어 종료 코드 0 이었습니다. 회귀
`test_surface_face_key.py` F-13.

---

## 20. iga — 등기하해석 NURBS 박스 생성

### 용도
FE solid 파트를 **3D NURBS B-Spline 박스(trivariate)**로 래핑하여
LS-DYNA IGA(Isogeometric Analysis) 해석 가능하게 변환합니다.

### 사용법

```bash
KooRemapper.exe iga <config.yaml>
```

### YAML 형식

```yaml
model: base.k
output: iga_result
targets:
  # 대상 지정: target_pid 하나 | target_pids: [2, 3] (같은 설정, PID 마다 따로 감쌈)
  #           | target_name: "Lower*" (파트 제목 와일드카드 * ?, 0개 매칭이면 오류) + exclude_name
  - target_pid: 1
    element_size: 4.0       # NURBS 복셀 크기 (rr=rs=rt 공통)
    element_size_r: 2.0     # r방향 개별 지정 (0=element_size 사용)
    element_size_s: 2.0
    element_size_t: 4.0
    offset: -1.0            # bbox 확장량 (-1=auto)
    bbox_scale: 1.5         # 균일 배율
    bbox_scale_r: 2.0       # 축별 배율
    bbox_scale_s: 1.3
    bbox_scale_t: 1.0
    ir: 0                   # 0=reduced Gauss, 1=full Gauss
    styp: 4                 # LCP stabilization type
    tollg: 1.0e-3           # LCP threshold
    pr: 1                   # 정제한 뒤의 차수 (r/s/t) — 2 보다 작으면 2
    ps: 1
    pt: 1
    nisr: 1                 # 보간 요소 수 (r/s/t) — 접촉 · 후처리용. 적분점 수가 아니다
    niss: 1
    nist: 1
# scan_element_size: [1.0, 1.5]   # 선택 — 격자 후보. 크기 × 여백의 짝마다 덱 한 벌
# scan_offset: [0.95, 1.1]
```

### offset 우선순위 (높→낮)

1. `bbox_scale_r/s/t` — 축별 배율
2. `bbox_scale` — 균일 배율
3. `offset ≥ 0` — 고정값
4. 기본값 — element_size per axis

### 생성 파일

- 메인 출력: `<output>.k` (원본 FE 유지 + `*INCLUDE`)
- IGA 파일: `<output>_iga_p{pid}.k` (파트별 별도)
- 격자 후보를 적었으면: `<output>_cNN.k` · `<output>_cNN_iga_p{pid}.k` · `<output>_candidates.csv`

> **MID 격리 규칙**: IGA 파트와 일반 FE 파트는 반드시 다른 MID를 사용해야 합니다.

### 감싸기 전의 점검 (2026-12-28)

자르는 면은 원 메시의 겉면 그대로입니다. 감싸기 전에 파트마다 다음을 말합니다.

- **부피** — 요소 부피의 합, 겉면이 감싼 부피, 그 차이. 0.01 % 넘게 다르면 요소가 겹치거나 접힌 것이라 `[WARN]` 입니다.
- **덩어리** — 면으로 이어진 한 덩어리가 아니면 덩어리마다 부피 · 요소 수 · 가운데 자리와 붙은 꼴(떨어짐 · 변으로만 · 절점으로만)을 `[WARN]` 으로 적습니다. 떨어진 덩어리는
  IGA 격자 하나가 이어 붙여 하중이 건너갑니다. 두 덩어리로 떨어진 부품에서 충격량이 44 % 틀린 일이 있습니다. 맞닿았지만 절점을 따로 쓰는 메시도 떨어진 것으로 셉니다.
- **변** — 겉면의 면이 둘이 아닌 변의 수와 앞의 세 자리.
- **카드** — 원 파트를 번호로 적은 접촉 · 초기 속도 · 하중 · 파트 세트에는 새 IGA 파트가 들지 않습니다. 그 카드의 이름을 `[WARN]` 으로 적습니다.

감싼 뒤의 op 이 그 파트를 옮기거나 없애면 종료 코드 1 입니다. `iga` 를 맨 뒤에 적으십시오(이 전 판은 상자가 옛 자리에 남은 덱을 종료 코드 0 으로 냈습니다).

### 격자 후보 — `scan_element_size` · `scan_offset` (2026-12-28)

LS-DYNA 는 같은 형상이라도 격자의 자리에 따라 시작하지 못하는 일이 있습니다. 크기와 여백의 목록을 적으면 짝마다 입력 덱을 한 벌씩 냅니다.

```yaml
base_model: part.k
output: scan
operations:
  - type: iga
    scan_element_size: [1.0, 1.5]
    scan_offset: [0.95, 1.0, 1.1]
    targets:
      - target_pid: 1
```

후보 덱(`scan_c01.k` ~ `scan_c06.k`)은 `scan.k` 와 제 IGA 파일을 끌어오는 몇 줄짜리 파일입니다. 표 `scan_candidates.csv` 에는 덱 이름 · 크기 · 여백 · 격자 칸 수가 있습니다. 덱마다
LS-DYNA 를 짧게(초 단위 덱이면 명령줄에 `endtime=3e-6`) 돌려 살아나는 짝을 고르고, 그 값을 `element_size` · `offset` 에 적어 다시 돌립니다. 후보를 낼 때의 `scan.k` 에는 IGA 파트가 없습니다.
목록은 대상의 `element_size` · `offset` 을 대신합니다. `element_size_r/s/t` 나 `bbox_scale` 과 함께 적거나 짝이 99 벌을 넘으면 종료 코드 1 입니다.

> **차수(2026-12-28 고침)** — 상자(`*IGA_3D_NURBS_XYZ`)는 늘 절점 2 × 2 × 2 · 1 차로 쓰고, `pr` · `ps` · `pt` 는 `*IGA_REFINE_SOLID` 의 목표 차수에 적습니다. 크기로 나누는 정제는
> 이 꼴에만 됩니다(Vol_I `*IGA_REFINE_SOLID` Remark 1). 이 전 판은 2 이상을 적으면 상자의 절점을 늘려 LS-DYNA 가 시작하지 못했습니다. 목표 차수는 2 가 가장 낮아 1 과 2 의 산출이 같습니다.
> `styp` 0 ~ 3 은 계산 중에 에너지가 수십 ~ 수백 배로 커진 일이 있어 `[WARN]` 으로 말합니다.
> 상자의 자리는 유효 12 자리, 카드의 칸은 10 자로 씁니다(이 전 판은 6 자리 · 9 자). 섹션 번호는 덱에 없는 새 번호입니다(이 전 판은 파트 번호를 그대로 써 있는 섹션과 겹칠 수 있었습니다). 회귀 `test_iga_request_1228.py`.

> **IGA 재질 = 원 파트의 구조 재질을 새 MID 로 베낀 것(2026-11-08).** 원 파트 MID 의 **구조 재질** 정의(공용 재질 훑기 — §3.1(h))를
> 키워드 · 그 묶음 줄 그대로 베끼고 MID 칸만 새 번호로 바꿉니다(칸 폭 그대로). 같은 번호 TMID 의 열 재질(`*MAT_T01` 등)과 `*MAT_ADD_*` 는
> 고르지 않고, `_TITLE` 재질은 제목 줄을 건너 찾고, 주 덱에 없으면 인클루드 파일에서 찾습니다. 예전엔 첫 칸이 그 MID 인 **첫** `*MAT` 블록을
> 베껴 열 카드 · 덧붙임 카드가 앞이면 그것을 IGA 재질로 냈고, `_TITLE` 재질은 못 찾아 0 물성의 빈 재질(「Source material not found」)을
> 냈고, 자리가 늘어난 MID(9 → 10)는 칸을 한 글자 밀어 RO 칸을 깨뜨렸습니다. 회귀 `test_material_id_family.py` C.
> 재질을 끝내 못 찾으면 종료 코드 1 이고 산출이 없습니다(2026-12-28 — 이 전 판은 물성이 모두 0 인 `*MAT_ELASTIC` 을 쓰고 종료 코드 0 이었습니다). 비워 둔 재질 카드(`*MAT_024` 의 2 ~ 4 번)도
> 그대로 옮깁니다. 원 파트의 `EOSID` · `TMID` 는 새 `*PART` 에도 적습니다. `*MAT_ADD_*` 는 옮기지 않고 `[WARN]` 으로 말합니다. `HGID` 는 옮기지 않습니다(IGA 는 `*IGA_DEV_STABILIZATION` 을 씁니다).

> **절점을 못 찾는 파트(2026-12-23 고침)** — 상자는 대상 파트의 절점 자리로 잡습니다. 그 절점을 주 덱과 따라간 인클루드 어디에서도 못 찾으면(정의되지 않은
> 번호 · 못 읽은 인클루드 안) 종료 코드 1 이고 산출이 없습니다. 까닭 글은 첫 절점 번호와 못 읽은 인클루드 이름을 댑니다. 이 전 판은 그 절점을 건너뛰어
> 상자가 1.8e+308, 매개변수가 -nan 인 덱을 종료 코드 0 으로 냈습니다. 회귀 `test_iga_target_pids.py`.

> **제목으로 고르기(2026-12-26 고침)** — `target_name` 은 옵션이 붙은 카드(`*PART_CONTACT` · `*PART_INERTIA` …)의 제목도 봅니다. 주 덱에 맞는 제목이 없으면 인클루드의 파트를 봅니다.
> 이 전 판은 주 덱의 맨 `*PART` 만 보아 그런 파트의 이름을 적으면 「matched 0 parts」 로 멈췄고(종료 코드 1), `"*"` 는 말없이 뺐습니다. `"*"` 로 적은 설정은 감싸는 파트가 늘 수
> 있습니다 — 빼려면 `exclude_name` 을 적습니다. 층마다 재질을 적는 파트(`*PART_COMPOSITE`)는 베낄 재질 하나가 없어 감쌀 수 없습니다. 제목으로 맞으면 빼고 `[WARN]`, 번호로 적으면 종료 코드 1 입니다.
> 이름으로 고른 파트의 요소가 인클루드에 있으면 번호로 고를 때와 같은 까닭으로 종료 코드 1 입니다. 회귀 `test_part_card_places.py` I.
> 같은 꼴에 주 덱의 파트와 인클루드의 파트가 함께 맞으면 주 덱의 것만 감싸고, 감싸지 않은 인클루드 파트의 번호를 `[WARN]` 으로 말합니다(이 전 판은 말이 없었습니다). 함께 고르려면
> `flatten_includes: true` 를 적습니다. 회귀 `test_unused_settings.py` I.

---

## 21. warpage — 워피지 보정

### 용도
측정 데이터(.dat 파일)로부터 면외 변형(warpage)을 메시에 적용합니다.
곡률 기반 응력 계산 또는 직접 변위 모드를 지원합니다.

### 사용법

```bash
KooRemapper.exe warpage <config.yaml>
```

### YAML 형식

```yaml
base_model: flat.k
output: warped
material:
  E: 210000
  nu: 0.3
operations:
  - type: warpage
    target_pid: 1
    dat_file: warpage.dat      # 처짐값 격자 (YAML 폴더 기준 상대 경로)
    plane: xy                  # xy | yz | zx
    deflection_axis: +z        # +z | -z | +x | -x | +y | -y
    unit: um                   # um(기본) | mm | m — 격자 값 단위
    mode: prestress            # prestress(기본, 초기응력) | deform(노드 이동)
    morph_factor: 1.0          # 처짐 배율 (> 0)
    finite_strain: true        # true: von Kármán 대변형(기본) | false: Kirchhoff
    outside_behavior: zero     # zero(기본) | clamp | extrapolate — 격자 범위 밖 노드
    mask_value: 9999           # 결측으로 보고 주변에서 보간할 값
    noise_threshold: 1.0e-10   # 노이즈 임계값
    # data_bbox:               # 격자가 덮는 평면 좌표 범위 (생략 시 파트 bbox)
    #   x_min: 0.0
    #   x_max: 100.0
    #   y_min: 0.0
    #   y_max: 100.0
```

> **v1.8.0 정정**: config 는 최상위 `base_model`/`output` + `operations[].type: warpage` 구조입니다. 이전 help 와 이 문서가 적었던 `source`·`dat_top`·`dat_bottom`·op 바로 아래 `x_min~y_max` 는 warpage 파서가 읽지 않는 키였습니다(오류 없이 무시). 격자 범위는 `data_bbox:` 아래에 두고, `mode` 는 `prestress | deform` 입니다(`curvature | raw` 아님). YAML 이 현재 폴더에 있을 때 `dat_file` 을 루트(`/파일`)에서 찾던 문제는 고쳐졌습니다.

### 파라미터


**표 21-1. warpage 파라미터 — 격자 파일·평면·단위·모드·범위 처리와 기본값.**

| 파라미터 | 설명 | 기본값 |
|----------|------|--------|
| `target_pid` / `target_pids` | 대상 파트 하나 / ★여러 파트를 **한 판**으로(적층 — 한 중면 · 한 `data_bbox` · 2026-12-04). 값 규칙은 [§13](#13-bend--굽힘-변형--초기-응력) 과 같다 — 함께 주면 종료 코드 1 | — |
| `dat_file` | 처짐값 격자 파일 (필수) | — |
| `plane` | 투영 평면 (xy/yz/zx) | `xy` |
| `deflection_axis` | 처짐 방향 축 (±x/±y/±z) | `z` |
| `unit` | 격자 값 단위 (um/mm/m) | `um` |
| `mode` | prestress(초기응력만 — 두께 방향 선형 · 아래 「동작」) / deform(노드 이동) | `prestress` |
| `morph_factor` | 처짐 배율 (> 0, 10 초과 시 경고) | `1.0` |
| `mask_value` | 결측 값 (주변 보간) | `9999` |
| `noise_threshold` | 노이즈 임계값 | `1e-10` |
| `finite_strain` | von Kármán 대변형(true) / Kirchhoff 소변형(false) | `true` |
| `outside_behavior` | 격자 범위 밖 노드 처리 (zero/clamp/extrapolate) | `zero` |
| `data_bbox` | 격자가 덮는 평면 범위 (`x_min`·`x_max`·`y_min`·`y_max`) | 파트 bbox |
| `debug` / `debug_prefix` | 격자·곡률 VTK 등 디버그 출력 — `<debug_prefix>_raw.dat` · `_curvature.dat` · `_warpage.vtk`. 접두사는 YAML 폴더 기준(2026-11-07 전엔 작업 폴더)이고 **그 폴더가 없으면 만듭니다**. 폴더를 못 만들거나 파일 하나라도 못 쓰면 덱을 쓰기 전에 종료 코드 1 입니다(2026-11-08 전엔 없는 폴더면 아무것도 쓰지 않고 「Exported」 를 찍었습니다). 진단 셋을 쓰기 **전에** 덱 산출도 입력과 견줍니다 — 2026-11-08 전엔 `output == model` 이면 진단 셋 · 그 폴더를 써 둔 뒤 멈췄습니다. 진단 셋은 처리(deform · prestress) **뒤**에 씁니다 — prestress 가 응력을 냈으면 이 실행이 쓸 `.dynain` 도 그 앞에 견줍니다(2026-11-08) | `false` / `debug/warp` |

### dat 파일 형식

공백(탭) 구분 처짐값 행렬입니다. `data_bbox`(생략 시 파트 bbox)에 펼치며 **열 0 = 평면 1축 최소, 행 0 = 2축 최소**입니다(bend 의 dat 는 행 0 = x2 최대로 반대). 값 단위는 `unit` 입니다.

```
0  0   0   0  0
0 50 100  50  0      # 가운데가 최대 100 um
0  0   0   0  0
```

파일 맨 앞의 UTF-8 BOM 은 떼고 읽습니다(2026-11-21 고침). 고치기 전 판은 BOM 이 붙으면 첫 줄이 숫자로 읽히지 않아 **격자의 첫 행이 조용히
빠졌습니다** — 네 줄 격자는 종료 코드 0 에 산출만 달랐고(화면의 곡률 범위 `[0, 3236.36]` → `[0, 2707.03]`), 세 줄 격자는 `Grid too small
(min 3×3): 2×5` 로 종료 코드 1 이었습니다.

### 동작
1. .dat 격자 로드 (`mask_value` 결측은 주변 보간)
2. 바이리니어 보간으로 각 노드 위치의 처짐 계산
3. prestress 모드: 유한 차분 곡률 → Kirchhoff/von Kármán 굽힘 변형률 → 초기응력 (노드 그대로)
4. deform 모드: 노드를 처짐만큼 이동

> **prestress 의 두께 방향 — Kirchhoff 판 이론(2026-12-03 · B17 사용자 결정 · 산출 응력이 이 전 판과 다르다).** 굽힘 변형률의 z 를 **그
> 자리 판 두께의 중면**에서 잽니다 — 중면 0 · 위 + · 아래 − · 두께 방향 선형.
>
> - **z 의 방향**: `deflection_axis` 의 **전역 축**(x · y · z)의 + 쪽이 + 입니다. `-z` 를 줘도 z 는 +z 쪽이 + 이고 부호는 처짐 부호(s)가
>   맡습니다 — 그래서 `-z` 설정은 `+z` 설정의 거울입니다(`-z` 의 위층 값 == `+z` 의 아래층 값).
> - **식**(κ = −∂²w/∂x² 를 물리 길이로 · s = `deflection_axis` 부호 · E' = E/(1−ν²)):
>   Kirchhoff(`finite_strain: false`) ε = z·κ·s, von Kármán(`finite_strain: true` — 기본) ε = ½(∂w/∂x)² + z·κ·s.
>   σxx = −E'(εxx + ν·εyy) · σyy = −E'(εyy + ν·εxx) · σxy = −E/(1+ν)·εxy(앞의 − 는 역응력). 막 항 ½(∂w/∂x)² 은 두께 방향으로 같고 굽힘 항만 z 에
>   선형입니다. Kirchhoff 는 위(+) 면의 값이 옛 식(요소마다 z = 그 요소의 전역 z 폭/2)과 같습니다 — 두 층 판(요소 두께 = 판 두께의 반)이면
>   위층 값이 옛 값 그대로이고 아래층은 그 반대입니다.
> - **★von Kármán(기본)의 굽힘 부호가 이 판에서 바뀌었습니다**(2026-12-03 사용자 결정 「Kirchhoff 부호로 맞춘다」 · **산출 응력이 이 전 판과
>   다릅니다**). 굽힘 항이 Kirchhoff 와 같은 +z·κ·s 입니다 — 풀었을 때 잰 휨을 되살리는 쪽이 Kirchhoff 부호입니다. 이 전 판은 −z·κ·s 로
>   Kirchhoff 와 거꾸로였습니다(그래서 그 판은 위층이 옛 식, 이 판은 아래층이 옛 식과 같습니다). 막 항 ½(∂w/∂x)² 은 그대로입니다.
> - **솔리드 — 면으로 이은 기둥**(2026-12-04 사용자 결정 「면으로 이어진 기둥 + 튀는 기둥 경고」 · 산출 응력이 이 전 판과 다를 수 있습니다):
>   요소마다 `deflection` 축과 가장 나란한 맞은편 면 짝(육면체는 셋 중 · 쐐기는 삼각형 짝)을 아래 · 위 면으로 고르고, 위 면을 아래 면으로
>   나눠 가진 요소를 위로 이어 **기둥**을 만듭니다. 절점을 나눠 갖지 않은 적층(층마다 따로 짓고 겹친 좌표의 다른 절점)은 좌표가 겹치는 면으로
>   잇습니다. 기둥의 중면은 맨 아래 요소의 아래 면과 맨 위 요소의 위 면의 가운데입니다 — 면마다 절점(코너)에서 정확하고 그 사이는 쌍선형
>   (삼각형은 1차)입니다. **점 하나의 z = 그 점의 `deflection` 축 값 − 그 점 면내 자리의 중면 높이** — 요소 중심이든 적분점이든 같습니다(기울거나
>   휜 판에서도 그 자리 중면에서 잽니다 · 휜 메시면 메시의 중면(현)이라 같은 (ξ, η) 의 위아래 적분점이 대칭 — 순수 굽힘).
>   이웃 기둥은 서로 끌지 않습니다. 이 전 판은 절점을 면내 칸(요소 크기의 중앙값)에 모아 칸들의 최소 · 최대를 써서, 리브 · 계단 옆 판 요소가
>   이웃 칸을 나눠 중면이 끌려가 **위층 부호가 뒤집혔고**(리브 탐침 위층 −147 · 계단 −73.6/+14.7), 기울거나 휜 한 층 ELFORM 2 의 적분점이
>   기둥 하나의 중면 값으로 재져 틀렸습니다(2° 기운 판 400 점).
> - **★튀는 기둥 — 리브 · 보스 · 계단**: 기둥 두께(그 기둥 가운데 자리)가 판의 전형 두께 T(기둥 두께의 위 중앙값 — 기둥이 짝수 개면 가운데
>   둘 가운데 큰 쪽)의 **1.5 배를 넘거나 0.67 배에
>   못 미치면** 세어 `[WARN] warpage PID <n>: 두께가 판의 전형 두께(기둥 두께 중앙값 T)와 크게 다른 기둥 <k> 개(1.5 배 넘음 a · 0.67 배 밑 b —
>   리브 · 보스 · 계단) — …` 한 줄을 냅니다. 1.5 배는 판 두께의 흔한 고르지 않음(도금 · 몰드 차)보다 크고 리브 · 보스(보통 두 배 이상)보다
>   작은 값이고, 0.67 은 그 역수(≈ 1/1.5)라 위 · 아래가 같은 비입니다. 그런 기둥의 중면은 **판 몫**으로 잡습니다 — 이웃(튀지 않았거나 이미
>   잡은) 기둥의 중면 ±T/2 안에 중심이 드는 요소들(맨 아래 ~ 맨 위)의 아래 · 위 면. 잡은 기둥에서 퍼져 나가므로 넓은 보스 · 계단 안쪽도 판
>   중면을 잇습니다. 리브 위 요소는 판 중면에서 잰 z 의 응력을 받습니다(판 두 층 ∓29.43 · 리브 z = 2 · 4 · 6 — 리브 탐침). 판 몫을 못 찾으면
>   그 기둥 전체의 가운데입니다(같은 경고 줄에 셉니다).
> - **기둥을 못 이루는 솔리드**(사면체 · 옆으로 누운 쐐기 · 위 · 아래 면이 `deflection` 축과 60° 넘게 기운 요소): 그 요소 중심을 지나는
>   `deflection` 축 줄이 그런 요소들의 바깥 면과 만나는 가장 낮은 · 높은 자리의 가운데를 중면으로 씁니다.
> - **★target_pids — 여러 파트를 한 판으로**(2026-12-04 사용자 결정 「여러 파트를 한 판으로」): `target_pids: [1, 2, 3]` 이면 그 파트들의 요소를
>   한 판으로 보아 기둥을 잇고 **중면 하나**로 잽니다(`data_bbox` 를 생략하면 세 파트를 합친 범위). 세 층 적층(층마다 두 요소 · 두께 3)의 층
>   σxx 평균이 −100.3/−60.18/−20.06/+20.06/+60.18/+100.3 입니다. **파트마다 따로**(파트마다 제 중면)이려면 warpage 처리를 파트마다 따로
>   적습니다 — 그때 층마다 ∓20.06 입니다. 단독 `warpage` 도 `target_pids` 를 읽습니다(이 전 판은 모르는 키였고, `assemble` 은 PID 마다 따로
>   돌렸습니다).
> - **두께 방향 한 층뿐인 솔리드**(그 기둥의 판 몫이 요소 하나)는 요소 중심이 중면이라 적분점 하나(NINT 1)로는 굽힘 응력이 0 입니다 — 한 요소
>   안의 선형 분포를 실을 수 없습니다. 그런 요소 수를 `[WARN] warpage PID <n>: 두께 방향 한 층뿐인 솔리드 요소 <k> 개 — …(ELFORM <e> — …)` 한
>   줄로 알립니다 — **카드를 쓴 요소만** 셉니다(`outside_behavior: zero` 로 `data_bbox` 밖이라 카드가 없는 요소는 빼고 · 2026-12-04 — 이 전 판은
>   bbox 밖까지 셌습니다). 두께 방향을 2 층 이상으로 나누거나 ELFORM 2 · −1 · −2 · 셸로 주십시오(옛 판은 그 요소에 위 면 값을 고르게 실어 모멘트 없는
>   막 응력이 됐습니다).
> - **★한 층 솔리드 · ELFORM 2 · −1 · −2(완전 적분 8 점) — 적분점마다 씁니다**(2026-12-03 사용자 결정 「적분점마다 쓴다」 · −1 · −2 는
>   2026-12-04 「D17 에 넣는다」 — 찌그러진 요소용 완전 적분 S/R 정식(Vol_I *SECTION_SOLID)이라 점이 같다. 이 전 판은 리더가 음수 ELFORM 을
>   읽지 못해 그 파트를 ELFORM 1 로 보아 NINT 1 · 0 · 한 층 경고였습니다). 대상 파트의
>   `*SECTION_SOLID` ELFORM 이 2 · −1 · −2 면 한 층 요소의 `*INITIAL_STRESS_SOLID` 를 **NINT 8** 로 쓰고 Card 2 를 점마다 한 장씩 씁니다. 점 차례는
>   Vol_I `*INITIAL_STRESS_SOLID` 「Ordering of Integration Points」 그대로 — 자연 좌표 (ξ, η, ζ) 가 (−a,−a,−a) · (a,−a,−a) · (a,a,−a) ·
>   (−a,a,−a) · (−a,−a,a) · (a,−a,a) · (a,a,a) · (−a,a,a)(a = 1/√3 · 절점 1-8 의 자연 좌표도 같은 부호 차례)입니다. 점마다 등매개 형상함수로
>   제 위치를 잡아 그 z 를 **그 점 면내 자리의 중면**에서 재므로(2026-12-04 — 이 전 판은 기둥 하나의 중면 값 하나로 재 기울거나 휜 판에서
>   틀렸습니다) 요소의 ζ 가 두께 방향이 아닌 절점 차례여도 맞습니다 — 평평하거나 기운 판이면 z = ±(t/2)/√3 이고 두 넷이 중면 대칭입니다. 곡률 · 기울기는 요소 중심 값 그대로입니다. `[INFO] warpage PID <n>: 두께 방향 한 층뿐인 ELFORM 2 · −1 · −2 솔리드 요소
>   <k> 개는 적분점 8 개마다 썼다(…)` 한 줄을 냅니다. 같은 요소에 다른 처리가 적분점 하나(NINT 1)로 응력을 더하면 덱 쓰기의 합치기가 그 값을
>   여덟 점에 고르게 더합니다. ELFORM 1(한 점)은 위 경고 그대로이고, **ELFORM 3 은 적분점이 14 개**(Theory Manual §4.9 · Vol_I 「NINT may
>   be 1, 8, or 14」)라 8 점으로 쓰지 않고 경고(「ELFORM 3 은 적분점이 14 개라 8 점으로 쓰지 않는다」)에 남깁니다. 두께 방향 두 층 이상인
>   솔리드는 ELFORM 과 무관하게 지금처럼 요소 중심 한 점(NINT 1)입니다. LS-DYNA 로 재지 않았습니다(라이선스 만료).
> - **★두께 셸(`*ELEMENT_TSHELL`)은 쓰지 않습니다**(2026-12-04 · squeeze D16 과 같은 규칙): prestress 대상이 두께 셸뿐이면 종료 코드 1 ·
>   아무것도 쓰지 않습니다(「warpage prestress 는 솔리드 · 셸만 — … 두께 셸 번호에 *INITIAL_STRESS_SOLID 를 쓰지 않는다」). 솔리드 · 셸과
>   섞였으면 솔리드 · 셸에만 쓰고 `[WARN] … 두께 셸 <m> 개는 뛰었다` 한 줄. 이 전 판은 두께 셸 번호에 `*INITIAL_STRESS_SOLID` 를 썼습니다.
> - **★재질 E 가 없으면 종료 코드 1**(2026-12-04): `material:` 아래 `E` 가 없으면 「warpage prestress: 재질 E 가 없다」 로 아무 파일도 쓰지
>   않습니다. 이 전 판은 `[ERROR]` 한 줄을 찍고 종료 코드 0 으로 응력 없는 덱을 냈습니다.
> - **★plane 과 응력 칸**(2026-12-04): 면내 응력은 판 평면의 두 축의 **전역** 칸에 씁니다 — `plane: xy` σxx · σyy · σxy, `yz` σyy · σzz · σyz,
>   `zx` σzz · σxx · σzx(판에 수직인 칸은 0 — 평면 응력). 이 전 판은 어느 평면이든 xx · yy · xy 칸에 써서 yz · zx 판의 응력이 엉뚱한 성분으로
>   갔습니다.
> - **★von Kármán 막 전단**(2026-12-04): 막 전단은 텐서 변형률 ε₁₂ = ½·(∂w/∂u)(∂w/∂v) 이고 σ₁₂ = 2G·ε₁₂ = E/(1+ν)·ε₁₂ 입니다. 이 전 판은 공학
>   전단 γ = (∂w/∂u)(∂w/∂v) 를 텐서 자리에 넣어 막 전단 응력이 **두 배**였습니다. 굽힘 전단 z·κ₁₂(κ₁₂ = ∂²w/∂u∂v — 텐서 비틀림)는 그대로입니다.
> - **셸**(QUAD4 — 이 전 판은 셸 번호를 `*INITIAL_STRESS_SOLID` 로 적었습니다): `*INITIAL_STRESS_SHELL` 의 적분점 둘(NTHICK 2)에 z = ±t/2 값을
>   씁니다(t = 아래 「셸 두께」). LS-DYNA 의 T = +1 은 셸 법선(절점 차례 오른손) 쪽이라, 법선이 전역 + 쪽이면
>   T = +1 ← z = +t/2, 아니면 T = +1 ← z = −t/2 로 짝짓습니다. 값은 z 에 선형이라 두 점이 그 선의 양 끝입니다 — 섹션의 두께 적분점(NIP)이
>   둘보다 많을 때 그 사이를 솔버가 어떻게 채우는지는 LS-DYNA 로 재지 않았습니다(라이선스 만료 · 카드 꼴은 formstrain 과 같은 NTHICK 2
>   다). 순수 굽힘이면 T = +1 값 == −(T = −1 값).
> - **셸 두께 — 요소 두께도 읽습니다**(2026-12-03 사용자 결정 「요소 두께도 읽는다」). 요소가 `*ELEMENT_SHELL_THICKNESS`(· `_BETA` ·
>   `_MCID`)로 두께 칸(THIC1-4 — 콤마 자유 꼴도 · 2026-12-04 — 이 전 판은 고정폭으로만 잘라 콤마 꼴이면 종료 코드 1)을 가지면 그 요소의 t 는 코너 두께의 평균입니다 — 0(빈 칸)인 코너는 그 파트 `*SECTION_SHELL` 의 T1(Vol_I
>   `*ELEMENT_SHELL` 주석 1), 삼각형(N3 == N4)은 THIC1-3 의 평균. 두께 카드가 없는 셸은 `*SECTION_SHELL` T1 입니다. 둘 다 없으면(섹션이
>   없고 THIC 가 0 인 요소가 있으면 그 요소를 대며) 종료 코드 1, THIC 칸을 숫자로 못 읽거나 음수여도 종료 코드 1 이고 아무것도 쓰지
>   않습니다. 이 전 판은 섹션 T1 만 읽어(리더가 요소 두께 카드를 건너뛴다) 요소마다 두께가 다른 판도 한 두께로 셌고, 섹션이 없으면 요소
>   두께가 있어도 종료 코드 1 이었습니다. 요소 두께는 리더를 고치지 않고 주 덱 줄에서 이월 적용과 같은 걸음(`parser/GridCardWalk.h`)으로
>   읽습니다. **COMPOSITE 셸**(`*ELEMENT_SHELL_COMPOSITE` · `_LONG`)의 t 는 층 두께의 합입니다 — 층 값이 섹션 T1 을 덮습니다(설명서 「The
>   thickness of each shell is the summation of the integration point thicknesses」 · 2026-12-04 · 사용자 결정 「COMPOSITE 를 아는 걸음
>   전부」 — 이 전 판은 섹션 T1 을 썼고 없으면 종료 코드 1). 층 두께를 못 읽으면 종료 코드 1. 회귀 `test_warpage_kirchhoff.py` W-11.
> - **한 실행의 warpage 둘**: 처리마다 제 요소만 쌓습니다. 이 전 판은 둘째 처리가 앞 처리의 누적 표를 통째로 다시 실어 덱 쓰기의 합치기에서
>   앞 파트 응력이 **두 배**였습니다(assemble 의 `type: warpage` 둘).
> - **격자 가장자리 행 · 열의 곡률 · 기울기**(2026-12-03 사용자 결정 「한쪽 차분으로 채운다」 · 가장자리 점을 고르는 요소의 응력이 이 전 판과
>   다릅니다): 안쪽 점은 중심 차분 그대로이고, 가장자리에서는 **2차 정확도 한쪽 차분**을 씁니다 — 가장자리 방향 2차 미분은 한쪽 4점
>   (2f0 − 5f1 + 4f2 − f3)/h²(삼차식에 정확), 1차 미분(von Kármán 막 항의 ∂w/∂x · ∂w/∂y)은 한쪽 3점 (−3f0 + 4f1 − f2)/(2h)(이차식에 정확),
>   가장자리를 따라가는 방향은 중심 차분, `κxy` 는 ∂/∂y(∂w/∂x) 를 같은 꼴로 합성합니다. 이 전 판은 `κxx` 를 가장자리 **행**, `κyy` 를 가장자리
>   **열**, `κxy` 를 모서리 밖 가장자리에서 채우지 않아 0 이었고(요소 중심이 그 칸을 고르면 그 방향 굽힘이 빠졌습니다), 채운 자리도 1차
>   정확도(곡률은 한 칸 안쪽 값 · 기울기는 (f1 − f0)/h)였습니다. ★한 방향 격자 점이 **정확히 3 개**(3 행 또는 3 열)면 한쪽 4점을 쓸 수 없어
>   그 방향 2차 미분은 **세 자리 모두 3점 식 (f0 − 2f1 + f2)/h²** 입니다(2026-12-04 사용자 결정 「3점 식으로 채운다」 — 점이 셋이면 곡률은 한
>   값입니다 · 경고 없음). 이 전 판은 가장자리를 0 으로 두고 `[WARN] warpage 격자 열이 3 개(4 개 미만)라 …` 를 냈습니다. 2 개 이하면 0 + 경고
>   이지만 격자 읽기가 3×3 밑을 거절해 오지 않습니다.

---

## 22. offset — 셸 오프셋 솔리드 생성

### 용도
셸(shell) 파트의 표면을 추출하여 지정 두께/방향으로 **솔리드 요소를 압출** 생성합니다.
곡면 법선, 가변 두께, 영역 선택, CZM 접합을 지원합니다.

### 사용법

```bash
KooRemapper.exe offset <config.yaml>
```

### YAML 형식

```yaml
base_model: model.k
output: offset_result
operations:
  - type: offset
    source_pid: 1
    element_type: solid          # solid | tshell | shell
    thickness: 2.0
    thickness_formula: "1.0 + 0.01*x"   # 가변 두께 수식 (선택, x/y/z 변수)
    num_layers: 1
    offset_direction: +normal    # +normal|-normal|+x|-x|+y|-y|+z|-z
    use_local_normals: true      # 곡면 노드별 법선 사용
    connection_mode: tied        # tied | czm | contact | none (기본 tied)
    new_pid: 10                  # 새 파트 ID
    part_title: "Offset part"
    material_card: |             # MID 칸(@MID@·숫자·라벨)은 새 MID 로 바뀜
      *MAT_ELASTIC
      $#     mid        ro         e        pr
           @MID@       2.0     12000      0.25

    # CZM 연결 (connection_mode: czm)
    czm_material_card: |         # MID 칸(@CZM_MID@ 등)은 새 CZM MID 로 바뀜
      *MAT_COHESIVE_MIXED_MODE
      $#     mid        ro     roflg   intfail        en        et       gic      giic
       @CZM_MID@       2.0         0       1.0     20000     10000       0.5       0.5
      $#     xmu         t         s       und       utd     gamma
             2.0       1.0       1.0

    # 영역(region) 필터 (선택): 소스 표면의 일부만 처리
    # bbox_xmin/xmax/ymin/ymax/zmin/zmax
    # node_id_min/max, element_id_min/max
```

> **v1.8.0 정정**: (1) `connection_mode` 값 집합은 `tied | czm | contact | none` 이며 **기본값은 `tied`** 입니다(help·examples. 구버전의 `shared | tied | czm`/기본 `shared` 정정). `contact` 는 인터페이스 노드를 복제해 별도 표면을 만들고 사용자가 이후 `*CONTACT` 를 정의합니다. (2) `element_type` 값은 `solid | tshell | shell` 입니다(구버전의 `hex | tet` 정정). (3) config 는 최상위 `base_model`/`output` + `operations[].type: offset` 구조입니다. 재료는 `material_card` 로 지정하고, 층마다 다르면 `material_cards:` 목록(`- |` 항목)을 씁니다(단독·assemble 모두). (4) 카드 MID 칸의 값(`@MID@`·`@CZM_MID@`·숫자·라벨)은 새 MID 로 바뀌며, 값은 LS-DYNA 고정 폭 10열 칸 안에 두세요. (5) `new_pid`·`new_secid`·`new_mid` 를 지정해도 뒤이어 자동 발급되는 ID 와 겹치지 않습니다. (6) `connection_mode: none` 은 assemble 경로에서도 허용됩니다. 단독 `offset` 도 assemble 과 같은 값 검사를 거칩니다.

> **새 파트 번호(2026-12-23)**: `new_pid` 가 모델이 이미 쓰는 번호면 종료 코드 1 이고 산출을 쓰지 않습니다. `*PART` 카드가 없이 요소만 쓰는 PID · 보 ·
> 인클루드의 파트도 쓰는 번호로 봅니다. 빼면 그 모두를 본 가장 큰 번호 다음입니다. 이 전 판은 `new_pid` 를 확인하지 않았고, `*PART` 가 없는 덱에서는
> 자동 번호도 남의 PID 가 되어 새 층의 요소가 그 파트에 섞였습니다(종료 코드 0). 회귀 `test_new_part_ids.py`.
> 절점 강체(`*CONSTRAINED_NODAL_RIGID_BODY`)의 PID 도 쓰는 번호입니다(2026-12-28) — offset · restack · merge · extract_surface · disconnect(czm) · fillet · battery 의 새 파트가 그
> 번호를 건너뜁니다. 겹치지 않는 덱의 번호는 그대로입니다. 회귀 `test_new_part_number_clash.py`.

> **응집 층의 재질과 번호(2026-12-26)**: `connection_mode: czm` 에는 응집 재질이 있어야 합니다. 그 `*MAT` 카드를 `czm_material_card` 로 주거나, 덱에 이미 있는 재질이면
> 그 번호를 `czm_mid` 로 적습니다. 둘 다 없거나 그 번호의 재질이 덱에 없으면 종료 코드 1 이고 산출을 쓰지 않습니다. 적어 준 `new_secid` · `new_mid` · `czm_part_id` 와 카드를 함께
> 준 `czm_mid` 는 모델이 쓰지 않는 번호여야 합니다(아니면 종료 코드 1). 빼면 새 층과 겹치지 않는 번호를 냅니다. 대상이 여럿이면(`target_pids`) 카드와 `czm_mid` 를 함께 줄 수
> 없습니다 — `czm_mid` 를 빼면 대상마다 새 번호를 받습니다. 한 키워드 아래 쌓인 재질 가운데 한 벌이 몇 줄인지 이 프로그램이 모르는 꼴(`*MAT_COHESIVE_…` 등)의 둘째 재질부터는
> 번호인지 값인지 가릴 수 없어, 적어 준 번호가 그 줄에만 있으면 그대로 쓰고 `[WARN]` 으로 말합니다. `prestress_mode: dual_offset` 도 `czm_mid` 를 따릅니다(2026-12-27 부터 이 모드는 멈춥니다 — 아래). 이 전
> 판은 정의되지 않은 재질을 가리키는 응집 파트를 냈고, matswap 뒤의 두께 셸 czm 은 두 섹션이 한 SECID 를 썼습니다(종료 코드 0). 회귀 `test_offset_czm_numbers.py`.

> **새 층의 재질 카드는 필수입니다(2026-11-08).** `material_card`(층마다 다르면 `material_cards`)가 없으면 종료 코드 1 로 거절하고 아무것도
> 쓰지 않습니다 — `[ERROR] offset: material_card(층마다 다르면 material_cards)가 없다 — …`. 예전엔 새 `*PART` 에 새 MID 를 쓰고 재질 카드는
> 쓰지 않아(「사용자가 나중에 넣거나 matswap 으로」) 정의되지 않은 재질을 가리킨 덱이 종료 코드 0 으로 나갔습니다(`generate box` 에 offset
> 만 해도 `info --strict` 「재질 n 이 정의되지 않았습니다」 — LS-DYNA 는 키워드 단계에서 멈춘다). 원 파트의 재질을 대신 지어 쓰지 않습니다 —
> 같은 재질이면 그 카드를 MID 칸만 `@MID@` 로 바꿔 적으세요. 나중에 matswap 으로 바꿀 층도 자리표시 재질 카드를 주세요(회귀
> `test_material_id_family.py` F).

> **TSHELL 도 `connection_mode` 를 솔리드와 같은 뜻으로 받는다(2026-10-16).** `tied`(기본)·`none` 이면 TSHELL 0층이
> **원본 면 절점 그대로**다(공유 — 층이 붙는다). `czm` 은 그 절점을 복제해 원본 면과 복제본 사이에 코히시브(ELFORM 20)를
> 면 수만큼 만들고, `contact` 는 복제해 떼고 접촉 안내를 붙인다. 예전에는 TSHELL 갈래가 이 칸을 **건너뛰어** 0층이 원본 면
> 위의 겹친 새 절점이었다 — 기본값으로 만든 층이 떠 있었다(덱은 합법이라 아무 말이 없었다). 커밋된 TSHELL 산출 셋
> (`examples/offset/03` · `tests/offset/regression/02` · `tests/offset_tshell_result.k`)을 다시 구웠다. 회귀
> `test_offset_tshell_deck.py` D 절(모드 넷 · 옛 바이너리 FAIL 7).
>
> **`contact` 는 원본 면만 뗀다(2026-12-04 · 10).** 복제하는 절점은 원본 면의 절점뿐이다 — 층 사이(`num_layers` > 1 · `material_cards`)는
> 앞 층 윗면 절점을 그대로 나눠 쓴다. 이 전 판은 모든 층 요소의 아랫면(N1-N4)을 복제해 둘째 층부터 앞 층 윗면에서 떨어졌다(층마다 따로 떠
> 있는 덱 · 층 사이 접촉도 없다 · 종료 코드 0). 회귀 `test_offset_contact_layers.py`.
>
> **셸 층은 원본 면과 떨어진 별도 면이다**(절점을 공유하지 않는다). 그래서 연결 모드가 셸에서는 이렇게 갈린다(2026-10-17).
> `tied`(기본) — 원본 면에 **묶음 접촉**으로 묶는다: 새 `*SET_SEGMENT` 둘(slave = 셸 층 · master = 원본 면 · 삼각형은 n4 = n3)과
> `*CONTACT_TIED_SURFACE_TO_SURFACE_OFFSET`(sstyp = mstyp = 0) — restack 이 셸 계면에 쓰는 꼴 그대로다. `czm` — **거절**(rc 1 ·
> 그 전에는 rc 0 · 코히시브 0개). `contact`·`none` — 묶지 않는다. `offset_direction: both` 는 원본 면 절점을 옮긴 뒤 짓는 모드라
> 묶지 않고 경고한다. 예전(2026-10-16 까지)에는 셸이 연결 모드를 통째로 건너뛰어 기본 tied 층이 원본 면에서 떠 있었다.
> ⚠ 솔버 확인은 아직이다(라이선스 만료) — 사용자 시험으로 본다. 회귀 `test_offset_tshell_deck.py` E 절.

> **솔리드 원천은 방향에 맞는 면만 돌출한다(2026-12-03).** `source_pid` 가 솔리드(두께 셸 포함 — 부피 요소) 파트이고 한 방향
> (`±x` · `±y` · `±z`, 또는 `use_local_normals` 없는 `±normal` — 그때 방향은 바깥면 법선 평균이다)으로 돌출하면, 바깥면 가운데
> **바깥 법선이 그 방향과 45° 안인 면만** 골라 돌출합니다 — `[INFO] offset: 솔리드 원천 — 바깥 법선이 offset 방향 (0, 0, 1) 과 45° 안인 면
> 4 / 24 개만 돌출한다`. 바깥 법선은 면 꼭짓점 차례가 아니라 그 면을 가진 요소의 중심에서 면 쪽으로 맞춥니다. 45° 는 여섯 축 가운데 그
> 축이 가장 가까운 면이라는 뜻입니다 — 상자의 옆면(90°)과 기운 옆면(빼기 기울기 85° …)은 빠지고 완만한 윗면은 들어갑니다. 골라진 면이
> 없으면 종료 코드 1 로 아무것도 쓰지 않습니다(`… 같은 쪽(45° 안)인 면이 없다 — …`). 예전엔 바깥면을 **전부** 그 방향으로 밀어 아랫면 ·
> 옆면이 뒤집히거나 납작한 요소가 됐습니다(2×2×2 상자 `+z` — 새 요소 24 개 · `info` 「Negative Jacobian elements: 16」 · 종료 코드 0).
> `element_type` 셋 모두 같습니다 — `material_cards` 다층은 첫 층에서 고르고, 둘째 층부터는 아래 문단대로 앞 층 윗면 전부에서 돋습니다.
> 사면체 · 쐐기(퇴화 육면체로 적은 요소)의 삼각형 면은 겹친 절점을 하나로 쳐서 견줍니다 — 두 요소가 나눠 가진 안쪽 면은 바깥면이 아닙니다
> (2026-12-04 · D13 — 예전엔 퇴화 꼴마다 겹친 절점이 달라 열쇠가 갈려, 사면체 둘 `+z` 가 안쪽 면까지 밀고 종료 코드 0 이었다). 셸 · 표면 원천과 면마다 제 법선으로 미는
> 길(`+normal` + `use_local_normals: true` · `both`)은 그대로입니다 — 솔리드 둘레를 다 감싸려면 그 길을 씁니다. 회귀 `test_offset_solid_faces.py`.
>
> **닫힌 솔리드에 ±normal 은 거절한다(2026-12-03 · 사용자 결정 「rc 1 로 거절」).** `use_local_normals` 없는 `±normal` 의 방향은 바깥면
> 법선의 평균인데, 솔리드의 바깥면은 닫혀 있어 그 평균이 정해지지 않습니다(닫힌 면의 면적 가중 법선 합은 0 — 발산 정리). 고르기 전
> 바깥면(영역 거르기 뒤)의 **면적 가중 바깥 법선 합 / 면적 합**이 `1e-3` 아래면 종료 코드 1 로 아무것도 쓰지 않고 축 방향(`±x` · `±y` · `±z`)이나
> `use_local_normals: true` 를 안내합니다(`… 평균 법선이 정해지지 않는다 — …`). 문턱 `1e-3` 은 닫힌 면(반올림 크기 — 1e-13 아래)과 열린 면
> (판 · 휜 판은 1 가까이 · 반구도 0.5)을 넉넉히 가릅니다 — 그 아래면 면적 0.1% 보다 작은 구멍만 남은 꼴이라 「평균」 은 그 구멍을 가리킬 뿐입니다.
> 영역(`bbox_*` · `node_id_*` · `element_id_*`)으로 윗면만 남기면 열린 면이라 예전처럼 그 평균으로 돌출합니다. 고치기 전 판은 평균이 0 에
> 가까우면 말없이 `(0, 0, 1)` 로 떨어져 `+z` 쪽 면을 돌출했습니다(종료 코드 0).
> `material_cards` 다층의 **둘째 층부터는 첫 층이 정한 방향을 물려받습니다** — 둘째 층의 원천은 첫 층 솔리드(닫힌 몸)라 예전엔 늘
> `(0, 0, 1)` 로 떨어졌습니다. xy 면 판이면 우연히 맞았지만 yz 면 판(법선 `+x`)의 `+normal` 두 층은 둘째 층이 첫 층의 `+z` 옆면 둘에서
> 돋았습니다(이제 `+x` 로 첫 층 위에 넷).
> **둘째 층부터는 앞 층이 만든 윗면 전부가 원천입니다(2026-12-04).** `num_layers` 가 한 덩이로 쌓는 것과 같은 자리입니다 — 영역 거르기 ·
> 45° 고르기는 첫 층에서 이미 했으므로 다시 하지 않고, 국소 법선(`use_local_normals: true`)이면 첫 층 절점의 법선을 그대로 물려받습니다.
> 예전엔 앞 층 솔리드의 바깥면을 다시 뽑아 45° 로 걸러 휜 셸 위 둘째 층이 첫 층의 일부만 덮었습니다(반원 판 12 면 위에 8 면). 이제
> `material_cards` 두 장과 `num_layers: 2` 의 절점 자리가 같습니다. 회귀 `test_offset_solid_faces.py` O-11 · O-12.

### 주요 파라미터


**표 22-1. offset 주요 파라미터 — 소스 파트, 방향·두께, 요소 유형, 연결 방식.**

| 파라미터 | 설명 | 기본값 |
|----------|------|--------|
| `source_pid` | 소스 파트 ID — 대신 `target_pid(s)` 로 적으면 여러 파트를 차례로 돌출한다(§39 「파트 고르기」) | — |
| `offset_direction` | 압출 방향 — `+normal` · `-normal` · `both` · `+x` · `-x` · `+y` · `-y` · `+z` · `-z`. 솔리드 원천이면 바깥 법선이 이 방향과 45° 안인 면만 돌출(2026-12-03). 부호를 뺀 `x` · `y` · `z` 와 모르는 낱말은 종료 코드 1(2026-12-24 — 예전엔 말없이 `+z` 로 돋웠다) | `+normal` |
| `prestress_mode` | 지금 쓸 수 있는 값이 없다 — 적지 않는다. `dual_offset` 은 초기 응력의 식이 정해질 때까지 종료 코드 1(2026-12-27 · 아래). 모르는 낱말도 종료 코드 1(2026-12-24 — 예전엔 버리고 보통 층을 지었다). 회귀 `test_direction_words.py` | — |
| `thickness` | 균일 두께 | — |
| `thickness_formula` | 가변 두께 수식 (x,y,z 변수) | — |
| `use_local_normals` | 곡면 노드별 법선 사용 | `false` |
| `element_type` | 요소 유형 (solid/tshell/shell) | `solid` |
| `connection_mode` | 연결 방식 (tied/czm/contact/none) | `tied` |

### 품질 검증
생성된 솔리드 요소의 품질을 자동 검증합니다:
- Aspect Ratio: warn > 10, error > 20
- Jacobian: warn < 0.1, error < -1e-10
- Warping: warn > 30°, error > 45° — 새 요소의 아랫면 · 윗면을 두 삼각형 (n1, n2, n3) · (n3, n4, n1) 로 나눈 법선 사이 각입니다. 평평한 면은
  0°, 겹친 절점으로 삼각형이 된 면(쐐기 · 사면체)도 0° 입니다(2026-12-04 — 이 전 판은 둘째 삼각형을 거꾸로 감아 평평한 면이 180° 로 재져
  완벽한 육면체 offset 도 「warping > 45° · Max warping: 180.0°」 를 냈습니다 · 회귀 `test_offset_quality_warping.py`).

### dual_offset 은 지금 쓸 수 없다 (2026-12-27 · 사용자 결정)

`prestress_mode: dual_offset`(`inner_offset` · `outer_offset`)은 종료 코드 1 로 멈추고 아무 파일도 쓰지 않습니다. 초기 응력의 **식이 정해지지 않아** 맞는 값을 적을 수 없기 때문입니다. 단독 `offset` 과
`assemble` 이 같습니다. 이 전 판은 바깥 면이 안쪽 면과 같은 만큼 움직인다고 보아, 평면 원천과 `czm` · `contact` 에는 0 을, 휜 원천에는 맞는지 모르는 값을 적고 종료 코드 0 으로 끝났습니다.
**전에 `dual_offset` 으로 만든 덱의 초기 응력은 쓰지 마십시오.**

- 층만 필요하면 `prestress_mode` · `inner_offset` · `outer_offset` 을 빼고 `thickness` 로 짓습니다.
- 층이 원천을 조이는 상태가 필요하면 `assemble` 한 번에 원천을 먼저 [squeeze](#7-squeeze--간섭-끼워맞춤) 로 줄이고(`eps` 음수) 그 위에 `offset` 으로 층을 짓습니다. 풀면 원천이 원래 크기로
  돌아가려 하면서 층을 밉니다. 층을 지은 뒤 층에 `squeeze` 를 주면 층이 지은 크기로 돌아갈 뿐 조이지 않습니다.
- 회귀 `test_offset_dual_stress.py`.

### 2차 원천 — 중간절점까지 잇는다 (2026-12-04)
사용자 결정 「중간절점까지 잇는다」 — 원천이 **20 절점 육면체**(ELFORM 23 맨 두 카드 · `*ELEMENT_SOLID_H20`)면 돋는 층도 20 절점
(`*SECTION_SOLID` ELFORM 23 · `EID PID` / N1-N10 / N11-N20 — 새 `*ELEMENT_SOLID_H20` 블록 · 2026-12-23 전엔 맨 `*ELEMENT_SOLID`)으로 짓고 **붙는 면의 중간절점을 나눠
씁니다**(tied). 모서리 중간절점의 차례는 convert hex20 과 같습니다(N9-N12 아랫면 · N13-N16 윗면 · N17-N20 세로). 새 중간절점은 모서리마다
하나를 이웃 요소 · 위아래 층이 나눠 쓰고, 자리는 — 세로 모서리는 두 끝의 가운데, 원천 모서리를 옮긴 가로 모서리는 **원천 중간절점 + 두 끝
옮김의 평균**(휜 원천 면의 곡률을 따른다)입니다. 다층(`material_cards`)의 둘째 층부터는 앞 층 윗면의 중간절점을 나눠 씁니다. 이 전 판은
코너만 써 8 절점 층(ELFORM 1)이 원천 면의 중간절점과 떨어진 덱을 종료 코드 0 으로 냈습니다.
- **종료 코드 1**(짓지 않는 것 — 2026-12-04 사용자 결정 「거절 유지」 · 까닭은 §3.1 (s) 「거절을 지키는 넷」 4) — 2차 원천에 `element_type: tshell` · `shell`(중간절점을 나눠 쓸 수 없다), `connection_mode:
  czm` · `contact`(접착 요소는 8 절점 · 떼는 접촉이 중간절점을 나누지 않는다), `offset_direction: both`, `prestress_mode: dual_offset`. 원천의
  2차 솔리드가 20 절점 육면체가 아니거나(10 절점 사면체 · 27 절점 …) 1차와 섞였거나, 원천 면 모서리에 중간절점이 없을 때도.
- 회귀 `test_offset_second_order.py`(S · 11 항 — 중간절점이 모서리 가운데 · 휜 면을 따른다 1e-9 · 나눠 쓴 수). 솔버로 재지 못했습니다(라이선스 만료).

> **못 읽은 닫힘(2026-12-19 · 12차 RD C1 (가))**: 대상 요소의 절점을 지금 자리로 못 찾으면(못 찾은 인클루드 · `*INCLUDE_TRANSFORM` · 폭이 다른
> 파일 안) 새 절점 op 일곱과 같은 관문으로 종료 코드 1 · 출력 없음입니다 — `` offset: 대상 요소가 정의되지 않은 절점 N 개를 가리킨다(첫째 …) — <까닭> —
> 새 절점의 자리를 짐작하지 않는다 ``(§39 B2). 예전엔 그 절점을 원점으로 읽어 틀린 자리의 층을 종료 코드 0 으로 냈습니다.

### 돋은 층의 절점과 경계 조건 (2026-12-19 · 사용자 결정 A4)

돋은 층의 절점은 새 형상이라 절점 세트 · `*INITIAL_VELOCITY_NODE` · `*BOUNDARY_SPC_NODE` 에 넣지 않습니다. 원천 파트의 절점이 목록 세트 · IV · SPC
줄에 있었으면 `[WARN] offset: 새 형상의 새 절점 N 개는 … 넣지 않았다 — 원천 절점이 목록 세트(SID …) · …에 있었다(경계 조건 · 초기 속도를 새 절점에
따로 주십시오 · 사용자 결정 A4)` 한 줄을 냅니다 — 낙하 속도를 받는 원천에 돋운 코팅 · 접착층은 따로 주지 않으면 0 에서 출발합니다(§39). 회귀
`test_new_node_refs.py` K-13.

---

## 23. matswap — 재료 번들 교체

`*MAT_*`, `*HOURGLASS`, `*DEFINE_CURVE`, `*SECTION_*` 를 하나의 번들 파일로 묶어 특정 파트에 일괄 교체합니다.

### 사용법

```
KooRemapper matswap config.yaml
KooRemapper matswap <model.k> <bundle.k> <pid> <output.k>   # legacy
```

### YAML 포맷

```yaml
model: model.k
output: result.k
swaps:
  - bundle: rubber.k        # PID로 타겟
    pid: 1
  - bundle: foam.k
    pids: [2, 3, 5]         # 복수 PID
  - bundle: steel.k
    swap_all: true           # 모델 전체
  - bundle: mat_update.k
    mid: 5                   # MID로 타겟 (SECTION 교체 안 함)
    mids: [5, 6]             # 복수 MID
```

### 번들 파일 포맷 (`*.k`)

`*PARAMETER` 블록으로 ID를 파라미터화합니다.

```
*PARAMETER
I HGID1            1I LCID1            1
I MID1             1I SECID1           1
I PID1             1
*HOURGLASS_TITLE
Rubber_HG
    &HGID1         5    0.0500 ...
*MAT_SIMPLIFIED_RUBBER/FOAM_TITLE
     &MID1 ...
*SECTION_SOLID_TITLE
   &SECID1 ...
*PART
...  &PID1   &SECID1   &MID1   0   &HGID1 ...
*END
```

> **대상 PART 카드**: `*PART` 데이터 줄이 PID·SECID·MID 3칸뿐인 모델(예: `generate box` 출력)도 인식합니다(예전엔 `PID not found`).
> 왼쪽으로 붙여 적은 카드도 칸으로 읽고, 한 칸이라도 고치면 카드 전체를 오른쪽으로 붙여 다시 씁니다(2026-12-26 — 예전엔 고친 칸만 오른쪽으로 붙여 옆 칸의 글자와 맞붙었고,
> 산출을 다시 읽으면 `2` 와 `0` 이 `20` 이 됐습니다 · 종료 코드 0). matdb · ale 도 같습니다. 회귀 `test_part_card_left_align.py`.

> **번들 파일 맨 앞의 UTF-8 BOM 은 떼고 읽습니다**(2026-11-21 고침 — YAML 꼴 · 옛 자리 인자 꼴 둘 다, 옛 꼴은 모델 덱도). 고치기 전 판은 BOM
> 으로 시작하는 번들의 첫 줄 `*PARAMETER` 를 읽지 못해 화면이 `params=5 cards=31` 에서 `params=0 cards=36` 으로 바뀌고, **종료 코드 0** 으로
> `Updated PID 1 -> SECID=1 MID=1 HGID=1`(바른 것은 `SECID=3 … HGID=3`)인 덱을 냈습니다 — 그 SECID · HGID 는 바로 앞에서 지운 번호이고 번들
> 카드는 `&HGID1` · `&SECID1` 을 매개변수 이름째 실었습니다. 옛 판에서는 화면의 `params=0` 이 표지입니다
> ([§3.1(e)](#31-yaml-공통-규칙-모든-op)).

> **번들이 온전한 덱이어도 됩니다(2026-12-26 고침 — YAML · 옛 자리 인자 · `assemble`).** 머리(`*KEYWORD` 와 `_ID` · `_JOBID` 의 한 줄 · `*TITLE` 묶음)와 첫 `*END` 뒤는 산출에
> 넣지 않습니다. `*END` 뒤에 카드가 있으면 `[WARN] [matswap] 번들의 첫 *END 뒤 키워드 1 개는 쓰지 않았다 …` 로 그 수를 말합니다. 번들의 카드는 10 칸으로 읽으므로
> `*KEYWORD LONG=Y` 번들은 종료 코드 1 이고 산출이 없습니다. 이 전 판은 머리와 `*END` 뒤의 카드를 산출 가운데에 그대로 베꼈고, LONG=Y 번들의 20 칸 카드를 표준 덱에
> 섞었습니다(셋 다 종료 코드 0). 회귀 `test_matswap_bundle_head.py`.

### 파라미터 이름 접두사 규칙


**표 23-1. matswap 번들 파라미터 타입 — ID 접두어(HGID/LCID/SECID/MID/PID)별 자동 인식 규칙.**

| 접두사 | ID 종류 | 동작 |
|--------|---------|------|
| `HGID*` | Hourglass ID | 항상 새 ID |
| `LCID*` | Curve ID | 항상 새 ID |
| `SECID*` | Section ID | 항상 새 ID |
| `MID*` | Material ID | 고아 ID 재사용 가능 |
| `PID*` | Part ID | 무시 |

**옛 재질 지우기(2026-11-08).** 대상 파트의 옛 MID 를 다른 파트가 쓰지 않으면 그 MID 의 **구조 재질 정의만** 지웁니다(공용 재질 훑기
`parser/MaterialIds.h` — §3.1(h)). 같은 번호 TMID 의 열 재질(`*MAT_T01` · `*MAT_THERMAL_*`) · PID 꼴 덧붙임(`*MAT_ADD_THERMAL_EXPANSION` ·
`_COHESIVE` · `_CHEM_SHRINKAGE` · `_SOC_EXPANSION` · `_EXTVAR_EXPANSION` — 첫 칸이 PID) · 한 키워드 아래 쌓인 다른 재질은 다른 번호 공간이거나
다른 재질이라 둡니다 — 예전엔 첫 칸이 그 MID 인 `*MAT_` 블록을 다 지워 그것들이 사라졌습니다(쌓인 재질을 가리키던 파트는 미정의 재질).
번들 재질은 그 번호를 다시 받고, MID 꼴 덧붙임(`*MAT_ADD_EROSION` · `_DAMAGE_GISSMO` · `_DAMAGE_DIEM` · `_FATIGUE` · `_GENERALIZED_DAMAGE` ·
`_INELASTICITY` · `_PERMEABILITY` · `_PORE_AIR` · `_PROPERTY_DEPENDENCE` · `_PZELECTRIC` · `_AIRBAG_POROSITY_LEAKAGE` ·
`_BASIC_INCREMENTAL_FAILURE` — 첫 칸이 MID · Vol II R16)은 그 번호에 남아 새 재질에 붙습니다(matdb 와 같다). 지운 뒤에도 그 번호가
쓰이면(묶음을 못 가른 재질 블록에 쌓였다 · 인클루드에도 있다) 그 번호를 다시 주지 않고 새 번호를 냅니다(같은 MID 가 둘이 된다 — 경고).
한 벌의 카드 수를 모르는 재질은 블록 끝까지 지울 수밖에 없습니다. 그 블록에 다른 파트가 쓰는 재질이 쌓여 있으면 종료 코드 1 로 멈추고 그 번호를 말하니, 그 재질을 제 키워드로
떼어 다시 돌리십시오(2026-12-26 — `cclip` · `matdb` 도 같습니다. 이 전 판은 그 재질까지 지웠습니다 · 종료 코드 0). 회귀 `test_stacked_material_refusal.py`.
assemble 에서 여러 파트를 함께 바꿔 옛 재질이 덱에서 사라지면 그 MID 꼴 덧붙임도 지웁니다(남기면 없는 재질을 가리킨다). 회귀
`test_material_id_family.py` A.

**파트 · 곡선 읽기(2026-12-22).** `*PART` · `*DEFINE_CURVE` 를 그 키워드의 칸 폭(`LONG=Y` · 끝의 `+` · `-` · 콤마)으로 읽고, 제목 줄이 비어도 제목으로
셉니다. 이 전 판은 표준 덱에서도 제목이 빈 `*DEFINE_CURVE_TITLE` 의 LCID 를 못 보아 번들 곡선이 그 번호를 다시 냈고(같은 LCID 가 둘), `*PART+` · 콤마
`*PART` 가 옛 재질 · 섹션을 같이 쓰는 줄 모르고 그 정의를 지웠습니다(위치 인자 꼴은 제목이 빈 `*PART` 도) — 모두 종료 코드 0. 같은 읽개를 쓰는
matdb 는 그런 파트의 `*PART` TMID 와 `*MAT_ADD_THERMAL_EXPANSION` 을 빠뜨렸습니다. 회귀 `test_keyword_width_ops.py` C · D.

**글자로 적은 곡선 번호(2026-12-26).** 번들이 `&LCID1` 없이 번호를 글자로 적은 곡선 · 표 · 함수는 그 번호 그대로 들어갑니다. 덱(인클루드까지)에 같은 번호가 있으면 둘 다 남으니
`[WARN]` 이 그 번호를 말합니다. 번들에서 `*PARAMETER` 의 `&LCID1` 꼴로 적으면 새 번호를 받습니다. 이 전 판은 말이 없었습니다(종료 코드 0). 회귀 `test_matswap_bundle_head.py` K.

**다른 파트가 같이 쓰는 번호(2026-12-26).** 바꾸지 않는 파트가 쓰는 재질 · 섹션 · 모래시계는 그대로 두고 번들에 새 번호를 줍니다. 그 파트가 옵션 꼴(`*PART_CONTACT` ·
`_INERTIA` …)이어도, 층마다 재질을 적는 파트(`*PART_COMPOSITE` · `*PART_STACKED_ELEMENTS`)여도, 인클루드 안에 있어도, 같은 assemble 의 앞 op 이 덧붙인
것(`extract_surface` 의 셸 …)이어도 셉니다. 번호를 `&변수` 로 적은 파트가 있으면 지우지 않습니다. 이 전 판은 주 덱의 맨 `*PART` 만 세어 그
파트가 쓰는 `*SECTION` · `*MAT` 을 지웠고, 지운 MID 를 번들이 다시 받아 그 파트의 재질까지 바뀌었습니다(탄성이어야 할 표면 셸이 고무가 됐다 · 종료 코드 0).
대상도 옵션 꼴까지 받습니다(예전엔 `PID not found`). `mid` 로 고르면 앞 op 이 덧붙인 파트까지 바꿉니다(두 걸음과 같다). 층마다 재질을 적는 파트는 번들 하나로 바꿀 수
없어 종료 코드 1 로 까닭을 말하고, `swap_all: true` 면 그대로 두고 `[WARN]` 한 줄로 번호를 댑니다. 회귀 `test_part_uses.py`.

**MID 를 `&변수` 로 적은 파트(2026-12-26).** `mid` · `mids` 로 고를 때 그 파트의 MID 를 `*PARAMETER` 의 값으로 읽어 같은 재질이면 함께 바꿉니다. 이 전 판은 0 번으로 읽어 그
파트만 옛 재질로 두고 바꾼 수를 말했습니다(종료 코드 0). 값이 하나로 정해지지 않으면(`*PARAMETER_EXPRESSION` · 같은 이름에 값이 둘 · 없는 이름) `[WARN]` 한 줄로 그 파트를 말하고
바꾸지 않습니다. 바꾸려면 `pid` 로 고르십시오. 고치지 않는 `&변수` 칸은 적은 그대로 둡니다(전엔 0 으로 덮었습니다). 회귀 `test_parameter_mid.py`.

### 번들 섹션의 차수가 다르면 종료 코드 1 (2026-12-12 · 사용자 결정 F5-1)

번들 섹션의 ELFORM 차수가 대상 파트 요소의 차수와 다르면 — 2차 요소(20 · 27 · 64 절점 육면체 · 10 절점 사면체 · 변환 옵션 요소 · 8 절점 사각 ·
6 절점 삼각 셸)가 든 파트에 1차 ELFORM(솔리드 13 · 1 · 2 … · 셸 2 · 16 …), 또는 1차 요소만 든 파트에 2차 ELFORM(솔리드 16 · 17 · 23 ~ 29 · 셸
23 · 24) — 덱을 쓰지 않고 멈춥니다 — `[ERROR] matswap: 파트(PID 1)는 20 절점 육면체 1 개 — 번들 섹션의 ELFORM(13)은 1차 공식이다 — 먼저 elform
으로 차수를 맞추거나 그 차수의 섹션이 든 번들을 쓰십시오(사용자 결정 F5-1) — 출력 파일을 쓰지 않았습니다`. 차수가 같으면 예전처럼 번들을 통째로
옮깁니다. `mid` · `mids` 로 고르면(섹션을 두는 꼴) 보지 않고, 차수를 정할 수 없는 섹션(사용자 정의 ELFORM 101 ~ 105 · 셸 201 · 두께 셸 · 옵션 섹션)도
예전처럼 둡니다. YAML 꼴 · 옛 자리 인자 꼴 · assemble 의 `- type: matswap` 이 같은 판정을 쓰고, assemble 에서는 같은 실행의 앞 op 이 바꾼 차수(hex20 ·
quad8 …)와 더한 요소도 셉니다(두 걸음과 같다).

**표 23-2. matswap 번들 섹션 차수 — 사례(회귀 `test_matswap_order.py` · 진입 셋 모두 같다).**

| 사례 | 파트 요소 | 번들 섹션 ELFORM | 이 판 | 이 전 판 |
|---|---|---|---|---|
| c1 | 8 절점 육면체 | 13 | 종료 코드 0(저장소 예제 01 ~ 04 와 같다) | 같다 |
| c2 | 20 절점 육면체 | 13 | 종료 코드 1 | 종료 코드 0 — 되읽기 strict 종료 코드 1(정의 안 된 참조 · 음의 야코비안) |
| c3 | 8 절점 육면체 | 23 | 종료 코드 1 | 종료 코드 0 — 「기하를 믿을 수 없는 2차 솔리드 파트」 경고 |
| c4 | 20 절점 육면체 | 23 | 종료 코드 0 | 같다 |
| 셸 | 8 절점 사각 셸 | 2 | 종료 코드 1 | 종료 코드 0 |

저장소의 matswap 설정 여덟(examples/matswap 01 ~ 04 · tests 둘 · materials 둘)은 이 판에서도 종료 코드 · 산출이 같고(예제 01 ~ 04 산출은 예제
파일과 바이트 같다), `/data` YAML 에는 matswap 설정이 없습니다. 솔버로는 재지 못했습니다(라이선스 만료). 사면체 공식(13)을 육면체에 쓰는 것처럼
꼴이 다른 경우는 이 판정에 넣지 않았습니다(차수만 본다 — 저장소 예제가 그 꼴이다).

---

## 24. matdb — 재료 DB 교체

### 용도
JSON 재료 데이터베이스(`material_db.json`)를 기반으로 모델의 `*MAT` 카드를 일괄 교체합니다.
재질 제목 자동 매칭, 파트 제목(`match_part`), 직접 MID 지정을 지원합니다.

### 사용법

```bash
KooRemapper.exe matdb <config.yaml>
```

### YAML 형식

```yaml
model: model.k
output: result.k
database: materials/material_db.json   # YAML 폴더 기준 (§3.1(a) 와 같음). 생략하면 번들 DB
mat_type: MAT_ELASTIC     # 구조 카드 유형 — 생략 시 기본값
thermal: false            # 열 재료 삽입 여부
damping_preset: smartphone_drop   # 선택. smartphone_drop | smartphone_drop_aggressive | quasi_static | off
target_pids: [1, 3]       # 선택. 이 파트들의 재질만 바꾼다(target_pid: 1 도 · 생략 = 덱 전체 · §39 「파트 고르기」)

materials:                # 개별 규칙 (선택)
  - match: "steel"        # 재질(*MAT) 제목의 일부 (글롭이 아니다 · 파트 제목은 match_part)
    mat_type: MAT_024     # 규칙별 오버라이드
  - mid: 1                # 덱의 재질 번호
    match: "SUS304"       # 넣을 DB 재질의 이름
  - mid: 5                # 번호만 — 덱의 5 번에 DB 의 5 번을 넣는다
    thermal: true
  - match: "*"            # 위의 규칙이 고르지 않은 재질을 자동 매칭
```

> **`mat_type` 기본값은 `MAT_ELASTIC` 입니다**(확인 — 키를 생략하고 돌리면 `*MAT_ELASTIC_TITLE` 이 나옵니다).
> 예전 판이 `MAT_024` 를 기본으로 적었던 것은 틀렸습니다. `MAT_024` 를 쓰려면 명시해야 합니다.

#### `database` 경로 규칙 (2026-09-18 실행 확인)

`model`·`output` 은 [§3.1(a)](#31-yaml-공통-규칙-모든-op) 대로 **YAML 파일이 있는 폴더** 기준입니다.
**`database` 도 이제 같은 규칙을 쓰며**, 여기에 번들 DB 폴백이 한 단계 더 붙습니다. 값을 위에서부터 순서대로 판정합니다.

**표 24-1. matdb `database` 키 해석 순서 — 다섯 갈래와 각 갈래의 결과.**

| # | `database` 값 | 찾는 자리 | 없을 때 |
|---|---|---|---|
| 1 | **키 생략** | 작업 폴더 `materials/material_db.json` → 실행 파일 옆 `materials/` → `<exe>/../materials/` | `[ERROR] … Cannot load database from: materials/material_db.json`, 종료 코드 1 |
| 2 | **절대 경로** (`/`·`\` 시작, `X:` 드라이브) | 적은 자리 그대로 | **번들 폴백 없이** 종료 코드 1 |
| 3 | **상대 경로** (폴더가 붙었든 홑이름이든) | **YAML 폴더 기준** — `cfg/m.yaml` 의 `sub/d.json` → `cfg/sub/d.json` | 4 번으로 |
| 4 | 3 이 빗나갔고 값이 **홑이름**(`/`·`\` 없음) | 같은 **파일 이름**을 1 번의 번들 자리에서 찾는다 | 5 번으로 |
| 5 | 그래도 없음 | — | **3 에서 푼 경로**를 찍고 종료 코드 1 |

- 4 번은 `database: material_db.json` 처럼 **번들 DB 이름만 적던 예전 사용법을 보존**하려고 둔 단계입니다.
  폴백이 일어나면 그 사실을 로그로 남깁니다 — `[WARN] [matdb] '<YAML폴더>/material_db.json' not found - using bundled '<번들경로>'`.
- **폴더가 붙은 상대 경로는 4 번을 거치지 않습니다.** `database: nope/material_db.json` 처럼 오타가 난 경로를
  조용히 다른 DB 로 바꿔치기하지 않고 `[ERROR] [matdb] ERROR: Cannot load database from: <YAML폴더>/nope/material_db.json` 으로 죽습니다.
  예전에는 이 값이 작업 폴더 기준으로 풀려 종종 rc=0 으로 **엉뚱한 DB** 를 읽었습니다.
- **어느 파일을 실제로 읽었는지 항상 로그에 남습니다** — `[matdb] Loaded 525 materials from <실제 경로>`.
  예전 문구는 경로 없는 `… from DB` 였으므로, 이 줄을 정규식으로 긁는 외부 도구가 있다면 손봐야 합니다.
- SIF 안에서는 실행 파일이 `/opt/kooremapper/bin/KooRemapper` 라서 1 번의 `<exe>/../materials/` 가
  `/opt/kooremapper/materials/material_db.json` 으로 걸립니다 — **키를 생략하는 편이 가장 이식성 있습니다**.
- `modelmeta` 의 `material_db` 키는 1·3 번만 있고 **4 번 번들 폴백이 없습니다** — [§43.5](#435-modelmeta--파트별-메타-json-추출) 참조.
- ★**고아 재질 지우기**(2026-12-19) — 어느 `*PART` 묶음(옵션 `*PART_CONTACT` · `*PART_INERTIA` … · 인클루드 포함)이든 쓰는 MID 는 고아로 지우지 않습니다.
  예전엔 제목 표(3b)가 `*PART_CONTACT` 를 건너고 `*PART_INERTIA` 를 제목 없이 읽어, 그 파트만 쓰는 재질을 규칙이 있는 실행에서 지웠습니다(없는 MID 를 가리키는 덱 · 종료 코드 0).
  지운 재질은 처음부터 아무 파트도 쓰지 않던 것까지 `[matdb] 쓰는 파트가 없는 재질 2 개를 지웠다 — MID=…` 한 줄로 말합니다(2026-12-26 — 예전엔 글 없이 지웠습니다). 바꾼 재질이 하나도 없는 실행은 지우지 않습니다.

### 감쇠 프리셋 (`damping_preset`)

`*DAMPING_PART_MASS_SET` 의 α 를 일괄 재조정합니다. **아래 4개 값만** 받으며(대소문자 무시), 그 밖의 값은
`[ERROR] matdb: unsupported damping_preset 'light' (allowed: smartphone_drop, smartphone_drop_aggressive, quasi_static, off)` 와 함께
**종료 코드 1** 입니다. 키를 아예 빼면 검사하지 않습니다(예전 동작 그대로).

**표 24-2. matdb damping_preset 허용값 — 프리셋별 α 스케일·하한과 미매칭 파트 적용 여부.**

| 값 | α 스케일 | α 하한 | 미매칭 파트에도 적용 |
|---|---|---|---|
| `smartphone_drop` | 15 | 150 | O |
| `smartphone_drop_aggressive` | 20 | 300 | O |
| `quasi_static` | 5 | 50 | X |
| `off` | (재조정 없음) | — | — |

`off` 는 프리셋이 아니라 **"감쇠 세기는 그대로 두고 묵은 `*DAMPING_PART_*` 카드만 지우는"** 관용구입니다(재실행 시 중복 방지).
`damping_alpha_scale`·`damping_alpha_floor` 등을 명시하면 프리셋 값을 덮어씁니다.

> **예전 문서의 `light`/`moderate`/`heavy`/`custom` 은 없는 값입니다** — 지금은 종료 코드 1 입니다.
> 이 검증은 단독 `matdb` 와 `assemble` 의 `- type: matdb` 양쪽에 걸립니다.

### 매칭 규칙
- `match`: **재질(`*MAT`)의 제목**에 그 글이 들어 있으면, 이름이나 태그에 그 글이 들어 있는 첫 DB 재질(번호 차례)로 바꿉니다(대소문자 무시). **파트 제목은 보지
  않습니다** — 파트 제목으로 고르려면 `match_part` 를 씁니다. 글롭이 아니라 글자 그대로의 일부라 `steel*` 은 제목 「steel plate」 와 맞지 않습니다(2026-12-23 바로잡음 — 예전 글은 파트
  제목과 견준다고 적었습니다)
- `match` 가 DB 항목의 **이름이나 태그와 글자 그대로 같으면**(대소문자 무시) 제목 있는 재질 **전부**를 그 DB 재질로 바꿉니다 — 태그가 있든
  없든 같습니다. 제목 없는 재질은 MID 가 그 DB 열쇠일 때만입니다(2026-12-05 · 사용자 결정 — 예전엔 태그가 빈 항목만 「전부」 였고 태그가
  있는 항목은 제목이 그 이름 · 태그를 품을 때만이었다). 제목 일부로 고르려면 DB 이름 · 태그와 다른 글(이름의 일부 등)을 씁니다
- `mid` 만: 덱의 그 번호 재질에 DB 의 **같은 번호** 재질을 넣습니다. DB 에 그 번호가 없으면 그대로 둡니다
- `mid` 가 덱에 없는 번호면 그 규칙은 아무것도 바꾸지 않고, 다른 규칙이 맞았어도 `[WARN] [matdb] materials 규칙의 mid: 999 — 덱에 없는 재질 번호다. 그 규칙은 아무것도 바꾸지 않았다`
  한 줄을 냅니다(2026-12-23 — 예전엔 다른 규칙이 하나라도 맞으면 말이 없었습니다). `match_part` 와 `mid` 만 적은 규칙의 `mid` 는 DB 의 번호라 이 경고에 들지 않습니다
- 그 밖에 **아무것도 바꾸지 않은 규칙**도 한 줄로 말합니다 — `[WARN] [matdb] materials 규칙 2 개가 아무것도 바꾸지 않았다: match_part: nope* — 제목이 맞는 파트가 없다 / match: Zirconia — 제목에
  그 글이 있는 재질이 없다`. `target_pid(s)` 가 고르지 않은 재질을 가리키는 `mid` 규칙과, DB 에 없는 번호를 `mid` 로만 적은 규칙도 까닭과 함께 듭니다. 뒤의 규칙이 이긴
  규칙과 남은 재질이 없는 `match: "*"` 는 말하지 않습니다(2026-12-26 — 예전엔 모든 재질이 다른 규칙에 맞으면 말이 없었습니다). 회귀 `test_matdb_mid_and_match.py` P
- `mid` 와 `match` 를 함께(2026-12-23 · 사용자 결정): `mid` 는 **덱의 재질 번호**, `match` 는 **넣을 DB 재질의 이름**입니다 — `mid: 1` · `match: "SUS304"` 는 덱의
  1 번 재질을 DB 의 SUS304 로 바꿉니다. 이름은 DB 의 이름이나 태그와 글자 그대로 같은 것(대소문자 무시)이 먼저이고, 없으면 그 글을 품은 첫 재질(DB 번호
  차례)입니다. 고른 재질은 `[matdb] mid: 1 · match: SUS304 → DB … (MID=…)` 로 말하고, 품은 재질이 여럿이면 몇 개 가운데 첫 것인지도 말합니다 — 다른 것을 원하면
  이름을 끝까지 적으십시오. DB 에 없는 이름이면 종료 코드 1 이고 파일을 쓰지 않습니다. `match_part` 까지 적으면 그 제목이면서 덱의 번호가 `mid` 인 파트에만 듭니다.
  이 전 판은 `mid` 가 있으면 `match` 를 버리고 DB 의 그 번호를 넣었습니다(위 사례의 강판이 DB 1 번 테이프가 됐습니다 · 종료 코드 0). **둘을 같이 적던 설정은
  결과가 달라집니다.** 회귀 `test_matdb_mid_and_match.py`
- `match_part`: `*PART` 제목의 글롭 — 빈칸으로 나눈 토막을 모두 만족하는 제목이거나(`"*E100* *CAM*"`), 적은 글이 제목 그대로면(`"Alu Frame"` · 대소문자 무시 · 2026-12-23 — 예전엔
  빈칸이 든 제목을 그대로 적으면 맞지 않았습니다) 맞습니다. 맞는 파트를 **모두** 새 MID 로 옮깁니다. 제목이 같은 파트가 여럿이어도 모두입니다(2026-12-23 — 예전엔
  그중 덱에서 마지막 파트 하나만 옮겼습니다 · 종료 코드 0). 제목이 빈 파트는 고르지 않고 `[WARN]` 한 줄로 PID 를 말합니다(제목을 적거나
  `target_pid(s)` 로 고르십시오). 회귀 `test_pid_selection.py` C. 함께 적은 `match` 는 넣을 DB 재질의 이름입니다 — DB 에 없는 이름이면 종료 코드 1 이고 파일을 쓰지
  않습니다(2026-12-24 — 예전엔 그 이름을 버리고 제목으로 자동 맞춤했습니다 · 종료 코드 0). 틀의 끝 글자는 제목의 끝과 견줍니다 — `"*A"` 는 「tape A」 도 고릅니다(2026-12-23 — 예전엔 그 글자가 처음
  나온 자리만 보아 고르지 않았습니다). 회귀 `test_matdb_glob_include.py`. 카드 줄이 서른 칸보다 짧은 파트(왼쪽 맞춤 · 쉼표)와 옵션 꼴(`*PART_CONTACT` · `_INERTIA` …)의
  파트도 고릅니다(2026-12-26 — 예전엔 건너뛰고 `No DB match` 라고 했습니다 · 종료 코드 0). 회귀 `test_matdb_part_variants.py` B
- `match_part` 만 적은 규칙(`match: "*"` 를 함께 적은 것도)은 맞는 파트가 쓰던 재질의 제목 · 번호로 DB 재질을 자동으로 맞춥니다. 그 MID 를 고르지 않은 파트 · 층 · 인클루드의 파트도 쓰면
  맞는 파트만 새 MID 로 옮기고, 맞는 파트들만 쓰면 번호를 그대로 둡니다(2026-12-26 — 이 전 판은 나눠 쓰는 재질을 그 자리에서 바꿔 고르지 않은 파트의 재질까지 바뀌었습니다 ·
  종료 코드 0). 새 MID 로 옮기면 옛 MID 의 `*MAT_ADD_*` 는 베끼지 않고 `[WARN]` 으로 말합니다. 회귀 `test_matdb_match_part_only.py`
- MID 를 `&변수` 로 적은 파트도 `*PARAMETER` 의 값으로 그 재질의 파트로 세어 TMID · 열팽창 · 감쇠 카드를 넣습니다(2026-12-26 — 예전엔 말없이 뺐습니다 · 종료 코드 0). 값이 하나로 정해지지
  않는 파트는 `[WARN]` 한 줄로 말하고 고치지 않습니다. 회귀 `test_parameter_mid.py`
- 「모든 파트」 감쇠(`damping_apply_to_all_parts`)는 `*PART +` · `*PART-` 처럼 폭 부호나 `$` 글이 붙은 맨 `*PART` 도 같은 읽기로 셉니다(2026-12-26 — 예전엔 그 블록의 제목이 수로 시작하면 그 수를
  파트로 읽어 없는 PID 의 감쇠 카드를 넣었습니다 · 종료 코드 0). 첫 `*END` 뒤에 적힌 `*PART` 는
  세지 않습니다 — 고른 재질의 감쇠 · 열팽창 카드도 같습니다(2026-12-28). 회귀 `test_matdb_default_damping_parts.py`
- **인클루드 파일의 재질 · 파트는 바꾸지 않습니다** — matdb 는 주 덱의 카드만 고칩니다. `match`(`"*"` 도) · `match_part` 규칙에 맞거나 규칙 없이 모두 바꿀 때 인클루드 파일에 남는 것이 있으면
  `[WARN] [matdb] 인클루드 파일의 재질 2 개(MID 103, 105)는 규칙에 맞지만 그대로 두었다 — …` 한 줄이 그 번호를 댑니다(2026-12-23 — 예전엔 말이 없었습니다 · 종료 코드 0). 함께 바꾸려면
  `flatten_includes: true` 를 주십시오. `mid` 나 `target_pid(s)` 로 고른 것이 인클루드에만 있으면 예전처럼 종료 코드 1 입니다
- 이름 · `mid` · `match_part` 규칙이 한 재질에 여럿 맞으면 **뒤에 적은 것이 이깁니다**
- `match: "*"`(`all` 도 같습니다 · 대소문자 무시): 다른 규칙이 하나도 고르지 않은 재질에만 자동 매칭을 겁니다. 규칙을 적은 차례와 상관없습니다(2026-12-23 · 사용자
  결정). 그 규칙의 `mat_type` · `thermal` 도 그 재질에만 듭니다. `match_part` 나 `mid` 와 함께 적은 `match: "*"` 는 그 파트 · 그 번호의 규칙입니다(`mid` 와 `*` 는 `mid` 만 적은 것과 같습니다).
  예전엔 `*` 도 「뒤에 적은 것이 이긴다」 를 따라, 끝에 적은 `*` 가 앞에서 고른 재질까지 덮었습니다(`match_part` 로 AL7003H 를 준 파트가 AL6061 이
  됐습니다 · 종료 코드 0). `match_part` 와 함께 적은 `all` 도 `*` 입니다(2026-12-26 — 예전엔 이름으로 읽어, 이름에 「all」 이 든 첫 DB 재질(Alloy …)을 넣었습니다 · 종료 코드 0).
  회귀 `test_matdb_wildcard.py`
- 맞춘 재질은 그 MID 의 **구조 재질 정의만** 지우고 새 카드를 넣습니다(2026-11-08 · 공용 재질 훑기 §3.1(h)) — 한 키워드 아래 쌓인 다른
  재질은 둡니다. 예전엔 블록의 첫 카드 MID 가 맞으면 블록째 지워 쌓인 둘째 재질이 사라졌습니다(그 재질을 쓰던 파트가 미정의 재질 · 종료
  코드 0). 쌓인 둘째 재질도 `match` · `mid:` 로 고릅니다(2026-11-22). 넣은 카드 뒤에 DB 의 다음 재질 이름이 적힌 `$` 줄이 따라오지 않습니다(2026-12-26 — 예전엔 넣지
  않은 재질의 이름이 덱에 남았습니다 · 풀이에는 영향이 없습니다). 회귀 `test_matdb_stacked.py`. 칸이 모두 기본값인 빈 줄도 카드이므로 그대로 넣습니다(회귀 `test_matdb_blank_rows.py`)
- 한 벌의 카드 수를 모르는 재질이 한 키워드 아래 쌓여 있어 규칙이 고른 재질을 가르지 못하거나, 옛 재질을 지우면 다른 파트가 쓰는 재질까지 사라지면 종료 코드 1 이고 파일을 쓰지 않습니다.
  글이 말하는 재질을 제 키워드로 떼어 다시 돌리십시오(2026-12-26 — 이 전 판은 말없이 건너뛰거나 함께 지웠습니다 · 종료 코드 0). 회귀 `test_stacked_material_refusal.py`
- **앞 op 이 덧붙인 재질 · 새 파트**(assemble · 2026-12-12 · 사용자 결정 Q2 · 10차 재검토 R2) — 같은 실행의 앞 op(offset · restack 의 층 …)이
  덧붙인 블록의 `*MAT`(제목 있는 층 재질) · 새 파트의 `*PART` 도 주 덱 줄처럼 읽고 바꿉니다. 두 걸음이면 그 블록이 덱의 첫 `*END` 앞에
  있으므로, 그 자리에 블록 줄을 넣은 한 덱으로 제목 · MID 규칙 · `match_part` · 감쇠(`damping_apply_to_all_parts` 의 새 파트 포함) · 열 카드 ·
  고아 재질의 덧붙임 지우기를 그대로 돌리고 줄마다 제 자리(주 덱 · 그 블록)로 되돌립니다. matdb 가 넣는 카드(`*MAT_ADD_THERMAL_EXPANSION` 의
  PID 칸 · 감쇠 `*SET_PART_LIST_TITLE default_damping_pid_N` + `*DAMPING_PART_MASS_SET` · `_STIFFNESS_SET` …)는 합치지 않은 길과 같이 주 덱의 첫
  `*END` 앞에 넣습니다(LONG 덱이면 넓혀서) — 뒤 op(merge · restack 의 PID 옮기기 · 표 12-3 · PIDREF 훑기)이 주 덱 줄을 보기 때문입니다(11차 검토
  D1 · 2026-12-14 — 처음 판은 덧붙인 블록 뒤 새 블록으로 보내, database → matdb `thermal` → merge 한 번에 열팽창 PID 가 「1 2 3」 으로 남았고(두
  걸음 「4 4 3」) 감쇠 세트가 빈 원 PID {1} 을 가리켰으며(두 걸음 {4}) restack 기본의 PIDREF 종료 코드 1 을 비켜 갔습니다). 산출은 앞 산출 덱에
  돌린 것(두 걸음)과 키워드 블록마다 글자가 같고 **블록 차례만** 다를 수 있습니다(덧붙인 블록은 쓰기가 첫 `*END` 앞에 넣어 그 카드 뒤에 온다). 뒤
  op 에게 새 파트의 블록은 여전히 앞 op 이 덧붙인 블록입니다(elform 의 F2-2 · disconnect full 의 PERI 바꿔치기 그대로). 이 전 판은 주 덱 줄만 보아
  그 재질 · 파트를 빼고(J6 의 「이름 그대로 → 제목 재질 전부」 에서도 층 재질이 남았다) 종료 코드 0 이었습니다. 회귀 `test_chain_matdb_added.py`
  (M 10 항 · P 18 칸 — 앞 op database · offset · control × matdb thermal · damping × 뒤 op merge · restack warn · restack 기본).

### 열 재료 삽입 (`thermal: true`)
- `*MAT_THERMAL_ISOTROPIC` + `*MAT_ADD_THERMAL_EXPANSION` 자동 삽입
- TMID 링크 자동 연결
- 덱에 이미 있는 열 재질(`*MAT_THERMAL_*` · 번호 이름 `*MAT_T01`~`*MAT_T18`)은 **재질 블록이 아니다** — 첫 칸이 TMID 다(§11 · 2026-11-08).
  맞춘 MID 와 같은 번호의 열 카드는 이름 꼴이든 번호 이름이든 지운다. 예전엔 번호 이름을 그 MID 의 재질로 읽어 구조 재질 카드로 바꿔
  쓰고(같은 MID 가 둘) `thermal: true` 면 열 카드를 두 벌 넣었다
- `thermal` 이 꺼진 재질은 같은 번호의 열 카드를 **`*PART` TMID 가 가리키면 남긴다**(2026-11-08) — 새 열 카드를 넣지 않으니 지우면 `*PART` TMID 가
  없는 열 재질을 가리킨다(예전 동작). 남긴 열 물성은 바꾸기 전 재질의 것이라 `[matdb] kept thermal card TMID=n` 으로 알린다 — DB 열 물성으로
  바꾸려면 `thermal: true`. 아무 파트도 가리키지 않는 열 카드는 예전처럼 지운다. `thermal: true` 면 그 번호의 열 카드를 DB 열 카드(TMID = MID)로
  바꿔 넣고 그 MID 를 쓰는 파트의 TMID 를 잇는다(회귀 `test_material_id_family.py` E)
- `*PART` TMID 가 가리키는 열 카드는 지우지 않는다 — `thermal: true` 라도 같은 번호의 열 카드를 **다른 MID 의 파트**(이번에 TMID 를 잇지 않는
  파트 — 인클루드의 파트도)가 가리키거나 그 카드가 인클루드 파일에 있으면, 옛 카드를 두고 새 DB 열 카드에 빈 TMID(덱의 열 카드 · `*PART`
  TMID · 맞춘 MID 가운데 가장 큰 것 + 1)를 주고 그 MID 를 쓰는 파트의 TMID 를 그 번호로 잇는다(`[matdb] kept thermal card TMID=n — … 새 열
  카드는 TMID m`). 예전엔 PID 2 가 가리키는 `*MAT_T01 1` 을 MID 1 의 DB 열 카드로 바꿔 넣어 PID 2 의 열 물성이 조용히 바뀌었다(종료 코드 0 ·
  `--strict` 0 · 2026-11-08 적대적 검토 S5). 다른 MID 의 파트가 가리키지 않으면 예전 그대로다(TMID = MID)

---

## 25. contact — 접촉 정의 관리

```
KooRemapper.exe contact <config.yaml>
```

LS-DYNA 모델의 `*CONTACT_*`, `*SET_SEGMENT`, `*SET_PART`, `*SET_NODE` 키워드를 일괄 관리한다.
하나의 YAML 설정으로 분석, 생성, 변환, 수정, 삭제, 자동 감지를 순차 실행할 수 있다.

> **세트를 가리키는 면(2026-10-23)**: `convert`(세그먼트로 바꾸기)·`detect` 의 `skip_existing`(이미 묶인 쌍)·`analyze`
> 목록은 세트를 정본 해석기로 풉니다 — `_ADD`·`_INTERSECT`·`_COLLECT` 를 따라갑니다(규칙은 [§43.5](#435-modelmeta--파트별-메타-json-추출)).
> 못 풀면(`_GENERAL` 등) 바꾸지 않고 까닭을 말합니다. 예전에는 `*SET_PART_ADD` 면을 말없이 건너뛰었고, 그래서 그 세트로
> 이미 묶인 쌍에 `detect` 가 **중복 접촉**을 만들 수 있었습니다.

> **칸 폭과 빈 제목 줄(2026-12-22)**: 접촉 · 세트 카드는 덱의 `*KEYWORD` 선언과 키워드 끝 접미사가 정한 폭으로 읽고 씁니다 — 맨 · `I10=Y` ·
> `%` · `-` 는 10칸, `LONG=Y` · `+` 는 20칸이고, 제 `*KEYWORD` 가 없는 인클루드는 주 덱 폭입니다(Vol_I 2-29 · 2-30). 예전에는 늘 10칸이라
> LONG 덱에서 세트 번호 · SSID 가 0 으로 읽혔고(`analyze` 목록 · modelmeta 의 접촉 연결 · 새로 줄 번호), `modify` · `convert` · `optimize` 는
> 값을 다른 칸에 rc 0 으로 썼으며, assemble `detect` 는 LONG 덱의 파트를 하나도 못 봤습니다. `_TITLE` 세트의 제목 줄은 비어 있어도 제목
> 한 줄입니다 — 예전에는 그 줄을 건너뛰어 SID 줄이 제목, 첫 멤버가 SID 가 됐습니다. `_GENERATE_COLLECT` 의 범위쌍도 범위로 읽습니다.

### 기본 YAML 구조

```yaml
model:  model.k
output: model_contact.k

contacts:
  - action: analyze
    ...
  - action: create
    ...
```

---

### 25.1 analyze — 접촉 분석

모델의 기존 접촉 정의를 리포트한다. 수정 없이 읽기 전용.

```yaml
contacts:
  - action: analyze
```

`contact_index` 번호([0], [1], ...)를 convert/modify/remove에서 참조한다.

끝의 `Coverage` 는 파트마다 어느 접촉의 어느 면에 드는지 적는다. 파트 세트 · 세그먼트 세트 · 절점 세트와 「뺀 파트 세트」(면 종류 6)를 파트로 풀고,
인클루드의 파트와 접촉도 센다(`slave[인클루드의 접촉 12]`). 어느 접촉에도 없는 파트는 `no contact (!)` 다. 파트로 풀지 못한 면 — 덱에 없는 파트, 못
푸는 세트 — 은 표 아래에 `[WARN]` 으로 까닭과 함께 나온다(2026-12-25 — 전엔 세그먼트 세트로 묶인 파트를 `no contact (!)` 로 적었다).

---

### 25.2 create — 접촉 생성

#### 모드 1: Part ID 직접 지정 (SSTYP=3)

```yaml
contacts:
  - action: create
    type: automatic_surface_to_surface
    slave:  { pid: 1 }
    master: { pid: 2 }
    friction: 0.3
    soft: 2
    title: Case_to_Board
```

#### 모드 2: 복수 PID → SET_PART 자동 생성 (SSTYP=2)

```yaml
contacts:
  - action: create
    type: automatic_surface_to_surface
    slave:  { pids: [1, 2, 3] }
    master: { pids: [4, 5] }
```

#### 모드 3: 표면 세그먼트 추출 → SET_SEGMENT (SSTYP=0)

```yaml
contacts:
  - action: create
    type: automatic_surface_to_surface
    slave:  { pid: 1, as_segment: true }
    master: { pid: 2, as_segment: true }
```

`pids` 로 파트를 여럿 적으면 그 파트들의 겉면을 한 세그먼트 세트에 담습니다(2026-12-26 — 이 전 판의 단독 `contact` 는 `as_segment` 를 쓰지 않고 파트 세트를 냈습니다 · 종료
코드 0). 단일 면 형(`automatic_single_surface` 등)도 그 세그먼트 세트를 가리킵니다(2026-12-28 — 이 전 판의 단독 `contact` 는 세그먼트 세트를 지어 놓고 파트 세트를 가리켰습니다 · 종료 코드 0).
회귀 `test_contact_segment_sides.py`.

#### 모드 4: 세그먼트 + facing 필터

```yaml
contacts:
  - action: create
    type: tied_surface_to_surface
    slave:  { pid: 1, as_segment: true, facing: true }
    master: { pid: 2, as_segment: true, facing: true }
    tolerance: 0.05
    normal_angle: 30
```

`facing` 은 양쪽에 `as_segment` 와 함께 적고 파트가 하나씩일 때만 씁니다. 그 밖에 적으면 겉면 전부로 만들고 `[WARN]` 이 그렇게 말합니다(2026-12-26 — 전에는 말이 없었습니다).

#### 모드 5: Single Surface 자기접촉

```yaml
contacts:
  - action: create
    type: automatic_single_surface
    slave:  { pids: [1, 2, 3, 4] }
    soft: 2
```

#### create에서 사용 가능한 type 값


약칭(short name)을 쓰면 전체 키워드로 풀립니다. `assemble` 의 `- type: contact` 도 **같은 표**를 씁니다(2026-09-18 확인).

**표 25-1. contact create 접촉 type 약칭 — YAML type 약칭과 LS-DYNA *CONTACT 키워드.**

| type (YAML 약칭) | LS-DYNA 키워드 |
|---|---|
| `auto` / `automatic` | `*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE` |
| **키 생략** | `*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE` |
| `tied` | `*CONTACT_TIED_SURFACE_TO_SURFACE` |
| `tied_thermal` / `thermal` | `*CONTACT_TIED_SURFACE_TO_SURFACE_THERMAL` |
| `tiebreak` | `*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_TIEBREAK` |
| `mortar` | `*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_MORTAR` |
| `tied_mortar` | `*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_MORTAR_TIED` |
| `single` | `*CONTACT_AUTOMATIC_SINGLE_SURFACE` |
| `eroding` | `*CONTACT_ERODING_SURFACE_TO_SURFACE` |
| `forming` | `*CONTACT_FORMING_SURFACE_TO_SURFACE` |

> 실제로 쓰이는 카드는 `_TITLE` 붙은 형태입니다(`*CONTACT_TIED_SURFACE_TO_SURFACE_TITLE`).

> **약칭은 대소문자를 가리지 않고, `-` 는 `_` 로 바꿔 읽습니다**(2026-09-18 실행 확인) —
> `tied-thermal`·`TIED_THERMAL`·`tied_thermal` 이 모두 `*CONTACT_TIED_SURFACE_TO_SURFACE_THERMAL_TITLE` 로 나옵니다.
> 이 표는 코드에서도 한 곳(`ct_getPreset`)에만 있어 **단독 `contact` 와 `assemble` 의 `- type: contact` 가 같은 결과**를 냅니다.
> 예전에는 `assemble` 쪽에 `tied_thermal`·`thermal`·`tiebreak` 별칭이 없어 같은 YAML 이
> LS-DYNA 에 없는 `*CONTACT_TIED_THERMAL` 로 나갔습니다.

**약칭이 아닌 값**은 그대로 대문자로 바꿔 `*CONTACT_<입력값>` 으로 씁니다.
즉 `automatic_nodes_to_surface`·`automatic_general`·`forming_one_way_surface_to_surface`·`tied_shell_edge_to_surface` 처럼
표에 없는 LS-DYNA 접촉 키워드도 **그대로 통과**합니다(`KooRemapper` 자신이 `cclip` 에서 `automatic_nodes_to_surface` 를 씁니다).

아래 27개 키워드는 KooRemapper 가 내는 카드 구성과 맞는다고 등록해 둔 목록이라 **조용히 통과**합니다.

```
SURFACE_TO_SURFACE                      ONE_WAY_SURFACE_TO_SURFACE
NODES_TO_SURFACE                        SINGLE_SURFACE
AUTOMATIC_SURFACE_TO_SURFACE            AUTOMATIC_SURFACE_TO_SURFACE_MORTAR
AUTOMATIC_SURFACE_TO_SURFACE_TIEBREAK   AUTOMATIC_ONE_WAY_SURFACE_TO_SURFACE
AUTOMATIC_SINGLE_SURFACE                AUTOMATIC_SINGLE_SURFACE_MORTAR
AUTOMATIC_NODES_TO_SURFACE              AUTOMATIC_GENERAL
TIED_SURFACE_TO_SURFACE                 TIED_SURFACE_TO_SURFACE_OFFSET
TIED_SURFACE_TO_SURFACE_FAILURE         AUTOMATIC_SURFACE_TO_SURFACE_MORTAR_TIED
TIED_SURFACE_TO_SURFACE_THERMAL         TIED_NODES_TO_SURFACE
TIED_NODES_TO_SURFACE_OFFSET            TIED_SHELL_EDGE_TO_SURFACE
TIED_SHELL_EDGE_TO_SURFACE_OFFSET       ERODING_SURFACE_TO_SURFACE
ERODING_SINGLE_SURFACE                  ERODING_NODES_TO_SURFACE
FORMING_SURFACE_TO_SURFACE              FORMING_ONE_WAY_SURFACE_TO_SURFACE
FORMING_NODES_TO_SURFACE
```

이 목록에도 없는 값은 **막지 않고 경고만** 합니다(종료 코드 0, 덱은 그대로 생성).

```
[WARN] [contact] create: type 'bogus' is not a known contact keyword — writing *CONTACT_BOGUS as-is
       (LS-DYNA will reject it if the keyword does not exist). Short names: auto, automatic, tied,
       tied_thermal, thermal, tiebreak, mortar, tied_mortar, single, eroding, forming
```

> **필수 카드와 카드 순서(2026-10-23)**: 매뉴얼은 카드를 「정확히 이 순서」로 읽습니다 — ID → MPP 1(→ `&` 로 시작하는 MPP 2)
> → Card 1·2·3 → 형이 요구하는 Card 4 → THRM 1 → ORFR → 선택 카드 A~G. KooRemapper 는 이 순서로 쓰고 읽습니다.
> 같은 카드 자리를 `info` 의 참조 검사 · restack/merge 의 죽은 참조 스캐너 · cnrb2spring 의 지운 세트 검사 · modelmeta 도 씁니다
> (예전엔 넷 다 `_MPP` 의 MPP 1 을 Card 1 로 읽었습니다 — `info` 는 「없는 세트」 거짓 오류, restack/merge 는 죽은 PID 를 가리키는
> `_MPP` 접촉을 놓치거나 MPP 1 줄을 고쳐 썼고, cnrb2spring 은 막아야 할 덱을 rc 0 으로 썼고, modelmeta 는 그 접촉을 「SET_SEGMENT 200 이 덱에 없다」(MPP 1 의 BCKT)로 풀지 못했습니다).
>
> - **AUTOMATIC_…_TIEBREAK** — Card 4(OPTION NFLS SFLS PARAM ERATEN ERATES CT2CN)를 Card 3 바로 뒤에 씁니다. 매뉴얼이 OPTION ·
>   NFLS · SFLS 를 required 로 두므로 `option` 이 없으면 rc=1 이고, 1(영구 고착 · 파손 없음)이 아닌 OPTION 은 `nfls` · `sfls` 도
>   받아야 합니다. 추가 카드가 필요한 OPTION 13/14 · DAMPING ±9/±11 과 `soft: 2`(tiebreak 에 미구현)는 거절합니다.
> - **ERODING_*** — Card 4 를 매뉴얼 기본(ISYM 0 · EROSOP 1 · IADJ 0)으로 씁니다.
> - **_THERMAL** — THRM 1(K FRAD H0 LMIN LMAX **FTOSA** BC_FLG ALGO)을 Card 4 자리 뒤 · 선택 카드 앞에 씁니다. 6번째 칸은 3D 접촉에서
>   FTOSA(마찰열 중 SURFA 쪽 몫, 0 = 0.5)이고 키는 `ftosa`(예전 이름 `chlm` 도 받습니다). 생략하면 0 입니다(예전엔 1.0).
> - 필수 카드를 KooRemapper 가 못 쓰는 형 — `…_TIEBREAK_USER` · `TIEBREAK_NODES/SURFACE_…` · `…_THERMAL_FRICTION` ·
>   `…_ORTHO_FRICTION` · `DRAWBEAD` · `CONSTRAINT_…` · `RIGID_…` · `…_INTERFERENCE` · `COMPOSITE/LUBRICATION` · `…_TIED_WELD` ·
>   `AUTOMATIC_SINGLE_SURFACE_TIED` · `…_CONTRACTION_JOINT` — 은 위 경고와 달리 **rc=1** 로 거절합니다(불완전한 키워드를 내지 않습니다).
>   덱에서 읽을 때 이런 형은 선택 카드 자리를 확정할 수 없어 선택 카드를 읽지도 고치지도 않습니다.
>
> 그 밖의 규칙 — 빈 줄도 카드입니다(빈 선택 카드 = 기본값) · 쉼표가 있는 줄은 자유 형식으로 읽습니다 · 카드 칸 키는 준 것만 쓰고
> 음수도 그대로 씁니다(매뉴얼이 곡선 · 동적 이완 · 접촉 부피 등의 뜻을 둔 값) · 값을 반올림하지 않습니다(예전 `%10.2f` 는 0.125 를
> 0.13 으로 썼습니다) · 숫자로 못 읽는 값은 rc=1 · Card A 의 안 준 칸은 0(= 형의 기본)으로 씁니다 · Card C 의 FLANGL 은 7열 ·
> CID_RCF 는 8열입니다(6열 공란) · `contacts:` 항목의 키 순서는 뜻이 없습니다(`action` 이 첫 키가 아니어도 됩니다 — 예전엔 `- action` 으로
> 시작해야 해서 플랫폼(키를 `type` 부터 씁니다)에서 type 을 준 create 가 늘 「YAML has no contact actions」 였습니다) · 모르는 action ·
> 빠진 action 은 덱을 건드리기 전에 rc=1 입니다(예전엔 경고만 하고 rc 0).

`assemble` 도 같은 문구를 찍습니다. 즉 **오타는 LS-DYNA 가 잡습니다.**

> **`assemble` 의 contact 도 단독 `contact` 와 같은 카드를 씁니다**: 약칭 표가 같고(2026-09-18 — 예전엔 `assemble` 에만
> `tied_thermal`/`thermal`/`tiebreak` 가 없어 `*CONTACT_THERMAL` 이 나갔습니다), Card 3 뒤에 필수 카드가 있는 형 —
> `tied_thermal`/`thermal`(THRM 1) · `tiebreak`/`eroding`(Card 4) — 도 같은 키(`option` · `nfls` · `sfls` · … · `k` · `ftosa` · …)로
> 같은 필수 카드를 같은 규칙으로 씁니다(2026-10-24 — 10-23 엔 rc=1 로 거절했고, 그 전엔 Card 1-3 만 써서 LS-DYNA 가 다음 줄을
> 그 카드로 읽는 덱을 냈습니다). 선택 카드(Card A–G)는 `assemble` 에서 쓰지 않습니다 — 그런 칸은 단독 `contact` 로 주세요.
> `friction` 의 음수도 단독처럼 그대로 적습니다(2026-12-23) — FS −1 은 `*PART_CONTACT` 의 마찰, −2 는 `*DEFINE_FRICTION` 표를 쓰라는 뜻입니다(Vol_I 11-27 · 11-28 ·
> 받는 형은 AUTOMATIC · SINGLE_SURFACE · ERODING_SINGLE_SURFACE 계열). 이 전 판은 −1 을 「안 줌」 으로 써서 음수를 모두 FS 0 으로 적었습니다(마찰 없음 · 종료 코드 0). 표가
> 여럿이면 표 번호를 FD 에 적어야 하는데 `assemble` 은 `fd` 를 받지 않습니다 — 단독 `contact` 로 주세요.
>
> `assemble` 의 contact 항목은 키 순서 · 인라인 `slave: { pid: 1 }` · 블록 `pids:` 목록과 상관없이 같게 읽고, 못 읽는 숫자 ·
> 빠진 slave/master 는 **rc=1** 입니다(단일면 형은 slave 가 없으면 SURFA 0 = 모든 파트 — Vol_I). 2026-10-24 전에는 인라인 꼴 ·
> 블록 목록 · 첫 키가 action/type 이 아닌 항목을 버려 **접촉이 만들어지지 않았는데 rc 0** 이었습니다. 단독 `contact` 도 단일면이
> 아닌 형에 slave · master 가 없으면 rc=1 입니다(예전엔 SSID · MSID 0 인 접촉을 썼습니다).

#### `slave` / `master` 의 `pids` 표기

인라인 목록과 블록 목록 **둘 다** 쓸 수 있고 **같은 덱**이 나옵니다(2026-09-18 확인 — 예전에는 블록 목록이 조용히 무시되어 `*SET_PART` 가 생기지 않았습니다).

```yaml
slave:
  pids: [1, 2]        # 인라인
slave:
  pids:               # 블록 목록 — 위와 같다
    - 1
    - 2
```

---

### 25.3 convert — 접촉 변환

기존 접촉의 SSTYP/MSTYP 방식을 변경한다.

```yaml
contacts:
  - action: convert
    contact_index: 0
    slave_to: segment
    master_to: segment
    facing: true
    tolerance: 0.05
    normal_angle: 30
```

---

### 25.4 modify — 접촉 수정

```yaml
contacts:
  - action: modify
    contact_index: 0
    friction: 0.5
    soft: 2
    depth: 35
    penmax: 0.5
```

---

### 25.5 remove — 접촉 삭제

```yaml
contacts:
  - action: remove
    contact_index: 0
```

---

### 25.6 detect — 접촉 자동 감지

**Spatial Hash Grid** 알고리즘으로 파트 간 맞닿는 영역을 고속 검출한다.

**맞닿은 면만 고른다**(2026-12-26) — 크기가 같은 블록을 맞대면 두 블록의 옆면도 모서리를 나누며 나란히 선다. 같은 쪽을 보면서 서로 겹치지 않는 그런 두 면은 접촉에 넣지 않는다. 이 전 판은
넣었다. 한 요소짜리 정육면체 둘이면 한쪽에 한 면이 아니라 다섯 면을, 3x3x2 요소 블록 둘이면 9 면이 아니라 21 면을 세트에 담았다. 옆면은 상대 파트와 닿지 않는 면이라 접촉의 힘을 바꾸지는 않지만, 요소가 길면
허용치보다 멀리 떨어진 두 블록 사이에도 접촉을 만들었다(간격 0.6 · 허용치 0.1).

- 서로 맞은쪽을 보는 면은 버리지 않는다. 틈이 있거나 기울었거나 메시가 엇갈려도 같다. 큰 판 위의 작은 블록이면 판 쪽에 블록 둘레의 한 줄이 더 든다(전과 같다).
- 셸은 두께가 없는 면이라 끝끼리 맞댄 이음을 전처럼 접촉으로 본다.
- 허용치보다 멀리 떨어진 면은 들지 않고, 단독 명령과 `assemble` 이 같은 면을 고른다(2026-12-28 — 전엔 찾는 칸이 이웃하면 견주었는데, 칸의 크기가 단독은 덱 전체의 평균 · `assemble` 은 두 파트의 평균이라 요소 크기가
  크게 다른 덱에서 두 답이 달랐다. 허용치보다 떨어진 두 파트에 접촉을 만들기도 했다).
- 틈이 허용치와 꼭 같은 면은 닿은 것이다(2026-12-28 — 전엔 좌표를 빼는 반올림에 달렸다. 높이 2.0 과 2.1 에 놓인 두 면은 허용치 0.1 에서 말없이 빠졌고, 겹겹이 쌓은 덱에서 틈이 모두 0.1 인 층 가운데
  일부에만 접촉이 생겼다 · 종료 코드 0). 여유는 좌표의 일곱 자리째다.
- 휜 자리는 예외다. 두 파트가 한 자리라도 허용 안에서 닿았으면, 내려다보아 상대 파트와 겹치고 상대의 어느 면을 넓힌 평면에서 허용 안인 면은 틈이 허용치를 조금 넘어도 담는다. 감긴 층처럼 휜 두
  겉면은 조각마다 틈이 달라, 넘은 조각만 빼면 세그먼트 세트에 구멍이 난다.
- 두 면이 겹친 자리에서 엇갈려 지나가면 꼭짓점이 모두 허용치보다 멀어도 닿은 것이다(2026-12-28 — 전엔 겹쳐 놓인 기운 파트의 큰 면이 말없이 빠졌다).
- 닫힌 셸은 법선이 안쪽을 보아도 같다. 이웃과 감김을 맞춘 겉면의 부피로 어느 쪽이 바깥인지 정한다(2026-12-28 — 전엔 3x3x2 요소 셸 상자 둘 가운데 하나를 뒤집으면 9 면이 아니라 21 면을 담았다). 한 변을
  셋 넘는 면이 나눠 가진 겉면과 다른 겉면 안에 든 겉면은 적힌 감김대로 본다.
- `slave` · `master` 의 `pids` 로 여러 파트를 한쪽에 묶으면 한 몸으로 보고 겉면을 뽑는다. 솔리드 둘이 나눠 가진 면은 안쪽이라 빠지고, 솔리드에 입힌 셸(절점을 나눈다)과 같은 자리에 겹친 셸은 한
  장으로 남는다(2026-12-28 — 전엔 입힌 자리의 면이 솔리드 것도 셸 것도 없어져 그 자리가 접촉에서 빠졌다 · 종료 코드 0).
- `create` 와 `convert` 의 `facing`, `assemble` 의 `contact`, `modelmeta` 의 기하 접촉도 같은 셈이다. 회귀 `test_contact_detect_side_faces.py`.

#### 명시적 PID 지정

```yaml
contacts:
  - action: detect
    slave:  { pid: 1 }
    master: { pid: 2 }
    tolerance: 0.1
    auto_create: true
    contact_type: auto
    friction: 0.20
```

#### 전체 파트 자동 감지

```yaml
contacts:
  - action: detect
    scope: all
    exclude: [rigid, null, air]
    tolerance: 0.1
    auto_create: true
    contact_type: auto
```

#### 키워드 기반 파트 선택

```yaml
contacts:
  - action: detect
    include: [bolt, plate, housing]
    exclude: [rigid]
    tolerance: 0.05
    auto_create: true
    contact_type: tied
```

#### contact_type 프리셋


**표 25-2. contact detect 접촉 type — YAML 값, LS-DYNA 키워드, 용도.**

| YAML 값 | LS-DYNA 키워드 | 용도 |
|---|---|---|
| `auto` | `AUTOMATIC_SURFACE_TO_SURFACE` | 범용 |
| `tied` | `TIED_SURFACE_TO_SURFACE` | 접합 |
| `mortar` | `AUTOMATIC_SURFACE_TO_SURFACE_MORTAR` | 고정밀 |
| `single` | `AUTOMATIC_SINGLE_SURFACE` | 자기접촉 |
| `eroding` | `ERODING_SURFACE_TO_SURFACE` | 요소 파괴 |
| `forming` | `FORMING_SURFACE_TO_SURFACE` | 성형 해석 |

#### detect 옵션


**표 25-3. contact detect 옵션 — 탐지 범위, 포함·제외, 허용치, 법선 각, 자동 생성.**

| 키 | 기본값 | 설명 |
|---|---|---|
| `scope` | — | `all`: 모든 파트 쌍 탐색(함께 적은 `include` 는 쓰지 않고 `[WARN]` 으로 말한다) |
| `include` | — | 대상 파트 이름 키워드 리스트 — 이름에 그 글이 든 파트와 나머지 모든 파트(`exclude` 로 뺀 것 빼고)의 쌍을 찾는다 |
| `exclude` | — | 제외 파트 이름 키워드 리스트. 이것만 적으면 나머지 모든 파트끼리 찾는다(2026-12-23) |
| `tolerance` | `0.1` | 접촉 간격 허용치 |
| `normal_angle` | `45.0` | 법선 방향 허용 각도(°) |
| `auto_create` | `false` | 검출 쌍마다 자동 생성 |
| `skip_existing` | — | `tied`: 묶는 접촉이 이미 있는 쌍을 건너뛴다 · `all`(`true` · `yes` · `on` · `1`): 어떤 접촉이든 이미 있는 쌍을 건너뛴다 · 빈 값(`false` · `no` · `none` · `off` · `0`): 건너뛰지 않는다. 대소문자는 가리지 않고, 다른 값은 종료 코드 1 |
| `subtract_existing` | `false` | 기존 tied 세그먼트 차집합 제외 |

`exclude` 만 적고 `scope` · `include` · `slave` · `master` 를 모두 빼면 `scope: all` 에 `exclude` 를 준 것과 같다 — `assemble` 의 `detect` 와 같은 뜻이다
(2026-12-23). 이 전 판의 단독 명령은 빈 파트 쌍을 견주고 `[WARN]` 한 줄 뒤에 접촉이 없는 덱을 썼다(종료 코드 0). `slave` · `master` 를 짚었으면 전처럼 그
쌍만 본다. `assemble` 의 `detect` 는 2026-12-24 부터 `scope: all` 과 함께 적은 `exclude` 도 뺀다 — 전엔 읽고도 쓰지 않아 뺀 파트의 접촉까지 만들었다
(종료 코드 0). 회귀 `test_contact_detect_exclude.py`.

`assemble` 의 `detect` 는 2026-12-26 부터 파트를 단독 명령과 같게 고른다. `include` 는 고른 파트와 나머지 모든 파트의 쌍이다 — 전엔 고른 파트끼리만 견주어,
하나만 고르면 `Less than 2 parts` 경고 뒤에 접촉이 없는 덱을 썼다(종료 코드 0). `slave` · `master` 의 `pids` 목록도 받는다(전엔 종료 코드 1).

코너 차례를 모르는 2차 솔리드(ELFORM 25 ~ 28)는 겉면을 세지 못한다. `slave` · `master` 나 `include` 로 짚은 파트가 그렇다면 까닭을 말하고 종료 코드 1 이다. 짚지 않고 훑기만 한 파트(`scope: all` ·
`exclude` 만 적은 것 · 짚은 파트와 견줄 나머지)가 그렇다면 그 파트를 빼고 `[WARN]` 으로 말한다(2026-12-26). 회귀 `test_secondorder_surface.py`.

`slave` · `master` 로 두 쪽을 짚으면 그 쌍만 본다. 함께 적은 `scope` · `include` · `exclude` · `skip_existing` · `subtract_existing` 은 쓰지 않고 `[WARN]` 한 줄이 그 키를 말한다
(2026-12-26 — 전엔 `include` 나 `scope: all` 을, `assemble` 은 `exclude` 도 함께 적으면 짚은 쌍을 말없이 버리고 다른 쌍에 접촉을 만들었다 · 종료 코드 0). `scope` · `include` · `exclude` 는 옵션 꼴
파트(`*PART_CONTACT` · `_INERTIA` …)도 고른다(2026-12-26 — 전엔 그 파트가 낀 쌍이 말없이 빠졌다 · 종료 코드 0). 회귀 `test_contact_detect_parts.py`.

`skip_existing` · `subtract_existing` 은 이미 있는 접촉의 두 면을 파트로 풀어 견준다(`analyze` 의 파트별 표와 같은 셈이다).

- 파트 · 파트 세트 · 뺀 파트 세트 · 모든 파트(SURFATYP 5) · 세그먼트 · 셸 · 절점 세트로 건 접촉을 모두 본다. 단일 면 접촉은 그 안의 어느 두 파트도 이미 막힌 쌍이다.
- 같은 목록의 앞 동작이 만든 접촉도 본다(`assemble` 은 앞 단계가 만든 것도). 지우기로 한 접촉과 힘만 재는 `FORCE_TRANSDUCER` 는 치지 않는다.
- 인클루드 안의 접촉과 세트도 본다(2026-12-26 — 이 전 판은 주 덱의 접촉만 보아, 인클루드에서 이미 묶은 쌍에 접촉을 하나 더 만들었다 · 종료 코드 0).
- 파트로 풀지 못한 면이 있거나 읽지 못한 인클루드가 있으면 `[WARN]` 한 줄로 말한다.

2026-12-26 전엔 단일 면 접촉 · 모든 파트 · 셸 · 절점 세트로 건 접촉과 앞 동작이 막 만든 접촉을 없는 것으로 보았고, `skip_existing: true` · `All` 은 아무것도 건너뛰지 않았다. 이미 막힌 쌍에
접촉을 하나 더 만들었다(종료 코드 0). 회귀 `test_contact_skip_existing.py`.

`scope` · `include` · `exclude` 는 `detect` 만 쓴다. 다른 동작(`create` 등)에 적으면 쓰지 않고 `[WARN]` 한 줄로 알린다(2026-12-24 — 전엔 말없이 버려, `create` 에 `exclude` 를
적은 단일 면 접촉이 뺄 파트까지 들고 종료 코드 0 이었다). `create` 는 `slave` · `master` 의 `pid` 나 `pids` 로 파트를 고르고, `convert` · `modify` · `remove` 는
`contact_index` 로 접촉을 고른다. `assemble` 의 `contact` 도 같다. `pids` 에 파트를 둘 이상 적으면 그 파트를 다 든 `*SET_PART_LIST` 로 접촉을 만든다 — `assemble` 은
2026-12-24 부터다(전엔 첫 파트만 쓰고 나머지를 말없이 버렸다 · 종료 코드 0).

파트를 고르는 말이 하나도 없거나 `slave` · `master` 가운데 한쪽만 있으면 종료 코드 1 이고 빠진 쪽을 말한다(2026-12-26 — 전의 단독 명령은 빈 파트 쌍을 견주고 접촉이 없는 덱을
종료 코드 0 으로 썼다). `convert` · `modify` · `remove` 의 `contact_index` 가 없거나 덱에 없는 번호면 종료 코드 1 이고, 덱의 접촉 수와 쓸 수 있는 번호를 말한다. 회귀
`test_error_reason_line.py`.

`subtract_existing` 은 자동 꼴(`scope` · `include` · `exclude`)에서만 쓰인다 — 그 쌍을 묶은 TIED 접촉(파트 · `SET_PART` · `SET_SEGMENT` 쪽)의 세그먼트를
감지한 면에서 빼고 남은 면으로 세트를 만든다. 접촉의 한쪽만 세트로 걸렸으면 그 세트의 면과 그것에 마주 보는 면만 뺀다(2026-12-26 — 전엔 그 파트의 닿은 면을 모두 뺐다). **한쪽이라도 비면 그 쌍은 건너뛴다** — 세트 · 접촉을 쓰지 않고 화면에
`PID a (…) <-> PID b (…): 다 묶여 있어 건너뛴다 — 묶이지 않고 남은 세그먼트 x/y(…)` 한 줄을 낸다(2026-12-03 — 전엔 두 쪽이 다 빌 때만
건너뛰고(그때 말은 `all segments tied, skipped`), 한쪽만 비면 세그먼트 0 개인 `SET_SEGMENT` 와 그것을 가리키는 접촉을 종료 코드 0 으로
썼다). 접촉은 주 덱과 인클루드에서 읽는다(2026-12-26 부터 인클루드도). `assemble` 의 `- type: contact` 도 같은 함수로 같은 뜻이다(2026-12-03 — 전엔 읽기만 하고 버려 면 전체로 만들었다 · 회귀
`test_assemble_contact_subtract.py`).

---

### 25.7 세부 옵션 (Optional Cards A~G)

create, modify, detect(auto_create) 모든 액션에서 동일하게 사용 가능.

#### Card A (소프트닝/깊이)


**표 25-4. contact 세부 옵션 (soft·sofscl·depth·sbopt) — 키와 LS-DYNA 필드.**

| 키 | 필드 | 설명 |
|---|---|---|
| `soft` | SOFT | 소프트 제약 (0/1/2) |
| `sofscl` | SOFSCL | SOFT 스케일 |
| `depth` | DEPTH | 검색 깊이 (0~45) |
| `sbopt` | SBOPT | 세그먼트 기반 옵션 |

#### Card B (두께)


**표 25-5. contact 세부 옵션 (penmax·thkopt·shlthk) — 키와 LS-DYNA 필드.**

| 키 | 필드 | 설명 |
|---|---|---|
| `penmax` | PENMAX | 최대 관통량 |
| `thkopt` | THKOPT | 두께 옵션 |
| `shlthk` | SHLTHK | 셸 두께 고려 |

#### Card C (간격/에지)


**표 25-6. contact 세부 옵션 (igap·ignore) — 키와 LS-DYNA 필드.**

| 키 | 필드 | 설명 |
|---|---|---|
| `igap` | IGAP | 간격 처리 |
| `ignore` | IGNORE | 관통 무시 |

> **카드 의존성**: Card G를 지정하면 A~F가 자동 포함 (LS-DYNA 고정폭 카드 순서 요구).


**겉면 열쇠**(2026-12-19 · 사용자 결정 「계속 모두 고친다」) — 솔리드 파트의 겉면을 셀 때 맞닿은 두 사면체(· 사면체와 쐐기)의 같은 삼각 면을 이제 한 면으로
봅니다 — 이 전 판은 그 안쪽 면을 겉면으로 두 번 세어 contact 의 `as_segment` 세그먼트 세트(contact 명령과 assemble 의 contact 모두)에 안쪽 면이 들었습니다(종료 코드 0). 사면체 메시일수록 크다 — 저장소의 `examples/mesh/tetramesh.k` 는 겉면 15122 에
안쪽 면 23889 가 겉면으로 더 세어졌습니다. 육면체끼리 · 육면체와 쐐기의 사변형 면은 예전에도 맞았습니다. §46.7 · 회귀 `test_surface_face_key.py`.

---

## 26. load — 하중 적용

### 용도
LS-DYNA 모델에 하중 키워드를 일괄 삽입합니다.

### 사용법

```bash
KooRemapper.exe load <config.yaml>
```

### YAML 형식

파트의 **면을 선택**해 압력/힘 하중을 부여합니다. `*LOAD_SEGMENT_SET`, `*DEFINE_CURVE`, `*SET_SEGMENT` 키워드를 삽입합니다.

```yaml
model: mesh.k
output: mesh_loaded.k
loads:
  - part: 10
    mode: pressure          # pressure | normal_pressure | force  (gravity 는 없다)
    value: 1.0              # 압력 [MPa], force 모드는 총 힘 [N]
    direction: [0, 0, 1]    # 면을 고르는 방향 — 바깥 법선이 이쪽을 향하는 면(normal_pressure 외 필수)
    select: direction       # direction | tied | set  (all 은 없다)
    angle: 45.0             # 면 선택 각도 허용치(°)
    curve:                  # 선택. 시간-하중 곡선 → *DEFINE_CURVE
      - [0.0, 0.0]
      - [0.001, 1.0]
      - [0.01, 1.0]
```

### 파라미터


**표 26-1. load 파라미터 — 대상 파트, 하중 유형·크기·방향, 면 선택, 시간 곡선.**

| 파라미터 | 설명 |
|----------|------|
| `part` | 하중 대상 파트 ID |
| `mode` | 하중 유형 — `pressure`(값을 압력으로) / `normal_pressure`(방향 없이 노출면 전체에 법선 압력) / `force`(총 힘 [N] 을 투영면적으로 나눠 압력화) |
| `value` | 하중 크기 — `pressure`/`normal_pressure` 는 [MPa], `force` 는 총 힘 [N] |
| `direction` | 면을 고르는 방향 벡터 `[x, y, z]` (`normal_pressure` 외 필수) — 솔리드는 바깥 법선이 이쪽을 향하는 면만 고른다(아래). 괄호 목록 꼴로 수 셋이 아니면(`z` · `[0, 1]` · `[]` …) 종료 코드 1(2026-12-13 · [§3.1 (t)](#t-수-칸은-값-전체가-수--정수-칸은-정수-전체-2026-12-12--사용자-결정-q3)) |
| `select` | 면 선택 방식 — `direction`(바깥 법선이 방향벡터와 `angle` 안인 면, 기본) / `tied`(그 파트가 든 tied 접촉의 면 가운데 그 파트 쪽만, 모델에 해당 파트의 `*CONTACT_TIED…` 가 없으면 경고 후 파트 표면에서 고름 · 접촉 하나를 고르려면 `contact_id`) / `set`(기존 `*SET_SEGMENT`, `set_id` 필수) |
| `angle` | 면 선택 각도 허용치(°) |
| `curve` | 선택. `[[t, f], ...]` 시간-하중 곡선 — 항목마다 `[t, f]`(수 둘). 그 밖의 꼴은 종료 코드 1(2026-12-13 · [§3.1 (t)](#t-수-칸은-값-전체가-수--정수-칸은-정수-전체-2026-12-12--사용자-결정-q3)) |

> **새 곡선 번호(2026-12-23)** — 덱과 인클루드의 곡선 · 표 · 함수 가운데 가장 큰 번호 다음을 씁니다. LS-DYNA 는 `*DEFINE_CURVE` · `*DEFINE_TABLE` ·
> `*DEFINE_FUNCTION` 이 번호를 나눠 씁니다(Vol_I 17-98 · 17-116). 이 전 판은 곡선만 세어, 표 8 번이 있는 덱에 곡선 8 번을 냈습니다(종료 코드 0).
> 새 곡선을 내는 자리 — `load` · `matswap`(번들의 곡선) · `squeeze`(swelling 의 온도 곡선) · `assemble` 의 battery — 가 모두 같은 규칙이고, `cnrb2spring` 과
> `place_fragment` 는 쓸 번호가 덱의 것과 겹치지 않는지 같은 목록으로 봅니다. `cnrb2spring` 은 겹치면 종료 코드 1 입니다. 회귀 `test_curve_title_ids.py`.
> - **매개변수로 적은 번호**(`&LC1`)도 `*PARAMETER` 의 값으로 셉니다(2026-12-26 — 예전에는 세지 않아 `&LC1` 이 1 인 덱에 곡선 1 번을 또 냈습니다 · 종료 코드 0). 식(`<LC1+1>`)도
>   셈한 값으로 셉니다(2026-12-28 — 이 전 판은 세지도 말하지도 않았습니다). 값을 읽지 못한 매개변수나 식이 있으면 새 번호를 그대로 내되 `[WARN]` 한 줄로 그 이름과 새 곡선 번호를 말합니다.
> - **`*DEFINE_TABLE_MATRIX`** 는 표 번호 뒤의 곡선 번호를 스스로 씁니다(Vol_I 17-443 — 표 1000 의 4 행 5 열 행렬은 곡선 1001 ~ 1004). 그 번호도 피합니다(2026-12-26 — 예전에는 1001 을
>   냈습니다 · 종료 코드 0).
> - **`*DEFINE_TABLE_COMPACT`** 도 표와 곡선을 스스로 짓지만 매뉴얼이 그 번호를 말하지 않습니다(Vol_I 17-440 비고 1). 세지 못하므로 새 곡선을 낼 때 `[WARN]` 한 줄로 말합니다
>   (2026-12-26 — 예전에는 말이 없었습니다). `place_fragment` 도 곡선을 가져오는 조각이면 같습니다.

> **`select: tied` 가 고르는 면(2026-12-22)** — 접촉과 세트를 `contact` op 과 같은 정본으로 읽습니다(`_MPP` · `_ID` · `_TITLE` · LONG · 키워드 끝
> `+` `-` `%` · 콤마).
> - 그 파트가 파트(SURFATYP 3) · 파트 세트(2) · 전체(5)로 걸린 쪽이면 파트의 겉면, 세그먼트 세트(0)면 두 세트의 면 가운데 그 파트의 것입니다. 세그먼트 세트로 걸린
>   접촉은 제목의 `PID<번호>` 로 파트를 찾습니다(번호 전체가 맞아야 합니다 — `PID1` 은 `PID10` 이 아닙니다).
> - `contact_id` 는 `*CONTACT…_ID` 카드의 CID 입니다. 그 CID 가 없으면 덱에서 몇째 `*CONTACT` 인가로 읽습니다(ID 카드가 없는 덱). 없는 번호 ·
>   tied 가 아닌 접촉 · 면을 하나도 못 고르는 접촉은 종료 코드 1 과 까닭이고 덱을 쓰지 않습니다.
> - 예전엔 카드를 늘 10 칸으로 잘라, `_MPP` · 파트 세트 · LONG · `+` · 콤마 접촉에서 면 0 개인 `*SET_SEGMENT` 를 종료 코드 0 으로 냈고(하중 없는
>   덱), `contact_id` 의 CID 도 차례로만 읽었습니다. 회귀 `test_load_tied_select.py`.
> - **제 파트 쪽만(2026-12-23 · 사용자 결정)** — 예전엔 세그먼트 세트로 걸린 접촉이면 두 세트의 면에 모두 하중을 걸었습니다. 맞붙은 두 파트를 서로
>   반대로 눌러, 압력 10 의 합이 0 이었습니다. 지금은 `part` 로 적은 파트의 면에만 걸어 합이 -10 입니다. `force` 도 그 파트의 넓이로만 나눕니다.
>   같은 면이 두 세트 · 두 접촉에 있어도 한 번만 겁니다. 두 세트에 그 파트의 면이 없거나 `direction` 에 맞는 면이 다른 파트 쪽에만 있으면 종료
>   코드 1 과 까닭이고 덱을 쓰지 않습니다. 파트 번호로 만든 접촉은 전부터 이렇게 동작했습니다.
> - **압력의 부호는 바깥 법선으로 정합니다(2026-12-23)** — 접촉의 세그먼트는 어느 쪽으로 감아 적어도 되므로, 솔리드 · 두께 셸의 면은 바깥 법선이 되게 절점 차례를
>   맞춰 냅니다. 양의 압력은 언제나 그 면을 안쪽으로 누릅니다. 이 전 판은 접촉의 감김을 그대로 옮겨, 안쪽으로 감은 면에서는 당기는 하중이 됐습니다(압력 10 의
>   합이 +10). 셸은 어느 쪽이 바깥인지 정할 수 없어 적힌 감김 그대로입니다. 접촉의 세트는 고치지 않습니다.

> **`direction` 은 적은 방향의 면만 고릅니다(2026-12-23 · 사용자 결정)** — 솔리드는 바깥 법선이 `direction` 과 `angle` 안에 드는 면만 고릅니다.
> `[0, 0, 1]` 은 윗면이고 `[0, 0, -1]` 은 아랫면입니다. `load` · `boundary` · `rbe` 가 모두 같습니다.
> - 바깥은 요소의 중심에서 면을 향하는 쪽입니다. 요소의 절점 차례와 상관이 없습니다. 두께 셸(`*ELEMENT_TSHELL`)도 위 · 아래 · 옆면이 있는 닫힌 몸이라 솔리드와
>   같습니다. 셸(`*ELEMENT_SHELL`)은 요소 감김에 따라 법선이 뒤집힐 수 있어 전처럼 법선의 양쪽을 봅니다. 솔리드와 셸이 섞인 파트는 면마다 제 규칙을 따릅니다.
> - `load` 의 `direction` 은 누르는 방향이 아니라 면을 고르는 방향입니다. 솔리드 · 두께 셸에서 양의 압력은 고른 면을 안쪽으로, 곧 `direction` 의 반대쪽으로
>   누릅니다.
> - **셸은 `direction` 이 아니라 요소의 감김을 따라 눌립니다.** 양의 압력은 셸의 법선(N1 → N2 → N3 의 오른손 방향)의 반대쪽으로 누릅니다. 감김이 뒤집힌
>   셸은 `direction` 쪽으로 눌립니다. 한 파트에 감김이 섞여 있으면 압력이 서로 지워집니다. 하중을 걸기 전에 셸의 법선을 한쪽으로 맞추십시오.
> - 맞는 면이 없으면 종료 코드 1 이고 덱을 쓰지 않습니다. 까닭에 겉면의 수 · 방향 · 각과, 반대 방향에 있는 면의 수를 적습니다(부호를 거꾸로 적은 때를
>   알아보게). 겉면이 없는 파트(보만 있는 파트)도 같습니다.
> - `select: tied` 에 `direction` 을 함께 적으면 접촉의 면도 같은 규칙으로 거릅니다.
> - 이 전 판은 마주 보는 두 면을 함께 골랐습니다. 그래서 압력은 합이 0 이었고, `force` 는 두 면의 넓이로 나눠 한 면에 절반만 걸렸고, `boundary` · `rbe` 는
>   반대쪽 면의 절점까지 묶었습니다. 맞는 면이 없으면 경고 한 줄 뒤 하중 없는 덱을 종료 코드 0 으로 냈습니다. 이 기능을 쓰던 설정은 결과가
>   달라집니다. 회귀 `test_direction_outward.py`.

> **허용값 (2026-09-18 실행 확인)**
> - `mode` 는 **`pressure` / `normal_pressure` / `force`** 셋뿐입니다. **`gravity` 는 없습니다** —
>   `[ERROR] [load] loads[0]: unsupported mode 'gravity' (allowed: pressure, force, normal_pressure)` 로 종료 코드 1 입니다.
>   중력 하중이 필요하면 `*LOAD_BODY_*` 를 직접 덱에 넣으세요.
> - `select` 는 **`direction` / `tied` / `set`** 셋뿐입니다. **`all` 은 없습니다**(종료 코드 1).
>   `boundary`·`rbe` 의 `select` 와 허용값이 다르니 주의하세요([§27](#27-boundary--경계-조건-적용)·[§28](#28-rbe--rbe-구속-조건)).
> - **항목의 키는 어느 줄에 두어도 같게 읽습니다**(2026-12-13 · 10차 고침 N3) — 대시 줄(`- direction: [0, 0, 1]`)에 둔 키도 하위 줄과 같은
>   처리로 넘깁니다(load · boundary · rbe 단독과 assemble 의 `type: load` · `boundary` · `rbe` 모두). 예전엔 대시 줄에서 몇 키만 읽어(assemble
>   load 는 part · mode · value · select, 단독 load 는 direction · curve 를 뺀 일곱, boundary 는 part · dof · select, rbe 는 part · select ·
>   type · mode) 첫 줄에 둔 `direction` · `curve` · `angle` … 을 **말없이 버렸습니다** — boundary 는 방향 영벡터로 면을 골랐습니다(상자 판에서
>   절점 282 — 올바른 산출은 242 · 종료 코드 0). 회귀 `test_list_item_dash_keys.py`(키마다 첫 줄로 돌려도 산출이 바이트 같다).
>
> **v1.8.0 정정**: 구버전이 보이던 `type`/`nid`/`pid`/`dof`/`lcid` 노드·파트 ID 직접지정 스키마 대신, v1.8.0 은 위 `part`/`mode`/`select`/`direction`/`angle` **면-선택 스키마**를 씁니다(help·`examples/load`).

> **주 덱에 없는 대상 절점(2026-12-19 · 검토 결정 Q5 · Q4)**: 대상 파트(이름으로 고른 항목이 있으면 모든 파트) 요소의 절점이 주 덱에 없으면
> `` load: PID p 의 요소가 가리키는 절점 N 개가 주 덱에 없다(첫째 절점 n — 인클루드 「f」 안) — 주 덱 절점으로 면 · 절점을 고르므로 그 파트를
> 다룰 수 없다 … `` 와 종료 코드 1 · 출력 없음, 그 절점이 주 덱과 인클루드에 겹치면 §39 의 겹친 번호 글로 종료 코드 1 입니다. 예전엔 인클루드
> 절점의 면을 빠뜨리거나 0 개를 적용하고 종료 코드 0 이었습니다. `flatten_includes: true` 로 펼치면 지나갑니다.

> **주 덱과 인클루드에 요소가 나뉜 파트(2026-12-23)**: 같은 PID 의 요소가 두 쪽에 있으면 인클루드 쪽 요소도 읽어 파트 전체의 겉면을 정하고,
> `[INFO]` 한 줄이 두 쪽의 요소 수와 파일을 말합니다. 고친 카드는 예전처럼 주 덱에만 씁니다. 이 전 판은 주 덱 쪽 요소만 보아
> 파트 안쪽 이음매에 하중을 걸거나 힘을 좁은 넓이로 나눴다(종료 코드 0). 인클루드가 주 덱과 다른 칸 폭이거나 두 쪽에 같은 요소 번호가 있으면 종료 코드 1 이고 산출을 쓰지
> 않습니다. 회귀 `test_split_part_faces.py`.

**겉면 열쇠**(2026-12-19 · 사용자 결정 「계속 모두 고친다」) — 솔리드 파트의 겉면을 셀 때 맞닿은 두 사면체(· 사면체와 쐐기)의 같은 삼각 면을 이제 한 면으로
봅니다 — 이 전 판은 그 안쪽 면을 겉면으로 두 번 세어 압력 세그먼트가 안쪽 면에도 걸렸습니다(종료 코드 0). 사면체 메시일수록 크다 — 저장소의 `examples/mesh/tetramesh.k` 는 겉면 15122 에
안쪽 면 23889 가 겉면으로 더 세어졌습니다. 육면체끼리 · 육면체와 쐐기의 사변형 면은 예전에도 맞았습니다. §46.7 · 회귀 `test_surface_face_key.py`.

---

## 27. boundary — 경계 조건 적용

### 용도
LS-DYNA 모델에 경계 조건(구속/변위) 키워드를 삽입합니다.

### 사용법

```bash
KooRemapper.exe boundary <config.yaml>
```

### YAML 형식

파트의 **면을 선택**해 자유도 구속(SPC)을 부여합니다.
삽입되는 키워드는 **`*SET_NODE_LIST_TITLE` + `*BOUNDARY_SPC_SET`** 입니다(확인).

```yaml
model: mesh.k
output: mesh_bc.k
boundaries:
  - part: 9
    dof: all                 # all | x | y | z | xy | xz | yz | xyz | rx | ry | rz | custom
    direction: [0, 0, -1]    # 바깥 법선이 이쪽을 향하는 면 (select: direction 일 때만 의미가 있다)
    select: direction        # direction | all | set
    set_id: 100              # select: set 일 때 필수 (기존 *SET_NODE)
    angle: 45.0              # 면 선택 각도 허용치(°)
```

> **`*RIGIDWALL` 은 나오지 않습니다.** 소스에는 강체벽을 쓰는 코드가 없고 실제 출력 덱에도
> `*RIGIDWALL` 이 0건입니다. 노드 구속도 `*BOUNDARY_SPC_NODE` 가 아니라
> **노드 세트 + `*BOUNDARY_SPC_SET`** 으로 나갑니다. 바이너리 help 도 이제
> `Inserts *SET_NODE_LIST + *BOUNDARY_SPC_SET keywords.` 로 찍고 한 줄 요약도 `파트 면을 골라 SPC 구속`
> 입니다(예전 판은 `*BOUNDARY_SPC_NODE, *RIGIDWALL_PLANAR` 를 약속했습니다).
> 강체벽이 필요하면 `*RIGIDWALL_PLANAR` 를 직접 덱에 넣으세요.

### 파라미터


**표 27-1. boundary 파라미터 — 대상 파트, 구속 자유도, 면 선택.**

| 파라미터 | 설명 |
|----------|------|
| `part` | 경계 대상 파트 ID |
| `dof` | 구속 자유도 — `all`(6 DOF 전체) / `x`·`y`·`z`(단일 병진) / `xy`·`xz`·`yz`·`xyz`(다중 병진 — 글자 차례는 상관없다, `zx` = `xz`) / `rx`·`ry`·`rz`(단일 회전) / `custom`(`dofx` ~ `dofrz` 를 1 · 0 으로). 그 밖의 낱말은 종료 코드 1 · 출력 없음(2026-12-23 — 예전에는 모르는 낱말이 여섯 자유도를 모두 고정했습니다) |
| `dofx` ~ `dofrz` | 자유도마다 1(고정) · 0(자유). 그 밖의 수(5 · -1 …)는 종료 코드 1 · 출력 없음입니다(2026-12-26 — 예전에는 그대로 `*BOUNDARY_SPC_SET` 칸에 적었습니다 · Vol_I 의 그 칸은 고정이면 1 입니다). `dof` 를 적지 않고 이 칸만 적으면 적은 대로만 고정합니다(`dof: custom` 과 같다 · 2026-12-23 — 예전에는 칸을 버리고 여섯을 모두 고정했습니다). `dof` 도 칸도 없으면 `all` 입니다. `dof: xyz` 처럼 다른 낱말과 어긋나는 칸은 쓰지 않고 `[WARN]` 한 줄로 말하며, 고정하는 자유도가 하나도 없어도 `[WARN]` 입니다 |
| `direction` | 면 선택 방향 벡터 (`select: direction` 에서만 쓰임) — 솔리드는 바깥 법선이 이쪽을 향하는 면만 · 맞는 면이 없으면 종료 코드 1(2026-12-23 · [§26](#26-load--하중-적용)). 괄호 목록 꼴로 수 셋이 아니면 종료 코드 1(2026-12-13 · [§3.1 (t)](#t-수-칸은-값-전체가-수--정수-칸은-정수-전체-2026-12-12--사용자-결정-q3)) |
| `select` | `direction`(방향 면) / `all`(파트 노출면 전체) / `set`(기존 `*SET_NODE`, `set_id` 필수) |
| `angle` | 면 선택 각도 허용치(°) |

> **허용값 (2026-09-18 실행 확인)**
> - `select` 는 **`direction` / `all` / `set`** 셋입니다. 오타는
>   `[ERROR] boundary: boundaries[0]: unsupported select 'bogus' (allowed: direction, all, set)` 와 함께 **종료 코드 1, 출력 파일 없음** 입니다
>   (예전에는 조용히 `direction` 으로 떨어졌습니다).
> - **`select: all` 에 `direction` 키가 같이 있으면 `direction` 을 무시하고 파트 노출면 전체를 잡습니다.**
>   예전에는 이 조합에서 방향 필터가 걸렸으니, `all` 로 적어 둔 기존 YAML 은 구속 노드 수가 달라질 수 있습니다
>   (예: 20×10×2 박스 PID 1 → `direction` 66 노드 vs `all` 162 노드 — 2026-12-23 전에는 반대쪽 면까지 골라 132 노드였습니다).
> - **`boundary` 와 `rbe` 의 `select` 허용값이 다릅니다** — `boundary` 는 `direction|all|set`, `rbe` 는 `direction|all`(`set` 없음),
>   `load` 는 `direction|tied|set`(`all` 없음). 바이너리의 `boundary` help 가 아직 `# direction | all` 만 찍는 것은 낡은 표기입니다.
> - 단독 명령의 `boundaries` 가 없거나 비면 종료 코드 1 입니다(`load` 와 같다 · 2026-12-23 — 예전에는 덱을 그대로 쓰고 종료 코드 0 이었습니다).
>   `assemble` 의 `load` · `boundary` · `rbe` · `contact` 단계도 제 목록(`loads` · `boundaries` · `rbe` · `actions`)이 없거나 비면 종료 코드 1 · 출력 없음입니다(2026-12-26 —
>   예전에는 그 단계를 말없이 지나가 하중 · 구속 · 접촉이 없는 덱을 종료 코드 0 으로 냈습니다).
> - 항목의 키는 어느 줄에 두어도 같게 읽습니다 — 대시 줄의 `direction` · `angle` · `set_id` · `dofx` … 도(2026-12-13 · [§26](#26-load--하중-적용) 의 N3).
>
> **v1.8.0 정정**: 구버전이 보이던 `type: spc/prescribed_motion` + `nid` + `dofx~dofrz` 노드 ID 직접지정 스키마 대신, v1.8.0 은 위 `part`/`dof`/`select`/`direction` **면-선택 스키마**를 씁니다(help·`examples/boundary`). `dof` 목록은 표 27-1 입니다.

> **주 덱에 없는 대상 절점(2026-12-19 · 검토 결정 Q5 · Q4)**: 대상 파트(이름으로 고른 항목이 있으면 모든 파트) 요소의 절점이 주 덱에 없으면
> `` boundary: PID p 의 요소가 가리키는 절점 N 개가 주 덱에 없다(첫째 절점 n — 인클루드 「f」 안) — 주 덱 절점으로 면 · 절점을 고르므로 그 파트를
> 다룰 수 없다 … `` 와 종료 코드 1 · 출력 없음, 그 절점이 주 덱과 인클루드에 겹치면 §39 의 겹친 번호 글로 종료 코드 1 입니다. 예전엔 인클루드
> 절점의 면을 빠뜨리거나 0 개를 적용하고 종료 코드 0 이었습니다. `flatten_includes: true` 로 펼치면 지나갑니다.

> **주 덱과 인클루드에 요소가 나뉜 파트(2026-12-23)**: 같은 PID 의 요소가 두 쪽에 있으면 인클루드 쪽 요소도 읽어 파트 전체의 겉면을 정하고,
> `[INFO]` 한 줄이 두 쪽의 요소 수와 파일을 말합니다. 고친 카드는 예전처럼 주 덱에만 씁니다. 이 전 판은 주 덱 쪽 요소만 보아
> 파트 안쪽 이음매의 절점을 구속했다(종료 코드 0). 인클루드가 주 덱과 다른 칸 폭이거나 두 쪽에 같은 요소 번호가 있으면 종료 코드 1 이고 산출을 쓰지
> 않습니다. 회귀 `test_split_part_faces.py`.

### 2차 요소 면의 중간절점도 SPC 세트에 (2026-12-19 · 사용자 결정 D1)

고른 면이 2차 요소(20 절점 육면체 · 10 절점 사면체 · 8 · 6 절점 셸 — 덱의 2차 카드든 같은 실행의 앞 op 이 올린 요소든)의 면이면 그 면 모서리의 중간절점도
SPC 세트에 넣습니다 — 글에 `nodes=N (2차 중간절점 M 포함)`. 앞 산출을 다음 덱으로 돌린 두 걸음과 같습니다. 27 · 64 절점처럼 모서리 절점이 하나가
아닌 꼴은 넣지 않습니다. 이 전 판은 코너만 넣어 2차 덱의 고정 면 중간절점이 풀렸습니다(종료 코드 0). 회귀 `test_new_node_refs.py` K-12 ·
`test_chain_more_ops.py` S-8.

**겉면 열쇠**(2026-12-19 · 사용자 결정 「계속 모두 고친다」) — 솔리드 파트의 겉면을 셀 때 맞닿은 두 사면체(· 사면체와 쐐기)의 같은 삼각 면을 이제 한 면으로
봅니다 — 이 전 판은 그 안쪽 면을 겉면으로 두 번 세어 방향 고르기가 안쪽 면을 골랐습니다(두 사면체 덱 -z 45° 에 안쪽 면 1-2-3 의 절점)(종료 코드 0). 사면체 메시일수록 크다 — 저장소의 `examples/mesh/tetramesh.k` 는 겉면 15122 에
안쪽 면 23889 가 겉면으로 더 세어졌습니다. 육면체끼리 · 육면체와 쐐기의 사변형 면은 예전에도 맞았습니다. §46.7 · 회귀 `test_surface_face_key.py`.

---

## 28. rbe — RBE 구속 조건

### 용도
RBE2(강체 연결) 또는 RBE3(분산 하중) 구속 조건을 삽입합니다.

### 사용법

```bash
KooRemapper.exe rbe <config.yaml>
```

### YAML 형식

파트의 **면을 선택**해 RBE2/RBE3 강체 요소 구속을 만듭니다. RBE2 는 `*CONSTRAINED_NODAL_RIGID_BODY`, RBE3 는 `*CONSTRAINED_INTERPOLATION` 을 삽입합니다.

```yaml
model: mesh.k
output: mesh_rbe.k
rbe:
  - part: 9
    select: direction        # direction | all
    direction: [0, 0, -1]    # 바깥 법선이 이쪽을 향하는 면
    angle: 45.0              # 면 선택 각도 허용치(°)
    type: rbe3               # rbe2 | rbe3
    mode: spider             # spider (centroid 마스터 노드 1개) | face (면마다 centroid)
```

### 파라미터


**표 28-1. rbe 파라미터 — 대상 파트, 면 선택, RBE 유형·모드.**

| 파라미터 | 설명 |
|----------|------|
| `part` | 대상 파트 ID |
| `select` | `direction`(방향 면) / `all`(파트 노출면 전체) — **`set` 은 없습니다** |
| `direction` | 면 선택 방향 벡터 — 솔리드는 바깥 법선이 이쪽을 향하는 면만 · 맞는 면이 없으면 종료 코드 1(2026-12-23 · [§26](#26-load--하중-적용)). 괄호 목록 꼴로 수 셋이 아니면 종료 코드 1(2026-12-13 · [§3.1 (t)](#t-수-칸은-값-전체가-수--정수-칸은-정수-전체-2026-12-12--사용자-결정-q3)) |
| `angle` | 면 선택 각도 허용치(°) |
| `type` | `rbe2`(강체: 슬레이브가 마스터와 정확히 동일 이동) / `rbe3`(보간: 마스터 이동이 슬레이브 가중 평균). 그 밖의 낱말은 종료 코드 1 · 출력 없음(2026-12-23 — 예전에는 `RBE3` 같은 낱말도 모두 `rbe2` 로 묶었습니다) |
| `mode` | `spider`(centroid 마스터 노드 1개) / `face`(면마다 centroid 노드) |

> **허용값 (2026-09-18 실행 확인)**: `select` 는 **`direction` / `all`** 둘뿐입니다.
> `select: set` 이나 오타는 `[ERROR] rbe: constraints[0]: unsupported select 'set' (allowed: direction, all)` 와 함께
> **종료 코드 1** 입니다(예전에는 조용히 `all` 로 떨어져 면 전체를 잡았습니다).
> **`boundary` 에는 `set` 이 있고 `rbe` 에는 없습니다** — 두 op 의 help 가 오랫동안 같은 `direction | all` 을 찍어 혼동을 키웠으니 주의하세요.
> 이 검증은 단독 `rbe` 와 `assemble` 양쪽에 걸립니다.
> `rbe:` 목록이 없거나 비면 종료 코드 1 입니다(`load` 와 같다 · 단독 명령은 2026-12-23, `assemble` 안에서는 2026-12-26 부터 — 예전에는 덱을 그대로 쓰고 종료 코드 0 이었습니다).
> 항목의 키는 어느 줄에 두어도 같게 읽습니다 — 대시 줄의 `direction` · `angle` 도(2026-12-13 · [§26](#26-load--하중-적용) 의 N3).
>
> **v1.8.0 정정**: 구버전이 보이던 `type: rbe2/rbe3` + `master_nid`/`slave_nids`/`dof`/`weights` 노드 ID 직접지정 스키마 대신, v1.8.0 은 위 `part`/`select`/`mode` **면-선택 스키마**를 씁니다(help·`examples/boundary` 의 rbe_spider/rbe_face). 최상위 키는 `rbe:` 입니다.

> **주 덱에 없는 대상 절점(2026-12-19 · 검토 결정 Q5 · Q4)**: 대상 파트(이름으로 고른 항목이 있으면 모든 파트) 요소의 절점이 주 덱에 없으면
> `` rbe: PID p 의 요소가 가리키는 절점 N 개가 주 덱에 없다(첫째 절점 n — 인클루드 「f」 안) — 주 덱 절점으로 면 · 절점을 고르므로 그 파트를
> 다룰 수 없다 … `` 와 종료 코드 1 · 출력 없음, 그 절점이 주 덱과 인클루드에 겹치면 §39 의 겹친 번호 글로 종료 코드 1 입니다. 예전엔 인클루드
> 절점의 면을 빠뜨리거나 0 개를 적용하고 종료 코드 0 이었습니다. `flatten_includes: true` 로 펼치면 지나갑니다.

> **주 덱과 인클루드에 요소가 나뉜 파트(2026-12-23)**: 같은 PID 의 요소가 두 쪽에 있으면 인클루드 쪽 요소도 읽어 파트 전체의 겉면을 정하고,
> `[INFO]` 한 줄이 두 쪽의 요소 수와 파일을 말합니다. 고친 카드는 예전처럼 주 덱에만 씁니다. 이 전 판은 주 덱 쪽 요소만 보아
> 파트 안쪽 이음매의 절점을 묶었다(종료 코드 0). 인클루드가 주 덱과 다른 칸 폭이거나 두 쪽에 같은 요소 번호가 있으면 종료 코드 1 이고 산출을 쓰지
> 않습니다. 회귀 `test_split_part_faces.py`.

### 2차 요소 면의 중간절점 — rbe2 는 넣고 rbe3 은 경고 (2026-12-19 · 사용자 결정 D1)

rbe2(CNRB — spider · face)는 고른 면의 2차 중간절점(그 면 모서리의 중간절점)도 절점 세트에 넣습니다(주 절점 자리는 코너로 셈한다). rbe3 은 독립
절점을 그대로 두고 `[WARN] rbe: rbe3(PID P)의 독립 절점에 고른 면의 2차 중간절점 N 개를 넣지 않았다(넣으면 독립 절점의 가중이 바뀐다 · 사용자
결정 D1)` 한 줄을 냅니다. 회귀 `test_new_node_refs.py` K-12.

**겉면 열쇠**(2026-12-19 · 사용자 결정 「계속 모두 고친다」) — 솔리드 파트의 겉면을 셀 때 맞닿은 두 사면체(· 사면체와 쐐기)의 같은 삼각 면을 이제 한 면으로
봅니다 — 이 전 판은 그 안쪽 면을 겉면으로 두 번 세어 face 꼴이 안쪽 면마다 구속을 지었습니다(종료 코드 0). 사면체 메시일수록 크다 — 저장소의 `examples/mesh/tetramesh.k` 는 겉면 15122 에
안쪽 면 23889 가 겉면으로 더 세어졌습니다. 육면체끼리 · 육면체와 쐐기의 사변형 면은 예전에도 맞았습니다. §46.7 · 회귀 `test_surface_face_key.py`.

---

## 29. implicit — Explicit→Implicit 변환

Explicit LS-DYNA K 파일을 Implicit 해석 설정으로 변환합니다.

### 사용법

```
KooRemapper implicit config.yaml
```

### YAML 포맷

```yaml
model: explicit.k
output: implicit.k
mode: static          # static(IMASS=0) | dynamic(IMASS=1)
level: 2              # 1(공격적) ~ 8(좌굴/스냅스루)
endtime: 1.0
strip: false          # true: 키워드 제거만 (삽입 없음)

# 세부 오버라이드 (생략 시 level 기본값)
# dctol/ectol/dt0/dtmax/nsolvr/kfail/rctol/lsolvr/stab/stab_scale/arc_length
# fix_shell_elform/keep_dr_curves
```

`endtime` · `dctol` · `ectol` · `rctol` · `dt0` · `dtmax` · `kfail` · `lsolvr` · `stab_scale` 에 음수를 적으면 쓰지 않습니다. 적지 않은 것으로 보고 레벨의 값(`endtime` 은 덱의 종료 시간)을
쓰며, `[WARN]` 한 줄로 그 키와 값을 말합니다(2026-12-26 — 예전에는 말없이 버렸습니다 · 산출은 그대로). LS-DYNA 의 DCTOL · ECTOL · RCTOL 음수는 곡선 번호라는 뜻인데, 이 명령은 곡선으로
주는 꼴을 받지 않습니다. `nsolvr` 는 음수가 뜻이 있는 칸이라 적은 대로 씁니다. 회귀 `test_negative_overrides.py`.

`endtime: 0` 도 쓰지 않습니다. 시간 간격(DT0 · DTMAX)을 종료 시간의 몫으로 정하는데 0 이면 둘 다 0 이 되기 때문입니다. 음수처럼 적지 않은 것으로 보고 덱의 종료 시간(덱에도 없거나 0 이면 1.0)을
쓰며 `[WARN]` 한 줄로 말합니다(2026-12-26 — 예전에는 DT0 · DTMAX 가 0 인 카드를 말없이 적었습니다 · 종료 코드 0. 그런 설정의 산출은 달라집니다).

`endtime` 을 적었는데 덱에 `*CONTROL_TERMINATION` 이 없으면 그 카드를 넣고 넣었다고 말합니다(2026-12-26 — 이 전 판은 말없이 버려 종료 시간이 없는 덱이 나왔습니다). 그 카드가 인클루드에
있으면 고치지도 넣지도 않고 `[WARN]` 으로 파일을 말합니다. `relax` 도 같습니다. 회귀 `test_unused_settings.py` E.

### 레벨 스펙트럼

#### Table 1 — 비선형 솔버 & 수렴 허용치


**표 29-1. implicit 레벨별 비선형 솔버 설정 — NSOLVR·ILIMIT·MAXREF·수렴 허용치.**

| Lv | 이름 | NSOLVR | ILIMIT | MAXREF | ITEOPT | KFAIL | DCTOL | ECTOL | LSTOL | RCTOL |
|----|------|--------|--------|--------|--------|-------|-------|-------|-------|-------|
| 1 | 공격적 | 12 | 11 | 10 | 11 | 0 | 0.0050 | 0.0500 | 0.90 | off |
| 2 | 표준 | 12 | 11 | 15 | 11 | 0 | 0.0010 | 0.0100 | 0.90 | off |
| 3 | 안정 | 12 | 15 | 20 | 11 | 0 | 0.0010 | 0.0100 | 0.95 | off |
| 4 | 수렴우선 | -2 | 20 | 25 | 11 | 3 | 0.0010 | 0.0100 | 0.95 | off |
| 5 | 강건 | -2 | 25 | 30 | 15 | 5 | 0.0010 | 0.0050 | 0.99 | off |
| 6 | 고강건 | -2 | 30 | 40 | 15 | 8 | 0.0005 | 0.0020 | 0.99 | 0.1 |
| 7 | 최대안정 | -2 | 40 | 50 | 20 | 15 | 0.0001 | 0.0010 | 0.99 | 0.01 |
| 8 | 좌굴/스냅스루 | 7* | 40 | 50 | 20 | 15 | 0.0001 | 0.0010 | 0.99 | 0.01 |

#### Table 2 — 시간 스텝 & 활성화 기능 (T = endtime)


**표 29-2. implicit 레벨별 시간 증분·선형 솔버·안정화 설정.**

| Lv | DT0 | DTMAX | DTMIN | LSOLVR | STAB | ARC-LENGTH |
|----|-----|-------|-------|--------|------|------------|
| 1 | T/100 | T/20 | −T/1000 | 7 (기본) | off | off |
| 2 | T/500 | T/100 | −T/10000 | 7 (기본) | off | off |
| 3 | T/1000 | T/200 | −T/10000 | 7 (기본) | off | off |
| 4 | T/2000 | T/500 | −T/100000 | 7 (기본) | off | off |
| 5 | T/5000 | T/1000 | −T/100000 | 7 (기본) | **ON** | off |
| 6 | T/10000 | T/2000 | −T/100000 | **30 (MUMPS)** | ON | off |
| 7 | T/50000 | T/10000 | −T/1000000 | 30 (MUMPS) | ON | off |
| 8 | T/50000 | T/10000 | −T/1000000 | 30 (MUMPS) | ON | **ON (Crisfield)** |

### 처리 파이프라인

#### 제거 (항상)
- `*CONTROL_DYNAMIC_RELAXATION`(IDRFLG 가 -999 면 남긴다)
- `*CONTROL_BULK_VISCOSITY`
- `*DATABASE_BINARY_D3DRLF`(위와 같다)

`keep_dr_curves: false`(기본)면 `SIDR = 1` 인 `*DEFINE_CURVE` 도 지웁니다 — 덱에 남는 카드가 가리키는 곡선은 남깁니다(아래 「가리키는 카드가 있는 DR 곡선」).

#### 수정
- `*CONTROL_TIMESTEP` → TSSFAC=0.90, DT2MS=0.0
- `*CONTROL_TERMINATION` → endtim 갱신

> **칸 폭(2026-12-22)**: 덱에 이미 있는 `*CONTROL_*` · `*SECTION_SHELL` 카드는 그 블록의 폭(맨 · I10 은 10칸, `LONG=Y` 와 키워드 끝 `+` 는
> 20칸)으로 읽고 고칩니다(implicit · relax · modal · optimize · stabilize 공통). 예전에는 늘 10칸이라 LONG 덱에서 ENDTIM · TSSFAC ·
> HGEN 이 다른 칸에 들어가고 ELFORM 16 자동 고침이 빠졌습니다(종료 코드 0). DR 곡선 지우기는 둘째 칸이 SIDR 인 `*DEFINE_CURVE` ·
> `_FUNCTION` · `_SMOOTH` 만 봅니다(예전에는 `*DEFINE_CURVE_TRIM` 의 TCTYPE 1 도 지웠습니다).

> **가리키는 카드가 있는 DR 곡선은 남깁니다**(2026-12-22 · 사용자 결정 · implicit · modal · explicit 공통) — `SIDR = 1` 인 `*DEFINE_CURVE` 를 덱에 남는
> 카드가 가리키면 그 곡선을 지우지 않고 경고 한 줄로 카드와 곡선 번호를 말합니다(`[WARN] explicit: 이완 곡선(SIDR 1)을 가리키는 카드가 있어 남겼다 —
> 곡선 5(*LOAD_BODY_Z) …`). 쓰이지 않는 곡선은 지금처럼 지웁니다. 예전에는 모두 지워 `*LOAD_BODY` 의 LCIDDR 같은 칸이 없는 곡선을 가리켰고,
> `*DEFINE_TABLE` 뒤의 곡선을 지우면 표가 그다음 곡선을 물었습니다(종료 코드 0).
> - 보는 참조 — 하중(`*LOAD_BODY_*` · `_GRAVITY_PART` · `_NODE_*` · `_RIGID_BODY` · `_SEGMENT` · `_SEGMENT_SET` · `_SHELL_*` · `_BEAM_*` ·
>   `_THERMAL_LOAD_CURVE` · `_THERMAL_VARIABLE`) · `*BOUNDARY_PRESCRIBED_MOTION_*`(NODE · SET · RIGID) · `*INITIAL_STRESS_SECTION` ·
>   `*INITIAL_AXIAL_FORCE_BEAM` · `*DAMPING_GLOBAL` · `_PART_MASS` · 접촉(LCIDAB · 음수인 DEPTH · BSORT · DPRFAC · DTSTIF) ·
>   `*MAT_PIECEWISE_LINEAR_PLASTICITY` · `*MAT_ADD_THERMAL_EXPANSION` · `*AIRBAG_LINEAR_FLUID` · `*CONTROL_TIMESTEP` · `*DATABASE_*` 의 LCUR · LCDT.
>   인클루드 안의 카드도 봅니다. `_ID` 카드는 벌마다 온 ID 줄을 빼고 봅니다(2026-12-28 — 예전에는 둘째 벌의 제목이 `10mm` 처럼 수로 시작하면
>   그 벌의 카드를 건너뛰어, 가리키는 곡선을 말없이 지웠습니다).
> - 한 다리 건넌 참조 — `*DEFINE_TABLE` 이 차례로 무는 곡선 · `*DEFINE_TABLE_2D` · `_3D` 의 점 카드 · `*DEFINE_CURVE_DUPLICATE` · 남는
>   `*DEFINE_CURVE_FUNCTION` 의 글 속 `LCn`.
> - 위에 없는 카드는 곡선 칸을 모릅니다. 곡선은 지우고, 같은 수가 그 카드에 있으면 `[WARN] … 곡선 칸을 모르는 카드에 있다 — 곡선 5(*CONSTRAINED_…)` 로
>   말합니다. 그 칸이 곡선 번호면 `keep_dr_curves: true` 로 다시 돌리십시오. 읽지 못한 인클루드 · `&이름` 으로
>   적은 곡선 칸(매개변수 값은 풀지 않는다)이 있어 가리키는지 모를 때도 한 줄로 말합니다.
> - `SIDR = 1` 곡선이 덱에 있으면 LS-DYNA 는 `*CONTROL_DYNAMIC_RELAXATION` 이 없어도 동적 이완 단계를 돕니다(Vol_I `*CONTROL_DYNAMIC_RELAXATION`
>   Remark 3). 돌지 않게 하려면 `*CONTROL_DYNAMIC_RELAXATION` 의 IDRFLG 를 -999 로 적으십시오. 회귀 `test_dr_curve_refs.py`.

> **이완을 꺼 둔 덱(IDRFLG -999)은 이완 설정을 그대로 둡니다**(2026-12-22 · implicit · modal · explicit · relax `strip: true` 공통) — 첫 해석에서는 이완을 끄고 해석 뒤 재시작에서
> 이완을 거는 덱이 이 꼴입니다. 재시작의 이완은 덱에 있는 SIDR 곡선을 씁니다(Vol_I RESTART `*CONTROL_DYNAMIC_RELAXATION` Remark 2). `*CONTROL_DYNAMIC_RELAXATION` ·
> `*DATABASE_BINARY_D3DRLF` · `SIDR = 1` 곡선을 지우지 않고 `[explicit] Kept    : *CONTROL_DYNAMIC_RELAXATION (IDRFLG -999 …)` 한 줄로 말합니다. 끄는 카드가 인클루드 안에 있어도 같습니다. 예전에는
> 그 카드를 지워, 남은 `SIDR = 1` · `2` 곡선이 해석 앞의 이완을 켰습니다(종료 코드 0).
> - IDRFLG 가 다른 값이면 예전처럼 지웁니다.

> **켜진 이완을 지우면 경고합니다**(2026-12-23 · 사용자 결정 · implicit · modal · explicit 공통) — 지우는 동작은 그대로입니다. IDRFLG 가 0 · 빈 칸(돌지 않음) · -999 가 아닌
> `*CONTROL_DYNAMIC_RELAXATION` 을 지우면 `[WARN] implicit: 켜진 동적 이완(*CONTROL_DYNAMIC_RELAXATION, IDRFLG 1)을 지웠다 — …` 한 줄로 그 사실과 다시 넣는 법을 말합니다. 예전에는
> `Removed` 안내뿐이었습니다.
> - 다시 넣는 법 — 원본의 그 카드를 산출의 `*END` 앞에 옮겨 적습니다. `explicit` 의 산출에는 IDRFLG 1 이면 `relax` 를 걸어도 됩니다. **`implicit` · `modal` 의 산출에는 `relax` 가 맞지
>   않습니다** — `relax` 는 `*CONTROL_IMPLICIT_*` 를 지웁니다(고유값 카드만 남습니다).
> - 지운 뒤에도 이완 단계를 켜는 곡선(주 덱의 SIDR 2 · 인클루드의 SIDR 1 · 2)이 남으면 `[WARN] … 이완 단계를 켜는 곡선이 남는다 — 곡선 6(SIDR 2) …` 로 곡선 번호와 끄는 설정(IDRFLG -999)을
>   말합니다. 남은 카드가 이완을 끄거나 `keep_dr_curves: true` 면 말하지 않습니다. relax `strip: true` 는 곡선을 지우지 않으므로 주 덱의 SIDR 1 도 말합니다.
> - 이완 카드 · `*DATABASE_BINARY_D3DRLF` 가 인클루드 안에 있으면 네 자리가 같은 말을 합니다 — `지울 카드 … 가 인클루드 「dr.k」 안에 남아 있다 — 주 덱만 고친다(인클루드 파일은 고치지
>   않는다)`. implicit · modal · relax `strip: true` 는 경고(rc 0)이고, `explicit` 은 전처럼 멈춥니다(rc 1 · `flatten_includes: true` 면 펼쳐 지웁니다). 회귀 `test_dr_curve_refs.py`.
> - implicit · modal(`strip: true` 도)이 지울 `*CONTROL_IMPLICIT_*` 가 인클루드 안에 있어도 같은 말로 경고합니다(2026-12-23). 예전에는 새 카드와 인클루드의 카드가 두 벌이 된 덱을 말없이
>   냈습니다(종료 코드 0).

> **빈 카드(2026-12-22)**: 키워드 아래의 주석 아닌 첫 줄이 그 카드이고 **빈 줄도 카드**입니다(칸이 모두 기본값). 있는 `*CONTROL_*` 이 빈 줄이거나 카드 없이
> 다음 키워드가 오면 그 자리에 카드를 채웁니다(implicit · relax · modal · optimize · stabilize · assemble 의 `type: control` 공통). 예전에는 빈 줄을
> 건너뛰어 값을 쓰지 못한 채 `(OK)` 라 말하거나 `*CONTROL_ACCURACY` · `*CONTROL_SOLID` 를 하나 더 냈고, `type: control` 은 다음 키워드의 카드에
> 썼습니다(종료 코드 0). 회귀 `test_control_blank_card.py`.

#### 삽입
- `*CONTROL_IMPLICIT_GENERAL` / `_DYNAMICS` / `_SOLUTION` / `_AUTO`
- Level 5+: `*CONTROL_IMPLICIT_STABILIZATION`
- Level 6+: `*CONTROL_IMPLICIT_SOLVER` (MUMPS)
- Level 8: Arc-length (Crisfield)

### mode: static vs dynamic


**표 29-3. implicit mode: static 과 dynamic 의 IMASS·GAMMA·BETA.**

| 파라미터 | static (준정적) | dynamic (구조동역학) |
|----------|----------------|-------------------|
| IMASS | 0 | 1 |
| GAMMA | 0.5 | 0.6 |
| BETA | 0.25 | 0.30 |

### strip 모드 (`strip: true`)

`*CONTROL_IMPLICIT_*` 관련 키워드 10종을 모두 제거하고, 새 키워드는 삽입하지 않습니다.
level/mode 파라미터 검증을 건너뜁니다.

---

## 30. modal — 고유진동수(모달) 해석 변환

### 용도
LS-DYNA 모델을 모달 해석(고유진동수/고유모드) 설정으로 변환합니다.

### 사용법

```bash
KooRemapper.exe modal <config.yaml>
```

### YAML 형식

```yaml
model: model.k
output: modal.k
nmode: 10              # 추출 모드 수 (기본: 10)
fmin: 0.0              # 최소 주파수 (Hz)
fmax: 0.0              # 최대 주파수 (0=무제한)
center: 0.0            # 중심 주파수 (Lanczos shift)
eigmth: 2              # 고유치 방법
solver: 7              # 선형 솔버
fix_shell_elform: false
keep_dr_curves: false    # false: 가리키는 카드가 없는 SIDR=1 곡선을 지운다(§29) · true: 모두 유지
strip: false           # true: 키워드 제거만
```

### 고유치 방법 (eigmth)


**표 30-1. modal 고유치 방법(eigmth) — 값별 방법과 용도.**

| 값 | 방법 | 설명 |
|----|------|------|
| 2 | Lanczos | 기본, 범용 |
| 101 | MCMS | Multi-Component Mode Synthesis |
| 102 | LOBPCG | Locally Optimal Block PCG |
| 103 | FastLanczos | 고속 Lanczos |

### 삽입 키워드

- `*CONTROL_IMPLICIT_EIGENVALUE` — nmode, fmin, fmax, center, eigmth
- `*CONTROL_IMPLICIT_GENERAL` — IMFLAG=1
- `*CONTROL_IMPLICIT_SOLUTION` — solver 설정

### strip 모드 (`strip: true`)

`*CONTROL_IMPLICIT_EIGENVALUE`, `_GENERAL`, `_SOLUTION`, `_SOLVER`를 제거합니다.

---

## 31. relax — Dynamic Relaxation 설정

### 용도
초기 응력이 적용된 모델을 Dynamic Relaxation으로 평형 상태까지 릴렉세이션합니다.

### 사용법

```bash
KooRemapper.exe relax <config.yaml>
```

### YAML 형식

```yaml
model: wrapped_model.k
output: relaxed_model.k
level: 2               # 1(빠름) ~ 5(보수적), 기본=2
mode: explicit          # explicit(IDRFLG=1) | implicit(IDRFLG=5)
drterm: 100.0           # DR 종료 시간 (0=무한대)
endtime: 1.0            # DR 후 실제 해석 종료 시간
d3drlf: true            # DATABASE_BINARY_D3DRLF 출력
fix_shell_elform: false
strip: false            # true: 키워드 제거만

# 세부 오버라이드
# nrcyck/drtol/drfctr/tssfdr/irelal/edttl
```

`endtime` 과 세부 오버라이드 여섯에 음수를 적으면 쓰지 않습니다 — 적지 않은 것으로 보고 `[WARN]` 한 줄로 말합니다(2026-12-26 · [§29](#29-implicit--explicitimplicit-변환) 와 같다 · 산출은 그대로).

### 레벨 프리셋 (5단계)


**표 31-1. relax 레벨 프리셋 — NRCYCK·DRTOL·DRFCTR 등 DR 설정.**

| Lv | 이름 | NRCYCK | DRTOL | DRFCTR | TSSFDR | IRELAL | EDTTL |
|----|------|--------|-------|--------|--------|--------|-------|
| 1 | 빠름 | 500 | 0.010 | 0.990 | 0.95 | 0 | 0.04 |
| 2 | 표준 | 250 | 0.001 | 0.995 | 0.90 | 0 | 0.04 |
| 3 | 안정 | 100 | 0.001 | 0.998 | 0.80 | 0 | 0.04 |
| 4 | 보수 | 50 | 1e-4 | 0.999 | 0.67 | 1 | 0.01 |
| 5 | 최대 | 25 | 1e-5 | 0.999 | 0.50 | 1 | 0.001 |

### 모드


**표 31-2. relax 모드 — explicit·implicit DR 과 IDRFLG.**

| mode | IDRFLG | 설명 |
|------|--------|------|
| explicit | 1 | 명시적 DR — 속도 감쇠로 운동에너지 소산 |
| implicit | 5 | 암시적 초기화 — 암시적 솔버로 평형 도달 |

`implicit` 은 `*CONTROL_IMPLICIT_GENERAL` 을 IMFLAG 0 으로 적습니다(2026-12-23) — 예하중만 음해법으로 풀고 이어지는 본 해석은 양해법입니다(Vol_I
`*CONTROL_DYNAMIC_RELAXATION` Remark 6). 예전에는 IMFLAG 1 이라 본 해석까지 음해법으로 돌았습니다. 회귀 `test_dr_curve_refs.py`.

`implicit` 이 함께 넣는 `*CONTROL_IMPLICIT_SOLUTION` 은 10 칸 여덟입니다. 이 전 판은 DCTOL 부터 9 칸으로 적어 LS-DYNA 가 읽으면 ECTOL · RCTOL 칸이 어긋났습니다
(2026-12-23 고침 · 종료 코드 0). `drtol` · `edttl` 의 작은 값(1e-7)도 그대로 적습니다(§3.1 (v)). 회귀 `test_real_field_format.py`.

### strip 모드 (`strip: true`)

`*CONTROL_DYNAMIC_RELAXATION`, `*DATABASE_BINARY_D3DRLF`를 제거합니다. IDRFLG 가 -999(이완을 꺼 둔 덱)면 둘 다 남깁니다 — 지우면 SIDR 1 · 2 곡선이 이완을 켭니다(§29). 곡선은 지우지 않으므로 이완 단계를 켜는 SIDR 1 · 2 곡선이 남으면 경고 한 줄로 말합니다(2026-12-23).

---

## 32. explicit — 순수 Explicit 복원

### 용도
모델에서 DR + Implicit + Modal 관련 키워드를 **모두 제거**하여 순수 Explicit 설정으로 복원합니다.

### 사용법

```bash
KooRemapper.exe explicit <config.yaml>
```

### YAML 형식

```yaml
model: implicit_model.k
output: explicit_model.k
keep_dr_curves: false    # false: 가리키는 카드가 없는 SIDR=1 DEFINE_CURVE 를 지운다 · true: 모두 유지
```

`keep_dr_curves: false` 라도 덱에 남는 카드가 가리키는 SIDR=1 곡선은 남기고 경고 한 줄로 말합니다(2026-12-22 — [§29 「가리키는 카드가 있는 DR 곡선」](#29-implicit--explicitimplicit-변환)).

> **v1.8.0 정정**: explicit 복원 op 에는 **level 체계가 없습니다**. `model`/`output`/`keep_dr_curves` 세 키만 받습니다(help). `examples/explicit/level01.yaml`~`level12.yaml` 는 이 explicit 복원 op 이 아니라 별도 op 인 **`stabilize`**(파일 내용이 `stabilize: explicit` + `level: 1~12`, 호출 `KooRemapper stabilize levelNN.yaml`)용 예제이므로 혼동에 주의합니다(§36 stabilize 참조).

### 제거 대상


**표 32-1. explicit 제거 대상 키워드 — 키워드와 원래 소속 명령.**

| 키워드 | 원래 소속 |
|--------|----------|
| `*CONTROL_DYNAMIC_RELAXATION`(IDRFLG -999 면 남긴다 · 켜진 카드를 지우면 경고 한 줄 — §29) | relax |
| `*DATABASE_BINARY_D3DRLF`(위와 같다) | relax |
| `*CONTROL_IMPLICIT_GENERAL` | implicit |
| `*CONTROL_IMPLICIT_DYNAMICS` | implicit |
| `*CONTROL_IMPLICIT_SOLUTION` | implicit |
| `*CONTROL_IMPLICIT_AUTO` | implicit |
| `*CONTROL_IMPLICIT_STABILIZATION` | implicit |
| `*CONTROL_IMPLICIT_SOLVER` | implicit |
| `*CONTROL_IMPLICIT_EIGENVALUE` | modal |
| `*CONTROL_IMPLICIT_MODAL_DYNAMIC` | modal |
| `*CONTROL_IMPLICIT_ROTATIONAL_DYNAMICS` | modal |
| `*CONTROL_IMPLICIT_INERTIA_RELIEF` | modal |
| `*DEFINE_CURVE` (SIDR=1 · 가리키는 카드가 없는 것) | relax (keep_dr_curves=false 시) |

---

## 33. wrap — 와인딩 인장 프리스트레스

### 용도
와인딩 공정에서 발생하는 인장 프리스트레스를 시뮬레이션합니다.
원통 좌표계 기반으로 후프(hoop) 응력과 반경 방향 압축을 계산합니다.

### 사용법

```bash
KooRemapper.exe wrap <config.yaml>
```

### YAML 형식

```yaml
model: cylinder.k
output: cylinder_wrapped
target_pid: [1, 2]      # 하나 이상의 파트 ID (리스트)
axis: z                 # 와인딩 축 (x/y/z — 그 밖의 낱말은 종료 코드 1 · 2026-12-23 — 예전엔 모르는 낱말을 z 로 셈했다)
tension: 100.0          # 와인딩 인장력 — 축 방향 길이당 힘 [force/length]
center: [0.0, 0.0]      # 축 중심 좌표 [c1, c2] (선택, 자동 감지 — 주면 괄호 목록 꼴로 수 둘, 그 밖은 종료 코드 1 · 2026-12-13 Q5)
material:
  E: 210000
  nu: 0.3
```

> **v1.8.0 정정**: (1) `tension` 단위는 `[force/length]` 입니다(help. 구버전의 `MPa` 표기 정정 — 모델 단위계에 맞춰 해석). (2) 축 중심 필드명은 `center` 입니다(help·example. 구버전의 `axis_center` 정정). (3) `target_pid` 는 하나 이상의 파트 ID 리스트를 받습니다. 생성된 프리스트레스는 `relax` 또는 `dynamic_relaxation: true` 로 평형화한 뒤 본 해석에 넘깁니다.

### 물리 모델

원통 좌표계 (r, θ, z)에서 요소마다 셉니다. 2026-12-26 에 글을 바로잡았습니다 — 셈은 예전 그대로이고, 앞 글이 코드와 다른 식을 적었습니다.
- **후프 응력** σ_θθ = tension / t — t 는 그 요소가 반지름 방향으로 차지하는 폭(축에서 가장 먼 절점 − 가장 가까운 절점)입니다. `tension` 은 감는 띠의 폭, 곧 축 방향 길이당
  힘이라 t 로 나누면 응력이 됩니다.
- **반경 압축** σ_rr = −(tension / R) · (N − k) / N — R 은 그 층(파트)의 평균 반지름, N 은 층 수, k 는 안쪽부터 0 으로 센 층 번호입니다.
- **축 응력** 은 0 입니다.

전역 좌표 변환:
$$\sigma_{xx} = \sigma_{rr}\cos^2\theta + \sigma_{\theta\theta}\sin^2\theta$$
$$\sigma_{yy} = \sigma_{rr}\sin^2\theta + \sigma_{\theta\theta}\cos^2\theta$$
$$\sigma_{xy} = (\sigma_{\theta\theta} - \sigma_{rr})\sin\theta\cos\theta$$

> **못 읽은 닫힘(2026-12-19 · 12차 RD C1 (가))**: 대상 요소의 절점을 지금 자리로 못 찾으면(못 찾은 인클루드 · `*INCLUDE_TRANSFORM` · 폭이 다른
> 파일 안) 새 절점 op 일곱과 같은 관문으로 종료 코드 1 · 출력 없음입니다 — `` wrap: 대상 요소가 정의되지 않은 절점 N 개를 가리킨다(첫째 …) — <까닭> —
> 초기 응력을 셈할 자리를 짐작하지 않는다 ``(§39 B2). 예전엔 그 절점을 원점으로 읽어 틀린 초기 응력을 종료 코드 0 으로 냈습니다.

> **솔리드만(2026-12-26)**: wrap 은 `*INITIAL_STRESS_SOLID` 만 씁니다. 대상에 솔리드가 하나도 없으면(셸 · 두께 셸뿐) `wrap 은 솔리드만 — …` 과 종료 코드 1 이고
> 파일을 쓰지 않습니다. 섞였으면 솔리드에만 쓰고 뛴 셸 · 두께 셸 수를 `[WARN]` 한 줄로 말합니다(squeeze §7 · bend §13 과 같은 규칙). 이 전 판은 셸 번호에도
> `*INITIAL_STRESS_SOLID` 를 썼습니다(종료 코드 0). 회귀 `test_stress_solids_only.py`.

> **감는 축이 지나가는 요소(2026-12-28)**: 속이 찬 파트를 주면 감는 축이 가운데 요소의 안을 지나갈 수 있습니다. 그 요소는 후프 방향도 반지름 방향 폭도 정해지지 않아
> **초기 응력을 적지 않습니다.** `[WARN]` 한 줄이 그 요소의 수 · 첫 번호와 응력을 적은 다른 솔리드의 수를 말하고, rc 는 0 입니다. 앞 단계(`bend` 등)가 그 요소에 낸 응력은
> 그대로 남습니다. 대상 솔리드가 **모두** 그런 요소면 rc 1 이고 출력 파일을 쓰지 않습니다. 예전에는 반올림에 따라 수천 배 달라지는 값을 그대로 적었습니다(같은 상자를 한 번에
> 돌린 값과 두 걸음의 값이 달랐다). 가운데가 빈 원통을 대상으로 주거나 `center` 로 감는 축을 옮기십시오. 회귀 `test_wrap_axis_inside.py`.

---

## 34. optimize — 재료별 해석 최적화

`optimize` 명령은 특정 재료(예: 고무)에 최적화된 LS-DYNA 컨트롤 카드를 자동으로 적용합니다.

> **대상 파트가 세트 안에 있을 때(2026-10-23)**: `pids` 가 드는 접촉을 고를 때 세트를 가리키는 면은 `_ADD`·`_INTERSECT`·
> `_COLLECT` 를 따라갑니다. 풀지 못하면 건드리지 않고 `세트를 풀지 못해 대상 파트가 드는지 모른다` 를 남깁니다
> (예전에는 `*SET_PART_ADD` 로 정의한 접촉이 말없이 빠졌습니다).
>
> **`*CONTACT_…_ID` 접촉(2026-10-23 수정)**: 예전에는 (CID + 제목) 줄을 카드로 세지 않아 Card 3 을 Card A 로 알고
> `SOFT=0` 을 **SFSA 칸**에, `SBOPT=2` 를 **SFSAT 칸**(SURFA 접촉 두께 배율)에 썼습니다. SFSA 0 은 LS-DYNA 일반 규칙상 기본 1.0
> 이라 준 배율이 지워지고, SFSAT 2 는 셸 접촉 두께를 두 배로 합니다. 고치려던 Card A 는 그대로인데 보고는 「SOFT=1->0 ·
> SBOPT=1->2」 였습니다.
> 이제 `_TITLE` 과 같이 그 줄을 건너뛰고 Card A 를 고칩니다(`tools/regress/test_set_add_resolution.py` E 항).

### 사용법

```bash
KooRemapper optimize config.yaml
```

### YAML 형식

```yaml
model: my_model.k
output: my_model_optimized.k
optimize: rubber          # 최적화 모드 (현재: rubber만 지원)
pids: [2, 5, 8]          # 최적화 대상 파트 ID
tssfac: 0.67             # TSSFAC 설정값 (기본: 0.67)
analysis_type: ""        # "explicit" / "implicit" / "" (자동 감지)
```

#### matswap 통합

```yaml
model: base_model.k
output: swapped_model.k
swaps:
  - bundle: rubber.k
    pid: 3
optimize: rubber
```

### rubber 모드 적용

#### 공통 (explicit + implicit)


**표 34-1. optimize rubber 모드가 맞추는 카드 — 카드·필드·목표값.**

| 카드 | 필드 | 목표값 |
|---|---|---|
| `*CONTROL_ACCURACY` | INN | `4` |
| `*CONTROL_ENERGY` | HGEN/RWEN/SLNTEN/RYLEN | `2/2/2/2` |
| `*CONTACT_*` (대상 PID) | SOFT | `0` |
| `*CONTACT_*` (대상 PID) | SBOPT | `2` |

#### Explicit 전용


**표 34-2. optimize rubber 모드가 조정하는 카드 — 카드·필드·동작.**

| 카드 | 필드 | 동작 |
|---|---|---|
| `*CONTROL_TIMESTEP` | TSSFAC | 0.67 (강제) |
| `*CONTROL_TIMESTEP` | DT2MS | 양수이면 경고 |
| `*CONTROL_BULK_VISCOSITY` | Q1, Q2 | 비표준이면 경고 |

### 멱등성
이미 올바른 값은 수정하지 않습니다. 같은 모델에 두 번 실행해도 결과 동일.

---

## 35. ale — ALE 변환

### 용도
지정 solid 파트를 ALE(Arbitrary Lagrangian-Eulerian)로 변환합니다.
14종 재료 프리셋과 커스텀 번들 파일을 지원합니다.

### 사용법

```bash
KooRemapper.exe ale <config.yaml>
```

### YAML 형식

```yaml
model: model.k
output: ale_model.k
ale_parts:                 # 변환 대상 파트 (필수)
  - pid: 5
    material: air          # 프리셋 이름 또는 커스텀 .k 번들 경로
  - pid: 6
    material: water
fsi_pids: [1, 2, 3]        # FSI 라그랑지안 파트 (선택)
elform: 11                 # ALE ELFORM (11=multi-mat, 12=single, 기본 11)
# dct/nadv/meth (CONTROL_ALE), ctype/pfac (FSI), detonation (tnt/c4) 등 선택 옵션
```

> **v1.8.0 정정**: config 키는 `ale_parts`(각 항목 `{pid, material}`) / `fsi_pids` 입니다(help·`examples/ale`. 구버전의 `parts`/`preset`/`lagrangian_pids` 정정). `fsi_pids` 는 최상위 리스트이며(파트별 아님), 폭발물 기폭점은 최상위 `detonation: {pid, x, y, z, lt}` 로 지정합니다.

> **재료 파일 맨 앞의 UTF-8 BOM 은 떼고 읽습니다**(2026-11-21 고침). 고치기 전 판은 `material:` 에 준 파일이 BOM 으로 시작하면 종료 코드 0 에
> `*MAT_` 블록이 통째로 빠지고 `*EOS_` 만 실렸습니다 — 파트가 가리키는 MID 가 덱에 없는 덱입니다.

### 재료 프리셋 (14종)


**표 35-1. ale 재료 프리셋 — 분류별 프리셋과 MAT·EOS.**

| 분류 | 프리셋 | MAT | EOS |
|------|--------|-----|-----|
| 기체 | air, nitrogen, argon | MAT_NULL | EOS_LINEAR_POLYNOMIAL |
| 액체 | water, electrolyte, gasoline, oil, coolant, resin, tim, silicone | MAT_NULL | EOS_GRUNEISEN |
| 폭발물 | tnt, c4 | MAT_HIGH_EXPLOSIVE_BURN | EOS_JWL |
| 진공 | vacuum | MAT_VACUUM | — |

### 자동 삽입 카드

- `*SECTION_SOLID` ELFORM 변경
- `*HOURGLASS` (IHQ=3)
- `*CONTROL_ALE`
- `*ALE_MULTI-MATERIAL_GROUP`
- `*ALE_REFERENCE_SYSTEM_GROUP` (PRTYPE=4)
- `*CONSTRAINED_LAGRANGE_IN_SOLID` (FSI)
- `*INITIAL_DETONATION` (폭발물 전용)

`*CONSTRAINED_LAGRANGE_IN_SOLID` 의 카드 2 는 START · END · PFAC · FRIC · FRCMIN · NORM · NORMTYP · DAMP 차례입니다(Vol_I). `pfac` 는 셋째 칸(PFAC)에 들어가고
나머지는 0(기본값)입니다. 이 전 판은 `pfac` 를 여덟째 칸(DAMP)에 적었습니다. 그래서 `pfac` 를 주지 않은 덱에도 DAMP 0.1 이 적혔고 PFAC 는 늘 기본값이었습니다
(2026-12-23 고침 · 종료 코드 0). PFAC 와 DAMP 는 페널티 커플링(`ctype` 4 이상)에서 쓰는 값이고, 이 op 의 기본 `ctype` 2 는 구속 방식입니다. 점화 시각 `lt` 도
작은 값(2e-5)을 그대로 적습니다(예전에는 0.0000). 회귀 `test_real_field_format.py`.

### 파트 · 섹션 읽기 (2026-12-22)
`*PART` · `*SECTION_SOLID` 는 한 블록에 쌓인 것까지, 그 키워드의 칸 폭(`LONG=Y` · 끝의 `+` · `-` · 콤마)으로 읽고 고칩니다. 대상 파트의 섹션을 다른
파트가 같이 쓰면 사본을 만들고(원래 섹션은 그대로), 혼자 쓰면 그 자리에서 ELFORM 을 바꿉니다. 이 전 판은 블록의 첫 파트만 보아, 쌓인 둘째 파트와
같이 쓰는 섹션을 ALE 로 바꿨고(고체 파트가 ALE 요소가 된다) LONG 덱의 `*PART-` 카드에는 엉뚱한 칸에 썼습니다(둘 다 종료 코드 0). 쌓인 둘째 파트를
대상으로 주면 「PID … not found」 로 멈췄습니다. 회귀 `test_keyword_width_ops.py` B. 같이 쓰는 파트는 옵션 꼴(`*PART_CONTACT` …)과 인클루드 안의 파트까지 셉니다
(2026-12-26 — 이 전 판은 주 덱의 맨 `*PART` 만 세어 그 파트들이 쓰는 섹션을 ALE 로 바꿨습니다 · 종료 코드 0). 회귀 `test_part_uses.py`.

### 단위 체계
t/mm/s → MPa

### 없는 파트 번호 (2026-12-22)
`ale_parts` · `fsi_pids` · `detonation.pid` 에 덱에 없는 파트 번호가 하나라도 있으면 종료 코드 1 이고 산출을 쓰지 않습니다(이 전 판은 `ale_parts` 의 없는
번호를 `Skipping` 이라 말하고 나머지만 바꿨고, 나머지 둘은 없는 파트를 가리키는 카드를 말없이 썼습니다 — 둘 다 종료 코드 0). `*PART_INERTIA` 처럼 옵션 꼴로 정의한 파트는
섹션을 바꿀 카드를 이 op 이 읽지 못해 역시 종료 코드 1 입니다. 못 읽은 인클루드가 있는 덱의 `fsi_pids` · `detonation.pid` 는 멈추지 않고 `[WARN]` 을 남깁니다(그 안의 파트일 수 있습니다).

### 겹친 파트 번호 (2026-12-23)
같은 PID 가 `ale_parts` 와 `fsi_pids` 에 함께 있거나 `ale_parts` 에 두 번 있으면 종료 코드 1 이고 산출을 쓰지 않습니다. 이 전 판은 앞의 것은 `[ERROR]` 한 줄을 찍고
그 파트의 커플링을 뺀 덱을, 뒤의 것은 쓰지 않는 재질과 겹친 다물질 그룹이 든 덱을 종료 코드 0 으로 냈습니다. `fsi_pids` 에 두 번 적은 PID 는 `[WARN]` 한 줄을 남기고 한 번만 씁니다
(예전엔 커플링 카드가 두 벌이었습니다).

### 솔리드 섹션이 없는 파트 · 덱에 있던 커플링 (2026-12-23)
`ale_parts` 의 파트가 가리키는 `*SECTION_SOLID` 를 주 덱에서 찾지 못하면(카드가 없다 · 셸이나 두께 셸 섹션이다 · 인클루드 안에 있다) 종료 코드 1 이고 산출을
쓰지 않습니다. ALE 는 그 섹션의 ELFORM 을 바꿔야 성립하는데, 이 전 판은 경고 한 줄 뒤 유체 재질과 ALE 그룹만 넣은 덱을 종료 코드 0 으로 냈습니다. 섹션이
인클루드 안에 있으면 `flatten_includes: true` 로 펼치십시오.

`fsi_pids` 를 주면 덱에 있던 `*CONSTRAINED_LAGRANGE_IN_SOLID` 를 모두 지우고 새로 짓습니다(두 번 돌려도 겹치지 않게). 동작은 예전 그대로이고, 이제 지운 수와
구조 · 유체 번호를 `[WARN]` 으로 말합니다. `fsi_pids` 가 없으면 덱의 커플링을 그대로 둡니다. 회귀 `test_ale_section_required.py`.

### 2차 솔리드의 파트 (2026-12-23)
`ale_parts` 의 파트에 2차 요소(20 · 10 · 27 · 64 … 절점 카드 — `*ELEMENT_SOLID_H20` · 옵션 없는 옛 꼴 · 인클루드 안의 요소도)가 있으면 종료 코드 1 이고 산출을 쓰지
않습니다. 이 op 은 섹션의 ELFORM 만 바꾸고 요소 카드는 고치지 않아, 이 전 판은 8 절점 요소식 아래 2차 카드가 남은 덱을 종료 코드 0 으로 냈습니다(옛 꼴 20 절점 카드는
둘째 줄이 다음 요소로 읽힙니다). 먼저 elform 으로 1차로 내린 뒤(육면체 `target_elform: 1` · 사면체 `target_elform: 10`) 그 덱에 ale 을 돌리십시오. LS-DYNA 가 읽으며
2차로 올리는 변환 옵션(`_H8TOH20` · `_TET4TOTET10` …)도 같습니다 — 키워드에서 그 옵션을 떼십시오. 구조 쪽(`fsi_pids`)의 2차 파트는 막지 않습니다. 회귀
`test_ale_second_order.py`.

### 인클루드 마스터 덱 (2026-10-16 실측)
ale 은 **주 덱만 고쳐 쓴다.** `*PART` 가 `*INCLUDE` 안에 있는 마스터 덱이면 그 파일 이름을 말하고 멈춘다(rc 1 · 산출 없음). 조용히 틀린
덱을 내지는 않는다. 파트가 든 파일을 `model` 로 지목하고, 마스터 덱이 그 산출을 인클루드하게 바꿔 쓴다. 분석 op
(info · modelmeta · 그림 셋)이 닫힘을 읽게 된 것과 달리, 덱을 고쳐 쓰는 op 은 인클루드 안의 카드를 고칠 길이 없다.

---

## 36. stabilize — Explicit 솔버 안정화

### 용도
Explicit 솔버의 안정성을 단계적으로 강화하는 **12단계 누적 시스템**입니다.

### 사용법

```bash
KooRemapper.exe stabilize <config.yaml>
```

### YAML 형식

```yaml
model: model.k
output: stabilized.k
stabilize: explicit
level: 6               # 1 ~ 12
```

### 레벨 시스템


**표 36-1. stabilize 레벨 — 레벨별 주요 변경.**

| Lv | 주요 변경 |
|----|----------|
| 1 | 에너지 추적 활성화 |
| 2 | 정확도 향상 (INN=4) |
| 3 | TSSFAC 0.80 |
| 4 | IHQ=4 (hourglass) |
| 5 | 셸 요소 설정 (자동 감지) |
| 6 | 접촉 soft stage 1 |
| 7 | TSSFAC 0.67 + bulk viscosity 강제 |
| 8 | 핀볼 SOFT=2 + Card C IGNORE |
| 9 | IHQ=6 Belytschko-Bindeman |
| 10 | TSSFAC 0.60 |
| 11 | ERODE (대화형) |
| 12 | 최대 보수적 설정 |

각 레벨은 **이전 레벨을 포함**합니다 (누적 적용).

**ERODE 확인**(2026-12-23) — 11 · 12 단계와 `erode:` 는 해석 가운데 요소를 지우게 하므로 `confirm_erosion: true` 가 있어야 묻지 않고 넣습니다. 없으면
터미널에서는 `Apply ERODE? [y/N]` 를 묻고, 표준 입력이 터미널이 아니면(파이프 · 플랫폼 잡) 묻지 않고 물음의 기본값 N 으로 갑니다 — 그 단계의 나머지 설정은
그대로 쓰고 ERODE 만 빼며 `[WARN]` 으로 말합니다(종료 코드 0). 이 전 판은 열어 둔 파이프에서 답을 끝없이 기다렸습니다. 파이프로 `y` 를 넣던 쓰임은 더는 듣지
않습니다. 회귀 `test_stabilize_no_prompt.py`.

`erode: 0`(끄기)은 묻지 않고 그대로 씁니다 — 확인은 요소를 지우는 쪽에만 있습니다(2026-12-23). 이 전 판은 0 도 물었고, 터미널이 아니면 그 0 을 빼서 덱에
켜져 있던 ERODE 가 켜진 채 남았습니다(종료 코드 0).

**음수**(2026-12-26) — 수 칸(`tssfac` · `ihq` · `hgen` …)에 음수를 적으면 쓰지 않습니다. 적지 않은 것으로 보고 레벨의 값을, 그 레벨이 정하지 않는 칸이면 덱의 값을 쓰며
`[WARN]` 한 줄로 그 키와 값을 말합니다. 산출은 전과 같습니다 — 이 전 판은 말없이 버려 `tssfac: -0.8` 처럼 부호를 잘못 적은 것을 알 수 없었습니다. `irnxx` 만 음수(-1 · -2)가
뜻이 있는 값이라 적은 대로 씁니다.

0 보다 큰 수만 쓰는 칸은 다른 명령에도 있고, 음수를 적으면 같은 꼴로 말합니다.

**표 36-2. 음수를 쓰지 않고 `[WARN]` 으로 말하는 칸.**

| 명령 | 칸 |
|------|----|
| `stabilize` | 수 칸 모두(`irnxx` 는 -1 · -2 를 빼고) |
| `implicit` · `relax` | 29장 · 31장의 목록 |
| `database` | `dt` · `dt_plot` · `dt_thdt` · `dt_dump` |
| `cnrb2solid` | `num_circum_nodes` · `head_offset_r` |
| `matdb` | `damping_target_freq_hz`(`damping_freq_hz`) |
| `restack` | `element_size` · `layers[].num_elements` |
| `offset` | `new_pid` · `new_secid` · `new_mid` · `czm_part_id` · `czm_mid` · `shell_thickness` · `node_id_max` · `element_id_max` |
| `convert` | `elform` |
| `indent` · `formstrain` | `shell_thickness` |
| `merge` | `layers` · (assemble) `new_pid` · `new_mid` · `tolerance` |
| `control`(assemble) | `endtime` · `tssfac` · `ihq` · `q1` · `q2` |
| `battery` | `pouch_expand_ratio` · `target_thickness` · `geometry.capacity` |

회귀 `test_negative_ignored.py` · `test_negative_overrides.py`.

이미 있는 카드는 그 블록의 칸 폭으로 고칩니다(29장 「칸 폭」).

---

## 37. database — DATABASE 출력 제어

### 용도

LS-DYNA K-파일에 `*DATABASE_*` 출력 제어 키워드를 자동 삽입합니다.
프리셋 또는 개별 키워드 토글 방식을 지원하며, 기존 키워드는 자동으로 건너뜁니다.

### 사용법

```bash
KooRemapper.exe database <config.yaml>
```

### YAML 형식 (프리셋)

```yaml
model:  model.k
output: model_db.k
preset: drop           # all/drop/crash/static/thermal/forming/modal/minimal
dt:     0.001          # ASCII 출력 간격 (기본 0.001)
dt_plot: 0.01          # D3PLOT 간격 (기본 dt×10)
dt_dump: 5000          # D3DUMP · RUNRSF — 몇 계산 사이클마다 쓸지 (시간이 아니라 횟수)
```

`dt` 에 음수를 적으면 쓰지 않고 기본값 0.001 을 적으며 `[WARN]` 으로 말합니다(2026-12-26 — 이 전 판의 단독 명령은 `-1` 을 카드에 그대로 적었습니다). `dt: 0` 은 단독 명령이면
적은 대로 0 입니다 — LS-DYNA 는 그 카드의 파일을 쓰지 않습니다(Vol_I `*DATABASE_OPTION`). `assemble` 의 `database` 는 0 을 받지 않고 0.001 을 적으며 그렇게 말합니다.

### YAML 형식 (개별 지정)

```yaml
model:  model.k
output: model_db.k
ascii:
  glstat: true
  matsum: true
  nodout: true
  rcforc: true
binary:
  d3plot: true
  d3thdt: true
extent:
  neiph: 6             # 추가 적분점 히스토리 변수
  strflg: 1            # 변형률 텐서 출력
  sigflg: 1            # 응력 텐서 출력
  epsflg: 1            # 유효 소성 변형률 출력
```

### 프리셋 (8종)


**표 37-1. database 프리셋 — ASCII·Binary 키워드와 EXTENT.**

| 프리셋 | ASCII 키워드 | Binary | EXTENT |
|--------|-------------|--------|--------|
| `all` | 20종 전체 (glstat~massout) | d3plot, d3thdt, d3dump, runrsf | O |
| `drop` | glstat, matsum, nodout, elout, rcforc, sleout, spcforc, rwforc, nodfor, secforc, bndout, ncforc | d3plot, d3thdt, d3dump | O |
| `crash` | glstat, matsum, nodout, elout, rcforc, sleout, spcforc, rwforc, nodfor, secforc, swforc, ncforc, abstat | d3plot, d3thdt, d3dump | O |
| `static` | glstat, matsum, nodout, elout, spcforc, nodfor, bndout, secforc | d3plot, d3thdt | O |
| `thermal` | glstat, matsum, nodout, elout, spcforc, tprint, bndout | d3plot, d3thdt | O |
| `forming` | glstat, matsum, nodout, elout, rcforc, sleout, spcforc, nodfor, secforc, ncforc, swforc | d3plot, d3thdt, d3dump | O |
| `modal` | glstat, matsum, nodout, elout, spcforc | d3plot | X |
| `minimal` | glstat, matsum | d3plot | X |

### 지원 키워드

**ASCII (20종):** glstat, matsum, nodout, elout, rcforc, sleout, spcforc, nodfor, rwforc, secforc, jntforc, bndout, abstat, swforc, ssstat, deforc, disbout, ncforc, tprint, massout

**Binary (6종):** d3plot, d3thdt, d3dump, runrsf, intfor, d3drlf

> **D3DUMP · RUNRSF · D3DRLF 의 첫 칸은 시간 간격이 아니라 횟수입니다**(LS-DYNA Vol_I `*DATABASE_BINARY`). D3DUMP · RUNRSF 는 계산 사이클 몇 번마다, D3DRLF 는
> 동적 이완의 수렴 검사 몇 번마다 쓸지입니다.
>
> - `dt_dump` 에 1 이상의 정수를 주면 D3DUMP · RUNRSF 에 정수로 적습니다(`dt_dump: 100000` → `100000`. 예전에는 `1e+05` 로 적었습니다). `assemble` 의
>   `- type: database` 도 `dt_dump` 를 받습니다(2026-12-26).
> - 주지 않으면 예전처럼 시간 값(단독 `dt_plot`×10, `assemble` 은 `dt`)이 들어갑니다. 적은 값이 1 보다 작거나 정수가 아니면 그 카드와 값을 `[WARN]` 한 줄로 말합니다
>   (2026-12-26 — 예전에는 말이 없었습니다 · 종료 코드는 0 그대로).
> - D3DRLF 에는 `dt_plot` 이 들어갑니다. d3plot 과 함께 쓰는 값이라 따로 줄 키가 없으니, 산출 덱에서 그 칸을 고치십시오.
> - 기본을 몇 사이클로 둘지는 정하지 않았습니다. 회귀 `test_database_binary_cycles.py`.

### 동작
- 기존 `*DATABASE_*` 키워드를 스캔하여 중복 건너뛰기 (`[SKIP]` 표시) — 1열의 `*` 줄만 카드입니다. `*COMMENT` 글 · 제목 속 들여 쓴
  「  *DATABASE_GLSTAT」 은 카드가 아니라 그 카드를 넣습니다(2026-12-05 — 예전엔 줄을 다듬어 세어 그 카드를 빼먹었다 · assemble 의
  `- type: database` 도 같다)
- 인클루드에 든 카드와 `assemble` 의 앞 단계가 넣은 카드도 있는 카드로 봅니다(2026-12-26 — 예전에는 주 덱만 보아, 인클루드에 `*DATABASE_GLSTAT` 이 있는 덱과
  `database` 를 두 번 적은 설정에서 같은 카드를 한 벌 더 넣었습니다 · 종료 코드 0). 있는 카드의 간격 · 칸은 고치지 않습니다. 회귀 `test_database_twice.py`
- `*END` 직전에 출력 블록 삽입
- 프리셋 미지정 + 개별 미지정 시 `all` 프리셋 자동 적용

---

## 38. 키워드 제거(strip) 기능

### 개요

`implicit`, `modal`, `relax` 명령에 `strip: true` 옵션을 추가하면,
해당 명령이 관리하는 키워드를 **제거만** 하고 새 키워드는 삽입하지 않습니다.

> **참고 — 독립 `strip` op 과 구분**: 여기서 다루는 `strip: true` 는 `implicit`/`modal`/`relax`/`explicit` 명령에 붙는 옵션으로, 해당 명령 소속 키워드만 제거합니다. 이와 별개로 v1.8.0 에는 **독립 `strip` op**(`--help` 의 `[표면·재메시]` 범주)이 있어 `keywords` 리스트에 나열한 임의 키워드를 K파일에서 제거합니다(§43 추가 op 레퍼런스 참조). 둘 다 "제거만 하고 새 키워드는 삽입하지 않는다"는 점은 같습니다.

### 명령별 제거 범위


**표 38-1. 명령별 strip: true 제거 범위.**

| 명령 | strip: true 시 제거 대상 |
|------|------------------------|
| `implicit` | `*CONTROL_IMPLICIT_*` 10종 |
| `modal` | `*CONTROL_IMPLICIT_EIGENVALUE`, `_GENERAL`, `_SOLUTION`, `_SOLVER` |
| `relax` | `*CONTROL_DYNAMIC_RELAXATION`, `*DATABASE_BINARY_D3DRLF` |
| `explicit` | 위 3개 명령의 제거 대상 전부 + 가리키는 카드가 없는 SIDR=1 DEFINE_CURVE |

### strip vs explicit


**표 38-2. strip: true 와 explicit 명령 비교.**

| 구분 | strip: true | explicit 명령 |
|------|-------------|---------------|
| 범위 | 해당 명령 소속 키워드만 | 모든 비-Explicit 키워드 |
| 사용법 | 각 명령의 YAML에 `strip: true` | 별도 명령 |
| 용도 | 부분 정리 | 완전 초기화 |

---

## 39. assemble — 통합 어셈블리

### 개요

여러 오퍼레이션을 **순차적으로 적용**하는 통합 명령.
기본 모델을 로드하고 각 오퍼레이션을 순서대로 실행하며,
누적된 초기 응력을 단일 dynain 파일로 출력합니다.

```bash
KooRemapper.exe assemble <config.yaml>
```

### 공통 YAML 구조

```yaml
base_model: model.k
output: result
material:
  E: 210000
  nu: 0.3
dynamic_relaxation: true
dynain_embed: false

operations:
  - type: <op_type>
    ...
```

### 공통 특성
- **원본 키워드 보존**: `*CONTACT`, `*BOUNDARY`, `*LOAD` 등 미파싱 키워드 그대로 유지
- **`dynamic_relaxation: true`**: `*CONTROL_DYNAMIC_RELAXATION`(NRCYCK 250 · DRTOL 0.001 · IDRFLG 1)을 `*END` 앞에 적고 `*CONTROL_TERMINATION` 의 ENDTIM 을 0 으로
  둡니다(이완만 도는 덱). 덱에 이미 이완 카드가 있으면 그 카드를 쓰되, 이완을 끄는 값(IDRFLG 0 · 빈 칸 · -999)이면 그 칸만 1 로 바꾸고 경고 한 줄을 냅니다.
  2026-12-23 전에는 IDRFLG 0(Vol_I — Not active)으로 적고 덱의 꺼진 카드도 그대로 두어, SIDR 1 · 2 곡선이 없는 덱은 이완이 돌지 않았습니다(종료 코드 0).
  회귀 `test_control_blank_card.py`.
- **응력 누적**: 동일 요소에 여러 오퍼레이션 적용 시 응력 합산(`std::map` 기반). 그 요소를 뒤 단계가 지우면 종료 코드 1(아래 「초기 응력을 낸 요소를 …」)
- **초기 응력이 이미 있는 덱(2026-12-23 · 사용자 결정)**: 응력 누적은 한 번의 실행 안에서만 됩니다. 앞 실행이 낸 덱처럼 초기 응력 카드(`*INITIAL_STRESS_SOLID` ·
  `*INITIAL_STRESS_SHELL`)가 이미 있는 덱에 응력을 쓰는 op 을 또 돌리면, 옛 카드는 그대로 남고 새 카드가 더해져 같은 요소에 카드가 두 벌이 됩니다. 덱은 예전처럼
  쓰고(종료 코드 0) 「초기 응력 카드가 두 벌인 요소 N 개 …」 경고 한 줄로 수와 한 벌로 쓰는 법을 알립니다. 이 전 판은 말이 없었습니다.
  - **한 벌로 쓰는 법** — 두 단계를 한 `operations` 에 차례로 적어 초기 응력이 없던 처음 덱에서 한 번에 돌립니다. 요소마다 두 응력을 더한 카드 한 장이 나옵니다.
  - 인클루드(인클루드의 인클루드까지) 안의 카드도 셉니다. 세트로 적은 카드(`_SET`)와 길이가 맞지 않는 블록은 요소를 읽지 못한 블록 수로 말합니다. 첫 `*END` 뒤의
    카드와 앞 단계의 `strip` 이 지운 카드는 세지 않습니다. 솔리드와 셸은 번호가 같아도 다른 요소입니다.
  - 두 벌을 솔버가 더하는지 하나만 쓰는지는 재지 않았습니다. 단독 `squeeze` · `prestress` 도 같은 경고를 냅니다. 회귀 `test_initial_stress_twice.py`.
- **앞 op 이 옮긴 절점 자리(2026-12-05 · δ8a M7)**: 뒤 op 은 절점 자리를 늘 **지금 자리**(앞 op 이 옮긴 자리)로 읽습니다 — squeeze · bend ·
  indent · fillet · warpage(deform) · update 가 옮긴 뒤의 split · refine · convert(중간절점) · disconnect(사본) · restack · wrap · rbe · IGA · 다음
  squeeze 가 모두 같습니다(앞 산출 덱에 돌린 것과 같은 자리). 이 전 판은 여러 op 이 주 덱 원 자리만 읽어 squeeze 둘을 이으면 첫 squeeze 의 옮김이
  사라졌고(절점 x 3.0 · 두 걸음 3.15 — 종료 코드 0), fillet 뒤 split · refine · hex20 · disconnect · restack 이 새 절점을 옛 자리에 지었습니다.
  회귀 `test_chain_moved_nodes.py`. **cnrb2solid 도 같습니다**(2026-12-12 · δ8a M15) — 구멍 절점을 지금 자리로 읽어 볼트를 짓습니다. 이 전 판은 덱
  줄의 원 자리를 읽어 bend 뒤 볼트를 옛 구멍 자리 · 옛 고리 묶음으로 지었습니다(종료 코드 0 — 솔리드 24 · 두 걸음 236). 회귀
  `test_cnrb2solid_moved_nodes.py`. **면 · 법선 · 넓이 · 상자 · 곡률을 보는 자리도 같습니다**(2026-12-23) — `load` 의 면 고르기와 나누는 넓이 ·
  `boundary` 의 면 · `rbe` 의 면과 주 절점 자리 · `contact` 의 `facing` 과 맞닿음 찾기(`detect`) · `formstrain` 의 곡률 · `restack` 의
  `direction: auto` 가 앞 op 이 옮긴 자리를 읽습니다. 이 전 판은 이 자리들만 옮기기 전 자리를 읽어, 예를 들어 update 뒤 load 가 옛 면의 넓이로 나눈
  압력을 옛 면에 실었습니다(종료 코드 0 · 두 걸음과 다른 덱). 회귀 `test_chain_face_positions.py`.
- **절점을 지우는 단계는 앞 단계의 요소도 셉니다(2026-12-23)**: replace · restack 은 바꾼 파트만 쓰던 절점을 덱에서 지웁니다. 그 「만」 을 지금 덱으로 셉니다 — 앞
  단계(extract_surface · offset …)가 더한 셸 · 솔리드 층이 쓰는 절점은 남기고, 앞 단계가 지운 요소만 쓰던 절점은 지웁니다. 이 전 판은 읽은 덱의 요소로만 세어,
  extract_surface 뒤 restack 이 새 셸의 절점을 지운 덱(요소가 없는 절점을 가리킴)을 종료 코드 0 으로 냈고, 두 파트를 차례로 replace 하면 나눠 쓰던 절점이
  남았습니다. merge 는 예전부터 셌고, strip · disconnect · refine 은 이렇게 절점을 지우지 않습니다. 회귀 `test_chain_shared_nodes.py`. 2026-12-26 부터 replace 는 앞 단계가
  2차로 올리며 더한 중간절점도 지웁니다(이 전 판은 아무도 쓰지 않는 절점으로 남겼습니다).
- **변환 옵션 파트의 사슬(2026-12-26)**: `_H8TOH20` · `_H8TOH27` · `_H8TOH64` · `_TET4TOTET10` 파트에 1차 `elform` 과 `split` · `merge` · `refine` 을 이으면 두 걸음과 같거나, 까닭을
  말하며 종료 코드 1 입니다(elform 뒤의 refine · merge 뒤의 elform — F2-2). 셸의 `_SHL4_TO_SHL8` 파트도 그렇습니다. 이 전 판은 1차 ELFORM 의 섹션 아래 변환 옵션이 남은 덱을 종료 코드 0 으로 냈습니다. `_H8TOH20` 파트의
  `hex20` 다음 `split` 은 두 걸음처럼 종료 코드 1 이고, 섹션을 나눠 쓰는 20 절점 파트의 `restack` 은 「왕복 검증 실패」 가 아니라 「20 절점 고차 요소 파트」 라고 말합니다. 회귀
  `test_chain_element_state.py`.
- **섹션은 앞 단계가 바꾼 것을 읽습니다(2026-12-23)**: matswap 이 옮긴 섹션과 elform 이 바꾼 ELFORM 을 뒤 단계가 그대로 봅니다 — 답은 두 걸음과 같습니다. 이 전 판은
  뒤 단계가 처음 읽은 섹션을 보아 다음이 모두 종료 코드 0 이었습니다.
  - matswap 뒤의 elform · hex20 · tet10 · quad8 이 새 섹션을 고치지 않았습니다(ELFORM 이 그대로 · 2차 요소가 1차 ELFORM 의 섹션으로).
  - matswap · elform 뒤의 restack 이 새 층에 ELFORM 1 을 적었습니다. 이제 그때의 ELFORM 을 물려줍니다.
  - matswap · elform 뒤의 warpage `prestress` 가 옛 ELFORM 의 적분점 수로 응력을 적었고(ELFORM 2 에 8 점이 아니라 1 점), 셸은 matswap 앞의 두께로 셌습니다.
  - 섹션을 나눠 쓰는 파트 여럿에 elform 을 하고 그 일부만 다시 elform 하면 남은 파트의 ELFORM 까지 바뀌었습니다.

  셸의 ELFORM 을 사본 섹션에 바꾼 뒤의 warpage `prestress` 는 두께를 찾지 못해 종료 코드 1 이었는데 이제 됩니다. matswap 이 옛 섹션을 지울 때 앞 단계가 지은 사본도
  지웁니다. restack 과 warpage `prestress` 는 인클루드에만 있는 섹션의 ELFORM 도 읽습니다(이 전 판은 새 층 ELFORM 1 · 한 점). 회귀 `test_chain_section_state.py`.
- **fillet 의 매끄럽게(2026-12-23 고침)**: `smooth_iter` 는 겉 모서리를 둥글린 뒤 안쪽 절점을 이웃의 가운데로 옮깁니다. 이제 육면체 · 쐐기와, 그 둘이 든
  파트의 사면체까지 이웃으로 셉니다. 이 전 판은 육면체만 세어 쐐기뿐인 파트는 하나도 옮기지 않았고, 섞인 파트는 쐐기 · 사면체 쪽 안쪽 절점과 맞닿은
  면을 겉면으로 보아 두었습니다. 육면체의 사각 면과 사면체의 삼각 면이 만나는 경계는 면이 맞지 않아 지금도 붙들립니다. 옮기면 쐐기 · 사면체가 뒤집히는
  절점은 그 자리에 두고 수를 말합니다. 육면체뿐인 파트의 산출은 그대로이고 사면체뿐인 파트는 예전처럼 옮기지 않습니다. 회귀
  `test_fillet_smooth_mixed.py`.
- **ID 자동 관리**: 파트/섹션/노드/요소 ID 자동 발급 (충돌 방지)
- **split · fillet 이 쪼개 지운 부모를 가리키는 카드(2026-12-12 · 사용자 결정 Q1 · 10차 재검토 R1)**: split 과 fillet 의 야코비안 고침(뒤집힌
  육면체 → 사면체)은 부모를 지우고 자식을 새 번호로 짓습니다. 부모를 가리키는 카드는 정본 번호 참조(`parser/IdRefs`)의 요소 축으로 가릅니다.

  | 키워드 | 칸 | 다룸 |
  |---|---|---|
  | `*SET_SOLID` · `*SET_TSHELL`(맨 · `_TITLE` · `_COLLECT`) | 멤버(카드마다 칸 1-8) | **목록** — 부모 자리에 첫 자식, 남은 자식은 그 블록 끝에 새 줄(줄마다 여덟 칸 · 그 블록의 칸 폭) |
  | `*DATABASE_HISTORY_SOLID` · `_TSHELL`(맨 키워드) | 카드마다 칸 1-8 | **칸** — 종료 코드 1 · 목록 |
  | `*DEFINE_ELEMENT_DEATH_SOLID` · `_THICK_SHELL`(맨 · `_TITLE`) | Card 1 칸 1 | **칸** — 종료 코드 1 · 목록 |
  | `*INITIAL_STRESS_SOLID`(맨) | 세트마다 Card 1 칸 1 | **칸** — 종료 코드 1 · 목록 |
  | `*SET_SOLID_GENERATE` · `_GENERAL` · 이력 `_ID` · `_LOCAL` · `*INITIAL_STRAIN_SOLID` … | 정본이 칸 뜻을 단정하지 못함 | 종료 코드 1(「가리키지 않는다고 증명할 수 없다」 — K3 와 같은 까닭) |

  **결정 Q1 밖의 보수 규칙**(2026-12-14 U2 결정 — 동작은 12-12 판 그대로, 결정 문장이 정하지 않은 자리를 적는다) — 정본이 칸 뜻을 단정하지 못하는
  블록(`*SET_SOLID_GENERATE`(쪼갠 범위 밖을 가리켜도) · `_GENERAL` · 카드 꼴(NINT · NHISV · LARGE 로 센 줄 수)이 맞지 않는
  `*INITIAL_STRESS_SOLID(_SET)` · `*INITIAL_STRAIN_*` …)과 인클루드 안의 카드는 목록 멤버라도 자식 번호로 바꾸지 않고 종료 코드 1 · 목록입니다 —
  refine · meshfix 의 K3 와 같은 규칙입니다(가리키는지 증명할 수 없거나 고쳐 쓸 수 없는 카드를 원문 그대로 실어 없는 요소를 가리키는 덱을 내지
  않는다). 꼴이 맞는 `*INITIAL_STRESS_SOLID_SET` 은 요소가 아니라 세트를 가리켜, 그 세트(`*SET_SOLID`)의 멤버가 자식 번호로 바뀌고 종료 코드
  0 입니다(12-14 에 잼).

  인클루드 안의 카드는 고쳐 쓰지 못해 종료 코드 1 입니다(`flatten_includes: true` 로 펼치면 목록은 자식 번호로 바꾼다). 족이 다른 같은 번호
  (`*SET_SHELL` 의 1 은 셸 1)는 다른 요소라 그대로이고, 자식 없이 지운 부모(fillet 의 퇴화 육면체)를 가리키는 목록 멤버는 넣을 자식이 없어
  종료 코드 1 입니다. 글 — `[split] 쪼개 지운 요소를 가리키는 목록 멤버 3 곳(*SET_SOLID)을 자식 번호 6 개로 바꿨다` · `split: 쪼개 지운
  요소(9 개)를 가리키는 카드 가운데 고쳐 쓰지 못하는 것이 있다 — … · *DATABASE_HISTORY_SOLID(줄 120) 1 곳 · 첫 줄 121 · 요소 5`. 같은 실행의
  split → split 은 앞 split 이 목록에 넣은 자식을 손자로 바꿉니다(두 걸음과 같은 멤버). refine · meshfix · 이월 적용은 K3(가리키면 종료 코드 1 ·
  목록) 그대로입니다 — 사용자가 12-12 에 split · fillet 만 이 규칙으로 정했습니다(§17). 이 전 판은 둘 다 원문 그대로 실어 없는 요소를 가리키는
  덱을 종료 코드 0 으로 냈습니다(되읽기 `info --strict` 종료 코드 1). 실물 assemble 설정 194 에 새로 막힌 것은 없고, 덱 말뭉치(저장소 339 · `/data`
  554)에 `split`(divisions 2)을 돌리면 29 덱이 새로 종료 코드 1(초기 응력 `*INITIAL_STRESS_SOLID` 28 — 26 은 인클루드의 dynain · 초기 변형률 1)
  이고 2 덱은 목록을 자식 번호로 바꿉니다. 회귀 `test_split_fillet_removed_refs.py`(Q · 19 항 — Q-14 는 결정 Q1 밖의 보수 규칙).
- **초기 응력을 낸 요소를 뒤 단계가 지우면(2026-12-23)**: 같은 `assemble` 안에서 squeeze · bend · indent · warpage · formstrain · wrap · replace 가
  초기 응력을 낸 요소를 뒤의 refine · split · fillet(야코비안 고침) · restack · merge · replace · strip(`*ELEMENT_*`)이 지우면 종료 코드 1 입니다(덱도
  dynain 도 쓰지 않습니다) — `refine: 이 단계가 지운 요소 8 개(첫 EID 1)에 같은 실행의 앞 단계(1 단계 squeeze)가 낸 초기 응력이 있다 — …`. 응력을 새
  요소에 나눠 주지는 않으므로 **나누는(지우는) 단계를 응력을 내는 단계보다 앞에** 두십시오. 이 전 판은 `*INITIAL_STRESS_*` 가 지운 요소 번호를 그대로
  가리키는 dynain 을 종료 코드 0 으로 냈습니다(두 걸음이면 refine · split 은 그 카드를 보고 종료 코드 1). restack · merge 에 `pid_refs: warn` 을 주면
  두 걸음과 같게 `[WARN]` 한 줄만 내고 그 응력을 그대로 씁니다(덱에서 손으로 고칠 것). 요소 번호를 그대로 두는 disconnect · convert · elform 과, 응력이
  없는 파트를 나누는 것은 막지 않습니다. 거꾸로 앞 단계가 지운 요소에 뒤 단계가 응력을 내도(셸 파트를 restack 한 뒤 대상을 안 적은 formstrain) 종료 코드 1 이고
  지운 단계를 댑니다 — `formstrain: 이 단계가 초기 응력을 낸 요소 8 개(첫 EID 25 · PID 3)는 같은 실행의 앞 단계(1 단계 restack)가 지운 것이다 — …`. 대상에서
  그 파트를 빼거나, 지운 단계까지의 산출을 다음 실행의 `base_model` 로 주십시오. 회귀 `test_results_on_removed_elements.py`.
- **초기 응력을 셀 재질(2026-12-23)**: 응력을 내는 단계는 먼저 맨 위 `material:` 의 E · nu 를 쓰고, 없으면 그 파트의 재질을 찾습니다 —
  앞 단계가 더하거나 바꾼 재질(restack 의 층 · matswap · matdb), 주 덱, 인클루드의 차례입니다. 값을 읽는 재질은 `*MAT_ELASTIC` · 003
  (`*MAT_PLASTIC_KINEMATIC`) · 006 · 017(`*MAT_ORIENTED_CRACK`) · 020 · 024 · 027 입니다. 003 · 017 은 카드 1 의 E · PR 자리가 `*MAT_ELASTIC` 과 같습니다.
  017 의 Card 2(SOFT · CVELO)는 선택이라(Vol_II 2-220) 한 키워드 아래 쌓인 재질마다 그 줄이 있는지 봅니다(2026-12-26 — 이 전 판은 둘째 재질을 못 찾아 종료 코드 1 이었다).
  `*PART_CONTACT` · `*PART_INERTIA` 처럼 옵션이 붙은 `*PART` 의 파트도, 쉼표로 적은 재질 카드도 읽습니다. PR 칸이 비면 0 으로 셉니다(Vol II `*MAT_ELASTIC` 의 기본값).
  E 가 비었거나 0 · 음수이거나, E · PR 칸이 값을 모르는 매개변수(`&이름`)이거나 수가 아니면(`2.1x5`) 못 찾은 것으로 봅니다(지수 글자를 뺀 `2.1+5` 는 2.1E+05 다 — [§3.1](#31-yaml-공통-규칙-모든-op) (x)). squeeze · bend(두 `mode` 모두) · indent(`stress: true`) · replace(`prestress: true`)는 고른 파트 가운데 하나라도 재질을 못 찾으면 종료 코드 1 이고
  파일을 쓰지 않습니다 — `squeeze: 초기 응력을 셀 재질을 찾지 못했다 — PID 1: MID 1 을 정의한 *MAT 카드가 덱에도 인클루드에도 없다. …`. warpage 의
  prestress 는 예전부터 맨 위 `material:` 만 읽고 없으면 종료 코드 1 입니다. 단독 prestress 와 map 의 prestress 고리도 같은 자리에서 찾습니다([§6](#6-prestress--초기-응력변형률-계산)).
  formstrain 은 재질을 못 찾은 파트를 `[WARN]` 한 줄로 말하고 건너뛰며, 항복응력을 못 읽는 003 · 017 도 그렇습니다.
  이 전 판은 재질이 인클루드에만 있거나 값을 읽지 않는 종류면 응력이 없는 덱을, 상세 메시로 바꾼 파트는 0 인 응력을 종료 코드 0 으로 냈습니다. 여러 파트의
  bend 는 재질을 못 찾은 파트를 첫 파트의 재질로 셈했고, matswap 뒤의 squeeze 는 바꾸기 전 재질의 E 로 셈했습니다. replace 만은 파트의 재질이 맨 위
  `material:` 보다 앞섭니다(예전 그대로). 쉼표로 적은 `*MAT_024` 는 E 를 엉뚱한 칸에서 읽어 응력을 1e-9 배로 냈습니다(종료 코드 0). 회귀 `test_stress_material_lookup.py`.
- **응력을 셀 수 없는 E · nu(2026-12-26)**: 등방 후크 식은 E > 0 · -1 < nu < 0.5 에서 섭니다. 그 밖의 값으로는 셈하지도, 말없이 버리지도 않습니다. 파트의 PR 이 0.5 이상이거나 -1 이하면
  squeeze · bend · indent · replace · 단독 prestress 는 `PID 1: MID 1 의 PR 0.6 로는 응력을 셀 수 없다(-1 < nu < 0.5)` 와 종료 코드 1 이고 파일을 쓰지 않습니다. 0 과 음수(늘이면 옆으로도 늘어나는
  재질)는 그 값 그대로 셉니다. 맨 위 `material:` 의 E · nu 도 같은 범위이며, 하나만 적었거나 범위 밖이면 그 값을 말하고 종료 코드 1 입니다(E 0 에 nu 가 0 이거나 없으면 안 적은 것으로 봅니다).
  응력을 세지 않는 단계는 묻지 않고, replace 는 파트의 재질이 온전하면 묻지 않습니다. warpage 의 prestress 는 nu 가 0.5 를 넘거나 -1 이하면 종료 코드 1 입니다(안 적은 nu 는 0 입니다). 단독 squeeze,
  단독 prestress 의 `--E` · `--nu`, map 의 `prestress:` 도 같습니다. 이 전 판은 PR 0.6 으로 부호가 뒤집힌 응력을 종료 코드 0 으로 썼고(단독 squeeze 는 PR 0.5 에서 inf),
  `nu: 0` 이면 함께 준 E 까지 버리고 덱의 재질로 셌습니다. 음수 PR(-1 과 0 사이)은 replace 와 단독 prestress 가 거절했습니다.
  회귀 `test_stress_material_range.py`.
- **`&변수` 와 곡선으로 준 재질(2026-12-26)**: E · PR 칸의 `&변수` 는 덱과 인클루드의 `*PARAMETER` 값으로 풀어 셉니다. 그 이름의 정의가 여럿이면 값이 모두 같을 때만 풉니다. 정의가 없거나,
  값이 갈리거나(주 덱과 인클루드가 다른 값을 준 덱도 — LS-DYNA 는 먼저 읽은 것을 씁니다 · Vol_I 36-6), `*PARAMETER_LOCAL` 로 정의한 이름이면 이름을 말하고 종료 코드 1 입니다. 다른 이름의 정의는
  상관없습니다. `*MAT_027` 의 Card 2 에 곡선(LCID)이 있으면 A · B 는 쓰이지 않으므로(Vol II 2-279) E 를 모르는
  것으로 보고 `PID 1: MID 1(…) 의 물성은 곡선(LCID 9)이 정한다 …` 와 종료 코드 1 입니다 — 맨 위 `material:` 에 E · nu 를 주십시오. 곡선에서 E 를 셈하지는 않습니다. 이 전 판은 쓰이지 않는
  A · B 로 셈한 응력을 냈고, replace 는 `&변수` 인 PR 을 0 으로 읽었습니다(둘 다 종료 코드 0). 회귀 `test_material_curve_and_parameter.py`.
  `&` 없이 적은 식 `<p*1.0>` · `<0.3>` 도 그 값입니다(2026-12-28 — 이 전 판은 고정폭 칸의 그 식을 풀지 못해 종료 코드 1). `*MAT_027` 의 PR · A · B 와 `*MAT_VISCOELASTIC` 의 BULK · GI 가 글이면 모르는
  재질입니다(이 전 판은 027 의 PR `abc` 를 0 으로 읽어 응력을 냈습니다).
- **정의되지 않은 절점(2026-12-14 · 11차 검토 D2)**: split · refine · convert(hex20 · tet10 · quad8 · tria6) · elform 올림(16 · 17 · 23 · 셸 23 · 24)은
  대상 요소의 절점 자리(지금 자리 — 앞 op 이 더하거나 옮긴 절점 포함)에서 새 절점(자식 · 중간절점)의 자리를 셈합니다. 대상 요소가 덱에 정의되지
  않은 절점을 가리키면 짐작하지 않고 종료 코드 1 입니다(출력 없음) — `` [ERROR] refine: 대상 요소가 정의되지 않은 절점 8 개를 가리킨다(첫째 절점 9 ·
  요소 2) — 새 절점의 자리를 짐작하지 않는다. 절점이 다른 파일에 있는 조각 덱이면 그 조각을 담은 주 덱(인클루드 닫힘)에서 `flatten_includes: true`
  로 돌려라 — 출력 파일을 쓰지 않았습니다 ``. 이 전 판은 split 이 미초기화
  좌표(실행마다 다름 — 자동 방향만 `split: cannot read node N` 으로 종료 코드 1)를, 나머지는 원점 좌표의 새 절점을 지어 종료 코드 0 이었습니다
  (조각 덱 `examples/extract-parts/part2_include.k`). 덱 말뭉치(저장소 339 · `/data` 554)에 split · refine · hex20 · tet10 · quad8 · tria6 · elform
  (1 · 16 · 23 · 24 · fully_integrated_shell)을 돌리면 새로 막히는 것은 그 조각 덱 하나의 refine · hex20 · refine → split 뿐이고(split 은 자동
  방향이라 예전에도 종료 코드 1 — 글만 바뀐다), 실물 assemble 설정 194 의 종료 코드 · 산출은 같습니다. 회귀 `test_undefined_nodes_ops.py`(U · 74 항).
- **펼치지 않은 인클루드의 `*NODE`(2026-12-19 · 사용자 결정 B1 ~ B4 — 모두 (가))**: 새 번호 커서 · `flatten_includes: true` · `info --strict` 가 읽는
  같은 인클루드 닫힘(이름 여러 장 · ` +` 이음 · 중첩 · 1열 규칙 · 주 덱 폴더 먼저 · `*INCLUDE_PATH` · 주 덱 폴더 밖도)의 `*NODE` 를 자리 셈에 씁니다
  (B1). 주 덱 요소의 절점이 인클루드에만 있어도 split · refine · 차수 올림이 그 자리로 새 절점을 짓고, 산출은 펼친 덱과 요소 줄 · 절점(산출 +
  인클루드)이 같습니다 — 쓰기는 주 덱 그대로이고 인클루드 파일은 고치지 않습니다. 12-14 판은 이 꼴이 종료 코드 1(「flatten_includes: true 로」)이었고
  그 앞 판은 원점 좌표의 새 절점이었습니다.
  - 읽지 못한 닫힘(B2) — 절점이 못 찾은 인클루드 · 따라가지 않는 `*INCLUDE_TRANSFORM` 등 · 폭이 주 덱과 다른 파일(`*INCLUDE ±` 로 끌어온 파일은 그 폭으로 읽는다)에만
    있으면 종료 코드 1 에 까닭을 붙입니다 — `` <op>: 대상 요소가 정의되지 않은 절점 N 개를 가리킨다(첫째 …) — 인클루드 「x」 를 찾지 못했다 ·
    `*INCLUDE_TRANSFORM` 「y」 는 따라가지 않는다 · 「z」 는 폭이 주 덱과 달라 읽지 않는다 — 새 절점의 자리를 짐작하지 않는다 ``. `_TRANSFORM` 은
    읽지 않습니다(오프셋을 반만 읽으면 번호가 그럴듯하게 틀린다).
  - 겹친 번호(B4) — 대상 요소의 절점이 주 덱과 인클루드(또는 인클루드 둘)에 둘 다 정의돼 있으면 어느 자리인지 정하지 않고 종료 코드 1 —
    `` <op>: 절점 N 이 주 덱과 인클루드 「f」 에 둘 다 정의돼 있다(겹친 M 개) — 어느 자리인지 정하지 않는다 ``(Vol_I 「The nodal point ID must be
    unique」). 대상 밖의 겹침은 그대로 두고 `info --strict` 가 말합니다.
  - 옮기는 op(B3) — squeeze · bend · indent · warpage · fillet(+ 매끄럽게) · update · applyfold · stackwrap 평행이동 …이 인클루드에만 정의된 절점을
    옮겨야 하면 종료 코드 1 · 출력 없음 — `` <op>: 옮길 절점 N 개가 인클루드 「f」 안에 정의돼 있다(첫째 절점 …) — 주 덱만 고쳐 쓰므로 옮기지
    못한다 · `flatten_includes: true` 로 펼쳐 돌리십시오 ``(쓰기 직전에 옮긴 절점을 한 번에 본다 · 옮긴 절점이 주 덱과 인클루드에 겹쳐도 위 B4 글).
    예전엔 주 덱 *NODE 줄만 고쳐 쓰며 옮긴 자리를 말없이 버려 squeeze 가 「363 nodes」 라 말하고 아무것도 안 옮긴 덱을 종료 코드 0 으로 냈습니다
    (applyfold · update · stackwrap 은 인클루드 절점을 건너뛰어 파트가 찢겼다).
  - 말뭉치 — 덱 1,071 장 가운데 인클루드 덱 39 장 × 새 절점 op 일곱 × 펼침 끔/켬에서 산출 · 종료 코드가 이 전 판과 같습니다(주 덱 요소의 절점이
    인클루드에만 있는 실물 덱은 없다). 회귀 `test_include_nodes.py`(I-1 ~ I-6) · `test_undefined_nodes_ops.py` U-3.
  - 검토 결정(2026-12-19 · 12차 RD 적대 검토 · 사용자 「모두 권고대로」) — 아래 다섯은 위 규칙을 넓힌다.
    - 옮기는 op 의 읽지 못한 닫힘(Q1) — squeeze · bend · indent · warpage · fillet · update · applyfold · stackwrap 도 대상 요소의 절점을 지금 자리로
      못 찾으면(못 찾은 인클루드 · `*INCLUDE_TRANSFORM` · 폭이 다른 파일 안) 위 B2 글(끝이 「옮길 자리를 짐작하지 않는다」)로 종료 코드 1 · 출력
      없음입니다. 단독 squeeze 도 같습니다. 예전엔 못 찾은 절점을 원점으로 읽거나 건너뛰어 아무것도 안 옮긴 덱을 종료 코드 0 으로 냈습니다.
    - `*KEYWORD` 없는 인클루드(Q2) — 주 덱의 폭을 물려받아 그 폭으로 절점을 읽습니다(`flatten_includes: true` 의 펼치기와 한 규칙 · LS-DYNA 는
      주 덱 `*KEYWORD` 의 폭을 닫힘 전체에 쓴다). 새 번호 커서도 같은 폭으로 셉니다. 예전엔 I10 · LONG 주 덱 아래에서 「폭이 주 덱과 달라 읽지
      않는다」 로 건너뛰었습니다. 제 `*KEYWORD` 가 있는 인클루드는 그대로 제 폭입니다.
    - 겹친 번호(Q4) — 자리를 읽는 모든 op(새 절점 op · 옮기는 op · 지금 자리로 읽는 op, 면 · 곡률 · 근접 · 요소 크기를 읽는 formstrain · load ·
      boundary · rbe · contact 의 detect · 세그먼트 · facing · hfdamp selective, 볼트 자리를 읽는 cnrb2solid, 단독 contact)이 겹친 번호를 읽으면
      쓰기 앞에 위 B4 글로 종료 코드 1 입니다. 같은 파일을 두 번 인클루드한 꼴도 겹침입니다(`` … 인클루드 「f」 와 「f」 에 둘 다 정의돼 있다 ``).
      예전엔 indent · bend · wrap · disconnect · offset · iga · extract_surface · formstrain · load · boundary · rbe · contact · cnrb2solid 가 주 덱
      자리로 읽고 종료 코드 0 이었습니다.
    - 주 덱에 없는 절점(Q5 · D8) — cnrb2solid · load · boundary · rbe · formstrain · cclip 은 대상 파트 요소의 절점이 주 덱에 없으면(인클루드 안 ·
      정의 안 됨) 종료 코드 1 · 출력 없음입니다 — `` <op>: PID p 의 요소가 가리키는 절점 N 개가 주 덱에 없다(첫째 절점 n — 인클루드 「f」 안) —
      주 덱 절점으로 면 · 절점을 고르므로 그 파트를 다룰 수 없다 … ``(cnrb2solid 은 `` [cnrb2solid] CNRB PID p 의 절점 N 개가 주 덱에 없다 … `` ·
      formstrain 은 「주 덱 절점 자리로 곡률을 셈하므로」 · cclip 은 「주 덱 절점 자리로 클립 꼴을 셈하므로」). `flatten_includes: true` 로 펼치면
      지나갑니다. 예전엔 인클루드 절점의 면을 빠뜨리거나 0 개를 적용하고 종료 코드 0, formstrain 은 `Unhandled error: map::at`, cclip 은 글 없이
      종료 코드 1 이었습니다.
    - shellmap(Q3) — 평면 덱 요소의 절점이 인클루드에 있으면 `` shellmap: 옮길 절점 N 개가 인클루드 「f」 안에 정의돼 있다 … `` 로 종료 코드
      1 입니다(§5).
    - C 결정(2026-12-19 · 사용자 「이번 판에 고침」) — disconnect · offset · wrap 도 대상 절점을 못 찾으면 위 B2 글로 종료 코드 1(C1 · §19 · §22 ·
      §33), tetremesh 는 주 덱 요소의 절점이 인클루드에 있으면 shellmap 과 같은 틀의 글로 종료 코드 1(C2 · §43.8), `flatten_includes` 키가 없는 stackwrap
      의 B3 · B2 글 꼬리는 「닫힘을 펼친 한 파일을 주십시오(strip 의 flatten_includes: true 로 펼친다)」(C3 · §44.5), hfdamp selective 는 덱 칸을
      정직하게 읽는다(C4 · §43.4).
    - 회귀 `test_include_nodes_review.py`(R-1 ~ R-11).
- **새 절점의 부모 절점 규칙(2026-12-19 · 사용자 결정 K23 — pyKooCAE 운영 시험 목록 K23)**: convert(tet10 · hex20 · quad8 · tria6) · elform
  올림(16 · 17 · 23 · 셸 23 · 24) · refine(솔리드 · 셸 · 1:2 · 1:3) · split 이 지은 새 절점은 덱을 쓸 때 절점을 가리키는 카드에 들어갑니다. 결정 —
  「새 절점을 낳은 부모(모서리 두 끝 · refine · split 은 그 면 · 요소의 꼭짓점)가 모두 든 목록 절점 세트에 새 절점을 넣고, *INITIAL_VELOCITY_NODE 는
  부모 값의 평균으로 · *BOUNDARY_SPC_NODE 는 부모가 함께 막은 자유도로 줄을 더한다. 그 세트를 *LOAD_NODE_SET 이 쓰면(총 힘이 커진다) 그 세트는
  두고 경고, 그 밖의 절점 줄 카드(하중 점 · 이력 · 구속)와 범위 꼴 세트(GENERATE)는 그대로 두고 경고 한 줄.」 부모는 새 절점이 선 가장 작은 꼴의
  꼭짓점입니다 — 모서리 위(중간절점 · refine 의 모서리 가운데 · 1/3 · 2/3 자리 · split 의 모서리 위 절점)면 그 두 끝, 면 안(refine 의 면 가운데 ·
  면 안 절점 · 셸 가운데)이면 그 면의 꼭짓점, 요소 안(refine 의 몸 가운데 · 몸 안 절점)이면 그 요소의 꼭짓점입니다.

  | 카드 | 다룸 |
  |---|---|
  | 목록 절점 세트(`*SET_NODE` · `_LIST` · `_LIST_SMOOTH` · `_TITLE`) | 부모가 모두 든 세트에 넣는다 — 블록 끝에 새 줄(줄마다 여덟 칸 · 그 블록의 칸 폭). 그 세트를 쓰는 `*BOUNDARY_SPC_SET` · `*INITIAL_VELOCITY` · `*CONSTRAINED_NODAL_RIGID_BODY` · `*DATABASE_HISTORY_NODE_SET` … 이 새 절점에도 걸린다 |
  | `*INITIAL_VELOCITY_NODE` | 부모 모두에 줄이 있고 ICID 가 같으면 부모 값(VX · VY · VZ · VXR · VYR · VZR)을 부모 안 보간으로 셈해 줄을 더한다(사용자 결정 B4 — 모서리는 선형 · 면은 쌍선형 · 요소는 삼선형 가중 · 가운데 절점은 산술 평균과 같고 1/3 자리에서 강체 회전도 맞는다) — 그 카드의 마지막 블록 끝. 부모 일부에만 줄이 있거나 ICID 가 다르면 줄 없이 경고(결정 B1) |
  | `*BOUNDARY_SPC_NODE` | 부모가 함께 막은 자유도(절점마다 줄의 합 → 부모끼리 교집합)가 하나라도 있고 CID 가 같으면 그 자유도로 줄을 더한다. 부모 일부에만 줄이 있으면 함께 막은 자유도가 없어 줄을 더하지 않는다(고정 면에서 나가는 모서리의 가운데 절점) |
  | `*NODE` 의 TC · RC | 부모가 **모두** 막은 자유도를 새 절점 줄의 TC · RC 에 적는다(2026-12-23 — 코드를 x · y · z 로 풀어 교집합: `4`(xy) 와 `6`(zx) 이면 `1`(x)). 콘솔은 `<op>: 새 절점 N 개의 *NODE 줄에 부모가 함께 막은 자유도(TC · RC)를 적었다`. TC 로 막은 부모와 SPC 로 막은 부모는 합치지 않는다(각 카드의 자유도만 견준다). 이 전 판은 고정 면의 새 절점이 풀렸다(종료 코드 0) |
  | `*LOAD_NODE_SET` · `_ONCE` 이 쓰는 세트(`*SET_NODE_ADD` · `_INTERSECT` · GENERAL `SET_NODE` 로 품은 세트 포함) | 그대로 · 경고 — 넣으면 총 힘이 커진다(Vol_I `*LOAD_NODE` 「each node in a set」). SPC · 초기 속도가 같은 세트를 써도 그대로 |
  | 그 밖의 절점 줄 카드 — `*LOAD_NODE_POINT` · `*DATABASE_HISTORY_NODE` · `_ID` · `_LOCAL` · `*CONSTRAINED_EXTRA_NODES_NODE` · `*BOUNDARY_PRESCRIBED_MOTION_NODE` · `*ELEMENT_MASS` · `*BOUNDARY_SPC_NODE_ID` · `_BIRTH_DEATH` · `*CONSTRAINED_INTERPOLATION`(ITYP 0 의 독립 절점 · 종속 절점) · `*INITIAL_TEMPERATURE_NODE` · `*BOUNDARY_TEMPERATURE_NODE` · `*LOAD_THERMAL_CONSTANT_NODE` · `_VARIABLE_NODE` · `*CONSTRAINED_LINEAR_GLOBAL` · `_LOCAL` · `*CONSTRAINED_SPOTWELD` | 그대로 · 부모 모두를 가리키면 경고 한 줄(2026-12-20 넓힘 — 온도 절점 카드는 경고만 · 결정 Q3. 칸 자리는 정본 `noderefs::find` — 이 전 판은 앞의 일곱만 보고 보간 구속 · 온도 카드는 말 없이 지나갔다) |
  | `*CONSTRAINED_INTERPOLATION` ITYP 1 의 독립 절점 세트(`_ADD` · `_INTERSECT` · GENERAL `SET_NODE` 로 품은 세트 포함) | 그대로 · 경고 — 넣으면 독립 절점의 가중이 바뀐다(RBE3 · 2026-12-20 · 사용자 결정 Q2 — 이 전 판은 말 없이 넓혔다) |
  | 넣은 새 절점이 그 세트 절점만으로 이룬 겉면 위가 아닐 때 | 넣고 그 수를 경고 한 줄 — 부모 꼴(모서리 · 면 · 요소)을 담는 덱 겉면(파트마다 한 번만 나온 면 · 셸은 그 요소) 가운데 꼭짓점이 다 그 세트에 든 것이 없다(얇은 파트의 윗면 · 바닥 세트면 안쪽 절점 · 2026-12-20 · 사용자 결정 Q1). 부모가 같은 실행의 앞 op 이 지은 절점이면 세지 않는다. 그 파트의 꼭짓점을 모두 품은 덩어리 세트는 안쪽 절점이 드는 것이 뜻대로라 세지 않는다(사용자 결정 G2) — 덩어리로 보는 것은 안쪽 꼭짓점(겉면에 없는 꼭짓점)이 있는 파트뿐이다(한 겹 판은 모든 꼭짓점이 겉면이라 그 세트가 윗면 · 바닥 세트와 같은 꼴이어서 말한다) |
  | 매개변수(`&`) 칸이 든 절점 세트 | 그대로 · 부모가 그 세트의 읽힌 멤버에 걸릴 때만 경고 · 실행에 한 번(2026-12-20 · 검토 D3 — 이 전 판은 부모와 상관없이 처리마다 말했다) |
  | 범위 꼴 세트(`*SET_NODE_LIST_GENERATE` · `_INCREMENT`) · `*SET_NODE_COLUMN` · `*SET_NODE_GENERAL` 의 NODE 줄 | 그대로 · 경고 한 줄(범위가 새 번호까지 덮으면 이미 들었다 · GENERAL 의 PART · BOX · SET_SOLID … 꼴은 LS-DYNA 가 새 요소로 다시 모은다) |
  | 펼치지 않은 인클루드의 세트 | 그대로 · SID · 파일 · 수를 경고 — `flatten_includes: true` 로 펼치면 넓힌다(결정 B2) |
  | 부모의 IV · SPC 절점 줄이 펼치지 않은 인클루드에만 | 주 덱의 그 카드 블록(없으면 새 블록 — 첫 `*END` 앞)에 더한다 — 절점 줄은 번호로 묶이지 않아 어느 파일에 있어도 함께 읽힌다(결정 B2) |
  | 이미 그 세트에 든 · 줄이 있는 새 절점 | 다시 넣지 않는다(restack 의 같은 자리 옮기기가 먼저 넣은 것) |

  `*INITIAL_VELOCITY` · `*INITIAL_VELOCITY_GENERATION`(STYP 3)은 그 세트를 넓히면 저절로 새 절점에 걸리고, GENERATION 의 파트 · 파트 세트
  꼴(STYP 1 · 2)은 LS-DYNA 가 새 요소의 절점까지 모아 이미 덮습니다. 같은 실행의 앞 op 이 지은 새 절점이 뒤 op 의 부모면 지은 차례대로
  넓힙니다(split → split). 넓히는 때는 그 처리가 끝날 때입니다(단독 op 은 덱을 쓸 때) — 앞 op 이 덧붙인 세트(boundary · rbe 의 절점 세트)는
  넓히고, 뒤 op 이 지을 세트는 보지 않습니다(앞 산출을 다음 `base_model` 로 돌린 두 걸음과 같다 — 사용자 결정 F3-2 · hex20 → boundary 는 boundary 가
  고른 2차 면의 중간절점을 그 SPC 세트에 넣는다 — 결정 D1 · §27). 종료 코드는 그대로이고
  글은 처리마다 요약 한 줄과 경고입니다 — `hex20: 부모 절점 규칙 — 새 절점 33 개 · 목록 절점 세트 2 개에 +45(SID 1 +33 · SID 2 +12) ·
  *INITIAL_VELOCITY_NODE 줄 +33 · *BOUNDARY_SPC_NODE 줄 +12` · `[WARN] hex20: 절점 세트 SID 5 는 *LOAD_NODE_SET 이 쓴다 — 부모가 모두 든 새 절점
  12 개를 넣지 않았다(넣으면 총 힘이 커진다 · 세트는 그대로)`. 이 전 판은 새 절점이 그 어디에도 들지 않았습니다(종료 코드 0 — hex20 은 바닥 고정
  면의 새 중간절점 12 개가 풀리고 새 절점 33 개에 덱의 낙하 속도가 없었다). disconnect · restack · offset · tetremesh 처럼 다른 꼴(절점 하나의 사본 ·
  기둥 · 새 형상)은 12-19 결정으로 이렇게 갈립니다 — **disconnect(full · czm · mefem)의 사본**은 원 절점 하나를 부모로(가중 1) 같은 규칙을 따라
  원 절점의 세트 · IV 값 · SPC 자유도를 받고(결정 A1), **restack 의 새 층 경계면 · 셸 층 절점**은 기둥 두 끝(아랫면 절점 · 윗면 절점)을 부모로 같은
  규칙을 따릅니다(결정 A2 — IV 는 기둥 위 선형 보간 · 같은 자리 옮기기 1 건은 그대로). **새 형상을 짓는 op**(offset · replace · cnrb2solid · cclip ·
  meshfix · tetremesh 의 tetgen)은 새 절점을 넣지 않고, 원천 절점(돋은 원천 파트 · 바꾼 파트 · 바꾼 CNRB 의 구멍 절점 · 다시 짠 파트)이 목록 세트 ·
  IV · SPC 줄에 있었으면 `[WARN] <op>: 새 형상의 새 절점 N 개는 절점 세트 · *INITIAL_VELOCITY_NODE · *BOUNDARY_SPC_NODE 에 넣지 않았다 — 원천 절점이
  목록 세트(SID …) · …에 있었다(경계 조건 · 초기 속도를 새 절점에 따로 주십시오 · 사용자 결정 A4)` 한 줄을 냅니다(rbe · cnrb2spring 의 주 절점은
  말하지 않는다 · cnrb2solid 는 바꾼 CNRB 자신의 세트를 세지 않는다 · cad_solid_merge 는 원천 절점이 없고 apply_carryover_plan 은 바꿀 PID 의 절점을
  가리키는 카드가 있으면 이미 종료 코드 1). 이 경고는 **남는** 원천 절점의 것입니다 — replace · cnrb2solid 가 **지운** 절점을 세트 · IV · SPC … 가
  가리키면 경고가 아니라 목록과 종료 코드 1 이고 덱을 쓰지 않습니다(사용자 결정 12-22 — A4 보다 앞선다 · §39.1 · §43.3). **fillet** 이 변환 옵션 육면체(`_H8TOH*`)를 `_TET4TOTET10` 사면체로 나누면 그 부모의 절점이 목록 세트 · SPC
  에 있을 때 `[WARN] fillet: 변환 옵션 부모(_H8TOH*) N 개를 _TET4TOTET10 사면체로 나눴다 — …` 한 줄을 냅니다 — LS-DYNA 는 `_TET4TOTET10` 이 지을
  중간절점을 세트에 넣지 않는다(Vol_I *ELEMENT_SOLID Remark 1 — `_H8TOH20` 의 것은 넣는다 · 결정 A5). tetremesh localimprove 의 나눔 절점은 산출이 메시만이라
  같은 규칙으로 셈만 해 원본 카드에 더할 것(세트 SID · 새 절점 수 · IV · SPC 줄 수)을 `[WARN]` 목록으로 말합니다(결정 A3-2 · §43.8). 회귀
  `test_new_node_refs.py`(K) · `test_refine_review_1223.py`(C — TC · RC) · 단위 `test_NewNodeRefs.cpp`.
- **앞 op 이 더한 요소를 뒤 op 이 다시 고칠 때(2026-12-05 · δ8a M1 · M2)**: split · fillet 의 야코비안 고침 · disconnect(full · czm · mefem)는
  같은 실행의 앞 op 이 더한 요소(쪼갠 자식 · 사면체 자식 · 맨 두께 셸의 자식 · disconnect full 이 같은 EID 로 다시 넣은 요소)도 주 덱 요소처럼
  대상으로 보고, 앞 산출 덱에 그 op 을 돌린 것(두 걸음)과 같은 산출을 냅니다 — 앞 세대는 덱에 남지 않고, 손자도 부모의 변형(`_ORTHO` 의 A · D ·
  변환 옵션) · 두께 셸을 받습니다. 이 전 판은 앞 세대가 덱에 남아 요소가 겹쳤고(split→split 솔리드 18 · 두 걸음 14 · split→disconnect full 은
  같은 EID 두 번 — 종료 코드 0), fillet 이 앞 op 의 자식 육면체를 사면체로 나누면 맨 사면체로 써 `_ORTHO` 의 A · D 가 글 없이 사라졌습니다.
  disconnect full 은 앞 op 이 지은 새 파트(offset · restack 의 층 · fillet 의 사면체 파트 — 그 `*PART` · 섹션은 덧붙인 블록에 있다)의 섹션도
  `*SECTION_SOLID_PERI` 로 바꿉니다(2026-12-12 · 10차 재검토 R7 — 이 전 판은 요소만 떼고 섹션은 ELFORM 1 그대로였다 · 종료 코드 0 · §19).
  **앞 op 의 요소를 읽지 못하는 뒤 op 은 종료 코드 1 입니다**(2026-12-05 · 사용자 결정 F2-2) — 앞 op 이 더한 요소(쪼갠 자식 · 사면체 자식 ·
  새 층)를 refine · tet10 · extract_surface · convert(hex20 · quad8 · tria6 · tet10) · elform 이 고쳐야 하거나(그 op 이 다루는 꼴의 요소일 때),
  앞 op 이 차수를 바꾼 요소(convert · elform 올림 · 내림 · offset 의 2차 층)를 refine · elform · disconnect czm · mefem 이 고쳐야 하면
  `[ERROR] <op>: 같은 실행의 앞 op(<이름>)이 더한 요소 N 개(PID … · 첫 EID …) 가 대상에 있다 — <op> 은 그 요소를 읽지 못한다. assemble 을 둘로
  나눠(앞 산출을 다음 base_model 로) 돌리십시오` 로 멈추고 아무것도 쓰지 않습니다. elform 의 「새 층」 에는 앞 op 이 지은 새 파트(주 덱 `*PART`
  에 없는 PID)도 듭니다 — 「전부」 · `target_pid` 둘 다(2026-12-12 · 10차 재검토 R4 · §18). 앞 op 이 이미 2차로 올린 요소는 convert 가 「already
  second-order — unchanged」 로 건너뜁니다. 이 전 판은 그런 잇기에서 일부만 고친 덱을 종료 코드 0 으로 냈습니다(split → refine 「no eligible
  elements found」 · refine(셸) → quad8 의 4 절점 자식이 ELFORM 23 아래 · quad8 → elform 2 의 8 절점 카드가 ELFORM 2 아래 · hex20 → czm 이 1차
  면으로 접착 요소). 165 칸 잇기 표(앞 op 열하나 × 뒤 op 열다섯)에서 한 번에 돌린 산출은 칸마다 두 걸음과 같거나 종료 코드 1 입니다(종료 코드 0
  으로 다른 칸 0). 회귀 `test_chain_added_elements.py` · `test_chain_refusal.py`.
  **막지 않는 잇기**(2026-12-09 · 사용자 결정 F3-1) — disconnect czm · mefem 은 앞 op 이 차수를 바꾼 요소에서만, extract_surface 는 앞 op 이
  더한 요소에서만 종료 코드 1 입니다. 지금 두 걸음과 같은 산출을 내는 잇기 — 앞 op 이 더한 요소 → czm · mefem(저장소 예제
  `examples/disconnect/restack_czm.yaml` 은 restack 이 새 층을 더한 뒤 czm — 종료 코드 0 · 예제 산출과 바이트 같다 · 두 걸음과도 같다) · 앞 op 이
  차수를 바꾼 요소 → extract_surface(2차 솔리드 면도 4 절점 셸) — 는 막지 않습니다. 회귀 `test_chain_not_refused.py`.
  **표에 없던 op 도 같은 규칙입니다**(2026-12-12 · 사용자 결정 F3-2) — 앞 op(split · refine 이 더한 솔리드 · 셸 / hex20 · quad8 이 차수를 바꾼
  요소) × 뒤 op 서른여섯 꼴의 180 칸 표를 재어 못 읽는 op 에 같은 검사를 붙였습니다. 못 읽어 종료 코드 1 — restack(더한 요소 · 차수를 바꾼
  요소) · offset(더한 솔리드 · 차수) · boundary · load · rbe(면 · 절점 고르기가 주 덱 요소만 — 더한 요소) · merge · replace(더한 요소) ·
  warpage(더한 요소 — 초기 응력을 짓지 않는다 · `mode: deform` 이면 차수를 바꾼 요소도) · strip(요소 · 절점 키워드를 지울 때 더한 요소 ·
  `*NODE` 면 차수를 바꾼 요소의 중간절점도) · contact(면을 읽는 detect · 세그먼트 · facing create — 더한 요소) · generate(모델을 새 상자로 바꾼다
  — 더하거나 차수를 바꾼 요소가 하나라도 있으면) · hfdamp(`mode: selective` — 덱 줄의 요소 크기만 본다) · squeeze(차수 — 올린 요소의 중간절점을
  옮기지 않는다) · indent(더한 셸 · 차수) · bend(더한 셸 · `mode: deform` 이면 차수) · wrap · formstrain(더한 셸). 읽어 두 걸음과 같다 —
  squeeze · indent · bend · wrap 의 더한 솔리드 · offset 의 더한 셸 · iga · update · battery(더한 번호 위로) · 파트 번호만 쓰는 contact create ·
  hfdamp global. 요소를 고치지 않는 op(matswap · database · control · identity · 요소 밖 키워드의 strip · cnrb2solid)은 해당 없음입니다. matdb 는
  앞 op 이 덧붙인 `*MAT` 블록 · 새 파트도 읽고 바꿔 두 걸음과 같습니다(2026-12-12 · 사용자 결정 Q2 · §24 「앞 op 이 덧붙인 재질 · 새 파트」 — 이 전
  판은 「해당 없음」 이라 적었지만 그 재질 · 파트를 빼고 종료 코드 0 으로 두 걸음과 다른 덱을 냈다 · 10차 재검토 R2). 넣는 카드(열팽창 · 감쇠 세트)는
  주 덱의 첫 `*END` 앞이라 뒤 merge · restack 이 그 PID 를 옮기고 훑습니다 — 블록 차례만 다를 수 있습니다(11차 검토 D1 · 2026-12-14).
  이 전 판은 그런 잇기에서 종료 코드 0 으로 두 걸음과 다른 덱(옛 면의 세그먼트 · 더한 요소에 없는 초기 응력 · 옛 자리의 중간절점 · 더한 요소만
  남은 strip · 옛 20 절점 카드가 묻은 generate 상자)을 내거나 엉뚱한 글로 멈췄습니다(`Part 1 not found for restack` · `Part 3 not found for
  indent`). 표의 180 칸은 이제 모두 두 걸음과 같거나 정직한 종료 코드 1 입니다(종료 코드 0 으로 다른 칸 0 · 예전 59 칸). 회귀
  `test_chain_more_ops.py`.
  **앞 op 이 지은 새 파트**(offset 의 새 층처럼 주 덱 `*PART` 에 없는 PID)를 대상으로 받는 op 도 같은 표(72 칸)로 쟀습니다 — 그 파트를 찾지
  못하는 formstrain · matswap(`swap_all` 이면 말없이 빼던 것도) · iga · offset(원천)은 F2-2 글로 종료 코드 1 이고(예전엔 `target PID 10 not found` ·
  `PID 10 not found in model` · `part 10 has no elements` · `Source PID 10 not found` 로 멈추거나 iga 가 솔리드 층에 종료 코드 0 으로 다른 박스),
  squeeze · indent · bend · wrap 은 새 솔리드 파트를 읽어 두 걸음과 같습니다. strip 은 앞 op 이 덧붙인 카드(`*MAT` · `*SECTION` · `*SET` 블록 ·
  섹션 사본)가 지울 키워드에 걸리면 종료 코드 1 입니다(`strip: 같은 실행의 앞 op 이 덧붙인 카드(*MAT_ELASTIC 1 블록)가 지울 키워드에 걸린다 — …` ·
  예전엔 그 카드가 남은 덱을 종료 코드 0). 앞 단계가 낸 초기 응력(`*INITIAL_STRESS_SOLID` · `*INITIAL_STRESS_SHELL`)도 덧붙인 카드로 봅니다
  (2026-12-26 — `.dynain` 으로 따로 나가는 것도 같습니다 · 이 전 판은 그 응력이 남은 덱을 종료 코드 0). 덱에 있던 응력만 지우려면 strip 을 응력을 내는 단계보다 앞에 둡니다.
  덧붙인 블록 안의 키워드 줄을 모두 봅니다(2026-12-12 · 10차 재검토 R5) — 한 블록에 키워드가 여럿일 수
  있습니다(restack 층의 `*MAT` + `*SECTION` + `*PART` · fillet 사면체 파트의 `*SECTION` + `*PART` · 층 재질 `*MAT_ELASTIC` + `*MAT_ADD_EROSION`).
  이 전 판은 블록의 첫 키워드만 보아 둘째 키워드(`*PART` · `*MAT_ADD_EROSION`)를 지우면 종료 코드 0 으로 그 카드가 남은 덱을 냈습니다.
  거꾸로 strip 뒤의 op 은 남은 카드를 다시 읽습니다(2026-12-23 고침). 그래서 지운 요소 · 절점 · 파트 · 섹션 · 재질을 보지 않고, 답은 두 걸음과
  같습니다(새로 붙이는 번호만 다를 수 있습니다). 이 전 판은 처음 읽은 메시를 그대로 써서 `*ELEMENT` 를 지운 뒤의 refine · split · merge …
  가 지운 요소를 되살렸고, `*NODE` 를 지운 뒤의 load 가 없는 절점을 가리키는 세그먼트를 종료 코드 0 으로 냈습니다. 회귀 `test_strip_then_ops.py`.
  **덧붙인 카드의 번호도 셉니다**(2026-12-12 · δ8a M16) — load · contact · boundary · rbe · cnrb2solid · matswap 의 세트 · 곡선 · 접촉 · ICID ·
  모래시계 번호 커서가 같은 실행의 앞 op 이 덧붙인 카드(offset 의 tied 세트 · 접촉, restack 의 셸 계면 세트 …)의 번호 위에서 냅니다. 이 전 판은 덱
  줄 · 인클루드만 세어 offset(셸 · tied)의 `*SET_SEGMENT` 1 · 2 를 뒤 contact · load 가 다시 냈습니다(종료 코드 0 — 같은 번호의 세트 두 벌 ·
  되읽기 strict 종료 코드 1 · 두 걸음은 3 · 4). 회귀 `test_added_card_ids.py`.
  **disconnect 뒤에 이어 도는 op 도 같은 규칙입니다**(2026-12-22 · 사용자 결정) — disconnect mefem · czm(과 full 가운데 `_ORTHO` · `_DOF` 처럼 제 카드에서
  절점 줄만 고치는 요소)이 나눈 요소의 새 연결은 덱을 쓸 때 들어가, 뒤 op 은 나누기 앞의 연결을 읽습니다. 그 요소를 읽어야 하는 op 은
  `[ERROR] <op>: 같은 실행의 앞 op(disconnect mefem)이 절점을 나눈 요소 N 개(PID … · 첫 EID …) 가 대상에 있다(대상과 맞닿아 있다) — <op> 은 나눈
  연결을 읽지 못한다. assemble 을 둘로 나눠(앞 산출을 다음 base_model 로) 돌리십시오` 로 종료 코드 1 이고 아무것도 쓰지 않습니다.
  - 대상 파트에 나눈 요소가 있으면 — squeeze · indent · refine · fillet · offset · extract_surface · bend(`mode: deform`) · warpage(`mode: deform`) ·
    convert 와 elform(그 요소의 차수를 올리거나 내릴 때만) · load · boundary · rbe(있는 세트를 쓰는 `select: set` 은 아님) · contact(면을 읽는 detect ·
    세그먼트 · facing create).
  - 대상 파트나, 나누기 앞에 대상과 맞닿아 있던 파트에 있으면 — replace · restack · merge · disconnect(mefem 뒤에는 모든 모드 · czm 뒤에는 czm · mefem).
  - 어디든 하나라도 있으면 — generate · `*NODE` 를 지우는 strip.
  막지 않는 op(split · formstrain · iga · update · battery · wrap · matswap · matdb · control · database · 파트 번호만 쓰는 contact create · 응력만 싣는 bend ·
  warpage · 같은 차수의 elform · czm 뒤의 full …)은 두 걸음과 같은 덱을 냅니다. 이 전 판은 이 잇기에서 종료 코드 0 으로 두 걸음과 다른 덱을
  냈습니다(mefem → squeeze 는 나눈 절점이 제자리에 남고, mefem → refine 은 나눈 면이 다시 붙고, mefem → load 는 나누기 앞 절점에 하중을 걸었다).
  덱 아홉 꼴 × 나누기 둘 × 뒤 op 여든 꼴(5372 칸)에서 종료 코드 0 으로 다른 칸이 1388 에서 0 이 됐습니다. 대상에 나눈 요소가 있으면 그 op 이
  실제로 닿지 않는 자리(경계 반대쪽 면의 offset 등)라도 멈춥니다 — F2-2 와 같은 규칙입니다. 회귀 `test_chain_after_disconnect.py`.
  refine 이 셸 덧카드(`*ELEMENT_SHELL_THICKNESS` 의 BETA · MCID · `_OFFSET` · `_DOF`)를 물려준 자식은 뒤 op 이 덱 줄을 끼우거나 지워도(PIDREF
  이관의 세트 줄 · matdb 의 줄 지우기) 부모의 덧카드를 그대로 받습니다(δ8a M8 — 이 전 판은 밀린 줄에서 읽어 BETA 가 글 없이 사라졌다 · 회귀
  `test_fillet_pidrefs.py` G-11).
- **파트 고르기 — `target_pid` · `target_pids`(2026-12-22 · 사용자 결정 「모두 파트마다 돌린다」)**: 값 규칙은 [§13](#13-bend--굽힘-변형--초기-응력) 의 주석과
  같습니다(`N` · `N-M` · `[N, …]` · 블록 목록 · `all`). 여럿을 적었을 때 도는 법은 op 의 일에 따라 셋입니다.

  | 도는 법 | op |
  |---|---|
  | **적은 차례로 파트마다 한 번씩** — 뒤 파트는 앞 파트가 바꾼 메시(지운 · 더한 요소 · 새 번호)를 읽는다. 같은 설정의 항목을 파트마다 하나씩 적은 것과 산출이 같다(면을 나눠 쓰는 이웃도) | replace · squeeze · restack · indent · disconnect · offset · extract_surface · refine · split · formstrain · iga |
  | **고른 파트를 한 번에** — 파트끼리 엮인 일이라 나누면 뜻이 달라진다(한 판의 중면 · 층 · 합칠 층 · 나눠 쓰는 섹션 · 이웃 면) | bend · warpage · wrap · merge · tet10 · hex20 · quad8 · tria6 · elform · fillet · cnrb2solid |
  | **고른 파트만 바꾼다** — 파트 하나하나가 따로라 한 번에 돈다 | matdb · matswap · hfdamp |

  파트마다 도는 op 은 파트마다 `PID 3(목록 2/2)` 를 앞세운 글 한 묶음을 냅니다(iga 는 표적마다 제 글). **한 파트라도 멈추면 종료 코드 1 이고 아무것도 쓰지 않습니다.** 같은 번호를 두 번
  적으면 한 번만 돕니다. 층의 `layers[].pid`(restack) · `output_pid`(extract_surface) · `new_pid`(offset)처럼 새 번호를 못 박은 설정에 파트를 여럿 적으면
  둘째 파트에서 그 번호가 이미 쓰여 종료 코드 1 입니다(번호를 빼면 저절로 준다). replace 는 파트마다 같은 상세 메시를 넣습니다.
  이 전 판은 replace · squeeze · restack · disconnect · extract_surface · indent 가 목록의 **마지막 하나만** 고쳤고(종료 코드 0), matdb ·
  hfdamp 는 이 키를 말없이 버려 파트 하나를 적어도 **덱 전체**를 바꿨습니다(종료 코드 0). offset · matswap · iga(항목 바로 아래)는 제 키(`source_pid` ·
  `pid(s)` · `targets[]`)만 읽어 이 키를 버렸습니다.
  - **matdb** — 고른 파트가 쓰는 재질만 바꿉니다. 고르지 않은 파트와 재질을 나눠 쓰면 그 재질은 두고 고른 파트에 새 MID 를 줍니다. 열팽창 · 열 재질 · 감쇠도
    고른 파트에만 붙습니다.
  - **hfdamp** — 고른 파트들의 `*SET_PART_LIST` 하나에 감쇠를 겁니다. `mode: selective` 면 그 가운데 dt 조건에 드는 파트입니다(드는 것이 없으면 고른 파트 모두).
  - **offset** — `source_pid` 대신 `target_pid(s)` 로도 원 파트를 적습니다(둘을 함께 주면 종료 코드 1). **iga** 는 항목 바로 아래의 `target_pid(s)` 를 제 파트를 안
    적은 `targets[]` 가 받습니다.
  - **없는 파트 번호는 모든 op 에서 종료 코드 1** 입니다(2026-12-22 · 사용자 결정 「모두 멈춘다」). 적은 번호 가운데 하나라도 덱에 없으면
    `<op>: PID 99999 not found in model — …` 로 그 번호를 적고 파일을 쓰지 않습니다. 목록 안의 0 · 음수와 `target_pid: -5` 도 파트 번호가 아니라 종료 코드 1 입니다
    (`target_pid: 0` 은 그대로 모든 파트). load · boundary · rbe 의 `part` 번호와 contact 의 `slave` · `master` 도 같습니다.
    - 있는 번호 — **그 단계 시점의 덱**에 그 파트의 요소가 남아 있거나 `*PART` 카드가 있는 번호입니다(인클루드까지 · 보나 스프링만 있는 파트도). 앞 단계가 새로 지은
      파트는 있는 번호이고, 앞 단계가 요소를 모두 지운 파트(합친 merge 의 원 파트 · 다시 나눈 restack 의 원 파트)는 `*PART` 카드가 남아 있어도 없는 번호입니다.
      번호를 매개변수로 적은 `*PART`(`&id` — iga 가 내는 파일이 이 꼴)는 `*PARAMETER` 의 값으로 봅니다.
    - 덱을 다 읽지 못했으면(없는 인클루드 파일 · `*INCLUDE_TRANSFORM` · 값을 읽지 못한 매개변수) 글에 그 까닭을 함께 적습니다. 번호만 카드에 적는 contact 과 ale 의
      `fsi_pids` · `detonation.pid` 는 그 파트가 읽지 못한 곳에 있을 수 있어 멈추지 않고 `[WARN] contact: PID 50 이 읽은 덱에 없다 — …` 를 남기고 그대로 씁니다.
    - 이 전 판은 op 마다 달랐습니다(모두 종료 코드 0) — tet10 · hex20 · refine · split · fillet · wrap 은 아무것도 바꾸지 않은 덱을 냈고, bend · warpage · merge 는 목록에 섞인
      없는 번호를 말없이 건너뛰었고, `target_pid: -5` 는 tet10 · refine · split · fillet · formstrain · elform 에서 모든 파트가 됐고, load · boundary · rbe 는 면이 없다는 경고만, contact 은 없는
      파트를 가리키는 접촉을 썼습니다. 앞 단계가 비운 파트를 고른 replace 는 지운 요소 자리에 상세 메시를 다시 넣었습니다.
  - **바꿀 요소가 없는 파트는 경고 한 줄** 입니다(2026-12-22 · 사용자 결정 「경고 한 줄을 더한다」). 번호는 덱에 있지만 그 단계가 바꾸는 꼴의 요소가 없는 파트(`*PART` 카드만 있는
    파트 · 보 파트 · 셸 파트에 건 tet10 …)를 적으면 `[WARN] tet10: PID 4, 5 에는 이 단계가 바꿀 요소(사면체)가 없다 — 그 파트는 그대로 둔다` 를 내고 나머지 파트는 그대로
    합니다(종료 코드 0). tet10 · hex20 · quad8 · tria6 · refine · split · wrap · fillet · formstrain · bend · warpage · merge · disconnect full 이 같습니다. 고른 파트 **모두**에 요소가
    없으면 bend · warpage · merge 는, 하나라도 없으면 replace · squeeze · restack · indent · disconnect · offset · extract_surface · iga 는 예전처럼 종료 코드 1 입니다.
  - **파트를 고르지 않는 단계에 적은 `target_pid(s)` 는 종료 코드 1** 입니다(2026-12-22 · 사용자 결정 「멈추고 말한다」). control · database · update · identity · strip · generate ·
    battery 와, 제 파트 칸이 따로 있는 load(`loads[].part`) · boundary(`boundaries[].part`) · rbe(`constraints[].part`) · contact(`contacts[]` 의 `slave` · `master`)이 듭니다. 글은
    `Operation 2 (control): 이 단계는 target_pid 를 쓰지 않는다 — …` 이고, 제 파트 칸이 있는 단계는 그 칸 이름을 알려 줍니다. `loads[]` 같은 하위 목록의 항목 안에 적어도 같습니다.
    이 전 판은 이 키를 말없이 버렸습니다(종료 코드 0) — 그 줄을 지우면 이 전 판과 같은 산출입니다. 다른 이름 `pid` · `pids` 도 같습니다(2026-12-23 — 그 전엔 말없이
    버렸습니다. generate 의 `pid` 는 만들 파트의 번호라 그대로입니다). 단독 명령의 규칙은 §3.1(o) 에 있습니다.

  단독 명령 — restack · indent · disconnect · offset · matdb · hfdamp 도 `target_pid(s)` 를 같게 읽습니다. 없는 파트 번호의 종료 코드 1 은 파트를 고르는 단독 명령에 모두
  같습니다(squeeze 의 `parts[].pid` · contact · merge · tetremesh · optimize 의 `pids` · ale 의 `ale_parts` · `fsi_pids` · `detonation.pid` · `map --target-pid(s)` 까지). 예외는
  읽기 전용인 surfmesh 하나로, 목록에 섞인 없는 번호를 경고와 `notes` 로 말합니다([§45](#45-격자를-보는-법-section--surfview--stackdiagram)). 회귀 `test_pid_selection.py`.
- **출력 이름**: `output` 끝의 `.k` 는 있어도 없어도 같습니다(`result`·`result.k` → `result.k`, dynain 은 `result.dynain`).
- **상대 경로**: `base_model`·`output`·`dat_file`·`bundle`·`dynain` 등 YAML 안의 모든 파일 경로는
  **그 YAML 파일이 있는 폴더 기준**입니다 — 폴더가 붙은 `../data/box.k` 도 같고, 작업 폴더로 되돌아가지 않습니다
  (YAML 이 현재 폴더에 있어도 같음). 절대 경로는 그대로 씁니다.
  **`matdb` 의 `database` 도 같은 규칙입니다** — 값이 홑이름인데 그 자리에 없을 때만 번들 DB 로 한 번 더 찾아보고,
  폴더가 붙은 상대 경로는 번들로 넘어가지 않고 종료 코드 1 입니다([§24 표 24-1](#24-matdb--재료-db-교체)).
  **`assemble` 설정에 남은 경로 예외는 없습니다** — `map <config.yaml>` 만 단독 명령 쪽에서 예외로 남아 있습니다([§3.1(a)](#31-yaml-공통-규칙-모든-op)).
- **인라인 주석**: 값 뒤에 공백 + `#` 로 주석을 달 수 있습니다(따옴표 안의 `#` 는 값). 단독 YAML 명령도 같습니다.
- **탭 들여쓰기 거절 / UTF-8 BOM 허용**: [§3.1(d)(e)](#31-yaml-공통-규칙-모든-op) 와 같습니다.
- **값 검사**: 각 op 값을 읽을 때 검사하며, 단독 `bend`·`indent`·`offset`·`restack`·`iga` 도 같은 규칙을 씁니다.
  열거값 오타는 **종료 코드 1 + 출력 파일 없음** 이고, 이 검증은 `assemble` 과 단독 명령 양쪽에 똑같이 걸립니다
  (`restack` 의 `element_type`, `matdb` 의 `damping_preset`, `boundary`/`rbe` 의 `select` 등).
- **nan/inf 방어(2026-09-18)**: 결과 덱(`.k`·`.dynain`·IGA include)에 유한하지 않은 값이 하나라도 있으면
  **아무 파일도 쓰지 않고 종료 코드 1** 입니다. `assemble` 도 단독 명령과 같습니다(예전에는 `assemble` 만 조용히 nan 덱을 냈습니다).

  ```
  [ERROR] 출력 덱에 유한하지 않은 값(nan/inf)이 있습니다: out.k:17 '-nan' — 출력 파일을 쓰지 않았습니다: out.k, out.dynain
  ```

  **같은 경로에 있던 지난 실행 결과는 지우지 않습니다** — 실패해도 그 자리에 예전 파일이 그대로 남으니,
  새 결과로 오해하지 않도록 종료 코드를 반드시 확인하세요. in-place 출력(`output` == `base_model`)에서는 입력 메시가 보존됩니다.
- **덧붙이는 카드는 첫 `*END` 앞에 한 벌(2026-11-07)**: LS-DYNA 는 주 덱의 **첫** `*END` 에서 읽기를 멈춥니다. 오퍼레이션이
  덧붙이는 카드(새 절점 · 요소 · 섹션 · 키워드 블록 · `contact` 의 접촉 · `boundary` 의 SPC · `rbe` 의 구속 · `battery` 의 `*INCLUDE` …)는
  그 앞에 한 번만 넣고, `*END` 가 없으면 덱 끝에 붙입니다. 예전엔 쓰기가 `*END` 마다 다시 넣어 `*END` 가 둘인 덱에 같은 카드가 두 벌
  나갔고(1dfa555 가 쓰기를 고쳤다), `contact` · `boundary` · `rbe` 는 `*END` 마다 · `*END` 가 없으면 아무 데도 넣지 않아 카드가
  조용히 빠졌으며, `battery` 는 `*INCLUDE` 를 마지막 `*END` 앞에 두어 읽히지 않았습니다(셋째 묶음 · 회귀 `test_end_insert_once.py`).
  쓰기도 `*END` 가 없으면 넣지 못하던 것을 2026-12-23 에 고쳤습니다(회귀 `test_no_end_deck.py`).
- **in-place 는 `assemble` 만(2026-11-07)**: 덱 산출만 `base_model` 그 자리에 씁니다. 인클루드 · 설정 · 처리의 입력
  (`detail_flat` · `dat_file` · `bundle` · `dynain` · `database` …) · `.dynain`/IGA 곁 파일이 읽는 파일과 같으면 아무것도 쓰지 않고
  종료 코드 1 입니다. 단독 명령은 `output == model` 도 거절합니다([§3.1(j)](#31-yaml-공통-규칙-모든-op)).
- **루프 안 쓰기(2026-11-07)**: 처리 루프가 덱보다 먼저 쓰는 곁 파일 — warpage 의 `debug: true` 진단 셋(`<debug_prefix>_raw.dat` ·
  `_curvature.dat` · `_warpage.vtk`)과 battery 덱(`<output><tier>_phase{1|2}.k`) — 은 처리를 **하나도 하기 전에** 이 실행의 모든
  입력(뒤 처리의 입력까지)과 견줍니다. 예전에는 쓰는 자리에서 그때까지 읽은 입력과만 견줘, 앞 처리의 진단 파일이 뒤 update 의
  `dynain` 을 덮거나 battery 덱이 뒤 처리의 입력을 덮고 종료 코드 0 이었습니다. 진단 셋끼리는 같아도 됩니다 — 같은
  `debug_prefix`(기본 `debug/warp`)의 warpage 둘은 뒤가 앞을 덮을 뿐입니다(한 처리의 `target_pids` 둘도 그렇습니다). 2026-11-08
  전엔 그것도 「같은 파일」 로 종료 코드 1 이었습니다. 루프 안 쓰기가 있으면 덱 산출(`<output>.k` · `.dynain`)도 그 자리에서
  입력과 견줍니다 — 2026-11-08 전엔 덱 쓰기에서야 보아, `output` 이 모델의 인클루드면 battery 덱 · 진단 셋(과 그 폴더)을 써 둔
  뒤 「출력 파일을 쓰지 않았습니다」 였습니다. `.dynain` 은 **이 실행이 그것을 쓸 때만** 견줍니다 — 덱 쓰기와 같은 판정(처리가 응력을
  냈다 · `dynain_embed: true` 가 아니다)이라 처리 전에는 모르니, 루프 안 쓰기(battery 덱 · 진단 셋) 직전마다 그때까지 응력이 났으면
  견주고 아니면 덱 쓰기의 관문이 봅니다. 그래서 문서의 map + prestress 고리(`m.k` 가 `m.dynain` 을 끌어온다) 위의 in-place
  `assemble` 은 응력을 내지 않는 처리(battery · warpage `mode: deform` 의 진단 …)면 막지 않습니다(2026-11-08 · 최종 검토 R2 — 앞
  판은 쓴다고 보고 견줘 종료 코드 1 이었습니다). 응력을 내면 dynain 이 `m.dynain` 을 덮으니 그 뒤의 곁 파일을 쓰기 전에 멈추고,
  응력이 나기 전에 쓴 곁 파일(그때는 dynain 을 쓸지 몰랐다)은 남으니 멈춘 말에 그 파일을 적습니다.

> **참고**: 아래 각 오퍼레이션은 동일 이름의 독립 명령어(12~22장)와 동일한 알고리즘을 사용합니다.
> assemble 내에서는 `- type: <이름>` 으로 지정하며, 여러 오퍼레이션을 순차 결합할 수 있습니다.

---

### 39.1 replace — 상세 메시 교체

```yaml
- type: replace
  target_pid: 3
  detail_flat: detail.k
  shell_bent: bent.k
  prestress: true
```

모델 내 특정 파트를 상세 메시로 교체. `prestress: true` 시 굽힘 초기 응력 자동 계산. 재질은 그 파트의 것(주 덱 · 앞 단계 · 인클루드), 없으면 맨 위 `material:` 이고
둘 다 없으면 종료 코드 1 입니다(2026-12-23 — 이 전 판은 0 인 응력을 쓰거나 상세 메시 파일의 같은 번호 재질을 우연히 썼습니다).
새 요소가 모두 뒤집혔거나 10 절점 사면체여서 초기 응력을 하나도 셀 수 없으면 종료 코드 1 이고 파일을 쓰지 않습니다(2026-12-26 — 단독 `prestress` 와 같은 규칙). 응력
없이 바꾸려면 `prestress: false` 입니다. 이 전 판은 `[WARN]` 만 내고 응력이 없는 덱을 종료 코드 0 으로 냈습니다. 일부만 셀 수 없으면 전과 같이 `[WARN]` 이 그 수를 말합니다.
이 초기 응력은 단독 `prestress` 의 기본과 같은 Green-Lagrange 변형률로 셉니다. 따로 쓰는 `.dynain` 머리의 주석 `Strain type` 이 그것을 말하고, 다른 단계(작은 변형률)의
응력과 섞이면 둘 다 적습니다(2026-12-26 — 이 전 판의 머리는 늘 Engineering 이었습니다 · 카드의 값은 그대로입니다). 회귀 `test_dynain_strain_note.py`.

**굽은 솔리드를 기준으로 — `simple_bent`(2026-12-26 고침)** — `shell_bent` 대신 8 절점 육면체로 된 굽은 솔리드 덱을 주면, 그 윗면(`extract-surface --face top` 과 같은 면)을 셸로 뽑아 씁니다.
- 상세 메시의 z = 0 이 그 윗면에 놓입니다. 기준 솔리드의 자리를 채우려면 `map` 을 쓰십시오.
- 펴진 길이가 상세 메시와 0.05% 넘게 다르면 `shellmap` 처럼 `[WARN] replace: 정합이 디테일을 늘렸습니다: …` 로 말합니다. 그 차이는 초기 응력에 들어갑니다.
- 윗면이 모서리로 이어진 한 장이 아니면 종료 코드 1 입니다. 그때 기준에 사면체 · 쐐기가 들어 있으면, `extract-surface` 로 뽑은 셸을 `shell_bent` 로 주라고 함께 말합니다.
- 끝이 45° 넘게 기울어도 그 끝 벽은 셸에 넣지 않습니다(2026-12-26). 한쪽 끝을 눕혀 둔 호는 90° 까지, 호의 가운데가 z 축을 보게 돌려 둔 호는 180° 까지 손 계산과 맞습니다(잰 범위 —
  호를 8 ~ 44 칸으로 나누고 바깥 반지름이 두께의 두 배를 넘는 것). 이 전 판은 끝
  벽까지 셸로 삼아, 눕혀 둔 60° 호에서 산출의 각이 68° 까지 갔고 부피가 25.7 이어야 할 자리에 32.3 이었습니다(종료 코드 0).
- 아직 틀리는 호가 둘 있습니다. 눕혀 둔 90° 호를 48 칸처럼 잘게 나누면 끝 칸이 거의 서서 윗면에서 빠집니다. 오목한 쪽이 위면 종료 코드 1 이고, 볼록한 쪽이 위면 상세가 2.1% 줄어든 덱이
  나갑니다. 가운데를 맞춘 150° 넘는 호도 오목한 쪽이 위이고 바깥 반지름이 두께의 두 배보다 작으면 부피가 1.4 ~ 2.1 배인 덱이 나갑니다. 덱이 나가는 둘은 종료 코드 0 에 늘린 양을 `[WARN]` 으로 말합니다.
- 눕혀 둔 호가 90° 를 넘으면 위를 보는 면이 한 장으로 이어지지 않아 종료 코드 1 입니다. 가운데가 z 축을 보게 돌려 두십시오.
- `extract-surface --face top` 으로 뽑아 `shell_bent` 로 주는 길은 눕혀 둔 75° 호까지 같습니다. 그보다 휘면 끝 벽이 z 축에서 15° 안이 되어 윗면에 남습니다(그릇의 테와 같은 꼴입니다).
  그 수를 `… 장은 판의 끝 벽인데 z 축에서 15° 안이라 그 쪽에 두었다` 로 말합니다.
- 모서리를 둥글리거나 모따기한 상자처럼 두 방향으로 굽은 자리가 있는 윗면은 펴지지 않습니다. 펴진 판의 모퉁이가 비어, 그 자리에 놓인 상세 메시의 절점은 옮기지 못하고 `[WARN]` 이 그 수와
  뒤집힌 요소 수를 말합니다. 이런 기준에는 모서리를 둥글리지 않은 덱을 주십시오. 이 전 판은 펴기를 모퉁이에서 시작해 찌그러짐이 판 전체로 번져, 20 × 12 상자의 윗면이 24.8 × 12.1 로 펴지고
  상세 메시가 23% 늘어났습니다. 이제 가장 안쪽 요소에서 펴 20.7 × 12.7 입니다(2026-12-26 — 어느 쪽을 쓰는지는 [§5](#5-shellmap--quad4-셸-기반-매핑)).
- **이 전 판의 `simple_bent` 산출은 다시 만드십시오.** 상세 메시 전체를 윗면의 셸 하나에 맞춰, 10° 로 굽힌 8 × 4 × 1 판의 부피 32 가 0.489 로 줄었고 초기 응력도 그 모양의
  것이었습니다(종료 코드 0). 회귀 `test_simple_bent_geometry.py`.

**2차 솔리드(2026-12-23)** — 상세 메시는 1차 요소(코너 절점)로 들어갑니다. 대상 파트의 섹션이 2차 ELFORM(16 · 17 · 23 …)이면 종료 코드 1 이고, 글이
섹션의 ELFORM · 더한 요소 수와 더할 단계(`type: elform` · 상세 메시가 사면체면 `target_elform: 10`, 아니면 `1`)를 말합니다 — 그 단계는 replace 앞에 두어도 뒤에
두어도 됩니다. 이 전 판은 「왕복 검증 실패 — 기대 450, 출력 덱 225」 뿐이었습니다. 상세 메시가 2차 솔리드면 중간절점이 어느 요소도 쓰지 않는 절점으로
남고 `[WARN]` 한 줄이 요소 수와 남는 절점 수를 말합니다(전엔 말이 없었습니다 · 지우려면 `cleanup-nodes` 의 `mode: safe`). 회귀 `test_replace_second_order.py`.
- 상세 메시 파일에 그 파트의 `*SECTION_SOLID` 가 없어도 10 절점 사면체와 20 · 27 · 64 절점 육면체는 카드의 꼴로 알아보고, 섹션이 있을 때와 같게 코너만 넣습니다(2026-12-26 —
  [§3.1](#31-yaml-공통-규칙-모든-op) (y)). 한 파트의 카드마다 절점 수가 다르면 종료 코드 1 이고 `*PART` 와 `*SECTION_SOLID` 를 넣으라고 말합니다.
- 상세 메시가 15 · 21 · 40 절점 솔리드(ELFORM 26 · 25 · 28)면 섹션이 있든 없든 종료 코드 1 이고 덱을 쓰지 않습니다. 코너의 차례를 모르기 때문입니다. 1차 요소로 만든 파일을 주십시오.
  이 전 판은 섹션이 있으면 앞 여덟 칸을 코너로 넣어 비틀린 요소를 냈습니다(종료 코드 0).
- 상세 메시의 번호가 1 부터가 아니거나 띄엄띄엄해도, 뒤 단계가 replace 가 낸 절점 · 요소 번호를 다시 내지 않습니다. 이 전 판은 개수만큼만 세어 같은 번호를 두 번
  낼 수 있었습니다.

★옛 파트의 절점을 지우므로, `info --strict` 가 절점을 읽는 카드(§11 의 표 — 세트 · 세그먼트 · SPC · 하중 점 · 초기 속도 · 규정 운동 · 질량 · 이력 · CNRB 의 PNODE · 좌표계 절점 · 온도 · 열 하중 · 선형 구속 · 점용접 · 보간 구속)가 지운 절점을 가리키면 `replace: 지운 절점을 가리키는 카드 N줄이 남는다 — …` 와 카드 · 줄 · 절점 목록을 내고
종료 코드 1 입니다(출력 없음 · 인클루드 안까지 본다 · 2026-12-21 · 12-22 사용자 결정 「같이 막는다」). 이 전 판은 없는 절점을 가리킨 덱을 종료 코드 0 으로
냈습니다. 이름이 `_ID` · `_BIRTH_DEATH` … 로 갈린 변종 · 조인트(`*CONSTRAINED_JOINT_*`) · 보 · 이산 · 안전띠 요소가 지운 절점을 물어도 같은
종료 코드 1 입니다(2026-12-22 — restack 과 같은 읽기). `info --strict` 가 읽지 않는 카드 가운데 칸 자리가 정해진 것도 제 절점 칸만 읽어 같은 종료
코드 1 입니다(2026-12-22) — 안전띠의 가속도계 · 리트랙터 · 슬립링 · 센서, `*LOAD_SEGMENT` · `*BOUNDARY_CONVECTION_SEGMENT` · `_FLUX_SEGMENT` ·
`_RADIATION_SEGMENT`, `*DEFINE_VECTOR_NODES` · `_SD_ORIENTATION` · `_TRANSFORMATION`, `*CONSTRAINED_RIVET` · `_MULTIPLE_GLOBAL` · `_GENERALIZED_WELD_*` ·
`_SHELL_TO_SOLID` · `_NODE_INTERPOLATION`, `*ELEMENT_INERTIA` · `_PLOTEL`, `*SENSOR_DEFINE_NODE`, CNRB · 파트의 INERTIA `NODEID` ….
카드의 갈래를 정하는 칸(CNRB `_SPC` 의 CMO · 규정 운동의 DOF · INERTIA 의 IRCS …)은 실수 꼴로 적은 정수(`2.0`)도 그 정수로 읽습니다(2026-12-23 — 이 전 판은 CMO `2.0` 의 SPC 절점을 놓쳤다).
그래도 절점 칸을 읽지 못한 줄(`&` 칸 · 그 줄에 지운 번호가 든 `*AIRBAG_…` · `*DATABASE_TRACER` …)은 막지 않고 `[WARN] <op>: 절점 칸을 읽지 못한 줄 N(카드 …)` 한 줄로 셉니다.
`flatten_includes` 로 펼친 덱이면 줄 번호는 원래 파일의 것이고 인클루드면 파일 이름이 붙습니다. 그 카드를 남는 절점이나 새 상세 메시의 절점으로 옮긴 뒤 돌리십시오. 새 형상 경고(A4)는 이웃 파트와 나눠 써 **남는** 절점이 세트 · IV · SPC 에
있을 때만 납니다. 회귀 `test_node_line_cards.py` F · H · I.

★옛 파트의 **요소**도 지웁니다. 그 요소를 가리키는 카드(`*INITIAL_STRESS_SOLID` · `*INITIAL_STRAIN_SOLID` · 요소 세트 · 요소 이력 …)가 덱이나 인클루드에 있으면
`replace: 지운 요소(32 개 — 상세 메시의 요소가 새 번호로 갈음한다)를 가리키는 카드가 있다 — …` 와 카드 목록을 내고 종료 코드 1 입니다(2026-12-26 · refine 과 같은 읽기 · 출력 없음).
한 번에 돌린 squeeze → replace 는 전부터 멈췄고, 이제 두 걸음으로 돌려도 같습니다. 그 카드를 지우거나(`strip`) 다른 요소로 옮긴 뒤 돌리십시오. 칸의 뜻을 단정하지 못한 블록만
있으면 막지 않고 `[WARN]` 한 줄로 말합니다. 이 전 판은 없는 요소를 가리킨 덱을 종료 코드 0 으로 냈습니다. 회귀 `test_left_element_refs.py` A.

---

### 39.2 squeeze (assemble 내)

```yaml
- type: squeeze
  target_pid: 5
  eps_x: -0.015
  eps_y: -0.015
  eps_z:  0.0
```

독립형 `squeeze` 명령과 같습니다(초기 응력의 부호도 — 2026-12-27 에 함께 바로잡았습니다). 다만 `swelling` 은 읽지 않습니다(모르는 키 경고). 대상에 솔리드 요소가 없으면(셸 · 두께 셸뿐) 종료 코드 1 로 멈추고 덱을 쓰지 않습니다(2026-12-03 — 예전엔
셸 번호에 `*INITIAL_STRESS_SOLID` 를 썼습니다 · [§7](#7-squeeze--간섭-끼워맞춤)).

---

### 39.3 restack — 레이어 재적층

```yaml
- type: restack
  target_pid: 2
  direction: z
  element_type: solid
  pid_refs: strict          # strict(기본) | warn
  layers:
    - thickness: 0.3
      material_card: |
        *MAT_ELASTIC
        ...
    - thickness: 0.5
      material_card: |
        *MAT_ELASTIC
        ...
```

→ 독립 명령 [12. restack](#12-restack--레이어-재적층) 참조

> **원 파트는 빈 파트로 남습니다** — 층마다 새 PID 가 생기므로 그 PID 를 가리키던 세트·접촉·이력은
> 빈 파트를 가리키게 됩니다. `assemble` 도 단독 명령과 **같은 코드**로 옮길 수 있는 것을 옮기고,
> 못 옮긴 자리가 남으면 **rc=1** 로 끝냅니다(덱은 씁니다). `pid_refs: warn` 이 유일한 탈출구입니다
> ([§12](#pid_refs--못-옮긴-자리가-남았을-때의-종료-코드)). `--strict-no-write`(맨 위 `strict_no_write: true`)를 주면 그때 아무 파일도
> 쓰지 않습니다([§12](#--strict-no-write--못-옮긴-자리가-남으면-아무것도-쓰지-않기-2026-12-03)).
> 허용값 밖의 `pid_refs` 는 config 를 읽는 단계에서 거절합니다 —
> `[ERROR] Failed to read config: Operation 1: invalid pid_refs 'loose' (must be one of strict, warn)`.

---

### 39.4 bend — 굽힘 변형 + 초기 응력

```yaml
- type: bend
  target_pid: 1
  plane: xy
  mode: deform
  source: formula
  expression: "0.5 * sin(pi * x1 / L1)"
```

→ 독립 명령 [13. bend](#13-bend--굽힘-변형--초기-응력) 참조

---

### 39.5 indent — 압입 / 엠보싱

```yaml
- type: indent
  target_pid: 2
  plane: xy
  direction: -z
  depth: 2.0
  r1: 1.5
  r2: 1.0
  stress: true
  shape:
    type: polygon
    points:
      - [0, 0]
      - [10, 0]
      - [10, 8]
      - [0, 8]
```

→ 독립 명령 [14. indent](#14-indent--압입엠보싱) 참조

---

### 39.6 formstrain — 성형 소성 변형률

```yaml
- type: formstrain
  target_pid: 0
  shell_thickness: 0.0
  min_curvature: 0.001
```

→ 독립 명령 [15. formstrain](#15-formstrain--성형-소성-변형률) 참조

---

### 39.7 tet10 / hex20 / quad8 / tria6 — 2차 요소 변환

```yaml
- type: tet10       # tet10 | hex20 | quad8 | tria6
  target_pid: 0
  elform: 17
```

→ 독립 명령 [16. convert](#16-convert--2차-요소-변환) 참조

---

### 39.8 refine — 메시 세분화

```yaml
- type: refine
  target_pid: 0
  ratio: 2
```

→ 독립 명령 [17. refine](#17-refine--메시-세분화) 참조

---

### 39.9 elform — 요소 공식 변경

```yaml
- type: elform
  target_pid: 0
  target_elform: "2"
```

→ 독립 명령 [18. elform](#18-elform--요소-공식-변경) 참조

---

### 39.10 disconnect — 노드 분리

```yaml
- type: disconnect
  target_pid: 3
  mode: full
```

→ 독립 명령 [19. disconnect](#19-disconnect--노드-분리) 참조

---

### 39.11 iga — 등기하해석 NURBS 박스 생성

```yaml
- type: iga
  targets:
    - target_pid: 1
      element_size: 4.0
      bbox_scale: 1.5
```

→ 독립 명령 [20. iga](#20-iga--등기하해석-nurbs-박스-생성) 참조

---

### 39.12 warpage — 워피지 보정

```yaml
- type: warpage
  target_pid: 1
  dat_file: warpage.dat
  plane: xy
  deflection_axis: +z
  unit: um
  mode: prestress
  morph_factor: 1.0
```

→ 독립 명령 [21. warpage](#21-warpage--워피지-보정) 참조

---

### 39.13 offset — 셸 오프셋 솔리드 생성

```yaml
- type: offset
  source_pid: 1
  offset_direction: +normal
  thickness: 2.0
  use_local_normals: true
  element_type: solid
  material_card: |              # 필수(2026-11-08 — 없으면 종료 코드 1)
    *MAT_ELASTIC
    $#     mid        ro         e        pr
         @MID@  7.85E-09  2.10E+05       0.3
```

→ 독립 명령 [22. offset](#22-offset--셸-오프셋-솔리드-생성) 참조

---

### 39.14 matswap — 재료 번들 교체

```yaml
- type: matswap
  bundle: rubber.k
  pid: 3
```

→ 독립 명령 [23. matswap](#23-matswap--재료-번들-교체) 참조

---

### 39.15 matdb — 재료 DB 교체

```yaml
- type: matdb
  database: materials/material_db.json   # YAML 폴더 기준 (§3.1(a) 와 같음). 생략하면 번들 DB
  mat_type: MAT_024                      # 생략 시 기본값은 MAT_ELASTIC
  thermal: false
```

`damping_preset` 은 `smartphone_drop` / `smartphone_drop_aggressive` / `quasi_static` / `off` 만 받습니다(그 밖의 값은 종료 코드 1).

→ 독립 명령 [24. matdb](#24-matdb--재료-db-교체) 참조

---

### 39.16 wrap — 와인딩 인장 프리스트레스

```yaml
- type: wrap
  target_pid: 1
  axis: z
  center: [0, 0]
  tension: 100.0
```

→ 독립 명령 [33. wrap](#33-wrap--와인딩-인장-프리스트레스) 참조

`target_pid` 는 번호 하나 · 층 목록 `[1, 2]`(안 → 밖) · `target_pids` · 블록 목록(「- N」 줄)을 받습니다(2026-12-12 · δ8a M13). 이 전 판은
설정 읽기의 공통 갈래가 이 키를 먼저 읽고 wrap 에 넘기지 않아 위 예제 그대로도 늘 `wrap: no target PIDs specified` 로 종료 코드 1 이었습니다
(단독 `wrap` 은 제 읽기라 돌았다). `all` 은 층 목록이 아니라 종료 코드 1 입니다. 회귀 `test_assemble_wrap_target.py`.

### 39.17 generate — 메시 인라인 생성

`base_model` 없이 assemble 시작 시 첫 번째 오퍼레이션으로 사용:

```yaml
# base_model 키 없음
output: my_model

operations:
  - type: generate
    shape: box
    lx: 100.0   # X 길이 [mm]
    ly:  20.0   # Y 길이 [mm]
    lz:  10.0   # Z 길이 [mm]
    nx: 10      # X 방향 요소 수
    ny:  4
    nz:  2
    rho: 7.85e-9
    E: 210000.0
    nu: 0.3
    mid: 1
    secid: 1
    pid: 1
    part_title: Steel Box
```

독립 명령으로도 사용 가능: `KooRemapper generate box config.yaml`

---

### 39.18 update — 노드 좌표 업데이트

dynain 또는 K 파일의 `*NODE` 블록에서 일치하는 NID만 좌표 갱신 (미정의 노드 유지):

```yaml
- type: update
  dynain: results/dynain
```

→ 독립 명령으로도 사용: `KooRemapper update config.yaml`

---

### 39.19 control — 해석 제어 카드 삽입

`*CONTROL_*` 카드를 삽입하거나 기존 카드 필드를 수정:

```yaml
- type: control
  endtime: 0.001    # *CONTROL_TERMINATION endtim (초)
  tssfac: 0.9       # *CONTROL_TIMESTEP tssfac
  dt2ms: -1.0e-7    # *CONTROL_TIMESTEP dt2ms (mass scaling, 음수)
  energy: true      # *CONTROL_ENERGY: hgen=2, rwen=2, slnten=1, rylen=1
  ihq: 4            # *CONTROL_HOURGLASS: stiffness-based
  qh: 0.05          # hourglass coefficient
  q1: 1.5           # *CONTROL_BULK_VISCOSITY quadratic
  q2: 0.06          # linear bulk viscosity
```

기존 카드가 있으면 해당 필드만 수정. 없으면 신규 삽입.

기존 카드는 그 블록의 칸 폭(`LONG=Y` · 키워드 끝 `+` 는 20칸 · 콤마)으로 고치고, 빈 줄이거나 카드가 없는 키워드에는 그 자리에 카드를 채웁니다(§29 의
「빈 카드」 와 같은 규칙). 같은 실행의 앞 op 이 덧붙인 카드도 고칩니다 — `type: control` 을 두 번 써도 `*CONTROL_TIMESTEP` 은 하나입니다. 이 전 판은 늘
10칸으로 쓰고, 빈 카드면 **다음 키워드의 카드**에 썼습니다(2026-12-22 · 종료 코드 0).

다른 카드는 고쳤는데 `ihq` 없이 적은 `qh`, `q1` · `q2` 없이 적은 `bulk_type` 은 쓰이지 않으므로 `[WARN] [control]` 로 알립니다(2026-12-26 — 이 전 판은 말없이 버렸습니다).

고칠 카드가 하나도 없으면 — 읽는 키를 적지 않았거나(오타 포함) 값이 모두 0 · 꺼짐이면 — `[WARN] [control] 고친 카드가 없다` 한 줄이 읽는 키를 알려 줍니다(2026-12-26 — 예전에는
`0 control card(s) applied` 뿐이었습니다 · 종료 코드는 0 그대로 · 회귀 `test_control_blank_card.py` F).

---

### 39.20 database — 출력 제어 카드 삽입

`*DATABASE_*` 출력 키워드 일괄 삽입 (assemble 내):

```yaml
- type: database
  preset: crash     # all | drop | crash | static | thermal | forming | modal | minimal
  dt: 0.0001        # ASCII 출력 간격 (초)
  dt_plot: 0.001    # d3plot 출력 간격
  dt_dump: 5000     # d3dump · runrsf 를 쓸 계산 사이클 수 (시간이 아니라 횟수 — §37)
```

> **프리셋은 위 8종뿐입니다.** 예전 판이 적었던 **`nve` 는 없는 프리셋**이고,
> 주면 `[ERROR] Unknown preset: nve` 와 함께 종료 코드 1 입니다(확인). 전체 목록은 [§37 표 37-1](#37-database--database-출력-제어) 참조.

→ 독립 명령 [37. database](#37-database--database-출력-제어) 참조

### 39.21 battery — 배터리 셀 덱 얹기

```yaml
- type: battery
  config: bat.yaml        # battery 설정(§43.1) — 그 설정 폴더 기준으로 덱을 쓴다
  # output: bx            # 덱 접두사를 이 YAML 폴더 기준으로 바꾼다
  # node_id_offset: 0     # 0 = 저절로(겹칠 때만 기존 최대값 위로)
  # elem_id_offset: 0
  # use_include: true     # false 면 덱 파일 없이 주 덱에 펼친다
```

battery 덱을 지어 기존 모델과 겹치는 족의 번호를 옮기고 주 덱의 첫 `*END` 앞에 `*INCLUDE`(또는 펼침)로 얹습니다. battery 덱은 홀로 도는
해석 덱이라 그 **제어 · 출력 카드 · 고정구 · 경계조건 · 하중도 함께** 실리고, 주 덱에도 제어 · 출력 카드가 있으면 같은 키워드가 두 번
실릴 수 있습니다(고르지 않습니다 — 어느 것을 남길지는 뒤에 정할 설계 일 · 2026-11-08 사용자 결정). 번호 규칙 · 함께 실리는 카드
목록은 [§43.1](#431-battery--배터리-셀-생성) 을 보세요.

---


## 40. meshfix — TET4 재메시 (Gmsh 기반)

### 용도
기존 TET4 파트를 Gmsh를 통해 **완전 재메시**하여 요소 품질을 개선하는 명령.
STL 경계 추출 → Gmsh 실행 → MSH2 파싱 → 원본 K파일에 스플라이스하는 파이프라인으로 동작하며,
Gmsh 실행 파일이 따로 있어야 한다(아래 **Gmsh 탐색 순서** 참조).

### Gmsh 탐색 순서

Gmsh 실행 파일은 아래 **순서대로** 찾습니다(2026-09-18 소스·실행 확인).

1. 환경변수 **`KOOREMAPPER_GMSH`** — 실행 파일의 전체 경로(파일이 실제로 있어야 함)
2. **KooRemapper 바이너리가 있는 폴더** 옆의 `gmsh/gmsh` 또는 `gmsh/gmsh.exe`
3. 같은 폴더 옆의 `gmsh-<ver>/` 또는 `gmsh-<ver>/bin/` 안의 실행 파일
4. **`PATH`** (Linux/macOS)
5. `/opt/gmsh-*/bin/gmsh` (Linux/macOS)

찾지 못하면 다음 메시지와 함께 종료 코드 1 입니다.

```
[ERROR] Gmsh not found — set KOOREMAPPER_GMSH, or place gmsh(.exe) in gmsh/ or gmsh-<ver>/[bin/] next to
KooRemapper, or put gmsh on PATH (Linux also checks /opt/gmsh-*/bin/gmsh)
```

> **작업 폴더의 `dist/gmsh/` 는 탐색 대상이 아닙니다.** 저장소 루트의 `dist/gmsh/` 는 컨테이너를 구울 때 쓰는
> 벤더 사본(`platform/infra/apptainer/cli.def` 의 `%files`)이며 `.gitignore` 대상이라 저장소에서 받아지지 않습니다 —
> **호스트에 직접 준비해야 하는 파일**입니다. `meshfix` 가 그 폴더를 직접 보는 것은 아니므로,
> 개발 트리에서 쓰려면 `KOOREMAPPER_GMSH=<저장소>/dist/gmsh/gmsh` 로 지정하는 것이 가장 확실합니다.

### 사용법

```bash
KooRemapper.exe meshfix <config.yaml>
```

### YAML 설정 전체

> **경로 규칙**(2026-09-18 실행 확인): `model`·`output` 의 상대 경로는 [§3.1(a)](#31-yaml-공통-규칙-모든-op) 대로
> **그 YAML 파일이 있는 폴더** 기준입니다 — `KooRemapper meshfix cfg/meshfix.yaml` 은 `cfg/` 에서 읽고 `cfg/` 에 씁니다
> (예전에는 작업 폴더 기준이었습니다). `tetremesh`([§43.8](#438-tetremesh--tet4-로컬-재메시))도 같습니다.

> **매개변수로 적은 절점 · 요소**(2026-12-28): 번호나 자리를 `&변수` · `<식>` 으로 적은 `*NODE` · `*ELEMENT_*` 줄은 덱과 인클루드의 `*PARAMETER` 값으로 읽고, 산출에도 그 값으로 적습니다.
> 이 전 판은 요소 번호나 파트를 그렇게 적은 옛 사면체를 산출에 남겼고, 자리는 0 으로 읽었고(둘 다 종료 코드 0), 절점 번호면 「No TET4 elements in Gmsh output」 으로 멈췄습니다. 값을 하나로
> 정할 수 없으면(정의가 없다 · 값이 갈린다 · `_LOCAL` · 칸에 들지 않는다) 그 줄을 말하고 **종료 코드 1** 입니다(산출 없음). 다른 카드의 `&변수` 는 적은 그대로 둡니다. 회귀 `test_remesh_parameter_ids.py`.
> 지우는 절점 · 요소를 `&변수` · `<식>` 으로 가리키는 세트 · 이력도 수로 적은 것과 같게 다룹니다(이 전 판은 그 칸을 보지 않아 없는 절점 · 요소를 가리킨 덱을 종료 코드 0 으로 냈습니다).

> **쓰기 관문**(2026-11-07): `output` · 임시 파일(`<줄기>.kr_tmp_mf.stl`·`.geo`·`.msh`·`.log`) · gmsh 가 실패하면 살펴보라고 남기는 이름
> (`<줄기>__mf.*` — [§3.1(m)](#31-yaml-공통-규칙-모든-op))이 `model` · 그 인클루드 · 설정과 같은
> 파일이면 gmsh 를 돌리기 전에 **종료 코드 1** 입니다([§3.1(j)](#31-yaml-공통-규칙-모든-op)). 예전에는 `output == model` 이면
> 쓰기 뒤 재검사가 실패할 때 「산출을 지웠다」며 **모델을 지웠습니다**. `preview: true` 는 아무것도 쓰지 않아 보지 않습니다.
> `polish: true` 면 polish 의 임시 파일(`<줄기>.kr_tmp_pol<회차>_<덩어리>.stl`·`.geo`·`.msh`·`.log` — 회차 · 덩어리 수는 gmsh 를 돌려 봐야
> 정해진다) 꼴의 이름을 가진 입력(모델 · 인클루드 · 설정)이 산출 폴더에 있어도 gmsh 전에 거절합니다(polish 가 그 파일을 덮고 지운다).

```yaml
model:   input.k      # 입력 K파일
output:  output.k     # 출력 K파일
pid:     1            # 재메시할 파트 ID (TET4)

# ─── 요소 크기 제어 ────────────────────────────────────────────────────────
lc_target:    5.0     # 목표 평균 요소 크기 (기본: 1.0, 단위: 모델 단위)
lc_min:      -1.0     # 최소 요소 크기 (-1 = 자동: edge_min×0.8 또는 dt 기반)
lc_max:      -1.0     # 최대 요소 크기 (-1 = lc_target × 2)

# ─── dt 기반 lc_min (lc_min 대신 사용 가능) ───────────────────────────────
min_dt:       1.0e-6  # LS-DYNA explicit 시간 증분 하한 (초)
density:      2.7e-9  # 밀도 (t/mm³)
E:            70000.0 # 탄성계수 (MPa)
nu:           0.33    # 포아송 비

# ─── 얇은 형상 처리 ────────────────────────────────────────────────────────
min_layers_thin: 2    # 얇은 방향 최소 요소 레이어 수 (기본: 2)

# ─── 적응형 사이즈 필드 ────────────────────────────────────────────────────
adaptive:     true    # bbox 코너 거리 기반 MathEval 필드 활성화 (기본: true)
decay_factor: 8.0     # 코너 세밀 영역 크기 = lc_min × decay_factor

# ─── Gmsh 메셔 설정 ────────────────────────────────────────────────────────
algorithm:       hxt  # 3D 메셔: hxt (병렬, 기본) | frontal3d | del3d
optimize_netgen: true # Gmsh 내장 Netgen 최적화 활성화
optimize_passes: 3    # Mesh 3 이후 추가 OptimizeMesh "Netgen" 호출 횟수
gmsh_timeout_s:  900  # gmsh 한 번 부를 때의 벽시계 상한(초 · 소수 가능)
gmsh_log_max_mb: 64   # gmsh 로그(stdout+stderr) 상한(MB · 소수 가능)

# ─── 표면 STL 전처리 ───────────────────────────────────────────────────────
refine_surface:  auto # auto | 0(off) | 1~3 (conforming feature-edge 세분화)
smooth_surface:  0    # feature-edge Laplacian 스무딩 스텝 수 (0=off)

# ─── 경계 노드 처리 ────────────────────────────────────────────────────────
boundary_nodes: free  # free | fixed | snap
snap_tolerance: 0.001 # snap 모드 탐색 반경

# ─── 품질 보고 ─────────────────────────────────────────────────────────────
quality_check:  true  # 재메시 후 스케일드 자코비안 보고 활성화
warn_min_jac:   0.15  # 이 값 미만 요소에 경고 출력

# ─── 패치 폴리싱 (실험적) ─────────────────────────────────────────────────
polish:          false # 나쁜 요소 클러스터 로컬 재메시 (기본: off)
polish_jac:      0.10  # polish 대상 임계값 (J < polish_jac)
polish_max_iter: 2     # 최대 반복 횟수
```

**표 40-1. meshfix YAML 옵션 요약**

| 파라미터 | 기본값 | 설명 |
|---|---|---|
| `lc_target` | 1.0 | 목표 평균 요소 크기 |
| `lc_min` | auto | 최솟값 (-1=자동, dt 기반 또는 edge_min×0.8) |
| `lc_max` | auto | 최댓값 (-1=lc_target×2) |
| `adaptive` | true | MathEval bbox 코너 거리 필드 |
| `algorithm` | hxt | Gmsh 3D 메셔 선택 |
| `optimize_passes` | 3 | 추가 Netgen 최적화 횟수 |
| `gmsh_timeout_s` | 900 | gmsh 한 번의 벽시계 상한(초) — 넘으면 rc 1 |
| `gmsh_log_max_mb` | 64 | gmsh 로그 상한(MB) — 넘으면 rc 1 |
| `refine_surface` | auto | STL feature-edge 세분화 레벨 |
| `warn_min_jac` | 0.15 | 품질 경고 임계값 |
| `polish` | false | 나쁜 요소 로컬 재메시 |

> **gmsh 상한(2026-12-03)**: gmsh 를 부를 때마다(polish 덩어리마다도) 벽시계 `gmsh_timeout_s`(기본 900 초)와 로그 `gmsh_log_max_mb`
> (기본 64 MB — gmsh 의 stdout+stderr)를 잽니다. 넘으면 gmsh 의 프로세스 그룹(래퍼 스크립트가 띄운 gmsh 까지)을 SIGKILL 로 죽이고 종료
> 코드 1 — `[ERROR]` 가 어느 상한인지 말하고, 덱도 반쯤 쓴 `.msh` 도 남기지 않습니다(`.stl` · `.geo` · 상한에서 잘린 로그는 살펴보라고
> `<줄기>__mf.*` 로 남깁니다). polish 에서 걸려도 멈춥니다(덩어리를 건너뛰지 않습니다 — 덩어리마다 상한까지 돌면 끝이 없습니다). 이
> 프로세스의 파일 크기 상한(`prlimit --fsize`)이 로그 상한보다 작으면 로그는 그것까지만 씁니다. 실패 때 화면에는 로그의 끝 100 줄만
> 찍습니다 — 줄바꿈 없는 출력(`\r` 진행 표시)도 있어 16 KiB 까지만, 한 줄이 그보다 길면 그 끝만 찍고 「로그 N 바이트 가운데 끝 M 바이트」
> 라고 알립니다(2026-12-04 — 전엔 한 줄 3 MB 가 통째로 찍혔다). 두 키는 0 보다 큰 수(소수 가능)이고 최상위나 `gmsh:` 절 안에 씁니다 —
> 아니면 종료 코드 1(`Config: …`). meshfix 가 죽으면 gmsh 도 같이 죽습니다(리눅스) — gmsh 를 띄우는 셸은 그룹을 지키는 지킴이 자식 아래에
> 두어, meshfix 가 죽으면 지킴이가 그룹째(래퍼가 exec 없이 띄운 gmsh 까지) 죽입니다(2026-12-04 — 전엔 `PR_SET_PDEATHSIG` 가 셸에만 걸려
> 래퍼 아래 gmsh 가 남았다). Windows 판은 상한을 걸지 않습니다(예전 그대로). 고치기 전 판은 상한이 없어 퇴화한 면에서 gmsh 가 7 분을 돌며
> 로그 2.7 GB 를 썼고, 그 로그를 화면에 통째로 찍었습니다(회귀 `test_meshfix_gmsh_limits.py`).
>
> **gmsh 가 죽었으면 .msh 를 믿지 않는다(2026-12-04).** gmsh 가 신호로 죽었거나 128 이상으로 끝났으면 `.msh` 가 있어도 종료 코드 1 이고
> 그 `.msh` 를 남기지 않습니다 — `Gmsh failed (exit N)` 은 종료 코드로 말합니다. 읽는 `.msh` 는 `$EndNodes` · `$EndElements` 와 머리의
> 개수만큼 줄이 있어야 합니다(모자라면 종료 코드 1). 예전엔 `.msh` 가 있으면 믿어, 쓰다 죽은 `.msh` 로 사면체가 빠진 덱을 종료 코드 0 으로
> 냈습니다. 부모가 `SIGCHLD` 를 무시(`SIG_IGN`)한 채 meshfix 를 띄워도 gmsh 를 띄우는 동안은 기본 처분으로 되돌립니다 — 전엔 끝난 gmsh 가
> 저절로 거둬져 끝을 못 보고 `gmsh_timeout_s` 까지 기다렸습니다(15.2 → 0.2 초).

### 동작 파이프라인

```
[1] K파일 로드 → TET4 파트 추출
        ↓
[2] 메시 분석
    - lc_min/max 자동 계산
    - geomThin 감지 (min_bbox < avg_bbox × 0.3)
    - autoRefineSurface 레벨 결정
        ↓
[3] 경계 STL 추출
    - 비다양체 에지 필터 (Stage 1: 점수 기반)
    - bbox 표면 노드 필터 (Stage 2: 레이캐스팅)
    - 최대 연결 컴포넌트만 유지
        ↓
[4] STL 전처리
    - refine_surface: conforming feature-edge 세분화 (dihedral > 40°)
    - smooth_surface: feature-edge Laplacian 스무딩
        ↓
[5] Gmsh .geo 스크립트 생성
    - ClassifySurfaces{40°} → CreateGeometry → Volume
    - MathEval 적응형 사이즈 필드 (또는 인플레인 4코너 필드)
        ↓
[6] Gmsh 실행 (HXT 알고리즘)
    Mesh 2 → Mesh 3 → OptimizeMesh "Netgen" × N
        ↓
[7] MSH2 파싱 → 스케일드 자코비안 품질 검사
        ↓
[8] (polish=true) 나쁜 클러스터 로컬 재메시
        ↓
[9] K파일 스플라이스 (기존 노드/요소 교체, 다른 파트 보존)
```

> **그림 40-1. meshfix 처리 파이프라인 — 입력 K파일에서 재메시된 출력 K파일까지의 전체 데이터 흐름을 단계별로 나타낸다. [2]~[4]는 전처리, [5]~[6]은 Gmsh 처리, [7]~[9]는 후처리에 해당한다.**

### 적응형 사이즈 필드

MathEval 거리 필드: Gmsh 임베디드 Point 엔티티 없이 순수 수식으로 구현 (HXT 호환).

```
Field[1] = MathEval;
Field[1].F = "Sqrt(Min(Min(d000,d001),Min(...,d111)))";
    ← bbox 8개 코너까지의 최솟값 거리 (수식)

Field[2] = Threshold;
    SizeMin = lc_min     ← 코너 근처: 세밀
    SizeMax = lc_max     ← 내부: 큰 요소

Field[3] = MathEval; F = "lc_target";
    ← 균일 배경 필드

Background Field = Min(Field[2], Field[3]);
```

> **그림 40-2. MathEval 적응형 사이즈 필드 구성 — 8개 bbox 코너까지의 최솟값 거리를 기준으로 코너 근처에서는 lc_min, 내부에서는 lc_target의 요소 크기를 유도한다.**

**얇은 형상 (geomThin) 처리:**
min_bbox < avg_bbox × 0.3인 경우 자동 감지하여 다음을 전환한다.

**표 40-2. geomThin 감지 시 동작 변경**

| 항목 | 일반 형상 | 얇은 형상 (geomThin) |
|---|---|---|
| Mesh 2 (표면 메시) | 실행 | **스킵** |
| 사이즈 필드 | 8코너 3D 필드 | **4코너 인플레인 필드** |
| Netgen OptimizePasses | 실행 | **스킵** |
| autoRefineSurface | 0 (Mesh 2가 대신함) | 1 (필요 시) |

### 스케일드 자코비안 (Scaled Jacobian)

TET4 요소의 형상 품질을 나타내는 무차원 지표.

$$J_s = \frac{6\sqrt{2} \cdot V}{L_{max}^3}$$

여기서 V = TET4 체적, $L_{max}$ = 가장 긴 엣지 길이. 정규 TET4에서 $J_s = 1.0$.

**표 40-3. 스케일드 자코비안 판정 기준**

| 범위 | 판정 | 설명 |
|---|---|---|
| $J_s \geq 0.5$ | **우수** | LS-DYNA 권장 범위 |
| $0.2 \leq J_s < 0.5$ | 양호 | 실용적으로 허용 |
| $0.15 \leq J_s < 0.2$ | 주의 | warn_min_jac 경고 기준 |
| $0.0 < J_s < 0.15$ | **불량** | 재메시 또는 개선 필요 |
| $J_s \leq 0$ | 역전 | 음의 체적 — 해석 불가 |

### 기하학적 품질 한계

90° 직각 코너에 인접한 TET4는 기하 구속으로 인해 이론적 최솟값이 존재한다.

$$J_{s,min}^{corner} \approx 0.03 \sim 0.07 \quad \text{(기하 구속, 요소 크기와 무관)}$$

이 한계는 기하학 수정(코너 라운딩, 필렛 추가) 없이는 개선할 수 없다.

### 패치 폴리싱 (polish)

`polish: true` 설정 시 재메시 후 추가 국소 개선을 시도한다.

**표 40-4. 패치 폴리싱 이중 품질 게이트**

| 조건 | 식 | 의미 |
|---|---|---|
| 최솟값 Jac 유지 | $J_{min,new} \geq J_{min,orig} \times 0.95$ | 최솟값 5% 이상 회귀 시 거부 |
| 불량 수 감소 | $N_{bad,new} < N_{bad,orig}$ | 불량 요소 수가 줄어야 수락 |

두 조건을 모두 만족한 패치만 메시에 머지한다. 하나라도 불만족이면 해당 클러스터는 원본 유지.

### 경계 노드 처리 모드

**표 40-5. boundary_nodes 모드별 동작**

| 모드 | 동작 | 사용 예 |
|---|---|---|
| `free` (기본) | 모든 Gmsh 노드에 새 ID 부여 | 독립 파트 재메시 |
| `fixed` | 경계 노드를 원본 ID에 고정 (좌표 매칭) | 인접 파트와 공유 노드 |
| `snap` | 인접 파트 노드에 snap_tolerance 이내이면 병합 | 파트 간 접합 재메시 |

**지울 절점을 가리키는 칸은 같은 자리의 새 절점으로 바꿔 쓴다 — 못 풀면 덱을 쓰지 않는다(2026-10-16).** 다시 짠
파트의 옛 절점 가운데 다른 파트가 안 쓰는 것은 지워진다(`fixed` 면 짝을 찾은 표면 절점은 남는다). 그 절점을
`*SET_NODE_LIST`·`*BOUNDARY_SPC_NODE`·`*DATABASE_HISTORY_NODE` 등이 가리키면, 예전에는 그대로 둔 덱을 rc 0 으로 냈다 —
LS-DYNA 가 키워드 단계에서 멈추는 덱이다. 지금은 주 덱과 인클루드 닫힘을 `info --strict` 와 **같은 칸 표**로 보고(2026-12-21 부터 온도 · 열 하중 ·
이력 `_ID` · `_LOCAL` · 선형 구속 · 점용접 · 보간 구속의 절점 줄까지, 2026-12-23 부터 `*SET_SEGMENT_GENERAL` 의 SEG · DSEG 줄까지 — 이 전 판은 그 줄을 못 보고 rc 0 으로 냈다),
그 칸을 **그 파트의 새 절점 가운데 옛 자리에서 `snap_tolerance`(기본 0.001) 안의 가장 가까운 것**으로 바꿔 쓴다
(재결속 — plan2 P2-6). 이웃 파트의 절점으로는 옮기지 않는다(다른 물체로 옮겨 가면 안 된다). 하나라도 못 풀면 그 줄을
짚고 rc 1 로 끝내며 덱을 남기지 않는다. 쓴 뒤 같은 표로 다시 보아 지운 절점을 가리키는 칸이 없음을 확인한다.

**지울 사면체를 가리키는 카드가 있으면 덱을 쓰지 않는다(2026-12-05 · δ8b · 사용자 결정 K2 (가)).** 이 op 은 그 파트의 TET4 를 모두 지우고
새 번호로 다시 짠다. 그 요소를 `*SET_SOLID` · `*DATABASE_HISTORY_SOLID` · `*INITIAL_STRESS_SOLID` 같은 카드가 가리키면 예전엔 그 카드를
원문 그대로 실어 없는 요소를 가리키는 덱을 rc 0 · 경고 없이 냈다(그때는 `info --strict` 도 못 잡았다 — 2026-12-12 부터 잡는다 · §11). 이제
gmsh 를 돌리기 전에 주 덱과 인클루드
닫힘을 번호 참조 정본(`parser/IdRefs`)으로 보고, 하나라도 있으면 블록마다 `· <키워드>(줄 L) N 곳 · 첫 줄 M · 요소 a, b …` 를 짚고 rc 1 로
끝낸다(`preview: true` 도 같다). 정본이 칸 뜻을 단정하지 못한 솔리드 블록(`*SET_SOLID_GENERATE` · 이력 `_ID` · 초기 변형률 …)도 지울
사면체를 가리키지 않는다고 증명할 수 없어 거절한다(이월 적용과 같은 규칙). 셸 카드의 같은 번호는 다른 요소라 세지 않는다. 그 카드를 남는
요소 · 다른 세트로 옮기거나 지운 뒤 다시 돌린다(회귀 `test_removed_elem_refs.py` K-2). 요소 죽임 `*DEFINE_ELEMENT_DEATH_SOLID`(맨 · `_TITLE` 의
Card 1 칸 1 = EID)도 2026-12-11 부터 같은 정본이 읽는다(사용자 결정 K5 (가) — `_SET` 은 세트 번호 · 회귀 K-5).

| 가리킨 절점 | 결과 |
|---|---|
| 표면 절점 | gmsh 가 같은 자리에 절점을 두면 새 번호로 바뀐다(실측: 판 꼭짓점 8개를 가리킨 세트·SPC·이력 → 9곳 재결속 · 좌표 동일 · 산출 `--strict` 통과). `boundary_nodes: fixed` 면 짝을 찾은 표면 절점은 원래 번호가 남는다 |
| 내부 절점 | 다시 짠 메시에 같은 자리 절점이 거의 없어 멈춘다 — 그 카드를 남는 절점이나 세트로 옮긴 뒤 다시 돌린다 |
| 인클루드 안 · 자유형식 줄 | 제자리에 바꿔 쓸 수 없어 멈춘다 |

**`preview: true`** — gmsh 를 찾지도 돌리지도 않고, 다시 짜면 지워질 절점을 가리키는 칸을 위 표대로 갈라 짚는다
(멈출 칸이 있으면 rc 1 · 덱을 쓰지 않는다). StepForge Q11 의 「사전 조회」를 별도 op 대신 이 옵션으로 지었다 —
저쪽 도구와 이름이 겹칠 일이 없다(사용자 결정 2026-10-16).

### 실행 예시

```yaml
# 예시: arc30 평면 TET4 메시 재메시
model:      examples/arc30/arc30_flat_tet.k
output:     output/remeshed.k
pid:        1
lc_target:  5.0
adaptive:   true
warn_min_jac: 0.15
```

실행 출력:
```
PID 1 TET4:              3000
  lc_min=1  lc_max=10
Gmsh TET4:               34695
Min scaled Jacobian:     0.0675
Avg scaled Jacobian:     0.405
[WARN] 847 elements below warn_min_jac=0.15
Total time: 13.6 s
```

> **그림 40-3. meshfix 실행 출력 예 — 입력 3,000개 TET4가 34,695개로 재메시됨. 스케일드 자코비안 통계와 품질 경고가 출력된다. 847개 불량 요소는 박스 90° 코너의 기하 구속에 의한 것으로, 기하학 수정 없이는 개선 불가하다.**

### 주의사항

- **Gmsh 필수**: 위 **Gmsh 탐색 순서**(환경변수 `KOOREMAPPER_GMSH` → 바이너리 옆 `gmsh/`·`gmsh-<ver>/` → `PATH` → `/opt/gmsh-*/bin/`) 중 하나에 배치 필요
- **TET4 전용**: 입력 파트는 TET4 (또는 퇴화 HEX8) 형식이어야 함
- **처리 시간**: 10만 요소 이상에서 수 분 소요 가능
- **polish 제한**: `polish: true`는 실험적 기능. 90° 코너 구속 형상에서는 불량 수 감소 불가로 자동 스킵


### 새 절점과 경계 조건 (2026-12-19 · 사용자 결정 A4)

다시 짠 파트의 새 절점(같은 자리로 옮긴 표면 절점 밖)은 절점 세트 · IV · SPC 줄에 넣지 않습니다. 그 파트의 절점이 목록 세트 · IV · SPC 줄에
있었으면 `[WARN] meshfix: 새 형상의 새 절점 N 개는 … 넣지 않았다 — …` 한 줄을 냅니다(§39 「새 절점의 부모 절점 규칙」). N 은 더한 절점에서
재결속으로 옛 절점의 세트 · 줄을 받은 같은 자리 새 절점을 뺀 수입니다. 회귀 `test_new_node_refs.py` K-13g.

---

## 41. 수학 이론

### 41.1 등매개변수 매핑 (map)

HEX8 요소의 자연 좌표계 (ξ, η, ζ) ∈ [-1, 1]³:

$$\mathbf{x}(\xi,\eta,\zeta) = \sum_{i=1}^{8} N_i(\xi,\eta,\zeta)\,\mathbf{x}_i$$

역매핑 (Newton-Raphson):

$$\begin{pmatrix} \Delta\xi \\ \Delta\eta \\ \Delta\zeta \end{pmatrix} = \mathbf{J}^{-1} (\mathbf{x}_{target} - \mathbf{x}(\xi,\eta,\zeta))$$

야코비안 행렬:

$$J_{ij} = \frac{\partial x_i}{\partial \xi_j} = \sum_{k=1}^{8} \frac{\partial N_k}{\partial \xi_j} x_{ki}$$

### 41.2 선형 탄성 재료 모델

라메 상수:

$$\lambda = \frac{E\nu}{(1+\nu)(1-2\nu)}, \quad \mu = G = \frac{E}{2(1+\nu)}$$

구성 방정식 (Voigt 표기):

$$\begin{pmatrix} \sigma_{xx} \\ \sigma_{yy} \\ \sigma_{zz} \\ \sigma_{xy} \\ \sigma_{yz} \\ \sigma_{xz} \end{pmatrix} = \begin{pmatrix} \lambda+2\mu & \lambda & \lambda & 0 & 0 & 0 \\ \lambda & \lambda+2\mu & \lambda & 0 & 0 & 0 \\ \lambda & \lambda & \lambda+2\mu & 0 & 0 & 0 \\ 0 & 0 & 0 & \mu & 0 & 0 \\ 0 & 0 & 0 & 0 & \mu & 0 \\ 0 & 0 & 0 & 0 & 0 & \mu \end{pmatrix} \begin{pmatrix} \varepsilon_{xx} \\ \varepsilon_{yy} \\ \varepsilon_{zz} \\ 2\varepsilon_{xy} \\ 2\varepsilon_{yz} \\ 2\varepsilon_{xz} \end{pmatrix}$$

### 41.3 Kirchhoff 판 이론 (bend/indent)

중립면에서 거리 z인 지점의 변형률:

$$\varepsilon_{11}(z) = -z \kappa_{11}, \quad \varepsilon_{22}(z) = -z \kappa_{22}, \quad 2\varepsilon_{12}(z) = -2z \kappa_{12}$$

모멘트-곡률 관계 (굽힘 강성 D):

$$D = \frac{E t^3}{12(1-\nu^2)}$$

$$M_{11} = D(\kappa_{11} + \nu \kappa_{22}), \quad M_{22} = D(\kappa_{22} + \nu \kappa_{11}), \quad M_{12} = D(1-\nu)\kappa_{12}$$

### 41.4 형성 변형률 이론 (formstrain)

이면각 θ, 인접 셸 중심 간 거리 L:

$$\kappa = \frac{\theta}{L}$$

면외 굽힘 변형률 (두께 방향 선형 분포):

$$\varepsilon_{top} = +\frac{t}{2}\kappa, \quad \varepsilon_{bot} = -\frac{t}{2}\kappa$$

등가 소성 변형률 (Von Mises 기준, 단축 가정):

$$\overline{\varepsilon}^p = \frac{2}{\sqrt{3}} |\varepsilon_{max}|$$

---

## 42. 출력 파일 형식

### dynain 파일 (`*INITIAL_STRESS_SOLID`)

파일 이름은 `<output>.dynain` 입니다(assemble·squeeze·restack 등, prestress 는 §6). 머리 `$` 주석 뒤 요소마다 두 줄을 씁니다.

```
*INITIAL_STRESS_SOLID
$#     eid      nint     nhisv     large    iveflg    ialegp    nthint    nthhsv
         3         1         0         0         0         0         0         0
$#  sigxx     sigyy     sigzz     sigxy     sigyz     sigxz       eps
 5.654e+03 2.423e+03 2.423e+03 0.000e+00 0.000e+00 0.000e+00 0.000e+00
```

카드 1 은 매뉴얼 그대로 **I10×8**(EID NINT NHISV LARGE IVEFLG IALEGP NTHINT NTHHSV)이다(2026-10-16). 그 전에는
`I10 + I8×5` 로 썼다 — 지금 값(NINT=1 · 나머지 0)은 10칸 창에 우연히 들어가 맞게 읽혔지만, 다섯째·여섯째 칸이
0 이 아니게 되는 날 IVEFLG 가 틀리게 읽힐 꼴이었다. **값은 같고 바이트만 다르다** — 옛 판으로 만든 `.dynain` 도
LS-DYNA 는 같은 값으로 읽는다. 이 카드를 쓰는 자리 넷(prestress · assemble 의 `.dynain`·덱 내장 · cclip)이 한 곳
(`include/parser/InitialStressCard.h`)에서 쓴다.

### 사면체 요소 연결 순서

TET4 는 `*ELEMENT_SOLID` 8절점 칸에 LS-DYNA 규정대로 **N1, N2, N3, N4, N4, N4, N4, N4** 로 씁니다(elform 하향, split_fillet 분할 등). LS-DYNA R16 Vol I 는 이 순서를 어기면 초기화에서 negative volume 으로 종료한다고 적고 있고, KooRemapper 도 이 순서만 TET4 로 다시 읽습니다.

### IGA 포함 메인 파일 구조

```
*KEYWORD
...원본 FE 키워드...
*INCLUDE
 result_iga_p1.k
*END
```

### dynain embed 모드 (`dynain_embed: true`)

별도 `.dynain` 파일 없이 `*INITIAL_STRESS_SOLID` 블록을 메인 `.k` 파일에 직접 삽입.

---

## 43. 추가 op 레퍼런스 (v1.8.0 대조 추가)

정본에 전용 섹션이 없던 op 들을 v1.8.0 바이너리 기준으로 간결히 정리한다. 각 op 의 근거(help / examples / pyKooCAE 페이지)를 함께 표기한다.

> **'숨은 op' 은 없다** — `extract-surface`·`tetremesh`·`merge`·`strip`·`cnrb2solid` 와 `meshfix`(§40)는
> `KooRemapper --help` 의 **`[표면·재메시]` 범주에 그대로 나온다**(2026-09-18 확인). 예전 판의 '숨은 op' 표기는 삭제했다.
> 여기 정리한 이유는 help 목록에서 빠져서가 아니라 정본에 전용 섹션이 없었기 때문이다.

### 43.1 battery — 배터리 셀 생성

**용도**: 배터리 셀(적층 `stacked` / 권취 `wound`) 모델을 YAML 설정에서 생성한다. 스웰링(`mode: swell`) · 외압(`mode: bare`) 데크도 여기서 짓는다.

**`swell` · `bare` 는 준정적 과도해석이다(동적 이완이 아니다).** 두 데크에 `*CONTROL_DYNAMIC_RELAXATION` 카드가 있지만 `IDRFLG` 가 0(켜지 않음)이고 이완
단계용 곡선(`SIDR` 1 · 2)도 없어, LS-DYNA 는 이완 단계 없이 `ENDTIM`(= `dr_endtim`)까지 보통의 과도해석으로 푼다. 평형에 이르렀는지는 해석이 끝난 뒤
운동에너지와 내부에너지의 비로 본다 — 수렴했다고 저절로 멈추지 않는다. 예전 판의 이 글은 「동적 이완으로 평형을 잡는다」 고 적었다(2026-12-23 에 바로잡음 · 데크는 그대로).

**`swell` 의 온도는 0 에서 1 로 오른다(2026-12-24 · 사용자 결정).** 전극의 팽창은 `*MAT_ADD_THERMAL_EXPANSION`(계수 = 팽창률 × SOC)과 `*LOAD_THERMAL_VARIABLE`
로 준다. 온도는 `dr_endtim` 의 앞 절반에 0 에서 1 로 오르고 그 뒤로 1 을 지킨다(`bare` 의 외압과 같은 시간). 전엔 곡선이 처음부터 1 이었다. LS-DYNA 는 시작할 때의
온도를 기준으로 삼고 온도가 **바뀐 만큼**만 팽창시키므로(Vol_I 33-169 · Vol_II 2-140), 매뉴얼대로면 전에 만든 `mode: swell` 데크는 부풀지 않는다. **그 데크로 낸
결과는 쓰지 말고 다시 지어 다시 푼다.** 라이선스가 만료되어 솔버로는 재지 못했다. 처음 돌릴 때 전극 두께가 늘었는지와 `glstat` 의 내부에너지를 먼저 본다.

- 앞 단계에서 이미 부푼 batch 사슬(`use_dynain: true` 이고 `phase_modes: [swell, swell]` 이거나, 맨 위 `mode: swell` 에 `phases: [1, 2]`)의 뒤 데크는 온도를 1 로 붙든다.
  다시 올리면 두 번 부푼다. `[dent, swell]` 처럼 앞 단계가 부풀지 않았으면 올린다.
- `dynain_file` 을 손으로 적은 데크는 그 파일이 이미 부푼 상태인지 알 수 없어 늘 올린다.
- 온도를 올리는 데크에서 해석 끝 시간(`dr_endtim` · `dent` 와 `side` 는 `termination_time`)이 0 이하면 데크를 쓰지 않고 종료 코드 1 이다.
- battery 데크는 `phase: 2` 여도 열 해석을 켜지 않는다. `*LOAD_THERMAL_*` 은 열 해석 · 열-구조 연성 해석에서 무시되고(Vol_I 33-151), 열 해석은 모든 파트에 열
  재질을 요구하는데 전해질 · PCM · 압입자 · 바닥판에는 없다. 2026-12-24 전엔 모든 `phase: 2` 데크에 `*CONTROL_SOLUTION` 2 와 `*CONTROL_THERMAL_*` 이 들었다.
- 온도 하중은 battery 가 지은 절점에만 건다(2026-12-26). 지은 절점을 모두 담은 절점 세트(SID 4 `Battery_All_Nodes`)를 `*LOAD_THERMAL_VARIABLE` 의 NSID 로 적는다. 전엔 NSID 0(모든
  절점 — Vol_I 33-168)이었다. battery 하나로 된 덱의 온도는 전과 같다. `assemble` 에 얹으면 기존 데크의 절점은 빠진다 — 이 온도는 실제 온도가 아니라 충전에 따른 팽창의
  크기(0 ~ 1)라 기존 데크에는 뜻이 없다. 전엔 기존 데크의 파트에 열팽창 계수가 있으면 그 파트도 1 도만큼 늘어났고, 부푸는 battery 를 둘 얹으면 하중이 겹쳤다.
- `assemble` 의 `battery` 는 온도를 battery 설정의 해석 끝 시간으로 올린다. 기존 데크의 `ENDTIM` 이 부풂이나 압입이 끝나는 시간보다 짧으면 `[WARN]` 으로 몇 배에서 멈추는지
  말한다. 부풀지 않는 `dent` · `side` 의 압입과 `bare` 의 외압도 같다(2026-12-26 — 전엔 부푸는 battery 만 말했다). 기존 데크의 온도 하중이 모든 절점(NSID 0)에 걸려 있으면 battery 의 절점에서 겹친다고, 종류가 다르면 함께 쓸 수 없다고(Vol_I 33-151) `[WARN]` 으로 말한다. 덱이 열
  해석을 켜면(`*CONTROL_SOLUTION` 1 · 2) 온도 하중이 무시된다고 `[WARN]` 으로 말한다. 회귀 `test_battery_swell_ramp.py` · `test_battery_phase2_swell.py` · `test_battery_swell_nodes.py`.

**`phase: 2` 는 부풀린 다음 누른다(2026-12-24 · 사용자 결정).** `use_dynain` 이 아닌 `phase: 2` 데크는 `mode` 와 상관없이 위와 같은 온도 하중으로 부풀린다. `dent` · `side` 는
`termination_time` 의 앞 절반에 부풀고, 압입자는 그동안 제자리에 붙들려 있다가 뒤 절반에 누른다. 전엔 0 초부터 눌렀고 부풂은 `*INITIAL_STRAIN_*` 카드뿐이었다. LS-DYNA 는 이 카드를
후처리에만 쓰므로(Vol_I 28-73), 매뉴얼대로면 전에 만든 데크는 부풀지 않은 셀을 누른 것이다. **그 데크로 낸 결과는 쓰지 말고 다시 지어 다시 푼다.** 솔버로는 재지 못했다.

- `ramp_time` 이 뒤 절반에 들어가면 그대로 지킨다. 길면 뒤 절반에 맞춰 줄이고 `[WARN]` 으로 몇 배 빨라지는지 말한다. 기본값(`ramp_time` · `termination_time` 모두 0.005 초)이
  그렇다. 적은 속도로 누르려면 `termination_time` 을 `ramp_time` 의 두 배 이상으로 적는다.
- `displacement` 는 전처럼 압입자의 처음 자리에서 잰다. 셀과 압입자의 처음 틈(기본 0.1 mm)보다 많이 부풀면 압입을 시작하기 전에 닿는다. 셀은 두께로도 폭으로도 부푸니
  `dent` · `side` 모두 해당한다. 그 틈은 `plate_gap` 으로 늘린다. `ramp_time` 이 0 이하면 데크를 쓰지 않고 종료 코드 1 이다.
- 팽창은 세 방향 모두 같다(`*MAT_ADD_THERMAL_EXPANSION` · 전극이 등방 탄성이라 방향마다 다르게 줄 수 없다 — Vol_II 2-139). 전의 `*INITIAL_STRAIN_*` 은 두께 방향 값만 적었다.
- `bare` 는 외압과 온도가 `dr_endtim` 의 앞 절반에 함께 오른다. `swell` 은 `phase: 1` 의 `swell` 과 같다.
- `use_dynain: true` 인 `phase: 2`(`mode: swell` 은 빼고 — 온도 하중으로 부푼다)와 `swelling.enabled: false` 인 `phase: 2` 는 0 초부터 누른다. 2026-12-24 부터 이 둘도 열
  해석을 켜지 않는다.
- `assemble` 에 얹은 기본 전극(두께 셸)의 `phase: 2` 는 전엔 종료 코드 1 이었다(번호를 옮기는 규칙이 `*INITIAL_STRAIN_TSHELL` 을 몰랐다). 이제 얹힌다.
  회귀 `test_battery_phase2_swell.py`.

**하중 곡선은 끝값을 붙든다(2026-12-26).** LS-DYNA 의 하중 · 운동 곡선은 마지막 점 뒤에서 0 이다(Vol_I 17-100 비고 5). 그래서 붙드는 값의 마지막 점을 해석 끝보다 훨씬 멀리(1.0E+20)
둔다. 이 곡선들은 LS-DYNA 가 다시 나누지 않으므로(`*CONTROL_SOLUTION` 의 `LCINT` 는 재질의 곡선에만 쓰인다 — Vol_I 12-527) 앞의 점은 그대로다.

- `hold: true`(기본)의 압입 곡선 — 다 누른 자리를 해석이 끝날 때까지, 해석을 늘려도 붙든다. 전엔 누른 뒤 남는 시간이 `ramp_time` 의 10 % 이하면(기본값의 `phase: 1` 도) 붙드는 점이 없었다.
  **`termination_time` 이 `ramp_time` 보다 길되 1.1 배 이하인 데크는 그 사이 압입자가 처음 자리로 돌아갔다 — 다시 지어 다시 푼다.** `hold: false` 는 전처럼 다 누른 때에 곡선이 끝나 압입자가 돌아간다.
- `mode: bare` 의 외압 곡선 — 전엔 `dr_endtim` 에서 끝나, 해석 시간을 늘리거나 더 긴 덱에 얹으면 외압이 사라졌다.
- `assemble` 에 얹은 battery 의 압입자는 기존 덱의 `ENDTIM` 이 `termination_time` 보다 길어도 누른 자리에 남는다. 그때 내던 `[WARN]` 은 없앴다.
- 압입자를 짓는 데크의 `ramp_time` 과 `bare` 의 `dr_endtim` 이 0 이하면 데크를 쓰지 않고 종료 코드 1 이다. 전엔 시간이 늘지 않는 곡선을 종료 코드 0 으로 냈다(온도로 부풀리는 데크만 거절했다).
- 회귀 `test_battery_load_curves.py`.

**압입자의 자리와 처음 틈(2026-12-24 · 사용자 결정).** 처음 틈은 셀의 바깥 면(파우치 두께까지)에서 압입자까지의 거리다. `plate_gap`(기본 0.1 mm)이 정하고,
`indenter.offset` 을 적으면 그 값이 이긴다. 둘을 다른 값으로 적으면 `[WARN]` 이 어느 쪽을 썼는지 말한다. 전엔 `plate_gap` 을 읽기만 하고 늘 `offset`(기본 1.0)을 썼다.
**두 키를 적지 않은 덱은 처음 틈이 줄어 같은 `displacement` 로 그만큼 더 누른다**(적층 `dent` 는 1.0 에서 0.1 로 — 0.9 mm). 적층 `dent` 를 전과 같게 두려면
`plate_gap: 1.0` 을 적는다.

- `mode: side` 의 압입자(원통 · 못)는 셀의 +X 바깥 면 옆에 놓여 -X 로 누른다. 전의 권취 원통은 셀 아래 바닥판 속에 놓여 셀에 닿지 않았다. `indenter.cx` 는 `side` 에서 쓰지 않는다.
- `side` 는 압입자의 X 만 풀고 나머지를 묶는다. 전엔 처방 운동이 미는 X 를 `*BOUNDARY_SPC_SET` 이 함께 묶고 Z 를 풀었다(적층 · 권취). **전에 만든 `side` 데크로 낸 결과는 쓰지
  않는다.**
- 권취 파우치의 모서리 반지름은 셀 두께의 절반을 넘지 않는다. `pouch.r_fillet` 이 더 크면(기본 2.0 mm 에서는 9 바퀴 이하의 얇은 셀) 절반으로 줄여 짓고 `[WARN]` 이 말한다. 전엔
  파우치의 윗면이 솟거나 아랫면에 겹쳤다. 그런 덱은 절점 번호도 전과 다르다. 전에 푼 `phase: 1` 의 dynain 을 새로 지은 `phase: 2` 에 물리지 말고 `phase: 1` 부터 다시 짓는다.
- `phase: 1` 의 dynain 을 받는 `phase: 2` 에서도 처음 틈은 부풀지 않은 면에서 잰다. `phase: 1` 의 부풂이 틈(기본 0.1 mm)보다 크면 압입자와 겹친 채로 시작한다. 그때는 `plate_gap` 을 부푼
  만큼 늘린다. `dent` 의 바닥판도 같다 — 그때는 `ground_plate.gap` 을 늘린다(2026-12-28). 덱을 지을 때 그 dynain 이 덱의 폴더에 이미 있으면 압입자의 앞면과 바닥판의 윗면을 넘어온 깊이와 적을 틈을 `[WARN]` 이 말한다(2026-12-26 — 덱과 종료 코드는 그대로 · 회귀
  `test_battery_dynain_overlap.py`). `phase: 1` 을 풀기 전에 두 덱을 같이 지으면 재지 못한다 — 푼 뒤 같은 설정으로 한 번 더 지으면 말한다.
- 권취의 `side` 는 기본값이면 빈 파우치 모서리만 누른다. 압입자에서 가장 가까운 감은 층까지 2.45 mm 인데 `displacement` 는 1.1 mm 다. 층까지 누르려면 `pouch.r_fillet` 을 줄이거나(0.5 면
  0.95 mm) `displacement` 를 늘린다. 적층은 기본값에서 0.75 mm 다.
- `indenter.cy` 는 `dent` 와 권취의 못에만 쓴다. `side` 의 원통은 Y 전체에 걸치고, 적층의 못은 늘 가운데다.
- 회귀 `test_battery_indenter_place.py`.

**셀의 받침과 적층의 묶기(2026-12-27 · 사용자 결정).** `dent` 덱은 바닥판이 셀을 받친다. 바닥판(적층은 PID 101 · 권취는 파트 세트 109)과 셀 파트 세트 102 사이의 접촉(CID 3
`Ground_Plate_to_Cell`)을 압입자 접촉과 같은 값으로 쓴다. `side` 덱은 절점 세트 1(`Fix_Bottom_Edge`)을 `*BOUNDARY_SPC_SET` 으로 여섯 자유도 모두 묶는다. 세트 1 은 적층이면 파우치
아랫면의 둘레, 권취면 파우치 -Y 끝의 둘레다. 전엔 둘 다 없어 압입자가 놓여 있는 셀을 밀었고 셀이 바닥판을 지나갔다. **전에 만든 `dent` · `side` 덱으로 낸 결과는 쓰지 말고 다시 지어 다시 푼다.**
받침을 손으로 더해 쓰던 덱은 다시 지은 뒤 그 카드를 넣지 않는다. 접촉이 두 벌이면 힘도 두 번 걸린다.

- 바닥판까지의 틈은 `ground_plate.gap`(기본 0.1 mm — 압입자의 처음 틈과 같다)이다. 적층 · 권취 모두 파우치의 바깥 면에서 잰다. 셀이 이 틈만큼 밀린 뒤에야 받침이 듣는다. 압입자가 셀에 닿은
  뒤 미는 거리가 틈보다 길지 않으면 끝까지 받치지 못하므로 `[WARN]` 이 두 값을 말한다. 바닥판이 셀과 겹친 채로 시작해도 말한다.
- **2026-12-28 — 기본 틈이 1.0 에서 0.1 로 줄었다.** 전의 기본값은 미는 거리(1.1 − 0.1 = 1.0)와 같아 기본 압입이 바닥판에 닿기 전에 끝났다. 권취의 틈은 전엔 파우치의 중심면에서 재어
  실제로는 두께의 절반(기본 0.0765 mm)만큼 좁았다. `ground_plate.gap` 을 적지 않은 `dent` 덱은 다시 지으면 바닥판이 0.9 mm(권취 0.8235 mm) 올라오고, 결과도 달라진다. 전과 같은 자리에 두려면 적층은
  `ground_plate.gap: 1.0`, 권취는 `0.9235` 로 적는다. `side` 덱도 바닥판을 지어 자리가 바뀌지만 셀과 닿지 않아 해석은 같다.
- 적층의 PCM(`pcm.thickness` 기본 1.0 mm)이 얇은 셀보다 두꺼우면 아랫면이 셀보다 낮다. 바닥판에 걸리면 `[WARN]` 이 깊이와 적을 틈을 말한다. 기본 치수에서는 단위셀이 하나여도 걸리지 않는다(0.02 mm 남는다).
- 적층의 파우치와 맨 바깥 집전체를 떨어진 채로 묶는다. 둘의 중심면은 파우치 두께의 절반과 전해질 틈을 더한 만큼(기본 0.2765 mm) 떨어져 있다. 전의 `*CONTACT_TIED_SURFACE_TO_SURFACE` 는 묶는 거리를
  정해 주지 않아 두께와 격자 크기로 정해졌고(Vol_I 11-125), 기본 치수면 `tier: 0` 부터 한 절점도 묶이지 않았다. 이제 `*CONTACT_TIED_SHELL_EDGE_TO_SURFACE_BEAM_OFFSET` 을 쓰고 묶는 거리를
  틈의 1.1 배로 못 박는다. 전극 바깥으로 나온 파우치 테두리는 묶이지 않는 것이 맞다. **적층 덱은 `mode` 와 상관없이 모두 다시 짓는다.**
- PCM 의 두 강체 파트(PID 30 · 31)는 가운데 절점을 나눠 쓴다. 절점을 나눠 쓰는 강체는 하나로 합쳐야 하므로(Vol_I 10-169) `*CONSTRAINED_RIGID_BODIES` 한 장을 쓴다. PCM 이 없는 덱(`no_pcm` …)에는 없다.
- 작은 적층 셀을 OpenRadioss 로 풀어 보았다. 받침이 없던 덱은 셀이 통째로 밀렸고, 새 덱은 바닥판이 받쳤다. 묶기도 `tier: 1` 에서 옛 덱은 파우치의 안쪽 절점 1,156 개가 모두 빠졌고 새 덱은 전극 바깥의
  128 개만 빠졌다. LS-DYNA 로는 재지 못했다(라이선스 만료). 처음 돌릴 때 셀이 바닥판에서 멈추는지와 `d3hsp` 의 묶이지 않은 절점 수를 먼저 본다.
- 회귀 `test_battery_supports.py`.

**외압과 공기주머니의 방향(2026-12-24).** `mode: bare` 의 `external_pressure`(기본 5.0 MPa)는 파우치를 안으로 누른다. 전엔 `*LOAD_SEGMENT_SET` 의 배율이 음수라 바깥으로 당겼고, 적층은
아랫면의 세그먼트가 반대로 향해 셀을 통째로 미는 힘까지 걸렸다. 양의 압력은 세그먼트 법선의 반대쪽으로 누른다(Vol_I 그림 33-12). **전에 만든 `bare` 데크로 낸 결과는 쓰지 말고 다시 지어 다시
푼다.** 같은 값의 외압이 바깥으로 당기게 하려면 음수를 적는다. 부호는 OpenRadioss 로 요소 하나를 눌러 확인했다.

- `airbag_fill: true` 의 세그먼트도 모두 바깥을 본다(Vol_I `*AIRBAG` — 법선은 부피의 바깥을 향해야 한다). 전엔 적층은 모두, 권취는 Y 양 끝면이 안을 봤다. 그 데크도 다시 짓는다.
- 회귀 `test_battery_pouch_segments.py`.

**호출형태**: yaml-config op.

```bash
KooRemapper battery <config.yaml>
```

**주요 config 키** (예제 관찰 기반 — `examples/battery/swell/*`; help 는 필드 문서를 출력하지 않음):
**표 43-1. battery 주요 config 키 — 셀 형식·치수·층 두께·스웰링·준정적 해석 파라미터.**


| 키 | 설명 |
|---|---|
| `output` | 출력 접두사/경로 |
| `model_type` | `stacked` 또는 `wound` |
| `tier` / `phase` / `mode` | 티어·페이즈 지정, `mode` 는 `dent`(기본) · `side` · `bare` · `swell` — 다른 값이면 아무 덱도 쓰지 않고 종료 코드 1(2026-11-22 · 못 압입자는 `mode: side` 에 `indenter.type: nail` 이다. 전엔 적층은 압입자 없이 없는 세트를 묶고 권취는 움직이지 않는 압입자를 지어 종료 코드 0) |
| `solid_electrode` / `solid_elform` | 전극층 solid 화, (wound) 1=reduced/2=full |
| `all_shell` | 전극 · 섞은 집전체(`merge_cc`) · 위아래 전해질을 두께 셸 · 솔리드 대신 `*ELEMENT_SHELL` 로 짓는다. `solid_electrode` 를 같이 적어도 이 값이 이긴다. 셸의 두께는 `*SECTION_SHELL` 이 정하므로(Vol_I `*SECTION_SHELL` T1 ~ T4) 층마다 그 두께를 적은 섹션을 쓴다 — SECID 2(양극) · 4(음극) · 9(섞은 집전체) · 15(전해질). 적층의 위아래 전해질은 PID 14 `Electrolyte_Face` 이고, 둘레의 전해질 기둥은 솔리드라 PID 13 에 남는다. **2026-12-28 전에 만든 `all_shell` 덱은 다시 짓는다** — 그 파트들이 두께 셸(`*SECTION_TSHELL`)이나 솔리드 섹션을 가리켜 셸에 두께가 없었다(작은 셀을 OpenRadioss 의 starter 에 넣으면 적층은 오류 437 개, 권취는 2,677 개로 멈췄다. 이제 오류가 없고, 파트마다의 무게가 두께 셸로 지은 덱과 같다). 적층의 섞은 집전체도 전엔 솔리드라 기본 두께에서 두 포일의 합보다 2.75 배 무거웠다. 양극 · 분리막 · 음극 층은 절점을 나눠 쓰지 않고 접촉으로만 만난다. 회귀 `test_battery_deck_refs.py` |
| `geometry.cell_width` / `.cell_height` / `.n_unit_cells` | 셀 치수·(stacked) 단위셀 수 |
| 개수 칸의 하한 | `geometry.n_unit_cells`(적층) · `wound.n_winds`(권취) · `indenter.n_radial` · `ground_plate.n_x` · `n_y`(적층 — 권취는 1 로 쓴다) · `pouch.n_fillet_segs`(적층)는 1 이상, `indenter.n_circ` 는 3 이상이다. 그 칸을 쓰는 덱에서 모자라면 덱을 쓰지 않고 종료 코드 1 로 칸과 적은 값을 말한다(2026-12-28 — 전엔 종료 코드 0 으로 요소 없는 파트 · 없는 파트를 가리키는 묶기 · 좌표가 `nan` 인 절점 · 뒤집힌 압입자 요소를 냈다). `geometry.capacity` · `target_thickness` 로 셈한 개수는 늘 1 이상이다. 회귀 `test_battery_deck_refs.py` |
| `layer_thickness.*` | al_cc·cathode·separator·anode·cu_cc·pouch·electrolyte_buffer 두께 [mm] |
| `pouch.*` | 필렛·버퍼·돔캡 파라미터. (wound) `r_fillet` 은 셀 두께의 절반까지만 쓴다(위 글) |
| `plate_gap` / `indenter.offset` | `dent` · `side` 의 처음 틈 [mm] — 셀 바깥 면에서 압입자까지. 기본은 `plate_gap` 0.1 이고 `indenter.offset` 을 적으면 그 값이 이긴다(2026-12-24 — 전엔 `plate_gap` 을 쓰지 않았고 틈은 1.0 이었다). 0 보다 작으면 겹친 채로 시작한다고 `[WARN]` |
| `wound.flat` / `.flat_ratio` / `.n_winds` | (wound) 편평·비율·권취 수 |
| `wound.layer_gap_frac` (또는 맨 위 `layer_gap_frac`) | (wound · 편평) 감은 층 사이 틈 = 단위셀 두께 × 이 값. 두 자리 다 받는다 — 둘 다 적으면 `wound:` 아래 값이 이기고, 값이 다르면 경고 한 줄(2026-12-03 · 사용자 결정 「모두 읽게 고친다」). 전엔 맨 위만 읽어 `wound:` 아래에 적은 권취 스웰 예제 아홉(`examples/battery/swell/wound/`)의 0.1 이 말없이 0 이었다 — 이제 그 예제 덱은 감은 층 사이가 벌어져 셀이 두꺼워진다(`wound_swell_small` tier -1 에서 2.543 → 2.683 mm) |
| `materials.al_cc` / `.cu_cc` 의 `E` · `nu` · `rho` | 집전체 재질(`*MAT_JOHNSON_COOK`). E 나 nu 를 주면 G 를 E / 2(1 + nu) 로 셈한다. `merge_cc: true` 의 섞은 집전체도 준 값으로 섞는다(2026-12-23 고침 — 전엔 G 와 섞은 집전체가 프리셋 그대로여서 E 와 G 가 어긋난 카드였다). 섞는 몫은 두 포일의 두께 비다 — 구리는 `layer_thickness.cu_cc` / (`cu_cc` + `al_cc`)이고 기본 두께면 0.4 다(2026-12-26 고침 — 전엔 두께를 바꿔도 구리 0.4 · 알루미늄 0.6 이라 섞은 층의 무게와 강성이 두 포일의 합과 달랐다). 주지 않으면 프리셋 그대로다. 회귀 `test_added_card_fields.py` · `test_battery_given_values.py` |
| `pouch_expand_ratio` | (stacked) 파우치의 처음 두 축 인장 변형률. 응력은 파우치 재질의 E(`materials.pouch.E` · 기본 69000) × 이 값이고, 셸마다 그 면 안의 두 축에 건다 — 윗면 · 아랫면은 XX = YY, 옆면은 그 면의 두 축, 둥근 모서리는 기운 면을 따른다(이 카드의 응력은 전역 좌표다 — Vol_I 28-98 · 2026-12-26 고침 — 전엔 E 를 어떻게 주어도 70000 을 곱했고, 옆면에도 XX = YY 로 적어 면 밖 응력이었다). `*INITIAL_STRESS_SHELL` 을 두께 점 다섯마다 T(-1 ~ 1) · SIGXX · SIGYY … 차례로 쓴다(Vol_I 28-95 · 2026-12-23 고침 — 전엔 T 칸을 빼고 적어 한 칸씩 밀린 한 방향 응력으로 읽혔다). 회귀 `test_added_card_fields.py` · `test_battery_given_values.py` |
| 쓰이지 않는 값 | 권취(`model_type: wound`)에 준 `pouch_expand_ratio` · `merge_cc: true` 와 어느 꼴에나 준 `pouch_gap` 은 덱에 쓰이지 않는다 — 값마다 `[WARN]` 한 줄로 말하고, 섞은 집전체의 재질 카드도 적지 않는다(2026-12-26 — 전엔 말없이 버렸고 쓰이지 않는 카드를 적었다 · 종료 코드는 0 그대로). `batch.model_types` 를 적었으면 그 목록이 모두 `wound` 일 때 말한다. 회귀 `test_battery_given_values.py`. 단위셀이 하나인 적층에 준 `merge_cc: true` 도 합칠 집전체가 없다고 말한다(2026-12-28). 구조 재질 카드는 파트가 쓰는 것만 적는다(2026-12-28 — 전엔 단위셀이 하나인 적층의 섞은 집전체 MID 9, 전해질을 솔리드로 채우지 않는 덱의 MID 15, `airbag_fill: true` 덱의 MID 8 이 아무도 가리키지 않는데 적혔다. 카드가 빠질 뿐 해석은 같다 · 회귀 `test_battery_deck_refs.py`). 섹션 · 모래시계 · 열 재질 카드도 같다(2026-12-28 — 전엔 `merge_cc` 가 아닌 적층의 SECID 12, `solid_electrode` 적층의 SECID 10, 두께 셸 · 솔리드로 지은 파트가 쓰지 않는 HGID 1, 파트의 TMID 가 0 인 권취 `phase: 2` · `no_thermal: true` 덱의 열 재질 여섯이 적혔다) |
| 다른 꼴의 키 | 적층 덱은 `core_fill` · `core_void` · `layer_gap_frac` · `wound:` 아래 키를, 권취 덱은 `pouch.buf_x` · `buf_y` · `dome_cap` · `n_fillet_segs` 를 쓰지 않는다 — `[WARN]` 한 줄로 말한다(2026-12-26 — 전엔 말이 없었다 · 회귀 `test_unused_settings.py` B) |
| 끝나지 않는 압입 | 온도 스웰이 없는 덱에서 `ramp_time` 이 `termination_time` 보다 길면 해석이 끝날 때까지 `displacement` 의 몇 % 를 누르는지 `[WARN]` 으로 말한다(2026-12-26) |
| `swelling.enabled` | 스웰링 카드를 쓸지 — 생략하면 `phase: 2` · `mode: swell` 덱에서 켠다(예전과 같다). **적으면 그 값이 이긴다**(2026-12-03 · 사용자 결정 「모두 읽게 고친다」): `false` 면 `mode: swell` · `phase: 2` 덱에 열팽창 카드(`*MAT_ADD_THERMAL_EXPANSION` · `*LOAD_THERMAL_*`)를 쓰지 않고, `phase: 2` 의 압입은 0 초부터 건다. `true` 는 스웰링 덱(`phase: 2` · `mode: swell` — batch 면 그 조합)에서만 쓰이고, 그런 덱이 하나도 없는 설정이면 경고 한 줄. 전엔 이 키를 읽지 않아(D12 경고 「모르는 키 enabled」 만) `false` 를 적어도 늘 켰다 |
| `swelling.soc` / `.nmc_cte` / `.graphite_cte` | SOC · 양극 / 음극 팽창률. 온도로 부풀리는 덱(`mode: swell` · `use_dynain` 이 아닌 `phase: 2`)의 양극 · 음극 파트마다 `*MAT_ADD_THERMAL_EXPANSION` 의 계수를 팽창률 × SOC 로 적는다(적층 · 권취가 같다). 2026-12-24 전의 `phase: 2` 는 요소마다 `*INITIAL_STRAIN_*` 을 썼다 |
| `dr_endtim` | `swell` · `bare` 데크의 끝 시간(`*CONTROL_TERMINATION` 의 `ENDTIM` · 기본 100.0). `bare` 의 외압과 `swell` 의 온도는 이 시간의 절반까지 오르고 그 뒤로 그대로다. 온도를 올리는 `swell` 과 `bare` 에서는 0 보다 커야 한다(종료 코드 1 · `bare` 는 2026-12-26 부터) |
| `termination_time` / `ramp_time` / `displacement` / `hold` | `dent` · `side` 데크의 끝 시간(기본 0.005) · 압입에 걸리는 시간(기본 0.005) · 압입량(기본 −1.1 mm) · 다 누른 뒤 붙들지(기본 `true` — 해석을 늘려도 붙든다 · `false` 면 압입자가 처음 자리로 돌아간다). 압입자를 짓는 데크의 `ramp_time` 은 0 보다 커야 한다(종료 코드 1). `use_dynain` 이 아닌 `phase: 2` 는 `termination_time` 의 뒤 절반에 누른다(위 글) |
| `dr_tolerance` / `dr_factor` / `dr_nrcyck` | `*CONTROL_DYNAMIC_RELAXATION` 의 `DRTOL` · `DRFCTR` · `NRCYCK` 칸에 적는다. 카드의 `IDRFLG` 가 0 이라 해석에는 쓰이지 않는다 |
| `tabs.width` / `.height` / `.pos_x_center` / `.neg_x_center` | 탭 폭 · 높이 · X 중심 [mm] — 기본 중심 17.5 · 52.5 는 폭 70 셀 기준. (stacked) 탭이 셀(0~`cell_width`)과 겹치지 않으면 종료 코드 1(`no_pcm` 이면 탭을 짓지 않는다 · 2026-11-08 전엔 덱에 없는 절점을 가리키고 종료 코드 0). 셀 끝을 넘으면 셀 안 격자 열로 좁혀 짓고 `[WARN]` 이 지은 범위를 댄다(2026-11-22 — 전엔 말없이 좁혔다) |

> **덱이 가리키는 정의(2026-11-22)**: 지은 덱의 PART · 경계 카드는 그 덱에 있는 재질 · 섹션 · 세트만 가리킵니다(`info --strict` 로 잽니다 — 적층
> · 권취(평평한 판 · 나선 판 `wound.flat: false`) × 선택 열두 가지 × `mode` 넷, 144 덱이 종료 코드 0). 전엔 적층 기본 설정의 전해질 PART 가
> 공기주머니에서만 쓰는 재질(MID 8)을, 적층 `side` 의 SPC 가 짓지 않은 바닥판 세트 3 을, `no_impactor: true` 의 SPC · 처방 운동이 없는 세트 2 ·
> 3 을, 권취 `core_fill: true` 와 나선 판(전해질 채움 — 2026-11-22 3차 6판에 고쳤다 · 나선 판 48 덱 가운데 36)의 전해질 PART 가
> `solid_electrode` 일 때만 적는 섹션 33 을 가리켜 LS-DYNA 가 키워드 단계에서 멈췄습니다(battery 는 종료 코드 0). 적층 `side` 는 이제 권취처럼
> 바닥판도 짓고, `no_impactor: true` 면 압입자 · 바닥판 세트를 묶지 않습니다 — 셀을 묶는 경계는 쓰는 쪽 몫입니다. 2026-11-23(3차 7판)부터 권취
> 바닥판 · PCM 솔리드는 바로 선 차례로 씁니다(전엔 16 + 9 개가 모두 뒤집혀 권취 dent · side 덱마다 `info` 가 「Negative Jacobian elements: 25」
> 를 냈습니다 — 절점 좌표 · 번호는 그대로), tied 접촉의 Card 3 은 실수꼴로 씁니다(`info` 가 밀려 올라온 Card A 로 의심하던 줄), 탭을 짓지 않는
> 적층 덱(`no_pcm` · 단독 `swell` · `bare`)은 탭 PART 카드도 셀 파트 세트 칸도 쓰지 않습니다. 2026-12-03 부터 압입자를 짓지 않는 적층 덱
> (`no_impactor` · `no_fixture` · 단독 `swell` · `bare`)은 Impactor · Ground_Plate PART 카드(PID 100 · 101)도 압입자 접촉
> `Indenter_to_Cell` 도 쓰지 않습니다 — 전엔 `no_impactor: true` 의 `dent` · `side` 덱이 요소 없는 두 PART 를 쓰고 그 접촉이 PID 100 을
> 가리켰습니다(종료 코드 0 · `info --strict` 도 PART 카드가 있어 통과). 강체(압입자 · 바닥판 · PCM)를 하나도 짓지 않는 덱은 강체 섹션
> (SECID 11) · 재질(MID 7 `*MAT_RIGID`)도 쓰지 않습니다(적층 · 권취 — 전엔 늘 썼습니다 · 회귀 `test_battery_no_impactor_cards.py`).
> 같은 날 아무도 가리키지 않는 카드 둘을 뺐습니다 — 옛 강체 셸 섹션 `*SECTION_SHELL` SECID 50(어느 PART 도 쓰지 않았습니다 · 모든 덱)과,
> 압입자를 짓지 않는 `dent` · `side` 덱(`no_impactor` · `no_fixture`)의 압입자 변위 곡선 `Indenter_Displacement`(LCID 9901 — 그 덱엔
> 처방 운동이 없습니다). 곡선 9901 은 압입자 처방 운동(`dent` · `side`) · 겉 압력(`bare` 의 `External_Pressure_Ramp`)이 가리킬 때만
> 씁니다.
>
> **`batch.phase_modes` 판의 고정구(2026-11-22 · 사용자 결정)**: 단독 `mode: swell` · `bare` 는 고정구 넷(압입자 · 바닥판 · PCM · 탭)을
> 다 뺍니다(그대로). `batch.phase_modes` 가 mode 를 정한 판은 그 판의 mode 와 설정에 **적은** `no_fixture` · `no_pcm` · `no_impactor` 로
> 고정구를 다시 셉니다 — `swell` · `bare` 판은 압입자 · 바닥판만 빼고 탭 · PCM 은 둡니다. 그래서 `phase_modes: [swell, dent]` 의 phase 1
> 셀 · 탭 · PCM 절점 · 요소 번호가 phase 2 에 같은 번호 · 같은 자리로 있습니다(dynain 사슬). `dent` · `side` 판은 맨 위 `mode` 가
> `swell` 이어도 고정구를 짓습니다. 전엔 판마다 맨 위 `mode` 로 정한 고정구를 물려받아 권취 `swell` 판이 경계 없는 옆 압입자 · 바닥판을
> 싣고, 맨 위 `mode: swell` 이면 `dent` 판이 압입자 · 처방 운동 없이 나왔습니다(종료 코드 0). 권취 덱은 이제 탭 · PCM 을 압입자 ·
> 바닥판보다 먼저 짓습니다(적층과 같은 차례) — 고정구가 있는 권취 덱(`dent` · `side`)은 그 넷의 절점 · 요소 번호가 바뀝니다(형상과
> 카드는 같습니다).
>
> **경로 규칙**(2026-09-18 실행 확인): `output` 의 상대 경로는 [§3.1(a)](#31-yaml-공통-규칙-모든-op) 대로
> **그 YAML 파일이 있는 폴더** 기준입니다 — `KooRemapper battery cfg/b.yaml` 의 `output: bat_out` 은
> `cfg/bat_out_tier0_phase1.k` 로 나갑니다(예전에는 작업 폴더에 떨어졌습니다). `output` 이 가리키는 폴더는 미리 있어야 합니다.
> 쓸 덱(batch 면 전부)은 쓰기 전에 설정 YAML 과 견줍니다 — 같은 파일(링크 · 철자가 달라도)이면 아무 덱도 쓰지 않고 종료 코드 1
> 입니다([§3.1(j)](#31-yaml-공통-규칙-모든-op) · 2026-11-08 전엔 링크로 설정을 덮고 종료 코드 0).
>
> **`assemble` 안의 `- type: battery`(2026-11-07)**: 같은 규칙입니다 — battery 설정의 `output` 은 **그 설정 파일의 폴더**, 항목에 준
> `output` 은 **assemble YAML 의 폴더** 기준이고, 주 덱이 battery 덱을 끌어오는 `*INCLUDE` 는 **주 덱 폴더 기준 이름**으로 적힙니다
> (`config: sub/bat.yaml` → `sub/bt_tier0_phase1.k`, `output: out/model` 이면 `../bt_tier0_phase1.k` — 절대 경로로 적은 battery
> `output` 만 적은 그대로). 예전에는 둘 다 작업 폴더 기준이라 `KooRemapper assemble cfg/a.yaml` 이 battery 덱을 작업 폴더에 쓰고
> cfg/ 의 주 덱에는 솔버가 찾지 못하는 이름을 적었습니다. 그 이름은 솔버처럼 주 덱이 **실제로 놓인** 폴더에서 셉니다 — 주 덱 폴더가
> 심볼릭 링크(또는 그 아래)라 글자 이름의 `../` 가 다른 곳에 닿으면 두 쪽을 실제 경로로 펴서 다시 셉니다(`output: link/out` · link →
> deep/x/real 이면 `../../../cfg/bt_….k`). 글자 이름이 실제로 그 덱에 닿으면(링크 아래로 내려가는 이름 등) 그대로 둡니다. 2026-11-08
> 전엔 글자로만 세어 `../cfg/bt_….k` 가 deep/x/cfg 의 없는 파일을 가리켰습니다.
>
> **`assemble` 안의 battery 번호(2026-11-08)**: battery 덱의 번호가 기존 모델과 **실제로 겹치는 족만** 옮겨 얹습니다 — 절점 · 요소
> (모든 요소 족 · 스칼라 절점까지 센 공용 바닥) · 파트 · 섹션 · 재질 · 열 재질(TMID) · 모래시계(HGID) · 세트(종류를 한 통으로) ·
> 접촉(CID) · 곡선(곡선 · 표 · 함수가 나누는 번호). 족마다 battery 번호 하나라도 기존 번호와 같으면 그 족을 기존 최대값 위로 옮기고,
> 그게 칸 상한(절점 · 요소 · 파트는 요소 줄의 8칸 99999999)을 넘으면 battery 번호 범위가 통째로 들어가는 가장 낮은 빈자리로
> 옮깁니다. 같은 번호가 없는 족은 그대로 둡니다(번호가 큰 기존 모델 — 절점 90000001~ — 이면 battery 덱이 단독 덱과 같습니다).
> 2026-11-08 전엔 족마다 기존 최대값만큼 **늘** 옮겨, 겹치지 않아도 8칸 상한을 넘으면 종료 코드 1 이었습니다. 기존 번호는 이 실행의
> 모델 전부입니다 — 주 덱(앞 처리가 넣은 블록까지) · 인클루드 · 덧붙인 battery 덱 · 덱 쓰기 때 넣을 블록 · 리더가 읽은 것 · 앞 처리가
> 더한 절점 · 요소 · 로드 뒤 번호 커서로 낸 번호(넘치게 셉니다 — 절점 줄은 칸 폭 읽기와 첫 토큰 읽기를 다 셉니다). 「번호 + 제목」
> 카드 — 접촉의 ID 카드(`CID I10 + HEADING A70` — LS-PrePost · `contact create` 가 `         3Metal-Metal thermal` 로 쓴다)와
> `*DEFINE_FUNCTION`(FID + HEADING) — 의 번호는 칸대로(1~10열) 읽습니다(2026-11-08 · 최종 검토 R1 — 너그러운 칸 읽기가 그 줄을 토큰
> 「3Metal-Metal」 로 읽어 CID 3 을 놓쳤고, battery 접촉 CID 3 이 둘인 채 종료 코드 0 이었습니다). 같은 실행의 앞
> 처리가 제 훑기로 낸 번호도 들어갑니다(2026-11-08 전엔 boundary · rbe 가 낸 `*SET_NODE` 를 몰라 SID 1 이 둘이었습니다). 정의와 그것을 가리키는 칸(요소의 절점 ·
> 파트, 파트의 섹션 · 재질, 세트 멤버, 접촉의 SSID · MSID, 경계 · 하중 · 에어백 · 열팽창 · 초기 응력, 재질의 곡선)을 같이 옮기고
> 나머지 글자는 그대로 둡니다. `node_id_offset` · `elem_id_offset` 을 주면 그 값을 더합니다 — 옮긴 번호 하나라도 기존 번호와 같거나
> 8칸 상한을 넘으면 **아무 파일도 쓰지 않고 종료 코드 1** 입니다(2026-11-08 전엔 기존 최대값 아래로 걸치기만 해도 거절했습니다). 겹치는데
> 놓을 자리(최대값 위 · 빈자리)가 없어도 종료 코드 1 입니다. `use_include: false` 면 battery 덱 파일을 쓰지 않고 그
> 카드를 주 덱의 첫 `*END` 앞에 펼칩니다. battery 덱은 인클루드든 펼침이든 **주 덱의 칸 폭**으로 씁니다(2026-11-22 · 사용자 결정 —
> 주 덱이 `I10=Y` 면 절점 · 요소 줄을 10 칸, `LONG=Y` 면 모든 칸을 20 칸으로, 인클루드는 머리에 `*KEYWORD I10=Y` · `LONG=Y` 를 밝힙니다.
> 예전엔 표준 폭 덱을 맨 `*KEYWORD` 로 붙였고 펼침은 거절했습니다 — LS-DYNA 로 돌려 본 것은 없습니다). battery 덱이 `*INCLUDE_DYNAIN` 을 끌어오면
> (phase 2 · `use_dynain`) 절점 · 요소 번호를 옮겨야 할 때 거절합니다 — 그 dynain 은 다른 실행의 번호입니다(겹치지 않아 옮기지 않으면
> 받습니다). battery 쓰개가 내지 않는 카드나 뜻을 모르는
> 0 아닌 번호 칸이 있으면 옮기지 않고 거절합니다. 뒤 처리(contact · load …)가 새로 내는 번호도 battery 덱의 번호 위로 냅니다. 예전에는
> battery 덱을 번호 그대로 끌어와 기존 모델과 겹쳤고(상자 198 절점이 모두 겹쳐 종료 코드 0), 두 오프셋과 `use_include` 는 읽기만
> 했습니다. 번호 겹침만 다룹니다 — 함께 실리는 카드는 아래 문단. 단독 `battery` 는 한 덱이 홀로 서므로 해당이 없습니다(설정 40가지로
> 지은 덱에 족 안에서 겹친 번호 0).
>
> **`assemble` 이 battery 덱과 함께 싣는 것(2026-11-08 · 사용자 결정 「지금은 그대로 · 문서에 적는다」)**: battery 덱은 홀로 도는
> 해석 덱이라 assemble 은 그 카드를 **전부** 주 덱의 카드 옆에 싣습니다(번호만 옮깁니다).
> - 해석 제어 — `*CONTROL_TERMINATION` · `_TIMESTEP` · `_ENERGY` · `_HOURGLASS` · `_BULK_VISCOSITY` · `_SHELL` · `_SOLID` · `_CONTACT` ·
>   `_SOLUTION`(구조 해석), `swell` · `bare` 면 `_DYNAMIC_RELAXATION`(`IDRFLG` 0 — 켜지 않은 이완). 열 해석은 켜지 않는다(2026-12-24)
> - 출력 — `*DATABASE_BINARY_D3PLOT` · `_EXTENT_BINARY` · `_GLSTAT` · `_MATSUM` · `_RCFORC`
> - 고정구 — 압입자 · 바닥판 · PCM · 탭(`mode` · `no_fixture` · `no_pcm` · `no_impactor` 에 따라 — 단독 `swell` · `bare` 는
>   `no_fixture`, `batch.phase_modes` 의 `swell` · `bare` 판은 압입자 · 바닥판만 뺀다)
> - 경계조건 · 하중 — `*BOUNDARY_SPC_NODE` · `_SPC_SET` · `*BOUNDARY_PRESCRIBED_MOTION_SET` · `*LOAD_SEGMENT_SET` ·
>   `*LOAD_THERMAL_VARIABLE` · `*AIRBAG_LINEAR_FLUID`, 초기 응력(`*INITIAL_STRESS_SHELL`), 접촉 · 곡선
>
> 주 덱에도 `*CONTROL_*` · `*DATABASE_*` 가 있으면 **같은 키워드가 두 번** 실릴 수 있습니다 — KooRemapper 는 그 겹침을 고르거나 지우지
> 않고 알리지도 않습니다. battery 의 경계조건 · 하중 · 고정구도 주 덱의 해석 조건과 함께 걸립니다. 어느 것을 남길지(battery 의 제어 ·
> 출력 · 고정구를 뺄지)는 뒤에 정할 설계 일입니다. 지금 덜 수 있는 것은 고정구뿐입니다(`no_fixture: true` — PCM · 탭 · 압입자 · 바닥판).
>
> **배치의 덱 이름(2026-11-07)**: 덱 이름은 `<output><tier>_phase{1|2}.k` 입니다 — tier 는 다섯 칸(`_tier-1` · `_tier0` ·
> `_tier0_5` · `_tier1` · `_tier2`)으로 묶이고, phase 2 가 아니면 모두 `_phase1` 입니다. `batch.model_types` 에 종류가 **둘 이상**이면
> 종류를 이름에 넣습니다 — `<output>_<model_type><tier>_phase{1|2}.k`(`bt_stacked_tier0_phase1.k` · `bt_wound_tier0_phase1.k`), 자동으로
> 잇는 phase 2 의 `dynain_file` 도 같은 규칙(`bt_stacked_tier0_phase1.dynain`)입니다. 종류가 하나면 예전 이름 그대로입니다. 그래도
> 두 조합이 같은 이름이면(`tiers: [0, 0.2]` · `phases: [1, 3]`) **아무 덱도 쓰지 않고 종료 코드 1** 이고 겹친 이름과 조합을 다
> 적습니다. 예전에는 종류도 이름에 없어 뒤 조합이 앞 덱을 조용히 덮고 종료 코드 0 이었습니다(사용자 결정 「종류가 둘 이상이면
> 이름에 넣는다」).
>
> **배치의 종료 코드(2026-11-07)**: 조합 하나라도 덱을 만들지 못하면(쓸 수 없는 경로 · 모르는 `model_type`) 나머지 조합은 끝까지
> 만들고 **종료 코드 1** 이며, 끝에 못 만든 조합과 그 덱 이름(`model_type stacked · tier 1 · phase 1 → bt_tier1_phase1.k`)을 모아
> 적습니다. 예전에는 실패한 조합을 버리고 종료 코드 0 이었습니다.
>
> **`dynain_file` 만은 경로로 풀지 않습니다.** `*INCLUDE_DYNAIN` 다음 줄에 **적힌 문자열 그대로** 찍히고
> 솔버가 산출 덱 기준으로 읽습니다. KooRemapper 는 그 자리에 파일이 이미 있을 때만 열어 부푼 셀이 압입자와 겹치는지 봅니다(2026-12-26).
> `use_dynain: true` + `dynain_file: ../state/my.dynain` 을 주면 덱에도 `../state/my.dynain` 이 그대로 들어갑니다.
> **산출 덱 옆에서 솔버가 찾을 이름**으로 적으세요. (배치 체이닝에서 자동 계산되는 값도 같은 규칙 — 폴더 없는 덱 옆 이름입니다.
> 2026-11-07 까지는 YAML 이 다른 폴더에 있으면 그 폴더가 붙어 `battery cfg/b.yaml` 의 phase 2 덱에 `cfg/bt_tier0_phase1.dynain`
> (절대 경로로 주면 그 절대 경로)이 적혀 솔버가 찾지 못했습니다.) 자동 계산은 `batch.phases` 에 1 과 2 가 다 있을 때만입니다 —
> 홑 실행에서 `dynain_file` 을 비우면 `use_dynain: true` 여도 `*INCLUDE_DYNAIN` 을 쓰지 않고, 그 덱 이름을 적은 **[WARN]** 으로
> 알립니다(assemble 의 battery · 자동 이름이 없는 batch 조합도 같다 — 2026-11-08 전엔 말이 없었습니다). 이름을 지어내지는 않습니다.
>
> **접촉의 선택 카드(2026-11-08 · 물성이 바뀐다)**: 자동 접촉(셀 자기 접촉 `SOFT=2` · 적층 압입자 접촉 `SOFT=1`)은 매뉴얼 차례
> (Vol_I `*CONTACT` — ID · Card 1~3 · 선택 Card A · B · C)대로 Card A(SOFT SOFSCL … — 그대로) 다음에 **Card B 를 기본값**(PENMAX 0.0 ·
> 나머지 0)으로, **Card C 의 IGNORE = 1**(처음 겹침을 따라간다 · IGAP 1 · 나머지 0)을 씁니다. 2026-11-08 전엔 MPP Card 1 꼴의 줄
> (`IGNORE BCKT LCBCKT NS2TRK INITITR …` = `1 0 0 0 0 0 0`)을 Card A 바로 뒤 — Card B 자리 — 에 써서 LS-DYNA 가 그 줄을 **PENMAX = 1** 로
> 읽고 IGNORE 는 어디에도 없었습니다(LS-PrePost 4.12 로 다시 써 보면 `penmax 1.0` 으로 나옵니다). PENMAX 는 자동 접촉의 최대 관통
> 깊이 계수라(기본 0.4 — 셸 · 솔리드, SMP) 접촉이 놓아 주는 깊이가 바뀌었습니다. 셀 자기 접촉(`SOFT=2`)은 IGNORE 와 상관없이 처음
> 겹침을 무시하므로(Vol_I Card C Remark 3) IGNORE 가 새로 먹는 곳은 적층 압입자 접촉입니다. 권취 압입자 접촉은 Card A 만 씁니다(그대로).
> assemble 이 번호를 옮길 때도 그 줄의 21~30열을 LCBCKT(곡선)로 보아 옮기던 것을 그만둡니다(Card B 의 그 칸은 SHLTHK) — Card C 의
> DPRFAC 가 번호(|값| ≥ 1)이거나 CID_RCF 가 0 이 아니면 옮기지 않고 거절합니다. 회귀 `tools/regress/test_battery_contact_optional_cards.py`.
> Card A 의 SBOPT(정수 칸 — Vol_I Card A 형 I)는 `3` 으로 씁니다(2026-11-22 — 전엔 `3.000` 이었다. LS-PrePost 는 3 으로 읽는다 ·
> LS-DYNA 로는 못 쟀다). 설정의 `contact.depth` 는 모든 자동 접촉 Card A 의 DEPTH 칸에 씁니다(2026-11-22 · 사용자 결정 — 기본 5 라
> 안 준 덱은 같습니다. 전엔 읽기만 하고 늘 5 였습니다). DEPTH 는 정수 칸이라 정수 0 이상만 받습니다 — 음수(Vol_I 에서 하중 곡선 번호)나
> 정수가 아닌 값은 덱을 쓰지 않고 종료 코드 1 입니다(전엔 0 으로 읽혔습니다). `contact.soft` 는 읽기만 합니다 — SOFT 는 접촉마다(면 대 면
> 1 · 셀 자기 접촉 2) 정하고, 설정에 적으면 `[WARN]` 이 그렇다고 알립니다(카탈로그의 「SOFT 늘 1」 은 틀린 말이었다).

**근거**: pyKooCAE `mesh_generate.md`, `examples/battery/swell/{stacked,wound}/*.yaml`, 2026-09-18 실행 확인. 미등장 필드·기본값은 확인 필요.

> **batch 목록 꼴(2026-12-19 · 검토 결정 Q6)**: `tiers` · `phases` · `model_types` · `phase_modes` 는 흐름 꼴 `[a, b]` 과 블록 꼴(값 없는 키
> 아래 `- a` 줄)을 똑같이 읽습니다(같은 덱 · 같은 바이트). 빈 칸(`[0, , 1]` · 값 없는 대시 줄)과 값도 항목도 없는 키는 종료 코드 1 입니다 — 수
> 칸은 `<키> 를 수로 읽지 못했다`, 글 칸은 `[battery] batch.<키> 에 빈 칸이 있다 — 칸마다 값을 적으십시오`. 끝 쉼표(`[0, 1, ]`)는 칸이
> 아닙니다. 예전엔 tiers · phases 블록 꼴이 「수로 읽지 못했다 — ''」 로 종료 코드 1, model_types · phase_modes 블록 꼴은 말없이 버려 배치 없이
> 한 판을 냈고(종료 코드 0), 빈 칸은 건너뛰었습니다. 회귀 `test_list_cells_review.py` L-1 · L-2.

---

### 43.2 cclip — C형 스프링 클립 치환

**용도**: 스마트폰 스프링 접점 등 hex box 파트를 측정 힘-변위(F-δ) 데이터에 캘리브레이션한 C형 쉘 스트립 클립으로 치환하고, 눌린(pressed) 상태로 `*INITIAL_STRESS_SHELL` 을 넣어 출력한다.

**호출형태**: yaml-config op.

```bash
KooRemapper cclip <config.yaml>
```

> ★**대상 솔리드 지우기**(2026-12-04 · 사용자 결정 「COMPOSITE 를 아는 걸음 전부」) — 카드 경계를 정본 걸음(`forEachElementCard` · §3.1 (s))이
> 정합니다. 이 전 판은 줄마다 공백 토큰 수로 갈라 `_ORTHO` 의 방향 줄 둘 · 20 절점 카드의 둘째 절점 줄을 그 블록에 남겼습니다(지운 수는 맞아
> 대조를 지났다 · 종료 코드 0). 대상에 셸 · 두께 셸(COMPOSITE 포함)이 있으면 「pid N 은 솔리드 파트가 아니다」 · 종료 코드 1 입니다(이 전 판은
> COMPOSITE 셸 대상이 글 없이 종료 코드 1, 두께 셸 대상은 「unsupported *ELEMENT_SOLID layout」). 회귀 `test_composite_walkers.py` C-4.

**주요 config 키** (help + `examples/cclip/*.yaml`):
**표 43-2. cclip 주요 config 키 — 대상 파트, F-δ 캘리브레이션, 눌림량 설정.**


| 키 | 값/설명 |
|---|---|
| `model` / `output` | 입력 .k / 출력 접두(`.k` + `_cclip_report.json` 생성) |
| `mode` | `analytic` 또는 `deck`(LS-DYNA press deck) |
| `attach` | `none` 또는 `cnrb`(foot tied to board). 그 밖의 값은 종료 코드 1 |
| `stress_output` | `embed` 또는 `include`(.dynain + `*INCLUDE`) |
| `free_output` | true 시 `<output>_free.k`(눌리지 않은 원안)도 출력 |
| `element` | `shell` 또는 `solid`(through-thickness HEX8) |
| `axis` | `auto` 또는 `[+\|-]x\|y\|z`(press-from side) |
| `open` | C 벌징 방향(길이축 기준) — `"+"`(기본) 또는 `"-"`. 그 밖의 값은 종료 코드 1 |
| `calibration.point` | `{deflection, force}` 단일 작동점(analytic) |
| `calibration.curve` | `[[d,F], ...]` F-δ 곡선(deck) |
| `calibration.operating_deflection` | 곡선 모드 필수(설치 눌림량) |
| `calibration.tolerance` | 캘리브레이션 허용오차 |
| `calibration.calibrate` | `thickness`(기본) 또는 `modulus`. 그 밖의 값은 종료 코드 1 |
| `clips[].pid` | 대상 파트 ID(또는 `match_part: "CCLIP_*"`, `auto: true`) |
| `clips[].overtravel` | free height = installed + overtravel |

**근거**: help(`Usage:`), pyKooCAE `mesh_generate.md`, `examples/cclip/cclip.yaml`(analytic)·`cclip_deck.yaml`(deck). 원본 PID 를 유지해 기존 SET/CONTACT 참조가 살아남으며, 출력 검증은 `tools/cclip_check.py` 로 한다(솔버 불필요).

**모르는 낱말은 멈춥니다(2026-12-23 · 사용자 결정).** `attach` · `open` · `calibration.calibrate` 의 모르는 값과, 묶음 칸 `profile` · `material` · `calibration` 에 적은
낱말(`profile: wide`)은 종료 코드 1 이고 산출을 쓰지 않습니다. `clips[]` 안의 같은 칸도 같습니다. 글은 자리 · 받는 값 · 적은 값을 말합니다 —
`[ERROR] [cclip] clips[0].open must be +|- (got 'left')`. `mode` · `stress_output` · `element` · `axis` 는 전부터 이랬습니다. 예전엔 `attach: rigid` 가 발을 붙이지 않은
클립을, `open: left` 가 `+` 쪽으로 벌어진 클립을 냈고, 묶음 칸의 낱말은 말없이 버렸습니다(종료 코드 0). 회귀 `test_cclip_words.py`.

**발을 묶는 CNRB 의 번호(2026-12-26 고침).** `attach: cnrb` 가 내는 `*CONSTRAINED_NODAL_RIGID_BODY` 의 PID 는 덱과 인클루드의 모든 파트 번호, 한 키워드 아래 쌓인 CNRB 의 번호까지 모두보다 큽니다. 이 전 판은 옵션 카드 뒤 ·
제목이 빈 카드 · `*PART +` 의 파트를 세지 못해 이미 있는 번호를 다시 썼습니다(종료 코드 0). 회귀 `test_part_card_places.py` K.

**옛 재질 지우기(2026-11-08).** 클립 파트는 새 MID 를 받고, 옛 MID 를 다른 파트가 쓰지 않으면 그 MID 의 **구조 재질 정의만** 지운다 — 같은 번호
TMID 의 열 재질 · PID 꼴 덧붙임(`*MAT_ADD_THERMAL_EXPANSION` 등 — 파트는 남는다) · 한 키워드 아래 쌓인 다른 재질은 둔다(§23 의 matswap 과
같은 규칙 · 예전엔 첫 칸이 그 MID 인 `*MAT` 블록을 다 지웠다). 재질이 덱에서 사라지므로 그 MID 꼴 덧붙임(`*MAT_ADD_EROSION` 등 — 첫 칸이
MID)도 지운다 — 남기면 없는 재질을 가리킨다. 새 MID 는 공용 재질 훑기 위로 낸다(§3.1(h)). 회귀 `test_material_id_family.py` B.
같이 쓰는 파트인지는 matswap 과 같은 셈으로 본다(2026-12-26 — 옵션 꼴 · 빈 제목 · 층의 재질 · 인클루드까지. 이 전 판은 옵션 카드나 빈 제목이 있는 블록의
뒤 파트 · 인클루드의 파트를 놓쳐 그 파트가 쓰는 섹션 · 재질을 지웠다 · 종료 코드 0). 회귀 `test_part_uses.py`.

**`material:` 을 안 적으면** 대상 파트의 재질 카드에서 E · 밀도 · 항복 응력 · PR 을 읽습니다. 두께와 힘은 E 만 씁니다. PR 만 모르면(`&변수` 의 값이 하나로 정해지지 않는다 · 범위
밖이다) E 는 그대로 쓰고 새 재질 카드의 PR 을 0.3 으로 적으며 그렇다고 `[WARN]` 으로 말합니다. E 를 읽지 못했을 때만 BeCu 기본값(E 131000)입니다. 회귀 `test_material_curve_and_parameter.py` K-1.

> **주 덱에 없는 클립 절점(2026-12-19 · 검토 D8)**: 대상 파트 요소의 절점이 주 덱에 없으면 `` [cclip] pid p 의 요소가 가리키는 절점 N 개가
> 주 덱에 없다(첫째 절점 n — 인클루드 「f」 안) — 주 덱 절점 자리로 클립 꼴을 셈하므로 그 파트를 바꿀 수 없다. `flatten_includes: true` 를 주면
> 닫힘을 펼쳐 한 덱으로 고친다 `` 와 종료 코드 1 입니다(예전엔 「Parsed: 0 nodes」 뒤 글 없이 종료 코드 1). 그 절점이 주 덱과 인클루드에 겹치면
> §39 의 겹친 번호 글, 한 방향 크기가 0 인 납작한 파트는 `` [cclip] part p 의 상자 크기가 0 인 방향이 있다(…) — 클립 꼴을 셈할 수 없다 `` 입니다.

**새 절점과 경계 조건**(2026-12-19 · 사용자 결정 A4) — 클립의 절점은 새 형상이라 세트 · 절점 줄에 넣지 않고, 바꾼 파트의 절점이 목록 세트 · IV ·
SPC 줄에 있었으면 `[WARN] cclip: 새 형상의 새 절점 N 개는 … 넣지 않았다 — …` 한 줄을 냅니다. 회귀 `test_new_node_refs.py` K-13.

---

### 43.3 cnrb2solid — CNRB 볼트를 솔리드로 변환

**용도**: `*CONSTRAINED_NODAL_RIGID_BODY`(CNRB, 강체 볼트 구속)를 O-grid(butterfly) 토폴로지의 HEX8 솔리드 실린더로 변환하고, 원본 노드와 신규 솔리드 사이에 `*CONTACT_TIED_SURFACE_TO_SURFACE_OFFSET` 를 생성한다. 볼트 헤드(플랜지)도 자동 생성할 수 있다.

**호출형태**: yaml-config op (모든 키를 최상위 flat 에 둠).

```bash
KooRemapper cnrb2solid <config.yaml>
```

**주요 config 키** (`examples/cnrb2solid/{basic,with_head}.yaml`):
**표 43-3. cnrb2solid 주요 config 키 — CNRB 볼트를 솔리드 원통 + tied 접촉으로 바꾸는 파라미터.**


| 키 | 기본값 | 설명 |
|---|---|---|
| `model` / `output` | (필수) | 입출력 K파일 |
| `E` / `PR` / `RHO` | (필수) | 탄성계수[MPa] / 포아송비 / 밀도[t/mm³] |
| `radius_scale` | 0.999 | 링 노드 반경 = 볼트홀 R × scale |
| `num_circum_nodes` | 0(자동) | 원주 노드 수(4의 배수) |
| `inner_radius_ratio` | 0.3 | 코어 사각형 반변 / R 비율 |
| `axis_direction` | auto | 실린더 축 — `auto`(PCA 자동 감지) · `x` · `y` · `z`. 모르는 낱말은 종료 코드 1(2026-12-24 — 예전엔 말없이 auto) |
| `z_tolerance` / `r_tolerance` | 0.1 / 0.5 | Z-레벨 그룹핑 / 다중 반경 클러스터링 허용오차 [mm] |
| `head_offset_r` / `head_thickness` / `head_position` | 0.0 / 2.0 / auto | 헤드 반경 오프셋(0=미생성) / 두께 / 위치 |

**근거**: pyKooCAE `surface_remesh.md`, `docs/cnrb2solid_concept.md`, `examples/cnrb2solid/*.yaml`. 재료값(E/PR/RHO)은 변환 없이 그대로 쓰이므로 모델 단위계와 일치시켜야 한다.

★주 덱의 **첫** `*END` 앞만 읽는다(CNRB · 절점 · 절점 세트) — LS-DYNA 는 거기서 읽기를 멈춘다. 그 뒤의 CNRB 는 바꾸지 않고 그 자리에
둔다(2026-11-08 전엔 덱 전체를 읽어 첫 `*END` 뒤의 읽히지 않던 CNRB 를 산 솔리드 · 접촉으로 바꿔 첫 `*END` 앞에 넣고 그 PNODE 를
`*NODE` 에서 지웠다 · 회귀 `test_end_insert_once.py` cnrb2solid-dead · live_dead). 새 카드는 첫 `*END` 앞에 한 번 넣는다(§3.1(k)).

★키워드는 **1열의 `*`** 만입니다(리더 · LS-DYNA 와 같다) — 들여 쓴 `*` 줄(제목 `  *Bolt_NodeSet` 등)은 앞 블록의 데이터입니다. 2026-11-22
전엔 앞 공백을 지운 줄로 보아 그 제목에서 세트 블록을 닫고 멤버를 못 읽어 「NSID=1 not found or empty」 로 CNRB 를 건너뛴 채 종료 코드
0 이었습니다(회귀 `test_cnrb2solid_indented_star.py`).

> **주 덱에 없는 볼트 절점(2026-12-19 · 검토 결정 Q5 · Q4)**: 대상 CNRB 의 절점(절점 세트 · PNODE)이 주 덱에 없으면 `` [cnrb2solid] CNRB
> PID p 의 절점 N 개가 주 덱에 없다(첫째 절점 n) — 주 덱 *NODE 로 볼트 자리를 셈하므로 다룰 수 없다 … `` 와 종료 코드 1, 주 덱과 인클루드에
> 겹치면 `` cnrb2solid: 절점 N 이 주 덱과 인클루드 「f」 에 둘 다 정의돼 있다 … `` 와 종료 코드 1 입니다(assemble 도 같다). 예전엔 볼트를 틀린
> 자리에 짓거나 0 개를 바꾸고 종료 코드 0 이었습니다.

> **지우는 PNODE 를 가리키는 카드(2026-12-21 · 12-22 사용자 결정 「같이 막는다」)**: 바꾼 CNRB 의 PNODE 는 `*NODE` 에서 지웁니다. `info --strict` 가 절점을 읽는 카드(§11 의 표 — 세트 · 세그먼트 · SPC · 하중 점 · 초기 속도 · 규정 운동 · 질량 · 이력 · CNRB 의 PNODE · 좌표계 절점 · 온도 · 열 하중 · 선형 구속 · 점용접 · 보간 구속)가
> 그 절점을 가리키면 `cnrb2solid: 지운 절점을 가리키는 카드 N줄이 남는다 — …` 와 카드 · 줄 · 절점 목록을 내고 종료 코드 1 입니다(출력 없음 · 인클루드
> 안까지 · assemble 도 같다). 바꾸면서 지우는 CNRB 블록 자신은 세지 않습니다. 바꾼 CNRB 의 절점 세트가 PNODE 를 멤버로 품으면 그 세트에 없는 절점이
> 남으므로 역시 종료 코드 1 입니다. 이 전 판은 없는 절점을 가리킨 덱을 종료 코드 0 으로 냈습니다. 이름이 `_ID` · `_BIRTH_DEATH` … 로 갈린 변종 · 조인트(`*CONSTRAINED_JOINT_*`) · 보 · 이산 · 안전띠 요소가
> 물어도 같습니다(2026-12-22 — restack 과 같은 읽기). 셸 · 솔리드 요소가 그 PNODE 를 절점으로 쓰면 `` [cnrb2solid] 지울 PNODE 를 요소 N 개가 절점으로
> 쓴다 … `` 와 종료 코드 1 입니다(전엔 요소가 없는 절점을 문 덱을 종료 코드 0 으로 냈다). `info --strict` 가 읽지 않는 카드 가운데 칸 자리가 정해진 것도 제 절점 칸만 읽어 같은 종료
> 코드 1 입니다(2026-12-22) — 안전띠의 가속도계 · 리트랙터 · 슬립링 · 센서, `*LOAD_SEGMENT` · `*BOUNDARY_CONVECTION_SEGMENT` · `_FLUX_SEGMENT` ·
> `_RADIATION_SEGMENT`, `*DEFINE_VECTOR_NODES` · `_SD_ORIENTATION` · `_TRANSFORMATION`, `*CONSTRAINED_RIVET` · `_MULTIPLE_GLOBAL` · `_GENERALIZED_WELD_*` ·
> `_SHELL_TO_SOLID` · `_NODE_INTERPOLATION`, `*ELEMENT_INERTIA` · `_PLOTEL`, `*SENSOR_DEFINE_NODE`, CNRB · 파트의 INERTIA `NODEID` ….
> 그래도 절점 칸을 읽지 못한 줄(`&` 칸 · 그 줄에 지운 번호가 든 `*AIRBAG_…` · `*DATABASE_TRACER` …)은 막지 않고 `[WARN] <op>: 절점 칸을 읽지 못한 줄 N(카드 …)` 한 줄로 셉니다.
> `flatten_includes` 로 펼친 덱이면 줄 번호는 원래 파일의 것이고 인클루드면 파일 이름이 붙습니다. 회귀 `test_node_line_cards.py` F · H · I.

> **한 키워드 아래 CNRB 가 여럿인 블록(2026-12-22 고침)**: 맨 `*CONSTRAINED_NODAL_RIGID_BODY` 는 데이터 줄마다 정의 하나로, `_TITLE` · `_SPC` · `_INERTIA` ·
> `_THERMAL` 은 카드 한 벌마다 정의 하나로 읽어 모두 바꿉니다(여러 데이터를 한 키워드 아래에 둘 수 있다 — Vol_I 17865-17868 · 카드 차례 61036-61104).
> `target_pid` 로 고른 정의만 바꾸면 **그 정의의 줄만** 지우고 나머지는 키워드와 함께 남깁니다. 이 전 판은 첫 정의만 바꾸고 블록을 통째로 지워 둘째부터의
> CNRB 가 종료 코드 0 으로 사라졌습니다. `_OVERRIDE` 는 Card 7 이 있어도 없어도 되어 정의가 둘 이상이면 경계를 단정할 수 없으므로 종료 코드 1 입니다 —
> 정의마다 키워드를 따로 두십시오.

> **바꿀 CNRB 고르기(assemble · 2026-12-22 고침)**: `type: cnrb2solid` 항목의 `target_pid: N`(또는 `target_pids: [N, M]` · 범위 `N-M` · `all`)은 그 PID 의
> CNRB 만 볼트로 바꿉니다. 생략 · `0` · `all` 이면 모든 CNRB 입니다. 주 덱에 그 PID 의 CNRB 가 없으면 `[cnrb2solid] target_pid(s) 에 적은 PID 인 CNRB 가
> 주 덱에 없습니다: …` 와 종료 코드 1 입니다(출력 없음 · 인클루드 안에 있으면 `flatten_includes: true`). 이 전 판은 이 키를 말없이 버리고 모든 CNRB 를
> 바꿨습니다(종료 코드 0). 고르지 않은 CNRB 가 바꾸는 CNRB 의 PNODE 를 함께 쓰면 그 절점을 지울 수 없어 종료 코드 1 입니다(위). 단독 `cnrb2solid` 에는
> 이 키가 없습니다(적으면 종료 코드 1 — 2026-12-23. 그 전엔 모르는 키 경고 뒤 모든 CNRB 를 바꿨습니다). 회귀 `test_target_pid_values.py` ⑦.

**새 절점과 경계 조건**(2026-12-19 · 사용자 결정 A4) — 볼트 원통의 절점은 새 형상이라 세트 · 절점 줄에 넣지 않고, 구멍 절점(바꾼 CNRB 의 절점
세트)이 그 CNRB 밖의 목록 세트 · IV · SPC 줄에 있었으면 `[WARN] cnrb2solid: 새 형상의 새 절점 N 개는 … 넣지 않았다 — …` 한 줄을 냅니다(바꾼 CNRB
자신의 세트는 세지 않는다 · assemble 의 cnrb2solid 도 같다). 회귀 `test_new_node_refs.py` K-13.

---

### 43.4 hfdamp — 고주파 댐핑

**용도**: 소형 요소가 만드는 고주파(스퓨리어스) 진동을 억제한다. `*DAMPING_FREQUENCY_RANGE_DEFORM` 을 삽입한다(selective 모드에서는 대상 파트의 `*SET_PART_LIST` 도 생성).

**호출형태**: yaml-config op.

```bash
KooRemapper hfdamp <config.yaml>
```

> ★**selective 의 요소 읽기**(2026-12-04 · 사용자 결정 「COMPOSITE 를 아는 걸음 전부」) — 정본 걸음(`forEachElementCard` · §3.1 (s))으로
> 읽습니다. 이 전 판은 줄마다 공백 토큰 수로 갈라 두 줄 꼴 솔리드(Card 1 `EID PID` + 절점 줄 — `_ORTHO` · `_DOF` · 2차 · 맨 두 줄 카드)를 절점
> 줄 하나로 읽어(EID = N1 · PID = N2) 그 파트의 시간 간격을 재지 않았고, COMPOSITE 층 줄을 셸로 읽었습니다. **COMPOSITE 셸은 층 MID 로**
> 잽니다 — 층 값이 파트 MID 를 덮고(설명서 「these values overrule values specified elsewhere」) 가장 빠른 층의 파동 속도(가장 짧은 시간
> 간격)를 씁니다(2026-12-04 사용자 결정 「가장 빠른 층 — 그대로」 — 층마다 다른 재질이면 가장 짧은 시간 간격이 그 요소를 정한다). 두께 셸(`*ELEMENT_TSHELL` · `_COMPOSITE`)은 예전처럼 재지 않습니다. 회귀 `test_composite_walkers.py` C-3.

**주요 config 키** (`examples/hfdamp/*.yaml`, README):
**표 43-4. hfdamp 주요 config 키 — 고주파 감쇠 주파수 대역과 감쇠 계수.**


| 키 | 기본값 | 설명 |
|---|---|---|
| `model` / `output` | (필수) | 입출력 K파일 |
| `target_pid` / `target_pids` | (생략 = 덱 전체) | 이 파트들의 `*SET_PART_LIST` 에만 건다(§39 「파트 고르기」 · 2026-12-22) |
| `dt_target` | (필수) | 댐핑 타겟 dt. `FLOW = 1/(2×dt_target)` |
| `cdamp` | 0.99 | 임계 감쇠비(0 < cdamp ≤ 1), 대역 [FLOW, FHIGH]에 적용 |
| `fhigh_ratio` | 100.0 | `FHIGH = FLOW × ratio`(권장 10~300) |
| `mode` | global | `global`(PSID=0 전 파트) / `selective`(요소 dt ≤ dt_target 파트만, 재료 E·PR·RHO 필요) |
| `tssfac` | 0.9 | selective 전용. 요소 dt 추정 안전계수 |

selective 의 재료는 `*MAT_*` Card 1 의 MID · RO · E · PR 로 읽는다 — 열 재질(`*MAT_THERMAL_*` · 번호 이름 `*MAT_T01`~`*MAT_T18`)은
읽지 않는다(그 Card 1 은 TMID · TRO · TGRLC … 다 · 2026-11-08). 예전엔 번호 이름의 Card 1 로 같은 번호 구조 재질의 RO · E 를 덮어 —
`*MAT_T01 1`(TRO 0 · TGRLC 0)이 든 덱에서 dt 를 못 재고 「대상 파트가 없다」며 전체 감쇠로 바꿨다(회귀 `test_thermal_mat_ids.py` F).
재질은 공용 재질 훑기(§3.1(h) · `parser/MaterialIds.h`)로 **구조 재질의 Card 1** 만 읽는다 — `*MAT_ADD_*`(첫 칸이 같은 MID 인
`*MAT_ADD_EROSION` 등)는 재질이 아니고, `_TITLE` 재질은 제목 줄 다음이 Card 1 이고, 한 키워드 아래 쌓인 재질은 묶음마다 읽는다(2026-11-08 ·
적대적 검토 P1 — 예전엔 블록마다 첫 데이터 줄을 Card 1 로 읽어 재질 뒤의 `*MAT_ADD_EROSION` 이 RO · E 를 EXCL · MXPRES 로 덮었고 `_TITLE`
재질은 제목 줄을 읽어, 그 파트를 고르지 못하고 감쇠가 빠졌다 · 회귀 `test_material_id_family.py` H).
`*NODE` · `*PART` · `*MAT_*` 는 **그 키워드의 칸 폭**(`LONG=Y` · 끝의 `+` 20칸 · `-` · 콤마)으로 읽는다(2026-12-22). 이 전 판은 재질 Card 1 을 늘 10칸으로
잘라 LONG · 콤마 재질의 RO · E 를 못 읽고, `*NODE+` 와 LONG 덱의 `*PART-` 를 건너뛰어, 고른 파트가 없다며 전체 감쇠로 바꿨다(종료 코드 0).
`*SET_PART_LIST_TITLE` 의 빈 제목 줄도 제목으로 센다 — 예전엔 SID 줄을 제목으로 버려 그 번호를 다시 냈다(회귀 `test_keyword_width_ops.py` A).

**선택형은 인클루드 닫힘 안의 파트를 본다(2026-10-16).** 예전에는 분석이 주 덱만 봐서, 메시를 `*INCLUDE` 한 마스터 덱에서 「dt 조건을 만족하는 파트가 없다」며 **전체 감쇠(PSID=0)로 조용히 바꿨다**(rc 0 — 독립 op 과 `assemble` 의 `type: hfdamp` 둘 다 실측). 지금은 닫힘을 펼친 줄에서 파트·요소·재질을 읽고, 감쇠 키워드와 세트는 주 덱에 넣는다. 닫힘을 다 못 읽었는데(없는 파일 · `*INCLUDE_TRANSFORM` 등) 대상 파트를 못 찾으면 **전체로 바꾸지 않고 멈춘다**(종료 코드 1 · 산출 없음 — 값 검사 거절도 1 이다. 2026-10-17 전에는 255 였다) — 찾았으면 쓰되 못 본 인클루드가 있다고 말한다. 인클루드가 없는 덱은 예전과 바이트가 같다(회귀 `test_hfdamp_include_closure.py`).

**근거**: pyKooCAE `load_bc_contact.md`, `examples/hfdamp/{basic,selective,hfdamp_full}.yaml`. DEFORM 옵션은 요소 응력/힘을 감쇠하고 강체 운동은 감쇠하지 않으며 동적 강성을 약 CDAMP% 높인다. `--help` 는 인자를 config 경로로 해석해 에러를 내므로 근거는 예제·README.

> **selective 의 덱 칸 읽기(2026-12-19 · 12차 RD C4 · 2026-12-20 고침 RD-1 · 사용자 결정 RD-Q2)**: 파트 · 재질을 고르는 `*PART` 카드와 `*NODE`
> 줄을 정수 · 실수 전체로 읽습니다(빈칸 · 쉼표 꼴 다음 고정 칸 · 빈 칸은 0). 맨 `*PART` 와 옵션 꼴 `*PART_{INERTIA|REPOSITION}_{CONTACT}_{PRINT}`
> `_{ATTACHMENT_NODES}_{AVERAGED}_{FIELD}`(차례는 아무렇게나 · `_TITLE` 도)는 한 블록에서 「제목 + 카드 2 + 옵션 카드」 를 되풀이로 읽습니다 —
> 옵션 카드는 INERTIA 셋(Card 3 의 IRCS = 1 이면 넷) · REPOSITION · CONTACT · PRINT · ATTACHMENT_NODES · FIELD 가 하나씩(Vol_I *PART Card 3 ~ 11 ·
> 빈 제목 줄 · 빈 옵션 카드도 한 줄). 재질을 정하지 않는 꼴(`_MODES` · `_MOVE` · `_SENSOR` · `_ANNEAL` · `_DUPLICATE` · `_ADAPTIVE_FAILURE`)은
> 지나갑니다. 다음 셋이 있으면 그 파트의 시간 간격을 재지 못한 것입니다 — 고른 파트가 있으면 「… — 그 파트는 보지 않았다」 경고 뒤 그대로, 고른
> 파트가 없으면 전체 감쇠(PSID=0)로 바꾸지 않고 같은 까닭으로 종료 코드 1(못 읽은 인클루드와 같은 규칙).
> - 못 읽은 카드(매개변수 참조 `&id` 등) — `` [hfdamp] Selective mode: *PART 카드 N 장의 PID · SECID · MID 를 정수로 읽지 못했다(첫째 「…」 —
>   *PARAMETER 참조는 풀지 않는다) … ``(예전엔 `Unhandled error: stoi` · 인클루드 덱 일곱이 말뭉치 사례).
> - 못 읽은 `*NODE` 줄 — `` … *NODE 줄 N 개를 수로 읽지 못했다(첫째 「…」) … ``.
> - 층마다 MID 를 두는 꼴(`*PART_COMPOSITE …` · `*PART_STACKED_ELEMENTS`) — `` … 층마다 MID 를 두는 *PART 블록 N 개를 읽지 않았다(첫째 「…」 — 파트
>   하나의 재질로 시간 간격을 재지 않는다) … ``(RD-Q2 — 예전엔 고른 파트가 0 이면 말없이 「Falling back to global (PSID=0)」 종료 코드 0).
> 12-19 판(C4)은 옵션 꼴의 첫 카드만 읽고 `_FIELD` 를 몰라 `*PART_CONTACT` · `*PART_PRINT` · `*PART_INERTIA` 한 블록의 둘째 파트와 `_FIELD` 파트를
> 말없이 뺐습니다(대상이 다 빠지면 전체 감쇠로 종료 코드 0). 회귀 `test_include_nodes_review.py` R-11.

---

### 43.5 modelmeta — 파트별 메타 JSON 추출

**용도**: K파일을 읽어 파트별 기하 메트릭·재료·연결성(connectivity)을 구조화된 JSON 으로 추출한다. 모델을 변형하지 않는 읽기 전용 op 로, `*CONTACT` 카드가 없어도 기하학적으로 닿는 파트쌍을 탐지할 수 있다.

**호출형태**: yaml-config op.

```bash
KooRemapper modelmeta <config.yaml>
```

**주요 config 키** (`examples/modelmeta/modelmeta.yaml`):
**표 43-5. modelmeta 주요 config 키 — 분석 대상, 접촉 탐지, 재료 DB, 출력 접두사.**


| 키 | 예제값/기본 | 설명 |
|---|---|---|
| `model` | (필수) | 분석 대상 K파일(읽기 전용 · `*INCLUDE` 닫힘을 정본 규칙으로 끝까지 읽는다 — 이름 표는 JSON `model.include_closure`) |
| `detect` | true | `*CONTACT` 없이도 기하학적으로 닿는 파트쌍 탐지. 코너 차례를 모르는 2차 솔리드(ELFORM 25 ~ 28)는 빼고 `[WARN]` 으로 말한다(2026-12-26) |
| `gap_tol` | 0.2 | 탐지 갭 허용치(모델 길이 단위) |
| `output` | (생략 시 `<model>`) | 출력 JSON 의 **접두사** — 뒤에 `_modelmeta.json` 이 항상 붙는다 |
| `material_db` | (생략 시 실행파일 옆 번들 DB) | 재료 DB 경로 |
| `db_mid_fallback` | false | MID 일치 폴백(로컬 MID 충돌 위험 — opt-in) |

> **`output` 은 파일 이름이 아니라 접두사입니다**(2026-09-18 실행 확인). `output: meta3` → `meta3_modelmeta.json`,
> 키를 생략하면 `<model>_modelmeta.json`. **확장자까지 적으면 그대로 접두사가 되어** `output: meta5.json` → `meta5.json_modelmeta.json` 이 나옵니다.

> **`material_db` 경로 규칙 — `matdb` 의 `database` 와 다릅니다**(2026-09-18 실행 확인).
> 상대 경로는 [§3.1(a)](#31-yaml-공통-규칙-모든-op) 대로 **YAML 폴더 기준**이지만,
> **번들 DB 폴백([§24 표 24-1](#24-matdb--재료-db-교체) 의 4 번)이 없습니다.**
> `material_db: material_db.json` 이라고 이름만 적었는데 YAML 폴더에 그 파일이 없으면 번들로 넘어가지 않고
> `[INFO] [modelmeta] Material DB: <YAML폴더>/material_db.json (0 entries)` 로 **0건을 읽은 채 종료 코드 0** 으로 끝납니다
> — 재료 매칭이 조용히 전부 빠지므로 **경로를 틀리면 알아채기 어렵습니다**. 키를 생략하거나 절대 경로를 쓰세요.
> 키를 생략하면 실행 파일 옆 `materials/` → `<exe>/../materials/` → 작업 폴더 `materials/` 순으로 번들 DB 를 찾습니다
> (`matdb` 는 작업 폴더를 **먼저** 봅니다 — 탐색 순서도 다릅니다).

> **접촉 면이 세트를 가리킬 때(2026-10-23)**: SSID/MSID 가 세트면 **정본 해석기**로 파트 목록을 만듭니다.
> `*SET_PART_ADD`·`*SET_NODE_ADD`·`*SET_SEGMENT_ADD` 는 멤버 세트를 합치고(PART 는 음수가 「앞 칸부터 그 절대값까지의
> 범위」 — Vol_I `*SET_PART_ADD` PSID[N] LT.0 · 덱에 없는 멤버 세트는 빼고 적습니다 — "Ignore any nonexistant part set IDs"),
> `_INTERSECT` 는 교집합, `_COLLECT` 는 같은 SID 정의를 합칩니다(하나라도 COLLECT 가 아니면 LS-DYNA 가 오류로 끝내므로 못 푼 것으로 봅니다).
> 못 푸는 면(`_GENERAL`·`_ADVANCED`·순환·없는 세트·STYP 1/6/7)은 `connectivity.unresolved_sides` 로 세고, 면마다 까닭을
> `connectivity.unresolved_detail`(`contact`·`side`·`sid`·`styp`·`why`)에 적습니다 — **그 면의 파트쌍은 연결도에 없습니다.**
> 예전에는 `*SET_PART_ADD` 를 가리키는 접촉이 **0쌍 · 미해석 0** 으로 사라졌고, `*SET_SEGMENT_ADD` 는 멤버 세트 ID 를
> 절점 번호로 읽어 엉뚱한 파트쌍을 냈습니다(재현: 정답 (1,3) 대신 (2,3)).
> `*CONTACT_…_ID` 의 제목은 CID(1~10칸)와 갈라 내고, 엣지·자기접촉·미해석 면마다 `cid`(ID 를 안 준 접촉은 null —
> LS-DYNA 가 매기는 번호를 짐작하지 않습니다)를 싣습니다. 결과 쪽(rcforc · 리포트의 contact_profile)의 접촉 id 와 잇는 열쇠입니다.

> **셸 질량과 요소 두께(2026-12-22)**: 요소가 제 두께를 가진 셸(`*ELEMENT_SHELL_THICKNESS` · `_BETA` · `_MCID` 의 THIC1-4)이 든 파트의 `mass` 는
> 요소마다 넓이 × 코너 두께의 평균 × 밀도의 합이고 `mass_basis` 가 `area*t_elem*rho` 입니다(삼각형은 THIC1-3 · 0 과 빈 칸은 `*SECTION_SHELL`
> T1 — Vol_I `*ELEMENT_SHELL` 주석 6 · 한 파트에 섞인 맨 셸도 T1). `*ELEMENT_SHELL_COMPOSITE` 는 층마다 두께 × 그 층 MID 의 밀도입니다. 두께 칸을
> 못 읽거나 두께 · 밀도를 모르면 `null` 과 까닭(`mass_reason`)입니다. `thickness` 칸은 예전처럼 섹션 T1 입니다. 맨 셸만 든 파트는 `area*t*rho`
> 그대로입니다. 이 전 판은 요소 두께를 보지 않고 섹션 T1 하나로 세어, 말뭉치에서 질량이 2.5 배까지 틀렸습니다(StepForge 덱 · 성형 뒤 두께를 실은 덱 · 까닭 없이). 셸 질량을
> 읽는 쪽은 업로드 메타 `meta.modelmeta.parts[].mass` 뿐이고, 이미 올린 파일의 메타는 다시 재기 전까지 옛 값입니다. 회귀
> `test_modelmeta_shell_thickness.py`.
>
> **층 파트와 못 읽는 칸(2026-12-25)**: 층마다 재질을 두는 파트(`*PART_COMPOSITE` 계열)의 `mass` 는 층 두께 × 그 층 밀도의 합입니다. 층의 재질 번호가 `&변수` 나
> 글이면 그 층을 빼지 않고 `null` 과 까닭을 냅니다. 두께 0 인 층(요소에서 빠진 층)은 재질을 몰라도 됩니다. `*SECTION_SHELL` 의 T2 ~ T4 가 T1 과 다르면
> 질량은 네 모서리의 평균으로 세고 `thickness` 는 T1 그대로입니다. 밀도 칸의 `7.85-9`(E 없는 지수)는 7.85e-9 로 읽습니다(2026-12-26 부터 모든 실수 칸이 그렇다 — [§3.1](#31-yaml-공통-규칙-모든-op) (x)). 접촉의 FS 가 `&변수` 면 `fs` 는
> 0 이 아니라 `null` 입니다. 회귀 `test_modelmeta_layered_parts.py`.
>
> **재질 표와 층(2026-12-25)**: `model.materials` 는 파트와 층이 쓰는 재질을 MID 마다 적습니다. 읽은 값(`E` · `nu` · `rho` · `sigy`)과 `cards`(카드마다 칸의 값을 콤마로 이은
> 글)가 있습니다. `cards` 의 첫 카드는 MID 를 뺀 RO 부터이고, 빈 칸은 0 이며 뒤쪽의 0 은 뺍니다. 층 파트에는 `parts[].layers` 가 있고 층마다 `[MID, 두께, 재질 각]` 입니다. 플랫폼의 「덱 비교」 가
> 이 둘로 층과 재질의 칸을 견줍니다. 전에는 층 파트의 재질이 바뀌어도, 값을 읽지 않는 재질(직교 · 점탄성 …)의 칸이 바뀌어도 「바뀐 것 없음」 이었습니다. 곡선은 번호만 있고 값은 없습니다.
>
> **시간 간격에 쓰는 요소 길이(2026-12-26)**: `parts[].dt_len` 은 LS-DYNA 가 시간 간격을 셀 때 쓰는 요소 길이의 가장 작은 값과 그 요소 번호(`{min, eid}`)입니다. 솔리드는
> 부피 ÷ 가장 넓은 면, 사면체는 가장 짧은 높이, 사각 셸은 넓이 ÷ min(가장 긴 변, 가장 긴 대각선), 삼각 셸은 가장 짧은 높이입니다(이론서 26장 · Vol_I 12-579 의 ISDO 0).
> 10 절점 사면체(ELFORM 16 · 17)는 그 높이의 절반입니다(Vol_I 41-101 Remark 11). 풀 때 10 절점이 되는 `*ELEMENT_SOLID_TET4TOTET10` 도 같습니다.
> 이 값을 재질의 음속으로 나누고 0.9 를 곱하면 그 파트의 시간 간격 어림입니다. 가장 짧은 모서리로 어림하면 얇고 긴 요소에서 몇 배까지 어긋납니다. 응집 요소는 길이가
> 아니라 강성과 밀도로 세고(Vol_I 12-525) 두께 셸은 매뉴얼에 식이 없어, 둘은 `null` 과 까닭(`dt_len_reason`)입니다. 회귀 `test_modelmeta_dt_len.py`.
>
> **절점을 나누는 이웃(2026-12-26)**: `parts[].shares_nodes_with` 는 절점을 함께 쓰는 파트의 PID(50 개까지)입니다. 접촉이나 구속이 없어도 이어진 파트를 떨어져 있다고
> 말하지 않게 하는 칸입니다. 절점 하나를 셋 이상이 쓰면 가장 작은 PID 와의 짝만 적습니다.
>
> **해석 설정 `model.run`(2026-12-26)**: 덱에 적힌 값 그대로입니다 — `endtim` · `endcyc`(`*CONTROL_TERMINATION`), `tssfac` · `dt2ms`(`*CONTROL_TIMESTEP`), `d3plot_dt` · `d3plot_lcdt` ·
> `d3plot_npltc`(`*DATABASE_BINARY_D3PLOT` 의 DT · LCDT · NPLTC), `velocity`(크기가 가장 큰 `*INITIAL_VELOCITY*` · `*PART_INERTIA` 의 벡터 · `rows` 는 0 이 아닌 속도를 적은 줄 수 · `local` 은 국소 좌표계), `spin`(각속도가 있나). 카드가 없으면 `null`, 빈 칸은 0
> (기본값)입니다. `&변수` 처럼 수로 읽지 못한 칸은 `null` 이고 `unread` 에 글로 남습니다. 회귀 `test_modelmeta_run_cards.py`.
>
> **접촉마다의 셸 접촉면(2026-12-26)**: 접촉의 선택 카드 G 에 SHLOFF(둘째 칸)를 적었으면 `connectivity` 의 그 접촉 줄에 `shloff` 로 싣습니다. 1 은 NLOC 나 OFFSET 으로 기준면을 옮긴 셸도 그
> 기준면에서 접촉을 재게 하는 값이고, 0 은 `*CONTROL_SHELL` 의 CNTCO 를 따르는 기본값이라 칸을 두지 않습니다. `&변수` 처럼 수로 읽지 못한 칸은 `null` 입니다.
> `connectivity.shloff_read: true` 는 이 칸을 읽은 판의 메타라는 표시입니다. 플랫폼의 「덱 비교」 는 두 메타에 모두 이 표시가 있을 때만 SHLOFF 를 견줍니다. 회귀
> `test_modelmeta_layered_parts.py`.
>
> **비구조 질량과 쌓인 재질(2026-12-26)**: 셸 파트의 `mass` 는 넓이당 비구조 질량(`*SECTION_SHELL` 의 MAREA — Vol_I 41-66 · `*PART_COMPOSITE` 의 MAREA — Vol_I 37-22)에 넓이를
> 곱한 값을 더하고, 그때 `mass_basis` 뒤에 `+area*marea` 가 붙습니다. `*MAT_ADD_COHESIVE` 의 ROFLG 가 1 인 파트는 밀도가 넓이당이라(Vol_II 2-50) `null` 과 까닭입니다. MAREA 칸을
> 수로 읽지 못해도 그렇습니다. 이 전 판은 MAREA 를 빼고 세었고, ROFLG 1 인 파트에는 그 밀도에 부피를 곱한 값을 냈습니다.
> `model.materials` 는 한 키워드 아래 쌓인 재질을 MID 마다 따로 적습니다. 이 전 판은 첫 재질만 적고 뒤 재질의 줄을 그 `cards` 에 이어 붙였습니다. PR 칸 앞에서 끝난 `*MAT_ELASTIC` ·
> `*MAT_RIGID` · `*MAT_PIECEWISE_LINEAR_PLASTICITY` 의 첫 줄에서도 E 를 읽고 `nu` 는 0(빈 칸의 값 — Vol_II 2-146)입니다. 이 전 판은 `E` 와 `nu` 가 없었습니다. 한 키워드 아래 쌓인
> `*MAT_VISCOELASTIC`(006) · `*MAT_MOONEY-RIVLIN_RUBBER`(027)의 둘째 재질부터도 `E` 와 `nu` 를 셉니다. 메시를 읽는 공용 리더가 이렇게 읽으므로 재질 값을 쓰는 `neutralaxis` · `section` ·
> `cclip` · `replace` 도 같은 값을 씁니다. 회귀 `test_modelmeta_layered_parts.py` · `test_reader_material_cards.py`.
> E · PR 칸의 `&변수` 는 덱과 인클루드의 `*PARAMETER` 값으로 풀어 읽습니다. 그 이름의 정의가 여럿이면 값이 모두 같을 때만 풉니다. 풀지 못한 PR 은 `nu` 칸을 빼고, 곡선(Card 2 의 LCID)으로 준 `*MAT_027` 은 A · B 가 쓰이지 않으므로(Vol II 2-279) `E`
> 칸을 뺍니다. 두 경우 모두 `[WARN]` 한 줄이 MID 를 댑니다. `decktables` 는 그 칸이 `null` 이고 `values_reason` 이 `value_not_read` · `e_not_known` 입니다(2026-12-26 — 이 전 판은 `nu` 0 과 쓰이지
> 않는 A · B 의 E 를 냈습니다). 읽지 못한 RO 도 `ro` 가 0 이 아니라 `null` 이고 까닭은 `value_not_read` 입니다(값이 0 인 `&변수` 는 0 입니다). `section` 은 E 를
> 읽지 못한 파트의 `E` 를 `null` 로, 그림에는 「E 모름」 으로 적고 그 파트를 `[WARN]` 한 줄로 댑니다(이 전 판은 0). 회귀 `test_material_curve_and_parameter.py`.
> `*MAT_027` 의 PR · A · B 와 `*MAT_VISCOELASTIC` 의 BULK · GI 가 글이거나 못 푼 변수여도 같습니다 — 모르는 `E` · `nu` 를 내지 않고 `[WARN]` · `value_not_read` 로 말합니다(2026-12-28 — 이 전 판은 027 의 PR `abc` 로
> `nu` 0 · `E` 4(A + B) 를 냈고, 006 은 말없이 빠졌습니다). `&` 없는 식 `<p*1.0>` 도 값으로 읽습니다.
> `*MAT_VISCOELASTIC` 의 GI 가 0 이거나 비면 다 풀린 뒤의 전단 강성이 없어 `E` · `nu` 를 셈하지 못합니다(Vol_II 2-174). G0 으로 대신하지 않고 `[WARN]` · `e_not_known` 으로 말합니다. BULK 가 0 이거나 빈 칸 · 둘
> 가운데 하나가 음수(온도 곡선의 번호) · `*MAT_ELASTIC` · `*MAT_RIGID` · `*MAT_PIECEWISE_LINEAR_PLASTICITY` 의 E 가 0 이거나 빈 칸인 카드도 같습니다. `decktables` 는 읽은 `ro` · `pr` 은 냅니다(2026-12-28 — 이 전
> 판의 `modelmeta` 는 말없이 뺐고 `decktables` 는 칸을 읽지 않는 재질(`keyword_not_read`)이라 했습니다).
>
> **쌓인 셸 섹션(2026-12-26)**: 한 `*SECTION_SHELL` 아래 쌓인 섹션은 두께를 모두 읽습니다. 셸 두께를 쓰는 다른 op 도 같습니다. 이 전 판은 첫 섹션만 읽어 둘째 섹션을 쓰는 파트의
> `thickness` · `mass` 가 `null` 이었고, `formstrain` 은 그 파트를 말없이 건너뛰었습니다(종료 코드 0). 쉼표로 적은 `*SECTION_SHELL` · `_SOLID` · `_TSHELL` 도 같습니다. 이 전 판의 `elform` 은
> 쉼표로 적은 둘째 섹션을 고치지 않고 건너뛰었습니다. 회귀 `test_material_sets.py` · `test_section_comma_sets.py`.
>
> **굽은 사각 셸의 넓이(2026-12-23)**: 네 절점이 한 평면에 없는 사각 셸은 넓이가 하나로 정해지지 않습니다. `mass` 의 넓이는 LS-DYNA 가 질량에 쓰는
> 값 — 면적벡터(½ 대각선 × 대각선)를 네 코너의 법선에 정사영한 값의 평균 — 이고, `area_ext` 는 면 중심으로 나눈 네 삼각형의 합입니다(솔리드의
> 겉면도 같습니다). 평평한 요소와 삼각은 둘이 같고, 굽은 요소는 `mass` 의 넓이가 `area_ext` 보다 작습니다. 매뉴얼에 식이 없어 성형 뒤 셸을 그대로
> 푼 덱 넷(ELFORM 16)의 d3hsp 파트 질량으로 찾았고 넷 다 여섯 자리가 같습니다. 다른 ELFORM 은 굽은 덱이 없어 재지 못했습니다. 이 전 판은 둘
> 다 첫 절점의 대각선으로 나눠 그 네 덱의 질량을 0.2 ~ 20 % 크게 냈고, 같은 요소도 어느 절점부터 적혔는지에 따라 값이 갈렸습니다. 회귀 같은 시험의 F.

> **인클루드 닫힘 칸 `model.include_closure`(2026-12-12 · 사용자 결정 Q4)**: JSON 의 `model` 에 정본 닫힘(`include_closure` — §47.3 의 규칙 그대로 ·
> 한 카드에 이름 여러 장 · `␣+` 이음 · 인클루드 안 `*END` 는 그 파일만 · 1열 규칙 · 주 덱 폴더 먼저 · 경로 없는 이름만 `*INCLUDE_PATH` ·
> 중첩 16단 · 순환은 한 번)이 따라간 것을 싣습니다.
> - `names` — 맨 `*INCLUDE` 이름마다 읽은 차례(중첩 포함). `name` 은 적힌 그대로(`␣+` 이음은 붙인 이름), `file` 은 그 이름이 적힌 파일
>   (주 덱 폴더 기준 상대 경로 · 주 덱은 `""`), `line` 은 이름의 첫 줄(1-기반), `found` 는 읽을 파일을 찾았나, `what` 은
>   `followed`(따라감) · `unresolved`(못 찾음 · 못 엶) · `cycle`(이미 읽은 파일 — 다시 읽지 않음) · `depth_cut`(16단 상한),
>   `why` 는 못 찾았을 때 「없다」 · 「열 수 없다」(그 밖 null).
> - `not_followed` — 따라가지 않은 인클루드 카드(`*INCLUDE_TRANSFORM` · `_BINARY` …)의 `keyword` · `name`(첫 이름) · `file` · `line`.
> - `complete` — 닫힘을 다 읽었나(못 찾은 이름 · 따라가지 않은 카드 · 깊이 상한이 하나도 없을 때 true) · `depth_cut`.
>
> DynaForge 업로드 메타의 `meta.includes`(세션의 인클루드 관문 · 화면이 보는 이름 목록)는 이 `names[].name` 입니다 — 찾음 · 까닭 ·
> 따라가지 않은 카드는 `meta.modelmeta.include_closure` 에 있습니다. 칸이 없는 옛 바이너리이거나 modelmeta 가 실패하면 업로드의
> 키워드 훑기(앞 8 MB · 카드마다 첫 이름)로 되돌아가고 `meta.includes_source` 가 `scan` 입니다(정본이면 `modelmeta`). 예전엔 늘 그
> 훑기가 이름을 대어 한 카드의 둘째 이름 · 중첩 인클루드를 못 보고, `␣+` 이음을 반쪽 이름으로, 덱의 `*END` 뒤 카드와 들여 쓴
> `  *INCLUDE`(앞 블록의 데이터)를 인클루드로 셌습니다(키워드 셈 · 파트 제목 훑기도 이제 1열 규칙 — 들여 쓴 `*` 줄은 데이터).

> **JSON 은 늘 유효한 UTF-8 입니다(2026-12-14 · 11차 검토 D3)**: 덱에서 온 글자열(파트 제목 · `*INCLUDE` 이름 · 경로)이 UTF-8 이 아니면(cp949 …)
> 그 글자열의 0x80 이상 바이트를 모두 바이트 값 그대로의 `\u00XX`(latin-1 꼴)로 냅니다 — 받는 쪽이 그 글자열을 latin-1 로 되돌리면 원래
> 바이트를 얻어 cp949 로 다시 읽을 수 있습니다(U+FFFD 로 바꾸면 원래 바이트를 잃는다). 바이트마다 가르지 않고 글자열째 정하는 것은 cp949 두
> 바이트가 우연히 유효한 UTF-8 열이 되기도 해서입니다(「한글」 의 D1 B1). UTF-8 글자열은 그대로입니다. 예전엔 바이트를 그대로 실어 JSON 이
> UTF-8 이 아니었고, 플랫폼 업로드 메타(`kfile_modelmeta`)가 modelmeta 를 통째로 잃었습니다(회귀 `test_modelmeta_includes.py` F 절).

> **레시피 덱 반쪽 칸 `modeling_recipe`(2026-12-19 · DF-RL3 · 사용자 결정 물음 3 「modelmeta JSON 에 늘 더한다」 · 칸 이름은 검토 Q7 — 계약 §3 의 hwax-modeling-recipe 와 맞고 분석 레시피와 가른다)**: 포털 이월 계약 §3 `hwax-modeling-recipe`
> v1 의 덱 반쪽이다 — 덱 PID 마다 「어떻게 모델링했나」(섹션 · 두께 · 재질 · 접촉 · 연결)를 덱에서 읽고, StepForge 가 짓는 CAD 반쪽(간소화 · 메시)과
> 같은 덱으로 잇는다. 업로드 때 도는 modelmeta 가 늘 싣는다(덱을 다시 읽지 않는다 — 실측 셈 0.002 ~ 0.33 초 · modelmeta 의 3 ~ 11 %).
> - 맨 위 — `format` "hwax-modeling-recipe" · `version` 1 · `deck_sha256`(덱 닫힘 지문 — StepForge 덱 등록과 같은 셈: sha256(JSON `{"includes":
>   [{"relpath", "sha256"} — 읽는 차례], "main": {"name", "sha256"}}` · 키 차례 · 빈칸 없음 · UTF-8 그대로) · relpath 는 주 덱 폴더 기준 · 닫힘을 다
>   못 읽었으면 null) · `deck`(`from` "own_deck" · `always_null` {} · `unresolved[]` — PID 로 나누지 못한 접촉 면 · 연결 카드(아는 꼴 밖의 `*CONSTRAINED_*` 는 다 —
>   검토 D11) `{what: contact | connection, keyword, id(접촉), side(접촉), why}`) · `parts[]` · `source` `{deck_by: "dynaforge@<판>+<빌드 커밋>"}`(빌드 커밋은 지은 git HEAD 앞 12자 · 모르면 `unknown` — 판 글자만으로는 어느 빌드가
>   지은 레시피인지 못 가른다 · 검토 Q8 · 꼴은 임시).
> - `parts[]` — PID 오름차순 `{pid, title, deck}`(맨 위 칸은 셋 — role 은 StepForge 가 쓴다). `deck` 은 `secid` · `section`(섹션 키워드 족의 소문자 —
>   shell · solid · tshell · beam · discrete · seatbelt · sph · 그 밖 other) · `t_mm`(셸 섹션 T1 — T2 ~ T4 의 0 · 빈 칸은 T1 · 덱 단위 그대로) · `mid` ·
>   `mat`(재질 키워드를 적힌 그대로 `*` · `_TITLE` 만 뗀 것) · `contacts[]` `{id(`_ID` 의 CID · 없으면 가장 큰 CID 뒤로 덱 차례 — CID 가 없는 덱은 덱 차례 1-기반 그대로 · 검토 D15 — 예전엔 차례가 다른 접촉의 CID 와 부딪혔다), type(`*CONTACT_` 뒤 형
>   이름 · `_ID` · `_TITLE` · `_MPP` 뗌), side(slave · master — 단일면은 slave), via(part · part_set · part_set_exempt · segment_set · shell_set ·
>   node_set · all), set}` · `connections[]` `{type, count, rule}`(type 은 덱 키워드 족으로 가른 열한 + other — spotweld_beam · spotweld_solid ·
>   spotweld_constraint · bolt_beam_cnrb · cnrb · rigid_merge · extra_nodes · tie · mass · adhesive · discrete · other · 사용자 결정 12-12 묻는 것 3 ·
>   count 는 이 PID 에 닿은 그 꼴의 수) · `origin` "machine" · `null_why`(null 인 칸 → 까닭 낱말 — no_part_card · composite · no_section ·
>   duplicate_section · no_material · duplicate_material · not_shell · no_thickness · varying_thickness · element_thickness).
> - 절점의 주인은 격자 요소(솔리드 · 셸 · 두께 셸)만이다 — 보 · 이산 · 질량은 연결 그 자체라 접촉 면 · CNRB 고리의 주인으로 세지 않는다. 세그먼트 면의
>   주인은 네 절점을 모두 쓰는 격자 요소의 PID 다. `*PART` 는 제목 다음의 첫 「PID 가 양수인 줄」 을 카드로 읽는다(빈 제목 줄도 제목 — §11 · 카드 뒤 떠돌이 빈 줄 · 글 줄은 건너뛴다 — 리더와 같은 규칙 ·
>   검토 D15). 변형(`_CONTACT` · `_PRINT` · `_REPOSITION` · `_ATTACHMENT_NODES` · `_FIELD` 하나씩 · `_INERTIA` 셋 — IRCS = 1 이면 넷)은 옵션 카드를
>   건너 한 블록의 파트를 다 읽는다(`_INERTIA` 의 셈이 블록 끝에 맞지 않으면 첫 파트만). 글자는 이 JSON 의 규칙(latin-1 꼴)이다.
> - 플랫폼 업로드 메타(`meta.modelmeta`)에 이 칸을 통과시키는 일과 MCP 설명은 플랫폼 쪽 몫이다(2026-12-19 — 바이너리는 이 판부터 낸다).
> 회귀 `tools/regress/test_modelmeta_recipe.py` 20항 · 단위 `tests/test_DeckRecipe.cpp`.

**근거**: pyKooCAE `info_meta.md`, `examples/modelmeta/modelmeta.yaml`, 2026-09-18 실행 확인. JSON 스키마 상세 필드·기본값은 확인 필요.
세트 해석은 `tools/regress/test_set_add_resolution.py`(2026-10-23). 닫힘 칸은 `tools/regress/test_modelmeta_includes.py` E 절 ·
`platform/backend/tests/test_include_closure_meta.py`(2026-12-12).


**겉면 열쇠**(2026-12-19 · 사용자 결정 「계속 모두 고친다」) — 솔리드 파트의 겉면을 셀 때 맞닿은 두 사면체(· 사면체와 쐐기)의 같은 삼각 면을 이제 한 면으로
봅니다 — 이 전 판은 그 안쪽 면을 겉면으로 두 번 세어 `area_ext` · `proj`(겉면 넓이 · 정사영)가 안쪽 면만큼 컸습니다(두 사면체 4.409 → 3.409 · tetramesh.k 8222.9 → 1775.7)(종료 코드 0). 사면체 메시일수록 크다 — 저장소의 `examples/mesh/tetramesh.k` 는 겉면 15122 에
안쪽 면 23889 가 겉면으로 더 세어졌습니다. 육면체끼리 · 육면체와 쐐기의 사변형 면은 예전에도 맞았습니다. §46.7 · 회귀 `test_surface_face_key.py`.

---

### 43.6 update — 노드 좌표 갱신

**용도**: dynain 또는 K파일의 `*NODE` 블록을 읽어 모델의 일치 노드 좌표를 덮어쓴다. 불일치 노드는 그대로 둔다. (assemble §39.18 에 operations 형태로도 기술)

**호출형태**: yaml-config op (flat 스키마).

```bash
KooRemapper update <config.yaml>
```

```yaml
model:  original.k
output: updated.k
dynain: dr_result.dynain   # *NODE 블록을 가진 임의 파일(dynain/K-file 등)
```

assemble/체인에서는 operations 항목으로도 쓴다.

```yaml
operations:
  - type: update
    dynain: dr_result.dynain
```

**근거**: help(`Usage:`), pyKooCAE `mesh_edit.md`. model 과 소스 양쪽에 있는 노드만 갱신되고 나머지는 유지된다.

---

### 43.7 extract-surface — 표면 셸 추출

**용도**: 솔리드 K파일에서 표면 셸을 추출한다.

> ✔ **사면체도 맞다(2026-10-05 수정).** 그 전에는 면 테이블이 육면체 기준이라 TET4 **한 개**
> 에서 자유면을 **5개** 냈다 — 네 꼭짓점을 모두 지나는 **가짜 사변형** 하나, **선으로 퇴화한
> 둘**(`1 4 4 4`·`4 3 4 4`), 그리고 진짜 삼각형은 **넷 중 둘**뿐이었다(진짜 면 둘이 빠졌다).
> 이제 요소 위상이 `topo::facesOf` **한 곳**에서 나오므로 삼각형 4개를 내고 `surfview`(§45.3)와
> **같은 답**이다. §46 에 그 통합을 적었다.

**호출형태**: positional op (help `Usage:` 와 정확히 일치).

```bash
KooRemapper extract-surface <solid.k> <output_shell.k> [--pid N] [--face top|bottom|all] [--output-pid N] [--thickness T]
```
**표 43-6. extract-surface 인자·옵션 — 위치인자 2개와 파트·면 선택 · 새 셸 파트 플래그.**


| 인자/옵션 | 설명 |
|---|---|
| `<solid.k>` | 입력 솔리드 K파일 (positional 1) |
| `<output_shell.k>` | 출력 셸 K파일 (positional 2) |
| `--pid N` | 대상 파트 ID |
| `--face top\|bottom\|all` | 추출할 면 선택 |
| `--output-pid N` | 새 셸 파트 ID(기본 1) — 솔리드 덱(인클루드까지)이 아직 쓰지 않는 번호여야 한다 |
| `--thickness T` | 새 셸 파트의 `*SECTION_SHELL` 두께 T1~T4 — **필수**(없거나 0 이하 · 수가 아니면 종료 코드 1) |

**새 셸 파트(2026-11-22 · 사용자 결정)**: `--output-pid` 가 솔리드 덱(인클루드 닫힘까지)에 이미 있는 파트 번호면 아무 파일도 쓰지 않고
종료 코드 1 입니다 — 기본값 1 도 덱에 PID 1 이 있으면 거절됩니다. 옵션이 붙은 카드(`*PART_CONTACT` …)와 층 파트의 번호도 셉니다(2026-12-26 — 이 전 판은 그
번호를 받아 번호가 겹친 파트를 냈습니다 · 종료 코드 0). 새 번호에는 `*PART`(SECID = 덱의 최대 SECID + 1 · MID = 셸을 뽑은
솔리드 파트의 MID — `*PART` 가 없는 메시(`generate arc` 의 덱)면 0 과 경고)와 `*SECTION_SHELL`(ELFORM 2 · SHRF 1.0 · NIP 2 · T1~T4 =
`--thickness`)을 씁니다. 셸을 뽑은 파트들의 MID 가 서로
다르면(`--pid` 없이 여러 파트의 면) 종료 코드 1 입니다 — `--pid` 로 한 파트만 고릅니다. 예전엔 `*PART` 의 SECID 칸에 PID 를, MID 칸에
1 을 박아 정의 안 된 섹션 · 엉뚱한 재질을 가리켰습니다. 재질 카드는 싣지 않습니다(솔리드 덱의 것) — 이 덱만으로는 MID 가 정의되지
않습니다. 산출 덱은 솔리드 덱의 칸 폭(맨 · `I10=Y` · `LONG=Y`)을 머리에 밝히고 그 폭으로 씁니다.

assemble 의 `type: extract_surface` 도 같습니다 — `output_pid`(빼면 모델 최대값 위 새 번호) · `thickness`(필수) · `target_pid` ·
`face` · `mid_surface`. 이 실행의 모델(주 덱 · 인클루드 · 앞 처리 · battery 덱)이 이미 쓰는 번호면 종료 코드 1 입니다. 예전엔 그
파트에 셸을 종료 코드 0 으로 넣었고, 새 번호면 `*PART` 없이 셸만 써 정의 안 된 파트를 가리켰습니다. `LONG=Y` 덱은 요소를 더하는
assemble op 처럼 거절합니다.

**윗면 · 아랫면 고르기**(2026-12-26 고침) — `--face top|bottom`(assemble 은 `face:`)과 `mid_surface` 는 자유면을 바깥 법선으로 가릅니다.

- 바깥 법선이 +z 에서 45° 안이면 윗면, −z 에서 45° 안이면 아랫면, 나머지는 옆면입니다(offset 이 돋울 면을 고르는 문턱과 같습니다).
- 45° 보다 가파른 면도 윗면과 이어져 있고 위를 보면 윗면에 듭니다(솟은 자리의 비탈 · 능선). 직각 모서리 너머의 옆면은 들지 않습니다.
- z 축에서 45° 넘게 기운 파트는 윗면과 옆면을 가르지 못합니다. 위(아래)를 보는 면을 모두 넣고 `[WARN]` 으로 말하므로, 그 면이 z 축을 보게 세운 덱에서 뽑으십시오.
  모서리를 둥글린 판은 끝 벽에서 판까지 매끄럽게 이어져, 끝 벽이 섞이거나 판의 일부가 빠질 수 있습니다. 고르는 면은 전과 같고 `[WARN]` 으로 말합니다(2026-12-28 고침 — 전엔 말하지 않는
  쪽이 많았습니다). 45° 를 갓 넘겼거나 두꺼운 판은 지금도 말하지 않을 수 있으니 고른 수를 보십시오.
- 고른 수를 말합니다(`자유면 28 장 — 윗면 8 · 아랫면 8 · 옆면 12`). `all` 은 옆면까지 자유면 전부입니다.
- 기울인 판 · 기둥은 제 축을 세워 놓고 가릅니다. 위아래의 가장 넓은 평면 둘이 서로 나란하고 z 축에서 45° 안이며 몸의 두 끝에 놓였고, 옆벽이 그 축에서 12° 안(옆벽이
  벌어진 쪽의 모서리가 각졌으면 22° 안)일 때입니다(2026-12-28 고침 — 전엔 위아래 모서리를 둥글린 기둥과 상자를 7° 만 기울여도 옆벽의 일부가 말없이 윗면 · 아랫면에 들거나
  둥글린 자리가 빠질 수 있었습니다). 꺾은 판, 턱이나 주머니가 있는 몸, 두 비탈이 있는 지붕 꼴은 세우지 않고 z 축으로 가릅니다. 세워 놓고 가른
  답에 옆벽이 남는 몸(두 조각으로 거칠게 둥글린 상자)과 모따기가 윗면보다 넓은 토막도 그렇습니다. 턱이나 주머니가 있는 몸과 옆벽이 12 ~ 22° 벌어지고
  그 모서리까지 둥글린 몸은 기울이면 옆벽의 일부가 말없이 들 수 있으니 고른 수를 보십시오.
- 벌어진(구배) 옆벽은 모서리를 둥글리거나 모따기했어도 옆면입니다. 반대쪽 면에 닿는 자리에서 올라가며 띠로 나누어, 그 위의 띠보다 넓고 뚜렷이 덜 굽은 띠를 옆벽으로 봅니다. 둥글린 자리와
  모따기한 자리는 윗면(아랫면)에 들고, 80° 로 휜 판의 비탈도 그대로 윗면입니다.
- 옆벽인지 둥글린 자리인지 가리지 못하면 윗면(아랫면)에 두고 `[WARN]` 으로 말합니다(`… 가리지 못해 윗면에 두었다`). 세로로 길쭉한 공, 메시가 거칠어 옆 띠의 일부만 옆벽으로 빠진 공 · 솔더 볼이 그렇습니다. 산출에서 그 자리를 확인하십시오.
- 옆벽이 둥글림 반지름의 반보다 낮으면(두께 1 에 반지름 0.4 로 위아래를 둥글린 판) 둥글린 자리의 일부로 보아 윗면(아랫면)에 둡니다. 둥글림을 두 조각으로 거칠게 나눈 덱은 반지름보다 낮으면
  그렇습니다. 벽이 수직에서 7° 안이면 `[WARN]` 으로 말합니다(2026-12-28 — 전엔 말하지 않았습니다). 그보다 벌어진 낮은 벽은 말하지 않을 수 있으니 고른 수를 보십시오.
- 꺾은 판의 다리는 판의 일부라 윗면(아랫면)에 듭니다. 다리의 끝이 서로 나란한 판의 두 면과 직각으로 만나는 직사각형(컵은 고리)이면 반대쪽 면으로 치지 않습니다(2026-12-28 고침 — 전엔
  두께의 두 배쯤으로 좁은 평판의 끝을 60 ~ 88° 로 꺾어 내린 ㄷ · ㄱ 꼴에서 다리가 말없이 옆면으로 빠졌습니다. 그런 덱에서 뽑은 셸은 다시 만드십시오). 그 끝을 직각에서 15° 넘게 비스듬히 자른
  좁은 다리는 지금도 빠질 수 있으니 고른 수를 보십시오.
- 판에 달린 발의 바깥 벽은 옆면입니다. 발바닥이 판의 아랫면과 1° 안에서 나란하고 그보다 바깥으로 나와 있으면 꺾은 다리의 끝이 아니라 아랫면의 일부로 봅니다(2026-12-28 고침 — 전엔 발의 안쪽 벽이 18° 넘게 벌어진 사면체 덱에서
  바깥 벽이 말없이 윗면에 들었습니다. 그런 덱에서 뽑은 셸은 다시 만드십시오).
- 휜 판의 끝 벽은 45° 넘게 기울어도 옆면입니다. 통째로 z 축에서 45° 안에 있고, 1.2 배 넘게 넓은 윗면과도 1.2 배 넘게 넓은 아랫면과도 볼록한 직각으로 만나는 면을 그렇게 봅니다. 그 면이 z 축에서
  15° 안이면(그릇의 테) 윗면(아랫면)에 두고 그 수를 말합니다. 끝 벽이 안쪽 겉면만큼 넓은 두꺼운 판(안쪽 반지름 2 · 두께 3 의 60° 호)은 가르지
  못해 윗면(아랫면)에 남고 말하지 않습니다(2026-12-28 고침 — 전엔 두 배로 보아 겉면의 반보다 넓은 끝 벽이 말없이 남았습니다).
- 코너 차례를 모르는 2차 솔리드(ELFORM 25 ~ 28 · 15 · 21 · 40 절점과 20 절점 사면체)는 면을 세지 못하므로 종료 코드 1 입니다. `boundary` · `load` · `rbe` · `contact` · `offset` 도
  같습니다(위 (y) 의 한계). 다른 파트만 뽑으려면 `--pid`(assemble 은 `target_pid`)로 고르십시오.
- 셸에는 위아래가 없습니다. 대상에 솔리드가 없으면 top · bottom · mid_surface 는 종료 코드 1 이고 까닭을 말합니다(`all` 은 셸을 그대로 옮깁니다). 이 전 판은 반올림 오차로 셸 몇 장을
  골랐습니다(여덟 장 가운데 두 장 · 종료 코드 0).
- 솔리드에 붙은 셸(코팅 · 보강판)은 그 솔리드의 자유면을 가리지 않습니다. `--pid`(assemble 은 `target_pid`)를 적지 않아 셸과 솔리드를 함께 볼 때, 자유면은 솔리드끼리 맞닿은 면만 빼고 셉니다.
  같은 자리의 셸은 따로 옮기지 않고, 솔리드에 붙지 않은 셸은 전처럼 `all` 이 옮깁니다. 이 전 판은 윗면에 셸이 붙은 판에서 `top` 이 종료 코드 1 이었고, `all` 은 그 자리가 빈 셸을 냈습니다
  (종료 코드 0).

이 전 판은 면의 가운데가 요소의 가운데보다 높은지만 보아, 판이 0.001° 만 기울어도 옆면의 일부가 윗면에 들었습니다(여덟 장이어야 할 셸이 열두세 장). 사면체 판은 기울지 않아도
그랬습니다(종료 코드 0 · 말 없음). 벌어진 옆벽을 가리는 규칙이 없던 때에는 위 모서리를 둥글린 상자의 옆벽이 1° 만 벌어져도 모두 윗면으로 나갔습니다(윗면 196 장이어야 할 상자가 420 장 ·
종료 코드 0). replace 의 `simple_bent` 도 같은 규칙으로 윗면을 고르고, 판의 끝 벽은 z 축에서 15° 안이어도 뺍니다. 회귀 `test_surface_sides.py`.

**근거**: help(`Usage:`), pyKooCAE `surface_remesh.md`, 회귀 `test_extract_surface_part.py`(단독 · assemble).


**겉면 열쇠**(2026-12-19 · 사용자 결정 「계속 모두 고친다」) — 솔리드 파트의 겉면을 셀 때 맞닿은 두 사면체(· 사면체와 쐐기)의 같은 삼각 면을 이제 한 면으로
봅니다 — 이 전 판은 그 안쪽 면을 겉면으로 두 번 세어 셸이 안쪽 면에도 나왔습니다(단독 · assemble 의 extract_surface 모두)(종료 코드 0). 사면체 메시일수록 크다 — 저장소의 `examples/mesh/tetramesh.k` 는 겉면 15122 에
안쪽 면 23889 가 겉면으로 더 세어졌습니다. 육면체끼리 · 육면체와 쐐기의 사변형 면은 예전에도 맞았습니다. §46.7 · 회귀 `test_surface_face_key.py`.

---

### 43.8 tetremesh — TET4 로컬 재메시

**용도**: 기존 TET4 파트를 품질 게이트(스케일드 자코비안·종횡비)로 스캔하고, 불량 요소 패치를 국소 재메시한다. `localimprove`(외부 라이브러리 불필요, 항상 사용 가능)와 `tetgen`(빌드 플래그 `KOOREMAPPER_BUILD_TETGEN` — 배포 리눅스 바이너리(호환 빌드)는 2026-12-04 부터 켠다, TetGen 1.6.0 · AGPL v3) 두 백엔드를 지원한다. (§40 meshfix 의 Gmsh 전체 재메시와 별개)

**호출형태**: yaml-config op.

```bash
KooRemapper tetremesh <config.yaml>
```

**주요 config 키** (help YAML 스키마):
**표 43-7. tetremesh 주요 config 키 — 백엔드, 품질 게이트, 패치 확장, 개선 반복.**


| 키 | 기본값 | 설명 |
|---|---|---|
| `model` / `output` | (필수) | 입출력 K파일 |
| `backend` | localimprove | `localimprove` \| `tetgen` |
| `fallback` | (없음) | 주 백엔드 실패 시 대체 백엔드 |
| `report_only` | false | true 면 스캔·보고만 |
| `target_pids` | [](전체) | 대상 파트 ID 리스트 — 흐름 꼴 `[1, 2]` 이나 블록 꼴(값 없는 `target_pids:` 아래 `- 1` 줄 · `selection.element_ids` 도 같다). 칸마다 정수 전체이고 값도 항목도 없는 `target_pids:` 는 종료 코드 1(2026-12-19 — 예전엔 블록 꼴 항목을 말없이 버려 모든 파트 · 고른 요소 0 개로 돌았다 · 회귀 `test_tetremesh_block_lists.py`) |
| `quality.min_jacobian` | 0.2 | 스케일드 자코비안 하한 |
| `quality.max_aspect_ratio` | 8.0 | 종횡비 상한 |
| `ring_mode` (또는 `selection.ring_mode`) | node | `node`(꼭짓점으로 넓힘 — 패치 경계를 다양체로 고친다) \| `face`(면으로 넓힘) |
| `patch.ring_expand` / `.surface_flatness_deg` / `.surface_move_tolerance` / `.preserve_multi_material` | 2 / 5.0 / 0.0 / true | 패치 확장·평면 판정·이동(0 = 경계 절점 고정 · tetgen 은 늘 고정 · 굽은 겉면에서 부피가 달라진 패치는 겉면 절점을 묶고 다시 돌린다 — 2026-12-05)·다중재료 보존 |
| `improve.laplacian_iters` / `.max_outer_iters` / `.allow_subdivide` | 5 / 3 / true | (Phase A) 스무딩·반복·나눔(패치 안쪽 모서리를 가운데에서 가른다 — 나아질 때만) |
| `tetgen.quality_ratio` / `.min_dihedral_deg` | 1.4 / 10.0 | (Phase B) `-q<비>/<각>` — 반경/에지 비 · 최소 이면각(도 · 0 = 제한 없음 · 2026-12-04 부터 넘긴다) |

> **경로 규칙**(2026-09-18 실행 확인): `model`·`output` 의 상대 경로는 [§3.1(a)](#31-yaml-공통-규칙-모든-op) 대로
> **그 YAML 파일이 있는 폴더** 기준입니다 — `KooRemapper tetremesh cfg/tet.yaml` 은 `cfg/` 에서 입력을 읽고 `cfg/` 에 씁니다
> (예전에는 작업 폴더 기준이었습니다). `meshfix`([§40](#40-meshfix--tet4-재메시-gmsh-기반))도 같습니다.

**근거**: help(`Usage:` + YAML 스키마), pyKooCAE `surface_remesh.md`, 2026-09-18 실행 확인. `report_only: true` 로 먼저 품질 스캔 후 재메시가 안전하다.

★산출은 메시(`*NODE` · 요소)만 쓴다. 셸 · 두께 셸은 리더가 읽은 블록(`*ELEMENT_SHELL` 과 그 `_THICKNESS` · `_BETA` · `_MCID` · `_OFFSET` ·
`_DOF` 변형 · `*ELEMENT_TSHELL`)을 **읽은 덱에서 줄째 옮긴다**(2026-11-21) — 키워드 줄 · 주석 · 두께 카드 · 8절점 셸의 N5-N8 이 그대로
나간다(`flatten_includes: true` 면 펼친 덱에서 옮긴다). 리메시는 사면체만 바꾼다 — 쓰기 전에 셸 요소(수 · 번호 · 파트 · 절점)가 읽은
것과 같은지 보고 다르면 rc 1 로 쓰지 않는다. 예전엔 메시에서 `*ELEMENT_SHELL`(EID PID N1-N4)로 다시 써서 두께 카드를 버리고 8절점 셸을
4절점으로 냈다(rc 0 · 그보다 앞 2026-11-08 전엔 다 `*ELEMENT_SOLID` 로 써서 셸은 n5-n8 = n1-n4 인 부피 0 육면체로, 두께 셸은 솔리드로
나갔다 · 회귀 `test_kfilewriter_blocks.py` B-1 · B-2).
스칼라 절점(`*NODE_SCALAR` · `*NODE_SCALAR_VALUE` — 보 `_WARPAGE` 의 SN 이 가리킨다)도 **읽은 덱에서 줄째 옮긴다**(2026-12-03 — 그 전엔 리더가
담지 않아 산출에서 말없이 빠졌다 · rc 0). 새 절점 번호는 원래대로 스칼라 절점 번호 위로 낸다(회귀 `test_scalar_node_ids.py` S-1 · S-2).
번호나 자리를 `&변수` · `<식>` 으로 적은 절점 · 요소는 덱과 인클루드의 `*PARAMETER` 값으로 읽어 그 값으로 적는다(2026-12-28 — 이 전 판은 그 절점 · 요소를 잃거나 번호 0 으로 적은
덱을 rc 0 으로 냈다). 값을 하나로 정할 수 없으면 그 줄을 말하고 rc 1 이다(산출 없음 · 회귀 `test_remesh_parameter_ids.py`).
칸 폭은 읽은 덱의 `*KEYWORD` 선언을 따르고 산출 첫 줄이 그 폭을 선언한다 — 예전엔 `I10=Y` 덱도 맨 `*KEYWORD` 아래 8칸으로 써서 9자리
번호의 칸이 붙었다(rc 0). 번호가 그 칸에 안 들어가면 rc 1 이다([§3.1(n)](#31-yaml-공통-규칙-모든-op) · 회귀
`test_writer_width_shells.py` S · T · W-3). 첫 `*END` 뒤의 셸 블록은 옮기지 않는다(리더도 거기서 멈춘다 · T-7).
새로 내는 절점 · 요소 번호가 LS-DYNA 정수 상한 2147483647 을 넘게 되면(덱의 가장 큰 번호가 상한 바로 아래일 때) 쓰지 않고 rc 1 이다(2026-11-21)
— 예전엔 번호가 넘쳐 음수 번호의 절점 · 솔리드가 rc 0 으로 나갔다(요소 번호가 상한인 셸 하나만 있어도). 덱의 번호를 낮춘 뒤 다시 돌린다(회귀
I-2).
★**안 바뀐 사면체는 번호 그대로**(2026-12-05 · δ8b · 사용자 결정 「계속 모두 고친다」 · 회귀 `test_tetremesh_keep_ids.py`). 패치의 산출
사면체가 원래 패치 요소와 절점 넷이 같고, 그 요소의 절점 차례로 적어도 방향이 같으며(짝 치환) 부호 부피의 부호도 같으면 그 요소를 지우지
않는다 — 번호 · 절점 차례 · 파트 · 옵션 변형 표지가 그대로이고 옮긴 절점의 자리만 바뀐다. 그 밖의 산출 사면체만 새 번호(덱의 가장 큰 번호
다음)를 받는다. 화면의 `Elements removed` · `Elements added` 는 정말 바뀐 사면체만 세고 `Elements unchanged`(2026-12-05 에 더한 줄)가 그대로
남긴 수를 센다. 예전엔 패치의 사면체를 모두 지우고 새 번호로 끼워 아무것도 안 바꾼 패치도 번호가 다 바뀌었다(흔든 Kuhn 4³ 의 384 사면체
가운데 패치 340 개 — `removed 340 · added 340`) — 그 번호를 가리키는 세트 · 이력 · 초기 응력 카드가 어긋났고, 옵션 변형 사면체가 든 패치는
아무것도 안 바뀌어도 「섞여」 rc 1 이었다. 이제 아무것도 안 바뀐 패치만 있는 덱은 산출의 `*NODE` · `*ELEMENT_SOLID` 줄이 입력과 같다(차례까지).
새 사면체의 부모가 섞였는지(아래 옵션 변형 물려주기)는 지워지는 요소로만 가린다 — 그대로 남는 요소는 제 표지를 지닌다. 매끄럽게 하기로 뒤집힘이
풀린 사면체처럼 부호가 바뀐 것은 바뀐 것으로 센다(새 번호). 정수 상한(위)은 새로 내는 번호만 센다.
★**쓰기 전 관문**(2026-12-05 · δ8b · 사용자 결정 「둔다」 · 회귀 `test_tetremesh_gate.py` · 단위 `test_TetCheck.cpp`). 산출을 쓰기 전에 ① 사면체의
부호 부피 합이 입력과 같은지(상대 1e-7 · 기준 크기는 입력의 Σ|V| — 부호 합이 0 에 가까운 엉킨 덱에서도 선다) ② 한 면을 셋 이상의 사면체가 쓰지
않는지 ③ 패치마다 끼운 바로 뒤 메시에서 그 패치의 사면체(남긴 것 · 새것)가 한 번 쓰는 면이 패치 겉면 그대로인지 재서, 어긋나면 쓰지 않는다(rc 1 —
`[ERROR] 쓰기 전 관문 — 리메시 산출이 입력과 어긋나 쓰지 않는다(backend …): 부호 부피 합 a → b(허용 t 안|밖) · 셋 넘게 쓰인 면 n · 패치 겉면이
달라진 패치 m(더해진 면 p · 빠진 면 q)`). 통과하면 같은 값을 `[INFO] 쓰기 전 관문 통과 — …` 한 줄로 찍는다. 사면체는 절점 넷이 서로 다른 TET4 다
(사면체 아닌 솔리드의 삼각 면 · 절점이 겹친 「TET4」 는 세지 않는다 — 쐐기와 삼각 면을 나눠 쓰는 덱이 입력부터 걸리지 않게). 입력부터 한 면을
셋 이상이 쓰는 덱은 글자 그대로 rc 1 이다(2026-12-05 말뭉치 893 덱의 진짜 사면체 덱 154 에는 그런 면이 없었다). `report_only` 는 쓰지 않으니
재지 않고, `iterate` 는 고른 판(가장 나은 반복으로 되돌린 메시)을 잰다 — ③ 은 그 반복까지 끼운 패치의 값이다. 패치마다 검증(위 ★2026-12-05)이
백엔드 산출을 끼우기 전에 막으므로 보통은 통과한다 — 이 관문은 끼운 뒤의 메시를 처음 값과 따로 다시 잰다(패치 사이 · 번호 맞추기 · 입력부터
어긋난 덱). 값은 사면체 수에 선형이다(185696 사면체 덱 0.16 초 · 메모리 +16 MB).
★**지운 사면체를 가리키는 카드는 [WARN] 목록으로 알린다**(2026-12-05 · δ8b · 사용자 결정 H3 (가) · 회귀 `test_removed_elem_refs.py` H-1).
산출은 메시만이라 쓰는 법대로 원본 덱의 카드를 옮겨 붙이는데, 정말 바뀐 사면체(위 「안 바뀐 사면체는 번호 그대로」 뒤 — 사라진 번호)를
`*SET_SOLID` · `*DATABASE_HISTORY_SOLID` · `*INITIAL_STRESS_SOLID` 같은 카드가 가리키면 그 카드는 없는 요소를 가리킨다. 이제 주 덱과 인클루드
닫힘을 번호 참조 정본(`parser/IdRefs` — rebind · 이월 적용과 같은 칸 표)으로 보아 블록마다 `[WARN]   · <키워드>(줄 L) N 곳 · 첫 줄 M ·
요소 a, b …` 를 말하고 산출은 쓴다(rc 0). 정본이 칸 뜻을 단정하지 못한 솔리드 블록(`*SET_SOLID_GENERATE` · `_GENERAL` · 이력 `_ID` · 초기
변형률 …)은 블록 수만 말한다. LS-DYNA 는 요소 번호를 족마다 따로 받으므로 같은 번호를 셸 카드(`*SET_SHELL` …)가 가리키면 다른 요소라 세지
않는다. 예전엔 아무 말도 없었다. 요소 죽임 `*DEFINE_ELEMENT_DEATH_SOLID`(맨 · `_TITLE` 의 Card 1 칸 1 = EID)도 2026-12-11 부터 같은 정본이
읽는다(사용자 결정 K5 (가) — `_SET` 은 세트 번호 · 회귀 K-5). `info --strict` 도 2026-12-12 부터 이 정본의 요소 칸이 그 족에 없는 요소를
가리키면 미정의 참조로 센다(§11 · 사용자 결정 K5-i (나)).
★**옵션 변형 블록**(`*ELEMENT_SOLID_ORTHO` · `_DOF` · `_H20` · `*ELEMENT_TSHELL_BETA` · `*ELEMENT_SHELL_COMPOSITE` …)은 2026-12-04(D17 · §3.1 (s))
부터 리더가 메시에 담아 **산출에 그 키워드 · 덧카드째 싣는다**(Card 1 · 절점 카드는 표준 꼴 · 덧카드는 원문). 리메시가 그런 사면체를 새 사면체로
바꾸게 되면(패치에 들었다) 패치의 부모가 모두 같은 키워드 · 덧카드일 때 새 사면체가 그것을 물려받고(2026-12-04 δ7b · §3.1 (s) 표 — 그 전엔 늘
rc 1), 섞였으면 산출을 쓰지 않고 rc 1 이다(글에 「섞여」 — 회귀 `test_tetremesh_inherit.py`). 이 전 판은 그 블록을 싣지 않고 `[WARN]` 한 줄만 냈다(그 요소가
산출에서 빠졌다 · 2026-11-21). 리더가 아직 읽지 않는 격자 변형(모르는 옵션 · COMPOSITE 를 쌓은 꼴)은 예전처럼 쓴 뒤 `[WARN]` 으로 키워드마다 블록
수와 데이터 줄 수를 찍고 산출에 싣지 않는다. 빔 · 질량 같은 격자 밖 요소 · `*PART` · `*SECTION_*` · `*MAT_*` 같은 메시 밖 카드는 지금도 **경고
없이** 없다(원본 덱에서 옮겨 붙인다 · 회귀 `test_writer_width_shells.py` T-8 · `test_variant_elements.py` F-2).

★**패치 · TetGen 백엔드(2026-12-04 · B18)** — 회귀 `test_tetremesh_patches.py`.
- **패치는 서로 요소를 나눠 갖지 않는다.** 뒤 패치의 고리는 앞 패치가 가진 요소로 넓히지 않는다. 예전엔 두 패치가 같은 요소를 갖고 둘 다
  그 자리를 다시 채웠다 — 흔든 tetramesh 덱(28413 사면체 · 부피 521.6)이 `node` 고리로 부피 766.2 · 셋 넘는 사면체가 나눠 쓴 면 24522,
  `face` 고리로 543.7 · 5316 이 되어 rc 0 으로 나갔다(두 백엔드 모두). 이제 부피 그대로 · 그런 면 0.
- **`ring_mode: node` 패치는 경계를 닫힌 다양체로 고친다.** 꼭짓점으로 넓힌 패치는 겉면이 모서리 · 꼭짓점에서 꼬집힌다(두 사면체 무리가
  꼭짓점 하나 · 모서리 하나로만 닿는다). 꼬집힌 자리마다 그 모서리를 두른 · 그 꼭짓점의 사면체를 같은 파트의 아직 아무 패치에도 들지
  않은 TET4 로 채우고, 채울 것이 없으면(앞 패치 · 다른 파트가 둘렀다) 그 자리의 씨앗(나쁜 무리)이 아닌 사면체를 덜어내며 다시 본다
  (여덟 번까지). 화면의 `non-manifold patch boundaries (node ring): repaired N, left M` 이 센다 — 못 고친 패치는 그대로 돌린다.
  고치지 않은 꼬집힌 경계를 TetGen 은 「성공」 으로 메시하면서 한 면을 셋 넘는 사면체가 나눠 쓰게 냈다(바둑판 파트 상자 — 부피 216 → 221).
- **TetGen 실패는 그 패치만의 실패다.** TetGen 1.6.0 은 경계가 자기 교차하면(`boundary self-intersection`) 던지기 전에 반쯤 지은 메시를
  내놓는데 그 면 출력이 잡은 배열 너머를 써 힙을 망가뜨렸다(ASan heap-buffer-overflow — `outsubfaces`) — `node` + tetgen 이 SIGABRT ·
  SIGSEGV 로 죽은 까닭이다. 같은 길이 작업 폴더에 `tetgen-tmpfile_skipped.node` · `.face` 를 남겼다. 이제 면 · 모서리 출력을 끈다(`F` — 쓰는
  것은 점과 사면체뿐) — 그 패치는 `[patch fail] … code=3` 으로 적히고(`fallback` 이 있으면 그쪽이 받는다) 실행은 이어진다.
  자기 교차는 엉킨 덱(뒤집힌 사면체)이나 **틈 난 덱**에서 난다 — 2026-12-04 전 `generate` 의 `*_flat_tet.k`(저장소 `wd_flat_tet.k` ·
  `arc30_flat_tet.k` …)는 칸마다 같은 다섯 사면체 나눔이라 이웃 칸이 같은 사각 면을 다른 대각선으로 나눴다(맞물리지 않았다 — 이제 칸마다
  방향을 번갈아 맞물린다 · [§8](#8-generate--generate-var--메시-생성)). `face` 고리는 그 틈을 건너지 못해
  한 칸에 머물고, `node` 고리는 건너서 엇갈린 두 삼각형을 함께 경계로 넘겼다.
  ★TetGen 이 **죽는** 패치도 그 패치만의 실패다(2026-12-05 · δ8b K4 · 회귀 P-12). 스스로 엇갈린 겉면에서 TetGen 1.6.0 은 예외를 던지지 않고
  잘못된 메모리를 읽어 프로세스째 죽었다 — `/data` 의 강체 공 메시 덱 넷(칸마다 같은 방향 다섯 사면체 · 꼭짓점이 안으로 접힌 공)을 `node`
  고리로 돌리면 SIGSEGV(rc 139 · 산출 · 화면 글 없음 · 죽는 자리 `create_a_shorter_edge`). 이제 리눅스 · 유닉스 빌드는 TetGen 을 패치마다
  자식 프로세스에서 돌려 죽은 패치를 `[patch fail] … tetrahedralize() crashed in its own process (signal 11 — Segmentation fault)` 로 세고
  이어 간다(`fallback` 이 있으면 그쪽이 받는다 · 자식은 코어 덤프를 남기지 않는다). 자식을 띄우는 값은 패치마다 약 0.6 ms 다(3750 패치 덱
  0.31 → 2.57 초). 윈도 빌드는 같은 프로세스에서 돌린다(격리 없음 — 예전과 같다). 시간 상한은 없다(멈추는 덱은 아직 못 봤다).
- **TetGen 이 안 쓴 입력 점도 번호를 지킨다**(`J`). 예전엔 TetGen 이 쓰지 않은 점(엉킨 경계 밖으로 나간 안쪽 절점)을 버리며 뒤 점의 번호를
  당겨, 출력 i 번 점을 입력 i 번 절점으로 읽은 쪽이 남의 좌표를 절점에 쓰고 새 사면체를 엉뚱한 절점에 이었다(뒤집힌 사면체 · rc 0).
  점이 입력보다 적게 나오면 그 패치를 쓰지 않는다.
- **tetgen 은 경계 절점을 늘 그 자리에 둔다**(`-Y`) — `patch.surface_move_tolerance` 를 주어도 평면 위 경계 절점이 움직이지 않는다
  (2026-12-04 잼: 0 과 0.1 의 산출이 같다 · 묶어 둔다).
- **`tetgen.min_dihedral_deg` 를 TetGen 에 넘긴다**(`-q<quality_ratio>/<min_dihedral_deg>` · 2026-12-04 δ7b · 사용자 결정 「열셋 모두 고친다」).
  예전엔 읽기만 하고 `-q<비>` 만 넘겨 TetGen 이 제 기본값 3.5° 를 썼다 — 0 과 18 의 산출이 같았다. 이제 기본 10° 가 닿는다(흔든 Kuhn 6³ ·
  `node` — 0.2 밑 사면체 158 → 141 · 최소 이면각 10° 밑 26 → 20). 0 이면 이면각 제한 없음 · 음수는 0 으로 읽는다. 경계 절점을 묶어 두므로(`-Y`)
  경계에 닿은 얇은 사면체는 남는다(회귀 P-8).
- **TetGen 을 넣지 않은 빌드**(`KOOREMAPPER_BUILD_TETGEN=OFF` — 개발용 호스트 빌드 등)에서 `backend: tetgen` 은 경고 한 줄
  `[WARN] 이 빌드에는 TetGen 이 없다 — localimprove 로 돈다(…)` 뒤 `localimprove` 로 돈다 — 산출은 `backend: localimprove` 와 같다
  (2026-12-04 · 사용자 결정 「localimprove 로 경고 뒤 전환」 · 회귀 T-1). 예전엔 패치마다 `TetGenRemesher not built` 로 실패하고 rc 0 ·
  산출은 입력 그대로였다. `iterate:` 의 TetGen 단계는 지금도 그 빌드에서 패치마다 실패로 적고 다음 단계(매끄럽게 하기 · 뒤집기)가 받는다.

★**TetGen 산출은 패치 쪽만 끼운다 · 끼우기 전에 패치마다 잰다(2026-12-05 · δ8b · 사용자 결정 「고친다」 · H1 (가))** — 회귀
`test_tetremesh_patches.py` P-9 ~ P-11 · 단위 `test_TetCheck.cpp`.
- **TetGen 은 패치 겉면 삼각형이 두른 곳을 모두 채운다** — 패치가 덮지 않은 곳(패치가 감싼 다른 파트 · 패치에 안 든 요소 · 엉킨 패치의
  겉면이 다시 두른 틈)까지 채운 사면체가 밖의 요소와 겹쳐 rc 0 으로 나갔다. 건강한 덱에서도 그랬다 — 흔들지 않은 Kuhn 6³ 의 가운데 2×2×2 칸이
  다른 파트(개재물)이고 PID 1 이 한 패치가 되면 사면체 1296 → 1339 · 부피 216 → 224 · 셋 넘게 쓰인 면 84 였다. 이제 산출 사면체를 패치 겉면이
  아닌 면으로 이어진 영역으로 묶고 겉면 삼각형의 **원래 감김**(패치 사면체가 준 차례 — 바깥을 본다)으로 영역마다 어느 쪽인지 가려 패치 쪽만
  남긴다(`[patch ok] TetGen: … dropped N tets across the patch boundary`). 구멍 점 · 영역 표지는 TetGen 에 넘기지 않는다 — 엉킨 패치에서는
  「빈 곳 안의 한 점」 을 믿을 수 없다.
- **끼우기 전에 패치마다 잰다**(두 백엔드 · `fallback` 이 받은 산출도) — ① 부호 부피 합이 패치와 같다(상대 1e-7 · 기준 크기는 패치의 Σ|V|
  — 부호 합이 0 에 가까운 엉킨 패치에서도 선다) ② 한 면을 셋 넘는 사면체가 쓰지 않는다 ③ 산출의 겉면(한 번 쓰인 면)이 패치 겉면과 같다
  ④ 새로 지은 안쪽 면이 패치 밖 솔리드가 이미 쓰는 면과 같지 않다. 어긋나면 그 패치를 끼우지 않고 실패한 패치로 센다 —
  `[patch fail] … the result does not fill the patch as it was (signed volume <앞> -> <뒤>, faces used by more than two tets <n>, patch skin +<더해진> -<빠진>, faces shared with solids outside the patch <m>) — patch not used`
  (`fallback` 이 있으면 그쪽이 받는다 · 없으면 그 패치는 입력 그대로 남고 화면의 `Patches failed` 가 센다). localimprove 산출은 말뭉치의
  패치 30684 개(사면체 덱 154 × 두 고리)에서 하나도 막히지 않았다.
- **TetGen 이 원리로 못 채우는 패치도 같은 길이다**(사용자 결정 H1 (가) — 그 패치는 손대지 않고 실패한 패치로 세며 `fallback` 을 건
  실행은 그 백엔드로 넘긴다). 뒤집힌 사면체뿐인 패치는 겉면이 두른 곳(TetGen 은 양의 부피로만 채운다)이 패치의 건너편이다 —
  `nothing lies on the patch side of its boundary`. 겉면이 스스로 엇갈려 안팎을 가르지 못하면 `the patch boundary does not separate inside
  from outside`. 엉킨 덱에서 TetGen 이 새로 지은 안쪽 면이 패치 밖 사면체 둘이 이미 쓰는 면과 같으면(TetGen 에 「이 면을 짓지 말라」 를
  넘길 길이 없다) ④ 로 걸린다. 글에는 TetGen 이 낸 그대로의 산출을 잰 값을 싣는다. 말뭉치(2026-12-05 · 저장소 · /data 의 사면체 덱 154)에서
  그런 패치가 난 덱은 입력에 이미 뒤집힌 사면체가 있는 일곱뿐이었다(`node` 고리 패치 9615 가운데 43 · `face` 20805 가운데 163).
  `fallback: localimprove` 를 걸면 그 패치들도 고쳐진다(아래 표의 가운데 열).

잰 표(2026-12-05 다시 잼 · tetgen · 최소 이면각 기본 10° · 산출의 최소 척도 야코비안 / 0.2 밑 사면체 / 뒤집힌 수 / 셋 넘게 쓰인 면 — 열 경우
모두 부호 부피 · 패치 겉면이 입력 그대로다). 2026-12-04 판은 안쪽만 흔든 Kuhn 6³ 의 `face`(216 → 216.704 · 셋 넘게 쓰인 면 15)와 겉면까지 흔든
tetramesh(`node` 523.554 → 523.579 · 둘, `face` 둘)에서 TetGen 이 패치 밖과 겹쳤다. 남은 뒤집힌 사면체는 TetGen 이 실패한 패치(자기 교차 ·
원리로 못 채움)의 것이다 — 가운데 열은 같은 실행에 `fallback: localimprove` 를 건 것이다.

| 덱(사면체 · 입력 최소 야코비안) | `node` | `face` | `fallback: localimprove` 의 `node` · `face` |
|---|---|---|---|
| Kuhn 상자 6³ 안쪽만 흔듦(1296 · −0.068) | 0.0275 / 141 / 0 / 0 | −0.0676 / 331 / 7 / 0 | 0.0275 / 141 / 0 / 0 · 0.0148 / 264 / 0 / 0 |
| Kuhn 상자 10×5×4 안쪽만 흔듦(1200 · −0.017) | 0.0142 / 149 / 0 / 0 | −0.0167 / 258 / 2 / 0 | 0.0142 / 149 / 0 / 0 · −0.0138 / 242 / 1 / 0 |
| Kuhn 상자 8×8×3 안쪽만 흔듦(1152 · −0.086) | 0.0133 / 146 / 0 / 0 | 0.0102 / 189 / 0 / 0 | 0.0133 / 146 / 0 / 0 · 0.0102 / 189 / 0 / 0 |
| tetramesh 안쪽만 흔듦(28413 · −0.095) | −0.0067 / 2782 / 1 / 0 | −0.0072 / 2286 / 2 / 0 | −0.0067 / 2768 / 1 / 0 · −0.0072 / 2286 / 2 / 0 |
| tetramesh 겉면까지 흔듦(28413 · −0.208) | −0.1352 / 6512 / 26 / 0 | −0.2082 / 6612 / 30 / 0 | −0.1352 / 6482 / 16 / 0 · −0.2082 / 6619 / 25 / 0 |

★**localimprove 고침(2026-12-04 · δ7b · 사용자 결정 「localimprove 고친다」)** — 회귀 `test_tetremesh_localimprove.py`.
- **이 전 판은 망가진 메시를 rc 0 으로 냈다.** 안쪽만 흔든 Kuhn 6³ 상자(사면체 1296 · 부피 216)를 `face` 고리로 돌리면 사면체 32597 · 부피
  275.16 · 셋 넘는 사면체가 나눠 쓴 면 3033 · 패치 겉면 삼각형 27 이 덮이고 최소 척도 야코비안 ≈0 이었다(`node` 고리 · 다른 덱도 같은 꼴 —
  흔든 tetramesh 는 사면체 28413 → 236652). 까닭 셋.
  ① 2-3 뒤집기의 「맞나」 검사가 비어 있었다 — 새 사면체 셋을 하나씩 「부피가 음이면 두 절점을 바꿔」 양으로 만든 뒤 양인지 봤다. 볼록하지
  않은 쌍뿔에서 서로 겹치는 셋을 받아 부피가 늘고 면을 셋 넘는 사면체가 나눠 썼다(나눔을 끄고도 216 → 222.27).
  ② 나눔(중심점 넣기)은 쓸수록 나빠진다 — 자식 넷 가운데 둘이 부모의 가장 긴 모서리를 부피 1/4 로 가져 척도 야코비안이 부모의 1/4 이다(정사면체도
  0.25). 목표 밑 사면체를 바깥 반복마다 나눠 수가 네 배씩 늘고 최소값은 네 배씩 줄었다.
  ③ 매끄럽게 하기는 옮긴 뒤 이웃 사면체가 하나라도 뒤집혀 있으면 받지 않았다 — 한 번에 다 풀리지 않는 엉킴을 못 풀었고, 뒤집히지만 않으면
  품질이 떨어지는 이동도 받았다.
- **이제 모든 연산은 그 연산이 건드리는 사면체들의 최소 척도 야코비안이 오를 때만 받는다.** 매끄럽게 하기(자유 절점을 한 걸음 · 반 · 1/4 로) ·
  뒤집기(패치 안쪽 면의 2-3 · 안쪽 모서리를 꼭 세 사면체가 두를 때의 3-2) · 나눔(`allow_subdivide` — 목표 밑 사면체의 패치 안쪽 모서리를 긴
  것부터 가운데에서 갈라 둘레 사면체마다 둘로, 새 절점을 매끄럽게 한 뒤). 뒤집기 · 나눔이 짓는 사면체는 덱의 방향(절점 차례)을 이어받고 모두
  양의 부피여야 받는다 — 부호 부피 합이 그대로이고 겹침이 없다. 나눔은 둘레에 뒤집힌 사면체가 없으면 목표(`quality.min_jacobian`) 밑 사면체
  수도 늘지 않을 때만 받는다(뒤집힌 것을 푸는 나눔은 수가 늘어도 받는다 · 목표를 높게 주면 덜 나눈다).
- **패치 겉면(경계 삼각형)은 어떤 연산도 바꾸지 않는다** — 겉면 절점은 그 자리(`surface_move_tolerance` 를 주면 닿은 겉면 삼각형의 법선이
  `surface_flatness_deg` 안인 절점만 평균 법선의 접평면 안에서 · 정확히 평평한 겉면에서는 부피가 그대로다. 「5° 안」 의 굽은 겉면에서는 그 이동이
  겉면이 두른 부피를 바꾼다 — 그런 패치는 패치마다 검증 ① 에 걸려 겉면 절점을 묶고 한 번 다시 돌린 결과를 끼운다(2026-12-05 · 사용자 결정
  F4 (나) · 화면의 `Patches re-run pinned: N` · 그 패치의 `[patch ok]` 줄에 「re-run with the surface nodes pinned」 · 회귀 `test_tetremesh_gate.py`
  S-1 · S-2 — 그 전엔 부피가 달라진 채 나갔다 · 겉면까지 살짝 흔든 tetramesh 의 node 고리 −0.0015). 그 옵션은 평평한 겉면에서만 듣고 실패한
  패치는 늘지 않는다) · 뒤집기 ·
  나눔은 패치 안쪽 면 · 모서리에서만. 이웃과 방향이 맞물리지 않는 사면체(절점 차례가 뒤집힌 덱)와 그 절점은 건드리지 않는다(그대로 뒤집힌
  채 남는다). 패치 밖 요소가 이미 쓰는 모서리는 다시 짓지 않는다 — 엉킨 덱(겉면까지 흔든 tetramesh)에서 같은 네 절점의 사면체가 방향만 반대로
  둘 생겨 셋 넘게 쓰인 면 2 가 났다(TetGen 백엔드는 2026-12-05 부터 그런 산출을 패치마다 검증 ④ 로 막아 실패한 패치로 돌린다 — 위 글).
- 패치의 네 절점이 모두 겉면이고 어떤 뒤집기 · 나눔으로도 나아지지 않는 사면체는 그대로 남는다(겉면까지 흔든 덱의 겉면 얇은 사면체 —
  아래 표의 −0.2082). 그런 패치는 `tetgen` 도 못 고친다.

잰 표(2026-12-04 · localimprove · 산출의 사면체 수 / 최소 척도 야코비안 / 0.2 밑 사면체 / 뒤집힌 수 / 셋 넘게 쓰인 면). 부피(부호 합)와 패치
겉면은 다섯 덱 모두 입력 그대로다. 고치기 전(같은 덱 · 같은 순서)은 사면체 3370 · 32597 / 12167 · 32667 / 10404 · 26242 / 189531 · 236652 /
634922 · 680360, 셋 넘게 쓰인 면 198 · 3033 / 1049 · 3026 / 897 · 2417 / 16014 · 20555 / 60025 · 64337, 부피 216 → 218.2 · 275.2 처럼 늘었다.

| 덱(사면체 · 입력 최소 야코비안 · 0.2 밑 · 뒤집힌 수) | `node` | `face` |
|---|---|---|
| Kuhn 상자 6³ 안쪽만 흔듦(1296 · −0.068 · 340 · 10) | 1296 / 0.1048 / 18 / 0 / 0 | 1336 / 0.0167 / 268 / 0 / 0 |
| Kuhn 상자 10×5×4 안쪽만 흔듦(1200 · −0.017 · 323 · 2) | 1206 / 0.0547 / 92 / 0 / 0 | 1226 / −0.0138 / 275 / 1 / 0 |
| Kuhn 상자 8×8×3 안쪽만 흔듦(1152 · −0.086 · 304 · 7) | 1152 / 0.0469 / 72 / 0 / 0 | 1195 / 0.0114 / 207 / 0 / 0 |
| tetramesh 안쪽만 흔듦(28413 · −0.095 · 2143 · 7) | 28757 / −0.0067 / 1400 / 1 / 0 | 28938 / −0.0072 / 1993 / 2 / 0 |
| tetramesh 겉면까지 흔듦(28413 · −0.208 · 6119 · 126) | 29862 / −0.1352 / 5327 / 17 / 0 | 29538 / −0.2082 / 6006 / 26 / 0 |

> **인클루드 절점(2026-12-19 · 12차 RD C2 (가) · 2026-12-20 사용자 결정 「제 키를 먼저 + strip」)**: 이 op 은 주 덱의 `*NODE` · `*ELEMENT` 만 다시
> 씁니다. 펼치지 않은 덱의 요소가 인클루드에 정의된 절점을 가리키면 shellmap(§5)과 같은 틀의 글 `` tetremesh: 절점 N 개가 인클루드 「f」 안에
> 정의돼 있다(첫째 절점 …) — 주 덱의 *NODE · *ELEMENT 만 다시 쓰므로 그 절점을 싣지 못한다 · 이 op 의 flatten_includes: true 로 펼치거나 strip 의
> flatten_includes: true 로 펼친 한 파일을 주십시오 `` 와 종료 코드 1 입니다(같은 실행의 [WARN] 「같이 고치려면 `flatten_includes: true`」 와 한 길).
> 주 덱과 인클루드에 겹친 번호면 §39 의 겹친 번호 글입니다. 예전엔 그 절점을 산출에 싣지 않아 없는 절점을 가리키는 요소가 든 덱이 종료 코드 0 으로
> 나갔습니다.

★**새 절점과 원본 카드**(2026-12-19 · 사용자 결정 A4) — 산출은 메시만이라 원본 카드를 옮겨 붙입니다. `backend: tetgen` 이 새 절점을 지었고 대상 파트의
절점이 원본 덱의 목록 세트 · IV · SPC 줄에 있으면 `[WARN] tetremesh tetgen: 새 형상의 새 절점 N 개는 … 넣지 않았다 — …` 한 줄을 냅니다(N 은 나눔 절점을
뺀 수). 원본 카드는 리더가 읽은 덱(`flatten_includes` 면 펼친 덱 — 지운 사면체 목록과 같다)에서 셉니다. 회귀 `test_new_node_refs.py` K-13.

★**나눔 절점과 원본 카드**(2026-12-19 · 사용자 결정 A3-2) — localimprove 의 나눔 절점(긴 안쪽 모서리의 가운데 · 부모 = 모서리 두 끝)은 K23 규칙(§39
「새 절점의 부모 절점 규칙」)으로 **셈만** 하고, 원본 카드를 옮겨 붙일 때 더할 것을 지운 사면체 목록과 같은 꼴의 `[WARN]` 목록으로 말합니다 — 산출은 그대로
메시만입니다.

```
[WARN] tetremesh localimprove: 나눔 절점 1 개는 산출이 메시만이라 원본 덱의 세트 · 절점 줄에 넣지 않았다 — 원본 카드를 옮겨 붙일 때 부모 절점 규칙(모서리 두 끝)으로 더할 것(사용자 결정 A3-2)
[WARN]   · 목록 절점 세트 SID 8 — 새 절점 1 개
[WARN]   · *INITIAL_VELOCITY_NODE — 줄 1 개(두 끝 값의 가운데)
[WARN]   · *BOUNDARY_SPC_NODE — 줄 1 개(두 끝이 함께 막은 자유도)
[WARN]   · 절점 세트 SID 9 는 *LOAD_NODE_SET 이 쓴다 — 부모가 모두 든 새 절점 1 개를 넣지 않았다(넣으면 총 힘이 커진다 · 세트는 그대로)
```

나눔 절점의 부모가 앞서 나눈 절점이면 지은 차례대로 셉니다. 더할 것도 경고도 없으면 말이 없습니다. 이 전 판은 나눔 절점에 대해 아무 말이 없었습니다
(종료 코드 0). 회귀 `test_new_node_refs.py` K-15.

---

### 43.9 merge — 적층 파트 균질화 병합

**용도**: 적층된 여러 파트(PID)를 하나의 균질화(homogenized) 재료 레이어로 병합한다.

**호출형태**: yaml-config op.

```bash
KooRemapper merge <config.yaml>
```

> ★**쓰이는 절점**(2026-12-04 · 사용자 결정 「COMPOSITE 를 아는 걸음 전부」) — 합친 뒤 지우는 「고아」 절점에서 셸 · 두께 셸 · COMPOSITE ·
> 보 … 요소와 2차 솔리드의 중간절점이 쓰는 절점을 뺍니다(격자 족은 정본 걸음 · 격자 밖은 격자 밖 걸음 · 줄 수를 모르는 블록은 그 줄의 정수를
> 다 남긴다). 이 전 판은 솔리드 코너만 세어 그 절점을 지워, 그 요소가 없는 절점을 가리키는 덱을 종료 코드 0 으로 냈습니다. 회귀
> `test_composite_walkers.py` C-2. ★지우는 것은 **합치며 지운 요소가 쓰던 절점**뿐입니다(2026-12-22 고침) — 합치는 파트와
> 무관한 낱 절점(하중 점 · 센서 · 볼트 축 절점)은 그대로 남습니다. 남는 보 · 이산 · 안전띠 요소가 그 절점을 쓰면 **단독 merge 는 절점을 남기고**(rc 0),
> **assemble 의 merge 는 절점을 지운 뒤 그 요소 줄을 적고 rc 1** 입니다 — 이 셋에서는 두 길의 답이 다릅니다. 이 전의 단독 merge 는 요소가 쓰지 않는 절점을 모두 지워, 그 절점을 가리키던 카드가
> 없는 절점을 물었습니다. 회귀 `test_node_line_cards.py` I.
>
> ★**새 SECID**(2026-12-04 · F3) — 합친 층의 `*SECTION_SOLID` 번호는 덱의 모든 섹션(`*SECTION_*` — `_TITLE` 은 묶음마다 제목 줄을 건너 · 한
> 블록에 쌓인 묶음 · 셸 · 보 · 두께 셸 섹션까지)의 가장 큰 SECID 다음입니다(정본 섹션 훑기 — 번호 커서 · 이월 적용과 같은 가르기). 이 전 판은 맨
> `*SECTION_SOLID` 의 첫 데이터 줄만 세어 `*SECTION_SOLID_TITLE` 의 번호를 몰랐고(제목 줄을 SECID 로 읽었다) 셸 · 보 섹션도 세지 않아, 새 섹션이
> 그 번호를 다시 받은 덱(SECID 겹침 — `info --strict` 의 망가진 카드)을 종료 코드 0 으로 냈습니다. 회귀 `test_merge_secid_title.py`.
>
> ★**카드 꼴**(2026-12-22 고침) — `*PART` · `*MAT_*` · `*NODE` 를 콤마 자유 형식 · 키워드 끝 `+`(20 칸) `-` `%`(10 칸) · LONG 덱에서도 그 블록의
> 칸대로 읽고, 한 `*PART` 블록에 쌓은 파트와 빈 제목 줄도 셉니다(`*NODE` 는 덱 리더와 같이 앞 네 칸이 저마다 수면 그대로, 좌표가 붙은 줄이면
> 칸 폭대로). 죽은 PID 는 그 카드의 꼴대로 칸 하나만 바꿉니다(restack 도 같다). 이 전 판은 콤마로
> 적은 덱에서 재질을 못 읽어 E 0 · 새 PID 1 인 파트를 냈고, `-` 블록에는 새 번호를 옆 칸까지 20 칸으로 덮었으며 콤마 카드의 뒤 칸을 지웠습니다(종료
> 코드 0). 번호가 아닌 구성원(`&이름`)이 있는 `*SET_PART_LIST` 는 다시 쓰지 않고 `left` 로 적습니다. 합칠 파트의 `*PART` 카드나 재질을 못 읽으면 합치지
> 않고 rc 1 입니다(assemble 의 merge 도 — 예전엔 경고 한 줄 · rc 0). 회귀 `test_merge_card_width.py`.
>
> ★**합칠 수 있는 요소**(2026-12-23 고침) — 쌓는 방향으로 마주 보는 두 면이 있는 요소만 기둥이 됩니다. 육면체 · 두께 셸과 그 방향으로 선
> 쐐기입니다. 목록에 든 파트에 사면체 · 피라미드 · 누운 쐐기 · 셸이 하나라도 있으면 합치지 않고 rc 1 이고, 그 요소의 수 · 파트 · 번호를
> 적습니다. 이 전 판은 그 요소도 그대로 이어 뒤집힌 육면체를 냈고(사면체 두 파트를 합친 덱에서 1588 요소 가운데 484 개가 음수 부피), 단독 merge 는
> 두께 셸 파트를 말없이 뺐습니다. 이제 단독 merge 도 assemble 처럼 두께 셸을 육면체로 합칩니다. 두께 셸의 번호가 솔리드에도 있으면 단독 merge 는
> rc 1 입니다. 목록에 요소가 없는 파트가 섞이면 경고 한 줄이고 나머지는 합칩니다.
> 회귀 `test_merge_shapes.py`.
>
> ★**묶음과 새 번호**(2026-12-23 고침) — `merge` 목록의 대시 하나가 묶음 하나입니다. 그 묶음의 키(`pids` · `name` · `layers`)는 어떤 차례로 적어도
> 같고, 대시만 있는 줄 다음에 키를 적어도 됩니다. `pids` 가 없는 묶음은 몇째 묶음인지 말하고 rc 1 입니다. 이 전의 단독 merge 는 `- pids:` 로 시작한
> 줄만 새 묶음으로 보아, `name` 을 먼저 적은 묶음 둘을 하나로 합치고 `pids` 가 없는 묶음은 말없이 버렸습니다(rc 0). 회귀 `test_merge_group_forms.py`.
> 한 PID 를 두 묶음에 적으면 rc 1 이고 산출을 쓰지 않습니다. 이 전 판은 두 묶음이 저마다 합쳐 같은 자리에
> 겹친 두 파트를 냈습니다(rc 0). 새 요소 · 파트 · 섹션 · 재질 번호는 덱의 모든 요소 족 · `*PART` 없이 요소만 쓰는 PID · 모든 재질 · 인클루드까지 본
> 가장 큰 번호 다음입니다. 이 전의 단독 merge 는 솔리드와 주 덱의 카드만 보아 셸 · 보 · 인클루드의 요소와 같은 번호를 냈습니다(rc 0). 회귀
> `test_merge_ids_volume.py`.
>
> ★**옵션이 붙은 파트**(2026-12-26 고침) — 합칠 목록에 옵션이 붙은 카드의 파트(`*PART_CONTACT` · `*PART_INERTIA` …)나 층 파트가 있으면 단독 merge 도 assemble 과 같은
> 글로 rc 1 입니다. 이 전의 단독 merge 는 `*PART_CONTACT` 파트를 「*PART 카드가 이 덱에 없다」 고 했고, `*PART_INERTIA` 파트는 합쳐 그 카드에 박아 둔 질량을 말없이 잃었습니다(rc 0).
> 「2 1」 처럼 번호로 읽히는 파트 제목도 제목으로 읽습니다 — 이 전 판은 그 줄을 파트 카드로 세어 합치지 못했습니다(rc 1). 회귀 `test_part_card_places.py` M.
> 번호나 MID 를 `&변수` · `<식>` 으로 적은 `*PART` 는 합치지 않습니다. 그 칸을 말하고 rc 1 입니다(2026-12-28 — 이 전 판은 「이 덱에 없다 · `flatten_includes: true`」 를 까닭으로 댔습니다). 회귀
> `test_part_card_parameter.py`.
>
> ★**2차 솔리드**(2026-12-23 고침) — 합칠 파트에 20 절점(과 27 · 64 절점) 육면체가 있으면 단독 · assemble 모두 rc 1 이고, 그 파트와 요소 번호를 적으며
> 먼저 `elform` 으로 1차로 내리라고 말합니다. merge 는 모서리 절점만으로 1차 육면체를 짓기 때문입니다. 이 전 판은 `*ELEMENT_SOLID_H20` 으로 적은 덱만
> 거절하고, 옛 꼴(옵션 없는 세 줄 카드 · ELFORM 23)과 같은 실행에서 hex20 을 먼저 건 것은 1차 하나로 합쳤습니다(rc 0). 합치지 않는 이웃이 20 절점인 것은
> 두 꼴 모두 됩니다. `elform` 으로 내린 뒤의 merge 는 한 번에 하든 두 걸음으로 하든 같습니다. 회귀 `test_merge_second_order.py`.
>
> ★**부피**(2026-12-23 고침) — 재질은 원본 요소의 **부피**로 섞습니다. 이 전 판은 요소 수로 섞어, 두께 1 : 9 의 두 층을 반반으로 쳤습니다(강성과
> 질량이 함께 틀린다 · rc 0). 층의 요소 부피가 같은 덱은 값이 그대로입니다. 또 합친 요소의 부피가 원본의 몇 % 인지 한 줄로 적고, 2 % 넘게 다르면
> `[WARN]` 을 냅니다. 기둥은 맨 아래 면과 맨 위 면만 곧게 이으므로 휘거나 가운데가 부푼 기둥은 부피가 달라지고, 밀도는 원본 부피로 섞으므로 질량도
> 그 비율만큼 틀립니다. `layers` 를 늘리거나 `direction` 을 바꾸면 줄어듭니다.
>
> ★**위 면의 짝**(2026-12-23 고침) — 아래 면과 위 면의 절점은 요소의 모서리를 따라 올라가 짝짓습니다. 이 전 판은 쌓는 방향에서 본 자리가 가까운
> 절점과 짝지어, 기둥이 반 칸 넘게 기울거나 휘면 꼬인 육면체를 rc 0 으로 냈습니다. 그렇게 이어도 야코비안이 0 이하인 기둥(심하게 접힌 기둥)이
> 있으면 rc 1 이고 덱을 쓰지 않습니다. 부모 요소가 이미 꼬여 있던 기둥은 막지 않습니다. 회귀 `test_merge_shapes.py`.
>
> ★**합치지 않는 20 절점 이웃**(2026-12-23 고침) — 합칠 목록 밖에 20 절점 육면체 파트(ELFORM 23 · 옵션 없는 `*ELEMENT_SOLID` 의 세 줄 카드)가 있어도
> 그 카드를 바르게 읽고 줄 그대로 둡니다. 이 전의 단독 merge 는 그 셋째 줄을 새 요소로 읽어 화면의 「Elements」 수가 불었고, 그 줄의 첫 절점과
> 번호가 같은 진짜 요소를 놓쳐 덜 합치거나, 지울 때 20 절점 카드의 셋째 줄까지 지워 읽을 수 없는 덱을 냈습니다(rc 0). 회귀
> `test_merge_quadratic_neighbor.py`.
>
> ★**강체 재질**(2026-12-26) — 합칠 파트의 재질이 `*MAT_RIGID`(020) · `*MAT_RIGID_DISCRETE` 면 `[WARN]` 으로 그 PID 와 재질을 말합니다. 합친 파트는 탄성 재질이라 강체가
> 사라지고, 섞은 E 에는 접촉 강성에만 쓰던 그 카드의 E 가 듭니다. 강체로 두려면 그 파트를 빼고 합칩니다. 산출과 종료 코드는 예전 그대로입니다. 회귀 `test_merge_rigid.py`.
>
> ★**변환 옵션 파트의 섹션**(2026-12-26 고침) — 같은 변환 옵션(`_H8TOH20` · `_H8TOH27` · `_H8TOH64`)의 파트끼리 합치면 합친 요소도 그 옵션을 받고, 새 섹션의 ELFORM 은 그 옵션이
> 요구하는 23 · 24 · 29 입니다. 이 전 판은 1 을 적었습니다(종료 코드 0). 회귀 `test_chain_element_state.py` K-5.

```yaml
model: three_layer.k
output: merged_output.k
direction: z
method: vrh        # voigt | reuss | vrh (Voigt-Reuss-Hill 평균)
pid_refs: strict   # strict(기본) | warn
merge:
  - pids: [1, 2, 3]
    name: "Homogenized_Stack"
```
**표 43-8. merge 주요 config 키 — 병합 대상 파트 목록과 균질화 방식.**


| 키 | 설명 | 기본값 |
|---|---|---|
| `model` / `output` | 입출력 K파일 | — |
| `direction` | 적층 방향 — `x` / `y` / `z` (그 밖의 값은 rc=1) | `z` |
| `method` | `voigt` / `reuss` / `vrh` | `vrh` |
| `merge[]` | 병합 그룹(`pids` 합칠 리스트 + `name` 결과 파트 이름) | — |
| `pid_refs` | 빈 파트를 가리키는 자리를 못 옮겼을 때의 종료 코드 — **`strict` / `warn` 만**. `strict` 는 rc=1(덱은 쓴다), `warn` 은 같은 보고 + rc=0 | `strict` |
| `strict_no_write` | `true` 면 `strict` 에서 못 옮긴 자리가 남을 때 아무 파일도 쓰지 않고 목록을 콘솔로(명령줄 `--strict-no-write` 와 같다 · 2026-12-03) | `false` |

`assemble` 안에서도 같은 op 를 쓸 수 있다. 다만 **표기가 다르다** — `merge:` 그룹 리스트가 아니라
`pids:` / `name:` 을 op 항목에 바로 적는다(2026-09-18 실행 확인).

```yaml
base_model: three_layer.k
output: asm_merge
operations:
  - type: merge
    pids: [1, 2, 3]
    name: Homogenized_Stack
    direction: z
    method: vrh
    pid_refs: warn
```

`new_pid` 를 적으면 합친 파트가 그 번호를 씁니다. 모델이 이미 쓰는 파트 번호면 종료 코드 1 이고 산출을 쓰지 않습니다(2026-12-28). 합칠 파트의 번호도 안 됩니다 — 그 `*PART` 카드는
덱에 남습니다. 이 전 판은 확인하지 않아 같은 번호의 `*PART` 가 둘인 덱을 냈습니다(종료 코드 0). `new_mid` 도 모델이 이미 쓰는 재질 번호면
종료 코드 1 입니다(이 전 판은 같은 번호의 재질 카드가 둘인 덱을 냈습니다). 회귀 `test_new_part_number_clash.py`.

#### 섞을 수 있는 재질 (2026-12-23 고침)

단독 `merge` 와 `assemble` 의 merge 는 같은 자로 재질을 읽는다.

| 재질 | 섞는 값 |
|---|---|
| 첫 카드에 밀도 · E · 푸아송비가 있는 등방 재질(`*MAT_ELASTIC` · `_PLASTIC_KINEMATIC` · `_PIECEWISE_LINEAR_PLASTICITY` · `_RIGID` …) | 그 칸. 칸의 자리는 내보내기와 같은 재질 표(§54.7)에서 찾는다 |
| `*MAT_GENERAL_VISCOELASTIC`(076) | BULK 와 BETAI 가 0 인 GI 의 합 — 다 풀린 뒤의 E · 푸아송비 |
| `*MAT_VISCOELASTIC`(006) | BULK 와 GI — 다 풀린 뒤의 E · 푸아송비 |

그 밖의 재질(발포 · 허니컴 · 고무 · 유체 …), 0 이하의 E, -1 ~ 0.5 밖의 푸아송비, 수가 아닌 칸은 합치지 않고 rc 1 과 까닭이다(산출 없음). 이 전의
`assemble` 은 모르는 재질의 넷째 칸을 무조건 푸아송비로 읽어, `*MAT_LOW_DENSITY_FOAM` 의 넷째 칸(곡선 번호)이 푸아송비가 된 재질을 종료 코드 0 으로
냈다. 이 전의 단독 merge 는 다섯 재질만 알았고 E 가 0 인 재질을 말없이 뺐다. 열 재질(`*MAT_THERMAL_*` · 번호 이름 `*MAT_T01`~`*MAT_T18`)은
읽지 않는다(`[merge-mat] SKIP` 줄 · 2026-11-08 · 회귀 `test_thermal_mat_ids.py` E). 회귀 `test_merge_materials.py`.

#### 열팽창 계수 (2026-12-23 고침)

`*MAT_ADD_THERMAL_EXPANSION`(Vol_II 2-139)은 자료 카드가 한 장이고 첫 칸이 PID 다. LCID 가 0 이면 계수는 상수이고 그 값이 MULT 다. merge 는 합칠
파트마다의 계수를 부피 몫으로 섞어 합친 파트의 카드 한 장으로 쓰고, 합친 파트들의 카드는 지운다.

$$\alpha = \frac{\sum_i V_i\,\alpha_i}{\sum_i V_i}$$

- 카드가 없는 파트의 계수는 0 이다. `examples/merge/three_layer.k` 는 (1.2e-5 + 0 + 2.3e-5) / 3 = 1.167e-5 다.
- 이 평균은 쌓는 방향의 값이다. 층 안의 방향은 단단한 층 쪽으로 끌려 이 값과 다르다 — 합친 재질이 등방이라 한 값만 담는다.
- LCID 가 다 같은 곡선이면 그 곡선을 두고 배율만 섞는다. 곡선이 갈리거나 곡선과 상수가 섞이면 rc 1, LCID 와 MULT 가 둘 다 0 이거나 비어도, 한 파트에 값이
  다른 카드가 둘이어도 rc 1 이다.
- 합칠 파트의 카드가 인클루드 안에 있으면 rc 1 이다(`flatten_includes: true` 로 펼친다).

이 전의 merge 는 첫 칸에 MID 를, MULT 에 1.0 을, 계수를 매뉴얼에 없는 둘째 줄에 적어 **LS-DYNA 가 계수 1.0(1 도에 100 %)으로 읽는 덱**을 종료 코드 0 으로
냈다. 읽을 때도 그 꼴만 알아, 매뉴얼 꼴로 적은 덱의 계수를 섞지 않았다. 그때 만든 덱을 다시 merge 에 넣으면 알아보고 `[WARN]` 을 낸 뒤 첫 칸을 MID 로,
둘째 줄을 계수로 읽어 섞는다. 합치지 않는 파트의 옛 꼴 카드는 그대로 두니 첫 칸에 PID 를, MULT 에 계수를 적고 둘째 줄을 지워야 한다(합친 파트와 재질을 나눠 쓰면 `left` 로 적는다 — `strict` 면 rc 1).
회귀 `test_merge_materials.py`.

#### merge 도 원 파트를 비운다 — 그 참조를 다룬다 (2026-09-18)

merge 는 합친 파트들을 **요소 0 개인 빈 파트**로 남기고 **새 PID 하나**를 만든다.
그래서 원 PID 를 가리키던 세트·접촉·감쇠·이력은 빈 파트를 가리키게 된다(열팽창 카드는 위 — 섞고 지운다).
이제 도구가 옮길 수 있는 것은 옮기고, **못 옮긴 것이 남으면 rc=1 로 끝낸다(덱은 쓴다).**

restack 과 **같은 코드**로 처리하므로 훑는 세 축(`PID`·`EID`·`NODE`), 등급 다섯 개
(`moved`/`left`/`manual`/`unknown`/`maybe`), 덱 머리의 `$ KOOREMAPPER-PIDREF` 블록,
`pid_refs` 키의 뜻이 모두 같다 — [§12 표 12-3~12-5](#무엇이-자동으로-옮겨지고-무엇이-보고만-되는가) 참조.

(2026-12-21 · 12-22 사용자 결정 「같이 막는다」) 합치며 지운 가운데 절점을 `info --strict` 가 읽는 카드(§11 의 표)가 가리키면 줄을 그대로 두고 `manual` 로
적어 rc=1 이다(`pid_refs: warn` 이면 같은 목록 · rc=0). 이 전 판은 하중 점 · 초기 속도 · 추가 절점 · 규정 운동 · 이력 · `_GENERAL` 세트 · PNODE · 좌표계
절점 · 온도 · 보간 구속 …이 말없이 남고 rc=0 이었다. 이름이 `_ID` · `_BIRTH_DEATH` … 로 갈린 변종 · 조인트(`*CONSTRAINED_JOINT_*`) · 보 · 이산 · 안전띠 요소도 같다(2026-12-22 — restack 과 같은 읽기 ·
단독 merge 는 보 · 이산 · 안전띠 요소가 쓰는 절점을 지우지 않아 매달릴 것이 없다). 읽지 못한 줄은 `[WARN] merge: 절점 칸을 읽지 못한 줄 N(카드 …)` 로 센다(rc 는 그대로). 회귀 `test_node_line_cards.py` G · I.

**restack 과 다른 점은 두 가지다.**

1. **스칼라 PID 칸도 옮긴다.** 새 PID 가 하나뿐이라 칸 하나에 들어간다 —
   `*DAMPING_PART_MASS`/`_STIFFNESS`, `*DATABASE_HISTORY_PART`,
   `*PART_MOVE`, `*BOUNDARY_PRESCRIBED_MOTION_RIGID`, `*DEFORMABLE_TO_RIGID`,
   `*INITIAL_VELOCITY_GENERATION` 의 PID 칸.
   restack 은 칸 하나에 층 N 개를 담을 수 없어 이 칸들을 `manual`(직접 고치세요)로 남긴다.
   `*ELEMENT_MASS`(`_PART` 포함)는 두 op 모두 `manual` 이다 —
   `집중질량을 층에 나눌 수 없습니다 — 직접 배분하세요`.

   > **왜 `*ELEMENT_MASS` 는 merge 에서도 옮기지 않는가 (2026-09-18 실행 확인)**
   > 변형마다 PID 칸 자리가 다르다 — `*ELEMENT_MASS` 는 `EID, 노드 ID, MASS, PID`,
   > `*ELEMENT_MASS_PART` 는 `PID, MASS` 다. 칸을 잘못 짚으면 노드 ID 를 PID 로 덮어써
   > 집중질량이 다른 노드로 조용히 옮겨 붙는다. 그래서 두 op 모두 `manual` 로 남기고
   > 사용자가 직접 배분하게 한다.

2. **tied 계열 접촉은 옮기지 않고 보고만 한다.** 파트가 하나로 합쳐져 원 파트의 면을 특정할 수 없기 때문이다 —
   `세그먼트 세트로 바꾸세요` 를 이유로 적는다. restack 은 상대측 기하를 적층 축에 투영해
   층이 유일할 때 그 층으로 옮긴다.

또 `*CONSTRAINED_RIGID_BODIES` 처럼 **두 칸이 모두 이번 merge 로 사라지는** 카드는
합치면 자기 자신을 가리키게 되므로 옮기지 않고 보고만 한다.
접촉 카드도 양면(SSTYP=MSTYP=3)이 모두 합쳐지면 계면 자체가 없어지므로 `left` 로 남기고 "지우세요" 를 적는다.

**실행 예 (2026-09-18 확인)** — `examples/merge/three_layer.k`(PID 1·2·3) 에 아래 카드를 넣고
세 파트를 합쳤다.

```
*DAMPING_PART_MASS
         1       0.0
*DATABASE_HISTORY_PART
         2
*CONSTRAINED_RIGID_BODIES
         1         2
```

```
[INFO]   [WARN] merge: PID 1,2,3 가 빈 파트가 됐습니다 — 지워진 PID·요소·노드를 가리키던 자리 5 건 — 옮긴 것 4 건, 못 옮긴 것 1 건 (새 층 PID: 4)
[INFO]     [PID] line 36 *MAT_ADD_THERMAL_EXPANSION (moved): 열팽창 계수를 합친 파트의 새 카드에 섞고 이 카드는 지웠습니다
[INFO]         |          1         0  1.20E-05
[INFO]     [PID] line 39 *MAT_ADD_THERMAL_EXPANSION (moved): 열팽창 계수를 합친 파트의 새 카드에 섞고 이 카드는 지웠습니다
[INFO]         |          3         0  2.30E-05
[INFO]     [PID] line 131 *DAMPING_PART_MASS (moved): 죽은 PID 를 합친 PID 4 로 바꿨습니다
[INFO]         |          1       0.0
[INFO]     [PID] line 133 *DATABASE_HISTORY_PART (moved): 죽은 PID 를 합친 PID 4 로 바꿨습니다
[INFO]         |          2
[INFO]     [PID] line 135 *CONSTRAINED_RIGID_BODIES (left): 두 칸이 모두 이번 merge 로 사라진 파트입니다 — 합치면 자기 자신을 가리키게 되므로 그대로 두었습니다. 이 카드가 필요한지 확인하세요
[INFO]         |          1         2
[INFO]     못 옮긴 자리가 남아 rc=1 로 끝냅니다(덱은 씁니다). pid_refs: warn 을 주면 같은 보고를 하고 rc=0 으로 끝냅니다.
```

`*CONSTRAINED_RIGID_BODIES` 줄을 빼면(= 저장소의 `examples/merge/three_layer.k` 를 손대지 않고 그대로 돌리면)
`*MAT_ADD_THERMAL_EXPANSION` 두 장만 섞여 지워지고 **rc=0** 이다.

```
[INFO]     옮기지 못한 자리가 없습니다 — rc=0 으로 끝냅니다.
```

**근거**: help(`Usage:` + 사례), `examples/merge/merge_test.yaml`, 2026-09-18 빌드 바이너리 실행 확인.
단독 `merge` 는 `direction`·`method` 의 대소문자를 가리지 않지만(`VOIGT` 도 받는다),
목록 밖의 값은 거절한다 — `[ERROR] merge: unsupported method 'hill' (allowed: voigt, reuss, vrh)` 와 함께 **rc=1** 이다
(`direction` 도 같다).

---

### 43.10 strip — 키워드 제거

**용도**: `keywords` 리스트로 지정한 LS-DYNA 키워드를 K파일에서 제거한다(부피 큰 메시 데이터 제거 등). §38 의 `strip: true` 옵션과는 별개의 독립 op 다.

**호출형태**: yaml-config op.

```bash
KooRemapper strip <config.yaml>
```

```yaml
model: al_box.k
output: stripped_output.k
keywords:
  - "*NODE"
  - "*ELEMENT_SOLID"
  - "*ELEMENT_SHELL"
  - "*INITIAL_STRESS_SOLID"
  - "*INITIAL_STRESS_SHELL"
```

**근거**: help(`Usage:` 한 줄), pyKooCAE `surface_remesh.md`, `examples/strip/strip_test.yaml`.

★**지운 요소를 가리키는 카드**(2026-12-26) — `*ELEMENT_…` 를 지우면 그 요소를 가리키던 초기 응력 · 세트 · 이력이 없는 요소를 가리킵니다. 덱은 적은 대로 지우고, 남은 카드를
`[WARN]` 한 줄이 키워드 · 수 · 첫 요소 번호로 말합니다 — `strip: 지운 요소 32 개 가운데 산출이 아직 가리키는 것이 있다 — *INITIAL_STRESS_SOLID 32 곳(첫 요소 1). …`. 요소를 다시 넣을
덱이 아니면 그 키워드도 `keywords` 에 적으십시오. 요소의 종류도 보므로, 셸을 지웠을 때 같은 번호의 솔리드를 가리키는 카드는 세지 않습니다. `assemble` 의 strip 도 같은 글이고
모든 단계가 끝난 덱을 봅니다. 이 전 판은 말이 없었습니다. 회귀 `test_left_element_refs.py` B.

★**펼치기만**(2026-12-19 · 사용자 결정 「strip 이 `flatten_includes: true` 일 때 `keywords` 를 비워도 된다(펼치기만)」) — `keywords` 가 없거나 비었고
(`keywords: []`) `flatten_includes: true` 이면 인클루드 닫힘을 펼친 한 덱을 거르지 않고 그대로 씁니다(종료 코드 0 · 산출에 `*INCLUDE` 카드가 없다 —
`*INCLUDE_PATH` 카드는 그대로 남는다 · 닫힘이 없으면 주 덱 그대로). 플랫폼이 인클루드 덱을 파생할 때 이 꼴로 부릅니다. 펼칠 수 없는 닫힘(못 찾은 파일 · `*INCLUDE_TRANSFORM` 등 ·
`*INCLUDE ±` · 폭이 다른 `*KEYWORD`)은 `flatten_includes: <까닭>` 과 종료 코드 1, `keywords` 도 `flatten_includes` 도 없으면 예전처럼
`'keywords' list is required` 와 종료 코드 1 입니다. 회귀 `test_strip_flatten_only.py`.

```yaml
model: assembly.k
output: assembly_flat.k
flatten_includes: true
```

★`output` 이 읽는 파일과 같은 파일이면(철자가 달라도 · 하드 링크도) **거절**한다 — 산출을 열어(잘라 비워) 놓고 주 덱을 흘려
읽으니 같은 파일이면 입력이 0 바이트가 된다(2026-11-07 전엔 rc 0 「Total lines: 0」). 읽는 파일은 `extract-parts` · `cleanup-nodes` 와
같다 — 설정 YAML · 주 덱 · 인클루드 닫힘 · 따라가지 않는 변형 인클루드의 파일(공용 관문 [§3.1(j)](#31-yaml-공통-규칙-모든-op)).
셋째 묶음 전엔 주 덱 · 인클루드만 견주어 설정 YAML · `*INCLUDE_TRANSFORM` 의 파일을 덮고 rc 0 이었다(회귀
`test_output_clobbers_input.py`).

---

### 43.11 cnrb2spring — CNRB 체결점을 유격 discrete beam 조인트로 분할

**용도**: `*CONSTRAINED_NODAL_RIGID_BODY`(CNRB)는 유격 0·강성 무한대라 나사-홀 반경 공차(측면 전단 방향 유격)를 표현하지 못한다. 측면 낙하는 체결부를 정확히 그 방향으로 가진한다. 이 op 은 CNRB 하나를 **Side A/Side B 두 개의 독립 강체**로 쪼개고, 그 사이를 **같은 자리에 둔 팬텀 노드 2개 + 제로길이 discrete beam 1개**(`*ELEMENT_BEAM` + `*SECTION_BEAM` ELFORM=6 + `*MAT_NONLINEAR_ELASTIC_DISCRETE_BEAM`)로 잇는다. 로컬 좌표계의 `r` 축을 나사 축에 놓아 `r` 에는 거의 강체 수준의 `k_axial` 을, 전단인 `s`·`t` 에는 ±`gap` 구간에서 힘이 0 인 자유유격 곡선을, 회전 3자유도에는 `k_rot` 을 준다.

**호출형태**: yaml-config op (모든 키를 최상위 flat 에 둠). assemble op 으로는 아직 내지 않았다.

```bash
KooRemapper cnrb2spring <config.yaml>
```

> ★**요소 걸음**(2026-12-04 · 사용자 결정 「COMPOSITE 를 아는 걸음 전부」) — 절점의 파트(두 파트 판정)와 쓰인 EID 를 격자 족(솔리드 · 셸 · 두께
> 셸 — `_ORTHO` · `_DOF` · 2차 · COMPOSITE 까지)은 정본 걸음(`forEachElementCard` · §3.1 (s))으로 읽습니다. 이 전 판은 카드를 공백 토큰 수로 갈라
> `_ORTHO` · `_DOF` · COMPOSITE 블록이 있으면 덱 전체를 「다룰 수 없는 요소 카드 배치」 로 거절했습니다. 줄 수를 모르는 꼴(`_COMPOSITE_OFFSET`
> 처럼 COMPOSITE 를 다른 옵션과 쌓은 것 · 모르는 옵션)은 그대로 거절합니다. 보(`*ELEMENT_BEAM`)는 예전 걸음 그대로. 회귀
> `test_composite_walkers.py` C-1 · `test_cnrb2spring.py`.

**주요 config 키** (`examples/cnrb2spring/two_plate_bolt.yaml`):
**표 43-11. cnrb2spring config 키 — CNRB 체결점을 두 강체 + 제로길이 discrete beam 으로 바꾸는 파라미터.**

| 키 | 기본값 | 설명 |
|---|---|---|
| `model` / `output` | (필수) | 입출력 K파일 (YAML 폴더 기준 상대 경로) |
| `axis` | **(필수, auto 없음)** | 나사 축 `x|y|z`. 빔의 로컬 `r` 이 된다 — `r` 에 `k_axial`, `s`·`t` 에 유격 곡선 |
| `target_pids` | `[]`(전부) | 변환할 CNRB 의 PID 목록 |
| `gap` | 0.1 | 반경 유격 ±[mm] — 로컬 `s`·`t` 에 적용 |
| `k_engage` | 1.0e5 | 유격 소진 후 전단 강성 [N/mm] |
| `k_axial` | 1.0e7 | 축방향(로컬 `r`, 나사 헤드 클램핑) 강성 [N/mm] |
| `k_rot` | 1.0e7 | 회전 3자유도 강성 [N·mm/rad]. **0 이면 회전을 푼다**(원 CNRB 와 달라진다 — `[WARN]`) |
| `curve_range` | 1.0 | 병진 곡선 가로축 반범위 [mm] (`gap` 보다 커야 한다) |
| `node_id_start` / `elem_id_start` / `card_id_start` | 90000001 / 9900001 / 990001 | 새 ID 시작 번호. 원본과 겹치면 조용히 밀지 않고 rc=1 |
| `pid_refs` | strict | 지운 CNRB PID·SET SID 를 가리키던 참조가 남았을 때 `strict`=rc=1, `warn`=경고만 |
| `strict_no_write` | false | `true` 면(명령줄 `--strict-no-write` 와 같다 · 2026-12-03) `strict` 에서 남은 자리의 목록(`$ KOOREMAPPER-PIDREF` · `SETREF`)을 콘솔로 다 낸다 — 덱은 원래부터 쓰지 않는다 |

`eps` 는 더 이상 쓰지 않는다. 옛 설정을 그대로 돌리면 rc 는 0 이고 `[WARN] 'eps' 는 더 이상 쓰지 않습니다` 한 줄이 나온다.

**왜 스프링 3개에서 discrete beam 으로 바꿨나**: 처음 구현은 팬텀 노드 4개를 `*ELEMENT_DISCRETE` 3개(X/Y/Z)로 이었다. 그런데 `*ELEMENT_DISCRETE` 는 VID=0 이면 작동축이 **현재** N1→N2 방향이고 힘은 두 노드 사이 **거리 변화**로 계산된다. 팬텀 간격 `eps`=0.001mm 인데 유격 `gap`=0.1mm 라, 상대변위가 `eps` 를 넘는 순간 세 스프링이 모두 상대변위 방향으로 서서 축 분리가 깨졌다. 신장량 √(eps²+d²) − eps 로 계산하면 유격 구간 안인 횡변위 0.05mm 에서 축 스프링이 이미 4.9e5 N 을 냈다(`k_axial`=1e7 N/mm) — 사실상 강체라 **유격이 발현되지 않았다**. `eps` 를 키워도 2차 효과로만 줄어 실용적이지 않았다. 매뉴얼도 같은 말을 한다 — `*ELEMENT_DISCRETE` 의 VID 설명에 "The type 6, 3D beam element, is recommended when orientation is required ... since this option avoids rotational constraints." **제로길이 discrete beam 은 (r, s, t) 를 노드 위치가 아니라 `*SECTION_BEAM` 의 CID 에서 받으므로**("The local coordinate system which determines (r, s, t) is given by the coordinate ID", `*MAT_067` Remark 2) 상대변위가 아무리 커도 축 분리가 유지된다. 덤으로 스프링 3개가 병진만 묶어 두 파트가 체결점을 중심으로 자유 회전하던 구멍도 `k_rot` 으로 메웠다.

**만들어지는 카드**: 모델 전체에 `*DEFINE_CURVE` 2개(축·전단, `k_rot`>0 이면 회전까지 3개) · `*DEFINE_COORDINATE_SYSTEM` 1개 · `*SECTION_BEAM` 1개 · `*MAT_NONLINEAR_ELASTIC_DISCRETE_BEAM` 1개 · `*PART` 1개. 체결점마다 `*NODE` 2줄(같은 좌표) · `*SET_NODE_LIST_TITLE` 2개 · `*CONSTRAINED_NODAL_RIGID_BODY_TITLE` 2개 · `*ELEMENT_BEAM` 1줄.

**카드 형식 함정**(LS-DYNA 라이선스가 없어 회귀가 덱 문자열로 못 박는 항목):

- `*ELEMENT_BEAM` 은 **8칸** 고정폭이다(다른 카드는 10칸). 10칸으로 쓰면 7자리 EID 가 잘려 `beam element ... has an undefined PID` 가 난다. EID·PID·N1·N2 만 쓴다.
- `N3`(방향 노드)는 **비운다**. `SCOOR`=2.0 일 때만 읽히고 그때도 optional 이며, 우리 방향은 CID 가 전담한다.
- `RT1/RR1/RT2/RR2`(릴리즈)는 **반드시 0(빈칸)** 이다. 릴리즈를 건 노드는 nodal rigid body 에 넣을 수 없는데(`*ELEMENT_BEAM` Remark 2) 두 팬텀 노드는 양쪽 CNRB 에 들어간다.
- `*SECTION_BEAM` 은 ELFORM=6 전용 Card 2f(VOL, INER, CID)가 필수다. `SCOOR` 는 **빈칸(=0.0)** 으로 둔다 — 제로길이 빔은 |SCOOR| ≤ 1 이어야 하고, ±2 는 "not recommended for zero length discrete beams" 다.
- `VOL`·`INER` 는 **0 이면 안 된다**. type 6 빔의 병진 시간증분은 VOL·밀도·병진강성으로, 회전 시간증분은 INER·회전강성으로 계산된다(Remark 12).
- `*MAT_NONLINEAR_ELASTIC_DISCRETE_BEAM` 은 Card 1~3 이 **전부 필수**다. 쓰지 않는 Card 2(감쇠)·Card 3(프리로드)는 빈 줄 대신 0 을 적는다 — 빈 줄을 넣으면 뒤 블록이 그 줄을 데이터로 읽는다.
- **곡선 ID 0 은 '자유' 다**("For null load curve IDs, no forces are computed"). 회전을 묶으려면 LCIDRR/RS/RT 에 반드시 곡선을 줘야 한다 — 비워 두면 원 CNRB 대비 회전 자유가 그대로 남는다.
- 블록 사이에 **빈 줄을 만들지 않는다**(`$` 주석 줄은 안전하다).

**VOL·INER 를 어떻게 정했나**: 매뉴얼은 "reasonable non-zero values" 라고만 하고 수치 기준을 주지 않는다. 그래서 임의의 상수를 박는 대신 **기준 시간증분 `DT_REF`=5.0e-7 s** 를 정해 두고 강성에서 거꾸로 잡는다 — Δt ≈ 2√(m/k) 이므로 `VOL` = max(`k_axial`, `k_engage`)·(DT_REF/2)², `INER` = max(`k_axial`, `k_engage`, `k_rot`)·(DT_REF/2)². `RO`=1.0 으로 쓰므로 `VOL` 이 곧 요소 질량[t]이고 두 팬텀 노드에 반씩 실린다. 실행하면 콘솔이 `VOL`·`INER`·합계 추가 질량을 찍는다. `k_axial`·`k_rot` 을 키우면 추가 질량도 같이 커진다(가정값이다 — 실측이 아니다).

**동작 규칙**:

- 두 팬텀 노드는 **완전히 같은 좌표**(두 파트 무게중심의 중점)에 둔다. `*MAT_067` 이 "The two nodes defining a beam may be coincident to give a zero length beam" 이라고 명시하고 "The distance between the nodes of a beam should not affect the behavior of this material model" 이라 최소 간격 요구가 없다.
- 축 분리는 `*DEFINE_COORDINATE_SYSTEM` 이 세운다. `axis=x` → XL=(1,0,0)·XP=(0,1,0)(r=X, s=Y, t=Z), `axis=y` → (0,1,0)/(0,0,1), `axis=z` → (0,0,1)/(1,0,0). CID 를 빼면 전역계가 그대로 r/s/t 라 `axis` 가 무시되므로 항상 만든다.
- CNRB 가 잇는 두 파트는 **요소 연결성**으로만 판정한다(이름 패턴·가정 금지). `*ELEMENT_SOLID` 의 ten nodes format 은 한 요소가 두 줄이므로 원문 줄에서 직접 읽는다 — TET10 의 9·10번 중간절점이 CNRB 노드인 경우까지 잡는다(처음 지을 때 리더가 앞 8칸만 담아서 택한 길이다 · 2026-10-17 부터 리더도 다 읽는다).
- 이 op 이 읽는 `*NODE`·`*ELEMENT_*`·`*SET_NODE*`·`*CONSTRAINED_NODAL_RIGID_BODY` 는 **고정폭으로만** 읽는다. 콤마 자유형식 줄이 섞여 있으면 칸 자리가 통째로 어긋나므로 조용히 읽지 않고 rc=1 이다.
- 세트 안의 '실제 노드가 아닌 ID' 는 `*NODE` 목록과 대조해 거르고 몇 개를 걸렀는지 알린다('100 이하' 같은 값 규칙을 쓰지 않는다).
- NSID=0 은 LS-DYNA 규칙대로 NSID=PID 로 읽는다. `_TITLE` 인데 제목 줄이 빠진 CNRB 와 그 세트도 데이터 줄 모양 판정으로 가려낸다. 다만 새 세트 번호의 겹침을 볼 때는 `*SET_…_TITLE` 의 첫 줄을 늘 제목으로 읽는다(LS-DYNA 도 그렇게 읽는다 — 제목 줄이 빠지면 SID 줄이 제목이다 · 2026-12-26).
- 원 CNRB 의 `PNODE` 는 **그 노드가 속한 쪽 강체에만** 넘긴다(요소 연결성으로 판정한 Side A/B, 반대쪽은 0). 양쪽에 다 넘기면 한 노드가 두 강체에 들어가고 LS-DYNA 가 PNODE 좌표를 무게중심으로 옮기면서 실메시 노드가 끌려간다. 세트 멤버가 아니어서 어느 쪽인지 정할 수 없으면 양쪽 다 0 으로 두고 `[WARN]` 로 알린다.
- 원 CNRB 와 그 `*SET_NODE_LIST` 는 **통째로 삭제**한다. 그 PID 를 가리키던 카드는 restack/merge 와 같은 공용 죽은-참조 스캐너로, 그 SID 를 가리키던 카드는 공용 표(`cardids`)로 찾아 같은 등급 어휘(manual/maybe)로 보고한다(2026-12-26 — 전엔 `*BOUNDARY_SPC_SET_ID` 처럼 옵션이 붙은 카드 · 단면력 · 온도 카드가 `maybe` · 종료 코드 0 이었고 강체 벽 · `*SET_NODE_ADD` 는 말이 없었다. 같은 수의 곡선 · 절점 번호를 세트로 의심하던 것도 없어졌다). 이관은 하지 않는다 — 강체 하나가 둘로 쪼개지므로 어느 쪽이 원 경계조건을 이어받을지는 사람이 정해야 한다. 세트 번호를 `&변수` 나 `<식>` 으로 적은 카드도 `*PARAMETER`(인클루드의 것까지)의 값으로 찾는다(2026-12-28 — 전엔 말이 없었다 · rc 0).
- 새 ID 충돌은 네임스페이스별로 본다 — 노드·요소·파트·세트·섹션·재질·곡선에 **좌표계(CID)** 가 더해졌다. 겹치면 조용히 밀지 않고 rc=1 이다. 세트 번호는 빈 제목 · 키워드의 `+` · 폭이 다른 인클루드에서도 센다(2026-12-26).
- 파라미터 기본값은 **실측이 아닌 가정값**이다(labeled assumption). 기본값을 쓰면 콘솔에 그 사실을 한 줄로 알린다.
- rc 를 건드리지 않는 품질 경고: 선언한 `axis` 가 무게중심 차의 최대 성분이 아님, `k_rot`=0 인데 한 파트 쌍에 조인트가 1개뿐(그 점을 중심으로 돈다), 한쪽 노드가 3개 미만, `curve_range > 20*gap`.

**`axis` 에 `auto` 를 두지 않은 이유**: 두 파트 무게중심 차로 축을 고르면 겹판 체결에서는 맞지만 브래킷 측면을 프레임에 붙인 체결점에서는 나사 축이 아니라 옆으로 난 방향을 가리킨다. 그러면 `k_axial` 이 전단 방향에 붙고 유격 곡선이 나사 축에 붙은, **의도와 정확히 반대인 덱이 rc=0 으로** 나온다. 대신 선언한 축이 무게중심 차의 최대 성분이 아니면 `[WARN]` 으로 성분값을 찍는다 — 판정은 사람이 한다.

**미확인 사항**(라이선스가 생기면 `*DATABASE_DISBOUT` 으로 1회 확인할 것): CID 의 로컬 (x, y, z) 가 빔의 (r, s, t) 에 순서대로 대응한다는 명시적 원문 문장은 찾지 못했다. `*DEFINE_COORDINATE_*` 는 x/y/z 로만 정의되고 discrete beam 은 "(r, s, t) is given by the coordinate ID" 라고만 한다 — LS-DYNA 관례상 x→r, y→s, z→t 이지만 원문 확증은 아니다.

**근거**: 2026-09-18 T4_PV1/T4_DVR 6면 낙하 모델 21개 체결점 적용 절차, LS-DYNA R16 매뉴얼 Vol_I `*ELEMENT_BEAM`·`*SECTION_BEAM`·`*DEFINE_COORDINATE_SYSTEM`·`*DEFINE_CURVE` 와 Vol_II `*MAT_NONLINEAR_ELASTIC_DISCRETE_BEAM`, `examples/cnrb2spring/`, `tools/regress/test_cnrb2spring.py`.

## 44. 접힘 적층 워크플로 (foldsurface · refshell · stackwrap · neutralaxis · linkage-fit · applyfold)

폴더블 디스플레이처럼 **적층판을 굽히는** 모델을 처음부터 세우는 사슬이다. 2026-10-02 현장
보고(Q8 0~90° 접힘 모델)에서 "이 여섯 자리가 손으로 메워야 했다" 고 지목된 것들이고, 각각 따로
쓸 수도 있다. op 하나하나의 인자·기본값은 `KooRemapper help <op>` 가 정본이다.

```
   foldsurface  ──→  <out>_curve.csv  ──→  refshell  ──→  기준 셸(QUAD4)
                                                              │
   평면 적층 덱 ──→ neutralaxis (중립축 확인)                   │
        └──────────────────→ stackwrap ←──────────────────────┘
                                 └──→ 감긴 적층 덱

   펴진 덱 + 접힌 덱 ──→ linkage-fit ──→ <out>.yaml ──→ applyfold ──→ 큰 덱에 찍기
```

### 44.1 왜 이 순서인가 — `z=0` 이 중립면이라는 전제

`shellmap` 은 평면 덱의 **`z=0` 을 중립면으로 보고** z 좌표를 법선 오프셋으로 쓴다. 적층의
실제 중립축이 `z=0` 이 아니면 모든 층이 그 차이만큼 어긋난 자리에 감긴다. 이것이 사슬의 축이다.

- `neutralaxis` 가 그 값을 **잰다** (`z_n = ΣEᵢtᵢzᵢ / ΣEᵢtᵢ`).
- `stackwrap` 이 그 값으로 적층을 **옮긴 뒤** 감는다.

적층을 그냥 `shellmap` 에 넣어도 돌고, 숫자도 그럴듯하게 나온다. 다른 자리에 감겼다는 것만
안 보인다. 그래서 `neutralaxis` 는 `z=0` 이 중립축에서 두께의 절반 넘게 떨어지면 경고하고,
적층 밖이면 더 세게 말한다.

### 44.2 `foldsurface` — 접힘 중심선 (평면 elastica)

접힘 영역의 중심선을 Euler elastica 로 푼다. 입력은 **호 길이 L · 접선 총회전 α · 목표 최소
곡률반경 R** 이고 산출은 `<output>_curve.csv` (`s, x, y, theta_deg, curvature, radius`) 다.

`<output>_curve.csv` 가 설정 YAML 과 같은 파일이면(링크 · 철자가 달라도) 풀기 전에 종료 코드 1 이고 아무것도 쓰지 않는다
([§3.1(j)](#31-yaml-공통-규칙-모든-op) · 2026-11-08 전엔 링크로 설정을 덮고 종료 코드 0).

`fold_angle` 은 **굽힘 영역의 접선 총회전**이다. 두 평판이 이루는 각이 φ 면 회전은 `180 - φ`
이고, 완전히 접힌 판은 180° 를 돈다.

푸는 방식: 대칭 접힘의 정점에 `κ₀ = 1/R` 을 박으면 최소반경이 **구조적으로** 성립하고 미지수가
힘 매개변수 `B` 하나로 줄어든다. 보존량 `κ² = κ₀² - 2B(1-cosθ)` 에서 θ 가 `α/2` 에 닿으려면
되돌이점이 그보다 멀어야 하므로

```
B ≤ κ₀² / (2(1 - cos(α/2)))
```

탐색 구간이 **유한하게 닫힌다.** elastica 는 다중해지만 이 구간을 연속법으로 훑어 **첫 교차**를
집으면 분기가 결정론적으로 정해진다(뒤집힘이 가장 적은 해). 찬 초기값으로 이분법하면 전혀 다른
분기를 집는다 — 보고의 실측이 2.6배 틀린 분기였다.

두 가지를 거절·경고한다.

- **`α > L/R` 은 불가능하다.** 원호(`B=0`)가 회전의 상한이다. 모양을 내지 않고 필요한 R 과 L 을
  찍고 `rc=1` 로 끊는다.
- **`L ≫ R·α` 면 해가 물결이 된다.** 그 길이로 그 각을 그 반경으로 접으면 곡률이 여러 번
  뒤집힌다. 이것은 이 BVP 의 성질이지 solver 실패가 아니라서, 뒤집힘 수를 찍고
  `arc_length ≈ R·α` 를 권한다.

`α = L/R` 이면 정확히 원호다 — 현 `2R·sin(α/2)`, 높이 `R(1-cos(α/2))`, 에너지 `L/2R²` 가
닫힌식과 일치한다(`tools/regress/test_foldsurface.py` 가 곡선 전체를 1e-9 로 대조한다).

### 44.3 `refshell` — 곡선을 쓸어 QUAD4 기준 셸로

곡선 CSV 를 폭 방향으로 쓸어 구조화 QUAD4 덱을 만든다. 이것이 `shellmap`·`stackwrap` 의 기준면이다.

- 곡선 CSV 는 `x`·`y` 칸을 **이름으로** 찾는다(칸 순서에 기대지 않는다). `foldsurface` 산출이
  그대로 맞는다.
- 곡선은 x-y 평면에, 폭은 **+z** 로 쓴다.
- `divisions` 를 주면 곡선을 **등현 길이**로 다시 뽑아 요소가 고르게 된다.
  `width_divisions: 0` 이면 종횡비 1:1 이 되도록 폭 분할을 정한다.
- **현은 호보다 짧다.** 입력 폴리라인 길이와의 편차를 찍고 **0.01%** 를 넘으면 경고한다 —
  `divisions` 를 늘리면 닫힌다.
- 감김은 격자 꼭짓점 `a=(i,j) b=(i+1,j) c=(i+1,j+1) d=(i,j+1)` 에 대해 **`(a, d, c, b)`** 다.
  그 법선은 `ŵ × û` 쪽이고, 직선 곡선을 +z 로 쓸면 정확히 **+y** 다. 접힘 곡선이면 **오목한
  쪽**(곡률 중심 쪽)을 향한다.
- `*PART`·`*SECTION_SHELL`·`*MAT_ELASTIC` 까지 써서 덱이 혼자 선다(미정의 참조 0건).

기존 경로(`generate arc` → `extract-surface --face top`)로도 QUAD4 기준 셸을 얻지만 **최소
굽힘반경을 지정할 수 없다.** 폴더블에서는 그 값이 전부라 이 op 을 둔다.

### 44.4 `neutralaxis` — EI 가중 중립축·굽힘강성

적층 단면의 중립축과 단위폭 굽힘강성 `D = ΣEᵢ(tᵢ³/12 + tᵢdᵢ²)` 을 콘솔로 보고한다(읽기 전용).

- **층 = 파트.** 솔리드는 두께를 메시의 축 방향 범위에서 재고, 셸은 요소 두께(`*ELEMENT_SHELL_THICKNESS` · `_COMPOSITE` …)가 있으면
  그것, 없으면 `*SECTION_SHELL` 에서 읽는다(셸은 절점 범위가 0 이라 메시로 재면 전부 0 이 된다). 한 파트 안에서 두께가 다르면 넓이로
  잰 평균 하나로 셈하고 범위를 말한다. 예전엔 섹션 T1 만 읽었다(2026-12-22 · `stackwrap` · `stackdiagram` 의 중립축도 같은 계산).
- 두께나 E 를 못 읽은 파트는 **제외하고 그렇게 말한다.** 0 으로 쓰지 않는다. `*MAT_VISCOELASTIC`
  은 리더가 `E = 9KG/(3K+G)` 로 변환하지만 **GI=0 이면 재질을 등록하지 않는다** — 그 파트가 이
  제외 경로로 간다.
- 쓸 층이 하나도 없으면 숫자를 내지 않고 `rc=1` 로 끊는다.
- `--axis x|y|z` 로 적층 방향을 고른다(기본 z — 이 리포의 적층은 z 로 쌓는다).
- 요약 숫자는 `%.12g` 로 찍는다. 9 유효숫자로는 손계산과 1e-9 대조를 못 버틴다.

### 44.5 `stackwrap` — 중립면에 정렬해 감기

적층의 EI 중립축을 재서 **중립면이 축=0 에 오도록 옮긴 뒤** 기준 셸에 감는다.

- 매핑은 `shellmap` 과 **같은 경로**다. 두 번째 감기 구현을 두지 않는다. 그래서 펴지지 않는(두 방향으로 굽은) 기준 셸의 산출이 2026-12-26 부터 다르다([§5](#5-shellmap--quad4-셸-기반-매핑)).
- `<output>_neutral.k` 를 남긴다 — **매핑에 실제로 무엇이 들어갔는지** 볼 수 있어야 한다.
- 평행이동은 공용 노드 줄 쓰기를 지나므로 덱의 칸폭·개행이 보존되고 좌표만 바뀐다. 입력 덱은
  건드리지 않는다.
- `shift: false` 면 옮기지 않고 감고 **그 사실을 경고한다** — 정렬 전후를 대조할 때 쓴다.
- 부호 규약: `refshell` 의 `(a,d,c,b)` 법선이 오목한 쪽이므로 평면 덱의 **양수 z 가 곡률 중심
  쪽**으로 간다. 원호 기준면이면 감긴 절점의 반경이 `R - z` 다.

> `output` 은 접두사다 — 끝의 `.k` 는 먼저 뗀다(2026-10-16 · 다른 접두사 op 과 같다). 그 전에는 `output: x.k` 가 `x.k.k` ·
> `x.k_neutral.k` 를 써서 pyKooCAE REMAP 스텝(`output: Remap_dti.k` 를 넣는다)이 덱을 못 찾았다. 회귀 `test_stackwrap.py` D-2.

> **인클루드 절점의 글 꼬리(2026-12-19 · 12차 RD C3)**: stackwrap 에는 `flatten_includes` 키가 없습니다. 옮길 절점이 인클루드에 있거나(§39 B3)
> 정의되지 않은 절점(B2)이면 글 꼬리가 단독 squeeze 처럼 `닫힘을 펼친 한 파일을 주십시오(strip 의 flatten_includes: true 로 펼친다)` 입니다(예전엔
> 이 op 에 없는 `flatten_includes: true` 를 권했다).

### 44.6 `linkage-fit` — 접힌 덱에서 힌지를 되찾기

펴진 덱과 접힌 덱(절점 번호가 같아야 한다)에서 **파트별 강체변환**을 역산한다. 회전은 Horn
사원수법으로 최소제곱 적합한다.

파트마다 축·각·피벗·축이동(slide)·잔차를 찍고, `<output>.yaml` 에 군별로 적는다(`applyfold` 가 읽는다).

- **축이동이 0 이 아니면 나사 운동**이다 — 단순 힌지가 아니라는 뜻이다.
- 잔차가 모델 치수에 견주어 크면 **강체가 아니다.** 변형이 섞인 파트는 힌지로 환원되지 않는다.
- 피벗은 **축 위 어느 점이든 같은 변환**이다. 그래서 파트 중심의 축 좌표를 가진 점으로 보고하고,
  대조할 때도 '점이 같은가' 가 아니라 '참 축선 위에 있는가' 로 본다.
- ★**군 묶기는 각·축·피벗·축이동이 모두 맞아야 한다.** 각도만으로 묶으면 조용히 틀린다 — 현장
  보고의 실측이 피벗이 5.41mm 흩어진 채 한 군이 된 경우였다. 그래서 같은 각 파트의 피벗이
  `pivot_tol` 보다 흩어지면 **그 산포를 숫자로** 경고한다. 군마다 피벗 산포·축 산포를 표로 찍는다.
- 절점이 3개 미만인 파트는 강체변환을 정할 수 없어 건너뛰고 그렇게 알린다.

### 44.7 `applyfold` — 군별 변환을 덱에 찍기

`linkage-fit` 이 적은 변환을 덱에 적용한다. 좌표만 바뀌므로 보통 **바이트 크기가 같다.**

버리지 않는 것이 이 op 의 전부다.

- groups 가 가리키는 파트가 덱에 없으면 `rc=1`.
- 두 군이 **같은 절점을 나눠 가지면** 어느 변환을 찍을지 정의되지 않아 `rc=1` — 그 파트들은
  절점으로 붙어 있으니 `disconnect` 로 떼고 다시 하라.
- 군의 절점을 **전부** 옮겼는지 세고, 모자라면 몇 개가 빠졌는지 적고 `rc=1`.
- 쓴 덱을 **되읽어** 절점마다 요구한 변환의 좌표와 대조한다. 어긋난 절점이 하나라도 있으면 `rc=1`.
- bbox 와 바이트 크기를 전후로 찍는다.

**"미이동 0" 은 그대로 쓰면 틀린 기준이다.** 회전축 위의 절점은 제대로 변환해도 제자리에 남는다.
그래서 '움직였나' 가 아니라 '요구한 변환과 같은가' 를 본다 — 더 센 검사다.

> `output` 은 접두사다 — 끝의 `.k` 는 먼저 뗀다(2026-10-16). 그 전에는 `output: x.k` 가 `x.k.k` 를 썼다. 회귀 `test_applyfold.py` F-1.

### 44.8 `elformat` 을 만들지 않은 이유

보고의 §2-6 은 `*ELEMENT_SOLID` 의 1줄/2줄 포맷을 바꿔 주는 op 을 제안했다. **만들지 않았다.**
그 제안은 "restack 이 2줄 포맷의 고아 연속행을 남긴다" 는 전제에서 나온 우회책인데, 그 결함은
2026-09-18(`0375455`)에 이미 고쳐졌고 리더가 1줄·2줄을 모두 읽는다. 회귀도
`test_meshfix_two_line.py`·`test_element_card_layout.py` 가 지킨다. 문제가 사라진 기능은 만들지 않는다.

### 44.9 예제와 회귀

| 자리 | 무엇을 지키나 |
|---|---|
| `examples/stackwrap/` | 기준 셸 + 비대칭 3층 적층. EI 중립축 0.350465 ≠ 기하 중심면 0.3 |
| `examples/linkage_fit/` | 펴진/접힌 팔 한 쌍 + **변환 표**. 되찾았는지 눈으로 확인할 수 있다 |
| `test_foldsurface.py` | 원호 닫힌식 · 파이썬 독립 RK4 · 첫 분기인지 |
| `test_refshell.py` | 감김 `(a,d,c,b)` 와 **법선 방향**을 수치로. 현 합·종횡비 |
| `test_neutralaxis.py` | 닫힌식과 1e-9. 제외 경로·오탐 방지 |
| `test_stackwrap.py` | 감긴 반경 = `R - z` 를 **메시/10 의 1/230** 로 |
| `test_linkage_fit.py` | 알려진 변환을 되찾는지 + 피벗 산포 경고 |
| `test_applyfold.py` | 왕복 5e-09 · 바이트 크기 동일 · 희소 ID 덱 전수 |
| `test_shell_unfold.py` | 평면 셸의 전개가 **항등**인지(격자 10가지) |

마지막 것은 이 사슬을 만들다 찾은 결함을 지킨다 — `ShellUnfolder` 가 전개 시트를 공유 변 위로
반사해 **자기 위로 접고** 있었다. 변 길이는 접혀도 보존되므로 왜곡 지표가 0% 로 나오고 치수만
조용히 작아져, `shellmap` 의 bbox 정합이 디테일을 틀린 비율로 늘였다. 리포의 유일한 shellmap
픽스처가 옛 코드가 우연히 맞던 경우여서 오래 살아남았다.

---

## 45. 격자를 **보는** 법 (section · surfview · stackdiagram)

사용자 요청 — "dynaforge는 격자에 대한 단면뷰 보는게 잘 갖춰져있나", "stepforge처럼 가시화 하고
그걸 svg나 이미지로 mcp보내는 기능", 그리고 못 박은 것 **"메시에 적합한 걸로 해야 해."**

2026-10-03 전까지 **격자를 그리는 자리가 하나도 없었다.** 플랫폼 네 층(프런트 의존성·소스·빌드
산출물·실행 중인 서버가 내려주는 번들)에서 3D 가 0건이고, 백엔드에 matplotlib·numpy 조차 없고,
MCP 51개 도구가 전부 JSON 을 냈다. 덱은 숫자로만 보였다.

### 45.1 단면에는 3D 렌더링이 필요 없다

| 실측 | 값 |
|---|---|
| 286,052 요소(46.5MB) 배터리 적층 단면 | **5.51 s** · RSS 90MB |
| 470MB 권취 전극 덱 | **28.56 s** · RSS 1,019MB · 산출은 덱의 **0.33%** |
| 산출 크기 | 1,280 다각형 → SVG 163KB |

모서리∩평면은 **1차 방정식**이다. 반복도 테셀레이션도 법선도 음영도 없으므로 **거짓말할 경로가
없다.** WebGL·GPU·OCC 가 필요 없고, **단면이 스스로 100배 솎는다**(288,000 요소 → 2,880 다각형).

3D 렌더링이 필요한 자리는 자유면 뷰(§45.3)이고, 그것도 CPU 투영이다.

### 45.2 `section` — 평면 단면

```
KooRemapper section <config.yaml>     # <output>_section.json + <output>_section.svg
```

**모서리 기반이다. 면 기반으로 짜면 TET4 가 틀린다.** 공용 면 테이블은 육면체 기준이고
`isFaceDegenerate` 는 `fn[0]==fn[1] && fn[2]==fn[3]` 만 본다. TET4 는 `n5..n8 = n4` 로 저장되므로
면 0 `[n0,n3,n3,n3]`·면 3 `[n3,n2,n3,n3]` 이 **변으로 찌그러진 가짜 면으로 통과**한다.
그런데 **육면체 12 모서리 표를 그대로 쓰는 것도 틀린다** — TET 저장에 적용하면 모서리 `(n0,n2)`
가 빠진다. 그래서 **종류별 모서리 표**를 쓴다(HEX8·HEX20 / TET4·TET10 / PENTA6 / QUAD4).

**축 선택이 규칙이 아니다.** "적층 방향에 수직" 은 틀린 규칙이다 — 실측 61파트 배터리 적층은
`x=59파트 · y=59파트 · z=2파트` 이고 **감긴 덱은 반대다**. `axis: auto` 는 ① 단면이 선에 가까운
축을 빼고 ② 파트를 가장 많이 만나는 축 ③ 동점이면 **단면 bbox 넓이**가 큰 축을 고르고 **근거를
숫자로 찍는다**. 넓이를 쓰는 까닭 — 다각형 수로 깨면 감긴 덱에서 조각 40개로 쪼개지는 축을
집는다(넓이로는 z 6.66 > y 4.11 로 호 단면을 집는다).

**평면이 층 경계에 정확히 걸리는 것이 가장 보고 싶은 자리**이고 동시에 퇴화 케이스다. 평면 위
절점을 세서(실측 배터리 z=0.528 에서 5,116개) **ε 비켜 다시 자르고 그 사실을 적는다.** 공차 0 을
쓰지 않는다.

**셸은 기하에 두께가 없다.** `*SECTION_SHELL` 에서 읽어 ±T/2 띠로 그리고 **출처를 적는다.**
못 읽으면 0 으로 쓰지 않고 점선으로 그린다고 말한다(`neutralaxis` 와 같은 규율).

`compare:` 로 두 덱을 한 그림에 — `mode: panels` 은 칸마다 축·축척을 따로(접힘 전/후에 맞다),
`mode: overlay` 는 **같은 평면**으로 잘라 겹친다(B 점선). 절점 번호가 짝이라 CAD 가 치르는 파트
짝맞춤 비용이 **0** 이다(§44.6·44.7 이 그 일치를 요구한다).

### 45.3 `surfview` — 자유면 뷰

```
KooRemapper surfview <config.yaml>    # <output>_surface.svg
```

자유면만 그린다 — 실측 286k 요소 덱에서 전체 면 855,575 중 자유면 **57,098(6.7%)** 뿐이고
나머지는 묻혀서 보이지 않는다. **면도 종류별 표**다(같은 TET4 이유). 사각면은 삼각형 둘로
쪼갠다 — 그래야 TET 의 자유면 집합이 완전해진다.

음영은 법선과 보는 방향의 **절대** 각이다. 부호를 쓰면 뒤집힌 요소에서 **명암이 거꾸로** 된다
(추적 덱 489장 중 111장이 음수 야코비안인 정상 픽스처다). 대신 **등진 삼각형 수**를 보고한다 —
닫힌 볼록체면 정확히 절반이어야 한다.

**이 그림은 등축이다.** 3D 형상을 비등방으로 늘이면 모양 자체가 거짓이다. 적층이 얇게 보이는
것이 사실이고 **층 두께는 `section`(실제 단면) 또는 `stackdiagram`(모식도)이 답한다.**

### 45.3a `surfmesh` — 파트별 경계면 메시 (3D 뷰어 · 2026-12-02)

```
KooRemapper surfmesh <config.yaml>    # <output>_surfmesh.bin + <output>_surfmesh.json
```

웹 3D 뷰어(돌려 보기 · 파트 켜고 끄기)와 뷰어 안의 실시간 단면 비교가 읽는 **삼각형 메시**다. 그림이 아니라 데이터를 낸다 —
그리는 것은 브라우저다. 설정 키는 `model`(필수) · `output`(필수 — 두 산출의 접두) · `max_triangles`(기본 8,000,000) ·
`outer_only`(기본 false) · `pids`(기본 덱 전체) 다섯이다.

**전체 자유면이 아니라 파트별 경계면이다.** `surfview`(§45.3)는 덱 전체에서 한 번만 나오는 면을 그린다 — 두 파트가 맞닿은 면은
두 번 나와 묻히고, 그래서 적층의 층 경계가 없다. 뷰어는 평면으로 잘라 속을 보여야 하고 그 단면에서 층 경계가 보여야 두 과제를
견줄 수 있다. 그래서 면을 **파트 안에서** 센다.

- 솔리드 · 두께 셸 — 면은 위상 정본 `topo::facesOf` 에서 나온다. 면 열쇠는 정렬한 고유 절점 번호이고 셋 미만이면 찌그러진 면으로
  세고 버린다. **한 파트 안에서 한 번만 나오는 열쇠**를 낸다 — 같은 파트의 두 요소가 나눈 면은 빠지고, 두 파트 사이 면은 파트마다
  하나씩(감김은 각자 바깥) 남는다. 그 수가 `faces.interfaces` 다(실측 `flat_stack.k` 3층 360 HEX8 — 경계면 894 · 사이 면 480).
- 셸 — 제 면(사각 · 삼각)을 낸다. 같은 파트 안에서 절점 집합이 같은 셸은 하나만 낸다. 넷째 칸이 비었거나 0 이면 삼각 셸이다.
- 면을 쪼개기 전에 절점 목록에서 겹친 절점을 차례를 지켜 한 번만 남긴다(감김은 위상 표 그대로). 넷이면 `(0,1,2)` · `(0,2,3)`, 셋이면
  삼각형 하나, 셋 미만이면 찌그러진 면(`faces.degenerate`)으로 세고 아무것도 내지 않는다 — 낸 면 수와 삼각형이 어긋나지 않는다
  (리뷰 12-02 — 예전엔 찌그러진 사각 셸 `1 2 3 2` 가 감김이 반대인 겹친 삼각형 둘을, `5 6 5 7` 은 면으로 세고 삼각형 0 을 냈다).
- 2차 솔리드 — 그림 op 과 **같은 판정**(`figure::secondOrderSolidPids`)이지만 거절하지 않는다. 기하를 믿을 수 없는 파트(ELFORM
  25~28 · 칸이 모자란 카드)만 빼고 나머지를 낸다(rc 0 · `skipped.second_order_pids` · `second_order_reason`). 코너를 아는 2차
  (16·17·23·24·29)는 코너로 내고 `notes` 에 적는다.
- 보 · 이산 · 안전띠 · 플롯 · 질량 요소는 면이 없다. 리더가 메시에 담지 않으므로 닫힘의 카드를 따로 세어 `skipped.line_elements`
  에 적고(키워드별 수는 `notes`) 아무것도 내지 않는다. 칸 자리를 확정할 수 없는 변형은 세지 않고 이름을 적는다. 그런 요소만 있는
  덱은 「줄 · 점 요소만 있다」 고 말하고 rc 1 이다.
- ★**옵션 변형은 그린다**(2026-12-04 · D17 · §3.1 (s)) — `*ELEMENT_SOLID_ORTHO` · `_DOF` · `_H20` · 변환 옵션 · `*ELEMENT_TSHELL_BETA` ·
  `*ELEMENT_SHELL_COMPOSITE` · `*ELEMENT_TSHELL_COMPOSITE` 를 리더가 담아 여느 요소처럼 낸다(2차는 코너로). 예전엔 그 파트를 「있다」 고만 적고
  그리지 못했다(5814b137 의 증상).
- ★**리더가 읽지 않는 요소 카드** — 리더가 아직 담지 않는 격자 변형(모르는 옵션 · COMPOSITE 를 다른 옵션과 쌓은 꼴)과 모르는 요소 족은
  메시에 없다(`gridReaderReadsKeyword`). 그 카드를 닫힘에서 공용 걸음(`forEachNonGridElementCard`)으로 세어 `skipped.unread_elements`
  (`{키워드: 수}`)와 `notes` 에 「그리지 않았다」 고 적는다. 카드 줄 수를 모르는 변형은 데이터 줄로 세므로 그 수는 상한이다(notes 가
  그렇다고 적는다). 그런 카드만 있는 덱은 「기하가 없다」 가 아니라 「리더가 읽지 않는 요소 카드만 있다」 고 말하고 rc 1 이다(리뷰 12-02 —
  예전엔 그 파트가 rc 0 으로 말없이 사라졌다).
- `*NODE` 에 없는 절점 · 좌표가 f32 로 유한하지 않은 절점(`1.0e39` · `nan`)을 쓰는 삼각형은 빼고 각각 수를 `notes` 에 적는다 — bbox 는
  늘 유한하다.

**두 갈래와 파트 고르기(2026-12-02)** — 파트별 경계면은 실사용 덱에서 너무 컸다(611 MB 덱이 삼각형 10,810,548 · `.bin` 209 MB).

- `outer_only: true` — 덱 **전체의** 바깥 면만 낸다(`mode: "outer"`). 솔리드 · 두께 셸 면은 모든 파트를 통틀어 한 번만 나오면 낸다
  — `surfview` 의 자유면과 같은 셈이다(실측 `flat_stack.k` · `tetramesh.k` · `load/mesh.k` 셋에서 면 수 · 삼각형 수가 같다).
  셸은 늘 내되 같은 절점 집합은 하나만(파트 번호가 작은 쪽) 낸다. 삼각형은 제 요소의 파트 구간에 놓이고 `faces.interfaces` 는 0 이다.
- **셸이 덮은 솔리드 면** — `surfview` 는 셸과 솔리드를 한 셈에 넣어 솔리드 윗면에 얹힌 셸이 그 면과 **함께** 사라진다(실측 HEX8 +
  윗면 셸 → 5면 · 삼각형 10 — 구멍). `outer_only` 는 「그 솔리드 면은 바깥이 아니다」 까지만 따르고 셸은 낸다(6면 · 12 — 구멍 없음).
  덮었다는 것은 그 셸을 **낼 때**뿐이다 — `pids` 로 셸의 파트를 고르지 않았으면 그 셸은 덮지 않는다(리뷰 12-02 — 예전엔 `pids: [1]`
  이 파트 2 셸 아래 윗면을 빼 구멍이 났다).
- `pids: [1, 2]` — 그 파트의 삼각형만 낸다(흐름 꼴 · 아래 `- 1` 목록 · 한 값 `pids: 3`). 파트별 갈래는 고른 파트의 면만 센다(다른
  파트의 면 기록을 짓지 않는다 — `interfaces` 도 고른 파트끼리다). 바깥 갈래는 바깥을 덱 전체로 가린 뒤 고른 파트 것만 남긴다 —
  고른 파트가 다른 파트 속에 묻혔으면 낼 것이 없어 rc 1 이다. 고르지 않은 파트는 `parts` 에 없다. 요소가 없는 번호는
  `pids_missing` 과 `notes` 에 적고, 하나도 없으면 rc 1(아무것도 쓰지 않는다). `pids: []` 은 거절하고 `pids: null` 은 덱 전체다.
  `pids` 키가 둘이면 뒤의 것이 이긴다(YAML 과 같다).
  `max_triangles` 는 고른 뒤의 수에 건다. `skipped.line_elements` 는 덱 전체 수다(줄 요소는 파트를 가리지 않고 센다).
- 뺀 2차 파트(`skipped.second_order_pids`)는 이 실행이 본 파트만 적는다 — 파트별 갈래는 고른 파트, 바깥 갈래는 덱 전체(뺀 파트의
  면은 셈에 들지 않아 이웃의 맞닿은 면이 바깥이 된다).
- 실측(12-02 · `prlimit --as=8G` · 최대 RSS 는 덱 읽기가 정한다 — 갈래와 거의 무관하다)

| 덱 | 갈래 | 삼각형 | 시간 | 최대 RSS | `.bin` |
|---|---|---|---|---|---|
| 611 MB · 4,183,168 요소 | 파트별(전체) | 10,810,548 | 9.6 s | 2.0 GB | 209 MB(상한 20,000,000) |
| 〃 | `outer_only` | 5,741,748 | 8.0 s | 2.0 GB | 131 MB |
| 〃 | 파트별 `pids: [2004]` | 2,549,200 | 6.6 s | 2.0 GB | 58 MB |
| 464 MB · 2,945,892 요소 | 파트별(전체) | 7,853,600 | 6.4 s | 1.6 GB | 180 MB |
| 〃 | `outer_only` | 7,853,600 | 6.7 s | 1.6 GB | 180 MB |
| 〃 | 파트별 `pids: [2004]` | 1,950,720 | 5.4 s | 1.6 GB | 45 MB |

464 MB 덱은 바깥 갈래로도 줄지 않는다 — 파트끼리 절점을 나누지 않아(층이 접촉으로만 붙는다) 파트 사이 면이 0 이고, 층마다 제 겉이
덱의 바깥이다. 그런 덱은 `pids` 로 줄인다.

**산출 형식** — 받는 쪽이 이 꼴로 읽는다(바꾸면 `version` 을 올린다).

| `<output>_surfmesh.bin`(리틀 엔디언 · 빈틈 없음) | |
|---|---|
| 0–3 | ASCII `KRSM` |
| u32 · u32 · u32 · u32 | version = 1 · n_vertices · n_triangles · n_parts |
| f32[3 × n_vertices] | 위치 xyz |
| u32[n_vertices] | 꼭짓점의 덱 절점 번호 |
| u32[3 × n_triangles] | 꼭짓점 차례(셋씩) |
| u32[n_triangles] | 삼각형의 덱 요소 번호 |

꼭짓점은 낸 삼각형이 쓰는 절점만 처음 쓰인 차례로 모은다. 삼각형은 **pid 오름차순**이고 파트마다 한 구간이다.
`<output>_surfmesh.json` 은 `format` · `version` · `mode`(part_boundary · outer) · `pids_filter`(목록 또는 null) · `pids_missing` ·
`model` · `bin` · `bin_bytes` · `n_vertices` · `n_triangles` · `bbox_min` ·
`bbox_max` · `parts`(구간과 같은 차례 — `pid` · `title` · `kind`(solid · shell · tshell · mixed) · `n_elements` · `first_triangle` ·
`triangle_count` · `bbox_min` · `bbox_max`) · `faces`(`part_boundary` · `interfaces` · `degenerate`) · `skipped`(`line_elements` ·
`second_order_pids` · `unread_elements` · `second_order_reason`) · `notes` 다. 삼각형이 하나도 없는 파트는 구간 길이가 0 이고 bbox 가 null 이다.
파트 제목이 UTF-8 이 아니면(CP949 덱) 비 ASCII 바이트를 `?` 로 바꾸고 `notes` 에 적는다.

**거절(rc 1)** — 요소가 없다(리더가 읽지 않는 카드만 · 줄 · 점 요소만 있으면 그렇게 말한다) · 낼 삼각형이 없다(남은 파트가 없다 · 고른
파트에 바깥 면이 없다) · 삼각형 수가 `max_triangles` 를 넘는다(그 수를 말한다) · `pids` 가 고른 파트가 덱에 하나도 없다 · `pids` ·
`outer_only` · `max_triangles` 값을 읽지 못했다 · 두 산출 가운데 하나가 설정 · 모델 · 그 인클루드와 같은 파일이다.
거절이면 아무것도 쓰지 않는다 — 앞선 실행의 같은 이름 산출은 그대로 남는다. 쓰다 멈추면(열지 못함 · 디스크 참) 이 실행의 두 이름을
다 지운다 — 앞선 실행의 짝도 지워 새 `.bin` 과 옛 `.json` 이 섞이지 않는다(리뷰 12-02 — 예전엔 `.bin` 만 지웠다).

메모리 — 면을 해시 표 대신 정렬로 센다. 파트별 갈래는 파트마다 — 한 번에 쥐는 것은 가장 큰 (고른) 파트의 면 기록(면당 24 바이트)
이고, 바깥 갈래는 덱 전체의 면 기록을 한 번 정렬한다. 삼각형은 상한까지만 담는다. 실측(12-02 · 호스트 빌드 · `prlimit --as=8G`) — 권취 셀 덱 464 MB(2,945,892 요소 · 8 파트)가 **6.4 초 · 최대 RSS 1.6 GB** ·
삼각형 7,853,600 · `.bin` 180 MB. 611 MB 덱(4,183,168 요소 · 10 파트 · 파트 사이 면 4,435,200)은 삼각형이 10,810,548 개라 기본
상한에서 rc 1(9.7 초 · 아무것도 쓰지 않는다), `max_triangles: 20000000` 이면 9.6 초 · 2.0 GB · `.bin` 209 MB 다.
회귀는 `tools/regress/test_surfmesh.py` 다.

### 45.4 `stackdiagram` — 층 모식도

```
KooRemapper stackdiagram <config.yaml>    # <output>_stackdiagram.svg
```

파트별 **축 방향 범위**(사실상 AABB)만 쓰는 **모식도**다. 격자를 자르지 않는다. 그 거래로 두 가지를
얻는다 — **평면을 고를 필요가 없고**(`section` 은 축을 잘못 고르면 61파트 중 1개만 만난다),
**중립축·기하 중심면·굽힘강성이 층과 같은 그림에** 그려진다(§44.4 의 숫자가 그림이 된다).

대가는 **감긴 적층을 읽을 수 없다는 것**이다. 실측 — 감긴 덱 `wrapped.k` 의 세 파트가 z 범위가
전부 `0 ~ 1.0` 으로 **세 쌍 모두 겹친다.** 그릴 층 순서가 아예 없다.

**그래서 그 경우 그림을 내지 않고 거절한다.** 포개진 AABB 를 층처럼 쌓으면 층 순서가 거짓이
되는데 그림은 **완전히 그럴듯해 보인다.** 그 덱은 `section` 으로 잘라야 한다
(`force: true` 로 넘길 수 있지만 그림에 "믿지 말라" 고 적는다).

세 가지를 실측으로 배워 넣었다.

**① 감싸는 파트는 분수로 가르면 안 된다.** 적층 전체를 품는 케이스·탭은 층이 아니므로 갈라내
점선 외곽으로만 그린다. 처음엔 "전체 범위의 90% 이상을 차지하면 감싸는 것" 으로 했는데
배터리 덱의 케이스가 **88.4%** 라 간신히 빗나갔다 — 그리고 그 88.4% 의 분모는 셸 띠가 양 끝으로
삐져나와 늘어난 값이었다. 기준은 **"다른 층을 둘 이상 엄격히 품는가"** 다. 임의 상수가 없다.

**② `*MAT` 이 없어도 층은 그린다.** 실제 과제의 `*MAT` 은 `*INCLUDE` 안에 있다. 처음 구현은
E 를 못 읽어 배터리 덱을 **통째로 거절했다.** 층 모식도는 E 가 필요 없으므로 — 두께만 읽은 층도
그리고 **중립축만** 생략하고 그 사실을 그림에 적는다. 실측 배터리 덱에서 **그린 59층 중 35층은
E 를 읽고 24층은 두께만** 읽었다(그 밖에 감싸는 파트 2개를 갈라냈다 — 집계는 **그린 층** 기준이다.
`na.layers`/`geomOnly` 는 갈라내기 전 수라 그대로 적으면 37+24=61 로 층 수와 안 맞는다).
→ (2026-10-16) 리더가 **인클루드 닫힘까지** 읽게 되어 인클루드 안의 `*MAT` 도 E 로 읽는다(마스터 덱 실측 — `*MAT` 이
인클루드에만 있어도 중립축을 긋는다). 이제 중립축이 빠지는 것은 그 포함 파일을 못 찾았거나 카드에서 E 를 못 읽을 때이고,
콘솔·그림의 안내도 「포함 파일을 못 찾았나?」로 바꿨다. 위 배터리 덱 수(35/24)는 주 덱만 읽던 때의 실측이다.

**③ 셸 겹침은 정상이다.** 셸은 두께 띠를 가진 중간면이므로 솔리드와 겹치는 것이 당연하다.
거절하는 것은 **솔리드끼리** 겹칠 때뿐이고, 셸 겹침은 따로 세어 보고한다.

**④ 셸 두께는 요소 두께가 먼저다(2026-12-22).** `*ELEMENT_SHELL_THICKNESS` · `_BETA` · `_MCID` · `_COMPOSITE` 의 두께가 있으면 그것을, 없으면
`*SECTION_SHELL` T1 을 쓴다(`neutralaxis` 와 같은 값). `section` 은 자른 요소마다 제 두께로 띠를 그리고 매니페스트의 파트 두께는
잘린 길이로 잰 평균 · 출처 글에 범위를 적는다. 예전엔 섹션 T1 만 읽었다.

중립축·기하 중심면·굽힘강성은 `neutralaxis` 와 **같은 `computeNeutralAxis()`** 를 부른다 —
두 op 이 같은 덱에서 다른 숫자를 내면 그것은 방법 차이가 아니라 **결함**이고, 회귀가 그 둘을
맞대어 본다.

### 45.5 그림이 거짓말하지 않게 — 재서 막는 것

그림은 **조용히 틀리는 산출물**이다. 숫자는 틀리면 이상해 보이지만 그림은 그럴듯해 보인다.

| 함정 | 실측 | 막는 법 |
|---|---|---|
| **기본 평면이 거울면이다** | `at` 을 안 주면 bbox 중앙으로 자른다 — 좌우 반전 결함(`stackwrap` 의 Y 뒤집힘)은 그 평면에서 **두 단면이 완전히 같아** 보이지 않는다 | "기본 = bbox 중앙" 과 **거울면이라는 사실**을 콘솔에 적고 매니페스트에 `at_is_default_mid_plane` 를 싣는다 · 폭 양 끝도 `at:` 으로 한 칸씩 보라고 말한다 |
| **2차 솔리드가 육면체로 읽혔다**(2026-10-16 까지) | 리더가 노드 칸 앞 8개만 저장 → TET10 의 중간절점 넷이 코너 자리로. `convert type: tet10` 덱 단면 총면적 **0.19**(1차 원본 0.665) · **다각형 수는 둘 다 2개** · 노드를 8+2 로 쪼갠 덱이면 요소 둘이 **하나로** | (2026-10-17) 리더가 절점 칸을 **다** 읽고 코너를 제자리에 놓는다 — TET10 단면이 1차와 **같은 0.665** · 자유면 6면. 세 그림 op 은 코너로 그리고 그렇다고 말한다. **거절은 둘** — 코너 차례를 매뉴얼이 적지 않은 ELFORM 25~28 · 칸이 모자란 카드(8+2). 20절점 **육면체**(23)는 예전부터 1차와 단면이 **같다**(120 다각형·총면적 4.712178200) |
| 등축으로 그리면 층이 안 보인다 | 가로:최박층 **1:9,375** · 등축 1200px 에서 **0.081 px**(실측) | 비등방이 **기본** · **확대 축과 배율을 그림에 적는다** · 최소피처를 **픽셀로** 환산해 1.5px 미만이면 "보이지 않는다" 고 말한다 |
| 빈 단면 | — | 그림을 내지 않고 **까닭**을 말한다 |
| 마스터 덱에 기하가 없다 | 실제 과제 마스터가 **737B · INCLUDE 7 · PART 0** | (2026-10-16) **인클루드 닫힘까지 읽어 그린다**. 닫힘을 못 읽어 기하가 없을 때만 거절하며 **어느 파일을 지목해야 하는지** 열거한다 |
| CP949 파트 제목 | 그대로 쓰면 **XML 파싱이 통째로 실패**해 그림이 죽는다 | UTF-8 여부를 판정해 ASCII 로 내리고 `title_bytes_hex` 로 **무손실 복원**을 남기고 그림에 적는다 |
| 제어문자 | 하나만 있어도 SVG 가 안 읽힌다 | `?` 로 바꾸고 **바꿨다고 적는다**(지우면 사라진 줄 모른다) |
| 색이 호출마다 바뀐다 | — | Okabe-Ito 범주색을 **pid 로 고정** |
| 파트 수 절단 | — | **뺀 수를 적는다** |
| `*PART` 가 0개인 덱 | 요소 3,750 · PART **0** | `*PART` 수와 **요소가 참조한 PID 수**를 둘 다 낸다 |
| 와이어프레임 포화 | `ink_ratio` 임계 ≈ **33,000 HEX8** · 전체 모서리 **5.49** · 자유면 **1.94** | `ink_ratio` 를 계산해 1.0 을 넘으면 경고 |
| 삼각형을 솎으면 구멍이 뚫린다 | 실측 SVG 12.2MB | **솎지 않는다.** 크기를 말하고 MCP 5MB 상한을 알린다 |
| 축에 단위를 단다 | LS-DYNA 덱은 단위가 없다 | 주장하지 않는다 |

### 45.5a 2차 솔리드 — 코너로 그리고 잰다 (2026-10-17) · 그 전의 거절과 null (2026-10-11 · 10-16)

**(2026-10-17) 리더가 절점 칸을 다 읽는다.** 아래 거절과 null 의 뿌리(리더가 `*ELEMENT_SOLID` 절점 칸의 앞 8개만 담았다)를
고쳤다. 2차 요소의 덱 순서 전체 절점은 `Mesh::solidAllNodes`(2차 요소만 — 1차 덱은 메모리가 늘지 않는다)에 두고, 코너는
위상 표 자리에 놓는다 — TET10(ELFORM 16·17)은 N1..N4(매뉴얼 Fig 19-31)를 TET4 꼴로, 20·27·64절점 육면체(23·24·29)는 예전처럼
앞 8칸으로. 매뉴얼 꼴 TET10 둘(참값 부피 0.5 · 절점 14 · 고아 0 · 요소 2)로 다시 잰 값이다.

**(2026-12-23) 10 절점 카드는 섹션과 상관없이 사면체다.** 두 줄 카드의 절점 줄에 N9 · N10 이 차 있으면 섹션의 ELFORM 이 16 · 17 이 아니거나(10 · 13 · 1 …)
섹션이 없어도 TET10 으로 읽는다 — 절점이 8 개 이하인 꼴은 두 칸이 비고, 20 개 이상은 절점 줄이 더 온다. 이 전 판은 앞 8 칸을 육면체로 읽어 음수
야코비안과 틀린 부피 · 틀린 겉면을 냈고, load · boundary · split · hex20 · fillet · disconnect 가 그 위에서 돌았다(종료 코드 0). 섹션을 모르는데 절점 줄이
더 이어지는 카드는 2026-12-26 부터 카드의 꼴로 절점 수를 센다([§3.1](#31-yaml-공통-규칙-모든-op) (y)). 회귀 `test_tennode_any_elform.py`.

| 칸 | 2026-10-16 | 지금 |
|---|---|---|
| `section` 단면 총면적(`convert type: tet10` 덱) | 거절(그 전엔 0.19) | **0.665** — 1차 원본과 같다 |
| `surfview` 자유면 삼각형 | 거절(그 전엔 12) | **6** |
| `modelmeta` `volume` | null | **0.5** · `geometry_basis: "corners"` |
| `n_node` · `model.orphan_nodes` | null · null | **14 · 0** |
| `info` 고아 · 야코비안 | 「상한 4」 · 재지 않음 | 고아 줄 없음(0) · **Min 1 · Max 2**(6V) |
| `rebind_entities_after_remesh` | 2차 덱 거절 | 소속을 중간절점까지 본다 — 받는다 |

**남은 거절(그림 셋) · null(modelmeta)은 두 자리뿐이다** — 판정은 `figure::secondOrderSolidPids` 한 함수다.
- ELFORM 25·26·27·28(21·40절점 오면체 · 15·20절점 사면체) — `*ELEMENT_SOLID` Remark 2 는 H27·H64·P21·P40·T15·T20 의 절점 차례를
  「그림을 보라」로만 적고 `*SECTION_SOLID` Remark 16 은 「개발 중」이라 한다. 짐작한 코너로 그럴듯한 값을 내지 않는다.
  절점은 다 읽는다 — `n_node`·고아는 정확하다. 섹션이 덱에 없어 카드의 절점으로 가린 파트도 같고, 그때 `elform` 은 0 이다(2026-12-26 · [§3.1](#31-yaml-공통-규칙-모든-op) (y)).
- 절점 칸이 모자란 카드 — Card 2 는 N1..N10 열 칸 **한 장**이다. 노드를 8+2 로 쪼갠 덱은 둘째 줄을 다음 요소의 Card 1 로 읽는다
  (LS-DYNA 도 그렇게 읽는다 — 요소가 사라진다). 옛 한 줄 꼴(EID PID N1..N8)에 2차 ELFORM 을 준 덱도 같다(그 꼴은 4-8절점만 받는다).

`modelmeta` 의 `second_order` 는 이제 **2차 파트 전부**(16·17·23~29)에 참이고, 값을 믿을 수 있는지는 `geometry_basis`
(`corners` · `nodes` · null)가 말한다. `model.second_order_solid_pids` 의 항목에도 `geometry_basis` 가 붙는다.
★모서리 길이(`edge_len`)는 요소의 위상 정본 표(`topo::edgesOf`)로 잰다 — 예전 육면체 12모서리 사본은 TET4 꼴에서 n1–n3 을
빠뜨렸다(실측: 가장 긴 모서리 n1–n3 = 10.0 인 사면체의 max 가 9.055). 1차 TET4 파트의 `edge_len` 도 그래서 바뀐다.
`KFileWriter` 는 2차 요소를 전체 절점으로 쓴다(그 블록은 표준 두 카드 꼴) — 전체 절점이 없는 TET10 은 쓰지 않고 멈춘다.
회귀는 `test_secondorder_solid.py`(B·C'·G·H·I절 — 배포본에서 40항 FAIL) 다.

아래는 그 전의 기록이다.

그림 셋은 2차 솔리드(ELFORM 16·17·25~28)를 **거절한다.** 그런데 같은 덱에서 `modelmeta` 는
부피를 **아무 말 없이** 내고 있었다 — 실측 **−48.4%** 다. 같은 결함인데 한쪽만 막혀 있었다.

`modelmeta` 도 거절하게 만들지는 **않았다.** 그것은 인벤토리이고, 거절하면 TET10 덱의 메타
경로가 통째로 막혀 플랫폼이 그 파일을 아예 못 읽는다. 대신 **말하게** 했다.

| 자리 | 무엇 |
|---|---|
| 콘솔 | `[WARN]` + 어느 PID·ELFORM 인지 + "코너 8개만 본 값이라 틀린다(실측 −48.4%)" |
| `model.second_order_solid_pids` | `[{pid, elform}, …]` |
| `parts[].second_order` | 파트별 `true`/`false` |
| `conventions.second_order` | "그 파트의 volume·area_ext·proj·edge_len 을 **쓰지 말라**" |

★파트별 플래그를 **따로** 둔 이유 — 모델 수준 목록만 두면 파트 하나를 읽는 소비자가 못 본다.
④ 에서 `model` 블록이 래퍼에서 통째로 버려져 신호가 끊겼던 것과 같은 자리다. 그래서 이번에는
**네 자리를 한 번에** 이었다: CLI → `kfile_modelmeta` 래퍼 → 프런트 `ModelMeta`·`ModelPart`
타입 선언 → `FilePanel` 의 빨간 줄. 선언이 없으면 조용히 사라진다.

판정은 `figure::secondOrderSolidPids` **한 함수**다 — 그림 셋과 갈리면 어느 쪽을 믿을지 알 수
없다. 회귀는 `test_secondorder_solid.py` F절(1차/2차 양쪽 · 거짓 경보 없음)과
`backend/tests/test_orphan_node_signal.py`(래퍼·파트 플래그·규약 문구) 다.

**(2026-10-16) 적기만 해서는 모자랐다 — 틀린 숫자를 내지 않는다.** 플래그를 **안 읽는** 소비자가
둘 있었다 — DataHub 적재(`tools/kr2datahub.py`)와 리스크 앱 어댑터. 둘 다 그 부피를 그대로 실었다.
그리고 틀리는 칸이 넷보다 많았다. 매뉴얼 꼴 TET10 둘(참값 부피 0.5 · 절점 14 · 고아 0 · 요소 2)로 잰 값이다.

| 칸 | 옛 값 | 지금 |
|---|---|---|
| `volume`·`area_ext`·`proj`·`edge_len` | 0.257812 (−48.4%) 등 그럴듯한 숫자 | **null** + `geometry_reason` |
| `mass`·`mass_basis` | volume×rho | **null** + `mass_reason` |
| `n_node` | 12 (n9·n10 을 못 본다) | **null** |
| `model.orphan_nodes` | 2 — **거짓 고아** | 0 이 아니면 **null** + `orphan_nodes_reason`(센 값은 상한) |
| `n_elems`·`bbox` | 맞다 | 그대로 |

고아 수를 통째로 버리지 않은 까닭 — 잘라 읽기는 참조를 **줄이기만** 하므로 센 고아 ≥ 참 고아다. 그래서
센 값이 0 이면 0 이 참이다. bbox 는 코너 넷이 앞 8칸에 다 있어 직선 변이면 맞다(곡선 변의 중간절점은
보지 않는다). 저장소 덱 500장으로 옛·새를 대조했다 — 1차 덱 498장은 새 null 칸 둘을 빼면 같고, 다른 둘은
2차 덱(`examples/tet10`·`examples/elform` case b)의 그 칸들뿐이다. 회귀는 같은 파일 F·G절이다.

`info` 도 같은 뿌리였다 — 저장소 예제 `examples/tet10/tet10_result.k` 에서 고아 0 인데 **「Orphan nodes: 4」**,
코너 부피가 둘 다 +1/6 인데 **「Negative Jacobian elements: 2」** 를 아무 말 없이 냈다. 지금은 같은 판정으로
경고하고, 고아 줄에 **상한**이라 달고, 그 파트의 야코비안은 셸처럼 **재지 않는다**(H절). 저장소 덱 500장의
`info` 출력도 옛·새를 대조했다 — 498장은 글자 그대로 같고, 다른 둘은 그 2차 덱의 그 줄들뿐이다.

### 45.5b 꼬리말이 캔버스 **밖**에 찍히고 있었다 (2026-10-11)

`stackdiagram` 의 꼬리말은 `height - 40` 에서 14px 씩 내려갔다. '바닥 처리' 줄이 생기는
**네 줄짜리** 그림에서 마지막 줄이 **`y=702`(높이 700)** 에 찍혀 **사라졌다.** 그리고 첫 줄이
맨 아래 막대와 겹쳤다. 그림은 그대로 나오고 rc=0 이라 **수를 보는 관문으로는 절대 안 잡힌다.**

고친 방식 — 꼬리말 띠(`footH = 14×4 + 6`)를 **먼저 떼고** 그림 높이를 그만큼 줄인다.
줄 수에 따라 그림 높이가 달라지면 같은 덱의 그림이 미묘하게 달라지고 그 차이를 '모델이
달라졌다' 로 읽는 사람이 생기므로, **항상 네 줄 자리**를 비워 둔다.

★관문을 좌표로 바꿨다 — `test_stackdiagram.py` G절이 SVG 의 **모든** `y`·`cy`·`x`·`cx` 를
캔버스와 비교한다(세 크기에서). 옛 코드로 되돌리면 세 크기 전부 빨갛다(`y=702 > 700`,
`y=402 > 400`, `y=1002 > 1000` — 실측). **수를 세는 관문은 자리를 못 본다.**

### 45.6 전달 — MCP·프런트

MCP `mesh_section_figure` 가 한 번의 호출로 그림과 **매니페스트 숫자**를 돌려준다.
**챗·LLM 은 픽셀을 못 본다**(이미지는 파일/URL 로 치환된다) — 그래서 그림의 요지를 **텍스트로**
함께 준다: 축과 **왜 그 축인지** · 파트 맞음/전체 · ε 비킴 · 확대 배율 · 최소피처와 px ·
파트별 두께와 **그 출처**. **다각형은 돌려주지 않는다**(286k 요소 덱 JSON 이 455KB 다 — 텍스트가
길면 챗이 URL 을 잘라 **그림이 사라진다**).

세 그림이 다 MCP 로 나간다 — `mesh_section_figure`(§45.2) · `mesh_surface_figure`(§45.3) ·
`mesh_stack_diagram`(§45.4). 도구가 54개가 됐다. 뒤의 둘은 **JSON 매니페스트가 없다** — 그림의
요지 숫자가 콘솔에만 있으므로(자유면 비율·등진 삼각형 수·ink_ratio·층 수·감싸는 파트·겹침 쌍
수·바닥 처리한 층) 잡 로그를 `report` 로 실어 보낸다. 그것이 그 둘의 매니페스트다.

그리고 **실패에 로그 꼬리를 붙인다.** `stackdiagram` 의 rc=1 은 고장이 아니라 **판정**이다 —
포개진 적층을 일부러 거절하고 `section` 을 쓰라고 말한다. 그 까닭이 로그에만 있으므로 붙이지
않으면 호출자는 "실패" 만 보고 **왜** 를 못 본다.

프런트는 잡 산출물의 `.svg` 에 "그림 보기" 를 붙인다. **`<img>` 로만 띄운다** — 그 경로에서는
SVG 안 스크립트가 **실행되지 않는다**. `dangerouslySetInnerHTML`·`<object>`·`<iframe>` 으로
바꾸면 저장형 XSS 가 된다. 번들은 **+2,988 bytes(+0.32%)** 이고 **새 npm 의존성은 0** 이다.

Claude 의 시야에 PNG 를 넣는 것은 2차다 — Claude API 는 SVG 를 이미지 입력으로 받지 않고, PNG 에
한글 파트 이름을 그리려면 폰트 래스터라이저(matplotlib + 나눔고딕)가 필요하다.

### 45.7 CAD 어법 중 버린 것

**은선 투영** — 은선 제거의 결과로 남는 "보이는 선" 은 결국 자유면 모서리 89,292개인데 그것은
면을 **세기만** 해서 2.25초에 나온다. 투영도 깊이정렬도 필요 없고, 자유면 모서리만 그려도
`ink_ratio` 가 0.68 로 포화 근처다. 대체물은 **특징 모서리**(이면각) → O(10²~10³).

**단면 위 최소거리 치수** — 정합 메시에서 인접 층은 **절점을 공유**하므로 최소 간극이 구조적으로
**정확히 0** 이다(`modelmeta` 가 두 계면 모두 `gap_min: 0`). 재면 언제나 0 이고 뜻이 없다.
대체물은 **층 두께와 `R−z`** — 둘 다 닫힌식으로 안다.

**전체 와이어프레임** — `ink_ratio` 임계가 약 33,000 HEX8 이다. 배터리 273,600 요소는 5.49 로
픽셀마다 평균 5.5번 칠한다.

---

---

*KooRemapper v1.8.0 | 이 문서는 모든 구현 기능을 포함합니다.*

## 46. 요소 위상은 **한 곳**에서 나온다 (`topo::facesOf` · `edgesOf`)

사용자 요청 — "op 도 고쳐야 할 건 다 고쳐야지. 다 **정합성 높은** 솔루션으로 잘 해봐."

`extract-surface` 가 사면체에서 틀린 것은 증상이고, 원인은 **같은 지식이 여섯 벌로 흩어진
것**이었다.

| 사본 | 어디 | 맞았나 |
|---|---|---|
| ① | `include/core/Element.h` 의 고정 **육면체** 표 | **틀렸다** (소비자 11곳이 이걸 썼다) |
| ② | `src/commands/surfview.cpp` 의 종류별 면 표 | 맞다 |
| ③ | `src/commands/section.cpp` 의 종류별 모서리 표 | 맞다 |
| ④ | `src/assembly/ModelAssembler.cpp` 의 손으로 적은 사면체 면 표 | 맞다 |
| ⑤⑥ | 같은 파일 한 함수 쌍의 육면체 면·모서리 사본 둘 | 맞다(육면체 한정) |

지식은 ②③④에 **이미** 있었는데 공유되지 않아서 ①을 쓰는 열한 곳이 전부 틀린 답을 받았다.
그것이 이 캠페인에서 배운 모양이다 — **고칠 것은 증상이 아니라 사본의 개수다.**

### 46.1 무엇이 틀렸나 (실측)

**① TET4 의 자유면.** TET4 는 `[n0..n3, n3, n3, n3, n3]` 로 저장되므로 육면체 표를 쓰면
면 0 → `[n0,n3,n3,n3]`(선), 면 3 → `[n3,n2,n3,n3]`(선), 면 4 → **네 꼭짓점을 모두 지나는
사변형**(사면체에 없는 면)이 되는데 옛 퇴화 판정(`fn[0]==fn[1] && fn[2]==fn[3]`)이 **셋 다
통과시켰다.** 그래서 `extract-surface` 가 TET4 한 개에서 5면을 내고 **진짜 면 둘이 빠졌다.**

**② 세그먼트 감김이 한 면 안에서 섞였다.** 옛 육면체 표는 단위 육면체로 재면 6면 중
**3면(f0·f3·f4)이 안쪽**이었다. 자유면 감김을 그대로 `*SET_SEGMENT` 로 내보내는 곳에서 —

| op | 전 | 후 |
|---|---|---|
| `load` | 세그먼트 5000개 → 바깥 2500 · **안쪽 2500** (정확히 절반) | 5000 / 0 |
| `contact` | 세트 4개가 **모두** 섞였다 (3/2 · 2/3 · 3/2 · 2/3) | 네 세트 전부 일관 |

LS-DYNA 에서 세그먼트 법선은 접촉 방향과 압력 부호를 정한다. **한 면 안에 두 방향이 섞인
것은 어느 규약을 쓰든 틀렸다.**

### 46.2 통합의 제약 — 실측이 두 번 막았다

②의 감김을 그대로 가져왔더니 둘이 깨졌다. 둘 다 **면 테이블의 모양에 매달린 다른 지식**이었다.

**면 인덱스 순서를 바꿀 수 없다.** `getFaceAxis`/`getFaceDirection`/`getOppositeFace` 와
`StructuredGridIndexer` 가 인덱스를 **산술**한다(`axis = fi/2`, `dir = fi%2`) — 순서가
`(i-, i+, j-, j+, k-, k+)` 라는 규약이 코드에 박혀 있어서 순서를 바꾸면 격자 좌표 전파가
**조용히** 틀린다.

**각 면의 시작 꼭짓점도 (그때는) 바꿀 수 없었다.** `modelmeta` 부피가 사변형을 `v0-v2`
대각으로 쪼개서 시작점이 돌면 대각이 바뀌었다. 실측 `examples/bendtwist/bendtwist_bent.k` 에서
**31200.37 → 31995.26**(+2.55%)로, 참값 31158.69 대비 오차가 0.13% → 2.69% 로 **20배 나빠졌다.**

그래서 **순서와 시작 꼭짓점을 그대로 두고 순회 방향만** 뒤집었다(면 0·3·4). 6면 모두 바깥이면서
인덱스 산술과 대각이 보존돼 bendtwist 부피가 31200.4 로 복귀했다.

### 46.2a 그런데 그 제약은 **피한 것**이었다 — 원인을 고쳤다 (2026-10-06)

시작점을 보존한 것은 "지금과 같아짐" 을 성공으로 본 것이고, 그 밑에는 **"옛 값 = 맞는 값"
이라는 검증 안 한 전제**가 있었다. 독립으로 8점 가우스 적분을 짜서 재 보니 **옛 값이 틀려
있었다.**

| 사변형 분할 | bendtwist 총부피 | 참값 대비 |
|---|---|---|
| `v0-v2` 대각 2분할 (옛) | 31200.367738 | **+0.1338 %** |
| **면중심 4분할** (지금) | 31158.686789 | **-0.0000 %** |
| 8점 가우스 (참값) | 31158.686789 | — |

`mm_elementVolume` 이 사변형 면을 면중심 `fc` 로 **4분할**한다(`(v_i, v_{i+1}, fc)` 네 개).
그러면 ⓐ 값이 표의 **시작 꼭짓점과 무관**해지고 ⓑ 삼선형 육면체의 **정확한** 부피가 된다
(시작점을 돌려도 31158.686789 로 같다). 그래서 **시작 꼭짓점 제약은 이제 없다** — 앞으로 위상
표를 손대도 이 숫자가 흔들리지 않는다. 남은 제약은 §46.2 의 **면 인덱스 순서** 하나다.

★여기서 배운 것. **제약을 피하는 수선과 제약을 없애는 수선은 다르다.** 전자는 지금이 틀렸을 때
틀린 채로 고정한다. 그리고 "참값" 을 적을 때 그것이 **측정인지 추정인지** 구분해야 한다 —
비정규 쐐기의 "참값 0.5" 는 내 추정이었고, 32점 가우스로 재니 **0.25** 였다(4분할이 거기서도
오차를 +55.6% → +11.1% 로 줄였다).

### 46.3 PENTA6 는 `type` 만 보고 쐐기 표에 꽂으면 안 된다

리더는 쐐기를 **8패턴**으로 알아보면서 `n2=n3, n6=n7` 로 **정규화하는 것은 k축 둘뿐**이고
나머지 여섯은 재정렬 없이 PENTA6 로만 표시한다. 쐐기 표는 정규형만 맞으므로 그 꼴에 쓰면
요소의 면이 아닌 **대각 절단면**이 나온다 — 실측으로 면이 5개가 아니라 **4개**가 됐다(하나를
잃었다). 그래서 `Element::topoType()` 이 `n2==n3 && n6==n7` 을 확인해 아니면 **축퇴를 흡수하는
육면체 표로 떨군다.** 그 폴백은 **모든 진입점**에 걸려야 한다 — 처음에 `surfview`·`section` 이
`topo::facesOf(elem.type)` 를 직접 불러 비켜 갔고, 정본이 하나여도 **진입점이 둘이면 거기서
정합성이 깨진다.**

### 46.4 압출은 짐작을 그만뒀다

`extrudeToSolid` 가 "감김을 뒤집을까" 를 `direction` 의 **우세 성분 부호**로 짐작했다. 면 감김을
보지 않으므로 입력 감김이 바뀌면 조용히 뒤집힌다 — 감김을 일관시키자 `offset` 이 음의 야코비안
**100개**를 냈다. `Validator::hex8CenterJacobian` 을 순수 함수로 빼서 **잣대를 하나로** 만들고
`uprightHex` 가 그것으로 **재서** 상·하 절점을 맞바꾼다(기하는 그대로, 부호만 뒤집힌다).

⚠ 이것은 통합이 만든 회귀만 고친 것이 아니다 — **옛 바이너리도** 같은 상자에서 음의 야코비안
**24개**를 냈다. 짐작이 애초에 틀려 있었고, 감김이 섞여 있어서 우연히 가려져 있었다.

### 46.5 여기 소관이 아닌 것

'마주보는 면 **쌍**'(`ModelAssembler` 의 `FacePairDef`, `merge.cpp` 의 `facePairs`)은 이 표로
바꾸면 **안 된다.** 그쪽은 `botLocal[i]` 와 `topLocal[i]` 가 **모서리로 대응**해야 하는
구조이고(압출 방향 판정), 바깥 감김으로 바꾸면 아래·위 면의 순회 방향이 서로 반대가 되어 그
대응이 깨진다. 표가 비슷해 보여도 **다른 지식**이다.

### 46.6 왜 회귀 69개가 전부 초록이었나

이 결함들을 **아무 시험도 못 박지 않았다.** 면 집합도, 감김도, 압출 뒤 야코비안도, 부피가
표의 모양에 매달렸는지도 보지 않았다. `tools/regress/test_element_topology.py` 가 그 자리를
막는다 — 사면체 자유면이 4개·사변형 0개·진짜 네 면·선 없음·전부 바깥, `surfview` 와 일치,
세그먼트 감김이 섞이지 않음, 압출 뒤 뒤집힌 솔리드 0개, 비정규 쐐기가 5면, 면적 0 삼각형을
솎고 **센다**, 부피가 8점 가우스 참값과 맞음.

각 절은 **그 절이 고친 것 이전** 바이너리에서 실패하는지 실측으로 확인했다 — A·B 7건
(통합 전) · D 2건(압출 수정 전) · E 3건(폴백 진입점 수정 전) · F 1건(면중심 4분할 전, 31200.4
로 걸린다). 한 바이너리로 13건을 한꺼번에 재현할 수는 없다(수정이 순차였다).

### 46.7 겉면 열쇠도 한 곳이다 (`topo::faceKey` · 2026-12-19)

겉면은 「요소 하나에만 나온 면」 이다. 면을 세는 열쇠를 절점 번호 **정렬만**으로 지으면 틀린다 — `getFaceNodeIds` 는 삼각 면을 `[a,b,c,c]` 로 주고
**어느 꼭짓점이 겹치는지가 요소마다 다르다**(사면체 `(1,2,3,4)` 의 면 → `[1,3,2,2]`, 이웃 `(1,3,2,5)` 의 같은 면 → `[1,2,3,3]`). 정렬하면
`{1,2,2,3}` · `{1,2,3,3}` 이라 같은 안쪽 면이 다른 두 면이 되고, 둘 다 「한 번만 나온 면」 이라 겉면으로 세어진다. `topo::faceKey` 는 정렬한 뒤
겹친 번호를 하나로 걷는다(삼각 면은 세 꼭짓점 · 남는 칸 0) — offset 이 2026-12-04(D13)에 이 꼴로 고쳤고, 12-19 에 겉면을 뽑는 넷(assemble 의
boundary · load · contact · rbe 가 쓰는 `ld_extractSurface` · contact 명령과 modelmeta 의 `ct_extractSurface` · extract-surface 명령 · assemble 의
extract_surface)과 D1 의 2차 면 중간절점 찾기가 같은 열쇠를 쓰게 했다. 회귀 `test_surface_face_key.py`(두 사면체 · 사면체 + 쐐기 · 육면체 + 쐐기 ·
10 절점 사면체 × boundary · load · rbe · contact 둘 · extract-surface 둘) · 단위 `Element_FaceKey_맞닿은_사면체의_같은_면`.

**disconnect** 의 사이 면 찾기도 같은 열쇠다(2026-12-19 · 사용자 결정 F1 (나)). 예전엔 사면체 길이 「가장 큰 번호를 넷째 칸에 겹친다」 로, 육면체 길(쐐기 ·
축퇴 육면체)이 정렬만으로 열쇠를 지어 쐐기의 겹친 꼭짓점이 가장 큰 번호가 아니면 사면체와 맞닿은 면을 못 찾았다(czm · mefem — 쐐기 `2 3 1 1 7 8 6 6` +
사면체 → 「no inter-part faces found」 종료 코드 1 · 같은 기하의 쐐기 `1 2 3 3 6 7 8 8` 은 면 1). 정본 열쇠는 꼭짓점이 둘 이하인 「면」(쐐기의 접힌
면 `[c,f,f,c]`)을 선으로 보고 뺀다 — 예전엔 두 파트의 쐐기가 접힌 모서리 하나만 나눠도 그것을 사이 면으로 보아 넓이 0 의 접착 요소를 지었다(종료 코드 0 ·
이제 「no inter-part faces found」). 회귀 `test_surface_face_key.py` F-9 · F-10.

⚠ **육면체 전제 — 남은 자리**(사용자 결정 F1 (나) — 고치지 않고 적는다) — replace 의 `simple_bent` 윗면 뽑기(설계가 육면체 기준 덱 「3D HEX8
reference」)와 `ConnectivityAnalyzer` 의 이웃 면(map 의 구조 격자)은 아직 정렬만 한 열쇠다. 두 곳 모두 육면체만 받는 자리라 삼각 면이 오지 않는다 —
사면체 · 쐐기를 넣으면 맞닿은 삼각 면을 다른 면으로 볼 수 있다. `simple_bent` 는 그래서 셸이 한 장으로 이어지지 않으면 종료 코드 1 로 멈추고 `extract-surface` → `shell_bent` 를
말한다(2026-12-26 — 전엔 찌그러진 모양을 종료 코드 0 으로 냈다 · 회귀 `test_simple_bent_geometry.py` S-6).

---

## 47. `cleanup-nodes` — 아무도 참조하지 않는 절점

```
KooRemapper cleanup-nodes <config.yaml>
```

`*NODE` 는 정의하는데 덱의 어느 것도 가리키지 않는 절점을 찾아 **분류를 보고하고**(기본),
요청하면 지운다. 지운 절점을 `*SET_NODE_*` 멤버에서 빼고, 쓴 덱을 **되읽어** 증명한다.

### 47.1 왜 이 op 이 필요했나 — 어려운 부분은 '찾기' 가 아니다

현장 보고(CAE그룹 요청서 v1.0, 2026-10-10): Q8 Close 덱에서 **기기 두께가 14.55 mm 인데
`*NODE` bbox 가 67.50 mm** 로 나와 낙하판이 기기에서 **53 mm 밖**에 생겼다. 충돌이 아예
없으니 전각도 낙하가 통째로 무효다. 원인은 고아 절점 118,568개였다(§11 의 경고가 이것이다).

요청자는 이 일을 덱 밖에서 한 번 시도했고 **실패했다** — "비-`*NODE`/`*ELEMENT_` 줄에서
8칸·10칸·공백 분리로 숫자를 전부 긁었더니 118,568개 **전부가 참조됨**으로 나왔다."

★그 실패의 원인은 '숫자를 긁은 것' 자체가 **아니다.** `*SET_NODE_*` **블록까지 긁은 것**이다.
운영 덱에는 보통 '전체 절점' 세트가 있고, 그 블록은 모든 절점 ID 를 **글자 그대로 담는다.**
그것을 참조로 세면 고아가 하나도 남지 않는다. 그래서 이 op 의 규칙은 이렇다.

| 무엇 | 참조로 세나 | 왜 |
|---|---|---|
| 요소 연결성 | **센다** | 그 절점이 형상이다 |
| `*SET_NODE_*` 멤버십 | **세지 않는다** | 전체 절점 세트가 고아를 전부 덮는다 |
| 세트를 **이름하는** 카드 | **센다 — 전이로** | CNRB 는 절점을 `NSID` 로 가리킨다(그 덱의 71건) |
| 그 밖 모든 키워드 | **센다(과포함)** | '내가 이해한 것만 지운다' |

세 번째 줄이 없으면 반대로 깨진다. `*CONSTRAINED_NODAL_RIGID_BODY` 는 절점을 직접 적지 않고
절점 **세트**를 가리키므로, 세트 멤버십을 버리고 끝내면 CNRB 가 묶는 절점이 삭제 후보가 된다.
그래서 **세트를 이름하는 카드가 있으면 그 세트의 멤버를 남긴다.**

### 47.2 `mode` 세 단계

| mode | 덱을 쓰나 | 모르는 키워드가 가리킨 절점 | 못 읽은 `*INCLUDE` |
|---|---|---|---|
| `report` (기본) | **아니오** | 남긴다 | 경고하고 계속 |
| `safe` | 예 | 남긴다 | **거절(rc=1)** |
| `force` | 예 | **지운다**(수를 적는다) | 경고하고 계속 |

**기본이 `report` 인 이유** — 지우는 쪽이 기본이면 사고가 조용하다. 분류를 먼저 보고
`mode: safe` 를 한 줄 적는 것은 쉽지만, 지워진 덱을 되돌리는 것은 어렵다.

★`safe` 의 뜻은 '**내가 이해한 것만 지운다**' 다. 이 op 이 모델링하지 않는 키워드도 **전수
훑어서**, 삭제 후보와 같은 정수를 칸에 갖고 있으면 그 절점을 남기고 `unknown_keyword_kept`
에 적는다(거절이 아니라 보고). 그러므로 **안전을 만드는 것은 `keep_referenced_by` 목록이
아니라 전수 훑기다.** 목록은 "이건 추측이 아니다" 를 말하고 `mode: force` 에서만 갈라진다.

### 47.3 `*INCLUDE` 를 읽는다

인클루드를 읽지 않으면 그 안이 쓰는 절점을 고아로 보고 지운다 — **조용하고 치명적이다.**
그래서 참조 집계는 `*INCLUDE` 를 따라 들어간다. 따라가는 규칙은 다른 op 과 **같은 정본**(`include_closure`)이다 — `␣+` 로 이은 이름 · 한 카드에 이름 여러 장 · 인클루드 안 `*END` 는 그 파일만 끝낸다 · 중첩 16단까지 · 순환은 한 번만 · 주 덱 폴더 먼저, 경로 없는 이름만 `*INCLUDE_PATH`. 덱을 담지 않고 파일마다 흘려 읽는 것은 그대로다.
(2026-10-17 전에는 이 op 만 자기 재귀를 돌았다 — 8단까지만 내려가면서 9단째 파일을 「read」로 세고 **훑지 않아**, 거기 요소가 쓰는 절점을 고아로 지웠다(safe · rc 0 · 되읽기 검증도 같은 길이라 못 잡았다). `␣+` 이음 이름은 못 찾아 거절했다.)

- 인클루드 **안에 정의된** 절점은 **지우지 않는다**. 주 덱만 다시 쓰므로 지울 수가 없고,
  지울 수 없는 것을 삭제 가능으로 세면 수가 거짓이 된다.
- `*INCLUDE_TRANSFORM` 같은 **변종은 본문을 읽지 않는다**(ID 를 변환하므로 다른 문제다).
  센 것과 못 센 것을 `deck.include_variants_unread` 로 구분해 적는다.
- `mode: safe` 는 못 읽은 인클루드가 하나라도 있으면 **쓰지 않는다** — 없는 파일 · 따라가지 않은 변종 · 16단을 넘은 중첩(보고서 `deck.include_depth_cut`).
- `output` · `report` 가 읽는 덱(주 덱 · 인클루드)과 같은 파일이면(철자가 달라도 · 하드 링크도) **거절**한다 — 고쳐 쓰기는 산출을
  열어(잘라 비워) 놓고 주 덱을 다시 흘려 읽는다. 2026-11-07 전엔 같은 파일이면 입력이 0 바이트가 되고 되읽기도 빈 덱을 보아 rc 0 이었다.
  설정 YAML · 따라가지 않는 변형 인클루드(`*INCLUDE_TRANSFORM` …)의 파일도 덮지 않는다 — 산출 덱은 그 변형 카드를 그대로 실으니
  덮으면 산출이 가리키는 파일이 사라진다(재검토 R3 과 같은 규칙 · 회귀 M 절).
- ★**파일 맨 앞의 UTF-8 BOM 은 건너뛴다**(설정 YAML · 주 덱 · 인클루드 · 산출에 싣지 않는다 — 2026-11-21). 인클루드 닫힘은 전부터 BOM 을
  뗐는데 이 op 이 제 손으로 파일을 걷는 다섯 자리(섹션 훑기 · 참조 훑기 · 상자 재기 · 고쳐 쓰기 · 설정 읽기)는 떼지 않았다. BOM 으로 시작하는
  인클루드의 첫 줄이 `*PART` 면 **rc 0 으로 쓰이는 절점 둘을 지웠고**(보고 `used_by_elements` 20 → 18), 첫 줄이 `*ELEMENT_SOLID` 면 보고가
  `used_by_elements 0` 이었으며, 첫 줄이 `*NODE` 인 인클루드와 BOM 붙은 설정은 rc 1, 주 덱의 BOM 은 산출에 그대로 실렸다. 지금은 BOM 이
  있든 없든 rc · 보고 · 산출 바이트가 같다(회귀 N 절 여섯 꼴).
- **번호처럼 읽히는 파트 제목**(2026-12-26) — 제목이 `2         1` 이어도 제목이다. 이 전 판은 이 op 과 메시 리더가 그 줄을 「파트 2 · 섹션 1」 로 읽어 20 절점 파트의 섹션을
  잘못 짚었고, `safe` 가 요소가 쓰는 절점을 지웠다(rc 0). 회귀 `test_part_card_places.py` C.

### 47.4 되읽기 검증 — 이 op 의 유일한 강한 증거

수를 세는 것은 전제 위에 있지만, **쓴 덱을 다시 읽어** 확인하는 것은 전제가 없다.

- 요소가 참조하는 절점이 전부 정의되어 있는가 (`undefined_by_elements`)
- `*SET_NODE` 멤버가 전부 정의되어 있는가 (`undefined_set_members`, LS-DYNA `Error 10233`)
- 그 밖의 까닭으로 지킨 절점 — keep 키워드 · 모르는 키워드 · 못 읽는 세트 변종 · 칸으로 못 읽은 보 족 줄의 정수 — 가운데 **입력에 있던
  절점**이 산출에도 있는가 (`undefined_kept` · 2026-11-22 — 전엔 요소 · 세트 멤버만 되읽었다. `force` 는 모르는 키워드를 일부러 존중하지
  않으므로 그 몫은 세지 않는다)

하나라도 0 이 아니면 **rc≠0** 이다. `prune_sets: false` 로 일부러 깨면 그 자리에서 잡힌다 —
회귀 B-11·B-12 가 그것을 못 박는다(검증이 늘 0 을 내는 장식이 아니라는 증거다).

보 `_WARPAGE` 의 SN1 · SN2(스칼라 절점 — §48.7)는 `*NODE` 번호면 그 절점을 지키고, `*NODE_SCALAR` 에 정의되었으면 되읽기가
그 정의를 본다(미정의로 세지 않는다 — 스칼라 절점 줄은 지울 후보가 아니다).

보 족 줄이 두 가지로 읽혀 갈리면(§48.7 — 안전띠 SLEN 을 8칸에 쓴 줄) 다른 읽기만 말하는 절점도 지우지 않는다 —
리포트 `nodes.used_only_by_other_reading` 이 그 수다(`used_by_elements` 는 하나로 읽은 칸의 수). 되읽기는 그 절점 가운데
**입력에 있던 것**만 본다(다른 읽기가 지어낸 번호는 원래 없던 절점일 수 있다).

보 족 줄의 쓰는 칸(EID · PID · 절점)에 빈칸이 끼어 칸으로 읽지 못하면(공백으로만 가른 줄 `13 9 201 202 …` — 정수 폭 읽기도 들지
않는다 · §48.7) 그 칸의 절점은 세지 못한다 — 열 자리에서 나온 값은 한 읽기만 말하는 절점으로 친다(`used_only_by_other_reading` · 공백으로
가른 번호의 조각일 수 있어 되읽기가 미정의로 세지 않는다 — 그 전엔 「21634837」 의 조각 634837 을 쓰는 절점으로 세어 rc 1 로 끝났다 · 여섯째
검토 퍼즈). **조용히 넘기지 않는다**(2026-11-08 사용자 결정) — 줄마다 「파일:줄 키워드」 를 [WARN] 으로 대고(리포트 `warnings` 에도),
그 줄의 정수 가운데 덱의 절점 번호는 **지우지 않는다**(리포트 `kept_by` 의 `"(unreadable beam-family lines)"` · 모드와 상관없이 ·
지키기만 — 번호 매기기 · PID 에는 쓰지 않는다). 그 전엔 공백 토큰 읽기가 그 절점을 지켰는데, 토큰을 읽기에서 뺀 뒤로는 safe 가 그
절점을 말없이 지울 수 있었다.

### 47.5 리포트 — `bbox_before`/`bbox_after` 는 장식이 아니다

```json
{
  "nodes": { "defined_main": 13366933, "used_by_elements": 13248365,
             "unreferenced_candidates": 118568, "deletable": 118529, "deleted": 118529 },
  "kept_by": { "*CONSTRAINED_NODAL_RIGID_BODY": 71 },
  "unknown_keyword_kept": [ { "keyword": "*ELEMENT_BEAM", "nodes": 12 } ],
  "bbox_before": { "min": [...], "max": [...], "size": [...] },
  "bbox_after":  { "min": [...], "max": [...], "size": [...] },
  "sets_pruned": [ { "sid": 9000, "removed": 118529, "kept": 13248404 } ],
  "verify": { "undefined_by_elements": 0, "undefined_set_members": 0, "undefined_kept": 0 }
}
```

두 bbox 를 나란히 두는 것이 이 op 이 생긴 까닭이다 — 67.50 중 얼마가 **애초에 형상이
아니었는지**가 거기서 보인다. 콘솔도 어느 축에서 얼마나 줄어드는지 한 줄로 말한다.

> ⚠ 위 JSON 의 수(118,568 / 71 / 118,529)는 **요청서가 보고한 값**이고, 2.32GB Q8 덱이 이
> 개발 호스트에 없어 **이 도구로 재현하지 못했다.** 회귀(`test_cleanup_nodes.py`)가 못 박는
> 것은 분류의 *수*가 아니라 분류의 *규칙*이며, 픽스처는 합성이다 — **실제 덱 미검증**.

### 47.6 칸 폭 — 고정폭을 **먼저** 읽는다

`*NODE`·`*ELEMENT_*` 는 `*KEYWORD` 가 정한 폭(8 / `i10=y` 10 / `long=y` 20)이나 키워드 줄
접미사(`%` `+` `-`)를 따르고, `*SET_*` 는 I10(long 이면 I20)이다. 고정폭으로 **먼저** 읽고,
칸 하나에 두 수가 들어 있을 때(= 덱이 실제로 어긋났을 때)**만** 공백으로 되돌린다. 보 족 줄(§48.7)은 공백으로 되돌리지 않는다 —
칸으로 읽지 못하면 줄을 대고 그 줄의 정수를 지킨다(§47.4).

★순서를 뒤집으면 요청서 §6 의 사고가 재현된다 — 절점 ID 8자리가 8칸을 꽉 채우면 공백이
사라지고, `split()` 이 그 줄을 한 토큰으로 읽는다. **실측으로 재현했다**: 그 순서로 바꾼
바이너리는 `used_by_elements` 를 8 이 아니라 **0** 으로 세고, 요소가 쓰는 절점 8개를 전부
삭제 가능으로 분류했다(회귀 C-1·C-2 가 그 자리를 지킨다).

### 47.7 카드 줄 수는 `elementCardSpan` **한 곳**에서 나온다

고차 솔리드(ELFORM 23 등)는 절점 카드가 **여러 줄**이다. 그 판정 사다리는
`include/parser/ElementCardLayout.h` 의 `elementCardSpan` 하나뿐이다 —
`ModelAssembler::ecBuildIndex` 안에만 있던 것을 이 op 이 같은 판정을 해야 해서 올렸다
(§46 과 같은 교훈이다. 사본이 갈리면 한쪽이 '연결 줄' 로 본 줄을 다른 쪽이 'Card 1' 로 읽어
**쓰이는 절점을 지운다**). 회귀 E-1·E-2 가 20절점 육면체로 그 자리를 지킨다.

★`*ELEMENT_*` 중 **보 족 다섯**(BEAM·DISCRETE·MASS·SEATBELT·PLOTEL)은 **칸 자리를 안다**
(§48.7) — 그래서 보의 `RT1`·`LOCAL` 이나 안전벨트의 `SBRID` 를 절점으로 세지 않는다. 그 칸과
번호가 같은 고아 절점이 영구히 남던 것이 그 때문이었다(회귀 L-2 가 그 자리를 지킨다).

그 밖에 **아직도 줄 수를 모르는** 변형(`*ELEMENT_MASS_NODE_SET`·`*ELEMENT_INERTIA` 등)은
**칸 0(EID)만 빼고 전부 절점으로 본다** — 과포함이 안전한 방향이다. 그 키워드를
`element_keywords_opaque` 에 적는다.

### 47.8 `*SET_NODE_*` 변종

| 변종 | 멤버를 읽나 | 정리하나 |
|---|---|---|
| `*SET_NODE` · `_LIST` | 예(8개/줄) | **다시 포장**한다 |
| `_COLUMN` | 예(한 줄에 하나) | 줄을 **뺀다** |
| `_GENERATE`(`_INCREMENT`) | 범위를 **펼친다** | 아니오 — 전부 남긴다 |
| `_GENERAL` · `_ADD` · `_INTERSECT` | 아니오 | 아니오 — 이름한 정수를 전부 남긴다 |

`_GENERATE` 를 끝점만 보고 넘기면 **범위 안쪽** 절점이 지워져 세트가 조용히 비고, LS-DYNA 는
그 세트를 쓰는 **다른 자리**에서 죽는다. 그래서 펼쳐서 남긴다(회귀 G-1).

멤버를 다시 포장한 세트는 그 블록의 바이트가 바뀐다. **그 세트에서 지울 것이 없으면 블록을
손대지 않는다** — 그래서 보통의 덱에서 바뀌는 바이트는 지운 `*NODE` 줄과 정말 정리한 세트뿐이다
(회귀 B-9·B-10 이 손대지 않은 블록의 바이트 동일을 지킨다).

---

> 모르는 YAML 키는 경고하고 무시한다(2026-10-16) — `[WARN] [cleanup-nodes] 모르는 키는 무시한다: <키>`. 그 전에는 아무 말이 없어
> `mod: safe` 같은 오타가 기본 `report` 로 돌았다. 회귀 `test_cleanup_nodes.py` A-uk.

## 48. `extract-parts` — 고른 파트만 뽑기

```
KooRemapper extract-parts <config.yaml>
```

PID 나 **제목 와일드카드**로 고른 파트만 담은 덱을 쓴다. ID·칸 폭·개행을 보존하고,
`*INCLUDE` 를 펼쳐 **홀로 서는 한 파일**을 낸다. 그리고 그 덱을 **되읽어** 멀쩡한지 찍는다.

### 48.1 어려운 부분은 '뽑기' 가 아니다

61파트 Q8 Close 덱(2.32GB)에서 몇 파트만 떼어 `unfold` → `prestress` → `relax` 로 보내는
일이 손작업이었다(요청서 §1). 뽑는 것 자체는 어렵지 않다. 어려운 것은 **남은 것이 멀쩡한가**다.

뽑은 덱이 없는 절점·파트·섹션·재질을 가리키면 LS-DYNA 는 **엉뚱한 자리**에서 죽고, 그 원인이
추출이라는 것은 한참 뒤에 안다. 그래서 이 op 은 **산출 덱을 다시 읽어** 아래를 센다.

| 센다 | 리포트 키 |
|---|---|
| 요소가 가리키는 절점이 다 있나 | `verify.undefined_nodes` |
| 요소가 가리키는 파트가 다 정의됐나 | `verify.undefined_parts` |
| 파트의 SECID 가 다 있나 | `verify.undefined_sections` |
| 파트의 MID 가 다 있나 | `verify.undefined_materials` |
| 재질 · 섹션 · 요소가 가리키는 좌표계 · 벡터 · 스프링 방향이 다 있나(입력 덱에 있는데 산출에 없으면 rc≠0 · 입력에도 없으면 [WARN]) | `axes.undefined` |
| 절점 · 요소 · 세트 멤버 줄의 콤마 칸이 깨지지 않았나(콤마로 가른 칸 안에 공백) | `verify.malformed_comma_lines` |

`verify` 가 하나라도 0 이 아니면 **rc≠0** 이다. 회귀 E-3 이 그 자리를 지킨다 — `include.materials: false`
로 일부러 재질을 빼면 검증이 그것을 잡고 rc 가 0 이 아니다(검증이 늘 0 을 내는 관문이 아니다).
재질은 공용 재질 훑기(§3.1(h))로 **구조 재질만** 센다 — 열 재질의 TMID(`*MAT_THERMAL_*` · `*MAT_T01`~`T18`)와 `*MAT_ADD_*` 의 첫 칸은 MID 를
정의하지 않는다(줄 수를 모르는 꼴은 행마다 넉넉히 — 쌓인 둘째 재질을 미정의로 몰지 않는다). 예전엔 `*MAT` 블록의 모든 데이터 줄 첫 칸을
세어 `*MAT_T01 2` 만 있는 MID 2 를 정의로 보았다(2026-11-08 · 회귀 S).
PID 꼴 덧붙임(`*MAT_ADD_THERMAL_EXPANSION` · `_COHESIVE` 등 — MID 꼴 목록 `matids::isMidKeyedAddOn` 밖의 `*MAT_ADD_*`)은 첫 칸을 **고른 PID** 와
견주어 싣는다 — 예전엔 고른 MID 와 견주어 고른 파트의 열팽창 카드를 버리고, 번호만 고른 MID 와 같은 남의 파트 것을 실었다(2026-11-22 · 회귀
`test_thermal_spelling.py` E).

★산출 · 번호 지도 · 보고는 **같은 폴더의 임시 파일**(`.kr_tmp_<호스트>_<pid>_<시작>_<n>_<이름 해시>` — 공용 도우미 `staged_write`,
`apply_carryover_plan` 도 같다)에 쓰고, 되읽기까지 다 되면 제 이름으로 바꿔 넣는다. 임시 이름은 산출 이름 길이와 무관하게 짧다(50 바이트
안쪽) — 예전 꼴 `.<이름>.kr_tmp_<시각>_<n>` 은 이름에 30 글자를 더해 NAME_MAX(255 바이트) 가까운 산출 · 번호 지도 · 보고 이름(ASCII 236
바이트 · 한글 72 자 — 배포 판은 됐다)이 모든 처리를 마친 뒤 보고 없이 rc 1 이었다(회귀 `test_staged_write.py` E).
**죽은 실행** — SIGTERM · SIGINT · SIGHUP 을 받으면 이번 실행의 임시 파일을 지우고 그 신호로 끝난다(종료 상태가 그 신호 · 앞 파일은
그대로 · 무시하라던 신호는 그대로 둔다). SIGKILL(플랫폼의 시간 초과 · 취소 5 초 뒤)은 잡을 수 없다 — 다음 실행이 시작할 때 같은 산출 ·
번호 지도 · 보고의 임시 파일(대상 폴더 — 그 폴더에 쓸 수 없으면 제자리 쓰기의 자리인 시스템 임시 폴더도) 가운데 **주인 프로세스가 없는
것만** 지우고 [INFO] 한 줄을 낸다(지운 수만 — 임시 이름은 찍지 않는다 · 예전엔 셋까지 찍었다). 주인은 이름의 호스트 · pid · 시작 시각으로
가린다 — 같은 호스트 · pid 이름공간에서 그 pid 가 없거나 시작 시각이 다르면(번호를 물려받았다) 죽은 것이다. 산 프로세스의 것 · 다른
호스트(NFS 를 나눠 쓰는 다른 노드 — 잴 수 없다)의 것 · 다른 산출의 것 · 옛 꼴 이름은 건드리지 않는다. 예전엔 취소 · 시간 초과된 잡이
1.7–32 MB 의 임시 파일을 남겼고 다시 돌려도 아무도 치우지 않았다(회귀 K). 플랫폼(runner)은 `*.kr_tmp_*` 파일을 산출로 올리지 않는다 —
예전엔 `.job_*` · `.nfs*` 말고는 새 파일을 다 `kind=output` 으로 올려 반쯤 쓴 덱이 세션 파일 목록에 떴다(`test_job_launcher.py`).
**주인 없는 임시 파일 치우기(2026-11-22 · 미룬 결함 3차 4판 L-13).** 바이너리의 다음 실행은 같은 산출 · 같은 호스트 · pid 이름공간일 때만 죽은
실행의 임시 파일을 치운다 — 실행기로 계산 노드에서 돈 잡이나 다른 산출 이름이면 영영 남았다. 이제 플랫폼이 잡이 끝날 때마다(성공 · 실패 · 취소)
세션 작업 폴더(하위 포함)에서 **10 분 넘게 건드리지 않은** `*.kr_tmp_*` 를 지운다. 같은 세션의 로컬 잡은 한 줄로 돌지만 올리기 검사(modelmeta)가
같은 폴더에서 바이너리를 부를 수 있어 지금 쓰는 중인(mtime 이 새로운) 것은 두고, 표지 없는 파일(산출 · meshfix 가 남기는 `<줄기>__mf.*`)은
건드리지 않는다(`test_runner_tmp_reap.py` · `test_job_launcher.py`). Windows 만의 두 자리 — meshfix 의 산출 관문이 gmsh 배치 파일
`<줄기>__mf.log.bat` 도 견주고, 같은 파일 판정이 대소문자를 가리지 않는다(`output: pre.K` 가 메시 사본 `pre.k` 와 같은 파일이 되는 것을 거절) —
이 박스에 Windows 빌드가 없어 문법만 확인했다.
**산출 자리 꼴** — 배포 판(752fa2b)은 산출 자리에 제자리로 썼다. 그 꼴들을 되살린다(회귀 O). 산출이 심볼릭 링크면 끝까지 따라간
파일 옆에 쓰고 그 파일로 바꿔 넣는다(링크는 그대로 · 매달린 링크면 링크가 가리키는 자리에 만든다 — 커널처럼 **물리로** 따라간다: 링크가
놓인 폴더를 realpath 로 풀고 그 안에서 링크 글을 잇는다. 예전엔 `..` 를 낱말로 풀어 폴더 링크를 지난 `S/../deck.k` 가 입력 덱이 되어
rc 0 으로 그것을 덮었다 · 여섯째 검토 S3 · 회귀 D. 쓸 파일 관문은 준 경로와 함께 그 물리 자리도 견준다 — 두 쓸 파일이 매달린 링크로
한 파일에 닿아도 거절). 있던 파일의 권한 비트(0640 …)를
잇는다. 하드 링크 · 소유자 · ACL 은 잇지 않는다 — 산출은 새 파일이 되고 다른 하드 링크 이름은 앞 내용을 그대로 가리킨다. 쓸 수 없는
(읽기 전용) 산출 파일은 앞 판처럼 거절한다. 일반 파일이 아닌 자리(`/dev/null` — 보고만 보는 마른 실행 · FIFO · 문자 장치)는 임시 파일
없이 바로 쓰고 바꿔 넣지도 지우지도 않는다 — 장치 노드 위로는 root 여도 이름을 바꿔 넣지 않는다(잡을 때 일반 파일이었어도 바꿔 넣기
직전에 다시 본다). 폴더에 새 파일을 만들 수 없는데(읽기 전용 폴더) 있는 파일에 쓸 수 있으면 시스템 임시 폴더에 써 두었다가 바꿔 넣을
때 그 파일에 제자리로 쓰고 [WARN] 를 낸다 — **원자적이 아니다**(바꿔 넣기 전의 거절 · 실패면 그 파일은 그대로다. 옮겨 쓰는 사이에
멈추면 — 디스크 참 · 파일 크기 상한 · EIO — 그 파일은 잘려 앞 내용도 이번 산출도 아니다: rc 1 · 말이 그렇다고 하고 보고는
`output_damaged` true · 이월 적용은 problems 의 `output_damaged`. 예전엔 「앞 파일은 그대로다」 · `output_written` false 만 말했다 · 여섯째
검토 · 회귀 `test_staged_write.py` P). 이름 바꾸기를 폴더 권한이 막을 때(끈적 폴더의 남의 파일 · 잡은 뒤 읽기 전용이 된 폴더 등)도 같다 — 그때 이번 임시 파일을 같은
까닭으로 못 지우면 0 바이트로 비우고 [WARN] 로 말한다(그 폴더의 숨은 파일로 남는다 · 폴더에 쓸 수 있게 되면 다음 실행이 지운다 — 예전엔
꽉 찬 임시 파일이 rc 0 으로 말없이 남았다 · 여섯째 검토 S11 · 회귀 F). 예전(a33af2f)엔 링크가 일반 파일로 바뀌고 모드가 0644 로
돌아갔으며 `/dev/null` · FIFO(일반 파일로 바뀌었다) · 읽기 전용 폴더의 쓸 수 있는 파일을 거절했다.
**쓰기 오류** — 산출 · 번호 지도 · 보고를 쓰다 실패하면(디스크 참 · 할당량 · 파일 크기 상한 · EIO) 바꿔 넣지 않고 rc 1 이며 보고가 그
오류를 말한다([§3.1(l)](#31-yaml-공통-규칙-모든-op)) — 예전엔 `*NODE` 가운데서 끊긴 산출을 rc 0 · ok 로 바꿔 넣었다(회귀 W).
**바꿔 넣기 차례 — 지키는 것 · 지키지 않는 것.** 보고를 임시로 먼저 써 두고(못 쓰면 아무것도 바꾸지 않는다) 잠금을 쥐고 산출 → 번호
지도 → 보고 차례로 바꿔 넣는다. 보고는 **늘 마지막**이고 실제로 바꿔 넣은 것을 말한다 — 산출을 바꿔 넣은 뒤 번호 지도가 실패하면 보고를
그 상태(`ok` false · `output_written` true · `renumber.map` null · 거절 `commit`)로 다시 쓰고 앞 실행의 번호 지도는(이 op 의 지도면)
지운다. 산출 바꿔 넣기가 실패하면 앞 파일은 그대로이고 보고는 `output_written` false 다(제자리로 옮겨 쓰다 멈췄으면 그 파일은 잘렸다 —
`output_damaged` true). 보고 자체의 이름 바꾸기를 폴더 권한이 막으면 그
파일에 제자리로 쓰고([WARN]), 그것도 못 하면 rc 1 과 「그 자리의 보고는 이번 실행의 것이 아니다」 를 낸다(옮겨 쓰다 멈췄으면 「그 자리의
보고는 잘렸다」). 같은 산출을 쓰는 동시 실행은
산출 폴더의 잠금 파일 `.kr_tmp_lock_<이름 해시>`(flock — 쥔 동안만 있고 풀 때 지운다 · 그 이름이 심볼릭 링크면 따라가지 않고 잠그지 않는다
[WARN] — 예전엔 링크가 가리키는 자리에 빈 파일을 만들었다)로 바꿔 넣기가 겹치지 않는다(거절 · 실패 보고도 그 잠금을 쥐고 쓴다 — 예전엔
잠금 없이 써 같은 산출을 바꿔 넣는 다른 실행 사이에 끼었다. 산출 폴더가 없거나 쓸 수 없으면 거절 보고는 말없이 잠그지 않는다 — 거기
바꿔 넣을 것도 다른 실행의 잠금도 없다: 마지막 검토 — `output: nodir/out.k` 거절이 [ERROR] 옆에 「잠그지 못했다 … 섞일 수 있다」 를
냈다 · 회귀 C-12 ~ C-15. 바꿔 넣는 차례는 잠그지 못하면 늘 [WARN] — 읽기 전용 폴더의 제자리 쓰기도) — 산출 · 번호 지도 ·
보고가 한 실행(나중에 바꿔 넣은 쪽)의 것이다. **지키지 않는 것** — 세 파일을 한꺼번에 바꾸는 묶음은 없다(파일마다의 이름 바꾸기만
원자적이라 바꿔 넣는 사이에 읽는 쪽은 새 산출 · 앞 보고를 볼 수 있고, 그 사이 — 이름 바꾸기 몇 번의 밀리초 — 에 죽으면(SIGKILL · 신호)
새 산출 · 앞 보고가 그대로 남을 수 있다: 신호 처리기는 남은 임시 파일만 지운다). 잠금을 못 쥐면(폴더에 못 만든다 · flock 이 안 되는 파일 시스템 ·
다른 실행이 30 초 넘게 쥐고 있다) [WARN] 를 내고 잠그지 않고 바꿔 넣는다. 잠금은 산출 기준이라 산출이 다르고 보고 · 번호 지도 이름만
같은 동시 실행은 막지 않는다. 예전엔 rc 1 · 새 산출 · 앞 번호 지도 · 앞 보고(앞 실행을 말한다)가 남았고, 동시 실행은 세 이름 바꾸기가
따로라 한 실행의 산출이 다른 실행의 번호 지도와 짝을 이룰 수 있었다(회귀 C). 콘솔 · 보고의 말은 늘 제 이름을 댄다 — 임시 경로(그대로 ·
절대 경로 · `.k` 를 뗀 접두 · 파일 이름만)를 제 이름으로 바꿔 싣는다(예전엔 쓰기 관문의 말과 되읽기 예외가 `.kr_tmp_` 이름을 실었다 ·
회귀 M). 그래서
rc≠0 이면 **산출 · 번호 지도를 쓰지 않는다**(그럴듯하게 읽히는 틀린 덱을 디스크에 두지 않는다) — 그리고 **이번 실행이 만들지 않은 파일은
하나도 지우지 않고 폴더는 지우지 않는다.** 같은 이름의 앞 실행 산출 · 번호 지도는 그대로 남으니(제자리로 옮겨 쓰다 멈춘 파일만 잘린 채 —
`output_damaged`) 종료 코드와 보고로 판단하라.
되읽기가 실패하면 미정의 수와 함께 「임시 파일만 지웠다」 를 말하고 `verify: false` 로 다시 돌리면 산출을 볼 수 있다고 알린다(「[OK]
wrote」 는 바꿔 넣은 뒤에만 찍는다).

보고(`report`)는 **성공 · 실패 모두 쓴다** — `ok` · `output_written` · `output_damaged`(바꿔 넣다 멈춰 산출 자리의 파일이 잘렸다 — 앞
파일도 이번 산출도 아니다) · `refusals`(거절마다 `kind` · `message` · `lines` 전부)를 적고, 쓰지
않은 파일은 대지 않는다(실패면 `output` · `renumber.map` 이 `null`). 보고의 글자는 늘 바른 UTF-8 이다 — 덱 줄 · 키워드 · 경로의 깨진
바이트(CP949 로 쓴 `*INCLUDE` 이름 · 모델 경로 등)는 U+FFFD 로 바꿔 싣는다(이월 적용 보고와 같은 공용 함수 `util::validUtf8` · 예전엔
그대로 실어 엄격한 리더에서 읽히지 않았다 · 회귀 `test_staged_write.py` U). 거절 목록은 콘솔에 줄마다 찍고 **[ERROR] 요약 줄**(목록 수 ·
첫 세 줄)을 하나 더 낸다 — 플랫폼 잡 요약(`error_summary`)은 [ERROR] 줄만 모은다. 번호를 안 매긴 실행은 지난 실행의 번호 지도를
지우되 **이 op 의 번호 지도로 알아볼 때만**(첫 키 `"kind": "extract-parts renumber map"` · 앞 판은 `"note": "old -> new…"` 다음
`"nodes"`) 지우고, 아니면 그대로 두고 경고한다. 번호를 매길 때 그 자리에 남의 파일이 있으면 덮지 않고 거절한다. 2026-11-07 전(검토 #8 ·
`d695aba`)엔 rc≠0 이면 산출 · 번호 지도 · 보고 이름을 지워 설정 YAML(`report: e.yaml`) · 앞 잡의 산출 · 빈 폴더 · `*INCLUDE_PATH` 로 찾는
인클루드 · `*INCLUDE_TRANSFORM` 의 파일까지 지웠고, 번호 지도 자리의 남의 파일은 성공해도 지웠다(재검토 R3 · R4 · R5 — 회귀 P 절).

### 48.2 ★`*INCLUDE` 를 펼쳐 넣는다

2.32GB 급 덱은 거의 늘 `*INCLUDE` 로 쪼개져 있다. 고른 파트의 요소가 그 안에 있으면
인클루드를 안 읽는 순간 **요소가 하나도 없는 덱**이 조용히 나온다.

실측으로 확인했다 — 인클루드 재귀를 끈 바이너리로 회귀를 돌리면 B-1·B-2·B-5 가 빨개지고,
인클루드 안의 파트만 고른 경우는 `고른 파트에 요소가 없다` 로 rc=1 이다.

- 산출 덱에 `*INCLUDE` 를 남기지 않는다 — **홀로 선다**(하류 체인이 원하는 꼴).
- 인클루드 안의 `*KEYWORD`·`*END` 는 펼친 덱에 두 번 나오지 않도록 버린다. 파일 안의 `*END` 는 그 파일만 끝낸다(뒤는 읽지 않는다).
- ★**주 덱과 칸 폭이 섞이는 닫힘은 거절한다**(rc 1 · 산출 없음 · 보고 `refusals[0].kind` 는 `include` — 사용자 결정 2026-11-20). 산출은
  주 덱의 `*KEYWORD` 한 줄 아래 한 폭으로만 쓸 수 있기 때문이다. 걸리는 꼴은 둘이다 — 닫힘 어디든 `*INCLUDE +` · `*INCLUDE -`(그 파일의
  폭을 바꾼다)가 있다 · 인클루드가 제 `*KEYWORD` 를 지녔는데 그 폭이 주 덱과 다르다. 고쳐 쓰는 op 의 `flatten_includes: true` 와 **같은
  판정 함수**(`include_closure::widthMixWhy`)이고 까닭 글도 같다. 제 `*KEYWORD` 가 주 덱과 같은 폭이거나 없는 인클루드는 그대로 펼친다.
  주 덱의 `*END` 뒤 줄은 보지 않는다(닫힘도 거기서 멈춘다). 2026-11-21 전엔 long 주 덱 + 표준 폭 인클루드(`*INCLUDE -` · 제 맨
  `*KEYWORD`)를 rc 0 으로 펼쳐 `*KEYWORD LONG=Y` 아래 10칸 카드를 그대로 실었고(LS-DYNA 는 그 카드를 20칸으로 읽는다), 거꾸로 꼴은 「미정의
  파트」 · 「No *PART」 같은 엉뚱한 까닭으로 멈췄다. ⚠ 판정은 넉넉한 쪽이다 — 주 덱이 long · i10 이고 인클루드가 맨 `*KEYWORD` 로
  시작하면 그 몸이 주 덱 폭으로 쓰였어도 거절한다(인클루드의 `*KEYWORD` 줄을 주 덱에 맞추거나 빼면 된다). 빈칸 없는 `*INCLUDE+` ·
  `*INCLUDE-` 도 같은 까닭으로 거절한다(2026-12-23 — 예전엔 「따라가지 않는 파일 인클루드」 라고 했다). 회귀 `test_extract_parts_long.py` W · `test_flatten_includes.py` D-3 ~ D-6.
- 따라가는 규칙은 다른 op 과 **같은 정본**(`include_closure`)이다 — 주 덱 폴더 먼저, 경로 없는 이름만 `*INCLUDE_PATH` 폴더 · `␣+`
  이음 · 중첩 16단까지 · 같은 파일은 한 번. 2026-11-07 전엔 패스마다 포함하는 파일의 폴더로 풀고 `*INCLUDE_PATH` 를 몰랐으며 8단에서
  말없이 멈춰 9단째 인클루드의 고른 파트가 rc 0 · 되읽기 0 으로 빠졌다(회귀 R 절).
- ★**파일 맨 앞의 UTF-8 BOM 은 건너뛴다**(주 덱 · 인클루드 모두 · 산출에 싣지 않는다 — 2026-11-21). 인클루드 닫힘과 주 덱 리더는 전부터 BOM 을
  뗐는데 이 op 이 제 손으로 입력 파일을 걷는 네 자리(색인 · 요소 훑기 · 쓰기 · 다른 읽기의 절점 찾기)는 떼지 않아, BOM 으로 시작하는 파일의 첫
  줄이 키워드 줄로 읽히지 않았다. 고른 파트의 요소가 주 덱과 인클루드에 나뉘어 있고 그 인클루드의 첫 줄이 `*ELEMENT_SOLID` 면 **rc 0 · 되읽기 0
  으로 인클루드 쪽 요소가 빠진 덱**이 나왔고, 첫 줄이 `*NODE` · `*PART` 인 인클루드와 `LONG=Y` 주 덱은 「미정의 절점」 · 「No *PART」 같은
  엉뚱한 까닭으로 rc 1 이었으며, `$` 주석 · `*KEYWORD` 로 시작하는 파일은 rc 0 이지만 BOM 바이트가 산출 한가운데 실렸다. 지금은 BOM 이 있든 없든
  산출이 바이트까지 같다. 회귀 `test_extract_parts_long.py` B(아홉 꼴 × 네 항) · `test_seatbelt_card_layout.py` F-3.1. **설정 YAML** 맨 앞의
  BOM 도 같은 날 떼게 했다 — 그 전엔 첫 키를 못 읽어 `'model' is required in YAML config` 로 rc 1 이었다(회귀 Bj).
- **못 읽는 인클루드가 하나라도 있으면 거절한다**(rc=1) — 못 찾음 · 못 엶 · 16단을 넘은 중첩 · 따라가지 않는 파일 인클루드
  (`*INCLUDE_TRANSFORM` · `_AUTO_OFFSET` · `_BINARY` · `_NASTRAN` · `_STAMPED_*` … — 안을 모르니 고른 파트가 거기 있는지 증명할 수
  없다). 줄마다 「파일:줄」 을 댄다. 그 안의 파트가 조용히 빠지는 쪽이 훨씬 나쁘다. `*INCLUDE_PATH` · `_PATH_RELATIVE` 는 탐색 경로라
  세지 않는다.
- `output` · `report` · 번호 지도가 읽는 파일과 같은 파일이면(철자가 달라도 · 하드 링크도) **거절**한다 — 읽는 파일은 설정 YAML ·
  주 덱 · 닫힘의 인클루드(주 덱 폴더 · `*INCLUDE_PATH` 로 찾은 것) · 따라가지 않는 변형 인클루드가 가리키는 파일이다. 바꿔 넣는 순간
  입력이 사라진다. 쓸 자리가 **폴더**면 거절한다(지우지 않는다). 2026-11-07 전엔 같은 파일이면 rc 1 로 끝나도 입력이 0 바이트가
  되어 있었고, 그 뒤에도 설정 YAML · 변형 인클루드 · `*INCLUDE_PATH` 로 찾은 인클루드는 견주지 않았다.

### 48.3 무엇을 싣고 무엇을 버리나

| 키워드 | 처리 |
|---|---|
| `*KEYWORD` · `*TITLE` · `*PARAMETER*` · `*CONTROL_*` | 그대로 |
| `*DATABASE_` (단, `_HISTORY` 제외) | 그대로 |
| `*DATABASE_HISTORY_*` | **버린다** — 절점·요소 ID 를 담는다 |
| `*NODE` | 고른 파트의 요소가 쓰는 줄만 |
| `*NODE_SCALAR` · `_VALUE` | 고른 요소가 쓰는 스칼라 절점 줄만(보 `_WARPAGE` 의 SN — §48.7) · 번호를 매기면 NID 도 같은 새 번호로 |
| `*ELEMENT_{SOLID,SHELL,TSHELL}` | 고른 PID 의 카드만(카드 전체 줄) |
| `*ELEMENT_{BEAM,DISCRETE,MASS,SEATBELT}` | 고른 PID 의 카드만 — **PID 칸이 족마다 다르다**(§48.7) |
| `*ELEMENT_PLOTEL` | PID 가 없다 — **두 절점이 다 남았을 때만** 싣는다 |
| 그 밖 `*ELEMENT_*` | 고른 파트를 담으면 **거절**, 아니면 버리고 센다 |
| `*PART` · `*PART_TITLE` | 고른 쌍만 |
| `*PART_INERTIA` · `_REPOSITION` · `_CONTACT` · `_PRINT` · `_ATTACHMENT_NODES` · `_AVERAGED`(겹친 옵션도) · `*PART_COMPOSITE*` | 고른 파트의 줄만(아래). `*PART_INERTIA` 의 NODEID 절점도 같이 싣고, 번호를 다시 매기면 그 칸도 새 번호로 바꾼다(2026-12-28 — 전엔 절점을 버리고 옛 번호를 두었다) |
| `*PART_…_FIELD` 의 파트(FIDBO 가 0 이 아님) · `*PART_STACKED_ELEMENTS` 의 층 파트 | 고르면 **거절**하고 까닭을 말한다(아래) |
| 그 밖 `*PART_*`(`_MOVE` · `_SENSOR` …) | 고른 PID 가 보이면 **통째로** 싣고 센다 |
| `*SECTION_*` · `*MAT_*` · `*EOS_*` · `*HOURGLASS` | 필요한 ID 가 든 **블록 전체** |
| `*DEFINE_CURVE` · `*DEFINE_TABLE` · `*DEFINE_FUNCTION` | 그대로(순수 수치다 — 절점을 안 가리킨다) |
| `*DEFINE_COORDINATE_{NODES,SYSTEM,VECTOR}` · `*DEFINE_VECTOR` · `_NODES` · `*DEFINE_SD_ORIENTATION` | 실은 카드가 가리키는 정의만 — 그 정의가 적힌 좌표계(CIDL · CID)와 절점도 싣는다(아래) |
| `*DEFINE_BOX` · `_LOCAL` | 실은 카드가 가리키는 상자만(아래) · 다른 꼴의 상자(`_ADAPTIVE` · `_COARSEN` · `_DRAWBEAD` · `_SPH` …)는 버리고 센다 |
| `*DEFINE_CONNECTION_PROPERTIES` · `_ADD` | 실은 점용접 재질의 CON_ID 가 가리키는 연결만 — `_ADD` 는 산출에 싣는 재질의 두 줄만(아래) |
| `*SET_*` | 자른다(§48.5) |
| `*CONSTRAINED_RIGID_BODIES` · `_SET` | 합치는 두 강체 파트를 **다 뽑은 줄만** 그대로 싣는다(`_SET` 은 앞 강체와, 세트 안의 파트 하나라도 뽑았을 때). 나머지 줄은 버리고 센다. 2026-12-28 전엔 모두 버려 한 몸이던 두 강체가 따로 움직이는 덱이 나갔다(회귀 `test_extract_parts_rigid_merge.py`) |
| 그 밖 전부 | 버리고 **`dropped_keywords` 에 키워드별로 센다** |

★좌표계 · 벡터 · 스프링 방향은 실은 재질(AOPT 음수 · 강체의 CMO -1 · LCO) · 섹션(보 ELFORM 6 의 CID) · 요소(이산 요소의 VID · 셸 `_MCID` · 보
`_SCALAR` · `_SCALR` 의 CID) · `*PART_INERTIA`(IRCS 1)가 가리킬 때 싣는다. AOPT 칸의 자리를 모르는 재질은 음수로 적은 칸의 번호가 덱의 좌표계면 싣는다. 정의의
절점이 고른 파트의 요소에 붙어 있지 않으면 그 절점을 실어 처음 방향을 지키고 [WARN] 으로 말한다 — 전체 모델에서 그 절점을 따라 돌던 축이면 뽑은 덱에서는
돌지 않는다. 절점이나 정의가 입력 덱에도 없으면 그 자리를 말한다(종료 코드는 그대로 · 절점이 없는 채로 번호를 다시 매기는 것은 거절한다). 보고의
`axes.carried` · `axes.undefined` 가 그 목록이다. 2026-12-28 전엔 이 정의와 `*DEFINE_FUNCTION` 을 모두 버리고 「미정의 참조 0」 이라 했다 — 그 판으로 뽑은 덱에 위의
카드가 있으면 다시 뽑아야 한다(회귀 `test_extract_parts_axes.py`).

★상자(`*DEFINE_BOX` · `_LOCAL`)는 실은 카드가 그 번호를 적을 때 싣는다 — `*CONTROL_REFINE_ALE` · `_ALE2D` · `_SHELL` · `_SOLID` 의 IBOX · `*CONTROL_SPH` 의 BOXID ·
`*CONTROL_2D_REMESHING_REGION` 의 LTYP 1 · `*DATABASE_ALE_MAT` 의 BOXLOW ~ BOXUP · `*DEFINE_CURVE_FEEDBACK` 의 BOXID · `*SECTION_SOLID_SPG` 의 BOXID. 점용접 연결
(`*DEFINE_CONNECTION_PROPERTIES`)은 실은 `*MAT_SPOTWELD_DAIMLERCHRYSLER`(`*MAT_100_DA`)의 CON_ID(음수면 절댓값)가 가리킬 때 싣고, 덧붙이는 카드(`_ADD`)는 산출에 싣지 않는 셸 재질의
줄을 뺀다. 정의가 입력 덱에도 없으면 [WARN] 으로 말한다(종료 코드는 그대로). 둘 다 위의 `axes` 목록에 「상자 3」 · 「점용접 연결 5」 로 적는다. 2026-12-28 전엔 두 정의를 늘 버려 산출이
없는 번호를 가리키는데 말이 없었다 — 그 판으로 뽑은 덱에 위의 카드가 있으면 다시 뽑아야 한다(회귀 `test_extract_parts_boxes.py`).

★옵션이 붙은 카드로만 정의한 파트도 고른다. 한 블록에 파트를 여럿 쌓았으면 옵션마다의 카드 수(Vol_I `*PART`)로 갈라 고른 파트의 줄만 싣고, 그 섹션 · 재질 · 상태방정식 ·
모래시계 · 열 재질을 함께 싣는다. `*PART_COMPOSITE` 는 층의 재질과 열 재질까지다. `*PART_INERTIA` 의 좌표계 줄(Card 6)은 IRCS 가 1 이 아니어도 올 수 있어, 다음 줄이 새 파트인지로
가른다. 가르지 못한 블록은 「파일:줄 키워드 — 까닭」 으로 말하고 거절한다(그 블록에 없는 파트를 고르면 그대로 뽑는다). `_FIELD` 의 FIDBO 가 가리키는 `*DEFINE_FIELD` 와
`*PART_STACKED_ELEMENTS` 의 층 일부는 싣지 못해 거절한다. 2026-12-28 전엔 이런 파트를 모두 「덱에 없는 PID」 로 거절했다(rc 1). 그 판은 옵션 카드의 어느 줄이든 첫 칸이 고른 PID 와 같으면
블록째 실어서, 숫자로 적은 제목 · 정수로 적은 XC · IXX 가 고른 PID 와 같은 덱에서는 고르지 않은 파트가 함께 나갔다(rc 0) — 그런 산출은 다시 뽑아야 한다(회귀
`test_extract_parts_option_cards.py`).

★`*CONTROL_*` 을 안 싣으면 뽑은 덱이 애초에 안 돈다. 그래서 싣는다 — '최소한만' 이 아니라
'**돌아가는 최소한**' 이 기준이다.

★한 블록에 정의가 여럿인 `*MAT_*`·`*SECTION_*` 은 **통째로** 온다(안 고른 정의가 같이 온다).
LS-DYNA 에서 쓰지 않는 재질은 무해하고, 쪼개려면 재질 종류별 카드 수를 다 알아야 한다 —
그 지식이 없으므로 **과포함하고 수로 적는다**(`carried_whole`).

★줄 수를 모르는 `*ELEMENT_*` 변형이 **고른 파트의** 요소를 담으면 **거절한다.** 조용히
빠뜨린 덱은 그럴듯하게 돌면서 틀리고, 그게 가장 나쁜 결과다. 읽을 수 있는 것은 격자 3족
(`SOLID`·`SHELL`·`TSHELL`)과 **보 족 5종**(§48.7)이다.

⚠ 그 판정은 **PID 칸을 1 로 가정하지 않는다.** 족은 알고 줄 수만 모르는 경우가 있고
(`*ELEMENT_MASS_NODE_SET` 은 PID 가 칸 **3**), 1 로 가정하면 그 카드가 '안 고른 파트' 로
분류돼 **조용히 버려진다** — 실측으로 회귀 L-14 가 그것을 잡았다.

### 48.4 ID 보존 — 줄을 **다시 쓰지 않는다**

고른 줄을 **글자 그대로** 흘린다. 그래서 고정폭 지수(`7.85E-9`)가 잘리지 않고, 꼬리 공백도
주석도 그대로 가고, 개행은 `DeckWriter` 가 원본대로 되붙인다.

읽는 칸 폭은 키워드마다 덱을 따른다 — 일반 카드(`*PART` 카드 2 · `*SECTION` · `*MAT` · `*EOS` · `*HOURGLASS`)의 ID 칸은 표준 · `i10=y` 에서
10칸, long(`*KEYWORD LONG=Y` · 키워드 접미사 `+`)에서 20칸이고, long 덱의 접미사 `-` 는 그 키워드만 표준이다(Vol_I 19315 · 19342).
2026-11-20 전엔 이 칸을 늘 10칸으로 읽어 long 덱을 「No *PART definitions found」 로 거절했다(rc 1 · 산출 없음). 회귀
`test_extract_parts_long.py`.

번호 칸(PID · NID · EID · SECID · MID · 세트 멤버)은 실수 꼴로 적은 정수(`40.0` · `4e1`)와 `*PARAMETER` 의 값(`&p` · `<p+1>`)도 그 번호로
읽는다. 실은 줄의 글자는 그대로다. 값을 정하지 못한 칸(정의가 없다 · 정의마다 값이 다르다 · `*PARAMETER_LOCAL` 로 정의했다)은 [WARN] 으로 「파일:줄
키워드 · 칸 · 까닭」 을 말하고 보고의 `unresolved_cells` 에 적는다 — 그 칸이 고른 파트를 가리키면 그 카드가 산출에서 빠지기 때문이다. 2026-12-28 전엔 숫자
글자만 읽어 그렇게 적은 파트의 요소 · 세트 멤버 · 재질이 말없이 빠졌다(rc 0). 회귀 `test_extract_parts_number_cells.py`.

`renumber: true` 일 때만 칸을 **제자리에서** 갈아 끼운다(`putField`) — 좌표 글자는 손대지
않으므로 **실수 왕복 오차가 0** 이다(회귀 D-6 이 좌표 바이트 동일을 못 박는다).

- 절점·요소를 **1 부터** 매기고 `<output>_renumber_map.json` 에 옛→새 쌍을 전부 적는다.
  **없으면 되돌릴 수 없다.**
- PID 는 다시 매기지 않는다 — 사용자의 머릿속 번호다.
- 종류가 다른 요소가 같은 EID 를 쓰면 **거절한다**(전역 1부터 매기면 어느 쪽인지 알 수 없다).
- 번호를 바꿀 줄(`*NODE` · 격자 요소의 Card 1 · 절점 줄 · `*SET_SEGMENT` · `*SET_*_COLUMN`)이 **콤마 자유형식**이면 제자리에 쓸
  열이 없다 — 줄마다 「파일:줄 키워드」 를 대고 **거절**한다(rc 1 · 이번 산출 · 번호 지도 없음). 2026-11-07 전엔 칸 차례 × 폭 자리에
  덮어써 「`       1102,103,       1 …`」 같은 깨진 줄을 냈고 되읽기도 통과했다 — 되읽기는 이제 그런 줄을 센다
  (`verify.malformed_comma_lines`). 보 족 줄은 §48.7 의 규칙을 따른다.

### 48.5 세트는 **자른다**, 빼지 않는다

세트를 빼면 그 세트를 가리키는 접촉·경계 카드가 미정의 참조가 되어 덱이 안 돈다. 그래서
남은 것만 남기고 **같은 SID 로 다시 포장한다.**

| 세트 | 무엇으로 자르나 |
|---|---|
| `*SET_NODE` · `_LIST` | 남은 절점 |
| `*SET_NODE_COLUMN` | 남은 절점(줄 단위) |
| `*SET_PART` · `_LIST` · `_COLUMN` | 고른 PID(열 꼴은 줄 단위) |
| `*SET_SOLID` · `*SET_SHELL` · `*SET_TSHELL`(`_COLUMN` 도) | 남은 그 종류 EID |
| `*SET_SEGMENT` | **네 절점이 다 남은** 면만 |
| `_GENERATE` · `_GENERAL` · `_ADD` · `_INTERSECT` | **버리고 SID 를 적는다** |

★열 꼴(`_COLUMN` — 줄마다 멤버 하나와 속성 A1-A4)은 세트 대상대로 거르고 번호를 다시 매기면 그 대상의 번호로 바꾼다(파트는 그대로).
2026-11-07 전엔 늘 절점 번호로 걸러 `*SET_PART_COLUMN` · `*SET_SHELL_COLUMN` 을 비우거나 절점 번호로 바꿨다(회귀 Q 절).

★`*SET_SEGMENT` 에서 일부만 남은 면을 싣지 않는 이유 — 세 절점만 남은 면은 면이 아니고,
`*SET_SEGMENT` 의 감김은 **접촉 방향과 압력 부호**를 정한다(§46 과 같은 자리다).

`include.sets: none` 으로 전부 뺄 수 있지만, 그러면 세트를 쓰는 카드가 깨진다 — 그 판단은
사용자의 몫이고 리포트가 수를 적는다.

### 48.8 ★초기상태는 **따라오지 않는다** (2026-10-13)

프리스트레스된 모델에서 파트를 뽑으면 `*INITIAL_STRESS_*`·`*INITIAL_STRAIN_*`·
`*INTERFACE_SPRINGBACK_*` 가 **빠진다.** 뽑은 덱은 초기응력이 **없다.**

그 사실을 `dropped_keywords` 안에 섞어 두면 수십 개 중 한 줄이 되어 아무도 보지 않는다.
그래서 **따로 세어 경고한다**.

```
[WARN] ★초기상태·이력을 버렸다 — *INITIAL_STRAIN_SOLID, *INITIAL_STRESS_SOLID (6 줄).
       뽑은 덱은 **초기응력이 없다.**
[INFO]   카드 수가 데이터로 정해지는 꼴이라(NINT·NHISV·LARGE) 자르면 응력이 요소끼리 섞일 수 있어 **자르지 않았다**.
[INFO]   상태를 이어가려면 전체 모델 해석의 dynain 을 `update`·`prestress` 로 **뽑은 덱에 다시** 적용하라
```

#### 왜 잘라 싣지 않나

`*INITIAL_STRESS_SOLID` 는 **카드 수가 데이터로 정해진다**(Vol_I 190149-). Card 1 의
`NINT`·`NHISV`·`LARGE`·`NTHINT`·`NTHHSV` 가 한 요소당 줄 수를 정하고, 매뉴얼은 "LARGE = 1 이면
several (even tens of) cards per set" 이라고 적는다. 그 규칙을 틀리면 **한 요소의 응력이 다음
요소로 밀린다** — 덱은 읽히고 해석도 돌지만 응력 분포가 조용히 틀린다.

★**조용한 오답이 손실보다 나쁘다.** 그래서 자르지 않고 **버렸다고 말한다.**

#### 상태를 이어가는 길 (ID 가 보존되므로 공간 매핑이 필요 없다)

`renumber: false` 가 기본이라 뽑은 덱의 절점·요소 ID 가 원본과 **같다.** 그래서 전체 모델
해석의 산출을 **ID 로** 그대로 얹을 수 있다 — 상태를 공간 보간으로 옮기는 별도 op 이 필요 없다.

| 무엇을 | 어떻게 |
|---|---|
| 변형된 좌표 | `update` — dynain/K 의 `*NODE` 를 **ID 가 일치하는 절점만** 덮어쓴다(§43.6) |
| 초기응력 | `prestress` — 변형 메시에서 초기응력을 계산해 dynain 을 낸다 |
| 평형 | `relax` — Dynamic Relaxation 을 세운다 |

### 48.9 규모 실측 — 2.32GB 급에서 재 본 값 (2026-10-13)

"스트리밍이다 · 상수 메모리다" 는 주장이었고, 합성 덱으로 **재서** 확인했다.

덱: **1.9GB** · 절점 **13,368,568**(고아 118,568) · 요소 **13,082,211** · `*INCLUDE` 분할 ·
8칸 고정폭. 참값은 생성 시점에 정했다(고아 118,568 · CNRB 세트 71 · 다른 세트 3 →
삭제 가능 **118,494**).

| op | 시간 | 최대 RSS | 결과 |
|---|---|---|---|
| `cleanup-nodes` (report) | **16.7초** | **686MB** | 분류가 참값과 일치 |
| `cleanup-nodes` (safe, 쓰기) | **37.0초** | **1.28GB** | 118,494줄 삭제 · 되읽기 미정의 0 |
| `extract-parts` | **34.0초** | **1.18GB** | 인클루드 펼쳐 1.9GB 자립 덱 · 미정의 0 |

★덱이 1.9GB 인데 RSS 가 0.7~1.3GB 다 — 덱 전문을 들지 않는다는 뜻이다. 쓰기 쪽이 더 쓰는 것은
삭제 집합·세트 멤버십을 들고 있기 때문이다(절점 13.4M × 4바이트 수준).

재현: `python3 -I tools/scale/gen_scale_deck.py <출력폴더>`(27초, 디스크 ~5GB). 회귀에는
넣지 않았다 — 전수 관문이 매번 5GB 를 쓰면 안 된다.

⚠ 이것은 **합성 덱**이다. 요청서의 실측 분류(118,568 / 71 / 3 / 118,529)는 그쪽 덱이 있어야
대조한다 — 여기서 확인한 것은 **규모에서 돌고 메모리가 터지지 않으며 분류 규칙이 맞다**는 것이다.

### 48.7 보 족 다섯 — 같은 판정기의 **별도 축**이다 (2026-10-11)

`*ELEMENT_BEAM`·`DISCRETE`·`MASS`·`SEATBELT`·`PLOTEL` 의 칸 배치를
`include/parser/ElementCardLayout.h` 의 `auxElementCard` 에 매뉴얼 근거로 넣었다.

| 족 | Card 1 변수 | 절점 칸 | PID 칸 | 넓은 칸(E16) | 추가 카드 |
|---|---|---|---|---|---|
| `BEAM` | `EID PID N1 N2 N3 RT1 RR1 RT2 RR2 LOCAL` | 2·3·4 · `_WARPAGE` 면 Card 9(8칸 표)의 SN1 · SN2 · `_ELBOW` 면 마지막 옵션 카드(Card 10 · 8칸 표)의 MN | 1 | 없음 | 옵션마다 1장 |
| `DISCRETE` | `EID PID N1 N2 VID S PF OFFSET` | 2·3 | 1 | `S` · `OFFSET`(절점 · PID 뒤라 판정기가 읽지 않는다) | `_LCO` 면 1장 |
| `MASS` | `EID ID MASS PID` | **1** | **3** (33-40열) | `MASS` 17-32열 | 없음 |
| `SEATBELT` | `EID PID N1 N2 SBRID SLEN N3 N4` | 2·3 **와** 6·7 (N3 57-64 · N4 65-72열) | 1 | `SLEN` 41-56열 | 없음 |
| `PLOTEL` | `EID N1 N2` | 1·2 | **없음** | 없음 | 없음 |

★칸 번호는 **칸 차례**다 — 열 자리가 아니다(2026-11-07). `MASS` 의 MASS 와 안전띠의 `SLEN` 은 실수 칸이라
정수 칸의 **두 배 폭**(표준 · i10 은 16, long 은 20)이다. 그래서 8칸으로 자르면 질량의 PID 는 칸 4, 안전띠의 N3 · N4 는
칸 7·8 이다. 예전 판정은 정수 폭으로 잘라 질량의 PID 를 질량값의 뒤 절반에서 읽었고, 안전띠의 N4 를 놓쳐
`cleanup-nodes` 가 쓰는 절점을 지웠다. 이제 칸은 공용 판정기의 **읽기들**(`auxCardReadings`)이 자르고 모든 소비자가
그것을 쓴다 — `cleanup-nodes` · `extract-parts`(고르기 · 번호 다시 매기기 · 되읽기) · 이월 적용 · 번호 바닥 · restack 의
지운 절점 보고 · 재결속의 「단정하지 못한 자리」.

| 읽기 | 자르는 법 |
|---|---|
| 설명서 칸(manual) | 넓은 칸은 실수 폭, 나머지는 정수 폭 — 고정폭 줄은 **늘 열로** 자르고 **늘 이것이 하나로 읽은 칸(primary)** 이다(LS-DYNA 가 읽는 칸 · 카드 폭 뒤 글자는 읽지 않는다) |
| 정수 폭(plain) | 모든 칸을 정수 폭으로 — 설명서와 다르게 쓴 줄(옛 픽스처 · 손으로 쓴 덱). 아래 규칙을 지킬 때만 다른 읽기로 든다 |

꼬리 `$…` 주석과 꼬리 공백은 칸을 자르기 전에 뺀다. 콤마 자유형식은 콤마 토큰이 칸 차례다(열 자리 없음).

★manual 의 깨끗함은 **소비자가 쓰는 칸만** 본다 — EID · PID · 절점 칸(카드 안). 카드 폭 뒤 글자(「belt left 1」 · 「mass on lid」)와
쓰지 않는 칸의 빈칸(SLEN 「- 1.5」 · MASS 「1.0 E-03」)은 manual 을 흐리지 않는다. 2026-11-08 전엔 줄 전체의 칸을 보아 깨끗하지 않으면
공백 토큰이 manual 을 갈음했다 — 꼬리 글이 붙은 안전띠 줄(`…     103     104        belt left 1`)을 토큰으로 읽어 `cleanup-nodes` safe 가
N3 103 을 지웠고(rc 0) `extract-parts` 가 {101, 102, 104} 만 실었으며, MASS 칸에 빈칸이 낀 질량 줄 · EID 와 NID 가 붙은 줄 뒤 꼬리 글이 있는
질량 줄은 PID · NID 를 못 읽어 버렸다(재검토 퍼즈 — 꼬리 「LH belt」 300 줄 가운데 209 가 절점을 잃었다). 같은 읽기를 쓰는 이월 적용의
나눠 쓴 절점 · restack 의 지운 절점 보고 · rebind 의 질량 PID 도 같이 틀렸다. 공백 토큰은 이제 읽기가 아니다 — 쓰는 칸에 빈칸이 끼면
(공백으로만 가른 줄 `13 9 101 …`) 그 칸은 값이 없고 번호를 제자리에 못 쓴다. 정수 폭 읽기가 들면(아래 규칙 — i10 정수 폭 줄의 긴 번호가
설명서 칸 경계를 걸친다) 그 읽기가 쓰는 칸을 다 읽으니 읽은 줄이다(두 읽기의 합집합). **조용히 넘기지 않는다**(2026-11-08 사용자 결정 ·
`auxLineUnreadable`) — 소비자마다 그 줄의 정수(`auxLineInts` — `$` 주석 앞 · 8칸 · 10칸 · 공백 토큰 · 읽기마다 칸 안의 토큰 · 실수 표기는
뺀다)를 넘치게 센다. 칸 안 토큰은 칸 경계에 붙은 번호(오른쪽 맞춤 N3 과 왼쪽 맞춤 N4 가 붙은 `103104`)와 글자가 섞인 칸(`104 LH b` ·
질량 PID 칸 `9 lid`)의 번호를 칸이 가른다 — 줄 토큰만 보면 cleanup-nodes safe 가 그 104 · 103 을 지웠다(rc 0 · 회귀 J-10 · J-11).

| 소비자 | 칸으로 읽지 못한 줄 |
|---|---|
| `cleanup-nodes` | 줄마다 「파일:줄 키워드」 [WARN] · 그 줄의 정수 가운데 덱의 절점 번호를 지우지 않는다(지키기만 — 번호 매기기 · PID 에는 쓰지 않는다 · §47.4) |
| restack | 그 줄의 정수가 지운 절점이면 사람이 볼 줄(manual)로 올린다 |
| `extract-parts` | 고른 파트에 **있을 수 있으면 거절**(`unreadable_aux` · 줄마다 「파일:줄 키워드 — 까닭」) — 그 줄의 정수(PID 칸의 값도) 가운데 고른 PID 가 있을 때. PID 칸이 깨끗해도 그것만 믿지 않는다(짧은 공백 줄 `45 2 103 105` 은 PID 칸 9-16열에 「105」 가 든다). 아니면 [WARN] 하고 싣지 않는다 |
| 격자 밖 걸음(이월 적용 §52) | 그 줄의 정수 전부를 절점 후보(나눠 쓴 절점)와 PID 후보(`aux_in_part`)에 더한다 |
| 번호 바닥(`id_floor` §51 · assemble 계열 · 이월 적용) | EID 를 모르니 그 줄의 정수 최대까지 센다(바닥은 높아질 뿐이다) |
| 재결속 | 그 질량 줄의 PID 를 「단정하지 못한 자리」 로 센다(절점 칸은 원래부터 칸이 어긋난 줄이라 못 푼 참조로 거절했다) |

여섯째 검토(S1 · 2026-11-08) 전엔 앞의 둘만 그 줄을 보았다 — `extract-parts` 는 고른 파트의 그 줄과 절점을 rc 0 으로 버렸고(멀쩡한 요소가
함께 있으면 `aux_element_cards` 가 그 줄을 빼고 셌다), 이월 적용은 다시 짓는 PID 만 쓰는 절점을 무는 띠(`95501 20 1 2 0 0.0 3 2621`)를
rc 0 으로 내 그 띠가 지운 절점을 가리켰으며, `id_floor` 는 `900 2 101 102 103` 의 EID 를 몰라 elem_start 를 901 이 아니라 그 아래로 냈다
(회귀 `test_seatbelt_card_layout.py` J 절 — J-4 · J-6 · J-7 · J-8 · J-9 · J-10 · J-11).

★줄을 정수 폭으로 쓰면(안전띠 SLEN 을 8칸에 · 질량 MASS 를 8칸에) 넓은 칸 **뒤** 칸(안전띠 N3 · N4 · 질량 PID)이 읽기마다
갈린다. 「칸 안에 공백이 없다」 만으로는 못 가른다 — 빈 SLEN 을 8칸에 쓴 줄은 설명서 칸으로 읽어도 깨끗하다(N3 을 SLEN
자리로, N4 를 N3 으로 읽는다). 3ce0c4c 는 그 자르기가 깨끗하면 그것만 믿어 진짜 N3 을 지웠다. 사용자 결정(2026-11-07)
「**둘 다 남기고 번호 매기기는 거절**」.

★다른 읽기(primary 가 아닌 정수 폭 읽기)는 그 줄을 **정말 그렇게 썼을 수 있을 때만** 합집합 · 다툼 · PID 후보에 든다(재검토 뒤
사용자 결정 2026-11-07 — 9fae4ca 는 정수꼴 SLEN 「10」 의 뒤 절반을 N3 으로 읽어 고아 절점 10 을 남기고 · 싣고 · 번호 매기기를
거절했다 · i10 왼쪽 맞춤 줄을 거짓으로 거절했다 · rebind 가 PID 없는 정수꼴 질량 줄을 거절했다). 규칙은 넷이다.

| | 다른 읽기가 드는 조건 |
|---|---|
| (a) | 그 읽기가 쓰는 칸(EID · PID · 절점)이 깨끗한 정수(또는 빈 칸)다. 쓰지 않는 칸(SBRID · SLEN · MASS)의 글자는 보지 않는다(2026-11-08 — 그 전엔 카드 칸 전부를 보아 정수 폭으로 쓴 줄의 SLEN 「- 1.5」 · SBRID 「1 2」 가 그 읽기를 버려 `cleanup-nodes` safe 가 진짜 N3 을 지웠다 · rc 0 · 회귀 I-8). 설명서 꼴 줄은 그대로 걸러진다 — 실수 SLEN 의 뒤 절반이 정수 폭 N3 자리라 여기서, 정수꼴 SLEN 은 (b) · (c) 가 |
| (b) | 줄의 끝(꼬리 공백 · `$…` 주석을 뺀)이 정수 폭 카드 폭 안이다 — 질량 4칸 = 32열 · 안전띠 8칸 = 64열(i10 은 40 · 80열). 그 뒤에 글자가 있으면(질량의 33-40열 PID · 안전띠의 65-72열 N4) 설명서 칸으로 쓴 줄이다. 설명서 카드 폭(질량 40 · 안전띠 72열, i10 46 · 86열) 뒤 꼬리 글은 보지 않는다 — LS-DYNA 가 읽지 않으니 설명서 꼴의 증거가 아니다(2026-11-08 — 그 전엔 정수 폭으로 쓴 줄 뒤 「        belt left 1」 이 그 읽기를 버려 `cleanup-nodes` safe 가 진짜 N3 을 지웠고(rc 0) · 「mass on lid」 가 고른 PID 의 질량을 `extract-parts` 에서 버렸다 · 회귀 I-6 · I-7) |
| (c) | 안전띠는 N3 > 0 ⟺ N4 > 0(N4 는 N3 이 있을 때만, 그때는 반드시 — Vol_I 160381). 단 설명서 칸의 넓은 칸(SLEN)에 빈칸이 끼면(설명서 꼴로 쓴 줄이 아닐 수 있다 — 8칸에 쓴 「0.5」 와 N3 이 SLEN 자리에 함께 든다) 보지 않는다 — 첫 검토의 「0.5」 · N3 만 꼴의 N3 을 지킨다 |
| (d) | 질량은 그 읽기의 MASS 칸이 비지 않았다 |

★규칙 (e)(칸마다 같은 꼴 — 562f1c0)는 뺐다(사용자 결정 2026-11-08 「지키는 쪽은 절대 잃지 않는다 — 넘치게 남기기 · 거절이 안전한
실패다」). 정수 폭 줄의 칸 하나만 맞춤이 달라도(EID 왼쪽 맞춤 `13             9     101     102       0     0.0     103     104`) 그 읽기를
버려 `cleanup-nodes` safe 가 진짜 N3 103 을 지웠고(rc 0) renumber 가 103 을 옛 번호로 남긴 줄을 썼으며, 그렇게 쓴 질량 줄
(`95001        105     1.0       7`)을 `extract-parts` 가 rc 0 으로 버렸다(여섯째 검토 — 칸 하나만 뒤집은 정수 폭 퍼즈 표준 200 줄 가운데
146-162 가 절점을 잃었다). 그 대가로 칸마다 맞춤이 다른 **설명서 꼴** i10 줄(N3 오른쪽 · N4 왼쪽 맞춤 등)은 정수 폭으로도 읽혀 넘치게
남기고(고아 절점이 남을 수 있다) 번호 매기기를 거절한다 — 드물다(실제 덱은 고르게 오른쪽 맞춤이다).

- **지키는 쪽** — `cleanup-nodes` 의 고르기 · 되읽기, `extract-parts` 의 절점 닫힘, restack 의 지운 절점 보고, 이월 적용의
  나눠 쓴 절점은 **primary 와 든 다른 읽기의 합집합**을 쓴다. 든 읽기가 다 말하는 절점은 확실하고(되읽기에서 덱에 다 있어야 한다),
  **한 읽기만** 말하는 절점은 덱에 있을 때만 남기고 싣고 되읽기도 입력에 있던 것만 잰다(지어낸 번호는 싣지 않는다). 설명서 칸도 한 읽기다 —
  정수 폭으로 쓴 i10 줄을 설명서 칸으로 자르면 N4 칸에 N4 의 끝 네 자리가 들어 덱에 없는 번호를 말한다(2026-11-08 전엔 설명서 칸이
  깨끗하면 그 조각을 쓰는 절점으로 세어 되읽기가 「미정의」 로 `cleanup-nodes` · `extract-parts` 를 rc 1 로 끝냈다 — 2차 퍼즈 i10 200 줄 가운데 18).
- **번호를 다시 매기는 쪽**(`extract-parts` `renumber`) — 설명서 칸의 **열 자리**에 쓴다. 열 자리가 없는 줄(콤마 자유형식 ·
  쓰는 칸(EID · PID · 절점) 안에 빈칸이 낀 줄 · 번호를 쓸 칸 안에서 시작하는 `$` 주석 — 칸이 0 이면 바꿔 쓰지 않으니 겹쳐도 된다)과 **모호한 줄**(든 다른 읽기가 설명서 칸에 없는 절점을 말하고 그
  절점이 덱에 있다)은 줄마다 「파일:줄」 을 대고 거절한다(rc 1 · 산출 없음). 설명서대로 쓴 줄 — 빈 SLEN · 빈 SBRID · 소수점 · E/D 지수 ·
  왼쪽 맞춤(i10 도) · 꼬리 주석 · 정수꼴 SLEN(두 절점 띠도) · 카드 폭 뒤 꼬리 글 · SLEN 칸 안 빈칸 — 은
  규칙 (a)-(d) 로 다른 읽기가 없어 걸리지 않고 유령 절점도 없다(회귀 `test_seatbelt_card_layout.py` F-6 · G · H 절). 칸마다 맞춤이 다른
  설명서 꼴 i10 줄은 넘치게 남기고 거절한다(I 절).
- **PID** — 질량 PID 가 읽기마다 갈리면(줄이 32열에서 끝나 PID 칸이 없는데 정수 폭 읽기가 25-32열에서 PID 를 읽는다 — 8칸 MASS 에
  붙은 8자리 PID) 다른 읽기의 PID 는 덱의 파트일 때만 후보로 친다. 후보가 둘 이상이고 그 하나라도 고른 PID 면 `extract-parts` 는
  줄을 대고 **거절**한다. PID 없는 정수꼴 질량 「1000」 은 정수 폭 읽기의 MASS 가 비어(규칙 (d)) 갈리지 않는다.
  MASS 와 PID 를 다 8칸에 쓴 줄(`   95001     105     1.0       7` — 설명서 칸으로는 33-40열 PID 칸이 비고 MASS 칸에 「1.0       7」 이
  든다)도 갈린다 — PID 0(없음) / 7. 그 PID 를 고르면 거절한다(2026-11-08 전엔 설명서 칸이 깨끗하지 않아 정수 폭이 하나로 읽은 칸이라
  실었다 — 고정폭 줄은 이제 늘 설명서 칸이 하나로 읽은 칸이다).
  이월 적용의 `aux_in_part` 는 후보 전부를 보고, 재결속은 다른 읽기의 PID 가 옛 덱의 파트면 「단정하지 못한 자리」로 센다.

★보 `_ELBOW` 의 가운데 절점 MN 은 Card 1 이 아니라 마지막 옵션 카드(Card 10 — 옵션 카드는 설명서 차례 2 … 10 으로 온다 · 8칸 표 I10,
long 20 · Vol_I 156596-156638)에 있다. 2026-11-07 전엔 Card 1 만 읽어 `cleanup-nodes` safe 가 MN 을 지우고(rc 0 · 되읽기 0)
`extract-parts` 가 싣지 않았다 — 이제 걸음 · cleanup-nodes · extract-parts(싣기 · 번호 다시 매기기 · 되읽기)가 다 읽는다(콤마 ELBOW
줄 · MN 칸 안에 빈칸 · MN 칸(1-10열) 안에서 시작하는 `$` 주석은 renumber 가 거절한다 — 새 번호가 `$` 를 덮어 주석 글자가 칸 2 의 값이
됐다). 이월 적용(§52)도 같은 걸음이 MN 을 읽어 ELBOW 블록을 다른 보처럼 다룬다(나눠 쓴 절점에 MN 까지 · 11-07 밤 — 그 전엔 그 블록이
있으면 덱을 고치는 줄을 다 거절했다).

★보 `_WARPAGE` 의 SN1 · SN2 는 Card 9(ELBOW 가 있으면 그 앞 · 없으면 마지막 옵션 카드 · 8칸 표 칸 0 · 1 — Vol_I 155889 · 156529-156548)의
**스칼라 절점**(`*NODE_SCALAR` · `_VALUE` — 번호는 `*NODE` 와 겹치지 않는다, Vol_I 214757)이다. 2026-11-07 전엔 아무 걸음도 SN 을
읽지 않았다 — `cleanup-nodes` safe 는 SN 이 `*NODE` 번호면 지웠고, `extract-parts` 는 `*NODE_SCALAR` 를 통째로 버려 뽑은 보가 없는
스칼라 절점을 가리켰다(rc 0 · 되읽기 0). 이제 같은 걸음이 SN 을 읽어 — cleanup-nodes 는 지키고 · 되읽기는 스칼라 절점 정의를 보고,
extract-parts 는 그 스칼라 절점 줄을 싣고 번호를 다시 매길 때 SN 칸과 NID 를 같은 새 번호로 바꾸며 되읽기도 SN 을 잰다(덱에 없으면
rc 1). restack 의 지운 절점 보고는 WARPAGE · ELBOW 블록의 정수를 다 보지 않고 절점 칸(Card 1 · SN · MN)만 본다(EID 가 지운 절점
번호와 같아 거짓으로 적던 것). 새 절점 번호의 바닥(assemble · `id_floor`)도 스칼라 절점 번호 위다(회귀 `test_aux_card_walkers.py` E 절 ·
`test_dead_node_list_cards.py` C 절 · `test_id_floor.py` G 절). 이월 적용(§52)도 같은 걸음이 SN 을 읽어 WARPAGE 블록을 다른 보처럼
다룬다(나눠 쓴 절점에 SN 까지 · 조각의 절점 바닥은 스칼라 절점 번호 위 · 11-07 밤).

★옵션 카드(SN · MN)의 절점도 Card 1 처럼 **읽기를 가릅니다**(2026-11-22) — 8칸 표로 자른 칸(LS-DYNA 가 읽는 칸)이 하나로 읽은
절점이고, 칸이 어긋난 줄의 공백 토큰 차례 · 절점 칸을 칸으로 못 읽은 줄(칸 안에 빈칸)의 정수 전부가 다른 읽기입니다. cleanup-nodes 는
둘 다 지키고(못 읽은 줄은 `[WARN]` 으로 댄다) · extract-parts 는 칸 읽기를 싣고 다른 읽기만 말하는 절점은 덱(`*NODE` · 스칼라 절점)에
있으면 싣습니다 · 되읽기는 그 가운데 입력에 있던 것만 잽니다. 전엔 칸이 어긋난 줄을 공백 토큰 차례로만 읽어, 칸 0 에 `1 2` 가 끼면
칸 1 의 SN2 를 놓쳐 extract-parts 가 그 스칼라 절점을 싣지 않았고(종료 코드 1 · 되읽기가 없는 1 · 2 를 잡았다), MN 칸에 `1 2 3  104` 가
있으면 cleanup-nodes 가 104 를 지웠습니다(회귀 `test_option_card_readings.py`).

★절점 칸 **개수**까지 적는 이유 — '칸 2부터 끝까지' 로 뭉개면 보의 `RT1`·`RR1`·`LOCAL` 과
안전벨트의 `SBRID`·`SLEN` 이 절점이 된다. 세기만 하면 과포함(안전한 방향)이지만, **번호를
다시 매길 때는 그 칸을 덮어써 카드가 깨진다.** 회귀 L-3·L-4·L-12 가 그 셋을 각각 지킨다.

★`*ELEMENT_SEATBELT_*`(ACCELEROMETER·PRETENSIONER·RETRACTOR·SENSOR·SLIPRING)는 옵션이 아니라
**다른 키워드**다 — 10칸 폭 표이고 PID 칸이 없다. 추측하지 않고 미지원 · **PID 없음**으로 둔다. 그래서 `extract-parts` 는
그 장치가 고른 띠에 붙었는지 **증명할 수 없다** — 고른 파트에 `*ELEMENT_SEATBELT` 가 있고 덱에 장치 키워드가 있으면 **거절**하고
(rc 1 · 산출 없음 · 장치 키워드와 「파일:줄」 을 댄다), 안전띠를 고르지 않았으면 싣지 않고 `dropped_keywords` 에 센다. 칸 1 을
PID 로 짐작하지 않는다(예전엔 그 조각이 고른 PID 와 우연히 같으면 띠와 상관없이 거절했다). 가속도계(`_ACCELEROMETER`)는 띠가
아니라 절점의 가속도를 재는 장치라 띠와 무관할 수 있다 — 거절하지 않고 버려 `dropped_keywords` 에 센다. 데이터 줄이 없는 장치
블록(키워드 줄 · 주석뿐)은 장치로 세지 않는다(사용자 결정 2026-11-07). 따라가지 않는 파일 인클루드(`*INCLUDE_TRANSFORM` …)의
안에 있을 장치는 §48.2 의 거절이 막는다 — 그런 인클루드가 있으면 띠를 고르지 않아도 거절한다(재검토 N2).
`*ELEMENT_MASS_NODE_SET` 도 미지원이다: 칸 1 이 절점이 아니라 **절점 세트 ID** 라서, 절점으로
읽으면 엉뚱한 절점을 지키고 세트 멤버는 놓친다.

★`*ELEMENT_BEAM_PULLEY` · `*ELEMENT_BEAM_SOURCE` 도 보의 옵션이 아니라 **다른 키워드**다 — 8칸 표(I10)이고 PID 칸이 없다
(PUID BID1 BID2 PNID … · BSID BSNID BSEID … — Vol_I 156795 · 156905). 예전엔 보의 옵션으로 읽어 칸 1(BID1 · BSNID)을 PID 로
셌다(고른 보에 붙은 도르래를 rc 0 으로 버렸다). `extract-parts` 는 그 장치가 고른 보 요소(BID1 · BID2 · BSEID)를 가리키거나, 번호가
0(LS-DYNA 가 이웃 보를 스스로 찾는다)인데 고른 파트에 보가 있으면 **거절**하고(「파일:줄」 과 까닭을 댄다), 그 밖은 버려
`dropped_keywords` 에 센다(2026-11-07).

★`*ELEMENT_MASS_PART` 는 파트에 질량을 얹는 카드다 — ID(I8) ADDMASS(F16) FINMASS(F16) LCID MWD, **칸 0 이 PID** 이고 요소 번호 ·
절점 칸이 없다(Vol_I 160135-160207). 예전엔 질량 카드의 칸 3 을 PID 로 읽어 `extract-parts` 가 고른 파트의 추가 질량을 조용히
버렸다 — 이제 고른 PID 면 싣는다. `_SET` 은 칸 0 이 **파트 세트 ID** 다 — 목록 · 열 꼴 `*SET_PART` 를 풀어 세트가 다 고른 파트면 싣고
(세트도 실린다), 하나도 아니면 버리고, 일부만 고르거나 세트를 풀 수 없으면(`_ADD` · `_GENERAL` · `_GENERATE` … · 덱에서 못 찾음)
줄을 대고 **거절**한다(질량은 세트 전체에 나눠 얹힌다 — 일부만 실으면 남은 파트에 얹히는 질량이 바뀐다). 번호 바닥 · 이월 적용의
걸음은 이 카드를 요소로 세지 않고(EID 가 없다), `cleanup-nodes` 는 그 줄의 정수(LCID …)를 절점으로 세지 않는다.

#### 왜 `ElemFamily` 를 넓히지 않았나

`ElemFamily`(격자 3족)를 보 족까지 넓히면 **그 값을 보는 소비자 셋이 조용히 바뀐다.**

| 소비자 | 넓혔을 때 |
|---|---|
| `ModelAssembler::ecBuildIndex` | `famOf` 가 `'S'`/`'H'`/**`'T'`(그 밖 전부)** 라서 보가 **티쉘로 거짓 분류**되고, `countByPid` 가 보·질량까지 세어 **파트 요소 수가 바뀐다** |
| `KFileReader` | 섹션별 카드 줄 수로 요소를 읽는다 |
| `cnrb2spring` | `supported`/`extraCards` 로 거절을 판정한다 |

그 셋은 격자만 다루면 된다. 그래서 지식은 **한 파일에 모으되**(사본을 만들지 않는다) 축을
갈라, `cleanup-nodes`·`extract-parts` 만 `auxElementCard` 를 묻는다. 두 판정기는 **배타적**이다 —
격자 족이면 `auxElementCard` 가 `NONE` 을 돌려준다.

실측으로 확인했다: 이 변경 뒤 `test_roundtrip_bytes` **46 변형 통과·실패 0**(덱 바이트 불변),
요소 관련 회귀 8개 전수 통과. 즉 기존 소비자는 **하나도** 영향을 받지 않았다.

### 48.6 카드 줄 수는 `elementCardSpan` 에서 온다

고차 솔리드의 둘째 절점 카드를 빠뜨리면 그 요소의 절점 절반이 사라진다. 그 판정은
`include/parser/ElementCardLayout.h` 의 `elementCardSpan` 하나뿐이고 §47.7 과 같은 것을 쓴다.
회귀 H-1·H-3 이 20절점 육면체로 그 자리를 지킨다.

---

> 모르는 YAML 키는 경고하고 무시한다(2026-10-16) — `[WARN] [extract-parts] 모르는 키는 무시한다: <키>`(`include:` 아래도 같다).
> 그 전에는 아무 말이 없었다. 회귀 `test_extract_parts.py` A-uk.

## 49. `cad_solid_merge_to_deck` — StepForge 조각을 기존 덱에 넣기

```
KooRemapper cad_solid_merge_to_deck <config.yaml>
```

```yaml
model: deck.k                      # 넣을 대상 덱(이미 있는 덱)
output: merged                     # → merged.k · merged_fragment_map.json
fragment: stepforge_fragment.k     # StepForge export_part_fragment 의 조각 .k
fragment_map: stepforge_fragment.json   # 그 대응표 JSON
# deck_unit: mm-t-s                # 대상 덱의 단위(기본값)
```

예제는 `examples/cad_solid_merge_to_deck/` 에 있다. 조각·대응표는 StepForge 의 **실물 산출**이다
(합성 과제 K2라이브-B, 2026-10-16 — 파트 4 · 시작 번호 500001/600001/900).

### 49.1 왜 우리 op 인가

StepForge 와의 경계 합의(저쪽 `docs/BOUNDARY-DYNAFORGE.md` §1·§3-3)가 일을 이렇게 나눴다 — 조각을
**쓰는** 것은 StepForge, 그 조각을 기존 덱에 **넣는** 것은 우리다. 이미 있는 덱의 바이트를 바꾸는 일이라서다.
두 앱은 서로를 부르지 않고 **파일로만** 주고받는다.

### 49.2 받기 전에 계약 그대로 본다

| 보는 것 | 어긋나면 |
|---|---|
| 대응표의 칸 집합 — 맨 위 `unit`·`frame`·`ranges`·`parts` · `ranges` 의 `node`·`elem`·`pid`·`sid` · `parts[]` 의 여덟 칸 | 모르는 칸·빠진 칸 → 거절 |
| `unit` = `deck_unit` · `frame` = `world` | 거절(환산·좌표 변환을 하지 않는다) |
| 번호가 `ranges` 안이고 lo·hi 가 **실제로 쓴** 최소·최대인가 | 거절 |
| 대응표의 파트와 조각의 `*PART` 가 같은 집합인가 | 거절 |
| 파트마다 요소 수·요소 구간 · 그 요소가 쓰는 절점 = 절점 구간 · **`coord_sha`** | 거절 |
| `ranges.sid` 가 `null` 인가(조각에 세트가 없다) | 아니면 거절 |
| 계약 밖 키워드(`*SET_*`·`*MAT_ADD_*`·열 재질 `*MAT_THERMAL_*` · 번호 이름 `*MAT_T01`~`*MAT_T18`(11-08 전엔 받았다) …)·칸 폭 접미사·자유 형식 줄 | 거절 |

`coord_sha` 는 저쪽 `core/remesh_impact.coord_sha` 와 **같은 식**이다 — 절점마다 좌표 셋을 `%16.9e` 로 이어
한 줄로 만들고, 줄들을 사전순으로 정렬해 `\n` 으로 이은 것의 SHA-256 앞 16자. 번호·순서와 무관하다.
실물 조각에서 저쪽 값과 우리 값이 4/4 같았다(2026-10-16).

### 49.3 번호를 어떻게 옮기나

- ★**조각 번호가 대상 덱의 최대값(인클루드 닫힘까지 — §3.1(h)) 위에 이미 있으면 옮기지 않는다**(2026-10-16 ·
  요청 때 발행). 그때 대응표 번호가 곧 덱 번호다 — `id_floor`(§51)가 낸 시작 번호로 조각을 받은 경우가 이렇다.
  번호 종류(절점·요소·PID)마다 따로 정한다.
- 최대값 이하에 걸치면 그 **바로 위로** 옮긴다 — 저쪽 기본값(1)으로 받은 조각의 과도기 길(Q5)이다. 최대값 아래의
  빈 번호에 들어맞는 조각도 옮긴다(겹치지 않음을 닫힘 전체에서 번호마다 따지지 않는 보수 쪽이다).
- 어느 쪽인지 콘솔이 말한다 — 「옮기지 않았다 — 대응표 번호 = 덱 번호」 / 「옮겼다 — … 최대값 이하에 걸쳤다」.
- PID·SECID·MID 는 **한 이동량**이다. 저쪽 라이터가 셋을 같은 번호로 쓰고 `ranges.pid` 가 셋의 대역이므로,
  덱에 넣은 뒤에도 그 규약이 선다. 이동량은 세 번호 공간의 최대값 중 가장 큰 것 위로 잡는다.
- **좌표 글자는 바이트 그대로** 둔다. 번호 칸만 대상 덱의 폭(8 · `i10=y` 면 10)으로 다시 쓴다. long 폭 덱은
  받지 않는다(좌표 칸도 넓어져 글자를 그대로 둘 수 없다).
- 솔리드의 두 줄 꼴 카드(EID PID / 절점)도 같은 규칙으로 옮기고 꼴은 그대로 둔다.
- 넣을 블록은 주 덱의 **첫** `*END` 앞에 한 벌 둔다(LS-DYNA 는 거기서 읽기를 멈춘다 — §52.3). 그 전에 블록을 **다시 읽어** 파트마다 `coord_sha` 를 한 번 더 잰다. 쓴 뒤에는
  다른 op 처럼 파트별 요소 수를 대조한다(넣은 파트까지).

### 49.4 산출

- `<output>.k` — 원래 덱의 줄은 차례대로 그대로 두고, 그 뒤 첫 `*END` 앞에 조각을 넣은 덱. 넣은 자리 머리에
  `$ 번호(조각 → 이 덱) — 절점 …→… · 요소 …→… · PID·SECID·MID …→…` 가 남는다.
- `<output>_fragment_map.json` — **같은 칸 집합**의 대응표를 덱 번호로 옮긴 것(`coord_sha` 는 그대로).
  번호 이동을 되짚을 수 있고, 뒤에 재결속·대조가 읽는다.
- 저쪽 **자리표시 물성**(RO = E = 1.0 — 일부러 눈에 띄게 둔 값)은 그대로 넣고 MID 마다 경고한다.
  해석 전에 실물 물성으로 바꿔야 한다.
- 조각 파일 맨 앞의 UTF-8 BOM 은 떼고 넣는다(2026-11-21). 그 전 판은 rc 0 에 조각의 BOM 붙은 `*KEYWORD` 줄을 앞 블록의 데이터 줄 자리에
  실었다(되읽기 검증은 통과라고 말했다). 대응표 JSON 앞의 BOM 은 그대로 거절한다(「대응표 JSON 문법 — 0째 바이트: 값이 아니다」).

### 49.5 아직 하지 않는 것

- 세트가 든 조각(`ranges.sid` 가 `null` 이 아님) — 저쪽 조각은 늘 `null` 이다.
- 단위 환산 · 좌표 변환 — 다르면 거절한다.
- 번호 발행표(`IdAllocator` 대역표)가 서면 저쪽이 우리가 발행한 시작 번호로 쓰고, 이 op 은 옮기지 않고
  `ranges` 를 발행한 대역과 **대조**해 다르면 거절하게 된다(경계 Q7). 그 표는 아직 없다.

---

> **모르는 YAML 키는 거절한다**(2026-10-16 · rc 1) — 형제 op(`id_floor` · 재결속)과 같다. 그 전에는 아무 말 없이 넘겨 `deck_units:`
> 같은 오타가 기본 단위(`mm-t-s`)로 넣게 했다. 회귀 `test_cad_solid_merge.py` D10.

## 50. `rebind_entities_after_remesh` — 재메시 뒤 덧붙인 블록을 새 덱 번호로 다시 묶기

```
KooRemapper rebind_entities_after_remesh <config.yaml>
```

```yaml
old_deck: v1.k                # 덧붙인 블록이 가리키던 덱(그 번호의 정본)
new_deck: v2.k                # 다시 구운 덱
entities: ours.k              # 우리가 덧붙인 블록만 든 .k — 바뀌지 않는다
output: ours_rebound.k        # 새 덱 번호로 옮긴 블록 — new_deck 과 함께 *INCLUDE 해 쓴다
range_diff: range_diff.json   # (선택) StepForge 구간 표 — 두 덱을 coord_sha 로 대조한다
tolerance: 1.0e-3             # (선택 · 2026-10-17) 좌표 공차 — 주지 않으면 정확 일치만
```

**왜(2026-10-16).** StepForge 덱은 메시 잡마다 파트 순서대로 **전역 재번호**해 통째로 다시 쓴다. 그 위에 덧붙인
세트·SPC·이력·CNRB 는 다음 메시 잡에서 번호가 어긋난다(StepForge `BOUNDARY-DYNAFORGE.md` §3-6). 재결속은 경계 합의로
우리 몫이고, 입력은 구간 표 + 좌표 기준이다(Q12). 이름은 경계 문서의 이름 그대로다.

**짝 찾기.** 옛 절점마다 (그 절점을 쓰는 파트의 `*PART` **제목**, 좌표 `%16.9e`×3 — `coord_sha` 와 같은 표기)가
**정확히** 같은 새 절점을 찾는다. 기본은 공차와 「가장 가까운 절점」을 쓰지 않는다 — 다시 굽지 않은 파트는 좌표가 바이트
그대로이고(저쪽 `coords.same`), 가까운 절점으로 옮기면 물리가 조용히 바뀐다.
**`tolerance` 는 줄 때만이다(2026-10-17 · 사용자 결정).** 정확한 짝이 없는 절점만, **같은 파트 제목** 안에서 그 거리 안의
새 절점이 **하나**일 때 짝짓는다 — 없거나 여럿이면 못 풀고, 옛 절점 둘이 새 절점 하나로 몰리면(공차가 격자보다 크다)
거절한다. 공차로 짝지은 수와 가장 큰 거리를 `[WARN]` 으로 말한다. 그때 요소는 (파트 제목, **짝지은 새 절점 번호 집합**)으로
찾는다(좌표가 조금 움직였으므로 좌표 집합은 못 쓴다). 음수·숫자가 아닌 값은 거절한다. 맞닿은 두 파트는 같은 자리에 절점을
따로 두므로(저쪽 덱 꼴) 파트 제목으로 가른다. 칸 자리는 `info --strict` 와 같은 정본(`parser/NodeRefs`)이다.

| 거절(rc 1 · 산출 없음) | 까닭 |
|---|---|
| 짝이 없다 · 여럿이다 | 다시 구운 파트의 사라진 자리 — 구간 표를 주면 그 파트가 `resized` 라고 말한다 |
| 블록에 모르는 요소·파트 카드(초기변형률 · 세트 길이가 맞지 않는 초기응력 · `_GENERATE` 세트 …) | 칸 뜻을 단정하지 못한다 |
| 정본이 칸 뜻을 단정 못 한 자리(`*BOUNDARY_SPC_NODE_ID` 같은 변종 · 강제운동 Card 3 · 절점 칸의 `&` …) | 「모르는 칸은 거절」 |
| 자유형식(콤마) 줄 | 제자리에 같은 폭으로 바꿔 쓸 수 없다 |
| 블록이 정의한 번호가 새 덱과 겹친다 | `*NODE` · 세트 SID · CNRB PID · `*ELEMENT_MASS` EID · LCID · CID · 보간 구속 ICID · 선형 구속 LCID |
| 구간 표의 `coords.before`/`after` 가 두 덱에서 다시 잰 값과 다르다 | 이 표의 이전·이후 덱이 아니다 |
| 덱의 `*INCLUDE` 닫힘을 다 못 읽었다(없는 파일 · `_TRANSFORM` 등) · 두 덱의 정수 칸 폭이 다르다 · 모르는 YAML 키 · output 이 읽는 파일(설정 · 두 덱과 그 인클루드 · entities · range_diff)과 같은 파일(철자 · 링크가 달라도 — 2026-11-07 전엔 entities 와 문자열로만 견줬다) | 못 본 파일의 절점을 「없다」로 읽으면 엉뚱한 짝을 짓는다 · 원본을 덮어쓰지 않는다 |
| 절점 칸이 모자란 2차 솔리드(노드 8+2 쪼갬 등) | 그 요소의 절점 소속을 다 못 본다 |
| 두 덱 어느 쪽이든 요소 번호가 겹쳐 리더가 앞 정의를 잃었다(솔리드 1 · 셸 1 처럼 족을 건넌 겹침 포함 — 2026-12-12 · 회귀 K절) | 잃은 표로 짝을 지으면 잃은 요소를 가리키는 카드가 다른 족 요소의 새 번호로 옮겨진다(예전엔 그렇게 rc 0) — 덱을 쓰는 op 의 「쓰기 거절」(DF-14)과 같은 규칙 |
| 요소 칸이 카드와 다른 족의 같은 번호를 가리킨다(`*SET_SHELL` 의 1 — 옛 덱에 셸 1 은 없고 솔리드 1 만 있다 · 2026-12-12 · 회귀 K절) | LS-DYNA 는 족마다 번호를 따로 받아 그것은 다른 요소다 — 예전엔 그 솔리드의 새 번호로 옮기고 rc 0 |

**v2(2026-10-16) — 파트와 요소도 옮긴다.** 파트는 `*PART` **제목**으로(저쪽은 메시 잡마다 PID 도 밀 수 있다 —
`pid_renumber_possible`), 요소는 **(파트 제목, 요소 절점들의 좌표 집합)** 정확 일치로 짝을 찾는다. 칸 자리는 정본
`parser/IdRefs`(파트·요소 축)다 — `*SET_PART` · 접촉 Card 1 의 SSID/MSID(SSTYP/MSTYP = 3 일 때만 · STYP 서명이 맞을 때) ·
`*CONSTRAINED_RIGID_BODIES` · `*SET_SOLID`·`*SET_SHELL`·`*SET_BEAM`·`*SET_TSHELL` · `*DATABASE_HISTORY_SOLID`·`_SHELL`·`_BEAM`·`_TSHELL`.
접촉의 세트 ID(SSTYP 0·1·2·4)는 우리 세트라 그대로다. 블록이 정의한 접촉 ID·`*DEFINE_BOX` 번호도 새 덱과 겹치면 거절한다.

받는 블록 — `*SET_NODE`(LIST·LIST_SMOOTH·COLUMN · GENERAL 의 NODE/DNODE 줄 · ADD) · `*SET_SEGMENT`(·ADD) ·
`*BOUNDARY_SPC_NODE`·`_SET` · `*LOAD_NODE_POINT`·`*LOAD_NODE_SET` · `*INITIAL_VELOCITY_NODE`·`*INITIAL_VELOCITY` ·
`*CONSTRAINED_EXTRA_NODES_NODE` · `*ELEMENT_MASS` · `*BOUNDARY_PRESCRIBED_MOTION_NODE` · `*DATABASE_HISTORY_NODE`·`_SET` ·
`*CONSTRAINED_NODAL_RIGID_BODY` · `*DEFINE_COORDINATE_NODES` · `*DEFINE_CURVE`(·`_TITLE`) · `*NODE`(블록 자신의 절점) ·
(v2) `*SET_PART`·`*SET_SOLID`·`*SET_SHELL`·`*SET_BEAM`·`*SET_TSHELL`(목록·칸·ADD) · `*DATABASE_HISTORY_SOLID`·`_SHELL`·`_BEAM`·`_TSHELL`(·`_SET`) ·
`*CONSTRAINED_RIGID_BODIES` · `*CONTACT_*` · `*DEFINE_BOX` ·
(2026-10-17) `*DAMPING_PART_MASS`·`*DAMPING_PART_STIFFNESS`(·`_SET`) · `*INITIAL_STRESS_SOLID`·`*INITIAL_STRESS_SHELL`(·`_SET`) ·
(2026-12-11 · 사용자 결정 K5 (가)) `*DEFINE_ELEMENT_DEATH_SOLID`·`_SHELL`·`_BEAM`·`_THICK_SHELL`(·`_TITLE` · `_SET`) — Card 1 칸 1 = EID 를
(파트 제목, 요소 절점 좌표 집합)으로 옮기고 `_SET` 은 블록의 세트 번호라 그대로다(제목 뒤 줄이 둘 이상인 `_TITLE` 은 정본이 단정하지 않아
거절 · 예전엔 그 카드가 든 블록을 통째로 거절했다) ·
(2026-12-21 · 사용자 결정) 온도(`*INITIAL_TEMPERATURE_NODE` · `*BOUNDARY_TEMPERATURE_NODE`) · 열 하중(`*LOAD_THERMAL_CONSTANT_NODE` · `_VARIABLE_NODE`) · 이력 `*DATABASE_HISTORY_NODE_ID` · `_LOCAL` · `_LOCAL_ID` · 선형 구속(`*CONSTRAINED_LINEAR_GLOBAL` · `_LOCAL`) · 점용접(`*CONSTRAINED_SPOTWELD` 와 `_ID` · `_FILTERED_FORCE` 조합) · 보간 구속(`*CONSTRAINED_INTERPOLATION` · `_LOCAL`) — 절점 칸의 번호만 제자리에서 바꾼다(보간 ITYP 1 의 INID 는 블록의 세트 번호라 그대로 · 예전엔 그 카드가 든 블록을
통째로 거절했다).

**(2026-10-17) 파트 감쇠 · 초기응력 · 인클루드 덱 · 2차 솔리드.**
- 파트 감쇠 — Card 1 칸 1 = PID 를 제목으로 옮긴다. `*DAMPING_PART_MASS` 는 FLAG(칸 4) = 1 이면 Card 2(STX..SRZ)가
  따라오므로 그 줄은 건넌다(Vol_I 114601-114860). `_SET` 은 블록의 세트 번호라 그대로다.
- 초기응력 — 카드 세트마다 Card 1 칸 1 = EID 를 (파트 제목, 요소 절점 좌표 집합)으로 옮긴다. 세트 길이는 Card 1 이 정한다 —
  SOLID 는 LARGE 0 이면 1 + NINT, LARGE 1 이면 1 + NINT×(2 + ⌈(NHISV−3)/5⌉) + NTHINT×⌈NTHHSV/5⌉ · SHELL 은 LARGE 0 이면
  1 + NPLANE×NTHICK×(1 + ⌈NHISV/8⌉ + ⌈NTENSR/6⌉), LARGE 1 이면 1 + NPLANE×NTHICK×(2 + ⌈NHISV/5⌉ + 2⌈NTENSR/6⌉) +
  NTHINT×⌈NTHHSV/5⌉(Vol_I 189463-189900 · 190150-190470). 세트를 다 걸었는데 줄이 남거나 모자라면 단정하지 않고 거절한다.
  응력 줄은 한 바이트도 바꾸지 않는다 — 다시 구운 파트의 요소는 짝이 없어 못 풀린다(응력을 엉뚱한 요소에 얹지 않는다).
- 인클루드 — 두 덱은 `*INCLUDE` 로 쪼개져 있어도 된다. 닫힘 전체에서 절점·요소·파트와 겹치면 안 되는 번호를 모은다.
  한 파일 덱과 산출이 **바이트로 같다**(회귀 F절). 닫힘을 다 못 읽으면 거절한다.
- 2차 솔리드 — 리더가 절점 칸을 다 읽으므로(§45.5a) 중간절점의 소속까지 본다. TET10 덱을 받는다(예전에는 거절).

번호 칸만 같은 폭으로 바꾸고 나머지 바이트는 그대로다. 쓰기 전에 바꾼 글을 같은 정본(절점 `NodeRefs` · 파트·요소 `IdRefs`)으로
다시 보아, 가리키는 절점이 전부 새 덱이나 블록 자신에 있고 파트·요소가 새 덱에 있는지 확인한다.

예제는 `examples/rebind_entities_after_remesh/` 에 있다 — 합성이다(A 는 번호만 밀리고 B 는 3칸으로 다시 구웠다 · 두
파트는 x=2 에서 맞닿고 절점이 따로다). StepForge 작업 폴더에는 `range_diff` 는 많아도 덱이 메시 잡마다 덮어써져 **전후
쌍이 남지 않아** 실물 쌍으로는 아직 못 쟀다. 구간 표는 저쪽 꼴(`parts[]` 의 `part`·`before`·`after`·`state`·`moved`·
`resized`·`coords{before, after, same}`) 그대로이고 `coord_sha` 는 저쪽 식이다. 회귀 `tools/regress/test_rebind_after_remesh.py`
37항(변이 둘 — 파트 이름을 빼면 맞닿은 자리에서 못 풀고, 구간 표 대조를 빼면 불일치를 놓친다 · D–G절은 2026-10-17).

**아직 아닌 것.** 위에 없는 요소·파트 카드(초기변형률 · 강체 강제운동 …) · 자유형식 줄 바꿔 쓰기. (meshfix 안의 재결속은 §40 에 따로
있다 — 그쪽은 같은 덱 안에서 gmsh 가 만든 새 절점으로 `snap_tolerance` 공차를 두고 옮긴다.)

---

## 51. `id_floor` — StepForge 조각을 요청할 때 줄 시작 번호(요청 때 발행)

```
KooRemapper id_floor <config.yaml>
```

```yaml
model: deck.k                         # 조각을 넣을 덱 — 인클루드 닫힘까지 센다
output: floor.json                    # 바닥 JSON(.json 이 없으면 붙인다)
fragment_map: fragment_abc.json       # (선택) 받은 조각의 대응표 — ranges 를 바닥과 대조한다
```

**왜(2026-10-16 · 사용자 결정).** 경계 합의 Q5 는 「조각의 시작 번호는 우리가 준다」였고, 그 길을 **번호 대역표 없이**
짓기로 했다 — 조각을 **요청할 때** 대상 덱의 최대값 위 번호를 준다. 세 소비자(CLI·플랫폼·pyKooCAE)가 표의 자리를 맞출
필요가 없다. 이 op 이 경계 문서의 `id_floor`(Q7 — 대응표의 `ranges` 를 읽어 대조한다)다.

```json
{
  "deck": "deck.k",
  "basis": "인클루드 닫힘까지 센 최대값 + 1 …",
  "node_start": 13, "elem_start": 3, "pid_start": 3, "sid_start": 1,
  "check": {"fragment_map": "…", "node": "above", "elem": "above", "pid": "above", "sid": "unused"}
}
```

- 네 번호의 이름은 StepForge `export_part_fragment` 의 인자 **그대로**다 — 그대로 넘기면 된다.
- 바닥은 assemble 과 **같은 커서**다(인클루드 닫힘까지 센 절점·요소·파트·섹션·재질·세트의 최대값 + 1 — 섹션은 쌓인 카드까지 · §3.1(h)).
  절점은 스칼라 절점(`*NODE_SCALAR` · `_VALUE` — 보 `_WARPAGE` 의 SN)까지 센다 — 그 번호는 `*NODE` 와 겹치면 안 된다(2026-11-07 전엔 몰랐다).
  칸으로 읽지 못한 보 족 줄(공백으로 가른 줄 — §48.7)은 EID 를 모르니 그 줄의 정수 최대까지 센다(2026-11-08 여섯째 검토 S1 — 그 전엔
  `900 2 101 102 103` 의 EID 를 몰라 elem_start 가 그 보 아래였다 · 회귀 `test_seatbelt_card_layout.py` J-7).
  `pid_start` 는 PID·SECID·MID 셋의 최대값 위다 — 조각은 셋을 같은 번호로 쓴다. 열 재질(`*MAT_THERMAL_*` 과 그 번호 이름
  `*MAT_T01`~`*MAT_T18`)의 TMID 는 MID 와 독립된 번호라(Vol II 3-1 — 같은 수가 있어도 된다) MID 로 세지 않는다(번호 이름은 11-07 밤에 더했다).
- 그 번호로 쓴 조각은 `cad_solid_merge_to_deck`(§49)가 **옮기지 않고** 넣는다 — 두 op 이 같은 바닥을 본다.
- `fragment_map` 을 주면 쓴 범위마다 아래끝이 바닥 이상이면 `above`, 아니면 `below` 이고 하나라도 `below` 면 rc 1 이다
  (그 조각은 넣을 때 옮겨진다). 회귀 `tools/regress/test_id_floor.py` 10항.
- ★네 번호 가운데 하나라도 LS-DYNA 정수 상한(2147483647 · Vol_I 19325)을 넘으면 **내지 않는다** — rc 1 · JSON 없음 · 까닭 글에 그 이름과
  번호(2026-11-21). 예전엔 요소 번호가 상한인 덱에 `elem_start: 2147483648` 을 rc 0 으로 냈다 — 받는 쪽이 그 번호로 조각을 지으면 솔버가
  못 읽는다. 덱의 번호를 낮춘 뒤 다시 돌린다. 최대가 2147483646 이면 rc 0 · 2147483647 을 낸다. 회귀 `test_writer_width_shells.py` I-1.

## 52. `apply_carryover_plan` — StepForge 이월 계획을 덱에 적용하기(판 1 · 2)

```
KooRemapper apply_carryover_plan <config.yaml>
```

```yaml
model: deck.k                # 계획이 지문(deck.sha256)으로 고정한 덱 — 받은 바이트 그대로
plan: plan.json              # StepForge 이월 계획 — 동반 파일(field_<PID>.bin · fragment_<PID>.k · section_<PID>.k)은 같은 폴더
output: deck_applied.k       # 고친 덱 — 걸린 것이 하나라도 있으면 바꿔 넣지 않는다(rc 1 · 그 자리의 앞 파일은 그대로)
# report: my_report.json     # (선택) 보고 JSON — 기본 <output 줄기>_carryover.json · 거절해도 쓴다
# rebind: geometric          # (선택) 바꿔 넣는 PID 를 가리키는 카드를 새 조각에 자리로 잇는다 — 기본 refuse(§52.9)
# rebind_tol: 1.5            # (선택 · geometric 과 함께만) mm 가 아니라 배수 — 절점 · 겉면 두 기본 허용 거리에 같이 곱한다(§52.9)
# shared_nodes: follow       # (선택) transform · morph 줄의 나눠 쓴 절점을 움직이는 쪽으로 옮긴다 — 기본 refuse(§52.9)
# new_part_contacts: inherit # (선택) 새 파트가 닮은 옛 파트의 접촉을 물려받는다 — 기본 report(덱은 그대로 · 목록과 경고만 · §52.11)
# new_part_velocity: inherit # (선택) 새 파트에 맞닿은 이웃 파트의 초기 속도를 건다 — 기본 report(경고만 · §52.12)
```

예제는 `examples/apply_carryover_plan/` 에 있다(StepForge 진리값 판 — 판 1 · keep 2 · morph 1 · transform 1 · remesh 3 · delete 1 · 새 파트 1).
판 2 실물 둘(바깥 덱 `fc160119a36e` · 메시 덱 `f8ff42845904`)은 회귀 자료 `tools/regress/data/apply_carryover_plan/live_v2_*` 에 있다.

### 52.1 왜 우리 op 인가

CAD 개정이 오면 StepForge 가 덱 PID 마다 처리(그대로 · 강체 옮김 · 모프 · 같은 간소화로 다시 짓기 · 지움 · 사람 확인 · 새 파트)를 정하고
재료(계획 · 변위장 · 조각 · 새 셸 섹션)를 낸다(그쪽 `docs/REQUEST-2026-11-06-carryover.md` — 판 2 는 §10). 이미 있는 덱의 바이트를 고치는
일은 경계 합의(§1)로 우리 몫이다. 처리 꼴은 우리 답신 `docs/requests/stepforge-carryover-reply-2026-11-07.md`(Q1~Q8)와 사용자 결정(11-07)이 정했다.

### 52.2 계획 읽기 — 판마다 칸 표 하나

- 칸 표는 `src/parser/CarryoverPlan.cpp` 머리의 `kKeys` **한 곳**이다. 줄마다 판 1 의 칸과 판 2 가 더한 칸을 함께 적고, 모르는 칸 ·
  빠진 칸은 **그 판의** 표로 거절한다(`plan_schema`). `format` · `version`(1 · 2) · `unit`(mm-t-s) · `frame`(world)이 다르면 `plan_format`.
- 판 2 가 더한 칸 — `deck.deck_from`(raw · mesh — 보고에 되돌려 줄 뿐 덱을 relpath 로 찾지 않는다) · `deck.includes`(늘 있다) · 줄마다
  `deck`(덱 자리 — 새 파트 줄에는 없다) · 모프 줄 `field.new_section`(늘 있다 · null 일 수 있다) · `field.element_thickness`(있을 때만) ·
  review 줄 `refused_transform` · `summary` 여섯 칸(`actions` · `added` · `fields` · `fragments` · `sections` · `failed`). `deck.max` 의
  다섯 칸은 판 1 부터 있다(판 2 는 닫힘 전체에서 센다는 뜻을 넓혔다).
- 판 2 의 summary 는 줄과 대조한다 — `actions` 는 줄의 처리 수(강체가 아닌 옮김은 review 로 센다), `sections` 는 새 셸 섹션 파일을 실은
  모프 줄 수, `failed` 는 그쪽 `_failed` 와 같은 셈(못 지은 조각 · 대신 지은 조각 · 변위장 · 새 섹션). 다르면 `plan_inconsistent`.
- 계획은 **그 덱의 것**이어야 한다 — `deck.sha256` 이 model 파일 바이트의 sha256 과 다르면 `deck_sha`. 동반 파일은 `files` 의
  sha256 · 바이트로 대조한다(변위장 · 새 섹션은 바이트가 곧 값이라 다르면 거절, 조각은 값 대조가 지나면 받고 경고).
- 지문은 **담은 줄을 낸 바이트**의 것이다 — 줄은 덱을 담을 때 읽고 지문은 적용할 때 파일을 다시 열어 잰다. 잰 바이트가 담은 줄을 내지
  않으면(그 사이에 주 덱 · 인클루드 파일이 바뀌었다) `deck_changed` 로 거절한다(적대적 검토 11-07 — 계획이 바뀐 뒤의 덱 것이면 지문이
  맞아 옛 줄을 고쳐 썼다). 인클루드 파일은 닫힘이 담는 꼴(맨 앞 BOM 을 떼고 첫 `*END` 앞까지)로 견준다 — 그 뒤만 바뀐 것은 같은 줄이다.
- ★**맨 앞의 UTF-8 BOM**(2026-11-21) — 지문은 파일 바이트 그대로 재므로 BOM 도 지문에 든다. BOM 없는 덱에서 낸 계획을 BOM 붙은 덱에 적용하면
  `deck_sha` 이고 그 줄이 BOM 을 말한다(「이 덱은 UTF-8 BOM 으로 시작한다 — 계획을 낸 덱에 BOM 이 없었다면 그 세 바이트만으로 지문이
  다르다」). BOM 붙은 덱에서 낸 계획은 그대로 적용하고 산출에는 BOM 을 싣지 않는다 — 담은 줄과의 대조는 BOM 을 뺀 바이트로 한다(그 전 판은
  rc 0 에 BOM 이 실린 덱을 썼다). **조각**이 BOM 으로 시작하면 떼고 받는다(2026-12-03 — 다른 JSON 입력과 같은 꼴) — 경고 `fragment_bom` 이
  조각 이름을 대고, 지문은 뗀 바이트로도 견준다(StepForge 는 BOM 없이 쓴다 — 뗀 바이트가 계획의 sha256 · 바이트와 같으면 경고는 그 한
  줄이다). 뗀 뒤에도 다르면(개행까지 바뀐 사본) 다른 조각처럼 값 대조가 지나면 `fragment_bytes` 경고와 함께 받는다. 산출 덱에는 BOM 을
  싣지 않는다. 그 전 판은 `fragment` 줄 「조각 1째 줄 — UTF-8 BOM 으로 시작한다 — 조각은 BOM 없이 싣는다」 와 `file_mismatch` 로 거절했다
  (종료 코드 1 — 11-21 전의 까닭 글은 「키워드 밖의 데이터 줄」). 계획 JSON 앞의 BOM 은 `plan_json` 으로 거절한다(그대로).

### 52.3 처리

| 처리 | 하는 일 |
|---|---|
| keep · review | 손대지 않는다(`touches_changed` · `absorbed` · 판 2 `refused_transform` 은 보고에) |
| transform | 강체 4×4(RᵀR = I · det 1 을 1e-6 안 · 마지막 행 0 0 0 1)를 그 PID 요소의 절점 **전부**(2차 중간절점 · 셸 N5-N8)에 — 돌리면 재질 축 · 좌표계는 그대로라 경고 |
| morph | 변위장을 더한다(절점 = 그 PID 요소의 절점 전부). 판 2 `new_section` 이 지은 카드면 그 카드를 넣고 `*PART` SECID 만 잇는다(§52.7) |
| remesh | 그 PID 의 요소 · 절점을 걷고 조각을 같은 PID 로 넣는다(조각의 `new_section` 이면 카드를 넣고 SECID 를 잇는다) |
| delete | 요소 · 절점 · `*PART` 를 지운다(`*SECTION` · `*MAT` 은 남긴다) |
| 새 파트 | 조각을 넣는다. 재질 · 섹션은 StepForge 가 닮은 옛 파트의 번호로 지어 보낸 것이라 후보다(확인하라는 경고). 접촉은 `new_part_contacts` 가 정한다(§52.11). 초기 속도는 `new_part_velocity` 가 정한다(§52.12) |

지우기 · 바꿔 넣기의 번호 목록은 늘 **그 PID 의 요소**에서 구한다 — 계획의 범위로 고르지 않는다(손으로 매긴 덱은 범위 안에 다른 PID 의
번호가 끼어 있다 · §10.3 ⑤). 쓴 덱은 다시 읽어(인클루드가 있으면 닫힘째) 옮긴 자리 · 지운 번호 · 넣은 번호와 좌표 · 손대지 않은 절점 ·
파트별 요소 수 · `*PART` · 새 셸 섹션을 대조하고, **새로** 뒤집힌 솔리드나 모프가 뒤집은 셸 법선이 있으면 바꿔 넣지 않는다(쓴 임시 파일만
지운다 — §52.8).

넣는 카드(조각 · 새 셸 섹션)는 주 덱의 **첫** `*END` 앞에 한 벌만 둔다 — LS-DYNA 는 첫 `*END` 에서 읽기를 멈춘다. 쓰기가 `*END` 마다
덧붙임을 다시 넣어, `*END` 가 둘 이상인 덱이면 같은 카드가 두 벌 나갔다(쓰기의 같은 자리를 쓰는 다른 op 도 같이 고쳤다 · 적대적 검토 11-07).

### 52.4 사전 검사 — 전부 아니면 전무

한 줄이라도 걸리면 계획 전체를 적용하지 않고 걸린 것을 **모두** 보고에 담는다(덱이 반쯤 고쳐진 채 남지 않게). 판 2 가 더한 갈래 —

| 갈래(kind) | 언제 |
|---|---|
| `include_closure` | 판 2 · 덱의 `*INCLUDE` 닫힘을 다 못 읽었다(없는 · 못 연 이름 · 맨 `*INCLUDE` 가 아닌 카드 · 깊이 · 순환 · `*INCLUDE ±` · 폭이 다른 인클루드) |
| `include_mismatch` | `deck.includes` 가 우리 닫힘(주 덱 폴더 기준 상대 경로 · 바이트 sha256 · 읽는 차례 · 파일마다 한 번)과 다르다 |
| `include_edit` | 고칠 자리가 인클루드 파일에 있다 — (파일 · PID · 무엇) 목록 |
| `include_output` | 인클루드 덱의 산출을 덱과 다른 폴더에 쓰려 한다 |
| `deck_range` | 손대는 줄의 덱 자리가 우리 셈과 다르다(keep · review 는 같은 갈래의 **경고**) |
| `new_section` · `secid_collision` · `secid_order` · `element_thickness` | 모프의 새 셸 섹션(§52.7) |
| `plan_inconsistent` | summary 가 줄과 다르다 · 한 파일을 두 몫이 가리킨다 |

옵트인이 더한 갈래(§52.9) — `rebind_far`(허용 거리를 넘어 못 이은 줄) · `rebind_unsupported`(geometric 이 다시 쓰지 못하는 꼴) ·
`follow_conflict`(두 줄이 한 나눔 절점을 다른 자리로) · `quality_neighbour`(follow 이웃 요소가 뒤집혔다 — 되읽기 관문).

판 1 부터 있던 갈래(나눠 쓰는 절점 · 절점/세그먼트/요소 참조 · 정본 밖 키워드 · 풀 수 없는 세트 · 읽지 못하는 요소 블록 · EID 겹침 ·
번호 바닥 · 못 지은 조각 …)는 그대로다(기본값 — 나눠 쓰는 절점 · 바꿔 넣는 PID 를 가리키는 칸은 §52.9 의 옵트인이 풀 수 있다)
— 판 2 의 인클루드 덱에서는 그 검사가 **닫힘 전체**를 본다(인클루드 파일의 세트가 바꿔 넣는
PID 의 절점을 가리키면 주 덱에서와 똑같이 `node_ref` 로 거절하고 「`inc/sets.k` 줄 N」 처럼 그 파일 · 줄을 댄다). 판 1 계획은 `*INCLUDE` 가
있으면 `deck_include` 로 거절하고, 셸 두께가 바뀐 모프(`field.thickness`)를 `field_thickness` 로 거절한다.

★**`_DOF` 의 스칼라 절점**(2026-12-04 · 사용자 결정 「_DOF 스칼라 절점 읽기」) — 셸 `*ELEMENT_SHELL_DOF` Card 5 의 NS1-NS4 · 솔리드
`*ELEMENT_SOLID_DOF`(`_ORTHO_DOF`) Card 6 의 NS1-NS8(둘 다 **칸 3 부터** — 칸 1 · 2 는 빈칸, Vol_I 162243-162261 · 163957-163990)을 공용
리더가 읽는다. 그 번호는 보 `_WARPAGE` 의 SN 처럼 「나눠 쓰는 절점」 으로 센다 — 옮기거나 바꿔 넣는 PID 의 절점을 NS 가 가리키면
`shared_nodes`. 옮기기 · 모프는 스칼라 절점(좌표가 없다)을 건드리지 않고, 지우기는 요소째 지운다(`*NODE_SCALAR` 정의는 남긴다). 바꿔
넣기만 그 PID 에 NS 를 쓰는 `_DOF` 요소가 있으면 `opaque_elements`(그 PID — 조각 요소에 스칼라 절점을 물려줄 규칙이 없다). `*NODE_SCALAR` ·
`_VALUE` 는 참조 없는 키워드다(NID · NDOF · 초기값뿐 — Vol_I 214753). 이 전 판은 `_DOF` 블록이 하나라도 있으면 덱을 고치는 줄을 다
`opaque_elements` 로 거절했고, `*NODE_SCALAR` 가 있는 덱의 바꿔 넣기 · 지우기를 늘 `ref_unscanned` 로 거절했다.

★**줄마다 절점 칸이 있는 카드**(2026-12-21 · 사용자 결정) — 온도(`*INITIAL_TEMPERATURE_NODE` · `*BOUNDARY_TEMPERATURE_NODE`) · 열 하중(`*LOAD_THERMAL_CONSTANT_NODE` · `_VARIABLE_NODE`) · 이력 `*DATABASE_HISTORY_NODE_ID` · `_LOCAL` · `_LOCAL_ID` · 선형 구속(`*CONSTRAINED_LINEAR_GLOBAL` · `_LOCAL`) · 점용접(`*CONSTRAINED_SPOTWELD` 와 `_ID` · `_FILTERED_FORCE` 조합) · 보간 구속(`*CONSTRAINED_INTERPOLATION` · `_LOCAL`)의 절점 칸을 정본(`parser/NodeRefs`)이
읽는다. 바꿔 넣거나 지우는 PID 의 절점을 가리키면 `node_ref` 로 그 카드 · 줄 · 절점을 짚고, 가리키지 않으면 받는다. 이 전 판은 그 카드가 덱에 있기만
해도 「증명할 수 없다」(`ref_unscanned` · 이력과 점용접은 `not_checked`)로 바꿔 넣기 · 지우기를 늘 거절했다. 줄마다 가중 · 식 · 값이 딸려 있어 `rebind: geometric` 도
이 카드를 잇지 않는다(`rebind_unsupported` · §52.9). 보간 구속의 INID 가 절점 **세트**(ITYP 1)여도 같다 — 그 세트(`_ADD` 로 품은 세트까지)가 바꿔 넣는 PID 의
절점을 담으면 세트를 다시 쓰지 않고 그 카드 · 줄 · 세트를 `rebind_unsupported` 로 거절한다(2026-12-22 고침 — 전엔 세트의 멤버가 새 조각의 절점으로 바뀌어 독립
절점과 가중이 말없이 달라졌다).

★**요소 죽임 `*DEFINE_ELEMENT_DEATH_*`**(2026-12-11 · 사용자 결정 K5 (가)) — 맨 키워드 · `_TITLE` 의 Card 1 칸 1(EID)을 번호 참조 정본
(`parser/IdRefs`)이 읽는다 — 바꿔 넣거나 지우는 PID 의 요소를 가리키면 `elem_ref`. `_SET` 은 세트 번호라(칸 1 SID · 나머지 TIME · BOXID ·
INOUT · IDGRP · CID · PERCENT 에 절점 · 요소 · 파트 ID 가 없다 — Vol_I 139544-139600) 참조 없는 키워드다. 이 전 판은 정본도 참조 없는 키워드
표도 이 키워드를 몰라 그 카드가 든 덱의 바꿔 넣기 · 지우기를 늘 `ref_unscanned` 로 거절했다(회귀 `test_apply_carryover_plan.py` H-10).

★**바꿔 넣기와 `_ORTHO`**(2026-12-04 · 사용자 결정 「열셋 모두 고친다」 8) — 조각 요소는 한 부모 안에 놓이지 않는다(다시 짠 메시). 그 PID 의
솔리드가 **모두** 같은 `*ELEMENT_SOLID_ORTHO`(다른 옵션 없음)이고 A · D 가 같으면(값 대조) 그 방향을 조각 솔리드에 물려준다 — 조각의 맨
`*ELEMENT_SOLID` 블록을 `*ELEMENT_SOLID_ORTHO` 로 쓰고 카드마다 A · D 두 줄(원문)을 붙인다(restack · merge 의 「부모가 모두 같은 키워드 ·
덧카드」 규칙과 같다). 맨 솔리드와 섞였거나 · 요소마다 A · D 가 다르거나 · `_ORTHO` 에 다른 옵션을 쌓았으면 물려줄 방향이 하나로 정해지지
않아 그 PID 를 `opaque_elements` 로 거절한다(까닭에 셋 가운데 무엇인지). 이 전 판은 옛 요소를 지우며 A · D 를 글 없이 버렸다(종료 코드 0).
회귀 `test_apply_carryover_plan.py` H-2m ~ H-2o.

StepForge 권고 넷도 받는다(그쪽 `591d5b5` · D-681 · 사용자 결정 11-07 밤). 넷 다 LS-DYNA 가 덱을 읽는 꼴로 가른다.

- **요소 `_TITLE` 블록**(`*ELEMENT_SOLID_TITLE` · `*ELEMENT_SHELL_TITLE` · `*ELEMENT_TSHELL_TITLE`)은 다 읽은 블록이 아니다 — TITLE 은
  이 키워드들의 설명서 옵션이 아니어서 블록 첫 줄이 제목 카드인지 근거가 없다. 그 블록에 요소가 있을 수 있는 PID(데이터 줄마다 둘째
  칸 — 두 읽기를 다 덮게 넉넉히)를 고치는 줄은 `opaque_elements`(그 PID)로 거절하고 keep · review 는 둔다. 우리 리더도 짐작으로 읽는다
  (11-07 밤 실측) — 솔리드 · 티쉘은 제목 카드가 없다고 보아 글자 제목은 칸이 안 읽혀 버려질 뿐이고, 숫자꼴 제목(「10 20」)은 두 줄 카드
  머리가 되어 다음 요소 카드를 절점 줄로 삼킨다(EID 10 · PID 20 이 생기고 요소 1 이 사라졌다). 셸은 첫 줄의 첫 토큰이 정수가 아닐 때만
  제목으로 버려 숫자꼴 제목이 요소 하나가 된다.
- **정수 칸의 실수 꼴** — NIP `5.000e+00` 처럼 실수 꼴로 쓴 정수 값은 그 정수로 읽는다(LS-DYNA 실행 기록이 NIP `3.000E+00` 을 3 으로
  받는다 · 그쪽 말뭉치 52 덱). 새 셸 섹션 카드의 줄 셈(Card 1 의 ELFORM · NIP · ICOMP — §52.7)이 받는다. 정수가 아닌 값(`2.5`)과
  10진이 아닌 꼴(`0x2` · `inf` — 덱 칸은 10진만 · 실수 칸 T1~T4 도 같다 · 11-08)은 거절한다. ID 칸(SECID)은 정수 글자만 받는다.
- **열 재질의 번호 이름**(`*MAT_T01`~`*MAT_T18`)은 MID 를 정의하지 않는다 — TMID 는 MID 와 독립된 번호다(Vol II 2-9 · 3-1).
  `*MAT_THERMAL_*` 과 `*MAT_ADD_*` 처럼 공용 MID 훑기에서 뺀다 — 조각의 MID 가 열 재질의 TMID 로만 있으면 「덱에 없다」(`fragment`)이고,
  새 MID · 번호 바닥(`id_floor` 의 `pid_start` 등)이 TMID 위로 올라가지 않는다. 11-08 부터 다른 훑기도 같은 판정
  (`cards::isThermalMaterialKeyword`)을 쓴다 — `info --strict` 의 겹침 · 참조(§11), matdb, merge, hfdamp, `cad_solid_merge_to_deck`
  (예전엔 번호 이름을 구조 재질로 보아 `*MAT_ELASTIC 2` + `*MAT_T01 2` 를 strict 가 「망가진 카드」로 막았다).
- **두 번 정의된 SECID · MID** — 손대는 PID(옮기기 · 모프 · 바꿔 넣기 · 지우기)의 `*PART` 가 가리키는 SECID 나 MID 를 닫힘의 두 블록 이상이
  정의하면 그 줄을 `part_duplicate` 로 거절한다(LS-DYNA 는 같은 번호의 둘째 정의에서 멈춘다 — StepForge 도 그 줄에서 멈춘다). 보고에 정의마다
  자리(인클루드면 파일 · 줄)를 댄다. SECID 정의는 카드 묶음마다다(번호 커서와 같은 셈 — 한 키워드 아래 쌓인 묶음끼리도 센다 · `_TITLE` 의
  빈 제목 줄도 제목이다 · 11-08). MID 정의는 블록마다 첫 카드다. keep · review 줄은 손대지 않으니 거절하지 않는다. 예전엔 빈 제목 줄을
  건너뛰어 SECID 카드를 제목으로, 두께 `3.0` 을 SECID 3 으로 읽어 SECID 3 을 쓰는 줄을 거짓 거절했다.

### 52.5 판 2 — 인클루드가 있는 덱(「주 덱만 고침 · 인클루드면 거절」 · 사용자 결정 11-07)

- `deck.includes` 를 우리 닫힘(`include_closure::read` — 그쪽 §10.3 ① 과 같은 규칙)과 **글자 그대로** 견준다. 같아야 받는다.
- 사전 검사는 닫힘 전체를 **읽기만** 한다 — 펼친 줄(`include_closure::inlined` — 줄마다 온 파일 · 줄을 함께 낸다)과 닫힘째 읽은 메시로
  참조 · 나눠 쓴 절점 · 세트 · 접촉 · 정본 밖 키워드 · SECID · MID · 번호 바닥 · 덱 자리를 본다.
- **주 덱만 고친다.** 고칠 자리 — 바꿀 PID(옮기기 · 모프 · 바꿔 넣기 · 지우기)의 요소 · 그 요소의 절점 · `*PART` · 새 섹션이 옮길 옛 섹션
  카드 — 가 하나라도 인클루드 파일에 있으면 거절하고 `include_edit` 에 (파일 · PID · 무엇)을 적는다. 넣는 카드는 늘 주 덱의 **첫** `*END` 앞이다(§52.3).
  인클루드 파일은 쓰지 않는다 — output · report 가 닫힘의 파일과 같으면 아무것도 쓰기 전에 거절한다(§52.8).
- 산출은 `*INCLUDE` 줄을 **그대로** 둔다. LS-DYNA 와 우리 리더는 그 이름을 산출 덱의 폴더에서 찾으므로 산출은 덱과 **같은 폴더**에만
  쓴다(`include_output`). 「덱의 폴더」 는 model 경로를 **준 그대로의** 폴더다 — 덱이 심볼릭 링크면 링크가 놓인 자리(닫힘 · 산출 규칙 ·
  되읽기가 모두 이 한 폴더를 쓴다 · 폴더 자체의 별칭은 정규화해도 같은 자리다). 쓴 뒤 산출의 닫힘이 대조한 닫힘(파일 · 바이트)과 같은지
  보고 그 닫힘째 다시 읽어 대조한다. 되읽기는 바꿔 넣기 전의 임시 파일에서 줄을 읽되 `*INCLUDE` 이름은 **output 을 준 그대로의 폴더**(덱이
  놓일 자리)에서 푼다 — 임시 파일은 링크를 따라간 폴더나(output 이 다른 폴더의 파일을 가리키는 링크) 시스템 임시 폴더(읽기 전용 덱 폴더의
  쓸 수 있는 output)에 있을 수 있다. 예전엔 그 폴더에서 풀어 맞는 산출을 `verify`(「닫힘이 다르다」)로 거절했다(2026-11-08 · 적대적 검토 S6).
- 보고의 `deck.includes` 가 대조한 닫힘을 되돌려 준다(판 1 · 대조하지 못했으면 null).

### 52.6 판 2 — 줄마다 덱 자리(「손대는 줄은 거절 · keep/review 는 경고」 · 사용자 결정 11-07)

줄의 `deck`(`node` [최소, 최대] · `node_count` · `elem` [최소, 최대] · `elem_count` · `contiguous` · `secid` · `mid`)를 닫힘째 다시 센다 —
그쪽 `KDeck.part_ranges()` 와 같은 셈(그 PID 의 솔리드 · 셸 · 두꺼운 셸 요소가 가리킨 **서로 다른** 절점 — 2차 중간절점 · 8절점 셸 N5-N8
포함 · 0 제외 · `contiguous` 는 절점 · 요소 둘 다 빈 데가 없나 · 요소가 없으면 범위 · `contiguous` 가 null · `*PART` 가 없으면 SECID · MID 가
null). 칸 하나라도 다르면 손대는 줄은 `deck_range`(칸 · 계획 값 · 우리 값)로 거절, keep · review 줄은 같은 갈래로 경고만 한다.

### 52.7 판 2 — 셸 두께가 바뀐 모프의 새 섹션(답신 Q8 · 그쪽 §10.3 ② ③)

- `field.new_section` 이 null 이면 섹션을 그대로 둔다(두께 칸 `field.thickness` 가 있어도 — 사람이 정한 두께 · §10.2).
- 지은 카드(`{secid, thickness, file: "section_<PID>.k", why}`) — 파일은 `files` 의 지문과 같아야 하고, 엄격히 읽어 `*KEYWORD` · 셸 섹션
  카드 **하나**(`*SECTION_SHELL` · `_TITLE` — 제목 · Card 1 · Card 2 · ICOMP 1 이면 각도 카드 · 그 밖의 줄 · 쌓인 둘째 카드 · 사용자 정의 셸
  ELFORM 101~105 는 거절) · `*END` 여야 한다. Card 1 의 ELFORM · NIP · ICOMP 는 실수 꼴로 쓴 정수(`5.000e+00`)도 그 정수로 읽는다
  (§52.4 StepForge 권고 — 정수가 아닌 값 · 10진이 아닌 꼴(`0x2`)은 거절).
- 카드는 덱의 옛 카드(그 PID 주 덱 `*PART` 의 SECID — 주 덱에 하나뿐)를 **그대로 옮겨** SECID(Card 1 앞 10칸)와 T1~T4(Card 2 앞 40칸)만
  바꾼 것이어야 한다 — 키워드 줄 · 제목 · 주석 · 그 밖의 칸 · 딸린 카드를 줄마다 견준다(다르면 `new_section` 에 그 줄).
- SECID 는 `new_section.secid` 와 같고 · 닫힘에 없고(`secid_collision`) · `deck.max.secid` 위이며 · 조각의 새 섹션을 먼저 매긴 뒤 모프 줄
  차례로 잇는다(`secid_order`). T1~T4 는 넷 다 `thickness` 다.
- 「닫힘에 없다」 · 「가장 큰 SECID 위」 는 공용 번호 커서와 **같은 셈**이다(§3.1(h) — 카드 묶음): SOLID · SHELL · TSHELL 은 쌓인 묶음의
  SECID 까지 정확히, 줄 수를 모르는 꼴은 행마다 첫 칸 숫자를 넉넉히. 제목 · 두께 · 각도의 숫자는 SECID 가 아니다 — 11-07 판은 모든 행을
  세어 정상 계획의 새 섹션을 `secid_order` 로 거절했다(StepForge 는 받는 덱 · 적대적 검토 11-08). 조각의 새 섹션(판 1 · 2)도 같은 셈으로
  겹침을 본다. 쌓인 묶음의 SECID 칸은 부호(`+9`) · 앞의 0(`0000000009`) · 10 자리 · 실수 꼴 정수(`9.0`)도 그 번호다 — 예전엔 그 9 를 못 보고
  조각의 새 섹션 9 를 옆에 썼다(rc 0 · 같은 SECID 둘 · 11-08 S8). 줄 수를 모르는 꼴의 `_TITLE` 블록도 첫 줄은 제목이다 — 예전엔
  `*SECTION_SEATBELT_TITLE` 의 제목 `2024` 를 가장 큰 SECID 로 세어 정상 계획을 `secid_order` 로 거절했다(11-08 S10).
- 넣으면 그 카드를 주 덱 첫 `*END` 앞에 두고 그 PID `*PART` 의 SECID 칸**만** 덱 폭(표준 · i10 10칸 · long 20칸)으로 고친다 — 같은 섹션을 쓰는
  다른 파트는 옛 섹션 그대로다. 보고의 그 줄에 `new_section {secid, thickness}`.
- 거절 — 못 지은 꼴(`secid` · `file` 이 null — 그 줄은 조각 `instead` 로 물러섰다 · 우리는 변위장만 쓴다 — `new_section` · `morph_instead`) ·
  요소마다 두께를 싣는 PID(`field.element_thickness` 이거나 덱의 `*ELEMENT_SHELL_THICKNESS` · `_BETA` · `_MCID` 에 0 이 아닌 THIC — 그 두께가
  섹션 두께를 덮는다 · `element_thickness`).

### 52.8 보고 JSON(`dynaforge-carryover-apply`)

`ok` · `plan{sha256 · version · report_key · deck_from}` · `deck{sha256_in · sha256_out · includes}` · `problems[{pid · kind · detail}]` ·
`warnings` · `shift` · `parts[처리마다 result · 옮긴 수 · 최대 변위 · 지운 수 · 넣은 구간 · 새 섹션(바꿔 넣기 {secid · elform} · 모프
{secid · thickness}) · 뒤집힘 앞뒤 · refused_transform]` · `added` · `touches_changed` · `policy`(쓴 정책 — §52.9) · `rebind[]` · `shared[]`(§52.9).
거절해도 · 내부 오류에도 쓴다 — `ok` · `output_written`(이번
실행이 output 자리에 덱을 바꿔 넣었나) · 걸린 것 전부. 보고의 글자는 늘 바른 UTF-8 이다 — 계획(JSON 리더는 글자를 검사하지 않는다) · 덱 줄 · 경로에서 온
깨진 바이트는 U+FFFD 로 바꿔 싣고(공용 함수 `util::validUtf8` — extract-parts 보고도 같다), 줄을 보일 때는 글자 경계에서 자른다(계획 글자를
이유로 거절하지 않는다 — 실을 때 고친다).
수는 다시 읽으면 같은 double 이 되는 가장 짧은 꼴(15 → 16 → 17 자리)로 쓴다 — `refused_transform` 은 계획 값과 비트까지 같다(예전 `%.15g` 는
`1.0000000000000002` 를 `1` 로 냈다 · 적대적 검토 11-07).

output · report 는 이 op 이 **읽는 파일**(설정 YAML · 주 덱 · 계획 · 인클루드 닫힘 · 계획의 동반 파일 — `files` 와 줄이 가리킨 변위장 ·
조각 · `section_<PID>.k`) 어느 것과도 같으면 안 되고 폴더여도 안 된다(공용 관문 `output_guard`). output 이 걸리면 보고에 `output_clobber` 로
적고 아무것도 쓰지 않으며, report 가 걸리면 보고 자리가 없어 콘솔로만 거절한다. **계획을 읽지 못하면**(열 수 없다 · 깨진 JSON · 앞의 BOM ·
객체가 아니다 · `files` 객체가 없다) 동반 파일을 모르므로 **계획 폴더의 파일을 다** 읽는 파일로 본다 — 앞 실행의 이월 보고(첫 칸이
`"format": "dynaforge-carryover-apply"` — 그 형식 표지로 알아본다)만 빼서 같은 report 로 다시 돌릴 수 있다(적대적 검토 11-08 — 예전엔 빈
목록이라 `report: field_2.bin` 이 rc 1 `plan_json` 으로 거절하며 field_2.bin 을 보고로 덮었다). 그 계획으로는 덱을 쓰지 않으므로 output 자리는
보지 않고 계획의 문제(`plan_read` · `plan_json` · `plan_schema`)만 보고에 적는다 — 보고 말고는 아무것도 쓰지 않는다(2026-11-08 · 적대적 검토
S7 — 예전엔 앞 실행이 계획 폴더에 남긴 산출이 그 목록에 걸려, 깨진 계획을 다시 돌리면 보고가 `output_clobber` 만 말했다).

쓰기는 **임시 파일 + 바꿔 넣기**다(사용자 결정 11-07 밤 — extract-parts 와 같은 규칙 · 같은 공용 도우미 `staged_write`). 덱과 보고를 같은
폴더의 짧은 임시 이름(`.kr_tmp_<호스트>_<pid>_<시작>_<n>_<이름 해시>` — 산출 이름 길이와 무관 · 죽은 실행의 임시 파일 치우기도 §48.1 과
같다 · 산출 자리 꼴 — 링크 · 권한 비트 · 장치 · 읽기 전용 폴더 — 과 바꿔 넣기 차례 · 잠금 · 지키지 않는 것 · 말에 임시 이름을 싣지 않는 것도 §48.1 과 같다)에 쓰고,
되읽기 대조 · 품질 관문까지
지나면 잠금을 쥐고 덱 · 보고 차례로 바꿔 넣는다(보고는 늘 마지막). 거절 · 실패면 이번 실행의 임시 파일만
지운다 — output 자리의 앞 파일 · 폴더 · 남의 파일은 그대로다(보고의 `output_written` false 가 그것이 이번 산출이 아니라고 말한다 ·
바꿔 넣을 때 제자리로 옮겨 쓰다 멈췄으면 그 파일은 잘렸다 — problems 의 `output_damaged` · §48.1).
예전엔 거절하면 앞 실행의 덱을 「옛 산출」로 지웠다(`stale_output_removed` — 플랫폼에서 앞 잡의 출력이 사라졌고, 설정 YAML 과 같은
output 이면 설정을, 빈 폴더면 폴더를 지웠다 · 11-07 밤 실측). 인클루드가 있는 덱(판 2)은 되읽기가 쓴 덱의 폴더에서 인클루드를 찾는다 —
읽기 전용 폴더라 시스템 임시 폴더에 써 둔 덱 · 다른 폴더의 파일을 가리키는 링크 산출은 닫힘이 달라 `verify` 로 거절한다(앞 파일 그대로 ·
배포 판은 판 2 를 받지 않았다).

### 52.9 옵트인 둘 — `rebind: geometric` · `shared_nodes: follow`(DF-RL2 · 2026-12-19)

포털 이월 계약 §6 · 사용자 결정(12-12 묻는 것 2 · 7 · 12-19 물음 1 · 2 · 5). 기본값은 11-07 그대로다 — 키를 주지 않거나 `refuse` 면 나눠 쓰는 절점 · 바꿔 넣거나
지우는 PID 를 절점 · 세그먼트 · 요소로 가리키는 칸을 거절하고 목록에 싣는다. 자동 개정 이월 사슬(허브)만 geometric 을 켠다. 값이 둘 밖이거나
빈 값(`rebind:` · null)이면 rc 1, `rebind_tol` 은 0 보다 큰 **배수**여야 하고 geometric 과 함께만 받는다(refuse 는 거리를 재지 않는다 — 말없이 버리지 않는다).

**`rebind: geometric`** — 바꿔 넣는(remesh) PID 를 가리키는 칸을 그 PID 의 **새 조각**에 자리로 잇는다(새 번호는 바닥 위로 옮긴 덱 번호 · §52.3).
허용 거리는 셈마다 따로 — 새 변 길이 p50(그 조각 요소의 서로 다른 코너 변 길이 가운데값) 기준이다. **`rebind_tol` 은 mm 가 아니라 배수다** — 두 기본
거리(절점 p50 × 1.0 · 겉면 · 요소 max(0.05 mm, p50 × 0.1))에 같이 곱해 두 거리의 비를 지킨다(12-19 물음 5 — `rebind_tol: 1.8` 이면 절점 1.8 p50 ·
겉면 max(0.05, 0.1 p50) × 1.8). 보고의 `policy.rebind_tol` 은 그 배수, `rebind[].tol_mm` 은 실제로 쓴 거리(mm)다.

| 칸 | 잇는 법 |
|---|---|
| 절점 하나를 가리키는 칸 — `*LOAD_NODE_POINT`(줄 수가 힘의 합이다) · `*CONSTRAINED_EXTRA_NODES_NODE` · `*ELEMENT_MASS` 의 절점 · `*DATABASE_HISTORY_NODE` · CNRB 의 PNODE | 새 변 p50 × 1.0 안의 가장 가까운 새 조각 절점(같으면 작은 번호) — 그 칸만 제자리에서 고친다 |
| 절점마다 값을 주는 줄 — `*BOUNDARY_SPC_NODE` · `*INITIAL_VELOCITY_NODE` · `*BOUNDARY_PRESCRIBED_MOTION_NODE`(검토 Q3 — 물음 1 a 와 한 규칙) | 한 블록에서 그 PID 를 가리킨 줄 묶음의 절점을 아래 절점 세트처럼 덮고, 고른 새 절점마다 가장 가까운 옛 절점의 줄(그 절점의 줄이 여럿이면 다)을 NID 만 바꿔 준다 — 옛 줄은 지우고 새 줄을 묶음의 첫 줄 자리에 새 번호 차례로 둔다(보고 kind `node_lines` · 이름은 임시). 예전엔 줄마다 가장 가까운 새 절점 하나라 면을 막은 SPC 가 면 일부(예제 64 중 11)를 풀었고 파트에 준 초기 속도가 새 절점 일부에만 갔다. Card 3 이 따르는 규정 운동 항목(\|DOF\| 9 ~ 11 · VAD 4)이 든 블록은 거절 |
| 세그먼트 세트(`*SET_SEGMENT` 평범한 목록) | 영역 덮기 — 새 조각 겉면 면(솔리드는 한 번 쓰인 면 · 셸은 요소 면) 가운데 중심이 그 PID 의 옛 세그먼트에 투영 거리 ≤ max(0.05 mm, 새 변 p50 × 0.1)이고 법선이 45° 안인 면을 모두 넣는다(개수가 바뀐다). 감김은 가장 가까운 옛 세그먼트의 법선 쪽이고 A1 ~ A4 는 그 줄의 글자 그대로다. 옛 줄은 빼고 새 줄을 그 자리에 둔다 |
| 요소 세트(`*SET_SOLID` · `*SET_SHELL` 평범한 목록) | 영역 덮기 — 같은 족의 새 요소 가운데 중심이 옛 멤버 요소 안(솔리드 · 거리 ≤ max(0.05 mm, 새 변 p50 × 0.1))이거나 옛 멤버 셸 면에 그 거리 안 · 법선 45° 안인 것을 모두 넣는다. 옛 멤버는 그 줄에서 빼고 새 멤버는 블록 끝에 줄마다 여덟(그 블록의 칸 폭) |
| 절점 세트(`*SET_NODE` · `_LIST` 평범한 목록 · `_COLLECT` — `*BOUNDARY_SPC_SET` · CNRB 의 NSID · 접촉 STYP 4 · `*INITIAL_VELOCITY` 의 NSID 가 쓴다 · 12-19 물음 1 a) | `_COLLECT` 는 SID 가 같은 블록을 한 세트로 묶어 합친 멤버로 덮고 새 멤버를 블록마다 나눠 쓴다(가장 가까운 옛 멤버가 든 블록 · 검토 Q4 — 블록마다 따로 덮으면 이음매 절점을 잃었다). 영역 덮기 — 옛 멤버가 모두 든 옛 요소(솔리드는 부피 · 셸은 면) · 솔리드 겉면 면 · 두 끝이 멤버인 요소 모서리가 덮던 자리 안(거리 ≤ max(0.05 mm, p50 × 0.1))에 드는 새 조각 절점을 모두 넣고(개수가 바뀐다 · 예제 PID 6 바닥 면 55 → 64), 그 어느 것도 이루지 못하는 외딴 옛 멤버는 가장 가까운 새 절점 하나(p50 × 1.0 안)로 잇는다. 옛 멤버 자리(부피 · 겉면이 아닌 면 · 모서리 멤버는 새 요소에서 · 옛 겉면 자리의 멤버와 셸 파트는 새 겉면에서 · 외딴 멤버는 가장 가까운 새 절점)가 허용 거리 밖이면 그 세트를 거절하고 목록에 싣는다 |
| 이력 요소(`*DATABASE_HISTORY_SOLID` · `_SHELL` 맨 키워드의 요소 · 12-19 물음 1 b) | 옛 요소 중심이 든(없으면 중심에서 max(0.05 mm, p50 × 0.1) 안의 가장 가까운) 같은 족 새 요소 하나 — 넘으면 그 줄을 거절한다 |

- **넘은 줄만 거절한다** — 절점 하나는 가장 가까운 새 절점이 허용 거리 밖이면, 세트는 옛 멤버의 중심(세그먼트 · 셸은 법선 45° 안)이 새 조각에서
  허용 거리 밖이거나 옛 자리 안에 중심이 드는 새 멤버가 하나도 없으면 그 블록이 `rebind_far`(못 이은 옛 번호 목록)다. 사전 검사 규칙대로 그
  계획은 쓰지 않는다 — 보고가 어느 줄인지 말한다(예제 PID 4 의 형상이 바뀐 자리 절점은 가장 가까운 새 절점이 1.199 mm · 새 변 p50 0.711 mm).
- **그대로 거절하는 것** — 지우는(delete) PID 를 가리키는 칸(이을 새 자리가 없다) · 다시 지은 요소의 `*INITIAL_STRESS_*`(자리로 옮길 뜻이 없다 ·
  `elem_ref`) · 다시 지은 요소의 `*DEFINE_ELEMENT_DEATH_*`(크기가 달라 하나를 죽이든 여럿을 죽이든 물리가 바뀐다 — 초기 응력처럼 `elem_ref` · 12-19 물음 1 b) · `_COLUMN` 세트(멤버마다 칸 값) · `_GENERAL` 세트 · `_ADD` 밖의 방언 세트(`_ADD` 는 멤버 세트가 모두 평범한 목록인 세그먼트 · 요소 세트일 때만 —
  멤버 세트를 다시 쓰면 합이 따라온다 · 절점 세트의 `_ADD` 는 멤버 세트마다 덮으면 합의 이음매 절점을 잃어 `rebind_unsupported` · 검토 Q4) · 인클루드 안의 카드 · 족이 다른 칸 · 새 조각에 그 족의 요소가 없는 세트(`*SET_TSHELL` · `*SET_BEAM`) · 세그먼트가 다른
  PID 의 절점과 함께 잇는 줄 · `*DEFINE_COORDINATE_NODES`(세 절점이 한 좌표계다 — 따로 옮기면 축이 무너지거나 돈다 · 검토 Q3) · 온도 · 열 하중 · 이력 `_ID` · `_LOCAL` · 선형 구속 · 점용접 · 보간 구속의 절점 줄(12-21 결정) · 보간 구속이 독립 절점으로 쓰는 절점 세트(ITYP 1 · 12-22) · 끝내 모르는 꼴의
  옛 요소가 덮는 절점 세트 · 값 줄 묶음(검토 D2 — 외딴 멤버로 떨어뜨리지 않는다)(`rebind_unsupported`). 정본이 칸 뜻을 단정하지 못한 자리(`not_checked`) · 정본 밖 키워드(`ref_unscanned`) · 풀 수 없는
  세트(`set_unresolved` · `contact_side`)도 그대로다 — 옵트인이 거절 범위를 넓히지 않는다.
- 접촉의 세그먼트 · 셸 · 절점 세트 면(STYP 0 · 1 · 4)은 그 세트를 다시 쓰면 따라온다 — Card 1 은 그대로다.
- 되읽기가 더 본다 — 쓴 주 덱의 참조 칸(정본 NodeRefs · IdRefs)이 지운 절점 · 요소를 하나도 가리키지 않고, 다시 쓴 세트의 멤버(정본 해석기)가 기대와
  같아야 바꿔 넣는다(`verify`).

**`shared_nodes: follow`** — transform · morph 줄의 나눠 쓴 절점(다른 PID 의 격자 요소 · 보 · 이산 · 질량 · 안전띠 · 플롯 요소가 함께 쓰는 절점)을 그
줄과 함께 옮긴다(절점 전부를 옮기는 지금 셈 그대로 — 거절만 걷는다). remesh · delete 줄은 follow 여도 `shared_nodes` 다. 두 줄(움직이는 줄끼리)이
한 나눔 절점을 서로 다른 자리로 옮기면(대각선의 1e-6 넘게) `follow_conflict`. 판 2 의 계획 칸 `shared_nodes` 와 변위장 꼴 바이트의 나눔 비트
(`kind.shared_bit` — 8)는 꼴을 바꾸지 않고 그대로 받는다 — follow 면 거절 까닭이 아니고(옮길 나눔은 우리 덱 리더로 센다 · 계획 목록이 다르면 경고
`shared_nodes_plan`), refuse 면 예전처럼 `shared_nodes_plan` · `shared_bit` 로 거절한다.

이웃 관문(되읽기) — 옮긴 나눔 절점을 쓰는, 움직이지 않는 PID 의 격자 요소마다 모서리 사면체 부피의 뒤 ÷ 앞 가장 작은 몫을 잰다 — 계약 §2 의
`min_ratio` 다(정본 `rebind::elementMinRatio` · `include/assembly/CarryoverRebind.h` — deck_variants 후보 관문도 같은 셈 · 같은 문턱). 몫 ≤ 0(뒤집힘)이거나
**0.2 아래**(`rebind::kMinRatioFloor` — 모서리 사면체 부피가 옮기기 전의 1/5 아래로 줄었다)인 이웃이 하나라도 있으면 `quality_neighbour` 로 바꿔 넣지
않고 min_ratio 를 보고에 싣는다(12-19 물음 2 · StepForge 기저 잡은 뒤집힘만 거절해 그쪽이 통과시킨 기저를 우리가 거절할 수 있다).
- 솔리드 꼴 — 육면체 · 사면체(n4 = … = n8) · 피라미드(n5 = … = n8) · 쐐기는 리더가 PENTA6 로 아는 열두 꼴(한 면의 맞선 두 모서리가 접힌 꼴 —
  정규 꼴 n3 = n4 · n7 = n8 과 Vol_I 표준 `N1 N2 N3 N4 N5 N5 N6 N6` 포함 · 말뭉치 쐐기의 95 % 가 표준 꼴)을 다 정규 꼴로 다시 놓아 잰다(검토 Q1).
- 셸 — 꼭짓점마다 이웃 두 변의 외적을 뒤 · 앞으로 재어 (뒤 · 앞) ÷ (앞 · 앞) 의 가장 작은 값(검토 Q2 — 면 안에서 꼭짓점 하나를 끌어 생긴 나비넥타이는
  두 꼭짓점이 음수다 · 앞 셋 꼭짓점의 법선 하나만 보면 몫 1 로 지나갔다). 강체로 옮긴 셸(꼭짓점 사이 거리 차가 모두 아래 덱 반올림 잣대 tol 안 —
  앞 · 뒤 좌표로 잰다 — 이고 넓이 법선 크기 차가 L × tol 안 — 사용자 결정 12-20 RB-F1 「넓이도 같아야 강체」 · 거리만 보면 가는 셸이 납작해져도 몫 1 이었다)은
  앞뒤 넓이 법선(사각은 두 대각선 외적 · 삼각은 두 변 외적)이 같은 쪽이면 몫 1 이다(VA 검토 결정 Q-b — 꼭짓점 외적 셈은 강체로
  돌린 셸에도 cos θ 를 냈다 · 법선이 뒤집힌 강체는 꼭짓점 셈 그대로 — 120° 면 −0.5). follow 는 **되읽은 덱**의 자리로 재므로 잣대에 덱 반올림을 넣었다
  (12-20 RB-2 — 1e-9 × L 은 자리 300 에서 79° 넘게 돈 셸을 cos θ 로 떨어뜨려 거절했다).
- 잡음 모서리는 몫 셈에서 건넌다 — 앞 부피(셸은 앞 외적)가 그 요소의 가장 큰 값의 1e-9 배 안인 모서리(`rebind::kCornerNoise` · 사용자 결정 12-19 —
  겹친 두 꼭짓점의 −2.78e-17 같은 부피는 평행 이동만으로 부호가 바뀌어 뒤집힘으로 읽혔다). 진짜 뒤집힘은 다른 모서리가 잡는다 — 이 관문에 야코비안
  검사는 따로 없다.
- **덱 반올림 잣대**(사용자 결정 12-20 RB-Q1 「덱 반올림을 넣음」) — tol = max(1e-9 L, 1e-7 (|X|max + L))(`rebind::deckTolerance` · L 은 그 요소 꼭짓점
  사이 가장 긴 앞 거리 · |X|max 는 그 요소 좌표 절댓값의 최댓값). 16 칸 덱의 유효 숫자 열(자리 300 의 반올림 1.5e-7)과 유효 숫자 여덟 덱까지 덮는다 —
  원점에서 멀수록 잣대도 커진다. 6 자리 고정 소수 덱(`%16.6f` — 원점 근처는 유효 숫자 예닐곱)은 다 덮지 못한다.
- **처음부터 납작한 요소는 셈에서 빼고 수만 센다**(사용자 결정 12-19 VA 물음 6) — 솔리드는 가장 큰 |앞 모서리 부피| 가 L² × tol 안, 셸은 가장 큰
  |앞 외적| 이 L × tol 안(두께 0 CZM · 기운 평면에 누운 납작 육면체(부피는 반올림 잡음) · 세 점 한 줄 셸)이면 `flat` 으로 세고 거절하지 않는다(경고 줄 없음).
  그 솔리드가 뒤에 크게 뒤집혔으면(어느 뒤 모서리 부피가 음수이고 그 크기가 L² × tol 을 넘는다 — CZM 을 뚫고 지나간 옮김) 뒤집힌 것으로 세어 거절한다
  (12-20 RB-Q2 · `rebind::Ratio::FlatInverted` · min_ratio 에는 넣지 않는다). 평면 밖으로 끌린 납작 층은 모서리마다 부호가 갈려 어느 차례로 적어도 뒤집힘이다.
- **2차 이웃의 중간절점**(사용자 결정 12-20 RB-Q3 — deck_variants D10 문장 그대로) — 10 절점 사면체 · 20 절점 육면체 · 8 절점 사각 셸 이웃의 코너가
  움직였는데 중간절점이 모서리의 1/4 ~ 3/4 밖에 남으면 그 줄을 거절하고 까닭(첫 요소 · 모서리 위 자리)을 말한다(`rebind::midNodeOutside` — deck_variants 와
  같은 함수). 10 절점 사면체 이웃의 중간절점이 매뉴얼 차례(§16)가 아니면 이 셈이 엉뚱한 모서리를 보므로 그 까닭으로 거절한다(12-22 —
  옛 덱에 convert tet10 을 먼저 돌린다 · `rebind::midOrderWrong`).
- **셈 밖은 거절한다**(검토 Q1 — 셈 밖은 못 본 것이다) — 꼴을 모르는 요소(맞선 모서리가 아닌 두 모서리가 접힌 육면체 …) · 절점이 없거나 앞뒤 꼴이
  다른 요소는 `unchecked` 로 세고 `quality_neighbour` 로 거절한다.
- StepForge `core/carryover_build.py` check_elements 와 다른 점 — 쐐기 열두 꼴 · 셸 꼭짓점 넷 · 강체 셸 몫 1 · 잡음 모서리 · 처음부터 납작 · 덱 반올림 잣대 ·
  납작한 요소의 큰 뒤집힘 · 셈 밖 거절 · 2차 중간절점(그쪽은 앞 부피가 정확히 0 인 모서리만 건너고, 셸은 앞 셋 법선이고, 꼴을 모르는 요소는 센다).
- 자리 수준 입구 — `rebind::elementMinRatio(Element, posBefore, posAfter, ratio)`(절점 번호 → 앞 · 뒤 자리 조회 — 뒤 메시 없이 재는 deck_variants 후보
  관문이 부른다)와 그것을 감싼 메시 판 · 돌림은 `rebind::Ratio`(Measured · Flat · FlatInverted · Unchecked).

격자 밖 요소(보고의 `with` 에 적는다) — 보 · 이산 · 안전띠는 두 끝(N1 · N2) 거리가 바뀌면(대각선의 1e-6 넘게) `quality_neighbour` 로 거절한다
(검토 Q5 — PID 와 멈춘 셸을 잇는 길이 0 점용접 보가 2 mm 틈을 건너는 덱을 rc 0 으로 내지 않는다 · 두 끝이 함께 움직이면 통과 · 두 끝을 칸으로 읽지
못하면 잴 수 없어 거절). 질량 · 관성 · 플롯 요소는 옮긴 절점을 그대로 따른다.

이웃 파트의 계획 줄(검토 Q6) — 나눠 쓴 절점이 **review** 줄 파트(StepForge 가 사람이 정할 것으로 내린 파트 · SF-RL6)의 요소에 들면 follow 도 그 절점을
옮기지 않고 `shared_nodes` 로 거절한다. **keep** 줄 파트는 옮기되 보고 `parts[]` 의 그 줄에 `nodes_moved` · `max_disp`(follow 가 옮긴 그 파트 절점 수 ·
최대 변위)를 싣는다 — 예전엔 옮겨졌는데 칸이 없었다. 계획에 줄이 없는 파트는 keep 처럼 따른다(경고 `unplanned_parts`).

보고 — `policy{rebind · shared_nodes · rebind_tol · new_part_contacts(§52.11) · new_part_velocity(§52.12)}` · `rebind[{keyword · line(1-기반 키워드 줄) · file(인클루드면 상대 경로 · 주 덱이면 null) · pid ·
kind(node · node_lines · node_set · segment_set · element_set · element) · id(세트 번호) · before · after · max_mm · tol_mm(절점 세트 · 값 줄 묶음은 덮개 거리) · isolated_max_mm ·
isolated_tol_mm(절점 세트 · 값 줄 묶음의 외딴 멤버가 가장 가까운 새 절점으로 옮긴 거리의 최대와 그 허용 거리 p50 × 배수 — 다른 꼴 · 외딴 멤버가 없으면 null · 검토 Q8 · 이름은 임시) ·
refused(못 이은 옛 번호 앞 20)}]` ·
`shared[{pid · nodes · with · neighbours · inverted · unchecked · flat(처음부터 납작해 뺀 수 · 가칭) · min_ratio}]` · 새 거절 낱말 `rebind_far` · `rebind_unsupported` · `follow_conflict` ·
`quality_neighbour`(이름 — 12-19 사용자 확인).

### 52.10 시험 · 아직 하지 않는 것

- 회귀 `tools/regress/test_apply_carryover_plan.py`(판 1 · 119항 — K 출력 규칙 · L StepForge 권고 · 보 ELBOW · WARPAGE · H-2f ~ k `_DOF` 스칼라 절점) · `tools/regress/test_apply_carryover_plan_v2.py`(판 2 · 88항 — 실물 둘 ·
  진리값 판을 판 2 로 · 칸 표 · 덱 자리 · §10.5 새 셸 섹션 · 인클루드 · refused_transform · 적대적 검토 고침 R-1~R-8 · S StepForge 권고 — R-8 은 gdb 로
  적용 직전에 멈춰 파일을 바꾼다 · gdb 로 멈추지 못하면 SKIP) · 단위 `tests/test_CarryoverPlan.cpp`.
- 옵트인 둘(§52.9) — 회귀 `tools/regress/test_carryover_rebind.py`(K2 — 예제에 remesh PID 4 · 5 · 6 을 가리키는 세그먼트 · 셸 · 솔리드 · 절점 세트 ·
  CNRB · SPC · 이력 절점 · 이력 요소 · 접촉을 덧붙인 덱 — refuse 는 거절 · geometric 은 이 시험이 따로 잰 신탁과 같다 · 허용 거리를 일부러 넘긴 줄만
  거절 · 배수 · 설정 · follow 꼴 · 문턱 0.2 · 나눔 비트 · 검토 결정 12-19 — 잡음 모서리 · 처음부터 납작 · 강체 셸 · 쐐기 표준 꼴 · 셸 나비넥타이 · 셈 밖 거절 · 값 줄 묶음 · 좌표계 ·
  `_COLLECT` · `_ADD` · 방언 세트 · 보 길이 · review · keep · 외딴 멤버 칸 · 인클루드 안 카드 · 12-20 덱 반올림 잣대(자리 300 · 3000) · 납작한 요소의 큰 뒤집힘 ·
  2차 이웃 중간절점 · 얇은 이웃 — 113항) · 단위 `tests/test_CarryoverRebind.cpp`(면 거리 · 꼴 가르기 ·
  쐐기 열두 꼴 · 요소 안 거리 · 모서리 몫 · 셸 꼭짓점 넷 · 잡음 · 격자 색인).
- 나눠 쓴 절점을 접촉으로 묶기(`tie`)는 하지 않는다(사용자 결정 12-12 묻는 것 7 — P3 이후).
- 쓰기 규칙(extract-parts 와 공용 도우미 `staged_write`) — 회귀 `tools/regress/test_staged_write.py`(E 긴 이름 · K 죽은 실행 · O 산출 자리 꼴 · C 바꿔 넣기 차례 · 잠금 · M 말 · U extract-parts 보고 글자 · W 쓰기 오류 · D 매달린 링크 · F 제자리 쓰기 뒤의 임시 파일 · P 제자리로 옮겨 쓰다 멈춘 산출 · T 임시 파일 이름 표지) · 단위 `tests/test_StagedWrite.cpp` · `tests/test_Utf8.cpp`.
- 인클루드 파일 안의 고칠 자리는 고치지 않는다(거절 — 사용자 결정 11-07). 그 파트를 고치려면 닫힘을 펼친 한 덱으로 계획을 다시 받아야 한다.
- 절점 두께 카드로 두께를 옮기는 일 · 요소마다 두께를 싣는 PID 의 새 섹션은 받지 않는다(그쪽도 조각으로 물러선다 · §10.7).
- 새 파트의 접촉(§52.11) — 회귀 `tools/regress/test_new_part_contacts.py`(합성 덱 — 꼴 여섯 × ID · MPP · 쉼표 · i10 · 전체 접촉 · 파트 세트 · 묶음의 닿음 · 셸 두께 ·
  층 두께 · 접힌 육면체 · 빈 제목 세트 · 인클루드 · 새 파트 둘 · 거절 · 닿은 이웃 · 접촉 밖의 카드 표 · 되읽기) · 단위 `tests/test_CarryoverRebind.cpp`(면 사이 거리 · 카드의 파트 칸). 솔버로는 확인하지 못했다(라이선스 만료).
- 새 파트의 초기 속도(§52.12) — 회귀 `tools/regress/test_new_part_velocity.py`(표준 갈래 · `_GENERATION` 갈래 · 강체 · 이웃이 다를 때 · 이미 걸렸을 때 · 인클루드 · 다시 적용).
  솔버로는 확인하지 못했다(라이선스 만료).

### 52.11 새 파트의 접촉 — `new_part_contacts: report | inherit`(DF-RL3 (e) · 2026-12-22)

CAD 개정에 새로 생긴 파트는 덱의 어느 접촉에도 들지 않은 채 들어간다. 접촉 없는 파트는 다른 파트를 뚫고 지나가는데 솔버는 정상 종료하므로 결과를 봐야 안다.
재질 · 섹션 · 메시 규칙은 StepForge 가 닮은 옛 파트(계획 `added[].suggestion.deck_pid`)에서 물려주고, 접촉은 이 옵션이 다룬다. 설계와 규칙은
`docs/02-design/features/new-part-contacts-1221.design.md` 다.

- **`report`(기본 · 사용자 결정 12-22 「말만 한다」)** — 덱 바이트는 이 옵션이 없던 때와 같다. 물려받을 수 있는 접촉(`inheritable`)과 옮길 수 없는 것(`review`)을
  보고에 싣는다. 닮은 옛 파트는 판정이 아니라 후보라서 기본값이 말만 한다.
- **`inherit`** — 아래 규칙으로 물려준다. B 는 닮은 옛 파트, N 은 새 파트다. 값이 둘 밖이거나 빈 값이면 rc 1 이다.

| B 가 걸린 꼴 | 하는 일(`how`) |
|---|---|
| 전체 단일면(`*_SINGLE_SURFACE` · `*_AUTOMATIC_GENERAL` 의 SURFA 0 · SURFATYP 5 · 6)이나 양쪽 다 전체인 접촉이 N 을 품는다 | `covered_by_all: true`. B 의 일반 접촉은 물려주지 않고 `review`(`covered_by_all`)에 적는다. 묶음 접촉은 전체 접촉이 대신하지 않으므로 아래 묶음 줄대로 물려준다(사용자 결정 12-22). `TIED` 전체 접촉 · 상자가 붙은 전체 접촉 · 점용접 재질 파트(Vol_I `*CONTACT` 주석 2)는 품는다고 보지 않는다 |
| 파트(SURFATYP · SURFBTYP 3) | 카드 묶음을 통째로 베껴 B 자리에 N 을 넣는다(`copy`) — 마찰 · 두께 · 선택 카드 · MPP 줄 · 제목이 그대로 간다. ID 카드가 있으면 새 CID(닫힘 전체의 최대 위). 상대가 멀어도 베낀다(낙하 중에 부딪칠 수 있다 · 사용자 결정 12-22) |
| 파트 세트(2) | 그 세트를 쓰는 것이 모두 N 을 받는 접촉이면 세트에 N 을 더한다(`set_add` — 목록은 새 줄, `_GENERATE` 는 `N N` 짝). 하중 · 감쇠 따위도 쓰면 세트를 새 SID 로 베껴 접촉이 가리키게 한다(`set_copy`). `_ADD` · `_COLUMN` · `_GENERAL` 따위는 `review` |
| 묶음(`TIED` · `SPOTWELD` · 파손 전까지 붙는 `TIEBREAK`) | N 의 겉면이 상대 겉면에 닿을 때만 위와 같이 한다(닿음의 뜻은 아래). 상대가 전체나 파트 세트면 B 도 상대에 든다(그 접촉이 N 과 B 를 함께 묶는다). 떨어지면 `review`(`tied_apart`) |
| 한쪽은 파트 B, 다른 쪽은 B 도 든 파트 세트 | 베낀다(`copy`). 묶음이 아니면 베낀 접촉만 그 세트에 N 을 더한 사본(`set` → `new_set`)을 가리킨다 — 원래 세트에 더하면 같은 짝이 두 접촉에 들어 힘이 두 번 든다 |
| 세그먼트 · 절점 · 셸 세트, 점용접 · CNRB · 볼트 보 · 강체 묶음 · 접착층, 힘을 재는 `*CONTACT_FORCE_TRANSDUCER_*` | 짓지 않고 `review` 로 목록을 낸다(연결 낱말은 `modeling_recipe` 와 같다) |

- **닿음의 뜻(사용자 결정 12-22)** — 두 겉면 사이의 최단 거리가 B 와 상대의 거리(고치기 전 덱) 이하이거나 N 의 평균 모서리 길이의 5 % 이하면 닿았다고 본다. 셸은 두께의
  절반을 뺀다. 두께는 요소가 실은 층의 합(`*ELEMENT_SHELL_COMPOSITE`) → 요소에 실은 두께(`*ELEMENT_SHELL_THICKNESS` — 코너 평균 · 삼각 셸은 세 칸 · 0 인 모서리는 파트의 두께) →
  파트의 두께(이 계획이 바꾸면 바뀐 것 · `*PART_COMPOSITE` 의 층 합 · `*SECTION_SHELL` T1) 차례로 읽고, 모르면 0 으로 재고 `why` 에 적는다. 이름 없는 꼴로 접힌 육면체(겹친 절점)는 겹친 절점을
  하나로 본 면으로 잰다. 상대의 자리는 이 계획이 옮기고 바꿔 넣은 뒤로
  재고, 이 계획이 지우는 파트는 처음부터 없는 것으로 친다. 5 % 밖인데 B 의 거리 덕에 물려받은 묶음은 그 거리를 `gap_mm` 에 적는다 — 옛 파트가 멀리 떨어져 있었으면 새 파트도
  그만큼 떨어진 채 묶이므로 확인하라.
- **닿은 이웃(사용자 결정 12-22)** — 새 파트가 닿은 옛 파트마다, 쓰인 덱에 둘을 함께 받는 접촉이 없으면 `review`(`old_part_touch` · `other` 에 그 PID) 한 줄과 경고
  `new_part_touch_no_contact` 를 낸다. 옵션이 어느 쪽이든 같고 닮은 옛 파트를 몰라도 낸다. 어떤 접촉을 걸지는 사람이 정한다. 전체 접촉이 둘을 함께 담으면 접촉이 있는 것이다.
  `report` 에서 `inherit` 이면 풀리는 짝은 `why` 에 그렇다고 적는다. 두께를 모르는 셸은 0 으로 쟀으므로 「안 닿는다」 를 믿을 수 없다 — 함께 받는 접촉이 없는 그런 옛 파트들을 새 파트마다
  `review` 한 줄(`touch_unmeasured` · PID 여덟 개까지와 모두 몇 개인지 · 가장 가까운 PID 는 `other`)로 말한다. 새 파트의 두께를 모르거나 겉면을 재지 못한 때도 같은 낱말이다. 솔리드 · 셸의 겉면만
  재므로 보 · 이산 요소 파트에 닿는 것은 말하지 않는다.
- **접촉이 하나도 없는 새 파트** — 경고 `new_part_no_contact`. 읽지 못한 접촉이나 상자가 붙은 접촉이 있으면 없다고 단정하지 않고 그 수를 적는다. 힘을 재는 카드와 다른 접촉을
  고치는 카드(`*CONTACT_ADD_WEAR` · `_AUTO_MOVE` · `_EXCLUDE_INTERACTION`)는 접촉으로 세지 않는다.
- **접촉 밖의 카드(사용자 결정 12-22)** — B 를 담은 카드 가운데 N 이 빠진 것을 카드마다 `review`(`missing_in_card` · `keyword`)에 적는다. 덱은 바꾸지 않는다(초기 속도를 거는 옵션은 §52.12). 보는 카드는 초기 속도 ·
  초기 온도 · 강체 벽 · 중력과 몸 하중 · 감쇠 · 절점 세트의 구속 · 규정 운동 · 하중 · 강체 하중 · 강체 전환 · 파트 질량 · 제어 카드의 파트 세트 칸이고, 파트 · 파트 세트 · 절점 세트로
  담은 것을 본다. B 를 담는 초기 속도 카드가 있는데 N 을 담는 것이 하나도 없으면 경고 `new_part_no_initial_velocity` 를 따로 낸다 — 낙하 덱이면 새 파트만 멈춰 있다. 번호가 매개변수이거나
  상자가 붙었거나 칸 뜻을 모르는 카드에 B 의 파트 세트 번호가 있으면 `card_unread` 로 말한다. 절점 하나 · 세그먼트 세트로 건 하중, `*PART_MOVE`, 출력(`*DATABASE_*`),
  `*DEFORMABLE_TO_RIGID_AUTOMATIC` 의 파트 줄(해석 중에 강체로 바꿀 PID 목록)은 보지 않는다 — 옛 파트가 거기 있으면 새 파트를 더할지 손으로 본다.
- **마찰** — 접촉이 파트마다 준 마찰을 쓰는데(FS −2 의 `*DEFINE_FRICTION` · FS −1 의 `*PART_CONTACT`) N 의 것이 없으면 `part_friction` 으로 말한다. 표는 고치지 않는다.
- **상자** — B 가 든 쪽에 상자(SABOXID · SBBOXID)가 붙어 있으면 물려주되 `contact_box` 로 말하고, 그 접촉은 N 이 드는 접촉으로 세지 않는다(상자 안에 있는지는 재지 않는다).
- 그 세트를 다른 카드가 쓰나 — 매뉴얼에서 파트 세트 칸이 없는 카드는 건너고, 칸 자리를 아는 카드(`*CONTROL_SHELL` PSNFAIL · `*CONTROL_TIMESTEP` 의 음수 IMSCL …)는 그
  칸만 보고, 나머지는 어느 칸이든 그 번호나 매개변수(`&`)가 있으면 쓴다고 본다. 읽지 못한 접촉의 Card 1 에 그 번호나 매개변수가 있어도 같다. 넘쳐도 세트를 베낄 뿐 접촉의 뜻은 같다.
- 새 CID 는 덱의 CID(매개변수로 준 것은 그 값)와 ID 카드가 없는 접촉의 차례 번호(Vol_I) 위로 매긴다. 매개변수 값을 못 찾았거나, 베낀 접촉에도 ID 카드가 없어 차례 번호가 덱의
  CID 와 겹칠 수 있으면 `contact_id` 로 말한다.
- 주 덱만 고친다(§52.5) — 인클루드 안의 접촉은 베낀 것을 주 덱에 넣는다. 접촉이 주 덱에 있고 파트 세트가 인클루드에 있으면 세트를 주 덱에
  새 SID 로 베껴 접촉이 가리키게 한다(`set_copy` · 사용자 결정 12-22). 새 세트를 가리켜야 할 접촉이 인클루드에 있으면 `include_contact` 로 `review` 에 적는다. 인클루드의
  접촉이 그 파일의 `*PARAMETER_LOCAL` 이름을 쓰면 베끼지 않고 같은 낱말로 말한다(그 파일을 다 읽으면 값이 사라진다).
- 새 파트 둘이 서로 닿는데 둘을 함께 받는 접촉이 없으면 `new_parts_touch` 다. 전체 접촉이 둘을 막더라도 닮은 옛 파트 둘을 붙이던 묶음이 새 파트 둘은 붙이지 않으면 역시 말한다. 상대가 이 계획에서 지워지면 `other_deleted`, 닮은 옛 파트가 없거나 덱에서 지워졌으면
  `no_basis` 다. 옛 파트가 「뺀 파트 세트」(SURFATYP 6)에 있어 전체 접촉에서 빠져 있으면 `part_set_exempt` 로 말한다(새 파트는 든다). 읽지 못한 접촉(매개변수 `&` · 20 칸 꼴 · `*CONTACT_INTERIOR` 처럼 카드가 다른 꼴)은 `contact_unread` 로 말한다.
- 쓴 덱을 되읽어 주 덱의 접촉과 파트 세트가 원본에서 PID · CID · SID 만 다른지 카드마다 견주고, 파트 세트는 덱을 읽는 해석기로 다시 읽어 SID 와 멤버도 견준다. 다르면 덱을 쓰지 않는다(`verify`).
- 보고 — `added[].contacts{like_pid · distance(닮음 거리 — 싣기만 한다) · covered_by_all · inherited[] · inheritable[] · review[{what · id · line · file · other · keyword · why}]}`. `inherited` · `inheritable`
  줄은 `from`(원본 CID · ID 카드가 없으면 null) · `to`(새 CID) · `type` · `other` · `other_type` · `how` · `set` · `new_set` · `gap_mm` · `line` · `file` 이다. 거절된 계획은 `inherited` 가 비고 목록이
  `inheritable` 에 있다. 파생 요약(`session_lineage`)에는 `contacts{inherited, review}` 수만 싣는다. 조각이 없는 새 파트 줄에는 칸이 없다.
- 조각이 없는 새 파트(`fragment: null`)는 덱에 넣지 않고 `result: skipped` 로 적는다. 플랫폼은 그 수를 파생 요약의 `left_out` 에 싣고 파생을 초안(`draft`)으로 둔다 — 사람이 보기 전에는
  자동 파이프라인이 해석하지 않는다. 닮은 옛 파트를 앞 덱이 일부러 지운 줄(`suggestion.removed_in_deck: true`)과 사람이 넣지 않는다고 정한 줄(`suggestion.decided: {action: leave_out, by: human, reason}`)만
  빠져도 확정(`final`)이다. `by` 가 `llm` · `rule` 이면 사람이 볼 때까지 초안이다(사용자 결정 2026-12-23).

### 52.12 새 파트의 초기 속도 — `new_part_velocity: report | inherit`(사용자 결정 2026-12-23)

CAD 개정에 새로 생긴 파트는 덱의 초기 속도 카드에 들지 않는다. 낙하 해석이면 그 파트만 멈춘 채 풀린다. `new_part_contacts` 와 따로 고르는 칸이다.

- **`report`(기본)** — 덱은 이 칸이 없던 때와 같고, 닮은 옛 파트에는 초기 속도가 있는데 새 파트에는 없으면 경고 `new_part_no_initial_velocity` 를 낸다.
- **`inherit`** — 새 파트가 맞닿은 옛 파트의 초기 속도를 새 파트에도 건다. 닿음은 §52.11 과 같은 셈이다(겉면 사이 거리가 새 파트 평균 모서리의 5 % 이하 · 둘을 함께 받는 접촉이
  있는지는 보지 않는다). 닮은 옛 파트가 아니라 맞닿은 이웃을 본다. 값이 둘 밖이거나 빈 값이면 rc 1 이다.
- **더하는 카드** — 원래 속도 카드와 묶음은 건드리지 않고 주 덱의 `*END` 앞에 새 카드를 더한다. 새 파트의 절점 전부를 담은 새 `*SET_NODE_LIST` 와 `*INITIAL_VELOCITY` 한 장이다.
  덱이 `*INITIAL_VELOCITY_GENERATION` 을 쓰면 새 PID 를 적은(STYP 2) 같은 카드를 더한다 — 매뉴얼은 두 갈래를 한 덱에 섞지 못한다고 한다. 회전축 · 각속도 · 좌표계 번호는 그대로 옮기고
  PHASE 0 과 1 이 둘 다 걸린 이웃이면 두 장을 더한다. 매개변수(`&이름`)로 준 값은 이름 그대로 옮긴다.
- **이웃의 속도를 정하는 법(Vol_I `*INITIAL_VELOCITY`)** — 여러 카드가 걸리면 뒤의 것, `_NODE` 는 `*INITIAL_VELOCITY` 를, `_RIGID_BODY` 는 모두를 이긴다. `*PART_INERTIA` 로 정의한 강체는
  그 카드의 속도가 절점의 것을 이기고, IRIGID 로 덮는다고 적은 카드가 있으면 반대다.
- **고르지 않는 때** — 맞닿은 이웃들의 속도가 서로 다르면(속도가 없는 이웃이 섞인 것도) 걸지 않고 경고 `new_part_no_initial_velocity` 에 이웃마다 값을 적는다. 이웃의 속도를 정하지 못할 때도
  같다 — 상자(BOXID) · 풀지 못하는 세트 · 매개변수로 준 번호 · 절점마다 다른 속도 · 강체의 회전 속도(그 강체의 무게중심 둘레다) · 두 갈래를 섞은 덱 · 인클루드의 `*PARAMETER_LOCAL` 을 쓴 값.
  맞닿은 옛 파트가 없어도 같다(새 파트에만 닿은 새 파트도 그렇다).
- **걸 것이 없는 때** — 덱의 속도 카드가 이미 새 파트를 담거나(NSID 0 · 범위 세트 …) 이웃에 초기 속도가 없으면 더하지 않는다. 산출 덱에 다음 계획을 또 적용해도 앞서 건 카드는 한 번뿐이다.
  다음 개정이 그 파트를 바꿔 넣으면 새 절점 세트가 그 파트를 절점으로 가리키므로 `rebind: geometric` 이 든다(§52.9).
- 쓴 덱을 되읽어 새 파트의 절점마다 건 속도로 읽히는지 견준다. 다르면 덱을 쓰지 않는다(`verify`).
- 보고 — `added[].velocity{inherited · from(맞닿은 옛 PID) · keyword · set(새 절점 세트 — _GENERATION 이면 null) · why(걸지 않은 까닭)}`. `report` 이거나 거절된 계획이면 칸이 없다.

### 52.13 그대로 둔 덱 전용 부품 — 부착 검토(2026-12-26)

질량 덩어리나 접착층처럼 CAD 에 원천이 없는 파트는 이월이 그대로 둔다. 닿은 이웃이 옮겨 가거나 모양이 바뀌면 계획의 그 줄에 `touches_changed` 가 붙는다. 이 op 은 덱에 손대지 않고
보고에만 싣는다. 이웃과 함께 옮길지는 사람이 정한다.

- **플랫폼의 멈춤** — 그 줄이 남은 이월 덱은 자동 파이프라인의 확인(`auto_check`)이 `human_input` 으로 멈춘다. 세션 주인이 세션 화면의 「개정 따라가기」 에서 쓸 덱과 까닭을 적으면
  풀린다. 정한 것은 그 덱의 지문에 묶인다. 덱이 바뀌면 다시 묻는다.
- **물려받기** — 다음 개정의 계획은 그 판에서 바뀐 이웃만 적는다. 그래서 다음 개정 · 일괄 후보 · 부품 앱이 돌려준 덱은 앞 덱에서 정하지 않은 것을 물려받는다. 앞 덱에서 정했거나
  나중 계획이 그 부품을 지웠으면 묻지 않는다.
- **옮긴 안** — 이웃의 강체 이동을 따라 옮기거나 준 거리만큼 옮긴 덱을 새 세션으로 지어 견준다. 그대로 둔 덱과 앞 세션은 바뀌지 않는다. 고르기 전의 옮긴 안은 자동 파이프라인의
  원천도 계보의 머리도 아니다. 이웃이 모양까지 바뀌었으면(`morph` · `remesh`) 따라갈 이동이 없으므로 거리를 준다. 부품이 인클루드 파일에 있으면 적용이 `include_edit` 로 거절한다(§52.5).
- **묶일 자리** — 두 부품을 묶는 `*CONTACT_TIED_…` 가 하나면 원본과 안마다 기준 면 위에 놓인 절점 수, 새로 벗어난 절점, 겹친 넓이를 센다. 덱의 기하에서 센 수이고 솔버로 확인하지
  않았다. XY 평면에 나란히 맞닿은 솔리드 면만 잰다. 셸 · 인클루드로 나뉜 덱 · LONG · I10 덱은 까닭을 적고 재지 않는다. 묶이는 거리는 면의 짧은 대각선의 5 % 로 본다.
- **명령줄** — 플랫폼 없이도 같은 셈으로 안과 비교표를 짓는다. 해석은 내지 않는다.

  ```bash
  python3 tools/revision_candidate.py <KooRemapper> <기준 덱> <plan.json> <결과 폴더> --compare-follow <PID> <이웃 PID> --check-tied-faces --compare-unrotated
  ```


## 53. `deck_variants` — 설계 변수 후보 N 개를 덱 N 개로(모프 기저 + 덱 변수 · 번호 그대로)

```
KooRemapper deck_variants <config.yaml>
```

```yaml
model: deck.k                 # 기준 덱 — 한 번만 읽는다(인클루드가 있으면 flatten_includes: true)
variables: variables.json     # 계약 §7 변수 정의 JSON 배열 — kind morph_basis | deck_param
candidates: candidates.json   # 계약 §7 후보 JSON 배열 [{id?, values, source?}]
bases: [basis.json]           # morph_basis 변수의 기저 머리(hwax-morph-basis v1) — 머리의 variable 이 변수 이름과 잇는다
output: variants              # 뿌리 — 덱은 <output>/<일괄 열쇠 12>/<값 지문 12>.k
# report: report.json         # (선택) 보고 JSON — 기본 <output>/<일괄 열쇠>/deck_variants.json · 거절해도 쓴다
# flatten_includes: true      # (선택) 인클루드가 있는 덱 — 후보 덱을 펼친 한 파일로
```

예제는 `examples/deck_variants/` 에 있다(StepForge 기저 표본 그대로 — rib_t push_face · valid [0.8, 2.0] — 와 셸 두께 하나 · 후보 다섯 · 덱 다섯).
deck_param 의 `param` 낱말 · 꼴별 칸 · 보고 칸 · 상태 낱말은 사용자 결정 12-19 로 확정했다(포털 계약 §7 표에 회신).

### 53.1 왜 한 op 인가

CAD 개정 따라가기 · 설계 반복의 빠른 길(포털 계약 v1.7 §7 · §8)이다. 연구(pyKooCAE KCR)가 후보 값을 내면 우리는 덱을 짓는다(사용자 결정 12-12
「묻는 것 여덟」 5). 같은 결정 4 — 「일괄 덱은 세션 안 `variants/<일괄 열쇠 12>/<값 지문 12>.k`(같은 값 지문이면 다시 안 지음) … 기저 적용과 덱 변수는
한 C++ op(기준 덱 한 번 읽고 후보 N 개 · 번호 그대로 검사 · 같은 품질 관문 · CLI SIF 에서도 같은 op)」. 한 후보에 기저와 덱 변수가 섞인다(포털 E2E-3).

### 53.2 변수 · 후보 · 값 지문

- 변수 정의의 칸은 pyKooCAE 가 받는 칸(name `[a-z0-9_]{1,40}` · kind · target · param · unit · bounds | choices · baseline · integer) + 계약 칸 part · address ·
  delta(받기만) + 꼴별 칸이다. 모르는 칸(title · label …)은 지나보내고 일괄 열쇠에 넣는다 · unit null 도 받는다(사용자 결정 12-19 D7 「deck_variants 는 모르는 칸을
  지나보내고 일괄 열쇠에 넣는다 · unit null 도 받는다(io_draft 문장 · pyKooCAE 와 같음).」). 빠진 꼴별 칸 · 아는 칸의 꼴 밖 · cad_op · 같은 꼴로 같은 대상을 고치는
  두 변수는 정의째 거절(`variables_schema`). 지목 꼴이 달라도 덱에서 같은 대상이면(`section:id:` 와 그 섹션을 쓰는 `pid:` · `contact:id:` 와 같은 접촉의
  `contact:title:`) 사전 검사에서 정의째 거절(`target_clash` — D5 · 두 지문이 한 덱이 되지 않게).
- 값은 pyKooCAE `normalize_values` 와 같이 정규화한다 — 정수 floor(x + 0.5) · 실수 `%.6g` 뒤 파이썬 float · −0.0 → 0.0 · 경계 밖 오차가 1e-9 × max(1, |hi − lo|)
  안이면 경계로 자르고 그 밖이면 그 후보 거절 · 고르기는 목록 쪽 원소. **값 지문** = 이름 차례 `[[이름, 값], …]` 빈칸 없는 JSON(파이썬 float repr)의 sha256 앞 12 —
  덱 파일 이름이다. morph_basis · deck_param 만 있는 연구면 pyKooCAE 후보 id 와 같다(단위 시험이 그쪽 고정 벡터 셋을 맞댄다). 후보가 준 id 는 보고에
  되돌려 줄 뿐 견주지 않는다(cad_op 이 섞인 연구는 id 가 다르다).
- **일괄 열쇠** = sha256(정렬 키 빈칸 없는 JSON — 주 덱 sha256 · 인클루드 닫힘 지문 · 변수 정의 그대로(적힌 차례 — 옮김 · op 는 정의 차례로 겹쳐 걸어 차례가 덱을
  바꾼다(D2) · 모르는 칸 포함) · 기저 머리 · 이진 지문 · 출력 꼴 판) 앞 12. 칸 차례 · 수 글자(2 · 2.0 — 값이 정수인 실수는 정수 글로 · D13)와 무관하고 내용 · 정의
  차례가 바뀌면 바뀐다. 출력 꼴 판은 이 op 이 쓰는 덱의 꼴이 바뀔 때만 올린다(지금 3 — 2 는 `*ELEMENT_MASS_PART` 칸을 바로잡은 판, 3 은 옮긴 부품의
  `*INITIAL_FOAM_REFERENCE_GEOMETRY` 줄을 같이 옮기는 판(§55.7) · 그 전 폴더의 덱을 `existing` 으로
  다시 쓰지 않게 · Q-e). 그 폴더에 같은 값 지문의 덱이 있으면 다시 짓지 않는다(`existing` — sha256 을 다시 재어 싣는다).

### 53.3 모프 기저(morph_basis)

- 머리는 계약 §8 칸 + 이진을 읽는 칸(nodes · layout · files) + StepForge 표본의 칸(key · bounds · nonlinearity_parts · points · op — 받기만). 모르는 칸은 거절.
  이진은 이월 변위장 꼴 그대로(`carryover::readFieldLayout` · `readField` — 계획 리더와 같은 규칙) · files 의 sha256 · 바이트로 대조.
- `base_deck_sha256` = 기준 덱 바이트 · `deck.includes` = 덱 인클루드 닫힘(글자 그대로) · 정의의 baseline · unit 은 머리와 같아야 한다 · 기저가 pids 밖 절점을 옮기면
  거절(`basis_outside_pids` — 사용자 결정 12-12 7) · 변위장 절점이 덱에 없으면 거절.
- 절점 변위 = Σ (값 − baseline) / delta × 변위장. 값이 valid 밖이면 **그 후보만** 거절. 기저 nonlinearity 는 후보마다 보고에 싣기만 한다 — 「후보마다 보고에
  nonlinearity 값을 싣고 거절 · 경고는 하지 않는다(StepForge 와 같음). 문턱을 정할 실측이 아직 없다.」(사용자 결정 12-19).

### 53.4 덱 변수(deck_param)

| param | 대상 | 꼴별 칸 | 하는 일 · 거절 |
|---|---|---|---|
| `shell_t` | `pid:` · `pids:` · `section:id:` | — | `*SECTION_SHELL` T1 과 글이 있던 T2 ~ T4 를 값으로(빈 칸은 Default T1). 다른 파트와 나눠 쓰는 섹션은 대상만 새 SECID 사본(G2). 고르지 않은 T1 ~ T4 · 요소 두께 카드 · 두께 셸 · 솔리드 · 인클루드 안 섹션은 거절 |
| `move` | `pid:` · `pids:` | `direction` | 강체 이동(방향은 단위로 고친다) |
| `rotate` | `pid:` · `pids:` | `axis` · `pivot` | 강체 회전(도) · `_ORTHO` A · D 도 함께 돌린다 |
| `gap` | `pid:` · `pids:`(옮길 쪽) | `other` · `direction` | 목표 간격 ≥ 0(0 = 맞대기 — 12-15 결정) — §53.5 |
| `friction` | `contact:id:` · `contact:title:` | — | 접촉 Card 2 FS 만(FD · DC 그대로) · 경계 0 ≤ FS < 2. 덱의 FS 가 −1 · −2 · 2 · 묶는 접촉(TIED · SPOTWELD · SPOTWELD_WITH_TORSION — D9 · TIEBREAK 는 받는다) · 쉼표 · 20 칸 꼴 카드는 거절 |
| `add_mass` | `pid:` | — | `*ELEMENT_MASS_PART` 한 장(ADDMASS) · 값 0 이면 카드 없음 · 같은 PID 의 질량 카드가 이미 있으면 거절(Vol_I — 같은 PID 는 마지막만 쓴다) |
| `mat` | `pid:` · `pids:` | `choices`(번들 재질 DB 이름) | 대상 파트만 새 MID 로 옮기고 그 MID 에 DB 재질의 기본 카드 꼴 — matdb 엔진의 match_part 길 그대로(같은 MID 의 다른 파트는 그대로 · 아무도 안 쓰게 된 옛 재질은 지움 · DB 감쇠 값이 있으면 감쇠 카드). 이름은 대소문자 무시 · 글자 그대로 · 없는 이름 · 옵션 `*PART_*` · 20 칸 · 쉼표 꼴은 거절 |
| `op` | (그 처리의 칸 — target 칸 없음) | `op`(assemble 처리 하나 — type 필수) · `field`(그 처리의 수 칸) · `material{E, nu}`(선택) | 번호가 그대로인 형상 · 초기응력 처리만(warpage · bend · squeeze · indent · wrap) — assemble 과 같은 리더로 읽어 건다. 계약 §7 의 번호가 바뀌는 처리 · 그 밖의 처리 · 리더가 본 모르는 칸(assemble 은 경고만) · 객체 · 목록 안 목록 칸 · warpage debug 는 거절. 초기응력은 덱 한 파일에(dynain_embed) · 상대 경로는 설정 YAML 폴더 기준 · 사전 검사가 경계 안 두 값(1/4 · 3/4 — 정수면 반올림)으로 걸어 보고 두 덱이 같으면 거절(`op_field_unused` — 그 처리가 쓰지 않는 칸) |

순서 — 모프 기저 합 → move · rotate · gap(정의 차례 · 앞 옮김이 끝난 자리에서) → 셸 두께 → 재질 → op(초기응력 처리가 새 두께 · 재질을 본다) → FS · 질량. 옮김은 **follow** 다 — 대상 파트와 절점을 나눠 쓰는 이웃은 함께
늘어나고(changes 줄이 그 PID · 절점 수를 말한다) 이웃 요소에도 품질 관문을 건다(사용자 결정 12-12 7 「모프 기저 · 덱 변수의 옮김은 follow 로 돈다」).
gap 이 맞춘 간격은 모든 단계를 건 끝 자리에서 다시 재어 목표와 다르면 그 후보를 거절한다(사용자 결정 12-19 D4 「모든 단계를 건 끝 덱에서 간격을 다시 재어 목표와
다르면 그 후보를 거절한다 — 정하신 차례(옮김 셋 → 두께 → 재질 → op)는 그대로이고 보고가 거짓이 되지 않는다.」 — 정의 차례로 뒤의 옮김 · op 가 옮길 쪽이나 상대를 바꾼 경우).

### 53.5 간격 목표 · 맞대기

옮길 쪽과 상대의 겉면(솔리드는 경계 면 · 셸은 요소 면 — 가운데 면 · 2차 요소는 코너)을 direction 에 수직인 평면으로 투영해 겹치는 자리마다 깊이 차를 잰다 — 꼭짓점 ↔ 삼각형 둘과
모서리 ↔ 모서리(투영에서 엇갈린 두 모서리 — 꼭짓점이 서로의 면 위에 없는 두 막대도 잰다). 앞에 있는 상대의 최소가 지금 간격이고 (지금 − 목표)만큼 direction 으로
옮긴다. 뒤에 있는 상대(감싼 상대의 먼 벽)는 빼고, 옮긴 뒤 다시 재어 목표와 같아야 한다.

**맞닿음은 닿음이다**(사용자 결정 12-19 D3). 파고듦은 이렇게 가른다.
- 상대 솔리드 — 한쪽 모서리가 상대 솔리드 면과 만나는 자리(테두리 · 끝점 포함)로 모서리를 토막 내고, 토막의 가운데가 상대 솔리드의 **안쪽 부피**에 들면 파고든 것이다.
  안쪽은 고정한 비스듬한 방향의 두 반직선(앞 · 뒤)이 상대의 닫힌 경계 면을 둘 다 홀수 번 지날 때다 — 겉면 위의 점은 한쪽만 홀수라 안이 아니고, 반직선이 점에서 덱
  크기의 1e-9 안에서 면을 만나도 겉면 위로 본다(절점이 겹친 두 파트의 맞닿은 모서리 가운데 — 반올림이 수를 바꾸지 않게). 그래서 같은 평면에
  맞닿아 놓인 두 파트(발자국이 달라도 — 접촉 평면에 누운 모서리가 옆면의 위 테두리를 지나도)는 닿음이고 맞대기 0 이 선다.
- 상대 셸(부피 없음) — 모서리가 셸 면을 가로질러(두 끝점이 평면의 양쪽) 지나면 파고든 것이다(지나는 점이 삼각형 테두리에 떨어져도 — 같은 간격 격자의 대칭 겹침).
- 통째로 들어 있음 — 한쪽의 안의 점(솔리드 요소의 중심 · 셸이면 그 셸의 절점 — D6)이 상대 솔리드 안쪽이면 파고든 것이다.

그 후보만 거절 — 이미 서로 파고든다 · 그 방향으로 마주 보지 않는다 · 뒤로 물리자 감싼 상대의 뒤 벽이 앞에 든다 · 끝 자리에서 다시 잰 간격이 목표와 다르다(D4).
이 간격 앞에 절점을 옮기는 것(모프 기저 · 정의 차례로 앞의 옮김)이 없으면 지금 간격은 어느 후보든 같아, 파고듦(`gap_pierced`) · 마주 보지 않음(`gap_not_facing`) ·
겉면 없음(`gap_surface`)을 사전 검사가 거절한다(D14). 두 쪽이 절점을 나눠 쓰면 사전 검사에서 거절(`gap_shared_nodes`). 투영 칸은 쪽마다 그 쪽 삼각형 크기로 짓고 칸을
너무 많이 덮는 큰 삼각형은 따로 둔다(D11 — 고운 파트 대 큰 판 한 장에서 메모리가 GB 로 늘던 것).

### 53.6 지키는 것 · 보고

- 사전 검사(정의 · 후보 파일 · 기저 · 덱 대조)는 걸린 것을 **전부** 모아 거절한다 — rc 1 · 덱 없음 · 보고에 problems. 후보와 무관한 거절도 여기서 본다(D14) — 나눠
  쓰는 섹션의 사본(G2)을 실제로 지어 보고(사용자 정의 요소 ELFORM 101 ~ 105 의 섹션 …) · 간격의 겉면 · 앞에 옮김이 없는 간격의 지금 자리(§53.5).
- 옮기는 변수(모프 · move · rotate · gap)의 대상이 `*PART_INERTIA`(무게중심 · 관성이 절점 옮김을 따라가지 않는다) · `*CONSTRAINED_EXTRA_NODES` 가 붙은 파트(move ·
  rotate · gap — 덧절점은 따라 옮기지 않는다)면 거절(`follow_refused`). rotate 는 재질 축(AOPT 의 전역 벡터) · `*DEFINE_COORDINATE_*` 가 그대로라는 경고 한 줄.
- 카드에 쓰는 값(셸 두께 · FS · ADDMASS)은 **값 그대로**다(되읽으면 같은 수 — 소수 꼴 → 지수 꼴 → 앞 0 을 뺀 꼴 차례로 칸에 드는 것 · 10 칸에 안 들면 반올림하지 않고
  그 후보 거절 — 두 지문이 한 덱이 되지 않게). `*ELEMENT_MASS_PART` 카드는 설명서 칸 ID(I8) ADDMASS(F16)로 쓴다(i10 덱은 I10 F16 · LONG=Y 는 20 · 20 — Vol_I
  160135-160207 · 사용자 결정 12-19 D1 — 예전엔 10 · 10 칸이었다). T2 ~ T4 의 0 은 빈 칸처럼 Default(T1)다.
- 일괄 열쇠에는 덱을 바꾸는 바깥 파일의 내용 지문도 든다(op 칸 글 값이 설정 폴더 기준으로 있는 파일 — dat_file … · mat 의 번들 재질 DB) — 바이너리 판은 넣지 않는다
  (덱 꼴이 바뀔 때만 출력 꼴 판을 올린다).
  같은 지문으로 이미 있는 덱은 기준과 번호 · 연결이 같은 덱일 때만 `existing` 이다(비었거나 깨졌거나 다른 덱이면 다시 짓고 경고 `existing_rebuilt`).
- 후보가 `*INITIAL_FOAM_REFERENCE_GEOMETRY` 줄이 있는 부품의 모양을 바꾸면 그 줄은 새 메시와 어긋난다(§55.7). 화면의 `[WARN]` 과 보고 `warnings` 의
  `foam_reference` 가 후보 파일 이름과 함께 말한다. 다시 쓰는 덱(`existing`)에서도 말한다.
- 후보마다 — 기준 모델의 사본을 고쳐 임시 파일에 쓰고(공용 `staged_write`) 되읽어 절점 번호 집합 · 요소(번호 · PID · 절점) · 자리(옮긴 절점은 기대 자리 · 나머지 그대로 ·
  NaN 도 어긋남 · 공차는 덱 대각의 1e-6 과 그 자리 크기의 1e-8 가운데 큰 것 — 쓰는 글은 유효숫자 10 · D12) · 카드 값(섹션 두께 · 파트 SECID · 파트 MID 와 그 재질 카드 ·
  접촉 FS · 질량 카드)을 대조한다. 지나면 바꿔 넣는다.
- 품질 관문 — 옮긴 절점에 닿는 요소에서 아래 가운데 하나라도 있으면 그 후보를 거절한다.
  - 새로 뒤집힌 솔리드(사면체 6V · 육면체 · 쐐기 가우스점 야코비안 — 칸 글의 반올림 흔들림(자리 공차 × 요소 크기²) 안이면 처음부터 납작한 요소로 보아 「새로」 가
    아니다) · 법선이 뒤집힌 셸(두 대각선의 외적 — 강체로 돌린 셸도 90° 를 넘으면 법선이 반대쪽이다 · Q-b).
  - **min_ratio 0.2 아래**(사용자 결정 12-19 「follow 의 이웃 요소와 deck_variants 후보 모두 뒤집힘에 더해 min_ratio(모서리 사면체 부피의 뒤 ÷ 앞 최솟값)가 0.2 아래인
    요소가 하나라도 있으면 그 줄 · 후보를 거절하고 min_ratio 는 보고에 싣는다」). 셈은 이월 적용 follow 이웃 관문과 **같은 정본 함수**(`rebind::elementMinRatio` ·
    §52.9 — StepForge check_elements 와 다른 점 목록도 거기)다. 솔리드는 모서리 사면체 부피의 뒤 ÷ 앞 가장 작은 몫(앞 부피가 그 요소 가장 큰 모서리 부피의
    1e-9 배 안인 모서리는 잡음으로 건넌다 — 물음 5). 꼴은 8 칸 절점 번호로 가르고
    쐐기는 리더가 PENTA6 로 아는 축퇴 꼴 전부(매뉴얼 표준 꼴 N1 N2 N3 N4 N5 N5 N6 N6 포함)를 잰다. 셸은 고유 꼭짓점마다 이웃 두 변의 외적 c_k 로 (뒤 c_k · 앞 c_k) ÷
    (앞 c_k · 앞 c_k) 가장 작은 몫(RB 검토 Q2 — 나비넥타이도 본다 · |앞 c_k| 가 그 요소 가장 큰 것의 1e-9 배 안인 꼭짓점(이웃 두 변이 한 줄)은 잡음으로 건넌다 · Q-c).
    강체로 옮긴 셸(코너 사이 거리 그대로)은 넓이 법선이 같은 쪽(내적 > 0)일 때만 몫 1 이다(Q-b — 90° 넘게 돌린 셸 · 제 평면에서 거울로 뒤집은 셸은 몫을 잰다).
    min_ratio 는 메모리의 자리(칸 글의 반올림 앞)로 재어 `quality.min_ratio` 에 싣는다 — StepForge 가 통과시킨 기저도 우리가 거절할 수 있다.
    **처음부터 납작한 요소**(부피 0 — 솔리드는 가장 큰 |앞 모서리 부피| 가 L² × tol 안 · 셸은 가장 큰 |앞 c_k| 가 L × tol 안 · tol = max(1e-9 L, 1e-7 (|X|max + L))
    덱 반올림 잣대(사용자 결정 12-20) · L 은 고유 꼭짓점 사이 가장 긴 앞 거리 — 두께 0 접착 요소 · offset 납작 층 · teardrop 끝)는 셈 밖에서 빼고 그 수만
    `quality.flat` 에 싣는다(사용자 결정 12-19 물음 6 「처음부터 모서리가 다 잡음인(부피 0 — 납작한) 요소는 셈 밖에서 빼고 보고에 그 수만 싣는다 — 꼴을 모르는
    요소만 거절한다(RB follow · VA 후보 둘 다).」 · 칸 이름은 가칭 · 경고 줄은 없다). 그 요소가 뒤에 크게 뒤집혔으면(뒤 모서리 부피 음수 · 납작 잣대 넘음 —
    12-20 RB-Q2) 새로 뒤집힌 솔리드와 같은 줄로 거절한다.
  - **셈 밖** — 옮긴 코너에 닿는데 꼴을 몰라(축퇴 꼴) min_ratio 를 잴 수 없는 요소가 있다(RB 검토 Q1 「정본 꼴 가르기가 리더가 아는 쐐기 꼴을 다 재고, 그래도 셈 밖인
    이웃(후보는 옮긴 절점에 닿는 요소)이 있으면 그 줄 · 후보를 거절한다 — 셈 밖은 못 본 것이다.」).
  - 2차 요소의 코너가 움직였는데 중간절점이 모서리의 1/4 ~ 3/4 밖에 남는다(D10 — 10 절점 사면체 · 20 절점 육면체 · 8 절점 사각 셸 · follow 이웃 관문과 같은
    함수 `rebind::midNodeOutside`). 옮긴 코너에 닿는 10 절점 사면체의 중간절점이 매뉴얼 차례(§16)가 아니어도 거절한다(12-22 — 기준 덱에 convert
    tet10 을 먼저 돌린다).
  닿음은 중간절점까지 보고 셈은 코너로 — 중간절점만 옮긴 2차 요소는 `quality.corner_only` 로 센다.
- 보고(`dynaforge-deck-variants` v1) — ok · batch_key · output_dir · deck{sha256, includes} · variables[{name, kind, param, target, basis{sha256, field_sha256, valid,
  nonlinearity}}] · counts{built, existing, refused} · candidates[{id, fingerprint, values, state, file, sha256, bytes, nodes_moved, max_disp, quality{checked, inverted,
  flipped, min_ratio, corner_only, flat}, nonlinearity, changes, why}] · problems · warnings.
- rc — 사전 검사 거절이면 1. 후보가 하나라도 거절되면 1(지은 덱은 남긴다 — 후보마다 state · why).
- 시험 — 회귀 `tools/regress/test_deck_variants.py`(K4 — 기저 하나 × 다섯 값 · 번호 · 좌표 신탁 · valid 밖 · 다시 부르면 새로 0 · 사전 검사 · 셸 두께 · 접촉 FS · 질량 · 재질 · op 칸 ·
  옮김 · 회전 · 간격 · follow 의 품질 관문 · 적대 검토 둘째 R 절(질량 칸 · 정의 차례 · 수 글자 · 모르는 칸 · 맞닿음 · 끝 자리 간격 · 같은 대상 · 셸 통째로 · SPOTWELD ·
  큰 판 메모리 · 사전 검사 · 셸 몫 · 셈 밖 · 2차 중간절점 · 매뉴얼 꼴 쐐기 · 먼 덱 공차) · S 절(거절 · 경고 갈래 열하나)) · 단위 `tests/test_DeckVariants.cpp`(pyKooCAE 고정
  벡터 · 파이썬 repr · 정의 · 기저 머리 · 일괄 열쇠 고정 값).

## 54. `export_solver` — 덱을 다른 솔버가 읽는 파일로(Abaqus · ANSYS · Gmsh · OpenRadioss)

```
KooRemapper export_solver <config.yaml>
```

```yaml
model: deck.k            # input 도 같다
target: abaqus           # abaqus(.inp) | ansys(.cdb) | gmsh(.msh 4.1) | openradioss(다듬은 .k)
output: deck.inp         # (선택) 기본 <model>_<target>.<확장자> · ansys 는 하중 파일 <산출>_loads.inp 가 하나 더 설 수 있다
report: deck_abaqus_export.json # (선택) 기본 <output>_<target>_export.json(산출 이름이 _<target> 으로 끝나면 <output>_export.json) · 거절해도 쓴다
strict: false            # (선택) true = 근사 · 못 옮김이 하나라도 있으면 파일을 쓰지 않는다
```

사용자 결정(2026-12-22) — 「옮길 수 있는 것은 옮기고, 카드마다 그대로 · 근사 · 못 옮김을 보고서에 적는다. 못 옮긴 것이 있으면 종료 코드와 파일
머리에도 드러나고, strict 를 켜면 파일을 쓰지 않는다.」 **Abaqus · ANSYS 는 메시 · 재질 · 섹션 · 구속 · 하중 · 접촉 · 해석 설정까지, Gmsh 는 메시까지다**(OpenRadioss 는 54.4). 절점 · 요소 · 파트 ·
세트 · 표면 · 점 질량과 재질 · 섹션(54.7), 구속 · 하중 · 강체 · 묶음 · 접촉 · 해석 설정(54.8)을 옮기고, 벽 · 감쇠처럼 옮기지 않는 카드는 못 옮김으로 센다(Gmsh 는 메시만 담는 형식이라
재질까지 모두 「뜻 없음」 이다 — 54.4). 단위는 바꾸지 않는다. 낸 파일을 그 프로그램에서 여는 순서는 54.9 다.

### 54.1 대장 — 카드마다 한 번

덱(인클루드를 펼친 것 · 첫 `*END` 까지)의 카드 블록이 하나도 빠짐없이 정확히 한 번 분류된다. 인클루드 파일의 `*KEYWORD` · `*END` 도 대장에 오르고, 그 파일의 `*END` 뒤에 남은 것도 센다.

| 낱말 | 뜻 |
|---|---|
| `exact` | 그대로 옮겼다 |
| `approx` | 옮겼지만 달라진 것이 있다 — 무엇이 다른지 `why` 에 적는다 |
| `dropped` | 옮기지 못했다(대상에 대응을 짓지 않은 것 · 읽지 못한 것 · 대장에 없는 키워드) |
| `ignored` | 대상에 뜻이 없다(덱의 틀 · 출력 요청 · 데이터 줄이 없는 블록 · Gmsh 의 재질 · 섹션 · 구속 · 하중 · 접촉 · 해석 설정) |

- 규칙은 자료 표다 — `src/export/rules/<대상>.inc` 와 공용 `common.inc` 의 한 줄이 키워드 → 분류 · 까닭 · 출처다. 끝의 `*` 는 머리 맞춤이고 가장 긴 규칙이
  이긴다(같은 길이면 대상의 것). 아무 규칙에도 안 맞으면 `dropped` 이고 보고의 `in_table` 이 거짓이다.
- `exact` · `approx` 는 「쓰는 쪽이 옮긴다」 는 약속이다. 쓰는 쪽이 옮긴 수를 적지 않거나 덱의 수보다 모자라면 대장이 `dropped` 로 바꾼다 — 말없이 빠지는
  길을 막는다. 까닭을 말하고 뺀 것(뒤 정의가 이긴 절점 · 요소가 없는 파트 · 쓰지 않는 섹션)은 분류를 그대로 두고 `written` 에서만 뺀다 — `items` 는 덱의 수, `written` 은 파일에 있는 수다.
- 같은 번호를 두 번 정의한 카드 — 재질 · 섹션 · 파트 · 곡선 · 표 · 좌표계 · 상자는 앞 정의를 쓰고 뒤의 것을 `dropped` 로, 절점과 요소는 뒤 정의를 쓰고 그렇게 말한다. `_COLLECT` 가 아닌 세트는 둘 다 `dropped` 다.
  OpenRadioss 도 같다 — 뒤의 카드를 파일에서 뺀다(그대로면 starter 가 멈추거나 말없이 하나만 쓴다).
- 읽지 못한 세트(변수를 쓴 칸 · 번호가 변수인 세트 · 멤버를 읽지 않는 `_SMOOTH`)를 더하는 `_ADD` · `_INTERSECT` 와 같은 번호의 `_COLLECT` 는 남은 것만으로 만들지 않는다 — 그 세트와 그것에 건
  카드를 `dropped` 로 말하고 어느 세트를 왜 읽지 못했는지 적는다. 더하는 번호가 정말 덱에 없으면 나머지로 만들고 그 번호를 말한다(`approx`).
  번호를 읽지 못한 세트가 있으면 그 세트가 들 수 있는 것만 함께 뺀다 — 번호의 범위(음수)로 더하는 `*SET_PART_ADD`, 읽지 못한 것과 함께 `_COLLECT` 인 세트, 그런 세트를 더하는 세트,
  덱에 없는 번호를 더하는 세트. 더하는 세트의 번호가 다 덱에 있으면 그대로 낸다.
  그런 덱에서 하중 · 구속이 찾지 못한 세트를 가리키면 「덱 결함 — 세트가 덱에 없다」 가 아니라 번호를 읽지 못한 세트 카드가 있어 그것인지 알 수 없다고 적는다.
- `*PART` 카드가 덱에 없는 요소는 재질과 섹션 없이 내고 그 요소 카드를 `dropped` 로 말한다(PID 와 수를 적는다). 파트 · 섹션 · 재질 카드가 하나도 없는 덱(메시뿐)과 Gmsh 에서는 잃은 것이 없어 까닭만 적는다.
  OpenRadioss 는 메시뿐인 덱에서도 `dropped` 다 — starter 가 `*PART` 없는 요소에서 멈춘다(오류 402).
- 매뉴얼에 없는 꼴로 적힌 카드는 뜻을 짐작해 옮기지 않는다(사용자 결정 2026-12-22) — `dropped` 이고 까닭이 「덱 결함」 으로 시작하며 매뉴얼의 맞는 꼴을 적는다. 이름이 없는
  `*CONSTRAINED_RIGID_BODY`(맞는 이름은 `_BODIES`) · DOF 가 1 ~ 8 밖인 `*CONSTRAINED_NODE_SET` · CID 를 빠뜨려 한 칸 밀린 `*BOUNDARY_SPC_*` · 덱에 없는 세트에 건 하중과
  구속이 그렇다. 이름 말고 칸을 보는 것은 그 카드를 옮기는 대상(OpenRadioss · Abaqus · ANSYS)만 말한다.
  OpenRadioss 는 정의가 없는 변수를 쓰는 카드도 「덱 결함 — 변수 &이름 의 정의가 덱과 끌어온 파일에 없다」 로 말한다(54.4).
- 암호문(`-----BEGIN PGP MESSAGE-----` ~ `-----END PGP MESSAGE-----`)은 풀 수 없어 네 대상 모두 낸 파일에 적지 않고 `dropped` 한 줄로 센다(2026-12-26). 끝 표시가 없으면 다음 키워드 앞까지다.
  앞의 카드는 암호문 안에서 이어질 수 있어 `approx` 로 말하고(줄이 하나도 없으면 `dropped`), 암호문 뒤에 키워드 없이 이어지는 줄은 앞 카드의 것으로 읽고 그 수를 말한다.
- 칸은 매뉴얼의 자리대로 읽는다 — 빈 칸은 기본값이고, 끝까지 수가 아닌 칸(`1.x` · `150-2` 같은 정수 칸)은 0 이나 앞머리로 읽지 않고 「덱 결함」 으로 말한다. 절점 줄이면 그 절점을, PID 가 비었거나 0 이하인
  요소와 N1 ~ N3 을 비운 셸은 그 요소를 뺀다. `*NODE` 줄은 낱말이 제 칸 안에만 있으면 왼쪽 · 가운데 맞춤이어도 칸의 자리대로다(TC 를 비우고 RC 만 적은 줄). 낱말 하나가 두 칸에 걸친 줄은 띄어쓰기로 읽은
  값대로 내되 LS-DYNA 와 다르게 읽힌다고 말한다(`approx`). 못 읽은 절점 줄은 수와 첫 줄(파일:줄)을 적는다. 1 열에서 시작하지 않은 키워드는 앞 카드의
  자료라 LS-DYNA 도 읽지 않는다 — 앞 카드의 까닭에 그 이름을 적는다.
- 종료 코드 — **0** 모두 옮겼거나 뜻이 없는 카드뿐 · **3** 파일을 썼지만 `approx` 나 `dropped` 가 있다 · **1** 쓰지 않았다. `strict: true` 면 3 자리가 1 이고
  산출 파일을 쓰지 않는다(그 자리의 앞 파일도 그대로다 · 보고는 쓴다).
- 산출 파일의 머리 주석에 분류 수와 `approx` · `dropped` 키워드, 무엇으로 확인했는지를 적는다. 주석은 7 비트 ASCII 다(Abaqus UG 1.2.1 — ASCII 만 받는다).

보고 JSON — `analysis`(덱의 해석 종류 · 모델만 옮겼나 — §54.4) · `summary`(분류마다 블록 수 · `outside_table`) · `keywords[]`(키워드마다 blocks · 분류마다 수 · items · written · in_table · why · source) ·
`cards[]`(블록마다 파일 · 줄 · 분류 · 까닭) · `mesh` · `parts[]`(제목 그대로 · 섹션 · ELFORM · 두께 · 기준면 · 요소 수) · `warnings`(덱 자체의 탈 — 54.2) · `keywords_after_end`(`*END` 뒤 —
LS-DYNA 가 읽지 않아 내보내지 않는다) · `target_detail`(대상만의 칸 · 바뀐 번호의 지도 `renumbered` · ANSYS 는 `mechanical` — 54.9) · `loads_file`(ANSYS 하중 파일의 이름 · 없으면 null) · `error` · `output_written` · `exit_code`.

### 54.2 요소 — 꼴과 절점 차례

축퇴 육면체(절점을 겹쳐 쓴 쐐기 · 피라미드 · 사면체)는 어느 변에서 접혔든 제 꼴로 접고 부피가 덱의 부호 그대로가 되게 놓는다. 접지 못한 꼴(면이 선으로
납작한 요소)과 정의되지 않은 절점을 쓰는 요소는 빼고 `dropped` 로 말한다.

| 꼴 | Abaqus | ANSYS | Gmsh | 절점 차례의 출처 |
|---|---|---|---|---|
| 육면체 8 | C3D8R(ELFORM 1 · 빈 칸 · 0 은 벌집 정식이라 「같지 않다」) · C3D8(2 · 그 밖) · C3D8I(−1 · −2 · ±18 · 62) · COH3D8(±19 · 20) | SOLID185 KEYOPT(2) 1 · 0 · 2 · INTER205(응집) | 5 | UG 28.1.4 · 32.5.10(응집) 그림 · ER SOLID185 · INTER205 그림 · gmsh 10.2.1 |
| 쐐기 6 | C3D6(명시 덱이면 ELFORM 15 도 「같지 않다」 — Abaqus/Explicit 의 C3D6 은 한 점 적분이다) · COH3D6(±21 · 22, ±19 · 20 의 쐐기도 — N1 N2 N3 N3 N5 N6 N7 N7, Vol_I *SECTION_SOLID 주석 8) | SOLID185 I J K K M N O O · INTER205(응집 — 같은 꼴로 겹쳐 적는다. 설명서의 그림에는 육면체뿐이라 MAPDL 이 받는지는 확인하지 못했다) | 6 | UG 28.1.4 · 32.5.10 · ER SOLID185 「Prism Option」 · gmsh 10.2.1 |
| 피라미드 5 | C3D5(Standard 만 — 명시 덱이면 `dropped`) | SOLID185 I J K L M M M M | 7 | 위와 같다 |
| 사면체 4 | C3D4 | SOLID285 | 4 | UG 28.1.4 · ER SOLID285 그림 · gmsh 10.2.1 |
| 사면체 10 | C3D10 · C3D10M(ELFORM 17 · 명시 덱은 ELFORM 과 상관없이) | SOLID187 | 11 | UG 28.1.4 · ER SOLID187 그림 · gmsh 10.2.2 변 표 |
| 육면체 20 | C3D20(Standard 만) | SOLID186 KEYOPT(2) 1 | 17 | UG 28.1.4 · ER SOLID186 그림 · gmsh 10.2.2 변 표 |
| 셸 4 · 3 | S4R · S4(ELFORM ±16) · S3R | SHELL181(±16 은 KEYOPT(3) 2) | 3 · 2 | UG 29.6.7 · ER SHELL181 그림 |
| 셸 8 · 6 | S8R · STRI65(Standard 만) | SHELL281(삼각 I J K K M N K P) | 16 · 9 | UG 29.6.7 · ER SHELL281 그림 |
| 두께 셸 8 · 6 | SC8R · SC6R | SOLSH190 | 5 · 6 | UG 29.6.8 · 29.6.1(앞 면 바닥 → 뒤 면 위) · ER SOLSH190 그림 |
| 보 2 | B31(방향 절점 N3 은 셋째) | BEAM188 | 1 | UG 29.3.8 · gmsh 10.2.1 |
| 점 질량 | MASS + `*MASS` | MASS21 KEYOPT(3) 2 | 15 | UG 30.1.1 · ER MASS21 |

UG = Abaqus Analysis User's Guide 2016, ER = ANSYS Element Reference 18.2, gmsh = Gmsh 설명서(2026-12-22 판).

- LS-DYNA 쪽 중간절점 — 사면체 10 의 N5 ~ N10 은 1-2 · 2-3 · 3-1 · **2-4 · 3-4 · 1-4**(Vol_I R16 그림 19-31), 육면체 20 의 N9 ~ N20 은 바닥 변 · 위 변 · 세로 변
  차례다 — 정본 표 `topo::midEdgesOf` 하나를 쓴다. 대상의 사면체는 1-2 · 2-3 · 3-1 · 1-4 · 2-4 · 3-4(Abaqus · ANSYS), Gmsh 는 1-2 · 2-3 · 3-1 · 4-1 · 4-3 · 4-2 라
  대상마다 제 차례로 바꿔 적는다. 15 절점 사면체 · 21 · 40 절점 쐐기 · 27 · 64 절점 육면체는 차례를 확인하지 못해 `dropped` 다.
- 덱 자체의 탈은 보고의 `warnings` 와 콘솔이 네 대상에서 같은 말로 알린다 — 옛 차례로 적힌 10 절점 사면체(수 · 첫 EID · 고치는 길)와 부피가 음수이거나 0 인 솔리드 · 두께 셸(파트마다 수와 첫 EID 한 줄). 그런 요소도
  덱에 적힌 차례 그대로 내므로 분류와 종료 코드는 달라지지 않는다. 솔버는 그 요소에서 멈출 수 있다. 두께가 0 인 응집 층(ELFORM ±19 ~ ±22)은 탈이 아니다(요소 크기 세제곱의 1e-6 배까지는 0 으로 본다). 섹션이 덱에
  없어 응집 층인지 모르는 납작한 솔리드도 말하지 않는다.
- 중간절점이 매뉴얼 차례가 아닌 10 절점 사면체(2026-12-22 앞 판의 convert · elform 이 쓴 덱 · gmsh 가 쓴 LS-DYNA 덱)는 좌표로 가려 바로잡고 `approx` 로 말한다 — 덱도
  고쳐야 한다. 납작하거나 휘어 어느 변의 것인지 가르지 못하면 매뉴얼 차례로 읽고 그렇게 말한다.
- 중간절점이 제 변의 가운데에서 변 길이의 절반보다 멀면 덱에 적힌 대로 내고 `approx` 로 말한다.
- 요소 정식(ELFORM)은 요소 이름 · KEYOPT 로 옮기고 정식이 꼭 같지 않으면 그 말을 섹션 줄의 `why` 에 적는다. ALE · 오일러(5 · 6 · 7 · 11 · 12) · 음향(8 · 14) ·
  무요소(41 ~ 47) · 페리다이나믹스(48)는 여느 연속체 요소로 내고 섹션을 `dropped` 로 말한다.
- 「Standard 만」 인 이름(C3D5 · C3D20 · S8R · STRI65)이 명시 덱에 들면 요소는 그대로 적고 `dropped` 로 말한다 — Abaqus/Explicit 이 받지 않는다. 2차 요소는 먼저 `elform` 으로 1차로 내리고 다시 낸다.
- `*ELEMENT_SOLID_TET4TOTET10` 같은 솔리드의 변환 옵션과 셸의 `_SHL4_TO_SHL8` 은 덱에 적힌 1차 요소로 내고 `approx` 로 말한다.

### 54.3 번호 · 이름

- 대상은 요소 번호를 족과 상관없이 하나로 쓴다. LS-DYNA 는 솔리드 1 과 셸 1 을 따로 받으므로 겹친 번호는 뒤 족(솔리드 · 두께 셸 · 셸은 덱 차례, 그 뒤 보 · 질량)의
  요소에 새 번호를 주고 지도를 싣는다.
- 절점 번호가 상한(Abaqus 999999999 — UG 2.1.1 · ANSYS i9 칸)을 넘으면 절점을 1 부터 다시 매긴다(지도는 `[덱 첫 번호, 새 첫 번호, 개수]`). Gmsh 는 그대로 쓴다.
- 새로 짓는 절점(강체의 기준 절점 · 파일럿)은 가장 큰 절점 번호의 다음 번호를 받고, 상한에 닿으면 아래의 빈 번호를 받는다.
- 이름은 종류 머리 + 번호 + 제목의 영문자 · 숫자다 — `P12_battery_top` · `PSET3` · `NSET5_fix` · `SEG7` · `ESET_SOLID8`. 상한(Abaqus 80 · ANSYS 32 · Gmsh 127)에서
  자른다. 머리가 번호라 빈 제목 · 한글 제목 · 겹친 제목도 유일하고, 원래 제목은 보고에 있다.

### 54.4 대상마다

- **Abaqus** — 납작한 .inp(`*NODE` · `*ELEMENT` · `*ELSET` · `*NSET` · `*SURFACE` · `*MASS` · `*MATERIAL` · 섹션 — 54.7 · 구속 · 접촉 · `*STEP` — 54.8). 재질이나 두께를 모르는 파트에는 섹션을 걸지 않고
  파일의 주석(`parts written without a section or material`)과 `*PART` 의 `dropped` 로 말한다 — 빈 껍데기를 만들면 풀이가 틀린 값으로 돈다. 세그먼트 세트는 요소 면 이름(S1 ~ S6 —
  UG 28.1.4 표 · 셸은 감김이 같으면 SPOS, 반대면 SNEG)이다. 솔리드와 셸이 겹친 면은 솔리드의 면으로 내고 말한다. 256 글자를 넘는 키워드 줄은 쉼표 뒤에서 잇는다(UG 1.2.1) —
  긴 제목 둘이 한 줄에 드는 섹션뿐이다. CalculiX 2.21 은 이은 키워드 줄을 읽지 못한다(재어 봄).
- **ANSYS** — 파일 둘이다(사용자 결정 2026-12-22 「모델은 .cdb 하나로, 시간에 따라 변하는 하중과 초기 속도는 명령 파일 하나로 따로 낸다. Mechanical 에서는 그 파일을 명령(Commands) 개체에 붙여
  넣는다. 곡선이 그대로 남고, MAPDL 로 쓸 때도 둘을 차례로 읽으면 된다」). 모델 `.cdb` 에 메시 · 재질 · 섹션 · 고정 구속 · 구속식 · 접촉 · 컴포넌트를, 하중 파일 `<산출>_loads.inp` 에 시간 표 · 강제 운동 · 힘 ·
  압력 · 중력 · 초기 속도 · 해석 설정을 적는다. 그런 것이 없는 덱은 하중 파일이 없고, 앞 실행이 남긴 것(첫 줄의 표지로 알아본다)은 지운다. 하중 파일은 번호를 쓰지 않고 컴포넌트 이름으로만 건다 —
  Mechanical 이 절점 번호를 다시 매겨도 맞는다. 같은 글이 MAPDL 의 처음 자리에서도, Mechanical 이 명령 개체를 읽는 `/SOLU` 안에서도 뜻이 서게 `*GET,…,ACTIVE,0,ROUT` 로 가른다 — 이미 `/SOLU` 안이면
  해석 설정을 다시 주지 않는다. `.cdb` 는 Blocked 꼴이고 접촉 요소까지 한 EBLOCK 에 적으며 표적의 꼴은 여덟째 칸에 적는다. NBLOCK(3i9,6e21.13e3) · EBLOCK(19i9 SOLID) · CMBLOCK(8i10). 요소의 재질 번호는 MID, 셸 섹션 번호는 SECID 그대로다(TB 의 번호는 100000 보다 작아야 해 — Command Reference TB 2024 R2 — 넘는 MID 가 하나라도 있으면 재질 번호를 1 부터 다시 매기고 머리에 지도를 적는다). 셸은
  `SECDATA` 두께와 `SECOFFSET`(NLOC 1 → TOP · −1 → BOT · 그 밖 USER 0.5·NLOC·t)를 쓴다. 요소 카드의 두께와 재질이 다르면 새 섹션, 절점마다 다른 두께는 평균 하나
  (`approx`). 재질이 없는 요소에는 **정의하지 않은** 재질 번호를 준다(`target_detail.undefined_material` · 파일 주석) — 1 을 두면 덱의 재질 1 을 물려받는다. 세그먼트 세트는 절점 컴포넌트다(`approx` — 어느 면인지는 싣지 않는다). **ANSYS 본체로 확인하지 않았다** — 파일 머리와 보고에 그렇게 적는다.
- **Gmsh** — msh 4.1 ASCII. 파트 · 파트 세트 · 요소 세트는 물리 그룹(파트는 번호가 PID). 절점 세트는 점 요소, 세그먼트 세트는 면 요소를 새로 지어 싣는다 — 그 요소는
  덱의 요소가 아니다(`target_detail.added_elements`). 아무 요소도 쓰지 않는 절점도 싣지만 gmsh 가 다시 저장하면 빠진다.
  메시만 담는 형식이라 재질 · 섹션 · 구속 · 하중 · 접촉 · 해석 설정과 절점 · 요소 · 파트에 딸린 값(TC/RC · 재질축 · 층 · 질량)은 못 옮김이 아니라 「뜻 없음」 이다(사용자 결정
  2026-12-22) — 메시가 온전하면 **rc 0** 이고 `strict` 도 쓴다. 화면이 싣지 않은 카드가 몇 장인지 키워드마다 말하고, 까닭은 보고의 `keywords[].why` 에 있다. `approx` · `dropped` 로
  남는 것은 메시가 달라진 것뿐이다(바로잡은 중간절점 · 합친 유리 절점 · 빠진 요소 · 풀지 못한 세트 · `*PART_MOVE` · `*NODE_TRANSFORM` · 모르는 키워드).
- **OpenRadioss** — starter 가 LS-DYNA 덱을 직접 읽으므로 새 꼴로 옮기지 않고 **다듬은 `.k`** 를 낸다. 재질 · 접촉 · 구속 · 하중도 starter 가 받는 것은 그대로
  남는다. 규칙표는 SIF 안 starter(0809b7b · 2025-11-07)에 말뭉치 526 덱과 칸을 하나씩 바꾼 작은 덱을 넣어 안쪽 값을 견준 것이다. 명시 해석만 푸는 솔버라
  `*CONTROL_IMPLICIT_*` 는 `dropped` 이고, 암시 덱은 모델만 옮긴다(아래 「풀지 못하는 해석」).
  - 빼는 것 — 거절당하는 카드(오류 100210)와 읽고 말없이 버리는 카드(`*CONTROL_CONTACT` · `_SHELL` · `_SOLID` · `_ACCURACY` · `_BULK_VISCOSITY` · `_RIGID` ·
    `_DYNAMIC_RELAXATION` · `*INITIAL_STRAIN_SOLID`). 그 자리에 주석 한 줄이 남는다. 카드는 받지만 읽지 않는 칸은 값과 함께 `why` 에 적는다
    (`rules/openradioss_fields.inc`).
  - 고쳐 적는 것 — 칸이 어긋난 절점 · 요소 줄(그대로면 starter 가 요소를 rc 0 으로 버린다) · 10 절점 사면체의 N8 ~ N10(LS-DYNA 와
    starter 는 2-4 · 3-4 · 1-4 로 읽는다 — Vol_I 그림 19-31. 다른 차례의 덱(§54.2)은 그대로면 rc 0 으로 단위 사면체의 질량이 30 % 준다.
    어느 변인지는 좌표로 정하고 덱이 틀렸다고 말한다) · 2차 셸과 20 절점 육면체는 꼭짓점 요소로 · 절점 카드의 TC/RC 는
    `*BOUNDARY_SPC_SET` 으로 · 해석보다 먼저 끝나거나 0 초보다 늦게 시작하는 시간 곡선은 뒤 · 앞에 0 을 이은 새 곡선을 그 하중에 물리고(OpenRadioss 는 끝 두 점의 직선을 늘린다. 덱의
    곡선은 그대로다 — 재질이 같은 곡선을 쓸 수 있다) · 강제 운동의 BIRTH 는 그만큼 민 새 곡선으로 ·
    강체 절점이 섞인 SPC · 강제 운동 세트는 둘로 · 거절당하는 접촉 이름은 `AUTOMATIC_` 이름으로 · `*LOAD_SHELL_SET` 은 세그먼트 압력으로 · 블록 끝의 빈 줄과
    빈 쉼표 칸 · 상태식을 쓰지 않는 파트의 EOSID · 솔리드 ELFORM −1 · −2 → 2, 셸 16 → −16(적분 차수를 지킨다. 셸 초기 응력이 면 안 한 점이면 16 그대로).
    무엇을 고쳤는지는 `target_detail.rewrites` 에 있다.
  - 옵션이 붙은 `*PART` — starter 는 `_INERTIA` 나 `_REPOSITION` · `_CONTACT` · `_PRINT` 를 이 차례로 붙인 이름과 `_AVERAGED` 만 읽는다(그 밖은 오류 178). 차례가 다르면 이름만 고치고, `_ATTACHMENT_NODES` ·
    `_FIELD` · `_INERTIA_REPOSITION` 은 그 옵션의 줄을 뗀다. `_INERTIA` 의 질량 · 무게중심 · 관성 · 처음 속도는 그대로 읽히지만, 무게중심이 (0, 0, 0)이면 「적지 않음」 으로 읽어 메시의 질량을 더하고 NODEID 면
    그 절점을 강체 밖의 것으로 더하므로 둘 다 좌표로 적는다. 관성의 축은 CID 만 읽혀 두 벡터로 적은 축은 좌표계 카드로 바꾼다. `*CONSTRAINED_NODAL_RIGID_BODY_INERTIA` 도 같다(두 벡터는 읽힌다).
    `_CONTACT` 의 마찰 · 배율 칸은 읽히지 않아 `approx` 다(두께 OPTT 만 읽힌다).
  - 적층 셸(`*PART_COMPOSITE` 와 `_LONG` · `_CONTACT`) — `_LONG_CONTACT` 는 한 줄에 층 둘인 꼴로 바꾸고 OPTCARD 줄은 뺀다(그대로면 거절당한다). 두께 셸의 적층(`_TSHELL`)은 starter 가 늘 멈추므로(오류 760) 요소가 쓰면
    rc 1 이다. 층 카드의 빈 칸을 0 으로 채운다(빈 TMID 칸 뒤의 층이 rc 0 으로 사라져 네 층 덱이 두 층이 된다). 탄성 재질의 층은 상수가 같고 항복
    응력이 1e20 인 탄소성 사본을 가리킨다 — 적층 섹션이 탄성 재질을 거절한다(오류 658). 원래 탄성 재질은 그대로 남아 다른 파트가 쓴다.
  - 섹션에 적은 층마다의 재질 각(ICOMP 1 — 2026-12-26, starter 가 읽은 각을 재 봄) — 두께 셸의 각은 읽히지만 LONG 카드에서는 한 줄에서 넷만 세어 다섯째 층부터 딴 각이 되고 섹션을 겹쳐 적었으면 멈추므로(오류 178) 표준 폭으로
    적는다. 셸(`*SECTION_SHELL`)의 각은 읽히지 않아 모든 층의 각이 0 이 된다 — 방향이 있는 재질이면 섹션을 `dropped` 로 말한다. `*PART_COMPOSITE` 로 적은 각은 읽힌다.
  - 점탄성(`*MAT_GENERAL_VISCOELASTIC`) — `*MAT_HYPERELASTIC_RUBBER`(N 0)로 바꿔 적는다. 그대로면 전단이 15 ~ 30 % 뻣뻣하고 부피 강성이 두 배로 풀린다. 바꾼 꼴은
    한 요소 전단에서 외력 일이 손식과 0.03 % 안에서 맞았다. 부피 이완(Ki) · 이완 곡선이 있거나 셸이 쓰면(바꾼 식이 셸을 받지 않는다) 카드를 그대로 두고 `dropped` 로 말한다.
  - 벌점 접촉의 강성 — LS-DYNA 의 기본은 맞닿는 두 쪽의 작은 값인데 OpenRadioss 로는 평균이 된다(그렇게 말한다). 다른 파트보다 터무니없이 단단한 재질(대개 단위가 다른
    바닥)이 있으면 평균으로는 닿자마자 발산하므로 SOFT 를 1 로 적어 작은 값이 되게 하고 어느 재질인지 말한다.
  - 깨지는 접착은 깨지지 않는 묶음으로 적는다(사용자 결정 2026-12-22 — `approx`, 까닭에 「깨지지 않는다」) — 접촉의 `TIEBREAK` 는 `*CONTACT_TIED_SURFACE_TO_SURFACE_OFFSET`(절점 꼴은
    `*CONTACT_TIED_NODES_TO_SURFACE_OFFSET`)로, `*CONSTRAINED_TIED_NODES_FAILURE` 는 `*CONSTRAINED_NODE_SET` 의 DOF 7 로. 그대로 두면 앞엣것은 묶임이 rc 0 으로 사라지고
    뒤엣것은 거절당한다. 처음에 맞닿은 절점만 묶이고, 떨어진 뒤의 접촉과 묶이지 않은 절점의 접촉은 없다.
    붙은 두 쪽을 한 칸에 적는 `…_SINGLE_SURFACE_TIEBREAK` · `…_GENERAL_TIEBREAK` 는 묶음으로 옮길 수 없어(대상의 묶음은 두 쪽을 갈라 받는다) 보통 접촉으로 남기고 `dropped` 로 말한다.
  - 두 면을 묶는 접촉(`*CONTACT_TIED_SURFACE_TO_SURFACE` 와 그 갈래 · 위의 `TIEBREAK`)은 SFSAT·SAST + SFSBT·SBST 가 음수면 starter 가 닿은 뒤에 묶는 접촉(`/INTER/TYPE10`)으로 읽어, 떨어진 채로 묶은 두 쪽이
    발산하거나 묶이지 않는다. LS-DYNA 는 두께를 적으면 두 배율을 쓰지 않으므로 0 으로 고쳐 적어 처음부터 묶는 `/INTER/TYPE2` 로 읽히게 하고, 강성 배율(SFSA · SFSB — `/INTER/TYPE2` 가 쓰지 않는다)을 1.2 로 적어 묶는 거리를
    LS-DYNA 의 0.6 × 두께의 합에 맞춘다(2026-12-28). 두께가 양수인데 카드의 배율로 셈한 거리가 그보다 짧을 때도 같다. 고친 것은 `target_detail.rewrites` 에 있고, 두께로 묶는 거리가 정해지는 덱에서는 그 거리를 보고에 적는다.
  - 묶는 접촉의 이름(2026-12-28 — starter 와 engine 으로 재 봄) — `*CONTACT_TIED_SURFACE_TO_SURFACE_FAILURE` 와 `*CONTACT_TIED_SHELL_EDGE_TO_SOLID` 는 starter 가 거절하므로 `*CONTACT_TIED_SURFACE_TO_SURFACE` 와
    `*CONTACT_TIED_SHELL_EDGE_TO_SURFACE` 로 적는다. 앞엣것의 깨지는 응력(FS · FD)은 옮기지 못해 `dropped` 로 말한다(깨지지 않는 묶음이 된다). `*CONTACT_SPOTWELD` 와 그 갈래는 그대로 읽히므로 남긴다(전엔 뺐다).
  - 세트와 그것을 가리키는 카드(2026-12-23) — 세트는 꼴마다 정한다. starter 가 읽는 꼴(`_ADD` · `_GENERAL` · `_COLUMN` · `_INTERSECT` …)은 그대로 두고, 못 읽거나 다르게 읽는
    꼴(`*SET_PART_LIST_GENERATE` · 쉼표로 적은 세트 …)은 푼 목록으로 적는다. 풀지 못한 세트는 빼고, 그것을 가리키는 카드도 같이 뺀다(둘 다 `dropped`). 덱에 없는 세트 ·
    파트 · 절점 · 곡선 · 좌표계 · 상자를 가리키는 카드와, 강체가 아닌 파트를 가리키는 강체 카드도 같다 — 그대로면 초기 속도와 벽은 rc 0 으로 **모델 전체**에 걸리고, 강제 운동과 절점 강체는 말없이
    사라지거나 starter 가 멈춘다. 절점이나 파트가 하나도 덱에 없는 세트도 없는 세트와 같다(2026-12-26 — 그대로면 `*LOAD_NODE_SET` 은 오류 3026 으로 멈추고 나머지는 말없이 아무 데도 걸리지 않는다). 뺄 것을 가리키는
    칸(접촉의 꼴 6 · 벽과 초기 속도의 둘째 칸)은 그런 세트여도 카드를 둔다. 한 블록에 여럿이면 그 줄(강체 · 하중 하나)만 뺀다. `*CONSTRAINED_INTERPOLATION` 의 INID 는 ITYP 1 이면 절점 세트로 본다. 같은 번호를 두 번 정의한 세트 · 절점 강체 · 벽은 둘 다 `dropped` 로 말하고 글자는 남긴다
    (starter 가 멈춘다). 그 밖의 카드는 앞의 것만 남긴다(§54.1). 같은 번호의 `_COLLECT` 세트는 한 세트다 — 이름이 글자까지 같으면 그대로 두고(starter 가 합친다), 이름이 다르거나
    세그먼트 세트면 starter 가 하나만 읽으므로 푼 목록 하나로 적는다. `_GENERAL` 의 옵션 이름(`NODE` · `PART` …)은 칸의 왼쪽 끝에 대문자로 적는다(그대로면 오류 1906).
  - 출력 요청(`*DATABASE_*`)은 모두 `ignored` 이고, starter 가 읽는 것(`_GLSTAT` … · `_HISTORY_NODE` · `_SOLID` · `_SHELL` · `_BEAM` 과 그 `_ID` · `_CROSS_SECTION_SET` · `_PLANE`)은 파일에
    남긴다. 나머지는 빼고 까닭에 「뺐다」 고 적는다. 낸 파일에 없는 절점 · 솔리드를 가리키는 칸은 지운다(그대로면 오류 78 · 69).
    절점 세트로 적은 요청(`_HISTORY_NODE_SET`)은 그 세트에 없는 절점이 있으면 있는 절점만 담은 새 세트를 가리키게 한다. 덱의 세트는 그대로 둔다.
  - 변수(`*PARAMETER` · `_EXPRESSION` · `_LOCAL` · `_MUTABLE` · `_TYPE`) — 값을 풀어 `&이름` · `-&이름` · `<식>` 자리에 적고 정의는 남기지 않는다. 그래서 변수로 적은 번호도 여느 번호처럼
    견주고, 인클루드마다 값이 다른 `_LOCAL` 도 저마다의 값이 된다.
  - 정의가 없는 변수(사용자 결정 2026-12-23) — 덱과 끌어온 파일의 정의를 모두 모아도 없는 이름을 칸이나 `<식>` 에 쓰는 카드는 블록째 빼고 `dropped` 의 까닭에 변수 이름과, 함께 빠진 다른 카드의
    수를 적는다(그대로면 starter 가 말없이 0 으로 읽는다). 대소문자는 가리지 않고, 정의가 쓰임보다 뒤에 있어도 정의다. 정의의 식이 없는 이름을 쓰면 그 정의를 쓰는 카드도 같고, 다른 파일의
    `_LOCAL` 은 보이지 않으므로 없는 것이다. 뺀 곡선 · 세트 · 좌표계를 가리키는 카드는 위의 규칙대로 같이 빠지고, 뺀 재질과 뺀 곡선 · 표를 쓰는 재질은 받지 못하는 재질처럼 탄성으로 대신한다. 요소가 쓰는
    `*PART` · 섹션 카드와 탄성 값을 읽을 수 없는 재질이면 그 카드를 빼서는 파일이 서지 않아 쓰지 않는다(rc 1). `& 이름` 처럼 `&` 뒤를 띄운 칸은 정의가 있어도 변수로 읽히지 않으므로 같은 길로 다룬다.
  - 정의는 있으나 값을 풀지 못한 이름(모르는 함수 · 빈 값 · 칸에 들지 않는 값 · 칸을 넘겨 적은 이름)과, 암호문(`-----BEGIN PGP MESSAGE-----`)이 있어 정의가 있는지 알 수 없는 덱의 이름은 글자를 그대로 두고 그 카드를 `approx` 와
    「확인하지 못했다」 로 말한다(빼지 않는다).
  - `_ID` 가 붙은 하중 · 구속에 ID 줄 하나와 카드 여럿이면 `_ID` 와 그 줄을 떼고 카드만 적는다 — starter 는 ID 줄과 카드가 번갈아 온다고 읽어 카드를 잃는다.
    ID 줄은 벌마다 가려낸다(2026-12-26) — 둘째 벌부터의 제목이 `&` 나 `<` 로 시작해도 글이다. 정의가 없는 변수로 보아 블록을 빼지 않는다.
  - 강체 절점에 건 구속은 그 강체의 절점 모두에, 강제 운동은 그 강체의 `_RIGID` 로 적는다 — 일부 절점에만 건 구속은 rc 0 으로 사라지고 세트에 건 운동은 강체를 움직이지 못한다.
    이완 때만 쓰는 곡선(SIDR 1)의 하중은 뺀다. `*MAT_RIGID` 의 CMO 가 ±2 면 ±1 로 적고, 그래서 구속하는 자리가 달라지면 `dropped` 다.
  - 옮길 수 없는 요소와 못 읽은 절점 줄(PID 없음 · 없는 절점 · 빈 절점 칸 · 수가 아닌 질량 · 겹친 번호의 앞 정의)은 다른 대상처럼 파일에서 뺀다 — 그대로면 starter 가 멈춘다.
    넷째 절점 칸이 비었거나 0 인 삼각 셸은 셋째 절점을 넷째에도 적는다(그대로면 starter 가 죽는다).
  - 카드 폭이 덱과 다른 카드(키워드 끝의 `+`)와 쉼표로 적은 카드는 덱의 폭으로 다시 적는다(쉼표로 적은 마찰표 · 절점 변환 · 적층 파트는 starter 가 rc 0 으로 다른 값을 읽는다 — 2026-12-24). 이름 뒤에 띄어 적은 표지(` +` · ` -` · ` %`)는 그대로 두고, 그런 카드에서 새로 지은 카드에도 같은 표지를 붙인다.
    소문자로 적은 카드 이름은 대문자로 적는다(소문자 표에 딸린 곡선을 starter 가 찾지 못한다 — 오류 781). 카드 줄 끝의 주석은 뗀다(80 칸 안에 있으면 starter 가 수로 읽으려다 멈춘다 — 오류 100104). 새로 짓는 카드의 번호는 덱에서 가장 큰 번호의 다음이고, 그것이 정수의 끝(2147483647)이면 비어 있는 가장 작은 번호다.
    20 칸으로 적은 강제 운동의 VID 는 읽히지 않아 전역 X 로 움직이므로 VID 를 쓰는 카드만 표준 폭으로 적고, 열 칸에 들지 않는 번호가 있으면 뺀다. 간이 고무(181)의 VISCO 가 0 이면 쓰이지 않는 Gi · BETAi 줄을 뺀다(그대로면 점탄성이 켜진다).
  - 고쳐 적지 못해 말만 하는 것 — 181 폼의 PR(읽지 않아 고무 식으로 푼다) · 181 · 183 의 곡선 기울기에 견줘 작은 KM(starter 가 올린다 — 경고 3109) · 37 번 셸의 작은 변형률 정식 ·
    사면체 ELFORM 13 · 60 의 압력 평균 · 이산 보(ELFORM 6)의 SCOOR(±2 만 가려 읽고 나머지는 0 으로 푼다). `*MAT_HILL_3R` 셸은 두께 방향 적분점이 1 이 되어 굽힘 강성이 사라지므로 `dropped` 다(카드는 남는다).
  - 뜻이 사라지는데 고쳐 적지 못하는 것은 카드를 두고 `dropped` 로 말한다 — 묶임이 사라지는 `AUTOMATIC_…_TIED` 접촉, `*CONSTRAINED_INTERPOLATION` 의 종속 절점에 건
    강제 운동(starter 는 rc 0 이지만 모델이 움직이지 않는다), `*ELEMENT_BEAM` 의 끝 풀림(RT · RR — 힌지가 붙은 이음이 된다), 닿으면 용접하는 벽(`FRIC` 2 · 3 — 붙지 않고 튀어 떨어진다),
    LCSS 도 EPS 표도 없는 `*MAT_024` 의 LCSR(속도 효과가 0 이 된다).
  - 다른 좌표계 위에 정의한 좌표계 · 벡터(`*DEFINE_COORDINATE_SYSTEM` 의 CIDL · `*DEFINE_VECTOR` 의 CID)는 점을 전역 좌표로 고쳐 적는다 — starter 는 그 칸을 읽지 않아 하중의 방향이 rc 0 으로 틀어진다.
    바탕 좌표계의 축을 정하지 못하면(덱에 없음 · 절점을 따라 돎 · 서로를 바탕으로 둠) 그 좌표계와 그것을 쓰는 카드를 뺀다.
  - 보 단면(`*SECTION_BEAM` ELFORM 1 · 4) — starter 는 네모의 두 변을 TS1 · TS2 에서만 읽어 1 × 3 보가 rc 0 으로 1 × 1 이 된다. s · t 두께를 그 두 칸에 적고, 양 끝이 다르면 평균을 적는다.
    원형 관은 안지름이 버려져 속이 찬 봉이 되므로 단면값(A · ISS · ITT · J)으로 적은 ELFORM 2 로 바꾼다. 탄성 · 이동 경화 · 강체 밖의 재질은 그 보에 쓸 수 없는 것이 있어 그대로 두고
    `dropped` 다. ELFORM 1 ~ 4 와 이산 보 재질의 6 · 점용접 재질의 9 밖의 보(5 · 7 · 8 · 10 ~ 14)는 starter 가 속성을 만들지 않고 멈춘다(오류 178 · 42 — 하나씩 재 봄, 2026-12-26) — 섹션을 `dropped` 로 말한다.
    사용자 적분 규칙(QR < 0 · CST 2)은 단면적이 0 이 되므로 TS · TT 의 네모로 적고 `dropped` 다. 한 키워드 아래 섹션을 겹쳐 적었어도 묶음마다 고친다(보 · 이산 · 안전띠 · 입자 섹션도).
  - 곡선 · 표 — `*DEFINE_TABLE` 의 값과 곡선은 번호가 아니라 자리로 짝이라, 값마다 `*DEFINE_CURVE` 가 차례로 바로 뒤따르지 않으면(곡선이 모자람 · 사이에 다른 카드가 낌 · 값이 없음) 표를 빼고
    「덱 결함」 으로 말한다(그대로면 starter 가 멈춘다 — 오류 781). `*DEFINE_TABLE_2D` 는 그대로 둔다. 표의 SFA · OFFA 는 값에 셈해 넣고 비운다 — starter 는 그 둘을 함수표에만 걸고 재질의 변형률 속도에는
    걸지 않는다(2026-12-24, 엔진으로 재 봄). 곡선의 SFA · SFO · OFFA · OFFO 도 점에 셈해 넣는다 — 곡선을 다시 짓는 재질(005 · 063 · 224 의 LCF · 스프링 S08)에서 starter 가 그것을 잊어, SFO 0.5 인 063 의 항복이 두 배가 됐다. 값이 하나뿐인 표는 같은 곡선을 더 큰 값에 한 번 더 적는다(그대로면 오류 778). 낸 파일에 없는 곡선이나 표
    (덱에 없음 · `*DEFINE_CURVE_FUNCTION` 이나 `_TABLE_3D` 처럼 옮기지 못하는 꼴 · 정의 없는 변수)를 쓰는 재질은 받지 못하는 재질처럼 탄성으로 대신한다(그대로면 오류 2000).
  - `*LOAD_BODY_PARTS` 가 가리키는 파트 세트가 낸 파일에 없거나 번호가 0 이면 그 카드와 함께 `*LOAD_BODY_X · Y · Z · VECTOR` 도 빼고 까닭을 말한다 — 그대로면 중력이 모델 전체에 걸린다.
  - 회전 하중(`*LOAD_BODY_RX · RY · RZ`) — starter 는 셋 다 받지만 엔진은 늘 전역 Z 축(CID 가 있으면 그 좌표계의 Z 축)으로 돌린다(2026-12-23, 질량 하나로 재 봄). 그래서 `_RX` · `_RY` 와, 좌표계를 `*DEFINE_COORDINATE_VECTOR` 로
    적은 `_RZ` 는 도는 축이 Z 축이고 원점이 회전 중심인 좌표계를 새로 지어 그 위의 `_RZ` 로 적는다(2026-12-26 — 축 · 중심 · 좌표계 아홉 가지가 엔진에서 손식 ω²r 과 0.05 % 안에서 맞았다). 좌표계(CID)와 회전
    중심(XC · YC · ZC)을 함께 준 것은 빼고 말한다 — 중심을 어느 좌표로 적는지 매뉴얼에 없고(Vol_I 33-27) starter 는 읽지 않는다. 절점을 따라 도는 좌표계(FLAG 1 · NID)의 `_RX` · `_RY` 도 뺀다.
    회전 하중이 둘 넘게 함께 걸리면 엔진은 하나씩 따로 더한다. LS-DYNA 의 힘은 각속도 벡터의 ω × (ω × r) 이라(Vol_I 33-28) 두 축의 각속도가 곱해진 항이 빠진다 — 그 카드들은 `approx` 이고 까닭을
    적는다(2026-12-26). 도는 방향이 Z 축인 좌표계 위의 `_RZ` 하나로 합쳐 적으면 같다(엔진으로 재 봄 — 손식과 0.13 % 안).
  - 스프링 방향(`*DEFINE_SD_ORIENTATION`)은 IOP 2(두 절점의 방향)와, IOP 0 가운데 전역 X 축에 수직인 벡터나 +X 방향만 남긴다 — 비스듬한 벡터는 starter 가 rc 0 으로 다른 방향에 놓고 IOP 1 · 3 은 읽지
    않는다. 뺀 방향을 쓰던 스프링은 두 절점을 잇는 방향이 되므로 `dropped` 로 말한다.
  - 절점을 옮기는 `*NODE_TRANSFORM` 과 `*DEFINE_TRANSFORMATION` 은 그대로 둔다. starter 가 건너뛰는 `MATRIX` 와 다르게 읽는 `ROTATE3NA`(N3 가 N1 이 아닐 때) · `TRANSL2ND`(거리 0)를 쓰는 변환은 그것을 쓰는
    카드와 함께 뺀다. `POINT` 두 개로 축을 준 `ROTATE` 는 축을 바로 적은 꼴로 고친다(2026-12-24) — LS-DYNA 는 점을 앞의 변환까지 따라간 자리에 두는데 starter 는 적힌 자리를 쓴다. 앞의 변환이 절점으로 정한
    것(`ROTATE3NA` · `TRANSL2ND` · `POS6N` · `POS6P`)이라 자리를 셈하지 못하면 그 변환을 뺀다. 남긴 변환이 있으면 벽 · 초기 속도의 상자(BOXID)는 옮기기 앞의 좌표로 풀 수 없어 그 카드를 뺀다.
  - 두 절점의 점용접(`*CONSTRAINED_SPOTWELD` 와 `_ID` · `_FILTERED_FORCE`)은 절점 둘의 세트와 `*CONSTRAINED_GENERALIZED_WELD_SPOT` 으로 바꿔 적는다(2026-12-26) — starter 가 바꾸는 꼴은 단위에서 어림한 강성의 스프링이라
    `*CONTROL_UNITS` 가 없으면 멈추고, 있어도 무르게 늘어져 200 N 에 끊어질 용접이 0.50 ms 가 아니라 0.69 ms 에 끊어졌다. 바꾼 꼴은 0.50 ms 다(엔진으로 재 봄 — 당김 · 전단). 끊는 시각(TF) · 소성 변형률(EP) · 2 가 아닌
    지수(N · M) · 온도 곡선으로 준 세기(음수) · 힘을 시간으로 고르는 조건은 읽히지 않아 `approx` 로 말한다. 강체나 다른 용접에도 든 절점의 용접은 빼고 `dropped` 로 말한다(starter 는 경고 1026 만 내고 걸지 않는다).
  - 점용접(`*CONSTRAINED_GENERALIZED_WELD_SPOT`)은 힘(SN · SS)으로 끊어지는 강체로 읽힌다. SN · SS · N · M 의 빈 칸은 0 으로 적는다(2026-12-26) — 비워 두면 starter 가 앞에서 읽은 값을 물려받아 빈 SS 가 SN 이 되고, 둘 다 비면
    용접이 처음부터 없다. 요소를 지우는 시각(`*DEFINE_ELEMENT_DEATH_SOLID` · `_SHELL` 과 그 `_SET`)은 그대로 읽힌다. 읽지 않는 칸(TFAIL · EPSF · 상자 …)은
    `approx` 로 말한다. `*BOUNDARY_PRESCRIBED_MOTION_RIGID_LOCAL` 은 전역 축의 방향으로 읽히므로 뺀다.
  - 점용접이 쥔 절점도 강체의 절점이다(2026-12-26) — 그런 절점이 하나라도 든 세트의 구속은 rc 0 으로 세트째 사라지고(고정한 판이 날아간다 — 엔진으로 재 봄), 강제 운동은 세트의 나머지 절점을 세워 둔다. 그래서 구속은 나머지
    절점의 세트와 용접 절점의 `*BOUNDARY_SPC_NODE` 로, 강제 운동은 `*BOUNDARY_PRESCRIBED_MOTION_NODE` 로 갈라 적는다(`*NODE` 의 TC · RC 도 같다). 전단(SS)으로 끊어지는 용접의 구속은 그 용접의 절점 모두에 건다(`approx`) —
    절점에 걸면 starter 가 당기는 힘까지 전단으로 세어 SS 에서 끊는다. 구속은 용접이 끊어지면 함께 풀린다. 절점마다 초기 속도가 다른 용접과 강체는 마지막에 적은 속도 하나를 통째로 받고(`approx`), 고른 파트에만 건 중력
    (`*LOAD_BODY_PARTS`)은 그 파트의 용접 절점에 걸리지 않는다(`dropped`. 파트를 모두 고른 것이면 그 카드를 빼서 모두에 건다).
  - 벽(`*RIGIDWALL_*`)은 강체와 점용접의 절점을 붙들지 않는다(2026-12-26) — starter 가 그 절점을 벽에서 빼(메시지 446), 모든 절점에 거는 벽(NSID 0)은 강체의 무게중심이 이를 때에야 서고 세트에 거는 벽은 지나간다(강체 정육면체와
    용접한 판을 떨어뜨려 재 봄). 카드는 그대로 두고 `dropped` 로 말한다. LS-DYNA 도 강체의 절점은 움직이지 않는 평면 벽에서, `*CONTROL_CONTACT` 의 RWPNAL 이 0 이 아닐 때만 본다(Vol_I 40-1). 그래서 LS-DYNA 에서도 지나가는 벽은
    말하지 않고, LS-DYNA 에서는 지나가는데 여기서는 무게중심에서 서는 벽은 `approx` 다. 묶는 접촉(`*CONTACT_TIED_*`)의 종속(SURFA) 쪽 절점도 묶인 것은 벽에서 빠진다(2026-12-26 부터 `approx` 로 말한다 — 전엔 `exact` 였다.
    두께 2 의 판을 종속 쪽으로 묶어 벽에 떨어뜨리면 판이 통째로 지나가고, 주 쪽으로 묶으면 선다 — 엔진으로 재 봄).
  - 세트의 번호 칸에 번호가 아닌 글(`abc` · `3x`)이 있으면 그 세트와 그 세트에 건 카드를 빼고 덱 결함으로 말한다(네 대상 모두 · 2026-12-26 — 전엔 그 칸을 버리거나 앞의 숫자만 읽고 `exact` 라 했다. starter 는 글이면
    오류 100103 으로 멈추고 `3x` 는 말없이 3 으로 읽는다). 덱에 없는 절점 · 파트 · 요소가 섞인 세트는 몇 개가 빠지는지 `approx` 로 말하고(starter 의 경고 1902), 없는 절점을 쓰는 세그먼트는 빼고 적는다(그대로면 오류 1903).
    `LONG`(20 칸) 카드와 `_GENERAL` 세트의 멤버 줄(옵션마다 번호인 칸만)도 같다. 솔리드 세트에 든 두께 셸과 보 세트에 든 안전띠는 있는 요소로 센다.
  - `_GENERAL` 세트의 `BOX` · `BOX_SHELL` 줄이 덱에 없는 상자를 가리키면 그 번호를 `approx` 로 말하고, 그런 줄뿐이면 세트와 그 세트에 건 카드를 뺀다(2026-12-28 — 전엔 `exact` 라 했다. starter 는 말없이
    넘어간다). 옮기지 않는 꼴(`*DEFINE_BOX_LOCAL`)의 상자를 쓰는 줄과, 세그먼트 세트의 `SHELL` 줄에 적은 없는 셸도 말한다. 없는 상자를 빼는 줄(`DBOX`)은 하는 일이 없으므로 말하지 않는다.
  - 솔리드 · 보 · 이산 요소 세트의 `_GENERAL` 은 starter 가 읽지 못하므로, `ALL` · `ELEM` · `PART` 와 그것을 빼는 줄(`DELEM` · `DPART`)로 적은 세트는 푼 목록으로 적는다(2026-12-28 — 전엔 세트와, 그 세트로 거는
    `*DEFINE_ELEMENT_DEATH_SOLID_SET` 을 뺐다). 셸 세트에서 뺀 뒤에 다시 더하는 꼴도 같다. 상자 · 다른 세트 · ALE 격자로 고르는 줄이 있거나 두께 셸 · 안전띠가 걸리면 풀지 않고 뺀다. 적은 요소는 그 세트의 종류에서 찾는다.
  - `_ID` 카드에 ID 줄을 하나만 적고 카드를 이어 적은 블록에서, 정의가 없는 `&변수` 하나뿐인 카드도 카드로 읽는다(2026-12-26 — 전엔 제목으로 보아 그 하중을 말없이 뺐다).
  - 벌마다 온 ID 줄은 번호만 있거나 제목이 숫자 하나(`2  200`)여도 ID 줄로 읽는다(네 대상 모두 · 2026-12-28 — 전엔 카드로 읽어 「세트 2 이 덱에 없다」 며 하중을 뺐다). `*LOAD_SEGMENT_SET_ID` · `*LOAD_SHELL_*_ID` ·
    `*CONSTRAINED_NODE_SET_ID` 는 두 칸으로도 카드가 되므로, 그 번호의 세트와 곡선이 덱에 있으면 카드로 읽는다. 어느 쪽인지 가를 수 없는 줄은 읽은 쪽을 `approx` 로 말한다. Abaqus · ANSYS 는 이 카드들과 구속 · 강제 운동 · 묶음의
    둘째 벌부터도 옮긴다(전엔 첫 벌만 옮기고 나머지를 뺐다).
  - 절점마다 적은 초기 속도(`*INITIAL_VELOCITY_NODE`)는 LS-DYNA 에서 늘 이기는데(Vol_I 28-123 비고 2), starter 는 카드의 차례와 상관없이 세트로 준 속도로 그것을 덮는다. 그 절점을 세트 카드의 NSIDEX 에
    넣어 적은 속도를 지킨다(2026-12-26). 뒤 세트에 0 을 주어 앞의 속도를 지우는 카드도 starter 가 읽지 않아, VX 에 `1.0E-20` 을 적는다. 이 전 판은 둘 다 앞의 속도로 움직이는데 `exact` 라 했다(셸 두 장을
    엔진으로 풀어 잰 값 — 500 mm/s 를 준 판이 1000 mm/s 로, 0 을 준 판도 1000 mm/s 로 갔다).
  - 보의 옵션 카드 가운데 방향 벡터(`_ORIENTATION`)는 읽힌다. 단면 치수(`_THICKNESS` · `_SECTION`) · 용접이 잇는 파트(`_PID`) · 축의 옮김(`_OFFSET`)은 읽히지 않는다 — 요소는 남기고, 0 이 아닌 값을 적은 보의
    수를 `approx` 로 말한다. 그런 보의 섹션에 단면 치수가 0 이면 starter 가 멈추므로(오류 2092) 섹션을 `dropped` 로 말한다. starter 가 이름을 모르는 겹친 옵션(`_OFFSET_ORIENTATION` · 옵션 셋에 `_ORIENTATION`)과
    `_WARPAGE` · `_SCALAR` · `_ELBOW` 는 요소째 뺀다.
  - 마찰표(`*DEFINE_FRICTION`)는 그것을 쓰는 접촉(FS −2) 하나에만 걸린다 — starter 는 나머지 접촉의 −2 를 마찰계수로 읽어 마찰을 말없이 없앤다(2026-12-24, 미끄러지는 상자로 재 봄). 그래서 뒤의 접촉에는 표의
    기본값(FS_D · FD_D · DC_D)을 적고 파트 짝마다의 마찰을 잃는다고 `dropped` 로 말한다. 짝이 없는 표는 값을 접촉에 적으면 같은 것이라 잃는 것이 없다. 없는 파트를 쓰는 짝은 그 줄만 뺀다. 파트마다의 마찰(FS −1)과
    압력 · 속도의 표(FS 2)는 읽히지 않아 마찰 없이 적고 말한다.
  - 입자(`*ELEMENT_SPH` · `*SECTION_SPH`)는 남긴다(2026-12-24, 붙박이 판에 부딪히는 입자 덩이로 재 봄). starter 는 절점 · 파트 · 질량만 읽으므로 부피로 적은 질량(음수 · `_VOLUME`)은 재질의 밀도를 곱해 적고(그대로면
    입자마다 질량이 1 이다. 밀도를 읽지 못하면 그 입자를 빼고 어느 재질인지 말한다), `NEND` 로 줄인 입자는 하나씩 적는다. 다듬기 길이의 계수와 위아래 한계(CSLH · HMIN · HMAX) · 시각(START · DEATH) · 커널(SPHKERN)은 읽히지 않아 `approx` 로 말한다. 입자에 쓰면 starter 가
    멈추는 재질(`*MAT_PIECEWISE_LINEAR_PLASTICITY` · `*MAT_PLASTIC_KINEMATIC` 들)은 받지 못하는 재질처럼 탄성으로 대신한다. 입자 사이의 설정(`*CONTROL_SPH` · `*SECTION_SPH_INTERACTION` 들)은 옮겨지지 않는다.
    다른 요소 없이 입자만 있는 덱도 쓴다(2026-12-26 — 그 전에는 「옮길 수 있는 요소가 없다」 며 쓰지 않았다).
    입자는 `*CONTACT_…_NODES_TO_SURFACE` 의 절점 쪽(SURFA)과 묶음 접촉에서만 닿는다 — 자기 접촉 · 면 대 면 접촉은 입자를 말없이 지나가게 한다(엔진으로 재 봄). 한 쪽이 입자뿐인 접촉은 빼고(그 세트에 덱에 없거나 요소가 없는 파트가 섞여 있어도 같다 — 그대로면 오류 760), 섞여 있는 접촉은 두고, 둘 다 그렇게 말한다.
  - `*MAT_ADD_EROSION` 의 제외 번호(EXCL)는 읽히지 않는다 — 그대로면 그 번호가 파손값이 되므로(EXCL 1234 면 1234 MPa 에서 깨진다 — 재 봄) 그 번호를 적은 칸을 비우고, 그때 0 으로 적은 MNPRES 는 아주 작은 음수로 적는다. 곡선으로 준
    SIGP1(음수)은 곡선 번호가 응력으로 읽히므로 빼고 `dropped` 로 말한다. 읽히지 않는 조건(LCFLD · ENGCRT)도 `dropped` 다. 적분점이 여럿인 솔리드는 NUMFIP 과 상관없이 부피의 절반이 깨져야 지워진다.
    손상 모형(IDAM)을 함께 쓰는 카드는 /FAIL/TAB2 · /FAIL/INIEVO 로 읽히고, NCS 가 1 이하면 카드 1 · 2 의 파손값은 하나도 읽히지 않아 `dropped` 로 말한다(2026-12-24, starter 안쪽 값으로 재 봄).
    덱에 없는 것을 가리키면 「덱 결함」 이다(2026-12-26, 재 봄) — MID 가 없으면 카드를 빼고, 곡선 칸(SIGVM · MXEPS · LCREGD · LCEPS12 · LCEPS13 · LCEPSMX · ECRIT · FADEXP · LCSRS)이면 그 칸을 비운다. 둘 다 그대로 두면 starter 가
    말없이 지나친다. 손상 모형의 LCSDG · P1 · Q1 은 곡선이 없으면 starter 가 멈추므로(오류 3000 · 2088 · 2089) 카드를 뺀다. `*MAT_ADD_THERMAL_EXPANSION` 의 파트가 덱에 없을 때도 카드를 뺀다.
  - 재질 · 섹션 · `*PART` 카드가 덱에 아예 없으면 파일은 쓰되 `dropped` 와 `target_detail.parts_without_material` · `parts_without_section` 으로 말한다 — starter 는
    그 파일에서 멈춘다.

**풀지 못하는 해석**(사용자 결정 2026-12-22) — 「메시 · 재질 · 구속 · 접촉은 쓰고 해석 설정과 끝 시각은 뺀다. 파일 머리와 보고 맨 앞에 「이 대상은 이 해석 종류를 풀지
못한다. 모델만 옮겼다」 를 적고 종료 코드는 3 이다.」 그대로 두면 끝 시각 1 초짜리 준정적 덱이 명시 해석으로 저절로 돈다.

| `analysis.type` | 덱이 말하는 자리 | OpenRadioss | ANSYS | Abaqus |
|---|---|---|---|---|
| `none` | `*CONTROL_TERMINATION` 이 없거나 끝 시각이 0(조각 덱) | — | — | — |
| `explicit` | `*CONTROL_IMPLICIT_GENERAL` 이 없거나 IMFLAG 0 | 푼다 | 모델만 | 푼다 |
| `implicit static` · `implicit dynamic` | IMFLAG 1 · `*CONTROL_IMPLICIT_DYNAMICS` 의 IMASS 가 0 이 아니면 동적 | 모델만 | 푼다 | 푼다 |
| `eigenvalue` | IMFLAG 1 이고 `*CONTROL_IMPLICIT_EIGENVALUE` 의 NEIG 가 양수(끝 시각 0 이어도) | 모델만 | 푼다 | 푼다 |
| `thermal` | `*CONTROL_SOLUTION` 의 SOLN 1 | 모델만 | 푼다 | 푼다 |
| `explicit-implicit mixed` | IMFLAG 2 · 4 · 5 · 6 · 곡선 · 읽지 못한 IMFLAG 나 NEIG(`&변수`) | 모델만 | 모델만 | 모델만 |

- 보고의 첫 칸 `analysis` 가 종류(`type`) · 모델만 옮겼나(`model_only`) · 그 말(`note`)이다. 파일 머리의 첫 줄은 같은 말의 영문(`MODEL ONLY - …` — 머리는 ASCII 다)이고, Gmsh 는
  솔버가 아니라 말하지 않는다. IMFLAG 나 NEIG 가 `&변수` 라 종류를 모르는 덱은 「해석 종류를 정하는 칸(IMFLAG &imf)을 읽지 못했다. 모델만 옮겼다」 로 말한다.
- OpenRadioss 에서는 `*CONTROL_TERMINATION` 과 `*CONTROL_TIMESTEP` 을 뺀다. 하중 · 감쇠 · 출력 요청은 모델과 함께 남는다. 끝 시각이 없으면 starter 가 짓는 engine 파일에 `/RUN` 이
  없어 engine 이 멈추므로(재 봄) 끝 시각을 스스로 적어야 돈다.
- 「푼다」 는 그 솔버가 그 종류를 풀 수 있다는 뜻이다 — Abaqus · ANSYS 로 가는 해석 설정은 54.8 이다. 열 해석의 설정은 옮기지 않는다(`dropped`).

**못 옮기는 재질**(사용자 결정 2026-12-22) — 「그 카드의 밀도 · E · 푸아송비로 탄성 재질을 넣고 못 옮김으로 보고한다. 유리는 같은 자리 절점을 합쳐 이어진 메시로
낸다(푸아송비 0.25). 흐르는 파트는 메시만 남기고, 재질 없는 파트에서 멈추는 OpenRadioss 에서는 파트째 뺀다. 값을 읽을 수 없으면 쓰지 않는다.」

- 대신 넣기 — OpenRadioss 는 같은 번호 · 같은 제목의 `*MAT_ELASTIC` 을 그 자리에 넣고 넣은 값을 `target_detail.elastic_substitutes` 에 적는다. Abaqus · ANSYS 는 그 값의
  `*ELASTIC` · `MP` 를 쓰고 `target_detail.materials[].as` 에 `substitute_elastic` 이라 적는다. 원래 카드는 어느 쪽이든 `dropped` 다(Gmsh 에는 재질이 없다). 세 값이 어느 칸에 있는지는 재질마다의 표(`src/export/rules/materials.inc` — Vol_II 줄 번호가 출처)로 읽고, 표에
  없는 재질 · 곡선으로 준 값 · E 가 없는 재질(`*MAT_ANISOTROPIC_ELASTIC` …)이면 까닭과 함께 rc 1 이다(ANSYS 의 시험 곡선 고무 · 폼은 다음 줄). 거절당하는 솔리드 섹션(PERI · EFG · SPG)은 여느
  솔리드(ELFORM 1)로 바꾼다.
- OpenRadioss 의 starter 가 받는 재질은 못 옮기는 재질이 아니다 — 카드를 그대로 두고 `approx` 로 「/MAT/LAWnn 으로 읽힌다 — 칸마다는 재지 않았다」 고 말한다(073 · 177 · 183 은 칸마다 재어 읽지 않는 칸을 댄다). 아래 표는 재질마다 LS-DYNA 가
  쓸 수 있다고 적은 요소의 작은 덱을 starter 에 넣어 오류가 없고 그 법칙이 파트에 붙는 것을 확인한 것이다(2026-12-23). starter 가 모르거나 늘 멈추는 것은 못 옮기는 재질로 둔다
  (`*MAT_082` · `*MAT_120` · `*MAT_S07` · `_S13` · `_S14` 와 `_STOCHASTIC` 같은 옵션이 붙은 이름).

  | 붙는 법칙 | 재질 |
  |---|---|
  | 소성 — LAW2 · 36 · 44 · 66 · 109 · 121 | 012 · 018 · 019 · 024_LOG_INTERPOLATION · 081 · 098 · 099 · 105 · 123 · 124 · 224(LCSS 를 준 081 · 105 · 123 은 LAW36, 아니면 44. 손상은 빠진다) |
  | 고무 · 점탄성 — LAW40 · 42 · 62 · 88 | 007 · 061 · 091 · 177 · 183 |
  | 폼 · 벌집 · 콘크리트 — LAW21 · 50 · 76 · 90 · 115 · 126 | 005 · 026 · 073 · 083 · 111 · 126 · 154 · 187 |
  | 복합재 · 직물 · 유리 · 형상 기억 — LAW19 · 27 · 58 · 71 · 125 · 127 | 030 · 032 · 034 · 054 · 055 · 058 |
  | 접착 · 점용접 — LAW59 · 116 · 120 · 169 · 보는 /PROP/TYPE13 | 100(`_DAMAGE-FAILURE` 까지) · 169 · 240 · 252 |
  | 스프링 · 이산 보 · 안전띠 · 근육 · 유체 — LAW6 · 108 · 113 · 114 · /PROP/TYPE46 | S01 ~ S06 · S08 · S15 · 066 · 067 · 068 · 071 · 074 · 119 · 121 · 196 · B01 · 156 · 001_FLUID |

  받는 재질이라도 starter 가 멈추는 쓰임이면 받지 않는 재질처럼 탄성으로 대신하고, 바꿀 값이 없으면 까닭과 함께 rc 1 이다 — 적층이 아닌 셸의 054 · 055, 두께 셸의 032 · 037 · 054 · 058 · 122, 셸의 077_H,
  보의 027 · 124, 사면체의 100 · 169, ELFORM 9 가 아닌 보의 100, 곡선 없는 037 · 122, 파손 곡선 없는 224, 완화 곡선으로 점성을 준 073, 압력을 점이나 양수 변형률의 곡선으로 준 005, 네 절점 안전띠,
  시험 곡선(LCID)을 준 177, 이축 · 순수 전단 시험(DATA 2 · 3)이나 온도 곡선(N −1)으로 준 077_O, THERML 이 있는 077_H(상수 칸이 곡선 번호다 — Abaqus · ANSYS 도 받지 않는다), 표(TBID) 없이 상수로 적은 083, 긴 시간의 전단 계수(GI)가 없는 061, 힘 곡선을 속도마다의 표로 준 이산 스프링 S04 · S06.
  받는 재질의 빈 칸은 0 으로 적는다(2026-12-24 · 탄성과 강체는 그대로) — LS-DYNA 는 빈 칸을 0 으로 읽지만 starter 는 재질에 따라 정해지지 않은 값을 읽는다. 177 의 항이 돌릴 때마다 달라지고,
  077 의 C01 이 비면 강성이 천 배가 된다. 0 이면 뜻이 달라지는 칸에는 LS-DYNA 가 그때 쓰는 값을 적고 말한다 — 098 · 099 의 EPSO 1.0, 105 의 S(항복 응력의 1/200) · DC 0.5 와 EPSD
  1.0e-10(0 이면 starter 가 손상을 통째로 만들지 않는다), S15 의 L0 1.0, 224 의 BETA 1.0. 124 의 속도 배율 곡선(LCSRC · LCSRT)을
  한쪽만 적으면 빈 쪽에 값이 1 인 곡선을 물린다(그대로면 오류 126). 매뉴얼에 기본값이 없는데 비면 starter 가 멈추는 칸(밀도 · 탄성 계수 · 항복 · 꼭 있어야 하는 곡선)은 채우지 않는다 —
  카드를 남기고 어느 칸 때문에 어느 오류로 멈추는지 「덱 결함」 으로 말한다(`dropped`). 곡선 번호의 칸에 음수를 적은 것도 같다(2026-12-26, 재 봄 — 오류 109999 · 200042) — 음수에 뜻이 없는 027 의 LCID · 024 · 081 · 123 의
  LCSS · 081 의 LCSR · 019 의 LC2 ~ LC4 · 063 의 LCID · 181 · 183 의 LC/TBID · LCUNLD · 224 의 LCK1 · S04 의 LCD · LCR · S05 의 LCDR 다. 024 의 LCSR 처럼 음수에 뜻이 있는 칸은 말하지 않는다.
  시험 곡선으로 준 고무(027 의 LCID · 077 의 N > 0)는 starter 도 곡선에 상수를 맞춘다(/MAT/LAW69 — LS-DYNA 가 맞춘 값과 같지 않고, 어긋남은 starter 의 .out 에 있다). 2026-12-24 에 칸마다 재어 이렇게 고친다 —
  027 은 시편 치수(SGL · SW · ST)를 읽지 않으므로 치수로 나눈 새 곡선을 물린다(그대로면 단면적 6 인 시편의 힘 곡선이 여섯 배 단단한 고무가 된다). 077 · 181 · 183 의 치수가 0 이면 1 을 적는다(181 · 183 은 강성이
  수가 아닌 값이 되는데 오류가 없고, 077 은 멈추거나 돌아오지 않는다). 077_O 의 항이 다섯을 넘으면 N 5 로 줄인다(여섯부터 어긋남이 200 ~ 700 % 다). PR 이 음수인 077 은 양수로 적고 둘째 줄(TBHYS · LCBI · LCPL · WBI ·
  WPL · D1 ~ D3)을 빼며, 0 이 아닌 칸이 있으면 `dropped` 다(그대로면 077_H 의 푸아송비가 0.495 로 읽힌다). 읽히지 않아 `dropped` 로 말하는 것 — 077_O 의 점성 항(Gi · BETAi), 077 의 이완 곡선(LCID2), 077_H 의
  Gj · SIGFj · VFLAG, 되돌림 곡선이 없는 181 의 HU · SHAPE 와 181 의 VFLAG.
  점용접 보(ELFORM 9)는 두 가지를 맞춘다 — starter 는 원 단면일 때만 속성을 만들어 네모는 넓이가 같은 원으로 적고(빈 TS2 는 TS1 로 채운다. 빈 채면 지름이 반이 된다), 그 보가 있으면 `*CONTROL_UNITS` 를 찾아
  카드 없이 쓰는 단위 이름(m · sec · kg)을 적는다. 모델의 값은 바뀌지 않는다. 그 섹션을 다른 재질의 파트가 함께 쓰면 starter 가 그 파트의 속성을 만들지 못해(오류 178 · 60 · 225) ELFORM 1 로 적은 사본을 걸어 준다
  (관의 안지름은 옮기지 못해 `dropped`). 안전띠 요소의 SLEN(처음 늘어짐)과 SBRID 는 읽히지 않아 `approx` 다.
- ANSYS 의 시험 곡선 고무(027 · 077 · 181) · 폼(057 · 181 의 0 < PR < 0.49)(사용자 결정 2026-12-23) — 「탄성으로 대신 넣는다 — 응력-변형률 곡선의 처음 기울기나 카드의 값에서 셈한 탄성을
  넣어 파일을 쓰고, 보고에 「못 옮김」 으로 세며 셈한 값과 까닭을 적는다. 큰 변형 거동은 달라지므로 재질은 ANSYS 에서 직접 넣어야 한다.」 셈은 이렇다(근거는 Vol_II).
  - 181 고무 — 시편 치수로 나눈 시험 곡선의 처음 기울기 S 로 G = S/3, 부피 탄성은 KM(선형 부피 탄성 계수)이다. E = 9·KM·G/(3·KM+G), 푸아송비 = (3·KM−2·G)/(2·(3·KM+G)). 속도마다의 표는 가장 느린 곡선이다.
  - 181 폼 — E = S, 푸아송비 = 카드의 PR(KM 은 시간 간격과 접촉에만 쓰인다).
  - 027 · 077 — 상수를 시험 곡선에 맞추는 꼴(027 의 LCID · 077 의 N > 0)만이다. 상수를 카드에 적은 꼴은 제 카드로 옮긴다(54.7). 시편 치수로 나눈 곡선의 처음 기울기 S 로
    단축은 G = S/3, 077_O 의 DATA 2(이축)는 G = S/6, DATA 3(순수 전단)은 G = S/4 다 — 비압축 고무의 작은 변형에서 나오는 비다. 이축 · 평면 곡선(LCBI · LCPL)을 비중과 함께 주면 LCID1 은
    단축이다. 푸아송비 = 카드의 PR(음수면 절댓값), E = 2·G·(1+PR) 이고, 077 의 D1 > 0 이면 PR 대신 부피 탄성 2/D1 로 181 처럼 셈한다. LS-DYNA 는 곡선 전체에 상수를 맞추므로 그 G 는
    여기의 값과 다를 수 있다 — 맞춘 상수는 d3hsp 에 있다.
  - 057 — E = 압축 곡선의 처음 기울기(LS-DYNA 가 음해법에서 E 로 쓰는 값)이고, 그 기울기를 구하지 못하면(온도마다의 표 · 덱에 없는 곡선 · 처음이 평평함) 카드의 E(인장의 탄성 계수)다. 눌러도 옆으로 퍼지지 않아 푸아송비는 0 이다.
  - 셈할 수 없으면(고무의 곡선이 덱에 없음 · 곡선 번호 칸이 정수가 아님 · 기울기 0 이하 · 181 의 KM 0 · 027 · 077 의 PR 이 0 이하이거나 0.5 이상 · 시험 종류를 알 수 없음 · 밀도 0 · 그 칸이
    `&변수`) 추측하지 않고 rc 1 이다. 셈에만 쓴 곡선도 `dropped` 로 말한다.
- 유리 — `*SECTION_SOLID_PERI` · ELFORM 48 · `*MAT_ELASTIC_PERI` 의 파트. 페리다이나믹스는 요소마다 절점이 따로라 그대로 내면 조각조각 떨어진 메시가 된다. 네 대상 모두
  그 파트 안에서만 같은 자리 절점을 작은 번호 하나로 합친다. 문턱은 그 파트의 가장 짧은 변의 0.001 배이고, 한 요소의 두 절점이 겹치게 되는 절점은 합치지 않는다. 세트 ·
  구속이 가리키던 번호도 남은 절점으로 바꾼다. 합친 수와 문턱은 `parts[].joined_nodes` · `join_tolerance` 에 있다.
- 흐르는 파트 — ALE · 오일러 섹션(ELFORM 5 · 6 · 7 · 11 · 12)인 파트. ELFORM 5 는 고체에도 쓰므로 재질이 폭약 · 빈 공간 · 기체 · 유체일 때만 흐르는 것으로
  본다. OpenRadioss 에서는 그 파트의 요소와, 그 파트만 가리키는 접촉까지 빼고 `target_detail.parts_left_out` 에 적는다. 흐르는 파트뿐인 덱은 rc 1 이다.
- 보고의 `parts[].kind` 가 갈래를 말한다(`plain` · `glass` · `flow`).

### 54.5 거절

못 찾은 인클루드 · `*INCLUDE_TRANSFORM` 같은 따라가지 않는 변형 · 폭이 섞인 인클루드 · 절점이나 요소 줄의 `&변수`(리더가 0 으로 읽는다 — OpenRadioss 는 값을 풀지 못했거나 값이 그 칸에 들지 않을 때만) · 정수 상한을 넘는 번호 ·
절점이나 옮길 요소가 없는 덱 · 유한하지 않은 좌표 · 산출이 읽는 파일과 같은 파일 · ANSYS 하중 파일의 자리(`<산출>_loads.inp`)에
이 명령이 쓰지 않은 파일(첫 줄에 표지가 없다)이 있으면 rc 1 이고 산출을 쓰지 않는다. 못 읽은 절점 · 요소 때문에 옮길 것이 없는 덱이면 까닭에 그 수와 첫 줄(파일:줄)을 붙인다. 그 밖의 카드의 `&변수` 는 그 카드만
못 옮김으로 말한다(제목의 `&` 는 변수가 아니다). Abaqus · ANSYS 로 낼 때는 정의가 덱에 있는 변수도 값으로 풀지 않는다 — 뜻이 있는 칸을 읽지 못한 구속 · 하중 · 접촉 카드는 쓰지 않고(배율 7 을
변수로 적은 `*LOAD_NODE_POINT` 가 배율 1 로 나가지 않는다), T1 ~ T4 가운데 하나라도 읽지 못한 셸 섹션은 두께를 모르는 섹션이며, SHRF 를 읽지 못하면 가로 전단을 적지 않는다. 푸는 법을 정하는 칸
(DT0 · IAUTO · DTMIN · DTMAX · GAMMA · BETA · NIP · ELFORM)만 기본값으로 두고 그 값을 말한다.
OpenRadioss 는 값을 풀어 그 자리에 적고(§54.4), 정의가 없는 변수를 쓰는 카드는 `dropped` 로, 정의는 있으나 풀지 못한 카드는 `approx` 로 말한다. 정의가 없는 변수를 요소가 쓰는 `*PART` · 섹션 카드에
적은 덱은 rc 1 이다.

### 54.6 시험 · 확인

- 회귀 `tools/regress/test_export_solver.py`(쓰는 쪽과 따로 짠 리더로 되읽어 요소 꼴마다 부피 · 중간절점 · 법선, 세트 · 표면 이름, 대장 블록 수, 종료 코드, 덱 꼴, 두께,
  gmsh 되읽기) · `tools/regress/test_export_materials.py`(54.7) · `tools/regress/test_export_loads.py`(54.8) · `tools/regress/test_export_openradioss.py`(OpenRadioss 가 다르게 읽는 자리마다 고쳐 적은 글자) · `tools/regress/test_export_examples.py`(확인용 예제의 확인표 — 기대값마다 `.inp` · `.cdb` 를 되읽은 값과 견준다) · 단위 `tests/test_SolverExport.cpp`(규칙 찾기 · 약속 · 규칙표의 출처 · 번호 · 이름 · 면 찾기).
- 말뭉치(2026-12-22) — 894 덱(내용이 다른 것 534) × 세 대상. 죽음 0 · 대장 밖 키워드 0. 542 덱을 옮겼고(Abaqus 는 66 덱이 종료 코드 0), 거절 352 는 절점이 없는
  조각 349 와 못 찾은 인클루드 3 이다. 세 파일을 되읽어 절점 · 연결 · 파트 · 세트가 서로 같고, 파트마다 부피가 `modelmeta` 와 같다.
  내용이 다른 526 덱의 종료 코드(0 · 3 · 1)는 Gmsh 372 · 84 · 70, Abaqus 71 · 367 · 88, ANSYS 71 · 366 · 89(재질까지 옮기는 판 — 대신할 값을 못 읽으면 1 이다, 54.7. 시험 곡선 고무 · 폼 41 덱이 1 에서 3 이 됐다, 54.4), OpenRadioss 0 · 451 · 75 다. Gmsh 의 84 는 메시가 달라진 덱이다(옮기지 못하는
  꼴의 요소 · 바로잡은 중간절점 · 합친 유리 절점 · 겹친 요소 번호 · 요소 없는 파트 · 칸 자리와 띄어쓰기가 다른 절점 줄). 부피가 음수인 요소가 든 덱은 17 이고(그 수를 따로 짠 리더로 셈한 것과 같다) 그 가운데 12 는 Gmsh 로 rc 0 이다. 2026-12-23 에 다시 셌다.
- CalculiX 2.17 — `.inp` 를 읽어 파트 스물넷(쐐기 축퇴 열두 꼴 포함)의 부피와 표면 열다섯의 넓이 · 바깥 법선이 닫힌식과 같고, 육면체 · 쐐기 · 사면체 · 셸 토막의 강체
  모드가 여섯이다. 실제 덱 다섯(솔리드 파트 39)의 부피가 `modelmeta` 와 같다. ccx 에 없는 이름(S3R · STRI65 · SC8R · SC6R)은 시험에서만 바꾸고 재질 · 섹션을
  덧붙였다. C3D5 · B31 은 재지 않았다.
- 크기 — 471 MB 덱(요소 3,375,000) 하나에 8 ~ 11 초 · 최고 메모리 2.2 GB(`info` 와 비슷하다).
- OpenRadioss(2026-12-22 · SIF 안 starter 0809b7b) — 서로 다른 덱 526 을 원본 그대로와 내보낸 뒤로 견줬다. 요소와 `*PART` 가 있는 381 덱 가운데 starter 가 끝까지 읽는
  것이 141 → 305 이고(못 받는 재질을 탄성으로 대신하기 전에는 273), 원본에서 읽히던 것이 못 읽히게 된 덱은 그 가운데 없다. 쓰지 않은 것이 6(흐르는 파트뿐 4 · 재질 값을 못 읽음 1 · 절점이 없는
  조각 1), 남은 70 은 덱에 재질 · 섹션 카드가 없거나(55 — 보고가 미리 말한다) 값이 0 이거나 요소가 뒤집힌 것이다. 통과한 덱의 파트 1134 가운데 1131 의 질량이 `modelmeta` 의 셈과 0.2 % 안에서 같다 — 다른 셋은 요소마다 두께를 적은
  셸로 `modelmeta` 가 섹션 두께를 쓴다(하나는 손셈으로 starter 쪽이 맞음을 봤다). engine 은 하중 곡선 · 강제 운동 · 구속 · 셸 압력 · 묶음 · 점탄성 · 적층의 작은 덱과
  실제 덱 셋을 돌려 봤다. 묶음 스물다섯이 든 휴대폰 낙하 덱은 내부 에너지의 최대가 2107(80.6 µs)로 LS-DYNA 의 2144(80 µs)와 맞고, 고무 위 강체 공 낙하는 4259(0.65 ms)로
  LS-DYNA 의 3946(0.89 ms)보다 이르고 크다(접촉 식이 다르다). 471 MB 덱은 11 초 · 2.2 GB 다.
  검토 고침 뒤 같은 덱을 다시 돌렸다(2026-12-23) — 끝까지 읽는 것이 306 → 320 이고 읽히던 것이 못 읽히게 된 덱은 없다. 남은 56 은 덱에 재질 · 섹션 카드가 없는 42 와 값이
  틀린 14(셸 두께 0 · 밀도와 탄성 계수 0 · 뒤집힌 요소 …)다. 통과한 덱의 파트 1169 가운데 1166 의 질량이 `modelmeta` 와 0.2 % 안에서 같다(다른 셋은 앞에서 센 셋과 같은 파트다).
- 10 절점 사면체 — 매뉴얼 차례 · 옛 convert 차례 · 뒤섞은 차례의 덱을 세 대상으로 내어 중간절점마다 제 변의 가운데에 있음을 좌표로 재고(회귀 I 절), gmsh 가 우리 `.msh` 를
  읽어 제 소스의 차례로 지은 Abaqus `.inp` 의 연결이 우리 `.inp` 와 같음을 봤다(G-3).
- 확인하지 못한 것 — Abaqus · ANSYS 본체.

### 54.7 재질 · 섹션 — Abaqus · ANSYS 의 대응

덱의 카드를 LS-DYNA 의 뜻 그대로 읽어(`src/export/ExportPhysics.cpp`) 두 대상이 제 카드로 적는다. 같은 낱말의 상수라도 식이 다르면 바꿔 적는다. 분류는 카드마다 조건을 본 것이고
아래의 「근사」 는 늘 붙는 것만 적었다.

| LS-DYNA | Abaqus | ANSYS |
|---|---|---|
| `*MAT_ELASTIC` | `*ELASTIC` | EX · PRXY · DENS(`MPTEMP` · `MPDATA` 로 — Mechanical 의 재질 가져오기가 `MP` 를 받지 않는다) |
| `*MAT_RIGID` | `*RIGID BODY` + 새 기준 절점 + `*BOUNDARY`(근사) | 탄성 + 새 파일럿 절점의 다점 구속 + `D`(근사 — 54.8) |
| `*MAT_024`(LCSS 곡선 · 표 · EPS/ES · SIGY/ETAN · C/P · LCSR · FAIL) | `*PLASTIC`(RATE) · `*RATE DEPENDENT` · `*DAMAGE INITIATION` | `TB,PLASTIC,,,,MISO` · `TB,RATE,,,,PERZYNA`. 표는 가장 느린 곡선만, LCSR · FAIL 은 `dropped` |
| `*MAT_003` | BETA 1 `*PLASTIC` · 0 `HARDENING=KINEMATIC` · 그 사이 COMBINED(C = (1−BETA)·Ep). BETA 0 에 C · P 가 있으면 COMBINED(크기 몫 0) + `*RATE DEPENDENT` — KINEMATIC 에는 붙일 수 없다 | MISO · KINH · CHABOCHE + MISO(근사). BETA 0 에 C · P 가 있으면 CHABOCHE + 평평한 MISO + `TB,RATE,,,,PERZYNA` — KINH 와는 짝이 없다 |
| `*MAT_027` | `*HYPERELASTIC, MOONEY-RIVLIN`(부피 식이 달라 근사) | `TB,HYPER,,,2,MOONEY`(같다). LCID 로 상수를 맞추는 꼴은 `dropped` — 곡선의 처음 기울기와 PR 의 탄성(§54.4) |
| `*MAT_077_H` · `077_O` | POLYNOMIAL(C11 · C20 차례를 바꾼다) · OGDEN(μ = MU·ALPHA/2) · 이완은 `MODULI=LONG TERM` + PRONY(근사) | MOONEY 5 · 9 항 · OGDEN(MU 그대로) · 이완은 상수를 t = 0 의 값으로 키워 PRONY(근사). N > 0 으로 상수를 맞추는 꼴은 `dropped` — 곡선의 처음 기울기와 PR(또는 D1)의 탄성(§54.4) |
| `*MAT_181`(PR 0 또는 0.49 이상) | `*HYPERELASTIC, MARLOW` + `*UNIAXIAL TEST DATA` 의 인장 쪽 + `*VOLUMETRIC TEST DATA`(근사) | `dropped` — 곡선의 처음 기울기와 KM 으로 셈한 탄성(§54.4) |
| `*MAT_181`(0 < PR < 0.49 — 폼) | `*HYPERFOAM, TEST DATA INPUT, POISSON=PR` + 시험 곡선 전체(근사) | `dropped` — 곡선의 처음 기울기와 PR 의 탄성(§54.4) |
| `*MAT_057` | 명시 덱 `*LOW DENSITY FOAM` + 압축 곡선 · 인장은 E 의 직선 · TC 는 `TENSION CUTOFF`(근사). 암시 덱 `*HYPERFOAM, TEST DATA INPUT` 에 압축만(근사). HU < 1 · ED · REF 는 `dropped` | `dropped` — 압축 곡선의 처음 기울기(없으면 카드의 E) · 푸아송비 0 의 탄성(§54.4) |
| `*MAT_006` · `*MAT_076`(Gi · BETAi 줄) | `*ELASTIC, MODULI=INSTANTANEOUS` + `*VISCOELASTIC, TIME=PRONY` | 탄성 + `TB,PRONY` |
| `*MAT_017` | `*BRITTLE CRACKING` · `*BRITTLE SHEAR`(근사). 암시 덱은 탄성으로 | 탄성으로 |
| 그 밖의 재질 | 그 카드의 밀도 · E · 푸아송비로 탄성(§54.4 「못 옮기는 재질」) | 같다 |
| `*DEFINE_CURVE` | 배율과 밀기를 먹인 값(가로 = SFA·(값+OFFA))을 재질의 자료 줄로 편다 | 같다. 100 점을 넘으면 솎고 남은 어긋남을 말한다 |
| `*SECTION_SOLID` · `_TSHELL` · `_SHELL` · `*PART_COMPOSITE` | `*SOLID SECTION` · `*COHESIVE SECTION` · `*SHELL SECTION`(COMPOSITE · STACK DIRECTION · OFFSET) · `*TRANSVERSE SHEAR STIFFNESS`(SHRF·G·t) | `SECDATA`(층마다 한 줄) · `SECOFFSET` · `SECCONTROL` |
| `*HOURGLASS` · `*CONTROL_HOURGLASS` | 감차 요소에만 `*SECTION CONTROLS` — IHQ 1 ~ 3 VISCOUS(명시 · 솔리드) · 4 · 5 STIFFNESS · 6 · 7 · 9 ENHANCED(근사) | 자리가 없어 근사(기본 제어) |
| `*EOS_*` | 상태식을 쓰지 않는 재질에 달린 것은 `ignored`. C1 하나가 E · 푸아송비의 부피 탄성과 같으면 `exact`, 그 밖은 `dropped` | 같다 |

- 곡선의 끝 — LS-DYNA 는 재질 곡선을 마지막 기울기로 늘리고 두 대상은 마지막 값에 멈춘다. 늘린 점 하나를 덧붙인다(내려가는 곡선은 응력이 0 이 되기 전까지만 — 근사).
  ANSYS 는 응력이 내려가는 구간에서 멈추므로(Material Reference 4.4) 그런 곡선에는 `TBEO,NEGSLOPE,1` 을 함께 적는다(근사 — 문서로만 맞췄다).
- 속도 — Abaqus 의 기본 속도 보간은 로그라 `STRAIN RATE REGULARIZATION=LINEAR` 를 꼭 적는다(`_LOG_INTERPOLATION` 이나 음수 값의 표면 LOGARITHMIC). 가장 느린 속도 아래는 그 곡선 그대로다.
- 폼 — 하이퍼폼 상수를 우리가 맞추지 않고 시험 자료를 넘겨 Abaqus 가 맞추게 한다. 고원 뒤 급히 굳는 곡선은 세 항으로 최대 13 % 어긋났다(압축만 · 우리 셈) — 맞춘 결과를 .dat 에서 보아야 한다.
  `*LOW DENSITY FOAM` 은 Explicit 의 솔리드만, `*HYPERFOAM` 은 솔리드와 S4R · S3R 만 받는다 — 다른 요소에 걸리면 `dropped` 로 말한다. **폼은 문서로만 맞췄다**(ccx 는 시험 자료를 받지 않는다).
- 곡선을 쓸 수 없으면(덱에 없음 · `*DEFINE_CURVE_FUNCTION` · `_SMOOTH` · `*DEFINE_FUNCTION` 처럼 점으로 적지 않음 · DATTYP 1 · 6 · −2 · 가로축이 줄어듦 · `&변수`) 그 재질은 탄성으로 대신하고 까닭을 적는다. 옮긴 재질이 쓰지 않는 곡선은 `dropped` 다.
- 허니컴(026 · 126) — 카드의 E 와 푸아송비는 다 눌린 뒤의 값이다(Vol_II 2-271 · 2-872). 대신 넣는 탄성에 그 값을 그대로 쓰되 그렇게 말하고, 눌리기 전의 계수(EAAU · EBBU · ECCU)를 까닭에 함께 적는다(2026-12-26) —
  눌리기 전의 허니컴은 훨씬 무르므로 재질을 대상에서 직접 넣는 것이 낫다.
- 균열 재질의 응력이 0 이 되는 벌어짐은 LS-DYNA 에 없는 값(20 걸음에 내린다)이라 2·FS/E × 가장 짧은 변으로 적었다 — **쓰는 사람이 정해야 한다**.
- 셸 — 요소의 두께마다 섹션이 따로다. NIP 1 은 Abaqus 에 적을 수 없어 두 점, 층마다 한 점은 심프슨 세 점(근사). ANSYS 는 늘 심프슨이라 근사다.
- 섹션을 걸지 않는 것 — 두께를 모르는 셸 · 보(단면을 옮기지 않는다) · 흐르는 파트 · 재질 카드가 없는 파트. 모두 `*PART` 의 `dropped` 가 말한다.
- 이산 · 안전띠 요소만 쓰는 재질(`*MAT_SPRING_…` · `*MAT_SEATBELT` …)은 그 요소를 옮기지 않아 재질도 적지 않는다(`dropped`) — 값을 읽지 못해도 멈추지 않는다.
- 한 재질 키워드 아래 쌓인 둘째 재질부터는 읽지 않고 그 MID 를 말한다 — 재질마다 키워드를 따로 적는다.
- 보고의 `target_detail.materials[]`(`mid` · `card` · `as` — elastic · rigid · plastic · rubber · visco · crack · foam · substitute_elastic · none) · `parts_without_material`.

확인(2026-12-22) — 회귀 `tools/regress/test_export_materials.py` 가 적은 상수를 대상의 식으로 셈해 LS-DYNA 의 식과 견주고, 카드의 칸을 하나씩 바꿔 산출도 대장도 그대로인 칸(말없이 버린 칸)이
까닭을 적어 둔 것뿐인지 본다. CalculiX 2.17 로 한 요소를 풀어 손셈과 견준 것은 탄성(솔리드 · 셸 두께)
· 024(LCSS · EPS/ES · ETAN) · 003(BETA 0 · 1 · 0.5) · 027 · 077_H · 077_O 열일곱 가지다 — 탄성 · 소성은 0.5 % 안, 고무는 1.5 % 안이고, 부피가 6 % 변하는 데까지 누르면 부피 식의 차이로
027 이 7.3 %, 077_O 가 5.3 % 어긋난다. ccx 는 모르는 카드를 경고만 하고 rc 0 으로 끝나므로 `WARNING in calinput` 을 실패로 셌다. ccx 가 모르는 카드(`RATE` · `*RATE DEPENDENT` · 손상 ·
`MARLOW` 와 시험 자료 · `MODULI` 를 적은 이완 · `*BRITTLE CRACKING` · `*SECTION CONTROLS` · `*TRANSVERSE SHEAR STIFFNESS` · `SC8R` · `COH3D8` · 층의 각도 · 강체의 `POSITION`)와 **ANSYS 전부는
문서로만 맞췄다** — 두 솔버의 본체로는 아무것도 확인하지 못했다.

말뭉치 526 덱(2026-12-22 · 재질 카드가 있는 덱 376) — 재질이 모두 정확 · 근사로 옮겨진 덱이 Abaqus 293 · ANSYS 231, 탄성으로 대신하거나 못 옮긴 재질이 섞인 덱이 65 · 85, 값을 읽지 못해 쓰지 않은
덱이 18 · 60 이다(그 앞 판은 메시까지라 0). ANSYS 만 못 쓰는 42 덱은 폼 057(24) · 시험 곡선 고무(18)다. 분류의 합은 덱마다 카드 수와 같고, 섹션이나 재질 없이 나간 요소는 모두 보고에 적혀 있다.

### 54.8 구속 · 하중 · 강체 · 묶음 · 접촉 · 해석 설정 — Abaqus · ANSYS 의 대응

카드를 LS-DYNA 의 뜻 그대로 읽어 대상과 무관한 계획으로 풀고(`src/export/ExportLoads.cpp` · `ExportContact.cpp`) 두 대상이 제 카드로 적는다(`AbaqusLoads.cpp` · `AnsysLoads.cpp`). 카드에 적힌
칸 가운데 옮기지 않은 것은 값과 함께 `why` 에 적는다 — 칸을 하나씩 바꿔 산출도 대장도 그대로인 칸이 없는지를 회귀가 본다.

| LS-DYNA | Abaqus | ANSYS |
|---|---|---|
| `*BOUNDARY_SPC_NODE` · `_SET`(`_ID`) · `*NODE` 의 TC/RC | `*BOUNDARY`. 국소 좌표계(CID)는 `*EQUATION` | `.cdb` 의 `D,절점,UX,0`. 국소 좌표계는 `CE` |
| `*BOUNDARY_PRESCRIBED_MOTION_NODE` · `_SET` · `_RIGID`(DOF 1 ~ 3 · 5 ~ 7 · VAD 0 ~ 2 · SF · BIRTH) | `*BOUNDARY, TYPE=VELOCITY` · `ACCELERATION` · `DISPLACEMENT` | 하중 파일의 `D,컴포넌트,VELX` · `ACCX` · `UX` 와 표 |
| `*INITIAL_VELOCITY` · `_NODE` · `_GENERATION` · `_RIGID_BODY` | `*INITIAL CONDITIONS, TYPE=VELOCITY` | 하중 파일의 `IC,컴포넌트,VELX` · `OMGX` |
| `*LOAD_NODE_POINT` · `_SET` · `*LOAD_RIGID_BODY` | `*CLOAD` | 하중 파일의 `F` 와 표 |
| `*LOAD_SEGMENT` · `_SET` · `*LOAD_SHELL_ELEMENT` · `_SET`(`_ID`) | `*DSLOAD, P` | 하중 파일에서 요소의 면에 바로 — 솔리드 `SF`(요소와 절점 묶음 `PRESS<차례>_E` · `_N`), 셸 `SFE`(면 1 = +N 방향 · 2 = −N 방향)와 표 |
| `*LOAD_BODY_X` · `Y` · `Z` · `VECTOR` · `PARTS` | `*DLOAD, GRAV`(방향을 뒤집는다 — LS-DYNA 는 기준틀의 가속이다) | 하중 파일의 `ACEL`(부호 그대로) · `CMACEL` |
| `*MAT_RIGID` 파트 · `*CONSTRAINED_RIGID_BODIES`(`_SET`) | `*RIGID BODY, ELSET=` + 새 기준 절점(근사) | 새 파일럿 절점(TARGE170) + CONTA175 다점 구속(근사) |
| `*CONSTRAINED_NODAL_RIGID_BODY`(`_SPC` · `_TITLE`) | `*RIGID BODY, PIN NSET= · TIE NSET=`(회전이 있는 절점은 TIE) | 같은 파일럿 구속 |
| `*CONSTRAINED_EXTRA_NODES_SET` · `_NODE` | 그 강체의 `PIN NSET` · `TIE NSET` 에 더하고 `POSITION=INPUT` 으로 둔다(Abaqus 가 다시 셈하는 무게중심에는 더한 절점의 질량 몫이 들지 않는다 — UG 2.4.1) | 그 강체의 파일럿 구속에 더한다 |
| `*CONSTRAINED_NODE_SET` · `*CONSTRAINED_TIED_NODES_FAILURE`(깨짐은 버린다 — 근사) | `*EQUATION` | `CE` |
| `*CONSTRAINED_INTERPOLATION`(병진 셋을 쓰는 독립 절점) | `*EQUATION` — 무게 최소 제곱의 강체 운동(작은 회전 · 근사) | `CE` |
| `*CONTACT_TIED_NODES_TO_SURFACE` · `_SURFACE_TO_SURFACE` · `_SHELL_EDGE_TO_SURFACE` 와 `_OFFSET` 갈래 | `*TIE, TIED NSET=` — 우리가 고른 절점만 | CONTA175 다점 구속(MPC) + TARGE170 |
| `…_TIEBREAK` | 깨지지 않는 묶음(근사) | 같다 |
| `*CONTACT_AUTOMATIC_…` · `SURFACE_TO_SURFACE` · `NODES_TO_SURFACE` · `SINGLE_SURFACE` · `GENERAL` · `MORTAR` | 명시 덱 `*CONTACT`(일반 접촉) · 그 밖은 `*CONTACT PAIR`(근사) | CONTA174 · 175 + TARGE170(근사). 전체 접촉은 `dropped` |
| `*CONTROL_TERMINATION` · `*CONTROL_IMPLICIT_GENERAL` · `_AUTO` · `_DYNAMICS` · `_SOLUTION` · `_EIGENVALUE` | `*STEP` — `*DYNAMIC, EXPLICIT` · `*STATIC` · `*DYNAMIC` · `*FREQUENCY` | `/SOLU` — `ANTYPE` · `TIME` · `DELTIM` · `TINTP` · `MODOPT`(하중 파일이 있으면 그 안에, 없으면 `.cdb` 끝에) |

사용자 결정(2026-12-22) — 「깨지는 접착은 깨지지 않는 묶음으로 옮기고 근사로 센다. Abaqus 접촉은 낙하 같은 명시 덱이면 일반 접촉, 정적 · 암시 덱이면 접촉 쌍. ANSYS 의 전체 접촉은 1차에서 못 옮김.」

- 시간 곡선 — LS-DYNA 는 곡선 밖이 0 이고 Abaqus 는 마지막 값을 이어 간다. 끝 시각보다 먼저 끝나는 곡선의 뒤와 0 보다 늦게 시작하는 곡선의 앞에 0 점을 붙인다. BIRTH · AT 은 그만큼 민 곡선이다
  (BIRTH 앞에는 0 으로 붙잡혀 근사). 정적 해석의 속도 · 가속도는 적분한 변위로 적는다. ANSYS 의 표는 곡선에 배율을 먹인 값이다.
  끝 시각(`*CONTROL_TERMINATION`)은 카드 차례와 상관없이 먼저 읽고, 같은 해석 카드가 둘이면 뒤의 것만 쓰고 앞의 것을 `approx` 로 말한다 — 뒤의 IMFLAG 0 이나 끝 시각 0 이
  이긴 덱도 그렇다. 데이터 줄이 없는 카드는 겹친 것으로 세지 않는다. 끝 시각을 모르거나 `&변수` 면 DEATH · TF 가 있는 카드를 「끝까지 켜져 있다」 고 짐작하지 않고
  `dropped` 로 말하며 스텝을 쓰지 않는다. 동적 암시 덱의 `*AMPLITUDE` 에는 `SMOOTH=0.` 을 적는다 — Abaqus 의 기본(0.25)은 꺾인 점을 둥글린다.
- 초기 속도 — 절점마다 마지막 카드가 이기고 `_NODE` 가 늘 이긴다. 강체는 절점의 운동량에서 무게중심의 속도와 각속도를 셈한다(LS-DYNA 와 같은 길). 정적 · 고유치 덱에서는 `ignored` 다.
- 압력 — 세그먼트의 감김이 요소의 바깥 법선과 반대면 부호를 뒤집는다(Abaqus — 표면 이름 끝의 R). 옮긴 요소의 면이 아닌 세그먼트는 빼고 수를 말한다.
  ANSYS 는 같은 면에 걸린 압력을 표 하나로 더해 한 번만 적는다(`SF` 의 뒤의 것이 앞의 것을 갈음한다). `SF` 는 고른 요소의 면 가운데 모든 절점이 묶음에 든 면에 걸려, 한 요소의 두 면이 함께 잡히지 않게
  묶음을 나눈다. 쐐기 · 피라미드의 접힌 면을 `SF` 가 어떻게 고르는지는 확인하지 못했다.
- 강체에 든 절점의 구속 · 운동은 강체의 기준 절점에 건다(근사 — LS-DYNA 는 강체 절점에 걸지 말라고 한다). 힘은 그 절점에 그대로 걸고, 회전 자유도가 없는 절점의 모멘트만 기준 절점으로 옮긴다(근사).
- 구속(SPC — 국소 좌표계의 것도)과 강제 운동이 같은 자유도에 겹치면 강제 운동만 걸고 `approx` 로 말한다 — LS-DYNA 가 어느 쪽을 따르는지는 확인하지 않았다.
- 한 절점 · 방향에 힘 카드가 여럿이면 더해진다. ANSYS 의 `F` 는 뒤의 것이 앞의 것을 갈음하므로(`FCUM` 의 기본 — 표로 준 것은 더하게 할 수도 없다) 몫을 표 하나로 더해 한 번만 적는다.
- 묶음의 거리 — 대상의 기본 거리에 맡기면 덱에서 묶이는 절점이 풀린다(틈 0.5 인 두 토막이 CalculiX 의 기본 거리에서 하나도 묶이지 않고 rc 0 이었다). LS-DYNA 의 규칙(Vol_I
  73299 — 0.6·(두 두께의 합)과 0.05·(면의 짧은 대각선) 가운데 큰 값, SAST · SBST 가 음수면 그 값으로)으로 묶일 절점을 골라 그 절점만 적는다. 절점 하나는 한 번만 묶고, 강체에 든 절점은 용수철
  꼴(OFFSET)일 때만 묶는다. `_OFFSET` 이 아니면 절점을 면으로 옮긴다(Abaqus 의 `ADJUST=YES`. ANSYS 는 그 자리에서 묶고 그렇게 말한다).
- 접촉 — 마찰(FS · FD · DC · FSF)과 접촉 두께(일반 접촉만)를 옮긴다. ANSYS 는 줄어드는 마찰을 MU = FD 와 비 FACT = FS/FD 로 적는다 —
  둘 가운데 하나가 0 이면 그 비를 적을 수 없어 0 이 아닌 쪽의 상수로 내고, FD 가 FS 보다 크면 식대로 적고, 어느 쪽이든 까닭에 말한다. 벌점 강성 · 감쇠 · 선택 카드(SOFT · DEPTH · IGNORE …)는 옮기지 않아 늘 `approx` 다. 접촉 쌍은 셸의 양면을 받지 않아 상대를 보는
  쪽 하나만 낸다. 처음부터 켜져 있지 않은(BT) · 끝나기 전에 꺼지는(DT) 접촉 · 접촉 부피로 고른 면 · 보와 이산 요소의 접촉은 `dropped` 다. 묶인 면끼리는 일반 접촉에서 뺀다.
  이름으로 옮기지 않는 꼴 — `ERODING_*` · `AUTOMATIC_…_TIED` · 한 면 꼴의 `TIEBREAK`(`SINGLE_SURFACE` · `GENERAL`) · `SPOTWELD` · `DRAWBEAD` · `RIGID_*` · 2 차원과 그 밖의 이름.
- 푸는 설정을 적는 것은 명시(Abaqus 만) · 정적 · 동적 · 고유치 덱이다. 끝 시각이 없는 조각 덱과 열 해석, 「모델만 옮겼다」 덱(54.4)에는 스텝을 쓰지 않는다. 그때 Abaqus 는 시간에 따른 카드(강제 운동 · 하중)를 적을 자리가
  없어 `dropped` 로 세고, ANSYS 는 모델에 표로 건다.
- 옮기지 않는 것 — 벽(`*RIGIDWALL_*`) · 감쇠(`*DAMPING_*`) · 동적 이완(`*CONTROL_DYNAMIC_RELAXATION` · SIDR 1) · `*CONTROL_TIMESTEP` · `_BULK_VISCOSITY` · `*INITIAL_STRESS_*` · 이산 요소 · 관절과 용접(`*CONSTRAINED_JOINT_*` ·
  `_SPOTWELD`) · 면을 따라가는 힘(DOF 4 · 8) · 음수 곡선 번호. 모두 까닭과 함께 `dropped` 다.
- 새로 짓는 이름 — 기준 절점 세트 `RIGID_REF` · 합친 강체 `RB<번호>` · 절점 강체 `CNRB<번호>_PIN` · `_TIE` · 구속 `FIX_<자유도>` · 면 `SURF<차례>` · 압력 `PRESS<차례>` · 묶음 `TIE<차례>` · 접촉 `CONTACT<차례>` · 마찰
  `INT<차례>` · 곡선 `LC<번호>`(ANSYS 표는 `TAB<차례>`) · 초기 속도 `V0_<차례>` · `MOTION` · `FORCE` · `GRAV<차례>` · `BODY_PARTS`. 덱에 같은 절점의 세트가 있으면 그 이름을 쓴다.
- 보고의 `target_detail.loads` — `step` · `fixed_nodes` · `equations` · `moved_nodes` · `loaded_nodes` · `initial_velocity_nodes` · `pressures` · `body_loads` · `rigid_bodies[]`(기준 절점의 자리) · `ties[]`(물은 절점과 묶은 절점의
  수) · `contacts[]`.

확인(2026-12-22)

- 회귀 `tools/regress/test_export_loads.py`(817 항 — 적대적 검토의 고침까지) — 쓰는 쪽과 따로 짠 리더로 `.inp` · `.cdb` 를 되읽어 자유도마다의 구속 · 시간에 따른 값 · 합력 · 강체의 속도 · 묶인 절점 · 접촉 면을 LS-DYNA 의 뜻으로 셈한
  값과 견준다. 카드의 칸을 하나씩 바꿔 산출도 대장도 그대로인 칸이 까닭을 적어 둔 것뿐인지 본다. 소스를 한 자리씩 틀리게 바꾼 183 가지를 모두 잡고, 이 단계의 소스 넷에서 회귀가 지나지 않는 줄이 없다.
- CalculiX 2.17 — 손셈과 견준 스물네 값: 시간 곡선을 탄 절점 힘 · 압력(부호 둘 · 늦게 켜짐) · 중력 · 강제 운동 셋(변위 · 속도 · 가속도) · 국소 좌표계의 구속 · 보간식 · 강체의 운동과 힘 · 절점 강체 · 묶음 둘(반력의
  나뉨) · 접촉 쌍의 마찰비와 누르는 힘 · 도는 토막의 자유 비행 · 뉴마크 · 막대의 고유 진동수 셋. 정적 해석의 속도 곡선이 끝 시각보다 길면 중간 변위가 두 배이던 결함을 여기서 찾아 고쳤다. ccx 가 모르는 옵션은
  시험에서만 바꿨다 — `*TIE` 의 `TIED NSET` · `NO THICKNESS` · `NO ROTATION`(거리로), `*BOUNDARY, TYPE=DISPLACEMENT`(뗌), 강체의 회전 구속(`ROT NODE`), 접촉의 눌림 법칙(더함). **일반 접촉(`*CONTACT`)은 ccx 가
  읽지 않아 문서로만 맞췄다.**
- LS-DYNA R16.1.1 — 묶음 여덟(솔리드 두 덱 · 절점 2268)에서 우리가 고른 절점이 LS-DYNA 가 묶은 절점과 하나도 어긋나지 않는다. 셸 두께가 드는 묶임 거리는 견주지 않았고 `why` 가 그렇게 말한다.
- 말뭉치 526 덱 × 두 대상 — 죽음 0 · 카드 수와 분류의 합이 모두 같음 · 까닭 없는 `approx` · `dropped` 0 · 없는 세트 · 표면 · 표 · 절점을 가리키는 줄 0 · 같은 자유도를 두 번 정한 줄 0. 묶음 257 · 접촉 258(ANSYS 205) ·
  강체 72 를 옮겼다. 여기서 44 덱이 죽던 결함(세그먼트 세트로 고른 접촉)을 찾아 고쳤고, 그 뒤 주소 · 미정의 동작 검사를 켠 빌드로 487 덱을 돌려 0 건이다. 옮기지 못한 까닭의 대부분은 덱 쪽이다 — 묶음 350 개는
  세그먼트가 두 절점으로 찌그러져 요소의 면이 아니고(낙하 자세를 먹인 덱 14), `*BOUNDARY_SPC_NODE` 35 덱(모두 이 저장소의 시험 덱)은
  둘째 칸(CID)에 자유도를 적었다.
- 확인하지 못한 것 — **Abaqus 본체와 ANSYS 전부**(문서로만 맞췄다). 그 가운데 문서에서도 못 찾은 것은 정적 해석에서 `ACEL` · `CMACEL` 의 시간 표가 먹는지, `CMACEL` 의 컴포넌트가 절점을 나눠 써도 되는지다. 둘 다 `why` 가 말한다.
  CONTA175 는 그 요소의 설명서를 구하지 못해 CONTA174 의 표와 접촉 안내서에서 옵션을 옮겼다.

### 54.9 여는 법 — ANSYS Mechanical · MAPDL · Abaqus · OpenRadioss · Gmsh

처음 열어 본다면 확인용 예제 `examples/export_solver/` 부터 쓴다 — 작은 덱 여섯과, 열었을 때 나와야 하는 값(절점 · 요소 수 · 파트마다의 부피 · 질량 · 접촉 수 · 하중)을 적은 확인표(`README.md`)다. 메뉴의
이름은 ANSYS 2024 R2 와 Abaqus/CAE 2016 의 설명서에서 옮겼다. **두 프로그램을 실제로 열어 본 것이 아니다**(이 박스에 없다).

**ANSYS Mechanical** — `.cdb` 는 External Model 로, `_loads.inp` 는 명령(Commands) 개체로 들어간다.

1. Workbench 의 Toolbox 에서 **External Model** 을 Project Schematic 에 놓고 `Setup` 칸을 두 번 누른다. `Location` 칸의 단추로 `.cdb` 를 고른다. 파일을 베끼지 않고 자리만 적어 두므로 그 뒤에 옮기거나 이름을 바꾸지
   않는다.
2. 그 파일의 Properties 에서 **Unit System** 을 덱의 단위계로 고른다(mm · t · s 덱이면 `Metric (tonne, mm, s, °C, mA, N, mV)`). `Process Nodal Components` · `Process Element Components` ·
   `Process Model Data` · `Check Valid Blocked CBD File`(도움말의 표기 그대로)을 켜 둔다.
3. External Model 의 `Setup` 을 해석 계(정적이면 Static Structural, 동적이면 Transient Structural, 고유치면 Modal)의 `Model` 칸에 끌어 잇는다. 재질까지 받으려면 `Engineering Data` 칸에도 잇는다(Windows 에서만 된다).
   `Model` 칸의 Properties 에서 **Object Renaming** 이 보이면 이름 뒤에 아무것도 붙지 않게 둔다 — 하중 파일은 `.cdb` 의 컴포넌트 이름으로 거는데, 이름이 바뀌면 찾지 못한다.
4. Project 를 Update 하고 Mechanical 을 연다. 접촉은 Connections → Imported → Contacts, 강체는 그 옆의 Rigid Connectors, 고정 구속은 Model 아래 Boundary Conditions → Constraints, 셸 두께와 점 질량은 Geometry → Imported,
   세트와 파트는 Named Selections 에 있다.
5. Analysis Settings 를 손으로 채운다 — 하중 파일 머리의 `Set these by hand in Analysis Settings` 줄에 끝 시각 · 걸음 · 큰 변형을 적어 두었다. Mechanical 이 제 설정으로 `/SOLU` 에 들어간 뒤 명령 개체를 읽으므로 하중 파일은 거기서
   해석 설정을 다시 주지 않는다.
6. 해석 환경(예 Static Structural)에서 마우스 오른쪽 → Insert → **Commands**, 그 개체에서 마우스 오른쪽 → **Import** 로 `_loads.inp` 를 고른다(붙여 넣어도 된다). 스텝이 여럿이면 `Step Selection Mode` 를 `First` 로 둔다. 절점 ·
   요소 번호가 다시 매겨져도(`Node and Element Renumbering Method` 의 기본이 Automatic) 하중 파일은 이름만 쓴다.

- **단위** — 명령 개체의 수는 Mechanical 이 바꾸지 않는다. 풀 때의 단위계가 덱과 같아야 한다. Mechanical 의 mm 단위계는 (mm, t, N, s)로 풀고, **kg · mm · ms 를 골라도 MAPDL 에는 (mm, t, N, s)로 넘긴다**. 그래서 kg · mm · ms 덱의
  하중 파일은 명령 개체에 그대로 쓰면 안 된다 — MAPDL 로 바로 읽거나, 덱의 단위를 mm · t · s 로 바꿔 다시 낸다(이 도구는 단위를 바꾸지 않는다).
- **본체** — Mechanical 은 본체를 파트가 아니라 요소의 꼴과 재질 번호로 나눈다(`Model` 칸의 Body Grouping — 기본 Material Number). 같은 재질을 쓰는 파트 둘은 한 본체가 될 수 있다. 파트는 `P<번호>_<제목>` 의
  Named Selection 으로 남는다.
- **오지 않는 것** — 보고의 `target_detail.mechanical.not_imported[]` 가 그 덱의 것을 수와 까닭으로 말한다(`checked` 는 늘 거짓 — 문서로만 맞췄다).

| `what` | 무엇 | 어떻게 하나 |
|---|---|---|
| `cohesive_elements` | 응집 요소(INTER205) | MAPDL 로 바로 읽는다 |
| `beam_elements` | 단면이 없는 보(BEAM188) | 단면을 옮기지 않는다 — 손으로 준다 |
| `nonlinear_materials` | 소성 · 고무 · 이완(`TB`). 받는 것은 `TB,BISO` 뿐이라 밀도와 탄성만 온다 | `.cdb` 의 그 `TB` · `TBDATA` · `TBPT` 줄을 본체 아래 명령 개체에 붙이고 재질 번호 자리를 `MATID` 로 바꾼다 |
| `friction_decay` | 속도에 따른 마찰(실상수 FACT · DC) | 마찰은 동마찰 계수 하나로 온다 |
| `tie_search_distance` | 묶음의 찾는 거리(실상수 PINB) | 그 접촉의 `Pinball Region` 을 `Radius` 로 두고 `Pinball Radius` 를 손으로 넣는다 |
| `tie_translation_only` | 병진만 묶는 옵션(TARGE170 의 KEYOPT 4 · 5) | 회전까지 묶일 수 있다 — 그 접촉의 `Constraint Type` 을 `Projected, Displacement Only` 로 둔다 |
| `contact_shell_thickness` | 접촉의 셸 두께(KEYOPT 11) | 그 접촉의 `Shell Thickness Effect` 를 손으로 켠다 |

- 표로 준 `D` · `F` · `SF` · `SFE` · `ACEL` 은 External Model 이 읽지 않는다 — 그래서 하중 파일이 따로다. 명시(낙하) 덱은 ANSYS 가 풀지 못해 「모델만」 이고(54.4) 하중 파일에 초기 속도와 하중만 있다.

**MAPDL** — 두 파일을 차례로 읽는다. 하중 파일이 `/SOLU` 에 들어가 해석 설정과 하중을 주고 나오므로, 다시 `/SOLU` 에 들어가 푼다.

```
/INPUT,05_time_loads_ansys,cdb
/INPUT,05_time_loads_ansys_loads,inp
/SOLU
SOLVE
```

**Abaqus** — 푸는 것과 보는 것을 가른다.

- 풀 때는 낸 `.inp` 를 그대로 준다 — `abaqus job=t05 input=05_time_loads_abaqus.inp interactive`. 읽기만 확인하려면 끝에 `datacheck` 를 붙이고 `.dat` · `.msg` 의 경고를 본다.
- 볼 때는 Abaqus/CAE 의 File → Import → Model → `Abaqus Input File` 이다. CAE 의 리더는 모르는 키워드와 매개변수를 **경고만 하고 버린다**. 2016 판의 지원 표(부록 A.2)와 견주면 우리가 쓰는 것 가운데 셋이 빠진다 — 절점 번호로 적은
  `*EQUATION`(국소 좌표계의 구속 · 절점 묶음 · 보간 구속), `*TIE` 의 `TIED NSET`(우리가 고른 절점 대신 CAE 의 기본 거리로 묶인다), `*DYNAMIC` 의 `TIME INTEGRATOR` · `BETA`. 그런 카드가 든 덱을 CAE 에서 다시 쓴 `.inp` 로 풀면 답이
  달라진다.
- 절점 표면(`*SURFACE, TYPE=NODE`)은 CAE 에서 절점 세트로 들어온다. 수는 Tools → Query → Mesh, 질량은 Tools → Query → Mass properties 로 본다.

**OpenRadioss** — 낸 `.k` 를 starter 가 바로 읽는다. 예제의 04(낙하)를 이 두 줄로 끝까지 돌려 봤다(2025-11-07 판).

```
starter_linux64_gf -i 04_rigid_drop_openradioss.k -np 1 -nt 2          # 04_rigid_drop_openradioss_0000.out 과 _0001.rad 를 짓는다
engine_linux64_gf_ompi -i 04_rigid_drop_openradioss_0001.rad -nt 2     # NORMAL TERMINATION 이면 끝까지 돌았다
```

`_0000.out` 의 끝에서 `ERROR(S)` 가 0 인지, `PART MASS & INERTIA` 에서 파트마다의 질량을 본다. 「모델만 옮겼다」 덱은 끝 시각이 없어 engine 이 멈춘다(54.4).

**Gmsh** — `gmsh <산출>.msh` 또는 File → Open. 파트와 세트는 물리 그룹(physical group)으로 이름과 함께 들어 있다. 메시만 담겨 있다.

출처(2026-12-22 에 읽음)

- ANSYS 2024 R2 도움말 — `https://ansyshelp.ansys.com/public/Views/Secured/corp/v242/en/` 아래 `wb2_help/wb2h_ModelLoadapp.html`(External Model) · `wb_sim/ds_ext_mod_cdb.html` · `ds_cdb_el_types.html` · `ds_import_mesh_dB_load.html` ·
  `ds_import_mesh_dB_contact.html` · `ds_contact_scope.html` · `ds_contact_advanced.html` · `gds_import_mesh_dB_gui.html`(Body Grouping) · `ds_mod_assem_obj_rename.html` · `ds_solving_units.html` · `ds_using_cmds_obj_w_MAPDL.html` · `mech_obj/ds_Commands_o_r.html` · `ans_cmd/Hlp_C_GET.html`(ROUT).
- Abaqus 2016 설명서 — `https://ceae-server.colorado.edu/v2016/books/usi/` 의 `pt02ch10s05s02.html`(가져오기) · `ap01s02.html`(리더가 받는 키워드), Analysis User's Guide 3.2.2(실행).
- 확인하지 못한 것 — 두 프로그램의 본체. 하중 파일이 Mechanical 에서 도는 것 · 정적 해석이 시간 표로 준 `ACEL` 을 받는지 · `TB,BISO` 의 둘째 상수가 판마다 다르게 적혀 있어 두 직선 소성도 `TB,PLASTIC` 으로만 적었다.

---

## 55. `place_fragment` — 부품 앱이 낸 조각을 파트 자리에 넣기

```
KooRemapper place_fragment <config.yaml>
```

```yaml
model: phone.k              # 넣을 덱
output: phone_vc            # → phone_vc.k · phone_vc_place_fragment.json
fragment: vc_part.k         # 부품 앱이 낸 조각(「부품만」 으로 내보낸 것)
target_pid: 40              # 비울 파트(여럿이면 target_pids: [40, 41]). 빼면 더하기만 한다
align: bottom               # 비운 파트의 바닥에 맞춘다. 또는 at: [90, 96, 7.44]
```

ThermalForge(방열 시트) · MagneticsForge(무선충전) · PackageForge(패키지) · PCBForge(회로 기판)는 제 원점과 제 번호로 된 작은 덱을 준다. 이 op 은 그 조각을
전화기 덱의 자리표시 파트 자리에 넣는다. 번호 · 자리 · 단위를 덱에 맞추고, 비운 파트를 가리키던 세트 · 접촉 · 초기 속도를 새 파트로 옮긴다. 산출은 인클루드 없는
카드로 적힌 덱 하나다. 부품 앱의 안내에 있는 `*INCLUDE_TRANSFORM` 은 쓰지 않는다 — 그 카드가 든 덱은 우리 op 과 다른 부품 앱이 읽지 못한다.

예제는 `examples/place_fragment/` 다. `place.yaml` 은 솔리드 + 층 시트 조각, `place_board.yaml` 은 두 파일로 된 회로 기판(단위 · 90도 회전)이다.

### 55.1 설정 칸

| 칸 | 뜻 |
|---|---|
| `model` · `output` | 덱과 산출. 산출은 `<output>.k` |
| `fragment` | 조각 덱 하나 |
| `fragment_extra` | 조각의 나머지 파일 하나 — PCBForge 의 `pcb_warpage.k`(휨 기준 형상). 두 파일을 한 조각으로 읽은 뒤 번호 · 회전 · 단위를 바꾼다 |
| `target_pid` · `target_pids` | 비울 파트. 그 요소 · `*PART` · 남이 안 쓰는 절점을 지운다. 비운 PID 는 다시 쓰지 않는다(조각의 새 판으로 갈 때만 이름이 같은 파트가 물려받는다 — 55.8) |
| `target_fragment` | 전에 이 op 으로 넣은 조각의 이름(`vc_part.k`). 그 조각을 통째로 비우고 새 판을 넣는다(55.8). `target_pids` 와 함께 쓰지 않는다 |
| `at: [x, y, z]` | 조각의 원점이 갈 자리(덱 좌표) |
| `align: bottom · center · top` | 비운 파트에 맞춘다(55.2). `at` 과 `align` 은 **하나만** 적는다. `target_fragment` 면 둘 다 빼도 된다 |
| `axis` · `angle` | 조각 원점을 지나는 축(기본 z)으로 도는 각(도). 돌린 뒤 옮긴다 |
| `fragment_units` · `deck_units` | `t-mm-s` · `kg-mm-ms` · `g-mm-ms` · `kg-m-s`. 둘 다 적거나 둘 다 뺀다(55.4) |
| `pid_refs: strict · warn` | 옮길 수 없는 자리가 있을 때(55.5). 기본 strict |
| `flatten_includes` | 비울 파트가 인클루드 안에 있을 때 true — 한 덱으로 펼쳐 고친다 |
| `report` | 보고서 JSON 의 자리. 기본 `<output>_place_fragment.json` |
| `slots` | 자리 여럿을 한 번에 바꾼다(55.9). 조각의 칸은 맨 위가 아니라 항목마다 적는다 |

보고서는 비운 파트(`removed_parts`)와 새 파트(`new_parts`)의 번호 · 제목 · 질량, 옮긴 자리(`references`)를 싣는다. 접촉과 세트는 번호(`id`)와 제목(`title`)도 적는다.
번호나 제목이 없는 카드는 `null` 이다(2026-12-28).

### 55.2 자리

- `at` 은 조각 파일의 (0, 0, 0) 이 갈 자리다. 부품 앱의 원점이 부품의 바닥 가운데인지 모서리인지는 앱마다 다르다.
- `align` 은 비운 파트의 상자를 쓴다. 가장 얇은 축에서 바닥 · 가운데 · 윗면을 맞추고, 나머지 두 축은 가운데를 맞춘다.
- 상자는 셸의 두께를 센다. 섹션의 NLOC 와 `*PART_COMPOSITE` 의 층 두께 합도 본다. 두께 셸(`_TSHELL`)은 요소의 절점이 곧 두께다.
- 콘솔과 보고서에 비운 상자 · 넣은 상자 · 가운데가 옮겨 간 양이 나온다. 두 상자가 만나지 않으면 경고한다.
- 돌리면 재질 방향(AOPT 1 ~ 4 의 점과 벡터), 요소 방향(`*ELEMENT_SOLID_ORTHO`), 초기 응력의 텐서(카드의 성분은 전역이다 — Vol_I), 기준 형상의 좌표가 함께 돈다.
  방향을 어느 칸에 적는지 모르는 재질과 이력 변수가 든 초기 응력은 이름을 대고 거절한다.

### 55.3 번호

절점 · 요소 · 파트 · 섹션 · 재질 · 열 재질 · 모래시계 · 세트 · 곡선(함수) · 접촉을 따로 본다. 조각의 번호가 덱(인클루드까지)과 하나도 안 겹치면 앱이 정한 번호를 그대로
쓴다. 하나라도 겹치면 **그 종류를 통째로** 덱의 가장 큰 번호 위로 민다 — 겹친 것만 바꾸면 앱이 정한 차례가 섞인다. 칸에 안 들어가면(I8 은 99,999,999) 거절한다.
LONG=Y · I10=Y 덱에는 그 폭으로 적는다. 민 구간은 보고서의 `ids` 에 있다. 조각의 새 판으로 갈 때는 이름이 같은 것이 옛 번호를 물려받고 나머지만 이 규칙을 따른다(55.8).
`ids` 의 `shift` 는 번호에 더한 값이다. 그 종류의 번호를 모두 물려받았으면 더한 값이 없어 `null` 이고, 번호마다 간 곳은 `kept_ids` 에 있다.

덱의 번호 **범위** 세트(`*SET_…_GENERATE` · `_GENERATE_INCREMENT`)도 피한다. 고정 지그를 절점 9000 ~ 9999 로 적어 구속한 덱에 새 절점이 9500 으로 들어가면
부품이 함께 고정되기 때문이다. 다만 비운 파트의 번호가 이미 들어 있던 범위(1 ~ 99999999 처럼 「모두」 로 적은 것)는 새 조각도 들어가야 맞아 피하지 않는다. 피할 자리가 없으면
55.5 의 못 옮긴 자리로 말한다.

**정의 없이 적힌 번호**도 피한다. 접촉이 파트 77 을 적었는데 덱에 파트 77 이 없으면(지운 부품의 흔적) 새 파트에 77 을 주지 않는다. 주면 그 접촉이 말없이 새 조각에 걸린다. 절점 · 요소도 같다.
`&매개변수` 로 적은 번호는 그 값으로 센다.

덱의 인클루드를 다 읽지 못하면(없는 파일 · 따라가지 않는 `*INCLUDE_TRANSFORM`) 그 안의 번호와 겹치는지 알 수 없어 거절한다. `pid_refs: warn` 이면 알리고 쓴다.
인클루드가 남는 덱의 산출은 덱과 같은 폴더에 쓴다 — 다른 폴더면 인클루드의 이름이 어긋나 거절한다. `flatten_includes: true` 면 어디에 써도 된다.

### 55.4 단위

- 두 칸을 다 빼면 바꾸지 않는다. 다만 구조 재질 밀도의 가운데 값이 조각과 덱에서 250 배 넘게 다르면 멈추고 각각 어느 단위로 보이는지 말한다. PackageForge 는
  kg-mm-ms, 나머지 셋은 t-mm-s 라 그냥 넣으면 밀도가 1000 배 어긋난다.
- 두 칸을 적으면 바꾼다. 같은 값을 적으면 「단위는 같다」 는 뜻이라 검사 없이 그대로 넣는다.
- 칸의 단위를 다 아는 카드만 바꾼다 — 절점 · 요소 · 파트 · 섹션 · `*MAT_ELASTIC` · `_RIGID` · `_PIECEWISE_LINEAR_PLASTICITY`(곡선 없이) · `_ORTHOTROPIC_ELASTIC` ·
  `_ORTHOTROPIC_THERMAL` · 열 재질(등방 · 직교) · `*MAT_ADD_EROSION` · 접촉 · 기준 형상 · 초기 응력(이력 변수가 없을 때). 곡선 · 이력 변수가 든 초기 응력 · 그 밖의 재질이 있으면 이름을 대고
  거절한다. 그때는 앱에서 덱과 같은 단위로 내보낸다.

### 55.5 옮기는 자리와 못 옮기는 자리

| 비운 파트를 가리키던 자리 | 하는 일 |
|---|---|
| 파트 세트(목록 · `_COLUMN` · `_GENERAL` · `_GENERATE`) | 새 파트로 바꾼다. 범위 꼴에는 새 파트를 더한다 |
| 절점 · 세그먼트 · 솔리드 · 셸 · 두께 셸 세트 `_GENERAL` 의 `PART` 줄 | 새 파트로 바꾼다 — 파트로 고른 세트라 새 메시에도 뜻이 같다 |
| 접촉의 파트 면(면 종류 3) | 새 파트가 하나면 그 번호로, 여럿이면 새 파트 세트를 지어 면 종류 2 로 |
| `*INITIAL_VELOCITY_GENERATION` 의 파트 | 같은 방법(STYP 2 → 1) |
| 파트 감쇠 · 파트 이력 · `*LOAD_GRAVITY_PART` | 새 파트마다 한 줄 |
| `*MAT_ADD_THERMAL_EXPANSION` | 지운다 — 새 파트의 열팽창은 조각이 정한다. PID 를 `40.0` 으로 적은 카드도 같다 |
| 조각 밖에 적은 `*MAT_ADD_EROSION` | 새 판(`target_fragment`)이 그 재질의 파손 기준을 가져오면 지운다 — 한 재질에 두 장이 된다. 재질 번호를 `3.0` 이나 값이 하나로 정해진 `&매개변수` 로 적은 카드도 같다. 가져오지 않으면 그대로 이어진다. 한 키워드 아래 재질 둘을 쌓은 카드(매뉴얼은 재질 하나에 다섯 장까지)는 나머지 재질의 번호까지 말하고 종료 코드 1 이다(2026-12-26 — 전엔 말없이 함께 지웠다). 손상 모형을 켠 카드(IDAM 이 0 이 아니다)는 장 수가 달라 나머지를 모두 그 재질의 것으로 본다 |
| 세그먼트 · 절점 · 요소 세트, 절점 하중 · 구속, 초기 응력, 요소 센서 | **못 옮긴다** — 새 메시는 옛 메시와 짝이 없다 |
| 강체 강제 운동(상대 변위의 기준 강체 LRB 까지) · 강체 묶기 · 변형체 ↔ 강체 전환 · `*PART_MOVE` · 면 둘 대신 파트를 적는 접촉(`*CONTACT_ENTITY` · `_GEBOD_…` · `_SPG` · `_GUIDED_CABLE`) | **사람이 정한다** — 새 조각에 옮길지 지울지. 한 키워드 아래 쌓인 줄을 모두 본다 |
| 면 둘로 적지 않는 그 밖의 접촉(`*CONTACT_INTERIOR` · `_RIGID_SURFACE` · `_AUTO_MOVE` · `_1D` …) | 그대로 둔다 — 적힌 것은 세트 · 접촉 · 곡선의 번호다. 파트 세트는 위의 줄대로 바뀐다 |
| 번호를 매개변수로 적은 줄(`&pid40` 의 값이 40) | **못 옮긴다** — 값으로 적어 다시 돌린다 |
| 새 번호의 일부만 들어가는 번호 범위 | **못 옮긴다** — 범위를 고칠지 정한다 |
| 인클루드 안의 줄 | **못 옮긴다** — 이 op 은 주 덱만 고친다. `flatten_includes: true` |
| 이웃 파트와 나눠 쓰던 절점 | **못 옮긴다** — 새 조각은 그 절점에 붙지 않는다. 이웃의 번호와 절점 수를 말한다 |
| 두 면이 모두 비운 파트인 접촉 | **못 옮긴다** — 새 파트 가운데 어느 둘인지 모른다 |

`pid_refs: strict` 에서 못 옮긴 자리가 하나라도 있으면 목록을 화면에 내고 **아무것도 쓰지 않는다**(종료 코드 1). `warn` 은 세트에서 없어진 절점 · 요소를 치우고 쓴다. 치우면 뜻이
바뀌는 카드(좌표계의 절점 · 이력 · 강제 운동의 파트 …)의 번호는 **그대로 남고** 경고가 말한다. 남은 자리는 풀기 전에 사람이 새로 지정한다. 이웃과 붙어 있던 자리는 새 파트와 이웃을
tied 접촉으로 묶는다(§25.2).

옮긴 자리의 목록은 콘솔과 보고서의 `references` 에 있다. 덱 앞머리의 `$ KOOREMAPPER-PIDREF` 주석은 못 옮긴 자리가 남은 덱에만 단다.

쓰기 전에 `info` 와 같은 참조 검사(§11)를 입력 덱과 만든 덱에 돌려, 입력에 없던 항목이 생기면 쓰지 않는다. `warn` 이 남긴 자리는 이미 말한 것이라 경고로 넘긴다.

**묶는 접촉의 두 면이 벌어졌나** — 파트로 적은 묶는 접촉(`*CONTACT_TIED_…` · `…_TIEBREAK`)은 위의 표대로 새 파트에 이어진다. 그런데 새 조각이 옛 파트보다 얇거나 떠 있으면 이어 줘도 묶이지
않는다. LS-DYNA 는 묶임 거리 밖의 절점을 경고만 하고 풀어 둔다. 그래서 새 파트에 닿는 묶는 접촉마다 두 면 사이를 재고, 묶일 절점이 **하나도 없으면** 접촉의 번호와 줄, 가장 가까운 거리와 묶임 거리를
경고한다(보고서의 `warnings` 에도). 접촉 카드는 바꾸지 않는다.

- **새 파트의 몫만** 잰다. 파트 세트로 적은 접촉에서 이웃이 묶여 있어도 새 파트의 면이 떨어져 있으면 말한다. 옛 파트도 그 접촉으로 묶이지 않던 것이면 말하지 않는다 — 이 op 이
  벌린 것이 아니다.
- 묶임 거리(Vol_I 11-124)는 0.60 × (SURFA 절점의 두께 + SURFB 세그먼트의 두께)와 0.05 × 세그먼트의 짧은 대각선 가운데 큰 쪽이다. 솔리드는 절점의 두께가 0, 세그먼트의 두께가 요소의 부피 ÷ 그 면의
  넓이다. Card 3 의 두께(SAST · SBST)를 음수로 적었으면 앞의 식만 쓴다.
- `*CONTACT_AUTOMATIC_…_TIEBREAK` 은 훨씬 가까워야 붙는다(Vol_I 11-41 주석 5). 두 접촉 두께의 절반씩에 0.01 √(2 × 세그먼트의 넓이)를 더한 거리(MPP)로 재고, SMP 의 거리 0.9 × (두 두께의 합)이
  더 크면 함께 적는다. 솔리드의 접촉 두께는 0 이고(Card B 의 SLDTHK 를 적었으면 그 값), 파고든 절점은 닿은 것이다. 두 방향 접촉은 양쪽의 절점을 다 본다.
- 절점 몇 개만 떨어진 접촉, 나중에 켜지는 접촉(BT), 조각 안에 든 접촉은 말하지 않는다.
- 다음은 **재지 못했다**고 말한다. 새 파트가 상대 면에 붙어 있는지 직접 본다. 묶는 규칙이 다른 꼴(`…_TIED_WELD` · `…_MORTAR_TIED` · `…_TIEBREAK_MORTAR` · `*CONTACT_SPOTWELD…` · 한 면으로 적는
  `…_SINGLE_SURFACE_TIED` · `…_SINGLE_SURFACE_TIEBREAK` · `…_GENERAL_TIEBREAK`), 묶일 절점이 없는데 요소의 면이 아닌 세그먼트(육면체의 면을 세모 둘로 적은 것)가 섞인 것, 다 읽지 못한 덱이다.

### 55.6 받는 조각

절점, 솔리드 · 셸 · 두께 셸 요소(`_BETA` 까지), `*PART`, `*PART_COMPOSITE`(`_TSHELL` · `_LONG` · `_CONTACT` 와 그 조합), 솔리드 · 셸 섹션, 모래시계, 구조 재질,
열 재질(등방 · 직교 · 그 곡선 꼴 · 상변화), `*MAT_ADD_THERMAL_EXPANSION`, `*MAT_ADD_EROSION`, `*DEFINE_CURVE` · `_FUNCTION`, 파트 · 절점 · 세그먼트 · 셸 · 솔리드 세트, `*CONTACT_TIED_…` · `_AUTOMATIC_…`(면이 세그먼트 세트 · 파트 세트 · 파트일 때),
`*INITIAL_STRESS_SOLID` · `_SHELL` · `_TSHELL`, `*INITIAL_FOAM_REFERENCE_GEOMETRY`. 그 밖의 카드는 이름을 대고 거절한다.

- 해석 설정 · 하중 · 구속이 든 조각은 부품 앱에서 「부품만(part only)」 으로 다시 내보낸다. PCBForge 의 `pcb_dr.k` 는 홀로 도는 완화 덱이라 받지 않는다.
- 조각 안에 정의되지 않은 번호를 가리키는 칸이 있으면 거절한다. 그대로 넣으면 덱의 같은 번호를 가리키게 된다.
- 칸 뜻을 모르는 구조 재질은 번호만 다룬다. 곡선 번호를 밀거나 돌려야 할 일이 생기면 그 이름을 대고 멈춘다. 그 카드의 정수가 덱의 곡선 번호와 같으면 경고한다.
- 방향을 기준점으로 적은 재질(AOPT 1 · 4)은 그 점의 칸을 아는 재질만 옮긴다. 모르면 거절한다 — AOPT 2 의 벡터로 적은 조각은 옮겨도 그대로다. AOPT 가 음수면 좌표계 번호라 받지 않는다.
- `*MAT_NONLOCAL` 은 파트와 대칭면의 자리를 함께 적는 카드라 받지 않는다.
- `*ELEMENT_TSHELL_BETA` 의 각도는 둘째 줄의 **다섯째 칸**(65 ~ 80 자리)이다(Vol_I 19-140 · LS-PrePost 4.12 도 그 칸만 읽는다). 앞의 네 칸에 적은 값은 솔버가 읽지 않아 각도가 0 이
  되므로, 값이 있으면 그 줄을 대고 거절한다. 요소의 축에서 잰 각이라 조각을 돌려도 그대로다.
- `*MAT_ADD_EROSION` 은 칸의 뜻을 매뉴얼(Vol_II 2-80 ~ 2-88)대로 나눠 다룬다. 조각의 재질과 곡선을 따라 번호를 옮기고, 단위를 바꾸면 아래 칸만 바꾼다. 기준이 모두 스칼라라 돌려도 그대로다.

  | 카드 | 단위가 있는 칸 | 그대로 두는 칸 | 번호 |
  |---|---|---|---|
  | 1 | MXPRES(압력) | EXCL · MNEPS · EFFEPS · VOLEPS · NUMFIP · NCS | MID |
  | 2 | MNPRES · SIGP1 · SIGVM · SIGTH(응력) · IMPULSE(응력² × 시간) · FAILTM(시간) | MXEPS · EPSSH | 음수로 적은 SIGP1 · SIGVM · MXEPS 는 곡선이다 |
  | 3 | — | — | LCREGD. IDAM 이 0 이 아니면(GISSMO · DIEM) 카드가 더 와서 거절한다 |
  | 4 | ENGCRT(에너지) · RADCRT(길이) | NSFF · EPSTHIN | LCFLD · LCEPS12 · LCEPS13 · LCEPSMX |
  | 5 | DTEFLT · DTMIN(시간) | VOLFRAC · MXTMP | — |

  EXCL 과 같은 값은 「그 기준을 쓰지 않는다」 는 표시라 단위를 바꾸지 않는다. 단위를 바꾼 값이 EXCL 과 같아지면(EXCL 이 1234 인데 1.234 GPa 를 MPa 로 바꿀 때) 그 기준이
  꺼지므로 거절한다.
- 단위를 바꾼 값이 칸에 들어가지 않으면(10 칸에 -0.00000001234567) 0 으로 적지 않고 거절한다.
- 층 파트가 있는데 덱의 `*CONTROL_SHELL` LAMSHT 가 꺼져 있으면 경고한다. 구리와 접착제처럼 강성이 크게 다른 층은 LAMSHT 없이는 가로 전단이 틀린다. 셸은 3, 두께 셸은 4, 둘 다면 5 다.

### 55.7 기준 형상 카드가 든 덱을 다른 op 으로 고칠 때

`*INITIAL_FOAM_REFERENCE_GEOMETRY` 는 절점마다 응력이 없을 때의 자리를 적는다. LS-DYNA 는 지금 자리와의 차이를 처음 변형으로 본다. 메시만 바뀌고 이 줄이 그대로면
그 부품이 없던 응력을 안고 시작한다. 그래서 2026-12-25 부터 메시를 고치는 op 은 이 카드를 이렇게 다룬다.

| 메시가 바뀐 꼴 | op | 카드 |
|---|---|---|
| 통째로 옮기거나 돌렸다 | `deck_variants` 의 옮김 · 돌림, `applyfold` 의 강체 묶음, `place_fragment`, `assemble` 의 `update`(부품이 강체로만 움직인 dynain) | 줄도 같은 이동 · 회전을 받는다. 카드에 줄이 없는 이웃과 절점을 나눠 써도 같다 |
| 새 절점이 생겼다 | `refine` · `convert` · `disconnect` · `restack` | 부모 절점이 모두 줄을 가지면 보간한 줄을 더한다 |
| 절점이 없어졌다 | `restack` · `place_fragment` | 그 절점의 줄을 빼고 수를 말한다 |
| 모양이 변했다 | `map` · `shellmap` · `update` · `squeeze` · `warpage` · `bend` · `indent` · `stackwrap` | 줄은 그대로 두고 `[WARN]` 에 어긋난 줄의 수와 까닭을 적는다 |
| 카드의 절점이 산출에 없다 | `merge` · `cnrb2solid` · `meshfix` · `offset` | `[WARN]` — 가리킬 절점이 없는 줄, 줄이 없는 새 절점의 수 |
| 메시만 새로 낸다 | `unfold` · `tetremesh` | 카드가 산출에 없다고 `[WARN]` 으로 말한다 |

매뉴얼(Vol_I)이 이 카드를 받는다고 적은 솔리드는 ELFORM 1 · 2 · 10 · 15 뿐이다. `convert` 의 20 절점(ELFORM 23)이나 두께 셸처럼 줄이 있는 요소를 그 밖의 꼴로 바꾸면,
줄은 보간해 두고 `[WARN]` 으로 그 꼴과 파트를 말한다. LS-DYNA 가 그 줄을 어떻게 다루는지는 재지 않았다.

`apply_carryover_plan` 은 이 카드가 고칠 절점을 가리키면 거절한다. 경고가 난 덱은 이 카드를 새 메시로 다시 만들거나 지우고 푼다.

### 55.8 조각의 새 판으로 갈기 — `target_fragment`

부품 앱에서 설계를 고쳐 조각을 다시 내면, 이미 넣은 조각을 새 판으로 간다. 파트가 수백 개인 기판도 파트 번호를 늘어놓지 않는다.

```yaml
model: phone_vc.k           # 전에 place_fragment 가 낸 덱(그 뒤에 접촉 · 하중을 더해도 된다)
output: phone_vc2
fragment: vc_part_r2.k      # 새 판
target_fragment: vc_part.k  # 전에 넣은 조각의 이름
```

이 op 은 넣은 카드의 앞뒤에 표시 줄(`$ place_fragment: vc_part.k 에서 넣은 카드 (시작)` · `(끝)`)을 두고, 그 다음 줄에 자리 · 각도 · 단위 · 상자 · 견줄 절점 셋 · 카드 수 · 카드마다의 지문을 적어 둔다.
`target_fragment` 는 이 표시로 조각을 찾는다. 두 파일로 넣은 조각은 첫 파일의 이름(`pcb.k`)으로 부른다.

- **통째로 비운다** — 요소 · 파트만이 아니라 그 조각이 가져온 재질 · 섹션 · 세트 · 곡선 · 접촉 · 초기 응력까지 뺀다. `target_pids` 에 한 조각의 파트를 다 적어도 같다.
- **적지 않은 칸은 지난번 값** — `at` · `align` 을 다 빼면 조각의 원점이 지난번 자리로 간다. `angle` · 단위도 빼면 지난번 값이다. 쓴 값은 콘솔과 보고서의 `reused` 에 나온다.
  부품 앱이 원점을 그대로 두어야 자리가 맞는다. `angle` 만 적으면 지난번 축 둘레로 돈다.
- **그 뒤로 움직인 조각** — 적어 둔 절점 셋으로 지금 자리를 잰다. 옮겨졌으면 멈추고 지금 자리에 넣을 `at` 값을 말한다. 돌려졌거나 모양이 바뀌었으면 `at`(또는 `align`)과 `angle` 을
  **함께** 적어야 한다. 반 바퀴 돌린 조각은 상자가 그대로라 상자로는 알 수 없고, `align` 만 적으면 지난번 각도로 들어가기 때문이다.
- **단위가 바뀐 새 판** — 지난번 단위로 바꾼 밀도가 옛 조각과 250 배 넘게 다르면 멈춘다. 새 판의 단위를 적는다.
- **이름이 같으면 번호를 물려받는다** — 옛 조각의 `*SET_SEGMENT_TITLE` 「TOP」 이 1003 번이었으면 새 판의 「TOP」 도 1003 번이다. 파트(`*PART` 의 제목) · 섹션 · 재질 · 세트 · 곡선이 모두
  그렇다. 그래서 조각 밖에서 그 번호를 적은 접촉 · 구속 · 하중 · 이력은 손대지 않아도 새 판에 이어진다. 이름이 겹치는 것은 수가 같을 때 번호 순서대로 잇는다.
  옛 조각과 새 판에 파트가 하나씩이면 제목이 달라도 같은 파트로 본다. 나머지는 새 번호를 받는다.
  - 이름은 대소문자와 빈칸의 수를 가리지 않는다. 「TOP」 과 「Top」 을 따로 쓰는 조각이면 가린다.
  - 종류도 같아야 한다. 섹션은 키워드가, 재질은 강체인지 아닌지가, 곡선은 곡선 · 표 · 함수의 구분이 같아야 잇는다.
  - 세트는 종류마다 번호를 따로 센다. 세그먼트 세트 5 와 절점 세트 5 는 다른 것이라 이름도 따로 잇는다. 보고서의 `kept_ids` 도 `segment_set` · `node_set` · `part_set` 처럼 나뉘어 있고,
    조각의 번호 → 덱의 번호로 적는다.
- **새로 생긴 파트** — 옛 조각의 파트를 **모두** 담은 세트와 모두에게 같은 값을 준 카드(감쇠 · 중력 · 초기 속도 — 파트마다 따로 적었어도 같다)에는 함께 넣는다. 골라 적은 자리에는 넣지 않고 어느
  줄인지 경고한다. 인클루드 안의 줄도 본다. 번호 범위로 적은 세트가 새 파트를 저절로 담게 되면 그것도 말한다.
- **맞는 제목이 하나도 없을 때** — 옛 파트를 모두 적은 자리만 새 파트 모두로 옮긴다. 몇 개만 골라 적은 자리가 있으면 멈춘다.
- **경고하고 쓰는 것** — 보고서의 `warnings` 에도 있다.
  - 넣은 뒤에 그 조각의 카드를 고쳤다(재질 값을 바꿨다). 새 판의 값으로 돌아가므로 어느 키워드인지 말한다.
  - 입력 덱에서 아무것도 가리키지 않던 번호가 새 조각의 것에 걸렸다. 그 줄과 이름을 말한다. 새로 생긴 파트가 그런 번호를 받을 때도 같다.
  - 칸 뜻을 모르는 카드에 없어진 세트 · 곡선 · 접촉과 같은 수가 있다.
- **묶는 접촉** — `at` 을 새로 적어 조각을 옮기거나 새 판이 얇아지면 전에 걸어 둔 묶는 접촉의 두 면이 벌어질 수 있다. 묶일 절점이 하나도 없으면 경고한다(55.5).
- **멈추는 자리** — 어느 자리인지 목록으로 말하고 쓰지 않는다. 마지막 `[ERROR]` 줄에도 첫 자리의 줄 번호와 할 일이 있다. 카드가 번호를 `&매개변수` 로 적었으면 그 값으로 본다(`40.0` 은 40 이다).
    값을 단정할 수 없으면 — `*PARAMETER_EXPRESSION` 의 식, 정의마다 값이 다른 이름 — 멈추지 않고 그 줄을 「확인 안 함」(`maybe`) 으로 센다.
  - 고른 파트가 새 판에 없다. 이름이 겹치는 파트의 수가 달라졌는데 그 가운데 일부만 적은 줄이 있다.
  - 조각 밖의 카드가 쓰는 세트 · 곡선 · 재질 · 섹션 · 모래시계 · 열 재질 · 접촉이 새 판에 없다. 새 판에 있는 번호와 이름을 함께 말한다. 이름(`_TITLE`)이 없는 카드는 이을 길이 없어 늘 여기 걸린다.
  - 이름은 같은데 종류가 다르다. 접촉 번호는 `_ID` 카드의 제목으로 잇는다.
  - 강체였던 파트가 새 판에서 변형체가 됐는데 강제 운동 · 강체 묶기처럼 강체에만 쓰는 카드가 그 파트를 적었다.
  - 인클루드가 그 파트에 `*MAT_ADD_THERMAL_EXPANSION` 을 주는데 새 판도 가져온다. 한 파트에 열팽창이 둘이 된다. 재질의 `*MAT_ADD_EROSION` 도 같다.
  - 사람이 표시 줄 **사이에** 카드를 넣었다. 함께 지워지므로 「(끝)」 줄 아래로 옮기라고 한다.
  - 넣은 뒤 요소의 파트를 바꿨다. 같은 이름으로 두 번 넣어 어느 것인지 모른다. 다른 도구가 주석을 지워 표시가 없다. 이때는 `target_pids` 로 파트를 적는다.
    표시 줄의 일부만 남았으면 그렇게 말한다.

인클루드에 제 `*KEYWORD` 가 있으면(LONG=Y · I10=Y) 그 파일은 그 폭으로 읽고, 없으면 주 덱의 폭으로 읽는다.

### 55.9 자리 여럿을 한 번에 — `slots`

세트의 자리마다 부품 앱의 상세를 넣을지 말지를 고르는 덱에 쓴다. 원래 덱에서 **켠 자리만** 바꾼다.

```yaml
model: phone.k              # 원래 덱(모두 끈 덱)
output: phone_on
deck_units: t-mm-s          # 자리마다 fragment_units 를 적을 때만
slots:
  - slot: battery           # 자리의 이름 — 보고서에서 찾는 열쇠다
    fragment: battery_full.k
    target_pid: 12
    at: [0, 0, 0]
    fragment_units: t-mm-s
  - slot: board
    fragment: pcb.k
    fragment_extra: pcb_warpage.k
    target_pids: [40, 41]
    at: [90, 96, 7.44]
    angle: 90
    fragment_units: kg-mm-ms
```

- 적은 차례대로 넣는다. 결과는 하나씩 따로 넣은 덱과 바이트까지 같다. **같은 설정이면 같은 덱**이고, 차례를 바꾸면 새 번호가 달라진다.
- 한 자리라도 넣지 못하면 덱도 보고서도 쓰지 않는다(종료 코드 1). 거절 글의 앞에 자리의 이름이 있다. 둘째 자리부터 나오는 줄 번호는 앞 자리들을 바꾼 덱의 것이다.
- 넣은 조각의 상자가 비운 부품의 상자와 만나지 않으면 거절한다. 그 자리의 상세가 아니거나 단위가 틀린 것이다(맨 위에 조각 하나를 적을 때는 경고만 한다).
- `fragment_units` · `deck_units` 를 적었는데 재질 밀도의 가운데 값이 그 단위로 20 ~ 25,000 kg/m³ 밖이면 거절한다(실제 재질이 아니다 — 단위를 잘못 적으면 1000 배씩 어긋난다). 정말 그런 재질이면 조각을 하나씩 넣는다. 맨 위에 조각 하나를 적을 때는 적은 단위를 따지지 않는다.
- 끈 자리(적지 않은 부품)의 부품 · 요소 · 절점 · 섹션 · 재질은 한 글자도 바뀌지 않는다. 여러 부품을 함께 적은 접촉 · 세트 · 초기 속도는 켠 부품의 번호만 바뀐다.
- 켰던 자리를 끄는 명령은 없다. 원래 덱에서 켤 자리만 적어 다시 짓는다. 모두 끄면 원래 덱을 그대로 쓴다.
- 두 자리가 파트 번호 하나를 나눠 쓰면 거절한다. 한 자리만 바꿀 수 없기 때문이다. `target_fragment` 와는 함께 쓰지 않는다.
- **새 파트의 번호는 함께 켠 자리에 따라 달라진다.** 구성이 다른 덱끼리 견줄 때는 자리의 이름과 파트의 제목으로 짝을 찾는다.
- 보고서는 `{"format": "kooremapper.place_fragment_slots", "slots": [{"slot": 이름, "result": 자리 하나의 보고서}, …]}` 이다. 줄 번호(`line`)는 원래 덱을 읽은 첫 자리에만 있고 나머지는 `null` 이다.

회귀 `tools/regress/test_place_fragment_slots.py`.

회귀 `tools/regress/test_place_fragment.py`(손으로 지은 덱과 손 계산) · `tools/regress/test_foam_reference.py`(55.7). 전화기 덱에 실제 앱 조각 셋(열 · 자석 · 패키지)을 차례로 넣은 결과는 따로 짠 스크립트의 결과와
절점 자리 19,344 개 · 파트 97 개의 질량과 상자가 모두 같았다(2026-12-25).

## 56. `pressmap` — 겹쳐 그려진 층을 자리마다 누르고 초기응력을 적기

```
KooRemapper pressmap <config.yaml>
```

```yaml
model: deck.k
output: pressed.k
drawn: free                 # 그려진 두께가 눌리지 않은 자유 두께다
seats:
  - {name: seat1, hard: [10, 50], order: [20, 30, 40], normal: auto}
layers:
  - {pid: 20, law: {modulus_MPa: 1.0}, method: stress}
  - {pid: 30, law: {curve: foam.csv}, method: refgeom}
  - {pid: 40, law: {modulus_MPa: 1.0}, method: stress}
```

CAD 는 폼 · 테이프를 눌리지 않은 두께로 그려 단단한 부품과 겹쳐 둔다. 그대로 풀면 첫 걸음에 튀거나 겹침이 틈으로 남는다. 자리마다 남은 높이가 달라 파트 하나를 한 비율로
줄일 수도 없다. 이 op 은 층의 두께 방향 절점 줄마다 두 단단한 면 사이의 높이를 재고, 층들이 같은 압력을 지는 두께를 구해 절점을 옮긴 뒤 그 압력을 초기 상태로 적는다.

예제는 `examples/pressmap/` 이다. 0.05 · 0.30 · 0.05 mm 를 0.30 mm 자리에 넣어 압력 1/7 MPa, 테이프 14.29 %, 폼 28.57 % 가 된다.

### 56.1 설정 칸

| 칸 | 뜻 |
|---|---|
| `model` · `output` | 덱과 산출. 덱에 `*INCLUDE` 가 있으면 산출은 덱과 같은 폴더여야 한다 |
| `drawn` | **꼭 적는다.** `free` — 그려진 두께가 눌리지 않은 자유 두께. `installed` — 이미 끼운 두께(56.5). 없으면 종료 코드 1 이다. 겹침이 있다고 자유로 짐작하지 않는다 |
| `source` | `deck`(기본) — 덱의 단단한 면에서 높이를 잰다. `setinstall` — 설치 정보 묶음의 `columns.csv` 를 쓴다(56.6) |
| `setinstall` | 묶음(zip 또는 풀린 폴더). `source: deck` 에서 주면 두 높이를 견줘 차이를 적는다 |
| `part_map` | 묶음의 파트에 덱 번호(`deck_pids`)가 없을 때만 — `{part: <묶음의 path 나 key>, pid: 20}` 의 목록 |
| `seats[].hard` | `[아래, 위]` 의 단단한 파트. 한쪽에 여럿이면 `[[10, 11], [50]]` |
| `seats[].order` | 그 자리의 층을 아래 → 위로. 비우면 겹치지 않은 곳의 차례에서 정하고, 못 정하면 거절한다. 층이 얇은 단단한 판을 넘어가 그려져 있으면 어느 쪽 자리의 층인지 알 수 없어 꼭 적는다 |
| `seats[].normal` | `auto`(기본) 또는 `[nx, ny, nz]`(아래 → 위). 아래와 위가 같은 파트면 적어야 한다 |
| `layers[].law` | `{modulus_MPa: E}`(직선) 또는 `{curve: 파일.csv}` 하나 |
| `layers[].method` | `stress`(기본) 또는 `refgeom`(56.4) |
| `layers[].part_uid` | (선택) 부품 앱의 번호. 이력의 `parts[].part_uid` 에 그대로 남는다. 없으면 설치 정보의 번호를 쓰고, 둘이 다르면 경고하고 둘 다 적는다 |
| `layers[].role` | `thin` — 두께가 그대로인 층(필름 · 강판). 셸이어도 된다. 따라 움직이기만 한다 |
| `layers[].free_thickness_mm` | `drawn: installed` 에서 무른 층마다 필요하다 |
| `extra_gap_mm` | 눌리는 자리마다 그만큼 더 눌러 위 단단한 면과의 사이에 여유 틈을 남긴다(기본 0). `free` 에서만 |
| `blend_mm` | 덮이지 않은 쪽으로 이 거리까지 눌림을 줄여 간다(기본 0 — 덮이지 않은 곳은 그대로). `free` 에서만 |
| `limits` | `max_pressure_MPa`(5) · `min_thickness_ratio`(0.3) · `min_jacobian`(0.3). 넘으면 거절한다 |
| `flatten_includes` | 옮길 절점이나 켤 재질이 인클루드 안에 있을 때 `true` |

압축 곡선 CSV 의 머리글은 `compressive_strain,pressure_MPa`, 첫 줄은 `0,0`, 두 칸 모두 늘기만 한다. 곡선의 끝을 넘으면 늘려 읽지 않고 거절한다.

### 56.2 셈

- 눌림량 C = Σ(자유 두께) − 자리 높이. 압력 p 는 Σ tᵢ·εᵢ(p) = C 의 근이다. `thin` 층은 ε = 0 이다.
- 층 안의 절점은 자유 상태의 비율을 지킨다. 절점은 두께 방향 줄을 따라서만 움직이고, 두께와 높이는 면에 수직으로 잰 값이다. 절점 · 요소 번호는 바뀌지 않는다.
- C ≤ 0 인 자리(틈)는 누르지 않고 응력도 적지 않는다. 단단한 면과 겹쳐 그려진 층은 겹치지 않는 자리까지 밀어 놓는다.
- 자리 밖으로 삐져나온 곳은 그대로 둔다. 바로 곁의 요소는 한쪽 절점만 눌린다. 완만히 잇고 싶으면 `blend_mm` 를 준다.
- 두께 방향은 절점 줄에서 찾는다. 원통에 감긴 테이프처럼 굽은 판도 절점마다 제 법선을 쓴다. 층의 메시는 두께 방향으로 쌓은 육면체 · 쐐기(또는 거기서 나눈 사면체)여야 한다.
- 누른 뒤 겹침을 다시 재서 가장 큰 값을 보고의 `residual_overlap` 에 적는다. 0.001 mm 를 넘으면 경고한다. 단단한 면의 굴곡보다 층의 메시가 성기면 절점 사이가 겹친다.
- 자리 안에 `hard` 에도 `layers` 에도 없는 파트가 있으면 그 두께를 빼고 셈하고, 경고와 이력의 가정에 적는다.

### 56.3 초기응력

`method: stress` 는 `*INITIAL_STRESS_SOLID` 에 σ = −p(n⊗n) 을 전역 성분으로 적는다. 압축은 **음수**다. 옆으로 막혀 생기는 응력은 적지 않는다(한 축 근사).

- 적분점 수는 `*SECTION_SOLID` 의 ELFORM 과 요소의 꼴에 맞춘다. 정식의 점 수를 모르면 거절한다(`unknown_elform`).
- 눌림이 요소 안에서 다르면 적분점마다 그 자리의 압축률에서 압력을 읽는다.
- 한 요소에는 한 방법만 쓴다. 이미 초기응력이나 기준 형상이 있는 요소가 있으면 거절한다.
- `*CONTROL_SOLID` 의 FMATRX 가 2 면 고무 · 폼 재질 여럿이 이 카드를 무시한다(Vol_I). 경고하고 `refgeom` 을 권한다.

### 56.4 기준 형상

`method: refgeom` 은 응력 대신 `*INITIAL_FOAM_REFERENCE_GEOMETRY` 에 그 파트의 자유 좌표를 적고 재질의 REF 칸을 1 로 켠다. 응력은 솔버가 재질 식으로 낸다. 폼에는 이쪽이 맞는 경우가 많다.

- 솔리드 정식 1 · 2 · 10 · 15 에서만 듣는다(Vol_I). 다른 정식이면 거절한다.
- REF 칸이 있는 재질만 받는다. 모르는 재질이면 이름을 대고 거절한다.
- 같은 재질을 `stress` 층과 함께 쓰면 거절한다. 스위치를 켜면 그 층의 초기응력이 무시되기 때문이다.

### 56.5 이미 끼운 두께로 그려진 덱

`drawn: installed` 면 덱의 메시가 곧 설치 형상이다. 층마다 `free_thickness_mm` 를 받아 압축률을 구하고, 덱의 절점은 옮기지 않은 채 초기 상태만 적는다. 층을 자유 두께로 부풀린 메시는
`<output>_free.k` 로 따로 낸다. 그 메시를 `drawn: free` 로 다시 누르면 원래 덱이 된다.

### 56.6 설치 정보 묶음

`setinstall/1` 묶음은 `setinstall.json` 과 `columns.csv` 다. `source: setinstall` 이면 절점마다 가장 가까운 자리의 층 순서와 높이를 쓴다. 가장 가까운 자리가 격자의 1.5 배보다 멀면
덮이지 않은 것으로 본다. 묶음의 두께 기준(`thickness_basis`)이 `drawn` 과 다르면 멈추고 둘 다 보여 준다.
묶음이 고른 아래와 `hard` 에 적은 아래가 반대여도 뒤집어 읽는다. 다만 `normal` 을 적었으면 그 방향과 `hard` 의 아래 → 위가 맞아야 한다.

### 56.7 산출

| 파일 | 내용 |
|---|---|
| `<output>.k` | 누른 덱(`installed` 면 원래 덱). `*END` 앞에 `*INCLUDE <output>_prestress.k` 가 있다 |
| `<output>_prestress.k` | 초기 상태 카드 |
| `<output>_free.k` | `drawn: installed` 일 때의 자유 메시 |
| `<output>_pressmap.csv` | 절점 줄마다의 자리 · 법선 · 상태(`pressed` · `gap` · `uncovered` · `blended`) · 두께 · 압력 |
| `<output>_pressmap.json` | 보고 — 자리와 층마다의 최소 · 중앙 · 최대, 힘, 남은 겹침, 야코비안, 거절 까닭, 경고 |
| `<output>.prestress.json` | 이력 `prestress.manifest/1` — 입력 지문 · 재질 카드 지문 · 메시 지문 · 가정. `prestressgate` 가 읽는다 |

`<output>_prestress.k` 를 함께 옮기지 않으면 초기응력 없이 풀린다. 그래서 해석 앞에 `prestressgate`(§57)를 돌린다.

이력의 재질은 모두 `verified: false` 다. 설정에 적은 압축 법칙이 재질 카드와 같은 힘을 내는지, 솔버가 적은 응력을 그대로 받는지는 이 op 이 확인하지 않는다. 풀어서 확인하기 전까지는
짐작한 값이고, 그 사실이 `assumptions` 에 남는다.

### 56.8 종료 코드

| 코드 | 뜻 |
|---|---|
| 0 | 됐다 |
| 1 | 입력이 틀렸다(칸 · 파일 · 두께 기준) |
| 2 | 내부 오류 |
| 3 | 대상이 없다 — 적은 파트에 요소가 없거나(`no_part`) 두 단단한 파트 사이에 층이 없거나(`no_target`) 눌린 자리가 하나도 없다(`no_pressure`) |
| 4 | 거절 — 아래 표 |
| 5 | 만든 덱이 스스로 한 검사(§57 과 같은 셈)에 걸렸다 |

0 이 아니면 덱을 남기지 않는다. 3 · 4 · 5 는 보고 `<output>_pressmap.json` 만 쓴다. 까닭은 `[ERROR]` 줄과 보고의 `refusals[].code` 에 있다.

| `refusals[].code` | 까닭 |
|---|---|
| `hard_overlap` · `no_soft` | 단단한 것끼리 겹쳤다 · 눌릴 층이 없는데 두께가 자리보다 크다 |
| `pressure_limit` · `thickness_ratio` · `curve_end` · `jacobian` | 한도를 넘었다 |
| `order_unknown` · `order_conflict` · `two_seats` · `unknown_layer` | 층의 차례나 자리를 정하지 못했다 |
| `no_columns` · `thickness_direction` | 두께 방향 절점 줄이 서지 않는다 |
| `inverted` | 층이나 단단한 파트의 솔리드 요소가 뒤집혀 있다. 어느 쪽이 속인지 알 수 없다 |
| `shell_soft` · `second_order` · `mixed_part` · `shell_thickness` · `unknown_elform` | 다루지 못하는 요소다 |
| `already_prestressed` · `already_refgeom` · `shared_material` · `refgeom_material` · `refgeom_elform` · `no_material` | 초기 상태를 적을 수 없다 |
| `shared_node` | 층이 아닌 요소와 절점을 나눠 쓴다. 그 요소까지 끌려간다 |
| `node_in_include` · `material_in_include` | 고칠 줄이 인클루드 안에 있다 — `flatten_includes: true` |

회귀 `tools/regress/test_pressmap.py`.

## 57. `prestressgate` — 초기응력이 이력과 맞는지 해석 앞에서 보기

```
KooRemapper prestressgate <config.yaml>
```

```yaml
model: run.k                        # 실제로 풀 덱. 인클루드까지 읽는다
manifest: pressed.prestress.json    # pressmap 이 낸 이력
# setinstall: cad.zip               # (선택) 지금의 설치 정보 — 이력이 본 것과 지문을 견준다
# report: gate.json                 # (선택) 보고의 자리. 기본 <model>_prestressgate.json
```

예제는 `examples/prestressgate/` 다(§56 예제의 산출).

초기응력 파일은 덱에서 따로 떨어진 인클루드라 빠져도 해석은 돈다. 재질이나 메시를 바꾼 뒤 옛 초기응력을 그대로 쓰는 일도 생긴다. 이 op 은 덱을 고치지 않고 맞는지만 본다.
맞으면 0, 걸리면 5, 읽지 못하면 1 이다.

| `blocks[].code` | 막는 까닭 |
|---|---|
| `count_mismatch` | 초기응력 · 기준 형상을 가진 요소의 수가 이력과 다르다(파일이 빠졌다) |
| `stress_twice` | 한 요소에 초기응력이 두 번 적혔다 |
| `stress_and_refgeom` | 한 요소에 초기응력과 기준 형상이 함께 있다 |
| `points_mismatch` | 적분점 수가 요소 정식과 다르다 |
| `material_changed` | 재질 카드의 값이나 파트의 재질 번호가 바뀌었다(주석 · 빈칸 · 카드 뒤의 글은 보지 않는다) |
| `mesh_changed` | 그 요소들의 연결이나 좌표가 1e-6 mm 넘게 다르다 |
| `stale` | 설치 정보가 초기응력을 만든 뒤에 바뀌었다 |
| `assumption_missing` | 확인하지 못한 재질 · 직선으로 본 법칙인데 이력의 가정에 없다 |

막지 않고 알리는 것도 있다. 요소까지 읽지 못한 초기응력 카드(세트로 적은 것), 읽지 못한 인클루드, 초기응력 파일의 글이 만들 때와 다른 것, 이완 판정을
통과한 기록이 없는 상태를 옮긴 덱이다. 재질이 가리키는 곡선
(`*DEFINE_CURVE`)의 점은 재질 카드의 지문에 들지 않아, 곡선만 바꾸면 잡지 못한다.

회귀 `tools/regress/test_prestressgate.py`.

---

## 58. `relaxbundle` — 이완 전: 눌린 부품만 잘라 균형을 푸는 작은 덱

누른 응력은 부품마다 따로 셈한 값이라 이웃과 균형이 맞지 않는다. 낙하 덱에 그대로 넣으면 첫머리에 부품이 튄다. 그래서 떨어뜨리기 전에 한 번 풀어 균형을 맞춘다.
세 명령이 차례로 한다.

```
relaxbundle (자르기)  →  LS-DYNA (풀기)  →  relaxjudge (정말 풀렸나 · §59)  →  statetransfer (풀린 상태를 낙하 덱에 · §60)
```

`relax`(§31)는 다른 명령이다 — 덱 전체에 동적 이완 카드를 넣고 뺀다. `relaxbundle` 은 덱을 고치지 않고 작은 덱을 새로 낸다.

```bash
KooRemapper relaxbundle <config.yaml>
```

```yaml
model: full_pressed.k                   # 누른 전체 덱
core: [20, 30, 40]                      # 눌린 부품
neighbors: {rings: 1, touching: true}   # 닿는 이웃을 몇 겹
fix_far_boundary: true                  # 떼어 낸 자리를 고정
solver: implicit                        # implicit | explicit
relax_time: auto                        # 초도 된다
contact: {tied_install: as_sliding}     # 눌러 넣으며 붙는 짝은 풀 때 일반 접촉으로. keep 도 된다
output: bundle/                         # bundle/bundle.k · bundle/bundle.json
```

예제는 `examples/relaxbundle/` 다. 나머지 키는 아래 표에 있다.

| 키 | 뜻 |
|----|----|
| `neighbors.gap` | 닿았다고 볼 틈(덱의 길이 단위). 기본 `auto` — 0.05 와, 눌린 부품 둘레의 가장 얇은 층 두께의 0.3 배 가운데 작은 쪽. 테이프 너머의 부품까지 닿은 것으로 세지 않으려는 것이다. 셸은 두께의 반을 더한다 |
| `neighbors.exclude` | 넣지 않을 이웃. 뺀 것은 경고한다 |
| `damping` | 명시적 이완의 감쇠(기본 0.995). 0.995 를 넘으면 거절한다 — 1 에 가까우면 가라앉지 않고 무너진다 |
| `tolerance` | 명시적 이완의 수렴 허용값(기본 1e-4) |
| `contact.install_cids` | 일반 접촉으로 풀 묶는 접촉의 번호. 적으면 부품으로 찾지 않는다 |
| `contact.friction` | 묶는 접촉에 마찰 계수가 없을 때 쓰는 값(기본 0.2). 어림이라 `assumptions` 에 적는다 |
| `initial` | 덱이 아직 끌어오지 않은 초기응력 · 기준 형상 파일(하나 또는 목록) |

### 58.1 무엇을 자르나

- 이웃은 절점을 나누는 부품, 강체 구속이나 묶는 접촉으로 이어진 부품, `neighbors.gap` 안에서 면이 넓이로 겹치는 부품이다. 모서리만 맞댄 것은 닿은 것이 아니다.
  `rings` 겹까지 넓힌다.
- 절점 · 요소 · 파트 · 재질 · 접촉 번호는 원래 덱 그대로다. 남긴 줄은 글자도 그대로다.
- 접촉은 두 쪽이 다 안에 있으면 빠짐없이 가져온다. 형마다 원래 덱의 수 · 두 쪽이 안쪽인 수 · 묶음의 수를 `contact_counts` 에 적고, 낸 덱을 되읽어 다시 센다. 면이 어느 파트인지
  풀지 못하는 접촉이 있으면 멈춘다(4). 번호가 없는 접촉에는 번호를 단다 — `relaxjudge` 가 rcforc 의 줄과 짝짓는 데 쓴다.
- 눌린 부품과 이웃을 묶는 접촉은 일반 접촉으로 바꾼다. 묶인 채로는 미끄러져 균형을 찾지 못하기 때문이다. 낙하 덱의 접촉은 건드리지 않는다. 눌린 부품끼리 묶인 것은 그대로 둔다.
  한 접촉이 두 뜻을 함께 가지면 정하지 않고 멈춘다(4) — `install_cids` 에 적는다.
- 초기응력(`*INITIAL_STRESS_SOLID` · `_SHELL` · `_TSHELL`)과 `*INITIAL_FOAM_REFERENCE_GEOMETRY` 는 묶음의 요소 · 절점에 걸린 줄만 가져온다. 하나도 없으면 경고한다.
- 중력 · 하중 · 속도 · 바닥 · 감쇠 · 원래의 풀이와 출력 설정은 뺀다. 무엇을 왜 뺐는지 `dropped` 에 적는다. 옮기는 법을 정하지 않은 카드는 경고도 한다.

### 58.2 떼어 낸 자리와 떠 있는 부품

`fix_far_boundary: true` 면 셋을 고정한다. 뺀 부품과 절점을 나누던 곳, 밖의 부품까지 묶던 구속의 절점, 가장 바깥 겹 부품에서 안쪽과 닿는 면의 반대쪽 겉이다.
강체는 절점이 아니라 `*MAT_RIGID` 의 구속 칸으로 고정한다. 다른 부품도 쓰는 강체 재질이면 한 벌을 베껴 쓴다.
고정한 자리가 눌린 부품에서 이웃 두께의 5 배보다 가까우면 경고한다 — 이웃이 휘어 주지 못해 힘이 커진다. `neighbors.rings` 를 늘린다.

묶이지도 닿지도 고정되지도 않은 부품이 있으면 이름을 대고 멈춘다(4). 서로는 이어졌지만 고정된 자리에 닿지 않는 덩어리도 같다.

### 58.3 풀이

- `implicit` (기본) — 정적으로 푼다. 처음 절반은 안정화 스프링을 함께 쓰고, 그 뒤 절반은 스프링 없이 푼다. `*CONTROL_IMPLICIT_STABILIZATION` 은 TEND 에 이르러야 스프링이 걷히므로 끝나기 전에
  걷히게 적는다.
- `explicit` — 동적 이완이다. 이완하는 동안에도 이력을 내도록 IDRFLG 를 -1 로 적고, 끝난 뒤 감쇠 없이 잠깐 더 흘린다.
- `relax_time: auto` 는 부품마다 가장 느린 움직임을 어림해 정한다. 값과 식은 `solve.estimate` 에 있다. E 는 재질 카드의 값이고, 시험 곡선으로 준 폼 · 고무는 곡선의 처음 기울기,
  점탄성은 순간 탄성이다. 눌려 단단해진 몫은 넣지 않아 실제보다 느리게(길게) 어림한다.

```
omega^2 = k E h^2 / (12 (1 - nu^2) rho L^4) + 받치는 이웃마다 (맞닿은 몫 x E / h) / (rho h)
          다 받쳐진 층은 k = 500.564 · L = 길이, 일부만 받쳐진 것은 k = 12.362(외팔보) · L = 받쳐지지 않은 길이 · 받침 항 없음
tau     = max((1 - damping) / (omega^2 dt), 2 dt / (1 - damping))
시간    = 5 tau
```

백만 걸음이 넘으면 멈추고 암시적으로 풀라고 말한다(4). 적은 `relax_time` 이 어림보다 짧으면 얼마나 풀리는지 경고한다.

끝난 상태는 `*INTERFACE_SPRINGBACK_LSDYNA` 가 묶음의 전 파트를 담은 세트로 낸다(`dynain`). glstat · matsum · rcforc · nodout 은 글로도 낸다(BINARY 3).

### 58.4 끝 코드와 기록

| 코드 | 뜻 |
|----|----|
| 0 | 됨 |
| 1 | 설정이나 입력이 틀림(모르는 키도) |
| 2 | 내부 오류 |
| 3 | 적은 부품 · 접촉이 덱에 없음 |
| 4 | 거절 — 떠 있는 부품 · 풀지 못하는 접촉이나 세트 · 두 뜻의 묶는 접촉 · 너무 긴 어림 · 새로 낼 번호가 정수 상한(곡선은 999999999)을 넘는 덱 |
| 5 | 낸 덱을 되읽으니 뜻한 것과 다름 |

까닭은 stderr 의 `[ERROR]` 줄에 있다. 0 이 아니면 덱을 쓰지 않는다. 3 이상이면 `bundle.json` 은 쓰고 `status` 를 `refused` 나 `failed` 로 적는다. 앞서 낸 `bundle.k` 는 지우지 않는다.

**LS-DYNA 로 돌려 확인하지 못했다(2026-12-27).** 풀이 카드는 설명서(R16)의 카드 표를 따랐다. 솔리드 요소가 카드에 적은 응력에서 시작하는지 재 본 기록도 없다 — 첫 상태의 응력을 덱의 값과
견주십시오. 회귀 `tools/regress/test_relaxbundle.py` 는 손으로 지은 적층 덱과 손 계산으로 본다.

---

## 59. `relaxjudge` — 이완 뒤: 정말 풀렸나

「정상 종료」 는 풀렸다는 뜻이 아니다. 끝 시각에서 끊겨 아직 움직이는 상태도 정상 종료로 끝나고, 감쇠가 약하면 가라앉다가 다시 움직인다. 그래서 수렴 숫자 하나로 정하지 않는다.

```yaml
results: run/                     # 솔버의 출력 폴더
bundle: bundle/bundle.json        # relaxbundle 의 기록(선택 — 풀이 · 허용값 · 접촉의 부품을 안다)
manifest: part.prestress.json     # 누른 단계의 이력(선택 — 압력과 두께를 본다)
limits: {drift: 0.001}            # 기준을 바꾼다(선택)
output: judge.json                # 기본 relaxjudge.json
```

예제는 `examples/relaxjudge/` 다.

| 검사 | 보는 것 | 기본 기준 | 읽는 파일 |
|----|----|----|----|
| `ended` | 수렴으로 끝났나, 끝 시각에서 끊겼나, 오류인가 | — | messag · mes0000 · d3hsp · relax |
| `energy_ratio` | 운동에너지 ÷ 내부에너지 | 0.01 | glstat |
| `energy_rise` | 왜곡 운동에너지가 바닥에서 몇 배나 다시 오르나(명시적만) | 3 | relax, 없으면 matsum |
| `drift` | 마지막 20 % 의 절점 이동 | 0.001 | nodout |
| `force_change` | 마지막 20 % 의 접촉 반력 변화 | 0.03 | rcforc |
| `pressure` | 접촉 압력과 기둥 모델 압력의 차(이력이 있을 때) | 0.05 | rcforc |
| `thickness` | 풀린 두께와 누른 두께의 차(이력이 있을 때) | 0.01 | dynain |

- 하나라도 넘으면 **불합격**(끝 코드 5). 끝 시각에서 끝난 풀이는 나머지를 모두 지나야 합격이다.
- 볼 출력이 없거나 짧으면 합격이 아니라 **판정 못 함**(끝 코드 3)이다. 무엇이 없는지 말한다.
- 이진(d3plot · binout)은 읽지 않는다. binout 만 있으면 글로 내는 법을 말한다.
- 이완 동안의 이력이 없으면 이완 뒤 감쇠 없이 흘린 구간으로 본다. 가장 느린 움직임의 반 주기를 덮을 때만이고, 아니면 판정 못 함이다.
- 이력을 주면 판정을 `judge` 칸에 넣은 새 이력을 산출 옆에 낸다. 합격이면 `state` 가 `relaxed` 다.

출력의 꼴은 LS-DYNA R13 · R16.1 이 낸 실제 파일의 칸과 맞췄다. 옛 rcforc 의 slave / master 글자와 오류로 끝난 글의 꼴은 짐작이다. IDRFLG -1 일 때 이완 동안의 이력이 글 파일에도 나오는지는
확인하지 못했다 — 나오지 않으면 판정 못 함이 된다. 회귀 `tools/regress/test_relaxjudge.py`.

---

## 60. `statetransfer` — 판정 뒤: 풀린 상태를 낙하 덱에

dynain 을 통째로 `*INCLUDE` 하면 절점과 요소가 두 번 정의된다. 이 명령은 고른 부품에 필요한 것만 번호로 옮긴다.

```yaml
model: drop.k                     # 상태를 받을 낙하 덱(이완한 것과 같은 메시)
dynain: run/dynain
parts: [20, 30, 40]               # 여기 없는 부품은 그대로 둔다
output: drop_relaxed.k
rotate: {axis: [0, 0, 1], angle: 90}   # 자세가 다르면(선택). matrix(아홉 수) · center · translate 도
manifest: judge.prestress.json    # 선택 — state 가 applied 인 새 이력을 낸다
```

예제는 `examples/statetransfer/` 다.

- 그 부품의 `*NODE` 줄에 풀린 좌표를 적고, 응력과 이력 변수를 `*INITIAL_STRESS_SOLID` 로 적는다. 덱에 이미 있던 그 요소의 응력은 바꾸고 수를 적는다.
- 기준 형상을 가진 부품은 응력 대신 `*INITIAL_FOAM_REFERENCE_GEOMETRY` 줄을 옮긴다. 줄이 dynain 에도 덱에도 없으면 `reference` 에 파일을 준다. 한 부품의 일부 요소만 줄을 가졌으면 거절한다.
- 강체의 절점, 고르지 않은 부품, 다른 카드는 글자까지 그대로다. dynain 의 `*NODE` · `*ELEMENT` 는 옮기지 않는다.
- `rotate` 가 있으면 좌표 · 기준 형상과 함께 응력 텐서도 돌린다(R S R^T). 이력 변수가 있는 카드는 돌릴 수 없는 텐서가 섞여 있을 수 있어 거절한다. `history: keep` 이면 돌리지 않은 채 옮긴다.
- 짝은 요소 번호로 찾고 파트와 절점이 같아야 한다. 짝 없는 요소 · 바뀐 연결은 거절한다(4). `unmatched: allow` 면 짝 없는 요소를 덱에 있던 그대로 두고 센다.
- 이동이 `max_shift`(기본 — 옮길 부품 크기의 1/10)보다 크면 거절한다. 자세나 메시가 다른 덱이다.
- 수는 고정 폭으로 읽는다. 붙은 수(`-1.234E-03-2.345E+02`)도 바르게 읽는다.
- `manifest` 를 주면 읽은 파일을 `inputs` 에 더하고(앞 단계의 것은 지키고), 이력에 없던 부품을 옮겼으면 `parts` 에 더하고, 메시 지문을 새 좌표로 다시 잰다.
- 이력의 이완 판정이 불합격이면 옮기지 않는다(4). 판정을 못 했거나 하지 않았으면 경고하고 옮기며, 관문(`prestressgate`)도 그 덱에서 같은 말을 한다.
- 셸 · 두께 셸 · 보의 응력은 옮기지 않는다. 그런 요소가 있는 부품은 거절하고, `unmatched: allow` 면 좌표만 옮긴다.

보고 `<output>.statetransfer.json` 에 dynain 의 요소 수 · 옮긴 수 · 바꾼 수 · 버린 수(다른 부품) · 짝 없는 수 · 덱의 요소 수가 있다. `read_by_solver` 는 늘 비어 있다 — 솔버가 카드를 몇 개 받아들였는지는
솔버의 출력만 안다. 끝 코드는 §58.4 와 같다. 회귀 `tools/regress/test_statetransfer.py`.
