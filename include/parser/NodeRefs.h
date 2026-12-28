// 절점을 가리키는 카드 칸 — 정본 하나(`info --strict` 의 미정의 절점 · meshfix 의 쓰기 뒤 대조가 같은 표를 본다)
#pragma once

#include <cstddef>
#include <functional>
#include <string>
#include <unordered_map>
#include <vector>

namespace KooRemapper {
namespace noderefs {

// 절점 하나를 가리키는 칸 하나. 키워드 글자는 담지 않는다(전체 절점 세트가 1,300만 멤버인 덱이 있다) —
// `keywordOf` 로 꺼낸다.
struct Ref {
    size_t line = 0;        // 0-기반 줄
    size_t kwLine = 0;      // 그 카드의 키워드 줄(0-기반)
    int value = 0;          // 칸에 적힌 절점 번호(양수만 — 0 은 「없음」 관례다)
    int col = -1;           // 고정폭 칸이 시작하는 열(0-기반). 자유형식·어긋난 줄이면 -1 — 제자리에 바꿔 쓸 수 없다
    int width = 0;          // 그 칸의 폭
    int field = -1;         // 몇째 칸인가(0-기반 · 자유형식이면 몇째 토큰) — `find` 와 표 ⑤ 만 적는다
    bool minus = false;     // 칸에 음수로 적었다(CNRB 의 PNODE — 같은 절점이고, 지역 좌표계로 출력하지 말라는 표지다 · Vol_I 61187). value 는 절댓값 —
                            // 번호를 바꿔 쓰는 쪽은 부호를 지킨다(`written`)
    int written(int id) const { return minus ? -id : id; }
};

struct Scan {
    std::vector<Ref> refs;
    // 절점을 가리키는 줄 알지만 칸 뜻을 **단정하지 못해** 건너뛴 블록·줄 수 — 감추지 않고 센다.
    int notChecked = 0;
    std::vector<std::string> notCheckedKeywords;   // 처음 본 몇 개
    // 그 가운데 `findLoose` 가 다시 읽지 않는 자리 — 매개변수(`&`) 칸 · 어긋난 줄 · 읽지 않는 이력 꼴
    int unread = 0;
    std::vector<std::string> unreadKeywords;
};

// 덱 줄에서 절점을 가리키는 칸을 모은다. `deckFw` 는 덱의 기본 정수 칸 폭(`deckFieldWidth` — 8·10·20).
// `keep` 이 있으면 그것이 참인 값만 담는다(미정의만 · 지운 절점만 — 큰 덱에서 전부 담지 않으려고).
// `realForm` 이면 실수 꼴로 적은 번호(`17.0`)도 그 절점이다 — 절점을 지우는 쪽이 쓴다(아래 `findLoose` · `deadLines` 는 늘 그렇다 · 2026-12-28)
Scan find(const std::vector<std::string>& lines, int deckFw,
          const std::function<bool(int)>& keep = nullptr, bool realForm = false);

// 이 키워드(대문자 · 칸폭 접미사 뗌) 블록이 `find` 가 칸을 읽는 갈래인가 — 큰 덱을 흘려 읽는 쪽이
// 이 블록만 담으려고 쓴다(`*NODE`·`*ELEMENT_` 를 통째로 들지 않는다).
bool mayReference(const std::string& kw);

// ── 정본 표 — `find` 와 `ModelAssembler::cleanupDeadNodeRefs`(지운 절점을 고치는 쪽)가 **같은 표**를 본다 ──
// 칸 하나가 절점인 한 줄짜리 카드(이름이 정확히 같을 때만 — `_ID` 등 변종은 카드가 한 장 더 붙는다).
// `eightWide` — 매뉴얼 표가 1-10 칸(8칸 폭)이라 i10·long 덱에서 덱 정수 폭을 따른다. 나머지는 1-8 칸 표(10칸 폭).
struct OneFieldCard { const char* keyword; int field; bool eightWide; };
const std::vector<OneFieldCard>& oneFieldCards();
// 정의 카드의 정해진 칸이 절점인 카드 — CNRB 의 PNODE · 좌표계 절점. 옵션 없는 맨 키워드는 줄마다 정의 하나다.
// signedId — 음수로 적어도 같은 절점을 가리킨다(PNODE — 「unless you specify PNODE as a negative node ID」 · Vol_I 61187-61194)
struct DefinitionNodeCard { const char* keyword; std::vector<int> fields; bool signedId = false; };
const std::vector<DefinitionNodeCard>& definitionNodeCards();
// ── 정본 표 ④ — 줄마다 절점 칸이 있는 카드(온도 · 열 하중 · 이력 _ID · _LOCAL · 선형 구속 · 점용접) ──
// 2026-12-21(사용자 결정) 부터 `find` 가 읽는다 — info --strict 는 미정의 절점이면 rc 1, meshfix · rebind · 이월 적용이 이 카드를 본다. 지운 절점이
// 이 카드에 남으면 **자동으로 고치지 않고** rc 1 과 목록으로 말한다(줄 하나를 빼면 보간 · 선형 구속의 가중 · 식이 바뀐다). 번호만 바꾸는 일(같은
// 자리의 새 절점)은 다른 카드와 같다.
// head — 반복 앞 줄 수(LINEAR 의 LCID 줄) · group — 반복 한 벌의 줄 수 · line — 그 벌에서 절점 칸이 든 줄 · fields — 그 줄의 절점 칸(0-기반 · 10 칸 표).
// 키워드는 이름이 정확히 같을 때만(대문자 · 칸폭 접미사 뗌). `*CONSTRAINED_INTERPOLATION`(_LOCAL)은 ITYP 가 INID 의 뜻을 바꿔(0 절점 · 1 절점 세트)
// 표에 넣지 않고 `find` 가 따로 읽는다 — `isNodeLineCard` 는 그것까지 함께 말한다.
struct NodeLineCard { const char* keyword; size_t head; size_t group; size_t line; std::vector<int> fields; };
const std::vector<NodeLineCard>& nodeLineCards();
// 이 키워드가 표 ④ 의 카드이거나 보간 구속인가 — 지운 절점을 자동으로 고치지 않는 카드다.
bool isNodeLineCard(const std::string& kw);
// ── `find` 가 세기만 하는 카드 — 절점을 지우는 op(restack · replace · cnrb2solid · merge)이 함께 쓰는 읽기 ──
// 이름이 정본 표와 정확히 같지 않은 한 칸 카드(`_ID` · `_BIRTH_DEATH` …) · 조인트 · 표 ④ 밖의 점용접 · 보 · 이산 · 안전띠 요소. 고치거나
// --strict 로 「없다」 고 말하기에는 카드 구성이 갈리지만, **지운 절점을 무는 줄**은 짚을 수 있다(2026-12-22 · 예전엔 restack 안에 있었다).
// `find` 가 세지도 않는 카드도 여기서 읽는다 — 안전띠의 가속도계 · 리트랙터 · 슬립링 · 센서 · 프리텐셔너, 세그먼트 하중 · 열 경계, 리벳 · 일반 용접, 강체의
// 기준 절점(CNRB · 파트의 INERTIA NODEID), 센서 · 벡터 · 좌표 변환 …(NodeRefs.cpp 의 `outsideRows` · `outsideCard`). --strict 와 rebind 는 이 카드를 모른다.
// 칸 자리를 아는 꼴은 그 칸만, 모르는 꼴은 그 줄의 정수를 다 본다(넘치게 — 놓치지 않는다). `unread` 는 읽지 못한 줄이다. `keep` 은 꼭 준다.
Scan findLoose(const std::vector<std::string>& lines, int deckFw, const std::function<bool(int)>& keep);
// `dead` 가 참인 절점을 가리키는 줄마다 하나(덱 차례) — 지운 절점이 남은 자리를 목록으로 말하려고
struct NodeLineHit { std::string keyword; std::vector<Ref> refs; };   // refs — 그 줄의 칸들(line 이 같다)
std::vector<NodeLineHit> hitsByLine(const std::vector<std::string>& lines, const Scan& s);
// `everyCard` 면 `find` 와 `findLoose` 가 읽는 모든 카드, 아니면 위 `isNodeLineCard` 의 카드만(restack 은 그 밖의 카드를 제 규칙으로 옮기고 치운다).
// unread — 절점 칸을 읽지 못한 줄(`&` 칸 · 어긋난 줄) + 이 표들이 읽지 않지만 절점 칸이 있는 카드(`*AIRBAG_` · `*DATABASE_TRACER` …)에서 지운 절점과 같은
// 번호가 든 줄
struct DeadLines { std::vector<NodeLineHit> hits; int unread = 0; std::vector<std::string> unreadKeywords; };
DeadLines deadLines(const std::vector<std::string>& lines, int deckFw, const std::function<bool(int)>& dead, bool everyCard);
// 「  [WARN] <op>: 절점 칸을 읽지 못한 줄 N(카드 …) — …」. 0 이면 빈 글
std::string unreadWarning(const std::string& op, const DeadLines& d);
// 그 줄의 절점 번호(겹치면 한 번) — 「12, 15」
std::string hitNodes(const NodeLineHit& h);
// 보간 구속(ITYP 1)의 독립 절점 세트 — INID 가 절점 세트 ID 인 줄과 그 SID(읽지 못하면 0). `data` 는 그 블록의 데이터 줄
struct SetLine { size_t line = 0; int sid = 0; };
std::vector<SetLine> interpolationSets(const std::vector<std::string>& lines, const std::string& kw, const std::vector<size_t>& data, int w10);

// ── 정본 표 ③ — 멤버 줄의 칸이 절점인 **목록** 카드(세트 · 세그먼트 · 이력) ──
// 고치는 동작(다시 채우기 · 줄 빼기 · 칸 비우기)은 갈래마다 달라 `cleanupDeadNodeRefs` 에 둔다 — **어느 블록이 목록인가**와
// **어느 칸이 절점인가**만 여기서 정한다(2026-10-17). 예전에는 그 장치에 범위 사본이 있었고 세트 분류도 따로 해서
// `_ADD` 만 건너뛰었다 — `*SET_NODE_INTERSECT`·`*SET_SEGMENT_INTERSECT` 의 멤버(**세트 ID**)를 절점으로 읽어, restack 이
// 지운 절점과 번호가 같은 세트 ID 를 교집합에서 빼 세트를 **비웠다**(실측).
//   SetNodeList    — `*SET_NODE`·`_LIST`·`_LIST_SMOOTH` Card 2a 칸 1-8                       Vol_I 234448-234512
//   SetNodeColumn  — `*SET_NODE_COLUMN` Card 2b 칸 1                                        234448-234512
//   SetNodeGeneral — `*SET_NODE_GENERAL` 의 OPTION 이 NODE·DNODE 인 줄의 E1..E7(칸 2-8)          234634-234779
//   SetSegment     — `*SET_SEGMENT` 멤버 줄 칸 1-4 = N1..N4                                    235953-236060
//   SetSegmentGeneral — `*SET_SEGMENT_GENERAL` 의 OPTION 이 SEG·DSEG 인 줄의 E1..E4(칸 2-5)       236199-236330
//   HistoryNode    — `*DATABASE_HISTORY_NODE` Card 1a 칸 1-8                                  122112-122180
//   None           — 목록이 아니다. `_ADD`·`_INTERSECT`(멤버가 세트 ID) · `_GENERATE`(범위) …
enum class ListCard { None, SetNodeList, SetNodeColumn, SetNodeGeneral, SetSegment, SetSegmentGeneral, HistoryNode };
// 이 키워드(대문자 · 칸폭 접미사 뗌)가 어느 목록 카드인가 — 세트 분류는 `deckscan::classifySetNode` 를 따른다.
ListCard listCardOf(const std::string& kw);
// 그 목록 카드의 멤버 줄에서 절점인 칸(0-기반).
const std::vector<int>& listCardFields(ListCard c);
// `_GENERAL` 세트의 그 멤버 줄(칸 1 = OPTION)이 절점을 적은 줄인가 — 나머지 목록 카드는 늘 참이다.
bool generalNodeRow(ListCard c, const std::vector<std::string>& fields);
// 첫 멤버 줄 앞에 오는 데이터 줄 수 — 세트·세그먼트는 [제목] + Card 1(SID …), 이력은 0.
size_t listCardHeader(ListCard c, const std::string& kw);

// ── 면(세그먼트)을 절점으로 적는 줄 — 위 표에서 나온다(2026-12-22 · map 의 거울이 요소와 함께 면의 절점 차례를 뒤집는다) ──
// `*SET_SEGMENT`(표 ③ — `_GENERAL` 은 SEG 줄 · Vol_I 236199)와 표 ⑤ 의 세그먼트 카드(`*LOAD_SEGMENT` · `_NONUNIFORM` · `*LOAD_BLAST_SEGMENT` ·
// 열 경계의 `_SEGMENT`). 세트 ID 로 가리키는 카드(`*LOAD_SEGMENT_SET` · `*SET_SEGMENT_ADD` …)에는 면이 없다.
struct Face {
    struct Cell { size_t line = 0; int field = 0; int width = 0; int value = 0; };
    size_t kwLine = 0;
    int set = 0;                 // `*SET_SEGMENT` 의 SID — 그 밖의 카드는 0
    std::vector<Cell> nodes;     // N1 … (적힌 것만 — 2 · 3 · 4 · 6 · 8 절점)
    std::vector<Cell> values;    // 절점마다 하나씩 딸린 값 — `_NONUNIFORM` 의 P1 … P8 · `*BOUNDARY_FLUX_SEGMENT` 의 MLC1 … MLC4. 없으면 빈 목록
    std::vector<size_t> rows;    // 이 면의 카드 줄(차례대로 — 세트 멤버는 한 줄 · 하중 · 열 경계는 묶음의 줄들) — 줄을 늘리는 쪽(refine)이 묶음째 베낀다
};
// 면을 절점이 아니라 **번호**로 적은 줄 — 요소의 몇째 면(`*SET_SEGMENT_GENERAL` 의 PSLDFi · SET_SLDFi · BRSLDFi — 표 43-1)은 요소의 절점 차례를,
// 면의 몇째 변(`*LOAD_SEGMENT_SET_NONUNIFORM` 의 ELTYPE EFi — 그림 33-14)은 면의 절점 차례를 따라간다
struct FaceByNumber { size_t line = 0; std::string keyword, option; int set = 0; bool edge = false; };   // set — 변이면 그 하중의 SSID
struct FaceScan {
    std::vector<Face> faces;
    std::vector<FaceByNumber> byNumber;
    std::vector<std::string> unread;   // 절점 칸을 읽지 못한 줄(`&` 칸 · 중간이 빈 줄)이 있는 카드 이름
};
// removals — `*SET_SEGMENT_GENERAL` 의 DSEG(세트에서 뺄 면) 줄도 담는다. 절점 차례는 뜻이 없어 뒤집는 쪽은 보지 않고, 줄을 자식으로 바꾸는 쪽만 본다
FaceScan faces(const std::vector<std::string>& lines, int deckFw, bool removals = false);
// 그 면의 절점 차례(와 딸린 값)를 뒤집은 줄을 `out`(줄 → 새 줄)에 담는다 — N1 ↔ N2 · N3 ↔ N4(삼각형 N3 = N4 는 그대로 삼각형이다), 중간절점은
// 새 변의 칸으로(그림 33-12 — 6 절점 N4 = 1-2 · N5 = 2-3 · N6 = 3-1, 8 절점 N5 = 1-2 … N8 = 4-1). 다른 칸은 바이트 그대로. 차례를 모르는 꼴
// (5 · 7 절점)이면 false
bool reverseFace(const std::vector<std::string>& lines, const Face& f, std::unordered_map<size_t, std::string>& out);

// 그 참조의 키워드(대문자 · 칸폭 접미사 뗌).
std::string keywordOf(const std::vector<std::string>& lines, const Ref& r);

// 정의된 절점 번호(정렬 · 중복 없음) — `*NODE` 계열 블록의 첫 칸을 **넘치게** 모은다(놓칠 수는 있어도
// 없는 것을 있다고 말하지 않는다). 맨 `*NODE` 블록이 하나라도 있었는지를 `anyNodeBlock` 으로 돌려준다.
std::vector<int> defined(const std::vector<std::string>& lines, int deckFw, bool* anyNodeBlock = nullptr);

}  // namespace noderefs
}  // namespace KooRemapper
