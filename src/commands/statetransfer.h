// 이완이 끝난 솔버 상태(dynain)를 낙하 덱의 고른 부품에 번호로 옮기는 명령
#pragma once
#include <string>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/statetransfer]]

namespace KooRemapper { class ConsoleOutput; }

int runStateTransfer(const std::string& yamlFile, KooRemapper::ConsoleOutput& console);
