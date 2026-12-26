#include "mapper/MeshRemapper.h"
#include "util/SolidWinding.h"
#include <chrono>
#include <cmath>
#include <algorithm>
#include <iostream>
#include <limits>
#include <set>
#include <vector>
#include <mutex>
#include <cstdlib>
#include <cstdio>

// Knowledge graph (lat.md):
//   @lat: [[modules/mapper]]

#ifdef USE_OPENMP
#include <omp.h>
#endif

namespace KooRemapper {

MeshRemapper::MeshRemapper()
    : bentMesh_(nullptr), flatMesh_(nullptr), flipI_(false), flipJ_(false), flipK_(false),
      axisMapAuto_(true), useParallel_(true)
{
    axisMap_[0] = 0; axisMap_[1] = 1; axisMap_[2] = 2;  // identity default
}

void MeshRemapper::setBentMesh(const Mesh* mesh) {
    bentMesh_ = mesh;
}

void MeshRemapper::setFlatMesh(const Mesh* mesh) {
    flatMesh_ = mesh;
}

void MeshRemapper::NodeIdIndex::build(const std::map<int, Node>& nodes) {
    clear();
    if (nodes.empty()) return;
    base_ = nodes.begin()->first;
    const long long span = static_cast<long long>(nodes.rbegin()->first) - base_ + 1;
    const bool dense = span <= 4LL * static_cast<long long>(nodes.size());
    if (dense) slot_.assign(static_cast<size_t>(span), -1);
    else       keys_.reserve(nodes.size());
    nodes_.reserve(nodes.size());
    for (const auto& [id, node] : nodes) {
        if (dense) slot_[static_cast<size_t>(id - base_)] = static_cast<int>(nodes_.size());
        else       keys_.push_back(id);
        nodes_.push_back(&node);
    }
}

void MeshRemapper::NodeIdIndex::clear() {
    std::vector<const Node*>().swap(nodes_);
    std::vector<int>().swap(slot_);
    std::vector<int>().swap(keys_);
    base_ = 0;
}

int MeshRemapper::NodeIdIndex::indexOf(int id) const {
    if (!slot_.empty()) {
        const long long off = id - base_;
        if (off < 0 || off >= static_cast<long long>(slot_.size())) return -1;
        return slot_[static_cast<size_t>(off)];
    }
    auto it = std::lower_bound(keys_.begin(), keys_.end(), id);
    if (it == keys_.end() || *it != id) return -1;
    return static_cast<int>(it - keys_.begin());
}

bool MeshRemapper::analyzeBentOnly() {
    errorMessage_.clear();
    if (!bentMesh_) {
        errorMessage_ = "Bent mesh not set";
        return false;
    }
    Mesh indexedBent;  // indexed copy of the bent mesh, shared by step1 and step2
    if (!step1_AnalyzeBentMesh(indexedBent)) return false;
    if (!step2_BuildParametricSpace(indexedBent)) return false;
    return true;
}

bool MeshRemapper::performMapping(bool useParallel) {
    useParallel_ = useParallel;

    auto startTime = std::chrono::high_resolution_clock::now();

    errorMessage_.clear();
    stats_ = MappingStats();

    // Validate inputs
    if (!bentMesh_) {
        errorMessage_ = "Bent mesh not set";
        return false;
    }
    if (!flatMesh_) {
        errorMessage_ = "Flat mesh not set";
        return false;
    }
    // 홀수 축 출력 거울은 모든 솔리드의 절점 차례를 바꾼다 — 바꿀 수 없는 꼴이 있으면 매핑 앞에서 멈춘다(2026-12-22)
    if (((int)flipOutX_ + (int)flipOutY_ + (int)flipOutZ_) % 2 == 1) {
        errorMessage_ = winding::refusal(*flatMesh_);
        if (!errorMessage_.empty()) {
            errorMessage_ += " — 출력 파일을 쓰지 않았습니다";
            return false;
        }
    }

    reportProgress(0);

    {
        // Indexed copy of the bent mesh: step1 builds it, step2 reads it.
        // Released here, before the flat mesh is processed.
        Mesh indexedBent;

        // Step 1: Analyze bent mesh structure
        if (!step1_AnalyzeBentMesh(indexedBent)) {
            return false;
        }
        reportProgress(15);

        // Step 2: Build parametric space
        if (!step2_BuildParametricSpace(indexedBent)) {
            return false;
        }
        reportProgress(30);
    }

    // Step 3: Analyze flat mesh
    if (!step3_AnalyzeFlatMesh()) {
        return false;
    }

    // Step 3.5: Auto-detect axis mapping (detail XYZ -> bent ijk by sorted length)
    if (axisMapAuto_) {
        computeAxisMapping();
    }

    // Step 3.6: Source mesh diagnostics. Counts pre-map jacFlat sign
    // distribution so users know whether the source already had problems.
    analyzeSourceMesh();
    reportProgress(45);

    // Step 4: Map nodes (use parallel version if enabled)
#ifdef USE_OPENMP
    if (useParallel_) {
        if (!step4_MapNodesParallel()) {
            return false;
        }
    } else {
        if (!step4_MapNodes()) {
            return false;
        }
    }
#else
    if (!step4_MapNodes()) {
        return false;
    }
#endif
    reportProgress(70);

    // Step 5: Copy elements
    if (!step5_CopyElements()) {
        return false;
    }

    // Step 5.5: Per-element orientation preservation. correctOrientationBySample
    // (step3.5) applies a single global flip based on a 50-element majority vote.
    // That handles the uniform case -- meshes where all elements share the same
    // winding and all need (or none need) a sign flip. Mixed-orientation source
    // meshes (rare but valid in LS-DYNA) slip through. This step catches those
    // by checking every element individually and swapping connectivity where
    // the mapping inverted the sign.
    reorientMappedElements();
    flatIndex_.clear();   // 평판 색인의 마지막 사용처 — 평판 절점 포인터를 더 들고 있지 않는다

    // Step 5.7: Optional global mirror (--flip-x/y/z). Negates node coords
    // and swaps solid connectivity if axis flip count is odd, so the result
    // stays right-handed in LS-DYNA node ordering. Reported Jacobian stats
    // in step6 reflect the post-flip mesh.
    if (flipOutX_ || flipOutY_ || flipOutZ_) {
        applyOutputFlip();
    }
    reportProgress(85);

    // Step 6: Validate result (use parallel version if enabled)
#ifdef USE_OPENMP
    if (useParallel_) {
        if (!step6_ValidateResultParallel()) {
            return false;
        }
    } else {
        if (!step6_ValidateResult()) {
            return false;
        }
    }
#else
    if (!step6_ValidateResult()) {
        return false;
    }
#endif
    reportProgress(100);

    auto endTime = std::chrono::high_resolution_clock::now();
    stats_.processingTimeMs = std::chrono::duration<double, std::milli>(
        endTime - startTime).count();

    return true;
}

bool MeshRemapper::step1_AnalyzeBentMesh(Mesh& tempMesh) {
    // Need non-const copy for modification during indexing
    tempMesh = *bentMesh_;

    // Build connectivity
    connectivity_.buildConnectivity(tempMesh);

    if (!connectivity_.isStructuredGrid()) {
        // Provide detailed diagnostic info
        auto corners = connectivity_.findCornerElements();
        auto edges = connectivity_.findEdgeElements();
        auto faces = connectivity_.findFaceElements();
        auto interior = connectivity_.findInteriorElements();

        errorMessage_ = "Bent mesh is not a valid structured grid: " +
                       connectivity_.getErrorMessage() +
                       " (corners=" + std::to_string(corners.size()) +
                       ", edges=" + std::to_string(edges.size()) +
                       ", faces=" + std::to_string(faces.size()) +
                       ", interior=" + std::to_string(interior.size()) + ")";
        return false;
    }

    // Assign structured indices
    if (!indexer_.assignIndices(tempMesh, connectivity_)) {
        errorMessage_ = "Failed to assign structured indices: " +
                       indexer_.getErrorMessage();
        return false;
    }

    // Reorder element nodes along the grid for consistent LS-DYNA ordering
    // 틈(절점을 겹쳐 둔 내부 균열)을 사이에 둔 격자 이웃은 받아 준다 — 굽은 기준은 격자점마다 절점 하나로 읽으니 닫힌 틈은
    // 붙인 메시와 같은 기준이다(2026-11-21 색인 재작성이 이 덱을 rc 1 로 막았던 것을 되돌린다 · unfold 는 그대로 거절한다)
    if (!indexer_.reorderElementNodes(tempMesh, true)) {
        errorMessage_ = "Failed to order element nodes: " +
                       indexer_.getErrorMessage();
        return false;
    }

    // 색인 조회표(`indexer_.buildIndexLookup`)는 만들지 않는다 — MeshRemapper 에서는 아무도
    // `getElementAt` 을 부르지 않고, 그 표는 이 사본(tempMesh)의 요소를 가리킨 채 사본이 죽은 뒤에도
    // 남았다(performMapping 은 step2 뒤에 사본을 푼다). unfold 는 제 사본을 들고 그 표를 쓴다.

    // Extract boundary information
    boundary_.extract(tempMesh);

    // Calculate edge properties
    edgeCalc_.calculateAllEdges(tempMesh, boundary_);

    return true;
}

bool MeshRemapper::step2_BuildParametricSpace(const Mesh& tempMesh) {
    // tempMesh is step1's copy, already indexed and node-reordered, and
    // connectivity_/indexer_/boundary_ hold step1's results for it. This step
    // used to copy the bent mesh again and re-run connectivity, indexing,
    // node reordering and boundary extraction on it: the same deterministic
    // computation on the same input, so the same result at twice the cost.

    // Check if grid dimensions are set
    if (!tempMesh.gridDimensionsSet) {
        errorMessage_ = "Failed to build parametric mapper: grid dimensions not set "
                       "(dimI=" + std::to_string(tempMesh.dimI) +
                       ", dimJ=" + std::to_string(tempMesh.dimJ) +
                       ", dimK=" + std::to_string(tempMesh.dimK) + ")";
        return false;
    }

    // Check corner nodes
    auto cornerNodes = boundary_.getCornerNodes();
    int validCorners = 0;
    std::string cornerDebug = "";
    for (int i = 0; i < 8; ++i) {
        if (cornerNodes[i] != 0 && tempMesh.getNode(cornerNodes[i]) != nullptr) {
            validCorners++;
        }
        cornerDebug += std::to_string(cornerNodes[i]) + " ";
    }

    if (validCorners != 8) {
        errorMessage_ = "Failed to build parametric mapper: only " +
                       std::to_string(validCorners) + "/8 corner nodes found "
                       "(dims=" + std::to_string(tempMesh.dimI) + "x" +
                       std::to_string(tempMesh.dimJ) + "x" +
                       std::to_string(tempMesh.dimK) + ", corners=[" + cornerDebug + "])";
        return false;
    }

    // Build parametric mapper
    paramMapper_.build(tempMesh, boundary_, edgeCalc_);

    if (!paramMapper_.isValid()) {
        errorMessage_ = "Failed to build parametric mapper: internal error";
        return false;
    }

    // Topology diagnostics from build(): closed-loop detection and edge
    // validation. Hard-fail if any axis is genuinely degenerate (coincident
    // corners AND collapsed edge interior) since the mapping cannot recover.
    // Closed-loop is informational only (valid for teardrop / fully-folded
    // bent meshes).
    if (paramMapper_.hasDegenerateEdges()) {
        errorMessage_ = "Bent mesh has degenerate parametric topology: " +
                       paramMapper_.getTopologyDiagnostic();
        return false;
    }
    topologyDiagnostic_ = paramMapper_.getTopologyDiagnostic();

    // Analyze layer orientation to determine flip flags
    // This must match FlatMeshGenerator's logic for roundtrip consistency
    analyzeLayerOrientation();

    return true;
}

bool MeshRemapper::step3_AnalyzeFlatMesh() {
    // Analyze the flat mesh to determine its bounding box
    flatAnalyzer_.analyze(*flatMesh_);

    // Element-referenced bounding box for the axis mapping, the orientation
    // sample and step4. Each of them used to compute it again from the same,
    // unchanged flat mesh (it walks every element's node IDs); runMapping's
    // axis report reads it back through getFlatBounds().
    flatMesh_->calculateBoundingBox(flatMin_, flatMax_);

    // 평판 절점 색인 — analyzeSourceMesh · reorientMappedElements 가 요소마다 절점 8개를
    // `flatMesh_->getNode()`(맵 찾기)로 찾던 것을 대신하고, step4 가 절점 순서 · 참조 표시에 쓴다.
    // 평판은 performMapping 동안 바뀌지 않는다.
    flatIndex_.build(flatMesh_->nodes);

    return true;
}

bool MeshRemapper::step4_MapNodes() {
    // Create result mesh by copying structure
    resultMesh_.clear();
    resultMesh_.setName(flatMesh_->getName() + "_mapped");
    // DF-14 — 평판 · 굽은 덱이 리더에서 잃은 요소를 옮겨 받는다(쓰기가 거절한다). 굽은 덱이 잃으면 매핑 형상이 모자란다
    resultMesh_.inheritReaderLoss(*flatMesh_);
    if (bentMesh_) resultMesh_.inheritReaderLoss(*bentMesh_);

    // Get bounding box of flat mesh
    const Vector3D& minBound = flatMin_;
    const Vector3D& maxBound = flatMax_;

    // Use flat mesh dimensions for parametric mapping
    double flatSizeI = maxBound.x - minBound.x;
    double flatSizeJ = maxBound.y - minBound.y;
    double flatSizeK = maxBound.z - minBound.z;

    // Map each node from flat mesh to bent mesh
    // Arc-length based parametric mapping:
    //   - Flat mesh X coordinate represents arc-length position along bent mesh centerline
    //   - u = x / totalArcLength gives parametric position in [0, 1]
    //   - EdgeInterpolator uses arc-length based interpolation, so
    //     u maps directly to physical position on bent mesh edges
    //
    // This provides mathematical consistency:
    //   bent -> unfold -> remap = bent (exactly)
    //
    // No special handling needed for U-fold or any other geometry -
    // arc-length based mapping works uniformly for all shapes.
    
    const auto& nodes = flatMesh_->getNodes();
    stats_.nodesProcessed = 0;

    double xyzMin[3] = {minBound.x, minBound.y, minBound.z};
    double xyzSize[3] = {flatSizeI, flatSizeJ, flatSizeK};

    // Build set of nodes actually referenced by an element. Orphan nodes
    // (reference dummies for *CONSTRAINED_*, *BOUNDARY_*, *ELEMENT_MASS,
    // etc.) are not part of the geometry and should not be moved into
    // the bent shape — they retain their original coordinates.
    //
    // When targetPids_ is non-empty, only elements whose partId is in the
    // set count; nodes that belong exclusively to other PIDs pass through
    // alongside true orphans. Shared interface nodes (referenced by both
    // a target and a non-target PID's elements) ARE in the set and get
    // mapped — the non-target PID's element at the interface will be
    // partially deformed. See setTargetPids() doc.
    // 2차 솔리드는 중간절점까지 — 코너만 세면 중간절점이 고아로 남아 그 요소가 찌그러졌다(2026-12-04 · D17 — `_H20` 과 ELFORM 23 맨 카드 모두)
    std::set<int> referencedNodes;
    for (const auto& [eid, elem] : flatMesh_->elements) {
        if (!targetPids_.empty() && targetPids_.count(elem.partId) == 0) continue;
        flatMesh_->forEachElementNode(elem, [&](int nid) { referencedNodes.insert(nid); });
    }
    int orphanCount = 0;

    for (const auto& pair : nodes) {
        const Node& flatNode = pair.second;

        // Orphan or non-target-PID node → pass through unchanged so SPC/
        // CNRB reference points stay where the user placed them and so
        // non-target PIDs retain their original geometry.
        if (referencedNodes.count(flatNode.id) == 0) {
            Node passthrough(flatNode.id, flatNode.position);
            passthrough.setMappedPosition(flatNode.position);
            // `*NODE` 의 TC/RC 구속을 들고 간다. 새 Node 를 만드는 자리라 안 옮기면 전 자유도
            // 구속을 준 노드가 **구속 없는 노드로** 나간다(rc=0 으로 성공을 보고하면서).
            passthrough.tc = flatNode.tc;
            passthrough.rc = flatNode.rc;
            resultMesh_.addNode(passthrough);
            ++orphanCount;
            continue;
        }

        // Convert detail XYZ -> bent ijk parametric coordinates via axisMap_
        double xyz[3] = {flatNode.position.x, flatNode.position.y, flatNode.position.z};
        double ijkRatio[3] = {0.0, 0.0, 0.0};

        for (int d = 0; d < 3; ++d) {
            int targetIjk = axisMap_[d];
            if (xyzSize[d] > 0) {
                double r = (xyz[d] - xyzMin[d]) / xyzSize[d];
                r = std::max(0.0, std::min(1.0, r));
                ijkRatio[targetIjk] = r;
            }
        }

        double u = ijkRatio[0];
        double v = ijkRatio[1];
        double w = ijkRatio[2];

        // Apply flip (defined in ijk space) to match FlatMeshGenerator convention
        if (flipI_) u = 1.0 - u;
        if (flipJ_) v = 1.0 - v;
        if (flipK_) w = 1.0 - w;

        // Map to bent position using edge-based interpolation
        Vector3D bentPosition = paramMapper_.mapToPhysical(u, v, w);

        Node mappedNode(flatNode.id, bentPosition);
        mappedNode.setMappedPosition(bentPosition);
        mappedNode.tc = flatNode.tc;   // 구속은 기하와 함께 옮긴다
        mappedNode.rc = flatNode.rc;
        resultMesh_.addNode(mappedNode);

        stats_.nodesProcessed++;
    }

    if (orphanCount > 0) {
        std::cout << "[INFO] Orphan nodes passed through unchanged: " << orphanCount << "\n";
    }

    return true;
}

bool MeshRemapper::step4_MapNodesParallel() {
#ifdef USE_OPENMP
    // Create result mesh by copying structure
    resultMesh_.clear();
    resultMesh_.setName(flatMesh_->getName() + "_mapped");
    // DF-14 — 평판 · 굽은 덱이 리더에서 잃은 요소를 옮겨 받는다(쓰기가 거절한다). 굽은 덱이 잃으면 매핑 형상이 모자란다
    resultMesh_.inheritReaderLoss(*flatMesh_);
    if (bentMesh_) resultMesh_.inheritReaderLoss(*bentMesh_);

    // Get bounding box of flat mesh
    const Vector3D& minBound = flatMin_;
    const Vector3D& maxBound = flatMax_;

    // Use flat mesh dimensions for parametric mapping
    double flatSizeI = maxBound.x - minBound.x;
    double flatSizeJ = maxBound.y - minBound.y;
    double flatSizeK = maxBound.z - minBound.z;

    // 평판 절점을 맵 순서로 — step3 의 색인이 든 포인터를 쓴다(예전엔 맵 전체를 (ID, Node) 벡터로 복사했다).
    const std::vector<const Node*>& nodesList = flatIndex_.inOrder();
    int nodeCount = static_cast<int>(nodesList.size());

    // Pre-allocate result vector
    std::vector<Node> mappedNodes(nodeCount);

    double xyzMin[3] = {minBound.x, minBound.y, minBound.z};
    double xyzSize[3] = {flatSizeI, flatSizeJ, flatSizeK};
    int axisMapLocal[3] = {axisMap_[0], axisMap_[1], axisMap_[2]};
    bool flipILocal = flipI_, flipJLocal = flipJ_, flipKLocal = flipK_;

    // Element-referenced nodes, filtered by targetPids_ if set
    // — orphans and non-target-PID nodes pass through unchanged
    // (see sequential step4_MapNodes for rationale).
    // 예전엔 참조 ID 를 전부 std::set 에 넣고 절점마다 키로 count 했다. 같은 질문(이 절점의 키를
    // 요소가 쓰나)을 색인 순번에 바로 표시해 답한다 — 맵에 없는 참조는 어느 절점과도 같지 않아 빠져도 같다.
    // 2차 솔리드는 중간절점까지(위 순차 길과 같다 · 2026-12-04)
    std::vector<char> isReferenced(nodeCount, 0);
    for (const auto& [eid, elem] : flatMesh_->elements) {
        if (!targetPids_.empty() && targetPids_.count(elem.partId) == 0) continue;
        flatMesh_->forEachElementNode(elem, [&](int nid) {
            const int idx = flatIndex_.indexOf(nid);
            if (idx >= 0) isReferenced[idx] = 1;
        });
    }

    // Parallel node mapping
    #pragma omp parallel for schedule(dynamic, 100)
    for (int i = 0; i < nodeCount; ++i) {
        const Node& flatNode = *nodesList[i];

        if (!isReferenced[i]) {
            // Orphan — pass through.
            Node passthrough(flatNode.id, flatNode.position);
            passthrough.setMappedPosition(flatNode.position);
            // `*NODE` 의 TC/RC 구속을 들고 간다. 새 Node 를 만드는 자리라 안 옮기면 전 자유도
            // 구속을 준 노드가 **구속 없는 노드로** 나간다(rc=0 으로 성공을 보고하면서).
            passthrough.tc = flatNode.tc;
            passthrough.rc = flatNode.rc;
            mappedNodes[i] = passthrough;
            continue;
        }

        double xyz[3] = {flatNode.position.x, flatNode.position.y, flatNode.position.z};
        double ijkRatio[3] = {0.0, 0.0, 0.0};

        for (int d = 0; d < 3; ++d) {
            int targetIjk = axisMapLocal[d];
            if (xyzSize[d] > 0) {
                double r = (xyz[d] - xyzMin[d]) / xyzSize[d];
                r = std::max(0.0, std::min(1.0, r));
                ijkRatio[targetIjk] = r;
            }
        }

        double u = ijkRatio[0];
        double v = ijkRatio[1];
        double w = ijkRatio[2];

        if (flipILocal) u = 1.0 - u;
        if (flipJLocal) v = 1.0 - v;
        if (flipKLocal) w = 1.0 - w;

        Vector3D bentPosition = paramMapper_.mapToPhysical(u, v, w);

        Node mappedNode(flatNode.id, bentPosition);
        mappedNode.setMappedPosition(bentPosition);
        mappedNode.tc = flatNode.tc;   // 구속은 기하와 함께 옮긴다
        mappedNode.rc = flatNode.rc;
        mappedNodes[i] = mappedNode;
    }

    // Add all nodes to result mesh (sequential, but fast)
    // 끝을 힌트로 넣는다 — 평판 맵 순서(키 오름차순)로 오므로 삽입마다 하던 트리 탐색이 빠진다.
    // `addNode`(`nodes[id] = node`)와 같은 결과다 — insert_or_assign 도 있으면 대입, 없으면 삽입이다.
    int orphanCount = 0;
    auto& resultNodes = resultMesh_.nodes;
    for (int i = 0; i < nodeCount; ++i) {
        const int id = mappedNodes[i].id;
        resultNodes.insert_or_assign(resultNodes.end(), id, std::move(mappedNodes[i]));
        if (!isReferenced[i]) ++orphanCount;
    }

    if (orphanCount > 0) {
        std::cout << "[INFO] Orphan nodes passed through unchanged: " << orphanCount << "\n";
    }

    stats_.nodesProcessed = static_cast<int>(nodeCount) - orphanCount;
    return true;
#else
    // Fallback to sequential version if OpenMP not available
    return step4_MapNodes();
#endif
}

bool MeshRemapper::detectUFoldGeometry() const {
    // Detect U-fold by checking if start and end X coordinates of i-edges are similar
    // For U-fold, the mesh starts and ends at approximately the same X position
    const auto& corners = paramMapper_.getCorners();

    // Corner 0 is at (i=0, j=0, k=0), corner 1 is at (i=M, j=0, k=0)
    double startX = corners[0].x;
    double endX = corners[1].x;

    // If start and end X are close (relative to mesh size), it's a U-fold
    double meshSizeEstimate = std::max({
        std::abs(corners[1].x - corners[0].x),
        std::abs(corners[1].y - corners[0].y),
        std::abs(corners[1].z - corners[0].z),
        std::abs(corners[5].x - corners[0].x),
        std::abs(corners[5].z - corners[0].z)
    });

    if (meshSizeEstimate < 1e-10) return false;

    double xDiff = std::abs(endX - startX);

    // If X difference is less than 10% of mesh extent, likely U-fold
    return (xDiff / meshSizeEstimate) < 0.1;
}

bool MeshRemapper::step5_CopyElements() {
    // Copy elements from flat mesh (connectivity is preserved)
    const auto& elements = flatMesh_->getElements();
    stats_.elementsProcessed = 0;

    auto& resultElems = resultMesh_.elements;
    for (const auto& pair : elements) {
        const Element& flatElem = pair.second;

        // Add an element with the same connectivity to the result mesh.
        // 끝을 힌트로 넣는다 — `addElement`(`elements[id] = elem`)와 같은 결과이고(insert_or_assign),
        // 평판 맵 순서로 오므로 삽입마다 하던 트리 탐색이 빠진다.
        resultElems.insert_or_assign(resultElems.end(), flatElem.id, flatElem);

        stats_.elementsProcessed++;
    }
    // 두께 셸 표지도 옮긴다 — 쓰기가 이 표지로 그 요소를 `*ELEMENT_SOLID` 에서 빼고 원본의 `*ELEMENT_TSHELL` 블록을 그대로 둔다
    // (2026-11-21 — 쓰기가 원본 글을 다시 읽어 셸 번호를 모으던 것을 없앴다)
    resultMesh_.thickShellIds = flatMesh_->thickShellIds;
    resultMesh_.rewoundIds = flatMesh_->rewoundIds;   // 입력 거울이 차례를 바꾼 요소 — 산출이 절점 줄을 바꿔 쓴다
    // 옵션 변형 표지도 옮긴다 — 쓰기가 그 요소를 맨 `*ELEMENT_SOLID` 에서 빼고 원본의 변형 블록(덧카드째)을 그대로 둔다(D17 · 2026-12-04)
    resultMesh_.inheritVariants(*flatMesh_);
    resultMesh_.partSolidElform = flatMesh_->partSolidElform;   // 쓰기가 20 절점 육면체와 사면체(ELFORM 27)를 가른다
    resultMesh_.cubicTetParts = flatMesh_->cubicTetParts;       // 섹션이 없는 파트는 이것으로
    resultMesh_.partSolidCardNodes = flatMesh_->partSolidCardNodes;   // 원본 요소 줄의 카드 줄 수
    // 2차 솔리드의 전체 절점 목록도 옮긴다 — 없으면 쓰기가 코너 여덟만 한 줄 꼴로 써 중간절점이 덱에서 빠졌다(ELFORM 23 맨 카드) ·
    // `_H20` 은 쓰기 관문에 걸렸다(2026-12-04)
    for (const auto& [eid, all] : flatMesh_->solidAllNodes)
        if (resultMesh_.elements.count(eid)) resultMesh_.solidAllNodes[eid] = all;
    // 2차 셸의 중간절점(N5-N8)도 옮긴다 — 참조 셈(고아 · 파트 절점)이 본다(δ8a N8)
    for (const auto& [eid, mid] : flatMesh_->shellMidNodes)
        if (resultMesh_.elements.count(eid)) resultMesh_.shellMidNodes[eid] = mid;

    // Copy parts
    for (const auto& pair : flatMesh_->getParts()) {
        resultMesh_.addPart(pair.second);
    }

    return true;
}

bool MeshRemapper::step6_ValidateResult() {
    // Calculate Jacobian statistics
    // Note: We do NOT fix negative Jacobians here because:
    // 1. The detail flat mesh has correct connectivity that should be preserved
    // 2. Flipping node order would change element orientation, affecting stress calculations
    // 3. If Jacobians are negative, it indicates a mapping direction issue that should be
    //    fixed in the coordinate system logic, not by modifying element connectivity
    stats_.invalidElements = 0;
    stats_.minJacobian = std::numeric_limits<double>::max();
    stats_.maxJacobian = std::numeric_limits<double>::lowest();
    double sumJacobian = 0.0;

    const auto& elements = resultMesh_.getElements();

    for (const auto& pair : elements) {
        const Element& elem = pair.second;

        // Get corner nodes
        std::array<Vector3D, 8> corners;
        bool valid = true;

        for (int idx = 0; idx < 8; ++idx) {
            const Node* node = resultMesh_.getNode(elem.nodeIds[idx]);
            if (!node) {
                valid = false;
                break;
            }
            corners[idx] = node->getEffectivePosition();
        }

        if (!valid) {
            stats_.invalidElements++;
            continue;
        }

        // Calculate Jacobian at element center
        Vector3D dxdu = (corners[1] + corners[2] + corners[5] + corners[6]) * 0.25 -
                        (corners[0] + corners[3] + corners[4] + corners[7]) * 0.25;
        Vector3D dxdv = (corners[2] + corners[3] + corners[6] + corners[7]) * 0.25 -
                        (corners[0] + corners[1] + corners[4] + corners[5]) * 0.25;
        Vector3D dxdw = (corners[4] + corners[5] + corners[6] + corners[7]) * 0.25 -
                        (corners[0] + corners[1] + corners[2] + corners[3]) * 0.25;

        double jacobian = dxdu.dot(dxdv.cross(dxdw));

        stats_.minJacobian = std::min(stats_.minJacobian, jacobian);
        stats_.maxJacobian = std::max(stats_.maxJacobian, jacobian);
        sumJacobian += jacobian;

        if (jacobian <= 0) {
            stats_.invalidElements++;
        }
    }

    if (!elements.empty()) {
        stats_.avgJacobian = sumJacobian / static_cast<double>(elements.size());
    }

    return true;
}

bool MeshRemapper::step6_ValidateResultParallel() {
#ifdef USE_OPENMP
    // Calculate Jacobian statistics using parallel reduction
    stats_.invalidElements = 0;
    stats_.minJacobian = std::numeric_limits<double>::max();
    stats_.maxJacobian = std::numeric_limits<double>::lowest();

    // Convert elements map to vector for parallel processing
    const auto& elementsMap = resultMesh_.getElements();
    std::vector<std::pair<int, Element>> elementsList(elementsMap.begin(), elementsMap.end());
    int elemCount = static_cast<int>(elementsList.size());

    // Global variables for reduction (MSVC OpenMP 2.0 doesn't support min/max reduction)
    double globalMinJac = std::numeric_limits<double>::max();
    double globalMaxJac = std::numeric_limits<double>::lowest();
    double globalSumJac = 0.0;
    int globalInvalid = 0;

    #pragma omp parallel
    {
        // Thread-local variables
        double threadMinJac = std::numeric_limits<double>::max();
        double threadMaxJac = std::numeric_limits<double>::lowest();
        double threadSumJac = 0.0;
        int threadInvalid = 0;

        #pragma omp for schedule(dynamic, 100)
        for (int i = 0; i < elemCount; ++i) {
            const Element& elem = elementsList[i].second;

            // Get corner nodes
            std::array<Vector3D, 8> corners;
            bool valid = true;

            for (int idx = 0; idx < 8; ++idx) {
                const Node* node = resultMesh_.getNode(elem.nodeIds[idx]);
                if (!node) {
                    valid = false;
                    break;
                }
                corners[idx] = node->getEffectivePosition();
            }

            if (!valid) {
                threadInvalid++;
                continue;
            }

            // Calculate Jacobian at element center
            Vector3D dxdu = (corners[1] + corners[2] + corners[5] + corners[6]) * 0.25 -
                            (corners[0] + corners[3] + corners[4] + corners[7]) * 0.25;
            Vector3D dxdv = (corners[2] + corners[3] + corners[6] + corners[7]) * 0.25 -
                            (corners[0] + corners[1] + corners[4] + corners[5]) * 0.25;
            Vector3D dxdw = (corners[4] + corners[5] + corners[6] + corners[7]) * 0.25 -
                            (corners[0] + corners[1] + corners[2] + corners[3]) * 0.25;

            double jacobian = dxdu.dot(dxdv.cross(dxdw));

            threadMinJac = std::min(threadMinJac, jacobian);
            threadMaxJac = std::max(threadMaxJac, jacobian);
            threadSumJac += jacobian;

            if (jacobian <= 0) {
                threadInvalid++;
            }
        }

        // Manual reduction using critical section
        #pragma omp critical
        {
            globalMinJac = std::min(globalMinJac, threadMinJac);
            globalMaxJac = std::max(globalMaxJac, threadMaxJac);
            globalSumJac += threadSumJac;
            globalInvalid += threadInvalid;
        }
    }

    stats_.minJacobian = globalMinJac;
    stats_.maxJacobian = globalMaxJac;
    stats_.invalidElements = globalInvalid;

    if (!elementsMap.empty()) {
        stats_.avgJacobian = globalSumJac / static_cast<double>(elementsMap.size());
    }

    return true;
#else
    // Fallback to sequential version if OpenMP not available
    return step6_ValidateResult();
#endif
}

void MeshRemapper::fixNegativeJacobians() {
    // Fix elements with negative Jacobian by reordering their nodes
    // For HEX8 elements, swapping the bottom and top faces inverts the Jacobian sign
    //
    // This is needed because the detail flat mesh may have element ordering
    // that produces negative Jacobians when mapped to bent geometry.
    //
    // Original: n0,n1,n2,n3 (bottom), n4,n5,n6,n7 (top)
    // Fixed:    n4,n5,n6,n7 (now bottom), n0,n1,n2,n3 (now top)

    auto& elements = resultMesh_.elements;

    for (auto& pair : elements) {
        Element& elem = pair.second;

        if (elem.type != ElementType::HEX8) continue;

        // Get corner positions
        std::array<Vector3D, 8> corners;
        bool valid = true;

        for (int idx = 0; idx < 8; ++idx) {
            const Node* node = resultMesh_.getNode(elem.nodeIds[idx]);
            if (!node) {
                valid = false;
                break;
            }
            corners[idx] = node->getEffectivePosition();
        }

        if (!valid) continue;

        // Calculate Jacobian
        Vector3D dxdu = (corners[1] + corners[2] + corners[5] + corners[6]) * 0.25 -
                        (corners[0] + corners[3] + corners[4] + corners[7]) * 0.25;
        Vector3D dxdv = (corners[2] + corners[3] + corners[6] + corners[7]) * 0.25 -
                        (corners[0] + corners[1] + corners[4] + corners[5]) * 0.25;
        Vector3D dxdw = (corners[4] + corners[5] + corners[6] + corners[7]) * 0.25 -
                        (corners[0] + corners[1] + corners[2] + corners[3]) * 0.25;

        double jacobian = dxdu.dot(dxdv.cross(dxdw));

        if (jacobian < 0) {
            // Swap bottom and top faces to invert Jacobian sign
            std::array<int, 8> oldNodes = elem.nodeIds;
            elem.nodeIds[0] = oldNodes[4];
            elem.nodeIds[1] = oldNodes[5];
            elem.nodeIds[2] = oldNodes[6];
            elem.nodeIds[3] = oldNodes[7];
            elem.nodeIds[4] = oldNodes[0];
            elem.nodeIds[5] = oldNodes[1];
            elem.nodeIds[6] = oldNodes[2];
            elem.nodeIds[7] = oldNodes[3];
        }
    }
}

void MeshRemapper::reportProgress(int percent) {
    if (progressCallback_) {
        progressCallback_(percent);
    }
}

double MeshRemapper::getNeutralSizeI() const {
    return edgeCalc_.getNeutralLengthI();
}

double MeshRemapper::getNeutralSizeJ() const {
    return edgeCalc_.getNeutralLengthJ();
}

double MeshRemapper::getNeutralSizeK() const {
    return edgeCalc_.getNeutralLengthK();
}

void MeshRemapper::analyzeLayerOrientation() {
    // Mirror FlatMeshGenerator's flip behavior so unfold -> map round-trips.
    //
    // FlatMeshGenerator picks (arcAxis, widthAxis, thickAxis) from neutral
    // edge lengths and decides flipJ/flipK from the physical Y direction of
    // its WIDTH and THICKNESS corner edges. To invert those flips during
    // mapping, we must flip the SAME bent axes here -- not bent-i/j/k
    // blindly. The legacy code assumed bent-i was always the arc (so
    // checking iDir.x made sense), which silently inverted thickness for
    // any closed-loop mesh whose indexer labels arc as j or k.

    flipI_ = false;
    flipJ_ = false;
    flipK_ = false;

    int arcAxis = paramMapper_.getArcAxis();
    double bentLen[3] = {
        edgeCalc_.getNeutralLengthI(),
        edgeCalc_.getNeutralLengthJ(),
        edgeCalc_.getNeutralLengthK()
    };

    // Cross-section: smaller of the two non-arc axes is thickness.
    int otherA = -1, otherB = -1;
    for (int a = 0; a < 3; ++a) {
        if (a == arcAxis) continue;
        if (otherA < 0) otherA = a;
        else otherB = a;
    }
    int widthAxis = otherA;
    int thickAxis = otherB;
    if (otherA >= 0 && otherB >= 0) {
        double lenA = bentLen[otherA];
        double lenB = bentLen[otherB];
        double maxLen = std::max(lenA, lenB);
        double rel = (maxLen > 1e-10) ? std::abs(lenA - lenB) / maxLen : 0.0;
        if (rel > 0.1) {
            if (lenA < lenB) { thickAxis = otherA; widthAxis = otherB; }
            else             { thickAxis = otherB; widthAxis = otherA; }
        }
        // For near-tied lengths, FlatMeshGenerator uses a stability cue across
        // arc samples. Replicating that here would require its private state;
        // for the round-trip-critical case (size disparity > 10%) we already
        // match. Tied cases fall back to the indexer's natural ordering,
        // which is what the old code effectively did.
    }

    const auto& corners = paramMapper_.getCorners();
    auto axisMaxCorner = [&](int axis) -> Vector3D {
        // Corner at the +max end of the chosen bent axis with the other two at 0:
        //   axis=0 (i+): corner 1, (M,0,0)
        //   axis=1 (j+): corner 3, (0,N,0)
        //   axis=2 (k+): corner 4, (0,0,P)
        if (axis == 0) return corners[1];
        if (axis == 1) return corners[3];
        return corners[4];
    };

    Vector3D c000 = corners[0];
    Vector3D widthDir = axisMaxCorner(widthAxis) - c000;
    Vector3D thickDir = axisMaxCorner(thickAxis) - c000;

    // Same predicate as FlatMeshGenerator::generateMesh: flip if the cross-
    // section axis's physical Y component dominates Z and points toward -Y.
    bool flipWidth = (std::abs(widthDir.y) > std::abs(widthDir.z)) && (widthDir.y < 0);
    bool flipThick = (std::abs(thickDir.y) > std::abs(thickDir.z)) && (thickDir.y < 0);

    bool flips[3] = {false, false, false};
    flips[widthAxis] = flipWidth;
    flips[thickAxis] = flipThick;
    // Arc axis stays false: FlatMeshGenerator never flips along the arc.
    flipI_ = flips[0];
    flipJ_ = flips[1];
    flipK_ = flips[2];
}

void MeshRemapper::computeAxisMapping() {
    // Match detail XYZ axes to bent ijk axes by sorted arc length.
    //
    // Use BENT mesh's ijk neutral edge lengths directly (NOT unfolded BB physical XYZ).
    // The bent mesh's ijk axes may not be aligned with physical XYZ — e.g. when k (thickness)
    // is along physical X. In that case the unfolded mesh's X length equals k length, not i length.
    // So unfolded BB ranks would mix up ijk identification.
    //
    // ijkSizes[d] is the arc length along the d-th ijk axis (0=i, 1=j, 2=k), directly
    // from edgeCalc_, which is independent of bent mesh orientation in physical space.

    double ijkSizes[3] = {
        edgeCalc_.getNeutralLengthI(),
        edgeCalc_.getNeutralLengthJ(),
        edgeCalc_.getNeutralLengthK()
    };

    const Vector3D& bMin = flatMin_;
    const Vector3D& bMax = flatMax_;
    double detailSizes[3] = {
        bMax.x - bMin.x,
        bMax.y - bMin.y,
        bMax.z - bMin.z
    };

    // Sort with relative tolerance so near-equal lengths preserve original order.
    auto rankSort = [](double s[3], int rank[3]) {
        rank[0] = 0; rank[1] = 1; rank[2] = 2;
        double maxLen = std::max({s[0], s[1], s[2]});
        double tol = std::max(1e-9, maxLen * 1e-4);  // 0.01% relative tolerance
        std::sort(rank, rank + 3, [&](int a, int b) {
            if (std::abs(s[a] - s[b]) <= tol) return a < b;  // tie -> keep original order
            return s[a] > s[b];
        });
    };

    int ijkRank[3], detailRank[3];
    rankSort(ijkSizes, ijkRank);
    rankSort(detailSizes, detailRank);

    // Same rank -> matched. detail axis detailRank[k] -> bent ijk axis ijkRank[k]
    for (int k = 0; k < 3; ++k) {
        axisMap_[detailRank[k]] = ijkRank[k];
    }

    // Orientation correction. The combined effect of axis permutation parity
    // PLUS the analyzeLayerOrientation flips can flip the mapped Jacobian sign
    // relative to the source (flat) element. Detect this by mapping one valid
    // solid element from the flat mesh and comparing Jacobian signs in flat
    // vs. bent space. If they disagree, toggle one flip to restore matching
    // orientation -- this preserves positive Jacobian for any flat mesh whose
    // own elements are right-handed (the normal case).
    correctOrientationBySample();
}

void MeshRemapper::correctOrientationBySample() {
    // Find a representative solid from the flat mesh to test orientation.
    // 육면체가 있으면 육면체로만 잰다(예전 그대로) — 없는 덱(사면체 · 쐐기뿐)은 예전엔 표본이 없어 축이 바뀌는 매핑이 통째로 뒤집혀 나갔다
    // (rc 0 · 음수 부피 · 2026-12-22)
    if (!flatMesh_) return;
    const auto& flatElems = flatMesh_->getElements();

    auto computeJac = [](const std::array<Vector3D, 8>& c) {
        Vector3D dxdu = (c[1] + c[2] + c[5] + c[6]) * 0.25 -
                        (c[0] + c[3] + c[4] + c[7]) * 0.25;
        Vector3D dxdv = (c[2] + c[3] + c[6] + c[7]) * 0.25 -
                        (c[0] + c[1] + c[4] + c[5]) * 0.25;
        Vector3D dxdw = (c[4] + c[5] + c[6] + c[7]) * 0.25 -
                        (c[0] + c[1] + c[2] + c[3]) * 0.25;
        return dxdu.dot(dxdv.cross(dxdw));
    };

    const Vector3D& minBound = flatMin_;
    const Vector3D& maxBound = flatMax_;
    double xyzMin[3] = {minBound.x, minBound.y, minBound.z};
    double xyzSize[3] = {maxBound.x - minBound.x,
                         maxBound.y - minBound.y,
                         maxBound.z - minBound.z};

    auto mapOne = [&](const Vector3D& flatPos) -> Vector3D {
        double xyz[3] = {flatPos.x, flatPos.y, flatPos.z};
        double ijkRatio[3] = {0.0, 0.0, 0.0};
        for (int d = 0; d < 3; ++d) {
            int targetIjk = axisMap_[d];
            if (xyzSize[d] > 0) {
                double r = (xyz[d] - xyzMin[d]) / xyzSize[d];
                r = std::max(0.0, std::min(1.0, r));
                ijkRatio[targetIjk] = r;
            }
        }
        double u = ijkRatio[0], v = ijkRatio[1], w = ijkRatio[2];
        if (flipI_) u = 1.0 - u;
        if (flipJ_) v = 1.0 - v;
        if (flipK_) w = 1.0 - w;
        return paramMapper_.mapToPhysical(u, v, w);
    };

    // Try several elements; majority vote in case some are degenerate.
    int posVotes = 0, negVotes = 0;
    int tried = 0;
    const int maxTry = 50;
    const bool anyHex = std::any_of(flatElems.begin(), flatElems.end(), [](const auto& p) { return p.second.type == ElementType::HEX8; });
    for (const auto& pair : flatElems) {
        if (tried >= maxTry) break;
        const Element& elem = pair.second;
        if (anyHex ? elem.type != ElementType::HEX8 : elem.type == ElementType::QUAD4) continue;

        std::array<Vector3D, 8> flatCorners;
        std::array<Vector3D, 8> bentCorners;
        bool valid = true;
        for (int idx = 0; idx < 8; ++idx) {
            const Node* n = flatMesh_->getNode(elem.nodeIds[idx]);
            if (!n) { valid = false; break; }
            flatCorners[idx] = n->position;
        }
        if (!valid) continue;

        double jacFlat = computeJac(flatCorners);
        if (std::abs(jacFlat) < 1e-12) continue;  // skip degenerate

        for (int idx = 0; idx < 8; ++idx) {
            bentCorners[idx] = mapOne(flatCorners[idx]);
        }
        double jacBent = computeJac(bentCorners);
        if (std::abs(jacBent) < 1e-12) continue;

        bool sameSign = (jacFlat > 0) == (jacBent > 0);
        if (sameSign) ++posVotes;
        else          ++negVotes;
        ++tried;
    }

    bool toggled = false;
    char toggledAxis = '-';
    if (negVotes > posVotes) {
        // Choose which axis to flip. Any single flip restores even parity,
        // but for closed-loop meshes flipping the arc axis can introduce
        // wrap-around artifacts (the arc's seam is at param 0 and 1;
        // flipping inverts the seam direction). Prefer the shortest non-arc
        // axis (typically the thickness direction) because it is the least
        // sensitive to direction reversal -- a thickness flip just swaps
        // inside/outside surface labeling, which is harmless.
        int arcAxis = paramMapper_.getArcAxis();
        double bentLen[3] = {
            edgeCalc_.getNeutralLengthI(),
            edgeCalc_.getNeutralLengthJ(),
            edgeCalc_.getNeutralLengthK()
        };
        int chosen = -1;
        double shortestLen = 0.0;
        for (int a = 0; a < 3; ++a) {
            if (a == arcAxis) continue;
            if (chosen < 0 || bentLen[a] < shortestLen) {
                chosen = a;
                shortestLen = bentLen[a];
            }
        }
        if (chosen < 0) chosen = 0;  // fallback
        switch (chosen) {
            case 0: flipI_ = !flipI_; toggledAxis = 'i'; break;
            case 1: flipJ_ = !flipJ_; toggledAxis = 'j'; break;
            case 2: flipK_ = !flipK_; toggledAxis = 'k'; break;
        }
        toggled = true;
    }

    // Diagnostics: enable with KOO_MAP_DEBUG=1 env var to see exactly why a
    // mesh fails. Prints: axisMap permutation, all flip states, the sample
    // jacFlat/jacBent values, and the toggle decision. Without this, we
    // cannot tell whether the sample agreed (so no toggle was applied) but
    // the bulk of the mesh disagreed, or whether toggling didn't actually
    // restore positive Jacobians.
    const char* dbg = std::getenv("KOO_MAP_DEBUG");
    if (dbg && std::string(dbg) != "0") {
        std::fprintf(stderr,
            "[KOO_MAP_DEBUG] axisMap detail->bent: X->%d Y->%d Z->%d\n",
            axisMap_[0], axisMap_[1], axisMap_[2]);
        std::fprintf(stderr,
            "[KOO_MAP_DEBUG] flips after correction: I=%d J=%d K=%d (toggled=%d, axis=%c)\n",
            (int)flipI_, (int)flipJ_, (int)flipK_, (int)toggled, toggledAxis);
        std::fprintf(stderr,
            "[KOO_MAP_DEBUG] sample votes: same-sign=%d opp-sign=%d (tried=%d)\n",
            posVotes, negVotes, tried);

        // Bent topology dump: 8 corner positions + 8 parametric-cube
        // corner evaluations. If mapToPhysical at (u,v,w)=(0/1,0/1,0/1)
        // does NOT equal corners_[0..7], the parametric mapper is broken
        // for this topology.
        const auto& corners = paramMapper_.getCorners();
        std::fprintf(stderr,
            "[KOO_MAP_DEBUG] bent neutral lengths: i=%.4e j=%.4e k=%.4e arcAxis=%d\n",
            edgeCalc_.getNeutralLengthI(),
            edgeCalc_.getNeutralLengthJ(),
            edgeCalc_.getNeutralLengthK(),
            paramMapper_.getArcAxis());
        for (int c = 0; c < 8; ++c) {
            int ui = (c & 1) ? 1 : 0;  // bit 0 -> i
            int vi = (c & 2) ? 1 : 0;  // bit 1 -> j
            int wi = (c & 4) ? 1 : 0;  // bit 2 -> k
            // LS-DYNA hex corner index for (ui,vi,wi):
            //   0: (0,0,0) idx 0    1: (1,0,0) idx 1
            //   2: (0,1,0) idx 3    3: (1,1,0) idx 2
            //   4: (0,0,1) idx 4    5: (1,0,1) idx 5
            //   6: (0,1,1) idx 7    7: (1,1,1) idx 6
            int hexIdx;
            switch (c) {
                case 0: hexIdx = 0; break;
                case 1: hexIdx = 1; break;
                case 2: hexIdx = 3; break;
                case 3: hexIdx = 2; break;
                case 4: hexIdx = 4; break;
                case 5: hexIdx = 5; break;
                case 6: hexIdx = 7; break;
                case 7: hexIdx = 6; break;
                default: hexIdx = 0;
            }
            Vector3D paramPos = paramMapper_.mapToPhysical((double)ui, (double)vi, (double)wi);
            const Vector3D& cornerPos = corners[hexIdx];
            std::fprintf(stderr,
                "[KOO_MAP_DEBUG]   corner(uvw=%d%d%d) hex[%d]=(%.6e,%.6e,%.6e)  map(uvw)=(%.6e,%.6e,%.6e)\n",
                ui, vi, wi, hexIdx,
                cornerPos.x, cornerPos.y, cornerPos.z,
                paramPos.x,  paramPos.y,  paramPos.z);
        }
        // Mid-point evaluations: scan each parametric axis in isolation
        // (others held at 0) to see if the curve actually moves. If
        // mapToPhysical(0.5, 0, 0) ~= mapToPhysical(0, 0, 0), the i-axis
        // interpolation is collapsed -> Jacobian collapse explained.
        const double pts[3] = {0.0, 0.5, 1.0};
        for (int axis = 0; axis < 3; ++axis) {
            for (int s = 0; s < 3; ++s) {
                double u = (axis == 0) ? pts[s] : 0.0;
                double v = (axis == 1) ? pts[s] : 0.0;
                double w = (axis == 2) ? pts[s] : 0.0;
                Vector3D p = paramMapper_.mapToPhysical(u, v, w);
                std::fprintf(stderr,
                    "[KOO_MAP_DEBUG]   axis=%c sweep t=%.1f -> (%.6e,%.6e,%.6e)\n",
                    "ijk"[axis], pts[s], p.x, p.y, p.z);
            }
        }

        // Print first few sample jacFlat/jacBent pairs + dxdu/dv/dw vectors.
        // The dxd*_jac vectors expose WHICH parametric direction collapsed:
        // if |dxdu_jac| ~ machine eps but |dxdv_jac|, |dxdw_jac| are
        // reasonable, the i-axis mapping is broken (and likewise for j/k).
        auto computeJacWithVectors = [](const std::array<Vector3D, 8>& c,
                                        Vector3D& du, Vector3D& dv, Vector3D& dw) {
            du = (c[1] + c[2] + c[5] + c[6]) * 0.25 -
                 (c[0] + c[3] + c[4] + c[7]) * 0.25;
            dv = (c[2] + c[3] + c[6] + c[7]) * 0.25 -
                 (c[0] + c[1] + c[4] + c[5]) * 0.25;
            dw = (c[4] + c[5] + c[6] + c[7]) * 0.25 -
                 (c[0] + c[1] + c[2] + c[3]) * 0.25;
            return du.dot(dv.cross(dw));
        };
        auto vmag = [](const Vector3D& v) {
            return std::sqrt(v.x*v.x + v.y*v.y + v.z*v.z);
        };
        int printed = 0;
        for (const auto& pair : flatElems) {
            if (printed >= 5) break;
            const Element& elem = pair.second;
            if (elem.type != ElementType::HEX8) continue;
            std::array<Vector3D, 8> fc, bc;
            bool ok = true;
            for (int idx = 0; idx < 8; ++idx) {
                const Node* n = flatMesh_->getNode(elem.nodeIds[idx]);
                if (!n) { ok = false; break; }
                fc[idx] = n->position;
            }
            if (!ok) continue;
            Vector3D du_f, dv_f, dw_f;
            double jf = computeJacWithVectors(fc, du_f, dv_f, dw_f);
            for (int idx = 0; idx < 8; ++idx) bc[idx] = mapOne(fc[idx]);
            Vector3D du_b, dv_b, dw_b;
            double jb = computeJacWithVectors(bc, du_b, dv_b, dw_b);
            std::fprintf(stderr,
                "[KOO_MAP_DEBUG]   elem %d: jacFlat=%+.4e jacBent=%+.4e\n",
                pair.first, jf, jb);
            std::fprintf(stderr,
                "[KOO_MAP_DEBUG]     bent dxd*_jac magnitudes: u=%.4e v=%.4e w=%.4e\n",
                vmag(du_b), vmag(dv_b), vmag(dw_b));
            printed++;
        }
    }
}

void MeshRemapper::analyzeSourceMesh() {
    // Pre-map source mesh diagnostic: count HEX8 elements by Jacobian sign
    // in the source flat mesh. This tells the user whether their input
    // already had problems before mapping started, separating mesh-side
    // bugs from mapping-side bugs.
    stats_.sourceHex8Count = 0;
    stats_.sourcePosJacCount = 0;
    stats_.sourceNegJacCount = 0;
    stats_.sourceDegenerateCount = 0;
    stats_.sourceMinJac = std::numeric_limits<double>::max();
    stats_.sourceMaxJac = std::numeric_limits<double>::lowest();

    if (!flatMesh_) return;

    auto computeJac = [](const std::array<Vector3D, 8>& c) {
        Vector3D dxdu = (c[1] + c[2] + c[5] + c[6]) * 0.25 -
                        (c[0] + c[3] + c[4] + c[7]) * 0.25;
        Vector3D dxdv = (c[2] + c[3] + c[6] + c[7]) * 0.25 -
                        (c[0] + c[1] + c[4] + c[5]) * 0.25;
        Vector3D dxdw = (c[4] + c[5] + c[6] + c[7]) * 0.25 -
                        (c[0] + c[1] + c[2] + c[3]) * 0.25;
        return dxdu.dot(dxdv.cross(dxdw));
    };

    for (const auto& pair : flatMesh_->getElements()) {
        const Element& elem = pair.second;
        if (elem.type != ElementType::HEX8) continue;
        std::array<Vector3D, 8> c;
        bool ok = true;
        for (int i = 0; i < 8; ++i) {
            const Node* n = flatIndex_.find(elem.nodeIds[i]);   // = flatMesh_->getNode()
            if (!n) { ok = false; break; }
            c[i] = n->position;
        }
        if (!ok) continue;
        double j = computeJac(c);
        ++stats_.sourceHex8Count;
        if (std::abs(j) < 1e-15)      ++stats_.sourceDegenerateCount;
        else if (j > 0)               ++stats_.sourcePosJacCount;
        else                          ++stats_.sourceNegJacCount;
        if (j < stats_.sourceMinJac) stats_.sourceMinJac = j;
        if (j > stats_.sourceMaxJac) stats_.sourceMaxJac = j;
    }

    if (stats_.sourceHex8Count == 0) {
        stats_.sourceMinJac = 0;
        stats_.sourceMaxJac = 0;
    }
}

void MeshRemapper::reorientMappedElements() {
    // Per-element orientation preservation.
    //
    // For each HEX8 element, compare Jacobian sign in the source flat mesh
    // vs. the mapped result. If the signs disagree, the mapping inverted
    // orientation for this element -- swap n[0..3] <-> n[4..7] to restore
    // matching sign. A right-handed source element stays right-handed.
    //
    // Connectivity swap semantics:
    //   - Swapping bottom/top faces reverses local ζ (k) while ξ,η are
    //     preserved. This is a reflection, not a rotation.
    //   - Physical geometry of the element is unchanged (same 8 corner
    //     points, just relabeled). Jacobian magnitude is preserved.
    //
    // Stress / history-variable handling (for future workflows that
    // propagate stress through map -- currently the map pipeline does not
    // read or write *INITIAL_STRESS_SOLID):
    //   - LS-DYNA *INITIAL_STRESS_SOLID stores stress tensor components
    //     in GLOBAL coordinates. Global stress is invariant under element
    //     relabeling, so the numeric stress values stay unchanged.
    //   - For NINT = 1 (default hex), there is a single integration point
    //     at the centroid. Its physical location is identical before and
    //     after swap, so the 1 stress tuple stays unchanged.
    //   - For NINT > 1 (e.g. 2x2x2 Gauss), integration points live at
    //     natural-coord positions like (±1/sqrt3, ±1/sqrt3, ±1/sqrt3).
    //     Swap flips ζ, so the mapped NINT list must be reordered to pair
    //     each new integration-point position with the correct stress
    //     tuple. The pairing is: (ξ,η,+ζ_k) <-> (ξ,η,-ζ_k), which for
    //     Gauss-ordered 8-point lists swaps lower 4 with upper 4.
    //   - Currently stress is not attached to Element, so no action here.
    //     If added later, the reorder should happen at the same site
    //     where the connectivity swap is executed, using NINT from the
    //     element's section card.
    if (!flatMesh_) return;

    auto computeJac = [](const std::array<Vector3D, 8>& c) {
        Vector3D dxdu = (c[1] + c[2] + c[5] + c[6]) * 0.25 -
                        (c[0] + c[3] + c[4] + c[7]) * 0.25;
        Vector3D dxdv = (c[2] + c[3] + c[6] + c[7]) * 0.25 -
                        (c[0] + c[1] + c[4] + c[5]) * 0.25;
        Vector3D dxdw = (c[4] + c[5] + c[6] + c[7]) * 0.25 -
                        (c[0] + c[1] + c[2] + c[3]) * 0.25;
        return dxdu.dot(dxdv.cross(dxdw));
    };

    const auto& flatElems = flatMesh_->getElements();
    auto& resultElems = resultMesh_.elements;
    int reoriented = 0;

    // 요소 하나에 맵 찾기가 17번이었다(평판 요소 1 · 평판 절점 8 · 결과 절점 8 — HEX8 160만에서 ~2.1 s).
    // 절점은 색인으로(평판은 step3 의 것, 결과는 여기서 만든다 — 이 루프는 결과 절점을 바꾸지 않는다),
    // 평판 요소는 앞으로만 가는 반복자로 찾는다 — 결과 요소를 ID 오름차순으로 돌므로 `find` 와 같은 답이다.
    NodeIdIndex resultIndex;
    resultIndex.build(resultMesh_.nodes);
    auto fIt = flatElems.begin();

    for (auto& pair : resultElems) {
        Element& mapped = pair.second;
        if (mapped.type == ElementType::QUAD4) continue;

        while (fIt != flatElems.end() && fIt->first < pair.first) ++fIt;
        if (fIt == flatElems.end() || fIt->first != pair.first) continue;
        const Element& flat = fIt->second;

        // jacFlat from source corner positions
        std::array<Vector3D, 8> fc;
        bool ok = true;
        for (int i = 0; i < 8; ++i) {
            const Node* n = flatIndex_.find(flat.nodeIds[i]);   // = flatMesh_->getNode()
            if (!n) { ok = false; break; }
            fc[i] = n->position;
        }
        if (!ok) continue;
        double jacFlat = computeJac(fc);
        if (std::abs(jacFlat) < 1e-15) continue;  // degenerate source, skip

        // jacBent from mapped corner positions (after step4)
        std::array<Vector3D, 8> bc;
        for (int i = 0; i < 8; ++i) {
            const Node* n = resultIndex.find(mapped.nodeIds[i]);   // = resultMesh_.getNode()
            if (!n) { ok = false; break; }
            bc[i] = n->getEffectivePosition();
        }
        if (!ok) continue;
        double jacBent = computeJac(bc);
        if (std::abs(jacBent) < 1e-15) continue;  // degenerate mapped, leave alone

        // Two modes:
        //   - default (forcePositive_=false): preserve source sign. Swap
        //     only when mapping flipped sign relative to the source. A
        //     left-handed source stays left-handed.
        //   - force-positive: ignore source sign and swap whenever the
        //     mapped Jacobian is negative. Use this when the source mesh
        //     has unreliable winding and a strictly LS-DYNA-valid output
        //     is required.
        bool needSwap;
        if (forcePositive_) {
            needSwap = (jacBent < 0);
        } else {
            needSwap = ((jacFlat > 0) != (jacBent > 0));
        }
        if (!needSwap) continue;

        // Sign mismatch: swap the node order to restore desired orientation.
        // 바꿀 수 없는 꼴(중간절점 차례를 모르는 2차 …)은 그대로 둔다 — 음수로 남아 step6 이 센다
        if (!winding::blocked(resultMesh_, mapped).empty()) continue;
        winding::flip(resultMesh_, mapped);
        ++reoriented;
    }

    stats_.reorientedElements = reoriented;
}

void MeshRemapper::applyOutputFlip() {
    // Mirror node coordinates along requested axes.
    auto& nodes = resultMesh_.nodes;
    for (auto& pair : nodes) {
        Node& n = pair.second;
        Vector3D pos = n.getEffectivePosition();
        if (flipOutX_) pos.x = -pos.x;
        if (flipOutY_) pos.y = -pos.y;
        if (flipOutZ_) pos.z = -pos.z;
        n.position = pos;
        n.setMappedPosition(pos);
    }

    // Each axis mirror reverses the local handedness. Two mirrors compose
    // to a rotation (handedness preserved); three mirrors flip again.
    // Compensate odd parity by swapping the node order of every solid.
    int parity = (int)flipOutX_ + (int)flipOutY_ + (int)flipOutZ_;
    if (parity % 2 == 1) winding::flipAll(resultMesh_);   // 못 뒤집는 꼴은 performMapping 이 앞에서 멈췄다
}

} // namespace KooRemapper
