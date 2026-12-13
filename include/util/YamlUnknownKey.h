// 모르는 YAML 키를 한 줄 경고로 알리고 편집 거리가 가까운 아는 키를 붙여 주는 공용 도우미
#pragma once

#include <algorithm>
#include <cctype>
#include <initializer_list>
#include <string>
#include <utility>
#include <vector>

namespace KooRemapper {

// 왜 있나 (2026-12-03 · D12 사용자 결정 「경고 한 줄 — rc 는 그대로 두고 「모르는 키 X (비슷한 키: Y)」 를 찍는다」).
// 파서 대부분이 모르는 키를 말없이 건너뛰었다 — `frction: 0.2` 같은 오타는 기본값으로 돌고 아무도 모른다(contact · assemble 실측).
// 거절은 하지 않는다(rc 그대로) — 옛 설정에 남은 메모용 키(notes · version …)로 잘 돌던 자동화를 멈추지 않는다.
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
        const std::string id = where + "\x1f" + key;
        if (yamlKnownKey(id, warned)) return std::string();
        warned.push_back(id);
        return yamlUnknownKeyMessage(tag, key, known, where);
    }
};

}  // namespace KooRemapper
