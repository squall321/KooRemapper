#pragma once

#include "assembly/AssemblyConfig.h"
#include <functional>
#include <string>
#include <vector>

// Knowledge graph (lat.md):
//   @lat: [[modules/assembly]]

namespace KooRemapper {

class AssemblyConfigReader {
public:
    AssemblyConfigReader() = default;

    AssemblyConfig readFile(const std::string& filename);
    AssemblyConfig readString(const std::string& yamlContent);

    const std::string& getErrorMessage() const { return errorMessage_; }
    // 마지막 readString(readFile)이 모은 모르는 키 경고 — 읽다 예외로 멈췄어도 그때까지 모은 것(D12 · 2026-12-04)
    const std::vector<std::string>& lastWarnings() const { return lastWarnings_; }

    // 오퍼레이션 값 검증(위반 시 std::runtime_error) — 단독 명령도 assemble 과 같은 규칙으로 검사한다
    static void validateOperation(const AssemblyOperation& op, size_t index);

    // target_pid · target_pids 값 하나 — assemble 항목과 단독 명령(bend · formstrain · refine · elform)이 같은 규칙으로 읽는다(2026-12-03).
    //   "all" → setSingle(0) · "N" → setSingle(N) · "N-M" · "[a, b, c-d]" → setSingle(-1) 뒤 PID 마다 pushMulti.
    //   따옴표 칸은 푼다 · 파트 번호로 못 읽는 칸 · 빈 목록 [] 은 std::runtime_error(그 칸을 댄다) — 부르는 쪽이 rc 1 로 멈춘다(2026-12-04)
    static void parsePidValue(const std::string& val, const std::function<void(int)>& setSingle,
                              const std::function<void(int)>& pushMulti);

    // 파트 하나만 받는 처리(replace · squeeze · restack · indent · disconnect · extract_surface · offset · formstrain · refine · split)에 파트를
    //   여럿 적으면 적은 차례대로 파트마다 하나씩 편다 — 그 처리를 그 수만큼 적은 것과 같다(사용자 결정 2026-12-22 「모두 파트마다
    //   돌린다」 — 예전엔 앞 일곱이 목록의 마지막 파트만 고쳤다). 되풀이된 번호는 한 번 · 1 보다 작은 번호는 std::runtime_error.
    //   목록이 아니거나 목록을 한 번에 받는 처리면 그 처리 하나 그대로
    static std::vector<AssemblyOperation> perPart(const AssemblyOperation& op);

    // 그 처리가 적은 파트 번호 — 비면(또는 0) 모두거나 파트로 고르지 않는 형이다(load · boundary · rbe · contact 는 항목마다 따로 든다)
    static std::vector<int> pidsOf(const AssemblyOperation& op);

private:
    std::string errorMessage_;
    std::vector<std::string> lastWarnings_;
    void readInto(const std::string& yamlContent, AssemblyConfig& config);
    std::string trim(const std::string& str);
};

} // namespace KooRemapper
