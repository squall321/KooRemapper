// 덱이 가리키는 세트 ID 가 실제로 정의돼 있나 — 없으면 LS-DYNA 가 키워드 단계에서 즉사한다
#pragma once

#include <set>
#include <string>
#include <vector>

namespace KooRemapper {

class CaseScope;   // parser/CaseScope.h — 케이스(*CASE)마다 읽히는 카드

// 한 건의 미정의 참조.
struct DanglingRef {
    int line = 0;             // 1-기반 줄 번호
    std::string keyword;      // 그 참조가 있던 카드
    std::string what;         // "세트" 등 무엇을 가리키나
    int id = 0;               // 가리킨 ID
};

// 참조가 아니라 **카드 자체가 망가진** 것 — LS-DYNA 가 읽을 수 없거나 우리와 다르게 읽는다.
// 이 리포가 실제로 만들어 낸 손상들이다: `contact modify` 가 `_ID` 덱에서 줄을 한 칸 밀어
// 마찰계수를 SSID 칸에 덮어썼고, 선택 카드를 다시 쓰면서 필수 Card 3 를 지웠다(P1-4 가 그
// 쓰기를 고쳤다). 이 검사는 **이미 그렇게 망가진 덱을 알아보는** 쪽이다.
struct DamagedCard {
    int line = 0;             // 1-기반 줄 번호
    std::string keyword;      // 그 카드의 키워드
    std::string what;         // 사람이 읽을 한 문장
};

struct ReferenceReport {
    std::vector<DanglingRef> dangling;
    std::vector<DamagedCard> damaged;
    // **단정하지 않는** 손상 의심 — 표기로만 알아보는 것이라 사람이 일부러 그렇게 썼을 수 있다.
    // `damaged` 와 달리 rc·`--strict` 와 무관하고, `info` 는 플랫폼 정규식이 미정의 참조로 집어 가지 않는
    // 꼴로 적는다.
    std::vector<DamagedCard> suspect;
    // ⚠ `*INCLUDE` 가 있으면 세트가 그 안에 정의됐을 수 있다. 그때는 "0건" 이라고 **말하면 안 된다**.
    bool hasUnreadIncludes = false;
    std::vector<std::string> includeNames;
    // 칸 뜻을 확신하지 못해 검사하지 않은 카드들 — 감추지 않고 세어 둔다.
    int notChecked = 0;
    // 접촉의 파트 면(SSTYP · MSTYP 3)과 덱이 정의한 파트 — 세트 쪽 검사는 파트 표를, 요소 쪽 검사는 접촉을 안 보므로 부르는 쪽(`info`)이 견준다(2026-12-25)
    std::vector<DanglingRef> partFaces;   // what — slave · master
    std::set<int> definedParts;           // 번호를 매개변수로 적은 *PART 가 있으면 비운다(다 알지 못한다)
};

// 덱 원문에서 세트 ID 참조의 무결성을 본다.
//
// ⚠ 왜 필요한가 — 기존 스캐너(`scanDeadReferences`)는 **"이번 op 이 지웠나"** 만 보는 델타 검사다.
// "애초에 정의돼 있나" 는 아무도 안 본다. 실측: 없는 세트를 가리키는 카드를 5종 심은 덱이
// `info` 에서 `[OK] Mesh is valid` · rc=0 으로 통과했다. LS-DYNA 는 그 덱에서 Error 10144 로
// 키워드 단계에서 즉사한다 — 해석 시간을 쓰기도 전에.
//
// 강건성 원칙(오탐이 한 번 나면 아무도 이 보고를 안 믿는다):
//   · **칸 뜻이 확실한 카드만** 본다. 애매하면 검사하지 않고 `notChecked` 로 센다.
//   · `*PARAMETER` 참조(`&name`)가 있는 줄은 건너뛴다 — 값이 기호다.
//   · ID 0 은 "없음/전체" 의 관례라 절대 dangling 이 아니다.
//   · `*INCLUDE` 가 있으면 0건을 단정하지 않는다.
// scope — 케이스(*CASE)마다 읽히는 카드. 서로 다른 케이스에서만 읽히는 두 정의는 겹침이 아니다. 주지 않으면 lines 에서 만든다
ReferenceReport checkSetReferences(const std::vector<std::string>& lines, const CaseScope* scope = nullptr);

// ★요소 번호 참조가 정의돼 있나(2026-12-12 · δ8b · 사용자 결정 K5-i (나)) — 번호 참조 정본(`parser/IdRefs`)의 요소 축(`*SET_SOLID`·`_SHELL`·
//   `_BEAM`·`_TSHELL` 멤버 · `*DATABASE_HISTORY_SOLID`·`_SHELL`·`_BEAM`·`_TSHELL` · `*INITIAL_STRESS_SOLID`·`_SHELL` · 요소 죽임
//   `*DEFINE_ELEMENT_DEATH_*`)이 그 족에 정의가 없는 요소를 가리키면 dangling(「요소」 · 한 줄에 여럿이면 한 건 「요소 N개 — 첫째」 — 절점과 같다).
//   LS-DYNA 는 요소 번호를 족마다 따로 받으므로 정의도 족마다 모은다 — 솔리드 · 셸 · 두께 셸은 격자 걸음(`forEachElementCard`), 보 족은
//   `forEachNonGridElementCard`(보 · 이산 · 안전띠 · 플롯은 번호를 나눠 쓴다 — `checkNodeElementDuplicates` 와 같은 족). 정의를 다 못 읽은 족
//   (줄 수를 모르는 블록 · 번호를 못 읽은 카드 · `*ELEMENT_GENERALIZED_*` · `_INTERPOLATION_*`)의 칸은 단정하지 않고 `notChecked` 로 센다.
//   정본이 칸 뜻을 단정하지 못한 블록은 세지 않는다. 요소 정의가 하나도 없는 덱(경계조건만 든 조각)은 보지 않는다(`checked` false —
//   절점 쪽 `*NODE` 없는 조각과 같은 규칙). 부르는 쪽이 합친 줄(주 덱 + 인클루드 닫힘)을 준다 — 인클루드를 다 못 읽었으면 단정하지 않는
//   것은 부르는 쪽(`info`)의 규칙이다.
struct ElementRefReport {
    std::vector<DanglingRef> dangling;
    int notChecked = 0;
    bool checked = false;
};
ElementRefReport checkElementReferences(const std::vector<std::string>& lines);

}  // namespace KooRemapper
