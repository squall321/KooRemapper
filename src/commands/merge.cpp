#include "parser/ElementCardLayout.h"   // deckFieldWidth · elementCardSpan — 칸 폭·카드 줄 수 정본
#include "parser/OutputGuard.h"   // 쓸 파일이 읽는 파일을 덮는지(2026-11-07)
#include "parser/IncludeClosure.h"   // FlatDeck — flatten_includes(2026-10-17)
#include "parser/IncludeScan.h"      // 덱이 쪼개져 있나 — 안내·거절
#include "parser/DeckScan.h"            // cardFields · fieldInt — 칸 읽기 정본
#include "parser/DeckWriter.h"
#include "parser/IdAllocator.h"   // limitWhy — 정수 상한 까닭 글 · warnGaps
#include "parser/MaterialIds.h"   // matids::maxId — 새 MID 의 바닥
#include "merge.h"
#include "kw_util.h"   // kw_realKeep · kw_realNear — 실수 칸의 값을 지킨다
#include "util/YamlComment.h"
#include "util/YamlUnknownKey.h"   // 모르는 키 경고 한 줄(D12)
#include "cli/ConsoleOutput.h"
#include "util/MidNodeOrder.h"   // 옛 차례 10 절점 사면체 경고
#include "assembly/AssemblyConfig.h"   // pid_refs 허용값 표 — assemble 과 단독이 같은 표를 쓴다
#include "assembly/ModelAssembler.h"  // 죽은 PID 참조 처리를 assemble 과 같은 코드로 한다
#include "assembly/MergeShape.h"      // 기둥으로 합칠 수 있는 요소인가 · 합친 요소가 뒤집히나 — assemble 과 같은 자

#include <string>
#include <vector>
#include <map>
#include <set>
#include <array>
#include <algorithm>
#include <limits>
#include <fstream>
#include <sstream>
#include <cmath>
#include <cstdio>
#include <functional>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]

using KooRemapper::ConsoleOutput;

// ─────────────────────────────────────────────────────────────
// Helpers
// ─────────────────────────────────────────────────────────────

static std::string mg_trim(const std::string& s) {
    size_t a = s.find_first_not_of(" \t\r\n");
    if (a == std::string::npos) return "";
    size_t b = s.find_last_not_of(" \t\r\n");
    return s.substr(a, b - a + 1);
}

// 값을 감싼 따옴표를 푼다 — 공통 규칙(util/YamlComment.h · 큰따옴표 안 이스케이프 \uXXXX 도 · 작은따옴표 안 '' 는 ' 하나).
//   예전엔 바깥 따옴표만 벗겨 pyKooCAE 가 비 ASCII 경로를 큰따옴표 "\uD55C…" 로 쓰면 그 글자 그대로인 파일을 찾았다(2026-12-03)
static std::string mg_stripQuotes(const std::string& s) {
    return KooRemapper::yamlDecodeQuotedScalar(s);
}

static std::string mg_toUpper(const std::string& s) {
    std::string r = s;
    for (auto& c : r) c = (char)toupper((unsigned char)c);
    return r;
}

static double mg_toDouble(const std::string& s, double def = 0.0) {
    try { return std::stod(s); } catch (...) { return def; }
}

static int mg_toInt(const std::string& s, int def = 0) {
    try { return std::stoi(s); } catch (...) { return def; }
}

// Tokenize by whitespace
static std::vector<std::string> mg_tokenWS(const std::string& line) {
    std::vector<std::string> toks;
    std::istringstream iss(line);
    std::string tok;
    while (iss >> tok) toks.push_back(tok);
    return toks;
}

// MAT card data line — 정본 칸 읽기(`cardFields` — 콤마 자유 형식 · 고정폭 · 어긋난 줄은 공백 토큰). `w` 는 그 블록의 카드 칸 폭(LONG 20).
// 칸이 `need` 개보다 적거나 첫 칸이 비면 공백 토큰으로(왼쪽으로 붙여 쓴 짧은 줄)
// ⚠ 예전엔 콤마 줄도 10 자씩 잘라 `1,7.85E-9,210000.,0.3` 을 못 읽었다 — 재질 없이 E 0 · 새 PID 1 인 덱이 rc 0 이었다(2026-12-22)
static std::vector<std::string> mg_cardToks(const std::string& s, int w, size_t need) {
    auto t = KooRemapper::deckscan::cardFields(s, w);
    if (t.size() < need || t[0].empty()) t = mg_tokenWS(s);
    return t;
}

// *NODE 줄 — 덱 리더(`KFileReader`)와 같은 차례다. 앞 네 칸이 저마다 수 하나면 토큰대로, 아니면(좌표가 부호로 붙은 줄 · 빈 칸) 칸 폭대로.
// ⚠ 칸 폭을 먼저 보면 좌표를 10 · 20 칸으로 적은 덱(리포의 예제 · 자체 산출에 많다)의 좌표가 어긋나 합친 요소가 꼬인다
static bool mg_nodeLine(const std::string& line, int fw, int& nid, double xyz[3]) {
    const auto t = line.find(',') != std::string::npos ? KooRemapper::deckscan::cardFields(line, fw) : mg_tokenWS(line);
    bool ok = t.size() >= 4 && KooRemapper::deckscan::toInt(t[0], nid) && nid > 0;
    for (size_t k = 0; ok && k < 3; ++k) {
        char* end = nullptr;
        xyz[k] = std::strtod(t[k + 1].c_str(), &end);   // 빈 칸(콤마 덱)은 0
        ok = *end == '\0';
    }
    return ok || KooRemapper::deckscan::readNodeLine(line, fw, nid, xyz);
}

// ─────────────────────────────────────────────────────────────
// Data structures
// ─────────────────────────────────────────────────────────────

struct mg_Vec3 { double x, y, z; };

struct mg_Elem {
    int id, pid;
    int nid[8];
    bool ten = false;       // 10 절점 사면체 — nid 의 뒤 넷이 중간절점이라 육면체로 보이면 안 된다
    bool variant = false;   // 옵션 변형 블록(`*ELEMENT_SOLID_ORTHO` · `_DOF` … — `gridVariantKeyword`)의 요소(D17)
    std::string vkw;                  // 변형이면 블록 키워드(정규화 — 대문자 · 접미사 뗌)
    int vfw = 8;                      // 그 블록의 정수 칸 폭
    std::vector<std::string> extra;   // 절점 카드 뒤 덧카드 원문(ORTHO 의 A · D · DOF 의 NS)
};

struct mg_PartInfo {
    int secid, mid;
    std::string title;
};

struct mg_MatProps {
    std::string type;       // "ELASTIC", "024", "VE076", "RIGID", etc.
    double E = 0, nu = 0, rho = 0;
    double cte = 0;
    bool hasCte = false;
};

struct mg_MergeGroup {
    std::vector<int> pids;
    std::string name;
    int layers = 1;
};

struct mg_Config {
    std::string modelPath, outputPath;
    bool flattenIncludes = false;   // `flatten_includes: true` — 인클루드 닫힘을 펼쳐 한 덱으로(2026-10-17)
    int dir = 2;            // 0=x, 1=y, 2=z (default)
    int method = 2;         // 0=voigt, 1=reuss, 2=vrh
    std::vector<mg_MergeGroup> groups;
    // 옮기지 못한 PID 참조가 남았을 때의 정책(기본 strict) — 값은 assemble 의 merge op 과 같은 표에서 온다.
    KooRemapper::PidRefPolicy pidRefs = KooRemapper::PidRefPolicy::STRICT;
    bool badValue = false;  // 지원하지 않는 direction/method/pid_refs 값을 만났다
    bool strictNoWrite = false;   // `--strict-no-write` · `strict_no_write: true` — strict 에서 못 옮긴 자리가 남으면 덱을 쓰지 않는다(D18)
};

// ─────────────────────────────────────────────────────────────
// YAML config parser
// ─────────────────────────────────────────────────────────────

static mg_Config mg_parseConfig(const std::string& yamlFile, ConsoleOutput& console) {
    mg_Config cfg;
    KooRemapper::YamlIn yf(yamlFile);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!yf.is_open()) {
        console.error(yf.error().empty() ? "Cannot open config: " + yamlFile : yf.error());
        return cfg;
    }
    KooRemapper::yamlSkipBOM(yf);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다

    std::string configDir;
    {
        size_t sep = yamlFile.find_last_of("/\\");
        if (sep != std::string::npos) configDir = yamlFile.substr(0, sep);
    }

    bool inMergeList = false;
    bool inPidsList = false;
    int mergeListIndent = 0;
    mg_MergeGroup curGroup;
    // D12(2026-12-03) — 맨 위 키와 merge[] 항목 키(아래 분기가 읽는 그대로). 모르는 키는 경고 한 줄 · rc 그대로
    KooRemapper::YamlKeyGuard topG("merge", {"model", "input", "flatten_includes", "output", "direction", "method", "pid_refs",
                                             "strict_no_write", "merge"});
    KooRemapper::YamlKeyGuard itemG("merge", {"pids", "name", "layers"});

    std::string line;
    while (std::getline(yf, line)) {
        std::string trimmed = mg_trim(line);
        if (trimmed.empty() || trimmed[0] == '#') continue;

        int indent = 0;
        while (indent < (int)line.size() && line[indent] == ' ') ++indent;

        // PID list items
        if (inPidsList && trimmed[0] == '-' && indent > mergeListIndent + 2) {
            std::string val = mg_trim(KooRemapper::yamlStripComment(trimmed.substr(1)));
            // PID · layers 는 값 전체가 정수일 때만(사용자 결정 Q3 · U4 — 못 읽으면 「<키> 를 수로 읽지 못했다」 rc 1). 예전엔 못 읽은 칸을
            //   말없이 버리거나(「[1, 2x]」 → [1]) 앞머리 수만 읽었다(「layers: 2,5」 → 2)
            int pid = KooRemapper::yamlInt("pids", val);
            curGroup.pids.push_back(pid);
            continue;
        } else if (inPidsList && !(trimmed[0] == '-' && indent > mergeListIndent + 2)) {
            inPidsList = false;
        }

        // Merge list items
        if (inMergeList) {
            if (indent <= mergeListIndent && trimmed[0] != '-') {
                // End of merge list — save last group
                if (!curGroup.pids.empty()) cfg.groups.push_back(curGroup);
                inMergeList = false;
            } else if (trimmed.size() > 1 && trimmed[0] == '-' && indent >= mergeListIndent) {
                // New merge item or continuation
                // Check if "- pids:" or "- name:" or sub-key
                std::string content = mg_trim(trimmed.substr(1));

                // Start of new group item?
                size_t colon = content.find(':');
                if (colon != std::string::npos) {
                    std::string k = mg_trim(content.substr(0, colon));
                    std::string v = mg_trim(KooRemapper::yamlStripComment(content.substr(colon + 1)));
                    v = mg_stripQuotes(v);

                    if (k == "pids") {
                        // Save previous group
                        if (!curGroup.pids.empty()) cfg.groups.push_back(curGroup);
                        curGroup = mg_MergeGroup{};

                        // Inline array: [1, 2, 3]
                        if (!v.empty() && v[0] == '[') {
                            std::string inner = v.substr(1);
                            size_t rb = inner.rfind(']');
                            if (rb != std::string::npos) inner = inner.substr(0, rb);
                            std::istringstream ss(inner);
                            std::string tok;
                            while (std::getline(ss, tok, ',')) {
                                int pid = KooRemapper::yamlInt("pids", mg_trim(tok));
                                curGroup.pids.push_back(pid);
                            }
                        } else {
                            inPidsList = true;
                        }
                    } else if (k == "name") {
                        curGroup.name = v;
                    } else if (k == "layers") {
                        curGroup.layers = std::max(1, KooRemapper::yamlInt("layers", v));
                    } else if (auto m = itemG.check(k, "merge[] 항목"); !m.empty()) console.warning(m);   // D12
                }
                continue;
            } else if (indent > mergeListIndent) {
                // Sub-key of current merge item
                size_t colon = trimmed.find(':');
                if (colon != std::string::npos) {
                    std::string k = mg_trim(trimmed.substr(0, colon));
                    std::string v = mg_trim(KooRemapper::yamlStripComment(trimmed.substr(colon + 1)));
                    v = mg_stripQuotes(v);
                    if (k == "pids") {
                        if (!v.empty() && v[0] == '[') {
                            std::string inner = v.substr(1);
                            size_t rb = inner.rfind(']');
                            if (rb != std::string::npos) inner = inner.substr(0, rb);
                            std::istringstream ss(inner);
                            std::string tok;
                            while (std::getline(ss, tok, ',')) {
                                int pid = KooRemapper::yamlInt("pids", mg_trim(tok));
                                curGroup.pids.push_back(pid);
                            }
                        } else {
                            inPidsList = true;
                        }
                    } else if (k == "name") {
                        curGroup.name = v;
                    } else if (k == "layers") {
                        curGroup.layers = std::max(1, KooRemapper::yamlInt("layers", v));
                    } else if (auto m = itemG.check(k, "merge[] 항목"); !m.empty()) console.warning(m);   // D12
                }
                continue;
            }
        }

        // Top-level keys
        size_t colon = trimmed.find(':');
        if (colon == std::string::npos) continue;
        std::string key = mg_trim(trimmed.substr(0, colon));
        std::string val = mg_trim(KooRemapper::yamlStripComment(trimmed.substr(colon + 1)));
        val = mg_stripQuotes(val);
        if (auto m = topG.check(key); !m.empty()) console.warning(m);   // D12

        if (key == "model" || key == "input") {
            cfg.modelPath = val;
        } else if (key == "flatten_includes") {
            bool ok = true;
            cfg.flattenIncludes = KooRemapper::yamlBoolValue(val, ok);
            if (!ok) console.warning("flatten_includes 값 「" + val + "」 을 참·거짓으로 읽지 못했다 — true 로 주라(지금은 펼치지 않는다)");
        } else if (key == "output") {
            cfg.outputPath = val;
        } else if (key == "direction") {
            // 예전엔 모르는 값을 조용히 Z 로 삼켰다
            std::string d = mg_toUpper(val);
            if (d == "X") cfg.dir = 0;
            else if (d == "Y") cfg.dir = 1;
            else if (d == "Z") cfg.dir = 2;
            else {
                console.error("merge: unsupported direction '" + val + "' (allowed: x, y, z)");
                cfg.badValue = true;
            }
        } else if (key == "method") {
            // 예전엔 모르는 값을 조용히 VRH 로 삼켰다
            std::string m = mg_toUpper(val);
            if (m == "VOIGT") cfg.method = 0;
            else if (m == "REUSS") cfg.method = 1;
            else if (m == "VRH") cfg.method = 2;
            else {
                console.error("merge: unsupported method '" + val + "' (allowed: voigt, reuss, vrh)");
                cfg.badValue = true;
            }
        } else if (key == "pid_refs") {
            // 예전엔 이 키를 아예 몰라 조용히 삼켰다 — assemble 의 merge op 이 rc=1 로 막는 값이
            // 단독 merge 에서는 그냥 통과해, strict 게이트의 유일한 탈출구가 명령마다 달랐다.
            if (!KooRemapper::parsePidRefPolicy(val, cfg.pidRefs)) {
                console.error("merge: invalid pid_refs '" + val + "' (must be one of strict, warn)");
                cfg.badValue = true;
            }
        } else if (key == "strict_no_write") {
            // `--strict-no-write` 의 YAML 꼴(2026-12-03 D18) — 참 · 거짓 말고는 거절
            bool ok = true;
            cfg.strictNoWrite = KooRemapper::yamlBoolValue(val, ok);
            if (!ok) {
                console.error("merge: strict_no_write 값 '" + val + "' 을 참·거짓으로 읽지 못했다 — true 또는 false 로 주라");
                cfg.badValue = true;
            }
        } else if (key == "merge") {
            inMergeList = true;
            mergeListIndent = indent;
            curGroup = mg_MergeGroup{};
        }
    }

    // Save last group
    if (inMergeList && !curGroup.pids.empty())
        cfg.groups.push_back(curGroup);

    // Resolve paths
    auto resolve = [&](std::string& p) {
        p = KooRemapper::yamlResolvePath(configDir, p);   // YAML 폴더 기준(절대 경로는 그대로)
    };
    resolve(cfg.modelPath);
    resolve(cfg.outputPath);

    if (cfg.outputPath.empty()) {
        size_t dot = cfg.modelPath.rfind('.');
        if (dot != std::string::npos)
            cfg.outputPath = cfg.modelPath.substr(0, dot) + "_merged" + cfg.modelPath.substr(dot);
        else
            cfg.outputPath = cfg.modelPath + "_merged";
    }

    return cfg;
}

// ─────────────────────────────────────────────────────────────
// K-file parser: extract nodes, elements, parts, materials, CTE
// ─────────────────────────────────────────────────────────────

struct mg_KModel {
    std::vector<std::string> rawLines;
    std::map<int, mg_Vec3> nodes;
    std::map<int, mg_Elem> elems;      // solid elements only — runMerge 가 합칠 파트의 두께 셸을 더한다
    std::map<int, mg_PartInfo> parts;   // pid → {secid, mid, title}
    std::map<int, mg_MatProps> mats;    // mid → material props
    std::map<int, std::string> unknownMats;  // mid → 재질 파서가 모르는 *MAT 키워드
    int maxElemId = 0, maxPartId = 0, maxMatId = 0, maxSecId = 0;
    // ★PID → 솔리드 절점 수(2차 요소식의 파트만 · 2026-12-23) — 카드 줄 수가 여기서 정해진다. 예전엔 옵션 없는 20 절점 카드의 셋째 줄을 새 요소로 읽어
    //   요소 수가 불고, 그 줄의 첫 절점과 번호가 같은 진짜 요소를 덮어 합치지 않았으며, 지울 때는 그 줄을 지웠다
    std::map<int, int> pidNodes;
    int solidNodes(const std::vector<std::string>& card1) const {
        const auto it = pidNodes.find(KooRemapper::deckscan::fieldInt(card1, 1));
        return it == pidNodes.end() ? 0 : it->second;
    }
};

static bool mg_parseKFile(const std::string& path, mg_KModel& mdl, ConsoleOutput& console) {
    std::ifstream inf(path);
    if (!inf.is_open()) {
        console.error("Cannot open model: " + path);
        return false;
    }
    KooRemapper::yamlSkipBOM(inf);   // 맨 앞 BOM 은 건너뛴다(주 덱 리더와 같다) — 산출에 싣지 않는다

    std::string curKeyword;
    bool inNode = false, inElemSolid = false, inPart = false;
    bool partTitleRead = false;
    bool partStacks = false;   // 옵션 없는 *PART — 제목 줄 · Card 1 이 다음 키워드까지 되풀이된다
    int partPid = 0;
    std::string partTitle;

    // Material parsing state
    bool inMat = false;
    std::string matType;
    int matMid = 0;
    int matCardNum = 0;
    bool matTitleLine = false; // _TITLE suffix means next line is title

    // 재질 파서가 모르는 *MAT 블록 — MID 만 주워 두었다가 그룹이 그 MID 를 쓰면 이유를 알려준다
    bool inUnknownMat = false;
    std::string unknownMatKw;
    bool unknownMatTitleLine = false;

    // VE076 Prony series
    double veBulk = 0;
    double veRho = 0;
    std::vector<double> veGi, veBetai;

    // CTE
    bool inThermalExp = false;
    int thermalExpMid = 0;
    int thermalExpCard = 0;

    auto finishVE = [&]() {
        if (matMid > 0 && matType == "VE076") {
            // Fully relaxed: G∞ = sum of Gi where betai == 0
            double G_inf = 0;
            for (size_t i = 0; i < veGi.size(); i++) {
                if (veBetai[i] == 0.0) G_inf += veGi[i];
            }
            double K = veBulk;
            double E = 0, nu = 0;
            if (K > 0 && G_inf > 0) {
                E = 9.0 * K * G_inf / (3.0 * K + G_inf);
                nu = (3.0 * K - 2.0 * G_inf) / (2.0 * (3.0 * K + G_inf));
            }
            mdl.mats[matMid] = {"VE076", E, nu, veRho, 0, false};
            console.info("  [mat-parse] VE076 MID=" + std::to_string(matMid) +
                " BULK=" + std::to_string(K) + " G_inf=" + std::to_string(G_inf) +
                " E=" + std::to_string(E) + " nu=" + std::to_string(nu));
        }
        veGi.clear();
        veBetai.clear();
        veBulk = 0;
        veRho = 0;
    };

    // ★요소 카드의 줄 수는 정본(`elementCardSpan`)이 정한다. 예전에는 공백 토큰이 10개 이상인 줄만 요소로
    //   봐서 **2줄 카드**(머리 줄 `EID PID` + 절점 줄)가 통째로 보이지 않았다 — 2줄 혼재 덱을 합치면 그 요소들이
    //   합쳐지지 않고 원래 PID 에 그대로 남았다(rc=0, 2줄 혼재 훑기 실측). 8자리 ID 가 붙은 고정폭 줄도 토큰이
    //   모자라 안 보였다. 칸은 `cardFields`(고정폭 → 자유형식)로 읽는다.
    int mgDeckFw = 8, mgKwFw = 8;
    int mgCardW = 10;                 // *PART · *MAT 카드의 칸 폭(LONG · 키워드 끝 `+` 는 20)
    bool mgKwSeen = false;
    KooRemapper::ElementKeywordInfo mgElemInfo;
    bool mgElemVariant = false;   // 지금 *ELEMENT_SOLID 블록이 옵션 변형인가(D17)
    KooRemapper::ElementCardSpan mgSpan;
    std::vector<std::string> mgCard1;
    int mgCardLine = 0, mgCardRemaining = 0, mgNodeK = 0;
    mg_Elem mgCur;

    for (std::string l; std::getline(inf, l);) mdl.rawLines.push_back(l);
    mdl.pidNodes = KooRemapper::partSolidNodeCounts(mdl.rawLines);
    for (const std::string& line : mdl.rawLines) {
        std::string trimmed = mg_trim(line);
        if (trimmed.empty()) {   // 빈 줄도 카드다 — 제목 줄(파트 · `_TITLE`)이거나 칸이 다 0 인 카드(*MAT_076 Card 2). 세지 않으면 다음 줄이 그 자리로 밀린다
            if (inPart && !partTitleRead) { partTitle.clear(); partTitleRead = true; }
            else if ((inMat || inThermalExp) && matTitleLine) matTitleLine = false;
            else if (inUnknownMat && unknownMatTitleLine) unknownMatTitleLine = false;
            else if (inMat && matCardNum > 0) ++matCardNum;
            continue;
        }

        // Comment line
        if (trimmed[0] == '$') continue;

        // Keyword line
        if (KooRemapper::deckscan::isKeywordLine(line)) {   // 1열 규칙(리더와 같다 — 들여 쓴 `*` 줄은 데이터 · 3차 6판)
            // Finish previous VE material
            if (inMat && matType == "VE076") finishVE();

            std::string up = mg_toUpper(trimmed);
            inNode = inElemSolid = inPart = inMat = inThermalExp = false;
            inUnknownMat = false;
            mgCardRemaining = 0;                      // 끝나지 않은 카드는 버린다(덱이 깨진 것이다)
            if (KooRemapper::isKeywordCardLine(line) && !mgKwSeen) {   // 첫 `*KEYWORD` 카드만(1 칸 · `_ID` · `_JOBID` — `deckFieldWidth` 와 같다)
                const int w = KooRemapper::keywordCardDeckWidth(line);
                if (w > 0) mgDeckFw = w;
                mgKwSeen = true;
            }
            mgKwFw = KooRemapper::keywordFieldWidth(trimmed, mgDeckFw);
            mgCardW = mgKwFw >= 20 ? 20 : 10;

            if (up.find("*NODE") == 0 && up.find("*NODE_") == std::string::npos) {
                inNode = true;
            } else if (up.find("*ELEMENT_SOLID") == 0) {
                inElemSolid = true;
                mgElemVariant = KooRemapper::gridVariantKeyword(trimmed);
                mgElemInfo = KooRemapper::parseElementKeyword(trimmed);
            } else if (up.find("*PART") == 0 && up.find("*PART_CONTACT") == std::string::npos) {
                inPart = true;
                partStacks = KooRemapper::deckscan::kwBare(KooRemapper::deckscan::keywordToken(line)) == "*PART";
                partTitleRead = false;
                partPid = 0;
                partTitle.clear();
            } else if (up.find("*MAT_ELASTIC") == 0 &&
                       up.find("*MAT_ELASTIC_PLASTIC") == std::string::npos &&
                       up.find("*MAT_ELASTIC_VISCOPLASTIC") == std::string::npos) {
                // Matches *MAT_ELASTIC and *MAT_ELASTIC_TITLE but not *MAT_ELASTIC_PLASTIC_*
                inMat = true;
                matType = "ELASTIC";
                matCardNum = 0;
                matMid = 0;
                matTitleLine = (up.find("TITLE") != std::string::npos);
            } else if (up.find("*MAT_PIECEWISE_LINEAR") == 0 || up.find("*MAT_024") == 0) {
                inMat = true;
                matType = "024";
                matCardNum = 0;
                matMid = 0;
                matTitleLine = (up.find("TITLE") != std::string::npos);
            } else if (up.find("*MAT_GENERAL_VISCOELASTIC") == 0 || up.find("*MAT_076") == 0) {
                inMat = true;
                matType = "VE076";
                matCardNum = 0;
                matMid = 0;
                matTitleLine = (up.find("TITLE") != std::string::npos);
            } else if (up.find("*MAT_RIGID") == 0 || up.find("*MAT_020") == 0) {
                inMat = true;
                matType = "RIGID";
                matCardNum = 0;
                matMid = 0;
                matTitleLine = (up.find("TITLE") != std::string::npos);
            } else if (up.find("*MAT_ADD_THERMAL_EXPANSION") == 0) {
                inThermalExp = true;
                thermalExpMid = 0;
                thermalExpCard = 0;
                matTitleLine = (up.find("TITLE") != std::string::npos);
            } else if (up.find("*MAT_") == 0) {
                // Unrecognized MAT keyword — log it, and remember its MID so the
                // group that uses it can say *why* the material is missing
                console.info("  [mat-parse] SKIP unrecognized: " + trimmed);
                inUnknownMat = true;
                unknownMatKw = mg_tokenWS(trimmed).empty() ? trimmed : mg_tokenWS(trimmed)[0];
                unknownMatTitleLine = (up.find("TITLE") != std::string::npos);
            }
            continue;
        }

        // *NODE data
        if (inNode) {
            int nid = 0;
            double xyz[3];
            if (mg_nodeLine(line, mgKwFw, nid, xyz)) mdl.nodes[nid] = {xyz[0], xyz[1], xyz[2]};
            continue;
        }

        // *ELEMENT_SOLID data — 카드 단위로 읽는다(1줄 구 포맷 · 2줄 현대 포맷 · 추가 카드)
        if (inElemSolid) {
            std::string raw = line;
            if (!raw.empty() && raw.back() == '\r') raw.pop_back();
            if (mgCardRemaining == 0) {
                mgCard1 = KooRemapper::deckscan::cardFields(raw, mgKwFw);
                mgSpan = KooRemapper::elementCardSpan(mgElemInfo, mgCard1, mdl.solidNodes(mgCard1));
                mgCardLine = 0;
                mgCardRemaining = mgSpan.lines;
                mgCur = mg_Elem();
                mgCur.variant = mgElemVariant;
                if (mgElemVariant) { mgCur.vkw = mgElemInfo.keyword; mgCur.vfw = mgKwFw; }
                mgCur.id = KooRemapper::deckscan::fieldInt(mgCard1, 0);
                mgCur.pid = KooRemapper::deckscan::fieldInt(mgCard1, 1);
                mgNodeK = 0;
            }
            if (mgCardLine >= mgSpan.nodeFirst && mgCardLine < mgSpan.nodeFirst + mgSpan.nodeLines) {
                const auto f = (mgCardLine == 0) ? mgCard1 : KooRemapper::deckscan::cardFields(raw, mgKwFw);
                const size_t from = (mgCardLine == mgSpan.nodeFirst) ? (size_t)mgSpan.nodeFieldSkip : 0u;
                for (size_t q = from; q < f.size(); ++q) {
                    const int n = KooRemapper::deckscan::fieldInt(f, q);
                    if (mgNodeK < 8) mgCur.nid[mgNodeK] = n;
                    else mgCur.ten = (n > 0 && mgNodeK < 10) || (mgCur.ten && n <= 0);   // 아홉 · 열째까지만 있으면 10 절점(20 절점이면 더 온다)
                    ++mgNodeK;
                }
            } else if (mgCardLine >= mgSpan.nodeFirst + mgSpan.nodeLines && mgCur.variant) {
                mgCur.extra.push_back(raw);   // 덧카드(ORTHO 의 A · D · DOF 의 NS) — 물려줄 때 원문 그대로
            }
            ++mgCardLine;
            if (--mgCardRemaining == 0 && mgCur.id > 0) {
                mdl.elems[mgCur.id] = mgCur;
                if (mgCur.id > mdl.maxElemId) mdl.maxElemId = mgCur.id;
            }
            continue;
        }

        // *PART data
        if (inPart) {
            if (!partTitleRead) {
                partTitle = trimmed;
                partTitleRead = true;
                continue;
            }
            auto toks = mg_cardToks(line, mgCardW, 3);
            if (toks.size() >= 3) {
                int pid = mg_toInt(toks[0]);
                int secid = mg_toInt(toks[1]);
                int mid = mg_toInt(toks[2]);
                if (pid > 0) {
                    mdl.parts[pid] = {secid, mid, partTitle};
                    if (pid > mdl.maxPartId) mdl.maxPartId = pid;
                }
            }
            partTitleRead = false;
            inPart = partStacks;
            continue;
        }

        // 모르는 *MAT 의 첫 데이터 카드 첫 필드는 관례상 MID 다
        if (inUnknownMat) {
            if (unknownMatTitleLine) {
                unknownMatTitleLine = false;
                continue;
            }
            auto toks = mg_cardToks(line, mgCardW, 1);
            if (!toks.empty()) {
                int umid = mg_toInt(toks[0]);
                if (umid > 0 && mdl.mats.find(umid) == mdl.mats.end())
                    mdl.unknownMats[umid] = unknownMatKw;
            }
            inUnknownMat = false;
            continue;
        }

        // Material data
        if (inMat) {
            if (matTitleLine) {
                matTitleLine = false;
                continue; // skip title line
            }
            matCardNum++;
            auto toks = mg_cardToks(line, mgCardW, 4);

            if (matType == "ELASTIC" && matCardNum == 1) {
                // Card 1: MID, RO, E, PR, DA, DB
                if (toks.size() >= 4) {
                    matMid = mg_toInt(toks[0]);
                    double rho = mg_toDouble(toks[1]);
                    double E = mg_toDouble(toks[2]);
                    double pr = mg_toDouble(toks[3]);
                    console.info("  [mat-parse] ELASTIC MID=" + std::to_string(matMid) +
                        " RO=" + toks[1] + " E=" + toks[2] + " PR=" + toks[3] +
                        " (toks=" + std::to_string(toks.size()) + ")");
                    if (matMid > 0) {
                        mdl.mats[matMid] = {"ELASTIC", E, pr, rho, 0, false};
                        if (matMid > mdl.maxMatId) mdl.maxMatId = matMid;
                    }
                } else {
                    console.info("  [mat-parse] ELASTIC card1 too few tokens: " + std::to_string(toks.size()) + " raw=[" + trimmed + "]");
                }
                inMat = false;
            } else if (matType == "024" && matCardNum == 1) {
                // Card 1: MID, RO, E, PR, SIGY, ETAN, FAIL, TDEL
                if (toks.size() >= 4) {
                    matMid = mg_toInt(toks[0]);
                    double rho = mg_toDouble(toks[1]);
                    double E = mg_toDouble(toks[2]);
                    double pr = mg_toDouble(toks[3]);
                    console.info("  [mat-parse] MAT_024 MID=" + std::to_string(matMid) +
                        " RO=" + toks[1] + " E=" + toks[2] + " PR=" + toks[3]);
                    if (matMid > 0) {
                        mdl.mats[matMid] = {"024", E, pr, rho, 0, false};
                        if (matMid > mdl.maxMatId) mdl.maxMatId = matMid;
                    }
                } else {
                    console.info("  [mat-parse] MAT_024 card1 too few tokens: " + std::to_string(toks.size()) + " raw=[" + trimmed + "]");
                }
                inMat = false;
            } else if (matType == "RIGID" && matCardNum == 1) {
                if (toks.size() >= 4) {
                    matMid = mg_toInt(toks[0]);
                    double rho = mg_toDouble(toks[1]);
                    double E = mg_toDouble(toks[2]);
                    double pr = mg_toDouble(toks[3]);
                    console.info("  [mat-parse] RIGID MID=" + std::to_string(matMid) +
                        " RO=" + toks[1] + " E=" + toks[2] + " PR=" + toks[3]);
                    if (matMid > 0) {
                        mdl.mats[matMid] = {"RIGID", E, pr, rho, 0, false};
                        if (matMid > mdl.maxMatId) mdl.maxMatId = matMid;
                    }
                } else {
                    console.info("  [mat-parse] RIGID card1 too few tokens: " + std::to_string(toks.size()) + " raw=[" + trimmed + "]");
                }
                inMat = false;
            } else if (matType == "VE076") {
                if (matCardNum == 1) {
                    // Card 1: MID, RO, BULK, ...
                    if (toks.size() >= 3) {
                        matMid = mg_toInt(toks[0]);
                        veRho = mg_toDouble(toks[1]);
                        veBulk = mg_toDouble(toks[2]);
                        if (matMid > mdl.maxMatId) mdl.maxMatId = matMid;
                    }
                } else if (matCardNum == 2) {
                    // Card 2: LCID, NT, ... (skip)
                } else {
                    // Card 3+: GI, BETAI, KI, BETAKI
                    if (toks.size() >= 2) {
                        double gi = mg_toDouble(toks[0]);
                        double bi = mg_toDouble(toks[1]);
                        veGi.push_back(gi);
                        veBetai.push_back(bi);
                    }
                }
            }
            continue;
        }

        // CTE data
        if (inThermalExp) {
            if (matTitleLine) {
                matTitleLine = false;
                continue;
            }
            thermalExpCard++;
            auto toks = mg_cardToks(line, mgCardW, 2);
            if (thermalExpCard == 1 && toks.size() >= 2) {
                // Card 1: PID (actually MID reference), LCID, MULT
                thermalExpMid = mg_toInt(toks[0]);
            } else if (thermalExpCard == 2 && toks.size() >= 1) {
                // Card 2: ALPHA (isotropic CTE)
                double alpha = mg_toDouble(toks[0]);
                if (thermalExpMid > 0 && mdl.mats.count(thermalExpMid)) {
                    mdl.mats[thermalExpMid].cte = alpha;
                    mdl.mats[thermalExpMid].hasCte = true;
                }
                inThermalExp = false;
            }
            continue;
        }
    }

    // Finish last VE material if file ended mid-parse
    if (inMat && matType == "VE076") finishVE();

    inf.close();
    return true;
}

// ─────────────────────────────────────────────────────────────
// Column detection via shared-face connectivity
// ─────────────────────────────────────────────────────────────

// Face key: sorted 4 node IDs
using FaceKey = std::array<int, 4>;

static FaceKey mg_makeFaceKey(int a, int b, int c, int d) {
    FaceKey f = {a, b, c, d};
    std::sort(f.begin(), f.end());
    return f;
}

// Get "low" and "high" face of a hex element along stacking direction
// Returns {lowFaceNodes[4], highFaceNodes[4]}
static void mg_getStackFaces(const mg_Elem& e, const std::map<int, mg_Vec3>& nodes,
                              int dir, int lowFace[4], int highFace[4]) {
    // HEX8 has 3 opposite face pairs; pick the one most aligned with stacking direction
    // Each pair: face0[i] and face1[i] are connected by an edge
    static const int facePairs[3][2][4] = {
        {{0,1,2,3}, {4,5,6,7}},   // pair A: nid[0..3] vs nid[4..7]
        {{0,1,5,4}, {3,2,6,7}},   // pair B: edges 0-3,1-2,5-6,4-7
        {{0,3,7,4}, {1,2,6,5}}    // pair C: edges 0-1,3-2,7-6,4-5
    };
    auto getCoord = [&](int nid) -> double {
        auto it = nodes.find(nid);
        if (it == nodes.end()) return 0.0;
        if (dir == 0) return it->second.x;
        if (dir == 1) return it->second.y;
        return it->second.z;
    };

    int bestPair = 0;
    double maxDiff = 0;
    for (int p = 0; p < 3; p++) {
        double avgA = 0, avgB = 0;
        for (int k = 0; k < 4; k++) {
            avgA += getCoord(e.nid[facePairs[p][0][k]]);
            avgB += getCoord(e.nid[facePairs[p][1][k]]);
        }
        double diff = std::abs(avgB - avgA);
        if (diff > maxDiff) { maxDiff = diff; bestPair = p; }
    }
    double avgA = 0, avgB = 0;
    for (int k = 0; k < 4; k++) {
        avgA += getCoord(e.nid[facePairs[bestPair][0][k]]);
        avgB += getCoord(e.nid[facePairs[bestPair][1][k]]);
    }
    if (avgA <= avgB) {
        for (int i = 0; i < 4; i++) { lowFace[i] = e.nid[facePairs[bestPair][0][i]]; highFace[i] = e.nid[facePairs[bestPair][1][i]]; }
    } else {
        for (int i = 0; i < 4; i++) { lowFace[i] = e.nid[facePairs[bestPair][1][i]]; highFace[i] = e.nid[facePairs[bestPair][0][i]]; }
    }
}

// Build columns of elements via shared faces
// Returns: list of columns, each column = sorted bottom→top list of element IDs
static std::vector<std::vector<int>> mg_buildColumns(
    const std::vector<int>& elemIds,
    const std::map<int, mg_Elem>& allElems,
    const std::map<int, mg_Vec3>& nodes,
    int dir)
{
    // Map: highFaceKey → elemId (element that has this as its high face)
    // Map: lowFaceKey  → elemId (element that has this as its low face)
    std::map<FaceKey, int> highFaceOf;  // faceKey → elem whose HIGH face is this
    std::map<FaceKey, int> lowFaceOf;   // faceKey → elem whose LOW face is this

    for (int eid : elemIds) {
        auto it = allElems.find(eid);
        if (it == allElems.end()) continue;
        const auto& e = it->second;

        int lo[4], hi[4];
        mg_getStackFaces(e, nodes, dir, lo, hi);

        FaceKey loKey = mg_makeFaceKey(lo[0], lo[1], lo[2], lo[3]);
        FaceKey hiKey = mg_makeFaceKey(hi[0], hi[1], hi[2], hi[3]);

        highFaceOf[hiKey] = eid;
        lowFaceOf[loKey] = eid;
    }

    // Find bottom elements: elements whose low face is NOT the high face of any other element
    std::set<int> elemSet(elemIds.begin(), elemIds.end());
    std::set<int> visited;
    std::vector<std::vector<int>> columns;

    for (int eid : elemIds) {
        if (visited.count(eid)) continue;

        auto it = allElems.find(eid);
        if (it == allElems.end()) continue;
        const auto& e = it->second;

        int lo[4], hi[4];
        mg_getStackFaces(e, nodes, dir, lo, hi);
        FaceKey loKey = mg_makeFaceKey(lo[0], lo[1], lo[2], lo[3]);

        // Is this element's low face the high face of another element in the set?
        auto hIt = highFaceOf.find(loKey);
        if (hIt != highFaceOf.end() && elemSet.count(hIt->second)) {
            continue; // Not a bottom element
        }

        // This is a bottom element — trace upward
        std::vector<int> column;
        int curEid = eid;
        while (curEid > 0 && !visited.count(curEid)) {
            visited.insert(curEid);
            column.push_back(curEid);

            // Find element above: whose low face == this element's high face
            auto cIt = allElems.find(curEid);
            if (cIt == allElems.end()) break;

            int clo[4], chi[4];
            mg_getStackFaces(cIt->second, nodes, dir, clo, chi);
            FaceKey chiKey = mg_makeFaceKey(chi[0], chi[1], chi[2], chi[3]);

            auto lIt = lowFaceOf.find(chiKey);
            if (lIt != lowFaceOf.end() && elemSet.count(lIt->second) && !visited.count(lIt->second)) {
                curEid = lIt->second;
            } else {
                curEid = 0;
            }
        }

        if (!column.empty()) columns.push_back(column);
    }

    return columns;
}

// ─────────────────────────────────────────────────────────────
// Material homogenization
// ─────────────────────────────────────────────────────────────

static mg_MatProps mg_homogenize(
    const std::vector<std::pair<mg_MatProps, double>>& matsWithFrac,
    int method, ConsoleOutput& console)
{
    // matsWithFrac: list of {material, volume_fraction}
    mg_MatProps result;
    result.type = "ELASTIC";

    double E_voigt = 0, inv_E_reuss = 0;
    double nu_voigt = 0;
    double rho_mix = 0;
    double cte_mix = 0;
    bool anyCte = false;
    double totalFrac = 0;

    for (auto& [m, vf] : matsWithFrac) {
        if (m.E <= 0) continue;
        totalFrac += vf;
        E_voigt += vf * m.E;
        inv_E_reuss += vf / m.E;
        nu_voigt += vf * m.nu;
        rho_mix += vf * m.rho;
        if (m.hasCte) {
            cte_mix += vf * m.cte;
            anyCte = true;
        }
    }

    if (totalFrac <= 0) return result;

    double E_reuss = (inv_E_reuss > 0) ? (1.0 / inv_E_reuss) : 0;

    if (method == 0) {
        result.E = E_voigt;
    } else if (method == 1) {
        result.E = E_reuss;
    } else {
        result.E = 0.5 * (E_voigt + E_reuss); // VRH
    }

    result.nu = nu_voigt;
    result.rho = rho_mix;
    result.cte = cte_mix;
    result.hasCte = anyCte;

    return result;
}

// ─────────────────────────────────────────────────────────────
// Main: runMerge
// ─────────────────────────────────────────────────────────────

int runMerge(const std::string& yamlFile, ConsoleOutput& console, bool strictNoWrite) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("merge", tabLine));
            return 1;
        }
    }
    mg_Config cfg = mg_parseConfig(yamlFile, console);
    if (cfg.badValue) return 1;
    cfg.strictNoWrite = cfg.strictNoWrite || strictNoWrite;
    if (cfg.modelPath.empty() || cfg.groups.empty()) {
        console.error("Invalid config: model and merge groups required");
        return 1;
    }
    // ★쓰기 관문(2026-11-07 · output_guard) — 쓸 파일이 설정 · 모델 · 그 인클루드와 같은 파일이면 열기 전에 거절한다
    if (KooRemapper::output_guard::refuse("merge", {cfg.outputPath}, KooRemapper::output_guard::configAndModel(yamlFile, cfg.modelPath), console)) return 1;

    const char* dirName[] = {"X", "Y", "Z"};
    const char* methName[] = {"Voigt", "Reuss", "VRH"};

    console.info("Model: " + cfg.modelPath);
    console.info("Direction: " + std::string(dirName[cfg.dir]));
    console.info("Method: " + std::string(methName[cfg.method]));
    console.info("Merge groups: " + std::to_string(cfg.groups.size()));

    // ★`flatten_includes`(2026-10-17) — 인클루드 닫힘을 펼친 덱(주 덱 옆 임시 파일)을 읽고 고친다 · 산출은 홀로 선다.
    //   기본 산출 이름은 위에서 원본 이름으로 이미 정했다(임시 이름이 산출로 새지 않는다).
    const bool flattenIncludes = cfg.flattenIncludes;
    std::string modelPathRun = cfg.modelPath;
    // ★`flatten_includes`(2026-10-17) — 인클루드 닫힘을 펼친 덱(주 덱 옆 임시 파일)을 읽고 고친다 · 산출은 홀로 선다
    KooRemapper::include_closure::FlatDeck flat;
    if (flattenIncludes) {
        std::string why;
        if (!flat.make(modelPathRun, why)) { console.error("flatten_includes: " + why); return 1; }
        if (flat.active()) {
            console.info("flatten_includes: 인클루드 " + std::to_string(flat.files()) +
                         "개를 펼쳐 한 덱으로 고친다 — 산출은 홀로 선다");
            modelPathRun = flat.path();
        }
    }

    // --- Phase 1: Parse K-file ---
    mg_KModel mdl;
    // 모델을 못 읽으면 여기서 끝낸다 — 예전엔 [ERROR] 만 찍고 5바이트짜리 빈 덱을 rc=0 으로 남겼다
    if (!mg_parseKFile(modelPathRun, mdl, console))
        return 1;
    if (const std::string w = KooRemapper::midorder::tet10OrderWarning(modelPathRun); !w.empty()) console.warning(w);
    // ★새 섹션 번호의 바닥 — 정본 섹션 훑기(ModelAssembler::sectionIdTop — 번호 커서 · 이월 적용과 같은 카드 묶음 가르기)로 모든 *SECTION_*
    //   (`_TITLE` 은 묶음마다 제목 줄을 건너 · 쌓인 묶음 · 셸 · 보 · 두께 셸 섹션까지)의 가장 큰 SECID 를 본다(2026-12-04 · 사용자 결정 「열셋
    //   모두 고친다」 F3). 예전 merge 는 맨 *SECTION_SOLID 의 첫 데이터 줄만 세어 `*SECTION_SOLID_TITLE` 의 제목 줄을 SECID 로 읽고(0) 그 섹션의
    //   번호를 몰라 새 *SECTION_SOLID 에 같은 SECID 를 주었다(쓰지 않은 SECID 둘 · LS-DYNA 는 SECID 겹침을 받지 않는다 — Vol_I *SECTION
    //   「All section identifiers … must be unique」). 셸 · 보 섹션의 번호도 세지 않았다
    mdl.maxSecId = std::max(mdl.maxSecId, KooRemapper::ModelAssembler::sectionIdTop(mdl.rawLines));

    console.info("Nodes: " + std::to_string(mdl.nodes.size()) +
                 ", Elements: " + std::to_string(mdl.elems.size()) +
                 ", Parts: " + std::to_string(mdl.parts.size()) +
                 ", Materials: " + std::to_string(mdl.mats.size()));

    // ★없는 파트 번호면 멈춘다(2026-12-22 · 사용자 결정 「모두 멈춘다」 — 예전엔 그룹에 하나라도 있으면 없는 번호를 말없이 건너뛰고 rc 0)
    {
        std::vector<int> pids;
        for (const auto& g : cfg.groups) pids.insert(pids.end(), g.pids.begin(), g.pids.end());
        const std::string why = KooRemapper::ModelAssembler::missingPartsWhy("merge", pids, modelPathRun, nullptr);
        if (!why.empty()) { console.error(why); return 1; }
    }
    // ★한 파트가 두 묶음에 들면 멈춘다(2026-12-23) — 예전엔 두 묶음이 저마다 합쳐, 같은 자리에 겹친 두 파트를 rc 0 으로 냈다
    {
        std::map<int, std::set<size_t>> in;
        for (size_t g = 0; g < cfg.groups.size(); ++g) for (int pid : cfg.groups[g].pids) in[pid].insert(g + 1);
        std::string twice;
        for (const auto& [pid, gs] : in) {
            if (gs.size() < 2) continue;
            twice += (twice.empty() ? "PID " : " · PID ") + std::to_string(pid) + "(";
            for (size_t g : gs) twice += (g == *gs.begin() ? "" : ", ") + std::to_string(g);
            twice += " 번째)";
        }
        if (!twice.empty()) {
            console.error("merge: 한 파트가 여러 묶음에 들어 있다 — " + twice + ". 두 묶음이 저마다 합치면 같은 자리에 요소가 겹친다. 한 묶음으로 모으거나 "
                          "한쪽에서 빼십시오 — 출력 파일을 쓰지 않았습니다");
            return 1;
        }
    }

    // ★합칠 파트의 두께 셸 · 셸(2026-12-23) — 솔리드 리더는 `*ELEMENT_SOLID` 만 담아, 예전엔 pids 에 든 그 파트를 말없이 뺐다. 두께 셸은 assemble 의
    //   merge 처럼 육면체로 합치고, 셸은 두 면이 없어 아래에서 거절한다. 카드 경계는 정본 걸음이 정한다(COMPOSITE 의 층 줄까지)
    std::map<int, std::vector<int>> shellsOf;                 // PID → 셸 EID
    std::map<int, std::vector<size_t>> thickLines;            // 두께 셸 EID → 그 카드의 줄
    {
        std::set<int> want;
        for (const auto& g : cfg.groups) want.insert(g.pids.begin(), g.pids.end());
        KooRemapper::mergeshape::Tally clash;
        KooRemapper::forEachElementCard(mdl.rawLines, [&](const KooRemapper::ElementCardView& c) {
            mdl.maxElemId = std::max(mdl.maxElemId, c.eid);
            mdl.maxPartId = std::max(mdl.maxPartId, c.pid);
            if (!want.count(c.pid)) return;
            if (c.family == KooRemapper::ElemFamily::SHELL) shellsOf[c.pid].push_back(c.eid);
            if (c.family != KooRemapper::ElemFamily::TSHELL) return;
            if (mdl.elems.count(c.eid)) { clash.add(c.eid, c.pid); return; }
            mg_Elem e{c.eid, c.pid, {}};
            for (size_t k = 0; k < 8 && k < c.nodes.size(); ++k) e.nid[k] = c.nodes[k];
            e.variant = KooRemapper::gridVariantKeyword(*c.keyword);
            e.vkw = *c.keyword;
            mdl.elems[c.eid] = e;
            thickLines[c.eid] = *c.own;
        });
        if (clash.n > 0) {   // 요소 표가 번호 하나에 하나라 어느 쪽인지 가를 수 없다
            console.error("합칠 두께 셸 " + clash.text() + "의 번호가 솔리드에도 있다 — 번호를 겹치지 않게 고친 뒤 합치십시오. 출력 파일을 쓰지 않았습니다");
            return 1;
        }
    }

    // --- Phase 2: Process each merge group ---
    // 커서는 long long — 최대값이 정수 상한이면 `+ 1` 이 넘쳐 음수 MID 의 재질 카드를 냈다(2026-11-22). 끝 번호는 쓰기 전에 본다
    {   // 새 번호의 바닥 — 솔리드 · `*PART` 만이 아니라 덱의 모든 요소 족 · 모르는 재질 · 인클루드 안의 번호까지 본다(2026-12-23 · assemble 의 merge 와 같다).
        // 예전엔 셸 · 보 · 인클루드의 번호를 새 요소 · 파트 · 재질이 다시 냈다(rc 0)
        const auto incl = KooRemapper::include_closure::read(modelPathRun, mdl.rawLines);
        KooRemapper::ids::warnGaps(console, incl, "그 안의 요소·파트·섹션·재질 번호와 겹칠 수 있습니다");
        const auto rm = KooRemapper::include_closure::readerMax(mdl.rawLines, incl);
        KooRemapper::ids::warnUnsure(console, rm.unsure);
        mdl.maxElemId = std::max(mdl.maxElemId, rm.elem);
        mdl.maxPartId = std::max(mdl.maxPartId, rm.part);
        mdl.maxSecId = std::max(mdl.maxSecId, rm.partSection);
        mdl.maxMatId = std::max(mdl.maxMatId, rm.material);
        auto raise = [&mdl](const std::vector<std::string>& L) {
            mdl.maxElemId = std::max(mdl.maxElemId, KooRemapper::nonGridElementMaxId(L));
            mdl.maxPartId = std::max(mdl.maxPartId, KooRemapper::nonGridElementMaxPid(L));
            for (int pid : KooRemapper::ModelAssembler::partCardPids(L)) mdl.maxPartId = std::max(mdl.maxPartId, pid);
            mdl.maxSecId = std::max(mdl.maxSecId, KooRemapper::ModelAssembler::sectionIdTop(L));
            mdl.maxMatId = std::max(mdl.maxMatId, KooRemapper::matids::maxId(L));
        };
        raise(mdl.rawLines);
        for (const auto& f : incl.files) raise(f.lines);
    }
    long long newPid = (long long)mdl.maxPartId + 1;
    long long newMid = (long long)mdl.maxMatId + 1;
    long long newSecId = (long long)mdl.maxSecId + 1;
    long long newEid = (long long)mdl.maxElemId + 1;

    // Collect all elements to remove and new elements to add
    std::set<int> removeElemIds;
    std::set<int> mergePidSet; // All PIDs being merged (for filtering ELEMENT_SOLID)

    struct NewElem { int id, pid; int nid[8]; int vgrp = -1; };   // vgrp — 물려받은 변형(아래 inherited)의 차례
    std::vector<NewElem> newElems;
    struct Inherited { std::string kw; int fw = 8; std::vector<std::string> extra; };
    std::vector<Inherited> inherited;   // 그룹마다 — 부모가 모두 같은 변형이면 그 키워드 · 덧카드(2026-12-04)

    struct GroupResult {
        std::string name;
        int pid, mid, secid;
        mg_MatProps matProps;
        int nColumns;
        int nOrigElems;
    };
    std::vector<GroupResult> results;
    bool groupFailed = false;   // [ERROR] 를 찍은 그룹이 하나라도 있으면 출력을 쓰지 않고 rc=1

    for (size_t gi = 0; gi < cfg.groups.size(); gi++) {
        const auto& grp = cfg.groups[gi];
        std::string gname = grp.name.empty() ?
            ("Merged_Group_" + std::to_string(gi + 1)) : grp.name;

        console.info("\n--- Group: " + gname + " ---");

        // Collect elements for this group
        std::set<int> grpPids(grp.pids.begin(), grp.pids.end());
        std::vector<int> grpElemIds;
        for (auto& [eid, e] : mdl.elems) {
            if (grpPids.count(e.pid)) grpElemIds.push_back(eid);
        }

        if (grpElemIds.empty() && std::none_of(grpPids.begin(), grpPids.end(), [&](int p) { return shellsOf.count(p) > 0; })) {
            console.error("  No elements found for PIDs");
            if (!flat.active() && KooRemapper::include_scan::scanFile(cfg.modelPath).count > 0)
                console.info("  이 덱은 *INCLUDE 로 쪼개져 있다 — 그 파트가 인클루드 안에 있으면 `flatten_includes: true` 로 "
                             "펼쳐 한 덱으로 고친다");
            groupFailed = true;
            continue;
        }
        console.info("  Elements: " + std::to_string(grpElemIds.size()));
        // ★기둥으로 못 합치는 요소가 하나라도 있으면 그 그룹은 합치지 않는다(2026-12-23) — 예전엔 사면체 파트에서 뒤집힌 육면체를 내고 나머지를 말없이 남겼고,
        //   셸 · 두께 셸 파트는 읽지 않아 pids 에 있어도 말없이 뺐다. 두께 셸은 이제 assemble 의 merge 처럼 육면체로 합친다
        {
            KooRemapper::mergeshape::Tally odd;
            std::set<int> seen;
            for (int eid : grpElemIds) {
                const mg_Elem& e = mdl.elems[eid];
                seen.insert(e.pid);
                int lo[4], hi[4];
                mg_getStackFaces(e, mdl.nodes, cfg.dir, lo, hi);
                if (e.ten || !KooRemapper::mergeshape::stackable(lo, hi)) odd.add(eid, e.pid);
            }
            std::string idle;
            for (int pid : grpPids) {
                const auto sh = shellsOf.find(pid);
                if (sh != shellsOf.end()) { for (int eid : sh->second) odd.add(eid, pid); }
                else if (!seen.count(pid)) idle += (idle.empty() ? "" : ", ") + std::to_string(pid);
            }
            if (!idle.empty()) console.warning("merge: PID " + idle + " 에는 이 단계가 바꿀 요소(셸 · 솔리드)가 없다 — 그 파트는 그대로 둔다");
            if (odd.n > 0) {
                console.error("  merge: " + KooRemapper::mergeshape::shapeWhy(odd, dirName[cfg.dir]));
                groupFailed = true;
                continue;
            }
        }
        // ★옵션 변형 요소(`*ELEMENT_SOLID_ORTHO` · `_DOF` …)는 합친 요소에 덧카드(ORTHO 재질 방향 · DOF 스칼라 절점)를 물려줄 규칙이
        //   아직 없다 — 그 그룹은 합치지 않는다(rc 1 · 출력 없음 · assemble 의 merge 와 같다 · D17 2026-12-04). 예전엔 맨 솔리드로 다시 써
        //   방향 카드가 말없이 사라졌다
        // ★부모가 모두 같은 변형(키워드 · 칸 폭 · 덧카드 원문)이면 합친 요소가 물려받는다(2026-12-04 · δ6a 설계 「권고대로 모두」 — assemble 의
        //   merge 와 같은 규칙 · ModelAssembler::uniformVariantParent). 솔리드 변형만 · 절점 수 옵션(2차)은 아니다 · 변환 옵션은 육면체 것만.
        //   ORTHO 는 D 가 영벡터(A1 = BETA 각)여도 덧카드 원문 그대로 물려준다(2026-12-05 · 사용자 결정 「둘 다 물려준다」 — 그 전엔 rc 1)
        int grpVariant = -1;
        {
            size_t nv = 0, plain = 0;
            int firstV = 0;
            std::string why;
            for (int eid : grpElemIds) {
                const mg_Elem& e = mdl.elems[eid];
                if (!e.variant) { ++plain; continue; }
                if (!nv++) { firstV = eid; continue; }
                const mg_Elem& r = mdl.elems[firstV];
                if (e.vkw != r.vkw || e.vfw != r.vfw) why = "부모의 키워드가 하나가 아니다";
                else if (e.extra != r.extra && why.empty()) why = "부모마다 덧카드가 다르다(ORTHO 의 A · D · DOF 의 NS …)";
            }
            if (nv > 0 && why.empty()) {
                const mg_Elem& r = mdl.elems[firstV];
                const KooRemapper::ElementKeywordInfo vi = KooRemapper::parseElementKeyword(r.vkw);
                if (plain > 0) why = r.vkw + " 요소 " + std::to_string(nv) + " 개가 맨 요소 " + std::to_string(plain) + " 개와 섞였다";
                else if (vi.family != KooRemapper::ElemFamily::SOLID || vi.optionNodes > 0) why = r.vkw + " — 2차 · 셸 변형은 합친 요소에 물려주지 않는다";
                else if (vi.conversion && ("_" + r.vkw + "_").find("_TET4TOTET10_") != std::string::npos) why = r.vkw + " — 합친 요소는 육면체다";
            }
            if (nv > 0 && !why.empty()) {
                console.error("  옵션 변형 요소 " + std::to_string(nv) + "개(첫 EID " + std::to_string(firstV) + ")를 합친 요소에 물려줄 수 없다 — " + why +
                              "(부모가 모두 같은 키워드 · 덧카드일 때만 물려준다 · 2026-12-04)");
                groupFailed = true;
                continue;
            }
            if (nv > 0) {
                const mg_Elem& r = mdl.elems[firstV];
                inherited.push_back({r.vkw, r.vfw, r.extra});
                grpVariant = static_cast<int>(inherited.size()) - 1;
            }
        }

        for (int pid : grp.pids) mergePidSet.insert(pid);

        // Build columns
        auto columns = mg_buildColumns(grpElemIds, mdl.elems, mdl.nodes, cfg.dir);
        console.info("  Columns detected: " + std::to_string(columns.size()));

        if (columns.empty()) {
            console.error("  No columns detected — skipping");
            groupFailed = true;
            continue;
        }

        {
            KooRemapper::mergeshape::Tally left;   // 기둥에 안 든 요소 — 예전엔 옛 PID 에 말없이 남았다
            std::set<int> in;
            for (const auto& col : columns) in.insert(col.begin(), col.end());
            for (int eid : grpElemIds) if (!in.count(eid)) left.add(eid, mdl.elems[eid].pid);
            if (left.n > 0) {
                console.error("  merge: " + KooRemapper::mergeshape::leftWhy(left));
                groupFailed = true;
                continue;
            }
        }

        auto gc = [&](int nid, int d) -> double {
            auto it = mdl.nodes.find(nid);
            if (it == mdl.nodes.end()) return 0.0;
            if (d == 0) return it->second.x;
            if (d == 1) return it->second.y;
            return it->second.z;
        };

        // Compute volume fractions per material — 요소의 부피로 센다(예전엔 요소 수 — 두께 1 : 9 의 두 층을 반반으로 섞었다 · 2026-12-23)
        std::map<int, double> midVolume; // mid → 그 재질 요소의 부피 합
        std::set<int> noPart;        // *PART 카드를 못 읽은 PID — 재질을 모르니 빼고 세면 체적분율이 틀린다
        double totalInGroup = 0, mergedVolume = 0;
        for (auto& col : columns) {
            for (int eid : col) {
                auto it = mdl.elems.find(eid);
                if (it == mdl.elems.end()) continue;
                int pid = it->second.pid;
                auto pit = mdl.parts.find(pid);
                if (pit == mdl.parts.end()) { noPart.insert(pid); continue; }
                KooRemapper::mergeshape::Cell c;
                mg_getStackFaces(it->second, mdl.nodes, cfg.dir, c.lo.data(), c.hi.data());
                const double v = KooRemapper::mergeshape::cellVolume(c, gc);
                midVolume[pit->second.mid] += v;
                totalInGroup += v;
            }
        }

        std::vector<std::pair<mg_MatProps, double>> matsWithFrac;
        bool matMissing = false;
        for (int pid : noPart) {   // 예전엔 말없이 뺐다 — 남은 재질만으로(하나도 없으면 E 0 으로) 균질화한 덱이 rc 0 이었다(2026-12-22)
            console.error("  PID " + std::to_string(pid) + " 의 *PART 카드가 이 덱에 없다 — 재질(MID)을 알 수 없어 균질화할 수 없다"
                          "(인클루드 안에 있으면 `flatten_includes: true`)");
            groupFailed = true;
            matMissing = true;
        }
        for (auto& [mid, vol] : midVolume) {
            double vf = totalInGroup > 0 ? vol / totalInGroup : 0;
            auto mit = mdl.mats.find(mid);
            if (mit == mdl.mats.end()) {
                auto uit = mdl.unknownMats.find(mid);
                if (uit != mdl.unknownMats.end()) {
                    // 'DB 에 없다' 가 아니라 '이 키워드를 merge 재질 파서가 모른다' 가 진짜 이유다
                    console.error("  MID " + std::to_string(mid) + ": " + uit->second +
                                  " is not understood by the merge material parser "
                                  "(supported: *MAT_ELASTIC, *MAT_PIECEWISE_LINEAR_PLASTICITY/024, "
                                  "*MAT_GENERAL_VISCOELASTIC/076, *MAT_RIGID/020)");
                } else {
                    console.error("  MID " + std::to_string(mid) + " not found in material DB");
                }
                groupFailed = true;   // 빠진 재질을 빼고 균질화하면 체적분율이 틀린다
                matMissing = true;
                continue;
            }
            matsWithFrac.push_back({mit->second, vf});
            console.info("  MID " + std::to_string(mid) + " (" + mit->second.type +
                         "): E=" + std::to_string(mit->second.E) +
                         " nu=" + std::to_string(mit->second.nu) +
                         " rho=" + std::to_string(mit->second.rho) +
                         " vf=" + std::to_string(vf));
        }

        // 재질이 빠진 그룹은 체적분율이 틀어져 있다 — 성공한 것처럼 보이는 Homogenized 요약을
        // 찍지 않고 넘어간다(어차피 아래에서 출력 없이 rc=1 로 끝난다)
        if (matMissing) {
            console.error("  Skipping homogenization for this group");
            continue;
        }

        // Homogenize
        mg_MatProps hom = mg_homogenize(matsWithFrac, cfg.method, console);
        console.info("  Homogenized: E=" + std::to_string(hom.E) +
                     " nu=" + std::to_string(hom.nu) +
                     " rho=" + std::to_string(hom.rho));
        if (hom.hasCte)
            console.info("  CTE=" + std::to_string(hom.cte));

        // Create merged elements
        int grpPidNew = (int)newPid++;
        int grpMidNew = (int)newMid++;
        int grpSecNew = (int)newSecId++;

        KooRemapper::mergeshape::Tally inverted;
        int nLayers = std::max(1, grp.layers);
        for (auto& col : columns) {
            // Mark all elements in column for removal
            for (int eid : col) removeElemIds.insert(eid);

            if (col.empty()) continue;

            int colSize = (int)col.size();
            int actualLayers = std::min(nLayers, colSize);

            for (int L = 0; L < actualLayers; L++) {
                int start = (int)((long long)L * colSize / actualLayers);
                int end   = (int)((long long)(L+1) * colSize / actualLayers);
                if (start >= end) continue;

                auto botIt = mdl.elems.find(col[start]);
                auto topIt = mdl.elems.find(col[end - 1]);
                if (botIt == mdl.elems.end() || topIt == mdl.elems.end()) continue;

                std::vector<KooRemapper::mergeshape::Cell> cells(static_cast<size_t>(end - start));
                for (int k = start; k < end; k++) {
                    auto& c = cells[static_cast<size_t>(k - start)];
                    mg_getStackFaces(mdl.elems.at(col[k]), mdl.nodes, cfg.dir, c.lo.data(), c.hi.data());
                }
                NewElem ne;
                ne.id = (int)newEid++;
                ne.pid = grpPidNew;
                if (!KooRemapper::mergeshape::columnHex(cells, cfg.dir, gc, ne.nid, mergedVolume)) inverted.add(col[start], botIt->second.pid);
                ne.vgrp = grpVariant;
                newElems.push_back(ne);
            }
        }
        if (inverted.n > 0) {
            console.error("  merge: " + KooRemapper::mergeshape::invertedWhy(inverted));
            groupFailed = true;
            continue;
        }

        console.info("  " + KooRemapper::mergeshape::volumeText(totalInGroup, mergedVolume));
        if (const std::string w = KooRemapper::mergeshape::volumeWhy(totalInGroup, mergedVolume); !w.empty()) console.warning("merge: " + w);

        results.push_back({gname, grpPidNew, grpMidNew, grpSecNew,
                           hom, (int)columns.size(), (int)grpElemIds.size()});
    }

    // ★정수 상한 — 새 파트 · 재질 · 섹션 · 요소 번호의 끝이 2147483647 을 넘으면 쓰지 않는다(예전엔 음수 번호가 실린 덱을 썼다)
    {
        const std::pair<const char*, long long> last[] = {{"파트 번호", newPid - 1}, {"재질 번호", newMid - 1},
                                                          {"섹션 번호", newSecId - 1}, {"요소 번호", newEid - 1}};
        for (const auto& [what, v] : last) {
            if (v <= std::numeric_limits<int>::max()) continue;
            console.error("[merge] " + KooRemapper::ids::limitWhy(what, v) + " — 출력 파일을 쓰지 않았습니다");
            return 1;
        }
    }
    // --- Phase 3: Write output ---
    if (groupFailed) {
        console.error("Merge failed — no output written: " + cfg.outputPath);
        return 1;
    }

    // ★지울 절점 = 지운 요소가 쓰던 절점 가운데 남는 요소가 쓰지 않는 것(2026-12-22 검토). 남는 보 · 이산 · 안전띠도 센다 — assemble 의 merge 는
    //   솔리드 · 셸만 보고 지운 뒤 그 요소 줄을 rc 1 로 적는다(그 셋에서는 두 길의 답이 다르다). 예전엔 요소가 안 쓰는 모든 절점을 지워, 합치는 파트와 무관한 낱 절점(하중 점 · 센서 · 볼트 축)이 rc 0 으로 사라졌다
    std::set<int> deadNodes;
    // Build set of nodes still in use (remaining + new elements) for orphan removal
    std::set<int> usedNodeIds;
    for (auto& [eid, el] : mdl.elems) {
        if (removeElemIds.count(eid)) continue;
        for (int j = 0; j < 8; j++) usedNodeIds.insert(el.nid[j]);
    }
    for (auto& ne : newElems) {
        for (int j = 0; j < 8; j++) usedNodeIds.insert(ne.nid[j]);
    }
    // ★절점을 쓰는 다른 요소도 센다(2026-12-04 · 사용자 결정 「COMPOSITE 를 아는 걸음 전부」) — 이 op 이 읽는 것은 솔리드의 코너뿐이라 예전엔
    //   셸 · 두께 셸 · COMPOSITE · 보 … 의 절점과 2차 솔리드의 중간절점을 「고아」 로 지워, 그 요소가 없는 절점을 가리키는 덱을 rc 0 으로
    //   냈다. 격자 족은 정본 걸음(`forEachElementCard` — 공용 리더의 카드 자리 · 지울 솔리드만 뺀다), 격자 밖 족은 격자 밖 걸음, 줄 수를
    //   모르는 블록은 그 줄의 정수 전부(넉넉히 남긴다)
    {
        auto harvest = [&usedNodeIds](const std::string& l) {
            std::istringstream is(l);
            for (std::string t; is >> t;) {
                if (t.find_first_not_of("0123456789") != std::string::npos) continue;
                try { usedNodeIds.insert(std::stoi(t)); } catch (...) {}
            }
        };
        KooRemapper::forEachElementCard(mdl.rawLines,
            [&](const KooRemapper::ElementCardView& c) {
                const bool removed = removeElemIds.count(c.eid) &&
                                     (c.family == KooRemapper::ElemFamily::SOLID || (c.family == KooRemapper::ElemFamily::TSHELL && thickLines.count(c.eid)));
                for (int n : c.nodes) (removed ? deadNodes : usedNodeIds).insert(n);
            },
            [&](size_t i, const std::string&) { harvest(mdl.rawLines[i]); });
        KooRemapper::forEachNonGridElementCard(mdl.rawLines, [&](const KooRemapper::NonGridElementCard& c) {
            for (int n : c.nodes) usedNodeIds.insert(n);
            if (!c.known) harvest(mdl.rawLines[c.line]);
        });
        for (auto it = deadNodes.begin(); it != deadNodes.end();)
            it = usedNodeIds.count(*it) || !mdl.nodes.count(*it) ? deadNodes.erase(it) : std::next(it);
    }

    // 합쳐진 원 파트는 요소가 0 개인 빈 파트로 남는다 — 그것을 가리키던 세트·접촉·이력 카드가
    // 매달린 채 해석까지 조용히 통과한다. assemble 의 merge 와 **같은 코드**로 옮길 수 있는 것은
    // 옮기고(세트 구성원·비-tied 접촉을 합친 PID 로), 못 옮긴 것은 덱 머리 블록과 콘솔로 알린다.
    // 옮기지 못한 자리가 남으면 rc=1 (pid_refs: warn 이면 같은 보고를 하고 rc=0).
    // ★출력 파일을 열기 전에 한다(2026-12-03 D18) — `--strict-no-write` 면 못 옮긴 자리가 남을 때 아무것도 쓰지 않는다.
    //   콘솔 말은 예전 자리(출력 파일을 연 뒤)에서 낸다 — 플래그가 없으면 화면이 예전과 같다
    std::string pidRefBlock;
    std::vector<std::string> pidRefAddedBlocks;
    std::vector<std::string> pidRefLines;
    bool pidRefOk = true;
    {
        std::set<int> deadPids;
        for (const auto& grp : cfg.groups) {
            for (int pid : grp.pids) {
                bool anyLeft = false;
                for (const auto& [eid, el] : mdl.elems) {
                    if (el.pid == pid && removeElemIds.count(eid) == 0) { anyLeft = true; break; }
                }
                if (!anyLeft) deadPids.insert(pid);
            }
        }
        std::set<int> deadEids(removeElemIds.begin(), removeElemIds.end());
        std::vector<int> newPids;
        for (const auto& gr : results) newPids.push_back(gr.pid);

        KooRemapper::ModelAssembler ma;
        ma.setStrictNoWrite(cfg.strictNoWrite);   // 콘솔 말이 「덱은 씁니다」 대신 「쓰지 않습니다」 가 되게
        pidRefOk = ma.processDeadReferences(
            mdl.rawLines, deadPids, deadEids, deadNodes, newPids, "merge",
            (cfg.pidRefs == KooRemapper::PidRefPolicy::WARN) ? "warn" : "strict",
            pidRefAddedBlocks, pidRefBlock, pidRefLines);
    }

    if (!pidRefOk && cfg.strictNoWrite) {
        for (const auto& ln : pidRefLines) console.info(ln);
        std::istringstream bs(pidRefBlock);
        for (std::string bl; std::getline(bs, bl);) console.println(bl);
        console.error("[merge] --strict-no-write — 합친 파트를 가리키던 자리를 다 옮기지 못해 덱을 쓰지 않았습니다: " + cfg.outputPath +
                      " (목록은 위 $ KOOREMAPPER-PIDREF 줄 · 덱을 쓰고 rc 1 로 끝내려면 플래그를 빼고, 알고도 넘기려면 pid_refs: warn)");
        return 1;
    }

    console.info("\nWriting output: " + cfg.outputPath);

    // 원본 덱의 개행을 따른다 — 안 그러면 원본 줄만 CRLF 로 남고 새 줄이 LF 가 되어 갈린다.
    KooRemapper::DeckWriter outf_w(cfg.outputPath,
                                   KooRemapper::deck_newline::detect(cfg.modelPath));
    std::ostream& outf = outf_w.stream();
    if (!outf_w.ok()) {
        console.error("Cannot open output: " + cfg.outputPath);
        return 1;
    }
    for (const auto& ln : pidRefLines) console.info(ln);


    // Copy raw lines, filtering removed elements and orphan nodes
    bool inElemBlock = false;
    bool inNodeBlock = false;
    bool atEnd = false;
    // ★지울 요소는 **카드 단위로** 지운다 — 읽을 때와 같은 정본(`cardFields`·`elementCardSpan`)으로 경계를
    //   정한다. 예전에는 줄마다 공백 토큰 첫 칸을 EID 로 봐서, 2줄 카드면 머리 줄만 지우고 절점 줄을 남겼다
    //   (그 줄의 첫 칸 N1 이 우연히 지울 EID 와 같으면 **엉뚱한 줄**을 지웠다).
    const int cpDeckFw = KooRemapper::deckFieldWidth(mdl.rawLines);
    int cpKwFw = cpDeckFw, cpRemaining = 0;
    bool cpDrop = false;
    KooRemapper::ElementKeywordInfo cpInfo;

    std::set<size_t> thickDrop;   // 합친 두께 셸의 카드 줄
    for (const auto& [eid, at] : thickLines) if (removeElemIds.count(eid)) thickDrop.insert(at.begin(), at.end());

    for (auto& rawLine : mdl.rawLines) {
        if (thickDrop.count(static_cast<size_t>(&rawLine - mdl.rawLines.data()))) continue;
        std::string up = mg_toUpper(mg_trim(rawLine));

        if (!rawLine.empty() && rawLine[0] == '*') {
            inElemBlock = (up.find("*ELEMENT_SOLID") == 0);
            inNodeBlock = (up.find("*NODE") == 0 && up.find("*NODE_") == std::string::npos);
            cpRemaining = 0;
            cpDrop = false;
            cpKwFw = KooRemapper::keywordFieldWidth(mg_trim(rawLine), cpDeckFw);
            if (inElemBlock) cpInfo = KooRemapper::parseElementKeyword(mg_trim(rawLine));
            if (up == "*END") {
                atEnd = true;
                break;
            }
        }

        if (inElemBlock && !rawLine.empty() && rawLine[0] != '*' && rawLine[0] != '$' &&
            !mg_trim(rawLine).empty()) {
            if (cpRemaining == 0) {
                std::string raw = rawLine;
                if (!raw.empty() && raw.back() == '\r') raw.pop_back();
                const auto c1 = KooRemapper::deckscan::cardFields(raw, cpKwFw);
                cpRemaining = KooRemapper::elementCardSpan(cpInfo, c1, mdl.solidNodes(c1)).lines;
                cpDrop = removeElemIds.count(KooRemapper::deckscan::fieldInt(c1, 0)) > 0;
            }
            --cpRemaining;
            if (cpDrop) continue;
        }

        if (inNodeBlock && !rawLine.empty() && rawLine[0] != '*' && rawLine[0] != '$') {
            int nid = 0;
            double xyz[3];
            if (mg_nodeLine(rawLine, cpKwFw, nid, xyz) && deadNodes.count(nid)) continue; // orphan node
        }

        outf << rawLine << "\n";
        // *KEYWORD 는 덱의 첫 키워드다 — 그 바로 뒤에 참조 보고 블록을 넣는다(assemble 과 같은 자리)
        // ⚠ 옵션이 붙은 `*KEYWORD I10=Y` 도 그 카드다 — 예전 `up == "*KEYWORD"` 는 그것을 못 찾고 맨 끝에 붙였다.
        if (!pidRefBlock.empty() && KooRemapper::deckscan::isKeywordLine(rawLine) && up.rfind("*KEYWORD", 0) == 0) {   // 1열 규칙(J5-a · 2026-12-05) — 들여 쓴 「  *KEYWORD…」 글 뒤가 아니다
            outf << pidRefBlock;
            pidRefBlock.clear();
        }
    }
    if (!pidRefBlock.empty()) { outf << pidRefBlock; pidRefBlock.clear(); }   // *KEYWORD 가 없는 덱

    // Append new material, section, part, and elements for each group
    // 표준 폭(10 칸)으로 지어 LONG=Y 덱이면 20 칸으로 넓힌다 — 예전엔 LONG 덱에 10 칸 카드를 끼웠다(2026-11-22)
    std::ostringstream gen;
    for (auto& gr : results) {
        gen << "$\n";
        gen << "$ === Merged: " << gr.name << " ===\n";
        gen << "$\n";

        // MAT_ELASTIC
        gen << "*MAT_ELASTIC_TITLE\n";
        gen << gr.name << "\n";
        char buf[256];
        // LS-DYNA 10-char fixed fields: MID, RO, E, PR
        snprintf(buf, sizeof(buf), "%10d%10.3E%s%s       0.0       0.0       0.0",   // 섞은 값 — kg-m-s 의 E 2.1e11 은 열네 자, GPa 의 0.02 는 0.0 이었다
                 gr.mid, gr.matProps.rho, kw_realNear(gr.matProps.E, "%10.1f").c_str(), kw_realNear(gr.matProps.nu, "%10.4f").c_str());
        gen << "$#     mid        ro         e        pr        da        db  not used\n";
        gen << buf << "\n";

        // CTE if present
        if (gr.matProps.hasCte) {
            gen << "*MAT_ADD_THERMAL_EXPANSION_TITLE\n";
            gen << gr.name << "_CTE\n";
            snprintf(buf, sizeof(buf), "%10d%10d%10.3E",
                     gr.mid, 0, 1.0);
            gen << "$#     pid      lcid      mult\n";
            gen << buf << "\n";
            snprintf(buf, sizeof(buf), "%10.3E", gr.matProps.cte);
            gen << "$#                                   alpha\n";
            gen << buf << "\n";
        }

        // SECTION_SOLID
        gen << "*SECTION_SOLID\n";
        snprintf(buf, sizeof(buf), "%10d%10d", gr.secid, 1);
        gen << "$#   secid    elform\n";
        gen << buf << "\n";

        // PART
        gen << "*PART\n";
        gen << gr.name << "\n";
        snprintf(buf, sizeof(buf), "%10d%10d%10d", gr.pid, gr.secid, gr.mid);
        gen << buf << "\n";
    }
    {
        std::vector<std::string> gl;
        for (std::istringstream gs(gen.str()); std::getline(gs, gl.emplace_back());) {}
        gl.pop_back();
        KooRemapper::widenGeneratedCards(gl, cpDeckFw);
        for (const auto& x : gl) outf << x << "\n";
    }

    // New elements
    if (!newElems.empty()) {
        outf << "$\n";
        outf << "$ === Merged Elements ===\n";
        outf << "$\n";
        outf << "*ELEMENT_SOLID\n";
        // 새 요소를 **이 덱의 칸 폭**으로 쓴다(정본 `deckFieldWidth`). 예전에는 `%8d` 로 박혀 있어 i10 덱에
        // 8칸 요소를 끼웠다(i10 폭 훑기 실측). 원본 줄은 위에서 그대로 베끼므로 폭이 이미 맞다.
        const int mgFw = KooRemapper::deckFieldWidth(mdl.rawLines);
        for (auto& ne : newElems) {
            if (ne.vgrp >= 0) continue;   // 물려받은 변형은 아래 제 블록에
            char buf2[256];
            snprintf(buf2, sizeof(buf2), "%*d%*d%*d%*d%*d%*d%*d%*d%*d%*d",
                     mgFw, ne.id, mgFw, ne.pid,
                     mgFw, ne.nid[0], mgFw, ne.nid[1], mgFw, ne.nid[2], mgFw, ne.nid[3],
                     mgFw, ne.nid[4], mgFw, ne.nid[5], mgFw, ne.nid[6], mgFw, ne.nid[7]);
            outf << buf2 << "\n";
        }
        // 물려받은 변형(그룹마다 — 위 ★) — 그 블록 키워드에 두 줄 꼴(EID PID / N1-N8) + 덧카드 원문
        for (size_t g = 0; g < inherited.size(); ++g) {
            const Inherited& iv = inherited[g];
            outf << iv.kw;
            if (iv.fw != mgFw) outf << (iv.fw >= 20 ? " +" : iv.fw == 10 ? " %" : " -");
            outf << "\n";
            for (auto& ne : newElems) {
                if (ne.vgrp != static_cast<int>(g)) continue;
                char c1[64];
                snprintf(c1, sizeof(c1), "%*d%*d", iv.fw, ne.id, iv.fw, ne.pid);
                outf << c1 << "\n";
                for (int k = 0; k < 8; ++k) { snprintf(c1, sizeof(c1), "%*d", iv.fw, ne.nid[k]); outf << c1; }
                outf << "\n";
                for (const auto& x : iv.extra) outf << x << "\n";
            }
        }
    }

    {
        std::vector<std::string> bl;   // 죽은 참조 옮기기가 지은 새 세트(표준 폭) — LONG 덱이면 넓힌다
        for (const auto& blk : pidRefAddedBlocks) {
            for (std::istringstream bs(blk); std::getline(bs, bl.emplace_back());) {}
            bl.pop_back();
        }
        KooRemapper::widenGeneratedCards(bl, cpDeckFw);
        for (const auto& x : bl) outf << x << "\n";
    }

    outf << "*END\n";
    outf_w.close();

    // Summary
    console.info("\nSummary:");
    for (auto& gr : results) {
        console.info("  " + gr.name + ": " + std::to_string(gr.nOrigElems) +
                     " elems → " + std::to_string(gr.nColumns) +
                     " merged (PID=" + std::to_string(gr.pid) +
                     ", MID=" + std::to_string(gr.mid) + ")");
        char sb[128];
        snprintf(sb, sizeof(sb), "    E=%.1f  nu=%.4f  rho=%.4E",
                 gr.matProps.E, gr.matProps.nu, gr.matProps.rho);
        console.info(sb);
        if (gr.matProps.hasCte) {
            snprintf(sb, sizeof(sb), "    CTE=%.4E", gr.matProps.cte);
            console.info(sb);
        }
    }

    // 옮기지 못한 참조가 남았으면 덱은 쓰되 rc=1 로 끝낸다 — 체인이 조용히 솔버까지 가지 않게(assemble 과 같다).
    // 플랫폼 워커는 stdout 마지막 줄들로 오류 요약을 만든다 — 마지막에 [ERROR] 한 줄을 남긴다.
    if (!pidRefOk) {
        console.error("[merge] 합친 파트를 가리키던 자리를 다 옮기지 못했습니다 — 덱은 썼습니다: " +
                      cfg.outputPath + " (덱 머리의 $ KOOREMAPPER-PIDREF 블록을 보세요."
                      " 알고도 넘기려면 pid_refs: warn)");
        return 1;
    }
    return 0;
}
