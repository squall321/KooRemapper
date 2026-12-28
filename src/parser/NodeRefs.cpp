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

using cards::flagInt;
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
    bool realForm = false;   // 절점 칸의 `17.0` 도 17 이다
    size_t kwLine = 0;

    bool id(const std::string& t, int& v) const { return realForm ? flagInt(t, v) : toInt(t, v); }
    static void note(int& n, std::vector<std::string>& kws, const std::string& kw) {
        ++n;
        if (kws.size() < 8 && std::find(kws.begin(), kws.end(), kw) == kws.end()) kws.push_back(kw);
    }
    void looseBlock(const std::string& kw) { note(s.notChecked, s.notCheckedKeywords, kw); }   // `findLoose` 가 읽는 블록
    void skipped(const std::string& kw) {
        looseBlock(kw);
        note(s.unread, s.unreadKeywords, kw);
    }
    // 줄 `li` 의 칸 `idx` 들을 절점 참조로 모은다. signedId — 음수로 적어도 같은 절점인 칸(CNRB 의 PNODE)
    void take(size_t li, const std::string& kw, const std::vector<int>& idx, int w, bool signedId = false) {
        const std::string& line = L[li];
        if (cards::hasParameterRef(line)) { skipped(kw); return; }   // &name — 값이 기호다
        const Cut c = cut(line, w);
        for (int q : idx) {
            if (q < 0 || static_cast<size_t>(q) >= c.f.size()) continue;
            int v = 0;
            if (!id(c.f[static_cast<size_t>(q)], v)) continue;
            const bool minus = signedId && v < 0;
            if (minus) v = -v;
            if (v <= 0 || (keep && !keep(v))) continue;
            Ref r;
            r.minus = minus;
            r.line = li;
            r.kwLine = kwLine;
            r.value = v;
            r.width = w;
            r.col = c.fixed ? q * w : -1;
            r.field = q;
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
            if (!id(c.f[static_cast<size_t>(q)], v)) { unread = true; continue; }
            if (v <= 0 || (keep && !keep(v))) continue;
            Ref r;
            r.line = li;
            r.kwLine = kwLine;
            r.value = v;
            r.width = w;
            r.col = c.fixed ? q * w : -1;
            r.field = q;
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
Scan find(const std::vector<std::string>& L, int deckFw, const std::function<bool(int)>& keep, bool realForm) {
    Scan s;
    Walker w{L, keep, s, realForm};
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
                if (!generalNodeRow(lc, cut(L[data[m]], w10).f)) continue;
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
            if (c1.f.size() > 4 && !c1.f[4].empty() && !flagInt(c1.f[4], ityp)) { w.skipped(kw); continue; }   // 매개변수 — INID 의 뜻을 모른다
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
                const bool hasDof = c.f.size() > 1 && flagInt(c.f[1], dof);
                if (c.f.size() > 2) flagInt(c.f[2], vad);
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
                for (size_t m = 0; m < data.size(); ++m) w.take(data[m], kw, dc.fields, w10, dc.signedId);
            } else {
                const size_t k = static_cast<size_t>(cards::titleLines(kw));
                if (k < data.size()) w.take(data[k], kw, dc.fields, w10, dc.signedId);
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
// 모르는 것(모르는 옵션)은 줄의 정수를 **전부** 본다 — 넘치게 센다(사람이 볼 줄이 늘 뿐 지운 절점을 무는 줄을 놓치지
// 않는다). 안전띠의 `_ACCELEROMETER` 같은 별개 키워드는 `outsideCard` 가 제 칸만 읽는다.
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

// ── 표 ⑤ — `find` 가 보지 않는(info --strict · rebind 는 모르는) 카드의 절점 칸. 절점을 지우는 op 만 읽는다(2026-12-22 둘째 검토) ──────────
//   예전엔 안전띠의 다섯 카드를 줄의 정수로 다 보아 ID · 표지 칸이 지운 절점 번호와 같으면 헛 rc 1 이었고, 나머지는 이름 열만 [WARN] 이고 그 밖은
//   말이 없었다(없는 절점을 가리키는 덱을 rc 0 으로 냈다). 칸 자리는 Vol_I 의 카드 표다(숫자는 그 줄 번호).
struct RowCard { const char* keyword; size_t head, group, line; std::vector<int> fields; bool eightWide; };
const std::vector<RowCard>& outsideRows() {
    static const std::vector<RowCard> t = {
        {"*DEFINE_VECTOR_NODES", 0, 1, 0, {1, 2}, false},                       // VID NODET NODEH                     154752
        {"*DEFINE_COORDINATE_VECTOR", 0, 1, 0, {7}, false},                     // CID XX YX ZX XV YV ZV NID           129160
        {"*CONSTRAINED_SHELL_TO_SOLID", 0, 1, 0, {0}, false},                   // NID NSID                            63464
        {"*CONSTRAINED_RIVET", 0, 1, 0, {0, 1}, false},                         // N1 N2 TF                            63110
        {"*CONSTRAINED_RIVET_ID", 0, 2, 1, {0, 1}, false},                      // RID / N1 N2 TF
        {"*CONSTRAINED_ADAPTIVITY", 0, 1, 0, {0, 1, 2}, false},                 // DNID NID1 NID2                      51650
        {"*CONSTRAINED_SPLINE", 1, 1, 0, {0}, false},                           // SPLID DLRATIO / NID DOF             65253
        {"*ELEMENT_PLOTEL", 0, 1, 0, {1, 2}, true},                             // EID N1 N2(1-10 칸)                  160234
        {"*ELEMENT_INERTIA", 0, 2, 0, {1}, true},                               // EID NID CSID / IXX …                158639
        {"*ELEMENT_INERTIA_OFFSET", 0, 3, 0, {1}, true},                        // … / X-OFF …
        {"*ELEMENT_SEATBELT_ACCELEROMETER", 0, 1, 0, {1, 2, 3}, false},         // SBACID NID1 NID2 NID3 IGRAV …       160491
        {"*ELEMENT_SEATBELT_RETRACTOR", 0, 2, 0, {1}, false},                   // SBRID SBRNID SBID SID1 … / TDEL …   160940
        {"*ELEMENT_SEATBELT_PRETENSIONER", 0, 2, 0, {}, false},                 // SBPRID SBPRTY SBSID1 … / SBRID TIME … — 절점 칸이 없다 160600
        {"*BOUNDARY_CONVECTION_SEGMENT", 0, 2, 0, {0, 1, 2, 3}, false},         // N1 … N4 / HLCID …                   40206
        {"*BOUNDARY_RADIATION_SEGMENT", 0, 2, 0, {0, 1, 2, 3}, false},          // N1 … N4 TYPE / FLCID …              46025
        {"*BOUNDARY_RADIATION_SEGMENT_VF_READ", 0, 2, 0, {0, 1, 2, 3}, false},  // N1 … N4 TYPE BLOCK NINT / SELCID …  46211
        {"*BOUNDARY_RADIATION_SEGMENT_VF_CALCULATE", 0, 2, 0, {0, 1, 2, 3}, false},
        {"*LOAD_SEGMENT_NONUNIFORM", 0, 3, 1, {0, 1, 2, 3, 4, 5, 6, 7}, false},     // LCID … / N1 … N8 / P1 …         209362
        {"*LOAD_SEGMENT_NONUNIFORM_ID", 1, 3, 1, {0, 1, 2, 3, 4, 5, 6, 7}, false},  // ID 한 줄 뒤에 세 줄씩
        {"*LOAD_BLAST_SEGMENT", 0, 1, 0, {1, 2, 3, 4}, false},                  // BID N1 … N4 ALEPID …                203464
        {"*LOAD_MOTION_NODE", 0, 1, 0, {0, 5}, false},                          // NODE1 DOF1 LCID SF CID1 NODE2 …     206718
        {"*TERMINATION_NODE", 0, 1, 0, {0}, false},                             // NID STOP MAXC MINC                  239594
        {"*SENSOR_DEFINE_NODE", 0, 1, 0, {1, 2}, false},                        // SENSID NODE1 NODE2 VID CTYPE        231537
        {"*SENSOR_DEFINE_NODE_UPDATE", 0, 2, 0, {1, 2}, false},                 // … / BIRTH DEATH DTUPD
    };
    return t;
}

// 표 ⑤ 의 카드를 읽는다 — 이름을 알면 참(절점 칸이 없는 꼴도 참이다)
bool outsideCard(Walker& w, const std::string& kw, const std::vector<size_t>& d, int w10, int ifw) {
    const std::vector<std::string>& L = w.L;
    auto field = [&](size_t m, int q) {          // 정수 칸(없거나 못 읽으면 0) — 실수 꼴로 적은 정수도(`flagInt` · CMO 는 형이 F 다)
        int v = 0;
        if (m >= d.size()) return 0;
        const Cut c = cut(L[d[m]], w10);
        return static_cast<size_t>(q) < c.f.size() && flagInt(c.f[static_cast<size_t>(q)], v) ? v : 0;
    };
    auto at = [&](size_t m, const std::vector<int>& idx, int width, bool signedId = false) {
        if (m >= d.size()) return;
        const Cut c = cut(L[d[m]], width);
        bool unread = false;
        for (int q : idx) {
            if (static_cast<size_t>(q) >= c.f.size()) continue;
            const std::string& t = c.f[static_cast<size_t>(q)];
            int v = 0;
            if (t.find('&') != std::string::npos) unread = true;   // 매개변수 — 값을 모른다(다른 칸의 & 는 묻지 않는다)
            else if (w.id(t, v) && (v > 0 || (signedId && v < 0)) && w.keep(std::abs(v)))
                w.s.refs.push_back({d[m], w.kwLine, std::abs(v), c.fixed ? q * width : -1, width, q, v < 0});
        }
        if (unread) w.skipped(kw);
    };
    const size_t title = kw.size() > 6 && kw.compare(kw.size() - 6, 6, "_TITLE") == 0 && starts(kw, "*DEFINE_") ? 1 : 0;   // *DEFINE 의 제목 줄은 정의마다
    const std::string base = title ? kw.substr(0, kw.size() - 6) : kw;
    for (const auto& r : outsideRows()) {
        if (base != r.keyword) continue;
        if (!r.fields.empty())
            for (size_t m = r.head + r.line + title; m < d.size(); m += r.group + title) at(m, r.fields, r.eightWide ? ifw : w10);
        return true;
    }
    const size_t id = kw.size() > 3 && kw.compare(kw.size() - 3, 3, "_ID") == 0 ? 1 : 0;
    // VID IOP XT YT ZT NID1 NID2 — 절점은 IOP = 2 · 3 일 때만(148595)
    if (base == "*DEFINE_SD_ORIENTATION") {
        for (size_t m = title; m < d.size(); m += 1 + title)
            if (field(m, 1) == 2 || field(m, 1) == 3) at(m, {5, 6}, w10);
        return true;
    }
    // 제목 / CID N1 N2 N3 … — 첫 정의는 `find` 가 읽었다(128642)
    if (kw == "*DEFINE_COORDINATE_NODES_TITLE") {
        for (size_t m = 3; m < d.size(); m += 2) at(m, {1, 2, 3}, w10);
        return true;
    }
    // [제목] TRANID / OPTION A1 … A7 — 절점은 세 옵션뿐이다(154344-154452). ROTATE · POS6P 의 번호는 POINT 다
    if (base == "*DEFINE_TRANSFORMATION") {
        for (size_t m = title + 1; m < d.size(); ++m) {
            const Cut c = cut(L[d[m]], w10);
            const std::string opt = c.f.empty() ? std::string() : cards::upper(c.f[0]);
            if (opt == "POS6N") at(m, {1, 2, 3, 4, 5, 6}, w10);
            else if (opt == "ROTATE3NA") at(m, {1, 2, 3}, w10);
            else if (opt == "TRANSL2ND") at(m, {1, 2}, w10);
        }
        return true;
    }
    // SBSRID SBID1 SBID2 FC SBRNID LTIME FCS ONID / [K FUNCID DIRECT DC …](161734). 덧카드는 표시 없이 온다 — 첫 줄이거나 ID · 요소 둘이 다 양의
    // 정수면 Card 1 이다(덧카드의 셋째 칸 DIRECT 는 0 · 12 · 21 — 요소 번호가 12 · 21 이면 다섯째 칸으로 가른다. 덧카드의 그 칸은 비고 Card 1 은 SBRNID 다)
    if (kw == "*ELEMENT_SEATBELT_SLIPRING") {
        for (size_t m = 0; m < d.size(); ++m)
            if (m == 0 || (field(m, 0) > 0 && field(m, 1) > 0 && field(m, 2) > 0 && ((field(m, 2) != 12 && field(m, 2) != 21) || field(m, 4) > 0))) at(m, {4, 7}, w10);
        return true;
    }
    // SBSID SBSTYP SBSFL / 종류 1 이면 NID DOF … · 4 면 NID1 NID2 DMX DMN · 나머지는 절점이 없다(161277-161600)
    if (kw == "*ELEMENT_SEATBELT_SENSOR") {
        for (size_t m = 0; m < d.size(); m += 2) {
            if (field(m, 1) == 1) at(m + 1, {0}, w10);
            if (field(m, 1) == 4) at(m + 1, {0, 1}, w10);
        }
        return true;
    }
    // NID PID MASS INERTIA RADIUS IDIST NID2 / [IDIST 가 0 이 아니면 한 줄 더](157845)
    if (kw == "*ELEMENT_DISCRETE_SPHERE" || kw == "*ELEMENT_DISCRETE_SPHERE_VOLUME") {
        for (size_t m = 0; m < d.size(); m += field(m, 5) != 0 ? 2 : 1) at(m, {0, 6}, w10);
        return true;
    }
    // N1 … N4 / LCID MLC1 … LOC NHISV / [이력 변수 — 여덟 개씩](41310)
    if (kw == "*BOUNDARY_FLUX_SEGMENT") {
        for (size_t m = 0; m < d.size(); m += 2 + static_cast<size_t>(std::max(0, field(m + 1, 6)) + 7) / 8) at(m, {0, 1, 2, 3}, w10);
        return true;
    }
    // [ID 줄] / LCID SF AT N1 … N5 / [N5 가 있으면 N6 N7 N8](208520). ID 줄이 세그먼트마다 다시 오는지는 표에 없다 — N1 · N2 가 있는 줄이면 세그먼트다
    if (kw == "*LOAD_SEGMENT" || kw == "*LOAD_SEGMENT_ID") {
        for (size_t m = id; m < d.size(); ++m) {
            if (id && m > 1 && (field(m, 3) <= 0 || field(m, 4) <= 0)) continue;
            at(m, {3, 4, 5, 6, 7}, w10);
            if (field(m, 7) > 0) at(++m, {0, 1, 2}, w10);
        }
        return true;
    }
    // 따라가는 힘 · 모멘트(DOF = ±4 · ±8)의 M1 M2 M3 — 하중 넷이 같은 표다(207130-207200 · 208382). SET_ONCE 는 LCIDSF 한 줄이 더 온다
    if (kw == "*LOAD_NODE_POINT" || kw == "*LOAD_NODE_SET" || kw == "*LOAD_NODE_SET_ONCE" || kw == "*LOAD_RIGID_BODY") {
        for (size_t m = 0; m < d.size(); m += kw == "*LOAD_NODE_SET_ONCE" ? 2 : 1)
            if (std::abs(field(m, 1)) == 4 || std::abs(field(m, 1)) == 8) at(m, {5, 6, 7}, w10);
        return true;
    }
    // PSID NSHV … / [첫 칸이 OPTCARD 인 줄] / NID TC RC …(199230-199300). EXCLUDE 는 뺄 키워드 이름이다
    if (starts(kw, "*INTERFACE_SPRINGBACK_")) {
        for (size_t m = 1; m < d.size() && !has(kw, "_EXCLUDE"); ++m) at(m, {0}, w10);
        return true;
    }
    // PID X Y Z LT MMGSET / [PID = -1 이면 PEAK DECAY XS YS ZS NID](184256-184310). _GEOMETRY 에는 절점 칸이 없다
    if (starts(kw, "*INITIAL_DETONATION")) {
        for (size_t m = 0; m < d.size() && !has(kw, "_GEOMETRY"); ++m)
            if (field(m, 0) == -1) at(++m, {5}, w10);
        return true;
    }
    // ID / 식마다 NMP / NMP 줄의 NID DIR COEF(60770-60845)
    if (kw == "*CONSTRAINED_MULTIPLE_GLOBAL") {
        for (size_t m = 1; m < d.size();) {
            const int n = field(m++, 0);
            if (n <= 0) { w.skipped(kw); break; }
            for (int k = 0; k < n; ++k) at(m++, {0}, w10);
        }
        return true;
    }
    // NID NUMCN / CN1 W1 … CN4 W4(61946)
    if (kw == "*CONSTRAINED_NODE_INTERPOLATION") {
        for (size_t m = 0; m < d.size();) {
            at(m, {0}, w10);
            const int n = field(m++, 1);
            if (n <= 0) { w.skipped(kw); break; }
            for (int k = 0; k < n; k += 4) at(m++, {0, 2, 4, 6}, w10);
        }
        return true;
    }
    // [WID] / NSID CID FILTER WINDOW NPR NPRT / 용접 값 · 절점 짝은 CROSS_FILLET(값 한 줄 뒤 NPR 줄) · COMBINED(값 · 짝이 NPR 번)에만 있다(53560-53800)
    if (starts(kw, "*CONSTRAINED_GENERALIZED_WELD_")) {
        const bool cross = has(kw, "_CROSS_FILLET"), comb = has(kw, "_COMBINED");
        if (!cross && !comb) return true;
        for (size_t m = id; m < d.size(); m += id) {
            const int n = field(m++, 4);
            if (n <= 0) { w.skipped(kw); break; }
            if (cross) ++m;
            for (int k = 0; k < n; ++k) { if (comb) ++m; at(m++, {0, 1}, w10); }
        }
        return true;
    }
    // [RWID] / 두 줄 / [ORTHO 두 줄 — 둘째의 NODE1 NODE2] / [FINITE] / [MOVING] / [FORCES — SOFT SSID N1 … N4](221560-221990)
    if (starts(kw, "*RIGIDWALL_PLANAR")) {
        const size_t wid = has(kw, "_ID") ? 1 : 0;
        const bool ortho = has(kw, "_ORTHO"), forces = has(kw, "_FORCES");
        const size_t group = wid + 2 + (ortho ? 2 : 0) + (has(kw, "_FINITE") ? 1 : 0) + (has(kw, "_MOVING") ? 1 : 0) + (forces ? 1 : 0);
        for (size_t m = 0; m < d.size(); m += group) {
            if (ortho) at(m + wid + 3, {0, 1}, w10);
            if (forces) at(m + group - 1, {2, 3, 4, 5}, w10);
        }
        return true;
    }
    // CNRB 의 옵션 카드 — [TITLE] / PID CID NSID PNODE … / [SPC — CMO CON1 CON2 SPCNID(|CMO| = 2)] / [INERTIA — XC YC ZC TM IRCS NODEID · 둘 더 · IRCS = 1
    // 이면 하나 더] / [THERMAL](61036-61430). 첫 정의의 PNODE 는 `find` 가 읽었다. OVERRIDE 의 카드는 있을 수도 없을 수도 있어 첫 정의까지만 읽는다
    if (starts(kw, "*CONSTRAINED_NODAL_RIGID_BODY_")) {
        const size_t t = has(kw, "_TITLE") ? 1 : 0;
        const bool spc = has(kw, "_SPC"), inertia = has(kw, "_INERTIA");
        for (size_t m = 0; m < d.size();) {
            const size_t c1 = m + t;
            if (c1 > t) at(c1, {3}, w10, true);
            m = c1 + 1;
            if (spc) { if (std::abs(field(m, 0)) == 2) at(m, {3}, w10); ++m; }
            if (inertia) { at(m, {5}, w10); m += field(m, 4) == 1 ? 4 : 3; }
            if (has(kw, "_THERMAL")) ++m;
            if (has(kw, "_OVERRIDE")) break;
        }
        return true;
    }
    // *PART_INERTIA — 제목 / PID SECID MID … / XC YC ZC TM IRCS NODEID / 둘 더 / [Card 6 — IRCS = 1 이면 꼭 · 아니어도 올 수 있다] / 다른 옵션마다 한 줄
    // (215975-216290). Card 6 이 있는지는 다음 줄이 제목 · PID 줄의 짝인가로 가른다
    if (starts(kw, "*PART") && has(kw, "_INERTIA")) {
        size_t more = 0;
        for (const char* o : {"_REPOSITION", "_CONTACT", "_PRINT", "_ATTACHMENT_NODES", "_FIELD"}) more += has(kw, o) ? 1 : 0;
        for (size_t m = 0; m + 2 < d.size();) {
            at(m + 2, {5}, w10);
            const bool six = field(m + 2, 4) == 1;
            m += 5 + more + (six ? 1 : 0);
            if (!six && m < d.size() && (m + 1 >= d.size() || field(m + 1, 0) <= 0 || field(m + 1, 1) <= 0)) ++m;
        }
        return true;
    }
    return false;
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
    Walker w{L, keep, s, true};
    for (const auto& b : cardcut::blocks(L)) {
        const std::string& kw = b.kw;
        w.kwLine = b.kwLine;
        const int ifw = keywordFieldWidth(L[b.kwLine], deckFw);
        if (outsideCard(w, kw, b.data, ifw >= 20 ? 20 : 10, ifw)) continue;
        if (starts(kw, "*ELEMENT_BEAM") || starts(kw, "*ELEMENT_DISCRETE") || starts(kw, "*ELEMENT_SEATBELT")) {
            looseElements(w, kw, deckFw);
            continue;
        }
        const int w10 = ifw >= 20 ? 20 : 10;
        const bool motionId = kw == "*BOUNDARY_PRESCRIBED_MOTION_NODE_ID";
        if (motionId || kw == "*BOUNDARY_PRESCRIBED_MOTION_NODE") {
            // [ID · HEADING] / TYPEID DOF VAD … / [OFFSET1 OFFSET2 LRB NODE1 NODE2 — |DOF| = 9 · 10 · 11 이거나 VAD = 4](43300-43420).
            // 맨 이름의 TYPEID 는 `find` 가 읽었다
            for (size_t m = motionId; m < b.data.size(); m += 1 + motionId) {
                if (motionId) w.take(b.data[m], kw, {0}, w10);
                const Cut c1 = cut(L[b.data[m]], w10);
                int dof = 0, vad = 0;
                if (c1.f.size() > 1) flagInt(c1.f[1], dof);
                if (c1.f.size() > 2) flagInt(c1.f[2], vad);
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

FaceScan faces(const std::vector<std::string>& L, int deckFw, bool removals) {
    FaceScan out;
    std::vector<std::string>& unread = out.unread;
    const std::function<bool(int)> every = [](int) { return true; };
    int nUnread = 0;
    for (size_t i = 0; i < L.size();) {
        if (!isKeywordLine(L[i])) { ++i; continue; }
        const size_t kwLine = i++;
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(L[kwLine]));
        if (!has(kw, "_SEGMENT")) continue;
        std::vector<size_t> data;
        for (; i < L.size() && !isKeywordLine(L[i]); ++i)
            if (!isCommentLine(L[i])) data.push_back(i);
        while (!data.empty() && isBlank(L[data.back()])) data.pop_back();
        const int ifw = keywordFieldWidth(L[kwLine], deckFw), w10 = ifw >= 20 ? 20 : 10;
        Scan s;
        Walker w{L, every, s};
        w.kwLine = kwLine;
        int sid = 0;
        if (starts(kw, "*SET_SEGMENT")) {
            const bool general = has(kw, "_GENERAL");   // SEG E1 … E4 만 절점이다(DSEG 는 뺄 면 — 차례가 뜻을 갖지 않는다)
            if (!general && listCardOf(kw) != ListCard::SetSegment) continue;
            const size_t head = listCardHeader(ListCard::SetSegment, kw);
            if (head <= data.size()) sid = deckscan::fieldInt(cut(L[data[head - 1]], w10).f, 0);
            for (size_t m = head; m < data.size(); ++m) {
                if (!general) { w.take(data[m], kw, listCardFields(ListCard::SetSegment), w10); continue; }
                const Cut c = cut(L[data[m]], w10);
                const std::string opt = c.f.empty() ? std::string() : cards::upper(c.f[0]);
                if (opt == "SEG" || (removals && opt == "DSEG")) w.take(data[m], kw, {1, 2, 3, 4}, w10);
                else if (has(opt, "SLDF")) out.byNumber.push_back({data[m], kw, opt, sid, false});
            }
        } else if (starts(kw, "*LOAD_SEGMENT_SET_NONUNIFORM")) {   // [ID] / SSID LCID SF AT DT ELTYPE / CID V1 V2 V3 (Vol_I 209878)
            for (size_t m : data) {
                const std::vector<std::string> c = cut(L[m], w10).f;
                if (c.size() > 5 && starts(cards::upper(c[5]), "EF")) out.byNumber.push_back({m, kw, cards::upper(c[5]), deckscan::fieldInt(c, 0), true});
            }
            continue;
        } else if (!outsideCard(w, kw, data, w10, ifw)) {
            continue;
        }
        for (const auto& name : s.unreadKeywords) Walker::note(nUnread, unread, name);
        // 줄의 칸들 → 면 하나. `*LOAD_SEGMENT` 의 N6 ~ N8 은 다음 줄의 칸 1-3 이다(Card 1 의 N1 은 칸 4)
        const bool load = kw == "*LOAD_SEGMENT" || kw == "*LOAD_SEGMENT_ID";
        const int valueField = starts(kw, "*LOAD_SEGMENT_NONUNIFORM") ? 0 : kw == "*BOUNDARY_FLUX_SEGMENT" ? 1 : -1;   // 다음 줄의 P1 … · MLC1 …
        const auto rowCard = std::find_if(outsideRows().begin(), outsideRows().end(), [&](const RowCard& r) { return kw == r.keyword; });
        for (size_t q = 0; q < s.refs.size();) {
            Face f;
            f.kwLine = kwLine;
            f.set = sid;
            const Ref& first = s.refs[q];
            bool ok = true;
            for (; q < s.refs.size(); ++q) {
                const Ref& r = s.refs[q];
                const bool more = load && r.line != first.line && r.field < 3;
                if (r.line != first.line && !more) break;
                const int role = more ? r.field + 5 : r.field - first.field;
                ok = ok && role == static_cast<int>(f.nodes.size());   // 중간이 빈 줄은 면의 꼴을 모른다
                f.nodes.push_back({r.line, r.field, r.width, r.value});
            }
            if (!ok) { Walker::note(nUnread, unread, kw); continue; }
            if (valueField >= 0) {
                const auto next = std::upper_bound(data.begin(), data.end(), first.line);
                if (next == data.end()) { Walker::note(nUnread, unread, kw); continue; }
                for (size_t k = 0; k < f.nodes.size() && valueField + k < 8; ++k) f.values.push_back({*next, valueField + static_cast<int>(k), w10, 0});
            }
            size_t from = static_cast<size_t>(std::lower_bound(data.begin(), data.end(), first.line) - data.begin()), count = 1;
            if (rowCard != outsideRows().end()) {
                from -= std::min(from, rowCard->line);
                count = rowCard->group;
            } else if (kw == "*BOUNDARY_FLUX_SEGMENT") {   // NHISV(둘째 줄 칸 7) 이력 변수가 여덟 개씩 뒤에 온다
                count = 2 + (from + 1 < data.size() ? static_cast<size_t>(std::max(0, deckscan::fieldInt(cut(L[data[from + 1]], w10).f, 6)) + 7) / 8 : 0);
            } else if (load && f.nodes.size() > 4) {
                count = 2;                                 // N5 가 있으면 N6 ~ N8 줄
            }
            for (size_t k = from; k < std::min(from + count, data.size()); ++k) f.rows.push_back(data[k]);
            out.faces.push_back(std::move(f));
        }
    }
    return out;
}

bool reverseFace(const std::vector<std::string>& L, const Face& f, std::unordered_map<size_t, std::string>& out) {
    static const std::vector<int> t3 = {1, 0, 2}, q4 = {1, 0, 3, 2}, t6 = {1, 0, 2, 3, 5, 4}, q8 = {1, 0, 3, 2, 4, 7, 6, 5};   // 새 칸 k ← 옛 칸
    const size_t n = f.nodes.size();
    if (n != 3 && n != 4 && n != 6 && n != 8) return false;
    const std::vector<int>& P = n == 3 ? t3 : n == 4 ? q4 : n == 6 ? t6 : q8;
    for (const auto* cells : {&f.nodes, &f.values}) {
        for (size_t k = 0; k < cells->size(); ++k) {
            const size_t from = static_cast<size_t>(P[k]);
            if (from == k || from >= cells->size()) continue;
            const Face::Cell &a = (*cells)[k], &b = (*cells)[from];
            const std::vector<std::string> src = cut(L[b.line], b.width).f;
            std::string& line = out.emplace(a.line, L[a.line]).first->second;
            cardcut::setField(line, a.width, static_cast<size_t>(a.field), static_cast<size_t>(b.field) < src.size() ? src[static_cast<size_t>(b.field)] : std::string());
        }
    }
    return true;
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
        if (has(kw, "_GENERAL")) return ListCard::SetSegmentGeneral;   // 줄마다 OPTION 을 본다(`generalNodeRow`)
        if (has(kw, "_ADD") || has(kw, "_INTERSECT")) return ListCard::None;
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
    static const std::vector<int> generalSegment = {1, 2, 3, 4};
    static const std::vector<int> none = {};
    switch (c) {
        case ListCard::SetNodeList:    return eight;
        case ListCard::SetNodeColumn:  return one;
        case ListCard::SetNodeGeneral: return general;
        case ListCard::SetSegment:     return segment;
        case ListCard::SetSegmentGeneral: return generalSegment;
        case ListCard::HistoryNode:    return eight;
        case ListCard::None:           return none;
    }
    return none;
}

bool generalNodeRow(ListCard c, const std::vector<std::string>& fields) {
    if (c != ListCard::SetNodeGeneral && c != ListCard::SetSegmentGeneral) return true;
    if (fields.empty()) return false;
    const std::string opt = cards::upper(fields[0]);
    return c == ListCard::SetNodeGeneral ? opt == "NODE" || opt == "DNODE" : opt == "SEG" || opt == "DSEG";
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
        {"*CONSTRAINED_NODAL_RIGID_BODY", {3}, true},          // PID CID NSID PNODE … 61032-61057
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
    const Scan known = find(lines, deckFw, dead, true), loose = findLoose(lines, deckFw, dead);
    d.hits = hitsByLine(lines, known);
    if (everyCard) {
        auto more = hitsByLine(lines, loose);
        d.hits.insert(d.hits.end(), std::make_move_iterator(more.begin()), std::make_move_iterator(more.end()));
        std::stable_sort(d.hits.begin(), d.hits.end(), [](const NodeLineHit& a, const NodeLineHit& b) { return a.refs.front().line < b.refs.front().line; });
        for (size_t k = 1; k < d.hits.size();) {   // 한 줄을 두 표가 나눠 읽는다(하중 점의 NID 와 M1 … M3) — 줄마다 한 번
            if (d.hits[k].refs.front().line != d.hits[k - 1].refs.front().line) { ++k; continue; }
            d.hits[k - 1].refs.insert(d.hits[k - 1].refs.end(), d.hits[k].refs.begin(), d.hits[k].refs.end());
            d.hits.erase(d.hits.begin() + static_cast<long>(k));
        }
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
    // 절점 칸이 있는데 위 표들이 읽지 않는 카드 — 지운 절점과 같은 번호가 든 줄만 센다(막지 않는다 — 줄의 정수 칸을 다 보므로 헛것이 섞인다).
    //   이름은 Vol_I 의 카드 표에서 절점 칸(NID · NODE · N1 …)이 있는 갈래를 훑은 것이다(2026-12-22 — 예전엔 열 이름이고 나머지는 말이 없었다)
    static const char* const kOutside[] = {
        "*AIRBAG_", "*ALE_AMBIENT_HYDROSTATIC", "*ALE_REFERENCE_SYSTEM_NODE", "*ALE_SMOOTHING", "*ALE_STRUCTURED_MESH", "*ALE_STRUCTURED_POINT_SOURCE",
        "*BOUNDARY_PRESCRIBED_ACCELEROMETER_RIGID", "*BOUNDARY_PRESCRIBED_FINAL_GEOMETRY", "*BOUNDARY_PRESSURE_OUTFLOW_SEGMENT", "*BOUNDARY_PWP_NODE",
        "*BOUNDARY_SPH_FLOW", "*BOUNDARY_TEMPERATURE_PERIODIC", "*BOUNDARY_TEMPERATURE_RSW", "*BOUNDARY_THERMAL_BULKNODE", "*BOUNDARY_THERMAL_WELD",
        "*CONTROL_COARSEN", "*CONTROL_FORMING_", "*DATABASE_FREQUENCY_BINARY", "*DATABASE_FSI_SENSOR", "*DATABASE_HISTORY_ACOUSTIC",
        "*DATABASE_RCFORC_MOMENT", "*DATABASE_TRACER", "*DEFINE_BOX_NODES_ADAPTIVE", "*DEFINE_BOX_SPH",
        "*DEFINE_CPM_VENT", "*DEFINE_DEATH_TIMES", "*DEFINE_DE_INJECTION", "*DEFINE_FORMING_BLANKMESH", "*DEFINE_PARTICLE_BLAST", "*DEFINE_SPH_",
        "*ELEMENT_BEARING", "*ELEMENT_GENERALIZED_", "*ELEMENT_LANCING", "*ELEMENT_SPH", "*FREQUENCY_DOMAIN_", "*INITIAL_CONTACT_WEAR",
        "*INITIAL_HYDROSTATIC_ALE", "*INITIAL_IMPULSE_MINE", "*INITIAL_PWP_NODAL_DATA",
        "*INTERFACE_COMPONENT", "*INTERFACE_LINKING_DISCRETE_NODE_NODE", "*INTERFACE_LINKING_NODE_NODE",
        "*LOAD_BLAST_CLEARING", "*LOAD_BLAST_ENHANCED", "*LOAD_BODY_GENERALIZED", "*LOAD_HEAT_CONTROLLER", "*LOAD_MOVING_PRESSURE",
        "*LOAD_SEGMENT_SET_ANGLE", "*LOAD_STEADY_STATE_ROLLING", "*LOAD_THERMAL_RSW", "*NODE_REFERENCE",
        "*NODE_TO_TARGET_VECTOR", "*SECTION_POINT_SOURCE", "*SENSOR_DEFINE_NODE_SET"};
    for (const auto& b : cardcut::blocks(lines)) {
        if (std::none_of(std::begin(kOutside), std::end(kOutside), [&](const char* k) { return starts(b.kw, k); })) continue;
        const int ifw = keywordFieldWidth(lines[b.kwLine], deckFw);
        const bool eightWide = starts(b.kw, "*ELEMENT_") || starts(b.kw, "*NODE_");   // 정수 칸이 8 인 표
        for (size_t li : b.data) {
            const Cut c = cut(lines[li], eightWide ? ifw : ifw >= 20 ? 20 : 10);
            int v = 0;
            if (std::none_of(c.f.begin(), c.f.end(), [&](const std::string& t) { return toInt(t, v) && dead(v); })) continue;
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
