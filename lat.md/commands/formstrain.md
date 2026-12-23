# formstrain — shell forming plastic EPS (§15)

Source: [ModelAssembler.cpp](../../src/assembly/ModelAssembler.cpp), [ShellCurvature.cpp](../../src/assembly/ShellCurvature.cpp)
Manual: [`KooRemapper_Manual.md`#15-formstrain--성형-소성-변형률](../../docs/KooRemapper_Manual.md#15-formstrain--성형-소성-변형률)
Theory: [[theory/formstrain-theory#Formstrain (dihedral curvature)]]

## Synopsis

```
KooRemapper formstrain <args>
```

## What it does

Computes dihedral angle across shell edges via `ShellCurvature` (edge adjacency map). κ = θ/L where L is centroid distance. Bending strain → plastic EPS (sigy from MAT_024 Card 1 Field 5). Multiple ops merge EPS via max() (not sum).

## Key references

- [[theory/formstrain-theory#Formstrain (dihedral curvature)]]
- [[lsdyna/mat#LS-DYNA MAT cards in KooRemapper]]
- [[lsdyna/initial#LS-DYNA INITIAL cards in KooRemapper]]

## From the manual

_Excerpted from [`KooRemapper_Manual.md`](../../docs/KooRemapper_Manual.md) §15. formstrain — 성형 소성 변형률._

<!-- BEGIN MANUAL EXCERPT -->



### 용도
셸 메시의 **이면각(dihedral angle)**으로부터 굽힘 곡률을 계산하여
등가 소성 변형률(EPS)을 `*INITIAL_STRESS_SHELL` 의 EPS 칸(응력 칸은 0 · 두께 점 T = ±1 둘)으로 출력합니다.
재료 항복응력 sigy 는 `*MAT_024` 에서 읽어 EPS 스케일에 씁니다(인클루드까지. 재질을 못 찾은 파트는 `[WARN]` 뒤 건너뜁니다).

### 사용법

```bash
KooRemapper.exe formstrain <config.yaml>
```

### YAML 형식

```yaml
base_model: bent_shell.k
output: formstrain_result
dynain_embed: true           # 셸 초기 카드(*INITIAL_STRESS_SHELL — EPS 칸)를 출력 덱에 임베드
operations:
  - type: formstrain
    target_pid: 0            # 생략/0 = 전체 셸 파트 자동 감지
    shell_thickness: 0.0     # 0 = 요소 두께 · 없으면 *SECTION_SHELL에서 자동
    min_curvature: 0.001     # 잡음 필터 임계값
```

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

---

<!-- END MANUAL EXCERPT -->
