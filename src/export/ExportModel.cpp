// 솔버 내보내기 가운데 모델의 꼴 표(코너 · 중간절점 변 · 면)와 찾기 — 덱을 읽어 채우는 쪽은 ExportModelBuild.cpp
#include "export/ExportModel.h"

#include "core/Element.h"   // topo::midEdgesOf — 덱의 중간절점 차례 정본

#include <algorithm>
#include <cmath>

namespace KooRemapper {
namespace solver_export {

// ── 요소 꼴 ─────────────────────────────────────────────────────────────────

const char* shapeName(Shape s) {
    switch (s) {
        case Shape::Point1: return "point1";
        case Shape::Line2:  return "line2";
        case Shape::Tri3:   return "tri3";
        case Shape::Tri6:   return "tri6";
        case Shape::Quad4:  return "quad4";
        case Shape::Quad8:  return "quad8";
        case Shape::Tet4:   return "tet4";
        case Shape::Tet10:  return "tet10";
        case Shape::Pyr5:   return "pyramid5";
        case Shape::Wedge6: return "wedge6";
        case Shape::Hex8:   return "hex8";
        case Shape::Hex20:  return "hex20";
        case Shape::Other:  return "other";
    }
    return "other";
}

int shapeCorners(Shape s) {
    switch (s) {
        case Shape::Point1: return 1;
        case Shape::Line2:  return 2;
        case Shape::Tri3: case Shape::Tri6: return 3;
        case Shape::Quad4: case Shape::Quad8: case Shape::Tet4: case Shape::Tet10: return 4;
        case Shape::Pyr5:   return 5;
        case Shape::Wedge6: return 6;
        case Shape::Hex8: case Shape::Hex20: return 8;
        case Shape::Other:  return 0;
    }
    return 0;
}

int shapeNodes(Shape s) { return shapeCorners(s) + static_cast<int>(midEdges(s).size()); }

const std::vector<std::pair<int, int>>& midEdges(Shape s) {
    static const std::vector<std::pair<int, int>> none = {}, tri = {{0, 1}, {1, 2}, {2, 0}};
    switch (s) {
        case Shape::Tri6:  return tri;
        case Shape::Quad8: return topo::midEdgesOf(ElementType::QUAD4);
        case Shape::Tet10: return topo::midEdgesOf(ElementType::TET10);
        case Shape::Hex20: return topo::midEdgesOf(ElementType::HEX20);
        default:           return none;
    }
}

std::vector<int> nodeOrder(Shape s, const std::vector<std::pair<int, int>>& targetEdges) {
    std::vector<int> order;
    const int c = shapeCorners(s);
    for (int k = 0; k < c; ++k) order.push_back(k);
    const auto& ours = midEdges(s);
    for (const auto& ed : targetEdges)
        for (size_t k = 0; k < ours.size(); ++k)
            if (std::minmax(ours[k].first, ours[k].second) == std::minmax(ed.first, ed.second)) order.push_back(c + static_cast<int>(k));
    return order;
}

const std::vector<int>& tet10BaseThenApex() {
    static const std::vector<int> v = nodeOrder(Shape::Tet10, {{0, 1}, {1, 2}, {2, 0}, {0, 3}, {1, 3}, {2, 3}});
    return v;
}

const std::vector<std::vector<int>>& shapeFaces(Shape s) {
    static const std::vector<std::vector<int>> none = {}, tet = {{0, 2, 1}, {0, 1, 3}, {1, 2, 3}, {2, 0, 3}},
        pyr = {{0, 3, 2, 1}, {0, 1, 4}, {1, 2, 4}, {2, 3, 4}, {3, 0, 4}},
        wedge = {{0, 2, 1}, {3, 4, 5}, {0, 1, 4, 3}, {1, 2, 5, 4}, {2, 0, 3, 5}},
        hex = {{0, 3, 2, 1}, {4, 5, 6, 7}, {0, 1, 5, 4}, {1, 2, 6, 5}, {2, 3, 7, 6}, {3, 0, 4, 7}};
    switch (s) {
        case Shape::Tet4: case Shape::Tet10: return tet;
        case Shape::Pyr5:   return pyr;
        case Shape::Wedge6: return wedge;
        case Shape::Hex8: case Shape::Hex20: return hex;
        default:            return none;
    }
}

// 면마다 사면체 둘(면의 두 삼각형과 첫 절점)의 부피를 더한다
double signedVolume(const Model& m, const Elem& e) {
    const int* n = m.nodesOf(e);
    const Node& o = *m.node(n[0]);
    auto from = [&](int k) { const Node& p = *m.node(n[k]); return std::array<double, 3>{{p.x - o.x, p.y - o.y, p.z - o.z}}; };
    double v = 0;
    for (const auto& f : shapeFaces(e.shape)) {
        const auto a = from(f[0]);
        for (size_t k = 1; k + 1 < f.size(); ++k) {
            const auto b = from(f[k]), c = from(f[k + 1]);
            v += (a[0] * (b[1] * c[2] - b[2] * c[1]) + a[1] * (b[2] * c[0] - b[0] * c[2]) + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6;
        }
    }
    return v;
}

bool meshDeck(const Model& m) {
    return std::none_of(m.deck.blocks.begin(), m.deck.blocks.end(), [](const Block& b) { return b.keyword.rfind("*PART", 0) == 0 || b.keyword.rfind("*SECTION_", 0) == 0 || b.keyword.rfind("*MAT_", 0) == 0; });
}

const char* familyName(Family f) {
    switch (f) {
        case Family::Solid:    return "solid";
        case Family::TShell:   return "tshell";
        case Family::Shell:    return "shell";
        case Family::Beam:     return "beam";
        case Family::Discrete: return "discrete";
        case Family::Mass:     return "mass";
        case Family::Seatbelt: return "seatbelt";
        case Family::Plotel:   return "plotel";
    }
    return "solid";
}

const char* analysisName(Analysis a) {
    static const char* const n[] = {"none", "explicit", "implicit static", "implicit dynamic", "eigenvalue", "thermal", "explicit-implicit mixed"};
    return n[static_cast<size_t>(a)];
}
const char* partKindName(PartKind k) { return k == PartKind::Glass ? "glass" : k == PartKind::Flow ? "flow" : "plain"; }

// 번호 찾기를 표로 — 요소마다 여덟 번씩 묻는다. 번호가 듬성하면 이분 찾기로 둔다
void Model::indexNodes() {
    nodeSlot.clear();
    if (nodes.empty()) return;
    const long long lo = nodes.front().id, span = static_cast<long long>(nodes.back().id) - lo + 1;
    if (span > 16LL * static_cast<long long>(nodes.size())) return;
    nodeSlot.assign(static_cast<size_t>(span), -1);
    for (size_t i = 0; i < nodes.size(); ++i) nodeSlot[static_cast<size_t>(nodes[i].id - lo)] = static_cast<int>(i);
}

const Node* Model::node(int id) const {
    if (!nodeSlot.empty()) {
        const long long o = static_cast<long long>(id) - nodes.front().id;
        const int s = o >= 0 && o < static_cast<long long>(nodeSlot.size()) ? nodeSlot[static_cast<size_t>(o)] : -1;
        return s < 0 ? nullptr : &nodes[static_cast<size_t>(s)];
    }
    const auto it = std::lower_bound(nodes.begin(), nodes.end(), id, [](const Node& n, int v) { return n.id < v; });
    return it != nodes.end() && it->id == id ? &*it : nullptr;
}

bool Model::shellThicknessOf(uint32_t ei, std::array<double, 4>& t) const {
    const auto own = shellThickness.find(ei);
    const std::array<double, 4>* own4 = own == shellThickness.end() ? nullptr : &own->second;
    std::array<double, 4> base{{0, 0, 0, 0}};
    const auto p = parts.find(elems[ei].pid);
    if (p != parts.end()) {
        if (p->second.composite) base.fill(p->second.compositeThickness);
        else if (const auto s = sections.find(p->second.secid); s != sections.end() && s->second.keyword == "*SECTION_SHELL") {
            base = s->second.t;
            for (size_t k = 1; k < 4; ++k) if (base[k] == 0) base[k] = base[0];   // 0 · 빈 칸은 T1(Vol_I *SECTION_SHELL T2 ~ T4)
        }
    }
    for (size_t k = 0; k < 4; ++k) t[k] = own4 && (*own4)[k] > 0 ? (*own4)[k] : base[k];   // 요소 카드의 0 은 섹션 두께(Vol_I *ELEMENT_SHELL 주석 1)
    const size_t n = static_cast<size_t>(shapeCorners(elems[ei].shape));
    if (n == 3) t[3] = t[2];
    for (size_t k = 0; k < std::max<size_t>(n, 1); ++k) if (!(t[k] > 0) || !std::isfinite(t[k])) return false;
    return true;
}

}  // namespace solver_export
}  // namespace KooRemapper
