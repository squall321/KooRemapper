// 부품 조각 덱 읽기 · 번호 · 단위 · 자리 바꾸기 구현 — 카드마다 칸 뜻을 글 한 줄로 적은 표가 정본이다
#include "parser/FragmentCards.h"

#include "assembly/ModelAssembler.h"     // forEachElementCard — 요소 카드 걸음 정본
#include "commands/contact_helpers.h"    // ct_parseContacts — 접촉 카드 자리 정본
#include "parser/CardIds.h"              // label — 세트의 종류
#include "parser/CarryoverPlan.h"        // realField
#include "parser/DeckScan.h"
#include "parser/ElementCardLayout.h"
#include "parser/MaterialIds.h"          // elementAxesMaterial — AOPT 0 인 재질

#include <algorithm>
#include <climits>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <map>

namespace KooRemapper {
namespace fragment {

const char* catKey(int c) {
    static const char* const k[kCats] = {"node", "element", "part", "section", "material", "thermal_material", "hourglass", "set", "curve", "contact"};
    return k[c];
}
const char* catLabel(int c) {
    static const char* const k[kCats] = {"절점", "요소", "파트", "섹션", "재질", "열 재질", "모래시계", "세트", "곡선 · 함수", "접촉"};
    return k[c];
}

// ── 칸 뜻 ────────────────────────────────────────────────────────────────────
// 글 하나가 카드 한 줄이다. 칸은 빈칸으로 가르고 첫 글자가 폭, 나머지가 뜻이다.
//   폭 — I 정수(8 · 10 · 20) · S 카드 칸(10 · 20) · R 절점 좌표 같은 넓은 실수(16 · 20) · C 곡선 점(20) · A 줄 끝까지의 글
//   뜻 — `.` 바꾸지 않는다 · `!` 단위를 모르거나 바꾸지 않는다(단위를 바꿀 때 값이 있으면 거절) · `0` 비어 있어야 한다
//        `#x` x 번호의 정의 · `@x` x 를 가리킨다 · `~x` 부호 있는 가리킴(절댓값이 번호)
//        `:d` 단위가 있는 실수(r 밀도 · p 압력 · l 길이 · t 시간 · q 시간의 역수 · d 시간/길이 · m 넓이당 질량 · h 비열 · 잠열 · k 열전도율 ·
//             g 부피당 발열 · e 에너지 · i 응력² × 시간 — 온도는 바꾸지 않는다)
//        `P` 자리(세 칸이 한 점) · `V` 방향(세 칸이 한 벡터) · `T` 응력 텐서(XX YY ZZ XY YZ ZX 여섯 칸 — 줄을 넘어 이어질 수 있다)
//   번호 글자 — N 절점 · E 요소 · P 파트 · S 섹션 · M 재질 · T 열 재질 · H 모래시계 · G 세트(뒤에 종류 — `Gs` 는 세그먼트 세트) · C 곡선 · K 접촉
//   `*` 로 끝나면 여덟째 칸까지 나머지는 `.` 이다
struct SchemaCell { char w, role, dim; int cat; };   // dim — 단위의 글자 · 세트면 그 종류
struct Fragment::Schema { std::vector<SchemaCell> cells; bool text = false; };

namespace {

int catOf(char c) {
    static const char* const letters = "NEPSMTHGCK";
    for (int k = 0; k < kCats; ++k) if (letters[k] == c) return k;
    return -1;
}

const Fragment::Schema& schemaOf(const std::string& s) {
    static std::map<std::string, Fragment::Schema> made;
    const auto it = made.find(s);
    if (it != made.end()) return it->second;
    Fragment::Schema& r = made[s];
    r.text = s == "text";
    for (size_t i = 0; !r.text && i < s.size();) {
        size_t e = std::min(s.find(' ', i), s.size());
        const std::string t = s.substr(i, e - i);
        i = e + 1;
        if (t[1] == '*') { while (r.cells.size() < 8) r.cells.push_back({t[0], '.', 0, -1}); break; }
        SchemaCell c{t[0], t[0] == 'A' ? '.' : t[1], 0, -1};
        if (c.role == ':') c.dim = t[2];
        if (c.role == '#' || c.role == '@' || c.role == '~') { c.cat = catOf(t[2]); if (c.cat == kSet && t.size() > 3) c.dim = t[3]; }
        r.cells.push_back(c);
    }
    return r;
}

int widthOf(char w, int fw) {
    if (w == 'I') return fw;
    if (w == 'S') return fw >= 20 ? 20 : 10;
    return w == 'R' ? realFieldWidth(fw) : 20;
}

// 줄을 칸으로 — 콤마면 자유 형식, 아니면 고정 폭, 칸 하나에 두 값이 들면 공백 토큰(공용 `cardcut::cut` 과 같은 규칙 · 칸마다 폭이 다를 뿐이다).
// 남는 글이 있으면 false
bool split(const std::string& raw, const Fragment::Schema& s, int fw, std::vector<std::string>& f) {
    f.clear();
    const bool tail = !s.cells.empty() && s.cells.back().w == 'A';
    std::string body = tail ? raw : raw.substr(0, raw.find('$'));
    while (!body.empty() && std::isspace(static_cast<unsigned char>(body.back()))) body.pop_back();
    const size_t n = s.cells.size();
    if (cards::commaCard(body) && !(tail && body.find(',') > static_cast<size_t>(widthOf(s.cells[0].w, fw)))) {
        for (size_t p = 0; p <= body.size();) {
            size_t e = std::min(body.find(',', p), body.size());
            if (tail && f.size() + 1 == n) e = body.size();
            f.push_back(deckscan::trim(body.substr(p, e - p)));
            p = e + 1;
        }
    } else {
        size_t p = 0;
        bool loose = false;
        for (size_t k = 0; k < n && p < body.size(); ++k) {
            const size_t w = s.cells[k].w == 'A' ? body.size() - p : static_cast<size_t>(widthOf(s.cells[k].w, fw));
            f.push_back(s.cells[k].w == 'A' ? body.substr(p, w) : deckscan::trim(body.substr(p, w)));
            if (s.cells[k].w != 'A' && f.back().find_first_of(" \t") != std::string::npos) loose = true;
            p += w;
        }
        const size_t read = fw >= 20 ? 160 : 80;             // 그 뒤의 글은 LS-DYNA 가 읽지 않는다(Vol_I 2-27)
        if (p < std::min(body.size(), read)) f.push_back(deckscan::trim(body.substr(p, read - p)));
        if (loose) {
            f.clear();
            for (size_t a = body.find_first_not_of(" \t"); a != std::string::npos;) {
                const size_t e = std::min(body.find_first_of(" \t", a), body.size());
                f.push_back(body.substr(a, e - a));
                a = body.find_first_not_of(" \t", e);
            }
        }
    }
    for (size_t k = n; k < f.size(); ++k) if (!f[k].empty()) return false;
    f.resize(n);
    return true;
}

bool realOf(const std::string& s, double& v) {
    v = 0;
    return s.empty() || carryover::realField(s, v);
}
bool zeroOrBlank(const std::string& s) { double v = 0; return realOf(s, v) && v == 0; }
int ceilDiv(int a, int b) { return a <= 0 ? 0 : (a + b - 1) / b; }

// 재질 카드 — rows 는 한 재질의 줄 수(음수면 적어도 그만큼이고 뒤 줄은 마지막 칸 뜻), aopt 는 AOPT 의 (줄 · 칸), vec 는 XP YP ZP A1 A2 A3 줄
struct MatRule {
    std::vector<const char*> names;
    int rows;
    std::vector<const char*> cards;
    bool units = false;
    int aoptRow = -1, aoptCol = 0, vec = 0;
    bool thermal = false;
};
const std::vector<MatRule>& matRules() {
    static const char* const any = "S*";
    static const std::vector<MatRule> r = {
        {{"*MAT_ELASTIC", "*MAT_001"}, 1, {"S#M S:r S:p S. S! S! S! S!"}, true},
        {{"*MAT_RIGID", "*MAT_020"}, 3, {"S#M S:r S:p S. S! S! S! S!", "S. S. S. S. S! S! S!", "S*"}, true},
        {{"*MAT_PIECEWISE_LINEAR_PLASTICITY", "*MAT_024"}, 4, {"S#M S:r S:p S. S:p S:p S. S:t", "S:q S. S~C S~C S.", any, "S:p S:p S:p S:p S:p S:p S:p S:p"}, true},
        {{"*MAT_PLASTIC_KINEMATIC", "*MAT_003"}, 2, {"S#M S*", any}},
        {{"*MAT_NULL", "*MAT_009"}, 1, {"S#M S*"}},
        // 아래 일곱은 곡선 칸만 안다(Vol II R16 카드 표) — 조각에 없는 곡선이면 거절하고, 밀면 함께 민다. 음수 rows 는 적어도 그만큼 · 나머지는 마지막 꼴
        {{"*MAT_LOW_DENSITY_FOAM", "*MAT_057"}, -1, {"S#M S. S. S~C S*", any}},
        {{"*MAT_CRUSHABLE_FOAM", "*MAT_063"}, -1, {"S#M S. S. S. S~C S*", any}},
        {{"*MAT_PLASTICITY_WITH_DAMAGE", "*MAT_081"}, -4, {"S#M S*", "S. S. S~C S~C S. S. S~C S.", any}},
        {{"*MAT_FU_CHANG_FOAM", "*MAT_083"}, -2, {"S#M S. S. S. S. S. S. S~C", "S. S. S. S. S~C S*", any}},
        {{"*MAT_MODIFIED_PIECEWISE_LINEAR_PLASTICITY", "*MAT_123"}, -4, {"S#M S*", "S. S. S~C S~C S*", any}},
        {{"*MAT_PLASTICITY_COMPRESSION_TENSION", "*MAT_124"}, -3, {"S#M S*", "S~C S~C S~C S~C S. S~C S*", any}},
        {{"*MAT_SIMPLIFIED_RUBBER/FOAM", "*MAT_181"}, -2, {"S#M S*", "S. S. S. S~C S*", "S~C S*", any}},
        {{"*MAT_GENERAL_VISCOELASTIC", "*MAT_076"}, -2, {"S#M S*", "S~C S. S. S. S~C S*", any}},
        {{"*MAT_ORTHOTROPIC_ELASTIC", "*MAT_002"}, 4, {"S#M S:r S:p S:p S:p S. S. S.", "S:p S:p S:p S. S:p S:p S. S.", any, any}, true, 1, 3, 2},
        {{"*MAT_ORTHOTROPIC_THERMAL", "*MAT_021"}, 4, {"S#M S:r S:p S:p S:p S. S. S.", "S:p S:p S:p S*", any, any}, true, 1, 6, 2},
        {{"*MAT_ANISOTROPIC_ELASTIC", "*MAT_002_ANIS"}, 5, {"S#M S*", any, any, any, any}, false, 2, 7, 3},
        {{"*MAT_ENHANCED_COMPOSITE_DAMAGE", "*MAT_054", "*MAT_055"}, -6, {"S#M S*", any, any, any, any, any, any, any, "S~C S~C S~C S~C S~C S*"}, false, 1, 4, 2},
        {{"*MAT_THERMAL_ISOTROPIC", "*MAT_T01"}, 2, {"S#T S:r S~C S:g S. S:h S. S.", "S:h S:k S*"}, true},
        {{"*MAT_THERMAL_ORTHOTROPIC", "*MAT_T02"}, 4, {"S#T S:r S~C S:g S. S. S:h S.", "S:h S:k S:k S:k S*", any, any}, true, 0, 4, 2, true},
        {{"*MAT_THERMAL_ORTHOTROPIC_TD_LC", "*MAT_T08"}, 4, {"S#T S. S~C S*", "S~C S~C S~C S~C S*", any, any}, false, 0, 4, 2, true},
        {{"*MAT_THERMAL_ISOTROPIC_PHASE_CHANGE", "*MAT_T09"}, 5, {"S#T S. S~C S*", any, any, any, any}},
        {{"*MAT_THERMAL_ISOTROPIC_TD_LC", "*MAT_T10"}, 2, {"S#T S. S~C S*", "S~C S~C S*"}},
    };
    return r;
}
const MatRule* matRule(const std::string& name) {
    for (const auto& r : matRules()) for (const char* n : r.names) if (name == n) return &r;
    return nullptr;
}

// 방향을 갖지 않는 구조 재질 — 돌려도 카드가 그대로다(Vol II R16 — 등방 탄성 · 소성 · 점탄성 · 고무 · 폼 · 코히시브). 번호 이름도 적는다
bool isotropic(const std::string& name) {
    static const std::set<std::string> k = {
        "*MAT_ELASTIC", "*MAT_001", "*MAT_PLASTIC_KINEMATIC", "*MAT_003", "*MAT_SOIL_AND_FOAM", "*MAT_005", "*MAT_VISCOELASTIC", "*MAT_006",
        "*MAT_BLATZ-KO_RUBBER", "*MAT_007", "*MAT_NULL", "*MAT_009", "*MAT_ELASTIC_PLASTIC_HYDRO", "*MAT_010", "*MAT_ISOTROPIC_ELASTIC_PLASTIC",
        "*MAT_012", "*MAT_ISOTROPIC_ELASTIC_FAILURE", "*MAT_013", "*MAT_JOHNSON_COOK", "*MAT_015", "*MAT_POWER_LAW_PLASTICITY", "*MAT_018",
        "*MAT_PIECEWISE_LINEAR_PLASTICITY", "*MAT_024", "*MAT_MOONEY-RIVLIN_RUBBER", "*MAT_027", "*MAT_FRAZER_NASH_RUBBER_MODEL", "*MAT_031",
        "*MAT_LOW_DENSITY_FOAM", "*MAT_057", "*MAT_CRUSHABLE_FOAM", "*MAT_063", "*MAT_GENERAL_VISCOELASTIC", "*MAT_076", "*MAT_HYPERELASTIC_RUBBER",
        "*MAT_077_H", "*MAT_OGDEN_RUBBER", "*MAT_077_O", "*MAT_PLASTICITY_WITH_DAMAGE", "*MAT_081", "*MAT_FU_CHANG_FOAM", "*MAT_083",
        "*MAT_SIMPLIFIED_JOHNSON_COOK", "*MAT_098", "*MAT_ELASTIC_VISCOPLASTIC_THERMAL", "*MAT_106", "*MAT_MODIFIED_PIECEWISE_LINEAR_PLASTICITY",
        "*MAT_123", "*MAT_PLASTICITY_COMPRESSION_TENSION", "*MAT_124", "*MAT_COHESIVE_MIXED_MODE", "*MAT_138", "*MAT_COHESIVE_ELASTIC",
        "*MAT_184", "*MAT_COHESIVE_TH", "*MAT_185", "*MAT_COHESIVE_GENERAL", "*MAT_186", "*MAT_COHESIVE_MIXED_MODE_ELASTOPLASTIC_RATE", "*MAT_240"};
    return k.count(name) > 0;
}

// 요소 카드 — 받는 키워드(뒤의 옵션까지 딱 이것뿐이다)
bool elementKeyword(const std::string& kw) {
    if (kw == "*ELEMENT_SOLID" || kw == "*ELEMENT_SOLID_ORTHO" || kw == "*ELEMENT_TSHELL" || kw == "*ELEMENT_TSHELL_BETA") return true;
    std::string s = kw;
    if (s.rfind("*ELEMENT_SHELL", 0) != 0) return false;
    for (const char* o : {"_THICKNESS", "_BETA", "_OFFSET"})
        if (const size_t p = s.find(o); p != std::string::npos) s.erase(p, std::string(o).size());
    return s == "*ELEMENT_SHELL";
}

// 층 파트 — 얇은 셸과 두께 셸(_TSHELL), 한 줄에 한 층(_LONG), 접촉 카드(_CONTACT). IGA 셸은 카드가 달라 받지 않는다(Vol_I 37-18)
bool layeredKeyword(std::string kw) {
    for (const char* o : {"_TSHELL", "_LONG", "_CONTACT"})
        if (const size_t p = kw.find(o); p != std::string::npos) kw.erase(p, std::string(o).size());
    return kw == "*PART_COMPOSITE";
}

// 받는 접촉 — TIED · AUTOMATIC 계열에서 카드 구성이 달라지는 꼴을 뺀다
bool contactKeyword(const std::string& kw) {
    if (kw.rfind("*CONTACT_TIED_", 0) != 0 && kw.rfind("*CONTACT_AUTOMATIC_", 0) != 0) return false;
    for (const char* o : {"MPP", "TIEBREAK", "FRICTION", "THERMAL", "DAMPING", "COMPOSITE", "LUBRICATION", "USER", "WELD", "FAILURE", "INTERFERENCE",
                          "SINGLE_SURFACE_TIED", "BEAM", "GENERAL"})
        if (kw.find(o) != std::string::npos) return false;
    return true;
}

std::string untitled(std::string kw) {
    if (kw.size() > 6 && kw.compare(kw.size() - 6, 6, "_TITLE") == 0) kw.resize(kw.size() - 6);
    return kw;
}

bool skipped(const std::string& kw) { return kw == "*KEYWORD" || isKeywordCardName(kw) || kw == "*TITLE" || kw == "*COMMENT"; }

}  // namespace

std::string refusal(const std::string& kw) {
    static const std::set<std::string> known = {
        "*NODE", "*PART", "*SECTION_SOLID", "*SECTION_SHELL", "*HOURGLASS", "*DEFINE_CURVE", "*DEFINE_FUNCTION",
        "*SET_PART", "*SET_PART_LIST", "*SET_NODE", "*SET_NODE_LIST", "*SET_SEGMENT", "*SET_SHELL", "*SET_SHELL_LIST", "*SET_SOLID", "*SET_SOLID_LIST",
        "*INITIAL_STRESS_SOLID", "*INITIAL_STRESS_SHELL", "*INITIAL_STRESS_TSHELL", "*INITIAL_FOAM_REFERENCE_GEOMETRY", "*INITIAL_FOAM_REFERENCE_GEOMETRY_RAMP"};
    const std::string k = untitled(kw);
    if (skipped(kw) || known.count(k) || elementKeyword(kw) || contactKeyword(kw)) return {};
    if (layeredKeyword(k) || k == "*MAT_ADD_THERMAL_EXPANSION" || k == "*MAT_ADD_EROSION") return {};
    if (k.rfind("*MAT_NONLOCAL", 0) == 0) return "재질이 아니라 비국소 파괴의 설정이다(파트 번호와 이력 번호를 적는다) — 빼고 준다";
    if (matids::isStructuralKeyword(k) || (cards::isThermalMaterialKeyword(k) && matRule(k))) return {};
    if (kw.rfind("*INCLUDE", 0) == 0) return "조각은 한 파일이어야 한다 — 인클루드를 풀어서 준다";
    if (kw.rfind("*PARAMETER", 0) == 0) return "변수를 쓰는 조각은 받지 않는다 — 값으로 풀어서 준다";
    for (const char* p : {"*CONTROL_", "*DATABASE_", "*LOAD_", "*BOUNDARY_", "*INITIAL_", "*TERMINATION_", "*RIGIDWALL_", "*INTERFACE_"})
        if (kw.rfind(p, 0) == 0) return "해석 설정 · 하중 카드는 덱이 정한다 — 부품 앱에서 「부품만(part only)」 으로 내보낸 조각을 준다";
    return "번호와 단위의 뜻을 확인하지 않은 카드라 넣지 않는다";
}

// ── 읽기 ─────────────────────────────────────────────────────────────────────
struct Fragment::Reader {
    Fragment& F;
    std::string& why;
    std::map<std::pair<std::pair<int, char>, int>, size_t> firstRef{};   // ((종류 · 세트의 종류) · 번호) → 처음 가리킨 줄 — 없는 번호를 말할 때 쓴다
    Block* b = nullptr;
    std::vector<size_t> data{};                          // 이 블록의 카드 줄(주석을 뺀다 · 빈 줄은 카드다)
    size_t q = 0;
    std::vector<std::string> f{};                        // 방금 읽은 줄의 칸

    bool fail(size_t line, const std::string& what) {
        if (why.empty()) why = F.at(line) + " " + (b ? b->kw : std::string()) + " — " + what;
        return false;
    }
    bool here(const std::string& what) { return fail(q > 0 && q <= data.size() ? data[q - 1] : b->kwLine, what); }
    bool more() const {                                   // 카드가 더 있나(끝의 빈 줄은 여백이다)
        for (size_t k = q; k < data.size(); ++k) if (!deckscan::trim(F.lines_[data[k]]).empty()) return true;
        return false;
    }
    void text() { b->rows.push_back({q < data.size() ? data[q] : kBlank, &schemaOf("text")}); ++q; }
    bool take(const std::string& s) { return take(schemaOf(s)); }
    bool take(const Schema& s) {
        const size_t at = q < data.size() ? data[q] : kBlank;
        ++q;
        return row(at, s);
    }
    bool row(size_t at, const Schema& s) {
        b->rows.push_back({at, &s});
        if (at == kBlank) { f.assign(s.cells.size(), std::string()); return true; }
        if (!split(F.lines_[at], s, b->fw, f)) return fail(at, "읽을 줄 아는 칸보다 칸이 많다 — " + F.lines_[at]);
        for (size_t k = 0; k < f.size(); ++k) {
            const SchemaCell& c = s.cells[k];
            if (f[k].empty() || c.w == 'A') continue;
            if (f[k][0] == '&') return fail(at, "변수(" + f[k] + ")를 쓰는 조각은 받지 않는다 — 값으로 풀어서 준다");
            if (c.role == '0' && !zeroOrBlank(f[k])) return fail(at, std::to_string(k + 1) + " 번째 칸(" + f[k] + ")이 가리키는 것을 이 도구가 옮기지 못한다");
            if (c.cat < 0) continue;
            int v = 0;
            if (!cards::flagInt(f[k], v)) return fail(at, std::string(catLabel(c.cat)) + " 번호 칸을 읽지 못했다(" + f[k] + ")");
            if (c.role == '#') {
                if (v <= 0) return fail(at, std::string(catLabel(c.cat)) + " 번호가 0 보다 커야 한다(" + f[k] + ")");
                F.defs_[static_cast<size_t>(c.cat)].insert(v);
                if (c.cat == kSet) F.sets_.insert({c.dim, v});
            } else if (v != 0) {
                if (v < 0 && c.role != '~') return fail(at, std::string(catLabel(c.cat)) + " 번호가 음수다(" + f[k] + ")");
                firstRef.emplace(std::make_pair(std::make_pair(c.cat, c.cat == kSet ? c.dim : '\0'), std::abs(v)), at);
            }
        }
        return true;
    }
    double num(size_t k) const { double v = 0; return k < f.size() && realOf(f[k], v) ? v : 0; }
    int integer(size_t k) const { int v = 0; return k < f.size() && !f[k].empty() && cards::flagInt(f[k], v) ? v : 0; }
    // 앞서 읽은 줄의 칸을 세 칸짜리 뜻(P · V)으로 바꾼다
    void group(size_t rowIndex, size_t first, char role) {
        Row& r = b->rows[rowIndex];
        std::string s;
        for (size_t k = 0; k < r.schema->cells.size(); ++k) {
            const SchemaCell& c = r.schema->cells[k];
            s += (k ? " " : "") + std::string(1, c.w) + (k >= first && k < first + 3 ? std::string(1, role) : std::string(1, c.role == '!' ? '!' : '.'));
        }
        r.schema = &schemaOf(s);
    }
    std::vector<std::string> cellsOf(size_t rowIndex) const {
        std::vector<std::string> g;
        const Row& r = b->rows[rowIndex];
        if (r.line == kBlank) g.assign(r.schema->cells.size(), std::string());
        else split(F.lines_[r.line], *r.schema, b->fw, g);
        return g;
    }
    static bool anyValue(const std::vector<std::string>& g, size_t from, size_t to) {
        for (size_t k = from; k < to && k < g.size(); ++k) if (!zeroOrBlank(g[k])) return true;
        return false;
    }

    bool nodes() {
        const Schema& s = schemaOf("I#N RP RP RP I. I.");
        while (q < data.size()) {
            if (deckscan::trim(F.lines_[data[q]]).empty()) { ++q; continue; }
            if (!take(s)) return false;
            for (size_t k = 1; k < 4; ++k) if (double v = 0; !realOf(f[k], v)) return here("좌표를 읽지 못했다(" + f[k] + ")");
            if (!zeroOrBlank(f[4]) || !zeroOrBlank(f[5])) b->noTurn = "절점 구속 칸(TC · RC)은 전역 축을 따른다";
        }
        return true;
    }
    bool part() {
        while (more()) {
            text();
            if (!take("S#P S@S S@M S0 S@H S. S. S@T")) return false;
            if (integer(1) == 0 || integer(2) == 0) return here("SECID · MID 가 있어야 한다");
        }
        return true;
    }
    bool composite() {
        const bool thick = b->kw.find("_TSHELL") != std::string::npos;
        (thick ? F.layeredThick_ : F.layered_) = true;
        text();
        if (q < data.size() && deckscan::upper(deckscan::trim(F.lines_[data[q]])).rfind("OPTCARD", 0) == 0) text();
        // 두께 셸(Vol_I Card 3b)은 PID · ELFORM · SHRF · 빈 칸 둘 · HGID · 빈 칸 · TSHEAR — 모래시계 번호는 얇은 셸과 같은 여섯째 칸이다
        if (!take(thick ? "S#P S. S. S. S. S@H S. S." : "S#P S. S. S. S:m S@H S. S.")) return false;
        if (b->kw.find("_CONTACT") != std::string::npos && !take("S. S. S:d S:p S:l S. S.")) return false;
        const bool longForm = b->kw.find("_LONG") != std::string::npos;
        bool any = false;
        while (more()) {
            if (!take(longForm ? "S@M S:l S. S@T S. S." : "S@M S:l S. S@T S@M S:l S. S@T")) return false;
            any = any || integer(0) > 0;
        }
        return any || here("층이 없다");
    }
    bool section(bool shell, bool titled) {
        while (more()) {
            if (titled) text();
            if (!take(shell ? "S#S S. S. S. S. S. S. S." : "S#S S. S. S! S! S! S! S!")) return false;
            const int elform = std::abs(integer(1));
            if (elform >= 101 && elform <= 105) return here("사용자 요소(ELFORM " + std::to_string(elform) + ")는 뒤에 카드가 더 온다 — 받지 않는다");
            if (!shell) continue;
            if (num(5) < 0) return here("QR/IRID 가 음수면 *INTEGRATION_SHELL 을 가리킨다 — 받지 않는다");
            const bool angles = integer(6) == 1;
            const int nip = std::max(1, integer(3) == 0 ? 2 : integer(3));
            if (!take("S:l S:l S:l S:l S. S:m S. S0")) return false;
            for (int k = 0; angles && k < ceilDiv(nip, 8); ++k) if (!take("S*")) return false;
        }
        return true;
    }
    bool each(const char* s, bool titled) {
        while (more()) { if (titled) text(); if (!take(s)) return false; }
        return true;
    }
    bool list(char kind, const std::string& member, bool titled) {
        if (titled) text();
        if (!take(std::string("S#G") + kind + " S! S! S! S! S.")) return false;
        const Schema& s = schemaOf(member);
        while (more()) if (!take(s)) return false;
        return true;
    }
    bool curve(bool titled) {
        b->noUnits = "곡선의 가로 · 세로가 무엇인지 모른다";
        if (titled) text();
        if (!take("S#C S. S. S. S. S. S. S.")) return false;
        const Schema& s = schemaOf("C. C.");
        while (more()) if (!take(s)) return false;
        return true;
    }
    bool function() {
        b->noUnits = "함수가 무엇을 주고받는지 모른다";
        if (b->fw >= 20) return here("LONG 꼴의 *DEFINE_FUNCTION 은 받지 않는다");
        if (!take("S#C A")) return false;
        while (q < data.size()) {
            const std::string t = deckscan::upper(F.lines_[data[q]]);
            for (size_t p = t.find("LC"); p != std::string::npos; p = t.find("LC", p + 1))
                if (p + 2 < t.size() && std::isdigit(static_cast<unsigned char>(t[p + 2]))) b->noCurveShift = "함수 글이 곡선 번호를 이름으로 부른다";
            text();
        }
        return true;
    }
    bool elements(const std::vector<std::pair<std::vector<size_t>, ElemFamily>>& cards) {
        const bool ortho = b->kw.find("_ORTHO") != std::string::npos;
        const bool thick = b->kw.find("_THICKNESS") != std::string::npos || b->kw.find("_BETA") != std::string::npos;
        const bool offset = b->kw.find("_OFFSET") != std::string::npos;
        const Schema& one = schemaOf("I#E I@P I@N I@N I@N I@N I@N I@N I@N I@N");
        const Schema& head = schemaOf("I#E I@P");
        const Schema& ten = schemaOf("I@N I@N I@N I@N I@N I@N I@N I@N I@N I@N");
        for (const auto& [own, family] : cards) {
            const bool shell = family == ElemFamily::SHELL;
            if (family == ElemFamily::TSHELL) {          // _BETA 는 각도 한 줄이 더 온다(Vol_I 19-140) — 요소의 축에서 잰 각이라 돌려도 그대로다
                if (own.size() != (thick ? 2u : 1u)) return fail(own.front(), thick ? "두께 셸 요소는 두 줄(절점 · BETA)이어야 한다" : "두께 셸 요소는 한 줄이어야 한다");
                if (!row(own[0], one) || (thick && !row(own[1], schemaOf("R. R. R. R. R.")))) return false;
                if (thick && anyValue(f, 0, 4)) {
                    const int w = realFieldWidth(b->fw);
                    return fail(own[1], "각도(BETA)는 다섯째 칸(" + std::to_string(4 * w + 1) + " ~ " + std::to_string(5 * w) + " 자리)에 적는다. 이 줄은 앞의 네 칸에 적어(" +
                                deckscan::trim(F.lines_[own[1]]) + ") 솔버가 각도를 0 으로 읽는다 — 조각을 낸 앱에서 자리를 고쳐 다시 낸다");
                }
                continue;
            }
            size_t k = 0;
            auto next = [&](const Schema& s) {
                if (k >= own.size()) return fail(own.front(), "요소 카드의 줄이 모자란다");
                return row(own[k++], s);
            };
            size_t fixed = ortho ? 2 : 0;
            if (!shell) {
                if (own.size() < fixed + 1 || own.size() > fixed + 2) return fail(own.front(), "절점이 열을 넘는 솔리드는 받지 않는다");
                if (own.size() == fixed + 1 ? !next(one) : !next(head) || !next(ten)) return false;
                if (!ortho) continue;
                if (!next(schemaOf("R. R. R. R. R.")) || !next(schemaOf("R. R. R. R. R."))) return false;
                if (anyValue(f, 0, 3)) { group(b->rows.size() - 2, 0, 'V'); group(b->rows.size() - 1, 0, 'V'); }   // d 가 0 이면 A1 은 각이다
                continue;
            }
            if (!next(one)) return false;
            const bool mid = std::abs(integer(6)) > 0;
            if (thick && !next(schemaOf("R:l R:l R:l R:l R."))) return false;
            if (thick && mid && !next(schemaOf("R:l R:l R:l R:l R."))) return false;
            if (offset && !next(schemaOf("R:l"))) return false;
            if (k != own.size()) return fail(own.front(), "요소 카드의 줄 수가 옵션과 맞지 않는다");
        }
        return true;
    }
    // *MAT_ADD_EROSION(Vol_II R16 2-80 ~ 2-88) — 칸의 뜻이 값에 달렸다. SIGP1 · SIGVM · MXEPS 는 음수면 곡선 번호고, EXCL 과 같은 값은 「그 기준을
    // 쓰지 않는다」 는 표시라 단위가 없다. 기준이 모두 스칼라(압력 · 주응력 · 등가 응력 · 변형률 · 시간)라 돌려도 그대로다
    bool erosion(bool titled) {
        static const std::vector<std::vector<std::string>> cards = {
            {"S@M", "S.", "S:p", "S.", "S.", "S.", "S.", "S."},       // MID EXCL MXPRES MNEPS EFFEPS VOLEPS NUMFIP NCS
            {"S:p", "S:p", "S:p", "S.", "S.", "S:p", "S:i", "S:t"},   // MNPRES SIGP1 SIGVM MXEPS EPSSH SIGTH IMPULSE FAILTM
            {"S.", "S0", "S0", "S0", "S0", "S0", "S0", "S~C"},        // IDAM … LCREGD
            {"S~C", "S.", "S.", "S:e", "S:l", "S~C", "S~C", "S~C"},   // LCFLD NSFF EPSTHIN ENGCRT RADCRT LCEPS12 LCEPS13 LCEPSMX
            {"S:t", "S.", "S.", "S:t", "S0", "S0", "S0", "S0"}};      // DTEFLT VOLFRAC MXTMP DTMIN
        if (titled) text();
        double excl = 0;
        for (size_t k = 0; k < 2 || (k < cards.size() && more()); ++k) {
            if (!take("S*")) return false;                            // 값부터 읽고 칸의 뜻을 고른다
            if (k == 0 && integer(0) == 0) return here("MID 가 있어야 한다");
            if (k == 0) excl = num(1);
            if (k == 2 && num(0) != 0) return here("IDAM 이 0 이 아니면 손상 모형(GISSMO · DIEM)의 카드가 더 온다 — 받지 않는다");
            std::string s;
            for (size_t j = 0; j < 8; ++j) {
                std::string c = cards[k][j];
                const bool off = excl != 0 && num(j) == excl, unit = c[1] == ':';
                if (off && unit) c = k < 2 ? "S." : "S!";
                else if (k == 1 && j >= 1 && j <= 3 && num(j) < 0 && !off) c = "S~C";
                s += (j ? " " : "") + c;
            }
            const size_t at = b->rows.back().line;
            b->rows.pop_back();
            if (!row(at, schemaOf(s))) return false;
        }
        return !more() || fail(data[q], "카드가 다섯을 넘는다 — 한 키워드 아래 재질을 여럿 쌓은 꼴은 받지 않는다");
    }
    bool material(const std::string& name, bool titled) {
        const MatRule* r = matRule(name);
        const bool thermal = cards::isThermalMaterialKeyword(name);
        if (!r) {
            b->noUnits = "재질 칸의 단위를 모른다";
            b->noCurveShift = "곡선을 어느 칸에서 가리키는지 모르는 재질이다";
            if (titled) text();
            if (!take("S#M S*")) return false;
            const int mid = integer(0);
            std::set<int> ints;
            auto collect = [&](size_t from) { for (size_t k = from; k < f.size(); ++k) { int v = 0; if (cards::toInt(f[k], v) && v != 0) ints.insert(std::abs(v)); } };
            collect(1);
            while (more()) { if (!take("S*")) return false; collect(0); }
            F.loose_.push_back({F.at(b->kwLine) + " " + b->kw + " MID " + std::to_string(mid), std::vector<int>(ints.begin(), ints.end())});
            std::string kw, aopt;
            double a = 0;
            const bool known = matids::aoptOf(F.lines_, mid, kw, aopt);
            if (known && !aopt.empty() && !realOf(aopt, a)) return here("AOPT 칸을 읽지 못했다(" + aopt + ")");
            if (a < 0) return here("AOPT 가 음수면 좌표계를 가리킨다 — 조각에 넣을 수 없다");
            if (!isotropic(name) && (!known || a != 0)) b->noTurn = "재질 방향을 어느 칸에 적는지 모르는 재질이다";
            if (a == 1 || a == 4) b->noMove = "AOPT " + aopt + " 의 기준점을 어느 칸에 적는지 모르는 재질이다";
            F.notes_.push_back(b->kw + " MID " + std::to_string(mid) + " — 번호만 다룬다(방향 · 곡선 칸을 모르는 재질이라 돌리거나 곡선 번호를 밀 일이 생기면 멈춘다)");
            return true;
        }
        if (!r->units) b->noUnits = "재질 칸의 단위를 모른다";
        const size_t need = static_cast<size_t>(std::abs(r->rows));
        do {
            if (titled) text();
            const size_t at = b->rows.size();
            for (size_t k = 0; k < need; ++k) if (!take(r->cards[std::min(k, r->cards.size() - 1)])) return false;
            for (size_t k = need; r->rows < 0 && more(); ++k) {
                if (name.find("054") != std::string::npos || name.find("055") != std::string::npos || name.find("ENHANCED") != std::string::npos)
                    if (k >= 9) return here("한 키워드 아래 재질을 여럿 쌓은 꼴은 받지 않는다");
                if (!take(r->cards[std::min(k, r->cards.size() - 1)])) return false;
            }
            f = cellsOf(at);
            if (name == "*MAT_ELASTIC" || name == "*MAT_001") { if (num(2) < 0) return here("E 가 음수면 곡선을 가리키고 카드가 하나 더 온다 — 받지 않는다"); }
            if (name == "*MAT_RIGID" || name == "*MAT_020") { if (!rigid(at)) return false; }
            if (r->aoptRow < 0) continue;
            f = cellsOf(at + static_cast<size_t>(r->aoptRow));
            const double a = num(static_cast<size_t>(r->aoptCol));
            if (a < 0) return here("AOPT 가 음수면 좌표계를 가리킨다 — 조각에 넣을 수 없다");
            const size_t v = at + static_cast<size_t>(r->vec);
            const int aopt = static_cast<int>(a);
            if (aopt == 1 || aopt == 4) group(v, 0, 'P');
            if (aopt == 2) { group(v, 3, 'V'); group(v + 1, thermal ? 0 : 3, 'V'); }
            if (aopt == 3 || aopt == 4) group(v + 1, 0, 'V');
            if (aopt > 4) return here("AOPT " + std::to_string(aopt) + " 의 뜻을 모른다");
        } while (more());
        return true;
    }
    // Card 2 는 구속(CMO CON1 CON2) · Card 3 은 LCO 또는 A1 A2 A3 V1 V2 V3(Vol II *MAT_020)
    bool rigid(size_t at) {
        f = cellsOf(at + 1);
        const double cmo = num(0);
        if (cmo < 0 || std::fabs(cmo) == 2) return here("강체 구속(CMO " + f[0] + ")이 좌표계나 절점을 가리킨다 — 조각에 넣을 수 없다");
        if (cmo > 0 && anyValue(f, 1, 3)) b->noTurn = "강체 구속(CON1 · CON2)이 전역 축을 따른다";
        f = cellsOf(at + 2);
        if (!anyValue(f, 0, 6)) return true;
        if (!anyValue(f, 1, 6)) return here("강체의 출력 좌표계(LCO " + f[0] + ")를 가리킨다 — 조각에 넣을 수 없다");
        std::string s = "SV SV SV SV SV SV S. S.";
        b->rows[at + 2].schema = &schemaOf(s);
        return true;
    }
    // 두께 셸(Vol_I 28-112)은 셸과 같은 차례인데 칸이 다섯뿐이다 — NTENSR · 열 이력이 없고 LARGE 가 다섯째 칸이다
    bool stress(const std::string& k) {
        const bool thick = k == "*INITIAL_STRESS_TSHELL", shell = thick || k == "*INITIAL_STRESS_SHELL";
        while (more()) {
            if (!take("S@E S. S. S. S. S. S. S.")) return false;
            for (size_t k = 1; k < 8; ++k) { int v = 0; if (!f[k].empty() && (!cards::flagInt(f[k], v) || v < 0)) return here("카드 1 의 칸을 읽지 못했다(" + f[k] + ")"); }
            if (thick && (integer(5) != 0 || integer(6) != 0 || integer(7) != 0)) return here("두께 셸의 초기 응력은 카드 1 이 다섯 칸이다(EID NPLANE NTHICK NHISV LARGE) — 여섯째 칸부터 값이 있다");
            const int np = shell ? integer(1) * integer(2) : integer(1), nh = integer(shell ? 3 : 2), large = integer(thick ? 4 : shell ? 5 : 3);
            const int thermal = integer(6) * ceilDiv(integer(7), 5);
            if (np <= 0 || large > 1) return here("적분점 수나 LARGE 칸을 읽지 못했다");
            if (shell && !thick && integer(4) > 0) return here("NTENSR 이 있는 초기 응력은 받지 않는다");
            if (large == 0 && ((!shell && nh > 0) || thermal > 0)) return here("이력 변수가 있으면 LARGE = 1 이어야 한다");
            if (nh > 0) b->noTurn = "초기 응력에 이력 변수가 있다 — 그 뜻을 몰라 돌릴 수 없다";
            if (nh > 0 || thermal > 0) b->noUnits = "초기 응력에 이력 변수가 있다 — 그 뜻을 모른다";
            for (int i = 0; i < np; ++i) {
                bool ok = true;
                if (large == 0 && shell) {
                    ok = take("S. ST ST ST ST ST ST S.");
                    for (int k = 0; ok && k < ceilDiv(nh, 8); ++k) ok = take("S*");
                } else if (large == 0) ok = take("ST ST ST ST ST ST S. S.");
                else if (shell) {
                    ok = take("R. RT RT RT RT") && take("RT RT R. R. R.");
                    for (int k = 0; ok && k < ceilDiv(nh, 5); ++k) ok = take("R. R. R. R. R.");
                } else {
                    ok = take("RT RT RT RT RT") && take("RT R. R. R. R.");
                    for (int k = 0; ok && k < ceilDiv(nh - 3, 5); ++k) ok = take("R. R. R. R. R.");
                }
                if (!ok) return false;
            }
            for (int k = 0; k < thermal; ++k) if (!take("R. R. R. R. R.")) return false;
        }
        return true;
    }
    bool contact(const ContactDef& c) {
        if (!c.layoutKnown || !c.card4Lines.empty() || !c.thrmLines.empty() || !c.orfrLines.empty() || c.hasTitle) return fail(c.startLine < 0 ? 0 : static_cast<size_t>(c.startLine), "카드 구성을 모르는 접촉이다 — 받지 않는다");
        if (c.idLine >= 0 && !row(static_cast<size_t>(c.idLine), schemaOf("S#K A"))) return false;
        for (int k : c.cardLine) if (k < 0) return fail(static_cast<size_t>(c.startLine), "카드 1 ~ 3 이 모두 있어야 한다");
        auto side = [&](int id, int styp) -> std::string {
            if (id == 0) return "S.";
            return styp == 3 ? "S@P" : styp == 2 ? "S@Gp" : "S@Gs";
        };
        for (int s : {c.sstyp, c.mstyp}) if (s != 0 && s != 2 && s != 3) return fail(static_cast<size_t>(c.cardLine[0]), "면 종류(SURFATYP · SURFBTYP) " + std::to_string(s) + " 는 받지 않는다 — 0(세그먼트 세트) · 2(파트 세트) · 3(파트)만");
        if (c.ssid == 0) return fail(static_cast<size_t>(c.cardLine[0]), "SURFA 가 비어 있다 — 덱의 모든 파트를 잡는다");
        if (c.fs <= -2) return fail(static_cast<size_t>(c.cardLine[1]), "마찰 표를 가리키는 접촉(FS " + std::to_string(static_cast<int>(c.fs)) + ")은 받지 않는다");
        if (!row(static_cast<size_t>(c.cardLine[0]), schemaOf(side(c.ssid, c.sstyp) + " " + side(c.msid, c.mstyp) + " S. S. S0 S0 S. S."))) return false;
        if (!row(static_cast<size_t>(c.cardLine[1]), schemaOf("S. S. S:d S:p S. S. S:t S:t"))) return false;
        if (!row(static_cast<size_t>(c.cardLine[2]), schemaOf("S. S. S:l S:l S. S. S. S."))) return false;
        for (size_t k = 0; k < c.optLines.size(); ++k)   // Card A 의 셋째 칸은 LCIDAB · Card C 의 여덟째 칸은 CID_RCF(좌표계)
            if (!row(static_cast<size_t>(c.optLines[k]), schemaOf(k == 0 ? "S! S! S~C S! S! S! S! S!" : k == 2 ? "S! S! S! S! S! S! S! S0" : "S! S! S! S! S! S! S! S!"))) return false;
        return true;
    }
};

std::string Fragment::at(size_t line) const {
    size_t k = 0;
    while (k + 1 < files_.size() && files_[k + 1].first <= line) ++k;
    return (files_.empty() ? std::string() : files_[k].second + " ") + "line " + std::to_string(line - (files_.empty() ? 0 : files_[k].first) + 1);
}

bool Fragment::read(const std::vector<File>& files, std::string& why) {
    int fw = 8;
    for (const File& file : files) {
        std::vector<std::string> ls = file.lines;
        for (auto& l : ls) while (!l.empty() && (l.back() == '\r' || l.back() == '\n')) l.pop_back();
        if (!ls.empty() && ls[0].rfind("\xEF\xBB\xBF", 0) == 0) ls[0].erase(0, 3);
        ls.resize(std::min(ls.size(), deckscan::firstEndLine(ls)));
        for (const auto& l : ls) {
            const std::string t = deckscan::trim(l);
            if (t.empty() || t[0] == '$') continue;
            if (!deckscan::isKeywordLine(l)) { why = file.name + " — 키워드로 시작하지 않는 파일이다"; return false; }
            break;
        }
        const int w = deckFieldWidth(ls);
        if (!files_.empty() && w != fw) { why = file.name + " — 정수 칸 폭(" + std::to_string(w) + ")이 첫 파일(" + std::to_string(fw) + ")과 다르다. 같은 폭으로 내보낸 두 파일을 준다"; return false; }
        fw = w;
        files_.push_back({lines_.size(), file.name});
        lines_.insert(lines_.end(), ls.begin(), ls.end());
    }

    std::map<std::string, std::string> refused;
    for (const auto& l : lines_)
        if (deckscan::isKeywordLine(l)) {
            const std::string kw = deckscan::kwBare(deckscan::keywordToken(l));
            const std::string r = refusal(kw);
            if (!r.empty()) refused.emplace(kw, r);
        }
    if (!refused.empty()) {
        why = "조각에 넣을 수 없는 카드가 있다";
        size_t n = 0;
        for (const auto& [kw, r] : refused) if (++n <= 10) why += "\n  " + kw + " — " + r;
        if (n > 10) why += "\n  … 외 " + std::to_string(n - 10) + " 가지";
        return false;
    }

    std::map<size_t, std::vector<std::pair<std::vector<size_t>, ElemFamily>>> cards;   // 키워드 줄 → 요소 카드
    size_t bad = kBlank, kwAt = 0, seen = 0;
    forEachElementCard(lines_, [&](const ElementCardView& c) {
        for (; seen < c.own->front(); ++seen) if (deckscan::isKeywordLine(lines_[seen])) kwAt = seen;
        cards[kwAt].push_back({*c.own, c.family});
    }, [&](size_t line, const std::string&) { bad = std::min(bad, line); });
    if (bad != kBlank) { why = at(bad) + " 요소 카드의 줄 수를 알 수 없다"; return false; }
    std::map<int, ContactDef> contacts;
    for (const auto& c : ct_parseContacts(lines_, fw)) contacts[c.startLine] = c;

    Reader r{*this, why};
    for (size_t i = 0; i < lines_.size(); ++i) {
        if (!deckscan::isKeywordLine(lines_[i])) continue;
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(lines_[i]));
        if (skipped(kw)) continue;
        blocks_.push_back({});
        Block& b = blocks_.back();
        b.kwLine = i;
        b.kw = kw;
        b.fw = keywordFieldWidth(lines_[i], fw);
        r.b = &b;
        r.q = 0;
        r.data.clear();
        for (size_t j = i + 1; j < lines_.size() && !deckscan::isKeywordLine(lines_[j]); ++j)
            if (lines_[j].empty() || lines_[j][0] != '$') r.data.push_back(j);
        const std::string k = untitled(kw);
        const bool titled = k != kw;
        bool ok = true;
        if (k == "*NODE") ok = r.nodes();
        else if (elementKeyword(kw)) ok = r.elements(cards[i]);
        else if (k == "*PART") ok = r.part();
        else if (k.rfind("*PART_COMPOSITE", 0) == 0) ok = r.composite();
        else if (k == "*SECTION_SOLID" || k == "*SECTION_SHELL") ok = r.section(k == "*SECTION_SHELL", titled);
        else if (k == "*HOURGLASS") ok = r.each("S#H S*", titled);
        else if (k.rfind("*SET_PART", 0) == 0) ok = r.list('p', "S@P S@P S@P S@P S@P S@P S@P S@P", titled);
        else if (k.rfind("*SET_NODE", 0) == 0) ok = r.list('n', "S@N S@N S@N S@N S@N S@N S@N S@N", titled);
        else if (k == "*SET_SEGMENT") ok = r.list('s', "S@N S@N S@N S@N S! S! S! S!", titled);
        else if (k.rfind("*SET_S", 0) == 0) ok = r.list(k.rfind("*SET_SHELL", 0) == 0 ? 'e' : 'h', "S@E S@E S@E S@E S@E S@E S@E S@E", titled);
        else if (k == "*DEFINE_CURVE") ok = r.curve(titled);
        else if (k == "*DEFINE_FUNCTION") ok = titled ? r.here("_TITLE 이 붙은 *DEFINE_FUNCTION 은 없다") : r.function();
        else if (k.rfind("*INITIAL_STRESS_", 0) == 0) ok = r.stress(k);
        else if (k.rfind("*INITIAL_FOAM", 0) == 0) {
            if (k.find("_RAMP") != std::string::npos) ok = r.take("S.");
            const Schema& s = schemaOf("I@N RP RP RP");
            while (ok && r.more()) ok = r.take(s);
        } else if (k == "*MAT_ADD_THERMAL_EXPANSION") ok = r.each("S@P S~C S. S~C S. S~C S. S.", titled);   // 첫 칸이 PID 다
        else if (k == "*MAT_ADD_EROSION") ok = r.erosion(titled);
        else if (contactKeyword(kw)) ok = r.contact(contacts[static_cast<int>(i)]);
        else ok = r.material(k, titled);
        if (!ok) return false;
    }
    if (defs_[kNode].empty() || defs_[kElem].empty() || defs_[kPart].empty()) { why = "조각에 절점 · 요소 · 파트가 모두 있어야 한다"; return false; }
    r.b = nullptr;
    for (const auto& [key, at] : r.firstRef)
        if (key.first.first == kSet ? !sets_.count({key.first.second, key.second}) : !defs_[static_cast<size_t>(key.first.first)].count(key.second)) {
            why = this->at(at) + " — " + (key.first.first == kSet ? cardids::label(key.first.second) : catLabel(key.first.first)) + " " + std::to_string(key.second) + " 을 가리키는데 조각 안에 없다. 덱의 같은 번호를 가리키게 되어 넣지 않는다";
            return false;
        }
    return true;
}

// ── 쓰기 ─────────────────────────────────────────────────────────────────────
std::string fitReal(double v, int width, int digits) {
    if (v == 0) return "0.0";
    auto text = [&](int p) {
        char buf[48];
        std::snprintf(buf, sizeof(buf), "%.*g", p, v);
        std::string s = buf;
        const size_t e = s.find('e');
        if (e == std::string::npos) return s.find('.') == std::string::npos ? s + ".0" : s;
        size_t z = e + 2;                                  // 지수의 앞 0 을 뺀다(1e-05 → 1.0e-5)
        while (z + 1 < s.size() && s[z] == '0') ++z;
        const std::string head = s.substr(0, e);
        return head + (head.find('.') == std::string::npos ? ".0" : "") + s.substr(e, 2) + s.substr(z);
    };
    for (const int room : {width - 1, width})              // 앞에 빈칸 하나를 남긴다 — 붙은 칸을 공백으로 가르는 읽기도 읽게
        for (int p = digits; p >= (room < width ? 6 : 5); --p)
            if (const std::string s = text(p); static_cast<int>(s.size()) <= room) return s;
    // %g 는 0.0001 까지 소수 꼴로 적고 지수에 두 자리를 쓴다 — 10 칸에 -0.00087815 · -1.2345e-10 이 11 자라 다섯 자리를 못 지킨다. 지수 꼴(-8.7815e-4), 그래도 길면
    // 소수점을 뺀 꼴(-12345e-14 — 칸의 끝에 소수점이 있는 것으로 읽힌다)로 적는다
    for (const bool dot : {true, false})
        for (int p = digits; p >= 5; --p) {
            char buf[48];
            std::snprintf(buf, sizeof(buf), "%.*e", p - 1, v);
            std::string head = buf;
            const size_t e = head.find('e');
            int power = std::atoi(head.c_str() + e + 1);
            head.resize(e);
            while (head.back() == '0') head.pop_back();
            if (head.back() == '.') head += '0';
            if (!dot) {
                const size_t at = head.find('.');
                power -= static_cast<int>(head.size() - at - 1);
                head.erase(at, 1);
            }
            if (const std::string s = head + "e" + std::to_string(power); static_cast<int>(s.size()) <= width) return s;
        }
    return {};
}

bool Fragment::place(const Placement& p, int deckFw, std::vector<std::string>& out, std::string& why) const {
    out.clear();
    auto turn = [&](const double x[3], double y[3]) {
        for (size_t r = 0; r < 3; ++r) {
            double s = 0, mag = 0;
            for (size_t c = 0; c < 3; ++c) { const double t = p.R[r * 3 + c] * x[c]; s += t; mag += std::fabs(t); }
            y[r] = std::fabs(s) < 1e-13 * mag ? 0.0 : s;
        }
    };
    auto factor = [&](char d) {
        switch (d) {
            case 'r': return p.M / (p.L * p.L * p.L);
            case 'p': return p.M / (p.L * p.T * p.T);
            case 'l': return p.L;
            case 't': return p.T;
            case 'q': return 1 / p.T;
            case 'd': return p.T / p.L;
            case 'm': return p.M / (p.L * p.L);
            case 'h': return p.L * p.L / (p.T * p.T);
            case 'k': return p.M * p.L / (p.T * p.T * p.T);
            case 'g': return p.M / (p.L * p.T * p.T * p.T);
            case 'e': return p.M * p.L * p.L / (p.T * p.T);
            case 'i': return p.M * p.M / (p.L * p.L * p.T * p.T * p.T);
        }
        return 1.0;
    };
    const bool move = p.turn || p.convert || p.at[0] != 0 || p.at[1] != 0 || p.at[2] != 0;
    for (const Block& b : blocks_) {
        const std::string where = at(b.kwLine) + " " + b.kw + " — ";
        if (p.turn && !b.noTurn.empty()) { why = where + b.noTurn + ". 돌려서 넣을 수 없다(angle 을 빼거나 앱에서 돌린 조각을 준다)"; return false; }
        if (move && !b.noMove.empty()) { why = where + b.noMove + ". 자리를 옮기면 그 점이 함께 가지 않는다(AOPT 2 의 벡터로 적은 조각을 준다)"; return false; }
        if (p.convert && !b.noUnits.empty()) { why = where + b.noUnits + ". 단위를 바꿔 넣을 수 없다(앱에서 덱과 같은 단위로 내보낸 조각을 준다)"; return false; }
        if (!b.noCurveShift.empty() && std::any_of(defs_[kCurve].begin(), defs_[kCurve].end(), [&](int v) { return p.id(kCurve, v) != v; })) { why = where + b.noCurveShift + ". 곡선 번호가 덱과 겹쳐 밀어야 하는데 이 카드는 함께 밀 수 없다(앱에서 곡선 번호를 바꿔 내보낸다)"; return false; }
        const int fw = b.fw >= 20 ? 20 : deckFw;                        // 넓은 꼴의 조각은 그 키워드만 넓게 둔다(`+`)
        if (b.kw == "*DEFINE_FUNCTION" && fw >= 20) { why = where + "LONG 덱에는 넣지 않는다(번호 칸의 폭을 확인하지 못했다)"; return false; }
        out.push_back(b.fw >= 20 && deckFw < 20 ? b.kw + "+" : b.kw);

        struct Work { std::vector<std::string> f; bool dirty = false; };
        std::vector<Work> work;                                         // 여는 묶음(P · V · T)이 닫힐 때까지 들고 있는 줄
        std::vector<const Row*> held;
        std::vector<std::pair<size_t, size_t>> open;                    // 묶음의 (줄 · 칸)
        double excl = 0;                                                // 파손 기준의 EXCL(첫 카드 둘째 칸) — 이 수와 같은 칸의 기준은 쓰지 않는다
        if (p.convert && b.kw.rfind("*MAT_ADD_EROSION", 0) == 0)
            for (const Row& row : b.rows) if (!row.schema->text && row.line != kBlank) { std::vector<std::string> f; split(lines_[row.line], *row.schema, b.fw, f); realOf(f[1], excl); break; }
        for (const Row& row : b.rows) {
            const std::string raw = row.line == kBlank ? std::string() : lines_[row.line];
            if (row.schema->text) { out.push_back(raw); continue; }
            Work w;
            split(raw, *row.schema, b.fw, w.f);
            work.push_back(std::move(w));
            held.push_back(&row);
            const size_t wi = work.size() - 1;
            const std::string rowAt = at(row.line == kBlank ? b.kwLine : row.line) + " " + b.kw + " — ";
            for (size_t k = 0; k < row.schema->cells.size(); ++k) {
                const SchemaCell& c = row.schema->cells[k];
                std::string& s = work[wi].f[k];
                if (c.cat >= 0) {
                    int v = 0;
                    if (s.empty() || !cards::flagInt(s, v) || v == 0) continue;
                    const long long to = v > 0 ? p.id(c.cat, v, c.dim) : -p.id(c.cat, -v, c.dim);
                    if (to == v) continue;
                    s = std::to_string(to);
                    work[wi].dirty = true;
                    if (std::llabs(to) > INT_MAX || static_cast<int>(s.size()) > widthOf(c.w, fw)) {
                        why = rowAt + catLabel(c.cat) + " 번호 " + s + " 이 " + std::to_string(widthOf(c.w, fw)) + " 칸에 들어가지 않는다 — 덱의 큰 번호를 낮추거나 I10=Y · LONG=Y 덱으로 준다";
                        return false;
                    }
                    continue;
                }
                if (c.role == '!' && p.convert && !zeroOrBlank(s)) { why = rowAt + std::to_string(k + 1) + " 번째 칸(" + s + ")의 단위를 바꾸지 못한다 — 앱에서 덱과 같은 단위로 내보낸 조각을 준다"; return false; }
                if (c.role == ':' && p.convert) {
                    double v = 0;
                    if (!realOf(s, v)) { why = rowAt + std::to_string(k + 1) + " 번째 칸(" + s + ")을 수로 읽지 못했다"; return false; }
                    if (v == 0 || std::fabs(v) >= 1e18 || factor(c.dim) == 1.0) continue;      // 1e20 은 「끝까지」 다
                    const std::string was = s;
                    s = fitReal(v * factor(c.dim), widthOf(c.w, fw), 10);
                    if (double to = 0; excl != 0 && realOf(s, to) && static_cast<float>(to) == static_cast<float>(excl)) {
                        why = rowAt + "단위를 바꾼 값(" + was + " → " + s + ")이 EXCL 과 같아진다 — 솔버는 EXCL 과 같은 기준을 쓰지 않는다(Vol_II 2-81). 앱에서 EXCL 을 다른 수로 적거나 덱과 같은 단위로 내보낸다";
                        return false;
                    }
                    if (s.empty()) { why = rowAt + "단위를 바꾼 값(" + was + " → " + std::to_string(v * factor(c.dim)) + ")이 " + std::to_string(widthOf(c.w, fw)) + " 칸에 들어가지 않는다 — LONG=Y 덱으로 주거나 앱에서 덱과 같은 단위로 내보낸다"; return false; }
                    work[wi].dirty = true;
                    continue;
                }
                if (c.role != 'P' && c.role != 'V' && c.role != 'T') continue;
                open.push_back({wi, k});
                if (open.size() < (c.role == 'T' ? 6u : 3u)) continue;
                double x[6] = {0, 0, 0, 0, 0, 0}, y[6] = {0, 0, 0, 0, 0, 0};
                for (size_t g = 0; g < open.size(); ++g)
                    if (!realOf(work[open[g].first].f[open[g].second], x[g])) { why = rowAt + "수로 읽지 못한 칸이 있다(" + work[open[g].first].f[open[g].second] + ")"; return false; }
                bool changed = p.turn;
                if (c.role == 'P') {
                    changed = move;
                    for (int g = 0; g < 3; ++g) x[g] *= p.L;
                    turn(x, y);
                    for (size_t g = 0; g < 3; ++g) y[g] += p.at[g];
                } else if (c.role == 'V') turn(x, y);
                else {
                    const double t[3][3] = {{x[0], x[3], x[5]}, {x[3], x[1], x[4]}, {x[5], x[4], x[2]}};
                    double rt[3][3], m[3][3];
                    for (size_t i = 0; i < 3; ++i) for (size_t j = 0; j < 3; ++j) { rt[i][j] = 0; for (size_t n = 0; n < 3; ++n) rt[i][j] += p.R[i * 3 + n] * t[n][j]; }
                    for (size_t i = 0; i < 3; ++i) for (size_t j = 0; j < 3; ++j) { m[i][j] = 0; for (size_t n = 0; n < 3; ++n) m[i][j] += rt[i][n] * p.R[j * 3 + n]; }
                    changed = p.turn || factor('p') != 1.0;
                    double mag = 0;
                    for (double v : x) mag += std::fabs(v);
                    const double z[6] = {m[0][0], m[1][1], m[2][2], m[0][1], m[1][2], m[0][2]};
                    for (size_t g = 0; g < 6; ++g) y[g] = std::fabs(z[g]) < 1e-13 * mag ? 0.0 : z[g] * factor('p');
                }
                for (size_t g = 0; changed && g < open.size(); ++g) {
                    Work& d = work[open[g].first];
                    const int cw = widthOf(held[open[g].first]->schema->cells[open[g].second].w, fw);
                    d.f[open[g].second] = fitReal(y[g], cw, cw >= 16 ? 12 : 10);
                    d.dirty = true;
                    if (d.f[open[g].second].empty()) { why = rowAt + "값이 칸에 들어가지 않는다"; return false; }
                }
                open.clear();
            }
            if (!open.empty()) continue;
            for (size_t i = 0; i < work.size(); ++i) {
                const Row& r = *held[i];
                const std::string src = r.line == kBlank ? std::string() : lines_[r.line];
                if (!work[i].dirty && b.fw == fw) { out.push_back(src); continue; }
                std::string line;
                size_t last = work[i].f.size();
                while (last > 0 && work[i].f[last - 1].empty()) --last;
                for (size_t k = 0; k < last; ++k) {
                    const SchemaCell& c = r.schema->cells[k];
                    if (c.w == 'A') { line += work[i].f[k]; continue; }
                    std::string s = work[i].f[k];
                    const int cw = widthOf(c.w, fw);
                    double v = 0;
                    if (static_cast<int>(s.size()) > cw && c.cat < 0 && realOf(s, v)) s = fitReal(v, cw, 12);   // 콤마 줄 · 넓은 칸에서 온 긴 실수
                    if (static_cast<int>(s.size()) > cw || (s.empty() && !work[i].f[k].empty())) {
                        why = at(r.line == kBlank ? b.kwLine : r.line) + " " + b.kw + " — 값 " + work[i].f[k] + " 이 " + std::to_string(cw) + " 칸에 들어가지 않는다";
                        return false;
                    }
                    line += std::string(static_cast<size_t>(cw) - s.size(), ' ') + s;
                }
                out.push_back(line);
            }
            work.clear();
            held.clear();
        }
    }
    return true;
}

}  // namespace fragment
}  // namespace KooRemapper
