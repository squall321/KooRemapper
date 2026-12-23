// ANSYS 대상 — 가운데 모델을 MAPDL 코드 데이터베이스(.cdb)로 쓴다. NBLOCK · EBLOCK(SOLID 꼴) · CMBLOCK · 재질 · 셸 섹션 · 점 질량 · 구속 · 접촉. 이 박스에 ANSYS 가 없어 문서로만 맞췄다
// 시간에 따른 하중 · 초기 속도 · 해석 설정은 둘째 파일(<산출>_loads.inp)이다(사용자 결정 12-22). 하중이 없는 덱은 둘째 파일이 없고 해석 설정을 .cdb 꼬리에 둔다.
// .cdb 는 CDWRITE 의 Blocked 꼴로만 적는다 — Workbench 의 External Model 이 그 꼴만 읽는다(2024 R2 wb2_help/wb2h_ModelLoadapp.html)
// 재질 줄은 AnsysMaterial.cpp 가 짓는다. 재질이 없는 파트의 요소에는 정의하지 않은 재질 번호를 준다 — 1 을 그냥 두면 덱의 재질 1 을 물려받는다
//
// 칸 — NBLOCK (3i9,6e21.13e3) · EBLOCK (19i9) · CMBLOCK (8i10)(Programmer's Reference 3.2). 번호 칸이 9 자리라 999999999 를 넘으면 다시 매긴다.
// 절점 차례(Element Reference 그림을 보고 확인) — SOLID185 I ~ P 는 가운데 모델과 같다 · 쐐기 I J K K M N O O · 피라미드 I J K L M M M M,
//   SOLID285 I J K L · INTER205 바닥 I J K L · 위 M N O P(쐐기는 K = L · O = P — 설명서의 그림에는 육면체뿐이다),
//   SOLID186 Q R S T 바닥 변 · U V W X 위 변 · Y Z A B 세로 변, SOLID187 M = I-J · N = J-K · O = K-I · P = I-L · Q = J-L · R = K-L, SHELL181 삼각 I J K K,
//   SHELL281 M N O P 변 차례 · 삼각 I J K K M N K P(P = K-I).
#include "export/ExportLoads.h"
#include "export/ExportPhysics.h"
#include "export/ExportTarget.h"

#include <algorithm>
#include <cstdio>
#include <map>
#include <set>
#include <unordered_map>

namespace KooRemapper {
namespace solver_export {
namespace {

const Rule kRules[] = {
#include "rules/ansys.inc"
};
constexpr int kMaxNumber = 999999999;   // i9 칸
constexpr int kMaxMaterial = 99999;     // TB 의 MATID 는 100000 보다 작아야 한다(CR TB, 2024 R2)
constexpr size_t kMaxName = 32;         // CM 의 이름 상한
constexpr int kInSolution = 21;         // *GET,,ACTIVE,0,ROUT 의 값 — 0 처음 · 17 PREP7 · 21 SOLUTION(CR *GET 표 115)

// 요소 종류 — (번호, KEYOPT 들)이 같으면 한 ET 다
struct EType {
    int number = 185;
    std::vector<std::pair<int, int>> keyopt;
    bool same = true;            // LS-DYNA 정식과 꼭 같은가
    bool operator<(const EType& o) const { return std::tie(number, keyopt) < std::tie(o.number, o.keyopt); }
};
EType etypeOf(const Elem& e, int elform) {
    if (e.family == Family::TShell) return {190, {}, false};
    switch (e.shape) {
        case Shape::Hex8:
            switch (elform) {
                case 0: case 1: return {185, {{2, 1}}, elform == 1}; // 균일 감차 + 모래시계 제어(0 은 벌집 정식)
                case 2: return {185, {{2, 0}}, true};                // B-bar 완전 적분
                case -1: case -2:                                    // 납작한 육면체의 전단 잠김을 줄인 정식
                case 18: case -18: case 62: return {185, {{2, 2}}, false};   // 강화 변형률
                case 19: case -19: case 20: return {205, {}, false}; // 응집 — I J K L 바닥 · M N O P 위
                default: return {185, {{2, 0}}, false};
            }
        case Shape::Wedge6: if (cohesiveForm(elform)) return {205, {}, false}; [[fallthrough]];
        case Shape::Pyr5: return {185, {{2, 0}}, false};             // 축퇴 꼴
        case Shape::Tet4: return {285, {}, elform == 10};            // 축퇴 SOLID185 사면체는 설명서가 권하지 않는다
        case Shape::Tet10: return {187, {}, false};
        case Shape::Hex20: return {186, {{2, 1}}, false};            // 완전 적분
        case Shape::Quad4: case Shape::Tri3:
            return elform == 16 || elform == -16 ? EType{181, {{3, 2}}, false} : EType{181, {{3, 0}}, elform == 2};
        case Shape::Quad8: case Shape::Tri6: return {281, {}, false};
        case Shape::Line2: return {188, {}, false};
        case Shape::Point1: return {21, {{3, 2}}, true};
        case Shape::Other: break;
    }
    return {185, {}, false};
}

class AnsysWriter : public Writer {
public:
    explicit AnsysWriter(const Model& m) : m_(m) {}
    std::string plan(Ledger& led) override;
    void emit(std::ostream& o, const std::vector<std::string>& head) override;
    std::string second(const std::string& first, const std::vector<std::string>& head) const override;
    std::string detailJson() const override;

private:
    struct Row { uint32_t elem; int type, real, section; };
    struct Layer { double t; int mat; double angle; };
    struct Shell { std::vector<Layer> layers; int points = 3; double nloc = 0, thickness = 0, shear = 0, marea = 0; };   // shear 0 이면 ANSYS 가 셈한 가로 전단 강성을 쓴다
    int matOf(const Part* p) const { return p && p->kind != PartKind::Flow && mats_.of(p->mid) ? matNo_.at(p->mid) : noMat_; }
    Shell shellSection(const Part& p, char kind, double t, Ledger& led) const;
    const Model& m_;
    Physics ph_;
    Materials mats_;
    std::vector<std::string> materials_;          // 쓸 줄(MPDATA · TB)
    int noMat_ = 1;                               // 재질이 없는 요소의 번호 — 정의하지 않는다
    Numbering num_;
    std::map<int, int> sectionNo_, matNo_;        // 덱 번호 → 파일 번호
    std::map<EType, int> types_;
    std::vector<Row> rows_;
    std::map<int, Shell> shells_;                 // 섹션 번호 → 층
    std::vector<std::pair<int, double>> masses_;  // 실상수 번호 → 질량
    std::vector<AnsysComponent> comps_;
    LoadPlan load_;                               // 구속 · 하중 · 강체 · 묶음 · 접촉 · 해석 설정
    AnsysParts parts_;                            // 그것을 .cdb 의 덩이와 하중 파일의 줄로 나눈 것
    int noSection_ = 1;                           // 섹션이 없는 요소의 번호 — 정의하지 않는다
    std::string mechanicalJson() const;
};

// 셸 · 두께 셸 섹션 하나(CR SECTYPE · SECDATA · SECOFFSET · SECCONTROL)
AnsysWriter::Shell AnsysWriter::shellSection(const Part& p, char kind, double t, Ledger& led) const {
    static const ShellCard plain;
    const auto& cards = p.composite ? ph_.composites : ph_.shells;
    const auto found = cards.find(p.composite ? p.id : p.secid);
    const ShellCard& c = found == cards.end() ? plain : found->second;
    const auto sec = m_.sections.find(p.secid);
    const int source = p.composite || sec == m_.sections.end() ? p.block : sec->second.block;
    for (const auto& w : c.lost) led.mark(source, Cls::Dropped, w + " 은 옮기지 않았다");
    if (!c.unread.empty()) led.mark(source, Cls::Dropped, c.unread);
    Shell s;
    s.nloc = kind == 't' ? 0 : c.nloc;
    s.marea = c.marea;
    s.points = kind == 't' && !p.composite ? std::max(c.points, 2) : c.points;                 // SOLSH190 은 두께 방향으로 적어도 두 점이다(ER)
    if (s.points % 2 == 0) { ++s.points; led.mark(source, Cls::Approx, "적분점 " + std::to_string(c.points) + " 개를 " + std::to_string(s.points) + " 개로 올렸다 — NUMPT 는 홀수다(심프슨)"); }
    if (s.points > 9) { s.points = 9; led.mark(source, Cls::Approx, "적분점 " + std::to_string(c.points) + " 개를 9 개로 줄였다 — NUMPT 의 상한이다"); }
    double shear = 0;
    if (p.composite)
        for (const Ply& y : p.plies) {
            if (!(y.thickness > 0)) { led.mark(source, Cls::Approx, "두께 0 인 층은 뺐다"); continue; }
            const Law* k = mats_.of(y.mid);
            s.layers.push_back({y.thickness, k ? matNo_.at(y.mid) : noMat_, y.angle});
            s.thickness += y.thickness;
            if (k) shear += k->g() * y.thickness;
        }
    else {
        s.layers.push_back({kind == 't' ? 1.0 : t, matOf(&p), 0});                              // SOLSH190 의 두께는 요소의 모양이다 — 적은 값은 비율로만 쓰인다(ER)
        s.thickness = t;
        if (const Law* k = mats_.of(p.mid); k && p.kind != PartKind::Flow) shear = k->g() * t;
    }
    if (kind == 't') led.mark(source, Cls::Approx, "가로 전단(SHRF " + real(c.shrf) + " · TSHEAR " + real(c.tshear) + ")은 적지 않았다 — SOLSH190 이 제 규칙으로 셈한다");
    else if (c.shear) s.shear = c.shrf * shear;
    return s;
}

std::string AnsysWriter::plan(Ledger& led) {
    std::string why;
    num_ = numberFor(m_, kMaxNumber, led, why);
    if (!why.empty()) return why;
    ledgerNodes(led, m_);

    std::map<int, std::vector<int>> partElems;
    std::map<double, int> massReal;
    std::map<std::tuple<char, double, int, int>, int> ownSection;   // (갈래, 두께, SECID, MID — 층 파트는 -PID) → 섹션 번호
    std::set<int> deckSection, joined, beams;     // 번호를 이미 준 SECID · 응집 요소의 파트 · 보 파트
    ph_ = readPhysics(m_);
    mats_ = chooseMaterials(m_, ph_, ansysCannot, true);
    std::map<int, std::set<std::string>> formulation;
    // 섹션 번호는 9 자리 칸, 재질 번호는 99999 까지다 — 넘는 번호가 있으면 차례대로 1 부터 매긴다(대장에 적는다)
    int nextSection = 1;
    bool bigSection = false, bigMat = false;
    for (const auto& [sid, sc] : m_.sections) { (void)sc; bigSection = bigSection || sid > kMaxNumber / 2; }
    std::set<int> mids;
    for (const auto& [mid, mat] : m_.materials) { (void)mat; mids.insert(mid); }
    for (const auto& [pid, p] : m_.parts) { (void)pid; mids.merge(materialsOf(p)); }
    for (const int mid : mids) bigMat = bigMat || mid > kMaxMaterial;
    for (const auto& [sid, sc] : m_.sections) {
        sectionNo_[sid] = bigSection ? static_cast<int>(sectionNo_.size()) + 1 : sid;
        nextSection = std::max(nextSection, sectionNo_[sid]);
        if (bigSection) led.mark(sc.block, Cls::Approx, "번호 칸을 넘는 SECID 가 있어 섹션 번호를 1 부터 다시 매겼다");
    }
    // 섹션이 없는 요소(솔리드 · 점 · 두께를 모르는 셸)의 섹션 칸 — 정의하지 않은 번호를 준다. 1 을 그냥 두면 덱의 섹션 1 (셸 두께)을 물려받는다
    bool oneTaken = false;
    for (const auto& [sid, no] : sectionNo_) { (void)sid; oneTaken = oneTaken || no == 1; }
    if (oneTaken) noSection_ = ++nextSection;
    nextSection = std::max(nextSection, 1);
    std::set<int> numbers;
    for (const int mid : mids) if (mid > 0) numbers.insert(matNo_[mid] = bigMat ? static_cast<int>(matNo_.size()) + 1 : mid);
    if (bigMat) for (const auto& [mid, mat] : m_.materials) { (void)mid; led.mark(mat.block, Cls::Approx, "ANSYS 의 재질 번호 상한 99999 를 넘는 MID 가 있어 재질 번호를 1 부터 다시 매겼다"); }
    while (numbers.count(noMat_)) ++noMat_;
    for (uint32_t i = 0; i < m_.elems.size(); ++i) {
        const Elem& e = m_.elems[i];
        if (e.family == Family::Discrete || e.family == Family::Seatbelt || e.family == Family::Plotel) continue;
        const auto part = m_.parts.find(e.pid);
        const Part* p = part == m_.parts.end() ? nullptr : &part->second;
        const auto sec = p ? m_.sections.find(p->secid) : m_.sections.end();
        const int ef = !p ? 0 : p->composite ? p->elform : sec == m_.sections.end() ? 0 : sec->second.elform;
        const EType t = etypeOf(e, ef);
        const auto ins = types_.emplace(t, static_cast<int>(types_.size()) + 1);
        Row r{i, ins.first->second, 1, noSection_};
        if (e.family == Family::Mass) {
            const double mass = m_.mass.at(i);
            const auto it = massReal.find(mass);
            r.real = it != massReal.end() ? it->second : static_cast<int>(massReal.size()) + 2;   // 1 은 비워 둔다 — SOLID185 의 모래시계 배율이 실상수 1 을 읽는다
            if (it == massReal.end()) { massReal[mass] = r.real; masses_.push_back({r.real, mass}); }
            if (e.pid > 0) led.mark(e.block, Cls::Approx, "질량 요소의 PID 는 옮기지 않았다");
        } else {
            partElems[e.pid].push_back(num_.elem[i]);
            std::string word = "ELFORM " + std::to_string(ef) + " → 요소 종류 " + std::to_string(t.number);
            for (const auto& k : t.keyopt) word += " KEYOPT(" + std::to_string(k.first) + ")=" + std::to_string(k.second);
            if (p && !t.same) formulation[p->composite ? p->block : sec == m_.sections.end() ? -1 : sec->second.block].insert(word + "(정식이 꼭 같지는 않다)");
            if (t.number == 205) joined.insert(e.pid);
            if (t.number == 205 && e.shape == Shape::Wedge6) led.mark(e.block, Cls::Approx, "응집 쐐기를 INTER205 의 K = L · O = P 로 겹쳐 적었다 — 설명서의 INTER205 그림에는 육면체뿐이라 MAPDL 이 받는지는 확인하지 못했다");
            if (t.number == 188) beams.insert(e.pid);
        }
        if (p && (e.family == Family::Shell || e.family == Family::TShell)) {
            const char kind = e.family == Family::TShell ? 't' : 's';
            double thk = 0;
            if (kind == 's' && p->composite) {
                thk = p->compositeThickness;
                if (m_.shellThickness.count(i)) led.mark(e.block, Cls::Approx, "층 파트의 요소 카드 두께는 쓰지 않았다 — 층 두께의 합이다");
            } else if (kind == 's') {
                bool even = true;
                thk = meanThickness(m_, i, even);
                if (!even) led.mark(m_.shellThickness.count(i) || sec == m_.sections.end() ? e.block : sec->second.block, Cls::Approx, "절점마다 다른 두께를 평균 하나로 냈다");
                if (!(thk > 0) && p->block >= 0) led.mark(p->block, Cls::Dropped, "두께를 알 수 없는 셸이 있다 — 섹션 없이 냈다");
            }
            if (kind == 's' && m_.deck.blocks[static_cast<size_t>(e.block)].keyword.find("_COMPOSITE") != std::string::npos)
                led.mark(e.block, Cls::Dropped, "요소마다의 층(재질 · 각)은 옮기지 않았다 — 합친 두께 하나와 파트의 재질로 냈다");
            if (kind == 't' || thk > 0) {
                const auto key = std::make_tuple(kind, thk, p->secid, p->composite ? -p->id : p->mid);
                const auto it = ownSection.find(key);
                if (it != ownSection.end()) r.section = it->second;
                else {                               // 덱의 섹션 번호는 그 SECID 의 첫 섹션이 갖는다 — 두께나 재질이 다르면 새 번호
                    r.section = !p->composite && sec != m_.sections.end() && deckSection.insert(p->secid).second ? sectionNo_.at(p->secid) : ++nextSection;
                    ownSection[key] = r.section;
                    shells_.emplace(r.section, shellSection(*p, kind, thk, led));
                }
            }
        }
        if (p && p->kind != PartKind::Flow && (t.number == 185 || t.number == 181 || t.number == 190)) {
            const auto h = ph_.hourglass.find(p->hgid);
            const Hourglass& card = h != ph_.hourglass.end() ? h->second : ph_.hourglassDefault;
            const bool reduced = !t.keyopt.empty() && (t.number == 185 ? t.keyopt[0].second == 1 : t.keyopt[0].second == 0);
            if (reduced && p->hgid > 0 && h == ph_.hourglass.end()) { if (p->block >= 0) led.mark(p->block, Cls::Approx, "모래시계 카드(HGID " + std::to_string(p->hgid) + ")를 덱에서 읽지 못했다 — ANSYS 의 기본 제어다"); }
            else if (reduced && card.block >= 0) {
                led.wrote(card.block);
                led.mark(card.block, Cls::Approx, "IHQ " + std::to_string(card.ihq) + " · QM " + real(card.qm) + " 을 옮길 자리가 없다 — ANSYS 의 기본 모래시계 제어로 두었다");
                if (card.q1 != 0 || card.q2 != 0) led.mark(card.block, Cls::Approx, "부피 점성(Q1 · Q2)은 옮기지 않았다");
            } else if (reduced && sec != m_.sections.end()) led.mark(sec->second.block, Cls::Approx, "감차 요소인데 모래시계 카드가 없다 — 두 솔버의 기본 제어가 다르다");
        }
        rows_.push_back(r);
        led.wrote(e.block);
    }
    if (rows_.empty()) return "이 대상으로 옮길 요소가 없다";
    for (const auto& [block, words] : formulation) for (const auto& w : words) led.mark(block, Cls::Approx, w);
    std::set<int> sectionUsed;
    for (const auto& [pid, p] : m_.parts) { if (partElems.count(pid)) sectionUsed.insert(p.secid); }
    for (const auto& [sid, s] : m_.sections) {
        if (const std::string w = otherFormulation(s); !w.empty()) led.mark(s.block, Cls::Dropped, w);
        if (sectionUsed.count(sid)) led.wrote(s.block);
        else led.leave(s.block, Cls::Approx, "옮긴 요소가 쓰지 않는 섹션이 있다 — 쓰지 않았다");
    }
    for (const auto& [pid, p] : m_.parts) {
        if (p.block >= 0) {
            if (partElems.count(pid)) led.wrote(p.block);
            else led.leave(p.block, Cls::Approx, "옮긴 요소가 없는 파트가 있다 — 컴포넌트를 짓지 않았다");
            if (beams.count(pid)) led.mark(p.block, Cls::Dropped, "보 파트에는 단면을 걸지 않았다 — SECTYPE,,BEAM 을 더해야 풀린다");
            if (joined.count(pid)) led.mark(p.block, Cls::Dropped, "응집 요소(INTER205)의 파트다 — 떨어지는 법칙(TB,CZM)을 옮기지 않아 재질을 더해야 풀린다");
        }
        if (const auto it = partElems.find(pid); it != partElems.end()) comps_.push_back({safeName("P", pid, p.title, kMaxName), false, it->second});
    }

    std::map<Family, std::unordered_map<int, uint32_t>> index;
    Family fam = Family::Solid;
    for (const Set& s : m_.sets) if (s.resolved && elementSetFamily(s.kind, fam)) index[fam];
    for (uint32_t i = 0; i < m_.elems.size(); ++i)
        if (auto it = index.find(m_.elems[i].family); it != index.end()) it->second.emplace(m_.elems[i].id, i);
    for (const Set& s : m_.sets) {
        if (!s.resolved) continue;
        AnsysComponent c{setName(s, kMaxName), s.kind == Set::Kind::Node || s.kind == Set::Kind::Segment, {}};
        size_t missing = 0;
        if (s.kind == Set::Kind::Node) {
            for (int id : s.ids) { if (const int n = num_.nodeOf(m_, id)) c.ids.push_back(n); else ++missing; }
            ledgerSet(led, s, missing, s.ids.size());
        } else if (s.kind == Set::Kind::Segment) {
            for (const auto& g : s.segments) {
                bool ok = g[0] > 0 && g[1] > 0 && g[2] > 0;
                for (int id : g) ok = ok && (id <= 0 || m_.node(id));
                if (!ok) { ++missing; continue; }
                for (int id : g) if (id > 0) c.ids.push_back(num_.nodeOf(m_, id));
            }
            ledgerSet(led, s, missing, s.segments.size(), "정의되지 않은 절점의 세그먼트");
        } else if (s.kind == Set::Kind::Part) {
            for (int id : s.ids) {
                const auto it = partElems.find(id);
                if (it == partElems.end()) ++missing;
                else c.ids.insert(c.ids.end(), it->second.begin(), it->second.end());
            }
            ledgerSet(led, s, missing, s.ids.size(), "요소가 없는 파트");
        } else if (elementSetFamily(s.kind, fam) && fam != Family::Discrete) {
            const auto& idx = index[fam];
            for (int id : s.ids) { if (const auto it = idx.find(id); it != idx.end()) c.ids.push_back(num_.elem[it->second]); else ++missing; }
            ledgerSet(led, s, missing, s.ids.size());
        } else continue;
        if (!c.ids.empty()) comps_.push_back(std::move(c));
    }
    for (AnsysComponent& c : comps_) {
        std::sort(c.ids.begin(), c.ids.end());
        c.ids.erase(std::unique(c.ids.begin(), c.ids.end()), c.ids.end());
    }
    std::vector<Note> notes;
    for (const auto& [mid, mat] : m_.materials) {
        (void)mat;
        const Law* k = mats_.of(mid);
        if (!k) continue;
        const auto lines = ansysMaterial(*k, matNo_.at(mid), notes);
        materials_.insert(materials_.end(), lines.begin(), lines.end());
        if (k->kind == Law::Kind::Rigid) notes.push_back({k->block, Cls::Approx, "강체는 새 파일럿 절점에 모든 절점을 묶은 다점 구속으로 냈다 — 요소는 같은 E · PR 의 탄성으로 남고 변형은 0 이다"});
    }
    load_ = planLoads(m_, ph_, mats_, {true, !modelOnly(ansysTarget(), m_)}, led);
    ledgerMaterials(led, m_, ph_, mats_, notes, load_.curves);
    if (!mats_.plan.refuse.empty()) return mats_.plan.refuse;
    WriterContext c{m_, load_, num_, {}, {}, {}, static_cast<int>(types_.size()) + 1, static_cast<int>(masses_.size()) + 2, std::max(noMat_, numbers.empty() ? 0 : *numbers.rbegin()) + 1};
    for (const AnsysComponent& k : comps_) if (k.nodes) c.nsets.push_back({k.name, k.ids});
    c.maxNumber = kMaxNumber;
    parts_ = ansysLoads(c);
    return std::string();
}

// CMBLOCK — 이어진 구간은 「처음 · -마지막」 으로 적는다
void component(std::ostream& o, const AnsysComponent& c) {
    char b[64];
    std::vector<int> items;
    for (size_t i = 0; i < c.ids.size();) {
        size_t j = i;
        while (j + 1 < c.ids.size() && c.ids[j + 1] == c.ids[j] + 1) ++j;
        items.push_back(c.ids[i]);
        if (j == i + 1) items.push_back(c.ids[j]);
        else if (j > i) items.push_back(-c.ids[j]);
        i = j + 1;
    }
    std::snprintf(b, sizeof(b), "%8zu", items.size());
    o << "CMBLOCK," << c.name << ',' << (c.nodes ? "NODE" : "ELEM") << ',' << b << "\n(8i10)\n";
    for (size_t i = 0; i < items.size(); ++i) {
        std::snprintf(b, sizeof(b), "%10d", items[i]);
        o << b << (i % 8 == 7 || i + 1 == items.size() ? "\n" : "");
    }
}

void AnsysWriter::emit(std::ostream& o, const std::vector<std::string>& head) {
    char b[256];
    for (const auto& l : head) o << "! " << l << '\n';
    o << "! this file was NOT checked with ANSYS itself (no license on the exporting machine) - check it before use\n";
    if (!parts_.loads.empty()) o << "! loads, initial velocities and analysis settings are in the second file (*_loads.inp) - read it after this one\n";
    for (const auto& l : parts_.comments) o << "! " << l << '\n';
    if (std::any_of(rows_.begin(), rows_.end(), [&](const Row& r) { const auto p = m_.parts.find(m_.elems[r.elem].pid); return m_.elems[r.elem].family != Family::Mass && matOf(p == m_.parts.end() ? nullptr : &p->second) == noMat_; }))
        o << "! material number " << noMat_ << " is not defined - it marks elements that were written without a material\n";
    for (const auto& [mid, number] : matNo_) if (mid != number) o << "! material " << number << " = deck MID " << mid << '\n';
    o << "/PREP7\n/NOPR\n";
    for (const auto& [t, id] : types_) {
        o << "ET," << id << ',' << t.number << '\n';
        for (const auto& k : t.keyopt) o << "KEYOP," << id << ',' << k.first << ',' << k.second << '\n';
    }
    for (const auto& l : parts_.types) o << l << '\n';
    std::vector<std::pair<int, std::vector<double>>> reals;
    for (const auto& [id, mass] : masses_) reals.push_back({id, {mass}});
    reals.insert(reals.end(), parts_.reals.begin(), parts_.reals.end());
    if (!reals.empty()) {                                      // PR 3.2.18 — 첫 줄 (2i8,6g16.9) · 이어지는 줄 (7g16.9)
        size_t most = 0;
        for (const auto& r : reals) most = std::max(most, r.second.size());
        std::snprintf(b, sizeof(b), "RLBLOCK,%8zu,%8d,%8zu,%8d\n(2i8,6g16.9)\n(7g16.9)\n", reals.size(), reals.back().first, most, 7);
        o << b;
        for (const auto& [id, v] : reals) {
            std::snprintf(b, sizeof(b), "%8d%8zu", id, v.size());
            o << b;
            for (size_t k = 0; k < v.size(); ++k) {
                if (k >= 6 && (k - 6) % 7 == 0) o << '\n';
                std::snprintf(b, sizeof(b), "%16.9E", v[k]);
                o << b;
            }
            o << '\n';
        }
    }
    int maxNode = *std::max_element(num_.node.begin(), num_.node.end());
    for (const auto& n : parts_.nodes) maxNode = std::max(maxNode, n.first);
    std::snprintf(b, sizeof(b), "NBLOCK,6,SOLID,%10d,%10zu\n(3i9,6e21.13e3)\n", maxNode, m_.nodes.size() + parts_.nodes.size());
    o << b;
    // e21.13e3 — 지수 세 자리. C 의 %E 는 두 자리라 직접 맞춘다
    auto field = [](double v, char* out) {
        char t[40];
        std::snprintf(t, sizeof(t), "%.13E", v);
        std::string s(t);
        const size_t e = s.find('E');
        if (e != std::string::npos && s.size() - e == 4) s.insert(e + 2, "0");
        std::snprintf(out, 32, "%21s", s.c_str());
    };
    auto node = [&](int id, double px, double py, double pz) {
        char x[32], y[32], z[32];
        field(px, x);
        field(py, y);
        field(pz, z);
        std::snprintf(b, sizeof(b), "%9d%9d%9d%s%s%s\n", id, 0, 0, x, y, z);
        o << b;
    };
    for (size_t i = 0; i < m_.nodes.size(); ++i) node(num_.node[i], m_.nodes[i].x, m_.nodes[i].y, m_.nodes[i].z);
    for (const auto& [id, x] : parts_.nodes) node(id, x[0], x[1], x[2]);
    o << "N,UNBL,LOC,       -1,\n";
    int maxElem = 0;
    for (const Row& r : rows_) maxElem = std::max(maxElem, num_.elem[r.elem]);
    for (const auto& e : parts_.elements) maxElem = std::max(maxElem, e.id);
    std::snprintf(b, sizeof(b), "EBLOCK,19,SOLID,%10d,%10zu\n(19i9)\n", maxElem, rows_.size() + parts_.elements.size());
    o << b;
    auto element = [&](int mat, int type, int r, int section, int shape, int id, const std::vector<int>& v) {      // PR 3.2.7 — 여덟째 칸이 꼴 표지
        std::snprintf(b, sizeof(b), "%9d%9d%9d%9d%9d%9d%9d%9d%9zu%9d%9d", mat, type, r, section, 0, 0, 0, shape, v.size(), 0, id);
        o << b;
        for (size_t k = 0; k < v.size(); ++k) {
            if (k == 8) o << '\n';
            std::snprintf(b, sizeof(b), "%9d", v[k]);
            o << b;
        }
        o << '\n';
    };
    std::vector<int> v;
    for (const Row& r : rows_) {
        const Elem& e = m_.elems[r.elem];
        const int* n = m_.nodesOf(e);
        v.clear();
        auto put = [&](std::initializer_list<int> ks) { for (int k : ks) v.push_back(num_.nodeOf(m_, n[k])); };
        switch (e.shape) {
            case Shape::Wedge6: put({0, 1, 2, 2, 3, 4, 5, 5}); break;
            case Shape::Pyr5:   put({0, 1, 2, 3, 4, 4, 4, 4}); break;
            case Shape::Tri3:   put({0, 1, 2, 2}); break;
            case Shape::Tri6:   put({0, 1, 2, 2, 3, 4, 2, 5}); break;
            case Shape::Tet10:  for (int k : tet10BaseThenApex()) put({k}); break;
            case Shape::Line2:
                put({0, 1});
                if (const auto k = m_.beamNode3.find(r.elem); k != m_.beamNode3.end()) if (const int t = num_.nodeOf(m_, k->second)) v.push_back(t);
                break;
            default: for (int k = 0; k < e.n; ++k) v.push_back(num_.nodeOf(m_, n[k]));
        }
        const auto p = m_.parts.find(e.pid);
        element(matOf(p == m_.parts.end() ? nullptr : &p->second), r.type, r.real, r.section, 0, num_.elem[r.elem], v);
    }
    for (const auto& e : parts_.elements) element(e.mat, e.type, e.real, noSection_, e.shape, e.id, e.nodes);
    o << "       -1\n";
    for (const auto& c : comps_) component(o, c);
    for (const auto& c : parts_.comps) component(o, c);
    for (const auto* lines : {&materials_, &parts_.properties}) for (const auto& l : *lines) o << l << '\n';
    for (const auto& [id, s] : shells_) {
        o << "SECTYPE," << id << ",SHELL\n";
        for (const Layer& l : s.layers) o << "SECDATA," << real(l.t) << ',' << l.mat << ',' << real(l.angle) << ',' << s.points << '\n';
        if (s.nloc == 1.0) o << "SECOFFSET,TOP\n";
        else if (s.nloc == -1.0) o << "SECOFFSET,BOT\n";
        else if (s.nloc != 0.0) o << "SECOFFSET,USER," << real(0.5 * s.nloc * s.thickness) << '\n';
        if (s.shear > 0 || s.marea != 0) {
            const std::string k = s.shear > 0 ? real(s.shear) : std::string();
            o << "SECCONTROL," << k << ',' << k << ',' << (k.empty() ? "" : "0") << (s.marea != 0 ? "," + real(s.marea) : std::string()) << '\n';
        }
    }
    for (const auto& l : parts_.constraints) o << l << '\n';
    o << "/GOPR\nFINISH\n";
    const auto settings = parts_.loads.empty() ? ansysSettings(load_) : std::vector<std::string>();
    if (settings.empty()) return;
    o << "/SOLU\n";
    for (const auto& l : settings) o << l << '\n';
    o << "FINISH\n";
}

// 하중 파일 — 한 글이 두 자리에서 읽힌다. MAPDL 에서는 .cdb 다음(처음 자리)이라 /SOLU 와 해석 설정이 필요하고, Mechanical 의 명령 개체에서는 이미 /SOLU 안(첫 SOLVE 바로 앞)이라
// 그 둘을 건너뛴다 — 거기서 ANTYPE 을 다시 주면 Mechanical 이 정한 설정이 기본으로 돌아간다(CR ANTYPE). 명령 글은 ASCII 여야 한다(ds_using_cmds_obj_w_MAPDL)
std::string AnsysWriter::second(const std::string& first, const std::vector<std::string>& head) const {
    if (parts_.loads.empty()) return std::string();
    const auto settings = ansysSettings(load_);
    std::string s;
    auto line = [&](const std::string& l) { s += l + '\n'; };
    line(kSecondMark);
    for (const auto& l : head) line("! " + l);
    line("!");
    line("! MAPDL      : read " + first + " first, then this file (/INPUT). Enter /SOLU and SOLVE after that.");
    line("! Mechanical : put this text into a Commands object under the analysis (Environment), Step Selection Mode = First.");
    line("!              The .cdb comes in through External Model with the SAME unit system, and the solver units must be the same too.");
    if (settings.empty()) line("!              This deck's analysis settings were not exported - set the analysis type and the end time yourself.");
    else {
        line(std::string("!              Set these by hand in Analysis Settings (") + (load_.kind == Analysis::Dynamic ? "Transient" : "Static") + " Structural): Step End Time " + real(load_.end) +
             (load_.autoStep ? ", Auto Time Stepping On, Initial/Minimum/Maximum Time Step " + real(load_.dt0) + " / " + real(load_.dtMin) + " / " + real(load_.dtMax) : ", Auto Time Stepping Off, Time Step " + real(load_.dt0)) +
             ", Large Deflection " + (load_.linear ? "Off" : "On"));
    }
    line("*GET,KR_ROUT,ACTIVE,0,ROUT");
    line("*IF,KR_ROUT,NE," + std::to_string(kInSolution) + ",THEN");
    line("/SOLU");
    for (const auto& l : settings) line(l);
    line("*ENDIF");
    for (const auto& l : parts_.loads) line(l);
    line("*IF,KR_ROUT,NE," + std::to_string(kInSolution) + ",THEN");
    line("FINISH");
    line("*ENDIF");
    return s;
}

// Workbench(External Model → Mechanical)로 열 때 오지 않는 것 — 2024 R2 도움말 wb2h_ModelLoadapp · ds_cdb_el_types · ds_import_mesh_dB_contact 의 목록에 없는 것을 센다
std::string AnsysWriter::mechanicalJson() const {
    std::string s;
    auto say = [&](const char* what, size_t n, const std::string& why) {
        if (n) s += (s.empty() ? "" : ", ") + std::string("{\"what\": \"") + what + "\", \"count\": " + std::to_string(n) + ", \"why\": \"" + why + "\"}";
    };
    std::map<int, size_t> count;
    std::map<int, int> number;
    for (const auto& [t, id] : types_) number[id] = t.number;
    for (const Row& r : rows_) ++count[number.at(r.type)];
    say("cohesive_elements", count[205], "INTER205 는 받는 요소 목록에 없다");
    say("beam_elements", count[188], "BEAM188 은 단면이 있어야 온다 — 단면을 옮기지 않았다");
    std::set<std::string> tables;
    for (const auto& l : materials_) if (l.rfind("TB,", 0) == 0) tables.insert(l.substr(l.find(',', 3) + 1, l.find(',', l.find(',', 3) + 1) - l.find(',', 3) - 1));
    say("nonlinear_materials", tables.size(), "재질 가져오기가 받는 비선형은 TB,BISO 뿐이다 — 밀도 · 탄성만 온다. .cdb 의 TB 줄을 본체의 명령 개체에 붙이고 재질 번호를 MATID 로 바꾼다");
    size_t decay = 0, reach = 0, slide = 0;
    for (const auto& c : load_.contacts) decay += c.dc != 0 && c.fd > 0;
    for (const auto& t : load_.ties) { reach += t.body < 0 && t.reach > 0; slide += !t.rotation; }
    say("friction_decay", decay, "실상수 21 · 22(FACT · DC)는 받는 목록에 없다 — 마찰은 동마찰 계수 하나로 온다");
    say("tie_search_distance", reach, "실상수 6(PINB)은 받는 목록에 없다 — 틈이 있는 묶음은 접촉의 Pinball Region 을 손으로 넣어야 묶인다");
    say("tie_translation_only", slide, "TARGE170 의 KEYOPT(4) · (5)는 받는 목록에 없다 — 병진만 묶은 것이 회전까지 묶일 수 있다");
    size_t thick = 0;
    for (const auto& c : load_.contacts) {
        const auto &a = load_.surfaces[static_cast<size_t>(c.a)].faces, &b = load_.surfaces[static_cast<size_t>(c.b)].faces;
        auto shell = [&](const LoadPlan::Facet& f) { return m_.elems[f.elem].family == Family::Shell; };
        thick += std::any_of(a.begin(), a.end(), shell) || std::any_of(b.begin(), b.end(), shell);
    }
    say("contact_shell_thickness", thick, "KEYOPT(11)은 받는 목록에 없다 — 셸의 두께가 접촉에서 빠진다");
    return "{\"checked\": false, \"not_imported\": [" + s + "]}";
}

std::string AnsysWriter::detailJson() const {
    std::string s = "{\"checked_with_ansys\": false, \"element_types\": [";
    bool first = true;
    for (const auto& [t, id] : types_) {
        s += (first ? "" : ", ") + std::string("{\"id\": ") + std::to_string(id) + ", \"element\": " + std::to_string(t.number) + ", \"keyopt\": {";
        for (size_t k = 0; k < t.keyopt.size(); ++k) s += (k ? ", \"" : "\"") + std::to_string(t.keyopt[k].first) + "\": " + std::to_string(t.keyopt[k].second);
        s += "}}";
        first = false;
    }
    return s + "], \"shell_sections\": " + std::to_string(shells_.size()) + ", \"undefined_material\": " + std::to_string(noMat_) + ", \"loads\": " + loadsJson(load_) + ", \"materials\": " + materialsJson(m_, mats_) + ", \"mechanical\": " + mechanicalJson() + ", \"renumbered\": " + renumberJson(m_, num_) + "}";
}

std::unique_ptr<Writer> make(const Model& m) { return std::make_unique<AnsysWriter>(m); }

}  // namespace

const Target& ansysTarget() {
    static const Target t{"ansys", "ANSYS Mechanical", ".cdb", "documentation only - NOT read by ANSYS", RuleTable{kRules, sizeof(kRules) / sizeof(kRules[0])}, &make,
                          false, {Analysis::Explicit, Analysis::Mixed}, false, "_loads.inp"};
    return t;
}

}  // namespace solver_export
}  // namespace KooRemapper
