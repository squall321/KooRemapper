// 10 절점 사면체의 중간절점이 매뉴얼 차례(topo::midEdgesOf)로 적혔는지 좌표로 가려 경고 글을 짓는다
#pragma once

#include <array>
#include <set>
#include <string>
#include <vector>

#include "core/Mesh.h"

namespace KooRemapper {
namespace midorder {

struct Tet10Order {
    size_t wrong = 0;   // 매뉴얼 차례가 아닌 요소 수(가릴 수 있는 것만)
    int first = 0;      // 그 첫 EID
};

// 요소 하나 — 절점 열의 자리 p(코너 넷 · 덱 차례의 중간절점 여섯)에서 중간절점 k 가 놓인 모서리 at[k](정본 표의 자리)를 찾는다.
// 가장 가까운 가운데까지가 둘째 가운데까지의 절반보다 가깝고(휜 모서리 · 납작한 요소는 여기서 빠진다) 여섯이 여섯 모서리에 하나씩일 때만 가린다
enum class Tet10At { Manual, Other, Unclear };   // 매뉴얼 차례 · 다른 차례 · 애매하다(at 은 그때도 가장 가까운 모서리다)
inline Tet10At tet10Edges(const std::vector<Vector3D>& p, std::array<size_t, 6>& at) {
    const auto& E = topo::midEdgesOf(ElementType::TET10);
    std::set<size_t> used;
    bool clear = true, manual = true;
    for (size_t k = 0; k < E.size(); ++k) {
        double best = -1, second = -1;
        at[k] = 0;
        for (size_t q = 0; q < E.size(); ++q) {
            const double d = ((p[static_cast<size_t>(E[q].first)] + p[static_cast<size_t>(E[q].second)]) * 0.5 - p[4 + k]).magnitude();
            if (best < 0 || d < best) { second = best; best = d; at[k] = q; }
            else if (second < 0 || d < second) second = d;
        }
        clear = clear && best < 0.5 * second;
        used.insert(at[k]);
        manual = manual && at[k] == k;
    }
    if (!clear || used.size() != E.size()) return Tet10At::Unclear;
    return manual ? Tet10At::Manual : Tet10At::Other;
}

// 매뉴얼 차례가 아닌 요소를 센다 — 애매한 요소 · 절점이 이 덱에 없는 요소는 세지 않는다
inline Tet10Order tet10Order(const Mesh& mesh) {
    Tet10Order r;
    std::array<size_t, 6> at{};
    for (const auto& [eid, all] : mesh.solidAllNodes) {
        if (all.size() != 10) continue;
        const Element* e = mesh.getElement(eid);
        if (!e || e->type != ElementType::TET10) continue;
        std::vector<Vector3D> p;
        for (int n : all)
            if (const Node* nd = mesh.getNode(n)) p.push_back(nd->position);
        if (p.size() != 10 || tet10Edges(p, at) != Tet10At::Other) continue;
        if (r.wrong == 0 || eid < r.first) r.first = eid;
        ++r.wrong;
    }
    return r;
}

// 경고 글 — 매뉴얼 차례가 아닌 요소가 없으면 빈 글. 셈은 그대로 매뉴얼 차례로 한다(2026-12-22)
inline std::string tet10OrderWarning(const Mesh& mesh) {
    const Tet10Order r = tet10Order(mesh);
    if (r.wrong == 0) return std::string();
    return "10 절점 사면체 " + std::to_string(r.wrong) + " 개(첫 EID " + std::to_string(r.first) + ")의 중간절점이 매뉴얼 차례(N8 = 2-4 · N9 = 3-4 · "
           "N10 = 1-4 모서리의 가운데)가 아니다 — LS-DYNA 가 음수 부피로 멈추거나 부피 · 질량을 30 % 적게 잡을 수 있다. 2026-12-22 앞 판의 "
           "convert · elform 이 이렇게 썼다. 1차 덱에서 다시 올리면 맞는 차례로 쓴다(이미 2차인 요소는 convert 가 그대로 둔다)";
}

}  // namespace midorder
}  // namespace KooRemapper
