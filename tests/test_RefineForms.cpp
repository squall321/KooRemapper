// refine 의 꼴 가르기 · 자식 격자(assembly/RefineForms) — 표준 카드 · 다른 접힘 · 거절할 꼴 · 격자점 수 · 가중 · 면의 격자 · 자식 부피
#include "TestFramework.h"

#include "assembly/RefineForms.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <functional>
#include <map>
#include <set>
#include <tuple>
#include <vector>

namespace rf = KooRemapper::refineforms;

namespace refineformstest {

using V = std::array<double, 3>;
double det(const V& a, const V& b, const V& c, const V& d) {
    double u[3], v[3], w[3];
    for (size_t i = 0; i < 3; ++i) { u[i] = b[i] - a[i]; v[i] = c[i] - a[i]; w[i] = d[i] - a[i]; }
    return (u[0] * (v[1] * w[2] - v[2] * w[1]) - u[1] * (v[0] * w[2] - v[2] * w[0]) + u[2] * (v[0] * w[1] - v[1] * w[0])) / 6.0;
}
// 부피 — 면이 평면인 꼴이라 사면체로 나눈다
double volume(rf::Form f, const std::vector<V>& c) {
    if (f == rf::Form::Tet) return det(c[0], c[1], c[2], c[3]);
    if (f == rf::Form::Pyramid) return det(c[0], c[1], c[2], c[4]) + det(c[0], c[2], c[3], c[4]);
    return det(c[0], c[1], c[2], c[3]) + det(c[1], c[2], c[3], c[4]) + det(c[2], c[3], c[4], c[5]);
}
const std::vector<V>& corners(rf::Form f) {
    static const std::vector<V> tet = {{0, 0, 0}, {1, 0, 0}, {0, 1, 0}, {.3, .2, 1}};
    static const std::vector<V> pyr = {{0, 0, 0}, {2, 0, 0}, {2, 2, 0}, {0, 2, 0}, {1.2, .8, 1.5}};
    static const std::vector<V> wed = {{0, 0, 0}, {2, 0, 0}, {0, 1.5, 0}, {0, 0, 1}, {2, 0, 1}, {0, 1.5, 1}};
    return f == rf::Form::Tet ? tet : f == rf::Form::Pyramid ? pyr : wed;
}

}  // namespace refineformstest

TEST(RefineForms_classify) {
    using F = rf::Form;
    const auto hex = rf::classify({1, 2, 3, 4, 5, 6, 7, 8});
    ASSERT_TRUE(hex.form == F::Hex && hex.corner.size() == 8 && hex.slot[7] == 7);
    const auto tet = rf::classify({11, 12, 13, 14, 14, 14, 14, 14});   // 매뉴얼 표준(약속)
    ASSERT_TRUE(tet.form == F::Tet && tet.corner == (std::vector<int>{11, 12, 13, 14}));
    ASSERT_TRUE(tet.slot == (std::array<int, 8>{0, 1, 2, 3, 3, 3, 3, 3}));
    const auto tet2 = rf::classify({11, 12, 13, 13, 14, 14, 14, 14});   // 다른 접힘
    ASSERT_TRUE(tet2.form == F::Tet && tet2.corner == (std::vector<int>{11, 12, 13, 14}) && tet2.slot[3] == 2 && tet2.slot[4] == 3);
    const auto tet3 = rf::classify({14, 14, 14, 14, 11, 12, 13, 13});   // 아랫면이 접힌 꼴
    ASSERT_TRUE(tet3.form == F::Tet && tet3.corner == (std::vector<int>{14, 11, 12, 13}));
    const auto tet4 = rf::classify({11, 11, 12, 12, 11, 11, 13, 14});   // 칸 차례로는 음의 부피인 접힘 — 양수인 차례로 놓는다
    ASSERT_TRUE(tet4.form == F::Tet && tet4.corner == (std::vector<int>{11, 13, 12, 14}));
    const auto pyr = rf::classify({1, 2, 3, 4, 5, 5, 5, 5});
    ASSERT_TRUE(pyr.form == F::Pyramid && pyr.corner == (std::vector<int>{1, 2, 3, 4, 5}));
    const auto pyr2 = rf::classify({1, 2, 3, 3, 4, 5, 3, 3});   // 밑면 1 4 5 2 · 꼭대기 3
    ASSERT_TRUE(pyr2.form == F::Pyramid && pyr2.corner.back() == 3 && pyr2.corner.front() == 1);
    const auto wed = rf::classify({1, 2, 3, 3, 4, 5, 6, 6});
    ASSERT_TRUE(wed.form == F::Wedge && wed.corner == (std::vector<int>{1, 2, 3, 4, 5, 6}));
    const auto std6 = rf::classify({1, 2, 3, 4, 5, 5, 6, 6});   // 매뉴얼 표준 — 삼각 1 5 2 · 짝 4 6 3
    ASSERT_TRUE(std6.form == F::Wedge && std6.corner == (std::vector<int>{1, 5, 2, 4, 6, 3}));
    ASSERT_TRUE(std6.slot == (std::array<int, 8>{0, 2, 5, 3, 1, 1, 4, 4}));
    // 나눌 법이 없는 꼴 — 고유 일곱 · 납작한 꼴 · 0 번 절점
    ASSERT_TRUE(rf::classify({1, 2, 3, 4, 5, 6, 7, 7}).form == F::Unknown);
    ASSERT_TRUE(rf::classify({1, 2, 2, 2, 3, 4, 4, 4}).form == F::Unknown);
    ASSERT_TRUE(rf::classify({1, 2, 1, 1, 3, 4, 3, 3}).form == F::Unknown);
    ASSERT_TRUE(rf::classify({1, 2, 3, 4, 0, 0, 0, 0}).form == F::Unknown);
}

// 여덟 칸에 같은 절점이 들 수 있는 모든 꼴(칸의 분할 4140 가지) — 닫힌 쐐기 · 피라미드 · 사면체는 정해진 수뿐이고 그 밖은 모두 Unknown 이다
TEST(RefineForms_classifyAllFolds) {
    using F = rf::Form;
    std::map<F, int> cnt;
    std::array<int, 8> n{};
    size_t all = 0;
    std::function<void(size_t, int)> rec = [&](size_t k, int m) {
        if (k == 8) {
            const auto s = rf::classify(n);
            ++all;
            ++cnt[s.form];
            if (s.form != F::Unknown)
                for (size_t i = 0; i < 8; ++i) ASSERT_TRUE(s.corner[static_cast<size_t>(s.slot[i])] == n[i]);
            return;
        }
        for (int v = 1; v <= m + 1; ++v) { n[k] = v; rec(k + 1, std::max(m, v)); }
    };
    rec(0, 0);
    ASSERT_TRUE(all == 4140);
    ASSERT_TRUE(cnt[F::Hex] == 1 && cnt[F::Wedge] == 12 && cnt[F::Pyramid] == 54 && cnt[F::Tet] == 103);
}

TEST(RefineForms_patternCountsWeightsVolumes) {
    using F = rf::Form;
    struct Want { F form; int ratio; size_t points, same, tets; std::array<size_t, 5> at; };   // at — 코너 · 모서리 · 삼각 면 · 사각 면 · 몸 안
    const std::vector<Want> wants = {{F::Wedge, 2, 18, 8, 0, {6, 9, 0, 3, 0}},   {F::Wedge, 3, 40, 27, 0, {6, 18, 2, 12, 2}},
                                     {F::Pyramid, 2, 14, 6, 4, {5, 8, 0, 1, 0}}, {F::Pyramid, 3, 30, 19, 16, {5, 16, 4, 4, 1}},
                                     {F::Tet, 2, 10, 8, 8, {4, 6, 0, 0, 0}},     {F::Tet, 3, 20, 27, 27, {4, 12, 4, 0, 0}}};
    for (const auto& w : wants) {
        const auto p = rf::pattern(w.form, w.ratio);
        const auto& C = refineformstest::corners(w.form);
        ASSERT_TRUE(p.points.size() == w.points);
        std::array<size_t, 5> at{};
        std::vector<refineformstest::V> X;
        for (const auto& pt : p.points) {
            ++at[std::min<size_t>(pt.size(), 5) - 1];
            double sum = 0;
            refineformstest::V x = {0, 0, 0};
            for (const auto& [k, v] : pt) {
                ASSERT_TRUE(v > 0);
                sum += v;
                for (size_t i = 0; i < 3; ++i) x[i] += v * C[static_cast<size_t>(k)][i];
            }
            ASSERT_NEAR(sum, 1.0, 1e-14);
            X.push_back(x);
        }
        ASSERT_TRUE(at == w.at);
        size_t same = 0, tets = 0;
        double total = 0;
        std::set<int> used;
        for (const auto& ch : p.children) {
            same += ch.form == w.form;
            tets += ch.form == F::Tet;
            std::vector<refineformstest::V> c;
            for (int q : ch.pts) { c.push_back(X[static_cast<size_t>(q)]); used.insert(q); }
            const double v = refineformstest::volume(ch.form, c);
            ASSERT_TRUE(v > 1e-9);
            total += v;
        }
        ASSERT_TRUE(same == w.same && tets == w.tets && p.children.size() == (w.form == F::Pyramid ? same + tets : same));
        ASSERT_TRUE(used.size() == p.points.size());   // 자식이 쓰지 않는 격자점은 없다
        ASSERT_NEAR(total, refineformstest::volume(w.form, C), 1e-12);
    }
    ASSERT_TRUE(rf::pattern(F::Hex, 2).children.empty() && rf::pattern(F::Unknown, 3).points.empty());
}

// 사각 면 위의 점은 고리 차례 · 쌍선형 가중이다 — applyRefine 이 (s, t) 를 되짚어 육면체의 면 안 절점과 나눠 쓴다
TEST(RefineForms_quadPointsAreBilinearInRingOrder) {
    using F = rf::Form;
    const std::vector<std::vector<int>> wedgeRings = {{0, 1, 4, 3}, {1, 2, 5, 4}, {2, 0, 3, 5}}, pyrRings = {{0, 1, 2, 3}};
    for (F f : {F::Wedge, F::Pyramid})
        for (int ratio : {2, 3}) {
            std::map<std::vector<int>, std::set<std::pair<int, int>>> st;
            for (const auto& pt : rf::pattern(f, ratio).points) {
                if (pt.size() != 4) continue;
                std::vector<int> r;
                for (const auto& kv : pt) r.push_back(kv.first);
                const double s = pt[1].second + pt[2].second, t = pt[2].second + pt[3].second;
                ASSERT_NEAR(pt[0].second, (1 - s) * (1 - t), 1e-14);
                ASSERT_NEAR(pt[1].second, s * (1 - t), 1e-14);
                ASSERT_NEAR(pt[2].second, s * t, 1e-14);
                st[r].insert({static_cast<int>(std::lround(s * ratio)), static_cast<int>(std::lround(t * ratio))});
            }
            const auto& rings = f == F::Wedge ? wedgeRings : pyrRings;
            ASSERT_TRUE(st.size() == rings.size());
            for (const auto& r : rings) ASSERT_TRUE(st.count(r) && st[r].size() == static_cast<size_t>((ratio - 1) * (ratio - 1)));
        }
}

// 매달린 절점을 세는 모서리 — 접혀 없어진 모서리는 없고, 같은 꼴은 접은 칸이 달라도 같은 모서리다(2026-12-23)
TEST(RefineForms_cornerEdges_꼴마다) {
    using E = std::pair<int, int>;
    ASSERT_TRUE(rf::cornerEdges({1, 2, 3, 4, 5, 6, 7, 8}).size() == 12);
    ASSERT_TRUE(rf::cornerEdges({1, 2, 3, 4, 4, 4, 4, 4}).size() == 6);
    const auto pyr = rf::cornerEdges({1, 2, 3, 4, 5, 5, 5, 5});
    ASSERT_TRUE(pyr.size() == 8 && std::count(pyr.begin(), pyr.end(), E(1, 3)) == 0 && std::count(pyr.begin(), pyr.end(), E(3, 5)) == 1);
    const auto a = rf::cornerEdges({1, 2, 3, 3, 4, 5, 6, 6}), b = rf::cornerEdges({1, 2, 2, 3, 4, 5, 5, 6});
    ASSERT_TRUE(a.size() == 9 && a == b);
    ASSERT_TRUE(std::count(a.begin(), a.end(), E(3, 6)) == 1 && std::count(a.begin(), a.end(), E(3, 5)) == 0);
}

// 응집 솔리드의 꼴 — 두께 방향은 칸이 정한다(N1 ~ N4 아래 · N5 ~ N8 위 · 2026-12-23)
TEST(RefineForms_layerShape_칸으로만) {
    using F = rf::Form;
    const auto hex = rf::layerShape({1, 2, 3, 4, 5, 6, 7, 8});
    ASSERT_TRUE(hex.form == F::Hex && hex.corner == (std::vector<int>{1, 2, 3, 4, 5, 6, 7, 8}) && hex.slot == (std::array<int, 8>{0, 1, 2, 3, 4, 5, 6, 7}));
    const auto wed = rf::layerShape({1, 2, 3, 3, 5, 6, 7, 7});   // Vol_I Remark 8 의 6 절점
    ASSERT_TRUE(wed.form == F::Wedge && wed.corner == (std::vector<int>{1, 2, 3, 5, 6, 7}) && wed.slot == (std::array<int, 8>{0, 1, 2, 2, 3, 4, 5, 5}));
    const auto turned = rf::layerShape({1, 2, 3, 1, 5, 6, 7, 5});   // 넷째 칸이 첫 칸과 같다
    ASSERT_TRUE(turned.form == F::Wedge && turned.corner == (std::vector<int>{2, 3, 1, 6, 7, 5}) && turned.slot == (std::array<int, 8>{2, 0, 1, 2, 5, 3, 4, 5}));
    const auto first = rf::layerShape({1, 1, 3, 4, 5, 5, 7, 8});
    ASSERT_TRUE(first.form == F::Wedge && first.corner == (std::vector<int>{1, 3, 4, 5, 7, 8}) && first.slot == (std::array<int, 8>{0, 0, 1, 2, 3, 3, 4, 5}));
    ASSERT_TRUE(rf::layerShape({1, 2, 3, 4, 1, 2, 7, 8}).form == F::Hex);     // 균열 끝 — 위아래 짝이 같은 절점
    ASSERT_TRUE(rf::layerShape({1, 2, 3, 3, 1, 6, 7, 7}).form == F::Wedge);
    for (const std::array<int, 8>& n : std::vector<std::array<int, 8>>{{1, 2, 3, 4, 5, 6, 7, 7},     // 위만 접혔다
                                                                       {1, 2, 3, 3, 5, 5, 6, 7},     // 다른 자리에서 접혔다
                                                                       {1, 2, 2, 1, 5, 6, 6, 5},     // 변으로 접혔다
                                                                       {1, 2, 1, 4, 5, 6, 5, 8},     // 마주 보는 칸이 같다
                                                                       {1, 2, 3, 4, 2, 6, 7, 8},     // 위의 첫 칸이 아래의 둘째 칸
                                                                       {1, 2, 3, 4, 5, 6, 7, 0},     // 빈 칸
                                                                       {1, 2, 3, 4, 4, 4, 4, 4}})
        ASSERT_TRUE(rf::layerShape(n).form == F::Unknown);
}

// 자식은 ratio² 개이고 격자점은 아래 · 위 면에만 있다 — 위 면의 점은 아래 면의 점과 짝마다 같은 가중이다
TEST(RefineForms_layerPattern_한_겹) {
    using F = rf::Form;
    for (F f : {F::Hex, F::Wedge})
        for (int ratio : {2, 3}) {
            const auto p = rf::layerPattern(f, ratio);
            const int half = f == F::Hex ? 4 : 3;
            const size_t perFace = f == F::Hex ? static_cast<size_t>((ratio + 1) * (ratio + 1)) : static_cast<size_t>((ratio + 1) * (ratio + 2) / 2);
            ASSERT_TRUE(p.children.size() == static_cast<size_t>(ratio * ratio) && p.points.size() == 2 * perFace);
            for (const auto& pt : p.points) {
                const bool up = pt.front().first >= half;
                double sum = 0;
                for (const auto& [k, w] : pt) { ASSERT_TRUE((k >= half) == up && w > 0); sum += w; }
                ASSERT_NEAR(sum, 1.0, 1e-14);
            }
            for (const auto& c : p.children) {
                ASSERT_TRUE(c.form == f && c.pts.size() == static_cast<size_t>(2 * half));
                for (int k = 0; k < half; ++k) {
                    const auto& lo = p.points[static_cast<size_t>(c.pts[static_cast<size_t>(k)])];
                    const auto& hi = p.points[static_cast<size_t>(c.pts[static_cast<size_t>(k + half)])];
                    ASSERT_TRUE(lo.size() == hi.size() && lo.front().first < half);
                    for (size_t q = 0; q < lo.size(); ++q) ASSERT_TRUE(hi[q].first == lo[q].first + half && std::abs(hi[q].second - lo[q].second) < 1e-14);
                }
            }
        }
    ASSERT_TRUE(rf::layerPattern(F::Tet, 2).children.empty() && rf::layerPattern(F::Pyramid, 3).children.empty());
}

// 면의 고리 — 꼴마다 닫혀 있다(모서리마다 면 둘)
TEST(RefineForms_faces_닫힌_고리) {
    using F = rf::Form;
    for (const auto& [f, nf, ne] : std::vector<std::tuple<F, size_t, size_t>>{{F::Hex, 6, 12}, {F::Wedge, 5, 9}, {F::Pyramid, 5, 8}, {F::Tet, 4, 6}}) {
        std::map<std::pair<int, int>, int> use;
        for (const auto& r : rf::faces(f))
            for (size_t k = 0; k < r.size(); ++k) ++use[std::minmax(r[k], r[(k + 1) % r.size()])];
        ASSERT_TRUE(rf::faces(f).size() == nf && use.size() == ne);
        for (const auto& kv : use) ASSERT_TRUE(kv.second == 2);
    }
    ASSERT_TRUE(rf::faces(F::Unknown).empty());
}
