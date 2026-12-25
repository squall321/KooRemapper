// 모델링 레시피의 덱 반쪽(포털 계약 §3 hwax-modeling-recipe · DF-RL3) — PID 마다 섹션 · 두께 · 재질 · 접촉 · 연결을 덱에서 읽는다
#pragma once

#include <functional>
#include <map>
#include <string>
#include <vector>

namespace KooRemapper {
class Mesh;
namespace recipe {

// 왜 이 단위가 있나 (2026-12-19 · DF-RL3).
//
//   새 CAD 개정이 오면 「같은 개념으로 다시 짓기」 의 재료가 덱 PID 마다의 레시피다(계약 §3). CAD 반쪽(간소화 · 메시)은 StepForge 가, 덱 반쪽
//   (섹션 · 재질 · 접촉 · 연결)은 우리가 짓고 PID 로 합친다. 연결 낱말은 덱 키워드 족으로 가른 열한 + other(사용자 결정 12-12 묻는 것 3), 레시피
//   낱말(from · origin · inherited_from · null_why · always_null)은 StepForge 와 같은 뜻으로 덱 묶음 안에(12-15 결정) — PID 맨 위 칸은 pid · title
//   (role 은 StepForge 가 쓴다). 산출 자리(modelmeta 를 넓히나 · 새 op 인가)는 사용자 결정 대기 — 셈은 자리와 무관하게 여기 둔다.
//   덱 바이트는 읽기만 한다(메시 셈 없음 — 접촉 · 세트 · 섹션 · 재질 · 격자 밖 요소 카드).

struct Contact {
    long long id = 0;           // `_ID` 의 CID · 없으면 덱에서 읽은 차례(1-기반 — LS-DYNA 가 CID 없는 접촉에 매기는 번호)
    std::string type;           // `*CONTACT_` 뒤 형 이름(`_ID` · `_TITLE` · `_MPP` 뗌)
    std::string side;           // slave(SURFA) · master(SURFB)
    std::string via;            // part · part_set · part_set_exempt · segment_set · shell_set · node_set · all
    bool hasSet = false;
    long long set = 0;
    int index = -1;             // 덱에서 읽은 차례(0-기반 · ContactDef::index)
};

struct Connection {
    std::string type;           // spotweld_beam · spotweld_solid · spotweld_constraint · bolt_beam_cnrb · cnrb · rigid_merge · extra_nodes · tie ·
                                // mass · adhesive · discrete · other
    long long count = 0;        // 이 PID 에 닿은 그 꼴의 수(용접 · 볼트 · 카드 정의 · 요소 하나가 하나)
    std::string rule;           // 어떻게 알아봤나(한국어 한 줄)
};

struct PartDeck {
    long long pid = 0;
    std::string title;
    bool hasSecid = false, hasT = false, hasMid = false;
    long long secid = 0, mid = 0;
    std::string section;        // 빈 글자 = null
    double t = 0;
    std::string mat;            // 빈 글자 = null
    std::vector<Contact> contacts;
    std::vector<Connection> connections;
    std::map<std::string, std::string> nullWhy;   // null 인 칸 → 까닭 낱말(닫힌 집합 — kNullWhy)
};

// 덱 반쪽이 PID 로 나누지 못한 것(접촉 면 · 연결 카드) — 그 PID 줄들의 목록이 모자랄 수 있다
struct Unresolved {
    std::string what;           // contact · connection
    std::string keyword;
    long long id = 0;           // 접촉 id(접촉일 때)
    std::string side;           // slave · master(접촉일 때)
    std::string why;
    int index = -1;             // 덱에서 읽은 차례(접촉일 때)
};

struct DeckHalf {
    std::vector<PartDeck> parts;        // PID 오름차순
    std::vector<Unresolved> unresolved;
};

// null 까닭 낱말(닫힌 집합) — 낱말 → 뜻
const std::map<std::string, std::string>& nullWhyWords();

// 덱 줄(인클루드 닫힘을 펼친 줄이어도 된다)과 그 줄을 읽은 메시로 덱 반쪽을 짓는다. secDefs 는 SECID → 그 섹션 묶음의 Card 1 줄(나온 차례 —
// 부르는 쪽이 `ModelAssembler::sectionDefinitionLines(lines)` 로 준다 · 번호 커서와 같은 카드 묶음 셈 — 이 단위가 조립기에 묶이지 않게)
DeckHalf build(const std::vector<std::string>& lines, const Mesh& mesh, const std::map<int, std::vector<size_t>>& secDefs);

// 계약 §3 꼴의 JSON(덱 반쪽만) — deckSha256 은 덱 닫힘 지문(빈 글자면 null) · deckBy 는 `dynaforge@<판>` · quote 는 글자 하나를 JSON 글자로(따옴표 포함 —
// 비우면 바른 UTF-8 로 고친 json::quote · modelmeta 는 제 규칙 mm_jsonEsc 를 준다 — 한 JSON 안에서 같은 꼴로)
std::string toJson(const DeckHalf& d, const std::string& deckSha256, const std::string& deckBy,
                   const std::function<std::string(const std::string&)>& quote = {});

// 덱 닫힘 지문(포털 계약 §1 — StepForge `core.deck_registry.fingerprint` 와 같은 셈): sha256(JSON `{"includes": [{"relpath", "sha256"} — 읽는 차례],
// "main": {"name", "sha256"}}` — 키 차례(sort_keys) · 빈칸 없음 · UTF-8 그대로). 레시피의 deck_sha256 은 이 값이다(두 반쪽을 같은 덱으로 잇는다)
struct ClosureFile { std::string relpath, sha256; };
std::string closureFingerprint(const std::string& mainName, const std::string& mainSha256, const std::vector<ClosureFile>& includes);

}  // namespace recipe
}  // namespace KooRemapper
