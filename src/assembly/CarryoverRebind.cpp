// 이월 적용의 자리 셈 — geometric 재결속(겉면 투영 · 요소 안 거리 · 격자 색인)과 follow 이웃 관문의 모서리 사면체 몫(CarryoverRebind.h)
#include "assembly/CarryoverRebind.h"

#include "core/Mesh.h"
#include "util/MidNodeOrder.h"   // 10 절점 사면체의 중간절점 차례

#include <algorithm>
#include <cmath>
#include <limits>
#include <map>
#include <set>

namespace KooRemapper {
namespace rebind {
namespace {

// 점에서 삼각형까지 가장 가까운 점(Ericson, Real-Time Collision Detection 5.1.5)
Vector3D closestOnTriangle(const Vector3D& p, const Vector3D& a, const Vector3D& b, const Vector3D& c) {
    const Vector3D ab = b - a, ac = c - a, ap = p - a;
    const double d1 = ab.dot(ap), d2 = ac.dot(ap);
    if (d1 <= 0 && d2 <= 0) return a;
    const Vector3D bp = p - b;
    const double d3 = ab.dot(bp), d4 = ac.dot(bp);
    if (d3 >= 0 && d4 <= d3) return b;
    const double vc = d1 * d4 - d3 * d2;
    if (vc <= 0 && d1 >= 0 && d3 <= 0) {
        const double v = d1 / (d1 - d3);
        return a + ab * v;
    }
    const Vector3D cp = p - c;
    const double d5 = ab.dot(cp), d6 = ac.dot(cp);
    if (d6 >= 0 && d5 <= d6) return c;
    const double vb = d5 * d2 - d1 * d6;
    if (vb <= 0 && d2 >= 0 && d6 <= 0) {
        const double w = d2 / (d2 - d6);
        return a + ac * w;
    }
    const double va = d3 * d6 - d5 * d4;
    if (va <= 0 && (d4 - d3) >= 0 && (d5 - d6) >= 0) {
        const double w = (d4 - d3) / ((d4 - d3) + (d5 - d6));
        return b + (c - b) * w;
    }
    const double den = va + vb + vc;
    if (!(std::fabs(den) > 0)) {   // 넓이 0 인 삼각형 — 세 모서리 가운데 가장 가까운 점
        Vector3D best = a;
        double bd = (p - a).magnitudeSquared();
        for (const auto& [u, w] : {std::make_pair(a, b), std::make_pair(b, c), std::make_pair(c, a)}) {
            const Vector3D uw = w - u;
            const double L = uw.magnitudeSquared();
            const double t = L > 0 ? std::clamp((p - u).dot(uw) / L, 0.0, 1.0) : 0.0;
            const Vector3D q = u + uw * t;
            const double d = (p - q).magnitudeSquared();
            if (d < bd) { bd = d; best = q; }
        }
        return best;
    }
    const double v = vb / den, w = vc / den;
    return a + ab * v + ac * w;
}

double signedVolume(const Vector3D& a, const Vector3D& b, const Vector3D& c, const Vector3D& d) {
    return (b - a).dot((c - a).cross(d - a));
}

// 점이 사면체 안(경계 포함 · 부피에 비례한 여유)인가 — 부피 0 인 사면체는 아니다
bool insideTet(const Vector3D& q, const Vector3D& a, const Vector3D& b, const Vector3D& c, const Vector3D& d) {
    const double V = signedVolume(a, b, c, d);
    if (!(std::fabs(V) > 0)) return false;
    const double eps = 1e-12 * std::fabs(V);
    const double s = V > 0 ? 1.0 : -1.0;
    return s * signedVolume(q, b, c, d) >= -eps && s * signedVolume(a, q, c, d) >= -eps && s * signedVolume(a, b, q, d) >= -eps &&
           s * signedVolume(a, b, c, q) >= -eps;
}

// 꼴마다 안 판정에 쓰는 사면체(고유 꼭짓점 차례) — 육면체는 대각선 0-6 둘레 여섯 · 쐐기 셋 · 피라미드 둘
const std::vector<std::array<int, 4>>& tetsOf(Form f) {
    static const std::vector<std::array<int, 4>> tet = {{0, 1, 2, 3}};
    static const std::vector<std::array<int, 4>> pyr = {{0, 1, 2, 4}, {0, 2, 3, 4}};
    static const std::vector<std::array<int, 4>> wedge = {{0, 1, 2, 3}, {1, 2, 3, 4}, {2, 3, 4, 5}};
    static const std::vector<std::array<int, 4>> hex = {{0, 1, 2, 6}, {0, 2, 3, 6}, {0, 3, 7, 6}, {0, 7, 4, 6}, {0, 4, 5, 6}, {0, 5, 1, 6}};
    static const std::vector<std::array<int, 4>> none = {};
    switch (f) {
        case Form::Tet: return tet;
        case Form::Pyramid: return pyr;
        case Form::Wedge: return wedge;
        case Form::Hex: return hex;
        case Form::Unknown: return none;
    }
    return none;
}

}  // namespace

Vector3D centroid(const Face& f) {
    Vector3D s;
    for (int i = 0; i < f.n; ++i) s += f.p[static_cast<size_t>(i)];
    return f.n > 0 ? s / f.n : s;
}

Vector3D normal(const Face& f) {
    Vector3D n;
    if (f.n == 3) n = (f.p[1] - f.p[0]).cross(f.p[2] - f.p[0]);
    else if (f.n == 4) n = (f.p[2] - f.p[0]).cross(f.p[3] - f.p[1]);
    const double m = n.magnitude();
    return m > 0 ? n / m : Vector3D();
}

double distance(const Vector3D& q, const Face& f) {
    if (f.n < 3) return std::numeric_limits<double>::infinity();
    double d = (q - closestOnTriangle(q, f.p[0], f.p[1], f.p[2])).magnitude();
    if (f.n == 4) d = std::min(d, (q - closestOnTriangle(q, f.p[0], f.p[2], f.p[3])).magnitude());
    return d;
}

double distanceToSegment(const Vector3D& q, const Vector3D& a, const Vector3D& b) {
    const Vector3D ab = b - a;
    const double L = ab.magnitudeSquared();
    const double t = L > 0 ? std::clamp((q - a).dot(ab) / L, 0.0, 1.0) : 0.0;
    return (q - (a + ab * t)).magnitude();
}

namespace {
// 접힌 쐐기(정규 꼴 밖 열한 꼴)를 정규 꼴로 — 육면체 여섯 면(바깥 감김)의 고리에서 이어진 같은 절점을 지우고(셋 미만은 버림), 고리가 닫힌
// 다면체(모서리마다 면 둘 · 고리 안에 떨어진 같은 절점 없음)이고 삼각 둘 · 사각 셋이면 앞 삼각(바깥 감김을 뒤집어 법선이 맞은편 삼각 쪽)과
// 옆 모서리로 이은 짝으로 다시 놓는다. 못 하면 false(n 은 그대로)
bool normalizeWedge(std::array<long long, 8>& n) {
    static const int kHexFaces[6][4] = {{0, 4, 7, 3}, {1, 2, 6, 5}, {0, 1, 5, 4}, {3, 7, 6, 2}, {0, 3, 2, 1}, {4, 5, 6, 7}};
    std::vector<std::vector<long long>> rings;
    for (const auto& f : kHexFaces) {
        std::vector<long long> r;
        for (int k : f)
            if (r.empty() || r.back() != n[static_cast<size_t>(k)]) r.push_back(n[static_cast<size_t>(k)]);
        while (r.size() > 1 && r.front() == r.back()) r.pop_back();
        if (r.size() < 3) continue;
        for (size_t a = 0; a < r.size(); ++a)
            for (size_t b = a + 1; b < r.size(); ++b)
                if (r[a] == r[b]) return false;   // 고리 안에 떨어진 같은 절점 — 면이 꼬였다
        rings.push_back(r);
    }
    std::map<std::pair<long long, long long>, int> edges;
    for (const auto& r : rings)
        for (size_t k = 0; k < r.size(); ++k) ++edges[{std::min(r[k], r[(k + 1) % r.size()]), std::max(r[k], r[(k + 1) % r.size()])}];
    for (const auto& kv : edges)
        if (kv.second != 2) return false;   // 닫힌 다면체가 아니다
    std::vector<const std::vector<long long>*> tri, quad;
    for (const auto& r : rings) (r.size() == 3 ? tri : quad).push_back(&r);
    if (tri.size() != 2 || quad.size() != 3) return false;
    const auto& t1 = *tri[0];
    const auto& t2 = *tri[1];
    const std::array<long long, 3> a = {t1[0], t1[2], t1[1]};   // 바깥 감김을 뒤집는다 — 법선이 맞은편 삼각 쪽
    std::array<long long, 3> b{};
    for (size_t k = 0; k < 3; ++k) {
        int found = 0;
        for (long long w : t2)
            if (edges.count({std::min(a[k], w), std::max(a[k], w)})) { b[k] = w; ++found; }
        if (found != 1) return false;
    }
    if (b[0] == b[1] || b[1] == b[2] || b[0] == b[2]) return false;
    n = {a[0], a[1], a[2], a[2], b[0], b[1], b[2], b[2]};
    return true;
}
}  // namespace

Form formOf(std::array<long long, 8>& n) {
    std::vector<long long> u;
    for (long long v : n)
        if (std::find(u.begin(), u.end(), v) == u.end()) u.push_back(v);
    for (long long v : n)
        if (v <= 0) return Form::Unknown;
    if (u.size() == 8) return Form::Hex;
    if (n[3] == n[4] && n[4] == n[5] && n[5] == n[6] && n[6] == n[7] && u.size() == 4) return Form::Tet;
    if (u.size() == 6 && n[2] == n[3] && n[6] == n[7]) return Form::Wedge;
    if (u.size() == 6 && normalizeWedge(n)) return Form::Wedge;   // 리더가 PENTA6 로 아는 나머지 꼴(사용자 결정 12-19 검토 Q1)
    if (u.size() == 5 && n[4] == n[5] && n[5] == n[6] && n[6] == n[7]) return Form::Pyramid;
    return Form::Unknown;
}

const std::vector<int>& cornerSlots(Form f) {
    static const std::vector<int> tet = {0, 1, 2, 3};
    static const std::vector<int> pyr = {0, 1, 2, 3, 4};
    static const std::vector<int> wedge = {0, 1, 2, 4, 5, 6};
    static const std::vector<int> hex = {0, 1, 2, 3, 4, 5, 6, 7};
    static const std::vector<int> none = {};
    switch (f) {
        case Form::Tet: return tet;
        case Form::Pyramid: return pyr;
        case Form::Wedge: return wedge;
        case Form::Hex: return hex;
        case Form::Unknown: return none;
    }
    return none;
}

Vector3D centroid(const Solid& s) {
    Vector3D c;
    for (const auto& p : s.c) c += p;
    return s.c.empty() ? c : c / static_cast<double>(s.c.size());
}

const std::vector<std::vector<int>>& faceSlots(Form f) {
    static const std::vector<std::vector<int>> tet = {{0, 2, 1}, {0, 1, 3}, {1, 2, 3}, {2, 0, 3}};
    static const std::vector<std::vector<int>> pyr = {{0, 3, 2, 1}, {0, 1, 4}, {1, 2, 4}, {2, 3, 4}, {3, 0, 4}};
    static const std::vector<std::vector<int>> wedge = {{0, 2, 1}, {3, 4, 5}, {0, 1, 4, 3}, {1, 2, 5, 4}, {0, 3, 5, 2}};
    static const std::vector<std::vector<int>> hex = {{0, 4, 7, 3}, {1, 2, 6, 5}, {0, 1, 5, 4}, {3, 7, 6, 2}, {0, 3, 2, 1}, {4, 5, 6, 7}};
    static const std::vector<std::vector<int>> none = {};
    switch (f) {
        case Form::Tet: return tet;
        case Form::Pyramid: return pyr;
        case Form::Wedge: return wedge;
        case Form::Hex: return hex;
        case Form::Unknown: return none;
    }
    return none;
}

const std::vector<std::pair<int, int>>& edgeSlots(Form f) {
    static const std::vector<std::pair<int, int>> tet = {{0, 1}, {1, 2}, {2, 0}, {0, 3}, {1, 3}, {2, 3}};
    static const std::vector<std::pair<int, int>> pyr = {{0, 1}, {1, 2}, {2, 3}, {3, 0}, {0, 4}, {1, 4}, {2, 4}, {3, 4}};
    static const std::vector<std::pair<int, int>> wedge = {{0, 1}, {1, 2}, {2, 0}, {3, 4}, {4, 5}, {5, 3}, {0, 3}, {1, 4}, {2, 5}};
    static const std::vector<std::pair<int, int>> hex = {{0, 1}, {1, 2}, {2, 3}, {3, 0}, {4, 5}, {5, 6}, {6, 7}, {7, 4}, {0, 4}, {1, 5}, {2, 6}, {3, 7}};
    static const std::vector<std::pair<int, int>> none = {};
    switch (f) {
        case Form::Tet: return tet;
        case Form::Pyramid: return pyr;
        case Form::Wedge: return wedge;
        case Form::Hex: return hex;
        case Form::Unknown: return none;
    }
    return none;
}

std::vector<Face> faces(const Solid& s) {
    if (s.form == Form::Unknown || s.c.size() != cornerSlots(s.form).size()) return {};
    std::vector<Face> out;
    for (const auto& v : faceSlots(s.form)) {
        Face f;
        f.n = static_cast<int>(v.size());
        for (size_t k = 0; k < v.size(); ++k) f.p[k] = s.c[static_cast<size_t>(v[k])];
        out.push_back(f);
    }
    return out;
}

double distance(const Vector3D& q, const Solid& s) {
    if (s.form == Form::Unknown || s.c.size() != cornerSlots(s.form).size()) return std::numeric_limits<double>::infinity();
    for (const auto& t : tetsOf(s.form))
        if (insideTet(q, s.c[static_cast<size_t>(t[0])], s.c[static_cast<size_t>(t[1])], s.c[static_cast<size_t>(t[2])],
                      s.c[static_cast<size_t>(t[3])]))
            return 0.0;
    double d = std::numeric_limits<double>::infinity();
    for (const auto& f : faces(s)) d = std::min(d, distance(q, f));
    return d;
}

std::vector<double> cornerVolumes(const Solid& s) {
    // StepForge `core/carryover_build.py` `_CORNERS` 그대로(꼭짓점, 이웃 셋 — 고유 꼭짓점 차례)
    static const std::vector<std::array<int, 4>> hex = {{0, 1, 3, 4}, {1, 2, 0, 5}, {2, 3, 1, 6}, {3, 0, 2, 7},
                                                        {4, 7, 5, 0}, {5, 4, 6, 1}, {6, 5, 7, 2}, {7, 6, 4, 3}};
    static const std::vector<std::array<int, 4>> tet = {{0, 1, 2, 3}};
    static const std::vector<std::array<int, 4>> wedge = {{0, 1, 2, 3}, {1, 2, 0, 4}, {2, 0, 1, 5}, {3, 5, 4, 0}, {4, 3, 5, 1}, {5, 4, 3, 2}};
    static const std::vector<std::array<int, 4>> pyr = {{0, 1, 3, 4}, {1, 2, 0, 4}, {2, 3, 1, 4}, {3, 0, 2, 4}};
    const std::vector<std::array<int, 4>>* t = nullptr;
    switch (s.form) {
        case Form::Tet: t = &tet; break;
        case Form::Pyramid: t = &pyr; break;
        case Form::Wedge: t = &wedge; break;
        case Form::Hex: t = &hex; break;
        case Form::Unknown: return {};
    }
    if (s.c.size() != cornerSlots(s.form).size()) return {};
    std::vector<double> out;
    for (const auto& k : *t) {
        const Vector3D& pc = s.c[static_cast<size_t>(k[0])];
        out.push_back((s.c[static_cast<size_t>(k[1])] - pc).dot((s.c[static_cast<size_t>(k[2])] - pc).cross(s.c[static_cast<size_t>(k[3])] - pc)));
    }
    return out;
}

namespace {
// 꼭짓점 사이 가장 긴 거리 — 「처음부터 납작」 · 강체 판정의 잣대 L
double longest(const std::vector<Vector3D>& p) {
    double L = 0;
    for (size_t a = 0; a < p.size(); ++a)
        for (size_t b = a + 1; b < p.size(); ++b) L = std::max(L, (p[a] - p[b]).magnitude());
    return L;
}
// 좌표 절댓값의 최댓값 — 덱 반올림의 크기(사용자 결정 12-20 RB-Q1)
double absMax(const std::vector<Vector3D>& p) {
    double X = 0;
    for (const auto& q : p) X = std::max({X, std::fabs(q.x), std::fabs(q.y), std::fabs(q.z)});
    return X;
}
}  // namespace

double deckTolerance(double L, double X) { return std::max(kCornerNoise * L, kDeckRound * (X + L)); }

Ratio solidRatio(const Solid& before, const Solid& after, double& minRatio) {
    const auto vb = cornerVolumes(before), va = cornerVolumes(after);
    if (vb.empty() || vb.size() != va.size()) return Ratio::Unchecked;
    double big = 0;
    for (double v : vb) big = std::max(big, std::fabs(v));
    // 처음부터 납작(사용자 결정 12-19 VA 물음 6 · 12-20 RB-Q1 덱 반올림) — 가장 큰 |앞 모서리 부피| 가 L² × deckTolerance 안(두께 0 CZM · 기운 평면에 누운
    //   납작 층의 반올림 잡음 — 16 칸 덱의 유효 숫자 열 · 8 자리 덱까지)
    const double L = longest(before.c);
    const double flatTol = L * L * deckTolerance(L, absMax(before.c));
    if (big <= flatTol) {
        // 뒤에 크게 뒤집혔나(사용자 결정 12-20 RB-Q2) — 어느 뒤 모서리 부피가 음수이고 그 크기가 납작 잣대를 넘으면 거절 갈래(두께 0 CZM 을 뚫고 지나간 옮김)
        for (double v : va)
            if (v < 0 && -v > flatTol) return Ratio::FlatInverted;
        return Ratio::Flat;
    }
    // 잡음 모서리(사용자 결정 12-19) — 앞 부피가 그 요소의 가장 큰 |앞 모서리 부피| 의 kCornerNoise 배 안이면 건넌다(겹친 두 꼭짓점의 −2.78e-17
    //   같은 부피는 평행 이동만으로도 부호가 바뀐다)
    bool any = false;
    double worst = std::numeric_limits<double>::infinity();
    for (size_t k = 0; k < vb.size(); ++k) {
        if (std::fabs(vb[k]) <= kCornerNoise * big) continue;
        worst = std::min(worst, va[k] / vb[k]);
        any = true;
    }
    if (!any) return Ratio::Flat;   // 납작이 아니면 가장 큰 모서리는 늘 잰다 — 닿지 않는 자리(지키는 쪽으로 납작)
    minRatio = worst;
    return Ratio::Measured;
}

Ratio shellRatio(const std::vector<Vector3D>& before, const std::vector<Vector3D>& after, double& ratio) {
    const size_t m = before.size();
    if (m < 3 || after.size() != m) return Ratio::Unchecked;
    auto corner = [m](const std::vector<Vector3D>& p, size_t k) { return (p[(k + 1) % m] - p[k]).cross(p[(k + m - 1) % m] - p[k]); };
    std::vector<Vector3D> cb(m), ca(m);
    double big = 0;
    for (size_t k = 0; k < m; ++k) {
        cb[k] = corner(before, k);
        ca[k] = corner(after, k);
        big = std::max(big, cb[k].magnitude());
    }
    // 처음부터 납작(VA 물음 6 · 12-20 RB-Q1 덱 반올림) — 가장 큰 |앞 c_k| 가 L × deckTolerance 안(세 점 한 줄 · 넓이 0)
    const double L = longest(before);
    if (big <= L * deckTolerance(L, absMax(before))) return Ratio::Flat;
    // 강체 셸(VA 검토 결정 Q-b · 12-20 RB-2 덱 반올림) — 꼭짓점 사이 거리가 모두 앞 · 뒤 좌표로 잰 deckTolerance 안으로 같고 넓이 법선이 같은 쪽이면 몫 1
    //   (follow 는 되읽은 덱의 자리로 잰다 — 1e-9 × L 은 먼 자리의 반올림에 빗나갔다)
    const double rigidTol = deckTolerance(L, std::max(absMax(before), absMax(after)));
    bool rigid = true;
    for (size_t a = 0; a < m && rigid; ++a)
        for (size_t b = a + 1; b < m && rigid; ++b)
            rigid = std::fabs((after[a] - after[b]).magnitude() - (before[a] - before[b]).magnitude()) <= rigidTol;
    if (rigid) {
        // 넓이도 같아야 강체(사용자 결정 12-20 RB-F1) — 넓이 법선 크기 차 ≤ L × 같은 잣대. 거리만 보면 가는 셸(높이 h ≲ √(2 tol L))의 납작해짐이 반올림 잣대 안에
        //   들어 몫 1 로 지나갔다(자리 18 · h 2e-5 · 0.9 h 누름이 rc 0) — 그 셸은 꼭짓점 셈으로 간다
        auto areaNormal = [m](const std::vector<Vector3D>& p) { return m == 4 ? (p[2] - p[0]).cross(p[3] - p[1]) : (p[1] - p[0]).cross(p[2] - p[0]); };
        const Vector3D nb = areaNormal(before), na = areaNormal(after);
        if (nb.dot(na) > 0 && std::fabs(na.magnitude() - nb.magnitude()) <= L * rigidTol) {
            ratio = 1.0;
            return Ratio::Measured;
        }
    }
    // 꼭짓점마다(검토 Q2) — 잡음 꼭짓점(|앞 c_k| 가 가장 큰 |앞 c_j| 의 kCornerNoise 배 안 — 이웃 두 변이 한 줄)은 건넌다
    bool any = false;
    double worst = std::numeric_limits<double>::infinity();
    for (size_t k = 0; k < m; ++k) {
        if (cb[k].magnitude() <= kCornerNoise * big) continue;
        worst = std::min(worst, ca[k].dot(cb[k]) / cb[k].dot(cb[k]));
        any = true;
    }
    if (!any) return Ratio::Flat;   // 닿지 않는 자리(납작이 아니면 가장 큰 꼭짓점은 늘 잰다)
    ratio = worst;
    return Ratio::Measured;
}

Ratio elementMinRatio(const Element& e, const PosLookup& posBefore, const PosLookup& posAfter, double& ratio) {
    if (e.type == ElementType::QUAD4) {
        std::vector<int> u;
        for (size_t k = 0; k < 4; ++k)
            if (e.nodeIds[k] > 0 && std::find(u.begin(), u.end(), e.nodeIds[k]) == u.end()) u.push_back(e.nodeIds[k]);
        if (u.size() < 3) return Ratio::Unchecked;
        std::vector<Vector3D> pb(u.size()), pa(u.size());
        for (size_t k = 0; k < u.size(); ++k)
            if (!posBefore(u[k], pb[k]) || !posAfter(u[k], pa[k])) return Ratio::Unchecked;
        return shellRatio(pb, pa, ratio);
    }
    std::array<long long, 8> n8{};
    for (size_t k = 0; k < 8; ++k) n8[k] = e.nodeIds[k];
    Solid b, a;
    b.form = a.form = formOf(n8);
    if (b.form == Form::Unknown) return Ratio::Unchecked;
    for (int sl : cornerSlots(b.form)) {
        Vector3D pb, pa;
        const int n = static_cast<int>(n8[static_cast<size_t>(sl)]);
        if (!posBefore(n, pb) || !posAfter(n, pa)) return Ratio::Unchecked;
        b.c.push_back(pb);
        a.c.push_back(pa);
    }
    return solidRatio(b, a, ratio);
}

Ratio elementMinRatio(const Mesh& before, const Element& eb, const Mesh& after, const Element& ea, double& ratio) {
    if (eb.type != ea.type || eb.nodeIds != ea.nodeIds) return Ratio::Unchecked;   // 앞뒤 꼴이 다르다
    auto at = [](const Mesh& m) {
        return [&m](int n, Vector3D& p) {
            const Node* nd = m.getNode(n);
            if (!nd) return false;
            p = nd->position;
            return true;
        };
    };
    return elementMinRatio(eb, at(before), at(after), ratio);
}

bool midOrderWrong(const Mesh& before, const Element& e, const std::function<bool(int)>& moved) {
    const auto* all = e.type == ElementType::TET10 ? before.allNodesOf(e.id) : nullptr;
    if (!all || all->size() != 10 || std::none_of(all->begin(), all->begin() + 4, moved)) return false;
    const midorder::Tet10Kind k = midorder::tet10Kind(before, *all);
    return k == midorder::Tet10Kind::Tail || k == midorder::Tet10Kind::Other;
}

bool midNodeOutside(const Mesh& before, const Element& e, const PosLookup& posAfter, const std::function<bool(int)>& moved, double& t) {
    std::vector<int> cn, mn;
    const std::vector<std::pair<int, int>>* E = nullptr;
    if (const auto* all = before.allNodesOf(e.id)) {
        if (all->size() == 10 && e.type == ElementType::TET10) {
            E = &topo::midEdgesOf(ElementType::TET10);
            cn.assign(all->begin(), all->begin() + 4);
            mn.assign(all->begin() + 4, all->end());
        } else if (all->size() == 20 && (e.type == ElementType::HEX20 || e.type == ElementType::HEX8)) {
            E = &topo::midEdgesOf(ElementType::HEX20);
            cn.assign(all->begin(), all->begin() + 8);
            mn.assign(all->begin() + 8, all->end());
        }
    } else if (e.type == ElementType::QUAD4 && !before.thickShellIds.count(e.id)) {
        auto it = before.shellMidNodes.find(e.id);
        std::set<int> u(e.nodeIds.begin(), e.nodeIds.begin() + 4);
        if (it != before.shellMidNodes.end() && u.size() == 4) {
            E = &topo::midEdgesOf(ElementType::QUAD4);
            cn.assign(e.nodeIds.begin(), e.nodeIds.begin() + 4);
            mn.assign(it->second.begin(), it->second.end());
        }
    }
    for (size_t k = 0; E && k < E->size() && k < mn.size(); ++k) {
        const int na = cn[static_cast<size_t>((*E)[k].first)], nb = cn[static_cast<size_t>((*E)[k].second)], m = mn[k];
        if (m <= 0 || na <= 0 || nb <= 0 || (!moved(na) && !moved(nb))) continue;
        Vector3D pa, pb, pm;
        if (!posAfter(na, pa) || !posAfter(nb, pb) || !posAfter(m, pm)) continue;
        const Vector3D ab = pb - pa;
        const double l2 = ab.dot(ab);
        if (!(l2 > 0)) continue;
        const double tk = (pm - pa).dot(ab) / l2;
        if (!(tk >= 0.25 && tk <= 0.75)) {
            t = tk;
            return true;
        }
    }
    return false;
}

void BoxGrid::build(const std::vector<std::pair<Vector3D, Vector3D>>& boxes, double cell) {
    cells_.clear();
    cell_ = cell > 0 && std::isfinite(cell) ? cell : 1.0;
    count_ = static_cast<int>(boxes.size());
    // 상자 하나가 걸치는 칸이 축마다 여덟을 넘지 않게 셀을 키운다(셀보다 아주 큰 옛 요소 하나가 칸 수백만에 들지 않게 — 후보가 늘 뿐 놓치지 않는다)
    double ext = 0;
    for (const auto& [lo, hi] : boxes) ext = std::max({ext, hi.x - lo.x, hi.y - lo.y, hi.z - lo.z});
    if (std::isfinite(ext)) cell_ = std::max(cell_, ext / 8.0);
    for (size_t b = 0; b < boxes.size(); ++b) {
        const auto& [lo, hi] = boxes[b];
        const long long i0 = index(lo.x), i1 = index(hi.x), j0 = index(lo.y), j1 = index(hi.y), k0 = index(lo.z), k1 = index(hi.z);
        for (long long i = i0; i <= i1; ++i)
            for (long long j = j0; j <= j1; ++j)
                for (long long k = k0; k <= k1; ++k) cells_[key(i, j, k)].push_back(static_cast<int>(b));
    }
}

std::vector<int> BoxGrid::near(const Vector3D& q, double r) const {
    std::vector<int> out;
    const long long i0 = index(q.x - r), i1 = index(q.x + r), j0 = index(q.y - r), j1 = index(q.y + r), k0 = index(q.z - r), k1 = index(q.z + r);
    for (long long i = i0; i <= i1; ++i)
        for (long long j = j0; j <= j1; ++j)
            for (long long k = k0; k <= k1; ++k) {
                auto it = cells_.find(key(i, j, k));
                if (it != cells_.end()) out.insert(out.end(), it->second.begin(), it->second.end());
            }
    std::sort(out.begin(), out.end());
    out.erase(std::unique(out.begin(), out.end()), out.end());
    return out;
}

int64_t BoxGrid::key(long long i, long long j, long long k) const {
    // 칸 번호 셋을 21 비트씩 한 열쇠로(±100 만 칸 — 셀이 허용 거리라 모델 크기 ÷ 셀이 그 안이다 · 넘으면 겹쳐 후보가 늘 뿐 놓치지 않는다)
    const auto m = [](long long v) { return static_cast<int64_t>(v & 0x1FFFFF); };
    return (m(i) << 42) | (m(j) << 21) | m(k);
}

long long BoxGrid::index(double v) const { return static_cast<long long>(std::floor(v / cell_)); }

// ── 면 사이 거리 · 면 묶음의 상자 나무(DF-RL3 (e)) ─────────────────────────────
namespace {

// 선분 둘 사이 가장 가까운 거리(Ericson, Real-Time Collision Detection 5.1.9 — 길이 0 인 선분도 받는다)
double segmentDistance(const Vector3D& p1, const Vector3D& q1, const Vector3D& p2, const Vector3D& q2) {
    const Vector3D d1 = q1 - p1, d2 = q2 - p2, r = p1 - p2;
    const double a = d1.dot(d1), e = d2.dot(d2), f = d2.dot(r), c = d1.dot(r), b = d1.dot(d2);
    double s = 0, t = 0;
    if (a > 0 && e > 0) {
        const double den = a * e - b * b;
        s = den > 1e-14 * a * e ? std::clamp((b * f - c * e) / den, 0.0, 1.0) : 0.0;   // 나란하면 s = 0 — 끝점은 점과 면 거리가 덮는다
        t = (b * s + f) / e;
        if (t < 0) { t = 0; s = std::clamp(-c / a, 0.0, 1.0); }
        else if (t > 1) { t = 1; s = std::clamp((b - c) / a, 0.0, 1.0); }
    } else if (a > 0) {
        s = std::clamp(-c / a, 0.0, 1.0);
    } else if (e > 0) {
        t = std::clamp(f / e, 0.0, 1.0);
    }
    return ((p1 + d1 * s) - (p2 + d2 * t)).magnitude();
}

// 선분이 삼각형 안쪽을 지나나 — 한 평면에 놓인 짝은 모서리 · 꼭짓점 거리가 0 으로 잡는다
bool pierces(const Vector3D& p, const Vector3D& q, const Vector3D& a, const Vector3D& b, const Vector3D& c) {
    const double sp = signedVolume(p, a, b, c), sq = signedVolume(q, a, b, c);
    if (!((sp > 0 && sq < 0) || (sp < 0 && sq > 0))) return false;
    const double u = signedVolume(p, q, a, b), v = signedVolume(p, q, b, c), w = signedVolume(p, q, c, a);
    return (u >= 0 && v >= 0 && w >= 0) || (u <= 0 && v <= 0 && w <= 0);
}

void grow(Vector3D& lo, Vector3D& hi, const Vector3D& p) {
    lo = Vector3D(std::min(lo.x, p.x), std::min(lo.y, p.y), std::min(lo.z, p.z));
    hi = Vector3D(std::max(hi.x, p.x), std::max(hi.y, p.y), std::max(hi.z, p.z));
}

double boxGap(const Vector3D& alo, const Vector3D& ahi, const Vector3D& blo, const Vector3D& bhi) {
    const Vector3D d(std::max({0.0, alo.x - bhi.x, blo.x - ahi.x}), std::max({0.0, alo.y - bhi.y, blo.y - ahi.y}),
                     std::max({0.0, alo.z - bhi.z, blo.z - ahi.z}));
    return d.magnitude();
}

// 두께를 빼지 않은 면 사이 거리
double midDistance(const Face& a, const Face& b) {
    double d = std::numeric_limits<double>::infinity();
    for (int i = 0; i < a.n; ++i) d = std::min(d, distance(a.p[static_cast<size_t>(i)], b));
    for (int i = 0; i < b.n; ++i) d = std::min(d, distance(b.p[static_cast<size_t>(i)], a));
    auto hits = [](const Face& e, const Face& t) {
        for (int i = 0; i < e.n; ++i) {
            const Vector3D &p = e.p[static_cast<size_t>(i)], &q = e.p[static_cast<size_t>((i + 1) % e.n)];
            if (pierces(p, q, t.p[0], t.p[1], t.p[2]) || (t.n == 4 && pierces(p, q, t.p[0], t.p[2], t.p[3]))) return true;
        }
        return false;
    };
    if (hits(a, b) || hits(b, a)) return 0;
    for (int i = 0; i < a.n; ++i)
        for (int j = 0; j < b.n; ++j)
            d = std::min(d, segmentDistance(a.p[static_cast<size_t>(i)], a.p[static_cast<size_t>((i + 1) % a.n)], b.p[static_cast<size_t>(j)],
                                            b.p[static_cast<size_t>((j + 1) % b.n)]));
    return d;
}

}  // namespace

double distance(const Face& a, const Face& b) { return std::max(0.0, midDistance(a, b) - a.half - b.half); }

FaceTree::FaceTree(std::vector<Face> faces) : faces_(std::move(faces)) {
    if (!faces_.empty()) build(0, faces_.size());
}

int FaceTree::build(size_t from, size_t to) {
    Box box;
    box.from = from;
    box.to = to;
    box.lo = box.hi = faces_[from].p[0];
    for (size_t k = from; k < to; ++k) {
        box.half = std::max(box.half, faces_[k].half);
        for (int i = 0; i < faces_[k].n; ++i) grow(box.lo, box.hi, faces_[k].p[static_cast<size_t>(i)]);
    }
    const int me = static_cast<int>(boxes_.size());
    boxes_.push_back(box);
    if (to - from <= 8) return me;
    const Vector3D ext = box.hi - box.lo;
    const int ax = ext.x >= ext.y && ext.x >= ext.z ? 0 : ext.y >= ext.z ? 1 : 2;
    auto key = [ax](const Face& f) { const Vector3D c = centroid(f); return ax == 0 ? c.x : ax == 1 ? c.y : c.z; };
    const size_t mid = from + (to - from) / 2;
    std::nth_element(faces_.begin() + static_cast<long>(from), faces_.begin() + static_cast<long>(mid), faces_.begin() + static_cast<long>(to),
                     [&](const Face& a, const Face& b) { return key(a) < key(b); });
    const int l = build(from, mid), r = build(mid, to);
    boxes_[static_cast<size_t>(me)].left = l;
    boxes_[static_cast<size_t>(me)].right = r;
    return me;
}

double FaceTree::distance(const Face& q, double best) const {
    if (faces_.empty() || q.n < 1) return best;
    Vector3D lo = q.p[0], hi = q.p[0];
    for (int i = 1; i < q.n; ++i) grow(lo, hi, q.p[static_cast<size_t>(i)]);
    std::vector<int> stack{0};
    while (!stack.empty() && best > 0) {
        const Box& b = boxes_[static_cast<size_t>(stack.back())];
        stack.pop_back();
        if (boxGap(lo, hi, b.lo, b.hi) - q.half - b.half >= best) continue;
        if (b.left < 0) {
            for (size_t k = b.from; k < b.to; ++k) best = std::min(best, rebind::distance(q, faces_[k]));
            continue;
        }
        const Box &l = boxes_[static_cast<size_t>(b.left)], &r = boxes_[static_cast<size_t>(b.right)];
        const bool leftNear = boxGap(lo, hi, l.lo, l.hi) <= boxGap(lo, hi, r.lo, r.hi);   // 가까운 쪽을 먼저 본다(나중에 쌓는다)
        stack.push_back(leftNear ? b.right : b.left);
        stack.push_back(leftNear ? b.left : b.right);
    }
    return best;
}

double FaceTree::distance(const std::vector<Face>& a, double best) const {
    for (const auto& f : a) {
        if (!(best > 0)) break;
        best = distance(f, best);
    }
    return best;
}

}  // namespace rebind
}  // namespace KooRemapper
