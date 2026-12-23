// 단독 명령의 target_pid · target_pids 읽기 — 한 줄 값과 「- N」 블록 목록을 assemble 항목과 같은 규칙으로
#pragma once
#include "assembly/AssemblyConfigReader.h"
#include "cli/ConsoleOutput.h"
#include "util/YamlComment.h"
#include <cctype>
#include <string>
#include <vector>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]

// standalone_ops.cpp 에 있던 것을 옮겼다(2026-12-22) — 단독 matdb · hfdamp 도 파트를 고르게 되어 쓰는 파일이 셋이다
namespace pid_block {
inline std::string trim(const std::string& s) {
    size_t a = 0, b = s.size();
    while (a < b && std::isspace((unsigned char)s[a])) ++a;
    while (b > a && std::isspace((unsigned char)s[b - 1])) --b;
    return s.substr(a, b - a);
}
inline int countIndent(const std::string& s) {
    int n = 0;
    while (n < (int)s.size() && s[n] == ' ') ++n;
    return n;
}
// 키가 목록 항목 첫 줄('- target_pids:')이면 키 열은 대시 다음
inline int keyIndent(const std::string& tr, int indent) {
    if (tr.substr(0, 2) != "- ") return indent;
    size_t i = 1;
    while (i < tr.size() && tr[i] == ' ') ++i;
    return indent + (int)i;
}
}  // namespace pid_block

// target_pid · target_pids 의 블록 목록 — 값이 빈 키 아래 「- N」 줄(2026-12-03 · 사용자 결정 「모두 읽게」 · elform 카탈로그가 약속한 꼴).
//   assemble 항목(AssemblyConfigReader)과 같이 항목마다 [N] 으로 같은 값 함수에 넘긴다 — 숫자가 아닌 항목은 한 줄 목록처럼 건너뛴다.
//   키 열보다 얕거나 ':' 가 있는 줄에서 끝난다. 항목이 하나도 없으면(정말 빈 값) 경고 한 줄 — 예전 경고(「블록 목록은 읽지 않는다」)는 뺐다
struct PidBlock {
    int keyCol = -1;      // 열린 키의 열(목록 항목 첫 줄의 키면 대시 다음) — 항목 대시는 이 열 이상
    int items = 0;
    std::string key;
    std::string seenKey;  // 처음 본 target_pid · target_pids 키 — 둘 다면 rc 1(2026-12-04 · 리뷰 8)
    bool emptyIsError = false;   // 값도 항목도 없는 키를 rc 1 로(2026-12-22 — 파트를 고르려다 덱 전체를 바꾸지 않게. 거짓이면 예전 op 들의 경고 한 줄)
    std::string error;    // 못 읽은 값 · 두 키 함께 — 비어 있지 않으면 끝에서 rc 1(리뷰 6 — 예전엔 catch(...) 가 먹어 모든 파트)

    // 블록 항목이면 읽고 true — 블록 밖 줄이면 블록을 닫고(항목이 없었으면 경고) false
    template <typename Op>
    bool take(const std::string& ln, const std::string& tr, Op& op, const char* tag, KooRemapper::ConsoleOutput& console) {
        if (keyCol < 0) return false;
        if (tr[0] == '-' && (tr.size() == 1 || tr[1] == ' ') && pid_block::countIndent(ln) >= keyCol) {
            const std::string v = KooRemapper::yamlDecodeQuotedScalar(
                pid_block::trim(KooRemapper::yamlStripComment(tr.substr(1))));
            if (!v.empty() && v.find(':') == std::string::npos) {
                try {
                    KooRemapper::AssemblyConfigReader::parsePidValue("[" + v + "]", [&](int p) { op.targetPid = p; },
                                                        [&](int p) { op.targetPids.push_back(p); });
                } catch (const std::exception& e) {
                    if (error.empty()) error = key + " 값 — " + e.what() + " — N · N-M · [N, …] · all 만 받는다";
                }
                ++items;
                return true;
            }
        }
        closeBlock(tag, console);
        return false;
    }
    void closeBlock(const char* tag, KooRemapper::ConsoleOutput& console) {
        if (keyCol >= 0 && items == 0 && emptyIsError) {
            if (error.empty()) error = key + " 값이 비었다 — [1, 3] 처럼 한 줄에 적거나 「- N」 줄로 적어라";
        } else if (keyCol >= 0 && items == 0)
            console.warning(std::string("[") + tag + "] " + key + " 값이 비었다 — [1, 3] 처럼 한 줄에 적거나 「- N」 줄로 적어라" +
                            "(키를 안 준 것으로 본다 — 모든 파트)");
        keyCol = -1;
    }
    // 읽기 끝 — 열린 블록을 닫고, 못 읽은 값이 있었으면 [ERROR] 한 줄과 false(부르는 쪽이 rc 1)
    bool finish(const char* tag, KooRemapper::ConsoleOutput& console) {
        closeBlock(tag, console);
        if (error.empty()) return true;
        console.error(std::string("[") + tag + "] " + error);
        return false;
    }
};

// target_pid · target_pids — assemble 항목과 같은 함수로 읽는다(all · N · N-M · [목록] · 2026-12-03). 예전엔 단독 bend · formstrain ·
//   refine · elform 이 target_pid 를 std::stoi 하나로 읽고 target_pids 는 버렸다 — 「target_pids: [1, 2]」 가 모든 파트를 고쳤고,
//   「target_pid: [1, 2]」 도 stoi 가 실패해 0(모든 파트)이 됐다. ★파트 번호로 못 읽는 값은 rc 1(2026-12-04 · 리뷰 6 — assemble 과 같다 ·
//   예전엔 catch(...) 가 먹어 모든 파트였다) · target_pid 와 target_pids 를 함께 주면 rc 1(리뷰 8 — 예전엔 뒤 키가 앞 키를 지웠다).
//   값이 빈 줄은 아래 「- N」 줄을 블록 목록으로 읽는다(PidBlock · assemble 도 같다 · 2026-12-03 — 전엔 둘 다 읽지 않았다)
template <typename Op>
inline bool readTargetPid(const std::string& key, const std::string& val, Op& op, PidBlock& blk, const std::string& ln,
                          const std::string& tr) {
    if (key != "target_pid" && key != "target_pids") return false;
    if (!blk.seenKey.empty() && blk.seenKey != key && blk.error.empty())
        blk.error = "target_pid 와 target_pids 를 함께 줬다 — 하나만 적어라(여러 파트면 target_pids: [a, b])";
    if (blk.seenKey.empty()) blk.seenKey = key;
    try {
        KooRemapper::AssemblyConfigReader::parsePidValue(val, [&](int p) { op.targetPid = p; },
                                            [&](int p) { op.targetPids.push_back(p); });
    } catch (const std::exception& e) {
        if (blk.error.empty()) blk.error = key + " 값 '" + val + "' — " + e.what() + " — N · N-M · [N, …] · all 만 받는다";
    }
    if (val.empty()) {
        blk.keyCol = pid_block::keyIndent(tr, pid_block::countIndent(ln));
        blk.items = 0;
        blk.key = key;
    }
    return true;
}

// 고른 파트를 목록 하나로만 드는 처리(matdb · hfdamp)와 제 칸 이름이 다른 처리(offset)가 읽는 자리
struct PidPick {
    int targetPid = 0;   // 0 = 안 줌 · all
    std::vector<int> targetPids;
    std::vector<int> list() const { return !targetPids.empty() ? targetPids : targetPid != 0 ? std::vector<int>{targetPid} : std::vector<int>{}; }
};
