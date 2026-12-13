#pragma once

#include "remesh/Remesher.h"

// Knowledge graph (lat.md):
//   @lat: [[modules/remesh]]

namespace KooRemapper {
namespace remesh {

// =============================================================================
// LocalImproveRemesher  --  Phase A backend
//
// Self-contained TET mesh improvement without an external library. Every
// operation is accepted only when it RAISES the worst scaled Jacobian of the
// tets it touches, and the patch boundary triangles are never changed:
//
//   1. Smoothing of free nodes (patch-interior nodes; flat-surface nodes in
//      their tangent plane when surface_move_tolerance > 0) toward the
//      centroid of the incident-tet centroids — full, half or quarter step.
//   2. Flips on patch-interior faces / edges: 2-3 (a face shared by two tets
//      becomes an edge shared by three) and 3-2 (an edge with exactly three
//      tets around it is removed). New tets inherit the deck orientation and
//      must all have positive volume, so the signed volume is unchanged and
//      nothing overlaps.
//   3. Split (allow_subdivide): a patch-interior edge of a bad tet (longest
//      first) is cut at its midpoint, every tet around it in two; the new
//      node is then smoothed. Kept only when the worst tet around the edge
//      improved and — unless one of them was inverted — no more of them fall
//      below the target than before; otherwise undone.
//
// ★2026-12-04 (δ7b · user decision "localimprove 고친다"): before, the 2-3
// validity test was empty (each child was flipped to positive on its own, so
// overlapping children of a non-convex bipyramid were accepted), the split
// put a centroid into every bad tet each outer iteration (two of the four
// children keep the parent's longest edge at a quarter of its volume — the
// count grew x4 and the worst Jacobian fell x4 per iteration) and smoothing
// never moved a node next to an inverted tet. A jiggled 1296-tet box came out
// as 32597 tets, volume 216 -> 275, 3033 faces shared by 3+ tets, rc 0.
//
// Limitation vs. Phase B (TetGen): no re-tetrahedralisation of the patch. A
// bad tet whose four nodes are all fixed (patch boundary) and that no flip or
// split improves stays as it is.
// =============================================================================

class LocalImproveRemesher : public Remesher {
public:
    LocalImproveRemesher() = default;
    ~LocalImproveRemesher() override = default;

    RemeshResult run(const RemeshTask& task) override;
    const char* name() const override { return "LocalImprove"; }
};

}  // namespace remesh
}  // namespace KooRemapper
