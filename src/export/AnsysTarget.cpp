// ANSYS 대상 — 가운데 모델을 MAPDL 코드 데이터베이스(.cdb)로 쓴다. NBLOCK · EBLOCK(SOLID 꼴) · CMBLOCK · 셸 섹션 · 점 질량. 이 박스에 ANSYS 가 없어 문서로만 맞췄다
//
// 칸 — NBLOCK (3i9,6e21.13e3) · EBLOCK (19i9) · CMBLOCK (8i10)(Programmer's Reference 3.2). 번호 칸이 9 자리라 999999999 를 넘으면 다시 매긴다.
// 절점 차례(Element Reference 그림을 보고 확인) — SOLID185 I ~ P 는 가운데 모델과 같다 · 쐐기 I J K K M N O O · 피라미드 I J K L M M M M,
//   SOLID285 I J K L · INTER205 바닥 I J K L · 위 M N O P,
//   SOLID186 Q R S T 바닥 변 · U V W X 위 변 · Y Z A B 세로 변, SOLID187 M = I-J · N = J-K · O = K-I · P = I-L · Q = J-L · R = K-L, SHELL181 삼각 I J K K,
//   SHELL281 M N O P 변 차례 · 삼각 I J K K M N K P(P = K-I).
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
constexpr size_t kMaxName = 32;         // CM 의 이름 상한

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
        case Shape::Wedge6: case Shape::Pyr5: return {185, {{2, 0}}, false};   // 축퇴 꼴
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
    std::string detailJson() const override;

private:
    struct Row { uint32_t elem; int type, real, section; };
    struct Shell { std::array<double, 4> t; double nloc; int mid; };
    struct Component { std::string name; bool nodes; std::vector<int> ids; };
    int matOf(const Part* p) const { const auto it = p ? matNo_.find(p->mid) : matNo_.end(); return it == matNo_.end() ? 0 : it->second; }
    const Model& m_;
    Numbering num_;
    std::map<int, int> sectionNo_, matNo_;        // 덱 번호 → 파일 번호
    std::map<EType, int> types_;
    std::vector<Row> rows_;
    std::map<int, Shell> shells_;                 // 섹션 번호 → 두께
    std::vector<std::pair<int, double>> masses_;  // 실상수 번호 → 질량
    std::vector<Component> comps_;
};

std::string AnsysWriter::plan(Ledger& led) {
    std::string why;
    num_ = numberFor(m_, kMaxNumber, led, why);
    if (!why.empty()) return why;
    for (size_t b = 0; b < m_.deck.blocks.size(); ++b)
        if (m_.deck.blocks[b].keyword == "*NODE") led.wrote(static_cast<int>(b), m_.deck.blocks[b].items);

    std::map<int, std::vector<int>> partElems;
    std::map<double, int> massReal;
    std::map<std::pair<std::array<double, 4>, std::pair<int, int>>, int> ownSection;   // (두께, (SECID, MID)) → 새 섹션
    std::map<int, std::set<std::string>> formulation;
    // 섹션 · 재질 번호도 9 자리 칸이다 — 넘는 번호가 있으면 차례대로 1 부터 매긴다(대장에 적는다)
    int nextSection = 1;
    bool bigSection = false, bigMat = false;
    for (const auto& [sid, sc] : m_.sections) { (void)sc; bigSection = bigSection || sid > kMaxNumber / 2; }
    for (const auto& [pid, p] : m_.parts) { (void)pid; bigMat = bigMat || p.mid > kMaxNumber; }
    for (const auto& [sid, sc] : m_.sections) {
        sectionNo_[sid] = bigSection ? static_cast<int>(sectionNo_.size()) + 1 : sid;
        nextSection = std::max(nextSection, sectionNo_[sid]);
        if (bigSection) led.mark(sc.block, Cls::Approx, "번호 칸을 넘는 SECID 가 있어 섹션 번호를 1 부터 다시 매겼다");
    }
    // 섹션이 없는 요소(솔리드 · 점 · 두께를 모르는 셸)의 섹션 칸 — 정의하지 않은 번호를 준다. 1 을 그냥 두면 덱의 섹션 1 (셸 두께)을 물려받는다
    bool oneTaken = false;
    for (const auto& [sid, no] : sectionNo_) { (void)sid; oneTaken = oneTaken || no == 1; }
    const int noSection = oneTaken ? ++nextSection : 1;
    nextSection = std::max(nextSection, 1);
    for (const auto& [pid, p] : m_.parts) {
        (void)pid;
        if (p.mid <= 0) continue;
        matNo_.emplace(p.mid, bigMat ? static_cast<int>(matNo_.size()) + 1 : p.mid);
        if (bigMat && p.block >= 0) led.mark(p.block, Cls::Approx, "번호 칸을 넘는 MID 가 있어 재질 번호를 1 부터 다시 매겼다");
    }
    for (uint32_t i = 0; i < m_.elems.size(); ++i) {
        const Elem& e = m_.elems[i];
        if (e.family == Family::Discrete || e.family == Family::Seatbelt || e.family == Family::Plotel) continue;
        const auto part = m_.parts.find(e.pid);
        const Part* p = part == m_.parts.end() ? nullptr : &part->second;
        const auto sec = p ? m_.sections.find(p->secid) : m_.sections.end();
        const int ef = !p ? 0 : p->composite ? p->elform : sec == m_.sections.end() ? 0 : sec->second.elform;
        const EType t = etypeOf(e, ef);
        const auto ins = types_.emplace(t, static_cast<int>(types_.size()) + 1);
        Row r{i, ins.first->second, 1, noSection};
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
            if (p) formulation[p->secid].insert(word + (t.same ? "" : "(정식이 꼭 같지는 않다)"));
        }
        if (e.family == Family::Shell) {
            std::array<double, 4> thk{};
            const bool own = m_.shellThickness.count(i) != 0;
            if (!m_.shellThicknessOf(i, thk)) {
                led.mark(e.block, Cls::Approx, "두께를 알 수 없는 셸이 있다 — 섹션 없이 냈다");
            } else {
                if (thk[0] != thk[1] || thk[0] != thk[2] || thk[0] != thk[3]) {   // SECDATA 는 두께 하나다
                    const int n = shapeCorners(e.shape);
                    double sum = 0;
                    for (int k = 0; k < n; ++k) sum += thk[static_cast<size_t>(k)];
                    thk.fill(sum / n);
                    led.mark(own ? e.block : sec == m_.sections.end() ? e.block : sec->second.block, Cls::Approx, "절점마다 다른 두께를 평균 하나로 냈다");
                }
                const double nloc = sec == m_.sections.end() ? 0.0 : sec->second.nloc;
                if (!own && p && !p->composite && sec != m_.sections.end()) {
                    r.section = sectionNo_.at(p->secid);
                    shells_.emplace(r.section, Shell{thk, nloc, matOf(p)});
                } else {
                    const auto key = std::make_pair(thk, std::make_pair(p ? p->secid : 0, p ? p->mid : 0));
                    const auto it = ownSection.find(key);
                    r.section = it != ownSection.end() ? it->second : ++nextSection;
                    if (it == ownSection.end()) { ownSection[key] = r.section; shells_.emplace(r.section, Shell{thk, nloc, matOf(p)}); }
                }
            }
        }
        rows_.push_back(r);
        led.wrote(e.block);
    }
    if (rows_.empty()) return "이 대상으로 옮길 요소가 없다";
    for (const auto& [sid, words] : formulation)
        if (const auto s = m_.sections.find(sid); s != m_.sections.end())
            for (const auto& w : words) led.mark(s->second.block, Cls::Approx, w);
    std::set<int> sectionUsed;
    for (const auto& [pid, p] : m_.parts) { if (partElems.count(pid)) sectionUsed.insert(p.secid); }
    for (const auto& [sid, s] : m_.sections) {
        led.wrote(s.block);
        if (const std::string w = otherFormulation(s); !w.empty()) led.mark(s.block, Cls::Dropped, w);
        if (!sectionUsed.count(sid)) led.mark(s.block, Cls::Approx, "옮긴 요소가 쓰지 않는 섹션이 있다 — 쓰지 않았다");
    }
    for (const auto& [pid, p] : m_.parts) {
        if (p.block >= 0) {
            led.wrote(p.block);
            if (!partElems.count(pid)) led.mark(p.block, Cls::Approx, "옮긴 요소가 없는 파트가 있다 — 컴포넌트를 짓지 않았다");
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
        Component c{setName(s, kMaxName), s.kind == Set::Kind::Node || s.kind == Set::Kind::Segment, {}};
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
    for (Component& c : comps_) {
        std::sort(c.ids.begin(), c.ids.end());
        c.ids.erase(std::unique(c.ids.begin(), c.ids.end()), c.ids.end());
    }
    return std::string();
}

void AnsysWriter::emit(std::ostream& o, const std::vector<std::string>& head) {
    char b[256];
    for (const auto& l : head) o << "! " << l << '\n';
    o << "! this file was NOT checked with ANSYS itself (no license on the exporting machine) - check it before use\n"
         "! element material numbers are the deck's MIDs; no material property (MP/TB) is written\n"
         "/PREP7\n/NOPR\n";
    for (const auto& [t, id] : types_) {
        o << "ET," << id << ',' << t.number << '\n';
        for (const auto& k : t.keyopt) o << "KEYOPT," << id << ',' << k.first << ',' << k.second << '\n';
    }
    for (const auto& [id, mass] : masses_) o << "R," << id << ',' << real(mass) << '\n';
    for (const auto& [id, s] : shells_) {
        o << "SECTYPE," << id << ",SHELL\nSECDATA," << real(s.t[0]) << ',' << (s.mid > 0 ? std::to_string(s.mid) : std::string()) << '\n';
        if (s.nloc == 1.0) o << "SECOFFSET,TOP\n";
        else if (s.nloc == -1.0) o << "SECOFFSET,BOT\n";
        else if (s.nloc != 0.0) o << "SECOFFSET,USER," << real(0.5 * s.nloc * s.t[0]) << '\n';
    }
    const int maxNode = *std::max_element(num_.node.begin(), num_.node.end());
    std::snprintf(b, sizeof(b), "NBLOCK,6,SOLID,%10d,%10zu\n(3i9,6e21.13e3)\n", maxNode, m_.nodes.size());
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
    for (size_t i = 0; i < m_.nodes.size(); ++i) {
        const Node& n = m_.nodes[i];
        char x[32], y[32], z[32];
        field(n.x, x);
        field(n.y, y);
        field(n.z, z);
        std::snprintf(b, sizeof(b), "%9d%9d%9d%s%s%s\n", num_.node[i], 0, 0, x, y, z);
        o << b;
    }
    o << "N,UNBL,LOC,       -1,\n";
    int maxElem = 0;
    for (const Row& r : rows_) maxElem = std::max(maxElem, num_.elem[r.elem]);
    std::snprintf(b, sizeof(b), "EBLOCK,19,SOLID,%10d,%10zu\n(19i9)\n", maxElem, rows_.size());
    o << b;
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
        const int mat = std::max(1, matOf(p == m_.parts.end() ? nullptr : &p->second));
        std::snprintf(b, sizeof(b), "%9d%9d%9d%9d%9d%9d%9d%9d%9zu%9d%9d", mat, r.type, r.real, r.section, 0, 0, 0, 0, v.size(), 0, num_.elem[r.elem]);
        o << b;
        for (size_t k = 0; k < v.size(); ++k) {
            if (k == 8) o << '\n';
            std::snprintf(b, sizeof(b), "%9d", v[k]);
            o << b;
        }
        o << '\n';
    }
    o << "       -1\n";
    for (const Component& c : comps_) {
        std::vector<int> items;                  // 이어진 구간은 「처음 · -마지막」 으로 적는다
        for (size_t i = 0; i < c.ids.size();) {
            size_t j = i;
            while (j + 1 < c.ids.size() && c.ids[j + 1] == c.ids[j] + 1) ++j;
            items.push_back(c.ids[i]);
            if (j == i + 1) items.push_back(c.ids[j]);
            else if (j > i) items.push_back(-c.ids[j]);
            i = j + 1;
        }
        std::snprintf(b, sizeof(b), "%zu", items.size());
        o << "CMBLOCK," << c.name << ',' << (c.nodes ? "NODE" : "ELEM") << ',' << b << "\n(8i10)\n";
        for (size_t i = 0; i < items.size(); ++i) {
            std::snprintf(b, sizeof(b), "%10d", items[i]);
            o << b << (i % 8 == 7 || i + 1 == items.size() ? "\n" : "");
        }
    }
    o << "/GOPR\nFINISH\n";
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
    return s + "], \"shell_sections\": " + std::to_string(shells_.size()) + ", \"renumbered\": " + renumberJson(m_, num_) + "}";
}

std::unique_ptr<Writer> make(const Model& m) { return std::make_unique<AnsysWriter>(m); }

}  // namespace

const Target& ansysTarget() {
    static const Target t{"ansys", "ANSYS Mechanical", ".cdb", "documentation only - NOT read by ANSYS", RuleTable{kRules, sizeof(kRules) / sizeof(kRules[0])}, &make,
                          false, {Analysis::Explicit, Analysis::Mixed}};
    return t;
}

}  // namespace solver_export
}  // namespace KooRemapper
