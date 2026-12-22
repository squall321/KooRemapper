// 솔버 내보내기의 가운데 모델 — 덱 하나(인클루드를 펼친)를 절점 · 요소 · 파트 · 섹션 · 세트와 키워드 블록 표로 담는다. 대상마다 쓰는 쪽은 이것만 읽는다
#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <map>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

#include "export/ExportLedger.h"

namespace KooRemapper {
namespace solver_export {

// 요소 꼴과 **가운데 모델의 절점 차례**(대상의 차례가 아니다 — 쓰는 쪽이 제 문서의 차례로 바꾼다). 코너 먼저, 그 뒤 중간절점이
// `midEdges(shape)` 의 변 차례(덱의 차례 — topo::midEdgesOf)로 온다. 부피 요소는 앞 면(코너 0 · 1 · 2(· 3))을 위 면 쪽에서 볼 때 반시계다(부피 양수 — 덱이 뒤집힌 요소면 음수).
//   Hex8 0-3 바닥 · 4-7 위(4 가 0 위)  Wedge6 0-2 바닥 · 3-5 위(3 이 0 위)  Pyr5 0-3 바닥 · 4 꼭지  Tet4 0-2 바닥 · 3 꼭지
// 축퇴 육면체(덱에서 절점을 겹쳐 쓴 쐐기 · 피라미드 · 사면체)는 이미 제 꼴로 접었다. 접지 못한 꼴은 Other — 코너 여덟 칸 그대로(겹친 채)다.
enum class Shape : uint8_t { Point1, Line2, Tri3, Tri6, Quad4, Quad8, Tet4, Tet10, Pyr5, Wedge6, Hex8, Hex20, Other };
const char* shapeName(Shape s);
int shapeCorners(Shape s);                                        // 코너 수
int shapeNodes(Shape s);                                          // 전체 절점 수(Other 는 요소마다 다르다 — 0)
const std::vector<std::pair<int, int>>& midEdges(Shape s);        // 중간절점 k(= 코너 수 + k)가 놓이는 변(코너 차례 둘)
// 대상의 중간절점이 놓이는 변의 표(대상의 차례) → 대상의 k 째 절점이 가운데 모델의 몇 째인가. 코너는 두 쪽이 같다
std::vector<int> nodeOrder(Shape s, const std::vector<std::pair<int, int>>& targetEdges);
// 10 절점 사면체를 1-2 · 2-3 · 3-1 · 1-4 · 2-4 · 3-4 차례로 적는 대상(Abaqus C3D10 · ANSYS SOLID187)의 절점 차례. 덱은 8 = 2-4 · 9 = 3-4 · 10 = 1-4 다
const std::vector<int>& tet10BaseThenApex();
// 부피 요소의 면마다 코너 차례(바깥에서 볼 때 반시계). 셸 · 선 · 점은 빈 목록
const std::vector<std::vector<int>>& shapeFaces(Shape s);

// LS-DYNA 요소 족 — 같은 요소 번호를 족마다 따로 쓸 수 있다
enum class Family : uint8_t { Solid, TShell, Shell, Beam, Discrete, Mass, Seatbelt, Plotel };
const char* familyName(Family f);

struct Node {
    int id = 0;
    double x = 0, y = 0, z = 0;
};

struct Elem {
    int id = 0;             // 덱의 요소 번호(족 안에서 유일 — 족을 건너면 겹칠 수 있다)
    int pid = 0;            // 0 = 파트가 없다(질량 · 플롯)
    uint32_t first = 0;     // Model::conn 의 시작
    uint8_t n = 0;          // 절점 수
    Shape shape = Shape::Other;
    Family family = Family::Solid;
    int block = -1;         // Deck::blocks 의 차례
};

struct Part {
    int id = 0;
    std::string title;      // 덱 바이트 그대로(UTF-8 이 아닐 수 있다)
    int secid = 0, mid = 0, eosid = 0, hgid = 0, tmid = 0;
    int block = -1;         // *PART 블록(-1 = 카드 없이 요소만 가리킨다)
    bool composite = false; // *PART_COMPOSITE — 층이 두께와 재질을 정한다
    double compositeThickness = 0;
    int elform = 0;         // *PART_COMPOSITE 의 ELFORM(그 밖의 파트는 섹션을 본다)
};

struct Section {
    int id = 0;
    std::string keyword;    // *SECTION_SHELL(대문자 · _TITLE 뗌)
    int elform = 0;
    std::array<double, 4> t{{0, 0, 0, 0}};   // 셸 T1 ~ T4 · 보 TS1 TS2 TT1 TT2(ELFORM 1 류)
    double nloc = 0;        // 셸 기준면(NLOC — 1 위 · 0 가운데 · -1 아래)
    int nip = 0;
    int block = -1;
};

struct Set {
    enum class Kind : uint8_t { Node, Part, Segment, Solid, Shell, Beam, TShell, Discrete, Other };
    Kind kind = Kind::Other;
    int id = 0;
    std::string title;      // 덱 바이트 그대로
    bool resolved = false;  // false 면 멤버를 확정하지 못했다(why) — 쓰지 않는다
    std::string why;
    std::vector<int> ids;                       // 오름차순 · 중복 없음(절점 · 파트 · 요소 번호 — 덱에 없는 번호가 있을 수 있다)
    std::vector<std::array<int, 4>> segments;   // 삼각은 넷째 = 셋째
    std::vector<int> blocks;                    // 이 세트를 정의한 블록(_COLLECT 는 여럿)
};

struct Deck {
    std::string path;                          // 주 덱
    std::vector<std::string> files;            // 0 = 주 덱, 그 뒤 인클루드(읽는 차례)
    std::vector<std::string> lines;            // 펼친 줄(첫 *END 앞까지 · CR 없음)
    std::vector<std::pair<int, int>> origin;   // 줄마다 (files 차례, 그 파일의 줄 1-기반)
    std::vector<Block> blocks;                 // 키워드 블록 — 덱 차례. *INCLUDE 이름은 줄 없이 뒤에 붙는다
    int fieldWidth = 8;                        // *KEYWORD 가 정한 정수 칸 폭(8 · 10 · 20)
    size_t afterEndBlocks = 0;                 // 첫 *END 뒤의 키워드 수(LS-DYNA 가 읽지 않는다 — 내보내지 않는다)
    std::string title;                         // *TITLE 줄
};

struct Model {
    Deck deck;
    std::vector<Node> nodes;                   // 번호 오름차순
    std::vector<int> nodeSlot;                 // (번호 - 첫 번호) → nodes 차례(-1 없음) — 번호가 촘촘할 때만 채운다(아니면 비었다)
    std::vector<Elem> elems;                   // 격자 요소(솔리드 · 두께 셸 · 셸)는 덱 차례, 그 뒤 보 · 이산 · 질량 …
    std::vector<int> conn;                     // 가운데 모델의 절점 차례
    std::map<int, Part> parts;                 // *PART 가 없는 파트(요소만 가리킨다)도 든다
    std::map<int, Section> sections;
    std::vector<Set> sets;                     // 덱 차례
    std::unordered_map<uint32_t, std::array<double, 4>> shellThickness;   // elems 차례 → 요소 카드의 절점 두께(섹션 두께를 덮는다)
    std::unordered_map<uint32_t, double> mass;                            // elems 차례 → 질량 요소의 질량
    std::unordered_map<uint32_t, int> beamNode3;                          // elems 차례 → 보의 방향 절점 N3
    std::vector<Mark> marks;                   // 읽는 쪽이 알아낸 근사 · 누락 — 대장이 처음에 옮겨 받는다

    const int* nodesOf(const Elem& e) const { return conn.data() + e.first; }
    const Node* node(int id) const;                                       // 없으면 nullptr
    // 셸 하나의 두께 — 요소 카드 → 섹션 T1 ~ T4 → *PART_COMPOSITE 합. 못 정하면 false
    bool shellThicknessOf(uint32_t elemIndex, std::array<double, 4>& t) const;
};

// 덱을 읽어 가운데 모델을 짓는다. 읽을 수 없으면(못 찾은 인클루드 · *INCLUDE_TRANSFORM · 절점/요소 줄의 변수 참조 …) false 와 까닭
bool buildModel(const std::string& deckPath, Model& out, std::string& why);

}  // namespace solver_export
}  // namespace KooRemapper
