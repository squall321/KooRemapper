#include "remesh/PatchExtractor.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <functional>
#include <map>
#include <queue>
#include <sstream>
#include <unordered_map>
#include <unordered_set>

// Knowledge graph (lat.md):
//   @lat: [[modules/remesh]]

namespace KooRemapper {
namespace remesh {

namespace {

// LS-DYNA TET4 face convention. Each face is the triangle of 3 vertices
// OPPOSITE to one tet vertex. Winding is chosen so the outward normal
// (n1-n0)x(n2-n0) points AWAY from the opposite vertex when the tet has
// positive signed volume.
//   face 0 opposite v0: (1,2,3)
//   face 1 opposite v1: (0,3,2)
//   face 2 opposite v2: (0,1,3)
//   face 3 opposite v3: (0,2,1)
constexpr int TET_FACE[4][3] = {
    {1, 2, 3},
    {0, 3, 2},
    {0, 1, 3},
    {0, 2, 1},
};

struct FaceKey {
    int a, b, c;  // sorted ascending
    bool operator==(const FaceKey& o) const {
        return a == o.a && b == o.b && c == o.c;
    }
};
struct FaceKeyHash {
    size_t operator()(const FaceKey& f) const noexcept {
        size_t h = std::hash<int>{}(f.a);
        h ^= std::hash<int>{}(f.b) + 0x9e3779b9 + (h << 6) + (h >> 2);
        h ^= std::hash<int>{}(f.c) + 0x9e3779b9 + (h << 6) + (h >> 2);
        return h;
    }
};

FaceKey makeFaceKey(int a, int b, int c) {
    int x[3] = {a, b, c};
    std::sort(x, x + 3);
    return {x[0], x[1], x[2]};
}

double tetSignedVolume(const Vector3D& p0, const Vector3D& p1,
                       const Vector3D& p2, const Vector3D& p3) {
    Vector3D e1 = p1 - p0;
    Vector3D e2 = p2 - p0;
    Vector3D e3 = p3 - p0;
    return e1.dot(e2.cross(e3)) / 6.0;
}

double tetMinJac(const Vector3D& p0, const Vector3D& p1,
                 const Vector3D& p2, const Vector3D& p3) {
    // SCALED JACOBIAN for TET4. Industry-standard quality metric:
    //   1.0  = equilateral (perfect) tet
    //   0.0  = degenerate (zero-volume)
    //   < 0  = inverted (negative volume)
    //
    // Definition: V_actual / V_equilateral_with_same_max_edge.
    //   V_equilateral(L) = (sqrt(2)/12) * L^3 ~= 0.1178 * L^3
    // So scaledJac = (V / L_max^3) / 0.1178. Capped to no more than ~1
    // for any real tet (equilateral has the highest V per max-edge cubed).
    double V = tetSignedVolume(p0, p1, p2, p3);
    double e01 = (p1 - p0).magnitude();
    double e02 = (p2 - p0).magnitude();
    double e03 = (p3 - p0).magnitude();
    double e12 = (p2 - p1).magnitude();
    double e13 = (p3 - p1).magnitude();
    double e23 = (p3 - p2).magnitude();
    double maxEdge = std::max({e01, e02, e03, e12, e13, e23});
    if (maxEdge < 1e-12) return 0.0;
    static const double EQUILATERAL_NORM = 0.11785113019775793;  // sqrt(2)/12
    return (V / (maxEdge * maxEdge * maxEdge)) / EQUILATERAL_NORM;
}

double tetAspectRatio(const Vector3D& p0, const Vector3D& p1,
                      const Vector3D& p2, const Vector3D& p3) {
    double e01 = (p1 - p0).magnitude();
    double e02 = (p2 - p0).magnitude();
    double e03 = (p3 - p0).magnitude();
    double e12 = (p2 - p1).magnitude();
    double e13 = (p3 - p1).magnitude();
    double e23 = (p3 - p2).magnitude();
    double maxEdge = std::max({e01, e02, e03, e12, e13, e23});
    double minEdge = std::min({e01, e02, e03, e12, e13, e23});
    if (minEdge < 1e-12) return 1e9;
    return maxEdge / minEdge;
}

// 다양체 고침을 몇 번까지 되풀이하나 — 한 번 채우면 새 겉 꼭짓점이 꼬집힐 수 있다(실측 덱은 두세 번 안에 끝났다)
constexpr int kManifoldRepairRounds = 8;

bool isBadTet(const Vector3D& p0, const Vector3D& p1,
              const Vector3D& p2, const Vector3D& p3,
              double minJacThr, double maxAspectThr) {
    double j = tetMinJac(p0, p1, p2, p3);
    if (j < minJacThr) return true;
    double ar = tetAspectRatio(p0, p1, p2, p3);
    if (ar > maxAspectThr) return true;
    return false;
}

// 패치 경계(패치 사면체가 한 번만 쓰는 면)가 2-다양체인지 본다 — 경계 모서리마다 삼각형이 꼭 둘 · 경계 꼭짓점마다 삼각형이 모서리로
// 이어진 부채 하나. 어긴 모서리 · 꼭짓점을 돌려준다(둘 다 비면 다양체)
void nonManifoldParts(const Mesh& mesh, const std::unordered_set<int>& patchTets,
                      std::vector<std::pair<int, int>>& badEdges, std::vector<int>& badVerts) {
    badEdges.clear();
    badVerts.clear();
    std::unordered_map<FaceKey, int, FaceKeyHash> use;
    for (int eid : patchTets) {
        const Element& e = mesh.elements.at(eid);
        for (int f = 0; f < 4; ++f)
            ++use[makeFaceKey(e.nodeIds[TET_FACE[f][0]], e.nodeIds[TET_FACE[f][1]], e.nodeIds[TET_FACE[f][2]])];
    }
    std::vector<std::array<int, 3>> tris;
    for (const auto& [k, c] : use)
        if (c == 1) tris.push_back({k.a, k.b, k.c});
    std::map<std::pair<int, int>, int> edgeUse;
    std::unordered_map<int, std::vector<int>> vertTris;
    for (int t = 0; t < (int)tris.size(); ++t) {
        const auto& v = tris[t];
        for (int i = 0; i < 3; ++i) {
            const int a = v[i], b = v[(i + 1) % 3];
            ++edgeUse[{std::min(a, b), std::max(a, b)}];
            vertTris[v[i]].push_back(t);
        }
    }
    for (const auto& [e, c] : edgeUse)
        if (c != 2) badEdges.push_back(e);
    // 꼭짓점 v 의 삼각형을 (v, o) 모서리로 묶는다 — 묶음이 둘 이상이면 v 에서 겉면이 꼬집혔다(두 원뿔이 꼭짓점 하나로 닿음)
    for (const auto& [v, ts] : vertTris) {
        std::unordered_map<int, int> parent;
        for (int t : ts) parent[t] = t;
        std::function<int(int)> find = [&](int x) { while (parent[x] != x) { parent[x] = parent[parent[x]]; x = parent[x]; } return x; };
        std::unordered_map<int, int> firstAt;   // 다른 꼭짓점 o → 그 모서리를 쓰는 첫 삼각형
        for (int t : ts)
            for (int o : tris[t]) {
                if (o == v) continue;
                auto [it, fresh] = firstAt.emplace(o, t);
                if (!fresh) parent[find(t)] = find(it->second);
            }
        int roots = 0;
        for (int t : ts) roots += (find(t) == t);
        if (roots > 1) badVerts.push_back(v);
    }
    std::sort(badVerts.begin(), badVerts.end());
}

}  // namespace

std::vector<PatchExtractor::Patch> PatchExtractor::extract(const Mesh& mesh) {
    std::ostringstream diag;
    std::vector<Patch> patches;

    // -------------------------------------------------------------------
    // 1. Collect candidate TET4 elements (all matching target PIDs).
    // -------------------------------------------------------------------
    std::unordered_set<int> targetPidSet(cfg_.targetPids.begin(),
                                          cfg_.targetPids.end());
    bool allPids = cfg_.targetPids.empty();

    std::vector<int> candidateTetIds;
    candidateTetIds.reserve(mesh.elements.size() / 4);
    for (const auto& kv : mesh.elements) {
        const Element& e = kv.second;
        if (e.type != ElementType::TET4) continue;
        if (!allPids && targetPidSet.find(e.partId) == targetPidSet.end())
            continue;
        candidateTetIds.push_back(kv.first);
    }
    diag << "candidate TET4 elements (target PIDs): "
         << candidateTetIds.size() << "\n";
    if (candidateTetIds.empty()) {
        diag_ = diag.str();
        return patches;
    }

    // -------------------------------------------------------------------
    // 2. Build face -> {elementIds} map across ALL elements in the mesh,
    //    so we can detect inter-PID and non-TET sharing later. For
    //    cross-PID sharing detection we need to know what other elements
    //    touch each face of each candidate TET.
    // -------------------------------------------------------------------
    std::unordered_map<FaceKey, std::vector<int>, FaceKeyHash> faceToElems;
    faceToElems.reserve(mesh.elements.size() * 2);
    for (const auto& kv : mesh.elements) {
        const Element& e = kv.second;
        if (e.type == ElementType::TET4) {
            for (int f = 0; f < 4; ++f) {
                FaceKey k = makeFaceKey(e.nodeIds[TET_FACE[f][0]],
                                         e.nodeIds[TET_FACE[f][1]],
                                         e.nodeIds[TET_FACE[f][2]]);
                faceToElems[k].push_back(kv.first);
            }
        } else if (e.type == ElementType::HEX8) {
            // record HEX8 faces too so adjacent hex pins TET nodes
            static const int HF[6][4] = {
                {0,3,2,1},{4,5,6,7},{0,1,5,4},{2,3,7,6},{0,4,7,3},{1,2,6,5}
            };
            for (int f = 0; f < 6; ++f) {
                // HEX face is a quad; record the two diagonals as 'tri keys'?
                // Simpler: record the 4 nodes individually so node-sharing
                // detection (next pass) works without needing exact face match.
            }
            // For pinning purposes node-membership is sufficient (handled
            // in node-fixity pass below). Skip face hashing for HEX.
        }
    }

    // Map node -> set of element IDs touching it (for fixity detection).
    std::unordered_map<int, std::vector<int>> nodeToElems;
    nodeToElems.reserve(mesh.nodes.size());
    for (const auto& kv : mesh.elements) {
        const Element& e = kv.second;
        int nUnique = (e.type == ElementType::TET4) ? 4 : Element::NUM_NODES;
        for (int i = 0; i < nUnique; ++i) {
            nodeToElems[e.nodeIds[i]].push_back(kv.first);
        }
    }

    // -------------------------------------------------------------------
    // 3. Build the SEED set of elements to remesh -- two modes:
    //    BAD_QUALITY: scan candidate TETs, flag those with low Jacobian or
    //                 high aspect ratio.
    //    EXPLICIT_IDS: caller specified the seed elements directly; we just
    //                 verify each is a TET4 in this mesh.
    // -------------------------------------------------------------------
    std::unordered_set<int> badIds;  // semantically: seed ids
    if (cfg_.selectionMode == PatchExtractor::SelectionMode::EXPLICIT_IDS) {
        for (int eid : cfg_.selectedElementIds) {
            auto it = mesh.elements.find(eid);
            if (it == mesh.elements.end()) continue;
            if (it->second.type != ElementType::TET4) continue;
            badIds.insert(eid);
        }
        diag << "explicit seed TET4 elements: " << badIds.size() << "\n";
    } else {
        for (int eid : candidateTetIds) {
            const Element& e = mesh.elements.at(eid);
            const Node* p[4];
            bool ok = true;
            for (int i = 0; i < 4; ++i) {
                p[i] = mesh.getNode(e.nodeIds[i]);
                if (!p[i]) { ok = false; break; }
            }
            if (!ok) continue;
            if (isBadTet(p[0]->position, p[1]->position, p[2]->position,
                         p[3]->position,
                         cfg_.minJacobianThreshold, cfg_.maxAspectRatio)) {
                badIds.insert(eid);
            }
        }
        diag << "bad TET4 elements: " << badIds.size() << "\n";
    }
    if (badIds.empty()) {
        diag_ = diag.str();
        return patches;
    }

    // -------------------------------------------------------------------
    // 4. Cluster bad TETs via face-adjacency BFS, then expand each cluster
    //    by `ringExpand` rings of face-adjacent neighbor TETs (any quality).
    //    Same-PID restriction: only expand into TETs sharing the cluster's
    //    PID, so different parts stay independent patches.
    // -------------------------------------------------------------------
    std::unordered_set<int> visited;   // 앞 패치가 가진 요소 — 뒤 패치는 넘보지 않는다(겹치면 둘 다 그 자리를 다시 채웠다)
    int manifoldRepaired = 0, manifoldLeft = 0;
    for (int seedId : badIds) {
        if (visited.count(seedId)) continue;

        int seedPid = mesh.elements.at(seedId).partId;

        // Collect cluster of bad TETs reachable from seed via face-adjacency
        // (within same PID).
        std::unordered_set<int> cluster;
        std::queue<int> q;
        q.push(seedId);
        cluster.insert(seedId);
        while (!q.empty()) {
            int cur = q.front(); q.pop();
            const Element& e = mesh.elements.at(cur);
            for (int f = 0; f < 4; ++f) {
                FaceKey k = makeFaceKey(e.nodeIds[TET_FACE[f][0]],
                                         e.nodeIds[TET_FACE[f][1]],
                                         e.nodeIds[TET_FACE[f][2]]);
                auto it = faceToElems.find(k);
                if (it == faceToElems.end()) continue;
                for (int neighborId : it->second) {
                    if (neighborId == cur) continue;
                    if (cluster.count(neighborId)) continue;
                    if (visited.count(neighborId)) continue;   // 앞 패치가 가진 요소(패치는 서로 겹치지 않는다)
                    if (!badIds.count(neighborId)) continue;
                    if (mesh.elements.at(neighborId).partId != seedPid) continue;
                    cluster.insert(neighborId);
                    q.push(neighborId);
                }
            }
        }

        // Expand cluster outward by ringExpand rings (BFS layered).
        // Two adjacency modes:
        //   FACE: only elements sharing a 3-vertex face are picked up
        //         (conservative, follows topology of TET subdivision).
        //   NODE: any element touching ANY shared node joins the next ring
        //         (aggressive; one ring sweeps a wider neighborhood).
        std::unordered_set<int> patchTets = cluster;
        std::unordered_set<int> frontier = cluster;
        for (int ring = 0; ring < cfg_.ringExpand; ++ring) {
            std::unordered_set<int> nextFrontier;
            if (cfg_.ringMode == PatchExtractor::RingMode::FACE) {
                for (int cur : frontier) {
                    const Element& e = mesh.elements.at(cur);
                    for (int f = 0; f < 4; ++f) {
                        FaceKey k = makeFaceKey(e.nodeIds[TET_FACE[f][0]],
                                                 e.nodeIds[TET_FACE[f][1]],
                                                 e.nodeIds[TET_FACE[f][2]]);
                        auto it = faceToElems.find(k);
                        if (it == faceToElems.end()) continue;
                        for (int neighborId : it->second) {
                            if (neighborId == cur) continue;
                            if (patchTets.count(neighborId)) continue;
                            if (visited.count(neighborId)) continue;
                            const Element& ne = mesh.elements.at(neighborId);
                            if (ne.type != ElementType::TET4) continue;
                            if (ne.partId != seedPid) continue;
                            patchTets.insert(neighborId);
                            nextFrontier.insert(neighborId);
                        }
                    }
                }
            } else {  // NODE mode
                for (int cur : frontier) {
                    const Element& e = mesh.elements.at(cur);
                    for (int v = 0; v < 4; ++v) {
                        int nid = e.nodeIds[v];
                        auto it = nodeToElems.find(nid);
                        if (it == nodeToElems.end()) continue;
                        for (int neighborId : it->second) {
                            if (neighborId == cur) continue;
                            if (patchTets.count(neighborId)) continue;
                            if (visited.count(neighborId)) continue;
                            const Element& ne = mesh.elements.at(neighborId);
                            if (ne.type != ElementType::TET4) continue;
                            if (ne.partId != seedPid) continue;
                            patchTets.insert(neighborId);
                            nextFrontier.insert(neighborId);
                        }
                    }
                }
            }
            frontier = std::move(nextFrontier);
            if (frontier.empty()) break;
        }

        // ★다양체 고침(NODE 고리 · B18 · 2026-12-04 사용자 결정 「다양체 고침까지 짓는다」). 꼭짓점으로 넓힌 패치는 겉면이 모서리
        //   · 꼭짓점에서 꼬집힌다(두 사면체 무리가 꼭짓점 하나 · 모서리 하나로만 닿는다). TetGen 은 그런 경계를 「boundary
        //   self-intersection」 으로 보고(흔들지 않은 덱에서도 — 실측), 1.6.0 은 그 실패 길에서 출력 배열을 넘쳐 써 힙을 망가뜨렸다
        //   (outsubfaces · SIGABRT). 꼬집힌 모서리 · 꼭짓점마다 먼저 채운다 — 그 모서리를 두른 · 그 꼭짓점의 사면체를 같은 파트 ·
        //   아직 아무 패치에도 들지 않은 TET4 에서. 채울 것이 없으면(앞 패치 · 다른 파트가 둘렀다) 덜어낸다 — 그 자리의 사면체 가운데
        //   나쁜 무리(씨앗)가 아닌 것을 빼고 다시 채우지 않는다. 끝내 못 고친 패치는 그대로 두고 센다(TetGen 이 깔끔히 실패하고
        //   fallback 이 받는다 — 'F' 스위치)
        if (cfg_.ringMode == PatchExtractor::RingMode::NODE) {
            std::vector<std::pair<int, int>> badEdges;
            std::vector<int> badVerts;
            nonManifoldParts(mesh, patchTets, badEdges, badVerts);
            const bool wasBad = !badEdges.empty() || !badVerts.empty();
            std::unordered_set<int> dropped;   // 덜어낸 사면체 — 다시 채우지 않는다(채우기 · 덜기가 번갈아 돌지 않게)
            auto eligible = [&](int eid) {
                if (patchTets.count(eid) || visited.count(eid) || dropped.count(eid)) return false;
                const Element& ne = mesh.elements.at(eid);
                return ne.type == ElementType::TET4 && ne.partId == seedPid;
            };
            // 꼬집힌 자리를 두른 사면체(모서리면 두 끝을 다 가진 것, 꼭짓점이면 그 꼭짓점을 가진 것) 가운데 pick 이 고른 것
            auto around = [&](const std::function<bool(int)>& pick) {
                std::vector<int> out;
                auto take = [&](int eid) { if (pick(eid)) out.push_back(eid); };
                for (const auto& [a, b] : badEdges) {
                    auto it = nodeToElems.find(a);
                    if (it == nodeToElems.end()) continue;
                    for (int eid : it->second) {
                        const auto& ids = mesh.elements.at(eid).nodeIds;
                        if (std::find(ids.begin(), ids.begin() + 4, b) != ids.begin() + 4) take(eid);
                    }
                }
                for (int v : badVerts) {
                    auto it = nodeToElems.find(v);
                    if (it == nodeToElems.end()) continue;
                    for (int eid : it->second) take(eid);
                }
                return out;
            };
            for (int round = 0; round < kManifoldRepairRounds && (!badEdges.empty() || !badVerts.empty()); ++round) {
                std::vector<int> add = around(eligible);
                if (!add.empty()) {
                    patchTets.insert(add.begin(), add.end());
                } else {
                    std::vector<int> drop = around([&](int eid) { return patchTets.count(eid) && !cluster.count(eid); });
                    if (drop.empty()) break;   // 씨앗끼리 꼬집혔다 — 덜 것이 없다
                    for (int eid : drop) { patchTets.erase(eid); dropped.insert(eid); }
                }
                nonManifoldParts(mesh, patchTets, badEdges, badVerts);
            }
            if (wasBad) {
                if (badEdges.empty() && badVerts.empty()) ++manifoldRepaired;
                else ++manifoldLeft;
            }
        }

        for (int eid : patchTets) visited.insert(eid);

        // -------------------------------------------------------------------
        // 5. Build the Patch struct: collect unique nodes, assign patch-local
        //    indices, find boundary triangles, classify node fixity.
        // -------------------------------------------------------------------
        Patch patch;
        patch.originalElemIds = std::set<int>(patchTets.begin(), patchTets.end());

        // 5a. unique node IDs
        std::map<int, int> origToPatchIdx;
        for (int eid : patchTets) {
            const Element& e = mesh.elements.at(eid);
            for (int i = 0; i < 4; ++i) {
                int nid = e.nodeIds[i];
                if (origToPatchIdx.find(nid) == origToPatchIdx.end()) {
                    int newIdx = (int)origToPatchIdx.size();
                    origToPatchIdx[nid] = newIdx;
                    patch.originalNodeIds.insert(nid);
                }
            }
        }
        patch.patchToOrig.assign(origToPatchIdx.size(), -1);
        for (const auto& kv : origToPatchIdx) {
            patch.patchToOrig[kv.second] = kv.first;
        }
        // 패치 밖 요소가 쓰는 모서리(두 끝이 다 패치 절점) — 엉킨 덱에서 패치 안 뒤집기가 같은 모서리를 새로 지으면 밖 요소와 겹친다(δ7b)
        {
            std::set<std::pair<int, int>> outside;
            for (const auto& [nid, pidx] : origToPatchIdx) {
                auto it = nodeToElems.find(nid);
                if (it == nodeToElems.end()) continue;
                for (int eid : it->second) {
                    if (patchTets.count(eid)) continue;
                    const Element& oe = mesh.elements.at(eid);
                    for (const auto& [i, j] : topo::edgesOf(oe.type)) {
                        auto a = origToPatchIdx.find(oe.nodeIds[i]);
                        auto b = origToPatchIdx.find(oe.nodeIds[j]);
                        if (a == origToPatchIdx.end() || b == origToPatchIdx.end() || a->second == b->second) continue;
                        outside.insert({std::min(a->second, b->second), std::max(a->second, b->second)});
                    }
                }
            }
            patch.task.outsideEdges.assign(outside.begin(), outside.end());
        }
        // 패치 밖 솔리드의 삼각 면(절점 셋이 다 패치 절점) — 산출의 안쪽 면이 이것과 같으면 밖 요소와 겹친다(δ8b · 패치마다 검증이 쓴다)
        {
            std::set<std::array<int, 3>> outside;
            for (const auto& [nid, pidx] : origToPatchIdx) {
                auto it = nodeToElems.find(nid);
                if (it == nodeToElems.end()) continue;
                for (int eid : it->second) {
                    if (patchTets.count(eid)) continue;
                    const Element& oe = mesh.elements.at(eid);
                    if (oe.type == ElementType::QUAD4) continue;   // 셸은 솔리드의 면이 아니다
                    for (const topo::Face& f : topo::facesOf(oe.topoType())) {
                        // 축퇴한 사변형 면(쐐기 · 사면체를 육면체 꼴로 적은 것)도 절점이 꼭 셋이면 삼각 면이다
                        std::array<int, 3> key{};
                        int distinct = 0;
                        bool inPatch = true;
                        for (int c = 0; c < f.n && inPatch; ++c) {
                            auto p = origToPatchIdx.find(oe.nodeIds[f.v[c]]);
                            if (p == origToPatchIdx.end()) { inPatch = false; break; }
                            bool seen = false;
                            for (int d = 0; d < distinct && d < 3; ++d) seen = seen || key[d] == p->second;
                            if (seen) continue;
                            if (distinct < 3) key[distinct] = p->second;
                            ++distinct;
                        }
                        if (!inPatch || distinct != 3) continue;
                        std::sort(key.begin(), key.end());
                        outside.insert(key);
                    }
                }
            }
            patch.task.outsideFaces.assign(outside.begin(), outside.end());
        }

        // 5b. node positions
        patch.task.nodes.resize(origToPatchIdx.size());
        for (const auto& kv : origToPatchIdx) {
            const Node* n = mesh.getNode(kv.first);
            PatchNode pn;
            pn.position = n ? n->position : Vector3D();
            pn.isFixed = true;          // default: pin everything
            pn.moveTolerance = 0.0;
            patch.task.nodes[kv.second] = pn;
        }

        // 5c. interior face count: a face is INTERNAL to patch if BOTH
        //     elements sharing it are in patchTets. Else it's BOUNDARY.
        std::unordered_map<FaceKey, int, FaceKeyHash> faceUseCountInPatch;
        for (int eid : patchTets) {
            const Element& e = mesh.elements.at(eid);
            for (int f = 0; f < 4; ++f) {
                FaceKey k = makeFaceKey(e.nodeIds[TET_FACE[f][0]],
                                         e.nodeIds[TET_FACE[f][1]],
                                         e.nodeIds[TET_FACE[f][2]]);
                ++faceUseCountInPatch[k];
            }
        }

        // Boundary triangles: faces touched by exactly ONE patch tet.
        // We need them in the original (oriented) winding so the backend
        // gets a consistent outward-normal surface.
        std::vector<PatchTri> boundary;
        std::set<int> boundaryNodesPatch;
        for (int eid : patchTets) {
            const Element& e = mesh.elements.at(eid);
            for (int f = 0; f < 4; ++f) {
                int a = e.nodeIds[TET_FACE[f][0]];
                int b = e.nodeIds[TET_FACE[f][1]];
                int c = e.nodeIds[TET_FACE[f][2]];
                FaceKey k = makeFaceKey(a, b, c);
                if (faceUseCountInPatch[k] != 1) continue;  // interior
                PatchTri tri{{ origToPatchIdx[a], origToPatchIdx[b],
                              origToPatchIdx[c] }};
                boundary.push_back(tri);
                boundaryNodesPatch.insert(origToPatchIdx[a]);
                boundaryNodesPatch.insert(origToPatchIdx[b]);
                boundaryNodesPatch.insert(origToPatchIdx[c]);
            }
        }
        patch.task.boundaryTris = std::move(boundary);

        // 5d. originalTets in patch-local indices
        patch.task.originalTets.reserve(patchTets.size());
        for (int eid : patchTets) {
            const Element& e = mesh.elements.at(eid);
            PatchTet t;
            for (int i = 0; i < 4; ++i) {
                t.n[i] = origToPatchIdx[e.nodeIds[i]];
            }
            patch.task.originalTets.push_back(t);
        }

        // Carry over backend tuning so LocalImprove/TetGen honor the
        // YAML-supplied options instead of using RemeshTask defaults.
        patch.task.minJacobianTarget  = cfg_.minJacobianThreshold;
        patch.task.maxAspectRatio     = cfg_.maxAspectRatio;
        patch.task.laplacianIters     = cfg_.laplacianIters;
        patch.task.maxOuterIters      = cfg_.maxOuterIters;
        patch.task.allowSubdivide     = cfg_.allowSubdivide;
        patch.task.tetgenQualityRatio = cfg_.tetgenQualityRatio;
        patch.task.tetgenMinDihedral  = cfg_.tetgenMinDihedral;

        // 5e. node fixity classification.
        //     A boundary node may become FREE (movable in tangent plane) iff:
        //       - not used by any element OUTSIDE the patch
        //       - all incident boundary tris share normals within
        //         surfaceFlatnessDeg
        //     Interior nodes (not on boundary) are always free, with no
        //     tangent constraint.
        if (cfg_.surfaceMoveTolerance > 0.0) {
            // precompute boundary-tri normals + node->incident-tri map
            std::vector<Vector3D> triNormals(patch.task.boundaryTris.size());
            std::unordered_map<int, std::vector<int>> nodeToTri;
            for (size_t ti = 0; ti < patch.task.boundaryTris.size(); ++ti) {
                const PatchTri& t = patch.task.boundaryTris[ti];
                Vector3D p0 = patch.task.nodes[t.n[0]].position;
                Vector3D p1 = patch.task.nodes[t.n[1]].position;
                Vector3D p2 = patch.task.nodes[t.n[2]].position;
                Vector3D n = (p1 - p0).cross(p2 - p0);
                double mag = n.magnitude();
                triNormals[ti] = (mag > 1e-12) ? (n * (1.0 / mag)) : Vector3D();
                for (int v = 0; v < 3; ++v) nodeToTri[t.n[v]].push_back((int)ti);
            }

            const double cosThr = std::cos(cfg_.surfaceFlatnessDeg
                                            * 3.14159265358979323846 / 180.0);

            for (int patchIdx : boundaryNodesPatch) {
                int origNid = patch.patchToOrig[patchIdx];

                // pinned if shared with any element outside the patch
                bool pinnedByExternal = false;
                auto it = nodeToElems.find(origNid);
                if (it != nodeToElems.end()) {
                    for (int eid : it->second) {
                        if (!patchTets.count(eid)) {
                            pinnedByExternal = true; break;
                        }
                    }
                }
                if (pinnedByExternal) continue;  // stays fixed

                // check normal coherence among incident boundary triangles
                const auto& tris = nodeToTri[patchIdx];
                bool flat = true;
                Vector3D avg(0, 0, 0);
                for (int ti : tris) avg += triNormals[ti];
                double mag = avg.magnitude();
                if (mag < 1e-12) { continue; }  // degenerate, keep pinned
                avg = avg * (1.0 / mag);
                for (int ti : tris) {
                    if (triNormals[ti].dot(avg) < cosThr) { flat = false; break; }
                }
                if (!flat) continue;  // feature edge / curved; pin

                // free this node
                PatchNode& pn = patch.task.nodes[patchIdx];
                pn.isFixed = false;
                pn.tangentNormal = avg;
                pn.moveTolerance = cfg_.surfaceMoveTolerance;
            }
        }

        // 5f. interior nodes (not on boundary): always free, no tangent
        //     constraint.
        for (size_t i = 0; i < patch.task.nodes.size(); ++i) {
            if (boundaryNodesPatch.count((int)i)) continue;
            PatchNode& pn = patch.task.nodes[i];
            pn.isFixed = false;
            pn.tangentNormal = Vector3D();  // 0-vector = unconstrained
            pn.moveTolerance = 0.0;
        }

        patches.push_back(std::move(patch));
    }

    diag << "patches built: " << patches.size() << "\n";
    if (manifoldRepaired || manifoldLeft)
        diag << "non-manifold patch boundaries (node ring): repaired " << manifoldRepaired << ", left " << manifoldLeft << "\n";
    diag_ = diag.str();
    return patches;
}

}  // namespace remesh
}  // namespace KooRemapper
