// 이월 적용이 넣는 새 파트가 닮은 옛 파트의 접촉을 물려받는 셈(DF-RL3 (e)) — 물려줄 접촉 · 못 옮기는 것 · 덱 편집 · 되읽기 대조
#pragma once

#include "assembly/CarryoverCards.h"
#include "assembly/CarryoverRebind.h"
#include "assembly/CarryoverVelocity.h"
#include "parser/CardCut.h"
#include "parser/CarryoverPlan.h"

#include <array>
#include <functional>
#include <map>
#include <set>
#include <string>
#include <unordered_map>
#include <vector>

namespace KooRemapper {
class Mesh;
namespace newcontacts {

// 왜 이 단위가 있나 (2026-12-22 · 설계 docs/02-design/features/new-part-contacts-1221.design.md · 사용자 결정 12-22).
//
//   CAD 개정에 새로 생긴 파트는 덱의 어느 접촉에도 들지 않은 채 들어가고 그 사실을 아무도 말하지 않았다 — 접촉 없는 파트는 다른 파트를 뚫고
//   지나가는데 솔버는 정상 종료한다. 옵션 `new_part_contacts` 가 정한다.
//     report(기본) — 덱은 지금과 똑같이 쓰고, 물려받을 수 있는 접촉 목록과 「접촉이 하나도 없다」 경고를 낸다.
//     inherit — B(닮은 옛 파트)의 접촉을 N(새 파트)에 물려준다.
//       1 전체 접촉이 N 을 품으면 일반 접촉은 물려주지 않는다(묶음은 4 로)  2 B 가 파트로 걸린 접촉은 카드 묶음을 통째로 베껴 B 자리에 N 을 넣는다
//       3 B 가 든 파트 세트는 주 덱에 있고 접촉만 쓰면 N 을 더하고, 아니면 세트를 주 덱에 베껴 접촉이 새 세트를 가리키게 한다
//       4 묶는 접촉(TIED · SPOTWELD · TIEBREAK)은 N 이 상대에 닿을 때만(먼 상대의 보통 접촉은 베낀다)  5 옮길 수 없는 것은 review
//       6 되읽어 PID · CID · SID 만 다른지 본다  7 새 파트끼리 닿거나 상대가 지워지면 review
//   두 옵션 모두 말하는 것(사용자 결정 12-22 검토 뒤) — N 이 닿았는데 둘을 함께 받는 접촉이 없는 옛 파트 · B 를 담은 다른 카드(초기 속도 · 강체 벽 ·
//   하중 · 감쇠 · 구속 — CarryoverCards.h) 가운데 N 이 빠진 것. 덱은 고치지 않는다.
//   따로 고르는 옵션 `new_part_velocity: inherit` 는 맞닿은 옛 파트(접촉을 나누는지와 상관없이)의 초기 속도를 새 카드로 건다(사용자 결정 12-23 —
//   CarryoverVelocity.h).
//   닿음은 겉면 사이 거리로 재고 셸은 두께의 절반을 뺀다.
//   접촉 · 세트는 정본(`ct_parseContacts` · `ct_parseSets` · `ct_setHas` · `ct_setMembers`)으로, 연결은 레시피 정본(`recipe::build`)으로 읽는다. 고치는 것은
//   주 덱의 줄뿐이다(인클루드 안의 접촉을 고쳐야 하면 review — 설명서 §52.5).

// 새 파트 하나
struct NewPart {
    long long pid = 0, mid = 0;
    bool hasLike = false, likeGone = false, hasDistance = false;   // likeGone — 닮은 옛 파트가 덱에 없거나 이 계획이 지운다
    long long like = 0;
    double distance = 0;
    std::vector<rebind::Face> faces;    // 겉면(셸은 요소 면)
    double meanEdge = 0;                // 서로 다른 요소 모서리 길이의 평균
    bool thinUnknown = false;           // 셸인데 섹션 두께를 모른다(두께 0 으로 쟀다)
    long long nodeLo = 0, nodeHi = 0;   // 덱에 쓰는 절점 번호의 끝 둘(절점 세트가 이 파트를 담나)
    std::vector<int> nodes;             // 덱에 쓰는 절점 번호 전부(오름차순)
};
// 조각에서 겉면과 평균 모서리를 짓는다(shellT — 셸 두께, 모르면 0). 접힌 육면체는 여덟 칸의 면에서 겹친 절점을 하나로 본다. 좌표가 없는 절점을 쓰면
// 겉면을 비운다(닿음을 재지 못한다)
void fragmentSurface(const carryover::FragmentScan& scan, double shellT, std::vector<rebind::Face>& faces, double& meanEdge);

struct Input {
    const std::vector<std::string>* lines = nullptr;      // 덱 줄(인클루드가 있으면 펼친 닫힘)
    const Mesh* mesh = nullptr;                           // 그 줄을 읽은 메시(고치기 전)
    int deckFw = 8;
    std::map<int, std::vector<size_t>> secDefs;           // SECID → Card 1 줄(ModelAssembler::sectionDefinitionLines)
    std::function<bool(size_t)> isMain;                   // 그 줄이 주 덱의 것인가
    std::function<long long(size_t, std::string&)> place; // 1-기반 줄(그 파일 안) · 인클루드면 상대 경로
    std::set<long long> deleted;                          // 이 계획이 지우는 PID
    std::map<long long, std::vector<rebind::Face>> replaced;   // 이 계획이 바꿔 넣는 PID → 새 겉면
    std::set<int> replacedThin;                           // 그 가운데 셸 두께를 모르는 PID(두께 0 으로 쟀다)
    std::unordered_map<int, Vector3D> moved;              // 이 계획이 옮기는 절점 → 새 자리
    std::map<long long, double> shellT;                   // 이 계획이 두께를 바꾸는 셸 PID → 새 두께
    bool inherit = false;
    bool velocity = false;                                // 맞닿은 이웃의 초기 속도를 건다
    std::function<int(int)> newCid;                       // 덱의 CID 와 이 번호보다 큰 새 CID — inherit 에서만 부른다
    std::function<int()> newSid;
};

// 되읽기 대조의 기대 — 주 덱에서 읽은 접촉 · 파트 세트의 카드(키워드 · 데이터 줄을 칸으로 가른 것)
using Cards = std::vector<std::vector<std::string>>;
struct Expect {
    bool active = false;
    std::vector<Cards> contacts;                          // 주 덱의 접촉(차례) — 세트를 바꾼 것은 새 SID 로 · 뒤에 베낀 접촉이 잇는다
    std::vector<Cards> partSets;                          // 주 덱의 *SET_PART*(차례) — 더한 줄까지 · 뒤에 베낀 세트가 잇는다
    struct SetRead { int sid = 0; std::vector<int> ids; std::vector<std::array<int, 3>> ranges; };
    std::vector<SetRead> setReads;                        // partSets 와 같은 차례 — 정본 해석기(`ct_parseSets`)가 산출에서 읽을 SID · 멤버
};

struct Result {
    std::vector<carryover::AddedContacts> rows;           // Input 의 새 파트 차례
    std::vector<bool> noContact;                          // 그 새 파트가 드는 접촉을 찾지 못했다(inherit 이면 물려받은 뒤에)
    std::vector<int> doubt;                               // 그 새 파트가 드는지 모르는 접촉 수(읽지 못한 카드 · 상자 · 풀지 못한 세트)
    std::vector<std::vector<long long>> touching;         // 그 새 파트가 닿았는데 둘을 함께 받는 접촉이 없는 옛 PID
    std::vector<std::set<std::string>> noVelocity;        // 옛 파트를 담는 초기 속도 카드 — 새 파트를 담는 것이 하나도 없을 때만(이웃의 것을 걸었으면 비운다)
    std::vector<carryover::AddedVelocity> velocity;       // 새 파트마다 이웃의 초기 속도를 걸었나(velocity 가 꺼져 있으면 present 가 false)
    std::vector<bool> velocityOpen;                       // 걸 것이 있는지 정하지 못했다 — 사람이 봐야 한다
    std::vector<VelocityGiven> velocityGiven;             // 건 것(velocityBlocks 와 같은 차례)
    std::vector<std::string> velocityBlocks;              // *END 앞에 넣을 블록
    std::map<size_t, std::string> replace;                // 갈음할 줄(lines 의 줄 번호 — 주 덱)
    std::map<size_t, std::vector<std::string>> append;    // 그 줄 뒤에 붙일 줄
    std::vector<std::string> blocks;                      // *END 앞에 넣을 블록(세트 · 접촉)
    Expect expect;
};
Result plan(const Input& in, const std::vector<NewPart>& parts);

// 쓴 주 덱을 되읽어 기대와 견준다 — 다르면 까닭(맞으면 빈 목록)
std::vector<std::string> verify(const std::vector<std::string>& outLines, const Expect& e);

// *PARAMETER 카드의 이름 · 값 글자 짝마다 fn(형 글자 뒤가 이름 · _EXPRESSION 은 줄마다 하나) — ModelAssembler 가 *PART 의 `&이름` 을 풀 때도 쓴다
void eachParam(const std::vector<std::string>& L, const cardcut::Block& b, const std::function<void(const std::string&, const std::string&)>& fn);

}  // namespace newcontacts
}  // namespace KooRemapper
