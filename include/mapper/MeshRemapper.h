#pragma once

#include "core/Mesh.h"
#include "grid/ConnectivityAnalyzer.h"
#include "grid/StructuredGridIndexer.h"
#include "grid/BoundaryExtractor.h"
#include "grid/EdgeCalculator.h"
#include "mapper/ParametricMapper.h"
#include "mapper/UnstructuredMeshAnalyzer.h"
#include <functional>
#include <map>
#include <set>
#include <string>
#include <vector>

// Knowledge graph (lat.md):
//   @lat: [[modules/mapper]]

namespace KooRemapper {

/**
 * Statistics about the mapping operation
 */
struct MappingStats {
    int nodesProcessed;
    int elementsProcessed;
    double minJacobian;
    double maxJacobian;
    double avgJacobian;
    int invalidElements;  // Elements with negative Jacobian
    int reorientedElements;  // Elements whose connectivity was swapped to match source sign
    double processingTimeMs;

    // Source mesh diagnostics (pre-map): tells whether the source flat mesh
    // already has invalid HEX8 elements before mapping starts. Useful for
    // distinguishing "source was bad" from "mapping broke it".
    int sourceHex8Count;
    int sourcePosJacCount;
    int sourceNegJacCount;
    int sourceDegenerateCount;
    double sourceMinJac;
    double sourceMaxJac;

    MappingStats() : nodesProcessed(0), elementsProcessed(0),
                     minJacobian(0), maxJacobian(0), avgJacobian(0),
                     invalidElements(0), reorientedElements(0), processingTimeMs(0),
                     sourceHex8Count(0), sourcePosJacCount(0), sourceNegJacCount(0),
                     sourceDegenerateCount(0), sourceMinJac(0), sourceMaxJac(0) {}
};

/**
 * Main class for remapping an unstructured mesh using a bent structured mesh as reference
 */
class MeshRemapper {
public:
    using ProgressCallback = std::function<void(int percent)>;

    MeshRemapper();
    ~MeshRemapper() = default;

    /**
     * Set the bent structured mesh (reference for bending)
     */
    void setBentMesh(const Mesh* mesh);

    /**
     * Set the flat unstructured mesh (to be mapped)
     */
    void setFlatMesh(const Mesh* mesh);

    /**
     * Run only the bent-mesh analysis (step1 + step2) so that neutral
     * arc lengths and parametric topology are available without paying the
     * cost of node mapping. Used by the bbox-align preprocessor in
     * runMapping() to learn the bent ijk lengths before deciding whether
     * to rescale the source/target mesh. After this returns true, the
     * getNeutralSize{I,J,K}() and getTopologyDiagnostic() accessors are
     * valid; performMapping() can still be called afterward to do the
     * actual mapping.
     */
    bool analyzeBentOnly();

    /**
     * Perform the mapping operation
     * @param useParallel Use parallel processing (default: true)
     * @return true if successful
     */
    bool performMapping(bool useParallel = true);

    /**
     * Get the result mesh (bent unstructured)
     */
    const Mesh& getResult() const { return resultMesh_; }
    Mesh& getResult() { return resultMesh_; }

    /**
     * Get mapping statistics
     */
    const MappingStats& getStats() const { return stats_; }

    /**
     * Get error message if mapping failed
     */
    const std::string& getErrorMessage() const { return errorMessage_; }

    /**
     * Set progress callback
     */
    void setProgressCallback(ProgressCallback callback) {
        progressCallback_ = callback;
    }

    /**
     * Get the neutral grid generator's output size
     */
    double getNeutralSizeI() const;
    double getNeutralSizeJ() const;
    double getNeutralSizeK() const;

    /**
     * Topology diagnostic from ParametricMapper::validateTopology, surfaced
     * for command-level reporting. Empty when no special topology detected.
     */
    const std::string& getTopologyDiagnostic() const { return topologyDiagnostic_; }

    /** Interior-grid lookup statistics from ParametricMapper. */
    long long getGridFilledCount() const { return paramMapper_.getGridFilledCount(); }
    long long getGridTotalCount()  const { return paramMapper_.getGridTotalCount(); }
    bool isGridLookupActive() const { return paramMapper_.isGridLookupActive(); }

    /**
     * step3 이 잰 평판 bbox(`flatMesh_->calculateBoundingBox()`, 요소가 쓰는 절점만).
     * performMapping() 이 성공한 뒤에 유효하다 — 매핑은 평판을 바꾸지 않으므로 다시 재도 같은 값이다.
     */
    void getFlatBounds(Vector3D& minPoint, Vector3D& maxPoint) const {
        minPoint = flatMin_; maxPoint = flatMax_;
    }

    /**
     * Get auto-detected axis mapping: detail XYZ -> bent ijk
     * Returns array of 3 ints; values 0=i, 1=j, 2=k
     */
    void getAxisMap(int out[3]) const {
        out[0] = axisMap_[0]; out[1] = axisMap_[1]; out[2] = axisMap_[2];
    }

    /**
     * Disable auto axis mapping (use identity X->i, Y->j, Z->k)
     */
    void setAxisMapAuto(bool enable) { axisMapAuto_ = enable; }

    /**
     * Force mapped element Jacobians to be strictly positive by swapping
     * connectivity whenever jacBent < 0, regardless of the source element's
     * own Jacobian sign. Default (false) preserves source sign: if source
     * was right-handed, mapped is right-handed; if source was left-handed
     * (CW winding), mapped stays left-handed. Use this when the source
     * has unreliable winding and you want a guaranteed-valid output for
     * LS-DYNA submission. Ignored for elements with |jacBent| < 1e-15.
     */
    void setForcePositive(bool enable) { forcePositive_ = enable; }
    bool getForcePositive() const { return forcePositive_; }

    /**
     * Restrict mapping to nodes referenced by elements with PID in this set.
     * Empty set (default) = no filter, every element-referenced node is
     * mapped. When set, only elements whose partId is in the set contribute
     * to the referenced-node set; nodes NOT referenced by any of those
     * elements (orphans + nodes belonging only to non-target PIDs) pass
     * through with their original positions.
     *
     * Shared-interface caveat: an interface node referenced by both a target
     * PID and a non-target PID IS in the referenced set (because it belongs
     * to a target element) and therefore gets mapped. The non-target PID's
     * element sharing that node will be partially deformed at the interface.
     * If a user wants the non-target PID to stay completely rigid, they
     * should run `disconnect` first to decouple the interface nodes.
     */
    void setTargetPids(const std::set<int>& pids) { targetPids_ = pids; }
    const std::set<int>& getTargetPids() const { return targetPids_; }

    /**
     * Mirror the mapped output along one or more global axes (X / Y / Z).
     * Each axis with the corresponding flag = true gets its node coordinate
     * negated. To preserve element handedness (positive Jacobian), HEX8
     * connectivity n[0..3] <-> n[4..7] is swapped if the total number of
     * mirrored axes is ODD. With even count the parity is preserved
     * automatically (two reflections compose to a rotation).
     *
     * Use case: detail mesh was authored in one Z convention; the bent
     * model expects the opposite. A single --flip-z post-step yields a
     * valid mirrored mesh without re-authoring the source.
     */
    void setOutputFlip(bool fx, bool fy, bool fz) {
        flipOutX_ = fx; flipOutY_ = fy; flipOutZ_ = fz;
    }

private:
    const Mesh* bentMesh_;
    const Mesh* flatMesh_;
    Mesh resultMesh_;

    // Analysis components
    ConnectivityAnalyzer connectivity_;
    StructuredGridIndexer indexer_;
    BoundaryExtractor boundary_;
    EdgeCalculator edgeCalc_;
    ParametricMapper paramMapper_;
    UnstructuredMeshAnalyzer flatAnalyzer_;
    Vector3D flatMin_, flatMax_;  // flatMesh_->calculateBoundingBox(), set in step3

    // 절점 ID → 절점. `std::map<int, Node>::find` 와 같은 답을 낸다 — 키 구간이 촘촘하면
    // (구간 ≤ 절점 수 × 4) 조밀 배열에서 O(1), 아니면 정렬된 키에서 이분 탐색.
    // 요소마다 절점 8개를 맵에서 찾던 자리가 쓴다. 맵의 절점 포인터를 들므로 맵이 바뀌면 다시 만든다.
    class NodeIdIndex {
    public:
        void build(const std::map<int, Node>& nodes);
        void clear();
        int indexOf(int id) const;   // 맵 순번(키 오름차순), 없으면 -1
        const Node* find(int id) const {
            const int i = indexOf(id);
            return i < 0 ? nullptr : nodes_[static_cast<size_t>(i)];
        }
        const std::vector<const Node*>& inOrder() const { return nodes_; }   // 맵 순서
    private:
        std::vector<const Node*> nodes_;   // 맵 순서
        std::vector<int> slot_;            // 촘촘할 때 — (키 - base_) → 순번, 없으면 -1
        std::vector<int> keys_;            // 성길 때 — 키 오름차순
        long long base_ = 0;
    };
    NodeIdIndex flatIndex_;   // step3 이 평판으로 만들고 reorientMappedElements 뒤에 비운다

    MappingStats stats_;
    std::string errorMessage_;
    std::string topologyDiagnostic_;
    ProgressCallback progressCallback_;

    // Processing steps
    // step1 fills tempMesh with the indexed bent mesh; step2 builds on it.
    bool step1_AnalyzeBentMesh(Mesh& tempMesh);
    bool step2_BuildParametricSpace(const Mesh& tempMesh);
    bool step3_AnalyzeFlatMesh();
    bool step4_MapNodes();
    bool step4_MapNodesParallel();  // Parallel version of step4
    bool step5_CopyElements();
    bool step6_ValidateResult();
    bool step6_ValidateResultParallel();  // Parallel version of step6

    // Parallel processing flag
    bool useParallel_;

    // Geometry detection
    bool detectUFoldGeometry() const;

    // Layer ordering flip flags (to match FlatMeshGenerator)
    bool flipI_;
    bool flipJ_;
    bool flipK_;

    // Axis mapping: detail XYZ -> bent ijk
    //   axisMap_[d] = which ijk-axis (0=i,1=j,2=k) the detail's d-axis (0=X,1=Y,2=Z) maps to
    // Determined by matching axis lengths (longest detail axis -> longest bent axis, etc.)
    int axisMap_[3];
    bool axisMapAuto_;  // true = auto-detect, false = identity (X->i, Y->j, Z->k)
    bool forcePositive_ = false;  // see setForcePositive() doc
    bool flipOutX_ = false, flipOutY_ = false, flipOutZ_ = false;  // see setOutputFlip()

    // Subset of PIDs whose elements contribute to the mapped-node set.
    // Empty = map every element-referenced node (default behavior).
    std::set<int> targetPids_;

    // Analyze bent mesh to determine if i/j/k need flipping
    void analyzeLayerOrientation();

    // Match detail flat axes to bent ijk axes by sorted length
    void computeAxisMapping();

    // Pre-map analysis of source flat mesh: counts pos/neg/degenerate HEX8
    // Jacobians and stores results into stats_. Helps users diagnose whether
    // a problem originates in their source mesh vs. in the mapping itself.
    void analyzeSourceMesh();

    // Sample-based orientation correction: ensure mapped element Jacobian
    // sign matches the source flat element's sign by toggling one flip if
    // the combined effect of axisMap permutation parity and analyzeLayer-
    // Orientation flips inverts orientation.
    void correctOrientationBySample();

    // Per-element orientation preservation: after the global flip is set,
    // some elements may still have sign mismatches if the source mesh has
    // mixed winding. For each such solid, swap the node order (winding::flip)
    // to restore matching sign. See reorientMappedElements() body for
    // stress-handling notes (safe for NINT=1, requires list reorder for
    // NINT>1 when stress data is attached -- currently map pipeline has
    // no stress so this is only a guard for future workflows).
    void reorientMappedElements();

    /**
     * Mirror result mesh along selected global axes; swap solid connectivity
     * (winding::flipAll) to preserve handedness if the parity is odd. No-op if no flip flag set.
     */
    void applyOutputFlip();

    // Fix elements with negative Jacobian by reordering nodes (optional, disabled by default)
    void fixNegativeJacobians();

    void reportProgress(int percent);
};

} // namespace KooRemapper
