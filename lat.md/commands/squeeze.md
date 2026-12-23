# squeeze — interference-fit compression + reverse prestress (§7)

Source: [squeeze_assemble.cpp](../../src/commands/squeeze_assemble.cpp), [SqueezeConfigReader.cpp](../../src/squeeze/SqueezeConfigReader.cpp)
Manual: [`KooRemapper_Manual.md`#7-squeeze--간섭-끼워맞춤](../../docs/KooRemapper_Manual.md#7-squeeze--간섭-끼워맞춤)


## Synopsis

```
KooRemapper squeeze config.yaml
```

## What it does

Two modes: (1) direct strain spec — displace nodes inward and inject reverse prestress via dynain; (2) thermal swelling — insert `*MAT_ADD_THERMAL_EXPANSION` and let LS-DYNA solve the equilibrium.

## Key references

- [[modules/squeeze#Module: src/squeeze/]]
- [[lsdyna/mat#LS-DYNA MAT cards in KooRemapper]]
- [[commands/prestress#prestress — reference → deformed strain/stress + dynain (§6)]] (reverse stress)

## From the manual

_Excerpted from [`KooRemapper_Manual.md`](../../docs/KooRemapper_Manual.md) §7. squeeze — 간섭 끼워맞춤._

<!-- BEGIN MANUAL EXCERPT -->



### 용도
간섭(interference fit) 조립 시뮬레이션을 위해 대상 파트를 지정 변형률로
**압축(compress)**하고, 그 역방향 응력을 dynain으로 출력.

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
    swelling: 0.01  # 1% 등방 팽창

material:           # 전역 재료 — 없으면 파트마다 제 재질(인클루드까지 · 못 찾으면 종료 코드 1)
  E: 210000
  nu: 0.3
```

### 동작 원리

**방법 1 (eps_x/y/z):** 파트 바운딩 박스 중심 $\mathbf{c}$에 대해 각 노드 위치:

$$\mathbf{x}' = \mathbf{c} + \begin{pmatrix} 1+\varepsilon_x & 0 & 0 \\ 0 & 1+\varepsilon_y & 0 \\ 0 & 0 & 1+\varepsilon_z \end{pmatrix} (\mathbf{x} - \mathbf{c})$$

초기 응력 (압축에 대한 역방향):

$$\sigma_{xx} = -(\lambda + 2\mu)\varepsilon_x - \lambda(\varepsilon_y + \varepsilon_z)$$

**방법 2 (swelling):** 노드를 이동하지 않고 LS-DYNA 열팽창 카드를 삽입합니다.
- `*MAT_ADD_THERMAL_EXPANSION` (첫 칸 = 파트의 PID, LCID=0, 등방 ALPHA = `swelling` 값 그대로)
- `*INITIAL_TEMPERATURE_NODE` (해당 파트의 노드, T=1.0)
- 이 두 카드만으로는 구조 해석에서 부풀지 않습니다([WARN]) — `*INITIAL_TEMPERATURE` 는 열 해석만 읽고(Vol_I 28-115) 팽창은 온도가 바뀐 만큼입니다(Vol_II 2-140).
  온도를 0 에서 1 로 올리는 `*LOAD_THERMAL_VARIABLE` 을 그 파트의 절점에 함께 겁니다.

> **확인(2026-09-18)**: `squeeze` 가 내는 스웰링 카드는 위 **두 종류뿐**입니다.
> 예전 판이 적었던 `*LOAD_THERMAL_VARIABLE` 은 `squeeze` 가 **내지 않습니다**
> (그 카드는 `battery` 명령의 스웰링 DR 덱에만 있습니다).

swelling 파트는 dynain에 포함되지 않습니다.

### 출력
- `<prefix>.k`: 압축된 메시 + 열팽창 카드 (swelling 파트) + dynain `*INCLUDE`
- `<prefix>.dynain`: `*INITIAL_STRESS_SOLID` (eps 파트만)

접두어 끝의 `.k` 는 떼고 씁니다(`out.k` 를 줘도 `out.k`·`out.dynain`).

---

<!-- END MANUAL EXCERPT -->
