#pragma once
// 자리(단단한 면 사이)의 높이에 맞춰 무른 층을 누르고 초기응력이나 기준 형상을 적는 op
#include <string>

namespace KooRemapper { class ConsoleOutput; }

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/pressmap]]

// 끝 코드 — 0 됨 · 1 입력이 틀림 · 2 내부 오류 · 3 대상이 없음 · 4 한도를 넘거나 다루지 못해 거절 · 5 자체 검사에 걸림
int runPressMap(const std::string& yamlFile, KooRemapper::ConsoleOutput& console);
