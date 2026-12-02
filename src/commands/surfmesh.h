#pragma once
// 파트별 경계면을 삼각형 메시(바이너리 + 요지 JSON)로 내는 op — 웹 3D 뷰어 · 실시간 단면 비교가 읽는다.
#include <string>

namespace KooRemapper { class ConsoleOutput; }

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/surfmesh]]

int runSurfMesh(const std::string& yamlFile, KooRemapper::ConsoleOutput& console);
