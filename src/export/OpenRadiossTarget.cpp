// OpenRadioss 대상 — starter 가 LS-DYNA 덱을 직접 읽는다. 읽히는 카드는 그대로 두고, 거절당하거나 말없이 버려지는 카드는 빼고(주석 한 줄), 다르게 읽히는 카드는 같은 뜻으로 고쳐 적은 .k 를 쓴다
//
// 근거는 rules/openradioss.inc(키워드) · rules/openradioss_fields.inc(칸)에 있다 — starter 0809b7b(2025-11-07) 를 말뭉치와 작은 덱으로 잰 것이다.
// 여기서 하는 고쳐 쓰기는 열다섯이다.
//   ① 절점 · 요소 줄이 표준 칸에 안 맞으면 다시 적는다 — starter 는 어긋난 셸을 오류 없이 버리고(rc 0) 어긋난 좌표를 0 으로 읽는다.
//      첫 절점과 겹친 삼각 셸(n1 n2 n3 n1)은 겹친 절점을 셋째 · 넷째로 돌린다(starter 오류 22). 10 절점 사면체의 N8 ~ N10 은 starter 가 읽는 차례로
//      바꾼다 — 그대로면 중간절점이 다른 변에 붙어 rc 0 으로 질량이 30 % 줄었다(단위 사면체 · 재 봄)
//   ② 쉼표 사이가 빈 칸을 0 으로 채우고(starter 는 `1,,2` 를 오류 100104 로 거절한다 — LS-DYNA 에서 빈 칸 = 0 = 기본값), 블록 끝의 빈 줄을 뗀다
//      (starter 는 빈 줄을 0 인 카드로 읽어 절점 · 곡선이 오류 56 · 156 이 된다)
//   ③ 거절당하는 접촉 이름을 받는 이름으로 바꾼다(kRename)
//   ④ 시간 곡선이 해석 끝보다 먼저 끝나면 0 인 점을 잇는다 — LS-DYNA 는 곡선이 끝나면 0, OpenRadioss 는 마지막 두 점의 직선을 잇는다.
//      강제 운동의 BIRTH 는 곡선을 그만큼 뒤로 민 새 곡선으로 옮긴다 — LS-DYNA 는 가로축을 밀고 OpenRadioss 는 밀지 않는다
//   ⑤ 강체 절점이 섞인 SPC · 강제 운동 세트를 가른다 — 변환기가 섞인 세트를 강체 몫으로 갈아치워 나머지 절점의 구속이 사라진다
//   ⑥ 절점 카드의 구속 칸(TC · RC)을 *BOUNDARY_SPC_SET 으로 옮긴다 — starter 는 그 칸을 읽지 않는다
//   ⑦ *LOAD_SHELL_SET 을 세그먼트 세트의 압력으로 옮긴다 — starter 가 「면이 없다」(오류 3066)로 멈춘다
//   ⑧ *PART — 상태식을 쓰지 않는 파트의 EOSID 를 0 으로(오류 824 · 3046), 요소가 없고 재질이나 섹션도 없는 파트는 뺀다(오류 178 · 179)
//   ⑨ *PART_COMPOSITE — 층 카드의 빈 칸을 0 으로 채운다(빈 TMID 칸 뒤의 층이 rc 0 으로 사라진다). 탄성 재질의 층은 항복이 1e20 인 탄소성 사본을
//      가리키게 한다 — 적층 섹션(/PROP/TYPE51)은 LAW1 을 받지 않는다(오류 658). 한 재질 셸로 견주면 같은 답이다(재 봄)
//   ⑩ *MAT_GENERAL_VISCOELASTIC → *MAT_HYPERELASTIC_RUBBER(N 0) — 그대로면 LAW42 가 되어 전단이 17 ~ 30 % 뻣뻣하고 부피 강성이 두 배다. 바꾼 꼴은
//      한 요소로 손식과 0.12 % 안에서 맞는다(재질 조사 one/v77h · v77h2 · v77hv)
//   ⑪ 터무니없이 단단한 재질(대개 단위가 다른 바닥)이 있으면 벌점 접촉의 SOFT 를 1 로 — 그대로면 닿자마자 발산한다(softStiffness)
//   ⑫ 받지 않는 재질은 같은 번호의 탄성 재질로, 받지 않는 솔리드 섹션(PERI · EFG · SPG)은 여느 솔리드(ELFORM 1)로 — 그대로 빼면 파트가 비어 멈춘다
//      (오류 178 · 179). 값은 ExportMaterials.h 가 읽는다(사용자 결정 2026-12-22)
//   ⑬ 흐르는 파트(ALE · 오일러)는 파트 · 요소와 그 파트만 가리키는 접촉까지 뺀다(같은 결정 — 재질 없이 메시만 남기면 starter 가 멈춘다)
//   ⑭ 암시 · 열 덱이면 *CONTROL_TERMINATION · *CONTROL_TIMESTEP 을 뺀다 — 그대로면 준정적 덱이 명시 해석으로 돈다.
//      끝 시각이 없으면 starter 의 engine 파일에 /RUN 이 없어 engine 이 멈춘다(재 봄)
//   ⑮ 깨지는 접착(접촉의 TIEBREAK · *CONSTRAINED_TIED_NODES_FAILURE)은 깨지지 않는 묶음으로 적는다(사용자 결정 2026-12-22) — 그대로면 접촉은 묶임이
//      말없이 사라지고, 뒤엣것은 모르는 이름이라 멈춘다
#include "export/ExportMaterials.h"
#include "export/ExportTarget.h"

#include "commands/contact_helpers.h"   // ct_parseContacts — 접촉 카드 자리의 정본
#include "commands/kw_util.h"           // kw_setField — 칸 하나를 제자리에서
#include "parser/CardCut.h"
#include "parser/CarryoverPlan.h"        // integralField · realField — 덱 정수 · 실수 칸 한 규칙
#include "parser/ElementCardLayout.h"
#include "parser/NewNodeRefs.h"          // realField — 실수 하나를 칸에
#include "util/MidNodeOrder.h"           // midorder::tet10Edges
#include "util/StrictJson.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <map>
#include <set>
#include <unordered_map>
#include <unordered_set>

namespace KooRemapper {
namespace solver_export {
namespace {

const Rule kRules[] = {
#include "rules/openradioss.inc"
};

struct LostField {
    const char* key;
    int row, col;
    const char* name;
    double ok;      // 0 말고도 그대로 둬도 되는 값(기본값)
    int period;     // 한 블록에 여러 벌이면 한 벌의 줄 수, 아니면 0
};
const LostField kLost[] = {
#include "rules/openradioss_fields.inc"
};

// 거절당하는 접촉 이름 → 받는 이름(긴 것부터 본다). 꼬리(_ID · _MPP)는 남긴다
const std::pair<const char*, const char*> kRename[] = {
    {"*CONTACT_FORMING_ONE_WAY_SURFACE_TO_SURFACE", "*CONTACT_AUTOMATIC_ONE_WAY_SURFACE_TO_SURFACE"},
    {"*CONTACT_FORMING_SURFACE_TO_SURFACE", "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE"},
    {"*CONTACT_ONE_WAY_SURFACE_TO_SURFACE", "*CONTACT_AUTOMATIC_ONE_WAY_SURFACE_TO_SURFACE"},
    {"*CONTACT_SURFACE_TO_SURFACE", "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE"},
    {"*CONTACT_SINGLE_SURFACE", "*CONTACT_AUTOMATIC_SINGLE_SURFACE"},
};

// 풀이의 뜻은 없지만(ignored) 남겨 두는 출력 요청 — starter 가 /TFILE · /ANIM · /TH 로 받는 것(convertcards.cxx:79-140 · 412-1029)
const char* const kKeep[] = {
    "*DATABASE_ABSTAT", "*DATABASE_BNDOUT", "*DATABASE_ELOUT", "*DATABASE_GLSTAT", "*DATABASE_JNTFORC", "*DATABASE_MATSUM", "*DATABASE_NCFORC",
    "*DATABASE_NODFOR", "*DATABASE_NODOUT", "*DATABASE_RBDOUT", "*DATABASE_RCFORC", "*DATABASE_RWFORC", "*DATABASE_SECFORC", "*DATABASE_SPCFORC",
    "*DATABASE_SWFORC", "*DATABASE_TPRINT", "*DATABASE_BINARY_D3PLOT", "*DATABASE_BINARY_D3DUMP", "*DATABASE_BINARY_INTFOR", "*DATABASE_EXTENT_BINARY",
    "*DATABASE_HISTORY_NODE", "*DATABASE_HISTORY_NODE_SET", "*DATABASE_NODAL_FORCE_GROUP", "*TITLE",
};

bool starts(const std::string& s, const char* head) { return s.rfind(head, 0) == 0; }
bool endsWith(const std::string& s, const char* tail) {
    const size_t n = std::strlen(tail);
    return s.size() >= n && s.compare(s.size() - n, n, tail) == 0;
}
std::string bare(std::string kw) {
    for (const char* t : {"_TITLE", "_ID"}) if (endsWith(kw, t)) kw.resize(kw.size() - std::strlen(t));
    return materialName(kw);
}
long long intOf(const std::vector<std::string>& f, size_t i) {
    long long v = 0;
    return i < f.size() && carryover::integralField(f[i], v) ? v : 0;
}
bool numOf(const std::vector<std::string>& f, size_t i, double& v) { return i < f.size() && carryover::realField(deckscan::trim(f[i]), v); }
double realOf(const std::vector<std::string>& f, size_t i) { double v = 0; return numOf(f, i, v) ? v : 0.0; }
std::string i10(long long v) {
    const std::string s = std::to_string(v);
    return std::string(s.size() < 10 ? 10 - s.size() : 0, ' ') + s;
}

class OrWriter : public Writer {
public:
    explicit OrWriter(const Model& m) : m_(m), out_(m.deck.blocks.size()) {}
    std::string plan(Ledger& led) override;
    void emit(std::ostream& out, const std::vector<std::string>& head) override;
    std::string detailJson() const override;

private:
    struct Out {
        bool keep = false;
        bool changed = false;              // 참이면 text, 거짓이면 덱의 줄 그대로
        bool whole = false;                // 블록을 통째로 새로 적었다 — 덱의 줄 자리로 더 고치지 않는다
        std::vector<std::string> text;
        std::vector<char> cut;             // 참인 줄은 적지 않는다(비었으면 뺄 줄이 없다) — text 나 덱의 줄 차례
        std::string note;                  // 뺀 카드 자리에 남기는 주석
    };
    const Model& m_;
    std::vector<Out> out_;
    std::vector<std::string> added_;       // 새로 지은 카드(끝에 붙인다)
    std::vector<std::string> rewrites_;    // 보고 — 무엇을 고쳐 적었나
    std::vector<int> noMaterial_, noSection_;   // 덱에 카드가 아예 없는 파트
    std::map<std::pair<int, int>, std::vector<int>> held_;   // 절점 카드의 (TC, RC) → 절점
    std::unordered_map<int, size_t> lastNode_;    // 두 번 넘게 적은 절점 → 마지막 줄(겹침이 없으면 비어 있다)
    std::set<long long> coords_;           // 덱의 좌표계 번호
    std::set<long long> follower_;         // *CONSTRAINED_INTERPOLATION 의 종속 절점
    std::map<int, std::vector<uint32_t>> quad_;   // 블록 → 2차 셸 · 20 절점 육면체(Model::elems 차례)
    MaterialPlan mat_;                     // 탄성으로 대신할 재질 · 뺄 파트(흐르는 것)
    std::set<int> flow_;                   // 흐르는 파트 — 요소가 없는 것까지
    std::map<int, std::set<int>> plies_;   // *PART_COMPOSITE 블록 → 덱의 층 재질
    std::map<int, int> plastic_;           // 탄성 재질 → 적층의 층이 쓸 탄소성 사본
    std::map<std::pair<int, std::string>, std::string> vars_;   // (파일 차례 — 전역은 -1, 변수 이름) → 값. *PARAMETER · *PARAMETER_LOCAL
    int stiff_ = 0;                        // 터무니없이 단단한 재질(stiffMaterial)
    bool modelOnly_ = false;               // 명시로 푸는 덱이 아니다 — 해석 설정과 끝 시각을 뺀다
    bool onePoint_ = false;                // 셸 초기 응력이 면 안 한 점(NPLANE 1)이다
    int nextSet_ = 0, nextCurve_ = 0, nextMat_ = 0, unitCurve_ = 0;

    const std::vector<std::string>& L() const { return m_.deck.lines; }
    const Block& B(size_t b) const { return m_.deck.blocks[b]; }
    int width(size_t b) const { return keywordFieldWidth(L()[B(b).begin], m_.deck.fieldWidth) >= 20 ? 20 : 10; }
    std::vector<std::string> cut(size_t b, size_t line) const { return cardcut::cut(L()[line], width(b)).f; }
    const Material* material(int mid) const { const auto it = m_.materials.find(mid); return it == m_.materials.end() ? nullptr : &it->second; }
    bool elastic(int mid) const { const Material* k = material(mid); return k && (k->name == "*MAT_ELASTIC" || mat_.elastic.count(mid)); }   // 낸 파일에서 탄성 재질인가

    // 정수 칸 — 수이거나 정수 변수(&이름). 못 읽으면 0
    int idOf(const std::vector<std::string>& f, size_t i, size_t line) const {
        const std::string t = i < f.size() ? deckscan::upper(deckscan::trim(f[i])) : std::string();
        if (t.empty() || t[0] != '&') return static_cast<int>(intOf(f, i));
        for (const int file : {m_.deck.origin[line].first, -1})
            if (const auto it = vars_.find({file, t.substr(1)}); it != vars_.end()) return static_cast<int>(intOf({it->second}, 0));
        return 0;
    }

    // 자료 줄(주석 뺌 · 빈 줄은 카드 · 끝의 빈 줄 뺌)
    std::vector<size_t> dataOf(size_t b) const {
        std::vector<size_t> d;
        for (size_t j = B(b).begin + 1; j < B(b).end; ++j) if (!cardcut::isCommentLine(L()[j])) d.push_back(j);
        while (!d.empty() && cardcut::isBlank(L()[d.back()])) d.pop_back();
        return d;
    }
    // 제목 · ID 줄을 뺀 카드 줄
    std::vector<size_t> cardsOf(size_t b) const {
        std::vector<size_t> d = dataOf(b);
        const std::string& kw = B(b).keyword;
        if (!d.empty() && kw != "*PART" && (endsWith(kw, "_TITLE") || endsWith(kw, "_ID"))) d.erase(d.begin());
        return d;
    }
    std::vector<std::string>& textOf(size_t b) {
        Out& o = out_[b];
        if (!o.changed) {
            o.changed = true;
            o.text.assign(L().begin() + static_cast<std::ptrdiff_t>(B(b).begin), L().begin() + static_cast<std::ptrdiff_t>(B(b).end));
        }
        return o.text;
    }
    const std::string& lineNow(size_t b, size_t line) const { return out_[b].changed ? out_[b].text[line - B(b).begin] : L()[line]; }
    std::string& lineOf(size_t b, size_t line) { return textOf(b)[line - B(b).begin]; }
    void addCards(std::vector<std::string> v) {
        if (m_.deck.fieldWidth >= 20) widenGeneratedCards(v, m_.deck.fieldWidth);
        added_.insert(added_.end(), v.begin(), v.end());
    }

    struct Curve { double sfa = 1, sfo = 1, offa = 0, offo = 0; std::vector<std::pair<double, double>> pt; bool ok = true; };
    Curve curveOf(size_t b) const;
    void lostFields(size_t b, Ledger& led);
    void sectionNotes(size_t b, Ledger& led);
    void meshLines(size_t b, Ledger& led);
    bool tet10Order(std::vector<std::string>& tok) const;
    const Node* nodeLine(const std::string& l, int iw, std::vector<std::string>& f, bool& same) const;
    void quadratic(size_t b, Ledger& led);
    void variables(Ledger& led);
    void composite(size_t b, Ledger& led);
    void prony(size_t b, Ledger& led);
    void freeBlanks(size_t b);
    void renameContact(size_t b);
    void unbreakable(size_t b, Ledger& led);
    void leaveOut(size_t b, const std::string& note) { out_[b].keep = false; out_[b].note = "$ [export_solver] left out: " + B(b).keyword + " (" + std::to_string(B(b).line) + ") - " + note; }
    bool setInDeck(Set::Kind kind, int sid) const;
    void softStiffness(size_t b, Ledger& led);
    int stiffMaterial() const;
    void timeCurves(Ledger& led);
    void rigidSets(Ledger& led);
    void otherNotes(size_t b, Ledger& led);
    void missingSet(size_t b, Ledger& led);
    void simplifiedRubber(size_t b, Ledger& led);
    void shellPressure(Ledger& led);
    void substitute(size_t b, const Material& k, Ledger& led);
    void solidSection(size_t b, Ledger& led);
    void leaveOutFlow(Ledger& led);
    std::string checkParts(Ledger& led);
    void addNodeSet(int sid, const std::string& title, const std::vector<int>& ids);
};

// ── 읽지 않는 칸 ────────────────────────────────────────────────────────────

void OrWriter::lostFields(size_t b, Ledger& led) {
    const std::string kw = bare(starts(B(b).keyword, "*CONTACT_") ? lineNow(b, B(b).begin) : B(b).keyword);   // 접촉은 고쳐 적은 이름으로 본다(renameContact)
    std::map<int, size_t> contactRow;
    std::vector<size_t> rows;
    if (starts(kw, "*CONTACT_")) {
        const std::vector<std::string> own(L().begin() + static_cast<std::ptrdiff_t>(B(b).begin), L().begin() + static_cast<std::ptrdiff_t>(B(b).end));
        const auto c = ct_parseContacts(own);
        if (c.empty()) return;
        for (int k = 0; k < 3; ++k) if (c[0].cardLine[k] >= 0) contactRow[k] = B(b).begin + static_cast<size_t>(c[0].cardLine[k]);
        if (c[0].layoutKnown)
            for (size_t k = 0; k < c[0].optLines.size(); ++k) contactRow[10 + static_cast<int>(k)] = B(b).begin + static_cast<size_t>(c[0].optLines[k]);
    } else rows = B(b).keyword == "*PART" ? dataOf(b) : cardsOf(b);
    std::string list;
    std::set<std::string> said;
    for (const LostField& f : kLost) {
        const size_t n = std::strlen(f.key);
        if (f.key[n - 1] == '*' ? kw.compare(0, n - 1, f.key, n - 1) != 0 : kw != f.key) continue;
        auto look = [&](size_t line) {
            double v = 0;
            const auto c = cut(b, line);
            if (!numOf(c, static_cast<size_t>(f.col), v) || v == 0 || (f.ok != 0 && v == f.ok) || (f.ok >= 1e20 && v >= f.ok)) return;
            if (said.insert(f.name).second) list += (list.empty() ? "" : " · ") + std::string(f.name) + " " + deckscan::trim(c[static_cast<size_t>(f.col)]);
        };
        if (starts(kw, "*CONTACT_")) {
            const auto it = contactRow.find(f.row);
            if (it != contactRow.end()) look(it->second);
        } else
            for (size_t r = static_cast<size_t>(f.row); r < rows.size(); r += f.period ? static_cast<size_t>(f.period) : rows.size()) look(rows[r]);
    }
    if (!list.empty()) led.mark(static_cast<int>(b), Cls::Approx, "starter 가 읽지 않는 칸이 있다 — " + list);
}

// 섹션 — 요소 식이 무엇이 되나(convertprops.cxx:329-460 · 583-786)
void OrWriter::sectionNotes(size_t b, Ledger& led) {
    const std::string kw = bare(B(b).keyword);
    if (kw != "*SECTION_SOLID" && kw != "*SECTION_SHELL") return;
    const auto rows = cardsOf(b);
    const size_t step = kw == "*SECTION_SHELL" ? 2 : 1;
    for (size_t r = 0; r < rows.size(); r += step) {
        const auto f = cut(b, rows[r]);
        const long long ef = intOf(f, 1);
        const std::string e = "ELFORM " + std::to_string(ef);
        if (kw == "*SECTION_SOLID") {
            if (ef == 48) {
                lineOf(b, rows[r]) = kw_setField(L()[rows[r]], width(b), width(b), "1");
                led.mark(static_cast<int>(b), Cls::Dropped, "페리다이나믹스 정식은 옮겨지지 않는다 — ELFORM 1 로 적었다");
                rewrites_.push_back("*SECTION_SOLID " + std::to_string(intOf(f, 0)) + " 의 ELFORM 48 을 1 로");
            }
            if (ef == -1 || ef == -2) {     // 그대로 두면 감차 적분(-1 → Isolid 24 · -2 → 1)으로 떨어진다
                lineOf(b, rows[r]) = kw_setField(L()[rows[r]], width(b), width(b), "2");
                rewrites_.push_back("*SECTION_SOLID " + std::to_string(intOf(f, 0)) + " 의 ELFORM " + std::to_string(ef) + " 을 2 로");
            }
            led.mark(static_cast<int>(b), Cls::Approx,
                     ef == 0 || ef == 1 || ef == 48 ? e + " 은 Isolid 24(감차 적분 · 물리 안정화)가 된다"
                     : ef == -1 || ef == -2         ? e + " 을 2 로 적어 Isolid 18(2×2×2 적분)이 되게 했다 — 전단 잠김을 줄인 식은 아니다"
                     : ef == 2 || ef == 3           ? e + " 은 Isolid 18(2×2×2 적분)이 된다"
                     : ef == 5 || ef == 11 || ef == 12 ? e + "(ALE)은 메시를 따라 움직이는 보통 요소(Isolid 1)가 된다 — 물질이 메시를 지나 흐르지 않는다"
                                                    : e + " 은 OpenRadioss 기본 식(육면체 Isolid 1 · 사면체 Itetra 기본)이 된다");
            if (ef == 5 || ef == 11 || ef == 12) led.mark(static_cast<int>(b), Cls::Dropped, "ALE 는 옮겨지지 않는다");
            if (ef == 13 || ef == 60)
                led.mark(static_cast<int>(b), Cls::Approx, e + " 의 " + (ef == 13 ? "절점" : "면") + " 압력 평균이 없는 한 점 사면체가 된다 — 고무 · 소성처럼 부피가 거의 변하지 않는 재질에서 뻣뻣해진다");
            led.mark(static_cast<int>(b), Cls::Approx, "체적 점성 기본값이 qa 1.1 · qb 0.05 다(LS-DYNA 기본 1.5 · 0.06)");
            continue;
        }
        if (ef == 16 && onePoint_) {
            led.mark(static_cast<int>(b), Cls::Approx, "ELFORM 16 이 한 점 Ishell 24 가 된다 — 셸 초기 응력이 면 안 한 점(NPLANE 1)이라 완전 적분으로 적으면 starter 가 멈춘다(오류 26)");
        } else if (ef == 16) {      // 완전 적분 — 그대로 두면 한 점 QEPH(24)가 되고 -16 이면 완전 적분(12)이 된다(convertprops.cxx:718-723)
            lineOf(b, rows[r]) = kw_setField(L()[rows[r]], width(b), width(b), "-16");
            rewrites_.push_back("*SECTION_SHELL " + std::to_string(intOf(f, 0)) + " 의 ELFORM 16 을 -16 으로");
        }
        if (ef != 16 || !onePoint_)
            led.mark(static_cast<int>(b), Cls::Approx, ef == 16 ? std::string("ELFORM 16 을 -16 으로 적어 완전 적분 Ishell 12 가 되게 했다")
                                                              : e + " 은 Ishell " + (ef == 9 || ef == -16 || ef == 20 || ef == 21 || ef == 26 ? "12" : "24") + " 가 된다");
        const double shrf = realOf(f, 2);
        if (std::fabs(shrf - 5.0 / 6.0) > 1e-3)
            led.mark(static_cast<int>(b), Cls::Approx, "전단 보정 계수는 덱의 값(빈 칸이면 1)이 아니라 5/6 이 된다");
        if (r + 1 < rows.size()) {
            const auto t = cut(b, rows[r + 1]);
            const double t1 = realOf(t, 0);
            for (size_t k = 1; k < 4; ++k)
                if (const double v = realOf(t, k); v != 0 && v != t1) { led.mark(static_cast<int>(b), Cls::Approx, "두께는 T1 하나만 쓰인다 — T2 ~ T4 가 다르다"); break; }
        }
    }
}

// ── 절점 · 요소 줄 ──────────────────────────────────────────────────────────

// 줄의 낱말마다 [처음, 끝). 정수 칸 폭 w 로 잘랐을 때 어긋났나 — 앞에 빈 칸이 있거나, 한 칸에 낱말이 둘이거나, 칸을 넘는 낱말이 칸 끝에서 끝나지 않는다
// (칸이 꽉 차 붙어 쓴 번호는 칸 끝에서 끝난다)
std::vector<std::pair<size_t, size_t>> wordsOf(const std::string& l) {
    std::vector<std::pair<size_t, size_t>> v;
    for (size_t p = l.find_first_not_of(" \t"); p != std::string::npos; p = l.find_first_not_of(" \t", p)) {
        const size_t q = std::min(l.find_first_of(" \t", p), l.size());
        v.push_back({p, q});
        p = q;
    }
    return v;
}
bool shifted(const std::vector<std::pair<size_t, size_t>>& word, size_t w, bool gapOk) {
    size_t next = 0;                                  // 아직 쓰지 않은 첫 칸
    for (const auto& [p, q] : word) {
        const size_t a = p / w, b = (q - 1) / w;
        if (a < next || (!gapOk && a > next)) return true;
        if (a != b && q % w != 0) return true;
        next = b + 1;
    }
    return false;
}

// *NODE 한 줄이 어느 절점인가 — 표준 칸으로 읽은 것이 리더의 절점과 같으면 same, 칸이 밀렸으면 빈칸 낱말로 읽은 것. f 는 읽은 칸(번호 · 좌표 · TC · RC)
const Node* OrWriter::nodeLine(const std::string& l, int iw, std::vector<std::string>& f, bool& same) const {
    const int rw = realFieldWidth(iw);
    auto hit = [&](const std::vector<std::string>& c) -> const Node* {       // 네 칸이 모두 수(빈 칸은 0)인가 → 그 번호의 절점
        double v = 0;
        for (size_t k = 0; k < 4 && k < c.size(); ++k) if (!c[k].empty() && !carryover::realField(c[k], v)) return nullptr;
        return m_.node(static_cast<int>(intOf(c, 0)));
    };
    auto at = [&](const Node* n, const std::vector<std::string>& c) { return n && realOf(c, 1) == n->x && realOf(c, 2) == n->y && realOf(c, 3) == n->z; };
    std::vector<std::string> word;
    if (l.find(',') != std::string::npos) word = cardcut::cut(l, 10).f;
    else {
        f.clear();
        for (size_t p = 0, k = 0; p < l.size() && k < 6; ++k) { const size_t w = static_cast<size_t>(k >= 1 && k <= 3 ? rw : iw); f.push_back(deckscan::trim(l.substr(p, w))); p += w; }
        for (const auto& [p, q] : wordsOf(l)) word.push_back(l.substr(p, q - p));
    }
    const Node *a = f.empty() ? nullptr : hit(f), *b = hit(word);
    same = at(a, f);
    if (l.find(',') != std::string::npos) { f = word; same = at(b, word); a = nullptr; }     // 쉼표 줄은 starter 도 낱말로 읽는다
    else if (!same && (at(b, word) || !a)) f = word;
    else b = a;
    f.resize(std::max<size_t>(f.size(), 6));
    return b;
}

// 10 절점 사면체 — LS-DYNA 의 N8 · N9 · N10 은 변 2-4 · 3-4 · 1-4 의 중간절점이고(Vol_I R16 그림 19-31) starter 도 그렇게 읽는다(convertelements.cxx:131-145 의
// 돌림 + s10coor3.F IPERM). 다른 차례로 적힌 덱은 그대로면 중간절점이 다른 변에 붙는다(rc 0). 덱이 어느 변에 놓았는지는 좌표로 정한다(midorder::tet10Edges).
// 바꿨으면 참, 이미 맞거나 자리를 가를 수 없으면 거짓
bool OrWriter::tet10Order(std::vector<std::string>& tok) const {
    std::vector<Vector3D> p;
    for (size_t k = 0; k < 10; ++k) {
        long long id = 0;
        const Node* n = carryover::integralField(tok[k], id) ? m_.node(static_cast<int>(id)) : nullptr;
        if (!n) return false;
        p.emplace_back(n->x, n->y, n->z);
    }
    std::array<size_t, 6> at{};
    if (midorder::tet10Edges(p, at) != midorder::Tet10At::Other) return false;
    const std::vector<std::string> old(tok.begin() + 4, tok.begin() + 10);
    for (size_t k = 0; k < 6; ++k) tok[4 + at[k]] = old[k];
    return true;
}

void OrWriter::meshLines(size_t b, Ledger& led) {
    const std::string& kw = B(b).keyword;
    const int iw = keywordFieldWidth(L()[B(b).begin], m_.deck.fieldWidth), rw = realFieldWidth(iw);
    auto pad = [](const std::string& t, int w) { return std::string(t.size() < static_cast<size_t>(w) ? static_cast<size_t>(w) - t.size() : 0, ' ') + t; };
    size_t bad = 0;
    if (kw == "*NODE") {
        // 리더가 읽은 절점이 정본이다 — 표준 칸으로 읽은 값이 그것과 다르면 읽은 값으로 다시 적는다. 두 번 적은 번호는 뒤의 것만 남긴다(starter 오류 56)
        size_t held = 0, twice = 0, joined = 0;
        for (size_t j = B(b).begin + 1; j < B(b).end; ++j) {
            const std::string& l = L()[j];
            if (cardcut::isCommentLine(l) || cardcut::isBlank(l)) continue;
            std::vector<std::string> f;
            bool same = false;
            const Node* n = nodeLine(l, iw, f, same);
            const int tc = f.size() > 4 ? static_cast<int>(realOf(f, 4)) : 0, rc = f.size() > 5 ? static_cast<int>(realOf(f, 5)) : 0;
            const bool fix = (tc > 0 && tc < 8) || (rc > 0 && rc < 8);
            if (!n) {                                  // 유리의 같은 자리 절점 — 남은 절점에 합쳤다
                const int id = static_cast<int>(intOf(f, 0));
                const auto to = m_.joined.find(id);
                if (to == m_.joined.end() || m_.joinedKept.count(id)) continue;
                if (fix) { held_[{tc, rc}].push_back(to->second); ++held; }
                lineOf(b, j).clear();
                ++joined;
                continue;
            }
            if (lastNode_.count(n->id) && lastNode_[n->id] != j) { lineOf(b, j).clear(); ++twice; continue; }
            if (fix) { held_[{tc, rc}].push_back(n->id); ++held; }
            if (same) continue;
            lineOf(b, j) = pad(std::to_string(n->id), iw) + newnoderefs::realField(n->x, rw) + newnoderefs::realField(n->y, rw) + newnoderefs::realField(n->z, rw);
            ++bad;
        }
        if (twice || joined) {
            std::vector<std::string>& t = textOf(b);
            t.erase(std::remove(t.begin() + 1, t.end(), std::string()), t.end());
            out_[b].whole = true;                      // 줄 자리가 밀렸다
        }
        if (joined) rewrites_.push_back("*NODE 유리의 같은 자리 절점 " + std::to_string(joined) + " 개를 뺌");
        if (twice) {
            led.mark(static_cast<int>(b), Cls::Exact, "두 번 적은 절점 " + std::to_string(twice) + " 개는 뒤의 것만 남겼다");
            rewrites_.push_back("*NODE 두 번 적은 번호 " + std::to_string(twice) + " 개를 뺌");
        }
        if (held) led.mark(static_cast<int>(b), Cls::Exact, "절점 카드의 구속 칸(TC · RC " + std::to_string(held) + " 절점)을 *BOUNDARY_SPC_SET 으로 옮겼다");
    } else if (starts(kw, "*ELEMENT_SOLID") || starts(kw, "*ELEMENT_SHELL") || starts(kw, "*ELEMENT_TSHELL") || kw == "*ELEMENT_BEAM") {
        size_t turned = 0, tets = 0, prev = 0;     // prev — 앞 자료 줄의 낱말 수(두 줄 꼴은 「번호 파트」 다음 줄이 연결이다)
        for (size_t j = B(b).begin + 1; j < B(b).end; ++j) {
            const std::string& l = L()[j];
            if (cardcut::isCommentLine(l) || cardcut::isBlank(l) || l.find(',') != std::string::npos) continue;
            const bool reals = l.find('.') != std::string::npos;       // 두께 · 각 줄은 실수 칸이고 빈 칸이 있을 수 있다
            const int w = reals ? rw : iw;
            const auto word = wordsOf(l);
            const bool off = shifted(word, static_cast<size_t>(w), reals);
            std::vector<std::string> tok;
            if (off) for (const auto& [p, q] : word) tok.push_back(l.substr(p, q - p));
            else for (size_t p = 0; p < l.size(); p += static_cast<size_t>(w)) tok.push_back(deckscan::trim(l.substr(p, static_cast<size_t>(w))));
            while (!off && !tok.empty() && tok.back().empty()) tok.pop_back();
            bool turn = false;
            if (kw == "*ELEMENT_SOLID" && !reals && prev == 2 && tok.size() == 10 && tet10Order(tok)) { turn = true; ++tets; }
            prev = tok.size();
            if (kw == "*ELEMENT_SHELL" && !reals && tok.size() == 6 && (tok[2] == tok[5] || tok[2] == tok[3] || tok[3] == tok[4])) {   // 겹친 절점을 셋째 · 넷째로(감김은 그대로)
                const std::vector<std::string> n = tok[2] == tok[5]   ? std::vector<std::string>{tok[2], tok[3], tok[4], tok[4]}
                                                   : tok[2] == tok[3] ? std::vector<std::string>{tok[3], tok[4], tok[5], tok[5]}
                                                                      : std::vector<std::string>{tok[2], tok[3], tok[5], tok[5]};
                std::copy(n.begin(), n.end(), tok.begin() + 2);
                turn = true;
            }
            if (!off && !turn) continue;
            std::string s;
            for (const auto& t : tok) {
                double v = 0;
                s += pad(t.size() > static_cast<size_t>(w) && carryover::realField(t, v) ? newnoderefs::realField(v, w) : t, w);
            }
            lineOf(b, j) = s;
            bad += off;
            turned += turn;
        }
        if (tets) {
            turned -= tets;
            led.mark(static_cast<int>(b), Cls::Approx, "10 절점 사면체 " + std::to_string(tets) + " 개의 중간절점이 LS-DYNA 의 차례(N8 ~ N10 = 변 2-4 · 3-4 · 1-4 — Vol_I 그림 19-31)가 아니라 좌표대로 바로잡았다 — 덱도 고쳐야 한다. LS-DYNA 도 같은 차례로 읽는다");
            rewrites_.push_back(kw + " 10 절점 사면체 " + std::to_string(tets) + " 개의 중간절점 차례를 바꿈");
        }
        if (turned) {
            led.mark(static_cast<int>(b), Cls::Exact, "겹친 절점이 셋째 · 넷째가 아닌 삼각 셸 " + std::to_string(turned) + " 개를 돌려 적었다");
            rewrites_.push_back(kw + " 삼각 셸 " + std::to_string(turned) + " 개의 절점 차례를 돌림");
        }
    }
    if (bad) {
        led.mark(static_cast<int>(b), Cls::Approx, "표준 칸(" + std::to_string(iw) + " 자)에 안 맞는 줄을 읽은 값대로 다시 적었다 — 덱 그대로는 starter 가 다른 값으로 읽거나 요소를 말없이 버린다");
        rewrites_.push_back(kw + " " + std::to_string(bad) + " 줄을 표준 칸으로");
    }
}

// 2차 셸 · 20 절점 육면체 — 꼭짓점 요소로 내려 적는다. starter 는 8 절점 셸의 중간절점을 떼어 놓고, 6 절점 셸은 앞 네 절점으로 사각형을 만들고(말 없음),
// 20 절점 육면체는 거절한다(오류 402 · 100101)
void OrWriter::quadratic(size_t b, Ledger& led) {
    const std::string& kw = B(b).keyword;
    const bool shell = kw == "*ELEMENT_SHELL", h20 = kw == "*ELEMENT_SOLID_H20";
    if (!starts(kw, "*ELEMENT_SHELL") && kw != "*ELEMENT_SOLID" && !h20) return;
    const auto it = quad_.find(static_cast<int>(b));
    if (it == quad_.end() && !h20) return;
    const int iw = keywordFieldWidth(L()[B(b).begin], m_.deck.fieldWidth);
    auto corner = [&](uint32_t i) {                    // 꼭짓점 요소 한 줄
        const Elem& e = m_.elems[i];
        const int* q = m_.nodesOf(e);
        const int c = shapeCorners(e.shape);
        std::vector<int> n = {e.id, e.pid};
        n.insert(n.end(), q, q + c);
        if (c == 3) n.push_back(q[2]);
        std::string s;
        for (const int x : n) { const std::string t = std::to_string(x); s += std::string(t.size() < static_cast<size_t>(iw) ? static_cast<size_t>(iw) - t.size() : 0, ' ') + t; }
        return s;
    };
    size_t done = 0;
    if (shell) {                                       // 셸은 한 줄에 하나 — 선형 셸과 섞인 블록이라도 2차 요소의 줄만 바꾼다
        std::unordered_map<int, uint32_t> second;
        for (const uint32_t i : it->second) second.emplace(m_.elems[i].id, i);
        for (const size_t j : dataOf(b))
            if (const auto e = second.find(static_cast<int>(intOf(cardcut::cut(L()[j], iw).f, 0))); e != second.end()) { lineOf(b, j) = corner(e->second); ++done; }
    } else if (it != quad_.end() && it->second.size() == B(b).items && (kw == "*ELEMENT_SOLID" || h20)) {
        std::vector<std::string> v = {"*ELEMENT_SOLID"};
        if (m_.deck.fieldWidth == 8 && iw == 10) v[0] += "%";
        if (m_.deck.fieldWidth == 8 && iw >= 20) v[0] += "+";
        for (const uint32_t i : it->second) v.push_back(corner(i));
        out_[b].changed = out_[b].whole = true;
        out_[b].text = v;
        done = it->second.size();
    }
    if (it == quad_.end() || done != it->second.size()) {
        led.mark(static_cast<int>(b), Cls::Dropped, "2차 요소가 다른 꼴과 섞였거나 읽지 못한 줄이 있어 꼭짓점 요소로 내려 적지 못했다");
        if (h20) {      // starter 가 읽지 못하는 카드라 남기면 파일째 거절당한다
            out_[b].keep = false;
            out_[b].note = "$ [export_solver] left out: " + kw + " (" + std::to_string(B(b).line) + ")";
        }
        return;
    }
    led.mark(static_cast<int>(b), Cls::Approx, "2차 요소 " + std::to_string(done) + " 개를 꼭짓점 요소로 내려 적었다 — 중간절점은 요소에서 떨어진다");
    rewrites_.push_back(kw + " 2차 요소 " + std::to_string(done) + " 개를 꼭짓점 요소로");
}

// 변수 정의를 모은다. 지역 변수가 인클루드마다 다른 값이면 한 파일로 합친 뒤 starter 는 마지막 값 하나만 쓴다(잼 — 두 파트의 번호가 같아진다)
void OrWriter::variables(Ledger& led) {
    std::map<std::string, std::string> first;
    for (size_t b = 0; b < out_.size(); ++b) {
        const std::string& kw = B(b).keyword;
        const bool local = kw == "*PARAMETER_LOCAL";
        if (kw != "*PARAMETER" && !local) continue;
        std::string clash;
        for (const size_t j : dataOf(b)) {
            const auto f = cut(b, j);
            for (size_t k = 0; k + 1 < f.size(); k += 2) {
                const std::string n = deckscan::upper(deckscan::trim(f[k])), v = deckscan::trim(f[k + 1]);
                if (n.size() < 2) continue;
                const std::string name = deckscan::trim(n.substr(1));       // 첫 글자는 형(I · R · C)
                vars_[{local ? m_.deck.origin[j].first : -1, name}] = v;
                if (const auto it = first.emplace(name, v); local && !it.second && it.first->second != v) clash += (clash.empty() ? "" : " · ") + name;
            }
        }
        if (!clash.empty()) led.mark(static_cast<int>(b), Cls::Dropped, "지역 변수가 다른 파일에서는 다른 값이다(" + clash + ") — 인클루드를 한 파일로 합치면 starter 는 마지막 값 하나만 쓴다");
    }
}

// *PART_COMPOSITE 의 층 — 빈 칸을 0 으로 채우고(한 줄에 층 둘인 꼴), 탄성 재질의 층은 탄소성 사본을 가리키게 한다
void OrWriter::composite(size_t b, Ledger& led) {
    const std::string kw = bare(B(b).keyword);
    if (!starts(kw, "*PART_COMPOSITE")) return;
    const auto d = dataOf(b);
    const bool oneRow = kw.find("_LONG") != std::string::npos, solid = kw.find("_TSHELL") != std::string::npos;
    size_t k = 1;                                      // 제목 다음 — (OPTCARD) · 파트 카드 · (_CONTACT 카드) · 층
    if (k < d.size() && starts(deckscan::upper(deckscan::trim(L()[d[k]])), "OPTCARD")) ++k;
    k += kw.find("_CONTACT") != std::string::npos ? 2 : 1;
    const int w = width(b);
    auto fit = [](const std::string& t, int wide) {
        double v = 0;
        if (t.size() > static_cast<size_t>(wide) && carryover::realField(t, v)) return newnoderefs::realField(v, wide);
        return std::string(t.size() < static_cast<size_t>(wide) ? static_cast<size_t>(wide) - t.size() : 0, ' ') + t;
    };
    std::set<int> swapped;
    size_t filled = 0;
    for (; k < d.size(); ++k) {
        const auto f = cut(b, d[k]);
        std::string s;
        bool gap = false, swap = false;
        for (size_t a = 0; a < (oneRow ? 1u : 2u); ++a) {
            int mid = idOf(f, 4 * a, d[k]);
            if (mid <= 0) continue;
            plies_[static_cast<int>(b)].insert(mid);
            if (!solid && elastic(mid)) {
                const Material& k = *material(mid);
                int& copy = plastic_[mid];
                if (!copy) {
                    std::string row;
                    copy = nextMat_++;
                    for (const double v : {k.ro, k.e, k.pr}) row += newnoderefs::realField(v, 10);
                    addCards({"*MAT_PIECEWISE_LINEAR_PLASTICITY", i10(copy) + row + fit("1.0e20", 10), i10(0), i10(0), i10(0)});
                }
                swapped.insert(mid);
                mid = copy;
                swap = true;
            }
            s += fit(std::to_string(mid), w);
            for (size_t c = 1; c < 4; ++c) {
                const std::string t = 4 * a + c < f.size() ? deckscan::trim(f[4 * a + c]) : std::string();
                gap = gap || t.empty();
                s += fit(t.empty() ? "0" : t, w);
            }
            if (oneRow) for (size_t c = 4; c < f.size(); ++c) s += fit(deckscan::trim(f[c]), w);
        }
        if (s.empty() || (!gap && !swap)) continue;
        lineOf(b, d[k]) = s;
        filled += gap;
    }
    if (filled) rewrites_.push_back(kw + " " + std::to_string(filled) + " 줄의 빈 칸을 0 으로");
    for (const int mid : swapped) {
        led.mark(static_cast<int>(b), Cls::Exact, "탄성 재질 " + std::to_string(mid) + " 의 층은 항복 응력 1e20 인 탄소성 사본 " + std::to_string(plastic_[mid]) + " 을 쓴다 — 적층 섹션은 탄성 재질을 받지 않는다(오류 658)");
        rewrites_.push_back(kw + " 의 층 재질 " + std::to_string(mid) + " 를 탄소성 사본 " + std::to_string(plastic_[mid]) + " 로");
    }
}

// *MAT_GENERAL_VISCOELASTIC(전단 Prony) → *MAT_HYPERELASTIC_RUBBER(N 0) — 장기 전단은 C10 = G∞/2, 부피 강성은 푸아송비로, 나머지 항은 그대로
void OrWriter::prony(size_t b, Ledger& led) {
    const std::string kw = bare(B(b).keyword);
    if (kw != "*MAT_GENERAL_VISCOELASTIC") return;
    const auto rows = cardsOf(b);
    const int bi = static_cast<int>(b);
    if (rows.size() < 3) { led.mark(bi, Cls::Dropped, "이완 항이 카드에 없다"); return; }
    const auto c1 = cut(b, rows[0]), c2 = cut(b, rows[1]);
    const double k = realOf(c1, 2);
    double longG = 0, sumG = 0;
    std::vector<std::pair<double, double>> term;
    std::string no;                                    // 바꿔 쓰지 못하는 까닭
    if (intOf(c2, 0) || intOf(c2, 4)) no = "이완 곡선(LCID · LCIDK)";
    for (size_t r = 2; r < rows.size(); ++r) {
        const auto f = cut(b, rows[r]);
        const double g = realOf(f, 0), beta = realOf(f, 1);
        if (realOf(f, 2) != 0) no = "부피 이완(Ki)";
        if (L()[rows[r]].find('&') != std::string::npos) no = "변수로 적은 값";
        sumG += g;
        if (g != 0 && beta == 0) longG += g;
        else if (g != 0) term.push_back({g, beta});
    }
    if (no.empty() && (L()[rows[0]].find('&') != std::string::npos || k <= 0 || sumG <= 0)) no = "읽지 못한 값";
    if (no.empty() && term.size() > 12) no = "이완 항이 12 개를 넘는 것";       // Vol_II *MAT_077_H — 점탄성 카드는 12 장까지
    if (!no.empty()) {
        led.mark(bi, Cls::Dropped, no + "은(는) 옮길 칸이 없어 카드를 그대로 두었다 — starter 는 LAW42 로 풀어 전단 이완이 17 ~ 30 % 뻣뻣하고 부피 강성이 두 배쯤 된다(재 봄)");
        return;
    }
    const bool none = longG <= 0;
    if (none) longG = sumG * 1e-4;                     // C10 이 0 이면 정적 강성이 없다
    const int w = width(b);
    auto num = [&](double v) { return newnoderefs::realField(v, w); };
    std::vector<std::string> v = {"*MAT_HYPERELASTIC_RUBBER"};
    if (endsWith(B(b).keyword, "_TITLE")) { v[0] += "_TITLE"; v.push_back(L()[dataOf(b)[0]]); }
    const std::string id = std::to_string(intOf(c1, 0)), zero = std::string(static_cast<size_t>(w) - 1, ' ') + "0";
    v.push_back(std::string(static_cast<size_t>(w) - std::min(id.size(), static_cast<size_t>(w)), ' ') + id + num(realOf(c1, 1)) + num((3 * k - 2 * longG) / (6 * k + 2 * longG)) + zero + zero);
    v.push_back(num(longG / 2) + zero + zero + zero + zero + zero);
    for (const auto& [g, beta] : term) v.push_back(num(g) + num(beta));
    out_[b].changed = out_[b].whole = true;
    out_[b].text = v;
    led.mark(bi, Cls::Approx, "*MAT_HYPERELASTIC_RUBBER(N 0)로 바꿔 적었다 — 장기 전단 강성이 신후크 고무 식이 된다(작은 변형률에서 같다)");
    if (none) led.mark(bi, Cls::Approx, "장기 항(BETA 0)이 없어 순간 전단 강성의 0.0001 배를 장기 강성으로 넣었다");
    rewrites_.push_back(kw + " " + id + " 을 *MAT_HYPERELASTIC_RUBBER 로");
}

// `1,,2` → `1,0,2` — 첫 낱말이 숫자이고 빈 칸 말고는 모두 숫자인 줄만(제목 줄은 건드리지 않는다)
void OrWriter::freeBlanks(size_t b) {
    size_t n = 0;
    for (const size_t j : dataOf(b)) {
        const std::string l = lineNow(b, j);
        if (l.find(',') == std::string::npos) continue;
        std::vector<std::string> f;
        size_t p = 0;
        for (size_t q; (q = l.find(',', p)) != std::string::npos; p = q + 1) f.push_back(deckscan::trim(l.substr(p, q - p)));
        f.push_back(deckscan::trim(l.substr(p)));
        while (!f.empty() && f.back().empty()) f.pop_back();
        double v = 0;
        if (f.empty() || !carryover::realField(f[0], v)) continue;
        bool blank = f.size() < static_cast<size_t>(std::count(l.begin(), l.end(), ',')) + 1, ok = true;
        for (const auto& s : f) { if (s.empty()) blank = true; else ok = ok && carryover::realField(s, v); }
        if (!blank || !ok) continue;
        std::string s;
        for (const auto& t : f) s += (s.empty() ? "" : ",") + (t.empty() ? std::string("0") : t);
        lineOf(b, j) = s;
        ++n;
    }
    if (n) rewrites_.push_back(B(b).keyword + " " + std::to_string(n) + " 줄의 빈 쉼표 칸을 0 으로");
}

void OrWriter::renameContact(size_t b) {
    std::string kw = B(b).keyword;
    if (starts(kw, "*SET_SOLID_LIST")) {      // starter 가 거절하는 이름 — 설명서 이름은 *SET_SOLID 다(자료 줄 꼴은 같다)
        kw.erase(10, 5);
        textOf(b)[0] = kw;
        rewrites_.push_back(B(b).keyword + " 를 " + kw + " 로");
        return;
    }
    if (const std::string n = materialName(kw); n != kw) {     // 숫자 이름(*MAT_024)은 이름으로 — 규칙과 확인이 이름의 것이다
        textOf(b)[0].replace(0, kw.size(), n);
        rewrites_.push_back(kw + " 를 " + n + " 로");
        return;
    }
    if (!starts(kw, "*CONTACT_") || kw.find("TIEBREAK") != std::string::npos) return;     // 깨지는 묶음은 unbreakable 이 적었다
    if (const size_t th = kw.find("_THERMAL"); th != std::string::npos) {     // 열전달 카드(THRM 1)와 이름의 꼬리를 뗀다 — 기계 접촉만 남긴다
        const auto c = ct_parseContacts(std::vector<std::string>(L().begin() + static_cast<std::ptrdiff_t>(B(b).begin), L().begin() + static_cast<std::ptrdiff_t>(B(b).end)));
        if (!c.empty() && c[0].layoutKnown) {
            std::vector<std::string>& t = textOf(b);
            for (auto it = c[0].thrmLines.rbegin(); it != c[0].thrmLines.rend(); ++it) t.erase(t.begin() + *it);
            kw.erase(th, 8);
            t[0] = kw;
            rewrites_.push_back(B(b).keyword + " 의 열전달 카드를 떼어 " + kw + " 로");
        }
    }
    for (const auto& [from, to] : kRename) {
        if (!starts(kw, from)) continue;
        textOf(b)[0] = to + kw.substr(std::strlen(from));
        rewrites_.push_back(kw + " 를 " + to + kw.substr(std::strlen(from)) + " 로");
        return;
    }
}

// 다른 파트보다 터무니없이 단단한 재질(대개 단위가 다른 바닥)이 있나 — 벌점 강성이 두 쪽의 평균이면 부드러운 쪽 절점이 견디는 시간 간격이 요소의 것보다 √1000 배
// 넘게 짧아진다. 재질 앞머리가 RO · E 인 것만 본다. 있으면 그 재질 번호, 없으면 0
int OrWriter::stiffMaterial() const {
    std::set<int> used;
    for (const Elem& e : m_.elems)
        if (const auto p = m_.parts.find(e.pid); p != m_.parts.end() && p->second.kind != PartKind::Flow) used.insert(p->second.mid);
    double top = 0, light = 0, speed = 0;              // 가장 큰 E · 가장 작은 RO · 가장 큰 E/RO
    int mid = 0;
    for (const int id : used) {
        static const char* const kinds[] = {"*MAT_PLASTIC_KINEMATIC", "*MAT_RIGID", "*MAT_PIECEWISE_LINEAR_PLASTICITY"};
        const Material* k = material(id);
        if (!k || (!elastic(id) && std::none_of(std::begin(kinds), std::end(kinds), [&](const char* n) { return k->name == n; }))) continue;
        const double ro = k->ro, e = k->e;
        if (ro <= 0 || e <= 0) continue;
        if (e > top) { top = e; mid = id; }
        light = light == 0 ? ro : std::min(light, ro);
        speed = std::max(speed, e / ro);
    }
    return light > 0 && top / light > 1e3 * speed ? mid : 0;
}

// 벌점 접촉의 강성 — LS-DYNA 의 기본은 맞닿는 두 쪽의 작은 값이다(Vol_I *CONTROL_CONTACT PENOPT 1). 변환기는 SOFT 0 · 2 를 두 쪽의 평균(Istf 2)으로, SOFT 1 만
// 작은 값(Istf 4)으로 적는다(convertcontacts.cxx:575-618). 늘 1 로 바꾸지는 않는다 — 고무와 강체 공에서는 작은 값이 너무 물렀다(재 봄 — LS-DYNA 의 최대
// 내부 에너지 3946 에 평균 4259 · 작은 값 1264). 터무니없이 단단한 재질이 있을 때만 바꾼다 — 휴대폰 낙하 덱은 평균이면 바닥에 닿자마자 발산하고, 작은 값이면
// 내부 에너지 이력이 LS-DYNA 와 6 % 안이다
void OrWriter::softStiffness(size_t b, Ledger& led) {
    if (!starts(B(b).keyword, "*CONTACT_")) return;
    const std::string kw = deckscan::upper(deckscan::trim(lineNow(b, B(b).begin)));
    if ((!starts(kw, "*CONTACT_AUTOMATIC_") && !starts(kw, "*CONTACT_ERODING_")) || kw.find("_TIEBREAK") != std::string::npos || kw.find("_TIED") != std::string::npos) return;
    const auto c = ct_parseContacts(std::vector<std::string>(out_[b].changed ? out_[b].text
                                                                              : std::vector<std::string>(L().begin() + static_cast<std::ptrdiff_t>(B(b).begin), L().begin() + static_cast<std::ptrdiff_t>(B(b).end))));
    const bool known = !c.empty() && c[0].layoutKnown && c[0].cardLine[2] >= 0;
    const bool soft = known && !c[0].optLines.empty() && intOf(cardcut::cut(lineNow(b, B(b).begin + static_cast<size_t>(c[0].optLines[0])), width(b)).f, 0) == 1;
    if (soft) return;
    if (!stiff_ || !known) {
        led.mark(static_cast<int>(b), Cls::Approx, "접촉 강성이 두 쪽의 평균이 된다 — LS-DYNA 의 기본은 작은 쪽이다" + std::string(stiff_ ? "(재질 " + std::to_string(stiff_) + " 이 유난히 단단해 발산할 수 있다)" : ""));
        return;
    }
    std::vector<std::string>& t = textOf(b);
    int last = c[0].cardLine[2];                       // 선택 카드는 Card 4 · THRM · ORFR 뒤에 온다
    for (const auto* v : {&c[0].card4Lines, &c[0].thrmLines, &c[0].orfrLines}) if (!v->empty()) last = std::max(last, v->back());
    if (c[0].optLines.empty()) t.insert(t.begin() + last + 1, std::string(static_cast<size_t>(width(b)) - 1, ' ') + "1");
    else {
        std::string& a = t[static_cast<size_t>(c[0].optLines[0])];
        a = kw_setField(a, 0, width(b), "1");
    }
    out_[b].whole = true;                              // 줄이 늘었을 수 있다
    led.mark(static_cast<int>(b), Cls::Approx, "SOFT 를 1 로 적어 접촉 강성을 두 쪽의 작은 값으로 했다(LS-DYNA 의 기본) — 재질 " + std::to_string(stiff_) +
                                                   " 의 E 가 다른 파트보다 터무니없이 커서(단위를 확인한다) 평균이면 닿자마자 발산한다");
    rewrites_.push_back(kw + " 의 SOFT 를 1 로");
}

// ── 시간 곡선 ───────────────────────────────────────────────────────────────

// *DEFINE_CURVE 하나의 점 — 배율과 옮김을 걸었다
OrWriter::Curve OrWriter::curveOf(size_t b) const {
    Curve s;
    const auto rows = cardsOf(b);
    const auto c = cut(b, rows[0]);
    if (const double v = realOf(c, 2); v != 0) s.sfa = v;
    if (const double v = realOf(c, 3); v != 0) s.sfo = v;
    s.offa = realOf(c, 4);
    s.offo = realOf(c, 5);
    for (size_t r = 1; r < rows.size(); ++r) {
        const auto f = cardcut::cut(L()[rows[r]], 20).f;
        double x = 0, y = 0;
        if (!numOf(f, 0, x)) { s.ok = false; break; }
        numOf(f, 1, y);
        s.pt.push_back({s.sfa * (x + s.offa), s.sfo * (y + s.offo)});
    }
    s.ok = s.ok && !s.pt.empty();
    return s;
}

void OrWriter::timeCurves(Ledger& led) {
    double end = 0;
    std::map<long long, size_t> curveBlock;
    for (size_t b = 0; b < out_.size(); ++b) {
        const std::string kw = bare(B(b).keyword);
        const auto rows = cardsOf(b);
        if (rows.empty()) continue;
        if (kw == "*CONTROL_TERMINATION") end = std::max(end, realOf(cut(b, rows[0]), 0));
        if (kw == "*DEFINE_CURVE") curveBlock.emplace(intOf(cut(b, rows[0]), 0), b);
    }
    std::set<size_t> padded;
    auto gap = [](double x) { return std::max(std::fabs(x) * 1e-6, 1e-12); };
    // LS-DYNA 의 하중 · 강제 운동 곡선은 덮지 않는 시각에 0 이다(Vol_I 130899-130902) — 첫 점이 0 초보다 늦거나 해석 끝보다 먼저 끝나면 0 인 점 둘을 잇는다(그 블록 안에서).
    // OpenRadioss 는 양쪽 다 끝 두 점의 직선을 늘린다
    auto pad = [&](size_t cb) {
        if (!padded.insert(cb).second || !out_[cb].keep) return;
        const Curve s = curveOf(cb);
        if (!s.ok) return;
        const double first = s.pt.front().first, last = s.pt.back().first;
        const std::string id = std::to_string(intOf(cut(cb, cardsOf(cb)[0]), 0));
        auto raw = [&](double x) { return x / s.sfa - s.offa; };
        auto line = [&](double x) { return newnoderefs::realField(raw(x), 20) + newnoderefs::realField(0.0 / s.sfo - s.offo, 20); };
        if (first > gap(first)) {
            std::vector<std::string>& t = textOf(cb);
            t.insert(t.begin() + static_cast<std::ptrdiff_t>(cardsOf(cb)[1] - B(cb).begin), {line(0), line(first - gap(first))});
            led.mark(static_cast<int>(cb), Cls::Exact, "0 초보다 늦게 시작하는 시간 곡선이라 앞에 0 을 이어 적었다");
            rewrites_.push_back("*DEFINE_CURVE " + id + " 앞에 0 을 이음");
        }
        if (end > 0 && last >= end) return;
        const double step = gap(last);
        std::vector<std::string>& t = textOf(cb);
        while (!t.empty() && cardcut::isBlank(t.back())) t.pop_back();
        t.push_back(line(last + step));
        t.push_back(line(last + std::max(step, std::fabs(end - last)) + std::max(end, std::fabs(last)) + 1.0));
        led.mark(static_cast<int>(cb), Cls::Exact, "해석 끝보다 먼저 끝나는 시간 곡선이라 뒤에 0 을 이어 적었다");
        rewrites_.push_back("*DEFINE_CURVE " + id + " 뒤에 0 을 이음");
    };
    // 가로축을 birth 만큼 민 새 곡선의 번호
    std::map<std::pair<size_t, double>, long long> shifted;
    auto shift = [&](size_t cb, double birth) -> long long {
        const auto key = std::make_pair(cb, birth);
        if (const auto it = shifted.find(key); it != shifted.end()) return it->second;
        const Curve s = curveOf(cb);
        if (!s.ok) return 0;
        const long long id = nextCurve_++;
        std::vector<std::string> v = {"*DEFINE_CURVE", i10(id) + i10(0)};
        if (const double first = s.pt.front().first; first > gap(first))
            for (const double x : {birth, birth + first - gap(first)}) v.push_back(newnoderefs::realField(x, 20) + newnoderefs::realField(0, 20));
        for (const auto& [x, y] : s.pt) v.push_back(newnoderefs::realField(x + birth, 20) + newnoderefs::realField(y, 20));
        const double last = s.pt.back().first + birth;
        if (!(end > 0 && last >= end)) {
            v.push_back(newnoderefs::realField(last + std::max(std::fabs(last) * 1e-6, 1e-12), 20) + newnoderefs::realField(0, 20));
            v.push_back(newnoderefs::realField(last * 2 + end + 1.0, 20) + newnoderefs::realField(0, 20));
        }
        addCards(v);
        return shifted[key] = id;
    };
    for (size_t b = 0; b < out_.size(); ++b) {
        if (!out_[b].keep) continue;
        const std::string kw = bare(B(b).keyword);
        const bool motion = starts(kw, "*BOUNDARY_PRESCRIBED_MOTION"), nodal = starts(kw, "*LOAD_NODE") || kw == "*LOAD_RIGID_BODY",
                   body = kw == "*LOAD_BODY_X" || kw == "*LOAD_BODY_Y" || kw == "*LOAD_BODY_Z", face = kw == "*LOAD_SEGMENT_SET" || kw == "*LOAD_SHELL_SET", damp = kw == "*DAMPING_GLOBAL";
        if (!motion && !nodal && !body && !face && !damp) continue;
        const size_t col = motion ? 3 : nodal ? 2 : face ? 1 : 0;
        for (const size_t r : cardsOf(b)) {
            const auto f = cut(b, r);
            const auto it = curveBlock.find(intOf(f, col));
            if (it == curveBlock.end()) continue;
            const double birth = motion ? realOf(f, 7) : 0.0;
            if (birth > 0) {
                if (const long long id = shift(it->second, birth)) {
                    lineOf(b, r) = kw_setField(L()[r], static_cast<int>(col) * width(b), width(b), std::to_string(id));
                    led.mark(static_cast<int>(b), Cls::Exact, "BIRTH 만큼 뒤로 민 새 곡선 " + std::to_string(id) + " 을 쓴다");
                    rewrites_.push_back(kw + " 의 곡선을 BIRTH 만큼 민 새 곡선 " + std::to_string(id) + " 으로");
                } else led.mark(static_cast<int>(b), Cls::Approx, "BIRTH 가 있는데 곡선을 읽지 못해 밀지 못했다 — OpenRadioss 는 가로축을 밀지 않는다");
            } else pad(it->second);
        }
    }
}

// ── 강체 절점이 섞인 세트 ───────────────────────────────────────────────────

void OrWriter::addNodeSet(int sid, const std::string& title, const std::vector<int>& ids) {
    std::vector<std::string> v = {"*SET_NODE_LIST_TITLE", title, i10(sid)};
    for (size_t i = 0; i < ids.size(); i += 8) {
        std::string s;
        for (size_t k = i; k < std::min(i + 8, ids.size()); ++k) s += i10(ids[k]);
        v.push_back(s);
    }
    addCards(v);
}

void OrWriter::rigidSets(Ledger& led) {
    std::vector<size_t> use;
    for (size_t b = 0; b < out_.size(); ++b)
        if (out_[b].keep && (bare(B(b).keyword) == "*BOUNDARY_SPC_SET" || bare(B(b).keyword) == "*BOUNDARY_PRESCRIBED_MOTION_SET")) use.push_back(b);
    if (use.empty()) return;
    std::map<int, const Set*> nodeSets;
    for (const Set& s : m_.sets) if (s.kind == Set::Kind::Node && s.resolved) nodeSets.emplace(s.id, &s);
    std::unordered_set<int> rigid;
    std::set<int> rigidMid;
    for (size_t b = 0; b < out_.size(); ++b) {
        const std::string kw = bare(B(b).keyword);
        const auto rows = cardsOf(b);
        if (rows.empty()) continue;
        if (kw == "*MAT_RIGID") rigidMid.insert(static_cast<int>(intOf(cut(b, rows[0]), 0)));
        if (!starts(kw, "*CONSTRAINED_NODAL_RIGID_BODY")) continue;
        const auto f = cut(b, rows[0]);
        const int sid = static_cast<int>(intOf(f, 2) ? intOf(f, 2) : intOf(f, 0));    // NSID 0 은 PID 를 세트 번호로 쓴다(Vol_I *CONSTRAINED_NODAL_RIGID_BODY)
        if (const auto it = nodeSets.find(sid); it != nodeSets.end()) rigid.insert(it->second->ids.begin(), it->second->ids.end());
    }
    for (const Elem& e : m_.elems) {
        const auto p = m_.parts.find(e.pid);
        if (p != m_.parts.end() && rigidMid.count(p->second.mid)) rigid.insert(m_.nodesOf(e), m_.nodesOf(e) + e.n);
    }
    if (rigid.empty()) return;
    for (const size_t b : use) {
        const std::string kw = bare(B(b).keyword);
        for (const size_t r : cardsOf(b)) {
            const auto it = nodeSets.find(static_cast<int>(intOf(cut(b, r), 0)));
            if (it == nodeSets.end()) continue;
            std::vector<int> soft, hard;
            for (const int n : it->second->ids) (rigid.count(n) ? hard : soft).push_back(n);
            if (soft.empty() || hard.empty()) continue;
            const int a = nextSet_++, c = nextSet_++;
            addNodeSet(a, "export_solver: nodes of set " + std::to_string(it->first) + " that are not on a rigid body", soft);
            addNodeSet(c, "export_solver: nodes of set " + std::to_string(it->first) + " on rigid bodies", hard);
            lineOf(b, r) = kw_setField(L()[r], 0, width(b), std::to_string(a));
            addCards({kw, kw_setField(L()[r], 0, width(b), std::to_string(c))});
            led.mark(static_cast<int>(b), Cls::Exact, "강체 절점이 섞인 세트 " + std::to_string(it->first) + " 를 연성 절점과 강체 절점으로 갈라 두 카드로 적었다");
            rewrites_.push_back(kw + " 의 세트 " + std::to_string(it->first) + " 를 " + std::to_string(a) + " · " + std::to_string(c) + " 로 가름");
        }
    }
}

// ── 그 밖의 뜻이 갈리는 자리 ─────────────────────────────────────────────────

bool OrWriter::setInDeck(Set::Kind kind, int sid) const {
    if (std::any_of(m_.sets.begin(), m_.sets.end(), [&](const Set& s) { return s.kind == kind && s.id == sid; })) return true;
    const char* const head = kind == Set::Kind::Segment ? "*SET_SEGMENT" : "*SET_NODE";      // 멤버를 풀지 못해 가운데 모델에 없는 세트도 덱에는 있다
    for (size_t k = 0; k < out_.size(); ++k)
        if (starts(B(k).keyword, head)) if (const auto c = cardsOf(k); !c.empty() && idOf(cut(k, c[0]), 0, c[0]) == sid) return true;
    return false;
}

// 깨지는 접착 → 깨지지 않는 묶음. 깨지는 값(Card 4)과 선택 카드는 뗀다 — 묶는 접촉(/INTER/TYPE2)은 Card 1 · 3 만 읽는다(convertcontacts.cxx:235-251 · 360-364)
void OrWriter::unbreakable(size_t b, Ledger& led) {
    const std::string kw = B(b).keyword;
    const int bi = static_cast<int>(b);
    if (kw == "*CONSTRAINED_TIED_NODES_FAILURE") {                       // NSID EPPF ETYPE(Vol_I 66274-66330) → NSID DOF TF
        const auto rows = cardsOf(b);
        if (rows.empty()) return;
        const int sid = idOf(cut(b, rows[0]), 0, rows[0]);
        if (!setInDeck(Set::Kind::Node, sid)) {
            led.mark(bi, Cls::Dropped, std::string(kDeckFault) + "세트 " + std::to_string(sid) + " 이 덱에 없다");
            return leaveOut(b, "its set is not in the deck");
        }
        lineOf(b, rows[0]) = kw_setField(kw_setField(L()[rows[0]], width(b), width(b), "7"), 2 * width(b), width(b), "0");
        textOf(b)[0] = "*CONSTRAINED_NODE_SET";
        if (rows.size() > 1) {
            out_[b].cut.assign(B(b).end - B(b).begin, 0);
            for (size_t k = 1; k < rows.size(); ++k) out_[b].cut[rows[k] - B(b).begin] = 1;
            led.mark(bi, Cls::Dropped, std::string(kDeckFault) + "카드가 여러 줄이다 — 묶음마다 키워드를 따로 적어야 한다(Vol_I 66343-66347). 첫 줄만 옮겼다");
        }
        rewrites_.push_back(kw + " 를 *CONSTRAINED_NODE_SET 으로");
        return;
    }
    const size_t at = kw.find("TIEBREAK");
    if (at == std::string::npos || !starts(kw, "*CONTACT_")) return;
    const auto c = ct_parseContacts(std::vector<std::string>(L().begin() + static_cast<std::ptrdiff_t>(B(b).begin), L().begin() + static_cast<std::ptrdiff_t>(B(b).end)));
    if (c.empty() || c[0].cardLine[2] < 0) {
        led.mark(bi, Cls::Dropped, std::string(kDeckFault) + "필수 카드(Card 1 ~ 3)가 모자라다");
        return leaveOut(b, "mandatory cards are missing");
    }
    // 붙은 두 쪽을 SURFA 한 칸에 적는 꼴 — 묶는 접촉은 두 쪽을 갈라 받는다. SURFB 가 비면 starter 가 멈추고(오류 1725), 같은 것을 두 번 적으면 절점마다
    // 두 번 묶여(경고 1179) 두 블록을 당긴 운동 에너지가 두 쪽 꼴과 20 % 달랐다(재 봄 — w13/exportint/t4)
    const bool oneSided = kw.find("SINGLE_SURFACE") != std::string::npos || kw.find("GENERAL") != std::string::npos;
    std::string name = oneSided ? kw.substr(0, at - 1) : kw.find("NODES") != std::string::npos ? "*CONTACT_TIED_NODES_TO_SURFACE_OFFSET" : "*CONTACT_TIED_SURFACE_TO_SURFACE_OFFSET";
    for (const char* tail : {"_MPP", "_ID"}) if (kw.find(tail, at) != std::string::npos) name += tail;
    std::vector<std::string>& t = textOf(b);
    t[0] = name;
    for (int k = static_cast<int>(t.size()) - 1; k > c[0].cardLine[2]; --k)         // 보통 접촉은 선택 카드를 읽는다
        if (!oneSided || std::find(c[0].optLines.begin(), c[0].optLines.end(), k) == c[0].optLines.end()) t.erase(t.begin() + k);
    rewrites_.push_back(kw + " 를 " + name + " 로");
}

// 덱에 없는 세트에 건 하중 · 구속의 줄을 뺀다 — 그대로면 starter 가 멈추거나(하중 — 오류 3066 · 3026) 죽거나(SPC) 말없이 지나간다(강제 운동). 넷 다 재 봄
void OrWriter::missingSet(size_t b, Ledger& led) {
    const std::string kw = bare(B(b).keyword);
    const bool motion = kw == "*BOUNDARY_PRESCRIBED_MOTION_SET";
    if (!motion && kw != "*LOAD_SEGMENT_SET" && kw != "*LOAD_NODE_SET" && kw != "*BOUNDARY_SPC_SET") return;
    const auto rows = cardsOf(b);
    Out& o = out_[b];
    size_t gone = 0;
    for (size_t i = 0, span = 1; i < rows.size(); i += span) {
        const size_t r = rows[i];
        const auto f = cut(b, r);
        const long long dof = std::llabs(intOf(f, 1));
        if (motion) span = (dof >= 9 && dof <= 11) || intOf(f, 2) == 4 ? 2 : 1;       // 둘째 카드(Vol_I 43328)
        if (i > 0 && endsWith(B(b).keyword, "_ID")) return;                            // 카드마다 ID 줄이 끼었는지 가르지 못한다 — 첫 카드만 본다
        const Set::Kind kind = kw == "*LOAD_SEGMENT_SET" || (motion && dof == 12) ? Set::Kind::Segment : Set::Kind::Node;
        const int sid = idOf(f, 0, r);
        if (sid <= 0 || setInDeck(kind, sid)) continue;
        if (o.cut.empty()) o.cut.assign(B(b).end - B(b).begin, 0);
        for (size_t k = i; k < std::min(i + span, rows.size()); ++k, ++gone) o.cut[rows[k] - B(b).begin] = 1;
        led.mark(static_cast<int>(b), Cls::Dropped, std::string(kDeckFault) + "세트 " + std::to_string(sid) + " 이 덱에 없다 — 걸릴 데가 없는 줄이라 뺐다(그대로면 starter 가 멈추거나 말없이 지나간다)");
    }
    if (!gone || gone < rows.size()) return;
    leaveOut(b, "its set is not in the deck");
}

// 181 — 폼의 푸아송비 · 작은 KM · VISCO 0 의 점탄성 줄(재질 조사 w13/expmat — one/s181f · probe/p055 · convertmats.cxx:6527)
void OrWriter::simplifiedRubber(size_t b, Ledger& led) {
    const int bi = static_cast<int>(b);
    const auto rows = cardsOf(b);
    if (rows.size() < 2) return;
    const auto f0 = cut(b, rows[0]), f1 = cut(b, rows[1]);
    const double km = realOf(f0, 2), pr = realOf(f1, 7);
    if (pr > 0 && pr < 0.49)     // Vol_II 95576-95583 — 폼(힐 식)
        led.mark(bi, Cls::Approx, "PR " + real(pr) + " 인 폼인데 starter 가 PR 을 읽지 않아 고무 식으로 푼다 — PR 0.2 인 한 요소를 1.9 배로 당기면 폭이 15 % 틀렸다(재 봄)");
    else {                       // starter 는 E(곡선의 가장 큰 기울기 × 신장비²)로 전단 계수를 세고, 9 KM < E 이면 KM 을 4E/9 로 올린다(hm_read_mat88.F90:570 · 677-688 · 경고 3109)
        auto one = [&](size_t i) { const double v = realOf(f1, i); return v == 0 ? 1.0 : v; };
        const long long lc = intOf(f1, 3);
        double e = 0;
        for (size_t k = 0; k < out_.size() && !e; ++k) {
            if (bare(B(k).keyword) != "*DEFINE_CURVE" || cardsOf(k).empty() || intOf(cut(k, cardsOf(k)[0]), 0) != lc) continue;
            const Curve c = curveOf(k);
            for (size_t i = 1; c.ok && i < c.pt.size(); ++i)
                if (const double dx = (c.pt[i].first - c.pt[i - 1].first) / one(0); dx > 0)
                    e = std::max(e, (c.pt[i].second - c.pt[i - 1].second) / (one(1) * one(2)) / dx * std::pow(1 + c.pt[i].first / one(0), 2));
        }
        if (e > 9 * km) led.mark(bi, Cls::Approx, "KM " + real(km) + " 이 곡선의 기울기에 견줘 작아 starter 가 부피 탄성 계수를 올린다(경고 3109 — 올린 값은 starter 의 .out 에 있다) — 부피가 변하는 만큼의 응력이 달라진다");
    }
    if (rows.size() > 3 && realOf(cut(b, rows[2]), 4) == 0) {      // VISCO 0 이면 LS-DYNA 는 Gi 줄을 쓰지 않는데 변환기는 /VISC/PRONY 를 짓는다
        std::vector<std::string>& t = textOf(b);
        for (size_t r = rows.size(); r-- > 3;) t.erase(t.begin() + static_cast<std::ptrdiff_t>(rows[r] - B(b).begin));
        out_[b].whole = true;
        led.mark(bi, Cls::Exact, "VISCO 0 이라 쓰이지 않는 Gi · BETAi 줄을 뺐다 — 그대로면 starter 가 점탄성을 켠다");
        rewrites_.push_back("*MAT_SIMPLIFIED_RUBBER/FOAM " + std::to_string(intOf(f0, 0)) + " 의 Gi · BETAi 줄을 뺌(VISCO 0)");
    }
}

void OrWriter::otherNotes(size_t b, Ledger& led) {
    const std::string kw = bare(B(b).keyword);
    const auto rows = cardsOf(b);
    const int bi = static_cast<int>(b);
    if (rows.empty()) return;
    missingSet(b, led);
    if (!out_[b].keep) return;
    if (starts(kw, "*BOUNDARY_SPC_")) {
        for (const size_t r : rows)
            if (const long long cid = intOf(cut(b, r), 1); cid > 0 && !coords_.count(cid)) {
                led.mark(bi, Cls::Dropped, std::string(kDeckFault) + "둘째 칸(CID)의 좌표계 " + std::to_string(cid) + " 이 덱에 없다. 매뉴얼의 칸은 NID/NSID · CID · DOFX · DOFY · DOFZ · DOFRX · DOFRY · DOFRZ 다(Vol_I *BOUNDARY_SPC) — CID 를 빠뜨려 한 칸 밀렸는지 본다. 짐작해 옮기지 않았다(그대로면 starter 가 오류 137 로 멈춘다)");
                return leaveOut(b, "coordinate system " + std::to_string(cid) + " is not in the deck");
            }
    } else if (starts(kw, "*BOUNDARY_PRESCRIBED_MOTION")) {
        for (const size_t r : rows) {
            if (kw == "*BOUNDARY_PRESCRIBED_MOTION_NODE" && follower_.count(intOf(cut(b, r), 0)))
                led.mark(bi, Cls::Dropped, "절점 " + std::to_string(intOf(cut(b, r), 0)) + " 는 *CONSTRAINED_INTERPOLATION 의 종속 절점이다 — OpenRadioss 는 거기 건 강제 운동을 다른 절점에 전하지 않아 모델이 움직이지 않는다(재 봄). 독립 절점의 세트에 걸어야 한다");
            const long long vad = intOf(cut(b, r), 2);
            if (vad > 3 || (vad == 3 && kw != "*BOUNDARY_PRESCRIBED_MOTION_RIGID"))
                led.mark(bi, Cls::Dropped, "VAD " + std::to_string(vad) + " 은 starter 가 말없이 건너뛴다(convertbcs.cxx:307-308 · 338-339)");
            else if (vad == 3) led.mark(bi, Cls::Approx, "VAD 3(변위로 본 속도)은 보통 속도로 읽힌다(convertbcs.cxx:330-336)");
        }
    } else if (starts(kw, "*DAMPING_PART_STIFFNESS")) {
        double dt2ms = 0;
        for (size_t k = 0; k < out_.size(); ++k)
            if (!modelOnly_ && B(k).keyword == "*CONTROL_TIMESTEP") if (const auto c = cardsOf(k); !c.empty()) dt2ms = realOf(cut(k, c[0]), 4);
        for (const size_t r : rows)
            if (realOf(cut(b, r), 1) > 0)
                led.mark(bi, dt2ms == 0 ? Cls::Dropped : Cls::Approx,
                         dt2ms == 0 ? "COEF 가 양수면 Beta 가 COEF · |DT2MS| 인데 DT2MS 가 0 이라 감쇠가 0 이 된다(convertdampings.cxx:213-226)"
                                    : "COEF 가 양수면 Beta 가 COEF · |DT2MS| 로 바뀐다 — LS-DYNA 의 임계 감쇠 비와 다르다(convertdampings.cxx:213-226)");
    } else if (kw == "*INITIAL_VELOCITY") {
        if (rows.size() > 2 && intOf(cut(b, rows[0]), 1)) {
            const auto f = cut(b, rows[2]);
            for (size_t k = 0; k < f.size(); ++k)
                if (realOf(f, k) != 0) { led.mark(bi, Cls::Dropped, "NSIDEX 절점의 속도(셋째 카드)는 읽히지 않는다 — 그 절점의 초기 속도가 0 이 된다"); break; }
        }
    } else if (kw == "*CONSTRAINED_INTERPOLATION") {
        const std::string d0 = rows.size() > 1 ? deckscan::trim(cut(b, rows[1]).size() > 1 ? cut(b, rows[1])[1] : std::string()) : std::string();
        double w0 = 0;
        bool same = true, dof = true;
        for (size_t r = 1; r < rows.size(); ++r) {
            const auto f = cut(b, rows[r]);
            double w = realOf(f, 2);
            if (w == 0) w = 1;
            if (r == 1) w0 = w;
            same = same && w == w0;
            dof = dof && deckscan::trim(f.size() > 1 ? f[1] : std::string()) == d0;
            for (size_t k = 3; k < std::min<size_t>(f.size(), 8); ++k) same = same && (realOf(f, k) == 0 || realOf(f, k) == w);
        }
        if (!same) led.mark(bi, Cls::Approx, "절점마다 다른 무게(TWGHT · RWGHT)는 읽히지 않는다 — 모든 절점이 같은 무게가 된다(convertconstrainedinterpolations.cxx:163-170)");
        if (!dof) led.mark(bi, Cls::Approx, "절점마다 다른 IDOF 는 읽히지 않는다 — 첫 줄의 것만 쓰인다(convertconstrainedinterpolations.cxx:143-160)");
    } else if (kw == "*CONSTRAINED_NODE_SET") {
        for (const size_t r : rows)
            if (const long long d = intOf(cut(b, r), 1); d < 1 || d > 7) {
                led.mark(bi, Cls::Dropped, d == 8 ? std::string("DOF 8(압전 재질의 전위)은 옮기지 못한다") : std::string(kDeckFault) + "DOF " + std::to_string(d) + " 는 매뉴얼의 값이 아니다(1 x · 2 y · 3 z · 4 xy · 5 yz · 6 zx · 7 xyz — Vol_I *CONSTRAINED_NODE_SET). 짐작해 옮기지 않았다(그대로면 starter 가 구속이 하나도 없는 /RLINK 를 말없이 만든다)");
                return leaveOut(b, "DOF " + std::to_string(d) + (d == 8 ? " is an electric potential" : " is not a manual value"));
            }
    } else if (kw == "*MAT_ADD_THERMAL_EXPANSION") {
        for (const size_t r : rows) {
            if (intOf(cut(b, r), 1) != 0) continue;
            if (!unitCurve_) {      // 상수 팽창(LCID 0)은 곡선 0 으로 옮겨져 팽창이 사라진다 — 값이 1 인 곡선을 물린다
                unitCurve_ = nextCurve_++;
                addCards({"*DEFINE_CURVE", i10(unitCurve_) + i10(0), newnoderefs::realField(-1.0e6, 20) + newnoderefs::realField(1.0, 20),
                          newnoderefs::realField(1.0e6, 20) + newnoderefs::realField(1.0, 20)});
            }
            lineOf(b, r) = kw_setField(L()[r], width(b), width(b), std::to_string(unitCurve_));
            led.mark(bi, Cls::Approx, "상수 팽창 계수(LCID 0)를 값이 1 인 곡선 " + std::to_string(unitCurve_) + " 에 물렸다 — 그대로는 팽창이 말없이 사라진다");
        }
    } else if (kw == "*MAT_ELASTIC") {
        const auto f = cut(b, rows[0]);
        if (double v = 0; (numOf(f, 1, v) && v <= 0) || (numOf(f, 2, v) && v <= 0)) led.mark(bi, Cls::Dropped, "밀도(RO)나 탄성 계수(E)가 0 이라 starter 가 오류 683 으로 멈춘다 — 덱의 값을 채워야 한다");
    } else if (kw == "*MAT_COHESIVE_MIXED_MODE") {
        if (realOf(cut(b, rows[0]), 1) <= 0) led.mark(bi, Cls::Dropped, "밀도(RO)가 0 이라 starter 가 오류 683 으로 멈춘다");
        if (rows.size() > 1 && realOf(cut(b, rows[1]), 5) == 0) {     // GAMMA 의 기본은 1 인데 변환기는 2 를 넣는다
            lineOf(b, rows[1]) = kw_setField(L()[rows[1]], 5 * width(b), width(b), "1.0");
            led.mark(bi, Cls::Exact, "GAMMA 의 LS-DYNA 기본값 1.0 을 적었다(변환기 기본은 2)");
        }
    } else if (kw == "*MAT_SIMPLIFIED_RUBBER/FOAM") {
        simplifiedRubber(b, led);
    } else if (kw == "*MAT_HILL_3R") {
        led.mark(bi, Cls::Dropped, "셸의 두께 방향 적분점이 1 이 되어 굽힘 강성이 사라진다(convertprops.cxx:1656 · 재 봄) — 굽힘이 있으면 *MAT_037 로 바꿔 쓴다");
        if (realOf(cut(b, rows[0]), 4) == 2) led.mark(bi, Cls::Dropped, "HR 2(지수 경화)의 곡선을 변환기가 짓지 않는다(convertmats.cxx:6214)");
    } else if (kw == "*MAT_PLASTIC_KINEMATIC") {
        if (realOf(cut(b, rows[0]), 6) < 1) led.mark(bi, Cls::Approx, "BETA 가 1 보다 작으면 솔리드에서 이동 경화가 사라진다(엔진의 솔리드 LAW44 에 없다)");
    } else if (kw == "*INITIAL_STRESS_SOLID") {
        const auto f = cut(b, rows[0]);
        const long long eid = intOf(f, 0), nint = std::max(1LL, intOf(f, 1));
        for (const Elem& e : m_.elems) {
            if (e.family != Family::Solid || e.id != eid) continue;
            const auto p = m_.parts.find(e.pid);
            if (p == m_.parts.end()) break;
            const auto sc = m_.sections.find(p->second.secid);
            const int ef = sc == m_.sections.end() ? 0 : sc->second.elform;
            const bool full = ef == 2 || ef == 3 || ef == -1 || ef == -2;
            if (elastic(p->second.mid)) {
                led.mark(bi, Cls::Dropped, "탄성 재질 솔리드의 초기 응력은 받는다고 적고 0 으로 푼다(재 봄) — 뺐다");
                out_[b].keep = false;
            } else if (full != (nint > 1)) {
                led.mark(bi, Cls::Dropped, "적분점 수(NINT " + std::to_string(nint) + ")가 요소 식과 달라 starter 가 오류 695 로 멈춘다 — 뺐다");
                out_[b].keep = false;
            } else led.mark(bi, Cls::Approx, "편차 응력만 실리고 압력은 사라진다(재 봄)");
            break;
        }
        if (!out_[b].keep) out_[b].note = "$ [export_solver] left out: " + B(b).keyword + " (" + std::to_string(B(b).line) + ")";
    } else if (kw == "*HOURGLASS" || kw == "*CONTROL_HOURGLASS") {
        const long long ihq = intOf(cut(b, rows[0]), kw == "*HOURGLASS" ? 1 : 0);
        led.mark(bi, Cls::Approx, ihq >= 1 && ihq <= 3 ? "IHQ " + std::to_string(ihq) + " 은 Isolid 1 이 된다"
                                  : ihq == 4 || ihq == 5 ? "IHQ " + std::to_string(ihq) + " 은 Isolid 5 가 된다"
                                  : ihq == 6 || ihq == 7 ? "IHQ " + std::to_string(ihq) + " 은 Isolid 24 가 된다"
                                                         : "IHQ " + std::to_string(ihq) + " 은 요소 식을 바꾸지 않는다");
    } else if (starts(kw, "*CONTACT_TIED")) {
        led.mark(bi, Cls::Approx, "묶는 거리는 OpenRadioss 규칙(대각선 5 % 와 두께 0.6 배 가운데 큰 것)으로 정해지고, 묶인 절점에 질량이 조금 더해진다(잰 휴대폰 낙하 덱에서 움직이는 질량의 4 %)");
    }
}

// ── 파트의 재질 · 섹션 ──────────────────────────────────────────────────────

// 받지 않는 재질 — 같은 번호 · 제목의 탄성 재질을 넣는다. 대장의 분류는 규칙대로 못 옮김이다
void OrWriter::substitute(size_t b, const Material& k, Ledger& led) {
    const int w = width(b);
    auto num = [&](double v) { return newnoderefs::realField(v, w); };
    std::vector<std::string> v = {"*MAT_ELASTIC"};
    if (endsWith(B(b).keyword, "_TITLE")) { v[0] += "_TITLE"; v.push_back(L()[dataOf(b)[0]]); }
    const std::string id = std::to_string(k.id);
    v.push_back(std::string(static_cast<size_t>(w) - std::min(id.size(), static_cast<size_t>(w)), ' ') + id + num(k.ro) + num(k.e) + num(k.pr));
    Out& o = out_[b];
    o.keep = o.changed = o.whole = true;
    o.text = v;
    led.mark(static_cast<int>(b), Cls::Dropped, elasticNote(k));
    rewrites_.push_back(k.name + " " + id + " 을 *MAT_ELASTIC 으로");
}

// 받지 않는 솔리드 섹션(PERI · EFG · SPG …) — 같은 번호의 여느 솔리드로
void OrWriter::solidSection(size_t b, Ledger& led) {
    std::vector<std::string> v = {"*SECTION_SOLID"};
    if (endsWith(B(b).keyword, "_TITLE")) { v[0] += "_TITLE"; v.push_back(L()[dataOf(b)[0]]); }
    std::string ids;
    for (const auto& [sid, s] : m_.sections)
        if (s.block == static_cast<int>(b)) {
            const std::string id = std::to_string(sid);
            v.push_back(std::string(static_cast<size_t>(width(b)) - id.size(), ' ') + id + std::string(static_cast<size_t>(width(b)) - 1, ' ') + "1");
            ids += (ids.empty() ? "" : " · ") + id;
        }
    if (ids.empty()) return;
    Out& o = out_[b];
    o.keep = o.changed = o.whole = true;
    o.text = v;
    led.mark(static_cast<int>(b), Cls::Dropped, "대신 여느 솔리드 섹션(ELFORM 1)을 넣었다");
    rewrites_.push_back(B(b).keyword + " " + ids + " 을 *SECTION_SOLID ELFORM 1 로");
}

// 흐르는 파트 — 요소 줄을 빼고, 남은 요소가 하나도 받지 않는 접촉을 뺀다(빈 파트 세트의 접촉은 starter 가 죽는다 — 잼). *PART 줄은 checkParts 가 뺀다
void OrWriter::leaveOutFlow(Ledger& led) {
    if (flow_.empty()) return;
    std::map<int, std::map<int, size_t>> n;            // 블록 → 파트 → 뺀 요소
    std::unordered_set<int> live;                      // 남은 요소가 쓰는 절점
    for (size_t i = 0; i < m_.elems.size(); ++i) {
        const Elem& e = m_.elems[i];
        if (!flow_.count(e.pid)) { live.insert(m_.nodesOf(e), m_.nodesOf(e) + e.n); continue; }
        ++n[e.block][e.pid];
        Out& o = out_[static_cast<size_t>(e.block)];
        const CardAt& c = m_.cards[i];
        const size_t begin = B(static_cast<size_t>(e.block)).begin, end = B(static_cast<size_t>(e.block)).end;
        if (c.line < 0) continue;
        if (o.cut.empty()) o.cut.assign(end - begin, 0);
        size_t left = c.lines;
        for (size_t j = static_cast<size_t>(c.line); j < end && left; ++j)
            if (!cardcut::isCommentLine(L()[j])) { o.cut[j - begin] = 1; --left; }
    }
    for (const auto& [b, parts] : n) {
        size_t sum = 0;
        std::string ids;
        for (const auto& [pid, k] : parts) { sum += k; ids += (ids.empty() ? "" : " · ") + std::to_string(pid); }
        led.mark(b, Cls::Dropped, "흐르는 파트 " + ids + " 의 요소 " + std::to_string(sum) + " 개를 파트째 뺐다");
        if (sum < B(static_cast<size_t>(b)).items) continue;
        out_[static_cast<size_t>(b)].keep = false;
        out_[static_cast<size_t>(b)].note = "$ [export_solver] left out: " + B(static_cast<size_t>(b)).keyword + " (" + std::to_string(B(static_cast<size_t>(b)).line) + ") - parts the material flows through";
    }
    auto setOf = [&](Set::Kind k, int id) -> const Set* {
        const auto s = std::find_if(m_.sets.begin(), m_.sets.end(), [&](const Set& x) { return x.kind == k && x.id == id && x.resolved; });
        return s == m_.sets.end() ? nullptr : &*s;
    };
    // 접촉의 한 쪽(Vol_I *CONTACT SURFATYP — 0 세그먼트 세트 · 2 파트 세트 · 3 파트 · 4 절점 세트)이 뺀 파트뿐인가
    auto left = [&](int type, int id) {
        if (type == 3) return flow_.count(id) != 0;
        const Set* s = type == 2 ? setOf(Set::Kind::Part, id) : type == 0 && id ? setOf(Set::Kind::Segment, id) : type == 4 ? setOf(Set::Kind::Node, id) : nullptr;
        if (!s) return false;
        if (type == 2) return !s->ids.empty() && std::all_of(s->ids.begin(), s->ids.end(), [&](int p) { return flow_.count(p) || !m_.parts.count(p); });
        if (type == 4) return !s->ids.empty() && std::none_of(s->ids.begin(), s->ids.end(), [&](int v) { return live.count(v) != 0; });
        return !s->segments.empty() && std::none_of(s->segments.begin(), s->segments.end(), [&](const std::array<int, 4>& g) { return std::all_of(g.begin(), g.end(), [&](int v) { return live.count(v) != 0; }); });
    };
    for (size_t b = 0; b < out_.size(); ++b) {
        if (!out_[b].keep || !starts(B(b).keyword, "*CONTACT_")) continue;
        const auto c = ct_parseContacts(std::vector<std::string>(L().begin() + static_cast<std::ptrdiff_t>(B(b).begin), L().begin() + static_cast<std::ptrdiff_t>(B(b).end)));
        if (c.empty() || (!left(c[0].sstyp, c[0].ssid) && !left(c[0].mstyp, c[0].msid))) continue;
        out_[b].keep = false;
        out_[b].note = "$ [export_solver] left out: " + B(b).keyword + " (" + std::to_string(B(b).line) + ") - one side is only parts that were left out";
        led.mark(static_cast<int>(b), Cls::Dropped, "한 쪽이 뺀 파트(흐르는 것)뿐이라 접촉을 뺐다");
    }
}

// 재질 · 섹션이 파일에 없는 파트 — 요소가 없으면 뺀다. 요소가 있는데 받지 않는 섹션이면 까닭을 돌려준다. 덱에 카드가 아예 없는 파트는 적어 두기만 한다
std::string OrWriter::checkParts(Ledger& led) {
    std::map<int, std::set<int>> used;      // 파트 → 그 요소가 적힌 블록
    for (const Elem& e : m_.elems) if (e.family != Family::Mass && e.family != Family::Plotel) used[e.pid].insert(e.block);
    std::string bad;
    size_t n = 0;
    auto refuse = [&](int pid, const std::string& what) {
        if (++n <= 10) bad += (bad.empty() ? "" : ", ") + std::string("파트 ") + std::to_string(pid) + "(" + what + ")";
    };
    auto kept = [&](int mid, int secid) {   // 재질 · 섹션 카드가 낸 파일에 있나
        const Material* mat = material(mid);
        const auto sec = m_.sections.find(secid);
        return std::make_pair(mat && out_[static_cast<size_t>(mat->block)].keep, sec != m_.sections.end() && sec->second.block >= 0 && out_[static_cast<size_t>(sec->second.block)].keep);
    };
    // PID 를 변수로 적은 *PART — 모델에는 없다. 요소가 없고 재질이나 섹션도 옮겨지지 않으면 그 두 줄을 뺀다
    std::set<int> named;                    // 변수로 적은 PID
    std::set<size_t> goneRow;
    for (size_t b = 0; b < out_.size(); ++b) {
        if (!out_[b].keep || B(b).keyword != "*PART") continue;
        const auto d = dataOf(b);
        for (size_t i = 0; i + 1 < d.size(); i += 2) {
            const auto f = cut(b, d[i + 1]);
            if (intOf(f, 0) != 0) continue;
            const int pid = idOf(f, 0, d[i + 1]);
            if (!pid) continue;
            named.insert(pid);
            const auto [m, s] = kept(idOf(f, 2, d[i + 1]), idOf(f, 1, d[i + 1]));
            if (!used.count(pid) && (!m || !s)) goneRow.insert(d[i + 1]);
        }
    }
    std::set<int> gone;                     // 파일에서 빼는 파트(요소가 없고 재질이나 섹션도 없다)
    std::set<int> noEos;                    // EOSID 를 0 으로 적을 파트
    for (const auto& [pid, p] : m_.parts) {
        const bool has = used.count(pid) != 0;
        if (p.block < 0 && named.count(pid)) continue;
        if (p.block < 0) {                  // *PART 카드가 없는 요소
            for (const int eb : used[pid]) led.mark(eb, Cls::Dropped, "이 요소의 *PART 카드가 덱에 없다 — starter 가 읽지 못한다(오류 402)");
            noMaterial_.push_back(pid);
            noSection_.push_back(pid);
            continue;
        }
        if (!out_[static_cast<size_t>(p.block)].keep) continue;
        if (flow_.count(pid)) { gone.insert(pid); continue; }
        if (p.composite) {
            if (!has) continue;
            for (const int mid : plies_[p.block])
                if (!material(mid)) {
                    noMaterial_.push_back(pid);
                    led.mark(p.block, Cls::Dropped, "층의 재질 " + std::to_string(mid) + " 카드가 덱에 없다 — starter 가 읽지 못한다(오류 31 · 179)");
                }
            continue;
        }
        if (!p.mid || !p.secid) {           // 재질 · 섹션 번호를 &변수로 적은 카드는 번호를 모른다 — 판정하지 않는다
            const auto d = dataOf(static_cast<size_t>(p.block));
            if (std::any_of(d.begin(), d.end(), [&](size_t j) { return L()[j].find('&') != std::string::npos; })) continue;
        }
        const Material* mat = material(p.mid);
        const auto sec = m_.sections.find(p.secid);
        const size_t sb = sec == m_.sections.end() || sec->second.block < 0 ? out_.size() : static_cast<size_t>(sec->second.block);
        const auto [matOk, secOk] = kept(p.mid, p.secid);
        if (!matOk || !secOk) {
            if (!has) { gone.insert(pid); continue; }
            if (sb < out_.size() && !secOk) refuse(pid, B(sb).keyword);
            if (!mat) noMaterial_.push_back(pid);
            if (sb == out_.size()) noSection_.push_back(pid);
            if (!mat || sb == out_.size())
                led.mark(p.block, Cls::Dropped, "파트 " + std::to_string(pid) + " 의 " + (!mat ? std::string("재질") : std::string("섹션")) + " 카드가 덱에 없다 — starter 가 읽지 못한다(오류 178 · 179)");
        }
        if (p.eosid && matOk) {
            if ((secOk && sec->second.keyword == "*SECTION_SHELL") || (mat->name != "*MAT_NULL" && mat->name != "*MAT_JOHNSON_COOK")) noEos.insert(pid);
        }
    }
    if (n) return "starter 가 받지 못하는 섹션을 쓰는 파트가 있다 — " + bad + (n > 10 ? " 외 " + std::to_string(n - 10) + " 파트" : "") +
                  ". 그 카드를 빼면 파트가 비어 starter 가 파일을 읽지 못한다";
    if (gone.empty() && noEos.empty() && goneRow.empty()) return std::string();
    for (size_t b = 0; b < out_.size(); ++b) {
        if (!out_[b].keep || B(b).keyword != "*PART") continue;
        const auto d = dataOf(b);
        std::set<size_t> cutLines;
        for (size_t i = 0; i + 1 < d.size(); i += 2) {
            const int pid = idOf(cut(b, d[i + 1]), 0, d[i + 1]);
            if (goneRow.count(d[i + 1]) || gone.count(pid)) {
                cutLines.insert(d[i]);
                cutLines.insert(d[i + 1]);
                led.mark(static_cast<int>(b), Cls::Dropped, flow_.count(pid) ? "재질이 메시를 지나 흐르는 파트(ALE · 오일러) " + std::to_string(pid) + " 를 요소째 뺐다 — starter 는 재질 없는 파트에서 멈춘다"
                                                                             : "요소가 없고 재질이나 섹션도 옮겨지지 않은 파트 " + std::to_string(pid) + " 를 뺐다");
            } else if (noEos.count(pid)) {
                lineOf(b, d[i + 1]) = kw_setField(L()[d[i + 1]], 3 * width(b), width(b), "0");
                led.mark(static_cast<int>(b), Cls::Exact, "파트 " + std::to_string(pid) + " 의 EOSID 를 0 으로 적었다 — 이 재질 · 요소는 상태식을 쓰지 않는다");
            }
        }
        if (cutLines.empty()) continue;
        std::vector<std::string>& t = textOf(b);
        std::vector<std::string> left;
        for (size_t j = 0; j < t.size(); ++j) if (!cutLines.count(B(b).begin + j)) left.push_back(t[j]);
        t = left;
        if (cutLines.size() >= d.size()) {
            out_[b].keep = false;
            out_[b].note = "$ [export_solver] left out: *PART (" + std::to_string(B(b).line) + ")";
        }
    }
    return std::string();
}

// *LOAD_SHELL_SET → 셸의 절점 차례로 지은 세그먼트 세트의 압력. 부호 규칙은 둘 다 「양의 압력은 -t 방향」 이다(Vol_I 210551-210552)
void OrWriter::shellPressure(Ledger& led) {
    std::map<int, uint32_t> shells;
    for (size_t b = 0; b < out_.size(); ++b) {
        if (!out_[b].keep || bare(B(b).keyword) != "*LOAD_SHELL_SET") continue;
        if (shells.empty())
            for (uint32_t i = 0; i < m_.elems.size(); ++i) if (m_.elems[i].family == Family::Shell) shells.emplace(m_.elems[i].id, i);
        std::vector<std::string> v = {"*LOAD_SEGMENT_SET"};
        bool ok = true;
        for (const size_t r : cardsOf(b)) {
            const int sid = static_cast<int>(intOf(cut(b, r), 0));
            const auto s = std::find_if(m_.sets.begin(), m_.sets.end(), [&](const Set& x) { return x.id == sid && x.kind == Set::Kind::Shell && x.resolved; });
            if (s == m_.sets.end()) { ok = false; break; }
            const int id = nextSet_++;
            std::vector<std::string> seg = {"*SET_SEGMENT", i10(id)};
            for (const int e : s->ids) {
                const auto it = shells.find(e);
                if (it == shells.end()) continue;
                const Elem& el = m_.elems[it->second];
                const int* q = m_.nodesOf(el);
                const int c = shapeCorners(el.shape);
                if (c < 3) continue;
                seg.push_back(i10(q[0]) + i10(q[1]) + i10(q[2]) + i10(q[c == 4 ? 3 : 2]));
            }
            if (seg.size() == 2) { ok = false; break; }
            addCards(seg);
            v.push_back(kw_setField(L()[r], 0, width(b), std::to_string(id)));
        }
        if (!ok) { led.mark(static_cast<int>(b), Cls::Dropped, "셸 세트를 풀지 못해 옮기지 못했다 — starter 는 이 카드에서 멈춘다(오류 3066)"); out_[b].keep = false; continue; }
        out_[b].changed = true;
        out_[b].text = v;
        led.mark(static_cast<int>(b), Cls::Exact, "셸 세트를 세그먼트 세트로 옮겨 *LOAD_SEGMENT_SET 으로 적었다");
        rewrites_.push_back("*LOAD_SHELL_SET 을 *LOAD_SEGMENT_SET 으로");
    }
}

std::string OrWriter::plan(Ledger& led) {
    for (const Set& s : m_.sets) nextSet_ = std::max(nextSet_, s.id);
    ++nextSet_;
    for (size_t b = 0; b < out_.size(); ++b) {
        if (!starts(B(b).keyword, "*DEFINE_")) continue;
        const auto r = cardsOf(b);
        if (r.empty()) continue;
        nextCurve_ = std::max(nextCurve_, static_cast<int>(intOf(cut(b, r[0]), 0)));
        if (starts(B(b).keyword, "*DEFINE_COORDINATE_")) for (const size_t j : r) coords_.insert(intOf(cut(b, j), 0));
    }
    ++nextCurve_;
    nextMat_ = m_.materials.empty() ? 1 : m_.materials.rbegin()->first + 1;
    variables(led);
    modelOnly_ = modelOnly(openradiossTarget(), m_);
    mat_ = planMaterials(m_, [&](int mid) {
        const auto& e = led.entries()[static_cast<size_t>(material(mid)->block)];
        return e.rule && (e.rule->cls == Cls::Exact || e.rule->cls == Cls::Approx);
    });
    if (!mat_.refuse.empty()) return mat_.refuse;
    for (const auto& [pid, p] : m_.parts) if (p.kind == PartKind::Flow) flow_.insert(pid);
    if (std::all_of(m_.elems.begin(), m_.elems.end(), [&](const Elem& e) { return flow_.count(e.pid) != 0; }))
        return "재질이 메시를 지나 흐르는 파트(ALE · 오일러)뿐이다 — 빼면 남는 요소가 없다";
    std::map<size_t, const Material*> swap;            // 블록 → 탄성으로 대신할 재질
    for (const int mid : mat_.elastic) swap.emplace(static_cast<size_t>(material(mid)->block), material(mid));
    stiff_ = stiffMaterial();
    for (size_t b = 0; b < out_.size(); ++b) {
        const std::string kw = bare(B(b).keyword);
        if (kw != "*INITIAL_STRESS_SHELL" && kw != "*CONSTRAINED_INTERPOLATION") continue;
        const auto r = cardsOf(b);
        if (r.empty()) continue;
        const long long second = intOf(cut(b, r[0]), 1);      // NPLANE · DNID
        if (kw == "*CONSTRAINED_INTERPOLATION") follower_.insert(second);
        else if (second <= 1) onePoint_ = true;
    }

    size_t nodeLines = 0;
    for (size_t b = 0; b < out_.size(); ++b) if (B(b).keyword == "*NODE") nodeLines += B(b).items;
    if (nodeLines > m_.nodes.size())
        for (size_t b = 0; b < out_.size(); ++b)
            if (B(b).keyword == "*NODE")
                for (const size_t j : dataOf(b)) {
                    std::vector<std::string> f;
                    bool same = false;
                    if (const Node* n = nodeLine(L()[j], keywordFieldWidth(L()[B(b).begin], m_.deck.fieldWidth), f, same)) lastNode_[n->id] = j;
                }
    for (uint32_t i = 0; i < m_.elems.size(); ++i)
        if (const Shape sh = m_.elems[i].shape; sh == Shape::Tri6 || sh == Shape::Quad8 || sh == Shape::Hex20) quad_[m_.elems[i].block].push_back(i);

    // 묶임이 사라지는 접촉은 못 옮김이지만 접촉 자체는 남긴다(rules 의 까닭)
    auto weakened = [](const std::string& kw) { return starts(kw, "*CONTACT_AUTOMATIC_") && kw.find("_TIE") != std::string::npos; };
    for (size_t b = 0; b < out_.size(); ++b) {
        const std::string& kw = B(b).keyword;
        if (B(b).begin == B(b).end || kw == "*KEYWORD" || kw == "*END" || starts(kw, "*KEYWORD_")) continue;
        const auto& e = led.entries()[b];
        Out& o = out_[b];
        o.keep = e.rule && (e.rule->cls == Cls::Exact || e.rule->cls == Cls::Approx || weakened(kw) ||
                            std::any_of(std::begin(kKeep), std::end(kKeep), [&](const char* k) { return kw == k; }));
        if (modelOnly_ && (kw == "*CONTROL_TERMINATION" || kw == "*CONTROL_TIMESTEP")) o.keep = false;
        if (const auto k = swap.find(b); k != swap.end()) { substitute(b, *k->second, led); continue; }
        if (!o.keep && starts(kw, "*SECTION_SOLID_")) solidSection(b, led);
        if (!o.keep) {
            if (e.cls == Cls::Dropped) o.note = "$ [export_solver] left out: " + kw + " (" + std::to_string(B(b).line) + ")";
            continue;
        }
        if (o.whole) continue;                         // 섹션을 새로 적었다
        led.wrote(static_cast<int>(b), std::max<size_t>(B(b).items, 1));
        if (const auto left = m_.joinedLeft.find(static_cast<int>(b)); left != m_.joinedLeft.end())
            led.mark(static_cast<int>(b), Cls::Approx, "유리에서 합친 절점을 가리키는 칸 " + std::to_string(left->second) + " 개를 고치지 못했다 — 그 절점을 요소에 붙지 않은 채 남겨 두었다. 이 카드를 확인한다");
        meshLines(b, led);
        quadratic(b, led);
        composite(b, led);
        prony(b, led);
        if (kw != "*TITLE" && !o.whole) freeBlanks(b);
        unbreakable(b, led);
        renameContact(b);
        softStiffness(b, led);
        lostFields(b, led);
        sectionNotes(b, led);
        otherNotes(b, led);
    }
    leaveOutFlow(led);
    shellPressure(led);
    timeCurves(led);
    rigidSets(led);
    for (const auto& [code, ids] : held_) {
        static const char* const dof[8] = {"000", "100", "010", "001", "110", "011", "101", "111"};   // Vol_I *NODE TC · RC 1 ~ 7
        const char *t = dof[code.first & 7], *r = dof[code.second & 7];
        const int sid = nextSet_++;
        addNodeSet(sid, "export_solver: nodes with TC " + std::to_string(code.first) + " RC " + std::to_string(code.second), ids);
        std::string line = i10(sid) + i10(0);
        for (const char* d : {t, r}) for (int k = 0; k < 3; ++k) line += i10(d[k] - '0');
        addCards({"*BOUNDARY_SPC_SET", line});
        rewrites_.push_back("*NODE 의 TC " + std::to_string(code.first) + " · RC " + std::to_string(code.second) + " 를 *BOUNDARY_SPC_SET " + std::to_string(sid) + " 로");
    }
    return checkParts(led);
}

void OrWriter::emit(std::ostream& out, const std::vector<std::string>& head) {
    out << "*KEYWORD" << (m_.deck.fieldWidth >= 20 ? " LONG=Y" : m_.deck.fieldWidth == 10 ? " I10=Y" : "") << '\n';
    for (const auto& h : head) out << "$ " << h << '\n';
    if (!noMaterial_.empty() || !noSection_.empty() || m_.parts.empty())
        out << "$ NOTE: parts without a material or section card - the OpenRadioss starter stops on this file until they are filled in\n";
    for (size_t b = 0; b < out_.size(); ++b) {
        const Out& o = out_[b];
        if (!o.keep) { if (!o.note.empty()) out << o.note << '\n'; continue; }
        // 마지막 카드 뒤의 빈 줄은 뗀다 — starter 는 빈 줄을 0 인 카드로 읽는다
        const std::string* first = o.changed ? o.text.data() : L().data() + B(b).begin;
        const size_t n = o.changed ? o.text.size() : B(b).end - B(b).begin;
        size_t last = 0;
        for (size_t j = 0; j < n; ++j) if (!cardcut::isBlank(first[j]) && !cardcut::isCommentLine(first[j])) last = j;
        for (size_t j = 0; j < n; ++j) if ((j <= last || !cardcut::isBlank(first[j])) && (j >= o.cut.size() || !o.cut[j])) out << first[j] << '\n';
    }
    if (!added_.empty()) out << "$ [export_solver] added cards\n";
    for (const auto& l : added_) out << l << '\n';
    out << "*END\n";
}

std::string OrWriter::detailJson() const {
    size_t kept = 0;
    for (const Out& o : out_) kept += o.keep;
    auto ints = [](const std::vector<int>& v) {
        std::string s = "[";
        for (size_t i = 0; i < v.size(); ++i) s += (i ? ", " : "") + std::to_string(v[i]);
        return s + "]";
    };
    auto num = [](double v) { const std::string t = real(v); return t.back() == '.' ? t + "0" : t; };   // 「3.」 은 JSON 이 아니다
    std::string swapped;
    for (const int mid : mat_.elastic) {
        const Material& k = *material(mid);
        swapped += (swapped.empty() ? "" : ", ") + std::string("{\"mid\": ") + std::to_string(mid) + ", \"material\": " + json::quote(k.name) + ", \"density\": " + num(k.ro) + ", \"young\": " + num(k.e) + ", \"poisson\": " + num(k.pr) + "}";
    }
    std::string s = "{\"kept_blocks\": " + std::to_string(kept) + ", \"rewrites\": [";
    for (size_t i = 0; i < rewrites_.size() && i < 200; ++i) s += (i ? ", " : "") + json::quote(rewrites_[i]);
    return s + "], \"rewrite_count\": " + std::to_string(rewrites_.size()) + ", \"parts_without_material\": " + ints(noMaterial_) +
           ", \"parts_without_section\": " + ints(noSection_) + ", \"parts_left_out\": " + ints(std::vector<int>(flow_.begin(), flow_.end())) + ", \"elastic_substitutes\": [" + swapped + "]}";
}

}  // namespace

const Target& openradiossTarget() {
    static const Target t{"openradioss", "OpenRadioss", ".k", "OpenRadioss starter 0809b7b (2025-11-07)",
                          RuleTable{kRules, sizeof(kRules) / sizeof(kRules[0])},
                          [](const Model& m) -> std::unique_ptr<Writer> { return std::make_unique<OrWriter>(m); }, true,
                          {Analysis::Static, Analysis::Dynamic, Analysis::Eigen, Analysis::Thermal, Analysis::Mixed}};
    return t;
}

}  // namespace solver_export
}  // namespace KooRemapper
