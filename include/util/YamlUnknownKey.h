// 모르는 YAML 키를 한 줄 경고로 알리고 편집 거리가 가까운 아는 키를 붙여 주는 공용 도우미
#pragma once

#include <algorithm>
#include <cctype>
#include <initializer_list>
#include <string>
#include <utility>
#include <vector>

#include "util/YamlComment.h"   // YamlNumberError

namespace KooRemapper {

// 왜 있나 (2026-12-03 · D12 사용자 결정 「경고 한 줄 — rc 는 그대로 두고 「모르는 키 X (비슷한 키: Y)」 를 찍는다」).
// 파서 대부분이 모르는 키를 말없이 건너뛰었다 — `frction: 0.2` 같은 오타는 기본값으로 돌고 아무도 모른다(contact · assemble 실측).
// 거절은 하지 않는다(rc 그대로) — 옛 설정에 남은 메모용 키(notes · version …)로 잘 돌던 자동화를 멈추지 않는다.
// 파트를 고르는 칸(target_pid · target_pids …)은 예외다 — 받지 않는 자리에 적으면 멈춘다(yamlRefusePidKey · 2026-12-23).
// 이미 거절하는 op(id_floor · rebind_entities_after_remesh · cad_solid_merge_to_deck · apply_carryover_plan)은 그대로 둔다.

// 대소문자를 무시한 다메라우-레벤슈타인 거리(이웃 두 글자 바꿈도 1) — 「outptu」 → 「output」 이 1 이다
inline size_t yamlKeyDistance(const std::string& a0, const std::string& b0) {
    std::string a, b;
    for (char c : a0) a += static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    for (char c : b0) b += static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    const size_t n = a.size(), m = b.size();
    std::vector<std::vector<size_t>> d(n + 1, std::vector<size_t>(m + 1, 0));
    for (size_t i = 0; i <= n; ++i) d[i][0] = i;
    for (size_t j = 0; j <= m; ++j) d[0][j] = j;
    for (size_t i = 1; i <= n; ++i)
        for (size_t j = 1; j <= m; ++j) {
            const size_t cost = (a[i - 1] == b[j - 1]) ? 0 : 1;
            d[i][j] = std::min({d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + cost});
            if (i > 1 && j > 1 && a[i - 1] == b[j - 2] && a[i - 2] == b[j - 1])
                d[i][j] = std::min(d[i][j], d[i - 2][j - 2] + 1);
        }
    return d[n][m];
}

// 가장 가까운 아는 키 — 충분히 가까울 때만(키 길이 4 이하 1 · 8 이하 2 · 그 위 3 글자 안). 없으면 빈 문자열.
// 거리가 같으면 known 의 앞 차례를 고른다
inline std::string yamlClosestKey(const std::string& key, const std::vector<std::string>& known) {
    const size_t limit = key.size() <= 4 ? 1 : key.size() <= 8 ? 2 : 3;
    std::string best;
    size_t bestD = limit + 1;
    for (const auto& k : known) {
        if (k == key) continue;
        const size_t d = yamlKeyDistance(key, k);
        if (d < bestD) { bestD = d; best = k; }
    }
    return best;
}

// 「[tag] 모르는 키 X (비슷한 키: Y)」 — 비슷한 키가 없으면 괄호를 뺀다. where 를 주면 「 — where」 를 붙인다(목록 항목 · 하위 구역)
inline std::string yamlUnknownKeyMessage(const std::string& tag, const std::string& key,
                                         const std::vector<std::string>& known, const std::string& where = "") {
    std::string m = "[" + tag + "] 모르는 키 " + key;
    const std::string near = yamlClosestKey(key, known);
    if (!near.empty()) m += " (비슷한 키: " + near + ")";
    if (!where.empty()) m += " — " + where;
    return m;
}

// 아는 키인가 — 파서가 키 표를 따로 두는 자리에서 쓴다
inline bool yamlKnownKey(const std::string& key, const std::vector<std::string>& known) {
    return std::find(known.begin(), known.end(), key) != known.end();
}

// 파트를 고르는 칸(target_pid · target_pids)을 받지 않는 자리에 적었으면 멈춘다(rc 1 · 2026-12-23) — assemble 단계의 규칙(사용자 결정 12-22
//   「멈추고 말한다」)을 단독 명령에도 같게. 예전엔 모르는 키 경고 한 줄 뒤 덱 전체에 걸렸다(rc 0). 제 파트 칸이 있는 명령은 그 칸을 알려 준다.
//   pid · pids 는 파트를 고르는 명령에서만 멈춘다 — assemble 은 그 둘을 target_pid(s) 의 다른 이름으로 읽는다(그 밖의 명령은 모르는 키 경고 그대로).
//   수 칸과 같은 예외라 어느 명령이든 「[<명령>] …」 한 줄과 rc 1 로 나간다
inline void yamlRefusePidKey(const std::string& tag, const std::string& key, const std::vector<std::string>& known = {},
                             const std::string& where = "") {
    const bool target = key == "target_pid" || key == "target_pids";
    if ((!target && key != "pid" && key != "pids") || yamlKnownKey(key, known)) return;
    std::string own;   // 이 자리가 읽는 파트 칸
    for (const char* k : {"target_pid", "target_pids", "part"})
        if (yamlKnownKey(k, known)) own += (own.empty() ? "" : " · ") + std::string(k);
    if (!target && (own.empty() || own == "part")) return;
    static const std::pair<const char*, const char*> kOwn[] = {
        {"assemble", "대상 파트는 operations[] 항목 바로 아래에 적는다"},
        {"load", "대상 파트는 loads[] 항목의 part 에 적는다"},
        {"boundary", "대상 파트는 boundaries[] 항목의 part 에 적는다"},
        {"rbe", "대상 파트는 constraints[] · rbe[] 항목의 part 에 적는다"},
        {"contact", "두 쪽 파트는 contacts[] 항목의 slave · master 에 pid · pids 로 적는다"},
        {"generate", "만들 파트의 번호는 pid 에 적는다"}, {"refshell", "만들 파트의 번호는 pid 에 적는다"},
        {"matswap", "대상 파트는 pid · pids 에 적는다"}, {"optimize", "대상 파트는 pid · pids 에 적는다"},
        {"meshfix", "대상 파트는 pid 에 적는다"}, {"surfmesh", "대상 파트는 pids 에 적는다"},
        {"cnrb2solid", "이 명령은 모든 CNRB 를 바꾼다. 고르려면 assemble 의 type: cnrb2solid 항목에 적는다"},
        {"applyfold", "대상 파트는 groups 파일의 parts 에 적는다"},
        {"extract-parts", "대상 파트는 parts · part_titles 에 적는다"},
        {"squeeze", "대상 파트는 parts[] 항목의 pid 에 적는다"}, {"merge", "대상 파트는 merge[] 항목의 pids 에 적는다"},
        {"iga", "대상 파트는 targets[] 항목의 target_pid · target_pids 에 적는다"},
        {"ale", "대상 파트는 ale_parts[] 항목의 pid 에 적는다"}, {"cclip", "대상 파트는 clips[] 항목의 pid 에 적는다"},
        {"restack", "대상 파트는 맨 위의 target_pid · target_pids 에 적는다"}, {"matdb", "대상 파트는 맨 위의 target_pid · target_pids 에 적는다"},
        {"warpage", "대상 파트는 맨 위의 target_pid · target_pids 에 적는다"}};
    std::string hint = own.empty() ? "파트를 고르지 않는 명령이다. 그 줄을 지우십시오" : "대상 파트는 " + own + " 에 적는다";
    if (own.empty())
        for (const auto& o : kOwn) if (tag == o.first) hint = o.second;
    throw YamlNumberError((where.empty() ? "이 명령은 " : where + "에서는 ") + key + " 를 쓰지 않는다 — " + hint);
}

// 한 실행에서 아는 키 표를 들고 모르는 키를 키마다 한 번만 알린다(같은 오타가 목록 항목마다 나와도 한 줄).
// 쓰는 꼴 — `if (auto m = guard.check(key); !m.empty()) console.warning(m);`
struct YamlKeyGuard {
    std::string tag;
    std::vector<std::string> known;
    std::vector<std::string> warned;   // 이미 알린 키(where 까지 같은 것)

    YamlKeyGuard(std::string t, std::initializer_list<const char*> keys) : tag(std::move(t)) {
        for (const char* k : keys) known.emplace_back(k);
    }
    void add(std::initializer_list<const char*> keys) {
        for (const char* k : keys) known.emplace_back(k);
    }
    // 모르는 키를 처음 보면 경고 글, 아니면 빈 문자열. 빈 키(대시만 있는 줄 · 콜론으로 시작하는 줄)는 보지 않는다
    std::string check(const std::string& key, const std::string& where = "") {
        if (key.empty() || yamlKnownKey(key, known)) return std::string();
        // 목록 항목을 「- {키: 값, …}」 로 적으면 첫 키가 「{키」 로 읽혀 그 칸이 빠진 채 돈다(2026-12-26 — formstrain · disconnect · matdb 가 경고 한 줄 뒤 다른 덱을 rc 0 으로 냈다)
        if (key[0] == '{')
            throw YamlNumberError(tag + ": 목록 항목을 한 줄 꼴 「- {" + key.substr(1) + ": …}」 로 적었다 — 이 꼴은 읽지 않는다. 「- " + key.substr(1) +
                                  ": 값」 처럼 키마다 한 줄로 적으십시오(다음 줄부터 들여 쓴다)");
        yamlRefusePidKey(tag, key, known, where);
        const std::string id = where + "\x1f" + key;
        if (yamlKnownKey(id, warned)) return std::string();
        warned.push_back(id);
        return yamlUnknownKeyMessage(tag, key, known, where);
    }
};

}  // namespace KooRemapper
