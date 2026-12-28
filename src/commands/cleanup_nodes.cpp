// 아무도 참조하지 않는 절점을 찾아 보고하고(기본) 지운다 — 숫자를 긁지 않고 **키워드별로** 읽는다
//
// 왜 이 op 이 KooRemapper 안에 있어야 하나 (요청서 2026-10-10 §1).
// 요청자는 밖에서 한 번 시도했고 **실패했다** — "비-`*NODE`/`*ELEMENT_` 줄에서 8칸·10칸·공백
// 분리로 숫자를 전부 긁었더니 118,568개 전부가 참조됨으로 나왔다."
//
// ★그 실패의 원인은 '숫자를 긁은 것' 자체가 아니다. **`*SET_NODE_*` 블록까지 긁은 것**이다.
// 덱에는 보통 '전체 절점' 세트가 있고, 그 블록은 **모든 절점 ID 를 글자 그대로 담는다.**
// 그것을 참조로 세면 고아가 사라진다. 그래서 여기서는
//   · `*SET_NODE_*` 의 멤버십은 **참조로 세지 않고** 대신 세트를 **정리(prune)** 한다.
//   · 다만 **그 세트를 이름하는 키워드**(CNRB·SPC·하중…)가 있으면 멤버를 전이로 **남긴다**
//     — 요청서의 CNRB 71건이 정확히 이 경로다(CNRB 는 절점을 NSID 로 가리킨다).
//
// **"안전" 의 뜻** — '내가 이해한 것만 지운다'. 우리가 모르는 키워드가 삭제 후보와 같은 정수를
// 칸에 갖고 있으면 **남기고 `unknown_keyword_kept` 에 적는다**(거절이 아니라 보고).
// 그러므로 안전을 만드는 것은 `keep_referenced_by` 목록이 아니라 **모르는 키워드 전수 훑기**다.
// 목록은 "이건 추측이 아니다" 를 말하고 `mode: force` 에서 갈라진다.
//
// **`*INCLUDE` 를 읽는다.** 안 읽으면 인클루드가 쓰는 절점을 고아로 보고 지운다 — 조용하고
// 치명적이다. `safe` 는 못 읽은 인클루드가 하나라도 있으면 **쓰지 않는다**(rc=1).
//
// 패스 구성(2.32GB 덱 전제 — 문자열로 모으지 않는다):
//   0) *SECTION_SOLID ELFORM + *PART(섹션이 없으면 요소 카드의 꼴) → PID 별 고차 절점 수(카드 줄 수 판정에 필요)
//   1) 정의·요소 참조·키워드 정수·세트 멤버십 + bbox(전)
//   2) bbox(후)
//   3) 덱 재작성(쓰기 모드만)
//   4) 되읽기 검증 — 산출 덱의 '참조하는데 없는 절점' 이 0 인지 **스스로** 찍는다
//
// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/cleanup-nodes]]

#include "parser/IncludeClosure.h"   // 인클루드를 찾는 규칙 — 정본(흘려 읽기는 그대로)
#include "cleanup_nodes.h"

#include "assembly/ModelAssembler.h"   // solidSectionElforms — *SECTION_SOLID 묶음 읽기의 정본
#include "cli/ConsoleOutput.h"
#include "util/MidNodeOrder.h"   // 옛 차례 10 절점 사면체 경고
#include "parser/CardFields.h"
#include "parser/DeckScan.h"
#include "parser/DeckWriter.h"
#include "parser/ElementCardLayout.h"
#include "parser/PartCards.h"   // 파트 카드 걸음(제목 · SECID)
#include "util/YamlComment.h"
#include "util/YamlUnknownKey.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <iomanip>
#include <limits>
#include <map>
#include <set>
#include <sstream>
#include <string>
#include <vector>

using KooRemapper::ConsoleOutput;
using namespace KooRemapper::cards;      // NOLINT(google-build-using-namespace)
// 덱을 **블록으로 걸어가는** 규칙은 `parser/DeckScan.h` 한 곳이다 —
// `extract-parts` 가 같은 것을 전부 필요로 해서 여기 사본을 거기로 옮겼다.
using namespace KooRemapper::deckscan;   // NOLINT(google-build-using-namespace)

namespace {

// ─────────────────────────────────────────────────────────────────────────────
// 작은 보조
// ─────────────────────────────────────────────────────────────────────────────

// YAML 값 하나 — 주석을 떼고(따옴표 안 ' #' 은 값) 감싼 따옴표를 벗긴다(공통 규칙 · util/YamlComment.h).
// 예전엔 줄 전체에서 주석을 먼저 떼고 따옴표만 벗겨, 따옴표가 값 맨 앞이 아니라 따옴표 안 ' #' 을 주석으로 봤다(2026-12-02)
std::string yamlValue(const std::string& s) {
    return KooRemapper::yamlDecodeQuotedScalar(trim(KooRemapper::yamlStripComment(s)));
}

// ─────────────────────────────────────────────────────────────────────────────
// `*SET_NODE_*` 변종 분류
// ─────────────────────────────────────────────────────────────────────────────
//
// ─────────────────────────────────────────────────────────────────────────────
// 설정
// ─────────────────────────────────────────────────────────────────────────────

struct Opts {
    std::string model, output, reportPath;
    std::string solved;                     // DeckFile::solved 와 같다
    std::string mode = "report";            // report(기본) | safe | force
    std::vector<std::string> keepKeywords;
    bool pruneSets = true;
    bool verify = true;
};

// 요청서의 다섯. `*` 를 뺀 접두사로 맞춘다 — `BOUNDARY_SPC_NODE` 는 `_ID` 변종도 잡는다.
const char* kDefaultKeep[] = {
    "CONSTRAINED_NODAL_RIGID_BODY",
    "BOUNDARY_SPC_NODE",
    "DATABASE_HISTORY_NODE",
    "CONSTRAINED_EXTRA_NODES",
    "INITIAL_VELOCITY_NODE",
};

// ─────────────────────────────────────────────────────────────────────────────
// 훑기 결과
// ─────────────────────────────────────────────────────────────────────────────

struct Scan {
    std::vector<int> definedMain;      // **주 덱**이 정의한 절점(지울 수 있는 것은 이것뿐)
    std::vector<int> definedAll;       // 인클루드까지 합친 정의
    // 스칼라 절점(`*NODE_SCALAR` · `_VALUE` — 보 `_WARPAGE` 의 SN1 · SN2 가 가리킨다). `*NODE` 줄이 아니라 지울 후보가 아니고, 되읽기의
    // 「정의된 절점」 에 든다(번호는 `*NODE` 와 겹치지 않는다 — Vol_I 214757)
    std::vector<int> definedScalar;
    std::vector<int> byElement;        // 요소가 쓰는 절점(보 족은 든 읽기가 다 말하는 절점 — `auxNodesSure`)
    // 보 족 줄의 **한 읽기**만 말하는 절점(넓은 칸 뒤 — 설명서 칸 · 정수 폭이 갈린다, 2026-11-07 사용자 결정 「둘 다 남긴다」 ·
    // `auxNodesUnsure`). 지우지 않는다. 되읽기는 입력에 있던 것만 본다(한 읽기가 지어낸 번호는 원래 없던 절점일 수 있다)
    std::vector<int> byElementAlt;
    std::map<std::string, std::vector<int>> keepInts;      // keep 키워드 → 그 블록의 정수
    std::map<std::string, std::vector<int>> unknownInts;   // 그 밖 키워드 → 정수
    std::map<int, std::vector<int>> setMembers;            // SID → 멤버(LIST·COLUMN 만)
    std::vector<int> opaqueSetInts;                        // 못 읽는 세트 변종이 이름하는 절점
    std::vector<std::string> opaqueSetKws;
    std::vector<std::string> elemOpaqueKws;                // 줄 수를 모르는 `*ELEMENT_*` 변종
    // 칸으로 읽지 못한 보 족 줄(쓰는 칸에 빈칸 — `auxLineUnreadable`) — 그 줄의 정수(지키기만) · 「파일:줄 키워드」(2026-11-08)
    std::vector<int> unreadableAuxInts;
    std::vector<std::string> unreadableAuxLines;
    // bbox(전)
    double bmin[3] = {1e300, 1e300, 1e300};
    double bmax[3] = {-1e300, -1e300, -1e300};
    bool anyNode = false;
    // 인클루드
    std::vector<std::string> includeRead, includeMissing, includeVariant;   // 정본 닫힘(`include_closure::readPaths`)에서 채운다
    // 덱
    int fieldWidth = 8;
    bool widthDeclared = false;   // 첫 `*KEYWORD` 카드를 읽었다 — 그 뒤 카드는 폭을 정하지 않는다(2026-11-22)
};

// ─────────────────────────────────────────────────────────────────────────────
// 패스 0 — PID 별 고차 절점 수
// ─────────────────────────────────────────────────────────────────────────────
//
// *ELEMENT_SOLID 카드 **줄 수**가 이것으로 갈린다(고차 정식은 절점 카드가 여러 줄이다).
// 틀리면 연결 줄을 Card 1 로 읽어 **절점 참조를 놓치고 쓰이는 절점을 지운다.**

struct SectionMap {
    std::map<int, int> secElform;   // SECID → ELFORM(빈 칸은 0)
    std::map<int, int> partSec;     // PID → SECID
    KooRemapper::SolidCardNodeCounter shape;   // 옵션 없는 솔리드 카드의 꼴 — 섹션이 어느 파일에도 없는 파트의 절점 수
    int fieldWidth = 8;             // 덱의 정수 칸 폭 — 첫 `*KEYWORD` 카드가 정한다(패스 1 과 같다)
    bool widthDeclared = false;
};

// 주 덱과 닫힘의 파일들 — 정본이 LS-DYNA 가 읽는 차례(깊이 우선)로 낸다. 주 덱이 맨 앞이다.
// `sign` 은 `*INCLUDE +` · `-` 로 받은 폭 부호 — 흘려 읽는 쪽이 키워드 줄마다 `signedKeyword` 로 그 폭을 읽는다(2026-12-23 — 예전엔
// 주 덱 폭으로 읽어 인클루드의 요소가 쓰는 절점을 고아로 지웠다).
struct DeckFile {
    std::string path;
    char sign = 0;
    std::string solved;   // 절점 · 요소의 `&변수` 를 값으로 적은 사본(주 덱만) — 여는 것은 이것이고 말은 path 로 한다
    const std::string& opened() const { return solved.empty() ? path : solved; }
};

// 파일 하나만 훑는다 — 인클루드는 따라가지 않는다(닫힘은 정본 `include_closure::readPaths` 가 정하고 호출자가 파일마다 부른다).
// ★섹션은 한 키워드 아래 쌓인 묶음까지 읽는다(정본 `solidSectionElforms` · 2026-12-26). 예전엔 첫 묶음의 ELFORM 만 읽어, 둘째 묶음을 쓰는 20 절점 파트의
//   둘째 절점 줄을 Card 1 로 읽고 N11 · N12 를 놓쳤다 — `safe` 가 쓰이는 절점을 지웠다(rc 0)
// ★파트 카드는 정본 걸음(`part_cards::parts`)이 읽는다(2026-12-26). 예전엔 두 칸이 양수인 줄을 다 카드로 보아 「2         1」 같은 제목이 그 파트의 카드를
//   가렸다 — 20 절점 파트의 섹션을 잘못 짚어 `safe` 가 쓰이는 절점을 지웠다(rc 0)
void scanSectionsStream(std::istream& in, char sign, SectionMap& sm) {
    std::string line, kw;
    std::vector<std::string> block;   // 지금 *SECTION_SOLID · *PART 블록(폭을 말하는 *KEYWORD 줄부터) — 비었으면 다른 블록이다
    const auto endBlock = [&]() {
        if (starts(kw, "*PART")) {
            for (const auto& p : KooRemapper::part_cards::parts(block)) if (!p.layered && p.secid > 0) sm.partSec.emplace(p.pid, p.secid);
        } else {
            for (const auto& [sid, ef] : KooRemapper::solidSectionElforms(block)) sm.secElform.emplace(sid, ef);
        }
        block.clear();
    };
    while (std::getline(in, line)) {
        if (isKeywordLine(line)) {   // 1열 규칙(리더와 같다) — 들여쓴 `*` 줄은 데이터다
            endBlock();
            line = KooRemapper::include_closure::signedKeyword(line, sign);
            kw = kwBare(keywordToken(line));
            if (kw == "*END") return;   // 그 파일은 여기서 끝난다(Vol_I 179654) — 정본 닫힘과 같은 규칙
            if (KooRemapper::isKeywordCardName(kw) && !sm.widthDeclared) {
                if (const int w = KooRemapper::keywordCardDeckWidth(line); w > 0) sm.fieldWidth = w;
                sm.widthDeclared = true;
            }
            sm.shape.keyword(line, sm.fieldWidth);
            if (starts(kw, "*SECTION_SOLID") || starts(kw, "*PART")) block = {sm.fieldWidth >= 20 ? "*KEYWORD LONG=Y" : "*KEYWORD", line};
            continue;
        }
        if (!block.empty()) {
            if (isDataLine(line) || titleLines(kw) > 0 || starts(kw, "*PART")) block.push_back(line);   // 빈 제목 줄도 한 줄이다
            continue;
        }
        if (isDataLine(line)) sm.shape.data(line);
    }
    endBlock();
}

void scanSections(const DeckFile& file, SectionMap& sm) {
    std::ifstream in(file.opened());
    if (!in.is_open()) return;
    KooRemapper::yamlSkipBOM(in);   // 맨 앞 BOM 은 건너뛴다(정본 닫힘 · 주 덱 리더와 같다) — 안 떼면 첫 줄이 키워드로 안 읽힌다
    scanSectionsStream(in, file.sign, sm);
}

std::vector<DeckFile> deckFiles(const std::string& mainPath, const KooRemapper::include_closure::Closure& c) {
    std::vector<DeckFile> out{{mainPath, 0, {}}};
    for (const auto& f : c.files) out.push_back({f.path, f.sign, {}});
    return out;
}

std::map<int, int> buildPidNodes(const SectionMap& sm) {
    std::map<int, int> out;
    for (const auto& ps : sm.partSec) {
        auto it = sm.secElform.find(ps.second);
        if (it == sm.secElform.end()) continue;
        int n = KooRemapper::solidNodesFromElform(it->second);
        if (n > 0) out[ps.first] = n;
    }
    for (const auto& [pid, n] : sm.shape.counts()) {
        const auto ps = sm.partSec.find(pid);
        if (ps == sm.partSec.end() || !sm.secElform.count(ps->second)) out[pid] = n;
    }
    return out;
}

// ─────────────────────────────────────────────────────────────────────────────
// 패스 1 — 정의·참조·세트 멤버십
// ─────────────────────────────────────────────────────────────────────────────

bool matchesKeepList(const std::string& kw, const std::vector<std::string>& keep) {
    for (const auto& k : keep) {
        std::string want = "*" + upper(k);
        if (want.size() > 1 && want[1] == '*') want = want.substr(1);
        if (starts(kw, want.c_str())) return true;
    }
    return false;
}

// 파일 하나만 훑는다 — 인클루드는 따라가지 않는다(정본 닫힘의 파일마다 호출자가 부른다). `path` 는 「파일:줄」 을 댈 때만 쓴다
void scanRefsStream(std::istream& in, const std::string& path, char sign, bool isMain, const Opts& o,
                    const std::map<int, int>& pidNodes, Scan& sc, long long& paramRefLines) {
    enum class Mode { OTHER, NODE, SCALAR, ELEM, SETNODE, KEEP, TEXT };
    (void)o.model;
    Mode mode = Mode::OTHER;
    std::string kw;
    int fw = sc.fieldWidth;
    KooRemapper::ElementKeywordInfo info;
    KooRemapper::ElementCardSpan span;
    int cardRemaining = 0, cardLineIdx = 0;
    std::vector<std::string> card1;
    bool elemOpaque = false;
    bool elemComposite = false;   // COMPOSITE 계열 — Card 1 뒤 층 카드(`compositePlyLine`)가 이어진다(D17 · 2026-12-04)
    bool compositeCard1 = false;  // 그 블록에서 Card 1 을 읽었다(첫 데이터 줄은 늘 Card 1)
    // 보·질량·이산 족 — 공용 판정기의 **별도 축**이 칸 자리를 안다(헤더의 인용 참조).
    KooRemapper::AuxElementCard aux;
    int auxRemaining = 0, auxLineIdx = 0;
    SetKind setKind = SetKind::LIST;
    int setSid = 0, setDataIdx = 0, setTitleN = 0;
    bool setIncrement = false;
    std::string line;

    auto endElementCard = [&]() { cardRemaining = 0; cardLineIdx = 0; };
    size_t lineNo = 0;

    while (std::getline(in, line)) {
        ++lineNo;
        size_t g = line.find_first_not_of(" \t\r\n");
        const bool isKw = isKeywordLine(line);   // 1열 규칙(리더와 같다) — `*COMMENT` 글 속의 「  *END」 가 덱을 끝내지 않는다

        if (isKw) {
            line = KooRemapper::include_closure::signedKeyword(line, sign);
            endElementCard();
            kw = kwBare(keywordToken(line));
            fw = KooRemapper::keywordFieldWidth(line, sc.fieldWidth);
            if (KooRemapper::isKeywordCardName(kw)) {   // 첫 카드만 폭을 정한다(`deckFieldWidth` 와 같다)
                int w = KooRemapper::keywordCardDeckWidth(line);
                if (w > 0 && !sc.widthDeclared) sc.fieldWidth = w;
                sc.widthDeclared = true;
                fw = sc.fieldWidth;
                mode = Mode::TEXT;
                continue;
            }
            if (kw == "*NODE") { mode = Mode::NODE; continue; }
            if (KooRemapper::isScalarNodeKeyword(kw)) { mode = Mode::SCALAR; continue; }
            // `*INCLUDE` 계열 — 이름·경로·변환값이라 정수로 읽지 않는다. 따라가기(이름 · 찾는 차례 · 변종 · 깊이)는 정본 닫힘이
            // 맡는다. ⚠ `*INCLUDE_PATH` 는 **탐색 경로**라 「못 읽은 변종」이 아니다 — 정본도 그렇게 본다(예전에 변종으로 세어
            // `safe` 가 멀쩡한 덱을 거절했다).
            if (starts(kw, "*INCLUDE")) { mode = Mode::TEXT; continue; }
            if (kw == "*END") return;              // 그 파일은 여기서 끝난다(Vol_I 179654) — 정본 닫힘과 같은 규칙
            if (starts(kw, "*PARAMETER") || starts(kw, "*COMMENT") || kw == "*TITLE") { mode = Mode::TEXT; continue; }
            if (starts(kw, "*SET_NODE")) {
                mode = Mode::SETNODE;
                setKind = classifySetNode(kw);
                setIncrement = has(kw, "_INCREMENT");
                setTitleN = titleLines(kw);
                setDataIdx = 0;
                setSid = 0;
                if (setKind == SetKind::OPAQUE) sc.opaqueSetKws.push_back(kw);
                continue;
            }
            if (starts(kw, "*ELEMENT")) {
                info = KooRemapper::parseElementKeyword(line);
                // COMPOSITE(쌓지 않은 꼴)는 리더 · 색인과 같은 층 카드 규칙으로 읽는다 — Card 1 의 N1-N8 만 절점이다(층 카드는 MID · 두께 ·
                //   각). 예전엔 모르는 변형으로 보아 줄의 정수를 다 절점으로 세어(PID · MID 까지) 되읽기가 「요소 참조 미정의」 로 멈췄다
                elemComposite = info.dataDependent && KooRemapper::gridVariantKeyword(line);
                compositeCard1 = false;
                elemOpaque = !elemComposite && (info.family == KooRemapper::ElemFamily::NONE || !info.supported);
                aux = elemOpaque ? KooRemapper::auxElementCard(line) : KooRemapper::AuxElementCard();
                auxRemaining = 0;
                mode = Mode::ELEM;
                continue;
            }
            mode = matchesKeepList(kw, o.keepKeywords) ? Mode::KEEP : Mode::OTHER;
            continue;
        }

        if (mode == Mode::TEXT) continue;

        if (mode == Mode::ELEM) {
            // ⚠ 빈 줄도 카드 한 장으로 센다(셸 두께 Card 는 비워 둘 수 있으나 생략은 못 한다).
            //   건너뛰면 다음 요소의 Card 1 을 이 카드의 연결 줄로 삼켜 절점이 통째로 사라진다.
            const bool comment = (g != std::string::npos && line[g] == '$');
            if (comment) continue;
            // 카드 밖의 빈 줄만 건너뛴다 — 보 족 카드(auxRemaining)도 셈에 든다. 보의 옵션 카드(`_ORIENTATION` 의 VX VY VZ …)를
            // 비워 두면 그 빈 줄이 그 카드다(LS-PrePost 도 그렇게 읽는다). 예전엔 격자 셈만 보아 다음 요소의 Card 1 을 그 카드로
            // 삼켰다 — 그 요소의 절점을 아무도 안 쓴다고 보고 지웠다(rc 0 · 2026-11-07 검토).
            if (g == std::string::npos && cardRemaining == 0 && auxRemaining == 0) continue;
            if (elemOpaque && aux.supported) {
                // ★보·질량·이산 족은 **칸 자리를 안다** — 추측하지 않는다.
                //   그래서 `*ELEMENT_BEAM` 의 RT1·RR1·LOCAL 이나 `*ELEMENT_SEATBELT` 의
                //   SBRID·SLEN 을 절점으로 세지 않는다(그것들을 절점으로 세면 엉뚱한 낮은
                //   번호 절점이 영구히 남는다).
                if (auxRemaining == 0) { auxLineIdx = 0; auxRemaining = aux.lines; }
                if (auxLineIdx == 0) {
                    // 칸은 공용 판정기가 자른다 — 안전띠 SLEN 은 E16 이라 N3 · N4 가 57-72열이다(정수 폭으로 자르면 N4 를 놓쳐
                    // safe 가 쓰는 절점을 지웠다 · 2026-11-07). 줄이 두 가지로 읽혀 갈리면(정수 폭으로 쓴 안전띠 줄) **둘 다** 남긴다 —
                    // 든 읽기가 다 말하는 절점은 byElement, 한 읽기만 말하는 절점은 byElementAlt(덱에 있었던 것만 되읽기가 잰다 —
                    // 갈리는 줄의 설명서 칸은 덱에 없는 번호를 말할 수 있다 · 11-08). 되읽기 검증(verifyDeck)도 이 걸음을 쓴다.
                    const auto rd = KooRemapper::auxCardReadings(aux, line, fw);
                    for (int v : KooRemapper::auxNodesSure(aux, rd)) sc.byElement.push_back(v);
                    for (int v : KooRemapper::auxNodesUnsure(aux, rd)) sc.byElementAlt.push_back(v);
                    // 칸으로 읽지 못한 줄(쓰는 칸에 빈칸) — 그 칸은 값이 없다. 그 줄이 말할 수도 있는 절점을 지우지 않게 줄의 정수를 모은다
                    // (지키기만 — 덱의 절점 번호인 것만 남는다 · 번호 매기기 · PID 에는 쓰지 않는다). 줄은 [WARN] 으로 댄다(2026-11-08)
                    if (KooRemapper::auxLineUnreadable(rd)) {
                        for (int v : KooRemapper::auxLineInts(rd, line)) sc.unreadableAuxInts.push_back(v);
                        sc.unreadableAuxLines.push_back(path + ":" + std::to_string(lineNo) + " " + kw);
                    }
                } else {
                    // 옵션 카드의 절점 — 보 `_WARPAGE` 의 SN1 · SN2 · `_ELBOW` 의 가운데 절점 MN(예전엔 Card 1 만 읽어 safe 가 MN 을
                    // 지웠다 · 재검토 D2 · SN 은 아무도 안 읽었다 — 셋째 묶음). SN 이 `*NODE` 번호면 그 절점을 지키고, 스칼라 절점이면
                    // 되읽기가 `*NODE_SCALAR` 에서 찾는다
                    // 칸 읽기(LS-DYNA 가 읽는 칸)는 byElement, 다른 읽기(공백 토큰 · 칸을 못 읽은 줄의 정수)는 byElementAlt — Card 1 과
                    // 같다. 칸으로 못 읽은 줄은 [WARN] 으로 댄다(3차 5판 L-14 · 예전엔 공백 토큰 차례로만 읽었다)
                    const auto orr = KooRemapper::auxOptNodeReadings(aux, auxLineIdx, line, fw);
                    for (int v : orr.sure) sc.byElement.push_back(v);
                    for (int v : orr.alt) sc.byElementAlt.push_back(v);
                    if (orr.unreadable) sc.unreadableAuxLines.push_back(path + ":" + std::to_string(lineNo) + " " + kw);
                }
                ++auxLineIdx;
                if (--auxRemaining <= 0) auxRemaining = 0;
                continue;
            }
            if (elemComposite) {
                if (g == std::string::npos) continue;                                       // 층 사이 빈 줄
                if (compositeCard1 && KooRemapper::compositePlyLine(line, fw)) continue;    // 층 카드 — 절점 칸이 없다
                const auto f = cardFields(line, fw);
                for (size_t q = 2; q < 10 && q < f.size(); ++q) {
                    const int v = fieldInt(f, q);
                    if (v > 0) sc.byElement.push_back(v);
                }
                compositeCard1 = true;
                continue;
            }
            if (elemOpaque) {
                // 아직도 모르는 `*ELEMENT_*` 변형 — **칸 0(EID) 만** 빼고 전부 절점으로 본다.
                // (`*ELEMENT_MASS_NODE_SET` 처럼 칸 뜻이 갈리는 변형이 여기 온다.)
                std::vector<int> v;
                harvestInts(line, v);
                auto f = cardFields(line, fw);
                int eid = fieldInt(f, 0);
                for (int x : v) if (x != eid) sc.byElement.push_back(x);
                if (std::find(sc.elemOpaqueKws.begin(), sc.elemOpaqueKws.end(), kw) ==
                    sc.elemOpaqueKws.end())
                    sc.elemOpaqueKws.push_back(kw);
                continue;
            }
            if (cardRemaining == 0) {
                card1 = cardFields(line, fw);
                int pid = fieldInt(card1, 1);
                int pidN = 0;
                auto pit = pidNodes.find(pid);
                if (pit != pidNodes.end()) pidN = pit->second;
                span = KooRemapper::elementCardSpan(info, card1, pidN);
                cardLineIdx = 0;
                cardRemaining = span.lines;
            }
            if (cardLineIdx >= span.nodeFirst && cardLineIdx < span.nodeFirst + span.nodeLines) {
                const std::vector<std::string> f =
                    (cardLineIdx == 0) ? card1 : cardFields(line, fw);
                size_t from = (cardLineIdx == span.nodeFirst) ? (size_t)span.nodeFieldSkip : 0u;
                for (size_t q = from; q < f.size(); ++q) {
                    int v = fieldInt(f, q);
                    if (v > 0) sc.byElement.push_back(v);
                }
            }
            ++cardLineIdx;
            if (--cardRemaining <= 0) endElementCard();
            continue;
        }

        if (!isDataLine(line)) continue;

        if (mode == Mode::NODE) {
            int nid = 0;
            double xyz[3];
            if (!readNodeLine(line, fw, nid, xyz)) continue;
            sc.definedAll.push_back(nid);
            if (isMain) sc.definedMain.push_back(nid);
            sc.anyNode = true;
            for (int k = 0; k < 3; ++k) {
                if (xyz[k] < sc.bmin[k]) sc.bmin[k] = xyz[k];
                if (xyz[k] > sc.bmax[k]) sc.bmax[k] = xyz[k];
            }
            continue;
        }

        if (mode == Mode::SCALAR) {
            const int nid = fieldInt(cardFields(line, fw), 0);
            if (nid > 0) sc.definedScalar.push_back(nid);
            continue;
        }

        if (mode == Mode::SETNODE) {
            const int sfw = (fw >= 20) ? 20 : 10;      // 세트 카드는 I10(long 이면 I20)
            if (setDataIdx < setTitleN) { ++setDataIdx; continue; }
            if (setDataIdx == setTitleN) {
                setSid = fieldInt(cardFields(line, sfw), 0);
                ++setDataIdx;
                continue;
            }
            ++setDataIdx;
            auto f = cardFields(line, sfw);
            if (setKind == SetKind::LIST) {
                for (size_t q = 0; q < f.size(); ++q) {
                    int v = fieldInt(f, q);
                    if (v > 0 && setSid > 0) sc.setMembers[setSid].push_back(v);
                }
            } else if (setKind == SetKind::COLUMN) {
                int v = fieldInt(f, 0);
                if (v > 0 && setSid > 0) sc.setMembers[setSid].push_back(v);
            } else {
                // 못 읽는 변종 — **범위는 펼쳐서** 전부 남긴다. 끝점만 남기면 범위 안쪽
                // 절점이 지워지고 세트가 조용히 비어 LS-DYNA 가 다른 자리에서 죽는다.
                const size_t stepN = setIncrement ? 3u : 2u;
                bool pairsOk = true;
                for (size_t q = 0; q + 1 < f.size(); q += stepN) {
                    int b = fieldInt(f, q), e = fieldInt(f, q + 1);
                    if (b <= 0) continue;
                    if (e < b) { pairsOk = false; break; }
                    if ((long long)e - b > 50000000LL) { pairsOk = false; break; }
                    for (int v = b; v <= e; ++v) sc.opaqueSetInts.push_back(v);
                }
                if (!pairsOk || !has(kw, "_GENERATE")) harvestInts(line, sc.opaqueSetInts);
            }
            continue;
        }

        if (hasParameterRef(line)) ++paramRefLines;

        if (mode == Mode::KEEP) harvestInts(line, sc.keepInts[kw], true);   // CNRB 의 PNODE 는 음수로도 적는다 — 예전엔 놓쳐 쓰이는 절점을 지웠다
        else                    harvestInts(line, sc.unknownInts[kw]);
    }
}

void scanRefs(const DeckFile& file, bool isMain, const Opts& o,
              const std::map<int, int>& pidNodes, Scan& sc, long long& paramRefLines) {
    std::ifstream in(file.opened());
    if (!in.is_open()) return;
    KooRemapper::yamlSkipBOM(in);   // 맨 앞 BOM 은 건너뛴다(scanSections 와 같다)
    scanRefsStream(in, file.path, file.sign, isMain, o, pidNodes, sc, paramRefLines);
}

// 닫힘 전체를 훑는다 — 주 덱(지울 수 있는 정의) 다음 인클루드 파일마다. 인클루드가 선언한 칸 폭이 다음 파일로 새지 않게
// 파일마다 주 덱의 폭으로 되돌린다(그 파일 안에서만 유효 — 예전 재귀의 저장·복원과 같다).
void scanRefsClosure(const std::vector<DeckFile>& files, const Opts& o,
                     const std::map<int, int>& pidNodes, Scan& sc, long long& paramRefLines) {
    for (size_t k = 0; k < files.size(); ++k) {
        const int savedFw = sc.fieldWidth;
        scanRefs(files[k], k == 0, o, pidNodes, sc, paramRefLines);
        if (k > 0) sc.fieldWidth = savedFw;
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// 판정 — 후보에서 '남길 이유' 를 하나씩 빼낸다
// ─────────────────────────────────────────────────────────────────────────────

struct KeptRow {
    std::string keyword;
    long long nodes = 0;
};

struct Resolution {
    std::vector<int> candidates;        // definedMain − 요소 참조
    std::vector<int> deletable;
    std::vector<KeptRow> keptByKeyword;         // keep 목록이 살린 것
    std::vector<KeptRow> keptByUnknown;         // 모르는 키워드가 살린 것
    long long keptByUnreadableAux = 0;          // 칸으로 읽지 못한 보 족 줄의 정수가 살린 것
    long long keptByOpaqueSets = 0;
    long long forceDeletedDespiteUnknown = 0;
};

// `ints` 가 이름하는 것을 절점으로도, **절점 세트 ID 로도** 본다.
// CNRB 가 절점을 NSID 로 가리키므로 세트 전이가 없으면 요청서의 71건을 놓친다.
long long markKept(const std::vector<int>& ints, const std::vector<int>& cand,
                   const std::map<int, std::vector<int>>& setMembers, std::vector<char>& mark) {
    long long newly = 0;
    auto markOne = [&](int v) {
        auto it = std::lower_bound(cand.begin(), cand.end(), v);
        if (it == cand.end() || *it != v) return;
        size_t idx = (size_t)(it - cand.begin());
        if (!mark[idx]) { mark[idx] = 1; ++newly; }
    };
    for (int v : ints) {
        markOne(v);
        auto sit = setMembers.find(v);
        if (sit != setMembers.end())
            for (int m : sit->second) markOne(m);
    }
    return newly;
}

Resolution resolve(const Opts& o, Scan& sc) {
    Resolution r;
    sortUnique(sc.definedMain);
    sortUnique(sc.definedAll);
    sortUnique(sc.byElement);
    sortUnique(sc.byElementAlt);
    sortUnique(sc.opaqueSetInts);

    // 후보 = 주 덱이 정의했고 어떤 요소도 쓰지 않는 절점 — 보 족 줄의 다른 읽기가 말하는 절점도 쓰는 것으로 친다
    std::vector<int> used;
    std::set_union(sc.byElement.begin(), sc.byElement.end(), sc.byElementAlt.begin(), sc.byElementAlt.end(),
                   std::back_inserter(used));
    r.candidates.reserve(sc.definedMain.size());
    std::set_difference(sc.definedMain.begin(), sc.definedMain.end(),
                        used.begin(), used.end(),
                        std::back_inserter(r.candidates));

    std::vector<char> mark(r.candidates.size(), 0);

    // 1) keep 목록 — 추측이 아닌 것부터(귀속은 **먼저 걸린 키워드**가 가져간다)
    for (auto& kv : sc.keepInts) {
        sortUnique(kv.second);
        long long n = markKept(kv.second, r.candidates, sc.setMembers, mark);
        if (n > 0) r.keptByKeyword.push_back({kv.first, n});
    }
    // 2) 멤버를 못 읽는 세트 변종
    r.keptByOpaqueSets = markKept(sc.opaqueSetInts, r.candidates, sc.setMembers, mark);
    // 2b) 칸으로 읽지 못한 보 족 줄의 정수 — 그 줄이 말할 수도 있는 절점은 지우지 않는다(모드와 상관없이 · 세트 변종과 같다 · 2026-11-08)
    sortUnique(sc.unreadableAuxInts);
    r.keptByUnreadableAux = markKept(sc.unreadableAuxInts, r.candidates, sc.setMembers, mark);
    // 3) 모르는 키워드 — `force` 는 이것을 **존중하지 않는다**
    for (auto& kv : sc.unknownInts) {
        sortUnique(kv.second);
        if (o.mode == "force") {
            std::vector<char> probe(r.candidates.size(), 0);
            markKept(kv.second, r.candidates, sc.setMembers, probe);
            long long fresh = 0;
            for (size_t i = 0; i < probe.size(); ++i) if (probe[i] && !mark[i]) ++fresh;
            if (fresh > 0) {
                r.keptByUnknown.push_back({kv.first, fresh});
                r.forceDeletedDespiteUnknown += fresh;
            }
            continue;
        }
        long long n = markKept(kv.second, r.candidates, sc.setMembers, mark);
        if (n > 0) r.keptByUnknown.push_back({kv.first, n});
    }

    for (size_t i = 0; i < r.candidates.size(); ++i)
        if (!mark[i]) r.deletable.push_back(r.candidates[i]);
    return r;
}

// ─────────────────────────────────────────────────────────────────────────────
// bbox(후) — 삭제 뒤 남는 절점만
// ─────────────────────────────────────────────────────────────────────────────

struct Box {
    double mn[3] = {1e300, 1e300, 1e300};
    double mx[3] = {-1e300, -1e300, -1e300};
    bool any = false;
    void add(const double p[3]) {
        any = true;
        for (int k = 0; k < 3; ++k) { if (p[k] < mn[k]) mn[k] = p[k]; if (p[k] > mx[k]) mx[k] = p[k]; }
    }
};

// 파일 하나만 본다 — 닫힘의 파일마다 호출자가 부른다(정본 닫힘과 같은 파일 · 같은 차례).
void bboxAfterFile(const DeckFile& file, int deckFw, const std::vector<int>& del, Box& box) {
    std::ifstream in(file.opened());
    if (!in.is_open()) return;
    KooRemapper::yamlSkipBOM(in);   // 맨 앞 BOM 은 건너뛴다(scanSections 와 같다)
    std::string line, kw;
    int fw = deckFw;
    bool node = false, kwCardSeen = false;
    while (std::getline(in, line)) {
        if (isKeywordLine(line)) {   // 1열 규칙(리더와 같다)
            line = KooRemapper::include_closure::signedKeyword(line, file.sign);
            kw = kwBare(keywordToken(line));
            if (KooRemapper::isKeywordCardName(kw) && !kwCardSeen) {   // 첫 카드만(`deckFieldWidth` 와 같다)
                int w = KooRemapper::keywordCardDeckWidth(line);
                if (w > 0) deckFw = w;
                kwCardSeen = true;
            }
            fw = KooRemapper::keywordFieldWidth(line, deckFw);
            if (kw == "*END") return;   // 그 파일은 여기서 끝난다
            node = (kw == "*NODE");
            continue;
        }
        if (!isDataLine(line)) continue;
        if (!node) continue;
        int nid = 0;
        double xyz[3];
        if (!readNodeLine(line, fw, nid, xyz)) continue;
        if (inSorted(del, nid)) continue;
        box.add(xyz);
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// 덱 재작성 — 주 덱만 고친다(인클루드는 건드리지 않는다. 그래서 삭제 후보도 주 덱 정의뿐이다)
// ─────────────────────────────────────────────────────────────────────────────

struct PrunedSet {
    int sid = 0;
    long long removed = 0, kept = 0;
};

bool rewriteDeck(const Opts& o, const Scan& sc, const std::vector<int>& del,
                 const std::map<int, bool>& setDirty, ConsoleOutput& console,
                 long long& deletedNodeLines, std::vector<PrunedSet>& pruned,
                 long long& setsEmptied) {
    std::ifstream in(o.solved.empty() ? o.model : o.solved);
    if (!in.is_open()) { console.error("Cannot reopen model: " + o.model); return false; }
    KooRemapper::yamlSkipBOM(in);   // 맨 앞 BOM 은 건너뛴다(scanSections 와 같다) — 산출에 싣지 않는다
    KooRemapper::DeckWriter w(o.output, KooRemapper::deck_newline::detect(o.model));
    if (!w.ok()) { console.error("Cannot open output: " + o.output); return false; }
    std::ostream& out = w.stream();

    int deckFw = sc.fieldWidth, fw = deckFw;
    std::string line, kw;
    bool inNode = false;
    // 세트 정리 상태
    bool inSet = false, setDirtyNow = false, setRepack = false, setFilter = false;
    int setSid = 0, setDataIdx = 0, setTitleN = 0, sfw = 10;
    std::vector<int> survivors;
    std::vector<std::string> setComments;
    PrunedSet cur;

    auto flushSet = [&]() {
        if (!inSet) return;
        inSet = false;
        if (!setDirtyNow) return;
        if (setFilter) {                       // COLUMN — 줄 단위로 이미 걸러 썼다
            if (cur.removed > 0) pruned.push_back(cur);
            if (cur.kept == 0) ++setsEmptied;
            return;
        }
        if (!setRepack) return;
        for (const auto& c : setComments) out << c << "\n";
        for (size_t i = 0; i < survivors.size(); ++i) {
            char buf[32];
            std::snprintf(buf, sizeof(buf), "%*d", sfw, survivors[i]);
            out << buf;
            if ((i + 1) % 8 == 0 || i + 1 == survivors.size()) out << "\n";
        }
        cur.kept = (long long)survivors.size();
        if (cur.removed > 0) pruned.push_back(cur);
        if (survivors.empty()) ++setsEmptied;
    };

    bool kwCardSeen = false;   // 첫 `*KEYWORD` 카드만 폭을 정한다
    while (std::getline(in, line)) {
        while (!line.empty() && line.back() == '\r') line.pop_back();   // DeckWriter 가 되붙인다
        if (isKeywordLine(line)) {   // 1열 규칙(리더와 같다)
            flushSet();
            kw = kwBare(keywordToken(line));
            if (KooRemapper::isKeywordCardName(kw) && !kwCardSeen) {   // 첫 카드만(`deckFieldWidth` 와 같다)
                int wd = KooRemapper::keywordCardDeckWidth(line);
                if (wd > 0) deckFw = wd;
                kwCardSeen = true;
            }
            fw = KooRemapper::keywordFieldWidth(line, deckFw);
            inNode = (kw == "*NODE");
            if (starts(kw, "*SET_NODE")) {
                SetKind k = classifySetNode(kw);
                inSet = true;
                setRepack = (k == SetKind::LIST);
                setFilter = (k == SetKind::COLUMN);
                setTitleN = titleLines(kw);
                setDataIdx = 0;
                setSid = 0;
                setDirtyNow = false;
                survivors.clear();
                setComments.clear();
                cur = PrunedSet();
                sfw = (fw >= 20) ? 20 : 10;
            }
            out << line << "\n";
            continue;
        }

        if (inNode && isDataLine(line)) {
            int nid = 0;
            double xyz[3];
            if (readNodeLine(line, fw, nid, xyz) && inSorted(del, nid)) {
                ++deletedNodeLines;
                continue;                       // 이 절점 줄을 뺀다
            }
            out << line << "\n";
            continue;
        }

        if (inSet) {
            const bool data = isDataLine(line);
            if (!data) {
                if (setDirtyNow && setRepack) setComments.push_back(line);
                else out << line << "\n";
                continue;
            }
            if (setDataIdx < setTitleN) { ++setDataIdx; out << line << "\n"; continue; }
            if (setDataIdx == setTitleN) {
                setSid = fieldInt(cardFields(line, sfw), 0);
                auto it = setDirty.find(setSid);
                setDirtyNow = o.pruneSets && (setRepack || setFilter) &&
                              it != setDirty.end() && it->second;
                cur.sid = setSid;
                ++setDataIdx;
                out << line << "\n";
                continue;
            }
            ++setDataIdx;
            if (!setDirtyNow) { out << line << "\n"; continue; }
            if (setFilter) {
                int v = fieldInt(cardFields(line, sfw), 0);
                if (v > 0 && inSorted(del, v)) { ++cur.removed; continue; }
                ++cur.kept;
                out << line << "\n";
                continue;
            }
            auto f = cardFields(line, sfw);
            for (size_t q = 0; q < f.size(); ++q) {
                int v = fieldInt(f, q);
                if (v <= 0) continue;
                if (inSorted(del, v)) ++cur.removed;
                else survivors.push_back(v);
            }
            continue;
        }

        out << line << "\n";
    }
    flushSet();
    w.close();
    return true;
}

// ─────────────────────────────────────────────────────────────────────────────
// 되읽기 검증 — 산출 덱이 **참조하는데 없는** 절점을 스스로 찍는다
// ─────────────────────────────────────────────────────────────────────────────
//
// 이것이 이 op 의 유일한 강한 증거다. 숫자를 세는 것은 전제 위에 있지만, 산출 덱을 다시 읽어
// '요소가 쓰는 절점이 전부 있다 · 세트 멤버가 전부 있다' 를 확인하는 것은 전제가 없다.

struct VerifyResult {
    long long undefByElement = 0;
    long long undefSetMembers = 0;
    long long undefKept = 0;   // 요소 · 세트 밖의 까닭으로 지킨 절점(keep · 모르는 키워드 · 못 읽는 세트 변종 · 못 읽은 보 족 줄) 가운데 없어진 것
    int firstUndefined = 0;
    bool clean() const { return undefByElement == 0 && undefSetMembers == 0 && undefKept == 0; }
};

// `inputDefined` — 입력 덱(닫힘)이 정의한 절점(정렬). 보 족 줄의 **다른 읽기**만 말하는 절점은 입력에 있던 것만 본다 —
// 그것이 산출에 없으면 이 op 이 지운 것이다. 입력에도 없던 번호는 다른 읽기가 지어낸 것일 수 있어 세지 않는다.
VerifyResult verifyDeck(const std::string& path, const Opts& o, const std::vector<int>& inputDefined) {
    VerifyResult vr;
    // 산출 덱의 닫힘 — 쓴 덱이 가리키는 인클루드를 같은 정본으로 다시 찾는다(주 덱 폴더가 다를 수 있다)
    const std::vector<DeckFile> files = deckFiles(path, KooRemapper::include_closure::readPaths(path));
    SectionMap sm;
    for (const auto& f : files) scanSections(f, sm);
    const std::map<int, int> pidNodes = buildPidNodes(sm);
    Scan sc;
    Opts probe = o;
    probe.model = path;
    long long paramRefs = 0;
    scanRefsClosure(files, probe, pidNodes, sc, paramRefs);
    // 정의된 절점 — `*NODE` 와 스칼라 절점(`*NODE_SCALAR` — 보 `_WARPAGE` 의 SN 이 가리킨다. 예전엔 SN 을 읽지 않아 몰랐다)
    std::vector<int> defined = sc.definedAll;
    defined.insert(defined.end(), sc.definedScalar.begin(), sc.definedScalar.end());
    sortUnique(defined);
    sortUnique(sc.byElement);
    sortUnique(sc.byElementAlt);
    for (int v : sc.byElement)
        if (!inSorted(defined, v)) {
            ++vr.undefByElement;
            if (!vr.firstUndefined) vr.firstUndefined = v;
        }
    for (int v : sc.byElementAlt)
        if (!inSorted(defined, v) && inSorted(inputDefined, v) && !inSorted(sc.byElement, v)) {
            ++vr.undefByElement;
            if (!vr.firstUndefined) vr.firstUndefined = v;
        }
    for (const auto& kv : sc.setMembers)
        for (int v : kv.second)
            if (!inSorted(defined, v)) {
                ++vr.undefSetMembers;
                if (!vr.firstUndefined) vr.firstUndefined = v;
            }
    // ★요소 · 세트 밖의 까닭으로 지킨 절점도 되읽는다(3차 5판 L-14) — keep 키워드 · 모르는 키워드 · 못 읽는 세트 변종 · 칸으로 못 읽은
    //   보 족 줄의 정수 가운데 입력에 있던 절점이 산출에 없으면 이 op 이 지운 것이다. 예전엔 요소 · 세트 멤버만 되읽어 이 넷은 빠졌다.
    //   넘치게 센 정수(곡선 번호 등)도 입력 절점이면 resolve 가 지켰으니 산출에 있다. force 는 모르는 키워드를 일부러 존중하지 않는다
    std::vector<int> kept = sc.opaqueSetInts;
    kept.insert(kept.end(), sc.unreadableAuxInts.begin(), sc.unreadableAuxInts.end());
    for (const auto& kv : sc.keepInts) kept.insert(kept.end(), kv.second.begin(), kv.second.end());
    if (o.mode != "force")
        for (const auto& kv : sc.unknownInts) kept.insert(kept.end(), kv.second.begin(), kv.second.end());
    sortUnique(kept);
    for (int v : kept)
        if (inSorted(inputDefined, v) && !inSorted(defined, v) && !inSorted(sc.byElement, v) && !inSorted(sc.byElementAlt, v)) {
            ++vr.undefKept;
            if (!vr.firstUndefined) vr.firstUndefined = v;
        }
    return vr;
}

// ─────────────────────────────────────────────────────────────────────────────
// 리포트
// ─────────────────────────────────────────────────────────────────────────────

std::string jsonStr(const std::string& s) {
    std::string o = "\"";
    for (char c : s) {
        if (c == '"' || c == '\\') { o += '\\'; o += c; }
        else if (c == '\n') o += "\\n";
        else if (c == '\t') o += "\\t";
        else o += c;
    }
    return o + "\"";
}

std::string num(double v) {
    std::ostringstream os;
    os << std::setprecision(10) << v;
    return os.str();
}

std::string boxJson(const Box& b) {
    if (!b.any) return "null";
    std::ostringstream os;
    os << "{\"min\": [" << num(b.mn[0]) << ", " << num(b.mn[1]) << ", " << num(b.mn[2])
       << "], \"max\": [" << num(b.mx[0]) << ", " << num(b.mx[1]) << ", " << num(b.mx[2])
       << "], \"size\": [" << num(b.mx[0] - b.mn[0]) << ", " << num(b.mx[1] - b.mn[1]) << ", "
       << num(b.mx[2] - b.mn[2]) << "]}";
    return os.str();
}

std::string boxLine(const Box& b) {
    if (!b.any) return "(절점 없음)";
    std::ostringstream os;
    os << std::setprecision(10)
       << "[" << b.mn[0] << ", " << b.mn[1] << ", " << b.mn[2] << "] .. ["
       << b.mx[0] << ", " << b.mx[1] << ", " << b.mx[2] << "]  size ["
       << (b.mx[0] - b.mn[0]) << ", " << (b.mx[1] - b.mn[1]) << ", " << (b.mx[2] - b.mn[2]) << "]";
    return os.str();
}

}  // namespace

// ─────────────────────────────────────────────────────────────────────────────
// runCleanupNodes
// ─────────────────────────────────────────────────────────────────────────────

int runCleanupNodes(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭 들여쓰기는 블록을 통째로 무너뜨려 조용히 아무 일도 안 한다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("cleanup-nodes", tabLine));
            return 1;
        }
    }
    KooRemapper::YamlIn yf(yamlFile);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!yf.is_open()) { console.error(yf.error().empty() ? std::string("Cannot open config: " + yamlFile) : yf.error()); return 1; }
    KooRemapper::yamlSkipBOM(yf);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다

    Opts o;
    bool keepGiven = false;
    bool inKeepList = false;
    std::string raw;
    while (std::getline(yf, raw)) {
        // ★줄 구조(빈 줄 · 목록 항목 · 쌍점 자리)는 예전처럼 줄 전체에서 주석을 뗀 꼴(tr)로 보고, 값은 원래 줄(full)의 값 부분에서
        //   yamlValue 로 읽는다 — 예전엔 'model: "a #1.k"' 가 '"a' 를 찾다 rc 1, 'output: "ex #2.k"' 는 rc 0 으로 '"ex' 파일을 썼고
        //   keep_referenced_by 의 목록 항목도 같은 규칙이다(2026-12-02 실측). tr 은 full 의 앞부분이라 대시 · 쌍점 자리가 같다
        std::string l = KooRemapper::yamlStripComment(raw);
        std::string tr = trim(l);
        if (tr.empty()) continue;
        const std::string full = trim(raw);
        if (inKeepList && tr.substr(0, 2) == "- ") {
            o.keepKeywords.push_back(yamlValue(full.substr(2)));
            continue;
        }
        inKeepList = false;
        size_t c = tr.find(':');
        if (c == std::string::npos) continue;
        std::string key = trim(tr.substr(0, c));
        KooRemapper::yamlRefusePidKey("cleanup-nodes", key);   // 파트를 고르는 칸은 받지 않는다 — rc 1(2026-12-23)
        std::string val = yamlValue(full.substr(c + 1));
        if (key == "model" || key == "input") o.model = val;
        else if (key == "output") o.output = val;
        else if (key == "report") o.reportPath = val;
        else if (key == "mode") o.mode = upper(val) == "SAFE" ? "safe"
                                       : upper(val) == "FORCE" ? "force" : "report";
        else if (key == "prune_sets") o.pruneSets = (upper(val) != "FALSE" && val != "0");
        else if (key == "verify") o.verify = (upper(val) != "FALSE" && val != "0");
        else if (key == "keep_referenced_by") {
            keepGiven = true;
            if (!val.empty() && val[0] == '[') {
                std::string inner = val.substr(1);
                size_t rb = inner.rfind(']');
                if (rb != std::string::npos) inner = inner.substr(0, rb);
                // 칸은 따옴표 밖 쉼표에서만 가른다(공통 규칙 · util/YamlComment.h — 예전엔 쉼표마다 갈랐다 · 2026-12-03)
                for (const std::string& tok : KooRemapper::yamlFlowListItems(inner))
                    if (!tok.empty()) o.keepKeywords.push_back(tok);
            } else {
                inKeepList = true;
            }
        }
        else console.warning("[cleanup-nodes] 모르는 키는 무시한다: " + key);   // 조용히 넘어가지 않는다(오타면 기본값으로 돈다)
    }
    yf.close();

    const std::string cfgDir = dirOf(yamlFile);
    auto rp = [&](const std::string& p) { return p.empty() ? p : KooRemapper::yamlResolvePath(cfgDir, p); };
    o.model = rp(o.model);
    o.output = rp(o.output);
    o.reportPath = rp(o.reportPath);

    if (o.model.empty()) { console.error("'model' is required in YAML config"); return 1; }
    { std::ifstream probe(o.model);
      if (!probe.is_open()) { console.error("Cannot open model: " + o.model); return 1; } }
    if (!keepGiven || o.keepKeywords.empty()) {
        o.keepKeywords.clear();
        for (const char* k : kDefaultKeep) o.keepKeywords.push_back(k);
    }
    if (o.mode != "report" && o.output.empty()) {
        size_t dot = o.model.rfind('.');
        o.output = (dot == std::string::npos) ? o.model + "_clean"
                                              : o.model.substr(0, dot) + "_clean" + o.model.substr(dot);
    }

    console.info("cleanup-nodes: " + o.model);
    console.info("  mode: " + o.mode + (o.mode == "report" ? "  (덱을 쓰지 않는다)" : ""));

    // ── 인클루드 닫힘 — 정본(`include_closure::readPaths`)이 이름(`␣+` 이음 · 여러 장) · 찾는 차례 · 인클루드 안 `*END` ·
    //    깊이 상한 · 순환을 정한다. 이 op 은 덱을 담지 않으므로 차례와 경로만 받아 파일마다 흘려 읽는다.
    //    예전 자기 재귀(8단)는 9단째 인클루드를 「읽었다」고 세면서 훑지 않아 거기 요소가 쓰는 절점을 **지웠다**(rc 0 실측).
    const auto clo = KooRemapper::include_closure::readPaths(o.model);
    std::vector<DeckFile> files = deckFiles(o.model, clo);
    // ★쓸 파일(산출 · 보고)이 읽는 덱(주 덱 · 인클루드)과 같으면 거절한다 — 고쳐 쓰기는 산출을 열어(잘라 비워) 놓고 주 덱을 다시 흘려
    //   읽는다. 같은 파일이면 입력이 0 바이트가 되고 되읽기도 빈 덱을 보아 rc 0 이었다. 인클루드 · 보고는 다 읽은 뒤에 그 입력을
    //   덮는다(2026-11-07 검토 #6). 설정 YAML · 이름이 가리킨 경로(깊이 상한을 넘은 것) · 따라가지 않는 변형 인클루드의 파일도 덮지
    //   않는다 — 산출 덱이 그 변형 카드를 그대로 실으니 덮으면 산출이 가리키는 파일이 사라진다(재검토 R3 과 같은 규칙). 산출을 쓰지
    //   않는 report 모드는 보고만 본다
    {
        const std::vector<std::string> writes{o.mode == "report" ? std::string() : o.output, o.reportPath};
        std::vector<std::string> reads;
        for (const auto& f : files) reads.push_back(f.path);
        reads.push_back(yamlFile);
        for (const auto& ref : clo.refs)
            if (!ref.path.empty()) reads.push_back(ref.path);
        for (const auto& n : clo.notFollowed)
            if (!n.path.empty()) reads.push_back(n.path);
        std::string w, r;
        if (KooRemapper::include_closure::clobberPair(writes, reads, w, r)) {
            const bool both = std::find(reads.begin(), reads.end(), r) == reads.end();
            console.error(both ? "쓸 파일 「" + w + "」 과 「" + r + "」 이 같은 파일이다 — 하나가 다른 하나를 덮는다"
                               : "쓸 파일 「" + w + "」 이 읽는 파일 「" + r + "」 과 같은 파일이다 — 입력(설정 · 주 덱 · 인클루드)에 쓰지 "
                                 "않는다(고쳐 쓰기가 입력을 비우고 다시 읽는다)");
            console.info("output · report 를 입력과 다른 이름으로 주라");
            return 1;
        }
    }

    // ── 패스 0·1 ─────────────────────────────────────────────────────────────
    KooRemapper::include_closure::FlatDeck solved;   // 번호를 `&변수` · `<식>` 으로 적은 절점 · 요소도 값으로 읽는다(2026-12-28 — 예전엔 그 요소가 쓰는 절점을 지웠다 · rc 0)
    {
        std::string why;
        if (!solved.makeSolvedMesh(o.model, why)) console.warning("[cleanup-nodes] " + why);
        if (solved.active()) files[0].solved = o.solved = solved.path();
    }
    SectionMap sm;
    for (const auto& f : files) scanSections(f, sm);
    const std::map<int, int> pidNodes = buildPidNodes(sm);

    if (const std::string w = KooRemapper::midorder::tet10OrderWarning(o.model); !w.empty()) console.warning(w);
    Scan sc;
    long long paramRefLines = 0;
    scanRefsClosure(files, o, pidNodes, sc, paramRefLines);
    for (const auto& f : clo.files) sc.includeRead.push_back(f.path);
    for (const auto& u : clo.unresolved)
        sc.includeMissing.push_back(u.file + ":" + std::to_string(u.line) + " '" + u.name + "' — " + u.why);
    for (const auto& n : clo.notFollowed)
        sc.includeVariant.push_back(n.keyword + " (" + n.file + ":" + std::to_string(n.line) + ")");

    if (!sc.anyNode) { console.error("No *NODE definitions found in: " + o.model); return 1; }

    Resolution res = resolve(o, sc);

    Box before;
    if (sc.anyNode) { before.any = true;
        for (int k = 0; k < 3; ++k) { before.mn[k] = sc.bmin[k]; before.mx[k] = sc.bmax[k]; } }

    // ── 인클루드 판정 ────────────────────────────────────────────────────────
    std::vector<std::string> warnings;
    const bool includeProblem = !sc.includeMissing.empty() || !sc.includeVariant.empty() || clo.depthCut;
    if (!sc.includeRead.empty())
        console.info("  *INCLUDE read: " + std::to_string(sc.includeRead.size()) +
                     " (참조를 함께 세었다 — 안 읽으면 인클루드가 쓰는 절점을 고아로 본다)");
    for (const auto& m : sc.includeMissing)
        warnings.push_back("*INCLUDE 를 열 수 없다: " + m);
    for (const auto& v : sc.includeVariant)
        warnings.push_back(v + " 는 본문을 읽지 않았다 — 그 안의 절점 참조를 모른다");
    if (clo.depthCut)
        warnings.push_back("*INCLUDE 가 깊이 상한(16단)을 넘어 더 따라가지 않았다 — 그 아래 파일의 절점 참조를 모른다");
    for (const auto& c : clo.cycles)
        warnings.push_back("*INCLUDE 가 이미 읽은 파일로 돌아온다(순환) — 한 번만 읽었다: " + c);
    if (paramRefLines > 0)
        warnings.push_back("*PARAMETER 참조(&)가 있는 줄 " + std::to_string(paramRefLines) +
                           " — 기호로 적힌 절점 ID 는 읽을 수 없다");
    for (const auto& w : sc.unreadableAuxLines)
        warnings.push_back(w + " — 보 족 줄의 쓰는 칸(EID · PID · 절점)에 빈칸이 끼어 칸으로 읽지 못했다(공백으로 가른 줄?) — 그 칸의 "
                           "절점은 세지 않았다. 그 줄의 정수 가운데 덱의 절점 번호는 지우지 않는다(지키기만 — 고정폭 칸이나 콤마로 고쳐 써라)");

    // ── bbox(후) ─────────────────────────────────────────────────────────────
    Box after;
    for (const auto& f : files) bboxAfterFile(f, sc.fieldWidth, res.deletable, after);

    // ── 보고 ─────────────────────────────────────────────────────────────────
    console.info("  nodes defined (main deck): " + std::to_string(sc.definedMain.size()));
    if (sc.definedAll.size() != sc.definedMain.size())
        console.info("  nodes defined (incl. *INCLUDE): " + std::to_string(sc.definedAll.size()) +
                     "  — 인클루드 정의는 지우지 않는다");
    console.info("  used by elements:          " + std::to_string(sc.byElement.size()));
    {
        std::vector<int> altOnly;
        std::set_difference(sc.byElementAlt.begin(), sc.byElementAlt.end(), sc.byElement.begin(), sc.byElement.end(),
                            std::back_inserter(altOnly));
        if (!altOnly.empty())
            console.info("  kept only by another reading of a beam-family line: " + std::to_string(altOnly.size()) +
                         " — 넓은 칸 뒤 칸이 설명서 칸 · 정수 폭으로 갈리는 줄(둘 다 남긴다)");
    }
    console.info("  unreferenced candidates:   " + std::to_string(res.candidates.size()));
    for (const auto& r : res.keptByKeyword)
        console.info("    kept by " + r.keyword + ": " + std::to_string(r.nodes));
    if (res.keptByOpaqueSets > 0)
        console.info("    kept by unreadable *SET_NODE_* variants: " +
                     std::to_string(res.keptByOpaqueSets));
    if (res.keptByUnreadableAux > 0)
        console.info("    kept by unreadable beam-family lines: " + std::to_string(res.keptByUnreadableAux) +
                     " — 쓰는 칸에 빈칸이 낀 줄의 정수(아래 경고의 줄)");
    for (const auto& r : res.keptByUnknown)
        console.info("    " + std::string(o.mode == "force" ? "FORCE-DELETED despite " : "kept by ") +
                     r.keyword + ": " + std::to_string(r.nodes));
    console.info("  deletable:                 " + std::to_string(res.deletable.size()));
    console.info("  bbox before: " + boxLine(before));
    console.info("  bbox after:  " + boxLine(after));
    if (before.any && after.any) {
        double worst = 0.0;
        int worstAxis = -1;
        for (int k = 0; k < 3; ++k) {
            double d = std::max(std::fabs(after.mn[k] - before.mn[k]),
                                std::fabs(after.mx[k] - before.mx[k]));
            if (d > worst) { worst = d; worstAxis = k; }
        }
        if (worstAxis >= 0 && worst > 0.0) {
            const char* ax = (worstAxis == 0) ? "x" : (worstAxis == 1) ? "y" : "z";
            console.info(std::string("  ★bbox 가 ") + ax + " 축에서 " + num(worst) +
                         " 줄어든다 — 고아 절점이 모델 범위를 그만큼 넓히고 있었다"
                         " (낙하판·접촉면을 이 bbox 로 놓았다면 그만큼 어긋나 있다)");
        }
    }
    for (const auto& w : warnings) console.warning(w);
    for (const auto& k : sc.elemOpaqueKws)
        console.warning(k + " 는 카드 줄 수를 모른다 — 그 블록의 정수를 모두 절점으로 보고 남겼다");

    // ── 쓰기 ─────────────────────────────────────────────────────────────────
    long long deletedNodeLines = 0, setsEmptied = 0;
    std::vector<PrunedSet> pruned;
    VerifyResult vr;
    bool wrote = false;

    if (o.mode == "safe" && includeProblem) {
        console.error("mode: safe — 읽지 못한 *INCLUDE 가 있어 덱을 쓰지 않는다. "
                      "그 안의 절점 참조를 모르는 채로 지우면 조용히 깨진다. "
                      "평탄화한 덱으로 돌리거나 mode: force 로 책임을 지고 돌려라.");
        return 1;
    }
    if (o.mode != "report") {
        std::map<int, bool> setDirty;
        for (const auto& kv : sc.setMembers) {
            bool dirty = false;
            for (int v : kv.second) if (inSorted(res.deletable, v)) { dirty = true; break; }
            setDirty[kv.first] = dirty;
        }
        if (!rewriteDeck(o, sc, res.deletable, setDirty, console,
                         deletedNodeLines, pruned, setsEmptied))
            return 1;
        wrote = true;
        console.success("wrote: " + o.output + "  (*NODE 줄 " + std::to_string(deletedNodeLines) +
                        " 삭제, *SET_NODE 정리 " + std::to_string(pruned.size()) + " 건)");
        if (setsEmptied > 0)
            console.warning("정리 후 멤버가 0 이 된 *SET_NODE 가 " + std::to_string(setsEmptied) +
                            " 개다 — 그 세트를 가리키는 카드가 있으면 LS-DYNA 가 거기서 죽는다");
        if (o.verify) {
            vr = verifyDeck(o.output, o, sc.definedAll);
            if (vr.clean())
                console.success("verify: 산출 덱에 '참조하는데 없는 절점' 0 (요소·세트 멤버·그 밖에 지킨 절점 전수)");
            else
                console.error("verify: 요소 참조 미정의 " + std::to_string(vr.undefByElement) +
                              " · 세트 멤버 미정의 " + std::to_string(vr.undefSetMembers) +
                              " · 그 밖에 지킨 절점 미정의 " + std::to_string(vr.undefKept) +
                              " (첫 건 NID " + std::to_string(vr.firstUndefined) + ")");
        }
        solved.restoreInto(o.output);
    }

    // ── 리포트 JSON ──────────────────────────────────────────────────────────
    if (!o.reportPath.empty()) {
        std::ofstream jf(o.reportPath);
        if (!jf.is_open()) {
            console.error("Cannot write report: " + o.reportPath);
            return 1;
        }
        jf << "{\n";
        jf << "  \"op\": \"cleanup-nodes\",\n";
        jf << "  \"model\": " << jsonStr(o.model) << ",\n";
        jf << "  \"output\": " << (wrote ? jsonStr(o.output) : std::string("null")) << ",\n";
        jf << "  \"mode\": " << jsonStr(o.mode) << ",\n";
        jf << "  \"prune_sets\": " << (o.pruneSets ? "true" : "false") << ",\n";
        jf << "  \"deck\": {\"field_width\": " << sc.fieldWidth
           << ", \"includes_read\": " << sc.includeRead.size()
           << ", \"includes_unreadable\": " << sc.includeMissing.size()
           << ", \"include_variants_unread\": " << sc.includeVariant.size()
           << ", \"include_depth_cut\": " << (clo.depthCut ? "true" : "false") << "},\n";
        jf << "  \"nodes\": {\n";
        jf << "    \"defined_main\": " << sc.definedMain.size() << ",\n";
        jf << "    \"defined_all\": " << sc.definedAll.size() << ",\n";
        jf << "    \"used_by_elements\": " << sc.byElement.size() << ",\n";
        {
            std::vector<int> altOnly;
            std::set_difference(sc.byElementAlt.begin(), sc.byElementAlt.end(), sc.byElement.begin(), sc.byElement.end(),
                                std::back_inserter(altOnly));
            jf << "    \"used_only_by_other_reading\": " << altOnly.size() << ",\n";
        }
        jf << "    \"unreferenced_candidates\": " << res.candidates.size() << ",\n";
        jf << "    \"deletable\": " << res.deletable.size() << ",\n";
        jf << "    \"deleted\": " << deletedNodeLines << "\n";
        jf << "  },\n";
        jf << "  \"kept_by\": {";
        {
            bool first = true;
            for (const auto& r : res.keptByKeyword) {
                jf << (first ? "" : ", ") << jsonStr(r.keyword) << ": " << r.nodes;
                first = false;
            }
            if (res.keptByOpaqueSets > 0) {
                jf << (first ? "" : ", ") << "\"(unreadable *SET_NODE_* variants)\": "
                   << res.keptByOpaqueSets;
                first = false;
            }
            if (res.keptByUnreadableAux > 0)
                jf << (first ? "" : ", ") << "\"(unreadable beam-family lines)\": " << res.keptByUnreadableAux;
        }
        jf << "},\n";
        jf << "  \"unknown_keyword_kept\": [";
        for (size_t i = 0; i < res.keptByUnknown.size(); ++i)
            jf << (i ? ", " : "") << "{\"keyword\": " << jsonStr(res.keptByUnknown[i].keyword)
               << ", \"nodes\": " << res.keptByUnknown[i].nodes << "}";
        jf << "],\n";
        jf << "  \"force_deleted_despite_unknown\": " << res.forceDeletedDespiteUnknown << ",\n";
        jf << "  \"element_keywords_opaque\": [";
        for (size_t i = 0; i < sc.elemOpaqueKws.size(); ++i)
            jf << (i ? ", " : "") << jsonStr(sc.elemOpaqueKws[i]);
        jf << "],\n";
        jf << "  \"bbox_before\": " << boxJson(before) << ",\n";
        jf << "  \"bbox_after\": " << boxJson(after) << ",\n";
        jf << "  \"sets_pruned\": [";
        for (size_t i = 0; i < pruned.size(); ++i)
            jf << (i ? ", " : "") << "{\"sid\": " << pruned[i].sid
               << ", \"removed\": " << pruned[i].removed
               << ", \"kept\": " << pruned[i].kept << "}";
        jf << "],\n";
        jf << "  \"sets_emptied\": " << setsEmptied << ",\n";
        jf << "  \"verify\": "
           << (wrote && o.verify
                   ? "{\"undefined_by_elements\": " + std::to_string(vr.undefByElement) +
                     ", \"undefined_set_members\": " + std::to_string(vr.undefSetMembers) +
                     ", \"undefined_kept\": " + std::to_string(vr.undefKept) + "}"
                   : "null")
           << ",\n";
        jf << "  \"warnings\": [";
        for (size_t i = 0; i < warnings.size(); ++i)
            jf << (i ? ", " : "") << jsonStr(warnings[i]);
        jf << "]\n}\n";
        if (std::string why; !KooRemapper::deck_write::finish(jf, o.reportPath, &why)) {   // 디스크가 차면 잘린 파일을 rc 0 으로 냈다(L-18)
            console.error("report 쓰기가 멈췄다: " + why);
            return 1;
        }
        console.info("report: " + o.reportPath);
    }

    if (wrote && o.verify && !vr.clean()) return 1;
    return 0;
}
