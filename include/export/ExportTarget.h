// 솔버 내보내기의 대상 하나(Abaqus · ANSYS · Gmsh · OpenRadioss) — 규칙표와 쓰는 쪽을 묶는 틀. 대상을 더할 때는 제 파일과 Targets.cpp 한 줄만 고친다
#pragma once

#include <memory>
#include <ostream>
#include <string>
#include <vector>

#include "export/ExportModel.h"

namespace KooRemapper {
namespace solver_export {

// 쓰는 쪽. op 이 부르는 차례는 plan → (대장 닫기 · strict 판정) → emit 이다.
class Writer {
public:
    virtual ~Writer() = default;
    // 무엇을 어떻게 옮길지 정한다 — 이름 · 번호 · 묶음을 짓고 블록마다 `wrote` · `mark` 를 적는다. 파일에는 쓰지 않는다(strict 면 여기서 멈춘다).
    // 이 대상으로 쓸 수 없으면(옮길 요소가 하나도 없다 …) 까닭을 돌려준다 — 빈 글자면 된다
    virtual std::string plan(Ledger& led) = 0;
    // 정한 대로 쓴다. head 는 파일 머리에 주석으로 넣을 줄(UTF-8 · 줄바꿈 없음 — 근사 · 못 옮김 수가 든다)
    virtual void emit(std::ostream& out, const std::vector<std::string>& head) = 0;
    // 둘째 파일의 글(Target::second 가 있는 대상) — 빈 글자면 짓지 않는다. first 는 첫 파일의 이름이다
    virtual std::string second(const std::string& first, const std::vector<std::string>& head) const { (void)first; (void)head; return std::string(); }
    // 보고 JSON 의 `target_detail` 에 넣을 객체 글(없으면 빈 글자 → null)
    virtual std::string detailJson() const { return std::string(); }
};

struct Target {
    const char* name;       // 설정의 target 값
    const char* label;      // 사람이 읽는 이름
    const char* ext;        // 산출 확장자(".inp")
    const char* checked;    // 이 대상을 무엇으로 확인했나 — 파일 머리와 보고에 그대로 적는다
    RuleTable rules;
    std::unique_ptr<Writer> (*make)(const Model&);
    bool keepsCards = false;                         // 요소 · 절점 카드를 덱의 글자로 남긴다(OpenRadioss) — Mark::mesh 인 말을 붙이지 않는다
    std::vector<Analysis> cannot = {};               // 이 대상이 풀지 못하는 해석 — 그런 덱은 모델만 옮긴다(해석 설정과 끝 시각을 빼고 그렇게 말한다)
    bool meshOnly = false;                           // 메시만 담는 형식(Gmsh) — 재질 · 섹션 · 구속 · 하중 · 접촉은 뜻이 없다(ignored · 사용자 결정 2026-12-22)
    const char* second = "";                         // 둘째 파일의 꼬리(ANSYS 의 하중 파일 `<산출>_loads.inp` — 사용자 결정 2026-12-22)
};
inline constexpr const char* kSecondMark = "! KooRemapper export_solver load file";      // 둘째 파일의 첫 줄 — 하중이 없어진 덱을 다시 낼 때 앞 실행이 남긴 것을 이 줄로 알아보고 지운다
bool modelOnly(const Target& t, const Model& m);     // 덱의 해석이 t.cannot 에 드는가
std::string modelOnlyWhy(const Model& m);            // 그때 보고와 화면에 적는 말(사용자 결정 2026-12-22 의 글) — 종류를 읽지 못한 덱이면 그 칸을 말한다

const Target& abaqusTarget();        // AbaqusTarget.cpp
const Target& ansysTarget();         // AnsysTarget.cpp
const Target& gmshTarget();          // GmshTarget.cpp
const Target& openradiossTarget();   // OpenRadiossTarget.cpp

const std::vector<const Target*>& targets();             // Targets.cpp — 여기 한 줄이 등록이다
const Target* findTarget(const std::string& name);       // 없으면 nullptr

// 이름 짓기 — 대상이 받는 꼴의 이름을 번호로 유일하게 짓는다. `P12_battery_top` 처럼 머리(prefix + 번호) 뒤에 제목에서 영문자 · 숫자만 남긴 글을 붙이고
// maxLen 에서 자른다. 머리가 번호라 빈 제목 · 한글 제목 · 겹친 제목도 유일하다
std::string safeName(const std::string& prefix, int id, const std::string& title, size_t maxLen);

std::string setName(const Set& s, size_t maxLen);        // 세트 이름 — 종류 머리(NSET · PSET · SEG · ESET_SOLID …) + 번호 + 제목

// 요소를 가리키는 세트의 족(절점 · 파트 · 세그먼트 세트면 false)
bool elementSetFamily(Set::Kind k, Family& f);

// 세그먼트가 어느 요소의 어느 면인가 — 면을 이름(요소 · 면 번호)으로 가리키는 대상(Abaqus 표면 …)이 쓴다. 솔리드 · 두께 셸의 면이면 face 는
// `shapeFaces` 의 차례, 셸이면 0 = 양의 쪽(세그먼트 감김이 셸 감김과 같다) · 1 = 음의 쪽. 면이 두 요소 사이에 있으면 바깥 감김이 세그먼트와 같은 요소를 고른다.
// 솔리드와 셸이 겹친 자리는 솔리드를 고르고 shared 를 세운다. 어느 요소의 면도 아니면 elem = -1. reversed 는 솔리드 면의 바깥 감김이 세그먼트와 반대라는 표지다
struct FaceHit { int elem = -1; int face = -1; bool shared = false, reversed = false; };
using Segments = std::vector<std::array<int, 4>>;
std::vector<std::vector<FaceHit>> facesOfSegments(const Model& m, const std::vector<const Segments*>& lists);
std::vector<std::vector<FaceHit>> segmentFaces(const Model& m, const std::vector<size_t>& setIndex);   // 세트마다 세그먼트 차례

// 매뉴얼에 없는 꼴로 적힌 카드의 까닭 머리 — 뜻을 짐작해 옮기지 않고 덱이 틀렸다고 말한다(사용자 결정 2026-12-22)
inline constexpr const char* kDeckFault = "덱 결함 — ";
inline constexpr const char* kNoVariables = "이 판은 이 대상으로 낼 때 변수를 값으로 풀지 않는다";      // 덱의 글자를 남기는 대상(resolveParameters)만 푼다
inline constexpr const char* kAgain = " 를 두 번 정의한다 — 앞 정의를 썼다";   // 번호 하나를 두 번 정의한 카드의 뒤엣것
inline constexpr const char* kLastWins = "뒤에 같은 카드가 또 있다 — 뒤의 것을 썼다(LS-DYNA 가 어느 쪽을 쓰는지는 매뉴얼에 없다)";   // 덱에 하나여야 하는 해석 카드의 앞엣것

// 연속체 요소로는 그 뜻이 옮겨지지 않는 솔리드 섹션(ALE · 오일러 · 음향 · 무요소 · 페리다이나믹스)이면 그 말, 아니면 빈 글자 — 섹션 줄을 못 옮김으로 적는다
std::string otherFormulation(const Section& s);
inline bool cohesiveForm(int elform) { const int k = elform < 0 ? -elform : elform; return k >= 19 && k <= 22; }   // 응집 솔리드의 정식 ±19 · 20 · ±21 · 22(Vol_I *SECTION_SOLID)

// 세트 하나를 옮긴 결과를 대장에 적는다 — 멤버가 다 없으면 못 옮김, 일부면 근사
void ledgerNodes(Ledger& led, const Model& m);                       // *NODE 블록마다 파일에 나가는 절점 수를 적는다 — 메시를 다시 적는 대상이 부른다
void ledgerSet(Ledger& led, const Set& s, size_t missing, size_t total, const std::string& missingWhat = "덱에 없는 멤버");

// 번호 — 대상은 요소 번호를 족과 상관없이 하나로 쓰고 상한이 있다. 덱의 번호를 그대로 쓰되 (1) 상한을 넘는 절점 번호가 하나라도 있으면 절점을 1 부터 다시
// 매기고 (2) 앞 요소와 겹치거나 상한을 넘는 요소는 빈 번호를 새로 준다(차례 — Model::elems 의 차례). 바뀐 블록은 대장에 근사로 적고, 표는 detail 로 낸다
struct Numbering {
    std::vector<int> node;       // Model::nodes 차례 → 대상 번호
    std::vector<int> elem;       // Model::elems 차례 → 대상 번호
    size_t nodesChanged = 0, elemsChanged = 0;
    long long nextElem = 1;      // 더 지을 요소(점 · 면)의 첫 번호
    int nodeOf(const Model& m, int deckId) const;    // 덱 번호 → 대상 번호(정의되지 않았으면 0)
};
Numbering numberFor(const Model& m, int maxNumber, Ledger& led, std::string& why);
std::string renumberJson(const Model& m, const Numbering& n);   // {"nodes": [[덱 첫 번호, 대상 첫 번호, 개수] …], "elements": [[족, 덱 번호, 대상 번호] …]} — 바뀐 것만

std::string sixDigits(double v); // 말에 적는 셈한 값 — 유효숫자 여섯 자리
std::string real(double v);      // 되읽어 같은 값이 되는 가장 짧은 글(20 글자를 넘으면 자릿수를 줄여 20 글자까지)

}  // namespace solver_export
}  // namespace KooRemapper
