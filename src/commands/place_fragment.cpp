// 부품 앱이 낸 조각 덱을 덱의 파트 자리에 넣는다 — 비운 파트를 가리키던 참조를 옮기고, 조각은 번호 · 단위 · 자리를 바꿔 한 덱 안에 적는다(2026-12-24).
//
// 차례 — 설정 → 덱(인클루드 닫힘까지) · 조각을 읽는다 → 비울 파트의 요소 · 절점 · 이웃과 나눠 쓰는 절점을 가른다 → 번호를 어디로 밀지 · 단위 · 자리를
// 정한다 → 줄을 비우고 참조를 옮긴다(ModelAssembler::processPlacedReferences) → 한 덱으로 잇는다 → info 와 같은 참조 검사를 앞뒤로 견준다 → 쓴다.
// 종료 코드 1 이면 덱도 보고도 쓰지 않는다 — 못 옮긴 자리의 목록은 콘솔에 다 낸다.
#include "place_fragment.h"

#include "assembly/AssemblyConfigReader.h"   // parsePidValue — 파트 번호 값의 공용 규칙
#include "assembly/CarryoverContacts.h"      // eachParam — *PARAMETER 의 이름 · 값
#include "assembly/ModelAssembler.h"
#include "cli/ConsoleOutput.h"
#include "cli/Version.h"
#include "commands/contact_helpers.h"
#include "core/Platform.h"
#include "export/ExportLoads.h"              // apartTies — 묶임 거리로 두 면 사이를 재는 자
#include "parser/CardCut.h"
#include "parser/CardFields.h"
#include "parser/CardIds.h"
#include "parser/DeckNewline.h"
#include "parser/DeckScan.h"
#include "parser/DeckWriter.h"
#include "parser/ElementCardLayout.h"
#include "parser/FragmentCards.h"
#include "parser/IdAllocator.h"
#include "parser/IncludeClosure.h"
#include "parser/MaterialIds.h"
#include "parser/IdRefs.h"
#include "parser/NodeRefs.h"
#include "parser/OutputGuard.h"
#include "parser/PartCards.h"
#include "parser/RangeSets.h"
#include "util/MidNodeOrder.h"
#include "util/StagedWrite.h"
#include "util/StrictJson.h"
#include "util/Utf8.h"
#include "util/YamlComment.h"
#include "util/YamlLogicalLines.h"
#include "util/YamlUnknownKey.h"

#include <algorithm>
#include <climits>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <functional>
#include <map>
#include <set>
#include <sstream>
#include <tuple>
#include <unordered_set>
#include <vector>

using namespace KooRemapper;
using fragment::Fragment;

namespace {

constexpr const char* kOp = "place_fragment";
constexpr const char* kRemoved = "$ place_fragment: (비운 줄 자리 — 줄 번호를 지키는 표시)";
constexpr const char* kMark = "$ place_fragment: ";                  // 뒤에 조각 이름 · 아래 두 꼬리. 다음에 이 조각의 새 판으로 갈 때 이 표시로 찾는다
constexpr const char* kFrom = " 에서 넣은 카드 (시작)";
constexpr const char* kTo = " 에서 넣은 카드 (끝)";
constexpr const char* kRecord = "$ place_fragment-record: ";         // 넣은 자리 · 각도 · 단위(JSON 한 줄)
using Lines = std::vector<std::string>;

struct Config {
    std::string model, output, fragment, extra, report, align, fragUnits, deckUnits, pidRefs = "strict", targetFragment;
    std::set<int> targets;
    std::vector<double> at, axis;
    double angle = 0;
    bool flatten = false, strictNoWrite = false, angled = false;   // angled — angle 을 적었다
    std::string slot;                                    // slots 항목의 이름
    std::vector<Config> slots;                           // 한 번에 넣을 자리들 — 적은 차례대로 넣는다
};

// slots 의 한 걸음 — 쓸 자리와 보고서 글을 부르는 쪽이 갖는다
struct Step {
    std::string to, json, model;                         // to — 이 걸음의 덱을 쓸 임시 파일 · model — 원래 덱의 이름
    bool first = false;                                  // 원래 덱을 읽는 걸음(줄 번호가 원래 덱의 것이다)
    std::vector<int> added;                              // 이 걸음이 넣은 파트
};

// 이 op 이 전에 넣은 조각 — 표시 줄 사이(처음 · 끝 표시를 넣어 센다)와 그때 적어 둔 자리
struct Earlier {
    std::string name, fragUnits, deckUnits;
    size_t first = 0, last = 0;
    std::set<int> pids;
    bool recorded = false;
    std::vector<double> at, axis, box;
    double angle = 0;
    std::vector<std::array<double, 4>> probe;            // 한 줄에 있지 않은 절점 셋(번호 · 놓은 좌표) — 그 뒤로 옮겼나 · 돌렸나를 가린다
    std::map<std::string, int> cards;                    // 놓을 때의 키워드마다 블록 수(카드 수가 늘면 사람이 더한 것이다)
    std::map<std::string, std::string> marks;            // 놓을 때의 키워드마다 내용의 표 — 그 뒤로 손댔나를 가린다
    std::string edited;                                  // 놓은 뒤 내용이 바뀐 키워드의 이름
    std::vector<size_t> foreign;                         // 표시 사이에 있지만 조각이 담을 수 없는 카드의 키워드 줄 — 덱의 것으로 남긴다
    std::string added;                                   // 표시 사이에 늘어난, 조각도 담을 수 있는 카드의 이름
};

// 단위 하나가 SI 로 얼마인가 — 질량(kg) · 길이(m) · 시간(s)
struct Units { const char* name; double M, L, T, density; };   // density — 물의 밀도가 그 단위로 얼마인가(어느 단위로 보이는지 말할 때 쓴다)
const Units kUnits[] = {{"t-mm-s", 1000, 1e-3, 1, 1e-9}, {"kg-mm-ms", 1, 1e-3, 1e-3, 1e-6}, {"g-mm-ms", 1e-3, 1e-3, 1e-3, 1e-3}, {"kg-m-s", 1, 1, 1, 1e3}};
const Units* unitsOf(const std::string& s) {
    for (const auto& u : kUnits) if (s == u.name) return &u;
    return nullptr;
}

std::string num(double v, const char* f = "%.6g") {
    char b[48];
    std::snprintf(b, sizeof(b), f, v);
    return b;
}
std::string point(const double* p) { return "(" + num(p[0]) + ", " + num(p[1]) + ", " + num(p[2]) + ")"; }
std::string q(const std::string& s) { return json::quote(util::validUtf8(s)); }

bool slotItems(Lines& y, std::vector<Lines>& items, ConsoleOutput& console);
bool parseKeys(const Lines& y, Config& c, YamlKeyGuard& guard, const std::string& where, bool many, ConsoleOutput& console);

bool parseYaml(const std::string& path, Config& c, ConsoleOutput& console) {
    {
        std::string tab;
        if (yamlScanTabIndent(path, tab)) { console.error(yamlTabIndentMessage(kOp, tab)); return false; }
    }
    YamlKeyGuard guard("place_fragment", {"model", "input", "output", "fragment", "fragment_extra", "target_pid", "target_pids", "at", "align", "axis", "angle",
                             "fragment_units", "deck_units", "pid_refs", "flatten_includes", "strict_no_write", "report", "target_fragment", "slots"});
    YamlKeyGuard slotGuard("place_fragment", {"slot", "fragment", "fragment_extra", "target_pid", "target_pids", "at", "align", "axis", "angle", "fragment_units"});
    YamlIn f(path);
    if (!f.is_open()) { console.error(f.error().empty() ? "Cannot open: " + path : f.error()); return false; }
    yamlSkipBOM(f);
    Lines whole;
    for (std::string ln; std::getline(f, ln);) { if (!ln.empty() && ln.back() == '\r') ln.pop_back(); whole.push_back(ln); }
    std::vector<Lines> items;                            // slots 의 항목마다의 줄(대시는 빈칸으로)
    if (!slotItems(whole, items, console)) return false;
    if (!parseKeys(whole, c, guard, "", !items.empty(), console)) return false;
    for (const Lines& item : items) {
        Config one;
        const std::string where = "slots 의 " + std::to_string(c.slots.size() + 1) + "번째 자리";
        if (!parseKeys(item, one, slotGuard, where, false, console)) return false;
        auto fail = [&](const std::string& s) { console.error(std::string("[") + kOp + "] " + where + (one.slot.empty() ? "" : "(" + one.slot + ")") + ": " + s); return false; };
        if (one.slot.empty()) return fail("slot: 이 필요하다 — 자리의 이름이고 보고서에서 그 자리를 찾는 열쇠다");
        if (one.targets.empty()) return fail("target_pid 가 필요하다 — 그 자리의 원래 부품이다");
        if (one.fragUnits.empty() != c.deckUnits.empty()) return fail(one.fragUnits.empty() ? "deck_units 를 적었으면 자리마다 fragment_units 도 적는다" : "fragment_units 를 적었으면 맨 위에 deck_units 도 적는다");
        for (const Config& other : c.slots) {
            if (other.slot == one.slot) return fail("같은 이름의 자리가 둘이다");
            for (int p : one.targets) if (other.targets.count(p)) return fail("파트 " + std::to_string(p) + " 을(를) 자리 " + other.slot + " 과(와) 나눠 쓴다 — 한 자리만 바꿀 수 없다. 덱에서 파트를 먼저 나눈다");
        }
        one.model = c.model;
        one.output = c.output;
        one.deckUnits = c.deckUnits;
        one.pidRefs = c.pidRefs;
        one.flatten = c.flatten;
        c.slots.push_back(std::move(one));
    }
    return true;
}

// `slots:` 아래의 줄을 항목마다 떼어 낸다(떼어 낸 줄은 비운다). slots 가 없으면 아무것도 하지 않는다
bool slotItems(Lines& y, std::vector<Lines>& items, ConsoleOutput& console) {
    auto indent = [](const std::string& l) { return l.find_first_not_of(' '); };
    auto fail = [&](const std::string& s) { console.error(std::string("[") + kOp + "] " + s); return false; };
    for (size_t i = 0; i < y.size(); ++i) {
        const std::string t = yamlTrimEdges(yamlStripComment(y[i]));
        if (t.rfind("slots", 0) != 0 || t.find(':') == std::string::npos || yamlTrimEdges(t.substr(0, t.find(':'))) != "slots") continue;
        if (!items.empty()) return fail("slots 를 두 번 적었다 — 하나만 적는다");
        if (t.back() != ':') return fail("slots 는 자리마다 「- slot: 이름」 으로 시작하는 목록이다");
        const size_t base = indent(y[i]);
        size_t dash = std::string::npos;
        for (size_t k = i + 1; k < y.size(); ++k) {
            const std::string l = yamlTrimEdges(yamlStripComment(y[k]));
            if (l.empty()) { y[k].clear(); continue; }
            const size_t at = indent(y[k]);
            if (at <= base) break;
            if (l[0] == '-' && (dash == std::string::npos || at == dash)) {
                dash = at;
                items.emplace_back();
                y[k][at] = ' ';
            } else if (items.empty() || at <= dash) return fail("slots 는 자리마다 「- slot: 이름」 으로 시작하는 목록이다: " + l);
            items.back().push_back(y[k]);
            y[k].clear();
        }
        if (items.empty()) return fail("slots 가 비었다 — 넣을 자리가 없으면 이 명령을 부르지 않는다(원래 덱을 그대로 쓴다)");
    }
    return true;
}

// 설정 한 벌(맨 위 또는 slots 의 항목 하나). many 면 맨 위이고 조각의 칸은 항목에 있다
bool parseKeys(const Lines& y, Config& c, YamlKeyGuard& guard, const std::string& where, bool many, ConsoleOutput& console) {
    auto fail = [&](const std::string& s) { console.error(std::string("[") + kOp + "] " + (where.empty() ? "" : where + (c.slot.empty() ? "" : "(" + c.slot + ")") + ": ") + s); return false; };
    std::string pidKey;
    std::set<std::string> seen;
    for (size_t i = 0; i < y.size(); ++i) {
        const std::string t = yamlTrimEdges(y[i]);
        if (t.empty() || t[0] == '#') continue;
        const size_t cp = t.find(':');
        if (cp == std::string::npos) continue;
        const std::string key = yamlTrimEdges(t.substr(0, cp));
        std::string val = yamlDecodeQuotedScalar(yamlTrimEdges(yamlStripComment(t.substr(cp + 1))));
        if (const auto w = guard.check(key, where.empty() ? "" : "slots[]"); !w.empty()) { console.warning(w); continue; }
        if (!seen.insert(key).second) return fail(key + " 를 두 번 적었다 — 하나만 적는다");
        const bool list = key == "target_pid" || key == "target_pids" || key == "at" || key == "axis";
        if (val.empty() && list) {   // 아래 「- N」 줄이 목록이다(플랫폼은 목록을 이 꼴로 낸다)
            std::string items;
            while (i + 1 < y.size()) {
                const std::string n = yamlTrimEdges(yamlStripComment(y[i + 1]));
                if (!n.empty() && n[0] != '#' && n[0] != '-') break;
                ++i;
                if (!n.empty() && n[0] == '-') items += (items.empty() ? "" : ", ") + yamlDecodeQuotedScalar(yamlTrimEdges(n.substr(1)));
            }
            if (items.empty()) return fail(key + " 값이 비었다");
            val = "[" + items + "]";
        }
        if (key == "slots") continue;
        if (many && (list || key == "fragment" || key == "fragment_extra" || key == "align" || key == "angle" || key == "fragment_units" || key == "target_fragment"))
            return fail(key + " 는 slots 와 함께 맨 위에 적지 않는다 — 자리마다 항목 안에 적는다" + (key == "target_fragment" ? "(slots 는 늘 원래 부품을 비운다)" : ""));
        if (key == "slot") c.slot = val;
        else if (key == "model" || key == "input") c.model = val;
        else if (key == "output") c.output = val;
        else if (key == "fragment") {
            if (!val.empty() && val.front() == '[') return fail("fragment 는 파일 하나다 — 나머지 조각은 fragment_extra 에 적는다");
            c.fragment = val;
        }
        else if (key == "fragment_extra") c.extra = val;
        else if (key == "report") c.report = val;
        else if (key == "align") c.align = val;
        else if (key == "fragment_units") c.fragUnits = val;
        else if (key == "deck_units") c.deckUnits = val;
        else if (key == "pid_refs") c.pidRefs = val;
        else if (key == "target_fragment") c.targetFragment = Platform::getFilename(val);
        else if (key == "at") c.at = yamlRealList(key, val, 3);
        else if (key == "axis") c.axis = yamlRealList(key, val, 3);
        else if (key == "angle") c.angle = yamlReal(key, val);
        else if (key == "flatten_includes" || key == "strict_no_write") {
            if (val.empty()) continue;
            bool ok = false;
            (key == "flatten_includes" ? c.flatten : c.strictNoWrite) = yamlBoolValue(val, ok);
            if (!ok) return fail(key + " 는 true 또는 false 여야 한다: " + val);
        } else {
            if (!pidKey.empty()) return fail("target_pid 와 target_pids 를 함께 줬다 — 하나만 적는다");
            pidKey = key;
            bool all = false;
            try {
                AssemblyConfigReader::parsePidValue(val, [&](int p) { if (p == 0) all = true; else if (p > 0) c.targets.insert(p); }, [&](int p) { c.targets.insert(p); });
            } catch (const std::exception& e) { return fail(key + " 값 '" + val + "' — " + e.what() + " — N · N-M · [N, …] 만 받는다"); }
            if (all || c.targets.empty()) return fail(key + " 는 비울 파트 번호여야 한다(all 은 받지 않는다): " + val);
        }
    }
    const bool item = !where.empty();
    if (!item && c.model.empty()) return fail("model: 이 필요하다");
    if (!item && c.output.empty()) return fail("output: 이 필요하다");
    if (c.pidRefs != "strict" && c.pidRefs != "warn") return fail("pid_refs 는 strict 또는 warn 이어야 한다: " + c.pidRefs);
    for (const std::string* u : {&c.fragUnits, &c.deckUnits})
        if (!u->empty() && !unitsOf(*u)) return fail("단위는 t-mm-s · kg-mm-ms · g-mm-ms · kg-m-s 가운데 하나여야 한다: " + *u);
    if (many) return true;
    if (c.fragment.empty()) return fail("fragment: 이 필요하다(부품 앱이 낸 조각 덱)");
    if (!c.targetFragment.empty() && !c.targets.empty()) return fail("target_fragment 와 " + pidKey + " 를 함께 줬다 — 전에 넣은 조각을 통째로 갈면 target_fragment, 파트를 골라 비우면 " + pidKey + " 하나만 적는다");
    if (!c.at.empty() && !c.align.empty()) return fail("at 과 align 은 함께 쓰지 않는다 — 하나만 적는다");
    if (c.at.empty() && c.align.empty() && c.targetFragment.empty())
        return fail("at 과 align 가운데 하나가 필요하다 — at: [x, y, z] 는 조각의 원점이 갈 자리, align: bottom · center · top 은 비우는 파트에 맞춘다");
    if (!c.align.empty() && c.align != "bottom" && c.align != "center" && c.align != "top") return fail("align 은 bottom · center · top 가운데 하나여야 한다: " + c.align);
    if (!c.align.empty() && c.targets.empty() && c.targetFragment.empty()) return fail("align 은 비우는 파트에 맞추는 값이라 target_pid 가 필요하다 — 더하기만 하려면 at: [x, y, z] 를 준다");
    if (!item && c.fragUnits.empty() != c.deckUnits.empty()) return fail("fragment_units 와 deck_units 는 둘 다 적거나 둘 다 뺀다");
    if (!c.axis.empty() && !(std::fabs(c.axis[0]) + std::fabs(c.axis[1]) + std::fabs(c.axis[2]) > 0)) return fail("axis 의 길이가 0 이다");
    c.angled = seen.count("angle") > 0;
    if (!c.axis.empty() && !c.angled) return fail("axis 를 주면 angle(도)도 준다");
    return true;
}

bool readLines(const std::string& path, Lines& out) {
    std::ifstream in(path);
    if (!in.is_open()) return false;
    yamlSkipBOM(in);
    for (std::string l; std::getline(in, l);) { if (!l.empty() && l.back() == '\r') l.pop_back(); out.push_back(l); }
    return true;
}

// 덱이 쓰는 번호 — 정의한 번호와, 정의 없이 쓰인 번호 · 읽지 못한 줄까지 덮는 바닥(top)
struct Used {
    std::array<std::unordered_set<int>, fragment::kCats> ids;
    std::array<int, fragment::kCats> top{};
    std::string openCurve;   // 스스로 짓는 곡선의 번호를 알 수 없는 표(*DEFINE_TABLE_COMPACT)
    std::array<std::vector<std::pair<int, int>>, fragment::kCats> ranges;   // 번호 범위 세트의 구간 — 새 번호가 들어가면 그 세트의 구속 · 하중이 새 조각에도 걸린다
    int rangeAt(int cat, int lo, int hi) const {   // [lo, hi] 와 겹치는 구간의 끝(없으면 0)
        for (const auto& r : ranges[static_cast<size_t>(cat)]) if (lo <= r.second && hi >= r.first) return r.second;
        return 0;
    }
    void add(int cat, int v) { if (v > 0) { ids[static_cast<size_t>(cat)].insert(v); raise(cat, v); } }
    void spot(int cat, int v) { ids[static_cast<size_t>(cat)].insert(v); }   // 정의 없이 적힌 번호 — 바닥(top)은 올리지 않는다(99999999 같은 수 하나가 새 번호를 칸 밖으로 민다)
    void raise(int cat, int v) { top[static_cast<size_t>(cat)] = std::max(top[static_cast<size_t>(cat)], v); }
};

// 줄 수를 모르는 요소 카드의 줄 — 그 줄의 정수를 모두 번호 후보로 본다(붙은 칸은 놓칠 수 있다)
std::vector<int> lineInts(const std::string& line) {
    std::vector<int> out;
    std::string s = line.substr(0, line.find('$'));
    std::replace(s.begin(), s.end(), ',', ' ');
    std::istringstream is(s);
    int v = 0;
    for (std::string t; is >> t;) if (cards::toInt(t, v) && v != 0 && v > INT_MIN) out.push_back(std::abs(v));   // 음수로 적는 곡선 · 세트 번호도 있다
    return out;
}

std::string untitled(const std::string& kw) { return kw.size() > 6 && kw.compare(kw.size() - 6, 6, "_TITLE") == 0 ? kw.substr(0, kw.size() - 6) : kw; }

int catOf(char kind) {
    return cardids::isSet(kind) ? fragment::kSet : kind == 'f' ? fragment::kCurve : kind == 'S' ? fragment::kSection : kind == 'M' ? fragment::kMaterial : kind == 'H' ? fragment::kHourglass : kind == 'K' ? fragment::kContact : fragment::kThermal;
}
// 번호를 물려받는 자리 — 세트는 종류마다 따로다
using Slot = std::pair<int, char>;
Slot slotOf(char kind) { return {catOf(kind), cardids::isSet(kind) ? kind : '\0'}; }
std::string slotLabel(const Slot& s) { return s.second ? cardids::label(s.second) : fragment::catLabel(s.first); }
std::string slotKey(const Slot& s) {
    const char* const k = s.second == 'n' ? "node_" : s.second == 'p' ? "part_" : s.second == 's' ? "segment_" : s.second == 'e' ? "shell_" : s.second == 'h' ? "solid_" : s.second == 't' ? "tshell_" : "";
    return std::string(k) + fragment::catKey(s.first);
}

// 물려받으려면 이름과 함께 종류도 같아야 한다 — 셸 섹션 자리에 솔리드 섹션이, 강체 자리에 변형체가 들어가면 그 번호를 쓰던 카드가 뜻을 잃는다
bool isRigid(const std::string& kw) { return kw.rfind("*MAT_RIGID", 0) == 0 || kw.rfind("*MAT_020", 0) == 0; }
std::string typeOf(const cardids::Id& d) {
    if (d.kind == 'S') return d.kw;
    if (d.kind == 'M') return isRigid(d.kw) ? "rigid" : "";
    if (d.kind == 'f') for (const char* p : {"*DEFINE_CURVE", "*DEFINE_TABLE", "*DEFINE_FUNCTION"}) if (d.kw.rfind(p, 0) == 0) return p;
    return {};
}
std::string foldName(const std::string& s) {             // 대소문자 · 빈칸만 다른 이름은 같은 이름이다
    std::istringstream is(deckscan::upper(s));
    std::string out;
    for (std::string t; is >> t;) out += (out.empty() ? "" : " ") + t;
    return out;
}
// 접어서 보면 한쪽 안에서 서로 다른 이름이 겹치는 조각(Die · DIE)이면 적힌 대로 견준다
bool foldable(const std::vector<std::pair<char, std::string>>& names) {
    std::set<std::pair<char, std::string>> exact(names.begin(), names.end()), folded;
    for (const auto& n : exact) folded.insert({n.first, foldName(n.second)});
    return exact.size() == folded.size();
}

// 매개변수(`&이름`)로 적은 번호 — 정의마다 값이 다른 이름(MUTABLE · LOCAL · 겹친 정의)과 식으로 적은 이름은 값을 단정하지 못한다
struct Params {
    std::map<std::string, std::string> known;             // 정수 값 하나로 정해진 이름(700. 도 정수다)
    std::map<std::string, std::set<int>> open;            // 단정하지 못하는 이름 → 적힌 값들(식으로 적은 것이 있으면 0 도)
};
Params wholeParams(const Lines& L, int fw) {
    std::map<std::string, std::set<int>> values;
    std::set<std::string> formula;
    for (const auto& b : cardcut::blocks(L)) {
        if (b.kw.rfind("*PARAMETER", 0) != 0) continue;
        if (b.kw.find("_EXPRESSION") == std::string::npos) {
            newcontacts::eachParam(L, b, [&](const std::string& n, const std::string& v) { int x = 0; if (cards::flagInt(deckscan::trim(v), x)) values[n].insert(x); });
            continue;
        }
        const size_t w = keywordFieldWidth(L[b.kwLine], fw) >= 20 ? 20 : 10;
        std::string name, text;
        auto close = [&] { int x = 0; if (!name.empty()) { if (cards::flagInt(deckscan::trim(text), x)) values[name].insert(x); else formula.insert(name); } text.clear(); };
        for (size_t li : b.data) {                        // 이름 칸 · 나머지는 식. 이름 칸이 빈 줄은 앞 식의 이음이다
            const size_t comma = L[li].find(','), at = comma < w ? comma + 1 : w;
            const std::string head = deckscan::trim(L[li].substr(0, at - (comma < w ? 1 : 0)));
            if (!head.empty()) { close(); name = deckscan::upper(deckscan::trim(head.substr(1))); }
            if (at < L[li].size()) text += L[li].substr(at);
        }
        close();
    }
    Params p;
    for (const auto& [n, v] : values) { if (v.size() == 1 && !formula.count(n)) p.known.emplace(n, std::to_string(*v.begin())); else p.open.emplace(n, v); }
    for (const auto& n : formula) p.open[n].insert(0);
    return p;
}
// 이름을 값으로 바꾼다. 칸 자리는 지킨다(값이 칸에 안 들어가면 둔다)
void resolveParams(Lines& L, const std::map<std::string, std::string>& params, int fw) {
    if (params.empty()) return;
    size_t w = 10;
    for (std::string& l : L) {
        if (deckscan::isKeywordLine(l)) { w = keywordFieldWidth(l, fw) >= 20 ? 20 : 10; continue; }
        if (l.empty() || l[0] == '$') continue;
        for (size_t p = l.find('&'); p != std::string::npos; p = l.find('&', p + 1)) {
            size_t e = p + 1;
            while (e < l.size() && (std::isalnum(static_cast<unsigned char>(l[e])) || l[e] == '_')) ++e;
            const auto it = params.find(deckscan::upper(l.substr(p + 1, e - p - 1)));
            if (it == params.end()) continue;
            if (cards::commaCard(l)) { l.replace(p, e - p, it->second); continue; }
            size_t a = p / w * w;                        // 그 칸에 그 이름만 있으면 칸을 다 쓴다
            size_t n = std::min(w, l.size() - a);
            std::string v = it->second;
            const std::string cell = deckscan::trim(l.substr(a, n));
            if (cell == "-" + l.substr(p, e - p)) v = "-" + v;
            else if (cell != l.substr(p, e - p)) { a = p; n = e - p; }
            if (v.size() > n && a + n == l.size() && v.size() <= w) { l.resize(a + v.size(), ' '); n = v.size(); }
            if (v.size() <= n) l.replace(a, n, std::string(n - v.size(), ' ') + v);
        }
    }
}

// dangling 이 거짓이면 파트 · 세트 · 곡선 …은 정의한 번호만 센다 — 조각을 갈 때다. 앞선 안내대로 새 번호를 미리 적어 둔 카드를 피하면 그 안내가 틀린 말이 된다.
// 절점 · 요소는 그런 안내가 없어 정의 없이 적힌 번호를 늘 피한다 — 새 조각이 그 번호를 쓰면 구속 · 하중 · 출력이 말없이 새 조각에 걸린다
Used usedIds(const Lines& L, int fw, bool dangling = true) {
    using namespace fragment;
    Used u;
    for (int n : noderefs::defined(L, fw)) u.add(kNode, n);
    u.raise(kNode, scalarNodeMaxId(L));
    auto loose = [&](size_t line) { for (int v : lineInts(L[line])) { u.raise(kElem, v); u.raise(kPart, v); } };
    forEachElementCard(L, [&](const ElementCardView& c) { u.add(kElem, c.eid); u.add(kPart, c.pid); }, [&](size_t line, const std::string&) { loose(line); });
    forEachNonGridElementCard(L, [&](const NonGridElementCard& c) { u.add(kElem, c.eid); for (int p : c.pids) u.add(kPart, p); for (int v : c.ints) u.raise(kElem, v); });
    for (const auto& p : part_cards::parts(L)) { u.add(kPart, p.pid); if (dangling) { u.add(kThermal, p.tmid); u.add(kHourglass, p.hgid); } }
    for (const auto& [id, at] : ModelAssembler::sectionDefinitionLines(L)) { (void)at; u.add(kSection, id); }
    u.raise(kSection, ModelAssembler::sectionIdTop(L));
    if (dangling) for (int m : matids::inUse(L)) u.add(kMaterial, m);
    else for (const auto& [m, at] : matids::definitionLines(L)) { (void)at; u.add(kMaterial, m); }
    u.raise(kHourglass, ModelAssembler::hourglassIdTop(L));
    std::string unknownCurve;                            // 값을 단정하지 못하는 이름은 wholeParams 를 쓰는 걸음이 본다
    for (int id : ModelAssembler::curveIds({&L}, unknownCurve)) u.add(kCurve, id);
    if (unknownCurve.rfind("*DEFINE_TABLE_COMPACT", 0) == 0) u.openCurve = unknownCurve.substr(0, unknownCurve.find(" · "));
    for (const auto& c : ct_parseContacts(L, fw)) u.add(kContact, c.idCid);
    u.raise(kContact, ct_findMaxContactId(L, fw));
    // 첫 칸이 번호인 정의 카드 — 한 키워드에 여럿 쌓는 것(모래시계)은 줄마다 본다
    for (const auto& b : cardcut::blocks(L)) {
        const bool titled = cards::titleLines(b.kw) > 0;
        const int w = keywordFieldWidth(L[b.kwLine], fw) >= 20 ? 20 : 10;
        auto id = [&](size_t k) { return k < b.data.size() ? deckscan::fieldInt(cardcut::cut(L[b.data[k]], w).f, 0) : 0; };
        const size_t first = titled ? 1 : 0;
        if (b.kw.rfind("*SET_", 0) == 0) u.add(kSet, id(first));
        else if (cards::isThermalMaterialKeyword(untitled(b.kw))) for (size_t k = first; k < b.data.size(); ++k) u.add(kThermal, id(k));   // 줄 수가 재질마다 달라 줄마다 본다 — 넘쳐도 번호를 더 띄울 뿐이다
        else if (dangling && b.kw.rfind("*PART_COMPOSITE", 0) == 0) for (size_t k = 2; k < b.data.size(); ++k) {   // 층의 열 재질 — 넷째 · 여덟째 칸
            const auto f = cardcut::cut(L[b.data[k]], w).f;
            u.add(kThermal, deckscan::fieldInt(f, 3));
            u.add(kThermal, deckscan::fieldInt(f, 7));
        }
        else if (b.kw.rfind("*HOURGLASS", 0) == 0) for (size_t k = first; k < b.data.size(); k += first + 1) u.add(kHourglass, id(k));
        else if (b.kw.rfind("*DEFINE_CURVE", 0) == 0 || b.kw.rfind("*DEFINE_TABLE", 0) == 0 || b.kw.rfind("*DEFINE_FUNCTION", 0) == 0) u.add(kCurve, id(first));
        else if (b.kw == "*CONSTRAINED_NODAL_RIGID_BODY") for (size_t k = 0; k < b.data.size(); ++k) u.add(kPart, id(k));   // PID 를 파트와 나눠 쓴다 · 줄마다 정의 하나
        else if (b.kw.rfind("*CONSTRAINED_NODAL_RIGID_BODY", 0) == 0) u.add(kPart, id(first));
    }
    for (const auto& r : noderefs::find(L, fw, [&](int v) { return !u.ids[kNode].count(v); }).refs) u.spot(kNode, r.value);
    for (const auto& r : idrefs::find(L, fw, [&](idrefs::Axis a, int v) { return a == idrefs::Axis::Elem && !u.ids[kElem].count(v); }).refs) u.spot(kElem, r.value);
    if (!dangling) return u;
    cardids::references(L, fw, [&](const cardids::Id& r) { u.add(catOf(r.kind), r.id); });
    std::set<int> loosePids;                             // 정의한 파트가 아닌 수 가운데 파트 번호 칸에 적힌 것
    for (const auto& b : cardcut::blocks(L)) {
        if (b.kw == "*NODE" || (b.kw.rfind("*ELEMENT_", 0) == 0 && b.kw.rfind("*ELEMENT_MASS", 0) != 0) || b.kw.rfind("*DEFINE_CURVE", 0) == 0 || b.kw.rfind("*SET_NODE_LIST", 0) == 0) continue;
        for (size_t li : b.data) for (int v : lineInts(L[li])) if (!u.ids[kPart].count(v)) loosePids.insert(v);
    }
    if (!loosePids.empty()) for (const auto& f : ModelAssembler::partCells(L, loosePids)) for (int v : lineInts(f.text)) if (loosePids.count(v)) u.spot(kPart, v);
    return u;
}

// info 의 참조 무결성 — 정의되지 않은 것을 가리키는 카드 · 망가진 카드. 항목은 「키워드 · 무엇 · 번호」 로 견준다(줄 번호는 앞뒤가 다르다)
struct Trouble { int n = 0; int id = 0; };   // id — 정의되지 않은 그 번호(망가진 카드면 0)
std::map<std::string, Trouble> integrity(const Lines& L, int fw) {
    std::map<std::string, Trouble> out;
    auto dangling = [&](const DanglingRef& d) { Trouble& t = out[d.keyword + ": " + d.what + " " + std::to_string(d.id) + " 이 정의되지 않았습니다"]; ++t.n; t.id = d.id; };
    const auto sets = checkSetReferences(L), parts = checkElementPartReferences(L);
    for (const auto* r : {&sets, &parts}) {
        for (const auto& d : r->dangling) dangling(d);
        for (const auto& d : r->damaged) ++out[d.keyword + ": " + d.what].n;
    }
    for (const auto& d : checkNodeElementDuplicates(L).damaged) ++out[d.keyword + ": " + d.what].n;
    bool any = false;
    const auto def = noderefs::defined(L, fw, &any);
    if (any) {
        size_t last = static_cast<size_t>(-1);
        for (const auto& r : noderefs::find(L, fw, [&](int v) { return !std::binary_search(def.begin(), def.end(), v); }).refs) {
            if (r.line == last) continue;
            last = r.line;
            dangling({0, noderefs::keywordOf(L, r), "절점", r.value});
        }
    }
    for (const auto& d : checkElementReferences(L).dangling) dangling(d);
    return out;
}

double median(const Lines& L) {
    std::vector<double> v;
    for (const auto& [mid, d] : part_cards::densities(L)) { (void)mid; if (d.rho > 0) v.push_back(d.rho); }
    if (v.empty()) return 0;
    std::nth_element(v.begin(), v.begin() + static_cast<std::ptrdiff_t>(v.size() / 2), v.end());
    return v[v.size() / 2];
}
const Units& looksLike(double rho) {
    const Units* best = &kUnits[0];
    for (const auto& u : kUnits)
        if (std::fabs(std::log10(rho / (3 * u.density))) < std::fabs(std::log10(rho / (3 * best->density)))) best = &u;
    return *best;
}

std::array<double, 9> rotation(const Config& c) {
    std::array<double, 9> R{{1, 0, 0, 0, 1, 0, 0, 0, 1}};
    if (c.angle == 0) return R;
    double a[3] = {0, 0, 1};
    if (!c.axis.empty()) std::copy(c.axis.begin(), c.axis.end(), a);
    const double n = std::sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2]), t = c.angle * std::acos(-1.0) / 180.0;
    for (double& v : a) v /= n;
    const double s = std::sin(t), k = std::cos(t);
    const double S[9] = {0, -a[2], a[1], a[2], 0, -a[0], -a[1], a[0], 0};
    for (size_t i = 0; i < 3; ++i)
        for (size_t j = 0; j < 3; ++j) {
            double v = (i == j ? k : 0) + (1 - k) * a[i] * a[j] + s * S[i * 3 + j];
            for (double w : {-1.0, 0.0, 1.0}) if (std::fabs(v - w) < 1e-14) v = w;   // 90° 의 6e-17 을 남기지 않는다
            R[i * 3 + j] = v;
        }
    return R;
}

// 표시 사이에 사람이 더했는지 수로 가리는 카드 — 절점 · 요소는 다른 도구가 블록을 나눌 수 있어 세지 않고, 파트는 파트마다 센다
bool countedCard(const std::string& kw) {
    for (const char* p : {"*CONTACT", "*SET_", "*DEFINE_", "*SECTION", "*MAT_", "*HOURGLASS", "*INITIAL_"}) if (kw.rfind(p, 0) == 0) return true;
    return false;
}

// 키워드마다 카드 내용의 표(주석 · 줄 끝 빈칸은 빼고) — 절점 · 요소는 다른 도구가 번호 · 자리를 바꾸는 것이라 보지 않는다
std::map<std::string, std::string> cardMarks(const Lines& L, size_t from, size_t to) {
    std::map<std::string, std::uint32_t> sum;
    std::string kw;
    bool on = false;
    for (size_t i = from; i < to; ++i) {
        const std::string& l = L[i];
        if (deckscan::isKeywordLine(l)) { kw = deckscan::kwBare(deckscan::keywordToken(l)); on = countedCard(kw) || kw.rfind("*PART", 0) == 0; }
        if (!on || l.empty() || l[0] == '$') continue;
        std::uint32_t& h = sum.emplace(kw, 2166136261u).first->second;
        for (size_t k = 0, n = l.find_last_not_of(" \t") + 1; k <= n; ++k) h = (h ^ (k < n ? static_cast<unsigned char>(l[k]) : 10u)) * 16777619u;
    }
    std::map<std::string, std::string> out;
    for (const auto& [name, h] : sum) { char b[12]; std::snprintf(b, sizeof(b), "%08x", h); out[name] = b; }
    return out;
}

// 덱에 표시 줄로 남은 앞 조각들. 끝 표시가 없으면(다른 도구가 줄을 옮겼다) 어디까지인지 몰라 세지 않는다
std::vector<Earlier> earlierFragments(const Lines& deck, const std::vector<part_cards::Part>& parts) {
    std::vector<Earlier> out;
    const std::string mark = kMark, from = kFrom, to = kTo, rec = kRecord;
    auto nameOf = [&](const std::string& l, const std::string& tail) {
        return l.rfind(mark, 0) == 0 && l.size() > mark.size() + tail.size() && l.compare(l.size() - tail.size(), tail.size(), tail) == 0 ? l.substr(mark.size(), l.size() - mark.size() - tail.size()) : std::string();
    };
    bool open = false;
    Earlier e;
    for (size_t i = 0; i < deck.size(); ++i) {
        const std::string& l = deck[i];
        if (l.empty() || l[0] != '$') continue;
        if (const std::string n = nameOf(l, from); !n.empty()) { e = Earlier(); e.name = n; e.first = i; open = true; continue; }
        if (!open) continue;
        if (l.rfind(rec, 0) == 0) {
            json::Value v;
            std::string err;
            if (!json::parse(l.substr(rec.size()), v, err) || v.type != json::Value::Type::Object) continue;
            auto reals = [&](const char* key, size_t n) {
                std::vector<double> r;
                const json::Value* a = v.get(key);
                if (a) for (const auto& x : a->arr) r.push_back(x.type == json::Value::Type::Int ? static_cast<double>(x.i) : x.d);
                return r.size() == n ? r : std::vector<double>();
            };
            auto text = [&](const char* key) { const json::Value* s = v.get(key); return s && unitsOf(s->s) ? s->s : std::string(); };
            e.at = reals("at", 3);
            e.axis = reals("axis", 3);
            e.box = reals("box", 6);
            const auto turn = reals("angle", 1);
            e.angle = turn.empty() ? 0 : turn[0];
            e.fragUnits = text("fragment_units");
            e.deckUnits = text("deck_units");
            e.probe.clear();
            if (const json::Value* a = v.get("probe")) for (const auto& x : a->arr) {
                std::array<double, 4> p{};
                for (size_t k = 0; k < 4 && k < x.arr.size(); ++k) p[k] = x.arr[k].type == json::Value::Type::Int ? static_cast<double>(x.arr[k].i) : x.arr[k].d;
                if (x.arr.size() == 4) e.probe.push_back(p);
            }
            e.cards.clear();
            if (const json::Value* a = v.get("cards")) for (const auto& [kw, n] : a->obj) e.cards[kw] = static_cast<int>(n.i);
            e.marks.clear();
            if (const json::Value* a = v.get("marks")) for (const auto& [kw, m] : a->obj) e.marks[kw] = m.s;
            e.recorded = !e.at.empty() && !e.axis.empty() && !e.box.empty() && !turn.empty() && e.probe.size() == 3 && !e.cards.empty() && e.fragUnits.empty() == e.deckUnits.empty();
            continue;
        }
        if (nameOf(l, to) != e.name) continue;
        e.last = i;
        std::map<std::string, int> now;
        for (size_t k = e.first; k < e.last; ++k) {
            if (!deckscan::isKeywordLine(deck[k])) continue;
            const std::string kw = deckscan::kwBare(deckscan::keywordToken(deck[k]));
            if (!fragment::refusal(kw).empty()) e.foreign.push_back(k);
            else if (countedCard(kw)) ++now[kw];
        }
        for (const auto& p : parts) if (p.kwLine > e.first && p.kwLine < e.last) { e.pids.insert(p.pid); ++now["*PART"]; }
        for (const auto& [kw, n] : now) if (e.recorded && n > (e.cards.count(kw) ? e.cards[kw] : 0)) e.added += (e.added.empty() ? "" : " · ") + kw;
        const auto marks = cardMarks(deck, e.first, e.last);
        for (const auto& [kw, m] : e.marks) if (const auto it = marks.find(kw); it == marks.end() || it->second != m) e.edited += (e.edited.empty() ? "" : " · ") + kw;
        out.push_back(e);
        open = false;
    }
    return out;
}
// 전에 넣은 조각이 그대로 있나 — 적어 둔 절점 셋의 지금 자리로 본다. moved 에 옮긴 만큼(옮기기만 했을 때)
enum class Pose { Same, Moved, Turned, Unknown };
Pose poseOf(const Earlier& e, const Lines& deck, int fw, double moved[3]) {
    if (!e.recorded) return Pose::Unknown;
    std::map<int, std::array<double, 3>> at;
    int w = fw;
    bool in = false;
    for (size_t i = e.first; i < e.last; ++i) {
        if (deckscan::isKeywordLine(deck[i])) { in = deckscan::kwBare(deckscan::keywordToken(deck[i])) == "*NODE"; w = keywordFieldWidth(deck[i], fw); continue; }
        int nid = 0;
        double p[3];
        if (in && !deck[i].empty() && deck[i][0] != '$' && deckscan::readNodeLine(deck[i], w, nid, p))
            for (const auto& q0 : e.probe) if (static_cast<int>(q0[0]) == nid) at[nid] = {p[0], p[1], p[2]};
    }
    double big = 0, d[3][3];
    for (size_t k = 0; k < 3; ++k) big = std::max(big, std::fabs(e.box[k + 3] - e.box[k]));
    for (size_t n = 0; n < 3; ++n) {
        const auto it = at.find(static_cast<int>(e.probe[n][0]));
        if (it == at.end()) return Pose::Unknown;
        for (size_t k = 0; k < 3; ++k) d[n][k] = it->second[k] - e.probe[n][k + 1];
    }
    bool still = true;
    for (size_t k = 0; k < 3; ++k) {
        moved[k] = std::round(d[0][k] * 1e6) / 1e6;
        for (size_t n = 0; n < 3; ++n) {
            if (std::fabs(d[n][k] - d[0][k]) > 1e-4 * big) return Pose::Turned;
            still = still && std::fabs(d[n][k]) <= 1e-4 * big;
        }
    }
    return still ? Pose::Same : Pose::Moved;
}
std::string describe(const Earlier& e) {
    std::string s = e.name + "(파트 " + std::to_string(e.pids.size()) + " 개";
    if (!e.pids.empty()) s += " · PID " + std::to_string(*e.pids.begin()) + (e.pids.size() > 1 ? " ~ " + std::to_string(*e.pids.rbegin()) : "");
    return s + ")";
}

// 놓은 조각에서 한 줄에 있지 않은 절점 셋(번호 · 좌표) — 요소가 쓰는 절점에서 고른다(쓰이지 않는 절점은 파트를 옮길 때 함께 가지 않는다)
std::string probeText(const Lines& placed, int fw) {
    std::unordered_set<int> used;
    forEachElementCard(placed, [&](const ElementCardView& e) { used.insert(e.nodes.begin(), e.nodes.end()); }, [](size_t, const std::string&) {});
    std::vector<std::array<double, 4>> at;
    bool in = false;
    int w = fw;
    for (const auto& l : placed) {
        if (deckscan::isKeywordLine(l)) { in = deckscan::kwBare(deckscan::keywordToken(l)) == "*NODE"; w = keywordFieldWidth(l, fw); continue; }
        int nid = 0;
        double p[3];
        if (in && !l.empty() && l[0] != '$' && deckscan::readNodeLine(l, w, nid, p) && used.count(nid)) at.push_back({static_cast<double>(nid), p[0], p[1], p[2]});
    }
    if (at.empty()) return {};
    auto far = [&](const std::function<double(const std::array<double, 4>&)>& d) { return *std::max_element(at.begin(), at.end(), [&](const auto& x, const auto& y) { return d(x) < d(y); }); };
    const auto a = at.front();
    auto from = [](const std::array<double, 4>& o, const std::array<double, 4>& x) { return (x[1] - o[1]) * (x[1] - o[1]) + (x[2] - o[2]) * (x[2] - o[2]) + (x[3] - o[3]) * (x[3] - o[3]); };
    const auto b = far([&](const auto& x) { return from(a, x); });
    const auto c = far([&](const auto& x) {
        const double u[3] = {b[1] - a[1], b[2] - a[2], b[3] - a[3]}, v[3] = {x[1] - a[1], x[2] - a[2], x[3] - a[3]};
        const double n[3] = {u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]};
        return n[0] * n[0] + n[1] * n[1] + n[2] * n[2];
    });
    std::string s;
    for (const auto* p : {&a, &b, &c}) s += (s.empty() ? "[" : ", [") + num((*p)[0], "%.0f") + ", " + num((*p)[1], "%.10g") + ", " + num((*p)[2], "%.10g") + ", " + num((*p)[3], "%.10g") + "]";
    return s;
}
std::string marksText(const Lines& placed) {
    std::string s;
    for (const auto& [kw, m] : cardMarks(placed, 0, placed.size())) s += (s.empty() ? "" : ", ") + q(kw) + ": \"" + m + "\"";
    return s;
}
std::string cardsText(const Lines& placed) {
    std::map<std::string, size_t> n;
    n["*PART"] = part_cards::parts(placed).size();
    for (const auto& l : placed) if (deckscan::isKeywordLine(l)) if (const std::string kw = deckscan::kwBare(deckscan::keywordToken(l)); countedCard(kw)) ++n[kw];
    std::string s;
    for (const auto& [kw, k] : n) s += (s.empty() ? "" : ", ") + q(kw) + ": " + std::to_string(k);
    return s;
}

// 옛 조각의 세트 · 곡선 · 재질 …을 쓰던 조각 밖의 카드 — 새 판이 그 번호를 물려받지 않았으면 가리키는 것이 없어진다. 칸을 아는 카드는 못 옮긴 자리로,
// 칸 뜻을 모르는 카드에 같은 수가 있으면 「모르는 자리」 로 담는다. 새 조각이 우연히 같은 번호를 쓰면 물려받은 것이 아니다 — 이름까지 같아야 한다.
// 거꾸로, 입력 덱에서 아무것도 가리키지 않던 번호를 새 조각이 갖게 되면(앞선 안내대로 미리 고쳤거나 우연이다) caught 에 적는다
struct Outside { std::string where; const Lines* text; Lines read; };   // 조각 밖의 줄 — 적힌 그대로 · 읽는 꼴(비운 줄을 치우고 매개변수를 푼 것)
void staleIds(const std::vector<Outside>& outside, const std::vector<cardids::Id>& had, const std::vector<cardids::Id>& has, const fragment::Placement& pl, bool folds, int fw,
              std::vector<ModelAssembler::PidRefFinding>& found, std::vector<std::string>& caught) {
    using cardids::Id;
    using Key = std::pair<char, int>;
    auto same = [&](const std::string& a, const std::string& b) { return folds ? foldName(a) == foldName(b) : a == b; };
    std::set<Key> have;
    std::map<Key, const Id*> born, dead;
    std::map<char, std::string> offer;                   // 새 판에 있는 것 — 어디로 다시 지정할지 보인다
    std::map<char, size_t> many;
    for (const auto& d : has) {
        const Slot slot = slotOf(d.kind);
        const int id = static_cast<int>(pl.id(slot.first, d.id, slot.second));
        if (born.emplace(Key(d.kind, id), &d).second && ++many[d.kind] <= 6) offer[d.kind] += (offer[d.kind].empty() ? "" : ", ") + std::to_string(id) + (d.name.empty() ? "" : "(" + d.name + ")");
    }
    for (const auto& o : outside) for (const auto& d : cardids::defined(o.read, fw)) have.insert({d.kind, d.id});
    std::set<Key> old;
    for (const auto& d : had) {
        const Key key(d.kind, d.id);
        old.insert(key);
        const auto it = born.find(key);
        if (!have.count(key) && (it == born.end() || !same(it->second->name, d.name) || typeOf(*it->second) != typeOf(d))) dead.emplace(key, &d);
    }
    for (const auto& o : outside) {
        const Lines& L = o.read;
        auto put = [&](size_t line, const char* grade, const std::string& kw, const std::string& text) {
            ModelAssembler::PidRefFinding f;
            f.axis = "ID";
            f.keyword = kw;
            f.line = static_cast<int>(line) + 1;
            f.text = (*o.text)[line];
            f.grade = grade;
            f.advice = (o.where.empty() ? "" : o.where + " 의 줄 — ") + text;
            found.push_back(f);
        };
        auto owner = [&](size_t line) { while (line > 0 && !deckscan::isKeywordLine(L[line])) --line; return deckscan::kwBare(deckscan::keywordToken(L[line])); };
        std::set<std::pair<size_t, Key>> said;
        std::set<size_t> told;
        std::vector<std::pair<size_t, std::pair<std::string, std::string>>> maybe;
        cardids::references(L, fw, [&](const Id& r) {
            const Key key(r.kind, r.id);
            const auto it = dead.find(key);
            if (it == dead.end()) {
                const auto b = born.find(key);
                if (b != born.end() && !have.count(key) && !old.count(key) && said.insert({r.line, key}).second)
                    caught.push_back((o.where.empty() ? "" : o.where + " ") + "line " + std::to_string(r.line + 1) + " " + owner(r.line) + " → " + cardids::label(r.kind) + " " + std::to_string(r.id) + (b->second->name.empty() ? "(이름 없음)" : "(" + b->second->name + ")"));
                return;
            }
            if (!said.insert({r.line, key}).second) return;
            told.insert(r.line);
            const Id& was = *it->second;
            const std::string what = "옛 조각의 " + std::string(cardids::label(r.kind)) + " " + std::to_string(r.id) + (was.name.empty() ? "(이름 없음)" : "(" + was.name + ")");
            for (const auto& [k, d] : born)
                if (k.first == r.kind && !was.name.empty() && same(d->name, was.name) && typeOf(*d) != typeOf(was)) {
                    put(r.line, "left", owner(r.line), what + " 을(를) 쓰는데 새 판에서 이름은 같지만 종류가 다릅니다(" + was.kw + " → " + d->kw + " · 새 번호 " + std::to_string(k.second) + ") — 이 카드에 맞는지 보고 다시 지정하세요");
                    return;
                }
            const auto there = offer.find(r.kind);
            put(r.line, "left", owner(r.line), what + " 을(를) 쓰는데 새 판에 같은 이름의 것이 없습니다 — " +
                (there == offer.end() ? "새 판에는 " + std::string(cardids::label(r.kind)) + "이(가) 없습니다. 이 카드를 고치거나 앱에서 그것을 함께 내보내세요"
                                  : "새 판에 있는 것 " + there->second + (many[r.kind] > 6 ? " …" : "") + " 가운데 하나로 다시 지정하거나, 앱에서 이름을 옛 판과 같게 내보내세요"));
        }, [&](const cardcut::Block& b, bool curves) {
            if (dead.empty()) return;
            for (size_t li : b.data)
                for (int v : lineInts(L[li])) {
                    std::string what;
                    for (const auto& [k, d] : dead) if (k.second == v && (curves ? k.first == 'f' : cardids::isSet(k.first) || k.first == 'f' || k.first == 'K')) { (void)d; what += (what.empty() ? "" : " · ") + std::string(cardids::label(k.first)); }
                    if (curves && li == b.data.front()) continue;   // 재질의 첫 줄은 재질 번호 · 밀도 · 탄성이다
                    if (what.empty()) continue;
                    maybe.push_back({li, {b.kw, "없어진 " + what + " " + std::to_string(v) + " 과(와) 같은 수가 있습니다 — 칸 뜻을 모르는 카드입니다. 그 번호를 가리키는 칸이면 고치세요"}});
                    return;
                }
        });
        for (const auto& m : maybe) if (!told.count(m.first)) put(m.first, "maybe", m.second.first, m.second.second);   // 아는 칸으로 이미 말한 줄은 되풀이하지 않는다
    }
}

// pids 를 파트 번호 칸에 적은 줄 — 앞에 붙인 한 줄이 칸 폭을 정한다(인클루드는 제 *KEYWORD 가 없을 수 있다)
std::vector<ModelAssembler::PidRefFinding> partLines(const Lines& L, int fw, const std::set<int>& pids) {
    Lines t{fw >= 20 ? "*KEYWORD LONG=Y" : fw == 10 ? "*KEYWORD I10=Y" : "*KEYWORD"};
    t.insert(t.end(), L.begin(), L.end());
    auto out = ModelAssembler::partCells(t, pids);
    for (auto& f : out) --f.line;
    return out;
}

// 번호를 매개변수로 적은 자리 — 참조를 옮기는 걸음은 덱의 글자를 보므로 여기서 말한다. 비운 절점 · 요소를 적은 줄은 못 옮긴 자리로,
// 값을 단정하지 못하는 이름이 번호 칸에 있는 줄은 「모르는 자리」 로 담는다(그 이름을 덱에 없을 번호로 바꿔 읽어 번호 칸인지 가린다)
void namedCells(const std::vector<Outside>& outside, const Params& params, const Used& brought, const ModelAssembler::PlacedRefs& refs, int fw, std::vector<ModelAssembler::PidRefFinding>& found) {
    const int kProbe = 98765431;
    auto lost = [&](int v) {
        return refs.deadPids.count(v) || refs.deadNodes.count(v) || refs.deadSolids.count(v) || refs.deadShells.count(v) || refs.deadTshells.count(v) ||
               std::any_of(brought.ids.begin(), brought.ids.end(), [&](const auto& s) { return s.count(v) > 0; });
    };
    std::map<std::string, std::string> probe;            // 어느 값도 없어진 번호가 아니면 말하지 않는다
    for (const auto& [n, v] : params.open) if (std::any_of(v.begin(), v.end(), [&](int x) { return x == 0 || lost(x); })) probe.emplace(n, std::to_string(kProbe));
    for (const auto& o : outside) {
        const Lines& L = o.read;
        std::set<size_t> said;
        auto put = [&](size_t line, const char* grade, const std::string& text) {
            if (!said.insert(line).second) return;
            size_t k = line;
            while (k > 0 && !deckscan::isKeywordLine(L[k])) --k;
            ModelAssembler::PidRefFinding f;
            f.axis = "ID";
            f.keyword = deckscan::kwBare(deckscan::keywordToken(L[k]));
            f.line = static_cast<int>(line) + 1;
            f.text = (*o.text)[line];
            f.grade = grade;
            f.advice = (o.where.empty() ? "" : o.where + " 의 줄 — ") + text;
            found.push_back(f);
        };
        auto dead = [&](size_t line, const char* what, int v) {
            if (L[line] != (*o.text)[line]) put(line, "left", std::string("비운 파트의 ") + what + " " + std::to_string(v) + " 을(를) 매개변수로 적은 줄입니다 — 번호를 값으로 적어 다시 돌리거나 카드를 고치세요");
        };
        for (const auto& r : noderefs::find(L, fw, [&](int v) { return refs.deadNodes.count(v) > 0; }).refs) dead(r.line, "절점", r.value);
        for (const auto& r : idrefs::find(L, fw, [](idrefs::Axis a, int) { return a == idrefs::Axis::Elem; }).refs) {
            const auto family = idrefs::elemFamily(idrefs::keywordOf(L, r));
            const auto& gone = family == idrefs::ElemFamily::Shell ? refs.deadShells : family == idrefs::ElemFamily::TShell ? refs.deadTshells : refs.deadSolids;
            if (family != idrefs::ElemFamily::Beam && gone.count(r.value)) dead(r.line, "요소", r.value);
        }
        if (probe.empty()) continue;
        Lines t = L;
        resolveParams(t, probe, fw);
        std::map<size_t, std::string> at;                // 줄 → 무슨 번호
        auto hit = [&](size_t line, const std::string& what) { if (t[line] != L[line]) at.emplace(line, what); };
        cardids::references(t, fw, [&](const cardids::Id& r) { if (r.id == kProbe) hit(r.line, cardids::label(r.kind)); });
        for (const auto& d : cardids::defined(t, fw)) if (d.id == kProbe) hit(d.line, cardids::label(d.kind));
        for (const auto& p : part_cards::parts(t)) if (p.pid == kProbe) hit(p.card, "파트");
        for (const auto& f : partLines(t, fw, {kProbe})) hit(static_cast<size_t>(f.line - 1), "파트");
        for (const auto& r : noderefs::find(t, fw, [&](int v) { return v == kProbe; }).refs) hit(r.line, "절점");
        for (const auto& r : idrefs::find(t, fw, [&](idrefs::Axis a, int v) { return a == idrefs::Axis::Elem && v == kProbe; }).refs) hit(r.line, "요소");
        for (const auto& [line, what] : at) {
            const std::string text = deckscan::upper((*o.text)[line]);
            std::string names, why;
            for (const auto& [n, v] : params.open) {
                const size_t p = text.find("&" + n), e = p + 1 + n.size();
                if (!probe.count(n) || p == std::string::npos || (e < text.size() && (std::isalnum(static_cast<unsigned char>(text[e])) || text[e] == '_'))) continue;
                std::string all;
                for (int x : v) if (x != 0) all += (all.empty() ? "" : " · ") + std::to_string(x);
                names += (names.empty() ? "&" : ", &") + n;
                why = v.count(0) ? "식으로 적혀 있습니다" : "정의마다 값이 다릅니다: " + all;
            }
            put(line, "maybe", what + " 번호를 매개변수 " + names + " 로 적었는데 값을 단정할 수 없습니다(" + why + ") — 없어지거나 바뀐 번호를 가리키지 않는지 보세요");
        }
    }
}

// 그 줄(1-기반)이 든 접촉 · 세트 카드의 번호와 제목 — 보고서의 줄 번호만으로는 다른 도구가 그 카드를 짚지 못한다
struct Named { int id = 0; std::string title; };
Named namedCard(const Lines& L, const std::vector<cardids::Id>& ids, int line) {
    Named out;
    size_t at = static_cast<size_t>(std::max(line, 1)) - 1;
    if (line < 1 || at >= L.size()) return out;
    size_t kw = at;
    while (kw > 0 && !deckscan::isKeywordLine(L[kw])) --kw;
    for (const auto& d : ids) if ((d.kind == 'K' || cardids::isSet(d.kind)) && d.line >= kw && d.line <= at) out = {d.id, d.name};
    return out;
}

struct Span { int lo = INT_MAX, hi = 0; size_t n = 0; };
Span spanOf(const std::unordered_set<int>& s) {
    Span r;
    for (int v : s) { r.lo = std::min(r.lo, v); r.hi = std::max(r.hi, v); ++r.n; }
    return r;
}

struct Total { part_cards::Box box; double mass = 0; std::string why; size_t elems = 0; };
Total total(const std::map<int, part_cards::Body>& bodies) {
    Total t;
    for (const auto& [pid, b] : bodies) {
        if (b.box.any) { t.box.add(b.box.lo); t.box.add(b.box.hi); }
        t.mass += b.mass;
        t.elems += b.elems;
        if (!b.massWhy.empty() && t.why.empty()) t.why = "PID " + std::to_string(pid) + " — " + b.massWhy;
    }
    return t;
}

std::string boxJson(const part_cards::Box& b) {
    if (!b.any) return "null";
    auto v = [](const double* p) { return "[" + num(p[0], "%.10g") + ", " + num(p[1], "%.10g") + ", " + num(p[2], "%.10g") + "]"; };
    return "{\"min\": " + v(b.lo) + ", \"max\": " + v(b.hi) + "}";
}

// 묶는 접촉 가운데 새 파트에 닿는데 두 면이 묶이지 않을 만큼 벌어진 것 — 카드를 이어 줘도 면이 떨어져 있으면 솔버는 경고만 하고 묶지 않는다(Vol_I 11-124).
// 쓸 덱을 읽어 내보내기(export)와 같은 자로 잰다. from ~ to 는 산출에서 조각의 표시 줄 — 그 사이의 접촉은 앱이 정한 것이라 보지 않는다. was · gone 은 넣기 전의 덱과 비운 파트다
std::vector<std::string> tiesApart(const std::string& deck, const std::string& shown, const std::vector<int>& pids, size_t from, size_t to, const std::string& was, const std::set<int>& gone) {
    solver_export::Model m;
    std::string why;
    if (!solver_export::buildModel(deck, m, why, true)) {
        if (const size_t p = why.find(deck); p != std::string::npos) why.replace(p, deck.size(), shown);
        return {"묶는 접촉의 두 면이 벌어졌는지 재지 못했다 — " + why};
    }
    std::vector<std::string> out;
    const auto apart = solver_export::apartTies(m, std::set<int>(pids.begin(), pids.end()));
    // 파트 세트에 여럿이 든 접촉은 옛 파트도 묶이지 않던 것일 수 있다 — 넣기 전의 덱에서 같은 카드를 재어 그런 것은 말하지 않는다(세트로 적은 접촉은 카드의 글자가 그대로다)
    auto card = [](const solver_export::Model& x, int block) {
        const auto& b = x.deck.blocks[static_cast<size_t>(block)];
        std::string s;
        for (size_t i = b.begin; i < b.end; ++i) if (x.deck.lines[i].rfind('$', 0) != 0) s += x.deck.lines[i] + "\n";   // 블록 끝에는 조각의 표시 줄이 붙어 있을 수 있다
        return s;
    };
    std::set<std::string> loose;
    if (solver_export::Model x; !gone.empty() && std::any_of(apart.begin(), apart.end(), [](const auto& t) { return t.others && t.why.empty(); }) && solver_export::buildModel(was, x, why, true))
        for (const auto& t : solver_export::apartTies(x, gone)) if (t.why.empty()) loose.insert(card(x, t.block));
    for (const auto& t : apart) {
        const auto& b = m.deck.blocks[static_cast<size_t>(t.block)];
        const bool main = b.file == m.deck.files.front();
        const size_t line = static_cast<size_t>(b.line);
        if ((main && line >= from && line <= to) || (t.others && loose.count(card(m, t.block)))) continue;
        const std::string who = "묶는 접촉" + (t.id ? " " + std::to_string(t.id) : std::string()) + "(" + (main ? "산출" : Platform::getFilename(b.file)) + " line " + std::to_string(line) + " " + b.keyword + ")";
        if (!t.why.empty()) out.push_back(who + " — 두 면 사이를 재지 못했다: " + t.why + ". 새 파트가 상대 면에 붙어 있는지 직접 본다");
        else if (t.gap > t.reach) {
            const int o = std::abs(t.option);
            const std::string rule = !t.glue ? "Vol_I 11-124" : "Vol_I 11-41 의 MPP 값" + (t.smp > t.reach ? " — SMP 는 " + num(t.smp, "%.4g") : std::string());
            const std::string then = !t.glue ? "솔버는 경고만 하고 묶지 않아 두 파트가 떨어진다" : o == 1 || o == 3 ? "닿기 전에는 붙지 않는다 — OPTION " + std::to_string(t.option) + " 이라 나중에 닿은 절점은 그때 붙는다"
                                                                                               : "처음에 닿아 있지 않은 절점은 붙지 않아 두 파트가 떨어진다";
            out.push_back(who + "에서 새 파트의 면이 상대 면과 벌어져 있다 — 가장 가까운 곳이 " + num(t.gap, "%.4g") + " 이고 묶임 거리는 " + num(t.reach, "%.4g") + " 이다(" + rule + "). " + then + ". 조각의 자리(at · align)를 맞춘다 — 접촉 카드는 바꾸지 않았다");
        } else
            out.push_back(who + "에 묶일 절점이 없다 — 두 면은 가깝지만(가장 가까운 곳 " + num(t.gap, "%.4g") + ") " + (t.both ? "두 면의 절점 " + std::to_string(t.asked) + " 개를 서로의" : "SURFA 의 절점 " + std::to_string(t.asked) + " 개를 SURFB 의") + " 면에 내린 자리가 모두 면 밖이거나 묶임 거리 밖이다" +
                          (t.both ? std::string() : ". SURFA 의 절점이 SURFB 의 면에 묶인다(Vol_I 11-9) — 성긴 쪽이 SURFA 면 두 면을 바꿔 적는다"));
    }
    return out;
}

}  // namespace

namespace {

int placeSlots(const Config& c, const std::string& yamlFile, ConsoleOutput& console);

// 조각 하나를 넣는다. step 이 있으면 slots 의 한 걸음 — 덱은 step 이 준 임시 파일에 쓰고 보고서 글은 돌려준다
int place(Config c, const std::string& yamlFile, ConsoleOutput& console, Step* step) {
    auto fail = [&](const std::string& s) {
        console.error(std::string("[") + kOp + "] " + (step ? "자리 " + c.slot + ": " : "") + s + (step && !step->first ? " (줄 번호는 앞 자리들을 바꾼 덱의 것이다)" : "") + " — 덱을 쓰지 않았다");
        return 1;
    };
    const bool dotK = c.output.size() > 2 && deckscan::upper(c.output.substr(c.output.size() - 2)) == ".K";
    const std::string stem = dotK ? c.output.substr(0, c.output.size() - 2) : c.output, outPath = dotK ? c.output : c.output + ".k";
    const std::string reportPath = c.report.empty() ? stem + "_place_fragment.json" : c.report;
    if (!step) {
        auto reads = output_guard::configAndModel(yamlFile, c.model);
        reads.push_back({c.fragment, "fragment"});
        if (!c.extra.empty()) reads.push_back({c.extra, "fragment_extra"});
        if (output_guard::refuse(kOp, {outPath, reportPath}, reads, console)) return 1;
    }

    // ── 1. 덱과 조각을 읽는다 ─────────────────────────────────────────────────
    const std::string modelOrig = c.model;
    include_closure::FlatDeck flat;
    if (c.flatten) {
        std::string why;
        if (!flat.make(c.model, why)) return fail("flatten_includes: " + why);
        if (flat.active()) {
            console.info("flatten_includes: 인클루드 " + std::to_string(flat.files()) + "개를 펼쳐 한 덱으로 고친다 — 산출은 홀로 선다");
            c.model = flat.path();
        }
    }
    Lines deck;
    if (!readLines(c.model, deck)) return fail("모델을 열 수 없다: " + modelOrig);
    if (!step || step->first) if (const std::string w = midorder::tet10OrderWarning(c.model); !w.empty()) console.warning(w);
    const auto closure = include_closure::readScan(c.model, deck);   // 폭이 다른 인클루드도 주 덱과 한 줄로 이어 읽는다
    const Lines tail(deck.begin() + static_cast<std::ptrdiff_t>(std::min(deck.size(), deckscan::firstEndLine(deck))), deck.end());   // *END 와 그 뒤
    deck.resize(deck.size() - tail.size());
    const size_t mainEnd = deck.size();
    const int fw = deckFieldWidth(deck);
    if (!closure.complete()) {   // 못 본 파일의 번호와 겹쳐도, 그 안에서 비운 파트를 가리켜도 알 수 없다
        if (c.pidRefs != "warn") return fail("덱의 인클루드를 다 읽지 못했다 — " + include_closure::unreadText(closure, nullptr) + ". 그 안의 번호와 겹치거나 그 안에서 비운 파트를 가리켜도 알 수 없다. 빠진 파일을 함께 주거나 한 덱으로 펼쳐 준다(알고도 넣으려면 pid_refs: warn)");
        ids::warnGaps(console, closure, "그 안의 번호와 겹칠 수 있고, 그 안에서 비운 파트를 가리켜도 찾지 못합니다");
    }
    if (!closure.files.empty()) {
        auto folder = [](const std::string& p) { const std::string d = deckscan::dirOf(p); return d.empty() ? std::string(".") : d; };
        if (!include_closure::sameFile(folder(c.model), folder(outPath)))
            return fail("덱에 *INCLUDE 가 " + std::to_string(closure.files.size()) + " 개 있는데 산출을 다른 폴더(" + folder(outPath) + ")에 쓰면 그 이름이 어긋난다 — output 을 덱과 같은 폴더로 두거나 flatten_includes: true 로 한 덱으로 펼친다");
    }

    std::vector<Fragment::File> files;
    for (const std::string& p : {c.fragment, c.extra}) {
        if (p.empty()) continue;
        files.push_back({Platform::getFilename(p), {}});
        if (!readLines(p, files.back().lines)) return fail("조각을 열 수 없다: " + p);
    }
    Fragment frag;
    std::string why;
    if (!frag.read(files, why)) return fail(why);
    for (const auto& n : frag.notes()) console.warning(n);

    // ── 2. 비울 파트 ─────────────────────────────────────────────────────────
    Lines all = deck;
    for (const auto& f : closure.files) all.insert(all.end(), f.lines.begin(), f.lines.end());
    const char* const kFlat = " — 이 op 은 주 덱만 고친다. flatten_includes: true 로 한 덱으로 펼쳐 돌린다";
    // 전에 넣은 조각 — 통째로 갈면 그 조각이 가져온 세트 · 접촉 · 재질까지 함께 비운다. target_pids 가 한 조각의 파트를 다 적었어도 같다
    std::vector<Earlier> replaced;
    std::string reused;                                  // 적지 않아 지난번 값을 쓴 칸
    {
        const auto was = earlierFragments(deck, part_cards::parts(deck));
        if (!c.targetFragment.empty()) {
            std::string have;
            for (const auto& e : was) {
                have += (have.empty() ? "" : ", ") + describe(e);
                if (e.name == c.targetFragment || e.name.substr(0, e.name.find(" + ")) == c.targetFragment) replaced.push_back(e);
            }
            const bool torn = std::any_of(deck.begin(), deck.end(), [](const std::string& l) { return l.rfind(kMark, 0) == 0; });
            if (replaced.empty()) return fail("target_fragment " + c.targetFragment + " — 이 덱에 그 이름으로 넣은 조각이 없다. " +
                                              (have.empty() ? "place_fragment 가 남긴 표시 줄이 " + std::string(closure.files.empty() ? "" : "주 덱에 ") + (torn ? "일부만 남았다" : "하나도 없다") + "(다른 도구가 주석을 지웠" + (closure.files.empty() ? "" : "거나 인클루드 안에 있") + "을 수 있다) — target_pids 로 비울 파트를 적는다" : "있는 조각 — " + have));
            if (replaced.size() > 1) return fail("target_fragment " + c.targetFragment + " — 같은 이름으로 넣은 조각이 " + std::to_string(replaced.size()) + " 개다: " + have + ". 갈 것의 파트를 target_pids 로 적는다(N-M 도 된다)");
            const Earlier& e = replaced.front();
            if (e.pids.empty()) return fail("target_fragment " + e.name + " — 그 조각의 파트가 덱에 남아 있지 않다. target_pids 로 비울 파트를 적는다");
            c.targets = e.pids;
            const bool place = c.at.empty() && c.align.empty(), onAxis = !e.axis.empty() && (e.axis[0] != 0 || e.axis[1] != 0);
            const std::string turned = e.recorded ? "지난번 각도는 " + num(e.angle) + (onAxis ? "(축 " + point(e.axis.data()) + ")" : "") + " 이다" : "지난번 자리 · 각도를 적은 줄이 없다";
            double moved[3] = {0, 0, 0};
            const Pose pose = poseOf(e, deck, fw, moved);
            if (pose == Pose::Moved && place) {
                double to[3];
                for (size_t k = 0; k < 3; ++k) to[k] = e.at[k] + moved[k];
                return fail("전에 넣은 조각 " + e.name + " 이 그 뒤로 " + point(moved) + " 만큼 옮겨졌다 — 지난번 자리를 쓰지 않는다. 옮긴 자리에 넣으려면 at: [" + num(to[0], "%.10g") + ", " + num(to[1], "%.10g") + ", " + num(to[2], "%.10g") + "] 를 적는다(align 도 된다)");
            }
            if ((pose == Pose::Turned || pose == Pose::Unknown) && (place || !c.angled))
                return fail("전에 넣은 조각 " + e.name + (pose == Pose::Turned ? " 이 그 뒤로 돌려졌거나 모양이 바뀌었다" : " 이 그대로인지 알 수 없다(적어 둔 절점을 찾지 못했다 — 다른 도구가 절점 번호를 바꾸면 이렇게 된다)") +
                            " — 지난번 " + (place ? "자리와 각도를" : "각도를") + " 쓰지 않는다. " + (place ? "at(또는 align)과 angle 을" : "angle 을") + " 함께 적는다(돌리지 않으면 angle: 0). " + turned);
            if (place) { c.at = e.at; reused = "자리 " + point(e.at.data()); }
            if (!c.angled) {
                c.angle = e.angle;
                c.axis = e.axis;
                if (e.angle != 0) reused += (reused.empty() ? "" : " · ") + std::string("각도 ") + num(e.angle) + (onAxis ? " · 축 " + point(e.axis.data()) : "");
            } else if (c.axis.empty() && e.recorded && onAxis) {
                c.axis = e.axis;
                reused += (reused.empty() ? "" : " · ") + std::string("축 ") + point(e.axis.data());
            }
            if (e.recorded && c.fragUnits.empty() && !e.fragUnits.empty()) {
                c.fragUnits = e.fragUnits;
                c.deckUnits = e.deckUnits;
                reused += (reused.empty() ? "" : " · ") + std::string("단위 ") + e.fragUnits + " → " + e.deckUnits;
            }
            replaced.front().recorded = place;           // 아래 자리 확인은 지난번 자리를 쓸 때만 한다
        } else {
            for (const auto& e : was) if (!e.pids.empty() && std::includes(c.targets.begin(), c.targets.end(), e.pids.begin(), e.pids.end())) replaced.push_back(e);
            if (!replaced.empty()) forEachElementCard(deck, [&](const ElementCardView& x) {   // 넣은 뒤 요소의 파트를 바꾼 조각은 통째로 뺄 수 없다 — 고른 파트만 비운다
                if (!c.targets.count(x.pid)) replaced.erase(std::remove_if(replaced.begin(), replaced.end(), [&](const Earlier& e) { return x.line > e.first && x.line < e.last; }), replaced.end());
            }, [](size_t, const std::string&) {});
            for (auto& e : replaced) e.recorded = false;
        }
        for (const auto& e : replaced)
            if (!e.added.empty()) return fail("조각 " + e.name + " 의 표시 줄 사이에 넣을 때 없던 " + e.added + " 카드가 있다 — 조각을 갈면 함께 없어진다. 그 카드를 " + std::string(kMark) + e.name + kTo + " 줄 아래로 옮기고 다시 돌린다");
    }
    std::vector<char> fragLine(mainEnd, 0);                  // 갈아 끼우는 조각의 줄 — 그 사이에 사람이 적은 카드(조각이 담을 수 없는 것)는 뺀다
    for (const auto& e : replaced) {
        std::fill(fragLine.begin() + static_cast<std::ptrdiff_t>(e.first), fragLine.begin() + static_cast<std::ptrdiff_t>(e.last) + 1, 1);
        for (size_t k : e.foreign) for (size_t i = k; i < e.last && (i == k || !deckscan::isKeywordLine(deck[i])); ++i) fragLine[i] = 0;
    }
    auto inside = [&](size_t li) { return li < mainEnd && fragLine[li]; };
    std::map<int, std::string> partName;
    std::vector<part_cards::Part> targetCards;
    for (const auto& p : part_cards::parts(all)) {
        partName.emplace(p.pid, p.name);
        if (!c.targets.count(p.pid)) continue;
        if (p.kwLine >= mainEnd) return fail("비울 파트 " + std::to_string(p.pid) + " 의 *PART 가 인클루드 " + include_closure::partFile(closure, p.pid) + " 안에 있다" + kFlat);
        targetCards.push_back(p);
    }
    for (int p : c.targets)
        if (!partName.count(p)) {
            std::string have;
            size_t n = 0;
            for (const auto& [pid, name] : partName) if (++n <= 12) have += (have.empty() ? "" : ", ") + std::to_string(pid) + (name.empty() ? "" : "(" + name + ")");
            return fail("비울 파트 " + std::to_string(p) + " 이 덱에 없다. 있는 파트 — " + have + (n > 12 ? " … 모두 " + std::to_string(n) + "개" : ""));
        }
    ModelAssembler::PlacedRefs refs;
    refs.deadPids = c.targets;
    refs.closure = &closure;
    std::vector<char> gone(mainEnd, 0);
    std::set<int> mine;                                  // 비우는 요소가 쓰는 절점
    size_t removedElems = 0;
    std::string bad;
    if (!c.targets.empty()) {
        forEachElementCard(all, [&](const ElementCardView& e) {
            if (!c.targets.count(e.pid)) {
                if (e.line < mainEnd && inside(e.line) && bad.empty()) bad = "전에 넣은 조각의 줄 안에 비우지 않는 파트 " + std::to_string(e.pid) + " 의 요소가 있다 — 넣은 뒤 요소의 파트를 바꾼 덱이다. 그 요소의 파트를 되돌리거나, target_fragment 대신 target_pids 로 비울 파트를 골라 적는다(그러면 옛 조각의 세트 · 재질 카드가 덱에 남는다)";
                return;
            }
            if (e.line >= mainEnd) { if (bad.empty()) bad = "비울 파트 " + std::to_string(e.pid) + " 의 요소가 인클루드 안에 있다" + kFlat; return; }
            for (size_t li : *e.own) gone[li] = 1;
            ++removedElems;
            (e.family == ElemFamily::SHELL ? refs.deadShells : e.family == ElemFamily::TSHELL ? refs.deadTshells : refs.deadSolids).insert(e.eid);
            mine.insert(e.nodes.begin(), e.nodes.end());
        }, [&](size_t line, const std::string& kw) {
            for (int v : lineInts(all[line])) if (c.targets.count(v) && bad.empty()) bad = "line " + std::to_string(line + 1) + " " + kw + " — 줄 수를 모르는 요소 카드가 비울 파트의 것일 수 있다";
        });
        forEachNonGridElementCard(all, [&](const NonGridElementCard& e) {
            for (int p : e.pids) if (c.targets.count(p) && bad.empty()) bad = "비울 파트 " + std::to_string(p) + " 에 " + e.keyword + " 요소가 있다 — 솔리드 · 셸 · 두께 셸 파트만 비운다";
        });
        if (!bad.empty()) return fail(bad);
    }
    {   // 갈아 끼우는 조각이 가져온 절점은 요소가 안 써도 함께 비운다
        bool in = false;
        int w = fw;
        for (size_t i = 0; i < mainEnd && !replaced.empty(); ++i) {
            if (deckscan::isKeywordLine(deck[i])) { in = inside(i) && deckscan::kwBare(deckscan::keywordToken(deck[i])) == "*NODE"; w = keywordFieldWidth(deck[i], fw); continue; }
            int nid = 0;
            double p[3];
            if (in && !deck[i].empty() && deck[i][0] != '$' && deckscan::readNodeLine(deck[i], w, nid, p)) mine.insert(nid);
        }
    }
    // 이웃과 나눠 쓰는 절점 — 남긴다. 새 조각은 그 절점에 붙지 않으니 못 옮긴 자리다
    std::set<int> shared;
    struct Neighbour { std::set<int> nodes; size_t line = 0; std::string kw; };
    std::map<int, Neighbour> neighbours;
    if (!mine.empty()) {
        auto use = [&](int pid, size_t line, const std::string& kw, const std::vector<int>& nodes) {
            for (int n : nodes)
                if (mine.count(n)) { shared.insert(n); Neighbour& b = neighbours[pid]; if (b.nodes.empty()) { b.line = line; b.kw = kw; } b.nodes.insert(n); }
        };
        forEachElementCard(all, [&](const ElementCardView& e) { if (!c.targets.count(e.pid)) use(e.pid, e.line, *e.keyword, e.nodes); },
                           [&](size_t line, const std::string& kw) { use(0, line, kw, lineInts(all[line])); });
        forEachNonGridElementCard(all, [&](const NonGridElementCard& e) { if (e.keyword.rfind("*ELEMENT_MASS", 0) != 0) use(e.pid, e.line, e.keyword, e.known ? e.nodes : e.ints); });
    }
    {
        bool in = false;
        int w = fw;
        for (size_t i = 0; i < mainEnd; ++i) {
            if (deckscan::isKeywordLine(deck[i])) { in = deckscan::kwBare(deckscan::keywordToken(deck[i])) == "*NODE"; w = keywordFieldWidth(deck[i], fw); continue; }
            int nid = 0;
            double p[3];
            if (!in || deck[i].empty() || deck[i][0] == '$' || !deckscan::readNodeLine(deck[i], w, nid, p)) continue;
            if (mine.count(nid) && !shared.count(nid)) { gone[i] = 1; refs.deadNodes.insert(nid); }
        }
        size_t outside = 0;
        for (int n : mine) if (!shared.count(n) && !refs.deadNodes.count(n)) ++outside;
        if (outside && !closure.files.empty()) return fail("비울 파트의 절점 " + std::to_string(outside) + " 개가 인클루드 안에 있다" + kFlat);
    }
    for (const auto& p : targetCards) for (size_t i = p.title; i <= p.last; ++i) gone[i] = 1;
    Lines came{fw >= 20 ? "*KEYWORD LONG=Y" : fw == 10 ? "*KEYWORD I10=Y" : "*KEYWORD"};   // 갈아 끼우는 조각이 가져온 줄
    for (const auto& e : replaced) {   // 2 — 줄째 뺀다(1 은 데이터 줄 하나). 절점 블록은 이웃이 쓰는 절점이 남을 수 있어 위에서 고른 대로 둔다
        bool node = false;
        for (size_t i = e.first; i <= e.last; ++i) {
            if (deckscan::isKeywordLine(deck[i])) node = deckscan::kwBare(deckscan::keywordToken(deck[i])) == "*NODE";
            if (!fragLine[i]) continue;
            if (!node || i == e.last) gone[i] = 2;
            came.push_back(deck[i]);
        }
    }
    const Used brought = replaced.empty() ? Used{} : usedIds(came, fw);

    // ── 3. 번호 · 단위 · 자리 ────────────────────────────────────────────────
    fragment::Placement pl;
    const auto params = wholeParams(all, fw);
    refs.params = params.known;
    Lines known;                                         // 매개변수로 적은 번호까지 읽는 판(없으면 all 그대로)
    if (!params.known.empty()) { known = all; resolveParams(known, params.known, fw); }
    const Lines& seen = params.known.empty() ? all : known;
    Used used = usedIds(seen, fw, replaced.empty());
    for (const auto& [n, v] : params.open) for (int x : v) for (auto& r : used.ranges) if ((void)n, x > 0) r.push_back({x, x});   // 값이 여럿인 이름 — 어느 값도 새 번호로 쓰지 않는다
    if (!replaced.empty() && frag.curvesFixed()) {       // 곡선 번호를 바꿀 수 없는 조각 — 비우는 조각의 곡선은 없어질 번호라 피하지 않는다
        Lines rest = seen;
        for (size_t i = 0; i < mainEnd; ++i) if (inside(i)) rest[i].clear();
        const Used u = usedIds(rest, fw, false);
        used.ids[fragment::kCurve] = u.ids[fragment::kCurve];
        used.top[fragment::kCurve] = u.top[fragment::kCurve];
    }
    for (const auto& s : rangesets::find(all, fw)) {   // 비운 번호가 하나도 없는 범위만 피한다 — 비운 것이 든 범위(「모두」 로 적은 것)는 새 조각도 들어가야 맞다
        using Of = rangesets::RangeSet::Of;
        const std::set<int>* dead = s.of == Of::Part ? &refs.deadPids : s.of == Of::Node ? &refs.deadNodes : s.of == Of::Solid ? &refs.deadSolids : s.of == Of::Shell ? &refs.deadShells : s.of == Of::TShell ? &refs.deadTshells : nullptr;
        if (!dead || std::any_of(dead->begin(), dead->end(), [&](int v) { return s.has(v); })) continue;
        const int cat = s.of == Of::Part ? fragment::kPart : s.of == Of::Node ? fragment::kNode : fragment::kElem;
        for (const auto& r : s.spans) used.ranges[static_cast<size_t>(cat)].push_back({r[0], r[1]});
    }
    std::array<Span, fragment::kCats> span;
    for (int k = 0; k < fragment::kCats; ++k) {
        const size_t s = static_cast<size_t>(k);
        const auto& mineIds = frag.defined(k);
        span[s] = spanOf(mineIds);
        if (span[s].n == 0) continue;
        const int cap = k == fragment::kNode || k == fragment::kElem || k == fragment::kPart ? (fw >= 20 ? INT_MAX : fw == 10 ? 2147483646 : 99999999) : INT_MAX;
        bool inRange = false;
        for (int v : mineIds) if (used.rangeAt(k, v, v)) { inRange = true; break; }
        if (used.top[s] == 0 && used.ids[s].empty() && !inRange) continue;
        bool clash = !used.ids[s].count(used.top[s]) && span[s].lo <= used.top[s];   // 바닥을 낸 번호의 자리를 모른다 — 그 아래는 비었다고 말할 수 없다
        for (int v : mineIds) if (used.ids[s].count(v)) { clash = true; break; }
        if (!clash && !inRange) continue;
        auto clear = [&](long long a) {                  // a 부터 올려 적힌 번호와 겹치지 않는 첫 자리 — 정의 없이 적힌 번호는 바닥 위에도 있다
            for (long long hit = 1; hit > 0;) {
                hit = 0;
                for (int v : mineIds) if (a + v <= INT_MAX && used.ids[s].count(static_cast<int>(a + v))) hit = std::max(hit, a + v);
                if (hit > 0) a = hit + 1 - span[s].lo;
            }
            return a;
        };
        const long long past = clear(std::max(static_cast<long long>(used.top[s]) + 1 - span[s].lo, 0LL));
        long long add = past;
        for (bool moved = true; moved && add + span[s].hi <= cap;) {
            const int hi = used.rangeAt(k, static_cast<int>(add + span[s].lo), static_cast<int>(add + span[s].hi));
            moved = hi > 0;
            if (moved) add = clear(static_cast<long long>(hi) + 1 - span[s].lo);
        }
        if (add + span[s].hi > cap) {   // 범위를 피할 자리가 없다(1 ~ 99999999) — 겹치는 번호만 피하고, 들어간 세트는 아래 참조 처리가 말한다
            if (!clash) continue;
            add = past;
        }
        if (add + span[s].hi > INT_MAX) return fail(ids::limitWhy(std::string("조각의 ") + fragment::catLabel(k) + " 번호", add + span[s].hi));
        pl.shift[s] = static_cast<int>(add);
    }
    Lines raw;                                           // 조각의 줄(파일마다 *END 앞까지)
    for (const auto& f : files) raw.insert(raw.end(), f.lines.begin(), f.lines.begin() + static_cast<std::ptrdiff_t>(std::min(f.lines.size(), deckscan::firstEndLine(f.lines))));
    const auto had = cardids::defined(came, fw), has = cardids::defined(raw, deckFieldWidth(raw));
    // 조각의 새 판이면 이름이 같은 파트 · 세트 · 곡선 · 재질 …이 옛 번호를 물려받는다 — 조각 밖의 접촉 · 구속 · 하중이 그 번호를 그대로 가리킨다.
    // 이름이 같은 것이 여럿이면 수가 같을 때 번호 차례로 짝짓는다. 종류(typeOf)까지 같은 것끼리만 물려준다. 물려받지 못한 옛 파트는 pidMap 이 갈 곳을 적는다(이름의 수가 달라졌으면 그 이름의 새 파트 전부 · 없으면 빈 목록)
    std::vector<int> lostParts, freshParts;
    bool noName = false;                                 // 이름이 맞는 파트가 하나도 없어 모두에게 옮긴다
    bool folds = false;                                  // 이름을 대소문자 · 빈칸을 가리지 않고 견준다
    std::map<int, std::string> newNames;                 // 덱의 새 PID → 이름
    std::map<int, int> fragPid;                          // 덱의 새 PID → 조각의 PID
    if (!replaced.empty()) {
        std::set<int> oldPids;
        for (const auto& e : replaced) oldPids.insert(e.pids.begin(), e.pids.end());
        const auto partsNow = part_cards::parts(raw);
        std::map<int, std::string> names;
        for (const auto& p : partsNow) names.emplace(p.pid, p.name);
        {
            std::vector<std::pair<char, std::string>> a, b;
            for (const auto& d : had) a.push_back({d.kind, d.name});
            for (const auto& d : has) b.push_back({d.kind, d.name});
            for (int p : oldPids) a.push_back({'P', partName[p]});
            for (const auto& [p, n] : names) { (void)p; b.push_back({'P', n}); }
            folds = foldable(a) && foldable(b);
        }
        auto keyOf = [&](const std::string& n) { return folds ? foldName(n) : n; };
        using Key = std::tuple<char, std::string, std::string>;   // 갈래 · 이름 · 종류
        std::map<Key, std::vector<const cardids::Id*>> was, now;
        for (const auto& d : had) if (!d.name.empty()) was[Key(d.kind, keyOf(d.name), typeOf(d))].push_back(&d);
        for (const auto& d : has) if (!d.name.empty() && !(d.kind == 'f' && frag.curvesFixed())) now[Key(d.kind, keyOf(d.name), typeOf(d))].push_back(&d);
        for (auto* m : {&was, &now}) for (auto& [k, v] : *m) { (void)k; std::sort(v.begin(), v.end(), [](const auto* a, const auto* b) { return a->id < b->id; }); }
        std::map<Slot, std::map<int, std::set<int>>> to, back;   // 곡선 · 표 · 함수처럼 번호를 나눠 쓰는 것이 한 번호로 겹치면 한 곳으로 정할 수 없다
        for (const auto& [k, v] : now) {
            const auto it = was.find(k);
            const Slot slot = slotOf(std::get<0>(k));
            for (size_t n = 0; n < v.size(); ++n) {
                const int id = it != was.end() && it->second.size() == v.size() ? it->second[n]->id : 0;
                to[slot][v[n]->id].insert(id);
                if (id) back[slot][id].insert(v[n]->id);
            }
        }
        for (const auto& d : has) if (d.name.empty()) to[slotOf(d.kind)][d.id].insert(0);
        for (const auto& [slot, ids] : to)
            for (const auto& [a, b] : ids) if (b.size() == 1 && *b.begin() > 0 && back[slot][*b.begin()].size() == 1) pl.keep[slot][a] = *b.begin();

        std::map<std::string, std::vector<int>> before, after;
        for (int p : oldPids) before[keyOf(partName[p])].push_back(p);
        for (const auto& [p, n] : names) after[keyOf(n)].push_back(p);
        const bool one = oldPids.size() == 1 && c.targets.size() == 1 && names.size() == 1;   // 파트 하나가 파트 하나로 — 이름이 바뀌어도 그 파트다
        const bool same = one || std::any_of(before.begin(), before.end(), [&](const auto& x) { return !x.first.empty() && after.count(x.first) > 0; });
        noName = !same;
        refs.unmatched = noName;
        auto& keep = pl.keep[Slot(fragment::kPart, '\0')];
        if (one) keep[names.begin()->first] = *oldPids.begin();
        else if (same) for (const auto& [n, v] : before) if (const auto it = after.find(n); it != after.end() && it->second.size() == v.size()) for (size_t k = 0; k < v.size(); ++k) keep[it->second[k]] = v[k];
        for (const auto& [a, b] : keep) { (void)a; refs.kept.insert(b); }
        {   // 강체였다가 변형체가 된 파트
            std::set<int> hard, soft;                    // 덱의 강체 재질 · 조각의 강체 재질
            std::map<int, int> mid;                      // 옛 파트의 재질
            for (const auto& d : cardids::defined(seen, fw)) if (d.kind == 'M' && isRigid(d.kw)) hard.insert(d.id);
            for (const auto& d : has) if (d.kind == 'M' && isRigid(d.kw)) soft.insert(d.id);
            for (const auto& p : part_cards::parts(came)) mid.emplace(p.pid, p.mid);
            for (const auto& p : partsNow) if (const auto it = keep.find(p.pid); it != keep.end() && hard.count(mid[it->second]) && !soft.count(p.mid)) refs.softened.insert(it->second);
        }
        if (same) {
            for (int p : c.targets) if (!oldPids.count(p)) for (const auto& [f, n] : names) { (void)n; refs.pidMap[p].push_back(static_cast<int>(pl.id(fragment::kPart, f))); }   // 조각의 것이 아닌 비운 파트(자리표시)
            for (const auto& [n, v] : before) {
                const auto it = after.find(n);
                for (int p : v) {
                    std::vector<int>& to2 = refs.pidMap[p];
                    if (refs.kept.count(p)) { to2.push_back(p); continue; }
                    if (it == after.end()) { lostParts.push_back(p); continue; }
                    for (int f : it->second) to2.push_back(static_cast<int>(pl.id(fragment::kPart, f)));
                    refs.mates[p] = std::set<int>(v.begin(), v.end());
                }
            }
            for (const auto& [n, v] : after) if (!one && !before.count(n)) for (int f : v) freshParts.push_back(static_cast<int>(pl.id(fragment::kPart, f)));
            refs.fresh = freshParts;
        }
    }
    refs.setFloor = std::max(used.top[fragment::kSet], span[fragment::kSet].n ? span[fragment::kSet].hi + pl.shift[fragment::kSet] : 0);
    for (int p : frag.defined(fragment::kPart)) fragPid[static_cast<int>(pl.id(fragment::kPart, p))] = p;
    for (const auto& [p, f] : fragPid) { (void)f; refs.newPids.push_back(p); }

    Lines fragLines{fw >= 20 ? "*KEYWORD LONG=Y" : fw == 10 ? "*KEYWORD I10=Y" : "*KEYWORD"};   // 상자 · 질량을 재는 판(머리 한 줄이 칸 폭을 정한다)
    if (!c.fragUnits.empty()) {
        const Units &a = *unitsOf(c.fragUnits), &b = *unitsOf(c.deckUnits);
        pl.M = a.M / b.M;
        pl.L = a.L / b.L;
        pl.T = a.T / b.T;
        pl.convert = c.fragUnits != c.deckUnits;
    }
    if (step && !c.fragUnits.empty()) {                  // slots 의 단위는 부품 앱이 묶음에 적어 준 것이다 — 짚지 않으면 1000 배 가벼운 덱이 종료 코드 0 으로 나온다
        // 단위계끼리는 밀도가 1000 배씩 다르고 실제 재질은 20(폼) ~ 25,000 kg/m³ 안이라, 덱과 견주지 않고 그 단위로 읽은 값만 보면 가려진다
        const auto real = [](double rho, const Units& u) { return rho >= 0.0199 * u.density && rho <= 25 * u.density; };
        const struct { const char *key, *what; const Units& u; double rho; } sides[] = {{"fragment_units", "조각", *unitsOf(c.fragUnits), median(raw)}, {"deck_units", "덱", *unitsOf(c.deckUnits), median(all)}};
        for (const auto& s : sides) {
            if (!(s.rho > 0) || real(s.rho, s.u)) continue;
            const auto fit = std::find_if(std::begin(kUnits), std::end(kUnits), [&](const Units& u) { return real(s.rho, u); });
            return fail(std::string(s.what) + "의 단위를 " + s.u.name + " 로 적었는데, 재질 밀도의 가운데 값 " + num(s.rho) + " 은 그 단위로 " + num(s.rho / s.u.density * 1000, "%.3g") +
                        " kg/m³ 이라 실제 재질(20 ~ 25,000)이 아니다" + (fit == std::end(kUnits) ? std::string() : std::string(" — 밀도로 보면 ") + fit->name + " 다") + ". " + s.key +
                        " 를 확인한다. 정말 그런 재질이면 slots 를 쓰지 않고 조각을 하나씩 넣는다(그때는 적은 단위를 따지지 않는다)");
        }
    }
    const bool lastUnits = reused.find("단위") != std::string::npos;
    if (c.fragUnits.empty() || lastUnits) {              // 손으로 적은 단위는 따지지 않는다. 지난번 단위로 바꾼 것은 옛 조각의 밀도와 견준다
        const double rf = median(raw) * pl.M / (pl.L * pl.L * pl.L), was = lastUnits ? median(came) : 0, rd = was > 0 ? was : median(all);
        if (lastUnits && rf > 0 && rd > 0 && std::fabs(std::log10(rf / rd)) >= 2.4)
            return fail("지난번 단위(" + c.fragUnits + " → " + c.deckUnits + ")로 바꾼 조각의 밀도 " + num(rf) + " 이 옛 조각의 " + num(rd) + " 과 " + num(rf / rd, "%.3g") +
                        " 배 다르다 — 새 판의 단위가 바뀌었으면 fragment_units 와 deck_units 를 적는다");
        if (rf > 0 && rd > 0 && std::fabs(std::log10(rf / rd)) >= 2.4) {
            const std::string a = looksLike(rf).name, b = looksLike(rd).name;
            return fail("조각과 덱의 단위가 다르게 보인다 — 구조 재질 밀도의 가운데 값이 조각 " + num(rf) + "(" + a + " 로 보인다) · 덱 " + num(rd) + "(" + b +
                        " 로 보인다)로 " + num(rf / rd, "%.3g") + " 배 차이다. 맞으면 fragment_units: " + a + " 과 deck_units: " + b +
                        " 를 적는다. 두 단위가 같은데 밀도만 다른 것이면 두 키에 같은 단위를 적는다");
        }
    }
    pl.R = rotation(c);
    pl.turn = pl.R != std::array<double, 9>{{1, 0, 0, 0, 1, 0, 0, 0, 1}};

    const Total old = c.targets.empty() ? Total{} : total(part_cards::bodies(all, c.targets));
    int thin = 2;
    if (old.box.any) for (int k = 1; k >= 0; --k) if (old.box.size(k) < old.box.size(thin) * (1 - 1e-9)) thin = k;
    for (const auto& e : replaced) {   // 지난번 자리를 쓰려면 그 조각이 그 뒤로 움직이지 않았어야 한다
        if (!e.recorded || !old.box.any) continue;
        double off = 0, big = 0;
        for (int k = 0; k < 3; ++k) {
            const size_t s = static_cast<size_t>(k);
            off = std::max({off, std::fabs(old.box.lo[k] - e.box[s]), std::fabs(old.box.hi[k] - e.box[s + 3])});
            big = std::max(big, old.box.size(k));
        }
        if (off > 1e-4 * big) return fail("전에 넣은 조각 " + e.name + " 이 그 뒤로 옮겨지거나 모양이 바뀌었다(상자가 " + num(off) + " 다르다) — 지난번 자리를 쓸 수 없다. at 또는 align 을 적는다");
    }
    const Lines head = fragLines;
    if (!c.align.empty()) {
        if (!old.box.any) return fail("비울 파트에 자리를 잴 요소가 없다 — align 대신 at: [x, y, z] 를 준다");
        Lines placed;
        if (!frag.place(pl, fw, placed, why)) return fail(why);
        placed.insert(placed.begin(), head.begin(), head.end());
        const Total t = total(part_cards::bodies(placed));
        if (!t.box.any) return fail("조각의 상자를 재지 못했다");
        for (int k = 0; k < 3; ++k) {
            const size_t s = static_cast<size_t>(k);
            pl.at[s] = old.box.mid(k) - t.box.mid(k);
            if (k == thin && c.align == "bottom") pl.at[s] = old.box.lo[k] - t.box.lo[k];
            if (k == thin && c.align == "top") pl.at[s] = old.box.hi[k] - t.box.hi[k];
            pl.at[s] = std::round(pl.at[s] * 1e9) / 1e9;   // 재는 셈의 끝자리(3e-15)를 좌표에 싣지 않는다
        }
    } else {
        std::copy(c.at.begin(), c.at.end(), pl.at.begin());
    }
    Lines placed;
    if (!frag.place(pl, fw, placed, why)) return fail(why);
    fragLines.insert(fragLines.end(), placed.begin(), placed.end());
    forEachElementCard(fragLines, [&](const ElementCardView& e) { (e.family == ElemFamily::SHELL ? refs.newShells : e.family == ElemFamily::TSHELL ? refs.newTshells : refs.newSolids).insert(e.eid); }, [](size_t, const std::string&) {});
    for (int n : frag.defined(fragment::kNode)) refs.newNodes.insert(n + pl.shift[fragment::kNode]);
    const auto newBodies = part_cards::bodies(fragLines);
    const Total now = total(newBodies);
    for (const auto& p : part_cards::parts(fragLines)) newNames.emplace(p.pid, p.name);
    for (const auto& b : cardcut::blocks(fragLines)) {
        const std::string kw = untitled(b.kw);
        const size_t title = kw != b.kw ? 1 : 0;
        auto first = [&](size_t li) {                    // 3.0 도 3 이다
            const auto f = cardcut::cut(fragLines[li], keywordFieldWidth(fragLines[b.kwLine], fw) >= 20 ? 20 : 10).f;
            int v = 0;
            return !f.empty() && cards::flagInt(f[0], v) ? v : 0;
        };
        if (kw == "*MAT_ADD_THERMAL_EXPANSION") for (size_t li : b.data) refs.expansion.insert(first(li));
        else if (kw == "*MAT_ADD_EROSION" && b.data.size() > title) refs.erosion.insert(first(b.data[title]));
    }

    // ── 4. 비우고 참조를 옮긴다 ──────────────────────────────────────────────
    Lines work = deck;
    for (size_t i = 0; i < mainEnd;) {   // 데이터 줄이 다 빠진 블록은 키워드 · 주석까지 뺀다
        if (!deckscan::isKeywordLine(deck[i])) { ++i; continue; }
        size_t e = i + 1, n = 0, kept = 0;
        for (; e < mainEnd && !deckscan::isKeywordLine(deck[e]); ++e) {
            if (gone[e] == 1) ++n;
            else if (gone[e] == 2) continue;
            else if (!deck[e].empty() && deck[e][0] != '$') ++kept;
        }
        for (size_t k = i; k < e; ++k) if (gone[k] || (n > 0 && kept == 0)) work[k] = kRemoved;
        i = e;
    }
    std::vector<std::string> addedBlocks, refLines, notIn, caught;
    const auto cardsNow = cardids::defined(deck, fw);
    std::string headerBlock;
    {   // 더하기만 해도 부른다 — 새 번호가 번호 범위 세트에 들어가는지 본다
        for (const auto& [pid, b] : neighbours) {
            ModelAssembler::PidRefFinding f;
            f.axis = "NODE";
            f.keyword = b.kw;
            f.line = static_cast<int>(b.line < mainEnd ? b.line : 0) + 1;
            f.text = all[b.line];
            f.grade = "left";
            const std::string who = pid > 0 ? "PID " + std::to_string(pid) + (partName.count(pid) && !partName[pid].empty() ? "(" + partName[pid] + ")" : "") : "이 요소";
            f.advice = "이웃 " + who + " 과(와) 비운 파트가 절점 " + std::to_string(b.nodes.size()) + " 개를 나눠 쓴다 — 새 조각은 그 절점에 붙지 않아 두 파트가 떨어진다. "
                       "tied 접촉으로 묶는다(contact 명령 · SURFA 새 파트 " + std::to_string(refs.newPids.front()) + (refs.newPids.size() > 1 ? " …" : "") + " · SURFB " + (pid > 0 ? std::to_string(pid) : "그 파트") + ")";
            refs.extra.push_back(f);
        }
        if (!replaced.empty() || !params.known.empty() || !params.open.empty()) {
            std::vector<Outside> outside{{"", &work, work}};
            for (size_t i = 0; i < mainEnd; ++i) if (inside(i)) outside[0].read[i] = kRemoved;
            for (const auto& f : closure.files) outside.push_back({"인클루드 " + f.path, &f.lines, f.lines});
            for (auto& o : outside) resolveParams(o.read, params.known, fw);
            if (!replaced.empty()) staleIds(outside, had, has, pl, folds, fw, refs.extra, caught);
            namedCells(outside, params, brought, refs, fw, refs.extra);
            std::set<int> born;                          // 물려받지 않은 새 파트 — 입력 덱의 카드가 그 번호를 이미 적고 있었으면 이제 그 파트에 걸린다
            if (!replaced.empty()) for (int p : refs.newPids) if (!refs.kept.count(p)) born.insert(p);
            if (!born.empty())
                for (const auto& o : outside)
                    for (const auto& f : partLines(o.read, fw, born))
                        for (int v : lineInts(f.text))
                            if (born.count(v)) { caught.push_back((o.where.empty() ? "" : o.where + " ") + "line " + std::to_string(f.line) + " " + f.keyword + " → 파트 " + std::to_string(v) + (newNames[v].empty() ? "(이름 없음)" : "(" + newNames[v] + ")")); break; }
        }
        refs.notIn = &notIn;
        ModelAssembler ma;
        const bool ok = ma.processPlacedReferences(work, refs, c.pidRefs, addedBlocks, headerBlock, refLines);
        if (ok) for (const auto& l : refLines) console.info(l);   // 거절하면 아무것도 치우지 않았다 — 아래 목록만 낸다
        if (!ok) {
            std::istringstream hs(headerBlock);
            for (std::string l; std::getline(hs, l);) console.println(l);
            std::string first;                                   // 화면 · AI 는 이 한 줄만 볼 때가 많다 — 첫 자리를 여기에도 적는다
            size_t left = 0;
            for (const auto& f : ma.getPidRefFindings()) if (f.grade != "moved" && f.grade != "maybe" && ++left == 1) {
                const Named n = namedCard(deck, cardsNow, f.line);
                first = (f.line > 0 ? "line " + std::to_string(f.line) + " " : "") + f.keyword + (n.id ? " " + std::to_string(n.id) : "") + (n.title.empty() ? "" : "(" + n.title + ")") + ": " + f.advice;
            }
            return fail(std::string(c.targets.empty() ? "새 조각의 번호가 덱의 번호 범위 세트에 들어간다" : "비운 파트를 가리키던 자리를 다 옮기지 못했다") + " — " + first + (left > 1 ? " · 그 밖에 " + std::to_string(left - 1) + " 곳" : "") + "(목록은 위 $ KOOREMAPPER-PIDREF 줄). 알고도 넘기려면 pid_refs: warn");
        }
        refs.extra = ma.getPidRefFindings();
    }

    // ── 5. 한 덱으로 잇는다 ──────────────────────────────────────────────────
    Lines header, sets, out;
    {
        std::istringstream hs(headerBlock);              // 다 옮겼으면 덱 머리에 적지 않는다 — 조각을 갈 때마다 쌓인다(목록은 보고서의 references)
        if (std::any_of(refs.extra.begin(), refs.extra.end(), [](const auto& f) { return f.grade != "moved"; }))
            for (std::string l; std::getline(hs, l);) if (!deckscan::trim(l).empty()) header.push_back(l);
        for (const auto& b : addedBlocks) { std::istringstream bs(b); for (std::string l; std::getline(bs, l);) if (!deckscan::trim(l).empty()) sets.push_back(l); }
        widenGeneratedCards(sets, fw);
    }
    out.reserve(work.size() + placed.size() + header.size() + sets.size() + tail.size() + 4);
    bool headed = header.empty();
    for (const auto& l : work) {
        if (l == kRemoved) continue;
        out.push_back(l);
        if (!headed && isKeywordCardLine(l)) { out.insert(out.end(), header.begin(), header.end()); headed = true; }
    }
    if (!headed) out.insert(out.begin(), header.begin(), header.end());
    out.insert(out.end(), sets.begin(), sets.end());
    std::string from = files.front().name;
    if (files.size() > 1) from += " + " + files[1].name;
    const size_t markFrom = out.size() + 1;               // 산출의 줄(1-기반) — 표시 사이
    out.push_back(kMark + from + kFrom);
    if (now.box.any) {   // 조각의 새 판이 오면 같은 자리 · 각도 · 단위로 갈 수 있게 적어 둔다(target_fragment)
        auto v3 = [](const double* p) { return num(p[0], "%.10g") + ", " + num(p[1], "%.10g") + ", " + num(p[2], "%.10g"); };
        const double z[3] = {0, 0, 1};
        out.push_back(std::string(kRecord) + "{\"at\": [" + v3(pl.at.data()) + "], \"axis\": [" + v3(c.axis.empty() ? z : c.axis.data()) + "], \"angle\": [" + num(c.angle, "%.10g") + "]" +
                      (c.fragUnits.empty() ? std::string() : ", \"fragment_units\": \"" + c.fragUnits + "\", \"deck_units\": \"" + c.deckUnits + "\"") + ", \"box\": [" + v3(now.box.lo) + ", " + v3(now.box.hi) + "], \"probe\": [" + probeText(fragLines, fw) + "], \"cards\": {" + cardsText(fragLines) + "}, \"marks\": {" + marksText(placed) + "}}");
    }
    out.insert(out.end(), placed.begin(), placed.end());
    out.push_back(kMark + from + kTo);
    const size_t markTo = out.size();

    // info 와 같은 참조 검사 — 입력 덱보다 늘었으면 이 op 이 만든 것이다
    {
        Lines after = out;
        for (const auto& f : closure.files) after.insert(after.end(), f.lines.begin(), f.lines.end());
        const auto a = integrity(all, fw), b = integrity(after, fw);
        std::vector<std::string> fresh, known;
        auto vacated = [&](int id) { return refs.deadNodes.count(id) || refs.deadPids.count(id) || refs.deadSolids.count(id) || refs.deadShells.count(id) || refs.deadTshells.count(id); };
        for (const auto& [k, t] : b) {
            const auto it = a.find(k);
            if (it != a.end() && it->second.n >= t.n) continue;
            const bool stale = vacated(t.id) || std::any_of(brought.ids.begin(), brought.ids.end(), [&](const auto& s) { return s.count(t.id) > 0; });
            (c.pidRefs == "warn" && stale ? known : fresh).push_back(k);   // warn 이 두고 간 비운 번호 — 위 목록에 이미 적었다
        }
        if (!known.empty()) console.warning("없어진 번호를 가리키는 카드 " + std::to_string(known.size()) + " 가지가 산출에 남았다 — 풀기 전에 직접 고치거나 지운다: " + known.front() + (known.size() > 1 ? " …" : ""));
        if (!fresh.empty() && closure.complete()) {
            for (size_t k = 0; k < fresh.size() && k < 20; ++k) console.println("  " + fresh[k], ConsoleOutput::Color::RED);
            if (fresh.size() > 20) console.println("  … 외 " + std::to_string(fresh.size() - 20) + "건");
            if (!replaced.empty()) console.println("  옛 조각이 가져온 번호(새 판에 같은 이름이 없는 세트 · 재질 · 섹션 …)를 조각 밖의 카드가 쓰고 있으면 이렇게 된다 — 그 카드를 먼저 고치거나, 알고도 넘기려면 pid_refs: warn");
            return fail("만든 덱의 참조 검사에서 입력 덱에 없던 항목 " + std::to_string(fresh.size()) + "건이 나왔다");
        }
    }

    // ── 6. 알릴 것 ───────────────────────────────────────────────────────────
    std::vector<std::string> warnings;
    for (const auto& e : replaced)
        if (!e.edited.empty()) warnings.push_back("조각 " + e.name + " 의 카드가 넣은 뒤에 바뀌어 있었다(" + e.edited + ") — 새 판으로 갈아 그 고침은 남지 않았다. 필요하면 앱에서 고치거나 새 판에 다시 적는다");
    if (!caught.empty()) {
        std::string where;
        for (size_t k = 0; k < caught.size() && k < 12; ++k) where += (k ? " · " : "") + caught[k];
        warnings.push_back("입력 덱에서 아무것도 가리키지 않던 번호가 이제 새 조각의 것에 걸린다 — " + where + (caught.size() > 12 ? " … 모두 " + std::to_string(caught.size()) + " 곳" : "") + ". 새 조각을 가리키려고 적은 번호가 아니면 고친다");
    }
    if (!notIn.empty()) {
        std::string who, where;
        for (size_t k = 0; k < freshParts.size() && k < 8; ++k) who += (k ? ", " : "") + std::to_string(freshParts[k]) + (newNames[freshParts[k]].empty() ? "" : "(" + newNames[freshParts[k]] + ")");
        for (size_t k = 0; k < notIn.size() && k < 12; ++k) where += (k ? " · " : "") + notIn[k];
        warnings.push_back("새로 생긴 파트 " + who + (freshParts.size() > 8 ? " … 모두 " + std::to_string(freshParts.size()) + " 개" : "") + " 이(가) 들어가지 않은 자리 — " + where + (notIn.size() > 12 ? " … 모두 " + std::to_string(notIn.size()) + " 곳" : "") +
                           ". 옛 파트를 골라 적은 카드라 새 파트를 넣지 않았다 — 들어가야 하면 직접 더한다(초기 속도가 없는 파트는 멈춘 채 시작한다)");
    }
    if (const auto& own = frag.defined(fragment::kCurve); !used.openCurve.empty() && !own.empty()) {
        const auto [lo, hi] = std::minmax_element(own.begin(), own.end());
        warnings.push_back(ModelAssembler::curveIdDoubt(used.openCurve, *lo + pl.shift[fragment::kCurve], *hi + pl.shift[fragment::kCurve]));
    }
    for (const auto& l : frag.loose()) {
        std::string hit;
        for (int v : l.ints) if (used.ids[fragment::kCurve].count(v) && !frag.defined(fragment::kCurve).count(v)) hit += (hit.empty() ? "" : ", ") + std::to_string(v);
        if (!hit.empty()) warnings.push_back(l.where + " — 칸 뜻을 모르는 재질인데 정수 " + hit + " 이(가) 덱의 곡선 번호와 같다. 곡선을 가리키는 칸이면 조각이 아니라 덱의 곡선에 걸린다 — 재질 카드를 확인한다");
    }
    if (old.box.any && now.box.any) {
        bool apart = false;
        for (int k = 0; k < 3; ++k) apart = apart || now.box.lo[k] > old.box.hi[k] || now.box.hi[k] < old.box.lo[k];
        const std::string say = "넣은 조각의 상자가 비운 파트의 상자와 만나지 않는다 — at 이 조각의 원점이 갈 자리인지, 단위가 맞는지 본다";
        if (apart && step) return fail(say);          // slots 는 그 자리의 상세다 — 딴 자리에 놓이면 넣지 않는다
        if (apart) warnings.push_back(say);
    }
    if (frag.layered(false) || frag.layered(true)) {
        int lamsht = 0;
        bool control = false;
        for (const auto& b : cardcut::blocks(all)) {
            if (b.kw != "*CONTROL_SHELL") continue;
            control = true;
            if (b.data.size() > 1) lamsht = deckscan::fieldInt(cardcut::cut(all[b.data[1]], keywordFieldWidth(all[b.kwLine], fw) >= 20 ? 20 : 10).f, 2);
        }
        const bool thin3 = lamsht == 1 || lamsht == 3 || lamsht == 5, thick4 = lamsht == 4 || lamsht == 5;
        const bool wantThin = frag.layered(false) || thin3, wantThick = frag.layered(true) || thick4;   // 이미 켠 쪽을 끄라고 권하지 않는다
        if ((frag.layered(false) && !thin3) || (frag.layered(true) && !thick4))
            warnings.push_back(std::string("조각에 층 파트(*PART_COMPOSITE") + (frag.layered(true) ? "_TSHELL" : "") + ")가 있는데 " + (control ? "덱의 *CONTROL_SHELL LAMSHT 가 " + std::to_string(lamsht) + " 이다" : std::string("덱에 *CONTROL_SHELL 이 없다(LAMSHT 기본값 0)")) +
                               " — 층마다 강성이 크게 다르면 가로 전단이 틀린다. " + (control ? "" : "*CONTROL_SHELL 을 더한다. ") + "*CONTROL_SHELL 둘째 카드 셋째 칸(LAMSHT)의 값은 " + (wantThin && wantThick ? "5" : wantThick ? "4" : "3") + " 이다");
    }

    auto keptOf = [&](int cat) {   // 옛 번호를 물려받은 수
        size_t n = 0;
        for (const auto& [slot, ids] : pl.keep) if (slot.first == cat) n += ids.size();
        return n;
    };

    // ── 7. 쓴다 ──────────────────────────────────────────────────────────────
    staged_write::StagedFiles staged;
    std::string tmp;
    if (step) tmp = step->to;
    else if (!staged.reserve(outPath, ".k", tmp, why)) return fail("산출을 열 수 없다(" + outPath + ") — " + why);
    {
        DeckWriter w(tmp, deck_newline::detect(modelOrig));   // 원본 덱의 개행을 따른다
        if (!w.ok()) return fail("산출을 열 수 없다: " + outPath);
        for (const auto& l : out) w.stream() << l << "\n";
        for (const auto& l : tail) w.stream() << l << "\n";
        if (tail.empty()) w.stream() << "*END\n";
        if (!w.close()) return fail("산출을 쓰다 멈췄다: " + outPath);
    }
    if (tmp != outPath) {   // 쓸 덱을 다시 읽어 잰다 — 묶는 접촉이 없는 덱은 읽지 않는다. 장치(/dev/stdout …)에 바로 쓴 것은 다시 읽을 수 없다
        auto ties = [](const Lines& L) {
            return std::any_of(L.begin(), L.end(), [](const std::string& l) {
                if (l.empty() || l[0] != '*') return false;
                const std::string kw = deckscan::upper(l);
                return kw.rfind("*CONTACT_", 0) == 0 && (kw.find("TIED") != std::string::npos || kw.find("TIEBREAK") != std::string::npos || kw.find("SPOTWELD") != std::string::npos);
            });
        };
        if (ties(out) || std::any_of(closure.files.begin(), closure.files.end(), [&](const auto& f) { return ties(f.lines); }))
            for (auto& s : tiesApart(tmp, outPath, refs.newPids, markFrom, markTo, c.model, refs.deadPids)) warnings.push_back(std::move(s));
    }
    std::array<Span, fragment::kCats> into;              // 덱에서 쓰는 번호의 범위
    for (int k = 0; k < fragment::kCats; ++k) {
        std::unordered_set<int> ids;
        if (k == fragment::kSet) for (const auto& [kind, v] : frag.sets()) ids.insert(static_cast<int>(pl.id(k, v, kind)));
        else for (int v : frag.defined(k)) ids.insert(static_cast<int>(pl.id(k, v)));
        into[static_cast<size_t>(k)] = spanOf(ids);
    }
    double shiftBox[3] = {0, 0, 0};
    const bool both = old.box.any && now.box.any;
    if (both) for (int k = 0; k < 3; ++k) shiftBox[k] = now.box.mid(k) - old.box.mid(k);
    std::ostringstream j;
    j << "{\n  \"format\": \"kooremapper.place_fragment\",\n  \"version\": 1,\n  \"by\": " << q(std::string("KooRemapper ") + kVersion + "+" + buildCommit())
      << ",\n  \"model\": " << q(step ? step->model : Platform::getFilename(modelOrig)) << ",\n  \"fragment\": " << q(files.front().name)
      << ",\n  \"fragment_extra\": " << (files.size() > 1 ? q(files[1].name) : std::string("null")) << ",\n  \"output\": " << q(Platform::getFilename(outPath)) << ",\n  \"target_pids\": [";
    { size_t k = 0; for (int p : c.targets) j << (k++ ? ", " : "") << p; }
    j << "],\n  \"placement\": {\"align\": " << (c.align.empty() ? std::string("null") : q(c.align)) << ", \"thin_axis\": " << (old.box.any ? q(std::string(1, "xyz"[thin])) : std::string("null"))
      << ", \"at\": [" << num(pl.at[0], "%.10g") << ", " << num(pl.at[1], "%.10g") << ", " << num(pl.at[2], "%.10g") << "], \"axis\": [" << (c.axis.empty() ? 0 : c.axis[0]) << ", "
      << (c.axis.empty() ? 0 : c.axis[1]) << ", " << (c.axis.empty() ? 1 : c.axis[2]) << "], \"angle\": " << num(c.angle, "%.10g") << "}"
      << ",\n  \"units\": {\"fragment\": " << (c.fragUnits.empty() ? std::string("null") : q(c.fragUnits)) << ", \"deck\": " << (c.deckUnits.empty() ? std::string("null") : q(c.deckUnits)) << ", \"converted\": " << (pl.convert ? "true" : "false") << "}"
      << ",\n  \"box\": {\"target\": " << boxJson(old.box) << ", \"placed\": " << boxJson(now.box) << ", \"center_shift\": ";
    if (both) j << "[" << num(shiftBox[0], "%.10g") << ", " << num(shiftBox[1], "%.10g") << ", " << num(shiftBox[2], "%.10g") << "]"; else j << "null";
    j << "},\n  \"removed\": {\"elements\": " << removedElems << ", \"nodes\": " << refs.deadNodes.size() << ", \"parts\": " << targetCards.size() << ", \"mass\": " << (old.why.empty() && old.elems ? num(old.mass, "%.10g") : "null") << "}"
      << ",\n  \"placed\": {\"elements\": " << now.elems << ", \"nodes\": " << span[fragment::kNode].n << ", \"mass\": " << (now.why.empty() ? num(now.mass, "%.10g") : "null") << ", \"mass_note\": " << (now.why.empty() ? std::string("null") : q(now.why)) << "}"
      << ",\n  \"new_parts\": [";
    for (size_t k = 0; k < refs.newPids.size(); ++k) {
        const int p = refs.newPids[k];
        const auto b = newBodies.find(p);
        const bool has = b != newBodies.end();
        j << (k ? "," : "") << "\n    {\"pid\": " << p << ", \"fragment_pid\": " << fragPid[p] << ", \"title\": " << q(newNames[p]) << ", \"elements\": " << (has ? b->second.elems : 0)
          << ", \"mass\": " << (has && b->second.massWhy.empty() ? num(b->second.mass, "%.10g") : "null") << ", \"box\": " << (has ? boxJson(b->second.box) : "null") << "}";
    }
    j << "\n  ],\n  \"removed_parts\": [";
    {
        const auto gonePart = c.targets.empty() ? std::map<int, part_cards::Body>{} : part_cards::bodies(all, c.targets);
        size_t k = 0;
        for (int p : c.targets) {
            const auto b = gonePart.find(p);
            const bool has = b != gonePart.end() && b->second.elems > 0;
            j << (k++ ? "," : "") << "\n    {\"pid\": " << p << ", \"title\": " << q(partName[p]) << ", \"elements\": " << (has ? b->second.elems : 0)
              << ", \"mass\": " << (has && b->second.massWhy.empty() ? num(b->second.mass, "%.10g") : "null") << "}";
        }
        j << (k ? "\n  " : "");
    }
    j << "],\n  \"replaced\": [";
    for (size_t k = 0; k < replaced.size(); ++k) {
        j << (k ? "," : "") << "\n    {\"fragment\": " << q(replaced[k].name) << ", \"parts\": [";
        size_t n = 0;
        for (int p : replaced[k].pids) {
            const auto it = refs.pidMap.find(p);
            j << (n++ ? ", " : "") << "{\"pid\": " << p << ", \"title\": " << q(partName[p]) << ", \"to\": [";
            const auto& to = it == refs.pidMap.end() ? refs.newPids : it->second;
            for (size_t m = 0; m < to.size(); ++m) j << (m ? ", " : "") << to[m];
            j << "]}";
        }
        j << "]}";
    }
    j << (replaced.empty() ? "" : "\n  ") << "],\n  \"kept_ids\": {";
    {   // 종류마다 조각의 번호 → 물려받은 덱의 번호
        size_t n = 0;
        for (const auto& [slot, ids] : pl.keep) {
            if (ids.empty()) continue;
            size_t m = 0;
            j << (n++ ? ", " : "") << "\"" << slotKey(slot) << "\": {";
            for (const auto& [a, b] : ids) j << (m++ ? ", " : "") << "\"" << a << "\": " << b;
            j << "}";
        }
    }
    j << "},\n  \"reused\": " << (reused.empty() ? std::string("null") : q(reused)) << ",\n  \"ids\": {";
    {
        bool first = true;
        for (int k = 0; k < fragment::kCats; ++k) {
            const Span& s = span[static_cast<size_t>(k)];
            if (!s.n) continue;
            // 모두 옛 번호를 물려받았으면 민 것이 없다 — 번호의 짝은 kept_ids 에 있다
            const bool moved = keptOf(k) < (k == fragment::kSet ? frag.sets().size() : s.n);
            j << (first ? "\n" : ",\n") << "    \"" << fragment::catKey(k) << "\": {\"count\": " << s.n << ", \"shift\": " << (moved ? std::to_string(pl.shift[static_cast<size_t>(k)]) : "null") << ", \"fragment\": [" << s.lo << ", " << s.hi << "], \"deck\": [" << into[static_cast<size_t>(k)].lo << ", " << into[static_cast<size_t>(k)].hi << "]}";
            first = false;
        }
    }
    j << "\n  },\n  \"references\": [";
    for (size_t k = 0; k < refs.extra.size(); ++k) {
        const auto& f = refs.extra[k];
        j << (k ? "," : "") << "\n    {\"grade\": " << q(f.grade) << ", \"axis\": " << q(f.axis) << ", \"keyword\": " << q(f.keyword) << ", \"line\": " << (step && !step->first ? std::string("null") : std::to_string(f.line));
        if (f.keyword.rfind("*CONTACT", 0) == 0 || f.keyword.rfind("*SET_", 0) == 0) {
            const Named n = namedCard(deck, cardsNow, f.line);
            j << ", \"id\": " << (n.id ? std::to_string(n.id) : "null") << ", \"title\": " << (n.title.empty() ? std::string("null") : q(n.title));
        }
        j << ", \"note\": " << q(f.advice) << "}";
    }
    j << "\n  ],\n  \"warnings\": [";
    for (size_t k = 0; k < warnings.size(); ++k) j << (k ? ", " : "") << q(warnings[k]);
    j << "]\n}\n";
    if (step) { step->json = j.str(); step->added = refs.newPids; }
    else if (!staged.writeText(reportPath, j.str(), why)) return fail("보고를 쓰지 못했다 — " + staged.unstage(why));
    else if (!staged.commit(outPath, why) || !staged.commit(reportPath, why)) return fail("산출을 바꿔 넣지 못했다 — " + staged.unstage(why));
    for (const auto& n : staged.takeNotes()) n.warn ? console.warning(n.text) : console.info(n.text);

    // ── 8. 콘솔 ──────────────────────────────────────────────────────────────
    std::string pids;
    { size_t n = 0; for (int p : c.targets) if (++n <= 12) pids += (pids.empty() ? "" : ",") + std::to_string(p); }
    if (c.targets.size() > 12) pids += " … 모두 " + std::to_string(c.targets.size()) + " 개";
    if (step) console.info("자리 " + c.slot);
    console.info(c.targets.empty() ? "조각 " + from + " 을(를) 덱에 더했다" : "파트 " + pids + " 자리에 조각 " + from + " 을(를) 넣었다 — 요소 " + std::to_string(removedElems) + " · 절점 " + std::to_string(refs.deadNodes.size()) + " 개를 비웠다");
    for (const auto& e : replaced) {
        std::string what;
        for (int k : {static_cast<int>(fragment::kSection), static_cast<int>(fragment::kMaterial), static_cast<int>(fragment::kSet), static_cast<int>(fragment::kCurve)})
            if (const size_t n = brought.ids[static_cast<size_t>(k)].size()) what += " · " + std::string(fragment::catLabel(k)) + " " + std::to_string(n);
        if (&e == &replaced.front()) console.info("  전에 넣은 조각 " + e.name + " 을(를) 통째로 비웠다 — 파트 " + std::to_string(e.pids.size()) + what + (replaced.size() > 1 ? " (비운 조각 " + std::to_string(replaced.size()) + " 개의 합)" : ""));
    }
    if (!reused.empty()) console.info("  적지 않은 칸은 지난번 값을 썼다 — " + reused);
    auto some = [&](const std::vector<int>& v, std::map<int, std::string>& name) {
        std::string s;
        for (size_t k = 0; k < v.size() && k < 8; ++k) s += (k ? ", " : "") + std::to_string(v[k]) + (name[v[k]].empty() ? "" : "(" + name[v[k]] + ")");
        return s + (v.size() > 8 ? " … (" + std::to_string(v.size()) + " 개)" : "");
    };
    {
        std::string what;
        for (const auto& [slot, ids] : pl.keep) if (!ids.empty()) what += (what.empty() ? "" : " · ") + slotLabel(slot) + " " + std::to_string(ids.size());
        if (!what.empty()) console.info("  이름이 같은 것은 옛 번호를 그대로 쓴다(" + what + ") — 그 번호를 적은 접촉 · 구속 · 하중은 새 판에 그대로 이어진다");
    }
    if (noName) console.info("  옛 조각과 이름이 같은 파트가 없다 — 옛 파트를 가리키던 자리를 새 파트 모두로 옮겼다");
    if (!lostParts.empty()) console.info("  옛 조각에만 있던 파트 " + some(lostParts, partName));
    if (!freshParts.empty()) console.info("  새로 생긴 파트 " + some(freshParts, newNames) + " — 옛 조각의 파트를 모두 적은 자리에만 함께 넣었다");
    if (old.box.any) console.info("  비운 상자   " + point(old.box.lo) + " ~ " + point(old.box.hi) + (old.why.empty() ? "  질량 " + num(old.mass) : ""));
    if (now.box.any) console.info("  넣은 상자   " + point(now.box.lo) + " ~ " + point(now.box.hi) + (now.why.empty() ? "  질량 " + num(now.mass) : ""));
    if (both) console.info("  가운데 이동 " + point(shiftBox) + (c.align.empty() ? "" : "  (align " + c.align + " · 얇은 축 " + std::string(1, "xyz"[thin]) + " · 조각 원점이 간 자리 " + point(pl.at.data()) + ")"));
    if (pl.convert) console.info("  단위 " + c.fragUnits + " → " + c.deckUnits);
    if (!now.why.empty()) console.info("  질량은 다 재지 못했다 — " + now.why);
    for (size_t k = 0; k < refs.newPids.size(); ++k) {   // 층마다 파트인 기판은 수천 개다 — 앞의 것만 적는다
        const int p = refs.newPids[k];
        if (k == 20 && refs.newPids.size() > 25) { console.info("  … 새 파트 모두 " + std::to_string(refs.newPids.size()) + " 개(" + std::to_string(refs.newPids.front()) + " ~ " + std::to_string(refs.newPids.back()) + ") — 나머지는 보고서의 new_parts"); break; }
        console.info("  새 파트 " + std::to_string(p) + (fragPid[p] != p ? " (조각의 " + std::to_string(fragPid[p]) + ")" : "") + "  " + newNames[p]);
    }
    for (int k = 0; k < fragment::kCats; ++k) {
        const Span& s = span[static_cast<size_t>(k)];
        const int add = pl.shift[static_cast<size_t>(k)];
        const size_t kept = keptOf(k), all = k == fragment::kSet ? frag.sets().size() : s.n;   // 세트는 종류마다 번호가 따로라 수로 센다
        if (s.n && add && kept < all) console.info(std::string("  번호 ") + fragment::catLabel(k) + " " + std::to_string(s.lo) + " ~ " + std::to_string(s.hi) + " → " + std::to_string(into[static_cast<size_t>(k)].lo) + " ~ " + std::to_string(into[static_cast<size_t>(k)].hi) + (kept ? " (옛 번호를 물려받은 " + std::to_string(kept) + " 개 말고는 덱의 번호 · 번호 범위를 피해 밀었다)" : " (덱의 번호 · 번호 범위와 겹쳐 밀었다)"));
    }
    for (const auto& w : warnings) console.warning(step ? "자리 " + c.slot + ": " + w : w);
    if (step) return 0;
    console.success("Output: " + outPath);
    console.info("Report: " + reportPath);
    return 0;
}

// slots — 자리마다 앞 걸음의 덱에 이어 넣는다. 한 자리라도 넣지 못하면 아무것도 쓰지 않는다
int placeSlots(const Config& c, const std::string& yamlFile, ConsoleOutput& console) {
    auto fail = [&](const std::string& s) { console.error(std::string("[") + kOp + "] " + s + " — 덱을 쓰지 않았다"); return 1; };
    const bool dotK = c.output.size() > 2 && deckscan::upper(c.output.substr(c.output.size() - 2)) == ".K";
    const std::string outPath = dotK ? c.output : c.output + ".k";
    const std::string reportPath = c.report.empty() ? outPath.substr(0, outPath.size() - 2) + "_place_fragment.json" : c.report;
    {
        auto reads = output_guard::configAndModel(yamlFile, c.model);
        for (const auto& s : c.slots) {
            reads.push_back({s.fragment, "fragment"});
            if (!s.extra.empty()) reads.push_back({s.extra, "fragment_extra"});
        }
        if (output_guard::refuse(kOp, {outPath, reportPath}, reads, console)) return 1;
    }
    staged_write::StagedFiles files, middle;             // middle — 걸음 사이의 덱. 끝나면 지운다
    std::string to, why, model = c.model;
    std::map<int, std::string> came;                     // 앞 자리가 넣은 파트 → 그 자리의 이름
    std::ostringstream j;
    j << "{\n\"format\": \"kooremapper.place_fragment_slots\",\n\"version\": 1,\n\"by\": " << q(std::string("KooRemapper ") + kVersion + "+" + buildCommit())
      << ",\n\"model\": " << q(Platform::getFilename(c.model)) << ",\n\"output\": " << q(Platform::getFilename(outPath)) << ",\n\"slots\": [";
    for (size_t k = 0; k < c.slots.size(); ++k) {
        const bool last = k + 1 == c.slots.size();
        const std::string mid = outPath + ".slot" + std::to_string(k + 1);
        if (!(last ? files.reserve(outPath, ".k", to, why) : middle.reserve(mid, ".k", to, why))) return fail("산출을 열 수 없다(" + outPath + ") — " + why);
        Config one = c.slots[k];
        for (int p : one.targets)                        // 앞 자리를 바꾼 덱에는 있어도 원래 덱에는 없는 번호다 — 비우면 앞 자리의 상세가 말없이 사라진다
            if (came.count(p)) return fail("자리 " + one.slot + ": 비울 파트 " + std::to_string(p) + " 이 원래 덱에 없다(자리 " + came[p] + " 가 넣은 파트의 번호다)");
        one.model = model;
        Step step;
        step.to = to;
        step.model = Platform::getFilename(c.model);
        step.first = k == 0;
        if (const int rc = place(one, yamlFile, console, &step)) return rc;
        j << (k ? "," : "") << "\n{\"slot\": " << q(one.slot) << ", \"result\": " << step.json << "}";
        for (int p : step.added) came.emplace(p, one.slot);
        if (k) middle.discard(outPath + ".slot" + std::to_string(k));
        model = to;
    }
    j << "]\n}\n";
    if (!files.writeText(reportPath, j.str(), why)) return fail("보고를 쓰지 못했다 — " + files.unstage(why));
    if (!files.commit(outPath, why) || !files.commit(reportPath, why)) return fail("산출을 바꿔 넣지 못했다 — " + files.unstage(why));
    for (auto* f : {&middle, &files}) for (const auto& n : f->takeNotes()) n.warn ? console.warning(n.text) : console.info(n.text);
    console.success("Output: " + outPath + " — 자리 " + std::to_string(c.slots.size()) + " 곳을 바꿨다");
    console.info("Report: " + reportPath);
    return 0;
}

}  // namespace

int runPlaceFragment(const std::string& yamlFile, ConsoleOutput& console, bool strictNoWrite) {
    Config c;
    if (!parseYaml(yamlFile, c, console)) return 1;
    c.strictNoWrite = c.strictNoWrite || strictNoWrite;   // 이 op 은 strict 에서 늘 쓰지 않는다 — restack 과 같은 설정을 받기만 한다
    // YAML 안의 상대 경로 = 그 YAML 파일이 있는 폴더 기준
    const size_t cut = yamlFile.find_last_of("/\\");
    const std::string dir = cut == std::string::npos ? std::string() : yamlFile.substr(0, cut);
    auto resolve = [&](Config& x) { for (std::string* p : {&x.model, &x.output, &x.fragment, &x.extra, &x.report}) *p = yamlResolvePath(dir, *p); };
    resolve(c);
    for (auto& s : c.slots) resolve(s);
    return c.slots.empty() ? place(c, yamlFile, console, nullptr) : placeSlots(c, yamlFile, console);
}
