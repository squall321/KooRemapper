#include "parser/FoamReference.h"   // 기준 형상 카드가 산출의 메시와 맞나
#include "parser/DeckWriter.h"
#include "parser/DeckScan.h"      // insertBeforeFirstEnd — 덧붙이는 자리는 첫 *END
#include "parser/OutputGuard.h"   // 쓸 파일이 읽는 파일을 덮는지(2026-11-07)
#include "parser/MaterialIds.h"   // 재질 번호 공용 훑기(열 재질 · 덧붙임 카드 · 쌓인 묶음 — 2026-11-08)
#include <cctype>
#include "parser/IncludeClosure.h"   // FlatDeck — flatten_includes(2026-10-17)
#include "parser/ElementCardLayout.h"   // deckFieldWidth — 덱이 선언한 칸 폭을 따른다
#include "parser/IdAllocator.h"   // 인클루드 닫힘까지 센 최대값 · 못 본 자리 경고
#include "parser/NewNodeRefs.h"   // 새 형상 경고(사용자 결정 A4)
#include "commands/contact_helpers.h"   // ct_findMaxContactId — 단독 contact 와 같은 CID 스캐너
#include "cnrb2solid.h"
#include "kw_util.h"
#include "assembly/ModelAssembler.h"   // forEachElementCard — 요소 카드의 절점 칸(공용 걸음)
#include "cli/ConsoleOutput.h"
#include "util/MidNodeOrder.h"   // 옛 차례 10 절점 사면체 경고
#include "util/YamlComment.h"
#include "util/YamlUnknownKey.h"   // 모르는 키 경고 한 줄(D12)

#include <string>
#include <vector>
#include <map>
#include <set>
#include <cmath>
#include <algorithm>
#include <limits>
#include <sstream>
#include <fstream>
#include <cstdio>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/cnrb2solid]]

using KooRemapper::ConsoleOutput;

// ============================================================
// Internal helpers
// ============================================================

static std::vector<std::string> cs_splitWS(const std::string& s) {
    std::vector<std::string> toks;
    std::istringstream ss(s);
    std::string t;
    while (ss >> t) toks.push_back(t);
    return toks;
}

static std::string cs_trim(const std::string& s) {
    size_t a = s.find_first_not_of(" \t\r\n");
    if (a == std::string::npos) return "";
    size_t b = s.find_last_not_of(" \t\r\n");
    return s.substr(a, b - a + 1);
}

static std::string cs_upper(const std::string& s) {
    std::string r = s;
    for (auto& c : r) c = (char)toupper((unsigned char)c);
    return r;
}

static int cs_parseInt(const std::string& s) {
    try { return std::stoi(cs_trim(s)); } catch (...) { return 0; }
}

// Fixed-width 10-char field token — LONG(20 칸) 카드는 `w` 로 준다(2026-11-22)
static std::string cs_field10(const std::string& line, int idx, int w = 10) {
    int pos = idx * w;
    if (pos >= (int)line.size()) return "";
    int len = std::min(w, (int)line.size() - pos);
    return cs_trim(line.substr(pos, len));
}

// 덱 폭(`cs_fieldWidth` — 아래에서 정한다)과 키워드 접미사로 정한 10 칸 카드의 칸 폭 — LONG 이면 20(Vol_I 19315-19316)
static int cs_fieldWidth = 8;
static int cs_cardW(const std::string& keywordLine) {
    return KooRemapper::keywordFieldWidth(keywordLine, cs_fieldWidth) >= 20 ? 20 : 10;
}

// ============================================================
// 3x3 symmetric matrix analytic eigendecomposition (Cardano)
// Returns eigenvalues sorted descending; eigenvectors in rows of evec[3][3]
// ============================================================

static void cs_eigen3x3sym(
    double A[3][3],
    double eigenvalues[3],
    double eigenvectors[3][3])
{
    // Characteristic polynomial: λ³ - p1λ² + p2λ - p3 = 0
    double a = A[0][0], b = A[1][1], c = A[2][2];
    double d = A[0][1], e = A[0][2], f = A[1][2];

    double p1 = a + b + c;
    double p2 = a*b + a*c + b*c - d*d - e*e - f*f;
    double p3 = a*(b*c - f*f) - d*(d*c - f*e) + e*(d*f - b*e);

    // Depressed cubic: t³ + pt + q = 0  where t = λ - p1/3
    double q_ = p1/3.0;
    double p  = p2 - p1*p1/3.0;          // negative for positive semi-definite
    double q  = 2.0*p1*p1*p1/27.0 - p1*p2/3.0 + p3;

    double D = -4.0*p*p*p - 27.0*q*q;    // discriminant * -1/4

    // Three real roots (covariance matrix is positive semi-definite)
    double lam[3];
    if (D >= 0.0) {
        double m = 2.0 * std::sqrt(-p / 3.0);
        double theta = std::acos(3.0*q / (p * m)) / 3.0;
        static const double TWO_PI_3 = 2.0 * M_PI / 3.0;
        lam[0] = m * std::cos(theta)              + q_;
        lam[1] = m * std::cos(theta - TWO_PI_3)   + q_;
        lam[2] = m * std::cos(theta - 2*TWO_PI_3) + q_;
    } else {
        // Fallback: all equal (degenerate, e.g., single point)
        lam[0] = lam[1] = lam[2] = q_;
    }

    // Sort descending
    if (lam[0] < lam[1]) std::swap(lam[0], lam[1]);
    if (lam[0] < lam[2]) std::swap(lam[0], lam[2]);
    if (lam[1] < lam[2]) std::swap(lam[1], lam[2]);
    eigenvalues[0] = lam[0];
    eigenvalues[1] = lam[1];
    eigenvalues[2] = lam[2];

    // Eigenvectors via null space of (A - λI)
    for (int k = 0; k < 3; ++k) {
        double M[3][3] = {
            {A[0][0]-lam[k], A[0][1],        A[0][2]       },
            {A[1][0],        A[1][1]-lam[k],  A[1][2]       },
            {A[2][0],        A[2][1],         A[2][2]-lam[k]}
        };
        // Cross product of two rows to find null vector
        double v[3] = {0, 0, 0};
        for (int r1 = 0; r1 < 3 && v[0]==0 && v[1]==0 && v[2]==0; ++r1) {
            for (int r2 = r1+1; r2 < 3; ++r2) {
                v[0] = M[r1][1]*M[r2][2] - M[r1][2]*M[r2][1];
                v[1] = M[r1][2]*M[r2][0] - M[r1][0]*M[r2][2];
                v[2] = M[r1][0]*M[r2][1] - M[r1][1]*M[r2][0];
                double nm = std::sqrt(v[0]*v[0]+v[1]*v[1]+v[2]*v[2]);
                if (nm > 1e-12) { v[0]/=nm; v[1]/=nm; v[2]/=nm; break; }
                v[0] = v[1] = v[2] = 0.0;
            }
        }
        if (v[0]==0 && v[1]==0 && v[2]==0) {
            // Degenerate: use canonical basis
            v[k] = 1.0;
        }
        eigenvectors[k][0] = v[0];
        eigenvectors[k][1] = v[1];
        eigenvectors[k][2] = v[2];
    }
}

// ============================================================
// Vector helpers
// ============================================================

struct Vec3 { double x, y, z; };

static Vec3 cs_add(Vec3 a, Vec3 b) { return {a.x+b.x, a.y+b.y, a.z+b.z}; }
static Vec3 cs_sub(Vec3 a, Vec3 b) { return {a.x-b.x, a.y-b.y, a.z-b.z}; }
static Vec3 cs_scale(Vec3 a, double s) { return {a.x*s, a.y*s, a.z*s}; }
static double cs_dot(Vec3 a, Vec3 b) { return a.x*b.x + a.y*b.y + a.z*b.z; }
static Vec3 cs_cross(Vec3 a, Vec3 b) {
    return {a.y*b.z-a.z*b.y, a.z*b.x-a.x*b.z, a.x*b.y-a.y*b.x};
}
static Vec3 cs_norm(Vec3 a) {
    double n = std::sqrt(cs_dot(a,a));
    if (n < 1e-15) return {1,0,0};
    return {a.x/n, a.y/n, a.z/n};
}

// ============================================================
// Data structures
// ============================================================

struct CnrbDef {
    int pid   = 0;
    int nsid  = 0;
    int pnode = 0;
    std::string title;
    bool hasTitle = false;
    size_t lineStart = 0;  // index of keyword line in rawLines
    size_t lineEnd   = 0;  // one past last line of this block
    std::vector<size_t> rows;  // 이 정의의 줄들 — 한 블록에 정의가 여럿이면 바꾼 정의의 줄만 지운다
};

struct NodeXYZ {
    double x = 0, y = 0, z = 0;
};

// ============================================================
// Parsing helpers (operate on raw line buffer)
// ============================================================

// 절점을 정의하는 키워드(NID X Y Z) — `*NODE_SCALAR` · `_THICKNESS` · `_TRANSFORM` 따위는 칸이 다르다
static bool cs_isNodeCard(const std::string& keywordLine) {
    const std::string kw = KooRemapper::deckscan::kwBare(KooRemapper::deckscan::keywordToken(keywordLine));
    return kw == "*NODE" || kw == "*NODE_MERGE";
}

static std::map<int, NodeXYZ> cs_parseNodes(const std::vector<std::string>& lines) {
    std::map<int, NodeXYZ> nodes;
    bool inNode = false;
    int fw = cs_fieldWidth;
    for (const auto& ln : lines) {
        std::string tr = cs_trim(ln);
        if (tr.empty()) continue;
        if (KooRemapper::deckscan::isKeywordLine(ln)) {   // 1열 규칙(리더와 같다 — 들여쓴 `*` 줄은 데이터 · 3차 5판 L-14)
            inNode = cs_isNodeCard(ln);
            fw = KooRemapper::keywordFieldWidth(ln, cs_fieldWidth);
            continue;
        }
        if (!inNode || tr[0] == '$') continue;
        // 덱 리더와 같은 읽기 — 예전엔 빈칸으로 가른 낱말만 보아 쉼표 줄 · 좌표가 부호로 붙은 줄의 절점을 빼거나 한 칸씩 밀었다
        int nid = 0;
        double p[3];
        if (KooRemapper::deckscan::readNodeLine(ln, fw, nid, p)) nodes[nid] = {p[0], p[1], p[2]};
    }
    return nodes;
}

static std::map<int, std::vector<int>> cs_parseNodeSets(const std::vector<std::string>& lines) {
    std::map<int, std::vector<int>> sets;
    bool inSet = false;
    bool hasTitle = false, titleDone = false, headerDone = false;
    int curSid = 0, curW = 10;
    for (const auto& ln : lines) {
        std::string tr = cs_trim(ln);
        if (tr.empty()) {   // 빈 줄이 제목일 수 있다 — 건너뛰면 SID 줄을 제목으로 버리고 절점 줄을 SID 로 읽는다
            titleDone = true;
            continue;
        }
        if (KooRemapper::deckscan::isKeywordLine(ln)) {   // 1열 규칙
            std::string up = cs_upper(tr);
            inSet = (up.rfind("*SET_NODE_LIST", 0) == 0);
            if (inSet) {
                curW = cs_cardW(ln);
                hasTitle   = (up.find("_TITLE") != std::string::npos);
                titleDone  = false;
                headerDone = false;
                curSid     = 0;
            }
            continue;
        }
        if (!inSet || tr[0] == '$') continue;
        if (hasTitle && !titleDone) { titleDone = true; continue; }
        if (!headerDone) {
            // First data line: SID DA1 DA2 DA3 DA4 ...
            curSid = cs_parseInt(cs_field10(ln, 0, curW));
            headerDone = true;
            sets[curSid]; // create entry
            continue;
        }
        // Node ID lines: 8 per line, 10-char fields(LONG 은 20)
        for (int i = 0; i < 8; ++i) {
            std::string tok = cs_field10(ln, i, curW);
            if (tok.empty()) break;
            int nid = cs_parseInt(tok);
            if (nid > 0) sets[curSid].push_back(nid);
        }
    }
    return sets;
}

// why — 정의의 경계를 단정할 수 없으면 까닭(부르는 쪽이 멈춘다)
static std::vector<CnrbDef> cs_parseCnrbs(const std::vector<std::string>& lines, std::string& why) {
    std::vector<CnrbDef> cnrbs;
    for (size_t i = 0; i < lines.size(); ++i) {
        std::string tr = cs_trim(lines[i]);
        if (!KooRemapper::deckscan::isKeywordLine(lines[i])) continue;   // 1열 규칙
        std::string up = cs_upper(tr);
        if (up.rfind("*CONSTRAINED_NODAL_RIGID_BODY", 0) != 0) continue;

        const bool title   = up.find("_TITLE") != std::string::npos;
        const bool inertia = up.find("_INERTIA") != std::string::npos;
        const bool over    = up.find("_OVERRIDE") != std::string::npos;
        const bool plain   = KooRemapper::deckscan::kwBare(KooRemapper::deckscan::keywordToken(lines[i])) == "*CONSTRAINED_NODAL_RIGID_BODY";
        std::vector<size_t> data;   // 카드 줄(빈 줄도 카드다 — 제목이 비어 있을 수 있다). 끝의 빈 줄은 여백
        size_t end = i + 1;
        for (; end < lines.size() && !KooRemapper::deckscan::isKeywordLine(lines[end]); ++end) {   // Block ends at next keyword line(1열 규칙)
            const std::string t = cs_trim(lines[end]);
            if (t.empty() ? !plain : t[0] != '$') data.push_back(end);
        }
        while (!data.empty() && cs_trim(lines[data.back()]).empty()) data.pop_back();

        // ★한 키워드 아래 정의가 여럿일 수 있다(일반 규칙 Vol_I 17865 — 「여러 데이터를 한 키워드 아래에」). 맨 키워드는 Card 1 뿐이라 줄마다 정의
        //   하나다(정본 `noderefs::find` 의 PNODE 읽기와 같은 규칙). 예전엔 첫 줄만 읽고 블록을 통째로 지워 뒤 정의가 말없이 사라졌다(2026-12-22 검토).
        //   옵션이 붙으면 카드 한 벌 = [TITLE] 1 [SPC] [INERTIA 3 · IRCS = 1 이면 4] [THERMAL](61036-61104). OVERRIDE 의 Card 7 은 있어도 없어도 된다
        const int w = cs_cardW(lines[i]);
        const size_t t0 = title ? 1u : 0u;
        for (size_t at = 0; at + t0 < data.size();) {
            CnrbDef def;
            def.hasTitle  = title;
            def.lineStart = i;
            def.lineEnd   = end;
            if (title) def.title = cs_trim(lines[data[at]]);
            // Data line: PID CID NSID PNODE ...  (10-char fields — LONG 은 20 · 예전엔 늘 10 으로 읽어 NSID 0 · 솔리드 0 개를 rc 0 으로 냈다)
            const std::string& card = lines[data[at + t0]];
            def.pid   = cs_parseInt(cs_field10(card, 0, w));
            // field 1 = CID (unused)
            def.nsid  = cs_parseInt(cs_field10(card, 2, w));
            def.pnode = std::abs(cs_parseInt(cs_field10(card, 3, w)));   // 음수로 적은 PNODE 도 그 절점이다(지역 좌표계로 내지 말라는 표지 · Vol_I 61187)
            size_t n = t0 + 1;
            if (up.find("_SPC") != std::string::npos) ++n;
            if (inertia) n += (at + n < data.size() && cs_parseInt(cs_field10(lines[data[at + n]], 4, w)) == 1) ? 4 : 3;
            if (up.find("_THERMAL") != std::string::npos) ++n;
            if (over && at + n + 1 == data.size()) ++n;   // 남은 한 줄은 Card 7
            for (size_t k = at; k < at + n && k < data.size(); ++k) def.rows.push_back(data[k]);
            at += n;
            cnrbs.push_back(std::move(def));
            if (over && at < data.size()) {
                why = "[cnrb2solid] line " + std::to_string(i + 1) + " " + up + " 블록에 정의가 둘 이상이다 — OVERRIDE 의 Card 7 은 있어도 없어도 "
                               "되어 정의의 경계를 단정할 수 없다. 정의마다 키워드를 따로 두고 다시 돌리십시오 — 출력 파일을 쓰지 않았습니다";
                return cnrbs;
            }
        }
    }
    return cnrbs;
}

// ============================================================
// PCA: detect cylinder axis from node cloud
// ============================================================

static Vec3 cs_detectAxis(const std::vector<NodeXYZ>& nodes,
                           const std::string& axisDir) {
    if (axisDir == "x") return {1,0,0};
    if (axisDir == "y") return {0,1,0};
    if (axisDir == "z") return {0,0,1};

    if (nodes.empty()) return {0,0,1};

    // Centroid
    double cx = 0, cy = 0, cz = 0;
    for (const auto& n : nodes) { cx += n.x; cy += n.y; cz += n.z; }
    cx /= nodes.size(); cy /= nodes.size(); cz /= nodes.size();

    // Covariance matrix (symmetric 3x3)
    double cov[3][3] = {};
    for (const auto& n : nodes) {
        double dx = n.x-cx, dy = n.y-cy, dz = n.z-cz;
        double v[3] = {dx, dy, dz};
        for (int r = 0; r < 3; ++r)
            for (int c = 0; c < 3; ++c)
                cov[r][c] += v[r]*v[c];
    }
    for (int r = 0; r < 3; ++r)
        for (int c = 0; c < 3; ++c)
            cov[r][c] /= (double)nodes.size();

    double evals[3];
    double evecs[3][3];
    cs_eigen3x3sym(cov, evals, evecs);

    // Largest eigenvalue eigenvector = cylinder axis
    Vec3 axis = {evecs[0][0], evecs[0][1], evecs[0][2]};

    // Snap to canonical axis if close (avoids floating-point tilt artifacts)
    if (std::fabs(axis.x) > 0.9) return {axis.x > 0 ? 1.0 : -1.0, 0, 0};
    if (std::fabs(axis.y) > 0.9) return {0, axis.y > 0 ? 1.0 : -1.0, 0};
    if (std::fabs(axis.z) > 0.9) return {0, 0, axis.z > 0 ? 1.0 : -1.0};
    return axis;
}

// ============================================================
// Build two perpendicular vectors to axis
// ============================================================

static void cs_buildPerp(Vec3 axis, Vec3& perp1, Vec3& perp2) {
    Vec3 up = {0, 0, 1};
    if (std::fabs(axis.z) > 0.9) up = {1, 0, 0};
    perp1 = cs_norm(cs_cross(axis, up));
    perp2 = cs_cross(axis, perp1);
}

// ============================================================
// Round Z value to grid (within tolerance)
// ============================================================

static double cs_roundZ(double z, double tol) {
    return std::round(z / tol) * tol;
}

// ============================================================
// Format a fixed-width LS-DYNA node line
// ============================================================

// 8칸을 넘긴 ID 들. `snprintf("%8d", …)` 는 **잘라 주지 않고 칸을 넓힌다** — 다음 칸을 침범한
// 줄이 조용히 나가고 LS-DYNA 는 엉뚱한 노드를 읽는다. 이 캠페인이 세 번 고친 부류다.
// 그래서 세어 두고 **쓰기 전에 거절한다**(`ModelAssembler` 의 `widthOverflow_` 와 같은 규약).
// 덱이 선언한 정수 칸 폭(`*KEYWORD I10=Y` 면 10, 없으면 8). 정본은 `deckFieldWidth` 하나다 —
// 리더와 쓰기가 다른 폭을 쓰면 새 층이 통째로 사라진다(ElementCardLayout.h:54 의 그 사고).
// ⚠ `*PART`·`*SET_NODE_LIST` 는 **표준이 10칸**이라 이 값과 무관하다(이미 `%10d` 다).
static std::string cs_widthOverflow;   // 사람이 읽을 요약(앞 몇 건만)
static int cs_widthOverflowCount = 0;  // 전체 건수
static int cs_widthOverflowMax = 0;    // 가장 큰 값

static long long cs_idCap() {
    long long cap = 1;
    for (int i = 0; i < cs_fieldWidth; ++i) cap *= 10;
    return cap - 1;          // 폭 8 → 99999999 · 폭 10 → 9999999999
}

static void cs_noteWidth(int v, const char* what) {
    if (v <= cs_idCap()) return;
    ++cs_widthOverflowCount;
    if (v > cs_widthOverflowMax) cs_widthOverflowMax = v;
    // ⚠ 앞 3건만 적는다. 전부 적으면 한 줄이 수백 개가 되어 **읽을 수 없는 보고**가 된다
    // (처음에 그렇게 만들어 봤다 — 노드 200여 개가 한 줄에 나왔다).
    if (cs_widthOverflowCount <= 3) {
        if (!cs_widthOverflow.empty()) cs_widthOverflow += ", ";
        cs_widthOverflow += std::string(what) + " " + std::to_string(v);
    }
}

// 새 번호 커서 — 정수 상한이면 올리지 않고 까닭을 적는다(쓰기 관문이 거절 · 2026-11-22). 예전의 `++커서` 는 상한에서 넘쳐
// -2147483648 부터의 절점 · 솔리드를 rc 0 으로 냈다(I10 덱의 번호가 상한일 때)
static std::string cs_idOverflow;
static int cs_bump(int& cursor, const char* what) {
    if (cursor >= std::numeric_limits<int>::max()) {
        if (cs_idOverflow.empty()) cs_idOverflow = KooRemapper::ids::limitWhy(what, (long long)cursor + 1);
        return cursor;
    }
    return ++cursor;
}

static std::string cs_fmtNode(int nid, double x, double y, double z) {
    cs_noteWidth(nid, "노드");
    char buf[128];
    // id 와 TC/RC 만 폭을 따른다 — 좌표는 그대로다(`KFileWriter.cpp:296-303` 과 같은 규칙).
    // 실수 칸도 덱 폭을 따른다 — LONG 은 20(Vol_I 19345 — (I20,3F20,2I20)) · 그 밖은 16
    const int rw = KooRemapper::realFieldWidth(cs_fieldWidth);
    const int prec = rw >= 20 ? 12 : 8;
    snprintf(buf, sizeof(buf), "%*d%s%s%s%*d%*d", cs_fieldWidth, nid,
             KooRemapper::formatRealField(x, rw, prec).c_str(), KooRemapper::formatRealField(y, rw, prec).c_str(),
             KooRemapper::formatRealField(z, rw, prec).c_str(), cs_fieldWidth, 0, cs_fieldWidth, 0);
    return std::string(buf);
}

// ============================================================
// Format a HEX8 element line (LS-DYNA)
// ============================================================

static std::string cs_fmtHex8(int eid, int pid,
    int n1,int n2,int n3,int n4, int n5,int n6,int n7,int n8) {
    cs_noteWidth(eid, "요소");
    cs_noteWidth(pid, "파트");
    for (int v : {n1, n2, n3, n4, n5, n6, n7, n8}) cs_noteWidth(v, "노드");
    // ⚠`%*d` 는 **폭을 인자로 먼저** 받는다 — 값만 나열하면 개수가 어긋나 쓰레기가 찍힌다.
    //   열 쌍을 손으로 늘어놓는 대신 모아서 돈다(한 쌍을 빠뜨려도 티가 안 나는 자리다).
    const int ids[10] = {eid, pid, n1, n2, n3, n4, n5, n6, n7, n8};
    std::string out;
    out.reserve(static_cast<size_t>(cs_fieldWidth) * 10);
    char cell[32];
    for (int v : ids) {
        snprintf(cell, sizeof(cell), "%*d", cs_fieldWidth, v);
        out += cell;
    }
    return out;
}

// ============================================================
// Format a 10-char field line value
// ============================================================

static std::string cs_fmt10(double v) {
    char buf[16];
    snprintf(buf, sizeof(buf), "%10.4E", v);
    return std::string(buf);
}

static std::string cs_fmt10i(int v) {
    char buf[16];
    snprintf(buf, sizeof(buf), "%10d", v);
    return std::string(buf);
}

// ============================================================
// Main per-CNRB conversion
// ============================================================

struct CnrbConvResult {
    std::vector<std::string> nodeLines;
    std::vector<std::string> elemLines;
    std::vector<std::string> partLines;
    std::vector<std::string> sectionLines;
    std::vector<std::string> matLines;
    std::vector<std::string> setLines;   // new SET_NODE_LIST for tied contact
    std::vector<std::string> contactLines;
    std::set<int> removedNodeIds;         // PNODE to remove from *NODE section
};

static bool cs_convertOneCnrb(
    const CnrbDef& cnrb,
    const std::map<int, NodeXYZ>& allNodes,
    const std::map<int, std::vector<int>>& nodeSets,
    const Cnrb2SolidConfig& cfg,
    int& nodeId, int& elemId, int& secId, int& matId, int& setId, int& contactCursor,
    CnrbConvResult& result,
    ConsoleOutput& console)
{
    // --- 1. Gather hole nodes ---
    auto sit = nodeSets.find(cnrb.nsid);
    if (sit == nodeSets.end() || sit->second.empty()) {
        console.warning("[cnrb2solid] NSID=" + std::to_string(cnrb.nsid) +
                        " not found or empty, skipping PID=" + std::to_string(cnrb.pid));
        return false;
    }
    const std::vector<int>& nsNodes = sit->second;

    std::vector<NodeXYZ> pts;
    for (int nid : nsNodes) {
        auto nit = allNodes.find(nid);
        if (nit != allNodes.end()) pts.push_back(nit->second);
    }
    if (pts.size() < 4) {
        console.warning("[cnrb2solid] PID=" + std::to_string(cnrb.pid) +
                        " has too few nodes (" + std::to_string(pts.size()) + "), skipping");
        return false;
    }

    // --- 2. PCA axis + center ---
    Vec3 axis = cs_detectAxis(pts, cfg.axisDirection);

    // Center from PNODE or centroid
    Vec3 center = {0, 0, 0};
    if (cnrb.pnode > 0) {
        auto pit = allNodes.find(cnrb.pnode);
        if (pit != allNodes.end()) {
            center = {pit->second.x, pit->second.y, pit->second.z};
            result.removedNodeIds.insert(cnrb.pnode);
        }
    }
    if (cnrb.pnode <= 0 || result.removedNodeIds.empty()) {
        for (const auto& p : pts) { center.x += p.x; center.y += p.y; center.z += p.z; }
        center.x /= pts.size(); center.y /= pts.size(); center.z /= pts.size();
    }

    Vec3 perp1, perp2;
    cs_buildPerp(axis, perp1, perp2);

    // --- 3. Cylindrical coordinates ---
    struct CylNode { double R, theta, Z; int origNid; };
    std::vector<CylNode> cylNodes;
    for (size_t i = 0; i < nsNodes.size(); ++i) {
        auto nit = allNodes.find(nsNodes[i]);
        if (nit == allNodes.end()) continue;
        Vec3 pt = {nit->second.x, nit->second.y, nit->second.z};
        Vec3 v  = cs_sub(pt, center);
        double Z     = cs_dot(v, axis);
        Vec3 radial  = cs_sub(v, cs_scale(axis, Z));
        double R     = std::sqrt(cs_dot(radial, radial));
        double theta = std::atan2(cs_dot(radial, perp2), cs_dot(radial, perp1));
        cylNodes.push_back({R, theta, Z, nsNodes[i]});
    }

    // --- 4. Z-level grouping ---
    std::map<double, std::vector<int>> zGroups; // rounded-Z → indices into cylNodes
    for (int i = 0; i < (int)cylNodes.size(); ++i) {
        double rz = cs_roundZ(cylNodes[i].Z, cfg.zTolerance);
        zGroups[rz].push_back(i);
    }

    // Sorted Z levels
    std::vector<double> zLevels;
    for (auto& kv : zGroups) zLevels.push_back(kv.first);
    std::sort(zLevels.begin(), zLevels.end());

    if (zLevels.size() < 2) {
        console.warning("[cnrb2solid] PID=" + std::to_string(cnrb.pid) +
                        " has only 1 Z-level, skipping");
        return false;
    }

    // --- 5. R-value per Z-level (use max R in each level) ---
    std::map<double, double> zRmax; // z → max R at that level
    for (double z : zLevels) {
        double rmax = 0;
        for (int idx : zGroups[z])
            rmax = std::max(rmax, cylNodes[idx].R);
        zRmax[z] = rmax;
    }

    double R_shaft_global = 0;
    for (auto& kv : zRmax) R_shaft_global = std::max(R_shaft_global, kv.second);

    // --- 6. Auto NumCircumNodes ---
    int N = cfg.numCircumNodes;
    if (N <= 0) {
        int maxPerLevel = 0;
        for (double z : zLevels) maxPerLevel = std::max(maxPerLevel, (int)zGroups[z].size());
        N = std::max(8, (maxPerLevel / 4) * 4); // round to multiple of 4
    }
    N = ((N + 3) / 4) * 4; // ensure multiple of 4
    int m = N / 4;

    // --- 7. Bolt head: add extra Z-level ---
    std::vector<double> allZ = zLevels; // may be extended
    std::map<double, double> zRlocal = zRmax; // z → local R for filtering

    double headR   = 0.0;
    double headZ   = 0.0;     // base Z of head (= extremal Z of shaft)
    double headTopZ = 0.0;    // outer Z of head
    bool   hasHead = (cfg.headOffsetR > 0.0 && cfg.headPosition != "none");

    if (hasHead) {
        headR = R_shaft_global + cfg.headOffsetR;

        // Determine head position
        double zMin = zLevels.front();
        double zMax = zLevels.back();

        bool atTop = true; // default
        if (cfg.headPosition == "bottom") {
            atTop = false;
        } else if (cfg.headPosition == "auto") {
            // Place head at the end with higher R (larger bolt feature)
            double rMin_side = zRmax[zMin];
            double rMax_side = zRmax[zMax];
            atTop = (rMax_side >= rMin_side);
        }

        if (atTop) {
            headZ    = zMax;
            headTopZ = zMax + cfg.headThickness;
        } else {
            headZ    = zMin;
            headTopZ = zMin - cfg.headThickness;
        }

        // Add head Z-level
        allZ.push_back(headTopZ);
        std::sort(allZ.begin(), allZ.end());
        zRlocal[headTopZ] = headR;
        // Head base Z-level also uses headR so head layer gets full ring set
        zRlocal[headZ]    = headR;
    }

    // --- 8. Determine radial rings ---
    // Build one ring per distinct R cluster found across all Z-levels,
    // plus additional rings for bolt head if present.

    // Collect and cluster all R values (from shaft levels only, not head)
    std::vector<double> allShaftR;
    for (double z : zLevels) allShaftR.push_back(zRmax[z]);
    std::sort(allShaftR.begin(), allShaftR.end());

    // Cluster with r_tolerance
    std::vector<double> rClusters;
    for (double rv : allShaftR) {
        if (rClusters.empty() || rv - rClusters.back() > cfg.rTolerance)
            rClusters.push_back(rv);
        else
            rClusters.back() = 0.5 * (rClusters.back() + rv); // running mean
    }

    // Ring radii = cluster centers * radiusScale
    std::vector<double> ringRadii;
    for (double rc : rClusters)
        ringRadii.push_back(rc * cfg.radiusScale);

    if (hasHead) {
        // Add head rings: evenly spaced from R_shaft to headR
        int headRings = std::max(1, (int)std::round(cfg.headOffsetR / (R_shaft_global / 2.0)));
        double R_shaft_scaled = R_shaft_global * cfg.radiusScale;
        for (int k = 1; k <= headRings; ++k)
            ringRadii.push_back(R_shaft_scaled + (headR - R_shaft_global) * k / headRings * cfg.radiusScale);
    }

    // --- 9. Generate nodes for all Z-levels at full R_max ---
    // Node layout per Z-level:
    //   core nodes: (m+1)*(m+1)  indices [0 .. (m+1)*(m+1)-1]
    //   ring nodes: N * numRings  indices [(m+1)*(m+1) .. ]
    //
    // We store: zNodeMap[z][ring_or_core_idx] = global node ID

    double coreHalf = ringRadii[0] * cfg.innerRadiusRatio; // half-side of core square

    // Maps: per Z-level → flat array of node IDs
    //   coreBase: (m+1)*(m+1) nodes
    //   ringBase per ring: N nodes
    struct ZNodes {
        std::vector<int> core;  // (m+1)*(m+1) entries, row-major [i*(m+1)+j]
        std::vector<std::vector<int>> rings; // rings[ri][k]
    };

    std::map<double, ZNodes> zNodes;

    // theta offset: align ring node 0 with core corner direction
    // Core corner at (-d, -d) → angle = 5π/4
    double thetaOffset = 5.0 * M_PI / 4.0;

    for (double z : allZ) {
        ZNodes zn;
        // Core nodes
        Vec3 zCenter = cs_add(center, cs_scale(axis, z));
        zn.core.resize((m+1)*(m+1));
        for (int ci = 0; ci <= m; ++ci) {
            for (int cj = 0; cj <= m; ++cj) {
                double xl = -coreHalf + 2.0*coreHalf*ci/m;
                double yl = -coreHalf + 2.0*coreHalf*cj/m;
                Vec3 pos = cs_add(cs_add(zCenter,
                                  cs_scale(perp1, xl)),
                                  cs_scale(perp2, yl));
                cs_bump(nodeId, "새 절점 번호");
                zn.core[ci*(m+1)+cj] = nodeId;
                result.nodeLines.push_back(cs_fmtNode(nodeId, pos.x, pos.y, pos.z));
            }
        }
        // Ring nodes (all rings, at their radii)
        zn.rings.resize(ringRadii.size());
        for (int ri = 0; ri < (int)ringRadii.size(); ++ri) {
            double R_ring = ringRadii[ri];
            zn.rings[ri].resize(N);
            for (int k = 0; k < N; ++k) {
                double theta = thetaOffset + 2.0*M_PI*k/N;
                Vec3 pos = cs_add(cs_add(zCenter,
                                  cs_scale(perp1, R_ring*std::cos(theta))),
                                  cs_scale(perp2, R_ring*std::sin(theta)));
                cs_bump(nodeId, "새 절점 번호");
                zn.rings[ri][k] = nodeId;
                result.nodeLines.push_back(cs_fmtNode(nodeId, pos.x, pos.y, pos.z));
            }
        }
        zNodes[z] = std::move(zn);
    }

    // --- 10. Generate elements layer by layer ---
    // For each consecutive Z-pair, determine R_local and create elements up to that ring
    for (int li = 0; li + 1 < (int)allZ.size(); ++li) {
        double zBot = allZ[li];
        double zTop = allZ[li+1];

        // R_local for this layer = min of R at bot and top * scale
        // (zRlocal already has headR for headZ and headTopZ levels)
        double rBot = zRlocal.count(zBot) ? zRlocal[zBot] : R_shaft_global;
        double rTop = zRlocal.count(zTop) ? zRlocal[zTop] : R_shaft_global;
        double rLocal = std::min(rBot, rTop) * cfg.radiusScale;

        const ZNodes& znBot = zNodes[zBot];
        const ZNodes& znTop = zNodes[zTop];

        // Core elements: m*m per layer
        for (int ci = 0; ci < m; ++ci) {
            for (int cj = 0; cj < m; ++cj) {
                // Bottom face CCW: (ci,cj)→(ci+1,cj)→(ci+1,cj+1)→(ci,cj+1)
                int b0 = znBot.core[ ci   *(m+1)+ cj  ];
                int b1 = znBot.core[(ci+1)*(m+1)+ cj  ];
                int b2 = znBot.core[(ci+1)*(m+1)+(cj+1)];
                int b3 = znBot.core[ ci   *(m+1)+(cj+1)];
                int t0 = znTop.core[ ci   *(m+1)+ cj  ];
                int t1 = znTop.core[(ci+1)*(m+1)+ cj  ];
                int t2 = znTop.core[(ci+1)*(m+1)+(cj+1)];
                int t3 = znTop.core[ ci   *(m+1)+(cj+1)];
                cs_bump(elemId, "새 요소 번호");
                result.elemLines.push_back(cs_fmtHex8(elemId, cnrb.pid,
                    b0, b1, b2, b3, t0, t1, t2, t3));
            }
        }

        // Shell (core→ring0) elements: N per layer
        // Core boundary nodes CCW order (4m = N segments):
        // Bottom: (0,0)→(1,0)→...→(m,0)  [m seg]
        // Right:  (m,0)→(m,1)→...→(m,m)  [m seg]
        // Top:    (m,m)→(m-1,m)→...→(0,m)[m seg]
        // Left:   (0,m)→(0,m-1)→...→(0,1)[m seg]
        std::vector<int> coreBoundaryBot(N), coreBoundaryTop(N);
        for (int k = 0; k < N; ++k) {
            int seg = k;
            int ci_b, cj_b;
            if      (seg <   m) { ci_b = seg;     cj_b = 0; }
            else if (seg <  2*m){ ci_b = m;        cj_b = seg - m; }
            else if (seg <  3*m){ ci_b = 3*m-seg;  cj_b = m; }
            else                { ci_b = 0;        cj_b = N-seg; }
            coreBoundaryBot[k] = znBot.core[ci_b*(m+1)+cj_b];
            coreBoundaryTop[k] = znTop.core[ci_b*(m+1)+cj_b];
        }

        // Check if shaft ring is within R_local
        if (ringRadii[0] <= rLocal * 1.01) {
            for (int k = 0; k < N; ++k) {
                int kn = (k+1) % N;
                // Bottom: outer[k]→outer[k+1]→core[k+1]→core[k]
                int b0 = znBot.rings[0][k];
                int b1 = znBot.rings[0][kn];
                int b2 = coreBoundaryBot[kn];
                int b3 = coreBoundaryBot[k];
                int t0 = znTop.rings[0][k];
                int t1 = znTop.rings[0][kn];
                int t2 = coreBoundaryTop[kn];
                int t3 = coreBoundaryTop[k];
                cs_bump(elemId, "새 요소 번호");
                result.elemLines.push_back(cs_fmtHex8(elemId, cnrb.pid,
                    b0, b1, b2, b3, t0, t1, t2, t3));
            }
        }

        // Additional rings (head or multi-radius)
        for (int ri = 1; ri < (int)ringRadii.size(); ++ri) {
            if (ringRadii[ri] > rLocal * 1.01) break;
            for (int k = 0; k < N; ++k) {
                int kn = (k+1) % N;
                int b0 = znBot.rings[ri][k];
                int b1 = znBot.rings[ri][kn];
                int b2 = znBot.rings[ri-1][kn];
                int b3 = znBot.rings[ri-1][k];
                int t0 = znTop.rings[ri][k];
                int t1 = znTop.rings[ri][kn];
                int t2 = znTop.rings[ri-1][kn];
                int t3 = znTop.rings[ri-1][k];
                cs_bump(elemId, "새 요소 번호");
                result.elemLines.push_back(cs_fmtHex8(elemId, cnrb.pid,
                    b0, b1, b2, b3, t0, t1, t2, t3));
            }
        }
    }

    // --- 11. Part, Section, Material ---
    cs_bump(secId, "새 섹션 번호");
    cs_bump(matId, "새 재질 번호");

    result.partLines.push_back("*PART");
    result.partLines.push_back(cnrb.title.empty() ? "CNRB_" + std::to_string(cnrb.pid) + "_Solid" : cnrb.title + "_Solid");
    {
        char buf[128];
        snprintf(buf, sizeof(buf), "%10d%10d%10d", cnrb.pid, secId, matId);
        result.partLines.push_back(std::string(buf));
    }

    result.sectionLines.push_back("*SECTION_SOLID_TITLE");
    result.sectionLines.push_back("CNRB_" + std::to_string(cnrb.pid) + "_Section");
    {
        char buf[64]; snprintf(buf, sizeof(buf), "%10d%10d", secId, 1);
        result.sectionLines.push_back(std::string(buf));
    }

    result.matLines.push_back("*MAT_ELASTIC_TITLE");
    result.matLines.push_back("CNRB_" + std::to_string(cnrb.pid) + "_Material");
    {
        char buf[128];
        snprintf(buf, sizeof(buf), "%10d%s%s%s",
            matId, cs_fmt10(cfg.RHO).c_str(), cs_fmt10(cfg.E).c_str(), cs_fmt10(cfg.PR).c_str());
        result.matLines.push_back(std::string(buf));
    }

    // --- 12. Tied Contact (original hole nodes ↔ new solid part) ---
    cs_bump(setId, "새 세트 번호");

    // SET_NODE_LIST for original CNRB nodes
    result.setLines.push_back("*SET_NODE_LIST_TITLE");
    result.setLines.push_back("Tied_CNRB_" + std::to_string(cnrb.pid));
    {
        char buf[128];
        snprintf(buf, sizeof(buf), "%10d       0.0       0.0       0.0       0.0", setId);
        result.setLines.push_back(std::string(buf));
    }
    // Write node IDs, 8 per line
    for (int i = 0; i < (int)nsNodes.size(); i += 8) {
        std::string ln;
        for (int j = i; j < std::min(i+8, (int)nsNodes.size()); ++j)
            ln += cs_fmt10i(nsNodes[j]);
        result.setLines.push_back(ln);
    }

    // CONTACT_TIED_SURFACE_TO_SURFACE_OFFSET — CID 는 덱(과 인클루드)의 기존 `_ID` CID **위로** 낸다.
    // 예전에는 함수 안 `static` 카운터가 1 부터 냈다 — 덱의 기존 접촉 CID 1 과 겹쳤다(재현 rc 0). 같은 CID 가
    // 둘이면 LS-DYNA 가 키워드 단계에서 멈춘다(단독 contact 와 같은 규율).
    const int contactId = cs_bump(contactCursor, "새 접촉 번호");
    result.contactLines.push_back("*CONTACT_TIED_SURFACE_TO_SURFACE_OFFSET_ID");
    {
        char buf[64]; snprintf(buf, sizeof(buf), "%10d", contactId);
        result.contactLines.push_back(std::string(buf) + "                                            Tied_CNRB_" + std::to_string(cnrb.pid));
    }
    {
        char buf[128];
        // SSID=setId(SSTYP=4 node set), MSID=cnrb.pid(MSTYP=3 part)
        snprintf(buf, sizeof(buf),
            "%10d%10d%10d%10d%10d%10d%10d%10d",
            setId, cnrb.pid, 4, 3, 0, 0, 0, 0);
        result.contactLines.push_back(std::string(buf));
    }
    result.contactLines.push_back("       0.0       0.0       0.0       0.0       0.0         0      0.011.0000E+20");
    result.contactLines.push_back("       1.0       1.0       0.0       0.0       1.0       1.0       1.0       1.0");

    return true;
}

// ============================================================
// cnrb2solid_convert  — main entry point
// ============================================================

// 마지막 거절 까닭(cnrb2solid_convert 가 -1 을 돌려줄 때 — assemble 이 그 글을 errorMessage_ 로 쓴다 · 검토 결정 Q5)
static std::string cs_lastError;
static std::set<int> cs_readNodes;   // 마지막 convert 의 대상 CNRB 가 읽은 절점(단독 쪽 겹친 번호 관문 · 검토 결정 Q4)
const std::string& cnrb2solid_lastError() { return cs_lastError; }
const std::set<int>& cnrb2solid_lastReadNodes() { return cs_readNodes; }

int cnrb2solid_convert(std::vector<std::string>& lines,
                       const Cnrb2SolidConfig& cfg,
                       int& maxNodeId, int& maxElemId,
                       int& maxSecId,  int& maxMatId,
                       int& maxSetId,  int& /*maxPartId*/,
                       int& maxContactId,
                       ConsoleOutput& console,
                       const std::function<bool(int, double&, double&, double&)>& curPos,
                       const std::vector<KooRemapper::newnoderefs::Source>& others)
{
    // ★덱이 선언한 칸 폭을 **여기서 한 번** 정한다. 전에는 `%8d` 로 못 박혀 있어서
    //   `*KEYWORD I10=Y` 덱에 8칸으로 써 넣었다 — 선언 10칸·본문 8칸 덱이 되고, 그것을
    //   다시 읽는 쪽은 칸을 어긋나게 자른다(ElementCardLayout.h:54 가 경고한 그 사고).
    cs_fieldWidth = KooRemapper::deckFieldWidth(lines);
    cs_lastError.clear();
    cs_widthOverflow.clear();
    cs_idOverflow.clear();
    cs_widthOverflowCount = 0;
    cs_widthOverflowMax = 0;

    {   // 음수를 버리는 두 칸 — 쓰지 않는다고 말한다(2026-12-26)
        std::string neg;
        kw_addNegative(neg, "num_circum_nodes", cfg.numCircumNodes);
        kw_addNegative(neg, "head_offset_r", cfg.headOffsetR);
        if (!neg.empty()) console.warning(kw_negativeIgnoredNote("cnrb2solid", neg, "기본값을 쓴다(num_circum_nodes 는 절점 수에서 셈 · head_offset_r 은 볼트 머리 없음)"));
    }

    // 받는 낱말만(비우면 auto) — 예전엔 모르는 낱말(`zz` · `+z`)이 말없이 auto 로 돌았다(rc 0 · 2026-12-24)
    if (const std::string& a = cfg.axisDirection; !a.empty() && a != "auto" && a != "x" && a != "y" && a != "z") {
        cs_lastError = "[cnrb2solid] unsupported axis_direction '" + a + "' (allowed: auto, x, y, z) — 출력 파일을 쓰지 않았습니다";
        return -1;
    }

    // Build lookup structures — ★주 덱의 첫 *END 앞만 읽는다(LS-DYNA 는 거기서 멈춘다). 덱 전체를 읽어, 첫 *END 뒤의 읽히지 않는
    //   CNRB 를 산 솔리드로 바꿔 첫 *END 앞에 넣고 그 PNODE 를 *NODE 에서 지웠다(2026-11-08 재검토 TCN_dead). 줄 차례는 앞부분이라 그대로다
    const size_t liveEnd = KooRemapper::deckscan::firstEndLine(lines);
    const std::vector<std::string> live(lines.begin(), lines.begin() + static_cast<std::ptrdiff_t>(liveEnd));
    auto allNodes  = cs_parseNodes(live);
    auto nodeSets  = cs_parseNodeSets(live);
    auto cnrbs     = cs_parseCnrbs(live, cs_lastError);
    if (!cs_lastError.empty()) return -1;

    // ★고른 PID 의 CNRB 가 없으면 멈춘다(cnrb2spring 과 같은 규칙 · 2026-12-22) — 0 개를 바꾸고 rc 0 이 되지 않게
    {
        std::set<int> have, missing;
        for (const auto& c : cnrbs) have.insert(c.pid);
        for (int p : cfg.targetPids) if (!have.count(p)) missing.insert(p);
        if (!missing.empty()) {
            std::string l;
            for (int p : missing) l += (l.empty() ? "" : ", ") + std::to_string(p);
            cs_lastError = "[cnrb2solid] target_pid(s) 에 적은 PID 인 CNRB 가 주 덱에 없습니다: " + l +
                           " — 인클루드 안에 있으면 `flatten_includes: true` 로 펼쳐 돌리십시오 — 출력 파일을 쓰지 않았습니다";
            return -1;
        }
    }
    if (cnrbs.empty()) {
        console.println("[cnrb2solid] No *CONSTRAINED_NODAL_RIGID_BODY found.");
        return 0;
    }
    // 대상 CNRB 가 읽는 절점(절점 세트 · PNODE) — 볼트 자리는 이 절점만 읽는다(cs_convertOneCnrb)
    cs_readNodes.clear();
    {
        std::set<int> wantPid(cfg.targetPids.begin(), cfg.targetPids.end());
        for (const auto& cnrb : cnrbs) {
            if (!wantPid.empty() && !wantPid.count(cnrb.pid)) continue;
            if (auto it = nodeSets.find(cnrb.nsid); it != nodeSets.end()) cs_readNodes.insert(it->second.begin(), it->second.end());
            if (cnrb.pnode > 0) cs_readNodes.insert(cnrb.pnode);
        }
        cs_readNodes.erase(0);
    }
    // ★같은 assemble 의 앞 op 이 옮긴 절점은 지금 자리로(δ8a M15 · 2026-12-12 — M7 과 같은 규칙). 예전엔 덱 줄의 원 자리만 읽어 bend · warpage ·
    //   indent 뒤 볼트를 옛 구멍 자리 · 옛 고리 묶음으로 지었다(rc 0 · 두 걸음과 다른 볼트).
    //   읽는 절점만 묻는다(2026-12-19 · 검토 결정 Q4 — 지금 자리를 묻는 일이 겹친 번호 표시이므로 볼트가 안 읽는 절점까지 물으면 넓게 막는다)
    if (curPos)
        for (int nid : cs_readNodes) {
            auto it = allNodes.find(nid);
            if (it == allNodes.end()) continue;
            double x = 0, y = 0, z = 0;
            if (curPos(nid, x, y, z)) { it->second.x = x; it->second.y = y; it->second.z = z; }
        }
    // ★대상 CNRB 의 절점(절점 세트 · PNODE)이 주 덱에 없으면 멈춘다(2026-12-19 · 12차 RD 검토 결정 Q5 (나) 「cnrb2solid · load · boundary · rbe —
    //   대상 파트 요소의 절점이 주 덱에 없으면 rc 1(targetsReachable 꼴 · 이번 판)」). 이 op 은 주 덱 *NODE 로 볼트 자리를 셈한다 — 예전엔 인클루드에
    //   있는 절점을 건너뛰어 볼트를 틀린 자리에 짓거나(절반) 0 개를 바꾸고 rc 0 이었다
    {
        std::set<int> wantPid(cfg.targetPids.begin(), cfg.targetPids.end());
        for (const auto& cnrb : cnrbs) {
            if (!wantPid.empty() && !wantPid.count(cnrb.pid)) continue;
            std::vector<int> nids;
            if (auto it = nodeSets.find(cnrb.nsid); it != nodeSets.end()) nids = it->second;
            if (cnrb.pnode > 0) nids.push_back(cnrb.pnode);
            size_t miss = 0;
            int first = 0;
            for (int nid : nids)
                if (nid > 0 && !allNodes.count(nid)) { if (miss++ == 0) first = nid; }
            if (miss == 0) continue;
            cs_lastError = "[cnrb2solid] CNRB PID " + std::to_string(cnrb.pid) + " 의 절점 " + std::to_string(miss) +
                           " 개가 주 덱에 없다(첫째 절점 " + std::to_string(first) + ") — 주 덱 *NODE 로 볼트 자리를 셈하므로 다룰 수 없다. "
                           "절점이 인클루드 안에 있으면 `flatten_includes: true` 로 펼쳐 돌리십시오 — 출력 파일을 쓰지 않았습니다";
            return -1;   // 부르는 쪽이 cnrb2solid_lastError() 를 낸다
        }
    }

    // Seed max IDs from parsed nodes/elements (if not already set by caller)
    if (maxNodeId == 0) for (auto& kv : allNodes) maxNodeId = std::max(maxNodeId, kv.first);

    int converted = 0;
    std::set<int> targetSet(cfg.targetPids.begin(), cfg.targetPids.end());

    // Collect all conversion results and track which lines to remove
    std::vector<bool> rm(lines.size(), false);          // 바꾼 정의의 줄 — 그 블록의 정의를 다 바꿨으면 키워드 · 주석까지
    std::map<size_t, std::pair<size_t, size_t>> blocksLeft;   // 블록(키워드 줄) → 블록 끝 · 안 바꾼 정의 수
    for (const auto& c : cnrbs) { auto& b = blocksLeft[c.lineStart]; b.first = c.lineEnd; ++b.second; }
    std::set<int>  allRemovedNodeIds;
    std::vector<std::string> insertLines; // appended before *END

    for (const auto& cnrb : cnrbs) {
        if (!targetSet.empty() && targetSet.find(cnrb.pid) == targetSet.end()) continue;

        CnrbConvResult res;
        bool ok = cs_convertOneCnrb(cnrb, allNodes, nodeSets, cfg,
                                     maxNodeId, maxElemId, maxSecId, maxMatId, maxSetId, maxContactId,
                                     res, console);
        if (!ok) continue;

        // Mark CNRB definition for removal
        for (size_t i : cnrb.rows) rm[i] = true;
        if (auto& b = blocksLeft[cnrb.lineStart]; --b.second == 0) std::fill(rm.begin() + static_cast<std::ptrdiff_t>(cnrb.lineStart), rm.begin() + static_cast<std::ptrdiff_t>(b.first), true);
        for (int nid : res.removedNodeIds) allRemovedNodeIds.insert(nid);

        // Collect insert lines
        insertLines.push_back("$$ --- CNRB2SOLID: PID=" + std::to_string(cnrb.pid) + " ---");
        insertLines.push_back("*NODE");
        for (auto& l : res.nodeLines)    insertLines.push_back(l);
        insertLines.push_back("*ELEMENT_SOLID");
        for (auto& l : res.elemLines)    insertLines.push_back(l);
        for (auto* v : {&res.partLines, &res.sectionLines, &res.matLines, &res.setLines, &res.contactLines})
            KooRemapper::widenGeneratedCards(*v, cs_fieldWidth);   // LONG 덱이면 새 카드도 20 칸으로
        for (auto& l : res.partLines)    insertLines.push_back(l);
        for (auto& l : res.sectionLines) insertLines.push_back(l);
        for (auto& l : res.matLines)     insertLines.push_back(l);
        for (auto& l : res.setLines)     insertLines.push_back(l);
        for (auto& l : res.contactLines) insertLines.push_back(l);
        ++converted;
    }

    if (converted == 0) return 0;

    // ★지울 PNODE 를 정본이 읽는 카드(세트 · SPC · 하중 · 이력 · 보간 …)가 가리키면 멈춘다(사용자 결정 12-21 · 12-22 — 예전엔 없는 절점을 가리킨 채
    //   rc 0). 바꾸면서 지우는 CNRB 정의는 매달린 것이 아니다(주석 줄로 가려 줄 번호를 지킨다)
    {
        std::vector<std::string> kept = live;
        for (size_t i = 0; i < kept.size(); ++i) if (rm[i]) kept[i] = "$";
        std::vector<KooRemapper::newnoderefs::Source> src{{&kept, true, "deck"}};
        src.insert(src.end(), others.begin(), others.end());
        // 셸 · 솔리드 같은 격자 요소가 그 절점을 쓰면 요소가 없는 절점을 문다(보 · 이산 · 안전띠는 아래 정본이 읽는다)
        for (const auto& s : src) {
            size_t n = 0, first = 0;
            KooRemapper::forEachElementCard(*s.lines, [&](const KooRemapper::ElementCardView& c) {
                if (std::any_of(c.nodes.begin(), c.nodes.end(), [&](int v) { return allRemovedNodeIds.count(v) > 0; }) && n++ == 0) first = c.line + 1;
            });
            if (n == 0) continue;
            std::string where = &s == &src.front() ? std::string() : s.label;
            if (where.empty() && !cfg.flatOf.empty()) {   // 펼친 덱 — 원래 파일의 줄로 말한다
                const auto at = KooRemapper::include_closure::flatPlaces(cfg.flatOf, kept, {first - 1});
                where = at.empty() ? "펼친 덱의 줄 번호" : at[0].first;
                if (!at.empty()) first = at[0].second;
            }
            cs_lastError = "[cnrb2solid] 지울 PNODE 를 요소 " + std::to_string(n) + " 개가 절점으로 쓴다(첫째 line " + std::to_string(first) +
                           (where.empty() ? where : " — " + where) + ") — 요소와 떨어진 기준 절점을 PNODE 로 주고 다시 돌리십시오 — "
                           "출력 파일을 쓰지 않았습니다";
            return -1;
        }
        std::string unread;
        cs_lastError = KooRemapper::newnoderefs::deadNodeLineRefusal("cnrb2solid", src, cs_fieldWidth,
                                                                     [&](int v) { return allRemovedNodeIds.count(v) > 0; }, cfg.flatOf, unread);
        if (!cs_lastError.empty()) return -1;
        if (!unread.empty()) console.println(unread);
    }

    // ★새 형상(볼트 원통)의 절점은 세트 · 절점 줄에 넣지 않고, 구멍 절점(바꾼 CNRB 의 절점 세트)이 그 CNRB 밖의 목록 세트 · IV · SPC 줄에 있었으면
    //   경고 한 줄(사용자 결정 A4 · 12-19) — 바꾼 CNRB 자신의 NSID 는 원천의 정의라 세지 않는다
    {
        std::vector<int> src;
        std::set<int> ownSets;
        size_t newNodes = 0;
        for (const auto& cnrb : cnrbs) {
            if (!targetSet.empty() && targetSet.find(cnrb.pid) == targetSet.end()) continue;
            ownSets.insert(cnrb.nsid);
            if (auto it = nodeSets.find(cnrb.nsid); it != nodeSets.end()) src.insert(src.end(), it->second.begin(), it->second.end());
        }
        bool inNode = false;
        for (const auto& l : insertLines) {   // 새 *NODE 줄 수
            if (!l.empty() && l[0] == '*') { inNode = l.rfind("*NODE", 0) == 0; continue; }
            if (inNode && !l.empty() && l[0] != '$') ++newNodes;
        }
        auto r = KooRemapper::newnoderefs::sourceRefs({{&live, true, "deck"}}, cs_fieldWidth, src);
        for (int s : ownSets) r.sets.erase(s);
        const std::string w = KooRemapper::newnoderefs::newGeometryWarning("cnrb2solid", newNodes, r);
        if (!w.empty()) console.println(w);
    }

    // --- Remove PNODE lines from *NODE section (첫 *END 앞만 — 그 뒤 줄은 그대로 둔다) ---
    bool inNodeSection = false, nodeCard = false;
    int nodeFw = cs_fieldWidth;
    for (size_t i = 0; i < liveEnd; ++i) {
        if (rm[i]) continue;
        std::string tr = cs_trim(lines[i]);
        if (tr.empty()) continue;
        if (KooRemapper::deckscan::isKeywordLine(lines[i])) {   // 1열 규칙
            // 첫 칸이 절점 번호인 블록만(2026-12-26) — `*NODE_TRANSFORM` 의 변환 번호가 지운 PNODE 와 같으면 그 카드를 지웠다
            inNodeSection = KooRemapper::nodeRows(KooRemapper::deckscan::kwBare(KooRemapper::deckscan::keywordToken(lines[i]))) != KooRemapper::NodeRows::Other;
            nodeCard = cs_isNodeCard(lines[i]);
            nodeFw = KooRemapper::keywordFieldWidth(lines[i], cs_fieldWidth);
            continue;
        }
        if (!inNodeSection || tr[0] == '$') continue;
        const int nid = nodeCard ? KooRemapper::deckscan::nodeLineId(lines[i], nodeFw) : cs_parseInt(cs_splitWS(lines[i])[0]);
        if (allRemovedNodeIds.count(nid)) rm[i] = true;
    }

    // Build new line buffer — 지운 줄을 빼고, 새 카드는 주 덱의 **첫** *END 앞에 한 번(없으면 끝에). 예전엔 *END 마다 넣어 *END 가
    // 둘인 덱에 새 솔리드 · 절점 · 접촉이 두 벌 나갔고, *END 가 없는 덱에는 넣지 않아 CNRB 만 지워진 덱이 나갔다(셋째 묶음)
    std::vector<std::string> newLines;
    newLines.reserve(lines.size() + insertLines.size());
    for (size_t i = 0; i < lines.size(); ++i)
        if (!rm[i]) newLines.push_back(lines[i]);
    newLines.insert(newLines.begin() + static_cast<std::ptrdiff_t>(KooRemapper::deckscan::firstEndLine(newLines)),
                    insertLines.begin(), insertLines.end());
    lines = std::move(newLines);
    return converted;
}

// ============================================================
// Standalone YAML runner
// ============================================================

int runCnrb2Solid(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("cnrb2solid", tabLine));
            return 1;
        }
    }
    KooRemapper::YamlIn f(yamlFile);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + yamlFile) : f.error()); return 1; }
    KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다

    std::string configDir;
    size_t lastSlash = yamlFile.find_last_of("/\\");
    if (lastSlash != std::string::npos) configDir = yamlFile.substr(0, lastSlash);

    std::string modelFile, outputFile;
    bool flattenIncludes = false;   // `flatten_includes: true` — 인클루드 닫힘을 펼쳐 한 덱으로(2026-10-17)
    Cnrb2SolidConfig cfg;
    // D12(2026-12-03) — 아는 키 표(아래 분기가 읽는 그대로). 모르는 키는 경고 한 줄 · rc 그대로
    KooRemapper::YamlKeyGuard keyGuard("cnrb2solid", {"model", "flatten_includes", "output", "E", "PR", "pr", "RHO", "rho",
        "radius_scale", "num_circum_nodes", "inner_radius_ratio", "axis_direction", "z_tolerance", "r_tolerance", "head_offset_r",
        "head_thickness", "head_position"});

    std::string line;
    while (std::getline(f, line)) {
        std::string tr = cs_trim(line);
        if (tr.empty() || tr[0] == '#') continue;
        size_t cp = tr.find(':');
        if (cp == std::string::npos) continue;
        std::string key = cs_trim(tr.substr(0, cp));
        if (auto m = keyGuard.check(key); !m.empty()) console.warning(m);   // D12
        // 예전엔 값의 첫 '#' 에서 자르고 따옴표도 떼지 않아 'model: "bolt.k"' 를 못 열고 'output: solid#1.k' 는 'solid' 로 썼다
        std::string val = cs_trim(KooRemapper::yamlStripComment(tr.substr(cp + 1)));
        // 값을 감싼 따옴표를 푼다 — 공통 규칙(util/YamlComment.h · 큰따옴표 안 이스케이프 \uXXXX 도 · 2026-12-03 전엔 바깥 따옴표만 벗겼다)
        val = KooRemapper::yamlDecodeQuotedScalar(val);
        // 수 칸은 값 전체가 수일 때만 받는다(사용자 결정 Q3 · U4 — 못 읽으면 「<키> 를 수로 읽지 못했다」 rc 1). 예전엔 둘레의 말없는
        //   catch(...) 가 못 읽은 값을 버리고 std::stod · std::stoi 가 앞머리 수만 읽었다(「1,5」 → 1 · rc 0). 빈 값은 글 · 참거짓 칸에서만
        //   「안 준 것」 이고 수 칸의 빈 값(`E:`)은 rc 1 이다(2026-12-13 결정 「사람이 손으로 쓴 YAML 의 key:(값 빠뜨림)는 rc 1」)
        if (val.empty() && (key == "model" || key == "flatten_includes" || key == "output" || key == "axis_direction" ||
                            key == "head_position")) continue;
        if      (key == "model")               modelFile        = val;
        else if (key == "flatten_includes") { bool ok = true; flattenIncludes = KooRemapper::yamlBoolValue(val, ok); if (!ok) console.warning("flatten_includes 값 「" + val + "」 을 참·거짓으로 읽지 못했다 — true 로 주라(지금은 펼치지 않는다)"); }
        else if (key == "output")              outputFile       = val;
        else if (key == "E")                   cfg.E            = KooRemapper::yamlReal("E", val);
        else if (key == "PR" || key == "pr")   cfg.PR           = KooRemapper::yamlReal(key, val);
        else if (key == "RHO" || key == "rho") cfg.RHO          = KooRemapper::yamlReal(key, val);
        else if (key == "radius_scale")        cfg.radiusScale  = KooRemapper::yamlReal("radius_scale", val);
        else if (key == "num_circum_nodes")    cfg.numCircumNodes = KooRemapper::yamlInt("num_circum_nodes", val);
        else if (key == "inner_radius_ratio")  cfg.innerRadiusRatio = KooRemapper::yamlReal("inner_radius_ratio", val);
        else if (key == "axis_direction")      cfg.axisDirection = val;
        else if (key == "z_tolerance")         cfg.zTolerance   = KooRemapper::yamlReal("z_tolerance", val);
        else if (key == "r_tolerance")         cfg.rTolerance   = KooRemapper::yamlReal("r_tolerance", val);
        else if (key == "head_offset_r")       cfg.headOffsetR  = KooRemapper::yamlReal("head_offset_r", val);
        else if (key == "head_thickness")      cfg.headThickness = KooRemapper::yamlReal("head_thickness", val);
        else if (key == "head_position")       cfg.headPosition = val;
    }

    if (modelFile.empty())  { console.error("cnrb2solid: 'model' not specified");  return 1; }
    if (outputFile.empty()) { console.error("cnrb2solid: 'output' not specified"); return 1; }

    auto resolvePath = [&](const std::string& p) -> std::string {
        return KooRemapper::yamlResolvePath(configDir, p);   // YAML 폴더 기준(절대 경로는 그대로)
    };
    std::string modelPath = resolvePath(modelFile);
    std::string outPath   = resolvePath(outputFile);
    // ★`flatten_includes`(2026-10-17) — 인클루드 닫힘을 펼친 덱(주 덱 옆 임시 파일)을 읽고 고친다 · 산출은 홀로 선다
    // ★쓰기 관문(2026-11-07 · output_guard) — 쓸 파일이 설정 · 모델 · 그 인클루드와 같은 파일이면 열기 전에 거절한다
    if (KooRemapper::output_guard::refuse("cnrb2solid", {outPath}, KooRemapper::output_guard::configAndModel(yamlFile, modelPath), console)) return 1;
    const std::string modelOrig = modelPath;
    KooRemapper::include_closure::FlatDeck flat;
    if (flattenIncludes) {
        std::string why;
        if (!flat.make(modelPath, why)) { console.error("[cnrb2solid] flatten_includes: " + why); return 1; }
        if (flat.active()) {
            console.info("[cnrb2solid] flatten_includes: 인클루드 " + std::to_string(flat.files()) +
                         "개를 펼쳐 한 덱으로 고친다 — 산출은 홀로 선다");
            modelPath = flat.path();
            cfg.flatOf = modelOrig;
        }
    }
    KooRemapper::include_closure::FlatDeck solved;   // 번호나 자리를 `&변수` · `<식>` 으로 적은 절점 · 요소도 값으로 읽는다(2026-12-28 — 예전엔 0 으로 읽거나 잃었다 · rc 0)
    {
        std::string why;
        if (!solved.makeSolvedMesh(modelPath, why)) console.warning("[cnrb2solid] " + why);
        if (solved.active()) modelPath = solved.path();
    }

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
    if (const std::string w = KooRemapper::midorder::tet10OrderWarning(modelPath); !w.empty()) console.warning("[cnrb2solid] " + w);

    console.println("[cnrb2solid] Model  : " + modelPath);
    console.println("[cnrb2solid] Output : " + outPath);
    // 인클루드 닫힘을 읽어 그 안의 번호까지 센다(2026-10-16) — 못 본 자리만 말한다.
    const auto inclClosure = KooRemapper::include_closure::readScan(modelPath, lines);
    KooRemapper::ids::warnGaps(console, inclClosure, "그 안의 노드·요소·섹션·재질·세트 번호와 겹쳐 낼 수 있습니다");
    // ★CNRB 가 인클루드 안에만 있으면 멈춘다(2026-10-17) — 주 덱만 보면 「CNRB 없음」 으로 아무것도 안 바꾼 덱을 rc 0 으로
    //   냈다(실측). 고쳐 쓰는 op 은 주 덱만 고치므로 펼치라고 말한다.
    if (!flat.active()) {
        auto hasCnrb = [](const std::vector<std::string>& L) {
            const size_t end = KooRemapper::deckscan::firstEndLine(L);   // 첫 *END 뒤는 읽히지 않는다(죽은 CNRB 는 세지 않는다)
            for (size_t i = 0; i < end; ++i) {
                const std::string t = cs_trim(L[i]);
                if (KooRemapper::deckscan::isKeywordLine(L[i])) {   // 1열 규칙
                    std::string up = t;
                    for (auto& c : up) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
                    if (up.rfind("*CONSTRAINED_NODAL_RIGID_BODY", 0) == 0) return true;
                }
            }
            return false;
        };
        if (!hasCnrb(lines))
            for (const auto& f : inclClosure.files)
                if (hasCnrb(f.lines)) {
                    console.error("[cnrb2solid] *CONSTRAINED_NODAL_RIGID_BODY 가 인클루드 「" + f.path + "」 안에만 있다 — "
                                  "고쳐 쓰는 op 은 주 덱만 고친다. `flatten_includes: true` 를 주면 닫힘을 펼쳐 한 덱으로 고친다");
                    return 1;
                }
    }

    int maxNodeId = 0, maxElemId = 0, maxSecId = 0, maxMatId = 0, maxSetId = 0, maxPartId = 0;
    // 닫힘의 칸 폭은 주 덱이 정한다 — LONG 이면 10 칸 카드도 20 칸이다(예전엔 늘 10 으로 읽어 섹션 · 세트 최대값이 0 이었다)
    const int scanDeckFw = KooRemapper::deckFieldWidth(lines);

    // 주 덱과 인클루드 파일마다 **같은 훑기**로 센다 — 쪼갠 덱 = 쪼개지 않은 덱. 블록마다 올리기만 한다.
    auto scanMaxIds = [&](const std::vector<std::string>& lines) {
        // Scan for existing max IDs
        bool inElem = false;
        for (const auto& ln : lines) {
            std::string tr = cs_trim(ln);
            if (tr.empty()) continue;
            if (KooRemapper::deckscan::isKeywordLine(ln)) {   // 1열 규칙
                std::string up = cs_upper(tr);
                inElem = (up.rfind("*ELEMENT_SOLID", 0) == 0 || up.rfind("*ELEMENT_SHELL", 0) == 0);
                continue;
            }
            if (tr[0] == '$') continue;
            auto toks = cs_splitWS(ln);
            if (toks.empty()) continue;
            int id = cs_parseInt(toks[0]);
            if (id <= 0) continue;

            if (inElem) maxElemId = std::max(maxElemId, id);

            if (toks.size() >= 2) {
                std::string up2 = cs_upper(cs_trim(lines[&ln - &lines[0] > 0 ? 0 : 0]));
                (void)up2;
            }
        }
        // Simple pass: max node ID
        {
            bool inN = false, nodeCard = false;
            int w = scanDeckFw;
            for (const auto& ln : lines) {
                std::string tr = cs_trim(ln);
                if (tr.empty()) continue;
                if (KooRemapper::deckscan::isKeywordLine(ln)) {   // 1열 규칙
                    inN = (cs_upper(tr).rfind("*NODE", 0) == 0 && cs_upper(tr).find("SET") == std::string::npos);
                    nodeCard = cs_isNodeCard(ln);
                    w = KooRemapper::keywordFieldWidth(ln, scanDeckFw);
                    continue;
                }
                if (!inN || tr[0] == '$') continue;
                maxNodeId = std::max(maxNodeId, nodeCard ? KooRemapper::deckscan::nodeLineId(ln, w) : cs_parseInt(cs_splitWS(ln)[0]));
            }
        }
        // 네임스페이스별 최대 ID (P1-13 ①).
        //
        // ⚠ 예전에는 **모든 비키워드 줄**의 첫 10칸을 읽어 네 네임스페이스에 **동시에** 밀어 넣었다
        // (주석이 "We'll be conservative" 라고 적혀 있었다). 그러면 상관없는 번호가 전부를 밀어 올린다 —
        // 실측: `examples/cnrb2solid/bolt_simple.k` 는 SECTION 최대 1 · MAT 1 · SET 18 인데
        // `*CONSTRAINED_NODAL_RIGID_BODY` 의 첫 칸 **200**(그것은 파트 ID 다) 때문에 새 SECID·MID·SID 가
        // 전부 **201** 로 나갔다. 노드 ID 가 9,900,001 대인 덱에서는 SECID 가 그 대역으로 뛴다.
        //
        // 그래서 자리마다 **그 네임스페이스의 카드만** 본다.
        //
        // ⚠ PART 는 세지 않는다. `cnrb2solid_convert` 의 `maxPartId` 매개변수는 **쓰이지 않고**
        // (`int& /*maxPartId*/`) 새 `*PART` 는 `cnrb.pid` 를 그대로 재사용한다. 세어 두면 관찰할 수
        // 없는 코드가 되고, 돌연변이 시험이 그것을 잡아냈다 — 그래서 넣지 않는다.
        // MID 는 공용 재질 훑기로 센다 — 열 재질의 TMID · `*MAT_ADD_*` 의 첫 칸은 MID 가 아니다 · 쌓인 재질 묶음은 행 수를 아는 꼴은
        // 묶음마다, 모르는 꼴은 행마다 첫 칸 숫자(11-08 (d) — 예전 `*MAT_` 블록의 모든 행 셈은 TMID 와 재질 상수의 정수까지 MID 로 셌다)
        maxMatId = std::max(maxMatId, KooRemapper::matids::maxId(lines));
        {
            enum class Ns { None, Sec, Set };
            Ns ns = Ns::None;
            bool titleSkipped = true;
            int w = 10;
            for (const auto& ln : lines) {
                const std::string tr = cs_trim(ln);
                if (tr.empty()) { titleSkipped = true; continue; }   // 빈 줄이 제목이다(cs_parseNodeSets 와 같다)
                if (KooRemapper::deckscan::isKeywordLine(ln)) {   // 1열 규칙
                    const std::string up = cs_upper(tr);
                    if (up.rfind("*SECTION_", 0) == 0)                      ns = Ns::Sec;
                    else if (up.rfind("*SET_", 0) == 0)                      ns = Ns::Set;
                    else                                                     ns = Ns::None;
                    // `_TITLE` 은 데이터 카드 앞에 제목 줄이 한 줄 더 있다.
                    titleSkipped = (up.find("_TITLE") == std::string::npos);
                    w = KooRemapper::keywordFieldWidth(ln, scanDeckFw) >= 20 ? 20 : 10;
                    continue;
                }
                if (ns == Ns::None || tr[0] == '$') continue;
                if (!titleSkipped) { titleSkipped = true; continue; }
                const int id = cs_parseInt(cs_field10(ln, 0, w));
                if (id <= 0) continue;
                switch (ns) {
                    case Ns::Sec:  maxSecId  = std::max(maxSecId,  id); break;
                    case Ns::Set:  maxSetId  = std::max(maxSetId,  id); break;
                    default: break;
                }
            }
        }
    };
    scanMaxIds(lines);
    for (const auto& f : inclClosure.files) scanMaxIds(f.lines);
    scanMaxIds(inclClosure.solved);   // 번호를 `&변수` 로 적은 카드

    const int mainFw = KooRemapper::deckFieldWidth(lines);   // 제 `*KEYWORD` 가 없는 인클루드는 주 덱 폭을 물려받는다
    int maxContactId = KooRemapper::ids::maxOverClosure(lines, inclClosure,
        [mainFw](const std::vector<std::string>& L) { return ct_findMaxContactId(L, mainFw); });
    std::vector<KooRemapper::newnoderefs::Source> inclSrc;
    for (const auto& f : inclClosure.files) inclSrc.push_back({&f.lines, false, "인클루드 " + f.path});
    int n = cnrb2solid_convert(lines, cfg,
                                maxNodeId, maxElemId, maxSecId, maxMatId, maxSetId, maxPartId,
                                maxContactId, console, {}, inclSrc);

    if (n < 0) { console.error(cnrb2solid_lastError().empty() ? std::string("[cnrb2solid] Conversion failed") : cnrb2solid_lastError()); return 1; }
    {   // ★볼트가 자리를 읽은 절점이 주 덱과 인클루드에 둘 다 정의돼 있으면 멈춘다(2026-12-19 · 12차 RD 검토 결정 Q4 (가) — assemble 의 쓰기 앞 관문과
        //   같은 글). 예전엔 주 덱 자리로 볼트를 짓고 rc 0 이었다(LS-DYNA 는 번호가 겹친 덱을 멈춘다)
        const auto& rn = cnrb2solid_lastReadNodes();
        const auto hit = KooRemapper::include_closure::nodesInIncludes(modelPath, std::vector<int>(rn.begin(), rn.end()));
        if (hit.n > 0) {
            console.error("cnrb2solid: 절점 " + std::to_string(hit.first) + " 이 주 덱과 인클루드 「" + hit.file + "」 에 둘 다 정의돼 있다(겹친 " +
                          std::to_string(hit.n) + " 개) — 어느 자리인지 정하지 않는다(LS-DYNA 는 번호가 겹친 덱을 멈춘다) — 출력 파일을 쓰지 않았습니다");
            return 1;
        }
    }

    char buf[64]; snprintf(buf, sizeof(buf), "[cnrb2solid] Converted %d CNRB(s)", n);
    console.println(buf);

    // 원본 덱의 개행을 따른다 — 안 그러면 CRLF 덱이 조용히 LF 로 바뀌거나,
    // 원본 줄만 CRLF 로 남고 새로 넣은 줄이 LF 가 되어 **한 파일 안에서 개행이 갈린다**.
    // 8칸을 넘긴 ID 가 있으면 **파일을 쓰지 않는다.** 잘라 쓰면 다음 칸을 침범하고, 그 덱은
    // LS-DYNA 가 엉뚱한 노드를 읽는다 — 성공을 보고하며 틀린 답을 내는 것보다 멈추는 것이 낫다.
    if (!cs_idOverflow.empty()) {   // 새 번호가 정수 상한을 넘게 됐다 — 쓰지 않는다
        console.error("[cnrb2solid] " + cs_idOverflow + " — 출력 파일을 쓰지 않았습니다: " + outPath);
        return 1;
    }
    if (!cs_widthOverflow.empty()) {
        console.error("[cnrb2solid] 8칸을 넘긴 ID " + std::to_string(cs_widthOverflowCount) +
                      "건(최대 " + std::to_string(cs_widthOverflowMax) + ") — 예: " + cs_widthOverflow +
                      " — 이 자리는 8칸 고정이라 잘라 쓰면 다음 칸을 침범합니다. "
                      "출력 파일을 쓰지 않았습니다: " + outPath);
        return 1;
    }
    KooRemapper::DeckWriter out_w(outPath, KooRemapper::deck_newline::detect(modelOrig));
    std::ostream& out = out_w.stream();
    if (!out_w.ok()) { console.error("Cannot write: " + outPath); return 1; }
    for (const auto& ln : lines) out << ln << "\n";
    out_w.close();
    solved.restoreInto(outPath);
    if (const std::string w = KooRemapper::foamref::check("cnrb2solid", modelOrig, outPath); !w.empty()) console.warning(w);
    console.println("[cnrb2solid] Done   -> " + outPath);
    return 0;
}
