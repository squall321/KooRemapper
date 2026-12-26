#include "mapper/ShellMapper.h"
#include "util/Logger.h"
#include "util/Validator.h"
#include <algorithm>
#include <cmath>
#include <cstdio>

// Knowledge graph (lat.md):
//   @lat: [[modules/mapper]]

namespace KooRemapper {

std::array<double, 4> ShellMapper::shapeFunctions(double xi, double eta) {
    return {
        0.25 * (1.0 - xi) * (1.0 - eta),
        0.25 * (1.0 + xi) * (1.0 - eta),
        0.25 * (1.0 + xi) * (1.0 + eta),
        0.25 * (1.0 - xi) * (1.0 + eta)
    };
}

std::array<double, 4> ShellMapper::shapeFunctionDerivsXi(double xi, double eta) {
    (void)xi;
    return {
        -0.25 * (1.0 - eta),
         0.25 * (1.0 - eta),
         0.25 * (1.0 + eta),
        -0.25 * (1.0 + eta)
    };
}

std::array<double, 4> ShellMapper::shapeFunctionDerivsEta(double xi, double eta) {
    (void)eta;
    return {
        -0.25 * (1.0 - xi),
        -0.25 * (1.0 + xi),
         0.25 * (1.0 + xi),
         0.25 * (1.0 - xi)
    };
}

bool ShellMapper::build(const ShellMesh& bentShell) {
    bentShell_ = &bentShell;
    unmappedCount_ = 0;

    // Step 1: Unfold bent shell to flat 2D
    if (!unfolder_.unfold(bentShell)) {
        errorMessage_ = "Failed to unfold shell mesh";
        return false;
    }
    // 펼친 조각이 셸의 일부뿐이면 멈춘다(2026-12-26 — 예전엔 그 조각에 상세 메시 전체를 맞춰 찌그러진 모양을 rc 0 으로 냈다)
    if (unfolder_.getUnfoldedCount() < bentShell.getElementCount()) {
        errorMessage_ = "셸 요소 " + std::to_string(bentShell.getElementCount()) + " 개 가운데 " + std::to_string(unfolder_.getUnfoldedCount()) +
                        " 개만 펼쳤다 — 모서리로 이어진 한 장이 아니다(조각이 나뉘었거나, 맞닿은 자리의 절점을 합치지 않았거나, 한 모서리를 셋 이상이 쓴다). "
                        "한 장으로 이어진 셸을 주십시오. 출력 파일을 쓰지 않았습니다";
        return false;
    }

    // Step 2: Build spatial hash from unfolded elements
    spatialHash_.build(bentShell.getElements(), unfolder_.getFlatPositions());

    return true;
}

Vector3D ShellMapper::interpolateOnBentSurface(int elemId, double xi, double eta) const {
    const auto* elem = bentShell_->getElement(elemId);
    if (!elem) return Vector3D();

    auto N = shapeFunctions(xi, eta);
    Vector3D pos;

    for (int i = 0; i < 4; ++i) {
        const Node* node = bentShell_->getNode(elem->nodeIds[i]);
        if (node) {
            pos += node->position * N[i];
        }
    }

    return pos;
}

Vector3D ShellMapper::computeNormal(int elemId, double xi, double eta) const {
    const auto* elem = bentShell_->getElement(elemId);
    if (!elem) return Vector3D(0, 0, 1);

    // Interpolate node-averaged normals using shape functions (smooth normal)
    // This gives continuous normal variation within each element,
    // enabling proper bending strain capture through thickness.
    auto N = shapeFunctions(xi, eta);
    Vector3D normal;
    for (int i = 0; i < 4; ++i) {
        normal += bentShell_->getNodeNormal(elem->nodeIds[i]) * N[i];
    }

    double mag = normal.magnitude();
    if (mag > 1e-15) {
        return normal / mag;
    }

    // Fallback: tangent cross product (for degenerate cases)
    auto dNdxi = shapeFunctionDerivsXi(xi, eta);
    auto dNdeta = shapeFunctionDerivsEta(xi, eta);

    Vector3D dPdxi, dPdeta;
    for (int i = 0; i < 4; ++i) {
        const Node* node = bentShell_->getNode(elem->nodeIds[i]);
        if (node) {
            dPdxi += node->position * dNdxi[i];
            dPdeta += node->position * dNdeta[i];
        }
    }

    normal = dPdxi.cross(dPdeta);
    mag = normal.magnitude();
    if (mag > 1e-15) {
        return normal / mag;
    }
    return Vector3D(0, 0, 1);
}

void ShellMapper::computeAlignment(const Mesh& flatDetail) const {
    // Get unfolded shell bounding box
    Vector2D unfoldMin, unfoldMax;
    unfolder_.getBoundingBox(unfoldMin, unfoldMax);
    double unfoldSizeX = unfoldMax.x - unfoldMin.x;
    double unfoldSizeY = unfoldMax.y - unfoldMin.y;

    // Get flat detail XY bounding box
    auto [flatBBMin, flatBBMax] = flatDetail.getBoundingBox();
    double flatSizeX = flatBBMax.x - flatBBMin.x;
    double flatSizeY = flatBBMax.y - flatBBMin.y;

    flatMinX_ = flatBBMin.x;
    flatMinY_ = flatBBMin.y;
    flatMaxX_ = flatBBMax.x;
    flatMaxY_ = flatBBMax.y;

    // Detect axis swap: compare aspect ratios
    // Normal:  flat X → unfold X, flat Y → unfold Y
    // Swapped: flat X → unfold Y, flat Y → unfold X (with reversal for orientation)
    if (unfoldSizeX > 1e-15 && unfoldSizeY > 1e-15 &&
        flatSizeX > 1e-15 && flatSizeY > 1e-15) {

        double ratioNormal = std::abs(flatSizeX / flatSizeY - unfoldSizeX / unfoldSizeY);
        double ratioSwapped = std::abs(flatSizeX / flatSizeY - unfoldSizeY / unfoldSizeX);

        axesSwapped_ = (ratioSwapped < ratioNormal);

        if (axesSwapped_) {
            // Swap + reverse one axis to convert reflection to rotation (det=+1)
            // flat X → unfold Y (normal direction)
            // flat Y → unfold X (reversed direction: flatMaxY maps to unfoldMinX)
            scaleX_ = unfoldSizeY / flatSizeX;
            scaleY_ = unfoldSizeX / flatSizeY;
            offsetX_ = unfoldMin.y;
            offsetY_ = unfoldMax.x;  // Start from max, go backwards
        } else {
            // flat X → unfold X, flat Y → unfold Y
            scaleX_ = unfoldSizeX / flatSizeX;
            scaleY_ = unfoldSizeY / flatSizeY;
            offsetX_ = unfoldMin.x;
            offsetY_ = unfoldMin.y;
        }
    } else {
        axesSwapped_ = false;
        scaleX_ = scaleY_ = 1.0;
        offsetX_ = offsetY_ = 0.0;
    }

    alignmentComputed_ = true;
}

std::string ShellMapper::stretchText() const {
    const double tol = 5e-4;
    if (!(std::abs(scaleX_ - 1.0) > tol || std::abs(scaleY_ - 1.0) > tol)) return "";
    char buf[256];
    snprintf(buf, sizeof(buf),
             "정합이 디테일을 늘렸습니다: %+.4f%% / %+.4f%% (두 축) — 디테일의 펴진 길이가 "
             "기준 셸과 다릅니다. 이 차이는 **가짜 변형률**로 남습니다.",
             (scaleX_ - 1.0) * 100.0, (scaleY_ - 1.0) * 100.0);
    return buf;
}

void ShellMapper::transformToUnfolded(double flatX, double flatY,
                                       double& unfoldX, double& unfoldY) const {
    if (axesSwapped_) {
        // flat X → unfold Y (forward), flat Y → unfold X (reversed for orientation)
        unfoldY = (flatX - flatMinX_) * scaleX_ + offsetX_;
        unfoldX = offsetY_ - (flatY - flatMinY_) * scaleY_;
    } else {
        unfoldX = (flatX - flatMinX_) * scaleX_ + offsetX_;
        unfoldY = (flatY - flatMinY_) * scaleY_ + offsetY_;
    }
}

Vector3D ShellMapper::mapPoint(const Vector3D& flatPoint, double thickness) const {
    if (!bentShell_) return flatPoint;

    double x = flatPoint.x;
    double y = flatPoint.y;
    double z = flatPoint.z;

    // Transform flat detail coordinates to unfolded shell coordinates
    double ux, uy;
    transformToUnfolded(x, y, ux, uy);

    // Find which flat shell element contains this (ux, uy) point
    double xi, eta;
    int elemId = spatialHash_.findContainingElement(ux, uy, xi, eta);

    if (elemId < 0) {
        unmappedCount_++;
        return flatPoint;  // Return original if not found
    }

    // Interpolate position on bent surface
    Vector3D surfacePos = interpolateOnBentSurface(elemId, xi, eta);

    // Compute shell normal at this point
    Vector3D normal = computeNormal(elemId, xi, eta);

    // Map thickness direction: z is the offset from the shell mid-surface
    // If thickness > 0, normalize z to [-0.5, 0.5] range
    double w = 0.0;
    if (thickness > 1e-15) {
        w = z / thickness;
    }

    return surfacePos + normal * (w * thickness);
}

double ShellMapper::stretch() const { return std::max(std::abs(scaleX_ - 1.0), std::abs(scaleY_ - 1.0)); }

void ShellMapper::place(const Mesh& flatDetail, Mesh& resultMesh, double thickness) {
    // Compute alignment transform (flat detail BB → unfolded shell BB)
    computeAlignment(flatDetail);

    // Copy mesh structure
    resultMesh = flatDetail;
    unmappedCount_ = 0;

    // Map each node
    for (auto& [nodeId, node] : resultMesh.nodes) {
        Vector3D bentPos = mapPoint(node.position, thickness);
        node.setMappedPosition(bentPos);
    }
}

bool ShellMapper::mapMesh(const Mesh& flatDetail, Mesh& resultMesh, double thickness) {
    if (!bentShell_) {
        errorMessage_ = "ShellMapper not built";
        return false;
    }

    auto invertedIn = [&](const Mesh& mapped) {   // 매핑 뒤 뒤집힌 솔리드 — 옮긴 절점과 평판에 남은 절점을 함께 쓰는 요소가 찌그러진다
        int count = 0;
        for (const auto& [eid, elem] : mapped.getElements())
            if (Validator::jacobianApplies(elem) && Validator::calculateJacobian(mapped, elem) <= 0 &&
                Validator::calculateJacobian(flatDetail, elem) > 0) ++count;
        return count;
    };
    place(flatDetail, resultMesh, thickness);
    ShellMapper inside;   // 안쪽에서 다시 편 것 — 찌그러짐의 평균이 줄어도 상자가 커지거나 접힐 수 있어(평평한 테두리 안에 혹이 난 판) 매핑한 결과로 고른다
    if (inside.unfolder_.unfoldFromInside(*bentShell_, unfolder_)) {
        inside.bentShell_ = bentShell_;
        inside.spatialHash_.build(bentShell_->getElements(), inside.unfolder_.getFlatPositions());
        Mesh again;
        inside.place(flatDetail, again, thickness);
        if (inside.axesSwapped_ == axesSwapped_ && inside.stretch() <= stretch() && inside.unmappedCount_ <= unmappedCount_ && invertedIn(again) <= invertedIn(resultMesh)) {
            resultMesh = std::move(again);
            *this = std::move(inside);
        }
    }
    if (unmappedCount_ > 0)
        Logger::instance().warning("ShellMapper: 절점 " + std::to_string(resultMesh.getNodeCount()) + " 개 가운데 " + std::to_string(unmappedCount_) +
                                   " 개가 펼친 셸 밖이라 옮기지 못했다 — 평판 자리에 그대로 뒀다. 음의 야코비안이 된 요소 " + std::to_string(invertedIn(resultMesh)) + " 개");

    return true;
}

} // namespace KooRemapper
