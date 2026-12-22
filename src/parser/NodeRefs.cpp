// 절점을 가리키는 카드 칸 — 매뉴얼로 확정한 갈래만 보는 정본 탐지기(오탐을 내느니 세어만 둔다)
#include "parser/NodeRefs.h"

#include "parser/CardCut.h"
#include "parser/CardFields.h"
#include "parser/DeckScan.h"
#include "parser/ElementCardLayout.h"

#include <algorithm>
#include <cstdlib>
#include <iterator>
#include <sstream>

namespace KooRemapper {
namespace noderefs {
namespace {

using cards::has;
using cards::starts;
using cards::toInt;

using cardcut::Cut;
using cardcut::cut;
using cardcut::isBlank;
using cardcut::isCommentLine;
using cardcut::isKeywordLine;

// 표 ④ 의 줄 — 절점 칸 뒤에 글(이력 `_ID` 의 HEADING)이 올 수 있어 칸 안의 빈칸을 보고 공백 토큰으로 되돌리지 않는다(`cut` 과 다른 점).
// 콤마 줄만 자유형식이다 — `idOnly`(절점 칸이 첫 칸뿐인 줄)에서 첫 콤마가 첫 칸 너머이고 첫 칸이 정수면 그 콤마는 글 속의 것이다
// (「         5corner, left」).
Cut cutNodeLine(const std::string& line, int w, bool idOnly) {
    const std::string body = line.substr(0, line.find('$'));
    Cut c{cards::fieldsFixed(body, w), true};
    const size_t comma = body.find(',');
    int v = 0;
    if (comma == std::string::npos || (idOnly && comma > static_cast<size_t>(w) && toInt(c.f[0], v))) return c;
    return cut(line, w);
}

struct Walker {
    const std::vector<std::string>& L;
    const std::function<bool(int)>& keep;
    Scan& s;
    size_t kwLine = 0;

    static void note(int& n, std::vector<std::string>& kws, const std::string& kw) {
        ++n;
        if (kws.size() < 8 && std::find(kws.begin(), kws.end(), kw) == kws.end()) kws.push_back(kw);
    }
    void looseBlock(const std::string& kw) { note(s.notChecked, s.notCheckedKeywords, kw); }   // `findLoose` 가 읽는 블록
    void skipped(const std::string& kw) {
        looseBlock(kw);
        note(s.unread, s.unreadKeywords, kw);
    }
    // 줄 `li` 의 칸 `idx` 들을 절점 참조로 모은다.
    void take(size_t li, const std::string& kw, const std::vector<int>& idx, int w) {
        const std::string& line = L[li];
        if (cards::hasParameterRef(line)) { skipped(kw); return; }   // &name — 값이 기호다
        const Cut c = cut(line, w);
        for (int q : idx) {
            if (q < 0 || static_cast<size_t>(q) >= c.f.size()) continue;
            int v = 0;
            if (!toInt(c.f[static_cast<size_t>(q)], v) || v <= 0) continue;
            if (keep && !keep(v)) continue;
            Ref r;
            r.line = li;
            r.kwLine = kwLine;
            r.value = v;
            r.width = w;
            r.col = c.fixed ? q * w : -1;
            s.refs.push_back(r);
        }
    }
    // 표 ④ · 보간 구속의 칸 — 고정폭으로 읽는다(`cutNodeLine`). 값이 있는데 정수가 아닌 절점 칸(`&` 매개변수 · 어긋난 줄)은 줄마다 한 번 센다.
    void takeFixed(size_t li, const std::string& kw, const std::vector<int>& idx, int w) {
        const Cut c = cutNodeLine(L[li], w, idx.size() == 1 && idx[0] == 0);
        bool unread = false;
        for (int q : idx) {
            if (static_cast<size_t>(q) >= c.f.size() || c.f[static_cast<size_t>(q)].empty()) continue;
            int v = 0;
            if (!toInt(c.f[static_cast<size_t>(q)], v)) { unread = true; continue; }
            if (v <= 0 || (keep && !keep(v))) continue;
            Ref r;
            r.line = li;
            r.kwLine = kwLine;
            r.value = v;
            r.width = w;
            r.col = c.fixed ? q * w : -1;
            s.refs.push_back(r);
        }
        if (unread) skipped(kw);
    }
};

const NodeLineCard* nodeLineCardOf(const std::string& kw) {
    for (const auto& c : nodeLineCards())
        if (kw == c.keyword) return &c;
    return nullptr;
}

bool isInterpolation(const std::string& kw) {
    return kw == "*CONSTRAINED_INTERPOLATION" || kw == "*CONSTRAINED_INTERPOLATION_LOCAL";
}

}  // namespace

// 칸 자리는 `ModelAssembler::cleanupDeadNodeRefs` 머리말의 매뉴얼 확정표(Vol_I 줄 번호)를 그대로 옮겼다.
// 그 장치는 **고치는** 쪽(빼기·옮기기·보고)이고 이것은 **찾는** 쪽이다. 두 곳이 **같은 표**를 쓴다 — 한 줄짜리 카드
// (`oneFieldCards`) · 정의 카드(`definitionNodeCards`)는 2026-10-16, 세트·세그먼트·이력 목록(`listCardOf`·`listCardFields`)은
// 2026-10-17 에 모았다.
Scan find(const std::vector<std::string>& L, int deckFw, const std::function<bool(int)>& keep) {
    Scan s;
    Walker w{L, keep, s};
    for (size_t i = 0; i < L.size();) {
        if (!isKeywordLine(L[i])) { ++i; continue; }
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(L[i]));
        const int ifw = keywordFieldWidth(L[i], deckFw);   // 8칸 정수 칸이 이 블록에서 갖는 폭(8·10·20)
        const int w10 = ifw >= 20 ? 20 : 10;               // 1-8 칸 표(10칸)의 폭 — long 이면 20
        w.kwLine = i;
        std::vector<size_t> data;
        size_t j = i + 1;
        for (; j < L.size() && !isKeywordLine(L[j]); ++j)
            if (!isCommentLine(L[j])) data.push_back(j);   // 빈 줄도 카드다(제목이 비어 있을 수 있다)
        while (!data.empty() && isBlank(L[data.back()])) data.pop_back();
        i = j;

        // ── `*SET_NODE`·`*SET_SEGMENT` — [제목] · Card 1(SID …) 다음이 멤버(정본 표 `listCardOf` — 헤더의 인용) ──
        //   `_GENERATE`(범위 — 매뉴얼이 빈 번호를 허용한다 234577-234581) · `_ADD`·`_INTERSECT`(세트 ID)는 절점이 아니다
        if (starts(kw, "*SET_NODE") || starts(kw, "*SET_SEGMENT")) {
            const ListCard lc = listCardOf(kw);
            if (lc == ListCard::None) continue;
            const size_t first = listCardHeader(lc, kw);
            for (size_t m = first; m < data.size(); ++m) {
                if (lc == ListCard::SetNodeGeneral) {
                    const Cut c = cut(L[data[m]], w10);
                    if (c.f.empty()) continue;
                    const std::string opt = cards::upper(c.f[0]);
                    if (opt != "NODE" && opt != "DNODE") continue;
                }
                w.take(data[m], kw, listCardFields(lc), w10);
            }
            continue;
        }
        // ── 줄마다 절점 칸이 있는 카드(정본 표 ④ `nodeLineCards`) — 온도 · 열 하중 · 이력 _ID · _LOCAL · 선형 구속 · 점용접 ──
        if (const NodeLineCard* nl = nodeLineCardOf(kw)) {
            for (size_t m = nl->head + nl->line; m < data.size(); m += nl->group) w.takeFixed(data[m], kw, nl->fields, w10);
            continue;
        }
        // ── 보간 구속 — Card 1 의 DNID(칸 2)는 절점 · Card 2(`_LOCAL` 이면 Card 3 과 짝)의 INID(칸 1)는 ITYP(칸 5) 0 이면 절점,
        //    1 이면 절점 세트 ID 다(Vol_I 54076 — 블록 하나가 구속 하나) ──
        if (isInterpolation(kw)) {
            if (data.empty()) continue;
            w.takeFixed(data[0], kw, {1}, w10);
            const Cut c1 = cutNodeLine(L[data[0]], w10, false);
            int ityp = 0;
            if (c1.f.size() > 4 && !c1.f[4].empty() && !toInt(c1.f[4], ityp)) { w.skipped(kw); continue; }   // 매개변수 — INID 의 뜻을 모른다
            if (ityp == 1) continue;
            for (size_t m = 1; m < data.size(); m += (kw == "*CONSTRAINED_INTERPOLATION_LOCAL" ? 2 : 1)) w.takeFixed(data[m], kw, {0}, w10);
            continue;
        }
        // ── 칸 하나가 절점인 한 줄짜리 카드 — 이름이 **정확히** 같을 때만(정본 표 `oneFieldCards`) ─────
        //   `_ID`·`_BIRTH_DEATH` 등은 카드가 한 장 더 붙어 「줄 하나 = 카드 하나」가 아니다 → 세어만 둔다.
        bool done = false;
        for (const auto& o : oneFieldCards()) {
            if (!starts(kw, o.keyword)) continue;
            done = true;
            if (kw != o.keyword) { w.looseBlock(kw); break; }
            const int wd = o.eightWide ? ifw : w10;
            const bool prescribed = (kw == "*BOUNDARY_PRESCRIBED_MOTION_NODE");
            for (size_t m = 0; m < data.size(); ++m) {
                w.take(data[m], kw, {o.field}, wd);
                if (!prescribed) continue;
                // |DOF| = 9·10·11 이거나 VAD = 4 면 Card 3(OFFSET1 OFFSET2 LRB NODE1 NODE2)이 따라온다 —
                // 그 줄을 다음 Card 1 로 읽지 않는다. 그 카드의 NODE1·NODE2 는 보지 않았다고 센다(`findLoose` 가 읽는다).
                const Cut c = cut(L[data[m]], w10);
                int dof = 0, vad = 0;
                const bool hasDof = c.f.size() > 1 && toInt(c.f[1], dof);
                if (c.f.size() > 2) toInt(c.f[2], vad);
                if (hasDof && ((std::abs(dof) >= 9 && std::abs(dof) <= 11) || vad == 4)) {
                    ++m;
                    w.looseBlock(kw);
                }
            }
            break;
        }
        if (done) continue;
        // ── 칸 1-8 이 모두 절점인 목록 — `*DATABASE_HISTORY_NODE` Card 1a (정본 표 `listCardOf`) ──
        if (listCardOf(kw) == ListCard::HistoryNode) {
            for (size_t m = 0; m < data.size(); ++m) w.take(data[m], kw, listCardFields(ListCard::HistoryNode), w10);
            continue;
        }
        if (starts(kw, "*DATABASE_HISTORY_NODE")) {
            if (!has(kw, "_SET")) w.skipped(kw);   // _SET 은 세트 ID 다 · _ID · _LOCAL 은 위 표 ④ 가 읽는다 — 그 밖의 꼴만 센다
            continue;
        }
        // ── CNRB 의 PNODE(칸 4 · 61032-61057) · 좌표계 절점(칸 2-4 · 128642-128690) ──────────────
        //   옵션이 없는 맨 키워드는 Card 1 만 있어 **줄마다 정의 하나**다 — 모든 줄을 본다(재결속이 뒤 정의의 PNODE 를
        //   놓치면 조용히 틀린다). 옵션(TITLE·SPC·INERTIA)이 붙으면 카드 세트 길이가 달라 **첫 정의만** 본다(놓치는 쪽).
        bool defDone = false;
        for (const auto& dc : definitionNodeCards()) {
            if (!starts(kw, dc.keyword)) continue;
            defDone = true;
            if (kw == dc.keyword) {
                for (size_t m = 0; m < data.size(); ++m) w.take(data[m], kw, dc.fields, w10);
            } else {
                const size_t k = static_cast<size_t>(cards::titleLines(kw));
                if (k < data.size()) w.take(data[k], kw, dc.fields, w10);
            }
            break;
        }
        if (defDone) continue;
        // ── 절점을 무는 줄 알지만 칸 뜻이 변종마다 갈리는 카드 — 세어만 둔다 ──────────
        //   `*CONSTRAINED_JOINT_STIFFNESS_*` 의 첫 칸은 JSID 다 · `_ID`·`_FAILURE` 가 카드를 더 붙인다 ·
        //   보 족은 격자 리더가 담지 않는다. 점용접은 표 ④ 밖의 꼴만 여기 온다.
        if (starts(kw, "*CONSTRAINED_JOINT_") || starts(kw, "*CONSTRAINED_SPOTWELD") ||
            starts(kw, "*ELEMENT_BEAM") || starts(kw, "*ELEMENT_DISCRETE") || starts(kw, "*ELEMENT_SEATBELT")) {
            w.looseBlock(kw);
            continue;
        }
    }
    return s;
}

namespace {

// 보 · 이산 · 안전띠 요소 블록 — 칸 자리는 공용 판정기(`auxElementCard` · `auxCardReadings`)가 안다. Card 1 의 절점 칸만 본다
// (안전띠 SLEN 이 E16 이라 N3 · N4 는 57-72열이다 — 예전엔 10칸으로 잘라 칸 2-7 을 봐서, 칸이 어긋나면 공백 토큰이
// 우연히 맞고 맞아떨어지면 엉뚱한 칸이었으며 SBRID · 보의 릴리즈 칸을 절점으로 셌다 · 2026-11-07). 줄이 두 가지로 읽혀
// 갈리면(정수 폭으로 쓴 안전띠 줄) **어느 읽기로든** 지운 절점을 물면 적는다 — 이 길은 줄을 지우지 않고 사람이 볼 항목만
// 남긴다(사용자 결정 「둘 다 남긴다」). 옵션 카드의 절점(보 `_WARPAGE` 의 SN1 · SN2 · `_ELBOW` 의 MN)도 그 칸만 본다 — 예전엔
// 칸 자리를 몰라 그 블록의 정수를 다 보아 EID · 릴리즈 칸이 지운 절점 번호와 같으면 거짓으로 적었다(셋째 묶음). 칸 자리를
// 모르는 것(모르는 옵션 · `_ACCELEROMETER` 같은 별개 키워드)은 줄의 정수를 **전부** 본다 — 넘치게 센다(사람이 볼 줄이 늘 뿐
// 지운 절점을 무는 줄을 놓치지 않는다).
void looseElements(Walker& w, const std::string& kw, int deckFw) {
    const std::vector<std::string>& L = w.L;
    const AuxElementCard a = auxElementCard(L[w.kwLine]);
    const bool exact = a.supported && a.family != AuxFamily::NONE;
    const int afw = keywordFieldWidth(L[w.kwLine], deckFw);
    int cardLeft = 0;                    // 지금 카드의 남은 줄(빈 줄도 카드 안에서는 카드다)
    for (size_t li = w.kwLine + 1; li < L.size() && !isKeywordLine(L[li]); ++li) {
        const std::string& ln = L[li];
        const bool blank = isBlank(ln);
        if (isCommentLine(ln) || (blank && cardLeft == 0)) continue;
        std::vector<int> v;
        if (exact) {
            const bool card1 = (cardLeft == 0);
            if (card1) cardLeft = a.lines;
            const int cardLine = a.lines - cardLeft;   // 카드 안 몇째 줄(0 = Card 1)
            --cardLeft;
            if (blank) continue;                       // 빈 줄 — 절점 칸이 없다
            if (!card1) {                              // 옵션 카드 — 절점 칸이 있는 줄만(WARPAGE 의 SN · ELBOW 의 MN)
                v = auxOptNodesOf(a, cardLine, ln, afw);
            } else {
                const AuxCardReadings rd = auxCardReadings(a, ln, afw);
                v = auxNodesUnion(a, rd);
                // 칸으로 읽지 못한 줄(쓰는 칸에 빈칸) — 칸으로는 절점을 모른다. 줄의 정수 가운데 지운 절점 번호가 있으면 사람이 볼
                // 줄로 올린다(지키는 쪽과 같은 넘치게 세기 · 2026-11-08)
                if (auxLineUnreadable(rd) && std::none_of(v.begin(), v.end(), w.keep)) v = auxLineInts(rd, ln);
            }
        } else {
            if (blank) continue;
            deckscan::harvestInts(ln, v);
        }
        if (cards::hasParameterRef(ln)) w.skipped(kw);
        deckscan::sortUnique(v);
        for (int n : v)
            if (n > 0 && w.keep(n)) w.s.refs.push_back({li, w.kwLine, n, -1, 0});
    }
}

// 절점 칸이 든 줄의 자리 — 카드 한 벌의 줄 수 · 그 벌에서 절점 칸이 든 줄 · 그 칸. 자리를 모르면 group 0(줄의 정수를 다 본다)
struct LooseCard { size_t group = 0, line = 0; std::vector<int> fields; };

// 조인트 · 점용접 · 한 칸 카드의 변종 한 이름의 자리. 절점 칸이 없는 카드면 false
bool looseCardOf(const std::string& kw, LooseCard& c) {
    const size_t id = has(kw, "_ID") ? 1 : 0;   // ID · HEADING 줄이 Card 1 앞에 온다(옵션 차례는 자유)
    if (starts(kw, "*CONSTRAINED_JOINT_")) {
        // 좌표로 주는 조인트(`_COOR_` — Vol_I 56554)와 조인트 강성(JSID PIDA PIDB … 57301) · 사용자 힘(FID JID … 58778)에는 절점 칸이 없다
        if (starts(kw, "*CONSTRAINED_JOINT_COOR") || starts(kw, "*CONSTRAINED_JOINT_STIFFNESS") || starts(kw, "*CONSTRAINED_JOINT_USER_FORCE"))
            return false;
        // [ID] / N1 … N6 RPS DAMP / [PARM LCID TYPE …] / [RAID LST] / [CID TFAIL … · NXX …]                      55496-55560
        size_t extra = has(kw, "_LOCAL") ? 1 : 0;
        for (const char* t : {"_MOTOR", "_GEARS", "_RACK_AND_PINION", "_PULLEY", "_SCREW"})
            if (has(kw, t)) { ++extra; break; }
        if (has(kw, "_FAILURE")) extra += 2;
        c = {id + 1 + extra, id, {0, 1, 2, 3, 4, 5}};
        return true;
    }
    if (starts(kw, "*CONSTRAINED_SPOTWELD")) { c = {1, 0, {0, 1}}; return true; }   // 표 ④ 밖의 꼴 — N1 N2 가 첫 두 칸(65365-65450)
    if (starts(kw, "*ELEMENT_MASS")) {
        if (has(kw, "_PART") || has(kw, "_NODE_SET")) return false;   // 파트 · 세트 ID 다(160135-160207)
        if (kw == "*ELEMENT_MASS_MATRIX") c = {4, 0, {1}};            // EID ID CID / M11 … 세 줄(159941-160030)
        return true;
    }
    const size_t bd = has(kw, "_BIRTH_DEATH") ? 1 : 0;
    if (starts(kw, "*BOUNDARY_SPC_NODE") && kw.size() == std::string("*BOUNDARY_SPC_NODE").size() + 3 * id + 12 * bd)
        c = {id + 1 + bd, id, {0}};                                   // [ID] / NID CID … / [BIRTH DEATH]              46930-47060
    return true;
}

}  // namespace

Scan findLoose(const std::vector<std::string>& L, int deckFw, const std::function<bool(int)>& keep) {
    Scan s;
    Walker w{L, keep, s};
    for (const auto& b : cardcut::blocks(L)) {
        const std::string& kw = b.kw;
        w.kwLine = b.kwLine;
        if (starts(kw, "*ELEMENT_BEAM") || starts(kw, "*ELEMENT_DISCRETE") || starts(kw, "*ELEMENT_SEATBELT")) {
            looseElements(w, kw, deckFw);
            continue;
        }
        const int w10 = keywordFieldWidth(L[b.kwLine], deckFw) >= 20 ? 20 : 10;
        const bool motionId = kw == "*BOUNDARY_PRESCRIBED_MOTION_NODE_ID";
        if (motionId || kw == "*BOUNDARY_PRESCRIBED_MOTION_NODE") {
            // [ID · HEADING] / TYPEID DOF VAD … / [OFFSET1 OFFSET2 LRB NODE1 NODE2 — |DOF| = 9 · 10 · 11 이거나 VAD = 4](43300-43420).
            // 맨 이름의 TYPEID 는 `find` 가 읽었다
            for (size_t m = motionId; m < b.data.size(); m += 1 + motionId) {
                if (motionId) w.take(b.data[m], kw, {0}, w10);
                const Cut c1 = cut(L[b.data[m]], w10);
                int dof = 0, vad = 0;
                if (c1.f.size() > 1) toInt(c1.f[1], dof);
                if (c1.f.size() > 2) toInt(c1.f[2], vad);
                if (((std::abs(dof) >= 9 && std::abs(dof) <= 11) || vad == 4) && ++m < b.data.size()) w.take(b.data[m], kw, {3, 4}, w10);
            }
            continue;
        }
        const bool variant = std::any_of(oneFieldCards().begin(), oneFieldCards().end(),
                                         [&](const OneFieldCard& o) { return starts(kw, o.keyword) && kw != o.keyword; });
        if (!variant && !starts(kw, "*CONSTRAINED_JOINT_") && (!starts(kw, "*CONSTRAINED_SPOTWELD") || isNodeLineCard(kw))) continue;
        LooseCard c;
        if (!looseCardOf(kw, c)) continue;
        if (c.group > 0) {
            for (size_t m = c.line; m < b.data.size(); m += c.group) w.take(b.data[m], kw, c.fields, w10);
            continue;
        }
        for (size_t li : b.data) {   // 자리를 모르는 변종 — 그 줄의 정수를 다 본다
            if (cards::hasParameterRef(L[li])) w.skipped(kw);
            std::vector<int> v;
            deckscan::harvestInts(L[li], v);
            deckscan::sortUnique(v);
            for (int n : v)
                if (n > 0 && keep(n)) s.refs.push_back({li, b.kwLine, n, -1, 0});
        }
    }
    return s;
}

ListCard listCardOf(const std::string& kw) {
    if (starts(kw, "*SET_NODE")) {
        if (has(kw, "_GENERAL")) return ListCard::SetNodeGeneral;   // 분류기는 OPAQUE 로 본다 — 줄마다 OPTION 을 본다
        switch (deckscan::classifySetNode(kw)) {
            case deckscan::SetKind::LIST:   return ListCard::SetNodeList;
            case deckscan::SetKind::COLUMN: return ListCard::SetNodeColumn;
            default:                        return ListCard::None;       // _GENERATE · _ADD · _INTERSECT · _INTERVAL
        }
    }
    if (starts(kw, "*SET_SEGMENT")) {
        if (has(kw, "_GENERAL") || has(kw, "_ADD") || has(kw, "_INTERSECT")) return ListCard::None;
        return ListCard::SetSegment;
    }
    if (kw == "*DATABASE_HISTORY_NODE") return ListCard::HistoryNode;
    return ListCard::None;
}

const std::vector<int>& listCardFields(ListCard c) {
    static const std::vector<int> eight = {0, 1, 2, 3, 4, 5, 6, 7};
    static const std::vector<int> one = {0};
    static const std::vector<int> general = {1, 2, 3, 4, 5, 6, 7};
    static const std::vector<int> segment = {0, 1, 2, 3};
    static const std::vector<int> none = {};
    switch (c) {
        case ListCard::SetNodeList:    return eight;
        case ListCard::SetNodeColumn:  return one;
        case ListCard::SetNodeGeneral: return general;
        case ListCard::SetSegment:     return segment;
        case ListCard::HistoryNode:    return eight;
        case ListCard::None:           return none;
    }
    return none;
}

size_t listCardHeader(ListCard c, const std::string& kw) {
    if (c == ListCard::HistoryNode || c == ListCard::None) return 0;
    return static_cast<size_t>(cards::titleLines(kw)) + 1;
}

const std::vector<OneFieldCard>& oneFieldCards() {
    static const std::vector<OneFieldCard> t = {
        {"*BOUNDARY_SPC_NODE", 0, false},                // NID              Vol_I 46945-47012
        {"*LOAD_NODE_POINT", 0, false},                  // NID              207114-207168
        {"*INITIAL_VELOCITY_NODE", 0, false},            // NID              192116-192161
        {"*CONSTRAINED_EXTRA_NODES_NODE", 1, false},     // PID NID          52799-52849
        {"*ELEMENT_MASS", 1, true},                      // EID NID(8칸 표)  159866-159930
        {"*BOUNDARY_PRESCRIBED_MOTION_NODE", 0, false},  // TYPEID           43306-43420
    };
    return t;
}

const std::vector<DefinitionNodeCard>& definitionNodeCards() {
    static const std::vector<DefinitionNodeCard> t = {
        {"*CONSTRAINED_NODAL_RIGID_BODY", {3}},          // PID CID NSID PNODE … 61032-61057
        {"*DEFINE_COORDINATE_NODES", {1, 2, 3}},         // CID N1 N2 N3 …      128642-128690
    };
    return t;
}

const std::vector<NodeLineCard>& nodeLineCards() {
    static const std::vector<NodeLineCard> t = {
        {"*INITIAL_TEMPERATURE_NODE", 0, 1, 0, {0}},           // NID TEMP LOC                Vol_I 191142-191190
        {"*BOUNDARY_TEMPERATURE_NODE", 0, 1, 0, {0}},          // NID TLCID TMULT LOC …       47914-47990
        {"*LOAD_THERMAL_CONSTANT_NODE", 0, 1, 0, {0}},         // NID T                       212433-212460
        {"*LOAD_THERMAL_VARIABLE_NODE", 0, 1, 0, {0}},         // NID TS TB LCID              213431-213460
        {"*DATABASE_HISTORY_NODE_ID", 0, 1, 0, {0}},           // ID HEADING(Card 1b)         122066-122200
        {"*DATABASE_HISTORY_NODE_LOCAL", 0, 1, 0, {0}},        // ID CID REF HFO(Card 1c)
        {"*DATABASE_HISTORY_NODE_LOCAL_ID", 0, 2, 0, {0}},     // Card 1c + HEADING(Card 1c.1)
        {"*CONSTRAINED_LINEAR_GLOBAL", 1, 1, 0, {0}},          // LCID / NID DOF COEF …       60210-60300
        {"*CONSTRAINED_LINEAR_LOCAL", 1, 1, 0, {0}},           // LCID / NID DOF CID COEF …   60428-60520
        {"*CONSTRAINED_SPOTWELD", 0, 1, 0, {0, 1}},            // N1 N2 SN SS N M TF EP       65365-65450
        {"*CONSTRAINED_SPOTWELD_ID", 0, 2, 1, {0, 1}},         // WID / N1 N2 …
        {"*CONSTRAINED_SPOTWELD_FILTERED_FORCE", 0, 2, 0, {0, 1}},      // N1 N2 … / NF TW
        {"*CONSTRAINED_SPOTWELD_ID_FILTERED_FORCE", 0, 3, 1, {0, 1}},   // WID / N1 N2 … / NF TW
        {"*CONSTRAINED_SPOTWELD_FILTERED_FORCE_ID", 0, 3, 1, {0, 1}},   // (옵션 차례는 자유)
    };
    return t;
}

bool isNodeLineCard(const std::string& kw) { return nodeLineCardOf(kw) != nullptr || isInterpolation(kw); }

std::vector<NodeLineHit> hitsByLine(const std::vector<std::string>& lines, const Scan& s) {
    std::vector<NodeLineHit> out;
    for (const auto& r : s.refs) {
        if (!out.empty() && out.back().refs.front().line == r.line) { out.back().refs.push_back(r); continue; }
        out.push_back({keywordOf(lines, r), {r}});
    }
    return out;
}

DeadLines deadLines(const std::vector<std::string>& lines, int deckFw, const std::function<bool(int)>& dead, bool everyCard) {
    DeadLines d;
    const Scan known = find(lines, deckFw, dead), loose = findLoose(lines, deckFw, dead);
    d.hits = hitsByLine(lines, known);
    if (everyCard) {
        auto more = hitsByLine(lines, loose);
        d.hits.insert(d.hits.end(), std::make_move_iterator(more.begin()), std::make_move_iterator(more.end()));
        std::sort(d.hits.begin(), d.hits.end(), [](const NodeLineHit& a, const NodeLineHit& b) { return a.refs.front().line < b.refs.front().line; });
    } else {
        d.hits.erase(std::remove_if(d.hits.begin(), d.hits.end(), [](const NodeLineHit& h) { return !isNodeLineCard(h.keyword); }), d.hits.end());
    }
    d.unread = known.unread + loose.unread;
    d.unreadKeywords = known.unreadKeywords;
    auto name = [&](const std::string& kw) {
        if (d.unreadKeywords.size() < 8 && std::find(d.unreadKeywords.begin(), d.unreadKeywords.end(), kw) == d.unreadKeywords.end())
            d.unreadKeywords.push_back(kw);
    };
    for (const auto& kw : loose.unreadKeywords) name(kw);
    // 절점 칸이 있는데 위 표들이 읽지 않는 카드 — 지운 절점과 같은 번호가 든 줄만 센다(막지 않는다 · 어느 op 도 읽지 않는 칸이다)
    //   LCID SF AT N1 … N8(Vol_I 208520 · 209362) · VID NODET NODEH(154752) · NID NSID(63464) · N1 N2 TF(63110) · NID NUMCN / CNi Wi …(61927) · EID N1 N2(160234)
    static const char* const kOutside[] = {"*LOAD_SEGMENT", "*LOAD_SEGMENT_ID", "*LOAD_SEGMENT_NONUNIFORM", "*LOAD_SEGMENT_NONUNIFORM_ID",
                                           "*DEFINE_VECTOR_NODES", "*CONSTRAINED_SHELL_TO_SOLID", "*CONSTRAINED_RIVET", "*CONSTRAINED_RIVET_ID",
                                           "*CONSTRAINED_NODE_INTERPOLATION", "*ELEMENT_PLOTEL"};
    // `*LOAD_NODE_POINT` 의 M1 · M2 · M3(칸 6-8)은 DOF = ±4 · ±8(따라가는 힘 · 모멘트)일 때만 절점이다(207130-207200)
    for (const auto& b : cardcut::blocks(lines)) {
        const bool follower = b.kw == "*LOAD_NODE_POINT";
        if (!follower && std::find(std::begin(kOutside), std::end(kOutside), b.kw) == std::end(kOutside)) continue;
        const int w10 = keywordFieldWidth(lines[b.kwLine], deckFw) >= 20 ? 20 : 10;
        for (size_t li : b.data) {
            std::vector<int> v;
            if (follower) {
                const Cut c = cut(lines[li], w10);
                int dof = 0, n = 0;
                if (c.f.size() < 6 || !toInt(c.f[1], dof) || (std::abs(dof) != 4 && std::abs(dof) != 8)) continue;
                for (size_t q = 5; q < c.f.size() && q < 8; ++q)
                    if (toInt(c.f[q], n)) v.push_back(n);
            } else {
                deckscan::harvestInts(lines[li], v);
            }
            if (std::none_of(v.begin(), v.end(), dead)) continue;
            ++d.unread;
            name(b.kw);
        }
    }
    return d;
}

std::string unreadWarning(const std::string& op, const DeadLines& d) {
    if (d.unread == 0) return std::string();
    std::string s = "  [WARN] " + op + ": 절점 칸을 읽지 못한 줄 " + std::to_string(d.unread) + "(";
    for (size_t k = 0; k < d.unreadKeywords.size(); ++k) s += (k ? " · " : "") + d.unreadKeywords[k];
    return s + ") — 매개변수(&) 칸이거나 이 검사가 읽지 않는 카드입니다. 지운 노드를 가리키는지 직접 확인하세요";
}

std::string hitNodes(const NodeLineHit& h) {
    std::vector<int> v;
    for (const auto& r : h.refs)
        if (std::find(v.begin(), v.end(), r.value) == v.end()) v.push_back(r.value);
    std::string s;
    for (int n : v) s += (s.empty() ? "" : ", ") + std::to_string(n);
    return s;
}

std::vector<SetLine> interpolationSets(const std::vector<std::string>& lines, const std::string& kw, const std::vector<size_t>& data, int w10) {
    std::vector<SetLine> out;
    if (!isInterpolation(kw) || data.empty()) return out;
    const Cut c1 = cut(lines[data[0]], w10);
    if (c1.f.size() <= 4 || std::strtod(c1.f[4].c_str(), nullptr) != 1.0) return out;   // 「1」 · 「1.0」
    for (size_t m = 1; m < data.size(); m += (kw == "*CONSTRAINED_INTERPOLATION_LOCAL" ? 2 : 1)) {
        const Cut c = cut(lines[data[m]], w10);
        if (c.f.empty() || c.f[0].empty()) continue;
        SetLine x{data[m], 0};
        if (!toInt(c.f[0], x.sid) || x.sid < 0) x.sid = 0;
        out.push_back(x);
    }
    return out;
}

bool mayReference(const std::string& kw) {
    // `find` 가 칸을 읽는 갈래 — 위 가지들과 같은 이름이어야 한다.
    static const char* const kFam[] = {
        "*SET_NODE", "*SET_SEGMENT", "*BOUNDARY_SPC_NODE", "*LOAD_NODE_POINT", "*INITIAL_VELOCITY_NODE",
        "*CONSTRAINED_EXTRA_NODES_NODE", "*ELEMENT_MASS", "*BOUNDARY_PRESCRIBED_MOTION_NODE",
        "*DATABASE_HISTORY_NODE", "*CONSTRAINED_NODAL_RIGID_BODY", "*DEFINE_COORDINATE_NODES",
    };
    for (const char* f : kFam)
        if (starts(kw, f)) return true;
    return isNodeLineCard(kw);
}

std::string keywordOf(const std::vector<std::string>& lines, const Ref& r) {
    if (r.kwLine >= lines.size()) return std::string();
    return deckscan::kwBare(deckscan::keywordToken(lines[r.kwLine]));
}

std::vector<int> defined(const std::vector<std::string>& L, int deckFw, bool* anyNodeBlock) {
    std::vector<int> out;
    bool any = false;
    for (size_t i = 0; i < L.size(); ++i) {
        if (!isKeywordLine(L[i])) continue;
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(L[i]));
        if (!starts(kw, "*NODE")) continue;
        const bool plain = (kw == "*NODE");
        if (plain) any = true;
        const int fw = keywordFieldWidth(L[i], deckFw);
        for (size_t j = i + 1; j < L.size() && !isKeywordLine(L[j]); ++j) {
            const std::string& ln = L[j];
            if (isCommentLine(ln) || isBlank(ln)) continue;
            int v = 0;
            if (plain) {
                double xyz[3];
                if (deckscan::readNodeLine(ln, fw, v, xyz) && v > 0) out.push_back(v);
                continue;
            }
            // `*NODE_RIGID_SURFACE` 등 — 칸 뜻을 단정하지 않고 첫 칸을 두 길로 **넘치게** 모은다.
            const auto f = cards::fieldsFixed(ln, fw);
            if (!f.empty() && toInt(f[0], v) && v > 0) out.push_back(v);
            std::istringstream iss(ln);
            std::string t;
            if (iss >> t && toInt(t, v) && v > 0) out.push_back(v);
        }
    }
    deckscan::sortUnique(out);
    if (anyNodeBlock) *anyNodeBlock = any;
    return out;
}

}  // namespace noderefs
}  // namespace KooRemapper
