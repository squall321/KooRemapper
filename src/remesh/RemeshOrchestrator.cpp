#include "remesh/RemeshOrchestrator.h"
#include "remesh/LocalImproveRemesher.h"
#include "remesh/TetCheck.h"
#include "remesh/TetGenRemesher.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <limits>
#include <map>
#include <set>
#include <sstream>

// Knowledge graph (lat.md):
//   @lat: [[modules/remesh]]

namespace KooRemapper {
namespace remesh {

namespace {

int findMaxNodeId(const Mesh& m) {
    int mx = 0;
    for (const auto& kv : m.nodes) mx = std::max(mx, kv.first);
    return mx;
}
int findMaxElemId(const Mesh& m) {
    int mx = 0;
    for (const auto& kv : m.elements) mx = std::max(mx, kv.first);
    return mx;
}

// 겉면의 자유 절점(patch.surface_move_tolerance > 0 — 추출기 5e 가 풀어 접평면 법선을 준 겉면 절점)인가
bool surfaceFree(const PatchNode& n) { return !n.isFixed && n.tangentNormal.magnitude() > 1e-9; }

// ★패치마다 검증(2026-12-05 · δ8b). 백엔드가 「됐다」 고 낸 산출이 패치를 그대로 채우지 않으면(remesh/TetCheck.h 의 ① 부호 부피 합
//   ② 셋 넘게 쓰인 면 ③ 패치 겉면 ④ 패치 밖 솔리드와 겹친 새 면) 그 산출을 끼우지 않는다 — 실패한 패치로 돌린다. 백엔드를 믿고 끼우던 때
//   TetGen 산출이 rc 0 으로 밖의 요소와 겹친 덱을 냈다. 덱 전체는 tetremesh 가 쓰기 직전에 한 번 더 잰다(관문)
// ★① 에 걸렸는데 겉면 자유 절점이 옮겨졌으면 그 절점을 묶고 한 번 다시 돌린 산출을 쓴다(2026-12-05 · 사용자 결정 F4 (나)). 겉면 절점은
//   평균 법선의 접평면 안에서만 옮기는데(LocalImprove) 굽은 겉면(닿은 삼각형의 법선이 `surface_flatness_deg` 안에서 갈린다)에서는 그 이동이
//   겉면이 두른 부피를 바꾼다 — 그런 패치를 통째로 잃지 않고(실측 — 겉면까지 흔든 tetramesh · 0.05 에서 node 고리 363 패치 가운데 39)
//   겉면 절점을 고정한 결과를 끼운다. 그 옵션은 부피가 그대로인 자리(평평한 겉면)에서만 듣는다. 다시 돌린 결과도 네 검사를 모두 지나야 한다
RemeshResult runChecked(Remesher& backend, const RemeshTask& task, bool& rerunPinned) {
    rerunPinned = false;
    RemeshResult r = backend.run(task);
    if (!r.success) return r;
    PatchCheck c = checkPatchResult(task, r);
    if (c.ok) return r;
    bool moved = false;
    for (size_t i = 0; i < task.nodes.size() && i < r.nodes.size() && !moved; ++i)
        moved = surfaceFree(task.nodes[i]) && (r.nodes[i].position - task.nodes[i].position).magnitude() > 0.0;
    if (!c.volumeOk && moved) {
        RemeshTask pinned = task;
        for (PatchNode& n : pinned.nodes) {
            if (!surfaceFree(n)) continue;
            n.isFixed = true;
            n.moveTolerance = 0.0;
        }
        RemeshResult again = backend.run(pinned);
        if (again.success) {
            const PatchCheck c2 = checkPatchResult(task, again);
            if (c2.ok) {
                std::ostringstream m;
                m.precision(9);
                m << again.message << " — re-run with the surface nodes pinned (moving them changed the signed volume " << c.volBefore
                  << " -> " << c.volAfter << ")";
                again.message = m.str();
                rerunPinned = true;
                return again;
            }
            c = c2;   // 묶고도 어긋났다 — 그 값을 말한다
        }
    }
    r.success = false;
    r.message = std::string(backend.name()) + ": the result does not fill the patch as it was (" + c.describe() + ") — patch not used";
    return r;
}

// (b0,b1,b2,b3) 가 (a0,a1,a2,a3) 의 짝 치환인가 — 같은 네 절점을 같은 방향(같은 부호 부피)으로 적었나. 절점이 다르면 false
bool evenPermutation(const int a[4], const int b[4]) {
    int pos[4];
    for (int i = 0; i < 4; ++i) {
        pos[i] = -1;
        for (int k = 0; k < 4; ++k)
            if (a[k] == b[i]) pos[i] = k;
        if (pos[i] < 0) return false;
    }
    int inversions = 0;
    for (int i = 0; i < 4; ++i)
        for (int k = i + 1; k < 4; ++k)
            if (pos[i] > pos[k]) ++inversions;
    return inversions % 2 == 0;
}

int volumeSign(const Vector3D& p0, const Vector3D& p1, const Vector3D& p2, const Vector3D& p3) {
    const double v = (p1 - p0).dot((p2 - p0).cross(p3 - p0));
    return v > 0.0 ? 1 : (v < 0.0 ? -1 : 0);
}

}  // namespace

RemeshSummary RemeshOrchestrator::run(Mesh& mesh) {
    RemeshSummary s;
    s.minJacBefore = std::numeric_limits<double>::max();
    s.minJacAfter  = std::numeric_limits<double>::max();

    // 1. Extract patches.
    PatchExtractor ext(patchCfg_);
    auto patches = ext.extract(mesh);
    s.patchCount = (int)patches.size();
    if (!ext.getLastDiagnostic().empty()) {
        s.messages.push_back("[extractor] " + ext.getLastDiagnostic());
    }
    if (patches.empty()) {
        s.minJacBefore = 0.0;
        s.minJacAfter  = 0.0;
        return s;
    }

    // 2. Per-patch process.
    long long nextNodeId = (long long)std::max(findMaxNodeId(mesh), nodeFloor_) + 1;
    long long nextElemId = (long long)std::max(findMaxElemId(mesh), elemFloor_) + 1;

    for (auto& patch : patches) {
        bool rerun = false;
        RemeshResult r = runChecked(*backend_, patch.task, rerun);

        if (r.minJacBefore < s.minJacBefore) s.minJacBefore = r.minJacBefore;

        // Fallback: if primary backend failed and a fallback is available,
        // try the fallback before declaring this patch a loss.
        if (!r.success && fallback_) {
            std::ostringstream warn;
            warn << "[patch fallback] " << backend_->name() << " failed ("
                 << r.message << "); trying " << fallback_->name();
            s.messages.push_back(warn.str());
            r = runChecked(*fallback_, patch.task, rerun);
        }

        if (!r.success) {
            ++s.patchFailed;
            std::ostringstream msg;
            msg << "[patch fail] " << backend_->name() << ": " << r.message;
            s.messages.push_back(msg.str());
            if (r.minJacBefore < s.minJacAfter) s.minJacAfter = r.minJacBefore;
            continue;
        }

        // ★안 바뀐 사면체는 원래 번호 그대로(2026-12-05 · δ8b 4-2 · 사용자 결정 「계속 모두 고친다」 — δ7b 의 「안 바뀐 사면체 번호를 다시
        //   매김」). 예전엔 패치의 사면체를 모두 지우고 산출을 가장 큰 번호 다음으로 끼웠다 — 아무것도 안 바꾼 패치(localimprove 가 옮기기 ·
        //   뒤집기 · 나눔을 하나도 받지 않았다 · TetGen 이 같은 사면체를 다시 지었다)도 번호가 다 바뀌어 그 번호를 가리키는 카드(세트 · 이력 ·
        //   초기 응력)가 어긋났다. 이제 산출 사면체의 절점 넷이 원래 패치 요소의 절점 넷과 같고, 그 요소의 절점 차례로 적어도 산출의 방향이
        //   그대로이며(짝 치환), 부호 부피의 부호가 원래와 같으면 그 요소를 지우지 않고 그대로 둔다 — 번호 · 절점 차례 · 파트 · 변형 표지 ·
        //   스칼라 절점까지 원래대로다(옮긴 절점의 자리는 아래 2a 가 쓴다). 그 밖의 산출 사면체만 새 번호로 끼운다. 부호는 2a 가 절점을 옮기기
        //   전에 원래 자리로 잰다
        std::vector<int> keptEid(r.tets.size(), -1);   // 산출 사면체 → 그대로 남는 원래 요소(없으면 -1)
        std::set<int> keptIds;
        {
            std::map<std::array<int, 4>, int> byNodes;   // 원래 패치 요소의 절점 넷(작은 것부터) → EID
            for (int eid : patch.originalElemIds) {
                auto it = mesh.elements.find(eid);
                if (it == mesh.elements.end()) continue;
                std::array<int, 4> key{it->second.nodeIds[0], it->second.nodeIds[1], it->second.nodeIds[2], it->second.nodeIds[3]};
                std::sort(key.begin(), key.end());
                byNodes.emplace(key, eid);   // 같은 네 절점의 사면체가 둘인 엉킨 덱 — 앞 것만 짝이 된다
            }
            const size_t inputs = patch.patchToOrig.size();
            for (size_t ti = 0; ti < r.tets.size(); ++ti) {
                const PatchTet& t = r.tets[ti];
                int g[4];
                bool allInput = true;
                for (int k = 0; k < 4 && allInput; ++k) {
                    const int idx = t.n[k];
                    allInput = idx >= 0 && (size_t)idx < inputs && patch.patchToOrig[idx] >= 0;
                    if (allInput) g[k] = patch.patchToOrig[idx];
                }
                if (!allInput) continue;
                std::array<int, 4> key{g[0], g[1], g[2], g[3]};
                std::sort(key.begin(), key.end());
                const auto hit = byNodes.find(key);
                if (hit == byNodes.end() || keptIds.count(hit->second)) continue;
                const Element& oe = mesh.elements.at(hit->second);
                const int orig[4] = {oe.nodeIds[0], oe.nodeIds[1], oe.nodeIds[2], oe.nodeIds[3]};
                if (!evenPermutation(orig, g)) continue;
                const Node* q[4];
                bool have = true;
                for (int k = 0; k < 4; ++k) have = have && (q[k] = mesh.getNode(orig[k])) != nullptr;
                if (!have) continue;
                const int signBefore = volumeSign(q[0]->position, q[1]->position, q[2]->position, q[3]->position);
                const int signAfter = volumeSign(r.nodes[t.n[0]].position, r.nodes[t.n[1]].position, r.nodes[t.n[2]].position,
                                                 r.nodes[t.n[3]].position);
                if (signBefore != signAfter) continue;
                keptEid[ti] = hit->second;
                keptIds.insert(hit->second);
            }
        }

        // ★새 번호가 LS-DYNA 정수 상한(2147483647 — Vol_I 19325)을 넘게 되면 이 패치부터 손대지 않는다(2026-11-21). 예전엔 int 가
        //   넘쳐 음수 번호의 절점 · 솔리드가 rc 0 으로 나갔다(요소 번호가 상한인 셸 하나만 있어도). 메시를 바꾸기 **전에** 센다
        {
            long long newNodes = 0;
            for (size_t i = 0; i < r.nodes.size(); ++i)
                if (i >= patch.patchToOrig.size() || patch.patchToOrig[i] < 0) ++newNodes;
            const long long lastNode = nextNodeId + newNodes - 1;
            const long long newTets = (long long)r.tets.size() - (long long)keptIds.size();   // 그대로 남는 요소는 새 번호를 쓰지 않는다
            const long long lastElem = nextElemId + newTets - 1;
            const bool nodeOver = newNodes > 0 && lastNode > 2147483647LL;
            if (nodeOver || (newTets > 0 && lastElem > 2147483647LL)) {
                idError_ = std::string(nodeOver ? "새 절점 번호 " : "새 요소 번호 ") + std::to_string(nodeOver ? lastNode : lastElem) +
                           " — LS-DYNA 정수 상한 2147483647 을 넘는다. 이 덱 위로는 번호를 더 낼 수 없다 — 덱의 번호를 낮춘 뒤 다시 돌린다";
                break;
            }
        }

        // 2a. Decide global node IDs for each patch-local index.
        //     - patch.patchToOrig[i] >= 0  -> existing global node, keep ID.
        //       update its position to r.nodes[i].position (free-flagged
        //       boundary or interior node may have moved during smoothing).
        //     - patch.patchToOrig[i] == -1 -> backend added a new node;
        //       this typically only happens for indices >=
        //       patch.patchToOrig.size().
        //     - new nodes appended by backend (i >= patch.patchToOrig.size())
        //       get fresh global IDs.
        std::vector<int> patchIdxToGlobalId(r.nodes.size(), -1);
        size_t inputCount = patch.patchToOrig.size();

        for (size_t i = 0; i < r.nodes.size(); ++i) {
            int globalId;
            if (i < inputCount && patch.patchToOrig[i] >= 0) {
                globalId = patch.patchToOrig[i];
                Node* existing = mesh.getNode(globalId);
                if (existing) {
                    existing->position = r.nodes[i].position;
                    existing->setMappedPosition(r.nodes[i].position);
                } else {
                    // Defensive: re-add if somehow missing.
                    Node n(globalId, r.nodes[i].position);
                    n.setMappedPosition(r.nodes[i].position);
                    mesh.addNode(n);
                }
            } else {
                globalId = (int)nextNodeId++;
                Node n(globalId, r.nodes[i].position);
                n.setMappedPosition(r.nodes[i].position);
                mesh.addNode(n);
                ++s.nodesAdded;
            }
            patchIdxToGlobalId[i] = globalId;
        }
        // 나눔 절점의 부모를 전역 번호로(사용자 결정 A3-2) — 덧붙인 절점 k 는 패치 차례 inputCount + k 다
        for (size_t k = 0; k < r.newNodeParents.size() && inputCount + k < r.nodes.size(); ++k) {
            const auto& pq = r.newNodeParents[k];
            s.splitNodes.push_back({patchIdxToGlobalId[inputCount + k], patchIdxToGlobalId[(size_t)pq[0]], patchIdxToGlobalId[(size_t)pq[1]]});
        }

        // ★물려주기(2026-12-04 · δ6a 설계 「권고대로」 · δ7b) — 패치의 부모 사면체가 모두 같은 옵션 변형(키워드 · 칸 폭 · 덧카드 원문 —
        //   `_ORTHO` 의 A · D · `_DOF` 의 NS · 변환 옵션 `_TET4TOTET10` …)이면 새 사면체가 그 키워드 · 덧카드를 그대로 받는다. 모두 맨 요소면
        //   할 일이 없다. 섞였으면(맨 요소와 변형 · 다른 덧카드) 물려줄 부모가 하나로 정해지지 않는다 — 부모의 표지를 그대로 두고, 부른 쪽
        //   (tetremesh)이 지워진 요소의 표지를 보고 쓰지 않는다(rc 1 — 예전과 같다)
        const Mesh::ElementVariant* inherit = nullptr;
        bool uniform = true;
        {
            auto sameExtra = [](const std::vector<std::string>& a, const std::vector<std::string>& b) {
                if (a.size() != b.size()) return false;
                for (size_t i = 0; i < a.size(); ++i) {
                    std::string x = a[i], y = b[i];
                    while (!x.empty() && (x.back() == ' ' || x.back() == '\r')) x.pop_back();
                    while (!y.empty() && (y.back() == ' ' || y.back() == '\r')) y.pop_back();
                    if (x != y) return false;
                }
                return true;
            };
            bool first = true;
            for (int eid : patch.originalElemIds) {
                if (keptIds.count(eid)) continue;   // 그대로 남는 요소는 제 표지를 지닌다 — 새 사면체의 부모는 지워지는 요소다(4-2)
                const Mesh::ElementVariant* v = mesh.variantOf(eid);
                if (first) { inherit = v; first = false; continue; }
                if (!v != !inherit) { uniform = false; break; }
                if (v && (v->kw != inherit->kw || v->fw != inherit->fw || !sameExtra(v->extra, inherit->extra))) { uniform = false; break; }
            }
            if (!uniform) inherit = nullptr;
        }
        // 지우기 전에 베껴 둔다(아래에서 부모의 표지를 지운다)
        const bool doInherit = inherit != nullptr;
        const Mesh::ElementVariant inheritCopy = doInherit ? *inherit : Mesh::ElementVariant{};
        std::vector<int> inheritScalars;
        if (doInherit) {
            for (int eid : patch.originalElemIds) {
                if (keptIds.count(eid)) continue;
                auto ns = mesh.elementScalarNodes.find(eid);
                if (ns != mesh.elementScalarNodes.end()) inheritScalars = ns->second;
                break;   // 지워지는 첫 부모의 것(부모가 모두 같은 변형일 때만 여기에 온다)
            }
        }
        inherit = nullptr;

        // 2b. Remove original patch elements — 그대로 남는 요소(위)는 빼고.
        int origPid = -1;
        for (int eid : patch.originalElemIds) {
            auto it = mesh.elements.find(eid);
            if (it == mesh.elements.end()) continue;
            if (origPid < 0) origPid = it->second.partId;
            if (keptIds.count(eid)) { ++s.elementsKept; continue; }
            mesh.elements.erase(it);
            if (doInherit) {   // 받은 표지는 새 사면체로 옮긴다(섞인 패치는 남겨 부른 쪽이 거절하게)
                mesh.elementVariants.erase(eid);
                mesh.elementScalarNodes.erase(eid);
            }
            ++s.elementsRemoved;
        }
        if (origPid < 0) origPid = 1;

        // 2c. Insert new TET4 elements — 그대로 남은 요소와 짝인 산출 사면체는 넣지 않는다.
        std::vector<int> nowIds(keptIds.begin(), keptIds.end());   // 끼운 뒤 이 패치의 사면체(남긴 것 · 새것)
        for (size_t ti = 0; ti < r.tets.size(); ++ti) {
            if (keptEid[ti] >= 0) continue;
            const PatchTet& t = r.tets[ti];
            int newId = (int)nextElemId++;
            nowIds.push_back(newId);
            std::array<int, 8> nodeIds;
            int g0 = patchIdxToGlobalId[t.n[0]];
            int g1 = patchIdxToGlobalId[t.n[1]];
            int g2 = patchIdxToGlobalId[t.n[2]];
            int g3 = patchIdxToGlobalId[t.n[3]];
            nodeIds[0] = g0;
            nodeIds[1] = g1;
            nodeIds[2] = g2;
            nodeIds[3] = g3;
            // LS-DYNA TET4 stored as degenerate HEX8: n4..n7 = n3
            nodeIds[4] = g3;
            nodeIds[5] = g3;
            nodeIds[6] = g3;
            nodeIds[7] = g3;
            Element e(newId, origPid, nodeIds);
            e.type = ElementType::TET4;
            mesh.addElement(e);
            if (doInherit) {
                mesh.elementVariants[newId] = inheritCopy;
                if (!inheritScalars.empty()) mesh.elementScalarNodes[newId] = inheritScalars;
            }
            ++s.elementsAdded;
        }

        // ★쓰기 전 관문 ③(2026-12-05 · δ8b · 사용자 결정 「둔다」) — 끼운 바로 뒤 메시에서 이 패치의 사면체가 한 번 쓰는 면이 패치 겉면과
        //   같은지 다시 잰다(백엔드 산출을 잰 패치마다 검증과 따로 — 번호 맞추기 · 남긴 요소까지 본다). 어긋난 패치는 세어 두고 tetremesh 가
        //   쓰기 전에 보고 쓰지 않는다(rc 1). 반복 모드에서 뒤 패치가 앞 패치의 자리를 다시 짜도 패치마다 제때 잰 값이다
        {
            std::vector<TriKey> skin;
            skin.reserve(patch.task.boundaryTris.size());
            for (const PatchTri& bt : patch.task.boundaryTris)
                skin.push_back(triKey(patch.patchToOrig[bt.n[0]], patch.patchToOrig[bt.n[1]], patch.patchToOrig[bt.n[2]]));
            const SkinDiff sd = patchSkinInMesh(mesh, nowIds, skin);
            if (sd.added > 0 || sd.missing > 0) {
                ++s.skinBadPatches;
                s.skinAdded += sd.added;
                s.skinMissing += sd.missing;
                std::ostringstream m;
                m << "[patch skin] " << backend_->name() << ": after splicing, the patch skin is +" << sd.added << " -" << sd.missing
                  << " faces off";
                s.messages.push_back(m.str());
            }
        }

        ++s.patchSucceeded;
        if (rerun) ++s.patchRerunPinned;
        s.messages.push_back("[patch ok] " + std::string(backend_->name()) +
                             ": " + r.message);
        if (r.minJacAfter < s.minJacAfter) s.minJacAfter = r.minJacAfter;
    }

    if (s.minJacBefore == std::numeric_limits<double>::max()) s.minJacBefore = 0.0;
    if (s.minJacAfter  == std::numeric_limits<double>::max()) s.minJacAfter  = 0.0;
    return s;
}

RemeshSummary RemeshOrchestrator::report(const Mesh& mesh) {
    // Mesh is taken by const ref but PatchExtractor needs Mesh& (it
    // doesn't actually mutate; cast is safe). Only quality is reported,
    // no backend invocation, no node/element changes.
    PatchExtractor ext(patchCfg_);
    auto patches = ext.extract(const_cast<Mesh&>(mesh));

    RemeshSummary s;
    s.patchCount = (int)patches.size();
    s.minJacBefore = std::numeric_limits<double>::max();
    s.minJacAfter  = 0.0;
    if (!ext.getLastDiagnostic().empty()) {
        s.messages.push_back("[extractor] " + ext.getLastDiagnostic());
    }

    // Per-patch quality histogram: count by bucket.
    int buckets[6] = {0,0,0,0,0,0};  // <0, [0,0.1), [0.1,0.2), [0.2,0.5), [0.5,0.7), [0.7,1]
    auto bucket = [](double q) {
        if (q < 0.0)   return 0;
        if (q < 0.1)   return 1;
        if (q < 0.2)   return 2;
        if (q < 0.5)   return 3;
        if (q < 0.7)   return 4;
        return 5;
    };

    for (auto& patch : patches) {
        for (const auto& t : patch.task.originalTets) {
            const Vector3D& p0 = patch.task.nodes[t.n[0]].position;
            const Vector3D& p1 = patch.task.nodes[t.n[1]].position;
            const Vector3D& p2 = patch.task.nodes[t.n[2]].position;
            const Vector3D& p3 = patch.task.nodes[t.n[3]].position;
            Vector3D e1 = p1 - p0, e2 = p2 - p0, e3 = p3 - p0;
            double V = e1.dot(e2.cross(e3)) / 6.0;
            double e01 = (p1 - p0).magnitude();
            double e02 = (p2 - p0).magnitude();
            double e03 = (p3 - p0).magnitude();
            double e12 = (p2 - p1).magnitude();
            double e13 = (p3 - p1).magnitude();
            double e23 = (p3 - p2).magnitude();
            double maxE = std::max({e01, e02, e03, e12, e13, e23});
            double q = (maxE > 1e-12)
                       ? (V / (maxE * maxE * maxE)) / 0.11785113019775793
                       : 0.0;
            if (q < s.minJacBefore) s.minJacBefore = q;
            ++buckets[bucket(q)];
        }
    }
    if (s.minJacBefore == std::numeric_limits<double>::max()) s.minJacBefore = 0.0;

    std::ostringstream m;
    m << "[quality histogram across "
      << (buckets[0]+buckets[1]+buckets[2]+buckets[3]+buckets[4]+buckets[5])
      << " TETs in selected patches]\n"
      << "  scaled Jac < 0          : " << buckets[0] << " (inverted)\n"
      << "  scaled Jac [ 0  , 0.10) : " << buckets[1] << " (very poor)\n"
      << "  scaled Jac [0.10, 0.20) : " << buckets[2] << " (poor)\n"
      << "  scaled Jac [0.20, 0.50) : " << buckets[3] << " (acceptable)\n"
      << "  scaled Jac [0.50, 0.70) : " << buckets[4] << " (good)\n"
      << "  scaled Jac [0.70, 1.00] : " << buckets[5] << " (excellent)";
    s.messages.push_back(m.str());
    return s;
}

namespace {

// Independently compute the worst scaled-Jac among TET4 elements whose
// 4 vertices all lie in `region`. Used by runIterative to track quality
// without depending on backend-reported values (which can be 0 when a
// backend stub returns failure without scoring).
double regionMinScaledJac(const Mesh& mesh, const std::set<int>& region) {
    static const double EQ_NORM = 0.11785113019775793;  // sqrt(2)/12
    double mn = std::numeric_limits<double>::max();
    for (const auto& kv : mesh.elements) {
        const Element& e = kv.second;
        if (e.type != ElementType::TET4) continue;
        bool inside = true;
        for (int j = 0; j < 4; ++j) {
            if (region.find(e.nodeIds[j]) == region.end()) { inside = false; break; }
        }
        if (!inside) continue;
        const Node* p0 = mesh.getNode(e.nodeIds[0]);
        const Node* p1 = mesh.getNode(e.nodeIds[1]);
        const Node* p2 = mesh.getNode(e.nodeIds[2]);
        const Node* p3 = mesh.getNode(e.nodeIds[3]);
        if (!p0 || !p1 || !p2 || !p3) continue;
        Vector3D e1 = p1->position - p0->position;
        Vector3D e2 = p2->position - p0->position;
        Vector3D e3 = p3->position - p0->position;
        double V = e1.dot(e2.cross(e3)) / 6.0;
        double e01 = (p1->position - p0->position).magnitude();
        double e02 = (p2->position - p0->position).magnitude();
        double e03 = (p3->position - p0->position).magnitude();
        double e12 = (p2->position - p1->position).magnitude();
        double e13 = (p3->position - p1->position).magnitude();
        double e23 = (p3->position - p2->position).magnitude();
        double maxE = std::max({e01, e02, e03, e12, e13, e23});
        if (maxE < 1e-12) continue;
        double q = (V / (maxE * maxE * maxE)) / EQ_NORM;
        if (q < mn) mn = q;
    }
    return (mn == std::numeric_limits<double>::max()) ? 0.0 : mn;
}

}  // namespace

RemeshOrchestrator::IterativeResult
RemeshOrchestrator::runIterative(Mesh& mesh, const IterativeOptions& opts) {
    IterativeResult result;
    result.bestIteration = -1;
    result.bestMinJac = -std::numeric_limits<double>::max();

    // Strategy chain — only NON-DESTRUCTIVE stages, as per user policy
    // "요소를 쪼개기보다는 리메쉬를 해야" (rebuild rather than subdivide):
    //   stage 0: TetGen CDT remesh (boundary-preserving, true topology rebuild)
    //   stage 1: smoothing + 2-3 swap (Laplacian + topology repair, no subdivide)
    // Subdivide is INTENTIONALLY excluded — it monotonically increases
    // element count without improving worst-case Jacobian and was observed
    // to drive minJac negative on bent/thin patches.
    auto tetgenRemesh = std::make_shared<TetGenRemesher>();
    auto smoothSwap   = std::make_shared<LocalImproveRemesher>();

    PatchExtractor::Config savedCfg = patchCfg_;
    bool startedExplicit =
        (patchCfg_.selectionMode == PatchExtractor::SelectionMode::EXPLICIT_IDS);

    // Track the *physical region* we're working in via node IDs. After a
    // stage rebuilds elements, original element IDs are gone but the bulk
    // of the nodes remain (only subdivide adds new interior nodes). We
    // use this set to re-derive explicit element IDs each iteration so
    // BAD_QUALITY scanning never escapes the user-selected region into
    // the rest of the mesh (which previously caused unbounded growth).
    std::set<int> trackedNodeIds;
    {
        PatchExtractor probe(patchCfg_);
        auto patches0 = probe.extract(mesh);
        for (const auto& p : patches0) {
            for (int nid : p.originalNodeIds) trackedNodeIds.insert(nid);
        }
    }

    auto rebuildExplicitFromRegion = [&]() {
        std::vector<int> ids;
        ids.reserve(trackedNodeIds.size());
        for (const auto& kv : mesh.elements) {
            const Element& e = kv.second;
            if (e.type != ElementType::TET4) continue;
            // TET4 stored as degenerate HEX8: nodes 0..3 are the real verts.
            bool inside = true;
            for (int j = 0; j < 4; ++j) {
                if (trackedNodeIds.find(e.nodeIds[j]) == trackedNodeIds.end()) {
                    inside = false;
                    break;
                }
            }
            if (inside) ids.push_back(kv.first);
        }
        return ids;
    };

    auto refreshTrackedNodes = [&](const std::vector<int>& currentIds) {
        for (int eid : currentIds) {
            auto it = mesh.elements.find(eid);
            if (it == mesh.elements.end()) continue;
            const Element& e = it->second;
            for (int j = 0; j < 4; ++j) trackedNodeIds.insert(e.nodeIds[j]);
        }
    };

    Mesh bestMesh = mesh;
    double prevMinJac = -std::numeric_limits<double>::max();

    for (int iter = 0; iter < opts.maxIterations; ++iter) {
        // For every iteration (including iter 0 when started bad-quality),
        // pin the selection to the tracked region. This stops bad-quality
        // mode from leaking into healthy parts of the mesh, and keeps
        // explicit_ids "seed" elements in sync with current mesh state
        // after stages mutate IDs.
        std::vector<int> currentIds = rebuildExplicitFromRegion();
        if (currentIds.empty()) {
            // Region completely consumed (shouldn't happen in normal flow);
            // bail rather than trigger a global scan.
            break;
        }
        patchCfg_.selectionMode      = PatchExtractor::SelectionMode::EXPLICIT_IDS;
        patchCfg_.selectedElementIds = currentIds;
        // Region already encompasses what we want; don't grow it further.
        patchCfg_.ringExpand         = (iter == 0 ? savedCfg.ringExpand : 0);

        RemeshSummary aggregate;
        // True quality of the region BEFORE this iteration's stages.
        aggregate.minJacBefore = regionMinScaledJac(mesh, trackedNodeIds);
        aggregate.minJacAfter  = aggregate.minJacBefore;

        // Stage 0: TetGen CDT remesh — true topology rebuild that respects
        // the patch boundary triangulation. When TetGen is not built in,
        // each patch returns success=false and we fall through to stage 1.
        {
            patchCfg_.allowSubdivide     = false;
            patchCfg_.selectedElementIds = currentIds;
            patchCfg_.ringExpand         = (iter == 0 ? savedCfg.ringExpand : 0);
            auto savedBackend = backend_;
            backend_ = tetgenRemesh;
            RemeshSummary s = run(mesh);
            backend_ = savedBackend;
            aggregate.patchCount      += s.patchCount;
            aggregate.patchSucceeded  += s.patchSucceeded;
            aggregate.patchFailed     += s.patchFailed;
            aggregate.elementsRemoved += s.elementsRemoved;
            aggregate.elementsAdded   += s.elementsAdded;
            aggregate.elementsKept    += s.elementsKept;
            aggregate.nodesAdded      += s.nodesAdded;
            aggregate.splitNodes.insert(aggregate.splitNodes.end(), s.splitNodes.begin(), s.splitNodes.end());
            aggregate.skinBadPatches  += s.skinBadPatches;
            aggregate.skinAdded       += s.skinAdded;
            aggregate.skinMissing     += s.skinMissing;
            aggregate.patchRerunPinned += s.patchRerunPinned;
            currentIds = rebuildExplicitFromRegion();
            refreshTrackedNodes(currentIds);
            double regionAfter = regionMinScaledJac(mesh, trackedNodeIds);
            aggregate.minJacAfter = regionAfter;
            if (opts.verbose) {
                std::ostringstream m;
                m << "  [stage tetgen-cdt]   patches=" << s.patchCount
                  << "  minJac region " << aggregate.minJacBefore
                  << " -> " << regionAfter;
                if (s.patchFailed > 0) m << " (failed=" << s.patchFailed << ")";
                aggregate.messages.push_back(m.str());
            }
        }

        // Stage 1: Laplacian smoothing + 2-3 swap on the (now post-CDT)
        // mesh. Cleans up sliver tets that survived TetGen and polishes
        // interior node positions. NO subdivide.
        if (aggregate.minJacAfter < opts.qualityTarget && !currentIds.empty()) {
            patchCfg_.allowSubdivide     = false;
            patchCfg_.selectedElementIds = currentIds;
            patchCfg_.ringExpand         = 0;
            auto savedBackend = backend_;
            backend_ = smoothSwap;
            double before = aggregate.minJacAfter;
            RemeshSummary s = run(mesh);
            backend_ = savedBackend;
            aggregate.patchSucceeded += s.patchSucceeded;
            aggregate.elementsRemoved += s.elementsRemoved;
            aggregate.elementsAdded   += s.elementsAdded;
            aggregate.elementsKept    += s.elementsKept;
            aggregate.nodesAdded      += s.nodesAdded;
            aggregate.splitNodes.insert(aggregate.splitNodes.end(), s.splitNodes.begin(), s.splitNodes.end());
            aggregate.skinBadPatches  += s.skinBadPatches;
            aggregate.skinAdded       += s.skinAdded;
            aggregate.skinMissing     += s.skinMissing;
            aggregate.patchRerunPinned += s.patchRerunPinned;
            currentIds = rebuildExplicitFromRegion();
            refreshTrackedNodes(currentIds);
            double regionAfter = regionMinScaledJac(mesh, trackedNodeIds);
            aggregate.minJacAfter = regionAfter;
            if (opts.verbose) {
                std::ostringstream m;
                m << "  [stage smooth+swap]  patches=" << s.patchCount
                  << "  minJac region " << before << " -> " << regionAfter;
                aggregate.messages.push_back(m.str());
            }
        }
        (void)startedExplicit;

        if (aggregate.minJacBefore == std::numeric_limits<double>::max())
            aggregate.minJacBefore = 0.0;
        if (aggregate.minJacAfter == std::numeric_limits<double>::max())
            aggregate.minJacAfter = 0.0;

        result.perIteration.push_back(aggregate);
        result.iterationsRun = iter + 1;

        double curMinJac = aggregate.minJacAfter;
        if (curMinJac > result.bestMinJac) {
            result.bestMinJac    = curMinJac;
            result.bestIteration = iter;
            if (opts.keepBest) bestMesh = mesh;
        }

        if (curMinJac >= opts.qualityTarget) {
            result.targetReached = true;
            break;
        }
        if (aggregate.patchCount == 0) break;
        if (iter > 0 && std::abs(curMinJac - prevMinJac) < opts.convergenceTol) {
            break;
        }
        prevMinJac = curMinJac;
    }

    if (opts.keepBest && result.bestIteration >= 0) {
        mesh = bestMesh;
    }
    patchCfg_ = savedCfg;
    return result;
}

}  // namespace remesh
}  // namespace KooRemapper
