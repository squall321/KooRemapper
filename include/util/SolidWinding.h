// 솔리드 요소의 감김(부호 있는 부피)을 뒤집는 절점 차례 바꿈의 정본 — map · replace 의 거울과 매핑 부호 맞추기가 함께 쓴다
#pragma once
// 왜 있나 (2026-12-22 · 사용자 결정). 거울(홀수 축)은 모든 솔리드의 부호 있는 부피를 뒤집는다. 예전엔 같은 코드 여섯 벌이 8 절점 육면체만
// 아래 · 위 네 절점을 맞바꿔, 20 절점 육면체 · 사면체 · 쐐기 · 피라미드 · 두께 셸이 rc 0 으로 음수 부피가 나갔다.
//   · 여덟 절점이 다 다른 육면체 — 아래 · 위 네 절점을 맞바꾼다(예전 그대로)
//   · 사면체 — N1 ↔ N2. 겹친 육면체(쐐기 · 피라미드) · 두께 셸 — N1 ↔ N2 · N3 ↔ N4 · N5 ↔ N6 · N7 ↔ N8: 겹친 칸의 꼴과 두께 셸의 층
//     차례(아래 N1 ~ N4 → 위 N5 ~ N8)가 그대로 남는다. 요소 축 1-2-4 의 x 만 뒤집혀 요소 기준 각(BETA)은 부호가 바뀐다
//   · 2차의 중간절점 — 새 모서리의 가운데에 있던 절점을 그 칸에(`topo::midEdgesOf`)

#include <array>
#include <string>
#include <vector>

#include "core/Mesh.h"
#include "parser/OrthoRotation.h"

namespace KooRemapper {
namespace winding {

// 새 칸 k 가 받을 옛 칸
inline std::array<int, 8> slots(const Mesh& m, const Element& e) {
    if (e.type == ElementType::TET4 || e.type == ElementType::TET10) return {1, 0, 2, 3, 4, 5, 6, 7};
    bool collapsed = e.type == ElementType::PENTA6 || m.thickShellIds.count(e.id) > 0;
    for (size_t i = 0; i < 8 && !collapsed; ++i)
        for (size_t j = i + 1; j < 8; ++j) collapsed = collapsed || e.nodeIds[i] == e.nodeIds[j];
    if (collapsed) return {1, 0, 3, 2, 5, 4, 7, 6};
    return {4, 5, 6, 7, 0, 1, 2, 3};
}

// 덱 차례 전체 절점의 중간절점 차례를 아는가(`topo::midEdgesOf`) — 10 절점 사면체와 20 절점 육면체. 27 · 64 절점과 20 절점 사면체(`_T20` · ELFORM 27)는 모른다
inline bool midOrderKnown(const Mesh& m, const Element& e, const std::vector<int>& all) {
    const Mesh::ElementVariant* v = m.variantOf(e.id);
    const auto ef = m.partSolidElform.find(e.partId);
    const bool cubicTet = (v && v->kw >= 0 && m.variantKeywords[static_cast<size_t>(v->kw)].find("_T20") != std::string::npos) ||
                          (ef != m.partSolidElform.end() && ef->second == 27);
    return e.type == ElementType::TET10 ? all.size() == 10 : all.size() == 20 && !cubicTet && e.type != ElementType::TET4;
}

// 이 요소를 바르게 뒤집을 수 없는 까닭 — 뒤집을 수 있으면 빈 글(셸은 감김이 부피가 아니라 법선이라 뒤집지 않는다 — 여기서도 빈 글)
inline std::string blocked(const Mesh& m, const Element& e) {
    if (e.type == ElementType::QUAD4) return std::string();
    const Mesh::ElementVariant* v = m.variantOf(e.id);
    const std::string kw = v && v->kw >= 0 ? m.variantKeywords[static_cast<size_t>(v->kw)] : std::string();
    if (const auto* all = m.allNodesOf(e.id); all && !midOrderKnown(m, e, *all))
        return std::to_string(all->size()) + " 절점 솔리드는 중간절점의 차례를 몰라 맞바꿀 수 없다";
    if (m.elementScalarNodes.count(e.id)) return kw + " 의 스칼라 절점(NS1 ~ NS8)은 절점 차례를 따라 함께 바꿔야 한다";
    if (kw.empty()) return std::string();
    double a[3] = {0, 0, 0}, d[3] = {0, 0, 0};
    if (m.thickShellIds.count(e.id)) {
        if (kw.find("_COMPOSITE") != std::string::npos) return kw + " 의 층 각(B)은 거울에서 부호가 바뀐다";
        if (!v->extra.empty() && (!ortho_rot::readTriple(v->extra[0], v->fw, a) || a[0] != 0.0)) return kw + " 의 각(BETA)은 거울에서 부호가 바뀐다";
    } else if (ortho_rot::isOrthoKeyword(kw) && v->extra.size() >= 2 && slots(m, e)[0] != 4) {
        if (!ortho_rot::readTriple(v->extra[0], v->fw, a) || !ortho_rot::readTriple(v->extra[1], v->fw, d) ||
            (a[0] != 0.0 && d[0] == 0.0 && d[1] == 0.0 && d[2] == 0.0))
            return kw + " 의 A1 = BETA(D 가 0)는 거울에서 부호가 바뀐다";
    }
    return std::string();
}

// 요소 하나를 뒤집는다(e 는 m 의 요소 · 부르는 쪽이 `blocked` 를 먼저 본다)
inline void flip(Mesh& m, Element& e) {
    if (e.type == ElementType::QUAD4) return;
    const std::array<int, 8> P = slots(m, e);
    if (auto it = m.solidAllNodes.find(e.id); it != m.solidAllNodes.end()) {
        std::vector<int>& all = it->second;
        const std::vector<int> old = all;
        const auto& E = topo::midEdgesOf(old.size() == 10 ? ElementType::TET10 : ElementType::HEX20);
        const size_t nc = old.size() - E.size();   // 코너 수 — 10 절점 4 · 20 절점 8
        for (size_t k = 0; k < nc; ++k) all[k] = old[static_cast<size_t>(P[k])];
        for (size_t k = 0; k < E.size(); ++k) {
            const int a = P[static_cast<size_t>(E[k].first)], b = P[static_cast<size_t>(E[k].second)];
            for (size_t q = 0; q < E.size(); ++q)
                if ((E[q].first == a && E[q].second == b) || (E[q].first == b && E[q].second == a)) all[nc + k] = old[nc + q];
        }
    }
    const std::array<int, 8> old = e.nodeIds;
    for (size_t k = 0; k < 8; ++k) e.nodeIds[k] = old[static_cast<size_t>(P[k])];
    // 원본 블록을 줄째 베끼는 요소는 쓰는 쪽(`KFileWriter::writeFileWithSource`)이 절점 칸을 새 차례로 바꿔 쓴다
    if (m.variantOf(e.id) || m.thickShellIds.count(e.id)) m.rewoundIds.insert(e.id);
}

// 메시의 솔리드 전부를 뒤집을 수 있나 — 못 하면 까닭(첫 EID · 수)
inline std::string refusal(const Mesh& m) {
    size_t n = 0;
    std::string first;
    for (const auto& [eid, e] : m.elements) {
        const std::string why = blocked(m, e);
        if (!why.empty() && n++ == 0) first = "EID " + std::to_string(eid) + " — " + why;
    }
    return n == 0 ? first : "거울(홀수 축)에 맞춰 절점 차례를 바꿀 수 없는 요소가 " + std::to_string(n) + " 개 있다(첫 " + first + ")";
}

// 메시의 솔리드 전부를 뒤집는다 — 하나라도 못 하면 아무것도 바꾸지 않고 까닭을 돌려준다
inline std::string flipAll(Mesh& m) {
    std::string why = refusal(m);
    if (why.empty())
        for (auto& [eid, e] : m.elements) flip(m, e);
    return why;
}

}  // namespace winding
}  // namespace KooRemapper
