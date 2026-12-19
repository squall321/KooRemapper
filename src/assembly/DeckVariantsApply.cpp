// deck_variants 의 덱 쪽 — 정의를 덱과 대조하고(사전 검사) 후보 하나의 고침(모프 기저 · 옮김 · 간격 · 셸 두께 · 접촉 FS · 질량)을 걸고 쓴 덱을 되읽어 대조한다
#include "assembly/ModelAssembler.h"

#include "assembly/AssemblyConfigReader.h"   // op 칸 — assemble 처리 하나를 같은 리더로

#include "commands/contact_helpers.h"
#include "commands/kw_util.h"     // kw_real — 값을 지키는 가장 짧은 칸 글(contact modify 와 같은 꼴)
#include "core/Mesh.h"
#include "parser/DeckScan.h"
#include "parser/ElementCardLayout.h"
#include "parser/GridCardWalk.h"
#include "parser/KFileReader.h"
#include "util/Sha256.h"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <fstream>
#include <limits>
#include <map>
#include <set>
#include <sstream>
#include <unordered_map>
#include <unordered_set>

// 왜 이 파일이 있나 (2026-12-19 · DF-RL4 + DF-RL5 · 사용자 결정 12-12 「묻는 것 여덟」 4 · 12-15 간격 변수).
//
//   후보마다 덱 하나 — 번호(절점 · 요소)는 기준과 같아야 반복(결과 비교 · 최적화)에 쓴다. 그래서 고치는 것은 넷뿐이다 — 절점 자리(모프 기저의 선형 합 ·
//   강체 옮김 · 회전 · 간격 목표), 셸 섹션 두께(나눠 쓰는 섹션은 대상만 사본으로 — G2), 접촉 Card 2 FS, `*ELEMENT_MASS_PART` 한 장.
//
// 지키는 것.
//   · 사전 검사는 후보와 무관한 것을 **전부** 모아 한 번에 거절한다(대상이 덱에 있나 · 기저가 이 덱의 것인가 · 기저가 pids 밖 절점을 옮기나 ·
//     꼴마다 고칠 수 있나 — 요소 두께 카드 · 고르지 않은 두께 · 특수 FS · 같은 PID 의 질량 카드)
//   · 옮김은 follow 로 돈다(결정 7 — 「모프 기저 · 덱 변수의 옮김은 follow 로 돌고 기저가 pids 밖 절점을 옮기면 거절한다」) — 대상 파트와 절점을
//     나눠 쓰는 이웃은 함께 늘어나고 그 이웃 요소에도 품질 관문을 건다
//   · 쓴 덱을 되읽어 번호 집합 · 연결 · 자리 · 카드 값을 대조하고, 옮긴 절점에 닿는 요소에 품질 관문을 건다 — 새로 뒤집힌 솔리드 · 법선이 뒤집힌 셸 ·
//     min_ratio 0.2 아래(사용자 결정 12-19) · 셈 밖(꼴을 모르는 요소 — RB 검토 Q1 · 처음부터 납작한 요소는 수만 — 물음 6) · 2차 요소의 중간절점이 모서리 1/4 ~ 3/4
//     밖(D10)

namespace KooRemapper {
namespace {

using variants::Problem;

std::string num(double v) {
    char b[48];
    std::snprintf(b, sizeof b, "%.6g", v);
    return b;
}

template <class C>
std::string idList(const C& c, size_t cap = 8) {
    std::string s;
    size_t k = 0;
    for (const auto& v : c) {
        if (k == cap) { s += " …"; break; }
        s += (k++ ? ", " : "") + std::to_string(v);
    }
    if (c.size() > cap) s += "(총 " + std::to_string(c.size()) + " 개)";
    return s;
}

Vector3D posOf(const Mesh& m, const std::map<int, Vector3D>& mod, int nid) {
    auto it = mod.find(nid);
    if (it != mod.end()) return it->second;
    const Node* n = m.getNode(nid);
    return n ? n->position : Vector3D(0, 0, 0);
}

bool isSolid(ElementType t) {
    return t == ElementType::HEX8 || t == ElementType::HEX20 || t == ElementType::PENTA6 || t == ElementType::TET4 || t == ElementType::TET10;
}

// ── min_ratio — 모서리 사면체 부피의 뒤 ÷ 앞 가장 작은 몫(사용자 결정 12-19 「follow 의 이웃 요소와 deck_variants 후보 모두 뒤집힘에 더해 min_ratio(모서리 사면체
//    부피의 뒤 ÷ 앞 최솟값)가 0.2 아래인 요소가 하나라도 있으면 그 줄 · 후보를 거절하고 min_ratio 는 보고에 싣는다」) — RB 갈래 `rebind::formOf` · `cornerVolumes` ·
//    `solidRatio` · `shellRatio`(include/assembly/CarryoverRebind.h · StepForge core/carryover_build.py check_elements `_CORNERS`)와 같은 셈의 사본이다(두 op 의 셈은 합칠 때
//    한 곳으로 모은다). 꼴은 8 칸 절점 번호로 가른다 — 육면체 여덟 다름 · 사면체 n4 = … = n8 · 쐐기 고유 여섯 n3 = n4 · n7 = n8 · 피라미드 고유 다섯 n5 = … = n8
enum class RForm { Unknown, Tet, Pyramid, Wedge, Hex };
// 쐐기의 고유 꼭짓점 자리 — 육면체 모서리 12 가운데 축퇴하지 않은 것으로 이웃을 세어(꼭짓점마다 셋) 삼각형 면 둘과 그 짝을 찾는다. 리더가 PENTA6 로 아는 축퇴 꼴
// 전부를 받는다 — 표준 꼴(n3 = n4 · n7 = n8)만 받던 정본은 매뉴얼 꼴 N1 N2 N3 N4 N5 N5 N6 N6(말뭉치 쐐기의 95 % — 리더는 차례를 바꾸지 않고 둔다)을 셈 밖에 두었다
// (RB 검토 12-19 — ★사본 · 정본은 RB 가 고친다). 자리는 [a0 a1 a2 b0 b1 b2] — 삼각형 a(가장 작은 자리를 품은 쪽 · 자리 차례)와 bi 는 ai 의 짝(StepForge 쐐기 표 차례)
bool rWedgeSlots(const std::array<int, 8>& n, std::vector<int>& slots) {
    std::vector<int> ids, at;   // 고유 절점 · 처음 나온 자리
    for (int k = 0; k < 8; ++k)
        if (std::find(ids.begin(), ids.end(), n[static_cast<size_t>(k)]) == ids.end()) { ids.push_back(n[static_cast<size_t>(k)]); at.push_back(k); }
    if (ids.size() != 6) return false;
    auto idx = [&](int id) { return static_cast<int>(std::find(ids.begin(), ids.end(), id) - ids.begin()); };
    std::array<std::set<int>, 6> adj;
    for (const auto& [a, b] : topo::edgesOf(ElementType::HEX8)) {
        const int x = n[static_cast<size_t>(a)], y = n[static_cast<size_t>(b)];
        if (x == y) continue;
        adj[static_cast<size_t>(idx(x))].insert(idx(y));
        adj[static_cast<size_t>(idx(y))].insert(idx(x));
    }
    for (const auto& s : adj)
        if (s.size() != 3) return false;
    std::vector<std::array<int, 3>> tris;
    for (int i = 0; i < 6; ++i)
        for (int j = i + 1; j < 6; ++j)
            for (int k = j + 1; k < 6; ++k)
                if (adj[static_cast<size_t>(i)].count(j) && adj[static_cast<size_t>(j)].count(k) && adj[static_cast<size_t>(i)].count(k)) tris.push_back({i, j, k});
    if (tris.size() != 2) return false;
    const auto& A = tris[0];   // i < j < k 차례라 가장 작은 고유 차례(= 가장 작은 자리)를 품은 쪽이 먼저다
    const auto& B = tris[1];
    slots.clear();
    for (int a : A) slots.push_back(at[static_cast<size_t>(a)]);
    for (int a : A) {
        int partner = -1;
        for (int b : B)
            if (adj[static_cast<size_t>(a)].count(b)) { if (partner >= 0) return false; partner = b; }
        if (partner < 0) return false;
        slots.push_back(at[static_cast<size_t>(partner)]);
    }
    return true;
}
// 꼴과 고유 꼭짓점 자리(8칸 안) — 사면체 0 1 2 3 · 피라미드 0 1 2 3 4 · 쐐기 rWedgeSlots · 육면체 0 … 7
RForm rFormOf(const std::array<int, 8>& n, std::vector<int>& slots) {
    std::vector<int> u;
    for (int v : n) {
        if (v <= 0) return RForm::Unknown;
        if (std::find(u.begin(), u.end(), v) == u.end()) u.push_back(v);
    }
    if (u.size() == 8) { slots = {0, 1, 2, 3, 4, 5, 6, 7}; return RForm::Hex; }
    if (n[3] == n[4] && n[4] == n[5] && n[5] == n[6] && n[6] == n[7] && u.size() == 4) { slots = {0, 1, 2, 3}; return RForm::Tet; }
    if (u.size() == 6 && rWedgeSlots(n, slots)) return RForm::Wedge;
    if (u.size() == 5 && n[4] == n[5] && n[5] == n[6] && n[6] == n[7]) { slots = {0, 1, 2, 3, 4}; return RForm::Pyramid; }
    return RForm::Unknown;
}
size_t rCornerCount(RForm f) { return f == RForm::Tet ? 4 : f == RForm::Pyramid ? 5 : f == RForm::Wedge ? 6 : f == RForm::Hex ? 8 : 0; }
std::vector<double> rCornerVolumes(RForm f, const std::vector<Vector3D>& c) {
    static const std::vector<std::array<int, 4>> hex = {{0, 1, 3, 4}, {1, 2, 0, 5}, {2, 3, 1, 6}, {3, 0, 2, 7}, {4, 7, 5, 0}, {5, 4, 6, 1}, {6, 5, 7, 2}, {7, 6, 4, 3}};
    static const std::vector<std::array<int, 4>> tet = {{0, 1, 2, 3}};
    static const std::vector<std::array<int, 4>> wedge = {{0, 1, 2, 3}, {1, 2, 0, 4}, {2, 0, 1, 5}, {3, 5, 4, 0}, {4, 3, 5, 1}, {5, 4, 3, 2}};
    static const std::vector<std::array<int, 4>> pyr = {{0, 1, 3, 4}, {1, 2, 0, 4}, {2, 3, 1, 4}, {3, 0, 2, 4}};
    const std::vector<std::array<int, 4>>* t = f == RForm::Tet ? &tet : f == RForm::Pyramid ? &pyr : f == RForm::Wedge ? &wedge : f == RForm::Hex ? &hex : nullptr;
    std::vector<double> out;
    if (!t || c.size() != rCornerCount(f)) return out;
    for (const auto& k : *t) {
        const Vector3D& pc = c[static_cast<size_t>(k[0])];
        out.push_back((c[static_cast<size_t>(k[1])] - pc).dot((c[static_cast<size_t>(k[2])] - pc).cross(c[static_cast<size_t>(k[3])] - pc)));
    }
    return out;
}
// 몫 셈의 돌림 — 잼 · 처음부터 납작(부피 0 — 거절하지 않고 수만 센다) · 셈 밖(꼴을 모르는 축퇴 꼴 · 절점 없음 — 거절)(사용자 결정 12-19 물음 6 「처음부터 모서리가
// 다 잡음인(부피 0 — 납작한) 요소는 셈 밖에서 빼고 보고에 그 수만 싣는다 — 꼴을 모르는 요소만 거절한다(RB follow · VA 후보 둘 다).」)
enum class RMeasure { Measured, Flat, Unmeasured };
// 고유 꼭짓점 사이 가장 긴 앞 거리 — 납작 판정의 잣대(요소 안 상대 규칙만이면 비스듬히 놓인 납작 요소가 잡음 ÷ 잡음 몫이 된다)
double rLongest(const std::vector<Vector3D>& c) {
    double L = 0;
    for (size_t i = 0; i < c.size(); ++i)
        for (size_t j = i + 1; j < c.size(); ++j) L = std::max(L, (c[i] - c[j]).magnitude());
    return L;
}
// 솔리드 — 앞 · 뒤 몫의 가장 작은 값. 처음부터 납작 — 가장 큰 |앞 모서리 부피| 가 L³ × 1e-9 안(L — 고유 꼭짓점 사이 가장 긴 앞 거리 · 물음 6). 납작이 아니면 앞 부피가
// 그 요소의 가장 큰 모서리 부피(크기)의 1e-9 배 안인 모서리는 건넌다(물음 5 「앞 부피가 그 요소의 가장 큰 모서리 부피의 1e-9 배 안인 모서리 사면체는 몫 셈에서 건넌다 —
// 강체 이동뿐 아니라 변형에서도 잡음을 덮고, 진짜 뒤집힘은 다른 모서리 · 야코비안 검사가 잡는다. RB · VA 가 한 함수를 쓰고 StepForge 에 알린다.」).
// ★사본 — 정본은 RB 갈래 rebind::solidRatio · elementMinRatio(같은 규칙 · CarryoverRebind) · 합칠 때 주 세션이 이 사본을 걷고 정본을 부르게 모은다. 몫은 메모리의 자리
// (칸 글의 반올림 앞)로 잰다
RMeasure rSolidRatio(RForm f, const std::vector<Vector3D>& b, const std::vector<Vector3D>& a, double& ratio) {
    const auto vb = rCornerVolumes(f, b), va = rCornerVolumes(f, a);
    if (vb.empty() || vb.size() != va.size()) return RMeasure::Unmeasured;
    double vmax = 0;
    for (double v : vb) vmax = std::max(vmax, std::fabs(v));
    const double L = rLongest(b);
    if (vmax <= 1e-9 * L * L * L) return RMeasure::Flat;
    bool any = false;
    double worst = std::numeric_limits<double>::infinity();
    for (size_t k = 0; k < vb.size(); ++k) {
        if (std::fabs(vb[k]) <= 1e-9 * vmax) continue;   // 0 에 붙은(잡음) 모서리
        worst = std::min(worst, va[k] / vb[k]);
        any = true;
    }
    if (!any) return RMeasure::Flat;
    ratio = worst;
    return RMeasure::Measured;
}
// 셸 넓이 법선 — 사각은 두 대각선의 외적 · 삼각은 두 변의 외적(강체 셸의 「같은 쪽」 견줌 — Q-b)
Vector3D rShellNormal(const std::vector<Vector3D>& c) {
    return c.size() >= 4 ? (c[2] - c[0]).cross(c[3] - c[1]) : (c[1] - c[0]).cross(c[2] - c[0]);
}
// 셸 — 고유 꼭짓점(셋 · 넷)마다 이웃 두 변의 외적 c_k 로 (뒤 c_k · 앞 c_k) ÷ (앞 c_k · 앞 c_k) 가장 작은 몫(사용자 결정 12-19 RB 검토 Q2 「꼭짓점마다 외적(넷)의 최솟값」 —
// 앞 셋 법선 하나로만 재면 나비넥타이(두 꼭짓점이 뒤집힘)를 못 본다 · 정본 꼴 그대로). 처음부터 납작 — 가장 큰 |앞 c_k| 가 L² × 1e-9 안(물음 6). 납작이 아니면
// |앞 c_k| 가 그 1e-9 배 안인 꼭짓점(이웃 두 변이 한 줄)은 건넌다(Q-c). 고유 꼭짓점이 셋 아래면 셈 밖. ★사본 — 정본 rebind::shellRatio(합칠 때 한 곳으로)
RMeasure rShellRatio(const std::vector<Vector3D>& b, const std::vector<Vector3D>& a, double& ratio) {
    if (b.size() < 3 || a.size() != b.size()) return RMeasure::Unmeasured;
    const size_t m = b.size();
    auto cornerCross = [m](const std::vector<Vector3D>& c, size_t k) { return (c[(k + 1) % m] - c[k]).cross(c[(k + m - 1) % m] - c[k]); };
    double big = 0;
    for (size_t k = 0; k < m; ++k) big = std::max(big, cornerCross(b, k).magnitude());
    const double L = rLongest(b);
    if (big <= 1e-9 * L * L) return RMeasure::Flat;
    bool any = false;
    double worst = std::numeric_limits<double>::infinity();
    for (size_t k = 0; k < m; ++k) {
        const Vector3D cb = cornerCross(b, k);
        if (cb.magnitude() <= 1e-9 * big) continue;   // 이웃 두 변이 한 줄인 꼭짓점 — 잡음
        worst = std::min(worst, cornerCross(a, k).dot(cb) / cb.dot(cb));
        any = true;
    }
    if (!any) return RMeasure::Flat;
    ratio = worst;
    return RMeasure::Measured;
}
constexpr double kMinRatio = 0.2;   // 사용자 결정 12-19 — 이 아래인 요소가 하나라도 있으면 그 후보 거절

// 솔리드의 야코비안 — 사면체는 6V(코너 넷 · 상수), 육면체 · 쐐기(축퇴 육면체)는 2×2×2 가우스점의 행렬식(코너 여덟). 뒤집힘(부호)만 본다 — 꼴의 몫은
// min_ratio(모서리 사면체 부피)가 잰다
struct Jac { bool ok = false; double mn = 0, mx = 0; };
Jac solidJac(const Element& e, const std::array<Vector3D, 8>& c) {
    Jac j;
    j.ok = true;
    if (e.type == ElementType::TET4 || e.type == ElementType::TET10) {
        const double v = (c[1] - c[0]).dot((c[2] - c[0]).cross(c[3] - c[0]));
        j.mn = j.mx = v;
        return j;
    }
    static const double xi[8][3] = {{-1, -1, -1}, {1, -1, -1}, {1, 1, -1}, {-1, 1, -1}, {-1, -1, 1}, {1, -1, 1}, {1, 1, 1}, {-1, 1, 1}};
    const double g = 1.0 / std::sqrt(3.0);
    j.mn = std::numeric_limits<double>::max();
    j.mx = -std::numeric_limits<double>::max();
    for (int a = 0; a < 8; ++a) {
        const double r = xi[a][0] * g, s = xi[a][1] * g, t = xi[a][2] * g;
        Vector3D dr(0, 0, 0), ds(0, 0, 0), dt(0, 0, 0);
        for (int k = 0; k < 8; ++k) {
            const double kr = xi[k][0], ks = xi[k][1], kt = xi[k][2];
            dr = dr + c[k] * (0.125 * kr * (1 + ks * s) * (1 + kt * t));
            ds = ds + c[k] * (0.125 * ks * (1 + kr * r) * (1 + kt * t));
            dt = dt + c[k] * (0.125 * kt * (1 + kr * r) * (1 + ks * s));
        }
        const double d = dr.dot(ds.cross(dt));
        j.mn = std::min(j.mn, d);
        j.mx = std::max(j.mx, d);
    }
    return j;
}

bool cornersOf(const Mesh& m, const Element& e, const std::map<int, Vector3D>* mod, std::array<Vector3D, 8>& c) {
    for (int i = 0; i < 8; ++i) {
        const int nid = e.nodeIds[static_cast<size_t>(i)];
        if (mod) {
            auto it = mod->find(nid);
            if (it != mod->end()) { c[static_cast<size_t>(i)] = it->second; continue; }
        }
        const Node* n = m.getNode(nid);
        if (!n) return false;
        c[static_cast<size_t>(i)] = n->position;
    }
    return true;
}

// 셸 법선 — 두 대각선의 외적(이월 적용의 품질 관문과 같은 셈 · 삼각형 n4 = n3 도 같은 쪽)
bool shellNormal(const std::array<Vector3D, 8>& c, Vector3D& n) {
    n = (c[2] - c[0]).cross(c[3] - c[1]);
    return n.magnitude() > 0;
}

// ── 간격 재기 — 옮길 쪽(A)을 방향 d 로 옮길 때 상대(B)와 처음 닿는 거리 ────────────────────────────────
// 두 겉면(솔리드는 경계 면 · 셸은 요소 면 — 코너만)을 d 에 수직인 평면으로 투영해 겹치는 자리마다 깊이 차(B 깊이 − A 깊이)를 잰다 — A 꼭짓점이 든 B 삼각형 ·
// B 꼭짓점이 든 A 삼각형 · 투영에서 엇갈린 A 모서리와 B 모서리(첫 닿음은 이 셋 가운데 하나다). 차가 0 이상인 것이 「앞에 있는 B」 이고 그 최소가 간격이다.
// 음수(뒤에 있는 B — 감싼 상대의 먼 벽)는 옮겨 가며 닿지 않으니 뺀다. 이미 서로 파고든 자리는 따로 본다 — 맞닿음(같은 평면에 놓임 · 테두리 위의 지남)은
// 닿음이지 파고듦이 아니다(사용자 결정 12-19 D3)
struct Tri { std::array<int, 3> n; bool solid = false; };   // solid — 솔리드 경계 면(닫힌 겉면 — 안팎 가르기에 쓴다)
std::vector<Tri> boundaryTris(const Mesh& m, const std::set<int>& pids) {
    std::vector<Tri> out;
    std::map<std::vector<int>, std::pair<int, std::vector<int>>> faces;   // 정렬한 코너 → (수, 감긴 차례)
    auto addPoly = [&](const std::vector<int>& p, bool solid) {
        std::vector<int> u;
        for (int x : p)
            if (std::find(u.begin(), u.end(), x) == u.end()) u.push_back(x);
        if (u.size() < 3) return;
        for (size_t k = 1; k + 1 < u.size(); ++k) out.push_back({{u[0], u[k], u[k + 1]}, solid});
    };
    for (const auto& [eid, e] : m.elements) {
        (void)eid;
        if (!pids.count(e.partId)) continue;
        if (e.type == ElementType::QUAD4) {
            addPoly({e.nodeIds[0], e.nodeIds[1], e.nodeIds[2], e.nodeIds[3]}, false);
            continue;
        }
        for (const auto& f : topo::facesOf(e.type)) {
            std::vector<int> p;
            for (int i = 0; i < f.n; ++i) p.push_back(e.nodeIds[static_cast<size_t>(f.v[i])]);
            std::vector<int> key = p;
            std::sort(key.begin(), key.end());
            key.erase(std::unique(key.begin(), key.end()), key.end());
            if (key.size() < 3) continue;
            auto& slot = faces[key];
            ++slot.first;
            slot.second = p;
        }
    }
    for (const auto& [k, v] : faces) {
        (void)k;
        if (v.first == 1) addPoly(v.second, true);
    }
    return out;
}

// 평면 칸 색인 — 상자를 칸에 넣는다. 칸을 너무 많이 덮는 큰 상자(kCap 넘게)는 칸에 넣지 않고 따로 둔다 — 고운 파트 대 큰 판에서 큰 삼각형 하나가 칸 수백만을
// 덮어 메모리가 GB 로 늘던 것(사용자 결정 12-19 D11 — 칸 크기는 쪽마다 그 쪽 삼각형 크기로 · 큰 삼각형은 상한)
struct Grid2 {
    static constexpr long long kCap = 1024;
    double cs = 1;
    std::unordered_map<long long, std::vector<int>> cells;
    std::vector<int> big;
    static long long key(long long i, long long j) { return (i << 32) ^ (j & 0xffffffffLL); }
    long long ci(double x) const { return static_cast<long long>(std::floor(x / cs)); }
    void add(int id, double x0, double y0, double x1, double y1) {
        const long long i0 = ci(x0), i1 = ci(x1), j0 = ci(y0), j1 = ci(y1);
        if ((i1 - i0 + 1) * (j1 - j0 + 1) > kCap) { big.push_back(id); return; }
        for (long long i = i0; i <= i1; ++i)
            for (long long j = j0; j <= j1; ++j) cells[key(i, j)].push_back(id);
    }
    template <class F>
    void visit(double x0, double y0, double x1, double y1, std::vector<int>& stamp, int& tick, F f) const {
        ++tick;
        auto once = [&](int id) {
            if (stamp[static_cast<size_t>(id)] == tick) return;
            stamp[static_cast<size_t>(id)] = tick;
            f(id);
        };
        for (int id : big) once(id);
        const long long i0 = ci(x0), i1 = ci(x1), j0 = ci(y0), j1 = ci(y1);
        if ((i1 - i0 + 1) * (j1 - j0 + 1) > static_cast<long long>(4 * cells.size() + 16)) {   // 큰 물음 — 칸을 다 훑는 편이 싸다
            for (const auto& [k, ids] : cells) {
                (void)k;
                for (int id : ids) once(id);
            }
            return;
        }
        for (long long i = i0; i <= i1; ++i)
            for (long long j = j0; j <= j1; ++j) {
                auto it = cells.find(key(i, j));
                if (it == cells.end()) continue;
                for (int id : it->second) once(id);
            }
    }
};

struct GP { double x, y, z; Vector3D p; };   // 투영 자리(평면 u · v · 깊이 d)와 3 차원 자리

// 안팎 가르기 — 한 쪽의 솔리드 경계 면(닫힌 겉면)을 고정한 비스듬한 방향 r 에 수직인 평면으로 투영해 칸에 넣고, 점에서 +r · −r 두 반직선이 그 면을 지나는 수를
// 센다. 둘 다 홀수일 때만 안이다 — 겉면 위의 점은 한쪽만 홀수가 된다(맞닿은 면 위의 점을 안으로 보지 않는다 · D3 · D6). 반직선이 점에서 공차(onTol — 덱 크기의
// 1e-9) 안에서 면을 만나면 그 점은 겉면 위다(안이 아니다 — 절점이 겹친 두 파트의 맞닿은 모서리 가운데에서 반올림이 한쪽 반직선의 수를 바꾸던 것 · 말뭉치 Impact 덱)
class InsideIndex {
public:
    InsideIndex(const std::vector<Tri>& T, const std::unordered_map<int, GP>& M, double onTol) : T_(T), M_(M), onTol_(onTol) {
        const double nr = std::sqrt(0.3141592653 * 0.3141592653 + 0.5772156649 * 0.5772156649 + 0.7071067812 * 0.7071067812);
        r_ = Vector3D(0.3141592653, 0.5772156649, 0.7071067812) * (1.0 / nr);
        Vector3D a = std::fabs(r_.x) < 0.9 ? Vector3D(1, 0, 0) : Vector3D(0, 1, 0);
        u_ = a - r_ * a.dot(r_);
        u_ = u_ * (1.0 / u_.magnitude());
        v_ = r_.cross(u_);
        double ext = 0;
        for (size_t k = 0; k < T.size(); ++k) {
            if (!T[k].solid) continue;
            ids_.push_back(static_cast<int>(k));
            const auto b = box(T[k]);
            ext += std::max(b[2] - b[0], b[3] - b[1]);
        }
        g_.cs = ids_.empty() ? 1.0 : std::max(ext / static_cast<double>(ids_.size()), 1e-9);
        for (int k : ids_) {
            const auto b = box(T[static_cast<size_t>(k)]);
            g_.add(k, b[0], b[1], b[2], b[3]);
        }
        stamp_.assign(T.size() + 1, 0);
    }
    bool any() const { return !ids_.empty(); }
    bool inside(const Vector3D& p) {
        if (ids_.empty()) return false;
        bool on = false;
        const long long up = count(p, 1.0, on);
        if (on) return false;
        const long long down = count(p, -1.0, on);
        return !on && up % 2 == 1 && down % 2 == 1;
    }

private:
    std::array<double, 4> box(const Tri& t) const {
        double x0 = 1e300, y0 = 1e300, x1 = -1e300, y1 = -1e300;
        for (int n : t.n) {
            const Vector3D& q = M_.at(n).p;
            const double x = q.dot(u_), y = q.dot(v_);
            x0 = std::min(x0, x); y0 = std::min(y0, y); x1 = std::max(x1, x); y1 = std::max(y1, y);
        }
        return {x0, y0, x1, y1};
    }
    long long count(const Vector3D& p, double sgn, bool& on) {
        const Vector3D dir = r_ * sgn;
        const double x = p.dot(u_), y = p.dot(v_);
        long long cross = 0;
        g_.visit(x, y, x, y, stamp_, tick_, [&](int k) {
            const auto& t = T_[static_cast<size_t>(k)];
            const Vector3D v0 = M_.at(t.n[0]).p, v1 = M_.at(t.n[1]).p, v2 = M_.at(t.n[2]).p;
            const Vector3D e1 = v1 - v0, e2 = v2 - v0, h = dir.cross(e2);
            const double det = e1.dot(h);
            if (std::fabs(det) <= 1e-14 * e1.magnitude() * e2.magnitude()) return;
            const double f = 1.0 / det;
            const Vector3D s = p - v0;
            const double uu = f * s.dot(h);
            if (uu < 0 || uu > 1) return;
            const Vector3D q = s.cross(e1);
            const double vv = f * dir.dot(q);
            if (vv < 0 || uu + vv > 1) return;
            const double tr = f * e2.dot(q);
            if (std::fabs(tr) <= onTol_) on = true;
            else if (tr > 0) ++cross;
        });
        return cross;
    }
    const std::vector<Tri>& T_;
    const std::unordered_map<int, GP>& M_;
    double onTol_;
    Vector3D r_, u_, v_;
    std::vector<int> ids_;
    Grid2 g_;
    std::vector<int> stamp_;
    int tick_ = 0;
};

struct GapMeasure {
    bool faced = false;      // 앞에 있는 B 가 하나라도 있다
    bool pierced = false;    // 이미 서로 파고들었다(한쪽 모서리가 상대 솔리드 안쪽 부피로 들어간다 · 셸 면을 가로지른다 · 통째로 들어 있다)
    double gap = 0;
};

// 각 쪽 안의 점 — 그 쪽 첫 솔리드 요소의 코너 중심, 솔리드가 없으면 첫 셸의 첫 절점(D6 — 셸도 통째로 들어 있나 가른다). 겉면 위의 점은 InsideIndex 가 안으로
// 보지 않는다
bool innerPointOf(const Mesh& m, const std::map<int, Vector3D>& mod, const std::set<int>& ps, Vector3D& c) {
    const Element* shell = nullptr;
    for (const auto& [eid, el] : m.elements) {
        (void)eid;
        if (!ps.count(el.partId)) continue;
        if (!isSolid(el.type)) {
            if (!shell && el.type == ElementType::QUAD4) shell = &el;
            continue;
        }
        std::set<int> uniq(el.nodeIds.begin(), el.nodeIds.end());
        Vector3D s(0, 0, 0);
        for (int n : uniq) s = s + posOf(m, mod, n);
        c = s * (1.0 / static_cast<double>(uniq.size()));
        return true;
    }
    if (!shell) return false;
    c = posOf(m, mod, shell->nodeIds[0]);
    return true;
}

GapMeasure measureGap(const Mesh& m, const std::map<int, Vector3D>& mod, const std::vector<Tri>& TA, const std::vector<Tri>& TB, const Vector3D& d, double tol,
                      const std::set<int>& pidsA, const std::set<int>& pidsB) {
    GapMeasure out;
    // 평면 틀 — d 에 수직인 u · v
    Vector3D a = std::fabs(d.x) < 0.9 ? Vector3D(1, 0, 0) : Vector3D(0, 1, 0);
    Vector3D u = a - d * a.dot(d);
    u = u * (1.0 / u.magnitude());
    const Vector3D v = d.cross(u);
    std::unordered_map<int, GP> pa, pb;
    auto proj = [&](std::unordered_map<int, GP>& M, const std::vector<Tri>& T) {
        for (const auto& t : T)
            for (int n : t.n)
                if (!M.count(n)) {
                    const Vector3D x = posOf(m, mod, n);
                    M[n] = {x.dot(u), x.dot(v), x.dot(d), x};
                }
    };
    proj(pa, TA);
    proj(pb, TB);
    auto bbox = [](const GP& p, const GP& q, const GP& r) {
        return std::array<double, 4>{std::min({p.x, q.x, r.x}), std::min({p.y, q.y, r.y}), std::max({p.x, q.x, r.x}), std::max({p.y, q.y, r.y})};
    };
    // 칸 크기 — 쪽마다 그 쪽 삼각형 투영 크기의 평균(D11 — 예전엔 두 쪽 평균이라 고운 쪽에 맞춘 칸에 큰 판 삼각형이 칸 수백만을 덮었다)
    auto cellOf = [&](const std::vector<Tri>& T, const std::unordered_map<int, GP>& M) {
        double ext = 0;
        for (const auto& t : T) {
            const auto b = bbox(M.at(t.n[0]), M.at(t.n[1]), M.at(t.n[2]));
            ext += std::max(b[2] - b[0], b[3] - b[1]);
        }
        return T.empty() ? 1.0 : std::max(ext / static_cast<double>(T.size()), 1e-9);
    };
    auto buildTris = [&](const std::vector<Tri>& T, const std::unordered_map<int, GP>& M, Grid2& g) {
        g.cs = cellOf(T, M);
        for (size_t k = 0; k < T.size(); ++k) {
            const auto b = bbox(M.at(T[k].n[0]), M.at(T[k].n[1]), M.at(T[k].n[2]));
            g.add(static_cast<int>(k), b[0], b[1], b[2], b[3]);
        }
    };
    Grid2 gA, gB;
    buildTris(TA, pa, gA);
    buildTris(TB, pb, gB);
    // 모서리(겹친 것 하나씩)
    auto edgesOf = [](const std::vector<Tri>& T) {
        std::set<std::pair<int, int>> s;
        for (const auto& t : T)
            for (int k = 0; k < 3; ++k) {
                int x = t.n[static_cast<size_t>(k)], y = t.n[static_cast<size_t>((k + 1) % 3)];
                if (x > y) std::swap(x, y);
                s.insert({x, y});
            }
        return std::vector<std::pair<int, int>>(s.begin(), s.end());
    };
    const auto EA = edgesOf(TA), EB = edgesOf(TB);
    Grid2 gEB;
    gEB.cs = gB.cs;
    for (size_t k = 0; k < EB.size(); ++k) {
        const GP& p = pb.at(EB[k].first);
        const GP& q = pb.at(EB[k].second);
        gEB.add(static_cast<int>(k), std::min(p.x, q.x), std::min(p.y, q.y), std::max(p.x, q.x), std::max(p.y, q.y));
    }
    double best = std::numeric_limits<double>::max();
    auto take = [&](double diff) {
        if (diff >= -tol) { out.faced = true; best = std::min(best, diff); }
    };
    // 점이 삼각형(투영) 안이면 그 자리의 깊이
    auto inTri = [](const GP& p, const GP& q, const GP& r, double x, double y, double& depth) {
        const double det = (q.x - p.x) * (r.y - p.y) - (r.x - p.x) * (q.y - p.y);
        if (std::fabs(det) < 1e-300) return false;
        const double l1 = ((q.x - x) * (r.y - y) - (r.x - x) * (q.y - y)) / det;
        const double l2 = ((r.x - x) * (p.y - y) - (p.x - x) * (r.y - y)) / det;
        const double l3 = 1.0 - l1 - l2;
        const double e = -1e-12;
        if (l1 < e || l2 < e || l3 < e) return false;
        depth = l1 * p.z + l2 * q.z + l3 * r.z;
        return true;
    };
    std::vector<int> stampA(TA.size() + 1), stampB(std::max(TB.size(), EB.size()) + 1);
    int tickA = 0, tickB = 0;
    for (const auto& [nid, p] : pa) {
        (void)nid;
        gB.visit(p.x, p.y, p.x, p.y, stampB, tickB, [&](int k) {
            double z = 0;
            if (inTri(pb.at(TB[static_cast<size_t>(k)].n[0]), pb.at(TB[static_cast<size_t>(k)].n[1]), pb.at(TB[static_cast<size_t>(k)].n[2]), p.x, p.y, z))
                take(z - p.z);
        });
    }
    for (const auto& [nid, p] : pb) {
        (void)nid;
        gA.visit(p.x, p.y, p.x, p.y, stampA, tickA, [&](int k) {
            double z = 0;
            if (inTri(pa.at(TA[static_cast<size_t>(k)].n[0]), pa.at(TA[static_cast<size_t>(k)].n[1]), pa.at(TA[static_cast<size_t>(k)].n[2]), p.x, p.y, z))
                take(p.z - z);
        });
    }
    for (const auto& ea : EA) {
        const GP& p = pa.at(ea.first);
        const GP& p2 = pa.at(ea.second);
        gEB.visit(std::min(p.x, p2.x), std::min(p.y, p2.y), std::max(p.x, p2.x), std::max(p.y, p2.y), stampB, tickB, [&](int k) {
            const GP& q = pb.at(EB[static_cast<size_t>(k)].first);
            const GP& q2 = pb.at(EB[static_cast<size_t>(k)].second);
            const double rx = p2.x - p.x, ry = p2.y - p.y, sx = q2.x - q.x, sy = q2.y - q.y;
            const double den = rx * sy - ry * sx;
            if (std::fabs(den) <= 1e-12 * (std::fabs(rx * sy) + std::fabs(ry * sx)) || den == 0) return;   // 나란하다 — 꼭짓점 셈이 본다
            const double t = ((q.x - p.x) * sy - (q.y - p.y) * sx) / den;
            const double w = ((q.x - p.x) * ry - (q.y - p.y) * rx) / den;
            if (t < 0 || t > 1 || w < 0 || w > 1) return;
            take((q.z + w * (q2.z - q.z)) - (p.z + t * (p2.z - p.z)));
        });
    }
    // 파고듦 — 한쪽 모서리(3 차원 선분)와 다른 쪽 삼각형.
    //   · 상대 솔리드 면 — 모서리가 그 면들과 만나는 자리(테두리 · 끝점 포함)로 모서리를 토막 내고, 토막의 가운데가 상대 솔리드 **안쪽 부피**에 들면(InsideIndex — 겉면
    //     위는 안이 아니다) 파고든 것이다(D3 — 접촉 평면에 누운 모서리가 옆면의 위 테두리를 지나는 맞닿음을 예전엔 「꿰뚫음」 으로 셌다)
    //   · 상대 셸 면(부피 없음) — 모서리가 면을 **가로질러** 지난다: 두 끝점이 평면의 양쪽에 있고(끝점이 면에 닿거나 선분이 면 안에 누운 것은 닿음) 지나는 점이
    //     삼각형 안 · 테두리 위다(같은 간격 격자의 대칭 겹침에서 지나는 점이 삼각형 대각 위에 떨어진다)
    auto hitParam = [](const Vector3D& s0, const Vector3D& s1, const Vector3D& v0, const Vector3D& v1, const Vector3D& v2, double& t) {
        const Vector3D e1 = v1 - v0, e2 = v2 - v0, dir = s1 - s0;
        const Vector3D h = dir.cross(e2);
        const double det = e1.dot(h);
        if (std::fabs(det) <= 1e-12 * e1.magnitude() * e2.magnitude() * dir.magnitude()) return false;   // 나란하다(면 안에 누움 · 떨어짐)
        const double f = 1.0 / det;
        const Vector3D s = s0 - v0;
        const double uu = f * s.dot(h);
        const double eps = 1e-9;
        if (uu < -eps || uu > 1 + eps) return false;
        const Vector3D q = s.cross(e1);
        const double vv = f * dir.dot(q);
        if (vv < -eps || uu + vv > 1 + eps) return false;
        t = f * e2.dot(q);
        return t >= -eps && t <= 1 + eps;
    };
    InsideIndex inA(TA, pa, tol), inB(TB, pb, tol);
    auto pierceSide = [&](const std::vector<std::pair<int, int>>& E, const std::unordered_map<int, GP>& ME, const std::vector<Tri>& T,
                          const std::unordered_map<int, GP>& MT, const Grid2& g, std::vector<int>& stamp, int& tick, InsideIndex& in) {
        for (const auto& e : E) {
            if (out.pierced) return;
            const GP& p = ME.at(e.first);
            const GP& q = ME.at(e.second);
            std::vector<double> ts;
            bool shellCross = false;
            g.visit(std::min(p.x, q.x), std::min(p.y, q.y), std::max(p.x, q.x), std::max(p.y, q.y), stamp, tick, [&](int k) {
                if (shellCross) return;
                const auto& t = T[static_cast<size_t>(k)];
                double s = 0;
                if (!hitParam(p.p, q.p, MT.at(t.n[0]).p, MT.at(t.n[1]).p, MT.at(t.n[2]).p, s)) return;
                if (t.solid) ts.push_back(std::min(1.0, std::max(0.0, s)));
                else if (s > 1e-9 && s < 1 - 1e-9) shellCross = true;
            });
            if (shellCross) { out.pierced = true; return; }
            if (ts.empty() || !in.any()) continue;
            ts.push_back(0.0);
            ts.push_back(1.0);
            std::sort(ts.begin(), ts.end());
            const double len = (q.p - p.p).magnitude();
            for (size_t i = 0; i + 1 < ts.size() && !out.pierced; ++i) {
                if ((ts[i + 1] - ts[i]) * len <= tol) continue;
                const double tm = 0.5 * (ts[i] + ts[i + 1]);
                if (in.inside(p.p + (q.p - p.p) * tm)) out.pierced = true;
            }
        }
    };
    pierceSide(EA, pa, TB, pb, gB, stampB, tickB, inB);
    pierceSide(EB, pb, TA, pa, gA, stampA, tickA, inA);
    // 통째로 들어 있음 — 겉면끼리 만나지 않아도 한쪽이 다른 쪽 솔리드 안에 통째로 있으면 파고든 것이다(적대적 검토 12-19 #6 · 셸도 — D6). 안의 점 — 솔리드 요소의
    // 중심 · 셸이면 그 셸의 절점(겉면 위의 점은 안으로 보지 않는다)
    Vector3D ca, cb;
    if (!out.pierced && innerPointOf(m, mod, pidsA, ca) && inB.inside(ca)) out.pierced = true;
    if (!out.pierced && innerPointOf(m, mod, pidsB, cb) && inA.inside(cb)) out.pierced = true;
    if (out.faced) out.gap = std::max(0.0, best);
    return out;
}

// 간격 변수 하나의 겉면 · 크기 · 공차(지금 자리)
struct GapSides {
    std::vector<Tri> TA, TB;
    double L = 1, tol = 1e-9;
};
GapSides gapSides(const Mesh& m, const std::map<int, Vector3D>& mod, const std::set<int>& pids, const std::set<int>& other) {
    GapSides s;
    s.TA = boundaryTris(m, pids);
    s.TB = boundaryTris(m, other);
    Vector3D lo(1e300, 1e300, 1e300), hi(-1e300, -1e300, -1e300);
    for (const auto* T : {&s.TA, &s.TB})
        for (const auto& t : *T)
            for (int n : t.n) {
                const Vector3D x = posOf(m, mod, n);
                lo = Vector3D(std::min(lo.x, x.x), std::min(lo.y, x.y), std::min(lo.z, x.z));
                hi = Vector3D(std::max(hi.x, x.x), std::max(hi.y, x.y), std::max(hi.z, x.z));
            }
    s.L = std::max(1.0, (hi - lo).magnitude());
    s.tol = 1e-9 * s.L;
    return s;
}

// *ELEMENT_MASS_PART 데이터 줄 하나의 ID · ADDMASS 칸 — 설명서 칸(ElementCardLayout 정본 — ID(I8) ADDMASS(F16) · i10 은 I10 F16 · LONG 은 20 · 20 ·
// 쉼표 줄은 쉼표 토큰). 이 op 이 쓰는 칸과 같은 자리로 읽어 넓이 결함을 본다(사용자 결정 12-19 D1 — 예전엔 10 · 10 칸으로 쓰고 같은 칸으로 읽어 자기와만 맞았다)
bool massPartFields(const std::string& kwLine, const std::string& line, int deckFw, std::string& id, std::string& addmass) {
    const AuxElementCard a = auxElementCard(kwLine);
    if (a.family != AuxFamily::MASS || a.hasEid) return false;
    const auto r = auxCardReadings(a, line, keywordFieldWidth(kwLine, deckFw));
    const auto& f = auxPrimaryFields(r);
    id = f.size() > 0 ? f[0] : std::string();
    addmass = f.size() > 1 ? f[1] : std::string();
    return true;
}

// op 칸 하나 — assemble 설정 글(variants::opYaml)을 assemble 과 같은 리더로 읽어 처리 하나를 건다. 번호가 그대로인 형상 · 초기응력 처리만(warpage · bend ·
// squeeze · indent · wrap) — 계약 §7 의 번호가 바뀌는 처리와 그 밖의 처리는 거절. 리더가 본 모르는 칸도 거절한다(assemble 은 경고만 — 오타가 값 없이 지나간다)
bool runOp(ModelAssembler& a, const std::string& yaml, const std::string& configDir, std::string& why) {
    AssemblyConfigReader rd;
    AssemblyConfig cfg;
    try {
        cfg = rd.readString(yaml);
    } catch (const std::exception& ex) {
        why = std::string("op 를 assemble 처리로 읽지 못했다 — ") + ex.what();
        return false;
    }
    if (cfg.operations.size() != 1) { why = "op 가 처리 하나가 아니다"; return false; }
    const auto& op = cfg.operations[0];
    switch (op.type) {   // 꼴을 먼저 — 받지 않는 꼴이면 그 까닭이 첫째다
        case AssemblyOperation::WARPAGE:
        case AssemblyOperation::BEND:
        case AssemblyOperation::SQUEEZE:
        case AssemblyOperation::INDENT:
        case AssemblyOperation::WRAP:
            break;
        case AssemblyOperation::RESTACK:
        case AssemblyOperation::ELFORM:
        case AssemblyOperation::TET10_CONVERT:
        case AssemblyOperation::REFINE:
        case AssemblyOperation::DISCONNECT:
        case AssemblyOperation::CNRB2SOLID:
            why = "그 처리는 메시 번호가 바뀐다(계약 §7 목록 — restack · elform · convert · refine · disconnect · cnrb2solid …) — 반복 변수로 쓰지 않는다";
            return false;
        default:
            why = "op 칸은 warpage · bend · squeeze · indent · wrap 만 받는다(번호가 그대로인 형상 · 초기응력 처리)";
            return false;
    }
    if (!cfg.warnings.empty()) {
        why.clear();
        for (const auto& w : cfg.warnings) why += (why.empty() ? "" : " · ") + w;
        why = "op 에 모르는 칸이 있다 — " + why;
        return false;
    }
    bool ok = false;
    switch (op.type) {
        case AssemblyOperation::WARPAGE:
            if (op.warpage.debug) { why = "warpage 의 debug 는 곁 파일(진단 셋)을 쓴다 — op 칸에서는 빼라"; return false; }
            ok = a.applyWarpage(op.warpage, cfg.E, cfg.nu, configDir);
            break;
        case AssemblyOperation::BEND: ok = a.applyBend(op.bend, cfg.E, cfg.nu, configDir); break;
        case AssemblyOperation::SQUEEZE: ok = a.applySqueeze(op.squeeze, cfg.E, cfg.nu); break;
        case AssemblyOperation::INDENT: ok = a.applyIndent(op.indent, cfg.E, cfg.nu); break;
        case AssemblyOperation::WRAP: ok = a.applyWrap(op.wrap, cfg.E, cfg.nu); break;
        default: why = "op 꼴(내부)"; return false;
    }
    if (!ok) why = a.getErrorMessage();
    a.setDynainEmbed(true);   // 초기응력은 덱 한 파일에(후보 덱 하나 = 평가 사슬의 입력 하나)
    return ok;
}

}  // namespace

bool ModelAssembler::variantPrecheck(const std::vector<variants::Variable>& vars, const std::map<std::string, const variants::Basis*>& bases,
                                     variants::DeckFacts& facts, std::vector<Problem>& problems) const {
    const size_t before = problems.size();
    auto bad = [&](const std::string& kind, const std::string& d) { problems.push_back({kind, d}); };
    std::map<int, long long> elemCount;
    for (const auto& [eid, e] : baseMesh_.elements) {
        (void)eid;
        ++elemCount[e.partId];
    }
    auto pidOk = [&](const std::string& who, long long pid) {
        if (elemCount.count(static_cast<int>(pid))) return true;
        auto it = includeElemPidFile_.find(static_cast<int>(pid));
        if (it != includeElemPidFile_.end())
            bad("target_in_include", who + " — PID " + std::to_string(pid) + " 의 요소가 인클루드(" + it->second +
                                         ") 안에만 있다 — 주 덱만 고친다(flatten_includes: true 로 펼친 덱으로 돌리십시오)");
        else
            bad("target_missing", who + " — PID " + std::to_string(pid) + " 의 요소(솔리드 · 셸 · 두께 셸)가 덱에 없다");
        return false;
    };
    auto nodesOfPids = [&](const std::set<int>& pids) {
        std::set<int> s;
        for (const auto& [eid, e] : baseMesh_.elements) {
            (void)eid;
            if (pids.count(e.partId)) baseMesh_.forEachElementNode(e, [&](int nid) { s.insert(nid); });
        }
        return s;
    };
    const auto contacts = ct_parseContacts(rawLines_);
    const int deckFw = deckFieldWidth(rawLines_);
    // 이미 있는 *ELEMENT_MASS_PART(옵션 없음)의 PID — 주 덱 · 인클루드(같은 PID 에 둘이면 마지막만 쓴다 — Vol_I). 칸은 설명서 꼴(ID(I8) — D1)
    std::map<int, std::string> massPid;
    auto scanMass = [&](const std::vector<std::string>& L, const std::string& where) {
        const int fw = deckFieldWidth(L);
        for (size_t i = 0; i < L.size(); ++i) {
            if (!deckscan::isKeywordLine(L[i])) continue;
            const std::string kw = deckscan::kwBare(deckscan::keywordToken(L[i]));
            if (kw != "*ELEMENT_MASS_PART") continue;
            for (size_t j = i + 1; j < L.size() && !deckscan::isKeywordLine(L[j]); ++j) {
                if (!deckscan::isDataLine(L[j])) continue;
                std::string id, am;
                long long pid = 0;
                if (massPartFields(L[i], L[j], fw, id, am) && carryover::integralField(id, pid) && pid > 0) massPid.emplace(static_cast<int>(pid), where);
            }
        }
    };
    scanMass(rawLines_, "주 덱");
    for (const auto& f : incl_.files) scanMass(f.lines, f.path);
    // 절점을 옮기는 변수의 대상이 옮김을 따라가지 않는 카드를 가지면 거절한다(적대적 검토 12-19 #5) — *PART_INERTIA 의 무게중심 · 관성 텐서, 그 PID 에 붙인
    // *CONSTRAINED_EXTRA_NODES(그 파트 요소의 절점이 아닌 덧절점은 따라 옮기지 않는다)
    std::set<int> extraNodePids;
    for (size_t i = 0; i < rawLines_.size(); ++i) {
        if (!deckscan::isKeywordLine(rawLines_[i])) continue;
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(rawLines_[i]));
        if (kw.rfind("*CONSTRAINED_EXTRA_NODES", 0) != 0) continue;
        const int w = keywordFieldWidth(rawLines_[i], deckFw) == 20 ? 20 : 10;
        for (size_t j = i + 1; j < rawLines_.size() && !deckscan::isKeywordLine(rawLines_[j]); ++j)
            if (deckscan::isDataLine(rawLines_[j])) extraNodePids.insert(deckscan::fieldInt(deckscan::cardFields(rawLines_[j], w), 0));
    }
    auto followWhy = [&](int p, bool rigid) {
        const std::string kw = partKeywordOf(p);
        if (kw.find("INERTIA") != std::string::npos)
            return "PID " + std::to_string(p) + " 는 " + kw + " 다 — 무게중심 · 관성은 절점 옮김을 따라가지 않는다(옮기지 않는다)";
        if (rigid && extraNodePids.count(p))
            return "PID " + std::to_string(p) + " 에 *CONSTRAINED_EXTRA_NODES 가 붙어 있다 — 덧절점은 따라 옮기지 않는다";
        return std::string();
    };
    bool rotateNoted = false;
    bool hasMorph = false, geoBefore = false;   // 간격의 지금 자리가 후보와 무관한가(D14) — 모프는 늘 먼저 · 옮김은 정의 차례
    for (const auto& v : vars) hasMorph = hasMorph || v.kind == variants::VarKind::MorphBasis;

    for (const auto& v : vars) {
        const std::string who = "변수 " + v.name;
        struct GeoMark {   // 이 변수를 다 본 뒤 — 옮김 셋이면 뒤의 간격은 앞 옮김이 끝난 자리에서 잰다
            bool& flag;
            bool geo;
            ~GeoMark() { if (geo) flag = true; }
        } geoMark{geoBefore, v.kind == variants::VarKind::DeckParam &&
                                 (v.param == variants::Param::Move || v.param == variants::Param::Rotate || v.param == variants::Param::Gap)};
        if (v.kind == variants::VarKind::MorphBasis) {
            auto bi = bases.find(v.name);
            if (bi == bases.end() || !bi->second) continue;   // 짝 없는 기저는 부르기가 말했다
            const auto& b = *bi->second;
            std::set<int> pids;
            bool allPids = true;
            for (long long p : b.head.pids) {
                if (pidOk(who + "(기저 pids)", p)) pids.insert(static_cast<int>(p));
                else allPids = false;
            }
            if (!allPids) continue;
            bool follows = true;
            for (int p : pids) {
                const std::string w = followWhy(p, false);
                if (!w.empty()) { bad("follow_refused", who + " — " + w); follows = false; }
            }
            if (!follows) continue;
            const std::set<int> own = nodesOfPids(pids);
            std::vector<long long> missing, outside;
            for (size_t i = 0; i < b.field.node.size(); ++i) {
                const long long n = b.field.node[i];
                if (n > std::numeric_limits<int>::max() || !baseMesh_.getNode(static_cast<int>(n))) { missing.push_back(n); continue; }
                const bool moves = b.field.disp[3 * i] != 0 || b.field.disp[3 * i + 1] != 0 || b.field.disp[3 * i + 2] != 0;
                if (moves && !own.count(static_cast<int>(n))) outside.push_back(n);
            }
            if (!missing.empty())
                bad("basis_node_missing", who + " — 기저 변위장의 절점 " + idList(missing) + " 가 주 덱에 없다(이 덱의 기저가 아니거나 절점이 인클루드 안이다)");
            if (!outside.empty())
                bad("basis_outside_pids", who + " — 기저가 pids(" + idList(b.head.pids) + ") 밖 절점 " + idList(outside) +
                                              " 을 옮긴다 — 거절한다(사용자 결정 12-12 「묻는 것 여덟」 7)");
            continue;
        }
        std::set<int> pids;
        bool targetsOk = true;
        for (long long p : v.target.ids)
            if (v.target.kind == variants::Target::Kind::Pid || v.target.kind == variants::Target::Kind::Pids) {
                if (pidOk(who, p)) pids.insert(static_cast<int>(p));
                else targetsOk = false;
            }
        switch (v.param) {
            case variants::Param::ShellT: {
                std::set<int> secs;
                if (v.target.kind == variants::Target::Kind::SectionId) {
                    const int sec = static_cast<int>(v.target.ids[0]);
                    for (const auto& [pid, part] : baseMesh_.parts)
                        if (part.sectionId == sec && elemCount.count(pid)) pids.insert(pid);
                    if (pids.empty()) { bad("target_missing", who + " — SECID " + std::to_string(sec) + " 를 쓰는 파트(요소가 있는)가 주 덱에 없다"); break; }
                    facts.secid[v.name] = sec;
                    secs.insert(sec);
                } else if (!targetsOk) {
                    break;
                }
                bool ok = true;
                for (int p : pids) {
                    auto it = baseMesh_.parts.find(p);
                    if (it == baseMesh_.parts.end() || it->second.sectionId <= 0) {
                        bad("shell_t_section", who + " — PID " + std::to_string(p) + " 의 *PART(섹션)를 주 덱에서 찾지 못했다");
                        ok = false;
                        continue;
                    }
                    secs.insert(it->second.sectionId);
                    // 요소 꼴 — 셸(4 절점 · 3 절점)만. 두께 셸 · 솔리드는 절점 자리가 두께다
                    bool shell = true;
                    for (const auto& [eid, e] : baseMesh_.elements)
                        if (e.partId == p && (e.type != ElementType::QUAD4 || baseMesh_.thickShellIds.count(eid))) { shell = false; break; }
                    if (!shell) { bad("shell_t_not_shell", who + " — PID " + std::to_string(p) + " 는 셸만 든 파트가 아니다(두께 셸 · 솔리드는 절점 자리가 두께다)"); ok = false; }
                    // 요소 두께 카드 — 섹션 두께를 덮는다(Vol_I *ELEMENT_SHELL 주석)
                    long long thick = 0;
                    forEachGridCard(rawLines_, baseMesh_, [&](const GridCard& c) {
                        if (c.family != ElemFamily::SHELL || !c.thicknessCard || deckscan::fieldInt(c.f, 1) != p) return;
                        for (const double t : shellCardThickness(rawLines_, c))
                            if (t != 0.0) { ++thick; break; }   // 못 읽는 칸(NaN)도 0 이라 단정하지 않는다
                    });
                    if (thick) {
                        bad("shell_t_element_thickness", who + " — PID " + std::to_string(p) + " 셸 " + std::to_string(thick) +
                                                             " 개가 요소마다 두께(*ELEMENT_SHELL_THICKNESS · _BETA · _MCID)를 싣는다 — 섹션 두께가 먹지 않는다");
                        ok = false;
                    }
                }
                for (int sec : secs) {
                    std::array<double, 4> t{};
                    std::array<bool, 4> given{};
                    std::string why;
                    if (!readShellSectionT(sec, t, given, why)) { bad("shell_t_section", who + " — " + why); ok = false; continue; }
                    if (t[1] != t[0] || t[2] != t[0] || t[3] != t[0]) {
                        bad("shell_t_nonuniform", who + " — SECID " + std::to_string(sec) + " 의 T1 ~ T4(" + num(t[0]) + " · " + num(t[1]) + " · " + num(t[2]) +
                                                      " · " + num(t[3]) + ")가 고르지 않다 — 두께 하나로 바꿀 수 없다");
                        ok = false;
                    }
                }
                // 후보와 무관한 거절은 여기서(사용자 결정 12-19 D14) — 나눠 쓰는 섹션의 사본(G2)을 실제로 지어 보고 그 사본의 두께 칸을 읽는다(쉼표 꼴 섹션 묶음 …)
                if (ok && v.target.kind != variants::Target::Kind::SectionId) {
                    ModelAssembler probe = *this;
                    std::map<int, int> before;
                    for (int p : pids) before[p] = probe.baseMesh_.parts[p].sectionId;
                    if (!probe.moveToSectionCopies(pids, "deck_variants", true, {})) {
                        bad("shell_t_section", who + " — " + probe.errorMessage_);
                        ok = false;
                    } else {
                        for (int p : pids) {
                            const int now = probe.baseMesh_.parts[p].sectionId;
                            if (now == before[p]) continue;
                            std::array<double, 4> t{};
                            std::array<bool, 4> given{};
                            std::string why;
                            if (!probe.readShellSectionT(now, t, given, why)) { bad("shell_t_section", who + " — 섹션 사본 " + why); ok = false; break; }
                        }
                    }
                }
                if (ok) facts.pids[v.name] = std::vector<int>(pids.begin(), pids.end());
                break;
            }
            case variants::Param::Friction: {
                std::vector<int> hit;
                for (size_t k = 0; k < contacts.size(); ++k) {
                    const auto& c = contacts[k];
                    if (v.target.kind == variants::Target::Kind::ContactId) {
                        if (c.hasId && c.idCid == v.target.ids[0]) hit.push_back(static_cast<int>(k));
                    } else {
                        auto trim = [](std::string s) {
                            s.erase(0, s.find_first_not_of(" \t"));
                            s.erase(s.find_last_not_of(" \t\r") + 1);
                            return s;
                        };
                        const std::string title = c.hasId ? trim(c.idTitle) : c.hasTitle ? trim(c.title) : std::string();
                        if (!title.empty() && title == v.target.title) hit.push_back(static_cast<int>(k));
                    }
                }
                if (hit.empty()) {
                    bool inIncl = false;
                    for (const auto& f : incl_.files)
                        for (const auto& c : ct_parseContacts(f.lines))
                            inIncl = inIncl || (v.target.kind == variants::Target::Kind::ContactId ? (c.hasId && c.idCid == v.target.ids[0])
                                                                                                    : (c.idTitle.find(v.target.title) != std::string::npos));
                    bad(inIncl ? "target_in_include" : "target_missing",
                        who + " — 접촉 " + v.target.text + (inIncl ? " 이 인클루드 안에만 있다 — 주 덱만 고친다" : " 을 주 덱에서 찾지 못했다(_ID 의 CID · 제목으로 찾는다)"));
                    break;
                }
                if (hit.size() > 1) { bad("contact_ambiguous", who + " — 접촉 " + v.target.text + " 이 " + std::to_string(hit.size()) + " 개다 — 하나만 가리키라"); break; }
                const auto& c = contacts[static_cast<size_t>(hit[0])];
                std::string type = c.type;
                // 묶는 접촉 — TIED 계열과 SPOTWELD(_WITH_TORSION · _CONSTRAINED_OFFSET — Vol_I 「TIED_SHELL_EDGE_TO_SURFACE or SPOTWELD」 같은 꼴)는 FS 가 마찰이 아니다
                // (사용자 결정 12-19 D9 · TIEBREAK 는 끊긴 뒤 마찰을 쓰므로 받는다)
                if (type.find("TIED") != std::string::npos || type.find("SPOTWELD") != std::string::npos) {
                    bad("friction_tied", who + " — 접촉 " + v.target.text + " 은 " + c.fullKeyword + " 다(묶는 접촉 — FS 가 마찰이 아니다)");
                    break;
                }
                if (c.cardLine[1] < 0) { bad("friction_card2", who + " — 접촉 " + v.target.text + " 에 Card 2 가 없다"); break; }
                const std::string& l2 = rawLines_[static_cast<size_t>(c.cardLine[1])];
                size_t kwl = static_cast<size_t>(std::max(0, c.cardLine[0]));   // 그 접촉의 키워드 줄(`+` 꼴은 키워드 줄이 말한다 · 적대적 검토 12-19 #10)
                while (kwl > 0 && !deckscan::isKeywordLine(rawLines_[kwl])) --kwl;
                if (l2.find(',') != std::string::npos || keywordFieldWidth(rawLines_[kwl], deckFw) == 20 || deckFw == 20) {
                    bad("friction_format", who + " — 접촉 " + v.target.text + " 의 카드가 쉼표 꼴 · 20 칸 꼴이다 — 이 op 은 10 칸 고정폭만 고쳐 쓴다");
                    break;
                }
                if (c.fs < 0 || c.fs == 2) {
                    bad("friction_special", who + " — 접촉 " + v.target.text + " 의 FS 가 " + num(c.fs) +
                                                " 이다(Vol_I — -1 파트 마찰 · -2 마찰 표 · 2 압력 표) — 마찰 계수로 바꾸면 마찰 모델이 바뀐다");
                    break;
                }
                facts.contactIndex[v.name] = hit[0];
                break;
            }
            case variants::Param::AddMass: {
                if (!targetsOk) break;
                const int p = *pids.begin();
                auto it = massPid.find(p);
                if (it != massPid.end()) {
                    bad("add_mass_existing", who + " — PID " + std::to_string(p) + " 에 *ELEMENT_MASS_PART 가 이미 있다(" + it->second +
                                                 ") — 같은 PID 에 둘이면 마지막만 쓴다(Vol_I) · 앞 카드가 조용히 사라진다");
                    break;
                }
                facts.pids[v.name] = {p};
                break;
            }
            case variants::Param::Move:
            case variants::Param::Rotate: {
                if (!targetsOk) break;
                bool ok = true;
                for (int p : pids) {
                    const std::string w = followWhy(p, true);
                    if (!w.empty()) { bad("follow_refused", who + " — " + w); ok = false; }
                }
                if (!ok) break;
                if (v.param == variants::Param::Rotate && !rotateNoted) {
                    facts.notes.push_back({"rotate_axes", who + " — 돌리면 요소 카드의 _ORTHO 방향은 함께 돌리지만 재질 축(AOPT 의 전역 벡터) · *DEFINE_COORDINATE_* 는 그대로다"
                                                         "(이월 적용 transform 과 같은 경고)"});
                    rotateNoted = true;
                }
                facts.pids[v.name] = std::vector<int>(pids.begin(), pids.end());
                break;
            }
            case variants::Param::Gap: {
                std::set<int> other;
                bool ok = targetsOk;
                for (long long p : v.other.ids) {
                    if (pidOk(who + "(other)", p)) other.insert(static_cast<int>(p));
                    else ok = false;
                }
                if (!ok) break;
                for (int p : pids) {
                    const std::string w = followWhy(p, true);
                    if (!w.empty()) { bad("follow_refused", who + " — " + w); ok = false; }
                }
                if (!ok) break;
                const std::set<int> na = nodesOfPids(pids), nb = nodesOfPids(other);
                std::vector<int> common;
                std::set_intersection(na.begin(), na.end(), nb.begin(), nb.end(), std::back_inserter(common));
                if (!common.empty()) {
                    bad("gap_shared_nodes", who + " — 옮길 쪽과 상대가 절점 " + idList(common) + " 을 나눠 쓴다(붙어 있다) — 간격을 잴 수 없다");
                    break;
                }
                // 후보와 무관한 거절은 여기서(D14) — 겉면이 없는 쪽 · 그리고 이 간격 앞에 절점을 옮기는 것(모프 · 앞선 옮김)이 없으면 지금 간격의 잴 수 없음
                // (이미 파고듦 · 마주 보지 않음)은 어느 값이든 같다
                {
                    const GapSides gs = gapSides(baseMesh_, modifiedNodePositions_, pids, other);
                    if (gs.TA.empty() || gs.TB.empty()) {
                        bad("gap_surface", who + " — 겉면을 짓지 못했다(" + (gs.TA.empty() ? "옮길 쪽" : "상대") + " — 솔리드 · 셸 요소가 없다)");
                        break;
                    }
                    if (!hasMorph && !geoBefore) {
                        const Vector3D dir(v.direction[0], v.direction[1], v.direction[2]);
                        const GapMeasure m0 = measureGap(baseMesh_, modifiedNodePositions_, gs.TA, gs.TB, dir, gs.tol, pids, other);
                        if (m0.pierced) {
                            bad("gap_pierced", who + " — 옮길 쪽(PID " + idList(pids) + ")과 상대(PID " + idList(other) + ")가 이미 서로 파고든다 — 간격을 잴 수 없다");
                            break;
                        }
                        if (!m0.faced) {
                            bad("gap_not_facing", who + " — 방향 (" + num(v.direction[0]) + ", " + num(v.direction[1]) + ", " + num(v.direction[2]) + ") 으로 옮길 쪽(PID " +
                                                      idList(pids) + ") 앞에 상대(PID " + idList(other) + ")의 면이 없다 — 그 방향으로 마주 보지 않는다");
                            break;
                        }
                    }
                }
                facts.pids[v.name] = std::vector<int>(pids.begin(), pids.end());
                facts.other[v.name] = std::vector<int>(other.begin(), other.end());
                break;
            }
            case variants::Param::Mat: {
                if (!targetsOk) break;
                std::map<std::string, int> keys;
                std::string dbPath, why;
                if (!matdbNameKeys(keys, dbPath, why)) { bad("mat_db", who + " — " + why); break; }
                std::map<std::string, int> mk;
                std::vector<std::string> unknown;
                for (const auto& c : v.choices) {
                    std::string low = c.s;
                    for (auto& ch : low) ch = static_cast<char>(std::tolower(static_cast<unsigned char>(ch)));
                    auto it = keys.find(low);
                    if (it == keys.end()) unknown.push_back(c.s);
                    else mk[c.s] = it->second;
                }
                {
                    std::map<int, std::string> seenKey;   // 대소문자만 다른 두 고르기는 같은 재질 — 지문 둘이 덱 하나가 된다
                    bool dup = false;
                    for (const auto& [name, key] : mk) {
                        auto [it, fresh] = seenKey.emplace(key, name);
                        if (!fresh) { bad("mat_duplicate", who + " — 고르기 「" + it->second + "」 와 「" + name + "」 가 같은 재질이다(대소문자만 다르다)"); dup = true; }
                    }
                    if (dup) break;
                }
                if (!unknown.empty()) {
                    std::string l;
                    for (const auto& u : unknown) l += (l.empty() ? "" : " · ") + u;
                    bad("mat_unknown", who + " — 번들 재질 DB(" + dbPath + ")에 없는 이름 " + l + " — 이름은 글자 그대로(대소문자 무시) · `matdb list` 로 보십시오");
                    break;
                }
                bool ok = true;
                for (int p : pids) {
                    const std::string w = variantPartWhy(p);
                    if (!w.empty()) { bad("mat_part", who + " — " + w); ok = false; }
                }
                if (!ok) break;
                facts.matKey[v.name] = mk;
                facts.pids[v.name] = std::vector<int>(pids.begin(), pids.end());
                {
                    std::ifstream dbf(dbPath, std::ios::binary);
                    std::ostringstream ss;
                    ss << dbf.rdbuf();
                    facts.keyFiles.push_back({v.name, "material_db.json", util::sha256Hex(ss.str())});
                }
                break;
            }
            case variants::Param::Op: {
                // 경계 안 두 값(1/4 · 3/4 자리 — 정수면 반올림 · 같아지면 아래 · 위)으로 걸어 본다 — 처리 꼴 · 칸 · 대상이 덱과 맞나(후보마다 같은 까닭으로 거절되지
                // 않게), 그리고 두 덱이 달라야 한다(그 처리가 쓰지 않는 칸이면 값이 덱에 닿지 않는다 — 적대적 검토 12-19 #2 · 리더의 아는 키 표는 처리 꼴마다가
                // 아니라 하나라 다른 꼴의 칸 이름도 지나간다)
                double xs[2] = {v.lo + 0.25 * (v.hi - v.lo), v.lo + 0.75 * (v.hi - v.lo)};
                if (v.integer) {
                    xs[0] = std::floor(xs[0] + 0.5);
                    xs[1] = std::floor(xs[1] + 0.5);
                    if (xs[0] == xs[1]) { xs[0] = v.lo; xs[1] = v.hi; }
                }
                std::string keys[2];
                bool ok = true;
                for (int k = 0; k < 2 && ok; ++k) {
                    std::string yaml, why;
                    if (!variants::opYaml(v, xs[k], yaml, why)) { bad("op_schema", who + " — " + why); ok = false; break; }
                    ModelAssembler probe = *this;
                    if (!runOp(probe, yaml, facts.configDir, why)) {
                        bad("op_refused", who + " — " + why + "(값 " + variants::pyFloatRepr(xs[k]) + " 으로 걸어 봄)");
                        ok = false;
                        break;
                    }
                    keys[k] = probe.variantStateKey();
                }
                // op 칸이 가리키는 바깥 파일(글 값이 설정 폴더 기준으로 있는 파일이면 — dat_file …)의 내용 지문은 일괄 열쇠에 든다(그 파일이 바뀌면 다른 덱)
                for (const auto& [k, x] : v.op.obj) {
                    if (x.type != json::Value::Type::String || x.s.empty()) continue;
                    const std::string path = facts.configDir.empty() ? x.s : (x.s[0] == '/' ? x.s : facts.configDir + "/" + x.s);
                    std::ifstream fin(path, std::ios::binary);
                    if (!fin.is_open()) continue;
                    std::ostringstream ss;
                    ss << fin.rdbuf();
                    if (fin.bad()) continue;
                    facts.keyFiles.push_back({v.name, k + ":" + x.s, util::sha256Hex(ss.str())});
                }
                if (ok && keys[0] == keys[1])
                    bad("op_field_unused", who + " — op 칸 " + v.opField + " 를 " + variants::pyFloatRepr(xs[0]) + " · " + variants::pyFloatRepr(xs[1]) +
                                               " 으로 바꿔도 덱이 같다 — 그 처리(" + (v.op.get("type") ? v.op.get("type")->s : std::string("?")) + ")가 쓰지 않는 칸이다");
                break;
            }
            case variants::Param::None:
                break;
        }
    }
    // 같은 대상을 두 변수가 고치면 지목 꼴이 달라도(section:id 와 pid · contact:id 와 contact:title) 정의째 거절 — 덱과 대조한 실제 대상(두께 · 재질 · 질량은
    // 고칠 PID · 마찰은 접촉 차례)으로 견준다(사용자 결정 12-19 D5 — 같은 꼴만 견주던 정의 리더는 두 지문이 한 덱이 되는 것을 놓쳤다)
    for (size_t a = 0; a < vars.size(); ++a)
        for (size_t b = a + 1; b < vars.size(); ++b) {
            const auto& x = vars[a];
            const auto& y = vars[b];
            if (x.kind != variants::VarKind::DeckParam || y.kind != variants::VarKind::DeckParam || x.param != y.param) continue;
            bool clash = false;
            if (x.param == variants::Param::Friction) {
                auto i = facts.contactIndex.find(x.name), j = facts.contactIndex.find(y.name);
                clash = i != facts.contactIndex.end() && j != facts.contactIndex.end() && i->second == j->second;
            } else if (x.param == variants::Param::ShellT || x.param == variants::Param::Mat || x.param == variants::Param::AddMass) {
                auto i = facts.pids.find(x.name), j = facts.pids.find(y.name);
                if (i != facts.pids.end() && j != facts.pids.end())
                    for (int p : i->second) clash = clash || std::find(j->second.begin(), j->second.end(), p) != j->second.end();
            }
            if (clash)
                bad("target_clash", "변수 " + x.name + " 와 " + y.name + " 가 덱에서 같은 대상(" + x.target.text + " · " + y.target.text + ")의 " + variants::paramName(x.param) +
                                        " 를 고친다 — 하나만 두라(두 지문이 한 덱이 된다)");
        }
    return problems.size() == before;
}

bool ModelAssembler::variantApply(const variants::Edits& e, variants::Outcome& out) {
    out = variants::Outcome{};
    // 1) 모프 기저의 합 — 절점마다 Σ (값 − 기준) / Δ × 변위장(지금 자리에 더한다)
    const auto snap = orthoSnapshot();
    if (!e.morph.empty()) {
        for (const auto& [nid, d] : e.morph) {
            const Vector3D x = posOf(baseMesh_, modifiedNodePositions_, nid);
            modifiedNodePositions_[nid] = Vector3D(x.x + d[0], x.y + d[1], x.z + d[2]);
        }
        rotateOrthoSince(snap, "deck_variants");
    }
    if (!e.morphVars.empty()) {
        double mx = 0;
        long long moved = 0;
        for (const auto& [nid, d] : e.morph) {
            const double m = std::sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
            if (m > 0) ++moved;
            mx = std::max(mx, m);
        }
        std::string names;
        for (const auto& n : e.morphVars) names += (names.empty() ? "" : " · ") + n;
        out.changes.push_back(names + " — 기저 변위 절점 " + std::to_string(moved) + " · 최대 " + num(mx));
    }
    // 이웃과 나눠 쓰는 절점(follow — 옮기는 쪽을 따라간다) — 보고 한 줄
    auto sharedNote = [&](const std::set<int>& pids) {
        std::set<int> nodes;
        for (const auto& [eid, el] : baseMesh_.elements) {
            (void)eid;
            if (pids.count(el.partId)) baseMesh_.forEachElementNode(el, [&](int n) { nodes.insert(n); });
        }
        std::set<int> withPid;
        long long shared = 0;
        std::set<int> sharedNodes;
        for (const auto& [eid, el] : baseMesh_.elements) {
            (void)eid;
            if (pids.count(el.partId)) continue;
            bool touch = false;
            baseMesh_.forEachElementNode(el, [&](int n) {
                if (nodes.count(n)) { touch = true; sharedNodes.insert(n); }
            });
            if (touch) withPid.insert(el.partId);
        }
        shared = static_cast<long long>(sharedNodes.size());
        if (!shared) return std::string();
        return " · 이웃(PID " + idList(withPid) + ")과 나눠 쓰는 절점 " + std::to_string(shared) + " 은 함께 옮김(follow — 이웃 요소는 품질 관문)";
    };
    // 2) 옮김 — 정의 차례. 맞춘 간격은 모든 단계를 건 끝 자리에서 다시 잰다(아래 — D4)
    struct GapCheck { std::string var; std::set<int> pids, other; Vector3D dir; double amount, L; };
    std::vector<GapCheck> gapChecks;
    for (const auto& g : e.geo) {
        const std::set<int> pids(g.pids.begin(), g.pids.end());
        long long moved = 0;
        const Vector3D dir(g.dir[0], g.dir[1], g.dir[2]);
        if (g.kind == variants::Geo::Kind::Move) {
            if (!applyRigidTransform(pids, dir, 0.0, Vector3D(0, 0, 0), g.amount, &moved)) { out.why = g.var + " — " + errorMessage_; return false; }
            out.changes.push_back(g.var + " — PID " + idList(g.pids) + " 절점 " + std::to_string(moved) + " 을 (" + num(g.dir[0]) + ", " + num(g.dir[1]) + ", " +
                                  num(g.dir[2]) + ") 으로 " + num(g.amount) + " 옮김" + sharedNote(pids));
        } else if (g.kind == variants::Geo::Kind::Rotate) {
            const Vector3D piv(g.pivot[0], g.pivot[1], g.pivot[2]);
            if (!applyRigidTransform(pids, dir, g.amount, piv, 0.0, &moved)) { out.why = g.var + " — " + errorMessage_; return false; }
            out.changes.push_back(g.var + " — PID " + idList(g.pids) + " 절점 " + std::to_string(moved) + " 을 축 (" + num(g.dir[0]) + ", " + num(g.dir[1]) + ", " +
                                  num(g.dir[2]) + ") · 피벗 (" + num(g.pivot[0]) + ", " + num(g.pivot[1]) + ", " + num(g.pivot[2]) + ") 둘레로 " + num(g.amount) +
                                  "° 돌림" + sharedNote(pids));
        } else {
            const std::set<int> other(g.other.begin(), g.other.end());
            const GapSides gs = gapSides(baseMesh_, modifiedNodePositions_, pids, other);
            if (gs.TA.empty() || gs.TB.empty()) { out.why = g.var + " — 겉면을 짓지 못했다(" + (gs.TA.empty() ? "옮길 쪽" : "상대") + ")"; return false; }
            const GapMeasure m0 = measureGap(baseMesh_, modifiedNodePositions_, gs.TA, gs.TB, dir, gs.tol, pids, other);
            if (m0.pierced) { out.why = g.var + " — 옮길 쪽(PID " + idList(g.pids) + ")과 상대(PID " + idList(g.other) + ")가 이미 서로 파고든다 — 간격을 잴 수 없다"; return false; }
            if (!m0.faced) {
                out.why = g.var + " — 방향 (" + num(g.dir[0]) + ", " + num(g.dir[1]) + ", " + num(g.dir[2]) + ") 으로 옮길 쪽(PID " + idList(g.pids) +
                          ") 앞에 상대(PID " + idList(g.other) + ")의 면이 없다 — 그 방향으로 마주 보지 않는다";
                return false;
            }
            const double shift = m0.gap - g.amount;
            if (!applyRigidTransform(pids, dir, 0.0, Vector3D(0, 0, 0), shift, &moved)) { out.why = g.var + " — " + errorMessage_; return false; }
            const GapMeasure m1 = measureGap(baseMesh_, modifiedNodePositions_, gs.TA, gs.TB, dir, gs.tol, pids, other);   // 옮긴 뒤의 자리로 다시
            if (m1.pierced || !m1.faced || std::fabs(m1.gap - g.amount) > 1e-9 * gs.L + 1e-12) {
                std::string what;
                if (m1.pierced) what = "상대와 서로 파고든다";
                else if (!m1.faced) what = "마주 보는 면이 없어졌다";
                else if (shift < 0) what = "간격이 " + num(m1.gap) + " 이다 — 뒤로 물리자 감싼 상대의 뒤쪽 벽이 앞에 든다";
                else what = "간격이 " + num(m1.gap) + " 이다";
                out.why = g.var + " — 목표 간격 " + num(g.amount) + " 까지 옮겼더니(" + num(shift) + ") " + what + " · 이 값은 짓지 않는다";
                return false;
            }
            gapChecks.push_back({g.var, pids, other, dir, g.amount, gs.L});
            out.changes.push_back(g.var + " — PID " + idList(g.pids) + " 와 상대 PID " + idList(g.other) + " 의 간격 " + num(m0.gap) + " → " + num(g.amount) + "(방향 (" +
                                  num(g.dir[0]) + ", " + num(g.dir[1]) + ", " + num(g.dir[2]) + ") 으로 " + num(shift) + " 옮김 · 절점 " + std::to_string(moved) + ")" +
                                  sharedNote(pids));
        }
    }
    // 3) 셸 두께 — 대상 PID 가 나눠 쓰는 섹션이면 대상만 사본으로(G2) · 그 섹션의 T1(과 0 이 아닌 글이 있던 T2 ~ T4). op 칸보다 앞 — 초기응력 처리가 새 두께를
    //    본다(적대적 검토 12-19 #13)
    for (const auto& s : e.shellT) {
        std::set<int> secs;
        if (s.secid > 0) {
            secs.insert(s.secid);
        } else {
            std::map<int, int> before;
            for (int p : s.pids) before[p] = baseMesh_.parts[p].sectionId;
            if (!moveToSectionCopies(std::set<int>(s.pids.begin(), s.pids.end()), "deck_variants", true, {})) { out.why = s.var + " — " + errorMessage_; return false; }
            for (int p : s.pids) {
                const int now = baseMesh_.parts[p].sectionId;
                secs.insert(now);
                if (now != before[p]) out.expectPartSec[p] = now;
            }
        }
        std::string list;
        for (int sec : secs) {
            std::string why;
            if (!writeShellSectionT(sec, s.t, why)) { out.why = s.var + " — " + why; return false; }
            out.expectShellT[sec] = s.t;   // 값 그대로 쓴다(exactReal) — 되읽으면 같은 수여야 한다
            list += (list.empty() ? "" : " · ") + std::string("SECID ") + std::to_string(sec);
        }
        out.changes.push_back(s.var + " — PID " + idList(s.pids) + " 셸 두께 " + num(s.t) + "(" + list +
                              (out.expectPartSec.empty() ? std::string() : " — 나눠 쓰던 섹션은 대상만 새 SECID 사본으로") + ")");
    }
    // 4) 재질 — 대상 파트만 새 MID 로 옮겨 번들 DB 재질 카드(matdb 엔진 · op 칸 · 질량 카드보다 앞 — 엔진은 덧붙인 블록과 합쳐 읽고, 초기응력 처리는 새 재질을 본다)
    if (!e.mat.empty()) {
        const std::set<int> used = partGroupMids(rawLines_), defined = definedMaterialIds(rawLines_);
        for (int m : used)
            if (!defined.count(m)) out.baseDanglingMids.insert(m);
    }
    for (const auto& m : e.mat) {
        std::map<int, int> nm;
        std::string why;
        if (!variantMaterial(m.pids, m.dbKey, nm, why)) { out.why = m.var + " — " + why; return false; }
        std::string mids;
        for (const auto& [p, mid] : nm) {
            out.expectPartMid[p] = mid;
            mids += (mids.empty() ? "" : " · ") + std::to_string(p) + " → MID " + std::to_string(mid);
        }
        out.changes.push_back(m.var + " — 재질 " + m.name + "(번들 DB 열쇠 " + std::to_string(m.dbKey) + " · matdb) · PID " + mids);
    }
    // 5) op 칸 — 번호가 그대로인 처리 하나씩(정의 차례 · 옮김 · 두께 · 재질 다음)
    for (const auto& o : e.op) {
        std::string why;
        if (!runOp(*this, o.yaml, o.configDir, why)) { out.why = o.var + " — " + why; return false; }
        out.changes.push_back(o.var + " — op 칸 " + o.field + " = " + variants::pyFloatRepr(o.value));
    }
    // 간격 다시 재기 — 모든 단계(뒤 옮김 · op)를 건 끝 자리에서 목표와 다르면 그 후보 거절(사용자 결정 12-19 D4 「모든 단계를 건 끝 덱에서 간격을 다시 재어 목표와
    // 다르면 그 후보를 거절한다 — 정하신 차례(옮김 셋 → 두께 → 재질 → op)는 그대로이고 보고가 거짓이 되지 않는다.」)
    for (const auto& c : gapChecks) {
        const GapSides gs = gapSides(baseMesh_, modifiedNodePositions_, c.pids, c.other);
        const GapMeasure m = measureGap(baseMesh_, modifiedNodePositions_, gs.TA, gs.TB, c.dir, gs.tol, c.pids, c.other);
        if (m.pierced || !m.faced || std::fabs(m.gap - c.amount) > 1e-9 * std::max(c.L, gs.L) + 1e-12) {
            out.why = c.var + " — 모든 단계를 건 끝 자리에서 간격을 다시 재니 " +
                      (m.pierced ? std::string("서로 파고든다") : !m.faced ? std::string("마주 보는 면이 없다") : num(m.gap) + " 이다") + "(목표 " + num(c.amount) +
                      ") — 뒤 단계(정의 차례로 뒤의 옮김 · op)가 맞춘 간격을 바꿨다 · 이 후보는 짓지 않는다(사용자 결정 12-19 D4)";
            return false;
        }
    }
    // 옮긴 절점 · 최대 변위(모프 · 옮김 · op 칸이 끝난 자리)
    for (const auto& [nid, y] : modifiedNodePositions_) {
        const Node* n = baseMesh_.getNode(nid);
        if (!n) continue;
        const double d = (y - n->position).magnitude();
        out.expectPos[nid] = {y.x, y.y, y.z};
        if (d > 0) ++out.nodesMoved;
        out.maxDisp = std::max(out.maxDisp, d);
    }
    // 6) 접촉 FS — Card 2 첫 칸(10 칸 고정폭 · 사전 검사가 꼴을 보았다 · 값 그대로 쓸 수 없으면 거절)
    if (!e.friction.empty()) {
        const auto contacts = ct_parseContacts(rawLines_);
        for (const auto& f : e.friction) {
            if (f.contact < 0 || static_cast<size_t>(f.contact) >= contacts.size()) { out.why = f.var + " — 접촉 차례가 덱과 다르다(내부)"; return false; }
            const auto& c = contacts[static_cast<size_t>(f.contact)];
            std::string text;
            if (!variants::exactReal(f.fs, 10, text)) { out.why = f.var + " — FS " + variants::pyFloatRepr(f.fs) + " 를 10 칸에 값 그대로 쓸 수 없다"; return false; }
            if (!ct_setCardField(rawLines_, c, 1, 0, text)) { out.why = f.var + " — 접촉 Card 2 를 고치지 못했다"; return false; }
            out.expectFs[f.contact] = f.fs;
            std::string t = text;
            t.erase(0, t.find_first_not_of(' '));
            out.changes.push_back(f.var + " — 접촉 " + (c.hasId ? "ID " + std::to_string(c.idCid) : "#" + std::to_string(f.contact + 1)) + " FS " + num(c.fs) + " → " + t);
        }
    }
    // 7) 질량 — *ELEMENT_MASS_PART 한 장. 칸은 설명서 꼴 ID(I8) ADDMASS(F16)(Vol_I 160135-160207 · ElementCardLayout 정본 — i10 덱은 I10 F16 · LONG=Y 는
    //    20 · 20 · 쓰기의 넓히기는 *ELEMENT_* 를 건너뛴다 — 사용자 결정 12-19 D1). 0 이면 카드를 넣지 않는다(Vol_I — FINMASS 가 0 이면 ADDMASS 는 0 보다
    //    커야 한다)
    const int massFw = deckFieldWidth(rawLines_), massRw = realFieldWidth(massFw);
    for (const auto& m : e.mass) {
        if (!(m.mass > 0)) {
            out.changes.push_back(m.var + " — PID " + std::to_string(m.pid) + " 더할 질량 0 — 카드를 넣지 않았다");
            continue;
        }
        std::string text;
        if (!variants::exactReal(m.mass, massRw, text)) { out.why = m.var + " — ADDMASS " + variants::pyFloatRepr(m.mass) + " 를 " + std::to_string(massRw) + " 칸에 값 그대로 쓸 수 없다"; return false; }
        char pid[32];
        std::snprintf(pid, sizeof pid, "%*d", massFw, m.pid);
        std::string head = "$#";
        head += std::string(static_cast<size_t>(std::max(0, massFw - 4)), ' ') + "id";
        head += std::string(static_cast<size_t>(std::max(0, massRw - 7)), ' ') + "addmass";
        addedKeywordBlocks_.push_back("$\n$ === deck_variants — " + m.var + " ===\n*ELEMENT_MASS_PART\n" + head + "\n" + std::string(pid) + text + "\n");
        out.expectMass[m.pid] = m.mass;
        std::string t = text;
        t.erase(0, t.find_first_not_of(' '));
        out.changes.push_back(m.var + " — *ELEMENT_MASS_PART PID " + std::to_string(m.pid) + " ADDMASS " + t);
    }
    return true;
}

// 이 모델의 편집 상태 지문 — 옮긴 절점 · 쌓인 초기응력(op 칸이 덱을 바꾸나 견준다)
std::string ModelAssembler::variantStateKey() const {
    std::string s;
    char b[96];
    for (const auto& [nid, y] : modifiedNodePositions_) {
        std::snprintf(b, sizeof b, "%d %.17g %.17g %.17g\n", nid, y.x, y.y, y.z);
        s += b;
    }
    for (const auto& r : accumulatedResults_) {
        std::snprintf(b, sizeof b, "e%d %.17g %.17g %.17g\n", r.elementId, r.vonMisesStress, r.maxPrincipalStress, r.minPrincipalStress);
        s += b;
    }
    return util::sha256Hex(s);
}

bool ModelAssembler::variantVerify(const std::string& deckPath, variants::Outcome& out) const {
    Mesh after;
    try {
        KFileReader reader;
        after = reader.readFile(deckPath);
    } catch (const std::exception& ex) {
        out.why = "쓴 덱을 되읽지 못했다: " + std::string(ex.what());
        return false;
    }
    // 번호 집합 · 연결 — 절점 · 요소 번호와 요소의 PID · 절점이 기준과 같다
    if (after.nodes.size() != baseMesh_.nodes.size() || after.elements.size() != baseMesh_.elements.size()) {
        out.why = "되읽은 절점 · 요소 수가 기준과 다르다(절점 " + std::to_string(baseMesh_.nodes.size()) + " → " + std::to_string(after.nodes.size()) + " · 요소 " +
                  std::to_string(baseMesh_.elements.size()) + " → " + std::to_string(after.elements.size()) + ")";
        return false;
    }
    for (const auto& [nid, n] : baseMesh_.nodes) {
        (void)n;
        if (!after.nodes.count(nid)) { out.why = "되읽은 덱에 절점 " + std::to_string(nid) + " 이 없다"; return false; }
    }
    for (const auto& [eid, e] : baseMesh_.elements) {
        auto it = after.elements.find(eid);
        if (it == after.elements.end() || it->second.partId != e.partId) { out.why = "되읽은 덱의 요소 " + std::to_string(eid) + " 이 기준과 다르다(없음 · PID)"; return false; }
        std::vector<int> a, b;
        baseMesh_.forEachElementNode(e, [&](int n) { a.push_back(n); });
        after.forEachElementNode(it->second, [&](int n) { b.push_back(n); });
        if (a != b) { out.why = "되읽은 덱의 요소 " + std::to_string(eid) + " 의 절점이 기준과 다르다"; return false; }
    }
    // 자리 — 옮긴 절점은 기대 자리 · 나머지는 기준 그대로(칸 글의 반올림 안). 공차 — 덱 대각의 1e-6 과 그 자리 크기의 1e-8(쓰는 글은 유효숫자 10 — 원점에서 먼 덱의
    // 반올림이 대각 공차를 넘던 것 · 사용자 결정 12-19 D12) 가운데 큰 것
    auto [b0, b1] = baseMesh_.getBoundingBox();
    const double tol = 1e-6 * std::max(1.0, (b1 - b0).magnitude());
    long long off = 0;
    int firstOff = 0;
    double firstTol = tol;
    for (const auto& [nid, n] : baseMesh_.nodes) {
        auto ex = out.expectPos.find(nid);
        const Vector3D want = ex != out.expectPos.end() ? Vector3D(ex->second[0], ex->second[1], ex->second[2]) : n.position;
        const double tn = std::max(tol, 1e-8 * std::max({std::fabs(want.x), std::fabs(want.y), std::fabs(want.z)}));
        const double dev = (after.nodes.at(nid).position - want).magnitude();
        if (!(dev <= tn)) {   // NaN 도 어긋남이다
            if (!off) { firstOff = nid; firstTol = tn; }
            ++off;
        }
    }
    if (off) { out.why = "되읽은 절점 " + std::to_string(off) + " 개가 기대 자리와 다르다(첫 절점 " + std::to_string(firstOff) + " · 공차 " + num(firstTol) + ")"; return false; }
    // 품질 관문 — 옮긴 절점에 닿는 요소
    out.checked = out.inverted = out.flipped = 0;
    out.hasRatio = false;
    out.minRatio = 0;
    out.cornerOnly = 0;
    out.flat = 0;
    long long lowRatio = 0, midOut = 0, unmeasured = 0;
    int firstMid = 0, firstUnmeasured = 0;
    double firstMidT = 0;
    auto posAfter = [&](int n) {   // 고친 자리(메모리의 기대 자리 — 칸 글의 반올림 앞)
        auto it = out.expectPos.find(n);
        if (it != out.expectPos.end()) return Vector3D(it->second[0], it->second[1], it->second[2]);
        const Node* nd = baseMesh_.getNode(n);
        return nd ? nd->position : Vector3D(0, 0, 0);
    };
    if (!out.expectPos.empty()) {
        for (const auto& [eid, e] : baseMesh_.elements) {
            // 닿음은 요소의 절점 전부로(2차 중간절점 포함 — 적대적 검토 12-19 #12) · 관문 셈은 코너로 — 중간절점만 옮긴 2차 요소는 코너로만 잰 수(cornerOnly)로 말한다
            bool touchCorner = false, touchAny = false;
            for (int i = 0; i < 8 && !touchCorner; ++i) touchCorner = out.expectPos.count(e.nodeIds[static_cast<size_t>(i)]) > 0;
            baseMesh_.forEachElementNode(e, [&](int n) { touchAny = touchAny || out.expectPos.count(n) > 0; });
            if (!touchAny) continue;
            const bool second = baseMesh_.solidAllNodes.count(eid) > 0 || baseMesh_.shellMidNodes.count(eid) > 0;
            if (second) {
                bool midMoved = false;
                baseMesh_.forEachElementNode(e, [&](int n) {
                    bool corner = false;
                    for (int i = 0; i < 8; ++i) corner = corner || e.nodeIds[static_cast<size_t>(i)] == n;
                    if (!corner && out.expectPos.count(n)) midMoved = true;
                });
                if (midMoved) ++out.cornerOnly;
            }
            std::array<Vector3D, 8> cb, ca;
            if (!cornersOf(baseMesh_, e, nullptr, cb) || !cornersOf(after, after.elements.at(eid), nullptr, ca)) continue;
            ++out.checked;
            if (!touchCorner) continue;   // 코너가 그대로면 코너 셈은 같다
            const bool shell = e.type == ElementType::QUAD4 && !baseMesh_.thickShellIds.count(eid);
            // 2차 요소 — 코너가 움직였는데 중간절점이 모서리의 1/4 ~ 3/4 밖에 남으면 거절(사용자 결정 12-19 D10 「코너가 움직였는데 중간절점이 모서리의 1/4 ~ 3/4 밖에
            // 남으면 그 후보를 거절하고 까닭을 말한다.」). 덱 차례가 모서리 표(topo::edgesOf)와 같은 꼴만 — 10 절점 사면체(N5 ~ N10) · 20 절점 육면체(N9 ~ N20 ·
            // convert hex20 과 같은 차례) · 8 절점 사각 셸(N5 ~ N8)
            if (second) {
                std::vector<int> cn, mn;
                const std::vector<std::pair<int, int>>* E = nullptr;
                if (const auto* all = baseMesh_.allNodesOf(eid)) {
                    if (all->size() == 10 && e.type == ElementType::TET10) { E = &topo::edgesOf(ElementType::TET4); cn.assign(all->begin(), all->begin() + 4); mn.assign(all->begin() + 4, all->end()); }
                    else if (all->size() == 20 && (e.type == ElementType::HEX20 || e.type == ElementType::HEX8)) { E = &topo::edgesOf(ElementType::HEX8); cn.assign(all->begin(), all->begin() + 8); mn.assign(all->begin() + 8, all->end()); }
                } else if (shell) {
                    auto it = baseMesh_.shellMidNodes.find(eid);
                    std::set<int> u(e.nodeIds.begin(), e.nodeIds.begin() + 4);
                    if (it != baseMesh_.shellMidNodes.end() && u.size() == 4) {
                        E = &topo::edgesOf(ElementType::QUAD4);
                        cn.assign(e.nodeIds.begin(), e.nodeIds.begin() + 4);
                        mn.assign(it->second.begin(), it->second.end());
                    }
                }
                for (size_t k = 0; E && k < E->size() && k < mn.size(); ++k) {
                    const int na = cn[static_cast<size_t>((*E)[k].first)], nb = cn[static_cast<size_t>((*E)[k].second)], m = mn[k];
                    if (m <= 0 || na <= 0 || nb <= 0 || (!out.expectPos.count(na) && !out.expectPos.count(nb))) continue;
                    const Vector3D pa = posAfter(na), ab = posAfter(nb) - pa;
                    const double l2 = ab.dot(ab);
                    if (!(l2 > 0)) continue;
                    const double t = (posAfter(m) - pa).dot(ab) / l2;
                    if (!(t >= 0.25 && t <= 0.75)) {
                        if (!midOut) { firstMid = eid; firstMidT = t; }
                        ++midOut;
                        break;
                    }
                }
            }
            // min_ratio — 고친 자리와 기준 자리의 모서리 사면체 부피 몫(셸은 꼭짓점 외적 몫). 강체로 옮긴 셸(코너 사이 거리 그대로)은 넓이 법선이 같은 쪽(내적 > 0)일
            // 때만 1 — 90° 넘게 돌린 셸 · 제 평면에서 거울로 뒤집은 셸은 몫을 잰다(사용자 결정 12-19 Q-b). 솔리드의 0 에 붙은 모서리는 rSolidRatio 가 건넌다(물음 5) ·
            // 처음부터 납작한 요소는 수만 센다(물음 6)
            {
                std::array<int, 8> n8{};
                for (size_t k = 0; k < 8; ++k) n8[k] = e.nodeIds[k];
                double ratio = 0;
                RMeasure measured = RMeasure::Unmeasured;
                if (shell) {
                    std::vector<int> u;
                    for (size_t k = 0; k < 4; ++k)
                        if (n8[k] > 0 && std::find(u.begin(), u.end(), n8[k]) == u.end()) u.push_back(n8[k]);
                    std::vector<Vector3D> pb, pa;
                    for (int n : u) {
                        pb.push_back(baseMesh_.getNode(n)->position);
                        pa.push_back(posAfter(n));
                    }
                    double dmax = 0, dev = 0;
                    for (size_t i = 0; i < pb.size(); ++i)
                        for (size_t j = i + 1; j < pb.size(); ++j) {
                            dmax = std::max(dmax, (pb[i] - pb[j]).magnitude());
                            dev = std::max(dev, std::fabs((pa[i] - pa[j]).magnitude() - (pb[i] - pb[j]).magnitude()));
                        }
                    const bool sameSide = pb.size() >= 3 && rShellNormal(pb).dot(rShellNormal(pa)) > 0;
                    if (sameSide && dev <= 1e-9 * std::max(dmax, 1e-300)) { ratio = 1.0; measured = RMeasure::Measured; }
                    else measured = rShellRatio(pb, pa, ratio);
                } else {
                    std::vector<int> slots;
                    const RForm f = rFormOf(n8, slots);
                    std::vector<Vector3D> pb, pa;
                    for (int sl : slots) {
                        pb.push_back(baseMesh_.getNode(n8[static_cast<size_t>(sl)])->position);
                        pa.push_back(posAfter(n8[static_cast<size_t>(sl)]));
                    }
                    measured = f == RForm::Unknown ? RMeasure::Unmeasured : rSolidRatio(f, pb, pa, ratio);
                }
                if (measured == RMeasure::Measured) {
                    out.minRatio = out.hasRatio ? std::min(out.minRatio, ratio) : ratio;
                    out.hasRatio = true;
                    if (ratio < kMinRatio) ++lowRatio;
                } else if (measured == RMeasure::Flat) {
                    ++out.flat;   // 처음부터 납작(부피 0) — 셈 밖에서 빼고 수만 싣는다(물음 6)
                } else {
                    // 셈 밖 — 꼴을 모르는 축퇴 꼴. 옮긴 코너에 닿는데 못 잰 요소는 못 본 것이라 그 후보를 거절한다(사용자 결정 12-19 RB 검토 Q1 「정본 꼴 가르기가 리더가 아는
                    // 쐐기 꼴을 다 재고, 그래도 셈 밖인 이웃(후보는 옮긴 절점에 닿는 요소)이 있으면 그 줄 · 후보를 거절한다 — 셈 밖은 못 본 것이다.」)
                    if (!unmeasured) firstUnmeasured = eid;
                    ++unmeasured;
                }
            }
            if (shell) {
                // 법선이 뒤집힌 셸 — 두 대각선의 외적 견줌(강체로 옮긴 셸도 — 90° 넘게 돌린 셸은 법선이 반대쪽이다 · Q-b)
                Vector3D nb, na;
                const bool okB = shellNormal(cb, nb), okA = shellNormal(ca, na);
                if (okB && (!okA || nb.dot(na) <= 0)) ++out.flipped;
                continue;
            }
            if (!isSolid(e.type)) continue;
            const Jac jb = solidJac(e, cb), ja = solidJac(e, ca);
            // 새로 뒤집혔나 — 칸 글의 반올림(자리 공차 tol)이 야코비안에 낼 수 있는 흔들림(tol × 요소 크기²)과 그 요소 야코비안 크기의 1e-9 가운데 큰 것을 잡음으로
            // 본다: 처음부터 0 에 붙은(납작한 · 축퇴) 요소는 반올림으로 부호가 바뀌어도 「새로」 가 아니다(말뭉치 — teardrop 끝의 납작한 육면체(야코비안 1e-15)가
            // 강체 이동만으로 「새로 뒤집힌 솔리드 32 개」 였다)
            double lmax = 0;
            for (size_t i = 0; i < 8; ++i)
                for (size_t j = i + 1; j < 8; ++j) lmax = std::max(lmax, (cb[i] - cb[j]).magnitude());
            const double tolJ = std::max(1e-9 * std::max(std::fabs(jb.mx), std::fabs(ja.mx)), tol * lmax * lmax);
            if (jb.mn > tolJ && !(ja.mn > tolJ)) ++out.inverted;
        }
        if (out.inverted || out.flipped || lowRatio || midOut || unmeasured) {
            std::string what;
            if (out.inverted) what += "새로 뒤집힌 솔리드 " + std::to_string(out.inverted) + " 개(야코비안 ≤ 0)";
            if (out.flipped) what += std::string(what.empty() ? "" : " · ") + "법선이 뒤집힌(넓이 0 포함) 셸 " + std::to_string(out.flipped) + " 개";
            if (lowRatio)
                what += std::string(what.empty() ? "" : " · ") + "min_ratio(모서리 사면체 부피의 뒤 ÷ 앞)가 0.2 아래인 요소 " + std::to_string(lowRatio) + " 개(가장 작은 몫 " +
                        num(out.minRatio) + " — 사용자 결정 12-19)";
            if (midOut)
                what += std::string(what.empty() ? "" : " · ") + "코너가 움직였는데 중간절점이 모서리의 1/4 ~ 3/4 밖에 남은 2차 요소 " + std::to_string(midOut) + " 개(첫 요소 " +
                        std::to_string(firstMid) + " · 모서리 위 자리 " + num(firstMidT) + " — 사용자 결정 12-19 D10)";
            if (unmeasured)
                what += std::string(what.empty() ? "" : " · ") + "옮긴 코너에 닿는데 min_ratio 를 잴 수 없는(셈 밖 — 꼴을 모르는 축퇴 꼴) 요소 " +
                        std::to_string(unmeasured) + " 개(첫 요소 " + std::to_string(firstUnmeasured) + " — 셈 밖은 못 본 것이다 · 사용자 결정 12-19 RB 검토 Q1)";
            out.why = "품질 관문 — " + what + " — 이 후보의 덱을 쓰지 않는다";
            return false;
        }
    }
    // 카드 값 — 섹션 두께 · 파트 SECID · 접촉 FS · 질량
    if (!out.expectShellT.empty() || !out.expectPartSec.empty() || !out.expectFs.empty() || !out.expectMass.empty() || !out.expectPartMid.empty()) {
        ModelAssembler chk;
        if (!chk.loadRawOnly(deckPath)) { out.why = "쓴 덱의 줄을 다시 읽지 못했다: " + chk.getErrorMessage(); return false; }
        for (const auto& [pid, sec] : out.expectPartSec) {
            auto it = after.parts.find(pid);
            if (it == after.parts.end() || it->second.sectionId != sec) { out.why = "되읽은 PID " + std::to_string(pid) + " 의 SECID 가 " + std::to_string(sec) + " 이 아니다"; return false; }
        }
        if (!out.expectPartMid.empty()) {
            const auto defined = definedMaterialIds(chk.rawLines_);
            for (const auto& [pid, mid] : out.expectPartMid) {
                auto it = after.parts.find(pid);
                if (it == after.parts.end() || it->second.materialId != mid || !defined.count(mid)) {
                    out.why = "되읽은 PID " + std::to_string(pid) + " 의 MID 가 " + std::to_string(mid) + " 이 아니거나 그 재질 카드가 없다";
                    return false;
                }
            }
            // 어느 *PART 묶음(옵션 *PART_* 포함)이 가리키는 MID 든 재질 카드가 있어야 한다(고치기 전부터 없던 것은 빼고 — 적대적 검토 12-19 #1)
            for (int m : partGroupMids(chk.rawLines_))
                if (!defined.count(m) && !out.baseDanglingMids.count(m)) {
                    out.why = "재질을 바꾼 뒤 *PART 가 가리키는 MID " + std::to_string(m) + " 의 재질 카드가 없다 — 이 후보의 덱을 쓰지 않는다";
                    return false;
                }
        }
        for (const auto& [sec, t] : out.expectShellT) {
            std::array<double, 4> got{};
            std::array<bool, 4> given{};
            std::string why;
            if (!chk.readShellSectionT(sec, got, given, why)) { out.why = "되읽은 덱의 " + why; return false; }
            for (double x : got)
                if (x != t) { out.why = "되읽은 SECID " + std::to_string(sec) + " 의 두께가 " + num(x) + " 이다(기대 " + num(t) + ")"; return false; }
        }
        if (!out.expectFs.empty()) {
            const auto cs = ct_parseContacts(chk.rawLines_);
            for (const auto& [k, fs] : out.expectFs) {
                if (static_cast<size_t>(k) >= cs.size() || cs[static_cast<size_t>(k)].fs != fs) {
                    out.why = "되읽은 접촉 #" + std::to_string(k + 1) + " 의 FS 가 기대(" + num(fs) + ")와 다르다";
                    return false;
                }
            }
        }
        if (!out.expectMass.empty()) {
            std::map<int, std::vector<double>> got;
            const auto& L = chk.rawLines_;
            const int fw = deckFieldWidth(L);
            for (size_t i = 0; i < L.size(); ++i) {
                if (!deckscan::isKeywordLine(L[i]) || deckscan::kwBare(deckscan::keywordToken(L[i])) != "*ELEMENT_MASS_PART") continue;
                for (size_t j = i + 1; j < L.size() && !deckscan::isKeywordLine(L[j]); ++j) {
                    if (!deckscan::isDataLine(L[j])) continue;
                    // 설명서 칸 자리 그대로 자른다(쉼표 줄만 쉼표로 — D1) — 낱말로 가르면 칸이 어긋난 카드도 맞게 읽혀 넓이 결함을 못 본다(적대적 검토 12-19 #4)
                    std::string id, am;
                    long long pid = 0;
                    double v = 0;
                    if (!massPartFields(L[i], L[j], fw, id, am) || !carryover::integralField(id, pid) || !carryover::realField(am, v)) { pid = -1; v = 0; }
                    got[static_cast<int>(pid)].push_back(v);
                }
            }
            for (const auto& [pid, m] : out.expectMass) {
                auto it = got.find(pid);
                if (it == got.end() || it->second.size() != 1 || it->second[0] != m) {
                    out.why = "되읽은 *ELEMENT_MASS_PART PID " + std::to_string(pid) + " 가 한 장 · ADDMASS " + num(m) + " 이 아니다";
                    return false;
                }
            }
        }
    }
    return true;
}

// 같은 지문으로 이미 있는 덱이 기준과 번호 · 연결이 같은 덱인가 — 비었거나 깨졌거나 다른 덱이면 false 와 까닭(부르는 쪽이 다시 짓는다 · 적대적 검토 12-19 #3)
bool ModelAssembler::variantSameShape(const std::string& deckPath, std::string& why) const {
    Mesh m;
    try {
        KFileReader reader;
        m = reader.readFile(deckPath);
    } catch (const std::exception& ex) {
        why = std::string("읽지 못했다(") + ex.what() + ")";
        return false;
    }
    if (m.nodes.size() != baseMesh_.nodes.size() || m.elements.size() != baseMesh_.elements.size()) {
        why = "절점 · 요소 수가 기준과 다르다";
        return false;
    }
    for (const auto& [eid, e] : baseMesh_.elements) {
        auto it = m.elements.find(eid);
        if (it == m.elements.end() || it->second.partId != e.partId) { why = "요소 " + std::to_string(eid) + " 가 기준과 다르다"; return false; }
        std::vector<int> a, b;
        baseMesh_.forEachElementNode(e, [&](int n) { a.push_back(n); });
        m.forEachElementNode(it->second, [&](int n) { b.push_back(n); });
        if (a != b) { why = "요소 " + std::to_string(eid) + " 의 절점이 기준과 다르다"; return false; }
    }
    return true;
}

}  // namespace KooRemapper
