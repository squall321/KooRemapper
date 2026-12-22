// Abaqus 대상 — 가운데 모델을 .inp(납작한 꼴 — *PART · *ASSEMBLY 없이)로 쓴다. 절점 · 요소 · 재질 · 섹션 · 강체 · 요소/절점 세트 · 표면 · 점 질량
//
// 절점 차례는 10 절점 사면체만 바꾸고(tet10BaseThenApex) 나머지는 가운데 모델과 같다 — UG 28.1.4(C3D4 · C3D5 · C3D6 · C3D8 · C3D10 · C3D20), 29.6.7(S3R · S4R · S8R · STRI65), 29.6.8(SC6R · SC8R) 의 그림을
//   보고 확인했다(중간절점 — C3D10 5 = 1-2 · 6 = 2-3 · 7 = 3-1 · 8 = 1-4 · 9 = 2-4 · 10 = 3-4, C3D20 9 ~ 12 바닥 변 · 13 ~ 16 위 변 · 17 ~ 20 세로 변).
// 재질 줄은 AbaqusMaterial.cpp 가 짓는다. 재질이 없는 파트(흐르는 파트 · 카드가 덱에 없는 재질)에는 섹션을 걸지 않는다 — 빈 껍데기를 만들면 풀이가 조용히 틀린 값으로 돈다.
// 규칙 — 정수는 9 자리 · 이름은 80 자(영문자로 시작 · 마침표 없음 · 대소문자 무관) · 7 비트 ASCII · 자료 줄은 정수 16 개 · 80 글자(KW *ELEMENT), 그 밖의 줄은 256 글자(UG 1.2.1)
#include "export/ExportPhysics.h"
#include "export/ExportTarget.h"

#include <algorithm>
#include <cmath>
#include <limits>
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
    struct Slice { char kind; std::vector<uint32_t> elems; std::set<std::string> types; };   // 한 파트에서 섹션 하나를 거는 요소들
    struct RigidBody { int node; std::array<double, 3> at; std::string elset; bool centre; std::array<bool, 6> fixed; };
    void physics(Ledger& led);
    void section(const Part& p, const Slice& s, double t, const std::string& elset, Ledger& led);
    std::string controls(const Part& p, const Slice& s, Ledger& led);
    void rigidBody(const Part& p, const Law& law);
    std::string materialName(int mid) const { return safeName("M", mid, m_.materials.at(mid).title, kMaxName); }
    const Model& m_;
    Physics ph_;
    Materials mats_;
    std::vector<std::string> materials_, sections_;      // 쓸 줄
    std::map<std::string, std::string> controls_;        // *SECTION CONTROLS 이름 → HOURGLASS 값
    std::vector<std::pair<std::string, std::vector<int>>> slices_;   // 섹션마다의 요소 세트(파트가 둘 이상의 섹션으로 갈릴 때)
    std::vector<RigidBody> rigid_;
    size_t sectionCount_ = 0;
    Numbering num_;
    std::vector<Group> groups_;                          // 요소 블록(파트 · 종류마다)
    std::vector<std::string> bare_;                      // 섹션을 걸지 않은 파트 — 파일의 주석으로 적는다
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
    std::map<int, std::set<std::string>> formulation;    // 섹션(층 파트는 *PART_COMPOSITE) 블록 → 「ELFORM n → 이름」 — 꼭 같지는 않은 것만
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
                const Part& p = m_.parts.at(e.pid);
                const auto sec = m_.sections.find(p.secid);
                if (!t.same) formulation[p.composite ? p.block : sec == m_.sections.end() ? -1 : sec->second.block].insert("ELFORM " + std::to_string(ef) + " → " + t.name + "(정식이 꼭 같지는 않다)");
            }
            groups_[g].elems.push_back(i);
            pidsWritten.insert(e.pid);
        }
        led.wrote(e.block);
    }
    if (groups_.empty()) return "이 대상으로 옮길 요소가 없다";
    for (const Group& g : groups_) types_[g.type] += g.elems.size();
    for (const auto& [block, words] : formulation) for (const auto& w : words) led.mark(block, Cls::Approx, w);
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
    }
    physics(led);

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
    return mats_.plan.refuse;
}

// 재질 · 섹션 · 강체 — 묶음(groups_)을 지은 뒤
void AbaqusWriter::physics(Ledger& led) {
    ph_ = readPhysics(m_);
    mats_ = chooseMaterials(m_, ph_, [&](const Law& k) { return abaqusCannot(k, ph_.implicit); });
    std::vector<Note> notes;
    auto shortestEdge = [&](int mid) {                    // 균열 재질을 쓰는 가장 짧은 요소 변
        double least = std::numeric_limits<double>::infinity();
        for (const Elem& e : m_.elems) {
            const auto p = m_.parts.find(e.pid);
            if (p == m_.parts.end() || p->second.mid != mid) continue;
            const int* n = m_.nodesOf(e);
            for (const auto& f : shapeFaces(e.shape))
                for (size_t k = 0; k < f.size(); ++k) {
                    const Node &a = *m_.node(n[f[k]]), &b = *m_.node(n[f[(k + 1) % f.size()]]);
                    const double d = std::sqrt((a.x - b.x) * (a.x - b.x) + (a.y - b.y) * (a.y - b.y) + (a.z - b.z) * (a.z - b.z));
                    if (d > 0) least = std::min(least, d);
                }
        }
        return std::isfinite(least) ? least : 1.0;
    };
    for (const auto& [mid, mat] : m_.materials) {
        (void)mat;
        const Law* k = mats_.of(mid);
        if (!k) continue;
        const auto lines = abaqusMaterial(*k, materialName(mid), k->kind == Law::Kind::Crack ? shortestEdge(mid) : 0, ph_.implicit, notes);
        materials_.insert(materials_.end(), lines.begin(), lines.end());
        if (k->kind == Law::Kind::Rigid) notes.push_back({k->block, Cls::Approx, "강체는 *RIGID BODY 와 새 기준 절점으로 냈다 — E · PR 은 강체의 변형에 쓰이지 않고 접촉 강성도 정하지 않는다"});
    }
    ledgerMaterials(led, m_, ph_, mats_, notes);

    std::map<int, std::map<std::pair<char, double>, Slice>> slices;   // 파트 → (갈래, 셸 두께) → 요소
    for (const Group& g : groups_) {
        if (g.type == "MASS") continue;
        for (const uint32_t i : g.elems) {
            const Elem& e = m_.elems[i];
            const Part& p = m_.parts.at(e.pid);
            const char kind = e.family == Family::TShell ? 't' : e.family == Family::Shell ? 's' : e.shape == Shape::Line2 ? 'b' : g.type.rfind("COH", 0) == 0 ? 'c' : 'd';
            double t = 0;
            if (kind == 's' && !p.composite) {
                bool even = true;
                t = meanThickness(m_, i, even);
                const auto sec = m_.sections.find(p.secid);
                if (!even) led.mark(m_.shellThickness.count(i) || sec == m_.sections.end() ? e.block : sec->second.block, Cls::Approx, "절점마다 다른 두께를 평균 하나로 냈다");
            }
            if (kind == 's' && p.composite && m_.shellThickness.count(i)) led.mark(e.block, Cls::Approx, "층 파트의 요소 카드 두께는 쓰지 않았다 — 층 두께의 합이다");
            if (kind == 's' && m_.deck.blocks[static_cast<size_t>(e.block)].keyword.find("_COMPOSITE") != std::string::npos)
                led.mark(e.block, Cls::Dropped, "요소마다의 층(재질 · 각)은 옮기지 않았다 — 합친 두께 하나와 파트의 재질로 냈다");
            Slice& s = slices[e.pid][{kind, t}];
            s.kind = kind;
            s.elems.push_back(i);
            s.types.insert(g.type);
        }
    }
    std::set<int> withSection, used;
    int nth = 0;
    for (const auto& [pid, all] : slices) {
        const Part& p = m_.parts.at(pid);
        const std::string elset = safeName("P", pid, p.title, kMaxName);
        used.insert(p.secid);
        std::string missing = p.kind == PartKind::Flow ? "flowing (ALE/Eulerian) part - mesh only" : "";
        for (const int mid : materialsOf(p)) if (missing.empty() && !mats_.of(mid)) missing = "no material (MID " + std::to_string(mid) + ")";
        for (const auto& [key, s] : all) {
            std::string none = missing;
            if (none.empty() && s.kind == 'b') {
                none = "beam section";
                if (p.block >= 0) led.mark(p.block, Cls::Dropped, "보 파트에는 단면과 재질을 걸지 않았다 — *BEAM SECTION 을 더해야 풀린다");
            }
            if (none.empty() && s.kind == 's' && !p.composite && !(key.second > 0)) {
                none = "shell thickness is not known";
                if (p.block >= 0) led.mark(p.block, Cls::Dropped, "두께를 알 수 없는 셸이 있다 — 섹션을 걸지 않았다");
            }
            if (!none.empty()) {
                bare_.push_back(elset + ": " + none);
                if (const auto h = ph_.hourglass.find(p.hgid); h != ph_.hourglass.end()) led.mark(h->second.block, Cls::Dropped, "이 카드를 쓰는 파트에 섹션을 걸지 않았다 — 까닭은 그 *PART 에 있다");
                continue;
            }
            std::string name = elset;
            if (all.size() > 1) {
                name = "SEC" + std::to_string(++nth) + "_P" + std::to_string(pid);
                std::vector<int> ids;
                for (const uint32_t i : s.elems) ids.push_back(num_.elem[i]);
                slices_.push_back({name, std::move(ids)});
            }
            section(p, s, key.second, name, led);
            withSection.insert(p.secid);
        }
        if (missing.empty()) if (const Law* k = mats_.of(p.composite ? p.plies.front().mid : p.mid); k && k->kind == Law::Kind::Rigid) rigidBody(p, *k);
    }
    for (const auto& [sid, s] : m_.sections) {
        if (!used.count(sid)) led.mark(s.block, Cls::Approx, "옮긴 요소가 쓰지 않는 섹션이 있다 — 쓰지 않았다");
        else if (!withSection.count(sid)) led.mark(s.block, Cls::Dropped, "이 섹션을 쓰는 파트에 섹션을 걸지 않았다 — 까닭은 그 *PART 에 있다");
    }
}

// 감차 요소의 모래시계 제어 — 파트의 HGID, 없으면 *CONTROL_HOURGLASS. 돌려주는 글은 섹션 줄에 붙인다(적을 것이 없으면 빈 글자)
std::string AbaqusWriter::controls(const Part& p, const Slice& s, Ledger& led) {
    if (!s.types.count("C3D8R") && !s.types.count("S4R") && !s.types.count("SC8R")) return std::string();
    const auto it = ph_.hourglass.find(p.hgid);
    if (p.hgid > 0 && it == ph_.hourglass.end()) { if (p.block >= 0) led.mark(p.block, Cls::Approx, "모래시계 카드(HGID " + std::to_string(p.hgid) + ")를 덱에서 읽지 못했다 — Abaqus 의 기본 제어다"); return std::string(); }
    const Hourglass& h = p.hgid > 0 ? it->second : ph_.hourglassDefault;
    if (h.block < 0) {
        if (const auto sec = m_.sections.find(p.secid); sec != m_.sections.end()) led.mark(sec->second.block, Cls::Approx, "감차 요소인데 모래시계 카드가 없다 — 두 솔버의 기본 제어가 다르다");
        return std::string();
    }
    const std::string word = "IHQ " + std::to_string(h.ihq);
    std::string form, why;
    if (h.ihq >= 1 && h.ihq <= 3) {                         // KW *SECTION CONTROLS — VISCOUS 는 Explicit 의 솔리드 · 막에만
        if (s.kind == 'd' && !ph_.implicit) form = "VISCOUS";
        else why = word + " 점성꼴을 받는 자리가 없다(Abaqus 는 Explicit 의 솔리드에만) — 기본 제어로 두었다";
    } else if (h.ihq == 4 || h.ihq == 5) form = "STIFFNESS";
    else if ((h.ihq == 6 || h.ihq == 7 || h.ihq == 9) && s.kind == 'd') form = "ENHANCED";
    else why = word + (h.ihq == 0 ? " 은 LS-DYNA 의 기본이다 — Abaqus 의 기본 제어로 두었다" : " 에 맞는 꼴이 없다 — Abaqus 의 기본 제어로 두었다");
    led.wrote(h.block);
    led.mark(h.block, h.ihq == 10 ? Cls::Dropped : Cls::Approx, form.empty() ? why : word + " → HOURGLASS=" + form + " — 모래시계 힘의 식은 솔버마다 다르다. 계수(QM " + real(h.qm) + " · QB · QW)는 뜻이 달라 배율 1.0(기본)으로 두었다");
    if (h.q1 != 0 || h.q2 != 0) led.mark(h.block, Cls::Approx, "부피 점성(Q1 · Q2)은 옮기지 않았다");
    if (form.empty()) return std::string();
    controls_["HG_" + form] = form;
    return ", CONTROLS=HG_" + form;
}

void AbaqusWriter::section(const Part& p, const Slice& s, double t, const std::string& elset, Ledger& led) {
    ++sectionCount_;
    const Law& law = *mats_.of(p.composite ? p.plies.front().mid : p.mid);
    const bool rigid = law.kind == Law::Kind::Rigid;
    const std::string control = rigid ? std::string() : controls(p, s, led);
    for (const int mid : materialsOf(p))
        if (const Law& f = *mats_.of(mid); f.kind == Law::Kind::Foam && s.kind != 'd' &&
            ((f.lowDensity && !ph_.implicit) || std::any_of(s.types.begin(), s.types.end(), [](const std::string& n) { return n != "S4R" && n != "S3R"; })))
            led.mark(f.block, Cls::Dropped, "파트 " + std::to_string(p.id) + " 의 요소(" + *s.types.begin() + ")는 문서가 이 폼 재질을 받는다고 적은 요소가 아니다(UG 22.5.2 · 22.9.1) — 요소를 바꿔야 한다");
    const std::string head = ", ELSET=" + elset + (p.composite ? std::string() : ", MATERIAL=" + materialName(p.mid));
    if (s.kind == 'd') { sections_.push_back("*SOLID SECTION" + head + control); return; }
    const int source = p.composite ? p.block : m_.sections.count(p.secid) ? m_.sections.at(p.secid).block : p.block;
    if (s.kind == 'c') {
        // 응집 법칙(TRACTION SEPARATION)이 아니라 연속체 재질을 받는 꼴이다(KW *COHESIVE SECTION 7407)
        sections_.push_back("*COHESIVE SECTION" + head + ", RESPONSE=CONTINUUM");
        sections_.push_back(",");
        if (!rigid) led.mark(source, Cls::Approx, "응집 요소에 연속체 재질을 걸었다(RESPONSE=CONTINUUM) — 떨어지는 거동은 없다");
        return;
    }
    static const ShellCard plain;
    const auto& cards = p.composite ? ph_.composites : ph_.shells;
    const auto found = cards.find(p.composite ? p.id : p.secid);
    const ShellCard& c = found == cards.end() ? plain : found->second;
    for (const auto& w : c.lost) led.mark(source, Cls::Dropped, w + " 은 옮기지 않았다");
    std::string line = "*SHELL SECTION" + head;
    int points = c.points;
    bool simpson = p.composite;
    if (!p.composite) {
        if (c.points == 1) { points = 2; led.mark(source, Cls::Approx, "NIP 1(굽힘 없음)을 적을 수 없어 두 점으로 냈다 — 굽힘 강성이 생긴다"); }
        if (c.points > 10) { points = std::min(15, c.points); led.mark(source, Cls::Approx, "NIP " + std::to_string(c.points) + " — LS-DYNA 는 10 점을 넘으면 사다리꼴로 적분한다. 가우스 " + std::to_string(points) + " 점으로 냈다"); }
        if (c.lobatto) {                                    // 점 3 이면 로바토와 심프슨이 같다
            simpson = c.points % 2 == 1;
            if (c.points > 3) led.mark(source, Cls::Approx, "로바토 적분(INTGRD 1) " + std::to_string(c.points) + " 점을 " + (simpson ? "심프슨" : "가우스") + " 같은 수로 냈다");
        }
    } else {
        points = 3;                                         // 층마다 심프슨 — 한 점은 열전달에만 있다(KW *SHELL SECTION)
        if (c.points == 1 && !rigid) led.mark(source, Cls::Approx, "층마다 가운데 한 점을 심프슨 세 점으로 냈다 — 층 안의 굽힘이 더해진다");
    }
    line += simpson ? ", SECTION INTEGRATION=SIMPSON" : ", SECTION INTEGRATION=GAUSS";
    if (p.composite) line += ", COMPOSITE";
    if (c.nloc != 0) line += ", OFFSET=" + real(0.5 * c.nloc);                    // NLOC 1 = 절점이 윗면(SPOS) — Vol_I 226496 · KW 49804
    if (c.marea != 0) line += ", DENSITY=" + real(c.marea);
    if (s.kind == 't') line += ", STACK DIRECTION=3";
    sections_.push_back(line + control);
    double shear = 0;                                       // Σ G·t
    if (p.composite) {
        for (const Ply& y : p.plies) {
            if (!(y.thickness > 0)) { led.mark(source, Cls::Approx, "두께 0 인 층은 뺐다"); continue; }
            sections_.push_back(real(y.thickness) + ", " + std::to_string(points) + ", " + materialName(y.mid) + ", " + real(y.angle));
            shear += mats_.of(y.mid)->g() * y.thickness;
        }
    } else {
        if (s.kind == 't') {                                // 두께는 요소의 모양에서 나온다 — 적는 값은 평균이다(KW 49796)
            for (const uint32_t i : s.elems) {
                const Elem& e = m_.elems[i];
                const int* n = m_.nodesOf(e);
                const int half = shapeCorners(e.shape) / 2;
                double d[3] = {0, 0, 0};
                for (int k = 0; k < half; ++k) {
                    const Node &a = *m_.node(n[k]), &b = *m_.node(n[k + half]);
                    d[0] += (b.x - a.x) / half; d[1] += (b.y - a.y) / half; d[2] += (b.z - a.z) / half;
                }
                t += std::sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]) / static_cast<double>(s.elems.size());
            }
        }
        sections_.push_back(real(t) + ", " + std::to_string(points));
        shear = law.g() * t;
    }
    if (rigid) return;
    if (s.kind == 't') { led.mark(source, Cls::Approx, "가로 전단(SHRF " + real(c.shrf) + " · TSHEAR " + real(c.tshear) + ")은 적지 않았다 — Abaqus 가 제 규칙으로 셈한다"); return; }
    if (s.types.count("STRI65")) { if (c.shrf != 1) led.mark(source, Cls::Approx, "가로 전단 계수(SHRF " + real(c.shrf) + ")는 적지 않았다 — STRI65 는 가로 전단이 없는 얇은 셸이다"); return; }
    sections_.push_back("*TRANSVERSE SHEAR STIFFNESS");     // K = SHRF·G·t — Vol_I 226356 · KW 57175
    sections_.push_back(real(c.shrf * shear) + ", " + real(c.shrf * shear) + ", 0.");
}

// 강체 파트 하나 — 새 기준 절점에 묶고 CMO 의 구속을 그 절점에 건다
void AbaqusWriter::rigidBody(const Part& p, const Law& law) {
    RigidBody r{*std::max_element(num_.node.begin(), num_.node.end()) + 1 + static_cast<int>(rigid_.size()), {{0, 0, 0}}, safeName("P", p.id, p.title, kMaxName), !law.atPoint, law.fixed};
    if (law.atPoint) r.at = law.point;
    else {                                                  // POSITION=CENTER OF MASS 라 Abaqus 가 옮긴다 — 여기서는 절점의 평균
        std::set<int> ids;
        for (const Elem& e : m_.elems) if (e.pid == p.id && e.family != Family::Mass) ids.insert(m_.nodesOf(e), m_.nodesOf(e) + e.n);
        for (const int id : ids) { const Node& n = *m_.node(id); r.at[0] += n.x / static_cast<double>(ids.size()); r.at[1] += n.y / static_cast<double>(ids.size()); r.at[2] += n.z / static_cast<double>(ids.size()); }
    }
    rigid_.push_back(r);
}

void AbaqusWriter::emit(std::ostream& o, const std::vector<std::string>& head) {
    auto writeSets = [&](const char* what, const std::vector<std::pair<std::string, std::vector<int>>>& sets) {
        for (const auto& [name, ids] : sets) {
            o << what << name << '\n';
            DataLine d(o, false);
            for (int id : ids) d.add(std::to_string(id));
            d.end();
        }
    };
    o << "*HEADING\n" << (head.empty() ? std::string("LS-DYNA deck") : head.front().substr(0, 80)) << '\n';
    for (const auto& l : head) o << "** " << l << '\n';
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
    if (!rigid_.empty()) o << "*NODE, NSET=RIGID_REF\n";
    for (const RigidBody& r : rigid_) o << r.node << ", " << real(r.at[0]) << ", " << real(r.at[1]) << ", " << real(r.at[2]) << '\n';
    if (!bare_.empty()) o << "** --- parts written without a section or material ---\n";
    for (const auto& n : bare_) o << "** " << n << '\n';
    writeSets("*ELSET, ELSET=", slices_);
    for (const auto& [name, form] : controls_) o << "*SECTION CONTROLS, NAME=" << name << ", HOURGLASS=" << form << "\n1.,\n";
    for (const auto& l : materials_) o << l << '\n';
    for (const auto& l : sections_) o << l << '\n';
    for (const RigidBody& r : rigid_) {
        o << "*RIGID BODY, ELSET=" << r.elset << ", REF NODE=" << r.node << (r.centre ? ", POSITION=CENTER OF MASS\n" : ", POSITION=INPUT\n");
        if (std::any_of(r.fixed.begin(), r.fixed.end(), [](bool f) { return f; })) o << "*BOUNDARY\n";
        for (size_t k = 0; k < 6; ++k) if (r.fixed[k]) o << r.node << ", " << k + 1 << ", " << k + 1 << '\n';
    }
    for (const auto& [name, parts] : partSets_) {
        o << "*ELSET, ELSET=" << name << '\n';
        DataLine d(o, false, 16, 250);
        for (const auto& p : parts) d.add(p);
        d.end();
    }
    writeSets("*ELSET, ELSET=", elsets_);
    writeSets("*NSET, NSET=", nsets_);
    for (const Surface& s : surfaces_) {
        o << "*SURFACE, NAME=" << s.name << ", TYPE=ELEMENT\n";
        for (const auto& [e, f] : s.faces) o << e << ", " << f << '\n';
    }
}

std::string AbaqusWriter::detailJson() const {
    std::string s = "{\"element_types\": {";
    bool first = true;
    for (const auto& [t, n] : types_) { s += (first ? "\"" : ", \"") + t + "\": " + std::to_string(n); first = false; }
    return s + "}, \"sections\": " + std::to_string(sectionCount_) + ", \"rigid_bodies\": " + std::to_string(rigid_.size()) + ", \"implicit\": " + (ph_.implicit ? "true" : "false") +
           ", \"materials\": " + materialsJson(m_, mats_) + ", \"renumbered\": " + renumberJson(m_, num_) + "}";
}

std::unique_ptr<Writer> make(const Model& m) { return std::make_unique<AbaqusWriter>(m); }

}  // namespace

const Target& abaqusTarget() {
    static const Target t{"abaqus", "Abaqus", ".inp", "CalculiX ccx 2.17 for the cards it knows, documentation for the rest - NOT read by Abaqus itself", RuleTable{kRules, sizeof(kRules) / sizeof(kRules[0])}, &make,
                          false, {Analysis::Mixed}};
    return t;
}

}  // namespace solver_export
}  // namespace KooRemapper
