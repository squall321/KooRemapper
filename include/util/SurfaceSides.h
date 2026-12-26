// 솔리드의 자유면을 윗면 · 아랫면 · 옆면으로 가른다 — extract-surface(단독 · assemble)와 replace 의 simple_bent 가 같이 쓴다
#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <map>
#include <string>
#include <utility>
#include <vector>

#include "core/Element.h"
#include "core/Vector3D.h"

namespace KooRemapper {
namespace surfacesides {

// 한 요소만 가진 면(자유면) 하나
struct FreeFace {
    std::array<int, 4> winding{};
    Vector3D inside;     // 그 면을 가진 요소의 중심 — 면 꼭짓점 차례에 기대지 않고 법선을 바깥으로 맞춘다
    int pid = 0;
    ElementType type = ElementType::HEX8;
    int side = 0;        // classify 가 적는다 — 1 윗면(+z) · -1 아랫면(-z) · 0 옆면
};

// 요소의 중심(있는 절점의 평균)
template <class Nodes, class PosOf>
Vector3D centerOf(const Nodes& nodeIds, const PosOf& pos) {
    Vector3D c(0, 0, 0);
    int n = 0;
    for (int nid : nodeIds)
        if (nid > 0) { c += pos(nid); ++n; }
    return n ? c / static_cast<double>(n) : c;
}

// 45° 넘게 기울어 윗면과 옆면을 가르지 못한 파트 — 그 쪽을 보는 면을 모두 담았다
struct Tilted {
    int pid = 0, side = 0;
    size_t all = 0, steep = 0;   // 담은 면 · 그 가운데 축에서 45° 넘게 기운 면
};

// 바깥 법선과 이웃 면으로 가른다(2026-12-26 — 예전엔 면 중심이 요소 중심보다 높은지 부호만 봐, 0.001° 기운 판 · 사면체 메시의 옆면이 윗면 · 아랫면으로 나갔다).
//   ① 바깥 법선이 그 축과 45° 안인 면(offset 이 솔리드 원천의 면을 고르는 문턱과 같다)
//   ② 거기서 모서리로 이어져 그 쪽을 보는 면 — 직각(90° ± 15°)으로 꺾인 모서리는 판의 가장자리라 넘지 않는다. 45° 넘게 꺾인 모서리는 요소 중심보다
//      그 쪽에 놓인 면만 넘는다(예전 기준 — 비스듬한 끝벽을 거른다. 사면체는 면 중심의 높이가 모양을 말하지 않아 보지 않는다)
//   ③ 남은 면 가운데 이어진 무리가 반대쪽 면에 닿지 않는 것 — 도드라진 자리의 가파른 벽이다. 옆면은 윗면과 아랫면을 잇는 벽이다
//   ④ 그 쪽으로 가장 넓은 면이 남았거나 ① 이 한 장도 없으면 파트가 45° 넘게 기운 것이다 — 가르지 않고 그 쪽을 보는 면을 모두 담아 돌려준다(부르는 쪽이 말한다)
// 「그 쪽을 본다」 와 45° 에는 1° 를 비켜 둔다 — 좌표의 반올림으로 답이 갈리지 않게
template <class PosOf>
std::vector<Tilted> classify(std::vector<FreeFace>& faces, const PosOf& pos) {
    const double deg = 3.14159265358979323846 / 180.0;
    const double within45 = std::cos(44.0 * deg), square = std::cos(75.0 * deg), facing = std::sin(1.0 * deg);
    auto corners = [&](size_t i) {               // 겹친 꼭짓점을 걷은 꼭짓점 차례
        std::vector<int> c;
        for (int nid : faces[i].winding)
            if (nid > 0 && std::find(c.begin(), c.end(), nid) == c.end()) c.push_back(nid);
        return c;
    };
    using Edge = std::pair<int, int>;
    std::vector<Vector3D> n(faces.size());       // 바깥 단위 법선(넓이가 없는 면 · 셸은 0 — 셸은 바깥이 없다)
    std::vector<double> area(faces.size(), 0.0), rise(faces.size(), 0.0);   // rise — 요소 중심에서 면 중심으로 가는 방향의 z(사면체는 법선의 z)
    std::vector<std::pair<Edge, size_t>> edges;  // (모서리, 면) — 정렬해 이웃 면을 찾는다
    for (size_t i = 0; i < faces.size(); ++i) {
        const std::vector<int> c = corners(i);
        if (faces[i].type == ElementType::QUAD4 || c.size() < 3) continue;
        std::vector<Vector3D> p;
        Vector3D mid(0, 0, 0), a(0, 0, 0);
        for (int nid : c) { p.push_back(pos(nid)); mid += p.back(); }
        for (size_t k = 1; k + 1 < p.size(); ++k) a += (p[k] - p[0]).cross(p[k + 1] - p[0]) * 0.5;
        area[i] = a.magnitude();
        if (!(area[i] > 0.0)) continue;
        n[i] = a / area[i];
        const Vector3D out = mid / static_cast<double>(p.size()) - faces[i].inside;
        if (n[i].dot(out) < 0.0) n[i] = -n[i];
        const bool tet = faces[i].type == ElementType::TET4 || faces[i].type == ElementType::TET10;
        rise[i] = tet || !(out.magnitude() > 0.0) ? n[i].z : out.z / out.magnitude();
        for (size_t k = 0; k < c.size(); ++k) edges.push_back({std::minmax(c[k], c[(k + 1) % c.size()]), i});
    }
    std::sort(edges.begin(), edges.end());
    auto eachNeighbor = [&](size_t i, auto&& fn) {
        const std::vector<int> c = corners(i);
        for (size_t k = 0; k < c.size(); ++k) {
            const Edge e = std::minmax(c[k], c[(k + 1) % c.size()]);
            for (auto it = std::lower_bound(edges.begin(), edges.end(), std::make_pair(e, size_t{0})); it != edges.end() && it->first == e; ++it) fn(it->second);
        }
    };
    auto raised = [&](size_t i, int s) { return s * n[i].z >= facing && s * rise[i] >= facing; };
    std::map<std::pair<int, int>, size_t> firsts;   // (PID, 쪽) → ① 의 면 수
    for (const int s : {1, -1}) {
        std::vector<size_t> todo;
        for (size_t i = 0; i < faces.size(); ++i)
            if (s * n[i].z >= within45) { faces[i].side = s; ++firsts[{faces[i].pid, s}]; todo.push_back(i); }
        while (!todo.empty()) {
            const size_t i = todo.back();
            todo.pop_back();
            eachNeighbor(i, [&](size_t j) {
                const double turn = n[i].dot(n[j]);
                if (faces[j].side != 0 || s * n[j].z < facing || !(turn > within45 || (std::abs(turn) > square && raised(j, s)))) return;
                faces[j].side = s;
                todo.push_back(j);
            });
        }
    }
    std::vector<char> seen(faces.size(), 0);
    std::vector<std::pair<size_t, int>> more;       // ③ 이 담을 (면, 쪽) — 무리를 다 가른 뒤에 적는다
    for (size_t i0 = 0; i0 < faces.size(); ++i0) {
        if (faces[i0].side != 0 || seen[i0] || !(area[i0] > 0.0)) continue;
        std::vector<size_t> group{i0};
        seen[i0] = 1;
        bool up = false, down = false;              // 무리가 닿은 쪽
        for (size_t k = 0; k < group.size(); ++k)
            eachNeighbor(group[k], [&](size_t j) {
                if (faces[j].side > 0) up = true;
                else if (faces[j].side < 0) down = true;
                else if (!seen[j] && n[group[k]].dot(n[j]) > within45) { seen[j] = 1; group.push_back(j); }
            });
        for (size_t i : group) {
            if (!down && n[i].z >= facing) more.push_back({i, 1});
            if (!up && -n[i].z >= facing) more.push_back({i, -1});
        }
    }
    for (const auto& [i, s] : more) faces[i].side = s;
    std::vector<Tilted> out;
    for (const int s : {1, -1}) {
        struct Seen { double taken = 0.0, left = 0.0; };   // 위(아래)에서 본 넓이
        std::map<int, Seen> byPid;
        for (size_t i = 0; i < faces.size(); ++i)
            if (faces[i].side == s) byPid[faces[i].pid].taken += area[i] * std::abs(n[i].z);
            else if (raised(i, s)) byPid[faces[i].pid].left += area[i] * std::abs(n[i].z);
        for (const auto& [pid, seenArea] : byPid) {
            if (seenArea.left <= seenArea.taken && firsts.count({pid, s})) continue;
            Tilted t{pid, s, 0, 0};
            for (size_t i = 0; i < faces.size(); ++i) {
                if (faces[i].pid != pid || !(faces[i].side == s || raised(i, s))) continue;
                faces[i].side = s;
                ++t.all;
                t.steep += s * n[i].z < within45;
            }
            out.push_back(t);
        }
    }
    return out;
}

inline std::string tiltedText(const Tilted& t) {
    const std::string face = t.side > 0 ? "윗면" : "아랫면";
    return "PID " + std::to_string(t.pid) + " 은 z 축에서 45° 넘게 기운 파트라 " + face + "과 옆면을 가르지 못한다 — " +
           (t.side > 0 ? "위" : "아래") + "를 보는 면 " + std::to_string(t.all) + " 장을 모두 " + face + "으로 보았다(그 가운데 " +
           std::to_string(t.steep) + " 장이 45° 넘게 기울었다). 옆면을 빼려면 그 면이 z 축을 보게 세운 덱에서 뽑으십시오";
}

// 「자유면 28 장 — 윗면 8 · 아랫면 8 · 옆면 12」
inline std::string countText(const std::vector<FreeFace>& faces) {
    size_t up = 0, down = 0;
    for (const auto& f : faces) { up += f.side > 0; down += f.side < 0; }
    return "자유면 " + std::to_string(faces.size()) + " 장 — 윗면 " + std::to_string(up) + " · 아랫면 " + std::to_string(down) + " · 옆면 " +
           std::to_string(faces.size() - up - down);
}

// 위 · 아래 면이 하나도 없을 때 덧붙일 까닭 — 대상이 셸뿐이다(솔리드가 있으면 빈 글). way 는 그 자리의 다른 길
inline std::string shellOnlyText(const std::vector<FreeFace>& faces, const std::string& way = "") {
    if (faces.empty() || std::any_of(faces.begin(), faces.end(), [](const FreeFace& f) { return f.type != ElementType::QUAD4; })) return std::string();
    return " — 솔리드가 없다(셸 " + std::to_string(faces.size()) + " 장). 윗면 · 아랫면은 솔리드의 자유면에서 고른다" + (way.empty() ? "" : ". " + way);
}

}  // namespace surfacesides
}  // namespace KooRemapper
