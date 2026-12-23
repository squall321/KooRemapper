#include "parser/DeckScan.h"   // isKeywordLine — 리더와 같은 1열 키워드 규칙(들여 쓴 `*` 줄은 데이터 · 3차 6판)
#include "parser/DeckWriter.h"
#include "parser/OutputGuard.h"   // 쓸 파일이 읽는 파일을 덮는지(2026-11-07)
#include "parser/IdAllocator.h"   // 인클루드 닫힘까지 센 최대값 · 못 본 자리 경고
#include "assembly/ModelAssembler.h"   // 섹션 · 모래시계 번호를 쌓인 묶음까지(조립기와 같은 가르기)
#include "parser/MaterialIds.h"   // 재질 번호 공용 훑기(열 재질 · 덧붙임 카드 · 쌓인 묶음 — 2026-11-08)
#include "parser/IncludeClosure.h" // FlatDeck · partFile — flatten_includes(2026-10-17)
#include "parser/KFileReader.h"   // 2차 요소가 든 파트인지(2026-12-23)
#include "ale.h"
#include "kw_util.h"
#include "cli/ConsoleOutput.h"
#include "util/MidNodeOrder.h"   // 옛 차례 10 절점 사면체 경고
#include "util/YamlComment.h"
#include "util/YamlUnknownKey.h"   // 모르는 키 경고 한 줄(D12)

#include <string>
#include <vector>
#include <map>
#include <set>
#include <fstream>
#include <sstream>
#include <algorithm>
#include <limits>
#include <cstdio>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/ale]]

using KooRemapper::ConsoleOutput;

// ── ALE helpers ──────────────────────────────────────────────────────────────

struct AlePartEntry { int pid; std::string material; };
struct AlePartInfo  { int secid; int mid; int eosid; int hgid; };

static std::vector<int> ale_parsePidList(const std::string& val) {
    std::vector<int> pids;
    std::string s = val;
    size_t lb = s.find('['); if (lb != std::string::npos) s.erase(lb, 1);
    size_t rb = s.find(']'); if (rb != std::string::npos) s.erase(rb, 1);
    std::istringstream iss(s);
    std::string tok;
    while (std::getline(iss, tok, ',')) {
        std::string t = kw_trim(tok);
        if (!t.empty()) pids.push_back(KooRemapper::yamlInt("fsi_pids", t));   // 칸마다 정수 전체(Q3 · U4 — 예전엔 못 읽는 칸을 버렸다)
    }
    return pids;
}

// 모델 덱의 10 칸 카드 폭 — LONG(20 칸) 덱이면 20(runAle 이 주 덱에서 한 번 정한다 · 인클루드도 이 폭이다 · 2026-11-22)
static int ale_cw = 10;

// 고칠 카드 한 줄 — 줄 번호와 그 블록의 칸 폭(키워드 끝 `+` 는 20 · `-` `%` 는 10)
struct AleCard { int line = -1; int w = 10; };

// 모든 *PART(· _TITLE) 카드 — 한 블록에 「제목 + 카드」 가 되풀이된다. 예전엔 블록의 첫 파트만 보고 덱 폭 하나로 읽어, 쌓인 둘째 파트가 같이 쓰는
// 섹션을 ALE 로 바꾸고(rc 0) LONG 덱의 `*PART-` 카드에 엉뚱한 칸을 썼다(2026-12-22)
static std::vector<AleCard> ale_partCards(const std::vector<std::string>& lines) {
    std::vector<AleCard> out;
    for (int i = 0; i < (int)lines.size(); ++i) {
        if (!kw_isKeyword(lines[i])) continue;
        const std::string kw = KooRemapper::deckscan::kwBare(KooRemapper::deckscan::keywordToken(lines[i]));
        if (kw != "*PART" && kw != "*PART_TITLE") continue;
        const int w = kw_cardWidth(lines[i], ale_cw);
        bool title = true;
        for (int j = i + 1; j < (int)lines.size() && !kw_isKeyword(lines[j]); ++j) {
            if (!lines[j].empty() && lines[j][0] == '$') continue;
            if (title) { title = false; continue; }
            const auto toks = kw_tok10(lines[j], w);
            int pid = 0;
            try { pid = toks.empty() ? 0 : std::stoi(toks[0]); } catch (...) {}
            if (pid <= 0) continue;   // 카드 뒤 떠돌이 줄은 카드가 아니다
            out.push_back({j, w});
            title = true;
        }
    }
    return out;
}

static std::map<int, AlePartInfo> ale_buildPartMap(
    const std::vector<std::string>& lines) {
    std::map<int, AlePartInfo> pm;
    for (const AleCard& c : ale_partCards(lines)) {
        auto toks = kw_tok10(lines[c.line], c.w);
        if (toks.size() < 3) continue;
        AlePartInfo info{};
        try {
            int pid = std::stoi(toks[0]);
            info.secid = (toks.size() > 1) ? std::stoi(toks[1]) : 0;
            info.mid   = (toks.size() > 2) ? std::stoi(toks[2]) : 0;
            info.eosid = (toks.size() > 3) ? std::stoi(toks[3]) : 0;
            info.hgid  = (toks.size() > 4) ? std::stoi(toks[4]) : 0;
            pm[pid] = info;
        } catch (...) {}
    }
    return pm;
}

static void ale_findMaxIds(const std::vector<std::string>& lines,
    int& maxMid, int& maxEosid, int& maxSecid, int& maxHgid) {
    maxMid = 0; maxEosid = 0; maxSecid = 0; maxHgid = 0;
    for (int i = 0; i < (int)lines.size(); ++i) {
        std::string up = kw_upper(kw_trim(lines[i]));
        if (!KooRemapper::deckscan::isKeywordLine(lines[i])) continue;   // 1열 규칙(3차 7판 — 들여 쓴 `*` 줄은 데이터)
        bool isEos  = (up.rfind("*EOS_", 0) == 0);
        bool isSec  = (up.rfind("*SECTION_", 0) == 0);
        bool isHg   = (up.rfind("*HOURGLASS", 0) == 0);
        if (!isEos && !isSec && !isHg) continue;
        bool hasTitle = (up.find("_TITLE") != std::string::npos);
        int j = i + 1;
        while (j < (int)lines.size() && !lines[j].empty() && lines[j][0] == '$') ++j;
        if (hasTitle && j < (int)lines.size()) {
            ++j;
            while (j < (int)lines.size() && !lines[j].empty() && lines[j][0] == '$') ++j;
        }
        if (j >= (int)lines.size()) continue;
        auto toks = kw_tok10(lines[j], kw_cardWidth(lines[i], ale_cw));
        if (toks.empty()) continue;
        try {
            int id = std::stoi(toks[0]);
            if (isEos  && id > maxEosid) maxEosid = id;
            if (isSec  && id > maxSecid) maxSecid = id;
            if (isHg   && id > maxHgid)  maxHgid  = id;
        } catch (...) {}
    }
    // MID 는 공용 재질 훑기로 센다 — 열 재질의 TMID · `*MAT_ADD_*` 의 첫 칸은 MID 가 아니고, 한 키워드 아래 쌓인 재질 묶음은 센다
    // (11-08 (d) — 예전엔 `*MAT_` 블록마다 첫 카드를 세어 TMID 로 커서를 올리고 쌓인 둘째 MID 를 다시 냈다)
    maxMid = KooRemapper::matids::maxId(lines);
}

static bool ale_isSharedSection(const std::map<int, AlePartInfo>& partMap,
    int secid, const std::set<int>& alePids) {
    for (const auto& kv : partMap) {
        if (alePids.count(kv.first) == 0 && kv.second.secid == secid)
            return true;
    }
    return false;
}

// SECID 의 *SECTION_SOLID Card 1 — 쌓인 묶음도(조립기의 섹션 묶음 가르기). 없으면 line -1
static AleCard ale_solidSection(const std::vector<std::string>& lines, int secid) {
    const auto defs = KooRemapper::ModelAssembler::sectionDefinitionLines(lines);
    const auto it = defs.find(secid);
    if (it == defs.end()) return {};
    for (size_t at : it->second) {
        int k = (int)at;
        while (k >= 0 && !kw_isKeyword(lines[k])) --k;
        if (k >= 0 && kw_upper(kw_trim(lines[k])).rfind("*SECTION_SOLID", 0) == 0) return {(int)at, kw_cardWidth(lines[k], ale_cw)};
    }
    return {};
}

// Card 1 의 ELFORM — 빈 칸은 기본값 1
static int ale_elformOf(const std::string& card, int w) {
    const auto toks = kw_tok10(card, w);
    try { return toks.size() > 1 && !toks[1].empty() ? std::stoi(toks[1]) : 1; } catch (...) { return 1; }
}

static int ale_modifySectionElform(std::vector<std::string>& lines,
    int secid, int newElform) {
    const AleCard c = ale_solidSection(lines, secid);
    if (c.line < 0) return -1;
    const int oldElform = ale_elformOf(lines[c.line], c.w);
    lines[c.line] = kw_setField(lines[c.line], c.w, c.w, std::to_string(newElform));
    return oldElform;
}

static std::string ale_duplicateSection(const std::vector<std::string>& lines,
    int oldSecid, int newSecid, int newElform) {
    const AleCard c = ale_solidSection(lines, oldSecid);
    if (c.line < 0) return "";
    std::string dataLine = kw_setField(lines[c.line], 0, c.w, std::to_string(newSecid));   // 덱에서 베낀 줄 — 그 블록의 칸 폭
    dataLine = kw_setField(dataLine, c.w, c.w, std::to_string(newElform));
    const std::string suffix = c.w == ale_cw ? "" : c.w == 20 ? "+" : "-";                 // 덱 폭과 다른 블록에서 베꼈으면 그 폭을 말한다
    return "*SECTION_SOLID" + suffix + "\n$    SECID    ELFORM       AET\n" + dataLine + "\n";
}

static bool ale_updatePartField(std::vector<std::string>& lines,
    int pid, int fieldPos, int newValue) {
    for (const AleCard& c : ale_partCards(lines)) {
        if (std::stoi(kw_tok10(lines[c.line], c.w)[0]) != pid) continue;   // 첫 칸이 양수인 줄만 온다
        lines[c.line] = kw_setField(lines[c.line], fieldPos / 10 * c.w, c.w, std::to_string(newValue));   // fieldPos 는 표준 자리
        return true;
    }
    return false;
}

static const std::vector<std::string> ALE_PRESET_NAMES = {
    "air", "nitrogen", "argon",
    "water", "electrolyte", "gasoline", "oil", "coolant",
    "resin", "tim", "silicone",
    "tnt", "c4", "vacuum"
};

static bool ale_isPreset(const std::string& mat) {
    std::string m = kw_upper(kw_trim(mat));
    for (const auto& p : ALE_PRESET_NAMES)
        if (m == kw_upper(p)) return true;
    return false;
}

static std::string ale_presetMaterial(const std::string& preset, int mid, int eosid) {
    char buf[4096]; int n = 0;
    std::string p = kw_trim(preset);
    std::transform(p.begin(), p.end(), p.begin(), [](unsigned char c){ return (char)std::tolower(c); });

    struct GasPreset { const char* name; double rho; double gamma; double e0; };
    GasPreset gases[] = {
        {"air",      1.293e-12, 1.40, 2.533e-01},
        {"nitrogen", 1.165e-12, 1.40, 2.280e-01},
        {"argon",    1.661e-12, 1.67, 1.519e-01},
    };
    for (const auto& g : gases) {
        if (p != g.name) continue;
        double c45 = g.gamma - 1.0;
        n += snprintf(buf+n, sizeof(buf)-n,
            "*MAT_NULL\n"
            "$      MID        RO        PC        MU     TEROD     CEROD        YM        PR\n"
            "%10d%10.3E  0.000000  0.000000  0.000000  0.000000  0.000000  0.000000\n",
            mid, g.rho);
        n += snprintf(buf+n, sizeof(buf)-n,
            "*EOS_LINEAR_POLYNOMIAL\n"
            "$    EOSID        C0        C1        C2        C3        C4        C5        C6\n"
            "%10d  0.000000  0.000000  0.000000  0.000000%10.6f%10.6f  0.000000\n"
            "$       E0        V0\n"
            "%10.4E  1.000000\n",
            eosid, c45, c45, g.e0);
        return std::string(buf, n);
    }

    struct LiqPreset { const char* name; double rho; double c; double s1; double gam; double mu; };
    LiqPreset liqs[] = {
        {"water",       1.00e-9,  1.484e+6, 1.979, 0.11, 0.0},
        {"electrolyte", 1.18e-9,  1.200e+6, 1.58,  0.13, 0.0},
        {"gasoline",    7.50e-10, 1.250e+6, 1.60,  0.10, 0.0},
        {"oil",         8.70e-10, 1.350e+6, 1.80,  0.10, 0.0},
        {"coolant",     1.08e-9,  1.600e+6, 1.85,  0.12, 0.0},
        {"resin",       1.15e-9,  1.700e+6, 1.70,  0.10, 1.0e-5},
        {"tim",         2.80e-9,  1.800e+6, 1.60,  0.10, 5.0e-4},
        {"silicone",    1.05e-9,  1.050e+6, 1.50,  0.10, 1.0e-4},
    };
    for (const auto& l : liqs) {
        if (p != l.name) continue;
        n += snprintf(buf+n, sizeof(buf)-n,
            "*MAT_NULL\n"
            "$      MID        RO        PC        MU     TEROD     CEROD        YM        PR\n"
            "%10d%10.3E  0.000000%10.3E  0.000000  0.000000  0.000000  0.000000\n",
            mid, l.rho, l.mu);
        n += snprintf(buf+n, sizeof(buf)-n,
            "*EOS_GRUNEISEN\n"
            "$    EOSID         C        S1        S2        S3     GAMAO         A        E0\n"
            "%10d%10.3E%10.6f  0.000000  0.000000%10.6f  0.000000  0.000000\n"
            "$       V0\n"
            "  1.000000\n",
            eosid, l.c, l.s1, l.gam);
        return std::string(buf, n);
    }

    struct HePreset { const char* name; double rho; double d; double pcj;
                      double a; double b; double r1; double r2; double omeg; double e0; };
    HePreset hes[] = {
        {"tnt", 1.630e-9, 6.930e+6, 2.100e+4,  3.712e+5, 3.231e+3, 4.15, 0.95, 0.30, 7.0e+3},
        {"c4",  1.601e-9, 8.193e+6, 2.800e+4,  6.098e+5, 1.295e+4, 4.50, 1.40, 0.25, 9.0e+3},
    };
    for (const auto& h : hes) {
        if (p != h.name) continue;
        n += snprintf(buf+n, sizeof(buf)-n,
            "*MAT_HIGH_EXPLOSIVE_BURN\n"
            "$      MID        RO         D       PCJ      BETA         K         G      SIGY\n"
            "%10d%10.3E%10.3E%10.3E  0.000000  0.000000  0.000000  0.000000\n",
            mid, h.rho, h.d, h.pcj);
        n += snprintf(buf+n, sizeof(buf)-n,
            "*EOS_JWL\n"
            "$    EOSID         A         B        R1        R2      OMEG        E0        VO\n"
            "%10d%10.3E%10.3E%10.6f%10.6f%10.6f%10.3E  1.000000\n",
            eosid, h.a, h.b, h.r1, h.r2, h.omeg, h.e0);
        return std::string(buf, n);
    }

    if (p == "vacuum") {
        n += snprintf(buf+n, sizeof(buf)-n,
            "*MAT_VACUUM\n"
            "$      MID        RO\n"
            "%10d 1.000E-18\n",
            mid);
        return std::string(buf, n);
    }

    return "";
}

// 사용자 재료 파일 — 첫 **구조 재질 묶음** 하나(공용 재질 훑기 `matids` — `_TITLE` 이면 제목 줄 다음 Card 1 의 MID 칸을 바꾼다 · 쌓인
// 다음 재질 · `*MAT_ADD_*` · 열 재질은 싣지 않는다)와 첫 `*EOS_` 블록. 2026-11-22(3차 3판 L-12) 전엔 첫 `*MAT_` 블록을 통째로 베껴
// `*MAT_ADD_EROSION` 이 앞이면 그것을 재질로 싣고, `_TITLE` 재질은 제목 줄에 MID 를 써 Card 1 의 옛 MID 가 남고, 쌓인 둘째 재질까지 실었다.
// others 에 파일의 다른 구조 재질 수를 돌려준다(부르는 쪽이 알린다)
static std::string ale_customMaterial(const std::string& path, int mid, int eosid, int& others) {
    others = 0;
    std::ifstream fin(path);
    if (!fin.is_open()) return "";
    KooRemapper::yamlSkipBOM(fin);   // 맨 앞 BOM 은 건너뛴다 — 첫 `*MAT_` 줄을 키워드로 못 알아봐 블록이 통째로 빠졌다
    std::vector<std::string> blines;
    std::string ln;
    while (std::getline(fin, ln)) {
        if (!ln.empty() && ln.back() == '\r') ln.pop_back();
        blines.push_back(ln);
    }
    std::string result;
    {
        const auto sc = KooRemapper::matids::scan(blines);
        int first = 0;
        size_t total = 0;
        for (const auto& b : sc.blocks)
            for (const auto& st : b.sets) {
                if (first == 0) first = st.mid;
                ++total;
            }
        if (first == 0) return "";
        result = KooRemapper::matids::copyDefinition(blines, first, mid);
        others = static_cast<int>(total) - 1;
    }
    // ★`*EOS_…_TITLE` 이면 첫 데이터 줄(주석 뺀)은 제목이다 — 그대로 두고 Card 1 의 EOSID 칸을 바꾼다(2026-11-23 · 3차 7판 L-26 · 재질 `_TITLE`
    //   처리와 같다). 예전엔 제목 줄에 새 EOSID 를 쓰고 Card 1 의 옛 번호를 그대로 두어 PART 가 없는 EOS 를 가리킬 수 있었다(rc 0)
    bool inEos = false, foundEos = false, eosIdDone = false, eosTitlePending = false;
    for (int i = 0; i < (int)blines.size(); ++i) {
        std::string up = kw_upper(kw_trim(blines[i]));
        const bool isKw = KooRemapper::deckscan::isKeywordLine(blines[i]);   // 1열 규칙(리더와 같다 — 들여 쓴 `*` 줄은 데이터 · 3차 6판)
        if (isKw) {
            inEos = (up.rfind("*EOS_", 0) == 0) && !foundEos;
            if (inEos) {
                foundEos = true; eosIdDone = false;
                eosTitlePending = up.size() >= 6 && up.compare(up.size() - 6, 6, "_TITLE") == 0;
            }
        }
        if (!inEos) continue;
        std::string line = blines[i];
        if (isKw || (!line.empty() && line[0] == '$')) {
            result += line + "\n";
            continue;
        }
        if (eosTitlePending) {   // 제목 줄(빈 줄이어도) — 그대로
            eosTitlePending = false;
            result += line + "\n";
            continue;
        }
        if (line.empty()) {
            result += line + "\n";
            continue;
        }
        if (!eosIdDone) {
            line = kw_setField(line, 0, 10, std::to_string(eosid));
            eosIdDone = true;
        }
        result += line + "\n";
    }
    return result;
}

static std::string ale_generateHourglass(int hgid) {
    char buf[512]; int n = 0;
    n += snprintf(buf+n, sizeof(buf)-n,
        "*HOURGLASS\n"
        "$     HGID       IHQ        QM       IBQ        Q1        Q2    QB/VDC        QW\n"
        "%10d         3 1.000E-06         0  1.500000 6.000E-02  0.100000  0.100000\n",
        hgid);
    return std::string(buf, n);
}

static std::string ale_generateControlALE(int dct, int nadv, int meth) {
    char buf[512]; int n = 0;
    n += snprintf(buf+n, sizeof(buf)-n,
        "*CONTROL_ALE\n"
        "$      DCT      NADV      METH      AFAC      BFAC      CFAC      DFAC      EFAC\n"
        "%10d%10d%10d  0.000000  0.000000  0.000000  0.000000  0.000000\n",
        dct, nadv, meth);
    return std::string(buf, n);
}

static std::string ale_generateAMMG(const std::vector<int>& pids) {
    std::string s = "*ALE_MULTI-MATERIAL_GROUP\n";
    s += "$      SID    IDTYPE\n";
    for (int pid : pids) {
        char buf[64];
        snprintf(buf, sizeof(buf), "%10d         1\n", pid);
        s += buf;
    }
    return s;
}

static std::string ale_generateRefSystem() {
    return
        "*ALE_REFERENCE_SYSTEM_GROUP\n"
        "$    SIDSID    SIDTYP    PRTYPE     BCTRAN     BCEXP     BCROT\n"
        "         0         0         4         0         0         0\n";
}

static std::string ale_generateCLIS(const std::vector<int>& fsiPids,
    const std::vector<int>& alePids, int ctype, int direc, int nquad, double pfac) {
    std::string s;
    for (int fpid : fsiPids) {
        for (int apid : alePids) {
            char buf[1024]; int n = 0;
            n += snprintf(buf+n, sizeof(buf)-n,
                "*CONSTRAINED_LAGRANGE_IN_SOLID\n"
                "$  LSTRSID    ALESID  LSTRSTYP   ALESTYP     NQUAD     CTYPE     DIREC     MCOUP\n"
                "%10d%10d         1         1%10d%10d%10d         0\n",
                fpid, apid, nquad, ctype, direc);
            n += snprintf(buf+n, sizeof(buf)-n,
                "$    START       END      PFAC      FRIC    FRCMIN      NORM   NORMTYP      DAMP\n"
                "       0.0       0.0%s       0.0       0.0         0         0       0.0\n",
                kw_realKeep(pfac, "%10.6f").c_str());   // 예전엔 pfac 가 여덟째 칸(DAMP)에 들어갔다(2026-12-23)
            n += snprintf(buf+n, sizeof(buf)-n,
                "$        K      HMIN      HMAX     ILEAK     PLEAK   LCIDPOR     NVENT    IBLOCK\n"
                "       0.0       0.0       0.0         0       0.0         0         0         0\n");
            s += std::string(buf, n);
        }
    }
    return s;
}

static std::string ale_generateDetonation(int pid, double x, double y, double z, double lt) {
    char buf[256]; int n = 0;
    n += snprintf(buf+n, sizeof(buf)-n,
        "*INITIAL_DETONATION\n"
        "$      PID         X         Y         Z        LT\n"
        "%10d%s%s%s%s\n",
        pid, kw_realKeep(x, "%10.4f").c_str(), kw_realKeep(y, "%10.4f").c_str(), kw_realKeep(z, "%10.4f").c_str(), kw_realKeep(lt, "%10.4f").c_str());
    return std::string(buf, n);
}

// ── runAle ───────────────────────────────────────────────────────────────────

int runAle(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("ale", tabLine));
            return 1;
        }
    }
    std::string modelFile, outputFile;
    bool flattenIncludes = false;   // `flatten_includes: true` — 인클루드 닫힘을 펼쳐 한 덱으로(2026-10-17)
    std::vector<AlePartEntry> aleEntries;
    std::vector<int> fsiPids;
    int    elform  = 11;
    int    dct     = 1, nadv = 1, meth = 2;
    int    ctype   = 2, direc = 1, nquad = 2;
    double pfac    = 0.1;
    bool   hasDet  = false;
    int    detPid  = 0;
    double detX = 0, detY = 0, detZ = 0, detLt = 0;

    std::string configDir;
    {
        std::string yf = yamlFile;
        size_t sep = yf.find_last_of("/\\");
        configDir = (sep != std::string::npos) ? yf.substr(0, sep) : "";
    }

    {
        KooRemapper::YamlIn yin(yamlFile);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
        if (!yin.is_open()) { console.error(yin.error().empty() ? std::string("Cannot open YAML: " + yamlFile) : yin.error()); return 1; }
        KooRemapper::yamlSkipBOM(yin);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다
        std::string line;
        bool inAleParts = false;
        bool inDetonation = false;
        bool inFsiPids = false;
        bool fsiPendingItem = false;  // '-' 만 있는 항목 — 값은 다음 줄에 온다
        AlePartEntry curEntry{0, ""};
        int aleIndent = 0;
        // D12(2026-12-03) — 맨 위 키 · ale_parts[] 항목 · detonation 아래(분기가 읽는 그대로). 모르는 키는 경고 한 줄 · rc 그대로
        KooRemapper::YamlKeyGuard topG("ale", {"model", "output", "flatten_includes", "fsi_pids", "elform", "dct", "nadv", "meth",
                                               "ctype", "direc", "nquad", "pfac", "ale_parts", "detonation"});
        KooRemapper::YamlKeyGuard partG("ale", {"pid", "material"});
        KooRemapper::YamlKeyGuard detG("ale", {"pid", "x", "y", "z", "lt"});
        while (std::getline(yin, line)) {
            std::string raw = line;
            int indent = 0;
            for (char c : raw) { if (c == ' ') ++indent; else break; }
            std::string t = kw_trim(raw);
            if (t.empty() || t[0] == '#') continue;

            // 예전엔 블록 스타일 'fsi_pids:' 아래 '- 1' 줄이 콜론이 없다고 버려져 FSI 커플링이 조용히 빠졌다
            if (inFsiPids) {
                if (t[0] == '-') {
                    std::string pv = kw_trim(KooRemapper::yamlStripComment(t.substr(1)));
                    // '-' 만 있는 줄은 값이 다음 줄에 온다 — 예전엔 그 다음 줄도 콜론이 없다고 버려져
                    // fsi_pids 가 통째로 비었고 FSI 커플링이 조용히 빠졌다
                    if (pv.empty()) { fsiPendingItem = true; continue; }
                    fsiPids.push_back(KooRemapper::yamlInt("fsi_pids", pv));   // 칸마다 정수 전체(Q3 · U4)
                    fsiPendingItem = false;
                    continue;
                }
                // 주석을 떼고 나서 콜론을 본다 — '3   # pid: 3' 처럼 주석에 콜론이 있으면 값 줄이 아닌 줄로 봤다
                std::string tNoComment = kw_trim(KooRemapper::yamlStripComment(t));
                if (fsiPendingItem && tNoComment.find(':') == std::string::npos) {
                    std::string pv = tNoComment;
                    fsiPids.push_back(KooRemapper::yamlInt("fsi_pids", pv));
                    fsiPendingItem = false;
                    continue;
                }
                inFsiPids = false;
                fsiPendingItem = false;
            }

            // 'ale_parts:' 아래 '-' 만 있는 줄(키는 다음 줄부터 들여쓰기)은 콜론이 없다고 버려져,
            // 뒤따르는 pid/material 이 앞 항목에 덮어써졌다 — 항목 두 개가 하나로 합쳐진 모델이 조용히 나왔다
            if (inAleParts && t[0] == '-' &&
                kw_trim(KooRemapper::yamlStripComment(t.substr(1))).empty()) {
                if (curEntry.pid > 0) aleEntries.push_back(curEntry);
                curEntry = {0, ""};
                continue;
            }

            size_t colon = t.find(':');
            if (colon == std::string::npos) continue;
            std::string key = kw_trim(t.substr(0, colon));
            // 예전엔 값의 첫 '#' 에서 잘라 '"air # x"' 같은 따옴표 안 주석 기호까지 잘렸고 따옴표도 남았다
            std::string val = kw_trim(KooRemapper::yamlStripComment(t.substr(colon+1)));
            // 값을 감싼 따옴표를 푼다 — 공통 규칙(util/YamlComment.h · 큰따옴표 안 이스케이프 \uXXXX 도 · 2026-12-03 전엔 바깥 따옴표만 벗겼다)
            val = KooRemapper::yamlDecodeQuotedScalar(val);

            if (key == "ale_parts" && indent < 4) {
                inAleParts = true;
                inDetonation = false;
                aleIndent = indent;
                continue;
            }
            if (key == "detonation" && indent < 4) {
                inDetonation = true;
                inAleParts = false;
                hasDet = true;
                continue;
            }

            if (inAleParts) {
                // 예전엔 줄 어디에 있든(주석 본문 포함) '- pid' 를 새 항목으로 봤고, '- material' 로 시작한 항목은 놓쳤다
                bool dashItem = (t[0] == '-');
                std::string ikey = dashItem ? kw_trim(key.substr(1)) : key;
                if (indent <= aleIndent && !dashItem && key != "pid" && key != "material") {
                    inAleParts = false;
                    if (curEntry.pid > 0) aleEntries.push_back(curEntry);
                    curEntry = {0, ""};
                } else {
                    if (dashItem) {
                        if (curEntry.pid > 0) aleEntries.push_back(curEntry);
                        curEntry = {0, ""};
                    }
                    if (ikey == "pid") {
                        curEntry.pid = KooRemapper::yamlInt("pid", val);   // 값 전체가 정수(Q3 · U4 — 예전엔 못 읽으면 그 항목을 말없이 버렸다)
                        if (curEntry.pid <= 0) throw std::runtime_error("ale_parts 의 pid " + val + " 은 파트 번호가 아니다(1 이상)");   // 예전엔 그 항목을 버렸다
                    } else if (ikey == "material") {
                        curEntry.material = val;
                    } else if (auto m = partG.check(ikey, "ale_parts[] 항목"); !m.empty()) console.warning(m);   // D12
                    continue;
                }
            }

            if (inDetonation) {
                if (indent < 2 && key != "pid" && key != "x" && key != "y" && key != "z" && key != "lt") {
                    inDetonation = false;
                } else {
                    if (key == "pid") detPid = KooRemapper::yamlInt("pid", val);
                    else if (key == "x") detX = KooRemapper::yamlReal("x", val);
                    else if (key == "y") detY = KooRemapper::yamlReal("y", val);
                    else if (key == "z") detZ = KooRemapper::yamlReal("z", val);
                    else if (key == "lt") detLt = KooRemapper::yamlReal("lt", val);
                    continue;
                }
            }

            if (key == "model")    modelFile  = val;
            else if (key == "output")   outputFile = val;
            else if (key == "flatten_includes") { bool ok = true; flattenIncludes = KooRemapper::yamlBoolValue(val, ok); if (!ok) console.warning("flatten_includes 값 「" + val + "」 을 참·거짓으로 읽지 못했다 — true 로 주라(지금은 펼치지 않는다)"); }
            else if (key == "fsi_pids") { if (val.empty()) inFsiPids = true; else fsiPids = ale_parsePidList(val); }
            // 수 칸은 값 전체가 수일 때만(사용자 결정 Q3 · U4 — 못 읽으면 「<키> 를 수로 읽지 못했다」 rc 1 · 예전엔 try { std::stoi } catch(...) {} 가
            //   앞머리 수만 읽거나 못 읽은 값을 기본값으로 떨어뜨렸다)
            else if (key == "elform")   elform = KooRemapper::yamlInt("elform", val);
            else if (key == "dct")      dct = KooRemapper::yamlInt("dct", val);
            else if (key == "nadv")     nadv = KooRemapper::yamlInt("nadv", val);
            else if (key == "meth")     meth = KooRemapper::yamlInt("meth", val);
            else if (key == "ctype")    ctype = KooRemapper::yamlInt("ctype", val);
            else if (key == "direc")    direc = KooRemapper::yamlInt("direc", val);
            else if (key == "nquad")    nquad = KooRemapper::yamlInt("nquad", val);
            else if (key == "pfac")     pfac = KooRemapper::yamlReal("pfac", val);
            else if (auto m = topG.check(key); !m.empty()) console.warning(m);   // D12
        }
        if (curEntry.pid > 0) aleEntries.push_back(curEntry);
    }

    if (modelFile.empty())  { console.error("YAML missing 'model' field"); return 1; }
    if (outputFile.empty()) { console.error("YAML missing 'output' field"); return 1; }
    if (aleEntries.empty()) { console.error("YAML missing 'ale_parts' entries"); return 1; }

    auto resolvePath = [&](const std::string& p) -> std::string {
        return KooRemapper::yamlResolvePath(configDir, p);   // YAML 폴더 기준(절대 경로는 그대로)
    };
    std::string modelPath = resolvePath(modelFile);
    std::string outPath   = resolvePath(outputFile);
    const std::string modelOrig = modelPath;   // 개행은 원본을 따른다
    // ★쓰기 관문(2026-11-07 · output_guard) — 쓸 파일이 설정 · 모델 · 그 인클루드 · 번들 재질 파일과 같은 파일이면 열기 전에 거절한다
    {
        auto reads = KooRemapper::output_guard::configAndModel(yamlFile, modelPath);
        for (const auto& e : aleEntries)
            if (!ale_isPreset(e.material)) reads.push_back({resolvePath(e.material), "재질 번들"});
        if (KooRemapper::output_guard::refuse("ale", {outPath}, reads, console)) return 1;
    }

    // ★`flatten_includes`(2026-10-17) — 인클루드 닫힘을 펼친 덱(주 덱 옆 임시 파일)을 읽고 고친다 · 산출은 홀로 선다.
    KooRemapper::include_closure::FlatDeck flat;
    if (flattenIncludes) {
        std::string why;
        if (!flat.make(modelPath, why)) { console.error("[ale] flatten_includes: " + why); return 1; }
        if (flat.active()) {
            console.println("[ale] flatten_includes: 인클루드 " + std::to_string(flat.files()) +
                            "개를 펼쳐 한 덱으로 고친다 — 산출은 홀로 선다");
            modelPath = flat.path();
        }
    }

    std::vector<std::string> lines;
    {
        std::ifstream fin(modelPath);
        if (!fin.is_open()) { console.error("Cannot open model: " + modelPath); return 1; }
        KooRemapper::yamlSkipBOM(fin);   // 맨 앞 BOM 은 건너뛴다(주 덱 리더와 같다) — 산출에 싣지 않는다
        std::string ln;
        while (std::getline(fin, ln)) {
            if (!ln.empty() && ln.back() == '\r') ln.pop_back();
            lines.push_back(ln);
        }
    }
    if (const std::string w = KooRemapper::midorder::tet10OrderWarning(modelPath); !w.empty()) console.warning("[ale] " + w);

    ale_cw = KooRemapper::deckFieldWidth(lines) >= 20 ? 20 : 10;   // 모델 덱의 10 칸 카드 폭(LONG 이면 20)
    auto partMap = ale_buildPartMap(lines);

    std::vector<int> alePids;
    std::set<int> alePidSet;
    for (const auto& e : aleEntries) {
        alePids.push_back(e.pid);
        alePidSet.insert(e.pid);
    }

    {
        std::string pidStr;
        for (const auto& e : aleEntries) {
            if (!pidStr.empty()) pidStr += ", ";
            pidStr += std::to_string(e.pid) + " (" + e.material + ")";
        }
        console.println("[ale] Model    : " + modelFile);
        console.println("[ale] Output   : " + outputFile);
        console.println("[ale] ALE PIDs : " + pidStr);
        if (!fsiPids.empty()) {
            std::string fs;
            for (int p : fsiPids) { if (!fs.empty()) fs += ", "; fs += std::to_string(p); }
            console.println("[ale] FSI PIDs : " + fs);
        }
        console.println("[ale] Unit sys : t/mm/s (preset values in MPa)");
    }

    {   // ★없는 파트 번호면 멈춘다(2026-12-22 · 사용자 결정 「모두 멈춘다」 — 예전엔 ale_parts 는 「Skipping」 뒤 rc 0, fsi_pids · detonation 의 pid 는 말없이 카드에 실렸다)
        std::vector<int> named = fsiPids;
        if (detPid > 0) named.push_back(detPid);   // 0 = 모든 고폭 파트 · 음수 = 파트 세트(*INITIAL_DETONATION)
        const std::string why = KooRemapper::ModelAssembler::missingPartsWhy("ale", named, modelPath, nullptr, true);
        if (!why.empty()) { console.error("[ale] " + why); return 1; }
        // 그 PID 가 인클루드 안에 있으면 까닭과 길을 말한다(고쳐 쓰는 op 은 주 덱만 고친다)
        const auto preClo = KooRemapper::include_closure::read(modelPath, lines);
        for (const auto& e : aleEntries) {
            if (partMap.count(e.pid)) continue;
            const std::string inc = KooRemapper::include_closure::partFile(preClo, e.pid);
            if (!inc.empty()) {
                console.error("[ale] PID " + std::to_string(e.pid) + " 의 *PART 가 인클루드 「" + inc +
                              "」 안에 있다 — 고쳐 쓰는 op 은 주 덱만 고친다. `flatten_includes: true` 를 주면 닫힘을 "
                              "펼쳐 한 덱으로 고친다");
                return 1;
            }
            const std::string none = KooRemapper::ModelAssembler::missingPartsWhy("ale", alePids, modelPath, nullptr);
            console.error("[ale] " + (!none.empty() ? none : "PID " + std::to_string(e.pid) + " 의 *PART · *PART_TITLE 카드가 주 덱에 없다(옵션 꼴 *PART_… 이거나 요소만 있다)"
                                                             " — 섹션을 바꿀 카드가 없어 멈춘다. 출력 파일을 쓰지 않았습니다"));
            return 1;
        }
    }
    {   // ★겹친 파트 번호면 멈춘다 — 예전엔 fsi_pids 의 ALE 파트를 `[ERROR]` 한 줄로 빼고 커플링 없이 rc 0, ale_parts 에 두 번 적은 파트는 쓰지 않는
        // 재질과 겹친 다물질 그룹을 남긴 채 뒤 것으로 rc 0 이었다. 두 번 적은 fsi_pids 는 뜻이 하나라 한 번만 쓴다
        std::string both, twice, again;
        auto add = [](std::string& s, int p) { s += (s.empty() ? "" : " · ") + std::to_string(p); };
        std::map<int, int> nAle;
        for (int p : alePids) if (++nAle[p] == 2) add(twice, p);
        std::vector<int> once;
        std::set<int> seen;
        for (int p : fsiPids) {
            if (!seen.insert(p).second) { add(again, p); continue; }
            once.push_back(p);
            if (alePidSet.count(p)) add(both, p);
        }
        if (!twice.empty()) { console.error("[ale] ale_parts 에 PID " + twice + " 이 두 번 있다 — 파트 하나에 재질 하나다. 출력 파일을 쓰지 않았습니다"); return 1; }
        if (!both.empty()) {
            console.error("[ale] PID " + both + " 이 ale_parts 와 fsi_pids 에 함께 있다 — 파트를 제 몸과 커플링하지 못한다. 한쪽에서 빼십시오. 출력 파일을 쓰지 않았습니다");
            return 1;
        }
        if (!again.empty()) console.warning("[ale] fsi_pids 에 PID " + again + " 이 두 번 있다 — 커플링 카드는 한 번만 쓴다");
        fsiPids = once;
    }
    {   // ★ELFORM 을 바꿀 *SECTION_SOLID 가 없으면 멈춘다(2026-12-23) — 예전엔 `[WARNING]` 한 줄 뒤 rc 0 으로, 유체 재질과 ALE 그룹만 받고 정식은 그대로인 파트를 냈다
        std::string bad;
        bool inInclude = false;
        const auto secClo = KooRemapper::include_closure::read(modelPath, lines);
        for (const auto& e : aleEntries) {
            const int secid = partMap[e.pid].secid;
            if (ale_solidSection(lines, secid).line >= 0) continue;
            std::string where = "주 덱에 없다";
            for (const auto& f : secClo.files)
                if (ale_solidSection(f.lines, secid).line >= 0) { where = "인클루드 「" + f.path + "」 안에 있다"; inInclude = true; break; }
            bad += (bad.empty() ? "" : " · ") + ("PID " + std::to_string(e.pid)) + "(SECID " + std::to_string(secid) + " — " + where + ")";
        }
        if (!bad.empty()) {
            console.error("[ale] ELFORM 을 바꿀 *SECTION_SOLID 를 찾지 못한 파트 — " + bad + ". ALE 는 솔리드 섹션에만 걸린다 — " +
                          (inInclude ? "인클루드 안의 섹션은 `flatten_includes: true` 로 펼쳐 고친다" : "셸 · 두께 셸 파트는 ale_parts 에서 빼고, 솔리드 파트면 *SECTION_SOLID 를 더하십시오") +
                          ". 출력 파일을 쓰지 않았습니다");
            return 1;
        }
    }
    {   // ★2차 솔리드의 파트면 멈춘다(2026-12-23) — ELFORM 만 바꾸고 카드는 고치지 않아, 예전엔 8 절점 요소식 아래 20 · 10 절점 카드가 남은 덱을 rc 0 으로 냈다
        std::map<std::pair<int, std::string>, std::pair<size_t, int>> second;   // (PID, 어떤 요소인가) → 수 · 첫 EID
        bool option = false;
        const KooRemapper::Mesh mesh = KooRemapper::KFileReader().readFileWithIncludes(modelPath);
        for (const auto& [eid, e] : mesh.getElements()) {
            if (!alePidSet.count(e.partId)) continue;
            const auto* all = mesh.allNodesOf(eid);
            const auto* v = mesh.variantOf(eid);
            const std::string kw = v ? mesh.variantKeywords[static_cast<size_t>(v->kw)] : std::string();
            const bool grows = v && KooRemapper::parseElementKeyword(kw).conversion;   // LS-DYNA 가 읽으며 2차로 올리는 카드
            if (!all && !grows) continue;
            option = option || grows;
            auto& [n, first] = second[{e.partId, grows ? kw : std::to_string(all->size()) + " 절점"}];
            if (n++ == 0 || eid < first) first = eid;
        }
        std::string bad;
        for (const auto& [k, v] : second)
            bad += (bad.empty() ? "PID " : " · PID ") + std::to_string(k.first) + "(" + k.second + " " + std::to_string(v.first) + " 개 · 첫 EID " + std::to_string(v.second) + ")";
        if (!bad.empty()) {
            console.error("[ale] ALE 요소식(ELFORM " + std::to_string(elform) + ")은 1차 솔리드의 것인데 ale_parts 의 파트에 2차 요소가 있다 — " + bad +
                          ". 요소식만 바꾸면 2차 카드가 남아 덱이 깨진다 — 먼저 elform 으로 1차로 내린 덱(육면체 target_elform: 1 · 사면체 target_elform: 10)에 ale 을 돌리십시오" +
                          (option ? ". 변환 옵션(_H8TOH20 · _TET4TOTET10 …)은 그 키워드에서 옵션을 떼십시오" : "") + ". 출력 파일을 쓰지 않았습니다");
            return 1;
        }
    }

    int maxMid = 0, maxEosid = 0, maxSecid = 0, maxHgid = 0;
    // 인클루드 닫힘을 읽어 그 안의 번호까지 센다(2026-10-16) — 못 본 자리만 말한다. 주 덱과 인클루드
    // 파일마다 **같은 훑기**로 센다(`ale_findMaxIds` 는 값을 덮어쓰므로 파일마다 받아 올린다).
    const auto inclClosure = KooRemapper::include_closure::read(modelPath, lines);
    KooRemapper::ids::warnGaps(console, inclClosure, "그 안의 재질·EOS·섹션·이력변수 번호와 겹칠 수 있습니다");
    auto raiseFrom = [&](const std::vector<std::string>& L) {
        int m = 0, e = 0, s = 0, h = 0;
        ale_findMaxIds(L, m, e, s, h);
        maxMid = std::max(maxMid, m);
        maxEosid = std::max(maxEosid, e);
        // SECID · HGID 는 쌓인 묶음까지(조립기와 같은 가르기 — 3차 3판 L-10 · 첫 카드만 세면 쌓인 이웃의 번호를 다시 냈다)
        maxSecid = std::max({maxSecid, s, KooRemapper::ModelAssembler::sectionIdTop(L)});
        maxHgid = std::max({maxHgid, h, KooRemapper::ModelAssembler::hourglassIdTop(L)});
    };
    raiseFrom(lines);
    for (const auto& f : inclClosure.files) raiseFrom(f.lines);
    // 새 번호는 ALE 파트마다 많아야 하나씩(+ 이력변수 하나)이다 — 최대값에 그 수를 더해 정수 상한을 넘으면 쓰지 않는다
    // (2026-11-22 · 예전엔 `최대값 + 1` 이 넘쳐 음수 MID 의 `*MAT_NULL` 과 그 MID 를 가리키는 `*PART` 를 rc 0 으로 냈다)
    {
        const long long n = (long long)aleEntries.size();
        const std::pair<const char*, long long> need[] = {{"재질 번호", (long long)maxMid + n}, {"EOS 번호", (long long)maxEosid + n},
                                                          {"섹션 번호", (long long)maxSecid + n}, {"이력변수 번호", (long long)maxHgid + 1}};
        for (const auto& [what, last] : need) {
            if (last <= std::numeric_limits<int>::max()) continue;
            console.error("[ale] " + KooRemapper::ids::limitWhy(what, last) + " — 출력 파일을 쓰지 않았습니다");
            return 1;
        }
    }
    int nextMid = maxMid + 1;
    int nextEosid = maxEosid + 1;
    int nextSecid = maxSecid + 1;
    int nextHgid  = maxHgid + 1;
    int aleHgid = nextHgid++;

    std::string insertCards;
    std::string copiedCards;   // 덱에서 베낀 카드(섹션 사본) — 이미 덱 폭이라 넓히지 않는다
    bool hasHe = false;

    for (const auto& entry : aleEntries) {
        if (partMap.find(entry.pid) == partMap.end()) continue;
        const auto& info = partMap[entry.pid];

        if (ale_isSharedSection(partMap, info.secid, alePidSet)) {
            int newSecid = nextSecid++;
            std::string secCard = ale_duplicateSection(lines, info.secid, newSecid, elform);
            copiedCards += secCard;
            ale_updatePartField(lines, entry.pid, 10, newSecid);
            console.println("[ale] NewSec   : SECID=" + std::to_string(newSecid) +
                " (copied from " + std::to_string(info.secid) +
                ", shared) ELFORM -> " + std::to_string(elform));
        } else {
            int oldElform = ale_modifySectionElform(lines, info.secid, elform);
            if (oldElform == elform) {
                console.println("[INFO]  PID=" + std::to_string(entry.pid) +
                    " SECID=" + std::to_string(info.secid) + " already ELFORM=" + std::to_string(elform));
            } else {
                console.println("[ale] Modified : *SECTION_SOLID SECID=" + std::to_string(info.secid) +
                    " ELFORM=" + std::to_string(oldElform) + " -> " + std::to_string(elform) +
                    "  (PID=" + std::to_string(entry.pid) + ")");
            }
        }

        int newMid = nextMid++;
        int newEosid = (entry.material != "vacuum") ? nextEosid++ : 0;

        std::string matCards;
        if (ale_isPreset(entry.material)) {
            matCards = ale_presetMaterial(entry.material, newMid, newEosid);
        } else {
            std::string bundlePath = resolvePath(entry.material);
            int others = 0;
            matCards = ale_customMaterial(bundlePath, newMid, newEosid, others);
            if (matCards.empty()) {
                // 예전엔 오류만 찍고 넘어가 재료 없는 ALE 파트가 담긴 출력을 rc 0 으로 썼다
                console.error("[ale] Cannot load bundle: " + entry.material + " — 구조 재질(*MAT_ — 덧붙임 · 열 재질 말고)이 없거나 열 수 없다");
                return 1;
            }
            if (others > 0)
                console.warning("[ale] " + entry.material + " 의 첫 구조 재질만 싣는다 — 다른 재질 " + std::to_string(others) + " 개는 쓰지 않았다");
        }
        insertCards += matCards;

        ale_updatePartField(lines, entry.pid, 20, newMid);
        ale_updatePartField(lines, entry.pid, 30, newEosid);
        ale_updatePartField(lines, entry.pid, 40, aleHgid);

        std::string matName, eosName;
        std::string matLower = kw_trim(entry.material);
        std::transform(matLower.begin(), matLower.end(), matLower.begin(), [](unsigned char c){ return (char)std::tolower(c); });
        if (matLower == "tnt" || matLower == "c4") {
            matName = "*MAT_HIGH_EXPLOSIVE_BURN"; eosName = "*EOS_JWL"; hasHe = true;
        } else if (matLower == "vacuum") {
            matName = "*MAT_VACUUM"; eosName = "(none)";
        } else if (matLower == "air" || matLower == "nitrogen" || matLower == "argon") {
            matName = "*MAT_NULL"; eosName = "*EOS_LINEAR_POLYNOMIAL";
        } else if (ale_isPreset(entry.material)) {
            matName = "*MAT_NULL"; eosName = "*EOS_GRUNEISEN";
        } else {
            matName = "custom"; eosName = "custom";
        }
        console.println("[ale] Material : PID=" + std::to_string(entry.pid) +
            " -> " + matName + " (MID=" + std::to_string(newMid) + ") + " +
            eosName + " (EOSID=" + std::to_string(newEosid) + ")");
    }

    insertCards += ale_generateHourglass(aleHgid);
    console.println("[ale] Hourglass: HGID=" + std::to_string(aleHgid) + " (IHQ=3, Flanagan-Belytschko)");

    {
        size_t before = lines.size();
        lines = kw_removeKeyword(lines, "*CONTROL_ALE");
        if (lines.size() < before) console.warning("[ale] Existing *CONTROL_ALE replaced.");
    }
    insertCards += ale_generateControlALE(dct, nadv, meth);
    console.println("[ale] Inserted : *CONTROL_ALE (DCT=" + std::to_string(dct) +
        ", NADV=" + std::to_string(nadv) + ", METH=" + std::to_string(meth) + ")");

    {
        size_t before = lines.size();
        lines = kw_removeKeyword(lines, "*ALE_MULTI-MATERIAL_GROUP");
        if (lines.size() < before) console.warning("[ale] Existing *ALE_MULTI-MATERIAL_GROUP replaced.");
    }
    insertCards += ale_generateAMMG(alePids);
    console.println("[ale] Inserted : *ALE_MULTI-MATERIAL_GROUP (" +
        std::to_string(alePids.size()) + " groups)");

    {
        size_t before = lines.size();
        lines = kw_removeKeyword(lines, "*ALE_REFERENCE_SYSTEM_GROUP");
        if (lines.size() < before) console.warning("[ale] Existing *ALE_REFERENCE_SYSTEM_GROUP replaced.");
    }
    insertCards += ale_generateRefSystem();
    console.println("[ale] Inserted : *ALE_REFERENCE_SYSTEM_GROUP (PRTYPE=4)");

    if (!fsiPids.empty()) {
        // 덱에 있던 커플링을 갈아 넣는다 — 두 번 돌려도 겹치지 않게. 지우는 것을 말한다(2026-12-23 — 예전엔 말없이 지웠다)
        size_t gone = 0;
        std::string pairs;
        for (size_t i = 0; i < lines.size(); ++i) {
            const std::string up = kw_upper(kw_trim(lines[i]));
            if (!kw_isKeyword(lines[i]) || up.rfind("*CONSTRAINED_LAGRANGE_IN_SOLID", 0) != 0) continue;
            size_t j = i + 1;
            for (int skip = up.find("_TITLE") != std::string::npos ? 1 : 0; j < lines.size(); ++j)
                if ((lines[j].empty() || lines[j][0] != '$') && skip-- == 0) break;
            if (j < lines.size() && !kw_isKeyword(lines[j]) && gone < 5) {
                const auto t = kw_tok10(lines[j], kw_cardWidth(lines[i], ale_cw));
                if (t.size() > 1) pairs += (pairs.empty() ? "" : " · ") + t[0] + " ↔ " + t[1];
            }
            ++gone;
        }
        lines = kw_removeKeyword(lines, "*CONSTRAINED_LAGRANGE_IN_SOLID");
        if (gone > 0)
            console.warning("[ale] fsi_pids 를 주어 덱에 있던 *CONSTRAINED_LAGRANGE_IN_SOLID " + std::to_string(gone) + " 개" +
                            (pairs.empty() ? "" : "(구조 ↔ 유체 번호 " + pairs + (gone > 5 ? " …" : "") + ")") +
                            "를 지웠다 — 이 단계가 지은 커플링만 남는다. 그 커플링도 쓰려면 그 파트를 fsi_pids · ale_parts 에 함께 적으십시오");
        insertCards += ale_generateCLIS(fsiPids, alePids, ctype, direc, nquad, pfac);
        int numClis = (int)fsiPids.size() * (int)alePids.size();
        console.println("[ale] Inserted : *CONSTRAINED_LAGRANGE_IN_SOLID x" +
            std::to_string(numClis));
    }

    if (hasDet && detPid > 0) {
        insertCards += ale_generateDetonation(detPid, detX, detY, detZ, detLt);
        console.println("[ale] Inserted : *INITIAL_DETONATION (PID=" +
            std::to_string(detPid) + ")");
    } else if (hasHe && !hasDet) {
        console.warning("[ale] HE preset used but no 'detonation:' section in YAML");
    }

    // 지은 카드는 LONG 덱이면 20 칸으로 넓히고, 베낀 섹션은 그대로 — 둘을 넓히지 않는 길로 넣는다(베낀 줄을 다시 넓히면 깨진다)
    {
        std::vector<std::string> gen;
        std::istringstream gs(insertCards);
        for (std::string x; std::getline(gs, x);) gen.push_back(x);
        KooRemapper::widenGeneratedCards(gen, KooRemapper::deckFieldWidth(lines));
        std::string all = copiedCards;
        for (const auto& x : gen) all += x + "\n";
        kw_insertBeforeEnd(lines, all, false);
    }

    // 원본 덱의 개행을 따른다
    KooRemapper::DeckWriter outf_w(outPath, KooRemapper::deck_newline::detect(modelOrig));
    std::ostream& outf = outf_w.stream();
    if (!outf_w.ok()) { console.error("Cannot write output: " + outPath); return 1; }
    for (const auto& ln : lines) outf << ln << "\n";
    console.println("[ale] Done     -> " + outputFile);
    return 0;
}
