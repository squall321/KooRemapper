// 덱이 가리키는 세트 ID 가 실제로 정의돼 있나 — 델타 검사가 못 보는 '애초에 없는' 참조를 잡는다
#include "validation/ReferenceIntegrity.h"

#include "parser/CardFields.h"

#include "commands/contact_helpers.h"

#include "parser/CaseScope.h"
#include "parser/IdRefs.h"
#include "parser/IncludeScan.h"
#include "parser/DeckScan.h"
#include "parser/MaterialIds.h"
#include "parser/PartCards.h"
#include "assembly/ModelAssembler.h"   // sectionDefinitionLines — 섹션 카드 묶음 셈의 정본

#include <algorithm>
#include <cctype>
#include <map>
#include <cstring>
#include <sstream>
#include <set>
#include <string>
#include <unordered_set>
#include <vector>

namespace KooRemapper {
// 카드 칸 읽기는 **공용 보조**(`parser/CardFields.h`)를 쓴다 — 여기 사본이 있었고
// `cleanup-nodes` 가 같은 지식을 베껴야 했다. 사본을 늘리지 않는다.
using namespace KooRemapper::cards;   // NOLINT(google-build-using-namespace)

namespace {

// `*CONTACT_*` 의 **카드 자체 손상**을 본다(참조 무결성과는 다른 축이다).
//   ① Card 1 의 SSID/MSID 칸에 실수가 들어 있다 — 정수 칸이다.
//   ② 필수 카드가 모자란다 — 표준 접촉은 Card 1·2·3 이 **필수**다.
// ②는 **표면 대 표면 서명이 확인될 때만** 센다. `*CONTACT_INTERIOR`·`*CONTACT_1D` 처럼
// 카드 구성이 다른 변종을 3장으로 단정하면 오탐이 나고, 오탐이 나면 이 보고를 아무도 안 믿는다.
void contactDamage(const std::vector<std::string>& lines, size_t i, const std::string& kw,
                   const ContactDef* c, ReferenceReport& rep) {
    // ⚠ **`*CONTACT_*` 에는 `_TITLE` 옵션이 없다.** 제목을 붙이는 옵션은 `_ID` 뿐이고, 그 카드는
    // CID 1~10칸 + HEADING 11~80칸이다. `_TITLE` 로 적힌 접촉은 LS-DYNA 가 제목줄을 **데이터
    // 카드로 읽고** 키워드 단계에서 멈춘다 — 실측(2026-10-02, R16.1.1 MPP):
    //   Error 10060 Unable to read line / 10246 improperly formatted data /
    //   10450 in keyword command → Error termination (0 cycles)
    // 그런데 **우리가 그 형식을 만들어 왔다**(`ct_generateContact`) — 그래서 커밋된 예제 덱
    // 17장이 그 상태였다. 고친 뒤 되돌아오지 못하게 여기서 소리 내어 말한다.
    if (has(kw, "_TITLE"))
        rep.damaged.push_back({(int)i + 1, kw,
            "`*CONTACT_*` 에는 _TITLE 옵션이 없습니다 — _ID 로 쓰고 CID(1~10칸)+제목(11~80칸) 카드를 두세요"});
    // ⚠ **빈 줄도 카드다.** Card 2·3 은 필수지만 칸을 전부 기본값으로 두는 접촉이 있어
    // (`*CONTACT_FORCE_TRANSDUCER_PENALTY`) 빈 줄로 적힌다. 건너뛰면 그 덱이 "필수 카드가
    // 1장뿐" 으로 뜬다. 리포의 카드 색인도 같은 규율이다("빈 줄도 카드다").
    // Card 1-3 자리는 정본(`ct_parseContacts`)이 센다 — ID 카드(`_ID`) · MPP 1 · `&` MPP 2(`_MPP`) · 빈 줄.
    // ⚠ 예전엔 여기서 `_TITLE` · `_ID` 만 세어 `_MPP` 의 MPP 1 을 Card 1 로 읽었다(10-23 재현) — MPP 1 의 IGNORE 2 를
    //   「세트 2 가 없다」로 보고하고(`--strict` 면 rc 1), 진짜 Card 1 의 없는 세트는 못 봤고, MPP 2 까지 있으면 Card 1 을
    //   Card 3 자리로 보아 「Card A 가 밀려 올라왔다」고 의심했다.
    std::vector<size_t> data;
    if (c)
        for (int k = 0; k < 3; ++k)
            if (c->cardLine[k] >= 0) data.push_back(static_cast<size_t>(c->cardLine[k]));
    if (data.empty()) { ++rep.notChecked; return; }
    if (hasParameterRef(lines[data[0]])) { ++rep.notChecked; return; }   // &name — 값이 기호다

    // 표면 대 표면 **서명**부터 확인한다 — Card 1 의 3·4번째 칸이 SSTYP/MSTYP 로 읽히는가.
    // 이것을 먼저 보는 이유가 둘이다.
    //   · `*CONTACT_1D`·`*CONTACT_INTERIOR` 처럼 카드 구성이 다른 변종에 3장 규칙을 들이대면
    //     그 덱이 통째로 오탐이 된다.
    //   · `_ID`·`_MPP` 를 선언했는데 그 머리 카드가 **없는** 덱에서는 우리가 한 칸 밀려 Card 2
    //     (실수가 든 줄)를 Card 1 로 보게 된다. 그때 실수 검사를 먼저 하면 그 덱 전부가
    //     "SSID 칸에 실수" 로 뜬다. 서명이 안 맞으면 아무 말도 하지 않는 것이 맞다.
    const auto f1 = fields10(lines[data[0]]);
    int sstyp = 0, mstyp = 0;
    const bool sig = f1.size() >= 4 && toInt(f1[2], sstyp) && toInt(f1[3], mstyp)
                     && sstyp >= 0 && sstyp <= 6 && mstyp >= 0 && mstyp <= 6;
    if (!sig) { ++rep.notChecked; return; }

    static const char* const kName[2] = {"SSID", "MSID"};
    for (size_t c = 0; c < 2 && c < f1.size(); ++c)
        if (looksReal(f1[c]))
            rep.damaged.push_back({(int)data[0] + 1, kw,
                std::string(kName[c]) + " 칸에 실수 " + f1[c] + " 가 들어 있습니다(정수 칸입니다)"});

    if (data.size() < 3)
        rep.damaged.push_back({(int)i + 1, kw,
            "필수 카드가 " + std::to_string(data.size()) + "장뿐입니다 — 표준 접촉은 Card 1·2·3 이 필수입니다"});

    // ★Card 3 자리에 선택 카드 Card A 가 **밀려 올라온** 손상 — 줄 수가 그대로라 위 규칙이 못 잡는다.
    //   옛 `contact modify` 가 필수 Card 3 을 지우며 선택 카드를 다시 썼다(P1-4 가 그 쓰기를 고쳤다). 이미 그렇게
    //   망가진 덱은 LS-DYNA 가 Card A 의 값(SOFT·DEPTH…)을 Card 3(SFS·SFM…)으로 읽는다.
    //   Card 3 은 여덟 칸이 **전부 실수**(SFS SFM SST MST SFST SFMT FSF VSF)이고 Card A 는 정수 칸이 많다(SOFT
    //   LCIDAB DEPTH BSORT FRCFRQ). LS-DYNA 는 정수 꼴도 실수 칸에서 받아 문법 오류가 안 나므로 **표기**가
    //   유일한 실마리다.
    //   신호 — **Card A 의 정수 칸 자리**(1 SOFT · 3 LCIDAB · 6 DEPTH · 7 BSORT · 8 FRCFRQ)에 **0 아닌 정수 표기**가
    //   있다. Card 3 이면 그 자리도 실수 칸이다.
    //   ⚠ 첫 판은 「줄 전체에 소수점이 없다」를 봤는데 그러면 **실제 꼴의 Card A 를 놓친다** — SOFSCL(0.1)·
    //   MAXPAR(1.025) 같은 실수 칸은 소수점이 있다(합성 덱으로 확인).
    //   실측(2026-10-16) — 실사용 덱의 접촉 93,435개에서 이 신호에 걸린 것은 6개이고 **전부 `*PARAMETER`
    //   참조(`&SFS`)가 든 줄**이라 아래에서 건너뛴다 — 즉 오탐 **0**. 리포 덱 106개도 0. 「정수 0 뿐」(4.5%)은
    //   Card 3 으로도 Card A 로도 기본값이라 가릴 수 없고 해롭지도 않아 신호에서 뺀다. 사람이 SFS 를 `2` 로 쓸
    //   수도 있으므로 **단정하지 않는다**(`suspect`).
    if (data.size() >= 3 && !hasParameterRef(lines[data[2]])) {
        const auto f3 = fields10(lines[data[2]]);
        bool hit = false;
        for (size_t q : {0u, 2u, 5u, 6u, 7u}) {
            int v = 0;
            if (q < f3.size() && toInt(f3[q], v) && v != 0) { hit = true; break; }
        }
        if (hit)
            rep.suspect.push_back({(int)data[2] + 1, kw,
                "Card 3 자리(SFS SFM SST MST …, 전부 실수 칸)에 정수만 있습니다 — 선택 카드 Card A(SOFT SOFSCL "
                "LCIDAB …)가 밀려 올라온 손상일 수 있습니다. 일부러 그렇게 썼다면 무시하세요"});
    }

    // ★옛 optimize 의 흔적(결정 9B, 10-24) — 10-23(fe82dd3) 전의 optimize 는 카드를 직접 세며 `_ID` 의 ID 카드를 못 건너뛰어
    //   Card 3 을 Card A 로 알고 SOFT=0 을 SFSA 칸(1)에, SBOPT=2 를 SFSAT 칸(5)에 썼다 — SFSA 0 은 기본 1.0 이라 준 배율이
    //   지워지고, SFSAT 2 는 SURFA 셸 접촉 두께를 두 배로 한다. 실수 칸에 정수 표기 `0` 과 `2` 가 함께 있는 꼴만 본다(사람이 그렇게
    //   쓸 수도 있어 단정하지 않는다 — `suspect`). `_MPP` 덱은 그 판이 MPP 1 을 Card 1 로 읽어 파트를 못 맞췄으므로 그 접촉을
    //   건드리지 않았다(옛 배포본으로 재현). 위 「Card A 가 밀려 올라옴」 신호는 0 과 다섯째 칸을 보지 않아 이 꼴을 못 잡는다.
    if (data.size() >= 3 && !hasParameterRef(lines[data[2]])) {
        const auto f = fields10(lines[data[2]]);
        if (f.size() >= 5 && trim(f[0]) == "0" && trim(f[4]) == "2")
            rep.suspect.push_back({(int)data[2] + 1, kw,
                "Card 3 의 SFSA 칸이 정수 0 · SFSAT 칸이 정수 2 — 10-23 전 optimize 가 `_ID` 접촉의 Card 3 에 SOFT · SBOPT 를 쓴 "
                "흔적일 수 있습니다(SFSA 0 = 기본 1.0 · SFSAT 2 = SURFA 셸 접촉 두께 두 배). 일부러 그렇게 썼다면 무시하세요"});
    }
}

}  // namespace

ReferenceReport checkSetReferences(const std::vector<std::string>& lines, const CaseScope* given) {
    ReferenceReport rep;
    const CaseScope scope = given ? *given : CaseScope(lines);

    // ── 1단계: 정의된 세트 ID 를 모은다 ─────────────────────────────────────
    // `*SET_<종류>[_옵션][_TITLE]` 의 **첫 데이터 카드 첫 칸**이 SID 다. `_GENERATE`/`_ADD`/
    // `_COLUMN`/`_GENERAL` 은 멤버 해석만 바꾸고 SID 자리는 같다 — 그래서 정의 수집은 안전하다.
    std::set<int> definedSets;
    // 종류 → (SID → 정의한 줄들). 같은 종류 안에서 SID 가 겹치는지 보려고 둔다.
    std::map<std::string, std::map<int, std::vector<size_t>>> seenSetIds;
    // `*SECTION_*`·`*MAT_*` 도 **같은 종류 안에서 ID 가 유일해야 한다.** 겹치면 LS-DYNA 가 키워드 단계에서 멈춘다. 실측(2026-09-28):
    // `restack` 이 파트가 참조하지 않는 `*SECTION` 을 못 보고 그 번호를 재발행해 SECID 를 겹치게 만들었다(rc=0 이었다).
    // ★공용 카드 묶음 셈으로 센다(2026-11-22 · 미룬 결함 3차 3판 L-09) — 섹션은 `ModelAssembler::sectionDefinitionLines`, 재질은
    //   `matids::scan`(구조 재질만 — 열 재질의 TMID · `*MAT_ADD_*` 의 첫 칸은 MID 가 아니다). 예전엔 여기 따로 블록마다 **첫 정의만** 보아
    //   쌓인 묶음(매뉴얼 Card Sets)의 겹침을 놓쳤고, `_TITLE` 의 빈 제목 줄을 건너뛰어 Card 1 을 제목으로 · 둘째 카드의 첫 칸을 번호로
    //   읽었다(`*MAT_RIGID_TITLE` 의 CMO `1` 이 MID 1 과 겹친다고 했다). 행 수를 모르는 꼴 · 못 가른 자리는 셈이 넉넉히 세는 쪽이라
    //   정의로 단정하지 않는다(놓치는 쪽 — 오탐이 더 비싸다).
    // ⚠ `*MAT_NONLOCAL` 의 첫 칸은 제 번호 체계(IDNL)다 — 재질 번호와 견주지 않는다(예전 그대로).
    {
        auto report = [&rep, &scope](const char* ns, const std::map<int, std::vector<size_t>>& defs) {
            std::vector<std::pair<size_t, std::string>> found;
            for (const auto& [id, at] : defs)
                for (size_t k = 1; k < at.size(); ++k)
                    if (const size_t m = scope.firstTogether(at, k); m < k)
                        found.push_back({at[k], "ID " + std::to_string(id) + " 가 line " + std::to_string(at[m] + 1) +
                                                    " 과 겹칩니다 — 같은 종류의 ID 는 유일해야 합니다"});
            std::sort(found.begin(), found.end());
            for (const auto& [li, what] : found) rep.damaged.push_back({(int)li + 1, std::string("*") + ns, what});
        };
        report("SECTION", ModelAssembler::sectionDefinitionLines(lines));
        std::map<int, std::vector<size_t>> mats;
        for (const auto& blk : matids::scan(lines).blocks) {
            if (starts(deckscan::kwBare(deckscan::keywordToken(lines[blk.keyword])), "*MAT_NONLOCAL")) continue;
            for (const auto& st : blk.sets)
                if (st.mid > 0) mats[st.mid].push_back(st.card1);
        }
        report("MAT", mats);
        std::map<int, std::vector<size_t>> pids;   // 파트(2026-12-25 — *PART: 「A unique number or label must be specified」 Vol_I 216168)
        for (const auto& p : part_cards::parts(lines)) pids[p.pid].push_back(p.card);
        report("PART", pids);
    }

    for (size_t i = 0; i < lines.size(); ++i) {
        // 키워드는 1열의 `*` 뿐이다(리더 · LS-DYNA 와 같다) — 들여 쓴 `*` 줄(제목 「  *front」)은 앞 블록의 데이터다(L-09)
        if (!deckscan::isKeywordLine(lines[i])) continue;
        std::string kw = upper(trim(lines[i]));
        if (!starts(kw, "*SET_")) continue;
        int skip = titleLines(kw);
        for (size_t j = i + 1; j < lines.size(); ++j) {
            std::string d = trim(lines[j]);
            if (deckscan::isKeywordLine(lines[j])) break;
            if (!lines[j].empty() && lines[j][0] == '$') continue;   // 주석은 1열의 `$` 뿐
            // `_TITLE` 의 제목 줄은 비어 있어도 · 들여 쓴 `*` · `$` 로 시작해도 제목이다(L-09) — 예전엔 빈 제목을 건너뛰어 SID 줄을 제목으로,
            // 첫 멤버 줄을 SID 로 읽었다(없는 SID 겹침 · 진짜 SID 를 미정의로)
            if (skip > 0) { --skip; continue; }
            if (d.empty() || isComment(d)) continue;
            auto f = fields10(lines[j]);
            int sid = 0;
            if (!f.empty() && toInt(f[0], sid) && sid > 0) {
                definedSets.insert(sid);
                // **같은 타입 안에서** SID 가 겹치나 — 겹치면 LS-DYNA 가 error termination 한다
                // (`_COLLECT` 면 합법이라 그때는 세지 않는다).
                //
                // ⚠ **타입을 지우고 한 통으로 보면 안 된다.** SID 네임스페이스는 종류별로 갈리므로
                // `*SET_PART 6` 과 `*SET_NODE 6` 의 공존은 **합법**이고, 실사용 덱 1,303장 중
                // **312장(24%)** 이 그렇다(2026-09-27 실측). 한 통으로 보면 넷 중 하나가 오탐이다.
                if (!has(kw, "_COLLECT")) {
                    // `*SET_<종류>[_LIST][_방언][_TITLE]` 에서 **종류**만 남긴다.
                    std::string ns = deckscan::kwBare(deckscan::keywordToken(kw)).substr(5);   // 줄 끝의 `CID = n` · 칸폭 표지는 종류가 아니다
                    for (const char* suf : {"_TITLE", "_COLLECT", "_GENERATE_INCREMENT",
                                            "_GENERATE", "_GENERAL", "_INTERSECT", "_ADD",
                                            "_COLUMN", "_LIST"}) {
                        const size_t sl = std::strlen(suf);
                        size_t at = ns.find(suf);
                        while (at != std::string::npos) {
                            ns = ns.substr(0, at) + ns.substr(at + sl);
                            at = ns.find(suf);
                        }
                    }
                    auto& at = seenSetIds[ns][sid];
                    at.push_back(j);
                    if (const size_t m = scope.firstTogether(at, at.size() - 1); m + 1 < at.size())
                        rep.damaged.push_back({(int)j + 1, "*SET_" + ns,
                            "SID " + std::to_string(sid) + " 가 line " + std::to_string(at[m] + 1) +
                            " 과 겹칩니다 — 같은 종류의 세트 ID 는 유일해야 합니다"});
                }
            }
            break;                       // 첫 데이터 카드만 본다
        }
    }

    // `*INCLUDE` — 세트가 그 안에 정의됐을 수 있다. 읽지 않으므로 0건을 단정하면 안 된다.
    //
    // ⚠ 예전 구현은 `rfind("*INCLUDE", 0) == 0` 만 봐서 **`*INCLUDE_PATH` 를 파일로 셌다.**
    // 그것은 탐색 경로일 뿐 카드를 끌어오지 않으므로, `*INCLUDE_PATH` 만 있는 덱에서
    // "안 읽은 인클루드가 있다" 는 거짓 경고가 났다(실측 확인). 공용 스캐너가 그것을 제외한다.
    {
        const auto u = include_scan::scan(lines);
        if (u.count > 0) {
            rep.hasUnreadIncludes = true;
            rep.includeNames = u.names;
        }
    }

    // ── 2단계: 세트를 가리키는 참조를 본다 ──────────────────────────────────
    // 접촉의 카드 자리 — 키워드 줄 → 정본이 읽은 접촉
    const std::vector<ContactDef> contacts = ct_parseContacts(lines);
    std::map<size_t, const ContactDef*> contactAt;
    for (const auto& c : contacts) contactAt[static_cast<size_t>(c.startLine)] = &c;
    auto note = [&](size_t li, const std::string& kw, int id) {
        if (id <= 0) return;                       // 0 은 "없음/전체" 의 관례다
        if (definedSets.count(id)) return;
        rep.dangling.push_back({(int)li + 1, kw, "세트", id});
    };

    for (size_t i = 0; i < lines.size(); ++i) {
        std::string t = trim(lines[i]);
        if (!isKeyword(t)) continue;
        const std::string kw = upper(t);

        // 칸 뜻이 확실한 것만 본다. 나머지는 세어만 두고 건드리지 않는다.
        const bool histSet  = starts(kw, "*DATABASE_HISTORY_") && has(kw, "_SET");
        const bool spcSet   = starts(kw, "*BOUNDARY_SPC_SET");
        const bool dampSet  = starts(kw, "*DAMPING_PART_SET");
        const bool loadSet  = starts(kw, "*LOAD_NODE_SET") || starts(kw, "*LOAD_SEGMENT_SET");
        const bool cnrb     = starts(kw, "*CONSTRAINED_NODAL_RIGID_BODY");
        const bool contact  = starts(kw, "*CONTACT_");

        if (!(histSet || spcSet || dampSet || loadSet || cnrb || contact)) continue;

        if (contact) {
            const auto it = contactAt.find(i);
            const ContactDef* c = it == contactAt.end() ? nullptr : it->second;
            contactDamage(lines, i, kw, c, rep);
            // Card 1 — SSID MSID SSTYP MSTYP … — **타입 칸이 세트라고 말할 때만** 본다.
            // ⚠ 타입이 비어 있으면 기본값이 카드마다 달라 단정할 수 없다 — 그때는 검사하지 않는다.
            //    (2=파트세트, 4=노드세트, 0=세그먼트세트가 세트를 가리킨다. 3=파트 ID 는 세트가 아니다)
            const int card1 = c ? c->cardLine[0] : -1;
            if (card1 < 0) continue;
            const size_t j = static_cast<size_t>(card1);
            if (hasParameterRef(lines[j])) { ++rep.notChecked; continue; }   // &name — 기호다
            auto f = fields10(lines[j]);
            int ssid = 0, msid = 0, sstyp = -1, mstyp = -1;
            bool okS = f.size() >= 1 && toInt(f[0], ssid);
            bool okM = f.size() >= 2 && toInt(f[1], msid);
            bool okST = f.size() >= 3 && toInt(f[2], sstyp);
            bool okMT = f.size() >= 4 && toInt(f[3], mstyp);
            auto typeIsSet = [](int ty) { return ty == 0 || ty == 2 || ty == 4; };
            // 3 은 파트 번호다 — Card 1 의 꼴이 같은 면 접촉만 넘긴다(2D · RIGID_SURFACE · ENTITY 는 셋째 칸의 뜻이 다르다)
            const bool faces = (has(kw, "SURFACE") || has(kw, "AUTOMATIC_GENERAL") || has(kw, "FORCE_TRANSDUCER")) &&
                               !starts(kw, "*CONTACT_2D") && !starts(kw, "*CONTACT_RIGID_SURFACE");
            auto side = [&](bool ok, int id, int ty, const char* what) {
                if (ok && typeIsSet(ty)) note(j, kw, id);
                else if (ok && ty == 3 && id > 0 && faces) rep.partFaces.push_back({(int)j + 1, kw, what, id});
                else ++rep.notChecked;
            };
            side(okS && okST, ssid, sstyp, "slave");
            side(okM && okMT, msid, mstyp, "master");
            continue;
        }

        // 제목줄 건너뛰기. `_TITLE` 은 1줄, `_ID` 도 cid+제목 줄이 1줄 더 있다.
        int skip = (has(kw, "_TITLE") ? 1 : 0) + ((kw.size() >= 3 && kw.compare(kw.size() - 3, 3, "_ID") == 0) ||
                                                  has(kw, "_ID_") ? 1 : 0);
        for (size_t j = i + 1; j < lines.size(); ++j) {
            const std::string raw = lines[j];
            std::string d = trim(raw);
            if (d.empty() || isComment(d)) continue;
            if (isKeyword(d)) break;
            if (skip > 0) { --skip; continue; }
            if (hasParameterRef(raw)) { ++rep.notChecked; break; }   // &name — 기호다

            auto f = fields10(raw);
            int v = 0;
            if (histSet || spcSet || dampSet || loadSet) {
                if (!f.empty() && toInt(f[0], v)) note(j, kw, v); else ++rep.notChecked;
            } else if (cnrb) {
                // PID CID NSID PNODE … — NSID 는 3번째 칸이다
                if (f.size() >= 3 && toInt(f[2], v)) note(j, kw, v); else ++rep.notChecked;
            }
            break;                                  // 첫 데이터 카드만 본다
        }
    }

    return rep;
}

ElementRefReport checkElementReferences(const std::vector<std::string>& lines) {
    using IF = idrefs::ElemFamily;
    ElementRefReport rep;
    // ── 정의 — 족마다(LS-DYNA 는 솔리드 1 과 셸 1 을 다른 요소로 받는다) ─────────────────────────
    std::map<IF, std::unordered_set<int>> def;
    std::set<IF> opaque;   // 정의를 다 못 읽은 족 — 그 족의 칸은 단정하지 않는다
    bool any = false;      // 요소 정의가 하나라도 있나(없으면 조각)
    auto gridFamilyOf = [](const std::string& kw) {
        if (starts(kw, "*ELEMENT_TSHELL")) return IF::TShell;   // 두께 셸을 셸보다 먼저
        if (starts(kw, "*ELEMENT_SHELL")) return IF::Shell;
        return IF::Solid;
    };
    forEachElementCard(
        lines,
        [&](const ElementCardView& c) {
            any = true;
            const IF f = c.family == ElemFamily::SHELL ? IF::Shell : c.family == ElemFamily::TSHELL ? IF::TShell : IF::Solid;
            if (c.eid > 0) def[f].insert(c.eid);
            else opaque.insert(f);   // 번호를 못 읽은 카드
        },
        [&](size_t, const std::string& kw) {   // 줄 수를 모르는 블록(모르는 옵션 · COMPOSITE 를 쌓은 꼴)
            any = true;
            opaque.insert(gridFamilyOf(kw));
        });
    forEachNonGridElementCard(lines, [&](const NonGridElementCard& c) {
        const std::string& k = c.keyword;
        if (!(starts(k, "*ELEMENT_BEAM") || starts(k, "*ELEMENT_DISCRETE") || starts(k, "*ELEMENT_SEATBELT") || starts(k, "*ELEMENT_PLOTEL")))
            return;   // 질량 · 관성 …은 요소 번호 족이 아니다 · 모르는 격자 변형은 위 걸음이 줄 수를 모르는 블록으로 셌다
        any = true;
        if (c.known && c.eid > 0) def[IF::Beam].insert(c.eid);
        else opaque.insert(IF::Beam);
    });
    // 격자 걸음이 모르는 요소 족 — 그 번호가 셸 · 솔리드 세트에 들 수 있어 그 족은 단정하지 않는다
    for (const auto& l : lines) {
        if (!deckscan::isKeywordLine(l)) continue;
        const std::string kw = upper(deckscan::kwBare(deckscan::keywordToken(l)));
        if (!starts(kw, "*ELEMENT_")) continue;
        if (starts(kw, "*ELEMENT_GENERALIZED_SHELL") || starts(kw, "*ELEMENT_INTERPOLATION_SHELL")) { any = true; opaque.insert(IF::Shell); }
        if (starts(kw, "*ELEMENT_GENERALIZED_SOLID") || starts(kw, "*ELEMENT_INTERPOLATION_SOLID")) { any = true; opaque.insert(IF::Solid); }
    }
    if (!any) return rep;
    rep.checked = true;
    // ── 참조 — 정본이 볼 수 있는 블록만 줄 번호와 함께 담아 넘긴다(큰 *NODE · *ELEMENT 블록을 표로 만들지 않는다 · ElemRefScan 과 같은 꼴)
    std::vector<std::string> sub;
    std::vector<size_t> orig;
    bool on = false;
    for (size_t i = 0; i < lines.size(); ++i) {
        if (deckscan::isKeywordLine(lines[i])) on = idrefs::mayReference(deckscan::kwBare(deckscan::keywordToken(lines[i])));
        if (on) {
            sub.push_back(lines[i]);
            orig.push_back(i);
        }
    }
    const auto sc = idrefs::find(sub, deckFieldWidth(lines), [](idrefs::Axis ax, int) { return ax == idrefs::Axis::Elem; });
    // 한 줄에 없는 요소가 여럿이어도 한 건(「카드 N건」 이 부풀지 않게 — 절점과 같다) · 첫 번호와 개수
    for (size_t k = 0; k < sc.refs.size();) {
        size_t e = k;
        while (e < sc.refs.size() && sc.refs[e].line == sc.refs[k].line) ++e;
        const std::string kw = idrefs::keywordOf(sub, sc.refs[k]);
        const IF f = idrefs::elemFamily(kw);
        if (f != IF::None && opaque.count(f)) {
            ++rep.notChecked;
        } else if (f != IF::None) {
            const auto it = def.find(f);
            size_t n = 0;
            int first = 0;
            for (size_t q = k; q < e; ++q)
                if (it == def.end() || !it->second.count(sc.refs[q].value))
                    if (n++ == 0) first = sc.refs[q].value;
            if (n > 0)
                rep.dangling.push_back({static_cast<int>(orig[sc.refs[k].line]) + 1, kw,
                                        n > 1 ? "요소 " + std::to_string(n) + "개 — 첫째" : std::string("요소"), first});
        }
        k = e;
    }
    return rep;
}

}  // namespace KooRemapper
