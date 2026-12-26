#pragma once

#include "core/Node.h"
#include "core/Element.h"
#include "core/Vector3D.h"
#include <array>
#include <cstdint>
#include <map>
#include <set>
#include <unordered_map>
#include <vector>
#include <string>
#include <utility>
#include <algorithm>

// Knowledge graph (lat.md):
//   @lat: [[modules/core]]

namespace KooRemapper {

/**
 * Material data (linear elastic)
 */
struct MaterialData {
    int id;
    double E;       // Young's modulus
    double nu;      // Poisson's ratio
    double density; // Mass density (optional)
    double sigy;    // Yield stress (MAT_024 SIGY field, 0 = not available)
    std::string name;

    MaterialData() : id(0), E(0), nu(0), density(0), sigy(0) {}
    MaterialData(int id, double E, double nu, double density = 0, const std::string& name = "")
        : id(id), E(E), nu(nu), density(density), sigy(0), name(name) {}
    
    // 등방 후크 식이 서는 값인가 — 음수 푸아송비(오그제틱)도 값이고 0 은 *MAT_ELASTIC 의 PR 기본값이다(Vol_II 2-146). 모르는 값(NaN)은 아니다
    static bool hooke(double E, double nu) { return E > 0 && nu > -1 && nu < 0.5; }
    bool isValid() const { return hooke(E, nu); }
};

/**
 * Part definition
 */
struct Part {
    int id;
    int sectionId;   // Section ID (SECID)
    int materialId;  // Material ID (MID)
    std::string name;

    Part() : id(0), sectionId(0), materialId(0) {}
    Part(int id, const std::string& name = "") : id(id), sectionId(0), materialId(0), name(name) {}
    Part(int id, int secId, int matId, const std::string& name = "") 
        : id(id), sectionId(secId), materialId(matId), name(name) {}
};

/**
 * Mesh statistics structure
 */
struct MeshStats {
    int nodeCount;
    int elementCount;
    Vector3D boundingBoxMin;
    Vector3D boundingBoxMax;
    Vector3D dimensions;        // boundingBoxMax - boundingBoxMin
    Vector3D centroid;          // Center of bounding box

    // Grid dimensions (for structured meshes)
    int dimI, dimJ, dimK;
    bool isStructured;

    MeshStats()
        : nodeCount(0), elementCount(0)
        , dimI(0), dimJ(0), dimK(0)
        , isStructured(false) {}
};

/**
 * Shell section data (from *SECTION_SHELL)
 */
/**
 * 두 bbox 와 고아 절점 수를 **함께** 담는다.
 *
 * 왜 한 구조체인가 (2026-10-10). 이 자리의 결함은 늘 **기준을 뒤섞는 것**이었다 —
 * 현장 보고가 "기기 두께 14.55mm 인데 bbox 가 67.50mm" 로 왔고, 그 67.50 은 하류 도구가
 * `*NODE` **전체**에서 뽑은 값이었다(KooRemapper 는 `calculateBoundingBox()` 에서 고아를
 * 이미 뺀다). 낙하판을 그 bbox 로 놓으면 기기에서 53mm 밖에 생겨 **충돌이 아예 없다.**
 *
 * 기준을 따로 물으면 호출자가 라벨을 틀릴 수 있으므로, **이름에 기준을 박아 함께** 준다.
 */
struct BBoxReport {
    Vector3D usedMin, usedMax;   // 요소가 **쓰는** 절점만 — `calculateBoundingBox()` 와 같은 값
    Vector3D allMin, allMax;     // `*NODE` **전체** (고아 포함)
    size_t orphanNodes = 0;      // 요소가 쓰지 않는 절점 수
    bool hasElements = false;    // 요소가 없으면 두 bbox 가 같다(구분할 것이 없다)
};

struct SectionShellData {
    int id;
    double thickness;
    SectionShellData() : id(0), thickness(0.0) {}
    SectionShellData(int id, double t) : id(id), thickness(t) {}
};

/**
 * Mesh class containing nodes and elements
 */
class Mesh {
public:
    std::map<int, Node> nodes;              // Node ID -> Node
    std::map<int, Element> elements;        // Element ID -> Element
    std::map<int, Part> parts;              // Part ID -> Part
    std::map<int, MaterialData> materials;  // Material ID -> MaterialData
    std::map<int, SectionShellData> shellSections;  // Section ID -> Shell section data
    // Part ID -> *SECTION_SOLID ELFORM. 리더가 고차 카드를 가르고 코너를 제자리에 놓는 데 쓴다.
    // 2026-10-17 전에는 리더가 절점 칸의 앞 8개만 담아 TET10(ELFORM 16) 의 중간절점이 코너 자리로 들어왔다 —
    // 단면 면적이 0.12(참값 0.32)로 조용히 틀려 그림 op 이 이 값으로 **거절**했다. 지금은 코너를 제자리에 놓고
    // 코너 차례를 매뉴얼이 적지 않은 ELFORM(25·26·27·28)과 칸이 모자란 카드만 거절한다(`figure::secondOrderSolidPids`).
    std::map<int, int> partSolidElform;
    std::set<int> partBlankSolidElform;     // *SECTION_SOLID 는 있고 ELFORM 칸이 빈 파트 — 기본값 1 이라 2차 정식으로 세지 않는다(2026-12-26)
    // ★*SECTION_SOLID 가 이 덱에 없는 20 절점 솔리드 파트 가운데 20 절점 사면체(ELFORM 27)인 것(2026-12-26). 카드의 꼴은 20 절점 육면체(ELFORM 23)와 같아
    // 리더가 절점의 자리로 가른다. 예전엔 모두 육면체로 읽어 modelmeta 와 그림 op 이 틀린 부피 · 질량 · 그림을 rc 0 으로 냈다
    std::set<int> cubicTetParts;
    // 그 파트의 20 절점 솔리드가 사면체인가 — 섹션이 말하고, 섹션이 없으면 위 표가 말한다
    bool cubicTetPart(int pid) const {
        const auto it = partSolidElform.find(pid);
        return it != partSolidElform.end() ? it->second == 27 : cubicTetParts.count(pid) > 0;
    }
    // ★Part ID -> 덱의 (절점 수 옵션이 없는) `*ELEMENT_SOLID` 카드가 적은 절점 수 — 2차(10 · 20 · 27 …)일 때만(2026-12-26). 리더가 카드를 가른 그 수다: 섹션의
    // ELFORM 이 정하고, 섹션이 그 파일에 없으면 카드 꼴이 정한다(`SolidCardNodeCounter`). 덱의 요소 줄을 다시 걷는 쪽(카드 걸음 · 쓰기 · 조립기)은 이것으로
    // 줄 수를 센다 — ELFORM 은 op 이 바꾸지만(elform · matswap · disconnect) 원문 요소 줄은 읽은 그대로다. 예전엔 바뀐 ELFORM 으로 세어, 이어진 op 이
    // 둘째 절점 줄을 다음 요소로 읽었다(rc 0 · 없는 파트의 요소 줄이 남은 덱)
    std::map<int, int> partSolidCardNodes;
    int solidCardNodes(int pid) const {
        const auto it = partSolidCardNodes.find(pid);
        return it == partSolidCardNodes.end() ? 0 : it->second;
    }
    // ★2차 솔리드의 **덱 순서 전체 절점**(2026-10-17) — EID → N1..Nn(ELFORM 이 정한 n 칸, 못 읽은 칸은 0).
    // **2차 요소만** 담는다 — `Element` 에 벡터를 두면 1차 덱도 요소마다 24바이트가 는다(실사용 덱은 요소 수백만).
    // `Element::nodeIds` 는 위상 표가 기대하는 **코너 자리**만 담는다 — TET10(ELFORM 16·17)은 `[n1,n2,n3,n4,n4,n4,n4,n4]`
    // · 20·27·64절점 육면체는 앞 8칸 그대로. 절점 **참조**(고아 · 소속 · 쓰기)는 여기를 보고, **기하**는 코너를 본다.
    std::unordered_map<int, std::vector<int>> solidAllNodes;
    // ★2차 셸의 중간절점(2026-12-05 · δ8a N8) — EID → 카드의 N5..N8(덱 칸 그대로 · 빈 칸 0). 그 칸에 양수가 하나라도 있는 셸만 담는다.
    //   `Element::nodeIds` 는 셸 코너 넷(N5-N8 자리는 코너 사본)이라 예전엔 고아 셈 · 파트 절점 · 지도 옮기기가 8 절점 사각 · 6 절점 삼각 셸의
    //   중간절점을 「안 쓰인 절점」 으로 봤다(quad8 덱 info 「Orphan nodes 4 (50 %)」). 참조(`forEachElementNode`)만 여기를 본다 — 기하는 코너다
    std::unordered_map<int, std::array<int, 4>> shellMidNodes;
    // 절점 칸이 모자란 2차 요소 수 — PID → 수. 매뉴얼 Card 2 는 N1..N10 열 칸 한 장이다(노드를 8+2 로 쪼갠 덱은 둘째 줄이
    // 다음 요소의 Card 1 로 읽힌다 — LS-DYNA 도 그렇게 읽는다). 그 파트는 기하를 믿을 수 없다.
    std::map<int, int> partIncompleteSolids;
    // ★두께 셸(`*ELEMENT_TSHELL`)로 읽은 요소 번호(2026-11-08) — 리더는 그 카드를 솔리드와 같은 칸으로 읽어 `elements` 에 육면체로 담는다.
    // 원본 없이 덱을 지어내는 쓰기(`KFileWriter::writeFile` — tetremesh)가 이것을 보고 `*ELEMENT_TSHELL` 로 쓴다(예전엔 `*ELEMENT_SOLID`
    // 로 써서 두께 셸이 솔리드가 됐다). 셸(`*ELEMENT_SHELL`)은 요소 꼴(QUAD4)이 이미 가른다
    std::set<int> thickShellIds;
    // ★절점 차례를 바꾼 요소 가운데 원본 블록을 줄째 베끼는 것(옵션 변형 · 두께 셸 · 2026-12-22) — `winding::flip` 이 채우고, 원본을 따라 쓰는
    // 쓰기(`KFileWriter::writeFileWithSource`)가 그 요소의 절점 칸을 메시의 차례로 바꿔 쓴다
    std::set<int> rewoundIds;
    // ★리더가 같은 번호의 뒤 카드에 덮여 잃은 요소 정의(2026-11-17 · DF-14) — 잃은 정의의 PID → 수. 요소를 한 표(`elements`)에 번호로
    // 담아 솔리드 1 과 셸 1 처럼 족을 건넌 번호(LS-DYNA 는 족마다 따로 받는다)도 뒤 정의만 남는다. 리더(`KFileReader`)만 채운다 —
    // op 이 요소를 바꿔 끼우는 `addElement` 는 잃은 것이 아니다. 덱을 쓰는 `KFileWriter` 가 이것이 비지 않으면 거절하고, 메시를
    // 비우고 새로 짓는 곳(remap 결과 등)은 원본 메시의 것을 옮겨 받는다
    std::map<int, size_t> readerLostElements;
    // 위 표에 든 것 가운데 절점 칸이 모자라 리더가 담지 못한 카드(2026-12-23 — 네 칸만 적은 `*ELEMENT_SOLID` 줄 따위)의 수 · 첫 요소. 예전엔 말없이
    // 버려 그 요소가 산출에서 빠지고, op 이 그 번호를 새 요소에 다시 썼다
    size_t readerShortElements = 0;
    int readerShortFirstEid = 0;
    // 위 수에 든 것 가운데 두 줄(「EID PID」 · 절점 줄)로 적은 `*ELEMENT_TSHELL`(2026-12-23 · 사용자 결정) — 두께 셸은 두 줄 꼴이 없다(LS-DYNA 도 둘째
    // 줄을 다음 카드로 읽는다)
    size_t readerTwoLineTshells = 0;
    // ★리더가 표준 꼴(N3 = N4 · N7 = N8)로 돌려 담은 쐐기 — 요소 번호 → 돌린 칸 수(카드의 k 째 칸 = 담은 (k + 4 − 돌린 칸) % 4 째). 카드의 칸
    // 차례가 요소 좌표계(N1 → N2 · 재질축 AOPT 0)를 정하므로 자식을 짓는 refine 이 `cardNodes` 로 되돌려 읽는다(2026-12-23). 안 돌린 쐐기는 없다
    std::unordered_map<int, int> wedgeTurns;
    // ★옵션 변형 블록에서 읽은 요소(2026-12-04 · D17 사용자 결정 「리더 전체 확장」) — `*ELEMENT_SOLID_ORTHO` · `_DOF` · `_H20` … ·
    // `*ELEMENT_TSHELL_BETA` · `_COMPOSITE` · `*ELEMENT_SHELL_COMPOSITE`(`gridVariantKeyword`). 요소 자체(코너 · 2차 전체 절점 · 두께 셸 표지)는
    // 여느 요소처럼 `elements` 에 든다. 여기는 되쓰기에 드는 것만 — 블록 키워드(정규화 — `variantKeywords` 의 차례), 그 블록의 정수 칸 폭,
    // 절점 카드 **뒤**의 덧카드 원문(ORTHO 의 A · D 줄 · DOF 의 NS 줄 · TSHELL BETA 줄 · COMPOSITE 층 줄). 쓰는 쪽(`KFileWriter`)은 이 요소를
    // 맨 `*ELEMENT_SOLID` 로 쓰지 않고 그 키워드 · 덧카드째 쓴다. **변형 요소만** 담는다(여느 덱은 비었다)
    struct ElementVariant {
        int kw = -1;                      // variantKeywords 의 차례
        int fw = 8;                       // 읽은 블록의 정수 칸 폭(8 · 10 · 20)
        std::vector<std::string> extra;   // 절점 카드 뒤 덧카드 원문(사이 주석은 뺐다)
    };
    std::unordered_map<int, ElementVariant> elementVariants;
    std::vector<std::string> variantKeywords;   // 정규화한 블록 키워드(대문자 · 접미사 뗌)
    int variantKeywordIndex(const std::string& kw) {
        for (size_t i = 0; i < variantKeywords.size(); ++i)
            if (variantKeywords[i] == kw) return static_cast<int>(i);
        variantKeywords.push_back(kw);
        return static_cast<int>(variantKeywords.size()) - 1;
    }
    const ElementVariant* variantOf(int eid) const {
        auto it = elementVariants.find(eid);
        return it == elementVariants.end() ? nullptr : &it->second;
    }
    // ★`_DOF` 옵션 요소의 스칼라 절점(2026-12-04 · 사용자 결정 「_DOF 스칼라 절점 읽기」) — 솔리드 Card 6 의 NS1-NS8 · 셸 Card 5 의 NS1-NS4.
    // 둘 다 **칸 3 부터**다(칸 1 · 2 는 빈칸 — Vol_I 163957-163990 · 162243-162261). 0 이 아닌 번호만, 하나라도 있는 요소만 담는다.
    // 스칼라 절점은 보통 `*NODE_SCALAR` 가 정의하고 좌표가 없다 — 그래서 요소의 절점(`forEachElementNode`)에 넣지 않는다(옮길 수 없다).
    // 이월 적용이 「나눠 쓰는 절점」 을 셀 때 쓴다(보 `_WARPAGE` 의 SN 과 같다). 예전엔 아무도 읽지 않아 `_DOF` 블록이 든 덱은 이월 적용이
    // 통째로 거절했다(opaque_elements)
    std::unordered_map<int, std::vector<int>> elementScalarNodes;
    std::string name_;                      // Mesh name

    // Grid dimensions (for structured meshes)
    int dimI, dimJ, dimK;
    bool gridDimensionsSet;

    // Constructors
    Mesh() : dimI(0), dimJ(0), dimK(0), gridDimensionsSet(false) {}

    // Copy and move
    Mesh(const Mesh& other) = default;
    Mesh& operator=(const Mesh& other) = default;
    Mesh(Mesh&& other) noexcept = default;
    Mesh& operator=(Mesh&& other) noexcept = default;

    // Node operations
    void addNode(const Node& node) {
        // 번호가 오름차순으로 오면(덱의 흔한 꼴) 맨 끝에 바로 — 같은 결과에 트리 탐색 한 번을 던다(B16 · 2026-12-04)
        if (!nodes.empty() && nodes.rbegin()->first < node.id) { nodes.emplace_hint(nodes.end(), node.id, node); return; }
        nodes[node.id] = node;
    }

    // TC/RC 를 함께 받는 갈래. 리더가 이것을 쓴다(구속을 버리지 않기 위해).
    void addNode(int id, double x, double y, double z, int tc, int rc) {
        Node n(id, x, y, z);
        n.tc = tc;
        n.rc = rc;
        addNode(n);
    }

    void addNode(int id, double x, double y, double z) {
        nodes[id] = Node(id, x, y, z);
    }

    Node* getNode(int id) {
        auto it = nodes.find(id);
        return (it != nodes.end()) ? &it->second : nullptr;
    }

    const Node* getNode(int id) const {
        auto it = nodes.find(id);
        return (it != nodes.end()) ? &it->second : nullptr;
    }

    bool hasNode(int id) const {
        return nodes.find(id) != nodes.end();
    }

    // Element operations
    void addElement(const Element& elem) {
        // 오름차순 번호면 맨 끝에 바로(addNode 와 같다 · B16)
        if (!elements.empty() && elements.rbegin()->first < elem.id) { elements.emplace_hint(elements.end(), elem.id, elem); return; }
        elements[elem.id] = elem;
    }

    void addElement(int id, int partId, const std::array<int, 8>& nodeIds) {
        elements[id] = Element(id, partId, nodeIds);
    }

    Element* getElement(int id) {
        auto it = elements.find(id);
        return (it != elements.end()) ? &it->second : nullptr;
    }

    const Element* getElement(int id) const {
        auto it = elements.find(id);
        return (it != elements.end()) ? &it->second : nullptr;
    }

    bool hasElement(int id) const {
        return elements.find(id) != elements.end();
    }

    // Get element by grid index
    Element* getElementByIndex(int i, int j, int k) {
        for (auto& [id, elem] : elements) {
            if (elem.indexAssigned && elem.i == i && elem.j == j && elem.k == k) {
                return &elem;
            }
        }
        return nullptr;
    }

    const Element* getElementByIndex(int i, int j, int k) const {
        for (const auto& [id, elem] : elements) {
            if (elem.indexAssigned && elem.i == i && elem.j == j && elem.k == k) {
                return &elem;
            }
        }
        return nullptr;
    }

    // Count operations
    size_t getNodeCount() const { return nodes.size(); }
    size_t getElementCount() const { return elements.size(); }
    size_t getPartCount() const { return parts.size(); }

    // Max ID queries (std::map is sorted, rbegin gives max key)
    int getMaxNodeId() const {
        return nodes.empty() ? 0 : nodes.rbegin()->first;
    }
    int getMaxElementId() const {
        return elements.empty() ? 0 : elements.rbegin()->first;
    }

    // Accessors for collections
    const std::map<int, Node>& getNodes() const { return nodes; }
    const std::map<int, Element>& getElements() const { return elements; }
    const std::map<int, Part>& getParts() const { return parts; }

    // Name operations
    void setName(const std::string& name) { name_ = name; }
    const std::string& getName() const { return name_; }

    // Part operations
    void addPart(const Part& part) { parts[part.id] = part; }
    void addPart(int id, const std::string& name = "") { parts[id] = Part(id, name); }
    void addPart(int id, int secId, int matId, const std::string& name = "") { 
        parts[id] = Part(id, secId, matId, name); 
    }
    
    // Material operations
    void addMaterial(const MaterialData& mat) { materials[mat.id] = mat; }
    void addMaterial(int id, double E, double nu, double density = 0) { 
        materials[id] = MaterialData(id, E, nu, density); 
    }
    
    const MaterialData* getMaterial(int id) const {
        auto it = materials.find(id);
        return (it != materials.end()) ? &it->second : nullptr;
    }
    
    /**
     * Get material for an element (via part -> material mapping)
     * Returns nullptr if not found
     */
    const MaterialData* getElementMaterial(const Element& elem) const {
        auto partIt = parts.find(elem.partId);
        if (partIt == parts.end()) return nullptr;
        
        auto matIt = materials.find(partIt->second.materialId);
        if (matIt == materials.end()) return nullptr;
        
        return &matIt->second;
    }
    
    size_t getMaterialCount() const { return materials.size(); }
    const std::map<int, MaterialData>& getMaterials() const { return materials; }
    const std::map<int, int>& getPartSolidElform() const { return partSolidElform; }
    const std::map<int, int>& getPartIncompleteSolids() const { return partIncompleteSolids; }
    // 그 요소의 덱 순서 전체 절점 — 2차 솔리드가 아니면 nullptr(그때는 `nodeIds` 가 전부다).
    const std::vector<int>* allNodesOf(int eid) const {
        auto it = solidAllNodes.find(eid);
        return it == solidAllNodes.end() ? nullptr : &it->second;
    }
    // 요소가 **참조하는** 절점마다 `f(nid)` — 2차 솔리드는 중간절점까지, 그 밖은 `nodeIds`(0 은 건너뛴다 · 축퇴는 겹친다).
    template <class F> void forEachElementNode(const Element& e, F&& f) const {
        if (const auto* all = allNodesOf(e.id)) { for (int n : *all) if (n > 0) f(n); return; }
        for (int n : e.nodeIds) if (n > 0) f(n);
        if (!shellMidNodes.empty())   // 2차 셸의 N5-N8(δ8a N8)
            if (auto it = shellMidNodes.find(e.id); it != shellMidNodes.end())
                for (int n : it->second) if (n > 0) f(n);
    }

    // Get bounding box as pair
    std::pair<Vector3D, Vector3D> getBoundingBox() const {
        Vector3D minP, maxP;
        calculateBoundingBox(minP, maxP);
        return {minP, maxP};
    }

    /** 두 bbox 와 고아 수를 **한 번 순회로** 낸다.
     *
     * ⚠ 한 번만 도는 것이 중요하다 — 실사용 덱이 절점 13,366,933개(2.32GB)다. 참조 집합을
     * 두 번 만들면 그만큼 더 든다. `calculateBoundingBox()` 는 그대로 두었다(다른 호출자가
     * 많고 동작이 맞다) — 여기서 그 값을 `usedMin/Max` 로 함께 낸다. */
    BBoxReport bboxReport() const {
        BBoxReport r;
        if (nodes.empty()) return r;

        std::set<int> refNodes;
        for (const auto& [eid, elem] : elements)
            forEachElementNode(elem, [&](int nid) { refNodes.insert(nid); });   // 2차 솔리드는 중간절점까지
        r.hasElements = !refNodes.empty();

        bool firstAll = true, firstUsed = true;
        for (const auto& [id, node] : nodes) {
            const Vector3D& p = node.position;
            if (firstAll) { r.allMin = r.allMax = p; firstAll = false; }
            else {
                r.allMin.x = std::min(r.allMin.x, p.x); r.allMax.x = std::max(r.allMax.x, p.x);
                r.allMin.y = std::min(r.allMin.y, p.y); r.allMax.y = std::max(r.allMax.y, p.y);
                r.allMin.z = std::min(r.allMin.z, p.z); r.allMax.z = std::max(r.allMax.z, p.z);
            }
            if (!r.hasElements) continue;
            if (refNodes.count(id) == 0) { ++r.orphanNodes; continue; }
            if (firstUsed) { r.usedMin = r.usedMax = p; firstUsed = false; }
            else {
                r.usedMin.x = std::min(r.usedMin.x, p.x); r.usedMax.x = std::max(r.usedMax.x, p.x);
                r.usedMin.y = std::min(r.usedMin.y, p.y); r.usedMax.y = std::max(r.usedMax.y, p.y);
                r.usedMin.z = std::min(r.usedMin.z, p.z); r.usedMax.z = std::max(r.usedMax.z, p.z);
            }
        }
        // 요소가 없으면 `calculateBoundingBox()` 가 전체 절점으로 떨어진다 — 그 규약을 따른다.
        if (!r.hasElements) { r.usedMin = r.allMin; r.usedMax = r.allMax; }
        return r;
    }

    // Set grid dimensions
    void setGridDimensions(int i, int j, int k) {
        dimI = i;
        dimJ = j;
        dimK = k;
        gridDimensionsSet = true;
    }

    // Calculate bounding box.
    //
    // When the mesh has elements, only nodes referenced by an element are
    // considered. This prevents far-outside orphan reference nodes (e.g.
    // dummy nodes for *CONSTRAINED_RIGID_BODIES, *BOUNDARY_PRESCRIBED_*,
    // *ELEMENT_MASS) from inflating the bbox — which would distort every
    // parametric ratio downstream in `map` and `shellmap`.
    //
    // For meshes with no elements (node-only meshes used in some unit
    // tests / generators), the bbox falls back to all nodes.
    void calculateBoundingBox(Vector3D& minPoint, Vector3D& maxPoint) const {
        if (nodes.empty()) {
            minPoint = Vector3D(0, 0, 0);
            maxPoint = Vector3D(0, 0, 0);
            return;
        }

        // 요소가 참조하는 절점 ID 를 표시한다. 예전엔 참조 ID 를 전부 `std::set` 에 넣었다 —
        // 절점 169만 개 평판에서 한 번 ~0.7 s(요소마다 8번 넣기 · 절점마다 count).
        // 절점 키 구간 [lo, hi] 가 촘촘하면(구간 ≤ 절점 수 × 64 — 비트 배열이 절점당 8바이트 이하)
        // 그 구간 위의 비트 배열에 표시하고, 아니면 예전 `std::set` 그대로 쓴다. 같은 집합이다 —
        // 구간 밖의 참조는 어느 절점 키와도 같지 않으므로 '참조가 하나라도 있는가'(useRefOnly)에만 든다.
        const long long lo = nodes.begin()->first;
        const long long span = static_cast<long long>(nodes.rbegin()->first) - lo + 1;
        const bool dense = span <= 64LL * static_cast<long long>(nodes.size());
        std::vector<uint64_t> refBits;   // dense — (키 - lo) 번째 비트
        std::set<int> refNodes;          // !dense — 예전 그대로
        if (dense) refBits.assign(static_cast<size_t>((span + 63) / 64), 0);
        bool useRefOnly = false;
        for (const auto& [eid, elem] : elements) {
            for (int i = 0; i < Element::NUM_NODES; ++i) {
                int nid = elem.nodeIds[i];
                if (nid <= 0) continue;
                useRefOnly = true;
                if (!dense) { refNodes.insert(nid); continue; }
                const long long off = nid - lo;
                if (off >= 0 && off < span)
                    refBits[static_cast<size_t>(off >> 6)] |= uint64_t(1) << (off & 63);
            }
        }
        auto isRef = [&](int id) {   // id 는 `nodes` 의 키 — 늘 구간 안이다
            if (!dense) return refNodes.count(id) != 0;
            const long long off = id - lo;
            return ((refBits[static_cast<size_t>(off >> 6)] >> (off & 63)) & 1) != 0;
        };

        bool first = true;
        for (const auto& [id, node] : nodes) {
            if (useRefOnly && !isRef(id)) continue;
            if (first) {
                minPoint = node.position;
                maxPoint = node.position;
                first = false;
            } else {
                minPoint.x = std::min(minPoint.x, node.position.x);
                minPoint.y = std::min(minPoint.y, node.position.y);
                minPoint.z = std::min(minPoint.z, node.position.z);
                maxPoint.x = std::max(maxPoint.x, node.position.x);
                maxPoint.y = std::max(maxPoint.y, node.position.y);
                maxPoint.z = std::max(maxPoint.z, node.position.z);
            }
        }
        // If elements existed but none referenced any node in `nodes`
        // (shouldn't happen for valid meshes but guard anyway), fall back.
        if (first) {
            minPoint = nodes.begin()->second.position;
            maxPoint = minPoint;
        }
    }

    // Get mesh statistics
    MeshStats getStats() const {
        MeshStats stats;
        stats.nodeCount = static_cast<int>(nodes.size());
        stats.elementCount = static_cast<int>(elements.size());

        calculateBoundingBox(stats.boundingBoxMin, stats.boundingBoxMax);
        stats.dimensions = stats.boundingBoxMax - stats.boundingBoxMin;
        stats.centroid = (stats.boundingBoxMin + stats.boundingBoxMax) * 0.5;

        stats.dimI = dimI;
        stats.dimJ = dimJ;
        stats.dimK = dimK;
        stats.isStructured = gridDimensionsSet;

        return stats;
    }

    // Clear all data
    // 원본 메시가 잃은 요소를 이 메시로 옮겨 받는다(DF-14) — 비우고 새로 짓는 메시(remap 결과)가 원본의 덮인 번호를 모른 채
    // 쓰이지 않게. 복사(`=`)로 시작하는 메시는 표가 저절로 따라온다
    void inheritReaderLoss(const Mesh& src) {
        for (const auto& [pid, n] : src.readerLostElements) readerLostElements[pid] += n;
        if (readerShortElements == 0) readerShortFirstEid = src.readerShortFirstEid;
        readerShortElements += src.readerShortElements;
        readerTwoLineTshells += src.readerTwoLineTshells;
    }

    // 리더가 잃은 요소를 말하는 글(DF-14) — 없으면 빈 글. 거절 · 경고가 이 글을 함께 쓴다(덱을 쓰는 KFileWriter · assemble · rebind · 그림)
    std::string readerLossText() const {
        if (readerLostElements.empty()) return "";
        size_t total = 0, shown = 0;
        std::string pids;
        for (const auto& [pid, n] : readerLostElements) {
            total += n;
            if (shown++ < 5) pids += (pids.empty() ? "" : ", ") + std::to_string(pid);
        }
        if (readerLostElements.size() > 5) pids += " 외 " + std::to_string(readerLostElements.size() - 5) + "개";
        std::string text, first;
        if (total > readerShortElements) text = "요소 번호가 겹쳐 리더가 앞 정의 " + std::to_string(total - readerShortElements) + "개를 잃었다";
        if (readerShortElements > 0) {
            text += (text.empty() ? "" : " · ") + ("절점 칸이 모자란 요소 카드 " + std::to_string(readerShortElements) + "개를 리더가 담지 못했다") + twoLineTshellText();
            first = "모자란 카드의 첫 요소 " + std::to_string(readerShortFirstEid) + " · ";
        }
        return text + "(" + first + "잃은 요소의 PID " + pids + ")";
    }
    // 두 줄로 적은 두께 셸의 수 — 위 글과 info · modelmeta 의 경고가 나눠 쓴다(없으면 빈 글)
    std::string twoLineTshellText() const {
        return readerTwoLineTshells == 0 ? "" : " — 그 가운데 *ELEMENT_TSHELL 을 두 줄(「EID PID」 와 절점 줄)로 적은 것 " + std::to_string(readerTwoLineTshells) + "개";
    }
    // 그 잃음을 푸는 법 — 위 글 뒤에 붙인다
    std::string readerLossAdvice() const {
        size_t total = 0;
        for (const auto& kv : readerLostElements) total += kv.second;
        std::string s;
        if (total > readerShortElements)
            s = "솔리드 · 셸처럼 족을 건넌 겹침은 LS-DYNA 는 받지만 이 도구는 한 표로 읽는다 — 겹친 번호를 옮긴 덱으로 다시 돌린다(info 가 겹친 블록을 짚는다)";
        if (readerShortElements > readerTwoLineTshells) s += std::string(s.empty() ? "" : " · ") + "모자란 카드는 절점 칸을 다 채운 덱으로 다시 돌린다";
        if (readerTwoLineTshells > 0)
            s += std::string(s.empty() ? "" : " · ") + "두께 셸은 두 줄 꼴이 없다(LS-DYNA 도 둘째 줄을 다음 카드로 읽는다) — 한 줄(EID PID N1 … N8)로 적은 덱으로 다시 돌린다";
        return s;
    }

    // 요소의 절점을 카드의 칸 차례로 — 리더가 돌려 담은 쐐기(`wedgeTurns`)만 되돌린다
    std::array<int, 8> cardNodes(const Element& e) const {
        const auto it = e.type == ElementType::PENTA6 ? wedgeTurns.find(e.id) : wedgeTurns.end();
        if (it == wedgeTurns.end()) return e.nodeIds;
        std::array<int, 8> n{};
        for (size_t k = 0; k < 4; ++k) {
            const size_t q = (k + 4 - static_cast<size_t>(it->second)) % 4;
            n[k] = e.nodeIds[q];
            n[k + 4] = e.nodeIds[q + 4];
        }
        return n;
    }

    // 옵션 변형 표지(`elementVariants`)를 같은 번호의 요소에 옮겨 받는다 — 요소를 옮겨 담아 새로 지은 메시(remap 결과 · 펼친 메시)가
    // 쓰기에서 그 요소를 맨 `*ELEMENT_SOLID` 로 쓰지 않게(D17 · 2026-12-04). 이 메시에 없는 번호는 받지 않는다
    void inheritVariants(const Mesh& src) {
        for (const auto& [eid, v] : src.elementVariants) {
            if (!elements.count(eid) || v.kw < 0 || static_cast<size_t>(v.kw) >= src.variantKeywords.size()) continue;
            ElementVariant c = v;
            c.kw = variantKeywordIndex(src.variantKeywords[static_cast<size_t>(v.kw)]);
            elementVariants[eid] = std::move(c);
        }
    }

    void clear() {
        nodes.clear();
        elements.clear();
        parts.clear();
        materials.clear();
        partSolidElform.clear();
        partBlankSolidElform.clear();
        cubicTetParts.clear();
        partSolidCardNodes.clear();
        solidAllNodes.clear();
        shellMidNodes.clear();
        partIncompleteSolids.clear();
        thickShellIds.clear();
        rewoundIds.clear();
        readerLostElements.clear();
        readerShortElements = 0;
        readerShortFirstEid = 0;
        readerTwoLineTshells = 0;
        wedgeTurns.clear();
        elementVariants.clear();
        elementScalarNodes.clear();
        variantKeywords.clear();
        name_.clear();
        dimI = dimJ = dimK = 0;
        gridDimensionsSet = false;
    }

    // Get all nodes of an element as vector
    std::vector<const Node*> getElementNodes(const Element& elem) const {
        std::vector<const Node*> result;
        result.reserve(Element::NUM_NODES);
        for (int i = 0; i < Element::NUM_NODES; ++i) {
            const Node* node = getNode(elem.nodeIds[i]);
            if (node) {
                result.push_back(node);
            }
        }
        return result;
    }

    // Calculate element centroid
    Vector3D getElementCentroid(const Element& elem) const {
        Vector3D centroid(0, 0, 0);
        int count = 0;
        for (int i = 0; i < Element::NUM_NODES; ++i) {
            const Node* node = getNode(elem.nodeIds[i]);
            if (node) {
                centroid += node->position;
                ++count;
            }
        }
        if (count > 0) {
            centroid /= static_cast<double>(count);
        }
        return centroid;
    }

    // Validate mesh integrity
    bool validate(std::string& errorMessage) const {
        // Check that all element nodes exist
        for (const auto& [elemId, elem] : elements) {
            for (int i = 0; i < Element::NUM_NODES; ++i) {
                if (!hasNode(elem.nodeIds[i])) {
                    errorMessage = "Element " + std::to_string(elemId) +
                                 " references non-existent node " +
                                 std::to_string(elem.nodeIds[i]);
                    return false;
                }
            }
        }
        return true;
    }
};

} // namespace KooRemapper
