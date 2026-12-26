// 솔버 내보내기 — *CONTACT 카드를 읽어 면을 요소 · 면 번호로 뽑고, 묶일 절점을 LS-DYNA 의 거리 규칙으로 골라 계획의 ties · contacts · surfaces 를 채운다
//
// 묶음의 거리를 대상의 기본값에 맡기면 풀려 버리므로(틈 0.5 인 두 토막이 ccx 의 기본 거리에서 하나도 묶이지 않고 rc 0 이었다) 절점을 여기서 고른다. 규칙은 Vol_I 73299-73325 이고
// LS-DYNA R16.1.1 실행 둘(묶음 여덟, 솔리드)의 묶인 절점과 하나도 어긋나지 않았다. 셸 두께가 드는 묶음은 견주지 않았다. 줄 번호는 Vol_I(R16)의 것이다
#include "export/ExportLoads.h"

#include "assembly/CarryoverRebind.h"   // FaceTree — 면 묶음 사이 가장 가까운 거리
#include "commands/contact_helpers.h"   // ct_parseContacts — 접촉 카드 자리의 정본
#include "core/Element.h"               // topo::faceKey

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <limits>

namespace KooRemapper {
namespace solver_export {

namespace {

using Facet = LoadPlan::Facet;

std::string str(long long v) { return std::to_string(v); }
bool starts(const std::string& s, const char* head) { return s.rfind(head, 0) == 0; }
Vec3 at(const Node& n) { return {{n.x, n.y, n.z}}; }
double norm(const Vec3& a) { return std::sqrt(dot(a, a)); }

// 접촉 종류 — _ID · _TITLE · _MPP 를 뗀 이름에서(66900-67063)
enum class Kind : uint8_t { Other, Tie, Break, Faces, Nodes, Self };
struct Form {
    Kind kind = Kind::Other;
    bool penalty = false, offset = false, rotation = false;      // 묶음 — 용수철(강체도 묶인다) · 틈을 남긴다 · 회전도 묶는다
    bool heat = false, mortar = false, oneSided = false, general = false;
    // 재기만 하는 apart 가 채운다 — AUTOMATIC 의 TIEBREAK 가 붙는 거리로 잰다(Vol_I 11-41 주석 5) · 셸 두께를 세지 않는다(OPTION 2 의 PARAM 1) · 솔리드의 접촉 두께(SLDTHK)
    bool glue = false, bare = false;
    double brick = 0;
};
Form formOf(std::string t) {
    Form f;
    auto cut = [&](const char* w) { const size_t k = t.find(w); if (k == std::string::npos) return false; t.erase(k, std::string(w).size()); return true; };
    if (starts(t, "TIED_")) {
        f.heat = cut("_THERMAL");
        const bool beam = cut("_BEAM_OFFSET"), held = !beam && cut("_CONSTRAINED_OFFSET"), spring = !beam && !held && cut("_OFFSET");
        f.rotation = t == "TIED_SHELL_EDGE_TO_SURFACE";
        f.offset = beam || held || spring;
        f.penalty = beam || spring;
        if ((t == "TIED_NODES_TO_SURFACE" || t == "TIED_SURFACE_TO_SURFACE" || f.rotation) && (!beam || f.rotation)) f.kind = Kind::Tie;
        return f;
    }
    if (t.find("TIEBREAK") != std::string::npos) {
        for (const char* w : {"_DAMPING", "_USER", "_MORTAR", "_ONLY"}) cut(w);
        if (t == "AUTOMATIC_SURFACE_TO_SURFACE_TIEBREAK" || t == "AUTOMATIC_ONE_WAY_SURFACE_TO_SURFACE_TIEBREAK" || t == "TIEBREAK_NODES_TO_SURFACE" || t == "TIEBREAK_NODES" || t == "TIEBREAK_SURFACE_TO_SURFACE") f.kind = Kind::Break;
        f.offset = f.penalty = true;
        return f;
    }
    f.heat = cut("_THERMAL");
    f.mortar = cut("_MORTAR");
    const bool automatic = starts(t, "AUTOMATIC_"), forming = starts(t, "FORMING_");
    if (automatic) t.erase(0, 10);
    if (forming) t.erase(0, 8);
    f.oneSided = !automatic && !forming;
    if (t == "SURFACE_TO_SURFACE" || t == "ONE_WAY_SURFACE_TO_SURFACE") f.kind = Kind::Faces;
    else if (t == "NODES_TO_SURFACE") f.kind = Kind::Nodes;
    else if (!forming && t == "SINGLE_SURFACE") f.kind = Kind::Self;
    else if (automatic && t == "GENERAL") { f.kind = Kind::Self; f.general = true; }
    return f;
}

// 묶거나 붙이는 접촉인데 벌어짐을 재는 자가 없는 꼴의 까닭. 재는 꼴이거나 묶지 않는 접촉이면 비었다
std::string unruled(const std::string& t) {
    auto has = [&](const char* w) { return t.find(w) != std::string::npos; };
    if (starts(t, "2D_")) return {};
    if (starts(t, "SPOTWELD")) return "보 용접의 절점을 면에 묶는 꼴이다(Vol_I 11-125)";
    if (has("_TIED_WELD")) return "용접 온도에 이른 뒤에 닿은 절점을 묶는 꼴이다(Vol_I 11-49)";
    if (!has("_TIED") && !has("TIEBREAK")) return {};
    if (has("_MORTAR")) return "MORTAR 는 묶는 거리를 요소의 두께나 PENMAX 로 따로 정한다(Vol_I 11-133)";
    if (has("SINGLE_SURFACE") || has("GENERAL")) return "한 면 안에서 가까운 곳끼리 묶는 꼴이라 짝이 되는 면이 적혀 있지 않다(Vol_I 11-9)";
    return {};
}

struct Side { std::vector<Facet> faces; std::vector<int> nodes; bool whole = false; std::vector<std::array<int, 4>> stray; };   // stray 는 요소의 면이 아닌 세그먼트

// 묶음의 주 면 하나와 그 둘레를 빨리 찾는 격자
struct Plate { std::vector<int> ring; std::vector<Vec3> x; Vec3 n{{0, 0, 0}}, c{{0, 0, 0}}; double diagonal = 0, thick = 0, area = 0, depth = 0; };   // depth 는 면 뒤 솔리드의 두께(glue 일 때만)
struct Grid {
    double h = 1;
    std::unordered_map<uint64_t, std::vector<uint32_t>> cells;
    static uint64_t key(long long i, long long j, long long k) { return (static_cast<uint64_t>(i & 0x1FFFFF) << 42) | (static_cast<uint64_t>(j & 0x1FFFFF) << 21) | static_cast<uint64_t>(k & 0x1FFFFF); }
    long long slot(double v) const { return static_cast<long long>(std::floor(v / h)); }
    void add(uint32_t i, const Vec3& lo, const Vec3& hi) {
        for (long long a = slot(lo[0]); a <= slot(hi[0]); ++a) for (long long b = slot(lo[1]); b <= slot(hi[1]); ++b) for (long long c = slot(lo[2]); c <= slot(hi[2]); ++c) cells[key(a, b, c)].push_back(i);
    }
    const std::vector<uint32_t>& around(const Vec3& x) const { static const std::vector<uint32_t> none; const auto it = cells.find(key(slot(x[0]), slot(x[1]), slot(x[2]))); return it == cells.end() ? none : it->second; }
};

struct Contacts {
    DeckRefs& d;
    const LoadTarget& t;
    const std::unordered_map<int, int>& rigidOf;
    const std::set<std::pair<int, int>>& gone;
    LoadPlan& plan;
    const Model& m;
    std::map<int, std::vector<uint32_t>> elemsOf;            // 파트 → 요소
    std::map<int, std::vector<Facet>> skins;                 // 파트 → 바깥면
    std::unordered_map<int, double> shellAt;                 // 절점 → 붙은 셸의 가장 큰 두께
    std::unordered_set<int> slaves, moved;                   // 이미 묶은 절점 · 강제 운동을 받는 절점
    std::map<size_t, int> tieBlock;                          // plan.ties 의 차례 → 블록(종속 쪽 면이 있는 것)
    std::vector<int> contactBlock;                           // plan.contacts 의 차례 → 블록

    // 파트의 바깥면 — 솔리드 · 두께 셸은 그 파트 안에서 한 번만 나오는 면(파트 사이의 맞붙은 면도 바깥이다), 셸은 양쪽
    const std::vector<Facet>& skin(int pid) {
        const auto [it, fresh] = skins.emplace(pid, std::vector<Facet>());
        if (!fresh || !elemsOf.count(pid)) return it->second;
        std::map<std::array<int, 4>, std::pair<Facet, int>> seen;
        for (const uint32_t i : elemsOf.at(pid)) {
            const Elem& e = m.elems[i];
            if (e.family == Family::Shell) { it->second.push_back({i, -1}); continue; }
            const auto& faces = shapeFaces(e.shape);
            for (size_t k = 0; k < faces.size(); ++k) {
                const int* n = m.nodesOf(e);
                const auto& f = faces[k];
                ++seen.emplace(topo::faceKey({{n[f[0]], n[f[1]], n[f[2]], f.size() > 3 ? n[f[3]] : n[f[2]]}}), std::make_pair(Facet{i, static_cast<int>(k)}, 0)).first->second.second;
            }
        }
        for (const auto& [key, v] : seen) { (void)key; if (v.second == 1) it->second.push_back(v.first); }
        std::sort(it->second.begin(), it->second.end());
        return it->second;
    }

    std::vector<int> ringOf(const Facet& f) const { std::vector<int> r; facetRing(m, f, r); return r; }
    Vec3 centre(const std::vector<int>& ring) const {
        Vec3 c{{0, 0, 0}};
        for (const int n : ring) { const Vec3 x = at(*m.node(n)); for (size_t k = 0; k < 3; ++k) c[k] += x[k] / static_cast<double>(ring.size()); }
        return c;
    }
    // 면에 놓인 절점(중간 절점도)
    void nodesOn(const Facet& f, std::set<int>& out) const {
        const Elem& e = m.elems[f.elem];
        const int* n = m.nodesOf(e);
        const auto ring = ringOf(f);
        out.insert(ring.begin(), ring.end());
        const auto& mids = midEdges(e.shape);
        for (size_t k = 0; k < mids.size() && shapeCorners(e.shape) + static_cast<int>(k) < e.n; ++k)
            if (std::count(ring.begin(), ring.end(), n[mids[k].first]) && std::count(ring.begin(), ring.end(), n[mids[k].second])) out.insert(n[shapeCorners(e.shape) + static_cast<int>(k)]);
    }
    int bodyOf(const std::vector<Facet>& faces) const {      // 면이 모두 한 강체의 것이면 그 차례, 아니면 -1
        int body = -1;
        for (const Facet& f : faces) for (const int n : ringOf(f)) {
            const auto r = rigidOf.find(n);
            if (r == rigidOf.end() || (body >= 0 && body != r->second)) return -1;
            body = r->second;
        }
        return body;
    }

    // SURFA(which 0) · SURFB(1) — 카드 1 의 번호 · 종류 · 상자(67504-67657)
    Side side(const Row& one, size_t which, const Form& form, int block, std::string& bad) {
        Side s;
        const int id = one.id(which), type = one.id(which + 2), box = one.id(which + 4);
        const std::string name = which ? "SURFB" : "SURFA";
        if (!bad.empty()) return s;
        if (id == 0 && type != 5) {
            if (form.kind == Kind::Self && !which) s.whole = true;                                         // 67644
            else bad = kDeckFault + name + " 가 0 이다 — 단일 면 접촉에서만 쓰는 값이다(67644)";
            return s;
        }
        std::set<int> pids;
        switch (type) {
            case 0: {
                const Set* g = d.set(Set::Kind::Segment, id, bad);
                if (!g) return s;
                std::set<Facet> once;
                const auto hits = facesOfSegments(m, {&g->segments});
                for (size_t k = 0; k < hits[0].size(); ++k) {
                    const FaceHit& h = hits[0][k];
                    if (h.elem < 0) { s.stray.push_back(g->segments[k]); continue; }
                    const auto i = static_cast<uint32_t>(h.elem);
                    const bool shell = m.elems[i].family == Family::Shell;
                    const Facet f{i, shell && !form.oneSided ? -1 : h.face};                               // 자동 접촉은 셸의 양쪽을 본다(66841)
                    if (once.insert(f).second) s.faces.push_back(f);
                }
                if (!s.stray.empty()) d.lost(block, name + " — 옮긴 요소의 면이 아닌 세그먼트는 뺐다", s.stray.size());
                break;
            }
            case 1: {
                const Set* g = d.set(Set::Kind::Shell, id, bad);
                if (!g) return s;
                for (uint32_t i = 0; i < m.elems.size(); ++i) if (m.elems[i].family == Family::Shell && std::binary_search(g->ids.begin(), g->ids.end(), m.elems[i].id)) s.faces.push_back({i, -1});
                break;
            }
            case 2: case 6: {
                const Set* g = d.set(Set::Kind::Part, id, bad);
                if (!g) return s;
                if (type == 2) pids.insert(g->ids.begin(), g->ids.end());
                else for (const auto& p : elemsOf) if (!std::binary_search(g->ids.begin(), g->ids.end(), p.first)) pids.insert(p.first);
                break;
            }
            case 3: pids.insert(id); break;
            case 4:
                if (which || (form.kind != Kind::Nodes && form.kind != Kind::Tie && form.kind != Kind::Break)) { bad = kDeckFault + name + " 에 절점 세트를 쓸 수 없는 꼴이다(66810)"; return s; }
                if (const Set* g = d.set(Set::Kind::Node, id, bad)) s.nodes = d.nodes(*g, block);
                if (bad.empty() && s.nodes.empty()) bad = name + " 의 절점이 하나도 없다";
                return s;
            case 5:
                if (!box) { s.whole = true; return s; }
                for (const auto& p : elemsOf) pids.insert(p.first);
                break;
            default: bad = name + " 의 종류 " + str(type) + " 은 옮기지 않는다"; return s;
        }
        size_t bare = 0;
        for (const int p : pids) { const auto& f = skin(p); if (f.empty()) ++bare; s.faces.insert(s.faces.end(), f.begin(), f.end()); }
        if (bare) d.lost(block, name + " — 면이 있는 요소가 없는 파트는 뺐다(보 · 이산 요소의 접촉은 옮기지 않는다)", bare);
        if (box && type >= 2) {
            std::array<double, 6> lim{};
            if (box < 0) bad = "접촉 부피(*DEFINE_CONTACT_VOLUME)로 고른 면은 옮기지 않는다";
            else if (d.box(box, lim, bad)) {
                s.faces.erase(std::remove_if(s.faces.begin(), s.faces.end(), [&](const Facet& f) {
                    for (const int n : ringOf(f)) { const Vec3 x = at(*m.node(n)); for (size_t k = 0; k < 3; ++k) if (x[k] < lim[2 * k] || x[k] > lim[2 * k + 1]) return true; }
                    return false;
                }), s.faces.end());
                d.near(block, "상자로 고른 면은 코너가 모두 상자 안인 것만 냈다 — LS-DYNA 가 걸친 면을 어떻게 하는지는 확인하지 않았다");
            }
        }
        if (bad.empty() && s.faces.empty()) bad = name + " 의 면이 하나도 없다";
        return s;
    }

    // 같은 면은 하나로
    int add(std::vector<Facet> faces, std::vector<int> nodes) {
        for (size_t i = 0; i < plan.surfaces.size(); ++i) {
            const auto& s = plan.surfaces[i];
            if (s.nodes == nodes && s.faces.size() == faces.size() && std::equal(faces.begin(), faces.end(), s.faces.begin(), [](const Facet& a, const Facet& b) { return a.elem == b.elem && a.face == b.face; })) return static_cast<int>(i);
        }
        plan.surfaces.push_back({"SURF" + str(static_cast<long long>(plan.surfaces.size()) + 1), std::move(faces), std::move(nodes)});
        return static_cast<int>(plan.surfaces.size()) - 1;
    }

    // 벌점(용수철)의 배율 · 감쇠 · 파고듦 검사 — 적힌 값이 있으면 그 값을 말한다
    void stiffness(int block, const Row& two, const Row& three) {
        std::string s;
        const std::pair<const char*, double> cells[] = {{"VDC", two(4)}, {"PENCHK", two(5)}, {"SFSA", three(0) == 1 ? 0 : three(0)}, {"SFSB", three(1) == 1 ? 0 : three(1)}};
        for (const auto& [name, v] : cells) if (v != 0) s += (s.empty() ? "" : " · ") + std::string(name) + " " + real(v);
        if (!s.empty()) d.near(block, "감쇠 · 파고듦 검사 · 벌점 강성 배율(" + s + ")은 옮기지 않았다");
    }

    // ── 묶음 ────────────────────────────────────────────────────────────────

    double thicknessOf(uint32_t i, double area) const {      // 셸은 두께, 솔리드는 부피 / 면적(73316)
        const Elem& e = m.elems[i];
        bool even = true;
        return e.family == Family::Shell ? meanThickness(m, i, even) : area > 0 ? solidVolume(m, e) / area : 0;
    }

    // 묶임의 자(73299 ~ 73325) — 쓸 주 면과 그 둘레의 격자, 묶일 절점. 묶음을 짓는 tie 와 재기만 하는 apart 가 함께 쓴다
    struct Ruler {
        std::set<int> asked, master;                         // 묶일 쪽의 절점 · 주 면의 절점
        std::vector<Facet> faces;
        std::vector<Plate> plates;                           // faces 와 같은 차례
        size_t stiff = 0, solids = 0;                        // 강체라 뺀 주 면 · 솔리드의 주 면
        double sa = 0, sb = 0, fa = 1;                       // 카드 3 의 SAST · SBST · SFSAT
        double mean = 0, top = 0;                            // 주 면 상자의 평균 · 가장 큰 크기
        bool glue = false, bare = false;                     // Form 의 것 — 켜지면 접촉 두께의 절반씩에 0.01 √(2 × 면적)을 더한 거리다
        double brick = 0;
        Grid grid;
        double reach(const Plate& p, double tn) const { return glue ? 0.5 * (tn + p.thick) + 0.01 * std::sqrt(2 * p.area) : sa < 0 || sb < 0 ? 0.6 * (std::fabs(sa) + std::fabs(sb)) : std::max(0.6 * (tn + p.thick), 0.05 * p.diagonal); }
    };
    double nodeThick(const Ruler& r, int n) const {
        const auto s = shellAt.find(n);
        if (r.glue) return s == shellAt.end() ? r.brick : r.bare ? 0 : r.sa > 0 ? r.sa : r.fa * s->second;       // SAST 는 셸 · 보의 칸이다
        return r.sa > 0 ? r.sa : s == shellAt.end() ? 0 : r.fa * s->second;
    }

    Ruler ruler(const Form& f, const Side& a, const Side& b, const Row& three) {
        Ruler r;
        r.asked.insert(a.nodes.begin(), a.nodes.end());
        for (const Facet& q : a.faces) nodesOn(q, r.asked);
        r.sa = three(2);
        r.sb = three(3);
        r.fa = three(4) == 0 ? 1 : three(4);
        r.glue = f.glue;
        r.bare = f.bare;
        r.brick = f.brick;
        const double fb = three(5) == 0 ? 1 : three(5);
        for (Facet q : b.faces) {
            Plate p;
            if (q.face < 0) q.face = 0;
            p.n = facetRing(m, q, p.ring);
            if (!f.penalty && std::all_of(p.ring.begin(), p.ring.end(), [&](int n) { return rigidOf.count(n) > 0; })) { ++r.stiff; continue; }
            for (const int n : p.ring) p.x.push_back(at(*m.node(n)));
            p.c = centre(p.ring);
            const Vec3 u = minus(p.x[2], p.x[0]), v = minus(p.x.back(), p.x[1]);
            p.diagonal = p.x.size() > 3 ? std::min(norm(u), norm(v)) : std::min({norm(u), norm(v), norm(minus(p.x[1], p.x[0]))});
            p.area = 0.5 * norm(cross(u, v));
            p.thick = r.sb > 0 ? r.sb : fb * thicknessOf(q.elem, p.area);
            if (f.glue && m.elems[q.elem].family != Family::Shell) { p.depth = thicknessOf(q.elem, p.area); p.thick = f.brick; }
            else if (f.bare) p.thick = 0;
            r.solids += m.elems[q.elem].family != Family::Shell;
            nodesOn(q, r.master);
            r.plates.push_back(std::move(p));
            r.faces.push_back(q);
        }
        double most = 0;
        for (const int n : r.asked) most = std::max(most, nodeThick(r, n));
        std::vector<std::pair<Vec3, Vec3>> bounds;
        for (const Plate& p : r.plates) {
            const double pad = r.reach(p, most) + 1e-6 * p.diagonal;
            Vec3 lo = p.x[0], hi = p.x[0];
            for (const Vec3& x : p.x) for (size_t k = 0; k < 3; ++k) { lo[k] = std::min(lo[k], x[k]); hi[k] = std::max(hi[k], x[k]); }
            double span = 0;
            for (size_t k = 0; k < 3; ++k) { lo[k] -= pad; hi[k] += pad; span = std::max(span, hi[k] - lo[k]); }
            bounds.push_back({lo, hi});
            r.mean += span / static_cast<double>(r.plates.size());
            r.top = std::max(r.top, span);
        }
        r.grid.h = std::max(r.mean, r.top / 32);
        if (!(r.grid.h > 0)) r.grid.h = 1;
        for (uint32_t i = 0; i < r.plates.size(); ++i) r.grid.add(i, bounds[i].first, bounds[i].second);
        return r;
    }

    // 절점을 주 면에 내린 거리 — 내린 자리가 면 안인 것 가운데 가장 가까운 것. 묶임 거리 안이 아니면 음수
    double drop(const Ruler& r, int n) const {
        const Vec3 x = at(*m.node(n));
        double best = std::numeric_limits<double>::infinity();
        bool in = false;
        for (const uint32_t i : r.grid.around(x)) {
            const Plate& p = r.plates[i];
            const double h = dot(minus(x, p.c), p.n);
            if (std::fabs(h) >= best) continue;
            bool inside = true;
            for (size_t k = 0; k < p.x.size() && inside; ++k) {
                const Vec3 edge = minus(p.x[(k + 1) % p.x.size()], p.x[k]), inward = cross(p.n, edge);
                inside = dot(minus(x, p.x[k]), inward) >= -1e-6 * p.diagonal * norm(inward);
            }
            if (!inside) continue;
            best = std::fabs(h);
            in = best <= r.reach(p, nodeThick(r, n)) || (r.glue && h < 0 && best <= p.depth);                    // 솔리드에 파고든 절점은 닿은 것이다
        }
        return in ? best : -1;
    }

    void tie(const Form& f, int block, const Row& one, const Row& two, const Row& three, std::string& bad) {
        const Side a = side(one, 0, f, block, bad), b = side(one, 1, f, block, bad);
        if (bad.empty() && (a.whole || b.whole)) bad = "모형 전체를 한쪽으로 하는 묶음은 옮기지 않는다";
        if (!bad.empty()) return;
        LoadPlan::Tie out;
        Ruler q0 = ruler(f, a, b, three);
        if (q0.stiff) d.lost(block, "주 면이 강체 파트다 — 이 꼴은 구속식이라 강체에 묶이지 않는다(73415). LS-DYNA 에서도 묶이지 않는 면이라 묶지 않았다", q0.stiff);
        if (q0.plates.empty()) return;
        const std::set<int>& asked = q0.asked;
        std::vector<Facet>& faces = q0.faces;
        const size_t solids = q0.solids;
        const int body = bodyOf(faces);
        size_t far = 0;
        for (const int n : asked) {
            if (q0.master.count(n)) { d.say(block, Cls::Exact, "주 면과 이미 나눠 쓰는 절점은 묶을 것이 없다"); continue; }
            const double best = drop(q0, n);
            if (best < 0) { ++far; continue; }
            const auto r = rigidOf.find(n);
            if (r != rigidOf.end() && !f.penalty) { d.lost(block, "강체에 든 절점은 이 꼴(구속식)로 묶이지 않는다(67038 · 73415) — 묶지 않았다"); continue; }
            if (r != rigidOf.end() && (t.ansys || plan.pairs)) { d.lost(block, "강체에 든 절점은 이 대상이 묶음의 종속으로 받지 않는다 — 묶지 않았다"); continue; }
            if (gone.count({n, 0}) || gone.count({n, 1}) || gone.count({n, 2})) { d.lost(block, "구속식이 이미 정하는 절점은 묶지 않았다 — 한 자유도를 두 번 정할 수 없다"); continue; }
            if (!slaves.insert(n).second) { d.lost(block, "앞 묶음이 이미 묶은 절점은 뺐다 — 대상은 한 절점을 한 번만 묶는다"); continue; }
            if (plan.fixed.count(n) || moved.count(n)) d.near(block, "SPC · 강제 운동도 받는 절점을 묶었다 — 겹친 구속을 대상이 어떻게 푸는지는 확인하지 않았다");
            out.nodes.push_back(n);
            out.reach = std::max(out.reach, best);
        }
        if (far) d.near(block, "묶임 거리 안에 면이 없는 절점은 묶지 않았다 — LS-DYNA 도 경고하고 묶지 않는다(73299)", far);
        if (out.nodes.empty()) { d.lost(block, "묶을 절점이 하나도 없다"); return; }
        out.asked = asked.size();
        out.move = !f.offset;
        out.rotation = f.rotation;
        out.body = body;
        out.name = "TIE" + str(static_cast<long long>(plan.ties.size()) + 1);
        d.used(block);
        if (f.penalty && f.kind == Kind::Tie) d.near(block, "용수철 묶음(OFFSET)을 구속식 묶음으로 냈다 — 이음매의 무름이 없어진다");
        if (f.offset && plan.kind == Analysis::Explicit && !t.ansys && out.reach > 0) d.near(block, "틈을 남긴 묶음은 Abaqus/Explicit 에서 강체 회전을 틀리게 전한다(UG 35.3.1) — 크게 돌면 다르다");
        if (f.rotation && solids) d.near(block, "주 면이 솔리드라 묶인 셸 절점의 회전은 묶이지 않는다 — LS-DYNA 는 면의 움직임으로 회전도 묶는다");
        if (t.ansys && out.move && out.reach > 1e-9 * std::max(q0.mean, q0.top)) d.near(block, "절점을 면으로 옮기지 않고 그 자리에서 묶었다 — LS-DYNA 는 시작할 때 면으로 옮긴다(가장 먼 것 " + real(out.reach) + ")");
        if (f.heat) d.lost(block, "열 칸(THRM)은 옮기지 않았다");
        if (f.penalty) stiffness(block, two, three);
        if (!shellAt.empty() && (std::any_of(out.nodes.begin(), out.nodes.end(), [&](int n) { return shellAt.count(n) > 0; }) || solids < faces.size()))
            d.near(block, "셸 두께가 드는 묶임 거리는 LS-DYNA 의 실행과 견주지 않았다");
        if (two(0) != 0 && f.kind == Kind::Tie) d.say(block, Cls::Exact, "묶음의 FS · FD 는 LS-DYNA 도 쓰지 않는다");
        out.master = add(std::move(faces), {});
        if (!t.ansys && !plan.pairs) {                       // 일반 접촉에서 뺄 종속 쪽 면
            std::vector<Facet> held;
            for (const Facet& q : a.faces) { const auto ring = ringOf(q); if (std::all_of(ring.begin(), ring.end(), [&](int n) { return std::binary_search(out.nodes.begin(), out.nodes.end(), n); })) held.push_back({q.elem, std::max(q.face, 0)}); }
            if (!held.empty()) { out.slave = add(std::move(held), {}); tieBlock[plan.ties.size()] = block; }
        }
        plan.ties.push_back(std::move(out));
    }

    // ── 접촉 ────────────────────────────────────────────────────────────────

    // 접촉 쌍은 셸의 양면을 받지 않는다 — 셸 파트마다 상대를 보는 쪽 하나를 가까운 자리에 무게를 두어 고른다
    void turnShells(std::vector<Facet>& faces, const std::vector<Vec3>& other, int block) {
        std::map<int, std::vector<size_t>> shells;
        for (size_t i = 0; i < faces.size(); ++i) if (faces[i].face < 0) shells[m.elems[faces[i].elem].pid].push_back(i);
        for (const auto& [pid, at0] : shells) {
            (void)pid;
            double vote = 1;
            if (!other.empty()) {
                vote = 0;
                for (size_t k = 0; k < at0.size(); k += std::max<size_t>(1, at0.size() / 200)) {
                    std::vector<int> ring;
                    const Vec3 n = facetRing(m, faces[at0[k]], ring), c = centre(ring);
                    double best = std::numeric_limits<double>::infinity(), side = 0;
                    for (const Vec3& x : other) { const Vec3 r = minus(x, c); const double q = dot(r, r); if (q < best) { best = q; side = dot(n, r); } }
                    vote += side / std::pow(best + 1e-30, 1.5);
                }
            }
            for (const size_t i : at0) faces[i].face = vote >= 0 ? 0 : 1;
        }
        if (shells.empty()) return;
        if (other.empty()) d.lost(block, "제 안의 접촉에서 셸은 양의 쪽 면만 냈다 — 접촉 쌍은 양면을 받지 않는다");
        else d.near(block, "셸 파트는 상대를 보는 쪽 면 하나만 냈다 — 접촉 쌍은 양면을 받지 않는다");
    }
    std::vector<Vec3> places(const Side& s) const {
        std::vector<Vec3> out;
        for (const Facet& f : s.faces) out.push_back(centre(ringOf(f)));
        for (const int n : s.nodes) out.push_back(at(*m.node(n)));
        return out;
    }

    void contact(const Form& f, int block, const Row& one, const Row& two, const Row& three, bool options, std::string& bad) {
        Side a = side(one, 0, f, block, bad), b;
        const bool self = f.kind == Kind::Self;
        if (!self) b = side(one, 1, f, block, bad);
        if (!bad.empty()) return;
        LoadPlan::Contact out;
        out.thick = {{three(2), three(3)}};
        out.scale = {{three(4) == 0 ? 1 : three(4), three(5) == 0 ? 1 : three(5)}};
        if (!self && b.whole) { std::swap(a, b); std::swap(out.thick[0], out.thick[1]); std::swap(out.scale[0], out.scale[1]); }
        const bool alone = self || (a.whole && b.whole);
        if (t.ansys && alone) { bad = "전체 접촉 · 제 안의 접촉은 이 판에서 ANSYS 로 옮기지 않는다(사용자 결정 2026-12-22)"; return; }
        const int bodyA = a.faces.empty() ? -1 : bodyOf(a.faces), bodyB = b.faces.empty() ? -1 : bodyOf(b.faces);
        if (plan.pairs || t.ansys) {
            if (a.whole) {                                    // 상대 파트를 뺀 나머지의 바깥면
                std::set<int> theirs;
                for (const Facet& q : b.faces) theirs.insert(m.elems[q.elem].pid);
                for (const auto& p : elemsOf) if (!theirs.count(p.first)) { const auto& s = skin(p.first); a.faces.insert(a.faces.end(), s.begin(), s.end()); }
                a.whole = false;
                if (a.faces.empty()) { bad = "상대 파트를 빼면 면이 하나도 없다"; return; }
                if (!alone) d.near(block, "「전부」 쪽은 상대 파트를 뺀 나머지 파트의 바깥면으로 냈다");
            } else if (!self && bodyA >= 0 && bodyB < 0) {
                std::swap(a, b);
                d.near(block, "SURFA 가 강체라 두 면을 바꿔 적었다 — 접촉 쌍의 종속은 변형하는 쪽이라야 한다");
            } else if (bodyA >= 0 && bodyB >= 0) d.near(block, "두 면이 다 강체다 — 대상이 그런 접촉 쌍을 받는지 확인하지 않았다");
            const auto toB = places(b);
            turnShells(a.faces, toB, block);
            if (!alone) turnShells(b.faces, places(a), block);
            if (out.thick[0] != 0 || out.thick[1] != 0 || out.scale[0] != 1 || out.scale[1] != 1) { d.lost(block, "접촉 두께 고침(SAST · SBST · SFSAT · SFSBT)은 접촉 쌍에 옮기지 않았다"); out.thick = {{0, 0}}; out.scale = {{1, 1}}; }
        }
        if (t.ansys && std::any_of(a.faces.begin(), a.faces.end(), [&](const Facet& q) { return m.elems[q.elem].n > shapeCorners(m.elems[q.elem].shape); })) d.near(block, "중간 절점이 있는 면의 접촉 요소를 코너 절점으로만 냈다");
        for (double& v : out.thick) if (v < 0) { d.lost(block, "음수 접촉 두께(공구를 미는 칸)는 옮기지 않았다"); v = 0; }
        const double fsf = three(6) == 0 ? 1 : three(6), fs = two(0);
        if (fs == 2 || fs < 0) d.lost(block, "마찰을 파트 · 마찰표에서 읽는 칸(FS " + real(fs) + ")은 옮기지 않았다 — 마찰 없이 냈다");
        else {
            out.fs = out.fd = fs * fsf;
            if (two(2) != 0) {                                                                             // DC 0 이면 늘 FS 다(67729)
                out.fd = two(1) * fsf;
                out.dc = two(2);
                if (t.ansys && out.fs > 0 && !(out.fd > 0)) d.near(block, "움직이면 마찰이 0 으로 줄지만(FD 0 · DC " + real(out.dc) + ") ANSYS 의 MU 는 FD 이고 FACT(FS/FD)를 적을 수 없다 — 줄지 않는 FS 로 냈다");
                else if (t.ansys && !(out.fs > 0) && out.fd > 0) d.near(block, "멈춘 마찰(FS)이 0 인데 ANSYS 는 FACT(FS/FD) 0 을 1 로 읽는다 — 처음부터 FD 로 냈다");
                else if (out.fd > out.fs) d.near(block, "움직이는 마찰(FD)이 멈춘 마찰(FS)보다 크다 — 매뉴얼의 식대로 적었고 대상이 받는지는 확인하지 않았다");
            }
        }
        if (two(3) != 0) d.lost(block, "점성 마찰의 위 한계(VC " + real(two(3)) + ")는 옮기지 않았다");
        if (f.heat) d.lost(block, "열 칸(THRM)은 옮기지 않았다");
        if (f.mortar) d.near(block, "MORTAR 정식은 대상의 접촉 정식으로 바뀐다");
        if (f.oneSided) d.near(block, "한쪽만 보는 옛 접촉을 대상의 접촉으로 냈다 — 셸의 어느 쪽을 보는지가 다를 수 있다");
        if (f.general) d.near(block, "보끼리 · 셸 모서리의 접촉은 대상의 규칙을 따른다");
        if (options) d.near(block, "선택 카드(A ~)의 칸(SOFT · DEPTH · IGNORE …)은 옮기지 않았다");
        stiffness(block, two, three);
        d.near(block, "벌점 강성 · 감쇠 · 처음 파고듦을 푸는 법은 대상의 기본을 따른다");
        d.used(block);
        out.name = "CONTACT" + str(static_cast<long long>(plan.contacts.size()) + 1);
        if (!a.whole) out.a = add(std::move(a.faces), std::move(a.nodes));
        if (!alone) out.b = add(std::move(b.faces), std::move(b.nodes));
        contactBlock.push_back(block);
        plan.contacts.push_back(std::move(out));
    }

    // 접촉 카드의 자리(키워드 줄 → 블록)와 파트 · 셸 두께의 표. 접촉이 없으면 비었다
    std::map<size_t, int> prepare() {
        std::map<size_t, int> blockAt;
        for (size_t b = 0; b < d.cards.size(); ++b) if (starts(d.cards[b].kw, "*CONTACT_")) blockAt[d.cards[b].kwLine] = static_cast<int>(b);
        if (blockAt.empty()) return blockAt;
        for (uint32_t i = 0; i < m.elems.size(); ++i) {
            const Elem& e = m.elems[i];
            if (e.family == Family::Solid || e.family == Family::TShell || e.family == Family::Shell || e.family == Family::Beam) elemsOf[e.pid].push_back(i);
            if (e.family != Family::Shell) continue;
            bool even = true;
            const double thick = meanThickness(m, i, even);
            for (int k = 0; k < e.n; ++k) { double& v = shellAt[m.nodesOf(e)[k]]; v = std::max(v, thick); }
        }
        return blockAt;
    }

    // 두 면 사이 가장 가까운 거리와 그 자리의 묶임 거리(가장 가까운 면의 것. 같은 거리면 큰 쪽) — t 에 적힌 것보다 가까우면 바꾼다
    void nearest(const Side& a, const Ruler& r, double thick, ApartTie& t) const {
        auto solid = [](const std::vector<Vec3>& x) { rebind::Face q; for (const Vec3& v : x) q.p[static_cast<size_t>(q.n++)] = Vector3D(v[0], v[1], v[2]); return q; };
        std::vector<rebind::Face> mine;
        for (const Facet& q : a.faces) { std::vector<Vec3> x; for (const int n : ringOf(q)) x.push_back(at(*m.node(n))); mine.push_back(solid(x)); }
        for (const int n : a.nodes) mine.push_back(solid({at(*m.node(n))}));
        const rebind::FaceTree tree(std::move(mine));
        for (const Plate& p : r.plates) {
            const double slack = 1e-9 * p.diagonal, g = tree.distance(solid(p.x), t.gap + slack);
            if (g >= t.gap + slack) continue;
            if (g < t.gap - slack || r.reach(p, thick) > t.reach) { t.reach = r.reach(p, thick); t.smp = 0.9 * (thick + p.thick); }
            t.gap = std::min(t.gap, g);
        }
    }

    // 묶는 접촉 가운데 파트 pids 에 닿는데 그 파트를 묶을 절점이 하나도 없는 것(처음부터 켜져 있는 것만 — 나중에 켜지면 그때의 자리를 모른다)
    std::vector<ApartTie> apart(const std::set<int>& pids) {
        std::vector<ApartTie> out;
        const auto blockAt = prepare();
        if (blockAt.empty()) return out;
        std::unordered_set<int> own;
        for (const int p : pids) if (const auto it = elemsOf.find(p); it != elemsOf.end()) for (const uint32_t i : it->second) own.insert(m.nodesOf(m.elems[i]), m.nodesOf(m.elems[i]) + m.elems[i].n);
        auto ours = [&](const std::array<int, 4>& g) { return std::any_of(g.begin(), g.end(), [&](int n) { return own.count(n) > 0; }); };
        auto touches = [&](const Side& s) {
            return s.whole || std::any_of(s.faces.begin(), s.faces.end(), [&](const Facet& q) { return pids.count(m.elems[q.elem].pid) > 0; }) || std::any_of(s.nodes.begin(), s.nodes.end(), [&](int n) { return own.count(n) > 0; }) || std::any_of(s.stray.begin(), s.stray.end(), ours);
        };
        auto any = [](const Side& s) { return !s.faces.empty() || !s.nodes.empty() || !s.stray.empty(); };
        auto split = [&](const Side& s) {                    // pids 의 것 · 나머지
            std::pair<Side, Side> r;
            for (const Facet& q : s.faces) (pids.count(m.elems[q.elem].pid) ? r.first : r.second).faces.push_back(q);
            for (const int n : s.nodes) (own.count(n) ? r.first : r.second).nodes.push_back(n);
            for (const auto& g : s.stray) (ours(g) ? r.first : r.second).stray.push_back(g);
            return r;
        };
        // 요소의 면이 아닌 세그먼트(육면체의 면을 세모 둘로 적은 것)도 솔버는 면으로 본다 — 그 자리는 두께를 몰라 재지 못한다
        auto unread = [](const Side& s, const char* name) { return s.stray.empty() ? std::string() : std::string(name) + " 의 세그먼트 " + str(static_cast<long long>(s.stray.size())) + " 개가 요소의 면이 아니다(면의 절점을 다 적지 않은 것 · 덱에 없는 절점)"; };
        for (const ContactDef& c : ct_parseContacts(m.deck.lines)) {
            Form f = formOf(c.type);
            const std::string blind = unruled(c.type);
            const bool self = !blind.empty() && (c.type.find("SINGLE_SURFACE") != std::string::npos || c.type.find("GENERAL") != std::string::npos);
            if (self) f.kind = Kind::Self;
            else if (!blind.empty() || (f.kind == Kind::Other && starts(c.type, "TIED_"))) f.kind = Kind::Tie;   // 옮기지 않는 꼴(_FAILURE · SHELL_EDGE_TO_SOLID)도 묶는 규칙은 같다
            if ((f.kind != Kind::Tie && f.kind != Kind::Break && !self) || c.cardLine[2] < 0) continue;
            ApartTie t;
            t.block = blockAt.at(static_cast<size_t>(c.startLine));
            t.id = c.idCid;
            std::string odd, badA, badB;
            const int width = cardWidth(m, d.cards[static_cast<size_t>(t.block)].kwLine);
            auto row = [&](int line) { return Row{cardcut::cut(m.deck.lines[static_cast<size_t>(line)], width).f, &odd}; };
            const Row one = row(c.cardLine[0]), two = row(c.cardLine[1]), three = row(c.cardLine[2]);
            if (two(6) != 0) continue;
            if (f.kind == Kind::Break && starts(c.type, "AUTOMATIC_")) {
                const Row four = c.card4Lines.empty() ? Row() : row(c.card4Lines[0]);
                t.glue = f.glue = true;
                t.both = !starts(c.type, "AUTOMATIC_ONE_WAY_");                                              // 두 방향 접촉은 어느 쪽을 SURFA 로 적어도 같다(Vol_I 11-8)
                t.option = four.id(0);
                f.bare = std::abs(t.option) == 2 && four(3) == 1;
                f.brick = c.optLines.size() > 1 ? std::max(0.0, row(c.optLines[1])(6)) : 0;
            }
            Side a = side(one, 0, f, t.block, badA), b = self ? Side() : side(one, 1, f, t.block, badB);
            if (!touches(a) && !touches(b)) continue;
            if (!blind.empty()) { t.why = blind; out.push_back(t); continue; }
            for (Side* s : {&a, &b}) if (s->whole) for (const auto& p : elemsOf) { const auto& q = skin(p.first); s->faces.insert(s->faces.end(), q.begin(), q.end()); }   // 종류 5 — 모든 파트의 바깥면
            t.why = !badA.empty() ? (a.stray.empty() ? badA : unread(a, "SURFA")) : !badB.empty() ? (b.stray.empty() ? badB : unread(b, "SURFB")) : odd;
            if (!t.why.empty()) { out.push_back(t); continue; }
            // pids 와 나머지 사이만 본다 — 세트의 다른 파트가 묶여 있으면 이 파트가 떨어진 것이 가려진다. pids 끼리만 묶는 접촉이면 그대로 잰다
            const std::pair<Side, Side> sa = split(a), sb = split(b);
            std::vector<std::pair<const Side*, const Side*>> pairs;
            if (any(sa.first) && any(sb.second)) pairs.push_back({&sa.first, &sb.second});
            if (any(sa.second) && any(sb.first)) pairs.push_back({&sa.second, &sb.first});
            if (pairs.empty()) pairs.push_back({&a, &b});
            const size_t forward = pairs.size();
            Row back = three;                                // 거꾸로 보는 쪽 — SURFA 와 SURFB 의 두께 칸도 바꾼다
            back.f.resize(8);
            std::swap(back.f[2], back.f[3]);
            std::swap(back.f[4], back.f[5]);
            if (t.both) for (size_t k = 0; k < forward; ++k) pairs.push_back({pairs[k].second, pairs[k].first});
            t.others = (any(sa.first) && any(sa.second)) || (any(sb.first) && any(sb.second));
            t.gap = std::numeric_limits<double>::infinity();
            std::vector<Ruler> rulers;
            std::vector<double> thick(pairs.size(), 0);
            bool held = false;
            for (size_t k = 0; k < pairs.size() && !held; ++k) {
                rulers.push_back(ruler(f, *pairs[k].first, *pairs[k].second, k < forward ? three : back));
                const Ruler& r = rulers.back();
                for (auto n = r.asked.begin(); n != r.asked.end() && !held; ++n) {
                    if (r.master.count(*n)) continue;
                    ++t.asked;
                    thick[k] = std::max(thick[k], nodeThick(r, *n));
                    held = drop(r, *n) >= 0;
                }
            }
            if (held) continue;
            for (size_t k = 0; k < forward && t.why.empty(); ++k) t.why = !pairs[k].first->stray.empty() ? unread(*pairs[k].first, "SURFA") : unread(*pairs[k].second, "SURFB");
            if (!t.why.empty()) { out.push_back(t); continue; }
            if (!t.asked) continue;
            for (size_t k = 0; k < pairs.size(); ++k) nearest(*pairs[k].first, rulers[k], thick[k], t);
            if (std::isfinite(t.gap)) out.push_back(t);
        }
        return out;
    }

    void run() {
        const std::map<size_t, int> blockAt = prepare();
        if (blockAt.empty()) return;
        for (const auto& q : plan.motions) moved.insert(q.nodes.begin(), q.nodes.end());
        for (const ContactDef& c : ct_parseContacts(m.deck.lines)) {
            const int block = blockAt.at(static_cast<size_t>(c.startLine));
            if (m.deck.blocks[static_cast<size_t>(block)].empty) continue;                                 // 카드가 없는 블록은 대장이 뜻 없음으로 센다(빈 카드만 있으면 기본값인 접촉이다)
            const Form f = formOf(c.type);
            if (f.kind == Kind::Other) {
                if (c.type == "ADD_WEAR") {
                    std::string odd;
                    if (d.row(static_cast<size_t>(block), 0, &odd)(0) < 0 || !odd.empty()) d.lost(block, odd.empty() ? "면이 닳은 만큼 접촉을 바꾸는 꼴(CID < 0)은 옮기지 않는다" : odd);
                } else d.lost(block, "이 꼴의 접촉은 옮기지 않는다");
                continue;
            }
            if (c.cardLine[2] < 0) { d.lost(block, std::string(kDeckFault) + "접촉의 필수 카드 셋이 다 있지 않다"); continue; }
            std::string bad;
            const int width = cardWidth(m, d.cards[static_cast<size_t>(block)].kwLine);
            auto row = [&](int line) { return Row{cardcut::cut(m.deck.lines[static_cast<size_t>(line)], width).f, &bad}; };
            const Row one = row(c.cardLine[0]), two = row(c.cardLine[1]), three = row(c.cardLine[2]);
            for (const Row* r : {&one, &two, &three}) for (size_t k = 0; k < 8; ++k) (*r)(k);              // 변수가 남은 칸을 먼저 찾는다
            const double birth = two(6), death = two(7);
            if (bad.empty() && birth != 0) bad = "처음부터 켜져 있지 않은 접촉(BT " + real(birth) + ")은 옮기지 않는다";
            if (bad.empty() && death != 0 && death < (plan.end > 0 ? plan.end : 1e19)) bad = plan.end > 0 ? "끝나기 전에 꺼지는 접촉(DT " + real(death) + ")은 옮기지 않는다" : "꺼지는 시각(DT " + real(death) + ")이 있는데 덱의 끝 시각을 몰라 옮기지 않았다";
            if (bad.empty() && f.kind == Kind::Break) {
                if (!c.card4Lines.empty() && c.type.find("AUTOMATIC") == 0) {
                    const int option = row(c.card4Lines[0]).id(0);
                    if (bad.empty() && option == 4) bad = "미끄러지면서 붙어 있는 접착(OPTION 4)은 옮기지 않는다 — 묶으면 미끄럼까지 막힌다";
                }
                if (bad.empty()) tie(f, block, one, two, three, bad);
                if (bad.empty()) d.near(block, "깨지는 접착을 깨지지 않는 묶음으로 냈다 — 깨지는 조건과 깨진 뒤의 접촉을 버렸고, 처음 붙어 있는 절점은 묶음의 거리 규칙으로 골랐다(사용자 결정 2026-12-22)");
            } else if (bad.empty() && f.kind == Kind::Tie) tie(f, block, one, two, three, bad);
            else if (bad.empty()) contact(f, block, one, two, three, !c.optLines.empty(), bad);
            if (!bad.empty()) d.lost(block, bad);
        }
        if (plan.pairs || plan.contacts.empty()) return;
        for (const auto& [i, block] : tieBlock) { (void)i; d.near(block, "묶인 면끼리는 일반 접촉에서 뺐다"); }
        if (plan.contacts.size() > 1) for (const int block : contactBlock) d.near(block, "여러 접촉이 일반 접촉 하나로 모인다 — 겹치는 면은 뒤에 적은 것의 마찰을 쓴다(전체 접촉을 먼저 적었다)");
    }
};

}  // namespace

void planContacts(DeckRefs& d, const LoadTarget& t, const std::unordered_map<int, int>& rigidOf, const std::set<std::pair<int, int>>& gone, LoadPlan& plan) {
    Contacts c{d, t, rigidOf, gone, plan, d.m, {}, {}, {}, {}, {}, {}, {}};
    c.run();
}

std::vector<ApartTie> apartTies(const Model& m, const std::set<int>& pids) {
    Ledger led(m.deck.blocks, commonRules(), {});
    DeckRefs d(m, led);
    LoadPlan plan;
    const LoadTarget t;
    const std::unordered_map<int, int> rigidOf;
    const std::set<std::pair<int, int>> gone;
    Contacts c{d, t, rigidOf, gone, plan, m, {}, {}, {}, {}, {}, {}, {}};
    return c.apart(pids);
}

}  // namespace solver_export
}  // namespace KooRemapper
