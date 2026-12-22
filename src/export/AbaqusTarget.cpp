// Abaqus 대상 — 가운데 모델을 .inp(납작한 꼴 — *PART · *ASSEMBLY 없이)로 쓴다. 절점 · 요소 · 요소/절점 세트 · 표면 · 점 질량
//
// 절점 차례는 10 절점 사면체만 바꾸고(tet10BaseThenApex) 나머지는 가운데 모델과 같다 — UG 28.1.4(C3D4 · C3D5 · C3D6 · C3D8 · C3D10 · C3D20), 29.6.7(S3R · S4R · S8R · STRI65), 29.6.8(SC6R · SC8R) 의 그림을
//   보고 확인했다(중간절점 — C3D10 5 = 1-2 · 6 = 2-3 · 7 = 3-1 · 8 = 1-4 · 9 = 2-4 · 10 = 3-4, C3D20 9 ~ 12 바닥 변 · 13 ~ 16 위 변 · 17 ~ 20 세로 변).
// 섹션 · 재질은 짓지 않는다 — 빈 껍데기를 만들면 풀이가 조용히 틀린 값으로 돈다. 섹션 값은 주석과 보고에 둔다.
// 규칙 — 정수는 9 자리 · 이름은 80 자(영문자로 시작 · 마침표 없음 · 대소문자 무관) · 7 비트 ASCII · 자료 줄은 정수 16 개 · 80 글자(KW *ELEMENT), 그 밖의 줄은 256 글자(UG 1.2.1)
#include "export/ExportTarget.h"

#include <algorithm>
#include <map>
#include <set>
#include <unordered_map>

namespace KooRemapper {
namespace solver_export {
namespace {

const Rule kRules[] = {
#include "rules/abaqus.inc"
};
constexpr int kMaxNumber = 999999999;   // UG 2.1.1 · 2.2.1
constexpr size_t kMaxName = 80;         // UG 1.2.1

// 요소 이름 — 꼴과 LS-DYNA 정식(ELFORM)으로 고른다. same 이 거짓이면 정식이 꼭 같지는 않다
struct TypeName { const char* name; bool same; };
TypeName typeOf(const Elem& e, int elform) {
    const bool tshell = e.family == Family::TShell;
    switch (e.shape) {
        case Shape::Hex8:
            if (tshell) return {"SC8R", elform == 1};
            switch (elform) {
                case 0: case 1: return {"C3D8R", elform == 1};                    // 한 점 적분 + 모래시계 제어(0 은 벌집 정식 — 한 점이지만 같지 않다)
                case 2: return {"C3D8", true};                                    // 선택 감차(부피 항) — UG 28.1.1
                case -1: case -2:                                                  // 납작한 육면체의 전단 잠김을 줄인 정식
                case 18: case -18: case 62: return {"C3D8I", false};              // 비적합 · 강화 변형률
                case 19: case -19: case 20: return {"COH3D8", elform == 19};      // 응집 요소
                default: return {"C3D8", false};
            }
        case Shape::Wedge6:
            if (tshell) return {"SC6R", elform == 1};
            if (elform == 21 || elform == -21 || elform == 22 || elform == 19 || elform == 20) return {"COH3D6", elform == 21};
            return {"C3D6", elform == 15};
        case Shape::Pyr5:   return {"C3D5", false};
        case Shape::Tet4:   return {"C3D4", elform == 10};
        case Shape::Tet10:  return elform == 17 ? TypeName{"C3D10M", false} : TypeName{"C3D10", false};
        case Shape::Hex20:  return {"C3D20", false};
        case Shape::Quad4:  return elform == 16 || elform == -16 ? TypeName{"S4", false} : TypeName{"S4R", elform == 2};
        case Shape::Tri3:   return {"S3R", false};
        case Shape::Quad8:  return {"S8R", false};
        case Shape::Tri6:   return {"STRI65", false};
        case Shape::Line2:  return {"B31", false};
        case Shape::Point1: return {"MASS", true};
        case Shape::Other:  break;
    }
    return {"", false};
}

// 자료 줄 짜기 — 쉼표로 잇고 한 줄에 값 maxItems 개 · maxChars 글자까지. carry 면 이어지는 줄 앞을 쉼표로 끝낸다(*ELEMENT)
class DataLine {
public:
    DataLine(std::ostream& o, bool carry, size_t maxItems = 16, size_t maxChars = 80) : o_(o), carry_(carry), maxItems_(maxItems), maxChars_(maxChars) {}
    void add(const std::string& s) {
        if (items_ && (items_ == maxItems_ || line_.size() + s.size() + 2 > maxChars_)) { o_ << line_ << (carry_ ? ",\n" : "\n"); line_.clear(); items_ = 0; }
        if (items_) line_ += ',';
        line_ += s;
        ++items_;
    }
    void end() { if (items_) o_ << line_ << '\n'; line_.clear(); items_ = 0; }

private:
    std::ostream& o_;
    bool carry_;
    size_t maxItems_, maxChars_, items_ = 0;
    std::string line_;
};

class AbaqusWriter : public Writer {
public:
    explicit AbaqusWriter(const Model& m) : m_(m) {}
    std::string plan(Ledger& led) override;
    void emit(std::ostream& o, const std::vector<std::string>& head) override;
    std::string detailJson() const override;

private:
    struct Group { std::string type, elset; std::vector<uint32_t> elems; double mass = 0; };
    struct Surface { std::string name; std::vector<std::pair<int, std::string>> faces; };
    const Model& m_;
    Numbering num_;
    std::vector<Group> groups_;                          // 요소 블록(파트 · 종류마다)
    std::vector<std::string> sectionNotes_;              // 주석으로 적는 섹션 값
    std::vector<std::pair<std::string, std::vector<int>>> nsets_, elsets_;
    std::vector<std::pair<std::string, std::vector<std::string>>> partSets_;
    std::vector<Surface> surfaces_;
    std::map<std::string, size_t> types_;
};

std::string AbaqusWriter::plan(Ledger& led) {
    std::string why;
    num_ = numberFor(m_, kMaxNumber, led, why);
    if (!why.empty()) return why;
    for (size_t b = 0; b < m_.deck.blocks.size(); ++b)
        if (m_.deck.blocks[b].keyword == "*NODE") led.wrote(static_cast<int>(b), m_.deck.blocks[b].items);

    auto elformOf = [&](int pid) {
        const auto p = m_.parts.find(pid);
        if (p == m_.parts.end()) return 0;
        if (p->second.composite) return p->second.elform;
        const auto s = m_.sections.find(p->second.secid);
        return s == m_.sections.end() ? 0 : s->second.elform;
    };
    std::map<std::pair<int, std::string>, size_t> at;    // (PID, 종류) → 묶음
    std::map<double, size_t> massAt;                     // 질량 → 묶음
    std::map<int, std::set<std::string>> formulation;    // 섹션 → 「ELFORM n → 이름(같지 않음)」
    std::set<int> pidsWritten;
    for (uint32_t i = 0; i < m_.elems.size(); ++i) {
        const Elem& e = m_.elems[i];
        if (e.family == Family::Discrete || e.family == Family::Seatbelt || e.family == Family::Plotel) continue;
        if (e.family == Family::Mass) {
            const double mass = m_.mass.at(i);
            const auto it = massAt.find(mass);
            const size_t g = it != massAt.end() ? it->second : groups_.size();
            if (it == massAt.end()) { massAt[mass] = g; groups_.push_back({"MASS", "MASS_" + std::to_string(massAt.size()), {}, mass}); }
            groups_[g].elems.push_back(i);
            if (e.pid > 0) led.mark(e.block, Cls::Approx, "질량 요소의 PID 는 옮기지 않았다");
        } else {
            const int ef = elformOf(e.pid);
            const TypeName t = typeOf(e, ef);
            const auto key = std::make_pair(e.pid, std::string(t.name));
            const auto it = at.find(key);
            const size_t g = it != at.end() ? it->second : groups_.size();
            if (it == at.end()) {
                at[key] = g;
                groups_.push_back({t.name, safeName("P", e.pid, m_.parts.at(e.pid).title, kMaxName), {}, 0});
                formulation[m_.parts.at(e.pid).secid].insert("ELFORM " + std::to_string(ef) + " → " + t.name + (t.same ? "" : "(정식이 꼭 같지는 않다)"));
            }
            groups_[g].elems.push_back(i);
            pidsWritten.insert(e.pid);
        }
        led.wrote(e.block);
    }
    if (groups_.empty()) return "이 대상으로 옮길 요소가 없다";
    for (const Group& g : groups_) types_[g.type] += g.elems.size();
    for (const auto& [sid, words] : formulation)
        if (const auto s = m_.sections.find(sid); s != m_.sections.end())
            for (const auto& w : words) led.mark(s->second.block, Cls::Approx, w);
    for (const auto& [sid, s] : m_.sections) {
        (void)sid;
        led.wrote(s.block);
        if (const std::string w = otherFormulation(s); !w.empty()) led.mark(s.block, Cls::Dropped, w);
    }

    for (const auto& [pid, p] : m_.parts) {
        if (p.block >= 0) {
            led.wrote(p.block);
            if (!pidsWritten.count(pid)) led.mark(p.block, Cls::Approx, "옮긴 요소가 없는 파트가 있다 — 요소 세트를 짓지 않았다");
        }
        if (!pidsWritten.count(pid)) continue;
        std::string n = safeName("P", pid, p.title, kMaxName) + ": MID " + std::to_string(p.mid);
        if (p.composite) n += ", *PART_COMPOSITE ELFORM " + std::to_string(p.elform) + ", total thickness " + real(p.compositeThickness);
        else if (const auto s = m_.sections.find(p.secid); s != m_.sections.end()) {
            n += ", SECID " + std::to_string(p.secid) + " " + s->second.keyword + " ELFORM " + std::to_string(s->second.elform);
            if (s->second.keyword == "*SECTION_SHELL")
                n += ", T1-T4 " + real(s->second.t[0]) + " " + real(s->second.t[1]) + " " + real(s->second.t[2]) + " " + real(s->second.t[3]) + ", NLOC " + real(s->second.nloc);
        } else n += ", SECID " + std::to_string(p.secid) + " (no *SECTION in the deck)";
        sectionNotes_.push_back(n);
    }
    if (!m_.shellThickness.empty()) sectionNotes_.push_back("note: " + std::to_string(m_.shellThickness.size()) + " shell elements carry their own thickness on the element card (not written)");
    for (const auto& [ei, t] : m_.shellThickness) { (void)t; led.mark(m_.elems[ei].block, Cls::Approx, "요소마다의 두께를 옮기지 않았다(단계 3)"); }

    // 세트 · 표면
    std::map<Family, std::unordered_map<int, uint32_t>> index;
    Family fam = Family::Solid;
    for (const Set& s : m_.sets) if (s.resolved && elementSetFamily(s.kind, fam)) index[fam];
    for (uint32_t i = 0; i < m_.elems.size(); ++i)
        if (auto it = index.find(m_.elems[i].family); it != index.end()) it->second.emplace(m_.elems[i].id, i);
    std::vector<size_t> segSets;
    for (size_t si = 0; si < m_.sets.size(); ++si) {
        const Set& s = m_.sets[si];
        if (!s.resolved) continue;
        size_t missing = 0;
        if (s.kind == Set::Kind::Segment) { segSets.push_back(si); continue; }
        if (s.kind == Set::Kind::Node) {
            std::vector<int> ids;
            for (int id : s.ids) { if (const int n = num_.nodeOf(m_, id)) ids.push_back(n); else ++missing; }
            ledgerSet(led, s, missing, s.ids.size());
            if (!ids.empty()) nsets_.push_back({setName(s, kMaxName), std::move(ids)});
        } else if (s.kind == Set::Kind::Part) {
            std::vector<std::string> names;
            for (int id : s.ids) { if (pidsWritten.count(id)) names.push_back(safeName("P", id, m_.parts.at(id).title, kMaxName)); else ++missing; }
            ledgerSet(led, s, missing, s.ids.size(), "요소가 없는 파트");
            if (!names.empty()) partSets_.push_back({setName(s, kMaxName), std::move(names)});
        } else if (elementSetFamily(s.kind, fam) && fam != Family::Discrete) {
            std::vector<int> ids;
            const auto& idx = index[fam];
            for (int id : s.ids) { if (const auto it = idx.find(id); it != idx.end()) ids.push_back(num_.elem[it->second]); else ++missing; }
            ledgerSet(led, s, missing, s.ids.size());
            if (!ids.empty()) elsets_.push_back({setName(s, kMaxName), std::move(ids)});
        }
    }
    // 면 번호 — UG 28.1.4 「Element faces」 표(코너 묶음으로 찾는다)
    static const std::map<int, std::vector<std::set<int>>> faceTable = {
        {4, {{0, 1, 2}, {0, 3, 1}, {1, 3, 2}, {2, 3, 0}}},
        {5, {{0, 1, 2, 3}, {0, 4, 1}, {1, 4, 2}, {2, 4, 3}, {3, 4, 0}}},
        {6, {{0, 1, 2}, {3, 5, 4}, {0, 3, 4, 1}, {1, 4, 5, 2}, {2, 5, 3, 0}}},
        {8, {{0, 1, 2, 3}, {4, 7, 6, 5}, {0, 4, 5, 1}, {1, 5, 6, 2}, {2, 6, 7, 3}, {3, 7, 4, 0}}}};
    const auto hits = segmentFaces(m_, segSets);
    for (size_t k = 0; k < segSets.size(); ++k) {
        const Set& s = m_.sets[segSets[k]];
        Surface sf;
        sf.name = setName(s, kMaxName);
        size_t missing = 0, shared = 0;
        std::set<std::pair<int, std::string>> seen;
        for (const FaceHit& h : hits[k]) {
            if (h.elem < 0) { ++missing; continue; }
            const Elem& e = m_.elems[static_cast<size_t>(h.elem)];
            shared += h.shared;
            std::string label = h.face == 0 ? "SPOS" : "SNEG";
            if (e.family != Family::Shell) {
                const auto& corners = shapeFaces(e.shape)[static_cast<size_t>(h.face)];
                const std::set<int> want(corners.begin(), corners.end());
                const auto& t = faceTable.at(shapeCorners(e.shape));
                label = "S" + std::to_string(std::find(t.begin(), t.end(), want) - t.begin() + 1);
            }
            if (seen.insert({num_.elem[static_cast<size_t>(h.elem)], label}).second) sf.faces.push_back({num_.elem[static_cast<size_t>(h.elem)], label});
        }
        ledgerSet(led, s, missing, s.segments.size(), "옮긴 요소의 면이 아닌 세그먼트");
        if (shared) for (int b : s.blocks) led.mark(b, Cls::Approx, "솔리드와 셸이 겹친 면 " + std::to_string(shared) + " 개는 솔리드의 면으로 냈다");
        if (!sf.faces.empty()) surfaces_.push_back(std::move(sf));
    }
    return std::string();
}

void AbaqusWriter::emit(std::ostream& o, const std::vector<std::string>& head) {
    o << "*HEADING\n" << (head.empty() ? std::string("LS-DYNA deck") : head.front().substr(0, 80)) << '\n';
    for (const auto& l : head) o << "** " << l << '\n';
    o << "** no *MATERIAL, *SOLID SECTION or *SHELL SECTION is written - add them (or export again once materials are supported) before running\n";
    o << "*NODE, NSET=NALL\n";
    for (size_t i = 0; i < m_.nodes.size(); ++i) {
        const Node& n = m_.nodes[i];
        o << num_.node[i] << ", " << real(n.x) << ", " << real(n.y) << ", " << real(n.z) << '\n';
    }
    for (const Group& g : groups_) {
        o << "*ELEMENT, TYPE=" << g.type << ", ELSET=" << g.elset << '\n';
        DataLine d(o, true);
        for (uint32_t i : g.elems) {
            const Elem& e = m_.elems[i];
            d.add(std::to_string(num_.elem[i]));
            for (int k = 0; k < e.n; ++k)
                d.add(std::to_string(num_.nodeOf(m_, m_.nodesOf(e)[e.shape == Shape::Tet10 ? tet10BaseThenApex()[static_cast<size_t>(k)] : k])));
            if (const auto n3 = m_.beamNode3.find(i); n3 != m_.beamNode3.end())
                if (const int t = num_.nodeOf(m_, n3->second)) d.add(std::to_string(t));
            d.end();
        }
        if (g.type == "MASS") o << "*MASS, ELSET=" << g.elset << '\n' << real(g.mass) << ",\n";
    }
    if (!sectionNotes_.empty()) o << "** --- section data of the deck (comments only) ---\n";
    for (const auto& n : sectionNotes_) o << "** " << n << '\n';
    for (const auto& [name, parts] : partSets_) {
        o << "*ELSET, ELSET=" << name << '\n';
        DataLine d(o, false, 16, 250);
        for (const auto& p : parts) d.add(p);
        d.end();
    }
    for (const auto& [what, sets] : {std::make_pair("*ELSET, ELSET=", &elsets_), std::make_pair("*NSET, NSET=", &nsets_)})
        for (const auto& [name, ids] : *sets) {
            o << what << name << '\n';
            DataLine d(o, false);
            for (int id : ids) d.add(std::to_string(id));
            d.end();
        }
    for (const Surface& s : surfaces_) {
        o << "*SURFACE, NAME=" << s.name << ", TYPE=ELEMENT\n";
        for (const auto& [e, f] : s.faces) o << e << ", " << f << '\n';
    }
}

std::string AbaqusWriter::detailJson() const {
    std::string s = "{\"element_types\": {";
    bool first = true;
    for (const auto& [t, n] : types_) { s += (first ? "\"" : ", \"") + t + "\": " + std::to_string(n); first = false; }
    return s + "}, \"sections_written\": false, \"renumbered\": " + renumberJson(m_, num_) + "}";
}

std::unique_ptr<Writer> make(const Model& m) { return std::make_unique<AbaqusWriter>(m); }

}  // namespace

const Target& abaqusTarget() {
    static const Target t{"abaqus", "Abaqus", ".inp", "CalculiX ccx 2.17 (not with Abaqus itself)", RuleTable{kRules, sizeof(kRules) / sizeof(kRules[0])}, &make,
                          false, {Analysis::Mixed}};
    return t;
}

}  // namespace solver_export
}  // namespace KooRemapper
