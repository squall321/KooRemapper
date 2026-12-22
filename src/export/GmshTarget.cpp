// Gmsh 대상 — 가운데 모델을 msh 4.1(ASCII)로 쓴다. 파트 · 세트는 물리 그룹이다
//
// 그룹 짓기 — msh 의 요소는 엔티티 하나에 속하고 엔티티가 물리 그룹 여럿에 든다. 그래서 (차원 · 파트 · 그 요소가 든 요소 세트 묶음)이 같은 요소끼리
//   엔티티 하나로 묶고, 파트 · 파트 세트 · 요소 세트를 그 엔티티의 물리 그룹으로 건다(요소를 두 벌 쓰지 않는다).
//   절점 세트는 점 요소(type 15), 세그먼트 세트는 면 요소(type 2 · 3)를 새로 지어 세트마다 엔티티 하나로 낸다 — msh 에는 절점 · 면을 이름으로 묶는
//   다른 자리가 없다. 그 새 요소는 덱의 요소가 아니라는 것을 $Comments 와 보고에 적는다.
#include "export/ExportTarget.h"

#include <algorithm>
#include <array>
#include <limits>
#include <map>
#include <set>
#include <unordered_map>
#include <utility>

namespace KooRemapper {
namespace solver_export {
namespace {

const Rule kRules[] = {
#include "rules/gmsh.inc"
};

// 요소 꼴 → gmsh 요소 번호 · 차원 · 절점 차례(gmsh 의 k 째 절점 = 가운데 모델의 perm[k] 째). 코너는 두 쪽이 같다(gmsh 설명서 10.2.1 그림).
// 중간절점은 설명서 10.2.2 의 변 표에서 짓는다 — Tetrahedron (0,1)(1,2)(2,0)(3,0)(3,2)(3,1) · Hexahedron (0,1)(0,3)(0,4)(1,2)(1,5)(2,3)(2,6)(3,7)(4,5)(4,7)(5,6)(6,7)
struct GType { int type = 0, dim = 0; std::vector<int> perm; };
GType gtype(Shape s) {
    static const std::vector<std::pair<int, int>> tri = {{0, 1}, {1, 2}, {2, 0}}, quad = {{0, 1}, {1, 2}, {2, 3}, {3, 0}},
        tet = {{0, 1}, {1, 2}, {2, 0}, {3, 0}, {3, 2}, {3, 1}},
        hex = {{0, 1}, {0, 3}, {0, 4}, {1, 2}, {1, 5}, {2, 3}, {2, 6}, {3, 7}, {4, 5}, {4, 7}, {5, 6}, {6, 7}};
    GType g;
    const std::vector<std::pair<int, int>>* edges = nullptr;
    switch (s) {
        case Shape::Point1: g.type = 15; g.dim = 0; break;
        case Shape::Line2:  g.type = 1;  g.dim = 1; break;
        case Shape::Tri3:   g.type = 2;  g.dim = 2; break;
        case Shape::Quad4:  g.type = 3;  g.dim = 2; break;
        case Shape::Tri6:   g.type = 9;  g.dim = 2; edges = &tri; break;
        case Shape::Quad8:  g.type = 16; g.dim = 2; edges = &quad; break;
        case Shape::Tet4:   g.type = 4;  g.dim = 3; break;
        case Shape::Hex8:   g.type = 5;  g.dim = 3; break;
        case Shape::Wedge6: g.type = 6;  g.dim = 3; break;
        case Shape::Pyr5:   g.type = 7;  g.dim = 3; break;
        case Shape::Tet10:  g.type = 11; g.dim = 3; edges = &tet; break;
        case Shape::Hex20:  g.type = 17; g.dim = 3; edges = &hex; break;
        case Shape::Other:  break;
    }
    const int c = shapeCorners(s);
    for (int k = 0; k < c; ++k) g.perm.push_back(k);
    if (edges)
        for (const auto& ed : *edges) {
            const auto& ours = midEdges(s);
            for (size_t k = 0; k < ours.size(); ++k)
                if (std::minmax(ours[k].first, ours[k].second) == std::minmax(ed.first, ed.second)) g.perm.push_back(c + static_cast<int>(k));
        }
    return g;
}

struct Entity {
    int dim = 3, tag = 0;
    std::vector<int> physical;
    std::vector<uint32_t> elems;                       // Model::elems 차례
    std::vector<std::array<int, 4>> extra;             // 새로 지은 점 · 면(덱 절점 번호 · 점은 첫 칸만 · 삼각은 넷째 = 셋째)
    std::vector<size_t> nodes;                         // 이 엔티티에 놓는 절점(Model::nodes 차례)
};

class GmshWriter : public Writer {
public:
    explicit GmshWriter(const Model& m) : m_(m) {}
    std::string plan(Ledger& led) override;
    void emit(std::ostream& out, const std::vector<std::string>& head) override;
    std::string detailJson() const override;

private:
    int physical(int dim, const std::string& name, int want = 0);
    const Model& m_;
    Numbering num_;
    std::vector<Entity> ents_;
    int nextTag_[4] = {1, 1, 1, 1};
    struct Phys { int dim, tag; std::string name; };
    std::vector<Phys> phys_;
    std::set<std::pair<int, int>> physUsed_;
    size_t extraElems_ = 0;
};

// 물리 그룹 하나 — 번호는 바라는 것(파트면 PID)이 비었으면 그것, 아니면 빈 번호
int GmshWriter::physical(int dim, const std::string& name, int want) {
    int tag = want > 0 && !physUsed_.count({dim, want}) ? want : 0;
    if (!tag) {
        tag = 1;
        for (const auto& u : physUsed_) if (u.first == dim && u.second == tag) ++tag;   // physUsed_ 는 차례로 놓였다
    }
    physUsed_.insert({dim, tag});
    phys_.push_back({dim, tag, name});
    return tag;
}

std::string GmshWriter::plan(Ledger& led) {
    std::string why;
    num_ = numberFor(m_, std::numeric_limits<int>::max(), led, why);
    if (!why.empty()) return why;
    for (size_t b = 0; b < m_.deck.blocks.size(); ++b)
        if (m_.deck.blocks[b].keyword == "*NODE") led.wrote(static_cast<int>(b), m_.deck.blocks[b].items);

    // 요소 세트 — (족, 번호) → 요소 차례
    std::map<Family, std::unordered_map<int, uint32_t>> index;
    Family fam = Family::Solid;
    for (const Set& s : m_.sets) if (s.resolved && elementSetFamily(s.kind, fam)) index[fam];
    for (uint32_t i = 0; i < m_.elems.size(); ++i)
        if (auto it = index.find(m_.elems[i].family); it != index.end()) it->second.emplace(m_.elems[i].id, i);
    std::unordered_map<uint32_t, std::vector<size_t>> setsOf;   // 요소 → 든 요소 세트(m_.sets 차례)
    for (size_t si = 0; si < m_.sets.size(); ++si) {
        const Set& s = m_.sets[si];
        if (!s.resolved || !elementSetFamily(s.kind, fam)) continue;
        const auto& idx = index[fam];
        size_t missing = 0;
        for (int id : s.ids) {
            const auto it = idx.find(id);
            if (it == idx.end()) ++missing;
            else setsOf[it->second].push_back(si);
        }
        ledgerSet(led, s, missing, s.ids.size());
    }

    // 엔티티 — (차원, 파트, 요소 세트 묶음)
    std::map<std::tuple<int, int, std::vector<size_t>>, size_t> where;
    std::map<std::pair<int, std::string>, int> looseGroup;             // 파트 없는 요소(질량 · 플롯)의 그룹
    std::map<std::pair<int, int>, int> partPhys;                       // (차원, PID) → 물리 그룹
    std::map<std::pair<int, size_t>, int> setPhys;                     // (차원, 세트) → 물리 그룹
    std::map<int, std::vector<size_t>> partSetsOf;                     // PID → 든 파트 세트
    for (size_t si = 0; si < m_.sets.size(); ++si)
        if (m_.sets[si].resolved && m_.sets[si].kind == Set::Kind::Part) for (int p : m_.sets[si].ids) partSetsOf[p].push_back(si);
    const std::vector<size_t> none;
    auto setGroup = [&](int dim, size_t si) {
        auto it = setPhys.find({dim, si});
        if (it != setPhys.end()) return it->second;
        return setPhys[{dim, si}] = physical(dim, setName(m_.sets[si], 127));
    };
    std::set<int> pidsWithElems;
    // 파트 그룹이 PID 를 번호로 갖게 먼저 짓는다
    for (const Elem& e : m_.elems) {
        if (e.pid <= 0) continue;
        pidsWithElems.insert(e.pid);
        const int dim = gtype(e.shape).dim;
        if (partPhys.count({dim, e.pid})) continue;
        partPhys[{dim, e.pid}] = physical(dim, safeName("P", e.pid, m_.parts.at(e.pid).title, 127), e.pid);
    }
    for (uint32_t i = 0; i < m_.elems.size(); ++i) {
        const Elem& e = m_.elems[i];
        const int dim = gtype(e.shape).dim;
        const auto so = setsOf.find(i);
        const auto key = std::make_tuple(dim, e.pid > 0 ? e.pid : -1 - static_cast<int>(e.family), so == setsOf.end() ? none : so->second);
        auto it = where.find(key);
        if (it == where.end()) {
            Entity en;
            en.dim = dim;
            en.tag = nextTag_[dim]++;
            if (e.pid > 0) {
                en.physical.push_back(partPhys.at({dim, e.pid}));
                if (const auto ps = partSetsOf.find(e.pid); ps != partSetsOf.end()) for (size_t si : ps->second) en.physical.push_back(setGroup(dim, si));
            } else {
                const std::pair<int, std::string> g{dim, std::string("NOPART_") + familyName(e.family)};
                if (!looseGroup.count(g)) looseGroup[g] = physical(dim, g.second);
                en.physical.push_back(looseGroup[g]);
            }
            if (so != setsOf.end()) for (size_t si : so->second) en.physical.push_back(setGroup(dim, si));
            std::sort(en.physical.begin(), en.physical.end());
            en.physical.erase(std::unique(en.physical.begin(), en.physical.end()), en.physical.end());
            it = where.emplace(key, ents_.size()).first;
            ents_.push_back(std::move(en));
        }
        ents_[it->second].elems.push_back(i);
        led.wrote(e.block);
    }
    for (const auto& [pid, p] : m_.parts) {
        if (p.block < 0) continue;
        led.wrote(p.block);
        if (!pidsWithElems.count(pid)) led.mark(p.block, Cls::Approx, "요소가 없는 파트가 있다 — 물리 그룹을 짓지 않았다");
    }
    // 파트 세트 — 요소가 있는 멤버만 그룹이 된다
    for (const Set& s : m_.sets)
        if (s.resolved && s.kind == Set::Kind::Part)
            ledgerSet(led, s, static_cast<size_t>(std::count_if(s.ids.begin(), s.ids.end(), [&](int p) { return !pidsWithElems.count(p); })), s.ids.size(), "요소가 없는 파트");

    // 절점 세트 · 세그먼트 세트 — 새 점 · 면 요소
    for (size_t si = 0; si < m_.sets.size(); ++si) {
        const Set& s = m_.sets[si];
        const bool nodes = s.kind == Set::Kind::Node, segs = s.kind == Set::Kind::Segment;
        if (!s.resolved || (!nodes && !segs)) continue;
        Entity en;
        en.dim = nodes ? 0 : 2;
        size_t missing = 0;
        if (nodes) for (int id : s.ids) { if (m_.node(id)) en.extra.push_back({{id, 0, 0, 0}}); else ++missing; }
        else for (const auto& g : s.segments) {              // 겹친 절점을 걷어 셋 · 넷이면 면이다(둘이면 선 — 면이 아니다)
            std::vector<int> r;
            for (int id : g) if (id > 0 && std::find(r.begin(), r.end(), id) == r.end()) r.push_back(id);
            if (r.size() < 3 || !std::all_of(r.begin(), r.end(), [&](int id) { return m_.node(id); })) { ++missing; continue; }
            en.extra.push_back({{r[0], r[1], r[2], r.size() > 3 ? r[3] : r[2]}});
        }
        ledgerSet(led, s, missing, nodes ? s.ids.size() : s.segments.size(), nodes ? "정의되지 않은 절점" : "면이 아니거나 정의되지 않은 절점을 쓰는 세그먼트");
        if (en.extra.empty()) continue;
        en.tag = nextTag_[en.dim]++;
        en.physical.push_back(setGroup(en.dim, si));
        extraElems_ += en.extra.size();
        ents_.push_back(std::move(en));
    }
    if (num_.nextElem - 1 + static_cast<long long>(extraElems_) > std::numeric_limits<int>::max()) return "점 · 면 요소를 더할 번호가 없다";

    // 절점은 그것을 쓰는 첫 요소의 엔티티에 놓는다. 아무 요소도 쓰지 않는 절점은 따로 점 엔티티 하나에
    std::vector<int> home(m_.nodes.size(), -1);
    for (size_t ei = 0; ei < ents_.size(); ++ei)
        for (uint32_t i : ents_[ei].elems)
            for (int k = 0; k < m_.elems[i].n; ++k) {
                const size_t ni = static_cast<size_t>(m_.node(m_.nodesOf(m_.elems[i])[k]) - m_.nodes.data());
                if (home[ni] < 0) home[ni] = static_cast<int>(ei);
            }
    if (std::find(home.begin(), home.end(), -1) != home.end()) {
        Entity en;
        en.dim = 0;
        en.tag = nextTag_[0]++;
        for (int& h : home) if (h < 0) h = static_cast<int>(ents_.size());
        ents_.push_back(std::move(en));
    }
    for (size_t ni = 0; ni < home.size(); ++ni) ents_[static_cast<size_t>(home[ni])].nodes.push_back(ni);
    std::stable_sort(ents_.begin(), ents_.end(), [](const Entity& a, const Entity& b) { return a.dim < b.dim; });
    return std::string();
}

void GmshWriter::emit(std::ostream& o, const std::vector<std::string>& head) {
    o << "$MeshFormat\n4.1 0 8\n$EndMeshFormat\n$Comments\n";
    for (const auto& l : head) o << l << '\n';
    if (extraElems_) o << extraElems_ << " point/face elements were added to carry node sets (NSET*) and segment sets (SEG*) - they are not deck elements\n";
    o << "$EndComments\n$PhysicalNames\n" << phys_.size() << '\n';
    for (const auto& p : phys_) o << p.dim << ' ' << p.tag << " \"" << p.name << "\"\n";
    o << "$EndPhysicalNames\n$Entities\n";
    size_t count[4] = {0, 0, 0, 0};
    for (const Entity& e : ents_) ++count[e.dim];
    o << count[0] << ' ' << count[1] << ' ' << count[2] << ' ' << count[3] << '\n';
    for (const Entity& e : ents_) {
        double lo[3] = {0, 0, 0}, hi[3] = {0, 0, 0};
        bool any = false;
        auto grow = [&](const Node& n) {
            const double p[3] = {n.x, n.y, n.z};
            for (int k = 0; k < 3; ++k) { lo[k] = any ? std::min(lo[k], p[k]) : p[k]; hi[k] = any ? std::max(hi[k], p[k]) : p[k]; }
            any = true;
        };
        for (uint32_t i : e.elems) for (int k = 0; k < m_.elems[i].n; ++k) grow(*m_.node(m_.nodesOf(m_.elems[i])[k]));
        for (const auto& x : e.extra) for (int id : x) if (id > 0) grow(*m_.node(id));
        for (size_t ni : e.nodes) grow(m_.nodes[ni]);
        o << e.tag << ' ' << real(lo[0]) << ' ' << real(lo[1]) << ' ' << real(lo[2]);
        if (e.dim > 0) o << ' ' << real(hi[0]) << ' ' << real(hi[1]) << ' ' << real(hi[2]);
        o << ' ' << e.physical.size();
        for (int p : e.physical) o << ' ' << p;
        if (e.dim > 0) o << " 0";
        o << '\n';
    }
    o << "$EndEntities\n$Nodes\n";
    size_t blocks = 0;
    for (const Entity& e : ents_) blocks += !e.nodes.empty();
    o << blocks << ' ' << m_.nodes.size() << ' ' << num_.node.front() << ' ' << num_.node.back() << '\n';
    for (const Entity& e : ents_) {
        if (e.nodes.empty()) continue;
        o << e.dim << ' ' << e.tag << " 0 " << e.nodes.size() << '\n';
        for (size_t ni : e.nodes) o << num_.node[ni] << '\n';
        for (size_t ni : e.nodes) o << real(m_.nodes[ni].x) << ' ' << real(m_.nodes[ni].y) << ' ' << real(m_.nodes[ni].z) << '\n';
    }
    o << "$EndNodes\n$Elements\n";
    // 블록 = (엔티티, 요소 종류)
    struct Block { const Entity* e; int type; std::vector<uint32_t> elems; std::vector<size_t> extra; };
    std::vector<Block> out;
    int lo = std::numeric_limits<int>::max(), hi = 0;
    for (const Entity& e : ents_) {
        std::map<int, Block> byType;
        for (uint32_t i : e.elems) {
            const int t = gtype(m_.elems[i].shape).type;
            byType.try_emplace(t, Block{&e, t, {}, {}}).first->second.elems.push_back(i);
            lo = std::min(lo, num_.elem[i]);
            hi = std::max(hi, num_.elem[i]);
        }
        for (size_t k = 0; k < e.extra.size(); ++k) {
            const int t = e.dim == 0 ? 15 : (e.extra[k][3] == e.extra[k][2] ? 2 : 3);
            byType.try_emplace(t, Block{&e, t, {}, {}}).first->second.extra.push_back(k);
        }
        for (auto& [t, b] : byType) out.push_back(std::move(b));
    }
    long long next = num_.nextElem;
    if (extraElems_) hi = std::max(hi, static_cast<int>(next + static_cast<long long>(extraElems_) - 1));
    o << out.size() << ' ' << m_.elems.size() + extraElems_ << ' ' << lo << ' ' << hi << '\n';
    for (const Block& b : out) {
        o << b.e->dim << ' ' << b.e->tag << ' ' << b.type << ' ' << b.elems.size() + b.extra.size() << '\n';
        if (!b.elems.empty()) {
            const std::vector<int> perm = gtype(m_.elems[b.elems.front()].shape).perm;
            for (uint32_t i : b.elems) {
                o << num_.elem[i];
                const int* n = m_.nodesOf(m_.elems[i]);
                for (int k : perm) o << ' ' << num_.nodeOf(m_, n[k]);
                o << '\n';
            }
        }
        for (size_t k : b.extra) {
            o << next++;
            const int n = b.type == 15 ? 1 : b.type;                    // type 15 은 하나 · 2 는 셋 · 3 은 넷
            for (int j = 0; j < (b.type == 15 ? 1 : n + 1); ++j) o << ' ' << num_.nodeOf(m_, b.e->extra[k][static_cast<size_t>(j)]);
            o << '\n';
        }
    }
    o << "$EndElements\n";
}

std::string GmshWriter::detailJson() const {
    std::string s = "{\"physical_groups\": [";
    for (size_t i = 0; i < phys_.size(); ++i)
        s += (i ? ", " : "") + std::string("{\"dim\": ") + std::to_string(phys_[i].dim) + ", \"tag\": " + std::to_string(phys_[i].tag) + ", \"name\": \"" + phys_[i].name + "\"}";
    return s + "], \"added_elements\": " + std::to_string(extraElems_) + ", \"renumbered\": " + renumberJson(m_, num_) + "}";
}

std::unique_ptr<Writer> make(const Model& m) { return std::make_unique<GmshWriter>(m); }

}  // namespace

const Target& gmshTarget() {
    static const Target t{"gmsh", "Gmsh", ".msh", "gmsh 4.14.1 read-back (nodes, elements, groups, volumes)", RuleTable{kRules, sizeof(kRules) / sizeof(kRules[0])}, &make};
    return t;
}

}  // namespace solver_export
}  // namespace KooRemapper
