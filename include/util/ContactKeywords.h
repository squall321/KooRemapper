// 단독 contact 와 assemble 의 contact create 가 같은 *CONTACT 키워드 집합을 보도록 목록을 한곳에 모은다
#pragma once

#include <cctype>
#include <string>
#include <utility>

namespace KooRemapper {

// KooRemapper 가 내는 카드 구성(카드 1·2·3 + 필수 Card 4/THRM 중 우리가 꼴을 아는 것)과 맞는 *CONTACT 키워드.
// LS-DYNA 의 접촉 키워드는 이보다 훨씬 많고 판마다 늘어나므로 이 목록은 '허용값 검증' 이 아니라
// '오타 경고' 의 기준이다 — 목록에 없는 값도 대문자로 그대로 내보낸다. examples/contact/README.md 이
// 약속한 통과 규칙이고, KooRemapper 자신이 cclip 에서 쓰는 AUTOMATIC_NODES_TO_SURFACE 처럼
// 목록을 좁히면 바로 막히는 키워드가 있다.
inline bool ctKnownContactKeyword(const std::string& kw) {
    static const char* kKnown[] = {
        "SURFACE_TO_SURFACE",
        "ONE_WAY_SURFACE_TO_SURFACE",
        "NODES_TO_SURFACE",
        "SINGLE_SURFACE",
        "AUTOMATIC_SURFACE_TO_SURFACE",
        "AUTOMATIC_SURFACE_TO_SURFACE_MORTAR",
        "AUTOMATIC_SURFACE_TO_SURFACE_TIEBREAK",
        "AUTOMATIC_ONE_WAY_SURFACE_TO_SURFACE",
        "AUTOMATIC_SINGLE_SURFACE",
        "AUTOMATIC_SINGLE_SURFACE_MORTAR",
        "AUTOMATIC_NODES_TO_SURFACE",
        "AUTOMATIC_GENERAL",
        "TIED_SURFACE_TO_SURFACE",
        "TIED_SURFACE_TO_SURFACE_OFFSET",
        "TIED_SURFACE_TO_SURFACE_FAILURE",
        // 예전 목록의 `TIED_SURFACE_TO_SURFACE_MORTAR` 는 매뉴얼에 없는 키워드였다 — Mortar 묶음은 아래 철자다(V67003).
        "AUTOMATIC_SURFACE_TO_SURFACE_MORTAR_TIED",
        "TIED_SURFACE_TO_SURFACE_THERMAL",
        "TIED_NODES_TO_SURFACE",
        "TIED_NODES_TO_SURFACE_OFFSET",
        "TIED_SHELL_EDGE_TO_SURFACE",
        "TIED_SHELL_EDGE_TO_SURFACE_OFFSET",
        "ERODING_SURFACE_TO_SURFACE",
        "ERODING_SINGLE_SURFACE",
        "ERODING_NODES_TO_SURFACE",
        "FORMING_SURFACE_TO_SURFACE",
        "FORMING_ONE_WAY_SURFACE_TO_SURFACE",
        "FORMING_NODES_TO_SURFACE"
    };
    for (const char* k : kKnown) if (kw == k) return true;
    return false;
}

// 목록에 없는 값을 쓸 때의 경고 — 막지는 않고 그대로 쓴다고 알린다(단독 contact·assemble 공용).
inline std::string ctUnknownContactKeywordWarning(const std::string& given, const std::string& keyword) {
    return "[contact] create: type '" + given + "' is not a known contact keyword — "
           "writing *CONTACT_" + keyword + " as-is (LS-DYNA will reject it if the keyword does not exist). "
           "Short names: auto, automatic, tied, tied_thermal, thermal, tiebreak, mortar, tied_mortar, "
           "single, eroding, forming";
}

// 파트를 이름으로 고르는 키(scope · include · exclude)는 detect 만 쓴다 — 다른 동작에 적으면 버려지므로 알린다(단독 contact·assemble 공용).
// 예전엔 말없이 버려 `action: create` + `exclude` 가 뺄 파트까지 든 접촉을 만들었다(rc 0 · 2026-12-24)
inline std::string ctSelectKeysUnusedWarning(size_t index, const std::string& action, bool scope, bool include, bool exclude) {
    if (action == "detect" || !(scope || include || exclude)) return "";
    std::string keys;
    for (const auto& [on, name] : {std::pair<bool, const char*>{scope, "scope"}, {include, "include"}, {exclude, "exclude"}})
        if (on) keys += (keys.empty() ? "" : " · ") + std::string(name);
    return "[contact] [" + std::to_string(index) + "] " + action + ": " + keys + " 는 detect 만 쓴다 — 쓰지 않았다" +
           (action == "create" ? ". 파트를 고르려면 slave · master 에 pid 나 pids 를 적는다(단일 면 접촉에 slave 가 없으면 모든 파트다)" : "");
}

// detect 가 파트를 고르지 않았을 때의 까닭 — scope · include · exclude 도, slave · master 두 쪽의 파트도 없다(단독 contact·assemble 공용 · 2026-12-26).
// 예전엔 단독이 빈 두 면을 견주고 [WARN] 한 줄만 냈고(rc 0) assemble 은 [ERROR] 줄이 비었다. slave · master 는 그 쪽 파트를 적었는지
inline std::string ctDetectNoPartsWhy(size_t index, bool slave, bool master) {
    return "[contact] [" + std::to_string(index) + "] detect: 찾을 파트가 없다" +
           (slave == master ? "" : slave ? "(master 의 파트를 적지 않았다)" : "(slave 의 파트를 적지 않았다)") +
           " — scope: all 이나 include · exclude 로 고르거나, slave 와 master 의 pid(· pids)를 둘 다 적는다. 출력 파일을 쓰지 않았습니다";
}

// detect 가 파트를 고르는 길(단독 contact·assemble 공용 — 두 동작 구조체의 칸 이름이 같다). slave · master 를 둘 다 짚었으면 그 쌍이다 — 설명서의 「두 쪽을 짚으면 그 쌍만
// 본다」 그대로이고 다른 키보다 앞선다(2026-12-26 — 전엔 exclude 만 그렇게 다뤄, include 나 scope: all 을 함께 적으면 짚은 쌍을 말없이 버리고 다른 쌍에 접촉을 만들었다 · rc 0)
enum class CtDetectBy { Pair, Names, Nothing };
template <class Side>
bool ctSideGiven(const Side& s) { return s.pid > 0 || !s.pids.empty(); }
template <class Action>
CtDetectBy ctDetectBy(const Action& a) {
    const bool s = ctSideGiven(a.slave), m = ctSideGiven(a.master);
    if (s && m) return CtDetectBy::Pair;
    return a.scope == "all" || !a.includeKeys.empty() || (!a.excludeKeys.empty() && !s && !m) ? CtDetectBy::Names : CtDetectBy::Nothing;
}
// 그 길이 쓰지 않는 키를 적었으면 한 줄로(빈 글자 = 다 쓴다)
template <class Action>
std::string ctDetectUnusedWarning(size_t index, const Action& a) {
    std::string keys, why;
    auto unused = [&](bool on, const char* name, const char* because) {
        if (!on) return;
        keys += (keys.empty() ? "" : " · ") + std::string(name);
        if (why.find(because) == std::string::npos) why += (why.empty() ? "" : ". ") + std::string(because);
    };
    const CtDetectBy by = ctDetectBy(a);
    if (by == CtDetectBy::Pair) {
        const char* pair = "slave 와 master 를 둘 다 짚어 그 쌍만 본다(그 키를 쓰려면 slave · master 를 뺀다)";
        unused(!a.scope.empty(), "scope", pair);
        unused(!a.includeKeys.empty(), "include", pair);
        unused(!a.excludeKeys.empty(), "exclude", pair);
        unused(!a.skipExisting.empty(), "skip_existing", pair);
        unused(a.subtractExisting, "subtract_existing", pair);
    } else if (by == CtDetectBy::Names) {
        unused(a.scope == "all" && !a.includeKeys.empty(), "include", "scope: all 이 모든 파트를 서로 견준다(고른 파트만 보려면 scope 를 뺀다)");
        const char* side = "이름 · 전체로 파트를 골랐다(한 쌍만 보려면 slave 와 master 를 둘 다 적는다)";
        unused(ctSideGiven(a.slave), "slave", side);
        unused(ctSideGiven(a.master), "master", side);
    }
    return keys.empty() ? "" : "[contact] [" + std::to_string(index) + "] detect: " + keys + " 는 쓰지 않았다 — " + why;
}

// create 의 facing 은 양쪽에 as_segment 와 facing 이 있고 파트가 하나씩일 때만 쓴다 — 그 밖에 적은 facing 은 말한다(2026-12-26 — 전엔 말없이 겉면 전부를 썼다)
template <class Action>
std::string ctFacingUnusedWarning(size_t index, const Action& a) {
    auto usable = [](const auto& s) { return s.asSegment && s.facing && (s.pids.empty() ? s.pid > 0 : s.pids.size() == 1); };
    if (a.action != "create" || !(a.slave.facing || a.master.facing) || (usable(a.slave) && usable(a.master))) return "";
    return "[contact] [" + std::to_string(index) + "] create: facing 은 slave 와 master 에 as_segment 와 함께 적고 파트가 하나씩일 때만 쓴다 — 이 접촉은 마주 보는 면만 고르지 않았다";
}

// skip_existing 의 값을 정한 낱말로 — all(· true · yes · on · 1)은 이미 있는 접촉 모두, tied 는 묶는 접촉만, 빈 값(· false · no · none · off · 0 · null · ~)은 건너뛰지
// 않는다. 대소문자는 가리지 않고, 모르는 값이면 까닭을 돌려준다(단독 contact·assemble 공용). 예전엔 적은 글자를 tied · all 과만 견주어 true · All 이 아무것도 건너뛰지
// 않았다 — 이미 묶인 쌍에 접촉을 하나 더 만들었다(rc 0 · 2026-12-26)
inline std::string ctSkipExisting(const std::string& given, std::string& mode) {
    std::string v;
    for (unsigned char c : given) v += static_cast<char>(std::tolower(c));
    for (const char* w : {"all", "true", "yes", "on", "1"}) if (v == w) { mode = "all"; return ""; }
    if (v == "tied") { mode = v; return ""; }
    for (const char* w : {"", "false", "no", "none", "off", "0", "null", "~"}) if (v == w) { mode.clear(); return ""; }
    return "[contact] skip_existing: '" + given + "' 는 모르는 값이다 — all(이미 있는 접촉 모두 · true 도 같다) · tied(묶는 접촉만) · false(건너뛰지 않는다) 가운데 하나를 적는다";
}

}  // namespace KooRemapper
