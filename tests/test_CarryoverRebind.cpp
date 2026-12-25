// 이월 적용 geometric 재결속 · follow 이웃 관문의 자리 셈(assembly/CarryoverRebind) — 면 거리 · 꼴 가르기 · 요소 안 거리 · 모서리 몫 · 격자 색인
#include "TestFramework.h"

#include "assembly/CarryoverCards.h"
#include "assembly/CarryoverContacts.h"
#include "assembly/CarryoverRebind.h"
#include "core/Mesh.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdlib>
#include <cstdio>
#include <map>
#include <tuple>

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
    auto form = [](std::array<long long, 8> n) { return rb::formOf(n); };
    ASSERT_TRUE(form({1, 2, 3, 4, 5, 6, 7, 8}) == rb::Form::Hex);
    ASSERT_TRUE(form({1, 2, 3, 4, 4, 4, 4, 4}) == rb::Form::Tet);
    ASSERT_TRUE(form({1, 2, 3, 3, 5, 6, 7, 7}) == rb::Form::Wedge);
    ASSERT_TRUE(form({1, 2, 3, 4, 5, 5, 5, 5}) == rb::Form::Pyramid);
    ASSERT_TRUE(form({1, 2, 3, 0, 0, 0, 0, 0}) == rb::Form::Unknown);   // 빈 칸
    // 접힌 쐐기(검토 Q1) — 매뉴얼 표준 N1 N2 N3 N4 N5 N5 N6 N6 · 리더 정규화 밖 꼴 — 정규 꼴로 제자리에서 다시 놓는다
    std::array<long long, 8> m = {1, 2, 3, 4, 5, 5, 6, 6};
    ASSERT_TRUE(rb::formOf(m) == rb::Form::Wedge);
    ASSERT_TRUE(m[2] == m[3] && m[6] == m[7]);
    std::array<long long, 8> v = {1, 2, 3, 4, 1, 2, 5, 6};
    ASSERT_TRUE(rb::formOf(v) == rb::Form::Wedge);
    ASSERT_TRUE(v[2] == v[3] && v[6] == v[7]);
    // 고유 여섯이어도 맞선 모서리가 아닌 두 모서리가 접힌 꼴(n1 = n2 · n7 = n8 — 꼬인 다면체)은 모른다 · n 은 그대로
    std::array<long long, 8> x = {1, 1, 3, 4, 5, 6, 7, 7};
    ASSERT_TRUE(rb::formOf(x) == rb::Form::Unknown);
    ASSERT_TRUE((x == std::array<long long, 8>{1, 1, 3, 4, 5, 6, 7, 7}));
    ASSERT_EQ(rb::cornerSlots(rb::Form::Wedge).size(), static_cast<size_t>(6));
    ASSERT_EQ(rb::cornerSlots(rb::Form::Wedge)[3], 4);
}

TEST(CarryoverRebind_formOfAllTwelveWedgeCollapses) {
    // 단위 정육면체의 한 면에서 맞선 두 모서리를 접은 열두 꼴(리더 detectAndNormalizePenta6 가 PENTA6 로 아는 꼴 전부) — 접은 점은 두 끝의 가운데.
    // 정규 꼴로 다시 놓은 쐐기는 모서리 부피가 모두 양수(오른손) · 면은 바깥 감김 · 중심이 안이다
    const double P[8][3] = {{0, 0, 0}, {1, 0, 0}, {1, 1, 0}, {0, 1, 0}, {0, 0, 1}, {1, 0, 1}, {1, 1, 1}, {0, 1, 1}};
    const int F[6][4] = {{0, 4, 7, 3}, {1, 2, 6, 5}, {0, 1, 5, 4}, {3, 7, 6, 2}, {0, 3, 2, 1}, {4, 5, 6, 7}};
    int seen = 0;
    for (const auto& f : F) {
        for (int shift = 0; shift < 2; ++shift) {
            const int a = f[shift], b = f[shift + 1], c = f[shift + 2], d = f[(shift + 3) % 4];   // a = b · c = d 를 접는다
            std::array<long long, 8> n{};
            std::map<long long, Vector3D> at;
            for (int k = 0; k < 8; ++k) n[static_cast<size_t>(k)] = k + 1;
            n[static_cast<size_t>(b)] = a + 1;
            n[static_cast<size_t>(d)] = c + 1;
            for (int k = 0; k < 8; ++k) at[k + 1] = Vector3D(P[k][0], P[k][1], P[k][2]);
            at[a + 1] = Vector3D((P[a][0] + P[b][0]) / 2, (P[a][1] + P[b][1]) / 2, (P[a][2] + P[b][2]) / 2);
            at[c + 1] = Vector3D((P[c][0] + P[d][0]) / 2, (P[c][1] + P[d][1]) / 2, (P[c][2] + P[d][2]) / 2);
            ASSERT_TRUE(rb::formOf(n) == rb::Form::Wedge);
            rb::Solid w;
            w.form = rb::Form::Wedge;
            for (int sl : rb::cornerSlots(w.form)) w.c.push_back(at.at(n[static_cast<size_t>(sl)]));
            for (double vol : rb::cornerVolumes(w)) ASSERT_GT(vol, 0.0);
            for (const rb::Face& fc : rb::faces(w)) ASSERT_GT(rb::normal(fc).dot(rb::centroid(fc) - rb::centroid(w)), 0.0);
            ASSERT_NEAR(rb::distance(rb::centroid(w), w), 0.0, 1e-15);
            ++seen;
        }
    }
    ASSERT_EQ(seen, 12);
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
    ASSERT_TRUE(rb::solidRatio(h, h, r) == rb::Ratio::Measured);
    ASSERT_NEAR(r, 1.0, 1e-12);
    rb::Solid squashed = h;
    for (auto& c : squashed.c) c.z *= 0.5;
    ASSERT_TRUE(rb::solidRatio(h, squashed, r) == rb::Ratio::Measured);
    ASSERT_NEAR(r, 0.5, 1e-12);
    rb::Solid t;
    t.form = rb::Form::Tet;
    t.c = {Vector3D(0, 0, 0), Vector3D(1, 0, 0), Vector3D(0, 1, 0), Vector3D(0, 0, 1)};
    rb::Solid flipped = t;
    flipped.c[3] = Vector3D(0, 0, -1);
    ASSERT_TRUE(rb::solidRatio(t, flipped, r) == rb::Ratio::Measured);
    ASSERT_LT(r, 0.0);
    ASSERT_NEAR(rb::cornerVolumes(t)[0], 1.0, 1e-12);   // dot(p1 − p0, (p2 − p0) × (p3 − p0)) — 부피 × 6
    // 셸 — 법선 내적 ÷ 앞 법선 제곱(같으면 1 · 뒤집히면 음수)
    const std::vector<Vector3D> a = {Vector3D(0, 0, 0), Vector3D(1, 0, 0), Vector3D(0, 1, 0)};
    const std::vector<Vector3D> b = {Vector3D(0, 0, 0), Vector3D(0, 1, 0), Vector3D(1, 0, 0)};
    ASSERT_TRUE(rb::shellRatio(a, a, r) == rb::Ratio::Measured);
    ASSERT_NEAR(r, 1.0, 1e-12);
    ASSERT_TRUE(rb::shellRatio(a, b, r) == rb::Ratio::Measured);
    ASSERT_NEAR(r, -1.0, 1e-12);
}

TEST(CarryoverRebind_noiseCornersAreSkipped) {
    // 사용자 결정 12-19 — 앞 모서리 부피가 그 요소의 가장 큰 |앞 모서리 부피| 의 1e-9 배 안이면 몫 셈에서 건넌다
    // ① VA 가 찾은 꼴 — tests/fillet/fillet_result.k 요소 202(겹친 두 꼭짓점 · 한 모서리 −2.78e-17)를 0.1 평행 이동하면 몫이 1 이다
    rb::Solid f;
    f.form = rb::Form::Hex;
    f.c = {Vector3D(1.047732983, 0.1431989494, 3.952267017), Vector3D(2.0, 0.07697505292, 3.974341649),
           Vector3D(2.0, 0.4393398282, 4.560660172),         Vector3D(0.6339745962, 0.6339745962, 4.366025404),
           Vector3D(1.155876399, 0.4676291976, 4.532370802), Vector3D(2.0, 0.4393398282, 4.560660172),
           Vector3D(2.0, 1.025658351, 4.923024947),          Vector3D(1.047732983, 1.047732983, 4.856801051)};
    const auto vf = rb::cornerVolumes(f);
    double big = 0, small = 1;
    for (double v : vf) { big = std::max(big, std::fabs(v)); if (v != 0) small = std::min(small, std::fabs(v)); }
    ASSERT_TRUE(small > 0 && small <= 1e-9 * big);   // 전제 — 0 이 아닌 잡음 모서리가 있다
    double r = 0;
    for (const Vector3D& d : {Vector3D(0.1, 0, 0), Vector3D(0, 0.1, 0), Vector3D(0, 0, 0.1), Vector3D(0.1, 0.1, 0.1)}) {
        rb::Solid g = f;
        for (auto& c : g.c) c = c + d;
        ASSERT_TRUE(rb::solidRatio(f, g, r) == rb::Ratio::Measured);
        ASSERT_NEAR(r, 1.0, 1e-9);
    }
    // ② 문턱은 상대값 — 단위 정육면체의 꼭짓점 1 을 (ε, 0, 0) 으로 옮기면 모서리 0 · 1 의 부피가 ε(나머지는 1). ε = 1e-8 은 재고(−ε 로 뒤집으면
    //    몫 −1) · ε = 1e-10 은 건넌다(나머지 모서리 몫 1). 셋째 — 같은 꼴을 1e-4 로 줄여도(부피 1e-20) 상대값이라 그대로 잰다
    for (double scale : {1.0, 1e-4}) {
        for (double eps : {1e-8, 1e-10}) {
            rb::Solid a = rebindtest::unitHex(), b = a;
            a.c[1] = Vector3D(eps, 0, 0);
            b.c[1] = Vector3D(-eps, 0, 0);
            for (auto* s : {&a, &b})
                for (auto& c : s->c) c = c * scale;
            ASSERT_TRUE(rb::solidRatio(a, b, r) == rb::Ratio::Measured);
            ASSERT_NEAR(r, eps > 1e-9 ? -1.0 : 1.0, 1e-6);
        }
    }
    // ③ 잣대는 앞 부피 — 뒤를 1000 배로 키워도(부피 1e9 배) 앞 ε = 1e-8 모서리는 잰다(뒤집힘 — 몫 −1e9)
    {
        rb::Solid a = rebindtest::unitHex(), b = a;
        a.c[1] = Vector3D(1e-8, 0, 0);
        b.c[1] = Vector3D(-1e-8, 0, 0);
        for (auto& c : b.c) c = c * 1000.0;
        ASSERT_TRUE(rb::solidRatio(a, b, r) == rb::Ratio::Measured);
        ASSERT_LT(r, 0.0);
    }
    // ④ 모든 모서리가 정확히 0(축 정렬 납작 요소) — 처음부터 납작(Flat — 셈에서 빼고 수만 센다 · VA 물음 6)
    rb::Solid flat = rebindtest::unitHex();
    for (auto& c : flat.c) c.z = 0;
    ASSERT_TRUE(rb::solidRatio(flat, flat, r) == rb::Ratio::Flat);
    // ⑤ 셸 — 꼭짓점 하나의 이웃 두 변이 한 줄(십진으로 정확한 가운데 점 · 이진 잡음 외적)이면 그 꼭짓점만 건너고 나머지 셋으로 잰다(평행 이동 → 1).
    //    네 점이 모두 한 줄(외적이 다 정확히 0)이면 처음부터 납작(Flat)
    const std::vector<Vector3D> line = {Vector3D(1.047732982, 0.143198950, 3.952267016), Vector3D(1.523866491, 0.291269389, 4.256463594),
                                        Vector3D(2.0, 0.439339828, 4.560660172), Vector3D(1.155876399, 0.467629198, 4.532370802)};
    for (const Vector3D& d : {Vector3D(0.1, 0, 0), Vector3D(0, 0.1, 0), Vector3D(0, 0, 0.1), Vector3D(0.1, 0.1, 0.1)}) {
        std::vector<Vector3D> moved = line;
        for (auto& c : moved) c = c + d;
        ASSERT_TRUE(rb::shellRatio(line, moved, r) == rb::Ratio::Measured);
        ASSERT_NEAR(r, 1.0, 1e-6);
    }
    const std::vector<Vector3D> axis = {Vector3D(0, 0, 0), Vector3D(1, 0, 0), Vector3D(2, 0, 0), Vector3D(3, 0, 0)};
    ASSERT_TRUE(rb::shellRatio(axis, axis, r) == rb::Ratio::Flat);
}

TEST(CarryoverRebind_shellRatioSeesBowtie) {
    // 검토 Q2 — 1 × 1 사각의 한 꼭짓점을 면 안에서 +2 x 로 끌면 나비넥타이(두 꼭짓점의 외적이 뒤집힌다) — 앞 셋 법선 하나로는 1 로 보였다
    const std::vector<Vector3D> a = {Vector3D(0, 0, 0), Vector3D(1, 0, 0), Vector3D(1, 1, 0), Vector3D(0, 1, 0)};
    double r = 0;
    for (size_t k : {size_t(0), size_t(3)}) {   // 끈 꼭짓점이 N1 이든 N4 든
        std::vector<Vector3D> b = a;
        b[k] = b[k] + Vector3D(2, 0, 0);
        ASSERT_TRUE(rb::shellRatio(a, b, r) == rb::Ratio::Measured);
        ASSERT_LT(r, 0.0);
    }
    // 그대로 · 한 축으로 절반 누름(넓이 절반 — 꼭짓점마다 0.5) · 삼각
    ASSERT_TRUE(rb::shellRatio(a, a, r) == rb::Ratio::Measured);
    ASSERT_NEAR(r, 1.0, 1e-12);
    std::vector<Vector3D> h = a;
    for (auto& c : h) c.y *= 0.5;
    ASSERT_TRUE(rb::shellRatio(a, h, r) == rb::Ratio::Measured);
    ASSERT_NEAR(r, 0.5, 1e-12);
    const std::vector<Vector3D> t = {Vector3D(0, 0, 0), Vector3D(1, 0, 0), Vector3D(0, 1, 0)};
    const std::vector<Vector3D> tf = {Vector3D(0, 0, 0), Vector3D(0, 1, 0), Vector3D(1, 0, 0)};
    ASSERT_TRUE(rb::shellRatio(t, tf, r) == rb::Ratio::Measured);
    ASSERT_NEAR(r, -1.0, 1e-12);
    ASSERT_TRUE(rb::shellRatio(a, t, r) == rb::Ratio::Unchecked);   // 꼭짓점 수가 다르다
}

TEST(CarryoverRebind_flatAndRigidAndPositionalEntry) {
    // 사용자 결정 12-19 VA 물음 6 — 처음부터 납작한 요소는 Flat(거절 안 함), 꼴 모름 · 절점 없음 · 앞뒤 꼴 다름만 Unchecked
    double r = 0;
    // ① 두께 0 육면체(CZM — 윗면 = 아랫면 자리) · 비스듬히 돌린 납작 육면체(모든 꼭짓점이 한 기운 평면 — 부피는 반올림 잡음)
    rb::Solid czm = rebindtest::unitHex();
    for (size_t k = 4; k < 8; ++k) czm.c[k] = czm.c[k - 4];
    ASSERT_TRUE(rb::solidRatio(czm, czm, r) == rb::Ratio::Flat);
    rb::Solid tilt = rebindtest::unitHex();
    for (size_t k = 4; k < 8; ++k) tilt.c[k] = tilt.c[k - 4] + Vector3D(0.3, 0.4, 0);   // 평면 안에서 민 「윗면」
    const Vector3D ax = Vector3D(1, 2, 3) / std::sqrt(14.0);
    const double th = 0.6457718232379019;   // 37°
    for (auto& c : tilt.c) c = c * std::cos(th) + ax.cross(c) * std::sin(th) + ax * (ax.dot(c) * (1 - std::cos(th)));   // 로드리게스
    double noise = 0;
    for (double v : rb::cornerVolumes(tilt)) noise = std::max(noise, std::fabs(v));
    ASSERT_TRUE(noise > 0 && noise < 1e-12);   // 전제 — 0 이 아닌 반올림 잡음
    rb::Solid tiltMoved = tilt;
    for (auto& c : tiltMoved.c) c = c + Vector3D(0.1, 0, 0.1);
    ASSERT_TRUE(rb::solidRatio(tilt, tiltMoved, r) == rb::Ratio::Flat);
    // 얇지만 납작하지 않은 육면체(두께 1e-3 — L³ 의 1e-9 배보다 크다)는 잰다
    rb::Solid thin = rebindtest::unitHex();
    for (size_t k = 4; k < 8; ++k) thin.c[k].z = 1e-3;
    ASSERT_TRUE(rb::solidRatio(thin, thin, r) == rb::Ratio::Measured);
    ASSERT_NEAR(r, 1.0, 1e-9);
    // ② 셸 — 세 점이 한 줄(잡음 외적)인 삼각은 Flat
    const std::vector<Vector3D> col = {Vector3D(0.1, 0.2, 0.3), Vector3D(0.2, 0.4, 0.6), Vector3D(0.3, 0.6, 0.9)};
    std::vector<Vector3D> colMoved = col;
    for (auto& c : colMoved) c = c + Vector3D(0, 0, 0.1);
    ASSERT_TRUE(rb::shellRatio(col, colMoved, r) == rb::Ratio::Flat);
    // ③ 강체 셸(VA 검토 결정 Q-b) — 면 안 축으로 60° 돌리면 법선이 같은 쪽이라 몫 1, 120° 면 꼭짓점 셈(cos 120° = −0.5 — 뒤집힘)
    const std::vector<Vector3D> sq = {Vector3D(0, 0, 0), Vector3D(1, 0, 0), Vector3D(1, 1, 0), Vector3D(0, 1, 0)};
    for (double deg : {60.0, 120.0}) {
        const double t = deg * std::acos(-1.0) / 180.0;
        std::vector<Vector3D> rot;
        for (const auto& c : sq) rot.push_back(Vector3D(c.x, c.y * std::cos(t) - c.z * std::sin(t), c.y * std::sin(t) + c.z * std::cos(t)) + Vector3D(5, 0, 0));
        ASSERT_TRUE(rb::shellRatio(sq, rot, r) == rb::Ratio::Measured);
        ASSERT_NEAR(r, deg < 90 ? 1.0 : -0.5, 1e-9);
    }
    // ④ 자리 수준 입구 — 절점 번호 → 앞 · 뒤 자리 조회(VA 의 posAfter) · 메시 판은 그것을 감싼다
    std::map<int, Vector3D> before, after;
    for (int k = 0; k < 4; ++k) {
        before[k + 1] = sq[static_cast<size_t>(k)];
        after[k + 1] = sq[static_cast<size_t>(k)] * 0.5;   // 크기 절반 — 꼭짓점마다 몫 0.25
    }
    auto look = [](const std::map<int, Vector3D>& m) {
        return [&m](int n, Vector3D& p) {
            auto it = m.find(n);
            if (it == m.end()) return false;
            p = it->second;
            return true;
        };
    };
    KooRemapper::Element q(7, 1, {1, 2, 3, 4, 0, 0, 0, 0});
    q.type = KooRemapper::ElementType::QUAD4;
    ASSERT_TRUE(rb::elementMinRatio(q, look(before), look(after), r) == rb::Ratio::Measured);
    ASSERT_NEAR(r, 0.25, 1e-12);
    std::map<int, Vector3D> missing = after;
    missing.erase(3);
    ASSERT_TRUE(rb::elementMinRatio(q, look(before), look(missing), r) == rb::Ratio::Unchecked);   // 절점 없음
    KooRemapper::Mesh mb, ma;
    for (const auto& [n, p] : before) mb.addNode(n, p.x, p.y, p.z);
    for (const auto& [n, p] : after) ma.addNode(n, p.x, p.y, p.z);
    ASSERT_TRUE(rb::elementMinRatio(mb, q, ma, q, r) == rb::Ratio::Measured);
    ASSERT_NEAR(r, 0.25, 1e-12);
    KooRemapper::Element q2 = q;
    q2.nodeIds[3] = 1;   // 앞뒤 꼴이 다르다
    ASSERT_TRUE(rb::elementMinRatio(mb, q, ma, q2, r) == rb::Ratio::Unchecked);
    KooRemapper::Element odd(8, 1, {1, 1, 3, 4, 5, 6, 7, 7});   // 꼴 모름
    ASSERT_TRUE(rb::elementMinRatio(odd, look(before), look(after), r) == rb::Ratio::Unchecked);
}

namespace rebindtest {
// 16 칸 덱의 글자 반올림(%16.9e — 유효 숫자 열)
inline double round10(double v) {
    char b[64];
    std::snprintf(b, sizeof(b), "%.9e", v);
    return std::atof(b);
}
inline Vector3D round10(const Vector3D& p) { return Vector3D(round10(p.x), round10(p.y), round10(p.z)); }
}  // namespace rebindtest

TEST(CarryoverRebind_deckRoundingTolerance) {
    // 사용자 결정 12-20 RB-Q1 = VA-Q1 「덱 반올림을 넣음」 — 납작 = 가장 큰 |앞 모서리 부피| ≤ L² × max(1e-9 L, 1e-7 (|X|max + L)) · 셸은 L × 같은 잣대 ·
    // 강체 거리 차도 같은 잣대
    double r = 0;
    ASSERT_NEAR(rb::deckTolerance(2.0, 300.0), 1e-7 * 302.0, 1e-18);
    ASSERT_NEAR(rb::deckTolerance(1e5, 0.0), 1e-2, 1e-15);   // 원점 요소는 1e-7 L(|X| ≥ 0 이라 결정 식의 1e-9 L 몫은 늘 1e-7 (|X| + L) 아래다)
    // ① 자리 300 의 기운 납작 육면체(16 칸 글로 반올림한 자리) — 납작. 원점의 얇은 육면체 — 두께 2e-6 은 잰다 · 1e-7 은 납작
    rb::Solid far = rebindtest::unitHex();
    for (size_t k = 4; k < 8; ++k) far.c[k] = far.c[k - 4] + Vector3D(0.3, 0.4, 0);
    const Vector3D ax = Vector3D(1, 2, 3) / std::sqrt(14.0);
    const double th = 0.6457718232379019;
    for (auto& c : far.c) c = rebindtest::round10(c * std::cos(th) + ax.cross(c) * std::sin(th) + ax * (ax.dot(c) * (1 - std::cos(th))) + Vector3D(300, 300, 300));
    double big = 0;
    for (double v : rb::cornerVolumes(far)) big = std::max(big, std::fabs(v));
    ASSERT_TRUE(big > 1e-9 * 8.0);   // 전제 — 옛 잣대(1e-9 L³)보다 큰 반올림
    rb::Solid farMoved = far;
    for (auto& c : farMoved.c) c = c + Vector3D(0.1, 0, 0.1);
    ASSERT_TRUE(rb::solidRatio(far, farMoved, r) == rb::Ratio::Flat);
    for (double h : {2e-6, 1e-7}) {
        rb::Solid thin = rebindtest::unitHex();
        for (size_t k = 4; k < 8; ++k) thin.c[k].z = h;
        rb::Solid squash = thin;
        for (size_t k = 4; k < 8; ++k) squash.c[k].z = 0.1 * h;   // 두께 1/10 — 몫 0.1
        const rb::Ratio res = rb::solidRatio(thin, squash, r);
        if (h > 1e-6) {
            ASSERT_TRUE(res == rb::Ratio::Measured);
            ASSERT_NEAR(r, 0.1, 1e-6);
        } else {
            ASSERT_TRUE(res == rb::Ratio::Flat);
        }
    }
    // ② 셸 — 밑변 2 · 높이 h 의 가는 삼각(원점) — h 2e-3 · 2e-6 은 잰다(높이를 1/10 로 누르면 몫 0.1 — 2e-6 은 꼭짓점 거리가 h²/2 만 바뀌어 거리 잣대 안이지만
    //    넓이가 1/10 이라 강체가 아니다 · 사용자 결정 12-20 RB-F1 「넓이도 같아야 강체」) · 1e-7 은 납작
    for (double h : {2e-3, 2e-6, 1e-7}) {
        const std::vector<Vector3D> tri = {Vector3D(0, 0, 0), Vector3D(2, 0, 0), Vector3D(1, h, 0)};
        const std::vector<Vector3D> pressed = {Vector3D(0, 0, 0), Vector3D(2, 0, 0), Vector3D(1, 0.1 * h, 0)};
        const rb::Ratio res = rb::shellRatio(tri, pressed, r);
        if (h > 1e-6) {
            ASSERT_TRUE(res == rb::Ratio::Measured);
            ASSERT_NEAR(r, 0.1, 1e-6);
        } else {
            ASSERT_TRUE(res == rb::Ratio::Flat);
        }
    }
    // ③ 강체 셸 — 자리 (0, 300, 300) 의 사각을 x 축 둘레로 85° 돌려 16 칸 글로 반올림 — 몫 1(옛 잣대 1e-9 L 은 빗나가 cos 85° 로 거절했다).
    //    x 를 1e-4 늘이면(거리 2e-4 — 자리 300 의 강체 잣대 3e-5 밖) 강체가 아니다 — 꼭짓점 셈(cos 85° ≈ 0.087 · 0.2 아래)
    const std::vector<Vector3D> sq = {Vector3D(1, 301, 301), Vector3D(3, 301, 301), Vector3D(3, 303, 301), Vector3D(1, 303, 301)};
    const double t85 = 85.0 * std::acos(-1.0) / 180.0;
    for (double stretch : {0.0, 1e-4}) {
        std::vector<Vector3D> rot;
        for (const auto& c : sq) {
            const Vector3D q(c.x * (1 + stretch), c.y * std::cos(t85) - c.z * std::sin(t85), c.y * std::sin(t85) + c.z * std::cos(t85));
            rot.push_back(rebindtest::round10(q));
        }
        std::vector<Vector3D> sqr;
        for (const auto& c : sq) sqr.push_back(rebindtest::round10(c));
        ASSERT_TRUE(rb::shellRatio(sqr, rot, r) == rb::Ratio::Measured);
        ASSERT_NEAR(r, stretch == 0 ? 1.0 : std::cos(t85), stretch == 0 ? 1e-12 : 1e-3);
    }
}

TEST(CarryoverRebind_flatElementInvertedLater) {
    // 사용자 결정 12-20 RB-Q2 — 처음부터 납작한 솔리드가 뒤에 크게 뒤집히면(어느 뒤 모서리 부피가 음수 · 그 크기가 납작 잣대를 넘음) 거절 갈래
    double r = 0;
    rb::Solid czm = rebindtest::unitHex();
    for (size_t k = 4; k < 8; ++k) czm.c[k] = czm.c[k - 4];   // 두께 0
    for (double dz : {0.1, -0.1, -1e-9}) {
        rb::Solid moved = czm;
        for (size_t k = 4; k < 8; ++k) moved.c[k].z += dz;   // 윗면을 +0.1(연다) · −0.1(뚫는다) · −1e-9(반올림 크기)
        const rb::Ratio res = rb::solidRatio(czm, moved, r);
        ASSERT_TRUE(res == (dz < -1e-6 ? rb::Ratio::FlatInverted : rb::Ratio::Flat));
    }
}

TEST(CarryoverRebind_midNodeOutsideSecondOrder) {
    // 사용자 결정 12-19 D10 · 12-20 RB-Q3 — 코너가 움직였는데 중간절점이 모서리의 1/4 ~ 3/4 밖이면 true(follow 이웃 · deck_variants 후보가 같이 부른다)
    KooRemapper::Mesh m;
    const Vector3D P[4] = {Vector3D(0, 0, 0), Vector3D(1, 0, 0), Vector3D(0, 1, 0), Vector3D(0, 0, 1)};
    for (int k = 0; k < 4; ++k) m.addNode(k + 1, P[k].x, P[k].y, P[k].z);
    const int E[6][2] = {{0, 1}, {1, 2}, {2, 0}, {1, 3}, {2, 3}, {0, 3}};   // 매뉴얼 차례(Vol_I 그림 19-31) — N8 = 2-4 · N9 = 3-4 · N10 = 1-4
    std::map<int, Vector3D> pos;
    for (int k = 0; k < 4; ++k) pos[k + 1] = P[k];
    for (int k = 0; k < 6; ++k) {
        const Vector3D mid = (P[E[k][0]] + P[E[k][1]]) * 0.5;
        m.addNode(11 + k, mid.x, mid.y, mid.z);
        pos[11 + k] = mid;
    }
    KooRemapper::Element t(5, 1, {1, 2, 3, 4, 4, 4, 4, 4});
    t.type = KooRemapper::ElementType::TET10;
    m.addElement(t);
    m.solidAllNodes[5] = {1, 2, 3, 4, 11, 12, 13, 14, 15, 16};
    auto look = [&pos](int n, Vector3D& p) {
        auto it = pos.find(n);
        if (it == pos.end()) return false;
        p = it->second;
        return true;
    };
    auto moved = [](int n) { return n == 4; };
    double tt = 0;
    ASSERT_FALSE(rb::midNodeOutside(m, t, look, moved, tt));   // 그대로
    pos[4] = Vector3D(0, 0, 3.6);   // 코너 4 를 끌어 중간절점(0, 0, 0.5)이 모서리 0-4 의 1/7.2 자리
    ASSERT_TRUE(rb::midNodeOutside(m, t, look, moved, tt));
    ASSERT_TRUE(tt < 0.25);
    pos[4] = Vector3D(0, 0, 1.2);   // 조금 — 중간절점이 0.42 자리(1/4 ~ 3/4 안)
    ASSERT_FALSE(rb::midNodeOutside(m, t, look, moved, tt));
    pos[4] = Vector3D(0, 0, 3.6);
    ASSERT_FALSE(rb::midNodeOutside(m, t, look, [](int) { return false; }, tt));   // 코너가 안 움직였으면 보지 않는다
    KooRemapper::Element hex(6, 1, {1, 2, 3, 4, 5, 6, 7, 8});   // 1차 요소는 늘 false
    ASSERT_FALSE(rb::midNodeOutside(m, hex, look, moved, tt));

    // 중간절점의 차례(2026-12-22) — 코너 2 가 (1, 0, 1)이면 옛 차례(N8 = 1-4 …)로 읽을 때 다른 모서리의 중간절점을 재 판정이 뒤집힌다
    pos[2] = Vector3D(1, 0, 1);
    pos[4] = Vector3D(0, 0, 1);
    for (int k = 0; k < 6; ++k) pos[11 + k] = (pos[E[k][0] + 1] + pos[E[k][1] + 1]) * 0.5;
    pos[4] = Vector3D(-0.1, 0, 1);   // 자리 0.495 · 0.455 · 0.498 — 다 안(옛 차례로 읽으면 0.94)
    ASSERT_FALSE(rb::midNodeOutside(m, t, look, moved, tt));
    pos[4] = Vector3D(0.8, 0, 1.3);   // 모서리 2-4 의 중간절점만 밖(10/13 — 옛 차례로 읽으면 셋 다 안)
    ASSERT_TRUE(rb::midNodeOutside(m, t, look, moved, tt));
    ASSERT_TRUE(std::abs(tt - 10.0 / 13.0) < 1e-12);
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

// 면과 면 사이 거리(DF-RL3 (e) — 새 파트의 겉면이 상대에 닿나) — 나란한 면 · 모서리끼리 · 꿰뚫음 · 점 · 상자 나무가 전수 셈과 같다
TEST(CarryoverRebind_faceToFaceDistance) {
    const rb::Face a = rebindtest::quad(0);
    ASSERT_NEAR(rb::distance(a, rebindtest::quad(0.4)), 0.4, 1e-12);
    // 엇갈린 두 모서리 — 꼭짓점은 상대 면에서 멀고 모서리와 모서리가 가장 가깝다(거리 0.1)
    rb::Face u, v;
    u.n = v.n = 3;
    u.p = {Vector3D(-1, 0, 0), Vector3D(1, 0, 0), Vector3D(0, 0, -5), Vector3D()};
    v.p = {Vector3D(0, -1, 0.1), Vector3D(0, 1, 0.1), Vector3D(0, 0, 5), Vector3D()};
    ASSERT_NEAR(rb::distance(u, v), 0.1, 1e-12);
    // 꿰뚫음 — 꼭짓점도 모서리도 닿지 않지만 0
    rb::Face w;
    w.n = 3;
    w.p = {Vector3D(0.5, 0.5, -1), Vector3D(0.5, 0.5, 1), Vector3D(0.6, 0.5, 1), Vector3D()};
    ASSERT_NEAR(rb::distance(a, w), 0.0, 1e-15);
    // 점(겹친 꼭짓점 셋) — 절점 세트 상대
    rb::Face pt;
    pt.n = 3;
    pt.p = {Vector3D(2, 0.5, 0), Vector3D(2, 0.5, 0), Vector3D(2, 0.5, 0), Vector3D()};
    ASSERT_NEAR(rb::distance(a, pt), 1.0, 1e-12);
    // 상자 나무 — 흩뿌린 면 200 개에서 전수 셈과 같다 · 위 한계가 더 작으면 그 값 · 빈 묶음
    std::vector<rb::Face> many;
    unsigned seed = 7;
    auto rnd = [&]() { seed = seed * 1103515245u + 12345u; return ((seed >> 8) % 10000) / 1000.0; };
    for (int k = 0; k < 200; ++k) {
        rb::Face f = rebindtest::quad(0);
        const Vector3D o(rnd() * 3, rnd() * 3, rnd() * 3);
        for (auto& p : f.p) p = p * 0.2 + o;
        many.push_back(f);
    }
    const rb::FaceTree tree(many);
    for (int k = 0; k < 40; ++k) {
        rb::Face q = rebindtest::quad(0.3);
        const Vector3D o(rnd() * 3, rnd() * 3, rnd() * 3);
        for (auto& p : q.p) p = p + o;
        double brute = 1e300;
        for (const auto& f : many) brute = std::min(brute, rb::distance(q, f));
        ASSERT_NEAR(tree.distance(q, 1e300), brute, 1e-12);
        ASSERT_NEAR(tree.distance(std::vector<rb::Face>{q, q}, 1e300), brute, 1e-12);
        ASSERT_NEAR(tree.distance(q, 1e-9), std::min(brute, 1e-9), 1e-12);
    }
    ASSERT_TRUE(rb::FaceTree({}).empty());
    ASSERT_NEAR(rb::FaceTree({}).distance(a, 5.0), 5.0, 0.0);
}

// 두께를 실은 면(셸) — 두 면의 두께 절반을 뺀 거리 · 겹치면 0. 상자 나무의 가지치기가 두께를 안다
TEST(CarryoverRebind_faceHalfThickness) {
    rb::Face a = rebindtest::quad(0), b = rebindtest::quad(1.0);
    b.half = 0.3;
    ASSERT_NEAR(rb::distance(a, b), 0.7, 1e-12);
    a.half = 0.5;
    ASSERT_NEAR(rb::distance(a, b), 0.2, 1e-12);
    ASSERT_NEAR(rb::distance(b, a), 0.2, 1e-12);
    a.half = 0.9;
    ASSERT_NEAR(rb::distance(a, b), 0.0, 0.0);
    // 중립면이 더 먼 두꺼운 판이 겉면으로는 더 가깝다
    std::vector<rb::Face> many;
    for (int k = 0; k < 40; ++k) many.push_back(rebindtest::quad(2.0 + 0.1 * k));
    many[30].half = 4.0;   // 중립면 5.0 — 겉면 1.0
    ASSERT_NEAR(rb::FaceTree(many).distance(rebindtest::quad(0), 1e300), 1.0, 1e-12);
    rb::Face q = rebindtest::quad(0);
    q.half = 0.25;
    ASSERT_NEAR(rb::FaceTree(many).distance(q, 1e300), 0.75, 1e-12);
}

// 이 계획이 두께를 바꾸는 셸(모프의 새 섹션)은 바뀐 두께로 잰다 — 새 파트가 닿는지는 바뀐 두께 · 옛 파트가 떨어져 있던 만큼은 옛 두께
TEST(CarryoverContacts_plannedShellThickness) {
    KooRemapper::Mesh m;
    m.shellSections[7] = KooRemapper::SectionShellData(7, 0.2);
    auto plate = [&](int pid, int first, double z) {
        m.addPart(pid, 7, 1, "p");
        const double xy[4][2] = {{0, 0}, {1, 0}, {1, 1}, {0, 1}};
        for (int k = 0; k < 4; ++k) m.addNode(first + k, xy[k][0], xy[k][1], z);
        KooRemapper::Element e;
        e.id = first;
        e.partId = pid;
        e.type = KooRemapper::ElementType::QUAD4;
        for (int k = 0; k < 4; ++k) e.nodeIds[static_cast<size_t>(k)] = first + k;
        m.addElement(e);
    };
    plate(1, 11, 0.6);
    plate(4, 41, 1.0);   // 옛 파트와의 틈은 0.4 − 0.2 = 0.2 · 새 파트(z 0)와는 1.0 − 0.1 = 0.9
    const std::vector<std::string> L = {"*KEYWORD", "*CONTACT_TIED_SURFACE_TO_SURFACE_ID", "         3x", "         1         4         3         3", "       0.0", "       1.0", "*END"};
    KooRemapper::newcontacts::NewPart n;
    n.pid = 10;
    n.hasLike = true;
    n.like = 1;
    n.faces = {rebindtest::quad(0)};
    n.meanEdge = 1;
    auto run = [&](std::map<long long, double> t) {
        KooRemapper::newcontacts::Input in;
        in.lines = &L;
        in.mesh = &m;
        in.shellT = std::move(t);
        in.isMain = [](size_t) { return true; };
        in.place = [](size_t i, std::string&) { return static_cast<long long>(i) + 1; };
        return KooRemapper::newcontacts::plan(in, {n}).rows.at(0);
    };
    ASSERT_EQ(run({}).inheritable.size(), static_cast<size_t>(0));
    ASSERT_EQ(run({{4, 1.6}}).inheritable.size(), static_cast<size_t>(1));   // 겉면 0.2 — 옛 파트의 틈(0.2)만큼
    ASSERT_TRUE(run({{4, 1.6}}).inheritable[0].hasGap);
    ASSERT_NEAR(run({{4, 1.6}}).inheritable[0].gap, 0.2, 1e-9);
    ASSERT_EQ(run({{4, 1.4}}).inheritable.size(), static_cast<size_t>(0));   // 겉면 0.3
    ASSERT_TRUE(!run({{4, 2.0}}).inheritable.at(0).hasGap);                  // 닿았다
    n.faces.clear();   // 겉면을 못 지은 새 파트 — 어느 옛 파트에 닿는지 모른다고 한 줄
    const auto rows = run({});
    ASSERT_EQ(std::count_if(rows.review.begin(), rows.review.end(), [](const auto& x) { return x.what == "touch_unmeasured"; }), 1);
}

// 조각의 겉면 — 이름 없는 꼴로 접힌 육면체도 여덟 칸의 면에서 겹친 절점을 하나로 보고 잰다(선분이 된 면은 버린다) · 좌표 없는 절점을 쓰면 비운다
TEST(CarryoverContacts_fragmentSurfaceOfCollapsedHex) {
    KooRemapper::carryover::FragmentScan s;
    const auto hex = rebindtest::unitHex();
    for (int k = 0; k < 8; ++k) s.nodes.push_back({k + 1, {hex.c[static_cast<size_t>(k)].x, hex.c[static_cast<size_t>(k)].y, hex.c[static_cast<size_t>(k)].z}});
    auto surface = [&](std::array<long long, 8> n) {
        s.elems.assign(1, {});
        s.elems[0].n = n;
        std::vector<rb::Face> faces;
        double mean = 0;
        KooRemapper::newcontacts::fragmentSurface(s, 0, faces, mean);
        int quads = 0;
        for (const auto& f : faces) quads += f.n == 4;
        return std::make_tuple(faces.size(), quads, mean);
    };
    ASSERT_TRUE(surface({1, 2, 3, 4, 5, 6, 7, 8}) == std::make_tuple(size_t(6), 6, 1.0));
    std::array<long long, 8> folded = {1, 2, 3, 4, 5, 6, 7, 7};
    ASSERT_TRUE(rb::formOf(folded) == rb::Form::Unknown);
    const auto [n7, q7, m7] = surface({1, 2, 3, 4, 5, 6, 7, 7});   // 한 모서리가 접힌 육면체 — 면 여섯 가운데 둘이 삼각형
    ASSERT_EQ(n7, static_cast<size_t>(6));
    ASSERT_EQ(q7, 4);
    ASSERT_TRUE(m7 > 1.0 && m7 < 1.1);                              // 모서리 열하나(접힌 것 하나 빠짐 · 비스듬한 것 하나)
    const auto [n5, q5, m5] = surface({1, 2, 3, 4, 5, 5, 5, 8});   // 위 면이 선분으로 접혔다(절점 여섯 · 쐐기가 아니다) — 그 면은 없다
    ASSERT_EQ(n5, static_cast<size_t>(5));
    ASSERT_TRUE(q5 == 3 && m5 > 0);
    ASSERT_EQ(std::get<0>(surface({1, 2, 3, 4, 5, 6, 7, 99})), static_cast<size_t>(0));
}

// 파트를 담는 칸 — 카드 묶음의 길이가 옵션 · 깃발에 달린 카드도 둘째 묶음을 제자리에서 읽는다
TEST(CarryoverCards_cardRefs) {
    using KooRemapper::newcontacts::CardRef;
    auto refs = [](std::vector<std::string> card) {
        std::string out;
        for (const auto& b : KooRemapper::cardcut::blocks(card))
            if (!KooRemapper::newcontacts::cardRefs(card, b, 8, [&](const CardRef& r) {
                    out += "APSNDU"[static_cast<int>(r.by)] + std::to_string(r.id) + (r.box ? "b" : "") + (r.except ? "x" : "") + (r.still ? "s" : "") +
                           (r.card ? "@" + std::to_string(r.card) : "") + " ";
                }))
                out += "? ";
        return out;
    };
    ASSERT_EQ(refs({"*INITIAL_VELOCITY", "         5         6", "       1.0", "       0.0", "         7", "       1.0"}), "N5 N6x N7@3 ");
    ASSERT_EQ(refs({"*INITIAL_VELOCITY", "         0         0         3", "       1.0"}), "A0b ");
    ASSERT_EQ(refs({"*INITIAL_VELOCITY", "      &set", "       1.0"}), "U0 ");
    ASSERT_EQ(refs({"*INITIAL_VELOCITY_GENERATION", "         5         1", "       0.0", "         6         2", "       0.0", "         7         3", "       0.0"}), "S5 P6@2 N7@4 ");
    ASSERT_EQ(refs({"*RIGIDWALL_PLANAR_FINITE_ID", "         1", "         5", "       0.0", "       0.0", "         2", "         6", "       0.0", "       0.0"}), "N5 N6 ");
    ASSERT_EQ(refs({"*DAMPING_PART_MASS", "         5         9       1.0         1", "       1.0", "         6         9"}), "P5 P6@2 ");
    ASSERT_EQ(refs({"*ELEMENT_MASS_PART", "       5     1.0", "       6     1.0"}), "P5 P6@1 ");
    ASSERT_EQ(refs({"*BOUNDARY_PRESCRIBED_MOTION_RIGID", "         5         9", "       0.0", "         6         3"}), "P5 P6@2 ");
    ASSERT_EQ(refs({"*PART_INERTIA", "a", "         5         1         1", "       0.0       0.0       0.0       1.0         1", "       1.0", "       0.0", "       0.0",
                    "b", "         6         1         1", "       0.0", "       1.0", "       0.0      -2.0"}), "P5s P6@6 ");   // 속도가 모두 0 이면 s · IRCS 1 은 한 줄 길다
    ASSERT_EQ(refs({"*BOUNDARY_SPC_SYMMETRY_PLANE_SET", "         1         5", "       0.1", "         2         6"}), "S5 S6@2 ");
    ASSERT_EQ(refs({"*CONTROL_IMPLICIT_GENERAL", "         1       0.1         0         0        -5"}), "S5 ");
    ASSERT_EQ(refs({"*CONTROL_IMPLICIT_GENERAL", "         1       0.1         0         0         1"}), "");
    ASSERT_EQ(refs({"*BOUNDARY_PRESCRIBED_MOTION_SET_BOX", "         5"}), "? ");
    ASSERT_EQ(refs({"*DEFINE_CURVE", "         5"}), "? ");
}

// 파트 세트를 쓰는 다른 카드 찾기(규칙 3) — 칸 자리를 아는 카드는 그 칸만 · 파트 세트 칸이 없는 카드는 건너고 · 모르는 카드는 어느 칸이든
TEST(CarryoverContacts_otherSetUsers) {
    auto used = [](std::vector<std::string> card) {
        std::vector<std::string> L = {"*KEYWORD"};
        L.insert(L.end(), card.begin(), card.end());
        L.push_back("*END");
        return KooRemapper::newcontacts::otherSetUsers(L, 8, {5}).count(5) != 0;
    };
    ASSERT_TRUE(used({"*DAMPING_PART_MASS_SET", "         5         1"}));
    ASSERT_TRUE(used({"*SET_PART_ADD", "         8", "         5"}));
    ASSERT_TRUE(!used({"*SET_PART_LIST", "         8", "         5"}));              // 멤버는 파트 번호다
    ASSERT_TRUE(!used({"*SET_NODE_LIST", "         5", "         5"}));
    ASSERT_TRUE(used({"*CONTROL_ACCURACY", "         0         0         5"}));       // PIDOSU
    ASSERT_TRUE(!used({"*CONTROL_ACCURACY", "         5         5         1"}));
    ASSERT_TRUE(used({"*CONTROL_SOLID", "         0         0         0         0         5"}));
    ASSERT_TRUE(used({"*CONTROL_TIMESTEP", "", "       0.0         0        -5"}));   // IMSCL < 0
    ASSERT_TRUE(!used({"*CONTROL_TIMESTEP", "", "       0.0         0         5"}));  // 양수는 켜고 끄는 값이다
    ASSERT_TRUE(!used({"*CONTROL_TERMINATION", "       5.0"}));
    ASSERT_TRUE(used({"*DAMPING_PART_MASS_SET", "      &set         1"}));     // 매개변수 — 어느 세트인지 모르면 쓴다고 본다
    ASSERT_TRUE(used({"*CONTROL_ACCURACY", "         0         0      &set"}));
    ASSERT_TRUE(!used({"*CONTROL_ACCURACY", "      &osu         0         0"}));   // 세트 칸이 아니다
    ASSERT_TRUE(used({"*BOUNDARY_SPC_SYMMETRY_PLANE_SET", "         1         6", "       0.1", "         2         5"}));
    ASSERT_TRUE(!used({"*BOUNDARY_SPC_SYMMETRY_PLANE_SET", "         1         6", "         5         5"}));
    ASSERT_TRUE(used({"*DATABASE_BINARY_D3PLOT", "       1.0         0         0         0         5"}));
    ASSERT_TRUE(!used({"*DEFINE_CURVE", "         5", "                 5.0                 5.0"}));
    ASSERT_TRUE(!used({"*CONTACT_AUTOMATIC_SINGLE_SURFACE", "         5         0         2         0"}));   // 접촉은 부르는 쪽이 본다
    ASSERT_TRUE(used({"*CONTACT_INTERIOR", "         5"}));                          // 꼴이 다른 접촉은 여기서
    ASSERT_TRUE(used({"*SOME_NEW_KEYWORD", "$ 5", "       1       5"}));              // 모르는 카드 — 8 칸 폭으로도 본다
    ASSERT_TRUE(!used({"*SOME_NEW_KEYWORD", "$         5", "       1       6"}));      // 주석은 카드가 아니다
    ASSERT_TRUE(!used({"*INITIAL_TEMPERATURE_NODE", "         5      25.0"}));       // 줄마다 절점 번호인 카드 — 절점 5 는 세트 5 가 아니다
    ASSERT_TRUE(!used({"*LOAD_NODE_POINT", "         5         3         1"}));
    ASSERT_TRUE(used({"*INITIAL_VELOCITY_GENERATION", "         5         1", "       0.0"}));
}

// 되읽기 대조(규칙 6) — 쓴 덱의 접촉 · 파트 세트가 기대와 칸 하나라도 다르면 말한다. 주석 · 끝 빈칸 · 첫 *END 뒤 · 다른 종류의 세트는 보지 않는다
TEST(CarryoverContacts_verifyComparesCards) {
    using KooRemapper::newcontacts::Cards;
    KooRemapper::newcontacts::Expect e;
    const std::vector<std::string> deck = {"*KEYWORD", "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID", "$ cid", "        41AB, C to D", "        10         2         3         3   ",
                                           "       0.2", "", "*SET_PART_LIST", "         5", "         1        10", "*SET_NODE_LIST", "         9", "         1", "*END",
                                           "*CONTACT_AUTOMATIC_SINGLE_SURFACE", "         0"};
    ASSERT_TRUE(KooRemapper::newcontacts::verify(deck, e).empty());   // 물려받은 것이 없으면 보지 않는다
    e.active = true;
    e.contacts = {Cards{{"*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID"}, {"41", "AB, C to D"}, {"10", "2", "3", "3"}, {"0.2"}}};
    e.partSets = {Cards{{"*SET_PART_LIST"}, {"5"}, {"1", "10"}}};
    ASSERT_TRUE(KooRemapper::newcontacts::verify(deck, e).empty());
    auto broken = [&](size_t line, const std::string& text) {
        auto d = deck;
        d[line] = text;
        return KooRemapper::newcontacts::verify(d, e).size() == 1;
    };
    ASSERT_TRUE(broken(4, "        11         2         3         3"));   // PID
    ASSERT_TRUE(broken(3, "        42AB, C to D"));                        // CID
    ASSERT_TRUE(broken(3, "        41AB, C to E"));                        // 제목
    ASSERT_TRUE(broken(5, "       0.3"));                                  // 마찰
    ASSERT_TRUE(broken(9, "         1        11"));                        // 세트 멤버
    ASSERT_TRUE(broken(1, "*CONTACT_AUTOMATIC_SINGLE_SURFACE_ID"));
    ASSERT_TRUE(broken(1, "*DEFINE_CURVE"));                               // 접촉이 없어졌다
    ASSERT_TRUE(!broken(2, "$ other comment"));
    ASSERT_TRUE(!broken(12, "         2"));                                // 절점 세트는 이 대조의 몫이 아니다
    // 카드가 기대와 같아도 정본 해석기가 읽은 SID · 멤버가 다르면 말한다(쓰는 쪽과 기대가 칸 자리를 함께 잘못 센 때)
    e.setReads = {{5, {1, 10}, {}}};
    ASSERT_TRUE(KooRemapper::newcontacts::verify(deck, e).empty());
    for (const auto& wrong : {KooRemapper::newcontacts::Expect::SetRead{6, {1, 10}, {}}, KooRemapper::newcontacts::Expect::SetRead{5, {1}, {}},
                              KooRemapper::newcontacts::Expect::SetRead{5, {1, 10}, {{{2, 3, 1}}}}}) {
        e.setReads = {wrong};
        const auto said = KooRemapper::newcontacts::verify(deck, e);
        ASSERT_TRUE(said.size() == 1 && said[0].find("SID 5") != std::string::npos);
    }
    const std::vector<std::string> blank = {"*KEYWORD", "*SET_PART_LIST_TITLE", "", "         5", "         1        10", "*END"};   // 빈 제목 줄도 제목이다
    e.contacts.clear();
    e.partSets = {Cards{{"*SET_PART_LIST_TITLE"}, {}, {"5"}, {"1", "10"}}};
    e.setReads = {{5, {1, 10}, {}}};
    ASSERT_TRUE(KooRemapper::newcontacts::verify(blank, e).empty());
    e.setReads = {{1, {10}, {}}};
    ASSERT_EQ(KooRemapper::newcontacts::verify(blank, e).size(), static_cast<size_t>(1));
}
