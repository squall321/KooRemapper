#pragma once
// 부품 앱(ThermalForge · MagneticsForge · PackageForge · PCBForge)이 낸 조각 덱을 덱의 파트 자리에 넣는 op
#include <string>

namespace KooRemapper { class ConsoleOutput; }

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/place_fragment]]

int runPlaceFragment(const std::string& yamlFile, KooRemapper::ConsoleOutput& console, bool strictNoWrite = false);
