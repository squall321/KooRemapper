#pragma once

#include "core/Vector3D.h"
#include <array>
#include <string>
#include <utility>
#include <vector>

// Knowledge graph (lat.md):
//   @lat: [[modules/remesh]]

namespace KooRemapper {
namespace remesh {

// =============================================================================
// Self-contained patch description passed to a Remesher backend.
//
// Coordinates use PATCH-LOCAL indices (0..nodes.size()-1), NOT original mesh
// node IDs. The orchestrator translates between original mesh IDs and patch
// indices on the way in / out. This isolates the backend from global mesh
// state so it can run on any subset of TETs without dragging the whole mesh.
//
// Backends produced for this struct:
//   * LocalImproveRemesher   (Phase A: smoothing + subdivide, no external lib)
//   * TetGenRemesher         (Phase B: third_party/tetgen wrapper)
// Both implement the Remesher abstract interface, so the orchestrator
// switches between them via a config flag.
// =============================================================================

struct PatchNode {
    Vector3D position;       // current physical position
    bool isFixed = true;     // boundary-fixed nodes do NOT move; flat-surface
                             // free nodes may move within tangent plane up to
                             // moveTolerance
    Vector3D tangentNormal;  // surface normal at this node (for free nodes
                             // only; motion constrained to tangent plane).
                             // Length must be 1 if isFixed=false.
    double moveTolerance = 0.0;  // max Euclidean displacement from initial
                                 // position (for free nodes). 0 = no limit.
};

struct PatchTri {
    int n[3];  // patch-local node indices forming a boundary triangle. Order
               // matters: outward normal computed via right-hand rule.
};

struct PatchTet {
    int n[4];  // patch-local node indices. LS-DYNA TET4 vertex convention:
               // n0,n1,n2 form bottom face CCW viewed from n3; n3 is apex.
};

struct RemeshTask {
    std::vector<PatchNode> nodes;
    std::vector<PatchTri> boundaryTris;   // CLOSED surface bounding the patch.
                                          // Backend MUST honor it (preserve
                                          // node positions / topology except
                                          // for nodes flagged isFixed=false).
    std::vector<PatchTet> originalTets;   // existing TETs in the patch. The
                                          // backend replaces them entirely
                                          // with new TETs in the result.
    // 패치 밖 요소가 이미 쓰는 모서리(두 끝이 다 패치 절점 — 패치 차례 번호 쌍, 작은 것 먼저 · 2026-12-04 δ7b). 엉킨 덱(뒤집힌 사면체)에서는
    // 패치 안 뒤집기가 그 모서리를 새로 지으면 밖의 사면체와 같은 면 · 같은 사면체가 생긴다 — LocalImprove 의 뒤집기가 피한다
    std::vector<std::pair<int, int>> outsideEdges;
    // 패치 밖 솔리드의 삼각 면 가운데 절점 셋이 다 패치 절점인 것(패치 차례 번호 셋 · 작은 것부터 · 2026-12-05 δ8b). 패치 겉면이 아닌데
    // 산출이 이런 면을 새로 지으면 밖의 요소와 한 면을 셋 넘게 나눠 쓴다(엉킨 덱에서 TetGen 이 그랬다) — 패치마다 검증(TetCheck)이 잡는다
    std::vector<std::array<int, 3>> outsideFaces;

    // Quality targets used by both backends.
    double minJacobianTarget   = 0.20;    // result TETs aim above this
    double maxAspectRatio      = 8.0;
    double minDihedralDeg      = 10.0;

    // Backend-specific hints (Phase A LocalImprove).
    int    laplacianIters      = 5;       // smoothing passes per outer iter
    int    maxOuterIters       = 3;       // smooth -> subdivide cycles
    bool   allowSubdivide      = true;    // if false, smoothing only

    // Backend-specific hints (Phase B TetGen).
    double tetgenQualityRatio  = 1.4;     // -q radius/edge ratio
    double tetgenMinDihedral   = 10.0;    // -qq minimum dihedral angle
};

struct RemeshResult {
    // Updated nodes: indices [0 .. inputNodes.size()-1] correspond to the
    // SAME patch-local indices the input used. New Steiner / interior nodes
    // appended at indices [inputNodes.size() .. nodes.size()-1].
    // The orchestrator allocates fresh global mesh IDs for the new nodes.
    std::vector<PatchNode> nodes;

    // New TETs replacing the input originalTets entirely. Indices reference
    // the result's nodes vector above.
    std::vector<PatchTet> tets;

    // Diagnostics (not all backends populate every field).
    int newNodeCount   = 0;   // == nodes.size() - input.nodes.size()
    // 덧붙인 절점마다 부모 — 모서리 두 끝의 패치 차례 번호(LocalImprove 의 나눔 · 사용자 결정 A3-2 · 12-19). 덧붙인 차례와 같고, 부모가 앞서
    //   덧붙인 절점일 수도 있다. TetGen(부모 없는 새 형상 절점)은 비운다
    std::vector<std::array<int, 2>> newNodeParents;
    int subdivideCount = 0;   // Phase A: subdivided original TETs
    int swapCount      = 0;   // Phase A: edge swaps applied (future)
    int smoothMoves    = 0;   // Phase A: smoothing displacements
    double minJacBefore = 0.0;
    double minJacAfter  = 0.0;

    bool success = false;
    std::string message;      // human-readable status
};

}  // namespace remesh
}  // namespace KooRemapper
