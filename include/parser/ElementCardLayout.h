#pragma once
// LS-DYNA *ELEMENT_{SOLID,SHELL,TSHELL} 카드 한 장이 몇 줄인지를 매뉴얼 표로 확정하는 공용 판정기
//
// 왜 따로 두는가: 리더(KFileReader)와 쓰기(ModelAssembler::writeOutput)가 서로 다른 어림짐작을
// 쓰면 한쪽이 요소로 읽은 줄을 다른 쪽이 노드 줄로 버린다. 현장에서 AP 칩 37,100 요소가
// 조용히 사라진 사고가 정확히 그것이었다. 판정은 여기 한 곳에서만 한다.
//
// 근거: LS-DYNA R16 Keyword Manual Vol_I (docs/LSDyna/Vol_I.txt, R16@e545952c7 03/21/25)
//   *ELEMENT_SOLID  : 163572-163667 (옵션·Card Summary), 164017-164034(변환 옵션),
//                     164055-164057(옵션 이름 = 절점 수), 164121-164158(구 포맷 Remark 4)
//   *ELEMENT_SHELL  : 162018-162029(옵션), 162066-162372(Card 1-7), 162567-162571(Remark 6)
//   *ELEMENT_TSHELL : 165153-165157(옵션), 165173-165198(Card Summary), 165328-165337(COMPOSITE)
//   칸 폭          : 19315-19322(long '+'), 19342-19360(i10 '%')
//
// @lat: [[modules/parser]]

#include <cstddef>
#include <functional>
#include <map>
#include <set>
#include <string>
#include <vector>

namespace KooRemapper {

enum class ElemFamily { NONE, SOLID, SHELL, TSHELL };

// 키워드 줄 하나를 풀어 놓은 결과
struct ElementKeywordInfo {
    ElemFamily family = ElemFamily::NONE;
    std::string keyword;          // 정규화(대문자, 접미사·꼬리글 제거)한 키워드
    // --- 솔리드 ---
    int  optionNodes = 0;         // H20/T15/... 옵션이 정한 절점 수. 0 = 옵션이 말하지 않음
    // 변환 옵션(TET4TOTET10 · H8TOH20 · H8TOH27 · H8TOH64 — Remark 1, 164017-164034) — 덱에는 원래 4 · 8 절점이 든다. LS-DYNA 가 읽은 뒤
    // 중간절점을 지으므로 그 파트의 ELFORM(23 · 16 …)이 말하는 절점 수로 카드 줄 수를 정하면 안 된다(2026-12-04 · D17 — 예전엔 ELFORM 23
    // 파트의 H8TOH20 카드를 세 줄로 셌다). 셸은 `_SHL4_TO_SHL8` 하나다(Vol_I *ELEMENT_SHELL Remark 9 — 파트의 ELFORM 은 23 · 24 여야 한다)
    bool conversion = false;
    // `_DOF` 옵션(솔리드 Card 6 · 셸 Card 5 — 스칼라 절점 NS 카드)이 있나. 그 카드는 덧카드의 **마지막**이다(솔리드 ORTHO 의 Card 4 · 5 뒤 ·
    // 셸 두께 · OFFSET 카드 뒤 — Vol_I 카드 차례)
    bool dof = false;
    // --- 공통 ---
    int  extraCards = 0;          // 노드 카드 뒤에 반드시 따라오는 고정 카드 수
    bool thicknessCard = false;   // shell: THICKNESS/BETA/MCID → Card 2(중간절점이면 Card 3 도)
    bool dataDependent = false;   // COMPOSITE 계열 — 줄 수가 데이터로만 정해진다
    // --- 칸 폭 접미사 (19342-19360) ---
    bool i10Suffix = false;       // '%'
    bool longSuffix = false;      // '+'
    bool stdSuffix = false;       // '-'
    // --- 판정 ---
    bool supported = true;        // 이 변형을 읽고 쓸 수 있는가
    std::string reason;           // supported=false 일 때 rc=1 로 낼 이유
};

// 키워드 줄(예: "*ELEMENT_SOLID_ORTHO", "*ELEMENT_SHELL_THICKNESS") 을 푼다.
// 키워드 뒤에 붙는 설명 문구(LS-PrePost 의 "(ten nodes format)" 등)는 매뉴얼에 없는 관행이라
// 첫 공백에서 잘라 버린다 — 줄 수 판정에 쓰지 않는다.
ElementKeywordInfo parseElementKeyword(const std::string& keywordLine);

// 셸 키워드 줄에서 변환 옵션(`_SHL4_TO_SHL8`)만 뗀다 — 다른 옵션 · 칸 폭 접미사 · 꼬리글은 그대로
std::string withoutShellConversion(const std::string& keywordLine);

// ── 칸 폭 ────────────────────────────────────────────────────────────────────
// 매뉴얼이 정한 것은 셋뿐이다(Vol_I 19305-19360).
//   표준      : 정수 8 칸, *NODE 는 (I8,3F16,2I8)                       19348
//   i10=y / % : 8 칸짜리 정수 칸만 10 칸으로 — *NODE 는 (I10,3F16,2I10)  19356-19360
//   long=y / +: 20 칸으로 — *NODE 는 (I20,3F20,2I20)                     19307, 19342-19345
// long=s 는 "read standard … write long" 이므로 읽기 폭은 표준이다(19308).
// 리더도 쓰기도 이 한 곳에서만 폭을 정한다 — 한쪽이 8 칸으로 쓰고 다른 쪽이 10 칸으로 읽으면
// 새 층이 통째로 사라진다(현장 사고와 같은 모양).

// `*KEYWORD` 카드의 이름인가 — *KEYWORD · *KEYWORD_ID · *KEYWORD_JOBID(Vol_I 201990 `*KEYWORD_{OPTION}`). 대문자 · 접미사 뗀 토큰.
bool isKeywordCardName(const std::string& kwUpper);
// `*KEYWORD` 카드 줄인가 — 1 칸의 `*` 로 시작하고 이름이 위 셋이다. 들여쓴 줄은 키워드가 아니다(Vol_I 17940).
// 덱 폭을 읽는 곳은 모두 이 판정을 쓴다(2026-11-22 · 3차 2판 — 리더와 쓰기가 갈렸다).
bool isKeywordCardLine(const std::string& line);

// *KEYWORD 카드 줄 하나가 정하는 덱 기본 정수 칸 폭. 카드가 아니거나 정하지 않으면 0. 선택지는 낱말로 읽는다(`LONG=Y` · `I10=Y`).
int keywordCardDeckWidth(const std::string& keywordLine);

// 덱 전체의 기본 정수 칸 폭 — 첫 `*KEYWORD` 카드가 정한다(없거나 말하지 않으면 8 · 둘째 카드 · 들여쓴 줄은 세지 않는다).
int deckFieldWidth(const std::vector<std::string>& lines);

// 덱에 `*KEYWORD` 카드가 있나. 매뉴얼은 「*KEYWORD 가 **첫 카드**가 아니면 옛 structured
// 입력으로 읽는다」고 못박았다(Vol_I 18086-18087, 18566-18568) — 쓰는 쪽은 없으면 넣어야
// 하고, **있으면 앞세우면 안 된다**(deckFieldWidth 가 첫 것에서 멈추므로 i10 덱이 8칸으로
// 읽힌다). 그 판정을 세 쓰기 경로가 따로 베끼지 않도록 여기 하나로 둔다.
bool hasKeywordCard(const std::vector<std::string>& lines);

// 키워드 줄 접미사('%'=10, '+'=20, '-'=8)가 덱 기본값을 덮어쓴다(19342-19360).
int keywordFieldWidth(const std::string& keywordLine, int deckFw);

// 같은 카드의 실수 칸 폭 — 표준·i10 은 16, long 은 20 (19345, 19348, 19360).
int realFieldWidth(int intFw);

// 실수 하나를 `width` 칸에 든 지수 꼴로(오른쪽 맞춤) — 자릿수 `precision` 에서 시작해 칸에 들 때까지 줄인다. 음수 · 세 자리
// 지수(`-1.5e-120`)는 9 자리면 17 자라 16 칸을 넘었다(2026-11-22 · 3차 2판 — map · tetremesh 의 절점 줄 57 자).
std::string formatRealField(double value, int width, int precision = 9);

// op 이 표준 폭(10 칸 카드)으로 지은 **새 카드 줄**을 LONG(20 칸 · Vol_I 19315-19316) 덱에 맞게 넓힌다(2026-11-22 · 3차 2판).
//   그대로 두는 줄 — 키워드 · 주석 · 빈 줄 · 제목(`*TITLE` 의 줄 · `_TITLE` 키워드의 첫 줄 · `*PART` 의 홀수째 줄) ·
//   `*NODE` · `*ELEMENT_*` 줄(부르는 쪽이 덱 폭으로 짓는다) · `*DEFINE_CURVE` 의 점 줄(표준에서도 20 칸 둘) · `*INCLUDE` 의 이름 줄.
//   `*CONTACT_…_ID` 의 첫 줄은 (I20,A160)(Vol_I 19321-19322), 그 밖의 줄은 10 칸씩 잘라 20 칸에 오른쪽 맞춤.
//   덱에서 베낀 줄(이미 20 칸)을 섞어 넘기면 다시 넓혀 깨진다 — 표준 폭으로 지은 줄만 넘긴다(붙어 쓴 표준 칸과 20 칸 값 하나는 글자로
//   가를 수 없다). `deckFw` 가 20 이 아니면 손대지 않는다.
void widenGeneratedCards(std::vector<std::string>& lines, int deckFw);

// op 이 표준 폭으로 지은 **곁 파일 한 벌**(`*KEYWORD` 로 시작하는 dynain 따위)을 주 덱 폭에 맞춘다 — `deckFw` 가 20 이면 맨 `*KEYWORD` 를
//   `*KEYWORD LONG=Y` 로 바꾸고 카드 줄을 `widenGeneratedCards` 로 넓힌다. 맨 `*KEYWORD` 인클루드는 LS-DYNA 가 주 덱 폭으로 읽을 수
//   있어(Vol_I 「Long Format Input」 — 못 쟀다) 파일이 제 폭을 밝힌다(battery 덱을 주 덱 폭으로 쓰는 11-22 결정과 같은 꼴).
std::string widenGeneratedDeck(const std::string& text, int deckFw);

// op 이 표준 폭으로 지은 **덱 한 벌**(battery 덱처럼 `*NODE` · 격자 요소 줄까지 든 것)을 주 덱 폭으로 옮긴다(2026-11-22 · 사용자 결정
//   「battery 덱을 주 덱 폭으로 쓴다」). I10(10) 은 8 칸 칸(절점 번호 · TC · RC · 격자 요소 줄)만 10 칸으로, LONG(20) 은 그것들과 좌표 ·
//   10 칸 카드까지 20 칸으로(`widenGeneratedCards`). 맨 `*KEYWORD` 는 `I10=Y` · `LONG=Y` 로. 표준(8)이면 그대로. 아는 꼴은 맨 `*NODE` 와
//   `*ELEMENT_SHELL` · `_SOLID` · `_TSHELL`(한 줄 꼴)뿐이다 — 다른 `*NODE_` · `*ELEMENT_` 이나 칸이 어긋난 줄을 만나면 false 와 까닭(짐작해
//   넓히지 않는다).
bool toDeckWidth(const std::string& text, int deckFw, std::string& out, std::string& why);

// ── 보·질량·이산 족 — **격자 요소가 아닌** `*ELEMENT_*` ──────────────────────
//
// 왜 `ElemFamily` 를 넓히지 않고 **별도 축**인가 (2026-10-11).
//   `ElemFamily` 는 격자(솔리드·셸·티쉘)를 뜻하고, 그 값을 보는 소비자가 셋 더 있다.
//     · `ModelAssembler::ecBuildIndex` — `famOf` 를 'S'/'H'/**'T'(그 밖 전부)** 로 적고
//       `countByPid` 를 센다. 보를 끼우면 보가 **티쉘로 거짓 분류**되고 파트 요소 수가 바뀐다.
//     · `KFileReader` — 섹션별 카드 줄 수로 요소를 읽는다.
//     · `cnrb2spring` — `supported`/`extraCards` 로 거절을 판정한다.
//   그 셋은 격자만 다루면 되고, 넓히면 **조용히** 동작이 바뀐다. 그래서 지식은 이 한 파일에
//   모으되(사본을 만들지 않는다) 축을 갈라, `cleanup-nodes`·`extract-parts` 만 이쪽을 묻는다.
//
// 근거: Vol_I (R16@e545952c7 03/21/25)
//   *ELEMENT_BEAM     : `*ELEMENT_BEAM_{OPTION}_{OPTION}`, 옵션마다 카드 **한 장**씩
//                       (THICKNESS/SCALAR/SCALR/SECTION/PID/OFFSET/ORIENTATION/WARPAGE/ELBOW).
//                       Card 1 = EID PID N1 N2 N3 RT1 RR1 RT2 RR2 LOCAL → 절점은 칸 2·3·4 **셋만**.
//                       옵션 카드는 설명서 차례(Card 2 THICKNESS · 3 SECTION · 4 SCALAR · 5 SCALR · 6 PID · 7 OFFSET ·
//                       8 ORIENTATION · 9 WARPAGE · 10 ELBOW)로 온다 — 옵션 카드의 절점은 Card 9 의 SN1 · SN2(스칼라 절점 —
//                       `*NODE_SCALAR` · 8칸 표 칸 0 · 1)와 Card 10 의 MN(가운데 절점 · 칸 0)이다(Vol_I 155889 · 156529-156548).
//   *ELEMENT_DISCRETE : Card 1 = EID PID N1 N2 VID S PF OFFSET → 절점은 칸 2·3.
//                       `_LCO` 는 "a second card is read" → +1 장.
//   *ELEMENT_MASS     : Card 1 = EID(I8) ID(I8) MASS(E16) PID(I8) → 절점은 칸 **1** 하나 (159866-159930).
//                       ⚠ MASS 는 10칸 표에서 **두 칸**(17-32열)이다 — PID 는 33-40열(8칸으로 자르면 칸 4)이고
//                         8칸 칸 3(25-32열)은 MASS 의 뒤 절반이다. 칸 차례(EID ID MASS PID)로 PID 는 3 이지만
//                         그 차례로 자르는 것은 `auxCardReadings` 뿐이다(2026-11-07 — 정수 폭으로 잘라 PID 를 MASS 에서 읽었다).
//                       ⚠ `_NODE_SET` 변형은 그 칸이 **절점 세트 ID** 다 — 절점으로 읽으면
//                         엉뚱한 절점을 지키고 세트 멤버는 놓친다. 그래서 **미지원**으로 둔다.
//   *ELEMENT_MASS_PART: Card 1 = ID(I8) ADDMASS(F16) FINMASS(F16) LCID(I8) MWD(I8) (160135-160207) — 파트에 질량을 얹는 카드다.
//                       칸 0 이 PID(`_SET` 이면 **파트 세트 ID**)이고 요소 번호 · 절점 칸이 없다(`hasEid=false`). 예전엔 질량
//                       카드의 칸 3 을 PID 로 읽어 extract-parts 가 고른 파트의 추가 질량을 조용히 버렸다(2026-11-07 검토 #5).
//   *ELEMENT_BEAM_PULLEY · *ELEMENT_BEAM_SOURCE : 보 요소가 아니라 **별개 키워드**다 — 8칸 표(I10)이고 PID 칸이 없다
//                       (156795 PUID BID1 BID2 PNID … · 156905 BSID BSNID BSEID …). 예전엔 보의 옵션으로 읽어 칸 1(BID1 · BSNID)을
//                       PID 로 셌다. 보 요소 번호 칸만 적는다(`elemRefFields` — BID1 · BID2 · BSEID).
//   *ELEMENT_SEATBELT : Card 1 = EID(I8) PID(I8) N1(I8) N2(I8) SBRID(I8) SLEN(F16) N3(I8) N4(I8) → 절점이 **두 구간**이다
//                       (칸 차례 2·3 과 6·7 — 160311-160353, 10칸 표에 아홉 자리라 SLEN 이 두 칸 41-56열이다).
//                       ⚠ N3 · N4 는 57-64 · 65-72열이다(8칸으로 자르면 칸 7·8). 예전엔 8칸 칸 6·7(49-64열 — SLEN 의 뒤
//                         절반과 N3)을 읽어 N4 를 놓쳤다 — cleanup-nodes 가 쓰는 N4 를 지우고 extract-parts 가 빠뜨렸다(2026-11-07).
//                       사이의 SBRID·SLEN 을 절점으로 읽으면 번호를 다시 매길 때 그 칸을 **덮어써 카드가 깨진다**.
//                       `_ACCELEROMETER`·`_PRETENSIONER`·`_RETRACTOR`·`_SENSOR`·`_SLIPRING` 은 **별개 키워드**다 — 10칸 폭 표이고
//                       PID 칸이 없다(160482 · 160602 · 160931 · 161342 · 161725). 미지원 · PID 없음으로 둔다(짐작하지 않는다).
//   *ELEMENT_PLOTEL   : Card 1 = EID N1 N2 → **PID 칸이 없다**. 'PID 는 칸 1' 로 뭉개면
//                       N1 을 파트로 읽는다.
enum class AuxFamily { NONE, BEAM, DISCRETE, MASS, SEATBELT, PLOTEL };

struct AuxElementCard {
    AuxFamily family = AuxFamily::NONE;
    std::string keyword;
    int  lines = 1;            // 카드 한 장의 데이터 줄 수(옵션 카드 포함)
    int  nodeSkip = 2;         // 절점 칸이 시작하는 자리(Card 1 기준)
    int  nodeCount = 0;        // 그 구간의 칸 수
    int  nodeSkip2 = -1;       // 둘째 절점 구간(없으면 -1) — `*ELEMENT_SEATBELT`
    int  nodeCount2 = 0;
    bool hasPart = true;       // false = PID 칸이 없다(`*ELEMENT_PLOTEL`)
    int  partField = 1;        // PID 가 든 칸 — **칸 차례**(`auxCardReadings` 가 나눈 차례). ⚠ `*ELEMENT_MASS` 는 3(EID ID MASS PID)
    std::vector<int> wideFields;   // Card 1 에서 정수 칸보다 넓은 실수 칸의 차례(`*ELEMENT_MASS` 의 MASS = 2 · 안전띠 SLEN = 5)
    int  card1Fields = 0;          // 넓은 칸이 있는 족의 Card 1 칸 수(질량 4 · 안전띠 8) — 정수 폭 읽기가 줄을 다 담는가를 잰다
    bool hasEid = true;            // false = 칸 0 이 요소 번호가 아니다 · 절점 칸도 없다(`*ELEMENT_MASS_PART(_SET)` — 요소가 아니다)
    bool partIsSet = false;        // `partField` 가 PID 가 아니라 **파트 세트 ID** 다(`*ELEMENT_MASS_PART_SET`) — PID 로 견주지 말 것
    std::vector<int> elemRefFields;   // 보 요소 번호를 담는 칸(차례 — 8칸 표, 칸 폭 10 · long 20): `*ELEMENT_BEAM_PULLEY` BID1 · BID2 ·
                                      // `*ELEMENT_BEAM_SOURCE` BSEID. 0 이면 LS-DYNA 가 이웃 보를 스스로 찾는다(PULLEY)
    // 옵션 카드의 절점 — 보 `_WARPAGE` 의 SN1 · SN2(Card 9 · 스칼라 절점) · `_ELBOW` 의 가운데 절점 MN(Card 10 — 옵션 카드 가운데
    // 늘 마지막)이다. 8칸 표(I10, long 20 — Vol_I 156529-156548 · 156596-156638). 예전엔 Card 1 만 읽어 cleanup-nodes safe 가 MN 을
    // 지우고 extract-parts 가 싣지 않았고(재검토 D2), WARPAGE 의 SN 은 아무 걸음도 읽지 않았다(셋째 묶음)
    struct OptNodes {
        int line = -1;                // 카드 안 몇째 줄(0 = Card 1)
        std::vector<int> fields;      // 그 줄의 절점 칸(차례 — 8칸 표)
    };
    std::vector<OptNodes> optNodes;
    bool supported = false;    // false 면 이 변형을 추측하지 않는다
    std::string reason;        // supported=false 일 때 댈 이유
};

// 키워드 줄을 푼다. 격자 족(`parseElementKeyword` 가 아는 것)이면 family=NONE 을 돌려준다 —
// 두 판정기는 **배타적**이다. 모르는 `*ELEMENT_*` 변형도 family=NONE 이다.
AuxElementCard auxElementCard(const std::string& keywordLine);

// ── 보 족 Card 1 한 줄의 **읽기들** (2026-11-07 · 사용자 결정 「둘 다 남기고 번호 매기기는 거절」) ────────────────────────
// 칸 번호(`partField`·`nodeSkip`)는 **칸 차례**다. 넓은 칸(`wideFields`)이 있는 족(안전띠 SLEN · 질량 MASS)의 줄은 두 가지로
// 읽힐 수 있고, 갈리면 넓은 칸 **뒤** 칸(안전띠 N3 · N4 · 질량 PID)이 다르다.
//   manual — 설명서 칸(넓은 칸은 실수 폭 `realFieldWidth` — 표준·i10 16 · long 20, 나머지는 정수 폭 `fw`. Vol_I 19315-19316 ·
//            19353-19354). 고정폭 줄은 **늘 열로** 자르고 **늘 이것이 primary** 다 — LS-DYNA 가 읽는 칸이고 카드 폭 뒤 글자는 읽지 않는다
//   plain  — 모든 칸을 정수 폭으로(설명서와 다르게 쓴 줄 — 이 리포의 옛 픽스처 · 손으로 쓴 덱). 넓은 칸이 없는 족은 manual 과 같다
// 콤마 자유형식은 콤마 토큰 하나가 읽기다(manual = plain = 토큰, 열 자리 없음). 꼬리 `$…` 주석과 꼬리 공백은 칸을 자르기 전에 뺀다.
// ★manual 의 깨끗함(`manualClean`)은 **소비자가 쓰는 칸만** 본다 — EID · PID · 절점 칸(카드 안). 카드 폭 뒤 글자(「belt left 1」 ·
//   「mass on lid」)와 쓰지 않는 칸의 빈칸(SLEN 「- 1.5」 · MASS 「1.0 E-03」)은 manual 을 흐리지 않는다. 2026-11-08 전엔 줄 전체의
//   칸을 보아 깨끗하지 않으면 공백 토큰이 manual 을 갈음했다 — 꼬리 글이 붙은 안전띠 줄의 N4 를 버려 `cleanup-nodes` safe 가
//   쓰는 절점을 지웠고(rc 0) 질량 줄을 버렸다. 공백 토큰은 이제 읽기가 아니다(쓰는 칸에 빈칸이 끼면 그 칸은 값이 없고 번호를 제자리에
//   쓰지 못한다 — `auxManualNodesPlaceable`).
// ★다른 읽기는 정수 폭(plain)뿐이고 **그 줄을 정말 그렇게 썼을 수 있을 때만** 합집합 · 다툼 · PID 후보에 든다(재검토 R1 · R2 · R6 뒤
//   사용자 결정 2026-11-07 — 예전엔 정수꼴 SLEN 「10」 의 뒤 절반을 N3 으로 읽어 고아 절점 10 을 남기고 · 싣고 · 번호 매기기를 거절했다)
//   (a) 그 읽기가 쓰는 칸(EID · PID · 절점)이 깨끗한 정수(또는 빈 칸)다. 쓰지 않는 칸(SBRID · SLEN · MASS)의 글자는 보지 않는다
//       (2026-11-08 — 그 전엔 카드 칸 전부를 보아 정수 폭으로 쓴 줄의 SLEN 「- 1.5」 · SBRID 「1 2」 가 그 읽기를 버려 safe 가 진짜 N3 을
//       지웠다 · rc 0)
//   (b) 줄의 끝(꼬리 공백 · `$…` 주석을 뺀)이 정수 폭 카드 폭(`card1Fields` × fw — 질량 32열 · 안전띠 64열, i10 40 · 80열) 안이다 —
//       그 뒤에 글자가 있으면(질량의 33-40열 PID · 안전띠의 65-72열 N4) 설명서 칸으로 쓴 줄이다. 설명서 카드 폭(질량 40 · 안전띠 72열,
//       i10 46 · 86열) 뒤 꼬리 글은 보지 않는다 — LS-DYNA 가 읽지 않으니 설명서 꼴의 증거가 아니다(2026-11-08 — 그 전엔 정수 폭으로 쓴
//       줄 뒤 꼬리 글 「        belt left 1」 이 그 읽기를 버려 safe 가 진짜 N3 을 지웠고(rc 0) · 「mass on lid」 가 고른 PID 의 질량을 버렸다)
//   (c) 안전띠는 N3 > 0 ⟺ N4 > 0(Vol_I 160381 — N4 는 N3 이 있을 때만, 그때는 반드시). 단 manual 의 넓은 칸(SLEN)에 빈칸이 끼면
//       (설명서 꼴로 쓴 줄이 아닐 수 있다 — 정수 폭으로 쓴 「0.5」 와 N3 이 SLEN 자리에 함께 든다) 보지 않는다
//   (d) 질량은 그 읽기의 MASS 칸이 비지 않았다(MASS 가 빈 질량 요소로 읽는 읽기는 쓴 꼴이 아니다)
//   ★규칙 (e)(칸마다 같은 꼴 — 562f1c0)는 뺐다(사용자 결정 2026-11-08 「지키는 쪽은 절대 잃지 않는다 — 넘치게 남기기 · 거절이 안전한
//   실패다」). 정수 폭 줄의 칸 하나만 맞춤이 달라도(EID 왼쪽 맞춤 `13             9     101 …`) 정수 폭 읽기를 버려 진짜 N3 을 지웠고
//   (safe rc 0) renumber 가 옛 번호를 남긴 줄을 썼으며, 그렇게 쓴 질량 줄을 버렸다. 그 대가로 칸마다 맞춤이 다른 설명서 꼴 i10 줄은
//   넘치게 남기고 번호 매기기를 거절한다(드물다 — 실제 덱은 고르게 오른쪽 맞춤이다)
// 쓰는 법 — 지키는 쪽(절점을 남기거나 싣는 쪽 · 지운 절점 보고 · 이월 적용의 나눠 쓴 절점)은 든 읽기의 **합집합**, 번호를 제자리에
// 바꿔 쓰는 쪽은 manual 의 열 자리에 쓰되 manual 이 깨끗하지 않거나 줄이 **모호하면 거절**한다(`auxNodesDisputed` 가 덱에 있는
// 절점을 말할 때).
struct AuxCardCut {
    std::vector<std::string> f;     // 칸 차례대로
    std::vector<size_t> col;        // 칸마다 시작 열(0-기반) — 비었으면 열 자리가 없는 줄(콤마 자유형식)
    std::vector<size_t> width;      // 칸마다 폭
};
struct AuxCardReadings {
    bool comma = false;               // 콤마 자유형식 — manual · plain 은 콤마 토큰(열 자리 없음)
    AuxCardCut manual;                // 설명서 칸 — primary
    bool manualClean = false;         // 소비자가 쓰는 칸(EID · PID · 절점 칸)에 안 공백이 없다(콤마 줄은 칸마다)
    AuxCardCut plain;                 // 정수 폭 칸
    size_t contentLen = 0;            // 줄의 끝 — 꼬리 `$…` 주석 · 꼬리 공백을 뺀 길이
    size_t commentAt = std::string::npos;   // `$` 주석이 시작하는 열(0-기반 · 없으면 npos) — 번호를 쓸 칸과 겹치면 제자리가 없다
    bool plainAlt = false;            // plain 이 위 규칙 (a)-(d)를 지켜 다른 읽기로 든다
};
AuxCardReadings auxCardReadings(const AuxElementCard& a, const std::string& line, int fw);

// 하나로 읽는다면 — manual(콤마 줄은 콤마 토큰)
const std::vector<std::string>& auxPrimaryFields(const AuxCardReadings& r);
// 칸으로 읽지 못한 줄 — 설명서 칸의 쓰는 칸(EID · PID · 절점)에 빈칸이 끼고 정수 폭 읽기도 들지 않는 줄(공백으로만 가른 줄
// `13 9 101 102 …` 등). 그 칸은 값이 없다(공백 토큰은 읽기가 아니다). 정수 폭 읽기가 들면(i10 정수 폭 줄의 긴 번호가 설명서 칸 경계를
// 걸친다) 그 읽기가 쓰는 칸을 다 읽으니 읽은 줄이다 — 두 읽기의 합집합을 쓴다(여섯째 검토 S1 — 예전 판정 `!manualClean` 은 그 줄도 넣어
// cleanup-nodes 의 [WARN] 이 거짓이었다). 조용히 넘기지 않는다(2026-11-08 사용자 결정) — 소비자마다 그 줄의 정수(`auxLineInts`)를 넘치게 센다: cleanup-nodes 는
// 덱의 절점 번호인 것을 지우지 않고 · restack 은 지운 절점이면 사람이 볼 줄로 올리고 · 격자 밖 걸음(이월 적용의 나눠 쓴 절점 ·
// aux_in_part)은 절점 · PID 후보로 · 번호 바닥은 그 최대까지 · extract-parts 는 고른 파트에 있을 수 있으면 거절한다(여섯째 검토 S1 —
// 그 전엔 걸음 · 바닥 · 뽑기가 그 줄의 EID · PID · 절점을 잃었다). 번호 매기기에는 쓰지 않는다(그 줄은 거절한다)
inline bool auxLineUnreadable(const AuxCardReadings& r) { return !r.manualClean && !r.plainAlt; }
// 그 줄의 정수 전부 — `$` 주석 앞 · 8칸 · 10칸 · 공백(콤마) 토큰(`deckscan::harvestInts`)에 더해 **읽기마다 칸 안의 토큰**(설명서 칸 ·
// 정수 폭 칸을 공백으로 가른 것)까지 · 실수 표기는 버린다 · 양수만(정렬 · 유일). 칸 안 토큰은 칸 경계에 붙은 번호(오른쪽 맞춤 N3 103 과
// 왼쪽 맞춤 N4 104 가 붙은 「103104」)와 글자가 섞인 칸(「104 LH b」 · 질량 PID 칸 「9 lid」)의 번호를 칸이 가른다 — 줄 토큰만 보면 그
// 번호를 잃었다(여섯째 검토 t_tailtext — cleanup-nodes safe 가 104 · 103 을 지웠다 · rc 0)
std::vector<int> auxLineInts(const AuxCardReadings& r, const std::string& line);
// 칸 차례로 나눈 줄 하나가 말하는 절점(`nodeSkip` · `nodeSkip2` 구간의 양수, 칸 차례대로)
std::vector<int> auxNodesOf(const AuxElementCard& a, const std::vector<std::string>& f);
// 지키는 쪽 — primary 와 든 다른 읽기의 절점 합집합(정렬 · 유일)
std::vector<int> auxNodesUnion(const AuxElementCard& a, const AuxCardReadings& r);
// 합집합에서 `base` 읽기(manual 이나 primary)의 절점을 뺀 것(정렬 · 유일) — 든 다른 읽기만 말하는 절점
std::vector<int> auxNodesAlt(const AuxElementCard& a, const AuxCardReadings& r, const std::vector<std::string>& base);
// 갈림 — 합집합 가운데 manual 에 없는 절점(정렬 · 유일). 번호를 manual 의 열 자리에 바꿔 쓰는 쪽이 본다 — 그 절점이 덱에 있으면
// 줄이 모호하다
std::vector<int> auxNodesDisputed(const AuxElementCard& a, const AuxCardReadings& r);
// 확실한 절점 — 든 읽기가 **다** 말하는 절점(정렬 · 유일 — 다른 읽기가 없으면 manual 의 절점). 되읽기는 이것이 덱에 다 있어야 한다.
// 칸으로 읽지 못한 줄(`auxLineUnreadable`)은 없다(열 자리의 값은 공백으로 가른 번호의 조각일 수 있다 — 다 아래 「한 읽기만」 이다)
std::vector<int> auxNodesSure(const AuxElementCard& a, const AuxCardReadings& r);
// 한 읽기만 말하는 절점 — 합집합 − 확실(정렬 · 유일). 지키는 쪽은 덱에 있으면 남기고 싣고, 되읽기는 입력 덱에 있던 것만 잰다 — 갈리는
// 줄의 한 읽기는 덱에 없는 번호를 말할 수 있다(정수 폭으로 쓴 i10 줄을 설명서 칸으로 자르면 N4 칸에 N4 의 끝 네 자리가 든다 · 11-08)
std::vector<int> auxNodesUnsure(const AuxElementCard& a, const AuxCardReadings& r);
// manual 에 번호를 제자리에 쓸 수 있는가 — 콤마 줄이 아니고 manual 의 쓰는 칸이 깨끗하며 절점 칸이 비었거나 정수이고, 번호를 쓸
// (양수인) 절점 칸이 `$` 주석과 겹치지 않는다(줄 가운데 주석은 설명서 문법이 아니다 — 겹친 칸에 쓰면 주석을 덮는다 · 0 은 쓰지 않는다)
bool auxManualNodesPlaceable(const AuxElementCard& a, const AuxCardReadings& r);
// 카드 안 `cardLine` 째 줄(0 = Card 1)이 옵션 카드의 절점 줄이면 그 절점 칸(차례 — 8칸 표), 아니면 nullptr
const std::vector<int>* auxOptNodeFields(const AuxElementCard& a, int cardLine);
int auxOptTableWidth(int fw);
// 옵션 카드 줄의 절점 읽기 — Card 1(`auxCardReadings`)과 같은 갈래(3차 5판 L-14 · 예전엔 칸이 어긋난 줄을 공백 토큰 차례로만 읽었다).
//   sure — 8칸 표(칸 폭 10 · long 20)로 자른 절점 칸의 양수(LS-DYNA 가 읽는 칸 · 콤마 줄은 콤마 차례)
//   alt  — 다른 읽기만 말하는 절점: 공백 토큰 차례(`deckscan::cardFields` — 칸이 어긋난 줄)의 값, 절점 칸을 칸으로 못 읽으면(칸 안에
//          빈칸 · 정수가 아닌 글자) 그 줄의 정수 전부(넘치게 센다 — 지키는 쪽만). sure 에 든 것은 뺀다
//   unreadable — 절점 칸 하나라도 칸으로 못 읽었다(콤마 줄은 아니다)
struct AuxOptNodeReadings {
    std::vector<int> sure, alt;
    bool unreadable = false;
};
AuxOptNodeReadings auxOptNodeReadings(const AuxElementCard& a, int cardLine, const std::string& line, int fw);
// 옵션 카드 줄의 절점 — sure ∪ alt(정렬 · 유일). 절점 줄이 아니면 비었다
std::vector<int> auxOptNodesOf(const AuxElementCard& a, int cardLine, const std::string& line, int fw);
// 옵션 카드 줄의 절점(보 `_WARPAGE` 의 SN · `_ELBOW` 의 MN)을 제자리에 바꿔 쓸 수 있나 — 콤마 줄이 아니고, 번호가 있는 칸마다 칸
// 글자가 정수 하나이며, `$` 주석이 그 칸 안에서 시작하지 않는다(칸에 새 번호를 쓰면 주석 머리 `$` 를 덮어 뒤 글자가 다음 칸의 값이
// 된다). 절점 줄이 아니면 true
bool auxOptNodesPlaceable(const AuxElementCard& a, int cardLine, const std::string& line, int fw);
// PID 후보 — primary 읽기의 PID 먼저(언제나), 든 다른 읽기가 다른 PID 를 말하면 그것도(양수만 · 유일).
// PID 칸이 없는 족은 비었다
std::vector<int> auxPidsOf(const AuxElementCard& a, const AuxCardReadings& r);

// 격자 리더(`KFileReader`)가 키워드 줄에서 뽑는 이름 — 0열이 `*` 이고 그다음이 글자인 줄만, `*` 뒤 영숫자 · `_` · `-` 를 대문자로 모은다
// (폭 접미사 `%` · `+` 와 공백에서 멈추고, 이름 끝에 붙은 `-` — 표준 폭 접미사 — 는 뗀다). 키워드 줄이 아니면 빈 글이다. 리더의 분기(`KFileReader::extractKeyword`) ·
// `gridReaderReadsKeyword` · 원본을 따라 쓰는 쓰기(`KFileWriter`)가 이 하나를 쓴다 — 쓰기가 제 토큰(공백까지)으로 블록을 가르던 때는
// `*NODE%` 블록을 리더는 읽고 쓰기는 못 알아봐, 그대로 베낀 블록 뒤에 메시에서 한 번 더 썼다(절점 · 솔리드가 두 번 · 2026-11-21)
std::string gridReaderKeywordName(const std::string& keywordLine);

// `KFileReader` 가 메시에 담는 요소 키워드인가 — 그 리더의 키워드 분기(`KFileReader::parseFile`)와 **같은 판정**이다
// (키워드 토큰도 그 리더처럼 `*` 뒤 영숫자 · `_` · `-` 를 대문자로 모은다).
//   담는다 — `*ELEMENT_SOLID`·`_SOLID_TITLE`·`*ELEMENT_TSHELL`·`_TSHELL_TITLE`(맨 이름 그대로) · `*ELEMENT_SHELL` 로
//            시작하고 `parseElementKeyword` 가 줄 수를 확정하는 셸 변형 · ★옵션 변형(`gridVariantKeyword` — 2026-12-04 · D17)
//   안 담는다 — 옵션을 모르는 변형 · COMPOSITE 를 다른 옵션과 쌓은 변형(`*ELEMENT_SHELL_COMPOSITE_OFFSET` 따위)
// 왜 있나 (2026-11-07). 격자 밖 걸음이 「parseElementKeyword 가 supported 면 리더가 담는다」고 보아 그 변형을 아무도 세지
// 않았다 — 번호 바닥(`id_floor` · 조각 삽입 · 이월 적용)이 그 EID 를 몰랐다. 리더 분기가 바뀌면 이것도 바꾼다
// (`tests/test_DeckContract.cpp` 가 키워드마다 리더로 읽어 대조한다). 2026-12-04 전엔 솔리드 · 두께 셸의 옵션 변형(`_ORTHO` · `_DOF` ·
// `_H20` … · `*ELEMENT_TSHELL_BETA`)과 COMPOSITE 계열을 담지 않아 그 파트가 메시에 없었다(3D 뷰어가 「있다」 고만 알리고 그리지 못했다)
bool gridReaderReadsKeyword(const std::string& keywordLine);

// 리더가 메시에 담는 격자 키워드 가운데 **옵션 변형**인가(2026-12-04 · D17 사용자 결정 「리더 전체 확장」).
//   솔리드 — `_TITLE` 아닌 옵션(`_ORTHO` · `_DOF` · 절점 수 옵션 `_H20` · `_T15` · `_P21` · `_H27` · `_P40` · `_H64` · `_T20` · 변환 옵션
//            `_TET4TOTET10` · `_H8TOH20` · `_H8TOH27` · `_H8TOH64` · 쌓은 옵션 `_ORTHO_DOF` …)
//   두께 셸 — `_BETA` · `_COMPOSITE`        셸 — `_COMPOSITE` · `_COMPOSITE_LONG`(다른 옵션과 쌓지 않은 것)
// 리더는 그 요소를 메시에 담고 블록 키워드와 절점 카드 뒤 덧카드 원문을 `Mesh::elementVariants` 에 둔다 — 쓰는 쪽은 그 키워드 · 덧카드째
// 되쓴다(맨 `*ELEMENT_SOLID` 로 쓰면 ORTHO 방향 · DOF 스칼라 절점 · BETA · 층이 사라진다). 맨 이름과 셸의 다른 변형(`_THICKNESS` ·
// `_OFFSET` · `_DOF` … — 예전부터 담았고 쓰는 쪽이 블록을 줄째 옮긴다)은 변형이 아니다
bool gridVariantKeyword(const std::string& keywordLine);

// COMPOSITE 계열(셸 `_COMPOSITE` · `_COMPOSITE_LONG` · 두께 셸 `_COMPOSITE`)의 층 카드인가 — Card 1 뒤 데이터 줄의 넷째 칸(10 칸 표 ·
// long 이면 20 칸 · 콤마 줄은 넷째 토큰)이 0 이거나 비었다(Vol_I 162317 · 162354 · 165336-165337 「The fourth field must be zero or blank to
// be interpreted as a Card 6」). 넷째 칸이 0 이 아닌 줄은 다음 요소의 Card 1 이다 — Card 1 의 그 자리는 절점 N2 · N3 이다. 다만 그 줄이
// Card 1 꼴(정수 칸 폭으로 자른 EID · PID · N1-N4 가 모두 양의 정수. N4 만 0 이거나 고정 칸에서 빈 삼각형도)이 아니면 층 카드로 읽는다(넷째 칸에 MID2 를
// 둔 설명서 밖 덱 — 층 줄을 요소로 읽어 진짜 요소를 덮지 않는다). 빈 줄 · 주석은 층 카드가 아니다(부르는 쪽이 거른다)
bool compositePlyLine(const std::string& line, int intFw);

// 덱 줄의 COMPOSITE 블록(쌓지 않은 꼴)이 층 카드로 가리키는 MID 전부 — `_COMPOSITE` 는 칸 1 · 5(MID1 · MID2), `_COMPOSITE_LONG` 은 칸 1
// (10 칸 표 · long 20). 파트 MID 와 다를 수 있어 「다른 파트가 안 쓰는 MID」 를 지우는 쪽(matswap · matdb)이 쓰임으로 센다(D17 · 2026-12-04)
std::set<int> compositePlyMids(const std::vector<std::string>& lines, int deckFw = 0);   // deckFw — 머리 없는 인클루드면 주 덱의 폭(0 이면 줄에서)

// COMPOSITE 층 카드 한 줄의 층(적분점)들 — `_COMPOSITE` 는 (칸 1 MID1 · 칸 2 THICK1) · (칸 5 MID2 · 칸 6 THICK2), `_COMPOSITE_LONG` 은
// (칸 1 · 칸 2) 하나(10 칸 표 · long 20 — Vol_I 162317 · 162354). MID 가 0 · 빈 칸 · -1(빠진 층)인 층은 빼고, 못 읽은 두께는 NaN ·
// 못 읽은 MID(`&변수` · 글자)는 0 이다(두께는 센다 — 예전엔 그 층이 통째로 빠져 두께 · 질량이 말없이 줄었다. 2026-12-25).
// 셸 COMPOSITE 의 두께는 층 두께의 합이고(설명서 「The thickness of each shell is the summation of the integration point thicknesses」)
// 층 MID 가 파트 MID 를 덮는다(「these values overrule values specified elsewhere」) — warpage · hfdamp 가 같이 쓴다(2026-12-04)
struct CompositePly { int mid = 0; double thick = 0.0; double angle = 0.0; };   // angle — B(재질 각 · 도), 못 읽으면 NaN
std::vector<CompositePly> compositePlies(const std::string& plyLine, int intFw, bool longForm);

// ── 격자 리더가 메시에 담지 않는 `*ELEMENT_*` 카드 ──────────────────────────
//
// 왜 있나 (2026-11-07). `KFileReader` 는 격자 족(솔리드 · 셸 · 티쉘)의 키워드만 메시에 담는다(`gridReaderReadsKeyword`).
// 보 · 이산 · 질량 · 안전띠 · 플롯 요소, 줄 수를 모르는 변형(COMPOSITE 를 다른 옵션과 쌓은 꼴 · `*ELEMENT_INERTIA` · 모르는 옵션 …)은
// 메시에 없다 — 그래서 번호 바닥이 그 EID 를 몰랐고(11-07 답신은 「바닥은 빔 · 이산 · 질량까지 센다」고 했다), 이월 적용은 그 요소가
// 쓰는 절점을 몰랐다. (솔리드 · 티쉘 옵션 변형 `_ORTHO` · `_DOF` · `_H20` … · `*ELEMENT_TSHELL_BETA` · COMPOSITE 는 2026-12-04 · D17 부터
// 리더가 담아 이 걸음이 건너뛴다.)
// 두 소비자(바닥 `nonGridElementMaxId` · 이월 적용의 나눠 쓴 절점)가 이 **한 걸음**을 쓴다.
//   known  — 칸 자리와 카드 줄 수를 안다. 카드마다 한 번(Card 1 줄 — 옵션 카드에 절점이 있으면 카드 끝에서) · EID · PID(없으면 0) · 절점 칸
//            · 격자 밖 족 — `auxElementCard` 가 안다(절점은 읽기 전부의 합집합 · PID 는 후보 전부 — 위 「읽기들」)
//            · 리더가 안 읽는 격자 변형 — 줄 수가 PID 에 달리지 않을 때만 · `elementCardSpan` 의 절점 줄 전부(D17 뒤로는 거의 없다 —
//              리더가 옵션 변형을 담는다)
//   요소가 아닌 카드(`hasEid=false` — `*ELEMENT_MASS_PART(_SET)`)는 넘기지 않는다(EID · 절점 칸이 없다 — PID 는 IdRefs 가 본다)
//            · 칸으로 읽지 못한 Card 1(`auxLineUnreadable` — 공백으로 가른 줄)은 그 줄의 정수 전부를 절점 · PID 후보로 넘치게 센다
//              (`unreadable` · `ints` — 바닥은 그 최대까지 · 2026-11-08 여섯째 검토 S1)
//   !known — 칸 자리나 카드 줄 수를 모른다. **데이터 줄마다** 한 번 · 그 줄의 첫 칸을 EID 로 넘치게 센다(바닥은 높아질
//            뿐 낮아지지 않는다). 모르는 옵션의 솔리드 변형 · COMPOSITE 를 쌓은 꼴이 여기 든다
// 빈 줄은 카드 안에서만 카드다(격자 카드와 같은 규칙) · 주석은 건너뛴다.
struct NonGridElementCard {
    std::string keyword;        // 대문자 · 접미사 뗌
    size_t line = 0;            // 그 카드(또는 줄)의 0-기반 줄
    bool known = false;
    int eid = 0;
    int pid = 0;                // known 이고 PID 칸이 있을 때만 — 하나로 읽은 PID(`auxPrimaryFields`)
    std::vector<int> pids;      // known 일 때 PID 후보 전부 — 넓은 칸 뒤 PID(질량)는 읽기마다 다를 수 있다(`auxPidsOf` · 격자 변형은 pid 하나)
    std::vector<int> nodes;     // known 일 때만 — 양수인 절점 칸. 격자 밖 족은 읽기 전부의 합집합(`auxNodesUnion`)
    bool unreadable = false;    // 격자 밖 족의 Card 1 을 칸으로 읽지 못했다(`auxLineUnreadable`) — 아래 ints 가 nodes · pids 에도 들었다
    std::vector<int> ints;      // unreadable 일 때 그 줄의 정수 전부(`auxLineInts`) — pids(PID 칸이 있는 족) · nodes 에 더했고 바닥은 그 최대까지
};
void forEachNonGridElementCard(const std::vector<std::string>& lines,
                               const std::function<void(const NonGridElementCard&)>& f);
// 그 줄들의 격자 밖 요소 EID 최대값(없으면 0) — `ModelAssembler::idMaxima` 의 바닥. 칸으로 읽지 못한 줄은 그 줄의 정수 최대까지
// (EID 를 모른다 — 바닥은 높아질 뿐이다 · 예전엔 `900 2 101 102 103` 이 elem_start 를 901 이 아니라 2 로 냈다)
int nonGridElementMaxId(const std::vector<std::string>& lines);
// 그 줄들의 격자 밖 요소가 쓰는 PID 최대값(없으면 0) — `*PART` 카드가 없는 덱에서도 새 파트 번호가 쓰이는 PID 를 피하게(칸으로 읽은 줄만)
int nonGridElementMaxPid(const std::vector<std::string>& lines);
// 스칼라 절점(`*NODE_SCALAR` · `_VALUE` — 보 `_WARPAGE` 의 SN 이 가리킨다)의 NID 최대값(없으면 0). 스칼라 절점 번호는 `*NODE` 의
// 번호와 겹치면 안 된다(Vol_I 214757 「unique relative to other nodes」) — 새 절점 번호의 바닥이 그 위여야 한다(리더는 `*NODE` 만 담는다)
int scalarNodeMaxId(const std::vector<std::string>& lines);
// 같은 셈의 흘려 읽는 판 — 줄을 담지 않는다(700MB 덱을 담지 않는 tetremesh · meshfix 의 주 덱). 못 열면 0
int scalarNodeMaxIdFile(const std::string& path);
// 스칼라 절점 키워드인가(키워드 토큰 — 대문자 · 접미사 뗌) — `*NODE_SCALAR` · `*NODE_SCALAR_VALUE`. 데이터 줄의 칸 0 이 NID 다
bool isScalarNodeKeyword(const std::string& kw);
// `*NODE…` 블록의 데이터 줄이 무엇인가(키워드 토큰 — 대문자 · 접미사 뗌 · Vol_I 35-1 ~ 35-13) — Define 절점을 정의한다(번호 · 좌표) · ById 첫 칸이 절점 번호다
// (자유도 · 두께 · 기준 좌표 — 절점을 옮겨도 그 줄은 그대로다) · Other 첫 칸이 절점 번호가 아니다(변환 · 세트 · 허용차 · 번호 범위의 시작). 이름이 `*NODE` 로
// 시작하는지만 보면 `*NODE_TRANSFORM` 의 변환 번호를 절점 번호로 읽는다(2026-12-26)
enum class NodeRows { Other, Define, ById };
NodeRows nodeRows(const std::string& kw);

// 한 키워드 아래 쌓인 섹션 묶음 한 벌의 데이터 줄 수(묶음마다 오는 `_TITLE` 제목 줄은 뺀다) — 모르면 -1(StepForge `card_set_rows`). base 는 `_TITLE` 을 뗀 이름, card1 은 그 묶음의
// Card 1(고정폭 · 쉼표), w 는 칸 폭(10 · 20). 번호 훑기(ModelAssembler `cur_sectionBlocks`)와 리더(`*SECTION_SHELL` 의 T1)가 같이 쓴다
int sectionSetRows(const std::string& base, const std::string& card1, int w);

// *SECTION_SOLID 의 ELFORM → 절점 수. 고차 정식이 아니면 0.
// Vol_I 228671-228677: 23=20절점, 24=27, 25=21, 26=15, 27=20(cubic tet), 28=40, 29=64.
int solidNodesFromElform(int elform);

// ── 카드 한 장의 줄 수 + **절점 칸이 어디인가** ─────────────────────────────
// 왜 공용인가 (2026-10-11). 이 사다리(고차 정식 → `solidCardLines`, 구 포맷 → 한 줄,
// 그 밖 → Card 1 + Card 2)는 `src/assembly/ModelAssembler.cpp` 의 `ecBuildIndex` **안에만**
// 있었다. `cleanup-nodes` 는 절점 참조를 세려면 **같은 판정**이 필요하다 — 베끼면 둘이 갈리고,
// 갈리면 한쪽이 '연결 줄' 로 본 줄을 다른 쪽이 'Card 1' 로 읽어 절점 참조를 통째로 놓친다.
// 그러면 **쓰이는 절점이 지워진다.** 그래서 베끼지 않고 여기로 옮겼다.
//
// ⚠ 표준 포맷의 Card 1 에는 **절점이 없다** — EID·PID 뿐이고 절점은 Card 2 부터다
// (163572-163667). 절점이 Card 1 에 있는 것은 구 포맷(164121-164158) 과 셸·티쉘뿐이다.
// 그래서 '첫 줄의 칸 2 부터가 절점' 이라고 뭉개면 솔리드에서 전부 틀린다.
struct ElementCardSpan {
    int lines = 1;          // 카드 전체 데이터 줄 수(두께·재질축 등 고정 추가 카드 포함)
    int nodeFirst = 0;      // 절점 칸이 시작하는 **카드 안 줄 번호**(0 = 카드 첫 줄)
    int nodeLines = 1;      // 그 줄부터 **몇 줄**이 절점 칸인가
    int nodeFieldSkip = 2;  // `nodeFirst` 줄에서 절점이 시작하는 칸 번호
};

// card1Fields  : 카드 첫 줄을 칸으로 나눈 것(칸 0=EID, 1=PID).
// pidNodeCount : 그 PID 요소의 절점 수(모르면 0) — *PART → *SECTION_SOLID 의 ELFORM.
ElementCardSpan elementCardSpan(const ElementKeywordInfo& info,
                                const std::vector<std::string>& card1Fields,
                                int pidNodeCount);

// 솔리드 카드 줄 수 = Card 1(1줄) + 노드 카드 ceil(nodes/10) + 고정 추가 카드.
// Card 3 은 "Include as many of this card as needed"(163632-163634)라 10 칸씩 반복한다.
int solidCardLines(int nodes, int extraCards);

// ★절점 수 옵션이 없는 `*ELEMENT_SOLID` 카드가 적은 절점 수를 **카드 꼴**로 센다(2026-12-26 · 미룬 결함 52 ~ 54).
//   그 수는 *PART → *SECTION_SOLID 의 ELFORM 이 정하는데, 나눈 덱에서는 섹션이 다른 파일에 있다. 한 파일만 읽는 쪽(인클루드 조각 · 섹션을 뺀 주 덱)은
//   ELFORM 을 몰라 둘째 절점 줄(N11 …)을 다음 요소의 Card 1 로 읽었다 — 없는 파트의 요소가 생기고(rc 1 의 까닭이 틀렸다) 그 줄이 고아로 남은 덱이
//   나갔다(rc 0). 카드는 제 꼴로 말한다: Card 1 은 양의 정수가 **둘뿐**인 줄이고 다음 Card 1 까지가 절점 줄이다(ORTHO · DOF 의 덧카드는 뺀다). 마지막 말고는
//   열 칸이 다 차므로 절점 수 = 10 x (줄 - 1) + 마지막 줄의 찬 칸이고, 15 · 20 · 21 · 27 · 40 · 64 만 센다.
//   절점 줄이 하나인 카드(열 절점까지)가 있거나 카드마다 수가 다른 파트는 넣지 않는다 — 한 파트의 ELFORM 은 하나라 그런 덱은 단정하지 않는다.
//   ★쓰는 쪽은 **ELFORM 을 찾지 못한 파트에만** 쓴다. 섹션이 있으면 그것이 정한다(ELFORM 1 에 20 절점 카드를 적은 덱은 틀린 덱이고, 그렇게 말해야 한다)
class SolidCardNodeCounter {
public:
    void keyword(const std::string& line, int deckFw);   // 키워드 줄마다
    bool active() const { return on_; }                  // 지금 블록의 데이터 줄을 받나
    void data(const std::string& line);                  // 그 블록의 데이터 줄마다(주석 · 빈 줄은 빼고)
    std::map<int, int> counts() const;                   // 넣은 데까지 — PID → 절점 수
private:
    void close();
    bool on_ = false;
    int fw_ = 8, extra_ = 0, pid_ = 0;                   // pid_ — 열린 카드의 파트(0 = 열린 카드가 없다)
    std::vector<std::string> rows_;                      // 열린 카드의 Card 1 뒤 줄(used_ 개)
    size_t used_ = 0;
    std::map<int, int> nodes_;                           // PID → 절점 수(-1 = 단정하지 않는다)
};

}  // namespace KooRemapper
