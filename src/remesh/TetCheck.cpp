// 사면체 산출이 패치를 그대로 채우는지 재는 공용 검사의 몸 — 겉면 건너편 가르기(keepPatchSide) · 패치마다 검증(checkPatchResult)
#include "remesh/TetCheck.h"

#include <algorithm>
#include <cmath>
#include <functional>
#include <numeric>
#include <sstream>
#include <unordered_map>
#include <unordered_set>
#include <vector>

// Knowledge graph (lat.md):
//   @lat: [[modules/remesh]]

namespace KooRemapper {
namespace remesh {

const int TET_LOCAL_FACE[4][3] = {
    {1, 2, 3}, {0, 3, 2}, {0, 1, 3}, {0, 2, 1}
};

TriKey triKey(int a, int b, int c) {
    TriKey k = {a, b, c};
    std::sort(k.begin(), k.end());
    return k;
}

std::size_t TriKeyHash::operator()(const TriKey& k) const noexcept {
    std::size_t h = std::hash<int>{}(k[0]);
    h ^= std::hash<int>{}(k[1]) + 0x9e3779b9 + (h << 6) + (h >> 2);
    h ^= std::hash<int>{}(k[2]) + 0x9e3779b9 + (h << 6) + (h >> 2);
    return h;
}

namespace {

double signedVol(const std::vector<PatchNode>& nodes, const PatchTet& t) {
    const Vector3D& p0 = nodes[t.n[0]].position;
    return (nodes[t.n[1]].position - p0).dot((nodes[t.n[2]].position - p0).cross(nodes[t.n[3]].position - p0)) / 6.0;
}

int findRoot(std::vector<int>& parent, int x) {
    while (parent[x] != x) { parent[x] = parent[parent[x]]; x = parent[x]; }
    return x;
}

}  // namespace

SideFilter keepPatchSide(const RemeshTask& task, RemeshResult& result) {
    SideFilter out;
    const int nT = static_cast<int>(result.tets.size());
    if (nT == 0) { out.why = "no tets in the result"; return out; }

    // 겉면 삼각형의 열쇠 → 차례 번호(겉면은 패치 사면체가 한 번만 쓰는 면이라 열쇠가 겹치지 않는다)
    std::unordered_map<TriKey, int, TriKeyHash> skinIdx;
    skinIdx.reserve(task.boundaryTris.size() * 2);
    for (size_t i = 0; i < task.boundaryTris.size(); ++i) {
        const PatchTri& s = task.boundaryTris[i];
        skinIdx.emplace(triKey(s.n[0], s.n[1], s.n[2]), static_cast<int>(i));
    }

    // 겉면이 아닌 면을 나눠 쓰는 사면체끼리 한 영역 · 겉면 삼각형에서는 표를 받는다
    std::vector<int> parent(nT);
    std::iota(parent.begin(), parent.end(), 0);
    std::vector<int> votePatch(nT, 0), voteOther(nT, 0);
    std::unordered_map<TriKey, int, TriKeyHash> firstUser;
    firstUser.reserve(static_cast<size_t>(nT) * 2);
    for (int t = 0; t < nT; ++t) {
        const PatchTet& tet = result.tets[t];
        for (int f = 0; f < 4; ++f) {
            const TriKey key = triKey(tet.n[TET_LOCAL_FACE[f][0]], tet.n[TET_LOCAL_FACE[f][1]], tet.n[TET_LOCAL_FACE[f][2]]);
            const auto sk = skinIdx.find(key);
            if (sk == skinIdx.end()) {
                const auto ins = firstUser.emplace(key, t);
                if (!ins.second) {
                    const int a = findRoot(parent, t), b = findRoot(parent, ins.first->second);
                    if (a != b) parent[a] = b;
                }
                continue;
            }
            // 원래 감김 (a, b, c) 의 법선은 패치 바깥을 본다 — 이 사면체의 맞은편 꼭짓점이 법선 반대쪽이면 패치 쪽이다
            const PatchTri& s = task.boundaryTris[sk->second];
            const Vector3D& a = result.nodes[s.n[0]].position;
            const double side = (result.nodes[s.n[1]].position - a).cross(result.nodes[s.n[2]].position - a)
                                    .dot(result.nodes[tet.n[f]].position - a);
            if (side < 0.0) ++votePatch[t];
            else if (side > 0.0) ++voteOther[t];
        }
    }
    std::vector<int> regionPatch(nT, 0), regionOther(nT, 0);
    for (int t = 0; t < nT; ++t) {
        const int r = findRoot(parent, t);
        regionPatch[r] += votePatch[t];
        regionOther[r] += voteOther[t];
    }
    int mixed = 0, unknown = 0, kept = 0;
    for (int t = 0; t < nT; ++t) {
        if (findRoot(parent, t) != t) continue;
        ++out.regions;
        if (regionPatch[t] > 0 && regionOther[t] > 0) ++mixed;
        else if (regionPatch[t] == 0 && regionOther[t] == 0) ++unknown;
        else if (regionPatch[t] > 0) ++kept;
    }
    if (mixed > 0 || unknown > 0) {
        std::ostringstream m;
        m << "the patch boundary does not separate inside from outside (" << out.regions << " regions, " << mixed
          << " on both sides, " << unknown << " not on the boundary)";
        out.why = m.str();
        return out;
    }
    if (kept == 0) {
        std::ostringstream m;
        m << "nothing lies on the patch side of its boundary (" << out.regions << " regions, all across it)";
        out.why = m.str();
        return out;
    }

    // 남길 사면체만 · 버린 사면체만 쓰던 새 절점은 뗀다
    std::vector<PatchTet> keptTets;
    keptTets.reserve(result.tets.size());
    for (int t = 0; t < nT; ++t) {
        if (regionPatch[findRoot(parent, t)] > 0) keptTets.push_back(result.tets[t]);
    }
    out.droppedTets = nT - static_cast<int>(keptTets.size());
    if (out.droppedTets > 0) {
        const size_t inputCount = task.nodes.size();
        std::vector<char> used(result.nodes.size(), 0);
        for (const PatchTet& t : keptTets) for (int i = 0; i < 4; ++i) used[t.n[i]] = 1;
        std::vector<int> renumber(result.nodes.size(), -1);
        std::vector<PatchNode> keptNodes;
        keptNodes.reserve(result.nodes.size());
        for (size_t i = 0; i < result.nodes.size(); ++i) {
            if (i >= inputCount && !used[i]) { ++out.droppedNodes; continue; }
            renumber[i] = static_cast<int>(keptNodes.size());
            keptNodes.push_back(result.nodes[i]);
        }
        for (PatchTet& t : keptTets) for (int i = 0; i < 4; ++i) t.n[i] = renumber[t.n[i]];
        result.nodes.swap(keptNodes);
    }
    result.tets.swap(keptTets);
    out.ok = true;
    return out;
}

PatchCheck checkPatchResult(const RemeshTask& task, const RemeshResult& result) {
    PatchCheck c;
    for (const PatchTet& t : task.originalTets) {
        const double v = signedVol(task.nodes, t);
        c.volBefore += v;
        c.volScale += std::fabs(v);
    }
    std::unordered_map<TriKey, int, TriKeyHash> use;
    use.reserve(result.tets.size() * 4);
    for (const PatchTet& t : result.tets) {
        c.volAfter += signedVol(result.nodes, t);
        for (int f = 0; f < 4; ++f)
            ++use[triKey(t.n[TET_LOCAL_FACE[f][0]], t.n[TET_LOCAL_FACE[f][1]], t.n[TET_LOCAL_FACE[f][2]])];
    }
    c.volumeOk = std::fabs(c.volAfter - c.volBefore) <= 1e-7 * c.volScale;

    std::unordered_set<TriKey, TriKeyHash> skin;
    skin.reserve(task.boundaryTris.size() * 2);
    for (const PatchTri& s : task.boundaryTris) skin.insert(triKey(s.n[0], s.n[1], s.n[2]));
    size_t skinKept = 0;
    for (const auto& [key, n] : use) {
        if (n > 2) ++c.overFaces;
        if (n != 1) continue;
        if (skin.count(key)) ++skinKept;
        else ++c.skinAdded;
    }
    c.skinMissing = static_cast<int>(skin.size() - skinKept);
    // ④ 는 **새로 지은** 면만 센다 — 패치가 처음부터 밖의 솔리드와 안쪽 면을 나눠 쓰던 덱(쐐기와 맞닿은 사면체 따위)은 그대로 둔 면으로 걸리지 않는다.
    //   패치 겉면도 원래 사면체의 면이라 같이 빠진다(겉면을 밖의 요소와 나눠 쓰는 것은 늘 있는 일이다)
    if (!task.outsideFaces.empty()) {
        std::unordered_set<TriKey, TriKeyHash> before;
        before.reserve(task.originalTets.size() * 4);
        for (const PatchTet& t : task.originalTets)
            for (int f = 0; f < 4; ++f)
                before.insert(triKey(t.n[TET_LOCAL_FACE[f][0]], t.n[TET_LOCAL_FACE[f][1]], t.n[TET_LOCAL_FACE[f][2]]));
        for (const TriKey& key : task.outsideFaces) {
            if (use.count(key) && !before.count(key)) ++c.outsideShared;
        }
    }
    c.ok = c.volumeOk && c.overFaces == 0 && c.skinAdded == 0 && c.skinMissing == 0 && c.outsideShared == 0;
    return c;
}

std::string PatchCheck::describe() const {
    std::ostringstream m;
    m.precision(9);
    m << "signed volume " << volBefore << " -> " << volAfter << ", faces used by more than two tets " << overFaces
      << ", patch skin +" << skinAdded << " -" << skinMissing << ", faces shared with solids outside the patch " << outsideShared;
    return m.str();
}

}  // namespace remesh
}  // namespace KooRemapper
