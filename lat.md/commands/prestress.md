# prestress — reference → deformed strain/stress + dynain (§6)

Source: [main.cpp](../../src/main.cpp), [[modules/analysis#Module: src/analysis/]]
Manual: [`KooRemapper_Manual.md`#6-prestress--초기-응력변형률-계산](../../docs/KooRemapper_Manual.md#6-prestress--초기-응력변형률-계산)


## Synopsis

```
KooRemapper prestress reference.k deformed.k output.dynain
```

## What it does

Computes deformation gradient F per element, derives strain (engineering or Green-Lagrange), applies Hooke's law via [MaterialModel.cpp](../../src/analysis/MaterialModel.cpp), moves the Green-Lagrange stress S to global components in the deformed position (σ = F·S·Fᵀ / det F, since 2026-12-24), and emits `*INITIAL_STRESS_SOLID` to a dynain file via [DynainWriter.cpp](../../src/parser/DynainWriter.cpp).

Material priority: command-line `-mat` > K-file `*MAT_*` > built-in default.

## Key references

- [[theory/deformation-gradient#Deformation gradient F]]
- [[theory/stress-tensor#Stress tensor]]
- [[lsdyna/initial#LS-DYNA INITIAL cards in KooRemapper]]
- [[lsdyna/mat#LS-DYNA MAT cards in KooRemapper]]

## From the manual

_Excerpted from [`KooRemapper_Manual.md`](../../docs/KooRemapper_Manual.md) §6. prestress — 초기 응력/변형률 계산._

<!-- BEGIN MANUAL EXCERPT -->



### 용도
**기준 형상(reference)**과 **변형 형상(deformed)** 메시 쌍으로부터
각 요소의 초기 응력을 계산하여 LS-DYNA `*INITIAL_STRESS_SOLID` 형식으로 출력.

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
> `--E`/`--nu` 를 생략하면 K-파일 재료값이 쓰입니다.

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
- `<output 에서 확장자를 뗀 이름>.csv` (`--csv`): 요소별 변형률/응력 CSV. 덱과 인클루드에 `*MAT` 가 하나도 없고 `--E`/`--nu` 도 없으면 dynain 대신 `<output>` 에 변형률 CSV 만 씁니다.

예: `KooRemapper prestress --E 210000 --nu 0.3 flat.k bent.k pre.dynain` → `pre.dynain` + `pre.k`

### 재료 우선순위
1. 명령행 `--E`, `--nu` 인자 (전체 오버라이드)
2. 솔리드 파트마다 제 재질(`*MAT_ELASTIC` · 003 · 006 · 017 · 020 · 024 · 027 · 인클루드까지) — 하나라도 재질이 없거나 값이 깨졌으면 종료 코드 1 (2026-12-23 · `ModelAssembler::partMaterialsOf`). 옵션 `*PART` 의 파트와 쉼표로 적은 재질 카드도 읽고, 빈 PR 칸은 0 입니다. E · nu 를 셀 수 없는 종류(고무 · 폼 · NULL · 접착 · `*PART_COMPOSITE` …)의 파트는 0 과 `[WARN]` 한 줄이고, 솔리드 파트가 모두 그러면 종료 코드 1 입니다 (2026-12-24)

---

<!-- END MANUAL EXCERPT -->
