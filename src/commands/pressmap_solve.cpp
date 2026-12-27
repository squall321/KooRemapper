// 절점 줄 세우기 · 광선으로 자리 재기 · 층의 차례 · 압력 풀기 · 옮긴 뒤 다시 재기
#include "commands/pressmap_solve.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <functional>
#include <limits>
#include <queue>
#include <stdexcept>
#include <unordered_map>

namespace KooRemapper {
namespace pressmap {

double Law::strainAt(double p) const {
    if (strain.empty()) return p / modulus;
    if (p >= pressure.back()) return strain.back();
    size_t k = 1;
    while (pressure[k] < p) ++k;
    return strain[k - 1] + (strain[k] - strain[k - 1]) * (p - pressure[k - 1]) / (pressure[k] - pressure[k - 1]);
}

double Law::pressureAt(double e) const {
    if (strain.empty()) return e * modulus;
    if (e >= strain.back()) return pressure.back();
    size_t k = 1;
    while (strain[k] < e) ++k;
    return pressure[k - 1] + (pressure[k] - pressure[k - 1]) * (e - strain[k - 1]) / (strain[k] - strain[k - 1]);
}

namespace {
// 표준 쐐기(3 = 4 · 7 = 8 째 절점)만 쐐기의 면 표를 쓴다 — 다른 모서리가 접힌 것은 육면체로 본다
bool plainWedge(const Element& e) { return e.nodeIds[2] == e.nodeIds[3] && e.nodeIds[6] == e.nodeIds[7]; }
const std::vector<topo::Face>& faceTable(const Element& e) { return topo::facesOf(e.type == ElementType::PENTA6 && !plainWedge(e) ? ElementType::HEX8 : e.type); }
}  // namespace

Stats statsOf(std::vector<double> v) {
    Stats s;
    s.n = v.size();
    if (v.empty()) return s;
    std::sort(v.begin(), v.end());
    s.lo = v.front();
    s.hi = v.back();
    s.mid = v.size() % 2 ? v[v.size() / 2] : 0.5 * (v[v.size() / 2 - 1] + v[v.size() / 2]);
    return s;
}

std::vector<std::vector<int>> facesOf(const Element& e) {
    std::vector<std::vector<int>> out;
    for (const auto& f : faceTable(e)) {
        std::vector<int> v;
        for (int k = 0; k < f.n; ++k) {
            const int n = e.nodeIds[static_cast<size_t>(f.v[k])];
            if (n > 0 && std::find(v.begin(), v.end(), n) == v.end()) v.push_back(n);
        }
        if (v.size() >= 3) out.push_back(std::move(v));
    }
    return out;
}

Vector3D faceArea(const std::vector<Vector3D>& p) {
    Vector3D a;
    for (size_t k = 2; k < p.size(); ++k) a += (p[k - 1] - p[0]).cross(p[k] - p[0]) * 0.5;
    return a;
}

namespace {

constexpr double kTol = 1e-9;
constexpr double kEdge = 0.01;      // 면 밖으로 이만큼(면 크기에 견준 비율) 나간 줄도 맞은 것으로 본다 — 가장자리 절점이 상대 면의 모서리에 걸린다
constexpr double kCapCos = 0.3;     // 단단한 면이 줄과 이보다 나란하면 옆면이다

std::string num(double v, const char* f = "%.6g") {
    char b[48];
    std::snprintf(b, sizeof(b), f, v);
    return b;
}
std::string point(const Vector3D& p) { return "(" + num(p.x) + ", " + num(p.y) + ", " + num(p.z) + ")"; }

// 메시를 색인으로 — 절점 1 백만에서 map 을 거듭 찾지 않게
struct Elem { const Element* e; std::array<int, 8> n; };
struct Flat {
    std::vector<int> id;
    std::vector<Vector3D> x;
    std::unordered_map<int, int> at;
    std::vector<Elem> elems;
    explicit Flat(const Mesh& m) {
        id.reserve(m.nodes.size());
        x.reserve(m.nodes.size());
        at.reserve(m.nodes.size());
        for (const auto& [nid, n] : m.nodes) { at.emplace(nid, static_cast<int>(id.size())); id.push_back(nid); x.push_back(n.position); }
        elems.reserve(m.elements.size());
        for (const auto& [eid, e] : m.elements) {
            Elem c{&e, {}};
            for (size_t k = 0; k < 8; ++k) {
                const auto it = e.nodeIds[k] > 0 ? at.find(e.nodeIds[k]) : at.end();
                c.n[k] = it == at.end() ? -1 : it->second;
            }
            elems.push_back(c);
        }
    }
};


// 면 하나의 서로 다른 절점(차례 그대로). 셋이 안 되면 면이 아니다
std::vector<int> corners(const Elem& c, const topo::Face& f) {
    std::vector<int> v;
    for (int k = 0; k < f.n; ++k) {
        const int n = c.n[static_cast<size_t>(f.v[k])];
        if (n >= 0 && std::find(v.begin(), v.end(), n) == v.end()) v.push_back(n);
    }
    return v;
}
std::array<int, 4> keyOf(std::vector<int> v) {
    std::sort(v.begin(), v.end());
    std::array<int, 4> k = {-1, -1, -1, -1};
    std::copy(v.begin(), v.end(), k.begin());
    return k;
}

struct FaceRec {
    int pid;
    std::array<int, 4> key;
    int e, f;
    bool operator<(const FaceRec& o) const { return pid != o.pid ? pid < o.pid : key != o.key ? key < o.key : e < o.e; }
    bool same(const FaceRec& o) const { return pid == o.pid && key == o.key; }
};

// ── 광선 ─────────────────────────────────────────────────────────────────
struct Tri { Vector3D a, u, v; int pid; double half, off; };   // half ≥ 0 — 셸(두께의 반), < 0 — 솔리드의 겉면
struct Hit { double t; int pid; int sign; double out, cosine, half, off; };   // sign +1 들어감 · −1 나옴 · 0 셸
struct Span { int pid; double lo, hi, cosLo, cosHi; double mid() const { return 0.5 * (lo + hi); } };

class Scene {
public:
    void add(const std::vector<int>& v, const std::vector<Vector3D>& x, int pid, double half, double off) {
        for (size_t k = 2; k < v.size(); ++k) {
            const Vector3D &a = x[static_cast<size_t>(v[0])], &b = x[static_cast<size_t>(v[k - 1])], &c = x[static_cast<size_t>(v[k])];
            const Tri t{a, b - a, c - a, pid, half, off};
            if (t.u.cross(t.v).magnitude() > 0) tris_.push_back(t);
        }
    }
    void build() {
        if (tris_.empty()) return;
        std::vector<double> size;
        lo_ = Vector3D(1e300, 1e300, 1e300);
        Vector3D hi(-1e300, -1e300, -1e300);
        std::vector<std::array<Vector3D, 2>> box(tris_.size());
        for (size_t i = 0; i < tris_.size(); ++i) {
            const Tri& t = tris_[i];
            const Vector3D b = t.a + t.u, c = t.a + t.v;
            Vector3D l(std::min({t.a.x, b.x, c.x}), std::min({t.a.y, b.y, c.y}), std::min({t.a.z, b.z, c.z}));
            Vector3D h(std::max({t.a.x, b.x, c.x}), std::max({t.a.y, b.y, c.y}), std::max({t.a.z, b.z, c.z}));
            const double s = (h - l).magnitude(), pad = 1.5 * kEdge * s + 1e-12;
            l = l - Vector3D(pad, pad, pad);
            h = h + Vector3D(pad, pad, pad);
            box[i] = {l, h};
            size.push_back(s);
            lo_ = Vector3D(std::min(lo_.x, l.x), std::min(lo_.y, l.y), std::min(lo_.z, l.z));
            hi = Vector3D(std::max(hi.x, h.x), std::max(hi.y, h.y), std::max(hi.z, h.z));
        }
        std::nth_element(size.begin(), size.begin() + static_cast<std::ptrdiff_t>(size.size() / 2), size.end());
        cell_ = std::max(size[size.size() / 2], (hi - lo_).magnitude() * 1e-5);
        // 큰 면 하나가 작은 칸을 수없이 채우지 않게 칸을 키운다
        for (;; cell_ *= 2) {
            double n = 0;
            for (const auto& b : box) n += cells(b);
            if (n <= 12.0 * static_cast<double>(tris_.size()) + 2e6) break;
        }
        std::vector<std::pair<uint64_t, int>> all;
        for (size_t i = 0; i < tris_.size(); ++i) {
            const auto a = index(box[i][0]), b = index(box[i][1]);
            for (int64_t x = a[0]; x <= b[0]; ++x) for (int64_t y = a[1]; y <= b[1]; ++y) for (int64_t z = a[2]; z <= b[2]; ++z) all.emplace_back(key(x, y, z), static_cast<int>(i));
        }
        std::sort(all.begin(), all.end());
        list_.resize(all.size());
        for (size_t i = 0; i < all.size();) {
            size_t j = i;
            for (; j < all.size() && all[j].first == all[i].first; ++j) list_[j] = all[j].second;
            grid_.emplace(all[i].first, std::make_pair(i, j));
            i = j;
        }
    }
    // p + t·d, |t| ≤ reach 의 줄이 파트마다 지나는 구간
    void cast(const Vector3D& p, const Vector3D& d, double reach, std::vector<Span>& out) const {
        out.clear();
        if (tris_.empty()) return;
        std::vector<int> cand;
        const Vector3D s = p - d * reach;
        auto c = index(s);
        const double q[3] = {s.x - lo_.x, s.y - lo_.y, s.z - lo_.z}, dir[3] = {d.x, d.y, d.z};
        double next[3], step[3];
        for (int k = 0; k < 3; ++k) {
            step[k] = dir[k] != 0 ? cell_ / std::fabs(dir[k]) : std::numeric_limits<double>::infinity();
            next[k] = dir[k] == 0 ? std::numeric_limits<double>::infinity()
                                  : ((static_cast<double>(c[static_cast<size_t>(k)]) + (dir[k] > 0 ? 1 : 0)) * cell_ - q[k]) / dir[k];
        }
        for (double t = 0; t <= 2 * reach;) {
            const auto it = grid_.find(key(c[0], c[1], c[2]));
            if (it != grid_.end()) cand.insert(cand.end(), list_.begin() + static_cast<std::ptrdiff_t>(it->second.first), list_.begin() + static_cast<std::ptrdiff_t>(it->second.second));
            const int k = next[0] <= next[1] ? (next[0] <= next[2] ? 0 : 2) : (next[1] <= next[2] ? 1 : 2);
            t = next[k];
            next[k] += step[k];
            c[static_cast<size_t>(k)] += dir[k] > 0 ? 1 : -1;
        }
        std::sort(cand.begin(), cand.end());
        cand.erase(std::unique(cand.begin(), cand.end()), cand.end());
        std::vector<Hit> hits;
        for (int i : cand) {
            const Tri& f = tris_[static_cast<size_t>(i)];
            const Vector3D h = d.cross(f.v), n = f.u.cross(f.v);
            const double det = f.u.dot(h), cosine = det / n.magnitude();   // det = −d·n — 들어가면 양수
            if (std::fabs(cosine) < 1e-6) continue;
            const Vector3D w = p - f.a, r = w.cross(f.u);
            const double a = w.dot(h) / det, b = d.dot(r) / det, off = std::max(0.0, -std::min({a, b, 1 - a - b}));
            if (off > kEdge) continue;
            const double t = f.v.dot(r) / det;
            if (std::fabs(t) > reach) continue;
            hits.push_back({t, f.pid, f.half >= 0 ? 0 : det > 0 ? 1 : -1, off < 1e-9 ? 0.0 : off, std::fabs(cosine), f.half, -f.off * (det > 0 ? 1 : -1)});
        }
        std::sort(hits.begin(), hits.end(), [](const Hit& a, const Hit& b) { return a.pid != b.pid ? a.pid < b.pid : a.t < b.t; });
        for (size_t i = 0; i < hits.size();) {
            size_t j = i;
            while (j < hits.size() && hits[j].pid == hits[i].pid) ++j;
            if (hits[i].sign == 0) shells(hits, i, j, out); else solids(hits, i, j, reach, out);
            i = j;
        }
    }

private:
    std::vector<Tri> tris_;
    std::vector<int> list_;
    std::unordered_map<uint64_t, std::pair<size_t, size_t>> grid_;
    Vector3D lo_;
    double cell_ = 1;

    std::array<int64_t, 3> index(const Vector3D& p) const {
        return {static_cast<int64_t>(std::floor((p.x - lo_.x) / cell_)), static_cast<int64_t>(std::floor((p.y - lo_.y) / cell_)), static_cast<int64_t>(std::floor((p.z - lo_.z) / cell_))};
    }
    double cells(const std::array<Vector3D, 2>& b) const {
        const auto a = index(b[0]), c = index(b[1]);
        return static_cast<double>(c[0] - a[0] + 1) * static_cast<double>(c[1] - a[1] + 1) * static_cast<double>(c[2] - a[2] + 1);
    }
    static uint64_t key(int64_t x, int64_t y, int64_t z) {
        const auto part = [](int64_t v) { return static_cast<uint64_t>(v + (1 << 20)) & 0x1FFFFF; };
        return part(x) << 42 | part(y) << 21 | part(z);
    }
    // 셸 — 한 두께 안에 모인 교점은 같은 판을 이웃 면마다 맞은 것이다
    static void shells(const std::vector<Hit>& h, size_t i, size_t j, std::vector<Span>& out) {
        while (i < j) {
            size_t k = i, best = i;
            for (; k < j && h[k].t - h[i].t <= std::max(h[i].half / h[i].cosine, kTol); ++k) if (h[k].out < h[best].out) best = k;
            const double m = h[best].t + h[best].off / h[best].cosine, w = h[best].half / h[best].cosine;
            out.push_back({h[best].pid, m - w, m + w, h[best].cosine, h[best].cosine});
            i = k;
        }
    }
    // 솔리드 — 같은 쪽 교점이 이어지면(모서리를 나눠 쓰는 두 면 · 면 밖으로 조금 나간 교점) 면 안에 든 것 하나만 남긴다
    static void solids(const std::vector<Hit>& h, size_t i, size_t j, double reach, std::vector<Span>& out) {
        bool in = false;
        Span s{h[i].pid, -reach, reach, 1, 1};
        while (i < j) {
            size_t k = i, best = i;
            for (; k < j && h[k].sign == h[i].sign; ++k)
                if (h[k].out < h[best].out || (h[k].out == h[best].out && h[i].sign < 0)) best = k;
            if (h[i].sign > 0) { s.lo = h[best].t; s.cosLo = h[best].cosine; in = true; }
            else {
                s.hi = h[best].t;
                s.cosHi = h[best].cosine;
                if (s.hi - s.lo > kTol) out.push_back(s);
                s = {h[i].pid, -reach, reach, 1, 1};
                in = false;
            }
            i = k;
        }
        if (in) { s.hi = reach; s.cosHi = 1; out.push_back(s); }
    }
};

// 상자에 걸치는 요소의 겉면으로 장면을 짓는다
Scene sceneOf(const Problem& pr, const Flat& f, const std::vector<Vector3D>& x, const Vector3D& lo, const Vector3D& hi) {
    Scene s;
    std::vector<FaceRec> recs;
    for (size_t i = 0; i < f.elems.size(); ++i) {
        const Elem& c = f.elems[i];
        Vector3D l(1e300, 1e300, 1e300), h(-1e300, -1e300, -1e300);
        for (int n : c.n) {
            if (n < 0) continue;
            const Vector3D& p = x[static_cast<size_t>(n)];
            l = Vector3D(std::min(l.x, p.x), std::min(l.y, p.y), std::min(l.z, p.z));
            h = Vector3D(std::max(h.x, p.x), std::max(h.y, p.y), std::max(h.z, p.z));
        }
        if (l.x > hi.x || l.y > hi.y || l.z > hi.z || h.x < lo.x || h.y < lo.y || h.z < lo.z) continue;
        if (c.e->type == ElementType::QUAD4) {
            const auto it = pr.shells.find(c.e->partId);
            s.add(corners(c, topo::facesOf(ElementType::QUAD4)[0]), x, c.e->partId, it == pr.shells.end() ? 0 : it->second.half, it == pr.shells.end() ? 0 : it->second.offset);
            continue;
        }
        const auto& F = faceTable(*c.e);
        for (size_t k = 0; k < F.size(); ++k) {
            const auto v = corners(c, F[k]);
            if (v.size() >= 3) recs.push_back({c.e->partId, keyOf(v), static_cast<int>(i), static_cast<int>(k)});
        }
    }
    std::sort(recs.begin(), recs.end());
    for (size_t i = 0; i < recs.size();) {
        size_t j = i + 1;
        while (j < recs.size() && recs[j].same(recs[i])) ++j;
        if (j == i + 1) {
            const Elem& c = f.elems[static_cast<size_t>(recs[i].e)];
            s.add(corners(c, faceTable(*c.e)[static_cast<size_t>(recs[i].f)]), x, recs[i].pid, -1, 0);
        }
        i = j;
    }
    s.build();
    return s;
}

// ── 두께 방향 절점 줄 ────────────────────────────────────────────────────
struct Fail { std::string code, message; int exit = 4; };

// 마주 보는 면의 짝과 그 사이의 모서리(아래 면의 칸 → 위 면의 칸)
struct Axis { int bottom, top; std::vector<std::pair<int, int>> up; };
const std::vector<Axis>& axesOf(const Element& e) {
    static const std::vector<Axis> hex = {{0, 1, {{0, 1}, {3, 2}, {4, 5}, {7, 6}}}, {2, 3, {{0, 3}, {1, 2}, {5, 6}, {4, 7}}}, {4, 5, {{0, 4}, {1, 5}, {2, 6}, {3, 7}}}};
    static const std::vector<Axis> wedge = {{0, 1, {{0, 4}, {1, 5}, {2, 6}}}};
    return e.type == ElementType::PENTA6 ? wedge : hex;
}

void columnsOf(const Problem& pr, const Flat& f, size_t layer, const Vector3D* normal, std::vector<Station>& out) {
    const int pid = pr.layers[layer].pid;
    const std::string who = "파트 " + std::to_string(pid);
    std::vector<int> L;
    for (size_t i = 0; i < f.elems.size(); ++i) if (f.elems[i].e->partId == pid) L.push_back(static_cast<int>(i));
    const auto centre = [&](int e, int face) {
        const Elem& c = f.elems[static_cast<size_t>(e)];
        const auto v = corners(c, faceTable(*c.e)[static_cast<size_t>(face)]);
        Vector3D m;
        for (int n : v) m += f.x[static_cast<size_t>(n)];
        return m / static_cast<double>(v.size());
    };
    const auto noColumn = [&](const std::string& why) {
        return Fail{"no_columns", who + " 에 두께 방향 절점 줄이 서지 않는다 — " + why + ". 자리에 normal: [nx, ny, nz] 를 적거나 두께 방향으로 쌓은 육면체 · 쐐기 메시로 바꾼다"};
    };

    bool swept = true;
    for (int e : L) {
        const Element& el = *f.elems[static_cast<size_t>(e)].e;
        if (el.type == ElementType::PENTA6) { swept = swept && plainWedge(el); continue; }
        std::set<int> u(f.elems[static_cast<size_t>(e)].n.begin(), f.elems[static_cast<size_t>(e)].n.end());
        swept = swept && el.type == ElementType::HEX8 && u.size() == 8;
    }
    if (!swept) {
        if (!normal) throw noColumn("사면체이거나 겹친 절점의 요소가 있다");
        std::set<int> nodes;
        for (int e : L) for (int n : f.elems[static_cast<size_t>(e)].n) if (n >= 0) nodes.insert(n);
        for (int n : nodes) {   // 절점마다 한 줄 — 층의 두 면은 광선으로 잰다
            Station s;
            s.layer = layer;
            s.nodes = {n};
            s.at = {0.0};
            s.base = f.x[static_cast<size_t>(n)];
            s.dir = s.normal = *normal;
            out.push_back(std::move(s));
        }
        return;
    }

    // 이웃 — (요소, 면) 의 짝
    std::vector<FaceRec> recs;
    for (size_t i = 0; i < L.size(); ++i) {
        const Elem& c = f.elems[static_cast<size_t>(L[i])];
        const auto& F = faceTable(*c.e);
        for (size_t k = 0; k < F.size(); ++k) recs.push_back({0, keyOf(corners(c, F[k])), static_cast<int>(i), static_cast<int>(k)});
    }
    std::sort(recs.begin(), recs.end());
    std::vector<std::array<std::pair<int, int>, 6>> nbr(L.size());
    for (auto& a : nbr) a.fill({-1, -1});
    for (size_t i = 0; i + 1 < recs.size(); ++i) {
        if (!recs[i].same(recs[i + 1])) continue;
        if (i + 2 < recs.size() && recs[i].same(recs[i + 2])) throw noColumn("면 하나를 요소 셋이 나눠 쓴다");
        nbr[static_cast<size_t>(recs[i].e)][static_cast<size_t>(recs[i].f)] = {recs[i + 1].e, recs[i + 1].f};
        nbr[static_cast<size_t>(recs[i + 1].e)][static_cast<size_t>(recs[i + 1].f)] = {recs[i].e, recs[i].f};
    }
    const auto element = [&](int i) -> const Element& { return *f.elems[static_cast<size_t>(L[static_cast<size_t>(i)])].e; };
    const auto axisOfFace = [&](int i, int face) {   // 그 면을 끝으로 갖는 축(없으면 −1 — 쐐기의 옆면)
        const auto& A = axesOf(element(i));
        for (size_t a = 0; a < A.size(); ++a) if (A[a].bottom == face || A[a].top == face) return static_cast<int>(a);
        return -1;
    };

    // 축마다 파트를 가로지르는 길이 — 얇은 층에서는 두께 방향이 가장 짧다
    constexpr double kInf = 1e300;
    std::vector<std::array<double, 3>> across(L.size());
    for (auto& a : across) a.fill(-1);
    for (size_t i = 0; i < L.size(); ++i)
        for (size_t a = 0; a < axesOf(element(static_cast<int>(i))).size(); ++a) {
            if (across[i][a] >= 0) continue;
            std::vector<std::pair<int, int>> chain = {{static_cast<int>(i), static_cast<int>(a)}};
            double len = (centre(L[i], axesOf(element(static_cast<int>(i)))[a].top) - centre(L[i], axesOf(element(static_cast<int>(i)))[a].bottom)).magnitude();
            for (int side = 0; side < 2 && len < kInf; ++side) {
                int e = static_cast<int>(i), face = side ? axesOf(element(e))[a].bottom : axesOf(element(e))[a].top;
                for (;;) {
                    const auto [e2, f2] = nbr[static_cast<size_t>(e)][static_cast<size_t>(face)];
                    if (e2 < 0) break;
                    const int a2 = axisOfFace(e2, f2);
                    if (a2 < 0 || (e2 == static_cast<int>(i) && a2 == static_cast<int>(a))) { len = kInf; break; }   // 쐐기 옆면에 막혔거나 고리다
                    const Axis& A = axesOf(element(e2))[static_cast<size_t>(a2)];
                    len += (centre(L[static_cast<size_t>(e2)], A.top) - centre(L[static_cast<size_t>(e2)], A.bottom)).magnitude();
                    chain.emplace_back(e2, a2);
                    e = e2;
                    face = f2 == A.bottom ? A.top : A.bottom;
                }
            }
            for (const auto& [e, b] : chain) across[static_cast<size_t>(e)][static_cast<size_t>(b)] = len;
        }

    // 요소마다 두께 축과 어느 면이 아래인지 — 가장 뚜렷한 요소에서 시작해 이웃으로 옮겨 간다
    std::vector<int> axis(L.size(), -1);
    std::vector<char> flip(L.size(), 0);   // 1 이면 축의 top 쪽이 아래
    if (normal) {
        for (size_t i = 0; i < L.size(); ++i) {
            double best = 0;
            const auto& A = axesOf(element(static_cast<int>(i)));
            for (size_t a = 0; a < A.size(); ++a) {
                const double c = (centre(L[i], A[a].top) - centre(L[i], A[a].bottom)).normalized().dot(*normal);
                if (std::fabs(c) > std::fabs(best)) { best = c; axis[i] = static_cast<int>(a); flip[i] = c < 0; }
            }
            if (std::fabs(best) < 0.5) throw Fail{"thickness_direction", who + " 의 요소 " + std::to_string(element(static_cast<int>(i)).id) + " 에 normal 쪽으로 선 모서리가 없다(60 도 넘게 벌어졌다)"};
        }
    } else {
        std::vector<std::pair<double, int>> clear;
        for (size_t i = 0; i < L.size(); ++i) {
            auto a = across[i];
            for (double& v : a) if (v < 0) v = kInf;
            const bool wedge = element(static_cast<int>(i)).type == ElementType::PENTA6;
            std::sort(a.begin(), a.end());
            clear.emplace_back(a[0] >= kInf ? 0 : wedge ? 1.0 : a[1] / a[0], static_cast<int>(i));
        }
        std::sort(clear.begin(), clear.end(), [](const auto& a, const auto& b) { return a.first != b.first ? a.first > b.first : a.second < b.second; });
        for (const auto& [ratio, seed] : clear) {
            if (axis[static_cast<size_t>(seed)] >= 0) continue;
            const bool wedge = element(seed).type == ElementType::PENTA6;
            if (!wedge && ratio < 1.2)
                throw Fail{"thickness_direction", who + " 의 두께 방향을 정하지 못했다 — 요소 " + std::to_string(element(seed).id) + " 자리에서 두 방향의 폭이 비슷하다. 자리에 normal: [nx, ny, nz] 를 적는다"};
            const auto& a = across[static_cast<size_t>(seed)];
            int best = 0;
            for (int k = 1; k < static_cast<int>(axesOf(element(seed)).size()); ++k) if (a[static_cast<size_t>(k)] < a[static_cast<size_t>(best)]) best = k;
            axis[static_cast<size_t>(seed)] = best;
            std::vector<int> stack = {seed};
            while (!stack.empty()) {
                const int i = stack.back();
                stack.pop_back();
                const Axis& A = axesOf(element(i))[static_cast<size_t>(axis[static_cast<size_t>(i)])];
                const int bottom = flip[static_cast<size_t>(i)] ? A.top : A.bottom, top = flip[static_cast<size_t>(i)] ? A.bottom : A.top;
                const Elem& c = f.elems[static_cast<size_t>(L[static_cast<size_t>(i)])];
                const auto under = corners(c, faceTable(*c.e)[static_cast<size_t>(bottom)]);
                for (int face = 0; face < static_cast<int>(faceTable(*c.e).size()); ++face) {
                    const auto [e2, f2] = nbr[static_cast<size_t>(i)][static_cast<size_t>(face)];
                    if (e2 < 0) continue;
                    const Elem& c2 = f.elems[static_cast<size_t>(L[static_cast<size_t>(e2)])];
                    int want = -1;
                    char turned = 0;
                    if (face == bottom || face == top) {
                        want = axisOfFace(e2, f2);
                        if (want >= 0) turned = (axesOf(*c2.e)[static_cast<size_t>(want)].top == f2) == (face == top);
                    } else {   // 옆면 — 나눠 쓰는 면에서 아래쪽 절점이 같아야 한다
                        const auto shared = corners(c, faceTable(*c.e)[static_cast<size_t>(face)]);
                        std::set<int> low;
                        for (int n : shared) if (std::find(under.begin(), under.end(), n) != under.end()) low.insert(n);
                        const auto& A2 = axesOf(*c2.e);
                        for (size_t a2 = 0; a2 < A2.size() && want < 0; ++a2)
                            for (char t = 0; t < 2; ++t) {
                                const auto cap = corners(c2, faceTable(*c2.e)[static_cast<size_t>(t ? A2[a2].top : A2[a2].bottom)]);
                                std::set<int> on;
                                for (int n : cap) if (std::find(shared.begin(), shared.end(), n) != shared.end()) on.insert(n);
                                if (on == low) { want = static_cast<int>(a2); turned = t; }
                            }
                    }
                    if (want < 0) throw noColumn("요소 " + std::to_string(element(i).id) + " 옆의 " + std::to_string(element(e2).id) + " 에서 두께 방향이 끊긴다");
                    if (axis[static_cast<size_t>(e2)] < 0) {
                        axis[static_cast<size_t>(e2)] = want;
                        flip[static_cast<size_t>(e2)] = turned;
                        stack.push_back(e2);
                    } else if (axis[static_cast<size_t>(e2)] != want || flip[static_cast<size_t>(e2)] != turned)
                        throw noColumn("요소 " + std::to_string(element(e2).id) + " 에서 두께 방향이 엇갈린다");
                }
            }
        }
    }

    // 절점 줄 — 요소의 세로 모서리를 잇는다. 겉면의 법선은 두 끝에 모은다
    std::map<int, int> up;
    std::set<int> hasDown;
    std::map<int, Vector3D> rise;   // 아래 · 위 겉면의 법선(아래 → 위) 합
    for (size_t i = 0; i < L.size(); ++i) {
        const Elem& c = f.elems[static_cast<size_t>(L[i])];
        const Axis& A = axesOf(*c.e)[static_cast<size_t>(axis[i])];
        for (const auto& [b, t] : A.up) {
            int lo = c.n[static_cast<size_t>(b)], hi = c.n[static_cast<size_t>(t)];
            if (flip[i]) std::swap(lo, hi);
            const auto [it, fresh] = up.emplace(lo, hi);
            if (!fresh && it->second != hi) throw noColumn("절점 " + std::to_string(f.id[static_cast<size_t>(lo)]) + " 에서 줄이 갈라진다");
            hasDown.insert(hi);
        }
        for (int side = 0; side < 2; ++side) {
            const int face = side ? A.top : A.bottom;
            if (nbr[i][static_cast<size_t>(face)].first >= 0) continue;
            const auto v = corners(c, faceTable(*c.e)[static_cast<size_t>(face)]);
            std::vector<Vector3D> p;
            for (int n : v) p.push_back(f.x[static_cast<size_t>(n)]);
            const Vector3D a = faceArea(p) * ((side == 1) != (flip[i] != 0) ? 1.0 : -1.0);
            for (int n : v) rise[n] += a;
        }
    }
    for (const auto& [first, second] : up) {
        if (hasDown.count(first)) continue;
        Station s;
        s.layer = layer;
        s.nodes = {first};
        for (int n = second;;) {
            s.nodes.push_back(n);
            const auto it = up.find(n);
            if (it == up.end()) break;
            n = it->second;
        }
        const Vector3D b = f.x[static_cast<size_t>(s.nodes.front())], t = f.x[static_cast<size_t>(s.nodes.back())];
        s.hi = (t - b).magnitude();
        if (s.hi <= kTol) throw noColumn("절점 " + std::to_string(f.id[static_cast<size_t>(first)]) + " 의 줄 길이가 0 이다");
        s.base = b;
        s.dir = (t - b) / s.hi;
        for (int n : s.nodes) s.at.push_back((f.x[static_cast<size_t>(n)] - b).dot(s.dir));
        if (normal) s.normal = *normal;
        else {
            const auto a = rise.find(s.nodes.front()), z = rise.find(s.nodes.back());
            Vector3D n;
            if (a != rise.end()) n += a->second.normalized();
            if (z != rise.end()) n += z->second.normalized();
            s.normal = n.magnitude() > 0.1 ? n.normalized() : s.dir;
        }
        s.cosine = std::fabs(s.normal.dot(s.dir));
        out.push_back(std::move(s));
    }
}

// 셸로 된 얇은 층 — 절점 하나가 한 줄이고 이웃 요소의 법선을 고른 것이 방향이다
void shellStations(const Problem& pr, const Flat& f, size_t layer, const Vector3D* normal, std::vector<Station>& out) {
    const int pid = pr.layers[layer].pid;
    const auto it = pr.shells.find(pid);
    const ShellInfo info = it == pr.shells.end() ? ShellInfo() : it->second;
    std::map<int, Vector3D> sum;
    for (const auto& c : f.elems) {
        if (c.e->partId != pid) continue;
        const auto v = corners(c, topo::facesOf(ElementType::QUAD4)[0]);
        std::vector<Vector3D> p;
        for (int n : v) p.push_back(f.x[static_cast<size_t>(n)]);
        const Vector3D a = faceArea(p);
        for (int n : v) {
            const double same = sum[n].dot(a) < 0 ? -1.0 : 1.0;   // 감김이 섞인 셸
            sum[n] += a * same;
        }
    }
    for (const auto& [n, a] : sum) {
        Station s;
        s.layer = layer;
        s.nodes = {n};
        s.at = {0.0};
        s.base = f.x[static_cast<size_t>(n)];
        s.dir = normal ? *normal : a.normalized();
        s.normal = s.dir;
        const double off = info.offset * (a.dot(s.dir) < 0 ? -1.0 : 1.0);
        s.lo = off - info.half;
        s.hi = off + info.half;
        out.push_back(std::move(s));
    }
}

void turn(Station& s) {   // 위아래를 바꾼다 — 거리는 새 아래에서 다시 잰다
    const double k = s.nodes.size() > 1 ? s.hi : 0.0;
    s.base += s.dir * k;
    s.dir = -s.dir;
    s.normal = -s.normal;
    std::reverse(s.nodes.begin(), s.nodes.end());
    std::reverse(s.at.begin(), s.at.end());
    for (double& a : s.at) a = k - a;
    const double lo = k - s.hi;
    s.hi = k - s.lo;
    s.lo = lo;
}

// ── 자리 하나에 쌓인 층 ──────────────────────────────────────────────────
struct Row { size_t layer; double lo, hi; };
struct Stack {
    int seat = -1;
    bool two = false, ragged = false;
    double floor = 0, ceiling = 0;   // 아래 단단한 면 · 위 단단한 면
    std::vector<Row> rows;           // 이 줄의 층(아직 차례 없음 · columns 면 아래 → 위)
    std::vector<int> strangers;      // 자리 안의 적지 않은 파트
    int beyond = 0;                  // 단단한 파트를 넘어가 있어 이 자리의 것인지 모르는 층(파트 번호)
};

// side — 가운데가 c 의 아래(−1) · 위(+1)인 것만. 0 이면 가리지 않는다
const Span* nearest(const std::vector<Span>& spans, const std::set<int>& pids, double c, int side = 0) {
    const Span* best = nullptr;
    double d = 0;
    for (const auto& s : spans) {
        if (!pids.count(s.pid) || (side && (s.mid() < c) != (side < 0))) continue;
        const double e = std::max({0.0, s.lo - c, c - s.hi}) + 1e-6 * std::min(std::fabs(s.lo - c), std::fabs(s.hi - c));
        if (!best || e < d) { best = &s; d = e; }
    }
    return best;
}

bool wraps(const Seat& s) { return std::any_of(s.below.begin(), s.below.end(), [&](int p) { return s.above.count(p) > 0; }); }   // 아래와 위가 같은 파트
bool holds(const Seat& s, size_t layer) { return s.order.empty() || std::find(s.order.begin(), s.order.end(), layer) != s.order.end(); }

// 덱에서 — 줄이 지나는 구간들 가운데 이 층을 사이에 둔 단단한 면 둘과 그 사이의 층들
void stackFromDeck(const Problem& pr, const Scene& scene, double reach, Station& s, Stack& k) {
    std::vector<Span> spans;
    scene.cast(s.base, s.dir, reach, spans);
    const int pid = pr.layers[s.layer].pid;
    if (s.nodes.size() == 1 && !pr.layers[s.layer].shell) {   // 절점마다의 줄 — 제 층의 두 면을 광선에서
        const Span* own = nearest(spans, {pid}, 0.0);
        if (!own || own->lo > kTol + kEdge * reach || own->hi < -kTol - kEdge * reach) { k.ragged = true; return; }
        s.lo = own->lo;
        s.hi = own->hi;
    }
    for (size_t q = 0; q < pr.seats.size(); ++q) {
        const Seat& seat = pr.seats[q];
        if (!holds(seat, s.layer)) continue;
        const bool wrapped = wraps(seat);
        const Span *b = nullptr, *a = nullptr;
        const auto pick = [&] {
            const double c = 0.5 * (s.lo + s.hi);
            b = nearest(spans, seat.below, c, wrapped ? -1 : 0);
            a = nearest(spans, seat.above, c, wrapped ? 1 : 0);
            return b && a;
        };
        if (!pick()) continue;
        if (a->mid() < b->mid()) {
            if (seat.hasNormal) continue;   // 사람이 준 위아래와 반대다
            turn(s);
            scene.cast(s.base, s.dir, reach, spans);
            if (!pick()) continue;
        }
        if (b->cosHi < kCapCos || a->cosLo < kCapCos) continue;   // 옆면에 걸렸다
        // 차례를 적지 않았으면 단단한 파트를 넘어가 있는 층은 어느 자리의 것인지 모른다
        const auto past = [&, a = a, b = b](double lo, double hi) { return !seat.orderGiven && (lo >= a->hi - kTol || hi <= b->lo + kTol); };
        if (past(s.lo, s.hi)) continue;
        if (k.seat >= 0) { k.two = true; return; }
        k.seat = static_cast<int>(q);
        k.floor = b->hi;
        k.ceiling = a->lo;
        // 겹쳐 그린 층은 단단한 파트 속까지 나가 있다 — 자리와 제 층에서 시작해 닿아 있는 층을 이어 간다
        const double mid = 0.5 * (s.lo + s.hi);
        double lo = std::min(s.lo, k.floor), hi = std::max(s.hi, k.ceiling);
        std::vector<char> in(pr.layers.size(), 0);
        in[s.layer] = 1;
        k.rows.push_back({s.layer, s.lo, s.hi});
        for (bool grew = true; grew;) {
            grew = false;
            for (size_t j = 0; j < pr.layers.size(); ++j) {
                if (in[j]) continue;
                // 다른 자리의 order 에 적힌 층은 자리 한가운데에 있을 때만 센다. 어디에도 안 적힌 층은 센 뒤 차례를 물어 거절한다
                const bool mine = holds(seat, j) || std::none_of(pr.seats.begin(), pr.seats.end(), [&](const Seat& o) { return holds(o, j); });
                const Span* best = nullptr;
                bool out = false;
                for (const auto& t : spans) {
                    if (t.pid != pr.layers[j].pid) continue;
                    const bool far = past(t.lo, t.hi);
                    const double slack = (far ? 0.25 : 1.0) * (t.hi - t.lo);
                    if (mine ? t.lo > hi + slack || t.hi < lo - slack : t.mid() < k.floor || t.mid() > k.ceiling) continue;
                    if (!best || std::fabs(t.mid() - mid) < std::fabs(best->mid() - mid)) { best = &t; out = far; }
                }
                if (!best) continue;
                in[j] = 1;
                if (out) { k.beyond = pr.layers[j].pid; continue; }
                k.rows.push_back({j, best->lo, best->hi});
                lo = std::min(lo, best->lo);
                hi = std::max(hi, best->hi);
                grew = true;
            }
        }
        for (const auto& t : spans) {
            const bool known = seat.below.count(t.pid) || seat.above.count(t.pid) || std::any_of(pr.layers.begin(), pr.layers.end(), [&](const Layer& y) { return y.pid == t.pid; });
            if (!known && std::min(t.hi, k.ceiling) - std::max(t.lo, k.floor) > 0.01 * std::max(k.ceiling - k.floor, 0.0) + 1e-6) k.strangers.push_back(t.pid);
        }
    }
}

// 설치 정보에서 — 같은 층을 지나는 가장 가까운 자리. 거리는 제 층의 가운데에 맞춘다(곡면에서 옆으로 비켜난 만큼 어긋나지 않게)
class ColumnFinder {
public:
    explicit ColumnFinder(const Problem& pr) : pr_(pr), cell_(std::max(1.5 * pr.columnGrid, 1e-9)) {
        for (size_t c = 0; c < pr.columns.size(); ++c)
            for (size_t r = 0; r < pr.columns[c].rows.size(); ++r) {
                const auto& row = pr.columns[c].rows[r];
                const Vector3D x = pr.columns[c].p + pr.columns[c].n * (0.5 * (row.lo + row.hi));
                for (int pid : row.pids) grid_[pid][key(x)].push_back({static_cast<int>(c), static_cast<int>(r), x});
            }
    }
    // 찾으면 (자리, 줄) · 없으면 (−1, −1)
    std::pair<int, int> find(const Station& s, int pid) const {
        const auto g = grid_.find(pid);
        if (g == grid_.end()) return {-1, -1};
        const Vector3D x = s.base + s.dir * (0.5 * (s.lo + s.hi));
        const double reach = cell_ + (s.hi - s.lo);
        const int span = static_cast<int>(std::ceil(reach / cell_));
        std::pair<int, int> best(-1, -1);
        double dist = cell_ * (1 + 1e-9);
        const auto k = cell(x);
        for (int i = -span; i <= span; ++i) for (int j = -span; j <= span; ++j) for (int l = -span; l <= span; ++l) {
            const auto it = g->second.find({k[0] + i, k[1] + j, k[2] + l});
            if (it == g->second.end()) continue;
            for (const auto& q : it->second) {
                const Vector3D& n = pr_.columns[static_cast<size_t>(q.column)].n;
                const Vector3D d = q.x - x;
                const double along = d.dot(n), side = (d - n * along).magnitude();
                if (std::fabs(along) > reach || std::fabs(n.dot(s.dir)) < kCapCos) continue;
                if (side < dist) { dist = side; best = {q.column, q.row}; }
            }
        }
        return best;
    }

private:
    struct Point { int column, row; Vector3D x; };
    const Problem& pr_;
    double cell_;
    std::map<int, std::map<std::array<int, 3>, std::vector<Point>>> grid_;
    std::array<int, 3> cell(const Vector3D& p) const { return {static_cast<int>(std::floor(p.x / cell_)), static_cast<int>(std::floor(p.y / cell_)), static_cast<int>(std::floor(p.z / cell_))}; }
    std::array<int, 3> key(const Vector3D& p) const { return cell(p); }
};

// 위아래를 뒤집은 자리
Column upsideDown(const Column& c) {
    Column x{c.p, -c.n, {c.rows.rbegin(), c.rows.rend()}};
    for (auto& r : x.rows) r = {std::move(r.pids), std::move(r.part), -r.hi, -r.lo};
    return x;
}

void stackFromColumn(const Problem& pr, const ColumnFinder& finder, Station& s, Stack& k, std::string& unknown) {
    const auto found = finder.find(s, pr.layers[s.layer].pid);
    if (found.first < 0) return;
    const Column& given = pr.columns[static_cast<size_t>(found.first)];
    Column over;
    const auto hit = [](const std::set<int>& a, const std::set<int>& b) { return std::any_of(a.begin(), a.end(), [&](int v) { return b.count(v) > 0; }); };
    for (size_t q = 0; q < pr.seats.size(); ++q) {
        const Seat& seat = pr.seats[q];
        if (!holds(seat, s.layer)) continue;
        // 묶음의 아래는 StepForge 가 고른 기준 면이라 사람이 적은 아래와 다를 수 있다 — 그대로 안 맞으면 뒤집어 본다
        for (const bool flip : {false, true}) {
            if (flip && over.rows.empty()) over = upsideDown(given);
            const Column& c = flip ? over : given;
            const auto& rows = c.rows;
            const int ri = flip ? static_cast<int>(rows.size()) - 1 - found.second : found.second;
            int b = ri, a = ri;
            while (b >= 0 && !hit(rows[static_cast<size_t>(b)].pids, seat.below)) --b;
            while (a < static_cast<int>(rows.size()) && !hit(rows[static_cast<size_t>(a)].pids, seat.above)) ++a;
            if (b < 0 || a >= static_cast<int>(rows.size())) continue;
            const bool against = c.n.dot(s.dir) < 0;
            if (against && seat.hasNormal) continue;   // 사람이 준 위아래와 반대다
            if (k.seat >= 0) { k.two = true; return; }
            if (against) turn(s);
            const double scale = 1.0 / c.n.dot(s.dir);   // 법선으로 잰 거리를 줄의 거리로
            const double shift = 0.5 * (s.lo + s.hi) - 0.5 * (rows[static_cast<size_t>(ri)].lo + rows[static_cast<size_t>(ri)].hi) * scale;
            k.seat = static_cast<int>(q);
            k.floor = rows[static_cast<size_t>(b)].hi * scale + shift;
            k.ceiling = rows[static_cast<size_t>(a)].lo * scale + shift;
            for (int r = b + 1; r < a; ++r) {
                const auto& row = rows[static_cast<size_t>(r)];
                bool listed = false;
                for (size_t j = 0; j < pr.layers.size() && !listed; ++j) {
                    if (r == ri ? j != s.layer : !row.pids.count(pr.layers[j].pid)) continue;
                    k.rows.push_back({j, row.lo * scale + shift, row.hi * scale + shift});
                    listed = true;
                }
                if (!listed) unknown = row.part;
            }
            break;
        }
    }
}

// ── 층의 차례 ────────────────────────────────────────────────────────────
struct Votes { size_t strict = 0, middle = 0, buried = 0; };   // strict — 겹치지 않고 앞에 있다 · middle — 겹쳤지만 가운데가 앞이다 · buried — 두 쪽 다 안에 들었다

void settleOrder(Problem& pr, const std::vector<Stack>& stacks, std::vector<SeatResult>& res, const std::function<void(const std::string&, int, const std::string&)>& refuse) {
    for (size_t q = 0; q < pr.seats.size(); ++q) {
        Seat& seat = pr.seats[q];
        std::map<std::pair<size_t, size_t>, Votes> v;
        std::set<size_t> present;
        for (const auto& k : stacks) {
            if (k.seat != static_cast<int>(q)) continue;
            for (size_t i = 0; i < k.rows.size(); ++i) {
                present.insert(k.rows[i].layer);
                for (size_t j = i + 1; j < k.rows.size(); ++j) {
                    Row a = k.rows[i], b = k.rows[j];
                    if (pr.fromColumns) { ++v[{a.layer, b.layer}].strict; continue; }   // 자리의 줄 차례가 곧 층의 차례다
                    if (a.lo + a.hi > b.lo + b.hi) std::swap(a, b);
                    const double tol = 1e-6 + 1e-3 * std::min(a.hi - a.lo, b.hi - b.lo);
                    Votes& w = v[{a.layer, b.layer}];
                    if (a.hi <= b.lo + tol) ++w.strict;
                    else if ((a.lo > b.lo + tol && a.hi < b.hi - tol) || (b.lo > a.lo + tol && b.hi < a.hi - tol) || b.lo + b.hi - a.lo - a.hi < 2 * tol) ++w.buried;
                    else ++w.middle;
                }
            }
        }
        res[q].orderFrom = seat.orderGiven ? "given" : pr.fromColumns ? "setinstall" : "deck";
        const auto name = [&](size_t k) { return std::to_string(pr.layers[k].pid); };
        if (seat.orderGiven) {
            for (size_t i = 0; i < seat.order.size(); ++i)
                for (size_t j = i + 1; j < seat.order.size(); ++j) {
                    const size_t with = v[{seat.order[i], seat.order[j]}].strict, against = v[{seat.order[j], seat.order[i]}].strict;
                    if (against > 0.01 * static_cast<double>(with + against))
                        refuse("order_conflict", 4, "자리 " + seat.name + " 의 order 는 파트 " + name(seat.order[i]) + " 를 " + name(seat.order[j]) + " 아래에 두는데, 겹치지 않은 줄 " + std::to_string(against) + " 개에서는 거꾸로다");
                }
            continue;
        }
        std::map<size_t, std::set<size_t>> under;   // 층 → 그 아래에 있는 층
        bool ok = true;
        for (size_t a : present)
            for (size_t b : present) {
                if (a >= b) continue;
                const Votes x = v[{a, b}], y = v[{b, a}];
                const size_t f = x.strict + x.middle, g = y.strict + y.middle, buried = x.buried + y.buried;
                if (f + g == 0) {
                    if (buried) { refuse("order_unknown", 4, "자리 " + seat.name + " 의 파트 " + name(a) + " 와 " + name(b) + " 는 하나가 다른 하나에 완전히 묻혀 있어 차례를 정할 수 없다 — order 를 적는다"); ok = false; }
                    continue;
                }
                if (std::min(f, g) > 0.01 * static_cast<double>(f + g)) {
                    refuse("order_unknown", 4, "자리 " + seat.name + " 의 파트 " + name(a) + " 와 " + name(b) + " 는 줄마다 차례가 다르다(" + std::to_string(f) + " · " + std::to_string(g) + ") — order 를 적는다");
                    ok = false;
                    continue;
                }
                if (f > g) under[b].insert(a); else under[a].insert(b);
            }
        if (!ok) continue;
        std::vector<size_t> order;
        while (order.size() < present.size()) {
            bool moved = false;
            for (size_t k : present) {
                if (std::find(order.begin(), order.end(), k) != order.end()) continue;
                const auto& u = under[k];
                if (!std::all_of(u.begin(), u.end(), [&](size_t b) { return std::find(order.begin(), order.end(), b) != order.end(); })) continue;
                order.push_back(k);
                moved = true;
                break;
            }
            if (!moved) { refuse("order_unknown", 4, "자리 " + seat.name + " 의 층 차례가 고리를 이룬다 — order 를 적는다"); break; }
        }
        seat.order = order;
    }
}

}  // namespace

double scaledJacobian(const Mesh& mesh, const Element& e, const std::map<int, Vector3D>& moved) {
    const auto x = [&](int k) {
        const int n = e.nodeIds[static_cast<size_t>(k)];
        const auto it = moved.find(n);
        if (it != moved.end()) return it->second;
        const Node* nd = mesh.getNode(n);
        return nd ? nd->position : Vector3D();
    };
    static const int hex[8][4] = {{0, 1, 3, 4}, {1, 2, 0, 5}, {2, 3, 1, 6}, {3, 0, 2, 7}, {4, 7, 5, 0}, {5, 4, 6, 1}, {6, 5, 7, 2}, {7, 6, 4, 3}};
    static const int wedge[6][4] = {{0, 1, 2, 4}, {1, 2, 0, 5}, {2, 0, 1, 6}, {4, 6, 5, 0}, {5, 4, 6, 1}, {6, 5, 4, 2}};
    static const int tet[4][4] = {{0, 1, 2, 3}, {1, 2, 0, 3}, {2, 0, 1, 3}, {3, 1, 0, 2}};
    const bool isTet = e.type == ElementType::TET4 || e.type == ElementType::TET10, isWedge = e.type == ElementType::PENTA6;
    const int (*corner)[4] = isTet ? tet : isWedge ? wedge : hex;
    const double ideal = isTet ? std::sqrt(2.0) : isWedge ? 2.0 / std::sqrt(3.0) : 1.0;   // 고른 꼴에서 1 이 되게
    double worst = 1;
    for (int k = 0; k < (isTet ? 4 : isWedge ? 6 : 8); ++k) {
        const Vector3D o = x(corner[k][0]), a = x(corner[k][1]) - o, b = x(corner[k][2]) - o, c = x(corner[k][3]) - o;
        const double len = a.magnitude() * b.magnitude() * c.magnitude();
        worst = std::min(worst, len > 0 ? ideal * a.cross(b).dot(c) / len : 0.0);
    }
    return worst;
}

static Result solveOn(Problem& pr, const Flat& f) {
    Result r;
    r.seats.resize(pr.seats.size());
    const auto refuse = [&](const std::string& code, int exit, const std::string& message) {
        for (auto& f : r.refusals) if (f.code == code) { ++f.count; return; }
        r.refusals.push_back({code, message, 1, exit});
    };

    // 뒤집힌 요소는 겉면의 안팎이 거꾸로라 자리 높이를 잴 수 없다
    std::set<int> mine;
    for (const auto& y : pr.layers) mine.insert(y.pid);
    for (const auto& s : pr.seats) { mine.insert(s.below.begin(), s.below.end()); mine.insert(s.above.begin(), s.above.end()); }
    size_t inverted = 0;
    int firstInverted = 0;
    for (const auto& c : f.elems) {
        if (c.e->type == ElementType::QUAD4 || !mine.count(c.e->partId)) continue;
        const Vector3D o = f.x[static_cast<size_t>(c.n[0])];
        double volume = 0;
        for (const auto& face : faceTable(*c.e)) {
            std::vector<Vector3D> p;
            for (int nd : corners(c, face)) p.push_back(f.x[static_cast<size_t>(nd)] - o);
            if (p.size() >= 3) volume += faceArea(p).dot(p[0] + p[1] + p[2]);
        }
        if (volume < 0 && inverted++ == 0) firstInverted = c.e->id;
    }
    if (inverted) {
        r.refusals.push_back({"inverted", "뒤집힌 솔리드 요소(부피가 음수)가 " + std::to_string(inverted) + " 개 있다 — 첫 요소 " + std::to_string(firstInverted) + ". 절점 차례를 바로잡은 덱으로 돌린다", inverted, 4});
        return r;
    }

    // ── 1. 절점 줄 ─────────────────────────────────────────────────────────
    for (size_t j = 0; j < pr.layers.size(); ++j) {
        const Vector3D* normal = nullptr;
        for (const auto& s : pr.seats) if (holds(s, j) && s.hasNormal && !normal) normal = &s.normal;
        try {
            if (pr.layers[j].shell) shellStations(pr, f, j, normal, r.stations);
            else columnsOf(pr, f, j, normal, r.stations);
        } catch (const Fail& e) { refuse(e.code, e.exit, e.message); }
    }
    if (!r.refusals.empty()) return r;

    // 찾아볼 거리 — 층 두께의 합의 세 배. 그보다 먼 단단한 면은 이 자리의 것이 아니다
    double sum = 0;
    for (size_t j = 0; j < pr.layers.size(); ++j) {
        std::vector<double> t;
        for (const auto& s : r.stations) if (s.layer == j && s.hi > s.lo) t.push_back(s.hi - s.lo);
        if (t.empty()) {   // 절점마다 한 줄인 층 — 그 방향의 폭
            double lo = 1e300, hi = -1e300;
            for (const auto& s : r.stations) if (s.layer == j) { lo = std::min(lo, s.base.dot(s.dir)); hi = std::max(hi, s.base.dot(s.dir)); }
            t.push_back(std::max(hi - lo, 0.0));
        }
        sum += std::max(statsOf(t).hi, pr.layers[j].freeThickness);
    }
    const double reach = 3 * sum + 1e-6;
    Vector3D lo(1e300, 1e300, 1e300), hi(-1e300, -1e300, -1e300);
    for (const auto& s : r.stations)
        for (int n : s.nodes) {
            const Vector3D& p = f.x[static_cast<size_t>(n)];
            lo = Vector3D(std::min(lo.x, p.x), std::min(lo.y, p.y), std::min(lo.z, p.z));
            hi = Vector3D(std::max(hi.x, p.x), std::max(hi.y, p.y), std::max(hi.z, p.z));
        }
    lo = lo - Vector3D(reach, reach, reach);
    hi = hi + Vector3D(reach, reach, reach);

    // ── 2. 줄마다 쌓인 층 ──────────────────────────────────────────────────
    const Scene scene = sceneOf(pr, f, f.x, lo, hi);
    std::vector<Stack> stacks(r.stations.size());
    std::vector<std::string> unknown(r.stations.size());
    std::vector<double> gapOf(r.stations.size(), std::nan(""));   // 견줄 자리 높이의 차이
    const ColumnFinder finder(pr);
    const auto n = static_cast<std::ptrdiff_t>(r.stations.size());
#pragma omp parallel for schedule(dynamic, 256)
    for (std::ptrdiff_t i = 0; i < n; ++i) {
        const size_t k = static_cast<size_t>(i);
        Station& s = r.stations[k];
        stackFromDeck(pr, scene, reach, s, stacks[k]);
        if (pr.columns.empty()) continue;
        Station t = s;
        Stack c;
        stackFromColumn(pr, finder, t, c, unknown[k]);
        if (!stacks[k].ragged && stacks[k].seat >= 0 && stacks[k].seat == c.seat) gapOf[k] = std::fabs((stacks[k].ceiling - stacks[k].floor) - (c.ceiling - c.floor)) * s.cosine;
        if (!pr.fromColumns) { unknown[k].clear(); continue; }
        c.ragged = stacks[k].ragged;
        s = t;
        stacks[k] = std::move(c);
    }
    size_t ragged = 0;
    for (size_t k = 0; k < stacks.size(); ++k) {
        const Station& s = r.stations[k];
        const std::string at = " — 첫 자리 " + point(s.base) + "(파트 " + std::to_string(pr.layers[s.layer].pid) + ")";
        if (stacks[k].ragged) ++ragged;
        if (stacks[k].beyond) refuse("order_unknown", 4, "층 " + std::to_string(stacks[k].beyond) + " 가 단단한 파트를 넘어가 그려져 있어 어느 자리의 것인지 모른다 — 자리마다 order 를 적는다" + at);
        if (stacks[k].two) refuse("two_seats", 4, "한 절점 줄이 자리 둘에 든다 — 자리마다 order 에 그 자리의 층만 적는다" + at);
        if (!unknown[k].empty()) refuse("unknown_layer", 4, "설치 정보의 자리에 layers 에 없는 층이 있다 — " + unknown[k] + at);
        for (int p : stacks[k].strangers) ++r.unlisted[p];
        if (stacks[k].seat >= 0 && !std::isnan(gapOf[k])) ++r.seats[static_cast<size_t>(stacks[k].seat)].compared;
    }
    for (size_t q = 0; q < pr.seats.size(); ++q) {
        std::vector<double> d;
        for (size_t k = 0; k < stacks.size(); ++k) if (stacks[k].seat == static_cast<int>(q) && !std::isnan(gapOf[k])) d.push_back(gapOf[k]);
        r.seats[q].difference = statsOf(d);
    }
    if (ragged) r.warnings.push_back("제 층의 두 면을 찾지 못한 절점 " + std::to_string(ragged) + " 개는 움직이지 않았다");
    if (std::none_of(stacks.begin(), stacks.end(), [](const Stack& k) { return k.seat >= 0; }) && r.refusals.empty())
        refuse("no_target", 3, "두 단단한 파트 사이에 든 층이 하나도 없다 — hard 의 아래 · 위와 layers 를 확인한다(찾아본 거리 " + num(reach) + " mm)" +
                                   (pr.fromColumns ? ". 설치 정보의 자리가 이 덱의 층 곁에 없다" : ". 두께 방향을 잘못 잡았으면 normal 을 적는다"));
    if (!r.refusals.empty()) return r;
    settleOrder(pr, stacks, r.seats, refuse);
    if (!r.refusals.empty()) return r;

    // ── 3. 압력을 풀고 새 자리를 정한다 ────────────────────────────────────
    std::vector<Vector3D> shift(f.x.size());
    std::vector<int> times(f.x.size(), 0);
    double disagree = 0, offBalance = 0;
    std::vector<std::vector<double>> hs(pr.seats.size()), cs(pr.seats.size()), ps(pr.seats.size());
    struct Worst { size_t n = 0; double v = 0; Vector3D at; int pid = 0; };
    std::map<std::string, Worst> bad;
    const auto mark = [&](const std::string& code, double v, const Station& s, int pid) {
        Worst& w = bad[code];
        if (w.n++ == 0 || v > w.v) { w.v = v; w.at = s.base; w.pid = pid; }
    };
    const auto place = [&](Station& s, double newLo, double newHi) {
        s.newLo = newLo;
        s.newHi = newHi;
        const double t = s.hi - s.lo;
        for (size_t k = 0; k < s.nodes.size(); ++k) {
            const size_t nd = static_cast<size_t>(s.nodes[k]);
            const double u = t > 0 ? (s.at[k] - s.lo) / t : 0.5;
            const Vector3D d = s.dir * (newLo + u * (newHi - newLo) - s.at[k]);
            if (times[nd]) disagree = std::max(disagree, (d - shift[nd] / times[nd]).magnitude());
            shift[nd] += d;
            ++times[nd];
        }
    };
    for (size_t i = 0; i < r.stations.size(); ++i) {
        Station& s = r.stations[i];
        Stack& k = stacks[i];
        const Layer& mine = pr.layers[s.layer];
        if (k.seat < 0) continue;
        const Seat& seat = pr.seats[static_cast<size_t>(k.seat)];
        SeatResult& out = r.seats[static_cast<size_t>(k.seat)];
        s.seat = k.seat;
        const double height = k.ceiling - k.floor;
        s.height = height * s.cosine;
        if (height <= kTol) { mark("hard_overlap", -height * s.cosine, s, 0); continue; }
        std::vector<Row> rows;
        for (size_t j : seat.order) for (const auto& w : k.rows) if (w.layer == j) rows.push_back(w);
        if (rows.size() != k.rows.size()) {
            for (const auto& w : k.rows) if (std::find(seat.order.begin(), seat.order.end(), w.layer) == seat.order.end()) mark("order_missing", 0, s, pr.layers[w.layer].pid);
            continue;
        }
        double total = 0, end = std::numeric_limits<double>::infinity();
        std::vector<double> t(rows.size());
        size_t own = 0, weakest = 0;
        bool soft = false;
        for (size_t j = 0; j < rows.size(); ++j) {
            const Layer& y = pr.layers[rows[j].layer];
            t[j] = pr.installed && !y.thin ? y.freeThickness / s.cosine : rows[j].hi - rows[j].lo;
            total += t[j];
            if (rows[j].layer == s.layer) own = j;
            if (y.thin) continue;
            soft = true;
            if (y.law.endPressure() < end) { end = y.law.endPressure(); weakest = j; }
        }
        s.freeT = t[own] * s.cosine;
        s.newT = s.freeT;
        const double need = total - height;
        hs[static_cast<size_t>(k.seat)].push_back(s.height);
        if (need <= kTol) {   // 틈 — 누르지 않는다. 겹쳐 그려진 층만 두께 그대로 밀어 자리를 잡는다
            s.state = State::Gap;
            s.press = need * s.cosine;
            ++out.gap;
            cs[static_cast<size_t>(k.seat)].push_back(s.press);
            if (pr.installed) continue;
            std::vector<double> z(rows.size());
            double at = k.floor;
            for (size_t j = 0; j < rows.size(); ++j) { z[j] = std::max(rows[j].lo, at); at = z[j] + t[j]; }
            at = k.ceiling;
            for (size_t j = rows.size(); j-- > 0;) { z[j] = std::min(z[j], at - t[j]); at = z[j]; }
            place(s, z[own], z[own] + t[own]);
            continue;
        }
        const double close = need + pr.extraGap / s.cosine;
        s.press = close * s.cosine;
        cs[static_cast<size_t>(k.seat)].push_back(s.press);
        if (!soft) { mark("no_soft", s.press, s, 0); continue; }
        const auto closing = [&](double p) {
            double c = 0;
            for (size_t j = 0; j < rows.size(); ++j) if (!pr.layers[rows[j].layer].thin) c += t[j] * pr.layers[rows[j].layer].law.strainAt(p);
            return c;
        };
        if (closing(end) < close) {
            const Layer& y = pr.layers[rows[weakest].layer];
            mark(y.law.strain.empty() ? "thickness_ratio" : "curve_end", s.press, s, y.pid);
            continue;
        }
        // 압축량은 압력의 꺾은선이다 — 꺾이는 압력 사이를 찾아 그 안에서 곧게 푼다
        std::vector<double> knots = {0.0, end};
        for (const auto& w : rows) for (double p : pr.layers[w.layer].thin ? std::vector<double>() : pr.layers[w.layer].law.pressure) if (p < end) knots.push_back(p);
        std::sort(knots.begin(), knots.end());
        size_t a = 0, b = knots.size() - 1;
        while (b - a > 1) { const size_t m = (a + b) / 2; (closing(knots[m]) < close ? a : b) = m; }
        const double ca = closing(knots[a]), cb = closing(knots[b]);
        const double p = cb > ca ? knots[a] + (knots[b] - knots[a]) * (close - ca) / (cb - ca) : knots[b];
        s.state = State::Pressed;
        s.pressure = p;
        s.strain = mine.thin ? 0 : mine.law.strainAt(p);
        s.newT = s.freeT * (1 - s.strain);
        ++out.pressed;
        ps[static_cast<size_t>(k.seat)].push_back(p);
        if (p > pr.limits.maxPressure) mark("pressure_limit", p, s, mine.pid);
        double z = k.floor, zLo = 0, zHi = 0;
        for (size_t j = 0; j < rows.size(); ++j) {
            const Layer& y = pr.layers[rows[j].layer];
            const double e = y.thin ? 0 : y.law.strainAt(p), w = t[j] * (1 - e);
            if (1 - e < pr.limits.minThicknessRatio) mark("thickness_ratio", e, s, y.pid);
            if (j == own) { zLo = z; zHi = z + w; }
            z += w;
        }
        if (!pr.installed) { place(s, zLo, zHi); continue; }
        // 그려진 것이 설치 형상 — 제 가운데를 두고 자유 두께로 부풀린다
        offBalance = std::max(offBalance, std::fabs((zHi - zLo) - (s.hi - s.lo)) * s.cosine);
        const double mid = 0.5 * (s.lo + s.hi);
        if (mine.thin) place(s, s.lo, s.hi);
        else place(s, mid - 0.5 * t[own], mid + 0.5 * t[own]);
    }
    for (size_t q = 0; q < pr.seats.size(); ++q) {
        r.seats[q].height = statsOf(hs[q]);
        r.seats[q].press = statsOf(cs[q]);
        r.seats[q].pressure = statsOf(ps[q]);
    }
    for (const auto& s : r.stations) if (s.state == State::Uncovered && s.seat < 0) for (size_t q = 0; q < pr.seats.size(); ++q) if (holds(pr.seats[q], s.layer)) ++r.seats[q].uncovered;
    for (const auto& [code, w] : bad) {
        const std::string at = "줄 " + std::to_string(w.n) + " 개, 가장 심한 자리 " + point(w.at);
        std::string m;
        if (code == "hard_overlap") m = "단단한 파트끼리 겹쳐 층이 들어갈 자리가 없다 — 겹침 " + num(w.v) + " mm, " + at;
        else if (code == "order_missing") m = "자리 안에 order 에 없는 층이 있다 — 파트 " + std::to_string(w.pid) + ", " + at;
        else if (code == "no_soft") m = "눌릴 층이 없는데 두께의 합이 자리보다 크다 — " + num(w.v) + " mm, " + at;
        else if (code == "curve_end") m = "압축 곡선의 끝을 넘는다 — 파트 " + std::to_string(w.pid) + ", 눌러야 할 양 " + num(w.v) + " mm, " + at + ". 곡선을 늘려 읽지 않는다";
        else if (code == "pressure_limit") m = "압력이 상한을 넘는다 — " + num(w.v) + " > " + num(pr.limits.maxPressure) + " MPa, " + at;
        else m = "눌린 두께가 자유 두께의 " + num(100 * pr.limits.minThicknessRatio) + " % 에 못 미친다 — 파트 " + std::to_string(w.pid) + ", " + at;
        r.refusals.push_back({code == "order_missing" ? "order_unknown" : code, m, w.n, 4});
    }
    if (!r.refusals.empty()) return r;
    if (disagree > 1e-3) r.warnings.push_back("두 층이 나눠 쓰는 절점의 새 자리가 층마다 최대 " + num(disagree) + " mm 다르다 — 가운데 값을 썼다");
    if (pr.installed && offBalance > 1e-3)
        r.warnings.push_back("그려진 두께가 고른 압력의 두께와 최대 " + num(offBalance) + " mm 다르다 — 자유 메시를 다시 눌러도 그린 덱과 그만큼 어긋난다");

    // ── 4. 덮이지 않은 곁 — 가장 가까운 눌린 줄의 움직임을 줄여 가며 잇는다 ─
    std::vector<int> owner(f.x.size(), -1);
    for (size_t i = 0; i < r.stations.size(); ++i) for (int nd : r.stations[i].nodes) owner[static_cast<size_t>(nd)] = static_cast<int>(i);
    std::set<int> layerPids;
    for (const auto& y : pr.layers) layerPids.insert(y.pid);
    if (pr.blend > 0) {
        std::map<int, std::vector<std::pair<int, double>>> near;
        for (const auto& c : f.elems) {
            if (!layerPids.count(c.e->partId)) continue;
            for (const auto& [a, b] : topo::edgesOf(c.e->type)) {
                const int u = c.n[static_cast<size_t>(a)], v = c.n[static_cast<size_t>(b)];
                if (u < 0 || v < 0 || u == v || owner[static_cast<size_t>(u)] == owner[static_cast<size_t>(v)]) continue;
                const double d = (f.x[static_cast<size_t>(u)] - f.x[static_cast<size_t>(v)]).magnitude();
                near[owner[static_cast<size_t>(u)]].emplace_back(owner[static_cast<size_t>(v)], d);
                near[owner[static_cast<size_t>(v)]].emplace_back(owner[static_cast<size_t>(u)], d);
            }
        }
        std::map<int, std::pair<double, int>> best;   // 줄 → (거리, 본뜰 줄)
        std::priority_queue<std::pair<double, std::pair<int, int>>, std::vector<std::pair<double, std::pair<int, int>>>, std::greater<>> go;
        for (size_t i = 0; i < r.stations.size(); ++i)
            if (r.stations[i].state != State::Uncovered && near.count(static_cast<int>(i))) go.push({0.0, {static_cast<int>(i), static_cast<int>(i)}});
        while (!go.empty()) {
            const auto [d, at] = go.top();
            go.pop();
            if (d >= pr.blend || !best.emplace(at.first, std::make_pair(d, at.second)).second) continue;
            for (const auto& [v, w] : near[at.first])
                if (r.stations[static_cast<size_t>(v)].state == State::Uncovered && !best.count(v)) go.push({d + w, {v, at.second}});
        }
        for (const auto& [i, from] : best) {
            Station& s = r.stations[static_cast<size_t>(i)];
            const Station& o = r.stations[static_cast<size_t>(from.second)];
            if (s.state != State::Uncovered || o.state != State::Pressed || o.layer != s.layer) continue;
            const double u = from.first / pr.blend, w = 1 - u * u * (3 - 2 * u);
            if (s.dir.dot(o.dir) < 0) turn(s);
            const Layer& y = pr.layers[s.layer];
            s.state = State::Blended;
            s.freeT = (s.hi - s.lo) * s.cosine;
            s.strain = o.strain * w;
            s.pressure = y.thin ? 0 : y.law.pressureAt(s.strain);
            s.newT = s.freeT * (1 - s.strain);
            place(s, s.lo + (o.newLo - o.lo) * w, s.hi + (o.newHi - o.hi) * w);
        }
    }
    for (size_t k = 0; k < f.x.size(); ++k)
        if (times[k]) {
            const Vector3D d = shift[k] / times[k];
            if (d.magnitude() > 1e-11) r.moved[f.id[k]] = f.x[k] + d;
        }

    // ── 5. 옮긴 절점을 다른 파트가 쓰나 · 요소가 뒤틀렸나 ──────────────────
    size_t sharedElems = 0;
    std::string firstShared;
    for (const auto& c : f.elems) {
        if (layerPids.count(c.e->partId)) continue;
        bool uses = false;
        pr.mesh->forEachElementNode(*c.e, [&](int nid) { uses = uses || r.moved.count(nid) > 0; });
        if (uses && sharedElems++ == 0) firstShared = "파트 " + std::to_string(c.e->partId) + " 의 요소 " + std::to_string(c.e->id);
    }
    if (sharedElems)
        r.refusals.push_back({"shared_node", "옮길 절점을 층이 아닌 요소와 나눠 쓴다 — " + firstShared + " 등 " + std::to_string(sharedElems) + " 개. 그 요소까지 끌려간다. 절점을 떼거나(disconnect) 그 파트를 layers 에 적는다", sharedElems, 4});
    if (!pr.installed) {
        size_t bent = 0, was = 0;
        for (const auto& c : f.elems) {
            if (!layerPids.count(c.e->partId) || c.e->type == ElementType::QUAD4) continue;
            bool uses = false;
            for (int nid : c.e->nodeIds) uses = uses || r.moved.count(nid) > 0;
            if (!uses) continue;
            const double after = scaledJacobian(*pr.mesh, *c.e, r.moved);
            if (after < r.minJacobian) { r.minJacobian = after; r.minJacobianElement = c.e->id; }
            if (after >= pr.limits.minJacobian) continue;
            (after < scaledJacobian(*pr.mesh, *c.e, {}) - 1e-6 ? bent : was)++;
        }
        if (bent) r.refusals.push_back({"jacobian", "눌러서 요소가 뒤틀렸다 — 스케일드 야코비안이 " + num(pr.limits.minJacobian) + " 아래로 내려간 요소 " + std::to_string(bent) + " 개(가장 낮은 요소 " + std::to_string(r.minJacobianElement) + " · " + num(r.minJacobian) + ")", bent, 4});
        if (was) r.warnings.push_back("처음부터 야코비안이 " + num(pr.limits.minJacobian) + " 아래인 요소 " + std::to_string(was) + " 개 — 눌러서 나빠진 것은 아니다");
    }
    if (!r.refusals.empty() || pr.installed) return r;

    // ── 6. 옮긴 뒤 겹침을 다시 잰다 ────────────────────────────────────────
    std::vector<Vector3D> x = f.x;
    for (const auto& [nid, p] : r.moved) x[static_cast<size_t>(f.at.at(nid))] = p;
    const Scene after = sceneOf(pr, f, x, lo, hi);
    std::vector<double> left(r.stations.size(), 0);
#pragma omp parallel for schedule(dynamic, 256)
    for (std::ptrdiff_t i = 0; i < n; ++i) {
        const Station& s = r.stations[static_cast<size_t>(i)];
        if (s.state != State::Pressed && s.state != State::Gap) continue;
        const Seat& seat = pr.seats[static_cast<size_t>(s.seat)];
        std::vector<Span> spans;
        after.cast(s.base, s.dir, reach, spans);
        const double mid = 0.5 * (s.newLo + s.newHi);
        const bool wrapped = wraps(seat);
        const Span *b = nearest(spans, seat.below, mid, wrapped ? -1 : 0), *a = nearest(spans, seat.above, mid, wrapped ? 1 : 0);
        const double floor = b ? b->hi : -reach, ceiling = a ? a->lo : reach;
        double at = floor, most = 0;
        for (size_t j : seat.order) {
            double u = s.newLo, v = s.newHi;
            if (j != s.layer) {
                const Span* best = nullptr;
                for (const auto& t : spans)
                    if (t.pid == pr.layers[j].pid && t.mid() > floor && t.mid() < ceiling && (!best || std::fabs(t.mid() - mid) < std::fabs(best->mid() - mid))) best = &t;
                if (!best) continue;
                u = best->lo;
                v = best->hi;
            }
            most = std::max(most, at - u);
            at = v;
        }
        left[static_cast<size_t>(i)] = std::max(most, at - ceiling) * s.cosine;
    }
    for (double v : left) { r.residualOverlap = std::max(r.residualOverlap, v); if (v > 1e-3) ++r.residualCount; }
    return r;
}

Result solve(Problem& pr) {
    const Flat f(*pr.mesh);
    Result r = solveOn(pr, f);
    for (auto& s : r.stations) for (int& n : s.nodes) n = f.id[static_cast<size_t>(n)];   // 셈은 색인으로 했다 — 덱의 절점 번호로
    return r;
}

}  // namespace pressmap
}  // namespace KooRemapper
