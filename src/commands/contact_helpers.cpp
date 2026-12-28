#include "parser/DeckScan.h"   // isKeywordLine — 리더와 같은 1열 키워드 규칙(들여 쓴 `*` 줄은 데이터 · 3차 6판)
#include "parser/ElementCardLayout.h"   // deckFieldWidth · keywordFieldWidth — 칸 폭의 정본
#include <cstring>
#include "contact_helpers.h"
#include "kw_util.h"
#include "cli/ConsoleOutput.h"
#include "core/Mesh.h"
#include "core/Vector3D.h"
#include <string>
#include <vector>
#include <map>
#include <set>
#include <array>
#include <sstream>
#include <algorithm>
#include <cmath>
#include <unordered_map>
#include <unordered_set>
#include <tuple>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/contact]]

using namespace KooRemapper;

static bool ct_has(const std::string& s, const char* sub) { return s.find(sub) != std::string::npos; }
static bool ct_starts(const std::string& s, const char* pre) { return s.rfind(pre, 0) == 0; }
// 단일 면 접촉인가 — SURFB 를 읽지 않고, SURFA 안의 파트끼리 서로 닿는다
static bool ct_isSingle(const std::string& type) {
    const std::string t = kw_upper(type);
    return ct_has(t, "SINGLE_SURFACE") || t == "AUTOMATIC_GENERAL" || ct_starts(t, "AUTOMATIC_GENERAL_");
}

// 접촉 · 세트 카드의 칸 폭 — 10 칸 카드라 LONG(덱 `LONG=Y` · 키워드 끝 `+`)에서만 20 이고 I10 · `%` · `-` 는 10 그대로다(Vol_I 2-29 · 2-30).
// ⚠ 예전엔 폭을 보지 않고 늘 10 칸으로 잘라, LONG 덱의 세트 번호 · 접촉의 SSID 가 0 으로 읽히고 접촉을 고치면 카드가 깨졌다(2026-12-22).
// `inheritFw` — 제 `*KEYWORD` 가 없는 인클루드가 물려받을 주 덱 폭(0 이면 이 줄들이 정한다).
static int ct_deckWidth(const std::vector<std::string>& lines, int inheritFw) {
    return inheritFw > 0 && !KooRemapper::hasKeywordCard(lines) ? inheritFw : KooRemapper::deckFieldWidth(lines);
}
// 폭 접미사(`%` `+` `-`)와 꼬리글을 뗀 대문자 키워드 — 예전엔 `*SET_PART_LIST+` 의 종류가 「PART+」 로 남아 어느 접촉도 찾지 못했다.
static std::string ct_keyword(const std::string& line) {
    return KooRemapper::deckscan::kwBare(KooRemapper::deckscan::keywordToken(line));
}

// 형마다 Card 3 뒤에 오는 **필수 카드** — 매뉴얼 Vol_I *CONTACT 「Cards must appear in the exact order listed below」:
//   ID → MPP 1 → (MPP 2) → Card 1 · 2 · 3 → Card 4(형마다) → THRM 1(·2…) → ORFR 1-4 → 선택 카드 A, B, …
// Card 4 가 필요한 형(V66620-66640): AUTOMATIC_…_TIEBREAK · …_TIEBREAK_USER · …_COMPOSITE/LUBRICATION ·
// AUTOMATIC_SINGLE_SURFACE_TIED · …_TIED_WELD · CONSTRAINT_ · DRAWBEAD · ERODING_ · _INTERFERENCE · RIGID_ ·
// TIEBREAK_NODES_ · TIEBREAK_SURFACE_ · …_CONTRACTION_JOINT. 우리가 수를 확정할 수 있는 것은 AUTOMATIC_…_TIEBREAK
// (OPTION 에 따라 4.1a · 4.1b · 4.2b 가 붙는다)와 ERODING(1장)뿐이다 — 나머지는 known=false.
ct_CardSpec ct_cardSpec(const std::string& typeIn) {
    ct_CardSpec sp;
    const std::string t = kw_upper(typeIn);
    const bool tiebreak = ct_has(t, "TIEBREAK");
    if (tiebreak && ct_has(t, "TIEBREAK_USER")) {
        sp.known = false; sp.why = "TIEBREAK_USER 의 Card 4.x 수는 사용자 인자 수에 달려 있다";
    } else if (tiebreak && ct_starts(t, "AUTOMATIC_")) {
        sp.card4 = 1; sp.tiebreakAuto = true; sp.damping = ct_has(t, "_DAMPING");
    } else if (tiebreak) {   // TIEBREAK_NODES_… · TIEBREAK_SURFACE_… — AUTOMATIC 과 Card 4 꼴이 다르다
        sp.known = false; sp.why = "TIEBREAK_NODES/SURFACE 의 Card 4 는 AUTOMATIC_…_TIEBREAK 와 꼴이 다르다";
    } else if (ct_starts(t, "ERODING_")) {
        sp.card4 = 1; sp.eroding = true;
    } else if (ct_has(t, "COMPOSITE") || ct_has(t, "LUBRICATION") || ct_has(t, "TIED_WELD") ||
               ct_starts(t, "AUTOMATIC_SINGLE_SURFACE_TIED") || ct_starts(t, "CONSTRAINT_") ||
               ct_has(t, "DRAWBEAD") || ct_has(t, "INTERFERENCE") || ct_starts(t, "RIGID_") ||
               ct_has(t, "CONTRACTION_JOINT")) {
        sp.known = false; sp.why = "이 형의 Card 4 꼴을 KooRemapper 가 모른다";
    }
    if (ct_has(t, "THERMAL_FRICTION")) {
        sp.known = false;
        sp.why = (sp.why.empty() ? "" : sp.why + " · ") + std::string("THERMAL_FRICTION 의 THRM 2.1 은 THRM 2 입력에 달려 있다");
    } else if (ct_has(t, "THERMAL")) {
        sp.thrm = 1;
    }
    if (ct_has(t, "ORTHO_FRICTION")) sp.orfr = 4;
    return sp;
}

std::vector<ContactDef> ct_parseContacts(const std::vector<std::string>& lines, int inheritFw) {
    std::vector<ContactDef> result;
    const int deckFw = ct_deckWidth(lines, inheritFw);
    int idx = 0;
    for (int i = 0; i < (int)lines.size(); ++i) {
        std::string tr = kw_trim(lines[i]);
        if (!KooRemapper::deckscan::isKeywordLine(lines[i])) continue;   // 1열 규칙(리더와 같다 — 들여 쓴 `*` 줄은 데이터 · 3차 6판)
        std::string up = ct_keyword(lines[i]);
        if (up.rfind("*CONTACT_", 0) != 0) continue;
        // Skip *CONTACT comment lines
        if (up.size() >= 2 && up[1] == '$') continue;

        ContactDef c;
        c.startLine = i;
        c.fullKeyword = tr;
        c.index = idx++;
        c.cw = kw_cardWidth(lines[i], deckFw);

        // Extract type: remove "*CONTACT_" prefix, then strip _TITLE/_ID suffix
        std::string typeStr = up.substr(9);  // after "*CONTACT_"
        c.hasTitle = false;
        // Check _TITLE suffix
        {
            size_t pos = typeStr.rfind("_TITLE");
            if (pos != std::string::npos && pos == typeStr.size() - 6) {
                c.hasTitle = true;
                typeStr = typeStr.substr(0, pos);
            }
        }
        // `_MPP`(OPTION5) — `_ID` 처럼 끝에도, 가운데(`_MPP_ORTHO_FRICTION`)에도 온다.
        {
            size_t pos = typeStr.rfind("_MPP");
            if (pos != std::string::npos && pos == typeStr.size() - 4) {
                c.hasMpp = true;
                typeStr = typeStr.substr(0, pos);
            } else if ((pos = typeStr.find("_MPP_")) != std::string::npos) {
                c.hasMpp = true;
                typeStr = typeStr.substr(0, pos) + typeStr.substr(pos + 4);
            }
        }
        // `_ID` 옵션. ⚠ 끝에만 오는 것이 아니다 — 매뉴얼 정규 철자에 `_ID_OFFSET`·`_ID_MPP`
        // 처럼 뒤에 다른 옵션이 더 붙는 형태가 있다. 끝만 보면 그 덱에서 ID 줄을 Card 1 로 읽어
        // 슬레이브/마스터와 마찰계수가 통째로 한 카드씩 밀린다.
        bool hasId = false;
        {
            size_t pos = typeStr.rfind("_ID");
            bool atEnd = (pos != std::string::npos && pos == typeStr.size() - 3);
            size_t mid = typeStr.find("_ID_");
            if (atEnd) {
                hasId = true;
                typeStr = typeStr.substr(0, pos);
            } else if (mid != std::string::npos) {
                hasId = true;
                typeStr = typeStr.substr(0, mid) + typeStr.substr(mid + 3);
            }
        }
        c.hasId = hasId;   // 쓰기 쪽이 이것을 봐야 한다 — 지역 변수로 두면 편집이 줄을 잘못 센다
        c.type = typeStr;

        // Collect data lines until next keyword
        int j = i + 1;
        while (j < (int)lines.size()) {
            if (KooRemapper::deckscan::isKeywordLine(lines[j])) break;   // 1열 규칙(리더와 같다 — 들여 쓴 `*` 줄은 데이터 · 3차 6판)
            ++j;
        }
        c.endLine = j;

        // 카드인 줄 — 주석(`$`)만 건너뛰고 **빈 줄은 카드로 센다**(매뉴얼: 「Optional Cards A … may be blank lines」).
        // ⚠ 예전엔 빈 줄도 건너뛰어 빈 Card B 뒤의 Card C 가 Card B 로 읽히고 그렇게 다시 쓰였다.
        std::vector<int> cardIdx;
        for (int k = i + 1; k < j; ++k) {
            const std::string kt = kw_trim(lines[k]);
            if (!kt.empty() && kt[0] == '$') continue;
            cardIdx.push_back(k);
        }
        size_t q = 0;
        auto next = [&]() -> int { return q < cardIdx.size() ? cardIdx[q++] : -1; };

        // ID 카드(`_ID`) · 제목 줄(`_TITLE` — 접촉에는 없는 옵션이지만 덱에서 만나면 한 줄로 읽는다)
        if (hasId || c.hasTitle) {
            c.idLine = next();
            if (c.idLine >= 0) {
                const std::string& dl = lines[c.idLine];
                const std::string dtr = kw_trim(dl);
                c.title = dtr;   // 되쓰기용 — 줄 전체(CID+제목)
                if (hasId) {
                    // 보고용으로 칸을 가른다 — CID 1~10칸 · 제목 11~80칸(LONG 은 I20 · A160). 쉼표가 앞에 있으면 자유 형식이다.
                    const size_t cw = static_cast<size_t>(c.cw);
                    const size_t comma = dl.find(',');
                    const bool freeForm = comma != std::string::npos && comma < cw;
                    const std::string cidPart = freeForm ? dl.substr(0, comma) : dl.substr(0, std::min(cw, dl.size()));
                    const std::string ttlPart = freeForm ? dl.substr(comma + 1) : (dl.size() > cw ? dl.substr(cw) : std::string());
                    try { c.idCid = std::stoi(kw_trim(cidPart)); } catch (...) { c.idCid = 0; }
                    c.idTitle = kw_trim(ttlPart);
                }
            }
        }
        // MPP 1 · MPP 2 — MPP 2 는 첫 칸이 `&` 일 때만이다(V67202 「Otherwise, it is interpreted as Card 1」).
        if (c.hasMpp) {
            const int m1 = next();
            if (m1 >= 0) c.mppLines.push_back(m1);
            if (q < cardIdx.size()) {
                const std::string& l = lines[cardIdx[q]];
                if (!l.empty() && l[0] == '&') c.mppLines.push_back(next());
            }
        }
        for (int k = 0; k < 3; ++k) c.cardLine[k] = next();

        auto num = [](const std::vector<std::string>& toks, size_t k, double& dst) {
            if (k < toks.size()) KooRemapper::cards::leadReal(toks[k], dst);
        };
        auto inum = [](const std::vector<std::string>& toks, size_t k, int& dst) {
            if (k < toks.size()) try { dst = std::stoi(toks[k]); } catch (...) {}
        };
        if (c.cardLine[0] >= 0) {
            // Card 1: SSID MSID SSTYP MSTYP SBOXID MBOXID SPR MPR
            const auto toks = kw_tok10(lines[c.cardLine[0]], c.cw);
            inum(toks, 0, c.ssid);   inum(toks, 1, c.msid);   inum(toks, 2, c.sstyp);  inum(toks, 3, c.mstyp);
            inum(toks, 4, c.sboxid); inum(toks, 5, c.mboxid); inum(toks, 6, c.spr);    inum(toks, 7, c.mpr);
        }
        if (c.cardLine[1] >= 0) {
            // Card 2: FS FD DC VC VDC PENCHK BT DT
            const auto toks = kw_tok10(lines[c.cardLine[1]], c.cw);
            num(toks, 0, c.fs);  num(toks, 1, c.fd);  num(toks, 2, c.dc);  num(toks, 3, c.vc);
            num(toks, 4, c.vdc); inum(toks, 5, c.penchk); num(toks, 6, c.bt); num(toks, 7, c.dt);
        }
        if (c.cardLine[2] >= 0) {
            // Card 3: SFSA SFSB SAST SBST SFSAT SFSBT FSF VSF
            const auto toks = kw_tok10(lines[c.cardLine[2]], c.cw);
            num(toks, 0, c.sfsa);  num(toks, 1, c.sfsb);  num(toks, 2, c.sast); num(toks, 3, c.sbst);
            num(toks, 4, c.sfsat); num(toks, 5, c.sfsbt); num(toks, 6, c.fsf);  num(toks, 7, c.vsf);
        }

        // Card 4 · THRM · ORFR — 형이 요구하는 필수 카드(선택 카드보다 **앞**). 수를 모르면 선택 카드 자리도 모른다.
        const ct_CardSpec spec = ct_cardSpec(c.type);
        c.layoutKnown = spec.known;
        c.layoutWhy = spec.why;
        int nCard4 = spec.card4;
        if (spec.tiebreakAuto && q < cardIdx.size()) {
            // OPTION 에 따라 카드가 붙는다 — DAMPING 이면서 ±9 · ±11 이면 4.1a, 13 · 14 면 4.1b · 4.2b(V68155-68230)
            const auto toks = kw_tok10(lines[cardIdx[q]], c.cw);
            int opt = 0;
            inum(toks, 0, opt);
            if (spec.damping && (opt == 9 || opt == -9 || opt == 11 || opt == -11)) nCard4 += 1;
            if (opt == 13 || opt == 14) nCard4 += 2;
        }
        for (int k = 0; k < nCard4; ++k) { const int ln = next(); if (ln < 0) break; c.card4Lines.push_back(ln); }
        if (!c.card4Lines.empty()) {
            const auto toks = kw_tok10(lines[c.card4Lines[0]], c.cw);
            if (spec.tiebreakAuto) {
                // Card 4: OPTION NFLS SFLS PARAM ERATEN ERATES CT2CN CN
                c.hasTiebreak = true;
                inum(toks, 0, c.tbOption); num(toks, 1, c.tbNfls); num(toks, 2, c.tbSfls); num(toks, 3, c.tbParam);
                num(toks, 4, c.tbEraten);  num(toks, 5, c.tbErates); num(toks, 6, c.tbCt2cn);
            } else if (spec.eroding) {
                c.hasEroding = true;
            }
        }
        for (int k = 0; k < spec.thrm; ++k) { const int ln = next(); if (ln < 0) break; c.thrmLines.push_back(ln); }
        if (!c.thrmLines.empty()) {
            // THRM 1: K FRAD H0 LMIN LMAX FTOSA BC_FLG ALGO
            const auto toks = kw_tok10(lines[c.thrmLines[0]], c.cw);
            c.hasThermal = true;
            num(toks, 0, c.thK);    num(toks, 1, c.thFrad);  num(toks, 2, c.thH0); num(toks, 3, c.thLmin);
            num(toks, 4, c.thLmax); num(toks, 5, c.thFtosa); inum(toks, 6, c.thBcflag); inum(toks, 7, c.thAlgo);
        }
        for (int k = 0; k < spec.orfr; ++k) { const int ln = next(); if (ln < 0) break; c.orfrLines.push_back(ln); }

        // 선택 카드 A, B, … — 자리를 모르면(필수 카드 수 미확정) 읽지 않는다(Card 4 를 Card A 로 읽으면 안 된다).
        if (c.layoutKnown) {
            int cardNum = 0;
            while (q < cardIdx.size()) {
                const int ln = next();
                c.optLines.push_back(ln);
                const std::string& dl = lines[ln];
                const auto toks = kw_tok10(dl, c.cw);
                c.optionalCards.push_back(dl);
                switch (cardNum) {
                case 0:   // Card A: SOFT SOFSCL LCIDAB MAXPAR SBOPT DEPTH BSORT FRCFRQ
                    c.hasCardA = true;
                    inum(toks, 0, c.soft);  num(toks, 1, c.sofscl); inum(toks, 2, c.lcidab); num(toks, 3, c.maxpar);
                    inum(toks, 4, c.sbopt); inum(toks, 5, c.depth); inum(toks, 6, c.bsort);  inum(toks, 7, c.frcfrq);
                    break;
                case 1:   // Card B: PENMAX THKOPT SHLTHK SNLOG ISYM I2D3D SLDTHK SLDSTF
                    c.hasCardB = true;
                    num(toks, 0, c.penmax); inum(toks, 1, c.thkopt); inum(toks, 2, c.shlthk); inum(toks, 3, c.snlog);
                    inum(toks, 4, c.isym);  inum(toks, 5, c.i2d3d);  num(toks, 6, c.sldthk);  num(toks, 7, c.sldstf);
                    break;
                case 2:   // Card C: IGAP IGNORE DPRFAC DTSTIF EDGEK (공란) FLANGL CID_RCF
                    // ⚠ 6열은 공란이고 FLANGL 이 7열 · CID_RCF 가 8열이다(PDF 1210쪽 표). 예전엔 6 · 7열로 읽고 써서
                    //   FLANGL 을 잃고 그 값을 CID_RCF 로 읽었다.
                    c.hasCardC = true;
                    inum(toks, 0, c.igap);  inum(toks, 1, c.ignore_); num(toks, 2, c.dprfac); num(toks, 3, c.dtstif);
                    num(toks, 4, c.edgek);  num(toks, 6, c.flangl);   inum(toks, 7, c.cid_rcf);
                    break;
                case 3:   // Card D: Q2TRI DTPCHK SFNBR FNLSCL DNLSCL TCSO TIEDID SHLEDG
                    c.hasCardD = true;
                    inum(toks, 0, c.q2tri); num(toks, 1, c.dtpchk); num(toks, 2, c.sfnbr);  num(toks, 3, c.fnlscl);
                    num(toks, 4, c.dnlscl); inum(toks, 5, c.tcso);  inum(toks, 6, c.tiedid); inum(toks, 7, c.shledg);
                    break;
                case 4:   // Card E: SHAREC CPARM8 IPBACK SRNDE FRICSF ICOR FTORQ REGION
                    c.hasCardE = true;
                    inum(toks, 0, c.sharec); inum(toks, 1, c.cparm8); inum(toks, 2, c.ipback); inum(toks, 3, c.srnde);
                    num(toks, 4, c.fricsf);  inum(toks, 5, c.icor);   inum(toks, 6, c.ftorq);  inum(toks, 7, c.region);
                    break;
                case 5:   // Card F: PSTIFF IGNROFF (공란) FSTOL 2DBINR SSFTYP SWTPR TETFAC
                    c.hasCardF = true;
                    inum(toks, 0, c.pstiff); inum(toks, 1, c.ignroff); num(toks, 3, c.fstol); inum(toks, 4, c.d2binr);
                    inum(toks, 5, c.ssftyp); inum(toks, 6, c.swtpr);   num(toks, 7, c.tetfac);
                    break;
                case 6:   // Card G: (공란) SHLOFF
                    c.hasCardG = true;
                    num(toks, 1, c.shloff);
                    break;
                default:  // Card G 너머 — 원문만 든다
                    break;
                }
                cardNum++;
            }
        }
        result.push_back(c);
        i = j - 1;  // advance outer loop
    }
    return result;
}

// Parse all *SET_* blocks from rawLines
std::vector<SetDef> ct_parseSets(const std::vector<std::string>& lines, int inheritFw) {
    std::vector<SetDef> result;
    const int deckFw = ct_deckWidth(lines, inheritFw);
    for (int i = 0; i < (int)lines.size(); ++i) {
        if (!KooRemapper::deckscan::isKeywordLine(lines[i])) continue;   // 1열 규칙(리더와 같다 — 들여 쓴 `*` 줄은 데이터 · 3차 6판)
        std::string up = ct_keyword(lines[i]);
        if (up.rfind("*SET_", 0) != 0) continue;
        const int cw = kw_cardWidth(lines[i], deckFw);

        SetDef s;
        s.startLine = i;

        // `*SET_<종류>[_LIST][_방언…][_TITLE]` — 방언을 **버리지 않고 기록한다**.
        //
        // ⚠ 예전에는 `_LIST` 를 찾아 **그 앞만** 남겼다. 그러면 매뉴얼 정규 철자
        //    `*SET_PART_LIST_GENERATE` 에서 방언이 통째로 사라져 `type` 이 "PART" 가 되고,
        //    범위쌍 `1 5` 가 **파트 1 과 5** 로 읽혔다. 그 값을 소비자가 그대로 쓴다
        //    (`resolvePids`·`mm_resolveSide`·`opt_contactInvolvesPid`) — 조용한 오답이다.
        //    실측: `*SET_PART_LIST_GENERATE 7 / 1 5` → `SET_PART 7: 2 entries [1, 5]`, rc=0.
        std::string rest = up.substr(5);  // after "*SET_"
        s.hasTitle = (rest.find("_TITLE") != std::string::npos);
        if (s.hasTitle) rest = rest.substr(0, rest.find("_TITLE"));
        {
            size_t pos = rest.find("_LIST");
            if (pos != std::string::npos) rest = rest.substr(0, pos) + rest.substr(pos + 5);
        }
        // 꼬리에서 아는 방언을 벗긴다. **꼬리에만** 맞추므로 목록 순서는 상관없다
        // (`_GENERATE` 가 `PART_GENERATE_INCREMENT` 의 꼬리에는 안 맞는다 — 돌연변이로 확인).
        // 여러 번 도는 이유는 `_COLLECT` 가 다른 방언과 겹쳐 붙기 때문이다
        // (매뉴얼이 `*SET_PART_LIST_GENERATE_COLLECT` 오류 함정을 언급한다).
        static const char* const kDialects[] = {
            "_GENERATE_INCREMENT", "_GENERATE", "_GENERAL", "_ADD", "_INTERSECT",
            "_COLUMN", "_COLLECT",
            // `*SET_NODE_ADD_ADVANCED` — 떼지 않으면 종류가 "NODE_ADD_ADVANCED" 로 남아 어느 소비자도
            // 노드 세트로 알아보지 못한다. 떼어 두면 종류는 NODE · 멤버는 미확정(정본 해석기가 말한다).
            "_ADVANCED",
        };
        for (bool peeled = true; peeled;) {
            peeled = false;
            for (const char* d : kDialects) {
                const size_t dl = std::strlen(d);
                if (rest.size() > dl && rest.compare(rest.size() - dl, dl, d) == 0) {
                    const std::string name(d + 1);
                    s.dialect = s.dialect.empty() ? name : (name + "_" + s.dialect);
                    rest = rest.substr(0, rest.size() - dl);
                    peeled = true;
                    break;
                }
            }
        }
        s.type = rest;  // "SEGMENT", "NODE", "PART", "SHELL", "SOLID"
        // 멤버가 개체 ID 가 **아닌** 방언 — `_ADD`·`_INTERSECT` 는 세트 ID, `_GENERAL` 은 옵션
        // 코드, `_COLUMN` 은 첫 칸만 ID 고 뒤는 자료다. 뜻을 확정하지 못한다고 말하고 비워 둔다.
        {
            const std::string& dl = s.dialect;
            if (dl.find("ADD") != std::string::npos || dl.find("INTERSECT") != std::string::npos ||
                dl.find("GENERAL") != std::string::npos || dl.find("COLUMN") != std::string::npos)
                s.membersKnown = false;
        }

        // 멤버 카드의 꼴 — `_COLLECT` 는 「같은 번호의 정의를 합친다」 는 표지일 뿐이라 앞 방언이 정한다. 예전엔 `_GENERATE_COLLECT` 의
        // 범위쌍을 멤버 목록으로 읽었다(`1 5` 가 파트 1 과 5 — 2026-12-22)
        std::string form = s.dialect;
        if (const size_t p = form.rfind("COLLECT"); p != std::string::npos && p + 7 == form.size()) form.resize(p > 0 ? p - 1 : 0);

        // Collect data lines
        int j = i + 1;
        while (j < (int)lines.size()) {
            if (KooRemapper::deckscan::isKeywordLine(lines[j])) break;   // 1열 규칙(리더와 같다 — 들여 쓴 `*` 줄은 데이터 · 3차 6판)
            ++j;
        }
        s.endLine = j;

        // Parse data
        bool titleRead = !s.hasTitle;
        bool headerRead = false;

        for (int k = i + 1; k < j; ++k) {
            std::string dtr = kw_trim(lines[k]);
            if (!dtr.empty() && dtr[0] == '$') continue;

            // 제목 줄은 비어 있어도 제목이다 — 빈 줄부터 건너뛰면 SID 줄이 제목으로 · 첫 멤버가 SID 로 읽힌다(2026-12-22)
            if (!titleRead) {
                s.title = dtr;
                titleRead = true;
                continue;
            }
            if (dtr.empty()) continue;

            auto toks = kw_tok10(lines[k], cw);

            if (!headerRead) {
                // Header line: SID [DA1 DA2 DA3 DA4] [SOLVER]
                if (!toks.empty()) try { s.id = std::stoi(toks[0]); } catch(...){}
                if (s.type == "SEGMENT") {
                    if (toks.size() >= 2) KooRemapper::cards::leadReal(toks[1], s.da1);
                    if (toks.size() >= 3) KooRemapper::cards::leadReal(toks[2], s.da2);
                    if (toks.size() >= 4) KooRemapper::cards::leadReal(toks[3], s.da3);
                    if (toks.size() >= 5) KooRemapper::cards::leadReal(toks[4], s.da4);
                }
                headerRead = true;
                s.headerLine = k;
                continue;
            }

            // Data lines
            if (!s.membersKnown) {
                // 뜻을 확정하지 못한 방언 — 개체 ID 칸(`ids`·`segments`)에는 넣지 않는다(채우면 소비자가
                // 개체로 쓴다). `_ADD`·`_INTERSECT` 의 멤버는 **세트 ID** 라 `memberSets` 에 따로 들고,
                // 푸는 일은 정본 해석기(`set_members.h`)가 한다. `_GENERAL`·`_COLUMN`·`_ADVANCED` 는 읽지 않는다.
                // ⚠ SEGMENT 보다 **먼저** 걸러야 한다 — 예전엔 SEGMENT 분기가 앞이라 `*SET_SEGMENT_ADD` 의
                //   세트 ID 가 세그먼트의 절점 번호로 읽혔다(재현: 접촉 파트쌍 (1,3) 이 (2,3) 으로 나왔다).
                const std::string& dl = s.dialect;
                if ((dl.find("ADD") != std::string::npos || dl.find("INTERSECT") != std::string::npos) &&
                    dl.find("ADVANCED") == std::string::npos) {
                    for (const auto& t : toks) {
                        if (t.empty()) continue;
                        try {
                            int v = std::stoi(t);
                            if (v != 0) s.memberSets.push_back(v);
                        } catch(...){}
                    }
                }
            } else if (s.type == "SEGMENT") {
                // N1 N2 N3 N4 [A1 A2 A3 A4]
                std::array<int,4> seg = {0,0,0,0};
                for (int f = 0; f < 4 && f < (int)toks.size(); ++f) {
                    try { seg[f] = std::stoi(toks[f]); } catch(...){}
                }
                if (seg[0] != 0) s.segments.push_back(seg);
            } else if (form == "GENERATE") {
                // Card 2b: B1BEG B1END B2BEG B2END … — 한 줄에 **범위쌍 4개**(Vol_I `*SET`).
                // 펼치지 않고 범위로 들고 있는 이유는 `SetDef::ranges` 주석에 있다.
                for (size_t f = 0; f < toks.size(); f += 2) {
                    int b = 0, e = 0;
                    try { b = std::stoi(toks[f]); } catch(...){ continue; }
                    // END 칸이 비었거나 아예 없으면 홑개다(줄이 홀수 칸으로 끝나기도 한다).
                    if (f + 1 < toks.size()) { try { e = std::stoi(toks[f + 1]); } catch(...){ e = 0; } }
                    if (b <= 0) continue;
                    s.ranges.push_back({b, (e < b ? b : e), 1});
                }
            } else if (form == "GENERATE_INCREMENT") {
                // Card 2c: BBEG BEND INCR — 한 줄에 범위 하나다.
                int b = 0, e = 0, inc = 1;
                try { b = std::stoi(toks[0]); } catch(...){ continue; }
                if (toks.size() >= 2) try { e = std::stoi(toks[1]); } catch(...){ e = 0; }
                if (toks.size() >= 3) try { inc = std::stoi(toks[2]); } catch(...){ inc = 1; }
                if (inc <= 0) inc = 1;
                if (b <= 0) continue;
                s.ranges.push_back({b, (e < b ? b : e), inc});
            } else {
                // Up to 8 IDs per line
                for (const auto& t : toks) {
                    if (t.empty()) continue;
                    try {
                        int v = std::stoi(t);
                        if (v != 0) s.ids.push_back(v);
                    } catch(...){}
                }
            }
        }
        result.push_back(s);
        i = j - 1;
    }
    return result;
}

// `_GENERATE` 범위를 **덱에 정의된 ID** 로 좁혀 `ids` 를 채운다. 파싱한 직후 한 번 부른다.
//
// ⚠ 이것을 부르지 않으면 `_GENERATE` 세트의 `ids` 는 **빈 채로 남는다.** 그것이 의도다 —
// 범위를 그대로 펼쳐 넘기면 소비자가 없는 파트를 진짜처럼 쓴다(`mm_resolveSide` 는 존재
// 여부를 걸러 주지 않는다). 못 좁히면 닫히는 쪽으로 실패한다.
//
// 지금 좁힐 수 있는 종류는 **PART 와 NODE** 다. 요소 종류(SHELL/SOLID/TSHELL/BEAM)는 ID
// 네임스페이스가 종류별로 갈려 `Mesh` 의 한 통짜 요소 map 으로는 정확히 좁힐 수 없다 —
// 그때는 확정하지 못했다고 말한다(넘겨짚어 펼치는 것보다 낫다).
void ct_resolveSetRanges(std::vector<SetDef>& sets, const KooRemapper::Mesh& mesh) {
    std::vector<int> parts, nodes;
    {
        std::set<int> defined;   // 리더가 파트로 담지 않는 옵션 꼴(*PART_CONTACT …)도 요소가 있으면 정의된 파트다
        for (const auto& [pid, p] : mesh.getParts()) { (void)p; defined.insert(pid); }
        for (const auto& [eid, e] : mesh.getElements()) { (void)eid; defined.insert(e.partId); }
        parts.assign(defined.begin(), defined.end());
    }
    for (const auto& [nid, n] : mesh.getNodes()) { (void)n; nodes.push_back(nid); }

    for (auto& s : sets) {
        if (s.ranges.empty()) continue;
        const std::vector<int>* def = (s.type == "PART") ? &parts
                                    : (s.type == "NODE") ? &nodes : nullptr;
        if (!def) { s.membersKnown = false; continue; }
        // 범위마다 정렬된 정의 목록에서 구간을 찾아 표시하고, 정의 차례로 한 번에 낸다(겹친 범위도 한 번). 예전엔 ID 마다 자라는 멤버
        // 목록을 처음부터 뒤져 제곱으로 늘었다 — 절점 30 만 개 범위에 9 초(2026-12-22)
        std::vector<char> hit(def->size(), 0);
        for (const auto& [beg, end, inc] : s.ranges) {
            const auto from = std::lower_bound(def->begin(), def->end(), beg);
            const auto to = std::upper_bound(from, def->end(), end);
            for (auto it = from; it != to; ++it)
                if (inc <= 1 || (*it - beg) % inc == 0) hit[it - def->begin()] = 1;
        }
        for (size_t k = 0; k < hit.size(); ++k)
            if (hit[k]) s.ids.push_back((*def)[k]);
        s.rangesResolved = true;
    }
}

// Find max Set ID across all SET_* keywords
int ct_findMaxSetId(const std::vector<SetDef>& sets) {
    int maxId = 0;
    for (const auto& s : sets) if (s.id > maxId) maxId = s.id;
    return maxId;
}

// 덱에 이미 있는 `*CONTACT_*_ID` 카드의 CID 최대값. 새 접촉의 CID 를 그 위로 발행한다 —
// 같은 CID 가 둘이면 LS-DYNA 가 키워드 단계에서 멈춘다(이 리포의 ID 규율: 발행 전에 최대값을 본다).
int ct_findMaxContactId(const std::vector<std::string>& lines, int inheritFw) {
    int maxId = 0;
    const int deckFw = ct_deckWidth(lines, inheritFw);
    for (size_t i = 0; i < lines.size(); ++i) {
        if (!KooRemapper::deckscan::isKeywordLine(lines[i])) continue;   // 1열 규칙(리더와 같다 — 들여 쓴 `*` 줄은 데이터 · 3차 6판)
        const std::string up = ct_keyword(lines[i]);
        if (up.compare(0, 9, "*CONTACT_") != 0) continue;
        const bool hasId = (up.size() >= 3 && up.compare(up.size() - 3, 3, "_ID") == 0)
                           || up.find("_ID_") != std::string::npos;
        if (!hasId) continue;
        // 첫 비주석 데이터 줄의 첫 칸(10 · LONG 20)이 CID 다.
        for (size_t j = i + 1; j < lines.size(); ++j) {
            const std::string d = kw_trim(lines[j]);
            if (d.empty() || d[0] == '$') continue;
            if (KooRemapper::deckscan::isKeywordLine(lines[j])) break;   // 1열 규칙(리더와 같다 — 들여 쓴 `*` 줄은 데이터 · 3차 6판)
            auto toks = kw_tok10(lines[j], kw_cardWidth(lines[i], deckFw));
            if (!toks.empty()) {
                try { int v = std::stoi(kw_trim(toks[0])); if (v > maxId) maxId = v; }
                catch (...) { /* CID 칸이 숫자가 아니면 건너뛴다 */ }
            }
            break;
        }
    }
    return maxId;
}

// Extract outer surface from solid/shell elements of given PIDs
// 솔리드 둘이 나눠 가진 면은 안쪽 면이라 뺀다. 셸은 안쪽을 만들지 않는다 — 솔리드의 면에 입힌 셸 · 겹쳐 놓은 셸은 한 장으로 남긴다(2026-12-28 — 전엔 파트마다 뽑은
// 면을 세어 두 번 나오면 뺐다. 솔리드와 거기 입힌 셸을 한쪽에 묶으면 입힌 자리의 면이 솔리드 것도 셸 것도 다 없어져, 그 자리의 접촉이 비었다 · rc 0)
std::vector<std::array<int,4>> ct_extractSurface(
        const KooRemapper::Mesh& mesh, const std::vector<int>& pids) {
    using namespace KooRemapper;
    const std::set<int> want(pids.begin(), pids.end());
    struct Seen { int solids = 0; std::array<int,4> winding{}; };   // 그 면을 가진 솔리드의 수 · 꼭짓점 차례(솔리드의 것이 앞선다)
    std::map<std::array<int,4>, Seen> faceMap;
    for (const auto& [eid, elem] : mesh.getElements()) {
        if (!want.count(elem.partId)) continue;
        const bool shell = elem.type == ElementType::QUAD4;
        for (int fi : elem.getValidFaceIndices()) {
            auto fn = elem.getFaceNodeIds(fi);
            std::array<int,4> winding = {fn[0], fn[1], fn[2], fn[3]};
            // 열쇠는 겹친 꼭짓점을 걷은 꼴(topo::faceKey · 12-19) — 정렬만 하면 맞닿은 두 사면체 · 쐐기의 삼각 면이 다른 면이 돼 안쪽 면이 겉면으로 세어졌다
            const std::array<int,4> key = topo::faceKey({winding[0], winding[1], winding[2], winding[3] ? winding[3] : winding[2]});
            Seen& seen = faceMap.try_emplace(key, Seen{0, winding}).first->second;
            if (!shell && ++seen.solids == 1) seen.winding = winding;
        }
    }
    std::vector<std::array<int,4>> faces;
    for (const auto& [key, seen] : faceMap)
        if (seen.solids < 2) faces.push_back(seen.winding);
    return faces;
}

std::vector<std::array<int,4>> ct_extractSurface(const KooRemapper::Mesh& mesh, int pid) {
    return ct_extractSurface(mesh, std::vector<int>{pid});
}

// ============================================================
// Module B: Core Detection — Spatial Hash Grid Algorithm
// ============================================================

// ---- B-1. Data structures ----

struct ct_FaceInfo {
    std::array<int, 4> nodeIds;
    Vector3D verts[4];       // cached vertex positions
    Vector3D centroid;
    Vector3D normal;         // unit normal (direction NOT guaranteed outward)
    double area;
    double radius;           // max distance from centroid to any vertex
    Vector3D lo, hi;         // 꼭짓점을 감싼 상자
    double slack;            // 좌표의 반올림(유효숫자 일곱 자리) — 허용과 꼭 같은 틈이 빠지지 않게 허용에 더한다
    int nVerts;              // 3 (tri) or 4 (quad)
    int pid;                 // owning part ID
    int sourceIndex;         // index in original faces vector
    bool closed;             // 이 면이 든 겉면이 닫혔다(솔리드 · 닫힌 셸) — 열린 변이 있는 판은 아니다
    bool inward;             // 닫힌 겉면인데 normal 이 안쪽을 본다
};

struct ct_CellKey {
    int ix, iy, iz;
    bool operator==(const ct_CellKey& o) const {
        return ix == o.ix && iy == o.iy && iz == o.iz;
    }
};

struct ct_CellKeyHash {
    size_t operator()(const ct_CellKey& k) const {
        size_t h = size_t(k.ix) * 73856093ULL;
        h ^= size_t(k.iy) * 19349663ULL;
        h ^= size_t(k.iz) * 83492791ULL;
        return h;
    }
};


static ct_CellKey ct_cellKey(const Vector3D& pos, double cellSize) {
    return { (int)std::floor(pos.x / cellSize),
             (int)std::floor(pos.y / cellSize),
             (int)std::floor(pos.z / cellSize) };
}

// 면마다 닫힌 겉면에 드는가(솔리드의 겉면은 늘 그렇다) — 면 한 장에만 있는 변을 가진 면을 더 없을 때까지 벗기고 남은 것이다. 한쪽에 열린 셸을 함께 담아도 솔리드의
// 겉면은 닫힌 것으로 남는다(2026-12-26 — 처음엔 한쪽 전체로 보아, 떨어진 셸 한 장이 섞이면 솔리드의 옆면이 다시 들었다)
// 0 열린 면 · 1 닫힌 겉면의 면 · -1 닫힌 겉면에 들었는데 감김의 법선이 안쪽을 본다(2026-12-28 — 옆면을 가르는 `ct_sideBySide` 는 두 면이 같은 쪽을 보는지 묻는다. 닫힌
//   셸은 어느 쪽으로 감아도 되어, 안쪽으로 감은 상자의 옆면은 상대의 옆면과 맞은쪽을 본다고 나와 접촉에 남았다). 이웃과 감김을 맞춘 겉면의 부피가 음수면 안쪽이다. 변을
//   셋 넘게 나누는 겉면과 다른 겉면 안에 든 겉면(속이 빈 솔리드의 안벽일 수 있다)은 적힌 대로 둔다
static std::vector<signed char> ct_closedFaces(const std::vector<std::array<int,4>>& faces, const KooRemapper::Mesh& mesh) {
    struct Edge { int uses = 0; size_t faces = 0; };         // 그 변을 쓰는 면의 수 · 면 번호의 xor(하나 남으면 그 면이다)
    std::unordered_map<unsigned long long, Edge> edges;
    auto each = [&](size_t i, auto&& fn) {                   // fn(변, 작은 번호에서 큰 번호로 도는가)
        const auto& f = faces[i];
        const int n = (f[3] == f[2] || f[3] == 0) ? 3 : 4;
        for (int k = 0; k < n; ++k) {
            const int p = f[k], q = f[(k + 1) % n];
            if (p != q) fn(edges[(unsigned long long)(unsigned)std::min(p, q) << 32 | (unsigned)std::max(p, q)], p < q);
        }
    };
    for (size_t i = 0; i < faces.size(); ++i) each(i, [&](Edge& e, bool) { ++e.uses; e.faces ^= i; });
    std::vector<signed char> closed(faces.size(), 1);
    std::vector<size_t> open;
    for (const auto& [key, e] : edges) if (e.uses == 1) open.push_back(e.faces);
    while (!open.empty()) {
        const size_t i = open.back();
        open.pop_back();
        if (!closed[i]) continue;
        closed[i] = 0;
        each(i, [&](Edge& e, bool) { --e.uses; e.faces ^= i; if (e.uses == 1) open.push_back(e.faces); });
    }
    struct Shell { std::vector<size_t> faces; Vector3D lo, hi; double volume = 0.0; bool whole = true; };
    std::vector<Shell> shells;
    std::vector<signed char> turn(faces.size(), 0);          // 겉면의 첫 면과 감김을 맞추는 부호
    for (size_t i0 = 0; i0 < faces.size(); ++i0) {
        if (!closed[i0] || turn[i0]) continue;
        Shell sh;
        sh.faces.push_back(i0);
        turn[i0] = 1;
        const auto* first = mesh.getNode(faces[i0][0]);
        sh.whole = first != nullptr;
        if (first) sh.lo = sh.hi = first->position;
        for (size_t q = 0; q < sh.faces.size(); ++q) {
            const size_t i = sh.faces[q];
            each(i, [&](Edge& e, bool up) {
                if (e.uses != 2) { sh.whole = false; return; }
                const size_t j = e.faces ^ i;
                bool along = false;                          // 이웃도 그 변을 같은 쪽으로 돈다 — 둘의 감김이 어긋났다
                each(j, [&](Edge& o, bool u) { if (&o == &e) along = u == up; });
                const signed char t = along ? -turn[i] : turn[i];
                if (!turn[j]) { turn[j] = t; sh.faces.push_back(j); }
                else if (turn[j] != t) sh.whole = false;
            });
            Vector3D v[4];
            const int n = (faces[i][3] == faces[i][2] || faces[i][3] == 0) ? 3 : 4;
            for (int k = 0; k < n && sh.whole; ++k) {
                const auto* nd = mesh.getNode(faces[i][k]);
                if (!nd) { sh.whole = false; break; }
                v[k] = nd->position - first->position;
                sh.lo = Vector3D(std::min(sh.lo.x, nd->position.x), std::min(sh.lo.y, nd->position.y), std::min(sh.lo.z, nd->position.z));
                sh.hi = Vector3D(std::max(sh.hi.x, nd->position.x), std::max(sh.hi.y, nd->position.y), std::max(sh.hi.z, nd->position.z));
            }
            for (int k = 2; k < n; ++k) sh.volume += turn[i] * v[0].dot(v[k - 1].cross(v[k]));
        }
        shells.push_back(std::move(sh));
    }
    auto holds = [](const Shell& a, const Shell& b) {
        return a.lo.x <= b.lo.x && a.lo.y <= b.lo.y && a.lo.z <= b.lo.z && a.hi.x >= b.hi.x && a.hi.y >= b.hi.y && a.hi.z >= b.hi.z;
    };
    for (const Shell& sh : shells) {
        if (!sh.whole || std::none_of(sh.faces.begin(), sh.faces.end(), [&](size_t i) { return (turn[i] > 0) != (sh.volume > 0); })) continue;
        if (std::any_of(shells.begin(), shells.end(), [&](const Shell& o) { return &o != &sh && holds(o, sh); })) continue;
        for (size_t i : sh.faces) closed[i] = sh.volume > 0 ? turn[i] : -turn[i];
    }
    return closed;
}

static std::vector<ct_FaceInfo> ct_buildFaceInfo(
        const std::vector<std::array<int,4>>& faces,
        const KooRemapper::Mesh& mesh,
        int pid) {
    using namespace KooRemapper;
    std::vector<ct_FaceInfo> info;
    info.reserve(faces.size());
    const std::vector<signed char> closed = ct_closedFaces(faces, mesh);
    for (int idx = 0; idx < (int)faces.size(); ++idx) {
        ct_FaceInfo fi;
        fi.nodeIds = faces[idx];
        fi.pid = pid;
        fi.sourceIndex = idx;
        fi.closed = closed[(size_t)idx] != 0;
        fi.inward = closed[(size_t)idx] < 0;

        // Detect triangle (TET4 degenerate quad)
        bool isTri = (faces[idx][3] == faces[idx][2] ||
                      faces[idx][3] == 0);
        fi.nVerts = isTri ? 3 : 4;

        // Cache vertex positions
        bool valid = true;
        for (int k = 0; k < fi.nVerts; ++k) {
            const auto* nd = mesh.getNode(faces[idx][k]);
            if (!nd) { valid = false; break; }
            fi.verts[k] = nd->position;
        }
        if (!valid) continue;
        if (isTri) fi.verts[3] = fi.verts[2]; // fill 4th slot

        // Centroid
        fi.centroid = Vector3D(0, 0, 0);
        for (int k = 0; k < fi.nVerts; ++k) fi.centroid = fi.centroid + fi.verts[k];
        fi.centroid = fi.centroid * (1.0 / fi.nVerts);

        // Normal
        Vector3D n;
        if (isTri) {
            Vector3D v1 = fi.verts[1] - fi.verts[0];
            Vector3D v2 = fi.verts[2] - fi.verts[0];
            n = v1.cross(v2);
        } else {
            Vector3D d1 = fi.verts[2] - fi.verts[0];
            Vector3D d2 = fi.verts[3] - fi.verts[1];
            n = d1.cross(d2);
        }
        fi.area = n.magnitude() * 0.5;
        if (fi.area < 1e-20) continue; // skip degenerate face
        fi.normal = n.normalized();

        // Radius: max distance from centroid to any vertex
        fi.radius = 0;
        fi.lo = fi.hi = fi.verts[0];
        for (int k = 0; k < fi.nVerts; ++k) {
            const Vector3D& v = fi.verts[k];
            double r = v.distanceTo(fi.centroid);
            if (r > fi.radius) fi.radius = r;
            fi.lo = Vector3D(std::min(fi.lo.x, v.x), std::min(fi.lo.y, v.y), std::min(fi.lo.z, v.z));
            fi.hi = Vector3D(std::max(fi.hi.x, v.x), std::max(fi.hi.y, v.y), std::max(fi.hi.z, v.z));
        }
        fi.slack = 1e-7 * std::max({-fi.lo.x, -fi.lo.y, -fi.lo.z, fi.hi.x, fi.hi.y, fi.hi.z});   // 가장 큰 |좌표|

        info.push_back(fi);
    }
    return info;
}

using ct_FaceRefs = std::vector<const ct_FaceInfo*>;

// 면을 크기로 나눠 담은 층 — 반지름이 두 배가 될 때마다 한 층이고, 칸은 그 층의 가장 큰 면을 품는다. 파트마다 한 번 지어 여러 번 묻는다
// (2026-12-28 — 닿은 파트 쌍마다 상대 파트의 칸을 다시 지어, 부품 324 개가 얹힌 판에서 여덟 배 느렸다. 칸이 하나면 큰 면 한 장이 섞여도 작은 면이 모두 한 칸에 몰렸다)
struct ct_Grid {
    struct Level {
        ct_FaceRefs faces;
        double widest = 0.0, slack = 0.0, cell = 0.0;        // 가장 큰 반지름 · 가장 큰 여유 · 칸의 크기(빠르기만 정한다)
        mutable std::unordered_map<ct_CellKey, ct_FaceRefs, ct_CellKeyHash> cells;   // 처음 물을 때 짓는다
        template <class Fn>
        void each(const ct_FaceInfo& f, double by, Fn&& at) const {
            const Vector3D r(by, by, by);
            const ct_CellKey lo = ct_cellKey(f.lo - r, cell), hi = ct_cellKey(f.hi + r, cell);
            for (int ix = lo.ix; ix <= hi.ix; ++ix)
                for (int iy = lo.iy; iy <= hi.iy; ++iy)
                    for (int iz = lo.iz; iz <= hi.iz; ++iz) at(ct_CellKey{ix, iy, iz});
        }
    };
    std::map<int, Level> levels;
    ct_Grid(const ct_FaceRefs& faces, double gapTol) {
        double slack = 0.0;
        for (const ct_FaceInfo* f : faces) {
            Level& level = levels[std::ilogb(f->radius)];
            level.faces.push_back(f);
            level.widest = std::max(level.widest, f->radius);
            level.slack = std::max(level.slack, f->slack);
            slack = std::max(slack, f->slack);
        }
        for (auto& [size, level] : levels) level.cell = std::max({level.widest * 2.0, gapTol * 2.0, slack * 10.0, 1e-10});   // 칸 번호가 정수를 넘지 않게
    }
};

// 상자가 허용 + reach·(두 반지름의 합) 안으로 다가선 두 면을 fn 에 넘긴다(칸을 여럿 덮는 면은 같은 짝을 거듭 넘긴다) — 닿은 두 면은 거리가 허용 안이라 하나도 빠지지 않는다
// (2026-12-28 — 전엔 칸이 이웃한 짝을 모두 넘겨 답이 칸의 크기에 달렸다. 단독은 덱 전체의 평균, assemble 은 두 파트의 평균이라 요소 크기가 크게 다른 덱에서
// 두 길이 고른 면이 달랐고, 허용보다 멀리 떨어진 면이 들었다)
template <class Fn>
static void ct_eachNear(const ct_Grid& A, const ct_Grid& B, double gapTol, Fn&& fn, double reach = 0.0) {
    auto test = [&](const ct_FaceInfo& a, const ct_FaceInfo& b) {
        const double near = gapTol + a.slack + b.slack + reach * (a.radius + b.radius);
        if (a.lo.x - near <= b.hi.x && b.lo.x - near <= a.hi.x && a.lo.y - near <= b.hi.y && b.lo.y - near <= a.hi.y &&
            a.lo.z - near <= b.hi.z && b.lo.z - near <= a.hi.z) fn(a, b);
    };
    for (const auto& [sizeA, a] : A.levels)
        for (const auto& [sizeB, b] : B.levels) {
            const double by = gapTol + a.slack + b.slack + reach * (a.widest + b.widest);
            auto visits = [&](const ct_Grid::Level& from, const ct_Grid::Level& into) {   // from 의 면으로 into 의 칸을 물을 때 들르는 칸
                return from.faces.size() * std::pow((from.widest + by) * 2.0 / into.cell + 1.0, 3);
            };
            const bool turn = visits(b, a) < visits(a, b);
            const ct_Grid::Level &from = turn ? b : a, &into = turn ? a : b;
            auto pair = [&](const ct_FaceInfo* f, const ct_FaceInfo* g) { turn ? test(*g, *f) : test(*f, *g); };
            if (visits(from, into) > static_cast<double>(a.faces.size()) * b.faces.size()) {   // 칸이 면보다 많다 — 다 견준다
                for (const ct_FaceInfo* f : from.faces)
                    for (const ct_FaceInfo* g : into.faces) pair(f, g);
                continue;
            }
            if (into.cells.empty())
                for (const ct_FaceInfo* g : into.faces) into.each(*g, 0.0, [&](const ct_CellKey& c) { into.cells[c].push_back(g); });
            for (const ct_FaceInfo* f : from.faces)
                into.each(*f, by, [&](const ct_CellKey& c) {
                    if (const auto it = into.cells.find(c); it != into.cells.end())
                        for (const ct_FaceInfo* g : it->second) pair(f, g);
                });
        }
}

// ---- B-4. Narrow phase check (4-stage) ----

// 두 면의 가운데 방향으로 내려다본 겹친 넓이(면의 1 % 가 안 되면 0). gap 을 주면 겹친 자리에서 두 평면이 가장 가까운 거리도 적는다(엇갈려 지나가면 0)
static double ct_overlap(const ct_FaceInfo& a, const ct_FaceInfo& b, double* gap = nullptr) {
    const Vector3D n = (a.normal.dot(b.normal) > 0 ? b.normal + a.normal : b.normal - a.normal).normalized();   // b 의 감김 쪽
    std::vector<Vector3D> poly(a.verts, a.verts + a.nVerts);
    for (int k = 0; k < b.nVerts && !poly.empty(); ++k) {    // a 를 b 의 변마다 자른다
        const Vector3D in = n.cross(b.verts[(k + 1) % b.nVerts] - b.verts[k]);
        std::vector<Vector3D> cut;
        for (size_t i = 0; i < poly.size(); ++i) {
            const Vector3D& p = poly[i];
            const Vector3D& q = poly[(i + 1) % poly.size()];
            const double sp = (p - b.verts[k]).dot(in), sq = (q - b.verts[k]).dot(in);
            if (sp >= 0) cut.push_back(p);
            if ((sp >= 0) != (sq >= 0)) cut.push_back(p + (q - p) * (sp / (sp - sq)));
        }
        poly.swap(cut);
    }
    double area = 0;
    for (size_t i = 2; i < poly.size(); ++i) area += (poly[i - 1] - poly[0]).cross(poly[i] - poly[0]).dot(n) * 0.5;
    area = std::abs(area);
    if (area < 0.01 * std::min(a.area, b.area)) return 0.0;
    if (gap) {
        double lo = 0, hi = 0;
        for (size_t i = 0; i < poly.size(); ++i) {
            const double g = (b.centroid - poly[i]).dot(b.normal) / n.dot(b.normal);
            lo = i ? std::min(lo, g) : g;
            hi = i ? std::max(hi, g) : g;
        }
        *gap = lo <= 0 && hi >= 0 ? 0.0 : std::min(std::abs(lo), std::abs(hi));
    }
    return area;
}

// 맞닿은 자리의 둘레에서 이어지는 옆면끼리인가 — 같은 쪽을 보는 두 면이 겹치지 않고 변만 맞댄다. 서로 맞은쪽을 보는 면은 여기 들지 않는다(틈 · 기울기 · 엇갈린 메시와
// 상관없이 남는다). 열린 판은 끝끼리 맞댄 이음일 수 있어 가리지 않는다. 전엔 위아래로 쌓은 두 육면체의 옆면 넷까지 접촉 세트에 들었다(2026-12-26)
static bool ct_sideBySide(const ct_FaceInfo& a, const ct_FaceInfo& b) {
    if (!a.closed || !b.closed || (a.normal.dot(b.normal) <= 0 && a.inward == b.inward)) return false;   // 한쪽만 안쪽으로 감은 겉면이면 법선이 맞은쪽이어도 두 겉면은 같은 쪽을 본다
    return !(ct_overlap(a, b) > 0.0);
}

static bool ct_narrowPhaseCheck(
        const ct_FaceInfo& fA, const ct_FaceInfo& fB,
        double gapTol, double cosThresh, double& gapOut) {

    // Stage 1: centroid distance pre-filter
    double centDist = fA.centroid.distanceTo(fB.centroid);
    if (centDist > fA.radius + fB.radius + gapTol) return false;

    // Stage 2: normal parallelism (direction-agnostic via |dot|)
    double absDot = std::abs(fA.normal.dot(fB.normal));
    if (absDot < cosThresh) return false;
    if (ct_sideBySide(fA, fB)) return false;

    // Stage 3: vertex-to-plane projection (bilateral)
    // Check A's vertices against B's plane, and vice versa
    double minGap = std::numeric_limits<double>::max();

    // A → B plane
    for (int k = 0; k < fA.nVerts; ++k) {
        Vector3D diff = fA.verts[k] - fB.centroid;
        double gap_k = std::abs(diff.dot(fB.normal));
        // Check projected point is within face B's extent
        Vector3D projPt = fA.verts[k] - fB.normal * diff.dot(fB.normal);
        double projDist = projPt.distanceTo(fB.centroid);
        if (projDist < fB.radius + gapTol) {
            if (gap_k < minGap) minGap = gap_k;
        }
    }
    // B → A plane
    for (int k = 0; k < fB.nVerts; ++k) {
        Vector3D diff = fB.verts[k] - fA.centroid;
        double gap_k = std::abs(diff.dot(fA.normal));
        Vector3D projPt = fB.verts[k] - fA.normal * diff.dot(fA.normal);
        double projDist = projPt.distanceTo(fA.centroid);
        if (projDist < fA.radius + gapTol) {
            if (gap_k < minGap) minGap = gap_k;
        }
    }

    // 꼭짓점이 모두 허용보다 멀어도 두 면이 겹친 자리에서 닿을 수 있다 — 크기가 다른 기운 면은 서로의 한가운데를 지나간다(2026-12-28 — 전엔 말없이 빠졌다)
    // 허용과 꼭 같은 틈은 닿은 것이다 — 2.1 - 2.0 은 0.1 보다 조금 크게 나온다(2026-12-28 — 전엔 축에 나란한 판에서도 그 접촉이 말없이 빠졌다)
    const double within = gapTol + fA.slack + fB.slack;
    if (minGap > within && (!(ct_overlap(fA, fB, &minGap) > 0.0) || minGap > within)) return false;
    gapOut = minGap;
    return true;
}

// 허용 안에서 닿은 두 파트의 휜 자리 — 상대 파트의 면과 겹치고 어느 면의 넓힌 평면과 허용 안인데 틈이 허용을 조금 넘어 아직 고르지 않은(used 에 없는) 면을 fn 에 넘긴다
// (2026-12-28 — 감긴 층처럼 휜 두 겉면은 조각마다 틈이 달라, 허용을 넘은 조각만 빠져 세그먼트 세트에 구멍이 났다). 짝은 이미 고른 면이나 같은 꼴의 면을 먼저 쓴다
template <class Fn>
static void ct_eachAcross(const ct_Grid& A, const ct_Grid& B, double gapTol, double cosThresh, const std::unordered_set<const ct_FaceInfo*>& used, Fn&& fn) {
    struct Near { const ct_FaceInfo *a, *b; double gap; };
    std::vector<Near> near;                                  // 한쪽의 넓힌 평면이 허용 안인 두 면
    std::unordered_set<const ct_FaceInfo*> across;           // 내려다보아 상대 파트와 겹치는 면
    ct_eachNear(A, B, gapTol, [&](const ct_FaceInfo& a, const ct_FaceInfo& b) {
        if (used.count(&a) && used.count(&b)) return;
        if (std::abs(a.normal.dot(b.normal)) < cosThresh || a.centroid.distanceTo(b.centroid) > a.radius + b.radius + gapTol) return;
        double gap;
        if (ct_narrowPhaseCheck(a, b, gapTol, cosThresh, gap)) near.push_back({&a, &b, gap});
        if (!(across.count(&a) && across.count(&b)) && ct_overlap(a, b) > 0.0) { across.insert(&a); across.insert(&b); }
    }, 1.0);
    std::map<const ct_FaceInfo*, std::pair<std::tuple<bool, double, const ct_FaceInfo*>, const Near*>> best;
    for (const Near& p : near)
        for (const auto& [f, g] : {std::make_pair(p.a, p.b), std::make_pair(p.b, p.a)}) {
            if (used.count(f) || !across.count(f)) continue;
            const auto rank = std::make_tuple(!used.count(g) && !across.count(g), p.gap, g);
            const auto [it, fresh] = best.insert({f, {rank, &p}});
            if (!fresh && rank < it->second.first) it->second = {rank, &p};
        }
    std::set<const Near*> picks;                             // 두 면이 서로를 고르면 한 짝이다
    for (const auto& [f, pick] : best) picks.insert(pick.second);
    for (const Near* p : picks) fn(*p->a, *p->b, p->gap);
}

// ---- B-5. Single pair detection ----

std::vector<ct_ContactPair> ct_detectContacting(
        const std::vector<std::array<int,4>>& facesA,
        const std::vector<std::array<int,4>>& facesB,
        const KooRemapper::Mesh& mesh,
        int pidA, int pidB,
        double gapTolerance,
        double normalAngleDeg) {

    auto infoA = ct_buildFaceInfo(facesA, mesh, pidA);
    auto infoB = ct_buildFaceInfo(facesB, mesh, pidB);
    if (infoA.empty() || infoB.empty()) return {};

    double cosThresh = std::cos(normalAngleDeg * 3.14159265358979323846 / 180.0);

    std::set<std::pair<int,int>> candidates;
    ct_FaceRefs refsA, refsB;
    for (const auto& f : infoA) refsA.push_back(&f);
    for (const auto& f : infoB) refsB.push_back(&f);
    const ct_Grid gridA(refsA, gapTolerance), gridB(refsB, gapTolerance);
    ct_eachNear(gridA, gridB, gapTolerance, [&](const ct_FaceInfo& a, const ct_FaceInfo& b) { candidates.insert({(int)(&a - infoA.data()), (int)(&b - infoB.data())}); });

    // Narrow phase
    // faceA/faceB stored as sourceIndex (original index in facesA/facesB),
    // NOT the infoA/infoB index — callers use these to index back into facesA/facesB.
    std::vector<ct_ContactPair> results;
    std::unordered_set<const ct_FaceInfo*> used;
    for (const auto& [i, j] : candidates) {
        double gap;
        if (ct_narrowPhaseCheck(infoA[i], infoB[j], gapTolerance, cosThresh, gap)) {
            used.insert(&infoA[i]);
            used.insert(&infoB[j]);
            results.push_back({pidA, pidB, infoA[i].sourceIndex, infoB[j].sourceIndex, gap});
        }
    }
    if (!results.empty())
        ct_eachAcross(gridA, gridB, gapTolerance, cosThresh, used, [&](const ct_FaceInfo& a, const ct_FaceInfo& b, double gap) { results.push_back({pidA, pidB, a.sourceIndex, b.sourceIndex, gap}); });
    return results;
}

// ---- B-6. All-pairs detection (Global Grid) ----

std::vector<ct_PairResult> ct_detectAllPairs(
        const std::map<int, std::vector<std::array<int,4>>>& surfacesByPid,
        const std::vector<int>& targetPids,
        const std::vector<int>& counterPids,
        const KooRemapper::Mesh& mesh,
        double gapTolerance,
        double normalAngleDeg) {

    // Build face info for all PIDs, tagged with PID
    std::vector<ct_FaceInfo> allFaces;
    const std::set<int> targetSet(targetPids.begin(), targetPids.end()), counterSet(counterPids.begin(), counterPids.end());
    std::set<int> allPids = targetSet;
    allPids.insert(counterSet.begin(), counterSet.end());
    for (int pid : allPids) {
        auto it = surfacesByPid.find(pid);
        if (it == surfacesByPid.end()) continue;
        auto fi = ct_buildFaceInfo(it->second, mesh, pid);
        allFaces.insert(allFaces.end(), fi.begin(), fi.end());
    }
    ct_FaceRefs targets, counters;
    for (const auto& f : allFaces) {
        if (targetSet.count(f.pid)) targets.push_back(&f);
        if (counterSet.count(f.pid)) counters.push_back(&f);
    }
    double cosThresh = std::cos(normalAngleDeg * 3.14159265358979323846 / 180.0);

    std::set<std::pair<int,int>> candidates;
    ct_eachNear(ct_Grid(targets, gapTolerance), ct_Grid(counters, gapTolerance), gapTolerance, [&](const ct_FaceInfo& a, const ct_FaceInfo& b) {
        if (a.pid != b.pid) candidates.insert(std::minmax((int)(&a - allFaces.data()), (int)(&b - allFaces.data())));   // Canonical ordering: smaller PID first
    });

    // Narrow phase + group by PID pair
    std::map<std::pair<int,int>, std::vector<ct_ContactPair>> grouped;
    for (const auto& [a, b] : candidates) {
        double gap;
        if (ct_narrowPhaseCheck(allFaces[a], allFaces[b],
                                gapTolerance, cosThresh, gap)) {
            int pA = std::min(allFaces[a].pid, allFaces[b].pid);
            int pB = std::max(allFaces[a].pid, allFaces[b].pid);
            grouped[{pA, pB}].push_back({pA, pB, a, b, gap});
        }
    }

    std::map<int, ct_FaceRefs> byPid;
    for (const auto& f : allFaces) byPid[f.pid].push_back(&f);
    std::map<int, ct_Grid> grids;                            // 닿은 파트마다 한 번 짓는다
    auto gridOf = [&](int pid) -> const ct_Grid& { return grids.try_emplace(pid, byPid[pid], gapTolerance).first->second; };
    for (auto& [pidPair, pairs] : grouped) {
        std::unordered_set<const ct_FaceInfo*> used;
        for (const auto& cp : pairs) { used.insert(&allFaces[cp.faceA]); used.insert(&allFaces[cp.faceB]); }
        ct_eachAcross(gridOf(pidPair.first), gridOf(pidPair.second), gapTolerance, cosThresh, used, [&, &into = pairs](const ct_FaceInfo& a, const ct_FaceInfo& b, double gap) {
            into.push_back({a.pid, b.pid, (int)(&a - allFaces.data()), (int)(&b - allFaces.data()), gap});
        });
    }

    // Build results
    std::vector<ct_PairResult> results;
    for (auto& [pidPair, pairs] : grouped) {
        ct_PairResult pr;
        pr.pidA = pidPair.first;
        pr.pidB = pidPair.second;
        pr.pairCount = (int)pairs.size();
        pr.gapMin = std::numeric_limits<double>::max();
        pr.gapMax = 0;
        double gapSum = 0;
        std::set<int> usedA, usedB;
        for (const auto& cp : pairs) {
            if (cp.gap < pr.gapMin) pr.gapMin = cp.gap;
            if (cp.gap > pr.gapMax) pr.gapMax = cp.gap;
            gapSum += cp.gap;
            // Determine which face belongs to which PID
            int idxA = (allFaces[cp.faceA].pid == pr.pidA) ? cp.faceA : cp.faceB;
            int idxB = (allFaces[cp.faceB].pid == pr.pidB) ? cp.faceB : cp.faceA;
            usedA.insert(idxA);
            usedB.insert(idxB);
        }
        pr.gapAvg = pairs.empty() ? 0 : gapSum / pairs.size();
        for (int idx : usedA) pr.contactFacesA.push_back(allFaces[idx].nodeIds);
        for (int idx : usedB) pr.contactFacesB.push_back(allFaces[idx].nodeIds);
        results.push_back(pr);
    }
    return results;
}

// ============================================================
// Module A: Part Selection (include/exclude/all filtering)
// ============================================================

static bool ct_matchPartName(const std::string& partName,
                              const std::vector<std::string>& keywords) {
    if (keywords.empty()) return false;
    std::string upper = partName;
    std::transform(upper.begin(), upper.end(), upper.begin(),
                   [](unsigned char c) { return (char)std::toupper(c); });
    for (const auto& kw : keywords) {
        std::string kwUp = kw;
        std::transform(kwUp.begin(), kwUp.end(), kwUp.begin(),
                       [](unsigned char c) { return (char)std::toupper(c); });
        if (upper.find(kwUp) != std::string::npos) return true;
    }
    return false;
}


ct_PartSelection ct_selectParts(
        const std::map<int, std::string>& titles,
        const std::string& scope,
        const std::vector<std::string>& includeKeys,
        const std::vector<std::string>& excludeKeys) {
    using namespace KooRemapper;
    ct_PartSelection sel;

    // Collect all PIDs, filtering by exclude
    std::vector<std::pair<int, std::string>> allParts;
    for (const auto& [pid, title] : titles) {
        if (!excludeKeys.empty() && ct_matchPartName(title, excludeKeys))
            continue;
        allParts.push_back({pid, title});
    }

    if (scope == "all") {
        // All non-excluded parts are both target and counter
        for (const auto& [pid, name] : allParts) {
            sel.targetPids.push_back(pid);
            sel.counterPids.push_back(pid);
        }
    } else if (!includeKeys.empty()) {
        // Include-matched parts are targets, rest are counters
        sel.named = true;
        for (const auto& [pid, name] : allParts) {
            if (ct_matchPartName(name, includeKeys)) {
                sel.targetPids.push_back(pid);
            }
            // All non-excluded parts are potential counters
            sel.counterPids.push_back(pid);
        }
    }
    // If neither scope nor include → empty (caller uses explicit PID mode)
    return sel;
}

std::map<int, std::vector<std::array<int,4>>> ct_extractAllSurfaces(
        const KooRemapper::Mesh& mesh,
        const std::vector<int>& pids) {
    std::map<int, std::vector<std::array<int,4>>> result;
    for (int pid : pids) {
        auto faces = ct_extractSurface(mesh, pid);
        if (!faces.empty()) result[pid] = std::move(faces);
    }
    return result;
}

// ============================================================
// Module C: Contact Type Presets
// ============================================================


ct_ContactPreset ct_getPreset(const std::string& contactType) {
    std::string t = contactType;
    std::transform(t.begin(), t.end(), t.begin(),
                   [](unsigned char c) { return (char)std::tolower(c); });

    if (t == "auto" || t == "automatic" || t.empty())
        return {"AUTOMATIC_SURFACE_TO_SURFACE", true};
    if (t == "tied")
        return {"TIED_SURFACE_TO_SURFACE", true};
    if (t == "tied_thermal" || t == "thermal")
        return {"TIED_SURFACE_TO_SURFACE_THERMAL", true};
    if (t == "tiebreak")
        return {"AUTOMATIC_SURFACE_TO_SURFACE_TIEBREAK", true};
    if (t == "mortar")
        return {"AUTOMATIC_SURFACE_TO_SURFACE_MORTAR", true};
    // ⚠ 예전엔 `TIED_SURFACE_TO_SURFACE_MORTAR` 를 냈다 — 매뉴얼에 없는 키워드다(Vol_I 0회). Mortar 묶음 접촉은
    //   `AUTOMATIC_SURFACE_TO_SURFACE_MORTAR_TIED`(V67003)다.
    if (t == "tied_mortar")
        return {"AUTOMATIC_SURFACE_TO_SURFACE_MORTAR_TIED", true};
    if (t == "single")
        return {"AUTOMATIC_SINGLE_SURFACE", false};
    if (t == "eroding")
        return {"ERODING_SURFACE_TO_SURFACE", true};
    if (t == "forming")
        return {"FORMING_SURFACE_TO_SURFACE", true};

    // Custom: use as-is (uppercase)
    std::string upper = contactType;
    std::transform(upper.begin(), upper.end(), upper.begin(),
                   [](unsigned char c) { return (char)std::toupper(c); });
    return {upper, true};
}

// ---- Skip/Subtract helpers ----

// 면 열쇠 — 삼각 면은 어느 꼭짓점이 겹쳤든(`n3 n3`) 넷째 칸이 0 이든 같은 면이다
static std::array<int,4> ct_segKey(std::array<int,4> f) {
    if (f[3] == 0) f[3] = f[2];
    return topo::faceKey(f);
}

ct_Existing ct_existingContacts(const std::vector<std::string>& lines, const include_closure::Closure& incl, const std::vector<std::string>& made,
        const std::vector<int>& gone, const Mesh& mesh, bool tiedOnly) {
    std::vector<std::string> joined;
    const bool more = !made.empty() || !incl.files.empty();
    if (more) {
        joined = lines;
        if (!made.empty()) deckscan::insertBeforeFirstEnd(joined, made);
        std::vector<std::string> in;   // 인클루드 안의 접촉 · 세트 — 주 덱 접촉 뒤에 이어 주 덱의 번호(gone)를 밀지 않는다
        for (const auto& f : incl.files) in.insert(in.end(), f.lines.begin(), f.lines.end());
        joined.insert(joined.begin() + static_cast<std::ptrdiff_t>(deckscan::firstEndLine(joined)), in.begin(), in.end());
    }
    const std::vector<std::string>& L = more ? joined : lines;
    const size_t end = deckscan::firstEndLine(L);

    ct_Existing ex;
    std::map<int, size_t> at;   // 접촉 번호 → ex.contacts 의 자리
    for (const ContactDef& c : ct_parseContacts(L)) {
        const std::string type = kw_upper(c.type);
        const bool tied = ct_has(type, "TIED");
        // 힘을 재기만 하는 접촉과 다른 접촉을 고치는 카드는 두 파트를 막지도 묶지도 않는다
        const bool holds = !ct_starts(type, "FORCE_TRANSDUCER") && !ct_starts(type, "ADD_WEAR") && !ct_starts(type, "AUTO_MOVE") &&
                           !ct_starts(type, "EXCLUDE_INTERACTION");
        if ((size_t)c.startLine >= end || !holds || (tiedOnly && !tied) || std::find(gone.begin(), gone.end(), c.index) != gone.end()) continue;
        at[c.index] = ex.contacts.size();
        ex.contacts.push_back({c, tied, {}});
    }
    const std::string blind = incl.complete() ? "" : "[contact] detect: 읽지 못한 *INCLUDE 가 있어 그 안의 접촉은 견주지 않았다 — 그 접촉이 덮은 쌍에 접촉을 하나 더 만들 수 있다";
    ex.unread = blind;
    if (ex.contacts.empty()) return ex;
    ex.sets = ct_parseSets(L);
    ct_resolveSetRanges(ex.sets, mesh);

    const auto half = recipe::build(L, mesh, {});
    for (const auto& p : half.parts)
        for (const auto& c : p.contacts)
            if (const auto it = at.find(c.index); it != at.end())
                ex.contacts[it->second].pids[c.side == "slave" ? 0 : 1].insert((int)p.pid);
    for (auto& e : ex.contacts)
        if (ct_isSingle(e.def.type)) e.pids[1] = e.pids[0];

    size_t lost = 0;
    std::string why;
    for (const auto& u : half.unresolved) {
        const auto it = u.what == "contact" ? at.find(u.index) : at.end();
        if (it == at.end()) continue;
        const ContactDef& c = ex.contacts[it->second].def;
        if (!u.side.empty() && (u.side == "slave" ? c.sstyp : c.mstyp) == 3) continue;   // 이 덱에 없는 파트 번호 — 견줄 쌍에 들지 않는다
        if (lost++ == 0) why = " — [" + std::to_string(u.index) + "] " + c.fullKeyword + (u.side.empty() ? "" : " 의 " + u.side) + ": " + u.why;
    }
    if (lost > 0)
        ex.unread = "[contact] detect: 이미 있는 접촉의 면 " + std::to_string(lost) + " 개를 파트로 풀지 못했다 — 그 접촉이 덮은 쌍에 접촉을 하나 더 만들 수 있다" + why +
                    (blind.empty() ? "" : ". 읽지 못한 *INCLUDE 안의 접촉도 견주지 않았다");
    return ex;
}

// Check if a PID pair has an existing contact
// mode: "tied" → only TIED contacts, "all" → any contact
bool ct_pairHasExisting(int pidA, int pidB, const ct_Existing& ex, const std::string& mode) {
    for (const auto& e : ex.contacts) {
        if (mode != "all" && !e.tied) continue;
        // Check both orderings: (A in slave, B in master) or (A in master, B in slave)
        if ((e.pids[0].count(pidA) && e.pids[1].count(pidB)) || (e.pids[0].count(pidB) && e.pids[1].count(pidA)))
            return true;
    }
    return false;
}

// 접촉 한쪽(SID · SURFATYP)이 덮는 그 파트의 면 — 파트로 건 쪽은 겉면 모두, 세그먼트 · 셸 · 절점 세트로 건 쪽은 그 세트가 덮는 면만(절점은 네 꼭짓점이 다 든 면)
static std::vector<std::array<int,4>> ct_sideFaces(const ct_Existing& ex, int sid, int styp, int pid,
        const std::map<int, std::vector<std::array<int,4>>>& surfaces, const Mesh& mesh) {
    const auto at = surfaces.find(pid);
    if (at == surfaces.end()) return {};
    if (styp != 0 && styp != 1 && styp != 4) return at->second;
    const auto m = ct_setMembers(ex.sets, sid, styp == 0 ? "SEGMENT" : styp == 1 ? "SHELL" : "NODE");
    const std::set<int> ids(m.ids.begin(), m.ids.end());
    std::set<std::array<int,4>> keys;
    for (const auto& g : m.segments) keys.insert(ct_segKey(g));
    if (styp == 1)
        for (int eid : ids)
            if (const auto it = mesh.getElements().find(eid); it != mesh.getElements().end())
                keys.insert(ct_segKey({it->second.nodeIds[0], it->second.nodeIds[1], it->second.nodeIds[2], it->second.nodeIds[3]}));
    std::vector<std::array<int,4>> out;
    for (const auto& f : at->second)
        if (styp == 4 ? std::all_of(f.begin(), f.end(), [&](int n) { return n == 0 || ids.count(n) > 0; }) : keys.count(ct_segKey(f)) > 0)
            out.push_back(f);
    return out;
}

// 두 면이 넓이로 마주 보는가 — 한 면의 한가운데를 다른 면에 수직으로 내리면 그 면 안에 든다. 모서리만 맞댄 이웃 면은 아니다(근접 검사 `ct_narrowPhaseCheck` 는 그것도 닿았다고 본다)
static bool ct_overFace(const ct_FaceInfo& a, const ct_FaceInfo& b) {
    auto inside = [](const Vector3D& p, const ct_FaceInfo& f) {
        for (int k = 0; k < f.nVerts; ++k)
            if ((f.verts[(k + 1) % f.nVerts] - f.verts[k]).cross(p - f.verts[k]).dot(f.normal) <= 0) return false;
        return true;
    };
    return inside(a.centroid, b) || inside(b.centroid, a);
}

// Get existing tied segments for a PID pair from existing contacts
// Returns {faces of pidA's side, faces of pidB's side} — empty if not found
std::pair<std::vector<std::array<int,4>>, std::vector<std::array<int,4>>>
ct_getExistingTiedSegments(int pidA, int pidB, const ct_Existing& ex,
        const std::map<int, std::vector<std::array<int,4>>>& surfaces,
        const Mesh& mesh, double tol, double nAngle) {
    std::pair<std::vector<std::array<int,4>>, std::vector<std::array<int,4>>> result;

    for (const auto& e : ex.contacts) {
        // Only TIED contacts
        if (!e.tied) continue;

        const ContactDef& ct = e.def;
        bool matchForward = (e.pids[0].count(pidA) && e.pids[1].count(pidB));
        bool matchReverse = (e.pids[0].count(pidB) && e.pids[1].count(pidA));
        if (!matchForward && !matchReverse) continue;

        // Found matching tied contact. Get segments.
        const bool single = ct_isSingle(ct.type);
        const int sstyp = single && ct.ssid == 0 ? 5 : ct.sstyp;   // 단일 면의 빈 SURFA 는 모든 파트
        const int msid = single ? ct.ssid : ct.msid, mstyp = single ? sstyp : ct.mstyp;
        if (sstyp == 0 && mstyp == 0 && !single) {
            // Already segment-based: 정본 해석기로(`*SET_SEGMENT_ADD` 도 펼친다).
            // ⚠ 슬레이브가 pidB 쪽이면(거꾸로 맞음) 두 쪽을 바꿔 돌려준다 — 예전엔 늘 슬레이브를 pidA 쪽으로 넣었다.
            auto sl = ct_setMembers(ex.sets, ct.ssid, "SEGMENT").segments;
            auto ms = ct_setMembers(ex.sets, ct.msid, "SEGMENT").segments;
            if (!matchForward) std::swap(sl, ms);
            result.first.insert(result.first.end(), sl.begin(), sl.end());
            result.second.insert(result.second.end(), ms.begin(), ms.end());
        } else {
            // Part-based: use detect to find tied segments — 세트로 건 쪽은 그 세트가 덮는 면만 견준다(예전엔 겉면 모두라, 반쪽만 묶은 파트의 나머지 면까지 묶인 것으로 뺐다)
            const auto facesA = ct_sideFaces(ex, matchForward ? ct.ssid : msid, matchForward ? sstyp : mstyp, pidA, surfaces, mesh);
            const auto facesB = ct_sideFaces(ex, matchForward ? msid : ct.ssid, matchForward ? mstyp : sstyp, pidB, surfaces, mesh);
            if (!facesA.empty() && !facesB.empty()) {
                auto pairs = ct_detectContacting(facesA, facesB, mesh, pidA, pidB, tol, nAngle);
                // 한쪽만 세트로 묶었으면 파트로 건 맞은쪽은 그 세트의 면과 마주 보는 면만 묶인 것이다 — 모서리로 맞댄 옆 줄까지 빼면 묶지 않은 자리의 맞은 면이 새 접촉에서 빠진다
                const bool part = facesA.size() < surfaces.at(pidA).size() || facesB.size() < surfaces.at(pidB).size();
                if (part) {
                    std::map<int, ct_FaceInfo> infoA, infoB;
                    for (const auto& f : ct_buildFaceInfo(facesA, mesh, pidA)) infoA[f.sourceIndex] = f;
                    for (const auto& f : ct_buildFaceInfo(facesB, mesh, pidB)) infoB[f.sourceIndex] = f;
                    pairs.erase(std::remove_if(pairs.begin(), pairs.end(), [&](const auto& p) { return !ct_overFace(infoA.at(p.faceA), infoB.at(p.faceB)); }), pairs.end());
                }
                std::set<int> aIdx, bIdx;
                for (const auto& p : pairs) { aIdx.insert(p.faceA); bIdx.insert(p.faceB); }
                for (int i : aIdx) result.first.push_back(facesA[i]);
                for (int i : bIdx) result.second.push_back(facesB[i]);
            }
        }
    }
    return result;
}

// Subtract tiedFaces from allFaces. Returns faces in allFaces that are NOT in tiedFaces.
// Comparison by sorted node IDs.
std::vector<std::array<int,4>> ct_subtractFaces(
        const std::vector<std::array<int,4>>& allFaces,
        const std::vector<std::array<int,4>>& tiedFaces) {
    // Build set of tied face keys (sorted node IDs)
    std::set<std::array<int,4>> tiedSet;
    for (const auto& f : tiedFaces) tiedSet.insert(ct_segKey(f));
    std::vector<std::array<int,4>> result;
    for (const auto& f : allFaces)
        if (!tiedSet.count(ct_segKey(f))) result.push_back(f);
    return result;
}

std::string ct_allTiedSkipNote(size_t leftA, size_t leftB) {
    return "다 묶여 있어 건너뛴다 — 묶이지 않고 남은 세그먼트 " + std::to_string(leftA) + "/" + std::to_string(leftB) +
           "(한쪽이라도 비면 세트 · 접촉을 쓰지 않는다)";
}

// ---- Generation helpers ----

std::string ct_generateSetSegment(int setId,
        const std::vector<std::array<int,4>>& faces,
        const std::string& title = "") {
    std::ostringstream ss;
    if (title.empty()) {
        ss << "*SET_SEGMENT\n";
    } else {
        ss << "*SET_SEGMENT_TITLE\n" << title << "\n";
    }
    ss << "$#     sid       da1       da2       da3       da4\n";
    char buf[90]; snprintf(buf, sizeof(buf), "%10d  0.000000  0.000000  0.000000  0.000000", setId);
    ss << buf << "\n";
    ss << "$#      n1        n2        n3        n4\n";
    for (const auto& f : faces) {
        snprintf(buf, sizeof(buf), "%10d%10d%10d%10d", f[0], f[1], f[2], f[3]);
        ss << buf << "\n";
    }
    return ss.str();
}

std::string ct_generateSetPart(int setId,
        const std::vector<int>& pids,
        const std::string& title = "") {
    std::ostringstream ss;
    if (title.empty()) {
        ss << "*SET_PART_LIST\n";
    } else {
        ss << "*SET_PART_LIST_TITLE\n" << title << "\n";
    }
    ss << "$#     sid\n";
    char buf[90]; snprintf(buf, sizeof(buf), "%10d", setId);
    ss << buf << "\n";
    ss << "$#    pid1      pid2      pid3      pid4      pid5      pid6      pid7      pid8\n";
    for (size_t i = 0; i < pids.size(); ++i) {
        snprintf(buf, sizeof(buf), "%10d", pids[i]);
        ss << buf;
        if ((i + 1) % 8 == 0 || i + 1 == pids.size()) ss << "\n";
    }
    return ss.str();
}

std::string ct_generateSetNode(int setId,
        const std::vector<int>& nids,
        const std::string& title = "") {
    std::ostringstream ss;
    if (title.empty()) {
        ss << "*SET_NODE_LIST\n";
    } else {
        ss << "*SET_NODE_LIST_TITLE\n" << title << "\n";
    }
    ss << "$#     sid\n";
    char buf[90]; snprintf(buf, sizeof(buf), "%10d", setId);
    ss << buf << "\n";
    ss << "$#    nid1      nid2      nid3      nid4      nid5      nid6      nid7      nid8\n";
    for (size_t i = 0; i < nids.size(); ++i) {
        snprintf(buf, sizeof(buf), "%10d", nids[i]);
        ss << buf;
        if ((i + 1) % 8 == 0 || i + 1 == nids.size()) ss << "\n";
    }
    return ss.str();
}

// 실수 칸 하나 — 예전 형식으로 쓴 글자가 같은 값을 돌려주면 그 글자(골든 바이트 그대로), 아니면 값을 지키는 표기.
// ⚠ 예전엔 형식 그대로 써서 마찰 0.125 → 0.13 · 출생 시각 0.0005 → 0.00 · 파손 응력 123.456 → 123 으로 조용히 바꿨다.
std::string ct_real(double v, const char* legacyFmt) { return kw_realKeep(v, legacyFmt, 10); }

static std::string ct_int(int v) { char b[32]; snprintf(b, sizeof(b), "%10d", v); return b; }

// Format helpers for Optional Cards A~G
static std::string ct_formatCardA(const ContactDef& d) {
    return "$#    soft    sofscl    lcidab    maxpar     sbopt     depth     bsort    frcfrq\n" +
           ct_int(d.soft) + ct_real(d.sofscl, "%10.2f") + ct_int(d.lcidab) + ct_real(d.maxpar, "%10.4f") +
           ct_int(d.sbopt) + ct_int(d.depth) + ct_int(d.bsort) + ct_int(d.frcfrq);
}
static std::string ct_formatCardB(const ContactDef& d) {
    return "$#  penmax    thkopt    shlthk     snlog      isym     i2d3d    sldthk    sldstf\n" +
           ct_real(d.penmax, "%10.4f") + ct_int(d.thkopt) + ct_int(d.shlthk) + ct_int(d.snlog) +
           ct_int(d.isym) + ct_int(d.i2d3d) + ct_real(d.sldthk, "%10.4f") + ct_real(d.sldstf, "%10.4f");
}
static std::string ct_formatCardC(const ContactDef& d) {
    // ⚠ 6열은 공란 · FLANGL 7열 · CID_RCF 8열(PDF 1210쪽). 예전엔 6 · 7열에 써서 LS-DYNA 가 FLANGL 을 버리고
    //   CID_RCF 를 FLANGL 로 읽었다.
    return "$#    igap    ignore    dprfac    dtstif     edgek              flangl   cid_rcf\n" +
           ct_int(d.igap) + ct_int(d.ignore_) + ct_real(d.dprfac, "%10.4f") + ct_real(d.dtstif, "%10.4f") +
           ct_real(d.edgek, "%10.4f") + std::string(10, ' ') + ct_real(d.flangl, "%10.4f") + ct_int(d.cid_rcf);
}
static std::string ct_formatCardD(const ContactDef& d) {
    return "$#   q2tri    dtpchk     sfnbr    fnlscl    dnlscl      tcso    tiedid    shledg\n" +
           ct_int(d.q2tri) + ct_real(d.dtpchk, "%10.4f") + ct_real(d.sfnbr, "%10.4f") + ct_real(d.fnlscl, "%10.4f") +
           ct_real(d.dnlscl, "%10.4f") + ct_int(d.tcso) + ct_int(d.tiedid) + ct_int(d.shledg);
}
static std::string ct_formatCardE(const ContactDef& d) {
    return "$#  sharec    cparm8    ipback     srnde    fricsf      icor     ftorq    region\n" +
           ct_int(d.sharec) + ct_int(d.cparm8) + ct_int(d.ipback) + ct_int(d.srnde) +
           ct_real(d.fricsf, "%10.4f") + ct_int(d.icor) + ct_int(d.ftorq) + ct_int(d.region);
}
static std::string ct_formatCardF(const ContactDef& d) {
    return "$#  pstiff   ignroff              fstol    2dbinr    ssftyp     swtpr    tetfac\n" +
           ct_int(d.pstiff) + ct_int(d.ignroff) + std::string(10, ' ') + ct_real(d.fstol, "%10.4f") +
           ct_int(d.d2binr) + ct_int(d.ssftyp) + ct_int(d.swtpr) + ct_real(d.tetfac, "%10.4f");
}
static std::string ct_formatCardG(const ContactDef& d) {
    return "$#            shloff\n" + std::string(10, ' ') + ct_real(d.shloff, "%10.4f") + std::string(60, ' ');
}

// Append optional cards A~G to stream (ensures card ordering: A before B, etc.)
static void ct_appendOptionalCards(std::ostringstream& ss, const ContactDef& d) {
    // Determine highest card needed
    int maxCard = 0;
    if (d.hasCardG) maxCard = 7;
    else if (d.hasCardF) maxCard = 6;
    else if (d.hasCardE) maxCard = 5;
    else if (d.hasCardD) maxCard = 4;
    else if (d.hasCardC) maxCard = 3;
    else if (d.hasCardB) maxCard = 2;
    else if (d.hasCardA) maxCard = 1;

    // Emit all cards up to maxCard (LS-DYNA sequential dependency)
    if (maxCard >= 1) ss << ct_formatCardA(d) << "\n";
    if (maxCard >= 2) ss << ct_formatCardB(d) << "\n";
    if (maxCard >= 3) ss << ct_formatCardC(d) << "\n";
    if (maxCard >= 4) ss << ct_formatCardD(d) << "\n";
    if (maxCard >= 5) ss << ct_formatCardE(d) << "\n";
    if (maxCard >= 6) ss << ct_formatCardF(d) << "\n";
    if (maxCard >= 7) ss << ct_formatCardG(d) << "\n";
}

std::string ct_writeMandatoryCards(const ContactDef& d) {
    std::ostringstream ss;
    // Card 4 — 형이 요구하는 필수 카드. ⚠ 선택 카드보다 **앞**이다(매뉴얼 카드 순서). 예전엔 THRM · TIEBREAK 카드를
    // 선택 카드 뒤에 써서, 선택 카드가 있으면 LS-DYNA 가 Card A 를 Card 4 로 읽었다.
    if (d.hasTiebreak) {
        // AUTOMATIC_…_TIEBREAK: OPTION NFLS SFLS PARAM ERATEN ERATES CT2CN
        ss << "$#  option      nfls      sfls     param    eraten    erates     ct2cn\n";
        ss << ct_int(d.tbOption) << ct_real(d.tbNfls, "%10.3g") << ct_real(d.tbSfls, "%10.3g")
           << ct_real(d.tbParam, "%10.3g") << ct_real(d.tbEraten, "%10.3g") << ct_real(d.tbErates, "%10.3g")
           << ct_real(d.tbCt2cn, "%10.3g") << "\n";
    }
    if (d.hasEroding) {
        // ERODING_*: ISYM EROSOP IADJ — 매뉴얼 기본(0 · 1 · 0)
        ss << "$#    isym    erosop      iadj\n";
        ss << ct_int(0) << ct_int(1) << ct_int(0) << "\n";
    }
    // THRM 1 (_THERMAL): K FRAD H0 LMIN LMAX FTOSA BC_FLG ALGO — Card 4 뒤 · 선택 카드 앞
    if (d.hasThermal) {
        ss << "$#       k      frad        h0      lmin      lmax     ftosa    bc_flg      algo\n";
        ss << ct_real(d.thK, "%10.3g") << ct_real(d.thFrad, "%10.3g") << ct_real(d.thH0, "%10.3g")
           << ct_real(d.thLmin, "%10.3g") << ct_real(d.thLmax, "%10.3g") << ct_real(d.thFtosa, "%10.3g")
           << ct_int(d.thBcflag) << ct_int(d.thAlgo) << "\n";
    }
    return ss.str();
}

bool ct_applyMandatory(const ct_MandatoryKeys& m, const std::string& keyword, ContactDef& d, std::string& err) {
    const ct_CardSpec sp = ct_cardSpec(keyword);
    const std::string kw = "*CONTACT_" + kw_upper(keyword);
    if (!sp.known) { err = kw + " — " + sp.why + ". 이 키워드의 필수 카드를 KooRemapper 는 쓰지 못한다"; return false; }
    if (sp.orfr > 0) { err = kw + " — ORFR 1-4(직교 마찰) 카드를 KooRemapper 는 쓰지 못한다"; return false; }
    if (sp.tiebreakAuto) {
        // 매뉴얼 Card 4 의 OPTION · NFLS · SFLS 는 required(기본값 없음, V68117-68150).
        if (!m.option) {
            err = kw + " — option 을 주어야 한다(매뉴얼 Card 4 의 OPTION · NFLS · SFLS 는 required). "
                  "1 = 닿은 절점이 영구히 붙는다(파손 없음) · 2 = 처음 닿은 절점이 파손 때까지 붙는다 · "
                  "4 = 같고 마찰 미끄럼 허용 · 9/11 = 응집 혼합 모드 …";
            return false;
        }
        const int opt = *m.option;
        if (opt == 13 || opt == 14) { err = kw + " — OPTION 13/14 는 Card 4.1b · 4.2b 가 더 필요하다(지원하지 않는다)"; return false; }
        // 매뉴얼 Remark 2 — SOFT=2 는 tiebreak 에 구현돼 있지 않고, SINGLE_SURFACE · GENERAL TIEBREAK 는 OPTION 1~5 만.
        if (m.soft && *m.soft == 2) { err = kw + " — SOFT=2(세그먼트 대 세그먼트)는 tiebreak 에 구현돼 있지 않다(매뉴얼 Remark 2)"; return false; }
        {
            const std::string ku = kw_upper(keyword);
            const bool singleOrGeneral = ku.find("SINGLE_SURFACE_TIEBREAK") != std::string::npos ||
                                         ku.find("GENERAL_TIEBREAK") != std::string::npos;
            if (singleOrGeneral && (opt < 1 || opt > 5)) {
                err = kw + " — SINGLE_SURFACE · GENERAL TIEBREAK 은 OPTION 1~5 만 지원된다(매뉴얼 Remark 2)"; return false;
            }
        }
        if (sp.damping && (opt == 9 || opt == -9 || opt == 11 || opt == -11)) {
            err = kw + " — DAMPING 과 OPTION ±9/±11 은 Card 4.1a 가 더 필요하다(지원하지 않는다)"; return false;
        }
        // 파손 OPTION 에 응력을 안 주면 0 이라 곧바로 떨어진다 — 받아야 쓴다.
        if (opt != 1 && (!m.nfls || !m.sfls)) {
            err = kw + " — OPTION " + std::to_string(opt) + " 은 파손 응력을 쓴다: nfls · sfls 를 주어야 한다(안 주면 0 이라 곧바로 떨어진다)";
            return false;
        }
        d.hasTiebreak = true;
        d.tbOption = opt;
        if (m.nfls) d.tbNfls = *m.nfls;
        if (m.sfls) d.tbSfls = *m.sfls;
        if (m.param) d.tbParam = *m.param;
        if (m.eraten) d.tbEraten = *m.eraten;
        if (m.erates) d.tbErates = *m.erates;
        if (m.ct2cn) d.tbCt2cn = *m.ct2cn;
    }
    if (sp.eroding) d.hasEroding = true;
    if (sp.thrm > 0) {
        d.hasThermal = true;
        if (m.k) d.thK = *m.k;
        if (m.frad) d.thFrad = *m.frad;
        if (m.h0) d.thH0 = *m.h0;
        if (m.lmin) d.thLmin = *m.lmin;
        if (m.lmax) d.thLmax = *m.lmax;
        if (m.ftosa) d.thFtosa = *m.ftosa;
        if (m.bcflag) d.thBcflag = *m.bcflag;
        if (m.algo) d.thAlgo = *m.algo;
    }
    return true;
}

std::string ct_generateContact(const ContactDef& d) {
    std::ostringstream ss;
    // ⚠ **`*CONTACT_*` 에는 `_TITLE` 옵션이 없다.** 제목을 붙이는 옵션은 `_ID` 이고, 그 카드는
    // CID 1~10칸 + HEADING 11~80칸이다. 예전 판은 제목이 있으면 `_TITLE` 을 붙였고, 그러면
    // LS-DYNA 가 제목줄을 **데이터 카드로 읽고** 키워드 단계에서 즉사한다 — 실측(2026-10-02,
    // R16.1.1 MPP): `Error 10060 Unable to read line` / `10246 improperly formatted data` /
    // `10450 in keyword command` → `Error termination (0 cycles)`. 그 덱의 다른 부분(166만 요소
    // dynain 포함)은 전부 정상 로드됐고 **접촉 카드만** 죽었다.
    std::string kw = "*CONTACT_" + kw_upper(d.type);
    if (d.hasId) {
        // 덱에서 읽은 `_ID` 카드 — `title` 에 줄 전체(CID+제목)가 들어 있으므로 그대로 돌려준다.
        ss << kw << "_ID\n";
        if (!d.title.empty()) ss << d.title << "\n";
    } else if (!d.title.empty()) {
        ss << kw << "_ID\n";
        char head[128];
        snprintf(head, sizeof(head), "%10d%s", d.cid, d.title.c_str());
        ss << head << "\n";
    } else {
        ss << kw << "\n";
    }

    // Card 1: SSID MSID SSTYP MSTYP SBOXID MBOXID SPR MPR
    ss << "$#    ssid      msid     sstyp     mstyp    sboxid    mboxid       spr       mpr\n";
    ss << ct_int(d.ssid) << ct_int(d.msid) << ct_int(d.sstyp) << ct_int(d.mstyp)
       << ct_int(d.sboxid) << ct_int(d.mboxid) << ct_int(d.spr) << ct_int(d.mpr) << "\n";

    // Card 2: FS FD DC VC VDC PENCHK BT DT
    ss << "$#      fs        fd        dc        vc       vdc    penchk        bt        dt\n";
    ss << ct_real(d.fs, "%10.2f") << ct_real(d.fd, "%10.2f") << ct_real(d.dc, "%10.2f") << ct_real(d.vc, "%10.2f")
       << ct_real(d.vdc, "%10.2f") << ct_int(d.penchk) << ct_real(d.bt, "%10.2f") << ct_real(d.dt, "%10.3E") << "\n";

    // Card 3: SFSA SFSB SAST SBST SFSAT SFSBT FSF VSF
    ss << "$#    sfsa      sfsb      sast      sbst     sfsat     sfsbt       fsf       vsf\n";
    ss << ct_real(d.sfsa, "%10.2f") << ct_real(d.sfsb, "%10.2f") << ct_real(d.sast, "%10.2f") << ct_real(d.sbst, "%10.2f")
       << ct_real(d.sfsat, "%10.2f") << ct_real(d.sfsbt, "%10.2f") << ct_real(d.fsf, "%10.2f") << ct_real(d.vsf, "%10.2f") << "\n";

    // Card 4 · THRM 1 — 형이 요구하는 필수 카드(선택 카드보다 앞)
    ss << ct_writeMandatoryCards(d);

    // Optional Cards A~G
    ct_appendOptionalCards(ss, d);

    return ss.str();
}

// 카드 k(0=Card 1 · 1=Card 2 · 2=Card 3)의 칸 하나를 그 자리에서 고친다 — 줄은 파서가 찾은 자리다(직접 세지 않는다).
bool ct_setCardField(std::vector<std::string>& lines, const ContactDef& c, int card, int field,
        const std::string& text) {
    if (card < 0 || card > 2) return false;
    const int ln = c.cardLine[card];
    if (ln < 0 || ln >= (int)lines.size()) return false;
    lines[ln] = kw_setField(lines[ln], field * c.cw, c.cw, text);
    return true;
}

// Modify an existing contact's Card 1 fields in-place
bool ct_modifyContactCard1(std::vector<std::string>& lines,
        const ContactDef& c,
        int newSsid, int newMsid, int newSstyp, int newMstyp) {
    if (c.cardLine[0] < 0) return false;
    if (newSsid  >= 0) ct_setCardField(lines, c, 0, 0, std::to_string(newSsid));
    if (newMsid  >= 0) ct_setCardField(lines, c, 0, 1, std::to_string(newMsid));
    if (newSstyp >= 0) ct_setCardField(lines, c, 0, 2, std::to_string(newSstyp));
    if (newMstyp >= 0) ct_setCardField(lines, c, 0, 3, std::to_string(newMstyp));
    return true;
}

// Modify Card 2 FS field
void ct_modifyContactFs(std::vector<std::string>& lines,
        const ContactDef& c, double newFs) {
    ct_setCardField(lines, c, 1, 0, ct_real(newFs, "%10.2f"));
}

// 선택 카드(A…)만 바꾼다 — 마지막 필수 카드(Card 3 · Card 4 · THRM · ORFR) **뒤**부터 블록 끝까지를 새 선택 카드로.
// ⚠ 예전엔 「Card 3 뒤 전부」 를 지워 TIEBREAK Card 4 · THRM 1 이 사라지고 그 자리에 Card A 가 들어갔다.
bool ct_modifyOptionalCards(std::vector<std::string>& lines,
        ContactDef& ct, const ContactDef& newVals, std::string* why) {
    if (!ct.layoutKnown) {
        if (why) *why = "선택 카드 자리를 확정할 수 없다 — " + ct.layoutWhy;
        return false;
    }
    if (ct.cardLine[2] < 0) {
        if (why) *why = "Card 3 이 없다 — 선택 카드는 Card 3(과 필수 카드) 뒤에 온다";
        return false;
    }
    int lastMand = ct.cardLine[2];
    for (const auto* v : {&ct.card4Lines, &ct.thrmLines, &ct.orfrLines})
        if (!v->empty()) lastMand = std::max(lastMand, v->back());

    const int optStart = lastMand + 1;
    const int optEnd = ct.endLine;
    if (optEnd > optStart) lines.erase(lines.begin() + optStart, lines.begin() + optEnd);

    std::ostringstream ss;
    ct_appendOptionalCards(ss, newVals);
    std::vector<std::string> newLines;
    {
        std::istringstream is(ss.str());
        std::string ln;
        while (std::getline(is, ln)) newLines.push_back(ln);
    }
    KooRemapper::widenGeneratedCards(newLines, ct.cw);   // LONG 접촉이면 20 칸으로(다른 폭은 그대로)
    if (!newLines.empty()) lines.insert(lines.begin() + optStart, newLines.begin(), newLines.end());
    ct.endLine += (int)newLines.size() - (optEnd - optStart);
    return true;
}

// Remove a block [startLine, endLine) from lines
void ct_removeBlock(std::vector<std::string>& lines, int startLine, int endLine) {
    if (startLine >= 0 && endLine > startLine && endLine <= (int)lines.size()) {
        lines.erase(lines.begin() + startLine, lines.begin() + endLine);
    }
}

// SSTYP description
std::string ct_stypName(int styp) {
    switch(styp) {
        case 0: return "Segment Set";
        case 1: return "Shell Set";
        case 2: return "Part Set";
        case 3: return "Part ID";
        case 4: return "Node Set";
        case 5: return "All Parts";
        case 6: return "Exempt Parts";
        default: return "Unknown(" + std::to_string(styp) + ")";
    }
}

// Analyze and print contact report
// 접촉 면이 가리키는 세트의 멤버를 한 줄로 — 정본 해석기로 푼다. 못 풀면 **못 풀었다고** 적는다
// (예전엔 `_ADD` 세트에서 아무것도 안 찍어 「멤버 없음」 처럼 보였다). 세트가 덱에 없으면 비운다(예전과 같다).
static std::string ct_memberSuffix(const std::vector<SetDef>& sets, int sid, const std::string& type) {
    auto m = ct_setMembers(sets, sid, type);
    if (!m.found) return "";
    if (!m.resolved) return " -> 풀지 못함(" + m.why + ")";
    std::string out;
    if (type == "SEGMENT") {
        out = " -> " + std::to_string(m.segments.size()) + " segments";
    } else if (!m.ids.empty()) {
        out = " -> [";
        for (size_t k = 0; k < m.ids.size(); ++k) {
            if (k) out += ", ";
            out += std::to_string(m.ids[k]);
        }
        out += "]";
    }
    if (!m.note.empty()) out += " (" + m.note + ")";
    return out;
}

void ct_analyze(const std::vector<ContactDef>& contacts,
                       const std::vector<SetDef>& sets,
                       const KooRemapper::recipe::DeckHalf& half,
                       ConsoleOutput& console) {
    // Contacts
    console.println("\n--- Contacts (" + std::to_string(contacts.size()) + ") ---");
    if (contacts.empty()) {
        console.println("  No contacts found.");
    }
    for (const auto& c : contacts) {
        console.println("  [" + std::to_string(c.index) + "] " + c.fullKeyword);
        if (c.hasId) console.println("      Title: " + c.idTitle + (c.idCid > 0 ? " (CID " + std::to_string(c.idCid) + ")" : ""));
        else if (!c.title.empty()) console.println("      Title: " + c.title);

        // Slave info
        std::string slaveInfo = "      Slave:  ";
        if (c.sstyp == 3) slaveInfo += "PID " + std::to_string(c.ssid);
        else if (c.sstyp == 0) slaveInfo += "SET_SEGMENT " + std::to_string(c.ssid);
        else if (c.sstyp == 2) slaveInfo += "SET_PART " + std::to_string(c.ssid);
        else if (c.sstyp == 4) slaveInfo += "SET_NODE " + std::to_string(c.ssid);
        else if (c.sstyp == 5) slaveInfo += "All Parts";
        else slaveInfo += "ID=" + std::to_string(c.ssid);
        slaveInfo += " (SSTYP=" + std::to_string(c.sstyp) + ", " + ct_stypName(c.sstyp) + ")";

        // Resolve set members — 종류를 맞춰 찾는다(예전엔 ID 만 보고 첫 세트에서 멈춰, 같은 ID 의 다른 종류
        // 세트가 앞에 있으면 아무것도 안 찍었다).
        if (c.sstyp == 2 || c.sstyp == 0)
            slaveInfo += ct_memberSuffix(sets, c.ssid, c.sstyp == 2 ? "PART" : "SEGMENT");
        console.println(slaveInfo);

        // Master info
        std::string masterInfo = "      Master: ";
        if (c.mstyp == 3) masterInfo += "PID " + std::to_string(c.msid);
        else if (c.mstyp == 0) masterInfo += "SET_SEGMENT " + std::to_string(c.msid);
        else if (c.mstyp == 2) masterInfo += "SET_PART " + std::to_string(c.msid);
        else if (c.mstyp == 4) masterInfo += "SET_NODE " + std::to_string(c.msid);
        else if (c.msid == 0 && c.mstyp == 0) masterInfo += "(none)";
        else masterInfo += "ID=" + std::to_string(c.msid);
        if (c.msid != 0 || c.mstyp != 0)
            masterInfo += " (MSTYP=" + std::to_string(c.mstyp) + ", " + ct_stypName(c.mstyp) + ")";

        if ((c.mstyp == 2 || c.mstyp == 0) && (c.msid != 0 || c.mstyp != 0))
            masterInfo += ct_memberSuffix(sets, c.msid, c.mstyp == 2 ? "PART" : "SEGMENT");
        console.println(masterInfo);

        // Friction & Card 2 options
        char fbuf[120];
        // ⚠ 보고도 값을 반올림하지 않는다(예전 `%.2f` 는 마찰 0.125 를 0.13 으로 보였다).
        snprintf(fbuf, sizeof(fbuf), "      FS=%.6g  FD=%.6g", c.fs, c.fd);
        std::string optLine(fbuf);
        if (c.dc != 0) { snprintf(fbuf, sizeof(fbuf), "  DC=%.6g", c.dc); optLine += fbuf; }
        if (c.vc != 0) { snprintf(fbuf, sizeof(fbuf), "  VC=%.6g", c.vc); optLine += fbuf; }
        if (c.penchk != 0) optLine += "  PENCHK=" + std::to_string(c.penchk);
        console.println(optLine);

        // 필수 카드(Card 4 · THRM) — 선택 카드보다 앞이다
        if (c.hasTiebreak) {
            snprintf(fbuf, sizeof(fbuf), "      Card 4 (TIEBREAK): OPTION=%d  NFLS=%.6g  SFLS=%.6g", c.tbOption, c.tbNfls, c.tbSfls);
            console.println(fbuf);
        }
        if (c.hasEroding) console.println("      Card 4 (ERODING) 있음");
        if (c.hasThermal) {
            snprintf(fbuf, sizeof(fbuf), "      THRM 1: K=%.6g  FRAD=%.6g  H0=%.6g  FTOSA=%.6g", c.thK, c.thFrad, c.thH0, c.thFtosa);
            console.println(fbuf);
        }
        if (c.hasMpp) console.println("      MPP 카드 " + std::to_string(c.mppLines.size()) + "장(Card 1 앞)");
        if (!c.layoutKnown)
            console.println("      ⚠ 선택 카드 자리를 확정하지 못했다 — " + c.layoutWhy + " (선택 카드는 읽지도 고치지도 않는다)");

        // Card A — 0 은 「형의 기본」 이라 0 이 아닌 칸만 적는다
        if (c.hasCardA) {
            std::string ca = "      Card A: SOFT=" + std::to_string(c.soft);
            if (c.sofscl != 0) { snprintf(fbuf, sizeof(fbuf), "  SOFSCL=%.6g", c.sofscl); ca += fbuf; }
            if (c.depth != 0) ca += "  DEPTH=" + std::to_string(c.depth);
            if (c.sbopt != 0) ca += "  SBOPT=" + std::to_string(c.sbopt);
            if (c.bsort != 0) ca += "  BSORT=" + std::to_string(c.bsort);
            if (c.frcfrq != 0) ca += "  FRCFRQ=" + std::to_string(c.frcfrq);
            if (c.lcidab != 0) ca += "  LCIDAB=" + std::to_string(c.lcidab);
            if (c.maxpar != 0) { snprintf(fbuf, sizeof(fbuf), "  MAXPAR=%.6g", c.maxpar); ca += fbuf; }
            console.println(ca);
        }
        // Card B
        if (c.hasCardB) {
            std::string cb = "      Card B:";
            if (c.penmax != 0) { snprintf(fbuf, sizeof(fbuf), " PENMAX=%.4f", c.penmax); cb += fbuf; }
            if (c.thkopt != 0) cb += " THKOPT=" + std::to_string(c.thkopt);
            if (c.shlthk != 0) cb += " SHLTHK=" + std::to_string(c.shlthk);
            if (c.snlog != 0) cb += " SNLOG=" + std::to_string(c.snlog);
            if (c.isym != 0) cb += " ISYM=" + std::to_string(c.isym);
            if (c.i2d3d != 0) cb += " I2D3D=" + std::to_string(c.i2d3d);
            if (c.sldthk != 0) { snprintf(fbuf, sizeof(fbuf), " SLDTHK=%.4f", c.sldthk); cb += fbuf; }
            if (c.sldstf != 0) { snprintf(fbuf, sizeof(fbuf), " SLDSTF=%.4f", c.sldstf); cb += fbuf; }
            console.println(cb);
        }
        // Card C
        if (c.hasCardC) {
            std::string cc = "      Card C:";
            if (c.igap != 1) cc += " IGAP=" + std::to_string(c.igap);
            if (c.ignore_ != 0) cc += " IGNORE=" + std::to_string(c.ignore_);
            if (c.dprfac != 0) { snprintf(fbuf, sizeof(fbuf), " DPRFAC=%.4f", c.dprfac); cc += fbuf; }
            if (c.dtstif != 0) { snprintf(fbuf, sizeof(fbuf), " DTSTIF=%.4f", c.dtstif); cc += fbuf; }
            if (c.edgek != 0) { snprintf(fbuf, sizeof(fbuf), " EDGEK=%.4f", c.edgek); cc += fbuf; }
            if (c.flangl != 0) { snprintf(fbuf, sizeof(fbuf), " FLANGL=%.4f", c.flangl); cc += fbuf; }
            if (c.cid_rcf != 0) cc += " CID_RCF=" + std::to_string(c.cid_rcf);
            console.println(cc);
        }
        // Card D
        if (c.hasCardD) {
            std::string cd = "      Card D:";
            if (c.q2tri != 0) cd += " Q2TRI=" + std::to_string(c.q2tri);
            if (c.shledg != 0) cd += " SHLEDG=" + std::to_string(c.shledg);
            if (c.tcso != 0) cd += " TCSO=" + std::to_string(c.tcso);
            if (c.tiedid != 0) cd += " TIEDID=" + std::to_string(c.tiedid);
            console.println(cd);
        }
        // Card E
        if (c.hasCardE) {
            std::string ce = "      Card E:";
            if (c.sharec != 0) ce += " SHAREC=" + std::to_string(c.sharec);
            if (c.cparm8 != 0) ce += " CPARM8=" + std::to_string(c.cparm8);
            if (c.ipback != 0) ce += " IPBACK=" + std::to_string(c.ipback);
            if (c.fricsf != 1.0) { snprintf(fbuf, sizeof(fbuf), " FRICSF=%.4f", c.fricsf); ce += fbuf; }
            if (c.icor != 0) ce += " ICOR=" + std::to_string(c.icor);
            if (c.region != 0) ce += " REGION=" + std::to_string(c.region);
            console.println(ce);
        }
        // Card F
        if (c.hasCardF) {
            std::string cf = "      Card F:";
            if (c.pstiff != 0) cf += " PSTIFF=" + std::to_string(c.pstiff);
            if (c.ignroff != 0) cf += " IGNROFF=" + std::to_string(c.ignroff);
            if (c.fstol != 2.0) { snprintf(fbuf, sizeof(fbuf), " FSTOL=%.4f", c.fstol); cf += fbuf; }
            console.println(cf);
        }
        // Card G
        if (c.hasCardG) {
            snprintf(fbuf, sizeof(fbuf), "      Card G: SHLOFF=%.4f", c.shloff);
            console.println(std::string(fbuf));
        }
        console.println("");
    }

    // Sets
    console.println("--- Sets (" + std::to_string(sets.size()) + ") ---");
    if (sets.empty()) {
        console.println("  No sets found.");
    }
    for (const auto& s : sets) {
        std::string info = "  SET_" + s.type + (s.dialect.empty() ? "" : "_" + s.dialect) +
                           " " + std::to_string(s.id) + ": ";
        if (!s.membersKnown && !s.memberSets.empty()) {
            // `_ADD`·`_INTERSECT` — 멤버는 **세트 ID** 다. 정본 해석기로 푼 결과를 함께 적는다.
            info += s.dialect + " 멤버 세트 [";
            for (size_t k = 0; k < s.memberSets.size(); ++k) {
                if (k) info += ", ";
                info += std::to_string(s.memberSets[k]);
            }
            info += "]";
            auto m = ct_setMembers(sets, s.id, s.type);
            if (!m.resolved) {
                info += " -> 풀지 못함(" + m.why + ")";
            } else if (s.type == "SEGMENT") {
                info += " -> " + std::to_string(m.segments.size()) + " segments";
            } else {
                info += " -> " + std::to_string(m.ids.size()) + " entries";
                if (!m.ids.empty() && m.ids.size() <= 10) {
                    info += " [";
                    for (size_t k = 0; k < m.ids.size(); ++k) {
                        if (k) info += ", ";
                        info += std::to_string(m.ids[k]);
                    }
                    info += "]";
                }
            }
            if (!m.note.empty()) info += " (" + m.note + ")";
        } else if (!s.membersKnown) {
            // 조용히 0건이라고 말하면 거짓이다 — 왜 못 읽었는지 말한다.
            info += "멤버 뜻 미확정(" + s.dialect + ")";
        } else if (!s.ranges.empty()) {
            // 범위는 **한계값**이다 — 실제 멤버는 그 사이에 덱이 정의한 ID 뿐이다.
            info += (s.rangesResolved ? std::to_string(s.ids.size()) + " entries"
                                      : std::string("멤버 수 미정(메시를 안 읽었습니다)"));
            info += " (범위 ";
            for (size_t k = 0; k < s.ranges.size(); ++k) {
                if (k) info += ", ";
                info += std::to_string(s.ranges[k][0]) + "-" + std::to_string(s.ranges[k][1]);
                if (s.ranges[k][2] > 1) info += "/" + std::to_string(s.ranges[k][2]);
            }
            info += " — 한계값이라 정의된 ID 만 셉니다)";
            if (!s.ids.empty() && s.ids.size() <= 10) {
                info += " [";
                for (size_t k = 0; k < s.ids.size(); ++k) {
                    if (k) info += ", ";
                    info += std::to_string(s.ids[k]);
                }
                info += "]";
            }
        } else if (s.type == "SEGMENT") {
            info += std::to_string(s.segments.size()) + " segments";
        } else {
            info += std::to_string(s.ids.size()) + " entries";
            if (s.ids.size() <= 10) {
                info += " [";
                for (size_t k = 0; k < s.ids.size(); ++k) {
                    if (k) info += ", ";
                    info += std::to_string(s.ids[k]);
                }
                info += "]";
            }
        }
        if (!s.title.empty()) info += " \"" + s.title + "\"";
        console.println(info);
    }

    // Coverage analysis
    console.println("\n--- Coverage ---");
    // 면마다 파트로 푸는 일은 레시피와 한 규칙이다 — 세그먼트 · 절점 세트와 「뺀 파트 세트」 의 면까지 푼다(2026-12-25). 예전엔 파트 번호 · 파트 세트의
    //   면만 세어, 세그먼트 세트로 묶인 파트를 「no contact (!)」 로 적고 덱에 없는 파트를 말없이 한 줄로 적었다
    auto label = [&](const std::string& side, int index, long long id) {
        return (side.empty() ? std::string("contact") : side) + "[" + (index >= 0 && index < static_cast<int>(contacts.size()) ? std::to_string(index) : "인클루드의 접촉 " + std::to_string(id)) + "]";
    };
    for (const auto& p : half.parts) {
        std::string line = "  PID " + std::to_string(p.pid) + ": ";
        if (p.contacts.empty()) line += "no contact (!)";
        for (size_t k = 0; k < p.contacts.size(); ++k) line += (k ? ", " : "") + label(p.contacts[k].side, p.contacts[k].index, p.contacts[k].id);
        console.println(line);
    }
    for (const auto& u : half.unresolved)
        if (u.what == "contact") console.warning(label(u.side, u.index, u.id) + " — " + u.why + ". 어느 파트에 걸리는지 위 표에 없다");
    console.println("");
}
