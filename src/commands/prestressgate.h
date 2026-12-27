#pragma once
// 초기응력이 빠지거나 낡은 실행 덱을 이력(prestress.manifest/1)과 견줘 막는 op
#include <string>

namespace KooRemapper { class ConsoleOutput; }

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/prestressgate]]

// 끝 코드 — 0 지나감 · 1 입력이 틀림 · 2 내부 오류 · 5 걸림
int runPrestressGate(const std::string& yamlFile, KooRemapper::ConsoleOutput& console);
