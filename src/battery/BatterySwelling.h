#pragma once
// =============================================================
// BatterySwelling.h — Intercalation swelling for battery cells
// =============================================================
// writeSwellingThermal()  — *MAT_ADD_THERMAL_EXPANSION + *LOAD_THERMAL_VARIABLE
//   Drives actual structural deformation via thermal strain = alpha × DT.
//   Pattern from squeeze_assemble.cpp swelling implementation.
// =============================================================

#include "BatteryConfig.h"
#include <ostream>
#include <string>
#include <vector>

// Knowledge graph (lat.md):
//   @lat: [[modules/battery]]

namespace bat {

// 지은 덱 글에서 pids 파트의 요소를 센다(모든 격자 요소 꼴)
int countSwellElements(const std::string& deckText, const std::vector<int>& pids);

// Write *MAT_ADD_THERMAL_EXPANSION + *LOAD_THERMAL_VARIABLE (ramped)
// Drives actual structural swelling deformation with gradual temperature ramp.
// catPids/anoPids: electrode part IDs to apply thermal expansion
// nNodes: 덱의 절점 수(번호 1 ~ nNodes) — 온도는 그 절점 세트에만 건다
void writeSwellingThermal(std::ostream& out,
                          const BatteryConfig& cfg,
                          const std::vector<int>& catPids,
                          const std::vector<int>& anoPids,
                          int nNodes);

} // namespace bat
