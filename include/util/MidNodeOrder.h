// 10 절점 사면체의 중간절점이 매뉴얼 차례(topo::midEdgesOf)로 적혔는지 좌표로 가리고, 어긋난 것을 바로잡을 차례와 경고 글을 짓는다
#pragma once

#include <array>
#include <functional>
#include <string>
#include <vector>

#include "core/Mesh.h"

namespace KooRemapper {
namespace midorder {

enum class Tet10Kind {
    Manual,   // 매뉴얼 차례
    Tail,     // N8 ~ N10 만 어긋났다 — convert tet10 이 바로잡는다(2026-12-22 앞 판의 convert · elform 이 이렇게 썼다)
    Other,    // N5 ~ N7 도 어긋났다 — 바로잡지 않는다(어느 도구가 썼는지 모른다)
    Unknown   // 좌표로 가릴 수 없다(납작하거나 심하게 휘었거나 절점이 이 덱에 없다)
};

// 요소 하나 — 절점 열의 자리 p(코너 넷 · 덱 차례의 중간절점 여섯)에서 중간절점 k 가 놓인 모서리 at[k](정본 표의 자리)를 찾는다.
// 가장 가까운 가운데까지가 둘째 가운데까지의 절반보다 가깝고(휜 모서리 · 납작한 요소는 여기서 빠진다) 여섯이 여섯 모서리에 하나씩일 때만 가린다
enum class Tet10At { Manual, Other, Unclear };   // 매뉴얼 차례 · 다른 차례 · 애매하다(at 은 그때도 가장 가까운 모서리다)
template <class Points>
Tet10At tet10Edges(const Points& p, std::array<size_t, 6>& at) {
    const auto& E = topo::midEdgesOf(ElementType::TET10);
    std::array<bool, 6> used{};
    bool clear = true, manual = true;
    for (size_t k = 0; k < E.size(); ++k) {
        double best = -1, second = -1;
        at[k] = 0;
        for (size_t q = 0; q < E.size(); ++q) {
            const double d = ((p[static_cast<size_t>(E[q].first)] + p[static_cast<size_t>(E[q].second)]) * 0.5 - p[4 + k]).magnitude();
            if (best < 0 || d < best) { second = best; best = d; at[k] = q; }
            else if (second < 0 || d < second) second = d;
        }
        clear = clear && best < 0.5 * second && !used[at[k]];
        used[at[k]] = true;
        manual = manual && at[k] == k;
    }
    return !clear ? Tet10At::Unclear : manual ? Tet10At::Manual : Tet10At::Other;
}

// 한 요소(카드 차례 열 절점)의 차례. manual 을 주면 Tail 일 때 매뉴얼 차례의 열 절점을 담는다
inline Tet10Kind tet10Kind(const Mesh& mesh, const std::vector<int>& all, std::array<int, 10>* manual = nullptr) {
    if (all.size() != 10) return Tet10Kind::Unknown;
    std::array<Vector3D, 10> p;
    for (size_t i = 0; i < 10; ++i) {
        const Node* nd = mesh.getNode(all[i]);
        if (!nd) return Tet10Kind::Unknown;
        p[i] = nd->position;
    }
    std::array<size_t, 6> at{};
    if (tet10Edges(p, at) == Tet10At::Unclear) return Tet10Kind::Unknown;
    const bool head = at[0] == 0 && at[1] == 1 && at[2] == 2, tail = at[3] == 3 && at[4] == 4 && at[5] == 5;
    if (!head) return Tet10Kind::Other;
    if (tail) return Tet10Kind::Manual;
    if (manual) {
        for (size_t c = 0; c < 4; ++c) (*manual)[c] = all[c];
        for (size_t c = 0; c < 6; ++c) (*manual)[4 + at[c]] = all[4 + c];
    }
    return Tet10Kind::Tail;
}

struct Tet10Order {
    size_t wrong = 0;   // 매뉴얼 차례가 아닌 요소 수(가릴 수 있는 것만) — Tail · Other
    int first = 0;      // 그 첫 EID
    size_t other = 0;   // 그 가운데 N5 ~ N7 도 어긋난 것
    size_t unknown = 0;
    int firstUnknown = 0;
};

// 이 메시의 10 절점 사면체를 센다(use 를 주면 그 요소만)
inline Tet10Order tet10Order(const Mesh& mesh, const std::function<bool(const Element&)>& use = nullptr) {
    Tet10Order r;
    for (const auto& [eid, all] : mesh.solidAllNodes) {
        if (all.size() != 10) continue;
        const Element* e = mesh.getElement(eid);
        if (!e || e->type != ElementType::TET10 || (use && !use(*e))) continue;
        const Tet10Kind k = tet10Kind(mesh, all);
        if (k == Tet10Kind::Manual) continue;
        size_t& n = k == Tet10Kind::Unknown ? r.unknown : r.wrong;
        int& f = k == Tet10Kind::Unknown ? r.firstUnknown : r.first;
        if (n++ == 0 || eid < f) f = eid;
        if (k == Tet10Kind::Other) ++r.other;
    }
    return r;
}

// 고치는 길 — 뒤 세 절점만 어긋났으면 convert tet10, N5 ~ N7 도 어긋났으면 그 덱을 쓴 도구에서
inline std::string tet10OrderCure(const Tet10Order& r) {
    std::string s;
    if (r.wrong > r.other) s = "convert tet10 을 다시 돌리면 뒤 세 절점(N8 ~ N10)을 바로잡는다";
    if (r.other > 0)
        s += (s.empty() ? "" : " · ") + std::to_string(r.other) + " 개는 N5 ~ N7 도 어긋나 convert 가 고치지 않는다 — 그 덱을 쓴 도구에서 차례를 맞춘다";
    return s;
}

// 경고 글 — 매뉴얼 차례가 아닌 요소가 없으면 빈 글. 셈은 그대로 매뉴얼 차례로 한다(2026-12-22)
inline std::string tet10OrderWarning(const Tet10Order& r) {
    if (r.wrong == 0) return std::string();
    return "10 절점 사면체 " + std::to_string(r.wrong) + " 개(첫 EID " + std::to_string(r.first) + ")의 중간절점이 매뉴얼 차례(N8 = 2-4 · N9 = 3-4 · "
           "N10 = 1-4 모서리의 가운데)가 아니다 — LS-DYNA 가 음수 부피로 멈추거나 부피 · 질량을 30 % 적게 잡을 수 있다. 2026-12-22 앞 판의 "
           "convert · elform 이 이렇게 썼다. " + tet10OrderCure(r);
}
inline std::string tet10OrderWarning(const Mesh& mesh) { return tet10OrderWarning(tet10Order(mesh)); }
// 덱 파일(인클루드 닫힘까지)로 — 메시를 들지 않고 덱을 글로 고치는 단독 명령이 부른다. 못 읽는 덱은 빈 글(부른 명령이 제 말로 다룬다)
std::string tet10OrderWarning(const std::string& deckPath);

}  // namespace midorder
}  // namespace KooRemapper
