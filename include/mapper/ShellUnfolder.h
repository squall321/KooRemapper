#pragma once

#include "core/ShellMesh.h"
#include "core/Vector3D.h"
#include "generator/CurveInterpolator.h"  // For Vector2D
#include <map>
#include <vector>

// Knowledge graph (lat.md):
//   @lat: [[modules/mapper]]

namespace KooRemapper {

/**
 * Edge-length preserving shell unfolder
 *
 * Takes a bent QUAD4 shell mesh and flattens it onto the XY plane
 * while preserving edge lengths. Uses BFS propagation from a start element.
 *
 * For developable surfaces (single curvature), the unfolding is exact.
 * For non-developable surfaces, a distortion warning is issued.
 */
class ShellUnfolder {
public:
    ShellUnfolder() = default;

    /**
     * Unfold the bent shell mesh onto the XY plane
     * @param bentShell The bent shell mesh (with connectivity built)
     * @return true on success
     */
    bool unfold(const ShellMesh& bentShell);
    bool unfoldFromInside(const ShellMesh& bentShell, const ShellUnfolder& first);   // 펼 수 없는 면을 가장 안쪽 요소에서 — first 보다 덜 찌그러질 때만 참

    // Results
    const std::map<int, Vector2D>& getFlatPositions() const { return flatPositions_; }
    size_t getUnfoldedCount() const { return unfoldedCount_; }   // 시작 요소에서 모서리로 이어져 펼친 요소 수

    // Get bounding box of unfolded mesh
    void getBoundingBox(Vector2D& minP, Vector2D& maxP) const;
    double getTotalLengthX() const;
    double getTotalLengthY() const;

    // Distortion metrics
    double getMaxDistortion() const { return maxDistortion_; }
    double getAvgDistortion() const { return avgDistortion_; }

    // Get the flat node positions for a specific element
    std::array<Vector2D, 4> getElementFlatPositions(const ShellElement& elem) const;

private:
    std::map<int, Vector2D> flatPositions_;  // nodeId -> 2D position
    size_t unfoldedCount_ = 0;
    double maxDistortion_ = 0.0;
    double avgDistortion_ = 0.0;

    bool spread(const ShellMesh& bentShell, int startElemId);
    int innermostElement(const ShellMesh& mesh, const std::vector<int>& boundary) const;

    // Place the first element on the XY plane
    void placeStartElement(const ShellMesh& mesh, const ShellElement& elem);

    // Place a neighbor element across a shared edge
    // `parent` 는 BFS 로 **이미 배치된** 쪽 요소다. 새 요소를 공유 변의 어느 쪽에 둘지는
    // 그 요소의 비공유 절점으로만 결정할 수 있다 — 배치된 전 절점에서 '가까운' 것을 고르면
    // 같은 쪽 요소를 기준으로 집어 시트가 공유 변 위로 접힌다(평면 셸의 전개가 항등이 아니게 된다).
    void placeNeighborElement(const ShellMesh& mesh,
                              const ShellElement& elem,
                              const ShellElement& parent,
                              int sharedNode0, int sharedNode1);

    // Compute 2D position from two known points and distances
    // Returns the point on the "left" side of p0->p1 direction
    Vector2D triangulate(const Vector2D& p0, const Vector2D& p1,
                         double d0, double d1) const;

    // 펼친 판을 돌려 테두리의 주된 방향을 축에 맞춘다
    void alignToBoundary(const ShellMesh& mesh);

    // Compute area distortion between bent and flat element
    double computeDistortion(const ShellMesh& mesh, const ShellElement& elem) const;
};

} // namespace KooRemapper
