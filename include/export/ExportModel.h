// 솔버 내보내기의 가운데 모델 — 덱 하나(인클루드를 펼친)를 절점 · 요소 · 파트 · 섹션 · 세트와 키워드 블록 표로 담는다. 대상마다 쓰는 쪽은 이것만 읽는다
#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <map>
#include <set>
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
// Abaqus · ANSYS 가 요소를 내고 재질 · 단면을 거는 족 — 이산 · 안전띠는 옮기지 않고, 질량 · 플롯은 파트의 재질을 쓰지 않는다
inline bool carriesMaterial(Family f) { return f == Family::Solid || f == Family::TShell || f == Family::Shell || f == Family::Beam; }

struct Node {
    int id = 0;
    int block = -1;         // 이 절점을 정의한 *NODE 블록(같은 번호를 두 번 적었으면 뒤의 것)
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

// 파트의 갈래(사용자 결정 2026-12-22 — ExportMaterials.h 의 classifyParts 가 정한다)
//   Glass 페리다이나믹스(*SECTION_SOLID_PERI · ELFORM 48 · *MAT_ELASTIC_PERI) — 같은 자리 절점을 합쳐 이어진 메시로 낸다
//   Flow  재질이 메시를 지나 흐르는 파트(ALE · 오일러 — 폭약 · 공기 · 물) — 메시만 남긴다(재질 없는 파트에서 멈추는 대상은 파트째 뺀다)
enum class PartKind : uint8_t { Plain, Glass, Flow };
const char* partKindName(PartKind k);          // plain · glass · flow — 보고의 parts[].kind

struct Ply { int mid = 0; double thickness = 0, angle = 0; };

// 덱이 시키는 해석의 종류 — 대상이 풀지 못하는 종류면 모델만 옮긴다(사용자 결정 2026-12-22 — Target::solves)
//   None 푸는 덱이 아니다(*CONTROL_TERMINATION 이 없거나 끝 시각이 0) · Static · Dynamic 암시 · Mixed 명시와 암시를 오간다(IMFLAG 를 읽지 못한 덱도)
enum class Analysis : uint8_t { None, Explicit, Static, Dynamic, Eigen, Thermal, Mixed };
const char* analysisName(Analysis a);          // 보고와 파일 머리의 낱말

struct Part {
    int id = 0;
    std::string title;      // 덱 바이트 그대로(UTF-8 이 아닐 수 있다)
    int secid = 0, mid = 0, eosid = 0, hgid = 0, tmid = 0;
    int block = -1;         // *PART 블록(-1 = 카드 없이 요소만 가리킨다)
    bool composite = false; // *PART_COMPOSITE — 층이 두께와 재질을 정한다
    double compositeThickness = 0;
    int elform = 0;         // *PART_COMPOSITE 의 ELFORM(그 밖의 파트는 섹션을 본다)
    std::vector<Ply> plies; // *PART_COMPOSITE 의 층(아래부터)
    PartKind kind = PartKind::Plain;
    size_t joinedNodes = 0;     // 유리 — 같은 자리라 합쳐 없앤 절점 수
    double joinTolerance = 0;   // 유리 — 같은 자리로 본 거리
};

// 재질 카드 하나(*MAT_ADD_ · *MAT_THERMAL_ 밖). ro · e · pr 은 대상이 이 재질을 받지 못할 때 대신 넣는 탄성 재질의 값이다(ExportMaterials.h)
struct Material {
    int id = 0;
    std::string name;       // *MAT_PIECEWISE_LINEAR_PLASTICITY — 숫자 이름(*MAT_024)은 이름으로 바꾸고 _TITLE 을 뗐다
    std::string title;      // 덱 바이트 그대로
    int block = -1;
    double ro = 0, e = 0, pr = 0;
    std::string noElastic;  // 빈 글자가 아니면 그 값을 읽지 못한 까닭 — 이 재질은 탄성으로 대신할 수 없다
    std::string how;        // 그 값을 셈한 말(시험 곡선으로 준 고무 · 폼) — 카드에서 그대로 읽었으면 빈 글자
    std::string caution;    // 그 값이 탄성의 값으로 무엇인지 따로 알릴 말(허니컴의 E 는 다 눌린 뒤의 것이다)
};

struct Section {
    int id = 0;
    std::string keyword;    // *SECTION_SHELL(대문자 · _TITLE 뗌)
    int elform = 0;
    std::array<double, 4> t{{0, 0, 0, 0}};   // 셸 T1 ~ T4 · 보 TS1 TS2 TT1 TT2(ELFORM 1 류)
    double nloc = 0;        // 셸 기준면(NLOC — 1 위 · 0 가운데 · -1 아래)
    int nip = 0;
    int block = -1;
    size_t card1 = 0;       // 첫 카드의 줄(Deck::lines)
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
    std::vector<int> includedBy;               // files 차례 — 그 파일을 끌어온 파일(주 덱은 -1)
    bool parametersLeft = false;               // resolveParameters 뒤 — 값으로 적지 못한 &변수가 남았다(*PARAMETER 카드가 아직 쓰인다)
    std::map<size_t, std::set<std::string>> undefined;   // resolveParameters 뒤 — 줄 → 그 줄이 쓰는, 정의가 어디에도 없는 변수(보고에 적을 글). 줄의 글자는 그대로다
    std::set<size_t> idLines;                  // resolveParameters · findIdLines 뒤 — 벌마다 ID 줄이 오는 `_ID` 카드의 ID 줄(제목이 &이름이나 수 하나뿐이어도)
    bool sealed = false;                       // 암호문(PGP)을 뺀 덱이다 — 없는 정의가 그 안에 있을 수 있다
    bool scattered = false;                    // 정의를 여러 파일에서 모아 차례와 파일을 잃은 덱이다 — 정의가 모두 같은 값인 이름만 풀고 *PARAMETER_LOCAL 의 이름은 풀지 않는다
    bool counting = false;                     // 번호를 세려고 푼다 — 정수인 실수 값(<1.*3>)도 정수 글로 적는다(번호 칸의 훑기는 숫자만 읽는다)
    std::string title;                         // *TITLE 줄
    Analysis analysis = Analysis::None;
    std::string analysisUnread;                // 해석 종류를 정하는 칸인데 읽지 못한 것(「IMFLAG &imf」) — 비어 있지 않으면 analysis 는 Mixed 다
};

// *NODE 의 TC · RC 칸 — 구속한 병진 · 회전(1 x · 2 y · 3 z · 4 xy · 5 yz · 6 zx · 7 모두)
struct NodeFix { int node = 0, tc = 0, rc = 0, block = -1; };

// 요소 카드가 덱의 어디에 있나 — 덱의 글자를 고치거나 카드째 뺄 때 쓴다. 절점 칸은 카드의 nodeFirst 째 자료 줄부터 nodeLines 줄, 첫 줄은 skip 칸부터 count 칸(0 = 끝까지)
struct CardAt {
    int line = -1;                                                         // Deck::lines 의 첫 줄(-1 = 모른다)
    uint8_t lines = 1, nodeFirst = 0, nodeLines = 1, skip = 0, count = 0;  // lines 는 주석을 뺀 자료 줄 수
    uint8_t width = 8;                                                     // 정수 칸 폭
};

struct Model {
    Deck deck;
    std::vector<Node> nodes;                   // 번호 오름차순
    std::vector<int> nodeSlot;                 // (번호 - 첫 번호) → nodes 차례(-1 없음) — 번호가 촘촘할 때만 채운다(아니면 비었다)
    std::vector<Elem> elems;                   // 격자 요소(솔리드 · 두께 셸 · 셸)는 덱 차례, 그 뒤 보 · 이산 · 질량 …
    std::vector<int> conn;                     // 가운데 모델의 절점 차례
    std::map<int, Part> parts;                 // *PART 가 없는 파트(요소만 가리킨다)도 든다
    std::map<int, Section> sections;
    std::map<size_t, int> sectionCards;        // 섹션 카드의 첫 줄(Deck::lines) → SECID — 두 번 정의한 번호의 뒤엣것까지
    std::map<int, Material> materials;
    std::vector<Set> sets;                     // 덱 차례
    std::map<size_t, std::string> badSets;     // 번호 칸에 번호가 아닌 글이 있어 멤버를 모르는 세트의 블록 → 까닭
    std::vector<NodeFix> nodeFix;              // TC · RC 가 0 이 아닌 절점
    std::vector<CardAt> cards;                 // elems 차례
    std::unordered_map<int, int> joined;       // 유리 파트에서 합쳐 없앤 절점 → 남은 절점. nodes · conn · sets 와 덱의 요소 · 세트 줄(deck.lines)에는 이미 걸었다 — *NODE 줄만 그대로다
    std::map<int, size_t> joinedLeft;          // 덱의 글자에서 없앤 절점을 가리키는 칸을 고치지 못한 블록 → 칸 수(그 절점은 joinedKept 에 있다)
    std::set<int> joinedKept;                  // 그래서 *NODE 줄을 남겨 두어야 하는 절점
    std::unordered_map<uint32_t, std::array<double, 4>> shellThickness;   // elems 차례 → 요소 카드의 절점 두께(섹션 두께를 덮는다)
    std::unordered_map<uint32_t, double> mass;                            // elems 차례 → 질량 요소의 질량
    std::unordered_map<uint32_t, int> beamNode3;                          // elems 차례 → 보의 방향 절점 N3
    std::map<size_t, std::string> reread;      // Deck::lines 의 줄 → 대신 읽은 글(TC · RC 가 수가 아닌 절점은 그 칸을 뺀 글). 빈 글이면 이 모델에 없는 줄(못 읽은 절점 · 내지 못하는 요소의 카드) — 덱의 글자를 남기는 대상은 그 줄을 뺀다
    std::map<int, size_t> lostCards;           // 블록 → 그렇게 빠진 요소 카드 수
    std::vector<Mark> marks;                   // 읽는 쪽이 알아낸 근사 · 누락 — 대장이 처음에 옮겨 받는다
    std::vector<std::string> warnings;         // 덱 자체의 탈(옛 차례 10 절점 사면체 · 부피가 음수인 요소) — 그대로 옮기므로 분류에는 들지 않고, 어느 대상이든 같은 말을 콘솔과 보고에 적는다

    const int* nodesOf(const Elem& e) const { return conn.data() + e.first; }
    const Node* node(int id) const;                                       // 없으면 nullptr
    void indexNodes();                                                    // nodes 를 채우거나 바꾼 뒤 nodeSlot 을 다시 짓는다
    // 셸 하나의 두께 — 요소 카드 → 섹션 T1 ~ T4 → *PART_COMPOSITE 합. 못 정하면 false
    bool shellThicknessOf(uint32_t elemIndex, std::array<double, 4>& t) const;
};

double signedVolume(const Model& m, const Elem& e);      // 부피 요소의 부피 — 절점 차례가 뒤집혔으면 음수
bool meshDeck(const Model& m);                           // 메시뿐인 덱(파트 · 섹션 · 재질 카드가 하나도 없다)인가

// 덱을 읽어 가운데 모델을 짓는다. 읽을 수 없으면(못 찾은 인클루드 · *INCLUDE_TRANSFORM · 절점/요소 줄의 변수 참조 …) false 와 까닭
// resolve 면 &변수를 먼저 값으로 적는다(resolveParameters) — 덱의 글자를 남기는 대상의 것이다
bool buildModel(const std::string& deckPath, Model& out, std::string& why, bool resolve = false);

// 펼친 덱의 카드에 적힌 &변수 · -&변수 · <식> 을 그 값으로 바꾼다(DeckParameters.cpp). 풀지 못한 것은 글자를 그대로 두고 marks 에 말한다. 정의가 어디에도 없는
// 변수는 deck.undefined 에 적는다 — 그 카드를 어떻게 할지는 쓰는 쪽이 정한다
void resolveParameters(Deck& deck, std::vector<Mark>& marks);
void findIdLines(Deck& deck, std::vector<Mark>& marks);              // 변수를 값으로 적지 않는 대상 — deck.idLines 만 채운다
const char* meshCells(const std::string& keyword);                   // 칸 폭이 고르지 않은 절점 · 요소 카드의 칸 차례(i 정수 · r 실수). 표에 없으면 nullptr
std::string joined(const std::set<std::string>& names);              // 「&a · &b」
std::string undefinedWhy(const std::set<std::string>& names);        // 「변수 &a · &b 의 정의가 덱과 끌어온 파일에 없다」

// 덱에 적힌 그대로 읽는다(표로 내는 쪽 — meshtables). 다른 점 셋: 요소의 절점은 카드의 칸 차례 그대로이고(축퇴도 접지 않는다 · 0 은 빈 칸 · 수는
// shapeNodes 와 다를 수 있다) shape 만 접은 꼴을 말한다 · 접지 못한 꼴(Other)과 정의되지 않은 절점을 쓰는 요소도 남긴다 · 유리의 같은 자리 절점을 합치지 않는다
bool readAsWritten(const std::string& deckPath, Model& out, std::string& why);

}  // namespace solver_export
}  // namespace KooRemapper
