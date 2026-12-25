// 세트 · 곡선 · 섹션 · 재질 · 모래시계 · 열 재질의 정의와 가리키는 칸 구현 — 칸 자리는 표(아래 kRows · 내보내기의 표)와 접촉 · 파트 카드의 정본이 정한다
#include "parser/CardIds.h"

#include "assembly/ModelAssembler.h"     // sectionDefinitionLines
#include "battery/BatteryIdShift.h"      // curveCells — 카드마다 곡선 번호 칸의 자리
#include "commands/contact_helpers.h"    // ct_parseContacts
#include "parser/ElementCardLayout.h"
#include "parser/MaterialIds.h"
#include "parser/PartCards.h"

#include <algorithm>
#include <cstdlib>
#include <cstring>

namespace KooRemapper {
namespace cardids {

namespace {

// 가리키는 칸 — 키워드(_TITLE · _ID 뗌 · 끝 `*` 는 머리 맞춤) · 벌의 몇째 줄(-1 은 둘째 줄부터 끝까지) · 칸(-1 은 여덟 칸 모두) · 갈래 · 벌의 줄 수(0 은 블록이 한 벌)
struct Row { const char* key; int row, col; char kind; int period; };
const Row kShared[] = {
#include "export/rules/openradioss_refs.inc"
};
// 위 표에 없는 카드(Vol_I R16). A 는 에어백의 SIDTYP 대로 · L 은 유체 결합의 면 종류대로 · - 는 음수일 때만 곡선 · E 는 센서의 ETYPE 대로
const Row kRows[] = {
    {"*BOUNDARY_FLUX_SET", 0, 0, 's', 2}, {"*BOUNDARY_FLUX_SET", 0, 1, 'p', 2}, {"*BOUNDARY_FLUX_*", 1, 0, 'f', 2},
    {"*BOUNDARY_CONVECTION_SET", 0, 0, 's', 2}, {"*BOUNDARY_CONVECTION_SET", 0, 1, 'p', 2}, {"*BOUNDARY_CONVECTION_*", 1, 0, 'f', 2}, {"*BOUNDARY_CONVECTION_*", 1, 2, 'f', 2},
    {"*BOUNDARY_RADIATION_SET*", 0, 0, 's', 2}, {"*BOUNDARY_RADIATION_SET", 0, 6, 'p', 2}, {"*BOUNDARY_RADIATION_SET", 1, 0, 'f', 2}, {"*BOUNDARY_RADIATION_SET", 1, 2, 'f', 2},
    {"*BOUNDARY_RADIATION_SEGMENT", 1, 0, 'f', 2}, {"*BOUNDARY_RADIATION_SEGMENT", 1, 2, 'f', 2}, {"*BOUNDARY_RADIATION_SET_VF*", 1, 0, 'f', 2}, {"*BOUNDARY_RADIATION_SEGMENT_VF*", 1, 0, 'f', 2},
    {"*BOUNDARY_TEMPERATURE_SET", 0, 0, 'n', 1}, {"*BOUNDARY_TEMPERATURE_*", 0, 1, 'f', 1},
    {"*BOUNDARY_NON_REFLECTING", 0, 0, 's', 1}, {"*BOUNDARY_PRESCRIBED_MOTION_SET_BOX", 0, 0, 'n', 1},
    {"*INITIAL_TEMPERATURE_SET", 0, 0, 'n', 1},
    {"*LOAD_THERMAL_VARIABLE", 0, 0, 'n', 2}, {"*LOAD_THERMAL_VARIABLE", 0, 1, 'n', 2}, {"*LOAD_THERMAL_VARIABLE", 1, 2, 'f', 2}, {"*LOAD_THERMAL_VARIABLE", 1, 5, 'f', 2},
    {"*LOAD_THERMAL_VARIABLE", 1, 6, 'f', 2}, {"*LOAD_THERMAL_VARIABLE", 1, 7, 'f', 2},
    {"*LOAD_THERMAL_CONSTANT", 0, 0, 'n', 2}, {"*LOAD_THERMAL_CONSTANT", 0, 1, 'n', 2},
    {"*LOAD_HEAT_GENERATION_SET_SOLID", 0, 0, 'h', 1}, {"*LOAD_HEAT_GENERATION_SET_SHELL", 0, 0, 'e', 1}, {"*LOAD_HEAT_GENERATION_*", 0, 1, 'f', 1},
    {"*LOAD_HEAT_GENERATION_*", 0, 3, 'f', 1}, {"*LOAD_HEAT_GENERATION_*", 0, 4, 'f', 1}, {"*LOAD_HEAT_GENERATION_*", 0, 5, 'f', 1},
    {"*LOAD_BLAST_SEGMENT_SET", 0, 1, 's', 1}, {"*LOAD_GRAVITY_PART_SET", 0, 0, 'p', 1},
    {"*DATABASE_CROSS_SECTION_SET", 0, 0, 'n', 1}, {"*DATABASE_CROSS_SECTION_SET", 0, 1, 'h', 1}, {"*DATABASE_CROSS_SECTION_SET", 0, 2, 'x', 1}, {"*DATABASE_CROSS_SECTION_SET", 0, 3, 'e', 1},
    {"*DATABASE_CROSS_SECTION_SET", 0, 4, 't', 1}, {"*DATABASE_CROSS_SECTION_SET", 0, 5, 'x', 1}, {"*DATABASE_CROSS_SECTION_PLANE", 0, 0, 'p', 2},
    {"*DATABASE_NODAL_FORCE_GROUP", 0, 0, 'n', 1},
    {"*DATABASE_HISTORY_NODE_SET", 0, -1, 'n', 1}, {"*DATABASE_HISTORY_PART_SET", 0, -1, 'p', 1}, {"*DATABASE_HISTORY_SHELL_SET", 0, -1, 'e', 1}, {"*DATABASE_HISTORY_SOLID_SET", 0, -1, 'h', 1},
    {"*DATABASE_HISTORY_TSHELL_SET", 0, -1, 't', 1}, {"*DATABASE_HISTORY_BEAM_SET", 0, -1, 'x', 1}, {"*DATABASE_HISTORY_DISCRETE_SET", 0, -1, 'x', 1},
    {"*SENSOR_DEFINE_NODE_SET", 0, 1, 'n', 1}, {"*SENSOR_DEFINE_NODE_SET", 0, 2, 'n', 1}, {"*SENSOR_DEFINE_ELEMENT_SET", 0, 2, 'E', 1},
    {"*AIRBAG_*", 0, 0, 'A', 0}, {"*INTERFACE_COMPONENT_SEGMENT", 0, 0, 's', 1}, {"*INTERFACE_COMPONENT_NODE", 0, 0, 'n', 1}, {"*INTERFACE_SPRINGBACK_*", 0, 0, 'p', 0},
    {"*DAMPING_RELATIVE", 0, 3, 'p', 1}, {"*DAMPING_RELATIVE", 0, 5, 'f', 1}, {"*DAMPING_PART_MASS_SET", 0, 0, 'p', 0}, {"*INITIAL_STRESS_SECTION", 0, 3, 'p', 1},
    {"*CONSTRAINED_SHELL_TO_SOLID", 0, 1, 'n', 1}, {"*CONSTRAINED_LAGRANGE_IN_SOLID*", 0, 0, 'L', 0}, {"*CONSTRAINED_LAGRANGE_IN_SOLID*", 0, 1, 'L', 0},
    {"*CONTROL_TIMESTEP", 0, 5, 'f', 0}, {"*CONTROL_THERMAL_TIMESTEP", 0, 7, 'f', 0}, {"*CONTROL_IMPLICIT_AUTO", 0, 4, '-', 0}, {"*RIGIDWALL_FORCE_TRANSDUCER", -1, 0, 'n', 0},
    {"*MAT_THERMAL_*", 0, 2, 'F', 0}, {"*MAT_THERMAL_ISOTROPIC_TD_LC", 1, 0, 'F', 0}, {"*MAT_THERMAL_ISOTROPIC_TD_LC", 1, 1, 'F', 0}, {"*MAT_THERMAL_ORTHOTROPIC_TD_LC", 1, 0, 'F', 0},
    {"*MAT_THERMAL_ORTHOTROPIC_TD_LC", 1, 1, 'F', 0}, {"*MAT_THERMAL_ORTHOTROPIC_TD_LC", 1, 2, 'F', 0}, {"*MAT_THERMAL_ORTHOTROPIC_TD_LC", 1, 3, 'F', 0},
};

// 세트 · 곡선 번호를 적지 않는 카드 — 칸 뜻을 모르는 카드로 말하지 않는다(접촉 · 파트 · 세트는 따로 읽는다)
bool silent(const std::string& kw) {
    static const char* const heads[] = {"*NODE", "*ELEMENT", "*PART", "*SECTION", "*HOURGLASS", "*SET_", "*CONTACT", "*DEFINE_CURVE", "*DEFINE_TABLE", "*DEFINE_FUNCTION", "*DEFINE_COORDINATE",
                                        "*DEFINE_VECTOR", "*DEFINE_BOX", "*DEFINE_SD_ORIENTATION", "*KEYWORD", "*TITLE", "*COMMENT", "*PARAMETER", "*INCLUDE", "*END", "*CONTROL", "*DATABASE_BINARY",
                                        "*DATABASE_EXTENT", "*DATABASE_FORMAT", "*DATABASE_HISTORY", "*INITIAL_STRESS", "*INITIAL_STRAIN", "*INITIAL_FOAM", "*INITIAL_VELOCITY_NODE", "*TERMINATION_NODE"};
    for (const char* h : heads) if (kw.compare(0, std::strlen(h), h) == 0) return true;
    static const char* const mats[] = {"*MAT_ELASTIC", "*MAT_001", "*MAT_RIGID", "*MAT_020", "*MAT_PLASTIC_KINEMATIC", "*MAT_003", "*MAT_NULL", "*MAT_009", "*MAT_VISCOELASTIC", "*MAT_006",
                                       "*MAT_ORTHOTROPIC_ELASTIC", "*MAT_002", "*MAT_ANISOTROPIC_ELASTIC", "*MAT_COMPOSITE_DAMAGE", "*MAT_022", "*MAT_JOHNSON_COOK", "*MAT_015", "*MAT_BLATZ-KO_RUBBER", "*MAT_007"};
    return std::any_of(std::begin(mats), std::end(mats), [&](const char* m) { return kw == m; });
}

bool ends(const std::string& s, const char* t) { const size_t n = std::strlen(t); return s.size() > n && s.compare(s.size() - n, n, t) == 0; }
bool matches(const Row& r, const std::string& kw) { const size_t n = std::strlen(r.key); return r.key[n - 1] == '*' ? kw.compare(0, n - 1, r.key, n - 1) == 0 : kw == r.key; }

// `*SET_NODE_LIST_TITLE` · 옵션 `SET_SHELL` 의 종류
char setKind(const std::string& word) {
    static const std::pair<const char*, char> k[] = {{"NODE", 'n'}, {"PART", 'p'}, {"SEGMENT", 's'}, {"SHELL", 'e'}, {"SOLID", 'h'}, {"TSHELL", 't'}};
    const std::string w = word.substr(0, word.find('_'));
    for (const auto& x : k) if (w == x.first) return x.second;
    return 'x';
}
int cellWidth(const std::vector<std::string>& L, size_t kwLine, int fw) { return keywordFieldWidth(L[kwLine], fw) >= 20 ? 20 : 10; }
int whole(const std::vector<std::string>& f, size_t k) { int v = 0; return k < f.size() && cards::flagInt(f[k], v) ? v : 0; }

}  // namespace

bool isSet(char kind) { return std::strchr("npsehtx", kind) != nullptr; }
const char* label(char kind) {
    switch (kind) {
        case 'n': return "절점 세트";
        case 'p': return "파트 세트";
        case 's': return "세그먼트 세트";
        case 'e': return "셸 세트";
        case 'h': return "솔리드 세트";
        case 't': return "두께 셸 세트";
        case 'f': return "곡선";
        case 'S': return "섹션";
        case 'M': return "재질";
        case 'H': return "모래시계";
        case 'T': return "열 재질";
        default: return "세트";
    }
}

std::vector<Id> defined(const std::vector<std::string>& L, int fw) {
    std::vector<Id> out;
    auto titleAbove = [&](size_t card) {                  // `_TITLE` 블록이면 카드 1 바로 앞의 데이터 줄
        size_t k = card, name = 0;
        while (k > 0 && !cardcut::isKeywordLine(L[--k])) if (!name && !cardcut::isCommentLine(L[k])) name = k;
        return name && cards::titleLines(deckscan::kwBare(deckscan::keywordToken(L[k]))) > 0 ? deckscan::trim(L[name]) : std::string();
    };
    for (const auto& [id, at] : ModelAssembler::sectionDefinitionLines(L)) for (size_t line : at) out.push_back({'S', id, line, titleAbove(line)});
    for (const auto& b : matids::scan(L).blocks) for (const auto& s : b.sets) if (s.mid > 0) out.push_back({'M', s.mid, s.card1, s.first < s.card1 ? deckscan::trim(L[s.first]) : std::string()});
    for (const auto& b : cardcut::blocks(L)) {
        const size_t first = cards::titleLines(b.kw) > 0 ? 1 : 0;
        const int w = cellWidth(L, b.kwLine, fw);
        auto add = [&](char kind, size_t k, bool named) {
            if (k >= b.data.size()) return;
            const auto f = cardcut::cut(L[b.data[k]], w).f;
            if (kind == 'T' && !named && (f.empty() || f[0].find_first_not_of("0123456789") != std::string::npos)) return;   // 둘째 줄부터는 물성 값(3.8e8)일 수 있다 — 숫자만 적은 칸만 번호로 본다
            const int id = whole(f, 0);
            if (id > 0) out.push_back({kind, id, b.data[k], named && first ? deckscan::trim(L[b.data[k - 1]]) : std::string()});
        };
        if (b.kw.rfind("*SET_", 0) == 0) add(setKind(b.kw.substr(5)), first, true);
        else if (b.kw.rfind("*DEFINE_CURVE", 0) == 0 || b.kw.rfind("*DEFINE_TABLE", 0) == 0 || b.kw.rfind("*DEFINE_FUNCTION", 0) == 0) add('f', first, true);
        else if (b.kw.rfind("*HOURGLASS", 0) == 0) for (size_t k = first; k < b.data.size(); k += first + 1) add('H', k, true);
        else if (cards::isThermalMaterialKeyword(first ? b.kw.substr(0, b.kw.size() - 6) : b.kw)) for (size_t k = first; k < b.data.size(); ++k) add('T', k, k == first);   // 줄 수가 재질마다 달라 줄마다 본다
    }
    return out;
}

void references(const std::vector<std::string>& L, int fw, const std::function<void(const Id&)>& ref, const std::function<void(const cardcut::Block&, bool)>& unknown) {
    auto say = [&](char kind, int id, size_t line) { if (id != 0) ref({kind, std::abs(id), line, {}}); };
    // 파트 · 층 파트의 섹션 · 재질 · 모래시계 · 열 재질
    for (const auto& p : part_cards::parts(L)) {
        say('S', p.secid, p.card);
        say('M', p.mid, p.card);
        say('H', p.hgid, p.card);
        say('T', p.tmid, p.card);
        if (!p.layered) continue;
        for (size_t i = p.card + 1; i <= p.last && i < L.size(); ++i) {
            if (cardcut::isCommentLine(L[i])) continue;
            const auto f = cardcut::cut(L[i], cellWidth(L, p.kwLine, fw)).f;
            for (size_t k : {size_t{0}, size_t{4}}) say('M', whole(f, k), i);
            for (size_t k : {size_t{3}, size_t{7}}) say('T', whole(f, k), i);
        }
    }
    for (const auto& c : ct_parseContacts(L, fw)) {
        if (c.cardLine[0] < 0) continue;
        auto side = [&](int id, int type) { if (const char k = type == 0 ? 's' : type == 1 ? 'e' : type == 2 || type == 6 ? 'p' : type == 4 ? 'n' : '\0') say(k, id, static_cast<size_t>(c.cardLine[0])); };
        side(c.ssid, c.sstyp);
        side(c.msid, c.mstyp);
        if (!c.optLines.empty() && c.optLines[0] >= 0) say('f', whole(cardcut::cut(L[static_cast<size_t>(c.optLines[0])], cellWidth(L, static_cast<size_t>(c.startLine), fw)).f, 2), static_cast<size_t>(c.optLines[0]));
    }
    std::map<size_t, std::vector<size_t>> stacked;        // 재질 키워드 줄 → 쌓인 재질마다의 카드 1 줄
    for (const auto& b : matids::scan(L).blocks) for (const auto& s : b.sets) stacked[b.keyword].push_back(s.card1);

    for (const auto& b : cardcut::blocks(L)) {
        if (b.data.empty() || b.kw == "*NODE" || (b.kw.rfind("*ELEMENT_", 0) == 0 && b.kw.find("_MASS") == std::string::npos)) continue;
        const int w = cellWidth(L, b.kwLine, fw);
        std::string kw = b.kw;
        const bool titled = cards::titleLines(kw) > 0, withId = ends(kw, "_ID");
        if (titled && ends(kw, "_TITLE")) kw.resize(kw.size() - 6);
        if (withId) kw.resize(kw.size() - 3);
        auto cells = [&](size_t k) { return cardcut::cut(L[b.data[k]], w).f; };
        if (kw.rfind("*SET_", 0) == 0) {                  // 세트를 모으거나 겹치는 세트 · 옵션 SET_… 줄
            const bool add = kw.find("_ADD") != std::string::npos || kw.find("_INTERSECT") != std::string::npos, general = kw.find("_GENERAL") != std::string::npos;
            static const char advanced[] = {'x', 'n', 'e', 'x', 'h', 's', 'x', 't'};   // *SET_NODE_ADD_ADVANCED 의 TYPE — 절점 · 셸 · 보 · 솔리드 · 세그먼트 · 이산 · 두께 셸
            for (size_t k = (titled ? 2 : 1); (add || general) && k < b.data.size(); ++k) {
                const auto f = cells(k);
                std::string opt = general && !f.empty() ? deckscan::upper(f[0]) : std::string();
                if (opt.rfind("DSET_", 0) == 0) opt.erase(0, 1);
                if (general && opt.rfind("SET_", 0) != 0) continue;
                const bool pairs = ends(kw, "_ADVANCED");
                for (size_t q = general ? 1 : 0; q < f.size(); q += pairs ? 2 : 1) {
                    const int type = pairs ? whole(f, q + 1) : 0;
                    say(general ? setKind(opt.substr(4)) : pairs ? advanced[type > 0 && type < 8 ? type : 0] : setKind(kw.substr(5)), whole(f, q), b.data[k]);
                }
            }
            continue;
        }
        if (matids::isMidKeyedAddOn(b.kw)) say('M', whole(cells(titled && b.data.size() > 1 ? 1 : 0), 0), b.data[titled && b.data.size() > 1 ? 1 : 0]);
        bool known = silent(kw);
        // 곡선 칸을 이미 아는 카드(하중 · 감쇠 · 출력 …)
        std::vector<std::vector<std::string>> text;
        for (size_t k = 0; k < b.data.size(); ++k) text.push_back(cells(k));
        std::vector<std::string> curves;
        const bool counted = bat::curveCells(b.kw, text, curves);
        if (counted) {
            known = known || kw.rfind("*MAT_", 0) != 0;
            for (const auto& c : curves) {
                int v = 0;
                if (!cards::flagInt(c, v) || v == 0) continue;
                for (size_t k = 0; k < text.size(); ++k) if (std::find(text[k].begin(), text[k].end(), c) != text[k].end()) { say('f', v, b.data[k]); break; }
            }
        }
        const bool spc = kw.rfind("*BOUNDARY_SPC_", 0) == 0, motion = kw.rfind("*BOUNDARY_PRESCRIBED_MOTION", 0) == 0, nodal = kw.rfind("*CONSTRAINED_NODAL_RIGID_BODY", 0) == 0;
        const bool birth = ends(kw, "_BIRTH_DEATH");
        if (birth) kw.resize(kw.size() - 12);
        auto rows = [&](const Row* from, const Row* to) {
            for (const Row* r = from; r != to; ++r) {
                if (!matches(*r, kw)) continue;
                known = true;
                if (counted && (r->kind == 'f' || r->kind == 'F')) continue;   // 덧카드까지 세는 위 표가 이미 읽었다
                auto cell = [&](size_t k, const std::vector<std::string>& f, size_t q) {
                    const int v = whole(f, q);
                    char kind = r->kind == 'F' ? 'f' : r->kind;
                    if (kind == 'g') { const int t = whole(f, 1); kind = t == 1 ? 'p' : t == 3 ? 'n' : 0; }                                          // 초기 속도의 STYP
                    else if (kind == 'i') kind = whole(text[titled ? 1 : 0], 4) == 1 ? 'n' : 0;                                                     // 보간 구속의 ITYP
                    else if (kind == 'y') kind = r->col + 6 < static_cast<int>(f.size()) && deckscan::upper(f[static_cast<size_t>(r->col) + 6]) == "PSET" ? 'p' : 0;   // 마찰표의 PTYPE
                    else if (kind == 'A') kind = whole(f, 1) == 0 ? 's' : 'p';
                    else if (kind == 'L') { const int t = whole(f, q + 2); kind = t == 0 ? 'p' : t == 2 ? 's' : 0; }
                    else if (kind == 'E') { const std::string t = f.size() > 1 ? deckscan::upper(f[1]) : std::string(); kind = t == "SHELL" ? 'e' : t == "SOLID" ? 'h' : t == "TSHELL" ? 't' : 'x'; }
                    else if (kind == '-') kind = v < 0 ? 'f' : 0;
                    if (kind && (isSet(kind) || kind == 'f')) say(kind, v == 0 && nodal && kind == 'n' ? whole(f, 0) : v, b.data[k]);                 // NSID 0 은 PID 가 세트 번호다
                };
                auto line = [&](size_t k) {
                    if (k >= text.size()) return;
                    const auto& f = text[k];
                    if (r->col >= 0) cell(k, f, static_cast<size_t>(r->col));
                    else for (size_t q = 0; q < f.size(); ++q) cell(k, f, q);
                };
                const auto sets = stacked.find(b.kwLine);
                if (sets != stacked.end()) {              // 쌓인 재질마다
                    for (size_t card1 : sets->second) line(static_cast<size_t>(std::find(b.data.begin(), b.data.end(), card1) - b.data.begin()) + static_cast<size_t>(std::max(0, r->row)));
                    continue;
                }
                size_t k = titled ? 1 : 0;
                if (r->period == 0) {
                    if (withId) ++k;
                    if (r->row < 0) for (++k; k < text.size(); ++k) line(k);
                    else line(k + static_cast<size_t>(r->row));
                    continue;
                }
                if (nodal && b.kw != "*CONSTRAINED_NODAL_RIGID_BODY") { line(k + (withId ? 1 : 0)); continue; }   // 옵션이 붙으면 줄 수가 달라 첫 정의만 본다
                while (k < text.size()) {
                    if (withId) ++k;                      // 벌마다 번호 줄이 앞선다
                    line(k + static_cast<size_t>(std::max(0, r->row)));
                    const auto f = k < text.size() ? text[k] : std::vector<std::string>();
                    k += static_cast<size_t>(r->period) + (spc && birth ? 1 : 0) + (motion && ((std::abs(whole(f, 1)) >= 9 && std::abs(whole(f, 1)) <= 11) || whole(f, 2) == 4) ? 1 : 0);
                }
            }
        };
        rows(std::begin(kShared), std::end(kShared));
        rows(std::begin(kRows), std::end(kRows));
        if (!known && unknown) unknown(b, kw.rfind("*MAT_", 0) == 0);
    }
}

}  // namespace cardids
}  // namespace KooRemapper
