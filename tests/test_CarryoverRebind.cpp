// 이월 적용 geometric 재결속 · follow 이웃 관문의 자리 셈(assembly/CarryoverRebind) — 면 거리 · 꼴 가르기 · 요소 안 거리 · 모서리 몫 · 격자 색인
#include "TestFramework.h"

#include "assembly/CarryoverRebind.h"

#include <cmath>

namespace rb = KooRemapper::rebind;
using KooRemapper::Vector3D;

namespace rebindtest {

rb::Face quad(double z) {
    rb::Face f;
    f.n = 4;
    f.p = {Vector3D(0, 0, z), Vector3D(1, 0, z), Vector3D(1, 1, z), Vector3D(0, 1, z)};
    return f;
}

rb::Solid unitHex() {
    rb::Solid s;
    s.form = rb::Form::Hex;
    const double c[8][3] = {{0, 0, 0}, {1, 0, 0}, {1, 1, 0}, {0, 1, 0}, {0, 0, 1}, {1, 0, 1}, {1, 1, 1}, {0, 1, 1}};
    for (const auto& p : c) s.c.push_back(Vector3D(p[0], p[1], p[2]));
    return s;
}

}  // namespace rebindtest

TEST(CarryoverRebind_faceDistanceAndNormal) {
    const rb::Face f = rebindtest::quad(0);
    ASSERT_NEAR(rb::distance(Vector3D(0.5, 0.5, 0.3), f), 0.3, 1e-12);   // 안쪽 위 — 투영 거리
    ASSERT_NEAR(rb::distance(Vector3D(2, 0.5, 0), f), 1.0, 1e-12);       // 모서리 밖 — 모서리까지
    ASSERT_NEAR(rb::distance(Vector3D(2, 2, 0), f), std::sqrt(2.0), 1e-12);   // 꼭짓점까지
    const Vector3D n = rb::normal(f);
    ASSERT_NEAR(n.z, 1.0, 1e-12);   // 오른손 감김 — 위
    rb::Face t;
    t.n = 3;
    t.p = {Vector3D(0, 0, 0), Vector3D(0, 1, 0), Vector3D(1, 0, 0), Vector3D()};
    ASSERT_NEAR(rb::normal(t).z, -1.0, 1e-12);   // 거꾸로 감은 삼각 — 아래
    ASSERT_NEAR(rb::centroid(t).x, 1.0 / 3.0, 1e-12);
}

TEST(CarryoverRebind_formOfDegenerateHexes) {
    ASSERT_TRUE(rb::formOf({1, 2, 3, 4, 5, 6, 7, 8}) == rb::Form::Hex);
    ASSERT_TRUE(rb::formOf({1, 2, 3, 4, 4, 4, 4, 4}) == rb::Form::Tet);
    ASSERT_TRUE(rb::formOf({1, 2, 3, 3, 5, 6, 7, 7}) == rb::Form::Wedge);
    ASSERT_TRUE(rb::formOf({1, 2, 3, 4, 5, 5, 5, 5}) == rb::Form::Pyramid);
    ASSERT_TRUE(rb::formOf({1, 2, 3, 4, 1, 2, 5, 6}) == rb::Form::Unknown);   // 정규화하지 않은 쐐기 — 지어내지 않는다
    ASSERT_TRUE(rb::formOf({1, 2, 3, 0, 0, 0, 0, 0}) == rb::Form::Unknown);   // 빈 칸
    ASSERT_EQ(rb::cornerSlots(rb::Form::Wedge).size(), static_cast<size_t>(6));
    ASSERT_EQ(rb::cornerSlots(rb::Form::Wedge)[3], 4);
}

TEST(CarryoverRebind_solidDistanceInsideAndOutside) {
    const rb::Solid h = rebindtest::unitHex();
    ASSERT_NEAR(rb::distance(Vector3D(0.5, 0.5, 0.5), h), 0.0, 1e-15);
    ASSERT_NEAR(rb::distance(Vector3D(0.999, 0.001, 0.5), h), 0.0, 1e-15);
    ASSERT_NEAR(rb::distance(Vector3D(1.25, 0.5, 0.5), h), 0.25, 1e-12);
    ASSERT_NEAR(rb::distance(Vector3D(0.5, 0.5, -2), h), 2.0, 1e-12);
    // 면은 바깥 감김 — 여섯 면 모두 법선이 중심에서 멀어지는 쪽
    for (const rb::Face& f : rb::faces(h)) ASSERT_GT(rb::normal(f).dot(rb::centroid(f) - rb::centroid(h)), 0.0);
    rb::Solid t;
    t.form = rb::Form::Tet;
    t.c = {Vector3D(0, 0, 0), Vector3D(1, 0, 0), Vector3D(0, 1, 0), Vector3D(0, 0, 1)};
    ASSERT_NEAR(rb::distance(Vector3D(0.1, 0.1, 0.1), t), 0.0, 1e-15);
    ASSERT_GT(rb::distance(Vector3D(0.6, 0.6, 0.6), t), 0.0);
    for (const rb::Face& f : rb::faces(t)) ASSERT_GT(rb::normal(f).dot(rb::centroid(f) - rb::centroid(t)), 0.0);
    rb::Solid w;
    w.form = rb::Form::Wedge;
    w.c = {Vector3D(0, 0, 0), Vector3D(1, 0, 0), Vector3D(0, 1, 0), Vector3D(0, 0, 1), Vector3D(1, 0, 1), Vector3D(0, 1, 1)};
    ASSERT_NEAR(rb::distance(Vector3D(0.2, 0.2, 0.5), w), 0.0, 1e-15);
    for (const rb::Face& f : rb::faces(w)) ASSERT_GT(rb::normal(f).dot(rb::centroid(f) - rb::centroid(w)), 0.0);
    rb::Solid p;
    p.form = rb::Form::Pyramid;
    p.c = {Vector3D(0, 0, 0), Vector3D(1, 0, 0), Vector3D(1, 1, 0), Vector3D(0, 1, 0), Vector3D(0.5, 0.5, 1)};
    ASSERT_NEAR(rb::distance(Vector3D(0.5, 0.5, 0.2), p), 0.0, 1e-15);
    for (const rb::Face& f : rb::faces(p)) ASSERT_GT(rb::normal(f).dot(rb::centroid(f) - rb::centroid(p)), 0.0);
}

TEST(CarryoverRebind_cornerRatioMatchesStepForgeDefinition) {
    // 모서리 사면체 부피 몫 — 그대로면 1, 한 축으로 절반 누르면 0.5, 꼭짓점이 맞은편 면을 넘어가면 음수(뒤집힘)
    const rb::Solid h = rebindtest::unitHex();
    double r = 0;
    ASSERT_TRUE(rb::solidRatio(h, h, r));
    ASSERT_NEAR(r, 1.0, 1e-12);
    rb::Solid squashed = h;
    for (auto& c : squashed.c) c.z *= 0.5;
    ASSERT_TRUE(rb::solidRatio(h, squashed, r));
    ASSERT_NEAR(r, 0.5, 1e-12);
    rb::Solid t;
    t.form = rb::Form::Tet;
    t.c = {Vector3D(0, 0, 0), Vector3D(1, 0, 0), Vector3D(0, 1, 0), Vector3D(0, 0, 1)};
    rb::Solid flipped = t;
    flipped.c[3] = Vector3D(0, 0, -1);
    ASSERT_TRUE(rb::solidRatio(t, flipped, r));
    ASSERT_LT(r, 0.0);
    ASSERT_NEAR(rb::cornerVolumes(t)[0], 1.0, 1e-12);   // dot(p1 − p0, (p2 − p0) × (p3 − p0)) — 부피 × 6
    // 셸 — 법선 내적 ÷ 앞 법선 제곱(같으면 1 · 뒤집히면 음수)
    const std::vector<Vector3D> a = {Vector3D(0, 0, 0), Vector3D(1, 0, 0), Vector3D(0, 1, 0)};
    const std::vector<Vector3D> b = {Vector3D(0, 0, 0), Vector3D(0, 1, 0), Vector3D(1, 0, 0)};
    ASSERT_TRUE(rb::shellRatio(a, a, r));
    ASSERT_NEAR(r, 1.0, 1e-12);
    ASSERT_TRUE(rb::shellRatio(a, b, r));
    ASSERT_NEAR(r, -1.0, 1e-12);
}

TEST(CarryoverRebind_boxGridFindsEveryBoxWithinRadius) {
    std::vector<std::pair<Vector3D, Vector3D>> boxes;
    for (int i = 0; i < 50; ++i) {
        const Vector3D p(0.37 * i, -0.21 * i, 0.05 * i * i);
        boxes.push_back({p, p});
    }
    boxes.push_back({Vector3D(-100, -100, -100), Vector3D(100, 100, 100)});   // 셀보다 아주 큰 상자 — 셀을 키워도 찾는다
    rb::BoxGrid g;
    g.build(boxes, 0.3);
    for (int i = 0; i < 50; ++i) {
        const Vector3D q = boxes[static_cast<size_t>(i)].first + Vector3D(0.01, 0, 0);
        const auto c = g.near(q, 0.05);
        bool self = false, big = false;
        for (int k : c) {
            self = self || k == i;
            big = big || k == 50;
        }
        ASSERT_TRUE(self);
        ASSERT_TRUE(big);
    }
}
