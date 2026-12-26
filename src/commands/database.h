#pragma once
#include <cmath>
#include <cstdio>
#include <map>
#include <string>

#include "parser/DeckScan.h"

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/database]]

namespace KooRemapper { class ConsoleOutput; }

int runDatabase(const std::string& yamlFile, KooRemapper::ConsoleOutput& console);

// *DATABASE_BINARY_D3DUMP · _RUNRSF · _D3DRLF 의 첫 칸은 시간 간격이 아니라 횟수(CYCL)다(Vol_I 16-34 — 앞의 둘은 계산 사이클, D3DRLF 는 동적 이완의
// 수렴 검사). 예전엔 거기에도 시간을 말없이 적었다. 기본값을 몇으로 할지는 정하지 않았다 — 횟수가 아닌 값은 그대로 두고 말한다(2026-12-26). 단독 database 와 assemble 이 같이 쓴다
inline bool db_countsCycles(const std::string& name) { return name == "d3dump" || name == "runrsf" || name == "d3drlf"; }
inline bool db_isCount(double v) { return v >= 1 && v <= 2147483647.0 && v == std::floor(v); }

// binary 카드의 첫 칸(10 칸) — 횟수 칸의 정수는 정수로 적는다(예전엔 100000 이 1e+05 로 적혔다)
inline std::string db_binaryFirstField(const std::string& name, double v) {
    char buf[32];
    if (db_countsCycles(name) && db_isCount(v)) snprintf(buf, sizeof(buf), "%10d", static_cast<int>(v));
    else snprintf(buf, sizeof(buf), "%10.4g", v);
    return buf;
}

// 적은 카드(이름 → 첫 칸의 값) 가운데 횟수 칸에 횟수가 아닌 값이 든 것의 말 — 없으면 빈 글
inline std::string db_countWarning(const std::map<std::string, double>& written) {
    std::string dump, drlf;
    for (const auto& [name, v] : written) {
        if (!db_countsCycles(name) || db_isCount(v)) continue;
        std::string& to = name == "d3drlf" ? drlf : dump;
        to += (to.empty() ? "" : " · ") + std::string(name == "d3dump" ? "D3DUMP" : name == "runrsf" ? "RUNRSF" : "D3DRLF") + " = " +
              KooRemapper::deckscan::trim(db_binaryFirstField(name, v));
    }
    if (dump.empty() && drlf.empty()) return "";
    return "[database] *DATABASE_BINARY 의 " + dump + (dump.empty() || drlf.empty() ? "" : " · ") + drlf + " — 이 카드의 첫 칸은 시간 간격이 아니라 횟수(1 이상의 정수)다(" +
           (dump.empty() ? "" : "D3DUMP · RUNRSF 는 계산 사이클 수") + (dump.empty() || drlf.empty() ? "" : ", ") + (drlf.empty() ? "" : "D3DRLF 는 동적 이완의 수렴 검사 횟수") +
           "). 그 값을 그대로 적었다. " + (dump.empty() ? "" : "몇 사이클마다 쓸지 `dt_dump` 에 정수로 주십시오(예: dt_dump: 5000)") + (dump.empty() || drlf.empty() ? "" : ". ") +
           (drlf.empty() ? "" : "D3DRLF 는 산출 덱에서 그 칸을 고치십시오(`dt_plot` 은 d3plot 과 함께 쓰는 값이다)");
}
