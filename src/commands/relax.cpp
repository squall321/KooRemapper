#include "parser/DeckWriter.h"
#include "parser/OutputGuard.h"   // 쓸 파일이 읽는 파일을 덮는지(2026-11-07)
#include "parser/IncludeClosure.h"   // unreadCardWarning — 읽지 않은 인클루드를 말한다([85])
#include "relax.h"
#include "dr_curves.h"   // readDrCards — 이완을 꺼 둔 덱(IDRFLG -999) · 지운 뒤에 남는 이완
#include "kw_util.h"
#include "cli/ConsoleOutput.h"
#include "util/MidNodeOrder.h"   // 옛 차례 10 절점 사면체 경고
#include "util/YamlComment.h"
#include "util/YamlUnknownKey.h"   // 모르는 키 경고 한 줄(D12)

#include <string>
#include <set>
#include <vector>
#include <fstream>
#include <sstream>
#include <cstdio>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/relax]]

using KooRemapper::ConsoleOutput;

// 값을 감싼 따옴표를 푼다 — 공통 규칙(util/YamlComment.h · 큰따옴표 안 이스케이프 \uXXXX 도 · 작은따옴표 안 '' 는 ' 하나).
//   예전엔 바깥 따옴표만 벗겨 pyKooCAE 가 비 ASCII 경로를 큰따옴표 "\uD55C…" 로 쓰면 그 글자 그대로인 파일을 찾았다(2026-12-03)
static std::string relax_stripQuotes(const std::string& s) {
    return KooRemapper::yamlDecodeQuotedScalar(s);
}

// ---------------------------------------------------------------------------
// relax_generateCards — also called from assemble command
// ---------------------------------------------------------------------------

std::string relax_generateCards(int level, const std::string& mode,
    double drterm, double nrcyckOvr, double drtolOvr, double drfctrOvr,
    double tssfdrOvr, int irelalOvr, double edttlOvr, bool d3drlf)
{
    // Level presets: NRCYCK, DRTOL, DRFCTR, TSSFDR, IRELAL, EDTTL
    struct LP { int nrcyck; double drtol, drfctr, tssfdr; int irelal; double edttl; };
    static const LP lv[5] = {
        { 500, 0.010,  0.990, 0.95, 0, 0.04  },  // 1: fast
        { 250, 0.001,  0.995, 0.90, 0, 0.04  },  // 2: standard
        { 100, 0.001,  0.998, 0.80, 0, 0.04  },  // 3: stable
        {  50, 1e-4,   0.999, 0.67, 1, 0.01  },  // 4: conservative
        {  25, 1e-5,   0.999, 0.50, 1, 0.001 },  // 5: max
    };
    int li = level - 1;
    int    nrcyck = (nrcyckOvr > 0) ? (int)nrcyckOvr : lv[li].nrcyck;
    double drtol  = (drtolOvr  > 0) ? drtolOvr       : lv[li].drtol;
    double drfctr = (drfctrOvr > 0) ? drfctrOvr      : lv[li].drfctr;
    double tssfdr = (tssfdrOvr > 0) ? tssfdrOvr      : lv[li].tssfdr;
    int    irelal = (irelalOvr >= 0)? irelalOvr      : lv[li].irelal;
    double edttl  = (edttlOvr  > 0) ? edttlOvr       : lv[li].edttl;
    int    idrflg = (mode == "implicit") ? 5 : 1;

    std::ostringstream ss;
    ss << "*CONTROL_DYNAMIC_RELAXATION\n";
    ss << "$#  nrcyck    drtol   drfctr   drterm   tssfdr   irelal    edttl    idrflg\n";
    // 고정 소수 여섯 자리는 1e-7 을 0 으로 만든다 — 이 카드의 0 은 기본값(DRTOL 0.001 · EDTTL 0.04)이다(2026-12-23)
    auto cell = [](double v) { return kw_realKeep(v, "%10.6f"); };
    char buf[128];
    snprintf(buf, sizeof(buf), "%10d%s%s%s%s%10d%s%10d",
             nrcyck, cell(drtol).c_str(), cell(drfctr).c_str(), kw_realKeep(drterm, "%10g").c_str(), cell(tssfdr).c_str(), irelal, cell(edttl).c_str(), idrflg);
    ss << buf << "\n";

    if (d3drlf) {
        ss << "*DATABASE_BINARY_D3DRLF\n";
        ss << "$#      dt      lcid\n";
        ss << " 1.000e-03         0\n";
    }

    // mode=implicit: add CONTROL_IMPLICIT_GENERAL + SOLUTION for IDRFLG=5
    // IMFLAG 0 — 이완(음해법 예하중) 뒤의 본 해석은 양해법이다(Vol_I *CONTROL_DYNAMIC_RELAXATION Remark 6 「IDRFLG 5 · IMFLAG 0」). 예전엔 1 이라 본 해석까지
    // 음해법으로 돌았다(2026-12-23)
    if (mode == "implicit") {
        ss << "*CONTROL_IMPLICIT_GENERAL\n";
        ss << "$#  imflag       dt0    imform      nsbs       igs     cnstn      form    zero_v\n";
        ss << "         0       1.0         2         1         2         0         0         0\n";
        ss << "*CONTROL_IMPLICIT_SOLUTION\n";
        ss << "$#  nsolvr    ilimit    maxref     dctol     ectol     rctol     lstol    abstol\n";
        ss << "        12        11        15  0.001000  0.010000 1.000E+10  0.900000       0.0\n";   // 10 칸 여덟 — 예전엔 DCTOL 부터 9 칸이었다(2026-12-23)
    }

    return ss.str();
}

// ---------------------------------------------------------------------------
// runRelax
// ---------------------------------------------------------------------------

int runRelax(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("relax", tabLine));
            return 1;
        }
    }
    // 1. Parse YAML
    KooRemapper::YamlIn f(yamlFile);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + yamlFile) : f.error()); return 1; }
    KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다

    std::string configDir;
    size_t lastSlash = yamlFile.find_last_of("/\\");
    if (lastSlash != std::string::npos) configDir = yamlFile.substr(0, lastSlash);

    std::string modelFile, outputFile;
    std::string mode = "explicit";
    int level = 2;
    double drterm = 0.0;
    double endtimeYaml = -1.0;
    double nrcyckOvr = -1, drtolOvr = -1, drfctrOvr = -1, tssfdrOvr = -1, edttlOvr = -1;
    int irelalOvr = -1;
    bool d3drlf = true;
    bool fixShellElform = false;
    bool stripMode = false;
    // D12(2026-12-03) — 아는 키 표(아래 분기가 읽는 그대로). 모르는 키는 경고 한 줄 · rc 그대로
    KooRemapper::YamlKeyGuard keyGuard("relax", {"model", "output", "mode", "level", "drterm", "endtime", "nrcyck", "drtol",
        "drfctr", "tssfdr", "irelal", "edttl", "d3drlf", "fix_shell_elform", "strip"});
    static const std::set<std::string> kNotNegative = {"endtime", "nrcyck", "drtol", "drfctr", "tssfdr", "irelal", "edttl"};
    std::string negatives;   // 음수를 적은 칸 — 아래에서 쓰지 않는다

    std::string line;
    while (std::getline(f, line)) {
        std::string tr = kw_trim(line);
        if (tr.empty() || tr[0] == '#') continue;
        size_t cp = tr.find(':');
        if (cp == std::string::npos) continue;
        std::string key = kw_trim(tr.substr(0, cp));
        if (auto m = keyGuard.check(key); !m.empty()) console.warning(m);   // D12
        // 예전엔 find('#') 로 따옴표 안 # 까지 잘랐고 따옴표도 떼지 않았다 (mode: "explicit" → 오류)
        std::string val = relax_stripQuotes(kw_trim(KooRemapper::yamlStripComment(tr.substr(cp + 1))));
        // 수 칸은 값 전체가 수일 때만 받는다(사용자 결정 Q3 · U4 — 못 읽으면 「<키> 를 수로 읽지 못했다」 rc 1). 예전엔 둘레의 말없는
        //   catch(...) 가 못 읽은 값을 버리고 std::stoi · std::stod 가 앞머리 수만 읽었다(「1,5」 → 1 · rc 0). 빈 값은 글 · 참거짓 칸에서만
        //   「안 준 것」 이고 수 칸의 빈 값(`level:`)은 rc 1 이다(2026-12-13 결정 「사람이 손으로 쓴 YAML 의 key:(값 빠뜨림)는 rc 1」).
        //   nrcyck 는 쓰기 전에 정수로 자르는 칸이라 정수 칸으로 읽는다(예전엔 「250.5」 를 250 으로 잘랐다)
        if (val.empty() && (key == "model" || key == "output" || key == "mode" || key == "d3drlf" || key == "fix_shell_elform" ||
                            key == "strip")) continue;
        if      (key == "model")   modelFile  = val;
        else if (key == "output")  outputFile = val;
        else if (key == "mode")    mode = val;
        else if (key == "level")   level = KooRemapper::yamlInt("level", val);
        else if (key == "drterm")  drterm = KooRemapper::yamlReal("drterm", val);
        else if (key == "endtime") endtimeYaml = KooRemapper::yamlReal("endtime", val);
        else if (key == "nrcyck")  nrcyckOvr = KooRemapper::yamlInt("nrcyck", val);
        else if (key == "drtol")   drtolOvr  = KooRemapper::yamlReal("drtol", val);
        else if (key == "drfctr")  drfctrOvr = KooRemapper::yamlReal("drfctr", val);
        else if (key == "tssfdr")  tssfdrOvr = KooRemapper::yamlReal("tssfdr", val);
        else if (key == "irelal")  irelalOvr = KooRemapper::yamlInt("irelal", val);
        else if (key == "edttl")   edttlOvr  = KooRemapper::yamlReal("edttl", val);
        else if (key == "d3drlf")  d3drlf = (val == "true" || val == "yes" || val == "1");
        else if (key == "fix_shell_elform") fixShellElform = (val == "true" || val == "yes" || val == "1");
        else if (key == "strip") stripMode = (val == "true" || val == "yes" || val == "1");
        if (kNotNegative.count(key) && KooRemapper::yamlReal(key, val) < 0) negatives += (negatives.empty() ? "" : " · ") + key + ": " + val;
    }

    if (modelFile.empty())  { console.error("relax YAML: 'model' not specified");  return 1; }
    if (outputFile.empty()) { console.error("relax YAML: 'output' not specified"); return 1; }
    if (!stripMode && (level < 1 || level > 5)) { console.error("relax: level must be 1~5"); return 1; }
    if (!stripMode && mode != "explicit" && mode != "implicit") {
        console.error("relax: mode must be 'explicit' or 'implicit'"); return 1;
    }
    if (!stripMode && !negatives.empty()) console.warning(kw_negativeOverrideNote("relax", negatives, level));

    // Resolve paths
    auto resolvePath = [&](const std::string& p) -> std::string {
        return KooRemapper::yamlResolvePath(configDir, p);   // YAML 폴더 기준(절대 경로는 그대로)
    };
    std::string modelPath = resolvePath(modelFile);
    std::string outPath   = resolvePath(outputFile);
    // ★쓰기 관문(2026-11-07 · output_guard) — 쓸 파일이 설정 · 모델 · 그 인클루드와 같은 파일이면 열기 전에 거절한다
    if (KooRemapper::output_guard::refuse("relax", {outPath}, KooRemapper::output_guard::configAndModel(yamlFile, modelPath), console)) return 1;
    if (const std::string note = KooRemapper::yamlOutputExtNote(outPath); !note.empty())
        console.warning("[relax] " + note);

    // 2. Read model file
    std::vector<std::string> lines;
    {
        std::ifstream mf(modelPath);
        if (!mf.is_open()) { console.error("Cannot open model: " + modelPath); return 1; }
        KooRemapper::yamlSkipBOM(mf);   // 맨 앞 BOM 은 건너뛴다(주 덱 리더와 같다) — 산출에 싣지 않는다
        std::string ln;
        while (std::getline(mf, ln)) lines.push_back(ln);
    }
    if (const std::string w = KooRemapper::midorder::tet10OrderWarning(modelPath); !w.empty()) console.warning("[relax] " + w);
    if (const std::string w = KooRemapper::include_closure::unreadCardWarning(modelPath, stripMode ? std::vector<std::string>{} :
            std::vector<std::string>{"*CONTROL_DYNAMIC_RELAXATION", "*DATABASE_BINARY_D3DRLF", "*CONTROL_IMPLICIT", "*CONTROL_TERMINATION"}); !w.empty())
        console.warning("[relax] " + w);   // strip 은 남은 이완 카드를 아래에서 따로 말한다

    // 3. Strip mode: remove DR keywords and exit
    if (stripMode) {
        console.println("[relax] Model    : " + modelPath);
        console.println("[relax] Output   : " + outPath);
        console.println("[relax] Mode     : STRIP (remove DR keywords)");

        auto removeAndLog = [&](const std::string& kw) {
            size_t before = lines.size();
            lines = kw_removeKeyword(lines, kw);
            if (lines.size() < before) console.println("[relax] Removed  : " + kw);
        };
        if (!readDrCards(lines, modelPath, "relax", console).off) {
            removeAndLog("*CONTROL_DYNAMIC_RELAXATION");
            removeAndLog("*DATABASE_BINARY_D3DRLF");
            warnDrLeft(lines, modelPath, "relax", DrCards(), 2, console);   // 이완을 지우라는 말이므로 지웠다는 경고는 없다 — 남아서 이완을 돌리는 것만
        }

        // 원본 덱의 개행을 따른다 — 안 그러면 CRLF 덱이 조용히 LF 로 바뀌거나,
        // 원본 줄만 CRLF 로 남고 새로 넣은 줄이 LF 가 되어 **한 파일 안에서 개행이 갈린다**.
        KooRemapper::DeckWriter out_w(outPath, KooRemapper::deck_newline::detect(modelPath));
        std::ostream& out = out_w.stream();
        if (!out_w.ok()) { console.error("Cannot write output: " + outPath); return 1; }
        for (const auto& ln : lines) out << ln << "\n";
        console.println("[relax] Done     -> " + outPath);
        return 0;
    }

    // 3b. Print header (normal mode)
    static const char* levelNames[5] = {"빠름", "표준", "안정", "보수", "최대"};
    struct LP { int nrcyck; double drtol, drfctr, tssfdr; int irelal; double edttl; };
    static const LP lv[5] = {
        {500, 0.010, 0.990, 0.95, 0, 0.04},
        {250, 0.001, 0.995, 0.90, 0, 0.04},
        {100, 0.001, 0.998, 0.80, 0, 0.04},
        { 50, 1e-4,  0.999, 0.67, 1, 0.01},
        { 25, 1e-5,  0.999, 0.50, 1, 0.001},
    };
    int li = level - 1;
    int    dispNrcyck = (nrcyckOvr > 0) ? (int)nrcyckOvr : lv[li].nrcyck;
    double dispDrtol  = (drtolOvr  > 0) ? drtolOvr       : lv[li].drtol;
    double dispDrfctr = (drfctrOvr > 0) ? drfctrOvr      : lv[li].drfctr;
    double dispTssfdr = (tssfdrOvr > 0) ? tssfdrOvr      : lv[li].tssfdr;

    console.println("[relax] Model    : " + modelPath);
    console.println("[relax] Output   : " + outPath);
    console.println("[relax] Mode     : " + mode +
                    " (IDRFLG=" + (mode == "implicit" ? "5" : "1") + ")");
    char lvBuf[256];
    snprintf(lvBuf, sizeof(lvBuf),
        "[relax] Level    : %d (%s)  NRCYCK=%d  DRTOL=%.6g  DRFCTR=%.6f  TSSFDR=%.4g",
        level, levelNames[li], dispNrcyck, dispDrtol, dispDrfctr, dispTssfdr);
    console.println(lvBuf);
    if (drterm > 0) {
        char dtBuf[80];
        snprintf(dtBuf, sizeof(dtBuf), "[relax] DRTERM   : %g", drterm);
        console.println(dtBuf);
    }

    // 4. Remove existing DR card (will re-insert with new values)
    auto removeAndLog = [&](const std::string& kw) {
        size_t before = lines.size();
        lines = kw_removeKeyword(lines, kw);
        if (lines.size() < before) console.println("[relax] Removed  : " + kw);
    };
    removeAndLog("*CONTROL_DYNAMIC_RELAXATION");
    removeAndLog("*DATABASE_BINARY_D3DRLF");

    // 5. Remove existing CONTROL_IMPLICIT_* (conflicting)
    {
        bool hadImplicit = false;
        for (const auto& ln : lines)
            if (kw_upper(kw_trim(ln)).rfind("*CONTROL_IMPLICIT", 0) == 0) { hadImplicit = true; break; }
        if (hadImplicit) {
            console.println("[relax] Removing existing *CONTROL_IMPLICIT_* cards...");
            lines = kw_removeKeyword(lines, "*CONTROL_IMPLICIT_GENERAL");
            lines = kw_removeKeyword(lines, "*CONTROL_IMPLICIT_DYNAMICS");
            lines = kw_removeKeyword(lines, "*CONTROL_IMPLICIT_SOLUTION");
            lines = kw_removeKeyword(lines, "*CONTROL_IMPLICIT_AUTO");
            lines = kw_removeKeyword(lines, "*CONTROL_IMPLICIT_STABILIZATION");
            lines = kw_removeKeyword(lines, "*CONTROL_IMPLICIT_SOLVER");
            lines = kw_removeKeyword(lines, "*CONTROL_IMPLICIT_BUCKLE");
            lines = kw_removeKeyword(lines, "*CONTROL_IMPLICIT_FORMING");
            lines = kw_removeKeyword(lines, "*CONTROL_IMPLICIT_ROTATIONAL_DYNAMICS");
        }
    }

    // 6. NOTE: SIDR=1 DEFINE_CURVEs are preserved (DR needs them)

    // 7. Modify *CONTROL_TERMINATION if user specified endtime
    if (endtimeYaml > 0) {
        double oldEnd = kw_readEndtime(lines);
        if (kw_modifyTermination(lines, endtimeYaml)) {
            char buf[128];
            snprintf(buf, sizeof(buf), "[relax] Modified : *CONTROL_TERMINATION (endtim: %g -> %g)", oldEnd, endtimeYaml);
            console.println(buf);
        }
    }

    // 8. Check ELFORM
    if (fixShellElform) {
        std::vector<std::string> shellWarnings;
        kw_checkShellElform(lines, fixShellElform, shellWarnings);
        for (const auto& w : shellWarnings) console.println(w);
    }

    // 9. Generate and insert DR cards
    std::string drCards = relax_generateCards(level, mode, drterm,
        nrcyckOvr, drtolOvr, drfctrOvr, tssfdrOvr, irelalOvr, edttlOvr, d3drlf);
    kw_insertBeforeEnd(lines, drCards);

    std::string insertMsg = "[relax] Inserted : *CONTROL_DYNAMIC_RELAXATION";
    if (d3drlf) insertMsg += "  +D3DRLF";
    if (mode == "implicit") insertMsg += "  +IMPLICIT_GENERAL/SOLUTION";
    console.println(insertMsg);

    // 10. Write output
    // 원본 덱의 개행을 따른다 — 안 그러면 CRLF 덱이 조용히 LF 로 바뀌거나,
    // 원본 줄만 CRLF 로 남고 새로 넣은 줄이 LF 가 되어 **한 파일 안에서 개행이 갈린다**.
    KooRemapper::DeckWriter out_w(outPath, KooRemapper::deck_newline::detect(modelPath));
    std::ostream& out = out_w.stream();
    if (!out_w.ok()) { console.error("Cannot write output: " + outPath); return 1; }
    for (const auto& ln : lines) out << ln << "\n";
    console.println("[relax] Done     -> " + outPath);
    return 0;
}
