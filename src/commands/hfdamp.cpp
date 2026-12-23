#include "hfdamp.h"
#include "parser/OutputGuard.h"   // 쓸 파일이 읽는 파일을 덮는지(2026-11-07)
#include "parser/IdAllocator.h"   // 인클루드 닫힘까지 센 최대값 · 못 본 자리 경고
#include "parser/DeckWriter.h"
#include "parser/DeckScan.h"      // firstEndLine — 덧붙이는 자리는 첫 *END
#include "assembly/ModelAssembler.h"   // forEachElementCard — 요소 카드 걸음의 정본(2026-12-04)
#include "parser/ElementCardLayout.h"   // compositePlies — COMPOSITE 층 카드
#include "parser/CardFields.h"   // toInt · fieldsFixed — 덱 칸의 정수 전체 읽기(C4)
#include "parser/MaterialIds.h"   // 구조 재질의 Card 1 — 공용 재질 훑기(열 재질 · *MAT_ADD_* 는 재질이 아니다 · _TITLE · 쌓인 묶음)
#include "kw_util.h"                 // kw_tok10 — 폭 · 쉼표를 아는 칸 가르기
#include "cli/ConsoleOutput.h"
#include "util/MidNodeOrder.h"   // 옛 차례 10 절점 사면체 경고
#include "util/YamlComment.h"
#include "util/YamlUnknownKey.h"   // 모르는 키 경고 한 줄(D12)
#include "commands/pid_block.h"   // target_pid · target_pids 읽기

#include <string>
#include <vector>
#include <array>
#include <map>
#include <set>
#include <cmath>
#include <sstream>
#include <fstream>
#include <algorithm>
#include <cstdio>
#include <climits>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]

using KooRemapper::ConsoleOutput;

// ============================================================
// String helpers
// ============================================================

static std::string hf_trim(const std::string& s) {
    size_t a = s.find_first_not_of(" \t\r\n");
    if (a == std::string::npos) return "";
    size_t b = s.find_last_not_of(" \t\r\n");
    return s.substr(a, b - a + 1);
}

// 값을 감싼 따옴표를 푼다 — 공통 규칙(util/YamlComment.h · 큰따옴표 안 이스케이프 \uXXXX 도 · 작은따옴표 안 '' 는 ' 하나).
//   예전엔 바깥 따옴표만 벗겨 pyKooCAE 가 비 ASCII 경로를 큰따옴표 "\uD55C…" 로 쓰면 그 글자 그대로인 파일을 찾았다(2026-12-03)
static std::string hf_stripQuotes(const std::string& s) {
    return KooRemapper::yamlDecodeQuotedScalar(s);
}

static std::string hf_upper(const std::string& s) {
    std::string r = s;
    for (auto& c : r) c = (char)toupper((unsigned char)c);
    return r;
}

static std::vector<std::string> hf_splitWS(const std::string& s) {
    std::vector<std::string> toks;
    std::istringstream ss(s);
    std::string t;
    while (ss >> t) toks.push_back(t);
    return toks;
}

// 10-char fixed-width field
static double hf_parseDouble(const std::string& s) {
    try { return std::stod(hf_trim(s)); } catch (...) { return 0.0; }
}

// Format float in 12-char scientific notation
static std::string hf_fmtSci(double v) {
    char buf[32];
    snprintf(buf, sizeof(buf), "%12.4E", v);
    return std::string(buf);
}
// 10-char integer field
static std::string hf_fmtInt10(int v) {
    char buf[16];
    snprintf(buf, sizeof(buf), "%10d", v);
    return std::string(buf);
}

// ============================================================
// Geometry helpers
// ============================================================

struct Vec3d { double x, y, z; };

static double hf_dist(const Vec3d& a, const Vec3d& b) {
    double dx = a.x-b.x, dy = a.y-b.y, dz = a.z-b.z;
    return std::sqrt(dx*dx + dy*dy + dz*dz);
}

// Hexahedron (8 nodes) characteristic length = min edge length
// LS-DYNA HEX8 node ordering: 1-2-3-4 bottom, 5-6-7-8 top
//   Edges: bottom(0-1,1-2,2-3,3-0), top(4-5,5-6,6-7,7-4), vertical(0-4,1-5,2-6,3-7)
static double hf_hexMinEdge(const Vec3d n[8]) {
    static const int edges[12][2] = {
        {0,1},{1,2},{2,3},{3,0},   // bottom ring
        {4,5},{5,6},{6,7},{7,4},   // top ring
        {0,4},{1,5},{2,6},{3,7}    // verticals
    };
    double minL = 1e30;
    for (auto& e : edges) {
        double l = hf_dist(n[e[0]], n[e[1]]);
        if (l < minL) minL = l;
    }
    return minL;
}

// Quad4 characteristic length = sqrt(area)
// area = 0.5 * |d1 × d2| where d1,d2 are diagonals
static double hf_quadCharLen(const Vec3d n[4]) {
    // Diagonals: n0-n2 and n1-n3
    Vec3d d1 = {n[2].x-n[0].x, n[2].y-n[0].y, n[2].z-n[0].z};
    Vec3d d2 = {n[3].x-n[1].x, n[3].y-n[1].y, n[3].z-n[1].z};
    // cross product
    double cx = d1.y*d2.z - d1.z*d2.y;
    double cy = d1.z*d2.x - d1.x*d2.z;
    double cz = d1.x*d2.y - d1.y*d2.x;
    double area = 0.5 * std::sqrt(cx*cx + cy*cy + cz*cz);
    return (area > 0.0) ? std::sqrt(area) : 0.0;
}

// ============================================================
// Material data
// ============================================================

struct MatData {
    double E   = 0.0;   // Young's modulus
    double PR  = 0.0;   // Poisson's ratio
    double RHO = 0.0;   // density
    bool   valid = false;
};

// P-wave speed for isotropic solid
static double hf_pWaveSpeed(const MatData& m) {
    if (!m.valid || m.RHO <= 0.0 || m.E <= 0.0) return 0.0;
    double nu = m.PR;
    // c_L = sqrt(E(1-nu) / rho(1+nu)(1-2nu))
    double denom = m.RHO * (1.0 + nu) * (1.0 - 2.0*nu);
    if (denom <= 0.0) return 0.0;
    return std::sqrt(m.E * (1.0 - nu) / denom);
}

// Plane-stress membrane wave speed for shells: c = sqrt(E / rho(1-nu^2))
static double hf_shellWaveSpeed(const MatData& m) {
    if (!m.valid || m.RHO <= 0.0 || m.E <= 0.0) return 0.0;
    double nu = m.PR;
    double denom = m.RHO * (1.0 - nu*nu);
    if (denom <= 0.0) return 0.0;
    return std::sqrt(m.E / denom);
}

// ============================================================
// Minimal K-file parser for selective mode
// Parses: nodes, solid elements, shell elements, parts, materials
// ============================================================

struct HFParseResult {
    // nodeId → position
    std::map<int, Vec3d> nodes;
    // eid → {pid, nodeIds[8]}  (solid HEX8; unused slots = -1 for tet/wedge)
    std::map<int, std::pair<int, std::array<int,8>>> solidElems;
    // eid → {pid, nodeIds[4]}
    std::map<int, std::pair<int, std::array<int,4>>> shellElems;
    // COMPOSITE 셸의 층 MID(층마다 — 파트 MID 를 덮는다 · 설명서 「these values overrule values specified elsewhere」)
    std::map<int, std::vector<int>> shellPlyMids;
    // pid → mid
    std::map<int, int> partMid;
    // mid → material
    std::map<int, MatData> mats;
    // max set ID found
    int maxSetId = 0;
    // ★읽지 못한 카드(2026-12-19 · 12차 RD C4 「hfdamp selective 의 덱 칸 std::stoi 를 정직한 읽기 · 글로」) — 수 · 첫 줄(펼친 닫힘의 줄이라 번호는 적지 않는다)
    size_t badParts = 0, badNodes = 0;
    std::string badPartText, badNodeText;
    // ★읽지 않은 파트 정의 블록(2026-12-20 · 12차 RD 고침 RD-1 · 사용자 결정 RD-Q2) — 층마다 MID 를 두는 꼴(*PART_COMPOSITE … · *PART_STACKED_ELEMENTS)은
    //   파트 하나의 재질로 시간 간격을 재지 않는다. 수 · 첫 키워드 — 고른 파트가 0 이면 전체 감쇠로 바꾸지 않고 rc 1, 있으면 경고
    size_t unreadBlocks = 0;
    std::string unreadText;
};

// 덱 칸의 실수 전체(앞뒤 빈칸만 · 유한) — std::stod 는 앞머리 수만 읽고(「1.0-2.0」 → 1.0) 못 읽으면 던졌다
static bool hf_toReal(const std::string& raw, double& v) {
    const std::string t = KooRemapper::cards::trim(raw);
    if (t.empty()) return false;
    char* end = nullptr;
    v = std::strtod(t.c_str(), &end);
    return end && *end == '\0' && std::isfinite(v);
}

static HFParseResult hf_parseKFile(const std::vector<std::string>& lines) {
    HFParseResult res;
    const int deckFw = KooRemapper::deckFieldWidth(lines);
    // 칸 폭은 **그 키워드의 것**이다(끝의 `+` 20 · `-` `%` 표준 — 아래 키워드 줄에서 정한다). 예전엔 덱 폭 하나로 읽어 `*PART-` · `*NODE+` 를 못 읽었다
    int fw = 8, rw = 16, cw = 10;                                 // *NODE 번호 칸(8 · 10 · 20) · 좌표 칸 · *PART 카드 칸

    std::string section;
    bool inPartTitle  = false;   // 다음 줄이 파트 제목(빈 줄도 제목)
    bool inSetTitle   = false;  // true if *SET_*_TITLE: skip one title line before SID
    // *PART 옵션 꼴(RD-1 · Vol_I *PART_{OPTION1} … {OPTION6}) — 파트마다 「제목 + 카드 2 + 옵션 카드」 가 되풀이된다. 옵션 카드는 INERTIA 3(IRCS = 1 이면
    //   4 — Card 6) · REPOSITION 1 · CONTACT 1 · PRINT 1 · ATTACHMENT_NODES 1 · FIELD 1 · AVERAGED 0. 카드 2 뒤 남은 옵션 카드 수와 INERTIA 첫 카드 자리
    int partOptCards  = 0;       // 이 블록의 파트마다 옵션 카드 수(IRCS 전)
    bool partInertia  = false;
    int optLeft       = 0;       // 지금 파트에 남은 옵션 카드
    bool optFirst     = false;   // 다음 옵션 카드가 INERTIA Card 3(IRCS 칸)인가

    for (const auto& raw : lines) {
        std::string line = raw;
        if (!line.empty() && line.back() == '\r') line.pop_back();

        // Keywords
        if (!line.empty() && line[0] == '*') {
            std::string kw = hf_upper(hf_trim(line));
            // Strip options to get base keyword
            const std::string base = KooRemapper::deckscan::kwBare(KooRemapper::deckscan::keywordToken(line));   // 폭 접미사 · 꼬리글을 뗀 이름
            fw = KooRemapper::keywordFieldWidth(line, deckFw);
            rw = fw >= 20 ? 20 : 16;
            cw = fw >= 20 ? 20 : 10;
            inPartTitle = false;

            if (base == "*NODE") { section = "NODE"; }
            // 요소는 아래 정본 걸음이 읽는다(2026-12-04) — 여기서는 지나간다
            else if (kw.substr(0,9) == "*ELEMENT_") { section = "OTHER"; }
            else if (kw.substr(0,5) == "*PART") {
                // 파트 → 재질을 정하는 카드만 읽는다(C4 · RD-1). 맨 *PART 와 옵션 꼴(*PART_{INERTIA|REPOSITION}_{CONTACT}_{PRINT}_{ATTACHMENT_NODES}
                //   _{AVERAGED}_{FIELD} — 차례는 아무렇게나 · _TITLE 도)은 「제목 + 카드 2(PID SECID MID …) + 옵션 카드」 가 한 블록에서 되풀이된다
                //   (Vol_I 「Card Sets.  Repeat as many sets of data cards as desired」). 층마다 MID 를 두는 꼴(_COMPOSITE … · _STACKED_ELEMENTS)은 읽지
                //   않았다는 사실만 남긴다(RD-Q2). 재질을 정하지 않는 꼴(_MODES · _MOVE · _SENSOR · _ANNEAL · _DUPLICATE · _ADAPTIVE_FAILURE — 제목 줄도
                //   없다)은 지나간다. C4 판은 옵션 꼴의 첫 카드만 읽고 _FIELD 를 몰라 한 블록의 둘째 파트 · _FIELD 파트를 말없이 뺐다(전체 감쇠로 rc 0)
                section = "OTHER";
                if (base == "*PART" || base == "*PART_TITLE") {
                    section = "PART"; partOptCards = 0; partInertia = false;
                } else if (base.rfind("*PART_", 0) == 0) {
                    static const std::set<std::string> kOpt = {"INERTIA", "REPOSITION", "CONTACT", "PRINT", "ATTACHMENT", "NODES", "AVERAGED", "FIELD", "TITLE"};
                    std::vector<std::string> words;
                    std::stringstream opts(base.substr(6));
                    for (std::string w; std::getline(opts, w, '_');) words.push_back(w);
                    bool all = !words.empty();
                    for (const auto& w : words) if (!kOpt.count(w)) { all = false; break; }
                    if (all) {
                        section = "PART";
                        partInertia = std::count(words.begin(), words.end(), std::string("INERTIA")) > 0;
                        partOptCards = (partInertia ? 3 : 0);
                        for (const auto& w : words)
                            if (w == "REPOSITION" || w == "CONTACT" || w == "PRINT" || w == "ATTACHMENT" || w == "FIELD") ++partOptCards;
                    } else if (!words.empty() && (words[0] == "COMPOSITE" || words[0] == "STACKED")) {
                        if (res.unreadBlocks++ == 0) res.unreadText = base;
                    }
                }
                inPartTitle = (section == "PART");
                optLeft = 0;
            }
            // *MAT_ 블록은 줄마다 걷지 않는다 — 재질은 아래에서 공용 재질 훑기로 읽는다
            else if (kw.substr(0,9) == "*SET_PART") {
                section = "SETPART";
                // _TITLE suffix: first data line is a title string, not SID
                inSetTitle = (kw.find("_TITLE") != std::string::npos);
            }
            else { section = "OTHER"; }
            continue;
        }
        // Skip comments
        if (!line.empty() && line[0] == '$') continue;
        if (hf_trim(line).empty()) {
            if (section == "PART" && inPartTitle) inPartTitle = false;   // 빈 제목 줄도 제목이다(*PART 의 제목은 비어도 된다 — C4)
            else if (section == "PART" && optLeft > 0 && --optLeft == 0) inPartTitle = true;   // 빈 옵션 카드도 카드다(기본값 — RD-1)
            else if (section == "SETPART") inSetTitle = false;   // 빈 제목 줄도 제목이다 — 예전엔 SID 줄을 제목으로 버려 그 번호를 다시 냈다
            optFirst = false;
            continue;
        }

        // --- NODE ---
        // NID X Y Z — 쉼표 · 빈칸으로 갈린 꼴을 먼저(예전과 같은 읽기), 안 되면 이 덱 폭의 고정 칸(번호 8 · 10 · 20 · 좌표 16 · 20).
        //   둘 다 수가 아니면 그 줄을 세고 넘어간다(아래 selective 가 「다 보지 못했다」 로 다룬다 · C4 — 예전엔 「Unhandled error: stoi」 ·
        //   std::stod 는 붙은 칸 「1.0-2.0」 의 앞머리만 읽었다)
        if (section == "NODE") {
            std::string norm = line;
            for (char& ch : norm) if (ch == ',') ch = ' ';
            auto toks = hf_splitWS(norm);
            int nid = 0;
            Vec3d p{0, 0, 0};
            bool ok = toks.size() >= 4 && KooRemapper::cards::toInt(toks[0], nid) &&
                      hf_toReal(toks[1], p.x) && hf_toReal(toks[2], p.y) && hf_toReal(toks[3], p.z);
            if (!ok && line.find(',') == std::string::npos) {
                ok = line.size() > static_cast<size_t>(fw) && KooRemapper::cards::toInt(KooRemapper::cards::trim(line.substr(0, fw)), nid);
                const auto cell = [&](int k) { const size_t a = static_cast<size_t>(fw + k * rw); return a < line.size() ? line.substr(a, rw) : std::string(); };
                // 빈 좌표 칸은 0(LS-DYNA 의 빈 칸 = 기본값 0)
                const auto real = [&](int k, double& v) { const std::string c = cell(k); v = 0.0; return KooRemapper::cards::trim(c).empty() || hf_toReal(c, v); };
                ok = ok && real(0, p.x) && real(1, p.y) && real(2, p.z);
            }
            if (ok) res.nodes[nid] = p;
            else if (res.badNodes++ == 0) res.badNodeText = line;
        }
        // --- PART ---
        // *PART 는 「제목 줄 + 카드」 가 되풀이된다(KFileReader 와 같다 — 예전엔 첫 제목 뒤 줄을 모두 카드로 읽어 둘째 파트의 제목에서 던졌다).
        //   카드는 PID SECID MID — 빈칸으로 갈린 정수 셋을 먼저, 안 되면 10 칸(LONG 20) 고정 칸. 둘 다 정수가 아니면(매개변수 참조 `&id` 등)
        //   그 카드를 세고 넘어간다(C4)
        else if (section == "PART") {
            if (inPartTitle) { inPartTitle = false; continue; } // skip title line
            if (optLeft > 0) {   // 옵션 카드 — 재질과 무관하다. INERTIA Card 3 의 IRCS(다섯째 칸) = 1 이면 Card 6 이 더 있다
                if (optFirst) {
                    const auto f = KooRemapper::cards::fieldsFixed(line, cw);
                    int ircs = 0;
                    if (f.size() >= 5 && KooRemapper::cards::flagInt(f[4], ircs) && ircs == 1) ++optLeft;
                    optFirst = false;
                }
                if (--optLeft == 0) inPartTitle = true;
                continue;
            }
            std::string norm = line;
            for (char& ch : norm) if (ch == ',') ch = ' ';
            auto toks = hf_splitWS(norm);
            int pid = 0, sec = 0, mid = 0;
            bool ok = toks.size() >= 3 && KooRemapper::cards::toInt(toks[0], pid) && KooRemapper::cards::toInt(toks[1], sec) &&
                      KooRemapper::cards::toInt(toks[2], mid);
            if (!ok && line.find(',') == std::string::npos) {
                const auto f = KooRemapper::cards::fieldsFixed(line, cw);
                ok = !f.empty() && KooRemapper::cards::toInt(f[0], pid);
                mid = 0;   // 빈 MID 칸은 0(재질 없음 — 아래 시간 간격 셈이 건너뛴다)
                if (ok && f.size() >= 3 && !f[2].empty()) ok = KooRemapper::cards::toInt(f[2], mid);
            }
            if (ok) res.partMid[pid] = mid;
            else if (res.badParts++ == 0) res.badPartText = line;
            optLeft = partOptCards;   // 이 파트의 옵션 카드 뒤에 다음 파트의 제목
            optFirst = partInertia;
            inPartTitle = (optLeft == 0);
        }
        // --- SET_PART (find max SID) ---
        else if (section == "SETPART") {
            if (inSetTitle) {
                inSetTitle = false; // this line is the title string — skip, read SID next
            } else {
                auto toks = hf_splitWS(line);
                if (!toks.empty()) {
                    try {
                        int sid = std::stoi(toks[0]);
                        if (sid > res.maxSetId) res.maxSetId = sid;
                    } catch (...) {}
                }
                section = "OTHER"; // done — only need the SID line
            }
        }
    }
    // ★요소 — 정본 걸음(`forEachElementCard` — 공용 리더의 카드 자리 · 2026-12-04 · 사용자 결정 「COMPOSITE 를 아는 걸음 전부」). 예전 걸음은
    //   줄마다 공백 토큰 수로 갈라 두 줄 꼴 솔리드(Card 1 `EID PID` + 절점 줄 — ORTHO · DOF · 2차 · 맨 두 줄 카드)를 절점 줄 하나로 읽어 EID =
    //   N1 · PID = N2 인 요소로 만들었고(그 파트의 시간 간격을 재지 않았다), COMPOSITE 층 줄을 셸로 읽었다. 솔리드는 코너(10 절점 사면체는
    //   코너 넷), 셸은 N1-N4, COMPOSITE 셸은 층 MID 도 든다. 두께 셸은 예전처럼 재지 않는다
    KooRemapper::forEachElementCard(lines, [&res, &lines](const KooRemapper::ElementCardView& c) {
        if (c.eid <= 0) return;
        if (c.family == KooRemapper::ElemFamily::SOLID) {
            std::array<int,8> ns; ns.fill(0);
            if (c.nodes.size() == 10) {   // 10 절점 사면체 — 코너 넷(N5-N10 은 중간절점)
                for (int i = 0; i < 8; ++i) ns[i] = c.nodes[static_cast<size_t>(std::min(i, 3))];
            } else {
                for (size_t i = 0; i < 8 && i < c.nodes.size(); ++i) ns[i] = c.nodes[i];
            }
            res.solidElems[c.eid] = std::make_pair(c.pid, ns);
        } else if (c.family == KooRemapper::ElemFamily::SHELL) {
            std::array<int,4> ns; ns.fill(0);
            for (size_t i = 0; i < 4 && i < c.nodes.size(); ++i) ns[i] = c.nodes[i];
            res.shellElems[c.eid] = std::make_pair(c.pid, ns);
            if (c.composite) {
                std::vector<int> mids;
                for (size_t k = 1; k < c.own->size(); ++k)
                    for (const auto& ply : KooRemapper::compositePlies(lines[(*c.own)[k]], c.fw, c.compositeLong))
                        mids.push_back(ply.mid);
                res.shellPlyMids[c.eid] = std::move(mids);
            }
        }
    });
    // --- MAT (Card 1: MID RHO E PR ...) — 구조 재질 정의마다(공용 재질 훑기 `matids` — 카드 묶음 · `_TITLE` 의 제목 줄 · 쌓인 묶음).
    // 열 재질(`*MAT_THERMAL_*` · `*MAT_T01`~`T18`)과 `*MAT_ADD_*` 는 재질이 아니다. 예전엔 `*MAT_` 블록마다 첫 데이터 줄을 Card 1 로 읽어
    // `*MAT_ADD_EROSION`(첫 칸이 같은 MID · 그 뒤가 EXCL MXPRES MNEPS)이 그 재질의 RO · E 를 덮었고 `_TITLE` 재질은 제목 줄을 Card 1 로
    // 읽어 selective 가 그 파트를 고르지 못했다(적대적 검토 11-08 P1 — 시간 간격을 못 잰 파트에 감쇠가 빠졌다). Card 1 에 RO · E · PR 가
    // 없는 꼴(NULL · RIGID · SPRING · DAMPER · VACUUM · HE_BURN — 이름 꼴)은 예전처럼 건너뛴다. 같은 MID 를 두 번 정의하면 나중 것(예전 그대로)
    const auto ms = KooRemapper::matids::scan(lines);
    for (const auto& blk : ms.blocks) {
        const std::string kw = hf_upper(hf_trim(lines[blk.keyword]));
        if (kw.find("MAT_NULL") != std::string::npos || kw.find("MAT_RIGID") != std::string::npos ||
            kw.find("MAT_SPRING") != std::string::npos || kw.find("MAT_DAMPER") != std::string::npos ||
            kw.find("MAT_VACUUM") != std::string::npos || kw.find("MAT_HE_BURN") != std::string::npos)
            continue;
        for (const auto& set : blk.sets) {
            std::string line = lines[set.card1];
            if (!line.empty() && line.back() == '\r') line.pop_back();
            MatData m;
            // 그 블록의 칸 폭 · 쉼표 꼴로 — 예전엔 늘 10 칸이라 LONG · `+` · 쉼표 재질의 RO · E 를 못 읽고, 그 파트를 빼거나 전체 감쇠로 바꿨다(rc 0)
            const auto f = kw_tok10(line, blk.width);
            m.RHO = f.size() > 1 ? hf_parseDouble(f[1]) : 0.0;
            m.E   = f.size() > 2 ? hf_parseDouble(f[2]) : 0.0;
            m.PR  = f.size() > 3 ? hf_parseDouble(f[3]) : 0.0;
            m.valid = (m.E > 0.0 && m.RHO > 0.0);
            res.mats[set.mid] = m;
        }
    }
    return res;
}

// ============================================================
// Selective mode: find parts with element dt <= dt_target
// ============================================================

static std::vector<int> hf_findTargetParts(
    const HFParseResult& pr,
    const HFDampConfig& cfg,
    ConsoleOutput& console)
{
    // pid → minimum element dt found
    std::map<int, double> partMinDt;

    // Build pid→mid→material lookup
    // (partMid and mats already in pr)

    // Helper: get wave speed for a pid
    auto getWaveSpeed = [&](int pid, bool isShell) -> double {
        auto it = pr.partMid.find(pid);
        if (it == pr.partMid.end()) return 0.0;
        auto jt = pr.mats.find(it->second);
        if (jt == pr.mats.end()) return 0.0;
        return isShell ? hf_shellWaveSpeed(jt->second) : hf_pWaveSpeed(jt->second);
    };

    // Solid elements
    for (auto& kv : pr.solidElems) {
        int pid = kv.second.first;
        const auto& ns = kv.second.second;
        double c = getWaveSpeed(pid, false);
        if (c <= 0.0) continue;

        // Gather node positions
        Vec3d pts[8];
        bool ok = true;
        for (int i = 0; i < 8; ++i) {
            if (ns[i] == 0) { pts[i] = pts[0]; continue; } // degenerate
            auto it = pr.nodes.find(ns[i]);
            if (it == pr.nodes.end()) { ok = false; break; }
            pts[i] = it->second;
        }
        if (!ok) continue;

        double L = hf_hexMinEdge(pts);
        if (L <= 0.0) continue;
        double dt_e = cfg.tssfac * L / c;

        auto it = partMinDt.find(pid);
        if (it == partMinDt.end() || dt_e < it->second)
            partMinDt[pid] = dt_e;
    }

    // Shell elements
    for (auto& kv : pr.shellElems) {
        int pid = kv.second.first;
        const auto& ns = kv.second.second;
        double c = getWaveSpeed(pid, true);
        // COMPOSITE 셸 — 층 MID 가 파트 MID 를 덮는다(설명서). 가장 빠른 층의 파동 속도(가장 짧은 시간 간격)를 쓴다(2026-12-04)
        if (auto pm = pr.shellPlyMids.find(kv.first); pm != pr.shellPlyMids.end() && !pm->second.empty()) {
            c = 0.0;
            for (int mid : pm->second)
                if (auto jt = pr.mats.find(mid); jt != pr.mats.end()) c = std::max(c, hf_shellWaveSpeed(jt->second));
        }
        if (c <= 0.0) continue;

        Vec3d pts[4] = {};
        bool ok = true;
        // First, find node 0
        {
            auto it0 = pr.nodes.find(ns[0]);
            if (it0 == pr.nodes.end()) { ok = false; }
            else pts[0] = it0->second;
        }
        if (!ok) continue;
        for (int i = 1; i < 4; ++i) {
            if (ns[i] == 0 || ns[i] == ns[0]) { pts[i] = pts[0]; continue; } // degenerate (tria3)
            auto it = pr.nodes.find(ns[i]);
            if (it == pr.nodes.end()) { ok = false; break; }
            pts[i] = it->second;
        }
        if (!ok) continue;

        double L = hf_quadCharLen(pts);
        if (L <= 0.0) continue;
        double dt_e = cfg.tssfac * L / c;

        auto it = partMinDt.find(pid);
        if (it == partMinDt.end() || dt_e < it->second)
            partMinDt[pid] = dt_e;
    }

    // Collect PIDs where min dt <= dt_target
    const std::set<int> want(cfg.targetPids.begin(), cfg.targetPids.end());   // 고른 파트(빈 것 = 모두)
    std::vector<int> targetPids;
    for (auto& kv : partMinDt) {
        if (!want.empty() && !want.count(kv.first)) continue;
        if (kv.second <= cfg.dtTarget) {
            targetPids.push_back(kv.first);
            char buf[128];
            snprintf(buf, sizeof(buf), "  [selective] PID=%-5d min_dt=%.3e <= %.3e → targeted",
                     kv.first, kv.second, cfg.dtTarget);
            console.println(std::string(buf));
        }
    }
    std::sort(targetPids.begin(), targetPids.end());

    // Warn about parts with unknown material
    for (auto& kv : pr.partMid) {
        if (!want.empty() && !want.count(kv.first)) continue;
        if (pr.mats.find(kv.second) == pr.mats.end()) {
            char buf[80];
            snprintf(buf, sizeof(buf), "  [selective] PID=%-5d MID=%-5d unknown material, skipped",
                     kv.first, kv.second);
            console.println(std::string(buf));
        }
    }

    return targetPids;
}

// ============================================================
// Core: insert DAMPING_FREQUENCY_RANGE_DEFORM keyword
// ============================================================

int hfdamp_apply(std::vector<std::string>& lines,
                 const HFDampConfig& cfg,
                 int& maxSetId,
                 ConsoleOutput& console,
                 const std::vector<std::string>* analysis,
                 bool analysisComplete)
{
    if (cfg.dtTarget <= 0.0) {
        console.error("hfdamp: dt_target must be > 0");
        return -1;
    }
    if (cfg.cdamp <= 0.0 || cfg.cdamp > 1.0) {
        console.error("hfdamp: cdamp must be in (0, 1]");
        return -1;
    }
    if (cfg.fhighRatio < 2.0) {
        console.error("hfdamp: fhigh_ratio must be >= 2");
        return -1;
    }

    // Compute frequency band
    double fLow  = 1.0 / (2.0 * cfg.dtTarget);
    double fHigh = fLow * cfg.fhighRatio;

    char buf[256];
    snprintf(buf, sizeof(buf),
             "[hfdamp] dt_target=%.3e  FLOW=%.4E Hz  FHIGH=%.4E Hz  CDAMP=%.4f",
             cfg.dtTarget, fLow, fHigh, cfg.cdamp);
    console.println(std::string(buf));

    // Selective mode: find target PIDs
    int psid = 0; // 0 = all parts
    std::vector<int> targetPids;

    // 고른 파트를 적었으면 그 파트들의 세트(번호 차례 · 되풀이는 한 번)에만 건다 — 덱 전체(PSID 0)로 넓히지 않는다(2026-12-22)
    const std::set<int> want(cfg.targetPids.begin(), cfg.targetPids.end());
    if (cfg.mode == "selective") {
        HFParseResult pr = hf_parseKFile(analysis ? *analysis : lines);
        // Update maxSetId from what we found in the file
        if (pr.maxSetId > maxSetId) maxSetId = pr.maxSetId;
        targetPids = hf_findTargetParts(pr, cfg, console);
        // ★읽지 못한 *PART 카드 · *NODE 줄(C4) · 읽지 않은 파트 정의 블록(RD-Q2 — 층 MID 꼴) — 그 파트(그 절점을 쓰는 요소)는 시간 간격을 재지
        //   못했다. 못 본 인클루드와 같이 다룬다 — 고른 파트가 있으면 경고 뒤 그대로, 없으면 전체 감쇠로 바꾸지 않고 멈춘다(예전엔 「Unhandled error:
        //   stoi」 rc 1 · 층 MID 꼴만 있으면 말없이 「Falling back to global」 rc 0 — 2026-12-20 사용자 결정 RD-Q2 「hfdamp 가 읽지 않은 *PART 블록이
        //   있고 고른 파트가 0 이면 rc 1(전체 감쇠로 바꾸지 않음)」)
        if (pr.badParts || pr.badNodes || pr.unreadBlocks) {
            std::string why;
            if (pr.badParts)
                why += "*PART 카드 " + std::to_string(pr.badParts) + " 장의 PID · SECID · MID 를 정수로 읽지 못했다(첫째 「" +
                       KooRemapper::cards::trim(pr.badPartText) + "」 — *PARAMETER 참조는 풀지 않는다)";
            if (pr.badNodes)
                why += std::string(why.empty() ? "" : " · ") + "*NODE 줄 " + std::to_string(pr.badNodes) + " 개를 수로 읽지 못했다(첫째 「" +
                       KooRemapper::cards::trim(pr.badNodeText) + "」)";
            if (pr.unreadBlocks)
                why += std::string(why.empty() ? "" : " · ") + "층마다 MID 를 두는 *PART 블록 " + std::to_string(pr.unreadBlocks) +
                       " 개를 읽지 않았다(첫째 「" + pr.unreadText + "」 — 파트 하나의 재질로 시간 간격을 재지 않는다)";
            if (targetPids.empty()) {
                console.error("[hfdamp] Selective mode: " + why + " — 파트를 다 보지 못해 전체 감쇠(PSID=0)로 바꾸지 않는다. " +
                              std::string(pr.badParts || pr.badNodes ? "값을 수로 적거나 " : "") + "mode: global 로 주라");
                return -1;
            }
            console.warning("[hfdamp] Selective mode: " + why + " — 그 파트는 보지 않았다");
        }

        if (targetPids.empty() && !analysisComplete) {
            // 못 본 인클루드 안에 대상 파트가 있을 수 있다 — 그때 전체로 바꾸면 요청과 다른 덱이 조용히 나간다
            console.error("[hfdamp] Selective mode: *INCLUDE 를 다 읽지 못해 파트를 다 보지 못했다 — "
                          "전체 감쇠(PSID=0)로 바꾸지 않는다. 인클루드를 찾게 하거나 mode: global 로 주라");
            return -1;
        }
        if (!targetPids.empty() && !analysisComplete)
            console.warning("[hfdamp] Selective mode: 읽지 못한 *INCLUDE 안의 파트는 보지 않았다");
        if (targetPids.empty()) {
            console.println("[hfdamp] Selective mode: no parts found with dt <= dt_target");
            if (want.empty()) console.println("[hfdamp] Falling back to global (PSID=0)");
            else console.println("[hfdamp] 고른 파트 가운데 dt 조건에 드는 것이 없다 — 고른 파트 모두에 건다(덱 전체로 넓히지 않는다)");
        } else {
            psid = ++maxSetId;
            snprintf(buf, sizeof(buf),
                     "[hfdamp] Selective mode: %d part(s) targeted → SET_PART SID=%d",
                     (int)targetPids.size(), psid);
            console.println(std::string(buf));
        }
    }

    const bool byDt = psid > 0;   // 세트가 selective 로 고른 것인가(세트 제목)
    if (psid == 0 && !want.empty()) {
        targetPids.assign(want.begin(), want.end());
        psid = ++maxSetId;
        console.println("[hfdamp] 고른 파트 " + std::to_string(targetPids.size()) + " 개 → SET_PART SID=" + std::to_string(psid));
    }

    // Build the keyword lines to insert
    std::vector<std::string> insert;

    // --- SET_PART_LIST (selective · 고른 파트) ---
    if (psid > 0) {
        insert.push_back("*SET_PART_LIST_TITLE");
        snprintf(buf, sizeof(buf), "HFDamp parts (dt<=%g)", cfg.dtTarget);
        insert.push_back(byDt ? std::string(buf) : std::string("HFDamp parts"));
        insert.push_back(hf_fmtInt10(psid)); // SID on its own line
        // PIDs: 8 per line, 10-char fields
        std::string pidLine;
        for (int i = 0; i < (int)targetPids.size(); ++i) {
            pidLine += hf_fmtInt10(targetPids[i]);
            if ((i+1) % 8 == 0 || i+1 == (int)targetPids.size()) {
                insert.push_back(pidLine);
                pidLine.clear();
            }
        }
        insert.push_back("$");
    }

    // --- DAMPING_FREQUENCY_RANGE_DEFORM ---
    insert.push_back("*DAMPING_FREQUENCY_RANGE_DEFORM");
    insert.push_back("$#     CDAMP          FLOW         FHIGH          PSID            PIDREL        IFLG      ICARD2");
    // Card 1: CDAMP FLOW FHIGH PSID (blank) PIDREL IFLG ICARD2
    // 10-char fields
    snprintf(buf, sizeof(buf), "%10.4E%10.4E%10.4E%10d%10s%10d%10d%10d",
             cfg.cdamp, fLow, fHigh, psid, "", 0, 0, 0);
    insert.push_back(std::string(buf));

    // 주 덱의 **첫** *END 앞에 — 예전엔 마지막 *END 앞이라 *END 가 둘인 덱에서 LS-DYNA 가 이 감쇠 카드를 읽지 않았다(셋째 묶음)
    KooRemapper::widenGeneratedCards(insert, KooRemapper::deckFieldWidth(lines));   // LONG 덱이면 새 카드도 20 칸으로(2026-11-22)
    const size_t endAt = KooRemapper::deckscan::firstEndLine(lines);
    const int endIdx = endAt < lines.size() ? static_cast<int>(endAt) : -1;

    if (endIdx < 0) {
        // No *END found: append at end
        lines.insert(lines.end(), insert.begin(), insert.end());
        lines.push_back("*END");
    } else {
        lines.insert(lines.begin() + endIdx, insert.begin(), insert.end());
    }

    return 0;
}

// ============================================================
// Standalone command: runHFDamp
// ============================================================

int runHFDamp(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("hfdamp", tabLine));
            return 1;
        }
    }
    KooRemapper::YamlIn f(yamlFile);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!f.is_open()) {
        console.error(f.error().empty() ? "Cannot open config: " + yamlFile : f.error());
        return 1;
    }
    KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다

    // Determine config directory for relative path resolution
    std::string configDir;
    {
        size_t sl = yamlFile.find_last_of("/\\");
        if (sl != std::string::npos) configDir = yamlFile.substr(0, sl);
    }
    auto resolvePath = [&](const std::string& p) -> std::string {
        return KooRemapper::yamlResolvePath(configDir, p);   // YAML 폴더 기준(절대 경로는 그대로)
    };

    std::string modelFile, outputFile;
    HFDampConfig cfg;
    // D12(2026-12-03) — 아는 키 표(아래 분기가 읽는 그대로). 모르는 키는 경고 한 줄 · rc 그대로
    KooRemapper::YamlKeyGuard keyGuard("hfdamp", {"model", "output", "target_pid", "target_pids", "dt_target", "cdamp", "fhigh_ratio", "mode", "tssfac"});
    PidPick pick;
    PidBlock pidBlock;   // target_pid(s) 블록 목록(값이 빈 키 아래 「- N」 줄)
    pidBlock.emptyIsError = true;

    std::string line;
    while (std::getline(f, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        std::string t = hf_trim(line);
        if (t.empty() || t[0] == '#') continue;
        if (pidBlock.take(line, t, pick, "hfdamp", console)) continue;   // target_pid(s) 블록 목록의 「- N」 줄

        size_t colon = t.find(':');
        if (colon == std::string::npos) continue;
        std::string key = hf_trim(t.substr(0, colon));
        if (auto m = keyGuard.check(key); !m.empty()) console.warning(m);   // D12
        // 예전엔 find('#') 로 따옴표 안 # 까지 잘랐고 따옴표도 떼지 않았다 (mode: "selective" → 조용히 global)
        std::string val = hf_stripQuotes(hf_trim(KooRemapper::yamlStripComment(t.substr(colon + 1))));
        // 수 칸은 값 전체가 수일 때만 받는다(사용자 결정 Q3 · U4 — 못 읽으면 「<키> 를 수로 읽지 못했다」 rc 1). 예전엔 둘레의 말없는
        //   catch(...) 가 못 읽은 값을 버리고 std::stod 가 앞머리 수만 읽었다(「1,5」 → 1 · rc 0). 빈 값은 글 칸에서만 「안 준 것」 이고
        //   수 칸의 빈 값(`cdamp:`)은 rc 1 이다(2026-12-13 결정 「사람이 손으로 쓴 YAML 의 key:(값 빠뜨림)는 rc 1」)
        if (val.empty() && (key == "model" || key == "output" || key == "mode")) continue;

        if      (readTargetPid(key, val, pick, pidBlock, line, t)) {}
        else if (key == "model")        modelFile       = val;
        else if (key == "output")       outputFile      = val;
        else if (key == "dt_target")    cfg.dtTarget    = KooRemapper::yamlReal("dt_target", val);
        else if (key == "cdamp")        cfg.cdamp       = KooRemapper::yamlReal("cdamp", val);
        else if (key == "fhigh_ratio")  cfg.fhighRatio  = KooRemapper::yamlReal("fhigh_ratio", val);
        else if (key == "mode")         cfg.mode        = val;
        else if (key == "tssfac")       cfg.tssfac      = KooRemapper::yamlReal("tssfac", val);
    }

    if (!pidBlock.finish("hfdamp", console)) return 1;   // 못 읽은 target_pid(s) · 두 키 함께 · 빈 값 — rc 1
    cfg.targetPids = pick.list();

    if (modelFile.empty())  { console.error("hfdamp: 'model' not specified");     return 1; }
    if (outputFile.empty()) { console.error("hfdamp: 'output' not specified");    return 1; }
    if (cfg.dtTarget <= 0.0){ console.error("hfdamp: 'dt_target' not specified"); return 1; }

    std::string modelPath = resolvePath(modelFile);
    std::string outPath   = resolvePath(outputFile);
    // ★쓰기 관문(2026-11-07 · output_guard) — 쓸 파일이 설정 · 모델 · 그 인클루드와 같은 파일이면 열기 전에 거절한다
    if (KooRemapper::output_guard::refuse("hfdamp", {outPath}, KooRemapper::output_guard::configAndModel(yamlFile, modelPath), console)) return 1;

    // Read model
    std::vector<std::string> lines;
    {
        std::ifstream mf(modelPath);
        if (!mf.is_open()) { console.error("Cannot open model: " + modelPath); return 1; }
        KooRemapper::yamlSkipBOM(mf);   // 맨 앞 BOM 은 건너뛴다(주 덱 리더와 같다) — 산출에 싣지 않는다
        std::string ln;
        while (std::getline(mf, ln)) {
            if (!ln.empty() && ln.back() == '\r') ln.pop_back();
            lines.push_back(ln);
        }
    }
    if (const std::string w = KooRemapper::midorder::tet10OrderWarning(modelPath); !w.empty()) console.warning("[hfdamp] " + w);

    console.println("[hfdamp] Model  : " + modelPath);
    console.println("[hfdamp] Output : " + outPath);
    // 자립 경로의 창구(P0-6). assemble 경로는 ModelAssembler::loadBaseModel 이 이미 읽고 말한다 —
    // 그쪽은 `hfdamp_apply` 를 rawLines_ 로 부르므로 여기와 겹치지 않는다.
    // 인클루드 닫힘을 읽어 그 안의 세트 번호까지 센다(2026-10-16) — 못 본 자리만 말한다.
    const auto inclClosure = KooRemapper::include_closure::read(modelPath, lines);
    KooRemapper::ids::warnGaps(console, inclClosure, "그 안의 *SET_PART 번호와 겹쳐 발급할 수 있습니다");
    console.println("[hfdamp] Mode   : " + cfg.mode);

    // Find max set ID in file (handles both plain and _TITLE variants) — 주 덱과 인클루드 파일마다 같은 훑기
    auto scanMaxSetId = [](const std::vector<std::string>& lines) {
        int maxSetId = 0;
        bool inSetSection = false;
        bool setHasTitle  = false;
        for (auto& l : lines) {
            std::string kw = hf_upper(hf_trim(l));
            if (!l.empty() && l[0] == '*') {
                if (kw.substr(0,4) == "*SET") {
                    inSetSection = true;
                    setHasTitle  = (kw.find("_TITLE") != std::string::npos);
                } else {
                    inSetSection = false;
                }
                continue;
            }
            if (!inSetSection || l[0] == '$') continue;
            if (setHasTitle) {
                setHasTitle = false; // skip title line, read SID on next iteration
                continue;
            }
            try {
                int sid = std::stoi(hf_trim(l));
                if (sid > maxSetId) maxSetId = sid;
            } catch (...) {}
            inSetSection = false;
        }
        return maxSetId;
    };
    int maxSetId = KooRemapper::ids::maxOverClosure(lines, inclClosure, scanMaxSetId);

    // Apply damping — 선택형은 인클루드 닫힘을 펼친 줄에서 파트를 본다(키워드는 주 덱에 넣는다)
    std::vector<std::string> flat;
    if (!inclClosure.files.empty()) flat = KooRemapper::include_closure::flatten(lines, modelPath, inclClosure);
    if (!cfg.targetPids.empty()) {   // 고른 파트가 덱(인클루드까지)에 있나 — assemble 과 같은 글
        const auto have = KooRemapper::ModelAssembler::partCardPids(inclClosure.files.empty() ? lines : flat);
        for (int pid : cfg.targetPids)
            if (std::find(have.begin(), have.end(), pid) == have.end()) {
                console.error("hfdamp: PID " + std::to_string(pid) + " not found in model");
                return 1;
            }
    }
    int rc = hfdamp_apply(lines, cfg, maxSetId, console, inclClosure.files.empty() ? nullptr : &flat,
                          inclClosure.complete());
    // `hfdamp_apply` 는 거절을 −1 로 알린다 — 그대로 돌려주면 셸이 255 로 받는다(2026-10-16 실측). 다른 op 처럼 1 이다.
    if (rc != 0) return 1;

    // Write output
    KooRemapper::DeckWriter out_w(outPath, KooRemapper::deck_newline::detect(modelPath));
    if (!out_w.ok()) { console.error("Cannot write output: " + outPath); return 1; }
    std::ostream& out = out_w.stream();
    for (auto& l : lines) out << l << "\n";
    out_w.close();

    console.println("[hfdamp] Done   -> " + outPath);
    return 0;
}
