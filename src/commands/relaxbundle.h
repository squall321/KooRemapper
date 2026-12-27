// 눌린 부품과 그 이웃만 잘라 균형을 푸는 작은 덱을 만드는 명령
#pragma once
#include <string>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/relaxbundle]]

namespace KooRemapper { class ConsoleOutput; }

int runRelaxBundle(const std::string& yamlFile, KooRemapper::ConsoleOutput& console);
