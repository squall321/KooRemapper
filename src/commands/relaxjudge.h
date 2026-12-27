// 이완 해석의 글 출력(glstat · matsum · rcforc · nodout · relax · 끝남 글)을 읽어 정말 풀렸는지 판정하는 명령
#pragma once
#include <string>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/relaxjudge]]

namespace KooRemapper { class ConsoleOutput; }

int runRelaxJudge(const std::string& yamlFile, KooRemapper::ConsoleOutput& console);
