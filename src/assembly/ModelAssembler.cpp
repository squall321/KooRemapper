#include "assembly/ModelAssembler.h"
#include "parser/NodeRefs.h"   // 지운 절점을 가리키는 칸의 정본 표(oneFieldCards · definitionNodeCards · listCardOf)
#include "parser/InitialStressCard.h"   // *INITIAL_STRESS_SOLID · _SHELL 카드 1 정본(I10×8)
#include "parser/IncludeScan.h"
#include "commands/cnrb2solid.h"
#include "commands/hfdamp.h"
#include "commands/battery.h"
#include "battery/BatteryIdShift.h"   // battery 덱의 번호를 족마다 옮긴다(assemble battery)
#include "assembly/DeflectionGrid.h"
#include "assembly/FormulaEvaluator.h"
#include "assembly/ClosedLoop.h"
#include "assembly/IndentProfile.h"
#include "assembly/ShellCurvature.h"
#include "assembly/WarpageGrid.h"
#include "parser/KFileReader.h"
#include "parser/IdAllocator.h"   // 번호를 한 길로 — 인클루드 닫힘까지 본 최대값 위로
#include "parser/MaterialIds.h"   // 재질 번호 공용 훑기 — 쌓인 재질 묶음 · 열 재질 · 덧붙임 카드(2026-11-08)
#include "parser/DeckScan.h"      // keywordToken — `*INCLUDE ±` 를 알아보려고
#include "parser/DeckWriter.h"    // deck_write — 덱 쓰기 실패를 공용 기록에(잘린 덱을 rc 0 으로 내지 않는다)
#include "parser/CardCut.h"       // isKeywordLine · isCommentLine — 절점 · 요소 번호 겹침 판정(info)
#include "parser/ElementCardLayout.h"   // 요소 카드 줄 수 판정 — 리더와 쓰기가 같은 표를 쓴다
#include "parser/OrthoRotation.h"     // `_ORTHO` A · D 를 요소의 국소 회전으로(bend · warpage · 2026-12-04)
#include "parser/GridCardWalk.h"     // 셸 요소 두께 카드(*ELEMENT_SHELL_THICKNESS) — warpage 가 읽는다(이월 적용과 같은 걸음)
#include "parser/ShellReader.h"
#include "parser/DynainWriter.h"
#include "mapper/ShellMapper.h"
#include "analysis/ElementAnalyzer.h"
#include "analysis/StrainTensor.h"
#include "analysis/StressTensor.h"
#include "analysis/MaterialModel.h"
#include "validation/ElementQualityChecker.h"
#include "validation/IntersectionDetector.h"
#include "validation/MaterialCardValidator.h"
#include "util/Validator.h"
#include "util/ContactKeywords.h"
#include "util/YamlComment.h"          // yamlResolvePath — YAML 안 상대 경로 공통 규칙
#include "util/RelPath.h"              // relpathOf — 주 덱 폴더 기준 상대 경로(이월 적용과 같은 셈)
#include "util/StrictJson.h"           // stripBom — 재질 DB 맨 앞의 BOM(B12)
#include "commands/contact_helpers.h"   // ct_getPreset — 단독 contact 와 같은 짧은 이름 표
#include <filesystem>
#include <fstream>
#include <sstream>
#include <iomanip>
#include <iostream>
#include <algorithm>
#include <limits>
#include <cmath>
#include <cstdio>
#include <unordered_map>
#include <unordered_set>
#include <set>
#include <cstdint>
#include <cstring>
#include <tuple>
#include <deque>
#include <functional>

// Knowledge graph (lat.md):
//   @lat: [[modules/assembly]]

namespace KooRemapper {

// 정의는 아래 익명 이름공간에 있다 — 한 번역 단위의 익명 이름공간은 하나라 여기 선언도 그 안에 둬야
// 같은 함수를 가리킨다(밖에 두면 다른 함수가 되어 호출이 모호해진다).
namespace { static int bc_findMaxSetNodeId(const std::vector<std::string>& rawLines); }

namespace {
// 줄들에서 `*SECTION_*` 블록마다 첫 데이터 카드의 SECID(공백 토큰 — `2.0` 을 2 로 읽는다) — SECID → 그 블록들(키워드 줄 · 키워드),
// 나온 차례. 아래 `cur_scanSectionIds`(있나 · 종류) 와 번호 커서의 바닥(옛 첫 카드 셈 — 밑으로 내려가지 않게)이 쓴다. 두 번 정의 판정은
// 카드 묶음 셈(`cur_scanSectionSets`)이 맡는다(11-08 — 쌓인 묶음까지 · StepForge 와 같은 줄에서 멈춘다).
std::map<int, std::vector<std::pair<size_t, std::string>>> cur_scanSectionDefs(const std::vector<std::string>& lines) {
    std::map<int, std::vector<std::pair<size_t, std::string>>> defs;
    for (size_t i = 0; i < lines.size(); ++i) {
        const std::string& l = lines[i];
        // 키워드 · 주석은 1열의 `*` · `$` 뿐이다(리더 · LS-DYNA 와 같다 · 3차 3판 L-09) — 예전엔 들여 쓴 `*` 제목(「  *front」)에서 블록을 끊고
        // 들여 쓴 `$` 제목(「  $5 tube」)을 주석으로 건너 SECID 를 못 읽거나 둘째 카드를 SECID 로 읽었다
        if (!deckscan::isKeywordLine(l)) continue;
        std::string up = l;
        for (auto& c : up) c = (char)std::toupper((unsigned char)c);
        if (up.rfind("*SECTION_", 0) != 0) continue;
        // `_TITLE` 이면 제목줄이 한 줄 더 있다 — 그것을 SECID 로 읽으면 이 스캐너도 같은 맹점을
        // 갖게 된다(`ld_findMaxSetSegmentId` 가 정확히 그래서 틀렸다).
        int skip = (up.find("_TITLE") != std::string::npos) ? 1 : 0;
        for (size_t j = i + 1; j < lines.size(); ++j) {
            const std::string& d = lines[j];
            size_t h = d.find_first_not_of(" \t\r");
            if (deckscan::isKeywordLine(d)) break;
            if (!d.empty() && d[0] == '$') continue;
            // `_TITLE` 의 제목 줄은 비어 있어도 그 줄이다(LS-DYNA · StepForge 는 빈 줄도 카드로 읽는다). 예전엔 빈 줄을 먼저 건너뛰어
            // SECID 카드를 제목으로 버리고 두께 줄(`3.0`)을 SECID 3 으로 읽었다 — 이월 적용이 PID 3 을 part_duplicate 로 거짓 거절했다(11-08 #4)
            if (skip > 0) { --skip; continue; }
            if (h == std::string::npos) continue;   // 제목 뒤의 빈 줄은 건너뛴다(예전 그대로)
            // 첫 칸의 정수. `rsCardFields` 는 이 파일 뒤쪽에 있어 여기서 못 쓴다 — 첫 칸만
            // 필요하므로 공백 토큰 하나로 충분하다(10칸 덱이든 8칸 덱이든 SECID 는 첫 칸이다).
            std::istringstream iss(d);
            int sid = 0;
            if (iss >> sid && sid > 0) defs[sid].emplace_back(i, deckscan::kwBare(deckscan::keywordToken(l)));
            break;                      // 첫 데이터 카드만 본다
        }
    }
    return defs;
}

// 줄들에서 `*SECTION_*` 첫 데이터 카드의 SECID(→ 그 키워드, 먼저 나온 것) — 파트가 참조하지 않는 섹션도 번호를 차지한다.
// 주 덱과 인클루드 파일이 **같은 규칙**으로 센다(loadBaseModel · raiseMaxIdsOverIncludes). 이월 적용(2026-11-07)이 같은 훑기로
// 「그 SECID 가 덱에 있나 · 셸 섹션인가」를 본다(`definedSectionIds`).
std::map<int, std::string> cur_scanSectionIds(const std::vector<std::string>& lines) {
    std::map<int, std::string> ids;
    for (const auto& [sid, d] : cur_scanSectionDefs(lines)) ids.emplace(sid, d.front().second);
    return ids;
}

// ★섹션 블록을 **카드 묶음**으로 가른다 — StepForge 리더(591d5b5 `card_sets` · `card_set_rows`)와 같은 규칙(적대적 검토 11-08 #2).
// 한 키워드 아래 묶음 한 벌의 데이터 줄 수(묶음마다 오는 `_TITLE` 제목 줄은 뺀다)를 매뉴얼이 Card 1 칸으로 정하는 꼴만 다 읽는다 —
//   `*SECTION_SOLID` 1(ELFORM 101~105 는 모름) · `*SECTION_SHELL` 2 + ICOMP 1 이면 각도 카드 ceil(NIP/8)(NIP 0 = 2 점 · ELFORM 101~105 는
//   모름) · `*SECTION_TSHELL` 1 + 같은 각도 카드. ICOMP 가 0 · 1 밖이거나 칸이 정수가 아니면 모름. 정수 칸은 10진 실수 꼴의 정수도 받는다
//   (`carryover::integralField` — NIP `5.000e+00`). 빈 줄도 카드다(끝의 빈 줄만 여백) · 1열의 `$` 주석은 건너뛴다(들여쓴 `$` 줄은 데이터 · 11-08).
// 그 밖의 꼴(보 · 이산 · SPH · EFG · SPG · PERI · IGA …)과 묶음을 못 가른 자리(행 수를 모름 · 묶음의 SECID 칸이 숫자가 아님)부터는 행마다 첫
// 칸의 숫자를 넉넉히 센다(`loose` — 그 블록의 SECID 는 그 안 어느 행의 첫 칸이다 · StepForge `secid_bound`). 예전엔 모든 블록의 모든 행을
// 넉넉히 세어 제목(`2024` · `12 mm plate`) · 정수 두께(`12`) · 정수 각도(`90`)가 「가장 큰 SECID」 가 되었다 — 정상 계획의 새 섹션을
// 이월 적용이 `secid_order` 로 거절하고(StepForge 는 받는 덱) 공용 커서가 쓸데없이 올랐다(8f6761a · 9298665 의 퇴행).
struct CurSectionSets {
    std::map<int, std::vector<std::pair<size_t, std::string>>> defs;   // SECID → (그 묶음의 Card 1 줄, 키워드) — 나온 차례
    std::set<int> loose;                                                // 못 가른 자리부터의 행마다 첫 칸 숫자
};

// 묶음 한 벌의 데이터 줄 수 — 모르면 -1(StepForge `card_set_rows`)
int cur_sectionSetRows(const std::string& base, const std::string& card1, int w) {
    if (base != "*SECTION_SOLID" && base != "*SECTION_SHELL" && base != "*SECTION_TSHELL") return -1;
    if (card1.find(',') != std::string::npos) return -1;   // 자유 형식 — 칸 자리를 모른다
    auto at = [&](size_t k, long long& v) {
        const std::string f = card1.size() > k * static_cast<size_t>(w) ? card1.substr(k * static_cast<size_t>(w), static_cast<size_t>(w)) : "";
        return carryover::integralField(f, v);              // 빈 칸은 0
    };
    long long elform = 0, nip = 0, icomp = 0;
    if (!at(1, elform)) return -1;
    if (base != "*SECTION_TSHELL" && elform >= 101 && elform <= 105) return -1;   // 사용자 정의 요소 — 딸린 카드 수를 그 카드의 값이 정한다
    if (base == "*SECTION_SOLID") return 1;
    if (!at(3, nip) || !at(6, icomp) || (icomp != 0 && icomp != 1)) return -1;
    const long long angles = icomp == 1 ? ((nip > 0 ? nip : 2) + 7) / 8 : 0;
    if (angles > 1000000) return -1;
    return (base == "*SECTION_SHELL" ? 2 : 1) + static_cast<int>(angles);
}

// 줄의 첫 칸(고정폭 w · 콤마 줄은 첫 콤마 앞)이 정수 글자면 그 값 — 부호 `+` · 앞의 0 · 칸 폭을 다 채운 수도 받는다(공용 `deckscan::digitsField` —
// 재질 MID 훑기 `matids` 가 둘째 소비자다). 못 가른 자리의 넉넉한 셈이 쓴다 — 실수 꼴은 세지 않는다(두께 `2.0` 과 가를 수 없다)
bool cur_digitsField(const std::string& l, int w, int& v) { return deckscan::digitsField(l, w, v); }

// 묶음의 SECID 칸(자리를 안다 — Card 1 첫 칸) — 정수 글자(`cur_digitsField`)에 더해 실수 꼴의 정수 값(`6.0` · `6.000e+00`)도 그 정수로 읽는다.
// 옛 첫 카드 셈(`cur_scanSectionDefs` — 공백 토큰)과 리더(`KFileReader::parseInt`)가 `6.0` 을 6 으로 읽고, 정수 칸의 실수 꼴은 이 리포가
// `carryover::integralField` 하나로 읽는다(NIP `5.000e+00` · D-681). 예전엔 쌓인 묶음의 `7.0` 을 못 읽어 그 자리부터 넉넉히 셌는데 그 셈도
// 실수를 안 세어 SECID 7 을 놓쳤다 — 이월 적용이 「9.0」 옆에 새 섹션 9 를 썼다(적대적 검토 11-08 S8)
bool cur_setIdField(const std::string& l, int w, int& v) {
    if (cur_digitsField(l, w, v)) return true;
    long long x = 0;
    if (!carryover::integralField(deckscan::firstField(l, w), x) || x <= 0 || x > std::numeric_limits<int>::max()) return false;
    v = static_cast<int>(x);
    return true;
}

// ★블록 하나를 카드 묶음으로 가른 것 — 섹션 훑기(`cur_scanSectionSets`) · 모래시계 훑기 · 묶음째 지우기(`cur_removeCardSets`)가 같은
// 가르기를 쓴다(2026-11-22 · 미룬 결함 3차 3판 L-10 — 예전엔 matswap · cclip 이 첫 묶음의 번호만 보고 블록을 통째로 지워 쌓인 이웃
// 묶음까지 잃었다). `rows` 는 블록의 데이터 줄(빈 줄 포함 · 1열 `$` 주석 뺌 · 끝의 빈 줄 뺌), 묶음마다 (rows 의 첫 자리 · 줄 수 · 번호).
// 줄 수가 -1 인 묶음은 행 수를 모르는 꼴(그 자리부터 끝까지 — 그 안에 묶음이 여럿일 수 있다)이다.
struct CurCardSetBlock {
    size_t kwLine = 0, end = 0;          // 키워드 줄 · 블록 다음 줄(다음 키워드)
    std::string kw;
    int w = 10;
    size_t t = 0;                        // 묶음마다 오는 제목 줄 수
    std::vector<size_t> rows;
    struct Set { size_t a; long long len; int id; };
    std::vector<Set> sets;               // 번호를 읽은 묶음(나온 차례)
    size_t rest = std::string::npos;     // 가르지 못한 자리(rows 의 자리)
    bool known = true;                   // false 면 rest 부터는 꼴을 모른다
};

// prefix 로 시작하는 블록마다 — rowsOf(base, Card 1, w) 가 묶음 한 벌의 데이터 줄 수(제목 뺌 · 모르면 -1)
template <class RowsOf>
std::vector<CurCardSetBlock> cur_cardSetBlocks(const std::vector<std::string>& lines, const char* prefix, RowsOf rowsOf) {
    std::vector<CurCardSetBlock> out;
    const int deckFw = deckFieldWidth(lines);
    for (size_t i = 0; i < lines.size();) {
        const std::string& l = lines[i];
        // 키워드는 1열의 `*` 뿐이다(리더 · LS-DYNA 와 같다 · 3차 3판 L-09) — 예전엔 들여 쓴 `*` 줄(`*SECTION_SHELL_TITLE` 의 제목 「  *front」)에서
        // 블록을 끊어 그 묶음의 SECID 를 못 읽었다(새 섹션이 그 번호를 다시 냈다)
        if (!deckscan::isKeywordLine(l)) { ++i; continue; }
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(l));
        // 줄 목록은 고른 블록만 만든다(3차 3판 L-15 — 예전엔 `*NODE` 처럼 수백만 줄인 남의 블록도 줄 번호를 다 모은 뒤 버렸다 · 300 만 절점에서
        // 한 번에 수십 MB)
        const bool want = kw.rfind(prefix, 0) == 0;
        size_t j = i + 1;
        std::vector<size_t> rows;   // 블록의 데이터 줄(빈 줄 포함 · 주석 뺌)
        for (; j < lines.size(); ++j) {
            if (deckscan::isKeywordLine(lines[j])) break;
            if (!want) continue;
            // 주석은 **1열의 `$`** 뿐이다(Vol_I 17862 「A dollar sign "$" in column one precedes a comment」 · 리더 `isCommentLine` 과 같다) —
            // 들여쓴 `$` 줄은 데이터다(제목 「  $5 tube」). 예전엔 그 줄을 주석으로 건너 묶음이 한 줄 밀렸고, 묶음의 SECID 칸이 실수 꼴을
            // 받게 되자(S8) 둘째 카드의 두께 `1.0` 을 SECID 1 로 읽어 진짜 SECID 2 를 놓쳤다(새 섹션이 2 를 다시 냈다 · 11-08 S8 의 퇴행)
            if (!lines[j].empty() && lines[j][0] == '$') continue;
            rows.push_back(j);
        }
        if (!want) { i = j; continue; }
        CurCardSetBlock blk;
        blk.kwLine = i;
        blk.end = j;
        blk.kw = kw;
        while (!rows.empty() && lines[rows.back()].find_first_not_of(" \t\r") == std::string::npos) rows.pop_back();
        blk.w = keywordFieldWidth(l, deckFw) == 20 ? 20 : 10;
        const bool title = kw.size() > 6 && kw.compare(kw.size() - 6, 6, "_TITLE") == 0;
        const std::string base = title ? kw.substr(0, kw.size() - 6) : kw;
        const size_t t = blk.t = title ? 1 : 0;
        std::vector<std::pair<size_t, long long>> starts;   // (자리, 줄 수 — 제목 포함 · 모르면 -1)
        for (size_t a = 0; a < rows.size();) {
            if (a + t >= rows.size()) { blk.rest = a; break; }                    // 묶음이 제목 줄에서 끝났다
            const int n = rowsOf(base, lines[rows[a + t]], blk.w);
            if (n < 0) { blk.rest = a; blk.known = false; break; }                // 행 수를 모르는 꼴 · 못 읽은 칸
            if (a + t + static_cast<size_t>(n) > rows.size()) { blk.rest = a; break; }   // 마지막 묶음이 모자란다(읽은 만큼)
            starts.emplace_back(a, static_cast<long long>(t + n));
            a += t + static_cast<size_t>(n);
        }
        if (blk.rest != std::string::npos)
            starts.emplace_back(blk.rest, blk.known ? static_cast<long long>(rows.size() - blk.rest) : -1);
        for (const auto& [a, len] : starts) {
            if (a + t >= rows.size()) break;
            int sid = 0;
            if (!cur_setIdField(lines[rows[a + t]], blk.w, sid)) { blk.rest = a; blk.known = false; break; }   // 묶음의 번호 칸이 수가 아니다
            blk.sets.push_back({a, len, sid});
        }
        blk.rows = std::move(rows);
        out.push_back(std::move(blk));
        i = j;
    }
    return out;
}

std::vector<CurCardSetBlock> cur_sectionBlocks(const std::vector<std::string>& lines) {
    return cur_cardSetBlocks(lines, "*SECTION_", [](const std::string& base, const std::string& c1, int w) {
        return cur_sectionSetRows(base, c1, w);
    });
}

// `*HOURGLASS`(·`_TITLE`) — 묶음 한 벌은 Card 1 한 줄이다(Vol_I *HOURGLASS: HGID IHQ QM IBQ Q1 Q2 QB/VDC QW)
std::vector<CurCardSetBlock> cur_hourglassBlocks(const std::vector<std::string>& lines) {
    return cur_cardSetBlocks(lines, "*HOURGLASS", [](const std::string& base, const std::string&, int) {
        return base == "*HOURGLASS" ? 1 : -1;
    });
}

CurSectionSets cur_scanSectionSets(const std::vector<std::string>& lines) {
    CurSectionSets out;
    for (const auto& blk : cur_sectionBlocks(lines)) {
        for (const auto& st : blk.sets) out.defs[st.id].emplace_back(blk.rows[st.a + blk.t], blk.kw);
        // 넉넉한 셈은 못 가른 묶음의 **제목 줄 다음**부터 — `rest` 는 늘 묶음의 첫 줄이고 `_TITLE` 이면 그 줄은 꼴을 몰라도 제목이다(StepForge
        // 리더). 예전엔 그 줄부터 세어 `*SECTION_SEATBELT_TITLE` 의 제목 `2024` 가 가장 큰 SECID 가 되었다 — 이월 적용이 정상 계획을
        // secid_order 로 거절하고 커서가 2025 로 뛰었다(적대적 검토 11-08 S10). 그 뒤에 쌓인 묶음의 제목은 자리를 몰라 그대로 센다(넉넉히)
        if (blk.rest != std::string::npos && !blk.known)
            for (size_t r = blk.rest + blk.t; r < blk.rows.size(); ++r) {
                int v = 0;
                if (cur_digitsField(lines[blk.rows[r]], blk.w, v)) out.loose.insert(v);
            }
    }
    return out;
}

// 그 번호의 묶음만 지운다(prefix 블록 전부) — 묶음을 다 지운 블록은 키워드 줄 · 주석까지 지운다. 줄 수를 모르는 묶음(꼴을 모름 · 못 가른
// 자리)이면 지우지 않고 kept 를 올린다(이웃 묶음을 잃지 않게 — 안 쓰이는 정의는 남아도 덱이 선다). 지운 묶음 수를 돌려준다
int cur_removeCardSets(std::vector<std::string>& lines, const std::vector<CurCardSetBlock>& blocks, int id, int& kept) {
    std::vector<bool> rm(lines.size(), false);
    int n = 0;
    for (const auto& blk : blocks) {
        size_t left = blk.sets.size() + (blk.rest != std::string::npos && !blk.known && (blk.sets.empty() || blk.sets.back().len >= 0) ? 1 : 0);
        size_t gone = 0;
        for (const auto& st : blk.sets) {
            if (st.id != id) continue;
            if (st.len < 0) { ++kept; continue; }
            for (long long k = 0; k < st.len; ++k) rm[blk.rows[st.a + static_cast<size_t>(k)]] = true;
            ++gone;
            ++n;
        }
        if (gone > 0 && gone == left)
            for (size_t k = blk.kwLine; k < blk.end; ++k) rm[k] = true;   // 남은 묶음이 없다 — 블록째(키워드 · 주석 · 빈 줄)
    }
    if (n > 0) {
        std::vector<std::string> out;
        out.reserve(lines.size());
        for (size_t k = 0; k < lines.size(); ++k) if (!rm[k]) out.push_back(lines[k]);
        lines = std::move(out);
    }
    return n;
}

// 번호 커서가 볼 가장 큰 SECID — 카드 묶음의 SECID · 못 가른 자리의 행 숫자 · 옛 첫 카드 셈(공백 토큰 — `2.0` 을 2 로 읽는다) 가운데
// 가장 큰 것. 옛 셈보다 내려가지 않는다(적대적 검토 11-08 #2 — `2.0` 으로 쓴 SECID 를 새 셈이 못 읽어 offset 이 2 를 다시 냈다)
int cur_scanMaxSectionId(const std::vector<std::string>& lines) {
    const auto s = cur_scanSectionSets(lines);
    int m = s.defs.empty() ? 0 : s.defs.rbegin()->first;
    if (!s.loose.empty()) m = std::max(m, *s.loose.rbegin());
    const auto first = cur_scanSectionIds(lines);
    if (!first.empty()) m = std::max(m, first.rbegin()->first);
    return m;
}

// 덱이 쓰는 SECID — 위 셋의 합(이월 적용의 새 SECID 겹침). 행 수를 아는 꼴은 묶음의 SECID 만 · 모르는 꼴은 넉넉히
std::set<int> cur_scanSectionIdsInUse(const std::vector<std::string>& lines) {
    const auto s = cur_scanSectionSets(lines);
    std::set<int> out = s.loose;
    for (const auto& [sid, d] : s.defs) { (void)d; out.insert(sid); }
    for (const auto& [sid, kw] : cur_scanSectionIds(lines)) { (void)kw; out.insert(sid); }
    return out;
}

// 줄들에서 `*MAT_*` 가 **정의하는** MID — 공용 재질 번호 훑기(`parser/MaterialIds.h` · 2026-11-08)에 맡긴다. 리더(`KFileReader`)는 재질
// **다섯 종류**만 읽어 `baseMesh_.materials` 에 담는다 — 그 밖의 재질(`*MAT_PLASTIC_KINEMATIC` 등)도 번호는 차지한다(재현: `*MAT_PLASTIC_KINEMATIC 2`
// 가 있는 덱에 czm 이 `*MAT_COHESIVE_MIXED_MODE 2` 를 냈다, rc 0). 빼는 것 — 열 재질(`*MAT_THERMAL_*` · 번호 이름 `*MAT_T01`~`*MAT_T18` —
// TMID 는 MID 와 독립된 번호다, Vol II 159546-159548)과 `*MAT_ADD_*`(있는 재질 · 파트에 덧붙인다). MID 칸은 표준 · I10 에서 10칸, long 에서
// 20칸이다(Vol_I 19353). ★한 키워드 아래 쌓인 재질(Card Sets)도 센다 — 묶음 한 벌의 행 수를 매뉴얼이 정하는 꼴은 다 읽고, 모르는 꼴은 행마다
// 첫 칸 숫자를 넉넉히(커서만) 센다. 예전엔 블록마다 첫 카드만 보아 쌓인 둘째 MID 를 새 재질이 다시 냈다(적대적 검토 11-08 (g)).
bool cur_isThermalMaterial(const std::string& kw) { return cards::isThermalMaterialKeyword(kw); }   // 공용 판정(CardFields.h)
// MID → 정의마다 그 묶음의 Card 1 줄(나온 차례) — 같은 MID 를 두 묶음이 정의하면 둘 다 담는다(이월 적용의 「손대는 PID 의 MID 가 두 번
// 정의됐나」 — StepForge 권고 D-681 · 쌓인 묶음끼리도 센다).
std::map<int, std::vector<size_t>> cur_scanMaterialDefs(const std::vector<std::string>& lines) { return matids::definitionLines(lines); }
// 정의된 MID(쌓인 묶음까지) — 「있나」 · 「그 재질이 인클루드에만 있나」(`materialsReachable` · 2026-10-17)
std::set<int> cur_scanMaterialIds(const std::vector<std::string>& lines) { return matids::defined(lines); }
// 번호 커서 — 정의 ∪ 모르는 꼴 블록의 행마다 첫 칸 숫자의 최대(새 MID 가 쌓인 재질과 겹치지 않게)
int cur_scanMaxMaterialId(const std::vector<std::string>& lines) { return matids::maxId(lines); }

// 줄들에서 `*PART` **변형** 키워드가 정의하는 PID 최대값. 맨 `*PART`(·`_TITLE`)는 리더가 읽어 담는다 —
// 변형은 리더가 건너뛰는데 번호는 차지한다(재현: `*PART_CONTACT 3` 옆에 czm 이 PID 3 을 냈다, rc 0).
// 정의 꼴(Vol_I 215905-216095 · 217025-217100 · 218569-218680).
//   `*PART_{INERTIA·REPOSITION·CONTACT·PRINT·ATTACHMENT_NODES·AVERAGED·FIELD}` — Card 1 제목 · Card 2 첫 칸 PID
//   `*PART_COMPOSITE_*` — Card 1 제목 · (첫 칸이 `OPTCARD` 면 선택 Card 2) · Card 3 첫 칸 PID
//   `*PART_STACKED_ELEMENTS` — Card 1 제목 · Card 2 PIDREF · Card 3 마다 PIDi(층마다 새 파트)
// 가리키기만 하는 것(`_MODES`·`_MOVE`·`_SENSOR`·`_ANNEAL`·`_ADAPTIVE_FAILURE`)은 세지 않는다.
// ⚠ 옵션형 블록 하나에 파트가 여럿이면 **첫 파트만** 센다 — 옵션 카드 수가 옵션마다 다르고 INERTIA 의 Card 6 은
//    선택이라(216041) 줄 수를 확정 못 한다. 실사용 6,053장에서 변형으로 파트를 정의한 것은 `*PART_COMPOSITE` 1건,
//    여러 파트 블록은 0이다. `*PART_DUPLICATE` 가 오프셋으로 만드는 번호도 세지 않는다(실사용 0).
// 같은 훑기로 PID(→ 그 키워드, 먼저 나온 것)를 모은다 — 이월 적용(2026-11-07)이 「그 PID 는 맨 `*PART` 가 아니라 변형이다」를 말하려고 쓴다.
std::map<int, std::string> cur_scanPartVariantIds(const std::vector<std::string>& lines) {
    static const char* const kDefOpts[] = {"INERTIA", "REPOSITION", "CONTACT", "PRINT", "ATTACHMENT", "NODES",
                                           "AVERAGED", "FIELD"};
    enum class Form { None, Opts, Composite, Stacked };
    std::map<int, std::string> ids;
    const int deckFw = deckFieldWidth(lines);
    for (size_t i = 0; i < lines.size(); ++i) {
        if (deckscan::isDataLine(lines[i])) continue;
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(lines[i]));
        if (kw.rfind("*PART_", 0) != 0) continue;
        const std::string rest = kw.substr(6);
        Form form = Form::None;
        if (rest.rfind("COMPOSITE", 0) == 0) {
            form = Form::Composite;
        } else if (rest == "STACKED_ELEMENTS") {
            form = Form::Stacked;
        } else {
            bool all = !rest.empty();
            std::istringstream ss(rest);
            std::string tok;
            while (all && std::getline(ss, tok, '_'))
                all = std::any_of(std::begin(kDefOpts), std::end(kDefOpts),
                                  [&](const char* o) { return tok == o; });
            if (all) form = Form::Opts;
        }
        if (form == Form::None) continue;
        const int fw = keywordFieldWidth(lines[i], deckFw) == 20 ? 20 : 10;
        bool heading = true;
        bool first = true;
        for (size_t j = i + 1; j < lines.size(); ++j) {
            const std::string& d = lines[j];
            size_t h = d.find_first_not_of(" \t");
            if (deckscan::isKeywordLine(d)) break;   // 1열 규칙(3차 7판)
            if (h != std::string::npos && d[h] == '$') continue;
            if (heading) { heading = false; continue; }          // Card 1 제목(비어 있을 수 있다)
            if (form == Form::Composite && first && d.rfind("OPTCARD", 0) == 0) continue;   // 선택 Card 2
            first = false;
            const int pid = deckscan::fieldInt(deckscan::cardFields(d, fw), 0);
            if (pid > 0) ids.emplace(pid, kw);
            if (form != Form::Stacked) break;                    // 첫 파트의 PID 만
        }
    }
    return ids;
}

int cur_scanMaxPartVariantId(const std::vector<std::string>& lines) {
    const auto ids = cur_scanPartVariantIds(lines);
    return ids.empty() ? 0 : ids.rbegin()->first;
}

// 줄들에서 `*SET_*` 의 SID 최대값(모든 종류를 한 통으로).
// *SET_..._TITLE 은 키워드 다음 줄이 제목이다 — 예전엔 그 제목 줄을 SID 로 읽으려다 실패하고
// inSet 을 꺼 버려 진짜 SID 줄을 영영 못 봤다. 그러면 maxSetId_ 가 0 으로 남아
// 새로 만드는 *SET_SEGMENT 가 덱에 이미 있는 세트와 같은 번호로 난다.
// 줄들의 `*SET_*` SID 전부(모든 종류를 한 통으로 · 블록의 첫 데이터 줄 · `_TITLE` 이면 제목 다음) — 번호 커서(`cur_scanMaxSetId`)와 battery 의
// 겹침 판정(`batteryTakenSpans`)이 같은 훑기를 쓴다(3차 3판 L-16 — 예전엔 같은 규칙의 사본이 둘이었다)
void cur_setIdsIn(const std::vector<std::string>& lines, std::vector<long long>& out) {
    bool inSet = false, needTitle = false;
    for (const auto& l : lines) {
        // 키워드 · 주석은 1열의 `*` · `$` 뿐이다(리더 · LS-DYNA 와 같다 · 3차 3판 L-09) — 예전엔 들여 쓴 제목(「  *rim」 · 「  $rim」)에서
        // 세트를 닫거나 제목을 주석으로 건너 SID 를 못 세었다(새 세트가 그 번호를 다시 냈다)
        if (deckscan::isKeywordLine(l)) {
            const std::string kw = deckscan::kwBare(deckscan::keywordToken(l));
            inSet = kw.rfind("*SET_", 0) == 0;
            needTitle = inSet && kw.find("_TITLE") != std::string::npos;
            continue;
        }
        if (!inSet || (!l.empty() && l[0] == '$')) continue;
        // 제목 줄은 비어 있을 수 있다 — 건너뛰면 구성원 값을 SID 로 읽어
        // maxSetId_ 가 어긋나고 새로 만드는 세트가 덱의 세트와 번호로 부딪친다.
        if (needTitle) { needTitle = false; continue; }
        try {
            const int sid = std::stoi(l);
            if (sid > 0) out.push_back(sid);
        } catch (...) {}
        inSet = false;
    }
}

int cur_scanMaxSetId(const std::vector<std::string>& lines) {
    std::vector<long long> ids;
    cur_setIdsIn(lines, ids);
    long long m = 0;
    for (long long v : ids) m = std::max(m, v);
    return static_cast<int>(m);
}
}  // namespace

bool ModelAssembler::loadBaseModel(const std::string& filename) {
    // 0. `flatten_includes` — 닫힘을 펼친 덱(주 덱 옆 임시 파일)을 읽는다. 경로 기준(baseModelPath_)과 개행은 원본이다.
    include_closure::FlatDeck flat;
    if (flattenIncludes_) {
        std::string why;
        if (!flat.make(filename, why)) { errorMessage_ = "flatten_includes: " + why; return false; }
        if (flat.active()) {
            ConsoleOutput fc;
            fc.info("flatten_includes: 인클루드 " + std::to_string(flat.files()) +
                    "개를 펼쳐 한 덱으로 고친다 — 산출은 홀로 선다(*INCLUDE 없음)");
        }
    }
    const std::string src = flat.active() ? flat.path() : filename;
    // 1. Parse with KFileReader for structural queries
    KFileReader reader;
    try {
        baseMesh_ = reader.readFile(src);
    } catch (const std::exception& e) {
        errorMessage_ = "Failed to load base model: " + std::string(e.what());
        return false;
    }

    // 2. Read raw lines for text preservation
    rawLines_.clear();
    baseModelPath_ = filename;
    std::ifstream file(src);
    if (!file.is_open()) {
        errorMessage_ = "Cannot open base model for raw read: " + filename;
        return false;
    }
    yamlSkipBOM(file);   // 맨 앞 BOM 은 건너뛴다(리더와 같다) — 안 떼면 원본 `*KEYWORD` 줄이 키워드로 안 읽혀 한 번 더 실린다
    deckNewline_ = deck_newline::detect(filename);   // 뗀 CR 을 쓸 때 되붙이기 위해 기억한다
    deckFinalNewline_ = deck_newline::endsWithNewline(filename);   // 말미 개행 유무도 기억한다
    std::string line;
    while (std::getline(file, line)) {
        if (!line.empty() && line.back() == '\r') {
            line.pop_back();
        }
        rawLines_.push_back(line);
    }
    file.close();

    // 3. Track max IDs
    maxNodeId_ = baseMesh_.getMaxNodeId();
    maxElementId_ = baseMesh_.getMaxElementId();
    // 바닥(`idMaxima`)은 리더가 담지 않는 요소 족까지 센다 — 보 · 이산 · 질량 · 안전띠 · 플롯 · 줄 수를 모르는 변형(2026-11-07 ·
    // `gridReaderReadsKeyword` — 솔리드 · 티쉘 옵션 변형은 2026-12-04 · D17 부터 리더가 담아 메시가 센다)
    maxAuxElementId_ = nonGridElementMaxId(rawLines_);
    // 스칼라 절점(`*NODE_SCALAR` — 보 `_WARPAGE` 의 SN)도 절점 번호를 차지한다 — 리더는 `*NODE` 만 담는다(셋째 묶음)
    maxNodeId_ = std::max(maxNodeId_, scalarNodeMaxId(rawLines_));

    maxPartId_ = 0;
    maxSectionId_ = 0;
    for (const auto& [pid, part] : baseMesh_.parts) {
        if (pid > maxPartId_) maxPartId_ = pid;
        if (part.sectionId > maxSectionId_) maxSectionId_ = part.sectionId;
    }
    // 리더가 건너뛰는 `*PART` 변형도 번호를 차지한다(`cur_scanMaxPartVariantId` 머리말).
    maxPartId_ = std::max(maxPartId_, cur_scanMaxPartVariantId(rawLines_));
    // ⚠ **파트가 참조하지 않는 `*SECTION` 카드도 세어야 한다.** 위 루프는 `Part::sectionId` 만
    // 보므로, 덱에 있지만 아무 파트도 안 쓰는 섹션을 놓친다. 그러면 `++maxSectionId_` 가 그
    // 번호를 **다시 발행**하고 같은 종류 SECID 가 중복된다 — LS-DYNA 는 그 덱에서 멈춘다.
    //
    // 실측(2026-09-28): `restack_base.k` 에 아무도 안 쓰는 `*SECTION_SOLID 2` 를 넣고 restack 을
    // 돌리면 산출 덱의 SECID 가 `[1, 2, 2, 3, 4]` 가 된다(47줄·53줄). rc=0 이었다.
    maxSectionId_ = std::max(maxSectionId_, cur_scanMaxSectionId(rawLines_));
    maxMaterialId_ = 0;
    for (const auto& [mid, mat] : baseMesh_.materials) {
        if (mid > maxMaterialId_) maxMaterialId_ = mid;
    }
    // 리더가 모르는 재질 종류도 번호를 차지한다(`cur_scanMaxMaterialId` 머리말).
    maxMaterialId_ = std::max(maxMaterialId_, cur_scanMaxMaterialId(rawLines_));

    // Scan rawLines_ for *SET_* IDs to initialize maxSetId_.
    // *SET_..._TITLE 은 키워드 다음 줄이 제목이다 — 예전엔 그 제목 줄을 SID 로 읽으려다 실패하고
    // inSet 을 꺼 버려 진짜 SID 줄을 영영 못 봤다. 그러면 maxSetId_ 가 0 으로 남아
    // 새로 만드는 *SET_SEGMENT 가 덱에 이미 있는 세트와 같은 번호로 난다.
    initMaxSetIdFromRawLines();

    // ── 인클루드 닫힘까지 센다 (2026-10-16) ─────────────────────────────────
    // 위 3번이 정한 max ID 는 **이 덱 안에서만** 센 값이다. assemble 이 쓰는 `KFileReader::readFile` 도
    // rawLines_ 도 `*INCLUDE` 안을 읽지 않는다(주 덱을 고쳐 쓰는 op 이라서다). 실사용 인클루드 덱 88장 중 83장에서 그 값이 닫힘의 최대값보다 작았다(NODE·ELEM,
    // SET 은 38장) — 아래 apply* 들이 인클루드에 이미 있는 번호를 다시 낼 수 있었다. 같은 종류의 ID 가
    // 둘이면 LS-DYNA 는 키워드 단계에서 멈춘다. 그래서 닫힘을 읽어 **같은 규칙으로** 센 값 위로 올린다.
    // 인클루드가 없으면 아무것도 안 바뀐다(번호·바이트 그대로).
    // (2026-09-25 P0-6 은 「모른다고 말하기」까지였다 — 이제 읽고, 못 본 자리만 말한다.)
    //
    // ⚠ 경고는 콘솔 전용이다. 덱에 쓰면 출력 바이트가 변한다.
    // ⚠ rc 를 건드리지 않는다. 하류(플랫폼 워커·pyKooCAE REMAP 스텝)가 rc≠0 이면 체인을 멈춘다.
    readIncludeClosure();
    raiseMaxIdsOverIncludes();
    noteModelInputs(filename, flat.active());
    loadMaxima_ = idMaxima();   // battery 가 「로드 뒤 커서로 낸 번호」(그 위 ~ 그때 커서)를 센다(2026-11-08)

    return true;
}

// rawLines_ 에서 *SET_* 의 SID 를 훑어 maxSetId_ 를 채운다.
// *SET_..._TITLE 은 키워드 다음 줄이 제목이다 — 예전엔 그 제목 줄을 SID 로 읽으려다 실패하고
// inSet 을 꺼 버려 진짜 SID 줄을 영영 못 봤다. 그러면 maxSetId_ 가 0 으로 남아
// 새로 만드는 *SET_SEGMENT 가 덱에 이미 있는 세트와 같은 번호로 난다.
void ModelAssembler::initMaxSetIdFromRawLines() {
    maxSetId_ = cur_scanMaxSetId(rawLines_);
}

// 이월 적용(CarryoverApply.cpp)이 번호 커서와 **같은 훑기**로 덱의 정의를 본다 — 사본을 두지 않으려고 여기서 내준다.
// 줄을 받는다 — 판 2 의 인클루드 덱은 펼친 닫힘 전체를 본다(2026-11-07)
std::set<int> ModelAssembler::definedMaterialIds(const std::vector<std::string>& lines) { return cur_scanMaterialIds(lines); }
std::map<int, std::string> ModelAssembler::definedSectionIds(const std::vector<std::string>& lines) { return cur_scanSectionIds(lines); }
std::set<int> ModelAssembler::sectionIdsInUse(const std::vector<std::string>& lines) { return cur_scanSectionIdsInUse(lines); }
int ModelAssembler::sectionIdTop(const std::vector<std::string>& lines) { return cur_scanMaxSectionId(lines); }
int ModelAssembler::hourglassIdTop(const std::vector<std::string>& lines) {
    int m = 0;
    for (const auto& blk : cur_hourglassBlocks(lines))
        for (const auto& st : blk.sets) m = std::max(m, st.id);
    return m;
}
int ModelAssembler::removeSectionSets(std::vector<std::string>& lines, int secid, int& kept) {
    return cur_removeCardSets(lines, cur_sectionBlocks(lines), secid, kept);
}
int ModelAssembler::removeHourglassSets(std::vector<std::string>& lines, int hgid, int& kept) {
    return cur_removeCardSets(lines, cur_hourglassBlocks(lines), hgid, kept);
}
std::map<int, std::vector<size_t>> ModelAssembler::materialDefinitionLines(const std::vector<std::string>& lines) {
    return cur_scanMaterialDefs(lines);
}
// 두 번 정의 판정(④)은 카드 묶음 셈을 쓴다 — 쌓인 묶음끼리 겹친 SECID 까지 세고 `_TITLE` 의 빈 제목 줄도 제목이다(StepForge 리더의
// `dup_sections` 와 같은 줄에서 멈춘다 · 11-08 #4). 자리는 그 묶음의 Card 1 줄
std::map<int, std::vector<size_t>> ModelAssembler::sectionDefinitionLines(const std::vector<std::string>& lines) {
    std::map<int, std::vector<size_t>> out;
    for (const auto& [sid, d] : cur_scanSectionSets(lines).defs)
        for (const auto& at : d) out[sid].push_back(at.first);
    return out;
}
std::map<int, std::string> ModelAssembler::definedPartVariantIds(const std::vector<std::string>& lines) { return cur_scanPartVariantIds(lines); }

// battery 의 산출 접두사 — YAML 안의 상대 경로라 **그 값을 적은 YAML 의 폴더** 기준이다(§3.1(a) · 2026-11-07): assemble 의
// `output` 은 assemble YAML 폴더, battery 설정의 `output` 은 그 설정 폴더(단독 battery 와 같다). 예전엔 둘 다 작업 폴더 기준이라
// `assemble cfg/a.yaml` 이 battery 덱을 작업 폴더에 쓰고 cfg/ 의 주 덱에는 찾을 수 없는 이름을 적었다. applyBattery · planRunWrites 가 같이 쓴다
static std::string ma_batteryOutput(const std::string& opOutput, const std::string& cfgOutput,
                                    const std::string& configDir, const std::string& cfgPath) {
    if (!opOutput.empty()) return yamlResolvePath(configDir, opOutput);
    const size_t cut = cfgPath.find_last_of("/\\");
    return yamlResolvePath(cut == std::string::npos ? std::string() : cfgPath.substr(0, cut), cfgOutput);
}

// 주 덱에 적을 `*INCLUDE` 이름 — 솔버와 include_closure 는 **주 덱 폴더** 기준으로 읽는다(Vol_I 181591). YAML 에 절대 경로로
// 적은 값(`written`)이면 적은 그대로 둔다. 상대로 적은 값은 YAML 폴더가 절대 경로여도(플랫폼은 설정을 절대 경로로 준다) 상대 이름이다
// ★그 이름은 주 덱이 **실제로 놓인** 폴더에서 풀린다 — 커널은 `..` 를 링크가 가리키는 실제 폴더의 부모로 푼다(2026-11-08 · 6차
//   검토 G8). 글자 셈(relpathOf)은 링크를 풀지 않아, 주 덱 폴더가 링크(`output: link/out` · link → deep/x/real)면 `../cfg/bt.k` 가
//   deep/x/cfg 의 없는 파일을 가리켰다. 글자 셈이 실제로 그 덱에 닿으면 그대로 두고(링크 아래로 내려가는 이름은 그대로 산다),
//   아니면 두 쪽을 실제 경로(weakly_canonical)로 펴고 다시 센다
static std::string ma_includeName(const std::string& path, const std::string& deckDir, const std::string& written) {
    const bool writtenAbs = !written.empty() && (written[0] == '/' || written[0] == '\\' ||
                                                 (written.size() >= 2 && written[1] == ':'));
    if (path.empty() || writtenAbs) return path;
    const std::string lexical = util::relpathOf(path, deckDir);   // 이월 적용의 인클루드 목록과 같은 셈(util/RelPath.h)
    namespace fs = std::filesystem;
    std::error_code ec;
    const fs::path realDir = fs::weakly_canonical(fs::absolute(deckDir.empty() ? fs::path(".") : fs::path(deckDir), ec), ec);
    if (ec) return lexical;
    const fs::path realDeck = fs::weakly_canonical(fs::absolute(path, ec), ec);
    if (ec) return lexical;
    const fs::path viaLexical = fs::weakly_canonical(realDir / lexical, ec);
    if (!ec && viaLexical == realDeck) return lexical;
    return util::relpathOf(realDeck.string(), realDir.string());
}

// 카드 줄의 첫 칸 번호 — **칸대로**(1~fw열 · 앞에 쉼표가 있으면 그 앞 · LS-DYNA 와 같다) 읽은 것과, 어긋난 줄의 너그러운 읽기
// (`deckscan::cardFields` — 칸 하나에 공백이 끼면 공백 토큰으로 바뀐다)를 다 센다(넘치게 — 2026-11-08 · 최종 검토 R1). 너그러운 읽기만
// 쓰면 「번호 + 제목」 카드(접촉 ID 카드 `CID I10 + HEADING A70` · `*DEFINE_FUNCTION` 의 `FID + HEADING`)의 `         3Metal-Metal thermal`
// 이 토큰 「3Metal-Metal」 이 되어 번호를 놓쳤다 — battery 접촉이 기존 CID 3 과 겹친 채 rc 0
static void ma_firstIds(const std::string& line, int fw, std::vector<long long>& out) {
    int strict = 0;
    if (deckscan::digitsField(line, fw, strict)) out.push_back(strict);
    const int loose = deckscan::fieldInt(deckscan::cardFields(line, fw), 0);
    if (loose > 0 && loose != strict) out.push_back(loose);
}

// 줄들이 정의하는 번호 — battery 덱을 얹을 때 이미 쓰는 번호(`batteryTakenSpans`)를 모으는 몫 가운데 공용 커서가 없는 족(2026-11-08):
// 열 재질(TMID — `cur_isThermalMaterial`) · 모래시계(HGID) · 곡선 이름공간(`*DEFINE_CURVE*` · `*DEFINE_TABLE*` · `*DEFINE_FUNCTION*` —
// LS-DYNA 는 곡선 · 표 · 함수가 번호를 나눈다). 첫 데이터 카드(제목 다음)의 첫 칸 — `cur_scanMaterialDefs` 와 같은 칸 읽기
static void ma_definedIdsIn(const std::vector<std::string>& lines, int fam, std::vector<long long>& out) {
    const int deckFw = deckFieldWidth(lines);
    for (size_t i = 0; i < lines.size(); ++i) {
        if (deckscan::isDataLine(lines[i])) continue;
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(lines[i]));
        bool want = false;
        if (fam == bat::FAM_TMAT) want = kw.rfind("*MAT_", 0) == 0 && cur_isThermalMaterial(kw);
        else if (fam == bat::FAM_HOURGLASS) want = kw == "*HOURGLASS" || kw == "*HOURGLASS_TITLE";
        else if (fam == bat::FAM_CURVE)
            want = kw.rfind("*DEFINE_CURVE", 0) == 0 || kw.rfind("*DEFINE_TABLE", 0) == 0 || kw.rfind("*DEFINE_FUNCTION", 0) == 0;
        if (!want) continue;
        const int fw = keywordFieldWidth(lines[i], deckFw) == 20 ? 20 : 10;
        const bool titled = kw.find("_TITLE") != std::string::npos;
        // `*HOURGLASS` 는 한 블록에 정의가 여럿이다(카드마다 · `_TITLE` 이면 제목 · 카드 짝마다) — 나머지 족은 블록마다 하나다
        const bool every = (fam == bat::FAM_HOURGLASS);
        size_t pos = 0;
        for (size_t j = i + 1; j < lines.size(); ++j) {
            const std::string& d = lines[j];
            const size_t h = d.find_first_not_of(" \t");
            if (deckscan::isKeywordLine(d)) break;   // 1열 규칙(3차 7판)
            if (h != std::string::npos && d[h] == '$') continue;
            const size_t k = pos++;
            if (titled && k % 2 == 0) continue;   // 제목 줄은 비어 있을 수 있다
            ma_firstIds(d, fw, out);   // `*DEFINE_FUNCTION` 의 첫 카드는 FID + HEADING — 칸대로 읽는다(R1)
            if (!every) break;
        }
    }
}

// 덱 글자에서 번호 발급이 보는 **정의 카드 머리**만 남긴다(2026-11-08 · `addedDecks_`) — 키워드 줄마다 그 블록의 주석 아닌 첫
// 데이터 줄 셋(제목 · Card 1 · Card 2). `inclMax` 의 훑기들(세트 · 곡선 · 접촉 · CNRB · ICID · 재질 · 모래시계 · 열 재질)은 모두 제목
// 다음 첫 카드만 읽는다 — `*HOURGLASS` 는 카드마다 정의라 다 둔다. 번호가 커서로 지켜지는 큰 블록(`*NODE` · `*ELEMENT_*` ·
// `*INITIAL_*`)은 통째로 뺀다
static std::vector<std::string> ma_definitionHeaders(const std::string& text) {
    std::vector<std::string> keep;
    std::istringstream in(text);
    std::string l;
    bool skip = false, every = false;
    int left = 0;
    while (std::getline(in, l)) {
        if (!l.empty() && l[0] == '*') {
            const std::string kw = deckscan::kwBare(deckscan::keywordToken(l));
            skip = kw.rfind("*NODE", 0) == 0 || kw.rfind("*ELEMENT_", 0) == 0 || kw.rfind("*INITIAL_", 0) == 0;
            every = kw.rfind("*HOURGLASS", 0) == 0;
            left = 3;
            if (!skip) keep.push_back(l);
            continue;
        }
        if (skip || (!l.empty() && l[0] == '$')) continue;
        if (every || left > 0) {
            keep.push_back(l);
            --left;
        }
    }
    return keep;
}

// ★대상이 인클루드 안에만 있는가(헤더의 주석 참조). 판정 자료는 `raiseMaxIdsOverIncludes` 가 같은 리더로 센 것이다.
static std::string ma_flattenHint() {
    return " — 고쳐 쓰는 op 은 주 덱만 고친다. `flatten_includes: true` 를 주면 인클루드 닫힘을 펼쳐 홀로 서는 한 덱으로 "
           "고친다. 아니면 그 파일을 model 로 직접 주라";
}

bool ModelAssembler::variantTargetsRefused(const std::vector<int>& pids, const std::string& opName) {
    if (baseMesh_.elementVariants.empty()) return false;
    std::set<int> want;
    for (int p : pids) if (p > 0) want.insert(p);
    std::map<std::string, size_t> byKw;   // 키워드 → 수
    int firstEid = 0, firstPid = 0;
    for (const auto& [eid, v] : baseMesh_.elementVariants) {
        if (removedElementIds_.count(eid)) continue;
        auto it = baseMesh_.elements.find(eid);
        if (it == baseMesh_.elements.end()) continue;
        if (!want.empty() && !want.count(it->second.partId)) continue;
        const std::string kw = (v.kw >= 0 && static_cast<size_t>(v.kw) < baseMesh_.variantKeywords.size())
                                   ? baseMesh_.variantKeywords[static_cast<size_t>(v.kw)] : std::string("?");
        ++byKw[kw];
        if (firstEid == 0 || eid < firstEid) { firstEid = eid; firstPid = it->second.partId; }
    }
    if (byKw.empty()) return false;
    std::string list;
    for (const auto& [kw, n] : byKw) list += (list.empty() ? "" : " · ") + kw + " " + std::to_string(n) + "개";
    errorMessage_ = opName + ": 대상에 옵션 변형 요소가 있다(" + list + " — 첫 요소 " + std::to_string(firstEid) + " · PID " +
                    std::to_string(firstPid) + "). 새 요소로 바꾸거나 차수를 바꾸면 그 덧카드(ORTHO 재질 방향 · DOF 스칼라 절점 · BETA · "
                    "COMPOSITE 층)를 새 카드에 물려줄 규칙이 아직 없어 바꾸지 않는다 — target_pid(s) 로 그 파트를 빼고 돌린다(D17 · 2026-12-04)"
                    " — 출력 파일을 쓰지 않았습니다";
    return true;
}

// ★변형 요소 물려주기 규칙(2026-12-04 · 사용자 결정 「변형 요소 물려주기 규칙」) — 물려주는 뜻
//   · 쪼개는 op(refine · split · fillet 의 야코비안 고침) — 자식은 부모 안에 놓이므로 부모의 키워드 · 덧카드를 **그대로** 받는다:
//     `_ORTHO` 의 A · D(전역 재질 벡터 — D = 0 이면 A1 = BETA 각) · 변환 옵션(`_H8TOH20` … — 육면체 자식 · `_TET4TOTET10` — 사면체 자식) ·
//     셸 COMPOSITE 층(refine 의 면내 쪼갬 — 층 두께 · 각 그대로). fillet 이 육면체를 사면체로 나누면 변환 옵션은 꼴이 달라 거절
//   · 차수를 바꾸는 op(convert · elform 올림 · 내림) — 같은 요소다: `_ORTHO` · `_DOF` 는 키워드 · 덧카드 그대로 절점 줄만 10 · 20 · 8 절점으로.
//     변환 옵션은 convert 가 그 차수로 바꾸면 할 일을 마쳐 옵션을 뗀다(`_TET4TOTET10` + tet10 · `_H8TOH20` + hex20 — 다른 차수(`_H8TOH27` …)면
//     거절). 절점 수 옵션(`_H20` …)은 elform 내림이 떼고 8 절점으로(convert · 올림은 이미 2차라 거절)
//   · 뜻이 정해지지 않은 것(거절 — 결정 거리) — `_DOF` 의 스칼라 절점(NS)을 쪼갠 자식에 나누기 · 2차(절점 수 옵션) 요소 쪼개기 · 두께 셸
//     변형(`_BETA` · `_COMPOSITE`) · 셸 COMPOSITE 의 차수 바꾸기 · 여러 옵션을 쌓은 꼴의 옵션 떼기. restack · merge · tetremesh · meshfix 는
//     새 요소가 한 부모 안에 놓이지 않아(층 경계 · 다시 나눈 사면체) 물려줄 부모가 하나로 정해지지 않는다 — 예전처럼 거절
std::string ModelAssembler::inheritBlock(int eid, InheritOp op, const std::string& convertTo) const {
    const auto* v = baseMesh_.variantOf(eid);
    if (!v || v->kw < 0 || static_cast<size_t>(v->kw) >= baseMesh_.variantKeywords.size()) return std::string();
    const std::string& kw = baseMesh_.variantKeywords[static_cast<size_t>(v->kw)];
    const ElementKeywordInfo info = parseElementKeyword(kw);
    std::vector<std::string> opts;
    {
        const std::string base = info.family == ElemFamily::SOLID ? "*ELEMENT_SOLID" : info.family == ElemFamily::TSHELL ? "*ELEMENT_TSHELL" : "*ELEMENT_SHELL";
        std::istringstream rest(kw.size() > base.size() ? kw.substr(base.size() + 1) : std::string());
        for (std::string t; std::getline(rest, t, '_');) if (!t.empty() && t != "TITLE") opts.push_back(t);
    }
    auto has = [&](const char* o) { return std::find(opts.begin(), opts.end(), o) != opts.end(); };
    const bool dof = has("DOF"), ortho = has("ORTHO");
    const bool nodeCount = info.optionNodes > 0, conversion = info.conversion;
    if (info.family == ElemFamily::TSHELL) return kw + " — 두께 셸 변형(BETA 각 · 층)을 쪼개거나 차수를 바꿀 뜻이 정해지지 않았다";
    if (info.family == ElemFamily::SHELL) {
        if (op == InheritOp::Refine) return std::string();   // 면내 쪼갬 — 층(두께 · 각 · MID) 그대로
        return kw + " — 셸 COMPOSITE 의 차수를 바꿀 뜻이 정해지지 않았다";
    }
    const bool split = op == InheritOp::Refine || op == InheritOp::Split || op == InheritOp::Fillet;
    if (split) {
        if (dof) return kw + " — DOF 스칼라 절점(NS)을 쪼갠 자식 요소에 나눌 뜻이 정해지지 않았다";
        if (nodeCount) return kw + " — 2차 요소(절점 수 옵션)를 쪼개 2차 자식을 짓지 않는다";
        if (conversion && op == InheritOp::Fillet) return kw + " — 육면체를 사면체로 나누면 변환 옵션의 꼴이 맞지 않는다";
        (void)ortho;
        return std::string();
    }
    // 차수를 바꾸는 op — 같은 요소
    if (op == InheritOp::ElformDown) {
        // 변환 옵션(`_TET4TOTET10` · `_H8TOH20` …)을 1차 ELFORM 으로 내리면 옵션을 떼고 맨 카드로(2026-12-04 · 「열셋 모두 고친다」 9 — 옵션은
        //   섹션 ELFORM 이 2차여야 한다 · Vol_I *ELEMENT_SOLID Remark 1 「the element type must be specified as either 16 or 17」). 쌓은 꼴은 거절
        if (conversion) return opts.size() > 1 ? kw + " — 변환 옵션을 다른 옵션과 쌓은 꼴의 옵션 떼기는 정하지 않았다" : std::string();
        if (nodeCount && opts.size() > 1) return kw + " — 절점 수 옵션을 다른 옵션과 쌓은 꼴의 옵션 떼기는 정하지 않았다";
        return std::string();
    }
    // Convert · ElformUp
    if (nodeCount) return kw + " — 이미 2차 요소다(절점 수 옵션)";
    if (conversion) {
        const bool tet = has("TET4TOTET10"), h20 = has("H8TOH20");
        if ((convertTo == "tet10" && !tet) || (convertTo == "hex20" && tet)) return std::string();   // 그 convert 가 고르지 않는 꼴(사면체 · 육면체)
        if (opts.size() > 1) return kw + " — 변환 옵션을 다른 옵션과 쌓은 꼴의 옵션 떼기는 정하지 않았다";
        if ((convertTo == "tet10" && tet) || (convertTo == "hex20" && h20)) return std::string();
        return kw + " — 변환 옵션이 바꿀 차수와 " + convertTo + " 가 다르다";
    }
    return std::string();   // ORTHO · DOF — 키워드 · 덧카드 그대로 절점 줄만
}

bool ModelAssembler::variantInheritRefused(const std::vector<int>& pids, const std::string& opName, InheritOp op, const std::string& convertTo) {
    const bool shellDofSplit = op == InheritOp::Refine && !baseMesh_.elementScalarNodes.empty();
    if (baseMesh_.elementVariants.empty() && !shellDofSplit) return false;
    std::set<int> want;
    for (int p : pids) if (p > 0) want.insert(p);
    std::map<std::string, size_t> why;
    int firstEid = 0, firstPid = 0;
    for (const auto& [eid, v] : baseMesh_.elementVariants) {
        (void)v;
        if (removedElementIds_.count(eid)) continue;
        auto it = baseMesh_.elements.find(eid);
        if (it == baseMesh_.elements.end()) continue;
        if (!want.empty() && !want.count(it->second.partId)) continue;
        const std::string w = inheritBlock(eid, op, convertTo);
        if (w.empty()) continue;
        ++why[w];
        if (firstEid == 0 || eid < firstEid) { firstEid = eid; firstPid = it->second.partId; }
    }
    // 셸 `_DOF`(맨 셸 갈래가 읽는다 — 변형 표에 없다)가 스칼라 절점을 쓰면 refine 의 면내 쪼갬은 그 NS 를 자식에 나눌 뜻이 정해지지 않았다 —
    //   솔리드 `_DOF` 쪼개기와 같은 거절(2026-12-04). 예전엔 자식을 맨 *ELEMENT_SHELL 로 써 NS 가 글 없이 사라졌다(rc 0)
    if (shellDofSplit) {
        for (const auto& [eid, ns] : baseMesh_.elementScalarNodes) {
            (void)ns;
            if (baseMesh_.variantOf(eid) || removedElementIds_.count(eid)) continue;
            auto it = baseMesh_.elements.find(eid);
            if (it == baseMesh_.elements.end() || it->second.type != ElementType::QUAD4) continue;
            if (!want.empty() && !want.count(it->second.partId)) continue;
            ++why["*ELEMENT_SHELL_DOF — DOF 스칼라 절점(NS)을 쪼갠 자식 요소에 나눌 뜻이 정해지지 않았다"];
            if (firstEid == 0 || eid < firstEid) { firstEid = eid; firstPid = it->second.partId; }
        }
    }
    if (why.empty()) return false;
    std::string list;
    for (const auto& [w, n] : why) list += (list.empty() ? "" : " · ") + w + " " + std::to_string(n) + "개";
    errorMessage_ = opName + ": 대상에 옵션 변형 요소가 있다(" + list + " — 첫 요소 " + std::to_string(firstEid) + " · PID " + std::to_string(firstPid) +
                    "). 물려줄 뜻이 정해지지 않아 바꾸지 않는다 — target_pid(s) 로 그 파트를 빼고 돌린다(2026-12-04 · 변형 요소 물려주기 규칙)"
                    " — 출력 파일을 쓰지 않았습니다";
    return true;
}

bool ModelAssembler::refuseJacobianVariants() {
    std::sort(jacobianVariantSkipped_.begin(), jacobianVariantSkipped_.end());
    std::string ids;
    for (size_t i = 0; i < jacobianVariantSkipped_.size() && i < 5; ++i) ids += (i ? ", " : "") + std::to_string(jacobianVariantSkipped_[i]);
    if (jacobianVariantSkipped_.size() > 5) ids += " …";
    errorMessage_ = "fillet: 음의 야코비안이 된 옵션 변형 요소 " + std::to_string(jacobianVariantSkipped_.size()) + "개(EID " + ids +
                    ")는 사면체로 쪼개면 덧카드(ORTHO 재질 방향 · DOF 스칼라 절점 …)를 물려줄 규칙이 없어 고치지 않는다 — fix_jacobian: false 로 "
                    "끄거나 그 파트를 빼고 돌린다(D17 · 2026-12-04) — 출력 파일을 쓰지 않았습니다";
    return false;
}

bool ModelAssembler::targetsReachable(const std::vector<int>& pids, const std::string& opName) {
    if (flattenIncludes_ || includeElemPidFile_.empty()) return true;
    std::set<int> mainPids;
    for (const auto& [eid, e] : baseMesh_.elements) { (void)eid; mainPids.insert(e.partId); }
    std::vector<int> want;
    for (int p : pids) if (p > 0) want.push_back(p);
    if (want.empty()) {
        // 「모든 파트」 — 주 덱에 고칠 요소가 하나도 없으면 아무것도 안 바꾼 덱이 나간다 → 멈춘다. 주 덱에 요소가 있으면 예전처럼
        // 그것을 고치되, 인클루드 안의 파트는 손대지 않았다고 **말한다**(마스터 덱 + 다른 파트 인클루드는 흔한 꼴이다).
        const auto& f = *includeElemPidFile_.begin();
        if (mainPids.empty()) {
            errorMessage_ = opName + ": 주 덱에 요소가 하나도 없다 — 요소는 인클루드 안에 있다(PID " + std::to_string(f.first) +
                            " — " + f.second + ")" + ma_flattenHint();
            return false;
        }
        std::string inc;
        size_t n = 0;
        for (const auto& [pid, file] : includeElemPidFile_) {
            if (mainPids.count(pid)) continue;
            if (n++ < 6) inc += (inc.empty() ? "" : ", ") + std::to_string(pid);
        }
        if (n > 0) {
            ConsoleOutput wc;
            wc.warning(opName + ": 인클루드 안의 파트 " + std::to_string(n) + "개(PID " + inc + (n > 6 ? " …" : "") +
                       ")는 고치지 않는다 — 주 덱의 파트만 고친다. 그것까지 고치려면 `flatten_includes: true`");
        }
        return true;
    }
    for (int p : want) {
        if (mainPids.count(p)) continue;
        auto it = includeElemPidFile_.find(p);
        if (it == includeElemPidFile_.end()) continue;   // 어디에도 없다 — 각 op 의 「not found」가 말한다
        errorMessage_ = opName + ": PID " + std::to_string(p) + " 의 요소가 인클루드 「" + it->second + "」 안에 있다" +
                        ma_flattenHint();
        return false;
    }
    return true;
}

bool ModelAssembler::materialsReachable(const std::vector<int>& mids, const std::string& opName) {
    if (flattenIncludes_ || incl_.files.empty()) return true;
    // 리더의 재질 표는 몇 종류만 담는다 — 정의 카드를 줄에서 직접 본다(`cur_scanMaterialIds` · 주 덱과 같은 규칙)
    const auto mainIds = cur_scanMaterialIds(rawLines_);
    for (int m : mids) {
        if (m <= 0 || mainIds.count(m)) continue;
        for (const auto& f : incl_.files) {
            if (!cur_scanMaterialIds(f.lines).count(m)) continue;
            errorMessage_ = opName + ": MID " + std::to_string(m) + " 이 인클루드 「" + f.path + "」 안에 정의돼 있다" +
                            ma_flattenHint();
            return false;
        }
    }
    return true;
}

// ★쓰기 관문이 볼 읽은 파일(헤더의 `noteInput` 주석) — 모델과 그 인클루드 닫힘. 펼쳤으면 rawLines_ 에 `*INCLUDE` 가 없어
//   incl_ 이 비므로 원본 닫힘을 다시 읽는다(펼친 산출이 인클루드 파일을 덮으면 원래 덱이 깨진다).
void ModelAssembler::noteModelInputs(const std::string& filename, bool flattened) {
    if (flattened) {
        for (auto& in : output_guard::modelInputs(filename)) {
            in.includeNames.clear();   // 펼친 산출은 `*INCLUDE` 를 싣지 않는다 — 이름을 가릴 일이 없다(L-06)
            guardInputs_.push_back(std::move(in));
        }
        return;
    }
    guardInputs_.push_back({filename, "model", output_guard::includeNamesOf(incl_)});
    for (const auto& f : incl_.files) guardInputs_.push_back({f.path, "model 의 인클루드"});
    // 깊이 상한을 넘은 이름의 파일 · 따라가지 않는 변형 인클루드(`*INCLUDE_TRANSFORM` …)의 파일도 — 산출 덱이 그 카드를 그대로 싣는다
    // (셋째 묶음 — 실측: convert 가 output 을 그 파일로 주면 rc 0 으로 덮었다 · `output_guard::modelInputs` 와 같은 목록)
    for (const auto& r : incl_.refs)   // 따라간 이름 · 순환은 이미 `files` 에 있다
        if (r.what != include_closure::NameRef::What::Followed && r.what != include_closure::NameRef::What::Cycle && !r.path.empty())
            guardInputs_.push_back({r.path, "model 의 인클루드"});
    for (const auto& n : incl_.notFollowed)
        if (!n.path.empty()) guardInputs_.push_back({n.path, "model 의 " + n.keyword + " 파일"});
}

void ModelAssembler::noteInput(const std::string& path, const std::string& role) {
    if (!path.empty()) guardInputs_.push_back({path, role});
}

void ModelAssembler::planWrite(const std::string& path) {
    if (!path.empty()) plannedWrites_.push_back(path);
}

bool ModelAssembler::planRunWrites(const std::vector<AssemblyOperation>& ops, const std::string& configDir,
                                   const std::string& outputPrefix, const std::string& who) {
    auto cfgPath = [&](const std::string& p) { return KooRemapper::yamlResolvePath(configDir, p); };
    // 루프 안에서 덱보다 먼저 쓰는 파일 — battery 덱은 주 덱이 `*INCLUDE` 로 가리키는 산출이고, warpage 진단 셋은 덮여도 되는
    // 곁 파일이다(op 하나에 target_pids 둘도 같은 셋을 차례로 덮는다)
    std::vector<std::string> batteryDecks, debugFiles;
    for (const auto& op : ops) {
        switch (op.type) {
        case AssemblyOperation::REPLACE:
            noteInput(cfgPath(op.replace.detailFlat), "detail_flat");
            noteInput(cfgPath(op.replace.shellBent), "shell_bent");
            noteInput(cfgPath(op.replace.simpleBent), "simple_bent");
            break;
        case AssemblyOperation::BEND:
            if (op.bend.source == "dat") noteInput(cfgPath(op.bend.datFile), "dat_file");
            if (op.bend.source == "dat_pair") {
                noteInput(cfgPath(op.bend.datTop), "dat_top");
                noteInput(cfgPath(op.bend.datBottom), "dat_bottom");
            }
            break;
        case AssemblyOperation::WARPAGE: {
            // applyWarpage 의 규칙 그대로 — `/` · `X:` 만 절대 경로로 본다
            std::string dat = op.warpage.datFile;
            if (!configDir.empty() && !dat.empty() && dat[0] != '/' && !(dat.size() > 1 && dat[1] == ':'))
                dat = configDir + "/" + dat;
            noteInput(dat, "dat_file");
            if (op.warpage.debug)
                for (const char* sfx : {"_raw.dat", "_curvature.dat", "_warpage.vtk"})
                    debugFiles.push_back(cfgPath(op.warpage.debugPrefix) + sfx);   // applyWarpage 와 같이 YAML 폴더 기준
            break;
        }
        case AssemblyOperation::MATSWAP:
            noteInput(cfgPath(op.matswap.bundleFile), "재질 번들");
            break;
        case AssemblyOperation::MATDB:
            if (!op.matdb.databasePath.empty()) noteInput(cfgPath(op.matdb.databasePath), "재질 DB");
            break;
        case AssemblyOperation::UPDATE:
            noteInput(cfgPath(op.update.dynainFile), "dynain");
            break;
        case AssemblyOperation::BATTERY: {
            if (op.battery.configFile.empty()) break;
            const std::string bc = cfgPath(op.battery.configFile);
            noteInput(bc, "battery config");
            try {
                BatteryConfig cfg = parseBatteryConfig(bc);
                cfg.output = ma_batteryOutput(op.battery.output, cfg.output, configDir, bc);   // applyBattery 와 같은 규칙
                if (op.battery.useInclude) batteryDecks.push_back(batteryKFilePath(cfg));   // 펼치면(use_include: false) 쓰는 덱이 없다
            } catch (const std::exception&) {
                // 못 읽으면 applyBattery 가 아무것도 쓰기 전에 같은 까닭으로 멈춘다
            }
            break;
        }
        default:
            break;
        }
    }
    if (batteryDecks.empty() && debugFiles.empty()) return true;   // 루프 안 쓰기가 없다 — 덱 쓰기(writeOutput)의 관문이 본다
    // ★진단 셋끼리는 같아도 된다(2026-11-08 · 6차 검토 G2) — 같은 접두사의 warpage 둘이면 뒤가 앞을 덮을 뿐이다. 예전엔 둘을
    //   다른 쓸 파일로 견줘 기본 접두사(debug/warp)의 warpage 둘이 「같은 파일」 rc 1 이었다. 입력 · 덱 산출 · battery 덱과는 계속 견준다
    std::vector<std::string> midRun = batteryDecks;
    for (const auto& d : debugFiles) {
        bool seen = false;
        for (size_t k = batteryDecks.size(); k < midRun.size() && !seen; ++k) seen = include_closure::sameFile(midRun[k], d);
        if (!seen) midRun.push_back(d);
    }
    std::string why;
    if (output_guard::findClash(midRun, guardInputs_, why)) {
        errorMessage_ = who + ": " + why + " — 처리 루프가 덱보다 먼저 쓰는 파일이다. 출력 파일을 쓰지 않았습니다";
        return false;
    }
    // ★덱 산출도 루프 **전에** 입력과 견준다(2026-11-08 · 6차 검토 G4) — 예전엔 덱 쓰기(writeOutput)에서야 보아, 걸려도 그 앞에
    //   battery 덱 · 진단 셋을 이미 써 두고 「출력 파일을 쓰지 않았습니다」 였다. 규칙은 writeOutput 의 관문과 같다(in-place 를
    //   허락한 실행이면 덱만 주 덱 그 자체여도 된다). 덱(.k)은 늘 쓴다.
    //   ★`.dynain` 은 이 실행이 그것을 쓸 때만 견준다 — 덱 쓰기와 같은 판정(처리가 응력을 냈다 · dynain_embed 가 아니다)이라 루프
    //   전에는 모른다. 루프 안 쓰기 직전마다 그때까지 응력이 났으면 견주고(`guardDynainBeforeMidRun`), 아니면 덱 쓰기의 관문이 본다
    //   (최종 검토 R2 — 89b4d70 판은 쓴다고 보고 견줘, 문서의 map + prestress 고리(m.k 가 m.dynain 을 끌어온다) 위 in-place assemble 이
    //   battery · warpage deform 진단만 있어도 「같은 파일」 rc 1 이었다. `.dynain` 은 battery 덱(`…_phaseN.k`) · 진단 셋(`_raw.dat` …)과
    //   이름이 같을 수 없다)
    const std::string deckOut = outputPrefix + ".k";
    std::vector<output_guard::Input> deckReads;
    for (const auto& in : guardInputs_) {
        if (!(inPlaceAllowed_ && in.role == "model" && include_closure::sameFile(in.path, baseModelPath_))) deckReads.push_back(in);
        else deckReads.push_back({"", in.role, in.includeNames});   // in-place 는 경로만 뺀다 — 인클루드 이름 자리는 그대로 본다(L-06)
    }
    if (output_guard::findClash({deckOut}, deckReads, why)) {
        errorMessage_ = why + " — 출력 파일을 쓰지 않았습니다: " + deckOut +
                        " / an output is the same file as an input or another output; nothing written";
        return false;
    }
    runOutputPrefix_ = outputPrefix;   // 루프 안 쓰기 직전의 `.dynain` 견주기가 쓴다
    std::vector<std::string> withDeck{deckOut};
    withDeck.insert(withDeck.end(), midRun.begin(), midRun.end());
    if (output_guard::findClash(withDeck, {}, why)) {
        errorMessage_ = who + ": " + why + " — 출력 파일을 쓰지 않았습니다";
        return false;
    }
    return true;
}

// ★루프 안 쓰기(battery 덱 · warpage 진단 셋) 직전 — 이 실행이 `.dynain` 을 쓸 것이 그때까지 정해졌으면(앞 처리가 응력을 냈다 ·
//   writeOutput 과 같은 판정) 그 dynain 을 읽은 파일과 견준다(2026-11-08 · 최종 검토 R2). 걸리면 그 곁 파일을 쓰지 않고 멈춘다 —
//   응력이 나기 전에 쓴 곁 파일은 남으니 말에 적는다
bool ModelAssembler::guardDynainBeforeMidRun(const std::string& who) {
    if (runOutputPrefix_.empty() || dynainEmbed_ || accumulatedResults_.empty()) return true;
    std::string why;
    if (!output_guard::findClash({runOutputPrefix_ + ".dynain"}, guardInputs_, why)) return true;
    errorMessage_ = who + ": " + why + " — 출력 파일을 쓰지 않았습니다: " + runOutputPrefix_ +
                    ".k / an output is the same file as an input or another output; nothing written" + midRunLeftover();
    return false;
}

// 곁 파일 자리의 열쇠 — 절대 · 정규화 경로(2026-12-04 · 리뷰 — 「dw/x」 · 「./dw/x」 를 다른 자리로 보아, 앞에서 쓴 「dw/x」 를 뒤의
//   「./dw/x」 가 실행 전부터 있던 것으로 적어 지우지 않았다)
static std::string midRunKey(const std::string& p) {
    std::error_code ec;
    std::filesystem::path a = std::filesystem::absolute(p, ec);
    if (ec) a = p;
    return a.lexically_normal().string();
}

void ModelAssembler::noteMidRunTarget(const std::string& path) {
    const std::string key = midRunKey(path);
    if (!midRunNoted_.insert(key).second) return;
    // ★링크는 따라가지 않고 그 이름이 있는지 본다(2026-12-04 · 리뷰) — exists() 는 링크를 따라가 끊긴 링크를 「없던 자리」 로 보고, 멈출
    //   때 실행 전부터 있던 그 링크를 지웠다(링크로 쓴 파일은 남았다). 이제 링크는 남기고, 가리키는 파일이 실행 전에 없었으면 이 실행이
    //   그 링크로 만든 것이라 멈출 때 그 파일을 지운다
    std::error_code ec;
    const auto st = std::filesystem::symlink_status(path, ec);
    if (ec || !std::filesystem::exists(st)) return;   // 없던 자리 — 이 실행이 만든다
    midRunPreExisting_.insert(key);
    if (!std::filesystem::is_symlink(st)) return;
    std::filesystem::path tgt = path;
    for (int hop = 0; hop < 40; ++hop) {   // 링크의 링크도 끝까지
        std::error_code e2;
        if (!std::filesystem::is_symlink(std::filesystem::symlink_status(tgt, e2))) break;
        const std::filesystem::path next = std::filesystem::read_symlink(tgt, e2);
        if (e2) break;
        tgt = next.is_absolute() ? next : tgt.parent_path() / next;
    }
    std::error_code e3;
    if (!std::filesystem::exists(tgt, e3)) midRunLinkTargets_[key] = midRunKey(tgt.string());
}

void ModelAssembler::removeMidRunWrites(std::vector<std::string>& removed, std::vector<std::string>& kept) {
    removed.clear();
    kept.clear();
    std::set<std::string> done;
    for (const auto& f : midRunWritten_) {
        const std::string key = midRunKey(f);
        if (!done.insert(key).second) continue;
        if (midRunPreExisting_.count(key)) {
            kept.push_back(f);
            // 끊긴 링크로 쓴 파일 — 이 실행이 만들었다(링크는 남긴다)
            auto lt = midRunLinkTargets_.find(key);
            if (lt != midRunLinkTargets_.end() && std::remove(lt->second.c_str()) == 0) removed.push_back(lt->second);
            continue;
        }
        if (std::remove(f.c_str()) == 0) removed.push_back(f);
    }
    // 진단 셋이 만든 폴더 — 깊은 것부터, 비었을 때만(std::filesystem::remove 는 빈 폴더만 지운다)
    for (auto it = midRunCreatedDirs_.rbegin(); it != midRunCreatedDirs_.rend(); ++it) {
        std::error_code ec;
        if (std::filesystem::is_directory(*it, ec) && std::filesystem::remove(*it, ec)) removed.push_back(*it + "/");
    }
    midRunWritten_.clear();
    midRunCreatedDirs_.clear();
}

std::string ModelAssembler::midRunLeftover() const {
    if (midRunWritten_.empty()) return std::string();
    std::string list;
    for (size_t i = 0; i < midRunWritten_.size() && i < 6; ++i) list += (i ? ", " : "") + midRunWritten_[i];
    if (midRunWritten_.size() > 6) list += " …";
    return " (처리 루프가 앞서 쓴 곁 파일은 남았다 — 그때는 이 실행이 dynain 을 쓸지 몰랐다: " + list + ")";
}

// 주 덱의 인클루드 닫힘을 읽는다 — 정본(`include_closure`)으로, 주 덱 폴더 기준.
// 못 본 자리(찾지 못한 이름 · 따라가지 않은 `*INCLUDE_*` · 깊이 상한)는 **여기서 한 번** 말한다.
// 발급은 op 마다 일어나지만 경고를 거기 두면 한 실행에 여러 번 찍힌다(사람이 센다).
void ModelAssembler::readIncludeClosure() {
    incl_ = include_closure::read(baseModelPath_, rawLines_);
    ConsoleOutput console;
    ids::warnGaps(console, incl_, "그 안의 번호(노드·요소·파트·섹션·재질·세트·곡선·접촉)와 겹쳐 낼 수 있습니다");
}

// 같은 스캐너를 인클루드 파일마다 돌린 최대값. 주 덱 값과의 max 는 부르는 쪽이 한다 —
// 주 덱 줄은 op 이 앞에서 고쳤을 수 있어(새 블록 삽입) 부르는 시점의 rawLines_ 를 봐야 한다.
int ModelAssembler::inclMax(const std::function<int(const std::vector<std::string>&)>& scan) const {
    int m = 0;
    for (const auto& f : incl_.files) m = std::max(m, scan(f.lines));
    for (const auto& d : addedDecks_) m = std::max(m, scan(d));   // 이 실행이 *INCLUDE 로 덧붙인 덱(assemble battery)
    return m;
}

// 멤버 커서를 인클루드 파일마다 **주 덱과 같은 규칙으로** 센 값 위로 올린다 — 같은 `KFileReader`
// (노드·요소·파트·파트의 SECID·재질), 같은 `*SECTION_` 첫 카드 훑기, 같은 `*SET_` 훑기.
// 그래야 「덱을 인클루드로 쪼갠 것」과 「쪼개지 않은 것」의 커서가 같다. 칸 폭이 갈리는 파일을 단정하지
// 않는 규칙은 `include_closure::readerMax` 머리말에 있다.
void ModelAssembler::raiseMaxIdsOverIncludes() {
    if (incl_.files.empty()) return;
    // 리더로 세는 것(노드·요소·파트·파트의 SECID·재질)과 「단정 못 함」 판정은 정본 한 곳에서 한다 —
    // 단독 발행자(tetremesh·meshfix·cclip)도 같은 것을 쓴다(`include_closure::readerMax`).
    const auto rm = include_closure::readerMax(rawLines_, baseModelPath_, incl_);
    includeElemPidFile_ = rm.elemPidFile;
    maxNodeId_ = std::max(maxNodeId_, rm.node);
    maxElementId_ = std::max(maxElementId_, rm.elem);
    maxPartId_ = std::max(maxPartId_, rm.part);
    maxSectionId_ = std::max(maxSectionId_, rm.partSection);
    maxMaterialId_ = std::max(maxMaterialId_, rm.material);
    // 리더가 건너뛰는 것(파트 변형·섹션 카드·모르는 재질·세트)은 주 덱과 같은 raw 훑기로
    for (const auto& f : incl_.files) {
        maxPartId_ = std::max(maxPartId_, cur_scanMaxPartVariantId(f.lines));
        maxSectionId_ = std::max(maxSectionId_, cur_scanMaxSectionId(f.lines));
        maxMaterialId_ = std::max(maxMaterialId_, cur_scanMaxMaterialId(f.lines));
        maxSetId_ = std::max(maxSetId_, cur_scanMaxSetId(f.lines));
        maxAuxElementId_ = std::max(maxAuxElementId_, nonGridElementMaxId(f.lines));   // 바닥 — 모든 요소 족(2026-11-07)
        maxNodeId_ = std::max(maxNodeId_, scalarNodeMaxId(f.lines));                    // 스칼라 절점도 절점 번호다(셋째 묶음)
    }
    ConsoleOutput console;
    ids::warnUnsure(console, rm.unsure);
}

bool ModelAssembler::loadRawOnly(const std::string& filename) {
    include_closure::FlatDeck flat;                // `flatten_includes` — loadBaseModel 과 같은 길
    if (flattenIncludes_) {
        std::string why;
        if (!flat.make(filename, why)) { errorMessage_ = "flatten_includes: " + why; return false; }
        if (flat.active()) {
            ConsoleOutput fc;
            fc.info("flatten_includes: 인클루드 " + std::to_string(flat.files()) +
                    "개를 펼쳐 한 덱으로 고친다 — 산출은 홀로 선다(*INCLUDE 없음)");
        }
    }
    rawLines_.clear();
    baseModelPath_ = filename;
    std::ifstream file(flat.active() ? flat.path() : filename);
    if (!file.is_open()) {
        errorMessage_ = "Cannot open model: " + filename;
        return false;
    }
    yamlSkipBOM(file);   // 맨 앞 BOM 은 건너뛴다(리더와 같다) — 안 떼면 원본 `*KEYWORD` 줄이 키워드로 안 읽혀 한 번 더 실린다
    deckNewline_ = deck_newline::detect(filename);   // 뗀 CR 을 쓸 때 되붙이기 위해 기억한다
    deckFinalNewline_ = deck_newline::endsWithNewline(filename);   // 말미 개행 유무도 기억한다
    std::string line;
    while (std::getline(file, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        rawLines_.push_back(line);
    }
    file.close();
    readIncludeClosure();   // 지역 커서(matdb 의 MID)가 인클루드까지 센다 — 멤버 커서는 이 길에서 안 쓴다
    noteModelInputs(filename, flat.active());
    return true;
}

bool ModelAssembler::applyReplace(const ReplaceOperation& op, double E, double nu,
                                   const std::string& configDir) {
    // Resolve paths relative to config directory
    auto resolvePath = [&](const std::string& path) -> std::string {
        if (path.empty()) return path;
        // If absolute path, return as-is
        if (path.size() >= 2 && path[1] == ':') return path;  // Windows absolute
        if (path[0] == '/' || path[0] == '\\') return path;
        if (configDir.empty()) return path;
        return configDir + "/" + path;
    };

    std::string detailFlatPath = resolvePath(op.detailFlat);
    std::string shellBentPath  = resolvePath(op.shellBent);
    std::string simpleBentPath = resolvePath(op.simpleBent);
    noteInput(detailFlatPath, "detail_flat");   // 쓰기 관문이 산출과 견준다(2026-11-07)
    noteInput(shellBentPath, "shell_bent");
    noteInput(simpleBentPath, "simple_bent");

    // 1. Identify target part's elements and exclusive nodes
    std::set<int> partElemIds = getPartElementIds(op.targetPid);
    if (partElemIds.empty()) {
        errorMessage_ = "Part " + std::to_string(op.targetPid) + " not found in base model";
        return false;
    }

    std::set<int> partExclusiveNodes = getPartExclusiveNodeIds(op.targetPid);

    // 2. Acquire bent shell — either load a QUAD4 .k file (legacy) or
    //    extract free top-faces in-memory from a 3D HEX8 reference.
    ShellMesh bentShell;
    if (!simpleBentPath.empty()) {
        // 2a. simple_bent — 3D HEX8 → in-memory free-face extraction.
        // Eliminates the separate `extract-surface` prep step, so users can
        // express the whole pipeline (3D bent ref + flat detail + prestress)
        // in a single YAML.
        KFileReader simpleReader;
        Mesh simpleBent;
        try {
            simpleBent = simpleReader.readFile(simpleBentPath);
        } catch (const std::exception& e) {
            errorMessage_ = "Failed to load simple_bent: " + std::string(e.what());
            return false;
        }

        // Free-face extraction (top side, by element-centroid Z) — mirrors
        // the standalone `extract-surface --face top` command.
        using FaceKey = std::array<int,4>;
        struct FaceVal { int count; FaceKey winding; double elemZ; };
        std::map<FaceKey, FaceVal> faceMap;
        auto elemCentZ = [&](const Element& e) {
            double s = 0.0; int n = 0;
            for (int nid : e.nodeIds) {
                if (nid <= 0) continue;
                auto it = simpleBent.nodes.find(nid);
                if (it == simpleBent.nodes.end()) continue;
                s += it->second.position.z; ++n;
            }
            return n > 0 ? s / n : 0.0;
        };
        auto faceCentZ = [&](const FaceKey& f) {
            double s = 0.0; int n = 0; int seen[4] = {0,0,0,0};
            for (int i = 0; i < 4; ++i) {
                int nid = f[i]; if (nid <= 0) continue;
                bool dup = false;
                for (int j = 0; j < i; ++j) if (seen[j] == nid) { dup = true; break; }
                if (dup) continue;
                seen[i] = nid;
                auto it = simpleBent.nodes.find(nid);
                if (it == simpleBent.nodes.end()) continue;
                s += it->second.position.z; ++n;
            }
            return n > 0 ? s / n : 0.0;
        };
        for (const auto& [eid, elem] : simpleBent.elements) {
            double ez = elemCentZ(elem);
            for (int fi : elem.getValidFaceIndices()) {
                auto fn = elem.getFaceNodeIds(fi);
                FaceKey orig{fn[0], fn[1], fn[2], fn[3]};
                std::sort(fn.begin(), fn.end());
                FaceKey key{fn[0], fn[1], fn[2], fn[3]};
                auto it = faceMap.find(key);
                if (it == faceMap.end()) faceMap[key] = {1, orig, ez};
                else ++it->second.count;
            }
        }
        // Collect top free faces, build ShellMesh in-memory.
        int shellEid = 1;
        std::set<int> usedNodes;
        for (const auto& [key, val] : faceMap) {
            if (val.count != 1) continue;
            if (faceCentZ(val.winding) - val.elemZ <= 0) continue;  // top only
            std::array<int,4> nids{val.winding[0], val.winding[1],
                                    val.winding[2], val.winding[3]};
            bentShell.addElement(shellEid++, 1, nids);
            for (int n : nids) if (n > 0) usedNodes.insert(n);
        }
        if (bentShell.getElementCount() == 0) {
            errorMessage_ = "simple_bent: no top free faces found in " + simpleBentPath;
            return false;
        }
        // Copy used nodes from the source 3D mesh into the shell.
        for (int nid : usedNodes) {
            const auto& p = simpleBent.nodes.at(nid).position;
            bentShell.addNode(nid, p.x, p.y, p.z);
        }
    } else {
        // 2b. shell_bent — load QUAD4 .k file via ShellReader (existing path).
        ShellReader shellReader;
        try {
            bentShell = shellReader.readFile(shellBentPath);
        } catch (const std::exception& e) {
            errorMessage_ = "Failed to load bent shell: " + std::string(e.what());
            return false;
        }
    }

    // 3. Load flat detail mesh
    KFileReader kReader;
    Mesh flatMesh;
    try {
        flatMesh = kReader.readFile(detailFlatPath);
    } catch (const std::exception& e) {
        errorMessage_ = "Failed to load detail flat mesh: " + std::string(e.what());
        return false;
    }

    // 3.5 Pre-map mirror of detail flat (about its bbox center). Matches the
    //     standalone `map` command's --flip-input-{x,y,z} semantics: use to
    //     swap detail's top/bottom (or any axis) faces so the right face of
    //     the detail maps to the right face of the bent shell. Odd-parity
    //     mirror inverts every HEX8 Jacobian, so we swap n[0..3] ↔ n[4..7]
    //     to keep the source winding right-handed for the mapper.
    if (op.flipInputX || op.flipInputY || op.flipInputZ) {
        Vector3D fMin, fMax;
        flatMesh.calculateBoundingBox(fMin, fMax);
        double cx = (fMin.x + fMax.x) * 0.5;
        double cy = (fMin.y + fMax.y) * 0.5;
        double cz = (fMin.z + fMax.z) * 0.5;
        for (auto& kv : flatMesh.nodes) {
            Vector3D& p = kv.second.position;
            if (op.flipInputX) p.x = 2.0 * cx - p.x;
            if (op.flipInputY) p.y = 2.0 * cy - p.y;
            if (op.flipInputZ) p.z = 2.0 * cz - p.z;
        }
        int parity = (op.flipInputX ? 1 : 0) + (op.flipInputY ? 1 : 0) + (op.flipInputZ ? 1 : 0);
        if ((parity % 2) != 0) {
            for (auto& kv : flatMesh.elements) {
                Element& e = kv.second;
                if (e.type != ElementType::HEX8) continue;
                std::array<int, 8> orig = e.nodeIds;
                e.nodeIds[0] = orig[4]; e.nodeIds[1] = orig[5];
                e.nodeIds[2] = orig[6]; e.nodeIds[3] = orig[7];
                e.nodeIds[4] = orig[0]; e.nodeIds[5] = orig[1];
                e.nodeIds[6] = orig[2]; e.nodeIds[7] = orig[3];
            }
        }
        std::string axes;
        if (op.flipInputX) axes += "X";
        if (op.flipInputY) axes += "Y";
        if (op.flipInputZ) axes += "Z";
        infoMessages.push_back("  Replace: pre-map mirror detail flat " + axes +
            " (parity=" + std::to_string(parity) + ", HEX8 reordered=" +
            (parity % 2 ? "yes" : "no") + ")");
    }

    // 4. Run ShellMapper: flat → mapped
    ShellMapper mapper;
    if (!mapper.build(bentShell)) {
        errorMessage_ = "Failed to build shell mapper: " + mapper.getErrorMessage();
        return false;
    }

    // Auto-detect thickness from flat mesh Z-range
    auto [bbMin, bbMax] = flatMesh.getBoundingBox();
    double thickness = bbMax.z - bbMin.z;

    Mesh mappedMesh;
    if (!mapper.mapMesh(flatMesh, mappedMesh, thickness)) {
        errorMessage_ = "Mapping failed: " + mapper.getErrorMessage();
        return false;
    }

    // 4.5 Post-map mirror of result (about origin). Matches standalone
    //     `map`'s --flip-{x,y,z}. Applied BEFORE the prestress branch so
    //     stress is computed in the final orientation and dynain tensor
    //     components are consistent with the emitted geometry.
    if (op.flipX || op.flipY || op.flipZ) {
        for (auto& kv : mappedMesh.nodes) {
            Vector3D pos = kv.second.isMapped ? kv.second.mappedPosition
                                              : kv.second.position;
            if (op.flipX) pos.x = -pos.x;
            if (op.flipY) pos.y = -pos.y;
            if (op.flipZ) pos.z = -pos.z;
            kv.second.position = pos;
            kv.second.setMappedPosition(pos);
        }
        int parity = (op.flipX ? 1 : 0) + (op.flipY ? 1 : 0) + (op.flipZ ? 1 : 0);
        if ((parity % 2) != 0) {
            for (auto& kv : mappedMesh.elements) {
                Element& e = kv.second;
                if (e.type != ElementType::HEX8) continue;
                std::array<int, 8> orig = e.nodeIds;
                e.nodeIds[0] = orig[4]; e.nodeIds[1] = orig[5];
                e.nodeIds[2] = orig[6]; e.nodeIds[3] = orig[7];
                e.nodeIds[4] = orig[0]; e.nodeIds[5] = orig[1];
                e.nodeIds[6] = orig[2]; e.nodeIds[7] = orig[3];
            }
        }
        std::string axes;
        if (op.flipX) axes += "X";
        if (op.flipY) axes += "Y";
        if (op.flipZ) axes += "Z";
        infoMessages.push_back("  Replace: post-map mirror result " + axes +
            " (parity=" + std::to_string(parity) + ", HEX8 reordered=" +
            (parity % 2 ? "yes" : "no") + ")");
    }

    // 5. Renumber mapped mesh IDs
    int nodeIdOffset = maxNodeId_;
    int elemIdOffset = maxElementId_;

    // Build old→new node ID map
    std::map<int, int> nodeRenumber;
    for (const auto& [oldId, node] : mappedMesh.nodes) {
        nodeRenumber[oldId] = oldId + nodeIdOffset;
    }

    // Add nodes
    for (const auto& [oldId, node] : mappedMesh.nodes) {
        int newId = nodeRenumber[oldId];
        const Vector3D& pos = node.isMapped ? node.mappedPosition : node.position;
        addedNodes_.push_back({newId, pos.x, pos.y, pos.z});
    }

    // Add elements with renumbered node IDs and target PID
    for (const auto& [oldId, elem] : mappedMesh.elements) {
        AddedElement ae;
        ae.id = oldId + elemIdOffset;
        ae.pid = op.targetPid;
        ae.type = elem.type;
        for (int i = 0; i < 8; ++i) {
            auto it = nodeRenumber.find(elem.nodeIds[i]);
            ae.nodeIds[i] = (it != nodeRenumber.end()) ? it->second : elem.nodeIds[i];
        }
        addedElements_.push_back(ae);
    }

    // 6. Register removals
    removedElementIds_.insert(partElemIds.begin(), partElemIds.end());
    removedNodeIds_.insert(partExclusiveNodes.begin(), partExclusiveNodes.end());

    // 7. Prestress (optional)
    if (op.prestress) {
        // flatMesh = reference, mappedMesh = deformed (with mapped positions)
        // Create deformed mesh with mapped positions as actual positions
        Mesh defMesh;
        for (const auto& [id, node] : mappedMesh.nodes) {
            const Vector3D& pos = node.isMapped ? node.mappedPosition : node.position;
            defMesh.addNode(id, pos.x, pos.y, pos.z);
        }
        for (const auto& [id, elem] : mappedMesh.elements) {
            defMesh.addElement(elem);
        }
        // Copy part and material info from base mesh
        for (const auto& [pid, part] : baseMesh_.parts) {
            defMesh.addPart(part);
        }
        for (const auto& [mid, mat] : baseMesh_.materials) {
            defMesh.addMaterial(mat);
        }
        // Also copy to flatMesh for material lookup
        for (const auto& [pid, part] : baseMesh_.parts) {
            flatMesh.addPart(part);
        }
        for (const auto& [mid, mat] : baseMesh_.materials) {
            flatMesh.addMaterial(mat);
        }
        // Set all elements to target PID for material lookup
        for (auto& [id, elem] : flatMesh.elements) {
            elem.partId = op.targetPid;
        }
        for (auto& [id, elem] : defMesh.elements) {
            elem.partId = op.targetPid;
        }

        ElementAnalyzer analyzer;
        analyzer.setStrainType(StrainType::GREEN_LAGRANGE);
        if (E > 0 && nu > 0) {
            MaterialModel mat = MaterialModel::isotropicElastic(E, nu);
            analyzer.setMaterial(mat);
        } else {
            analyzer.setUsePartMaterials(true);
        }

        MeshAnalysisResult prestressResult = analyzer.analyzeMesh(flatMesh, defMesh);

        // Renumber element IDs in results and accumulate
        for (auto& er : prestressResult.elementResults) {
            if (er.isValid && prestressResult.hasMaterial) {
                er.elementId += elemIdOffset;
                accumulatedResults_.push_back(er);
            }
        }

        infoMessages.push_back("  Prestress: " +
            std::to_string(prestressResult.validElements) + " elements");
    }

    // 8. Update max IDs
    maxNodeId_ = nodeIdOffset + static_cast<int>(mappedMesh.getNodeCount());
    maxElementId_ = elemIdOffset + static_cast<int>(mappedMesh.getElementCount());

    replacedParts_++;

    infoMessages.push_back("  Replace Part " + std::to_string(op.targetPid) +
        ": removed " + std::to_string(partElemIds.size()) + " elements, " +
        std::to_string(partExclusiveNodes.size()) + " nodes; " +
        "added " + std::to_string(mappedMesh.getElementCount()) + " elements, " +
        std::to_string(mappedMesh.getNodeCount()) + " nodes");

    return true;
}

bool ModelAssembler::applySqueeze(const SqueezeOperation& op, double E, double nu) {
    // 대상이 인클루드 안에만 있으면 멈춘다 — 주 덱만 고쳐 아무것도 안 바뀐 덱을 내지 않는다(`targetsReachable` · 2026-10-17)
    if (!targetsReachable({op.targetPid}, "squeeze")) return false;
    // --- Gather nodes/elements from both base model and added (replaced) data ---

    // 1a. Base model nodes/elements (excluding already-removed ones from prior replace)
    std::set<int> basePartNodeIds;
    std::set<int> basePartElemIds;
    for (const auto& [eid, elem] : baseMesh_.getElements()) {
        if (elem.partId == op.targetPid && removedElementIds_.count(eid) == 0) {
            basePartElemIds.insert(eid);
            // 2차 솔리드는 중간절점까지 — 코너만 옮기면 중간절점이 제자리에 남아 요소가 찌그러졌다(2026-12-04 · D17 op 사례)
            baseMesh_.forEachElementNode(elem, [&](int nid) {
                if (removedNodeIds_.count(nid) == 0) basePartNodeIds.insert(nid);
            });
        }
    }

    // 1b. Added nodes/elements (from prior replace on this part)
    std::map<int, size_t> addedNodeIndex;  // nodeId → index in addedNodes_
    for (size_t i = 0; i < addedNodes_.size(); ++i) {
        addedNodeIndex[addedNodes_[i].id] = i;
    }

    std::set<int> addedPartElemIds;
    std::set<int> addedPartNodeIds;
    for (const auto& ae : addedElements_) {
        if (ae.pid == op.targetPid) {
            addedPartElemIds.insert(ae.id);
            for (int nid : ae.nodeIds) {
                addedPartNodeIds.insert(nid);
            }
        }
    }

    // 1c. Merge all
    std::set<int> allNodeIds = basePartNodeIds;
    allNodeIds.insert(addedPartNodeIds.begin(), addedPartNodeIds.end());
    int totalElements = static_cast<int>(basePartElemIds.size() + addedPartElemIds.size());

    if (allNodeIds.empty()) {
        errorMessage_ = "Part " + std::to_string(op.targetPid) + " not found for squeeze";
        return false;
    }
    // ★squeeze 는 솔리드만(2026-12-03 D16 ② · 단독 squeeze 와 같은 규칙) — 대상에 솔리드가 하나도 없으면(셸 · 두께 셸뿐) 멈춘다.
    //   예전엔 셸 번호에 *INITIAL_STRESS_SOLID 를 썼다
    {
        size_t solids = 0, shells = 0, tshells = 0;
        for (int eid : basePartElemIds) {
            const auto* elem = baseMesh_.getElement(eid);
            if (!elem) continue;
            if (elem->type == ElementType::QUAD4) ++shells;
            else if (baseMesh_.thickShellIds.count(eid)) ++tshells;
            else ++solids;
        }
        for (const auto& ae : addedElements_) {
            if (ae.pid != op.targetPid) continue;
            if (ae.type == ElementType::QUAD4) ++shells;
            else if (ae.isTshell) ++tshells;
            else ++solids;
        }
        if (solids == 0) {
            errorMessage_ = "squeeze 는 솔리드만 — PID " + std::to_string(op.targetPid) + " 에 솔리드 요소가 없다(셸 " +
                            std::to_string(shells) + " · 두께 셸 " + std::to_string(tshells) +
                            ") — 셸 번호에 *INITIAL_STRESS_SOLID 를 쓰지 않는다";
            return false;
        }
        // ★섞인 파트는 솔리드에만 초기 응력 — 뛴 셸 · 두께 셸 수를 한 줄로(2026-12-03 · 단독 squeeze 와 같은 규칙 · 아래 4a · 4b 가 거른다).
        //   절점 이동은 파트의 절점 전부 그대로다
        if (shells + tshells > 0)
            infoMessages.push_back("  [WARN] squeeze PID " + std::to_string(op.targetPid) + " 은 솔리드와 셸이 섞였다 — 솔리드 " +
                                   std::to_string(solids) + " 개에만 초기 응력을 쓰고 셸 " + std::to_string(shells) + " 개 · 두께 셸 " +
                                   std::to_string(tshells) + " 개는 뛰었다");
    }

    // Helper: get node position (from addedNodes_ or baseMesh_)
    auto getNodePos = [&](int nid, double& x, double& y, double& z) -> bool {
        auto it = addedNodeIndex.find(nid);
        if (it != addedNodeIndex.end()) {
            x = addedNodes_[it->second].x;
            y = addedNodes_[it->second].y;
            z = addedNodes_[it->second].z;
            return true;
        }
        const auto* node = baseMesh_.getNode(nid);
        if (!node) return false;
        x = node->position.x;
        y = node->position.y;
        z = node->position.z;
        return true;
    };

    // 2. Compute bounding box center
    double minX = std::numeric_limits<double>::max();
    double minY = std::numeric_limits<double>::max();
    double minZ = std::numeric_limits<double>::max();
    double maxX = std::numeric_limits<double>::lowest();
    double maxY = std::numeric_limits<double>::lowest();
    double maxZ = std::numeric_limits<double>::lowest();

    for (int nid : allNodeIds) {
        double x, y, z;
        if (!getNodePos(nid, x, y, z)) continue;
        if (x < minX) minX = x;
        if (y < minY) minY = y;
        if (z < minZ) minZ = z;
        if (x > maxX) maxX = x;
        if (y > maxY) maxY = y;
        if (z > maxZ) maxZ = z;
    }

    double centerX = (minX + maxX) * 0.5;
    double centerY = (minY + maxY) * 0.5;
    double centerZ = (minZ + maxZ) * 0.5;

    // 3. Compute new positions
    for (int nid : allNodeIds) {
        double x, y, z;
        if (!getNodePos(nid, x, y, z)) continue;

        double newX = centerX + (x - centerX) * (1.0 + op.eps_x);
        double newY = centerY + (y - centerY) * (1.0 + op.eps_y);
        double newZ = centerZ + (z - centerZ) * (1.0 + op.eps_z);

        auto it = addedNodeIndex.find(nid);
        if (it != addedNodeIndex.end()) {
            // Modify addedNodes_ directly
            addedNodes_[it->second].x = newX;
            addedNodes_[it->second].y = newY;
            addedNodes_[it->second].z = newZ;
        } else {
            modifiedNodePositions_[nid] = Vector3D(newX, newY, newZ);
        }
    }

    // 4. Compute reverse stress for dynain
    bool hasYamlMat = (E > 0 && nu > 0 && nu < 0.5);
    bool hasKFileMat = (baseMesh_.getMaterialCount() > 0);

    // Helper: resolve material for this part
    auto getPartMaterial = [&](double& matE, double& matNu) {
        matE = 0; matNu = 0;
        if (hasYamlMat) {
            matE = E; matNu = nu;
        } else if (hasKFileMat) {
            auto partIt = baseMesh_.parts.find(op.targetPid);
            if (partIt != baseMesh_.parts.end()) {
                const MaterialData* matData = baseMesh_.getMaterial(partIt->second.materialId);
                if (matData && matData->E > 0) {
                    matE = matData->E;
                    matNu = matData->nu;
                }
            }
        }
    };

    // 4a. Base model elements — 솔리드만(셸 · 두께 셸은 위에서 센 대로 뛴다)
    for (int eid : basePartElemIds) {
        const auto* elem = baseMesh_.getElement(eid);
        if (!elem) continue;
        if (elem->type == ElementType::QUAD4 || baseMesh_.thickShellIds.count(eid)) continue;

        double matE = 0, matNu = 0;
        if (hasYamlMat) {
            matE = E; matNu = nu;
        } else if (hasKFileMat) {
            const MaterialData* matData = baseMesh_.getElementMaterial(*elem);
            if (matData && matData->E > 0) {
                matE = matData->E;
                matNu = matData->nu;
            }
        }
        if (matE <= 0) continue;

        StrainTensor reverseStrain(-op.eps_x, -op.eps_y, -op.eps_z, 0.0, 0.0, 0.0);
        StressTensor stress = StressTensor::fromStrain(reverseStrain, matE, matNu);

        ElementResult er;
        er.elementId = elem->id;
        er.stress = stress;
        er.strain = reverseStrain;
        er.isValid = true;
        er.vonMisesStress = stress.vonMises();
        er.vonMisesStrain = reverseStrain.vonMisesStrain();
        accumulatedResults_.push_back(er);
    }

    // 4b. Added elements (from prior replace) — 솔리드만
    std::set<int> addedNonSolid;
    for (const auto& ae : addedElements_)
        if (ae.pid == op.targetPid && (ae.type == ElementType::QUAD4 || ae.isTshell)) addedNonSolid.insert(ae.id);
    for (int eid : addedPartElemIds) {
        if (addedNonSolid.count(eid)) continue;
        double matE = 0, matNu = 0;
        getPartMaterial(matE, matNu);
        if (matE <= 0) continue;

        StrainTensor reverseStrain(-op.eps_x, -op.eps_y, -op.eps_z, 0.0, 0.0, 0.0);
        StressTensor stress = StressTensor::fromStrain(reverseStrain, matE, matNu);

        ElementResult er;
        er.elementId = eid;
        er.stress = stress;
        er.strain = reverseStrain;
        er.isValid = true;
        er.vonMisesStress = stress.vonMises();
        er.vonMisesStrain = reverseStrain.vonMisesStrain();
        accumulatedResults_.push_back(er);
    }

    squeezedParts_++;

    std::ostringstream oss;
    oss << std::fixed << std::setprecision(4);
    oss << "  Squeeze Part " << op.targetPid << ": eps = ("
        << op.eps_x << ", " << op.eps_y << ", " << op.eps_z << "), "
        << allNodeIds.size() << " nodes, "
        << totalElements << " elements";
    infoMessages.push_back(oss.str());

    return true;
}

// --- Restack helpers ---

double ModelAssembler::getAxisCoord(const Vector3D& v, int axis) const {
    if (axis == 0) return v.x;
    if (axis == 1) return v.y;
    return v.z;
}

void ModelAssembler::setAxisCoord(double& x, double& y, double& z, int axis, double val) const {
    if (axis == 0) x = val;
    else if (axis == 1) y = val;
    else z = val;
}

int ModelAssembler::detectExtrusionAxis(const std::vector<const Element*>& elems) const {
    int bestAxis = -1;
    int bestGroupCount = static_cast<int>(elems.size()) + 1;

    for (int axis = 0; axis < 3; axis++) {
        std::vector<double> coords;
        for (const auto* elem : elems) {
            Vector3D centroid = baseMesh_.getElementCentroid(*elem);
            coords.push_back(getAxisCoord(centroid, axis));
        }
        std::sort(coords.begin(), coords.end());

        double range = coords.back() - coords.front();
        if (range < 1e-10) continue;

        double tol = range / (static_cast<double>(coords.size()) * 2.0);

        // Group by proximity
        int groupCount = 1;
        int groupSize = 1;
        int firstGroupSize = 0;
        bool uniform = true;
        double prevCoord = coords[0];

        for (size_t i = 1; i < coords.size(); i++) {
            if (coords[i] - prevCoord > tol) {
                if (firstGroupSize == 0) firstGroupSize = groupSize;
                else if (groupSize != firstGroupSize) { uniform = false; break; }
                groupCount++;
                groupSize = 1;
            } else {
                groupSize++;
            }
            prevCoord = coords[i];
        }
        // Check last group
        if (firstGroupSize == 0) firstGroupSize = groupSize;
        else if (groupSize != firstGroupSize) uniform = false;

        if (uniform && groupCount > 1 &&
            static_cast<int>(elems.size()) % groupCount == 0 &&
            groupCount < bestGroupCount) {
            bestAxis = axis;
            bestGroupCount = groupCount;
        }
    }
    return bestAxis;
}

// ---------------------------------------------------------------------------
// Prony series parsing + G''(ω) computation for czm_auto VC derivation
// ---------------------------------------------------------------------------
namespace {

// 재질 카드의 MID 칸 (*MAT 블록 첫 데이터 줄의 첫 필드) — restack·offset·CZM 공용
struct MatMidField {
    size_t start = 0;
    size_t width = 0;
    std::string label;
};

bool restackHasMidPlaceholder(const std::string& card) {
    for (size_t pos = card.find("MID"); pos != std::string::npos; pos = card.find("MID", pos + 3)) {
        if (pos + 3 < card.size() && std::isdigit(static_cast<unsigned char>(card[pos + 3]))) return true;
    }
    return false;
}

// 데이터 줄 하나의 첫 필드. lineStart 는 카드 안 오프셋.
bool matCardLineMidField(const std::string& line, size_t lineStart, MatMidField& out) {
    size_t first = line.find_first_not_of(" \t");
    if (first == std::string::npos) return false;
    size_t comma = line.find(',');
    if (comma != std::string::npos) {
        // 자유 형식: 첫 쉼표 앞
        if (first >= comma) return false;
        size_t e = line.find_last_not_of(" \t", comma - 1);
        out.start = lineStart + first;
        out.width = e - first + 1;
        out.label = line.substr(first, out.width);
        return true;
    }
    // 고정폭: 토큰 뒤로 10열까지 비어 있을 때만 1~10열을 한 칸으로 본다. 10열 안에 다음 값이
    // 이미 있는 줄(help 예제식 '     10  2.0 …')은 토큰 끝까지만 — 10열로 덮으면 밀도 첫 글자가 지워진다.
    size_t tokEnd = line.find_first_of(" \t", first);
    if (tokEnd == std::string::npos) tokEnd = line.size();
    size_t next = line.find_first_not_of(" \t", tokEnd);
    if (first < 10 && tokEnd > 10) {
        // 토큰이 10열을 넘어간다 = 다음 값이 MID 칸에 공백 없이 붙어 있다
        // ('        902.3300E-09'). LS-DYNA 고정폭에서 MID 는 1~10열이므로 거기까지만 덮는다 —
        // 토큰 끝까지 덮으면 뒤 필드(RO)가 통째로 지워졌다.
        // 다만 10열 앞이 정수일 때만 그렇게 본다. '@MID@'·'MAT01' 처럼 10열을 걸치는 자리표시·라벨은
        // 붙은 게 아니라 한 칸이므로 토큰 끝까지가 MID 칸이다.
        size_t headEnd = line.find_last_not_of(" \t", 9);
        if (headEnd != std::string::npos && headEnd >= first) {
            std::string head = line.substr(first, headEnd - first + 1);
            bool allDigit = std::all_of(head.begin(), head.end(),
                                        [](unsigned char c) { return std::isdigit(c) != 0; });
            if (allDigit) {
                out.start = lineStart;
                out.width = 10;
                out.label = head;
                return true;
            }
        }
    }
    bool fieldTo10 = tokEnd <= 10 && (next == std::string::npos || next >= 10);
    out.start = lineStart;
    out.width = fieldTo10 ? std::min<size_t>(10, line.size()) : tokEnd;
    out.label = line.substr(first, tokEnd - first);
    return true;
}

// MID 칸에 들어갈 수 있는 토큰인가 — 정수이거나 자리표시·라벨(@MID@·MID001·MAT01).
// '40.0'·'2.33E-09' 같은 실수는 MID 가 아니다. 제목 줄이 빠진 카드에서 둘째 데이터 줄을
// MID 칸으로 잘못 잡은 경우를 여기서 걸러 조용한 물성 손상을 막는다.
bool matCardMidTokenValid(const std::string& tok) {
    if (tok.empty()) return false;
    bool allDigit = true;
    for (char c : tok) {
        if (!std::isdigit(static_cast<unsigned char>(c))) { allDigit = false; break; }
    }
    if (allDigit) return true;
    if (std::isdigit(static_cast<unsigned char>(tok[0]))) return false;  // 숫자로 시작하는데 정수가 아니면 값이다
    for (char c : tok) {
        if (!std::isalnum(static_cast<unsigned char>(c)) && c != '_' && c != '@') return false;
    }
    return true;
}

// 카드 한 줄 — 본문(개행·CR 뺀 것)과 카드 안 오프셋
struct MatCardLine {
    std::string text;
    size_t start = 0;
};

std::vector<MatCardLine> matCardSplitLines(const std::string& card) {
    std::vector<MatCardLine> lines;
    size_t lineStart = 0;
    while (lineStart <= card.size()) {
        size_t lineEnd = card.find('\n', lineStart);
        bool last = (lineEnd == std::string::npos);
        if (last) lineEnd = card.size();
        std::string line = card.substr(lineStart, lineEnd - lineStart);
        if (!line.empty() && line.back() == '\r') line.pop_back();
        lines.push_back({line, lineStart});
        if (last) break;
        lineStart = lineEnd + 1;
    }
    return lines;
}

// 데이터 줄의 칸 수 — 콤마 자유 형식과 고정폭 공백 분리 둘 다 센다.
// '칸이 하나뿐' 이면 데이터 줄이 아니라 제목 줄이다(제목만 있고 데이터 줄이 없는 카드를 가린다).
size_t matCardCountFields(const std::string& line) {
    size_t n = 0;
    std::string tok;
    auto flush = [&]() { if (!tok.empty()) { ++n; tok.clear(); } };
    for (char c : line) {
        if (c == '$') break;
        if (c == ' ' || c == '\t' || c == ',' || c == '\r') { flush(); continue; }
        tok += c;
    }
    flush();
    return n;
}

// *MAT 블록 하나 — 키워드 줄·첫 데이터 줄·제목 줄이 빠졌는지
struct MatCardBlock {
    size_t keywordLine = 0;
    size_t dataLine = 0;
    bool titleMissing = false;
};

// *MAT 블록마다 키워드 줄·첫 데이터 줄·제목 줄 누락 여부.
// LS-DYNA 는 *MAT_…_TITLE 다음 첫 줄을 제목으로 읽는다 — 그 줄이 비어 있어도 제목이다.
// 그래서 내용 줄을 셀 때 빈 줄·공백만 있는 줄도 제목 줄 후보로 넣고 '$' 주석만 뺀다.
// 블록 끝의 빈 줄은 카드 끝 개행이라 세지 않는다.
// 내용 줄이 두 줄 이상이면 첫 줄이 제목이고 그 뒤 첫 비어 있지 않은 줄이 데이터 줄이다.
// *MAT_..._TITLE 카드에서 제목 줄이 빠졌는지 가린다.
//  (1) 키워드 뒤 내용 줄이 하나뿐이면 그 줄이 데이터 줄이다.
//  (2) 내용 줄이 둘 이상이어도 첫 줄이 '데이터 줄 모양'(빈 칸을 뺀 모든 칸이 수, 두 칸 이상)이면
//      제목이 빠진 것이다. 이 검사가 없으면 *MAT_RIGID_TITLE 처럼 데이터가 두 줄인 카드에서
//      첫 줄이 제목으로 먹히고 둘째 줄(cmo con1 con2)이 데이터로 읽혀 MID 를 잘못 잡고
//      그 자리에 새 MID 를 덮어써 강체 구속이 조용히 망가졌다.
//  '제목처럼 보이는지' 가 아니라 '데이터 줄 모양인지' 로 가리는 이유는 '7075-T6 aluminum' 이나
//  '2024 T3' 같은 진짜 제목이 숫자로 시작해도 모든 칸이 수는 아니기 때문이다.
// 줄이 '데이터 줄 모양' 인가 — 고정폭 10칸(또는 콤마 자유형식)에서 빈 칸을 뺀 모든 칸이 수이고
// 칸이 둘 이상이면 데이터 줄로 본다. 재질 제목은 글자가 섞이므로('7075-T6 aluminum') 걸리지 않는다.
bool matLineLooksLikeData(const std::string& raw) {
    std::string line = raw;
    if (!line.empty() && line.back() == '\r') line.pop_back();
    if (line.find_first_not_of(" \t") == std::string::npos) return false;
    std::vector<std::string> fields;
    if (line.find(',') != std::string::npos) {
        size_t pos = 0;
        while (pos <= line.size()) {
            size_t c = line.find(',', pos);
            if (c == std::string::npos) { fields.push_back(line.substr(pos)); break; }
            fields.push_back(line.substr(pos, c - pos));
            pos = c + 1;
        }
    } else {
        for (size_t c = 0; c < line.size(); c += 10) fields.push_back(line.substr(c, 10));
    }
    int numeric = 0;
    for (const auto& f : fields) {
        size_t b = f.find_first_not_of(" \t");
        if (b == std::string::npos) continue;              // 빈 칸은 LS-DYNA 에서 0 이다
        size_t e = f.find_last_not_of(" \t");
        std::string tok = f.substr(b, e - b + 1);
        const char* p = tok.c_str();
        char* endp = nullptr;
        std::strtod(p, &endp);
        if (endp == p || *endp != '\0') return false;      // 글자가 섞였다 = 제목
        ++numeric;
    }
    return numeric >= 2;
}

std::vector<MatCardBlock> matFindDataLines(const std::vector<MatCardLine>& lines) {
    auto isBlank = [](const std::string& s) { return s.find_first_not_of(" \t") == std::string::npos; };
    std::vector<MatCardBlock> out;
    for (size_t i = 0; i < lines.size(); ++i) {
        size_t first = lines[i].text.find_first_not_of(" \t");
        if (!deckscan::isKeywordLine(lines[i].text)) continue;   // 1열 규칙(3차 7판)
        std::string up = lines[i].text.substr(first);
        for (auto& c : up) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
        if (up.rfind("*MAT", 0) != 0) continue;
        bool isTitle = up.find("_TITLE") != std::string::npos;
        std::vector<size_t> content;
        for (size_t j = i + 1; j < lines.size(); ++j) {
            size_t f = lines[j].text.find_first_not_of(" \t");
            if (f != std::string::npos && lines[j].text[f] == '$') continue;
            if (deckscan::isKeywordLine(lines[j].text)) break;   // 1열 규칙(3차 7판)
            content.push_back(j);
        }
        while (!content.empty() && isBlank(lines[content.back()].text)) content.pop_back();
        if (content.empty()) continue;
        MatCardBlock b;
        b.keywordLine = i;
        b.titleMissing = isTitle && (content.size() < 2 ||
                                     matLineLooksLikeData(lines[content[0]].text));
        size_t from = (isTitle && !b.titleMissing) ? 1 : 0;
        bool found = false;
        for (size_t k = from; k < content.size(); ++k) {
            if (isBlank(lines[content[k]].text)) continue;
            b.dataLine = content[k];
            found = true;
            break;
        }
        if (!found) continue;
        out.push_back(b);
    }
    return out;
}

// 카드 안 *MAT 블록마다 첫 데이터 줄의 MID 칸. *MAT_…_TITLE 은 제목 줄을 건너뛴다.
// (*MAT_ADD_EROSION 처럼 같은 MID 를 가리키는 뒤 블록도 함께 잡아야 참조가 끊기지 않는다)
std::vector<MatMidField> matCardFindMidFields(const std::string& card) {
    auto lines = matCardSplitLines(card);
    std::vector<MatMidField> fields;
    for (const auto& b : matFindDataLines(lines)) {
        MatMidField f;
        if (matCardLineMidField(lines[b.dataLine].text, lines[b.dataLine].start, f)) fields.push_back(f);
    }
    return fields;
}

// 그 카드의 첫 *MAT 블록에서 제목으로 먹힌 줄 — 데이터 줄 앞의 마지막 비주석 줄. 없으면 빈 문자열.
// '제목 줄이 없다' 고 단정하는 대신 무엇을 제목으로 읽었는지 원문으로 보여 주려고 쓴다.
std::string matCardTitleLineOf(const std::string& card) {
    auto lines = matCardSplitLines(card);
    auto blocks = matFindDataLines(lines);
    if (blocks.empty()) return "";
    const auto& b = blocks.front();
    for (size_t j = b.dataLine; j-- > b.keywordLine + 1;) {
        size_t f = lines[j].text.find_first_not_of(" \t");
        if (f != std::string::npos && lines[j].text[f] == '$') continue;
        return lines[j].text;
    }
    return "";
}

// 제목 줄이 빠진 *MAT_…_TITLE 블록에 제목 줄을 실제로 채운다.
// 경고만 하고 원문을 그대로 내보내면 덱은 여전히 깨진 채다 — LS-DYNA 도 이 저장소의 리더도
// (KFileReader.cpp 'Skip title line for _TITLE variants') _TITLE 다음 첫 줄을 제목으로 먹으므로
// 제목 줄이 없으면 데이터 줄이 먹혀 그 재질이 등록되지 않는다(*PART 의 mid 칸만 고쳐도 소용없다).
struct MatCardTitleFix {
    std::string card;           // 제목 줄을 채운 카드
    bool filled = false;        // 한 군데라도 채웠는가
    bool noDataLine = false;    // *MAT 블록에 데이터 줄이 아예 없다
    bool hasMatKeyword = false; // 카드에 *MAT 키워드 줄이 있기는 한가
    bool titleOnly = false;     // 제목 줄만 있고 데이터 줄이 없다
    std::string offendingLine;  // titleOnly 일 때 그 줄 원문
};

MatCardTitleFix matCardFillMissingTitles(const std::string& card, const std::string& title) {
    MatCardTitleFix out;
    out.card = card;
    auto lines = matCardSplitLines(card);
    for (const auto& l : lines) {
        size_t f = l.text.find_first_not_of(" \t");
        if (!deckscan::isKeywordLine(l.text)) continue;   // 1열 규칙(3차 7판)
        std::string up = l.text.substr(f, 4);
        for (auto& c : up) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
        if (up == "*MAT") { out.hasMatKeyword = true; break; }
    }
    auto blocks = matFindDataLines(lines);
    if (blocks.empty()) { out.noDataLine = true; return out; }
    // '*MAT_…_TITLE' + 'JC_Steel' 처럼 제목만 있고 데이터 줄이 없는 카드는 그 라벨을 MID 로 덮어쓰면
    // 사용자가 쓴 제목이 사라지고 데이터 줄 없는 *MAT 이 덱에 남는다 — 채우지 말고 멈춘다.
    for (const auto& b : blocks) {
        if (!b.titleMissing) continue;
        if (matCardCountFields(lines[b.dataLine].text) < 2) {
            out.titleOnly = true;
            out.offendingLine = lines[b.dataLine].text;
            return out;
        }
    }
    for (auto it = blocks.rbegin(); it != blocks.rend(); ++it) {
        if (!it->titleMissing) continue;
        size_t at = lines[it->keywordLine + 1].start;  // 키워드 줄 다음 줄 머리
        bool crlf = at >= 2 && out.card[at - 2] == '\r';
        out.card.insert(at, title + (crlf ? "\r\n" : "\n"));
        out.filled = true;
    }
    return out;
}

// 모델이 이미 쓰고 있는 MID 모음. 사용자가 재질 카드의 MID 칸에 숫자를 직접 적었을 때
// 그 번호를 그대로 써도 되는지(=충돌하지 않는지) 보려고 쓴다. 파서가 모르는 *MAT 종류도
// 번호는 차지하므로 raw 줄을 직접 훑는다.
std::set<int> matCollectUsedMids(const std::vector<std::string>& rawLines) {
    std::vector<MatCardLine> lines;
    lines.reserve(rawLines.size());
    for (const auto& raw : rawLines) {
        std::string line = raw;
        if (!line.empty() && line.back() == '\r') line.pop_back();
        lines.push_back({line, 0});
    }
    std::set<int> used;
    for (const auto& b : matFindDataLines(lines)) {
        MatMidField f;
        if (!matCardLineMidField(lines[b.dataLine].text, 0, f)) continue;
        try {
            int v = std::stoi(f.label);
            if (v > 0) used.insert(v);
        } catch (...) {}
    }
    return used;
}

// 아래 rs 훑기들이 읽고 쓰는 카드 칸 폭 — 표준 · I10 은 10, LONG=Y 덱은 20(Vol_I 「Long Format Input」). 죽은 참조 옮기기 · 훑기가
// 들머리에서 덱 폭으로 정하고(`RsCardWidth`) 나갈 때 되돌린다. 예전엔 늘 10 이라 LONG 덱의 죽은 PID 참조를 하나도 못 보고 rc 0 으로
// 그대로 두었다(merge 의 `*MAT_ADD_THERMAL_EXPANSION` PID · 2026-11-22).
size_t g_rsCw = 10;
struct RsCardWidth {
    size_t prev;
    explicit RsCardWidth(int deckFw) : prev(g_rsCw) { g_rsCw = deckFw >= 20 ? 20 : 10; }
    ~RsCardWidth() { g_rsCw = prev; }
};

// 덱 한 줄을 공백·콤마로 나눈 칸들('$' 뒤는 주석)
std::vector<std::string> rsTokens(const std::string& line) {
    std::vector<std::string> out;
    std::string tok;
    auto flush = [&]() { if (!tok.empty()) { out.push_back(tok); tok.clear(); } };
    for (char c : line) {
        if (c == '$') break;
        if (c == ' ' || c == '\t' || c == ',' || c == '\r') { flush(); continue; }
        tok += c;
    }
    flush();
    return out;
}

// 카드 한 줄을 '칸' 단위로 나눈다 — 고정폭 덱의 빈 칸까지 세기 위해서다.
// rsTokens 는 공백으로 나눠 빈 칸이 사라진다. *CONTACT 카드 1 의 MSID 칸이 비어 있으면
// SSTYP 를 MSID 자리에서 읽어 STYP 를 통째로 한 칸씩 밀어 보고, 그 접촉은 탐지에서 빠졌다.
// 콤마가 있으면 자유 형식이므로 콤마로 나누고(빈 칸을 남긴다), 아니면 10칸 고정폭으로 나눈다.
// 고정폭으로 잘랐는데 칸 안에 공백이 남으면 정렬이 어긋난 덱이므로 예전 방식으로 되돌린다.
std::vector<std::string> rsCardFields(const std::string& line, size_t w = 0) {   // w — 카드 칸 폭(0 이면 g_rsCw)
    if (w == 0) w = g_rsCw;
    std::string body = line;
    size_t cm = body.find('$');
    if (cm != std::string::npos) body = body.substr(0, cm);
    while (!body.empty() && (body.back() == '\r' || body.back() == '\n')) body.pop_back();

    auto trim = [](const std::string& s) {
        size_t a = s.find_first_not_of(" \t");
        if (a == std::string::npos) return std::string();
        size_t b = s.find_last_not_of(" \t");
        return s.substr(a, b - a + 1);
    };

    std::vector<std::string> out;
    if (body.find(',') != std::string::npos) {
        std::string tok;
        for (char c : body) {
            if (c == ',') { out.push_back(trim(tok)); tok.clear(); }
            else tok += c;
        }
        out.push_back(trim(tok));
        return out;
    }

    bool aligned = true;
    for (size_t i = 0; i < body.size(); i += w) {
        std::string f = trim(body.substr(i, w));
        if (f.find(' ') != std::string::npos || f.find('\t') != std::string::npos) aligned = false;
        out.push_back(f);
    }
    if (aligned) return out;
    return rsTokens(line);
}

// 그 줄이 10칸 고정폭으로 읽히는가 — 칸 자리를 그대로 두고 값만 바꿔도 되는 줄인지 본다.
// 콤마 자유 형식이나 정렬이 어긋난 줄은 칸 경계가 없어 그 자리에 값을 써 넣으면 안 된다.
bool rsCardFixed10(const std::string& line) {
    std::string body = line;
    size_t cm = body.find('$');
    if (cm != std::string::npos) body = body.substr(0, cm);
    while (!body.empty() && (body.back() == '\r' || body.back() == '\n')) body.pop_back();
    if (body.find(',') != std::string::npos) return false;
    for (size_t i = 0; i < body.size(); i += g_rsCw) {   // 이름은 옛 그대로 — 칸 폭은 g_rsCw(LONG 이면 20)
        std::string f = body.substr(i, g_rsCw);
        size_t a = f.find_first_not_of(" \t");
        if (a == std::string::npos) continue;
        size_t b = f.find_last_not_of(" \t");
        f = f.substr(a, b - a + 1);
        if (f.find(' ') != std::string::npos || f.find('\t') != std::string::npos) return false;
    }
    return true;
}

// i 번째 칸이 정수면 그 값, 아니면 -1
int rsIntField(const std::vector<std::string>& toks, size_t i) {
    if (i >= toks.size() || toks[i].empty()) return -1;
    for (char c : toks[i]) if (!std::isdigit(static_cast<unsigned char>(c))) return -1;
    try { return std::stoi(toks[i]); } catch (...) { return -1; }
}

// ── 죽은 참조 3축 스캐너 ──────────────────────────────────────────────────────
// restack·merge 는 원 *PART 카드를 그대로 두고 그 파트의 요소만 지운다. 그러면
//   PID  축 : 요소 0 개짜리 빈 파트를 가리키는 *SET_PART·*CONTACT·… 가 그대로 남고
//   EID  축 : 지워진 요소를 가리키는 *SET_SOLID·*INITIAL_STRESS_SOLID·… 가 매달리고
//   노드 축 : 두께 방향 2요소 이상이면 지워지는 중간면 노드를 가리키는
//             *SET_NODE·*BOUNDARY_SPC_NODE·*SET_SEGMENT 가 매달린다.
// 이번 판은 '옮기기' 가 아니라 '탐지와 보고' 다 — 무엇이 어디서 끊겼는지를 줄 번호·원문으로 남긴다.
struct RsBlock {
    size_t kwLine;              // 키워드 줄 인덱스
    std::string kw;             // 대문자 키워드(뒤 공백 제거)
    std::vector<size_t> data;   // 주석·빈 줄을 뺀 데이터 줄 인덱스
};

std::vector<RsBlock> rsCollectBlocks(const std::vector<std::string>& rawLines) {
    std::vector<RsBlock> out;
    for (size_t i = 0; i < rawLines.size(); ++i) {
        // 1열 규칙(리더와 같다) — 들여쓴 `*` 줄(`*COMMENT` 글 속의 「  *INCLUDE」)은 블록을 열지 않는다(2026-11-08)
        if (!deckscan::isKeywordLine(rawLines[i])) continue;
        RsBlock b;
        b.kwLine = i;
        std::string up = rawLines[i];
        while (!up.empty() && (up.back() == '\r' || up.back() == ' ' || up.back() == '\t')) up.pop_back();
        for (auto& c : up) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
        b.kw = up;
        for (size_t j = i + 1; j < rawLines.size(); ++j) {
            if (deckscan::isKeywordLine(rawLines[j])) break;
            size_t h = rawLines[j].find_first_not_of(" \t");
            if (h != std::string::npos && rawLines[j][h] == '$') continue;   // 주석은 LS-DYNA 도 건너뛴다
            // 공백뿐인 줄도 데이터 줄이다 — *SET_..._TITLE 의 제목 줄은 비어 있을 수 있고,
            // 버리면 SID 줄을 제목으로, 첫 구성원 줄을 SID 로 읽어 블록이 통째로 한 줄 밀린다.
            b.data.push_back(j);
        }
        // 블록 끝에 붙은 빈 줄은 데이터가 아니라 여백이다 — 세어 두면 칸 훑기만 헛돈다.
        while (!b.data.empty() &&
               rawLines[b.data.back()].find_first_not_of(" \t") == std::string::npos)
            b.data.pop_back();
        out.push_back(b);
    }
    return out;
}

// 읽지 않은 *INCLUDE 가 몇 개인가(첫 줄 인덱스도 돌려준다).
// rawLines_ 에는 *INCLUDE 줄만 들어오고 그 안의 카드는 읽지 않는다 — 실제 낙하시험 덱은
// 거의 언제나 나뉘어 있으므로 '이 덱에 없으니 없다' 를 사실로 쓰면 안 된다.
//
// 판정 자체는 공용 스캐너(`parser/IncludeScan.h`)가 한다 — 같은 판정이 리포에 셋 있었고
// 서로 달랐다(`ReferenceIntegrity` 는 `*INCLUDE_PATH` 를 파일로 세는 오탐이 있었다).
size_t rsCountIncludes(const std::vector<std::string>& rawLines, size_t& firstLine) {
    const auto u = KooRemapper::include_scan::scan(rawLines);
    firstLine = u.firstLine;
    return u.count;
}

bool rsStarts(const std::string& kw, const char* p) { return kw.rfind(p, 0) == 0; }
bool rsHas(const std::string& kw, const char* p) { return kw.find(p) != std::string::npos; }
bool rsEnds(const std::string& kw, const std::string& p) {
    return kw.size() >= p.size() && kw.compare(kw.size() - p.size(), p.size(), p) == 0;
}

// _TITLE·_ID 는 카드 1 앞에 제목/ID 줄이 한 줄 더 온다
size_t rsFirstCard(const std::string& kw) {
    return (rsEnds(kw, "_TITLE") || rsEnds(kw, "_ID")) ? 1u : 0u;
}

// 접촉의 Card 1 줄 — 키워드 줄 번호 → Card 1 줄 번호. 카드 자리는 contact 정본(`ct_parseContacts`)이 센다: ID 카드(`_ID` —
// 끝에도, 가운데 `_ID_MPP` 에도) · MPP 1 · `&` MPP 2(`_MPP`) · 빈 줄.
// ⚠ 예전엔 `rsFirstCard`(끝의 `_TITLE` · `_ID` 만)로 세어 `_MPP` 의 MPP 1 을 Card 1 로 읽었다(10-23 재현) — restack 이 `_MPP`
//   접촉의 죽은 PID 를 못 보고 rc 0 으로 빈 파트에 걸린 접촉을 남겼고, MPP 1 의 BCKT 가 죽은 PID 와 같은 수면 MPP 1 줄을
//   Card 1 로 알고 고쳐 썼다(NS2TRK 3→2).
std::map<size_t, size_t> rsContactCard1(const std::vector<std::string>& rawLines) {
    std::map<size_t, size_t> out;
    for (const auto& c : ct_parseContacts(rawLines))
        if (c.cardLine[0] >= 0) out[static_cast<size_t>(c.startLine)] = static_cast<size_t>(c.cardLine[0]);
    return out;
}

// 이 접촉을 tied(운동학적으로 묶는 것)로 볼 것인가.
// 이름에 TIED 가 없어도 묶는 계열이 있다 — *CONTACT_CONSTRAINT_* 는 슬레이브 노드를
// 상대 표면에 구속한다. 그런 카드를 전 층으로 펴면 내부 계면까지 묶여 층간 상대 전단이
// 죽는다(낙하 굽힘 응력 과대평가). 잘못 펴면 물리가 틀리고 잘못 안 펴면 한 층으로 가거나
// 보고만 되므로 비대칭이다 — 그래서 미끄러지는 계열만 이름으로 추리고 나머지는 tied 로 본다.
bool rsContactIsTied(const std::string& kw) {
    if (rsHas(kw, "TIED") || rsHas(kw, "TIEBREAK") || rsHas(kw, "SPOTWELD")) return true;
    if (rsHas(kw, "CONSTRAINT")) return true;
    if (rsHas(kw, "AUTOMATIC") || rsHas(kw, "ERODING") || rsHas(kw, "SINGLE_SURFACE") ||
        rsHas(kw, "SLIDING") || rsHas(kw, "FORMING") || rsHas(kw, "DRAWBEAD") ||
        rsHas(kw, "ONE_WAY") || rsHas(kw, "SURFACE_TO_SURFACE") || rsHas(kw, "NODES_TO_SURFACE"))
        return false;
    return true;
}

// *MAT_RIGID(020) 가 쓰는 MID 들 — 강체 파트를 restack 하면 강체 구속이 통째로 사라진다
std::set<int> rsCollectRigidMids(const std::vector<std::string>& rawLines) {
    std::set<int> out;
    for (const auto& b : rsCollectBlocks(rawLines)) {
        if (!rsStarts(b.kw, "*MAT_RIGID") && !rsStarts(b.kw, "*MAT_020")) continue;
        size_t k = rsHas(b.kw, "_TITLE") ? 1u : 0u;
        if (k >= b.data.size()) continue;
        int mid = rsIntField(rsCardFields(rawLines[b.data[k]]), 0);
        if (mid > 0) out.insert(mid);
    }
    return out;
}

// 그 PID 에 *PART_INERTIA 가 걸려 있는가 — 질량·관성을 카드에 직접 박아 둔 파트다.
// 제목 줄이 비어 있으면 블록 수집에서 빠지므로 앞 두 데이터 줄을 모두 본다.
bool rsHasPartInertia(const std::vector<std::string>& rawLines, int pid) {
    for (const auto& b : rsCollectBlocks(rawLines)) {
        if (!rsStarts(b.kw, "*PART_INERTIA")) continue;
        for (size_t m = 0; m < b.data.size() && m < 2; ++m)
            if (rsIntField(rsCardFields(rawLines[b.data[m]]), 0) == pid) return true;
    }
    return false;
}

// 그 PID 의 *PART 카드 1 칸들(PID SECID MID EOSID HGID GRAV ADPOPT TMID). 못 찾으면 빈 벡터.
std::vector<std::string> rsFindPartCard(const std::vector<std::string>& rawLines, int pid) {
    for (const auto& b : rsCollectBlocks(rawLines)) {
        if (b.kw != "*PART" && b.kw != "*PART_TITLE") continue;
        for (size_t m = 0; m < b.data.size(); ++m) {
            auto f = rsCardFields(rawLines[b.data[m]]);
            if (rsIntField(f, 0) == pid) return f;
        }
    }
    return {};
}

// 그 SECID 의 ELFORM(칸 1). 못 찾으면 0.
int rsFindSectionElform(const std::vector<std::string>& rawLines, int secid, const char* kwPrefix) {
    for (const auto& b : rsCollectBlocks(rawLines)) {
        if (!rsStarts(b.kw, kwPrefix)) continue;
        size_t k = rsHas(b.kw, "_TITLE") ? 1u : 0u;
        if (k >= b.data.size()) continue;
        auto f = rsCardFields(rawLines[b.data[k]]);
        if (rsIntField(f, 0) != secid) continue;
        int ef = rsIntField(f, 1);
        return ef > 0 ? ef : 0;
    }
    return 0;
}

// ── 요소 카드 색인 ────────────────────────────────────────────────────────────
// 요소 카드 한 장이 몇 줄인지를 '매뉴얼로 확정한 순서' 로 판정해 줄 단위 색인을 만든다.
// 판정 순서(근거는 include/parser/ElementCardLayout.h 의 인용):
//   1) 키워드 옵션      — *ELEMENT_SOLID_H20 처럼 옵션 이름이 곧 절점 수다(Vol_I 164055-164057).
//   2) *SECTION_SOLID ELFORM 23-29 — 옵션이 <BLANK> 여도 고차 정식이면 Card 3 이 온다(228671-228677).
//   3) (마지막 안전망) 줄 구조 — Card 1 의 칸 3-10 에 노드가 있으면 구 포맷 한 줄(164122-164124).
//      매뉴얼이 주는 것은 "구 포맷에는 Card 2 가 없다" 뿐이고 줄만 보고 가르는 규칙은 없다 —
//      그래서 이건 규칙이 아니라 구현 추론이고, 1·2 가 아무것도 말해 주지 않을 때만 쓴다.
// 셸은 2)가 필요 없다 — Card 2(두께) 유무가 키워드 옵션이고, Card 3 유무는 같은 요소의
// Card 1 칸 7-10(N5-N8)에 있다(162168-162169, 162567-162571). 그래서 리더가 스스로 판정한다.
struct ElemCardIndex {
    std::vector<int> owner;      // 줄 인덱스 → 그 줄이 속한 카드의 시작 줄(-1 = 요소 카드 데이터가 아님)
    std::vector<int> span;       // 카드 시작 줄 → 카드 줄 수(그 밖은 0)
    std::vector<int> eidOf;      // 카드 시작 줄 → EID
    std::vector<int> pidOf;      // 카드 시작 줄 → PID
    std::vector<char> famOf;     // 카드 시작 줄 → 'S' solid / 'H' shell / 'T' tshell / 0
    std::vector<char> opaque;    // 줄 인덱스 → 줄 수를 확정 못 한 섹션인가
    std::map<int, long long> countByPid;          // 파트별 요소 수(솔리드+셸+티쉘)
    std::vector<std::string> opaqueKws;           // 확정 못 한 섹션 키워드들
    std::string opaqueReason;                     // 그 이유(첫 건)
};

// 요소 카드 한 줄을 칸으로 나눈다 — 고정폭(fw)이 맞으면 고정폭, 콤마가 있으면 자유 형식,
// 그 밖에는 공백 토큰. 8 자리 노드 ID 는 칸이 공백 없이 붙으므로 고정폭을 먼저 본다.
//
// strict=true 면 공백 토큰 되돌림을 하지 않는다 — LS-DYNA 가 고정 칸 덱을 읽는 방식 그대로다.
// 관대한 되돌림은 i10 덱에 8 칸으로 쓴 줄도 읽어 내므로, 그 줄을 '정상' 으로 통과시킨다.
// 왕복 검증은 그래서 엄격 모드로 한 번 더 읽어 대조한다.
std::vector<std::string> ecFields(const std::string& line, int fw, bool strict = false) {
    std::string body = line;
    size_t cm = body.find('$');
    if (cm != std::string::npos) body = body.substr(0, cm);
    while (!body.empty() && (body.back() == '\r' || body.back() == '\n')) body.pop_back();
    auto trim = [](const std::string& s) {
        size_t a = s.find_first_not_of(" \t");
        if (a == std::string::npos) return std::string();
        size_t b = s.find_last_not_of(" \t");
        return s.substr(a, b - a + 1);
    };
    std::vector<std::string> out;
    if (body.find(',') != std::string::npos) {
        std::string tok;
        for (char c : body) {
            if (c == ',') { out.push_back(trim(tok)); tok.clear(); }
            else tok += c;
        }
        out.push_back(trim(tok));
        return out;
    }
    bool aligned = true;
    for (size_t i = 0; i < body.size(); i += (size_t)fw) {
        std::string f = trim(body.substr(i, (size_t)fw));
        if (f.find(' ') != std::string::npos || f.find('\t') != std::string::npos) aligned = false;
        out.push_back(f);
    }
    if (aligned || strict) return out;
    return rsTokens(line);
}

int ecInt(const std::vector<std::string>& f, size_t i) {
    if (i >= f.size() || f[i].empty()) return 0;
    const std::string& s = f[i];
    size_t p = (s[0] == '-' || s[0] == '+') ? 1u : 0u;
    if (p >= s.size()) return 0;
    for (size_t q = p; q < s.size(); ++q)
        if (!std::isdigit(static_cast<unsigned char>(s[q]))) return 0;
    try { return std::stoi(s); } catch (...) { return 0; }
}

// 그 줄이 새 카드의 Card 1 로 읽힐 수 있는가(EID·PID 가 모두 양수).
bool ecPlausibleCard1(const std::vector<std::string>& f) {
    return ecInt(f, 0) > 0 && ecInt(f, 1) > 0;
}

bool ecIsData(const std::string& l) {
    size_t g = l.find_first_not_of(" \t");
    if (g == std::string::npos) return false;
    return l[g] != '$' && !deckscan::isKeywordLine(l);   // 1열 규칙(3차 7판 — 들여 쓴 `*` 줄은 데이터)
}

// 연결 카드(Card 2, Card 3 …)를 셀 때만 쓰는 판정 — 빈 줄도 카드 한 장으로 센다.
// Vol_I 162567-162571: "If mid-side nodes are defined (N5 - N8), then a second line of
// thickness values will be read.  This line may be left blank, but cannot be omitted."
// 빈 줄을 건너뛰면 다음 요소의 Card 1 을 이 카드의 연결 줄로 삼켜 요소가 조용히 사라진다.
bool ecIsCardLine(const std::string& l) {
    size_t g = l.find_first_not_of(" \t");
    if (g == std::string::npos) return true;          // 빈 줄 = 비워 둔 카드
    return l[g] != '$' && !deckscan::isKeywordLine(l);   // 1열 규칙(3차 7판)
}

// PID → 그 파트 요소의 절점 수(고차 정식일 때만 > 0). *PART 카드 2 의 SECID 를 풀어
// *SECTION_SOLID 의 ELFORM 을 본다(228671-228677).
std::map<int, int> ecBuildPidNodes(const std::vector<std::string>& rawLines) {
    std::map<int, int> secElform;      // SECID → ELFORM
    std::map<int, int> partSec;        // PID → SECID
    // ★섹션은 쌓인 묶음까지 · 블록 칸 폭으로(공용 가르기 `cur_sectionBlocks` — 3차 3판 L-12). 예전엔 첫 묶음 · 10 칸만 읽어 쌓인 2차
    //   섹션과 LONG=Y 덱의 2차 파트를 못 알아봐 두 줄 꼴 요소의 절점 줄을 새 요소로 셌다(info 「정의되지 않은 파트」 100 건)
    for (const auto& blk : cur_sectionBlocks(rawLines)) {
        if (blk.kw.rfind("*SECTION_SOLID", 0) != 0) continue;
        for (const auto& st : blk.sets) {
            const int ef = rsIntField(rsCardFields(rawLines[blk.rows[st.a + blk.t]], static_cast<size_t>(blk.w)), 1);
            if (st.id > 0 && ef > 0) secElform[st.id] = ef;
        }
    }
    const int deckFw = deckFieldWidth(rawLines);
    for (const auto& b : rsCollectBlocks(rawLines)) {
        const std::string bareKw = deckscan::kwBare(deckscan::keywordToken(rawLines[b.kwLine]));   // `*PART +` 도 맨 파트다(L-15)
        if (bareKw == "*PART" || bareKw == "*PART_TITLE") {
            const size_t w = keywordFieldWidth(rawLines[b.kwLine], deckFw) >= 20 ? 20 : 10;
            // *PART 는 '제목 줄 + 카드 2' 가 반복된다 — 카드 2 의 칸 0 이 PID, 칸 1 이 SECID.
            // 제목 줄이 비어 있을 수 있으므로 'PID·SECID 가 모두 양수인 줄' 만 카드 2 로 본다.
            for (size_t m = 0; m < b.data.size(); ++m) {
                auto f = rsCardFields(rawLines[b.data[m]], w);
                int pid = rsIntField(f, 0), sec = rsIntField(f, 1);
                if (pid > 0 && sec > 0 && !partSec.count(pid)) partSec[pid] = sec;
            }
        }
    }
    std::map<int, int> out;
    for (const auto& [pid, sec] : partSec) {
        auto it = secElform.find(sec);
        if (it == secElform.end()) continue;
        int n = solidNodesFromElform(it->second);
        if (n > 0) out[pid] = n;
    }
    return out;
}

// ★요소 카드 걸음 — 카드마다 `onCard(시작 줄, 카드 줄들, eid, pid, 키워드 정보, 카드 자리(elementCardSpan — COMPOSITE 는 Card 1 의 칸 3
//   부터), 칸 폭, COMPOSITE 인가)` · 줄 수를 확정 못 한 섹션의 데이터 줄마다 `onOpaque(줄)` ·
//   그 섹션 키워드마다 `onOpaqueKw(info)`. 색인(`ecBuildIndex`)과 줄마다 칸을 두지 않는 소비자(`batteryTakenSpans` 의 요소 번호 —
//   3차 4판 L-18: 큰 덱에서 줄마다 18 바이트의 색인을 잠깐 지었다)가 같은 걸음을 쓴다 — 줄 수 판정이 둘이면 갈린다
template <class OnCard, class OnOpaque, class OnOpaqueKw>
void ecWalk(const std::vector<std::string>& rawLines, bool strict, int deckFw, OnCard onCard, OnOpaque onOpaque, OnOpaqueKw onOpaqueKw) {
    const size_t n = rawLines.size();
    // 칸 폭은 매뉴얼 한 곳(ElementCardLayout)에서만 정한다 — *KEYWORD 의 i10/long(19305-19360)과
    // 키워드 줄 접미사('%','+','-')다. `deckFw` 를 주면 그것이 기본 폭이다 — `*KEYWORD` 줄이 없는 줄 묶음
    // (덱 폭으로 쓴, 넣을 블록)을 그 덱의 폭으로 읽을 때다.
    const int fw = deckFw > 0 ? deckFw : deckFieldWidth(rawLines);

    const std::map<int, int> pidNodes = ecBuildPidNodes(rawLines);

    ElementKeywordInfo info;
    bool inElem = false;
    bool composite = false;   // COMPOSITE 계열(다른 옵션과 쌓지 않은 것) — 층 카드가 이어지는 데까지가 한 카드(D17 · 2026-12-04)
    int sectionFw = fw;
    size_t done = 0;   // 앞 카드가 삼킨 줄의 다음 자리 — 카드 줄은 시작 줄 뒤로 이어진다(사이의 주석 줄은 데이터가 아니다)
    std::vector<size_t> own;
    for (size_t i = 0; i < n; ++i) {
        const std::string& line = rawLines[i];
        if (deckscan::isKeywordLine(line)) {
            info = parseElementKeyword(line);
            inElem = (info.family != ElemFamily::NONE);
            // ★COMPOSITE 는 줄 수가 층 카드 수로 정해진다 — 리더와 같은 규칙(`compositePlyLine` — 넷째 칸이 0 · 빈칸인 줄이 층)으로 카드를
            //   가른다. 예전엔 「줄 수를 확정할 수 없는 섹션」 으로 그 요소를 지우거나 고치는 op 을 거절했다(쌓은 꼴은 그대로 거절)
            composite = inElem && info.dataDependent && gridVariantKeyword(line);
            sectionFw = keywordFieldWidth(line, fw);
            if (inElem && !info.supported && !composite) onOpaqueKw(info);
            continue;
        }
        if (!inElem || !ecIsData(line)) continue;
        if (!info.supported && !composite) { onOpaque(i); continue; }
        if (i < done) continue;          // 앞 카드가 이미 삼킨 줄

        auto f = ecFields(line, sectionFw, strict);
        int eid = ecInt(f, 0), pid = ecInt(f, 1);
        if (composite) {
            own.clear();
            own.push_back(i);
            size_t j = i + 1;
            while (j < n) {
                if (deckscan::isKeywordLine(rawLines[j])) break;
                if (!ecIsData(rawLines[j])) { ++j; continue; }   // 주석 · 빈 줄은 카드 줄이 아니다(층 사이)
                if (!compositePlyLine(rawLines[j], sectionFw)) break;
                own.push_back(j);
                ++j;
            }
            done = own.back() + 1;
            ElementCardSpan cs;   // COMPOSITE — 절점은 Card 1 의 칸 3 부터(셸 N1-N4 · 두께 셸 N1-N8)
            cs.lines = static_cast<int>(own.size());
            cs.nodeFirst = 0;
            cs.nodeLines = 1;
            cs.nodeFieldSkip = 2;
            onCard(i, own, eid, pid, info, cs, sectionFw, true);
            continue;
        }
        // 줄 수 사다리는 공용 판정기 한 곳에만 둔다(`parser/ElementCardLayout.h` 의
        // `elementCardSpan`) — 여기 사본이 있었고 `cleanup-nodes` 가 **같은** 판정을 해야 했다.
        // 갈리면 한쪽이 연결 줄로 본 줄을 다른 쪽이 Card 1 로 읽어 절점 참조를 놓친다.
        int pidN = 0;
        {
            auto pit = pidNodes.find(pid);
            if (pit != pidNodes.end()) pidN = pit->second;
        }
        const ElementCardSpan span = elementCardSpan(info, f, pidN);
        const int lines = span.lines;

        // 이 카드가 차지하는 데이터 줄을 모은다(사이에 낀 주석·빈 줄은 카드에 넣지 않는다).
        own.clear();
        own.push_back(i);
        size_t j = i + 1;
        while ((int)own.size() < lines && j < n) {
            if (deckscan::isKeywordLine(rawLines[j])) break;   // 섹션이 끝났다(1열 규칙 · 3차 7판)
            if (ecIsCardLine(rawLines[j])) own.push_back(j);              // 빈 줄도 카드다
            ++j;
        }
        // 마지막 안전망 — 위에서 정한 줄 수로 설명되지 않는 줄(카드 1 로도 요소로도 볼 수 없는 줄)이
        // 이어지면 같은 카드로 삼킨다. 옵션·ELFORM 이 아무것도 말해 주지 않을 때만 여기 온다.
        if (info.family == ElemFamily::SOLID && info.optionNodes == 0 && !pidNodes.count(pid)) {
            while (j < n) {
                if (deckscan::isKeywordLine(rawLines[j])) break;
                if (!ecIsData(rawLines[j])) { ++j; continue; }
                auto nf = ecFields(rawLines[j], sectionFw, strict);
                if (ecPlausibleCard1(nf)) break;
                own.push_back(j);
                ++j;
            }
        }
        done = own.back() + 1;
        onCard(i, own, eid, pid, info, span, sectionFw, false);
    }
}

ElemCardIndex ecBuildIndex(const std::vector<std::string>& rawLines, bool strict = false, int deckFw = 0) {
    ElemCardIndex idx;
    size_t n = rawLines.size();
    idx.owner.assign(n, -1);
    idx.span.assign(n, 0);
    idx.eidOf.assign(n, 0);
    idx.pidOf.assign(n, 0);
    idx.famOf.assign(n, 0);
    idx.opaque.assign(n, 0);
    ecWalk(rawLines, strict, deckFw,
           [&idx](size_t i, const std::vector<size_t>& own, int eid, int pid, const ElementKeywordInfo& ki, const ElementCardSpan&, int, bool) {
               const ElemFamily fam = ki.family;
               for (size_t o : own) idx.owner[o] = (int)i;
               idx.span[i] = (int)own.size();
               idx.eidOf[i] = eid;
               idx.pidOf[i] = pid;
               idx.famOf[i] = (fam == ElemFamily::SOLID) ? 'S' : (fam == ElemFamily::SHELL) ? 'H' : 'T';
               if (eid > 0) idx.countByPid[pid] += 1;
           },
           [&idx](size_t i) { idx.opaque[i] = 1; },
           [&idx](const ElementKeywordInfo& info) {
               idx.opaqueKws.push_back(info.keyword);
               if (idx.opaqueReason.empty()) idx.opaqueReason = info.reason;
           });
    return idx;
}

}  // namespace (요소 카드 걸음 공개 — 아래)

// ★격자 요소 카드 걸음의 공개 창구(2026-12-04 · 사용자 결정 「COMPOSITE 를 아는 걸음 전부」) — 정본 걸음(`ecWalk`)을 그대로 쓴다. 절점은
//   그 카드의 정본 자리(`elementCardSpan` 의 절점 줄 · 칸 — COMPOSITE 는 Card 1 의 칸 3 부터)에서 읽는다
void forEachElementCard(const std::vector<std::string>& lines, const std::function<void(const ElementCardView&)>& onCard,
                        const std::function<void(size_t, const std::string&)>& onOpaque) {
    std::string opaqueKw;
    ElementCardView v;
    ecWalk(lines, false, 0,
           [&](size_t i, const std::vector<size_t>& own, int eid, int pid, const ElementKeywordInfo& ki, const ElementCardSpan& span, int fw,
               bool composite) {
               v.line = i;
               v.own = &own;
               v.eid = eid;
               v.pid = pid;
               v.family = ki.family;
               v.keyword = &ki.keyword;
               v.composite = composite;
               v.compositeLong = composite && ki.keyword.find("_LONG") != std::string::npos;
               v.fw = fw;
               v.nodes.clear();
               for (int k = span.nodeFirst; k < span.nodeFirst + span.nodeLines && k < static_cast<int>(own.size()); ++k) {
                   const auto f = ecFields(lines[own[static_cast<size_t>(k)]], fw);
                   for (size_t q = (k == span.nodeFirst) ? static_cast<size_t>(span.nodeFieldSkip) : 0u; q < f.size() && q < 10; ++q) {
                       const int n = ecInt(f, q);
                       if (n > 0) v.nodes.push_back(n);
                   }
               }
               onCard(v);
           },
           [&](size_t i) { if (onOpaque) onOpaque(i, opaqueKw); },
           [&](const ElementKeywordInfo& info) { opaqueKw = info.keyword; });
}

namespace {

const char* const kAdviceSetVariant =
    "`_SET` 변형으로 바꾸고 전 층 세트를 주세요";
const char* const kAdviceDuplicate =
    "층마다 카드를 복제하세요(`_SET` 변형이 없습니다)";
const char* const kAdviceMass =
    "집중질량을 층에 나눌 수 없습니다 — 직접 배분하세요";
const char* const kAdviceUnknownField =
    "칸 뜻이 카드마다 달라 자리를 확정하지 않았습니다 — 이 줄을 직접 확인하세요";
const char* const kAdviceOutside =
    "화이트리스트 밖입니다 — 이 줄에 죽은 PID 값이 있습니다(칸 뜻은 확인하지 않았습니다)";

// 스칼라 PID 칸: 카드 1 의 정해진 칸만 본다
struct RsScalarKw {
    const char* prefix;
    bool notSet;          // true 면 _SET 변형은 제외한다
    int fields[2];        // -1 로 끝낸다
    const char* advice;
};

const RsScalarKw kScalarPidKws[] = {
    {"*DAMPING_PART_MASS",              true,  {0, -1}, kAdviceSetVariant},
    {"*DAMPING_PART_STIFFNESS",         true,  {0, -1}, kAdviceSetVariant},
    {"*PART_MOVE",                      false, {0, -1}, kAdviceSetVariant},
    {"*BOUNDARY_PRESCRIBED_MOTION_RIGID", false, {0, -1}, kAdviceSetVariant},
    {"*CONSTRAINED_RIGID_BODIES",       false, {0,  1}, kAdviceSetVariant},
    {"*INITIAL_VELOCITY_GENERATION",    false, {0, -1}, kAdviceSetVariant},
    {"*MAT_ADD_THERMAL_EXPANSION",      false, {0, -1}, kAdviceDuplicate},
    {"*DEFORMABLE_TO_RIGID",            false, {0, -1}, kAdviceDuplicate},
};

// 칸 자리를 확정하지 않은 키워드 — 있다는 것만 한 줄로 알린다
const char* const kUnknownFieldKws[] = {
    "*DEFINE_FRICTION", "*ALE_", "*CONSTRAINED_LAGRANGE_IN_SOLID",
    "*RIGIDWALL_", "*AIRBAG_",
};

// '모르는 자리' 훑기에서 뺄 키워드 — 정의·기하·물성·제어 카드의 숫자 칸은
// 죽은 값과 우연히 같기만 해도 걸려 경고가 쓰레기가 된다.
const char* const kMaybeSkipKws[] = {
    "*NODE", "*ELEMENT", "*PART", "*MAT", "*SECTION", "*EOS", "*HOURGLASS",
    "*DEFINE_CURVE", "*DEFINE_TABLE", "*DEFINE_COORDINATE", "*DEFINE_VECTOR",
    "*CONTROL", "*DATABASE_BINARY", "*DATABASE_EXTENT", "*KEYWORD", "*END",
    "*TITLE", "*INCLUDE", "*PARAMETER", "*COMMENT", "*INITIAL_STRESS",
    "*INITIAL_STRAIN", "*SET_", "*CONTACT",
};


// 카드의 MID 칸이 숫자면 그 값, 아니면 0(자리표시·라벨)
int matCardLiteralMid(const std::string& label) {
    if (label.empty()) return 0;
    for (char c : label) if (!std::isdigit(static_cast<unsigned char>(c))) return 0;
    try { return std::stoi(label); } catch (...) { return 0; }
}

// label 이 같은 MID 칸을 value 로 오른쪽 정렬 치환. 뒤 칸부터 바꿔 앞 오프셋을 보존한다.
std::string matCardReplaceMidFields(std::string card, const std::vector<MatMidField>& fields,
                                    const std::string& label, const std::string& value) {
    for (auto it = fields.rbegin(); it != fields.rend(); ++it) {
        if (it->label != label) continue;
        std::string v = value;
        while (v.size() < it->width) v = " " + v;
        card.replace(it->start, it->width, v);
    }
    return card;
}

// 재질 하나짜리 카드(offset·CZM)에 새 MID 를 넣는다. 첫 *MAT 블록 MID 칸의 토큰(@MID@·@CZM_MID@·10·MAT01 …)을
// 라벨로 보고 같은 라벨인 블록을 칸 폭 안에서 바꾼다 — 예전엔 @MID@ 를 10자·숫자 길이 문자열로 바꿔 줄이 밀렸다.
// 첫 칸 밖에 남은 @MID@(다른 카드의 MID 참조)는 자리표시 폭 안에서 오른쪽 정렬한다.
std::string matCardAssignMid(const std::string& card, int mid) {
    const std::string midStr = std::to_string(mid);
    auto fields = matCardFindMidFields(card);
    std::string out = fields.empty() ? card : matCardReplaceMidFields(card, fields, fields.front().label, midStr);
    const std::string ph = "@MID@";
    for (size_t pos = out.find(ph); pos != std::string::npos; pos = out.find(ph, pos + 1)) {
        std::string v = midStr;
        if (v.size() < ph.size()) v = std::string(ph.size() - v.size(), ' ') + v;
        out.replace(pos, ph.size(), v);
    }
    return out;
}

// Wildcard pattern match for *PART titles. Supports:
//   '*' — any string of chars (including empty)
//   '?' — any single char
// Matching is iterative (no recursion-depth concerns), case-sensitive,
// and lookahead-style: O(|pattern| * |text|).
//
// Used by ModelAssembler::applyIGA() when a target specifies target_name
// instead of target_pid.
bool wildcardMatch(const std::string& pattern, const std::string& text) {
    size_t p = 0, t = 0;
    size_t starP = std::string::npos;  // position of last '*' in pattern
    size_t starT = 0;                   // text position when we hit that '*'
    while (t < text.size()) {
        if (p < pattern.size() && (pattern[p] == '?' || pattern[p] == text[t])) {
            ++p; ++t;
        } else if (p < pattern.size() && pattern[p] == '*') {
            starP = p++;
            starT = t;
        } else if (starP != std::string::npos) {
            // Backtrack: extend the previous '*' by one more char of text
            p = starP + 1;
            t = ++starT;
        } else {
            return false;
        }
    }
    // Consume trailing '*'s in pattern
    while (p < pattern.size() && pattern[p] == '*') ++p;
    return p == pattern.size();
}

struct PronyTerm { double g; double beta; };  // G_i, β_i (= 1/τ_i)

// Parse *MAT_GENERAL_VISCOELASTIC or *MAT_VISCOELASTIC shear Prony terms.
// Returns list of {gi, βi} where βi > 0 (βi=0 = G∞, skipped here).
std::vector<PronyTerm> parsePronyShear(const std::string& matCard) {
    std::vector<PronyTerm> terms;
    std::istringstream ss(matCard);
    std::string line;

    bool isGeneral = false, isSimple = false;
    int dataLineIdx = 0;   // lines after header/comment/title
    bool inData = false;

    while (std::getline(ss, line)) {
        // Trim
        std::string up = line;
        for (auto& c : up) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
        auto ltrim = [](const std::string& s) {
            size_t i = 0; while (i < s.size() && std::isspace((unsigned char)s[i])) i++; return s.substr(i); };
        std::string upt = ltrim(up);

        const bool kwLine = deckscan::isKeywordLine(line);   // 1열 규칙(3차 7판) — 들여 쓴 `  *MAT_…` 글은 키워드가 아니다
        if (kwLine && upt.rfind("*MAT_GENERAL_VISCOELASTIC", 0) == 0) { isGeneral = true; inData = false; dataLineIdx = 0; continue; }
        if (kwLine && upt.rfind("*MAT_VISCOELASTIC", 0) == 0 && upt.rfind("*MAT_VISCOELASTIC_HILL", 0) != 0) { isSimple = true; inData = false; dataLineIdx = 0; continue; }
        if (!isGeneral && !isSimple) continue;
        if (upt.empty() || upt[0] == '$' || deckscan::isKeywordLine(line)) continue;  // comment / next keyword

        inData = true;
        dataLineIdx++;

        if (isSimple) {
            // *MAT_VISCOELASTIC: Card 1 = MID RO BULK G0 GI BETA
            // G(t) = GI + (G0-GI)*exp(-BETA*t) → single Prony term: g=(G0-GI), β=BETA
            if (dataLineIdx == 1) {
                std::istringstream ls(line);
                double mid, ro, bulk, g0, gi, beta;
                if (ls >> mid >> ro >> bulk >> g0 >> gi >> beta) {
                    double gProny = g0 - gi;
                    if (gProny > 0.0 && beta > 0.0)
                        terms.push_back({gProny, beta});
                }
                break; // only one data line
            }
        } else {
            // *MAT_GENERAL_VISCOELASTIC:
            // Card 1: MID RO BULK ...  (skip)
            // Card 2: LCID NT BSTART TRAMP ... (skip)
            // Card 3+: gi betai ki betaki  (Prony pairs, repeat)
            if (dataLineIdx <= 2) continue; // skip cards 1 & 2
            // Parse gi betai (first two fields; ki betaki for bulk, ignored)
            // Fields may be fixed-width or space-separated
            std::istringstream ls(line);
            double g, beta, ki, betaki;
            if (ls >> g >> beta >> ki >> betaki) {
                if (beta > 0.0 && g > 0.0)  // betai=0 → G∞, skip
                    terms.push_back({g, beta});
            }
        }
    }
    return terms;
}

// Shear loss modulus G''(ω) from Prony terms
double computeGLoss(const std::vector<PronyTerm>& terms, double omega) {
    double g2 = 0.0;
    for (const auto& t : terms) {
        double tau = 1.0 / t.beta;
        double wt  = omega * tau;
        g2 += t.g * wt / (1.0 + wt * wt);
    }
    return g2;
}

// Compute VC [stress·time/length] from PSA material card, drop height, layer thickness
// VC = η / t_layer = G''(ω) / (ω × t_layer)
// v_impact [mm/s] = sqrt(2 × 9810 mm/s² × h_mm)
// ω [rad/s] = 2π × v / t_layer  (layer traversal time as characteristic period)
double computeAutoVC(const std::string& matCard, double dropHeight_mm, double layerThickness_mm) {
    if (dropHeight_mm <= 0.0 || layerThickness_mm <= 0.0) return 0.0;
    auto terms = parsePronyShear(matCard);
    if (terms.empty()) return 0.0;

    double v    = std::sqrt(2.0 * 9810.0 * dropHeight_mm);          // mm/s
    double omega = 2.0 * 3.14159265358979323846 * v / layerThickness_mm; // rad/s
    double G2   = computeGLoss(terms, omega);                        // MPa
    double vc   = G2 / (omega * layerThickness_mm);                  // MPa·s/mm = GPa·s/m
    return vc;
}

// 구성원 PID 목록을 *SET_PART_LIST 데이터 줄로 되돌린다 — 한 줄 8개, 10칸 고정폭.
// 층이 늘어 구성원이 8개를 넘으면 줄을 더 쓴다(한 줄에 몰아 쓰면 LS-DYNA 가 9번째부터 못 읽는다).
std::vector<std::string> rsFormatSetMembers(const std::vector<int>& members, size_t w = 0) {   // w 0 이면 g_rsCw(덱 줄을 고쳐 쓴다)
    if (w == 0) w = g_rsCw;
    std::vector<std::string> out;
    for (size_t i = 0; i < members.size(); i += 8) {
        std::ostringstream ln;
        for (size_t j = i; j < members.size() && j < i + 8; ++j) ln << std::setw(static_cast<int>(w)) << members[j];
        out.push_back(ln.str());
    }
    return out;
}

// *SET_PART_LIST_TITLE 한 벌
std::string rsMakePartSetBlock(int sid, const std::string& title, const std::vector<int>& members) {
    std::ostringstream b;
    b << "*SET_PART_LIST_TITLE\n" << title << "\n";
    b << "$#     sid\n";
    b << std::setw(10) << sid << "\n";
    b << "$#    pid1      pid2      pid3      pid4      pid5      pid6      pid7      pid8\n";
    for (const auto& ln : rsFormatSetMembers(members, 10)) b << ln << "\n";   // 새 블록은 표준 폭 — 쓸 때 덱 폭으로 넓힌다
    return b.str();
}

} // anonymous namespace

// md_setField 는 아래쪽(카드 필드 고정폭 치환)에 정의돼 있다 — 이관에서 그대로 쓴다.
static std::string md_setField(const std::string& line, int startCol, int width, int value);

// ── 죽은 참조 이관 ───────────────────────────────────────────────────────────
// 탐지만 하면 결국 사람이 손으로 고쳐야 한다. 옮길 수 있는 것은 옮긴다.
//   · 체적 의미로 쓰이는 *SET_PART_* : 죽은 PID 를 층 PID 전부로 편다
//   · tied 계열 접촉                 : 상대측 기하를 적층 축에 투영해 층이 유일할 때만 그 층으로
//   · 한 세트를 tied 와 체적이 함께 쓰면 : 세트를 복제해 tied 쪽만 한 층으로 갈라 준다
//   · 그 밖의 접촉(AUTOMATIC·ERODING…) : 모든 층이 solid 일 때만 전 층으로
// 층을 하나로 정하지 못하거나 shell 층이 섞이면 옮기지 않고 이유와 함께 보고한다.
// 전 층으로 펴면 내부 계면까지 묶여 층간 상대 전단이 죽는다 — 그래서 tied 는 층을 고른다.
void ModelAssembler::migrateDeadReferences(const std::set<int>& deadPids,
                                           const PidRefMigrateCtx& ctx,
                                           std::set<size_t>& handled,
                                           std::vector<PidRefFinding>& moved) {
    const RsCardWidth rsw(deckFieldWidth(rawLines_));   // LONG 덱이면 칸 20
    const int cw = static_cast<int>(g_rsCw);
    if (deadPids.empty() || ctx.newPids.empty()) return;

    const auto blocks = rsCollectBlocks(rawLines_);
    // 세트의 소비자를 세는 일은 덱 전체를 볼 수 있을 때만 사실이다 — *INCLUDE 가 있으면
    // tied 접촉이 그 안에 있어도 보이지 않는다. 그런 세트를 전 층으로 펴면 숨은 tied 가
    // 전 층에 붙어 내부 계면까지 묶인다(결정 2 가 금지한 상태다).
    size_t inclFirst = 0;
    const size_t inclCount = rsCountIncludes(rawLines_, inclFirst);
    std::map<size_t, std::string> cardEdit;      // 접촉 카드 1 한 줄 치환
    std::vector<std::string> newSetBlocks;       // 새로 만드는 *SET_PART_LIST

    bool anyShell = false;
    for (const auto& e : ctx.layerEtypes) if (e == "shell") anyShell = true;

    auto record = [&](const char* grade, const std::string& kw, size_t li, const std::string& text) {
        PidRefFinding f;
        f.axis = "PID";
        f.keyword = kw;
        f.line = static_cast<int>(li) + 1;
        f.text = rawLines_[li];
        f.grade = grade;
        f.advice = text;
        moved.push_back(f);
        handled.insert(li);      // 스캐너가 같은 줄을 다른 말로 또 적지 않게 한다
    };

    // 1. 죽은 PID 를 담은 *SET_PART_* 를 모은다(_GENERATE·_ADD 는 칸 뜻이 달라 건드리지 않는다)
    struct MSet {
        int sid = 0;
        std::string kw;
        bool column = false;
        bool comma = false;
        std::vector<size_t> memberLines;
        std::vector<int> members;              // LIST 형 구성원(순서 유지)
    };
    std::map<int, MSet> sets;
    for (const auto& b : blocks) {
        if (!rsStarts(b.kw, "*SET_PART")) continue;
        if (rsHas(b.kw, "_GENERATE") || rsHas(b.kw, "_ADD") || rsHas(b.kw, "_INTERSECT")) continue;
        size_t k = rsHas(b.kw, "_TITLE") ? 1u : 0u;
        if (k >= b.data.size()) continue;
        int sid = rsIntField(rsCardFields(rawLines_[b.data[k]]), 0);
        if (sid <= 0) continue;
        MSet s;
        s.sid = sid;
        s.kw = b.kw;
        s.column = rsHas(b.kw, "_COLUMN");
        bool hasDead = false;
        for (size_t m = k + 1; m < b.data.size(); ++m) {
            s.memberLines.push_back(b.data[m]);
            if (rawLines_[b.data[m]].find(',') != std::string::npos) s.comma = true;
            auto f = rsCardFields(rawLines_[b.data[m]]);
            size_t n = s.column ? std::min<size_t>(1, f.size()) : f.size();
            for (size_t q = 0; q < n; ++q) {
                int v = rsIntField(f, q);
                if (v <= 0) continue;
                if (!s.column) s.members.push_back(v);
                if (deadPids.count(v)) hasDead = true;
            }
        }
        if (hasDead) sets[sid] = s;
    }

    // 2. 접촉 카드 1 을 읽는다(SSID MSID SSTYP MSTYP)
    struct MContact {
        size_t cardLine = 0;
        std::string kw;
        bool tied = false;
        bool comma = false;
        int id[2] = {0, 0};
        int styp[2] = {0, 0};
    };
    std::vector<MContact> contacts;
    const auto contactCard1 = rsContactCard1(rawLines_);
    for (const auto& b : blocks) {
        if (!rsStarts(b.kw, "*CONTACT")) continue;
        const auto at = contactCard1.find(b.kwLine);
        if (at == contactCard1.end()) continue;
        const size_t li = at->second;
        auto f = rsCardFields(rawLines_[li]);
        MContact c;
        c.cardLine = li;
        c.kw = b.kw;
        c.tied = rsContactIsTied(b.kw);
        c.comma = rawLines_[li].find(',') != std::string::npos;
        c.id[0] = rsIntField(f, 0);
        c.id[1] = rsIntField(f, 1);
        c.styp[0] = rsIntField(f, 2);
        c.styp[1] = rsIntField(f, 3);
        for (int s = 0; s < 2; ++s) if (c.styp[s] < 0) c.styp[s] = 0;   // 빈 칸은 0
        contacts.push_back(c);
    }

    // 세트를 쓰는 접촉(소비자)
    std::map<int, std::vector<std::pair<size_t, int>>> consumers;   // sid → (접촉 인덱스, 면 0=slave 1=master)
    for (size_t ci = 0; ci < contacts.size(); ++ci)
        for (int s = 0; s < 2; ++s)
            if (contacts[ci].styp[s] == 2 && sets.count(contacts[ci].id[s]))
                consumers[contacts[ci].id[s]].push_back({ci, s});

    const char* sideName[2] = {"slave", "master"};
    auto cardWhere = [&](const MContact& c) {
        return c.kw + "(line " + std::to_string(c.cardLine + 1) + ")";
    };

    // 3. 세트별 판단
    for (auto& [sid, s] : sets) {
        auto& cons = consumers[sid];
        bool anyTied = false;
        for (const auto& [ci, side] : cons) { (void)side; if (contacts[ci].tied) anyTied = true; }

        std::string why;
        if (inclCount > 0)
            why = "*INCLUDE " + std::to_string(inclCount) + " 개를 읽지 않아 이 세트의 소비자를"
                  " 모두 볼 수 없습니다 — 그 안에 tied 접촉이 있으면 전 층으로 펴는 것이 틀립니다";
        else if (s.column && anyTied)
            why = "*SET_PART_COLUMN 은 구성원마다 칸이 딸려 있어 tied 용으로 복제하지 않습니다";
        else if (s.column && s.comma)
            why = "콤마 자유 형식의 *SET_PART_COLUMN 은 칸 자리를 확정할 수 없습니다";
        else if (ctx.isMerge && anyTied)
            why = "merge 로 파트가 하나가 되어 원 파트의 면을 특정할 수 없습니다 —"
                  " tied 접촉은 세그먼트 세트로 바꾸세요";
        else if (!ctx.isMerge && anyShell && !cons.empty())
            why = "shell 층이 섞여 접촉 외피를 확정할 수 없습니다";

        // tied 소비자의 층을 먼저 다 정한다 — 하나라도 못 정하면 세트를 통째로 두고 보고만 한다.
        // 한쪽만 옮기고 세트를 전 층으로 펴면 못 옮긴 tied 가 전 층에 붙어 내부 계면까지 묶인다.
        std::map<size_t, int> tiedLayer;
        if (why.empty() && !ctx.isMerge) {
            for (const auto& [ci, side] : cons) {
                if (!contacts[ci].tied) continue;
                if (contacts[ci].comma) {
                    why = "콤마 자유 형식의 접촉 카드 1 " + cardWhere(contacts[ci]) + " 은 칸 자리를 확정할 수 없습니다";
                    break;
                }
                int other = 1 - side;
                double lo = 0.0, hi = 0.0;
                std::string w;
                int layer = -1;
                if (pidRefSideAxisRange(contacts[ci].styp[other], contacts[ci].id[other], ctx.axis, lo, hi, w))
                    layer = pidRefPickLayer(ctx, lo, hi, w);
                if (layer < 0) {
                    why = "tied 접촉 " + cardWhere(contacts[ci]) + ": " + w;
                    break;
                }
                tiedLayer[ci] = layer;
            }
        }

        if (!why.empty()) {
            for (size_t li : s.memberLines) {
                auto f = rsCardFields(rawLines_[li]);
                size_t n = s.column ? std::min<size_t>(1, f.size()) : f.size();
                bool dead = false;
                for (size_t q = 0; q < n; ++q) if (deadPids.count(rsIntField(f, q))) dead = true;
                if (dead)
                    record("left", s.kw, li,
                           "세트 " + std::to_string(sid) + " 의 구성원입니다 — " + why + " (그대로 두었습니다)");
            }
            for (const auto& [ci, side] : cons)
                record("left", contacts[ci].kw, contacts[ci].cardLine,
                       std::string(sideName[side]) + " part set " + std::to_string(sid) + " — " + why);
            continue;
        }

        // 3a. 원 세트를 편다 — 죽은 PID 자리에 새 PID(restack: 층 전부, merge: 합친 PID)를 넣는다
        if (s.column) {
            for (size_t li : s.memberLines) {
                auto f = rsCardFields(rawLines_[li]);
                if (f.empty() || !deadPids.count(rsIntField(f, 0))) continue;
                std::vector<std::string> rep;
                for (int np : ctx.newPids) rep.push_back(md_setField(rawLines_[li], 0, cw, np));
                pidRefRewrites_[li] = rep;
                record("moved", s.kw, li,
                       "세트 " + std::to_string(sid) + ": 죽은 PID 줄을 새 PID " +
                       std::to_string(ctx.newPids.front()) +
                       (ctx.newPids.size() > 1 ? ".." + std::to_string(ctx.newPids.back()) : "") +
                       " 줄로 바꿨습니다(딸린 칸은 그대로 복사)");
            }
        } else {
            std::vector<int> out;
            std::set<int> seen;
            for (int m : s.members) {
                if (deadPids.count(m)) {
                    for (int np : ctx.newPids) if (seen.insert(np).second) out.push_back(np);
                } else if (seen.insert(m).second) {
                    out.push_back(m);
                }
            }
            auto repl = rsFormatSetMembers(out);
            if (repl.empty()) repl.push_back("");
            pidRefRewrites_[s.memberLines.front()] = repl;
            for (size_t i = 1; i < s.memberLines.size(); ++i)
                pidRefRewrites_[s.memberLines[i]] = {};
            std::ostringstream what;
            what << "세트 " << sid << ": 죽은 PID 를 ";
            if (ctx.isMerge) what << "합친 PID " << ctx.newPids.front() << " 로";
            else what << "층 PID " << ctx.newPids.size() << "개 전부로";
            what << " 바꿨습니다(구성원 " << out.size() << "개)";
            for (size_t li : s.memberLines) {
                auto f = rsCardFields(rawLines_[li]);
                bool dead = false;
                for (size_t q = 0; q < f.size(); ++q) if (deadPids.count(rsIntField(f, q))) dead = true;
                if (dead) record("moved", s.kw, li, what.str());
                else handled.insert(li);
            }
        }

        // 3b. tied 소비자는 그 층만 담은 복제 세트로 갈라 준다
        std::map<int, int> dupSid;   // 층 → 새 세트 ID
        for (const auto& [ci, side] : cons) {
            if (!contacts[ci].tied) continue;
            int layer = tiedLayer[ci];
            auto dit = dupSid.find(layer);
            if (dit == dupSid.end()) {
                std::vector<int> mem;
                std::set<int> seen;
                for (int m : s.members) {
                    int v = deadPids.count(m) ? ctx.newPids[layer] : m;
                    if (seen.insert(v).second) mem.push_back(v);
                }
                int nsid = bumpId(maxSetId_, "세트 번호");
                newSetBlocks.push_back(rsMakePartSetBlock(
                    nsid, "KooRemapper tied layer " + std::to_string(layer + 1) +
                          " (from set " + std::to_string(sid) + ")", mem));
                dit = dupSid.emplace(layer, nsid).first;
            }
            std::string line = cardEdit.count(contacts[ci].cardLine)
                             ? cardEdit[contacts[ci].cardLine] : rawLines_[contacts[ci].cardLine];
            cardEdit[contacts[ci].cardLine] = md_setField(line, side * cw, cw, dit->second);
            record("moved", contacts[ci].kw, contacts[ci].cardLine,
                   std::string(sideName[side]) + " part set " + std::to_string(sid) +
                   " → 층 " + std::to_string(layer + 1) + "(PID " + std::to_string(ctx.newPids[layer]) +
                   ") 만 담은 새 세트 " + std::to_string(dit->second) +
                   " 로 바꿨습니다(상대측 기하를 적층 축에 투영해 층이 하나로 정해졌습니다)");
        }
    }

    // 4. 접촉 카드가 죽은 PID 를 직접 가리키는 경우(STYP=3)
    for (size_t ci = 0; ci < contacts.size(); ++ci) {
        auto& c = contacts[ci];
        // merge 로 두 면이 한 덩어리가 되면 그 계면 접촉 자체가 없어진다. 양쪽을 합친 PID 로
        // 바꾸면 자기 자신에 대한 surface-to-surface 가 되어 초기 관통·쓸데없는 자기접촉
        // 비용만 남고 솔버에 따라 거부된다 — 고치지 말고 지우라고 알린다.
        if (ctx.isMerge && c.styp[0] == 3 && c.styp[1] == 3 &&
            deadPids.count(c.id[0]) && deadPids.count(c.id[1])) {
            record("left", c.kw, c.cardLine,
                   "두 면(part " + std::to_string(c.id[0]) + ", part " + std::to_string(c.id[1]) +
                   ") 이 모두 이번 merge 로 합쳐집니다 — 계면이 사라졌으니 이 카드를 지우세요"
                   " (합친 PID 로 바꾸면 자기 자신에 대한 접촉이 됩니다)");
            continue;
        }
        for (int side = 0; side < 2; ++side) {
            if (c.styp[side] != 3 || !deadPids.count(c.id[side])) continue;
            std::string how = std::string(sideName[side]) + " part " + std::to_string(c.id[side]);
            if (c.comma) {
                record("left", c.kw, c.cardLine,
                       how + " — 콤마 자유 형식의 카드 1 은 칸 자리를 확정할 수 없습니다");
                continue;
            }
            auto edit = [&](int startCol, int value) {
                std::string line = cardEdit.count(c.cardLine) ? cardEdit[c.cardLine] : rawLines_[c.cardLine];
                cardEdit[c.cardLine] = md_setField(line, startCol, cw, value);
            };
            if (ctx.isMerge) {
                if (c.tied) {
                    record("left", c.kw, c.cardLine,
                           how + " — merge 로 파트가 하나가 되어 원 파트의 면을 특정할 수 없습니다"
                                 " (세그먼트 세트로 바꾸세요)");
                } else {
                    edit(side * cw, ctx.newPids.front());
                    record("moved", c.kw, c.cardLine,
                           how + " → 합친 PID " + std::to_string(ctx.newPids.front()) + " 로 바꿨습니다");
                }
                continue;
            }
            if (anyShell) {
                record("left", c.kw, c.cardLine, how + " — shell 층이 섞여 접촉 외피를 확정할 수 없습니다");
                continue;
            }
            if (c.tied) {
                int other = 1 - side;
                double lo = 0.0, hi = 0.0;
                std::string w;
                int layer = -1;
                if (pidRefSideAxisRange(c.styp[other], c.id[other], ctx.axis, lo, hi, w))
                    layer = pidRefPickLayer(ctx, lo, hi, w);
                if (layer < 0) {
                    record("left", c.kw, c.cardLine, how + " — " + w);
                    continue;
                }
                edit(side * cw, ctx.newPids[layer]);
                record("moved", c.kw, c.cardLine,
                       how + " → 층 " + std::to_string(layer + 1) + "(PID " +
                       std::to_string(ctx.newPids[layer]) +
                       ") 로 바꿨습니다(상대측 기하를 적층 축에 투영해 층이 하나로 정해졌습니다)");
            } else {
                int nsid = bumpId(maxSetId_, "세트 번호");
                newSetBlocks.push_back(rsMakePartSetBlock(
                    nsid, "KooRemapper restack layers (from part " + std::to_string(c.id[side]) + ")",
                    ctx.newPids));
                edit(side * cw, nsid);
                edit((2 + side) * cw, 2);              // STYP 3(파트) → 2(파트 집합)
                record("moved", c.kw, c.cardLine,
                       how + " → 층 PID " + std::to_string(ctx.newPids.size()) +
                       "개를 담은 새 세트 " + std::to_string(nsid) + " (STYP 3→2) 로 바꿨습니다");
            }
        }
    }

    // 5. merge 는 새 PID 가 하나뿐이라 스칼라 PID 칸도 옮길 수 있다.
    //    restack 에서 이 칸들을 '직접 고치세요' 로 남기는 이유는 칸 하나에 층 N 개를 못 담기 때문이다 —
    //    merge 에는 그 문제가 없다. 그대로 두면 감쇠·이력·열팽창이 빈 파트에 걸린 채 해석이 돈다.
    if (ctx.isMerge && ctx.newPids.size() == 1) {
        const int mergedPid = ctx.newPids.front();
        auto deadPid = [&](int v) { return v > 0 && deadPids.count(v) > 0; };

        for (const auto& b : blocks) {
            // 5a. 칸 자리가 확정된 스칼라 PID 키워드
            for (const auto& sk : kScalarPidKws) {
                if (!rsStarts(b.kw, sk.prefix)) continue;
                if (sk.notSet && rsHas(b.kw, "_SET")) continue;
                size_t k = rsFirstCard(b.kw);
                if (k >= b.data.size()) break;
                size_t li = b.data[k];
                if (pidRefRewrites_.count(li) || cardEdit.count(li)) break;
                auto f = rsCardFields(rawLines_[li]);
                std::string line = rawLines_[li];
                bool changed = false;
                int hit = 0;
                for (int q = 0; q < 2 && sk.fields[q] >= 0; ++q)
                    if (deadPid(rsIntField(f, static_cast<size_t>(sk.fields[q])))) ++hit;
                // 두 칸이 모두 죽었다면 합친 뒤 자기 자신을 가리키는 카드가 된다(강체 결합이 의미를 잃는다)
                if (hit >= 2) {
                    record("left", b.kw, li,
                           "두 칸이 모두 이번 merge 로 사라진 파트입니다 — 합치면 자기 자신을 가리키게 되므로"
                           " 그대로 두었습니다. 이 카드가 필요한지 확인하세요");
                    break;
                }
                for (int q = 0; q < 2 && sk.fields[q] >= 0; ++q) {
                    int col = sk.fields[q] * cw;
                    if (!deadPid(rsIntField(f, static_cast<size_t>(sk.fields[q])))) continue;
                    line = md_setField(line, col, cw, mergedPid);
                    changed = true;
                }
                if (changed) {
                    cardEdit[li] = line;
                    record("moved", b.kw, li,
                           "죽은 PID 를 합친 PID " + std::to_string(mergedPid) + " 로 바꿨습니다");
                }
                break;
            }

            // 5b. 목록형 *DATABASE_HISTORY_PART 의 PID 칸
            // (*ELEMENT_MASS 는 여기서 다루지 않는다 — 칸 자리가 변형마다 다르고(EID NID MASS PID /
            //  *_PART 는 PID MASS) 잘못 짚으면 노드 ID 를 PID 로 덮어쓴다. 집중질량은 보고만 한다.)
            bool histPart = rsStarts(b.kw, "*DATABASE_HISTORY_PART") && !rsHas(b.kw, "_SET");
            if (!histPart) continue;
            for (size_t m = 0; m < b.data.size(); ++m) {
                size_t li = b.data[m];
                if (pidRefRewrites_.count(li) || cardEdit.count(li)) continue;
                auto f = rsCardFields(rawLines_[li]);
                std::string line = rawLines_[li];
                bool changed = false;
                // *ELEMENT_MASS 는 PID 칸(2번째)만 옮긴다 — 노드·요소 축은 옮길 자리가 없다
                size_t from = 0;
                size_t to = f.size();
                std::set<int> seen;   // 이력 목록에 같은 PID 가 두 번 들어가지 않게
                for (size_t q = from; q < to && q < f.size(); ++q) {
                    int v = rsIntField(f, q);
                    if (!deadPid(v)) { if (v > 0) seen.insert(v); continue; }
                    int put = mergedPid;
                    if (histPart && seen.count(mergedPid)) put = 0;   // 이미 있으면 빈 칸으로
                    line = md_setField(line, static_cast<int>(q) * cw, cw, put);
                    if (put > 0) seen.insert(put);
                    changed = true;
                }
                if (changed) {
                    cardEdit[li] = line;
                    record("moved", b.kw, li,
                           "죽은 PID 를 합친 PID " + std::to_string(mergedPid) + " 로 바꿨습니다");
                }
            }
        }
    }

    for (const auto& [li, text] : cardEdit) pidRefRewrites_[li] = {text};
    for (const auto& blk : newSetBlocks) addedKeywordBlocks_.push_back(blk);
}

// 접촉 상대측의 노드를 모아 적층 축 범위를 잰다.
bool ModelAssembler::pidRefSideAxisRange(int styp, int id, int axis,
                                         double& lo, double& hi, std::string& why) const {
    if (axis < 0 || axis > 2) { why = "적층 축을 알 수 없습니다"; return false; }
    if (id <= 0) { why = "상대측 ID 를 읽지 못했습니다"; return false; }

    std::set<int> nodeIds;
    auto addPartNodes = [&](int pid) {
        for (const auto& [eid, elem] : baseMesh_.getElements()) {
            if (elem.partId != pid || removedElementIds_.count(eid)) continue;
            for (int n = 0; n < 8; ++n) if (elem.nodeIds[n] > 0) nodeIds.insert(elem.nodeIds[n]);
        }
        for (const auto& ae : addedElements_)
            if (ae.pid == pid)
                for (int n = 0; n < 8; ++n) if (ae.nodeIds[n] > 0) nodeIds.insert(ae.nodeIds[n]);
        for (const auto& se : addedShellElements_)
            if (se.pid == pid)
                for (int n = 0; n < 4; ++n) if (se.nodeIds[n] > 0) nodeIds.insert(se.nodeIds[n]);
    };
    auto setMembers = [&](const char* prefix, int sid, size_t maxFields, std::vector<int>& out) {
        for (const auto& b : rsCollectBlocks(rawLines_)) {
            if (!rsStarts(b.kw, prefix)) continue;
            if (rsHas(b.kw, "_GENERATE") || rsHas(b.kw, "_ADD")) continue;
            size_t k = rsHas(b.kw, "_TITLE") ? 1u : 0u;
            if (k >= b.data.size()) continue;
            if (rsIntField(rsCardFields(rawLines_[b.data[k]]), 0) != sid) continue;
            for (size_t m = k + 1; m < b.data.size(); ++m) {
                auto f = rsCardFields(rawLines_[b.data[m]]);
                size_t n = std::min(maxFields, f.size());
                for (size_t q = 0; q < n; ++q) {
                    int v = rsIntField(f, q);
                    if (v > 0) out.push_back(v);
                }
            }
        }
    };

    if (styp == 3) {
        addPartNodes(id);
    } else if (styp == 2) {
        std::vector<int> pids;
        setMembers("*SET_PART", id, 64, pids);
        if (pids.empty()) { why = "상대측 파트 집합 " + std::to_string(id) + " 을 찾지 못했습니다"; return false; }
        for (int p : pids) addPartNodes(p);
    } else if (styp == 0) {
        std::vector<int> nodes;
        setMembers("*SET_SEGMENT", id, 4, nodes);
        if (nodes.empty()) { why = "상대측 세그먼트 집합 " + std::to_string(id) + " 을 찾지 못했습니다"; return false; }
        nodeIds.insert(nodes.begin(), nodes.end());
    } else if (styp == 4) {
        std::vector<int> nodes;
        setMembers("*SET_NODE", id, 64, nodes);
        if (nodes.empty()) { why = "상대측 노드 집합 " + std::to_string(id) + " 을 찾지 못했습니다"; return false; }
        nodeIds.insert(nodes.begin(), nodes.end());
    } else {
        why = "상대측 STYP=" + std::to_string(styp) + " 는 기하를 읽는 방법을 정해 두지 않았습니다";
        return false;
    }

    std::unordered_map<int, size_t> addedIdx;
    for (size_t i = 0; i < addedNodes_.size(); ++i) addedIdx[addedNodes_[i].id] = i;

    lo = std::numeric_limits<double>::max();
    hi = std::numeric_limits<double>::lowest();
    size_t seen = 0;
    for (int nid : nodeIds) {
        double c;
        const auto* nd = baseMesh_.getNode(nid);
        if (nd) {
            c = getAxisCoord(nd->position, axis);
        } else {
            auto it = addedIdx.find(nid);
            if (it == addedIdx.end()) continue;
            const auto& an = addedNodes_[it->second];
            c = (axis == 0) ? an.x : (axis == 1) ? an.y : an.z;
        }
        lo = std::min(lo, c);
        hi = std::max(hi, c);
        ++seen;
    }
    if (seen == 0) { why = "상대측 기하(노드 좌표)를 찾지 못했습니다"; return false; }
    return true;
}

// 상대측 범위가 층 하나로만 정해지는가.
int ModelAssembler::pidRefPickLayer(const PidRefMigrateCtx& ctx, double lo, double hi,
                                    std::string& why) const {
    size_t n = ctx.layerLo.size();
    if (n == 0 || ctx.layerHi.size() != n) { why = "층 범위를 계산하지 못했습니다"; return -1; }
    double tol = ctx.tol;
    // 적층 바깥(위·아래)에 있는 상대는 닿는 층이 하나뿐이다 — 틈이 있어도 마찬가지다.
    if (lo >= ctx.layerHi[n - 1] - tol) return static_cast<int>(n) - 1;
    if (hi <= ctx.layerLo[0] + tol) return 0;
    std::vector<size_t> hit;
    for (size_t i = 0; i < n; ++i)
        if (hi >= ctx.layerLo[i] - tol && lo <= ctx.layerHi[i] + tol) hit.push_back(i);
    if (hit.size() == 1) return static_cast<int>(hit[0]);
    if (hit.empty()) { why = "상대측이 적층과 만나지 않아 층을 정할 수 없습니다"; return -1; }
    std::ostringstream w;
    w << "상대측이 층 ";
    for (size_t i = 0; i < hit.size(); ++i) w << (i ? "," : "") << (hit[i] + 1);
    w << " 에 걸쳐 층이 하나로 정해지지 않습니다 — 전 층으로 펴면 내부 계면까지 묶입니다";
    why = w.str();
    return -1;
}

// 이관 결과를 rawLines_ 에 반영한다(스캔·보고가 끝난 뒤에 부른다).
// 덱 머리에 넣을 $ KOOREMAPPER-PIDREF 블록을 만든다.
// '왜 tied 가 아무 일도 안 했는지' 를 파일 안에서 찾을 수 있어야 한다 — 그래서 콘솔이 접더라도
// 이 블록에는 발견을 전부 적는다. 발견이 0 건이면 빈 문자열이다(예전 출력과 바이트 그대로 같아야 한다).
// assemble(writeOutput)과 자기 구현으로 덱을 쓰는 경로(단독 merge)가 같은 문구를 쓰게 하는 자리다.
std::string ModelAssembler::buildPidRefHeaderBlock() const {
    if (pidRefFindings_.empty()) return std::string();
    size_t movedN = 0, maybeN = 0;
    for (const auto& f : pidRefFindings_) {
        if (f.grade == "moved") ++movedN;
        else if (f.grade == "maybe") ++maybeN;
    }
    std::ostringstream blk;
    // maybe 는 rc 에 넣지 않으므로 '못 옮김' 에 섞으면 요약과 종료 코드가 어긋나 보인다 — 따로 센다
    blk << "$ KOOREMAPPER-PIDREF: " << pidRefFindings_.size()
        << " reference(s) — restack/merge 가 비운 PID·지운 요소·지운 노드를 가리키던 자리입니다"
           " (옮김 " << movedN << ", 못 옮김 " << (pidRefFindings_.size() - movedN - maybeN)
        << ", 확인 안 함 " << maybeN << ")\n";
    blk << "$ KOOREMAPPER-PIDREF: 등급 moved=이 덱에서 옮겼습니다, left=옮기지 못했습니다(이유가 붙습니다),"
           " manual=직접 고치세요, unknown=칸 자리 미확정, maybe=화이트리스트 밖(칸 뜻 미확인 — rc 에는 넣지 않습니다)\n";
    blk << "$ KOOREMAPPER-PIDREF: 줄 번호는 이 op 가 읽은 입력 덱 기준입니다"
           "(이 블록과 이관으로 늘어난 줄만큼 아래로 밀려 있습니다)\n";
    for (const auto& f : pidRefFindings_) {
        blk << "$ KOOREMAPPER-PIDREF [" << f.axis << "] line " << f.line << " "
            << f.keyword << " (" << f.grade << "): " << f.advice << "\n";
        blk << "$ KOOREMAPPER-PIDREF   | " << f.text << "\n";
    }
    blk << "$ KOOREMAPPER-PIDREF-END\n";
    return blk.str();
}

// 자기 구현으로 덱을 쓰는 경로(단독 merge)용 진입점 — assemble 과 같은 코드로 같은 결과를 낸다.
// assemble 은 applyMerge 안에서 같은 세 호출(migrate → scan → applyPidRefRewrites)을 한다.
bool ModelAssembler::processDeadReferences(std::vector<std::string>& lines,
                                           const std::set<int>& deadPids,
                                           const std::set<int>& deadEids,
                                           const std::set<int>& deadNodes,
                                           const std::vector<int>& newPids,
                                           const std::string& opName,
                                           const std::string& policy,
                                           std::vector<std::string>& addedBlocks,
                                           std::string& headerBlock,
                                           std::vector<std::string>& consoleLines) {
    rawLines_ = lines;
    infoMessages.clear();
    initMaxSetIdFromRawLines();
    pidRefFindings_.clear();
    pidRefRewrites_.clear();
    addedKeywordBlocks_.clear();
    pidRefPolicy_ = policy.empty() ? std::string("strict") : policy;

    PidRefMigrateCtx mctx;
    mctx.isMerge = true;           // 층 개념이 없다 — 죽은 PID 들이 새 PID 하나로 모인다
    mctx.newPids = newPids;
    std::set<size_t> migrated;
    std::vector<PidRefFinding> movedFindings;
    migrateDeadReferences(deadPids, mctx, migrated, movedFindings);
    scanDeadReferences(opName, deadPids, deadEids, deadNodes, newPids,
                       migrated, std::move(movedFindings));
    applyPidRefRewrites();

    lines = rawLines_;
    addedBlocks = addedKeywordBlocks_;
    headerBlock = buildPidRefHeaderBlock();
    // assemble 은 infoMessages 를 드라이버가 찍는다 — 단독 경로도 같은 문구를 보게 돌려준다
    consoleLines = infoMessages;

    // maybe(화이트리스트 밖)는 칸 뜻을 확인하지 못한 것이라 rc 에 넣지 않는다 — assemble 과 같은 규칙.
    size_t left = 0;
    for (const auto& f : pidRefFindings_)
        if (f.grade != "moved" && f.grade != "maybe") ++left;
    return !(left > 0 && pidRefPolicy_ != "warn");
}

void ModelAssembler::applyPidRefRewrites() {
    if (pidRefRewrites_.empty()) return;
    std::vector<std::string> out;
    out.reserve(rawLines_.size() + 8);
    for (size_t i = 0; i < rawLines_.size(); ++i) {
        auto it = pidRefRewrites_.find(i);
        if (it == pidRefRewrites_.end()) { out.push_back(rawLines_[i]); continue; }
        for (const auto& ln : it->second) out.push_back(ln);
    }
    rawLines_ = std::move(out);
    pidRefRewrites_.clear();
}

// ── 지운 중간면 노드를 가리키는 노드 집합 옮기기 ─────────────────────────────
// 층 두께 합이 원 두께와 같고 분할이 겹치면 새 층 노드가 지워진 노드와 같은 자리에 생긴다.
// 그럴 때만(좌표가 딱 하나 일치할 때만) 세트를 새 노드로 바꾼다 — 그 밖에는 '어느 노드가
// 그 노드인지' 가 정해지지 않으므로 옮기지 않고 예전처럼 보고만 한다.
void ModelAssembler::migrateDeadNodeSets(const std::map<int, int>& subst,
                                         std::set<size_t>& handled,
                                         std::vector<PidRefFinding>& moved) {
    const RsCardWidth rsw(deckFieldWidth(rawLines_));   // LONG 덱이면 칸 20
    const int cw = static_cast<int>(g_rsCw);
    if (subst.empty()) return;
    const auto blocks = rsCollectBlocks(rawLines_);
    for (const auto& b : blocks) {
        // 목록 세트만 옮긴다 — 분류는 정본(`noderefs::listCardOf`). 예전에는 이름이 `*SET_NODE_LIST` 로 시작할 때만 봐서,
        // 매뉴얼상 같은 카드인 맨 `*SET_NODE`(<BLANK>)는 옮기지 않고 아래 정리가 **지웠다**(2026-10-17 실측 — 같은 세트가
        // `_LIST` 면 67·68 → 199·200 으로 옮겨지고 맨 이름이면 둘 다 빠졌다). 범위·증분·칸·세트 ID 표기는 값만 바꿀 수 없다.
        if (noderefs::listCardOf(b.kw) != noderefs::ListCard::SetNodeList) continue;
        size_t start = rsHas(b.kw, "_TITLE") ? 1u : 0u;
        int sid = 0;
        if (start < b.data.size()) sid = rsIntField(rsCardFields(rawLines_[b.data[start]]), 0);
        ++start;
        for (size_t m = start; m < b.data.size(); ++m) {
            size_t li = b.data[m];
            if (!rsCardFixed10(rawLines_[li])) continue;   // 칸 경계가 없는 줄은 건드리지 않는다
            auto f = rsCardFields(rawLines_[li]);
            std::string out = rawLines_[li];
            int changed = 0;
            for (int qi : noderefs::listCardFields(noderefs::ListCard::SetNodeList)) {
                const size_t q = static_cast<size_t>(qi);
                if (q >= f.size()) break;
                auto it = subst.find(rsIntField(f, q));
                if (it == subst.end()) continue;
                out = md_setField(out, static_cast<int>(q) * cw, cw, it->second);
                ++changed;
            }
            if (changed == 0) continue;
            pidRefRewrites_[li] = { out };
            PidRefFinding fd;
            fd.axis = "NODE";
            fd.keyword = b.kw;
            fd.line = static_cast<int>(li) + 1;
            fd.text = rawLines_[li];
            fd.grade = "moved";
            fd.advice = "세트 " + std::to_string(sid) + ": 지운 중간면 노드 " +
                        std::to_string(changed) + " 개를 같은 자리에 생긴 새 층 노드로 바꿨습니다";
            moved.push_back(fd);
            handled.insert(li);
        }
    }
}

// ── 지운 노드를 가리키는 자리를 실제로 정리한다 ──────────────────────────────
// 이관(migrateDeadNodeSets)이 먼저 돌고, 여기 오는 것은 '옮길 곳이 없는' 참조다.
// 남겨 두면 LS-DYNA 가 하드 에러로 멈춘다(현장 실측 Error 10233
// "Set ID … contains node ID … which is undefined under *NODE input").
// 그 문구·번호는 R16 매뉴얼 세 권(Vol_I/II/III) 어디에도 없다 — grep 으로 0 건을 확인했다.
// 그래서 이 주석은 '현장 실측' 이지 매뉴얼 인용이 아니다.
//
// 칸 자리는 전부 매뉴얼로 확정했다(Vol_I.txt 줄 번호):
//   *SET_NODE / _LIST / _LIST_SMOOTH  Card 2a : 칸 1-8 전부 노드 ID        234448-234484
//   *SET_NODE_COLUMN                  Card 2b : 칸 1 만 노드 ID(2-5 는 실수 속성) 234486-234512
//   *SET_NODE_LIST_GENERATE(_INCREMENT)       : 노드 ID 가 아니라 범위 경계  234540-234632
//   *SET_NODE_GENERAL                 Card 2e : 칸 1 은 문자 OPTION         234634-234779
//   *SET_NODE_ADD                     Card 2a : 노드 세트 ID 지 노드 ID 아님 234828-234893
//   *SET_SEGMENT                      Card 2a : 칸 1-4 = N1..N4             235953-236060
//   *BOUNDARY_SPC_NODE                Card 1  : 칸 1 = NID                  46945-47012
//   *CONSTRAINED_EXTRA_NODES_NODE     Card 1  : 칸 2 = NID                  52799-52849
//   *ELEMENT_MASS                             : 칸 2 = 노드 ID              159866-159930
//   *LOAD_NODE_POINT                  Card 1  : 칸 1 = NID                  207114-207168
//   *INITIAL_VELOCITY_NODE                    : 칸 1 = NID                  192116-192161
//   *DATABASE_HISTORY_NODE            Card 1a : 칸 1-8 = ID1..ID8           122112-122180
//   *CONSTRAINED_NODAL_RIGID_BODY             : 칸 4 PNODE / SPC 칸 4 / INERTIA 칸 6  61032-61057
//   *DEFINE_COORDINATE_NODES                  : 칸 2,3,4 = N1,N2,N3         128642-128690
//   *ELEMENT_BEAM/_DISCRETE/_SEATBELT         : 155821-155830 / 157642-157661 / 160315-160344
//
// _GENERATE 는 고치지 않는다 — 매뉴얼이 면책을 명시한다(234577-234581):
//   "All defined IDs between and including BnBEG to BnEND are added to the set. …
//    gaps in the node numbering are not a problem. BnBEG and BnEND may simply be limits
//    on the IDs and not nodal IDs."
// 즉 범위 안 노드를 지워도 LS-DYNA 는 그냥 세트에 안 넣는다. 거절(rc=1)하면 멀쩡한 덱을 막게 된다.
// 반대로 LIST 계열에는 같은 면책 문장이 없다 — 그 대비가 '정리해야 한다' 의 근거다(문장의 부재에
// 기댄 추론이며, 현장 실측과 맞아떨어진다).
void ModelAssembler::cleanupDeadNodeRefs(const std::set<int>& deadNodes,
                                         const std::map<int, int>& subst,
                                         std::set<size_t>& handled,
                                         std::vector<PidRefFinding>& moved) {
    const RsCardWidth rsw(deckFieldWidth(rawLines_));   // LONG 덱이면 칸 20
    const int cw = static_cast<int>(g_rsCw);
    if (deadNodes.empty()) return;
    auto dead = [&](int v) { return v > 0 && deadNodes.count(v) > 0; };

    size_t removedValues = 0, removedLines = 0, movedValues = 0;
    std::vector<std::string> emptiedSets;

    // 이관(migrateDeadNodeSets)이 먼저 고쳐 둔 줄이 있다 — 원본이 아니라 '이관 뒤의 줄' 을 봐야
    // 옮겨 둔 새 노드를 다시 지우지 않는다. 이관은 한 줄을 한 줄로만 바꾼다.
    auto effLine = [&](size_t li) -> std::string {
        auto it = pidRefRewrites_.find(li);
        if (it == pidRefRewrites_.end()) return rawLines_[li];
        return it->second.empty() ? std::string() : it->second.front();
    };

    auto record = [&](const char* grade, const std::string& kw, size_t li,
                      const std::string& advice) {
        if (handled.count(li)) return;
        PidRefFinding f;
        f.axis = "NODE";
        f.keyword = kw;
        f.line = static_cast<int>(li) + 1;
        f.text = rawLines_[li];
        f.grade = grade;
        f.advice = advice;
        moved.push_back(f);
        handled.insert(li);
    };

    // 줄 하나를 지운다(빈 대체 = 삭제)
    auto dropLine = [&](const char* grade, const std::string& kw, size_t li,
                        const std::string& what) {
        if (pidRefRewrites_.count(li)) return;
        pidRefRewrites_[li] = {};
        ++removedLines;
        record(grade, kw, li, what);
    };

    // ── 지우기 전에 '옮길 수 있나' 를 먼저 본다 ─────────────────────────────
    // 같은 좌표에 새 층 노드가 생겼으면 그 값으로 바꾸면 모델이 그대로다. 옮길 수 있는데도
    // 줄을 지우면 낙하 덱에서 *INITIAL_VELOCITY_NODE 가 사라져 모델이 가만히 선 채
    // Normal termination 한다 — LS-DYNA 는 아무 에러도 내지 않는다.
    //
    // 칸 폭은 매뉴얼 카드 표에서 그대로 왔다: 표가 1-8 칸이면 10 칸 폭, 1-10 칸이면 8 칸 폭이다.
    //   *BOUNDARY_SPC_NODE 46945- / *LOAD_NODE_POINT 207114- / *INITIAL_VELOCITY_NODE 192116-
    //   *CONSTRAINED_EXTRA_NODES 52799- / *SET_SEGMENT 235953- / *DATABASE_HISTORY_NODE 122112-
    //   *BOUNDARY_PRESCRIBED_MOTION 43405-43420  → 모두 1-8 칸 표 = 10 칸 폭
    //   *ELEMENT_MASS 159866-159930             → 1-10 칸 표 = 8 칸 폭
    // 칸 자리를 그대로 두고 값만 바꾸므로, 고정 칸으로 깨끗이 잘리지 않는 줄은 손대지 않는다.
    auto fixedFieldsW = [](const std::string& line, int fw) {
        std::vector<std::string> out;
        std::string body = line;
        size_t cm = body.find('$');
        if (cm != std::string::npos) body = body.substr(0, cm);
        while (!body.empty() && (body.back() == '\r' || body.back() == '\n')) body.pop_back();
        if (body.find(',') != std::string::npos) return out;     // 자유 형식은 칸 자리가 없다
        for (size_t i = 0; i < body.size(); i += (size_t)fw) {
            std::string f = body.substr(i, (size_t)fw);
            size_t a = f.find_first_not_of(" \t");
            if (a == std::string::npos) { out.push_back(std::string()); continue; }
            size_t b = f.find_last_not_of(" \t");
            f = f.substr(a, b - a + 1);
            if (f.find_first_of(" \t") != std::string::npos) { out.clear(); return out; }
            out.push_back(f);
        }
        return out;
    };
    auto fieldInt = [](const std::vector<std::string>& f, size_t i) {
        if (i >= f.size() || f[i].empty()) return -1;
        for (char c : f[i]) if (!std::isdigit(static_cast<unsigned char>(c))) return -1;
        try { return std::stoi(f[i]); } catch (...) { return -1; }
    };
    // 그 줄의 노드 칸에 든 죽은 값이 '전부' subst 에 있으면 값만 바꾸고 true.
    auto trySubst = [&](const std::string& kw, size_t li,
                        const std::vector<int>& fields, int fw) -> bool {
        if (subst.empty() || handled.count(li) || pidRefRewrites_.count(li)) return false;
        auto f = fixedFieldsW(effLine(li), fw);
        if (f.empty()) return false;
        bool anyDead = false;
        for (int q : fields) {
            int v = fieldInt(f, (size_t)q);
            if (!dead(v)) continue;
            anyDead = true;
            if (!subst.count(v)) return false;          // 하나라도 못 옮기면 통째로 다른 길로
        }
        if (!anyDead) return false;
        std::string out = effLine(li);
        int n = 0;
        for (int q : fields) {
            int v = fieldInt(f, (size_t)q);
            if (!dead(v)) continue;
            out = md_setField(out, q * fw, fw, subst.at(v));
            ++n;
        }
        pidRefRewrites_[li] = { out };
        movedValues += (size_t)n;
        record("moved", kw, li,
               "지운 노드 " + std::to_string(n) + " 개를 같은 자리에 생긴 새 층 노드로 바꿨습니다");
        return true;
    };

    const int deckFwAux = deckFieldWidth(rawLines_);   // 보 · 이산 · 안전띠 줄의 칸 폭(키워드 접미사가 덮어쓴다) — 블록마다 재지 않는다
    for (const auto& b : rsCollectBlocks(rawLines_)) {
        const std::string& kw = b.kw;

        // ── 1. *SET_NODE 계열 — 어느 블록이 목록이고 어느 칸이 절점인가는 정본(`noderefs::listCardOf`·`listCardFields`) ──
        if (rsStarts(kw, "*SET_NODE")) {
            const noderefs::ListCard lc = noderefs::listCardOf(kw);
            // `_GENERATE`(범위)만 아래가 따로 본다. `_ADD`·`_INTERSECT` 는 구성원이 **세트 ID** 다(234873-234875) — 예전에는
            // `_ADD` 만 건너뛰어, 교집합의 세트 ID 가 지운 절점과 번호가 같으면 그것을 빼 세트를 비웠다(2026-10-17 실측).
            if (lc == noderefs::ListCard::None && !rsHas(kw, "_GENERATE")) continue;
            size_t k = rsHas(kw, "_TITLE") ? 1u : 0u;
            int sid = 0;
            if (k < b.data.size()) sid = rsIntField(rsCardFields(rawLines_[b.data[k]]), 0);
            size_t first = k + 1;
            if (rsHas(kw, "_GENERATE")) {
                // 고칠 필요가 없다. 범위가 통째로 비면 그 세트를 쓰는 접촉·구속이 뜻을 잃으므로 알린다.
                // 범위를 훑지 않는다 — 실제 덱의 범위는 수백만이다. 지운 노드와 남은 노드를 각각 훑는다.
                bool anyLeft = false, anyDead = false;
                std::vector<std::pair<int,int>> ranges;
                for (size_t m = first; m < b.data.size(); ++m) {
                    auto f = rsCardFields(rawLines_[b.data[m]]);
                    for (size_t q = 0; q + 1 < f.size(); q += 2) {
                        int lo = rsIntField(f, q), hi = rsIntField(f, q + 1);
                        if (lo <= 0) continue;
                        if (hi < lo) hi = lo;
                        ranges.push_back({lo, hi});
                    }
                }
                auto inRange = [&](int v) {
                    for (const auto& r : ranges) if (v >= r.first && v <= r.second) return true;
                    return false;
                };
                for (int dn : deadNodes) if (inRange(dn)) { anyDead = true; break; }
                if (anyDead) {
                    for (const auto& [nid, nd] : baseMesh_.getNodes()) {
                        (void)nd;
                        if (removedNodeIds_.count(nid)) continue;
                        if (inRange(nid)) { anyLeft = true; break; }
                    }
                    if (!anyLeft)
                        for (const auto& an : addedNodes_) if (inRange(an.id)) { anyLeft = true; break; }
                }
                if (anyDead && !anyLeft)
                    emptiedSets.push_back(kw + " SID " + std::to_string(sid) +
                                          " (범위가 통째로 지워졌습니다)");
                continue;
            }
            if (lc == noderefs::ListCard::SetNodeGeneral) {
                // 칸 1 은 문자 OPTION 이고 E1..E7 의 뜻이 OPTION 마다 다르다 — NODE/DNODE 줄만 노드다.
                const std::vector<int>& F = noderefs::listCardFields(lc);
                for (size_t m = first; m < b.data.size(); ++m) {
                    size_t li = b.data[m];
                    std::string eff = effLine(li);
                    if (eff.empty()) continue;
                    auto f = rsCardFields(eff);
                    if (f.empty()) continue;
                    std::string opt = f[0];
                    for (auto& c : opt) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
                    if (opt != "NODE" && opt != "DNODE") continue;
                    if (trySubst(kw, li, F, cw)) continue;
                    bool any = false;
                    for (int q : F) if (dead(rsIntField(f, (size_t)q))) any = true;
                    if (!any) continue;
                    if (!rsCardFixed10(eff)) {
                        record("left", kw, li, "칸 경계가 없는 줄이라 값만 뺄 수 없습니다 — 직접 지우세요");
                        continue;
                    }
                    std::string out = eff;
                    for (int q : F)
                        if (dead(rsIntField(f, (size_t)q))) { out = md_setField(out, q * cw, cw, 0); ++removedValues; }
                    pidRefRewrites_[li] = { out };
                    record("moved", kw, li,
                           "세트 " + std::to_string(sid) + ": 지운 노드 칸을 0 으로 비웠습니다(OPTION=" + opt + ")");
                }
                continue;
            }
            if (lc == noderefs::ListCard::SetNodeColumn) {   // 노드당 한 줄 — 그 줄을 지운다
                const std::vector<int>& F = noderefs::listCardFields(lc);
                for (size_t m = first; m < b.data.size(); ++m) {
                    size_t li = b.data[m];
                    if (!dead(rsIntField(rsCardFields(effLine(li)), (size_t)F[0]))) continue;
                    if (trySubst(kw, li, F, cw)) continue;
                    ++removedValues;
                    dropLine("moved", kw, li,
                             "세트 " + std::to_string(sid) + ": 지운 노드 줄을 뺐습니다");
                }
                continue;
            }
            // <BLANK> / LIST / LIST_SMOOTH — 칸 1-8 전부 노드 ID 다(정본 표). 남은 것만 다시 채워 쓴다.
            std::vector<int> keep;
            size_t nDead = 0;
            bool anyMember = false;
            for (size_t m = first; m < b.data.size(); ++m) {
                auto f = rsCardFields(effLine(b.data[m]));
                for (int qi : noderefs::listCardFields(noderefs::ListCard::SetNodeList)) {
                    const size_t q = static_cast<size_t>(qi);
                    if (q >= f.size()) break;
                    int v = rsIntField(f, q);
                    if (v <= 0) continue;
                    anyMember = true;
                    if (deadNodes.count(v)) ++nDead;
                    else keep.push_back(v);
                }
            }
            if (nDead == 0 || !anyMember) continue;
            auto repl = rsFormatSetMembers(keep);
            if (repl.empty()) repl.push_back("");
            for (size_t m = first; m < b.data.size(); ++m) {
                size_t li = b.data[m];
                if (m == first) pidRefRewrites_[li] = repl;
                else pidRefRewrites_[li] = {};
            }
            removedValues += nDead;
            if (first < b.data.size())
                record("moved", kw, b.data[first],
                       "세트 " + std::to_string(sid) + ": 지운 노드 " + std::to_string(nDead) +
                       " 개를 세트에서 뺐습니다(남은 구성원 " + std::to_string(keep.size()) + " 개)");
            for (size_t m = first + 1; m < b.data.size(); ++m) handled.insert(b.data[m]);
            if (keep.empty())
                emptiedSets.push_back(kw + " SID " + std::to_string(sid) + " (구성원이 하나도 남지 않았습니다)");
            continue;
        }

        // ── 2. *SET_SEGMENT — 세그먼트 한 줄이 노드 4 개를 한 덩어리로 쓴다(칸은 정본 표) ───
        //   `_INTERSECT`·`_ADD`(세트 ID) · `_GENERAL`(옵션 줄)은 목록이 아니다 — 예전에는 `_INTERSECT` 를 빼지 않아 세트 ID 가
        //   지운 절점과 번호가 같으면 그 줄을 통째로 뺐다(2026-10-17 실측).
        if (noderefs::listCardOf(kw) == noderefs::ListCard::SetSegment) {
            const std::vector<int>& F = noderefs::listCardFields(noderefs::ListCard::SetSegment);
            size_t k = rsHas(kw, "_TITLE") ? 1u : 0u;
            int sid = 0;
            if (k < b.data.size()) sid = rsIntField(rsCardFields(rawLines_[b.data[k]]), 0);
            for (size_t m = k + 1; m < b.data.size(); ++m) {
                size_t li = b.data[m];
                auto f = rsCardFields(effLine(li));
                bool any = false;
                for (int q : F) if ((size_t)q < f.size() && dead(rsIntField(f, (size_t)q))) any = true;
                if (!any) continue;
                if (trySubst(kw, li, F, cw)) continue;
                ++removedValues;
                dropLine("warn", kw, li, "세그먼트 집합 " + std::to_string(sid) +
                                 ": 지운 노드를 쓰는 세그먼트 줄을 통째로 뺐습니다"
                                 "(한 줄이 노드 4 개를 한 덩어리로 써 칸 하나만 뺄 수 없습니다)"
                                 " — 이 세그먼트를 쓰던 접촉이 그만큼 줄어듭니다");
            }
            continue;
        }

        // ── 3. 칸 1 이 노드 ID 인 한 줄짜리 카드 — 표는 정본(`noderefs::oneFieldCards`)이다 ─────────────
        // 예전에는 여기 표의 사본이 있었다(2026-10-16 옮김). 안내 문구만 여기 둔다. 8칸 표 카드(`*ELEMENT_MASS`)는
        // 덱 정수 폭을 따른다 — 예전 사본은 8 로 못 박아 i10 덱에서 칸을 잘못 잘랐다.
        auto oneFieldWhat = [](const std::string& k) -> const char* {
            if (k == "*BOUNDARY_SPC_NODE") return "구속을 걸 노드가 사라졌습니다";
            if (k == "*LOAD_NODE_POINT") return "하중을 걸 노드가 사라졌습니다";
            if (k == "*INITIAL_VELOCITY_NODE") return "초기 속도를 줄 노드가 사라졌습니다";
            if (k == "*CONSTRAINED_EXTRA_NODES_NODE") return "강체에 더할 노드가 사라졌습니다";
            if (k == "*ELEMENT_MASS") return "집중질량을 붙일 노드가 사라졌습니다";
            // Card 1 칸 1 = TYPEID, NODE 옵션에서는 노드 ID 다(Vol_I 43405-43420).
            // 낙하 덱에 거의 항상 있는 카드라 '보고도 안 되는' 상태로 두면 안 된다.
            return "강제 변위를 줄 노드가 사라졌습니다";
        };
        const int deckIntFw = deckFieldWidth(rawLines_);
        struct OneFieldKw { const char* kw; int field; int fw; const char* what; };
        std::vector<OneFieldKw> kOneField;
        for (const auto& c : noderefs::oneFieldCards())
            kOneField.push_back({c.keyword, c.field, c.eightWide ? deckIntFw : 10, oneFieldWhat(c.keyword)});
        bool didOne = false;
        for (const auto& ok : kOneField) {
            // 정확히 같은 이름만 받는다 — `_SET` 은 세트 ID 고, `_ID`·`_BIRTH_DEATH` 는 카드가
            // 한 장 더 붙어 '줄 하나 = 카드 하나' 가 아니다. 그런 변형은 아래에서 보고만 한다.
            if (!rsStarts(kw, ok.kw)) continue;
            if (kw != ok.kw) {
                for (size_t m = 0; m < b.data.size(); ++m) {
                    auto f = rsCardFields(rawLines_[b.data[m]]);
                    bool any = false;
                    for (size_t q = 0; q < f.size(); ++q) if (dead(rsIntField(f, q))) any = true;
                    if (any)
                        record("manual", kw, b.data[m],
                               "지운 노드를 가리킵니다 — 이 변형은 카드 구성이 달라 자동으로 빼지 않았습니다");
                }
                didOne = true;
                break;
            }
            size_t first = 0;
            for (size_t m = first; m < b.data.size(); ++m) {
                size_t li = b.data[m];
                auto cf = rsCardFields(effLine(li));
                if (!dead(rsIntField(cf, (size_t)ok.field))) continue;
                // *BOUNDARY_PRESCRIBED_MOTION 은 |DOF| = 9,10,11 이거나 VAD = 4 면 Card 3 이
                // 더 붙어 '줄 하나 = 카드 하나' 가 아니다(Vol_I 43405-43420 Card Summary).
                if (kw == "*BOUNDARY_PRESCRIBED_MOTION_NODE") {
                    int dof = rsIntField(cf, 1), vad = rsIntField(cf, 2);
                    if ((dof >= 9 && dof <= 11) || vad == 4) {
                        record("manual", kw, li,
                               "강제 변위를 줄 노드가 사라졌습니다 — 이 카드는 뒤에 카드가 한 장 더"
                               " 붙어(|DOF|=9,10,11 또는 VAD=4) 줄만 뺄 수 없습니다");
                        continue;
                    }
                }
                if (trySubst(kw, li, {ok.field}, ok.fw)) continue;
                ++removedValues;
                dropLine("warn", kw, li, std::string(ok.what) +
                         " — 이 카드 줄을 뺐습니다(모델이 달라집니다)");
            }
            didOne = true;
            break;
        }
        if (didOne) continue;

        // ── 4. 칸 1-8 이 모두 노드 ID 인 목록 카드(정본 표) ───────────────────
        if (noderefs::listCardOf(kw) == noderefs::ListCard::HistoryNode) {
            // Card 1a 는 칸 1-8 이 전부 노드 ID 인 목록이다 — 남은 것만 다시 채워 쓴다.
            const std::vector<int>& F = noderefs::listCardFields(noderefs::ListCard::HistoryNode);
            for (size_t m = 0; m < b.data.size(); ++m)
                trySubst(kw, b.data[m], F, cw);
            std::vector<int> keep;
            size_t nDead = 0;
            for (size_t m = 0; m < b.data.size(); ++m) {
                auto f = rsCardFields(effLine(b.data[m]));
                for (int qi : F) {
                    const size_t q = static_cast<size_t>(qi);
                    if (q >= f.size()) break;
                    int v = rsIntField(f, q);
                    if (v <= 0) continue;
                    if (deadNodes.count(v)) ++nDead;
                    else keep.push_back(v);
                }
            }
            if (nDead == 0 || b.data.empty()) continue;
            auto repl = rsFormatSetMembers(keep);
            for (size_t m = 0; m < b.data.size(); ++m)
                pidRefRewrites_[b.data[m]] = (m < repl.size()) ? std::vector<std::string>{repl[m]}
                                                              : std::vector<std::string>{};
            removedValues += nDead;
            record("moved", kw, b.data[0],
                   "지운 노드 " + std::to_string(nDead) + " 개를 출력 요청에서 뺐습니다(남은 " +
                   std::to_string(keep.size()) + " 개)");
            for (size_t m = 1; m < b.data.size(); ++m) handled.insert(b.data[m]);
            continue;
        }

        // ── 5. 지울 수 없는 것 — 지우면 모델이 달라진다. 보고만 하고 strict 에서 rc=1 ──
        //   표는 정본(`noderefs::definitionNodeCards`) — CNRB 의 PNODE · 좌표계 절점. 옵션 없는 맨 키워드는 줄마다
        //   정의 하나라 모든 줄을 본다(정본과 같은 규칙 — 예전 사본은 첫 정의만 봐 뒤 정의의 PNODE 를 놓쳤다).
        //   옮길 수 있으면 그 줄의 죽은 칸을 **한 번에** 옮긴다(예전에는 칸마다 따로 시도해 둘째 칸부터 실패했다).
        for (const auto& dc : noderefs::definitionNodeCards()) {
            if (!rsStarts(kw, dc.keyword)) continue;
            const char* why = std::string(dc.keyword) == "*CONSTRAINED_NODAL_RIGID_BODY"
                ? "PNODE 가 사라졌습니다 — 강체의 기준 노드라 그냥 뺄 수 없습니다"
                : "좌표계를 정의하는 노드입니다 — 빼면 좌표계가 사라집니다";
            std::vector<size_t> defs;
            if (kw == dc.keyword) for (size_t m = 0; m < b.data.size(); ++m) defs.push_back(m);
            else defs.push_back(rsFirstCard(kw));
            for (size_t k : defs) {
                if (k >= b.data.size()) continue;
                const auto f = rsCardFields(rawLines_[b.data[k]]);
                bool anyDead = false;
                for (int field : dc.fields) if (dead(rsIntField(f, (size_t)field))) anyDead = true;
                if (!anyDead) continue;
                if (trySubst(kw, b.data[k], dc.fields, cw)) continue;   // 옮길 수 있으면 옮긴다
                record("manual", kw, b.data[k], why);
            }
        }
        // 노드 칸은 매뉴얼로 확정했지만 옵션(ID·LOCAL·FILTERED_FORCE)이 카드를 더 붙여
        // '줄 하나 = 카드 하나' 를 보장하지 못하는 카드 — 지우지 않고 manual 로 올린다.
        //   *CONSTRAINED_JOINT_TYPE : Card 1 칸 1-6 = N1..N6 (Vol_I 55496-)
        //   *CONSTRAINED_SPOTWELD   : Card 1 칸 1-2 = N1,N2 (Vol_I 65327-65410)
        {
            struct JointKw { const char* kw; int lastField; const char* why; };
            static const JointKw kJoint[] = {
                { "*CONSTRAINED_JOINT_", 5,
                  "조인트가 무는 노드가 사라졌습니다 — 줄을 빼면 조인트가 통째로 없어집니다" },
                { "*CONSTRAINED_SPOTWELD", 1,
                  "스폿용접이 무는 노드가 사라졌습니다 — 줄을 빼면 용접이 통째로 없어집니다" },
            };
            for (const auto& jk : kJoint) {
                if (!rsStarts(kw, jk.kw)) continue;
                for (size_t m = 0; m < b.data.size(); ++m) {
                    size_t li = b.data[m];
                    auto f = rsCardFields(effLine(li));
                    bool any = false;
                    for (int q = 0; q <= jk.lastField; ++q)
                        if (dead(rsIntField(f, (size_t)q))) any = true;
                    if (!any) continue;
                    std::vector<int> flds;
                    for (int q = 0; q <= jk.lastField; ++q) flds.push_back(q);
                    if (trySubst(kw, li, flds, cw)) continue;
                    record("manual", kw, li, jk.why);
                }
            }
        }
        // 보 · 이산 · 안전띠 — 칸 자리는 공용 판정기(`auxElementCard` · `auxCardReadings`)가 안다. Card 1 의 절점 칸만 본다
        // (안전띠 SLEN 이 E16 이라 N3 · N4 는 57-72열이다 — 예전엔 10칸으로 잘라 칸 2-7 을 봐서, 칸이 어긋나면 공백 토큰이
        // 우연히 맞고 맞아떨어지면 엉뚱한 칸이었으며 SBRID · 보의 릴리즈 칸을 절점으로 셌다 · 2026-11-07). 줄이 두 가지로 읽혀
        // 갈리면(정수 폭으로 쓴 안전띠 줄) **어느 읽기로든** 지운 절점을 물면 적는다 — 이 길은 줄을 지우지 않고 사람이 볼 항목만
        // 남긴다(사용자 결정 「둘 다 남긴다」). 옵션 카드의 절점(보 `_WARPAGE` 의 SN1 · SN2 · `_ELBOW` 의 MN)도 그 칸만 본다 — 예전엔
        // 칸 자리를 몰라 그 블록의 정수를 다 보아 EID · 릴리즈 칸이 지운 절점 번호와 같으면 거짓으로 적었다(셋째 묶음). 칸 자리를
        // 모르는 것(모르는 옵션 · `_ACCELEROMETER` 같은 별개 키워드)은 줄의 정수를 **전부** 본다 — 넘치게 센다(사람이 볼 줄이 늘 뿐
        // 지운 절점을 무는 줄을 놓치지 않는다).
        if (rsStarts(kw, "*ELEMENT_BEAM") || rsStarts(kw, "*ELEMENT_DISCRETE") ||
            rsStarts(kw, "*ELEMENT_SEATBELT")) {
            const AuxElementCard a = auxElementCard(rawLines_[b.kwLine]);
            const bool exact = a.supported && a.family != AuxFamily::NONE;
            const int afw = keywordFieldWidth(rawLines_[b.kwLine], deckFwAux);
            int cardLeft = 0;                    // 지금 카드의 남은 줄(빈 줄도 카드 안에서는 카드다)
            for (size_t li = b.kwLine + 1; li < rawLines_.size(); ++li) {
                const std::string& ln = rawLines_[li];
                const size_t g = ln.find_first_not_of(" \t");
                if (deckscan::isKeywordLine(ln)) break;   // 1열 규칙(리더와 같다)
                if (g != std::string::npos && ln[g] == '$') continue;
                if (g == std::string::npos && cardLeft == 0) continue;
                bool any = false;
                if (exact) {
                    const bool card1 = (cardLeft == 0);
                    if (card1) cardLeft = a.lines;
                    const int cardLine = a.lines - cardLeft;   // 카드 안 몇째 줄(0 = Card 1)
                    --cardLeft;
                    if (g == std::string::npos) continue;      // 빈 줄 — 절점 칸이 없다
                    if (!card1) {                              // 옵션 카드 — 절점 칸이 있는 줄만(WARPAGE 의 SN · ELBOW 의 MN)
                        for (int v : auxOptNodesOf(a, cardLine, ln, afw))
                            if (dead(v)) any = true;
                    } else {
                        const AuxCardReadings rd = auxCardReadings(a, ln, afw);
                        for (int v : auxNodesUnion(a, rd))
                            if (dead(v)) any = true;
                        // 칸으로 읽지 못한 줄(쓰는 칸에 빈칸) — 칸으로는 절점을 모른다. 줄의 정수 가운데 지운 절점 번호가 있으면 사람이 볼
                        // 줄로 올린다(지키는 쪽과 같은 넘치게 세기 · 2026-11-08)
                        if (!any && auxLineUnreadable(rd))
                            for (int v : auxLineInts(rd, ln)) if (dead(v)) any = true;
                    }
                } else {
                    if (g == std::string::npos) continue;
                    std::vector<int> v;
                    deckscan::harvestInts(ln, v);
                    for (int x : v) if (dead(x)) any = true;
                }
                if (any)
                    record("manual", kw, li,
                           "이 요소가 지운 노드를 뭅니다 — 요소를 지울지 노드를 살릴지는 사람이 정해야 합니다");
            }
        }
    }

    if (movedValues > 0) {
        std::ostringstream m;
        m << "  [정리] 지운 노드를 가리키던 자리 " << movedValues
          << " 건을 같은 자리에 생긴 새 층 노드로 바꿨습니다(모델은 그대로입니다).";
        infoMessages.push_back(m.str());
    }
    if (removedValues > 0 || removedLines > 0) {
        std::ostringstream m;
        m << "  [WARN] 옮길 곳이 없어 지운 노드를 가리키던 자리 " << removedValues
          << " 건을 치웠습니다(줄 삭제 " << removedLines
          << " 줄) — 하중·초기속도·질량·세그먼트가 그만큼 사라져 모델이 달라집니다."
             " 위 [NODE] 목록에서 어느 카드인지 확인하세요.";
        infoMessages.push_back(m.str());
    }
    for (const auto& es : emptiedSets)
        infoMessages.push_back("  [WARN] " + es +
                               " — 이 세트를 쓰는 접촉·구속이 아무 일도 하지 않게 됩니다."
                               " (*_GENERATE 범위는 매뉴얼상 미정의 ID 를 그냥 건너뛰므로 고치지 않았습니다"
                               " — Vol_I 234577-234581)");
}

void ModelAssembler::scanDeadReferences(const std::string& opName,
                                        const std::set<int>& deadPids,
                                        const std::set<int>& deadEids,
                                        const std::set<int>& deadNodes,
                                        const std::vector<int>& newPids,
                                        const std::set<size_t>& skip,
                                        std::vector<PidRefFinding> moved) {
    const RsCardWidth rsw(deckFieldWidth(rawLines_));   // LONG 덱이면 칸 20
    // 이관이 이미 적어 둔 것(moved/left)과 같은 목록에 담아 한 번에 보고한다
    std::vector<PidRefFinding> found = std::move(moved);
    if (deadPids.empty() && deadEids.empty() && deadNodes.empty()) {
        reportPidRefFindings(opName, found, deadPids, newPids);
        return;
    }

    const auto blocks = rsCollectBlocks(rawLines_);
    std::vector<bool> handled(blocks.size(), false);
    std::set<std::pair<int, std::string>> seen;   // (줄, 축) 중복 방지

    // 인클루드 안은 읽지 않았다. 거기에 이 PID·요소·노드를 가리키는 자리가 있어도 못 찾으므로
    // '0 건' 이 사실이라고 말할 수 없다 — 완결성의 착각을 만들지 않도록 한 줄로 못 박는다.
    {
        size_t inclFirst = 0;
        size_t inclCount = rsCountIncludes(rawLines_, inclFirst);
        if (inclCount > 0) {
            PidRefFinding f;
            f.axis = "ALL";
            f.keyword = "*INCLUDE";
            f.line = static_cast<int>(inclFirst) + 1;
            f.text = rawLines_[inclFirst];
            f.grade = "left";
            f.advice = "*INCLUDE " + std::to_string(inclCount) +
                       " 개를 읽지 않았습니다 — 그 안에 비운 PID·지운 요소·지운 노드를 가리키는"
                       " 자리가 있어도 찾지 못합니다. 인클루드를 풀어 한 덱으로 주거나 그 파일들을"
                       " 직접 확인하세요";
            found.push_back(f);
        }
    }

    auto add = [&](const std::string& axis, const std::string& kw, size_t li,
                   const char* grade, const std::string& advice) {
        if (skip.count(li)) return;      // 이관이 이미 고치거나 이유를 적은 줄이다
        int lineNo = static_cast<int>(li) + 1;
        if (!seen.insert({lineNo, axis}).second) return;
        PidRefFinding f;
        f.axis = axis;
        f.keyword = kw;
        f.line = lineNo;
        f.text = rawLines_[li];
        f.grade = grade;
        f.advice = advice;
        found.push_back(f);
    };
    auto isDead = [](const std::set<int>& s, int v) { return v > 0 && s.count(v) > 0; };

    // 1. *SET_PART* — 구성원 PID. 죽은 PID 를 담은 세트 번호도 모은다.
    std::set<int> deadPartSets;
    for (size_t bi = 0; bi < blocks.size(); ++bi) {
        const auto& b = blocks[bi];
        if (!rsStarts(b.kw, "*SET_PART")) continue;
        handled[bi] = true;
        if (rsHas(b.kw, "_GENERATE")) {          // 범위 표기 — 칸 뜻이 다르다
            for (size_t m = 0; m < b.data.size(); ++m) {
                auto f = rsCardFields(rawLines_[b.data[m]]);
                for (size_t q = 0; q < f.size(); ++q)
                    if (isDead(deadPids, rsIntField(f, q)))
                        add("PID", b.kw, b.data[m], "unknown", kAdviceUnknownField);
            }
            continue;
        }
        size_t k = rsHas(b.kw, "_TITLE") ? 1u : 0u;   // 제목 줄
        if (k >= b.data.size()) continue;
        int sid = rsIntField(rsCardFields(rawLines_[b.data[k]]), 0);
        bool column = rsHas(b.kw, "_COLUMN");
        for (size_t m = k + 1; m < b.data.size(); ++m) {
            auto f = rsCardFields(rawLines_[b.data[m]]);
            size_t n = column ? std::min<size_t>(1, f.size()) : f.size();
            for (size_t q = 0; q < n; ++q) {
                if (!isDead(deadPids, rsIntField(f, q))) continue;
                if (sid > 0) deadPartSets.insert(sid);
                add("PID", b.kw, b.data[m], "auto",
                    "세트 " + std::to_string(sid) + " 의 구성원입니다 — 소비자가 전부 체적 의미면 층 PID 전부로,"
                    " tied 접촉도 같은 세트를 쓰면 세트를 복제해 나눠야 합니다");
            }
        }
    }

    // 2. *CONTACT_* 카드 1 — SSID/MSID (STYP=3 직접, STYP=2 파트 집합). Card 1 자리는 contact 정본이 센다(`rsContactCard1`).
    const auto contactCard1 = rsContactCard1(rawLines_);
    for (size_t bi = 0; bi < blocks.size(); ++bi) {
        const auto& b = blocks[bi];
        if (!rsStarts(b.kw, "*CONTACT")) continue;
        handled[bi] = true;
        const auto at = contactCard1.find(b.kwLine);
        if (at == contactCard1.end()) continue;
        const size_t li = at->second;
        auto f = rsCardFields(rawLines_[li]);
        int ssid = rsIntField(f, 0), msid = rsIntField(f, 1);
        int sstyp = rsIntField(f, 2), mstyp = rsIntField(f, 3);
        bool tied = rsContactIsTied(b.kw);
        std::string how;
        if (sstyp == 3 && isDead(deadPids, ssid)) how = "slave part";
        else if (mstyp == 3 && isDead(deadPids, msid)) how = "master part";
        else if (sstyp == 2 && ssid > 0 && deadPartSets.count(ssid))
            how = "slave part set " + std::to_string(ssid);
        else if (mstyp == 2 && msid > 0 && deadPartSets.count(msid))
            how = "master part set " + std::to_string(msid);
        if (how.empty()) continue;
        add("PID", b.kw, li, "auto",
            how + " — " + (tied
                ? std::string("tied 계열입니다. 상대측 기하를 적층 축에 투영해 층이 유일할 때만 그 층으로 옮깁니다")
                : std::string("모든 층이 solid 면 전 층으로 폅니다")));
    }

    // 3. 스칼라 PID 칸 — 보고만 한다
    for (size_t bi = 0; bi < blocks.size(); ++bi) {
        const auto& b = blocks[bi];
        for (const auto& sk : kScalarPidKws) {
            if (!rsStarts(b.kw, sk.prefix)) continue;
            if (sk.notSet && rsHas(b.kw, "_SET")) continue;
            handled[bi] = true;
            size_t k = rsFirstCard(b.kw);
            if (k >= b.data.size()) break;
            auto f = rsCardFields(rawLines_[b.data[k]]);
            for (int q = 0; q < 2 && sk.fields[q] >= 0; ++q)
                if (isDead(deadPids, rsIntField(f, static_cast<size_t>(sk.fields[q]))))
                    add("PID", b.kw, b.data[k], "manual", sk.advice);
            break;
        }
    }

    // 4. *DATABASE_HISTORY_PART (목록형) / *ELEMENT_MASS
    for (size_t bi = 0; bi < blocks.size(); ++bi) {
        const auto& b = blocks[bi];
        bool histPart = rsStarts(b.kw, "*DATABASE_HISTORY_PART") && !rsHas(b.kw, "_SET");
        bool elemMass = rsStarts(b.kw, "*ELEMENT_MASS");
        if (!histPart && !elemMass) continue;
        handled[bi] = true;
        for (size_t m = 0; m < b.data.size(); ++m) {
            auto f = rsCardFields(rawLines_[b.data[m]]);
            for (size_t q = 0; q < f.size(); ++q) {
                int v = rsIntField(f, q);
                if (histPart && isDead(deadPids, v))
                    add("PID", b.kw, b.data[m], "manual",
                        "층 PID 를 목록에 더하거나 `_SET` 변형으로 바꾸세요");
                if (elemMass) {
                    if (isDead(deadPids, v)) add("PID", b.kw, b.data[m], "manual", kAdviceMass);
                    if (isDead(deadNodes, v)) add("NODE", b.kw, b.data[m], "manual", kAdviceMass);
                    if (isDead(deadEids, v))  add("EID", b.kw, b.data[m], "manual", kAdviceMass);
                }
            }
        }
    }

    // 5. 칸 자리를 확정하지 않은 키워드 — 존재만 알린다
    for (size_t bi = 0; bi < blocks.size(); ++bi) {
        const auto& b = blocks[bi];
        bool match = false;
        for (const char* p : kUnknownFieldKws) if (rsStarts(b.kw, p)) { match = true; break; }
        if (!match) continue;
        handled[bi] = true;
        for (size_t m = 0; m < b.data.size(); ++m) {
            auto f = rsCardFields(rawLines_[b.data[m]]);
            for (size_t q = 0; q < f.size(); ++q)
                if (isDead(deadPids, rsIntField(f, q)))
                    add("PID", b.kw, b.data[m], "unknown", kAdviceUnknownField);
        }
    }

    // 6. EID 축 — 지워진 요소를 가리키는 카드
    for (size_t bi = 0; bi < blocks.size(); ++bi) {
        const auto& b = blocks[bi];
        bool setElem = (rsStarts(b.kw, "*SET_SOLID") || rsStarts(b.kw, "*SET_SHELL") ||
                        rsStarts(b.kw, "*SET_BEAM")  || rsStarts(b.kw, "*SET_TSHELL")) &&
                       !rsHas(b.kw, "_GENERATE");
        bool initStress = rsStarts(b.kw, "*INITIAL_STRESS_SOLID") ||
                          rsStarts(b.kw, "*INITIAL_STRESS_SHELL") ||
                          rsStarts(b.kw, "*INITIAL_STRAIN_SOLID");
        // ⚠ `_SET` 변형은 값이 **세트 ID** 다(요소 번호가 아니다). 제외하지 않으면 세트 ID 를
        // EID 로 읽어, 그 번호와 같은 요소가 지워졌을 때 "지워진 요소" 오탐 + rc=1 이 난다
        // (재현함: `*DATABASE_HISTORY_SOLID_SET 1` + restack → 오탐 2건).
        // 바로 위 PID 축의 histPart 에는 같은 제외가 이미 있다(:2898) — 그쪽 규약을 맞춘다.
        bool histElem = (rsStarts(b.kw, "*DATABASE_HISTORY_SOLID") ||
                         rsStarts(b.kw, "*DATABASE_HISTORY_SHELL") ||
                         rsStarts(b.kw, "*DATABASE_HISTORY_BEAM")) &&
                        !rsHas(b.kw, "_SET");
        if (!setElem && !initStress && !histElem) continue;
        handled[bi] = true;
        size_t start = 0;
        if (setElem) {                                    // 제목 + SID 줄을 건너뛴다
            start = rsHas(b.kw, "_TITLE") ? 1u : 0u;
            ++start;
        }
        for (size_t m = start; m < b.data.size(); ++m) {
            auto f = rsCardFields(rawLines_[b.data[m]]);
            // 초기응력은 EID 가 칸 0 뿐이다 — 나머지 칸은 응력 값이라 훑으면 오탐이 된다
            size_t n = initStress ? std::min<size_t>(1, f.size()) : f.size();
            for (size_t q = 0; q < n; ++q)
                if (isDead(deadEids, rsIntField(f, q)))
                    add("EID", b.kw, b.data[m], "manual",
                        setElem ? "지워진 요소입니다 — 새 층 요소로 세트를 다시 만드세요"
                                : "지워진 요소입니다 — 새 층 요소 번호로 다시 매핑하세요");
        }
    }

    // 7. 노드 축 — restack 이 지운 중간면 노드를 가리키는 카드
    std::set<int> deadNodeSets;
    for (size_t bi = 0; bi < blocks.size(); ++bi) {
        const auto& b = blocks[bi];
        // 어느 블록이 목록이고 어느 칸이 절점인가는 정본(`noderefs::listCardOf`·`listCardFields`)이다. `_ADD`·`_INTERSECT` 는
        // 구성원이 세트 ID 고(Vol_I 234873-234875), `_GENERAL` 은 칸 1 이 문자 OPTION 이며 E1..E7 의 뜻이 OPTION 마다
        // 다르다(234701-234779) — 노드로 훑으면 오탐이다. 예전 사본은 `_INTERSECT` 를 빼지 않아 교집합의 세트 ID 를
        // 「지운 중간면 노드」로 보고했다(2026-10-17 실측).
        const noderefs::ListCard lc = noderefs::listCardOf(b.kw);
        bool setNode = lc == noderefs::ListCard::SetNodeList || lc == noderefs::ListCard::SetNodeColumn;
        bool setSeg  = lc == noderefs::ListCard::SetSegment;
        bool spc     = rsStarts(b.kw, "*BOUNDARY_SPC_NODE");
        if (!setNode && !setSeg && !spc) continue;
        handled[bi] = true;
        size_t start = 0;
        int sid = 0;
        if (setNode || setSeg) {
            start = rsHas(b.kw, "_TITLE") ? 1u : 0u;
            if (start < b.data.size()) sid = rsIntField(rsCardFields(rawLines_[b.data[start]]), 0);
            ++start;
        }
        static const std::vector<int> kSpcField = {0};                // *BOUNDARY_SPC_NODE 칸 1 = NID
        const std::vector<int>& F = spc ? kSpcField : noderefs::listCardFields(lc);
        for (size_t m = start; m < b.data.size(); ++m) {
            auto f = rsCardFields(rawLines_[b.data[m]]);
            for (int qi : F) {
                const size_t q = static_cast<size_t>(qi);
                if (q >= f.size()) break;
                if (!isDead(deadNodes, rsIntField(f, q))) continue;
                if (setNode && sid > 0) deadNodeSets.insert(sid);
                add("NODE", b.kw, b.data[m], "manual",
                    "restack 이 지운 중간면 노드입니다 — 새 층 노드로 다시 지정하세요");
            }
        }
    }

    // 7b. 지워진 노드가 든 노드 집합을 쓰는 강체 — NSID 는 카드 1 의 칸 2 다
    if (!deadNodeSets.empty()) {
        for (size_t bi = 0; bi < blocks.size(); ++bi) {
            const auto& b = blocks[bi];
            if (!rsStarts(b.kw, "*CONSTRAINED_NODAL_RIGID_BODY")) continue;
            handled[bi] = true;
            size_t k = rsFirstCard(b.kw);
            if (k >= b.data.size()) continue;
            int nsid = rsIntField(rsCardFields(rawLines_[b.data[k]]), 2);
            if (nsid > 0 && deadNodeSets.count(nsid))
                add("NODE", b.kw, b.data[k], "manual",
                    "노드 집합 " + std::to_string(nsid) + " 에 지워진 노드가 있습니다 — 그 세트를 먼저 고치세요");
        }
    }

    // 8. '모르는 자리' — 화이트리스트 밖에서 죽은 PID 값이 나오는 줄.
    //    EID·노드 축까지 여기서 훑으면 *NODE·*ELEMENT 칸과 우연히 같은 값이 쏟아져
    //    경고가 쓸모없어진다. 그래서 여기서는 죽은 PID 만 본다(파트 하나당 한 개뿐이다).
    for (size_t bi = 0; bi < blocks.size(); ++bi) {
        if (handled[bi]) continue;
        const auto& b = blocks[bi];
        bool skip = false;
        for (const char* p : kMaybeSkipKws) if (rsStarts(b.kw, p)) { skip = true; break; }
        if (skip) continue;
        for (size_t m = 0; m < b.data.size(); ++m) {
            auto f = rsCardFields(rawLines_[b.data[m]]);
            for (size_t q = 0; q < f.size(); ++q)
                if (isDead(deadPids, rsIntField(f, q)))
                    add("PID", b.kw, b.data[m], "maybe", kAdviceOutside);
        }
    }

    reportPidRefFindings(opName, found, deadPids, newPids);
}

// 찾은 것을 pidRefFindings_ 에 담고 콘솔에 요약한다.
void ModelAssembler::reportPidRefFindings(const std::string& opName,
                                          std::vector<PidRefFinding>& found,
                                          const std::set<int>& deadPids,
                                          const std::vector<int>& newPids) {
    if (found.empty()) return;
    std::sort(found.begin(), found.end(),
              [](const PidRefFinding& a, const PidRefFinding& b) { return a.line < b.line; });
    pidRefFindings_.insert(pidRefFindings_.end(), found.begin(), found.end());

    // 콘솔 — 상위 20 건만 내고 나머지는 개수로 접는다
    std::ostringstream head;
    head << "  [WARN] " << opName << ": ";
    if (!deadPids.empty()) {
        head << "PID ";
        bool first = true;
        for (int dp : deadPids) { head << (first ? "" : ",") << dp; first = false; }
        head << " 가 빈 파트가 됐습니다 — ";
    }
    size_t movedCount = 0;
    for (const auto& f : found) if (f.grade == "moved") ++movedCount;
    head << "지워진 PID·요소·노드를 가리키던 자리 " << found.size() << " 건 — 옮긴 것 "
         << movedCount << " 건, 못 옮긴 것 " << (found.size() - movedCount) << " 건";
    if (!newPids.empty()) {
        head << " (새 층 PID: ";
        for (size_t r = 0; r < newPids.size(); ++r) head << (r ? "," : "") << newPids[r];
        head << ")";
    }
    infoMessages.push_back(head.str());

    const size_t kShow = 20;
    size_t maybeCount = 0;
    for (const auto& f : found) if (f.grade == "maybe") ++maybeCount;
    for (size_t r = 0; r < found.size() && r < kShow; ++r) {
        const auto& f = found[r];
        std::ostringstream ln;
        ln << "    [" << f.axis << "] line " << f.line << " " << f.keyword
           << " (" << f.grade << "): " << f.advice;
        infoMessages.push_back(ln.str());
        infoMessages.push_back("        | " + f.text);
    }
    if (found.size() > kShow) {
        infoMessages.push_back("    ... 그 밖 " + std::to_string(found.size() - kShow) +
                               (strictNoWrite_ && pidRefPolicy_ != "warn"
                                    ? " 건은 아래 콘솔의 $ KOOREMAPPER-PIDREF 줄에 있습니다"
                                    : " 건은 출력 덱 머리의 $ KOOREMAPPER-PIDREF 블록에 있습니다"));
    }
    if (maybeCount > 0) {
        infoMessages.push_back("    (그 중 모르는 자리 " + std::to_string(maybeCount) +
                               " 줄 — 화이트리스트 밖이라 칸 뜻을 확인하지 않았습니다."
                               " 값이 우연히 같기만 해도 걸리므로 rc 는 올리지 않습니다)");
    }
    if (movedCount + maybeCount < found.size()) {
        if (pidRefPolicy_ == "warn") {
            // 로그만 읽는 사람이 rc 를 잘못 읽지 않게 한다 — 예전엔 warn 으로 돌려도 'rc=1' 이라고 찍었다
            infoMessages.push_back("    못 옮긴 자리가 남았지만 pid_refs: warn 이라 rc=0 으로 끝냅니다(덱은 씁니다).");
        } else if (strictNoWrite_) {
            infoMessages.push_back("    못 옮긴 자리가 남아 rc=1 로 끝냅니다 — --strict-no-write 라 덱 · dynain · IGA 를 쓰지 않습니다"
                                   "(목록은 콘솔의 $ KOOREMAPPER-PIDREF 줄).");
        } else {
            infoMessages.push_back("    못 옮긴 자리가 남아 rc=1 로 끝냅니다(덱은 씁니다)."
                                   " pid_refs: warn 을 주면 같은 보고를 하고 rc=0 으로 끝냅니다.");
        }
    } else {
        infoMessages.push_back("    옮기지 못한 자리가 없습니다 — rc=0 으로 끝냅니다.");
    }
}


bool ModelAssembler::applyRestack(const RestackOperation& op, double E, double nu) {
    // 대상이 인클루드 안에만 있으면 멈춘다 — 주 덱만 고쳐 아무것도 안 바뀐 덱을 내지 않는다(`targetsReachable` · 2026-10-17)
    if (!targetsReachable({op.targetPid}, "restack")) return false;
    if (variantTargetsRefused({op.targetPid}, "restack")) return false;   // D17
    // 0-. pid_refs 는 strict|warn 둘뿐이다 — 오타를 조용히 strict 로 떨어뜨리면
    //     'warn 을 줬는데 rc=1' 이 되어 사용자가 이유를 못 찾는다.
    if (!op.pidRefs.empty()) {
        if (op.pidRefs != "strict" && op.pidRefs != "warn") {
            errorMessage_ = "restack: invalid pid_refs '" + op.pidRefs + "' (must be one of strict, warn)";
            return false;
        }
        pidRefPolicy_ = op.pidRefs;
    }

    // 0a. 강체 파트는 층을 나눌 수 없다. *MAT_RIGID(020) 파트는 요소가 아니라 한 덩어리로 움직이고,
    //     *PART_INERTIA 는 질량·관성을 카드에 직접 박아 둔 파트다. 지금까지는 경고 한 줄 없이
    //     변형체 여러 층이 되어 강체 구속도 박아 둔 질량도 통째로 사라진 덱이 나갔다.
    {
        auto pit = baseMesh_.parts.find(op.targetPid);
        int targetMid = (pit != baseMesh_.parts.end()) ? pit->second.materialId : 0;
        if (targetMid > 0) {
            std::set<int> rigidMids = rsCollectRigidMids(rawLines_);
            if (rigidMids.count(targetMid)) {
                errorMessage_ = "restack: PID " + std::to_string(op.targetPid) +
                    " 는 *MAT_RIGID(MID " + std::to_string(targetMid) + ") 강체 파트입니다 —"
                    " 층을 나누면 강체 구속이 사라지고 변형체 여러 층이 됩니다."
                    " 강체를 유지하려면 restack 대신 두께를 직접 바꾸세요"
                    " / cannot restack a rigid part";
                return false;
            }
        }
        if (rsHasPartInertia(rawLines_, op.targetPid)) {
            errorMessage_ = "restack: PID " + std::to_string(op.targetPid) +
                " 에는 *PART_INERTIA 가 걸려 있습니다 — 그 카드의 질량·관성은 새 층으로 나눌 수 없습니다."
                " 층을 나누려면 *PART_INERTIA 를 먼저 푸세요"
                " / cannot restack a *PART_INERTIA part";
            return false;
        }
    }

    // 0. element_type 은 세 값뿐이다 — 그 밖의 값(hex·오타)이 조용히 solid 로 떨어지던 것을 막는다(D1).
    //    층(layer)의 element_type 은 비워 두면 op 값을 물려받으므로 빈 값만 예외로 둔다.
    {
        auto validEtype = [](const std::string& t) {
            return t == "solid" || t == "tshell" || t == "shell";
        };
        if (!validEtype(op.elementType)) {
            errorMessage_ = "restack: unsupported element_type '" + op.elementType +
                            "' (allowed: solid, tshell, shell)";
            return false;
        }
        for (size_t li = 0; li < op.layers.size(); ++li) {
            const std::string& lt = op.layers[li].elementType;
            if (!lt.empty() && !validEtype(lt)) {
                errorMessage_ = "restack: layers[" + std::to_string(li) +
                                "]: unsupported element_type '" + lt +
                                "' (allowed: solid, tshell, shell)";
                return false;
            }
        }
    }

    // 0b. 제목 줄이 빠진 *MAT_…_TITLE 블록에 제목 줄을 채운다.
    //     경고만 하고 원문을 그대로 내보내면 *PART 의 mid 칸만 고쳐지고 *MAT 블록은 여전히 한 줄씩
    //     밀려 읽혀 그 재질이 등록되지 않는다(LS-DYNA 도, 이 저장소의 리더도 그렇다).
    //     제목만 있고 데이터 줄이 없는 카드는 채우지 말고 거절한다 — 그 라벨을 MID 로 덮어쓰면
    //     사용자가 쓴 제목이 조용히 사라진다.
    std::vector<std::string> layerCards(op.layers.size());
    for (size_t li = 0; li < op.layers.size(); ++li) {
        layerCards[li] = op.layers[li].materialCard;
        if (layerCards[li].empty()) continue;
        std::string fillTitle = op.layers[li].title.empty()
            ? ("Restack Layer " + std::to_string(li + 1))
            : op.layers[li].title;
        auto fix = matCardFillMissingTitles(layerCards[li], fillTitle);
        if (fix.noDataLine) {
            if (!fix.hasMatKeyword) {
                // '|-'·'|2' 같은 블록 표기가 값으로 들어온 경우가 여기 걸린다 — 무엇을 카드로 읽었는지 보여 준다
                std::string firstLine = layerCards[li].substr(0, layerCards[li].find('\n'));
                errorMessage_ = "restack: layer " + std::to_string(li + 1) +
                    " material_card has no *MAT keyword line (read as: '" + firstLine + "')";
            } else {
                errorMessage_ = "restack: layer " + std::to_string(li + 1) +
                    " material_card has a *MAT keyword but no data line"
                    " - add the material data line (a keyword-only card has no MID field)";
            }
            return false;
        }
        if (fix.titleOnly) {
            errorMessage_ = "restack: layer " + std::to_string(li + 1) +
                " material_card has only a title line ('" + fix.offendingLine +
                "') and no data line - add the material data line";
            return false;
        }
        layerCards[li] = fix.card;
        if (fix.filled) {
            infoMessages.push_back("  [WARN] Restack layer " + std::to_string(li + 1) +
                ": *MAT_..._TITLE card had no title line -> filled it with '" + fillTitle +
                "' (the line after *MAT_..._TITLE is read as the title, so the data line was being eaten)");
        }
    }

    // 0c. 층 재질 카드도 offset·CZM 과 같은 검증을 거친다 — 예전엔 restack 만 빠져
    //     깨진 카드가 검사 없이 그대로 덱으로 나갔다. 다만 이 검증기는 자문용이다 —
    //     칸 수·값 범위 지적은 [WARN] 로만 내린다. *MAT_ELASTIC_FLUID(E·PR 칸이 0 인 게 정상),
    //     PR 생략(LS-DYNA 기본값), PR=0 처럼 합법인 카드까지 rc=1 로 막으면
    //     사용자가 임의의 물성 카드를 넣는 restack 이 아예 못 쓰인다.
    //     구조가 깨진 경우('*MAT 키워드 없음'·'데이터 줄 없음')만 rc=1 로 남긴다.
    {
        MaterialCardValidator validator;
        auto isStructural = [](const std::string& e) {
            return e.find("No valid *MAT_ keyword found") != std::string::npos ||
                   e.find("No data line found") != std::string::npos ||
                   e.find("Material card is empty") != std::string::npos ||
                   e.find("Material card has no content") != std::string::npos;
        };
        for (size_t li = 0; li < op.layers.size(); ++li) {
            if (layerCards[li].empty()) continue;
            auto result = validator.validate(layerCards[li]);
            std::vector<std::string> hard;
            std::vector<std::string> soft = result.warnings;
            for (const auto& e : result.errors) (isStructural(e) ? hard : soft).push_back(e);
            for (const auto& w : soft) {
                // '검증기가 모르는 종류' 는 카드가 아니라 검증기 사정이라 사용자가 할 일이 없다.
                // 층이 열 개가 넘는 적층에서는 이 한 줄이 진짜 경고를 덮는다.
                if (w.rfind("Unknown material type", 0) == 0) continue;
                infoMessages.push_back("  [WARN] Restack layer " + std::to_string(li + 1) +
                                       " material_card: " + w);
            }
            if (!hard.empty()) {
                std::string msg = "restack: layer " + std::to_string(li + 1) +
                                  " material_card validation failed:";
                for (const auto& e : hard) msg += "\n  - " + e;
                errorMessage_ = msg;
                return false;
            }
        }
    }

    // 1. Collect target part elements
    std::vector<const Element*> partElems;
    for (const auto& [eid, elem] : baseMesh_.getElements()) {
        if (elem.partId == op.targetPid && removedElementIds_.count(eid) == 0) {
            partElems.push_back(&elem);
        }
    }

    // 1b. 덱의 요소 카드 수와 리더가 읽은 수를 대조한다 — 현장이 쓴 검증 방법 그대로다.
    //     리더는 8 절점 모서리만 담는다. 그래서 20 절점(H20·T20·T15·P21…) 요소, *ELEMENT_SOLID_ORTHO,
    //     *ELEMENT_SHELL_THICKNESS, COMPOSITE 계열은 읽지 못한다. 그런 파트를 restack 하면
    //     '요소 0 개' 나 '일부만' 으로 조용히 흘러가 틀린 덱이 나간다 — 조용히 넘기지 않고 rc=1 이다.
    {
        // 고차 정식 파트(ELFORM 16·17 의 10절점 사면체, 23-29, H20 같은 키워드 옵션)는 받지 않는다.
        // 리더는 요소마다 8 절점 모서리만 담으므로 새 층을 만들면 중간 절점이 사라지고,
        // 물려받은 *SECTION_SOLID ELFORM 은 그대로 23 이라 '20 절점이라고 적힌 8 절점 덱' 이 나간다.
        {
            auto hn = ecBuildPidNodes(rawLines_);
            auto hit = hn.find(op.targetPid);
            // 문턱이 **8** 이다 — 사유("요소마다 8 절점만 담는다")가 10절점 사면체에도 그대로
            // 적용된다. 10 으로 두면 TET10 파트가 여기를 지나 뒤에서 '유효한 압출이 아니다' 라는
            // 엉뚱한 까닭으로 거절된다(실측).
            if (hit != hn.end() && hit->second > 8) {
                errorMessage_ = "restack: PID " + std::to_string(op.targetPid) + " 는 " +
                                std::to_string(hit->second) +
                                " 절점 고차 요소 파트입니다(*SECTION_SOLID ELFORM) — 이 도구는 요소마다"
                                " 8 절점 모서리만 담아 중간 절점을 다시 만들 수 없습니다."
                                " 조용히 틀린 덱을 내는 대신 여기서 멈춥니다"
                                " / cannot restack a higher-order solid part";
                return false;
            }
        }
        const ElemCardIndex ix = ecBuildIndex(rawLines_);
        long long inDeck = 0;
        for (size_t c = 0; c < rawLines_.size(); ++c) {
            if (ix.owner[c] != static_cast<int>(c)) continue;
            if (ix.pidOf[c] != op.targetPid) continue;
            if (ix.eidOf[c] > 0 && removedElementIds_.count(ix.eidOf[c])) continue;
            ++inDeck;
        }
        // 줄 수를 확정하지 못한 섹션(COMPOSITE 를 다른 옵션과 쌓은 꼴 등 — 쌓지 않은 COMPOSITE 는 2026-12-04 · D17 부터 층 카드 규칙으로
        // 센다)은 색인이 세지 않는다 — 그 안에 대상 파트가
        // 들어 있으면 위 수가 0 이어도 '없다' 가 아니다. 그래서 그런 섹션이 있으면 먼저 알린다.
        if (!ix.opaqueKws.empty() && inDeck != static_cast<long long>(partElems.size())) {
            std::set<std::string> u(ix.opaqueKws.begin(), ix.opaqueKws.end());
            std::string kws;
            for (const auto& k : u) { if (!kws.empty()) kws += ", "; kws += k; }
            errorMessage_ = "restack: 카드 줄 수를 확정할 수 없는 요소 섹션이 있습니다(" + kws + ") — " +
                            ix.opaqueReason +
                            " / element section with an undeterminable card length";
            return false;
        }
        if (inDeck != static_cast<long long>(partElems.size())) {
            errorMessage_ = "restack: PID " + std::to_string(op.targetPid) + " 의 요소 카드가 덱에는 " +
                            std::to_string(inDeck) + " 개인데 " + std::to_string(partElems.size()) +
                            " 개만 읽혔습니다 — 같은 번호의 요소가 다른 족 블록에도 있거나(솔리드 1 · 셸 1 처럼 — 이 도구는"
                            " 요소를 한 표로 읽어 앞 정의를 잃는다 · info 가 겹친 블록을 짚는다) 칸이 어긋난 카드가 있습니다"
                            " — 조용히 틀린 덱을 내는 대신 여기서 멈춥니다 / element card count mismatch; refusing to restack";
            return false;
        }
    }

    if (partElems.empty()) {
        errorMessage_ = "Part " + std::to_string(op.targetPid) + " not found for restack";
        return false;
    }

    // 2. Detect extrusion direction
    // +x/-x 같은 부호 표기도 같은 축으로 받는다(예전엔 조용히 자동 탐지로 떨어져 다른 축을 썼다).
    // 층은 언제나 축 최소 좌표 쪽부터 쌓으므로 부호는 축 선택에만 쓰고 적층 순서는 바꾸지 않는다.
    int axis = -1;
    {
        std::string dirAxis = op.direction;
        if (!dirAxis.empty() && (dirAxis.front() == '+' || dirAxis.front() == '-'))
            dirAxis = dirAxis.substr(1);
        if (dirAxis == "x") axis = 0;
        else if (dirAxis == "y") axis = 1;
        else if (dirAxis == "z") axis = 2;
        else axis = detectExtrusionAxis(partElems);
    }

    if (axis < 0) {
        errorMessage_ = "Part " + std::to_string(op.targetPid) +
            ": not an extruded mesh (could not detect extrusion axis)";
        return false;
    }

    std::string axisName = (axis == 0) ? "X" : (axis == 1) ? "Y" : "Z";

    // 3. Collect all nodes of this part
    std::set<int> partNodeIds;
    for (const auto* elem : partElems) {
        for (int n = 0; n < 8; n++) {
            partNodeIds.insert(elem->nodeIds[n]);
        }
    }

    // 4. Build node columns
    // Group nodes by their 2D projection perpendicular to extrusion axis
    struct Column {
        std::vector<std::pair<double, int>> coordAndId; // (axis_coord, nodeId) sorted
    };

    // tolerance for 2D grouping
    double axisMin = std::numeric_limits<double>::max();
    double axisMax = std::numeric_limits<double>::lowest();
    for (int nid : partNodeIds) {
        const auto* node = baseMesh_.getNode(nid);
        if (!node) continue;
        double c = getAxisCoord(node->position, axis);
        if (c < axisMin) axisMin = c;
        if (c > axisMax) axisMax = c;
    }
    double originalThickness = axisMax - axisMin;
    if (originalThickness < 1e-12) {
        errorMessage_ = "Part " + std::to_string(op.targetPid) + ": zero thickness along " + axisName;
        return false;
    }

    // Get perpendicular coordinates for grouping
    int perpAxis1 = (axis + 1) % 3;
    int perpAxis2 = (axis + 2) % 3;

    // Group nodes into columns by perpendicular coords
    struct NodeInfo {
        int id;
        double perpCoord1, perpCoord2, axisCoord;
    };
    std::vector<NodeInfo> nodeInfos;
    for (int nid : partNodeIds) {
        const auto* node = baseMesh_.getNode(nid);
        if (!node) continue;
        NodeInfo ni;
        ni.id = nid;
        ni.perpCoord1 = getAxisCoord(node->position, perpAxis1);
        ni.perpCoord2 = getAxisCoord(node->position, perpAxis2);
        ni.axisCoord = getAxisCoord(node->position, axis);
        nodeInfos.push_back(ni);
    }

    double perpTol = originalThickness * 0.001;

    std::vector<Column> columns;
    std::map<int, int> nodeToColumn; // nodeId → column index
    std::map<int, int> nodeToPlane;  // nodeId → plane index within column

    // Use sorted-map lookup keyed by quantized perp coords: O(N log N) vs O(N²)
    std::map<std::pair<long long, long long>, int> columnLookup;
    for (auto& ni : nodeInfos) {
        long long k1 = static_cast<long long>(std::round(ni.perpCoord1 / perpTol));
        long long k2 = static_cast<long long>(std::round(ni.perpCoord2 / perpTol));
        auto key = std::make_pair(k1, k2);
        auto it = columnLookup.find(key);
        int foundCol;
        if (it != columnLookup.end()) {
            foundCol = it->second;
        } else {
            foundCol = static_cast<int>(columns.size());
            columns.push_back(Column());
            columnLookup[key] = foundCol;
        }
        columns[foundCol].coordAndId.push_back({ni.axisCoord, ni.id});
        nodeToColumn[ni.id] = foundCol;
    }

    // Sort each column by axis coordinate and assign plane indices
    for (auto& col : columns) {
        std::sort(col.coordAndId.begin(), col.coordAndId.end());
        for (int p = 0; p < static_cast<int>(col.coordAndId.size()); p++) {
            nodeToPlane[col.coordAndId[p].second] = p;
        }
    }

    // 5. Verify: all columns have same node count
    int nodesPerColumn = static_cast<int>(columns[0].coordAndId.size());
    for (const auto& col : columns) {
        if (static_cast<int>(col.coordAndId.size()) != nodesPerColumn) {
            errorMessage_ = "Part " + std::to_string(op.targetPid) +
                ": non-uniform column heights - not a valid extrusion";
            return false;
        }
    }
    int oldLayerCount = nodesPerColumn - 1;

    // 6. Extract footprint from bottom layer
    // Each footprint entry: 4 column indices in correct HEX8 winding order
    struct FootprintQuad {
        std::array<int, 4> colIdx; // column indices for bottom face, in order
    };
    std::vector<FootprintQuad> footprint;

    for (const auto* elem : partElems) {
        // Only process elements in the bottom layer (all bottom-face nodes at plane 0)
        int bottomCount = 0;
        for (int n = 0; n < 8; n++) {
            int plane = nodeToPlane[elem->nodeIds[n]];
            if (plane == 0) bottomCount++;
        }
        if (bottomCount != 4) continue; // Not in bottom layer

        // Identify bottom face nodes (plane 0) and top face nodes (plane 1)
        // Preserve the ordering: bottom = local 0,1,2,3 or whatever maps to plane 0
        std::array<int, 4> bottomNodes, topNodes;
        int bIdx = 0, tIdx = 0;
        std::array<int, 4> bottomLocalPos, topLocalPos;

        for (int n = 0; n < 8; n++) {
            int plane = nodeToPlane[elem->nodeIds[n]];
            if (plane == 0) {
                bottomLocalPos[bIdx] = n;
                bottomNodes[bIdx] = elem->nodeIds[n];
                bIdx++;
            } else {
                topLocalPos[tIdx] = n;
                topNodes[tIdx] = elem->nodeIds[n];
                tIdx++;
            }
        }

        // Map to column indices and verify column pairing
        FootprintQuad fq;
        for (int b = 0; b < 4; b++) {
            fq.colIdx[b] = nodeToColumn[bottomNodes[b]];
        }
        footprint.push_back(fq);
    }

    if (footprint.empty()) {
        errorMessage_ = "Part " + std::to_string(op.targetPid) + ": could not extract footprint";
        return false;
    }

    // 7. Prepare new layers
    int newLayerCount = static_cast<int>(op.layers.size());
    double sumThickness = 0;
    for (const auto& layer : op.layers) sumThickness += layer.thickness;

    // Resolve numElements per layer (element_size auto or explicit num_elements)
    std::vector<int> numElemsPerLayer(newLayerCount, 1);
    for (int i = 0; i < newLayerCount; i++) {
        int n = op.layers[i].numElements;
        if (n > 0) {
            numElemsPerLayer[i] = n;
        } else if (op.elementSize > 0.0) {
            numElemsPerLayer[i] = std::max(1, static_cast<int>(std::round(op.layers[i].thickness / op.elementSize)));
        }
    }
    int totalElements = 0;
    for (int n : numElemsPerLayer) totalElements += n;

    // Build MID placeholder → actual ID mapping
    // 공유 키는 자리표시+카드 본문 — 같은 MID001 이라도 물성이 다르면 MID 를 따로 준다
    // (예전엔 자리표시만 보고 묶어 뒤 층 재질 카드가 조용히 사라졌다). 카드까지 같으면 예전처럼 공유한다.
    std::map<std::pair<std::string, std::string>, int> midMapping;             // (자리표시, 카드) → MID
    std::vector<std::map<std::string, int>> layerMidMapping(op.layers.size()); // 층별 자리표시 → MID
    std::map<std::string, std::string> firstCardOfPlaceholder;

    // 카드의 MID 칸에 숫자를 직접 적었으면 그 번호를 그대로 쓴다(사용자가 의도한 MID).
    // 그래서 (1) 모델이 이미 쓰는 번호와 (2) 어느 층이든 카드에 적어 둔 숫자 MID 를 먼저 모아 두고,
    // 자리표시(MIDnnn)·라벨 카드에는 그 둘을 피해서 새 번호를 준다.
    std::set<int> usedMids = matCollectUsedMids(rawLines_);
    for (const auto& [mid, mat] : baseMesh_.materials) {
        (void)mat;
        if (mid > 0) usedMids.insert(mid);
    }
    std::set<int> reservedMids;
    for (size_t li = 0; li < op.layers.size(); ++li) {
        if (restackHasMidPlaceholder(layerCards[li])) continue;
        auto fields = matCardFindMidFields(layerCards[li]);
        if (fields.empty()) continue;
        int lit = matCardLiteralMid(fields.front().label);
        if (lit > 0 && !usedMids.count(lit)) reservedMids.insert(lit);
    }
    // maxMaterialId_ 가 INT_MAX 면 ++ 가 부호 오버플로(UB)라 음수 MID 가 찍혔다 — 번호가 바닥나면
    // 조용히 이상한 덱을 내지 말고 실패로 알린다.
    bool midAllocExhausted = false;
    auto allocMid = [&]() -> int {
        while (maxMaterialId_ < std::numeric_limits<int>::max()) {
            bumpId(maxMaterialId_, "재질 번호");
            if (usedMids.count(maxMaterialId_) || reservedMids.count(maxMaterialId_)) continue;
            usedMids.insert(maxMaterialId_);
            return maxMaterialId_;
        }
        midAllocExhausted = true;
        return 0;
    };

    for (size_t li = 0; li < op.layers.size(); ++li) {
        const auto& card = layerCards[li];
        // Scan for MIDxxx patterns
        size_t pos = 0;
        while ((pos = card.find("MID", pos)) != std::string::npos) {
            size_t start = pos;
            pos += 3;
            if (pos < card.size() && std::isdigit(card[pos])) {
                size_t end = pos;
                while (end < card.size() && std::isdigit(card[end])) end++;
                std::string placeholder = card.substr(start, end - start);
                auto key = std::make_pair(placeholder, card);
                auto it = midMapping.find(key);
                if (it == midMapping.end()) {
                    it = midMapping.emplace(key, allocMid()).first;
                    auto [fit, fresh] = firstCardOfPlaceholder.emplace(placeholder, card);
                    if (!fresh && fit->second != card) {
                        infoMessages.push_back("  Restack layer " + std::to_string(li + 1) +
                                               ": material label '" + placeholder +
                                               "' reused with a different card -> separate MID " +
                                               std::to_string(it->second));
                    }
                }
                layerMidMapping[li][placeholder] = it->second;
                pos = end;
            }
        }
    }

    // MID<숫자> 자리표시가 없는 카드는 *MAT 첫 필드(10, MAT01 …)를 라벨로 보고 새 MID 를 준다.
    // 예전엔 자리표시만 인식해 층 PART mid=0 이 되고, 재질 카드가 MID 0 으로 중복 판정돼 둘째 층부터 빠졌다.
    // 공유 키는 라벨+카드 본문 — 같은 라벨이라도 물성이 다르면 MID 를 따로 준다(묶으면 뒤 층 재질이 사라진다).
    // 자리표시 스캔 뒤에 두어 기존 MID<숫자> 카드의 번호는 그대로 둔다.
    std::map<std::string, int> labelMidMapping;
    std::map<std::string, std::string> firstBodyOfLabel;
    std::vector<std::vector<MatMidField>> labelFields(op.layers.size());
    std::vector<std::string> labelKeys(op.layers.size());
    for (size_t li = 0; li < op.layers.size(); ++li) {
        const auto& card = layerCards[li];
        if (restackHasMidPlaceholder(card)) continue;
        labelFields[li] = matCardFindMidFields(card);
        // MID 칸을 못 찾았으면 0 을 찍지 말고 멈춘다 — 예전엔 조용히 mid=0 인 *PART 가 나가고
        // 둘째 층부터 재질 카드가 '이미 씀' 으로 버려졌다.
        if (labelFields[li].empty()) {
            errorMessage_ = "Restack layer " + std::to_string(li + 1) +
                ": no *MAT data line found in material_card - cannot determine the MID field";
            return false;
        }
        const std::string& midTok = labelFields[li].front().label;
        if (!matCardMidTokenValid(midTok)) {
            size_t ls = labelFields[li].front().start;
            size_t le = card.find('\n', ls);
            std::string dataLine = card.substr(ls, (le == std::string::npos ? card.size() : le) - ls);
            // '제목 줄이 없다' 고 단정하지 말고 무엇을 제목으로 읽었는지 원문으로 보여 준다 —
            // 제목 줄이 빈 줄일 수도, 사용자가 데이터 줄을 하나 더 쓴 것일 수도 있다.
            std::string titleLine = matCardTitleLineOf(card);
            errorMessage_ = "Restack layer " + std::to_string(li + 1) +
                ": material_card MID field reads '" + midTok + "', which is not a material ID."
                "\n  line read as the card title: '" + titleLine + "'"
                "\n  line read as *MAT card 1 (data): '" + dataLine + "'"
                "\n  a *MAT_..._TITLE block reads its first line as the title - check that title line"
                " (or remove _TITLE)";
            return false;
        }
        const std::string& label = labelFields[li].front().label;
        std::string body = matCardReplaceMidFields(card, labelFields[li], label, "");
        labelKeys[li] = label + '\n' + body;
        if (labelMidMapping.count(labelKeys[li])) continue;
        // 숫자 MID 는 그대로 존중한다 — 다만 모델이 이미 쓰는 번호이거나 다른 카드가 먼저 가져갔으면
        // 새 번호를 주고 무엇을 왜 바꿨는지 알린다(조용히 바꾸면 사용자가 적은 MID 가 사라진다).
        int literalMid = matCardLiteralMid(label);
        int assignedMid;
        if (literalMid > 0 && !usedMids.count(literalMid)) {
            assignedMid = literalMid;
            usedMids.insert(literalMid);
            reservedMids.erase(literalMid);
            if (literalMid > maxMaterialId_) maxMaterialId_ = literalMid;
        } else {
            assignedMid = allocMid();
            if (literalMid > 0) {
                infoMessages.push_back("  Restack layer " + std::to_string(li + 1) + ": material MID " +
                                       std::to_string(literalMid) + " is already in use -> assigned MID " +
                                       std::to_string(assignedMid));
            }
        }
        labelMidMapping[labelKeys[li]] = assignedMid;
        auto [it, fresh] = firstBodyOfLabel.emplace(label, body);
        if (!fresh && it->second != body) {
            infoMessages.push_back("  Restack layer " + std::to_string(li + 1) + ": material label '" + label +
                                   "' reused with a different card -> separate MID " +
                                   std::to_string(assignedMid));
        }
    }

    if (midAllocExhausted) {
        errorMessage_ = "Restack: no free material ID left (existing MIDs reach " +
            std::to_string(std::numeric_limits<int>::max()) +
            ") - renumber the model's materials before restacking";
        return false;
    }

    // 8. Generate new node planes
    // totalElements+1 planes for the whole column.
    // plane boundaries: each layer boundary is at cumulative thickness fractions;
    // within a layer with numElements=N, N-1 intermediate planes are evenly spaced.
    struct NewColumn {
        std::vector<int> nodeIds; // totalElements+1 entries
    };
    std::vector<NewColumn> newColumns(columns.size());

    // Precompute the fraction (0..1) for each of the totalElements+1 planes
    std::vector<double> planeFrac(totalElements + 1);
    planeFrac[0] = 0.0;
    {
        int planeIdx = 0;
        double cumThick = 0.0;
        for (int li = 0; li < newLayerCount; li++) {
            double lt = op.layers[li].thickness;
            int ne = numElemsPerLayer[li];
            for (int e = 1; e <= ne; e++) {
                planeFrac[++planeIdx] = (cumThick + lt * e / ne) / sumThickness;
            }
            cumThick += lt;
        }
    }

    std::set<int> bottomPlaneNodes, topPlaneNodes;
    for (int c = 0; c < static_cast<int>(columns.size()); c++) {
        auto& newCol = newColumns[c];
        newCol.nodeIds.resize(totalElements + 1);

        int bottomNodeId = columns[c].coordAndId[0].second;
        int topNodeId = columns[c].coordAndId[nodesPerColumn - 1].second;
        bottomPlaneNodes.insert(bottomNodeId);
        topPlaneNodes.insert(topNodeId);

        const auto* bottomNode = baseMesh_.getNode(bottomNodeId);
        const auto* topNode = baseMesh_.getNode(topNodeId);

        newCol.nodeIds[0] = bottomNodeId;
        newCol.nodeIds[totalElements] = topNodeId;

        // Create intermediate planes
        for (int p = 1; p < totalElements; p++) {
            double frac = planeFrac[p];
            double nx = bottomNode->position.x + frac * (topNode->position.x - bottomNode->position.x);
            double ny = bottomNode->position.y + frac * (topNode->position.y - bottomNode->position.y);
            double nz = bottomNode->position.z + frac * (topNode->position.z - bottomNode->position.z);

            int newId = bumpId(maxNodeId_, "절점 번호");
            newCol.nodeIds[p] = newId;
            addedNodes_.push_back({newId, nx, ny, nz});
        }
    }

    // Build colNodeXYZ lookup: nodeId → {x,y,z} for all plane nodes across all columns.
    // Used to create independent duplicate nodes for shell layers (so shell is not
    // topologically attached to adjacent solids and tied contacts work on both sides).
    std::unordered_map<int, std::array<double,3>> colNodeXYZ;
    colNodeXYZ.reserve(static_cast<int>(columns.size()) * (totalElements + 1));
    for (int c = 0; c < static_cast<int>(columns.size()); c++) {
        const auto* bn = baseMesh_.getNode(columns[c].coordAndId[0].second);
        const auto* tn = baseMesh_.getNode(columns[c].coordAndId[nodesPerColumn - 1].second);
        double bx = bn->position.x, by = bn->position.y, bz = bn->position.z;
        double tx = tn->position.x, ty = tn->position.y, tz = tn->position.z;
        for (int p = 0; p <= totalElements; p++) {
            double frac = planeFrac[p];
            colNodeXYZ[newColumns[c].nodeIds[p]] = {
                bx + frac * (tx - bx),
                by + frac * (ty - by),
                bz + frac * (tz - bz)
            };
        }
    }

    // 9. Remove old elements and intermediate (exclusive) nodes
    // removedElementIds_/removedNodeIds_ 는 op 를 거듭할수록 쌓인다 — 이번 op 가 지운 것만
    // 따로 모아 둔다(죽은 참조 스캐너가 남의 op 결과까지 뒤지면 안 된다).
    std::set<int> thisOpDeadElems, thisOpDeadNodes;
    std::set<int> partExclusive = getPartExclusiveNodeIds(op.targetPid);
    for (const auto* elem : partElems) {
        removedElementIds_.insert(elem->id);
        thisOpDeadElems.insert(elem->id);
    }
    // Remove exclusive intermediate nodes (keep bottom and top plane nodes)
    for (int nid : partExclusive) {
        if (bottomPlaneNodes.count(nid) == 0 && topPlaneNodes.count(nid) == 0) {
            removedNodeIds_.insert(nid);
            thisOpDeadNodes.insert(nid);
        }
    }

    // 10. Generate new elements and keyword cards per layer

    // 원 파트에서 물려받을 값 — 지금까지 새 층은 ELFORM 1 로 태어나고 HGID·TMID 를 잃었다.
    // ELFORM 은 같은 종류의 *SECTION 끼리만 물려준다(solid 의 2 와 tshell 의 2 는 다른 정식이다).
    int inheritSolidElform = 0, inheritShellElform = 0, inheritHgid = 0, inheritTmid = 0;
    {
        auto pit = baseMesh_.parts.find(op.targetPid);
        int origSecId = (pit != baseMesh_.parts.end()) ? pit->second.sectionId : 0;
        if (origSecId > 0) {
            inheritSolidElform = rsFindSectionElform(rawLines_, origSecId, "*SECTION_SOLID");
            inheritShellElform = rsFindSectionElform(rawLines_, origSecId, "*SECTION_SHELL");
        }
        auto pf = rsFindPartCard(rawLines_, op.targetPid);
        if (!pf.empty()) {
            int hg = rsIntField(pf, 4);   // HGID
            int tm = rsIntField(pf, 7);   // TMID
            if (hg > 0) inheritHgid = hg;
            if (tm > 0) inheritTmid = tm;
        }
    }

    // 새 층 PID — 지정이 없으면 예전대로 모델 최대 PID 다음 번호다. layers[].pid 를 주면 그 번호를,
    // pid_start 를 주면 그 번호부터 쓴다(예약 대역을 피해 새 층을 원하는 대역에 모으는 수단).
    // 이미 쓰는 번호를 조용히 다른 번호로 바꾸면 사용자가 그 PID 로 걸어 둔 접촉·세트가
    // 엉뚱한 파트를 가리키므로 지정 PID 가 겹치면 rc=1 로 막는다.
    std::set<int> reservedLayerPids;
    for (const auto& L : op.layers) if (L.pid > 0) reservedLayerPids.insert(L.pid);
    std::set<int> assignedLayerPids;
    auto pidTaken = [&](int pid) {
        return baseMesh_.parts.count(pid) > 0 || restackCreatedPids_.count(pid) > 0 ||
               assignedLayerPids.count(pid) > 0;
    };
    int pidCursor = op.pidStart;   // 0 = 예전대로 maxPartId_ 에서 이어 간다

    std::set<int> emittedMids; // Track which MIDs have already been written
    std::vector<std::pair<int, std::string>> layerPidEtype; // (pid, effectiveEtype) per layer

    // Per-layer interface segments for SET_SEGMENT-based tied contacts.
    // For each layer we store:
    //   topFaceSegs: nodes of the TOP face of the layer (interface to layer above)
    //   selfSegs   : for shell layers, the actual shell element node quads (dup nodes at mid-plane)
    struct LayerSegInfo {
        int pid;
        std::string etype;
        std::vector<std::array<int,4>> topFaceSegs;  // solid/tshell top face
        std::vector<std::array<int,4>> selfSegs;     // shell element segments (dup nodes)
    };
    std::vector<LayerSegInfo> layerSegInfos;

    int totalNewElems = 0;
    for (int layerIdx = 0; layerIdx < newLayerCount; layerIdx++) {
        const auto& layerDef = op.layers[layerIdx];

        // Per-layer element type (fallback to operation-level)
        std::string layerEtype = layerDef.elementType.empty() ? op.elementType : layerDef.elementType;
        bool isShell  = (layerEtype == "shell");
        bool isTshell = (layerEtype == "tshell");

        // Assign new PID and SECID for this layer
        int newPid;
        if (layerDef.pid > 0) {
            if (pidTaken(layerDef.pid)) {
                errorMessage_ = "restack: layer " + std::to_string(layerIdx + 1) + " pid " +
                    std::to_string(layerDef.pid) + " is already used by this model" +
                    (layerDef.pid == op.targetPid ? " (it is the restacked part itself)" : "") +
                    " - choose a free part ID";
                return false;
            }
            newPid = layerDef.pid;
        } else {
            // 최대값이 정수 상한이면 +1 이 넘친다 — 상한에서 멈춰 아래 「빈 번호가 없다」 로 간다(2026-11-22)
            int cand = (pidCursor > 0) ? pidCursor : (maxPartId_ < std::numeric_limits<int>::max() ? maxPartId_ + 1
                                                                                          : std::numeric_limits<int>::max());
            while (cand < std::numeric_limits<int>::max() &&
                   (pidTaken(cand) || reservedLayerPids.count(cand))) ++cand;
            if (cand >= std::numeric_limits<int>::max() || pidTaken(cand)) {
                errorMessage_ = "restack: no free part ID left for layer " +
                    std::to_string(layerIdx + 1) + " - renumber the model's parts before restacking";
                return false;
            }
            newPid = cand;
            if (pidCursor > 0) pidCursor = cand + 1;
        }
        assignedLayerPids.insert(newPid);
        restackCreatedPids_.insert(newPid);
        if (newPid > maxPartId_) maxPartId_ = newPid;
        int newSecId = bumpId(maxSectionId_, "섹션 번호");
        layerPidEtype.push_back({newPid, layerEtype});
        layerSegInfos.push_back({newPid, layerEtype, {}, {}});

        // Resolve material card with actual MID
        std::string matCard = layerCards[layerIdx];
        int actualMid = 0;
        for (const auto& [placeholder, mid] : layerMidMapping[layerIdx]) {
            size_t pos = 0;
            while ((pos = matCard.find(placeholder, pos)) != std::string::npos) {
                std::string midStr = std::to_string(mid);
                // Right-justify the MID in the same field width
                while (midStr.size() < placeholder.size()) midStr = " " + midStr;
                matCard.replace(pos, placeholder.size(), midStr);
                actualMid = mid;
                pos += midStr.size();
            }
        }

        // 라벨 MID (자리표시 없는 카드): 같은 라벨인 *MAT 첫 필드를 새 MID 로 오른쪽 정렬 치환
        if (actualMid == 0 && !labelKeys[layerIdx].empty()) {
            actualMid = labelMidMapping[labelKeys[layerIdx]];
            matCard = matCardReplaceMidFields(matCard, labelFields[layerIdx],
                                              labelFields[layerIdx].front().label,
                                              std::to_string(actualMid));
        }

        // Find which MID is used in this layer's card
        if (actualMid == 0) {
            for (const auto& [placeholder, mid] : layerMidMapping[layerIdx]) {
                if (layerCards[layerIdx].find(placeholder) != std::string::npos) {
                    actualMid = mid;
                    break;
                }
            }
        }

        // MID 0 은 덱에서 '재질 없음' 이다 — 여기까지 와서 0 이면 카드에서 MID 칸을 못 찾은 것이다.
        // 예전엔 그대로 *PART 에 0 을 찍고, emittedMids 가 0 을 키로 써서 둘째 층부터 카드를 버렸다.
        if (actualMid <= 0) {
            errorMessage_ = "Restack layer " + std::to_string(layerIdx + 1) +
                ": could not resolve a material ID from material_card"
                " (no *MAT data line, or its MID field is unreadable) - refusing to write MID 0";
            return false;
        }

        // Generate keyword block for this layer
        std::ostringstream kwBlock;

        // Material card - only emit once per unique MID (skip duplicates)
        if (emittedMids.find(actualMid) == emittedMids.end()) {
            kwBlock << matCard << "\n";
            emittedMids.insert(actualMid);
        }

        // Section card
        if (isShell) {
            kwBlock << "*SECTION_SHELL\n";
            kwBlock << "$#  secid    elform      shrf       nip     propt\n";
            kwBlock << std::setw(10) << newSecId
                    << std::setw(10) << (inheritShellElform > 0 ? inheritShellElform : 2)
                    << "       1.0         2       0.0\n";
            kwBlock << "$#     t1        t2        t3        t4      nloc\n";
            kwBlock << std::setw(10) << std::fixed << std::setprecision(6) << layerDef.thickness
                    << std::setw(10) << std::fixed << std::setprecision(6) << layerDef.thickness
                    << std::setw(10) << std::fixed << std::setprecision(6) << layerDef.thickness
                    << std::setw(10) << std::fixed << std::setprecision(6) << layerDef.thickness
                    << "       0.0\n";  // NLOC=0: mid-plane reference → shell nodes at mid-Z, spans [pBot_Z, pTop_Z]
        } else if (isTshell) {
            kwBlock << "*SECTION_TSHELL\n";
            kwBlock << "$#  secid    elform\n";
            kwBlock << std::setw(10) << newSecId << "         1\n";
        } else {
            kwBlock << "*SECTION_SOLID\n";
            kwBlock << "$#  secid    elform\n";
            kwBlock << std::setw(10) << newSecId
                    << std::setw(10) << (inheritSolidElform > 0 ? inheritSolidElform : 1) << "\n";
        }

        // Part card
        std::string partTitle = layerDef.title.empty()
            ? ("Restack Layer " + std::to_string(layerIdx + 1))
            : layerDef.title;
        kwBlock << "*PART\n";
        kwBlock << partTitle << "\n";
        // HGID·TMID 를 물려받을 것이 없으면 예전과 같은 세 칸짜리 카드를 쓴다(출력이 바뀌지 않는다).
        // EOSID 는 물려주지 않는다 — 상태방정식은 원 재질에 매인 것이고 새 층은 새 MID 를 받는다.
        if (inheritHgid > 0 || inheritTmid > 0) {
            kwBlock << "$#     pid     secid       mid     eosid      hgid      grav    adpopt      tmid\n";
            kwBlock << std::setw(10) << newPid << std::setw(10) << newSecId << std::setw(10) << actualMid
                    << std::setw(10) << 0 << std::setw(10) << inheritHgid
                    << std::setw(10) << 0 << std::setw(10) << 0
                    << std::setw(10) << inheritTmid << "\n";
        } else {
            kwBlock << "$#     pid     secid       mid\n";
            kwBlock << std::setw(10) << newPid << std::setw(10) << newSecId << std::setw(10) << actualMid << "\n";
        }

        addedKeywordBlocks_.push_back(kwBlock.str());

        // Generate elements (numElemsPerLayer[layerIdx] sub-elements in thickness)
        int planeBase = 0;
        for (int li = 0; li < layerIdx; li++) planeBase += numElemsPerLayer[li];

        // Shell layers: create new nodes at the MID-PLANE of the thickness slot.
        // Nodes are independent (not shared with adjacent solids) and sit visually
        // between the solid layers above and below.  NLOC=0 (mid-plane ref in
        // SECTION_SHELL) means the shell spans exactly [pBot_Z, pTop_Z].
        // Tied contacts on both interfaces use OFFSET to bridge the half-thickness gap.
        // Map: column index → mid-plane nodeId  (per sub-element e)
        std::unordered_map<int, int> shellDupMap;

        for (int e = 0; e < numElemsPerLayer[layerIdx]; e++) {
            int pBot = planeBase + e;
            int pTop = planeBase + e + 1;
            double fracMid = (planeFrac[pBot] + planeFrac[pTop]) * 0.5;
            shellDupMap.clear();  // new plane → new set of mid-plane nodes

            for (const auto& fq : footprint) {
                if (isShell) {
                    AddedShellElement se;
                    se.id = bumpId(maxElementId_, "요소 번호");
                    se.pid = newPid;
                    for (int n = 0; n < 4; n++) {
                        int colIdx = fq.colIdx[n];
                        auto it = shellDupMap.find(colIdx);
                        if (it == shellDupMap.end()) {
                            // Create node at mid-plane Z of this shell slot
                            const auto* bn = baseMesh_.getNode(columns[colIdx].coordAndId[0].second);
                            const auto* tn = baseMesh_.getNode(columns[colIdx].coordAndId[nodesPerColumn - 1].second);
                            double nx = bn->position.x + fracMid * (tn->position.x - bn->position.x);
                            double ny = bn->position.y + fracMid * (tn->position.y - bn->position.y);
                            double nz = bn->position.z + fracMid * (tn->position.z - bn->position.z);
                            int dupId = bumpId(maxNodeId_, "절점 번호");
                            addedNodes_.push_back({dupId, nx, ny, nz});
                            shellDupMap[colIdx] = dupId;
                            it = shellDupMap.find(colIdx);
                        }
                        se.nodeIds[n] = it->second;
                    }
                    addedShellElements_.push_back(se);
                } else {
                    AddedElement ae;
                    ae.id = bumpId(maxElementId_, "요소 번호");
                    ae.pid = newPid;
                    ae.type = ElementType::HEX8;
                    ae.isTshell = isTshell;
                    for (int n = 0; n < 4; n++) {
                        ae.nodeIds[n]     = newColumns[fq.colIdx[n]].nodeIds[pBot];
                        ae.nodeIds[n + 4] = newColumns[fq.colIdx[n]].nodeIds[pTop];
                    }
                    addedElements_.push_back(ae);
                }
                totalNewElems++;
            }
        }

        // Collect interface segments for SET_SEGMENT-based tied contacts.
        auto& lsi = layerSegInfos.back();
        if (isShell) {
            // Shell: selfSegs = dup node quads (one per footprint element, at mid-plane Z).
            // shellDupMap is keyed by colIdx and populated over all e sub-elements.
            for (const auto& fq : footprint) {
                std::array<int,4> seg;
                for (int n = 0; n < 4; n++) seg[n] = shellDupMap[fq.colIdx[n]];
                lsi.selfSegs.push_back(seg);
            }
        } else {
            // Solid/tshell: topFaceSegs = top-plane node quads (interface to layer above).
            int topPlane = planeBase + numElemsPerLayer[layerIdx];
            for (const auto& fq : footprint) {
                std::array<int,4> seg;
                for (int n = 0; n < 4; n++) seg[n] = newColumns[fq.colIdx[n]].nodeIds[topPlane];
                lsi.topFaceSegs.push_back(seg);
            }
        }
    }

    // 11. Thickness mismatch → *INITIAL_STRAIN_SOLID (solid layers only)
    // Each material model computes its own stress from the common strain → no global E/nu needed.
    // Shell elements are skipped: *INITIAL_STRAIN_SHELL would be needed but thickness
    // mismatch in shell-layer stacks is geometrically ambiguous; user should match thickness.
    double thicknessDiff = std::abs(sumThickness - originalThickness);
    double thicknessTol = originalThickness * 1e-6;
    bool hasMismatch = thicknessDiff > thicknessTol;

    if (hasMismatch) {
        double eps_axis = (originalThickness / sumThickness) - 1.0;
        double eps[3] = {0.0, 0.0, 0.0};
        eps[axis] = eps_axis;  // uniaxial strain in stack direction; Poisson handled by material

        std::ostringstream ist;
        ist << "*INITIAL_STRAIN_SOLID\n";
        ist << "$#     eid\n";
        ist << "$#   epsxx     epsyy     epszz     epsxy     epsyz     epszx\n";

        int solidCount = 0;
        for (int layerIdx = 0; layerIdx < newLayerCount; layerIdx++) {
            // Only solid/tshell elements (not shell layers)
            const auto& ldef = op.layers[layerIdx];
            std::string letype = ldef.elementType.empty() ? op.elementType : ldef.elementType;
            if (letype == "shell") continue;

            int startElem = static_cast<int>(addedElements_.size()) - totalNewElems
                            + static_cast<int>(footprint.size()) * layerIdx;
            for (int e = 0; e < static_cast<int>(footprint.size()); e++) {
                int elemIdx = startElem + e;
                if (elemIdx < 0 || elemIdx >= static_cast<int>(addedElements_.size())) continue;
                int eid = addedElements_[elemIdx].id;
                ist << std::setw(10) << eid << "\n";
                // EPSxx EPSyy EPSzz EPSxy EPSyz EPSzx (global Cartesian)
                ist << std::setw(10) << eps[0]
                    << std::setw(10) << eps[1]
                    << std::setw(10) << eps[2]
                    << "       0.0       0.0       0.0\n";
                solidCount++;
            }
        }

        if (solidCount > 0)
            addedKeywordBlocks_.push_back(ist.str());

        std::ostringstream sqMsg;
        sqMsg << std::fixed << std::setprecision(6);
        sqMsg << "  Thickness mismatch: layers=" << sumThickness
              << " original=" << originalThickness
              << " eps=" << eps_axis
              << " → *INITIAL_STRAIN_SOLID on " << solidCount << " solid elements";
        infoMessages.push_back(sqMsg.str());
    }

    restackedParts_++;

    // 11b. 층을 나누면 요소는 새 PID 로 옮겨 가고 원래 파트는 요소 0 개로 남는다.
    //      사용자가 원안 PID·요소·중간면 노드에 걸어 둔 카드는 그대로 빈 자리를 가리켜
    //      아무 일도 하지 않는 덱이 rc=0·경고 0줄로 나갔다. 세 축을 모두 훑어 보고한다.
    {
        bool anyLeft = false;
        for (const auto& [eid, elem] : baseMesh_.getElements()) {
            if (elem.partId == op.targetPid && removedElementIds_.count(eid) == 0) { anyLeft = true; break; }
        }
        std::set<int> deadPids;
        if (!anyLeft) deadPids.insert(op.targetPid);
        std::vector<int> newPids;
        for (const auto& lp : layerPidEtype) newPids.push_back(lp.first);

        // 층별 적층 축 범위 — tied 접촉이 어느 층에 붙어야 하는지를 여기서 정한다.
        // 기둥마다 아래·위 노드 좌표가 다를 수 있으므로 층 경계 평면의 최소·최대를 모두 본다.
        PidRefMigrateCtx mctx;
        mctx.isMerge = false;
        mctx.axis = axis;
        mctx.tol = originalThickness * 1e-6;
        {
            int pbase = 0;
            for (int li = 0; li < newLayerCount; ++li) {
                int p0 = pbase, p1 = pbase + numElemsPerLayer[li];
                pbase = p1;
                double lo = std::numeric_limits<double>::max();
                double hi = std::numeric_limits<double>::lowest();
                for (size_t c = 0; c < columns.size(); ++c) {
                    const auto* bn = baseMesh_.getNode(columns[c].coordAndId[0].second);
                    const auto* tn = baseMesh_.getNode(columns[c].coordAndId[nodesPerColumn - 1].second);
                    if (!bn || !tn) continue;
                    double b0 = getAxisCoord(bn->position, axis);
                    double t0 = getAxisCoord(tn->position, axis);
                    double a0 = b0 + planeFrac[p0] * (t0 - b0);
                    double a1 = b0 + planeFrac[p1] * (t0 - b0);
                    lo = std::min(lo, std::min(a0, a1));
                    hi = std::max(hi, std::max(a0, a1));
                }
                mctx.layerLo.push_back(lo);
                mctx.layerHi.push_back(hi);
                mctx.newPids.push_back(layerPidEtype[li].first);
                mctx.layerEtypes.push_back(layerPidEtype[li].second);
            }
        }

        // 지운 중간면 노드 → 좌표가 똑같은 새 층 노드. 두께 합과 분할이 원안과 겹칠 때만 생긴다.
        // 대응은 좌표로만 정한다(같은 기둥의 새 평면 노드 중 tol 안에서 딱 하나 일치할 때).
        std::map<int, int> nodeSubst;
        {
            double ntol = originalThickness * 1e-6;
            for (int dn : thisOpDeadNodes) {
                auto cit = nodeToColumn.find(dn);
                if (cit == nodeToColumn.end()) continue;
                const auto* on = baseMesh_.getNode(dn);
                if (!on) continue;
                const auto& nc = newColumns[cit->second];
                int hit = 0, hitId = 0;
                for (int p = 1; p < totalElements; ++p) {   // 양끝은 원 노드를 그대로 쓴다
                    auto xit = colNodeXYZ.find(nc.nodeIds[p]);
                    if (xit == colNodeXYZ.end()) continue;
                    if (std::abs(xit->second[0] - on->position.x) <= ntol &&
                        std::abs(xit->second[1] - on->position.y) <= ntol &&
                        std::abs(xit->second[2] - on->position.z) <= ntol) {
                        ++hit; hitId = nc.nodeIds[p];
                    }
                }
                if (hit == 1) nodeSubst[dn] = hitId;   // 둘 이상이면 어느 것인지 정할 수 없다
            }
        }

        std::set<size_t> migrated;
        std::vector<PidRefFinding> movedFindings;
        migrateDeadNodeSets(nodeSubst, migrated, movedFindings);
        // 옮길 곳이 없는 참조는 실제로 치운다 — 남기면 LS-DYNA 가 하드 에러로 멈춘다(현장 실측).
        cleanupDeadNodeRefs(thisOpDeadNodes, nodeSubst, migrated, movedFindings);
        migrateDeadReferences(deadPids, mctx, migrated, movedFindings);
        scanDeadReferences("restack", deadPids, thisOpDeadElems, thisOpDeadNodes, newPids,
                           migrated, std::move(movedFindings));
        // 이관은 스캔·보고가 끝난 뒤에 반영한다 — 줄 번호가 이관 전 덱 기준이어야 한다
        applyPidRefRewrites();
    }

    // 12. Auto-generate SET_SEGMENT + CONTACT_TIED_*
    // for shell-adjacent interfaces.
    // Rule: if at least one side is "shell" → tied contact needed.
    // Slave = shell side (selfSegs = dup mid-plane nodes).
    // Master = other side:
    //   - lower solid/tshell: topFaceSegs (top face of solid, exact interface plane)
    //   - upper solid/tshell: bottom face = newColumns[...].nodeIds[planeBase_upper]
    //   - other shell: selfSegs of that shell layer
    // sstyp=mstyp=0: segment set IDs (not part IDs).
    // op.interfaceContact == "czm" → *CONTACT_TIED_SURFACE_TO_SURFACE_FAILURE (cohesive)
    //                      == "tied" → *CONTACT_TIED_SURFACE_TO_SURFACE_OFFSET (default)
    bool useCzm    = (op.interfaceContact == "czm" || op.interfaceContact == "czm_auto");
    bool useCzmAuto = (op.interfaceContact == "czm_auto");

    // fs/fd/vc: per-interface values resolved from layer overrides + restack defaults
    auto writeContactCard = [&](int ssid, int msid, double fs, double fd, double vc) {
        std::ostringstream ct;
        if (useCzm) {
            ct << "*CONTACT_TIED_SURFACE_TO_SURFACE_FAILURE\n";
        } else {
            ct << "*CONTACT_TIED_SURFACE_TO_SURFACE_OFFSET\n";
        }
        ct << "$#     ssid      msid     sstyp     mstyp    sboxid    mboxid       spr       mpr\n";
        ct << std::setw(10) << ssid << std::setw(10) << msid
           << "         0         0         0         0         1         1\n";
        ct << "$#       fs        fd        dc        vc       vdc    penchk        bt        dt\n";
        if (useCzm) {
            ct << std::setw(10) << fs << std::setw(10) << fd
               << "       0.0" << std::setw(10) << vc
               << "       0.0         0       0.0   1.0E+20\n";   // DT 는 10칸 — 80열 밖은 버려진다(R16)
        } else {
            ct << "       0.0       0.0       0.0       0.0       0.0         0       0.0   1.0E+20\n";
        }
        ct << "$#     sfsa      sfsb      sast      sbst     sfsat     sfsbt       fsf       vsf\n";
        ct << "       1.0       1.0       0.0       0.0       1.0       1.0       1.0       1.0\n";
        addedKeywordBlocks_.push_back(ct.str());
    };

    // Helper: resolve fs/fd/vc for a given interface (layerIdx = the PSA/shell layer index)
    auto resolveContactParams = [&](int shellLayerIdx) -> std::tuple<double,double,double> {
        const auto& lyr = op.layers[shellLayerIdx];
        double fs = (lyr.czmNormal >= 0.0) ? lyr.czmNormal : op.czmNormal;
        double fd = (lyr.czmShear  >= 0.0) ? lyr.czmShear  : op.czmShear;
        double vc = 0.0;
        if (useCzmAuto)
            vc = computeAutoVC(layerCards[shellLayerIdx], op.dropHeight, lyr.thickness);
        return {fs, fd, vc};
    };
    int tiedCount = 0;
    for (int i = 0; i + 1 < static_cast<int>(layerSegInfos.size()); i++) {
        bool iIsShell  = (layerSegInfos[i].etype == "shell");
        bool i1IsShell = (layerSegInfos[i + 1].etype == "shell");
        if (!iIsShell && !i1IsShell) continue;  // both solid/tshell → conformal, skip

        // Determine slave (shell) and master (other) segment lists
        const std::vector<std::array<int,4>>* slaveSegs  = nullptr;
        const std::vector<std::array<int,4>>* masterSegs = nullptr;

        if (iIsShell && !i1IsShell) {
            // lower=shell, upper=solid: slave=shell selfSegs, master=solid bottom face
            // Solid bottom face = top face of layer i (same plane as shell pTop)
            // which is layer i+1's elements' bottom nodes.
            // For solid layer i+1, bottom plane = planeBase of layer i+1.
            // layerSegInfos[i].topFaceSegs holds solid top face (not applicable here).
            // layerSegInfos[i+1] is solid: its bottom face nodes = column nodes at planeBase_i1.
            // We stored topFaceSegs for solid layers (top face). For the bottom face we need
            // to collect it differently. Use the shell's pTop plane (= planeBase_i+1).
            // But we have layerSegInfos[i].selfSegs for the shell.
            // For the solid above, bottom face = column nodes at planeBase of layer i+1.
            // This equals planeFrac[planeBase_i+1] which is the same plane as pTop of shell.
            // Collect bottom face of layer i+1:
            int planeBase_i1 = 0;
            for (int li = 0; li <= i; li++) planeBase_i1 += numElemsPerLayer[li];
            std::vector<std::array<int,4>> solidBotSegs;
            for (const auto& fq : footprint) {
                std::array<int,4> seg;
                for (int n = 0; n < 4; n++) seg[n] = newColumns[fq.colIdx[n]].nodeIds[planeBase_i1];
                solidBotSegs.push_back(seg);
            }
            // Write both segment sets and contact
            int ssid = bumpId(maxSetId_, "세트 번호");
            int msid = bumpId(maxSetId_, "세트 번호");
            // Slave SET_SEGMENT: shell selfSegs
            {
                std::ostringstream ss;
                ss << "*SET_SEGMENT\n$#     sid\n" << std::setw(10) << ssid << "\n";
                ss << "$#      n1        n2        n3        n4\n";
                for (const auto& seg : layerSegInfos[i].selfSegs)
                    ss << std::setw(10) << seg[0] << std::setw(10) << seg[1]
                       << std::setw(10) << seg[2] << std::setw(10) << seg[3] << "\n";
                addedKeywordBlocks_.push_back(ss.str());
            }
            // Master SET_SEGMENT: solid i+1 bottom face
            {
                std::ostringstream ss;
                ss << "*SET_SEGMENT\n$#     sid\n" << std::setw(10) << msid << "\n";
                ss << "$#      n1        n2        n3        n4\n";
                for (const auto& seg : solidBotSegs)
                    ss << std::setw(10) << seg[0] << std::setw(10) << seg[1]
                       << std::setw(10) << seg[2] << std::setw(10) << seg[3] << "\n";
                addedKeywordBlocks_.push_back(ss.str());
            }
            slaveSegs = nullptr; masterSegs = nullptr; // already written above
            { auto [fs,fd,vc] = resolveContactParams(i); writeContactCard(ssid, msid, fs, fd, vc); }
            tiedCount++;

        } else if (!iIsShell && i1IsShell) {
            // lower=solid, upper=shell: slave=shell selfSegs, master=solid i topFaceSegs
            int ssid = bumpId(maxSetId_, "세트 번호");
            int msid = bumpId(maxSetId_, "세트 번호");
            {
                std::ostringstream ss;
                ss << "*SET_SEGMENT\n$#     sid\n" << std::setw(10) << ssid << "\n";
                ss << "$#      n1        n2        n3        n4\n";
                for (const auto& seg : layerSegInfos[i + 1].selfSegs)
                    ss << std::setw(10) << seg[0] << std::setw(10) << seg[1]
                       << std::setw(10) << seg[2] << std::setw(10) << seg[3] << "\n";
                addedKeywordBlocks_.push_back(ss.str());
            }
            {
                std::ostringstream ss;
                ss << "*SET_SEGMENT\n$#     sid\n" << std::setw(10) << msid << "\n";
                ss << "$#      n1        n2        n3        n4\n";
                for (const auto& seg : layerSegInfos[i].topFaceSegs)
                    ss << std::setw(10) << seg[0] << std::setw(10) << seg[1]
                       << std::setw(10) << seg[2] << std::setw(10) << seg[3] << "\n";
                addedKeywordBlocks_.push_back(ss.str());
            }
            { auto [fs,fd,vc] = resolveContactParams(i+1); writeContactCard(ssid, msid, fs, fd, vc); }
            tiedCount++;

        } else {
            // both shells: lower=slave, upper=master (both use selfSegs)
            int ssid = bumpId(maxSetId_, "세트 번호");
            int msid = bumpId(maxSetId_, "세트 번호");
            {
                std::ostringstream ss;
                ss << "*SET_SEGMENT\n$#     sid\n" << std::setw(10) << ssid << "\n";
                ss << "$#      n1        n2        n3        n4\n";
                for (const auto& seg : layerSegInfos[i].selfSegs)
                    ss << std::setw(10) << seg[0] << std::setw(10) << seg[1]
                       << std::setw(10) << seg[2] << std::setw(10) << seg[3] << "\n";
                addedKeywordBlocks_.push_back(ss.str());
            }
            {
                std::ostringstream ss;
                ss << "*SET_SEGMENT\n$#     sid\n" << std::setw(10) << msid << "\n";
                ss << "$#      n1        n2        n3        n4\n";
                for (const auto& seg : layerSegInfos[i + 1].selfSegs)
                    ss << std::setw(10) << seg[0] << std::setw(10) << seg[1]
                       << std::setw(10) << seg[2] << std::setw(10) << seg[3] << "\n";
                addedKeywordBlocks_.push_back(ss.str());
            }
            // both shells: use lower shell (i) for params
            { auto [fs,fd,vc] = resolveContactParams(i); writeContactCard(ssid, msid, fs, fd, vc); }
            tiedCount++;
        }
    }

    std::ostringstream msg;
    msg << "  Restack Part " << op.targetPid << " (" << axisName << "-axis): "
        << oldLayerCount << " layers -> " << newLayerCount << " layers ("
        << totalElements << " elements), "
        << footprint.size() << " elements/layer, "
        << columns.size() << " columns";
    if (tiedCount > 0)
        msg << ", " << tiedCount << (useCzm ? " cohesive(CZM) contact(s)" : " tied contact(s)");
    infoMessages.push_back(msg.str());

    // ⚠ 셸 층을 만들었는데 계면이 **0건**이면 그 셸은 아무것에도 묶이지 않는다. 계면은 **한 연산
    // 안의 층 사이**에만 만드는 것이 설계인데, 이미 여러 파트로 나뉜 적층의 **요소 타입만** 바꾸려고
    // 1층짜리 restack 을 층마다 돌리면 조용히 그 상태가 된다 — 실사고(2026-10-02 현장 보고):
    // 산출에 CONTACT 0건·SET_SEGMENT 0건으로 셸이 떠 있었고 **아무 말도 없었다.**
    if (tiedCount == 0) {
        bool anyShell = false;
        for (const auto& li : layerSegInfos)
            if (li.etype == "shell") { anyShell = true; break; }
        if (anyShell)
            infoMessages.push_back(
                "  ⚠ Restack Part " + std::to_string(op.targetPid) +
                ": 셸 층을 만들었는데 계면(tied/CZM)이 0건입니다 — 이 셸은 아무것에도 묶이지 "
                "않습니다. 계면은 한 연산 안의 층 사이에만 만듭니다. 이미 나뉜 파트와 묶으려면 "
                "그 층들을 한 restack 연산에 함께 넣으세요.");
    }

    return true;
}

// ★`_ORTHO` 의 A · D 를 형상과 함께 돌린다(2026-12-04 · 사용자 결정 「형상과 함께 돌린다」) — bend · warpage 가 절점을 옮기기 전 코너 좌표를
//   찍고, 옮긴 뒤 요소마다 국소 회전(변형 전 · 후 요소 틀 — 절점 1 · 2 · 4 · parser/OrthoRotation.h)으로 A · D 를 돌린다. 여러 op 을 이으면 돌린 것을 또 돌린다
//   (합성). d 가 0(A1 = BETA — 요소 기준)이면 그대로. 그 밖의 절점을 옮기는 op(squeeze · indent · applyfold …)은 돌리지 않는다(결정 범위 밖)
std::unordered_map<int, Vector3D> ModelAssembler::orthoSnapshot() const {
    std::unordered_map<int, Vector3D> snap;
    for (const auto& [eid, v] : baseMesh_.elementVariants) {
        if (v.kw < 0 || static_cast<size_t>(v.kw) >= baseMesh_.variantKeywords.size()) continue;
        if (!ortho_rot::isOrthoKeyword(baseMesh_.variantKeywords[static_cast<size_t>(v.kw)])) continue;
        auto it = baseMesh_.elements.find(eid);
        if (it == baseMesh_.elements.end() || removedElementIds_.count(eid)) continue;
        for (int nid : ortho_rot::uniqueCorners(it->second)) {
            if (snap.count(nid)) continue;
            if (auto m = modifiedNodePositions_.find(nid); m != modifiedNodePositions_.end()) snap[nid] = m->second;
            else if (const Node* nd = baseMesh_.getNode(nid)) snap[nid] = nd->position;
        }
    }
    return snap;
}

void ModelAssembler::rotateOrthoSince(const std::unordered_map<int, Vector3D>& before, const char* opName) {
    if (before.empty()) return;
    std::unordered_map<int, std::vector<std::string>> out;
    std::vector<int> failed;
    const size_t n = ortho_rot::rotateOrthoElements(baseMesh_, baseMesh_,
        [&](int nid, Vector3D& p) { auto it = before.find(nid); if (it == before.end()) return false; p = it->second; return true; },
        [&](int nid, Vector3D& p) {
            if (auto m = modifiedNodePositions_.find(nid); m != modifiedNodePositions_.end()) { p = m->second; return true; }
            const Node* nd = baseMesh_.getNode(nid);
            if (!nd) return false;
            p = nd->position;
            return true;
        },
        out, &failed, [&](int eid) { return !removedElementIds_.count(eid); });
    for (auto& [eid, ex] : out) {
        baseMesh_.elementVariants[eid].extra = std::move(ex);
        orthoRewritten_.insert(eid);
    }
    if (n > 0)
        infoMessages.push_back("  " + std::string(opName) + ": _ORTHO 재질 방향(A · D) — 요소 " + std::to_string(n) + " 개를 요소의 국소 회전으로 돌렸다");
    if (!failed.empty())
        infoMessages.push_back("  [WARN] " + std::string(opName) + ": _ORTHO 요소 " + std::to_string(failed.size()) + " 개(첫 EID " +
                               std::to_string(failed.front()) + ")는 요소 틀(절점 1 · 2 · 4)을 세울 수 없어 A · D 를 그대로 두었다");
}

bool ModelAssembler::applyBend(const BendOperation& op, double E, double nu, const std::string& configDir) {
    const auto snap = orthoSnapshot();
    if (!applyBendImpl(op, E, nu, configDir)) return false;
    rotateOrthoSince(snap, "bend");
    return true;
}

bool ModelAssembler::applyWarpage(const WarpageOperation& op, double E, double nu, const std::string& configDir) {
    const auto snap = orthoSnapshot();
    if (!applyWarpageImpl(op, E, nu, configDir)) return false;
    rotateOrthoSince(snap, "warpage");
    return true;
}

bool ModelAssembler::applyBendImpl(const BendOperation& op, double E, double nu,
                                const std::string& configDir) {
    // 대상이 인클루드 안에만 있으면 멈춘다 — 주 덱만 고쳐 아무것도 안 바뀐 덱을 내지 않는다(`targetsReachable` · 2026-10-17)
    if (!targetsReachable(op.targetPid > 0 ? std::vector<int>{op.targetPid} : op.targetPids, "bend")) return false;
    // Resolve file paths relative to config directory
    auto resolvePath = [&](const std::string& path) -> std::string {
        if (path.empty()) return path;
        if (path.size() >= 2 && path[1] == ':') return path;  // Windows absolute
        if (path[0] == '/' || path[0] == '\\') return path;
        if (configDir.empty()) return path;
        return configDir + "/" + path;
    };

    // 1. Determine axis mapping from plane
    int inAxis1, inAxis2, normalAxis;
    if (op.plane == "xy") {
        inAxis1 = 0; inAxis2 = 1; normalAxis = 2;  // x1=X, x2=Y, normal=Z
    } else if (op.plane == "yz") {
        inAxis1 = 1; inAxis2 = 2; normalAxis = 0;  // x1=Y, x2=Z, normal=X
    } else {  // zx
        inAxis1 = 2; inAxis2 = 0; normalAxis = 1;  // x1=Z, x2=X, normal=Y
    }

    // 2. Build target PID set (single, list, or all)
    std::set<int> targetPidSet;
    bool bendAllParts = false;
    if (!op.targetPids.empty()) {
        // Multi-PID list: target_pid: [1, 2, 3]
        targetPidSet.insert(op.targetPids.begin(), op.targetPids.end());
    } else if (op.targetPid == 0) {
        bendAllParts = true;  // 0 = all parts
    } else {
        targetPidSet.insert(op.targetPid);
    }

    auto isTargetPid = [&](int pid) -> bool {
        return bendAllParts || targetPidSet.count(pid) > 0;
    };

    // Gather nodes/elements (same pattern as applySqueeze)
    std::set<int> basePartNodeIds;
    std::set<int> basePartElemIds;
    for (const auto& [eid, elem] : baseMesh_.getElements()) {
        if (isTargetPid(elem.partId) && removedElementIds_.count(eid) == 0) {
            basePartElemIds.insert(eid);
            // 2차 솔리드는 중간절점까지 — 코너만 옮기면 중간절점이 제자리에 남아 요소가 찌그러졌다(2026-12-04 · D17 op 사례)
            baseMesh_.forEachElementNode(elem, [&](int nid) {
                if (removedNodeIds_.count(nid) == 0) basePartNodeIds.insert(nid);
            });
        }
    }

    std::map<int, size_t> addedNodeIndex;
    for (size_t i = 0; i < addedNodes_.size(); ++i) {
        addedNodeIndex[addedNodes_[i].id] = i;
    }

    std::set<int> addedPartElemIds;
    std::set<int> addedPartNodeIds;
    for (const auto& ae : addedElements_) {
        if (isTargetPid(ae.pid)) {
            addedPartElemIds.insert(ae.id);
            for (int nid : ae.nodeIds) {
                addedPartNodeIds.insert(nid);
            }
        }
    }

    std::set<int> allNodeIds = basePartNodeIds;
    allNodeIds.insert(addedPartNodeIds.begin(), addedPartNodeIds.end());
    int totalElements = static_cast<int>(basePartElemIds.size() + addedPartElemIds.size());

    if (allNodeIds.empty()) {
        std::string pidStr;
        if (bendAllParts) pidStr = "all";
        else for (int p : targetPidSet) { if (!pidStr.empty()) pidStr += ","; pidStr += std::to_string(p); }
        errorMessage_ = "Part(s) " + pidStr + " not found for bend";
        return false;
    }

    // Helper: get/set node position
    auto getNodePos = [&](int nid, double& x, double& y, double& z) -> bool {
        // Check modified positions first
        auto modIt = modifiedNodePositions_.find(nid);
        if (modIt != modifiedNodePositions_.end()) {
            x = modIt->second.x;
            y = modIt->second.y;
            z = modIt->second.z;
            return true;
        }
        auto it = addedNodeIndex.find(nid);
        if (it != addedNodeIndex.end()) {
            x = addedNodes_[it->second].x;
            y = addedNodes_[it->second].y;
            z = addedNodes_[it->second].z;
            return true;
        }
        const auto* node = baseMesh_.getNode(nid);
        if (!node) return false;
        x = node->position.x;
        y = node->position.y;
        z = node->position.z;
        return true;
    };

    auto getCoord = [](double x, double y, double z, int axis) -> double {
        if (axis == 0) return x;
        if (axis == 1) return y;
        return z;
    };

    // 3. Compute bounding box
    double bbMin[3] = { std::numeric_limits<double>::max(),
                        std::numeric_limits<double>::max(),
                        std::numeric_limits<double>::max() };
    double bbMax[3] = { std::numeric_limits<double>::lowest(),
                        std::numeric_limits<double>::lowest(),
                        std::numeric_limits<double>::lowest() };

    for (int nid : allNodeIds) {
        double x, y, z;
        if (!getNodePos(nid, x, y, z)) continue;
        double c[3] = {x, y, z};
        for (int a = 0; a < 3; a++) {
            if (c[a] < bbMin[a]) bbMin[a] = c[a];
            if (c[a] > bbMax[a]) bbMax[a] = c[a];
        }
    }

    double x1Min = bbMin[inAxis1], x1Max = bbMax[inAxis1];
    double x2Min = bbMin[inAxis2], x2Max = bbMax[inAxis2];
    double nMin  = bbMin[normalAxis], nMax = bbMax[normalAxis];
    double nMid  = (nMin + nMax) * 0.5;  // neutral surface
    double L1 = x1Max - x1Min;
    double L2 = x2Max - x2Min;

    if (L1 < 1e-12 || L2 < 1e-12) {
        errorMessage_ = "Bend target: zero extent in plane " + op.plane;
        return false;
    }

    // 4. Prepare deflection grid(s) based on source
    DeflectionGrid grid;          // Primary grid (or midplane for dat_pair)
    DeflectionGrid gridTop;       // Top surface (dat_pair only)
    DeflectionGrid gridBottom;    // Bottom surface (dat_pair only)
    bool useDatPair = (op.source == "dat_pair");

    if (op.source == "dat") {
        std::string datPath = resolvePath(op.datFile);
        noteInput(datPath, "dat_file");   // 쓰기 관문이 산출과 견준다(2026-11-07)
        if (!grid.loadFromFile(datPath)) {
            errorMessage_ = "Failed to load deflection grid: " + grid.getErrorMessage();
            return false;
        }
        grid.setRange(x1Min, x1Max, x2Min, x2Max);

    } else if (op.source == "dat_pair") {
        std::string topPath = resolvePath(op.datTop);
        std::string bottomPath = resolvePath(op.datBottom);
        noteInput(topPath, "dat_top");   // 쓰기 관문이 산출과 견준다(2026-11-07)
        noteInput(bottomPath, "dat_bottom");

        if (!gridTop.loadFromFile(topPath)) {
            errorMessage_ = "Failed to load top grid: " + gridTop.getErrorMessage();
            return false;
        }
        if (!gridBottom.loadFromFile(bottomPath)) {
            errorMessage_ = "Failed to load bottom grid: " + gridBottom.getErrorMessage();
            return false;
        }

        if (gridTop.getRows() != gridBottom.getRows() ||
            gridTop.getCols() != gridBottom.getCols()) {
            errorMessage_ = "Top and bottom grids must have same dimensions";
            return false;
        }

        gridTop.setRange(x1Min, x1Max, x2Min, x2Max);
        gridBottom.setRange(x1Min, x1Max, x2Min, x2Max);

        // Compute midplane grid for curvature
        int nR = gridTop.getRows();
        int nC = gridTop.getCols();
        double dx1 = L1 / (nC - 1);
        double dx2 = L2 / (nR - 1);

        std::vector<std::vector<double>> midData(nR, std::vector<double>(nC, 0.0));
        for (int r = 0; r < nR; r++) {
            for (int c = 0; c < nC; c++) {
                double x1 = x1Min + c * dx1;
                double x2 = x2Max - r * dx2;  // row 0 = x2Max
                double wTop = gridTop.getDeflection(x1, x2);
                double wBot = gridBottom.getDeflection(x1, x2);
                midData[r][c] = (wTop + wBot) * 0.5;
            }
        }
        grid.setData(midData);
        grid.setRange(x1Min, x1Max, x2Min, x2Max);

    } else if (op.source == "formula") {
        // Evaluate formula on a 101x101 grid
        const int gridRes = 101;
        FormulaEvaluator evaluator;
        evaluator.setVariable("L1", L1);
        evaluator.setVariable("L2", L2);

        std::vector<std::vector<double>> gridData(gridRes, std::vector<double>(gridRes, 0.0));

        try {
            for (int r = 0; r < gridRes; r++) {
                double x2 = x2Max - r * L2 / (gridRes - 1);  // row 0 = x2Max
                evaluator.setVariable("x2", x2 - x2Min);     // x2 relative to min
                for (int c = 0; c < gridRes; c++) {
                    double x1 = x1Min + c * L1 / (gridRes - 1);
                    evaluator.setVariable("x1", x1 - x1Min);  // x1 relative to min
                    gridData[r][c] = evaluator.evaluate(op.expression);
                }
            }
        } catch (const std::exception& e) {
            errorMessage_ = "Formula evaluation error: " + std::string(e.what());
            return false;
        }

        grid.setData(gridData);
        grid.setRange(x1Min, x1Max, x2Min, x2Max);
    }

    // 5. Compute bending stress BEFORE deformation (use original positions)
    bool hasYamlMat = (E > 0 && nu > 0 && nu < 0.5);

    auto getPartMaterial = [&](double& matE, double& matNu) {
        matE = 0; matNu = 0;
        if (hasYamlMat) {
            matE = E; matNu = nu;
        } else {
            // Use first target PID for material fallback
            int lookupPid = targetPidSet.empty() ? 0 : *targetPidSet.begin();
            auto partIt = baseMesh_.parts.find(lookupPid);
            if (partIt != baseMesh_.parts.end()) {
                const MaterialData* matData = baseMesh_.getMaterial(partIt->second.materialId);
                if (matData && matData->E > 0) {
                    matE = matData->E;
                    matNu = matData->nu;
                }
            }
        }
    };

    auto computeBendStress = [&](int eid, const int* nodeIds, int numNodes) {
        // Compute element centroid from ORIGINAL (pre-bend) positions
        double cx = 0, cy = 0, cz = 0;
        int validNodes = 0;
        for (int n = 0; n < numNodes; n++) {
            double nx, ny, nz;
            if (!getNodePos(nodeIds[n], nx, ny, nz)) continue;
            cx += nx; cy += ny; cz += nz;
            validNodes++;
        }
        if (validNodes == 0) return;
        cx /= validNodes; cy /= validNodes; cz /= validNodes;

        double cc[3] = {cx, cy, cz};
        double x1_c = cc[inAxis1];
        double x2_c = cc[inAxis2];
        double n_c  = cc[normalAxis];
        double d = n_c - nMid;

        // Get curvature at element center
        double k11, k22, k12;
        grid.getCurvature(x1_c, x2_c, k11, k22, k12);

        // Bending strain (plate theory)
        // strain_11 = -d * kappa_11, but kappa already has sign convention kappa = -d2w/dx2
        // so strain_11 = -d * kappa_11 = -d * (-d2w/dx1^2) = d * d2w/dx1^2
        // Actually with our sign convention kappa = -d2w/dx^2:
        //   eps = -d * kappa = -d * (-d2w/dx^2) = d * d2w/dx^2
        // This gives tension (+) on the side away from center of curvature, which is correct.
        double eps_11 = -d * k11;
        double eps_22 = -d * k22;
        double gamma_12 = -2.0 * d * k12;

        // Map local bending strain to global 6-component strain
        // inAxis1 → 11 direction, inAxis2 → 22 direction
        double eps[6] = {0, 0, 0, 0, 0, 0};  // xx, yy, zz, xy, yz, xz

        // Normal strains
        if (inAxis1 == 0) eps[0] = eps_11;       // xx
        else if (inAxis1 == 1) eps[1] = eps_11;   // yy
        else eps[2] = eps_11;                      // zz

        if (inAxis2 == 0) eps[0] = eps_22;
        else if (inAxis2 == 1) eps[1] = eps_22;
        else eps[2] = eps_22;

        // Shear strain: gamma_12 maps to the shear between inAxis1 and inAxis2
        if ((inAxis1 == 0 && inAxis2 == 1) || (inAxis1 == 1 && inAxis2 == 0))
            eps[3] = gamma_12;  // xy
        else if ((inAxis1 == 1 && inAxis2 == 2) || (inAxis1 == 2 && inAxis2 == 1))
            eps[4] = gamma_12;  // yz
        else
            eps[5] = gamma_12;  // xz

        StrainTensor strain(eps[0], eps[1], eps[2], eps[3], eps[4], eps[5]);

        // Material
        double matE, matNu;
        if (hasYamlMat) {
            matE = E; matNu = nu;
        } else {
            // Try element-specific material from base mesh
            const auto* elem = baseMesh_.getElement(eid);
            if (elem) {
                const MaterialData* matData = baseMesh_.getElementMaterial(*elem);
                if (matData && matData->E > 0) {
                    matE = matData->E;
                    matNu = matData->nu;
                } else {
                    getPartMaterial(matE, matNu);
                }
            } else {
                getPartMaterial(matE, matNu);
            }
        }
        if (matE <= 0) return;

        // Stress sign convention
        StressTensor stress;
        if (op.mode == "deform") {
            // Reverse stress (like squeeze): holds bent shape during DR
            StrainTensor reverseStrain = strain * (-1.0);
            stress = StressTensor::fromStrain(reverseStrain, matE, matNu);
        } else {
            // Forward stress: drives flat→bent during DR
            stress = StressTensor::fromStrain(strain, matE, matNu);
        }

        ElementResult er;
        er.elementId = eid;
        er.stress = stress;
        er.strain = strain;
        er.isValid = true;
        er.vonMisesStress = stress.vonMises();
        er.vonMisesStrain = strain.vonMisesStrain();
        accumulatedResults_.push_back(er);
    };

    // 5a. Base model elements
    for (int eid : basePartElemIds) {
        const auto* elem = baseMesh_.getElement(eid);
        if (!elem) continue;
        computeBendStress(eid, elem->nodeIds.data(), Element::NUM_NODES);
    }

    // 5b. Added elements
    for (const auto& ae : addedElements_) {
        if (isTargetPid(ae.pid)) {
            computeBendStress(ae.id, ae.nodeIds.data(), 8);
        }
    }

    // 6. Apply node displacements AFTER stress computation (deform mode only)
    if (op.mode == "deform") {
        for (int nid : allNodeIds) {
            double x, y, z;
            if (!getNodePos(nid, x, y, z)) continue;

            double c[3] = {x, y, z};
            double x1_coord = c[inAxis1];
            double x2_coord = c[inAxis2];
            double n_coord = c[normalAxis];
            double d = n_coord - nMid;

            double w, dw_dx1, dw_dx2;
            if (useDatPair) {
                double thickness = nMax - nMin;
                double t_frac = (thickness > 1e-12) ? (n_coord - nMin) / thickness : 0.5;
                double wTop = gridTop.getDeflection(x1_coord, x2_coord);
                double wBot = gridBottom.getDeflection(x1_coord, x2_coord);
                w = wBot * (1.0 - t_frac) + wTop * t_frac;
                grid.getSlope(x1_coord, x2_coord, dw_dx1, dw_dx2);
            } else {
                w = grid.getDeflection(x1_coord, x2_coord);
                grid.getSlope(x1_coord, x2_coord, dw_dx1, dw_dx2);
            }

            double delta[3] = {0, 0, 0};
            delta[normalAxis] = w;
            delta[inAxis1]    = -d * dw_dx1;
            delta[inAxis2]    = -d * dw_dx2;

            double newX = x + delta[0];
            double newY = y + delta[1];
            double newZ = z + delta[2];

            auto it = addedNodeIndex.find(nid);
            if (it != addedNodeIndex.end()) {
                addedNodes_[it->second].x = newX;
                addedNodes_[it->second].y = newY;
                addedNodes_[it->second].z = newZ;
            } else {
                modifiedNodePositions_[nid] = Vector3D(newX, newY, newZ);
            }
        }
    }

    bentParts_++;

    std::string planeName;
    if (op.plane == "xy") planeName = "XY";
    else if (op.plane == "yz") planeName = "YZ";
    else planeName = "ZX";

    std::ostringstream msg;
    msg << "  Bend Part ";
    if (bendAllParts) msg << "ALL";
    else if (targetPidSet.size() > 1) {
        bool first = true;
        for (int p : targetPidSet) { if (!first) msg << ","; msg << p; first = false; }
    } else msg << *targetPidSet.begin();
    msg << " (" << planeName << " plane, " << op.mode << ", " << op.source << "): "
        << allNodeIds.size() << " nodes, " << totalElements << " elements";
    infoMessages.push_back(msg.str());

    return true;
}

// 비유한 값(nan/inf) 그물 — 단독 명령(standalone_ops.cpp)과 같은 규칙을 쓰되 '쓰기 전' 에 본다.
// 덱 본문은 writeOutput 안에서 ostringstream 으로 다 만들어진 뒤에야 파일로 나가므로, 그 문자열을
// 그대로 훑으면 기존 파일을 망가뜨리지 않고 막을 수 있다. 숫자만 들어가는 블록(*NODE·*ELEMENT·
// *INITIAL)만 본다 — 제목 줄이 있는 키워드는 'Nan...' 같은 이름을 값으로 오해할 수 있다.
static bool ma_textHasNonFinite(const std::string& text, const std::string& label, std::string& where) {
    std::istringstream src(text);
    bool numericBlock = false;
    int lineNo = 0;
    std::string ln;
    while (std::getline(src, ln)) {
        ++lineNo;
        if (!ln.empty() && ln.back() == '\r') ln.pop_back();
        if (!ln.empty() && ln[0] == '*') {
            numericBlock = (ln.compare(0, 5, "*NODE") == 0 ||
                            ln.compare(0, 8, "*ELEMENT") == 0 ||
                            ln.compare(0, 8, "*INITIAL") == 0);
            continue;
        }
        if (!numericBlock || ln.empty() || ln[0] == '$') continue;
        // 숫자 줄에는 nan/inf 의 글자가 없다 — 빠른 걸러내기(큰 덱에서 줄마다 strtod 하지 않도록)
        if (ln.find_first_of("nNiI") == std::string::npos) continue;
        // 고정 칸 서식에서는 음수 값이 앞 칸과 공백 없이 붙는다(*INITIAL_STRESS_* 의 setw(10) 에서
        // '-0.000e+00' 이 딱 10글자다) — 공백으로 끊으면 '-nan-0.000e+00' 이 한 토큰이 돼 놓친다.
        // 칸이 시작될 수 있는 자리마다 직접 수를 읽는다: 줄 처음, 공백 뒤, 그리고 숫자 바로 뒤의 부호.
        for (size_t i = 0; i < ln.size(); ++i) {
            if (std::isspace((unsigned char)ln[i])) continue;
            bool fieldStart = (i == 0) ||
                              std::isspace((unsigned char)ln[i-1]) ||
                              (std::isdigit((unsigned char)ln[i-1]) && (ln[i] == '-' || ln[i] == '+'));
            if (!fieldStart) continue;
            const char* begin = ln.c_str() + i;
            char* end = nullptr;
            double v = std::strtod(begin, &end);
            if (end == begin || std::isfinite(v)) continue;
            // 'nano' 같은 이름을 값으로 오해하지 않는다 — 읽은 수 뒤가 글자면 칸이 아니다
            if (*end != '\0' && (std::isalpha((unsigned char)*end) || *end == '_')) continue;
            where = label + ":" + std::to_string(lineNo) + " '" +
                    ln.substr(i, (size_t)(end - begin)) + "'";
            return true;
        }
    }
    return false;
}

// dynain 은 DynainWriter 가 직접 파일로 쓰는 갈래가 있어 문자열을 훑을 수 없다. 원본 값을 본다.
static bool ma_resultsHaveNonFinite(const std::vector<ElementResult>& results) {
    auto badTensor = [](const auto& t) {
        return !std::isfinite(t.xx) || !std::isfinite(t.yy) || !std::isfinite(t.zz) ||
               !std::isfinite(t.xy) || !std::isfinite(t.yz) || !std::isfinite(t.xz);
    };
    for (const auto& er : results) {
        if (!er.isValid) continue;
        if (badTensor(er.stress) || badTensor(er.strain)) return true;
        for (const auto& t : er.ipStress) if (badTensor(t)) return true;
        if (er.isShell && (badTensor(er.stressTop) || badTensor(er.stressBottom) ||
                           !std::isfinite(er.epsTop) || !std::isfinite(er.epsBottom))) return true;
    }
    return false;
}

// 덱 파일을 다 썼나 — 쓰기 · 비우기 · 닫기 어디서든 실패하면(디스크 참 · 파일 크기 상한 · EIO) 「경로 (strerror)」 를 돌려주고 공용
// 기록에 남긴다(여섯째 검토 S2 — `outFile << …; close()` 를 보지 않아 잘린 덱을 rc 0 으로 냈다)
static bool finishDeckFile(std::ofstream& f, const std::string& path, std::string& why) {
    return deck_write::finish(f, path, &why);   // 공용 자리로 옮겼다(3차 4판 L-18 — 덱 아닌 쓰기도 같이 쓴다)
}

std::string ModelAssembler::strictNoWriteRefusal(std::vector<std::string>& listing) const {
    listing.clear();
    if (!strictNoWrite_ || pidRefPolicy_ == "warn") return std::string();
    size_t left = 0;   // writeOutput 끝의 rc 판정과 같은 셈 — maybe 는 넣지 않는다
    for (const auto& f : pidRefFindings_)
        if (f.grade != "moved" && f.grade != "maybe") ++left;
    if (left == 0) return std::string();
    std::istringstream bs(buildPidRefHeaderBlock());
    for (std::string ln; std::getline(bs, ln);) listing.push_back(ln);
    return "--strict-no-write — restack/merge 가 비운 PID·지운 요소·지운 노드를 아직 가리키는 자리가 " + std::to_string(left) +
           " 건 남아 덱 · dynain · IGA 를 하나도 쓰지 않았습니다(목록은 위 $ KOOREMAPPER-PIDREF 줄 · 덱을 쓰고 rc 1 로 끝내려면 플래그를 빼고, "
           "알고도 넘기려면 pid_refs: warn)";
}

bool ModelAssembler::writeOutput(const std::string& outputPrefix) {
    std::string outputFile = outputPrefix + ".k";
    std::string dynainFile = outputPrefix + ".dynain";

    // `--strict-no-write`(D18) — 파일을 하나라도 열기 전에 거절한다. 목록은 부르는 쪽이 strictNoWriteRefusal 로 먼저 내지만, 놓친 길이
    //   있어도 덱이 나가지 않게 여기서도 막는다
    {
        std::vector<std::string> listing;
        const std::string why = strictNoWriteRefusal(listing);
        if (!why.empty()) {
            errorMessage_ = why;
            return false;
        }
    }

    // ★쓰기 관문(2026-11-07 · 헤더의 `noteInput` 주석) — 파일을 하나라도 열기 **전에** 이번에 쓸 파일 전부(덱 · dynain · IGA ·
    //   부르는 쪽이 적은 곁 파일)를 읽은 파일(모델 · 인클루드 닫힘 · apply* 와 부르는 쪽이 적은 입력 · 명령줄 설정)과 견준다.
    //   in-place 를 허락한 op(assemble — 매뉴얼에 적힌 쓰임)이면 **덱 산출만** 주 덱 그 자체여도 된다(다 읽은 뒤 쓴다).
    {
        std::vector<std::string> side;
        if (!accumulatedResults_.empty() && !dynainEmbed_) side.push_back(dynainFile);
        for (const auto& igaf : igaFiles_) side.push_back(igaf.fullpath);
        side.insert(side.end(), plannedWrites_.begin(), plannedWrites_.end());
        std::vector<output_guard::Input> deckReads;
        for (const auto& in : guardInputs_) {
            if (!(inPlaceAllowed_ && in.role == "model" && include_closure::sameFile(in.path, baseModelPath_))) deckReads.push_back(in);
            else deckReads.push_back({"", in.role, in.includeNames});   // in-place 는 경로만 뺀다 — 인클루드 이름 자리는 그대로 본다(L-06)
        }
        std::vector<std::string> all{outputFile};
        all.insert(all.end(), side.begin(), side.end());
        std::string why;
        if (output_guard::findClash(all, deckReads, why) || output_guard::findClash(side, guardInputs_, why)) {
            errorMessage_ = why + " — 출력 파일을 쓰지 않았습니다: " + outputFile +
                            " / an output is the same file as an input or another output; nothing written" + midRunLeftover();
            return false;
        }
    }

    // Get dynain basename for *INCLUDE
    std::string dynainBasename = dynainFile;
    size_t slashPos = dynainBasename.find_last_of("/\\");
    if (slashPos != std::string::npos) {
        dynainBasename = dynainBasename.substr(slashPos + 1);
    }

    // Pre-scan: detect existing DR-related keywords
    bool hasDR = false;
    bool hasTermination = false;
    if (dynamicRelaxation_) {
        for (const auto& rawLine : rawLines_) {
            if (!deckscan::isKeywordLine(rawLine)) continue;   // 1열 규칙(리더와 같다)
            std::string upper = rawLine;
            std::transform(upper.begin(), upper.end(), upper.begin(), [](unsigned char c){ return (char)std::toupper(c); });
            if (upper.substr(0, 32) == "*CONTROL_DYNAMIC_RELAXATION") hasDR = true;
            if (upper.substr(0, 22) == "*CONTROL_TERMINATION") hasTermination = true;
        }
    }

    // Merge stress results: same element from multiple operations → sum stresses
    if (accumulatedResults_.size() > 1) {
        std::map<int, ElementResult> merged;
        for (const auto& er : accumulatedResults_) {
            if (!er.isValid) continue;
            auto it = merged.find(er.elementId);
            if (it != merged.end()) {
                // 적분점마다 쓴 쪽이 있으면 점마다 더한다 — 한 점(NINT 1)인 쪽은 그 값을 모든 점에 고르게 더한다(2026-12-03)
                if (!er.ipStress.empty() || !it->second.ipStress.empty()) {
                    auto& acc = it->second.ipStress;
                    const size_t n = acc.empty() ? er.ipStress.size() : acc.size();
                    if (acc.empty()) acc.assign(n, it->second.stress);
                    for (size_t k = 0; k < n; ++k) acc[k] += er.ipStress.empty() ? er.stress : er.ipStress[k];
                }
                it->second.stress += er.stress;
                it->second.strain += er.strain;
                if (er.isShell) {
                    it->second.isShell = true;
                    it->second.shellThickness = er.shellThickness;
                    it->second.stressTop += er.stressTop;
                    it->second.stressBottom += er.stressBottom;
                    it->second.epsTop = std::max(it->second.epsTop, er.epsTop);
                    it->second.epsBottom = std::max(it->second.epsBottom, er.epsBottom);
                }
                it->second.vonMisesStress = it->second.stress.vonMises();
                it->second.vonMisesStrain = it->second.strain.vonMisesStrain();
            } else {
                merged[er.elementId] = er;
            }
        }
        // Replace with merged results
        accumulatedResults_.clear();
        accumulatedResults_.reserve(merged.size());
        for (auto& [eid, er] : merged) {
            accumulatedResults_.push_back(std::move(er));
        }
    }

    // Process raw lines
    std::ostringstream output;

    enum class Section { NONE, NODE, ELEMENT, SHELL_ELEMENT, TSHELL_ELEMENT };
    Section currentSection = Section::NONE;
    bool nodesInserted = false;
    bool elementsInserted = false;
    bool shellElementsHandled = false;     // track shell element section processing
    bool skippingReplacedSection = false;  // for skipping old TERMINATION data
    bool inSectionSolid = false;           // tracking *SECTION_SOLID for the PERI swap(disconnect full)
    int sectionSolidDataLine = 0;          // data line counter within *SECTION_SOLID
    bool skipSectionSolidPeri = false;     // true when skipping SECTION_SOLID to be replaced by PERI
    // 요소 카드 경계는 어림짐작이 아니라 색인(ecBuildIndex)이 정한다 — 키워드 옵션과
    // *SECTION_SOLID ELFORM 으로 카드 줄 수를 확정하고, 그 줄들을 통째로 지우거나 통째로 내보낸다.
    bool elementTwoLineFormat = false;     // 지금 섹션의 카드가 두 줄 이상인가(새 층을 어디에 쓸지 정한다)
    bool dropCurrentCard = false;          // 지금 카드의 나머지 줄을 버려야 하나
    // ★셸 `_DOF`(2026-12-04 · 변형 요소 물려주기 규칙) — 차수를 바꿔도(quad8 · tria6 올림 · 셸 내림) 같은 요소라 Card 5(NS1-NS4)를 그대로
    //   둔다. 예전엔 카드의 나머지 줄을 버려 `*ELEMENT_SHELL_DOF` 키워드에 Card 5 가 없는 덱(다음 요소의 Card 1 을 NS 로 읽는다)을 rc 0 으로 냈다
    bool shellBlockDof = false;
    bool tshellElementsInserted = false;   // 새 tshell 층을 이미 썼나(솔리드와 따로 센다)
    bool endInsertsDone = false;           // *END 앞 덧붙임(셸 · 키워드 블록 · dynain · IGA · DR)을 이미 썼나 — 첫 *END 앞에만

    const ElemCardIndex eidx = ecBuildIndex(rawLines_);
    // ★섹션 ELFORM 을 고쳐 쓸 줄(2026-12-04 · 사용자 결정 「열셋 모두 고친다」 F1) — 묶음마다 Card 1 을 정본 카드 묶음 가르기
    //   (cur_sectionBlocks — 섹션 훑기 · 묶음째 지우기와 같은 가르기)로 찾는다: `_TITLE` 이면 묶음마다 오는 제목 줄을 건너고(Vol_I *SECTION
    //   「An additional option TITLE … an addition line is read for each section」) 한 블록에 쌓인 묶음도 저마다. 예전엔 맨 *SECTION_SOLID ·
    //   *SECTION_SHELL 블록의 첫 데이터 줄만 보아 `_TITLE` 섹션(말뭉치 *SECTION_SOLID_TITLE 177 · *SECTION_SHELL_TITLE 27 덱)의 ELFORM 을
    //   그대로 두고 「ELFORM -> 23」 · 「changed to 2」 라고 말했다(rc 0 — hex20 은 8 절점 ELFORM 의 섹션에 20 절점 카드를 써 깨진 덱)
    std::unordered_map<size_t, std::pair<bool, int>> sectionCard1;   // 줄 → (솔리드 섹션인가, SECID)
    std::unordered_map<size_t, int> sectionCard1Width;                // 줄 → 그 블록의 칸 폭(10 · 20)
    if (!solidSectionElforms_.empty() || !shellSectionElforms_.empty()) {
        for (const auto& blk : cur_sectionBlocks(rawLines_)) {
            const bool title = blk.kw.size() > 6 && blk.kw.compare(blk.kw.size() - 6, 6, "_TITLE") == 0;
            const std::string base = title ? blk.kw.substr(0, blk.kw.size() - 6) : blk.kw;
            if (base != "*SECTION_SOLID" && base != "*SECTION_SHELL") continue;   // 옵션 섹션(EFG · SPG · MISC · PERI …)은 예전처럼 두지 않는다
            for (const auto& st : blk.sets) {
                sectionCard1[blk.rows[st.a + blk.t]] = {base == "*SECTION_SOLID", st.id};
                sectionCard1Width[blk.rows[st.a + blk.t]] = blk.w;
            }
        }
    }
    std::unordered_map<size_t, std::string> variantLineReplace;   // 옵션 변형 카드의 절점 줄 → 새 줄(disconnect · D17)
    std::unordered_set<size_t> variantLineDrop;                    // 차수를 내린 변형 카드의 남는 절점 줄(2026-12-04)
    struct MovedCard { int eid, pid; std::vector<int> nodes; };
    std::vector<MovedCard> orderMoved;   // 키워드가 바뀐 변형 카드(변환 옵션 · 절점 수 옵션을 뗐다) — 끝에서 맨 *ELEMENT_SOLID 로
    // ★지은 2차 솔리드(2차 offset — addedSolidAllNodes_ · 2026-12-04)는 제 *ELEMENT_SOLID 블록에 두 줄 꼴(EID PID / N1-N10 / N11-N20)로 —
    //   한 줄 꼴 블록에 섞지 않는다(카드 줄 수는 그 PID 의 ELFORM 23 이 정한다)
    // ★쪼갠 자식이 물려받은 변형(addedVariantFrom_ — 2026-12-04 · 변형 요소 물려주기 규칙) — 부모의 키워드 블록에 부모의 덧카드째. 솔리드는
    //   Card 1(EID PID) + 절점 줄(여덟 칸 — 사면체는 N4 를 겹친다) · 셸은 Card 1(EID PID N1-N4) 뒤에 덧카드(ORTHO 의 A · D · COMPOSITE 층)
    const int variantDeckFw = deckFieldWidth(rawLines_);
    auto writeAddedVariants = [&]() {
        if (!orderMoved.empty()) {   // 차수를 바꾸며 키워드를 뗀 변형 카드 — 두 줄 꼴(EID PID / 절점 열 칸씩)
            output << "*ELEMENT_SOLID\n";
            for (const auto& m : orderMoved) {
                output << std::setw(variantDeckFw) << m.eid << std::setw(variantDeckFw) << m.pid << "\n";
                for (size_t k = 0; k < m.nodes.size(); ++k) {
                    output << std::setw(variantDeckFw) << m.nodes[k];
                    if (k % 10 == 9 || k + 1 == m.nodes.size()) output << "\n";
                }
            }
        }
        std::map<std::pair<int, int>, std::vector<std::pair<int, int>>> groups;   // (키워드 차례, 폭) → (자식, 부모)
        auto collect = [&](int child) {
            auto it = addedVariantFrom_.find(child);
            if (it == addedVariantFrom_.end()) return;
            const auto* v = baseMesh_.variantOf(it->second);
            if (!v || v->kw < 0 || static_cast<size_t>(v->kw) >= baseMesh_.variantKeywords.size()) return;
            groups[{v->kw, v->fw}].push_back({child, it->second});
        };
        for (const auto& ae : addedElements_) if (!removedElementIds_.count(ae.id)) collect(ae.id);
        for (const auto& se : addedShellElements_) if (!removedElementIds_.count(se.id)) collect(se.id);
        std::unordered_map<int, const AddedElement*> solidOf;
        std::unordered_map<int, const AddedShellElement*> shellOf;
        for (const auto& ae : addedElements_) solidOf[ae.id] = &ae;
        for (const auto& se : addedShellElements_) shellOf[se.id] = &se;
        for (const auto& [key, kids] : groups) {
            const int fw = key.second;
            output << baseMesh_.variantKeywords[static_cast<size_t>(key.first)];
            if (fw != variantDeckFw) output << (fw >= 20 ? " +" : fw == 10 ? " %" : " -");
            output << "\n";
            for (const auto& [child, parent] : kids) {
                const auto* v = baseMesh_.variantOf(parent);
                if (auto a = solidOf.find(child); a != solidOf.end()) {
                    const AddedElement& e = *a->second;
                    output << std::setw(fw) << e.id << std::setw(fw) << e.pid << "\n";
                    for (int k = 0; k < 8; ++k) output << std::setw(fw) << (e.type == ElementType::TET4 && k > 3 ? e.nodeIds[3] : e.nodeIds[static_cast<size_t>(k)]);
                    output << "\n";
                } else if (auto b = shellOf.find(child); b != shellOf.end()) {
                    const AddedShellElement& e = *b->second;
                    output << std::setw(fw) << e.id << std::setw(fw) << e.pid;
                    for (int k = 0; k < 4; ++k) output << std::setw(fw) << e.nodeIds[static_cast<size_t>(k)];
                    output << "\n";
                } else continue;
                for (const auto& x : v->extra) output << x << "\n";
            }
        }
    };
    auto writeAddedSecondOrder = [&](int fw) {
        bool opened = false;
        for (const auto& ae : addedElements_) {
            auto it = addedSolidAllNodes_.find(ae.id);
            if (ae.isTshell || it == addedSolidAllNodes_.end() || it->second.size() != 20) continue;
            if (!opened) { output << "*ELEMENT_SOLID\n"; opened = true; }
            std::array<int, 20> n20{};
            for (size_t k = 0; k < 20; ++k) n20[k] = it->second[k];
            output << formatHex20ElementLine(ae.id, ae.pid, n20, fw) << "\n";
        }
    };

    // 새 노드·새 요소를 덱과 같은 칸 폭으로 쓴다. 8 칸으로 못박으면 i10 덱에서 새 층이
    // 통째로 다른 값으로 읽힌다(Vol_I 19342-19360) — 현장 사고와 같은 모양이다.
    const int deckFw = deckFieldWidth(rawLines_);
    int curSecFw = deckFw;                 // 지금 섹션의 칸 폭(키워드 접미사가 덮어쓴다)
    if (deckFw >= 20 && (!addedNodes_.empty() || !addedElements_.empty() ||
                         !addedShellElements_.empty() || !removedElementIds_.empty())) {
        // long 포맷(20 칸)은 *PART·*SECTION·*MAT 카드도 20 칸이라 이 쓰기 경로 전체가
        // 달라진다. 반쯤 맞는 덱을 내보내는 대신 거절한다(Vol_I 19305-19312).
        errorMessage_ =
            "long 포맷 덱(*KEYWORD long=y)입니다 — 요소·노드를 더하거나 지우는 op 는 이 덱의"
            " 20 칸 서식을 확정하지 못했습니다. 표준(8 칸) 또는 i10 덱으로 주세요"
            " — 출력 파일을 쓰지 않았습니다: " + outputPrefix +
            " / long format deck is not supported by element/node editing ops";
        return false;
    }

    // ★원본에 `*KEYWORD` 가 없으면 맨 앞에 넣는다. 매뉴얼이 「*KEYWORD 가 **첫 카드**가
    //   아니면 옛 structured 입력으로 읽는다」고 못박았다(Vol_I 18086-18087, 18566-18568).
    //   그 덱은 해석에 바로 못 쓴다 — `squeeze` 가 예전에 걸렸던 모양 그대로다
    //   (`squeeze_assemble.cpp:217` 주석). 있는 덱 **앞에** 끼우지 않는 이유는
    //   `deckFieldWidth` 가 첫 `*KEYWORD` 에서 멈추기 때문이다 — 맨 `*KEYWORD` 를 앞세우면
    //   `I10=Y` 덱이 8칸으로 읽힌다. 없는 덱은 지금도 8 이라 폭은 안 움직인다.
    if (!hasKeywordCard(rawLines_)) output << "*KEYWORD\n";

    for (size_t i = 0; i < rawLines_.size(); ++i) {
        const std::string& line = rawLines_[i];
        std::string trimmed = line;
        size_t start = trimmed.find_first_not_of(" \t");
        if (start != std::string::npos) {
            trimmed = trimmed.substr(start);
        } else {
            trimmed = "";
        }

        // Skip old section data (comment + data lines) until next keyword
        if (skippingReplacedSection) {
            if (deckscan::isKeywordLine(line)) {   // 1열 규칙(리더와 같다)
                skippingReplacedSection = false;
                // Fall through to process this keyword line normally
            } else {
                continue;  // Skip comment and data lines of replaced section
            }
        }

        // Detect keyword transitions — 1열 규칙(리더와 같다 — 들여쓴 「  *END」 · 「  *NODE」(`*COMMENT` 글 속)는 앞 블록의 데이터다 · 2026-11-08)
        if (deckscan::isKeywordLine(line)) {
            // Before leaving current section, insert added content
            if (currentSection == Section::NODE && !nodesInserted) {
                for (const auto& an : addedNodes_) {
                    output << formatNodeLine(an.id, an.x, an.y, an.z, curSecFw) << "\n";
                }
                nodesInserted = true;
            }
            if (currentSection == Section::ELEMENT && !elementsInserted) {
                // Only insert non-tshell (solid) elements here; tshell go before *END
                // 두 줄 포맷 섹션에 한 줄 포맷을 섞으면 두 줄 리더가 새 요소의 절반을 노드 줄로
                // 읽어 요소가 통째로 사라진다 — 표준 한 줄 포맷 *ELEMENT_SOLID 섹션을 새로 열어 쓴다.
                bool anySolidAdded = false;
                for (const auto& ae : addedElements_)
                    if (!ae.isTshell && !addedSolidAllNodes_.count(ae.id) && !addedVariantFrom_.count(ae.id)) { anySolidAdded = true; break; }
                // 새로 여는 섹션은 접미사가 없다 → 덱 기본 폭으로 쓴다.
                const int addFw = (anySolidAdded && elementTwoLineFormat) ? deckFw : curSecFw;
                if (anySolidAdded && elementTwoLineFormat) output << "*ELEMENT_SOLID\n";
                for (const auto& ae : addedElements_) {
                    if (!ae.isTshell && !addedSolidAllNodes_.count(ae.id) && !addedVariantFrom_.count(ae.id)) output << formatElementLine(ae, addFw) << "\n";
                }
                writeAddedSecondOrder(addFw);
                elementsInserted = true;
            }
            dropCurrentCard = false;
            // 이 키워드가 여는 섹션의 칸 폭(접미사 '%','+','-' 가 덱 기본값을 덮어쓴다).
            // 위 삽입 블록은 '떠나는 섹션' 의 폭으로 이미 썼다 — 그래서 여기서 갱신한다.
            curSecFw = keywordFieldWidth(trimmed, deckFw);

            // Detect section type
            std::string upper = trimmed;
            std::transform(upper.begin(), upper.end(), upper.begin(), [](unsigned char c){ return (char)std::toupper(c); });

            // Handle *CONTROL_TERMINATION replacement for DR
            if (dynamicRelaxation_ && hasTermination &&
                upper.substr(0, 20) == "*CONTROL_TERMINATION") {
                // Replace with DR-compatible termination (endtim=0 for DR-only) — 접미사 없는 키워드라 덱 폭으로 쓴다
                std::vector<std::string> term = {"*CONTROL_TERMINATION",
                    "$#  endtim    endcyc     dtmin    endeng    endmas     nosol",
                    "       0.0         0       0.0       0.0   1.0E+20         0"};
                widenGeneratedCards(term, deckFw);
                for (const auto& x : term) output << x << "\n";
                skippingReplacedSection = true;
                currentSection = Section::NONE;
                continue;
            }

            // Track *SECTION_SOLID for the PERI swap(ELFORM 고쳐 쓰기는 sectionCard1 — `_TITLE` · 쌓인 묶음까지)
            if (upper.find("*SECTION_SOLID") == 0 && upper.find("*SECTION_SOLID_") == std::string::npos) {
                inSectionSolid = true;
                sectionSolidDataLine = 0;
                skipSectionSolidPeri = false;
                // Peridynamics: lookahead to check SECID and replace keyword line
                if (!periSectionIds_.empty()) {
                    for (size_t j = i + 1; j < rawLines_.size(); ++j) {
                        const std::string& nxt = rawLines_[j];
                        if (isCommentLine(nxt) || nxt.find_first_not_of(" \t") == std::string::npos) continue;
                        if (!nxt.empty() && nxt[0] == '*') break;
                        try {
                            int secId = std::stoi(nxt.substr(0, 10));
                            if (periSectionIds_.count(secId)) {
                                skipSectionSolidPeri = true;
                                goto continueMainLoop;  // Skip *SECTION_SOLID keyword line entirely
                            }
                        } catch (...) {}
                        break;
                    }
                }
            } else if (inSectionSolid && deckscan::isKeywordLine(line)) {
                inSectionSolid = false;
                skipSectionSolidPeri = false;
            }

            if (upper.substr(0, 5) == "*NODE") {
                currentSection = Section::NODE;
            } else if (upper.substr(0, 14) == "*ELEMENT_SOLID") {
                currentSection = Section::ELEMENT;
                // 헤더 꼬리글("(ten nodes format)")은 매뉴얼에 없는 관행이라 힌트로만 쓴다 —
                // 실제 판정은 색인이 한 카드 줄 수다(아래에서 span>1 이면 두 줄 이상으로 본다).
                elementTwoLineFormat = (upper.find("TEN NODE") != std::string::npos);
            } else if (upper.find("*ELEMENT_TSHELL") == 0) {
                // 리더는 *ELEMENT_TSHELL 을 솔리드와 같은 칸(두 줄 포맷 포함)으로 읽는데
                // 출력에서는 어느 섹션도 아니어서 지운 요소가 그대로 남아 있었다 —
                // 원 파트 요소와 새 층이 같은 자리에 겹쳐 질량이 두 배인 덱이 나갔다.
                currentSection = Section::TSHELL_ELEMENT;
                elementTwoLineFormat = (upper.find("TEN NODE") != std::string::npos);
            } else if (upper.find("*ELEMENT_SHELL") == 0) {
                currentSection = Section::SHELL_ELEMENT;
                shellElementsHandled = true;
                { std::istringstream ks(upper); std::string k0; ks >> k0; shellBlockDof = (k0 == "*ELEMENT_SHELL_DOF"); }
            } else if (upper.substr(0, 4) == "*END") {
                currentSection = Section::NONE;
                // ★덧붙일 것은 주 덱의 **첫** *END 앞에만 넣는다 — LS-DYNA 는 첫 *END 에서 읽기를 멈춘다. *END 가 둘 이상인 덱에서 *END 마다
                //   다시 넣어 같은 카드(셸 요소 · 섹션 · 조각 …)가 두 벌 생겼다(2026-11-07 적대적 검토 #6 — apply_carryover_plan 의 새 셸 섹션)
                if (endInsertsDone) {
                    output << line << "\n";
                    continue;
                }
                endInsertsDone = true;

                // Insert remaining additions if not yet done
                if (!nodesInserted) {
                    // 더할 노드가 없으면 키워드도 쓰지 않는다. 주 덱에 `*NODE` 가 없는 마스터 덱(메시가
                    // 인클루드에 있다)에 빈 `*NODE` 가 끼어, 무편집 산출이 입력과 달랐다 — 실사용 인클루드
                    // 덱 88장 중 84장(2026-10-16). 요소 쪽은 이미 「더할 것이 있을 때만」 쓴다.
                    if (!addedNodes_.empty()) {
                        output << "*NODE\n";
                        for (const auto& an : addedNodes_) {
                            output << formatNodeLine(an.id, an.x, an.y, an.z, curSecFw) << "\n";
                        }
                    }
                    nodesInserted = true;
                }
                if (!elementsInserted || !tshellElementsInserted) {
                    // Separate solid vs tshell elements
                    bool hasSolid = false, hasTshell = false;
                    for (const auto& ae : addedElements_) {
                        if (ae.isTshell) hasTshell = true;
                        else hasSolid = true;
                    }
                    if (hasSolid && !elementsInserted) {
                        bool linear = false;
                        for (const auto& ae : addedElements_)
                            linear = linear || (!ae.isTshell && !addedSolidAllNodes_.count(ae.id) && !addedVariantFrom_.count(ae.id));
                        if (linear) output << "*ELEMENT_SOLID\n";
                        for (const auto& ae : addedElements_) {
                            if (!ae.isTshell && !addedSolidAllNodes_.count(ae.id) && !addedVariantFrom_.count(ae.id))
                                output << formatElementLine(ae, curSecFw) << "\n";
                        }
                        writeAddedSecondOrder(curSecFw);
                    }
                    if (hasTshell && !tshellElementsInserted) {
                        output << "*ELEMENT_TSHELL\n";
                        for (const auto& ae : addedElements_) {
                            if (ae.isTshell) output << formatElementLine(ae, curSecFw) << "\n";
                        }
                    }
                    if (!hasSolid && !hasTshell && !addedElements_.empty() && !elementsInserted) {
                        output << "*ELEMENT_SOLID\n";
                        for (const auto& ae : addedElements_) {
                            output << formatElementLine(ae, curSecFw) << "\n";
                        }
                    }
                    elementsInserted = true;
                    tshellElementsInserted = true;
                }

                // Insert shell elements if any
                {
                    bool anyShell = false;
                    for (const auto& se : addedShellElements_) anyShell = anyShell || !addedVariantFrom_.count(se.id);
                    if (anyShell) output << "*ELEMENT_SHELL\n";
                    for (const auto& se : addedShellElements_) {
                        if (!addedVariantFrom_.count(se.id)) output << formatShellElementLine(se, curSecFw) << "\n";
                    }
                }
                writeAddedVariants();

                // Insert keyword blocks (MAT/SECTION/PART from restack)
                for (const auto& block0 : addedKeywordBlocks_) {
                    // LONG(20 칸) 덱이면 표준 폭으로 지은 새 카드를 넓힌다 — insertBeforeFirstEnd 와 같은 규칙(2026-11-22)
                    std::string block = block0;
                    if (deckFw >= 20) {
                        std::vector<std::string> bl;
                        std::istringstream bs(block0);
                        for (std::string x; std::getline(bs, x);) bl.push_back(x);
                        widenGeneratedCards(bl, deckFw);
                        block.clear();
                        for (const auto& x : bl) block += x + "\n";
                    }
                    output << block;
                    // 블록은 줄 단위로 끝나야 한다 — YAML 블록에서 온 재질 카드는 끝 줄바꿈이 없어
                    // 뒤 키워드가 같은 줄에 붙었다('0.25*END' → *END 없음, '30.0*PART')
                    if (!block.empty() && block.back() != '\n') output << '\n';
                }

                // Insert dynain before *END
                if (!accumulatedResults_.empty()) {
                    if (dynainEmbed_) {
                        std::ostringstream emb;   // 표준 폭으로 지어 LONG 덱이면 넓힌다
                        // Separate solid and shell results
                        std::vector<const ElementResult*> solidResults, shellResults;
                        for (const auto& er : accumulatedResults_) {
                            if (!er.isValid) continue;
                            if (er.isShell) shellResults.push_back(&er);
                            else solidResults.push_back(&er);
                        }

                        // Embed *INITIAL_STRESS_SOLID for solid elements
                        if (!solidResults.empty()) {
                            emb << "*INITIAL_STRESS_SOLID\n";
                            bool firstElem = true;
                            emb << std::scientific << std::setprecision(3);
                            for (const auto* er : solidResults) {
                                // 적분점마다 쓴 요소(ipStress)는 NINT = 그 수 · Card 2 를 점마다 한 장(warpage 한 층 ELFORM 2 · 2026-12-03)
                                const size_t nint = er->ipStress.empty() ? 1 : er->ipStress.size();
                                if (firstElem) emb << initial_stress::card1Comment() << "\n";
                                emb << initial_stress::card1(er->elementId, static_cast<int>(nint)) << "\n";   // I10×8 — InitialStressCard.h
                                if (firstElem) {
                                    emb << "$#  sigxx     sigyy     sigzz     sigxy     sigyz     sigxz       eps\n";
                                    firstElem = false;
                                }
                                for (size_t k = 0; k < nint; ++k) {
                                    const StressTensor& t = er->ipStress.empty() ? er->stress : er->ipStress[k];
                                    emb << std::setw(10) << t.xx
                                           << std::setw(10) << t.yy
                                           << std::setw(10) << t.zz
                                           << std::setw(10) << t.xy
                                           << std::setw(10) << t.yz
                                           << std::setw(10) << t.xz
                                           << std::setw(10) << 0.0 << "\n";
                                }
                            }
                        }

                        // Embed *INITIAL_STRESS_SHELL for shell elements
                        if (!shellResults.empty()) {
                            emb << "*INITIAL_STRESS_SHELL\n";
                            bool firstElem = true;
                            emb << std::scientific << std::setprecision(3);
                            for (const auto* er : shellResults) {
                                if (firstElem) {
                                    emb << initial_stress::shellCard1Comment() << "\n";
                                }
                                emb << initial_stress::shellCard1(er->elementId) << "\n";   // I10×8 — InitialStressCard.h
                                if (firstElem) {
                                    emb << "$#     T     sigxx     sigyy     sigzz     sigxy     sigyz     sigzx       eps\n";
                                    firstElem = false;
                                }
                                // Card 2 (bottom, T=-1.0)
                                emb << std::setw(10) << -1.0
                                       << std::setw(10) << er->stressBottom.xx
                                       << std::setw(10) << er->stressBottom.yy
                                       << std::setw(10) << er->stressBottom.zz
                                       << std::setw(10) << er->stressBottom.xy
                                       << std::setw(10) << er->stressBottom.yz
                                       << std::setw(10) << er->stressBottom.xz
                                       << std::setw(10) << er->epsBottom << "\n";
                                // Card 3 (top, T=+1.0)
                                emb << std::setw(10) << 1.0
                                       << std::setw(10) << er->stressTop.xx
                                       << std::setw(10) << er->stressTop.yy
                                       << std::setw(10) << er->stressTop.zz
                                       << std::setw(10) << er->stressTop.xy
                                       << std::setw(10) << er->stressTop.yz
                                       << std::setw(10) << er->stressTop.xz
                                       << std::setw(10) << er->epsTop << "\n";
                            }
                        }
                        std::vector<std::string> el;
                        for (std::istringstream es(emb.str()); std::getline(es, el.emplace_back());) {}
                        el.pop_back();
                        widenGeneratedCards(el, deckFw);
                        for (const auto& x : el) output << x << "\n";
                    } else {
                        // Separate file with *INCLUDE
                        output << "*INCLUDE\n";
                        output << dynainBasename << "\n";
                    }
                }

                // Insert IGA *INCLUDE references before *END
                for (const auto& igaf : igaFiles_) {
                    output << "*INCLUDE\n";
                    output << " " << igaf.basename << "\n";
                }

                // Insert DR keywords before *END if requested
                if (dynamicRelaxation_) {
                    std::vector<std::string> dr;   // 표준 폭으로 지어 LONG 덱이면 넓힌다
                    if (!hasDR) {
                        dr.push_back("*CONTROL_DYNAMIC_RELAXATION");
                        dr.push_back("$#  nrcyck    drtol   drfctr   drterm   tssfdr   irelal    edttl    idrflg");
                        dr.push_back("       250 0.001000       0.0       0.0       0.0         0       0.0         0");
                    }
                    if (!hasTermination) {
                        dr.push_back("*CONTROL_TERMINATION");
                        dr.push_back("$#  endtim    endcyc     dtmin    endeng    endmas     nosol");
                        dr.push_back("       0.0         0       0.0       0.0   1.0E+20         0");
                    }
                    widenGeneratedCards(dr, deckFw);
                    for (const auto& x : dr) output << x << "\n";
                }

                output << line << "\n";
                continue;
            } else {
                currentSection = Section::NONE;
            }

            output << line << "\n";
            continue;
        }

        // Comment/empty lines: pass through (skip if inside peri section)
        if (isCommentLine(line) || trimmed.empty()) {
            if (!skipSectionSolidPeri) output << line << "\n";
            continue;
        }

        // Section-specific filtering
        if (currentSection == Section::NODE) {
            int nodeId = parseNodeIdFromLine(line);
            if (nodeId > 0) {
                if (removedNodeIds_.count(nodeId) > 0) {
                    continue;  // Skip removed node
                }
                if (modifiedNodePositions_.count(nodeId) > 0) {
                    // 좌표만 새로 쓰고 줄의 나머지(TC · RC 칸)는 그대로 붙인다 — 예전엔 번호와 x · y · z 만 다시 써서
                    // 옮긴 절점의 구속 칸이 조용히 사라졌다(applyfold · update · 평행이동, 2026-11-07 발견).
                    const auto& pos = modifiedNodePositions_[nodeId];
                    output << formatNodeLine(nodeId, pos.x, pos.y, pos.z, curSecFw)
                           << nodeConstraintTail(nodeId, curSecFw) << "\n";
                    continue;
                }
            }
            output << line << "\n";
        }
        else if (currentSection == Section::ELEMENT) {
            // 줄 수를 확정하지 못한 섹션(COMPOSITE 계열)은 손대지 않고 그대로 내보낸다 —
            // 카드 경계를 모르는데 줄 하나를 지우면 나머지 줄이 고아로 남는다.
            if (eidx.opaque[i]) { output << line << "\n"; continue; }
            // 카드 경계는 색인이 정한다 — 이어지는 줄(노드 줄·Card 3·ORTHO 카드…)은 여기서
            // 걷어내야 (1) 노드 ID 가 지워진 요소 번호와 겹칠 때 남의 줄이 사라지지 않고
            // (2) 요소를 지울 때 카드가 통째로 지워진다(예전엔 'eid pid' 줄만 지워져
            //     노드 줄이 고아로 남았고, 두 줄 리더가 그 줄을 다음 요소로 읽어 덱이 밀렸다).
            if (eidx.owner[i] >= 0 && eidx.owner[i] != (int)i) {
                if (dropCurrentCard) continue;
                if (variantLineDrop.count(i)) continue;   // 차수를 내린 변형 카드의 남는 절점 줄(아래 · 2026-12-04)
                auto rp = variantLineReplace.find(i);   // 옵션 변형 카드의 절점 줄을 새 절점으로(아래 disconnect · D17)
                output << (rp != variantLineReplace.end() ? rp->second : line) << "\n";
                continue;
            }
            dropCurrentCard = false;
            if (eidx.owner[i] == (int)i && eidx.span[i] > 1) elementTwoLineFormat = true;
            bool isElementHeader = (eidx.owner[i] == (int)i && eidx.span[i] > 1);

            int elemId = (eidx.owner[i] == (int)i) ? eidx.eidOf[i] : parseElementIdFromLine(line);
            if (elemId > 0 && removedElementIds_.count(elemId) > 0) {
                dropCurrentCard = true;   // 카드의 나머지 줄도 함께 지운다
                continue;  // Skip removed element
            }
            // ★`_ORTHO` 의 A · D 를 돌린 요소(bend · warpage — 「형상과 함께 돌린다」 · 2026-12-04) — 그 카드의 덧카드 앞 두 줄(A · D)만 돌린
            //   줄로. 덧카드는 카드의 끝 extraCards 줄이다(Card 4 · 5 · DOF 면 그 뒤 Card 6)
            if (elemId > 0 && eidx.owner[i] == (int)i && orthoRewritten_.count(elemId)) {
                const auto* v = baseMesh_.variantOf(elemId);
                if (v && v->extra.size() >= 2 && v->kw >= 0 && static_cast<size_t>(v->kw) < baseMesh_.variantKeywords.size()) {
                    std::vector<size_t> own{i};
                    for (size_t j = i + 1; j < rawLines_.size() && static_cast<int>(own.size()) < eidx.span[i]; ++j)
                        if (eidx.owner[j] == (int)i) own.push_back(j);
                    const int extraCards = parseElementKeyword(baseMesh_.variantKeywords[static_cast<size_t>(v->kw)]).extraCards;
                    const int at = static_cast<int>(own.size()) - extraCards;
                    if (extraCards >= 2 && at >= 1) {
                        variantLineReplace[own[static_cast<size_t>(at)]] = v->extra[0];
                        variantLineReplace[own[static_cast<size_t>(at) + 1]] = v->extra[1];
                    }
                }
            }

            // ★차수를 바꾸는 변형 요소(convert · elform 올림 · 내림 — 2026-12-04 · 변형 요소 물려주기 규칙) — 같은 요소다.
            //   `_ORTHO` · `_DOF` 처럼 키워드가 그대로인 것은 Card 1 · 덧카드를 두고 절점 줄만 새 절점 수(10 · 20 · 8)로 바꾼다(옛 한 줄 꼴이면
            //   Card 1 을 `EID PID` 로). 변환 옵션(`_TET4TOTET10` · `_H8TOH20` — convert 가 그 차수로 바꿨다) · 절점 수 옵션(`_H20` … — 내림이
            //   뗐다)은 키워드가 맨 *ELEMENT_SOLID 로 바뀌어 이 블록에서 빼고 끝에서 두 줄 꼴로 쓴다(orderMoved)
            if (elemId > 0 && eidx.owner[i] == (int)i && baseMesh_.variantOf(elemId) &&
                (tet10Elements_.count(elemId) || hex20Elements_.count(elemId) || downgradeElementIds_.count(elemId))) {
                const auto* v = baseMesh_.variantOf(elemId);
                const std::string kw = (v->kw >= 0 && static_cast<size_t>(v->kw) < baseMesh_.variantKeywords.size())
                                           ? baseMesh_.variantKeywords[static_cast<size_t>(v->kw)] : std::string();
                const ElementKeywordInfo kinfo = parseElementKeyword(kw);
                std::vector<int> nodes;
                if (auto t = tet10Elements_.find(elemId); t != tet10Elements_.end()) nodes.assign(t->second.begin(), t->second.end());
                else if (auto h = hex20Elements_.find(elemId); h != hex20Elements_.end()) nodes.assign(h->second.begin(), h->second.end());
                else {   // 내림 — 코너(사면체는 N1-N4 + N4 겹침)
                    const auto& el = baseMesh_.elements.at(elemId);
                    if (el.type == ElementType::TET10 || el.type == ElementType::TET4)
                        nodes = {el.nodeIds[0], el.nodeIds[1], el.nodeIds[2], el.nodeIds[3], el.nodeIds[3], el.nodeIds[3], el.nodeIds[3], el.nodeIds[3]};
                    else nodes.assign(el.nodeIds.begin(), el.nodeIds.end());
                }
                const int pid = partIdForCard(line, curSecFw, elemId);
                if (kinfo.conversion || kinfo.optionNodes > 0) {   // 키워드가 바뀐다 — 끝에서 맨 *ELEMENT_SOLID 로
                    orderMoved.push_back({elemId, pid, nodes});
                    dropCurrentCard = true;
                    continue;
                }
                std::vector<size_t> own{i};
                for (size_t j = i + 1; j < rawLines_.size() && static_cast<int>(own.size()) < eidx.span[i]; ++j)
                    if (eidx.owner[j] == (int)i) own.push_back(j);
                const int extra = kinfo.extraCards;
                const int nodeLines = static_cast<int>(own.size()) - 1 - extra;   // 0 이면 옛 한 줄 꼴(절점이 Card 1 에)
                std::string text;
                for (size_t k = 0; k < nodes.size(); ++k) {
                    std::ostringstream f;
                    f << std::setw(curSecFw) << nodes[k];
                    text += f.str();
                    if (k % 10 == 9 && k + 1 < nodes.size()) text += "\n";
                }
                if (nodeLines <= 0) {
                    std::ostringstream c1;
                    c1 << std::setw(curSecFw) << elemId << std::setw(curSecFw) << pid;
                    output << c1.str() << "\n" << text << "\n";
                } else {
                    output << line << "\n";
                    variantLineReplace[own[1]] = text;
                    for (int k = 2; k <= nodeLines; ++k) variantLineDrop.insert(own[static_cast<size_t>(k)]);
                }
                continue;
            }

            // Downgrade: quadratic→linear (output single-line, skip continuation)
            if (isElementHeader && elemId > 0 && downgradeElementIds_.count(elemId)) {
                auto eit = baseMesh_.elements.find(elemId);
                if (eit != baseMesh_.elements.end()) {
                    const auto& elem = eit->second;
                    std::ostringstream oss;
                    oss << std::setw(curSecFw) << elemId << std::setw(curSecFw) << elem.partId;

                    // Determine if target is TET-type ELFORM (13/10/60)
                    bool isTet = (elem.type == ElementType::TET4);
                    if (!isTet) {
                        // Check via target ELFORM in solidSectionElforms_
                        auto pit = baseMesh_.parts.find(elem.partId);
                        if (pit != baseMesh_.parts.end()) {
                            auto sit = solidSectionElforms_.find(pit->second.sectionId);
                            if (sit != solidSectionElforms_.end()) {
                                int tgtEf = sit->second;
                                isTet = (tgtEf == 13 || tgtEf == 10 || tgtEf == 60);
                            }
                        }
                    }

                    if (isTet) {
                        // TET4: N1, N2, N3, N4, N4, N4, N4, N4 (LS-DYNA Vol I *ELEMENT_SOLID — 이 순서가 아니면
                        // negative volume 으로 종료). n1 n2 n3 n3 n4.. 는 KFileReader 도 TET4 로 못 읽는다.
                        for (int n = 0; n < 4; ++n) oss << std::setw(curSecFw) << elem.nodeIds[n];
                        for (int n = 0; n < 4; ++n) oss << std::setw(curSecFw) << elem.nodeIds[3];
                    } else {
                        // HEX8/QUAD4: output first 8 node IDs
                        for (int n = 0; n < 8; ++n) oss << std::setw(curSecFw) << elem.nodeIds[n];
                    }

                    output << oss.str() << "\n";
                    dropCurrentCard = true;   // 옛 카드의 나머지 줄을 버린다
                    continue;
                }
            }

            // TET10 conversion: replace single-line TET4 with 2-line TET10
            if (elemId > 0 && tet10Elements_.count(elemId)) {
                int pid = partIdForCard(line, curSecFw, elemId);
                output << formatTet10ElementLine(elemId, pid, tet10Elements_[elemId], curSecFw) << "\n";
                dropCurrentCard = true;   // 옛 카드의 나머지 줄을 버린다
                continue;
            }
            // HEX20 conversion: replace single-line HEX8 with 3-line HEX20
            if (elemId > 0 && hex20Elements_.count(elemId)) {
                int pid = partIdForCard(line, curSecFw, elemId);
                output << formatHex20ElementLine(elemId, pid, hex20Elements_[elemId], curSecFw) << "\n";
                dropCurrentCard = true;   // 옛 카드의 나머지 줄을 버린다
                continue;
            }
            // ★2차 솔리드의 새 전체 절점(disconnect 가 붙은 면의 중간절점까지 나눴다 — 2026-12-04) — Card 1(EID PID)과 덧카드는 원문
            //   그대로, 절점 줄(열 칸씩)만 새 절점으로. 맨 카드(ELFORM 23 · 16 …)도 `_H20` 변형도 같다. 예전엔 맨 카드를 코너 여덟의 한 줄로
            //   써 20 절점 카드가 깨졌고(rc 0) `_H20` 은 rc 1 이었다
            if (elemId > 0 && modifiedSolidAllNodes_.count(elemId)) {
                const auto& all = modifiedSolidAllNodes_[elemId];
                const size_t want = (all.size() + 9) / 10;
                std::vector<size_t> nodeLines;
                for (size_t j = i + 1; j < rawLines_.size() && nodeLines.size() < want; ++j)
                    if (eidx.owner[j] == (int)i) nodeLines.push_back(j);
                const auto f1 = ecFields(line, curSecFw);
                if (nodeLines.size() < want || (f1.size() >= 3 && ecInt(f1, 2) > 0)) {
                    errorMessage_ = "disconnect: 2차 솔리드 " + std::to_string(elemId) + " 의 카드가 Card 1(EID PID) + 절점 줄 " + std::to_string(want) +
                                    " 장 꼴이 아니다 — 중간절점을 고쳐 쓰지 못한다 — 출력 파일을 쓰지 않았습니다: " + outputFile;
                    return false;
                }
                output << line << "\n";
                for (size_t k = 0; k < want; ++k) {
                    std::ostringstream nl;
                    for (size_t q = k * 10; q < all.size() && q < k * 10 + 10; ++q) nl << std::setw(curSecFw) << all[q];
                    variantLineReplace[nodeLines[k]] = nl.str();
                }
                continue;
            }
            // Disconnect: modified element nodes (CZM/MEFEM)
            // ★옵션 변형 카드(`*ELEMENT_SOLID_ORTHO` · `_DOF` …)는 카드 꼴을 그대로 두고 절점 칸만 바꾼다 — Card 1 · 덧카드(ORTHO 의 A · D ·
            //   DOF 의 NS)는 원문 그대로, 절점 줄(옛 한 줄 꼴이면 Card 1, 아니면 Card 2)만 새 절점으로(D17 · 2026-12-04). 예전 갈래(아래)는 한 줄
            //   카드를 쓰고 나머지 줄을 버려 ORTHO 블록이 깨졌다. 2차 변형(`_H20` …)은 중간절점을 옮길 수 없어 거절한다
            if (elemId > 0 && modifiedElementNodes_.count(elemId) && baseMesh_.variantOf(elemId)) {
                if (baseMesh_.allNodesOf(elemId)) {
                    errorMessage_ = "disconnect: 2차 옵션 변형 요소 " + std::to_string(elemId) + " 의 중간절점은 옮기지 못한다 — 그 파트를 빼고 "
                                    "돌린다(D17) — 출력 파일을 쓰지 않았습니다: " + outputFile;
                    return false;
                }
                const auto& nn = modifiedElementNodes_[elemId];
                std::ostringstream nl;
                for (int n = 0; n < 8; ++n) nl << std::setw(curSecFw) << nn[n];
                const bool legacy = ecFields(line, curSecFw).size() >= 3 && ecInt(ecFields(line, curSecFw), 2) > 0;
                if (legacy) {
                    std::ostringstream c1;
                    c1 << std::setw(curSecFw) << elemId << std::setw(curSecFw) << partIdForCard(line, curSecFw, elemId) << nl.str();
                    output << c1.str() << "\n";
                } else {
                    output << line << "\n";
                    for (size_t j = i + 1; j < rawLines_.size(); ++j)   // 카드의 둘째 줄(이 카드가 가진 줄 가운데 첫 줄)이 절점 줄이다
                        if (eidx.owner[j] == (int)i) { variantLineReplace[j] = nl.str(); break; }
                }
                continue;
            }
            if (elemId > 0 && modifiedElementNodes_.count(elemId)) {
                int pid = partIdForCard(line, curSecFw, elemId);
                const auto& newNodes = modifiedElementNodes_[elemId];
                std::ostringstream oss;
                oss << std::setw(curSecFw) << elemId << std::setw(curSecFw) << pid;
                for (int n = 0; n < 8; ++n) oss << std::setw(curSecFw) << newNodes[n];
                output << oss.str() << "\n";
                dropCurrentCard = true;   // 옛 카드의 나머지 줄을 버린다
                continue;
            }
            output << line << "\n";
        }
        else if (currentSection == Section::TSHELL_ELEMENT) {
            // 줄 수를 확정하지 못한 섹션(COMPOSITE 계열)은 손대지 않고 그대로 내보낸다 —
            // 카드 경계를 모르는데 줄 하나를 지우면 나머지 줄이 고아로 남는다.
            if (eidx.opaque[i]) { output << line << "\n"; continue; }
            // 지우기만 한다 — 새 요소는 예전처럼 *END 앞의 *ELEMENT_TSHELL 로 나간다.
            // TSHELL 은 Card 1 이 언제나 N1..N8 한 줄이고(Vol_I 165174-165184) _BETA 면 한 줄이 더 온다.
            if (eidx.owner[i] >= 0 && eidx.owner[i] != (int)i) {
                if (dropCurrentCard) continue;
                output << line << "\n";
                continue;
            }
            dropCurrentCard = false;
            int elemId = (eidx.owner[i] == (int)i) ? eidx.eidOf[i] : parseElementIdFromLine(line);
            if (elemId > 0 && removedElementIds_.count(elemId) > 0) {
                dropCurrentCard = true;
                continue;
            }
            // ★disconnect 가 나눈 두께 셸의 절점(2026-12-04 · 「2차 · 두께 셸 기존 결함」) — Card 1(EID PID N1-N8)만 새 절점으로, 뒤 카드
            //   (BETA · 층)는 원문 그대로. 예전엔 이 갈래가 지우기만 알아 두께 셸이 옛 절점에 그대로 묶였고, 새 절점은 아무 요소도 안 쓰는
            //   채 묶음(mefem) · 접착 요소(czm)에만 들었다(rc 0)
            if (elemId > 0 && modifiedElementNodes_.count(elemId)) {
                const auto& nn = modifiedElementNodes_[elemId];
                std::ostringstream c1;
                c1 << std::setw(curSecFw) << elemId << std::setw(curSecFw) << partIdForCard(line, curSecFw, elemId);
                for (int n = 0; n < 8; ++n) c1 << std::setw(curSecFw) << nn[n];
                output << c1.str() << "\n";
                continue;
            }
            output << line << "\n";
        }
        else if (currentSection == Section::SHELL_ELEMENT) {
            // 줄 수를 확정하지 못한 섹션(COMPOSITE 계열)은 손대지 않고 그대로 내보낸다 —
            // 카드 경계를 모르는데 줄 하나를 지우면 나머지 줄이 고아로 남는다.
            if (eidx.opaque[i]) { output << line << "\n"; continue; }
            // *ELEMENT_SHELL_THICKNESS/_BETA/_MCID 는 요소마다 둘째 카드가 붙고, 중간절점(N5-N8)이
            // 정의돼 있으면 셋째 카드까지 온다(Vol_I 162168-162169, 162567-162571).
            // 예전에는 한 줄만 지워 두께 줄이 고아로 남았다.
            if (eidx.owner[i] >= 0 && eidx.owner[i] != (int)i) {
                if (dropCurrentCard) continue;
                output << line << "\n";
                continue;
            }
            dropCurrentCard = false;
            int elemId = (eidx.owner[i] == (int)i) ? eidx.eidOf[i] : parseElementIdFromLine(line);
            if (elemId > 0 && removedElementIds_.count(elemId) > 0) {
                dropCurrentCard = true;
                continue;
            }
            // Shell downgrade: QUAD8→QUAD4 or TRIA6→TRIA3
            // Parse from raw line since baseMesh_ may have wrong n4 for TRIA6
            if (elemId > 0 && downgradeElementIds_.count(elemId)) {
                // Parse all tokens from raw line
                std::vector<int> tokens;
                {
                    std::istringstream iss(line);
                    std::string tok;
                    while (iss >> tok) {
                        try { tokens.push_back(std::stoi(tok)); } catch (...) { break; }
                    }
                }
                if (tokens.size() >= 6) {
                    int eid = tokens[0], pid = tokens[1];
                    // TRIA6: 10 tokens with last 2 being 0
                    bool isTria = (tokens.size() >= 10 && tokens[8] == 0 && tokens[9] == 0);
                    // ⚠ 201e0c8 이 이웃(convert·disconnect)의 폭을 고칠 때 **이 강등 경로만
                    // 빠졌다.** I10 덱에서 8칸으로 나가면 `*KEYWORD I10=Y` 를 단 채 요소 줄만
                    // 8칸이라, LS-DYNA 가 10칸으로 읽어 노드 번호가 뭉개진다(실측 확인).
                    std::ostringstream oss;
                    oss << std::setw(curSecFw) << eid << std::setw(curSecFw) << pid;
                    if (isTria) {
                        // Output n1 n2 n3 n3 (TRIA3)
                        oss << std::setw(curSecFw) << tokens[2] << std::setw(curSecFw) << tokens[3]
                            << std::setw(curSecFw) << tokens[4] << std::setw(curSecFw) << tokens[4];
                    } else {
                        // Output n1 n2 n3 n4 (QUAD4)
                        for (int n = 2; n < 6; ++n) oss << std::setw(curSecFw) << tokens[n];
                    }
                    output << oss.str() << "\n";
                    dropCurrentCard = !shellBlockDof;   // 중간절점이 사라지면 딸린 두께 카드도 버린다(`_DOF` 의 Card 5 는 그대로)
                    continue;
                }
            }
            // QUAD8 conversion: replace QUAD4 line
            if (elemId > 0 && quad8Elements_.count(elemId)) {
                int pid = partIdForCard(line, curSecFw, elemId);
                output << formatQuad8ElementLine(elemId, pid, quad8Elements_[elemId], curSecFw) << "\n";
                dropCurrentCard = !shellBlockDof;
                continue;
            }
            // TRIA6 conversion: replace TRIA3 line
            if (elemId > 0 && tria6Elements_.count(elemId)) {
                int pid = partIdForCard(line, curSecFw, elemId);
                output << formatTria6ElementLine(elemId, pid, tria6Elements_[elemId], curSecFw) << "\n";
                dropCurrentCard = !shellBlockDof;
                continue;
            }
            // Disconnect: modified shell element nodes (CZM/MEFEM)
            if (elemId > 0 && modifiedShellElementNodes_.count(elemId)) {
                int pid = partIdForCard(line, curSecFw, elemId);
                const auto& nn = modifiedShellElementNodes_[elemId];
                std::ostringstream oss;
                oss << std::setw(curSecFw) << elemId << std::setw(curSecFw) << pid;
                for (int n = 0; n < 4; ++n) oss << std::setw(curSecFw) << nn[n];
                output << oss.str() << "\n";
                continue;
            }
            output << line << "\n";
        }
        else {
            // Peridynamics(disconnect full): 맨 *SECTION_SOLID 의 첫 데이터 줄이 그 SECID 면 건너뛴다(SECTION_SOLID_PERI 는 addedKeywordBlocks_ 로)
            if (inSectionSolid && !isCommentLine(line) && !line.empty() &&
                line.find_first_not_of(" \t") != std::string::npos && !periSectionIds_.empty()) {
                sectionSolidDataLine++;
                if (sectionSolidDataLine == 1) {
                    try {
                        // 10 칸 카드 — LONG(키워드 폭 20)이면 20 칸이다(2026-11-22)
                        const int cw = curSecFw >= 20 ? 20 : 10;
                        int secId = std::stoi(line.substr(0, cw));
                        if (periSectionIds_.count(secId)) {
                            skipSectionSolidPeri = true;
                            continue;  // Skip data line 1
                        }
                    } catch (...) {}
                }
            }
            // 섹션 ELFORM 고쳐 쓰기(convert · elform) — 묶음의 Card 1 둘째 칸(10 칸 · LONG 이면 20 칸 · 콤마 줄은 둘째 콤마 칸). 자리는 위 sectionCard1
            if (auto sc = sectionCard1.find(i); sc != sectionCard1.end() && !skipSectionSolidPeri) {
                const auto& mp = sc->second.first ? solidSectionElforms_ : shellSectionElforms_;
                if (auto sit = mp.find(sc->second.second); sit != mp.end()) {
                    std::string modified = line;
                    if (modified.find(',') != std::string::npos) {   // 자유 형식 — 둘째 칸만 바꾼다(예전엔 10 칸 자리에 덮어써 콤마 줄을 망가뜨렸다)
                        const size_t c1 = modified.find(',');
                        const size_t c2 = modified.find(',', c1 + 1);
                        modified = modified.substr(0, c1 + 1) + std::to_string(sit->second) +
                                   (c2 == std::string::npos ? std::string() : modified.substr(c2));
                    } else {
                        const int cw = sectionCard1Width[i];
                        if ((int)modified.size() < 2 * cw) modified.resize(2 * cw, ' ');
                        std::ostringstream ef;
                        ef << std::setw(cw) << sit->second;
                        modified.replace(cw, cw, ef.str());
                    }
                    output << modified << "\n";
                    continue;
                }
            }
            if (!skipSectionSolidPeri) {
                output << line << "\n";
            }
        }
        continueMainLoop:;
    }

    // 죽은 PID/EID/노드를 아직 가리키는 자리가 있으면 덱 머리에 그 목록을 박는다.
    // 콘솔 경고는 파이프라인 로그에 묻히지만 덱은 솔버까지 따라간다 — 나중에 이 덱을 여는 사람이
    // '왜 tied 가 아무 일도 안 했는지' 를 파일 안에서 찾을 수 있어야 한다.
    // 발견이 0 건이면 한 줄도 쓰지 않는다(예전 출력과 바이트 그대로 같아야 한다).
    if (!pidRefFindings_.empty()) {
        std::ostringstream blk;
        blk << buildPidRefHeaderBlock();

        std::string body = output.str();
        // *KEYWORD 는 덱의 첫 키워드여야 한다 — 그 바로 뒤에 넣는다(없으면 맨 앞).
        size_t ins = 0;
        {
            size_t nl = body.find('\n');
            std::string first = (nl == std::string::npos) ? body : body.substr(0, nl);
            if (deckscan::isKeywordLine(first)) {   // 1열 규칙(리더와 같다)
                std::string up = first;
                for (auto& c : up) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
                if (up.rfind("*KEYWORD", 0) == 0 && nl != std::string::npos) ins = nl + 1;
            }
        }
        body.insert(ins, blk.str());
        output.str(body);
        output.seekp(0, std::ios::end);
    }

    // 비유한 값(nan/inf)이 든 덱은 LS-DYNA 가 읽지 못한다 — 쓰기 전에 막는다(D7).
    // 단독 명령과 같은 결말(에러 + 결과 파일 없음 + rc=1)이면서, 아직 아무것도 쓰지 않았으므로
    // 같은 경로에 있던 예전 출력 파일이 망가지지도 않는다.
    {
        std::vector<std::string> planned{outputFile};
        bool writesDynain = (!accumulatedResults_.empty() && !dynainEmbed_);
        if (writesDynain) planned.push_back(dynainFile);
        for (const auto& igaf : igaFiles_) planned.push_back(igaf.fullpath);

        std::string where;
        bool bad = ma_textHasNonFinite(output.str(), outputFile, where);
        // 초기 응력/변형률은 dynain_embed 에서 .k 본문으로 들어간다 — 쓰는 곳과 무관하게 원본 값을 본다.
        if (!bad && !accumulatedResults_.empty() && ma_resultsHaveNonFinite(accumulatedResults_)) {
            bad = true;
            where = (writesDynain ? dynainFile : outputFile) + " (초기 응력/변형률)";
        }
        if (!bad) {
            for (const auto& igaf : igaFiles_) {
                if (ma_textHasNonFinite(igaf.content, igaf.fullpath, where)) { bad = true; break; }
            }
        }
        if (bad) {
            // 같은 경로에 있던 파일은 건드리지 않는다 — 이 시점엔 아직 아무것도 쓰지 않았으니
            // 지울 수 있는 것은 언제나 '이번 실행이 만들지 않은 파일'(예전 결과, in-place 출력의
            // 입력 메시, 사용자 파일)뿐이다. 값이 입력 덱에서 온 것일 수도 있어 '결과' 라고도 안 쓴다.
            std::string list;
            for (const auto& f : planned) { if (!list.empty()) list += ", "; list += f; }
            errorMessage_ = "출력 덱에 유한하지 않은 값(nan/inf)이 있습니다: " + where +
                            " — 출력 파일을 쓰지 않았습니다: " + list +
                            " / non-finite value in the output deck; no output written: " + list;
            return false;
        }
    }


    // 줄 수를 확정하지 못한 섹션 안에 '지워야 할 요소' 가 들어 있으면 손댈 수 없다 —
    // 그대로 두면 지워진 노드를 무는 요소가 살아남는다. 조용히 넘기지 않고 rc=1 이다.
    // ★고쳐 쓸 요소(새 절점 · 차수 바꿈)도 같다(D17 · 2026-12-04 — 리더가 COMPOSITE 셸 · 두께 셸을 메시에 담자 disconnect · convert 가 그
    //   요소를 고칠 것으로 적었는데 쓰기는 그 섹션을 그대로 내보내 말없이 고치지 않았다)
    auto rewritten = [&](int eid) {
        return removedElementIds_.count(eid) || modifiedElementNodes_.count(eid) || modifiedSolidAllNodes_.count(eid) ||
               modifiedShellElementNodes_.count(eid) ||
               tet10Elements_.count(eid) || hex20Elements_.count(eid) || quad8Elements_.count(eid) || tria6Elements_.count(eid) ||
               downgradeElementIds_.count(eid);
    };
    if (!removedElementIds_.empty() || !modifiedElementNodes_.empty() || !modifiedShellElementNodes_.empty() || !tet10Elements_.empty() ||
        !hex20Elements_.empty() || !quad8Elements_.empty() || !tria6Elements_.empty() || !downgradeElementIds_.empty()) {
        for (size_t i = 0; i < rawLines_.size(); ++i) {
            if (!eidx.opaque[i]) continue;
            auto f = ecFields(rawLines_[i], deckFw);
            int eid = ecInt(f, 0);
            if (eid <= 0 || !rewritten(eid)) continue;
            // 층 카드(COMPOSITE)의 첫 칸은 MID 다 — 그 번호의 요소가 그 섹션의 요소일 때만(메시가 안다)
            {
                auto it = baseMesh_.elements.find(eid);
                const auto* v = baseMesh_.variantOf(eid);
                if (it == baseMesh_.elements.end() || (v == nullptr && removedElementIds_.count(eid) == 0)) continue;
            }
            std::set<std::string> u(eidx.opaqueKws.begin(), eidx.opaqueKws.end());
            std::string kws;
            for (const auto& k : u) { if (!kws.empty()) kws += ", "; kws += k; }
            errorMessage_ =
                std::string(removedElementIds_.count(eid) ? "지워야 할 요소 " : "고쳐 쓸 요소 ") + std::to_string(eid) +
                " 가 카드 줄 수를 확정할 수 없는 섹션(" + kws + ") 안에 있습니다 — " + eidx.opaqueReason +
                " — 출력 파일을 쓰지 않았습니다: " + outputFile +
                " / cannot delete an element inside a section with an undeterminable card length";
            return false;
        }
    }

    // ── 왕복 검증 (파트별 요소 수) ────────────────────────────────────────────
    // 현장 사고: LS-DYNA 도 KooMeshModifier 도 에러를 내지 않았고, AP 파트가 통째로 빠진 덱이
    // "Normal termination" 하고 analysis_result.json 까지 냈다. 3자 대조(원본/출력/per-run)로
    // 겨우 찾아냈다 — 도구가 스스로 잡아야 한다. 쓰기 직전 버퍼를 같은 카드 색인으로 다시 읽어
    // 이번 op 가 건드린 파트의 요소 수가 기대와 맞는지 본다. 어긋나면 파일을 쓰지 않고 rc=1 이다
    // (바로 위 nan/inf 관문과 같은 자리·같은 결말 — 틀린 덱을 디스크에 남기지 않는다).
    {
        std::set<int> touched;
        std::map<int, long long> before = eidx.countByPid;
        std::map<int, long long> expect = before;
        for (size_t c = 0; c < rawLines_.size(); ++c) {
            if (eidx.owner[c] != static_cast<int>(c)) continue;
            int eid = eidx.eidOf[c];
            if (eid > 0 && removedElementIds_.count(eid)) {
                expect[eidx.pidOf[c]] -= 1;
                touched.insert(eidx.pidOf[c]);
            }
        }
        for (const auto& ae : addedElements_)      { expect[ae.pid] += 1; touched.insert(ae.pid); }
        for (const auto& se : addedShellElements_) { expect[se.pid] += 1; touched.insert(se.pid); }
        // op 가 통째로 끼워 넣는 키워드 블록에 요소 카드가 들어 있으면 그것도 기대에 넣고, 그 파트도 **건드린
        // 것**으로 친다. 예전에는 블록만 넣는 op(StepForge 조각 삽입 — 2026-10-16)이면 건드린 파트가 비어 이
        // 대조가 통째로 건너뛰어졌다 — 블록이 요소를 잃어도 아무도 몰랐을 것이다.
        // ★블록은 **덱 폭**으로 썼고 `*KEYWORD` 줄이 없다 — 덱 폭(`deckFw`)으로 읽는다. 블록 줄만으로 폭을 정하면 8 이라
        //   i10 덱에 넣은 조각을 8칸으로 잘라 PID 를 엉뚱하게 셌다(2026-11-07 — 4자리 번호면 칸이 어긋나지 않아 관대한
        //   되돌림도 못 살렸다. i10 덱에 조각을 넣는 op(cad_solid_merge_to_deck · apply_carryover_plan)이 여기서 멈췄다).
        if (!addedKeywordBlocks_.empty()) {
            std::vector<std::string> blkLines;
            for (const auto& blk : addedKeywordBlocks_) {
                std::istringstream bs(blk);
                std::string bl;
                while (std::getline(bs, bl)) blkLines.push_back(bl);
            }
            for (const auto& [pid, cnt] : ecBuildIndex(blkLines, false, deckFw).countByPid) { expect[pid] += cnt; touched.insert(pid); }
        }

        if (!touched.empty()) {
            std::vector<std::string> outLines;
            {
                const std::string& body = output.str();
                std::string cur;
                for (char ch : body) {
                    if (ch == '\n') { outLines.push_back(cur); cur.clear(); }
                    else if (ch != '\r') cur += ch;
                }
                if (!cur.empty()) outLines.push_back(cur);
            }
            ElemCardIndex oidx = ecBuildIndex(outLines);
            // 엄격 재독 — LS-DYNA 처럼 '그 섹션이 선언한 폭' 으로만 자르고 공백 토큰으로
            // 되돌리지 않는다(Vol_I 19342-19360). 관대한 재독은 i10 덱에 8 칸으로 쓴 줄도
            // 읽어 내므로 '층이 통째로 사라진 덱' 을 통과시킨다 — 그 구멍을 여기서 막는다.
            ElemCardIndex sOut = ecBuildIndex(outLines, /*strict=*/true);
            ElemCardIndex sIn  = ecBuildIndex(rawLines_, /*strict=*/true);

            std::ostringstream table;
            table << "  [요소 수 대조] 파트별 요소 수(입력 → 출력)";
            long long beforeTot = 0, afterTot = 0;
            for (const auto& [pid, cnt] : before) beforeTot += cnt;
            for (const auto& [pid, cnt] : oidx.countByPid) afterTot += cnt;
            // 건드린 파트만 보면 '건드리지도 않은 파트가 조용히 사라지는' 사고를 놓친다
            // (현장에서 실제로 그렇게 AP 가 통째로 빠졌다). 입력·기대·출력에 나오는 모든 PID 를 본다.
            std::set<int> allPids;
            for (const auto& [pid, c] : before) { (void)c; allPids.insert(pid); }
            for (const auto& [pid, c] : expect) { (void)c; allPids.insert(pid); }
            for (const auto& [pid, c] : oidx.countByPid) { (void)c; allPids.insert(pid); }
            std::vector<std::string> rows;
            std::vector<std::string> bad;
            for (int pid : allPids) {
                long long b = before.count(pid) ? before[pid] : 0;
                long long e = expect.count(pid) ? expect[pid] : 0;
                long long a = oidx.countByPid.count(pid) ? oidx.countByPid[pid] : 0;
                if (a != e) {
                    bad.push_back("PID " + std::to_string(pid) + ": 기대 " + std::to_string(e) +
                                  ", 출력 덱 " + std::to_string(a));
                }
                // 표는 변화가 있거나 어긋난 파트만 — 수백 파트짜리 덱에서 로그를 덮지 않게
                if (b == a && a == e) continue;
                std::ostringstream row;
                row << "    PID " << pid << ": " << b << " → " << a
                    << (b == 0 ? " (신규)" : (a == 0 ? " (삭제)" : ""));
                if (a != e) row << "  ← 기대 " << e << " 와 다릅니다";
                rows.push_back(row.str());
            }
            infoMessages.push_back(table.str());
            for (const auto& r : rows) infoMessages.push_back(r);
            {
                long long expectTot = 0;
                for (const auto& [pid, cnt] : expect) { (void)pid; expectTot += cnt; }
                if (afterTot != expectTot) {
                    bad.push_back("합계: 기대 " + std::to_string(expectTot) +
                                  ", 출력 덱 " + std::to_string(afterTot));
                }
                std::ostringstream tot;
                tot << "    합계 " << beforeTot << " → " << afterTot;
                if (!oidx.opaqueKws.empty()) {
                    std::set<std::string> u(oidx.opaqueKws.begin(), oidx.opaqueKws.end());
                    tot << " (줄 수를 확정하지 못한 섹션은 세지 않았습니다:";
                    for (const auto& k : u) tot << " " << k;
                    tot << ")";
                }
                infoMessages.push_back(tot.str());
            }

            // 엄격 재독 대조 — 입력 덱이 이미 칸이 어긋나 있던 파트는 이번 op 탓이 아니므로
            // 경고만 하고, 그렇지 않은 파트가 어긋나면 그건 우리가 쓴 줄이 덱의 폭과 다른 것이다.
            std::vector<std::string> strictBad;
            for (int pid : allPids) {
                long long e  = expect.count(pid) ? expect[pid] : 0;
                long long sa = sOut.countByPid.count(pid) ? sOut.countByPid[pid] : 0;
                if (sa == e) continue;
                long long b  = before.count(pid) ? before[pid] : 0;
                long long sb = sIn.countByPid.count(pid) ? sIn.countByPid[pid] : 0;
                if (sb != b) {
                    infoMessages.push_back(
                        "    [WARN] PID " + std::to_string(pid) +
                        ": 입력 덱부터 고정 칸이 어긋나 있어 엄격 재독으로는 " + std::to_string(sa) +
                        " 개로 읽힙니다(기대 " + std::to_string(e) + ") — 이번 op 가 만든 것이 아닙니다.");
                    continue;
                }
                strictBad.push_back("PID " + std::to_string(pid) + ": 기대 " + std::to_string(e) +
                                    ", 엄격 재독 " + std::to_string(sa));
            }

            if (!bad.empty() || !strictBad.empty()) {
                std::string why;
                for (const auto& b : bad) { if (!why.empty()) why += "; "; why += b; }
                for (const auto& b : strictBad) { if (!why.empty()) why += "; "; why += b; }
                errorMessage_ =
                    "왕복 검증 실패 — 출력 덱을 다시 읽으니 파트별 요소 수가 기대와 다릅니다: " + why +
                    (strictBad.empty() ? ""
                     : " (엄격 재독 = 각 섹션이 선언한 고정 칸 폭으로만 읽은 결과입니다"
                       " — LS-DYNA 가 읽는 방식입니다)") +
                    " — 출력 파일을 쓰지 않았습니다: " + outputFile +
                    " / round-trip check failed (element count per part); no output written";
                return false;
            }
            infoMessages.push_back("    왕복 검증: 출력 덱을 다시 읽어 파트별 요소 수가 기대와 같았습니다"
                                   "(각 섹션이 선언한 고정 칸 폭으로 엄격 재독한 결과도 같습니다).");
        }
    }
    // ⚠ 칸을 넘긴 ID 가 하나라도 있으면 **파일을 쓰지 않는다.** `std::setw` 은 자르지 않고
    // 칸을 늘리므로, 그대로 내보내면 다음 칸을 침범한 덱이 rc=0 으로 나간다. 실측 —
    // 8칸 덱에 노드 ID 가 100000000 까지 가면 `*NODE` 16줄이 엄격 8칸 재독에서 **고유 9개**로
    // 뭉치고 요소가 없는 노드를 가리킨다. 구조 카운트는 정상이라 아무도 못 알아본다.
    // `e2281b3`(control 칸)·`d194c49`(ORTHO 거절)와 같은 규약이다 — 반쯤 맞는 덱을 내느니 멈춘다.
    // ★새 번호가 LS-DYNA 정수 상한을 넘게 됐으면 쓰지 않는다(2026-11-22 · 3차 2판). 예전엔 커서가 넘쳐 음수 번호(-2147483648 …)의
    //   섹션 · 세트 · 재질 · 절점이 rc 0 으로 나갔다(I10 덱의 번호가 상한일 때 — matswap · iga · boundary 실측)
    if (!idOverflow_.empty()) {
        errorMessage_ = idOverflow_ + " — 출력 파일을 쓰지 않았습니다: " + outputFile;
        return false;
    }
    if (!widthOverflow_.empty()) {
        errorMessage_ = "고정폭 초과: " + widthOverflow_ +
                        " — 이 덱은 " + std::to_string(deckFw) + "칸입니다."
                        " 잘라 쓰면 다음 칸을 침범하므로 출력 파일을 쓰지 않았습니다: " + outputFile;
        return false;
    }

    // Write output file
    std::ofstream outFile(outputFile, std::ios::binary);
    if (!outFile.is_open()) {
        errorMessage_ = "Cannot write output: " + outputFile;
        return false;
    }
    // 입력 덱이 CRLF 였으면 그대로 되돌린다. 본문은 `\n` 으로 조립돼 있고 리더가 CR 을 뗐으므로
    // 단순 치환이 안전하다. 이것이 없어서 CRLF 덱이 왕복마다 LF 로 바뀌었다(실측: CRLF 578 → 0).
    // ★말미 개행도 원본을 따른다. 리더(`getline`)는 마지막 줄에 개행이 있었는지를 잃고 위 조립은 줄마다
    //   `\n` 을 붙이므로, 개행 없이 끝나던 덱에 하나가 생겼다 — 무편집 진입점(`identity`)으로 재보니
    //   그것 하나로 sha256 이 달랐다(plan2 P1-1 ③). 원본에 없었으면 마지막 하나를 뗀다.
    std::string outBody = output.str();
    if (!deckFinalNewline_ && !outBody.empty() && outBody.back() == '\n') outBody.pop_back();
    outFile << deck_newline::apply(outBody, deckNewline_);
    {
        std::string why;
        if (!finishDeckFile(outFile, outputFile, why)) {
            errorMessage_ = "출력 덱을 쓰다 멈췄다: " + why + " — 덱이 잘렸을 수 있다 / write error, the deck may be truncated";
            return false;
        }
    }

    // Write accumulated dynain (separate file only if not embedded)
    if (!accumulatedResults_.empty() && !dynainEmbed_) {
        // Check if we have any shell results
        bool hasShellResults = false;
        bool hasSolidResults = false;
        for (const auto& er : accumulatedResults_) {
            if (!er.isValid) continue;
            if (er.isShell) hasShellResults = true;
            else hasSolidResults = true;
        }

        if (hasShellResults) {
            // Write combined dynain file manually (solid + shell)
            std::ostringstream dynBuf;
            dynBuf << std::fixed;
            dynBuf << "*KEYWORD\n";
            dynBuf << "$\n";
            dynBuf << "$ LS-DYNA Initial Stress File (dynain)\n";
            dynBuf << "$ Generated by KooRemapper (assemble)\n";
            dynBuf << "$\n";

            dynBuf << std::scientific << std::setprecision(3);

            // Solid section
            if (hasSolidResults) {
                dynBuf << "*INITIAL_STRESS_SOLID\n";
                bool firstElem = true;
                for (const auto& er : accumulatedResults_) {
                    if (!er.isValid || er.isShell) continue;
                    // 적분점마다 쓴 요소(ipStress)는 NINT = 그 수 · Card 2 를 점마다 한 장(warpage 한 층 ELFORM 2 · 2026-12-03)
                    const size_t nint = er.ipStress.empty() ? 1 : er.ipStress.size();
                    if (firstElem) dynBuf << initial_stress::card1Comment() << "\n";
                    dynBuf << initial_stress::card1(er.elementId, static_cast<int>(nint)) << "\n";   // I10×8 — InitialStressCard.h
                    if (firstElem) {
                        dynBuf << "$#  sigxx     sigyy     sigzz     sigxy     sigyz     sigxz       eps\n";
                        firstElem = false;
                    }
                    for (size_t k = 0; k < nint; ++k) {
                        const StressTensor& t = er.ipStress.empty() ? er.stress : er.ipStress[k];
                        dynBuf << std::setw(10) << t.xx
                               << std::setw(10) << t.yy
                               << std::setw(10) << t.zz
                               << std::setw(10) << t.xy
                               << std::setw(10) << t.yz
                               << std::setw(10) << t.xz
                               << std::setw(10) << 0.0 << "\n";
                    }
                }
            }

            // Shell section
            dynBuf << "*INITIAL_STRESS_SHELL\n";
            bool firstShell = true;
            for (const auto& er : accumulatedResults_) {
                if (!er.isValid || !er.isShell) continue;
                if (firstShell) {
                    dynBuf << initial_stress::shellCard1Comment() << "\n";
                }
                dynBuf << initial_stress::shellCard1(er.elementId) << "\n";   // I10×8 — InitialStressCard.h
                if (firstShell) {
                    dynBuf << "$#     T     sigxx     sigyy     sigzz     sigxy     sigyz     sigzx       eps\n";
                    firstShell = false;
                }
                // Bottom (T=-1)
                dynBuf << std::setw(10) << -1.0
                       << std::setw(10) << er.stressBottom.xx
                       << std::setw(10) << er.stressBottom.yy
                       << std::setw(10) << er.stressBottom.zz
                       << std::setw(10) << er.stressBottom.xy
                       << std::setw(10) << er.stressBottom.yz
                       << std::setw(10) << er.stressBottom.xz
                       << std::setw(10) << er.epsBottom << "\n";
                // Top (T=+1)
                dynBuf << std::setw(10) << 1.0
                       << std::setw(10) << er.stressTop.xx
                       << std::setw(10) << er.stressTop.yy
                       << std::setw(10) << er.stressTop.zz
                       << std::setw(10) << er.stressTop.xy
                       << std::setw(10) << er.stressTop.yz
                       << std::setw(10) << er.stressTop.xz
                       << std::setw(10) << er.epsTop << "\n";
            }

            dynBuf << "*END\n";

            std::ofstream dynFile(dynainFile, std::ios::binary);
            if (!dynFile.is_open()) {
                errorMessage_ = "Cannot write dynain: " + dynainFile;
                return false;
            }
            // 덱과 같은 개행으로 낸다 — dynain 은 덱이 `*INCLUDE` 로 물고 가므로 갈리면 안 된다.
            dynFile << deck_newline::apply(widenGeneratedDeck(dynBuf.str(), deckFieldWidth(rawLines_)), deckNewline_);   // LONG 덱이면 LONG=Y
            std::string why;
            if (!finishDeckFile(dynFile, dynainFile, why)) {
                errorMessage_ = "dynain 을 쓰다 멈췄다: " + why + " / write error in dynain";
                return false;
            }
        } else {
            // Solid-only: use existing DynainWriter
            MeshAnalysisResult finalResult;
            finalResult.elementResults = accumulatedResults_;
            finalResult.hasMaterial = true;
            finalResult.validElements = static_cast<int>(accumulatedResults_.size());

            DynainWriter dynainWriter;
            dynainWriter.setNewline(deckNewline_);   // refFile 이 비어 있어 자동 판정이 안 된다
            dynainWriter.setFieldWidth(deckFieldWidth(rawLines_));   // LONG 덱이면 dynain 도 LONG=Y
            if (!dynainWriter.writeFile(dynainFile, finalResult, StrainType::ENGINEERING,
                                         "", "assemble")) {
                errorMessage_ = "Failed to write dynain: " + dynainWriter.getErrorMessage();
                return false;
            }
        }
    }

    // Write IGA .k include files
    for (const auto& igaf : igaFiles_) {
        std::ofstream igaOut(igaf.fullpath, std::ios::binary);
        if (!igaOut.is_open()) {
            errorMessage_ = "Cannot write IGA file: " + igaf.fullpath;
            return false;
        }
        igaOut << deck_newline::apply(igaf.content, deckNewline_);   // 덱과 같은 개행으로
        std::string why;
        if (!finishDeckFile(igaOut, igaf.fullpath, why)) {
            errorMessage_ = "IGA 파일을 쓰다 멈췄다: " + why + " / write error in IGA file";
            return false;
        }
    }

    // pid_refs: strict — 옮기지 못한 참조가 하나라도 남으면 rc=1 로 끝낸다.
    // 덱은 이미 다 썼다(위에서). 여기서 false 를 돌려주는 것은 '쓰기 실패' 가 아니라
    // '결과를 믿지 말라' 는 신호다 — pyKooCAE Runner 와 플랫폼 워커는 종료 코드로만 성공을 보고,
    // rc=0 이면 콘솔 경고가 자동화에 아예 안 보인 채 체인이 솔버까지 간다.
    // maybe 는 rc 판정에서 뺀다 — 화이트리스트 밖 줄의 아무 정수 칸이나 죽은 PID 와
    // 견주는 훑기라, 흔한 target_pid 1 이면 *BOUNDARY_SPC_SET 의 DOF 플래그 같은 값이
    // 그대로 걸린다. 오탐으로 rc 를 올리면 멀쩡한 덱이 파이프라인을 막는다(보고는 남긴다).
    std::vector<const PidRefFinding*> pidRefLeft;
    for (const auto& f : pidRefFindings_)
        if (f.grade != "moved" && f.grade != "maybe") pidRefLeft.push_back(&f);
    if (!pidRefLeft.empty() && pidRefPolicy_ != "warn") {
        size_t shown = std::min<size_t>(pidRefLeft.size(), 3);
        std::ostringstream em;
        em << "restack/merge 가 비운 PID·지운 요소·지운 노드를 아직 가리키는 자리가 "
           << pidRefLeft.size() << " 건 남았습니다 — 덱은 " << outputFile
           << " 에 썼지만 그대로 풀면 그 조건들이 아무 일도 하지 않습니다.";
        for (size_t r = 0; r < shown; ++r) {
            const auto& f = *pidRefLeft[r];
            em << "\n  [" << f.axis << "] line " << f.line << " " << f.keyword
               << " (" << f.grade << "): " << f.advice;
        }
        if (pidRefLeft.size() > shown)
            em << "\n  ... 그 밖 " << (pidRefLeft.size() - shown) << " 건";
        em << "\n  전체 목록은 덱 머리의 $ KOOREMAPPER-PIDREF 블록에 있습니다."
              " 알고도 넘기려면 pid_refs: warn 을 주세요(같은 보고, rc=0).";
        errorMessage_ = em.str();
        return false;
    }

    return true;
}

// --- Utility methods ---

std::set<int> ModelAssembler::getPartElementIds(int pid) const {
    std::set<int> result;
    for (const auto& [eid, elem] : baseMesh_.getElements()) {
        if (elem.partId == pid) {
            result.insert(eid);
        }
    }
    return result;
}

std::set<int> ModelAssembler::getPartNodeIds(int pid) const {
    std::set<int> result;
    for (const auto& [eid, elem] : baseMesh_.getElements()) {
        if (elem.partId == pid) baseMesh_.forEachElementNode(elem, [&](int nid) { result.insert(nid); });   // 2차는 중간절점까지
    }
    return result;
}

std::set<int> ModelAssembler::getPartExclusiveNodeIds(int pid) const {
    // Get all nodes used by this part
    std::set<int> partNodes = getPartNodeIds(pid);

    // Get all nodes used by OTHER parts
    std::set<int> otherNodes;
    for (const auto& [eid, elem] : baseMesh_.getElements()) {
        if (elem.partId != pid) baseMesh_.forEachElementNode(elem, [&](int nid) { otherNodes.insert(nid); });
    }

    // Exclusive = partNodes - otherNodes
    std::set<int> exclusive;
    for (int nid : partNodes) {
        if (otherNodes.count(nid) == 0) {
            exclusive.insert(nid);
        }
    }
    return exclusive;
}

int ModelAssembler::parseNodeIdFromLine(const std::string& line) const {
    // Extract first integer from line (handles variable field widths: 8, 10, 16 chars)
    if (line.empty()) return -1;
    try {
        size_t start = 0;
        while (start < line.size() && std::isspace(line[start])) start++;
        if (start >= line.size() || !std::isdigit(line[start])) return -1;
        size_t end = start;
        while (end < line.size() && std::isdigit(line[end])) end++;
        return std::stoi(line.substr(start, end - start));
    } catch (...) {
        return -1;
    }
}

int ModelAssembler::parseElementIdFromLine(const std::string& line) const {
    // Extract first integer from line (handles variable field widths)
    if (line.empty()) return -1;
    try {
        size_t start = 0;
        while (start < line.size() && std::isspace(line[start])) start++;
        if (start >= line.size() || !std::isdigit(line[start])) return -1;
        size_t end = start;
        while (end < line.size() && std::isdigit(line[end])) end++;
        return std::stoi(line.substr(start, end - start));
    } catch (...) {
        return -1;
    }
}

// *NODE 는 표준 (I8,3F16,2I8), i10 은 (I10,3F16,2I10), long 은 (I20,3F20,2I20)
// — Vol_I 19345, 19348, 19360. 정수 칸만 바뀌는 게 아니라 long 에서는 실수 칸도 20 이다.
int ModelAssembler::bumpId(int& cursor, const char* what) {
    // 커서 하나를 올려 새 번호를 낸다 — 정수 상한이면 올리지 않고 까닭을 적는다(writeOutput 이 쓰지 않는다). 예전의 `++커서` 는
    // 상한에서 넘쳐 음수 번호를 냈다
    if (cursor >= std::numeric_limits<int>::max()) {
        if (idOverflow_.empty())
            idOverflow_ = ids::limitWhy(what, (long long)cursor + 1);
        return cursor;
    }
    return ++cursor;
}

void ModelAssembler::noteWidth(int v, int fw, const char* what) const {
    if (fw <= 0) return;
    const std::string s = std::to_string(v);
    if (static_cast<int>(s.size()) <= fw) return;
    if (widthOverflow_.empty())
        widthOverflow_ = std::string(what) + " " + s + " 는 이 덱의 " +
                         std::to_string(fw) + "칸에 들어가지 않습니다";
}

std::string ModelAssembler::formatNodeLine(int id, double x, double y, double z, int fw) const {
    const int rw = realFieldWidth(fw);
    noteWidth(id, fw, "노드 ID");
    std::ostringstream oss;
    // 좌표는 칸에 들게 자릿수를 줄인다 — 음수 · 세 자리 지수가 9 자리면 16 칸을 넘었다(2026-11-22)
    oss << std::setw(fw) << id << formatRealField(x, rw) << formatRealField(y, rw) << formatRealField(z, rw);
    return oss.str();
}

std::string ModelAssembler::nodeConstraintTail(int nodeId, int fw) const {
    // 줄을 다시 자르지 않는다 — 리더(KFileReader)가 그 줄을 「자유형식 우선 · 안 되면 섹션 칸 폭」 으로 읽어 TC · RC 를 절점에
    // 담아 두었다. 같은 해석을 두 번 짜면 갈린다(번호를 10칸에 적은 표준 폭 덱에서 열 위치로 자르면 z 의 끝을 TC 로 읽었다).
    const Node* n = baseMesh_.getNode(nodeId);
    if (n == nullptr || (n->tc == 0 && n->rc == 0)) return std::string();
    std::ostringstream oss;
    oss << std::setw(fw) << n->tc << std::setw(fw) << n->rc;
    return oss.str();
}

std::string ModelAssembler::formatElementLine(const AddedElement& elem, int fw) const {
    noteWidth(elem.id, fw, "요소 ID");
    noteWidth(elem.pid, fw, "파트 ID");
    for (int i = 0; i < 8; ++i) noteWidth(elem.nodeIds[i], fw, "요소가 가리키는 노드 ID");
    std::ostringstream oss;
    oss << std::setw(fw) << elem.id
        << std::setw(fw) << elem.pid;
    if (elem.type == ElementType::TET4) {
        // TET4: N1, N2, N3, N4, N4, N4, N4, N4 (LS-DYNA Vol I *ELEMENT_SOLID — 이 순서가 아니면
        // negative volume 으로 종료). n1 n2 n3 n3 n4.. 는 KFileReader 도 TET4 로 못 읽는다.
        for (int i = 0; i < 4; ++i) oss << std::setw(fw) << elem.nodeIds[i];
        for (int i = 0; i < 4; ++i) oss << std::setw(fw) << elem.nodeIds[3];
    } else {
        for (int i = 0; i < 8; ++i) {
            oss << std::setw(fw) << elem.nodeIds[i];
        }
    }
    return oss.str();
}

std::string ModelAssembler::formatShellElementLine(const AddedShellElement& elem, int fw) const {
    noteWidth(elem.id, fw, "셸 요소 ID");
    noteWidth(elem.pid, fw, "파트 ID");
    for (int i = 0; i < 4; ++i) noteWidth(elem.nodeIds[i], fw, "셸이 가리키는 노드 ID");
    std::ostringstream oss;
    oss << std::setw(fw) << elem.id
        << std::setw(fw) << elem.pid;
    for (int i = 0; i < 4; ++i) {
        oss << std::setw(fw) << elem.nodeIds[i];
    }
    return oss.str();
}


bool ModelAssembler::isCommentLine(const std::string& line) const {
    size_t start = line.find_first_not_of(" \t");
    if (start == std::string::npos) return false;
    return line[start] == '$';
}

bool ModelAssembler::applyIndent(const IndentOperation& op, double E, double nu) {
    // 대상이 인클루드 안에만 있으면 멈춘다 — 주 덱만 고쳐 아무것도 안 바뀐 덱을 내지 않는다(`targetsReachable` · 2026-10-17)
    if (!targetsReachable({op.targetPid}, "indent")) return false;
    // 1. Determine axis mapping from plane + direction
    int inAxis1, inAxis2, normalAxis;
    if (op.plane == "xy") {
        inAxis1 = 0; inAxis2 = 1; normalAxis = 2;
    } else if (op.plane == "yz") {
        inAxis1 = 1; inAxis2 = 2; normalAxis = 0;
    } else {  // zx
        inAxis1 = 2; inAxis2 = 0; normalAxis = 1;
    }

    // Parse direction sign
    double dirSign = (op.direction[0] == '-') ? -1.0 : 1.0;

    // 2. Build ClosedLoop from shape points
    ClosedLoop loop;
    std::vector<Vec2> loopPts;
    loopPts.reserve(op.points.size());
    for (const auto& pt : op.points) {
        loopPts.push_back({pt.x1, pt.x2});
    }
    if (op.shapeType == "spline") {
        loop.setSpline(loopPts, 20);
    } else {
        loop.setPolygon(loopPts);
    }

    // 3. Build IndentProfile
    IndentProfile profile(op.depth, op.r1, op.r2);
    double transWidth = profile.transitionWidth();

    // 4. AABB for pre-filtering
    double loopX1Min, loopX1Max, loopX2Min, loopX2Max;
    loop.getAABB(loopX1Min, loopX1Max, loopX2Min, loopX2Max);
    double filterX1Min = loopX1Min - transWidth;
    double filterX1Max = loopX1Max + transWidth;
    double filterX2Min = loopX2Min - transWidth;
    double filterX2Max = loopX2Max + transWidth;

    // 5. Gather nodes (same pattern as applyBend)
    std::set<int> basePartNodeIds;
    for (const auto& [eid, elem] : baseMesh_.getElements()) {
        if (elem.partId == op.targetPid && removedElementIds_.count(eid) == 0) {
            // 2차 솔리드는 중간절점까지 — 코너만 옮기면 중간절점이 제자리에 남아 요소가 찌그러졌다(2026-12-04 · D17 op 사례)
            baseMesh_.forEachElementNode(elem, [&](int nid) {
                if (removedNodeIds_.count(nid) == 0) basePartNodeIds.insert(nid);
            });
        }
    }

    std::map<int, size_t> addedNodeIndex;
    for (size_t i = 0; i < addedNodes_.size(); ++i) {
        addedNodeIndex[addedNodes_[i].id] = i;
    }

    std::set<int> addedPartNodeIds;
    for (const auto& ae : addedElements_) {
        if (ae.pid == op.targetPid) {
            for (int nid : ae.nodeIds) {
                addedPartNodeIds.insert(nid);
            }
        }
    }

    std::set<int> allNodeIds = basePartNodeIds;
    allNodeIds.insert(addedPartNodeIds.begin(), addedPartNodeIds.end());

    if (allNodeIds.empty()) {
        errorMessage_ = "Part " + std::to_string(op.targetPid) + " not found for indent";
        return false;
    }

    // Helper: get node position
    auto getNodePos = [&](int nid, double& x, double& y, double& z) -> bool {
        auto modIt = modifiedNodePositions_.find(nid);
        if (modIt != modifiedNodePositions_.end()) {
            x = modIt->second.x; y = modIt->second.y; z = modIt->second.z;
            return true;
        }
        auto it = addedNodeIndex.find(nid);
        if (it != addedNodeIndex.end()) {
            x = addedNodes_[it->second].x;
            y = addedNodes_[it->second].y;
            z = addedNodes_[it->second].z;
            return true;
        }
        const auto* node = baseMesh_.getNode(nid);
        if (!node) return false;
        x = node->position.x; y = node->position.y; z = node->position.z;
        return true;
    };

    auto getCoord = [](double x, double y, double z, int axis) -> double {
        if (axis == 0) return x;
        if (axis == 1) return y;
        return z;
    };

    // 6. Compute bounding box for through-thickness
    double nMin = std::numeric_limits<double>::max();
    double nMax = std::numeric_limits<double>::lowest();
    for (int nid : allNodeIds) {
        double x, y, z;
        if (!getNodePos(nid, x, y, z)) continue;
        double n = getCoord(x, y, z, normalAxis);
        if (n < nMin) nMin = n;
        if (n > nMax) nMax = n;
    }
    double thickness = nMax - nMin;

    // 6b. Detect shell part and determine shell thickness
    bool isShellPart = false;
    for (const auto& [eid, elem] : baseMesh_.getElements()) {
        if (elem.partId == op.targetPid && elem.type == ElementType::QUAD4 &&
            removedElementIds_.count(eid) == 0) {
            isShellPart = true;
            break;
        }
    }
    // Also check addedShellElements_
    if (!isShellPart) {
        for (const auto& ase : addedShellElements_) {
            if (ase.pid == op.targetPid) {
                isShellPart = true;
                break;
            }
        }
    }

    double shellThk = 0.0;
    if (isShellPart) {
        // Priority 1: YAML shell_thickness
        shellThk = op.shellThickness;
        // Priority 2: *SECTION_SHELL from K-file
        if (shellThk <= 0.0) {
            auto partIt = baseMesh_.parts.find(op.targetPid);
            if (partIt != baseMesh_.parts.end()) {
                auto secIt = baseMesh_.shellSections.find(partIt->second.sectionId);
                if (secIt != baseMesh_.shellSections.end()) {
                    shellThk = secIt->second.thickness;
                }
            }
        }
        if (shellThk <= 0.0 && op.stress) {
            errorMessage_ = "Shell thickness required for stress. Use shell_thickness in YAML or *SECTION_SHELL in K-file.";
            return false;
        }
    }

    // Pre-validation warnings
    if (thickness > 1e-12) {
        double k = std::abs(op.depth) / (op.r1 + op.r2);
        if (k > 1.0) {
            infoMessages.push_back("  [WARN] Steep fillet: k = |depth|/(r1+r2) = " +
                std::to_string(k) + " > 1.0");
        }
        if (std::abs(op.depth) > thickness * 0.8) {
            errorMessage_ = "Indent depth (" + std::to_string(op.depth) +
                ") exceeds 80% of part thickness (" + std::to_string(thickness) + ")";
            return false;
        }
    }

    // 7. Compute bending stress (BEFORE deformation, like bend)
    bool doStress = op.stress && (thickness > 1e-12 || (isShellPart && shellThk > 0));
    if (doStress) {
        double nMid = (nMin + nMax) * 0.5;  // neutral surface
        bool hasYamlMat = (E > 0 && nu > 0 && nu < 0.5);
        // For shell: effective half-thickness for curvature capping
        double halfThk = isShellPart ? (shellThk * 0.5) : (thickness * 0.5);

        auto getPartMaterial = [&](double& matE, double& matNu) {
            matE = 0; matNu = 0;
            if (hasYamlMat) {
                matE = E; matNu = nu;
            } else {
                auto partIt = baseMesh_.parts.find(op.targetPid);
                if (partIt != baseMesh_.parts.end()) {
                    const MaterialData* matData = baseMesh_.getMaterial(partIt->second.materialId);
                    if (matData && matData->E > 0) {
                        matE = matData->E;
                        matNu = matData->nu;
                    }
                }
            }
        };

        // Helper: compute kappa decomposition and strain from d_neutral
        auto computeStrainFromCurvature = [&](double hpp, const Vec2& gradient,
                                               double d_neutral, StrainTensor& outStrain) {
            double kappa_11 = -hpp * gradient.x * gradient.x;
            double kappa_22 = -hpp * gradient.y * gradient.y;
            double kappa_12 = -hpp * gradient.x * gradient.y;

            double eps_11 = -d_neutral * kappa_11;
            double eps_22 = -d_neutral * kappa_22;
            double gamma_12 = -2.0 * d_neutral * kappa_12;

            double eps[6] = {0, 0, 0, 0, 0, 0};
            if (inAxis1 == 0) eps[0] = eps_11;
            else if (inAxis1 == 1) eps[1] = eps_11;
            else eps[2] = eps_11;

            if (inAxis2 == 0) eps[0] = eps_22;
            else if (inAxis2 == 1) eps[1] = eps_22;
            else eps[2] = eps_22;

            if ((inAxis1 == 0 && inAxis2 == 1) || (inAxis1 == 1 && inAxis2 == 0))
                eps[3] = gamma_12;
            else if ((inAxis1 == 1 && inAxis2 == 2) || (inAxis1 == 2 && inAxis2 == 1))
                eps[4] = gamma_12;
            else
                eps[5] = gamma_12;

            outStrain = StrainTensor(eps[0], eps[1], eps[2], eps[3], eps[4], eps[5]);
        };

        auto computeIndentStress = [&](int eid, const int* nodeIds, int numNodes, bool elemIsShell) {
            // Compute element centroid from ORIGINAL (pre-indent) positions
            double cx = 0, cy = 0, cz = 0;
            int validNodes = 0;
            for (int n = 0; n < numNodes; n++) {
                double nx, ny, nz;
                if (!getNodePos(nodeIds[n], nx, ny, nz)) continue;
                cx += nx; cy += ny; cz += nz;
                validNodes++;
            }
            if (validNodes == 0) return;
            cx /= validNodes; cy /= validNodes; cz /= validNodes;

            double cc[3] = {cx, cy, cz};
            double c1 = cc[inAxis1];
            double c2 = cc[inAxis2];

            // AABB pre-filter on centroid
            if (c1 < filterX1Min || c1 > filterX1Max ||
                c2 < filterX2Min || c2 > filterX2Max) return;

            // Signed distance + gradient direction
            Vec2 gradient;
            double sd = loop.signedDistanceWithGradient({c1, c2}, gradient);
            if (sd >= transWidth) return;

            // Curvature h''(d) at centroid
            double hpp = profile.getCurvature(sd);
            if (std::abs(hpp) < 1e-15) return;

            // Cap curvature so max bending strain <= 5%
            double strainLimit = 0.05;
            double hppMax = strainLimit / halfThk;
            if (hpp > hppMax) hpp = hppMax;
            else if (hpp < -hppMax) hpp = -hppMax;

            // Material
            double matE, matNu;
            if (hasYamlMat) {
                matE = E; matNu = nu;
            } else {
                const auto* elem = baseMesh_.getElement(eid);
                if (elem) {
                    const MaterialData* matData = baseMesh_.getElementMaterial(*elem);
                    if (matData && matData->E > 0) {
                        matE = matData->E;
                        matNu = matData->nu;
                    } else {
                        getPartMaterial(matE, matNu);
                    }
                } else {
                    getPartMaterial(matE, matNu);
                }
            }
            if (matE <= 0) return;

            if (elemIsShell) {
                // Shell: compute top (T=+1, d=+shellThk/2) and bottom (T=-1, d=-shellThk/2)
                double dTop = shellThk * 0.5;
                double dBot = -shellThk * 0.5;

                StrainTensor strainTop, strainBot;
                computeStrainFromCurvature(hpp, gradient, dTop, strainTop);
                computeStrainFromCurvature(hpp, gradient, dBot, strainBot);

                // Reverse stress (holds indented shape during DR)
                StressTensor stressTop = StressTensor::fromStrain(strainTop * (-1.0), matE, matNu);
                StressTensor stressBot = StressTensor::fromStrain(strainBot * (-1.0), matE, matNu);

                ElementResult er;
                er.elementId = eid;
                er.isShell = true;
                er.shellThickness = shellThk;
                er.stressTop = stressTop;
                er.stressBottom = stressBot;
                er.strain = strainTop;  // store top strain as representative
                er.stress = stressTop;  // store top stress as representative
                er.isValid = true;
                er.vonMisesStress = stressTop.vonMises();
                er.vonMisesStrain = strainTop.vonMisesStrain();
                accumulatedResults_.push_back(er);
            } else {
                // Solid: original logic
                double nc = cc[normalAxis];
                double d_neutral = nc - nMid;

                StrainTensor strain;
                computeStrainFromCurvature(hpp, gradient, d_neutral, strain);

                StrainTensor reverseStrain = strain * (-1.0);
                StressTensor stress = StressTensor::fromStrain(reverseStrain, matE, matNu);

                ElementResult er;
                er.elementId = eid;
                er.stress = stress;
                er.strain = strain;
                er.isValid = true;
                er.vonMisesStress = stress.vonMises();
                er.vonMisesStrain = strain.vonMisesStrain();
                accumulatedResults_.push_back(er);
            }
        };

        // Base model elements
        for (const auto& [eid, elem] : baseMesh_.getElements()) {
            if (elem.partId == op.targetPid && removedElementIds_.count(eid) == 0) {
                bool elemShell = (elem.type == ElementType::QUAD4);
                computeIndentStress(eid, elem.nodeIds.data(), Element::NUM_NODES, elemShell);
            }
        }
        // Added solid elements
        for (const auto& ae : addedElements_) {
            if (ae.pid == op.targetPid) {
                computeIndentStress(ae.id, ae.nodeIds.data(), 8, false);
            }
        }
        // Added shell elements
        for (const auto& ase : addedShellElements_) {
            if (ase.pid == op.targetPid) {
                // Convert 4-node array to int* for compatibility
                std::array<int, 8> nids = {ase.nodeIds[0], ase.nodeIds[1],
                    ase.nodeIds[2], ase.nodeIds[3], ase.nodeIds[0], ase.nodeIds[1],
                    ase.nodeIds[2], ase.nodeIds[3]};
                computeIndentStress(ase.id, nids.data(), 4, true);
            }
        }
    }

    // 8. Apply indent to each node
    int movedNodes = 0;
    for (int nid : allNodeIds) {
        double x, y, z;
        if (!getNodePos(nid, x, y, z)) continue;

        double x1 = getCoord(x, y, z, inAxis1);
        double x2 = getCoord(x, y, z, inAxis2);
        double n  = getCoord(x, y, z, normalAxis);

        // AABB pre-filter
        if (x1 < filterX1Min || x1 > filterX1Max ||
            x2 < filterX2Min || x2 > filterX2Max) {
            continue;
        }

        // Signed distance
        double d = loop.signedDistance({x1, x2});
        if (d >= transWidth) continue;

        // Profile displacement
        double hSurface = profile.getDisplacement(d);
        if (std::abs(hSurface) < 1e-15) continue;

        // Through-thickness interpolation
        double tFrac;
        if (thickness < 1e-12) {
            tFrac = 1.0;
        } else if (dirSign < 0.0) {
            // Negative direction (e.g. -z): indent surface = max side
            tFrac = (n - nMin) / thickness;
        } else {
            // Positive direction (e.g. +z): indent surface = min side
            tFrac = (nMax - n) / thickness;
        }
        tFrac = std::max(0.0, std::min(1.0, tFrac));

        double h = hSurface * (op.bottomRatio + (1.0 - op.bottomRatio) * tFrac);

        // Apply displacement: node.coord[normalAxis] -= h * dirSign
        double disp = -h * dirSign;

        // Update node position
        double newX = x, newY = y, newZ = z;
        if (normalAxis == 0) newX += disp;
        else if (normalAxis == 1) newY += disp;
        else newZ += disp;

        // Store modified position
        auto it = addedNodeIndex.find(nid);
        if (it != addedNodeIndex.end()) {
            addedNodes_[it->second].x = newX;
            addedNodes_[it->second].y = newY;
            addedNodes_[it->second].z = newZ;
        } else {
            modifiedNodePositions_[nid] = Vector3D(newX, newY, newZ);
        }
        ++movedNodes;
    }

    ++indentedParts_;
    infoMessages.push_back("  Indent PID " + std::to_string(op.targetPid) +
        ": depth=" + std::to_string(op.depth) +
        " r1=" + std::to_string(op.r1) +
        " r2=" + std::to_string(op.r2) +
        " (" + std::to_string(movedNodes) + " nodes moved)");

    return true;
}

bool ModelAssembler::applyFormStrain(const FormStrainOperation& op) {
    // 대상이 인클루드 안에만 있으면 멈춘다 — 주 덱만 고쳐 아무것도 안 바뀐 덱을 내지 않는다(`targetsReachable` · 2026-10-17)
    if (!targetsReachable(op.targetPid > 0 ? std::vector<int>{op.targetPid} : op.targetPids, "formstrain")) return false;
    // Formstrain: compute plastic strain from mesh curvature for shell parts
    // Auto-detect eligible parts: QUAD4 elements + SECTION_SHELL + MAT_024 with SIGY > 0

    int totalElements = 0;
    int processedParts = 0;

    if (op.targetPid > 0) {
        // Single part mode
        auto partIt = baseMesh_.parts.find(op.targetPid);
        if (partIt == baseMesh_.parts.end()) {
            errorMessage_ = "FormStrain: target PID " + std::to_string(op.targetPid) + " not found";
            return false;
        }

        const auto& part = partIt->second;

        // Get material for SIGY
        auto matIt = baseMesh_.materials.find(part.materialId);
        if (matIt == baseMesh_.materials.end() || matIt->second.sigy <= 0) {
            infoMessages.push_back("  FormStrain: PID " + std::to_string(op.targetPid) +
                " has no yield stress (SIGY) - skipped");
            return true;
        }

        double E = matIt->second.E;
        double sigy = matIt->second.sigy;

        // Get thickness
        double thickness = op.shellThickness;
        if (thickness <= 0) {
            auto secIt = baseMesh_.shellSections.find(part.sectionId);
            if (secIt != baseMesh_.shellSections.end()) {
                thickness = secIt->second.thickness;
            }
        }
        if (thickness <= 0) {
            infoMessages.push_back("  FormStrain: PID " + std::to_string(op.targetPid) +
                " has no shell thickness - skipped");
            return true;
        }

        ShellCurvature curvCalc;
        auto results = curvCalc.compute(baseMesh_, op.targetPid, thickness, sigy, E, op.minCurvature);

        if (curvCalc.getNormalWarnings() > 0) {
            infoMessages.push_back("  FormStrain: WARNING - " +
                std::to_string(curvCalc.getNormalWarnings()) +
                " inconsistent normal pairs detected in PID " + std::to_string(op.targetPid));
        }

        // Convert to ElementResult with EPS
        for (const auto& cr : results) {
            ElementResult er;
            er.elementId = cr.elementId;
            er.isValid = true;
            er.isShell = true;
            er.shellThickness = thickness;
            er.epsTop = cr.plasticStrain;
            er.epsBottom = cr.plasticStrain;
            // stress = 0 (springback relaxed state)
            accumulatedResults_.push_back(er);
        }

        totalElements += static_cast<int>(results.size());
        if (!results.empty()) processedParts++;

        infoMessages.push_back("  FormStrain PID " + std::to_string(op.targetPid) +
            ": t=" + std::to_string(thickness) + " SIGY=" + std::to_string(sigy) +
            " E=" + std::to_string(E) +
            " → " + std::to_string(results.size()) + " elements with EPS");

    } else {
        // Auto-detect mode: scan all parts
        for (const auto& [pid, part] : baseMesh_.parts) {
            // Check: shell section exists?
            auto secIt = baseMesh_.shellSections.find(part.sectionId);
            if (secIt == baseMesh_.shellSections.end()) continue;

            double thickness = op.shellThickness;
            if (thickness <= 0) {
                thickness = secIt->second.thickness;
            }
            if (thickness <= 0) continue;

            // Check: material with SIGY?
            auto matIt = baseMesh_.materials.find(part.materialId);
            if (matIt == baseMesh_.materials.end()) continue;
            if (matIt->second.sigy <= 0) continue;

            double E = matIt->second.E;
            double sigy = matIt->second.sigy;

            ShellCurvature curvCalc;
            auto results = curvCalc.compute(baseMesh_, pid, thickness, sigy, E, op.minCurvature);

            if (curvCalc.getNormalWarnings() > 0) {
                infoMessages.push_back("  FormStrain: WARNING - " +
                    std::to_string(curvCalc.getNormalWarnings()) +
                    " inconsistent normal pairs in PID " + std::to_string(pid));
            }

            for (const auto& cr : results) {
                ElementResult er;
                er.elementId = cr.elementId;
                er.isValid = true;
                er.isShell = true;
                er.shellThickness = thickness;
                er.epsTop = cr.plasticStrain;
                er.epsBottom = cr.plasticStrain;
                accumulatedResults_.push_back(er);
            }

            if (!results.empty()) {
                processedParts++;
                totalElements += static_cast<int>(results.size());
                infoMessages.push_back("  FormStrain PID " + std::to_string(pid) +
                    ": t=" + std::to_string(thickness) + " SIGY=" + std::to_string(sigy) +
                    " → " + std::to_string(results.size()) + " elements with EPS");
            }
        }
    }

    formStrainParts_ += processedParts;

    if (processedParts == 0) {
        infoMessages.push_back("  FormStrain: no eligible shell parts found (need SECTION_SHELL + MAT_024 with SIGY > 0)");
    } else {
        infoMessages.push_back("  FormStrain total: " + std::to_string(processedParts) +
            " parts, " + std::to_string(totalElements) + " elements with plastic strain");
    }

    return true;
}

bool ModelAssembler::applyTet10Convert(const Tet10ConvertOperation& op) {
    // 대상이 인클루드 안에만 있으면 멈춘다 — 주 덱만 고쳐 아무것도 안 바뀐 덱을 내지 않는다(`targetsReachable` · 2026-10-17)
    if (!targetsReachable(op.targetPid > 0 ? std::vector<int>{op.targetPid} : op.targetPids, "convert")) return false;
    // 변형 요소 — `_ORTHO` · `_DOF` 는 그대로 절점 줄만 · 그 차수의 변환 옵션은 뗀다(2026-12-04 · 변형 요소 물려주기 규칙)
    if (variantInheritRefused(op.targetPid > 0 ? std::vector<int>{op.targetPid} : op.targetPids, "convert", InheritOp::Convert, op.convertType))
        return false;
    // Build shared edge map: sorted(nA, nB) → midNodeId
    auto getOrCreateMidNode = [&](int nA, int nB) -> int {
        auto key = std::make_pair(std::min(nA, nB), std::max(nA, nB));
        auto it = edgeMidNodeMap_.find(key);
        if (it != edgeMidNodeMap_.end()) {
            return it->second;
        }
        int newId = bumpId(maxNodeId_, "절점 번호");
        const auto& posA = baseMesh_.nodes.at(nA).position;
        const auto& posB = baseMesh_.nodes.at(nB).position;
        addedNodes_.push_back({newId,
            (posA.x + posB.x) * 0.5,
            (posA.y + posB.y) * 0.5,
            (posA.z + posB.z) * 0.5});
        edgeMidNodeMap_[key] = newId;
        return newId;
    };
    size_t midNodesBefore = edgeMidNodeMap_.size();

    // --- TET4 → TET10 ---
    if (op.convertType == "tet10") {
        int elform = (op.elform > 0) ? op.elform : 17;

        std::vector<std::pair<int, const Element*>> targets;
        std::set<int> targetParts;
        for (const auto& [eid, elem] : baseMesh_.elements) {
            if (elem.type != ElementType::TET4) continue;
            if (op.targetPid > 0 && elem.partId != op.targetPid) continue;
            targets.push_back({eid, &elem});
            targetParts.insert(elem.partId);
        }
        if (targets.empty()) {
            infoMessages.push_back("  TET10: no TET4 elements found" +
                (op.targetPid > 0 ? " in part " + std::to_string(op.targetPid) : ""));
            return true;
        }
        for (const auto& [eid, elem] : targets) {
            int n1=elem->nodeIds[0], n2=elem->nodeIds[1], n3=elem->nodeIds[2], n4=elem->nodeIds[3];
            tet10Elements_[eid] = {n1, n2, n3, n4,
                getOrCreateMidNode(n1,n2), getOrCreateMidNode(n2,n3), getOrCreateMidNode(n3,n1),
                getOrCreateMidNode(n1,n4), getOrCreateMidNode(n2,n4), getOrCreateMidNode(n3,n4)};
        }
        for (int pid : targetParts) {
            auto it = baseMesh_.parts.find(pid);
            if (it != baseMesh_.parts.end() && it->second.sectionId > 0)
                solidSectionElforms_[it->second.sectionId] = elform;
        }
        tet10ConvertedCount_ = static_cast<int>(targets.size());
        infoMessages.push_back("  TET10: converted " + std::to_string(tet10ConvertedCount_) +
            " elements, added " + std::to_string(edgeMidNodeMap_.size() - midNodesBefore) +
            " mid-edge nodes, ELFORM -> " + std::to_string(elform));
    }
    // --- HEX8 → HEX20 ---
    else if (op.convertType == "hex20") {
        int elform = (op.elform > 0) ? op.elform : 23;

        std::vector<std::pair<int, const Element*>> targets;
        std::set<int> targetParts;
        size_t already = 0;   // 이미 2차인 맨 카드(그대로 둔다)
        for (const auto& [eid, elem] : baseMesh_.elements) {
            if (elem.type != ElementType::HEX8) continue;
            if (op.targetPid > 0 && elem.partId != op.targetPid) continue;
            // ★이미 2차인 맨 카드(ELFORM 23 의 20 절점 두 줄 카드 · 27 · 64 절점 — 리더가 코너를 HEX8 자리에, 덱 순서 전체 절점을 solidAllNodes 에
            //   담는다)는 다시 바꾸지 않는다(2026-12-04 · 사용자 결정 「열셋 모두 고친다」 7). 예전엔 코너로 중간절점 열둘을 새로 지어 카드를 고쳐
            //   쓰고 옛 중간절점은 고아로 남았다(rc 0 · 절점 60 가운데 고아 12). 옵션 변형(`_H20` …)은 앞 관문이 이미 거절한다
            if (baseMesh_.allNodesOf(eid)) { ++already; continue; }
            targets.push_back({eid, &elem});
            targetParts.insert(elem.partId);
        }
        const std::string alreadyNote = already > 0 ? " (" + std::to_string(already) + " already second-order — unchanged)" : std::string();
        if (targets.empty()) {
            infoMessages.push_back("  HEX20: no HEX8 elements found" +
                (op.targetPid > 0 ? " in part " + std::to_string(op.targetPid) : "") + alreadyNote);
            return true;
        }
        for (const auto& [eid, elem] : targets) {
            const auto& n = elem->nodeIds;
            // LS-DYNA HEX20 mid-edge node convention:
            // Bottom face edges: N9=mid(1,2), N10=mid(2,3), N11=mid(3,4), N12=mid(4,1)
            // Top face edges:    N13=mid(5,6), N14=mid(6,7), N15=mid(7,8), N16=mid(8,5)
            // Vertical edges:    N17=mid(1,5), N18=mid(2,6), N19=mid(3,7), N20=mid(4,8)
            hex20Elements_[eid] = {
                n[0], n[1], n[2], n[3], n[4], n[5], n[6], n[7],
                getOrCreateMidNode(n[0],n[1]), getOrCreateMidNode(n[1],n[2]),
                getOrCreateMidNode(n[2],n[3]), getOrCreateMidNode(n[3],n[0]),
                getOrCreateMidNode(n[4],n[5]), getOrCreateMidNode(n[5],n[6]),
                getOrCreateMidNode(n[6],n[7]), getOrCreateMidNode(n[7],n[4]),
                getOrCreateMidNode(n[0],n[4]), getOrCreateMidNode(n[1],n[5]),
                getOrCreateMidNode(n[2],n[6]), getOrCreateMidNode(n[3],n[7])
            };
        }
        for (int pid : targetParts) {
            auto it = baseMesh_.parts.find(pid);
            if (it != baseMesh_.parts.end() && it->second.sectionId > 0)
                solidSectionElforms_[it->second.sectionId] = elform;
        }
        hex20ConvertedCount_ = static_cast<int>(targets.size());
        infoMessages.push_back("  HEX20: converted " + std::to_string(hex20ConvertedCount_) +
            " elements, added " + std::to_string(edgeMidNodeMap_.size() - midNodesBefore) +
            " mid-edge nodes, ELFORM -> " + std::to_string(elform) + alreadyNote);
    }
    // --- QUAD4 → QUAD8 ---
    else if (op.convertType == "quad8") {
        int elform = (op.elform > 0) ? op.elform : 23;

        std::vector<std::pair<int, const Element*>> targets;
        std::set<int> targetParts;
        for (const auto& [eid, elem] : baseMesh_.elements) {
            if (elem.type != ElementType::QUAD4) continue;
            // Skip TRIA3 (stored as QUAD4 with n4==n3 or n4==0)
            if (elem.nodeIds[3] == elem.nodeIds[2] || elem.nodeIds[3] == 0) continue;
            if (op.targetPid > 0 && elem.partId != op.targetPid) continue;
            targets.push_back({eid, &elem});
            targetParts.insert(elem.partId);
        }
        if (targets.empty()) {
            infoMessages.push_back("  QUAD8: no QUAD4 elements found" +
                (op.targetPid > 0 ? " in part " + std::to_string(op.targetPid) : ""));
            return true;
        }
        for (const auto& [eid, elem] : targets) {
            const auto& n = elem->nodeIds;
            // QUAD8 mid-edge: N5=mid(1,2), N6=mid(2,3), N7=mid(3,4), N8=mid(4,1)
            quad8Elements_[eid] = {
                n[0], n[1], n[2], n[3],
                getOrCreateMidNode(n[0],n[1]), getOrCreateMidNode(n[1],n[2]),
                getOrCreateMidNode(n[2],n[3]), getOrCreateMidNode(n[3],n[0])
            };
        }
        for (int pid : targetParts) {
            auto it = baseMesh_.parts.find(pid);
            if (it != baseMesh_.parts.end() && it->second.sectionId > 0)
                shellSectionElforms_[it->second.sectionId] = elform;
        }
        quad8ConvertedCount_ = static_cast<int>(targets.size());
        infoMessages.push_back("  QUAD8: converted " + std::to_string(quad8ConvertedCount_) +
            " elements, added " + std::to_string(edgeMidNodeMap_.size() - midNodesBefore) +
            " mid-edge nodes, ELFORM -> " + std::to_string(elform));
    }
    // --- TRIA3 → TRIA6 ---
    else if (op.convertType == "tria6") {
        int elform = (op.elform > 0) ? op.elform : 24;

        std::vector<std::pair<int, const Element*>> targets;
        std::set<int> targetParts;
        for (const auto& [eid, elem] : baseMesh_.elements) {
            if (elem.type != ElementType::QUAD4) continue;
            // TRIA3: stored as QUAD4 with n4==n3 or n4==0
            if (elem.nodeIds[3] != elem.nodeIds[2] && elem.nodeIds[3] != 0) continue;
            if (op.targetPid > 0 && elem.partId != op.targetPid) continue;
            targets.push_back({eid, &elem});
            targetParts.insert(elem.partId);
        }
        if (targets.empty()) {
            infoMessages.push_back("  TRIA6: no TRIA3 elements found" +
                (op.targetPid > 0 ? " in part " + std::to_string(op.targetPid) : ""));
            return true;
        }
        for (const auto& [eid, elem] : targets) {
            const auto& n = elem->nodeIds;
            // TRIA6 mid-edge: N4=mid(1,2), N5=mid(2,3), N6=mid(3,1)
            tria6Elements_[eid] = {
                n[0], n[1], n[2],
                getOrCreateMidNode(n[0],n[1]), getOrCreateMidNode(n[1],n[2]),
                getOrCreateMidNode(n[2],n[0])
            };
        }
        for (int pid : targetParts) {
            auto it = baseMesh_.parts.find(pid);
            if (it != baseMesh_.parts.end() && it->second.sectionId > 0)
                shellSectionElforms_[it->second.sectionId] = elform;
        }
        tria6ConvertedCount_ = static_cast<int>(targets.size());
        infoMessages.push_back("  TRIA6: converted " + std::to_string(tria6ConvertedCount_) +
            " elements, added " + std::to_string(edgeMidNodeMap_.size() - midNodesBefore) +
            " mid-edge nodes, ELFORM -> " + std::to_string(elform));
    }
    else {
        errorMessage_ = "Unknown convert type: " + op.convertType;
        return false;
    }

    return true;
}

bool ModelAssembler::applyRefine(const RefineOperation& op) {
    // 대상이 인클루드 안에만 있으면 멈춘다 — 주 덱만 고쳐 아무것도 안 바뀐 덱을 내지 않는다(`targetsReachable` · 2026-10-17)
    if (!targetsReachable(op.targetPid > 0 ? std::vector<int>{op.targetPid} : op.targetPids, "refine")) return false;
    // 변형 요소 — 물려줄 뜻이 정해진 것(`_ORTHO` · 변환 옵션 · 셸 COMPOSITE)은 자식이 부모의 키워드 · 덧카드를 받는다(2026-12-04)
    if (variantInheritRefused(op.targetPid > 0 ? std::vector<int>{op.targetPid} : op.targetPids, "refine", InheritOp::Refine)) return false;
    int curParent = 0;   // 지금 쪼개는 부모가 변형 요소면 그 EID — 아래 add* 가 자식을 addedVariantFrom_ 에 적는다
    // ★맨 두께 셸(*ELEMENT_TSHELL — 리더가 육면체로 담는다)을 쪼갠 자식은 두께 셸이다(2026-12-04 · 사용자 결정 「열셋 모두 고친다」 6 —
    //   물려주기 규칙: 자식은 부모의 키워드를 받는다). 예전엔 자식을 *ELEMENT_SOLID 로 써 두께 셸 파트(*SECTION_TSHELL)에 솔리드 요소가 섞였다.
    //   자식의 절점 차례는 부모의 국소 차례 그대로라(N1-N4 아랫면 · N5-N8 윗면) 두께 방향이 부모와 같다
    bool curTshell = false;
    if (op.ratio != 2 && op.ratio != 3) {
        errorMessage_ = "Refine ratio must be 2 or 3, got " + std::to_string(op.ratio);
        return false;
    }

    // Helper: get or create edge midpoint node (reuses edgeMidNodeMap_)
    auto getOrCreateMidNode = [&](int nA, int nB) -> int {
        auto key = std::make_pair(std::min(nA, nB), std::max(nA, nB));
        auto it = edgeMidNodeMap_.find(key);
        if (it != edgeMidNodeMap_.end()) return it->second;
        int newId = bumpId(maxNodeId_, "절점 번호");
        const auto& pA = baseMesh_.nodes.at(nA).position;
        const auto& pB = baseMesh_.nodes.at(nB).position;
        addedNodes_.push_back({newId, (pA.x+pB.x)*0.5, (pA.y+pB.y)*0.5, (pA.z+pB.z)*0.5});
        edgeMidNodeMap_[key] = newId;
        return newId;
    };

    // Helper: get or create edge third-point node (idx=0: 1/3 from nA, idx=1: 2/3 from nA)
    auto getOrCreateThirdNode = [&](int nA, int nB, int idx) -> int {
        auto edgeKey = std::make_pair(std::min(nA, nB), std::max(nA, nB));
        // Normalize: if nA > nB, flip idx (so third-point is always relative to sorted order)
        int normalIdx = (nA < nB) ? idx : (1 - idx);
        auto key = std::make_pair(edgeKey, normalIdx);
        auto it = edgeThirdNodeMap_.find(key);
        if (it != edgeThirdNodeMap_.end()) return it->second;
        int newId = bumpId(maxNodeId_, "절점 번호");
        const auto& pA = baseMesh_.nodes.at(nA).position;
        const auto& pB = baseMesh_.nodes.at(nB).position;
        double t = (idx == 0) ? (1.0/3.0) : (2.0/3.0);
        addedNodes_.push_back({newId,
            pA.x + t*(pB.x-pA.x), pA.y + t*(pB.y-pA.y), pA.z + t*(pB.z-pA.z)});
        edgeThirdNodeMap_[key] = newId;
        return newId;
    };

    // Helper: get or create face center node (for shared faces between HEX elements)
    auto getOrCreateFaceCenter = [&](int n1, int n2, int n3, int n4) -> int {
        std::array<int,4> arr = {n1,n2,n3,n4};
        std::sort(arr.begin(), arr.end());
        auto key = std::make_tuple(arr[0], arr[1], arr[2], arr[3]);
        auto it = faceCenterNodeMap_.find(key);
        if (it != faceCenterNodeMap_.end()) return it->second;
        int newId = bumpId(maxNodeId_, "절점 번호");
        const auto& p1 = baseMesh_.nodes.at(n1).position;
        const auto& p2 = baseMesh_.nodes.at(n2).position;
        const auto& p3 = baseMesh_.nodes.at(n3).position;
        const auto& p4 = baseMesh_.nodes.at(n4).position;
        addedNodes_.push_back({newId,
            (p1.x+p2.x+p3.x+p4.x)*0.25, (p1.y+p2.y+p3.y+p4.y)*0.25,
            (p1.z+p2.z+p3.z+p4.z)*0.25});
        faceCenterNodeMap_[key] = newId;
        return newId;
    };

    // Helper: create a unique node (no dedup needed - body centers, face interiors)
    auto createNode = [&](double x, double y, double z) -> int {
        int newId = bumpId(maxNodeId_, "절점 번호");
        addedNodes_.push_back({newId, x, y, z});
        return newId;
    };

    // Helper: get node position (original nodes only)
    auto pos = [&](int nid) -> Vector3D {
        return baseMesh_.nodes.at(nid).position;
    };

    // Helper: add a sub-hex element
    auto addHex = [&](int pid, int n1, int n2, int n3, int n4, int n5, int n6, int n7, int n8) {
        int eid = bumpId(maxElementId_, "요소 번호");
        addedElements_.push_back({eid, pid, {n1,n2,n3,n4,n5,n6,n7,n8}, ElementType::HEX8, curTshell});
        if (curParent) addedVariantFrom_[eid] = curParent;
    };

    // Helper: add a sub-tet element (stored as degenerate hex)
    auto addTet = [&](int pid, int n1, int n2, int n3, int n4) {
        int eid = bumpId(maxElementId_, "요소 번호");
        addedElements_.push_back({eid, pid, {n1,n2,n3,n4,n4,n4,n4,n4}, ElementType::TET4, false});
        if (curParent) addedVariantFrom_[eid] = curParent;
    };

    // Helper: add a sub-quad shell element
    auto addQuad = [&](int pid, int n1, int n2, int n3, int n4) {
        int eid = bumpId(maxElementId_, "요소 번호");
        addedShellElements_.push_back({eid, pid, {n1,n2,n3,n4}});
        if (curParent) addedVariantFrom_[eid] = curParent;
    };

    // Helper: add a sub-tri shell element (N4=N3 convention)
    auto addTri = [&](int pid, int n1, int n2, int n3) {
        int eid = bumpId(maxElementId_, "요소 번호");
        addedShellElements_.push_back({eid, pid, {n1,n2,n3,n3}});
        if (curParent) addedVariantFrom_[eid] = curParent;
    };

    // Collect target elements by type
    struct TargetElem { int eid; const Element* elem; };
    std::vector<TargetElem> quadTargets, triTargets, hexTargets, tetTargets;

    for (const auto& [eid, elem] : baseMesh_.elements) {
        if (op.targetPid > 0 && elem.partId != op.targetPid) continue;
        if (removedElementIds_.count(eid)) continue;

        if (elem.type == ElementType::QUAD4) {
            bool isTri = (elem.nodeIds[3] == elem.nodeIds[2] || elem.nodeIds[3] == 0);
            if (isTri)
                triTargets.push_back({eid, &elem});
            else
                quadTargets.push_back({eid, &elem});
        } else if (elem.type == ElementType::HEX8) {
            hexTargets.push_back({eid, &elem});
        } else if (elem.type == ElementType::TET4) {
            if (op.ratio == 3) continue; // TET4 1:3 not supported
            tetTargets.push_back({eid, &elem});
        }
    }

    int totalRefined = 0;
    size_t nodesBefore = addedNodes_.size();

    // ==================== RATIO 1:2 ====================
    if (op.ratio == 2) {
        // --- QUAD4 1:2 → 4 quads ---
        for (const auto& t : quadTargets) {
            const auto& n = t.elem->nodeIds;
            int pid = t.elem->partId;
            removedElementIds_.insert(t.eid);
            curParent = baseMesh_.variantOf(t.eid) ? t.eid : 0;

            int m01 = getOrCreateMidNode(n[0], n[1]);
            int m12 = getOrCreateMidNode(n[1], n[2]);
            int m23 = getOrCreateMidNode(n[2], n[3]);
            int m30 = getOrCreateMidNode(n[3], n[0]);
            // Face center (unique per element for shells - no shared faces)
            auto p0 = pos(n[0]), p1 = pos(n[1]), p2 = pos(n[2]), p3 = pos(n[3]);
            int c = createNode((p0.x+p1.x+p2.x+p3.x)*0.25,
                               (p0.y+p1.y+p2.y+p3.y)*0.25,
                               (p0.z+p1.z+p2.z+p3.z)*0.25);

            addQuad(pid, n[0], m01, c, m30);
            addQuad(pid, m01, n[1], m12, c);
            addQuad(pid, c, m12, n[2], m23);
            addQuad(pid, m30, c, m23, n[3]);
            totalRefined++;
        }

        // --- TRIA3 1:2 → 4 tris ---
        for (const auto& t : triTargets) {
            const auto& n = t.elem->nodeIds;
            int pid = t.elem->partId;
            removedElementIds_.insert(t.eid);
            curParent = baseMesh_.variantOf(t.eid) ? t.eid : 0;

            int m01 = getOrCreateMidNode(n[0], n[1]);
            int m12 = getOrCreateMidNode(n[1], n[2]);
            int m20 = getOrCreateMidNode(n[2], n[0]);

            addTri(pid, n[0], m01, m20);
            addTri(pid, m01, n[1], m12);
            addTri(pid, m20, m12, n[2]);
            addTri(pid, m01, m12, m20);
            totalRefined++;
        }

        // --- TET4 1:2 → 8 tets (Bey method, m03-m12 diagonal) ---
        for (const auto& t : tetTargets) {
            const auto& n = t.elem->nodeIds;
            int pid = t.elem->partId;
            removedElementIds_.insert(t.eid);
            curParent = baseMesh_.variantOf(t.eid) ? t.eid : 0;

            int m01 = getOrCreateMidNode(n[0], n[1]);
            int m02 = getOrCreateMidNode(n[0], n[2]);
            int m03 = getOrCreateMidNode(n[0], n[3]);
            int m12 = getOrCreateMidNode(n[1], n[2]);
            int m13 = getOrCreateMidNode(n[1], n[3]);
            int m23 = getOrCreateMidNode(n[2], n[3]);

            // 4 corner tets
            addTet(pid, n[0], m01, m02, m03);
            addTet(pid, m01, n[1], m12, m13);
            addTet(pid, m02, m12, n[2], m23);
            addTet(pid, m03, m13, m23, n[3]);
            // 4 interior tets (octahedron split along m03-m12 diagonal)
            addTet(pid, m01, m12, m02, m03);
            addTet(pid, m01, m12, m03, m13);
            addTet(pid, m12, m23, m03, m02);
            addTet(pid, m12, m23, m13, m03);
            totalRefined++;
        }

        // --- HEX8 1:2 → 8 hexes ---
        for (const auto& t : hexTargets) {
            const auto& n = t.elem->nodeIds;
            int pid = t.elem->partId;
            removedElementIds_.insert(t.eid);
            curParent = baseMesh_.variantOf(t.eid) ? t.eid : 0;
            curTshell = baseMesh_.thickShellIds.count(t.eid) > 0;   // 맨 두께 셸의 자식은 두께 셸(6)

            // 12 edge midpoints
            int e01 = getOrCreateMidNode(n[0], n[1]);
            int e12 = getOrCreateMidNode(n[1], n[2]);
            int e23 = getOrCreateMidNode(n[2], n[3]);
            int e30 = getOrCreateMidNode(n[3], n[0]);
            int e45 = getOrCreateMidNode(n[4], n[5]);
            int e56 = getOrCreateMidNode(n[5], n[6]);
            int e67 = getOrCreateMidNode(n[6], n[7]);
            int e74 = getOrCreateMidNode(n[7], n[4]);
            int e04 = getOrCreateMidNode(n[0], n[4]);
            int e15 = getOrCreateMidNode(n[1], n[5]);
            int e26 = getOrCreateMidNode(n[2], n[6]);
            int e37 = getOrCreateMidNode(n[3], n[7]);

            // 6 face centers (shared between adjacent elements)
            int fb  = getOrCreateFaceCenter(n[0], n[1], n[2], n[3]); // bottom
            int ft  = getOrCreateFaceCenter(n[4], n[5], n[6], n[7]); // top
            int fim = getOrCreateFaceCenter(n[0], n[3], n[7], n[4]); // i- (x-)
            int fip = getOrCreateFaceCenter(n[1], n[2], n[6], n[5]); // i+ (x+)
            int fjm = getOrCreateFaceCenter(n[0], n[1], n[5], n[4]); // j- (y-)
            int fjp = getOrCreateFaceCenter(n[3], n[2], n[6], n[7]); // j+ (y+)

            // 1 body center (unique)
            auto p0=pos(n[0]), p1=pos(n[1]), p2=pos(n[2]), p3=pos(n[3]);
            auto p4=pos(n[4]), p5=pos(n[5]), p6=pos(n[6]), p7=pos(n[7]);
            int bc = createNode(
                (p0.x+p1.x+p2.x+p3.x+p4.x+p5.x+p6.x+p7.x)*0.125,
                (p0.y+p1.y+p2.y+p3.y+p4.y+p5.y+p6.y+p7.y)*0.125,
                (p0.z+p1.z+p2.z+p3.z+p4.z+p5.z+p6.z+p7.z)*0.125);

            // 8 sub-hexes (one per corner)
            addHex(pid, n[0], e01,  fb,  e30,  e04,  fjm,  bc,  fim);
            addHex(pid, e01,  n[1], e12,  fb,  fjm,  e15,  fip,  bc);
            addHex(pid, fb,   e12,  n[2], e23,  bc,  fip,  e26,  fjp);
            addHex(pid, e30,  fb,   e23,  n[3], fim,  bc,  fjp,  e37);
            addHex(pid, e04,  fjm,  bc,   fim,  n[4], e45,  ft,  e74);
            addHex(pid, fjm,  e15,  fip,  bc,   e45,  n[5], e56,  ft);
            addHex(pid, bc,   fip,  e26,  fjp,  ft,   e56,  n[6], e67);
            addHex(pid, fim,  bc,   fjp,  e37,  e74,  ft,   e67,  n[7]);
            totalRefined++;
        }
    }
    // ==================== RATIO 1:3 ====================
    else if (op.ratio == 3) {
        // --- QUAD4 1:3 → 9 quads ---
        for (const auto& t : quadTargets) {
            const auto& n = t.elem->nodeIds;
            int pid = t.elem->partId;
            removedElementIds_.insert(t.eid);
            curParent = baseMesh_.variantOf(t.eid) ? t.eid : 0;

            // Edge third-points (shared via edgeThirdNodeMap_)
            int t01a = getOrCreateThirdNode(n[0], n[1], 0);
            int t01b = getOrCreateThirdNode(n[0], n[1], 1);
            int t12a = getOrCreateThirdNode(n[1], n[2], 0);
            int t12b = getOrCreateThirdNode(n[1], n[2], 1);
            int t23a = getOrCreateThirdNode(n[2], n[3], 0);
            int t23b = getOrCreateThirdNode(n[2], n[3], 1);
            int t30a = getOrCreateThirdNode(n[3], n[0], 0);
            int t30b = getOrCreateThirdNode(n[3], n[0], 1);

            // 4 interior nodes via bilinear interpolation
            auto p0=pos(n[0]), p1=pos(n[1]), p2=pos(n[2]), p3=pos(n[3]);
            auto bilinear = [&](double s, double t_) -> Vector3D {
                return Vector3D(
                    (1-s)*(1-t_)*p0.x + s*(1-t_)*p1.x + s*t_*p2.x + (1-s)*t_*p3.x,
                    (1-s)*(1-t_)*p0.y + s*(1-t_)*p1.y + s*t_*p2.y + (1-s)*t_*p3.y,
                    (1-s)*(1-t_)*p0.z + s*(1-t_)*p1.z + s*t_*p2.z + (1-s)*t_*p3.z);
            };
            auto v00 = bilinear(1.0/3, 1.0/3);
            auto v10 = bilinear(2.0/3, 1.0/3);
            auto v01 = bilinear(1.0/3, 2.0/3);
            auto v11 = bilinear(2.0/3, 2.0/3);
            int i00 = createNode(v00.x, v00.y, v00.z);
            int i10 = createNode(v10.x, v10.y, v10.z);
            int i01 = createNode(v01.x, v01.y, v01.z);
            int i11 = createNode(v11.x, v11.y, v11.z);

            // 9 sub-quads (3×3 grid, row-major bottom→top)
            addQuad(pid, n[0],  t01a, i00,  t30a);
            addQuad(pid, t01a, t01b, i10,  i00);
            addQuad(pid, t01b, n[1],  t12a, i10);
            addQuad(pid, t30a, i00,  i01,  t30b);
            addQuad(pid, i00,  i10,  i11,  i01);
            addQuad(pid, i10,  t12a, t12b, i11);
            addQuad(pid, t30b, i01,  t23b, n[3]);
            addQuad(pid, i01,  i11,  t23a, t23b);
            addQuad(pid, i11,  t12b, n[2],  t23a);
            totalRefined++;
        }

        // --- TRIA3 1:3 → 9 tris ---
        for (const auto& t : triTargets) {
            const auto& n = t.elem->nodeIds;
            int pid = t.elem->partId;
            removedElementIds_.insert(t.eid);
            curParent = baseMesh_.variantOf(t.eid) ? t.eid : 0;

            // Edge third-points
            int t01a = getOrCreateThirdNode(n[0], n[1], 0);
            int t01b = getOrCreateThirdNode(n[0], n[1], 1);
            int t12a = getOrCreateThirdNode(n[1], n[2], 0);
            int t12b = getOrCreateThirdNode(n[1], n[2], 1);
            int t20a = getOrCreateThirdNode(n[2], n[0], 0);
            int t20b = getOrCreateThirdNode(n[2], n[0], 1);

            // Centroid (unique)
            auto p0=pos(n[0]), p1=pos(n[1]), p2=pos(n[2]);
            int ctr = createNode((p0.x+p1.x+p2.x)/3.0,
                                 (p0.y+p1.y+p2.y)/3.0,
                                 (p0.z+p1.z+p2.z)/3.0);

            // 3 corner tris
            addTri(pid, n[0],  t01a, t20b);
            addTri(pid, t01b, n[1],  t12a);
            addTri(pid, t20a, t12b, n[2]);

            // 6 inner tris (fan around centroid)
            addTri(pid, t01a, t01b, ctr);
            addTri(pid, t01b, t12a, ctr);
            addTri(pid, t12a, t12b, ctr);
            addTri(pid, t12b, t20a, ctr);
            addTri(pid, t20a, t20b, ctr);
            addTri(pid, t20b, t01a, ctr);
            totalRefined++;
        }

        // --- HEX8 1:3 → 27 hexes ---
        // Face interior dedup: canonical bilinear ensures consistent node sharing
        // Key: (sorted_face_4tuple, canonical_sub_index) → nodeId
        std::map<std::pair<std::tuple<int,int,int,int>,int>, int> faceInteriorMap;

        // Helper: get or create face interior node with canonical dedup
        // c0,c1,c2,c3: face corners in element's cyclic order
        // s,t: bilinear params in element's face space (1/3 or 2/3)
        auto getOrCreateFaceInterior = [&](int c0, int c1, int c2, int c3,
                                            double s, double t_) -> int {
            // Compute canonical cyclic ordering (start from min ID, go toward smaller neighbor)
            std::array<int,4> cyclic = {c0, c1, c2, c3};
            int minIdx = 0;
            for (int i = 1; i < 4; ++i)
                if (cyclic[i] < cyclic[minIdx]) minIdx = i;
            bool forward = (cyclic[(minIdx+1)%4] < cyclic[(minIdx+3)%4]);
            std::array<int,4> canonical;
            for (int i = 0; i < 4; ++i)
                canonical[i] = forward ? cyclic[(minIdx+i)%4] : cyclic[(minIdx+4-i)%4];

            // Find where each element corner maps in canonical ordering
            int elemToCan[4];
            for (int i = 0; i < 4; ++i)
                for (int j = 0; j < 4; ++j)
                    if (canonical[j] == cyclic[i]) elemToCan[i] = j;

            // Affine transform (s,t) from element face space to canonical face space
            static const double cST[4][2] = {{0,0},{1,0},{1,1},{0,1}};
            double cs = cST[elemToCan[0]][0], ct = cST[elemToCan[0]][1];
            double a = cST[elemToCan[1]][0]-cs, d = cST[elemToCan[1]][1]-ct;
            double b = cST[elemToCan[3]][0]-cs, e = cST[elemToCan[3]][1]-ct;
            double sp = a*s + b*t_ + cs;
            double tp = d*s + e*t_ + ct;

            // Canonical sub-index from canonical (s',t')
            int si = (sp > 0.4) ? 1 : 0;
            int ti = (tp > 0.4) ? 1 : 0;
            int subIdx = si + 2*ti;

            // Dedup key
            std::array<int,4> sortedF = canonical;
            std::sort(sortedF.begin(), sortedF.end());
            auto fKey = std::make_tuple(sortedF[0], sortedF[1], sortedF[2], sortedF[3]);
            auto fullKey = std::make_pair(fKey, subIdx);
            auto fit = faceInteriorMap.find(fullKey);
            if (fit != faceInteriorMap.end()) return fit->second;

            // Compute position from canonical bilinear (bit-exact for shared faces)
            auto p0=pos(canonical[0]), p1=pos(canonical[1]),
                 p2=pos(canonical[2]), p3=pos(canonical[3]);
            double x = (1-sp)*(1-tp)*p0.x + sp*(1-tp)*p1.x + sp*tp*p2.x + (1-sp)*tp*p3.x;
            double y = (1-sp)*(1-tp)*p0.y + sp*(1-tp)*p1.y + sp*tp*p2.y + (1-sp)*tp*p3.y;
            double z = (1-sp)*(1-tp)*p0.z + sp*(1-tp)*p1.z + sp*tp*p2.z + (1-sp)*tp*p3.z;
            int newId = createNode(x, y, z);
            faceInteriorMap[fullKey] = newId;
            return newId;
        };

        for (const auto& t : hexTargets) {
            const auto& n = t.elem->nodeIds;
            int pid = t.elem->partId;
            removedElementIds_.insert(t.eid);
            curParent = baseMesh_.variantOf(t.eid) ? t.eid : 0;
            curTshell = baseMesh_.thickShellIds.count(t.eid) > 0;   // 맨 두께 셸의 자식은 두께 셸(6)

            // Get corner positions for trilinear (body interior only)
            Vector3D p[8];
            for (int i = 0; i < 8; ++i) p[i] = pos(n[i]);

            auto trilinear = [&](double r, double s, double t_) -> Vector3D {
                double w[8] = {
                    (1-r)*(1-s)*(1-t_), r*(1-s)*(1-t_), r*s*(1-t_), (1-r)*s*(1-t_),
                    (1-r)*(1-s)*t_,     r*(1-s)*t_,     r*s*t_,     (1-r)*s*t_
                };
                Vector3D result(0,0,0);
                for (int i = 0; i < 8; ++i) {
                    result.x += w[i] * p[i].x;
                    result.y += w[i] * p[i].y;
                    result.z += w[i] * p[i].z;
                }
                return result;
            };

            // cornerMap: (ci,cj,ck) → HEX8 node index
            static const int cornerMap[2][2][2] = {
                {{0, 4}, {3, 7}},
                {{1, 5}, {2, 6}}
            };

            // Build 4×4×4 grid of node IDs
            int grid[4][4][4];
            double thirds[4] = {0.0, 1.0/3.0, 2.0/3.0, 1.0};

            for (int gi = 0; gi < 4; ++gi) {
                for (int gj = 0; gj < 4; ++gj) {
                    for (int gk = 0; gk < 4; ++gk) {
                        bool iB = (gi == 0 || gi == 3);
                        bool jB = (gj == 0 || gj == 3);
                        bool kB = (gk == 0 || gk == 3);

                        if (iB && jB && kB) {
                            // Corner node
                            int ci=(gi==0)?0:1, cj=(gj==0)?0:1, ck=(gk==0)?0:1;
                            grid[gi][gj][gk] = n[cornerMap[ci][cj][ck]];
                        }
                        else if (iB && jB && !kB) {
                            int ci=(gi==0)?0:1, cj=(gj==0)?0:1;
                            grid[gi][gj][gk] = getOrCreateThirdNode(
                                n[cornerMap[ci][cj][0]], n[cornerMap[ci][cj][1]], gk-1);
                        }
                        else if (iB && !jB && kB) {
                            int ci=(gi==0)?0:1, ck=(gk==0)?0:1;
                            grid[gi][gj][gk] = getOrCreateThirdNode(
                                n[cornerMap[ci][0][ck]], n[cornerMap[ci][1][ck]], gj-1);
                        }
                        else if (!iB && jB && kB) {
                            int cj=(gj==0)?0:1, ck=(gk==0)?0:1;
                            grid[gi][gj][gk] = getOrCreateThirdNode(
                                n[cornerMap[0][cj][ck]], n[cornerMap[1][cj][ck]], gi-1);
                        }
                        else if (iB && !jB && !kB) {
                            // Face interior: i=const face
                            int ci = (gi==0)?0:1;
                            grid[gi][gj][gk] = getOrCreateFaceInterior(
                                n[cornerMap[ci][0][0]], n[cornerMap[ci][1][0]],
                                n[cornerMap[ci][1][1]], n[cornerMap[ci][0][1]],
                                thirds[gj], thirds[gk]);
                        }
                        else if (!iB && jB && !kB) {
                            // Face interior: j=const face
                            int cj = (gj==0)?0:1;
                            grid[gi][gj][gk] = getOrCreateFaceInterior(
                                n[cornerMap[0][cj][0]], n[cornerMap[1][cj][0]],
                                n[cornerMap[1][cj][1]], n[cornerMap[0][cj][1]],
                                thirds[gi], thirds[gk]);
                        }
                        else if (!iB && !jB && kB) {
                            // Face interior: k=const face
                            int ck = (gk==0)?0:1;
                            grid[gi][gj][gk] = getOrCreateFaceInterior(
                                n[cornerMap[0][0][ck]], n[cornerMap[1][0][ck]],
                                n[cornerMap[1][1][ck]], n[cornerMap[0][1][ck]],
                                thirds[gi], thirds[gj]);
                        }
                        else {
                            // Body interior (unique, no dedup)
                            auto v = trilinear(thirds[gi], thirds[gj], thirds[gk]);
                            grid[gi][gj][gk] = createNode(v.x, v.y, v.z);
                        }
                    }
                }
            }

            // 3×3×3 = 27 sub-hexes
            for (int si = 0; si < 3; ++si) {
                for (int sj = 0; sj < 3; ++sj) {
                    for (int sk = 0; sk < 3; ++sk) {
                        addHex(pid,
                            grid[si][sj][sk],     grid[si+1][sj][sk],
                            grid[si+1][sj+1][sk], grid[si][sj+1][sk],
                            grid[si][sj][sk+1],   grid[si+1][sj][sk+1],
                            grid[si+1][sj+1][sk+1], grid[si][sj+1][sk+1]);
                    }
                }
            }
            totalRefined++;
        }

        // TET4 1:3 not supported - already filtered out above
    }

    if (totalRefined == 0) {
        infoMessages.push_back("  Refine 1:" + std::to_string(op.ratio) +
            ": no eligible elements found" +
            (op.targetPid > 0 ? " in part " + std::to_string(op.targetPid) : ""));
        return true;
    }

    size_t nodesAdded = addedNodes_.size() - nodesBefore;
    infoMessages.push_back("  Refine 1:" + std::to_string(op.ratio) +
        ": refined " + std::to_string(totalRefined) + " elements, added " +
        std::to_string(nodesAdded) + " nodes");

    return true;
}

std::string ModelAssembler::formatTet10ElementLine(int eid, int pid, const std::array<int, 10>& nodes,
                                                   int fw) const {
    std::ostringstream oss;
    // Card 1: EID PID
    oss << std::setw(fw) << eid << std::setw(fw) << pid << "\n";
    // Card 2: N1-N10
    for (int i = 0; i < 10; ++i) {
        oss << std::setw(fw) << nodes[i];
    }
    return oss.str();
}

std::string ModelAssembler::formatHex20ElementLine(int eid, int pid, const std::array<int, 20>& nodes,
                                                   int fw) const {
    std::ostringstream oss;
    // Card 1: EID PID
    oss << std::setw(fw) << eid << std::setw(fw) << pid << "\n";
    // Card 2: N1-N10 (first 10 nodes)
    for (int i = 0; i < 10; ++i) {
        oss << std::setw(fw) << nodes[i];
    }
    oss << "\n";
    // Card 3: N11-N20 (remaining 10 nodes)
    for (int i = 10; i < 20; ++i) {
        oss << std::setw(fw) << nodes[i];
    }
    return oss.str();
}

std::string ModelAssembler::formatQuad8ElementLine(int eid, int pid, const std::array<int, 8>& nodes,
                                                   int fw) const {
    std::ostringstream oss;
    // Single line: EID PID N1-N8
    oss << std::setw(fw) << eid << std::setw(fw) << pid;
    for (int i = 0; i < 8; ++i) {
        oss << std::setw(fw) << nodes[i];
    }
    return oss.str();
}

std::string ModelAssembler::formatTria6ElementLine(int eid, int pid, const std::array<int, 6>& nodes,
                                                   int fw) const {
    std::ostringstream oss;
    // Single line: EID PID N1-N6 N7(0) N8(0)
    oss << std::setw(fw) << eid << std::setw(fw) << pid;
    for (int i = 0; i < 6; ++i) {
        oss << std::setw(fw) << nodes[i];
    }
    oss << std::setw(fw) << 0 << std::setw(fw) << 0;
    return oss.str();
}

bool ModelAssembler::applyElform(const ElformOperation& op) {
    // 대상이 인클루드 안에만 있으면 멈춘다 — 주 덱만 고쳐 아무것도 안 바뀐 덱을 내지 않는다(`targetsReachable` · 2026-10-17)
    if (!targetsReachable(op.targetPid > 0 ? std::vector<int>{op.targetPid} : op.targetPids, "elform")) return false;
    // ELFORM alias mapping: string → int
    static const std::map<std::string, int> solidElformAliases = {
        // HEX8 linear
        {"constant_stress", 1},
        {"fully_integrated", 2},
        {"fully_integrated_qm", 3},
        {"fully_integrated_nodal", -1},
        {"fully_integrated_reduced", -2},
        // TET4 linear
        {"tet4", 13},
        {"tet4_10pt", 10},
        {"tet4_60", 60},
        // Quadratic
        {"tet10", 17},
        {"tet10_16", 16},
        {"hex20", 23}
    };

    static const std::map<std::string, int> shellElformAliases = {
        // QUAD4 linear
        {"belytschko_tsay", 2},
        {"fully_integrated_shell", 16},
        {"hughes_liu", 1},
        // Quadratic
        {"quad8", 23},
        {"tria6", 24}
    };

    // Parse target_elform (may be int string or alias)
    int targetElform = 0;
    bool isShell = false;
    try {
        targetElform = std::stoi(op.targetElform);
    } catch (...) {
        // Try alias lookup
        auto sit = solidElformAliases.find(op.targetElform);
        if (sit != solidElformAliases.end()) {
            targetElform = sit->second;
            isShell = false;
        } else {
            auto hit = shellElformAliases.find(op.targetElform);
            if (hit != shellElformAliases.end()) {
                targetElform = hit->second;
                isShell = true;
            } else {
                errorMessage_ = "Unknown ELFORM alias: " + op.targetElform;
                return false;
            }
        }
    }

    // Determine element type (solid vs shell) if not inferred from alias
    // For numeric ELFORM, we infer from value:
    //   23 is ambiguous (HEX20 or QUAD8), default to solid unless part has shells
    //   For now, check target part types
    if (!isShell && targetElform > 0) {
        // Auto-detect: check if target parts have shell elements
        std::vector<int> targetParts;
        if (op.targetPid == 0) {
            for (const auto& [pid, part] : baseMesh_.parts) {
                targetParts.push_back(pid);
            }
        } else {
            targetParts.push_back(op.targetPid);
        }

        // Check if any target part has shell elements
        for (int pid : targetParts) {
            for (const auto& [eid, elem] : baseMesh_.elements) {
                if (elem.partId == pid && elem.type == ElementType::QUAD4) {
                    isShell = true;
                    break;
                }
            }
            if (isShell) break;
        }
    }

    // Determine operation mode based on target ELFORM and base model format
    enum class Mode { SAME_ORDER, UPGRADE, DOWNGRADE };
    Mode mode = Mode::SAME_ORDER;

    // Quadratic ELFORMs trigger upgrade
    const std::set<int> quadraticElforms = {17, 16, 23, 24};
    const std::set<int> linearElforms = {1, 2, 3, -1, -2, 10, 13, 60, 4, 16};

    // Detect if base model has quadratic elements
    // Solid: multi-line format (2-3 tokens per header line)
    // Shell: QUAD8=10 tokens (eid+pid+8nodes), TRIA6=10 tokens (eid+pid+6nodes+0+0)
    bool hasQuadraticSolid = false;
    bool hasQuadraticShell = false;
    bool inSolidSection = false;
    bool inShellSection = false;
    for (const auto& line : rawLines_) {
        std::string trimmed = line;
        size_t start = trimmed.find_first_not_of(" \t");
        if (start != std::string::npos) trimmed = trimmed.substr(start);
        else trimmed.clear();

        const bool kwLine = deckscan::isKeywordLine(line);   // 1열 규칙(3차 7판) — 들여 쓴 `  *ELEMENT_…` 글은 블록을 열지 않는다
        if (kwLine && trimmed.find("*ELEMENT_SOLID") == 0) {
            inSolidSection = true; inShellSection = false;
        } else if (kwLine && trimmed.find("*ELEMENT_SHELL") == 0) {
            inShellSection = true; inSolidSection = false;
        } else if (kwLine) {
            inSolidSection = false; inShellSection = false;
        } else if ((inSolidSection || inShellSection) && !trimmed.empty() && trimmed[0] != '$') {
            int tokenCount = 0;
            std::istringstream iss(line);
            std::string token;
            while (iss >> token) tokenCount++;

            if (inSolidSection && tokenCount >= 2 && tokenCount <= 3) {
                hasQuadraticSolid = true;
            }
            if (inShellSection && tokenCount >= 9) {
                // QUAD4=6 tokens, QUAD8/TRIA6=10 tokens
                hasQuadraticShell = true;
            }
        }
    }

    // ★2차 솔리드는 리더가 안다(2026-12-04 · D17) — 위 토큰 수 짐작은 두 줄 꼴(Card 1 = EID PID)의 1차 솔리드 · 옵션 변형(ORTHO 의 Card 1 ·
    //   A · D 줄)도 「2차」 로 보아 내림 모드로 들어가 그 카드를 한 줄로 고쳐 썼다(ORTHO 의 방향 줄이 사라진 깨진 블록). 솔리드는 메시가 담은
    //   2차 요소(전체 절점 · TET10 · 앞 처리가 올린 것)가 있을 때만 2차로 본다. 셸은 그대로(토큰 9 개 이상 — QUAD8 · TRIA6 의 한 줄)
    hasQuadraticSolid = !tet10Elements_.empty() || !hex20Elements_.empty();
    for (const auto& [eid, elem] : baseMesh_.elements) {
        if (hasQuadraticSolid) break;
        if (removedElementIds_.count(eid)) continue;
        if (elem.type == ElementType::TET10 || baseMesh_.allNodesOf(eid)) hasQuadraticSolid = true;
    }

    if (quadraticElforms.count(targetElform)) {
        mode = Mode::UPGRADE;
    } else if (linearElforms.count(targetElform) && (hasQuadraticSolid || (isShell && hasQuadraticShell))) {
        mode = Mode::DOWNGRADE;
    }
    // Otherwise mode stays SAME_ORDER

    // Collect target parts and their sections
    std::vector<int> targetParts;
    if (op.targetPid == 0) {
        for (const auto& [pid, part] : baseMesh_.parts) {
            targetParts.push_back(pid);
        }
    } else {
        if (baseMesh_.parts.find(op.targetPid) == baseMesh_.parts.end()) {
            errorMessage_ = "elform: part " + std::to_string(op.targetPid) + " not found";
            return false;
        }
        targetParts.push_back(op.targetPid);
    }

    // Register target ELFORM in section maps
    for (int pid : targetParts) {
        auto it = baseMesh_.parts.find(pid);
        if (it != baseMesh_.parts.end() && it->second.sectionId > 0) {
            if (isShell) {
                shellSectionElforms_[it->second.sectionId] = targetElform;
            } else {
                solidSectionElforms_[it->second.sectionId] = targetElform;
            }
        }
    }

    // ★변환 옵션을 1차 ELFORM 으로 — 옵션을 뗀다(2026-12-04 · 사용자 결정 「열셋 모두 고친다」 9). `_TET4TOTET10` · `_H8TOH20` · `_H8TOH27` ·
    //   `_H8TOH64` 는 덱에 1차 절점(4 · 8)만 들고 LS-DYNA 가 초기화 때 2차로 바꾼다 — 섹션 ELFORM 이 2차여야 한다(Vol_I *ELEMENT_SOLID
    //   Remark 1 「the element type must be specified as either 16 or 17」). 예전엔 1차 ELFORM(13 · 2 …)을 섹션에 쓰고 옵션 키워드를 그대로
    //   두었다(rc 0 — 옵션과 섹션이 어긋난 덱). 이제 그 카드를 맨 *ELEMENT_SOLID 의 같은 절점 카드로 옮긴다(쓰기의 orderMoved). 다른 옵션과
    //   쌓은 꼴은 거절(inheritBlock — 결정 거리)
    if (!quadraticElforms.count(targetElform) && !isShell && !baseMesh_.elementVariants.empty()) {
        std::set<int> want(targetParts.begin(), targetParts.end());
        std::vector<int> convEids;
        std::vector<int> convPids;
        for (const auto& [eid, v] : baseMesh_.elementVariants) {
            if (removedElementIds_.count(eid) || v.kw < 0 || static_cast<size_t>(v.kw) >= baseMesh_.variantKeywords.size()) continue;
            auto it = baseMesh_.elements.find(eid);
            if (it == baseMesh_.elements.end() || !want.count(it->second.partId)) continue;
            if (!parseElementKeyword(baseMesh_.variantKeywords[static_cast<size_t>(v.kw)]).conversion) continue;
            convEids.push_back(eid);
            convPids.push_back(it->second.partId);
        }
        if (!convPids.empty() && variantInheritRefused(convPids, "elform", InheritOp::ElformDown)) return false;
        for (int eid : convEids) downgradeElementIds_.insert(eid);
        if (!convEids.empty())
            infoMessages.push_back("  ELFORM: conversion option dropped from " + std::to_string(convEids.size()) +
                                   " element(s) — written as plain *ELEMENT_SOLID cards (ELFORM " + std::to_string(targetElform) + ")");
    }

    // Handle different modes
    if (mode == Mode::SAME_ORDER) {
        // Case A: Only ELFORM change, no element connectivity change
        infoMessages.push_back("  ELFORM: changed to " + std::to_string(targetElform) +
                               " for " + std::to_string(targetParts.size()) + " part(s)");
        return true;
    }
    else if (mode == Mode::UPGRADE) {
        // Case B: Linear → Quadratic (reuse applyTet10Convert logic)
        Tet10ConvertOperation convOp;
        convOp.targetPid = op.targetPid;
        convOp.elform = targetElform;

        // Determine convert type from target ELFORM
        if (targetElform == 17 || targetElform == 16) {
            convOp.convertType = "tet10";
        } else if (targetElform == 23 && !isShell) {
            convOp.convertType = "hex20";
        } else if (targetElform == 23 && isShell) {
            convOp.convertType = "quad8";
        } else if (targetElform == 24) {
            convOp.convertType = "tria6";
        } else {
            errorMessage_ = "elform: unsupported upgrade ELFORM " + std::to_string(targetElform);
            return false;
        }

        return applyTet10Convert(convOp);
    }
    else if (mode == Mode::DOWNGRADE) {
        // Case C: Quadratic → Linear (mark elements for downgrade)
        // Collect elements from target parts
        int downgradeCount = 0;
        std::vector<int> variantHit;   // 내릴 2차 솔리드 가운데 옵션 변형(D17 — 덧카드를 한 줄 카드에 물려줄 수 없다)
        for (int pid : targetParts) {
            for (const auto& [eid, elem] : baseMesh_.elements) {
                if (elem.partId == pid) {
                    // 솔리드는 2차인 요소만 내린다(1차 솔리드를 한 줄로 고쳐 쓰지 않는다 · D17). 셸은 예전 그대로(쓰기 길이 줄 토큰으로 가른다)
                    const bool solid = elem.type != ElementType::QUAD4;
                    if (solid && !(elem.type == ElementType::TET10 || baseMesh_.allNodesOf(eid) ||
                                   tet10Elements_.count(eid) || hex20Elements_.count(eid)))
                        continue;
                    // 변형 — `_ORTHO` · `_DOF` 는 그대로 절점 줄만 8 절점으로 · 절점 수 옵션(`_H20` …)은 떼고(2026-12-04 · 물려주기 규칙)
                    if (baseMesh_.variantOf(eid) && !inheritBlock(eid, InheritOp::ElformDown).empty()) { variantHit.push_back(elem.partId); continue; }
                    downgradeElementIds_.insert(eid);
                    downgradeCount++;
                }
            }
        }
        if (!variantHit.empty() && variantInheritRefused(variantHit, "elform", InheritOp::ElformDown)) return false;

        infoMessages.push_back("  ELFORM: downgrade to " + std::to_string(targetElform) +
                               " (" + std::to_string(downgradeCount) + " elements)");
        return true;
    }

    return true;
}

// ============================================================================
// Disconnect operation
// ============================================================================
bool ModelAssembler::applyDisconnect(const DisconnectOperation& op) {
    // 대상이 인클루드 안에만 있으면 멈춘다 — 주 덱만 고쳐 아무것도 안 바뀐 덱을 내지 않는다(`targetsReachable` · 2026-10-17)
    if (!targetsReachable({op.targetPid}, "disconnect")) return false;
    // --- Build active element map (baseMesh_ not-removed + addedElements_ not-removed) ---
    struct ElemData {
        int pid;
        std::array<int, 8> nodeIds;
        bool isTet;
        bool isPenta;
        bool fromAdded;   // true = from addedElements_
        int addedIdx;     // index into addedElements_ (if fromAdded)
    };
    std::map<int, ElemData> activeElems;

    auto isTetNodeIds = [](const std::array<int,8>& nids) -> bool {
        return nids[4] == nids[3] && nids[5] == nids[3] &&
               nids[6] == nids[3] && nids[7] == nids[3];
    };
    auto isPentaNodeIds = [](const std::array<int,8>& nids) -> bool {
        return nids[2] == nids[3] && nids[6] == nids[7] && nids[4] != nids[3];
    };

    for (const auto& [eid, elem] : baseMesh_.elements) {
        if (removedElementIds_.count(eid)) continue;
        if (elem.type == ElementType::QUAD4) continue;
        bool isTet = (elem.type == ElementType::TET4 || isTetNodeIds(elem.nodeIds));
        bool isPenta = (elem.type == ElementType::PENTA6 || (!isTet && isPentaNodeIds(elem.nodeIds)));
        activeElems[eid] = {elem.partId, elem.nodeIds, isTet, isPenta, false, -1};
    }
    for (int i = 0; i < static_cast<int>(addedElements_.size()); ++i) {
        const auto& ae = addedElements_[i];
        if (removedElementIds_.count(ae.id)) continue;
        if (ae.isTshell) continue;
        bool isTet = isTetNodeIds(ae.nodeIds);
        bool isPenta = (!isTet && isPentaNodeIds(ae.nodeIds));
        activeElems[ae.id] = {ae.pid, ae.nodeIds, isTet, isPenta, true, i};
    }

    // Helper: get node position from baseMesh_ or addedNodes_
    auto getNodeXYZ = [&](int nid, double& x, double& y, double& z) {
        auto it = baseMesh_.nodes.find(nid);
        if (it != baseMesh_.nodes.end()) {
            x = it->second.position.x; y = it->second.position.y; z = it->second.position.z;
            return;
        }
        for (const auto& an : addedNodes_) {
            if (an.id == nid) { x = an.x; y = an.y; z = an.z; return; }
        }
        x = y = z = 0.0;
    };

    // Helper: get HEX8 face nodes from nodeIds array
    auto getHexFaceNodes = [](const std::array<int,8>& nids, int faceIdx) -> std::array<int,4> {
        auto ln = Element::getFaceLocalNodes(faceIdx);
        return {nids[ln[0]], nids[ln[1]], nids[ln[2]], nids[ln[3]]};
    };

    // Helper: update element connectivity (baseMesh_ or addedElements_)
    auto updateElemNodes = [&](int eid, const std::array<int,8>& newNodes) {
        auto& ed = activeElems.at(eid);
        ed.nodeIds = newNodes;
        if (ed.fromAdded) {
            addedElements_[ed.addedIdx].nodeIds = newNodes;
        } else {
            modifiedElementNodes_[eid] = newNodes;
        }
    };

    // --- Shell (QUAD4) active element map ---
    struct ShellElemData {
        int pid;
        std::array<int, 8> nodeIds;  // 8 for TSHELL, only 4 used for regular shells
        bool fromAdded;
        int addedIdx;
    };
    std::map<int, ShellElemData> activeShellElems;

    for (const auto& [eid, elem] : baseMesh_.elements) {
        if (removedElementIds_.count(eid)) continue;
        if (elem.type != ElementType::QUAD4) continue;
        activeShellElems[eid] = {elem.partId,
            {elem.nodeIds[0], elem.nodeIds[1], elem.nodeIds[2], elem.nodeIds[3]},
            false, -1};
    }
    for (int i = 0; i < static_cast<int>(addedShellElements_.size()); ++i) {
        const auto& ae = addedShellElements_[i];
        if (removedElementIds_.count(ae.id)) continue;
        activeShellElems[ae.id] = {ae.pid, ae.nodeIds, true, i};
    }

    auto updateShellElemNodes = [&](int eid, const std::array<int,8>& newNodes) {
        auto& sed = activeShellElems.at(eid);
        sed.nodeIds = newNodes;
        if (sed.fromAdded) {
            addedShellElements_[sed.addedIdx].nodeIds = newNodes;
        } else {
            // modifiedShellElementNodes_ expects array<int,4>, only copy first 4
            std::array<int, 4> nodes4 = {newNodes[0], newNodes[1], newNodes[2], newNodes[3]};
            modifiedShellElementNodes_[eid] = nodes4;
        }
    };

    // --- Step 1: Collect target elements ---
    std::vector<int> targetElems;
    for (const auto& [eid, ed] : activeElems) {
        if (op.targetPid != 0 && ed.pid != op.targetPid) continue;
        targetElems.push_back(eid);
    }
    std::vector<int> targetShellElems;
    for (const auto& [eid, sed] : activeShellElems) {
        if (op.targetPid != 0 && sed.pid != op.targetPid) continue;
        targetShellElems.push_back(eid);
    }

    if (targetElems.empty() && targetShellElems.empty()) {
        errorMessage_ = "disconnect: no elements found for target";
        return false;
    }

    using FaceKey = std::array<int, 4>;
    // ★2차 솔리드(2026-12-04 · 사용자 결정 「2차 · 두께 셸 기존 결함」) — 붙은 면의 **중간절점**도 PID 마다 나눈다. 다루는 꼴은 덱 차례가
    //   모서리 표(`topo::edgesOf`)와 같은 둘 — 20 절점 육면체(N9-N20 = 모서리 12 의 가운데 · convert hex20 과 같은 차례)와 10 절점 사면체
    //   (N5-N10). 예전엔 코너만 나눠 중간절점이 두 파트에 그대로 묶였고, 고친 카드를 코너 여덟의 한 줄로 써 20 절점 카드가 깨졌다(rc 0)
    std::map<int, const std::vector<int>*> secondOrder;   // 대상 2차 솔리드 EID → 덱 차례 전체 절점
    for (int eid : targetElems) {
        const auto& ed = activeElems.at(eid);
        if (ed.fromAdded) continue;
        const auto* all = baseMesh_.allNodesOf(eid);
        if (!all) continue;
        const auto& el = baseMesh_.elements.at(eid);
        const bool hex20 = all->size() == 20 && !ed.isTet && !ed.isPenta;
        const bool tet10 = all->size() == 10 && el.type == ElementType::TET10;
        if (!hex20 && !tet10 && op.mode != "full") {
            errorMessage_ = "disconnect: 2차 솔리드 " + std::to_string(eid) + "(절점 " + std::to_string(all->size()) + " 개)는 나누지 못한다 — 붙은 면의 "
                            "중간절점을 나누는 것은 20 절점 육면체 · 10 절점 사면체뿐이다 — 그 파트를 빼고 돌린다 — 출력 파일을 쓰지 않았습니다";
            return false;
        }
        secondOrder[eid] = all;
    }
    // 2차 솔리드의 한 면(코너 번호 묶음)에 놓인 중간절점 — 두 끝이 그 면의 코너인 모서리의 가운데
    auto faceMidsides = [&](int eid, const FaceKey& face, const std::function<void(int)>& f) {
        auto it = secondOrder.find(eid);
        if (it == secondOrder.end()) return;
        const auto& all = *it->second;
        const bool tet = activeElems.at(eid).isTet;
        const auto& E = topo::edgesOf(tet ? ElementType::TET4 : ElementType::HEX8);
        const size_t nc = tet ? 4u : 8u;
        auto onFace = [&](int n) { return std::find(face.begin(), face.end(), n) != face.end(); };
        for (size_t k = 0; k < E.size() && nc + k < all.size(); ++k)
            if (onFace(all[static_cast<size_t>(E[k].first)]) && onFace(all[static_cast<size_t>(E[k].second)])) f(all[nc + k]);
    };

    // --- Step 2: Build face adjacency ---
    struct FaceEntry { int elemId; int faceIdx; };
    std::map<FaceKey, std::vector<FaceEntry>> faceToElements;

    auto makeFaceKey = [](const std::array<int, 4>& faceNodes) -> FaceKey {
        FaceKey key = faceNodes;
        std::sort(key.begin(), key.end());
        return key;
    };

    for (int eid : targetElems) {
        const auto& ed = activeElems.at(eid);
        if (ed.isTet) {
            // 면 표는 **위상 정본**(`topo::facesOf`)을 쓴다. 여기 손으로 적은 사본이 있었는데
            // 면마다 **같은 순환**이었다({0,3,2} ≡ {2,0,3}) — 아래 `f` 가 밖으로 새어 나가
            // 뒤에서 다시 쓰이므로 그 동일성이 중요하다. 사본을 둘 이유는 없다.
            const auto& TF = topo::facesOf(ElementType::TET4);
            for (int f = 0; f < static_cast<int>(TF.size()); ++f) {
                const int* v = TF[f].v;
                // ★세 절점을 먼저 가지런히 놓고 **가장 큰 것**을 넷째 칸에 겹친다(2026-12-04) — 예전엔 면 표의 셋째 절점을 겹친 뒤
                //   가지런히 놓아, 같은 면도 두 사면체가 셋째로 둔 절점이 다르면 열쇠가 달랐다({2,3,4,4} · {2,3,3,4}) — 붙은 사면체 면을
                //   못 찾아 「no inter-part faces found」 였다(10 절점 사면체 시험에서 봄 · 4 절점도 같다)
                std::array<int, 3> tri = {ed.nodeIds[v[0]], ed.nodeIds[v[1]], ed.nodeIds[v[2]]};
                std::sort(tri.begin(), tri.end());
                FaceKey key = {tri[0], tri[1], tri[2], tri[2]};
                faceToElements[key].push_back({eid, f});
            }
        } else {
            // `getHexFaceNodes` 도 같은 정본을 탄다(`Element::getFaceLocalNodes` → topo 육면체).
            for (int f = 0; f < Element::NUM_FACES; ++f) {
                auto faceNodes = getHexFaceNodes(ed.nodeIds, f);
                // Skip degenerate faces (PENTA6 face 3: n2,n2,n6,n6)
                if (faceNodes[0] == faceNodes[1] && faceNodes[2] == faceNodes[3]) continue;
                FaceKey key = makeFaceKey(faceNodes);
                faceToElements[key].push_back({eid, f});
            }
        }
    }

    // --- Step 2b: Shell face adjacency (QUAD4 shell: all 4 nodes = face key) ---
    // Two QUAD4 shell elements sharing all 4 nodes (coincident faces) = interface
    struct ShellSharedFace {
        int elem1;
        int elem2;
        FaceKey faceKey;  // sorted 4 node IDs
        bool interPart;
    };
    std::vector<ShellSharedFace> shellSharedFaces;
    {
        std::map<FaceKey, std::vector<int>> shellFaceToElems;  // faceKey → [elemIds]
        for (int eid : targetShellElems) {
            const auto& sed = activeShellElems.at(eid);
            FaceKey key = {sed.nodeIds[0], sed.nodeIds[1], sed.nodeIds[2], sed.nodeIds[3]};
            std::sort(key.begin(), key.end());
            shellFaceToElems[key].push_back(eid);
        }
        for (const auto& [faceKey, elems] : shellFaceToElems) {
            if (elems.size() == 2) {
                int pid1 = activeShellElems.at(elems[0]).pid;
                int pid2 = activeShellElems.at(elems[1]).pid;
                shellSharedFaces.push_back({elems[0], elems[1], faceKey, pid1 != pid2});
            }
        }
    }

    // --- Step 3: Identify shared solid faces ---
    struct SharedFace {
        int elem1, face1;
        int elem2, face2;
        FaceKey faceKey;
        bool interPart;
    };
    std::vector<SharedFace> sharedFaces;

    for (const auto& [faceKey, entries] : faceToElements) {
        if (entries.size() == 2) {
            int pid1 = activeElems.at(entries[0].elemId).pid;
            int pid2 = activeElems.at(entries[1].elemId).pid;
            sharedFaces.push_back({
                entries[0].elemId, entries[0].faceIdx,
                entries[1].elemId, entries[1].faceIdx,
                faceKey, pid1 != pid2
            });
        }
    }

    // --- Mode dispatch ---
    if (op.mode == "full") {
        // ===== MODE 1: Full Disconnect (Peridynamics) =====
        // ★두께 셸은 페리다이나믹 솔리드(ELFORM 48 · *SECTION_SOLID_PERI)로 바꾸지 않는다(2026-12-04) — 그 파트의 섹션은 *SECTION_TSHELL 이라
        //   예전엔 요소를 *ELEMENT_SOLID 로 옮겨 쓰고 같은 SECID 의 *SECTION_SOLID_PERI 를 더해 SECID 가 둘인 덱을 냈다(rc 0). 두께 셸을 솔리드
        //   입자로 바꿀지는 정하지 않았다 — 그 파트를 빼고 돌린다
        {
            std::vector<int> ts;
            for (int eid : targetElems)
                if (!activeElems.at(eid).fromAdded && baseMesh_.thickShellIds.count(eid)) ts.push_back(eid);
            if (!ts.empty()) {
                errorMessage_ = "disconnect: mode full 은 두께 셸(*ELEMENT_TSHELL) " + std::to_string(ts.size()) + " 개(첫 EID " + std::to_string(ts.front()) +
                                " · PID " + std::to_string(activeElems.at(ts.front()).pid) + ")를 페리다이나믹 솔리드로 바꾸지 않는다 — target_pid 로 그 파트를 "
                                "빼거나 mode czm · mefem 을 쓴다 — 출력 파일을 쓰지 않았습니다";
                return false;
            }
        }
        int newNodeCount = 0;
        for (int eid : targetElems) {
            const auto& ed = activeElems.at(eid);
            int nodeCount = ed.isTet ? 4 : (ed.isPenta ? 6 : 8);
            std::array<int, 8> newNodeIds;

            for (int n = 0; n < nodeCount; ++n) {
                int origId = ed.nodeIds[n];
                double x, y, z;
                getNodeXYZ(origId, x, y, z);
                int newId = bumpId(maxNodeId_, "절점 번호");
                addedNodes_.push_back({newId, x, y, z});
                newNodeIds[n] = newId;
                newNodeCount++;
            }
            if (ed.isTet) {
                for (int n = 4; n < 8; ++n) newNodeIds[n] = newNodeIds[3];
            } else if (ed.isPenta) {
                newNodeIds[3] = newNodeIds[2];  // n4=n3
                newNodeIds[7] = newNodeIds[6];  // n8=n7
            }

            removedElementIds_.insert(eid);
            ElementType etype = ed.isTet ? ElementType::TET4 : (ed.isPenta ? ElementType::PENTA6 : ElementType::HEX8);
            addedElements_.push_back({eid, ed.pid, newNodeIds, etype, false});
        }

        // Register sections for SECTION_SOLID_PERI conversion
        std::set<int> seenSecIds;
        for (int eid : targetElems) {
            const auto& ed = activeElems.at(eid);
            auto pit = baseMesh_.parts.find(ed.pid);
            if (pit != baseMesh_.parts.end() && pit->second.sectionId > 0) {
                int secId = pit->second.sectionId;
                periSectionIds_.insert(secId);
                if (!seenSecIds.count(secId)) {
                    seenSecIds.insert(secId);
                    std::ostringstream kw;
                    kw << "$# SECTION_SOLID_PERI generated by disconnect (full)\n";
                    kw << "$#  secid    elform\n";
                    kw << std::setw(10) << secId << std::setw(10) << 48 << "\n";
                    kw << "$#      dr     ptype\n";
                    kw << "      1.01         1\n";
                    addedKeywordBlocks_.push_back("*SECTION_SOLID_PERI\n" + kw.str());
                }
            }
        }

        infoMessages.push_back("  Disconnect (full): " + std::to_string(targetElems.size()) +
                               " elements, " + std::to_string(newNodeCount) + " new nodes");
        return true;
    }
    else if (op.mode == "czm" || op.mode == "mefem") {
        // ===== MODE 2/3: Selective interface disconnect =====
        // --- Solid inter-part faces ---
        std::vector<SharedFace> interPartFaces;
        for (const auto& sf : sharedFaces) {
            if (sf.interPart) interPartFaces.push_back(sf);
        }

        // --- Shell inter-part faces ---
        std::vector<ShellSharedFace> shellInterPartFaces;
        for (const auto& sf : shellSharedFaces) {
            if (sf.interPart) shellInterPartFaces.push_back(sf);
        }

        if (interPartFaces.empty() && shellInterPartFaces.empty()) {
            errorMessage_ = "disconnect: no inter-part faces found (different PIDs sharing faces)";
            return false;
        }

        // Collect all interface node IDs
        std::set<int> interfaceNodeIds;
        for (const auto& sf : interPartFaces)
            for (int nid : sf.faceKey) interfaceNodeIds.insert(nid);
        for (const auto& sf : shellInterPartFaces)
            for (int nid : sf.faceKey) interfaceNodeIds.insert(nid);
        // 2차 솔리드의 붙은 면 — 그 면의 중간절점도 사이 절점이다(코너와 같이 PID 마다 나눈다)
        size_t secondOrderFaces = 0;
        for (const auto& sf : interPartFaces) {
            const bool q = secondOrder.count(sf.elem1) || secondOrder.count(sf.elem2);
            if (!q) continue;
            ++secondOrderFaces;
            faceMidsides(sf.elem1, sf.faceKey, [&](int n) { interfaceNodeIds.insert(n); });
            faceMidsides(sf.elem2, sf.faceKey, [&](int n) { interfaceNodeIds.insert(n); });
        }
        // ★czm 은 2차 솔리드의 붙은 면을 다루지 않는다 — 접착 요소(ELFORM 19 · 20)는 8 절점이라 두 면의 중간절점을 잇지 못한다. 중간절점을
        //   묶을지 · 열어 둘지는 정하지 않았다(2026-12-04) — 예전엔 코너만 나눠 중간절점이 그대로 묶였고 20 절점 카드를 깨뜨렸다(rc 0)
        if (op.mode == "czm" && secondOrderFaces > 0) {
            errorMessage_ = "disconnect: mode czm 은 2차 솔리드의 붙은 면 " + std::to_string(secondOrderFaces) + " 개를 다루지 않는다 — 접착 요소"
                            "(ELFORM 19 · 20)는 8 절점이라 두 면의 중간절점을 잇지 못한다. mode mefem(중간절점까지 나눠 묶는다)을 쓰거나 그 파트를 "
                            "뺀다 — 출력 파일을 쓰지 않았습니다";
            return false;
        }

        // Map: nodeId → set of PIDs using it
        std::map<int, std::set<int>> nodeToPartIds;

        for (int eid : targetElems) {
            const auto& ed = activeElems.at(eid);
            for (int n = 0; n < 8; ++n) {
                int nid = ed.nodeIds[n];
                if (interfaceNodeIds.count(nid)) nodeToPartIds[nid].insert(ed.pid);
            }
            if (auto q = secondOrder.find(eid); q != secondOrder.end())
                for (int nid : *q->second)
                    if (interfaceNodeIds.count(nid)) nodeToPartIds[nid].insert(ed.pid);
        }
        for (int eid : targetShellElems) {
            const auto& sed = activeShellElems.at(eid);
            for (int n = 0; n < 4; ++n) {
                int nid = sed.nodeIds[n];
                if (interfaceNodeIds.count(nid)) nodeToPartIds[nid].insert(sed.pid);
            }
        }

        // Create duplicate nodes: lowest PID keeps original, others get copies
        std::map<std::pair<int,int>, int> nodePartRemap;
        int dupNodeCount = 0;

        for (const auto& [nid, pids] : nodeToPartIds) {
            if (pids.size() <= 1) continue;
            int primaryPid = *pids.begin();
            for (int pid : pids) {
                if (pid == primaryPid) {
                    nodePartRemap[{nid, pid}] = nid;
                } else {
                    double x, y, z;
                    getNodeXYZ(nid, x, y, z);
                    int newId = bumpId(maxNodeId_, "절점 번호");
                    addedNodes_.push_back({newId, x, y, z});
                    nodePartRemap[{nid, pid}] = newId;
                    dupNodeCount++;
                }
            }
        }

        // Update solid element connectivity
        for (int eid : targetElems) {
            const auto& ed = activeElems.at(eid);
            bool modified = false;
            std::array<int, 8> newNodes = ed.nodeIds;
            for (int n = 0; n < 8; ++n) {
                int nid = ed.nodeIds[n];
                auto it = nodePartRemap.find({nid, ed.pid});
                if (it != nodePartRemap.end() && it->second != nid) {
                    newNodes[n] = it->second;
                    modified = true;
                }
            }
            if (modified) updateElemNodes(eid, newNodes);
            // 2차 솔리드 — 전체 절점(코너 + 중간절점)을 같은 대응으로. 쓰기가 Card 1 을 두고 절점 줄을 이것으로 바꾼다
            if (auto q = secondOrder.find(eid); q != secondOrder.end()) {
                std::vector<int> all = *q->second;
                bool changed = false;
                for (int& nid : all) {
                    auto it = nodePartRemap.find({nid, ed.pid});
                    if (it != nodePartRemap.end() && it->second != nid) { nid = it->second; changed = true; }
                }
                if (changed) modifiedSolidAllNodes_[eid] = std::move(all);
            }
        }
        // Update shell element connectivity
        for (int eid : targetShellElems) {
            const auto& sed = activeShellElems.at(eid);
            bool modified = false;
            std::array<int, 8> newNodes = sed.nodeIds;
            for (int n = 0; n < 4; ++n) {
                int nid = sed.nodeIds[n];
                auto it = nodePartRemap.find({nid, sed.pid});
                if (it != nodePartRemap.end() && it->second != nid) {
                    newNodes[n] = it->second;
                    modified = true;
                }
            }
            if (modified) updateShellElemNodes(eid, newNodes);
        }

        if (op.mode == "czm") {
            int cohPartId = op.cohesivePartId > 0 ? op.cohesivePartId : (bumpId(maxPartId_, "파트 번호"));
            int cohSecIdSolid = bumpId(maxSectionId_, "섹션 번호");
            int cohSecIdShell = (shellInterPartFaces.empty()) ? cohSecIdSolid : (bumpId(maxSectionId_, "섹션 번호"));
            int cohMatId = bumpId(maxMaterialId_, "재질 번호");
            int cohElemCount = 0;

            // --- Solid cohesive elements (ELFORM=19) ---
            for (const auto& sf : interPartFaces) {
                const auto& ed1 = activeElems.at(sf.elem1);
                const auto& ed2 = activeElems.at(sf.elem2);
                int pidLow  = std::min(ed1.pid, ed2.pid);
                int pidHigh = std::max(ed1.pid, ed2.pid);
                int elemLow = (ed1.pid == pidLow) ? sf.elem1 : sf.elem2;
                int faceLow = (ed1.pid == pidLow) ? sf.face1 : sf.face2;
                const auto& eLow = activeElems.at(elemLow);

                std::array<int, 4> bottomFaceNodes;
                if (!eLow.isTet) {
                    bottomFaceNodes = getHexFaceNodes(eLow.nodeIds, faceLow);
                } else {
                    int n[4] = {eLow.nodeIds[0], eLow.nodeIds[1], eLow.nodeIds[2], eLow.nodeIds[3]};
                    std::array<std::array<int,3>, 4> tetFaces = {{
                        {n[0], n[2], n[1]}, {n[0], n[1], n[3]},
                        {n[1], n[2], n[3]}, {n[0], n[3], n[2]}
                    }};
                    bottomFaceNodes = {tetFaces[faceLow][0], tetFaces[faceLow][1],
                                       tetFaces[faceLow][2], tetFaces[faceLow][2]};
                }

                std::array<int, 8> cohNodes;
                for (int i = 0; i < 4; ++i) {
                    int origNid = bottomFaceNodes[i];
                    auto itL = nodePartRemap.find({origNid, pidLow});
                    cohNodes[i]     = (itL != nodePartRemap.end()) ? itL->second : origNid;
                    auto itH = nodePartRemap.find({origNid, pidHigh});
                    cohNodes[4 + i] = (itH != nodePartRemap.end()) ? itH->second : origNid;
                }
                int cohEid = bumpId(maxElementId_, "요소 번호");
                addedElements_.push_back({cohEid, cohPartId, cohNodes, ElementType::HEX8, false});
                cohElemCount++;
            }

            // --- Shell cohesive elements (ELFORM=19, 8-node: bottom+top QUAD4) ---
            // For coincident QUAD4 shells from different parts:
            // Bottom (lower PID): original 4 nodes; Top (higher PID): 4 duplicate nodes
            for (const auto& sf : shellInterPartFaces) {
                const auto& sed1 = activeShellElems.at(sf.elem1);
                const auto& sed2 = activeShellElems.at(sf.elem2);
                int pidLow  = std::min(sed1.pid, sed2.pid);
                int pidHigh = std::max(sed1.pid, sed2.pid);
                int elemLow = (sed1.pid == pidLow) ? sf.elem1 : sf.elem2;
                const auto& seLow = activeShellElems.at(elemLow);

                // The face key is sorted; we need the actual ordered nodes from the lower element
                std::array<int, 8> cohNodes;
                for (int i = 0; i < 4; ++i) {
                    int origNid = seLow.nodeIds[i];
                    auto itL = nodePartRemap.find({origNid, pidLow});
                    cohNodes[i]     = (itL != nodePartRemap.end()) ? itL->second : origNid;
                    auto itH = nodePartRemap.find({origNid, pidHigh});
                    cohNodes[4 + i] = (itH != nodePartRemap.end()) ? itH->second : origNid;
                }
                int cohEid = bumpId(maxElementId_, "요소 번호");
                addedElements_.push_back({cohEid, cohPartId, cohNodes, ElementType::HEX8, false});
                cohElemCount++;
            }

            // Generate keyword blocks
            std::ostringstream kwBlock;
            kwBlock << "*MAT_COHESIVE_MIXED_MODE\n";
            kwBlock << "$#     mid        ro     roflg   intfail        en        et       gic      giic\n";
            kwBlock << std::setw(10) << cohMatId
                    << "     0.0         0       0.0     1.0E6     1.0E6       1.0       2.0\n";
            kwBlock << "$#      xmu         t         s       und       utd     gamma\n";
            kwBlock << "       1.0      50.0      30.0       0.0       0.0       1.0\n";
            if (!interPartFaces.empty()) {
                kwBlock << "*SECTION_SOLID\n";
                kwBlock << "$#  secid    elform\n";
                kwBlock << std::setw(10) << cohSecIdSolid << std::setw(10) << 19 << "\n";
            }
            if (!shellInterPartFaces.empty() && cohSecIdShell != cohSecIdSolid) {
                kwBlock << "*SECTION_SOLID\n";
                kwBlock << "$#  secid    elform\n";
                kwBlock << std::setw(10) << cohSecIdShell << std::setw(10) << 19 << "\n";
            }
            int usedSecId = interPartFaces.empty() ? cohSecIdShell : cohSecIdSolid;
            kwBlock << "*PART\n";
            kwBlock << "Cohesive interface\n";
            kwBlock << "$#     pid     secid       mid\n";
            kwBlock << std::setw(10) << cohPartId << std::setw(10) << usedSecId
                    << std::setw(10) << cohMatId << "\n";
            addedKeywordBlocks_.push_back(kwBlock.str());

            int totalIfaces = static_cast<int>(interPartFaces.size() + shellInterPartFaces.size());
            infoMessages.push_back("  Disconnect (czm): " + std::to_string(totalIfaces) +
                                   " interface faces, " + std::to_string(dupNodeCount) +
                                   " new nodes, " + std::to_string(cohElemCount) + " cohesive elements");
        }
        else {
            // MEFEM mode
            //
            // ★세트 번호. 이 op 의 관례 — `*SET_NODE_LIST` 를 **PID 최대 + 1000** 부터 낸다 — 는 바닥으로
            //   남기되, 덱(과 인클루드)의 기존 `*SET_NODE` **위로** 올린다. 예전에는 SET 네임스페이스를
            //   **전혀 안 봐서** 인라인 `*SET_NODE_LIST 1002` 가 있는 덱에 1002 를 또 냈다(재현 — `info` 가
            //   「SID 1002 가 line 44 과 겹칩니다」). 같은 종류의 SID 가 둘이면 LS-DYNA 가 키워드 단계에서
            //   멈춘다. 안 겹치는 덱에서는 번호가 한 글자도 안 바뀐다(바닥이 그대로라서).
            //   입도는 **SET_NODE 만**이다 — 매뉴얼상 SET 네임스페이스는 종류별이라 다른 종류의 큰 번호에
            //   끌려갈 이유가 없다.
            ids::UsedIds setUse;
            setUse.raise(ids::Ns::SetNode, (int)std::min<long long>((long long)maxPartId_ + 999,
                                                                   std::numeric_limits<int>::max()));   // 관례의 바닥 — 그 아래는 쓴 것으로 친다
            setUse.raise(ids::Ns::SetNode, bc_findMaxSetNodeId(rawLines_));
            setUse.raise(ids::Ns::SetNode, inclMax(bc_findMaxSetNodeId));   // 못 본 자리는 로더가 말했다
            ids::IdAllocator setIds(setUse);
            int constraintCount = 0;
            std::ostringstream kwBlock;

            for (const auto& [nid, pids] : nodeToPartIds) {
                if (pids.size() <= 1) continue;
                int setId = setIds.issue(ids::Ns::SetNode);
                kwBlock << "*SET_NODE_LIST\n";
                kwBlock << "$#     sid\n";
                kwBlock << std::setw(10) << setId << "\n";
                kwBlock << "$#    nid1      nid2      nid3      nid4      nid5      nid6      nid7      nid8\n";

                std::vector<int> nodeGroup;
                for (int pid : pids) {
                    auto it = nodePartRemap.find({nid, pid});
                    if (it != nodePartRemap.end()) nodeGroup.push_back(it->second);
                }
                for (size_t i = 0; i < nodeGroup.size(); ++i) {
                    kwBlock << std::setw(10) << nodeGroup[i];
                    if ((i + 1) % 8 == 0 || i + 1 == nodeGroup.size()) kwBlock << "\n";
                }

                kwBlock << "*CONSTRAINED_TIED_NODES_FAILURE\n";
                kwBlock << "$#    nsid      eppf     etype\n";
                kwBlock << std::setw(10) << setId
                        << std::setw(10) << std::fixed << std::setprecision(3) << op.failureStrain
                        << std::setw(10) << 1 << "\n";
                constraintCount++;
            }

            if (!setIds.overflow().empty() && idOverflow_.empty()) idOverflow_ = setIds.overflow();   // writeOutput 이 거절한다
            addedKeywordBlocks_.push_back(kwBlock.str());
            int totalIfaces = static_cast<int>(interPartFaces.size() + shellInterPartFaces.size());
            infoMessages.push_back("  Disconnect (mefem): " + std::to_string(totalIfaces) +
                                   " interface faces, " + std::to_string(dupNodeCount) + " new nodes, " +
                                   std::to_string(constraintCount) + " tied node groups");
        }

        return true;
    }

    errorMessage_ = "disconnect: unknown mode '" + op.mode + "' (use full/czm/mefem)";
    return false;
}

// 요소 카드에서 PID 를 읽되, 못 읽으면 메시가 아는 값으로 되돌린다.
// ⚠ 예전에는 실패하면 -1 이 그대로 덱에 찍혔다(`      -1`). 메시는 그 요소의 PID 를 이미 알고
// 있으므로 지어낼 필요가 없다 — 고정폭 우선, 실패하면 메시 폴백이다.
int ModelAssembler::partIdForCard(const std::string& line, int fw, int elemId) const {
    int pid = parsePartIdFromLine(line, fw);
    if (pid > 0) return pid;
    auto it = baseMesh_.elements.find(elemId);
    return (it != baseMesh_.elements.end()) ? it->second.partId : pid;
}

int ModelAssembler::parsePartIdFromLine(const std::string& line, int fw) const {
    // 요소 카드의 **둘째 정수 칸**(PID)을 고정폭으로 읽는다.
    //
    // ⚠ 예전에는 `substr(8, 8)` 로 못 박혀 있었다. I10 덱(정수 칸 10)에서는 그 자리가 EID 칸의
    // 꼬리라 **EID 의 끝자리를 PID 로 읽었다** — 실측으로 PID 77 인 요소가 1 로 나갔고, 그
    // 번호의 파트는 덱에 없으므로 LS-DYNA 가 키워드 단계에서 멈춘다. 8칸 덱에서는 fw=8 이라
    // 예전과 결과가 한 글자도 다르지 않다.
    if (fw <= 0) fw = 8;
    if (line.size() <= static_cast<size_t>(fw)) return -1;
    try {
        std::string field = line.substr(fw, fw);
        size_t start = 0;
        while (start < field.size() && std::isspace(field[start])) start++;
        if (start >= field.size() || !std::isdigit(field[start])) return -1;
        return std::stoi(field.substr(start));
    } catch (...) {
        return -1;
    }
}

// ============================================================================
// IGA helpers
// ============================================================================

int ModelAssembler::findPartMid(int pid) const {
    // Scan rawLines_ for *PART section matching pid → extract MID (field index 2)
    bool inPart = false;
    bool needTitle = false;
    for (const auto& line : rawLines_) {
        // Detect keyword
        if (!line.empty() && line[0] == '*') {
            std::string upper = line;
            for (auto& c : upper) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
            // Match *PART and *PART_TITLE but not *PART_CONTACT, *PART_COMPOSITE etc.
            if (upper.substr(0, 5) == "*PART" &&
                (upper.find("_") == std::string::npos ||
                 upper.find("*PART_TITLE") != std::string::npos)) {
                inPart = true;
                needTitle = true;  // *PART always has title line
                continue;
            }
            inPart = false;
            continue;
        }
        if (!inPart) continue;
        // Skip comments
        if (!line.empty() && line[0] == '$') continue;
        if (needTitle) {
            // Title line: skip it
            needTitle = false;
            continue;
        }
        // Data line: tokenize space-separated (fields can be variable width)
        std::istringstream iss(line);
        std::vector<int> fields;
        std::string tok;
        while (iss >> tok) {
            try { fields.push_back(std::stoi(tok)); } catch (...) { break; }
        }
        // fields: [pid, secid, mid, ...]
        if (fields.size() >= 3 && fields[0] == pid) {
            return fields[2];  // MID
        }
        inPart = false;  // Only one data line per *PART
    }
    return -1;  // Not found
}

std::string ModelAssembler::extractMaterialBlock(int origMid, int newMid, int fileFw) const {
    // 그 MID 의 **구조 재질** 정의를 newMid 로 베낀다 — 공용 재질 훑기(`matids::copyDefinition` · 11-08 (c)). 같은 번호 TMID 의 열 재질과
    // `*MAT_ADD_*` 는 고르지 않고, `_TITLE` 재질은 제목 줄을 건너 MID 를 읽고, MID 칸은 칸 폭 그대로 바꾼다. 예전엔 첫 칸이 그 MID 인 **첫**
    // `*MAT` 블록을 베껴 열 카드 · 덧붙임 카드가 앞이면 그것을 IGA 재질로 냈고, `_TITLE` 재질은 제목을 MID 로 읽어 못 찾아 빈 재질(0 물성)을
    // 냈고, 자리가 늘어난 MID(9 → 10)는 칸을 한 글자 밀어 RO 칸을 깨뜨렸다. 주 덱에 없으면 인클루드 파일에서 찾는다.
    // IGA 파일은 주 덱 폭(fileFw)으로 쓴다 — 베낀 블록의 칸 폭이 그 파일에서 읽힐 폭과 다르면(표준 인클루드의 재질을 LONG=Y 파일로 ·
    // `+` 키워드를 표준 파일로) 키워드 끝에 `+` · `-` 를 달아 그 블록만 제 폭으로 읽게 한다(Vol_I Getting Started 「Long Format Input」).
    const std::vector<std::string>* src = &rawLines_;
    std::string out = matids::copyDefinition(rawLines_, origMid, newMid);
    for (size_t k = 0; out.empty() && k < incl_.files.size(); ++k) {
        src = &incl_.files[k].lines;
        out = matids::copyDefinition(*src, origMid, newMid);
    }
    if (out.empty()) return out;
    const size_t nl = out.find('\n');
    const std::string kwLine = out.substr(0, nl);
    const bool srcLong = keywordFieldWidth(kwLine, deckFieldWidth(*src)) >= 20;
    if ((keywordFieldWidth(kwLine, fileFw) >= 20) != srcLong)
        out = deckscan::kwBare(deckscan::keywordToken(kwLine)) + (srcLong ? "+" : "-") + out.substr(nl);
    return out;
}

std::string ModelAssembler::generateIGAContent(
    int newId, int newMid, int fepid,
    double xmin, double xmax, double ymin, double ymax, double zmin, double zmax,
    double rr, double rs, double rt,
    double offR, double offS, double offT,
    int ir, int styp, double tollg,
    int pr, int ps, int pt,
    int nisr, int niss, int nist,
    const std::string& matBlock, int fw) const
{
    // 주 덱이 LONG=Y 면 이 인클루드도 LONG=Y 로 쓴다 — 표준에서 20 자 이하인 칸은 모두 20 자(Vol_I 「Long Format Input」), 20 자 칸은 그대로.
    // 맨 `*KEYWORD` 인클루드는 LS-DYNA 가 주 덱 폭으로 읽을 수 있어(못 쟀다) 파일이 제 폭을 밝힌다. 표준 덱의 출력은 예전 그대로다.
    const int w9 = fw >= 20 ? 20 : 9, w10 = fw >= 20 ? 20 : 10;
    std::ostringstream o;
    o << (fw >= 20 ? "*KEYWORD LONG=Y\n" : "*KEYWORD\n");
    o << "$ IGA solid wrapper for FE part " << fepid << "\n";
    o << "$ Generated by KooRemapper\n";
    o << "$---+----1----+----2----+----3----+----4----+----5----+----6----+----7----+----8\n";

    // PARAMETER_LOCAL
    o << "*PARAMETER_LOCAL\n";
    o << "$    PRMR1      VAL1\n";
    // Format: type+name (left, up to 8 chars), value (right-justified, 10 chars)
    auto pI = [&](const char* name, int val) {
        std::ostringstream pn; pn << "I" << name;
        o << std::left << std::setw(w10) << pn.str()
          << std::right << std::setw(w10) << val << "\n";
    };
    auto pR = [&](const char* name, double val) {
        std::ostringstream pn; pn << "R" << name;
        o << std::left << std::setw(w10) << pn.str();
        // Use %g-style formatting (significant digits, no trailing zeros)
        std::ostringstream vs;
        vs << std::setprecision(7) << val;
        o << std::right << std::setw(w10) << vs.str() << "\n";
    };
    pI("id",     newId);
    pI("mid",    newMid);
    pI("fepid",  fepid);
    pR("xmin",   xmin);
    pR("xmax",   xmax);
    pR("ymin",   ymin);
    pR("ymax",   ymax);
    pR("zmin",   zmin);
    pR("zmax",   zmax);
    pR("rr",     rr);
    pR("rs",     rs);
    pR("rt",     rt);
    pR("ofr",    offR);
    pR("ofs",    offS);
    pR("oft",    offT);
    pI("ir",     ir);
    pI("styp",   styp);
    pR("tollg",  tollg);
    // Pre-computed extended bbox (avoids *PARAMETER_EXPRESSION_LOCAL compatibility issues)
    pR("rxminn", xmin - offR);
    pR("rxmaxx", xmax + offR);
    pR("ryminn", ymin - offS);
    pR("rymaxx", ymax + offS);
    pR("rzminn", zmin - offT);
    pR("rzmaxx", zmax + offT);

    // Material block (copied with newMid)
    if (!matBlock.empty()) {
        o << matBlock;
    } else {
        o << "$ WARNING: Source material not found - fill in manually\n";
        o << "*MAT_ELASTIC\n";
        o << "$#     mid        ro         e        pr        da        db  not used\n";
        o << std::setw(w10) << newMid
          << std::setw(w10) << "0.0"
          << std::setw(w10) << "0.0"
          << std::setw(w10) << "0.0" << "\n";
    }

    // IGA_DEV_STABILIZATION
    // Card: SID(F1) STYP(F2) A1-A3(F3-F5 blank) TOLLG(F6) — 10-char fixed fields
    o << "*IGA_DEV_STABILIZATION\n";
    o << "$#      sid      styp                                   tollg\n";
    o << std::setw(w10) << "&id" << std::setw(w10) << "&styp"
      << std::string(3 * w10, ' ')   // fields 3-5 blank
      << std::setw(w10) << "&tollg" << "\n";

    // PART
    o << "*PART\n";
    o << "$#\n";
    o << "IGA_Part_" << fepid << "\n";
    o << "$#     pid     secid       mid     eosid      hgid      grav    adpopt      tmid\n";
    o << std::setw(w9) << "&id" << std::setw(w9) << "&id" << std::setw(w9) << "&mid" << "\n";

    // SECTION_IGA_SOLID
    o << "*SECTION_IGA_SOLID\n";
    o << "$#   secid    elform        ir\n";
    o << std::setw(w9) << "&id" << std::setw(w9) << "0" << std::setw(w9) << "&ir" << "\n";

    // IGA_DEV_VOLUME_XYZ
    o << "*IGA_DEV_VOLUME_XYZ\n";
    o << "$#     vid   patchid       pid      esid      fsid    TETMSH      MYTP\n";
    o << std::setw(w9) << "&id" << std::setw(w9) << "&id"
      << std::setw(w9) << "" << std::setw(w9) << "" << std::setw(w9) << ""
      << std::setw(w9) << "-1" << "\n";
    o << "$#     PID of existing FEA solid with tetmesh\n";
    o << std::setw(w9) << "&fepid" << "\n";
    o << "$#   brid1     brid2     brid3     brid4     brid5     brid6     brid7     brid8\n";
    o << "\n";

    // IGA_SOLID
    o << "*IGA_SOLID\n";
    o << "$#     sid       pid      nisr      niss      nist       rid\n";
    o << std::setw(w9) << "&id" << std::setw(w9) << "&id"
      << std::setw(w9) << nisr << std::setw(w9) << niss << std::setw(w9) << nist
      << std::setw(w9) << "&id" << "\n";

    // IGA_3D_NURBS_XYZ
    // Minimum control points per direction: max(2, pr+1) — B-spline of degree pr needs pr+1 pts
    int nr = std::max(2, pr + 1);
    int ns = std::max(2, ps + 1);
    int nt = std::max(2, pt + 1);
    double rxminn = xmin - offR, rxmaxx = xmax + offR;
    double ryminn = ymin - offS, rymaxx = ymax + offS;
    double rzminn = zmin - offT, rzmaxx = zmax + offT;

    auto ctrlPts = [](int n, double lo, double hi) {
        std::vector<double> v(n);
        for (int i = 0; i < n; ++i)
            v[i] = lo + (hi - lo) * i / (n - 1);
        return v;
    };
    auto rvx = ctrlPts(nr, rxminn, rxmaxx);
    auto rvy = ctrlPts(ns, ryminn, rymaxx);
    auto rvz = ctrlPts(nt, rzminn, rzmaxx);

    o << "*IGA_3D_NURBS_XYZ\n";
    o << "$# patchid        nr        ns        nt        pr        ps        pt\n";
    o << std::setw(w9) << "&id"
      << std::setw(w9) << nr << std::setw(w9) << ns << std::setw(w9) << nt
      << std::setw(w9) << pr << std::setw(w9) << ps << std::setw(w9) << pt << "\n";
    o << "$#    unir      unis      unit\n";
    o << std::setw(w9) << "1" << std::setw(w9) << "1" << std::setw(w9) << "1" << "\n";
    o << "$#            rfirst               rlast\n";
    o << std::setw(20) << rxminn << std::setw(20) << rxmaxx << "\n";
    o << "$#            sfirst               slast\n";
    o << std::setw(20) << ryminn << std::setw(20) << rymaxx << "\n";
    o << "$#            tfirst               tlast\n";
    o << std::setw(20) << rzminn << std::setw(20) << rzmaxx << "\n";
    o << "$#                 x                   y                   z                 wgt\n";
    // nr×ns×nt control points, linearly spaced, weight=1.0
    for (int k = 0; k < nt; ++k)
        for (int j = 0; j < ns; ++j)
            for (int i = 0; i < nr; ++i)
                o << std::setw(20) << rvx[i] << std::setw(20) << rvy[j]
                  << std::setw(20) << rvz[k] << std::setw(20) << "1.0" << "\n";

    // IGA_REFINE_SOLID
    o << "*IGA_REFINE_SOLID\n";
    o << "$      rid      rtyp\n";
    o << std::setw(w9) << "&id" << std::setw(w9) << "2" << "\n";
    o << "$    hrtyp        rr        rs        rt\n";
    o << std::setw(w9) << "2" << std::setw(w9) << "&rr" << std::setw(w9) << "&rs" << std::setw(w9) << "&rt" << "\n";
    o << "$      itr       its       itt\n";
    o << std::setw(w9) << "2" << std::setw(w9) << "2" << std::setw(w9) << "2" << "\n";

    o << "*END\n";
    return o.str();
}

// =====================================================================
// applyExtractSurface — REQ-002 assemble integration.
//
// Same free-face logic as the standalone `extract-surface` command, but
// operates on the in-flight assemble state (baseMesh_ + addedElements_)
// and emits shells into addedShellElements_. Mid-surface mode also
// emits new mid nodes into addedNodes_.
// =====================================================================
bool ModelAssembler::applyExtractSurface(const ExtractSurfaceOperation& op) {
    // 대상이 인클루드 안에만 있으면 멈춘다 — 주 덱만 고쳐 아무것도 안 바뀐 덱을 내지 않는다(`targetsReachable` · 2026-10-17)
    if (!targetsReachable({op.targetPid}, "extract-surface")) return false;
    // ★새 셸 파트(2026-11-22 · 사용자 결정 「셸 섹션까지 지어 넣는다」 · 「thickness · --thickness · 새 번호면 필수」) — output_pid 가 이미
    //   있는 파트 번호면 멈춘다(예전엔 그 파트에 셸을 rc 0 으로 넣었다 — battery 파트 11 · 솔리드 파트 1). 새 번호에는 *PART 와
    //   *SECTION_SHELL(ELFORM 2 · NIP 2 · 새 SECID · MID 는 셸을 뽑은 솔리드 파트의 것)을 짓는다 — 예전엔 *PART 를 쓰지 않아 셸이 정의 안 된
    //   파트를 가리켰다.
    if (op.outputPid > 0 && partIdInUse(op.outputPid)) {
        errorMessage_ = "extract_surface: output_pid " + std::to_string(op.outputPid) + " 은 이 모델(주 덱 · 인클루드 · 앞 처리)에 이미 있는 "
                        "파트 번호다 — 새 번호를 주거나 빼라(빼면 최대값 위 새 번호). 새 번호에 *PART 와 *SECTION_SHELL 을 짓는다";
        return false;
    }
    if (!(op.thickness > 0.0) || !std::isfinite(op.thickness)) {
        errorMessage_ = "extract_surface: 새 셸 파트의 *SECTION_SHELL 두께(thickness)가 없거나 0 보다 큰 수가 아니다 — thickness 를 주라"
                        "(T1~T4 · ELFORM 2 · NIP 2)";
        return false;
    }
    using FaceKey = std::array<int,4>;
    struct FaceVal { int count; FaceKey winding; double elemZ; int pid; };

    // Lambda — element centroid Z (uses live position lookup, so previous
    // ops' node movements propagate correctly).
    auto elemCentroidZ = [&](const std::array<int,8>& nodeIds) -> double {
        double sum = 0.0; int cnt = 0;
        for (int nid : nodeIds) {
            if (nid <= 0) continue;
            sum += getNodePosition(nid).z;
            ++cnt;
        }
        return cnt > 0 ? sum / cnt : 0.0;
    };
    auto faceCentroidZ = [&](const FaceKey& f) -> double {
        double sum = 0.0; int cnt = 0; int seen[4] = {0,0,0,0};
        for (int i = 0; i < 4; ++i) {
            int nid = f[i]; if (nid <= 0) continue;
            bool dup = false;
            for (int j = 0; j < i; ++j) if (seen[j] == nid) { dup = true; break; }
            if (dup) continue;
            seen[i] = nid;
            sum += getNodePosition(nid).z; ++cnt;
        }
        return cnt > 0 ? sum / cnt : 0.0;
    };

    // ---- 1. Build face-count map over (baseMesh_ \ removed) + added ------
    std::map<FaceKey, FaceVal> faceMap;
    int elemsScanned = 0;

    auto processFaces = [&](const Element& e) {
        ++elemsScanned;
        double ezc = elemCentroidZ(e.nodeIds);
        for (int fi : e.getValidFaceIndices()) {
            auto fn = e.getFaceNodeIds(fi);
            FaceKey orig{fn[0], fn[1], fn[2], fn[3]};
            std::sort(fn.begin(), fn.end());
            FaceKey key{fn[0], fn[1], fn[2], fn[3]};
            auto it = faceMap.find(key);
            if (it == faceMap.end()) faceMap[key] = {1, orig, ezc, e.partId};
            else ++it->second.count;
        }
    };

    for (const auto& [eid, elem] : baseMesh_.elements) {
        if (removedElementIds_.count(eid)) continue;
        if (op.targetPid > 0 && elem.partId != op.targetPid) continue;
        processFaces(elem);
    }
    for (const auto& ae : addedElements_) {
        if (op.targetPid > 0 && ae.pid != op.targetPid) continue;
        Element shim;
        shim.partId = ae.pid;
        shim.nodeIds = ae.nodeIds;
        shim.type = ae.type;
        processFaces(shim);
    }

    if (elemsScanned == 0) {
        errorMessage_ = "extract_surface: no solid elements found"
            + (op.targetPid > 0 ? " in PID " + std::to_string(op.targetPid) : "");
        return false;
    }

    // ---- 2. Partition free faces ----------------------------------------
    std::vector<FaceKey> topFaces, bottomFaces, allFreeFaces;
    std::set<int> topPids, bottomPids, allPids;   // 그 면을 가진 솔리드 요소의 PID — 새 셸 파트의 MID 를 정한다
    for (const auto& [key, val] : faceMap) {
        if (val.count != 1) continue;
        allFreeFaces.push_back(val.winding);
        allPids.insert(val.pid);
        double dz = faceCentroidZ(val.winding) - val.elemZ;
        if (dz > 0)      { topFaces.push_back(val.winding); topPids.insert(val.pid); }
        else if (dz < 0) { bottomFaces.push_back(val.winding); bottomPids.insert(val.pid); }
    }

    // ---- 2b. 새 셸 파트의 MID — 셸을 뽑은 솔리드 파트들의 MID 하나(없거나 서로 다르면 멈춘다) ----
    int shellMid = 0;
    {
        const std::set<int>& src = op.midSurface ? topPids   // 가운데 면은 윗면의 감김으로 짓는다
                                 : op.face == "top" ? topPids : op.face == "bottom" ? bottomPids : allPids;
        std::map<int, int> midOf;   // `*PART` 가 없는 파트는 MID 0 — 0 을 그대로 옮기고 알린다(서로 다르면 멈춘다)
        for (int pid : src) midOf[pid] = partMidAnywhere(pid);
        std::set<int> mids;
        for (const auto& [pid, m] : midOf) { (void)pid; mids.insert(m); }
        if (mids.size() > 1) {
            std::string list;
            for (const auto& [pid, m] : midOf)
                list += (list.empty() ? "" : " · ") + std::string("PID ") + std::to_string(pid) + " → MID " + std::to_string(m);
            errorMessage_ = "extract_surface: 셸을 뽑은 솔리드 파트들의 MID 가 서로 다르다(" + list + ") — 새 셸 파트의 MID 를 하나로 정할 수 "
                            "없다. target_pid 로 한 파트만 고르라";
            return false;
        }
        if (!mids.empty()) shellMid = *mids.begin();
        if (shellMid == 0)
            infoMessages.push_back("[WARN] extract_surface: 셸을 뽑은 솔리드 파트에 MID 가 없다 — 새 셸 파트의 *PART MID 칸도 0 이다. 해석에 "
                                   "쓰려면 재질을 정하라");
    }

    // ---- 3. Resolve output PID -----------------------------------------
    int outPid = op.outputPid > 0 ? op.outputPid : bumpId(maxPartId_, "파트 번호");
    // 저절로 고른 번호도 쓰는 번호를 건너뛴다 — 파트 커서는 `*PART` 카드만 세어, `*PART` 가 없는 메시(요소 PID 1)에서 1 을 냈다(2026-11-22)
    while (op.outputPid <= 0 && idOverflow_.empty() && partIdInUse(outPid)) outPid = bumpId(maxPartId_, "파트 번호");   // 상한이면 멈춘다(쓰기가 거절)
    if (op.outputPid > 0) maxPartId_ = std::max(maxPartId_, op.outputPid);
    // 새 셸 파트의 *PART · *SECTION_SHELL — 셸을 다 지은 뒤 넣는다(표준 폭으로 지어 덱 쓰기 때 덱 폭으로 넓힌다)
    auto emitShellPart = [&]() {
        const int secId = bumpId(maxSectionId_, "섹션 번호");
        std::ostringstream b;
        b << "*PART\n" << "Extracted surface (PID " << outPid << ")\n";
        b << "$#     pid     secid       mid\n";
        b << std::setw(10) << outPid << std::setw(10) << secId << std::setw(10) << shellMid << "\n";
        b << "*SECTION_SHELL\n" << "$#   secid    elform      shrf       nip\n";
        b << std::setw(10) << secId << std::setw(10) << 2 << std::setw(10) << "1.0" << std::setw(10) << 2 << "\n";
        b << "$#      t1        t2        t3        t4\n";
        for (int k = 0; k < 4; ++k) b << formatRealField(op.thickness, 10);
        b << "\n";
        addedKeywordBlocks_.push_back(b.str());
        return secId;
    };

    // ---- 4. Mid-surface mode -------------------------------------------
    if (op.midSurface) {
        if (topFaces.empty() || bottomFaces.empty()) {
            errorMessage_ = "extract_surface mid_surface: need both top and bottom "
                "free faces (top=" + std::to_string(topFaces.size()) +
                ", bottom=" + std::to_string(bottomFaces.size()) + ")";
            return false;
        }

        // Collect bottom-side node IDs + bbox for spatial hash.
        std::set<int> botNodes, topNodes;
        for (const auto& f : topFaces)    for (int n : f) if (n > 0) topNodes.insert(n);
        for (const auto& f : bottomFaces) for (int n : f) if (n > 0) botNodes.insert(n);

        double xMin = +1e30, xMax = -1e30, yMin = +1e30, yMax = -1e30;
        for (int nid : botNodes) {
            auto p = getNodePosition(nid);
            xMin = std::min(xMin, p.x); xMax = std::max(xMax, p.x);
            yMin = std::min(yMin, p.y); yMax = std::max(yMax, p.y);
        }
        double diag = std::sqrt((xMax-xMin)*(xMax-xMin) + (yMax-yMin)*(yMax-yMin));
        double cell = diag / std::max(1.0, std::sqrt((double)botNodes.size()));
        if (!(cell > 0.0)) cell = 1.0;

        std::unordered_map<long long, std::vector<int>> hashBuckets;
        auto cellKey = [&](double x, double y) -> std::pair<int,int> {
            return {static_cast<int>(std::floor(x/cell)), static_cast<int>(std::floor(y/cell))};
        };
        auto bucketHash = [](int cx, int cy) -> long long {
            return static_cast<long long>(cx) * 1000003LL + static_cast<long long>(cy);
        };
        for (int nid : botNodes) {
            auto p = getNodePosition(nid);
            auto [cx, cy] = cellKey(p.x, p.y);
            hashBuckets[bucketHash(cx, cy)].push_back(nid);
        }

        // Pair each top node with closest bottom node by XY.
        std::map<int, int> topToMid;
        int unmatched = 0;
        for (int tNid : topNodes) {
            auto tp = getNodePosition(tNid);
            auto [cx, cy] = cellKey(tp.x, tp.y);
            int bestB = -1; double bestD2 = std::numeric_limits<double>::max();
            for (int dx = -1; dx <= 1; ++dx)
            for (int dy = -1; dy <= 1; ++dy) {
                auto it = hashBuckets.find(bucketHash(cx+dx, cy+dy));
                if (it == hashBuckets.end()) continue;
                for (int bNid : it->second) {
                    auto bp = getNodePosition(bNid);
                    double ddx = tp.x - bp.x, ddy = tp.y - bp.y;
                    double d2 = ddx*ddx + ddy*ddy;
                    if (d2 < bestD2) { bestD2 = d2; bestB = bNid; }
                }
            }
            if (bestB < 0) { ++unmatched; continue; }
            auto tp_ = getNodePosition(tNid);
            auto bp_ = getNodePosition(bestB);
            int midId = bumpId(maxNodeId_, "절점 번호");
            addedNodes_.push_back({midId,
                (tp_.x + bp_.x) * 0.5,
                (tp_.y + bp_.y) * 0.5,
                (tp_.z + bp_.z) * 0.5});
            topToMid[tNid] = midId;
        }

        // Emit mid shells using top-face winding remapped to mid IDs.
        int emitted = 0, skipped = 0;
        for (const auto& tf : topFaces) {
            AddedShellElement s;
            s.id = bumpId(maxElementId_, "요소 번호");
            s.pid = outPid;
            for (int& n : s.nodeIds) n = 0;
            bool ok = true;
            for (int i = 0; i < 4; ++i) {
                int srcN = tf[i];
                if (i == 3 && (srcN == tf[2] || srcN == 0 || srcN == tf[0])) {
                    s.nodeIds[i] = s.nodeIds[i-1];
                    continue;
                }
                auto it = topToMid.find(srcN);
                if (it == topToMid.end()) { ok = false; break; }
                s.nodeIds[i] = it->second;
            }
            if (ok) { addedShellElements_.push_back(s); ++emitted; }
            else    { --maxElementId_; ++skipped; }
        }

        const int secId = emitShellPart();
        infoMessages.push_back("  extract_surface(mid): " + std::to_string(emitted) +
            " shells, " + std::to_string(topToMid.size()) + " new mid nodes (PID " +
            std::to_string(outPid) + " · SECID " + std::to_string(secId) + " · MID " + std::to_string(shellMid) + ")" +
            (unmatched > 0 ? " — " + std::to_string(unmatched) + " unpaired top nodes" : "") +
            (skipped > 0   ? " — " + std::to_string(skipped)   + " skipped faces" : ""));
        return true;
    }

    // ---- 5. Filter mode (top / bottom / all) ----------------------------
    // 셸 EID 도 요소 공용 커서로 낸다. 셸 전용 커서(`maxShellElementId_`)는 덱에서 한 번도 안 채워져 0 에서
    // 시작했다 — 덱의 솔리드·셸과 같은 EID 를 냈다(2026-10-16 재현). 매뉴얼은 셸 EID 를 「다른 요소들과
    // 겹치지 않는 번호」로 요구한다(Vol_I 162384). restack·refine 도 이미 이 커서로 셸을 낸다.
    std::vector<FaceKey>* chosen = nullptr;
    if      (op.face == "top")    chosen = &topFaces;
    else if (op.face == "bottom") chosen = &bottomFaces;
    else                          chosen = &allFreeFaces;

    if (chosen->empty()) {
        errorMessage_ = "extract_surface: no free faces matched filter '" + op.face + "'";
        return false;
    }

    int triCount = 0, quadCount = 0;
    for (const auto& f : *chosen) {
        AddedShellElement s;
        s.id = bumpId(maxElementId_, "요소 번호");
        s.pid = outPid;
        for (int& n : s.nodeIds) n = 0;
        bool tri = (f[3] == f[2] || f[3] == 0 || f[3] == f[0]);
        s.nodeIds[0] = f[0];
        s.nodeIds[1] = f[1];
        s.nodeIds[2] = f[2];
        s.nodeIds[3] = tri ? f[2] : f[3];
        addedShellElements_.push_back(s);
        if (tri) ++triCount; else ++quadCount;
    }

    const int secId = emitShellPart();
    infoMessages.push_back("  extract_surface(" + op.face + "): " +
        std::to_string(quadCount + triCount) + " shells emitted to PID " +
        std::to_string(outPid) + " (SECID " + std::to_string(secId) + " · MID " + std::to_string(shellMid) + ")" +
        (triCount > 0 ? " (" + std::to_string(quadCount) + " QUAD4, " +
                        std::to_string(triCount) + " TRIA3)" : ""));
    return true;
}

bool ModelAssembler::applyIGA(const IGAOperation& op, const std::string& outputPrefix) {
    // 대상이 인클루드 안에만 있으면 멈춘다 — 주 덱만 고쳐 아무것도 안 바뀐 덱을 내지 않는다(`targetsReachable` · 2026-10-17)
    for (const auto& t : op.targets)
        if (t.targetName.empty() && !targetsReachable(t.targetPid > 0 ? std::vector<int>{t.targetPid} : t.targetPids, "iga"))
            return false;
    // Derive output basename (no directory, no extension)
    std::string basename = outputPrefix;
    size_t slash = basename.find_last_of("/\\");
    if (slash != std::string::npos) basename = basename.substr(slash + 1);
    // outputPrefix already has no extension, so basename is ready

    // Phase 1 — expand name-pattern targets into concrete (per-PID) targets.
    // Each target with targetName is matched against baseMesh_.parts[*].name;
    // every hit becomes its own IGATargetConfig (preserving element_size etc.)
    // with targetPid set. PID-only targets pass through unchanged.
    std::vector<IGATargetConfig> effectiveTargets;
    effectiveTargets.reserve(op.targets.size());
    for (const auto& tgt : op.targets) {
        if (tgt.targetName.empty()) {
            effectiveTargets.push_back(tgt);
            continue;
        }
        int matchCount = 0;
        for (const auto& [pid, part] : baseMesh_.parts) {
            if (!wildcardMatch(tgt.targetName, part.name)) continue;
            if (!tgt.excludeName.empty() && wildcardMatch(tgt.excludeName, part.name)) continue;
            IGATargetConfig resolved = tgt;
            resolved.targetPid = pid;
            resolved.targetName.clear();
            resolved.excludeName.clear();
            effectiveTargets.push_back(resolved);
            ++matchCount;
            infoMessages.push_back("  IGA: matched '" + tgt.targetName + "' → PID " +
                std::to_string(pid) + " ('" + part.name + "')");
        }
        if (matchCount == 0) {
            errorMessage_ = "IGA: target_name pattern '" + tgt.targetName +
                "' matched 0 parts";
            return false;
        }
    }

    for (const auto& tgt : effectiveTargets) {
        int pid = tgt.targetPid;

        // 1. Compute bounding box
        double xmin = std::numeric_limits<double>::max();
        double xmax = -std::numeric_limits<double>::max();
        double ymin = std::numeric_limits<double>::max();
        double ymax = -std::numeric_limits<double>::max();
        double zmin = std::numeric_limits<double>::max();
        double zmax = -std::numeric_limits<double>::max();

        auto nodeIds = getPartNodeIds(pid);
        // Always merge addedElements_ nodes (handles post-replace/restack cases)
        for (const auto& ae : addedElements_) {
            if (ae.pid != pid) continue;
            for (int ni = 0; ni < 8; ++ni) {
                int nid = ae.nodeIds[ni];
                if (nid <= 0) continue;
                nodeIds.insert(nid);
            }
        }
        if (nodeIds.empty()) {
            errorMessage_ = "IGA: part " + std::to_string(pid) + " has no elements";
            return false;
        }

        // Iterate all active nodes
        for (int nid : nodeIds) {
            Vector3D pos;
            // Check modifiedNodePositions_ first
            if (modifiedNodePositions_.count(nid)) {
                pos = modifiedNodePositions_.at(nid);
            } else {
                // Check addedNodes_
                bool found = false;
                for (const auto& an : addedNodes_) {
                    if (an.id == nid) { pos = {an.x, an.y, an.z}; found = true; break; }
                }
                if (!found) {
                    const Node* n = baseMesh_.getNode(nid);
                    if (!n) continue;
                    pos = n->position;
                }
            }
            if (pos.x < xmin) xmin = pos.x;
            if (pos.x > xmax) xmax = pos.x;
            if (pos.y < ymin) ymin = pos.y;
            if (pos.y > ymax) ymax = pos.y;
            if (pos.z < zmin) zmin = pos.z;
            if (pos.z > zmax) zmax = pos.z;
        }

        // 2. Element size per axis (used for NURBS refinement)
        double rr = (tgt.elementSizeR > 0.0) ? tgt.elementSizeR : tgt.elementSize;
        double rs = (tgt.elementSizeS > 0.0) ? tgt.elementSizeS : tgt.elementSize;
        double rt = (tgt.elementSizeT > 0.0) ? tgt.elementSizeT : tgt.elementSize;

        // 3. Compute bbox offset per axis (stored as separate Rofr/Rofs/Roft params)
        // Priority: bbox_scale_r/s/t > bbox_scale > offset >= 0 > auto (element_size)
        double lenR = xmax - xmin;
        double lenS = ymax - ymin;
        double lenT = zmax - zmin;

        auto computeOff = [&](double scaleAxis, double len, double elemSize) -> double {
            // Effective axis scale: per-axis > uniform scale > disabled
            double sc = (scaleAxis > 0.0) ? scaleAxis
                      : (tgt.bboxScale > 0.0) ? tgt.bboxScale : 0.0;
            if (sc > 0.0) {
                // offset = half of the extra length added by scaling
                return (sc - 1.0) / 2.0 * len;
            }
            if (tgt.offset >= 0.0) {
                return tgt.offset;       // fixed offset (uniform)
            }
            return elemSize;             // auto = element_size per axis
        };

        double offR = computeOff(tgt.bboxScaleR, lenR, rr);
        double offS = computeOff(tgt.bboxScaleS, lenS, rs);
        double offT = computeOff(tgt.bboxScaleT, lenT, rt);

        // 3. Allocate new IDs
        int newId = bumpId(maxPartId_, "파트 번호");
        if (newId > maxSectionId_) maxSectionId_ = newId;

        // 4. Find original MID and copy material
        int origMid = findPartMid(pid);
        int newMid = bumpId(maxMaterialId_, "재질 번호");
        std::string matBlock;
        if (origMid > 0) {
            matBlock = extractMaterialBlock(origMid, newMid, deckFieldWidth(rawLines_));
            const std::string why = stackedNeighborAfter(origMid);
            if (!why.empty()) {
                errorMessage_ = "iga: " + why;
                return false;
            }
        }

        // 5. Generate IGA file content
        std::string content = generateIGAContent(
            newId, newMid, pid,
            xmin, xmax, ymin, ymax, zmin, zmax,
            rr, rs, rt,
            offR, offS, offT,
            tgt.ir, tgt.styp, tgt.tollg,
            tgt.pr, tgt.ps, tgt.pt,
            tgt.nisr, tgt.niss, tgt.nist,
            matBlock, deckFieldWidth(rawLines_));

        // 6. Build file paths
        std::string igaBasename = basename + "_iga_p" + std::to_string(pid) + ".k";
        std::string igaFullpath = outputPrefix + "_iga_p" + std::to_string(pid) + ".k";

        igaFiles_.push_back({igaFullpath, igaBasename, content});
        ++igaCount_;

        infoMessages.push_back("  IGA: part " + std::to_string(pid) +
            " → " + igaBasename +
            " (id=" + std::to_string(newId) +
            ", mid=" + std::to_string(newMid) +
            ", bb=[" + std::to_string(xmin) + "," + std::to_string(xmax) + "]×"
            "[" + std::to_string(ymin) + "," + std::to_string(ymax) + "]×"
            "[" + std::to_string(zmin) + "," + std::to_string(zmax) + "]"
            ", off=[" + std::to_string(offR) + "," + std::to_string(offS) + "," + std::to_string(offT) + "])");
    }
    return true;
}

bool ModelAssembler::applyWarpageImpl(const WarpageOperation& op, double E, double nu, const std::string& configDir) {
    // ★대상 파트 — target_pids 면 그 파트들을 한 판으로(2026-12-04 · 사용자 결정 「여러 파트를 한 판으로」 — 한 처리 · 한 중면 · 한 data_bbox).
    //   따로 준 파트(처리를 따로)는 예전처럼 파트마다다
    const std::vector<int> pids = op.targetPids.empty() ? std::vector<int>{op.targetPid} : op.targetPids;
    std::string pidLabel;
    for (int p : pids) pidLabel += (pidLabel.empty() ? "" : ",") + std::to_string(p);
    // 대상이 인클루드 안에만 있으면 멈춘다 — 주 덱만 고쳐 아무것도 안 바뀐 덱을 내지 않는다(`targetsReachable` · 2026-10-17)
    if (!targetsReachable(pids, "warpage")) return false;
    // 1. Input validation
    if (!validateWarpageOperation(op, configDir)) {
        return false;
    }

    // 2. Load warpage grid
    WarpageGrid grid;
    std::string datPath = op.datFile;
    // If relative path, make it relative to config directory
    // (YAML 이 현재 폴더에 있으면 configDir 이 비어 '/파일' 로 루트를 찾았다)
    if (!configDir.empty() && !datPath.empty() && datPath[0] != '/' && !(datPath.size() > 1 && datPath[1] == ':')) {
        datPath = configDir + "/" + datPath;
    }

    noteInput(datPath, "dat_file");   // 쓰기 관문이 산출과 견준다(2026-11-07)
    if (!grid.loadFromFile(datPath, op.maskValue, op.noiseThreshold)) {
        errorMessage_ = "Failed to load warpage data: " + datPath;
        return false;
    }

    // 3. Unit conversion coefficient
    double unitScale = getUnitScale(op.unit);
    std::cout << "[INFO] Warpage unit scale: " << op.unit << " → " << unitScale << " mm\n";

    // 4. Collect part nodes
    std::set<int> nodeIds;
    for (int p : pids) {
        const auto ids = getPartNodeIds(p);
        nodeIds.insert(ids.begin(), ids.end());
    }
    // Include addedElements_ nodes
    for (const auto& ae : addedElements_) {
        if (std::find(pids.begin(), pids.end(), ae.pid) == pids.end()) continue;
        for (int ni = 0; ni < 8; ++ni) {
            if (ae.nodeIds[ni] > 0) nodeIds.insert(ae.nodeIds[ni]);
        }
    }

    if (nodeIds.empty()) {
        errorMessage_ = "Warpage: part " + pidLabel + " has no nodes";
        return false;
    }

    // 5. Compute part bounding box
    double partXmin = 1e99, partXmax = -1e99;
    double partYmin = 1e99, partYmax = -1e99;
    double partZmin = 1e99, partZmax = -1e99;

    for (int nid : nodeIds) {
        Vector3D pos = getNodePosition(nid);
        partXmin = std::min(partXmin, pos.x);
        partXmax = std::max(partXmax, pos.x);
        partYmin = std::min(partYmin, pos.y);
        partYmax = std::max(partYmax, pos.y);
        partZmin = std::min(partZmin, pos.z);
        partZmax = std::max(partZmax, pos.z);
    }

    // 6. Determine data bbox
    double dataBboxXmin, dataBboxXmax, dataBboxYmin, dataBboxYmax;
    if (op.hasDataBbox) {
        dataBboxXmin = op.dataBboxXmin;
        dataBboxXmax = op.dataBboxXmax;
        dataBboxYmin = op.dataBboxYmin;
        dataBboxYmax = op.dataBboxYmax;
        std::cout << "[INFO] Using user-defined data_bbox: ["
                  << dataBboxXmin << ", " << dataBboxXmax << "] × ["
                  << dataBboxYmin << ", " << dataBboxYmax << "]\n";
    } else {
        dataBboxXmin = partXmin;
        dataBboxXmax = partXmax;
        dataBboxYmin = partYmin;
        dataBboxYmax = partYmax;
        std::cout << "[INFO] Using part bbox as data_bbox (1:1 mapping)\n";
    }

    // 7. Parse coordinate axes
    int axis1, axis2, deflAxis;
    parseAxes(op.plane, op.deflectionAxis, axis1, axis2, deflAxis);

    // 8. Compute curvatures
    grid.computeCurvatures();
    // 곡률을 0 으로 둔 방향(격자 점 3 개 미만 — 3 개면 3점 식으로 채운다 · 2026-12-04) — 곡률을 쓰는 prestress · 진단 셋(debug)일 때만 알린다(deform 은 곡률을 쓰지 않는다)
    if (op.mode == "prestress" || op.debug)
        for (const auto& w : grid.edgeWarnings()) ConsoleOutput().warning(w);

    // 10. Mode-specific processing
    if (op.mode == "deform") {
        // Direct deformation: move nodes
        for (int nid : nodeIds) {
            Vector3D pos = getNodePosition(nid);

            // Normalized coordinates
            double u = (pos[axis1] - dataBboxXmin) / (dataBboxXmax - dataBboxXmin);
            double v = (pos[axis2] - dataBboxYmin) / (dataBboxYmax - dataBboxYmin);

            // Outside data_bbox handling
            double w = 0.0;
            if (u < 0 || u > 1 || v < 0 || v > 1) {
                if (op.outsideBehavior == "clamp") {
                    u = std::clamp(u, 0.0, 1.0);
                    v = std::clamp(v, 0.0, 1.0);
                    w = grid.interpolate(u, v) * unitScale * op.morphFactor;
                } else if (op.outsideBehavior == "extrapolate") {
                    if (!warnedExtrapolation_) {
                        std::cout << "[WARNING] Warpage: extrapolating outside data_bbox\n";
                        warnedExtrapolation_ = true;
                    }
                    w = grid.interpolate(u, v) * unitScale * op.morphFactor;
                } else {
                    w = 0.0; // "zero"
                }
            } else {
                w = grid.interpolate(u, v) * unitScale * op.morphFactor;
            }

            // Apply deflection
            pos[deflAxis] += w * deflSign_;
            modifiedNodePositions_[nid] = pos;
        }

        std::cout << "[INFO] Applied deform mode - nodes moved\n";

    } else if (op.mode == "prestress") {
        // Reverse initial stress calculation — 이 처리의 요소 결과만 쌓는다(B17 · 2026-12-03). 예전엔 누적 표(elementStresses_)를 통째로
        //   옮겨 둘째 warpage 가 앞 처리의 요소를 다시 실었고(덱 쓰기의 합치기에서 앞 파트 응력이 두 배 — 실측), 셸도 솔리드로
        //   (isShell = false) 두께 방향 같은 값을 썼다
        std::vector<ElementResult> opResults;
        if (!calculateWarpagePrestress(op, grid,
                                       dataBboxXmin, dataBboxXmax,
                                       dataBboxYmin, dataBboxYmax,
                                       unitScale, axis1, axis2, deflAxis,
                                       E, nu, opResults)) {
            return false;
        }
        accumulatedResults_.insert(accumulatedResults_.end(), opResults.begin(), opResults.end());

        std::cout << "[INFO] Applied prestress mode - initial stress generated\n";
    }

    // 11. Debug export — 처리 **뒤**에 쓴다(2026-11-08 · 최종 검토 R2): prestress 가 응력을 냈으면 이 실행이 dynain 을 쓸 것이 그때
    //   정해진다 — 진단 셋을 쓰기 전에 그 dynain 을 견준다(`guardDynainBeforeMidRun`). 진단 셋은 격자 자료뿐이라 처리와 상관없다
    if (op.debug) {
        // ★debug_prefix 도 YAML 안의 상대 경로라 YAML 폴더 기준이다(§3.1(a) · 2026-11-07) — 예전엔 작업 폴더 기준이었다
        const std::string debugPrefix = yamlResolvePath(configDir, op.debugPrefix);
        // ★진단 파일도 이 실행이 쓰는 파일이다 — 덱보다 먼저 쓰므로 여기서 읽은 파일과 견준다(2026-11-07 · 쓰기 관문)
        std::string why;
        if (output_guard::findClash({debugPrefix + "_raw.dat", debugPrefix + "_curvature.dat",
                                     debugPrefix + "_warpage.vtk"}, guardInputs_, why)) {
            errorMessage_ = "warpage debug_prefix: " + why + " — 출력 파일을 쓰지 않았습니다";
            return false;
        }
        if (!guardDynainBeforeMidRun("warpage debug")) return false;
        // ★쓰기 직전 — 셋이 실행 전부터 있었는지 · 만들 폴더(없는 조상 전부)를 적는다(--strict-no-write 로 멈추면 이 실행이 쓴 것만 지운다 · D18)
        for (const char* sfx : {"_raw.dat", "_curvature.dat", "_warpage.vtk"}) noteMidRunTarget(debugPrefix + sfx);
        std::vector<std::string> newDirs;
        {
            std::error_code ec;
            for (std::filesystem::path dir = std::filesystem::path(debugPrefix).parent_path();
                 !dir.empty() && !std::filesystem::exists(dir, ec); dir = dir.parent_path())
                newDirs.insert(newDirs.begin(), dir.string());
        }
        // ★없는 폴더는 만들고, 진단 셋을 다 쓰지 못하면 덱을 쓰기 전에 멈춘다(2026-11-08) — 예전엔 쓰지 못하고도 rc 0 에 「Exported」
        std::string exportErr;
        if (!grid.exportDebugData(debugPrefix, exportErr)) {
            errorMessage_ = "warpage debug: " + exportErr + " — 덱을 쓰지 않았습니다(debug: false 로 끄거나 debug_prefix 를 고쳐라)";
            return false;
        }
        for (const char* sfx : {"_raw.dat", "_curvature.dat", "_warpage.vtk"}) midRunWritten_.push_back(debugPrefix + sfx);
        for (const auto& nd : newDirs) midRunCreatedDirs_.push_back(nd);
    }

    // 12. Validation
    validateWarpageResults(op, grid);

    warpageParts_ += static_cast<int>(pids.size());
    return true;
}

bool ModelAssembler::validateWarpageOperation(const WarpageOperation& op, const std::string& configDir) {
    std::vector<std::string> errors;

    // Required parameters — target_pid 하나 또는 target_pids 목록(한 판 · 2026-12-04)
    if (op.targetPids.empty() && op.targetPid <= 0) {
        errors.push_back("target_pid must be > 0");
    }
    for (int p : op.targetPids)
        if (p <= 0) errors.push_back("target_pids entries must be > 0 (got " + std::to_string(p) + ")");
    if (op.datFile.empty()) {
        errors.push_back("dat_file is required");
    }

    // plane validation
    if (op.plane != "xy" && op.plane != "yz" && op.plane != "zx") {
        errors.push_back("plane must be xy, yz, or zx");
    }

    // deflection_axis validation
    std::set<std::string> validAxes = {"+x", "-x", "+y", "-y", "+z", "-z", "x", "y", "z"};
    if (validAxes.find(op.deflectionAxis) == validAxes.end()) {
        errors.push_back("deflection_axis must be one of: +x, -x, +y, -y, +z, -z");
    }

    // unit validation
    std::set<std::string> validUnits = {"um", "mm", "m"};
    if (validUnits.find(op.unit) == validUnits.end()) {
        errors.push_back("unit must be one of: um, mm, m");
    }

    // morph_factor validation
    if (op.morphFactor <= 0.0) {
        errors.push_back("morph_factor must be > 0");
    }
    if (op.morphFactor > 10.0) {
        std::cout << "[WARNING] morph_factor > 10.0 may cause excessive warpage\n";
    }

    // mode validation
    if (op.mode != "prestress" && op.mode != "deform") {
        errors.push_back("mode must be prestress or deform");
    }

    // outside_behavior validation
    std::set<std::string> validBehaviors = {"zero", "clamp", "extrapolate"};
    if (validBehaviors.find(op.outsideBehavior) == validBehaviors.end()) {
        errors.push_back("outside_behavior must be zero, clamp, or extrapolate");
    }

    // data_bbox validation
    if (op.hasDataBbox) {
        if (op.dataBboxXmax <= op.dataBboxXmin) {
            errors.push_back("data_bbox: x_max must be > x_min");
        }
        if (op.dataBboxYmax <= op.dataBboxYmin) {
            errors.push_back("data_bbox: y_max must be > y_min");
        }
    }

    // Output errors
    if (!errors.empty()) {
        errorMessage_ = "Warpage validation failed:\n";
        for (const auto& err : errors) {
            errorMessage_ += "  - " + err + "\n";
        }
        return false;
    }

    return true;
}

namespace {

// ── B17 판 중면(2026-12-04) — 면 높이 · 넓이 벡터 ────────────────────────────
// 투영한 면 위 자리 (u, v) 의 deflection 축 높이 — 사변형은 쌍선형(N_k = ¼(1±s)(1±t) · 코너 차례 = 면 표 차례), 삼각형은 1차.
// 면을 면내 평면(axis1 · axis2)에 투영해 역변환한다(사변형은 가운데에서 시작하는 뉴턴). 면 밖 자리면 그대로 외삽한다.
// 투영이 퇴화하면(면이 deflection 축과 나란) 코너 높이 평균.
double wpHeightAt(const std::vector<Vector3D>& c, int a1, int a2, int d, double u, double v) {
    if (c.size() == 3) {
        const double x0 = c[0][a1], y0 = c[0][a2];
        const double ax = c[1][a1] - x0, ay = c[1][a2] - y0, bx = c[2][a1] - x0, by = c[2][a2] - y0;
        const double det = ax * by - ay * bx;
        if (std::abs(det) < 1e-300) return (c[0][d] + c[1][d] + c[2][d]) / 3.0;
        const double px = u - x0, py = v - y0;
        const double l1 = (px * by - py * bx) / det, l2 = (ax * py - ay * px) / det;
        return c[0][d] + l1 * (c[1][d] - c[0][d]) + l2 * (c[2][d] - c[0][d]);
    }
    static const double S[4] = {-1, 1, 1, -1}, T[4] = {-1, -1, 1, 1};
    double s = 0.0, t = 0.0;
    for (int it = 0; it < 20; ++it) {
        double x = 0, y = 0, xs = 0, xt = 0, ys = 0, yt = 0;
        for (int k = 0; k < 4; ++k) {
            const double n = 0.25 * (1 + S[k] * s) * (1 + T[k] * t);
            const double ns = 0.25 * S[k] * (1 + T[k] * t), nt = 0.25 * T[k] * (1 + S[k] * s);
            x += n * c[k][a1];
            y += n * c[k][a2];
            xs += ns * c[k][a1];
            xt += nt * c[k][a1];
            ys += ns * c[k][a2];
            yt += nt * c[k][a2];
        }
        const double det = xs * yt - xt * ys;
        if (std::abs(det) < 1e-300) {
            double h = 0.0;
            for (const auto& p : c) h += p[d];
            return h / static_cast<double>(c.size());
        }
        const double rx = u - x, ry = v - y;
        const double ds = (yt * rx - xt * ry) / det, dt = (-ys * rx + xs * ry) / det;
        s += ds;
        t += dt;
        if (std::abs(ds) + std::abs(dt) < 1e-14) break;
    }
    double h = 0.0;
    for (int k = 0; k < 4; ++k) h += 0.25 * (1 + S[k] * s) * (1 + T[k] * t) * c[k][d];
    return h;
}

// 면의 넓이 벡터(뉴얼 — 넓이의 두 배) — 바깥 감김이면 바깥쪽
Vector3D wpAreaVec(const std::vector<Vector3D>& c) {
    Vector3D n(0, 0, 0);
    for (size_t k = 0; k < c.size(); ++k) {
        const Vector3D& a = c[k];
        const Vector3D& b = c[(k + 1) % c.size()];
        n.x += (a.y - b.y) * (a.z + b.z);
        n.y += (a.z - b.z) * (a.x + b.x);
        n.z += (a.x - b.x) * (a.y + b.y);
    }
    return n;
}

}  // namespace

bool ModelAssembler::calculateWarpagePrestress(
    const WarpageOperation& op,
    const WarpageGrid& grid,
    double dataBboxXmin, double dataBboxXmax,
    double dataBboxYmin, double dataBboxYmax,
    double unitScale,
    int axis1, int axis2, int deflAxis,
    double E, double nu,
    std::vector<ElementResult>& results)
{
    // 대상 파트 — ★target_pids 면 그 파트들을 **한 판**으로 본다(2026-12-04 · 사용자 결정 「여러 파트를 한 판으로」 — 적층 판의 중면은
    //   하나다). 따로 준 파트(warpage 처리를 따로 · target_pid 하나씩)는 예전처럼 파트마다 제 중면이다
    const std::vector<int> pids = op.targetPids.empty() ? std::vector<int>{op.targetPid} : op.targetPids;
    const std::set<int> pidSet(pids.begin(), pids.end());
    std::string pidLabel;
    for (int p : pids) pidLabel += (pidLabel.empty() ? "" : ",") + std::to_string(p);

    // ★E 가 없으면 rc 1 — 아무것도 쓰지 않는다(2026-12-04 · 리뷰 11). 예전엔 [ERROR] 한 줄을 찍고 true 를 돌려 응력 없는 덱을 rc 0 으로 냈다
    if (!(E > 0)) {
        errorMessage_ = "warpage prestress: 재질 E 가 없다(맨 위 material: 아래 E · nu 를 주라) — 응력을 셀 수 없다. 출력 파일을 쓰지 않았습니다";
        return false;
    }

    double factor = E / (1 - nu*nu);
    std::cout << "[INFO] Material: E=" << E << ", nu=" << nu << "\n";
    if (op.debug) std::cout << "[DEBUG] useFiniteStrain = " << (op.useFiniteStrain ? "TRUE" : "FALSE") << "\n";

    // ★B17(2026-12-03 · 사용자 결정 「Kirchhoff 판 이론대로」) — 두께 방향 거리 z 를 그 자리 판의 중면에서 잰다(중면 0 · 두께 방향 선형).
    //   z 는 deflection_axis 의 **전역 축**(x · y · z) 양의 쪽이 + 다 — `-z` 를 줘도 z 는 +z 쪽이 + 이고, 부호는 아래 식의 deflSign_ 이 맡는다
    //   (그래서 -z 설정은 +z 설정의 거울이다).
    //   솔리드 — ★중면은 **면으로 이어진 기둥**에서 잡는다(2026-12-04 · 사용자 결정 「면으로 이어진 기둥 + 튀는 기둥 경고」). 요소마다
    //   deflection 축과 가장 나란한 맞은편 면 짝을 위 · 아래 면으로 고르고, 위 면을 아래 면으로 나눠 가진 요소를 위로 이어 기둥을 만든다
    //   (절점을 나눠 갖지 않은 적층은 좌표가 겹치는 면으로 잇는다). 기둥의 중면은 맨 아래 요소의 아래 면과 맨 위 요소의 위 면의 가운데 —
    //   면마다 절점(코너)에서 정확하고 그 사이는 쌍선형이다. 점 하나의 z = 그 점의 deflection 축 값 − 그 점 **면내 자리**의 중면 높이
    //   (요소 중심이든 적분점이든 — 기울거나 휜 판도 그 자리 중면에서 잰다). 예전엔 면내 칸(요소 크기의 중앙값)에 절점을 모아 칸들의
    //   최소 · 최대를 썼다 — 이웃 기둥(리브 · 계단)이 칸을 나눠 이웃 판 요소의 중면을 끌어가 위층 부호가 뒤집혔고, 기울거나 휜 판은
    //   요소 면내 범위의 최소 · 최대라 중면이 어긋났다. ★두께가 판의 전형 두께(기둥 두께 중앙값 T)의 1.5 배를 넘거나 0.67 배에 못 미치는
    //   기둥(리브 · 보스 · 계단)은 세어 경고하고, 그 기둥의 중면은 **판 몫**으로 잡는다 — 이웃(튀지 않은 · 이미 잡은) 기둥 중면 ±T/2 안에
    //   중심이 드는 요소들(맨 아래 ~ 맨 위)의 아래 · 위 면. 리브 위 요소는 판 중면에서 잰 z 로 응력을 받는다.
    //   한 기둥이 요소 하나뿐(판 몫이 한 층)이면 중심이 중면이라 굽힘 응력이 0 이다 — 적분점 하나(NINT 1)로는 한 요소 안의 선형 분포를
    //   실을 수 없다 → 경고 한 줄로 센다(카드를 쓴 요소만). ★단 그 파트가 ELFORM 2(완전 적분 8 점)면 적분점마다 쓴다(2026-12-03 · 사용자
    //   결정 「적분점마다 쓴다」) — 점마다 등매개 형상함수로 제 위치를 잡아 그 자리 중면에서 잰 z 로 응력을 셈하고 *INITIAL_STRESS_SOLID
    //   를 NINT 8 로 쓴다(점 차례는 ElementResult::ipStress). 곡률 · 기울기는 요소 중심 값 그대로다. ELFORM 3 은 적분점이 14 개라
    //   (Theory Manual §4.9 · Vol_I 「NINT may be 1, 8, or 14」) 8 점으로 쓰지 않고 경고에 남긴다(결정 대기).
    //   기둥을 못 이루는 솔리드(사면체 · 옆으로 누운 쐐기 · 위 · 아래 면이 deflection 축과 60° 넘게 기운 요소)는 그 요소 중심을 지나는
    //   deflection 축 줄이 그런 요소들의 바깥 면과 만나는 가장 낮은 · 높은 자리의 가운데를 중면으로 쓴다.
    //   셸 — z = ±t/2(t 는 요소 두께 · 없으면 *SECTION_SHELL 두께). T = +1(셸 법선 쪽)이 전역 + 쪽이면 위 = +t/2, 아니면 거꾸로 짝짓는다.
    //   von Kármán(finite_strain · 기본 true)의 막 변형률은 두께 방향으로 같고 굽힘 항만 z 에 선형이다. ★굽힘 항의 부호는 Kirchhoff 와
    //   같다(+z·κ·s · 2026-12-03 사용자 결정 「Kirchhoff 부호로 맞춘다」). ★막 전단은 텐서 변형률 ε₁₂ = ½·(∂w/∂u)(∂w/∂v) 다(2026-12-04 ·
    //   리뷰) — 응력은 σ₁₂ = 2G·ε₁₂ = E/(1+ν)·ε₁₂ 라 공학 전단 γ = (∂w/∂u)(∂w/∂v) 를 그대로 넣으면 두 배가 된다(예전 값이 그랬다).
    //   굽힘 전단 z·κ₁₂(κ₁₂ = ∂²w/∂u∂v 는 텐서 비틀림)는 그대로다.
    //   ★면내 응력은 판 평면의 두 축(axis1 · axis2)의 전역 칸에 쓴다(2026-12-04 · 리뷰 12) — plane: yz 면 σyy · σzz · σyz, zx 면 σzz · σxx ·
    //   σzx. 예전엔 어느 평면이든 xx · yy · xy 칸에 썼다(yz · zx 판의 응력이 엉뚱한 성분으로 갔다)
    auto stressAt = [&](double z, double kxx, double kyy, double kxy, double gx, double gy) {
        double eps_xx, eps_yy, eps_xy;   // 판 국소(1 = axis1 · 2 = axis2) 텐서 변형률
        if (op.useFiniteStrain) {
            // von Kármán: 막(비선형 · 두께 방향 일정) + 굽힘(z 에 선형 · Kirchhoff 와 같은 부호)
            eps_xx = 0.5 * gx * gx + z * kxx * deflSign_;
            eps_yy = 0.5 * gy * gy + z * kyy * deflSign_;
            eps_xy = 0.5 * gx * gy + z * kxy * deflSign_;
        } else {
            // Kirchhoff-Love: ε = z·κ (굽힘만)
            eps_xx = z * kxx * deflSign_;
            eps_yy = z * kyy * deflSign_;
            eps_xy = z * kxy * deflSign_;
        }
        // Stresses (plane stress) — Reverse sign
        const double s11 = -factor * (eps_xx + nu * eps_yy);
        const double s22 = -factor * (eps_yy + nu * eps_xx);
        const double s12 = -(E / (1 + nu)) * eps_xy;
        StressTensor st;   // 판에 수직인 칸(σ_dd · 두 면외 전단)은 0(평면 응력)
        double* diag[3] = {&st.xx, &st.yy, &st.zz};
        *diag[axis1] = s11;
        *diag[axis2] = s22;
        const int lo = std::min(axis1, axis2), hi = std::max(axis1, axis2);
        if (lo == 0 && hi == 1) st.xy = s12;
        else if (lo == 1 && hi == 2) st.yz = s12;
        else st.xz = s12;
        return st;
    };

    // 대상 파트의 솔리드 · 셸. ★두께 셸(*ELEMENT_TSHELL)은 뛴다 — 두께 셸 번호에 *INITIAL_STRESS_SOLID 를 쓰지 않는다(2026-12-04 · 리뷰 10 ·
    //   squeeze D16 과 같은 규칙). 대상이 두께 셸뿐이면 rc 1, 섞였으면 경고 한 줄
    std::vector<const Element*> solids, shells;
    size_t tshellCount = 0;
    for (const auto& [eid, elem] : baseMesh_.getElements()) {
        if (!pidSet.count(elem.partId)) continue;
        if (elem.type == ElementType::QUAD4) shells.push_back(&elem);
        else if (baseMesh_.thickShellIds.count(eid)) ++tshellCount;
        else solids.push_back(&elem);
    }
    if (tshellCount > 0) {
        if (solids.empty() && shells.empty()) {
            errorMessage_ = "warpage prestress 는 솔리드 · 셸만 — PID " + pidLabel + " 의 요소가 두께 셸(*ELEMENT_TSHELL) " +
                            std::to_string(tshellCount) + " 개뿐이다 — 두께 셸 번호에 *INITIAL_STRESS_SOLID 를 쓰지 않는다(squeeze 와 같은 규칙). "
                            "출력 파일을 쓰지 않았습니다";
            return false;
        }
        ConsoleOutput().warning("warpage PID " + pidLabel + " 에 두께 셸(*ELEMENT_TSHELL)이 섞였다 — 솔리드 " + std::to_string(solids.size()) +
                                " 개 · 셸 " + std::to_string(shells.size()) + " 개에만 초기 응력을 쓰고 두께 셸 " + std::to_string(tshellCount) +
                                " 개는 뛰었다");
    }

    // 셸 두께 — ★요소마다 두께(`*ELEMENT_SHELL_THICKNESS` · `_BETA` · `_MCID` 의 THIC1-4)가 있으면 그 요소는 코너 두께의 평균을 쓰고(0 인
    //   칸은 섹션 T1 — Vol_I *ELEMENT_SHELL 주석 1 · 삼각형(N3 == N4)은 THIC1-3), 없으면 *PART 의 SECID → *SECTION_SHELL T1(formstrain 과
    //   같은 자리), 둘 다 없으면 지어내지 않고 멈춘다(2026-12-03 · 사용자 결정 「요소 두께도 읽는다」). 요소 두께는 리더를 고치지 않고 주 덱
    //   줄(rawLines_ — baseMesh_ 를 읽은 그 덱)에서 공용 걸음으로 읽는다. 파트마다 섹션 T1 이 다를 수 있다(target_pids)
    std::map<int, double> partShellT;   // PID → 섹션 T1(없으면 0)
    std::map<int, double> elemT;        // EID → 요소 두께(요소 두께 카드가 있는 셸만)
    if (!shells.empty()) {
        for (int p : pids) {
            double t = 0.0;
            auto pit = baseMesh_.parts.find(p);
            if (pit != baseMesh_.parts.end()) {
                auto sit = baseMesh_.shellSections.find(pit->second.sectionId);
                if (sit != baseMesh_.shellSections.end()) t = sit->second.thickness;
            }
            partShellT[p] = t;
        }
        std::set<int> shellIds;
        for (const auto* e : shells) shellIds.insert(e->id);
        long long badEid = 0, noSecEid = 0;
        forEachGridCard(rawLines_, baseMesh_, [&](const GridCard& c) {
            if (c.family != ElemFamily::SHELL || !c.thicknessCard || !pidSet.count(deckscan::fieldInt(c.f, 1))) return;
            const int eid = deckscan::fieldInt(c.f, 0);
            if (!shellIds.count(eid) || badEid || noSecEid) return;
            const double secT = partShellT[deckscan::fieldInt(c.f, 1)];
            const std::vector<double> th = shellCardThickness(rawLines_, c);
            const size_t corners = (deckscan::fieldInt(c.f, 4) == deckscan::fieldInt(c.f, 5)) ? 3 : 4;
            double sum = 0.0;
            for (size_t q = 0; q < corners; ++q) {
                const double t = q < th.size() ? th[q] : 0.0;
                if (!(t >= 0.0)) { badEid = eid; return; }          // 못 읽은 칸 · 음수
                if (t == 0.0 && !(secT > 0.0)) { noSecEid = eid; return; }
                sum += (t > 0.0) ? t : secT;
            }
            elemT[eid] = sum / static_cast<double>(corners);
        });
        // ★COMPOSITE 셸(`*ELEMENT_SHELL_COMPOSITE` · `_LONG`)의 두께는 층 두께의 합이다(2026-12-04 · 사용자 결정 「COMPOSITE 를 아는 걸음
        //   전부」 — 설명서 「The thickness of each shell is the summation of the integration point thicknesses」 · 「these values overrule
        //   values specified elsewhere」 — 섹션 T1 을 덮는다). 예전엔 섹션 T1 을 썼고 없으면 rc 1 이었다. 층 줄은 리더가 담은 덧카드 원문
        for (const auto* e : shells) {
            if (badEid) break;
            const auto* v = baseMesh_.variantOf(e->id);
            if (!v || v->kw < 0 || static_cast<size_t>(v->kw) >= baseMesh_.variantKeywords.size()) continue;
            const std::string& kw = baseMesh_.variantKeywords[static_cast<size_t>(v->kw)];
            if (kw.rfind("*ELEMENT_SHELL", 0) != 0 || kw.find("COMPOSITE") == std::string::npos) continue;
            const bool lng = kw.find("_LONG") != std::string::npos;
            double sum = 0.0;
            size_t plies = 0;
            for (const auto& l : v->extra)
                for (const auto& ply : compositePlies(l, v->fw, lng)) {
                    if (!(ply.thick >= 0.0)) { badEid = e->id; break; }
                    sum += ply.thick;
                    ++plies;
                }
            if (badEid) break;
            if (plies > 0 && sum > 0.0) elemT[e->id] = sum;
            else elemT.erase(e->id);
        }
        if (badEid) {
            errorMessage_ = "warpage: 셸 요소 " + std::to_string(badEid) + " 의 요소 두께(*ELEMENT_SHELL_THICKNESS 의 THIC 칸 · COMPOSITE 층 두께)를 "
                            "읽지 못했다(음수 · "
                            "숫자 아님) — 출력 파일을 쓰지 않았습니다";
            return false;
        }
        long long missing = 0;
        for (const auto* e : shells)
            if (!elemT.count(e->id) && !(partShellT[e->partId] > 0.0)) { missing = e->id; break; }
        if (noSecEid || missing) {
            errorMessage_ = "warpage: 셸 PID " + pidLabel + " 의 두께를 요소(*ELEMENT_SHELL_THICKNESS)에서도 *SECTION_SHELL(T1)"
                            "에서도 찾지 못했다" + (noSecEid ? " (요소 " + std::to_string(noSecEid) + " 의 THIC 칸이 0)" :
                                                   " (요소 " + std::to_string(missing) + ")") +
                            " — 셸의 위 · 아래 면 응력(±t/2)을 셀 수 없다. 출력 파일을 쓰지 않았습니다";
            return false;
        }
    }

    // ── 솔리드 기둥 ─────────────────────────────────────────────────────────
    const int d = deflAxis;
    auto ipOf = [&](const Vector3D& p) { return std::make_pair(p[axis1], p[axis2]); };
    Vector3D dHat(0, 0, 0);
    dHat[d] = 1.0;
    struct SolidCol {
        std::vector<int> el;      // 아래부터 요소 자리(sol 차례)
        int lo = 0, hi = 0;       // 판 몫(el 자리) — 중면은 el[lo] 의 아래 면 · el[hi] 의 위 면
        double thick = 0.0;       // 기둥 전체 두께(가운데 자리)
        bool outlier = false, resolved = false, plateFound = false;
        std::set<int> nbr;        // 옆면으로 닿은 기둥
    };
    const size_t ns = solids.size();
    std::vector<int> botF(ns, -1), topF(ns, -1), colOf(ns, -1), up(ns, -1), down(ns, -1);
    std::vector<std::vector<Vector3D>> botC(ns), topC(ns);   // 아래 · 위 면 코너 좌표(바깥 감김)
    std::vector<Vector3D> cen(ns);
    auto cornersOf = [&](const Element& e, const topo::Face& f) {
        std::vector<Vector3D> c;
        for (int k = 0; k < f.n; ++k) c.push_back(getNodePosition(e.nodeIds[f.v[k]]));
        return c;
    };
    auto keyOf = [&](const Element& e, const topo::Face& f) {
        std::vector<int> k;
        for (int q = 0; q < f.n; ++q) k.push_back(e.nodeIds[f.v[q]]);
        std::sort(k.begin(), k.end());
        k.erase(std::unique(k.begin(), k.end()), k.end());
        return k;
    };
    std::map<std::vector<int>, std::vector<std::pair<int, int>>> faceOwners;   // 면 열쇠 → (sol 자리, 면 자리)
    for (size_t i = 0; i < ns; ++i) {
        const Element& e = *solids[i];
        Vector3D c(0, 0, 0);
        int cnt = 0;
        std::set<int> uniq;
        for (int ni = 0; ni < 8; ++ni) {
            if (e.nodeIds[ni] <= 0 || !uniq.insert(e.nodeIds[ni]).second) continue;
            c = c + getNodePosition(e.nodeIds[ni]);
            ++cnt;
        }
        cen[i] = cnt ? c * (1.0 / cnt) : c;
        // 위 · 아래 면 짝 — 육면체(꼭짓점 8 개)는 맞은편 셋 중 deflection 축과 가장 나란한 짝, 쐐기는 삼각형 짝(옆으로 누우면 기둥이 아니다)
        const bool hex = (e.type == ElementType::HEX8 || e.type == ElementType::HEX20) && uniq.size() == 8;
        const bool wedge = (e.type == ElementType::PENTA6);
        if (!hex && !wedge) continue;
        const auto& faces = topo::facesOf(e.type);
        std::vector<std::pair<int, int>> pairs = hex ? std::vector<std::pair<int, int>>{{0, 1}, {2, 3}, {4, 5}}
                                                     : std::vector<std::pair<int, int>>{{0, 1}};
        double best = 0.0;
        int bb = -1, tt = -1;
        for (const auto& [fa, fb] : pairs) {
            const Vector3D na = wpAreaVec(cornersOf(e, faces[fa])).normalized();
            const Vector3D nb = wpAreaVec(cornersOf(e, faces[fb])).normalized();
            const double score = 0.5 * (nb.dot(dHat) - na.dot(dHat));   // fb 가 위면 +
            if (std::abs(score) > std::abs(best)) { best = score; bb = score > 0 ? fa : fb; tt = score > 0 ? fb : fa; }
        }
        if (wedge) {   // 쐐기는 삼각형 짝이 가장 나란해야 기둥이다 — 사변형 옆면이 더 나란하면 누운 쐐기
            for (int fq = 2; fq < 5 && bb >= 0; ++fq)
                if (std::abs(wpAreaVec(cornersOf(e, faces[fq])).normalized().dot(dHat)) > std::abs(best)) bb = tt = -1;
        }
        if (bb < 0 || std::abs(best) < 0.5) continue;   // 위 · 아래 면이 deflection 축과 60° 넘게 기울었다 — 기둥이 아니다
        botF[i] = bb;
        topF[i] = tt;
        botC[i] = cornersOf(e, faces[bb]);
        topC[i] = cornersOf(e, faces[tt]);
        for (int fi = 0; fi < static_cast<int>(faces.size()); ++fi) faceOwners[keyOf(e, faces[fi])].push_back({static_cast<int>(i), fi});
    }
    // 위로 잇기 — 위 면을 아래 면으로 나눠 가진 요소. 절점을 나눠 갖지 않으면(적층을 따로 묶은 덱) 좌표가 겹치는 면으로
    for (size_t i = 0; i < ns; ++i) {
        if (topF[i] < 0) continue;
        const auto& faces = topo::facesOf(solids[i]->type);
        auto it = faceOwners.find(keyOf(*solids[i], faces[topF[i]]));
        if (it == faceOwners.end()) continue;
        for (const auto& [j, fj] : it->second) {
            if (j == static_cast<int>(i) || fj != botF[j] || down[j] >= 0) continue;
            up[i] = j;
            down[j] = static_cast<int>(i);
            break;
        }
    }
    {
        std::vector<double> sz;
        for (size_t i = 0; i < ns; ++i)
            if (topF[i] >= 0) sz.push_back(std::sqrt(0.5 * wpAreaVec(topC[i]).magnitude()));
        double tol = 0.0;
        if (!sz.empty()) {
            std::nth_element(sz.begin(), sz.begin() + sz.size() / 2, sz.end());
            tol = 1e-4 * sz[sz.size() / 2];
        }
        if (tol > 0.0) {
            auto cell = [&](const Vector3D& p) {
                return std::make_tuple(static_cast<long long>(std::floor(p.x / tol)), static_cast<long long>(std::floor(p.y / tol)),
                                       static_cast<long long>(std::floor(p.z / tol)));
            };
            auto faceCen = [](const std::vector<Vector3D>& c) {
                Vector3D s(0, 0, 0);
                for (const auto& p : c) s = s + p;
                return s * (1.0 / static_cast<double>(c.size()));
            };
            std::map<std::tuple<long long, long long, long long>, std::vector<int>> freeBottoms;
            for (size_t j = 0; j < ns; ++j)
                if (botF[j] >= 0 && down[j] < 0) freeBottoms[cell(faceCen(botC[j]))].push_back(static_cast<int>(j));
            for (size_t i = 0; i < ns; ++i) {
                if (topF[i] < 0 || up[i] >= 0) continue;
                const Vector3D fc = faceCen(topC[i]);
                const auto [cx, cy, cz] = cell(fc);
                int found = -1;
                for (long long a = -1; a <= 1 && found < 0; ++a)
                    for (long long b = -1; b <= 1 && found < 0; ++b)
                        for (long long g = -1; g <= 1 && found < 0; ++g) {
                            auto f = freeBottoms.find(std::make_tuple(cx + a, cy + b, cz + g));
                            if (f == freeBottoms.end()) continue;
                            for (int j : f->second) {
                                if (j == static_cast<int>(i) || down[j] >= 0 || botC[j].size() != topC[i].size()) continue;
                                bool all = true;
                                for (const auto& p : topC[i]) {
                                    bool hit = false;
                                    for (const auto& q : botC[j]) hit = hit || (p - q).magnitude() <= tol;
                                    all = all && hit;
                                }
                                if (all) { found = j; break; }
                            }
                        }
                if (found >= 0) { up[i] = found; down[found] = static_cast<int>(i); }
            }
        }
    }
    // 기둥 — 아래가 없는 요소부터 위로
    std::vector<SolidCol> cols;
    for (size_t i = 0; i < ns; ++i) {
        if (topF[i] < 0 || down[i] >= 0) continue;
        SolidCol c;
        for (int k = static_cast<int>(i); k >= 0 && colOf[k] < 0; k = up[k]) {
            colOf[k] = static_cast<int>(cols.size());
            c.el.push_back(k);
        }
        c.lo = 0;
        c.hi = static_cast<int>(c.el.size()) - 1;
        cols.push_back(c);
    }
    // 옆면 이웃 기둥
    for (const auto& [key, owners] : faceOwners) {
        if (owners.size() < 2) continue;
        for (size_t a = 0; a < owners.size(); ++a)
            for (size_t b = a + 1; b < owners.size(); ++b) {
                const int ca = colOf[owners[a].first], cb = colOf[owners[b].first];
                if (ca < 0 || cb < 0 || ca == cb) continue;
                cols[ca].nbr.insert(cb);
                cols[cb].nbr.insert(ca);
            }
    }
    // 기둥의 중면 높이 — 면내 자리 (u, v) 에서 판 몫(el[lo] 의 아래 면 · el[hi] 의 위 면)의 가운데
    auto colMid = [&](const SolidCol& c, double u, double v) {
        return 0.5 * (wpHeightAt(botC[c.el[c.lo]], axis1, axis2, d, u, v) + wpHeightAt(topC[c.el[c.hi]], axis1, axis2, d, u, v));
    };
    auto colCenter = [&](const SolidCol& c) {
        Vector3D s(0, 0, 0);
        for (const auto& p : botC[c.el.front()]) s = s + p;
        return s * (1.0 / static_cast<double>(botC[c.el.front()].size()));
    };
    double typicalT = 0.0;
    size_t thickCols = 0, thinCols = 0, plateCols = 0;
    if (!cols.empty()) {
        std::vector<double> ts;
        for (auto& c : cols) {
            const auto [u, v] = ipOf(colCenter(c));
            c.thick = wpHeightAt(topC[c.el.back()], axis1, axis2, d, u, v) - wpHeightAt(botC[c.el.front()], axis1, axis2, d, u, v);
            ts.push_back(c.thick);
        }
        std::nth_element(ts.begin(), ts.begin() + ts.size() / 2, ts.end());
        typicalT = ts[ts.size() / 2];
        // ★튀는 기둥 — 전형 두께(기둥 두께의 중앙값)의 1.5 배 넘음(리브 · 보스 · 두꺼운 계단) · 0.67 배 밑(얇은 계단 · 홈). 1.5 배는 판 두께의
        //   흔한 고르지 않음(도금 · 몰드 차)보다 크고 리브 · 보스(보통 두 배 이상)보다 작다. 0.67 은 그 역수(≈ 1/1.5)라 위 · 아래가 같은 비다
        for (auto& c : cols) {
            if (typicalT > 0.0 && c.thick > 1.5 * typicalT) { c.outlier = true; ++thickCols; }
            else if (typicalT > 0.0 && c.thick < 0.67 * typicalT) { c.outlier = true; ++thinCols; }
            else c.resolved = true;
        }
        // 판 몫 — 이웃(잡은) 기둥 중면 ±T/2 안에 중심이 드는 요소들. 잡은 기둥에서 퍼져 나간다(넓은 보스 · 계단 안쪽도 판 중면을 잇는다)
        std::deque<int> q;
        for (size_t ci = 0; ci < cols.size(); ++ci)
            if (cols[ci].outlier)
                for (int nb : cols[ci].nbr)
                    if (cols[nb].resolved) { q.push_back(static_cast<int>(ci)); break; }
        while (!q.empty()) {
            const int ci = q.front();
            q.pop_front();
            SolidCol& c = cols[ci];
            if (c.resolved) continue;
            std::vector<int> refs;
            for (int nb : c.nbr)
                if (cols[nb].resolved) refs.push_back(nb);
            if (refs.empty()) continue;
            int first = -1, last = -1;
            for (int k = 0; k < static_cast<int>(c.el.size()); ++k) {
                const Vector3D& p = cen[c.el[k]];
                const auto [u, v] = ipOf(p);
                double m = 0.0;
                for (int nb : refs) m += colMid(cols[nb], u, v);
                m /= static_cast<double>(refs.size());
                if (std::abs(p[d] - m) <= 0.5 * typicalT * (1.0 + 1e-9)) {
                    if (first < 0) first = k;
                    last = k;
                }
            }
            if (first >= 0) { c.lo = first; c.hi = last; c.plateFound = true; ++plateCols; }
            c.resolved = true;
            for (int nb : c.nbr)
                if (!cols[nb].resolved) q.push_back(nb);
        }
    }

    // 기둥을 못 이룬 솔리드 — 그 요소들의 바깥 면(둘이 나눠 갖지 않은 면)을 deflection 축 줄로 꿰어 가장 낮은 · 높은 자리의 가운데
    std::vector<std::vector<Vector3D>> looseFaces;
    std::map<std::pair<long long, long long>, std::vector<int>> looseBins;   // 면내 칸 → 바깥 면 자리(투영 상자가 걸친 칸 모두)
    double looseCell = 1.0;
    {
        std::map<std::vector<int>, std::pair<int, int>> cnt;   // 면 열쇠 → (나온 수, 첫 요소 자리 · 면)
        std::map<std::vector<int>, std::vector<Vector3D>> geo;
        for (size_t i = 0; i < ns; ++i) {
            if (topF[i] >= 0) continue;
            const Element& e = *solids[i];
            for (const auto& f : topo::facesOf(e.type)) {
                auto k = keyOf(e, f);
                if (k.size() < 3) continue;
                ++cnt[k].first;
                geo[k] = cornersOf(e, f);
            }
        }
        for (const auto& [k, n] : cnt)
            if (n.first == 1) looseFaces.push_back(geo[k]);
        std::vector<double> ext;
        for (const auto& f : looseFaces) {
            double a1lo = std::numeric_limits<double>::max(), a1hi = -a1lo, a2lo = a1lo, a2hi = -a1lo;
            for (const auto& p : f) {
                a1lo = std::min(a1lo, p[axis1]); a1hi = std::max(a1hi, p[axis1]);
                a2lo = std::min(a2lo, p[axis2]); a2hi = std::max(a2hi, p[axis2]);
            }
            ext.push_back(std::max(a1hi - a1lo, a2hi - a2lo));
        }
        if (!ext.empty()) {
            std::nth_element(ext.begin(), ext.begin() + ext.size() / 2, ext.end());
            if (ext[ext.size() / 2] > 0.0 && std::isfinite(ext[ext.size() / 2])) looseCell = ext[ext.size() / 2];
        }
        for (size_t fi = 0; fi < looseFaces.size(); ++fi) {
            double a1lo = std::numeric_limits<double>::max(), a1hi = -a1lo, a2lo = a1lo, a2hi = -a1lo;
            for (const auto& p : looseFaces[fi]) {
                a1lo = std::min(a1lo, p[axis1]); a1hi = std::max(a1hi, p[axis1]);
                a2lo = std::min(a2lo, p[axis2]); a2hi = std::max(a2hi, p[axis2]);
            }
            for (long long c1 = (long long)std::floor(a1lo / looseCell); c1 <= (long long)std::floor(a1hi / looseCell); ++c1)
                for (long long c2 = (long long)std::floor(a2lo / looseCell); c2 <= (long long)std::floor(a2hi / looseCell); ++c2)
                    looseBins[{c1, c2}].push_back(static_cast<int>(fi));
        }
    }
    auto looseMid = [&](const Vector3D& p, double& thick) {
        const auto [u, v] = ipOf(p);
        double lo = std::numeric_limits<double>::max(), hi = -lo;
        auto bin = looseBins.find({(long long)std::floor(u / looseCell), (long long)std::floor(v / looseCell)});
        if (bin == looseBins.end()) { thick = 0.0; return p[d]; }
        for (int fi : bin->second) {
            const auto& f = looseFaces[fi];
            // 투영한 면 안인가 — 삼각형으로 쪼개 무게중심 좌표로 본다
            for (size_t t = 1; t + 1 < f.size(); ++t) {
                const std::vector<Vector3D> tri = {f[0], f[t], f[t + 1]};
                const double ax = tri[1][axis1] - tri[0][axis1], ay = tri[1][axis2] - tri[0][axis2];
                const double bx = tri[2][axis1] - tri[0][axis1], by = tri[2][axis2] - tri[0][axis2];
                const double det = ax * by - ay * bx;
                if (std::abs(det) < 1e-300) continue;
                const double px = u - tri[0][axis1], py = v - tri[0][axis2];
                const double l1 = (px * by - py * bx) / det, l2 = (ax * py - ay * px) / det;
                if (l1 < -1e-9 || l2 < -1e-9 || l1 + l2 > 1 + 1e-9) continue;
                const double h = tri[0][d] + l1 * (tri[1][d] - tri[0][d]) + l2 * (tri[2][d] - tri[0][d]);
                lo = std::min(lo, h);
                hi = std::max(hi, h);
            }
        }
        if (hi < lo) { thick = 0.0; return p[d]; }
        thick = hi - lo;
        return 0.5 * (lo + hi);
    };

    size_t perIpCount = 0, singleCarded = 0;   // 적분점마다 쓴 한 층 솔리드 · 카드를 쓴 한 층 솔리드(NINT 1)
    std::set<int> singleElforms;
    std::map<int, size_t> solIndex;
    for (size_t i = 0; i < ns; ++i) solIndex[solids[i]->id] = i;
    auto process = [&](const Element& elem, bool isShell) {
        // Compute element centroid
        Vector3D centroid(0, 0, 0);
        int nodeCount = 0;
        for (int ni = 0; ni < 8; ++ni) {
            int nid = elem.nodeIds[ni];
            if (nid <= 0) continue;
            Vector3D pos = getNodePosition(nid);
            centroid = centroid + pos;
            nodeCount++;
        }
        if (nodeCount == 0) return;
        centroid = centroid * (1.0 / nodeCount);

        // Normalized coordinates
        double u = (centroid[axis1] - dataBboxXmin) / (dataBboxXmax - dataBboxXmin);
        double v = (centroid[axis2] - dataBboxYmin) / (dataBboxYmax - dataBboxYmin);

        if (u < 0 || u > 1 || v < 0 || v > 1) {
            if (op.outsideBehavior != "clamp" && op.outsideBehavior != "extrapolate") {
                return; // zero behavior
            }
            if (op.outsideBehavior == "clamp") {
                u = std::clamp(u, 0.0, 1.0);
                v = std::clamp(v, 0.0, 1.0);
            }
        }

        // Grid indices
        int i = static_cast<int>(v * (grid.rows() - 1));
        int j = static_cast<int>(u * (grid.cols() - 1));
        i = std::clamp(i, 0, grid.rows() - 1);
        j = std::clamp(j, 0, grid.cols() - 1);

        // Curvatures in physical units
        double physicalLenX = dataBboxXmax - dataBboxXmin;
        double physicalLenY = dataBboxYmax - dataBboxYmin;

        double kxx = grid.getCurvatureXX(i, j) * unitScale / (physicalLenX * physicalLenX) * op.morphFactor;
        double kyy = grid.getCurvatureYY(i, j) * unitScale / (physicalLenY * physicalLenY) * op.morphFactor;
        double kxy = grid.getCurvatureXY(i, j) * unitScale / (physicalLenX * physicalLenY) * op.morphFactor;
        double gx = 0.0, gy = 0.0;
        if (op.useFiniteStrain) {
            gx = grid.getGradientX(i, j) * unitScale / physicalLenX * op.morphFactor;
            gy = grid.getGradientY(i, j) * unitScale / physicalLenY * op.morphFactor;
        }

        ElementResult er;
        er.isValid = true;
        er.elementId = elem.id;
        if (isShell) {
            // T = +1 은 셸 법선 쪽(절점 차례의 오른손) — 그쪽이 전역 + 쪽이면 위(+t/2), 아니면 아래(−t/2)
            const Vector3D p0 = getNodePosition(elem.nodeIds[0]), p1 = getNodePosition(elem.nodeIds[1]);
            const Vector3D p2 = getNodePosition(elem.nodeIds[2]), p3 = getNodePosition(elem.nodeIds[3]);
            const Vector3D n = (p2 - p0).cross(p3 - p1);
            const double tSide = (n[deflAxis] >= 0.0) ? 1.0 : -1.0;
            const auto et = elemT.find(elem.id);
            const double t = (et != elemT.end()) ? et->second : partShellT[elem.partId];   // 요소 두께가 있으면 그것 · 없으면 섹션 T1
            er.isShell = true;
            er.shellThickness = t;
            er.stressTop = stressAt(tSide * t / 2.0, kxx, kyy, kxy, gx, gy);
            er.stressBottom = stressAt(-tSide * t / 2.0, kxx, kyy, kxy, gx, gy);
            er.stress = er.stressTop;
        } else {
            // 이 요소 자리의 중면 높이 함수 — 기둥이면 기둥 판 몫의 아래 · 위 면, 아니면 바깥 면 꿰기
            const size_t si = solIndex[elem.id];
            const int ci = colOf[si];
            bool single = false;
            std::function<double(const Vector3D&)> midAt;
            if (ci >= 0) {
                const SolidCol& c = cols[ci];
                midAt = [&, ci](const Vector3D& p) { const auto [a, b] = ipOf(p); return colMid(cols[ci], a, b); };
                const int k = static_cast<int>(std::find(c.el.begin(), c.el.end(), static_cast<int>(si)) - c.el.begin());
                single = (c.lo == c.hi && k == c.lo);
            } else {
                double th = 0.0;
                (void)looseMid(centroid, th);
                double elo = std::numeric_limits<double>::max(), ehi = -elo;
                for (int ni = 0; ni < 8; ++ni) {
                    if (elem.nodeIds[ni] <= 0) continue;
                    const double h = getNodePosition(elem.nodeIds[ni])[d];
                    elo = std::min(elo, h);
                    ehi = std::max(ehi, h);
                }
                single = th > 0.0 && (ehi - elo) >= 0.999 * th;
                midAt = [&](const Vector3D& p) { double t2 = 0.0; return looseMid(p, t2); };
            }
            const double z = centroid[deflAxis] - midAt(centroid);
            // Debug output for first element
            static bool firstTime = true;
            if (op.debug && op.useFiniteStrain && firstTime && elem.id == 1) {
                std::cout << "[DEBUG] Finite strain enabled\n";
                std::cout << "[DEBUG] Element 1: gradX=" << gx << ", gradY=" << gy << ", z=" << z << "\n";
                std::cout << "[DEBUG] Membrane strain: eps_mem=" << (0.5*gx*gx) << "\n";
                std::cout << "[DEBUG] Bending strain: eps_bend=" << (z*kxx*deflSign_) << "\n";
                firstTime = false;
            }
            er.isShell = false;
            er.stress = stressAt(z, kxx, kyy, kxy, gx, gy);
            int elform = 1;   // 그 요소 파트의 *SECTION_SOLID ELFORM(없으면 LS-DYNA 기본 1)
            if (auto it = baseMesh_.partSolidElform.find(elem.partId); it != baseMesh_.partSolidElform.end()) elform = it->second;
            const bool hex8 = (elem.type == ElementType::HEX8 || elem.type == ElementType::HEX20);
            // ELFORM 2 · −1 · −2 — 완전 적분(2 × 2 × 2 점) 정식이다(Vol_I *SECTION_SOLID · −1 · −2 는 찌그러진 요소용 S/R — 2026-12-04 ·
            //   사용자 결정 「ELFORM −1 · −2 도 ELFORM 2 처럼 적분점마다」)
            const bool fullInt8 = (elform == 2 || elform == -1 || elform == -2);
            if (single && fullInt8 && hex8) {
                // 적분점 8 개(±1/√3) — 차례는 Vol_I *INITIAL_STRESS_SOLID: ζ = −1/√3 에서 (ξ, η) = (−,−) (+,−) (+,+) (−,+), 다음 ζ = +1/√3.
                //   점의 위치는 형상함수 Σ N_a(ξ, η, ζ)·x_a(절점 1-8 의 자연 좌표도 같은 부호 차례)라 요소의 ζ 가 두께 방향이 아니어도 맞다.
                //   z 는 그 점 면내 자리의 중면에서 잰다(기울거나 휜 판). 대표 값(stress — 검증 한 줄이 본다)은 z 가 가장 큰 점
                static const int sg[8][3] = {{-1, -1, -1}, {1, -1, -1}, {1, 1, -1}, {-1, 1, -1},
                                             {-1, -1, 1},  {1, -1, 1},  {1, 1, 1},  {-1, 1, 1}};
                const double gp = 1.0 / std::sqrt(3.0);
                Vector3D xa[8];
                for (int a = 0; a < 8; ++a) xa[a] = getNodePosition(elem.nodeIds[a]);
                double zMax = -std::numeric_limits<double>::max();
                for (int k = 0; k < 8; ++k) {
                    Vector3D p(0, 0, 0);
                    for (int a = 0; a < 8; ++a) {
                        const double n = (1.0 + gp * sg[k][0] * sg[a][0]) * (1.0 + gp * sg[k][1] * sg[a][1]) *
                                         (1.0 + gp * sg[k][2] * sg[a][2]) / 8.0;
                        p = p + xa[a] * n;
                    }
                    const double zk = p[deflAxis] - midAt(p);
                    er.ipStress.push_back(stressAt(zk, kxx, kyy, kxy, gx, gy));
                    if (zk > zMax) { zMax = zk; er.stress = er.ipStress.back(); }
                }
                ++perIpCount;
            } else if (single) {
                ++singleCarded;
                singleElforms.insert(elform);
            }
            er.stressTop = er.stress;
            er.stressBottom = er.stress;
        }
        er.vonMisesStress = er.stress.vonMises();
        results.push_back(er);

        // 검증 · 내보내기(validateWarpageResults · exportStressDistribution)가 보는 값 — 셸은 T = +1 면
        if (elementStresses_.count(elem.id)) {
            elementStresses_[elem.id] = elementStresses_[elem.id] + er.stress;
        } else {
            elementStresses_[elem.id] = er.stress;
        }
    };
    for (const auto* e : solids) process(*e, false);
    for (const auto* e : shells) process(*e, true);

    if (thickCols + thinCols > 0) {
        ConsoleOutput().warning("warpage PID " + pidLabel + ": 두께가 판의 전형 두께(기둥 두께 중앙값 " + std::to_string(typicalT) +
                                ")와 크게 다른 기둥 " + std::to_string(thickCols + thinCols) + " 개(1.5 배 넘음 " + std::to_string(thickCols) +
                                " · 0.67 배 밑 " + std::to_string(thinCols) + " — 리브 · 보스 · 계단) — 그 기둥의 중면은 이웃 판 중면 ±T/2 안의 "
                                "요소로 잡았다(" + std::to_string(plateCols) + " 개 · 못 잡은 " +
                                std::to_string(thickCols + thinCols - plateCols) + " 개는 제 기둥 전체의 가운데)");
    }
    if (perIpCount > 0)
        std::cout << "[INFO] warpage PID " << pidLabel << ": 두께 방향 한 층뿐인 ELFORM 2 · −1 · −2 솔리드 요소 " << perIpCount
                  << " 개는 적분점 8 개마다 썼다(*INITIAL_STRESS_SOLID NINT 8 · 점마다 그 자리 중면에서 잰 z)\n";
    if (singleCarded > 0) {
        std::string efs;
        for (int ef : singleElforms) efs += (efs.empty() ? "" : "·") + std::to_string(ef);
        ConsoleOutput wc;
        wc.warning("warpage PID " + pidLabel + ": 두께 방향 한 층뿐인 솔리드 요소 " + std::to_string(singleCarded) +
                   " 개 — 요소 중심이 판의 중면이라 굽힘 초기응력이 0 이다(ELFORM " + efs + " — *INITIAL_STRESS_SOLID 를 "
                   "적분점 하나로 쓴다" + (singleElforms.count(3) ? std::string(" · ELFORM 3 은 적분점이 14 개라 8 점으로 쓰지 않는다") : std::string()) +
                   "). 두께 방향을 2 층 이상으로 나누거나 ELFORM 2 · −1 · −2(적분점 8 개마다 쓴다) · 셸로 주라");
    }
    return true;
}

double ModelAssembler::getUnitScale(const std::string& unit) const {
    static const std::map<std::string, double> scaleMap = {
        {"um", 1.0e-3},   // μm → mm
        {"mm", 1.0},      // mm → mm
        {"m",  1.0e3}     // m → mm
    };

    auto it = scaleMap.find(unit);
    if (it == scaleMap.end()) {
        std::cout << "[WARNING] Unknown unit '" << unit << "', using um\n";
        return 1.0e-3;
    }

    return it->second;
}

void ModelAssembler::parseAxes(const std::string& plane,
                                const std::string& deflAxis,
                                int& axis1, int& axis2, int& deflection) const
{
    // plane → axis1, axis2
    if (plane == "xy") {
        axis1 = 0; axis2 = 1;  // X, Y
    } else if (plane == "yz") {
        axis1 = 1; axis2 = 2;  // Y, Z
    } else if (plane == "zx") {
        axis1 = 2; axis2 = 0;  // Z, X
    } else {
        throw std::runtime_error("Invalid plane: " + plane);
    }

    // deflection_axis → deflection, sign
    deflSign_ = 1.0;
    if (deflAxis == "+z" || deflAxis == "z") {
        deflection = 2;
    } else if (deflAxis == "-z") {
        deflection = 2; deflSign_ = -1.0;
    } else if (deflAxis == "+x" || deflAxis == "x") {
        deflection = 0;
    } else if (deflAxis == "-x") {
        deflection = 0; deflSign_ = -1.0;
    } else if (deflAxis == "+y" || deflAxis == "y") {
        deflection = 1;
    } else if (deflAxis == "-y") {
        deflection = 1; deflSign_ = -1.0;
    } else {
        throw std::runtime_error("Invalid deflection_axis: " + deflAxis);
    }

    // Validate perpendicularity
    if (deflection == axis1 || deflection == axis2) {
        throw std::runtime_error("deflection_axis must be perpendicular to plane");
    }
}

void ModelAssembler::validateWarpageResults(const WarpageOperation& op, const WarpageGrid& grid) const {
    // Curvature range check
    auto [minK, maxK] = grid.getCurvatureRange();
    double avgK = grid.getAverageCurvature();

    std::cout << "[INFO] Warpage curvature range: [" << minK << ", " << maxK << "]\n";
    std::cout << "[INFO] Average curvature: " << avgK << "\n";

    if (std::abs(maxK) > 1e6) {
        std::cout << "[WARNING] Extremely high curvature detected (κ_max = " << maxK << ")\n";
        std::cout << "          This may indicate data issues or very sharp warpage.\n";
    }

    // Stress range check (prestress mode)
    if (op.mode == "prestress") {
        double maxStress = 0.0;
        for (const auto& [eid, stress] : elementStresses_) {
            double vonMises = stress.vonMises();
            maxStress = std::max(maxStress, vonMises);
        }

        std::cout << "[INFO] Max von Mises prestress: " << maxStress << " MPa\n";
    }

    // Displacement range check (deform mode)
    if (op.mode == "deform") {
        double maxDisp = 0.0;
        for (const auto& [nid, pos] : modifiedNodePositions_) {
            const Node* n = baseMesh_.getNode(nid);
            if (n) {
                Vector3D origPos = n->position;
                double disp = (pos - origPos).magnitude();
                maxDisp = std::max(maxDisp, disp);
            }
        }
        std::cout << "[INFO] Max node displacement: " << maxDisp << "\n";
    }
}

void ModelAssembler::exportStressDistribution(const std::string& filename) const {
    std::ofstream csv(filename);
    csv << "ElementID,Centroid_X,Centroid_Y,Centroid_Z,Sigma_XX,Sigma_YY,Sigma_ZZ,VonMises\n";

    for (const auto& [eid, stress] : elementStresses_) {
        auto it = baseMesh_.getElements().find(eid);
        if (it == baseMesh_.getElements().end()) continue;

        // Compute centroid
        Vector3D centroid(0, 0, 0);
        int nodeCount = 0;
        for (int ni = 0; ni < 8; ++ni) {
            int nid = it->second.nodeIds[ni];
            if (nid <= 0) continue;
            Vector3D pos = getNodePosition(nid);
            centroid = centroid + pos;
            nodeCount++;
        }
        if (nodeCount > 0) {
            centroid = centroid * (1.0 / nodeCount);
        }

        double vonMises = stress.vonMises();

        csv << eid << ","
            << centroid.x << "," << centroid.y << "," << centroid.z << ","
            << stress.xx << "," << stress.yy << "," << stress.zz << ","
            << vonMises << "\n";
    }

    std::cout << "[INFO] Exported stress distribution: " << filename << "\n";
}

Vector3D ModelAssembler::getNodePosition(int nid) const {
    // Check modifiedNodePositions_ first
    if (modifiedNodePositions_.count(nid)) {
        return modifiedNodePositions_.at(nid);
    }

    // Check addedNodes_
    for (const auto& an : addedNodes_) {
        if (an.id == nid) {
            return Vector3D(an.x, an.y, an.z);
        }
    }

    // Base mesh
    const Node* n = baseMesh_.getNode(nid);
    if (n) {
        return n->position;
    }

    return Vector3D(0, 0, 0);
}

// ========== OFFSET OPERATION ==========

bool ModelAssembler::applyOffset(const OffsetOperation& op, double E, double nu) {
    // 대상이 인클루드 안에만 있으면 멈춘다 — 주 덱만 고쳐 아무것도 안 바뀐 덱을 내지 않는다(`targetsReachable` · 2026-10-17)
    if (!targetsReachable({op.sourcePid}, "offset")) return false;
    std::cout << "[INFO] Applying offset operation on PID " << op.sourcePid << "\n";

    // 셸 층은 원본 면과 떨어진 별도 면이다 — 아래 6. 연결 모드 블록을 타지 않는다(2026-10-16 실측: 모드 다섯이 같은 산출).
    // czm 을 달라고 했는데 코히시브 없이 rc 0 을 내면 요청과 다른 덱이 조용히 나간다 → 거절(사용자 결정 「권장대로」).
    if (op.elementType == "shell" && op.connectionMode == "czm") {
        errorMessage_ = "offset: element_type: shell 에는 connection_mode: czm 을 적용할 수 없다 — 셸 층은 원본 면과 떨어진 "
                        "별도 면이라 코히시브를 만들 자리가 없다. solid · tshell 로 만들거나 연결 모드를 바꿔라";
        return false;
    }

    // 새 파트의 재질 — material_card(층마다 다르면 material_cards)가 없으면 거절한다(사용자 결정 11-08 (f)). 예전엔 새 MID 를 `*PART` 에 쓰고
    // 재질 카드는 쓰지 않아(카탈로그 「no material written — user adds manually or via matswap」) `*PART` 가 정의되지 않은 재질을 가리킨 덱이
    // rc 0 으로 나갔다 — generate box 에 offset 만 해도 `info --strict` 「재질 n 이 정의되지 않았습니다」. 원 파트의 재질을 지어내 쓰지 않는다
    // (어떤 재질이 맞는지는 사용자가 안다 — 같은 재질이면 그 카드를 MID 칸만 @MID@ 로 적는다). 다층(material_cards)은 층마다 이 문을 지난다
    if (op.materialCards.empty() && deckscan::trim(op.materialCard).empty()) {
        errorMessage_ = "offset: material_card(층마다 다르면 material_cards)가 없다 — 새 파트의 *PART 가 정의되지 않은 MID 를 가리키게 된다. "
                        "새 층의 *MAT 카드를 material_card 로 주라(원 파트와 같은 재질이면 그 카드를 MID 칸만 @MID@ 로 바꿔 적는다)";
        return false;
    }

    // Check for dual offset mode
    bool isDualOffset = (op.prestressMode == "dual_offset");
    if (isDualOffset) {
        bool so = false;
        if (!offsetSecondOrderSource(op.sourcePid, so)) return false;
        offsetEdgeMid_.clear();
        if (so) {
            errorMessage_ = "offset: 원천 PID " + std::to_string(op.sourcePid) + " 이 2차 솔리드(20 절점)다 — prestress_mode: dual_offset 은 2차 층을 "
                            "짓지 않는다 — 출력 파일을 쓰지 않았습니다";
            return false;
        }
        return applyDualOffsetPrestress(op, E, nu);
    }

    // Check for multi-material mode
    bool isMultiMaterial = !op.materialCards.empty();
    if (isMultiMaterial) {
        std::cout << "[INFO] Multi-material mode: " << op.materialCards.size() << " layers\n";
        return applyMultiMaterialOffset(op, E, nu);
    }

    // Normal offset mode
    // 1. Validation - check if any elements exist with this PID
    bool foundPid = false;
    for (const auto& pair : baseMesh_.getElements()) {
        if (pair.second.partId == op.sourcePid) {
            foundPid = true;
            break;
        }
    }
    if (!foundPid) {
        // Also check addedElements_
        for (const auto& elem : addedElements_) {
            if (elem.pid == op.sourcePid) {
                foundPid = true;
                break;
            }
        }
    }
    if (!foundPid) {
        errorMessage_ = "Source PID " + std::to_string(op.sourcePid) + " not found";
        return false;
    }

    // 2. Auto-assign IDs (placeholder - will implement getNextPartId later)
    int actualPid = (op.newPid > 0) ? op.newPid : (bumpId(maxPartId_, "파트 번호"));
    int actualSecid = (op.newSecid > 0) ? op.newSecid : (bumpId(maxSectionId_, "섹션 번호"));
    int actualMid = (op.newMid > 0) ? op.newMid : (bumpId(maxMaterialId_, "재질 번호"));
    // 명시 ID 도 카운터에 올린다 — 안 올리면 다층 offset 의 둘째 층·뒤 op 의 자동 번호가 모델 최대+1 부터 다시
    // 매겨져(new_pid 10 다음 층이 PID 2) 층이 많거나 명시값이 작으면 이 ID 와 겹친다
    maxPartId_ = std::max(maxPartId_, actualPid);
    maxSectionId_ = std::max(maxSectionId_, actualSecid);
    maxMaterialId_ = std::max(maxMaterialId_, actualMid);

    std::cout << "[INFO] New IDs: PID=" << actualPid
              << ", SECID=" << actualSecid
              << ", MID=" << actualMid << "\n";

    // 3. Extract source surface
    // ★다층(material_cards)의 둘째 층부터는 앞 층이 만든 윗면에서 돌출한다(2026-12-04 · 리뷰 9) — 예전엔 앞 층 솔리드의 바깥면을 다시 뽑아
    //   물려받은 방향과 45° 안인 면만 골라, 휜 셸 위 둘째 층이 첫 층의 일부만 덮었다(반원 판 12 면 위에 8 면). num_layers 처럼 첫 층 윗면
    //   전부를 원천으로 쓴다 — 영역(region) 거르기 · 45° 면 고르기는 첫 층에서 이미 했다
    std::vector<ShellElement> sourceSurface;
    const bool fromLayerTop = inheritOffsetDir_ && !offsetTopSurface_.empty();
    lastSourceNormals_.clear();   // 국소 법선으로 돌출하면 offsetNodeNormals 가 채운다(다음 층이 물려받는다)
    if (fromLayerTop) {
        sourceSurface = offsetTopSurface_;
        std::cout << "[INFO] 다층 — 앞 층이 만든 윗면 " << sourceSurface.size() << " 개에서 돌출한다\n";
    } else {
        extractSourceSurface(op.sourcePid, sourceSurface);
    }

    if (sourceSurface.empty()) {
        errorMessage_ = "No surface elements found in source PID "
                       + std::to_string(op.sourcePid);
        return false;
    }

    std::cout << "[INFO] Extracted " << sourceSurface.size()
              << " surface elements\n";

    // ★2차 원천(2026-12-04 · 사용자 결정 「중간절점까지 잇는다」) — 원천이 20 절점 육면체면 돋는 층도 20 절점으로 짓고 붙는 면의 중간절점을
    //   나눠 쓴다(tied). 예전엔 코너만 써 8 절점 층이 원천 면의 중간절점과 떨어진 덱을 rc 0 으로 냈다. 다층의 둘째 층부터는 앞 층의 차수
    bool secondOrder = false;
    if (fromLayerTop) secondOrder = offsetSecondOrder_;
    else {
        offsetEdgeMid_.clear();
        offsetSecondOrder_ = false;
        if (!offsetSecondOrderSource(op.sourcePid, secondOrder)) return false;
        offsetSecondOrder_ = secondOrder;
    }
    if (secondOrder) {
        std::string why;
        if (op.elementType != "solid")
            why = "element_type: " + op.elementType + " 은 원천 면의 중간절점을 나눠 쓸 수 없다(8 절점 두께 셸 · 4 절점 셸) — solid 로 돋운다";
        else if (op.connectionMode != "tied")
            why = "connection_mode: " + op.connectionMode + " 는 2차 원천을 다루지 않는다(접착 요소는 8 절점 · 떼는 접촉은 중간절점을 나누지 "
                  "않는다) — tied 로 돋운다";
        else if (op.offsetDirection == "both")
            why = "offset_direction: both 는 원천 면 절점을 옮겨 짓는 모드라 원천 면의 중간절점을 나눠 쓸 수 없다";
        if (!why.empty()) {
            errorMessage_ = "offset: 원천 PID " + std::to_string(op.sourcePid) + " 이 2차 솔리드(20 절점)다 — " + why + " — 출력 파일을 쓰지 않았습니다";
            return false;
        }
    }

    // 3.5 Apply region filtering
    if (!fromLayerTop) filterSurfaceByRegion(sourceSurface, op.region);

    if (sourceSurface.empty()) {
        errorMessage_ = "No surface elements remain after region filtering";
        return false;
    }

    // 4. Parse offset direction
    // "both" mode: shell becomes mid-plane, extrude ±thickness/2
    bool isBothMode = (op.offsetDirection == "both");
    if (isBothMode) {
        std::cout << "[INFO] Both-side offset: shell as mid-plane, thickness="
                  << op.thickness << " mm (±" << op.thickness / 2.0 << ")\n";
    }

    // For "both" mode, treat as +normal internally
    std::string effectiveDirection = isBothMode ? "+normal" : op.offsetDirection;
    const bool normalDirection = (effectiveDirection == "+normal" || effectiveDirection == "normal" ||
                                  effectiveDirection == "-normal");
    // Check if using local normals
    bool usingLocalNormals = (op.useLocalNormals || isBothMode) && normalDirection;
    Vector3D offsetDir = parseOffsetDirection(effectiveDirection, sourceSurface);
    // ★다층(material_cards)의 둘째 층부터는 첫 층이 정한 방향을 물려받는다(2026-12-03) — 원천이 앞 층 솔리드(닫힌 몸)라 ±normal 의
    //   평균 법선이 0 에 가까워 예전엔 (0, 0, 1)로 떨어졌다(yz 면 셸 판 +normal 이면 첫 층은 +x · 둘째 층은 +z 옆면으로)
    const bool inherited = inheritOffsetDir_ && normalDirection && !usingLocalNormals;
    if (inherited) offsetDir = lastOffsetDir_;
    std::cout << "[INFO] Offset direction: ("
              << offsetDir.x << ", " << offsetDir.y << ", " << offsetDir.z << ")"
              << (inherited ? " — 첫 층의 방향을 물려받는다" : "") << "\n";
    lastOffsetDir_ = offsetDir;

    if (usingLocalNormals) {
        std::cout << "[INFO] Using local normals (per-node averaged)\n";
    }
    // ★솔리드 원천은 방향에 맞는 면만 돌출한다(2026-12-03 D13 사용자 결정) — 한 방향으로 돌출할 때 바깥면을 다 밀면 옆면 · 아랫면이
    //   뒤집히거나 납작한 요소가 됐다(2×2×2 상자 +z → 음의 야코비안 16 · rc 0). 면마다 제 방향(국소 법선)으로 미는 길은 그대로다.
    //   ±normal(국소 법선 없이)이 닫힌 솔리드의 평균 법선이면 거절한다(같은 날 사용자 결정 「rc 1 로 거절」 — selectSolidFacesAlong)
    if (!usingLocalNormals && !fromLayerTop &&
        !selectSolidFacesAlong(op.sourcePid, sourceSurface, offsetDir, normalDirection && !inherited)) return false;

    // "both" mode: shift source surface nodes by -thickness/2 along normal
    if (isBothMode) {
        double halfThickness = op.thickness / 2.0;
        std::map<int, Vector3D> perNodeNormals = computePerNodeNormals(sourceSurface);
        std::map<int, int> shiftedNodeMap;  // origNid -> newNid

        for (const auto& shell : sourceSurface) {
            for (int i = 0; i < 4; ++i) {
                int origNid = shell.nodeIds[i];
                if (origNid <= 0 || shiftedNodeMap.count(origNid)) continue;

                int newNid = bumpId(maxNodeId_, "절점 번호");
                Vector3D origPos = getNodePosition(origNid);
                Vector3D normal = perNodeNormals.count(origNid)
                    ? perNodeNormals[origNid] : offsetDir;
                Vector3D shiftedPos = origPos - normal * halfThickness;

                AddedNode an;
                an.id = newNid;
                an.x = shiftedPos.x;
                an.y = shiftedPos.y;
                an.z = shiftedPos.z;
                addedNodes_.push_back(an);
                shiftedNodeMap[origNid] = newNid;
            }
        }

        // Replace surface node IDs with shifted nodes
        for (auto& shell : sourceSurface) {
            for (int i = 0; i < 4; ++i) {
                if (shell.nodeIds[i] > 0 && shiftedNodeMap.count(shell.nodeIds[i])) {
                    shell.nodeIds[i] = shiftedNodeMap[shell.nodeIds[i]];
                }
            }
        }
        std::cout << "[INFO] Shifted " << shiftedNodeMap.size()
                  << " nodes by -" << halfThickness << " mm (bottom face)\n";
    }

    // 5. Create offset geometry based on element type
    std::vector<AddedElement> offsetElements;

    if (op.elementType == "solid") {
        size_t startCount = addedElements_.size();

        // Check if using variable thickness
        bool usingVariableThickness = !op.thicknessFormula.empty();

        if (usingVariableThickness) {
            // Compute per-node thickness from formula
            std::map<int, double> perNodeThickness =
                computePerNodeThickness(sourceSurface, op.thicknessFormula, op.thickness);

            std::cout << "[INFO] Using variable thickness formula\n";

            // Use variable thickness extrusion (with global or local normals)
            if (usingLocalNormals) {
                // Compute per-node normals — 다층 둘째 층부터는 첫 층 절점의 법선을 물려받는다(num_layers 와 같은 자리 · 리뷰 9)
                std::map<int, Vector3D> perNodeNormals = offsetNodeNormals(sourceSurface, fromLayerTop);

                // Apply sign for -normal direction
                if (effectiveDirection == "-normal") {
                    for (auto& pair : perNodeNormals) {
                        pair.second = pair.second * -1.0;
                    }
                }

                std::cout << "[INFO] Using local normals + variable thickness (combined)\n";

                // Use COMBINED overload: both per-node directions AND per-node thickness
                extrudeToSolid(sourceSurface, perNodeNormals, perNodeThickness,
                              op.numLayers, actualPid, actualSecid);
            } else {
                // Variable thickness with global direction
                extrudeToSolid(sourceSurface, offsetDir, perNodeThickness,
                              op.numLayers, actualPid, actualSecid);
            }

        } else if (usingLocalNormals) {
            // Compute per-node normals — 다층 둘째 층부터는 첫 층 절점의 법선을 물려받는다(num_layers 와 같은 자리 · 리뷰 9)
            std::map<int, Vector3D> perNodeNormals = offsetNodeNormals(sourceSurface, fromLayerTop);

            // Apply sign for -normal direction
            if (effectiveDirection == "-normal") {
                for (auto& pair : perNodeNormals) {
                    pair.second = pair.second * -1.0;
                }
            }

            // Use local normal extrusion
            extrudeToSolid(sourceSurface, perNodeNormals, op.thickness,
                          op.numLayers, actualPid, actualSecid);
        } else {
            // Use global direction extrusion
            extrudeToSolid(sourceSurface, offsetDir, op.thickness,
                          op.numLayers, actualPid, actualSecid);
        }

        // Collect newly created elements for connection mode processing
        for (size_t i = startCount; i < addedElements_.size(); ++i) {
            offsetElements.push_back(addedElements_[i]);
        }
        if (secondOrder) {
            // 원천 면의 모서리마다 중간절점이 있어야 한다(원천이 20 절점 육면체라도 그 면이 1차 이웃과 나눈 면이면 없다)
            for (const auto& sh : sourceSurface)
                for (int k = 0; k < 4; ++k) {
                    const int a = sh.nodeIds[static_cast<size_t>(k)], b = sh.nodeIds[static_cast<size_t>((k + 1) % 4)];
                    if (a > 0 && b > 0 && a != b && !offsetEdgeMid_.count({std::min(a, b), std::max(a, b)})) {
                        errorMessage_ = "offset: 원천 면의 모서리 " + std::to_string(a) + "-" + std::to_string(b) + " 에 중간절점이 없다 — 2차 층을 "
                                        "붙일 수 없다 — 출력 파일을 쓰지 않았습니다";
                        return false;
                    }
                }
            offsetMakeSecondOrder(offsetElements, sourceSurface);
            std::cout << "[INFO] 2차 원천 — 돋는 층 " << offsetElements.size() << " 개를 20 절점 육면체(ELFORM 23)로 · 붙는 면의 중간절점을 "
                         "나눠 쓴다\n";
        }
        rememberOffsetTop(sourceSurface, offsetElements);

    } else if (op.elementType == "tshell") {
        double thickness = (op.shellThickness > 0) ? op.shellThickness : op.thickness;
        const size_t startCount = addedElements_.size();
        extrudeToTShell(sourceSurface, offsetDir, thickness,
                       op.numLayers, actualPid, actualSecid);
        // 연결 모드가 솔리드와 같은 뜻이 되도록 같은 목록을 넘긴다(아래 6.) — 0층이 원본 면 절점이다
        for (size_t i = startCount; i < addedElements_.size(); ++i) offsetElements.push_back(addedElements_[i]);
        rememberOffsetTop(sourceSurface, offsetElements);
        std::cout << "[INFO] TSHELL extrusion completed\n";

    } else if (op.elementType == "shell") {
        double thickness = (op.shellThickness > 0) ? op.shellThickness : op.thickness;
        double offset = (op.shellOffset >= 0) ? op.shellOffset : (thickness / 2.0);
        const size_t shellStart = addedShellElements_.size();
        createOffsetShell(sourceSurface, offsetDir, offset,
                         actualPid, actualSecid, thickness);
        std::cout << "[INFO] Shell offset completed\n";
        // 셸 층은 원본 면과 떨어진 별도 면이다 — 절점을 공유할 수 없으니 tied(기본)는 **묶음 접촉**으로 묶는다(2026-10-17 ·
        // 사용자 「다 만들고 배포해서 테스트할거야」). 꼴은 restack 의 셸 계면과 같다 — slave = 새 셸 층 세그먼트,
        // master = 원본 면 세그먼트, *CONTACT_TIED_SURFACE_TO_SURFACE_OFFSET(sstyp = mstyp = 0). 솔버 확인은 사용자 시험이다.
        // `both` 는 원본 면 절점을 옮긴 뒤 짓는 모드라 master 가 원본에 붙어 있지 않다 — 묶지 않고 말한다.
        if (op.connectionMode == "tied" && !isBothMode) {
            auto seg = [](const auto& n) {   // ShellElement(4칸) · AddedShellElement(8칸) 둘 다 앞 넷을 쓴다
                return std::array<int, 4>{n[0], n[1], n[2], n[3] > 0 ? n[3] : n[2]};   // 삼각형은 n4 = n3
            };
            const int ssid = bumpId(maxSetId_, "세트 번호");
            const int msid = bumpId(maxSetId_, "세트 번호");
            auto setBlock = [](int sid, const std::vector<std::array<int, 4>>& segs) {
                std::ostringstream ss;
                ss << "*SET_SEGMENT\n$#     sid\n" << std::setw(10) << sid << "\n";
                ss << "$#      n1        n2        n3        n4\n";
                for (const auto& g : segs)
                    ss << std::setw(10) << g[0] << std::setw(10) << g[1] << std::setw(10) << g[2] << std::setw(10) << g[3] << "\n";
                return ss.str();
            };
            std::vector<std::array<int, 4>> slave, master;
            for (size_t i = shellStart; i < addedShellElements_.size(); ++i) slave.push_back(seg(addedShellElements_[i].nodeIds));
            for (const auto& s : sourceSurface) master.push_back(seg(s.nodeIds));
            addedKeywordBlocks_.push_back(setBlock(ssid, slave));
            addedKeywordBlocks_.push_back(setBlock(msid, master));
            std::ostringstream ct;
            ct << "*CONTACT_TIED_SURFACE_TO_SURFACE_OFFSET\n";
            ct << "$#     ssid      msid     sstyp     mstyp    sboxid    mboxid       spr       mpr\n";
            ct << std::setw(10) << ssid << std::setw(10) << msid
               << "         0         0         0         0         1         1\n";
            ct << "$#       fs        fd        dc        vc       vdc    penchk        bt        dt\n";
            ct << "       0.0       0.0       0.0       0.0       0.0         0       0.0   1.0E+20\n";
            ct << "$#     sfsa      sfsb      sast      sbst     sfsat     sfsbt       fsf       vsf\n";
            ct << "       1.0       1.0       0.0       0.0       1.0       1.0       1.0       1.0\n";
            addedKeywordBlocks_.push_back(ct.str());
            std::cout << "[INFO] 셸 층을 원본 면에 묶었다 — *CONTACT_TIED_SURFACE_TO_SURFACE_OFFSET (slave SET_SEGMENT " << ssid
                      << " · 세그먼트 " << slave.size() << " / master SET_SEGMENT " << msid << " · 세그먼트 " << master.size() << ")\n";
        } else if (op.connectionMode == "tied") {
            std::cout << "[WARNING] offset: offset_direction: both 의 셸 층은 묶지 않는다 — 원본 면 절점을 옮긴 뒤 짓는 모드라 "
                         "붙일 면이 없다. 묶으려면 tied 접촉 카드를 따로 더하라\n";
        }

    } else {
        errorMessage_ = "Unknown element_type: " + op.elementType;
        return false;
    }

    // 6. Apply connection mode — 솔리드와 TSHELL(2026-10-16 · 사용자 결정 「솔리드와 같은 뜻」). 예전에는 TSHELL 이
    //    이 블록을 건너뛰어, 기본값 tied 로 만든 층이 원본 면 위의 **겹친 새 절점**에 떠 있었다(덱은 합법 · 물리는
    //    떨어져 있다). 지금 TSHELL 0층은 원본 면 절점이고(tied = 공유), czm·contact 는 솔리드처럼 그 절점을 복제해 뗀다.
    if (op.elementType == "solid" || op.elementType == "tshell") {
        if (op.connectionMode == "tied") {
            applyConnectionTied(sourceSurface, offsetElements);

        } else if (op.connectionMode == "czm") {
            // Need to update addedElements_ with modified connectivity
            size_t startIdx = addedElements_.size() - offsetElements.size();
            for (size_t i = 0; i < offsetElements.size(); ++i) {
                addedElements_[startIdx + i] = offsetElements[i];
            }
            applyConnectionCZM(sourceSurface, offsetElements, op);

            // Update again after CZM modifications
            for (size_t i = 0; i < offsetElements.size(); ++i) {
                addedElements_[startIdx + i] = offsetElements[i];
            }

        } else if (op.connectionMode == "contact") {
            // Need to update addedElements_ with modified connectivity
            size_t startIdx = addedElements_.size() - offsetElements.size();
            for (size_t i = 0; i < offsetElements.size(); ++i) {
                addedElements_[startIdx + i] = offsetElements[i];
            }
            applyConnectionContact(sourceSurface, offsetElements, op.sourcePid, actualPid);

            // Update again after contact modifications
            for (size_t i = 0; i < offsetElements.size(); ++i) {
                addedElements_[startIdx + i] = offsetElements[i];
            }
        }
    }

    // 7. Create PART keyword
    createPartKeyword(actualPid, actualSecid, actualMid, op.partTitle);

    // 8. Create SECTION keyword
    if (op.elementType == "solid") {
        createSectionSolid(actualSecid, secondOrder ? 23 : 1);   // 2차 층은 ELFORM 23(20 절점 육면체)
    } else if (op.elementType == "tshell") {
        createSectionTShell(actualSecid, 1);   // ELFORM 1 — 매뉴얼 기본값(restack 의 TSHELL 층과 같다)
    } else if (op.elementType == "shell") {
        double thickness = (op.shellThickness > 0) ? op.shellThickness : op.thickness;
        createSectionShell(actualSecid, thickness);
    }

    // 9. Insert material card
    if (!op.materialCard.empty()) {
        insertMaterialCard(op.materialCard, actualMid);
    }

    // Element quality check
    if (!addedElements_.empty()) {
        std::cout << "[INFO] Checking element quality...\n";
        ElementQualityChecker qualityChecker;
        ElementQualityChecker::QualitySummary summary;
        summary.totalElements = static_cast<int>(addedElements_.size());

        for (const auto& elem : addedElements_) {
            // Get node positions
            std::array<Vector3D, 8> nodePositions;
            for (int i = 0; i < 8; ++i) {
                int nid = elem.nodeIds[i];
                bool found = false;

                // Check added nodes (vector)
                for (const auto& node : addedNodes_) {
                    if (node.id == nid) {
                        nodePositions[i] = Vector3D(node.x, node.y, node.z);
                        found = true;
                        break;
                    }
                }

                // Check base mesh if not found
                if (!found) {
                    auto baseNode = baseMesh_.nodes.find(nid);
                    if (baseNode != baseMesh_.nodes.end()) {
                        nodePositions[i] = baseNode->second.position;
                    }
                }
            }

            auto metrics = qualityChecker.checkHex8(nodePositions);

            if (metrics.aspectRatio > ElementQualityChecker::ASPECT_RATIO_ERROR) {
                summary.veryPoorAspectRatio++;
            } else if (metrics.aspectRatio > ElementQualityChecker::ASPECT_RATIO_WARN) {
                summary.poorAspectRatio++;
            }

            if (metrics.minJacobian <= ElementQualityChecker::MIN_JACOBIAN_ERROR) {
                summary.negativeJacobian++;
            } else if (metrics.minJacobian < ElementQualityChecker::MIN_JACOBIAN_WARN) {
                summary.poorJacobian++;
            }

            if (metrics.maxWarping > ElementQualityChecker::MAX_WARPING_ERROR) {
                summary.severeWarping++;
            } else if (metrics.maxWarping > ElementQualityChecker::MAX_WARPING_WARN) {
                summary.poorWarping++;
            }

            summary.maxAspectRatio = std::max(summary.maxAspectRatio, metrics.aspectRatio);
            summary.minJacobian = std::min(summary.minJacobian, metrics.minJacobian);
            summary.maxWarping = std::max(summary.maxWarping, metrics.maxWarping);
        }

        // Report quality issues
        if (summary.negativeJacobian > 0) {
            std::cout << "[ERROR] " << summary.negativeJacobian << " elements with negative/zero Jacobian!\n";
            std::cout << "        Minimum Jacobian: " << summary.minJacobian << "\n";
        }

        if (summary.veryPoorAspectRatio > 0) {
            std::cout << "[WARNING] " << summary.veryPoorAspectRatio << " elements with aspect ratio > "
                      << ElementQualityChecker::ASPECT_RATIO_ERROR << "\n";
        } else if (summary.poorAspectRatio > 0) {
            std::cout << "[WARNING] " << summary.poorAspectRatio << " elements with aspect ratio > "
                      << ElementQualityChecker::ASPECT_RATIO_WARN << "\n";
        }
        if (summary.maxAspectRatio > 1.0) {
            std::cout << "          Max aspect ratio: " << std::fixed << std::setprecision(2)
                      << summary.maxAspectRatio << "\n";
        }

        if (summary.severeWarping > 0) {
            std::cout << "[WARNING] " << summary.severeWarping << " elements with warping > "
                      << ElementQualityChecker::MAX_WARPING_ERROR << "°\n";
        } else if (summary.poorWarping > 0) {
            std::cout << "[WARNING] " << summary.poorWarping << " elements with warping > "
                      << ElementQualityChecker::MAX_WARPING_WARN << "°\n";
        }
        if (summary.maxWarping > 0.1) {
            std::cout << "          Max warping: " << std::fixed << std::setprecision(1)
                      << summary.maxWarping << "°\n";
        }

        if (summary.negativeJacobian == 0 && summary.poorJacobian == 0) {
            std::cout << "[OK] All elements have acceptable Jacobian (min: "
                      << std::fixed << std::setprecision(3) << summary.minJacobian << ")\n";
        }

        // Self-intersection check (only for +normal/-normal/both directions with concave surfaces)
        if (effectiveDirection == "+normal" || effectiveDirection == "-normal") {
            std::cout << "[INFO] Checking for self-intersections...\n";
            IntersectionDetector intersectionDetector;

            // Collect element geometries
            std::vector<std::array<Vector3D, 8>> elementGeometries;
            elementGeometries.reserve(addedElements_.size());

            for (const auto& elem : addedElements_) {
                std::array<Vector3D, 8> nodePositions;
                for (int i = 0; i < 8; ++i) {
                    int nid = elem.nodeIds[i];
                    bool found = false;

                    for (const auto& node : addedNodes_) {
                        if (node.id == nid) {
                            nodePositions[i] = Vector3D(node.x, node.y, node.z);
                            found = true;
                            break;
                        }
                    }

                    if (!found) {
                        auto baseNode = baseMesh_.nodes.find(nid);
                        if (baseNode != baseMesh_.nodes.end()) {
                            nodePositions[i] = baseNode->second.position;
                        }
                    }
                }
                elementGeometries.push_back(nodePositions);
            }

            // Quick check using bounding boxes
            int potentialIntersections = intersectionDetector.countPotentialIntersections(
                elementGeometries, op.thickness * 0.01);

            if (potentialIntersections > 0) {
                std::cout << "[WARNING] Potential self-intersections detected: "
                          << potentialIntersections << " overlapping element pairs\n";
                std::cout << "          This may occur with concave surfaces and +normal offset\n";
                std::cout << "          Suggestions:\n";
                std::cout << "            - Use fixed direction (±x/±y/±z) instead of ±normal\n";
                std::cout << "            - Reduce offset distance (current: "
                          << std::fixed << std::setprecision(2) << op.thickness << " mm)\n";
                std::cout << "            - Use region selection to exclude concave areas\n";
            } else {
                std::cout << "[OK] No self-intersections detected\n";
            }
        }
    }

    std::cout << "[INFO] Offset operation completed\n";
    return true;
}

// ========== PHASE 5: SURFACE EXTRACTION ==========

// 국소 법선 돌출의 절점 법선 — 다층 둘째 층부터(fromLayerTop)는 앞 층이 그 절점(윗면)에 넘긴 법선, 아니면 면에서 잰다.
// -normal 의 부호는 부르는 쪽이 뒤집는다(여기 담는 것은 늘 면 감김 쪽 법선) — 다음 층에 넘기려 lastSourceNormals_ 에 둔다
std::map<int, Vector3D> ModelAssembler::offsetNodeNormals(const std::vector<ShellElement>& surface, bool fromLayerTop) {
    std::map<int, Vector3D> n = computePerNodeNormals(surface);
    if (fromLayerTop)
        for (auto& [nid, v] : n)
            if (auto it = offsetTopNormals_.find(nid); it != offsetTopNormals_.end()) v = it->second;
    lastSourceNormals_ = n;
    return n;
}

// 이번 돌출의 윗면을 offsetTopSurface_ 에 — 새 요소의 세로 모서리(절점 i ↔ i+4 · uprightHex 가 위아래를 바꿔도 짝은 그대로)를 따라
// 원천 면 절점에서 가장 먼 끝(맨 위 층) 절점으로 옮긴다. 원천 면 차례 · 감김을 그대로 두어 ±normal · 국소 법선의 뜻이 앞 층과 같다.
// 연결 모드(6.)가 바닥 절점을 바꾸기 전에 부른다 — 바닥이 원천 면 절점이다
void ModelAssembler::rememberOffsetTop(const std::vector<ShellElement>& source, const std::vector<AddedElement>& made) {
    std::multimap<int, int> link;   // 세로 모서리(양쪽)
    for (const auto& e : made)
        for (int i = 0; i < 4; ++i)
            if (e.nodeIds[i] > 0 && e.nodeIds[i + 4] > 0 && e.nodeIds[i] != e.nodeIds[i + 4]) {
                link.emplace(e.nodeIds[i], e.nodeIds[i + 4]);
                link.emplace(e.nodeIds[i + 4], e.nodeIds[i]);
            }
    std::map<int, int> top;
    auto topOf = [&](int s) {
        auto it = top.find(s);
        if (it != top.end()) return it->second;
        int prev = 0, cur = s;
        for (size_t guard = 0; guard < made.size() + 2; ++guard) {
            int next = 0;
            for (auto r = link.equal_range(cur); r.first != r.second; ++r.first)
                if (r.first->second != prev) { next = r.first->second; break; }
            if (next == 0) break;
            prev = cur;
            cur = next;
        }
        top[s] = cur;
        return cur;
    };
    offsetTopSurface_.clear();
    offsetTopNormals_.clear();
    for (const auto& [nid, v] : lastSourceNormals_) offsetTopNormals_[topOf(nid)] = v;   // 국소 법선이면 윗면 절점이 그 법선을 잇는다
    for (const auto& sh : source) {
        ShellElement t = sh;
        bool ok = true;
        for (int i = 0; i < 4; ++i) {
            if (sh.nodeIds[i] <= 0) continue;
            t.nodeIds[i] = topOf(sh.nodeIds[i]);
            ok = ok && t.nodeIds[i] != sh.nodeIds[i];
        }
        if (ok) offsetTopSurface_.push_back(t);
    }
}

// ★2차 offset 원천 판정(2026-12-04 · 사용자 결정 「중간절점까지 잇는다」) — 원천 파트의 솔리드가 2차면(덱 차례 전체 절점이 있다) 20 절점
//   육면체(N9-N20 = topo::edgesOf 차례 모서리의 가운데 — convert hex20 · disconnect 와 같다)만 받고 모서리 → 중간절점을 offsetEdgeMid_ 에.
//   1차와 섞였거나 20 절점 육면체가 아닌 2차(10 절점 사면체 · 27 절점 …)면 errorMessage_ 와 false
bool ModelAssembler::offsetSecondOrderSource(int sourcePid, bool& secondOrder) {
    secondOrder = false;
    size_t q = 0, lin = 0;
    int other = 0, firstLin = 0;
    std::map<std::pair<int, int>, int> mids;
    const auto& E = topo::edgesOf(ElementType::HEX8);
    for (const auto& [eid, el] : baseMesh_.elements) {
        if (el.partId != sourcePid || removedElementIds_.count(eid) || el.type == ElementType::QUAD4 || baseMesh_.thickShellIds.count(eid)) continue;
        const auto* all = baseMesh_.allNodesOf(eid);
        if (!all) { ++lin; if (!firstLin) firstLin = eid; continue; }
        if (all->size() != 20 || el.type == ElementType::TET10 || el.type == ElementType::PENTA6) { if (!other) other = eid; continue; }
        ++q;
        for (size_t k = 0; k < E.size(); ++k) {
            const int a = (*all)[static_cast<size_t>(E[k].first)], b = (*all)[static_cast<size_t>(E[k].second)];
            mids[{std::min(a, b), std::max(a, b)}] = (*all)[8 + k];
        }
    }
    if (q == 0 && other == 0) return true;
    if (other) {
        errorMessage_ = "offset: 원천 PID " + std::to_string(sourcePid) + " 의 2차 솔리드 " + std::to_string(other) + " 은 20 절점 육면체가 아니다 — "
                        "2차 층을 짓는 것은 20 절점 육면체 원천뿐이다(10 절점 사면체 · 27 절점 … 은 짓지 않는다) — 출력 파일을 쓰지 않았습니다";
        return false;
    }
    if (lin) {
        errorMessage_ = "offset: 원천 PID " + std::to_string(sourcePid) + " 에 2차 솔리드 " + std::to_string(q) + " 개와 1차 솔리드 " + std::to_string(lin) +
                        " 개(첫 EID " + std::to_string(firstLin) + ")가 섞였다 — 돋는 층의 차수를 정할 수 없다 — 출력 파일을 쓰지 않았습니다";
        return false;
    }
    offsetEdgeMid_ = std::move(mids);
    secondOrder = true;
    return true;
}

// 지은 HEX8 층을 20 절점으로 — 모서리마다 중간절점: 원천(또는 앞 층)의 모서리면 그 절점을 나눠 쓰고(붙는 면), 아니면 새 절점을 하나 지어
// 모서리 짝으로 나눠 쓴다(이웃 요소 · 위아래 층). 새 절점 자리 — 세로 모서리(같은 원천 코너)는 두 끝의 가운데, 원천 모서리를 옮긴 모서리는
// 원천 중간절점 + 두 끝 옮김의 평균(휜 원천 면의 곡률을 따른다), 그 밖은 가운데
void ModelAssembler::offsetMakeSecondOrder(const std::vector<AddedElement>& made, const std::vector<ShellElement>& source) {
    std::unordered_map<int, Vector3D> addedPos;
    for (const auto& an : addedNodes_) addedPos[an.id] = Vector3D(an.x, an.y, an.z);
    auto pos = [&](int nid) {
        if (auto it = addedPos.find(nid); it != addedPos.end()) return it->second;
        if (auto m = modifiedNodePositions_.find(nid); m != modifiedNodePositions_.end()) return m->second;
        const Node* nd = baseMesh_.getNode(nid);
        return nd ? nd->position : Vector3D();
    };
    // 세로 모서리(i, i+4)로 이어진 지은 절점 → 그 원천 코너
    std::unordered_map<int, std::vector<int>> link;
    for (const auto& e : made)
        for (int i = 0; i < 4; ++i) {
            const int a = e.nodeIds[i], b = e.nodeIds[i + 4];
            if (a > 0 && b > 0 && a != b) { link[a].push_back(b); link[b].push_back(a); }
        }
    std::unordered_map<int, int> srcOf;
    std::vector<int> queue;
    for (const auto& sh : source)
        for (int n : sh.nodeIds)
            if (n > 0 && srcOf.emplace(n, n).second) queue.push_back(n);
    for (size_t h = 0; h < queue.size(); ++h)
        for (int m : link[queue[h]])
            if (srcOf.emplace(m, srcOf[queue[h]]).second) queue.push_back(m);
    const auto& E = topo::edgesOf(ElementType::HEX8);
    for (const auto& e : made) {
        std::vector<int> all(20, 0);
        for (int k = 0; k < 8; ++k) all[static_cast<size_t>(k)] = e.nodeIds[static_cast<size_t>(k)];
        for (size_t k = 0; k < E.size(); ++k) {
            const int u = e.nodeIds[static_cast<size_t>(E[k].first)], v = e.nodeIds[static_cast<size_t>(E[k].second)];
            const std::pair<int, int> key{std::min(u, v), std::max(u, v)};
            auto it = offsetEdgeMid_.find(key);
            if (it == offsetEdgeMid_.end()) {
                const Vector3D pu = pos(u), pv = pos(v);
                Vector3D p = (pu + pv) * 0.5;
                const auto su = srcOf.find(u), sv = srcOf.find(v);
                if (su != srcOf.end() && sv != srcOf.end() && su->second != sv->second) {
                    auto sm = offsetEdgeMid_.find({std::min(su->second, sv->second), std::max(su->second, sv->second)});
                    if (sm != offsetEdgeMid_.end())
                        p = pos(sm->second) + ((pu - pos(su->second)) + (pv - pos(sv->second))) * 0.5;
                }
                const int nid = bumpId(maxNodeId_, "절점 번호");
                AddedNode an;
                an.id = nid;
                an.x = p.x;
                an.y = p.y;
                an.z = p.z;
                addedNodes_.push_back(an);
                addedPos[nid] = p;
                it = offsetEdgeMid_.emplace(key, nid).first;
            }
            all[8 + k] = it->second;
        }
        addedSolidAllNodes_[e.id] = std::move(all);
    }
}

// 면 열쇠 — 절점 번호를 줄 세우고 겹친 번호는 하나로(남는 칸은 0). ★2026-12-04 · 리뷰 1(D13) — 사면체 · 쐐기는 퇴화 육면체로 담겨
//   삼각형 면이 네 칸 가운데 한 절점을 두 번 쓰는데, 어느 절점이 겹치는지가 요소마다 달라 정렬만 한 열쇠는 두 요소가 나눠 가진 안쪽
//   면을 서로 다른 면으로 봤다 — 안쪽 면이 바깥면으로 세어져 돌출됐다(사면체 둘: 맞닿은 면을 +z 로 밀어 rc 0)
static std::array<int, 4> offsetFaceKey(std::array<int, 4> f) {
    std::sort(f.begin(), f.end());
    const auto end = std::unique(f.begin(), f.end());
    std::array<int, 4> k = {0, 0, 0, 0};
    std::copy(f.begin(), end, k.begin());
    return k;
}

void ModelAssembler::extractSourceSurface(int sourcePid,
                                         std::vector<ShellElement>& surfaceShells) {

    // First check if source PID has shell elements in addedShellElements_
    bool hasShells = false;

    for (const auto& shell : addedShellElements_) {
        if (shell.pid == sourcePid) {
            ShellElement s;
            s.id = shell.id;
            s.partId = shell.pid;
            for (int i = 0; i < 4; ++i) {
                s.nodeIds[i] = shell.nodeIds[i];
            }
            surfaceShells.push_back(s);
            hasShells = true;
        }
    }

    if (hasShells) {
        std::cout << "[INFO] Extracted " << surfaceShells.size()
                  << " shell elements from source\n";
        return;
    }

    // If no shells, extract outer surface from solid elements
    std::cout << "[INFO] Extracting outer surface from solid elements\n";

    // Build face→element map
    // Map: sorted key → (count, original winding order)
    std::map<std::array<int,4>, std::pair<int, std::array<int,4>>> faceToElem;

    // Process baseMesh elements
    for (const auto& pair : baseMesh_.getElements()) {
        const Element& elem = pair.second;
        if (elem.partId != sourcePid) continue;

        // Iterate valid faces (skips degenerate faces for PENTA6)
        for (int fi : elem.getValidFaceIndices()) {
            auto faceNodes = elem.getFaceNodeIds(fi);

            // Store original winding order
            std::array<int,4> originalWinding = {faceNodes[0], faceNodes[1],
                                                  faceNodes[2], faceNodes[3]};

            // Sort for canonical key — 겹친 절점은 하나로(삼각형 면 · offsetFaceKey)
            const std::array<int,4> key = offsetFaceKey(faceNodes);

            if (faceToElem.find(key) == faceToElem.end()) {
                faceToElem[key] = {1, originalWinding};
            } else {
                faceToElem[key].first++;
            }
        }
    }

    // Also process addedElements_
    for (const auto& elem : addedElements_) {
        if (elem.pid != sourcePid) continue;

        Element e;
        e.nodeIds = elem.nodeIds;
        e.type = elem.type;

        for (int fi : e.getValidFaceIndices()) {
            auto faceNodes = e.getFaceNodeIds(fi);

            // Store original winding order
            std::array<int,4> originalWinding = {faceNodes[0], faceNodes[1],
                                                  faceNodes[2], faceNodes[3]};

            const std::array<int,4> key = offsetFaceKey(faceNodes);   // 겹친 절점은 하나로(삼각형 면)

            if (faceToElem.find(key) == faceToElem.end()) {
                faceToElem[key] = {1, originalWinding};
            } else {
                faceToElem[key].first++;
            }
        }
    }

    // Faces with count=1 are outer surface
    for (const auto& mapPair : faceToElem) {
        if (mapPair.second.first == 1) {
            const std::array<int,4>& originalWinding = mapPair.second.second;
            ShellElement shell;
            shell.id = 0;  // Temporary
            shell.partId = sourcePid;
            // Use original winding order, not sorted key
            shell.nodeIds[0] = originalWinding[0];
            shell.nodeIds[1] = originalWinding[1];
            shell.nodeIds[2] = originalWinding[2];
            shell.nodeIds[3] = originalWinding[3];
            surfaceShells.push_back(shell);
        }
    }

    std::cout << "[INFO] Extracted " << surfaceShells.size()
              << " surface faces from solid\n";
}

bool ModelAssembler::selectSolidFacesAlong(int sourcePid, std::vector<ShellElement>& surface, const Vector3D& dir,
                                          bool fromAverageNormal) {
    // 그 PID 의 부피 요소(셸 QUAD4 밖 — 솔리드 · 두께 셸)의 면 → {나온 수, 주인 요소 중심}. 한 번 나온 면이 바깥면이고(extractSourceSurface 와
    // 같은 셈) 주인 중심에서 면 중심으로 가는 쪽이 바깥이다 — 면 꼭짓점 차례(위상 표)에 기대지 않고 법선을 바깥으로 맞춘다
    std::map<std::array<int, 4>, std::pair<int, Vector3D>> owner;
    auto scan = [&](const Element& e) {
        if (e.type == ElementType::QUAD4) return;
        const Vector3D c = computeElementCenter(e);
        for (int fi : e.getValidFaceIndices()) {
            auto& o = owner[offsetFaceKey(e.getFaceNodeIds(fi))];   // extractSourceSurface 와 같은 열쇠(삼각형 면은 겹친 절점 하나로)
            if (o.first++ == 0) o.second = c;
        }
    };
    for (const auto& pair : baseMesh_.getElements())
        if (pair.second.partId == sourcePid) scan(pair.second);
    for (const auto& ae : addedElements_) {
        if (ae.pid != sourcePid) continue;
        Element e;
        e.nodeIds = ae.nodeIds;
        e.type = ae.type;
        scan(e);
    }
    // 45° — 면이 방향에 「같은 쪽」 인 것은 여섯 축 가운데 그 축이 가장 가까울 때다(상자의 옆면은 90° · 기울어진 윗면은 45° 까지).
    //   그보다 기운 면을 한 방향으로 밀면 요소가 납작해지고(60° 에서 야코비안 비 0.5 · 80° 에서 0.17) 이웃 윗면의 돌출과 겹친다
    const double cosLimit = std::cos(M_PI / 4.0) - 1e-9;
    std::vector<ShellElement> kept;
    size_t solidFaces = 0, picked = 0;
    // 면적 가중 바깥 법선의 합 · 면적의 합 — 닫힌 면(솔리드의 바깥면 전부)이면 합이 0 이다(발산 정리 ∮n dA = 0 · 면마다 「벡터 면적」 을
    //   쓰면 휜 사각형도 정확히 0 이다). ±normal 의 평균 법선이 정해지는지 본다(아래 fromAverageNormal)
    Vector3D areaSum(0, 0, 0);
    double areaAbs = 0.0;
    for (const auto& sh : surface) {
        auto it = owner.find(offsetFaceKey({sh.nodeIds[0], sh.nodeIds[1], sh.nodeIds[2], sh.nodeIds[3]}));
        if (it == owner.end() || it->second.first != 1) {   // 셸 · 표면 원천 면 — 그대로 둔다
            kept.push_back(sh);
            continue;
        }
        ++solidFaces;
        Vector3D n = computeElementNormal(sh);
        std::set<int> uniq(sh.nodeIds.begin(), sh.nodeIds.end());
        uniq.erase(0);
        Vector3D fc(0, 0, 0);
        for (int nid : uniq) fc = fc + getNodePosition(nid);
        if (!uniq.empty()) fc = fc * (1.0 / static_cast<double>(uniq.size()));
        if (n.dot(fc - it->second.second) < 0.0) n = n * -1.0;   // 바깥 법선
        {
            // 벡터 면적 — 사각형은 ½(대각선 × 대각선), 삼각형(절점 셋)은 ½(변 × 변). 방향은 위의 바깥 법선 쪽으로
            const Vector3D p0 = getNodePosition(sh.nodeIds[0]), p1 = getNodePosition(sh.nodeIds[1]);
            const Vector3D p2 = getNodePosition(sh.nodeIds[2]);
            Vector3D a = (uniq.size() >= 4) ? (p2 - p0).cross(getNodePosition(sh.nodeIds[3]) - p1) * 0.5
                                            : (p1 - p0).cross(p2 - p0) * 0.5;
            if (a.dot(n) < 0.0) a = a * -1.0;
            areaSum = areaSum + a;
            areaAbs += a.magnitude();
        }
        if (n.dot(dir) >= cosLimit) {
            kept.push_back(sh);
            ++picked;
        }
    }
    if (solidFaces == 0) return true;
    // ★±normal(국소 법선 없이)의 평균 법선이 닫힌 솔리드에서 나왔으면 거절한다(2026-12-03 · D13 사용자 결정 「rc 1 로 거절 — 축
    //   방향을 주거나 use_local_normals 를 켜라」). 예전엔 평균이 0 에 가까우면 말없이 (0, 0, 1)로 떨어졌다.
    //   문턱 1e-3 — 닫힌 면은 이 비가 반올림 크기(1e-13 아래)이고, 판 · 휜 판처럼 열린 면은 1 가까이 · 반구도 0.5 다. 1e-3 아래면 면이
    //   면적 0.1% 보다 작은 구멍만 남기고 닫힌 꼴이라 「평균 법선」 은 그 구멍을 가리킬 뿐 사용자가 뜻한 방향이 아니다
    const double closure = areaAbs > 0.0 ? areaSum.magnitude() / areaAbs : 0.0;
    if (fromAverageNormal && closure < 1e-3) {
        std::ostringstream r;
        r << closure;
        errorMessage_ = "offset: 솔리드 원천 PID " + std::to_string(sourcePid) + " 의 바깥면 " + std::to_string(solidFaces) +
                        " 개가 닫혀 있어(면적 가중 바깥 법선 합 / 면적 합 = " + r.str() + " < 1e-3) offset_direction ±normal 의 평균 법선이 "
                        "정해지지 않는다 — 축 방향(±x · ±y · ±z)을 주거나 use_local_normals: true 로 면마다 제 법선을 써라 "
                        "(예전엔 말없이 그 평균 — 0 에 가까우면 (0, 0, 1) — 으로 돌출했다)";
        return false;
    }
    std::ostringstream d;
    d << "(" << dir.x << ", " << dir.y << ", " << dir.z << ")";
    if (picked == 0) {
        errorMessage_ = "offset: 솔리드 원천 PID " + std::to_string(sourcePid) + " 의 바깥면 " + std::to_string(solidFaces) +
                        " 개 가운데 바깥 법선이 offset 방향 " + d.str() +
                        " 과 같은 쪽(45° 안)인 면이 없다 — 솔리드는 방향에 맞는 면만 돌출한다. offset_direction 을 돌출할 면의 바깥쪽으로 "
                        "주거나(±x · ±y · ±z) 면마다 바깥으로 돌출하려면 offset_direction: +normal 과 use_local_normals: true 를 준다";
        return false;
    }
    std::cout << "[INFO] offset: 솔리드 원천 — 바깥 법선이 offset 방향 " << d.str() << " 과 45° 안인 면 " << picked << " / "
              << solidFaces << " 개만 돌출한다\n";
    surface = std::move(kept);
    return true;
}

// ========== PHASE 6: HELPER METHODS ==========

Vector3D ModelAssembler::computeElementNormal(const ShellElement& shell) {
    Vector3D p0 = getNodePosition(shell.nodeIds[0]);
    Vector3D p1 = getNodePosition(shell.nodeIds[1]);
    Vector3D p2 = getNodePosition(shell.nodeIds[2]);

    Vector3D v1 = p1 - p0;
    Vector3D v2 = p2 - p0;
    Vector3D normal = v1.cross(v2);

    double len = normal.magnitude();
    if (len > 1e-10) {
        return normal * (1.0 / len);
    }
    return Vector3D(0, 0, 1);
}

Vector3D ModelAssembler::computeAverageNormal(const std::vector<ShellElement>& shells) {
    Vector3D sum(0, 0, 0);
    for (const auto& shell : shells) {
        sum = sum + computeElementNormal(shell);
    }
    double len = sum.magnitude();
    if (len > 1e-10) {
        return sum * (1.0 / len);
    }
    return Vector3D(0, 0, 1);
}

std::map<int, Vector3D> ModelAssembler::computePerNodeNormals(const std::vector<ShellElement>& shells) {
    // For each node, collect all adjacent shell normals and average them
    std::map<int, std::vector<Vector3D>> nodeToNormals;

    for (const auto& shell : shells) {
        Vector3D shellNormal = computeElementNormal(shell);

        // Add this shell's normal to all its nodes
        for (int i = 0; i < 4; ++i) {
            int nid = shell.nodeIds[i];
            if (nid > 0) {  // Valid node ID
                nodeToNormals[nid].push_back(shellNormal);
            }
        }
    }

    // Average the normals for each node
    std::map<int, Vector3D> perNodeNormals;
    for (const auto& pair : nodeToNormals) {
        int nid = pair.first;
        const std::vector<Vector3D>& normals = pair.second;

        Vector3D sum(0, 0, 0);
        for (const auto& n : normals) {
            sum = sum + n;
        }

        double len = sum.magnitude();
        if (len > 1e-10) {
            perNodeNormals[nid] = sum * (1.0 / len);
        } else {
            perNodeNormals[nid] = Vector3D(0, 0, 1);
        }
    }

    return perNodeNormals;
}

void ModelAssembler::filterSurfaceByRegion(std::vector<ShellElement>& surface,
                                           const RegionSelection& region) {
    if (!region.useBoundingBox &&
        region.nodeIds.empty() && region.elementIds.empty() &&
        region.nodeIdMin == 0 && region.elementIdMin == 0) {
        // No filtering needed
        return;
    }

    size_t originalSize = surface.size();
    std::vector<ShellElement> filtered;

    for (const auto& shell : surface) {
        bool keep = true;

        // Bounding box filter
        if (region.useBoundingBox) {
            // Check if shell centroid is within bounding box
            Vector3D centroid(0, 0, 0);
            int validNodes = 0;

            for (int i = 0; i < 4; ++i) {
                if (shell.nodeIds[i] > 0) {
                    Vector3D pos = getNodePosition(shell.nodeIds[i]);
                    centroid = centroid + pos;
                    validNodes++;
                }
            }

            if (validNodes > 0) {
                centroid = centroid * (1.0 / validNodes);

                if (centroid.x < region.xMin || centroid.x > region.xMax ||
                    centroid.y < region.yMin || centroid.y > region.yMax ||
                    centroid.z < region.zMin || centroid.z > region.zMax) {
                    keep = false;
                }
            }
        }

        // Node ID filter
        if (keep && !region.nodeIds.empty()) {
            bool hasMatchingNode = false;
            for (int i = 0; i < 4; ++i) {
                int nid = shell.nodeIds[i];
                if (std::find(region.nodeIds.begin(), region.nodeIds.end(), nid) != region.nodeIds.end()) {
                    hasMatchingNode = true;
                    break;
                }
            }
            if (!hasMatchingNode) keep = false;
        }

        // Node ID range filter
        if (keep && (region.nodeIdMin > 0 || region.nodeIdMax > 0)) {
            bool inRange = false;
            for (int i = 0; i < 4; ++i) {
                int nid = shell.nodeIds[i];
                if ((region.nodeIdMin == 0 || nid >= region.nodeIdMin) &&
                    (region.nodeIdMax == 0 || nid <= region.nodeIdMax)) {
                    inRange = true;
                    break;
                }
            }
            if (!inRange) keep = false;
        }

        // Element ID filter
        if (keep && !region.elementIds.empty()) {
            if (std::find(region.elementIds.begin(), region.elementIds.end(), shell.id) == region.elementIds.end()) {
                keep = false;
            }
        }

        // Element ID range filter
        if (keep && (region.elementIdMin > 0 || region.elementIdMax > 0)) {
            if ((region.elementIdMin > 0 && shell.id < region.elementIdMin) ||
                (region.elementIdMax > 0 && shell.id > region.elementIdMax)) {
                keep = false;
            }
        }

        if (keep) {
            filtered.push_back(shell);
        }
    }

    surface = filtered;

    if (filtered.size() != originalSize) {
        std::cout << "[INFO] Region filter: " << originalSize << " → "
                  << filtered.size() << " surface elements\n";
    }
}

std::map<int, double> ModelAssembler::computePerNodeThickness(
    const std::vector<ShellElement>& surface,
    const std::string& formula,
    double baseThickness) {

    std::map<int, double> perNodeThickness;

    if (formula.empty()) {
        // No formula - use base thickness for all nodes
        for (const auto& shell : surface) {
            for (int i = 0; i < 4; ++i) {
                int nid = shell.nodeIds[i];
                if (nid > 0) {
                    perNodeThickness[nid] = baseThickness;
                }
            }
        }
        return perNodeThickness;
    }

    // Evaluate formula for each unique node
    FormulaEvaluator evaluator;

    // Collect all unique node IDs
    std::set<int> uniqueNodes;
    for (const auto& shell : surface) {
        for (int i = 0; i < 4; ++i) {
            if (shell.nodeIds[i] > 0) {
                uniqueNodes.insert(shell.nodeIds[i]);
            }
        }
    }

    // Evaluate thickness formula for each node position
    for (int nid : uniqueNodes) {
        Vector3D pos = getNodePosition(nid);

        // Set variables for formula: x, y, z
        evaluator.setVariable("x", pos.x);
        evaluator.setVariable("y", pos.y);
        evaluator.setVariable("z", pos.z);

        try {
            double t = evaluator.evaluate(formula);
            if (t <= 0.0) {
                std::cout << "[WARNING] Node " << nid << " thickness formula gave "
                          << t << " ≤ 0, using base thickness " << baseThickness << "\n";
                t = baseThickness;
            }
            perNodeThickness[nid] = t;
        } catch (const std::exception& e) {
            std::cout << "[ERROR] Thickness formula evaluation failed for node " << nid
                      << ": " << e.what() << "\n";
            perNodeThickness[nid] = baseThickness;
        }
    }

    return perNodeThickness;
}

Vector3D ModelAssembler::parseOffsetDirection(const std::string& direction,
                                              const std::vector<ShellElement>& surface) {
    if (direction == "+normal" || direction == "normal") {
        return computeAverageNormal(surface);
    } else if (direction == "-normal") {
        return computeAverageNormal(surface) * -1.0;
    } else if (direction == "+x") {
        return Vector3D(1, 0, 0);
    } else if (direction == "-x") {
        return Vector3D(-1, 0, 0);
    } else if (direction == "+y") {
        return Vector3D(0, 1, 0);
    } else if (direction == "-y") {
        return Vector3D(0, -1, 0);
    } else if (direction == "+z") {
        return Vector3D(0, 0, 1);
    } else if (direction == "-z") {
        return Vector3D(0, 0, -1);
    }
    return Vector3D(0, 0, 1);
}

bool ModelAssembler::isTria3(const ShellElement& shell) {
    return (shell.nodeIds[2] == shell.nodeIds[3]) || (shell.nodeIds[3] == 0);
}

Vector3D ModelAssembler::computeElementCenter(const Element& elem) const {
    Vector3D sum(0, 0, 0);
    int count = 0;

    for (int i = 0; i < 8; ++i) {
        if (elem.nodeIds[i] > 0) {
            sum = sum + getNodePosition(elem.nodeIds[i]);
            count++;
        }
    }

    if (count == 0) {
        return Vector3D(0, 0, 0);
    }

    return sum * (1.0 / count);
}

// ========== PHASE 7: EXTRUDE TO SOLID ==========

void ModelAssembler::uprightHex(AddedElement& elem) {
    std::array<Vector3D, 8> c;
    for (int i = 0; i < 8; ++i) c[i] = getNodePosition(elem.nodeIds[i]);
    if (Validator::hex8CenterJacobian(c) >= 0.0) return;
    for (int i = 0; i < 4; ++i) std::swap(elem.nodeIds[i], elem.nodeIds[i + 4]);
}

void ModelAssembler::extrudeToSolid(const std::vector<ShellElement>& surface,
                                   const Vector3D& direction,
                                   double thickness, int numLayers,
                                   int newPid, int newSecid) {
    double layerThickness = thickness / numLayers;

    // Create nodes for each layer
    std::map<int, std::vector<int>> bottomToTopNodes;  // [layerIdx][origNodeId] -> newNodeId

    // Layer 0 = bottom (original surface nodes)
    for (const auto& shell : surface) {
        for (int i = 0; i < 4; ++i) {
            int origNid = shell.nodeIds[i];
            if (bottomToTopNodes[0].empty()) {
                bottomToTopNodes[0].resize(maxNodeId_ + 10000);
            }
            if (bottomToTopNodes[0][origNid] == 0) {
                bottomToTopNodes[0][origNid] = origNid;  // Use original nodes
            }
        }
    }

    // Create offset layers
    for (int layer = 1; layer <= numLayers; ++layer) {
        bottomToTopNodes[layer].resize(maxNodeId_ + 10000);

        for (const auto& shell : surface) {
            for (int i = 0; i < 4; ++i) {
                int origNid = shell.nodeIds[i];

                if (bottomToTopNodes[layer][origNid] == 0) {
                    // Create new node
                    int newNid = bumpId(maxNodeId_, "절점 번호");
                    Vector3D origPos = getNodePosition(origNid);
                    Vector3D newPos = origPos + direction * (layerThickness * layer);

                    AddedNode an;
                    an.id = newNid;
                    an.x = newPos.x;
                    an.y = newPos.y;
                    an.z = newPos.z;
                    addedNodes_.push_back(an);

                    bottomToTopNodes[layer][origNid] = newNid;
                }
            }
        }
    }

    // Determine if we need to flip winding based on offset direction
    // For negative offset (direction vector points "inward"), flip winding
    // Check dominant component: if largest absolute value component is negative, flip
    double absX = std::abs(direction.x);
    double absY = std::abs(direction.y);
    double absZ = std::abs(direction.z);
    double maxAbs = std::max({absX, absY, absZ});
    bool isNegativeDirection = false;
    if (maxAbs == absX && direction.x < 0) isNegativeDirection = true;
    if (maxAbs == absY && direction.y < 0) isNegativeDirection = true;
    if (maxAbs == absZ && direction.z < 0) isNegativeDirection = true;

    // Create solid elements
    for (const auto& shell : surface) {
        for (int layer = 0; layer < numLayers; ++layer) {
            AddedElement elem;
            elem.id = bumpId(maxElementId_, "요소 번호");
            elem.pid = newPid;
            elem.type = ElementType::HEX8;

            // For negative direction, swap layer indices so bottom is actually below top
            int bottomLayer = isNegativeDirection ? (layer + 1) : layer;
            int topLayer = isNegativeDirection ? layer : (layer + 1);

            // Bottom face
            for (int i = 0; i < 4; ++i) {
                int origNid = shell.nodeIds[i];
                elem.nodeIds[i] = bottomToTopNodes[bottomLayer][origNid];
            }

            // Top face
            for (int i = 0; i < 4; ++i) {
                int origNid = shell.nodeIds[i];
                elem.nodeIds[i+4] = bottomToTopNodes[topLayer][origNid];
            }

            // Handle TRIA3 (degenerate quad)
            if (isTria3(shell)) {
                elem.nodeIds[3] = elem.nodeIds[2];
                elem.nodeIds[7] = elem.nodeIds[6];
            }

            uprightHex(elem);   // 짐작이 아니라 **재서** 바로 세운다
            addedElements_.push_back(elem);
        }
    }

    std::cout << "[INFO] Created " << addedElements_.size()
              << " solid elements in " << numLayers << " layers\n";
}

// Overload for dual offset prestress (returns elements for stress calculation)
void ModelAssembler::extrudeToSolid(const std::vector<ShellElement>& surface,
                                   const Vector3D& direction,
                                   double thickness, int numLayers,
                                   int newPid, int newSecid,
                                   std::vector<AddedElement>& outElements) {
    double layerThickness = thickness / numLayers;

    // Create nodes for each layer
    std::map<int, std::vector<int>> bottomToTopNodes;

    // Layer 0 = bottom (original surface nodes)
    for (const auto& shell : surface) {
        for (int i = 0; i < 4; ++i) {
            int origNid = shell.nodeIds[i];
            if (bottomToTopNodes[0].empty()) {
                bottomToTopNodes[0].resize(maxNodeId_ + 10000);
            }
            if (bottomToTopNodes[0][origNid] == 0) {
                bottomToTopNodes[0][origNid] = origNid;
            }
        }
    }

    // Create offset layers
    for (int layer = 1; layer <= numLayers; ++layer) {
        bottomToTopNodes[layer].resize(maxNodeId_ + 10000);

        for (const auto& shell : surface) {
            for (int i = 0; i < 4; ++i) {
                int origNid = shell.nodeIds[i];

                if (bottomToTopNodes[layer][origNid] == 0) {
                    int newNid = bumpId(maxNodeId_, "절점 번호");
                    Vector3D origPos = getNodePosition(origNid);
                    Vector3D newPos = origPos + direction * (layerThickness * layer);

                    AddedNode an;
                    an.id = newNid;
                    an.x = newPos.x;
                    an.y = newPos.y;
                    an.z = newPos.z;
                    addedNodes_.push_back(an);

                    bottomToTopNodes[layer][origNid] = newNid;
                }
            }
        }
    }

    // Determine if we need to flip winding based on offset direction
    // For negative offset (direction vector points "inward"), flip winding
    // Check dominant component: if largest absolute value component is negative, flip
    double absX = std::abs(direction.x);
    double absY = std::abs(direction.y);
    double absZ = std::abs(direction.z);
    double maxAbs = std::max({absX, absY, absZ});
    bool isNegativeDirection = false;
    if (maxAbs == absX && direction.x < 0) isNegativeDirection = true;
    if (maxAbs == absY && direction.y < 0) isNegativeDirection = true;
    if (maxAbs == absZ && direction.z < 0) isNegativeDirection = true;

    // Create solid elements
    for (const auto& shell : surface) {
        bool flipWinding = !isNegativeDirection;  // TEST: Try opposite

        for (int layer = 0; layer < numLayers; ++layer) {
            AddedElement elem;
            elem.id = bumpId(maxElementId_, "요소 번호");
            elem.pid = newPid;
            elem.type = ElementType::HEX8;

            if (!flipWinding) {
                // Normal case: shell is bottom, extrude upward
                // Bottom face (nodes 0-3): current layer
                elem.nodeIds[0] = bottomToTopNodes[layer][shell.nodeIds[0]];
                elem.nodeIds[1] = bottomToTopNodes[layer][shell.nodeIds[1]];
                elem.nodeIds[2] = bottomToTopNodes[layer][shell.nodeIds[2]];
                elem.nodeIds[3] = bottomToTopNodes[layer][shell.nodeIds[3]];

                // Top face (nodes 4-7): next layer
                elem.nodeIds[4] = bottomToTopNodes[layer+1][shell.nodeIds[0]];
                elem.nodeIds[5] = bottomToTopNodes[layer+1][shell.nodeIds[1]];
                elem.nodeIds[6] = bottomToTopNodes[layer+1][shell.nodeIds[2]];
                elem.nodeIds[7] = bottomToTopNodes[layer+1][shell.nodeIds[3]];
            } else {
                // Flipped case: shell is top, extrude downward
                // Bottom face (nodes 0-3): next layer, reversed winding
                elem.nodeIds[0] = bottomToTopNodes[layer+1][shell.nodeIds[0]];
                elem.nodeIds[1] = bottomToTopNodes[layer+1][shell.nodeIds[3]];
                elem.nodeIds[2] = bottomToTopNodes[layer+1][shell.nodeIds[2]];
                elem.nodeIds[3] = bottomToTopNodes[layer+1][shell.nodeIds[1]];

                // Top face (nodes 4-7): current layer, reversed winding
                elem.nodeIds[4] = bottomToTopNodes[layer][shell.nodeIds[0]];
                elem.nodeIds[5] = bottomToTopNodes[layer][shell.nodeIds[3]];
                elem.nodeIds[6] = bottomToTopNodes[layer][shell.nodeIds[2]];
                elem.nodeIds[7] = bottomToTopNodes[layer][shell.nodeIds[1]];
            }

            // Handle TRIA3
            if (isTria3(shell)) {
                elem.nodeIds[3] = elem.nodeIds[2];
                elem.nodeIds[7] = elem.nodeIds[6];
            }

            uprightHex(elem);   // 짐작이 아니라 **재서** 바로 세운다
            outElements.push_back(elem);
        }
    }

    std::cout << "[INFO] Created " << outElements.size()
              << " solid elements in " << numLayers << " layers\n";
}

// Overload for local normals (per-node directions)
void ModelAssembler::extrudeToSolid(const std::vector<ShellElement>& surface,
                                   const std::map<int, Vector3D>& perNodeDirections,
                                   double thickness, int numLayers,
                                   int newPid, int newSecid) {
    double layerThickness = thickness / numLayers;

    // Create nodes for each layer with per-node directions
    std::map<int, std::vector<int>> bottomToTopNodes;  // [layerIdx][origNodeId] -> newNodeId

    // Layer 0 = bottom (original surface nodes)
    for (const auto& shell : surface) {
        for (int i = 0; i < 4; ++i) {
            int origNid = shell.nodeIds[i];
            if (bottomToTopNodes[0].empty()) {
                bottomToTopNodes[0].resize(maxNodeId_ + 10000);
            }
            if (bottomToTopNodes[0][origNid] == 0) {
                bottomToTopNodes[0][origNid] = origNid;  // Use original nodes
            }
        }
    }

    // Create offset layers with per-node directions
    for (int layer = 1; layer <= numLayers; ++layer) {
        bottomToTopNodes[layer].resize(maxNodeId_ + 10000);

        for (const auto& shell : surface) {
            for (int i = 0; i < 4; ++i) {
                int origNid = shell.nodeIds[i];

                if (bottomToTopNodes[layer][origNid] == 0) {
                    // Create new node using THIS node's local normal
                    int newNid = bumpId(maxNodeId_, "절점 번호");
                    Vector3D origPos = getNodePosition(origNid);

                    // Look up the per-node direction
                    Vector3D nodeDirection = Vector3D(0, 0, 1);  // Default
                    auto it = perNodeDirections.find(origNid);
                    if (it != perNodeDirections.end()) {
                        nodeDirection = it->second;
                    }

                    Vector3D newPos = origPos + nodeDirection * (layerThickness * layer);

                    AddedNode an;
                    an.id = newNid;
                    an.x = newPos.x;
                    an.y = newPos.y;
                    an.z = newPos.z;
                    addedNodes_.push_back(an);

                    bottomToTopNodes[layer][origNid] = newNid;
                }
            }
        }
    }

    // Create solid elements (same as standard version)
    for (const auto& shell : surface) {
        // Check average per-node direction against shell normal
        Vector3D shellNormal = computeElementNormal(shell);
        Vector3D avgDirection(0, 0, 0);
        int dirCount = 0;
        for (int i = 0; i < 4; ++i) {
            auto it = perNodeDirections.find(shell.nodeIds[i]);
            if (it != perNodeDirections.end()) {
                avgDirection = avgDirection + it->second;
                dirCount++;
            }
        }
        if (dirCount > 0) {
            avgDirection = avgDirection * (1.0 / dirCount);
        }
        double alignment = shellNormal.x * avgDirection.x +
                          shellNormal.y * avgDirection.y +
                          shellNormal.z * avgDirection.z;

        // If average direction is opposite to normal (alignment < 0), flip winding
        bool flipWinding = (alignment < 0.0);

        for (int layer = 0; layer < numLayers; ++layer) {
            AddedElement elem;
            elem.id = bumpId(maxElementId_, "요소 번호");
            elem.pid = newPid;
            elem.type = ElementType::HEX8;

            if (!flipWinding) {
                // Normal case
                for (int i = 0; i < 4; ++i) {
                    int origNid = shell.nodeIds[i];
                    elem.nodeIds[i] = bottomToTopNodes[layer][origNid];
                }

                for (int i = 0; i < 4; ++i) {
                    int origNid = shell.nodeIds[i];
                    elem.nodeIds[i+4] = bottomToTopNodes[layer+1][origNid];
                }
            } else {
                // Flipped case
                elem.nodeIds[0] = bottomToTopNodes[layer+1][shell.nodeIds[0]];
                elem.nodeIds[1] = bottomToTopNodes[layer+1][shell.nodeIds[3]];
                elem.nodeIds[2] = bottomToTopNodes[layer+1][shell.nodeIds[2]];
                elem.nodeIds[3] = bottomToTopNodes[layer+1][shell.nodeIds[1]];

                elem.nodeIds[4] = bottomToTopNodes[layer][shell.nodeIds[0]];
                elem.nodeIds[5] = bottomToTopNodes[layer][shell.nodeIds[3]];
                elem.nodeIds[6] = bottomToTopNodes[layer][shell.nodeIds[2]];
                elem.nodeIds[7] = bottomToTopNodes[layer][shell.nodeIds[1]];
            }

            // Handle TRIA3
            if (isTria3(shell)) {
                elem.nodeIds[3] = elem.nodeIds[2];
                elem.nodeIds[7] = elem.nodeIds[6];
            }

            uprightHex(elem);   // 짐작이 아니라 **재서** 바로 세운다
            addedElements_.push_back(elem);
        }
    }

    std::cout << "[INFO] Created " << addedElements_.size()
              << " solid elements in " << numLayers << " layers (local normals)\n";
}

// Overload for variable thickness (per-node thickness values)
void ModelAssembler::extrudeToSolid(const std::vector<ShellElement>& surface,
                                   const Vector3D& direction,
                                   const std::map<int, double>& perNodeThickness,
                                   int numLayers,
                                   int newPid, int newSecid) {

    // Create nodes for each layer with per-node variable thickness
    std::map<int, std::vector<int>> bottomToTopNodes;  // [layerIdx][origNodeId] -> newNodeId

    // Layer 0 = bottom (original surface nodes)
    for (const auto& shell : surface) {
        for (int i = 0; i < 4; ++i) {
            int origNid = shell.nodeIds[i];
            if (bottomToTopNodes[0].empty()) {
                bottomToTopNodes[0].resize(maxNodeId_ + 10000);
            }
            if (bottomToTopNodes[0][origNid] == 0) {
                bottomToTopNodes[0][origNid] = origNid;
            }
        }
    }

    // Create offset layers with per-node thickness
    for (int layer = 1; layer <= numLayers; ++layer) {
        bottomToTopNodes[layer].resize(maxNodeId_ + 10000);

        for (const auto& shell : surface) {
            for (int i = 0; i < 4; ++i) {
                int origNid = shell.nodeIds[i];

                if (bottomToTopNodes[layer][origNid] == 0) {
                    int newNid = bumpId(maxNodeId_, "절점 번호");
                    Vector3D origPos = getNodePosition(origNid);

                    // Get THIS node's thickness
                    double nodeThickness = 1.0;  // Default
                    auto it = perNodeThickness.find(origNid);
                    if (it != perNodeThickness.end()) {
                        nodeThickness = it->second;
                    }

                    double layerThickness = nodeThickness / numLayers;
                    Vector3D newPos = origPos + direction * (layerThickness * layer);

                    AddedNode an;
                    an.id = newNid;
                    an.x = newPos.x;
                    an.y = newPos.y;
                    an.z = newPos.z;
                    addedNodes_.push_back(an);

                    bottomToTopNodes[layer][origNid] = newNid;
                }
            }
        }
    }

    // Create solid elements (same as standard version)
    for (const auto& shell : surface) {
        // Check if offset direction is aligned with shell normal
        Vector3D shellNormal = computeElementNormal(shell);
        double alignment = shellNormal.x * direction.x +
                          shellNormal.y * direction.y +
                          shellNormal.z * direction.z;

        // If direction is opposite to normal (alignment < 0), flip winding
        bool flipWinding = (alignment < 0.0);

        for (int layer = 0; layer < numLayers; ++layer) {
            AddedElement elem;
            elem.id = bumpId(maxElementId_, "요소 번호");
            elem.pid = newPid;
            elem.type = ElementType::HEX8;

            if (!flipWinding) {
                for (int i = 0; i < 4; ++i) {
                    int origNid = shell.nodeIds[i];
                    elem.nodeIds[i] = bottomToTopNodes[layer][origNid];
                }

                for (int i = 0; i < 4; ++i) {
                    int origNid = shell.nodeIds[i];
                    elem.nodeIds[i+4] = bottomToTopNodes[layer+1][origNid];
                }
            } else {
                elem.nodeIds[0] = bottomToTopNodes[layer+1][shell.nodeIds[0]];
                elem.nodeIds[1] = bottomToTopNodes[layer+1][shell.nodeIds[3]];
                elem.nodeIds[2] = bottomToTopNodes[layer+1][shell.nodeIds[2]];
                elem.nodeIds[3] = bottomToTopNodes[layer+1][shell.nodeIds[1]];

                elem.nodeIds[4] = bottomToTopNodes[layer][shell.nodeIds[0]];
                elem.nodeIds[5] = bottomToTopNodes[layer][shell.nodeIds[3]];
                elem.nodeIds[6] = bottomToTopNodes[layer][shell.nodeIds[2]];
                elem.nodeIds[7] = bottomToTopNodes[layer][shell.nodeIds[1]];
            }

            if (isTria3(shell)) {
                elem.nodeIds[3] = elem.nodeIds[2];
                elem.nodeIds[7] = elem.nodeIds[6];
            }

            uprightHex(elem);   // 짐작이 아니라 **재서** 바로 세운다
            addedElements_.push_back(elem);
        }
    }

    std::cout << "[INFO] Created " << addedElements_.size()
              << " solid elements in " << numLayers << " layers (variable thickness)\n";
}

// Overload for BOTH local normals AND variable thickness
void ModelAssembler::extrudeToSolid(const std::vector<ShellElement>& surface,
                                   const std::map<int, Vector3D>& perNodeDirections,
                                   const std::map<int, double>& perNodeThickness,
                                   int numLayers,
                                   int newPid, int newSecid) {

    // Create nodes for each layer with BOTH per-node directions AND per-node thickness
    std::map<int, std::vector<int>> bottomToTopNodes;  // [layerIdx][origNodeId] -> newNodeId

    // Layer 0 = bottom (original surface nodes)
    for (const auto& shell : surface) {
        for (int i = 0; i < 4; ++i) {
            int origNid = shell.nodeIds[i];
            if (bottomToTopNodes[0].empty()) {
                bottomToTopNodes[0].resize(maxNodeId_ + 10000);
            }
            if (bottomToTopNodes[0][origNid] == 0) {
                bottomToTopNodes[0][origNid] = origNid;  // Use original nodes
            }
        }
    }

    // Create offset layers with per-node directions AND per-node thickness
    for (int layer = 1; layer <= numLayers; ++layer) {
        bottomToTopNodes[layer].resize(maxNodeId_ + 10000);

        for (const auto& shell : surface) {
            for (int i = 0; i < 4; ++i) {
                int origNid = shell.nodeIds[i];

                if (bottomToTopNodes[layer][origNid] == 0) {
                    int newNid = bumpId(maxNodeId_, "절점 번호");
                    Vector3D origPos = getNodePosition(origNid);

                    // Get THIS node's direction
                    Vector3D nodeDirection = Vector3D(0, 0, 1);  // Default
                    auto itDir = perNodeDirections.find(origNid);
                    if (itDir != perNodeDirections.end()) {
                        nodeDirection = itDir->second;
                    }

                    // Get THIS node's thickness
                    double nodeThickness = 1.0;  // Default
                    auto itThick = perNodeThickness.find(origNid);
                    if (itThick != perNodeThickness.end()) {
                        nodeThickness = itThick->second;
                    }

                    double layerThickness = nodeThickness / numLayers;
                    Vector3D newPos = origPos + nodeDirection * (layerThickness * layer);

                    AddedNode an;
                    an.id = newNid;
                    an.x = newPos.x;
                    an.y = newPos.y;
                    an.z = newPos.z;
                    addedNodes_.push_back(an);

                    bottomToTopNodes[layer][origNid] = newNid;
                }
            }
        }
    }

    // Create solid elements (same as standard version)
    for (const auto& shell : surface) {
        // Check average per-node direction against shell normal
        Vector3D shellNormal = computeElementNormal(shell);
        Vector3D avgDirection(0, 0, 0);
        int dirCount = 0;
        for (int i = 0; i < 4; ++i) {
            auto it = perNodeDirections.find(shell.nodeIds[i]);
            if (it != perNodeDirections.end()) {
                avgDirection = avgDirection + it->second;
                dirCount++;
            }
        }
        if (dirCount > 0) {
            avgDirection = avgDirection * (1.0 / dirCount);
        }
        double alignment = shellNormal.x * avgDirection.x +
                          shellNormal.y * avgDirection.y +
                          shellNormal.z * avgDirection.z;

        // If average direction is opposite to normal (alignment < 0), flip winding
        bool flipWinding = (alignment < 0.0);

        for (int layer = 0; layer < numLayers; ++layer) {
            AddedElement elem;
            elem.id = bumpId(maxElementId_, "요소 번호");
            elem.pid = newPid;
            elem.type = ElementType::HEX8;

            if (!flipWinding) {
                // Normal case
                for (int i = 0; i < 4; ++i) {
                    int origNid = shell.nodeIds[i];
                    elem.nodeIds[i] = bottomToTopNodes[layer][origNid];
                }

                for (int i = 0; i < 4; ++i) {
                    int origNid = shell.nodeIds[i];
                    elem.nodeIds[i+4] = bottomToTopNodes[layer+1][origNid];
                }
            } else {
                // Flipped case
                elem.nodeIds[0] = bottomToTopNodes[layer+1][shell.nodeIds[0]];
                elem.nodeIds[1] = bottomToTopNodes[layer+1][shell.nodeIds[3]];
                elem.nodeIds[2] = bottomToTopNodes[layer+1][shell.nodeIds[2]];
                elem.nodeIds[3] = bottomToTopNodes[layer+1][shell.nodeIds[1]];

                elem.nodeIds[4] = bottomToTopNodes[layer][shell.nodeIds[0]];
                elem.nodeIds[5] = bottomToTopNodes[layer][shell.nodeIds[3]];
                elem.nodeIds[6] = bottomToTopNodes[layer][shell.nodeIds[2]];
                elem.nodeIds[7] = bottomToTopNodes[layer][shell.nodeIds[1]];
            }

            // Handle TRIA3
            if (isTria3(shell)) {
                elem.nodeIds[3] = elem.nodeIds[2];
                elem.nodeIds[7] = elem.nodeIds[6];
            }

            uprightHex(elem);   // 짐작이 아니라 **재서** 바로 세운다
            addedElements_.push_back(elem);
        }
    }

    std::cout << "[INFO] Created " << addedElements_.size()
              << " solid elements in " << numLayers << " layers (local normals + variable thickness)\n";
}

// ========== PHASE 6: HELPER METHODS ==========

std::string ModelAssembler::formatPartBlock(int pid, int secid, int mid, const std::string& title) {
    std::ostringstream oss;
    oss << "*PART\n";
    oss << title << "\n";
    oss << std::setw(10) << pid
        << std::setw(10) << secid
        << std::setw(10) << mid << "\n";
    return oss.str();
}

std::string ModelAssembler::formatCzmSectionBlock(int secid) {
    std::ostringstream oss;
    oss << "*SECTION_SOLID\n";
    oss << "$#   secid    elform       aet\n";
    oss << std::setw(10) << secid
        << std::setw(10) << 20  // ELFORM=20 (zero-thickness cohesive)
        << "\n";
    oss << "$ Zero-thickness cohesive - duplicate nodes at same position\n";
    return oss.str();
}

void ModelAssembler::insertMaterialCard(const std::string& materialCard, int actualMid) {
    addedKeywordBlocks_.push_back(matCardAssignMid(materialCard, actualMid));
    std::cout << "[INFO] Inserted material card with MID=" << actualMid << "\n";
}

void ModelAssembler::createPartKeyword(int pid, int secid, int mid, const std::string& title) {
    std::ostringstream oss;
    oss << "*PART\n";
    oss << title << "\n";
    oss << std::setw(10) << pid
        << std::setw(10) << secid
        << std::setw(10) << mid << "\n";
    addedKeywordBlocks_.push_back(oss.str());
}

void ModelAssembler::createSectionSolid(int secid, int elform) {
    std::ostringstream oss;
    oss << "*SECTION_SOLID\n";
    oss << "$#   secid    elform       aet\n";
    oss << std::setw(10) << secid
        << std::setw(10) << elform  // 기본 1(constant stress solid) · 2차 offset 은 23(20 절점 육면체 · 2026-12-04)
        << "\n";
    addedKeywordBlocks_.push_back(oss.str());
}

// `*SECTION_TSHELL` 은 Card 1 하나다(SECID ELFORM SHRF NIP PROPT QR ICOMP TSHEAR) — Card 2 는 ICOMP=1 일 때의
// 각도 카드이고 **두께 카드가 없다**(두께는 아랫면·윗면 절점이 정한다). 예전에는 셸 섹션처럼 T1~T4 줄을 붙여
// ICOMP=0 인 리더가 그 줄을 **새 섹션 세트**로 읽게 됐고, ELFORM 16 을 썼다 — TSHELL 의 정식은 1·2·3·5·6·7 뿐이다
// (Vol_I 229437-229500). restack 의 TSHELL 층과 같은 꼴(SECID·ELFORM, 나머지는 매뉴얼 기본값)로 쓴다.
void ModelAssembler::createSectionTShell(int secid, int elform) {
    std::ostringstream oss;
    oss << "*SECTION_TSHELL\n";
    oss << "$#   secid    elform\n";
    oss << std::setw(10) << secid << std::setw(10) << elform << "\n";
    addedKeywordBlocks_.push_back(oss.str());
}

void ModelAssembler::createSectionShell(int secid, double thickness) {
    std::ostringstream oss;
    oss << "*SECTION_SHELL\n";
    oss << "$#   secid    elform      shrf       nip     propt   qr/irid     icomp     setyp\n";
    oss << std::setw(10) << secid
        << std::setw(10) << 2  // ELFORM=2 (fully integrated QUAD)
        << std::setw(10) << 0.0
        << std::setw(10) << 3
        << "\n";
    oss << "$#      t1        t2        t3        t4      nloc     marea      idof    edgset\n";
    oss << std::scientific << std::setprecision(3);
    oss << std::setw(10) << thickness
        << std::setw(10) << thickness
        << std::setw(10) << thickness
        << std::setw(10) << thickness
        << "\n";
    addedKeywordBlocks_.push_back(oss.str());
}

Vector3D ModelAssembler::computeShellNormal(const ShellElement& shell) {
    // Same as computeElementNormal
    return computeElementNormal(shell);
}

// ========== PHASE 8: TSHELL EXTRUDE ==========

void ModelAssembler::extrudeToTShell(const std::vector<ShellElement>& surface,
                                    const Vector3D& direction,
                                    double thickness, int numLayers,
                                    int newPid, int newSecid) {
    double layerThickness = thickness / numLayers;

    std::cout << "[INFO] Extruding to TSHELL: " << numLayers
              << " layers, thickness=" << layerThickness << " mm each\n";

    // Create offset node layers — 0층은 **원본 면 절점 그대로**다(솔리드 압출과 같다 · tied = 공유).
    // 예전에는 0층부터 새 절점을 만들어 층이 원본 면에서 떨어져 있었다(같은 자리의 겹친 절점).
    std::map<int, std::vector<int>> nodeLayerMap;

    for (const auto& shell : surface) {
        for (int nid : shell.nodeIds) {
            if (nid <= 0) continue;
            if (nodeLayerMap.count(nid)) continue;

            Vector3D basePos = getNodePosition(nid);
            std::vector<int> layerNodes{nid};

            for (int layer = 1; layer <= numLayers; ++layer) {
                int newNid = bumpId(maxNodeId_, "절점 번호");
                Vector3D offsetPos = basePos + direction * (layer * layerThickness);

                AddedNode an;
                an.id = newNid;
                an.x = offsetPos.x;
                an.y = offsetPos.y;
                an.z = offsetPos.z;
                addedNodes_.push_back(an);
                layerNodes.push_back(newNid);
            }

            nodeLayerMap[nid] = layerNodes;
        }
    }

    // Create TSHELL elements — 8절점 `*ELEMENT_TSHELL` 로 쓴다(restack 의 TSHELL 층과 같은 길).
    // 예전에는 셸 목록에 넣어 **4절점 `*ELEMENT_SHELL`** 로 나갔다 — 윗면 절점 넷이 빠지고 `*SECTION_TSHELL`
    // 파트를 셸 요소가 썼다(커밋된 예제 `03_tshell_result.k` 가 그 꼴이었다). 삼각 바닥은 매뉴얼의 쐐기 꼴
    // n1,n2,n3,n3,n4,n5,n6,n6 이다(`*ELEMENT_TSHELL` Remark 「Orientation」) — 예전에는 뒤 두 칸이 0 이었다.
    size_t created = 0;
    for (const auto& shell : surface) {
        const bool isTria = isTria3(shell);
        for (int layer = 0; layer < numLayers; ++layer) {
            auto bot = [&](int k) { return nodeLayerMap[shell.nodeIds[k]][layer]; };
            auto top = [&](int k) { return nodeLayerMap[shell.nodeIds[k]][layer + 1]; };
            AddedElement ae;
            ae.id = bumpId(maxElementId_, "요소 번호");
            ae.pid = newPid;
            ae.isTshell = true;
            if (isTria) {
                ae.type = ElementType::PENTA6;
                ae.nodeIds = {bot(0), bot(1), bot(2), bot(2), top(0), top(1), top(2), top(2)};
            } else {
                ae.type = ElementType::HEX8;
                ae.nodeIds = {bot(0), bot(1), bot(2), bot(3), top(0), top(1), top(2), top(3)};
            }
            addedElements_.push_back(ae);
            ++created;
        }
    }

    std::cout << "[INFO] Created " << created << " TSHELL elements\n";
}

// ========== PHASE 9: SHELL OFFSET ==========

void ModelAssembler::createOffsetShell(const std::vector<ShellElement>& surface,
                                      const Vector3D& direction,
                                      double offset,
                                      int newPid, int newSecid,
                                      double shellThickness) {
    std::cout << "[INFO] Creating offset shell at distance=" << offset
              << " mm, thickness=" << shellThickness << " mm\n";

    // Create new nodes at offset position
    std::map<int, int> oldToNewNode;

    for (const auto& shell : surface) {
        for (int nid : shell.nodeIds) {
            if (nid <= 0) continue;
            if (oldToNewNode.count(nid)) continue;

            Vector3D basePos = getNodePosition(nid);
            Vector3D offsetPos = basePos + direction * offset;

            int newNid = bumpId(maxNodeId_, "절점 번호");
            AddedNode an;
            an.id = newNid;
            an.x = offsetPos.x;
            an.y = offsetPos.y;
            an.z = offsetPos.z;
            addedNodes_.push_back(an);
            oldToNewNode[nid] = newNid;
        }
    }

    // Create shell elements
    for (const auto& shell : surface) {
        AddedShellElement newShell;
        newShell.id = bumpId(maxElementId_, "요소 번호");
        newShell.pid = newPid;
        newShell.elform = 2;  // Standard QUAD4/TRIA3

        for (size_t i = 0; i < 4; ++i) {
            if (shell.nodeIds[i] > 0) {
                newShell.nodeIds[i] = oldToNewNode[shell.nodeIds[i]];
            } else {
                newShell.nodeIds[i] = 0;
            }
        }
        // Initialize remaining nodes for TSHELL compatibility
        for (size_t i = 4; i < 8; ++i) {
            newShell.nodeIds[i] = 0;
        }

        addedShellElements_.push_back(newShell);
    }

    std::cout << "[INFO] Created " << oldToNewNode.size() << " nodes, "
              << addedShellElements_.size() << " shell elements\n";
}

// ========== PHASE 11: CONNECTION MODES ==========

void ModelAssembler::applyConnectionTied(
    const std::vector<ShellElement>& sourceSurface,
    const std::vector<AddedElement>& offsetElements) {
    // Already implemented - tied mode is default behavior
    // Source surface nodes are directly used as offset layer bottom nodes
    std::cout << "[INFO] Connection mode: tied (node sharing)\n";
}

void ModelAssembler::applyConnectionCZM(
    const std::vector<ShellElement>& sourceSurface,
    std::vector<AddedElement>& offsetElements,
    const OffsetOperation& op) {

    int czmPid = op.czmPartId > 0 ? op.czmPartId : bumpId(maxPartId_, "파트 번호");
    int czmSecid = czmPid;
    int czmMid = op.czmMid > 0 ? op.czmMid : bumpId(maxMaterialId_, "재질 번호");

    std::cout << "[INFO] Connection mode: czm (cohesive elements, PID=" << czmPid << ")\n";

    // 1. Duplicate nodes for source surface
    std::map<int, int> origNodeToDupNode;
    for (const auto& shell : sourceSurface) {
        for (int i = 0; i < 4; ++i) {
            int nid = shell.nodeIds[i];
            if (nid <= 0) continue;
            if (origNodeToDupNode.find(nid) == origNodeToDupNode.end()) {
                int newNid = bumpId(maxNodeId_, "절점 번호");
                Vector3D pos = getNodePosition(nid);

                AddedNode an;
                an.id = newNid;
                an.x = pos.x;
                an.y = pos.y;
                an.z = pos.z;
                addedNodes_.push_back(an);

                origNodeToDupNode[nid] = newNid;
            }
        }
    }

    // 2. Replace offset layer bottom nodes with duplicates
    for (auto& elem : offsetElements) {
        for (int i = 0; i < 4; ++i) {
            if (origNodeToDupNode.find(elem.nodeIds[i]) != origNodeToDupNode.end()) {
                elem.nodeIds[i] = origNodeToDupNode[elem.nodeIds[i]];
            }
        }
    }

    // 3. Create cohesive elements
    for (const auto& shell : sourceSurface) {
        AddedElement cohElem;
        cohElem.id = bumpId(maxElementId_, "요소 번호");
        cohElem.pid = czmPid;
        cohElem.type = ElementType::HEX8;

        // Bottom face: original nodes
        cohElem.nodeIds[0] = shell.nodeIds[0];
        cohElem.nodeIds[1] = shell.nodeIds[1];
        cohElem.nodeIds[2] = shell.nodeIds[2];
        cohElem.nodeIds[3] = shell.nodeIds[3];

        // Top face: duplicate nodes
        cohElem.nodeIds[4] = origNodeToDupNode[shell.nodeIds[0]];
        cohElem.nodeIds[5] = origNodeToDupNode[shell.nodeIds[1]];
        cohElem.nodeIds[6] = origNodeToDupNode[shell.nodeIds[2]];
        cohElem.nodeIds[7] = origNodeToDupNode[shell.nodeIds[3]];

        addedElements_.push_back(cohElem);
    }

    // 4. CZM keywords
    std::string partBlock = formatPartBlock(czmPid, czmSecid, czmMid, "CZM_Layer");
    std::string sectionBlock = formatCzmSectionBlock(czmSecid);
    std::string materialBlock = matCardAssignMid(op.czmMaterialCard, czmMid);

    addedKeywordBlocks_.push_back(partBlock);
    addedKeywordBlocks_.push_back(sectionBlock);
    addedKeywordBlocks_.push_back(materialBlock);

    std::cout << "[INFO] Created " << sourceSurface.size() << " CZM elements\n";
}

void ModelAssembler::applyConnectionContact(
    const std::vector<ShellElement>& sourceSurface,
    std::vector<AddedElement>& offsetElements,
    int sourcePid, int newPid) {

    std::cout << "[INFO] Connection mode: contact (separate nodes)\n";

    // Duplicate nodes for offset layer bottom
    std::map<int, int> origNodeToNewNode;

    for (auto& elem : offsetElements) {
        for (int i = 0; i < 4; ++i) {
            int origNid = elem.nodeIds[i];

            if (origNodeToNewNode.find(origNid) == origNodeToNewNode.end()) {
                int newNid = bumpId(maxNodeId_, "절점 번호");
                Vector3D pos = getNodePosition(origNid);

                AddedNode an;
                an.id = newNid;
                an.x = pos.x;
                an.y = pos.y;
                an.z = pos.z;
                addedNodes_.push_back(an);

                origNodeToNewNode[origNid] = newNid;
            }

            elem.nodeIds[i] = origNodeToNewNode[origNid];
        }
    }

    // Add contact hint
    std::ostringstream contactHint;
    contactHint << "$\n"
                << "$ ==================== CONTACT DEFINITION REQUIRED ====================\n"
                << "$ The offset layer uses connection_mode: contact\n"
                << "$ Add contact definition manually, for example:\n"
                << "$\n"
                << "$ *CONTACT_AUTOMATIC_SURFACE_TO_SURFACE\n"
                << "$ $#     cid                                                         title\n"
                << "$       999                                          Offset_Contact_Auto\n"
                << "$ $#    ssid      msid     sstyp     mstyp    sboxid    mboxid       spr       mpr\n"
                << "$  " << std::setw(8) << sourcePid
                << std::setw(10) << newPid
                << "         2         2         0         0         0         0\n"
                << "$ $#      fs        fd        dc        vc       vdc    penchk        bt        dt\n"
                << "$      0.00      0.00      0.00      0.00      0.00         0      0.00  1.00E+20\n"
                << "$ ======================================================================\n"
                << "$\n";

    addedKeywordBlocks_.push_back(contactHint.str());

    std::cout << "[INFO] Created " << origNodeToNewNode.size() << " duplicate nodes\n";
}

// ========== MULTI-MATERIAL OFFSET ==========

bool ModelAssembler::applyMultiMaterialOffset(const OffsetOperation& op, double E, double nu) {
    std::cout << "[INFO] Multi-material offset with " << op.materialCards.size() << " layers\n";

    // Multi-material offset: each layer gets a different material
    // Strategy: Create each layer sequentially with numLayers=1
    int numLayers = static_cast<int>(op.materialCards.size());
    double layerThickness = op.thickness / numLayers;

    int previousLayerPid = op.sourcePid;  // Track previous layer's PID
    offsetTopSurface_.clear();            // 둘째 층부터 쓸 앞 층 윗면(applyOffset 이 층마다 채운다)

    for (int layerIdx = 0; layerIdx < numLayers; ++layerIdx) {
        std::cout << "[INFO] Creating layer " << (layerIdx + 1) << "/" << numLayers << "\n";

        // Create modified operation for this layer
        OffsetOperation layerOp = op;
        layerOp.thickness = layerThickness;
        layerOp.numLayers = 1;
        layerOp.materialCard = op.materialCards[layerIdx];
        layerOp.materialCards.clear();  // Prevent recursion

        // For first layer, use original source
        // For subsequent layers, use previous layer's top surface as source
        layerOp.sourcePid = previousLayerPid;

        // Auto-assign IDs for this layer
        if (layerIdx == 0) {
            // First layer uses specified IDs or auto
            layerOp.newPid = (op.newPid > 0) ? op.newPid : (bumpId(maxPartId_, "파트 번호"));
            layerOp.newSecid = (op.newSecid > 0) ? op.newSecid : (bumpId(maxSectionId_, "섹션 번호"));
            layerOp.newMid = (op.newMid > 0) ? op.newMid : (bumpId(maxMaterialId_, "재질 번호"));
        } else {
            // Subsequent layers always auto-increment
            layerOp.newPid = bumpId(maxPartId_, "파트 번호");
            layerOp.newSecid = bumpId(maxSectionId_, "섹션 번호");
            layerOp.newMid = bumpId(maxMaterialId_, "재질 번호");
        }

        // Apply single-layer offset — 둘째 층부터는 첫 층이 정한 방향을 물려받는다(applyOffset 의 inheritOffsetDir_)
        inheritOffsetDir_ = (layerIdx > 0);
        bool success = applyOffset(layerOp, E, nu);
        inheritOffsetDir_ = false;
        if (!success) {
            return false;
        }

        // Update previous layer PID for next iteration
        previousLayerPid = layerOp.newPid;
    }

    offsetTopSurface_.clear();
    std::cout << "[INFO] Multi-material offset completed: " << numLayers << " layers\n";
    return true;
}

// ========== PHASE 12: DUAL OFFSET PRESTRESS ==========

bool ModelAssembler::applyDualOffsetPrestress(const OffsetOperation& op, double E, double nu) {
    std::cout << "[INFO] Applying dual offset prestress mode\n";
    std::cout << "[INFO] Inner offset: " << op.innerOffset
              << " mm, Outer offset: " << op.outerOffset << " mm\n";

    // 1. Validation
    bool foundPid = false;
    for (const auto& pair : baseMesh_.getElements()) {
        if (pair.second.partId == op.sourcePid) {
            foundPid = true;
            break;
        }
    }
    if (!foundPid) {
        errorMessage_ = "Source PID " + std::to_string(op.sourcePid) + " not found";
        return false;
    }

    // 2. Auto-assign IDs
    int actualPid = (op.newPid > 0) ? op.newPid : (bumpId(maxPartId_, "파트 번호"));
    int actualSecid = (op.newSecid > 0) ? op.newSecid : (bumpId(maxSectionId_, "섹션 번호"));
    int actualMid = (op.newMid > 0) ? op.newMid : (bumpId(maxMaterialId_, "재질 번호"));

    // 3. Extract source surface
    std::vector<ShellElement> sourceSurface;
    extractSourceSurface(op.sourcePid, sourceSurface);

    if (sourceSurface.empty()) {
        errorMessage_ = "No surface elements found in source PID "
                       + std::to_string(op.sourcePid);
        return false;
    }

    Vector3D outwardDir = computeAverageNormal(sourceSurface);

    // 4. Connection mode - create duplicate nodes at inner offset position
    std::map<int, int> origToBottomNode;
    std::map<int, Vector3D> deformedPositions;

    if (op.connectionMode == "czm" || op.connectionMode == "contact") {
        // Duplicate nodes at inner offset (deformed state)
        for (const auto& shell : sourceSurface) {
            for (int i = 0; i < 4; ++i) {
                int origNid = shell.nodeIds[i];
                if (origNid <= 0) continue;
                if (origToBottomNode.find(origNid) == origToBottomNode.end()) {
                    int newNid = bumpId(maxNodeId_, "절점 번호");
                    Vector3D origPos = getNodePosition(origNid);
                    Vector3D normal = computeShellNormal(shell);

                    // Deformed position (inner offset)
                    Vector3D innerPos = origPos + normal * op.innerOffset;

                    AddedNode an;
                    an.id = newNid;
                    an.x = innerPos.x;
                    an.y = innerPos.y;
                    an.z = innerPos.z;
                    addedNodes_.push_back(an);

                    origToBottomNode[origNid] = newNid;
                    deformedPositions[newNid] = innerPos;
                }
            }
        }
    } else {
        // Tied: Use original nodes directly
        for (const auto& shell : sourceSurface) {
            for (int i = 0; i < 4; ++i) {
                int origNid = shell.nodeIds[i];
                if (origNid <= 0) continue;
                if (origToBottomNode.find(origNid) == origToBottomNode.end()) {
                    Vector3D origPos = getNodePosition(origNid);
                    Vector3D normal = computeShellNormal(shell);

                    origToBottomNode[origNid] = origNid;  // Identity
                    deformedPositions[origNid] = origPos + normal * op.innerOffset;
                }
            }
        }
    }

    // 5. Update surface to use bottom nodes
    std::vector<ShellElement> modifiedSurface = sourceSurface;
    for (auto& shell : modifiedSurface) {
        for (int i = 0; i < 4; ++i) {
            if (shell.nodeIds[i] > 0) {
                shell.nodeIds[i] = origToBottomNode[shell.nodeIds[i]];
            }
        }
    }

    // 6. Extrude to reference (outer) configuration
    std::vector<AddedElement> refElements;
    double thickness = op.outerOffset - op.innerOffset;
    extrudeToSolid(modifiedSurface, outwardDir, thickness,
                   op.numLayers, actualPid, actualSecid, refElements);

    // 7. Calculate prestress
    MaterialModel mat = MaterialModel::isotropicElastic(E, nu);
    calculateDualOffsetPrestress(refElements, deformedPositions, mat);

    // 8. Add elements to accumulator
    for (auto& elem : refElements) {
        addedElements_.push_back(elem);
    }

    // 9. Create CZM/Contact
    if (op.connectionMode == "czm") {
        createCzmElementsForDualOffset(sourceSurface, origToBottomNode, op);
    } else if (op.connectionMode == "contact") {
        addContactHint(op.sourcePid, actualPid);
    }

    // 10. Create keywords
    createPartKeyword(actualPid, actualSecid, actualMid, op.partTitle);
    createSectionSolid(actualSecid);
    if (!op.materialCard.empty()) {
        insertMaterialCard(op.materialCard, actualMid);
    }

    std::cout << "[INFO] Dual offset prestress completed\n";
    return true;
}

void ModelAssembler::calculateDualOffsetPrestress(
    const std::vector<AddedElement>& refElements,
    const std::map<int, Vector3D>& deformedPositions,
    const MaterialModel& mat) {

    std::cout << "[INFO] Calculating dual offset prestress...\n";

    for (const auto& elem : refElements) {
        // Reference (outer) positions
        Vector3D refNodes[8];
        for (int i = 0; i < 8; ++i) {
            refNodes[i] = getNodePosition(elem.nodeIds[i]);
        }

        // Deformed (inner) positions
        Vector3D defNodes[8];
        for (int i = 0; i < 4; ++i) {
            // Bottom face: deformed positions
            auto it = deformedPositions.find(elem.nodeIds[i]);
            if (it != deformedPositions.end()) {
                defNodes[i] = it->second;
            } else {
                defNodes[i] = refNodes[i];  // Fallback
            }
        }
        for (int i = 4; i < 8; ++i) {
            // Top face: proportional deformation
            int bottomIdx = i - 4;
            Vector3D displacement = defNodes[bottomIdx] - refNodes[bottomIdx];
            defNodes[i] = refNodes[i] + displacement;
        }

        // Full 3D strain calculation
        // Reference configuration vectors
        Vector3D dr_ref = (refNodes[1] - refNodes[0] + refNodes[2] - refNodes[3] +
                          refNodes[5] - refNodes[4] + refNodes[6] - refNodes[7]) * 0.125;
        Vector3D ds_ref = (refNodes[3] - refNodes[0] + refNodes[2] - refNodes[1] +
                          refNodes[7] - refNodes[4] + refNodes[6] - refNodes[5]) * 0.125;
        Vector3D dt_ref = (refNodes[4] - refNodes[0] + refNodes[5] - refNodes[1] +
                          refNodes[6] - refNodes[2] + refNodes[7] - refNodes[3]) * 0.125;

        // Deformed configuration vectors
        Vector3D dr_def = (defNodes[1] - defNodes[0] + defNodes[2] - defNodes[3] +
                          defNodes[5] - defNodes[4] + defNodes[6] - defNodes[7]) * 0.125;
        Vector3D ds_def = (defNodes[3] - defNodes[0] + defNodes[2] - defNodes[1] +
                          defNodes[7] - defNodes[4] + defNodes[6] - defNodes[5]) * 0.125;
        Vector3D dt_def = (defNodes[4] - defNodes[0] + defNodes[5] - defNodes[1] +
                          defNodes[6] - defNodes[2] + defNodes[7] - defNodes[3]) * 0.125;

        // Metric tensor (small strain approximation)
        double eps_xx = 0.5 * (dr_def.dot(dr_def) / dr_ref.dot(dr_ref) - 1.0);
        double eps_yy = 0.5 * (ds_def.dot(ds_def) / ds_ref.dot(ds_ref) - 1.0);
        double eps_zz = 0.5 * (dt_def.dot(dt_def) / dt_ref.dot(dt_ref) - 1.0);

        double dr_mag = dr_ref.magnitude();
        double ds_mag = ds_ref.magnitude();
        double dt_mag = dt_ref.magnitude();

        double eps_xy = 0.5 * (dr_def.dot(ds_def) / (dr_mag * ds_mag) -
                               dr_ref.dot(ds_ref) / (dr_mag * ds_mag));
        double eps_yz = 0.5 * (ds_def.dot(dt_def) / (ds_mag * dt_mag) -
                               ds_ref.dot(dt_ref) / (ds_mag * dt_mag));
        double eps_xz = 0.5 * (dr_def.dot(dt_def) / (dr_mag * dt_mag) -
                               dr_ref.dot(dt_ref) / (dr_mag * dt_mag));

        // Convert strain to stress
        StrainTensor strain;
        strain.xx = eps_xx;
        strain.yy = eps_yy;
        strain.zz = eps_zz;
        strain.xy = eps_xy;
        strain.yz = eps_yz;
        strain.xz = eps_xz;
        StressTensor stress = mat.computeStress(strain);

        // Store result
        ElementResult er;
        er.isValid = true;
        er.elementId = elem.id;
        er.isShell = false;
        er.stress = stress;
        er.vonMisesStress = stress.vonMises();

        accumulatedResults_.push_back(er);
    }

    std::cout << "[INFO] Prestress calculated for " << refElements.size() << " elements\n";
}

void ModelAssembler::createCzmElementsForDualOffset(
    const std::vector<ShellElement>& sourceSurface,
    const std::map<int, int>& origToBottomNode,
    const OffsetOperation& op) {

    int czmPid = op.czmPartId > 0 ? op.czmPartId : bumpId(maxPartId_, "파트 번호");
    int czmSecid = czmPid;
    int czmMid = bumpId(maxMaterialId_, "재질 번호");

    std::cout << "[INFO] Creating CZM elements for dual offset (PID=" << czmPid << ")\n";

    // Create cohesive elements
    for (const auto& shell : sourceSurface) {
        AddedElement cohElem;
        cohElem.id = bumpId(maxElementId_, "요소 번호");
        cohElem.pid = czmPid;
        cohElem.type = ElementType::HEX8;

        // Bottom face: original nodes
        cohElem.nodeIds[0] = shell.nodeIds[0];
        cohElem.nodeIds[1] = shell.nodeIds[1];
        cohElem.nodeIds[2] = shell.nodeIds[2];
        cohElem.nodeIds[3] = shell.nodeIds[3];

        // Top face: duplicated nodes
        auto it0 = origToBottomNode.find(shell.nodeIds[0]);
        auto it1 = origToBottomNode.find(shell.nodeIds[1]);
        auto it2 = origToBottomNode.find(shell.nodeIds[2]);
        auto it3 = origToBottomNode.find(shell.nodeIds[3]);

        cohElem.nodeIds[4] = (it0 != origToBottomNode.end()) ? it0->second : shell.nodeIds[0];
        cohElem.nodeIds[5] = (it1 != origToBottomNode.end()) ? it1->second : shell.nodeIds[1];
        cohElem.nodeIds[6] = (it2 != origToBottomNode.end()) ? it2->second : shell.nodeIds[2];
        cohElem.nodeIds[7] = (it3 != origToBottomNode.end()) ? it3->second : shell.nodeIds[3];

        addedElements_.push_back(cohElem);
    }

    // CZM keywords
    std::string partBlock = formatPartBlock(czmPid, czmSecid, czmMid, "CZM_DualOffset");
    std::string sectionBlock = formatCzmSectionBlock(czmSecid);
    std::string materialBlock = matCardAssignMid(op.czmMaterialCard, czmMid);

    addedKeywordBlocks_.push_back(partBlock);
    addedKeywordBlocks_.push_back(sectionBlock);
    addedKeywordBlocks_.push_back(materialBlock);

    std::cout << "[INFO] Created " << sourceSurface.size()
              << " CZM elements for dual offset\n";
}

void ModelAssembler::addContactHint(int sourcePid, int offsetPid) {
    std::ostringstream contactHint;
    contactHint << "$\n"
                << "$ ==================== CONTACT DEFINITION REQUIRED ====================\n"
                << "$ Dual offset prestress with contact mode\n"
                << "$ Add contact definition manually:\n"
                << "$\n"
                << "$ *CONTACT_AUTOMATIC_SURFACE_TO_SURFACE\n"
                << "$ $#     cid                                                         title\n"
                << "$       999                                    DualOffset_Contact_Auto\n"
                << "$ $#    ssid      msid     sstyp     mstyp    sboxid    mboxid       spr       mpr\n"
                << "$  " << std::setw(8) << sourcePid
                << std::setw(10) << offsetPid
                << "         2         2         0         0         0         0\n"
                << "$ $#      fs        fd        dc        vc       vdc    penchk        bt        dt\n"
                << "$      0.00      0.00      0.00      0.00      0.00         0      0.00  1.00E+20\n"
                << "$ ======================================================================\n"
                << "$\n";

    addedKeywordBlocks_.push_back(contactHint.str());
}

// ============================================================
//  applyMatswap helpers (anonymous namespace - internal only)
// ============================================================
namespace {

static std::string mw_trim(const std::string& s) {
    size_t a = 0, b = s.size();
    while (a < b && std::isspace((unsigned char)s[a])) ++a;
    while (b > a && std::isspace((unsigned char)s[b-1])) --b;
    return s.substr(a, b - a);
}
// 10 칸 카드를 칸으로 — LONG(20 칸) 덱의 카드는 `w` 20 으로 준다(2026-11-22 · 예전엔 늘 10 으로 읽어 「PID 1 not found」 로 멈췄다)
static std::vector<std::string> mw_tok10(const std::string& line, int w = 10) {
    std::vector<std::string> v;
    for (size_t i = 0; i < line.size(); i += (size_t)w)
        v.push_back(mw_trim(line.substr(i, std::min((size_t)w, line.size()-i))));
    return v;
}
// 모델 덱 줄의 10 칸 카드 폭 — 첫 `*KEYWORD` 카드가 LONG 이면 20. 인클루드 파일(머리 없음)은 주 덱의 폭을 넘겨받는다
static int mw_cardW(const std::vector<std::string>& lines, int given) {
    if (given > 0) return given;
    return deckFieldWidth(lines) >= 20 ? 20 : 10;
}
static std::string mw_upper(std::string s) {
    for (auto& c : s) c = (char)std::toupper((unsigned char)c);
    return s;
}
static std::string mw_idType(const std::string& name) {
    std::string u = mw_upper(name);
    if (u.size() >= 5 && u.substr(0,5) == "SECID") return "SECID";
    if (u.size() >= 4 && u.substr(0,4) == "HGID")  return "HGID";
    if (u.size() >= 4 && u.substr(0,4) == "LCID")  return "LCID";
    if (u.size() >= 3 && u.substr(0,3) == "MID")   return "MID";
    if (u.size() >= 3 && u.substr(0,3) == "PID")   return "PID";
    return "";
}

struct MwParam { char type; std::string name; int ivalue; };
struct MwBundle {
    std::vector<MwParam>    params;
    std::vector<std::string> cards;
    int bundlePid=0, bundleSecid=0, bundleMid=0, bundleHgid=0;
};
struct MwPartInfo { int pid=0,secid=0,mid=0,hgid=0,dataLine=-1; };

static int mw_resolveInt(const std::string& tok, const std::vector<MwParam>& params) {
    if (!tok.empty() && tok[0]=='&') {
        std::string nm = mw_upper(tok.substr(1));
        for (const auto& p : params) if (mw_upper(p.name)==nm) return p.ivalue;
        return 0;
    }
    try { return std::stoi(tok); } catch(...){ return 0; }
}

static MwBundle mw_parseBundle(const std::string& path) {
    MwBundle bnd;
    std::ifstream f(path);
    if (!f.is_open()) throw std::runtime_error("Cannot open bundle: " + path);
    yamlSkipBOM(f);   // 맨 앞 BOM 은 건너뛴다 — 안 떼면 첫 `*PARAMETER` 가 키워드로 안 읽혀 번들 값이 통째로 빠진다
    enum Sec { OTHER, PARAM, PART } sec = OTHER;
    bool partTitle=false, partData=false;
    std::string ln;
    while (std::getline(f, ln)) {
        if (!ln.empty() && ln.back()=='\r') ln.pop_back();
        std::string tr = mw_trim(ln);
        if (tr.empty()) { if (sec==OTHER) bnd.cards.push_back(ln); continue; }
        if (KooRemapper::deckscan::isKeywordLine(ln)) {   // 1열 규칙(리더와 같다 — 들여 쓴 `*` 줄은 데이터 · 3차 6판)
            std::string up = mw_upper(tr);
            if (up=="*PARAMETER" || up.rfind("*PARAMETER_",0)==0)
                { sec=PARAM; continue; }
            if (up=="*PART")
                { sec=PART; partTitle=false; partData=false; continue; }
            if (up=="*END") { sec=OTHER; continue; }
            sec=OTHER;
            bnd.cards.push_back(ln);
            continue;
        }
        if (tr[0]=='$') { if (sec==OTHER) bnd.cards.push_back(ln); continue; }
        if (sec==PARAM) {
            auto toks = mw_tok10(ln);
            for (size_t i=0; i+1<toks.size(); i+=2) {
                const auto& nf = toks[i];
                if (nf.size()<2) continue;
                MwParam p;
                p.type = (char)std::toupper((unsigned char)nf[0]);
                p.name = mw_trim(nf.substr(1));
                p.ivalue = 0;
                if (p.name.empty()) continue;
                try {
                    if      (p.type=='I') p.ivalue = std::stoi(toks[i+1]);
                    else if (p.type=='R') p.ivalue = (int)std::stod(toks[i+1]);
                } catch(...) {}
                bnd.params.push_back(p);
            }
        } else if (sec==PART) {
            if (!partTitle) { partTitle=true; continue; }
            if (!partData) {
                auto toks = mw_tok10(ln);
                // PID SECID MID 3필드만 쓴 PART 도 허용 (EOSID·HGID 생략 = 0)
                if (toks.size()>=3) {
                    bnd.bundlePid   = mw_resolveInt(toks[0], bnd.params);
                    bnd.bundleSecid = mw_resolveInt(toks[1], bnd.params);
                    bnd.bundleMid   = mw_resolveInt(toks[2], bnd.params);
                    if (toks.size()>=5 && !toks[4].empty())
                        bnd.bundleHgid = mw_resolveInt(toks[4], bnd.params);
                }
                partData=true;
            }
        } else {
            bnd.cards.push_back(ln);
        }
    }
    return bnd;
}

static int mw_scanMaxId(const std::vector<std::string>& lines, const std::string& prefix, int cw = 0) {
    cw = mw_cardW(lines, cw);
    int maxId=0;
    bool active=false; bool hasTitle=false; bool titleDone=false;
    for (const auto& ln : lines) {
        std::string tr = mw_trim(ln);
        if (tr.empty()) continue;
        if (KooRemapper::deckscan::isKeywordLine(ln)) {
            std::string up = mw_upper(tr);
            if (up.rfind(mw_upper(prefix),0)==0) {
                active=true;
                hasTitle=(up.find("_TITLE")!=std::string::npos);
                titleDone=!hasTitle;
            } else { active=false; }
            continue;
        }
        if (!active||tr[0]=='$') continue;
        if (!titleDone) { titleDone=true; continue; }
        auto toks = mw_tok10(ln, cw);
        if (!toks.empty()) { try{int id=std::stoi(toks[0]);if(id>maxId)maxId=id;}catch(...){} }
        active=false;
    }
    return maxId;
}

static MwPartInfo mw_getPartInfo(const std::vector<std::string>& lines, int targetPid, int cw = 0) {
    cw = mw_cardW(lines, cw);
    MwPartInfo info;
    bool inPart=false; bool titleDone=false;
    for (int i=0; i<(int)lines.size(); ++i) {
        std::string tr = mw_trim(lines[i]);
        if (tr.empty()) continue;
        if (KooRemapper::deckscan::isKeywordLine(lines[i])) {
            std::string up=mw_upper(tr);
            inPart=(up=="*PART"||up=="*PART_TITLE"); titleDone=false; continue;
        }
        if (!inPart||tr[0]=='$') continue;
        if (!titleDone) { titleDone=true; continue; }
        auto toks = mw_tok10(lines[i], cw);
        // PID SECID MID 3필드만 쓴 PART 도 허용 (generate box 출력 등). EOSID·HGID 생략 = 0
        if (toks.size()>=3) {
            try {
                int pid=std::stoi(toks[0]);
                if (pid==targetPid) {
                    info.pid=pid; info.secid=std::stoi(toks[1]);
                    info.mid=std::stoi(toks[2]);
                    info.hgid=(toks.size()>=5 && !toks[4].empty()) ? std::stoi(toks[4]) : 0;
                    info.dataLine=i; return info;
                }
            } catch(...) {}
        }
        titleDone=false; // ready for next title+data pair in same *PART block
    }
    return info;
}

// Check if an ID is used by any PART whose PID is NOT in excludeSet
static bool mw_isSharedExcludeSet(const std::vector<std::string>& lines,
                                    int fieldIdx, int targetId,
                                    const std::set<int>& excludeSet, int cw = 0) {
    cw = mw_cardW(lines, cw);
    bool inPart=false; bool titleDone=false;
    for (const auto& ln : lines) {
        std::string tr = mw_trim(ln);
        if (tr.empty()) continue;
        if (KooRemapper::deckscan::isKeywordLine(ln)) {
            std::string up=mw_upper(tr);
            inPart=(up=="*PART"||up=="*PART_TITLE"); titleDone=false; continue;
        }
        if (!inPart||tr[0]=='$') continue;
        if (!titleDone) { titleDone=true; continue; }
        auto toks = mw_tok10(ln, cw);
        if ((int)toks.size()>fieldIdx) {
            try {
                int pid=std::stoi(toks[0]);
                if (!excludeSet.count(pid) && std::stoi(toks[fieldIdx])==targetId) return true;
            } catch(...) {}
        }
        titleDone=false; // ready for next title+data pair in same *PART block
    }
    return false;
}

static std::string mw_resolveLine(const std::string& line,
                                   const std::vector<std::pair<std::string,int>>& sortedRemap) {
    std::string r = line;
    for (const auto& kv : sortedRemap) {
        std::string pat = "&" + kv.first;
        int patLen = (int)pat.size();
        std::string val = std::to_string(kv.second);
        std::string repl = ((int)val.size()<=patLen)
            ? std::string(patLen-(int)val.size(),' ')+val : val;
        size_t pos=0;
        while ((pos=r.find(pat,pos))!=std::string::npos) {
            r.replace(pos,patLen,repl); pos+=repl.size();
        }
    }
    return r;
}

static std::string mw_updatePartLine(const std::string& ln, int newSecid, int newMid, int newHgid, int cw = 10) {
    // 칸 자리는 카드 폭으로 — LONG 덱은 20 칸(SECID 20 · MID 40 · HGID 80)
    std::string r = ln;
    while ((int)r.size()<5*cw) r+=' ';
    auto setF = [&](int start, int w, int v) {
        std::string vs=std::to_string(v);
        if ((int)vs.size()>w) vs=vs.substr(vs.size()-w);
        r.replace(start, w, std::string(w-(int)vs.size(),' ')+vs);
    };
    setF(cw,cw,newSecid); setF(2*cw,cw,newMid); setF(4*cw,cw,newHgid);
    return r;
}

static std::vector<int> mw_getAllPartPids(const std::vector<std::string>& lines, int cw = 0) {
    cw = mw_cardW(lines, cw);
    std::vector<int> pids;
    bool inPart=false; bool titleDone=false;
    for (const auto& ln : lines) {
        std::string tr = mw_trim(ln);
        if (tr.empty()) continue;
        if (KooRemapper::deckscan::isKeywordLine(ln)) {
            std::string up=mw_upper(tr);
            inPart=(up=="*PART"||up=="*PART_TITLE"); titleDone=false; continue;
        }
        if (!inPart||tr[0]=='$') continue;
        if (!titleDone) { titleDone=true; continue; }
        auto toks = mw_tok10(ln, cw);
        if (!toks.empty()) { try{ pids.push_back(std::stoi(toks[0])); }catch(...){} }
        titleDone=false; // ready for next title+data pair in same *PART block
    }
    return pids;
}

// Find all PIDs whose MID field (toks[2]) is in targetMids
static std::vector<int> mw_getPidsByMid(const std::vector<std::string>& lines,
                                          const std::set<int>& targetMids, int cw = 0) {
    cw = mw_cardW(lines, cw);
    std::vector<int> pids;
    bool inPart=false; bool titleDone=false;
    for (const auto& ln : lines) {
        std::string tr = mw_trim(ln);
        if (tr.empty()) continue;
        if (KooRemapper::deckscan::isKeywordLine(ln)) {
            std::string up=mw_upper(tr);
            inPart=(up=="*PART"||up=="*PART_TITLE"); titleDone=false; continue;
        }
        if (!inPart||tr[0]=='$') continue;
        if (!titleDone) { titleDone=true; continue; }
        auto toks = mw_tok10(ln, cw);
        if (toks.size()>=3) {
            try {
                int pid=std::stoi(toks[0]);
                int mid=std::stoi(toks[2]);
                if (targetMids.count(mid)) pids.push_back(pid);
            } catch(...) {}
        }
        titleDone=false;
    }
    return pids;
}

} // anonymous namespace (matswap helpers)

// ============================================================
//  ModelAssembler::applyMatswap
// ============================================================
bool ModelAssembler::applyMatswap(const MatswapOperation& op, const std::string& configDir) {
    // 대상이 인클루드 안에만 있으면 멈춘다 — 주 덱만 고쳐 아무것도 안 바뀐 덱을 내지 않는다(`targetsReachable` · 2026-10-17)
    if (!op.swapAll && !op.pids.empty() && !targetsReachable(op.pids, "matswap")) return false;
    if (op.swapAll && !targetsReachable({}, "matswap")) return false;
    if (!materialsReachable(op.mids, "matswap")) return false;
    // 1. Resolve bundle path relative to configDir
    std::string bundlePath = op.bundleFile;
    if (!configDir.empty() && !bundlePath.empty() &&
        bundlePath[0] != '/' && bundlePath[0] != '\\' &&
        !(bundlePath.size() >= 2 && bundlePath[1] == ':')) {
        bundlePath = configDir + "/" + bundlePath;
    }
    noteInput(bundlePath, "재질 번들");   // 쓰기 관문이 산출과 견준다(2026-11-07)

    // 2. Parse bundle
    MwBundle bundle;
    try { bundle = mw_parseBundle(bundlePath); }
    catch (const std::exception& e) {
        errorMessage_ = std::string("matswap: ") + e.what();
        return false;
    }
    infoMessages.push_back("[matswap] bundle: " + bundlePath +
                           "  params=" + std::to_string(bundle.params.size()) +
                           "  cards=" + std::to_string(bundle.cards.size()));

    // 3. Determine target PIDs  (pid/pids/swap_all or mid/mids)
    bool midMode = !op.mids.empty();
    std::vector<int> targetPids;
    if (midMode) {
        std::set<int> targetMids(op.mids.begin(), op.mids.end());
        targetPids = mw_getPidsByMid(rawLines_, targetMids);
        infoMessages.push_back("[matswap] mid-mode: found " + std::to_string(targetPids.size()) +
                               " part(s) using MID(s) specified (SECTION kept)");
    } else if (op.swapAll) {
        targetPids = mw_getAllPartPids(rawLines_);
        infoMessages.push_back("[matswap] swap_all: " + std::to_string(targetPids.size()) + " parts");
    } else {
        targetPids = op.pids;
    }
    if (targetPids.empty()) {
        errorMessage_ = "matswap: no target PIDs (specify pid/pids/mid/mids or swap_all: true)";
        return false;
    }

    std::set<int> targetPidSet(targetPids.begin(), targetPids.end());

    // 4. Get current PART info for each target PID
    std::map<int, MwPartInfo> partInfos;
    for (int pid : targetPids) {
        MwPartInfo info = mw_getPartInfo(rawLines_, pid);
        if (info.dataLine < 0) {
            errorMessage_ = "matswap: PID " + std::to_string(pid) + " not found in model";
            return false;
        }
        partInfos[pid] = info;
        infoMessages.push_back("[matswap] PID " + std::to_string(pid) +
                               " -> MID=" + std::to_string(info.mid) +
                               " SECID=" + std::to_string(info.secid) +
                               " HGID=" + std::to_string(info.hgid));
    }

    // 5. Collect unique old IDs across all targets
    std::set<int> oldMids, oldSecids, oldHgids;
    for (const auto& [pid, info] : partInfos) {
        if (info.mid   > 0) oldMids.insert(info.mid);
        if (info.secid > 0) oldSecids.insert(info.secid);
        if (info.hgid  > 0) oldHgids.insert(info.hgid);
    }

    // 6. Scan model for max IDs — 인클루드 파일도 같은 스캐너로 센다(이미 있는 번호를 다시 내지 않게)
    auto scanMax = [&](const char* prefix) {
        return std::max(mw_scanMaxId(rawLines_, prefix),
                        inclMax([prefix, this](const std::vector<std::string>& L) { return mw_scanMaxId(L, prefix, mw_cardW(rawLines_, 0)); }));
    };
    // HGID 는 쌓인 묶음까지(첫 묶음만 세던 훑기가 쌓인 이웃의 HGID 를 놓쳐 새 모래시계가 그 번호를 다시 냈다 — 3차 3판 L-10)
    int maxHGID  = std::max({scanMax("*HOURGLASS"), hourglassIdTop(rawLines_),
                             inclMax([](const std::vector<std::string>& L) { return hourglassIdTop(L); })});
    int maxLCID  = scanMax("*DEFINE_CURVE");
    // SECID · MID 는 공용 커서(`maxSectionId_` · `maxMaterialId_` — 쌓인 섹션 · 재질 묶음까지 센 값 + 같은 assemble 의 앞 op 이 낸 번호)와
    // 견준다 — 앞 op 이 덧붙인 카드(새 재질 · 섹션)는 아직 rawLines_ 에 없어 이 훑기가 못 본다. 예전엔 offset 이 낸 MID 2 · SECID 2 를 뒤의
    // matswap 이 또 냈다(망가진 카드 2건 · 11-08 (d)). MID 는 공용 재질 훑기로 센다(열 재질 TMID · `*MAT_ADD_*` 는 MID 가 아니다)
    int maxSECID = std::max(scanMax("*SECTION"), maxSectionId_);
    int maxMID   = std::max({matids::maxId(rawLines_), inclMax([](const std::vector<std::string>& L) { return matids::maxId(L); }),
                             maxMaterialId_});

    // 다른 파트가 쓰지 않는 옛 MID — 그 MID 의 **구조 재질 정의만** 지운다(11-08 (a)). 같은 번호 TMID 의 열 재질 · PID 꼴 덧붙임
    // (`*MAT_ADD_THERMAL_EXPANSION` 등) · 같은 블록에 쌓인 다른 재질은 둔다 — 예전엔 첫 칸이 그 MID 인 `*MAT_` 블록을 다 지웠다.
    // 지운 뒤에도 그 번호가 쓰이면(길이를 모르는 블록에 쌓였다 · 인클루드에도 있다) 다시 주지 않는다(같은 MID 가 둘이 된다).
    std::set<int> freedMids;
    const std::set<int> plyMids = compositePlyMids(rawLines_);   // COMPOSITE 층이 가리키는 MID 도 쓰임이다(D17 · 2026-12-04)
    for (int mid : oldMids) {
        if (mw_isSharedExcludeSet(rawLines_, 2, mid, targetPidSet) || plyMids.count(mid)) continue;
        const auto rm = matids::removeDefinition(rawLines_, mid);
        const bool inIncl = inclMax([mid](const std::vector<std::string>& L) { return matids::inUse(L).count(mid) ? 1 : 0; }) > 0;
        if (!rm.stillUsed && !inIncl) freedMids.insert(mid);
        else
            infoMessages.push_back("[matswap] WARNING: MID " + std::to_string(mid) + " 이 지운 뒤에도 쓰인다(" +
                                   (inIncl ? std::string("인클루드") : std::string("묶음을 못 가른 재질 블록")) + ") — 그 번호를 다시 주지 않는다");
        infoMessages.push_back("[matswap] Removed *MAT_ MID=" + std::to_string(mid) + " (구조 재질 정의 " + std::to_string(rm.sets) +
                               " — 열 재질 · 덧붙임 카드 · 쌓인 다른 재질은 둔다)");
    }

    // Reuse orphan MID if all target parts share a single MID that is orphaned
    int reuseableMid = -1;
    if (oldMids.size() == 1 && freedMids.count(*oldMids.begin())) reuseableMid = *oldMids.begin();
    // 다시 쓰지 않는 옛 번호의 재질은 덱에서 사라진다 — 그 MID 에 덧붙인 카드(EROSION · GISSMO … — 첫 칸이 MID)도 지운다(남기면 없는 재질을
    // 가리킨다). 번호를 다시 쓰면 둔다(새 재질에 붙는다 — matdb 와 같다). PID 꼴 덧붙임 · 열 재질은 건드리지 않는다
    for (int mid : freedMids)
        if (mid != reuseableMid) {
            const int n = matids::removeMidAddOns(rawLines_, mid);
            if (n > 0)
                infoMessages.push_back("[matswap] Removed " + std::to_string(n) + " *MAT_ADD_* card(s) of MID=" + std::to_string(mid) +
                                       " (재질이 덱에서 사라졌다)");
        }

    // 7. Build remap table
    std::map<std::string,int> remap;
    for (const auto& p : bundle.params) {
        if (p.type!='I' && p.type!='R') continue;
        std::string idt = mw_idType(p.name);
        int newVal;
        // 새 번호는 bumpId 로 — 정수 상한이면 올리지 않고 writeOutput 이 거절한다(예전엔 -2147483648 의 SECID 를 rc 0 으로 냈다)
        if      (idt=="HGID")  newVal = bumpId(maxHGID, "HGID");
        else if (idt=="LCID")  newVal = bumpId(maxLCID, "LCID");
        else if (idt=="SECID") newVal = bumpId(maxSECID, "섹션 번호");
        else if (idt=="MID")   newVal = (reuseableMid>0) ? reuseableMid : bumpId(maxMID, "재질 번호");
        else if (idt=="PID")   continue;
        else                   newVal = p.ivalue;
        remap[p.name] = newVal;
        infoMessages.push_back("[matswap]   &" + p.name + " (" + idt + ") " +
                               std::to_string(p.ivalue) + " -> " + std::to_string(newVal));
    }

    // 낸 번호를 공용 커서에 올린다 — 뒤 op 이 같은 번호를 다시 내지 않게
    maxSectionId_  = std::max(maxSectionId_, maxSECID);
    maxMaterialId_ = std::max(maxMaterialId_, maxMID);

    // Sorted remap (longer names first to avoid prefix collisions)
    std::vector<std::pair<std::string,int>> sortedRemap(remap.begin(), remap.end());
    std::sort(sortedRemap.begin(), sortedRemap.end(),
              [](const auto& a, const auto& b){ return a.first.size() > b.first.size(); });

    // 8. Resolve bundle cards to concrete numbers
    std::vector<std::string> resolvedCards;
    for (const auto& c : bundle.cards)
        resolvedCards.push_back(mw_resolveLine(c, sortedRemap));

    // 9. Remove orphaned old keyword blocks — 재질은 위에서 지웠다(구조 재질 정의만)
    if (!midMode) {
        // SECTION swap only for PID-based targeting
        // ★그 번호의 **묶음만** 지운다(3차 3판 L-10) — 예전엔 첫 묶음의 번호가 같으면 블록을 통째로 지워, 같은 블록에 쌓인 다른 파트의
        //   섹션까지 잃었다(그 파트가 정의 안 된 SECID 를 가리키고, 새 섹션이 그 번호를 다시 받으면 조용히 다른 섹션을 가리켰다)
        for (int secid : oldSecids) {
            if (!mw_isSharedExcludeSet(rawLines_, 1, secid, targetPidSet)) {
                int kept = 0;
                const int n = removeSectionSets(rawLines_, secid, kept);
                if (n > 0) infoMessages.push_back("[matswap] Removed *SECTION SECID=" + std::to_string(secid) + " (묶음 " + std::to_string(n) + ")");
                if (kept > 0)
                    infoMessages.push_back("[matswap] *SECTION SECID=" + std::to_string(secid) + " 은 줄 수를 모르는 묶음이라 지우지 않았다(쌓인 이웃을 잃지 않게)");
            }
        }
    }
    for (int hgid : oldHgids) {
        if (!mw_isSharedExcludeSet(rawLines_, 4, hgid, targetPidSet)) {
            int kept = 0;
            const int n = removeHourglassSets(rawLines_, hgid, kept);
            if (n > 0) infoMessages.push_back("[matswap] Removed *HOURGLASS HGID=" + std::to_string(hgid) + " (묶음 " + std::to_string(n) + ")");
            if (kept > 0)
                infoMessages.push_back("[matswap] *HOURGLASS HGID=" + std::to_string(hgid) + " 은 줄 수를 모르는 묶음이라 지우지 않았다");
        }
    }

    // 10. Determine new IDs from remap for PART update
    int newSecid=-1, newMid=-1, newHgid=-1;
    for (const auto& p : bundle.params) {
        if (!remap.count(p.name)) continue;
        std::string idt = mw_idType(p.name);
        if (idt=="SECID" && newSecid<0) newSecid=remap.at(p.name);
        if (idt=="MID"   && newMid  <0) newMid  =remap.at(p.name);
        if (idt=="HGID"  && newHgid <0) newHgid =remap.at(p.name);
    }

    // 11. Update all target PART data lines
    for (int pid : targetPids) {
        MwPartInfo info2 = mw_getPartInfo(rawLines_, pid);
        if (info2.dataLine >= 0) {
            // mid-mode: keep original SECID
            int appliedSecid = (!midMode && newSecid>=0) ? newSecid : info2.secid;
            int appliedMid   = (newMid  >=0) ? newMid   : info2.mid;
            int appliedHgid  = (newHgid >=0) ? newHgid  : info2.hgid;
            rawLines_[info2.dataLine] = mw_updatePartLine(
                rawLines_[info2.dataLine], appliedSecid, appliedMid, appliedHgid, mw_cardW(rawLines_, 0));
            infoMessages.push_back("[matswap] Updated PID " + std::to_string(pid) +
                                   " -> SECID=" + std::to_string(appliedSecid) +
                                   " MID=" + std::to_string(appliedMid) +
                                   " HGID=" + std::to_string(appliedHgid));
        }
    }

    // 12. Insert resolved bundle cards before *END in rawLines_
    //     mid-mode: filter out *SECTION_* blocks (ELFORM stays unchanged)
    if (midMode) {
        std::vector<std::string> filtered;
        bool inSection = false;
        for (const auto& c : resolvedCards) {
            std::string up = mw_upper(mw_trim(c));
            if (deckscan::isKeywordLine(c)) inSection = (up.rfind("*SECTION",0)==0);   // 1열 규칙(들여 쓴 `*` 제목은 그 블록의 데이터 · 3차 6판)
            if (!inSection) filtered.push_back(c);
        }
        resolvedCards = std::move(filtered);
    }
    // 번들 카드는 표준 폭이다 — LONG(20 칸) 덱이면 넓혀 넣는다(2026-11-22 · 예전엔 10 칸 *HOURGLASS · *MAT 카드가 rc 0 으로 섞였다)
    widenGeneratedCards(resolvedCards, deckFieldWidth(rawLines_));
    // 첫 *END 앞(없으면 끝) — 공용 첫 *END 찾기(1열 규칙 · 들여쓴 「  *END」 는 끝이 아니다 · 2026-11-08)
    rawLines_.insert(rawLines_.begin() + static_cast<std::ptrdiff_t>(deckscan::firstEndLine(rawLines_)),
                     resolvedCards.begin(), resolvedCards.end());

    infoMessages.push_back("[matswap] Done: " + std::to_string(targetPids.size()) + " part(s) swapped");
    return true;
}

// ============================================================
//  applyMatdb helpers (anonymous namespace - internal only)
// ============================================================

// ── Minimal JSON parser ──────────────────────────────────────
struct MdJsonValue {
    enum Type { NUL, BOOL, NUMBER, STRING, ARRAY, OBJECT };
    Type type = NUL;
    double num = 0;
    bool bval = false;
    std::string str;
    std::vector<MdJsonValue> arr;
    std::vector<std::pair<std::string, MdJsonValue>> obj;

    const MdJsonValue* get(const std::string& key) const {
        if (type != OBJECT) return nullptr;
        for (auto& p : obj) if (p.first == key) return &p.second;
        return nullptr;
    }
    std::string asStr(const std::string& def = "") const { return type == STRING ? str : def; }
    double asNum(double def = 0) const { return type == NUMBER ? num : def; }
    int asInt(int def = 0) const { return type == NUMBER ? (int)num : def; }
};

static void md_skipWs(const std::string& s, size_t& p) {
    while (p < s.size() && std::isspace((unsigned char)s[p])) ++p;
}

static MdJsonValue md_parseValue(const std::string& s, size_t& p);

static std::string md_parseString(const std::string& s, size_t& p) {
    if (p >= s.size() || s[p] != '"') return "";
    ++p;
    std::string r;
    while (p < s.size() && s[p] != '"') {
        if (s[p] == '\\' && p + 1 < s.size()) {
            ++p;
            switch (s[p]) {
                case 'n': r += '\n'; break;
                case 't': r += '\t'; break;
                case '"': r += '"'; break;
                case '\\': r += '\\'; break;
                case '/': r += '/'; break;
                default: r += '\\'; r += s[p]; break;
            }
        } else {
            r += s[p];
        }
        ++p;
    }
    if (p < s.size()) ++p; // skip closing "
    return r;
}

static MdJsonValue md_parseObject(const std::string& s, size_t& p) {
    MdJsonValue v; v.type = MdJsonValue::OBJECT;
    ++p; // skip {
    md_skipWs(s, p);
    while (p < s.size() && s[p] != '}') {
        md_skipWs(s, p);
        std::string key = md_parseString(s, p);
        md_skipWs(s, p);
        if (p < s.size() && s[p] == ':') ++p;
        md_skipWs(s, p);
        v.obj.push_back({key, md_parseValue(s, p)});
        md_skipWs(s, p);
        if (p < s.size() && s[p] == ',') ++p;
    }
    if (p < s.size()) ++p; // skip }
    return v;
}

static MdJsonValue md_parseArray(const std::string& s, size_t& p) {
    MdJsonValue v; v.type = MdJsonValue::ARRAY;
    ++p; // skip [
    md_skipWs(s, p);
    while (p < s.size() && s[p] != ']') {
        v.arr.push_back(md_parseValue(s, p));
        md_skipWs(s, p);
        if (p < s.size() && s[p] == ',') ++p;
        md_skipWs(s, p);
    }
    if (p < s.size()) ++p; // skip ]
    return v;
}

static MdJsonValue md_parseValue(const std::string& s, size_t& p) {
    md_skipWs(s, p);
    if (p >= s.size()) return {};
    if (s[p] == '"') { MdJsonValue v; v.type = MdJsonValue::STRING; v.str = md_parseString(s, p); return v; }
    if (s[p] == '{') return md_parseObject(s, p);
    if (s[p] == '[') return md_parseArray(s, p);
    if (s[p] == 't') { MdJsonValue v; v.type = MdJsonValue::BOOL; v.bval = true; p += std::min((size_t)4, s.size()-p); return v; }
    if (s[p] == 'f') { MdJsonValue v; v.type = MdJsonValue::BOOL; v.bval = false; p += std::min((size_t)5, s.size()-p); return v; }
    if (s[p] == 'n') { p += std::min((size_t)4, s.size()-p); return {}; }
    // number (guard against unexpected characters)
    if (s[p] != '-' && !std::isdigit((unsigned char)s[p])) { ++p; return {}; }
    MdJsonValue v; v.type = MdJsonValue::NUMBER;
    size_t start = p;
    if (s[p] == '-') ++p;
    while (p < s.size() && (std::isdigit((unsigned char)s[p]) || s[p] == '.' || s[p] == 'e' || s[p] == 'E' || s[p] == '+' || s[p] == '-')) {
        if ((s[p] == '+' || s[p] == '-') && p > start && s[p-1] != 'e' && s[p-1] != 'E') break;
        ++p;
    }
    if (p == start) return {};
    try { v.num = std::stod(s.substr(start, p - start)); } catch (...) { return {}; }
    return v;
}

static MdJsonValue md_parseJson(const std::string& text) {
    size_t p = 0;
    return md_parseValue(text, p);
}

// ── DB data structures ───────────────────────────────────────
struct MdDbMaterial {
    int dbMid = 0;
    std::string name;
    std::string tag;
    std::string category;
    std::string defaultMatType;
    std::map<std::string, std::string> cardsStructural; // matType → card text
    std::string cardThermal;
    std::string cardThermalExpansion;
    std::string cardDamping;
    // baked-at-50Hz Rayleigh-style values from the JSON `damping` field
    // (kept for per-PID logging so the user can see what alpha/beta got
    // applied to each part after rescale + floor).
    double dampZeta = 0.0;
    double dampAlpha = 0.0;
    double dampBeta = 0.0;
};

struct MdMaterialDatabase {
    std::map<int, MdDbMaterial> materials;
};

// `hadBom` — 맨 앞 UTF-8 BOM 을 떼고 읽었으면 true(부르는 쪽이 경고한다 · 2026-12-03 B12 — 예전엔 BOM 앞에서 값을 못 읽어
// 「Cannot load database」 로 멈췄다)
static MdMaterialDatabase md_loadDatabase(const std::string& jsonPath, bool& hadBom) {
    MdMaterialDatabase db;
    hadBom = false;
    std::ifstream f(jsonPath);
    if (!f.is_open()) return db;
    std::string text((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    f.close();
    hadBom = KooRemapper::json::stripBom(text);

    MdJsonValue root = md_parseJson(text);
    auto* mats = root.get("materials");
    if (!mats || mats->type != MdJsonValue::OBJECT) return db;

    for (auto& kv : mats->obj) {
        int mid = 0;
        try { mid = std::stoi(kv.first); } catch (...) { continue; }
        auto& jm = kv.second;
        MdDbMaterial m;
        m.dbMid = mid;
        m.name = jm.get("name") ? jm.get("name")->asStr() : "";
        m.tag = jm.get("tag") ? jm.get("tag")->asStr() : "";
        m.category = jm.get("category") ? jm.get("category")->asStr() : "";
        m.defaultMatType = jm.get("mat_type") ? jm.get("mat_type")->asStr() : "MAT_ELASTIC";
        m.cardThermal = jm.get("card_thermal") ? jm.get("card_thermal")->asStr() : "";
        m.cardThermalExpansion = jm.get("card_thermal_expansion") ? jm.get("card_thermal_expansion")->asStr() : "";
        m.cardDamping = jm.get("card_damping") ? jm.get("card_damping")->asStr() : "";
        if (auto* dmp = jm.get("damping")) {
            if (auto* z = dmp->get("zeta"))  m.dampZeta  = z->asNum();
            if (auto* a = dmp->get("alpha")) m.dampAlpha = a->asNum();
            if (auto* b = dmp->get("beta"))  m.dampBeta  = b->asNum();
        }
        auto* cs = jm.get("cards_structural");
        if (cs && cs->type == MdJsonValue::OBJECT) {
            for (auto& ck : cs->obj)
                m.cardsStructural[ck.first] = ck.second.asStr();
        }
        db.materials[mid] = std::move(m);
    }
    return db;
}

// ── MAT block scanning ──────────────────────────────────────
struct MdMatBlock {
    int mid = 0;
    std::string keyword;      // e.g. "*MAT_ELASTIC_TITLE"
    std::string titleText;    // title line (for name matching)
    std::vector<std::string> partTitles; // PART titles referencing this MID
    int startLine = 0;
    int endLine = 0;
};

// 재질 **묶음마다** 하나(공용 재질 훑기 `matids::scan` — 쌓인 재질까지 · 열 재질 · `*MAT_ADD_*` 는 뺀다). 2026-11-22(3차 3판 L-11) 전엔
// 키워드 블록마다 첫 묶음의 MID 하나만 냈다 — 한 키워드 아래 쌓인 둘째 재질은 `mid:` 규칙 · 제목 맞추기로 고를 수 없었다(「No DB match」
// 도 없이 그대로 남았다). `_TITLE` 이면 묶음마다 제 제목 줄이다. 길이를 모르는 꼴은 첫 묶음만(그 뒤는 행 수를 몰라 가를 수 없다)
static std::vector<MdMatBlock> md_scanMatBlocks(const std::vector<std::string>& lines) {
    std::vector<MdMatBlock> blocks;
    const auto sc = matids::scan(lines);
    for (const auto& b : sc.blocks) {
        const std::string kw = mw_upper(mw_trim(lines[b.keyword]));
        const bool hasTitle = kw.find("_TITLE") != std::string::npos;
        for (const auto& st : b.sets) {
            MdMatBlock blk;
            blk.mid = st.mid;
            blk.keyword = kw;
            if (hasTitle && st.first < st.card1) blk.titleText = mw_trim(lines[st.first]);
            blk.startLine = static_cast<int>(st.first);
            blk.endLine = static_cast<int>(st.last) + 1;
            blocks.push_back(blk);
        }
    }
    return blocks;
}

// ── Matching ─────────────────────────────────────────────────
static std::string md_lowerStr(std::string s) {
    for (auto& c : s) c = (char)std::tolower((unsigned char)c);
    return s;
}

static int md_autoMatchDb(const std::string& titleText, int modelMid,
                           const MdMaterialDatabase& db) {
    if (titleText.empty()) {
        // try direct MID lookup
        auto it = db.materials.find(modelMid);
        return it != db.materials.end() ? modelMid : 0;
    }
    std::string tl = md_lowerStr(titleText);
    // 1. match by name (substring, case-insensitive, longest match wins)
    int bestMid = 0;
    size_t bestLen = 0;
    for (auto& kv : db.materials) {
        if (kv.second.name.empty()) continue;
        std::string nl = md_lowerStr(kv.second.name);
        if (nl.size() > bestLen && tl.find(nl) != std::string::npos) {
            bestLen = nl.size();
            bestMid = kv.first;
        }
    }
    if (bestMid > 0) return bestMid;
    // 2. match by tag (longest match wins)
    bestLen = 0;
    for (auto& kv : db.materials) {
        if (kv.second.tag.empty()) continue;
        std::string tgl = md_lowerStr(kv.second.tag);
        if (tgl.size() > bestLen && tl.find(tgl) != std::string::npos) {
            bestLen = tgl.size();
            bestMid = kv.first;
        }
    }
    if (bestMid > 0) return bestMid;
    // 3. direct MID lookup
    auto it = db.materials.find(modelMid);
    return it != db.materials.end() ? modelMid : 0;
}

// Single glob match: supports *prefix*, *suffix, prefix*, mid*fix, etc.
static bool md_globMatchSingle(const std::string& pl, const std::string& tl) {
    if (pl == "*") return true;
    // Split by '*' and check each segment appears in order
    std::vector<std::string> segs;
    size_t start = 0;
    while (start < pl.size()) {
        auto pos = pl.find('*', start);
        if (pos == std::string::npos) { segs.push_back(pl.substr(start)); break; }
        if (pos > start) segs.push_back(pl.substr(start, pos - start));
        start = pos + 1;
    }
    if (segs.empty()) return true;
    size_t searchFrom = 0;
    // If pattern doesn't start with *, first segment must be at position 0
    bool anchorStart = (!pl.empty() && pl[0] != '*');
    bool anchorEnd = (!pl.empty() && pl.back() != '*');
    for (size_t i = 0; i < segs.size(); ++i) {
        auto pos = tl.find(segs[i], searchFrom);
        if (pos == std::string::npos) return false;
        if (i == 0 && anchorStart && pos != 0) return false;
        searchFrom = pos + segs[i].size();
    }
    if (anchorEnd && searchFrom != tl.size()) return false;
    return true;
}

// Glob match with space-separated AND patterns.
// "  *E100* *CAM*  " → text must match BOTH *E100* AND *CAM* (order-independent).
// Single pattern (no space) works as before.
static bool md_globMatch(const std::string& pattern, const std::string& text) {
    std::string pl = md_lowerStr(pattern);
    std::string tl = md_lowerStr(text);
    // Split pattern by spaces (skip empty tokens)
    std::vector<std::string> pats;
    size_t i = 0;
    while (i < pl.size()) {
        while (i < pl.size() && pl[i] == ' ') ++i;
        if (i >= pl.size()) break;
        size_t j = i;
        while (j < pl.size() && pl[j] != ' ') ++j;
        pats.push_back(pl.substr(i, j - i));
        i = j;
    }
    if (pats.empty()) return true;
    // ALL patterns must match (AND logic)
    for (auto& p : pats) {
        if (!md_globMatchSingle(p, tl)) return false;
    }
    return true;
}

static int md_matchRule(const MdMatBlock& blk, const MatdbMaterialRule& rule,
                         const MdMaterialDatabase& db) {
    // match_part: check PART titles referencing this MID
    if (!rule.matchPart.empty()) {
        bool partMatched = false;
        for (auto& pt : blk.partTitles) {
            if (md_globMatch(rule.matchPart, pt)) { partMatched = true; break; }
        }
        if (!partMatched) return 0;
        // Part matched — use rule.mid if specified directly
        if (rule.mid > 0) {
            auto it = db.materials.find(rule.mid);
            return it != db.materials.end() ? rule.mid : 0;
        }
        // Otherwise find DB entry by rule.match (material hint) or auto-match
        if (!rule.match.empty() && rule.match != "*") {
            std::string ml = md_lowerStr(rule.match);
            for (auto& kv : db.materials) {
                if (md_lowerStr(kv.second.name).find(ml) != std::string::npos ||
                    md_lowerStr(kv.second.tag).find(ml) != std::string::npos)
                    return kv.first;
            }
        }
        return md_autoMatchDb(blk.titleText, blk.mid, db);
    }
    if (rule.match.empty() && rule.mid <= 0) return 0;  // empty rule → no match
    if (rule.mid > 0) {
        if (blk.mid == rule.mid) {
            auto it = db.materials.find(rule.mid);
            return it != db.materials.end() ? rule.mid : 0;
        }
        return 0;
    }
    if (rule.match == "*" || rule.match == "all") {
        return md_autoMatchDb(blk.titleText, blk.mid, db);
    }
    // substring match: rule.match vs titleText
    std::string ml = md_lowerStr(rule.match);
    std::string tl = md_lowerStr(blk.titleText);
    if (!tl.empty() && tl.find(ml) != std::string::npos) {
        // find DB entry with matching name/tag
        for (auto& kv : db.materials) {
            if (md_lowerStr(kv.second.name).find(ml) != std::string::npos ||
                md_lowerStr(kv.second.tag).find(ml) != std::string::npos)
                return kv.first;
        }
    }
    // also try: match against DB name/tag directly (user types DB name, any title)
    for (auto& kv : db.materials) {
        if (md_lowerStr(kv.second.name) == ml || md_lowerStr(kv.second.tag) == ml) {
            // verify this DB entry matches the model block (check both name and tag)
            if (!blk.titleText.empty() &&
                (tl.find(md_lowerStr(kv.second.name)) != std::string::npos ||
                 tl.find(md_lowerStr(kv.second.tag)) != std::string::npos))
                return kv.first;
            // if no title, match by MID
            if (blk.mid == kv.first) return kv.first;
        }
    }
    return 0;
}

// ── MAT type normalization ───────────────────────────────────
static std::string md_normalizeMatType(const std::string& input) {
    std::string u = mw_upper(mw_trim(input));
    if (u == "MAT_001" || u == "MAT_1") return "MAT_ELASTIC";
    if (u == "MAT_020" || u == "MAT_20") return "MAT_RIGID";
    if (u == "MAT_024" || u == "MAT_24") return "MAT_PIECEWISE_LINEAR_PLASTICITY";
    if (u == "MAT_027" || u == "MAT_27") return "MAT_MOONEY-RIVLIN_RUBBER";
    if (u == "MAT_006" || u == "MAT_6") return "MAT_VISCOELASTIC";
    if (u == "MAT_076" || u == "MAT_76") return "MAT_GENERAL_VISCOELASTIC";
    return u;
}

// ── Card ID substitution ─────────────────────────────────────
static std::vector<std::string> md_splitLines(const std::string& s) {
    std::vector<std::string> lines;
    std::istringstream iss(s);
    std::string ln;
    while (std::getline(iss, ln)) lines.push_back(ln);
    return lines;
}

static int md_readIntField(const std::string& line, int startCol, int width) {
    if ((int)line.size() < startCol + width) return 0;
    std::string f = line.substr(startCol, width);
    try { return std::stoi(f); } catch (...) { return 0; }
}

// `*PART`(· `_TITLE`) 카드의 (PID, MID, TMID — 첫째 · 셋째 · 여덟째 칸) 가운데 TMID 가 있는 것 — matdb 가 열 카드를 지워도 되는지(11-08 (e)) ·
// 그 열 카드를 다른 MID 의 파트가 가리키는지(S5) 본다
struct MdPartThermalRef { int pid = 0, mid = 0, tmid = 0; };
static std::vector<MdPartThermalRef> md_partThermalRefs(const std::vector<std::string>& lines, int cw = 0) {
    cw = mw_cardW(lines, cw);
    std::vector<MdPartThermalRef> out;
    bool inPart = false, titleDone = false;
    for (const auto& ln : lines) {
        const std::string tr = mw_trim(ln);
        if (tr.empty()) continue;
        if (deckscan::isKeywordLine(ln)) {
            const std::string up = mw_upper(tr);
            inPart = (up == "*PART" || up == "*PART_TITLE");
            titleDone = false;
            continue;
        }
        if (!inPart || tr[0] == '$') continue;
        if (!titleDone) { titleDone = true; continue; }
        const auto toks = mw_tok10(ln, cw);
        if (toks.size() > 7) {
            try {
                const int t = std::stoi(toks[7]);
                if (t > 0) {
                    MdPartThermalRef r;
                    r.tmid = t;
                    try { r.pid = std::stoi(toks[0]); } catch (...) {}
                    try { r.mid = std::stoi(toks[2]); } catch (...) {}
                    out.push_back(r);
                }
            } catch (...) {}
        }
        titleDone = false;   // 같은 *PART 블록의 다음 (제목, 데이터) 짝
    }
    return out;
}

// 열 재질 카드(`*MAT_THERMAL_*` · 번호 이름 `*MAT_T01`~`T18`)가 정의하는 TMID(첫 데이터 줄 첫 칸 · `_TITLE` 이면 제목 다음) — 새 열 카드에
// 빈 TMID 를 고른다(11-08 S5)
static std::set<int> md_thermalTmids(const std::vector<std::string>& lines, int cw = 0) {
    cw = mw_cardW(lines, cw);
    std::set<int> out;
    for (size_t i = 0; i < lines.size(); ++i) {
        const std::string t = mw_trim(lines[i]);
        if (t.empty() || !deckscan::isKeywordLine(lines[i]) || !cards::isThermalMaterialKeyword(mw_upper(t))) continue;
        bool title = mw_upper(t).find("_TITLE") != std::string::npos;
        for (size_t j = i + 1; j < lines.size(); ++j) {
            const std::string lt = mw_trim(lines[j]);
            if (lt.empty() || lt[0] == '$') continue;
            if (deckscan::isKeywordLine(lines[j])) break;
            if (title) { title = false; continue; }
            const auto toks = mw_tok10(lines[j], cw);
            try {
                const int id = toks.empty() ? 0 : std::stoi(toks[0]);
                if (id > 0) out.insert(id);
            } catch (...) {}
            break;
        }
    }
    return out;
}

static std::string md_setField(const std::string& line, int startCol, int width, int value) {
    std::string r = line;
    while ((int)r.size() < startCol + width) r += ' ';
    std::string vs = std::to_string(value);
    if ((int)vs.size() > width) vs = vs.substr(vs.size() - width);
    std::string padded = std::string(width - (int)vs.size(), ' ') + vs;
    r.replace(startCol, width, padded);
    return r;
}

static std::vector<std::string> md_substituteCardMid(const std::string& cardText, int newMid) {
    auto lines = md_splitLines(cardText);
    bool foundKeyword = false;
    bool hasTitle = false;
    bool skippedTitle = false;

    // Detect if _TITLE variant
    if (!lines.empty()) {
        std::string u = mw_upper(mw_trim(lines[0]));
        if (u.find("_TITLE") != std::string::npos) hasTitle = true;
    }

    for (int i = 0; i < (int)lines.size(); ++i) {
        std::string t = mw_trim(lines[i]);
        if (!foundKeyword) {
            if (deckscan::isKeywordLine(lines[i])) { foundKeyword = true; }
            continue;
        }
        if (t.empty() || t[0] == '$') continue;
        if (hasTitle && !skippedTitle) {
            skippedTitle = true;
            continue;
        }
        // This is the first data line — field 0 = MID (bytes 0-9)
        lines[i] = md_setField(lines[i], 0, 10, newMid);
        break;
    }

    // Also update $HWCOLOR MATERIAL line if present
    for (auto& ln : lines) {
        std::string t = mw_trim(ln);
        if (t.substr(0, 18) == "$HWCOLOR MATERIAL " || t.substr(0, 18) == "$HWCOLOR MATERIAL\t") {
            // Format: $HWCOLOR MATERIAL     <MID>    <COLOR>
            // Field after "MATERIAL" at col 18, width 10
            ln = md_setField(ln, 18, 10, newMid);
        }
    }

    return lines;
}

static std::vector<std::string> md_substituteCardTmid(const std::string& cardText, int newTmid) {
    auto lines = md_splitLines(cardText);
    bool foundKeyword = false;
    bool hasTitle = false;
    bool skippedTitle = false;

    if (!lines.empty()) {
        std::string u = mw_upper(mw_trim(lines[0]));
        if (u.find("_TITLE") != std::string::npos) hasTitle = true;
    }

    for (int i = 0; i < (int)lines.size(); ++i) {
        std::string t = mw_trim(lines[i]);
        if (!foundKeyword) {
            if (deckscan::isKeywordLine(lines[i])) { foundKeyword = true; }
            continue;
        }
        if (t.empty() || t[0] == '$') continue;
        if (hasTitle && !skippedTitle) { skippedTitle = true; continue; }
        // TMID = field 0 (bytes 0-9)
        lines[i] = md_setField(lines[i], 0, 10, newTmid);
        break;
    }
    return lines;
}

static std::vector<std::string> md_substituteCardPid(const std::string& cardText, int newPid) {
    auto lines = md_splitLines(cardText);
    bool foundKeyword = false;

    for (int i = 0; i < (int)lines.size(); ++i) {
        std::string t = mw_trim(lines[i]);
        if (!foundKeyword) {
            if (deckscan::isKeywordLine(lines[i])) { foundKeyword = true; }
            continue;
        }
        if (t.empty() || t[0] == '$') continue;
        // PID = field 0 (bytes 0-9)
        lines[i] = md_setField(lines[i], 0, 10, newPid);
        break;
    }
    return lines;
}

static std::string md_updatePartTmid(const std::string& partDataLine, int tmid, int cw = 10) {
    return md_setField(partDataLine, 7 * cw, cw, tmid);   // TMID 는 여덟째 칸 — LONG 이면 칸 폭 20
}

// newSid — 이 덱에 새로 쓰는 세트 번호(공용 세트 커서에서 받는다 · 3차 3판 L-16). DB 카드의 세트 번호는 DB 관례(DB MID + 800000)다 —
// 예전엔 덱에도 그 관례(모델 MID + 800000)로 써 덱 · 같은 실행의 다른 세트와 번호가 겹칠 수 있었고, 두 번 돌리면 남은 옛 세트와 겹쳤다
static std::vector<std::string> md_substituteDampingCard(const std::string& cardText,
        int dbMid, int newSid, const std::vector<int>& pids,
        double alphaScale = 1.0, double alphaFloor = 0.0) {
    auto lines = md_splitLines(cardText);
    int dbSid = dbMid + 800000;

    // Track keyword context so we know when the next non-comment data line
    // belongs to a DAMPING_PART_MASS card. LS-DYNA has multiple variants
    // sharing the same VALDMP-at-field-2 layout: *DAMPING_PART_MASS,
    // *DAMPING_PART_MASS_SET, *DAMPING_PART_MASS_TITLE,
    // *DAMPING_PART_MASS_SET_TITLE -- catch them all so floor/scale apply
    // regardless of which variant the source DB uses.
    bool nextDataIsMassSet = false;

    auto isDampMassKw = [](const std::string& upperKw) {
        return upperKw.rfind("*DAMPING_PART_MASS", 0) == 0;
    };

    for (int i = 0; i < (int)lines.size(); ++i) {
        std::string t = mw_trim(lines[i]);
        if (t.empty()) continue;

        // Update keyword context.
        if (deckscan::isKeywordLine(lines[i])) {
            std::string upperKw = mw_upper(t);
            nextDataIsMassSet = isDampMassKw(upperKw);
            continue;
        }
        if (t[0] == '$') continue;

        // Replace SID fields: any 10-char field containing dbSid → newSid
        auto toks = mw_tok10(lines[i]);
        for (int fi = 0; fi < (int)toks.size(); ++fi) {
            int v = 0;
            try { v = std::stoi(toks[fi]); } catch (...) {}
            if (v == dbSid) {
                lines[i] = md_setField(lines[i], fi * 10, 10, newSid);
            }
        }

        // VALDMP rescaling for *DAMPING_PART_MASS_SET data line.
        // Card layout (10-char fields):
        //   PSID(0-9)  LCID(10-19)  VALDMP(20-29)  FLAG(30-39)
        // VALDMP is the alpha (mass damping) coefficient. The DB ships it
        // baked at f_ref=50Hz via update_explicit_damping.py:
        //   alpha_baked = beta * (2*pi*50)
        // To retarget at a new characteristic frequency f_new without
        // regenerating the DB, we scale by (f_new / 50). beta is left
        // alone -- it is a numerical-stability parameter, not Rayleigh.
        if (nextDataIsMassSet &&
            (std::fabs(alphaScale - 1.0) > 1e-12 || alphaFloor > 0.0) &&
            (int)toks.size() >= 3) {
            double oldAlpha = 0.0;
            try { oldAlpha = std::stod(toks[2]); } catch (...) {}
            if (oldAlpha > 0.0) {
                double newAlpha = oldAlpha * alphaScale;
                if (newAlpha < alphaFloor) newAlpha = alphaFloor;
                char buf[16];
                std::snprintf(buf, sizeof(buf), "%10.3e", newAlpha);
                std::string newField(buf);
                if ((int)lines[i].size() < 30) lines[i].resize(30, ' ');
                for (int k = 0; k < 10; ++k) {
                    lines[i][20 + k] = newField[k];
                }
            }
            nextDataIsMassSet = false;  // only the first data line is the data row
        }

        // Fill PID slots: replace consecutive zeros with actual PIDs
        // PID line follows *SET_PART_LIST data line (has 8 slots of 10 chars each)
        // Guard: first field must parse as integer 0 (skip title lines like "Glass_parts")
        bool allZero = true;
        bool firstFieldIsInt = false;
        for (int ti = 0; ti < (int)toks.size(); ++ti) {
            std::string ts = mw_trim(toks[ti]);
            if (ts.empty()) continue;
            int v2 = 0;
            bool isNum = false;
            try { v2 = std::stoi(ts); isNum = true; } catch (...) {}
            if (ti == 0) firstFieldIsInt = isNum;
            if (v2 != 0) { allZero = false; break; }
        }
        if (allZero && firstFieldIsInt && !toks.empty() && !pids.empty()) {
            // Build PID line: up to 8 PIDs per line, 10-char fields
            std::string pidLine;
            for (int pi = 0; pi < (int)pids.size() && pi < 8; ++pi) {
                char buf[16];
                snprintf(buf, sizeof(buf), "%10d", pids[pi]);
                pidLine += buf;
            }
            // Fill remaining slots with zeros
            for (int pi = (int)pids.size(); pi < 8; ++pi) {
                pidLine += "         0";
            }
            lines[i] = pidLine;
            // If more than 8 PIDs, add continuation lines
            for (int pg = 8; pg < (int)pids.size(); pg += 8) {
                std::string extLine;
                for (int pi = pg; pi < (int)pids.size() && pi < pg + 8; ++pi) {
                    char buf[16];
                    snprintf(buf, sizeof(buf), "%10d", pids[pi]);
                    extLine += buf;
                }
                for (int pi = (int)pids.size() - pg; pi < 8 && pi >= 0; ++pi) {
                    extLine += "         0";
                }
                lines.insert(lines.begin() + i + 1 + (pg / 8 - 1), extLine);
            }
        }
    }
    return lines;
}

// end matdb helpers

// Enumerate every PID in the model by scanning *PART data lines.
// Used by the apply-to-all-parts default-damping path.
//
// Mirrors the HyperWorks-style consecutive *PART parser used in matdb's
// MAT-block scan above: a single *PART keyword can be followed by many
// (title, data) pairs back-to-back until the next *KEYWORD. Naive parsers
// (one PID per *PART) miss most parts in mobile-OEM models which routinely
// concatenate hundreds of PIDs under one keyword.
static std::vector<int> md_enumerateAllPids(const std::vector<std::string>& lines) {
    std::vector<int> out;
    for (size_t i = 0; i < lines.size(); ++i) {
        std::string u = mw_upper(mw_trim(lines[i]));
        // *PART, *PART_TITLE: yes. *PART_CONTACT / *PART_COMPOSITE / etc: no.
        if (!deckscan::isKeywordLine(lines[i]) || u.find("*PART") != 0) continue;   // 1열 규칙(3차 7판)
        if (u.find("*PART_CONTACT") == 0) continue;
        if (u.find("*PART_COMPOSITE") == 0) continue;
        if (u.find("*PART_INERTIA") == 0) continue;
        if (u.find("*PART_REPOSITION") == 0) continue;

        bool hasTitle = (u.find("_TITLE") != std::string::npos) || (u == "*PART");

        size_t j = i + 1;
        while (j < lines.size()) {
            // skip comments
            while (j < lines.size() && !lines[j].empty() && lines[j][0] == '$') ++j;
            if (j >= lines.size()) break;
            std::string uj = mw_trim(lines[j]);
            if (deckscan::isKeywordLine(lines[j])) break;       // next keyword: stop

            if (hasTitle) {
                ++j;                                       // consume title line
                while (j < lines.size() && !lines[j].empty() && lines[j][0] == '$') ++j;
                if (j >= lines.size()) break;
                uj = mw_trim(lines[j]);
                if (deckscan::isKeywordLine(lines[j])) break;
            }
            // PART data line: PID SID MID EOSID HGID GRAV ADPOPT TMID
            // First whitespace token is PID.
            std::istringstream iss(lines[j]);
            int pid = 0;
            if (iss >> pid && pid > 0) out.push_back(pid);
            ++j;
        }
        i = (j > 0 ? j - 1 : i);  // outer loop will ++i
    }
    std::sort(out.begin(), out.end());
    out.erase(std::unique(out.begin(), out.end()), out.end());
    return out;
}

// Build a default DAMPING_PART_MASS_SET + DAMPING_PART_STIFFNESS_SET pair
// for an unmatched PID. Uses alphaFloor as VALDMP and a small fixed beta=0.01
// (Phase A explicit numerical noise damping minimum).
static std::vector<std::string> md_buildDefaultDampingForPid(int pid, int sid, double alpha,
                                                              double beta = 0.01) {
    std::vector<std::string> out;
    char buf[160];

    out.push_back("$");
    std::snprintf(buf, sizeof(buf),
        "$ Default damping (matdb apply_to_all_parts) for PID %d", pid);
    out.push_back(buf);

    out.push_back("*SET_PART_LIST_TITLE");
    std::snprintf(buf, sizeof(buf), "default_damping_pid_%d", pid);
    out.push_back(buf);
    out.push_back("$      SID       DA1       DA2       DA3       DA4");
    std::snprintf(buf, sizeof(buf), "%10d       0.0       0.0       0.0       0.0", sid);
    out.push_back(buf);
    out.push_back("$      PID1      PID2      PID3      PID4      PID5      PID6      PID7      PID8");
    std::snprintf(buf, sizeof(buf), "%10d         0         0         0         0         0         0         0", pid);
    out.push_back(buf);

    out.push_back("*DAMPING_PART_MASS_SET");
    out.push_back("$     PSID      LCID    VALDMP      FLAG");
    std::snprintf(buf, sizeof(buf), "%10d         0%10.3e         1", sid, alpha);
    out.push_back(buf);
    out.push_back("$      STX       STY       STZ       SRX       SRY       SRZ");
    out.push_back("       1.0       1.0       1.0       1.0       1.0       1.0");

    out.push_back("*DAMPING_PART_STIFFNESS_SET");
    out.push_back("$     PSID      COEF");
    std::snprintf(buf, sizeof(buf), "%10d%10.3e", sid, beta);
    out.push_back(buf);

    return out;
}

// Damping rescaling resolver. Combines preset + explicit overrides into the
// final (scale, floor, applyAll) triple consumed downstream. Explicit fields
// take precedence over preset values when the user set them (non-default).
struct MdResolvedDamping {
    double scale = 1.0;
    double floor = 0.0;
    bool   applyAll = false;
};

static MdResolvedDamping md_resolveDamping(const MatdbOperation& op) {
    MdResolvedDamping d;

    // Preset baseline.
    std::string preset = op.dampingPreset;
    for (auto& c : preset) c = (char)std::tolower((unsigned char)c);
    if (preset == "smartphone_drop") {
        d.scale = 15.0; d.floor = 150.0; d.applyAll = true;
    } else if (preset == "smartphone_drop_aggressive") {
        d.scale = 20.0; d.floor = 300.0; d.applyAll = true;
    } else if (preset == "quasi_static") {
        d.scale = 5.0;  d.floor = 50.0;  d.applyAll = false;
    }

    // Explicit fields override the preset when user set them.
    if (op.dampingAlphaScale     != 1.0)   d.scale    = op.dampingAlphaScale;
    if (op.dampingAlphaFloor     != 0.0)   d.floor    = op.dampingAlphaFloor;
    if (op.dampingApplyToAllParts)         d.applyAll = true;

    // Legacy alias: target frequency Hz expressed as scale = freq / 50Hz baked.
    if (op.dampingTargetFreqHz > 0.0) {
        d.scale = op.dampingTargetFreqHz / 50.0;
    }

    return d;
}

// ── applyMatdb() main ────────────────────────────────────────
bool ModelAssembler::applyMatdb(const MatdbOperation& op, const std::string& configDir) {
    // 대상이 인클루드 안에만 있으면 멈춘다 — 주 덱만 고쳐 아무것도 안 바뀐 덱을 내지 않는다(`targetsReachable` · 2026-10-17)
    {
        std::vector<int> mids;
        for (const auto& r : op.rules) mids.push_back(r.mid);
        if (!materialsReachable(mids, "matdb")) return false;
    }
    // infoMessages is a public member of ModelAssembler (no underscore)

    // 0. damping_preset 은 인식되는 값만 받는다 — 오타가 조용히 '프리셋 없음' 으로 떨어지면서도
    //    묵은 감쇠 카드 제거(stripExistingDamping)는 촉발하던 것을 막는다(D1).
    //    'off' 는 rescale 값을 바꾸지 않지만 AssemblyConfig.h 가 문서화한 값이고, 재실행 때 묵은
    //    *DAMPING_PART_* 를 지우는 유일한 관용구라 목록에 남긴다. 키를 아예 빼면(빈 값) 무검사다.
    if (!op.dampingPreset.empty()) {
        std::string preset = op.dampingPreset;
        for (auto& c : preset) c = (char)std::tolower((unsigned char)c);
        if (preset != "smartphone_drop" && preset != "smartphone_drop_aggressive" &&
            preset != "quasi_static" && preset != "off") {
            errorMessage_ = "matdb: unsupported damping_preset '" + op.dampingPreset +
                            "' (allowed: smartphone_drop, smartphone_drop_aggressive, "
                            "quasi_static, off)";
            return false;
        }
    }

    // 1. Resolve database path
    //
    // 번들 재질 DB 를 찾는 자리 — 작업 폴더 materials/, 실행 파일 옆 materials/ · ../materials/.
    // (help 의 'relative to exe' 와 맞춘다. SIF 는 /opt/kooremapper/bin + /opt/kooremapper/materials)
    auto md_findBundledDb = [](const std::string& name) -> std::string {
        std::string cand = "materials/" + name;
        if (std::ifstream(cand).good()) return cand;
        std::error_code ec;
        auto exe = std::filesystem::read_symlink("/proc/self/exe", ec);
        if (!ec) {
            for (const char* rel : {"materials/", "../materials/"}) {
                auto c = (exe.parent_path() / (std::string(rel) + name)).lexically_normal();
                if (std::ifstream(c.string()).good()) return c.string();
            }
        }
        return "";
    };

    std::string dbPath = op.databasePath;
    if (dbPath.empty()) {
        // 키를 아예 생략하면 번들 DB (예전과 같다)
        dbPath = md_findBundledDb("material_db.json");
        if (dbPath.empty()) dbPath = "materials/material_db.json";  // 실패 메시지에 쓸 기본 이름
    } else {
        // 적은 값은 다른 경로 키와 같은 규칙으로 푼다 — YAML 폴더 기준(§3.1(a)).
        // 예전엔 이 키만 달랐다: '슬래시 없는 이름' 만 YAML 폴더, 폴더가 붙으면 작업 폴더.
        // 번들 폴백은 '폴더가 붙지 않은 순수 이름' 일 때만 — 'database: material_db.json'
        // 처럼 번들 DB 이름만 적던 사용법은 지키되, 폴더가 붙은 오타(../matz/material_db.json)
        // 를 조용히 다른 DB 로 바꿔치기하지 않는다. 그건 예전처럼 rc=1 로 실패해야 한다.
        // 절대 경로는 그대로 — 사용자가 집어 준 자리를 조용히 바꾸지 않는다.
        std::string resolved = KooRemapper::yamlResolvePath(configDir, dbPath);
        if (resolved == dbPath && (dbPath[0] == '/' || dbPath[0] == '\\' ||
                                   (dbPath.size() >= 2 && dbPath[1] == ':'))) {
            // 절대 경로
        } else if (dbPath.find_last_of("/\\") == std::string::npos &&
                   !std::ifstream(resolved).good()) {
            std::string bundled = md_findBundledDb(dbPath);
            if (!bundled.empty()) {
                infoMessages.push_back("[matdb] WARNING: '" + resolved +
                                       "' not found - using bundled '" + bundled + "'");
                resolved = bundled;
            }
        }
        dbPath = resolved;
    }

    noteInput(dbPath, "재질 DB");   // 쓰기 관문이 산출과 견준다(2026-11-07)

    // 2. Load database
    bool dbBom = false;
    MdMaterialDatabase db = md_loadDatabase(dbPath, dbBom);
    if (dbBom) infoMessages.push_back("[WARN] [matdb] 재질 DB " + KooRemapper::json::bomWarning(dbPath));
    if (db.materials.empty()) {
        errorMessage_ = "[matdb] ERROR: Cannot load database from: " + dbPath;
        return false;
    }
    // 어느 파일을 실제로 읽었는지 항상 남긴다 — 폴백이 끼어들 수 있어 경로 없이는 추적이 안 된다.
    infoMessages.push_back("[matdb] Loaded " + std::to_string(db.materials.size()) +
                           " materials from " + dbPath);

    // 2b. Resolve damping rescaling (preset + explicit fields).
    MdResolvedDamping dampCfg = md_resolveDamping(op);
    if (std::fabs(dampCfg.scale - 1.0) > 1e-12 || dampCfg.floor > 0.0 || dampCfg.applyAll) {
        std::ostringstream dmsg;
        dmsg << "[matdb] Damping rescale: alpha_scale=" << dampCfg.scale
             << " alpha_floor=" << dampCfg.floor
             << " apply_to_all_parts=" << (dampCfg.applyAll ? "true" : "false");
        if (!op.dampingPreset.empty()) dmsg << " (preset=" << op.dampingPreset << ")";
        infoMessages.push_back(dmsg.str());
    }

    // 3. Scan model *MAT blocks
    auto matBlocks = md_scanMatBlocks(rawLines_);
    infoMessages.push_back("[matdb] Found " + std::to_string(matBlocks.size()) + " MAT blocks in model");

    // 3b. Build MID → part titles map from *PART blocks
    //     Supports HyperWorks-style consecutive parts under one *PART keyword.
    //     Also builds partDataLineByTitle for step 3c.
    std::map<std::string, size_t> partDataLineByTitle; // title → data line index
    {
        std::map<int, std::vector<std::string>> midPartNames;
        for (size_t i = 0; i < rawLines_.size(); ++i) {
            std::string u = mw_upper(mw_trim(rawLines_[i]));
            if (!deckscan::isKeywordLine(rawLines_[i]) || u.find("*PART") != 0 || u.find("*PART_CONTACT") == 0) continue;   // 1열 규칙(3차 7판)
            bool hasTitle = (u.find("_TITLE") != std::string::npos) || (u == "*PART");
            // *PART always has title line — parse consecutive part entries
            size_t j = i + 1;
            while (j < rawLines_.size()) {
                // skip comments
                while (j < rawLines_.size() && !rawLines_[j].empty() && rawLines_[j][0] == '$') ++j;
                if (j >= rawLines_.size()) break;
                // stop at next keyword
                std::string uj = mw_trim(rawLines_[j]);
                if (deckscan::isKeywordLine(rawLines_[j])) break;
                // read title
                std::string title;
                if (hasTitle) {
                    title = mw_trim(rawLines_[j]);
                    ++j;
                    // skip comments between title and data
                    while (j < rawLines_.size() && !rawLines_[j].empty() && rawLines_[j][0] == '$') ++j;
                    if (j >= rawLines_.size()) break;
                    uj = mw_trim(rawLines_[j]);
                    if (deckscan::isKeywordLine(rawLines_[j])) break;
                }
                // data line: PID SID MID ...  (fields 0,10,20)
                std::string dataLine = rawLines_[j];
                if (dataLine.size() >= 30) {
                    int partMid = md_readIntField(dataLine, 20, 10);
                    if (!title.empty()) {
                        if (partMid > 0)
                            midPartNames[partMid].push_back(title);
                        partDataLineByTitle[title] = j;
                    }
                }
                ++j;
            }
            if (j > i + 1) i = j - 1; // advance outer loop past processed lines
        }
        // Attach part titles to MAT blocks
        for (auto& blk : matBlocks) {
            auto it = midPartNames.find(blk.mid);
            if (it != midPartNames.end())
                blk.partTitles = it->second;
        }
    }

    // 3c. match_part rules: always assign fresh MID per matched part
    //     Uses partDataLineByTitle from step 3b (supports consecutive parts).
    {
        int maxMid = 0;
        for (auto& blk : matBlocks) if (blk.mid > maxMid) maxMid = blk.mid;
        // 새 MID 는 공용 커서 위로 — 주 덱 · 인클루드를 공용 재질 훑기로(쌓인 재질 묶음까지 · 열 재질 TMID · 덧붙임 카드는 빼고) 세고, 같은
        // assemble 의 앞 op 이 낸 번호(`maxMaterialId_`)도 본다(11-08 (d) — 예전엔 블록마다 첫 카드만 세어 쌓인 둘째 MID 를 다시 낼 수 있었다)
        maxMid = std::max({maxMid, matids::maxId(rawLines_), inclMax([](const std::vector<std::string>& L) { return matids::maxId(L); }),
                           maxMaterialId_});
        // Also scan all known part data lines for max MID
        for (auto& kv : partDataLineByTitle) {
            size_t j = kv.second;
            if (j < rawLines_.size() && rawLines_[j].size() >= 30) {
                int pm = md_readIntField(rawLines_[j], 20, 10);
                if (pm > maxMid) maxMid = pm;
            }
        }

        // Iterate all known parts, try match_part rules, assign new MID on match
        for (auto& kv : partDataLineByTitle) {
            const std::string& title = kv.first;
            size_t j = kv.second;
            if (j >= rawLines_.size() || rawLines_[j].size() < 30) continue;

            int partMid = md_readIntField(rawLines_[j], 20, 10);

            // Try match_part rules against this part title
            for (auto& rule : op.rules) {
                if (rule.matchPart.empty()) continue;
                if (!md_globMatch(rule.matchPart, title)) continue;

                // Find DB material: direct mid > match keyword > auto-match
                int dbMid = 0;
                if (rule.mid > 0) {
                    auto it = db.materials.find(rule.mid);
                    if (it != db.materials.end()) dbMid = rule.mid;
                } else if (!rule.match.empty() && rule.match != "*") {
                    std::string ml = md_lowerStr(rule.match);
                    for (auto& kv2 : db.materials) {
                        if (md_lowerStr(kv2.second.name).find(ml) != std::string::npos ||
                            md_lowerStr(kv2.second.tag).find(ml) != std::string::npos) {
                            dbMid = kv2.first;
                            break;
                        }
                    }
                }
                if (dbMid <= 0) continue;

                // Always assign fresh MID so other parts sharing old MID are unaffected
                int newMid = bumpId(maxMid, "재질 번호");
                {
                    const int cw = mw_cardW(rawLines_, 0);   // PART 카드 칸 폭(LONG 이면 20) — MID 는 셋째 칸
                    rawLines_[j] = md_setField(rawLines_[j], 2 * cw, cw, newMid);
                }

                // Remove this title from old matBlock to prevent duplicate matching in step 4
                if (partMid > 0) {
                    for (auto& blk : matBlocks) {
                        if (blk.mid != partMid) continue;
                        auto& pt = blk.partTitles;
                        pt.erase(std::remove(pt.begin(), pt.end(), title), pt.end());
                    }
                }

                // Create a virtual MAT block for this new MID
                MdMatBlock vblk;
                vblk.mid = newMid;
                vblk.titleText = title;
                vblk.partTitles.push_back(title);
                vblk.startLine = -1; // no existing MAT lines to remove
                vblk.endLine = -1;
                matBlocks.push_back(vblk);

                std::string msg = "[matdb] part \"" + title + "\"";
                if (partMid == 0) msg += " (MID=0)";
                else msg += " (MID=" + std::to_string(partMid) + ")";
                msg += " → new MID=" + std::to_string(newMid) +
                       " → DB " + db.materials[dbMid].name +
                       " (MID=" + std::to_string(dbMid) + ")";
                infoMessages.push_back(msg);
                break; // first matching rule wins
            }
        }
        maxMaterialId_ = std::max(maxMaterialId_, maxMid);   // 낸 번호를 공용 커서에 올린다 — 뒤 op 이 다시 내지 않게
    }

    // 4. Match each MAT block to DB
    struct MatchInfo {
        int modelMid;
        int dbMid;
        std::string matType;
        bool thermal;
        int blockIdx;
    };
    std::vector<MatchInfo> matches;
    std::set<int> matchedMids;
    std::set<int> orphanMids;   // 모든 파트가 새 MID 로 옮겨 지우기만 하는 재질(DB 카드로 바꿔 넣지 않는다)
    // COMPOSITE 층이 가리키는 MID 는 파트가 없어도 고아가 아니다 — 지우면 층 카드가 없는 재질을 가리킨다(D17 · 2026-12-04)
    const std::set<int> plyMids = compositePlyMids(rawLines_);

    for (int bi = 0; bi < (int)matBlocks.size(); ++bi) {
        auto& blk = matBlocks[bi];
        int dbMid = 0;
        std::string matType = op.globalMatType.empty() ? "" : md_normalizeMatType(op.globalMatType);
        bool thermal = op.globalThermal;

        if (!op.rules.empty()) {
            // Apply rules in order — last match wins (allows override stacking)
            for (auto& rule : op.rules) {
                int m = md_matchRule(blk, rule, db);
                if (m > 0) {
                    dbMid = m;
                    if (!rule.matType.empty()) matType = md_normalizeMatType(rule.matType);
                    if (rule.thermalOverride >= 0) thermal = (rule.thermalOverride != 0);
                }
            }
        } else {
            dbMid = md_autoMatchDb(blk.titleText, blk.mid, db);
        }

        if (dbMid <= 0) {
            // Skip warning for orphan MAT blocks (all referencing parts reassigned to new MIDs)
            if (blk.partTitles.empty() && blk.startLine >= 0 && !plyMids.count(blk.mid)) {
                // Mark orphan MAT block for deletion
                matchedMids.insert(blk.mid);
                orphanMids.insert(blk.mid);
            } else {
                infoMessages.push_back("[matdb] WARNING: No DB match for MID=" +
                    std::to_string(blk.mid) + " (" + blk.titleText + ")");
            }
            continue;
        }

        // Validate mat_type exists in DB
        auto dit = db.materials.find(dbMid);
        if (dit == db.materials.end()) continue;
        // If no mat_type specified, use the DB material's default type
        if (matType.empty())
            matType = md_normalizeMatType(dit->second.defaultMatType);
        if (dit->second.cardsStructural.find(matType) == dit->second.cardsStructural.end()) {
            errorMessage_ = "[matdb] ERROR: DB MID=" + std::to_string(dbMid) +
                " (" + dit->second.name + ") has no card for " + matType +
                ". Available: ";
            for (auto& ck : dit->second.cardsStructural)
                errorMessage_ += ck.first + " ";
            return false;
        }

        // Check thermal card availability
        if (thermal && dit->second.cardThermal.empty()) {
            infoMessages.push_back("[matdb] WARNING: No thermal card for DB MID=" +
                std::to_string(dbMid) + ", skipping thermal for this material");
            thermal = false;
        }

        matches.push_back({blk.mid, dbMid, matType, thermal, bi});
        matchedMids.insert(blk.mid);
    }

    if (matches.empty()) {
        infoMessages.push_back("[matdb] WARNING: No materials matched");
        return true;
    }

    // 5b. 지우기만 하는 고아 재질의 MID 꼴 덧붙임(EROSION · GISSMO … — 첫 칸이 MID)도 지운다(3차 3판 L-11 · matswap 과 같다). 바꿔 넣는
    //     MID 는 그 번호가 남아 덧붙임이 새 DB 재질에 붙는다(예전 그대로). 예전엔 고아 재질만 지워 덧붙임이 없는 재질을 가리켰다(rc 0)
    for (int mid : orphanMids) {
        bool replaced = false;
        for (const auto& mi : matches) if (mi.modelMid == mid) replaced = true;
        if (replaced) continue;
        const int n = matids::removeMidAddOns(rawLines_, mid);
        if (n > 0)
            infoMessages.push_back("[matdb] Removed " + std::to_string(n) + " *MAT_ADD_* card(s) of orphan MID=" + std::to_string(mid) +
                                   " (재질이 덱에서 사라졌다)");
    }

    // 6. Remove old MAT blocks (mark with sentinel, reverse order)
    // Also remove existing thermal blocks for matched MIDs
    const std::string DEL = "\x01""DEL";
    // 맞춘 MID 의 구조 재질 정의만 지운다 — 한 키워드 아래 쌓인 다른 재질은 둔다(공용 재질 훑기 `matids` · 11-08 (g)). 예전엔 블록의 첫 카드
    // MID 가 맞으면 블록째 지워 쌓인 둘째 재질이 사라졌다(그 재질을 쓰던 파트가 미정의 재질 · rc 0). 블록의 묶음이 다 맞으면 블록째다
    {
        const auto cut = matids::definitionMask(rawLines_, matchedMids);
        for (size_t li = 0; li < cut.size(); ++li)
            if (cut[li]) rawLines_[li] = DEL;
    }

    // 6b. Strip pre-existing damping cards when any damping rescale option is
    // active. Without this, model-baked damping (e.g. VALDMP=3.142e+00 from a
    // prior matdb run or hand authoring) survives and LS-DYNA applies BOTH
    // the stale card AND the freshly emitted card to the same PART -- the
    // user just sees the smaller stale value and assumes nothing changed.
    // We strip *DAMPING_PART_MASS_SET and *DAMPING_PART_STIFFNESS_SET keyword
    // blocks (their continuation lines until the next *KEYWORD). The
    // associated *SET_PART_LIST cards are LEFT ALONE because they may be
    // referenced by other features (CONTACT, BOUNDARY, etc.).
    const bool stripExistingDamping =
        (std::fabs(dampCfg.scale - 1.0) > 1e-12) ||
        (dampCfg.floor > 0.0) ||
        dampCfg.applyAll ||
        !op.dampingPreset.empty();
    int strippedDampingBlocks = 0;
    if (stripExistingDamping) {
        int i = 0;
        while (i < (int)rawLines_.size()) {
            std::string up = mw_upper(mw_trim(rawLines_[i]));
            // Catch every DAMPING_PART_* variant (with/without _SET, with/
            // without _TITLE). LS-DYNA models exported by HyperWorks /
            // ANSA / etc. mix these freely, and missing one means stale
            // VALDMP values survive into the new model.
            bool isDamp =
                deckscan::isKeywordLine(rawLines_[i]) && ((up.rfind("*DAMPING_PART_MASS", 0) == 0) ||
                (up.rfind("*DAMPING_PART_STIFFNESS", 0) == 0));   // 1열 규칙(3차 7판)
            if (!isDamp) { ++i; continue; }
            // mark this keyword + all data/comment lines until next *KEYWORD
            int j = i;
            rawLines_[j++] = DEL;
            while (j < (int)rawLines_.size()) {
                std::string lt = mw_trim(rawLines_[j]);
                if (deckscan::isKeywordLine(rawLines_[j])) break;
                rawLines_[j++] = DEL;
            }
            ++strippedDampingBlocks;
            i = j;
        }
        if (strippedDampingBlocks > 0) {
            infoMessages.push_back("[matdb] Stripped " +
                std::to_string(strippedDampingBlocks) +
                " pre-existing *DAMPING_PART_* card(s)");
        }
    }

    // Remove existing *MAT_THERMAL_* and *MAT_ADD_THERMAL_EXPANSION for matched MIDs
    // 열 카드는 그 번호(TMID = MID — matdb 가 넣는 꼴)의 새 열 카드를 넣는 MID(thermal 켬)면 바꿔 넣고, thermal 이 꺼진 MID 는 `*PART` TMID 가
    // 가리키면 남긴다(11-08 (e) — 예전엔 thermal: false 여도 같은 번호 열 카드를 지워 `*PART` TMID 가 없는 열 재질을 가리켰다 · 이름 꼴 ·
    // 번호 이름 둘 다). 아무 파트도 가리키지 않는 것은 예전처럼 지운다
    std::set<int> thermalOnMids;
    for (const auto& mi : matches)
        if (mi.thermal) thermalOnMids.insert(mi.modelMid);
    const auto mainRefs = md_partThermalRefs(rawLines_);
    std::vector<MdPartThermalRef> inclRefs;
    std::set<int> inclThermal;   // 인클루드 파일이 정의한 열 카드 TMID — matdb 는 인클루드를 고치지 않는다
    for (const auto& f : incl_.files) {
        const auto r = md_partThermalRefs(f.lines, mw_cardW(rawLines_, 0));   // 인클루드는 주 덱의 폭
        inclRefs.insert(inclRefs.end(), r.begin(), r.end());
        const auto t = md_thermalTmids(f.lines, mw_cardW(rawLines_, 0));
        inclThermal.insert(t.begin(), t.end());
    }
    std::set<int> partTmids;
    for (const auto& r : mainRefs) partTmids.insert(r.tmid);
    for (const auto& r : inclRefs) partTmids.insert(r.tmid);
    // 새 열 카드의 TMID — 보통 그 MID(matdb 의 꼴 · TMID = MID)이고 그 번호의 옛 열 카드를 바꿔 넣는다. 그 번호를 **다시 매기지 않는 파트**가
    // 가리키면(다른 MID 의 *PART — 주 덱에서 이번에 TMID 를 잇는 파트는 빼고 · 인클루드의 파트) 또는 그 번호의 열 카드가 인클루드에 있으면, 옛
    // 카드를 두고 새 카드에 빈 TMID 를 준다 — `*PART` TMID 가 가리키는 열 카드는 MID 연산이 지우지 않는다(적대적 검토 11-08 S5 — 예전엔 PID 2 가
    // 가리키는 `*MAT_T01 1` 을 MID 1 의 DB 열 카드로 바꿔 넣어 PID 2 의 열 물성이 조용히 바뀌었다 · rc 0 · --strict rc 0)
    std::map<int, int> newTmidOf;
    {
        std::set<int> taken = md_thermalTmids(rawLines_);
        taken.insert(inclThermal.begin(), inclThermal.end());
        taken.insert(partTmids.begin(), partTmids.end());
        taken.insert(thermalOnMids.begin(), thermalOnMids.end());
        int next = taken.empty() ? 1 : *taken.rbegin() + 1;
        for (int m : thermalOnMids) {
            std::vector<int> others;
            for (const auto& r : mainRefs)
                if (r.tmid == m && r.mid != m && !thermalOnMids.count(r.mid)) others.push_back(r.pid);
            for (const auto& r : inclRefs)
                if (r.tmid == m && r.mid != m) others.push_back(r.pid);
            if (others.empty() && !inclThermal.count(m)) {
                newTmidOf[m] = m;
                continue;
            }
            newTmidOf[m] = next++;
            std::string who;
            for (int pid : others) who += (who.empty() ? "" : ", ") + std::to_string(pid);
            infoMessages.push_back("[matdb] kept thermal card TMID=" + std::to_string(m) + " — " +
                                   (others.empty() ? std::string("그 열 카드가 인클루드 파일에 있다(인클루드는 고치지 않는다)")
                                                   : "다른 MID 의 *PART(PID " + who + ")가 가리킨다") +
                                   " · MID " + std::to_string(m) + " 의 새 열 카드는 TMID " + std::to_string(newTmidOf[m]) +
                                   "(그 MID 를 쓰는 파트의 TMID 를 잇는다)");
        }
    }
    for (int i = 0; i < (int)rawLines_.size(); ++i) {
        std::string t = mw_trim(rawLines_[i]);
        if (!deckscan::isKeywordLine(rawLines_[i])) continue;
        std::string u = mw_upper(t);
        bool isThermal = cards::isThermalMaterialKeyword(u);   // 번호 이름 *MAT_T01~T18 도(11-08 #3 — 남아 같은 TMID 가 둘이 됐다)
        bool isExpansion = (u.find("*MAT_ADD_THERMAL_EXPANSION") == 0);
        if (!isThermal && !isExpansion) continue;

        bool hasT = (u.find("_TITLE") != std::string::npos);
        int j = i + 1;
        bool st = false;
        while (j < (int)rawLines_.size()) {
            std::string lt = mw_trim(rawLines_[j]);
            if (lt.empty() || lt[0] == '$') { ++j; continue; }
            if (deckscan::isKeywordLine(rawLines_[j])) break;
            if (hasT && !st) { st = true; ++j; continue; }
            auto toks = mw_tok10(rawLines_[j], mw_cardW(rawLines_, 0));
            if (!toks.empty()) {
                int id = 0;
                try { id = std::stoi(toks[0]); } catch (...) {}
                if (matchedMids.count(id) || isExpansion) {
                    // thermal: id=TMID → check matchedMids directly
                    // expansion: id=PID → resolve PID→MID
                    bool shouldRemove = false;
                    if (isThermal) {
                        shouldRemove = matchedMids.count(id) > 0;
                        if (shouldRemove && !thermalOnMids.count(id) && partTmids.count(id)) {
                            shouldRemove = false;
                            infoMessages.push_back("[matdb] kept thermal card TMID=" + std::to_string(id) +
                                                   " — *PART TMID 가 가리킨다(thermal 이 꺼져 새 열 카드를 넣지 않는다 · 그 열 물성은 바꾸기 전 재질의 것이다)");
                        }
                        if (shouldRemove && thermalOnMids.count(id) && newTmidOf[id] != id) shouldRemove = false;   // 위에서 알렸다(S5)
                    } else {
                        // expansion: id is PID, find its MID
                        auto info = mw_getPartInfo(rawLines_, id);
                        if (info.dataLine >= 0) {
                            auto ptoks = mw_tok10(rawLines_[info.dataLine], mw_cardW(rawLines_, 0));
                            if (ptoks.size() > 2) {
                                int pmid = 0;
                                try { pmid = std::stoi(ptoks[2]); } catch (...) {}
                                shouldRemove = matchedMids.count(pmid) > 0;
                            }
                        }
                    }
                    if (shouldRemove) {
                        int end = j + 1;
                        while (end < (int)rawLines_.size()) {
                            std::string et = mw_trim(rawLines_[end]);
                            if (deckscan::isKeywordLine(rawLines_[end])) break;
                            ++end;
                        }
                        for (int li = i; li < end; ++li) rawLines_[li] = DEL;
                    }
                }
            }
            break;
        }
    }

    // 감쇠 세트의 SID 는 공용 세트 커서로 낸다(3차 3판 L-16) — 단독 matdb 는 멤버 커서를 채우지 않는 길(`loadRawOnly`)로 읽으므로 여기서
    // 주 덱 · 인클루드의 세트 번호 위로 올린다(assemble 길은 이미 그 위다)
    maxSetId_ = std::max({maxSetId_, cur_scanMaxSetId(rawLines_), inclMax([](const std::vector<std::string>& L) { return cur_scanMaxSetId(L); })});

    // 7. Build new cards to insert
    std::vector<std::string> insertCards;
    int structCount = 0, thermalCount = 0, expansionCount = 0, dampingCount = 0;
    // Track which PIDs received damping cards from the main matdb loop, so the
    // apply-to-all-parts pass below can fill in defaults for the rest.
    std::set<int> pidsWithDamping;

    for (auto& mi : matches) {
        auto& dbMat = db.materials[mi.dbMid];

        // Structural card
        auto structLines = md_substituteCardMid(dbMat.cardsStructural[mi.matType], mi.modelMid);
        for (auto& sl : structLines) insertCards.push_back(sl);
        ++structCount;

        // Thermal cards
        if (mi.thermal) {
            // *MAT_THERMAL_ISOTROPIC
            if (!dbMat.cardThermal.empty()) {
                auto thermalLines = md_substituteCardTmid(dbMat.cardThermal, newTmidOf[mi.modelMid]);
                for (auto& tl : thermalLines) insertCards.push_back(tl);
                ++thermalCount;
            }

            // *MAT_ADD_THERMAL_EXPANSION — one per PID
            if (!dbMat.cardThermalExpansion.empty()) {
                auto pids = mw_getPidsByMid(rawLines_, {mi.modelMid});
                for (int pid : pids) {
                    auto expLines = md_substituteCardPid(dbMat.cardThermalExpansion, pid);
                    for (auto& el : expLines) insertCards.push_back(el);
                    ++expansionCount;
                }
            }

            // Update *PART TMID field
            auto pids = mw_getPidsByMid(rawLines_, {mi.modelMid});
            for (int pid : pids) {
                auto info = mw_getPartInfo(rawLines_, pid);
                if (info.dataLine >= 0)
                    rawLines_[info.dataLine] = md_updatePartTmid(rawLines_[info.dataLine], newTmidOf[mi.modelMid], mw_cardW(rawLines_, 0));
            }
        }

        // Damping cards (Explicit numerical: SET_PART_LIST + DAMPING_PART_MASS/STIFFNESS)
        if (!dbMat.cardDamping.empty()) {
            auto pids = mw_getPidsByMid(rawLines_, {mi.modelMid});
            if (!pids.empty()) {
                auto dampLines = md_substituteDampingCard(
                    dbMat.cardDamping, mi.dbMid, bumpId(maxSetId_, "세트 번호"), pids,
                    dampCfg.scale, dampCfg.floor);
                insertCards.push_back("$");
                insertCards.push_back("$ Damping for MID " + std::to_string(mi.modelMid)
                                       + " (alpha scale=" + std::to_string(dampCfg.scale)
                                       + " floor=" + std::to_string(dampCfg.floor) + ")");
                for (auto& dl : dampLines) insertCards.push_back(dl);
                ++dampingCount;
                // Compute the alpha actually written so each PID is logged.
                double appliedAlpha = dbMat.dampAlpha * dampCfg.scale;
                if (appliedAlpha < dampCfg.floor) appliedAlpha = dampCfg.floor;
                for (int pid : pids) {
                    pidsWithDamping.insert(pid);
                    char buf[256];
                    std::snprintf(buf, sizeof(buf),
                        "[matdb]   PID %-6d  matType=%-32s  damping a=%.3e b=%.3e  (DB %s)",
                        pid, mi.matType.c_str(),
                        appliedAlpha, dbMat.dampBeta, dbMat.name.c_str());
                    infoMessages.push_back(buf);
                }
            }
        }
    }

    // 7b. Default damping for unmatched PIDs (apply_to_all_parts).
    //     Every PART in the model that did NOT get damping from the matdb
    //     swap above receives a baseline DAMPING_PART_MASS_SET with
    //     alpha = floor and a small fixed beta. Ensures the entire model
    //     has at least minimum noise dissipation in explicit drop simulation.
    int defaultDampingCount = 0;
    if (dampCfg.applyAll && dampCfg.floor > 0.0) {
        auto allPids = md_enumerateAllPids(rawLines_);
        for (int pid : allPids) {
            if (pidsWithDamping.count(pid)) continue;
            auto dampLines = md_buildDefaultDampingForPid(pid, bumpId(maxSetId_, "세트 번호"), dampCfg.floor);
            for (auto& dl : dampLines) insertCards.push_back(dl);
            ++defaultDampingCount;
            char buf[256];
            std::snprintf(buf, sizeof(buf),
                "[matdb]   PID %-6d  matType=%-32s  damping a=%.3e b=%.3e  (default, no DB match)",
                pid, "(unmatched)", dampCfg.floor, 0.01);
            infoMessages.push_back(buf);
        }
    }

    // 8. Remove sentinel-marked lines from deletions
    std::vector<std::string> cleanLines;
    cleanLines.reserve(rawLines_.size());
    for (auto& ln : rawLines_) {
        if (ln != DEL) cleanLines.push_back(ln);
    }
    rawLines_ = std::move(cleanLines);

    // 9. Insert new cards before the first *END(없으면 끝) — 공용 첫 *END 찾기(1열 규칙 · 2026-11-08)
    //    재질 DB 카드는 표준 폭이다 — LONG(20 칸) 덱이면 넓혀 넣는다(2026-11-22)
    widenGeneratedCards(insertCards, deckFieldWidth(rawLines_));
    rawLines_.insert(rawLines_.begin() + static_cast<std::ptrdiff_t>(deckscan::firstEndLine(rawLines_)),
                     insertCards.begin(), insertCards.end());

    infoMessages.push_back("[matdb] Replaced " + std::to_string(structCount) + " structural MAT cards");
    if (thermalCount > 0)
        infoMessages.push_back("[matdb] Inserted " + std::to_string(thermalCount) + " thermal + " +
            std::to_string(expansionCount) + " expansion cards, TMID updated");
    if (dampingCount > 0)
        infoMessages.push_back("[matdb] Inserted " + std::to_string(dampingCount)
                                + " damping sets (matched MIDs)");
    if (defaultDampingCount > 0)
        infoMessages.push_back("[matdb] Inserted " + std::to_string(defaultDampingCount)
                                + " default damping sets (apply_to_all_parts)");

    return true;
}

// ============================================================================
//  applyLoad helpers
// ============================================================================

namespace {

struct LdFaceInfo {
    std::array<int,4> nodeIds;
    double verts[4][3];
    double normal[3];
    double area;
    double centroid[3];
    int nVerts; // 3 or 4
};

static double ld_mag(const double v[3]) {
    return std::sqrt(v[0]*v[0] + v[1]*v[1] + v[2]*v[2]);
}

static double ld_dot(const double a[3], const double b[3]) {
    return a[0]*b[0] + a[1]*b[1] + a[2]*b[2];
}

// Extract outer surface faces from baseMesh_ elements for given PID
static std::vector<std::array<int,4>> ld_extractSurface(
        const KooRemapper::Mesh& mesh, int pid) {
    std::vector<std::array<int,4>> faces;
    std::map<std::array<int,4>, std::pair<int, std::array<int,4>>> faceMap;

    for (const auto& [eid, elem] : mesh.getElements()) {
        if (elem.partId != pid) continue;
        for (int fi : elem.getValidFaceIndices()) {
            auto fn = elem.getFaceNodeIds(fi);
            std::array<int,4> winding = {fn[0], fn[1], fn[2], fn[3]};
            std::array<int,4> key = winding;
            std::sort(key.begin(), key.end());
            auto it = faceMap.find(key);
            if (it == faceMap.end()) faceMap[key] = {1, winding};
            else it->second.first++;
        }
    }
    for (const auto& [key, val] : faceMap) {
        if (val.first == 1) faces.push_back(val.second);
    }
    return faces;
}

// Build face info with normals and areas
static std::vector<LdFaceInfo> ld_buildFaceInfo(
        const std::vector<std::array<int,4>>& faces,
        const KooRemapper::Mesh& mesh) {
    std::vector<LdFaceInfo> infos;
    infos.reserve(faces.size());
    for (const auto& f : faces) {
        LdFaceInfo fi;
        fi.nodeIds = f;
        bool isTri = (f[3] == f[2] || f[3] == 0);
        fi.nVerts = isTri ? 3 : 4;

        bool valid = true;
        for (int k = 0; k < fi.nVerts; ++k) {
            const auto* nd = mesh.getNode(f[k]);
            if (!nd) { valid = false; break; }
            fi.verts[k][0] = nd->position.x;
            fi.verts[k][1] = nd->position.y;
            fi.verts[k][2] = nd->position.z;
        }
        if (!valid) continue;

        // For triangles, copy v2 to v3
        if (isTri) {
            fi.verts[3][0] = fi.verts[2][0];
            fi.verts[3][1] = fi.verts[2][1];
            fi.verts[3][2] = fi.verts[2][2];
        }

        // Normal via cross product of diagonals (works for tri and quad)
        double d1[3] = {fi.verts[2][0]-fi.verts[0][0], fi.verts[2][1]-fi.verts[0][1], fi.verts[2][2]-fi.verts[0][2]};
        double d2[3] = {fi.verts[3][0]-fi.verts[1][0], fi.verts[3][1]-fi.verts[1][1], fi.verts[3][2]-fi.verts[1][2]};
        fi.normal[0] = d1[1]*d2[2] - d1[2]*d2[1];
        fi.normal[1] = d1[2]*d2[0] - d1[0]*d2[2];
        fi.normal[2] = d1[0]*d2[1] - d1[1]*d2[0];

        double mag = ld_mag(fi.normal);
        fi.area = mag * 0.5;
        if (mag > 1e-30) {
            fi.normal[0] /= mag;
            fi.normal[1] /= mag;
            fi.normal[2] /= mag;
        }

        // Centroid
        fi.centroid[0] = fi.centroid[1] = fi.centroid[2] = 0;
        for (int k = 0; k < fi.nVerts; ++k) {
            fi.centroid[0] += fi.verts[k][0];
            fi.centroid[1] += fi.verts[k][1];
            fi.centroid[2] += fi.verts[k][2];
        }
        fi.centroid[0] /= fi.nVerts;
        fi.centroid[1] /= fi.nVerts;
        fi.centroid[2] /= fi.nVerts;

        infos.push_back(fi);
    }
    return infos;
}

// Filter faces by direction+angle tolerance
static std::vector<int> ld_filterByDirection(
        const std::vector<LdFaceInfo>& infos,
        const double dir[3], double angleTolDeg) {
    std::vector<int> indices;
    double dirMag = ld_mag(dir);
    if (dirMag < 1e-30) return indices;
    double udir[3] = {dir[0]/dirMag, dir[1]/dirMag, dir[2]/dirMag};
    double cosLimit = std::cos(angleTolDeg * 3.14159265358979323846 / 180.0);

    for (int i = 0; i < (int)infos.size(); ++i) {
        double dot = ld_dot(infos[i].normal, udir);
        // Select faces whose normals are within angle tolerance of the direction
        // Use absolute dot to catch both orientations
        if (std::abs(dot) >= cosLimit) {
            indices.push_back(i);
        }
    }
    return indices;
}

// Resolve part name -> PID from rawLines
static int ld_resolvePid(const std::vector<std::string>& rawLines,
                          int pid, const std::string& partName) {
    if (pid > 0) return pid;
    if (partName.empty()) return 0;

    std::string upperName = partName;
    std::transform(upperName.begin(), upperName.end(), upperName.begin(),
                   [](unsigned char c) { return (char)std::toupper(c); });

    bool inPart = false;
    bool needTitle = true;
    bool titleMatched = false;
    for (const auto& line : rawLines) {
        if (!line.empty() && line[0] == '*') {
            std::string up = line;
            for (auto& c : up) c = (char)std::toupper((unsigned char)c);
            if (up.find("*PART") == 0 && (up.size() == 5 || up[5] == '\r' || up[5] == '_')) {
                inPart = true;
                needTitle = true;
                titleMatched = false;
                continue;
            }
            inPart = false;
            continue;
        }
        if (!inPart) continue;
        if (!line.empty() && line[0] == '$') continue;
        if (needTitle) {
            std::string upperTitle = line;
            std::transform(upperTitle.begin(), upperTitle.end(), upperTitle.begin(),
                           [](unsigned char c) { return (char)std::toupper(c); });
            titleMatched = (upperTitle.find(upperName) != std::string::npos);
            needTitle = false;
            continue;
        }
        // Data line
        if (titleMatched) {
            std::istringstream iss(line);
            int foundPid = 0;
            if (iss >> foundPid) return foundPid;
        }
        inPart = false;
    }
    return 0;
}

// Find max *DEFINE_CURVE ID
// ⚠ **`_TITLE` 을 건너뛰어야 한다**(`ld_findMaxSetSegmentId` 와 같은 맹점이었다, 2026-10-16). 제목줄을
// LCID 줄로 읽어 `*DEFINE_CURVE_TITLE` 의 LCID 를 못 셌다 — 새 곡선이 그 번호를 **다시** 냈다(재현: 덱의
// `*DEFINE_CURVE_TITLE` LCID 1 옆에 load 가 LCID 1 을 또 냈다, rc 0). 같은 파일의 `mw_scanMaxId` 는 이미 건넌다.
static int ld_findMaxCurveId(const std::vector<std::string>& rawLines) {
    int maxId = 0;
    bool inCurve = false;
    bool needData = false;
    bool needTitle = false;
    for (const auto& line : rawLines) {
        if (!line.empty() && line[0] == '*') {
            std::string up = line;
            for (auto& c : up) c = (char)std::toupper((unsigned char)c);
            if (up.find("*DEFINE_CURVE") == 0) {
                inCurve = true;
                needData = true;
                needTitle = (up.find("_TITLE") != std::string::npos);
                continue;
            }
            inCurve = false;
            continue;
        }
        if (!inCurve || !needData) continue;
        if (!line.empty() && line[0] == '$') continue;
        if (needTitle) { needTitle = false; continue; }
        needData = false;
        inCurve = false;
        std::istringstream iss(line);
        int id = 0;
        if (iss >> id && id > maxId) maxId = id;
    }
    return maxId;
}

// Find max *SET_SEGMENT ID
// 기존 `*SET_SEGMENT` 의 최대 SID. 새 세그먼트 세트를 그 다음 번호부터 발행한다.
//
// ⚠ **`_TITLE` 을 건너뛰어야 한다.** 예전에는 그러지 않아 `*SET_SEGMENT_TITLE` 블록에 들어간 뒤
// **제목줄**을 SID 줄로 읽었다. `iss >> id` 가 실패해 max 가 0 으로 남고, 새 세트가 1 부터 시작해
// **같은 타입 SID 가 중복**된다. `_COLLECT` 가 없으면 LS-DYNA 는 error termination 한다.
//
// 실측(2026-09-28): 커밋된 `examples/load/mesh_contact_load.k` 에 `*SET_SEGMENT_TITLE` SID **1 이
// 두 장**(26274줄 contact detect · 37535줄 load) 있었다. 우리 산출물이 불법 덱이었다.
// 규약은 `bc_findMaxSetNodeId`(:14451) 를 그대로 따른다 — 새 판정을 만들지 않는다.
static int ld_findMaxSetSegmentId(const std::vector<std::string>& rawLines) {
    int maxId = 0;
    bool inSet = false;
    bool needData = false;
    bool needTitle = false;
    for (const auto& line : rawLines) {
        if (!line.empty() && line[0] == '*') {
            std::string up = line;
            for (auto& c : up) c = (char)std::toupper((unsigned char)c);
            if (up.find("*SET_SEGMENT") == 0) {
                inSet = true;
                needTitle = (up.find("_TITLE") != std::string::npos);
                needData = true;
                continue;
            }
            inSet = false;
            continue;
        }
        if (!inSet || !needData) continue;
        if (!line.empty() && line[0] == '$') continue;
        if (needTitle) { needTitle = false; continue; }
        needData = false;
        inSet = false;
        std::istringstream iss(line);
        int id = 0;
        if (iss >> id && id > maxId) maxId = id;
    }
    return maxId;
}

// Generate *DEFINE_CURVE card
static std::string ld_generateDefineCurve(int lcid,
        const std::vector<KooRemapper::LoadCurvePoint>& points) {
    std::ostringstream ss;
    ss << "*DEFINE_CURVE\n";
    ss << "$#    lcid      sidr       sfa       sfo      offa      offo    dattyp     lcint\n";
    char buf[128];
    snprintf(buf, sizeof(buf), "%10d%10d%10s%10s%10s%10s%10d%10d",
             lcid, 0, "1.0", "1.0", "0.0", "0.0", 0, 0);
    ss << buf << "\n";
    ss << "$#                a1                  o1\n";
    for (const auto& pt : points) {
        snprintf(buf, sizeof(buf), "%20.10E%20.10E", pt.time, pt.value);
        ss << buf << "\n";
    }
    return ss.str();
}

// Generate *SET_SEGMENT_TITLE card
static std::string ld_generateSetSegment(int setId,
        const std::vector<std::array<int,4>>& faces,
        const std::string& title = "") {
    std::ostringstream ss;
    if (title.empty())
        ss << "*SET_SEGMENT\n";
    else
        ss << "*SET_SEGMENT_TITLE\n" << title << "\n";
    ss << "$#     sid       da1       da2       da3       da4\n";
    char buf[90];
    snprintf(buf, sizeof(buf), "%10d  0.000000  0.000000  0.000000  0.000000", setId);
    ss << buf << "\n";
    ss << "$#      n1        n2        n3        n4\n";
    for (const auto& f : faces) {
        snprintf(buf, sizeof(buf), "%10d%10d%10d%10d", f[0], f[1], f[2], f[3]);
        ss << buf << "\n";
    }
    return ss.str();
}

// Generate *LOAD_SEGMENT_SET card
static std::string ld_generateLoadSegmentSet(int ssid, int lcid, double sf) {
    std::ostringstream ss;
    ss << "*LOAD_SEGMENT_SET\n";
    ss << "$#    ssid      lcid        sf        at\n";
    char buf[90];
    snprintf(buf, sizeof(buf), "%10d%10d%10.4f%10.1f", ssid, lcid, sf, 0.0);
    ss << buf << "\n";
    return ss.str();
}

// Find tied contacts involving a PID, return their segment set IDs
// foundPartBased: set true when contact uses SSTYP=3 (part ID, no segment set)
static std::vector<int> ld_findTiedContactSegSets(
        const std::vector<std::string>& rawLines,
        int pid, int contactId, bool& foundPartBased) {
    std::vector<int> ssids;
    foundPartBased = false;
    bool inContact = false;
    bool isTied = false;
    bool hasTitle = false;
    bool needTitle = false;
    int cardNum = 0;
    int ssid=0, msid=0, sstyp=0, mstyp=0;
    int contactCounter = 0;
    std::string contactTitle;

    auto processContact = [&]() {
        if (!isTied) return;
        bool matchSlave = false, matchMaster = false;
        if (contactId > 0) {
            if (contactCounter == contactId) { matchSlave = true; matchMaster = true; }
        } else {
            if (sstyp == 3 && ssid == pid) matchSlave = true;
            if (mstyp == 3 && msid == pid) matchMaster = true;
            // SSTYP=0: check title for PID reference (e.g. "AUTO_PID10_PID11")
            if (!matchSlave && !matchMaster && !contactTitle.empty()) {
                std::string pidStr = "PID" + std::to_string(pid);
                if (contactTitle.find(pidStr) != std::string::npos) {
                    matchSlave = true;
                    matchMaster = true;
                }
            }
        }
        if (matchSlave) {
            if (sstyp == 0 || sstyp == 2) ssids.push_back(ssid);
            else if (sstyp == 3) foundPartBased = true;
        }
        if (matchMaster) {
            if (mstyp == 0 || mstyp == 2) ssids.push_back(msid);
            else if (mstyp == 3) foundPartBased = true;
        }
    };

    for (int i = 0; i < (int)rawLines.size(); ++i) {
        const auto& line = rawLines[i];
        if (!line.empty() && line[0] == '*') {
            if (inContact) processContact();

            std::string up = line;
            for (auto& c : up) c = (char)std::toupper((unsigned char)c);
            if (up.find("*CONTACT_") == 0) {
                inContact = true;
                isTied = (up.find("TIED") != std::string::npos);
                hasTitle = (up.find("_TITLE") != std::string::npos ||
                            up.find("_ID") != std::string::npos);
                needTitle = hasTitle;
                cardNum = 0;
                ssid = msid = sstyp = mstyp = 0;
                contactCounter++;
                contactTitle.clear();
                continue;
            }
            inContact = false;
            continue;
        }
        if (!inContact) continue;
        if (!line.empty() && line[0] == '$') continue;
        if (needTitle) {
            contactTitle = line;
            // Trim
            while (!contactTitle.empty() && (contactTitle.back() == ' ' || contactTitle.back() == '\r'))
                contactTitle.pop_back();
            needTitle = false;
            continue;
        }
        cardNum++;
        if (cardNum == 1) {
            auto tok = [&](int start, int len) -> int {
                if (start >= (int)line.size()) return 0;
                std::string s = line.substr(start, std::min(len, (int)line.size()-start));
                try { return std::stoi(s); } catch(...) { return 0; }
            };
            ssid  = tok(0, 10);
            msid  = tok(10, 10);
            sstyp = tok(20, 10);
            mstyp = tok(30, 10);
        }
    }
    if (inContact) processContact();
    return ssids;
}

// Parse existing segment set faces from rawLines
static std::vector<std::array<int,4>> ld_parseSetSegmentFaces(
        const std::vector<std::string>& rawLines, int setId) {
    std::vector<std::array<int,4>> faces;
    bool inSet = false;
    bool needTitle = false;
    bool needData = true;
    bool foundHeader = false;
    for (const auto& line : rawLines) {
        if (!line.empty() && line[0] == '*') {
            std::string up = line;
            for (auto& c : up) c = (char)std::toupper((unsigned char)c);
            if (up.find("*SET_SEGMENT") == 0) {
                if (inSet && foundHeader) return faces;
                inSet = true;
                needTitle = (up.find("_TITLE") != std::string::npos);
                needData = true;
                foundHeader = false;
                continue;
            }
            if (inSet && foundHeader) return faces;
            inSet = false;
            continue;
        }
        if (!inSet) continue;
        if (!line.empty() && line[0] == '$') continue;
        if (needTitle) { needTitle = false; continue; }
        if (needData) {
            std::istringstream iss(line);
            int sid = 0;
            if (iss >> sid && sid == setId) foundHeader = true;
            needData = false;
            continue;
        }
        if (!foundHeader) { inSet = false; continue; }
        auto tok = [&](int start, int len) -> int {
            if (start >= (int)line.size()) return 0;
            std::string s = line.substr(start, std::min(len, (int)line.size()-start));
            try { return std::stoi(s); } catch(...) { return 0; }
        };
        int n1 = tok(0,10), n2 = tok(10,10), n3 = tok(20,10), n4 = tok(30,10);
        if (n1 > 0 && n2 > 0 && n3 > 0) {
            faces.push_back({n1, n2, n3, n4});
        }
    }
    return faces;
}

} // anonymous namespace

// ── applyLoad() main ────────────────────────────────────────
bool ModelAssembler::applyLoad(const LoadOperation& op) {
    // 대상이 인클루드 안에만 있으면 멈춘다 — 주 덱만 고쳐 아무것도 안 바뀐 덱을 내지 않는다(`targetsReachable` · 2026-10-17)
    {
        std::vector<int> pids;
        for (const auto& c : op.loads) if (c.pid > 0) pids.push_back(c.pid);
        if (!pids.empty() && !targetsReachable(pids, "load")) return false;
    }
    if (op.loads.empty()) {
        std::cout << "[load] No load cases specified\n";
        return true;
    }

    // 인클루드 파일도 같은 스캐너로 센다(`inclMax`) — 이미 있는 번호를 다시 내지 않게
    // 세트 커서는 마지막으로 낸 번호를 든다 — 새 번호는 bumpId(정수 상한에서 멈추고 writeOutput 이 거절 · 2026-11-22)
    int setCursor = std::max(ld_findMaxSetSegmentId(rawLines_), inclMax(ld_findMaxSetSegmentId));
    int nextCurveId = std::max(ld_findMaxCurveId(rawLines_), inclMax(ld_findMaxCurveId)) + 1;
    std::vector<std::string> insertBlocks;
    int loadCount = 0;

    for (int li = 0; li < (int)op.loads.size(); ++li) {
        const auto& lc = op.loads[li];

        // 1. Resolve PID
        int pid = ld_resolvePid(rawLines_, lc.pid, lc.partName);
        if (pid <= 0) {
            std::cout << "[load] ERROR: Cannot resolve part (pid=" << lc.pid
                      << ", name=" << lc.partName << ")\n";
            return false;
        }

        // 2. Direction vector validation
        double dir[3] = {lc.direction[0], lc.direction[1], lc.direction[2]};
        double dirMag = ld_mag(dir);
        bool hasDirection = (dirMag > 1e-30);

        if (lc.mode != "normal_pressure" && !hasDirection) {
            std::cout << "[load] ERROR: direction required for mode '" << lc.mode << "'\n";
            return false;
        }

        // Normalize direction
        double udir[3] = {0,0,0};
        if (hasDirection) {
            udir[0] = dir[0]/dirMag;
            udir[1] = dir[1]/dirMag;
            udir[2] = dir[2]/dirMag;
        }

        // 3. Get segments based on select mode
        std::vector<std::array<int,4>> selectedFaces;
        std::vector<LdFaceInfo> selectedFaceInfos;
        int existingSetId = 0;

        if (lc.select == "set") {
            if (lc.setId <= 0) {
                std::cout << "[load] ERROR: set_id required for select=set\n";
                return false;
            }
            existingSetId = lc.setId;
            if (lc.mode == "force") {
                selectedFaces = ld_parseSetSegmentFaces(rawLines_, lc.setId);
                selectedFaceInfos = ld_buildFaceInfo(selectedFaces, baseMesh_);
            }

        } else if (lc.select == "tied") {
            bool foundPartBased = false;
            auto ssids = ld_findTiedContactSegSets(rawLines_, pid, lc.contactId, foundPartBased);
            if (!ssids.empty()) {
                for (int sid : ssids) {
                    auto faces = ld_parseSetSegmentFaces(rawLines_, sid);
                    selectedFaces.insert(selectedFaces.end(), faces.begin(), faces.end());
                }
            }

            // Also scan addedKeywordBlocks_ for contacts created in same pipeline
            if (ssids.empty() && !foundPartBased && !addedKeywordBlocks_.empty()) {
                std::vector<std::string> extraLines;
                for (const auto& block : addedKeywordBlocks_) {
                    std::istringstream bss(block);
                    std::string bline;
                    while (std::getline(bss, bline)) extraLines.push_back(bline);
                }
                bool foundPartBased2 = false;
                auto ssids2 = ld_findTiedContactSegSets(extraLines, pid, lc.contactId, foundPartBased2);
                if (!ssids2.empty()) {
                    for (int sid : ssids2) {
                        auto faces = ld_parseSetSegmentFaces(extraLines, sid);
                        std::cout << "[load] DEBUG: segment set " << sid << " has " << faces.size() << " faces\n";
                        selectedFaces.insert(selectedFaces.end(), faces.begin(), faces.end());
                    }
                } else if (foundPartBased2) {
                    foundPartBased = true;
                }
                if (!ssids2.empty()) ssids.insert(ssids.end(), ssids2.begin(), ssids2.end());
            }

            if (!ssids.empty()) {
                // Already collected faces above
            } else if (foundPartBased) {
                // Part-based tied (SSTYP=3): extract surface of this PID
                selectedFaces = ld_extractSurface(baseMesh_, pid);
            } else {
                std::cout << "[load] WARNING: No tied contacts found for PID=" << pid
                          << ", extracting surface directly\n";
                selectedFaces = ld_extractSurface(baseMesh_, pid);
            }
            // Apply direction+angle filter on tied segments
            selectedFaceInfos = ld_buildFaceInfo(selectedFaces, baseMesh_);
            if (hasDirection) {
                auto indices = ld_filterByDirection(selectedFaceInfos, dir, lc.angle);
                if (indices.empty()) {
                    std::cout << "[load] WARNING: No segments match direction filter for PID="
                              << pid << ", skipping\n";
                    continue;
                }
                std::vector<std::array<int,4>> filtered;
                std::vector<LdFaceInfo> filteredInfos;
                for (int idx : indices) {
                    filtered.push_back(selectedFaces[idx]);
                    filteredInfos.push_back(selectedFaceInfos[idx]);
                }
                selectedFaces = std::move(filtered);
                selectedFaceInfos = std::move(filteredInfos);
            }

        } else {
            // direction mode (default)
            auto allFaces = ld_extractSurface(baseMesh_, pid);
            if (allFaces.empty()) {
                std::cout << "[load] WARNING: No surface faces found for PID=" << pid << "\n";
                continue;
            }
            auto allInfos = ld_buildFaceInfo(allFaces, baseMesh_);
            if (hasDirection) {
                auto indices = ld_filterByDirection(allInfos, dir, lc.angle);
                if (indices.empty()) {
                    std::cout << "[load] WARNING: No segments match direction filter for PID="
                              << pid << ", skipping\n";
                    continue;
                }
                for (int idx : indices) {
                    selectedFaces.push_back(allFaces[idx]);
                    selectedFaceInfos.push_back(allInfos[idx]);
                }
            } else {
                // No direction (e.g. normal_pressure) → use all surface faces
                selectedFaces = std::move(allFaces);
                selectedFaceInfos = std::move(allInfos);
            }
        }

        // 4. Compute scale factor (SF)
        double sf = lc.value;

        if (lc.mode == "force") {
            if (selectedFaceInfos.empty()) {
                std::cout << "[load] ERROR: No face info for force calculation (PID=" << pid << ")\n";
                return false;
            }
            double totalProjArea = 0.0;
            for (const auto& fi : selectedFaceInfos) {
                double dot = ld_dot(fi.normal, udir);
                totalProjArea += fi.area * std::abs(dot);
            }
            if (totalProjArea < 1e-30) {
                std::cout << "[load] ERROR: Projected area is zero for PID=" << pid << "\n";
                return false;
            }
            sf = lc.value / totalProjArea;
            std::cout << "[load] Force mode: F=" << lc.value << " N, proj_area="
                      << totalProjArea << ", pressure=" << sf << " MPa\n";
        }

        // 5. Generate DEFINE_CURVE
        int lcid = nextCurveId++;
        std::vector<LoadCurvePoint> curveData = lc.curve;
        if (curveData.empty()) {
            curveData.push_back({0.0, 1.0});
            curveData.push_back({1.0e10, 1.0});
        }
        insertBlocks.push_back(ld_generateDefineCurve(lcid, curveData));

        // 6. Generate SET_SEGMENT (only if we need a new one)
        int ssid = existingSetId;
        if (ssid == 0) {
            ssid = bumpId(setCursor, "세트 번호");
            std::string title = "Load_PID" + std::to_string(pid) + "_" + lc.mode;
            insertBlocks.push_back(ld_generateSetSegment(ssid, selectedFaces, title));
        }

        // 7. Generate LOAD_SEGMENT_SET
        insertBlocks.push_back(ld_generateLoadSegmentSet(ssid, lcid, sf));
        loadCount++;

        std::cout << "[load] PID=" << pid << " mode=" << lc.mode
                  << " select=" << lc.select
                  << " segments=" << (existingSetId > 0 ? 0 : (int)selectedFaces.size())
                  << " SF=" << sf << "\n";
    }

    // 8. Insert all blocks before the first *END(없으면 끝) — 공용 첫 *END 찾기(1열 규칙 · 2026-11-08)
    if (!insertBlocks.empty()) {
        deckscan::insertBeforeFirstEnd(rawLines_, insertBlocks);
    }
    maxSetId_ = std::max(maxSetId_, setCursor);   // 공용 세트 커서도 올린다 — 뒤 op(battery …)이 이 세트를 센다(2026-11-08 · G1)

    infoMessages.push_back("[load] Applied " + std::to_string(loadCount) + " load case(s)");
    return true;
}

// ============================================================================
// Contact assemble helpers
// ============================================================================
namespace {

struct CaFaceInfo {
    std::array<int,4> nodeIds;
    double verts[4][3];
    double normal[3];
    double area;
    double centroid[3];
    double radius;     // max distance from centroid to any vertex
    int nVerts;
    int pid;
    int sourceIndex;   // index in original faces vector
};

struct CaCellKey {
    int ix, iy, iz;
    bool operator==(const CaCellKey& o) const {
        return ix == o.ix && iy == o.iy && iz == o.iz;
    }
};

struct CaCellKeyHash {
    size_t operator()(const CaCellKey& k) const {
        size_t h = size_t(k.ix) * 73856093ULL;
        h ^= size_t(k.iy) * 19349663ULL;
        h ^= size_t(k.iz) * 83492791ULL;
        return h;
    }
};

struct CaContactPair {
    int pidA, pidB;
    int faceA, faceB;
    double gap;
};

// Build face info with radius/pid for contact detection
static std::vector<CaFaceInfo> ca_buildFaceInfo(
        const std::vector<std::array<int,4>>& faces,
        const KooRemapper::Mesh& mesh, int pid) {
    std::vector<CaFaceInfo> infos;
    infos.reserve(faces.size());
    for (int fi = 0; fi < (int)faces.size(); ++fi) {
        const auto& f = faces[fi];
        CaFaceInfo ci;
        ci.nodeIds = f;
        ci.pid = pid;
        ci.sourceIndex = fi;
        bool isTri = (f[3] == f[2] || f[3] == 0);
        ci.nVerts = isTri ? 3 : 4;

        bool valid = true;
        for (int k = 0; k < ci.nVerts; ++k) {
            const auto* nd = mesh.getNode(f[k]);
            if (!nd) { valid = false; break; }
            ci.verts[k][0] = nd->position.x;
            ci.verts[k][1] = nd->position.y;
            ci.verts[k][2] = nd->position.z;
        }
        if (!valid) continue;
        if (isTri) { ci.verts[3][0]=ci.verts[2][0]; ci.verts[3][1]=ci.verts[2][1]; ci.verts[3][2]=ci.verts[2][2]; }

        // Normal via diagonal cross product
        double d1[3] = {ci.verts[2][0]-ci.verts[0][0], ci.verts[2][1]-ci.verts[0][1], ci.verts[2][2]-ci.verts[0][2]};
        double d2[3] = {ci.verts[3][0]-ci.verts[1][0], ci.verts[3][1]-ci.verts[1][1], ci.verts[3][2]-ci.verts[1][2]};
        ci.normal[0] = d1[1]*d2[2] - d1[2]*d2[1];
        ci.normal[1] = d1[2]*d2[0] - d1[0]*d2[2];
        ci.normal[2] = d1[0]*d2[1] - d1[1]*d2[0];
        double mag = ld_mag(ci.normal);
        ci.area = mag * 0.5;
        if (mag > 1e-30) { ci.normal[0]/=mag; ci.normal[1]/=mag; ci.normal[2]/=mag; }
        if (ci.area < 1e-20) continue;

        // Centroid
        ci.centroid[0]=ci.centroid[1]=ci.centroid[2]=0;
        for (int k = 0; k < ci.nVerts; ++k) {
            ci.centroid[0]+=ci.verts[k][0]; ci.centroid[1]+=ci.verts[k][1]; ci.centroid[2]+=ci.verts[k][2];
        }
        ci.centroid[0]/=ci.nVerts; ci.centroid[1]/=ci.nVerts; ci.centroid[2]/=ci.nVerts;

        // Radius: max distance from centroid to any vertex
        ci.radius = 0;
        for (int k = 0; k < ci.nVerts; ++k) {
            double dx = ci.verts[k][0]-ci.centroid[0];
            double dy = ci.verts[k][1]-ci.centroid[1];
            double dz = ci.verts[k][2]-ci.centroid[2];
            double dist = std::sqrt(dx*dx+dy*dy+dz*dz);
            if (dist > ci.radius) ci.radius = dist;
        }
        infos.push_back(ci);
    }
    return infos;
}

static double ca_averageFaceSize(const std::vector<CaFaceInfo>& faces) {
    if (faces.empty()) return 1.0;
    double sum = 0;
    for (const auto& f : faces) sum += std::sqrt(f.area);
    return sum / faces.size();
}

// 4-stage narrow phase check (same algorithm as ct_narrowPhaseCheck)
static bool ca_narrowPhaseCheck(
        const CaFaceInfo& fA, const CaFaceInfo& fB,
        double gapTol, double cosThresh, double& gapOut) {
    // Stage 1: centroid distance pre-filter
    double dx=fA.centroid[0]-fB.centroid[0], dy=fA.centroid[1]-fB.centroid[1], dz=fA.centroid[2]-fB.centroid[2];
    double centDist = std::sqrt(dx*dx+dy*dy+dz*dz);
    if (centDist > fA.radius + fB.radius + gapTol) return false;

    // Stage 2: normal parallelism
    double absDot = std::abs(ld_dot(fA.normal, fB.normal));
    if (absDot < cosThresh) return false;

    // Stage 3: bilateral vertex-to-plane projection
    double minGap = 1e30;
    // A → B plane
    for (int k = 0; k < fA.nVerts; ++k) {
        double diff[3] = {fA.verts[k][0]-fB.centroid[0], fA.verts[k][1]-fB.centroid[1], fA.verts[k][2]-fB.centroid[2]};
        double gap_k = std::abs(ld_dot(diff, fB.normal));
        double dotN = ld_dot(diff, fB.normal);
        double px = fA.verts[k][0] - fB.normal[0]*dotN;
        double py = fA.verts[k][1] - fB.normal[1]*dotN;
        double pz = fA.verts[k][2] - fB.normal[2]*dotN;
        double pdx=px-fB.centroid[0], pdy=py-fB.centroid[1], pdz=pz-fB.centroid[2];
        double projDist = std::sqrt(pdx*pdx+pdy*pdy+pdz*pdz);
        if (projDist < fB.radius + gapTol) {
            if (gap_k < minGap) minGap = gap_k;
        }
    }
    // B → A plane
    for (int k = 0; k < fB.nVerts; ++k) {
        double diff[3] = {fB.verts[k][0]-fA.centroid[0], fB.verts[k][1]-fA.centroid[1], fB.verts[k][2]-fA.centroid[2]};
        double gap_k = std::abs(ld_dot(diff, fA.normal));
        double dotN = ld_dot(diff, fA.normal);
        double px = fB.verts[k][0] - fA.normal[0]*dotN;
        double py = fB.verts[k][1] - fA.normal[1]*dotN;
        double pz = fB.verts[k][2] - fA.normal[2]*dotN;
        double pdx=px-fA.centroid[0], pdy=py-fA.centroid[1], pdz=pz-fA.centroid[2];
        double projDist = std::sqrt(pdx*pdx+pdy*pdy+pdz*pdz);
        if (projDist < fA.radius + gapTol) {
            if (gap_k < minGap) minGap = gap_k;
        }
    }
    if (minGap > gapTol) return false;
    gapOut = minGap;
    return true;
}

// Detect contacting faces between two parts using spatial hash grid
static std::vector<CaContactPair> ca_detectContacting(
        const std::vector<std::array<int,4>>& facesA,
        const std::vector<std::array<int,4>>& facesB,
        const KooRemapper::Mesh& mesh,
        int pidA, int pidB,
        double gapTolerance, double normalAngleDeg) {
    auto infoA = ca_buildFaceInfo(facesA, mesh, pidA);
    auto infoB = ca_buildFaceInfo(facesB, mesh, pidB);
    if (infoA.empty() || infoB.empty()) return {};

    double avgSize = (ca_averageFaceSize(infoA) + ca_averageFaceSize(infoB)) * 0.5;
    double cellSize = std::max(avgSize, gapTolerance * 2.0);
    cellSize = std::max(cellSize, 1e-10);
    double cosThresh = std::cos(normalAngleDeg * 3.14159265358979323846 / 180.0);

    // Build grid from B (master)
    std::unordered_map<CaCellKey, std::vector<int>, CaCellKeyHash> grid;
    for (int j = 0; j < (int)infoB.size(); ++j) {
        const auto& fi = infoB[j];
        double minX=fi.verts[0][0], maxX=minX, minY=fi.verts[0][1], maxY=minY, minZ=fi.verts[0][2], maxZ=minZ;
        for (int k=1; k<fi.nVerts; ++k) {
            if (fi.verts[k][0]<minX) minX=fi.verts[k][0]; if (fi.verts[k][0]>maxX) maxX=fi.verts[k][0];
            if (fi.verts[k][1]<minY) minY=fi.verts[k][1]; if (fi.verts[k][1]>maxY) maxY=fi.verts[k][1];
            if (fi.verts[k][2]<minZ) minZ=fi.verts[k][2]; if (fi.verts[k][2]>maxZ) maxZ=fi.verts[k][2];
        }
        int ixMin=(int)std::floor(minX/cellSize), ixMax=(int)std::floor(maxX/cellSize);
        int iyMin=(int)std::floor(minY/cellSize), iyMax=(int)std::floor(maxY/cellSize);
        int izMin=(int)std::floor(minZ/cellSize), izMax=(int)std::floor(maxZ/cellSize);
        for (int ix=ixMin; ix<=ixMax; ++ix)
            for (int iy=iyMin; iy<=iyMax; ++iy)
                for (int iz=izMin; iz<=izMax; ++iz)
                    grid[{ix,iy,iz}].push_back(j);
    }

    // Query with A (slave)
    std::set<std::pair<int,int>> candidates;
    for (int i = 0; i < (int)infoA.size(); ++i) {
        const auto& fi = infoA[i];
        double minX=fi.verts[0][0], maxX=minX, minY=fi.verts[0][1], maxY=minY, minZ=fi.verts[0][2], maxZ=minZ;
        for (int k=1; k<fi.nVerts; ++k) {
            if (fi.verts[k][0]<minX) minX=fi.verts[k][0]; if (fi.verts[k][0]>maxX) maxX=fi.verts[k][0];
            if (fi.verts[k][1]<minY) minY=fi.verts[k][1]; if (fi.verts[k][1]>maxY) maxY=fi.verts[k][1];
            if (fi.verts[k][2]<minZ) minZ=fi.verts[k][2]; if (fi.verts[k][2]>maxZ) maxZ=fi.verts[k][2];
        }
        int ixMin=(int)std::floor(minX/cellSize)-1, ixMax=(int)std::floor(maxX/cellSize)+1;
        int iyMin=(int)std::floor(minY/cellSize)-1, iyMax=(int)std::floor(maxY/cellSize)+1;
        int izMin=(int)std::floor(minZ/cellSize)-1, izMax=(int)std::floor(maxZ/cellSize)+1;
        for (int ix=ixMin; ix<=ixMax; ++ix)
            for (int iy=iyMin; iy<=iyMax; ++iy)
                for (int iz=izMin; iz<=izMax; ++iz) {
                    auto it = grid.find({ix,iy,iz});
                    if (it == grid.end()) continue;
                    for (int j : it->second) candidates.insert({i,j});
                }
    }

    // Narrow phase
    std::vector<CaContactPair> results;
    for (const auto& [i, j] : candidates) {
        double gap;
        if (ca_narrowPhaseCheck(infoA[i], infoB[j], gapTolerance, cosThresh, gap)) {
            results.push_back({pidA, pidB, infoA[i].sourceIndex, infoB[j].sourceIndex, gap});
        }
    }
    return results;
}

// Get LS-DYNA contact keyword from preset name
static std::string ca_getContactKeyword(const std::string& type) {
    // 짧은 이름 → 전체 키워드. 단독 contact 와 같은 표(ct_getPreset)를 그대로 쓴다 —
    // 예전엔 여기에만 별칭 tied_thermal / thermal / tiebreak 이 없어, 같은 YAML 이
    // 단독에선 *CONTACT_TIED_SURFACE_TO_SURFACE_THERMAL, assemble 에선 LS-DYNA 에 없는
    // *CONTACT_TIED_THERMAL 이 됐다. '-' 를 '_' 로 바꾸는 것도 단독과 같다.
    std::string t = type;
    for (auto& c : t) if (c == '-') c = '_';
    std::string keyword = ct_getPreset(t).keyword;
    // 아는 접촉 키워드 목록에 없으면 알린다 — 단독 contact 와 같은 목록·같은 문구다.
    // 예전엔 assemble 만 아무 말 없이 'type: bogus' 를 *CONTACT_BOGUS 로 내보냈다.
    if (!KooRemapper::ctKnownContactKeyword(keyword))
        std::cout << "[WARNING] " << KooRemapper::ctUnknownContactKeywordWarning(type, keyword) << "\n";
    return keyword;
}

// 형이 요구하는 필수 카드(TIEBREAK Card 4 · ERODING Card 4 · THRM 1) — 단독 contact 와 같은 규칙 · 같은 글자
// (`ct_applyMandatory` · `ct_writeMandatoryCards`, 10-24). Card 1-3(`ca_generateContact`) 바로 뒤에 붙인다.
// 쓸 수 없는 형(필수 카드 꼴을 모르는 형 · ORFR · tiebreak 의 OPTION 이 없거나 13/14 …)이면 까닭을 찍고 false.
// ⚠ 10-23 엔 필수 카드가 있는 형을 모두 거절했고, 그 전엔 Card 1-3 만 써서 필수 카드 없는 키워드를 냈다(rc 0).
static bool ca_mandatoryCards(const ContactAction& act, const std::string& keyword, std::string& cards) {
    ContactDef d;
    std::string err;
    if (!ct_applyMandatory(act.card, keyword, d, err)) {
        std::cout << "[ERROR] [contact] " << err << "\n";
        return false;
    }
    cards = ct_writeMandatoryCards(d);
    return true;
}

// Generate *CONTACT card (Cards 1-3 only, no optional cards) — 필수 카드(Card 4 · THRM 1)는 부르는 쪽이 `ca_mandatoryCards` 로 붙인다
static std::string ca_generateContact(const std::string& contactType,
        const std::string& title,
        int ssid, int msid, int sstyp, int mstyp,
        double friction, int cid) {
    std::ostringstream ss;
    // ⚠ **`*CONTACT_*` 에는 `_TITLE` 옵션이 없다** — `_ID`(CID 1~10칸 + HEADING 11~80칸)다.
    // 단독 `contact` 와 **같은 규약**이다(`ct_generateContact`). 예전엔 둘 다 `_TITLE` 을 붙여
    // LS-DYNA 가 제목줄을 데이터 카드로 읽고 키워드 단계에서 멈췄다 — 실측(2026-10-02,
    // R16.1.1 MPP): Error 10060/10246/10450 → Error termination (0 cycles).
    // `test_remaining_surfaces.py` 가 "단독·assemble 둘 다 같은 키워드" 를 지키므로 한쪽만
    // 고치면 그 시험이 잡는다(실제로 잡았다).
    std::string kw = "*CONTACT_" + contactType;
    if (!title.empty()) {
        ss << kw << "_ID\n";
        char head[128];
        snprintf(head, sizeof(head), "%10d%s", cid, title.c_str());
        ss << head << "\n";
    } else {
        ss << kw << "\n";
    }

    char buf[90];
    // Card 1
    ss << "$#    ssid      msid     sstyp     mstyp    sboxid    mboxid       spr       mpr\n";
    snprintf(buf, sizeof(buf), "%10d%10d%10d%10d%10d%10d%10d%10d",
             ssid, msid, sstyp, mstyp, 0, 0, 0, 0);
    ss << buf << "\n";
    // Card 2 — 마찰은 반올림하지 않는다(단독 contact 와 같은 `ct_real` — 예전 `%10.2f` 는 0.125 를 0.13 으로 썼다)
    double fs = (friction >= 0) ? friction : 0.0;
    ss << "$#      fs        fd        dc        vc       vdc    penchk        bt        dt\n";
    snprintf(buf, sizeof(buf), "%10.2f%10.2f%10.2f%10.2f%10d%10.2f%10.3E",
             0.0, 0.0, 0.0, 0.0, 0, 0.0, 1.0e20);
    ss << ct_real(fs, "%10.2f") << buf << "\n";
    // Card 3
    ss << "$#    sfsa      sfsb      sast      sbst     sfsat     sfsbt       fsf       vsf\n";
    snprintf(buf, sizeof(buf), "%10.2f%10.2f%10.2f%10.2f%10.2f%10.2f%10.2f%10.2f",
             1.0, 1.0, 0.0, 0.0, 1.0, 1.0, 0.0, 0.0);
    ss << buf << "\n";
    return ss.str();
}

// Get all part PIDs and titles from rawLines
static std::vector<std::pair<int, std::string>> ca_getPartList(
        const std::vector<std::string>& rawLines) {
    std::vector<std::pair<int, std::string>> parts;
    for (int i = 0; i < (int)rawLines.size(); ++i) {
        const auto& line = rawLines[i];
        if (line.empty() || line[0] != '*') continue;
        std::string up = line;
        for (auto& c : up) c = (char)std::toupper((unsigned char)c);
        if (up.find("*PART") != 0) continue;
        if (up.find("*PART_CONTACT") == 0) continue;
        // Find title and data lines
        std::string title;
        int pid = 0;
        for (int j = i + 1; j < (int)rawLines.size() && j < i + 10; ++j) {
            const auto& dl = rawLines[j];
            if (dl.empty()) continue;
            if (dl[0] == '*') break;
            if (dl[0] == '$') continue;
            if (title.empty()) {
                title = dl;
                // trim
                size_t start = title.find_first_not_of(" \t\r\n");
                size_t end = title.find_last_not_of(" \t\r\n");
                if (start != std::string::npos) title = title.substr(start, end - start + 1);
                else title.clear();
                continue;
            }
            // Data line: PID is first field
            try { pid = std::stoi(dl.substr(0, 10)); } catch(...) {}
            break;
        }
        if (pid > 0) parts.push_back({pid, title});
    }
    return parts;
}

// Filter PIDs by include/exclude keywords (case-insensitive substring match)
static std::vector<int> ca_filterPids(
        const std::vector<std::pair<int, std::string>>& partList,
        const std::vector<std::string>& includeKeys,
        const std::vector<std::string>& excludeKeys) {
    std::vector<int> result;
    for (const auto& [pid, title] : partList) {
        std::string upTitle = title;
        for (auto& c : upTitle) c = (char)std::tolower((unsigned char)c);

        // Check include (if specified, at least one must match)
        if (!includeKeys.empty()) {
            bool found = false;
            for (const auto& key : includeKeys) {
                std::string lowKey = key;
                for (auto& c : lowKey) c = (char)std::tolower((unsigned char)c);
                if (upTitle.find(lowKey) != std::string::npos) { found = true; break; }
            }
            if (!found) continue;
        }
        // Check exclude (if any matches, skip)
        bool excluded = false;
        for (const auto& key : excludeKeys) {
            std::string lowKey = key;
            for (auto& c : lowKey) c = (char)std::tolower((unsigned char)c);
            if (upTitle.find(lowKey) != std::string::npos) { excluded = true; break; }
        }
        if (excluded) continue;
        result.push_back(pid);
    }
    return result;
}

// Check if a PID pair already has a contact (lightweight rawLines scan)
static bool ca_pairHasExistingContact(
        const std::vector<std::string>& rawLines,
        int pidA, int pidB, const std::string& mode) {
    bool inContact = false;
    bool isTied = false;
    bool hasTitle = false;
    bool needTitle = false;
    int cardNum = 0;
    int ssid=0, msid=0, sstyp=0, mstyp=0;

    auto checkPair = [&]() -> bool {
        if (!inContact) return false;
        if (mode == "tied" && !isTied) return false;
        // SSTYP=3: direct PID match
        if (sstyp == 3 && mstyp == 3) {
            if ((ssid == pidA && msid == pidB) || (ssid == pidB && msid == pidA))
                return true;
        }
        return false;
    };

    for (int i = 0; i < (int)rawLines.size(); ++i) {
        const auto& line = rawLines[i];
        if (!line.empty() && line[0] == '*') {
            if (inContact && checkPair()) return true;
            std::string up = line;
            for (auto& c : up) c = (char)std::toupper((unsigned char)c);
            if (up.find("*CONTACT_") == 0) {
                inContact = true;
                isTied = (up.find("TIED") != std::string::npos);
                hasTitle = (up.find("_TITLE") != std::string::npos || up.find("_ID") != std::string::npos);
                needTitle = hasTitle;
                cardNum = 0;
                ssid = msid = sstyp = mstyp = 0;
                continue;
            }
            inContact = false;
            continue;
        }
        if (!inContact) continue;
        if (!line.empty() && line[0] == '$') continue;
        if (needTitle) { needTitle = false; continue; }
        cardNum++;
        if (cardNum == 1) {
            auto tok = [&](int start, int len) -> int {
                if (start >= (int)line.size()) return 0;
                std::string s = line.substr(start, std::min(len, (int)line.size()-start));
                try { return std::stoi(s); } catch(...) { return 0; }
            };
            ssid = tok(0, 10); msid = tok(10, 10);
            sstyp = tok(20, 10); mstyp = tok(30, 10);
        }
    }
    if (inContact && checkPair()) return true;
    return false;
}

// Subtract tied faces from detected faces
static std::vector<std::array<int,4>> ca_subtractFaces(
        const std::vector<std::array<int,4>>& allFaces,
        const std::vector<std::array<int,4>>& tiedFaces) {
    std::set<std::array<int,4>> tiedSet;
    for (const auto& f : tiedFaces) {
        auto key = f; std::sort(key.begin(), key.end());
        tiedSet.insert(key);
    }
    std::vector<std::array<int,4>> result;
    for (const auto& f : allFaces) {
        auto key = f; std::sort(key.begin(), key.end());
        if (!tiedSet.count(key)) result.push_back(f);
    }
    return result;
}

} // anonymous namespace

// ============================================================================
// applyContact
// ============================================================================
bool ModelAssembler::applyContact(const ContactOperation& op) {
    if (op.actions.empty()) {
        std::cout << "[contact] No contact actions specified\n";
        return true;
    }

    // 인클루드 파일도 같은 스캐너로 센다(`inclMax`) — 이미 있는 번호를 다시 내지 않게
    // 세트 커서는 마지막으로 낸 번호를 든다 — 새 번호는 bumpId(정수 상한에서 멈추고 writeOutput 이 거절 · 2026-11-22)
    int setCursor = std::max(ld_findMaxSetSegmentId(rawLines_), inclMax(ld_findMaxSetSegmentId));
    // 새 접촉 CID 는 덱의 기존 `_ID` CID **위로** 발행한다(단독 contact 와 같은 규율).
    int nextContactId = std::max(ct_findMaxContactId(rawLines_), inclMax(ct_findMaxContactId)) + 1;
    std::vector<std::string> insertBlocks;
    int contactCount = 0;

    for (int ai = 0; ai < (int)op.actions.size(); ++ai) {
        const auto& act = op.actions[ai];

        if (act.action == "create") {
            // --- CREATE ---
            std::string contactKw = ca_getContactKeyword(act.type);
            std::string mandCards;   // 필수 카드(없는 형이면 빈 글자)
            if (!ca_mandatoryCards(act, contactKw, mandCards)) return false;
            int ssid = 0, msid = 0, sstyp = 0, mstyp = 0;

            // Resolve slave side
            std::vector<int> slavePids;
            if (act.slave.pid > 0) slavePids.push_back(act.slave.pid);
            if (!act.slave.pids.empty()) slavePids = act.slave.pids;

            // Resolve master side
            std::vector<int> masterPids;
            if (act.master.pid > 0) masterPids.push_back(act.master.pid);
            if (!act.master.pids.empty()) masterPids = act.master.pids;

            // slave 가 없으면 — 단일면 형은 SURFA 0 = 모든 파트(Vol_I *CONTACT Card 1 「EQ.0: Includes all parts in the case of
            // single surface contact types」), 그 밖의 형은 만들 수 없다. ⚠ 예전엔 둘 다 **아무 말 없이 만들지 않았다**(rc 0) —
            // 인라인 `slave: { pid: 1 }` 을 못 읽던 때 그 접촉이 그렇게 사라졌다(10-24 실측).
            const bool isSingle = contactKw.find("SINGLE_SURFACE") != std::string::npos;
            if (!isSingle && (slavePids.empty() || masterPids.empty())) {
                std::cout << "[ERROR] [contact] create: *CONTACT_" << contactKw << " 에 " << (slavePids.empty() ? "slave" : "master")
                          << "(pid · pids)가 없다 — 단일면 형이 아니면 둘 다 주어야 한다\n";
                return false;
            }

            bool useFacing = (act.slave.facing && act.master.facing &&
                              slavePids.size() == 1 && masterPids.size() == 1);

            if (useFacing && act.slave.asSegment && act.master.asSegment) {
                // Facing filter: extract surfaces, detect contacting, keep only facing faces
                auto sFacesAll = ld_extractSurface(baseMesh_, slavePids[0]);
                auto mFacesAll = ld_extractSurface(baseMesh_, masterPids[0]);
                if (sFacesAll.empty() || mFacesAll.empty()) {
                    std::cout << "[contact] WARNING: No surface for facing filter (slave:"
                              << slavePids[0] << " master:" << masterPids[0] << ")\n";
                } else {
                    auto pairs = ca_detectContacting(sFacesAll, mFacesAll, baseMesh_,
                        slavePids[0], masterPids[0], act.tolerance, act.normalAngle);
                    if (pairs.empty()) {
                        std::cout << "[contact] WARNING: No facing segments between PID "
                                  << slavePids[0] << " and PID " << masterPids[0] << "\n";
                    } else {
                        std::set<int> sIdxSet, mIdxSet;
                        for (const auto& p : pairs) { sIdxSet.insert(p.faceA); mIdxSet.insert(p.faceB); }
                        std::vector<std::array<int,4>> sFaces, mFaces;
                        for (int idx : sIdxSet) sFaces.push_back(sFacesAll[idx]);
                        for (int idx : mIdxSet) mFaces.push_back(mFacesAll[idx]);

                        ssid = bumpId(setCursor, "세트 번호");
                        insertBlocks.push_back(ld_generateSetSegment(ssid, sFaces,
                            "Slave_PID" + std::to_string(slavePids[0]) + "_facing"));
                        sstyp = 0;
                        msid = bumpId(setCursor, "세트 번호");
                        insertBlocks.push_back(ld_generateSetSegment(msid, mFaces,
                            "Master_PID" + std::to_string(masterPids[0]) + "_facing"));
                        mstyp = 0;
                    }
                }
            } else if (act.slave.asSegment || act.master.asSegment) {
                // Extract surface for sides requesting as_segment
                if (act.slave.asSegment && !slavePids.empty()) {
                    std::vector<std::array<int,4>> allFaces;
                    for (int pid : slavePids) {
                        auto f = ld_extractSurface(baseMesh_, pid);
                        allFaces.insert(allFaces.end(), f.begin(), f.end());
                    }
                    ssid = bumpId(setCursor, "세트 번호");
                    insertBlocks.push_back(ld_generateSetSegment(ssid, allFaces,
                        "Slave_PID" + std::to_string(slavePids[0])));
                    sstyp = 0;
                } else if (!slavePids.empty()) {
                    ssid = slavePids[0]; sstyp = 3;
                }
                if (act.master.asSegment && !masterPids.empty()) {
                    std::vector<std::array<int,4>> allFaces;
                    for (int pid : masterPids) {
                        auto f = ld_extractSurface(baseMesh_, pid);
                        allFaces.insert(allFaces.end(), f.begin(), f.end());
                    }
                    msid = bumpId(setCursor, "세트 번호");
                    insertBlocks.push_back(ld_generateSetSegment(msid, allFaces,
                        "Master_PID" + std::to_string(masterPids[0])));
                    mstyp = 0;
                } else if (!masterPids.empty()) {
                    msid = masterPids[0]; mstyp = 3;
                }
            } else {
                // Direct PID reference (SSTYP=3)
                if (!slavePids.empty()) { ssid = slavePids[0]; sstyp = 3; }
                if (!masterPids.empty()) { msid = masterPids[0]; mstyp = 3; }
            }

            if (ssid > 0 || (isSingle && slavePids.empty())) {   // 단일면 · slave 없음 = SURFA 0(모든 파트)
                std::string title = act.title;
                if (title.empty() && !slavePids.empty() && !masterPids.empty()) {
                    title = "PID" + std::to_string(slavePids[0]) + "_to_PID" + std::to_string(masterPids[0]);
                }
                insertBlocks.push_back(ca_generateContact(contactKw, title,
                    ssid, msid, sstyp, mstyp, act.friction, nextContactId++) + mandCards);
                contactCount++;
                std::cout << "[contact] Created " << contactKw
                          << " (slave=" << ssid << " master=" << msid << ")\n";
            }

        } else if (act.action == "detect") {
            // --- DETECT ---
            auto partList = ca_getPartList(rawLines_);
            std::vector<int> targetPids;

            if (act.scope == "all") {
                // All parts
                for (const auto& [pid, title] : partList) targetPids.push_back(pid);
            } else if (!act.includeKeys.empty() || !act.excludeKeys.empty()) {
                targetPids = ca_filterPids(partList, act.includeKeys, act.excludeKeys);
            } else if (act.slave.pid > 0 && act.master.pid > 0) {
                // Explicit pair mode
                auto sFaces = ld_extractSurface(baseMesh_, act.slave.pid);
                auto mFaces = ld_extractSurface(baseMesh_, act.master.pid);
                auto pairs = ca_detectContacting(sFaces, mFaces, baseMesh_,
                    act.slave.pid, act.master.pid, act.tolerance, act.normalAngle);
                std::cout << "[contact] Detected " << pairs.size() << " facing pairs between PID "
                          << act.slave.pid << " and PID " << act.master.pid << "\n";
                if (act.autoCreate && !pairs.empty()) {
                    std::set<int> sIdxSet, mIdxSet;
                    for (const auto& p : pairs) { sIdxSet.insert(p.faceA); mIdxSet.insert(p.faceB); }
                    std::vector<std::array<int,4>> sf, mf;
                    for (int idx : sIdxSet) sf.push_back(sFaces[idx]);
                    for (int idx : mIdxSet) mf.push_back(mFaces[idx]);

                    int sid1 = bumpId(setCursor, "세트 번호");
                    insertBlocks.push_back(ld_generateSetSegment(sid1, sf,
                        "Detect_Slave_PID" + std::to_string(act.slave.pid)));
                    int sid2 = bumpId(setCursor, "세트 번호");
                    insertBlocks.push_back(ld_generateSetSegment(sid2, mf,
                        "Detect_Master_PID" + std::to_string(act.master.pid)));

                    std::string contactKw = ca_getContactKeyword(act.type);
                    std::string mandCards;   // 필수 카드(없는 형이면 빈 글자)
                    if (!ca_mandatoryCards(act, contactKw, mandCards)) return false;
                    std::string title = act.titlePrefix.empty() ? "" :
                        act.titlePrefix + "_PID" + std::to_string(act.slave.pid) +
                        "_PID" + std::to_string(act.master.pid);
                    insertBlocks.push_back(ca_generateContact(contactKw, title,
                        sid1, sid2, 0, 0, act.friction, nextContactId++) + mandCards);
                    contactCount++;
                }
                continue;
            } else {
                std::cout << "[contact] ERROR: detect needs scope, include/exclude, or slave+master PIDs\n";
                return false;
            }

            if (targetPids.size() < 2) {
                std::cout << "[contact] WARNING: Less than 2 parts for detection, skipping\n";
                continue;
            }

            // Extract surfaces for all target PIDs
            std::map<int, std::vector<std::array<int,4>>> pidFaces;
            for (int pid : targetPids) {
                auto faces = ld_extractSurface(baseMesh_, pid);
                if (!faces.empty()) pidFaces[pid] = std::move(faces);
            }

            // subtract_existing — 이 쌍을 묶은 TIED 접촉(파트 · SET_PART · SET_SEGMENT 쪽)의 세그먼트를 감지한 면에서 뺀다. 단독
            // contact 와 같은 함수 · 같은 뜻이다(2026-12-03 · B10 — 예전엔 읽기만 하고 TODO 로 버렸다). 접촉 · 세트는 지금 주 덱 줄에서
            // 읽는다(단독 op 과 같다 — 인클루드 안의 접촉은 보지 않는다). SET_SEGMENT 쪽은 세그먼트를 가진 파트로 푼다
            std::vector<ContactDef> exContacts;
            std::vector<SetDef> exSets;
            ct_SegOwners segOwners;
            if (act.subtractExisting) {
                exContacts = ct_parseContacts(rawLines_);
                exSets = ct_parseSets(rawLines_);
                ct_resolveSetRanges(exSets, baseMesh_);
                segOwners = ct_segmentOwners(pidFaces);
            }

            // All-pairs detection
            int detectedPairs = 0;
            std::vector<int> pids;
            for (const auto& [pid, faces] : pidFaces) pids.push_back(pid);

            for (int i = 0; i < (int)pids.size(); ++i) {
                for (int j = i + 1; j < (int)pids.size(); ++j) {
                    int pidA = pids[i], pidB = pids[j];

                    // Skip existing check
                    if (!act.skipExisting.empty()) {
                        if (ca_pairHasExistingContact(rawLines_, pidA, pidB, act.skipExisting))
                            continue;
                    }

                    auto pairs = ca_detectContacting(pidFaces[pidA], pidFaces[pidB],
                        baseMesh_, pidA, pidB, act.tolerance, act.normalAngle);
                    if (pairs.empty()) continue;

                    detectedPairs++;
                    std::set<int> sIdxSet, mIdxSet;
                    for (const auto& p : pairs) { sIdxSet.insert(p.faceA); mIdxSet.insert(p.faceB); }
                    std::vector<std::array<int,4>> sf, mf;
                    for (int idx : sIdxSet) sf.push_back(pidFaces[pidA][idx]);
                    for (int idx : mIdxSet) mf.push_back(pidFaces[pidB][idx]);

                    // Subtract existing tied faces if requested — 단독 contact(`contact.cpp` detect)와 같은 갈래 · 같은 말
                    if (act.subtractExisting) {
                        auto [tiedA, tiedB] = ct_getExistingTiedSegments(pidA, pidB, exContacts, exSets, baseMesh_,
                                                                          act.tolerance, act.normalAngle, &segOwners);
                        if (!tiedA.empty() || !tiedB.empty()) {
                            auto newA = ct_subtractFaces(sf, tiedA);
                            auto newB = ct_subtractFaces(mf, tiedB);
                            // 한쪽이라도 비면 그 쌍은 건너뛴다 — 단독 contact 와 같은 규칙 · 같은 말(2026-12-03 사용자 결정)
                            if (newA.empty() || newB.empty()) {
                                std::cout << "[contact] PID " << pidA << " <-> PID " << pidB << ": "
                                          << ct_allTiedSkipNote(newA.size(), newB.size()) << "\n";
                                continue;
                            }
                            std::cout << "[contact] PID " << pidA << " <-> PID " << pidB << ": subtracted "
                                      << (sf.size() - newA.size()) << "/" << (mf.size() - newB.size()) << " tied segments\n";
                            sf = std::move(newA);
                            mf = std::move(newB);
                        }
                    }

                    std::cout << "[contact] Detected PID " << pidA << " <-> PID " << pidB
                              << " (" << sf.size() << "+" << mf.size() << " segments)\n";

                    if (act.autoCreate) {
                        int sid1 = bumpId(setCursor, "세트 번호");
                        insertBlocks.push_back(ld_generateSetSegment(sid1, sf,
                            "Detect_Slave_PID" + std::to_string(pidA)));
                        int sid2 = bumpId(setCursor, "세트 번호");
                        insertBlocks.push_back(ld_generateSetSegment(sid2, mf,
                            "Detect_Master_PID" + std::to_string(pidB)));

                        std::string contactKw = ca_getContactKeyword(act.type);
                        std::string mandCards;   // 필수 카드(없는 형이면 빈 글자)
                        if (!ca_mandatoryCards(act, contactKw, mandCards)) return false;
                        std::string title;
                        if (!act.titlePrefix.empty())
                            title = act.titlePrefix + "_PID" + std::to_string(pidA) + "_PID" + std::to_string(pidB);
                        insertBlocks.push_back(ca_generateContact(contactKw, title,
                            sid1, sid2, 0, 0, act.friction, nextContactId++) + mandCards);
                        contactCount++;
                    }
                }
            }
            std::cout << "[contact] Detected " << detectedPairs << " contacting pairs from "
                      << pids.size() << " parts\n";

        } else {
            std::cout << "[contact] ERROR: Unknown action '" << act.action
                      << "' (assemble supports: create, detect)\n";
            return false;
        }
    }

    // 주 덱의 첫 *END 앞에 한 번(없으면 끝에)
    if (!insertBlocks.empty()) deckscan::insertBeforeFirstEnd(rawLines_, insertBlocks);
    maxSetId_ = std::max(maxSetId_, setCursor);   // 공용 세트 커서도 올린다 — 뒤 op(battery …)이 이 세트를 센다(2026-11-08 · G1)

    infoMessages.push_back("[contact] Applied " + std::to_string(contactCount) + " contact(s)");
    return true;
}

// ═══════════════════════════════════════════════════════════
//  Boundary (SPC) helpers  — bc_ prefix
// ═══════════════════════════════════════════════════════════
namespace {

// Resolve DOF preset string → 6 DOF values
static void bc_resolveDof(const BoundaryCase& bc, int dof[6]) {
    std::string d = bc.dof;
    for (auto& c : d) c = (char)std::tolower((unsigned char)c);
    if      (d == "all")     { dof[0]=1; dof[1]=1; dof[2]=1; dof[3]=1; dof[4]=1; dof[5]=1; }
    else if (d == "xyz")     { dof[0]=1; dof[1]=1; dof[2]=1; dof[3]=0; dof[4]=0; dof[5]=0; }
    else if (d == "x")       { dof[0]=1; dof[1]=0; dof[2]=0; dof[3]=0; dof[4]=0; dof[5]=0; }
    else if (d == "y")       { dof[0]=0; dof[1]=1; dof[2]=0; dof[3]=0; dof[4]=0; dof[5]=0; }
    else if (d == "z")       { dof[0]=0; dof[1]=0; dof[2]=1; dof[3]=0; dof[4]=0; dof[5]=0; }
    else if (d == "xy")      { dof[0]=1; dof[1]=1; dof[2]=0; dof[3]=0; dof[4]=0; dof[5]=0; }
    else if (d == "xz")      { dof[0]=1; dof[1]=0; dof[2]=1; dof[3]=0; dof[4]=0; dof[5]=0; }
    else if (d == "yz")      { dof[0]=0; dof[1]=1; dof[2]=1; dof[3]=0; dof[4]=0; dof[5]=0; }
    else if (d == "rx")      { dof[0]=0; dof[1]=0; dof[2]=0; dof[3]=1; dof[4]=0; dof[5]=0; }
    else if (d == "ry")      { dof[0]=0; dof[1]=0; dof[2]=0; dof[3]=0; dof[4]=1; dof[5]=0; }
    else if (d == "rz")      { dof[0]=0; dof[1]=0; dof[2]=0; dof[3]=0; dof[4]=0; dof[5]=1; }
    else if (d == "custom")  { dof[0]=bc.dofx; dof[1]=bc.dofy; dof[2]=bc.dofz;
                               dof[3]=bc.dofrx; dof[4]=bc.dofry; dof[5]=bc.dofrz; }
    else                     { dof[0]=1; dof[1]=1; dof[2]=1; dof[3]=1; dof[4]=1; dof[5]=1; }
}

// Collect unique node IDs from face quads
static std::vector<int> bc_collectNodes(const std::vector<std::array<int,4>>& faces) {
    std::set<int> nodeSet;
    for (const auto& f : faces) {
        for (int i = 0; i < 4; ++i) {
            if (f[i] > 0) nodeSet.insert(f[i]);
        }
    }
    return std::vector<int>(nodeSet.begin(), nodeSet.end());
}

// Find max existing *SET_NODE ID in rawLines
static int bc_findMaxSetNodeId(const std::vector<std::string>& rawLines) {
    int maxId = 0;
    bool inSetNode = false;
    bool needData = true;
    bool needTitle = false;
    for (const auto& line : rawLines) {
        if (!line.empty() && line[0] == '*') {
            std::string up = line;
            for (auto& c : up) c = (char)std::toupper((unsigned char)c);
            if (up.find("*SET_NODE") == 0) {
                inSetNode = true;
                needTitle = (up.find("_TITLE") != std::string::npos);
                needData = true;
                continue;
            }
            inSetNode = false;
            continue;
        }
        if (!inSetNode) continue;
        if (!line.empty() && line[0] == '$') continue;
        if (needTitle) { needTitle = false; continue; }
        if (needData) {
            std::istringstream iss(line);
            int sid = 0;
            if (iss >> sid && sid > maxId) maxId = sid;
            needData = false;
            inSetNode = false;
            continue;
        }
    }
    return maxId;
}

// Generate *SET_NODE_LIST_TITLE card
static std::string bc_generateSetNode(int sid, const std::vector<int>& nodeIds,
        const std::string& title = "") {
    std::ostringstream ss;
    if (title.empty())
        ss << "*SET_NODE_LIST\n";
    else
        ss << "*SET_NODE_LIST_TITLE\n" << title << "\n";
    char buf[90];
    snprintf(buf, sizeof(buf), "%10d", sid);
    ss << "$#     sid\n" << buf << "\n";
    ss << "$#    nid1      nid2      nid3      nid4      nid5      nid6      nid7      nid8\n";
    for (int i = 0; i < (int)nodeIds.size(); i += 8) {
        for (int j = i; j < std::min(i + 8, (int)nodeIds.size()); ++j) {
            snprintf(buf, sizeof(buf), "%10d", nodeIds[j]);
            ss << buf;
        }
        ss << "\n";
    }
    return ss.str();
}

// Generate *BOUNDARY_SPC_SET card
static std::string bc_generateSpcSet(int nsid, const int dof[6]) {
    std::ostringstream ss;
    ss << "*BOUNDARY_SPC_SET\n";
    ss << "$#  NSID/NID       CID      DOFX      DOFY      DOFZ     DOFRX     DOFRY     DOFRZ\n";
    char buf[90];
    snprintf(buf, sizeof(buf), "%10d%10d%10d%10d%10d%10d%10d%10d",
             nsid, 0, dof[0], dof[1], dof[2], dof[3], dof[4], dof[5]);
    ss << buf << "\n";
    return ss.str();
}

} // anonymous namespace

// ── applyBoundary() main ────────────────────────────────────────
bool ModelAssembler::applyBoundary(const BoundaryOperation& op) {
    // 대상이 인클루드 안에만 있으면 멈춘다 — 주 덱만 고쳐 아무것도 안 바뀐 덱을 내지 않는다(`targetsReachable` · 2026-10-17)
    {
        std::vector<int> pids;
        for (const auto& c : op.boundaries) if (c.pid > 0) pids.push_back(c.pid);
        if (!pids.empty() && !targetsReachable(pids, "boundary")) return false;
    }
    if (op.boundaries.empty()) {
        std::cout << "[boundary] No boundary cases specified\n";
        return true;
    }

    // select 는 세 값뿐이다 — 아래 분기가 'set' 만 갈라내고 나머지를 전부 direction 으로 흘려서
    // 오타가 조용히 direction 으로 돌던 것을 막는다(D1, 단독 load 와 같은 규칙). 'all' 은 help·문서가
    // 계속 안내해 온 값이므로 그 뜻대로('파트 노출면 전체') 정식으로 받는다.
    for (size_t i = 0; i < op.boundaries.size(); ++i) {
        const std::string& sel = op.boundaries[i].select;
        if (sel != "direction" && sel != "all" && sel != "set") {
            errorMessage_ = "boundary: boundaries[" + std::to_string(i) +
                            "]: unsupported select '" + sel + "' (allowed: direction, all, set)";
            return false;
        }
    }

    // 인클루드 파일도 같은 스캐너로 센다(`inclMax`) — 이미 있는 번호를 다시 내지 않게
    int maxSetNodeId = std::max(bc_findMaxSetNodeId(rawLines_), inclMax(bc_findMaxSetNodeId));
    // 세트 커서는 마지막으로 낸 번호를 든다 — 새 번호는 bumpId(정수 상한에서 멈추고 writeOutput 이 거절 · 2026-11-22)
    int setCursor = maxSetNodeId;
    std::vector<std::string> insertBlocks;
    int bcCount = 0;

    for (const auto& bc : op.boundaries) {
        int pid = ld_resolvePid(rawLines_, bc.pid, bc.partName);
        if (pid <= 0) {
            std::cout << "[boundary] ERROR: Cannot resolve part (pid="
                      << bc.pid << " name='" << bc.partName << "')\n";
            return false;
        }

        // Direction vector
        double dir[3] = {bc.direction[0], bc.direction[1], bc.direction[2]};
        double dirMag = ld_mag(dir);
        bool hasDirection = (dirMag > 1e-30);
        if (hasDirection) {
            dir[0] /= dirMag; dir[1] /= dirMag; dir[2] /= dirMag;
        }

        std::vector<int> nodeIds;
        int usedSetId = 0;

        if (bc.select == "set") {
            if (bc.setId <= 0) {
                std::cout << "[boundary] ERROR: set_id required for select=set\n";
                return false;
            }
            usedSetId = bc.setId;

        } else {
            // direction mode (default)
            auto allFaces = ld_extractSurface(baseMesh_, pid);
            if (allFaces.empty()) {
                std::cout << "[boundary] WARNING: No surface faces for PID=" << pid << ", skipping\n";
                continue;
            }
            std::vector<std::array<int,4>> selectedFaces;
            // select: all 은 '파트 노출면 전체' 다 — direction 이 함께 적혀 있어도 방향으로 걸러내지 않는다.
            if (hasDirection && bc.select != "all") {
                auto faceInfos = ld_buildFaceInfo(allFaces, baseMesh_);
                auto indices = ld_filterByDirection(faceInfos, dir, bc.angle);
                if (indices.empty()) {
                    std::cout << "[boundary] WARNING: No faces match direction filter for PID="
                              << pid << ", skipping\n";
                    continue;
                }
                for (int idx : indices) selectedFaces.push_back(allFaces[idx]);
            } else {
                selectedFaces = std::move(allFaces);
            }
            nodeIds = bc_collectNodes(selectedFaces);
            if (nodeIds.empty()) {
                std::cout << "[boundary] WARNING: No nodes collected for PID=" << pid << ", skipping\n";
                continue;
            }

            // Generate SET_NODE
            usedSetId = bumpId(setCursor, "세트 번호");
            std::string title = "BC_PID" + std::to_string(pid) + "_" + bc.dof;
            insertBlocks.push_back(bc_generateSetNode(usedSetId, nodeIds, title));
        }

        // Resolve DOF
        int dof[6] = {};
        bc_resolveDof(bc, dof);

        // Generate SPC
        insertBlocks.push_back(bc_generateSpcSet(usedSetId, dof));
        bcCount++;

        int nodeCount = bc.select == "set" ? 0 : (int)nodeIds.size();
        std::cout << "[boundary] PID=" << pid << " dof=" << bc.dof
                  << " select=" << bc.select << " nodes=" << nodeCount << "\n";
    }

    // 주 덱의 첫 *END 앞에 한 번(없으면 끝에)
    if (!insertBlocks.empty()) deckscan::insertBeforeFirstEnd(rawLines_, insertBlocks);
    maxSetId_ = std::max(maxSetId_, setCursor);   // 공용 세트 커서도 올린다 — 뒤 op(battery …)이 이 세트를 센다(2026-11-08 · G1)

    infoMessages.push_back("[boundary] Applied " + std::to_string(bcCount) + " boundary condition(s)");
    return true;
}

// ══════════════════════════════════════════════════════════════════════════════
// RBE (Rigid Body Element) - CONSTRAINED_INTERPOLATION / CONSTRAINED_NODAL_RIGID_BODY
// ══════════════════════════════════════════════════════════════════════════════

namespace {

// Find max existing *CONSTRAINED_NODAL_RIGID_BODY PID
static int rbe_findMaxCnrbPid(const std::vector<std::string>& rawLines) {
    int maxPid = 0;
    bool inCnrb = false;
    bool needTitle = false;
    bool needData = true;
    for (const auto& line : rawLines) {
        if (!line.empty() && line[0] == '*') {
            std::string up = line;
            for (auto& c : up) c = (char)std::toupper((unsigned char)c);
            if (up.find("*CONSTRAINED_NODAL_RIGID_BODY") == 0) {
                inCnrb = true;
                needTitle = (up.find("_TITLE") != std::string::npos);
                needData = true;
                continue;
            }
            inCnrb = false;
            continue;
        }
        if (!inCnrb) continue;
        if (!line.empty() && line[0] == '$') continue;
        if (needTitle) { needTitle = false; continue; }
        if (needData) {
            std::istringstream iss(line);
            int pid = 0;
            if (iss >> pid && pid > maxPid) maxPid = pid;
            needData = false;
            inCnrb = false;
        }
    }
    return maxPid;
}

// Find max existing *CONSTRAINED_INTERPOLATION ICID
static int rbe_findMaxIcid(const std::vector<std::string>& rawLines) {
    int maxIcid = 0;
    bool inCI = false;
    bool needData = true;
    for (const auto& line : rawLines) {
        if (!line.empty() && line[0] == '*') {
            std::string up = line;
            for (auto& c : up) c = (char)std::toupper((unsigned char)c);
            if (up.find("*CONSTRAINED_INTERPOLATION") == 0 &&
                up.find("SPOTWELD") == std::string::npos) {
                inCI = true;
                needData = true;
                continue;
            }
            inCI = false;
            continue;
        }
        if (!inCI) continue;
        if (!line.empty() && line[0] == '$') continue;
        if (needData) {
            std::istringstream iss(line);
            int icid = 0;
            if (iss >> icid && icid > maxIcid) maxIcid = icid;
            needData = false;
            inCI = false;
        }
    }
    return maxIcid;
}

// Generate *CONSTRAINED_INTERPOLATION card (RBE3)
// Card 1: ICID, DNID, DDOF, CIDD, ITYP, IDNSW, FGM
// Card 2 per independent node: INID, IDOF, TWGHTX (others default to TWGHTX)
static std::string rbe_generateConstrainedInterpolation(
        int icid, int dnid, const std::vector<int>& independentNodes) {
    std::ostringstream ss;
    ss << "*CONSTRAINED_INTERPOLATION\n";
    ss << "$#    icid      dnid      ddof      cidd      ityp     idnsw       fgm\n";
    char buf[120];
    snprintf(buf, sizeof(buf), "%10d%10d%10d%10d%10d%10d%10d",
             icid, dnid, 123456, 0, 0, 0, 0);
    ss << buf << "\n";
    ss << "$#    inid      idof    twghtx    twghty    twghtz    rwghtx    rwghty    rwghtz\n";
    for (int nid : independentNodes) {
        snprintf(buf, sizeof(buf), "%10d%10d%10s",
                 nid, 123456, "1.0");
        ss << buf << "\n";
    }
    return ss.str();
}

// Generate *CONSTRAINED_NODAL_RIGID_BODY_TITLE card (RBE2)
// Card 1: PID, CID, NSID, PNODE, IPRT, DRFLAG, RRFLAG
static std::string rbe_generateCnrb(int pid, int nsid, const std::string& title) {
    std::ostringstream ss;
    ss << "*CONSTRAINED_NODAL_RIGID_BODY_TITLE\n";
    ss << title << "\n";
    ss << "$#     pid       cid      nsid     pnode      iprt    drflag    rrflag\n";
    char buf[120];
    snprintf(buf, sizeof(buf), "%10d%10d%10d%10d%10d%10d%10d",
             pid, 0, nsid, 0, 0, 0, 0);
    ss << buf << "\n";
    return ss.str();
}

} // anonymous namespace

// ── applyRbe() main ─────────────────────────────────────────────────────────

bool ModelAssembler::applyRbe(const RbeOperation& op) {
    // 대상이 인클루드 안에만 있으면 멈춘다 — 주 덱만 고쳐 아무것도 안 바뀐 덱을 내지 않는다(`targetsReachable` · 2026-10-17)
    {
        std::vector<int> pids;
        for (const auto& c : op.constraints) if (c.pid > 0) pids.push_back(c.pid);
        if (!pids.empty() && !targetsReachable(pids, "rbe")) return false;
    }
    if (op.constraints.empty()) {
        std::cout << "[rbe] No RBE constraints specified\n";
        return true;
    }

    // select 는 두 값뿐이다 — 아래 분기가 'direction' 만 갈라내므로 오타는 조용히 'all'(면 전체)이
    // 된다. boundary 와 같은 규칙으로 거절한다(D1).
    for (size_t i = 0; i < op.constraints.size(); ++i) {
        const std::string& sel = op.constraints[i].select;
        if (sel != "direction" && sel != "all") {
            errorMessage_ = "rbe: constraints[" + std::to_string(i) +
                            "]: unsupported select '" + sel + "' (allowed: direction, all)";
            return false;
        }
        // mode 도 두 값뿐이다 — 아래 분기가 'spider' 만 갈라내고 나머지를 전부 face 로 흘려서
        // 'mode: bogus' 가 조용히 면마다 구속을 만들면서 rc=0 으로 끝났다(D1, select 와 같은 규칙).
        const std::string& md = op.constraints[i].mode;
        if (md != "spider" && md != "face") {
            errorMessage_ = "rbe: constraints[" + std::to_string(i) +
                            "]: unsupported mode '" + md + "' (allowed: spider, face)";
            return false;
        }
    }

    // 인클루드 파일도 같은 스캐너로 센다(`inclMax`) — 이미 있는 번호를 다시 내지 않게
    int maxSetNodeId = std::max(bc_findMaxSetNodeId(rawLines_), inclMax(bc_findMaxSetNodeId));
    // 세트 커서는 마지막으로 낸 번호를 든다 — 새 번호는 bumpId(정수 상한에서 멈추고 writeOutput 이 거절 · 2026-11-22)
    int setCursor = maxSetNodeId;
    // CNRB 의 PID 는 파트 번호와 한 이름공간이다(Vol_I *CONSTRAINED_NODAL_RIGID_BODY — 강체 파트) — 공용 파트 커서로 낸다(3차 3판 L-16).
    // 예전엔 덱의 CNRB 최대값 위로만 내 `*PART` 번호(상자 PID 1)와 겹칠 수 있었다
    maxPartId_ = std::max({maxPartId_, rbe_findMaxCnrbPid(rawLines_), inclMax(rbe_findMaxCnrbPid)});
    int nextIcid = std::max(rbe_findMaxIcid(rawLines_), inclMax(rbe_findMaxIcid)) + 1;
    std::vector<std::string> insertBlocks;
    int rbeCount = 0;
    int nodesCreated = 0;

    for (const auto& rc : op.constraints) {
        int pid = ld_resolvePid(rawLines_, rc.pid, rc.partName);
        if (pid <= 0) {
            std::cout << "[rbe] ERROR: Cannot resolve part (pid="
                      << rc.pid << " name='" << rc.partName << "')\n";
            return false;
        }

        // Extract surface faces
        auto allFaces = ld_extractSurface(baseMesh_, pid);
        if (allFaces.empty()) {
            std::cout << "[rbe] WARNING: No surface faces for PID=" << pid << ", skipping\n";
            continue;
        }

        // Filter by direction if needed
        std::vector<std::array<int,4>> selectedFaces;
        std::vector<LdFaceInfo> selectedFaceInfos;

        if (rc.select == "direction") {
            double dir[3] = {rc.direction[0], rc.direction[1], rc.direction[2]};
            double dirMag = ld_mag(dir);
            if (dirMag < 1e-30) {
                std::cout << "[rbe] ERROR: Zero direction vector for PID=" << pid << "\n";
                return false;
            }
            dir[0] /= dirMag; dir[1] /= dirMag; dir[2] /= dirMag;

            auto faceInfos = ld_buildFaceInfo(allFaces, baseMesh_);
            auto indices = ld_filterByDirection(faceInfos, dir, rc.angle);
            if (indices.empty()) {
                std::cout << "[rbe] WARNING: No faces match direction filter for PID="
                          << pid << ", skipping\n";
                continue;
            }
            for (int idx : indices) {
                selectedFaces.push_back(allFaces[idx]);
                selectedFaceInfos.push_back(faceInfos[idx]);
            }
        } else {
            // select == "all"
            selectedFaces = allFaces;
            selectedFaceInfos = ld_buildFaceInfo(allFaces, baseMesh_);
        }

        if (rc.mode == "spider") {
            // ── Spider mode: one centroid → one constraint ──
            auto nodeIds = bc_collectNodes(selectedFaces);
            if (nodeIds.empty()) continue;

            // Compute centroid of all surface nodes
            double cx = 0, cy = 0, cz = 0;
            int validCount = 0;
            for (int nid : nodeIds) {
                const auto* nd = baseMesh_.getNode(nid);
                if (!nd) continue;
                cx += nd->position.x;
                cy += nd->position.y;
                cz += nd->position.z;
                validCount++;
            }
            if (validCount == 0) continue;
            cx /= validCount; cy /= validCount; cz /= validCount;

            // Create centroid node
            int centroidNid = bumpId(maxNodeId_, "절점 번호");
            addedNodes_.push_back({centroidNid, cx, cy, cz});
            nodesCreated++;

            if (rc.type == "rbe3") {
                // CONSTRAINED_INTERPOLATION: centroid=dependent, surface nodes=independent
                insertBlocks.push_back(rbe_generateConstrainedInterpolation(
                    nextIcid++, centroidNid, nodeIds));
            } else {
                // rbe2: SET_NODE (centroid + all surface nodes) + CNRB
                std::vector<int> allNodes;
                allNodes.push_back(centroidNid);
                allNodes.insert(allNodes.end(), nodeIds.begin(), nodeIds.end());
                int setId = bumpId(setCursor, "세트 번호");
                std::string setTitle = "RBE2_PID" + std::to_string(pid) + "_spider";
                insertBlocks.push_back(bc_generateSetNode(setId, allNodes, setTitle));
                std::string cnrbTitle = "RBE2_PID" + std::to_string(pid) + "_spider";
                insertBlocks.push_back(rbe_generateCnrb(bumpId(maxPartId_, "파트 번호"), setId, cnrbTitle));
            }
            rbeCount++;

            std::cout << "[rbe] PID=" << pid << " mode=spider type=" << rc.type
                      << " nodes=" << (int)nodeIds.size()
                      << " centroid=(" << cx << ", " << cy << ", " << cz << ")\n";

        } else {
            // ── Face mode: per-face centroid → per-face constraint ──
            int faceConstraints = 0;
            for (int fi = 0; fi < (int)selectedFaceInfos.size(); ++fi) {
                const auto& finfo = selectedFaceInfos[fi];
                const auto& face = selectedFaces[fi];

                // Create centroid node for this face
                int centroidNid = bumpId(maxNodeId_, "절점 번호");
                addedNodes_.push_back({centroidNid,
                    finfo.centroid[0], finfo.centroid[1], finfo.centroid[2]});
                nodesCreated++;

                // Collect corner node IDs
                std::vector<int> cornerNodes;
                for (int k = 0; k < finfo.nVerts; ++k) {
                    if (face[k] > 0) cornerNodes.push_back(face[k]);
                }

                if (rc.type == "rbe3") {
                    insertBlocks.push_back(rbe_generateConstrainedInterpolation(
                        nextIcid++, centroidNid, cornerNodes));
                } else {
                    // rbe2
                    std::vector<int> allNodes;
                    allNodes.push_back(centroidNid);
                    allNodes.insert(allNodes.end(), cornerNodes.begin(), cornerNodes.end());
                    int setId = bumpId(setCursor, "세트 번호");
                    std::string setTitle = "RBE2_PID" + std::to_string(pid)
                                         + "_face" + std::to_string(fi);
                    insertBlocks.push_back(bc_generateSetNode(setId, allNodes, setTitle));
                    insertBlocks.push_back(rbe_generateCnrb(bumpId(maxPartId_, "파트 번호"), setId, setTitle));
                }
                faceConstraints++;
            }
            rbeCount += faceConstraints;

            std::cout << "[rbe] PID=" << pid << " mode=face type=" << rc.type
                      << " faces=" << faceConstraints << "\n";
        }
    }

    // 주 덱의 첫 *END 앞에 한 번(없으면 끝에)
    if (!insertBlocks.empty()) deckscan::insertBeforeFirstEnd(rawLines_, insertBlocks);
    maxSetId_ = std::max(maxSetId_, setCursor);   // 공용 세트 커서도 올린다 — 뒤 op(battery …)이 이 세트를 센다(2026-11-08 · G1)

    infoMessages.push_back("[rbe] Created " + std::to_string(rbeCount)
        + " constraint(s), " + std::to_string(nodesCreated) + " centroid node(s)");
    return true;
}

// ── applyWrap() ─────────────────────────────────────────────────────────────

bool ModelAssembler::applyWrap(const WrapOperation& op, double E, double nu) {
    // 대상이 인클루드 안에만 있으면 멈춘다 — 주 덱만 고쳐 아무것도 안 바뀐 덱을 내지 않는다(`targetsReachable` · 2026-10-17)
    if (!op.targetPids.empty() && !targetsReachable(op.targetPids, "wrap")) return false;
    if (op.targetPids.empty()) {
        errorMessage_ = "wrap: no target PIDs specified";
        return false;
    }
    if (op.tension == 0.0) {
        errorMessage_ = "wrap: tension must be non-zero";
        return false;
    }

    // Axis mapping
    int axisMain, axis1, axis2;
    if (op.axis == "x") { axisMain = 0; axis1 = 1; axis2 = 2; }
    else if (op.axis == "y") { axisMain = 1; axis1 = 0; axis2 = 2; }
    else { axisMain = 2; axis1 = 0; axis2 = 1; } // z default

    // Build node index for addedNodes_
    std::map<int, size_t> addedNodeIndex;
    for (size_t i = 0; i < addedNodes_.size(); ++i)
        addedNodeIndex[addedNodes_[i].id] = i;

    auto getNodePos = [&](int nid, double& x, double& y, double& z) -> bool {
        auto it = addedNodeIndex.find(nid);
        if (it != addedNodeIndex.end()) {
            x = addedNodes_[it->second].x;
            y = addedNodes_[it->second].y;
            z = addedNodes_[it->second].z;
            return true;
        }
        const auto* node = baseMesh_.getNode(nid);
        if (!node) return false;
        x = node->position.x; y = node->position.y; z = node->position.z;
        return true;
    };

    auto getCoord = [&](double x, double y, double z, int ax) -> double {
        if (ax == 0) return x; if (ax == 1) return y; return z;
    };

    // Collect elements per PID (base + added)
    struct LayerInfo {
        int pid;
        std::vector<int> elemIds;          // element IDs
        std::vector<bool> isAdded;         // true if from addedElements_
        std::vector<size_t> addedIdx;      // index into addedElements_ (if isAdded)
        double avgRadius = 0.0;
    };
    std::vector<LayerInfo> layers(op.targetPids.size());
    for (size_t li = 0; li < op.targetPids.size(); ++li)
        layers[li].pid = op.targetPids[li];

    // Auto-center: accumulate all node coords
    double sumA = 0, sumB = 0;
    int centerCount = 0;

    for (auto& layer : layers) {
        // Base mesh elements
        for (const auto& [eid, elem] : baseMesh_.getElements()) {
            if (elem.partId == layer.pid && removedElementIds_.count(eid) == 0) {
                layer.elemIds.push_back(eid);
                layer.isAdded.push_back(false);
                layer.addedIdx.push_back(0);
                if (op.autoCenter) {
                    for (int i = 0; i < Element::NUM_NODES; ++i) {
                        double x, y, z;
                        if (getNodePos(elem.nodeIds[i], x, y, z)) {
                            sumA += getCoord(x, y, z, axis1);
                            sumB += getCoord(x, y, z, axis2);
                            centerCount++;
                        }
                    }
                }
            }
        }
        // Added elements
        for (size_t ai = 0; ai < addedElements_.size(); ++ai) {
            if (addedElements_[ai].pid == layer.pid) {
                layer.elemIds.push_back(addedElements_[ai].id);
                layer.isAdded.push_back(true);
                layer.addedIdx.push_back(ai);
                if (op.autoCenter) {
                    for (int nid : addedElements_[ai].nodeIds) {
                        double x, y, z;
                        if (getNodePos(nid, x, y, z)) {
                            sumA += getCoord(x, y, z, axis1);
                            sumB += getCoord(x, y, z, axis2);
                            centerCount++;
                        }
                    }
                }
            }
        }
    }

    double cA = op.autoCenter ? (centerCount > 0 ? sumA / centerCount : 0.0) : op.centerA;
    double cB = op.autoCenter ? (centerCount > 0 ? sumB / centerCount : 0.0) : op.centerB;

    // Compute per-layer average radius
    for (auto& layer : layers) {
        double rSum = 0; int rCount = 0;
        for (size_t ei = 0; ei < layer.elemIds.size(); ++ei) {
            // Get element node IDs
            const int* nodeIds;
            int nNodes = 8;
            if (layer.isAdded[ei]) {
                nodeIds = addedElements_[layer.addedIdx[ei]].nodeIds.data();
            } else {
                const auto& elem = baseMesh_.getElements().at(layer.elemIds[ei]);
                nodeIds = elem.nodeIds.data();
            }
            for (int i = 0; i < nNodes; ++i) {
                double x, y, z;
                if (!getNodePos(nodeIds[i], x, y, z)) continue;
                double a = getCoord(x, y, z, axis1) - cA;
                double b = getCoord(x, y, z, axis2) - cB;
                rSum += std::sqrt(a*a + b*b);
                rCount++;
            }
        }
        layer.avgRadius = rCount > 0 ? rSum / rCount : 1.0;
    }

    // Validate layer ordering (inner → outer)
    for (size_t i = 1; i < layers.size(); ++i) {
        if (layers[i].avgRadius < layers[i-1].avgRadius) {
            infoMessages.push_back("[wrap] WARNING: PID " + std::to_string(layers[i].pid)
                + " (R=" + std::to_string(layers[i].avgRadius)
                + ") has smaller radius than PID " + std::to_string(layers[i-1].pid)
                + " (R=" + std::to_string(layers[i-1].avgRadius) + "). Check layer order.");
        }
    }

    int N = static_cast<int>(layers.size());
    int totalElements = 0;

    // Compute stress per element
    for (int k = 0; k < N; ++k) {
        auto& layer = layers[k];
        double R = layer.avgRadius;

        for (size_t ei = 0; ei < layer.elemIds.size(); ++ei) {
            const int* nodeIds;
            int nNodes = 8;
            if (layer.isAdded[ei]) {
                nodeIds = addedElements_[layer.addedIdx[ei]].nodeIds.data();
            } else {
                const auto& elem = baseMesh_.getElements().at(layer.elemIds[ei]);
                nodeIds = elem.nodeIds.data();
            }

            // Element centroid and radial thickness
            double cx1 = 0, cx2 = 0;
            double rMin = 1e30, rMax = -1e30;
            int validN = 0;
            for (int i = 0; i < nNodes; ++i) {
                double x, y, z;
                if (!getNodePos(nodeIds[i], x, y, z)) continue;
                double a = getCoord(x, y, z, axis1) - cA;
                double b = getCoord(x, y, z, axis2) - cB;
                double r = std::sqrt(a*a + b*b);
                if (r < rMin) rMin = r;
                if (r > rMax) rMax = r;
                cx1 += a; cx2 += b;
                validN++;
            }
            if (validN == 0) continue;
            cx1 /= validN; cx2 /= validN;

            double t_elem = rMax - rMin;
            if (t_elem < 1.0e-12) t_elem = 1.0e-6; // avoid div by zero

            double theta = std::atan2(cx2, cx1);
            double sinT = std::sin(theta), cosT = std::cos(theta);

            // Hoop tension (uniform through thickness)
            double sigma_theta = op.tension / t_elem;

            // Radial compression (layer-dependent)
            double sigma_r = -op.tension / R * static_cast<double>(N - k) / static_cast<double>(N);

            // Axial = 0
            // Transform cylindrical → Cartesian
            // axis1-axis1, axis2-axis2, axisMain, axis1-axis2 shear
            double s11 = sigma_theta * sinT*sinT + sigma_r * cosT*cosT;
            double s22 = sigma_theta * cosT*cosT + sigma_r * sinT*sinT;
            double s12 = (sigma_theta - sigma_r) * sinT * cosT;
            double sMain = 0.0;

            // Map to xx, yy, zz, xy, yz, xz
            double sxx = 0, syy = 0, szz = 0, sxy = 0, syz = 0, sxz = 0;
            if (axisMain == 2) { // z-axis winding
                sxx = s11; syy = s22; szz = sMain; sxy = s12;
            } else if (axisMain == 0) { // x-axis winding: perp = y,z
                syy = s11; szz = s22; sxx = sMain; syz = s12;
            } else { // y-axis winding: perp = x,z
                sxx = s11; szz = s22; syy = sMain; sxz = s12;
            }

            StressTensor stress(sxx, syy, szz, sxy, syz, sxz);

            ElementResult er;
            er.elementId = layer.elemIds[ei];
            er.stress = stress;
            er.strain = StrainTensor(); // prescribed stress, no strain needed
            er.isValid = true;
            er.vonMisesStress = stress.vonMises();
            er.vonMisesStrain = 0.0;
            accumulatedResults_.push_back(er);
            totalElements++;
        }
    }

    std::ostringstream oss;
    oss << "[wrap] " << N << " layers, tension=" << op.tension
        << " N/mm, axis=" << op.axis
        << ", center=(" << cA << "," << cB << ")"
        << ", " << totalElements << " elements";
    infoMessages.push_back(oss.str());

    return true;
}

// ========== DATABASE: Insert *DATABASE_* output control keywords ==========

bool ModelAssembler::applyGenerate(const GenerateOperation& op) {
    if (op.shape != "box" && !op.shape.empty()) {
        errorMessage_ = "generate: unknown shape '" + op.shape + "' (only 'box' supported)";
        return false;
    }

    int nx = op.nx, ny = op.ny, nz = op.nz;
    if (nx < 1 || ny < 1 || nz < 1) {
        errorMessage_ = "generate: nx/ny/nz must be >= 1";
        return false;
    }
    int npx = nx + 1, npy = ny + 1, npz = nz + 1;
    double dx = op.lx / nx, dy = op.ly / ny, dz = op.lz / nz;
    int mid = op.mid > 0 ? op.mid : 1;
    int secid = op.secid > 0 ? op.secid : 1;
    int pid = op.pid > 0 ? op.pid : 1;
    std::string title = op.partTitle.empty() ? "Box" : op.partTitle;

    auto nid = [&](int ix, int iy, int iz) -> int {
        return iz * (npx * npy) + iy * npx + ix + 1;
    };

    // Format helpers
    //
    // ⚠ 예전 구현은 `s.substr(s.size() - 10)` 으로 **앞을 버렸다.** `applyControl` 에서 이미
    // 고친 것(e2281b3)과 **글자 그대로 같은 코드**가 여기 남아 있었다. 실측으로 둘이 깨졌다.
    //   · `rho: -7.85e-9` → `%10.4E` 가 `-7.8500E-09`(11자) → 앞의 `-` 가 잘려 **부호가 사라진다**
    //   · `E: 12345678.0` → `%10g` 가 `1.23457e+07`(11자) → `.23457e+07` 가 되어 값이
    //     12,345,678 에서 약 2,345,700 으로 바뀌고 칸 폭까지 9자로 깨진다
    // 둘 다 rc=0 이고 경고가 없었다. 이제 **유효자리를 줄여 가며** 10칸에 넣고, 그래도 안 되면
    // 자르지 않고 실패로 기록한다(요청서 DF-03 "넘치면 자르지 말고 raise").
    std::string genOverflow;
    auto fmt10d = [&genOverflow](double v) -> std::string {
        if (v == 0.0) return std::string("       0.0");
        char buf[64];
        const bool sci = (std::abs(v) < 1e-4 || std::abs(v) >= 1e8);
        for (int prec = sci ? 4 : 6; prec >= 0; --prec) {
            snprintf(buf, sizeof(buf), sci ? "%.*E" : "%.*g", prec, v);
            std::string s(buf);
            size_t b = s.find_first_not_of(' ');
            if (b != std::string::npos) s = s.substr(b);
            if (s.size() > 10) continue;                 // 더 짧은 표기를 시도
            while (s.size() < 10) s = " " + s;
            return s;
        }
        if (genOverflow.empty())
            genOverflow = "값 " + std::string(buf) + " 를 10칸에 넣을 수 없습니다";
        return std::string("       0.0");
    };

    // Build rawLines_
    rawLines_.clear();
    rawLines_.push_back("$ Generated by KooRemapper assemble (generate box)");
    rawLines_.push_back("*KEYWORD");
    rawLines_.push_back("*MAT_ELASTIC");
    rawLines_.push_back("$#     mid        ro         e        pr        da        db  not used");
    {
        char buf[128];
        snprintf(buf, sizeof(buf), "%10d%s%s%s%10.1f%10.1f%10.1f",
                 mid, fmt10d(op.rho).c_str(), fmt10d(op.E).c_str(), fmt10d(op.nu).c_str(),
                 0.0, 0.0, 0.0);
        rawLines_.push_back(std::string(buf));
    }
    rawLines_.push_back("*SECTION_SOLID");
    rawLines_.push_back("$#   secid    elform       aet");
    {
        char buf[64];
        snprintf(buf, sizeof(buf), "%10d%10d%10d", secid, 1, 0);
        rawLines_.push_back(std::string(buf));
    }
    rawLines_.push_back("*PART");
    rawLines_.push_back(title);
    {
        char buf[64];
        snprintf(buf, sizeof(buf), "%10d%10d%10d", pid, secid, mid);
        rawLines_.push_back(std::string(buf));
    }
    rawLines_.push_back("*NODE");
    for (int iz = 0; iz < npz; iz++)
        for (int iy = 0; iy < npy; iy++)
            for (int ix = 0; ix < npx; ix++) {
                char buf[128];
                snprintf(buf, sizeof(buf), "%8d%16.7E%16.7E%16.7E",
                         nid(ix,iy,iz), ix*dx, iy*dy, iz*dz);
                rawLines_.push_back(std::string(buf));
            }
    rawLines_.push_back("*ELEMENT_SOLID");
    int eid = 1;
    for (int iz = 0; iz < nz; iz++)
        for (int iy = 0; iy < ny; iy++)
            for (int ix = 0; ix < nx; ix++, eid++) {
                std::array<int,8> n = {
                    nid(ix,   iy,   iz),   nid(ix+1, iy,   iz),
                    nid(ix+1, iy+1, iz),   nid(ix,   iy+1, iz),
                    nid(ix,   iy,   iz+1), nid(ix+1, iy,   iz+1),
                    nid(ix+1, iy+1, iz+1), nid(ix,   iy+1, iz+1)
                };
                char buf[128];
                snprintf(buf, sizeof(buf), "%8d%8d%8d%8d%8d%8d%8d%8d%8d%8d",
                         eid, pid, n[0], n[1], n[2], n[3], n[4], n[5], n[6], n[7]);
                rawLines_.push_back(std::string(buf));
            }
    rawLines_.push_back("*END");

    // Populate baseMesh_ directly (no file I/O needed)
    baseMesh_.clear();
    baseMesh_.addMaterial(mid, op.E, op.nu, op.rho);
    baseMesh_.addPart(pid, secid, mid, title);
    for (int iz = 0; iz < npz; iz++)
        for (int iy = 0; iy < npy; iy++)
            for (int ix = 0; ix < npx; ix++)
                baseMesh_.addNode(nid(ix,iy,iz), ix*dx, iy*dy, iz*dz);
    eid = 1;
    for (int iz = 0; iz < nz; iz++)
        for (int iy = 0; iy < ny; iy++)
            for (int ix = 0; ix < nx; ix++, eid++) {
                std::array<int,8> n = {
                    nid(ix,   iy,   iz),   nid(ix+1, iy,   iz),
                    nid(ix+1, iy+1, iz),   nid(ix,   iy+1, iz),
                    nid(ix,   iy,   iz+1), nid(ix+1, iy,   iz+1),
                    nid(ix+1, iy+1, iz+1), nid(ix,   iy+1, iz+1)
                };
                baseMesh_.addElement(eid, pid, n);
            }
    baseMesh_.setGridDimensions(nx, ny, nz);

    // Update ID trackers
    maxNodeId_    = npx * npy * npz;
    maxElementId_ = nx * ny * nz;
    maxPartId_    = pid;
    maxSectionId_ = secid;
    maxMaterialId_= mid;

    if (!genOverflow.empty()) {
        // 자르고 넘어가면 부호나 자릿수가 조용히 바뀐 덱이 나간다 — 그 덱은 구조 카운트가
        // 전부 정상이라 아무도 못 알아본다. 쓰지 않고 멈춘다.
        errorMessage_ = "generate: " + genOverflow + " — 출력 파일을 쓰지 않았습니다";
        return false;
    }

    int totalNodes = npx * npy * npz;
    int totalElems = nx * ny * nz;
    infoMessages.push_back("[generate] box " +
        std::to_string(op.lx) + "x" + std::to_string(op.ly) + "x" + std::to_string(op.lz) +
        " mm, " + std::to_string(totalNodes) + " nodes, " + std::to_string(totalElems) + " elements");
    return true;
}

bool ModelAssembler::applyControl(const ControlOperation& op) {
    // 10칸 고정폭에 값을 **정보를 잃지 않고** 넣는다.
    //
    // ⚠ 예전 구현은 `s.substr(s.size() - 10)` 으로 **앞을 버렸다.** `dt2ms: -1.0e-7` 은
    // `%10.4E` 로 `-1.0000E-07`(11자)이 되므로 음수 부호가 잘려 `1.0000E-07` 이 나갔다(재현함:
    // 출력 `*CONTROL_TIMESTEP` 에 `0.01.0000E-07`). dt2ms 는 **음수가 선택적 질량스케일링,
    // 양수가 고정 dt 스케일링**이라 부호 하나로 물리가 뒤바뀌는데 rc=0·경고 0 이었다.
    // `fmt10i` 는 반대로 뒤를 버려(`substr(0,10)`) 자릿수를 조용히 줄였다.
    //
    // 지금은 10칸에 들어가는 표기를 **유효자리를 줄여 가며** 찾고, 그래도 안 되면 잘라내지 않고
    // 실패로 기록한다(요청서 DF-03 "넘치면 자르지 말고 raise").
    std::string overflowField_;
    auto fmt10d = [&overflowField_](double v) -> std::string {
        if (v == 0.0) return std::string("       0.0");
        char buf[64];
        const bool sci = (std::abs(v) < 0.001 || std::abs(v) >= 1e7);
        for (int prec = sci ? 4 : 6; prec >= 0; --prec) {
            snprintf(buf, sizeof(buf), sci ? "%.*E" : "%.*g", prec, v);
            std::string s(buf);
            size_t b = s.find_first_not_of(' ');
            if (b != std::string::npos) s = s.substr(b);
            if (s.size() > 10) continue;                 // 더 짧은 표기를 시도
            while (s.size() < 10) s = " " + s;
            return s;
        }
        if (overflowField_.empty())
            overflowField_ = "값 " + std::string(buf) + " 를 10칸에 넣을 수 없습니다";
        return std::string("       0.0");
    };
    auto fmt10i = [&overflowField_](int v) -> std::string {
        char buf[32];
        snprintf(buf, sizeof(buf), "%d", v);
        std::string s(buf);
        if (s.size() > 10) {                             // 자르지 않는다 — 자르면 자릿수가 바뀐다
            if (overflowField_.empty())
                overflowField_ = "정수 " + s + " 는 10칸을 넘칩니다";
            return std::string("         0");
        }
        while (s.size() < 10) s = " " + s;
        return s;
    };
    auto setField = [&overflowField_](std::string& line, int fi, const std::string& val10) {
        size_t needed = (size_t)(fi + 1) * 10;
        if (line.size() < needed) line.resize(needed, ' ');
        if (val10.size() != 10 && overflowField_.empty())
            overflowField_ = "칸 값 '" + val10 + "' 이 10자가 아닙니다";
        line.replace((size_t)fi * 10, 10, val10.substr(0, 10));
    };

    // Find keyword line in rawLines_ (case-insensitive, exact keyword match)
    auto findKeyword = [&](const std::string& kw) -> int {
        for (size_t i = 0; i < rawLines_.size(); i++) {
            std::string up = rawLines_[i];
            for (auto& c : up) c = (char)toupper((unsigned char)c);
            // strip trailing whitespace
            while (!up.empty() && (up.back() == ' ' || up.back() == '\t' || up.back() == '\r')) up.pop_back();
            if (up == kw) return (int)i;
        }
        return -1;
    };
    // First data line (non-comment, non-keyword) after keyword index
    auto findDataLine = [&](int kwIdx) -> int {
        for (int j = kwIdx + 1; j < (int)rawLines_.size() && j < kwIdx + 10; j++) {
            if (rawLines_[j].empty()) continue;
            char c = rawLines_[j][0];
            if (c == '$' || c == '*') continue;
            return j;
        }
        return -1;
    };

    int affected = 0;

    // --- *CONTROL_TERMINATION ---
    if (op.endtime > 0.0) {
        int ki = findKeyword("*CONTROL_TERMINATION");
        if (ki >= 0) {
            int di = findDataLine(ki);
            if (di >= 0) { setField(rawLines_[di], 0, fmt10d(op.endtime)); affected++; }
        } else {
            std::string card = "*CONTROL_TERMINATION\n";
            card += fmt10d(op.endtime) + fmt10i(0) + "       0.0       0.0       0.0" + fmt10i(0) + "\n";
            addedKeywordBlocks_.push_back(card);
            affected++;
        }
    }

    // --- *CONTROL_TIMESTEP ---
    if (op.tssfac > 0.0 || op.setDt2ms) {
        int ki = findKeyword("*CONTROL_TIMESTEP");
        if (ki >= 0) {
            int di = findDataLine(ki);
            if (di >= 0) {
                if (op.tssfac > 0.0) setField(rawLines_[di], 1, fmt10d(op.tssfac));
                if (op.setDt2ms)     setField(rawLines_[di], 4, fmt10d(op.dt2ms));
                affected++;
            }
        } else {
            std::string card = "*CONTROL_TIMESTEP\n";
            std::string line = "       0.0";  // DTINIT
            line += (op.tssfac > 0.0 ? fmt10d(op.tssfac) : "      0.90");  // TSSFAC
            line += fmt10i(0);                // ISDO
            line += "       0.0";            // TSLIMT
            line += (op.setDt2ms ? fmt10d(op.dt2ms) : "       0.0");  // DT2MS
            line += fmt10i(0) + fmt10i(0) + fmt10i(0);  // LCTM ERODE MS1ST
            card += line + "\n";
            addedKeywordBlocks_.push_back(card);
            affected++;
        }
    }

    // --- *CONTROL_ENERGY ---
    if (op.hgen || op.rwen || op.slnten || op.rylen) {
        int ki = findKeyword("*CONTROL_ENERGY");
        if (ki >= 0) {
            int di = findDataLine(ki);
            if (di >= 0) {
                if (op.hgen)   setField(rawLines_[di], 0, fmt10i(op.hgen));
                if (op.rwen)   setField(rawLines_[di], 1, fmt10i(op.rwen));
                if (op.slnten) setField(rawLines_[di], 2, fmt10i(op.slnten));
                if (op.rylen)  setField(rawLines_[di], 3, fmt10i(op.rylen));
                affected++;
            }
        } else {
            std::string card = "*CONTROL_ENERGY\n";
            card += fmt10i(op.hgen   ? op.hgen   : 2);
            card += fmt10i(op.rwen   ? op.rwen   : 2);
            card += fmt10i(op.slnten ? op.slnten : 1);
            card += fmt10i(op.rylen  ? op.rylen  : 1);
            card += "\n";
            addedKeywordBlocks_.push_back(card);
            affected++;
        }
    }

    // --- *CONTROL_HOURGLASS ---
    if (op.ihq > 0) {
        int ki = findKeyword("*CONTROL_HOURGLASS");
        if (ki >= 0) {
            int di = findDataLine(ki);
            if (di >= 0) {
                setField(rawLines_[di], 0, fmt10i(op.ihq));
                setField(rawLines_[di], 1, fmt10d(op.qh));
                affected++;
            }
        } else {
            std::string card = "*CONTROL_HOURGLASS\n";
            card += fmt10i(op.ihq) + fmt10d(op.qh) + "\n";
            addedKeywordBlocks_.push_back(card);
            affected++;
        }
    }

    // --- *CONTROL_BULK_VISCOSITY ---
    if (op.q1 != 0.0 || op.q2 != 0.0) {
        int ki = findKeyword("*CONTROL_BULK_VISCOSITY");
        if (ki >= 0) {
            int di = findDataLine(ki);
            if (di >= 0) {
                if (op.q1) setField(rawLines_[di], 0, fmt10d(op.q1));
                if (op.q2) setField(rawLines_[di], 1, fmt10d(op.q2));
                if (op.bulkType) setField(rawLines_[di], 2, fmt10i(op.bulkType));
                affected++;
            }
        } else {
            std::string card = "*CONTROL_BULK_VISCOSITY\n";
            card += fmt10d(op.q1) + fmt10d(op.q2) + fmt10i(op.bulkType) + "\n";
            addedKeywordBlocks_.push_back(card);
            affected++;
        }
    }

    // 10칸에 못 넣은 값이 있으면 **조용히 넘기지 않는다.** 자르면 부호나 자릿수가 사라지는데
    // 그 덱은 구조 카운트가 전부 정상이라 아무도 못 알아본다(dt2ms 부호 소실이 그랬다).
    if (!overflowField_.empty()) {
        errorMessage_ = "control: " + overflowField_ +
                        " — 고정폭 10칸을 넘겨 쓸 수 없습니다(자르면 값이 달라집니다)";
        return false;
    }

    infoMessages.push_back("[control] " + std::to_string(affected) + " control card(s) applied");
    return true;
}

bool ModelAssembler::applyDatabase(const DatabaseOperation& op) {
    // Preset definitions (mirrors db_getPresets in main.cpp)
    struct DbPreset {
        std::string name;
        std::vector<std::string> ascii;
        std::vector<std::string> binary;
        bool extent;
    };
    static const DbPreset PRESETS[] = {
        {"all",
         {"glstat","matsum","nodout","elout","rcforc","sleout","spcforc","nodfor",
          "rwforc","secforc","jntforc","bndout","abstat","swforc","ssstat","deforc",
          "disbout","ncforc","tprint","massout"},
         {"d3plot","d3thdt","d3dump","runrsf"}, true},
        {"drop",
         {"glstat","matsum","nodout","elout","rcforc","sleout","spcforc","rwforc",
          "nodfor","secforc","bndout","ncforc"},
         {"d3plot","d3thdt","d3dump"}, true},
        {"crash",
         {"glstat","matsum","nodout","elout","rcforc","sleout","spcforc","rwforc",
          "nodfor","secforc","swforc","ncforc","abstat"},
         {"d3plot","d3thdt","d3dump"}, true},
        {"static",
         {"glstat","matsum","nodout","elout","spcforc","nodfor","bndout","secforc"},
         {"d3plot","d3thdt"}, true},
        {"thermal",
         {"glstat","matsum","nodout","elout","spcforc","tprint","bndout"},
         {"d3plot","d3thdt"}, true},
        {"forming",
         {"glstat","matsum","nodout","elout","rcforc","sleout","spcforc","nodfor",
          "secforc","ncforc","swforc"},
         {"d3plot","d3thdt","d3dump"}, true},
        {"modal",
         {"glstat","matsum","nodout","elout","spcforc"},
         {"d3plot"}, false},
        {"minimal",
         {"glstat","matsum"},
         {"d3plot"}, false},
    };

    // Resolve which keywords to enable
    std::set<std::string> enabledAscii(op.enabledAscii.begin(), op.enabledAscii.end());
    std::set<std::string> enabledBinary(op.enabledBinary.begin(), op.enabledBinary.end());
    bool extentBinary = op.extentBinary;

    if (!op.preset.empty()) {
        for (const auto& p : PRESETS) {
            if (p.name == op.preset) {
                enabledAscii.insert(p.ascii.begin(), p.ascii.end());
                enabledBinary.insert(p.binary.begin(), p.binary.end());
                if (p.extent) extentBinary = true;
                break;
            }
        }
    }

    if (enabledAscii.empty() && enabledBinary.empty()) {
        errorMessage_ = "database: no keywords enabled (check preset name)";
        return false;
    }

    double dt = op.dt > 0 ? op.dt : 0.001;
    double dtPlot = op.dtPlot > 0 ? op.dtPlot : dt * 10.0;
    double dtThdt = op.dtThdt > 0 ? op.dtThdt : dt;

    // Scan rawLines_ for already-existing *DATABASE_ keywords
    std::set<std::string> existing;
    for (const auto& line : rawLines_) {
        std::string up = line;
        for (auto& c : up) c = (char)toupper((unsigned char)c);
        std::string tr = up;
        while (!tr.empty() && std::isspace((unsigned char)tr.front())) tr.erase(tr.begin());
        if (tr.find("*DATABASE_") == 0) {
            size_t e = tr.find_first_of(" \t\r\n");
            existing.insert(e != std::string::npos ? tr.substr(0, e) : tr);
        }
    }

    // ASCII keyword → *DATABASE_XXX map
    static const std::pair<const char*, const char*> ASCII_KW[] = {
        {"glstat",  "*DATABASE_GLSTAT"},  {"matsum",  "*DATABASE_MATSUM"},
        {"nodout",  "*DATABASE_NODOUT"},  {"elout",   "*DATABASE_ELOUT"},
        {"rcforc",  "*DATABASE_RCFORC"},  {"sleout",  "*DATABASE_SLEOUT"},
        {"spcforc", "*DATABASE_SPCFORC"}, {"nodfor",  "*DATABASE_NODFOR"},
        {"rwforc",  "*DATABASE_RWFORC"},  {"secforc", "*DATABASE_SECFORC"},
        {"jntforc", "*DATABASE_JNTFORC"}, {"bndout",  "*DATABASE_BNDOUT"},
        {"abstat",  "*DATABASE_ABSTAT"},  {"swforc",  "*DATABASE_SWFORC"},
        {"ssstat",  "*DATABASE_SSSTAT"},  {"deforc",  "*DATABASE_DEFORC"},
        {"disbout", "*DATABASE_DISBOUT"}, {"ncforc",  "*DATABASE_NCFORC"},
        {"tprint",  "*DATABASE_TPRINT"},  {"massout", "*DATABASE_MASSOUT"},
    };
    static const std::pair<const char*, const char*> BINARY_KW[] = {
        {"d3plot",  "*DATABASE_BINARY_D3PLOT"},
        {"d3thdt",  "*DATABASE_BINARY_D3THDT"},
        {"d3dump",  "*DATABASE_BINARY_D3DUMP"},
        {"runrsf",  "*DATABASE_BINARY_RUNRSF"},
        {"intfor",  "*DATABASE_BINARY_INTFOR"},
        {"d3drlf",  "*DATABASE_BINARY_D3DRLF"},
    };

    std::ostringstream blk;
    blk << "$\n$ === DATABASE OUTPUT CONTROL (KooRemapper) ===\n$\n";
    char buf[128];
    int inserted = 0;

    for (const auto& [name, kw] : ASCII_KW) {
        if (!enabledAscii.count(name)) continue;
        std::string kwUp = kw;
        for (auto& c : kwUp) c = (char)toupper((unsigned char)c);
        if (existing.count(kwUp)) continue;
        blk << kw << "\n";
        blk << "$#        dt    binary      lcur     ioopt\n";
        snprintf(buf, sizeof(buf), "%10.4g%10d%10d%10d\n", dt, 0, 0, 1);
        blk << buf;
        ++inserted;
    }
    for (const auto& [name, kw] : BINARY_KW) {
        if (!enabledBinary.count(name)) continue;
        std::string kwUp = kw;
        for (auto& c : kwUp) c = (char)toupper((unsigned char)c);
        if (existing.count(kwUp)) continue;
        double interval = dt;
        if (std::string(name) == "d3plot") interval = dtPlot;
        else if (std::string(name) == "d3thdt") interval = dtThdt;
        blk << kw << "\n";
        blk << "$#        dt      lcdt      beam     npltc    psetid\n";
        snprintf(buf, sizeof(buf), "%10.4g%10d%10d%10d%10d\n", interval, 0, 0, 0, 0);
        blk << buf;
        ++inserted;
    }
    if (extentBinary && !existing.count("*DATABASE_EXTENT_BINARY")) {
        blk << "*DATABASE_EXTENT_BINARY\n";
        blk << "$#   neiph     neips    maxint    strflg    sigflg    epsflg    rltflg    engflg\n";
        snprintf(buf, sizeof(buf), "%10d%10d%10d%10d%10d%10d%10d%10d\n",
                 op.neiph, 0, 3, op.strflg, op.sigflg, op.epsflg, 1, 1);
        blk << buf;
        blk << "$#  cmpflg    ieverp    beamip     dcomp      shge     stssz    n3thdt   ialemat\n";
        blk << "         0         0         0         1         1         0         0         0\n";
        ++inserted;
    }
    blk << "$\n$ === END DATABASE OUTPUT CONTROL ===\n$\n";

    addedKeywordBlocks_.push_back(blk.str());

    std::ostringstream msg;
    msg << "[database] " << inserted << " keywords inserted (preset: "
        << (op.preset.empty() ? "custom" : op.preset) << ")";
    infoMessages.push_back(msg.str());
    return true;
}

// ========== UPDATE: Apply node coordinates from dynain/k-file ==========

bool ModelAssembler::applyRigidTransform(const std::set<int>& pids, const Vector3D& axis,
                                         double angleDeg, const Vector3D& pivot, double slide,
                                         long long* movedOut) {
    if (movedOut) *movedOut = 0;
    const double am = axis.magnitude();
    if (am < 1e-12) { errorMessage_ = "applyRigidTransform: 축 벡터가 0 이다"; return false; }
    const Vector3D u = axis * (1.0 / am);
    const double t = angleDeg * M_PI / 180.0;
    const double c = std::cos(t), s = std::sin(t);

    // Rodrigues 로 회전행렬을 만든다
    auto rotate = [&](const Vector3D& v) {
        return v * c + u.cross(v) * s + u * (u.dot(v) * (1.0 - c));
    };

    // 이 파트들에 속한 절점을 모은다 — 절점 자체에는 파트가 없어 요소에서 모아야 한다
    std::set<int> nodeIds;
    for (const auto& [eid, e] : baseMesh_.elements) {
        (void)eid;
        if (pids.count(e.partId) == 0) continue;
        baseMesh_.forEachElementNode(e, [&](int nid) { nodeIds.insert(nid); });   // 2차는 중간절점까지(2026-12-04)
    }
    for (const auto& an : addedNodes_) {
        (void)an;  // 앞선 연산이 만든 절점은 파트를 모르므로 건드리지 않는다
    }

    long long moved = 0;
    for (int nid : nodeIds) {
        const Node* n = baseMesh_.getNode(nid);
        if (!n) continue;
        auto it = modifiedNodePositions_.find(nid);
        const Vector3D p = (it != modifiedNodePositions_.end())
                               ? it->second
                               : Vector3D(n->position.x, n->position.y, n->position.z);
        modifiedNodePositions_[nid] = rotate(p - pivot) + pivot + u * slide;
        ++moved;
    }
    if (movedOut) *movedOut = moved;
    return true;
}

bool ModelAssembler::applyTranslate(double dx, double dy, double dz) {
    if (dx == 0.0 && dy == 0.0 && dz == 0.0) {
        infoMessages.push_back("[translate] 이동량이 0 이라 아무것도 바꾸지 않았다");
        return true;
    }
    // `applyUpdate` 와 같은 자리에 쓴다 — 앞선 연산이 만든 절점(addedNodes_)과 원본 절점을
    // 모두 옮겨야 한다. 한쪽만 옮기면 모델이 찢어진다.
    for (auto& an : addedNodes_) {
        an.x += dx;
        an.y += dy;
        an.z += dz;
    }
    for (const auto& [nid, node] : baseMesh_.nodes) {
        auto it = modifiedNodePositions_.find(nid);
        const Vector3D base = (it != modifiedNodePositions_.end())
                                  ? it->second
                                  : Vector3D(node.position.x, node.position.y, node.position.z);
        modifiedNodePositions_[nid] = Vector3D(base.x + dx, base.y + dy, base.z + dz);
    }
    std::ostringstream oss;
    oss << "[translate] " << (addedNodes_.size() + baseMesh_.nodes.size())
        << " nodes moved by (" << dx << ", " << dy << ", " << dz << ")";
    infoMessages.push_back(oss.str());
    return true;
}

bool ModelAssembler::applyUpdate(const UpdateOperation& op) {
    // 대상이 인클루드 안에만 있으면 멈춘다 — 주 덱만 고쳐 아무것도 안 바뀐 덱을 내지 않는다(`targetsReachable` · 2026-10-17)
    if (!targetsReachable({}, "update")) return false;   // dynain 은 덱 전체 절점·요소를 고친다
    noteInput(op.dynainFile, "dynain");   // 쓰기 관문이 산출과 견준다(2026-11-07)
    std::ifstream f(op.dynainFile);
    if (!f.is_open()) {
        errorMessage_ = "update: cannot open dynain file: " + op.dynainFile;
        return false;
    }

    // Parse *NODE block from dynain file
    std::map<int, Vector3D> dynainNodes;
    bool inNodeSection = false;
    std::string line;

    while (std::getline(f, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        std::string upper = line;
        for (auto& c : upper) c = (char)toupper((unsigned char)c);
        std::string trimmed = upper;
        while (!trimmed.empty() && std::isspace((unsigned char)trimmed.front())) trimmed.erase(trimmed.begin());

        // Detect keyword transitions
        if (deckscan::isKeywordLine(line)) {
            if (trimmed.substr(0, 5) == "*NODE") {
                inNodeSection = true;
                continue;
            } else {
                inNodeSection = false;
                // Don't break — there may be multiple *NODE blocks
                continue;
            }
        }

        if (!inNodeSection) continue;

        // Skip comments
        if (!trimmed.empty() && trimmed[0] == '$') continue;

        // Parse node line: NID, X, Y, Z  (fixed 8 or 16-char fields, or free-format)
        // Use same approach as KFileReader: try fixed-width first, fallback to free-format
        int nid = 0;
        double x = 0, y = 0, z = 0;

        // Try to parse as space/comma-separated tokens
        std::istringstream iss(line);
        if (iss >> nid >> x >> y >> z) {
            if (nid > 0) {
                dynainNodes[nid] = Vector3D(x, y, z);
            }
        }
    }
    f.close();

    if (dynainNodes.empty()) {
        errorMessage_ = "update: no *NODE data found in " + op.dynainFile;
        return false;
    }

    std::cout << "[INFO] Parsed " << dynainNodes.size() << " nodes from dynain\n";

    // Update matching nodes
    int updatedBase = 0;
    int updatedAdded = 0;

    // Build addedNodes index for fast lookup
    std::map<int, size_t> addedNodeIdx;
    for (size_t i = 0; i < addedNodes_.size(); ++i) {
        addedNodeIdx[addedNodes_[i].id] = i;
    }

    for (const auto& [nid, pos] : dynainNodes) {
        // Check addedNodes_ first (from prior operations)
        auto ait = addedNodeIdx.find(nid);
        if (ait != addedNodeIdx.end()) {
            addedNodes_[ait->second].x = pos.x;
            addedNodes_[ait->second].y = pos.y;
            addedNodes_[ait->second].z = pos.z;
            ++updatedAdded;
            continue;
        }

        // Check base mesh nodes
        const auto* node = baseMesh_.getNode(nid);
        if (node) {
            modifiedNodePositions_[nid] = pos;
            ++updatedBase;
        }
        // Nodes not in model are silently skipped
    }

    int total = updatedBase + updatedAdded;
    int skipped = (int)dynainNodes.size() - total;
    std::cout << "[INFO] Updated " << total << " nodes ("
              << updatedBase << " base + " << updatedAdded << " added)";
    if (skipped > 0) {
        std::cout << ", " << skipped << " not in model (skipped)";
    }
    std::cout << "\n";

    std::ostringstream oss;
    oss << "[update] " << total << "/" << dynainNodes.size() << " nodes updated from "
        << op.dynainFile;
    infoMessages.push_back(oss.str());

    return true;
}

// ========== getAllPartIds ==========

std::vector<int> ModelAssembler::getAllPartIds() const {
    std::set<int> pids;
    for (auto& [eid, elem] : baseMesh_.elements) {
        if (!removedElementIds_.count(eid)) pids.insert(elem.partId);
    }
    for (auto& elem : addedElements_) pids.insert(elem.pid);
    return std::vector<int>(pids.begin(), pids.end());
}

// ========== FILLET: Round edges of a structured HEX8/PENTA6 mesh ==========
// ── HEX8 → 5 TET4 decomposition (Dompierre's canonical splitting) ──────────
// Splits one HEX8 into 5 tetrahedra.  The diagonal choice {0,2,5,7} minimizes
// max-aspect-ratio for cuboid-like hexes and is consistent across shared faces.
//
//   TET 0: {0, 1, 2, 5}   — front-bottom triangle + node 5
//   TET 1: {0, 2, 3, 7}   — back-bottom triangle  + node 7
//   TET 2: {0, 5, 7, 4}   — left-top triangle     + node 4
//   TET 3: {2, 5, 6, 7}   — right-top triangle    + node 6
//   TET 4: {0, 2, 5, 7}   — interior diagonal tet
//
static const int HEX8_TO_TET4[5][4] = {
    {0, 1, 2, 5},
    {0, 2, 3, 7},
    {0, 5, 7, 4},
    {2, 5, 6, 7},
    {0, 2, 5, 7}
};

// Two modes:
//   faces specified → legacy bbox-based fillet (z_max, x_min, etc.)
//   faces empty     → auto-detect sharp exterior edges and fillet them

bool ModelAssembler::applyFillet(const FilletOperation& op) {
    // 대상이 인클루드 안에만 있으면 멈춘다 — 주 덱만 고쳐 아무것도 안 바뀐 덱을 내지 않는다(`targetsReachable` · 2026-10-17)
    if (!targetsReachable(op.targetPid > 0 ? std::vector<int>{op.targetPid} : op.targetPids, "fillet")) return false;
    // Resolve which PIDs to process
    std::vector<int> pidsToProcess;
    if (!op.targetPids.empty()) {
        pidsToProcess = op.targetPids;
    } else if (op.targetPid == 0) {
        for (auto& [eid, elem] : baseMesh_.elements) {
            if (!removedElementIds_.count(eid) &&
                (elem.type == ElementType::HEX8 || elem.type == ElementType::PENTA6))
                pidsToProcess.push_back(elem.partId);
        }
        for (auto& elem : addedElements_)
            if (elem.type == ElementType::HEX8 || elem.type == ElementType::PENTA6)
                pidsToProcess.push_back(elem.pid);
        std::sort(pidsToProcess.begin(), pidsToProcess.end());
        pidsToProcess.erase(std::unique(pidsToProcess.begin(), pidsToProcess.end()), pidsToProcess.end());
    } else {
        pidsToProcess = {op.targetPid};
    }

    if (pidsToProcess.empty()) {
        errorMessage_ = "fillet: no HEX8/PENTA6 parts found";
        return false;
    }


    // Common helpers — build addedNodes index for O(1) lookup
    std::unordered_map<int, int> addedNodeIdx;
    for (int i = 0; i < (int)addedNodes_.size(); ++i)
        addedNodeIdx[addedNodes_[i].id] = i;

    auto getPos = [&](int nid) -> Vector3D {
        auto it = modifiedNodePositions_.find(nid);
        if (it != modifiedNodePositions_.end()) return it->second;
        auto nit = baseMesh_.nodes.find(nid);
        if (nit != baseMesh_.nodes.end()) return nit->second.position;
        auto ait = addedNodeIdx.find(nid);
        if (ait != addedNodeIdx.end()) {
            auto& n = addedNodes_[ait->second];
            return {n.x, n.y, n.z};
        }
        return {0, 0, 0};
    };
    auto setPos = [&](int nid, const Vector3D& p) {
        modifiedNodePositions_[nid] = p;
        auto ait = addedNodeIdx.find(nid);
        if (ait != addedNodeIdx.end()) {
            addedNodes_[ait->second].x = p.x;
            addedNodes_[ait->second].y = p.y;
            addedNodes_[ait->second].z = p.z;
        }
    };

    // ================================================================
    // AUTO-DETECT MODE (faces empty)
    // ================================================================
    if (op.faces.empty()) {
        const double R = op.radius;
        const double angMinRad = op.angleMin * M_PI / 180.0;
        const double angMaxRad = op.angleMax * M_PI / 180.0;
        int totalMoved = 0;
        int totalEdges = 0;

        int pidIdx = 0;
        for (int pid : pidsToProcess) {
            ++pidIdx;
            if (pidsToProcess.size() > 1 || true) {
                std::cout << "\r  [fillet] PID " << pid << " (" << pidIdx << "/" << pidsToProcess.size()
                          << ") collecting elements..." << std::flush;
            }
            // 1. Collect elements of this part
            struct EInfo { int eid; std::array<int,8> n; bool isPenta; };
            std::vector<EInfo> elems;
            for (auto& [eid, elem] : baseMesh_.elements) {
                if (removedElementIds_.count(eid)) continue;
                if (elem.partId != pid) continue;
                if (elem.type != ElementType::HEX8 && elem.type != ElementType::PENTA6) continue;
                EInfo ei;
                ei.eid = eid;
                for (int i = 0; i < 8; i++) ei.n[i] = elem.nodeIds[i];
                ei.isPenta = (elem.type == ElementType::PENTA6) ||
                             (ei.n[2] == ei.n[3] && ei.n[6] == ei.n[7] && ei.n[2] != ei.n[1]);
                elems.push_back(ei);
            }
            for (auto& elem : addedElements_) {
                if (elem.pid != pid) continue;
                if (elem.type != ElementType::HEX8 && elem.type != ElementType::PENTA6) continue;
                EInfo ei;
                ei.eid = elem.id;
                ei.n = elem.nodeIds;
                ei.isPenta = (elem.type == ElementType::PENTA6) ||
                             (ei.n[2] == ei.n[3] && ei.n[6] == ei.n[7] && ei.n[2] != ei.n[1]);
                elems.push_back(ei);
            }
            if (elems.empty()) continue;

            // Pre-build node→element adjacency and edge→element adjacency
            std::unordered_map<int, std::vector<int>> nodeElemAdj;  // nid → list of elem indices
            using EdgeKey2 = std::pair<int,int>;
            auto makeEdge2 = [](int a, int b) -> EdgeKey2 {
                return a < b ? EdgeKey2{a,b} : EdgeKey2{b,a};
            };
            struct EdgeKey2Hash {
                size_t operator()(const EdgeKey2& e) const {
                    return std::hash<long long>()(((long long)e.first << 32) | e.second);
                }
            };
            std::unordered_map<EdgeKey2, std::vector<int>, EdgeKey2Hash> edgeElemAdj;
            static const int hexEdges[12][2] = {
                {0,1},{1,2},{2,3},{3,0}, {4,5},{5,6},{6,7},{7,4},
                {0,4},{1,5},{2,6},{3,7}
            };
            for (int ei = 0; ei < (int)elems.size(); ++ei) {
                std::set<int> uniq;
                for (int i = 0; i < 8; ++i) uniq.insert(elems[ei].n[i]);
                for (int nid : uniq) nodeElemAdj[nid].push_back(ei);
                for (auto& he : hexEdges) {
                    int a = elems[ei].n[he[0]], b = elems[ei].n[he[1]];
                    if (a != b) edgeElemAdj[makeEdge2(a, b)].push_back(ei);
                }
            }

            // HEX8 face indices: {n0,n1,n2,n3} with outward-consistent winding
            static const int hexFaceIdx[6][4] = {
                {0,4,7,3}, {1,2,6,5}, {0,1,5,4}, {3,7,6,2}, {0,3,2,1}, {4,5,6,7}
            };

            std::cout << "\r  [fillet] PID " << pid << ": " << elems.size()
                      << " elements, building exterior faces..." << std::flush;

            // 2. Build exterior face map using integer hash keys
            // Face key: sorted node IDs hashed to uint64
            struct FaceData {
                int nodes[4];   // original winding (up to 4 node IDs, 0-padded)
                int nCount;     // 3 or 4
                int elemId;
            };

            // Hash: combine sorted node IDs into a single key
            // For 3-node faces, pad 4th with 0
            auto makeFaceKey = [](int n0, int n1, int n2, int n3) -> uint64_t {
                int s[4] = {n0, n1, n2, n3};
                // Simple sort of 4 elements
                if (s[0] > s[1]) std::swap(s[0], s[1]);
                if (s[2] > s[3]) std::swap(s[2], s[3]);
                if (s[0] > s[2]) std::swap(s[0], s[2]);
                if (s[1] > s[3]) std::swap(s[1], s[3]);
                if (s[1] > s[2]) std::swap(s[1], s[2]);
                // Combine into hash — using mix to reduce collisions
                uint64_t h = (uint64_t)s[0];
                h = h * 2654435761ULL + (uint64_t)s[1];
                h = h * 2654435761ULL + (uint64_t)s[2];
                h = h * 2654435761ULL + (uint64_t)s[3];
                return h;
            };

            // face hash → list of face data (typically 1 or 2 entries)
            std::unordered_map<uint64_t, std::vector<FaceData>> faceCount;
            faceCount.reserve(elems.size() * 3); // ~half of 6 faces are shared

            for (auto& ei : elems) {
                for (int fi = 0; fi < 6; fi++) {
                    int raw[4];
                    for (int vi = 0; vi < 4; vi++)
                        raw[vi] = ei.n[hexFaceIdx[fi][vi]];
                    // Deduplicate (PENTA6: two nodes may be same)
                    int fn[4] = {raw[0], 0, 0, 0};
                    int nc = 1;
                    for (int vi = 1; vi < 4; vi++) {
                        bool dup = false;
                        for (int k = 0; k < nc; k++) if (fn[k] == raw[vi]) { dup = true; break; }
                        if (!dup) fn[nc++] = raw[vi];
                    }
                    if (nc < 3) continue; // degenerate

                    FaceData fd;
                    for (int k = 0; k < 4; k++) fd.nodes[k] = (k < nc) ? fn[k] : 0;
                    fd.nCount = nc;
                    fd.elemId = ei.eid;

                    uint64_t key = makeFaceKey(fn[0], fn[1], (nc > 2 ? fn[2] : 0), (nc > 3 ? fn[3] : 0));
                    faceCount[key].push_back(fd);
                }
            }

            // Build element centroid map (no std::set, just handle degenerate HEX→PENTA)
            std::unordered_map<int, Vector3D> elemCentroids;
            elemCentroids.reserve(elems.size());
            for (auto& ei : elems) {
                Vector3D c = {0,0,0};
                int cnt = 0;
                bool seen[8]; int seenIds[8];
                for (int i = 0; i < 8; i++) { seen[i] = false; seenIds[i] = 0; }
                for (int i = 0; i < 8; i++) {
                    bool isDup = false;
                    for (int j = 0; j < cnt; j++) if (seenIds[j] == ei.n[i]) { isDup = true; break; }
                    if (!isDup) {
                        seenIds[cnt++] = ei.n[i];
                        auto pp = getPos(ei.n[i]);
                        c.x += pp.x; c.y += pp.y; c.z += pp.z;
                    }
                }
                c.x /= cnt; c.y /= cnt; c.z /= cnt;
                elemCentroids[ei.eid] = c;
            }

            // Exterior faces: appear exactly once in faceCount
            struct ExtFace {
                int nodes[4];   // original winding
                int nCount;     // 3 or 4
                Vector3D normal;
            };
            std::vector<ExtFace> extFaces;
            extFaces.reserve(elems.size()); // rough estimate

            for (auto& [key, flist] : faceCount) {
                if (flist.size() != 1) continue;
                auto& fd = flist[0];
                // Compute normal from face winding
                Vector3D p0 = getPos(fd.nodes[0]);
                Vector3D p1 = getPos(fd.nodes[1]);
                Vector3D p2 = getPos(fd.nodes[2]);
                Vector3D e1 = {p1.x - p0.x, p1.y - p0.y, p1.z - p0.z};
                Vector3D e2 = {p2.x - p0.x, p2.y - p0.y, p2.z - p0.z};
                Vector3D n = {e1.y*e2.z - e1.z*e2.y,
                              e1.z*e2.x - e1.x*e2.z,
                              e1.x*e2.y - e1.y*e2.x};
                double mag = std::sqrt(n.x*n.x + n.y*n.y + n.z*n.z);
                if (mag < 1e-15) continue;
                n.x /= mag; n.y /= mag; n.z /= mag;
                // Ensure outward: normal should point away from element centroid
                Vector3D faceCtr = {0,0,0};
                for (int k = 0; k < fd.nCount; k++) {
                    auto pp = getPos(fd.nodes[k]);
                    faceCtr.x += pp.x; faceCtr.y += pp.y; faceCtr.z += pp.z;
                }
                double nf = (double)fd.nCount;
                faceCtr.x /= nf; faceCtr.y /= nf; faceCtr.z /= nf;
                auto& ec = elemCentroids[fd.elemId];
                Vector3D toFace = {faceCtr.x - ec.x, faceCtr.y - ec.y, faceCtr.z - ec.z};
                double dotCheck = n.x*toFace.x + n.y*toFace.y + n.z*toFace.z;
                if (dotCheck < 0) { n.x = -n.x; n.y = -n.y; n.z = -n.z; }
                ExtFace ef;
                for (int k = 0; k < 4; k++) ef.nodes[k] = fd.nodes[k];
                ef.nCount = fd.nCount;
                ef.normal = n;
                extFaces.push_back(ef);
            }

            // Free faceCount memory — no longer needed
            faceCount.clear();

            // 3. Build edge → adjacent exterior faces (hash map)
            using EdgeKey = std::pair<int,int>;
            auto makeEdge = [](int a, int b) -> EdgeKey {
                return a < b ? EdgeKey{a,b} : EdgeKey{b,a};
            };
            struct EdgeKeyHash {
                size_t operator()(const EdgeKey& e) const {
                    return std::hash<long long>()(((long long)e.first << 32) | e.second);
                }
            };
            std::unordered_map<EdgeKey, std::vector<int>, EdgeKeyHash> edgeFaces;
            edgeFaces.reserve(extFaces.size() * 2);
            for (int fi = 0; fi < (int)extFaces.size(); fi++) {
                auto& ef = extFaces[fi];
                for (int j = 0; j < ef.nCount; j++) {
                    EdgeKey ek = makeEdge(ef.nodes[j], ef.nodes[(j+1) % ef.nCount]);
                    edgeFaces[ek].push_back(fi);
                }
            }

            std::cout << "\r  [fillet] PID " << pid << ": " << extFaces.size()
                      << " exterior faces, finding sharp edges..." << std::flush;

            // 4. Find sharp edges and accumulate per-node normal sums
            // For each node on a sharp edge, accumulate the outward normals
            // of all adjacent exterior faces that form sharp edges at that node
            std::map<int, Vector3D> nodeNormalSum;  // nid → sum of outward normals from sharp edges
            std::map<int, double> nodeMinEdgeLen;    // nid → minimum adjacent edge length
            std::set<int> sharpNodes;

            // Sharp edge info stored with face indices for step 5 reuse
            struct SharpEdgeRef {
                EdgeKey ek;
                int fi0, fi1;   // face indices into extFaces
                double angle;
            };
            std::vector<SharpEdgeRef> sharpEdgeRefs;
            // node → indices into sharpEdgeRefs
            std::unordered_map<int, std::vector<int>> nodeSharpEdges;

            for (auto& [ek, faceIndices] : edgeFaces) {
                if (faceIndices.size() != 2) continue;
                auto& n1 = extFaces[faceIndices[0]].normal;
                auto& n2 = extFaces[faceIndices[1]].normal;
                // Dihedral angle between outward normals
                double dot = n1.x*n2.x + n1.y*n2.y + n1.z*n2.z;
                dot = std::max(-1.0, std::min(1.0, dot));
                double angle = std::acos(dot); // 0 = coplanar, π = opposite

                if (angle < angMinRad || angle > angMaxRad) continue;

                // This is a sharp edge — mark both nodes
                double edgeLen = 0;
                {
                    Vector3D pa = getPos(ek.first);
                    Vector3D pb = getPos(ek.second);
                    double dx = pb.x-pa.x, dy = pb.y-pa.y, dz = pb.z-pa.z;
                    edgeLen = std::sqrt(dx*dx + dy*dy + dz*dz);
                }

                int seIdx = (int)sharpEdgeRefs.size();
                sharpEdgeRefs.push_back({ek, faceIndices[0], faceIndices[1], angle});

                totalEdges++;
                for (int nid : {ek.first, ek.second}) {
                    sharpNodes.insert(nid);
                    nodeSharpEdges[nid].push_back(seIdx);
                    // Track min edge length at this node
                    auto it = nodeMinEdgeLen.find(nid);
                    if (it == nodeMinEdgeLen.end()) nodeMinEdgeLen[nid] = edgeLen;
                    else it->second = std::min(it->second, edgeLen);
                }
            }

            // For each sharp node, sum outward normals of ALL adjacent exterior faces
            // (not just faces on sharp edges — we need the full picture)
            std::unordered_map<int, std::vector<int>> nodeExtFaces;
            for (int fi = 0; fi < (int)extFaces.size(); fi++) {
                auto& ef = extFaces[fi];
                for (int k = 0; k < ef.nCount; k++) {
                    int nid = ef.nodes[k];
                    if (sharpNodes.count(nid))
                        nodeExtFaces[nid].push_back(fi);
                }
            }

            std::cout << "\r  [fillet] PID " << pid << ": " << sharpNodes.size()
                      << " sharp nodes, computing offsets..." << std::flush;

            // 5. Compute offset for each sharp node
            for (int nid : sharpNodes) {
                // Check R constraint: R < minEdgeLen / 2
                double minLen = nodeMinEdgeLen[nid];
                double localR = std::min(R, minLen * 0.5);
                if (localR < 1e-10) continue;

                // Collect unique outward normals at this node
                // Use normal-sum approach: deduplicate near-parallel normals
                Vector3D nsum = {0, 0, 0};
                auto& faces = nodeExtFaces[nid];
                std::vector<Vector3D> normals;
                for (int fi : faces) {
                    auto& nn = extFaces[fi].normal;
                    // Check if this normal is already represented (parallel dedup)
                    bool dup = false;
                    for (auto& existing : normals) {
                        double d = existing.x*nn.x + existing.y*nn.y + existing.z*nn.z;
                        if (d > 0.999) { dup = true; break; }
                    }
                    if (!dup) {
                        normals.push_back(nn);
                        nsum.x += nn.x; nsum.y += nn.y; nsum.z += nn.z;
                    }
                }

                if (normals.size() < 2) continue; // single face → no edge to fillet

                double nsumMag = std::sqrt(nsum.x*nsum.x + nsum.y*nsum.y + nsum.z*nsum.z);
                if (nsumMag < 1e-12) continue; // opposing normals cancel out

                // Per-edge fillet: collect unique bisector directions, take max magnitude
                // Multiple edge segments on the same geometric ridge share the same
                // bisector direction — dedup to avoid double-counting.
                Vector3D pos = getPos(nid);

                struct BisectContrib {
                    Vector3D dir;   // unit bisector direction (signed for convex/concave)
                    double mag;     // offset magnitude
                };
                std::vector<BisectContrib> contribs;

                auto nseIt = nodeSharpEdges.find(nid);
                if (nseIt == nodeSharpEdges.end()) continue;

                for (int seIdx : nseIt->second) {
                    auto& ser = sharpEdgeRefs[seIdx];
                    auto& ek2 = ser.ek;

                    auto& en1 = extFaces[ser.fi0].normal;
                    auto& en2 = extFaces[ser.fi1].normal;
                    double edot = en1.x*en2.x + en1.y*en2.y + en1.z*en2.z;
                    edot = std::max(-1.0, std::min(1.0, edot));


                    // Edge midpoint for concavity test
                    Vector3D epA = getPos(ek2.first);
                    Vector3D epB = getPos(ek2.second);
                    Vector3D eMid = {(epA.x+epB.x)/2, (epA.y+epB.y)/2, (epA.z+epB.z)/2};

                    Vector3D bisect = {en1.x+en2.x, en1.y+en2.y, en1.z+en2.z};
                    double bmag = std::sqrt(bisect.x*bisect.x + bisect.y*bisect.y + bisect.z*bisect.z);
                    if (bmag < 1e-12) continue;
                    Vector3D bhat = {bisect.x/bmag, bisect.y/bmag, bisect.z/bmag};

                    // Concavity test — use edge→element adjacency map
                    Vector3D eElemDir = {0,0,0};
                    auto eeIt = edgeElemAdj.find(makeEdge2(ek2.first, ek2.second));
                    if (eeIt != edgeElemAdj.end()) {
                        for (int eIdx : eeIt->second) {
                            auto& ec = elemCentroids[elems[eIdx].eid];
                            eElemDir.x += ec.x - eMid.x;
                            eElemDir.y += ec.y - eMid.y;
                            eElemDir.z += ec.z - eMid.z;
                        }
                    }
                    double ctest = bisect.x*eElemDir.x + bisect.y*eElemDir.y + bisect.z*eElemDir.z;
                    double esign = (ctest > 0) ? 1.0 : -1.0;

                    double nsumEdgeMag = std::sqrt(2.0 + 2.0 * edot);
                    if (nsumEdgeMag < 1e-10) continue;
                    double emag = localR * (1.0 - 1.0 / nsumEdgeMag);
                    if (emag < 1e-10) continue;

                    // Signed direction
                    Vector3D signedDir = {bhat.x * esign, bhat.y * esign, bhat.z * esign};

                    // Dedup: if a similar bisector direction already exists, take max magnitude
                    bool merged = false;
                    for (auto& c : contribs) {
                        double ddot = c.dir.x*signedDir.x + c.dir.y*signedDir.y + c.dir.z*signedDir.z;
                        if (ddot > 0.95) { // same ridge direction
                            c.mag = std::max(c.mag, emag);
                            merged = true;
                            break;
                        }
                    }
                    if (!merged) {
                        contribs.push_back({signedDir, emag});
                    }
                }

                if (contribs.empty()) continue;
                Vector3D totalDelta = {0, 0, 0};
                for (auto& c : contribs) {
                    totalDelta.x += c.dir.x * c.mag;
                    totalDelta.y += c.dir.y * c.mag;
                    totalDelta.z += c.dir.z * c.mag;
                }
                Vector3D newPos = {
                    pos.x + totalDelta.x,
                    pos.y + totalDelta.y,
                    pos.z + totalDelta.z
                };
                setPos(nid, newPos);
                totalMoved++;
            }

            std::cout << "\r  [fillet] PID " << pid << ": smoothing interior face nodes..."
                      << std::flush;

            // 6. Move interior face nodes near sharp edges (arc profile)
            // For each sharp edge, find face nodes within R/tan(β) and offset them
            // along the face inward normal by the arc profile amount.
            struct SharpEdgeInfo {
                EdgeKey ek;
                Vector3D pA, pB;       // edge endpoint positions
                Vector3D edgeDir;      // unit direction along edge
                double edgeLen;
                Vector3D n1, n2;       // outward normals of the two faces
                double dihedralAngle;  // angle between outward normals
                int face1, face2;      // indices into extFaces
            };
            std::vector<SharpEdgeInfo> sharpEdgeList;

            for (auto& [ek, faceIndices] : edgeFaces) {
                if (faceIndices.size() != 2) continue;
                auto& fn1 = extFaces[faceIndices[0]].normal;
                auto& fn2 = extFaces[faceIndices[1]].normal;
                double dot = fn1.x*fn2.x + fn1.y*fn2.y + fn1.z*fn2.z;
                dot = std::max(-1.0, std::min(1.0, dot));
                double angle = std::acos(dot);
                if (angle < angMinRad || angle > angMaxRad) continue;

                Vector3D pA = getPos(ek.first);
                Vector3D pB = getPos(ek.second);
                Vector3D ed = {pB.x-pA.x, pB.y-pA.y, pB.z-pA.z};
                double elen = std::sqrt(ed.x*ed.x + ed.y*ed.y + ed.z*ed.z);
                if (elen < 1e-15) continue;
                ed.x /= elen; ed.y /= elen; ed.z /= elen;

                sharpEdgeList.push_back({ek, pA, pB, ed, elen,
                                         fn1, fn2, angle,
                                         faceIndices[0], faceIndices[1]});
            }

            // Collect all exterior face nodes (excluding sharp nodes already moved)
            std::set<int> extFaceNodes;
            std::unordered_map<int, std::vector<int>> nodeToExtFace;
            for (int fi = 0; fi < (int)extFaces.size(); fi++) {
                auto& ef = extFaces[fi];
                for (int k = 0; k < ef.nCount; k++) {
                    int nid = ef.nodes[k];
                    if (!sharpNodes.count(nid)) {
                        extFaceNodes.insert(nid);
                        nodeToExtFace[nid].push_back(fi);
                    }
                }
            }

            // Compute max search distance for face node → sharp edge matching
            // tangentDist = R / tan(β), β = (π - α) / 2
            // Use the largest tangentDist across all sharp edges as search radius
            double maxSearchDist = 0;
            for (auto& sei : sharpEdgeList) {
                double beta = (M_PI - sei.dihedralAngle) / 2.0;
                double tb = std::tan(beta);
                if (std::abs(tb) > 1e-10) {
                    double td = R / tb;
                    if (td > maxSearchDist) maxSearchDist = td;
                }
            }
            // Add margin for edge length (point-to-segment distance can extend beyond endpoints)
            double gridCellSize = maxSearchDist * 2.0;
            if (gridCellSize < 1e-10) gridCellSize = R * 4.0;

            // Build spatial grid of sharp edges for O(1) neighbor lookup
            struct GridKey {
                int ix, iy, iz;
                bool operator==(const GridKey& o) const { return ix==o.ix && iy==o.iy && iz==o.iz; }
            };
            struct GridHash {
                size_t operator()(const GridKey& k) const {
                    size_t h = std::hash<int>()(k.ix);
                    h ^= std::hash<int>()(k.iy) + 0x9e3779b9 + (h<<6) + (h>>2);
                    h ^= std::hash<int>()(k.iz) + 0x9e3779b9 + (h<<6) + (h>>2);
                    return h;
                }
            };
            std::unordered_map<GridKey, std::vector<int>, GridHash> edgeGrid;
            double invCell = 1.0 / gridCellSize;

            for (int si = 0; si < (int)sharpEdgeList.size(); ++si) {
                auto& sei = sharpEdgeList[si];
                // Insert edge into all cells it touches (AABB of edge endpoints + margin)
                double xlo = std::min(sei.pA.x, sei.pB.x) - maxSearchDist;
                double xhi = std::max(sei.pA.x, sei.pB.x) + maxSearchDist;
                double ylo = std::min(sei.pA.y, sei.pB.y) - maxSearchDist;
                double yhi = std::max(sei.pA.y, sei.pB.y) + maxSearchDist;
                double zlo = std::min(sei.pA.z, sei.pB.z) - maxSearchDist;
                double zhi = std::max(sei.pA.z, sei.pB.z) + maxSearchDist;
                int ixlo = (int)std::floor(xlo * invCell), ixhi = (int)std::floor(xhi * invCell);
                int iylo = (int)std::floor(ylo * invCell), iyhi = (int)std::floor(yhi * invCell);
                int izlo = (int)std::floor(zlo * invCell), izhi = (int)std::floor(zhi * invCell);
                for (int ix = ixlo; ix <= ixhi; ++ix)
                    for (int iy = iylo; iy <= iyhi; ++iy)
                        for (int iz = izlo; iz <= izhi; ++iz)
                            edgeGrid[{ix, iy, iz}].push_back(si);
            }

            int faceNodeCount = 0;
            int totalFaceNodes = (int)extFaceNodes.size();
            int fnProgressInterval = std::max(1, totalFaceNodes / 20);

            for (int nid : extFaceNodes) {
                if (faceNodeCount % fnProgressInterval == 0) {
                    std::cout << "\r  [fillet] PID " << pid << ": face nodes "
                              << faceNodeCount << "/" << totalFaceNodes << "..." << std::flush;
                }
                ++faceNodeCount;

                Vector3D pos = getPos(nid);
                // Accumulate max offset from all nearby sharp edges
                Vector3D totalOffset = {0, 0, 0};
                bool moved = false;

                // Query spatial grid for nearby sharp edges
                int gx = (int)std::floor(pos.x * invCell);
                int gy = (int)std::floor(pos.y * invCell);
                int gz = (int)std::floor(pos.z * invCell);
                auto git = edgeGrid.find({gx, gy, gz});
                if (git == edgeGrid.end()) continue;

                for (int si : git->second) {
                    auto& sei = sharpEdgeList[si];
                    // Check if this node lies on a face coplanar with one of the edge's faces
                    bool onFace1 = false, onFace2 = false;
                    for (int fi : nodeToExtFace[nid]) {
                        auto& fn = extFaces[fi].normal;
                        double d1 = fn.x*sei.n1.x + fn.y*sei.n1.y + fn.z*sei.n1.z;
                        double d2 = fn.x*sei.n2.x + fn.y*sei.n2.y + fn.z*sei.n2.z;
                        if (d1 > 0.99) onFace1 = true;
                        if (d2 > 0.99) onFace2 = true;
                    }
                    if (!onFace1 && !onFace2) continue;

                    // Perpendicular distance from node to edge line
                    Vector3D ap = {pos.x - sei.pA.x, pos.y - sei.pA.y, pos.z - sei.pA.z};
                    double t = ap.x*sei.edgeDir.x + ap.y*sei.edgeDir.y + ap.z*sei.edgeDir.z;
                    // Clamp to edge segment
                    t = std::max(0.0, std::min(sei.edgeLen, t));
                    Vector3D closest = {sei.pA.x + t*sei.edgeDir.x,
                                        sei.pA.y + t*sei.edgeDir.y,
                                        sei.pA.z + t*sei.edgeDir.z};
                    double dx = pos.x - closest.x;
                    double dy = pos.y - closest.y;
                    double dz = pos.z - closest.z;
                    double dist = std::sqrt(dx*dx + dy*dy + dz*dz);

                    // Fillet geometry: β = half interior angle
                    double alpha = sei.dihedralAngle;
                    double beta = (M_PI - alpha) / 2.0;
                    double tanBeta = std::tan(beta);
                    if (std::abs(tanBeta) < 1e-10) continue;
                    double localR = R;
                    double tangentDist = localR / tanBeta;

                    if (dist < 1e-10 || dist > tangentDist) continue;

                    // Arc offset
                    double dFromTangent = tangentDist - dist;
                    double arg = localR * localR - dFromTangent * dFromTangent;
                    if (arg < 0) continue;
                    double offset = localR - std::sqrt(arg);
                    if (offset < 1e-10) continue;

                    // Offset direction
                    Vector3D faceNormal = onFace1 ? sei.n1 : sei.n2;
                    Vector3D nBisect = {sei.n1.x+sei.n2.x, sei.n1.y+sei.n2.y, sei.n1.z+sei.n2.z};
                    Vector3D avgEDir = {0,0,0};
                    auto neIt = nodeElemAdj.find(nid);
                    if (neIt != nodeElemAdj.end()) {
                        for (int eIdx : neIt->second) {
                            auto& ec = elemCentroids[elems[eIdx].eid];
                            avgEDir.x += ec.x - pos.x;
                            avgEDir.y += ec.y - pos.y;
                            avgEDir.z += ec.z - pos.z;
                        }
                    }
                    double bisectDot = nBisect.x*avgEDir.x + nBisect.y*avgEDir.y + nBisect.z*avgEDir.z;
                    double sign = (bisectDot > 0) ? 1.0 : -1.0;
                    Vector3D delta = {sign * faceNormal.x * offset,
                                      sign * faceNormal.y * offset,
                                      sign * faceNormal.z * offset};

                    if (std::abs(delta.x) > std::abs(totalOffset.x)) totalOffset.x = delta.x;
                    if (std::abs(delta.y) > std::abs(totalOffset.y)) totalOffset.y = delta.y;
                    if (std::abs(delta.z) > std::abs(totalOffset.z)) totalOffset.z = delta.z;
                    moved = true;
                }

                if (moved) {
                    Vector3D newPos = {pos.x + totalOffset.x,
                                       pos.y + totalOffset.y,
                                       pos.z + totalOffset.z};
                    setPos(nid, newPos);
                    totalMoved++;
                }
            }
        } // end pid loop

        // Clear progress line
        std::cout << "\r" << std::string(80, ' ') << "\r" << std::flush;

        std::ostringstream oss;
        oss << "[fillet] auto-detect: " << totalEdges/2 << " sharp edges found, "
            << totalMoved << " nodes moved across "
            << pidsToProcess.size() << " part(s), R=" << R
            << " angle=[" << op.angleMin << "°," << op.angleMax << "°]";
        infoMessages.push_back(oss.str());

        laplacianSmoothInterior(pidsToProcess, op.smoothIter);
        if (op.fixJacobian) fixNegativeJacobianElements(pidsToProcess);
        if (!jacobianVariantSkipped_.empty()) return refuseJacobianVariants();
        return true;
    }

    // ================================================================
    // LEGACY BBOX MODE (faces specified)
    // ================================================================
    int totalMovedAll = 0;
    for (int pid : pidsToProcess) {
        // Collect nodes belonging to target PID
        std::set<int> partNodes;
        for (auto& [eid, elem] : baseMesh_.elements) {
            if (removedElementIds_.count(eid)) continue;
            if (elem.partId != pid) continue;
            for (int nid : elem.nodeIds) if (nid > 0) partNodes.insert(nid);
        }
        for (auto& elem : addedElements_) {
            if (elem.pid != pid) continue;
            for (int nid : elem.nodeIds) if (nid > 0) partNodes.insert(nid);
        }
        if (partNodes.empty()) continue;

        // Bounding box
        double xmin =  1e18, xmax = -1e18;
        double ymin =  1e18, ymax = -1e18;
        double zmin =  1e18, zmax = -1e18;
        for (int nid : partNodes) {
            auto p = getPos(nid);
            xmin = std::min(xmin, p.x); xmax = std::max(xmax, p.x);
            ymin = std::min(ymin, p.y); ymax = std::max(ymax, p.y);
            zmin = std::min(zmin, p.z); zmax = std::max(zmax, p.z);
        }

        const double R = op.radius;
        int totalMoved = 0;

        for (const auto& faceStr : op.faces) {
            std::string face = faceStr;
            for (auto& c : face) c = (char)tolower((unsigned char)c);

            int moved = 0;
            for (int nid : partNodes) {
                auto p = getPos(nid);
                double x = p.x, y = p.y, z = p.z;

                double main_val, main_ref, main_sign;
                double s1, s1min, s1max;
                double s2, s2min, s2max;

                if (face == "z_max") {
                    main_val = z; main_ref = zmax; main_sign = +1;
                    s1 = x; s1min = xmin; s1max = xmax;
                    s2 = y; s2min = ymin; s2max = ymax;
                } else if (face == "z_min") {
                    main_val = z; main_ref = zmin; main_sign = -1;
                    s1 = x; s1min = xmin; s1max = xmax;
                    s2 = y; s2min = ymin; s2max = ymax;
                } else if (face == "x_max") {
                    main_val = x; main_ref = xmax; main_sign = +1;
                    s1 = y; s1min = ymin; s1max = ymax;
                    s2 = z; s2min = zmin; s2max = zmax;
                } else if (face == "x_min") {
                    main_val = x; main_ref = xmin; main_sign = -1;
                    s1 = y; s1min = ymin; s1max = ymax;
                    s2 = z; s2min = zmin; s2max = zmax;
                } else if (face == "y_max") {
                    main_val = y; main_ref = ymax; main_sign = +1;
                    s1 = x; s1min = xmin; s1max = xmax;
                    s2 = z; s2min = zmin; s2max = zmax;
                } else if (face == "y_min") {
                    main_val = y; main_ref = ymin; main_sign = -1;
                    s1 = x; s1min = xmin; s1max = xmax;
                    s2 = z; s2min = zmin; s2max = zmax;
                } else {
                    errorMessage_ = "fillet: unknown face '" + faceStr + "'";
                    return false;
                }

                bool inMainZone = (main_sign > 0) ? (main_val > main_ref - R)
                                                   : (main_val < main_ref + R);
                if (!inMainZone) continue;

                bool near_s1max = (s1 > s1max - R);
                bool near_s1min = (s1 < s1min + R);
                bool near_s2max = (s2 > s2max - R);
                bool near_s2min = (s2 < s2min + R);
                if (!near_s1max && !near_s1min && !near_s2max && !near_s2min) continue;

                double cmain = main_ref - main_sign * R;
                double cs1 = near_s1max ? (s1max - R) : (near_s1min ? (s1min + R) : s1);
                double cs2 = near_s2max ? (s2max - R) : (near_s2min ? (s2min + R) : s2);

                double dm = main_val - cmain;
                double d1 = s1 - cs1;
                double d2 = s2 - cs2;

                double new_main, new_s1, new_s2;
                double len;
                bool use_s1 = (near_s1max || near_s1min);
                bool use_s2 = (near_s2max || near_s2min);

                if (use_s1 && use_s2) {
                    len = std::sqrt(dm*dm + d1*d1 + d2*d2);
                    if (len < 1e-12) continue;
                    new_main = cmain + R * dm / len;
                    new_s1   = cs1   + R * d1 / len;
                    new_s2   = cs2   + R * d2 / len;
                } else if (use_s1) {
                    len = std::sqrt(dm*dm + d1*d1);
                    if (len < 1e-12) continue;
                    new_main = cmain + R * dm / len;
                    new_s1   = cs1   + R * d1 / len;
                    new_s2   = s2;
                } else {
                    len = std::sqrt(dm*dm + d2*d2);
                    if (len < 1e-12) continue;
                    new_main = cmain + R * dm / len;
                    new_s1   = s1;
                    new_s2   = cs2   + R * d2 / len;
                }

                Vector3D newPos;
                if (face == "z_max" || face == "z_min") {
                    newPos = {new_s1, new_s2, new_main};
                } else if (face == "x_max" || face == "x_min") {
                    newPos = {new_main, new_s1, new_s2};
                } else {
                    newPos = {new_s1, new_main, new_s2};
                }
                setPos(nid, newPos);
                moved++;
            }
            totalMoved += moved;
        }
        totalMovedAll += totalMoved;
    }

    std::ostringstream oss;
    oss << "[fillet] " << totalMovedAll << " nodes moved across "
        << pidsToProcess.size() << " part(s), R=" << op.radius
        << " face(s):";
    for (auto& f : op.faces) oss << " " << f;
    infoMessages.push_back(oss.str());

    laplacianSmoothInterior(pidsToProcess, op.smoothIter);
    if (op.fixJacobian) fixNegativeJacobianElements(pidsToProcess);
    if (!jacobianVariantSkipped_.empty()) return refuseJacobianVariants();
    return true;
}

// ============================================================
// fixNegativeJacobianElements — post-fillet quality repair
// ============================================================
// laplacianSmoothInterior — Laplacian smoothing for interior nodes
// ============================================================
// Exterior (surface) nodes are pinned; only interior nodes are relaxed.
// Adjacency graph is built once; each iteration is O(N_interior * avg_neighbors).

void ModelAssembler::laplacianSmoothInterior(const std::vector<int>& pids, int iterations) {
    if (iterations <= 0) return;

    std::set<int> pidSet(pids.begin(), pids.end());

    // Build addedNodes index for O(1) lookup
    std::unordered_map<int, int> addedNodeIdx;
    for (int i = 0; i < (int)addedNodes_.size(); ++i)
        addedNodeIdx[addedNodes_[i].id] = i;

    auto getPos = [&](int nid) -> Vector3D {
        auto it = modifiedNodePositions_.find(nid);
        if (it != modifiedNodePositions_.end()) return it->second;
        auto nit = baseMesh_.nodes.find(nid);
        if (nit != baseMesh_.nodes.end()) return nit->second.position;
        auto ait = addedNodeIdx.find(nid);
        if (ait != addedNodeIdx.end()) {
            auto& n = addedNodes_[ait->second];
            return {n.x, n.y, n.z};
        }
        return {0, 0, 0};
    };

    auto setPos = [&](int nid, const Vector3D& p) {
        modifiedNodePositions_[nid] = p;
        auto ait = addedNodeIdx.find(nid);
        if (ait != addedNodeIdx.end()) {
            addedNodes_[ait->second].x = p.x;
            addedNodes_[ait->second].y = p.y;
            addedNodes_[ait->second].z = p.z;
        }
    };

    // 1. Collect all nodes belonging to target PIDs and build adjacency
    std::set<int> allNodes;
    // face count per sorted face key → detect exterior faces (count == 1)
    std::map<std::array<int, 4>, int> faceCount;

    auto sortedFace = [](int a, int b, int c, int d) -> std::array<int, 4> {
        std::array<int, 4> f = {a, b, c, d};
        std::sort(f.begin(), f.end());
        return f;
    };

    // Adjacency: node → set of neighbor nodes (from element edges)
    std::unordered_map<int, std::vector<int>> adj;

    // Process baseMesh_ elements
    for (auto& [eid, elem] : baseMesh_.elements) {
        if (removedElementIds_.count(eid)) continue;
        if (!pidSet.count(elem.partId)) continue;
        if (elem.type != ElementType::HEX8) continue;

        for (int i = 0; i < 8; ++i) allNodes.insert(elem.nodeIds[i]);

        // 12 edges → adjacency
        // 모서리·면 표는 **위상 정본**(`topo::`)을 쓴다. 여기 사본이 있었다(이 함수에 두 벌,
        // 모서리까지 네 벌). 이 블록은 HEX8 만 다루고 면 키를 **정렬**해 쓰므로 감김은 무관하다 —
        // 정본과 바이트까지 같은 결과가 나온다. 사본을 두면 언젠가 갈린다.
        for (const auto& e : topo::edgesOf(ElementType::HEX8)) {
            int a = elem.nodeIds[e.first], b = elem.nodeIds[e.second];
            adj[a].push_back(b);
            adj[b].push_back(a);
        }

        // 6 faces → face count for exterior detection (키를 정렬하므로 감김 무관)
        for (const auto& f : topo::facesOf(ElementType::HEX8)) {
            auto key = sortedFace(elem.nodeIds[f.v[0]], elem.nodeIds[f.v[1]],
                                   elem.nodeIds[f.v[2]], elem.nodeIds[f.v[3]]);
            faceCount[key]++;
        }
    }

    // Process addedElements_
    for (auto& elem : addedElements_) {
        if (!pidSet.count(elem.pid)) continue;
        if (elem.type != ElementType::HEX8) continue;

        for (int i = 0; i < 8; ++i) allNodes.insert(elem.nodeIds[i]);

        // 모서리·면 표는 **위상 정본**(`topo::`)을 쓴다. 여기 사본이 있었다(이 함수에 두 벌,
        // 모서리까지 네 벌). 이 블록은 HEX8 만 다루고 면 키를 **정렬**해 쓰므로 감김은 무관하다 —
        // 정본과 바이트까지 같은 결과가 나온다. 사본을 두면 언젠가 갈린다.
        for (const auto& e : topo::edgesOf(ElementType::HEX8)) {
            int a = elem.nodeIds[e.first], b = elem.nodeIds[e.second];
            adj[a].push_back(b);
            adj[b].push_back(a);
        }

        for (const auto& f : topo::facesOf(ElementType::HEX8)) {
            auto key = sortedFace(elem.nodeIds[f.v[0]], elem.nodeIds[f.v[1]],
                                   elem.nodeIds[f.v[2]], elem.nodeIds[f.v[3]]);
            faceCount[key]++;
        }
    }

    // 2. Identify exterior (surface) nodes — nodes on any face with count == 1
    std::set<int> surfaceNodes;
    for (auto& [fkey, cnt] : faceCount) {
        if (cnt == 1) {  // Exterior face
            for (int nid : fkey) surfaceNodes.insert(nid);
        }
    }

    // Interior nodes = allNodes - surfaceNodes
    std::vector<int> interiorNodes;
    interiorNodes.reserve(allNodes.size());
    for (int nid : allNodes) {
        if (!surfaceNodes.count(nid)) interiorNodes.push_back(nid);
    }

    if (interiorNodes.empty()) return;

    // De-duplicate adjacency lists
    for (auto& [nid, neighbors] : adj) {
        std::sort(neighbors.begin(), neighbors.end());
        neighbors.erase(std::unique(neighbors.begin(), neighbors.end()), neighbors.end());
    }

    // 3. Iterate: move each interior node to average of neighbors
    int totalMoved = 0;
    for (int iter = 0; iter < iterations; ++iter) {
        for (int nid : interiorNodes) {
            auto ait = adj.find(nid);
            if (ait == adj.end() || ait->second.empty()) continue;

            Vector3D avg = {0, 0, 0};
            int count = 0;
            for (int nb : ait->second) {
                Vector3D p = getPos(nb);
                avg.x += p.x; avg.y += p.y; avg.z += p.z;
                count++;
            }
            if (count > 0) {
                avg.x /= count; avg.y /= count; avg.z /= count;
                setPos(nid, avg);
                if (iter == 0) totalMoved++;
            }
        }
    }

    if (totalMoved > 0) {
        std::ostringstream msg;
        msg << "[fillet] Laplacian smooth: " << totalMoved << " interior nodes, "
            << iterations << " iterations";
        infoMessages.push_back(msg.str());
    }
}

// ============================================================
// Scans all HEX8 elements in the given PIDs for negative Jacobians.
// Negative-J hexes are decomposed into 5 TET4 elements (Dompierre split).
// If any resulting TET4 still has negative volume it is discarded.

void ModelAssembler::fixNegativeJacobianElements(const std::vector<int>& pids) {
    // Build fast PID lookup
    std::set<int> pidSet(pids.begin(), pids.end());

    // Build addedNodes index for O(1) lookup
    std::unordered_map<int, int> addedNodeIdx;
    for (int i = 0; i < (int)addedNodes_.size(); ++i)
        addedNodeIdx[addedNodes_[i].id] = i;

    // Helper: get node position (same logic as applyFillet getPos)
    auto getPos = [&](int nid) -> Vector3D {
        auto it = modifiedNodePositions_.find(nid);
        if (it != modifiedNodePositions_.end()) return it->second;
        auto nit = baseMesh_.nodes.find(nid);
        if (nit != baseMesh_.nodes.end()) return nit->second.position;
        auto ait = addedNodeIdx.find(nid);
        if (ait != addedNodeIdx.end()) {
            auto& n = addedNodes_[ait->second];
            return {n.x, n.y, n.z};
        }
        return {0, 0, 0};
    };

    ElementQualityChecker checker;
    int negCount = 0, splitCount = 0, removedCount = 0;

    // --- Phase 1: Check baseMesh_ elements ---
    std::vector<int> badBaseEids;
    for (auto& [eid, elem] : baseMesh_.elements) {
        if (removedElementIds_.count(eid)) continue;
        if (!pidSet.count(elem.partId)) continue;
        if (elem.type != ElementType::HEX8) continue;

        std::array<Vector3D, 8> nodes;
        for (int i = 0; i < 8; ++i) nodes[i] = getPos(elem.nodeIds[i]);

        auto metrics = checker.checkHex8(nodes);
        if (metrics.minJacobian <= ElementQualityChecker::MIN_JACOBIAN_ERROR) {
            // 옵션 변형(`*ELEMENT_SOLID_ORTHO` …)은 사면체로 쪼개면 덧카드(재질 방향 …)를 물려줄 규칙이 없다 — 쪼개지 않고 적어 두면
            // 부르는 쪽(applyFillet)이 거절한다(D17 · 2026-12-04)
            // 물려줄 수 있는 변형(`_ORTHO`)은 사면체 자식이 키워드 · 덧카드를 받는다(2026-12-04 · 변형 요소 물려주기 규칙)
            if (baseMesh_.variantOf(eid) && !inheritBlock(eid, InheritOp::Fillet).empty()) { jacobianVariantSkipped_.push_back(eid); continue; }
            badBaseEids.push_back(eid);
            negCount++;
        }
    }

    // --- Phase 2: Check addedElements_ ---
    std::vector<int> badAddedIndices;
    for (int ai = 0; ai < (int)addedElements_.size(); ++ai) {
        auto& elem = addedElements_[ai];
        if (!pidSet.count(elem.pid)) continue;
        if (elem.type != ElementType::HEX8) continue;

        std::array<Vector3D, 8> nodes;
        for (int i = 0; i < 8; ++i) nodes[i] = getPos(elem.nodeIds[i]);

        auto metrics = checker.checkHex8(nodes);
        if (metrics.minJacobian <= ElementQualityChecker::MIN_JACOBIAN_ERROR) {
            badAddedIndices.push_back(ai);
            negCount++;
        }
    }

    if (negCount == 0) return;  // All clean

    std::cout << "[fillet] " << negCount << " negative-Jacobian HEX8 detected, splitting to TET4...\n";

    // Helper: decompose one HEX8 into up to 5 TET4, discard invalid ones
    auto splitHex = [&](const std::array<int, 8>& hexNodes, int pid) -> int {
        int added = 0;
        for (int t = 0; t < 5; ++t) {
            std::array<int, 8> tetNodeIds{};
            tetNodeIds[0] = hexNodes[HEX8_TO_TET4[t][0]];
            tetNodeIds[1] = hexNodes[HEX8_TO_TET4[t][1]];
            tetNodeIds[2] = hexNodes[HEX8_TO_TET4[t][2]];
            tetNodeIds[3] = hexNodes[HEX8_TO_TET4[t][3]];
            // TET4 stored as degenerate HEX8: N4=N5=N6=N7=N3
            tetNodeIds[4] = tetNodeIds[3];
            tetNodeIds[5] = tetNodeIds[3];
            tetNodeIds[6] = tetNodeIds[3];
            tetNodeIds[7] = tetNodeIds[3];

            // Validate TET4 volume
            std::array<Vector3D, 4> tetPos;
            for (int i = 0; i < 4; ++i) tetPos[i] = getPos(tetNodeIds[i]);

            double vol = ElementQualityChecker::computeVolumeTet4(tetPos);
            if (vol <= ElementQualityChecker::MIN_JACOBIAN_ERROR) {
                // Try flipping orientation (swap nodes 2 and 3)
                std::swap(tetNodeIds[2], tetNodeIds[3]);
                tetNodeIds[4] = tetNodeIds[3];
                tetNodeIds[5] = tetNodeIds[3];
                tetNodeIds[6] = tetNodeIds[3];
                tetNodeIds[7] = tetNodeIds[3];
                for (int i = 0; i < 4; ++i) tetPos[i] = getPos(tetNodeIds[i]);
                vol = ElementQualityChecker::computeVolumeTet4(tetPos);
                if (vol <= ElementQualityChecker::MIN_JACOBIAN_ERROR) {
                    continue;  // Discard this tet — truly degenerate
                }
            }

            bumpId(maxElementId_, "요소 번호");
            AddedElement tet;
            tet.id = maxElementId_;
            tet.pid = pid;
            tet.nodeIds = tetNodeIds;
            tet.type = ElementType::TET4;
            addedElements_.push_back(tet);
            added++;
        }
        return added;
    };

    // --- Phase 3: Split bad baseMesh_ elements ---
    for (int eid : badBaseEids) {
        auto& elem = baseMesh_.elements.at(eid);
        const size_t before = addedElements_.size();
        int nTets = splitHex(elem.nodeIds, elem.partId);
        if (baseMesh_.variantOf(eid))   // 변형 부모 — 사면체 자식이 키워드 · 덧카드를 받는다
            for (size_t k = before; k < addedElements_.size(); ++k) addedVariantFrom_[addedElements_[k].id] = eid;
        removedElementIds_.insert(eid);
        if (nTets > 0) splitCount++;
        else removedCount++;
    }

    // --- Phase 4: Split bad addedElements_ (iterate in reverse to not invalidate indices) ---
    // Collect info first, then mark for removal
    struct BadAdded { std::array<int, 8> nodeIds; int pid; int origId; };
    std::vector<BadAdded> badAddedInfo;
    std::set<int> badAddedIdSet;
    for (int ai : badAddedIndices) {
        auto& elem = addedElements_[ai];
        badAddedInfo.push_back({elem.nodeIds, elem.pid, elem.id});
        badAddedIdSet.insert(elem.id);
    }

    // Remove bad added elements (erase from vector)
    addedElements_.erase(
        std::remove_if(addedElements_.begin(), addedElements_.end(),
            [&](const AddedElement& e) { return badAddedIdSet.count(e.id) > 0; }),
        addedElements_.end());

    // Now split them into TET4
    for (auto& bad : badAddedInfo) {
        int nTets = splitHex(bad.nodeIds, bad.pid);
        if (nTets > 0) splitCount++;
        else removedCount++;
    }

    // --- Report ---
    std::ostringstream msg;
    msg << "[fillet] Jacobian fix: " << splitCount << " HEX8 → TET4 split";
    if (removedCount > 0)
        msg << ", " << removedCount << " removed (degenerate)";
    infoMessages.push_back(msg.str());
}

// ============================================================
// applyCnrb2Solid
// ============================================================

bool ModelAssembler::applyCnrb2Solid(const Cnrb2SolidOperation& op) {
    Cnrb2SolidConfig cfg;
    cfg.targetPids       = op.targetPids;
    cfg.E                = op.E;
    cfg.PR               = op.PR;
    cfg.RHO              = op.RHO;
    cfg.radiusScale      = op.radiusScale;
    cfg.numCircumNodes   = op.numCircumNodes;
    cfg.innerRadiusRatio = op.innerRadiusRatio;
    cfg.axisDirection    = op.axisDirection;
    cfg.zTolerance       = op.zTolerance;
    cfg.rTolerance       = op.rTolerance;
    cfg.headOffsetR      = op.headOffsetR;
    cfg.headThickness    = op.headThickness;
    cfg.headPosition     = op.headPosition;

    ConsoleOutput console;
    // 새 tied 접촉의 CID 는 덱과 인클루드의 기존 `_ID` CID 위로(같은 스캐너)
    int maxContactId = std::max(ct_findMaxContactId(rawLines_), inclMax(ct_findMaxContactId));
    int n = cnrb2solid_convert(rawLines_, cfg,
                                maxNodeId_, maxElementId_,
                                maxSectionId_, maxMaterialId_,
                                maxSetId_, maxPartId_,
                                maxContactId, console);
    if (n < 0) {
        errorMessage_ = "[cnrb2solid] Conversion failed";
        return false;
    }
    char buf[64];
    snprintf(buf, sizeof(buf), "[cnrb2solid] Converted %d CNRB(s)", n);
    infoMessages.push_back(buf);
    return true;
}

bool ModelAssembler::applyHFDamp(const HFDampOperation& op) {
    HFDampConfig cfg;
    cfg.dtTarget   = op.dtTarget;
    cfg.cdamp      = op.cdamp;
    cfg.fhighRatio = op.fhighRatio;
    cfg.mode       = op.mode;
    cfg.tssfac     = op.tssfac;

    ConsoleOutput console;
    // 선택형은 인클루드 닫힘을 펼친 줄에서 파트를 본다 — 독립 op 과 같은 규칙(키워드는 주 덱에 넣는다)
    std::vector<std::string> flat;
    if (!incl_.files.empty()) flat = include_closure::flatten(rawLines_, baseModelPath_, incl_);
    int rc = hfdamp_apply(rawLines_, cfg, maxSetId_, console, incl_.files.empty() ? nullptr : &flat,
                          incl_.complete());
    if (rc != 0) {
        errorMessage_ = "[hfdamp] Failed to apply damping";
        return false;
    }
    char buf[128];
    snprintf(buf, sizeof(buf), "[hfdamp] Inserted DAMPING_FREQUENCY_RANGE_DEFORM (mode=%s)", cfg.mode.c_str());
    infoMessages.push_back(buf);
    return true;
}

// ─────────────────────────────────────────────────────────────────────────────
// applyBattery — generate battery K-file and *INCLUDE it in the assembly
// ─────────────────────────────────────────────────────────────────────────────
// ── battery 가 볼 「이미 쓰는 번호」(2026-11-08 · 6차 검토 G3) ───────────────────────────────────────────────────────────
// 족마다 battery 번호가 **실제로** 겹치나를 보려고, 이 실행의 모델이 이미 쓰는 번호를 줄에서 모은다. 넘치게 센다(겹친다고
// 잘못 보면 옮길 뿐이고, 못 보면 번호가 둘이 된다) — 절점 줄은 칸 폭 읽기와 첫 토큰 읽기를 다 센다(리더는 둘 중 하나로 읽는다),
// 요소는 격자 카드 색인(`ecBuildIndex` — 리더와 같은 너그러운 칸 읽기)과 격자 밖 걸음(줄 수를 모르는 꼴은 줄마다 첫 칸)을 다 센다.

// 절점 — `*NODE`(칸 폭 · 첫 토큰) · 스칼라 절점(`*NODE_SCALAR` · `_VALUE` 칸 0)
static void ma_nodeIdsIn(const std::vector<std::string>& lines, std::vector<long long>& out) {
    const int deckFw = deckFieldWidth(lines);
    int fw = deckFw;
    bool plain = false, scalar = false;
    for (const auto& l : lines) {
        if (deckscan::isKeywordLine(l)) {
            const std::string kw = deckscan::kwBare(deckscan::keywordToken(l));
            plain = (kw == "*NODE");
            scalar = isScalarNodeKeyword(kw);
            fw = keywordFieldWidth(l, deckFw);
            continue;
        }
        if (!plain && !scalar) continue;
        const size_t g = l.find_first_not_of(" \t");
        if (g == std::string::npos || l[g] == '$') continue;
        std::string body = l;
        const size_t cm = body.find('$');
        if (cm != std::string::npos) body.erase(cm);
        const int fixed = deckscan::fieldInt(deckscan::cardFields(body, fw), 0);
        if (fixed > 0) out.push_back(fixed);
        const int strict = deckscan::fieldInt(deckscan::fieldsFixed(body, fw), 0);   // 칸대로(LS-DYNA) — 어긋난 줄이면 다를 수 있다(R1)
        if (strict > 0 && strict != fixed) out.push_back(strict);
        const size_t a = body.find_first_not_of(" \t");
        if (a == std::string::npos) continue;
        const size_t b = body.find_first_of(" \t,", a);
        int tok = 0;
        if (deckscan::toInt(body.substr(a, b == std::string::npos ? std::string::npos : b - a), tok) && tok > 0 && tok != fixed)
            out.push_back(tok);
    }
}

// 요소 — 모든 요소 족(격자 · 보 · 이산 · 질량 · 안전띠 · 플롯 · 줄 수를 모르는 변형)
static void ma_elemIdsIn(const std::vector<std::string>& lines, std::vector<long long>& out) {
    // 색인을 짓지 않고 걸음만 — 줄마다 칸을 두지 않는다(3차 4판 L-18)
    ecWalk(lines, false, 0, [&out](size_t, const std::vector<size_t>&, int eid, int, const ElementKeywordInfo&, const ElementCardSpan&, int, bool) {
               if (eid > 0) out.push_back(eid);
           },
           [](size_t) {}, [](const ElementKeywordInfo&) {});
    forEachNonGridElementCard(lines, [&out](const NonGridElementCard& c) { if (c.eid > 0) out.push_back(c.eid); });
}

// 파트 — 맨 `*PART`(·`_TITLE`)의 PID · SECID 가 모두 양수인 줄(리더의 `prescanPartSections` 와 같은 규칙)과 변형(`cur_scanPartVariantIds`)
static void ma_partIdsIn(const std::vector<std::string>& lines, std::vector<long long>& out) {
    const int deckFw = deckFieldWidth(lines);
    int fw = 10;
    bool inPart = false;
    for (const auto& l : lines) {
        if (deckscan::isKeywordLine(l)) {
            const std::string kw = deckscan::kwBare(deckscan::keywordToken(l));
            inPart = (kw == "*PART" || kw == "*PART_TITLE");
            fw = keywordFieldWidth(l, deckFw) == 20 ? 20 : 10;
            continue;
        }
        if (!inPart || !deckscan::isDataLine(l)) continue;
        // 칸대로(LS-DYNA) · 어긋난 줄의 너그러운 읽기 둘 다(R1 — 넘치게)
        for (const auto& f : {deckscan::fieldsFixed(l, fw), deckscan::cardFields(l, fw)}) {
            const int pid = deckscan::fieldInt(f, 0);
            if (pid > 0 && deckscan::fieldInt(f, 1) > 0) out.push_back(pid);
        }
    }
    for (const auto& [pid, kw] : cur_scanPartVariantIds(lines)) { (void)kw; out.push_back(pid); }
}

// 접촉 — `*CONTACT_…_ID` 의 ID 카드 CID(1~10열 · 쉼표가 그 안에 있으면 그 앞). contact 정본 리더(`ct_parseContacts` — `contact create` ·
// 번호 발급 `ct_findMaxContactId` 와 같은 칸)의 값을 그대로 쓴다. ★예전엔 `cardFields` 로 읽어, ID 카드가 `CID I10 + HEADING A70` 인
// `         3Metal-Metal thermal`(LS-PrePost · 우리 `contact create` 가 쓰는 꼴)을 토큰 「3Metal-Metal」 로 읽고 CID 를 놓쳤다
// (2026-11-08 · 최종 검토 R1 — battery 접촉이 기존 CID 3 과 겹친 채 rc 0 · LS-DYNA 의 OPTION3 은 ID 뿐이다)
static void ma_contactIdsIn(const std::vector<std::string>& lines, std::vector<long long>& out) {
    for (const auto& c : ct_parseContacts(lines))
        if (c.hasId && c.idCid > 0) out.push_back(c.idCid);
}

std::vector<std::vector<std::pair<long long, long long>>> ModelAssembler::batteryTakenSpans() const {
    std::vector<std::vector<long long>> ids(bat::FAM_COUNT);
    auto scanLines = [&ids](const std::vector<std::string>& L) {
        ma_nodeIdsIn(L, ids[bat::FAM_NODE]);
        ma_elemIdsIn(L, ids[bat::FAM_ELEM]);
        ma_partIdsIn(L, ids[bat::FAM_PART]);
        for (int v : cur_scanSectionIdsInUse(L)) ids[bat::FAM_SECTION].push_back(v);
        for (int v : matids::inUse(L)) ids[bat::FAM_MAT].push_back(v);
        for (int fam : {bat::FAM_TMAT, bat::FAM_HOURGLASS, bat::FAM_CURVE}) ma_definedIdsIn(L, fam, ids[static_cast<size_t>(fam)]);
        cur_setIdsIn(L, ids[bat::FAM_SET]);
        ma_contactIdsIn(L, ids[bat::FAM_CONTACT]);
    };
    // 줄 — 주 덱(앞 op 이 넣은 블록까지) · 인클루드 · 이 실행이 덧붙인 battery 덱의 머리 · 덱 쓰기 때 넣을 블록(새 파트 · 섹션 · 재질 …)
    scanLines(rawLines_);
    for (const auto& f : incl_.files) scanLines(f.lines);
    for (const auto& d : addedDecks_) scanLines(d);
    {
        std::vector<std::string> pending;
        for (const auto& blk : addedKeywordBlocks_) {
            std::istringstream in(blk);
            for (std::string l; std::getline(in, l);) pending.push_back(l);
        }
        scanLines(pending);
    }
    // 메모리 — 리더가 읽은 것(주 덱) · 앞 op 이 더한 절점 · 요소
    for (const auto& [nid, n] : baseMesh_.nodes) { (void)n; ids[bat::FAM_NODE].push_back(nid); }
    for (const auto& [eid, e] : baseMesh_.elements) { (void)e; ids[bat::FAM_ELEM].push_back(eid); }
    for (const auto& [pid, p] : baseMesh_.parts) { (void)p; ids[bat::FAM_PART].push_back(pid); }
    for (const auto& [mid, m] : baseMesh_.materials) { (void)m; ids[bat::FAM_MAT].push_back(mid); }
    for (const auto& n : addedNodes_) ids[bat::FAM_NODE].push_back(n.id);
    for (const auto& e : addedElements_) ids[bat::FAM_ELEM].push_back(e.id);
    for (const auto& e : addedShellElements_) ids[bat::FAM_ELEM].push_back(e.id);
    // 커서 — 로드 뒤 이 실행이 커서로 낸 번호 전부(그 위 ~ 지금 커서 — 덱 쓰기 때 내보낼 것까지 넘치게)
    const IdMaxima now = idMaxima();
    struct Window { int fam, from, to; };
    const Window windows[] = {{bat::FAM_NODE, loadMaxima_.node, now.node},          {bat::FAM_ELEM, loadMaxima_.elem, now.elem},
                              {bat::FAM_PART, loadMaxima_.part, now.part},          {bat::FAM_SECTION, loadMaxima_.section, now.section},
                              {bat::FAM_MAT, loadMaxima_.material, now.material}, {bat::FAM_SET, loadMaxima_.set, now.set}};
    std::vector<bat::IdSpans> extra(bat::FAM_COUNT);
    for (const auto& w : windows)
        if (w.to > w.from) extra[static_cast<size_t>(w.fam)].emplace_back(w.from + 1LL, static_cast<long long>(w.to));
    // 앞 battery 덱의 번호(옮긴 뒤) — 머리만 둔 `addedDecks_` 에 없는 절점 · 요소까지
    for (size_t fam = 0; fam < batteryIds_.size() && fam < extra.size(); ++fam)
        extra[fam].insert(extra[fam].end(), batteryIds_[fam].begin(), batteryIds_[fam].end());
    std::vector<std::vector<std::pair<long long, long long>>> out(bat::FAM_COUNT);
    for (size_t fam = 0; fam < out.size(); ++fam) out[fam] = bat::spansOf(std::move(ids[fam]), std::move(extra[fam]));
    return out;
}

bool ModelAssembler::partIdInUse(int pid) const {
    if (baseMesh_.parts.count(pid)) return true;
    for (const auto& [eid, e] : baseMesh_.elements) { (void)eid; if (e.partId == pid) return true; }
    for (const auto& e : addedElements_) if (e.pid == pid) return true;
    for (const auto& e : addedShellElements_) if (e.pid == pid) return true;
    std::vector<long long> ids;
    ma_partIdsIn(rawLines_, ids);
    for (const auto& f : incl_.files) ma_partIdsIn(f.lines, ids);
    for (const auto& d : addedDecks_) ma_partIdsIn(d, ids);
    {
        std::vector<std::string> pending;
        for (const auto& blk : addedKeywordBlocks_) {
            std::istringstream in(blk);
            for (std::string l; std::getline(in, l);) pending.push_back(l);
        }
        ma_partIdsIn(pending, ids);
    }
    if (std::find(ids.begin(), ids.end(), static_cast<long long>(pid)) != ids.end()) return true;
    if (static_cast<size_t>(bat::FAM_PART) < batteryIds_.size())
        for (const auto& [lo, hi] : batteryIds_[bat::FAM_PART]) if (pid >= lo && pid <= hi) return true;
    return false;
}

// ★IGA 가 베낄 재질 묶음의 길이를 모를 때(꼴을 모름 — `matids` 표 밖) 같은 블록 뒤쪽에 다른 재질이 쌓여 있는가(2026-11-22 · 3차 3판 L-12).
// 베끼기는 블록 끝까지라 쌓인 이웃까지 IGA 인클루드에 실려 그 MID 가 둘이 된다. 뒤쪽 줄의 첫 칸이 `*PART` 가 가리키는 다른 MID 면
// 이웃으로 보고 까닭을 돌려준다(빈 글이면 괜찮다) — 그 줄 수가 꼴마다 달라 묶음 끝을 가를 수 없다
std::string ModelAssembler::stackedNeighborAfter(int mid) const {
    std::set<int> used;
    auto collect = [&used](const std::vector<std::string>& L) {
        const int deckFw = deckFieldWidth(L);
        int fw = 10;
        bool inPart = false;
        for (const auto& l : L) {
            if (deckscan::isKeywordLine(l)) {
                const std::string kw = deckscan::kwBare(deckscan::keywordToken(l));
                inPart = (kw == "*PART" || kw == "*PART_TITLE");
                fw = keywordFieldWidth(l, deckFw) >= 20 ? 20 : 10;
                continue;
            }
            if (!inPart || !deckscan::isDataLine(l)) continue;
            const auto f = deckscan::cardFields(l, fw);
            if (deckscan::fieldInt(f, 0) > 0 && deckscan::fieldInt(f, 1) > 0 && deckscan::fieldInt(f, 2) > 0) used.insert(deckscan::fieldInt(f, 2));
        }
    };
    collect(rawLines_);
    for (const auto& f : incl_.files) collect(f.lines);
    std::vector<const std::vector<std::string>*> srcs{&rawLines_};
    for (const auto& f : incl_.files) srcs.push_back(&f.lines);
    for (const auto* L : srcs) {
        const auto sc = matids::scan(*L);
        const auto it = sc.defs.find(mid);
        if (it == sc.defs.end()) continue;
        const auto& blk = sc.blocks[it->second.front().first];
        const auto& st = blk.sets[it->second.front().second];
        if (st.exact) return "";
        for (size_t l = st.card1 + 1; l < blk.end; ++l) {
            int v = 0;
            if ((*L)[l].empty() || (*L)[l][0] == '$' || !deckscan::digitsField((*L)[l], blk.width, v)) continue;
            if (v != mid && used.count(v))
                return "MID " + std::to_string(mid) + " 의 재질 꼴(" + deckscan::kwBare(deckscan::keywordToken((*L)[blk.keyword])) +
                       ")은 묶음 한 벌의 카드 수를 몰라 블록 끝까지 베끼는데, 같은 블록 " + std::to_string(l + 1) + " 째 줄에 *PART 가 가리키는 MID " +
                       std::to_string(v) + " 가 쌓여 있다 — IGA 인클루드에 그 재질까지 실려 번호가 겹친다. 그 재질을 제 키워드로 떼어 다시 돌리라";
        }
        return "";
    }
    return "";
}

int ModelAssembler::partMidAnywhere(int pid) const {
    const auto it = baseMesh_.parts.find(pid);
    if (it != baseMesh_.parts.end() && it->second.materialId > 0) return it->second.materialId;
    // `*PART` · `*PART_TITLE` 카드 — 블록 폭으로(제목 줄은 PID · SECID 가 양수가 아니라 걸리지 않는다)
    auto scan = [pid](const std::vector<std::string>& L) {
        const int deckFw = deckFieldWidth(L);
        int fw = 10;
        bool inPart = false;
        for (const auto& l : L) {
            if (deckscan::isKeywordLine(l)) {
                const std::string kw = deckscan::kwBare(deckscan::keywordToken(l));
                inPart = (kw == "*PART" || kw == "*PART_TITLE");
                fw = keywordFieldWidth(l, deckFw) >= 20 ? 20 : 10;
                continue;
            }
            if (!inPart || !deckscan::isDataLine(l)) continue;
            const auto f = deckscan::cardFields(l, fw);
            if (deckscan::fieldInt(f, 0) == pid && deckscan::fieldInt(f, 1) > 0) return deckscan::fieldInt(f, 2);
        }
        return 0;
    };
    int m = scan(rawLines_);
    for (size_t k = 0; m <= 0 && k < incl_.files.size(); ++k) m = scan(incl_.files[k].lines);
    if (m <= 0) {
        std::vector<std::string> pending;
        for (const auto& blk : addedKeywordBlocks_) {
            std::istringstream in(blk);
            for (std::string l; std::getline(in, l);) pending.push_back(l);
        }
        m = scan(pending);
    }
    return m > 0 ? m : 0;
}

bool ModelAssembler::applyBattery(const BatteryOperation& op, const std::string& configDir,
                                  const std::string& outputPrefix) {
    if (op.configFile.empty()) {
        errorMessage_ = "[battery] config file path is required";
        return false;
    }

    // Resolve config path relative to assembly config directory
    // (only prepend if not already absolute)
    std::string cfgPath = op.configFile;
    bool isAbsolute = (!cfgPath.empty() && (cfgPath[0] == '/' || cfgPath[0] == '\\')) ||
                      (cfgPath.size() >= 2 && cfgPath[1] == ':');
    if (!isAbsolute && !configDir.empty()) {
        cfgPath = configDir + "/" + cfgPath;
    }

    // Parse battery config
    BatteryConfig cfg;
    try {
        cfg = parseBatteryConfig(cfgPath);
    } catch (const std::exception& e) {
        errorMessage_ = std::string("[battery] Failed to parse config: ") + e.what();
        return false;
    }
    for (const auto& w : cfg.warnings) infoMessages.push_back("[WARN] " + w);   // D12 — 모르는 키(rc 그대로)

    // Output prefix override — 어느 쪽이든 그 값을 적은 YAML 의 폴더 기준(ma_batteryOutput · 2026-11-07)
    const std::string writtenOut = op.output.empty() ? cfg.output : op.output;   // YAML 에 적힌 그대로 — *INCLUDE 이름을 정할 때
    cfg.output = ma_batteryOutput(op.output, cfg.output, configDir, cfgPath);
    noteInput(cfgPath, "battery config");   // 쓰기 관문이 산출과 견준다(2026-11-07)
    const std::string deckPath = batteryKFilePath(cfg);
    if (op.nodeIdOffset < 0 || op.elemIdOffset < 0) {
        errorMessage_ = "[battery] node_id_offset · elem_id_offset 은 0(저절로 — 겹칠 때만 옮긴다) 또는 양수다";
        return false;
    }
    // battery 덱은 주 덱 폭으로 쓴다(2026-11-22 · 사용자 결정 「battery 덱을 주 덱 폭으로 쓴다」) — 예전엔 표준 폭으로 지어 use_include: true
    // 면 맨 `*KEYWORD` 인클루드로 붙이고(LS-DYNA 는 주 덱 폭으로 읽을 수 있다), false 면 주 덱이 I10 · LONG 일 때 거절했다. 이제 번호를 옮긴
    // 뒤 `toDeckWidth` 로 옮긴다(인클루드 · 펼침 모두).
    // ★배터리 덱은 루프 안에서 덱보다 먼저 쓴다 — 여기서 읽은 파일과 견준다(2026-11-07 · 쓰기 관문). 펼치면 쓰는 파일이 없다
    if (op.useInclude) {
        std::string why;
        if (output_guard::findClash({deckPath}, guardInputs_, why)) {
            errorMessage_ = "[battery] " + why + " — 출력 파일을 쓰지 않았습니다";
            return false;
        }
    }

    // Generate the battery K-file — 글자만 짓는다(번호를 옮긴 뒤 쓴다 · 2026-11-08)
    ConsoleOutput console;
    std::string deckText;
    if (!buildBatteryKFileText(cfg, console, op.useInclude ? deckPath : std::string("(주 덱에 펼친다 — use_include: false)"),
                               deckText)) {
        errorMessage_ = "[battery] Failed to generate K-file";
        return false;
    }

    // ★battery 덱의 번호가 기존 모델과 겹치는 족만 옮긴다(2026-11-08) — 예전엔 battery 덱의 번호(절점 · 요소 1 ~ · 고정 PID · SECID ·
    //   MID · 세트 · 곡선 · 접촉)를 그대로 끌어와 기존 모델과 겹쳤다(상자 198 절점이 모두 겹쳐 rc 0 · 사용자 결정 「고친다」). 그 뒤
    //   족마다 기존 최대값만큼 **늘** 옮기던 것은 범위가 겹치지 않아도 8칸 상한을 넘겼다(6차 검토 G3 — 절점 90000001~ · 요소
    //   99990001 인 덱이 rc 1 · 운영은 rc 0 에 겹침 없음). 이제 이 실행의 모델이 이미 쓰는 번호(`batteryTakenSpans` — 주 덱 · 인클루드 ·
    //   덧붙인 덱 · 넣을 블록 · 메모리 · 로드 뒤 커서로 낸 번호 · 앞 battery)와 **실제로** 겹칠 때만 옮긴다 — 겹치면 기존 최대값 위로,
    //   그게 칸 상한을 넘으면 battery 범위가 통째로 들어가는 빈자리로(`bat::placeBatteryIds`). node_id_offset · elem_id_offset 을
    //   주면 그 값이다 — 옮긴 번호가 기존 번호와 하나라도 같거나 상한을 넘을 때만 쓰기 전에 멈춘다(예전엔 기존 최대값 아래로 걸치면).
    bat::ShiftResult sr;
    std::string err;
    if (!bat::scanBatteryIds(deckText, sr, err)) {   // 번호만 — 옮긴 사본을 짓지 않는다
        errorMessage_ = "[battery] " + err;
        return false;
    }
    const auto taken = batteryTakenSpans();
    bat::IdShift by{};
    std::vector<std::vector<long long>> mine(bat::FAM_COUNT);   // battery 의 족마다 번호(정렬 · 중복 없음)
    for (int fam = 0; fam < bat::FAM_COUNT; ++fam) {
        auto& b = mine[static_cast<size_t>(fam)];
        b = std::move(sr.ids[static_cast<size_t>(fam)]);
        std::sort(b.begin(), b.end());
        b.erase(std::unique(b.begin(), b.end()), b.end());
        const long long given = fam == bat::FAM_NODE ? op.nodeIdOffset : fam == bat::FAM_ELEM ? op.elemIdOffset : 0;
        std::string why;
        if (!bat::placeBatteryIds(fam, b, taken[static_cast<size_t>(fam)], given,
                                  fam == bat::FAM_NODE ? "node_id_offset" : "elem_id_offset", by[static_cast<size_t>(fam)], why)) {
            errorMessage_ = "[battery] " + why + ". 아무 파일도 쓰지 않았다";
            return false;
        }
    }
    if (sr.includesDynain && (by[bat::FAM_NODE] != 0 || by[bat::FAM_ELEM] != 0)) {
        errorMessage_ = "[battery] battery 덱이 *INCLUDE_DYNAIN(" + cfg.dynainFile + ")을 끌어온다 — 번호를 옮기면(절점 +" +
                        std::to_string(by[bat::FAM_NODE]) + " · 요소 +" + std::to_string(by[bat::FAM_ELEM]) +
                        ") 다른 실행이 쓴 그 dynain 의 번호와 어긋난다. assemble 의 battery 에서는 use_dynain 을 끄라. 아무 파일도 쓰지 않았다";
        return false;
    }
    std::string shifted;
    bat::ShiftResult srAfter;
    if (!bat::shiftBatteryIds(deckText, by, shifted, srAfter, err)) {
        errorMessage_ = "[battery] " + err + " — 아무 파일도 쓰지 않았다";
        return false;
    }
    std::string().swap(deckText);   // 옮기기 전 글자는 더 쓰지 않는다 — 바로 놓는다
    std::string wide;   // 주 덱 폭(I10 · LONG)으로 옮긴 battery 덱 — 표준이면 shifted 그대로
    {
        std::string why;
        if (!toDeckWidth(shifted, deckFieldWidth(rawLines_), wide, why)) {
            errorMessage_ = "[battery] battery 덱을 주 덱 칸 폭으로 옮기지 못했다(" + why + ") — 아무 파일도 쓰지 않았다";
            return false;
        }
    }

    std::string kPath;
    if (op.useInclude) {
        if (!guardDynainBeforeMidRun("[battery]")) return false;   // 앞 처리가 응력을 냈으면 그 dynain 을 먼저(R2)
        noteMidRunTarget(deckPath);   // 쓰기 직전 — 실행 전부터 있던 덱이면 --strict-no-write 가 지우지 않는다(D18)
        if (!writeBatteryKFileText(deckPath, wide, console)) {
            errorMessage_ = "[battery] Cannot write output: " + deckPath;
            return false;
        }
        midRunWritten_.push_back(deckPath);
        // ★주 덱의 *INCLUDE 는 주 덱 폴더 기준 이름이다(ma_includeName · 2026-11-07) — 예전엔 작업 폴더 기준 경로를 그대로 적어
        //   주 덱이 다른 폴더에 있으면 솔버가 찾지 못했다
        kPath = ma_includeName(deckPath, deckscan::dirOf(outputPrefix + ".k"), writtenOut);

        // *INCLUDE 는 주 덱의 **첫** *END 앞에(없으면 끝에) — 예전엔 마지막 *END 앞이라 *END 가 둘인 덱에서 LS-DYNA 가 그 인클루드를
        // 읽지 않았다(첫 *END 에서 멈춘다 · 셋째 묶음)
        deckscan::insertBeforeFirstEnd(rawLines_, {"*INCLUDE\n" + kPath});
        addedDecks_.push_back(ma_definitionHeaders(shifted));   // 뒤 op 의 번호 발급(inclMax)이 이 덱의 번호를 센다 — 머리만
    } else {
        // ★use_include: false — battery 덱의 카드를 주 덱의 첫 *END 앞에 펼친다(2026-11-08 · 카탈로그가 적은 그대로). 앞 머리
        //   ($ 주석 · *KEYWORD)와 *END 는 뺀다 — 주 덱의 것을 쓴다. battery 덱 파일은 쓰지 않는다
        std::string body;
        bool inBody = false;
        std::istringstream in(wide);
        for (std::string l; std::getline(in, l);) {
            const std::string kw = l.empty() || l[0] != '*' ? std::string() : deckscan::kwBare(deckscan::keywordToken(l));
            if (kw == "*KEYWORD") { inBody = true; continue; }
            if (kw == "*END") break;
            if (inBody) body += l + "\n";
        }
        deckscan::insertBeforeFirstEnd(rawLines_, {body}, false);   // 이미 주 덱 폭이다(`toDeckWidth`) — 다시 넓히지 않는다
    }
    // 뒤 battery 의 겹침 판정이 이 덱의 번호(옮긴 뒤)를 센다 — 머리만 둔 `addedDecks_` 에 절점 · 요소가 없다
    batteryIds_.resize(bat::FAM_COUNT);
    for (int fam = 0; fam < bat::FAM_COUNT; ++fam) {
        std::vector<long long> moved = std::move(mine[static_cast<size_t>(fam)]);
        for (auto& v : moved) v += by[static_cast<size_t>(fam)];
        batteryIds_[static_cast<size_t>(fam)] = bat::spansOf(std::move(moved), std::move(batteryIds_[static_cast<size_t>(fam)]));
    }
    // 뒤 op 이 새 번호를 낼 커서 — battery 의 옮긴 최대값 위로(그러지 않으면 뒤 op 의 새 절점 · 파트 · 세트가 battery 와 겹친다)
    {
        auto top = [&](int fam) {
            const bat::IdRange& r = sr.defined[static_cast<size_t>(fam)];
            return r.hi > 0 ? static_cast<int>(r.hi + by[static_cast<size_t>(fam)]) : 0;
        };
        maxNodeId_ = std::max(maxNodeId_, top(bat::FAM_NODE));
        maxElementId_ = std::max(maxElementId_, top(bat::FAM_ELEM));
        maxPartId_ = std::max(maxPartId_, top(bat::FAM_PART));
        maxSectionId_ = std::max(maxSectionId_, top(bat::FAM_SECTION));
        maxMaterialId_ = std::max(maxMaterialId_, top(bat::FAM_MAT));
        maxSetId_ = std::max(maxSetId_, top(bat::FAM_SET));
    }
    {
        std::string moved;
        for (int fam = 0; fam < bat::FAM_COUNT; ++fam)
            if (by[static_cast<size_t>(fam)] != 0)
                moved += std::string(moved.empty() ? "" : " · ") + bat::idFamName(fam) + " +" + std::to_string(by[static_cast<size_t>(fam)]);
        infoMessages.push_back(moved.empty() ? std::string("[battery] 번호를 옮기지 않았다 — battery 번호가 기존 모델의 번호와 겹치지 않는다")
                                             : "[battery] 기존 모델과 겹치는 족의 번호를 옮겼다 — " + moved);
    }

    char buf[256];
    if (op.useInclude) snprintf(buf, sizeof(buf), "[battery] Included: %s", kPath.c_str());
    else snprintf(buf, sizeof(buf), "[battery] 주 덱의 첫 *END 앞에 펼쳤다(use_include: false) — battery 덱 파일은 쓰지 않았다");
    infoMessages.push_back(buf);
    // ★use_dynain: true 인데 dynain_file 이 비면 battery 덱에 *INCLUDE_DYNAIN 이 빠진다 — 알린다(2026-11-08 · 예전엔 말없이)
    const std::string dynWarn = batteryDynainSkipWarning(cfg);
    if (!dynWarn.empty()) infoMessages.push_back("[WARN] " + dynWarn);
    return true;
}

// ========== SPLIT: Subdivide extruded HEX8/PENTA6 along extrude direction ==========

bool ModelAssembler::applySplit(const SplitOperation& op) {
    // 대상이 인클루드 안에만 있으면 멈춘다 — 주 덱만 고쳐 아무것도 안 바뀐 덱을 내지 않는다(`targetsReachable` · 2026-10-17)
    if (!targetsReachable(op.targetPid > 0 ? std::vector<int>{op.targetPid} : op.targetPids, "split")) return false;
    // 변형 요소 — `_ORTHO` · 변환 옵션은 자식이 부모의 키워드 · 덧카드를 받는다(2026-12-04 · 변형 요소 물려주기 규칙)
    if (variantInheritRefused(op.targetPid > 0 ? std::vector<int>{op.targetPid} : op.targetPids, "split", InheritOp::Split)) return false;
    int N = op.divisions;
    if (N < 2) {
        errorMessage_ = "split: divisions must be >= 2";
        return false;
    }

    // ── 1. Collect target elements ──────────────────────────
    struct ElemInfo {
        int eid, pid;
        std::array<int, 8> nids;
        ElementType etype;
        bool inBase;   // true=baseMesh_, false=addedElements_
        int addedIdx;  // index in addedElements_ if !inBase
    };
    std::vector<ElemInfo> targets;

    // Build PID filter set
    std::set<int> splitPidFilter;
    if (!op.targetPids.empty()) {
        for (int p : op.targetPids) splitPidFilter.insert(p);
    } else if (op.targetPid > 0) {
        splitPidFilter.insert(op.targetPid);
    }
    auto pidMatch = [&](int pid) {
        return splitPidFilter.empty() || splitPidFilter.count(pid);
    };

    for (const auto& [eid, elem] : baseMesh_.elements) {
        if (removedElementIds_.count(eid)) continue;
        if (elem.type != ElementType::HEX8 && elem.type != ElementType::PENTA6) continue;
        if (!pidMatch(elem.partId)) continue;
        auto nids = elem.nodeIds;
        auto mit = modifiedElementNodes_.find(eid);
        if (mit != modifiedElementNodes_.end()) nids = mit->second;
        targets.push_back({eid, elem.partId, nids, elem.type, true, -1});
    }
    for (int i = 0; i < (int)addedElements_.size(); ++i) {
        const auto& ae = addedElements_[i];
        if (removedElementIds_.count(ae.id)) continue;
        if (ae.type != ElementType::HEX8 && ae.type != ElementType::PENTA6) continue;
        if (ae.isTshell) continue;
        if (!pidMatch(ae.pid)) continue;
        targets.push_back({ae.id, ae.pid, ae.nodeIds, ae.type, false, i});
    }

    if (targets.empty()) {
        infoMessages.push_back("  split: no target HEX8/PENTA6 elements found");
        return true;
    }

    // ── 2. Build node position lookup ───────────────────────
    std::map<int, int> addedNodeIndex;
    for (int i = 0; i < (int)addedNodes_.size(); ++i)
        addedNodeIndex[addedNodes_[i].id] = i;

    auto getPos = [&](int nid, double& x, double& y, double& z) -> bool {
        auto it = addedNodeIndex.find(nid);
        if (it != addedNodeIndex.end()) {
            x = addedNodes_[it->second].x;
            y = addedNodes_[it->second].y;
            z = addedNodes_[it->second].z;
            return true;
        }
        const auto* node = baseMesh_.getNode(nid);
        if (!node) return false;
        x = node->position.x; y = node->position.y; z = node->position.z;
        return true;
    };

    // ── 3. Detect extrude direction ─────────────────────────
    // Face pair indices: {botFace, topFace}
    // i: face 0/1, j: face 2/3, k: face 4/5
    // For each face pair, top face nodes index into the 8-node HEX8:
    //   k-dir: bot={0,1,2,3} top={4,5,6,7}
    //   j-dir: bot={0,1,5,4} top={3,2,6,7}
    //   i-dir: bot={0,3,7,4} top={1,2,6,5}

    struct FacePairDef {
        int botLocal[4];   // bottom face local node indices
        int topLocal[4];   // top face local node indices (matching order)
        char axis;         // 'x', 'y', 'z'
    };
    // Matching order: botLocal[i] connects to topLocal[i] via edge
    FacePairDef facePairs[3] = {
        {{0,3,7,4}, {1,2,6,5}, 'x'},  // i-direction (face 0→1)
        {{0,1,5,4}, {3,2,6,7}, 'y'},  // j-direction (face 2→3)
        {{0,1,2,3}, {4,5,6,7}, 'z'},  // k-direction (face 4→5)
    };

    int fpIdx = -1;  // chosen face pair index

    if (op.direction == "x")      fpIdx = 0;
    else if (op.direction == "y") fpIdx = 1;
    else if (op.direction == "z") fpIdx = 2;
    else {
        // Auto-detect: find direction where face normal is most aligned
        // Use first element to determine
        const auto& nids = targets[0].nids;
        double pos[8][3];
        for (int i = 0; i < 8; ++i)
            if (!getPos(nids[i], pos[i][0], pos[i][1], pos[i][2])) {
                errorMessage_ = "split: cannot read node " + std::to_string(nids[i]);
                return false;
            }

        // For PENTA6, extrude = direction connecting triangular faces
        if (targets[0].etype == ElementType::PENTA6) {
            // Dynamically detect which face pair has triangular faces
            fpIdx = 2;  // default k-direction
            for (int f = 0; f < 3; ++f) {
                std::set<int> botU, topU;
                for (int c = 0; c < 4; ++c) {
                    botU.insert(targets[0].nids[facePairs[f].botLocal[c]]);
                    topU.insert(targets[0].nids[facePairs[f].topLocal[c]]);
                }
                if (botU.size() == 3 && topU.size() == 3) { fpIdx = f; break; }
            }
        } else {
            // HEX8: pick direction with smallest face-area (= extrude cross-section is thin)
            // Actually better: pick direction where the edge connecting bot→top face is longest
            // = the extrude direction typically has the thinnest dimension
            // Wait — user wants to split along extrude direction, so we need to find
            // the direction where elements are stacked (chained through shared faces).
            //
            // Simpler heuristic: compute average edge length for each face-pair direction.
            // Extrude direction = the one where bot→top edges are shortest (thin layers).
            double avgLen[3] = {0, 0, 0};
            for (int fp = 0; fp < 3; ++fp) {
                double sum = 0;
                for (int c = 0; c < 4; ++c) {
                    int b = facePairs[fp].botLocal[c];
                    int t = facePairs[fp].topLocal[c];
                    double dx = pos[t][0] - pos[b][0];
                    double dy = pos[t][1] - pos[b][1];
                    double dz = pos[t][2] - pos[b][2];
                    sum += std::sqrt(dx*dx + dy*dy + dz*dz);
                }
                avgLen[fp] = sum / 4.0;
            }
            // Shortest = extrude direction (layers are thin)
            fpIdx = 0;
            if (avgLen[1] < avgLen[fpIdx]) fpIdx = 1;
            if (avgLen[2] < avgLen[fpIdx]) fpIdx = 2;
        }
        infoMessages.push_back("  split: auto-detected extrude direction = " +
                               std::string(1, facePairs[fpIdx].axis));
    }

    const auto& fp = facePairs[fpIdx];

    // ── 4. Split each element into N sub-elements ───────────
    // For each element:
    //   - bottom face nodes = nids[fp.botLocal[0..3]]
    //   - top face nodes    = nids[fp.topLocal[0..3]]
    //   - create (N-1) intermediate layers by linear interpolation
    //   - create N sub-elements
    //
    // Edge mid-node dedup: key = (min(botNid, topNid), max(botNid, topNid), fraction_index)
    // to share nodes between adjacent elements.

    struct EdgeKey {
        int n0, n1;     // sorted
        int layer;      // 1..N-1
        bool operator<(const EdgeKey& o) const {
            if (n0 != o.n0) return n0 < o.n0;
            if (n1 != o.n1) return n1 < o.n1;
            return layer < o.layer;
        }
    };
    std::map<EdgeKey, int> midNodeMap;

    auto getOrCreateMidNode = [&](int nBot, int nTop, int layer) -> int {
        int lo = std::min(nBot, nTop), hi = std::max(nBot, nTop);
        EdgeKey key{lo, hi, layer};
        auto it = midNodeMap.find(key);
        if (it != midNodeMap.end()) return it->second;

        double bx, by, bz, tx, ty, tz;
        getPos(nBot, bx, by, bz);
        getPos(nTop, tx, ty, tz);

        double t = (double)layer / (double)N;
        double mx = bx + t * (tx - bx);
        double my = by + t * (ty - by);
        double mz = bz + t * (tz - bz);

        int nid = bumpId(maxNodeId_, "절점 번호");
        addedNodes_.push_back({nid, mx, my, mz});
        midNodeMap[key] = nid;
        return nid;
    };

    int splitCount = 0;
    int totalTargets = (int)targets.size();
    int progressInterval = std::max(1, totalTargets / 20);  // update ~20 times

    for (const auto& ei : targets) {
        if (splitCount % progressInterval == 0) {
            std::cout << "\r  [split] " << splitCount << "/" << totalTargets
                      << " elements processed..." << std::flush;
        }
        // PENTA6: split between the two triangular faces (prism axis).
        // Dynamically detect which face pair has degenerate (triangular) faces
        // to handle all degenerate patterns (k-face AND vertical-edge).
        int fpPentaIdx = fpIdx;
        if (ei.etype == ElementType::PENTA6) {
            for (int f = 0; f < 3; ++f) {
                std::set<int> botU, topU;
                for (int c = 0; c < 4; ++c) {
                    botU.insert(ei.nids[facePairs[f].botLocal[c]]);
                    topU.insert(ei.nids[facePairs[f].topLocal[c]]);
                }
                if (botU.size() == 3 && topU.size() == 3) { fpPentaIdx = f; break; }
            }
        }
        const auto& fpElem = (ei.etype == ElementType::PENTA6) ? facePairs[fpPentaIdx] : fp;

        // Get the 4 bot and 4 top node IDs
        int botNids[4], topNids[4];
        for (int c = 0; c < 4; ++c) {
            botNids[c] = ei.nids[fpElem.botLocal[c]];
            topNids[c] = ei.nids[fpElem.topLocal[c]];
        }

        // Build layer node arrays: layer 0 = bot, layer N = top
        // layerNids[layer][corner]
        std::vector<std::array<int,4>> layerNids(N + 1);
        for (int c = 0; c < 4; ++c) {
            layerNids[0][c]  = botNids[c];
            layerNids[N][c]  = topNids[c];
        }
        for (int layer = 1; layer < N; ++layer) {
            for (int c = 0; c < 4; ++c) {
                layerNids[layer][c] = getOrCreateMidNode(botNids[c], topNids[c], layer);
            }
        }

        // Remove original element
        removedElementIds_.insert(ei.eid);

        // Create N sub-elements
        for (int sub = 0; sub < N; ++sub) {
            std::array<int, 8> newNids;
            // Map back: botLocal[] gets layerNids[sub], topLocal[] gets layerNids[sub+1]
            for (int c = 0; c < 4; ++c) {
                newNids[fpElem.botLocal[c]] = layerNids[sub][c];
                newNids[fpElem.topLocal[c]] = layerNids[sub + 1][c];
            }

            int newEid = bumpId(maxElementId_, "요소 번호");
            // 맨 두께 셸(*ELEMENT_TSHELL)의 자식은 두께 셸 — 자식은 부모의 국소 절점 차례를 그대로 받아 두께 방향(N1-N4 → N5-N8)이 같다
            //   (2026-12-04 · 사용자 결정 「열셋 모두 고친다」 6 · 예전엔 *ELEMENT_SOLID 로 써 두께 셸 파트에 솔리드가 섞였다)
            const bool tshellChild = ei.inBase && baseMesh_.thickShellIds.count(ei.eid) > 0;
            addedElements_.push_back({newEid, ei.pid, newNids, ei.etype, tshellChild});
            if (ei.inBase && baseMesh_.variantOf(ei.eid)) addedVariantFrom_[newEid] = ei.eid;   // 부모의 키워드 · 덧카드(2026-12-04)
        }
        ++splitCount;
    }

    // Clear progress line
    std::cout << "\r" << std::string(80, ' ') << "\r" << std::flush;

    char buf[256];
    snprintf(buf, sizeof(buf),
             "  split: %d elements → %d (×%d along %c-axis, %d mid-nodes created)",
             splitCount, splitCount * N, N, fp.axis,
             (int)midNodeMap.size());
    infoMessages.push_back(buf);
    return true;
}

// ─────────────────────────────────────────────────────────────
// applyMerge — merge stacked layers into one homogenized layer
// ─────────────────────────────────────────────────────────────

// Helpers for material property extraction from rawLines_
struct mg_MatInfo { std::string type; double E=0, nu=0, rho=0, cte=0; bool hasCte=false; };

static std::string mg_upper(const std::string& s) {
    std::string r = s;
    for (auto& c : r) c = (char)toupper((unsigned char)c);
    return r;
}
static std::string mg_ws_trim(const std::string& s) {
    size_t a = s.find_first_not_of(" \t\r\n");
    if (a == std::string::npos) return "";
    size_t b = s.find_last_not_of(" \t\r\n");
    return s.substr(a, b - a + 1);
}
static std::vector<std::string> mg_ws_tokenize(const std::string& s) {
    std::vector<std::string> t;
    std::istringstream iss(s);
    std::string tok;
    while (iss >> tok) t.push_back(tok);
    return t;
}
// 10-char fixed-width tokenizer for MAT card data lines
static std::vector<std::string> mg_tok10(const std::string& s) {
    std::vector<std::string> t;
    for (size_t i = 0; i < s.size(); i += 10) {
        size_t len = std::min((size_t)10, s.size() - i);
        std::string f = s.substr(i, len);
        // trim whitespace
        size_t a = f.find_first_not_of(" \t");
        if (a == std::string::npos) { t.push_back(""); continue; }
        size_t b = f.find_last_not_of(" \t");
        t.push_back(f.substr(a, b - a + 1));
    }
    return t;
}
static double mg_d(const std::string& s) { try { return std::stod(s); } catch(...) { return 0; } }

static std::map<int, mg_MatInfo> mg_parseMaterials(const std::vector<std::string>& lines,
                                                   std::vector<std::string>* log = nullptr) {
    std::map<int, mg_MatInfo> mats;
    bool inMat = false;
    std::string matType;
    int matCard = 0, matMid = 0;
    bool titleLine = false;
    double veBulk = 0, veRho = 0;
    std::vector<double> veGi, veBetai;

    auto logMsg = [&](const std::string& msg) { if (log) log->push_back(msg); };

    auto finishVE = [&]() {
        if (matMid > 0) {
            double G_inf = 0;
            for (size_t i = 0; i < veGi.size(); i++)
                if (veBetai[i] == 0.0) G_inf += veGi[i];
            double K = veBulk, E = 0, nu = 0;
            if (K > 0 && G_inf > 0) {
                E = 9.0*K*G_inf / (3.0*K + G_inf);
                nu = (3.0*K - 2.0*G_inf) / (2.0*(3.0*K + G_inf));
            }
            mats[matMid] = {"VE076", E, nu, veRho, 0, false};
            char b[256]; snprintf(b, sizeof(b), "[merge-mat] VE076 MID=%d BULK=%.4g G_inf=%.4g E=%.1f nu=%.4f", matMid, K, G_inf, E, nu);
            logMsg(b);
        }
        veGi.clear(); veBetai.clear(); veBulk = veRho = 0;
    };

    // CTE: second pass
    bool inCTE = false; int cteMid = 0; int cteCard = 0; bool cteTitleLine = false;

    for (auto& line : lines) {
        std::string tr = mg_ws_trim(line);
        if (tr.empty() || tr[0] == '$') continue;
        if (deckscan::isKeywordLine(line)) {
            if (inMat && matType == "VE076") finishVE();
            std::string up = mg_upper(tr);
            inMat = false; inCTE = false;

            if ((up.find("*MAT_ELASTIC") == 0) &&
                up.find("*MAT_ELASTIC_PLASTIC") == std::string::npos &&
                up.find("*MAT_ELASTIC_VISCOPLASTIC") == std::string::npos) {
                inMat = true; matType = "ELASTIC"; matCard = matMid = 0;
                titleLine = (up.find("TITLE") != std::string::npos);
            } else if (up.find("*MAT_PIECEWISE_LINEAR") == 0 || up.find("*MAT_024") == 0) {
                inMat = true; matType = "024"; matCard = matMid = 0;
                titleLine = (up.find("TITLE") != std::string::npos);
            } else if (up.find("*MAT_GENERAL_VISCOELASTIC") == 0 || up.find("*MAT_076") == 0) {
                inMat = true; matType = "VE076"; matCard = matMid = 0;
                titleLine = (up.find("TITLE") != std::string::npos);
            } else if ((up.find("*MAT_VISCOELASTIC") == 0 || up.find("*MAT_006") == 0) &&
                       up.find("*MAT_VISCOELASTIC_THERMAL") == std::string::npos) {
                inMat = true; matType = "VE006"; matCard = matMid = 0;
                titleLine = (up.find("TITLE") != std::string::npos);
            } else if (up.find("*MAT_RIGID") == 0 || up.find("*MAT_020") == 0) {
                inMat = true; matType = "RIGID"; matCard = matMid = 0;
                titleLine = (up.find("TITLE") != std::string::npos);
            } else if (up.find("*MAT_") == 0 && up.find("*MAT_ADD_") != 0 &&
                       !cards::isThermalMaterialKeyword(up)) {   // 열 재질(번호 이름 포함)의 Card 1 은 TMID TRO TGRLC … 다(11-08 #3)
                // Generic fallback: try Card 1 = MID, RO, E, PR
                inMat = true; matType = "GENERIC"; matCard = matMid = 0;
                titleLine = (up.find("TITLE") != std::string::npos);
                logMsg("[merge-mat] GENERIC fallback: " + tr);
            } else if (up.find("*MAT_ADD_THERMAL_EXPANSION") == 0) {
                inCTE = true; cteMid = 0; cteCard = 0;
                cteTitleLine = (up.find("TITLE") != std::string::npos);
            } else if (up.find("*MAT_") == 0) {
                logMsg("[merge-mat] SKIP: " + tr);
            }
            continue;
        }
        if (inMat) {
            if (titleLine) { titleLine = false; continue; }
            matCard++;
            // Use fixed-width 10-char tokenizer (handles fields touching without whitespace)
            auto t = mg_tok10(line);  // use original line, not trimmed
            // Fallback to whitespace if too few tokens (free-format file)
            if (t.size() < 4 || (t.size() >= 1 && t[0].empty())) t = mg_ws_tokenize(tr);
            if ((matType == "ELASTIC" || matType == "024" || matType == "RIGID" || matType == "GENERIC") && matCard == 1 && t.size() >= 4) {
                matMid = (int)mg_d(t[0]);
                double E = mg_d(t[2]), PR = mg_d(t[3]);
                char b[256]; snprintf(b, sizeof(b), "[merge-mat] %s MID=%d RO=%s E=%.1f PR=%.4f toks=%d raw=[%.60s]",
                    matType.c_str(), matMid, t[1].c_str(), E, PR, (int)t.size(), line.c_str());
                logMsg(b);
                if (E > 0) mats[matMid] = {matType, E, PR, mg_d(t[1]), 0, false};
                else logMsg("[merge-mat] WARNING: E<=0 for MID=" + std::to_string(matMid) + ", NOT stored");
                inMat = false;
            } else if (matType == "VE006" && matCard == 1 && t.size() >= 6) {
                // MAT_VISCOELASTIC (006): MID, RO, BULK, G0, GI, BETA
                // G∞ = GI (long-term shear modulus)
                matMid = (int)mg_d(t[0]);
                double rho = mg_d(t[1]), K = mg_d(t[2]), GI = mg_d(t[4]);
                double E = 0, nu = 0;
                if (K > 0 && GI > 0) {
                    E = 9.0*K*GI / (3.0*K + GI);
                    nu = (3.0*K - 2.0*GI) / (2.0*(3.0*K + GI));
                }
                mats[matMid] = {"VE006", E, nu, rho, 0, false};
                { char b[256]; snprintf(b, sizeof(b), "[merge-mat] VE006 MID=%d BULK=%.4g GI=%.4g E=%.1f nu=%.4f", matMid, K, GI, E, nu); logMsg(b); }
                inMat = false;
            } else if (matType == "VE076") {
                if (matCard == 1 && t.size() >= 3) {
                    matMid = (int)mg_d(t[0]); veRho = mg_d(t[1]); veBulk = mg_d(t[2]);
                } else if (matCard >= 3 && t.size() >= 2) {
                    veGi.push_back(mg_d(t[0])); veBetai.push_back(mg_d(t[1]));
                }
            }
            continue;
        }
        if (inCTE) {
            if (cteTitleLine) { cteTitleLine = false; continue; }
            cteCard++;
            auto t = mg_ws_tokenize(tr);
            if (cteCard == 1 && t.size() >= 1) cteMid = (int)mg_d(t[0]);
            else if (cteCard == 2 && t.size() >= 1) {
                if (cteMid > 0 && mats.count(cteMid)) {
                    mats[cteMid].cte = mg_d(t[0]);
                    mats[cteMid].hasCte = true;
                }
                inCTE = false;
            }
            continue;
        }
    }
    if (inMat && matType == "VE076") finishVE();
    return mats;
}

// Face key for column detection — hash for unordered_map
using MgFaceKey = std::array<int, 4>;
static MgFaceKey mg_faceKey(int a, int b, int c, int d) {
    MgFaceKey f = {a,b,c,d};
    std::sort(f.begin(), f.end());
    return f;
}
struct MgFaceKeyHash {
    size_t operator()(const MgFaceKey& k) const {
        size_t h = 0;
        for (int v : k) h ^= std::hash<int>()(v) + 0x9e3779b9 + (h << 6) + (h >> 2);
        return h;
    }
};

bool ModelAssembler::applyMerge(const MergeOperation& op) {
    // 대상이 인클루드 안에만 있으면 멈춘다 — 주 덱만 고쳐 아무것도 안 바뀐 덱을 내지 않는다(`targetsReachable` · 2026-10-17)
    if (!targetsReachable(op.pids, "merge")) return false;
    if (variantTargetsRefused(op.pids, "merge")) return false;   // D17
    infoMessages.clear();

    if (!op.pidRefs.empty()) {
        if (op.pidRefs != "strict" && op.pidRefs != "warn") {
            errorMessage_ = "merge: invalid pid_refs '" + op.pidRefs + "' (must be one of strict, warn)";
            return false;
        }
        pidRefPolicy_ = op.pidRefs;
    }

    if (op.pids.empty()) {
        errorMessage_ = "merge: no PIDs specified";
        return false;
    }

    const char* dirName[] = {"X", "Y", "Z"};
    const char* methName[] = {"Voigt", "Reuss", "VRH"};
    char buf[256];

    snprintf(buf, sizeof(buf), "[merge] direction=%s method=%s pids=%d layers=%d",
             dirName[op.direction], methName[op.method], (int)op.pids.size(), std::max(1, op.layers));
    infoMessages.push_back(buf);

    std::unordered_set<int> pidSet(op.pids.begin(), op.pids.end());

    // Collect elements (from baseMesh_ not yet removed + addedElements_)
    struct EInfo { int eid, pid; int nid[8]; };
    std::vector<EInfo> grpElems;
    grpElems.reserve(baseMesh_.getElementCount() / 2); // rough estimate

    // baseMesh_.elements 는 map<요소 ID, Element> 다 — elements[i] 는 i 번째가 아니라 'ID 가 i' 를
    // 찾는 것이고, 없으면 기본 Element(id 0, partId 1)를 새로 끼워 넣는다. 그래서 merge 는 없는
    // 요소 하나를 그룹에 넣고, 그 유령이 partId 1 이라 원 파트 1 이 '아직 요소가 있다' 로 읽혀
    // 빈 파트 보고에서 빠졌다(요소 ID 가 1 부터가 아니면 진짜 요소를 통째로 놓친다).
    for (const auto& [eid, e] : baseMesh_.getElements()) {
        if (removedElementIds_.count(eid)) continue;
        if (!pidSet.count(e.partId)) continue;
        EInfo ei; ei.eid = e.id; ei.pid = e.partId;
        for (int j = 0; j < 8; j++) ei.nid[j] = e.nodeIds[j];
        grpElems.push_back(ei);
    }
    for (auto& ae : addedElements_) {
        if (!pidSet.count(ae.pid)) continue;
        EInfo ei; ei.eid = ae.id; ei.pid = ae.pid;
        for (int j = 0; j < 8; j++) ei.nid[j] = ae.nodeIds[j];
        grpElems.push_back(ei);
    }

    if (grpElems.empty()) {
        errorMessage_ = "merge: no elements found for specified PIDs";
        return false;
    }

    snprintf(buf, sizeof(buf), "[merge] %d elements in group", (int)grpElems.size());
    infoMessages.push_back(buf);

    // Pre-build addedNodes lookup (avoids O(N) scan per getCoord call)
    std::unordered_map<int, size_t> addedNodeIdx;
    addedNodeIdx.reserve(addedNodes_.size());
    for (size_t i = 0; i < addedNodes_.size(); i++)
        addedNodeIdx[addedNodes_[i].id] = i;

    // Node position lookup — O(1)
    auto getCoord = [&](int nid, int dir) -> double {
        auto nit = modifiedNodePositions_.find(nid);
        if (nit != modifiedNodePositions_.end()) {
            if (dir == 0) return nit->second.x;
            if (dir == 1) return nit->second.y;
            return nit->second.z;
        }
        auto ait = addedNodeIdx.find(nid);
        if (ait != addedNodeIdx.end()) {
            auto& an = addedNodes_[ait->second];
            if (dir == 0) return an.x;
            if (dir == 1) return an.y;
            return an.z;
        }
        auto* n = baseMesh_.getNode(nid);
        if (!n) return 0.0;
        if (dir == 0) return n->position.x;
        if (dir == 1) return n->position.y;
        return n->position.z;
    };

    // Node merge within tolerance (grid-based spatial hash, O(N) average)
    if (op.tolerance > 0.0) {
        // Collect unique node IDs used by group elements
        std::unordered_set<int> usedNids;
        for (auto& e : grpElems)
            for (int j = 0; j < 8; j++) usedNids.insert(e.nid[j]);

        // Build position array
        struct NPos { int id; double x, y, z; };
        std::vector<NPos> npos;
        npos.reserve(usedNids.size());
        for (int nid : usedNids) {
            NPos np;
            np.id = nid;
            np.x = getCoord(nid, 0);
            np.y = getCoord(nid, 1);
            np.z = getCoord(nid, 2);
            npos.push_back(np);
        }

        // Grid-based spatial hash
        double tol = op.tolerance;
        double cellSize = tol * 2.0;  // cell > tolerance → only check 27 neighbors
        double invCell = 1.0 / cellSize;

        // Find bounding box for offset
        double bx = npos[0].x, by = npos[0].y, bz = npos[0].z;
        for (auto& p : npos) {
            if (p.x < bx) bx = p.x;
            if (p.y < by) by = p.y;
            if (p.z < bz) bz = p.z;
        }

        auto cellKey = [&](double x, double y, double z) -> uint64_t {
            int64_t ix = (int64_t)std::floor((x - bx) * invCell);
            int64_t iy = (int64_t)std::floor((y - by) * invCell);
            int64_t iz = (int64_t)std::floor((z - bz) * invCell);
            // Hash combine
            uint64_t h = (uint64_t)ix * 73856093ULL ^ (uint64_t)iy * 19349663ULL ^ (uint64_t)iz * 83492791ULL;
            return h;
        };

        std::unordered_map<uint64_t, std::vector<size_t>> grid;
        grid.reserve(npos.size());
        for (size_t i = 0; i < npos.size(); i++)
            grid[cellKey(npos[i].x, npos[i].y, npos[i].z)].push_back(i);

        // Union-Find
        std::vector<size_t> parent(npos.size());
        for (size_t i = 0; i < npos.size(); i++) parent[i] = i;
        std::function<size_t(size_t)> ufFind = [&](size_t a) -> size_t {
            while (parent[a] != a) { parent[a] = parent[parent[a]]; a = parent[a]; }
            return a;
        };
        auto ufUnion = [&](size_t a, size_t b) {
            a = ufFind(a); b = ufFind(b);
            if (a != b) parent[std::max(a,b)] = std::min(a,b); // keep lower index
        };

        double tol2 = tol * tol;
        for (size_t i = 0; i < npos.size(); i++) {
            auto& p = npos[i];
            int64_t cx = (int64_t)std::floor((p.x - bx) * invCell);
            int64_t cy = (int64_t)std::floor((p.y - by) * invCell);
            int64_t cz = (int64_t)std::floor((p.z - bz) * invCell);
            // Check 27 neighbor cells
            for (int64_t dx = -1; dx <= 1; dx++)
            for (int64_t dy = -1; dy <= 1; dy++)
            for (int64_t dz = -1; dz <= 1; dz++) {
                uint64_t nk = (uint64_t)(cx+dx) * 73856093ULL ^ (uint64_t)(cy+dy) * 19349663ULL ^ (uint64_t)(cz+dz) * 83492791ULL;
                auto git = grid.find(nk);
                if (git == grid.end()) continue;
                for (size_t j : git->second) {
                    if (j >= i) continue; // only check earlier entries
                    double ddx = p.x - npos[j].x;
                    double ddy = p.y - npos[j].y;
                    double ddz = p.z - npos[j].z;
                    if (ddx*ddx + ddy*ddy + ddz*ddz <= tol2) {
                        ufUnion(i, j);
                    }
                }
            }
        }

        // Build remap: nodeId → canonical nodeId (lowest in group)
        std::unordered_map<int, int> nodeRemap;
        int mergedCount = 0;
        for (size_t i = 0; i < npos.size(); i++) {
            size_t root = ufFind(i);
            if (root != i) {
                nodeRemap[npos[i].id] = npos[root].id;
                mergedCount++;
            }
        }

        if (mergedCount > 0) {
            // Apply remap to element connectivity
            for (auto& e : grpElems) {
                for (int j = 0; j < 8; j++) {
                    auto rit = nodeRemap.find(e.nid[j]);
                    if (rit != nodeRemap.end()) e.nid[j] = rit->second;
                }
            }
            snprintf(buf, sizeof(buf), "[merge] node merge: %d nodes merged (tol=%.6g)",
                     mergedCount, tol);
            infoMessages.push_back(buf);
        } else {
            snprintf(buf, sizeof(buf), "[merge] node merge: no coincident nodes found (tol=%.6g)", tol);
            infoMessages.push_back(buf);
        }
    }

    // Build face connectivity for column detection
    std::unordered_map<MgFaceKey, int, MgFaceKeyHash> highFaceOf, lowFaceOf;
    highFaceOf.reserve(grpElems.size());
    lowFaceOf.reserve(grpElems.size());
    // HEX8 has 3 opposite face pairs; pick the one most aligned with stacking direction
    // Pair indices into nid[8]: face0[4] vs face1[4], where face0[i]↔face1[i] are connected edges
    static const int facePairs[3][2][4] = {
        {{0,1,2,3}, {4,5,6,7}},   // pair A: nid[0..3] vs nid[4..7]
        {{0,1,5,4}, {3,2,6,7}},   // pair B: edges 0-3,1-2,5-6,4-7
        {{0,3,7,4}, {1,2,6,5}}    // pair C: edges 0-1,3-2,7-6,4-5
    };
    auto getStackFaces = [&](const EInfo& e, int lo[4], int hi[4]) {
        int bestPair = 0;
        double maxDiff = 0;
        for (int p = 0; p < 3; p++) {
            double avgA = 0, avgB = 0;
            for (int k = 0; k < 4; k++) {
                avgA += getCoord(e.nid[facePairs[p][0][k]], op.direction);
                avgB += getCoord(e.nid[facePairs[p][1][k]], op.direction);
            }
            double diff = std::abs(avgB - avgA);
            if (diff > maxDiff) { maxDiff = diff; bestPair = p; }
        }
        double avgA = 0, avgB = 0;
        for (int k = 0; k < 4; k++) {
            avgA += getCoord(e.nid[facePairs[bestPair][0][k]], op.direction);
            avgB += getCoord(e.nid[facePairs[bestPair][1][k]], op.direction);
        }
        if (avgA <= avgB) {
            for (int i = 0; i < 4; i++) { lo[i] = e.nid[facePairs[bestPair][0][i]]; hi[i] = e.nid[facePairs[bestPair][1][i]]; }
        } else {
            for (int i = 0; i < 4; i++) { lo[i] = e.nid[facePairs[bestPair][1][i]]; hi[i] = e.nid[facePairs[bestPair][0][i]]; }
        }
    };

    for (auto& e : grpElems) {
        int lo[4], hi[4];
        getStackFaces(e, lo, hi);
        highFaceOf[mg_faceKey(hi[0],hi[1],hi[2],hi[3])] = e.eid;
        lowFaceOf[mg_faceKey(lo[0],lo[1],lo[2],lo[3])] = e.eid;
    }

    // Build element lookup
    std::unordered_map<int, const EInfo*> elemById;
    std::unordered_set<int> elemIdSet;
    elemById.reserve(grpElems.size());
    elemIdSet.reserve(grpElems.size());
    for (auto& e : grpElems) { elemById[e.eid] = &e; elemIdSet.insert(e.eid); }

    // Build columns
    std::unordered_set<int> visited;
    visited.reserve(grpElems.size());
    std::vector<std::vector<int>> columns;

    for (auto& e : grpElems) {
        if (visited.count(e.eid)) continue;
        int lo[4], hi[4];
        getStackFaces(e, lo, hi);
        MgFaceKey loKey = mg_faceKey(lo[0],lo[1],lo[2],lo[3]);
        auto hIt = highFaceOf.find(loKey);
        if (hIt != highFaceOf.end() && elemIdSet.count(hIt->second)) continue;

        std::vector<int> col;
        int cur = e.eid;
        while (cur > 0 && !visited.count(cur)) {
            visited.insert(cur);
            col.push_back(cur);
            auto cIt = elemById.find(cur);
            if (cIt == elemById.end()) break;
            int clo[4], chi[4];
            getStackFaces(*cIt->second, clo, chi);
            MgFaceKey chiKey = mg_faceKey(chi[0],chi[1],chi[2],chi[3]);
            auto lIt = lowFaceOf.find(chiKey);
            if (lIt != lowFaceOf.end() && elemIdSet.count(lIt->second) && !visited.count(lIt->second))
                cur = lIt->second;
            else
                cur = 0;
        }
        if (!col.empty()) columns.push_back(col);
    }

    snprintf(buf, sizeof(buf), "[merge] %d columns detected", (int)columns.size());
    infoMessages.push_back(buf);

    // Material property extraction
    std::vector<std::string> matLog;
    auto matDB = mg_parseMaterials(rawLines_, &matLog);
    for (auto& ml : matLog) infoMessages.push_back(ml);
    // Also scan addedKeywordBlocks_ (each entry is a multi-line string → split into lines)
    {
        std::vector<std::string> kbLines;
        for (auto& block : addedKeywordBlocks_) {
            std::istringstream iss(block);
            std::string ln;
            while (std::getline(iss, ln)) kbLines.push_back(ln);
        }
        if (!kbLines.empty()) {
            infoMessages.push_back("[merge] scanning addedKeywordBlocks (" + std::to_string(kbLines.size()) + " lines)");
            std::vector<std::string> matLog2;
            auto matDB2 = mg_parseMaterials(kbLines, &matLog2);
            for (auto& ml : matLog2) infoMessages.push_back(ml);
            for (auto& [k,v] : matDB2) matDB[k] = v;
        }
    }

    // Pre-build PID→MID cache (avoids repeated rawLines_ scan per element)
    std::unordered_map<int, int> pidMidCache;
    for (auto& [mid, _] : matDB) (void)mid; // just ensure matDB populated
    for (int pid : op.pids) pidMidCache[pid] = findPartMid(pid);

    // Volume fractions
    std::unordered_map<int, int> midCount;
    int total = 0;
    for (auto& col : columns) {
        for (int eid : col) {
            auto it = elemById.find(eid);
            if (it == elemById.end()) continue;
            auto pc = pidMidCache.find(it->second->pid);
            int mid = (pc != pidMidCache.end()) ? pc->second : findPartMid(it->second->pid);
            midCount[mid]++;
            total++;
        }
    }

    // Homogenize
    double E_voigt = 0, inv_E_reuss = 0, nu_mix = 0, rho_mix = 0, cte_mix = 0;
    bool anyCte = false;
    for (auto& [mid, cnt] : midCount) {
        double vf = (double)cnt / total;
        auto mIt = matDB.find(mid);
        if (mIt == matDB.end() || mIt->second.E <= 0) {
            snprintf(buf, sizeof(buf), "[merge] WARNING: MID %d not found or E=0, skipping", mid);
            infoMessages.push_back(buf);
            continue;
        }
        auto& m = mIt->second;
        E_voigt += vf * m.E;
        inv_E_reuss += vf / m.E;
        nu_mix += vf * m.nu;
        rho_mix += vf * m.rho;
        if (m.hasCte) { cte_mix += vf * m.cte; anyCte = true; }

        snprintf(buf, sizeof(buf), "[merge] MID %d (%s): E=%.1f nu=%.4f rho=%.3E vf=%.3f",
                 mid, m.type.c_str(), m.E, m.nu, m.rho, vf);
        infoMessages.push_back(buf);
    }

    double E_reuss = (inv_E_reuss > 0) ? (1.0/inv_E_reuss) : 0;
    double E_hom;
    if (op.method == 0) E_hom = E_voigt;
    else if (op.method == 1) E_hom = E_reuss;
    else E_hom = 0.5 * (E_voigt + E_reuss);

    // Assign IDs
    int newPid = (op.newPid > 0) ? op.newPid : (bumpId(maxPartId_, "파트 번호"));
    int newMid = (op.newMid > 0) ? op.newMid : (bumpId(maxMaterialId_, "재질 번호"));
    int newSec = bumpId(maxSectionId_, "섹션 번호");

    // Create merged elements — split each column into op.layers groups
    int nLayers = std::max(1, op.layers);
    std::set<int> mergeDeadElems;
    for (auto& col : columns) {
        if (col.empty()) continue;
        for (int eid : col) { removedElementIds_.insert(eid); mergeDeadElems.insert(eid); }

        int colSize = (int)col.size();
        int actualLayers = std::min(nLayers, colSize);

        for (int L = 0; L < actualLayers; L++) {
            // Distribute elements: group L gets indices [start, end)
            int start = (int)((long long)L * colSize / actualLayers);
            int end   = (int)((long long)(L+1) * colSize / actualLayers);
            if (start >= end) continue;

            auto botIt = elemById.find(col[start]);
            auto topIt = elemById.find(col[end - 1]);
            if (botIt == elemById.end() || topIt == elemById.end()) continue;

            int blo[4], bhi[4], tlo[4], thi[4];
            getStackFaces(*botIt->second, blo, bhi);
            getStackFaces(*topIt->second, tlo, thi);

            // Build robust HEX8: sort bottom face CCW, match top 1:1
            int dim1 = (op.direction + 1) % 3;
            int dim2 = (op.direction + 2) % 3;

            // Sort bottom face nodes CCW by angle from centroid
            double cx = 0, cy = 0;
            for (int i = 0; i < 4; i++) {
                cx += getCoord(blo[i], dim1);
                cy += getCoord(blo[i], dim2);
            }
            cx /= 4; cy /= 4;
            struct AngleIdx { double angle; int idx; };
            AngleIdx ai[4];
            for (int i = 0; i < 4; i++) {
                ai[i].angle = std::atan2(getCoord(blo[i], dim2) - cy, getCoord(blo[i], dim1) - cx);
                ai[i].idx = i;
            }
            std::sort(ai, ai + 4, [](const AngleIdx& a, const AngleIdx& b) { return a.angle < b.angle; });
            int sortedBot[4];
            for (int i = 0; i < 4; i++) sortedBot[i] = blo[ai[i].idx];

            // Verify CCW: (n1-n0)×(n3-n0) should point in stacking direction
            double v1x = getCoord(sortedBot[1], dim1) - getCoord(sortedBot[0], dim1);
            double v1y = getCoord(sortedBot[1], dim2) - getCoord(sortedBot[0], dim2);
            double v3x = getCoord(sortedBot[3], dim1) - getCoord(sortedBot[0], dim1);
            double v3y = getCoord(sortedBot[3], dim2) - getCoord(sortedBot[0], dim2);
            double cross = v1x * v3y - v1y * v3x;
            if (cross < 0) std::swap(sortedBot[1], sortedBot[3]);

            // Spatially match top face nodes to sorted bottom
            int matched[4];
            bool used[4] = {false,false,false,false};
            for (int i = 0; i < 4; i++) {
                double b1 = getCoord(sortedBot[i], dim1);
                double b2 = getCoord(sortedBot[i], dim2);
                double bestDist = 1e30;
                int bestJ = 0;
                for (int j = 0; j < 4; j++) {
                    if (used[j]) continue;
                    double d1 = getCoord(thi[j], dim1) - b1;
                    double d2 = getCoord(thi[j], dim2) - b2;
                    double dist = d1*d1 + d2*d2;
                    if (dist < bestDist) { bestDist = dist; bestJ = j; }
                }
                matched[i] = thi[bestJ];
                used[bestJ] = true;
            }

            AddedElement ne;
            ne.id = bumpId(maxElementId_, "요소 번호");
            ne.pid = newPid;
            ne.type = ElementType::HEX8;
            for (int i=0;i<4;i++) ne.nodeIds[i] = sortedBot[i];
            for (int i=0;i<4;i++) ne.nodeIds[i+4] = matched[i];
            addedElements_.push_back(ne);
        }
    }

    // Add keyword blocks (MAT + SECTION + PART)
    std::string name = op.name.empty() ? ("Merged_PID" + std::to_string(newPid)) : op.name;
    std::ostringstream kb;
    kb << "$\n$ === Merged: " << name << " ===\n$\n";
    kb << "*MAT_ELASTIC_TITLE\n" << name << "\n";
    char mbuf[128];
    snprintf(mbuf, sizeof(mbuf), "%10d%10.3E%10.1f%10.4f       0.0       0.0       0.0",
             newMid, rho_mix, E_hom, nu_mix);
    kb << "$#     mid        ro         e        pr        da        db  not used\n";
    kb << mbuf << "\n";
    if (anyCte) {
        kb << "*MAT_ADD_THERMAL_EXPANSION_TITLE\n" << name << "_CTE\n";
        snprintf(mbuf, sizeof(mbuf), "%10d%10d%10.3E", newMid, 0, 1.0);
        kb << "$#     pid      lcid      mult\n" << mbuf << "\n";
        snprintf(mbuf, sizeof(mbuf), "%10.3E", cte_mix);
        kb << "$#                                   alpha\n" << mbuf << "\n";
    }
    kb << "*SECTION_SOLID\n";
    snprintf(mbuf, sizeof(mbuf), "%10d%10d", newSec, 1);
    kb << "$#   secid    elform\n" << mbuf << "\n";
    kb << "*PART\n" << name << "\n";
    snprintf(mbuf, sizeof(mbuf), "%10d%10d%10d", newPid, newSec, newMid);
    kb << mbuf << "\n";

    addedKeywordBlocks_.push_back(kb.str());

    // Remove orphan nodes: collect nodes still used, mark the rest for removal
    std::set<int> mergeDeadNodes;
    {
        std::unordered_set<int> usedNodes;
        // Nodes from non-removed baseMesh elements (solid + shell are both in elements)
        for (auto& [eid, elem] : baseMesh_.getElements()) {
            if (removedElementIds_.count(eid)) continue;
            for (int j = 0; j < 8; j++) if (elem.nodeIds[j] > 0) usedNodes.insert(elem.nodeIds[j]);
        }
        // Nodes from addedElements_ and addedShellElements_
        for (auto& ae : addedElements_)
            for (int j = 0; j < 8; j++) if (ae.nodeIds[j] > 0) usedNodes.insert(ae.nodeIds[j]);
        for (auto& se : addedShellElements_)
            for (int j = 0; j < 4; j++) if (se.nodeIds[j] > 0) usedNodes.insert(se.nodeIds[j]);

        int orphanCount = 0;
        for (auto& e : grpElems) {
            for (int j = 0; j < 8; j++) {
                if (e.nid[j] > 0 && !usedNodes.count(e.nid[j])) {
                    removedNodeIds_.insert(e.nid[j]);
                    mergeDeadNodes.insert(e.nid[j]);
                    orphanCount++;
                }
            }
        }
        if (orphanCount > 0) {
            snprintf(buf, sizeof(buf), "[merge] %d orphan nodes removed", orphanCount);
            infoMessages.push_back(buf);
        }
    }

    snprintf(buf, sizeof(buf), "[merge] %d elems → %d merged (PID=%d MID=%d E=%.1f nu=%.4f rho=%.3E)",
             (int)grpElems.size(), (int)columns.size(), newPid, newMid, E_hom, nu_mix, rho_mix);
    infoMessages.push_back(buf);
    if (anyCte) {
        snprintf(buf, sizeof(buf), "[merge] CTE=%.4E", cte_mix);
        infoMessages.push_back(buf);
    }

    // merge 도 restack 과 같은 자리에 빈 파트를 남긴다 — 원 파트들의 요소를 모두 새 PID 로 옮기면서
    // 원 *PART 카드와 그것을 가리키던 카드는 바이트 그대로 둔다. 세 축을 모두 훑어 보고한다.
    {
        std::set<int> deadPids;
        for (int pid : op.pids) {
            bool anyLeft = false;
            for (const auto& [eid, elem] : baseMesh_.getElements()) {
                if (elem.partId == pid && removedElementIds_.count(eid) == 0) { anyLeft = true; break; }
            }
            if (!anyLeft) deadPids.insert(pid);
        }
        PidRefMigrateCtx mctx;
        mctx.isMerge = true;
        mctx.newPids.push_back(newPid);
        std::set<size_t> migrated;
        std::vector<PidRefFinding> movedFindings;
        migrateDeadReferences(deadPids, mctx, migrated, movedFindings);
        scanDeadReferences("merge", deadPids, mergeDeadElems, mergeDeadNodes, {newPid},
                           migrated, std::move(movedFindings));
        applyPidRefRewrites();
    }

    return true;
}

// ─────────────────────────────────────────────────────────────
// applyStrip — remove keyword blocks from rawLines_
// ─────────────────────────────────────────────────────────────

bool ModelAssembler::applyStrip(const StripOperation& op) {
    // strip 은 남길 키워드만 남긴다 — 인클루드 안의 카드는 주 덱의 *INCLUDE 줄과 함께 사라진다(2026-10-17 실측: 산출에
    //   메시가 없다). 인클루드가 있으면 펼치지 않는 한 멈춘다.
    if (!flattenIncludes_) {
        for (const auto& f : incl_.files)
            for (const auto& l : f.lines) {
                if (deckscan::isDataLine(l)) continue;
                const std::string kw = deckscan::kwBare(deckscan::keywordToken(l));
                for (const auto& want : op.keywords) {
                    std::string up = want;
                    for (auto& c : up) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
                    if (!up.empty() && up[0] != '*') up = "*" + up;
                    if (kw.rfind(up, 0) != 0) continue;
                    errorMessage_ = "strip: 남길 키워드 " + up + " 가 인클루드 「" + f.path + "」 안에도 있다 — 주 덱에서만 고르면 "
                                    "그 카드가 조용히 빠진다. `flatten_includes: true` 를 주면 닫힘을 펼쳐 한 덱에서 고른다";
                    return false;
                }
            }
    }
    infoMessages.clear();

    if (op.keywords.empty()) {
        errorMessage_ = "strip: no keywords specified";
        return false;
    }

    // Build uppercase keyword set
    std::set<std::string> stripSet;
    for (auto& kw : op.keywords) {
        std::string up = mg_upper(kw);
        if (!up.empty() && up[0] != '*') up = "*" + up;
        stripSet.insert(up);
    }

    bool skipping = false;
    int stripped = 0;
    std::vector<std::string> newLines;
    newLines.reserve(rawLines_.size());

    for (auto& line : rawLines_) {
        if (!line.empty() && line[0] == '*') {
            std::string up = mg_upper(mg_ws_trim(line));
            bool shouldStrip = false;
            for (auto& sk : stripSet) {
                if (up.size() >= sk.size() && up.compare(0, sk.size(), sk) == 0) {
                    if (up.size() == sk.size() || up[sk.size()] == ' ' ||
                        up[sk.size()] == '_' || up[sk.size()] == '\t') {
                        shouldStrip = true;
                        break;
                    }
                }
            }
            if (shouldStrip) { skipping = true; stripped++; continue; }
            else skipping = false;
        }
        if (skipping) { stripped++; continue; }
        newLines.push_back(line);
    }

    rawLines_ = std::move(newLines);

    char buf[256];
    snprintf(buf, sizeof(buf), "[strip] removed %d lines from %d keyword blocks",
             stripped, (int)op.keywords.size());
    infoMessages.push_back(buf);
    return true;
}

// ── 요소·파트의 절대 참조 (P1-6) ─────────────────────────────────────────────
// `*PART` 데이터 카드의 PID·SECID·MID — **읽는 쪽(`KFileReader::parsePartSection`)과 같은 순서**로 읽는다.
// 자유형식 토큰 → 10칸 → 8칸. 이 순서를 바꾸면 같은 덱을 두 곳이 다르게 읽는다.
// ⚠ 10칸 먼저 읽으면 칸이 어긋난 덱(리포 픽스처에 실재한다)에서 SECID 가 빈칸으로 읽혀
// "그 파트는 정의된 적 없다" 가 되고, 그 파트를 쓰는 요소 전부가 가짜 미정의 참조로 뜬다.
bool epPartCard3(const std::string& line, int& pid, int& sec, int& mid) {
    auto toks = rsTokens(line);
    if (toks.size() >= 3) {
        pid = rsIntField(toks, 0); sec = rsIntField(toks, 1); mid = rsIntField(toks, 2);
        return true;
    }
    std::string body = line;
    size_t cm = body.find('$');
    if (cm != std::string::npos) body = body.substr(0, cm);
    while (!body.empty() && (body.back() == '\r' || body.back() == '\n')) body.pop_back();
    const size_t fw = body.size() >= 30 ? 10u : (body.size() >= 24 ? 8u : 0u);
    if (fw == 0) return false;
    // ⚠ `rsIntField` 는 **공백이 하나라도 있으면 -1** 이다. 잘라낸 칸은 반드시 다듬어 넘긴다.
    auto cut = [&body, fw](size_t k) {
        std::string s = body.substr(k * fw, fw);
        size_t a = s.find_first_not_of(" \t");
        if (a == std::string::npos) return std::string();
        size_t b = s.find_last_not_of(" \t");
        return s.substr(a, b - a + 1);
    };
    std::vector<std::string> f{cut(0), cut(1), cut(2)};
    pid = rsIntField(f, 0); sec = rsIntField(f, 1); mid = rsIntField(f, 2);
    return true;
}

// 그 카드가 10칸 자리에 맞지 않는가 — 맞지 않으면 LS-DYNA 는 우리와 다르게 읽는다.
// (LS-DYNA 는 콤마가 없으면 고정폭으로 읽는다. 우리는 토큰으로 되돌려 의도대로 읽는다.)
bool epPartCardMisaligned(const std::string& line, size_t w = 10) {   // w — 블록 칸 폭(`*PART +` · LONG 이면 20)
    std::string body = line;
    size_t cm = body.find('$');
    if (cm != std::string::npos) body = body.substr(0, cm);
    while (!body.empty() && (body.back() == '\r' || body.back() == '\n')) body.pop_back();
    if (body.find(',') != std::string::npos) return false;   // 콤마 자유형식은 LS-DYNA 도 자유형식이다
    if (body.size() < 2 * w) return false;                   // 칸이 하나뿐이면 어긋날 자리가 없다
    const std::string sec = body.substr(w, w);
    return sec.find_first_not_of(" \t") == std::string::npos;   // SECID 칸이 비었다
}

// 그 줄이 w 칸 고정폭에 맞는가 — 칸마다 다듬은 값 안에 빈칸이 없다
bool epCardAligned(const std::string& line, size_t w) {
    std::string body = line;
    size_t cm = body.find('$');
    if (cm != std::string::npos) body = body.substr(0, cm);
    while (!body.empty() && (body.back() == '\r' || body.back() == '\n')) body.pop_back();
    for (size_t i = 0; i < body.size(); i += w) {
        std::string f = body.substr(i, w);
        size_t a = f.find_first_not_of(" \t");
        if (a == std::string::npos) continue;
        size_t e = f.find_last_not_of(" \t");
        if (f.substr(a, e - a + 1).find_first_of(" \t") != std::string::npos) return false;
    }
    return true;
}

ReferenceReport checkElementPartReferences(const std::vector<std::string>& lines) {
    ReferenceReport rep;

    // `*INCLUDE` 가 있으면 파트·섹션·재질이 그 안에 정의됐을 수 있다 — 0건을 단정하지 않는다.
    {
        const auto u = include_scan::scan(lines);
        if (u.count > 0) {
            rep.hasUnreadIncludes = true;
            rep.includeNames = u.names;
        }
    }

    // ── 정의된 것 모으기 ──────────────────────────────────────────────────
    // ⚠ 칸 뜻이 확실한 것만 본다. `*PART` 변종(_INERTIA 등)은 Card 1 이 같다고 **단정하지
    // 않고** 세어만 둔다 — 애매한 것을 검사하면 오탐이 나고, 오탐이 한 번 나면 아무도 이
    // 보고를 믿지 않는다.
    std::set<int> partIds, secIds, matIds, tmatIds;   // tmatIds — 열 재질의 TMID(`*MAT_THERMAL_*` · `*MAT_T<번호>`)
    std::vector<std::pair<size_t, std::array<int, 4>>> partCards;   // 줄, {pid, secid, mid, tmid}(tmid -1 = 못 읽음)

    // ⚠ `*SECTION_*`·`*MAT_*` 는 **한 키워드 아래 정의가 여러 장** 올 수 있다. 매뉴얼이 못
    // 박아 뒀다 — "Card Sets. For each … include one set of data cards. This input ends at the
    // next keyword" (Vol_I `*SECTION_SHELL` 머리). `examples/wrap/cylinder_2layer.k` 가 실제로
    // `*SECTION_SOLID` 하나 아래 섹션 1·2 를, `*MAT_ELASTIC` 하나 아래 재질 1·2 를 쓴다.
    // 첫 카드만 읽으면 그 덱이 "섹션 2 미정의" 로 뜬다(그렇게 떴다).
    //
    // 카드 세트의 **길이는 키워드+옵션마다 다르고** 우리에겐 그 표가 없다. 그래서 정의 수집은
    // **넘치게** 한다 — 데이터 줄 첫 칸의 양수를 전부 정의로 본다. 넘치면 **놓칠 뿐** 없는 것을
    // 있다고 말하지 않는다. 오탐과 누락 중 오탐이 훨씬 비싸다(한 번 나면 보고를 아무도 안 믿는다).
    // 블록마다 선언된 칸 폭으로 자른다 — LONG=Y 덱의 첫 칸(20)을 10 칸으로 자르면 빈 칸이라 섹션 · 재질이 다 「미정의」 였다(2026-11-22)
    const int deckFwRef = deckFieldWidth(lines);
    auto collectFirstFields = [&lines, deckFwRef](const RsBlock& b, std::set<int>& into) {
        const size_t bw = keywordFieldWidth(lines[b.kwLine], deckFwRef) >= 20 ? 20 : 10;
        for (size_t m = 0; m < b.data.size(); ++m) {
            const std::string& ln = lines[b.data[m]];
            if (ln.find('&') != std::string::npos) continue;      // &name — 값이 기호다
            int id = rsIntField(rsCardFields(ln, bw), 0);
            if (id > 0) into.insert(id);
        }
    };

    for (const auto& b : rsCollectBlocks(lines)) {
        if (rsStarts(b.kw, "*SECTION_")) { collectFirstFields(b, secIds); continue; }
        if (rsStarts(b.kw, "*MAT_")) {
            // `*MAT_ADD_*` 계열은 **재질을 새로 만들지 않는다** — 기존 MID 를 꾸민다(첫 칸도 PID 다).
            // 정의 집합에 넣으면 없는 재질을 있다고 말하게 된다.
            if (rsStarts(b.kw, "*MAT_ADD_")) { ++rep.notChecked; continue; }
            // 열 재질(`*MAT_THERMAL_*` · `*MAT_T01`~`T18`)의 첫 칸은 TMID 다 — 구조 MID 가 아니다(Vol II · 11-08 #3). 넣으면 `*MAT_T01 2` 가
            // 구조 재질이 없는 `*PART` MID 2 를 「정의됨」으로 지나보냈다
            if (cards::isThermalMaterialKeyword(b.kw)) { collectFirstFields(b, tmatIds); continue; }
            collectFirstFields(b, matIds);
            continue;
        }
        // 칸폭 표지(`*PART +` · `*PART_TITLE -`)를 떼고 견준다 — 예전엔 `*PART +` 를 변형으로 보아 섹션 · 재질을 안 봤다(3차 3판 L-15)
        const std::string bareKw = deckscan::kwBare(deckscan::keywordToken(lines[b.kwLine]));
        if (bareKw == "*PART" || bareKw == "*PART_TITLE") {
            // `*PART` 는 '제목 줄 + 데이터 카드' 가 반복된다. 제목이 비어 있을 수 있으므로
            // **PID·SECID 가 모두 양수인 줄**만 데이터 카드로 본다(`ecBuildPidNodes` 와 같은 규칙).
            for (size_t m = 0; m < b.data.size(); ++m) {
                const std::string& ln = lines[b.data[m]];
                if (ln.find('&') != std::string::npos) { ++rep.notChecked; continue; }
                int pid = 0, sec = 0, mid = 0;
                if (!epPartCard3(ln, pid, sec, mid)) continue;
                if (pid > 0 && sec > 0) {
                    // 제목 줄이 우연히 토큰 3개인 경우는 pid 가 0 이라 여기 오지 않는다.
                    const size_t bw = keywordFieldWidth(lines[b.kwLine], deckFwRef) >= 20 ? 20 : 10;
                    if (epPartCardMisaligned(ln, bw)) ++rep.notChecked;
                    partIds.insert(pid);
                    // TMID(여덟째 칸)는 블록 칸 폭으로 읽는다 — 콤마 자유형식이거나 칸이 맞는 줄만(어긋난 줄의 토큰 차례는 빈 칸을 건너뛰어 뜻이 없다)
                    int tmid = -1;
                    if (ln.find(',') != std::string::npos || epCardAligned(ln, bw)) tmid = rsIntField(rsCardFields(ln, bw), 7);
                    partCards.push_back({b.data[m], {pid, sec, mid, tmid}});
                }
            }
            continue;
        }
        if (rsStarts(b.kw, "*PART")) {
            // `*PART_COMPOSITE`·`*PART_INERTIA` 등 — 칸 뜻이 변종마다 갈리므로 **섹션·재질은 안
            // 본다**. 다만 PID 는 넘치게 모은다: `*PART_COMPOSITE` 는 진짜로 파트를 정의하므로
            // 빼면 그 파트를 쓰는 요소 전부가 가짜 미정의 참조로 뜬다.
            collectFirstFields(b, partIds);
            ++rep.notChecked;
        }
    }

    // ── ① 파트가 가리키는 섹션·재질 ────────────────────────────────────────
    for (const auto& [li, v] : partCards) {
        if (v[1] > 0 && !secIds.count(v[1]))
            rep.dangling.push_back({(int)li + 1, "*PART", "섹션", v[1]});
        // MID 가 0 이거나 못 읽었으면(-1) 넘어간다 — 0 은 관례, -1 은 칸 뜻을 모르는 것이다.
        if (v[2] > 0 && !matIds.count(v[2]))
            rep.dangling.push_back({(int)li + 1, "*PART", "재질", v[2]});
        else if (v[2] < 0)
            ++rep.notChecked;
        // ★TMID(여덟째 칸) — 열 재질을 가리킨다(3차 3판 L-15 · 예전엔 보지 않았다). ⚠ 단정하지 않는다(의심 — rc · `--strict` 와 무관):
        //   Vol I *PART TMID 는 「열 · 열-구조 연성 해석이면」 모든 파트에 열 물성을 요구하고, 구조 해석은 없는 TMID 를 받는다 — 실측(11-22):
        //   `/data` 의 battery 덱이 TMID 107 을 정의하지 않고(101 ~ 106 · 108 만) 정상 종료했다. 미정의(rc 1)로 두면 그 덱들이 다 막혔다
        if (v[3] > 0 && !tmatIds.count(v[3]))
            rep.suspect.push_back({(int)li + 1, "*PART",
                "열 재질(TMID) " + std::to_string(v[3]) + " 이 정의되지 않았습니다 — 열 · 열-구조 연성 해석이면 이 파트의 열 물성이 "
                "없습니다(Vol I *PART TMID). 구조 해석은 LS-DYNA 가 받습니다"});
    }

    // ── ② 요소가 가리키는 파트 ─────────────────────────────────────────────
    // ⚠ 카드 경계와 PID 칸은 **색인이 정한다**. 어림짐작으로 줄을 세면 2줄 포맷·ORTHO 처럼
    // 카드가 더 붙는 변종에서 노드 줄을 Card 1 로 읽는다(그 실수로 요소가 조용히 사라진
    // 전례가 있다 — 2e47878). 색인은 solid·shell·tshell 만 다루므로 `*ELEMENT_MASS` 처럼
    // PID 칸이 다른 변종은 **애초에 들어오지 않는다.**
    const ElemCardIndex eidx = ecBuildIndex(lines);
    // 파트 표가 아예 없는 덱(노드+요소만 있는 메시 조각)은 **대조할 표가 없다** — 모든 요소를
    // 보고하게 되고 그건 소음이다. 반대로 파트 표가 있는데 자기 요소를 못 덮으면 그건 결함이다.
    if (partIds.empty()) {
        ++rep.notChecked;
    } else {
        std::set<int> reported;
        for (size_t i = 0; i < lines.size(); ++i) {
            if (eidx.owner[i] != (int)i) continue;          // 카드 시작 줄만
            if (eidx.famOf[i] == 0) continue;               // solid/shell/tshell 이 아니다
            const int pid = eidx.pidOf[i];
            // `ecInt` 는 **못 읽으면 0**, 음수는 덱에 그렇게 적혀 있을 때만 나온다. 그래서 둘을
            // 가를 수 있다 — 음수 PID 는 어떤 덱에서도 파트가 아니다(P1-2 의 convert 가 실제로
            // `-1` 을 써 냈고 `info` 가 통과시켰다). 0 은 빈칸일 수 있으니 단정하지 않는다.
            if (pid == 0) { ++rep.notChecked; continue; }
            if (pid > 0 && partIds.count(pid)) continue;
            // 같은 PID 를 수천 번 찍으면 보고가 쓸모없어진다 — PID 당 첫 건만 낸다.
            if (!reported.insert(pid).second) continue;
            rep.dangling.push_back({(int)i + 1, "*ELEMENT", "파트", pid});
        }
    }

    // ── ③ 셸 `_DOF` 의 Card 5(NS1-NS4) ──────────────────────────────────────
    // ★2026-12-04 · 사용자 결정 「열셋 모두 고친다」 F5 — `*ELEMENT_SHELL_DOF` 는 요소마다 Card 5 가 꼭 온다(덧카드의 마지막 · 칸 1 · 2 는
    //   빈칸, NS 는 칸 3 부터 — Vol_I 162243-162261). Card 5 가 빠진 덱은 LS-DYNA 가 다음 요소의 Card 1 을 Card 5 로 읽어 요소가 반으로
    //   줄고 그 절점을 스칼라 절점으로 묶는다 — 예전 --strict 는 그 덱을 지나보냈다(파트 · 절점 참조가 다 있어 보인다 · e485f2d9 전의
    //   quad8 · tria6 · 셸 내림이 그 덱을 rc 0 으로 냈다). 정본 걸음이 Card 5 로 보는 줄의 칸 1 · 2 에 0 이 아닌 값이 있거나(다음 요소의
    //   EID · PID) 블록이 Card 5 앞에서 끝나면 망가진 카드다. 블록마다 한 건(수 · 첫 요소)
    {
        struct Hit { size_t firstLine = 0; int firstEid = 0; size_t n = 0; std::string kw; };
        std::map<std::string, Hit> perKw;   // 블록 키워드마다(같은 키워드 블록은 합친다)
        forEachElementCard(lines, [&](const ElementCardView& c) {
            if (c.family != ElemFamily::SHELL || c.composite || !c.keyword || !c.own) return;
            const ElementKeywordInfo ki = parseElementKeyword(*c.keyword);
            if (!ki.dof) return;
            bool bad = c.own->size() < static_cast<size_t>(1 + ki.extraCards);
            if (!bad) {
                const auto f = ecFields(lines[c.own->back()], c.fw, true);
                auto nonZero = [](const std::string& x) {
                    if (x.empty()) return false;
                    int v = 0;
                    return !deckscan::toInt(x, v) || v != 0;
                };
                bad = (!f.empty() && nonZero(f[0])) || (f.size() > 1 && nonZero(f[1]));
            }
            if (!bad) return;
            Hit& h = perKw[*c.keyword];
            if (h.n == 0) { h.firstLine = c.line; h.firstEid = c.eid; h.kw = *c.keyword; }
            ++h.n;
        });
        for (const auto& [kw, h] : perKw)
            rep.damaged.push_back({(int)h.firstLine + 1, h.kw,
                "셸 _DOF 의 Card 5(NS1-NS4 — 칸 1 · 2 는 빈칸)가 빠졌다 " + std::to_string(h.n) + "건(첫 요소 " + std::to_string(h.firstEid) +
                ") — Card 5 자리의 줄 칸 1 · 2 에 값이 있거나(다음 요소의 Card 1) 블록이 Card 5 앞에서 끝난다. LS-DYNA 는 다음 요소의 Card 1 을 "
                "Card 5 로 읽는다(Vol_I *ELEMENT_SHELL Card 5)"});
    }

    return rep;
}

IdDuplicateReport checkNodeElementDuplicates(const std::vector<std::string>& lines) {
    IdDuplicateReport rep;
    enum : uint8_t { NS_NODE, NS_SOLID, NS_SHELL, NS_TSHELL, NS_BEAM, NS_COUNT };
    static const char* const kNsName[NS_COUNT] = {"절점", "솔리드 요소", "셸 요소", "티쉘 요소", "보 족 요소"};
    struct Def { int id; uint32_t line; uint8_t ns; };
    std::vector<Def> defs;
    // 정의가 든 블록(키워드 줄) — 키워드 줄 차례를 모아 두고 이분 탐색한다(줄마다 표를 두지 않는다)
    std::vector<uint32_t> kwLines;
    for (size_t i = 0; i < lines.size(); ++i)
        if (cardcut::isKeywordLine(lines[i])) kwLines.push_back(static_cast<uint32_t>(i));
    auto blockOf = [&kwLines](uint32_t line) -> uint32_t {
        auto it = std::upper_bound(kwLines.begin(), kwLines.end(), line);
        return it == kwLines.begin() ? 0u : *(it - 1);
    };
    const int deckFw = deckFieldWidth(lines);

    // 절점 — 맨 `*NODE`(칸 폭 표대로) · 스칼라 절점(칸 0)
    for (size_t k = 0; k < kwLines.size(); ++k) {
        const std::string& kl = lines[kwLines[k]];
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(kl));
        const bool plain = (kw == "*NODE");
        if (!plain && !isScalarNodeKeyword(kw)) continue;
        const int fw = keywordFieldWidth(kl, deckFw);
        const size_t end = k + 1 < kwLines.size() ? kwLines[k + 1] : lines.size();
        for (size_t j = kwLines[k] + 1; j < end; ++j) {
            const std::string& ln = lines[j];
            if (cardcut::isCommentLine(ln) || cardcut::isBlank(ln) || ln.find('&') != std::string::npos) continue;
            int v = 0;
            if (plain) {
                // 두 읽기가 같은 번호를 낼 때만 센다 — 칸 폭대로(`readNodeLine` · LS-DYNA 의 고정폭) · 토큰 먼저(`KFileReader` — 좌표가
                // 붙은 줄이면 고정폭). 둘이 다르면 그 줄은 칸이 어긋나 번호를 단정할 수 없다(8칸 덱에 10칸 번호를 쓴 예제 덱 넷 —
                // `       100` 을 고정폭은 1 로 읽는다). 겹침이라고 말하지 않고 세어 둔다
                double xyz[3];
                if (!deckscan::readNodeLine(ln, fw, v, xyz)) v = 0;
                std::vector<std::string> tok;
                {
                    std::string cur;
                    for (char c : ln) {
                        if (c == ',' || c == ' ' || c == '\t' || c == '\r') { if (!cur.empty()) { tok.push_back(cur); cur.clear(); } }
                        else cur += c;
                    }
                    if (!cur.empty()) tok.push_back(cur);
                }
                bool glued = false;
                for (size_t q = 1; q < 4 && q < tok.size() && !glued; ++q)
                    for (size_t c = 1; c < tok[q].size(); ++c)
                        if ((tok[q][c] == '+' || tok[q][c] == '-') && !std::strchr("eEdD", tok[q][c - 1])) { glued = true; break; }
                int reader = v;   // 붙은 줄 · 토큰이 모자란 줄은 리더도 고정폭으로 읽는다
                if (tok.size() >= 4 && !glued && !deckscan::toInt(tok[0], reader)) reader = 0;
                if (v <= 0 || reader != v) { ++rep.notChecked; continue; }
            } else {
                std::string body = ln;
                const size_t cm = body.find('$');
                if (cm != std::string::npos) body.erase(cm);
                v = deckscan::fieldInt(deckscan::cardFields(body, fw), 0);
            }
            if (v > 0) defs.push_back({v, static_cast<uint32_t>(j), NS_NODE});
        }
    }
    // 격자 요소 — 카드 경계는 정본(`ecBuildIndex`)이 정한다(줄 수를 못 정한 블록은 EID 를 내지 않는다)
    {
        const ElemCardIndex idx = ecBuildIndex(lines);
        for (size_t i = 0; i < lines.size(); ++i) {
            if (idx.span[i] <= 0 || idx.eidOf[i] <= 0) continue;
            const uint8_t ns = idx.famOf[i] == 'S' ? NS_SOLID : idx.famOf[i] == 'H' ? NS_SHELL : NS_TSHELL;
            defs.push_back({idx.eidOf[i], static_cast<uint32_t>(i), ns});
        }
    }
    // 보 족 — 칸 자리와 줄 수를 아는 카드만(`known`). 격자 변형은 위 색인이 이미 셌다
    forEachNonGridElementCard(lines, [&](const NonGridElementCard& c) {
        if (!c.known || c.eid <= 0) return;
        const std::string& k = c.keyword;
        if (k.rfind("*ELEMENT_BEAM", 0) == 0 || k.rfind("*ELEMENT_DISCRETE", 0) == 0 ||
            k.rfind("*ELEMENT_SEATBELT", 0) == 0 || k.rfind("*ELEMENT_PLOTEL", 0) == 0)
            defs.push_back({c.eid, static_cast<uint32_t>(c.line), NS_BEAM});
    });

    std::sort(defs.begin(), defs.end(), [](const Def& a, const Def& b) {
        return std::tie(a.ns, a.id, a.line) < std::tie(b.ns, b.id, b.line);
    });
    // 같은 종류 안 — (종류, 겹친 블록, 처음 정의한 블록)마다 한 건
    struct Grp { uint8_t ns = 0; uint32_t dupLine = 0, firstLine = 0; int firstId = 0, lo = 0, hi = 0; size_t count = 0; };
    std::map<std::tuple<uint8_t, uint32_t, uint32_t>, Grp> groups;
    for (size_t a = 0; a < defs.size();) {
        size_t b = a + 1;
        while (b < defs.size() && defs[b].ns == defs[a].ns && defs[b].id == defs[a].id) ++b;
        for (size_t d = a + 1; d < b; ++d) {
            Grp& g = groups[std::make_tuple(defs[d].ns, blockOf(defs[d].line), blockOf(defs[a].line))];
            if (g.count == 0 || defs[d].line < g.dupLine) {
                g.dupLine = defs[d].line;
                g.firstLine = defs[a].line;
                g.firstId = defs[d].id;
            }
            g.lo = g.count == 0 ? defs[d].id : std::min(g.lo, defs[d].id);
            g.hi = g.count == 0 ? defs[d].id : std::max(g.hi, defs[d].id);
            g.ns = defs[d].ns;
            ++g.count;
        }
        a = b;
    }
    // 리더가 덮어 잃는 수 — 절점은 절점끼리, 격자 요소는 족을 건너 한 표(`Mesh::elements`)로 센다
    {
        std::vector<int> nodeIds, gridIds;
        for (const auto& d : defs) {
            if (d.ns == NS_NODE) nodeIds.push_back(d.id);
            else if (d.ns != NS_BEAM) gridIds.push_back(d.id);
        }
        const size_t nn = nodeIds.size(), ng = gridIds.size();
        deckscan::sortUnique(nodeIds);
        deckscan::sortUnique(gridIds);
        rep.nodeMerged = nn - nodeIds.size();
        rep.elemMerged = ng - gridIds.size();
    }
    std::vector<Grp> gs;
    for (const auto& [key, g] : groups) { (void)key; gs.push_back(g); }
    std::sort(gs.begin(), gs.end(), [](const Grp& x, const Grp& y) { return x.dupLine < y.dupLine; });
    for (const auto& g : gs) {
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(lines[blockOf(g.dupLine)]));
        std::string what = std::string(kNsName[g.ns]) + " ID " + std::to_string(g.firstId) + " 가 line " +
                           std::to_string(g.firstLine + 1) + " 과 겹칩니다";
        if (g.count > 1)
            what += " — 이 블록에서 겹친 " + std::string(kNsName[g.ns]) + " " + std::to_string(g.count) + "개(" +
                    std::to_string(g.lo) + "~" + std::to_string(g.hi) + ")";
        what += " — 같은 종류의 ID 는 유일해야 합니다";
        rep.damaged.push_back({static_cast<int>(g.dupLine) + 1, kw, what});
    }

    // 족을 건너 같은 요소 번호 — 리더가 한 표(`Mesh::elements`)로 담는 격자 족(솔리드 · 셸 · 티쉘)끼리만(보 족은 리더가 담지 않아
    // 합치지 않는다). (뒤 족, 앞 족)의 짝마다 한 건 · 번호마다 한 번 센다. 줄은 뒤 족의 첫 정의
    {
        std::vector<Def> el;
        for (const auto& d : defs)
            if (d.ns != NS_NODE && d.ns != NS_BEAM) el.push_back(d);
        std::sort(el.begin(), el.end(), [](const Def& a, const Def& b) { return std::tie(a.id, a.line) < std::tie(b.id, b.line); });
        struct XGrp { uint32_t line = 0; int firstId = 0, lo = 0, hi = 0; size_t count = 0; uint8_t nsA = 0, nsB = 0; };
        std::map<std::pair<uint8_t, uint8_t>, XGrp> xs;
        for (size_t a = 0; a < el.size();) {
            size_t b = a + 1;
            while (b < el.size() && el[b].id == el[a].id) ++b;
            for (size_t d = a + 1; d < b; ++d) {
                if (el[d].ns == el[a].ns) continue;
                XGrp& g = xs[std::make_pair(el[d].ns, el[a].ns)];
                if (g.count > 0 && g.hi == el[d].id) continue;   // 같은 번호를 한 짝에서 두 번 세지 않는다(번호 차례로 온다)
                if (g.count == 0 || el[d].line < g.line) { g.line = el[d].line; g.firstId = el[d].id; }
                g.lo = g.count == 0 ? el[d].id : std::min(g.lo, el[d].id);
                g.hi = g.count == 0 ? el[d].id : std::max(g.hi, el[d].id);
                g.nsA = el[d].ns;
                g.nsB = el[a].ns;
                ++g.count;
            }
            a = b;
        }
        for (const auto& [key, g] : xs) {
            (void)key;
            const std::string kw = deckscan::kwBare(deckscan::keywordToken(lines[blockOf(g.line)]));
            rep.crossFamily.push_back({static_cast<int>(g.line) + 1, kw,
                std::string(kNsName[g.nsA]) + " ID " + std::to_string(g.firstId) + " 이 " + kNsName[g.nsB] + "에도 있습니다 — 족을 건너 "
                "겹친 번호 " + std::to_string(g.count) + "개(" + std::to_string(g.lo) + "~" + std::to_string(g.hi) + "). LS-DYNA 는 족마다 "
                "번호를 따로 두지만 이 도구의 리더는 한 표로 합쳐 뒤 정의만 남깁니다"});
        }
    }
    return rep;
}


} // namespace KooRemapper
