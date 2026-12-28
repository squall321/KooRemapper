#pragma once
#include "contact_defs.h"
#include "set_members.h"
#include "deck_recipe.h"
#include "parser/IncludeClosure.h"   // 인클루드 닫힘 — 그 안의 접촉도 이미 있는 접촉이다
#include <string>
#include <vector>
#include <map>
#include <set>
#include <array>
#include <utility>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/contact]]

namespace KooRemapper { class Mesh; class ConsoleOutput; }

// ── Structs needed by callers ─────────────────────────────────────────────────

struct ct_ContactPair {
    int pidA, pidB;
    int faceA, faceB;
    double gap;
};

struct ct_PairResult {
    int pidA, pidB;
    std::vector<std::array<int,4>> contactFacesA;
    std::vector<std::array<int,4>> contactFacesB;
    double gapMin, gapMax, gapAvg;
    int pairCount;
};

struct ct_PartSelection {
    std::vector<int> targetPids;
    std::vector<int> counterPids;
    bool named = false;            // include 로 이름을 짚었다(targetPids 가 그 파트다) — 거짓이면 덱의 파트를 훑는다
};

struct ct_ContactPreset {
    std::string keyword;       // LS-DYNA keyword suffix
    bool needMasterSide;       // false for single_surface
};

// 형마다 Card 3 뒤에 오는 필수 카드 수(매뉴얼 Vol_I *CONTACT 카드 순서). known=false 면 수를 확정할 수 없다 —
// 파서는 선택 카드를 읽지 않고, 만드는 쪽은 그 형을 거절한다(조용히 불완전한 키워드를 내지 않는다).
struct ct_CardSpec {
    int card4 = 0;             // AUTOMATIC_…_TIEBREAK 은 OPTION 에 따라 더 붙는다(파서가 센다)
    int thrm = 0;              // THRM 1 (THERMAL)
    int orfr = 0;              // ORFR 1-4 (ORTHO_FRICTION)
    bool tiebreakAuto = false; // AUTOMATIC_…_TIEBREAK — Card 4: OPTION NFLS SFLS PARAM ERATEN ERATES CT2CN CN
    bool damping = false;      // …_TIEBREAK_DAMPING — OPTION ±9 · ±11 이면 Card 4.1a
    bool eroding = false;      // ERODING_* — Card 4: ISYM EROSOP IADJ
    bool known = true;
    std::string why;
};

// ── Public ct_* API ────────────────────────────────────────────────────────────

ct_CardSpec ct_cardSpec(const std::string& type);

// 칸 폭은 덱의 `*KEYWORD` 와 키워드 끝 접미사(`+` `%` `-`)가 정한다(정본 `keywordFieldWidth`). `inheritFw` 는 제 `*KEYWORD` 가 없는
// 인클루드가 물려받을 주 덱 폭(`deckFieldWidth`) — 인클루드 파일의 줄을 따로 넘길 때만 준다.
std::vector<ContactDef> ct_parseContacts(const std::vector<std::string>& lines, int inheritFw = 0);

std::vector<SetDef> ct_parseSets(const std::vector<std::string>& lines, int inheritFw = 0);

// `_GENERATE` 범위를 **덱에 정의된 ID** 로 좁혀 `SetDef::ids` 를 채운다.
// ⚠ 파싱 직후 반드시 한 번 부른다. 안 부르면 `_GENERATE` 세트의 멤버가 **빈 채로 남는다**
// (일부러 그렇다 — 범위는 한계값이라 그대로 펼치면 없는 개체를 만들어 낸다).
void ct_resolveSetRanges(std::vector<SetDef>& sets, const KooRemapper::Mesh& mesh);

// 세트 멤버를 푸는 일(`ct_setMembers`·`ct_setHas`·`ct_setContains`)은 `set_members.h` 의 정본이 한다.

int ct_findMaxSetId(const std::vector<SetDef>& sets);
// 덱의 `*CONTACT_*_ID` CID 최대값 — 새 접촉 CID 를 그 위로 발행한다.
int ct_findMaxContactId(const std::vector<std::string>& lines, int inheritFw = 0);

std::vector<std::array<int,4>> ct_extractSurface(
        const KooRemapper::Mesh& mesh, int pid);

std::vector<std::array<int,4>> ct_extractSurface(   // 파트 여럿을 한 몸으로 본 겉면 — 파트 사이에서 솔리드 둘이 나눠 가진 면은 빠진다
        const KooRemapper::Mesh& mesh, const std::vector<int>& pids);

std::vector<std::array<int,4>> ct_subtractFaces(
        const std::vector<std::array<int,4>>& a,
        const std::vector<std::array<int,4>>& b);

// subtract_existing 로 뺀 뒤 한쪽이라도 비어 그 쌍을 건너뛸 때의 한 줄(단독 contact · assemble 이 같은 말을 쓴다 · 2026-12-03 사용자 결정
// 「그 쌍은 건너뛴다」). leftA · leftB 는 빼고 남은 세그먼트 수
std::string ct_allTiedSkipNote(size_t leftA, size_t leftB);

std::map<int, std::vector<std::array<int,4>>> ct_extractAllSurfaces(
        const KooRemapper::Mesh& mesh, const std::vector<int>& pids);

// titles — 덱의 파트와 이름(`part_cards::titled` — 옵션 꼴 *PART_CONTACT … 까지)
ct_PartSelection ct_selectParts(
        const std::map<int, std::string>& titles,
        const std::string& scope,
        const std::vector<std::string>& includeKeys,
        const std::vector<std::string>& excludeKeys);

std::vector<ct_ContactPair> ct_detectContacting(
        const std::vector<std::array<int,4>>& facesA,
        const std::vector<std::array<int,4>>& facesB,
        const KooRemapper::Mesh& mesh,
        int pidA, int pidB,
        double gapTolerance = 0.1,
        double normalAngleDeg = 45.0);

std::vector<ct_PairResult> ct_detectAllPairs(
        const std::map<int, std::vector<std::array<int,4>>>& surfacesByPid,
        const std::vector<int>& targetPids,
        const std::vector<int>& counterPids,
        const KooRemapper::Mesh& mesh,
        double gapTolerance,
        double normalAngleDeg);

// detect 의 skip_existing · subtract_existing 이 견줄 「이미 있는 접촉」 — 두 면(SURFA · SURFB)이 덮는 파트까지 푼 것. 푸는 셈은 analyze 의 파트별 표 · 레시피와 같은
// `recipe::build` 하나다(파트 · 파트 세트 · 뺀 파트 세트 · 세그먼트 · 셸 · 절점 세트 · 모든 파트). 단일 면 접촉은 두 면이 같다 — 그 안의 어느 두 파트도 이미 막혀 있다
struct ct_Existing {
    struct One { ContactDef def; bool tied = false; std::set<int> pids[2]; };
    std::vector<One> contacts;
    std::vector<SetDef> sets;
    std::string unread;   // 파트로 풀지 못한 면이 있으면 한 줄(부르는 쪽이 [WARN] 으로 낸다) — 그 접촉은 견주지 못했다
};
// incl — 주 덱의 인클루드 닫힘(readScan). 그 안의 접촉 · 세트도 본다.
// made — 같은 실행이 만들었지만 아직 덱에 넣지 않은 카드 블록(앞 동작의 접촉 · 세트), gone — 지우기로 한 접촉의 번호. tiedOnly — 묶는 접촉(TIED)만
ct_Existing ct_existingContacts(const std::vector<std::string>& lines, const KooRemapper::include_closure::Closure& incl, const std::vector<std::string>& made,
        const std::vector<int>& gone, const KooRemapper::Mesh& mesh, bool tiedOnly);

// 이 쌍을 묶은 TIED 접촉이 덮는 면(pidA 쪽 · pidB 쪽) — surfaces 는 파트의 겉면
std::pair<std::vector<std::array<int,4>>, std::vector<std::array<int,4>>>
ct_getExistingTiedSegments(int pidA, int pidB, const ct_Existing& ex,
        const std::map<int, std::vector<std::array<int,4>>>& surfaces,
        const KooRemapper::Mesh& mesh, double tol, double nAngle);

ct_ContactPreset ct_getPreset(const std::string& contactType);

bool ct_pairHasExisting(int pidA, int pidB, const ct_Existing& ex, const std::string& mode);

std::string ct_generateSetSegment(int setId,
        const std::vector<std::array<int,4>>& faces,
        const std::string& title);

std::string ct_generateSetPart(int setId,
        const std::vector<int>& pids,
        const std::string& title);

std::string ct_generateSetNode(int setId,
        const std::vector<int>& nids,
        const std::string& title);

std::string ct_generateContact(const ContactDef& d);

// 형이 요구하는 필수 카드(TIEBREAK Card 4 · ERODING Card 4 · THRM 1)만 쓴다 — Card 3 바로 뒤 · 선택 카드 앞(매뉴얼 카드 순서).
// `ct_generateContact` 가 이것을 쓰고, assemble 의 contact 는 자기 Card 1-3 뒤에 이것을 붙인다.
std::string ct_writeMandatoryCards(const ContactDef& d);

// 필수 카드 규칙 — 형을 쓸 수 있는지 보고(못 쓰는 형 · ORFR · tiebreak OPTION 요구 · 13/14 · DAMPING ±9/±11 · SOFT 2 ·
// SINGLE/GENERAL 의 OPTION 6+ · 파손 OPTION 의 NFLS · SFLS), 되면 `d` 의 필수 카드 칸을 채운다. 안 되면 false 와 까닭(`err`).
bool ct_applyMandatory(const ct_MandatoryKeys& m, const std::string& keyword, ContactDef& d, std::string& err);

// Card 1 의 SSID · MSID · SSTYP · MSTYP 를 그 자리에서 고친다(음수 인자는 그대로 둔다). Card 1 이 없으면 false.
bool ct_modifyContactCard1(std::vector<std::string>& lines,
        const ContactDef& c,
        int newSsid, int newMsid, int newSstyp, int newMstyp);

// 카드 k(0=Card 1 · 1=Card 2 · 2=Card 3)의 칸 하나(0-기준)를 그 자리에서 고친다. 그 카드가 없으면 false.
bool ct_setCardField(std::vector<std::string>& lines, const ContactDef& c, int card, int field,
        const std::string& text);

void ct_modifyContactFs(std::vector<std::string>& lines,
        const ContactDef& c, double fs);

// 선택 카드(A…)만 다시 쓴다 — Card 4 · THRM · ORFR 는 그대로 둔다. 선택 카드 자리를 모르는 꼴(`layoutKnown=false`)이거나
// Card 3 이 없으면 **손대지 않고** false 와 까닭(`why`)을 돌려준다.
bool ct_modifyOptionalCards(std::vector<std::string>& lines,
        ContactDef& original, const ContactDef& updated, std::string* why = nullptr);

// 실수 칸 하나를 쓴다 — 예전 형식(`legacyFmt`)으로 쓴 글자가 같은 값이면 그 글자, 아니면 값을 지키는 가장 정밀한 표기.
std::string ct_real(double v, const char* legacyFmt);

void ct_removeBlock(std::vector<std::string>& lines, int startLine, int endLine);

std::string ct_stypName(int styp);

void ct_analyze(const std::vector<ContactDef>& contacts,
        const std::vector<SetDef>& sets,
        const KooRemapper::recipe::DeckHalf& half,   // 파트마다의 접촉(면을 파트로 푼 것)
        KooRemapper::ConsoleOutput& console);
