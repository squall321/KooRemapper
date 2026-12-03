#pragma once

#include "assembly/AssemblyConfig.h"
#include <functional>
#include <string>

// Knowledge graph (lat.md):
//   @lat: [[modules/assembly]]

namespace KooRemapper {

class AssemblyConfigReader {
public:
    AssemblyConfigReader() = default;

    AssemblyConfig readFile(const std::string& filename);
    AssemblyConfig readString(const std::string& yamlContent);

    const std::string& getErrorMessage() const { return errorMessage_; }

    // 오퍼레이션 값 검증(위반 시 std::runtime_error) — 단독 명령도 assemble 과 같은 규칙으로 검사한다
    static void validateOperation(const AssemblyOperation& op, size_t index);

    // target_pid · target_pids 값 하나 — assemble 항목과 단독 명령(bend · formstrain · refine · elform)이 같은 규칙으로 읽는다(2026-12-03).
    //   "all" → setSingle(0) · "N" → setSingle(N) · "N-M" · "[a, b, c-d]" → setSingle(-1) 뒤 PID 마다 pushMulti.
    //   숫자가 아니면 std::stoi 의 예외가 그대로 나간다(부르는 쪽이 삼킨다 — 예전과 같다)
    static void parsePidValue(const std::string& val, const std::function<void(int)>& setSingle,
                              const std::function<void(int)>& pushMulti);

private:
    std::string errorMessage_;
    std::string trim(const std::string& str);
};

} // namespace KooRemapper
