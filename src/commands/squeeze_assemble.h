#pragma once
#include <string>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/squeeze]]

namespace KooRemapper { class ConsoleOutput; }

int runSqueeze(const std::string& meshFile, const std::string& configFile,
               const std::string& outputPrefix,
               const KooRemapper::ConsoleOutput& console);

// strictNoWrite — 명령줄 `--strict-no-write`(YAML `strict_no_write: true` 와 같다 · 둘 중 하나면 켠다)
int runAssemble(const std::string& configFile,
                const KooRemapper::ConsoleOutput& console, bool strictNoWrite = false);
