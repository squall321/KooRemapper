#include "analysis/ElementAnalyzer.h"
#include "analysis/DeformationGradient.h"
#include <limits>
#include <algorithm>
#include <atomic>

// Knowledge graph (lat.md):
//   @lat: [[modules/analysis]]

#ifdef USE_OPENMP
#include <omp.h>
#endif

namespace KooRemapper {

ElementAnalyzer::ElementAnalyzer()
    : strainType_(StrainType::ENGINEERING)
    , numGaussPoints_(1)
    , usePartMaterials_(true)   // Default: use part materials if available
    , useParallel_(true)        // Default: parallel enabled
{}

void ElementAnalyzer::setMaterial(const MaterialModel& material)
{
    material_ = material;
}

void ElementAnalyzer::clearMaterial()
{
    material_.reset();
}

const MaterialModel* ElementAnalyzer::getMaterialForElement(const Element& elem, const Mesh& refMesh) const
{
    // First, try to get material from mesh (part -> material mapping)
    if (usePartMaterials_) {
        const MaterialData* matData = refMesh.getElementMaterial(elem);
        if (matData && matData->isValid()) {
            // Create a static MaterialModel from MaterialData
            // Note: This is a workaround - in production, we'd cache these
            static thread_local MaterialModel cachedMaterial;
            cachedMaterial = MaterialModel::isotropicElastic(matData->E, matData->nu);
            return &cachedMaterial;
        }
    }
    
    // Fall back to default material
    if (material_.has_value()) {
        return &material_.value();
    }
    
    return nullptr;
}

bool ElementAnalyzer::validateMeshPair(const Mesh& mesh1, const Mesh& mesh2, std::string& error)
{
    // Check node count
    if (mesh1.getNodeCount() != mesh2.getNodeCount()) {
        error = "Node count mismatch: " + std::to_string(mesh1.getNodeCount()) 
              + " vs " + std::to_string(mesh2.getNodeCount());
        return false;
    }
    
    // Check element count
    if (mesh1.getElementCount() != mesh2.getElementCount()) {
        error = "Element count mismatch: " + std::to_string(mesh1.getElementCount())
              + " vs " + std::to_string(mesh2.getElementCount());
        return false;
    }
    
    // Check that all elements have matching node IDs
    const auto& elems1 = mesh1.getElements();
    const auto& elems2 = mesh2.getElements();
    
    for (const auto& [id, elem1] : elems1) {
        auto it = elems2.find(id);
        if (it == elems2.end()) {
            error = "Element " + std::to_string(id) + " not found in second mesh";
            return false;
        }
        
        const Element& elem2 = it->second;
        for (int i = 0; i < 8; ++i) {
            if (elem1.nodeIds[i] != elem2.nodeIds[i]) {
                error = "Element " + std::to_string(id) + " has different connectivity";
                return false;
            }
        }
    }
    
    return true;
}

ElementResult ElementAnalyzer::analyzeElement(
    const Element& elem,
    const Mesh& refMesh,
    const Mesh& defMesh)
{
    ElementResult result;
    result.elementId = elem.id;
    result.isValid = false;
    
    // Get material for this element (from part or default)
    const MaterialModel* elemMaterial = getMaterialForElement(elem, refMesh);
    
    if (elem.type == ElementType::HEX8 || elem.type == ElementType::PENTA6) {
        // Get node positions
        std::array<Vector3D, 8> refNodes, defNodes;
        
        for (int i = 0; i < 8; ++i) {
            const Node* refNode = refMesh.getNode(elem.nodeIds[i]);
            const Node* defNode = defMesh.getNode(elem.nodeIds[i]);
            
            if (!refNode || !defNode) {
                result.errorMessage = "Missing node " + std::to_string(elem.nodeIds[i]);
                return result;
            }
            
            refNodes[i] = refNode->getEffectivePosition();
            defNodes[i] = defNode->getEffectivePosition();
        }
        
        return analyzeHex8(elem, refNodes, defNodes, elemMaterial);
    }
    else if (elem.type == ElementType::TET4) {
        // Get node positions
        std::array<Vector3D, 4> refNodes, defNodes;
        
        for (int i = 0; i < 4; ++i) {
            const Node* refNode = refMesh.getNode(elem.nodeIds[i]);
            const Node* defNode = defMesh.getNode(elem.nodeIds[i]);
            
            if (!refNode || !defNode) {
                result.errorMessage = "Missing node " + std::to_string(elem.nodeIds[i]);
                return result;
            }
            
            refNodes[i] = refNode->getEffectivePosition();
            defNodes[i] = defNode->getEffectivePosition();
        }
        
        return analyzeTet4(elem, refNodes, defNodes, elemMaterial);
    }
    else {
        result.errorMessage = elem.type == ElementType::QUAD4 ? "셸은 셈하지 않는다(솔리드만)"
                            : elem.type == ElementType::TET10 ? "10 절점 사면체는 셈하지 않는다(8 절점 육면체 · 6 절점 쐐기 · 4 절점 사면체만)"
                                                              : "셈하지 않는 요소 종류다(8 절점 육면체 · 6 절점 쐐기 · 4 절점 사면체만)";
        return result;
    }
}

namespace {

// 변형 메시에 적을 응력은 지금 자리의 전역 성분(코시)이다. 그린 변형률로 센 응력은 편 메시 좌표의 것(2차 피올라 · 키르히호프)이라 F 로 옮긴다
//   (2026-12-24 — 전엔 그대로 적어, 굽혀 돌아간 요소의 응력이 돌지 않았다). 작은 변형률 식은 회전을 무시하므로 옮기지 않는다
StressTensor stressInPlace(const MaterialModel& material, const StrainTensor& strain, const Matrix3x3& F, StrainType type)
{
    const StressTensor s = material.computeStress(strain);
    if (type != StrainType::GREEN_LAGRANGE) return s;
    const double J = F.determinant();
    if (!(J > 0.0)) throw std::runtime_error("기준과 변형 메시 사이에 뒤집힌 요소다(det F <= 0) — 응력을 셀 수 없다");
    return StressTensor::fromMatrix(F * s.toMatrix() * F.transpose() * (1.0 / J));
}

}  // namespace

ElementResult ElementAnalyzer::analyzeHex8(
    const Element& elem,
    const std::array<Vector3D, 8>& refNodes,
    const std::array<Vector3D, 8>& defNodes,
    const MaterialModel* elemMaterial)
{
    ElementResult result;
    result.elementId = elem.id;
    
    // Compute element center
    result.center = Vector3D(0, 0, 0);
    for (int i = 0; i < 8; ++i) {
        result.center += defNodes[i];
    }
    result.center = result.center / 8.0;
    
    try {
        // Get Gauss points
        auto gaussPoints = DeformationGradient::gaussPointsHex8(numGaussPoints_);
        
        // Accumulate strain and stress at Gauss points
        StrainTensor avgStrain;
        StressTensor avgStress;
        double totalWeight = 0;
        
        for (const auto& gp : gaussPoints) {
            double xi = gp[0];
            double eta = gp[1];
            double zeta = gp[2];
            double weight = gp[3];
            
            // Compute deformation gradient
            Matrix3x3 F = DeformationGradient::computeHex8(
                refNodes, defNodes, xi, eta, zeta);
            
            // Compute strain
            StrainTensor strain = StrainTensor::fromDeformationGradient(F, strainType_);
            
            avgStrain += strain * weight;
            if (elemMaterial) avgStress += stressInPlace(*elemMaterial, strain, F, strainType_) * weight;
            totalWeight += weight;
        }
        
        // Average
        if (totalWeight > 0) {
            avgStrain *= (1.0 / totalWeight);
            avgStress = avgStress * (1.0 / totalWeight);
        }
        
        result.strain = avgStrain;
        result.vonMisesStrain = avgStrain.vonMisesStrain();
        
        auto principalStrains = avgStrain.principalStrains();
        result.maxPrincipalStrain = principalStrains[0];
        result.minPrincipalStrain = principalStrains[2];
        
        // Compute stress if material is available
        if (elemMaterial) {
            result.stress = avgStress;
            result.vonMisesStress = result.stress.vonMises();
            
            auto principalStresses = result.stress.principalStresses();
            result.maxPrincipalStress = principalStresses[0];
            result.minPrincipalStress = principalStresses[2];
        }
        
        result.isValid = true;
    }
    catch (const std::exception& e) {
        result.isValid = false;
        result.errorMessage = e.what();
    }
    
    return result;
}

ElementResult ElementAnalyzer::analyzeTet4(
    const Element& elem,
    const std::array<Vector3D, 4>& refNodes,
    const std::array<Vector3D, 4>& defNodes,
    const MaterialModel* elemMaterial)
{
    ElementResult result;
    result.elementId = elem.id;
    
    // Compute element center
    result.center = Vector3D(0, 0, 0);
    for (int i = 0; i < 4; ++i) {
        result.center += defNodes[i];
    }
    result.center = result.center / 4.0;
    
    try {
        // TET4 has constant strain
        Matrix3x3 F = DeformationGradient::computeTet4(refNodes, defNodes);
        
        result.strain = StrainTensor::fromDeformationGradient(F, strainType_);
        result.vonMisesStrain = result.strain.vonMisesStrain();
        
        auto principalStrains = result.strain.principalStrains();
        result.maxPrincipalStrain = principalStrains[0];
        result.minPrincipalStrain = principalStrains[2];
        
        // Compute stress if material is available
        if (elemMaterial) {
            result.stress = stressInPlace(*elemMaterial, result.strain, F, strainType_);
            result.vonMisesStress = result.stress.vonMises();
            
            auto principalStresses = result.stress.principalStresses();
            result.maxPrincipalStress = principalStresses[0];
            result.minPrincipalStress = principalStresses[2];
        }
        
        result.isValid = true;
    }
    catch (const std::exception& e) {
        result.isValid = false;
        result.errorMessage = e.what();
    }
    
    return result;
}

MeshAnalysisResult ElementAnalyzer::analyzeMesh(
    const Mesh& refMesh,
    const Mesh& defMesh,
    std::function<void(int)> progress)
{
    MeshAnalysisResult result;

    // Determine if we have any materials available
    // Either from mesh's part->material mapping or from default material
    bool hasAnyMaterial = material_.has_value();
    if (usePartMaterials_ && refMesh.getMaterialCount() > 0) {
        hasAnyMaterial = true;
    }
    result.hasMaterial = hasAnyMaterial;

    const auto& elements = refMesh.getElements();
    size_t total = elements.size();

    // Convert map to vector for parallel access
    std::vector<const Element*> elemPtrs;
    elemPtrs.reserve(total);
    for (const auto& [id, elem] : elements) {
        elemPtrs.push_back(&elem);
    }

    result.elementResults.resize(total);

    std::atomic<int> validCount{0};
    std::atomic<int> invalidCount{0};
    std::atomic<int> processed{0};
    int totalInt = static_cast<int>(total);

#ifdef USE_OPENMP
    if (useParallel_) {
        #pragma omp parallel for schedule(dynamic, 100)
        for (int i = 0; i < totalInt; ++i) {
            const Element& elem = *elemPtrs[i];
            result.elementResults[i] = analyzeElement(elem, refMesh, defMesh);

            if (result.elementResults[i].isValid) {
                validCount++;
            } else {
                invalidCount++;
            }

            int p = ++processed;
            if (progress && totalInt > 0 && (p % 1000 == 0 || p == totalInt)) {
                #pragma omp critical
                {
                    progress(100 * p / totalInt);
                }
            }
        }
    } else
#endif
    {
        // Sequential processing
        for (int i = 0; i < totalInt; ++i) {
            const Element& elem = *elemPtrs[i];
            result.elementResults[i] = analyzeElement(elem, refMesh, defMesh);

            if (result.elementResults[i].isValid) {
                validCount++;
            } else {
                invalidCount++;
            }

            processed++;
            if (progress && totalInt > 0) {
                progress(100 * processed / totalInt);
            }
        }
    }

    result.validElements = validCount;
    result.invalidElements = invalidCount;

    computeStatistics(result);

    return result;
}

void ElementAnalyzer::computeStatistics(MeshAnalysisResult& result)
{
    if (result.elementResults.empty()) return;
    
    result.minVonMisesStrain = std::numeric_limits<double>::max();
    result.maxVonMisesStrain = std::numeric_limits<double>::lowest();
    result.minVonMisesStress = std::numeric_limits<double>::max();
    result.maxVonMisesStress = std::numeric_limits<double>::lowest();
    
    double sumStrain = 0;
    double sumStress = 0;
    int validCount = 0;
    
    for (const auto& er : result.elementResults) {
        if (!er.isValid) continue;
        
        result.minVonMisesStrain = std::min(result.minVonMisesStrain, er.vonMisesStrain);
        result.maxVonMisesStrain = std::max(result.maxVonMisesStrain, er.vonMisesStrain);
        sumStrain += er.vonMisesStrain;
        
        if (result.hasMaterial) {
            result.minVonMisesStress = std::min(result.minVonMisesStress, er.vonMisesStress);
            result.maxVonMisesStress = std::max(result.maxVonMisesStress, er.vonMisesStress);
            sumStress += er.vonMisesStress;
        }
        
        validCount++;
    }
    
    if (validCount > 0) {
        result.avgVonMisesStrain = sumStrain / validCount;
        if (result.hasMaterial) {
            result.avgVonMisesStress = sumStress / validCount;
        }
    } else {
        // ⚠ **센티넬을 그대로 두면 안 된다.** 유효 요소가 하나도 없으면 위 min/max 가 초기값
        // (`numeric_limits<double>::max()` / `lowest()`)으로 남아, 요약이 309자리 숫자
        // (1.797693e+308 과 그 음수)를 "변형률" 이라고 찍는다 — 셸 전용 덱에 prestress 를 돌렸을 때
        // 실제로 그렇게 나왔다(2026-10-02 검증 중 발견). 숫자처럼 보이는 쓰레기가 침묵보다 나쁘다.
        result.minVonMisesStrain = result.maxVonMisesStrain = 0.0;
        result.minVonMisesStress = result.maxVonMisesStress = 0.0;
        result.avgVonMisesStrain = result.avgVonMisesStress = 0.0;
    }
}

} // namespace KooRemapper

