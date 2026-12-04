#pragma once
// =============================================================
// BatterySwelling.h — Intercalation swelling for battery cells
// =============================================================
// Two mechanisms:
//   1. writeSwellingStrains()  — *INITIAL_STRAIN_SOLID · _SHELL · _TSHELL (post-processing only)
//   2. writeSwellingThermal()  — *MAT_ADD_THERMAL_EXPANSION + *INITIAL_TEMPERATURE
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
};

// Compute eps_z for a given CTE and SOC
// Returns negative value (tensile expansion)
inline double swellEps(double cte, double soc) {
    return -(cte * soc);   // negative = tensile per P1 sign convention
}

// 적층 덱 글(writeMeshStacked 가 쓴 것)에서 양극 · 음극 파트의 요소 번호를 꼴마다 모은다 — 번호를 짐작하지 않는다(2026-12-04 · 리뷰 4)
std::vector<SwellElement> collectSwellElementsFromDeck(const std::string& deckText, const BatteryConfig& cfg);

// Write *INITIAL_STRAIN_SOLID · _SHELL · _TSHELL blocks (legacy, post-processing only) — 요소 꼴마다 그 키워드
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
