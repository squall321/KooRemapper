// 솔리드 파트가 면으로 이어진 한 덩어리인지 보고 부피를 잰다 — iga 가 상자로 감싸기 전에 부른다
#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <numeric>
#include <utility>
#include <vector>

#include "core/Element.h"
#include "core/Vector3D.h"

namespace KooRemapper {
namespace solidshape {

// 면을 나눠 가진 요소들의 한 덩어리
struct Lump {
    size_t elements = 0;
    double volume = 0;
    Vector3D center{0, 0, 0};   // 부피로 무게를 둔 가운데
    int touch = 0;              // 다른 덩어리와 — 0 떨어져 있다 · 1 절점만 나눠 쓴다 · 2 변까지 나눠 쓴다
};

struct Report {
    std::vector<Lump> lumps;        // 부피가 큰 차례
    size_t oddEdges = 0;            // 겉면이 둘이 아닌 변
    std::vector<Vector3D> oddAt;    // 그 변의 가운데(앞의 셋)
    size_t crowdedFaces = 0;        // 요소 셋 이상이 나눠 쓰는 면
    size_t inverted = 0;            // 부피가 음수인 요소(절점 차례가 뒤집혔거나 접혔다)
    double volume = 0;              // 요소 부피(크기)의 합
    double enclosed = 0;            // 겉면(한 요소만 가진 면)이 감싼 부피
};

// 면의 꼭짓점 — 겹친 번호를 걷은 차례(삼각 면은 셋)
inline int corners(const std::array<int, 4>& f, std::array<int, 4>& out) {
    int n = 0;
    for (int v : f)
        if (std::find(out.begin(), out.begin() + n, v) == out.begin() + n) out[n++] = v;
    return n;
}

// pos(nid) — 절점의 지금 자리. 요소는 솔리드만 준다(부르는 쪽이 거른다)
template <class PosOf>
Report inspect(const std::vector<Element>& elems, const PosOf& pos) {
    Report r;
    if (elems.empty()) return r;
    struct FaceRef { std::array<int, 4> key; std::uint32_t elem; int face; };
    std::vector<FaceRef> faces;
    faces.reserve(elems.size() * 4);
    const Vector3D base = pos(elems[0].nodeIds[0]);   // 원점에서 먼 모델도 자릿수를 잃지 않게 옮겨 잰다
    // 기준점과 면이 이루는 뿔의 부피 — 네모 면은 가운데에서 나눠, 맞닿은 두 요소가 같은 값을 반대 부호로 센다
    auto cone = [&](const std::array<int, 4>& f) {
        std::array<int, 4> c{};
        const int n = corners(f, c);
        if (n < 3) return 0.0;
        std::array<Vector3D, 4> p;
        Vector3D mid(0, 0, 0);
        for (int i = 0; i < n; ++i) { p[i] = pos(c[i]) - base; mid += p[i]; }
        mid = mid / static_cast<double>(n);
        double v = 0;
        for (int i = 0; i < n; ++i) v += mid.dot(p[i].cross(p[(i + 1) % n]));
        return v / 6.0;
    };
    std::vector<double> vol(elems.size(), 0.0);
    for (std::uint32_t e = 0; e < elems.size(); ++e) {
        for (int fi : elems[e].getValidFaceIndices()) {
            const auto f = elems[e].getFaceNodeIds(fi);
            vol[e] += cone(f);
            faces.push_back({topo::faceKey(f), e, fi});
        }
        if (vol[e] < 0) ++r.inverted;
        r.volume += std::fabs(vol[e]);
    }
    std::sort(faces.begin(), faces.end(), [](const FaceRef& a, const FaceRef& b) { return a.key < b.key; });

    // 덩어리 — 면을 나눠 가진 요소를 잇는다. flip 은 위 요소와 절점 차례의 감김이 반대인가다(맞닿은 면을 같은 쪽으로 감았으면 하나가 뒤집혀 적혔다).
    // 부피의 부호로는 가르지 못한다 — 접힌 요소도 음수인데 그 겉면의 감김은 이웃과 맞다
    std::vector<std::uint32_t> up(elems.size());
    std::vector<char> flip(elems.size(), 0);
    std::iota(up.begin(), up.end(), 0u);
    auto root = [&](std::uint32_t a) {
        while (up[a] != a) { flip[a] ^= flip[up[a]]; up[a] = up[up[a]]; a = up[a]; }
        return a;
    };
    auto turned = [&](std::uint32_t a) { char t = 0; for (; up[a] != a; a = up[a]) t ^= flip[a]; return t; };
    auto sameWinding = [&](const FaceRef& x, const FaceRef& y) {
        std::array<int, 4> a{}, b{};
        const int n = corners(elems[x.elem].getFaceNodeIds(x.face), a);
        corners(elems[y.elem].getFaceNodeIds(y.face), b);
        const int at = static_cast<int>(std::find(b.begin(), b.begin() + n, a[0]) - b.begin());
        return at < n && b[(at + 1) % n] == a[1];
    };
    struct EdgeRef { int a, b; std::uint32_t elem; };
    std::vector<EdgeRef> edges;
    std::vector<std::pair<std::uint32_t, double>> skin;   // 겉면마다 (요소, 뿔의 부피)
    for (size_t i = 0; i < faces.size();) {
        size_t j = i + 1;
        for (; j < faces.size() && faces[j].key == faces[i].key; ++j) {
            const std::uint32_t a = root(faces[i].elem), b = root(faces[j].elem);
            if (a == b) continue;
            const char odd = static_cast<char>(sameWinding(faces[i], faces[j]) ^ turned(faces[i].elem) ^ turned(faces[j].elem));
            up[b] = a;
            flip[b] = odd;
        }
        if (j - i > 2) ++r.crowdedFaces;
        if (j - i == 1) {
            const auto f = elems[faces[i].elem].getFaceNodeIds(faces[i].face);
            skin.push_back({faces[i].elem, cone(f)});
            std::array<int, 4> c{};
            const int n = corners(f, c);
            for (int k = 0; k < n; ++k) edges.push_back({std::min(c[k], c[(k + 1) % n]), std::max(c[k], c[(k + 1) % n]), faces[i].elem});
        }
        i = j;
    }

    std::vector<int> lumpOf(elems.size(), -1);
    for (std::uint32_t e = 0; e < elems.size(); ++e) {
        int& at = lumpOf[root(e)];
        if (at < 0) { at = static_cast<int>(r.lumps.size()); r.lumps.emplace_back(); }
        Lump& l = r.lumps[at];
        Vector3D c(0, 0, 0);
        int n = 0;
        const auto& ids = elems[e].nodeIds;
        for (size_t k = 0; k < ids.size(); ++k)
            if (ids[k] > 0 && std::find(ids.begin(), ids.begin() + k, ids[k]) == ids.begin() + k) { c += pos(ids[k]); ++n; }   // 사면체는 N4 가 다섯 번 온다
        ++l.elements;
        l.volume += std::fabs(vol[e]);
        l.center += c * (std::fabs(vol[e]) / std::max(n, 1));
    }
    for (auto& l : r.lumps) if (l.volume > 0) l.center = l.center / l.volume;
    std::vector<double> inside(r.lumps.size(), 0.0);
    for (const auto& [e, v] : skin) inside[lumpOf[root(e)]] += turned(e) ? -v : v;
    for (double v : inside) r.enclosed += std::fabs(v);

    std::sort(edges.begin(), edges.end(), [](const EdgeRef& a, const EdgeRef& b) { return a.a != b.a ? a.a < b.a : a.b < b.b; });
    for (size_t i = 0; i < edges.size();) {
        size_t j = i + 1;
        while (j < edges.size() && edges[j].a == edges[i].a && edges[j].b == edges[i].b) ++j;
        if (j - i != 2) {
            ++r.oddEdges;
            if (r.oddAt.size() < 3) r.oddAt.push_back((pos(edges[i].a) + pos(edges[i].b)) / 2.0);
            for (size_t k = i + 1; k < j; ++k)
                if (root(edges[k].elem) != root(edges[i].elem))
                    r.lumps[lumpOf[root(edges[k].elem)]].touch = r.lumps[lumpOf[root(edges[i].elem)]].touch = 2;
        }
        i = j;
    }
    if (r.lumps.size() > 1) {
        std::vector<std::pair<int, int>> at;   // (절점, 덩어리)
        for (std::uint32_t e = 0; e < elems.size(); ++e)
            for (int nid : elems[e].nodeIds) if (nid > 0) at.emplace_back(nid, lumpOf[root(e)]);
        std::sort(at.begin(), at.end());
        for (size_t i = 1; i < at.size(); ++i)
            if (at[i].first == at[i - 1].first && at[i].second != at[i - 1].second)
                for (int l : {at[i].second, at[i - 1].second}) r.lumps[l].touch = std::max(r.lumps[l].touch, 1);
        std::stable_sort(r.lumps.begin(), r.lumps.end(), [](const Lump& a, const Lump& b) { return a.volume > b.volume; });
    }
    return r;
}

}  // namespace solidshape
}  // namespace KooRemapper
