#pragma once
// =============================================================
// BatterySwelling.h — Intercalation swelling for battery cells
// =============================================================
// Two mechanisms:
//   1. writeSwellingStrains()  — *INITIAL_STRAIN_SOLID · _SHELL · _TSHELL (post-processing only)
//   2. writeSwellingThermal()  — *MAT_ADD_THERMAL_EXPANSION + *LOAD_THERMAL_VARIABLE
//      Drives actual structural deformation via thermal strain = alpha × DT.
//      Pattern from squeeze_assemble.cpp swelling implementation.
// =============================================================

#include "BatteryConfig.h"
#include <ostream>
#include <string>
#include <vector>

// Knowledge graph (lat.md):
//   @lat: [[modules/battery]]

namespace bat {

// 요소 꼴 — *INITIAL_STRAIN_ 키워드를 고른다(솔리드 · 셸 · 두께 셸)
enum class SwellKind { Solid, Shell, TShell };

// Per-element swelling record (built during mesh generation)
struct SwellElement {
    int    eid;          // element ID
    double cte;          // intercalation CTE (graphite or NMC)
    SwellKind kind = SwellKind::Solid;
    // 두께 방향(단위 벡터) — 권취 전극만 채운다(hasDir). 적층은 두께 방향이 전역 z 라 비워 둔다(예전 카드 그대로).
    //   솔리드 · 두께 셸은 N1-N4 면 중심 → N5-N8 면 중심(지은 덱의 안 → 바깥 면), 셸은 (N3 − N1) × (N4 − N2)
    bool   hasDir = false;
    double dir[3] = {0.0, 0.0, 1.0};
};

// Compute eps_z for a given CTE and SOC
// Returns negative value (tensile expansion)
inline double swellEps(double cte, double soc) {
    return -(cte * soc);   // negative = tensile per P1 sign convention
}

// 지은 덱 글(writeMeshStacked · writeMeshWound 가 쓴 것)에서 양극 · 음극 파트의 요소 번호를 꼴마다 모은다 — 번호를 짐작하지 않는다
//   (2026-12-04 · 리뷰 4). 권취(model_type: wound)는 PID_W_CAT · PID_W_ANO 이고 요소마다 두께 방향(dir)도 덱의 절점 좌표로 잰다
std::vector<SwellElement> collectSwellElementsFromDeck(const std::string& deckText, const BatteryConfig& cfg);

// Write *INITIAL_STRAIN_SOLID · _SHELL · _TSHELL blocks (legacy, post-processing only) — 요소 꼴마다 그 키워드.
//   dir 이 있으면(권취) 두께 방향 변형률 ε_t 를 전역 텐서 ε_ij = ε_t · d_i · d_j 로 쓴다(세 키워드 모두 전역 직교 좌표 · 변형률 텐서 —
//   Vol_I §28 *INITIAL_STRAIN_SOLID · _SHELL · _TSHELL)
void writeSwellingStrains(std::ostream& out,
                          const std::vector<SwellElement>& elems,
                          double soc);

// Write *MAT_ADD_THERMAL_EXPANSION + *LOAD_THERMAL_VARIABLE (ramped)
// Drives actual structural swelling deformation with gradual temperature ramp.
// catPids/anoPids: electrode part IDs to apply thermal expansion
void writeSwellingThermal(std::ostream& out,
                          const BatteryConfig& cfg,
                          const std::vector<int>& catPids,
                          const std::vector<int>& anoPids);

} // namespace bat
